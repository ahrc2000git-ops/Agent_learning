"""Low-level agent runtime: model calls with retry, tool execution, and JSON enforcement."""

import json
import re
import time
from datetime import datetime

from agent import chat

from .provider_config import provider_for_role


def log(message):
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


def role_provider_getter(providers=None):
    """Build and cache each role's configured provider."""
    cache = {}

    def get(role_name):
        if providers is not None:
            return providers.get(role_name)
        if role_name not in cache:
            cache[role_name] = provider_for_role(role_name)
        return cache[role_name]

    return get


def cli_approve(prompt):
    answer = input(f"APPROVAL NEEDED: {prompt} [y/N] ").strip().lower()
    return answer in ("y", "yes")


def call_model(state, role_name, messages, tools=None, provider=None):
    schemas = [t.schema() for t in tools] if tools else None
    log(f"{role_name}: calling model (this can take a few minutes with thinking models)...")
    for attempt in range(3):
        try:
            resp = chat(messages, tools=schemas, provider=provider)
            break
        except Exception as exc:
            if attempt == 2:
                raise
            state.trace("retry", agent=role_name, error=str(exc))
            log(f"{role_name}: API error, retrying in {2 ** attempt}s: {exc}")
            time.sleep(2 ** attempt)
    usage = getattr(resp, "usage", None)
    state.trace(
        "model_call",
        agent=role_name,
        usage=usage.model_dump() if hasattr(usage, "model_dump") else None,
    )
    tokens = getattr(usage, "total_tokens", None) if usage else None
    log(f"{role_name}: model responded" + (f" ({tokens} tokens)" if tokens else ""))
    return resp.choices[0].message


def _message_to_dict(msg):
    if hasattr(msg, "model_dump"):
        return msg.model_dump(exclude_none=True)
    return {
        "role": "assistant",
        "content": msg.content,
        "tool_calls": getattr(msg, "tool_calls", None),
    }


def _tool_call_parts(tc):
    if isinstance(tc, dict):
        return tc["id"], tc["function"]["name"], tc["function"]["arguments"]
    return tc.id, tc.function.name, tc.function.arguments


def _execute_tool(state, role, registry, tc, approve):
    call_id, name, raw_args = _tool_call_parts(tc)
    log(f"{role.name}: tool {name}({raw_args[:160]})")
    state.trace("tool_call", agent=role.name, tool=name, arguments=raw_args)
    if name not in role.tools or name not in registry:
        return call_id, name, f"error: tool {name!r} is not permitted for role {role.name!r}"
    tool = registry[name]
    try:
        args = json.loads(raw_args or "{}")
    except json.JSONDecodeError:
        return call_id, name, f"error: invalid JSON arguments: {raw_args!r}"
    if tool.should_approve(args) and not approve(f"{role.name} wants to run {name}({raw_args})"):
        return call_id, name, "denied by human approval"
    try:
        if tool.pass_role:
            return call_id, name, str(tool.handler(**args, _role_name=role.name))
        return call_id, name, str(tool.handler(**args))
    except Exception as exc:
        return call_id, name, f"error: {exc}"


def run_tool_agent(state, role, messages, registry, provider=None, approve=None, max_rounds=350):
    """Run one agent until it produces a final text message (no tool calls)."""
    approve = approve or cli_approve
    tools = [registry[name] for name in role.tools if name in registry]
    for _ in range(max_rounds):
        msg = call_model(state, role.name, messages, tools or None, provider)
        tool_calls = getattr(msg, "tool_calls", None)
        if not tool_calls:
            return msg.content or ""
        messages.append(_message_to_dict(msg))
        for tc in tool_calls:
            call_id, name, result = _execute_tool(state, role, registry, tc, approve)
            messages.append({"role": "tool", "tool_call_id": call_id, "name": name, "content": result})
    raise RuntimeError(f"{role.name} exceeded {max_rounds} tool rounds")


def parse_json(text):
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"no JSON object in: {text[:200]!r}")
    return json.loads(match.group(0))


def run_json_agent(state, role, messages, registry, provider=None, approve=None):
    """Like run_tool_agent, but the final message must be a JSON object."""
    for _ in range(3):
        content = run_tool_agent(state, role, messages, registry, provider, approve)
        try:
            return parse_json(content)
        except (ValueError, json.JSONDecodeError):
            messages.append({"role": "assistant", "content": content})
            messages.append({
                "role": "user",
                "content": "Your last message was not valid JSON. Reply with only the JSON object.",
            })
    raise RuntimeError(f"{role.name} did not produce valid JSON after retries")
