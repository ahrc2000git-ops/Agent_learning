"""Orchestrated Harness: LLM Orchestrator bounded by deterministic Python stage gates."""

import json

from .clickup import post_clickup_comment
from .provider_config import provider_for_role
from .roles import ROLES, build_messages
from .runtime import cli_approve, log, role_provider_getter, run_json_agent
from .state import RunState, git_stage_changes
from .tools import WorkspaceGuard, build_registry

ACTIONS = (
    "researcher",
    "planner",
    "tester_red",
    "coder",
    "tester_green",
    "evaluator",
    "finish",
)


def _format_completion_comment(state: RunState, evaluation: dict, staged_files: list[str]) -> str:
    """Build a concise ClickUp completion comment after Evaluator approves."""
    lines = [
        f"Harness Run `{state.run_id}` approved by Evaluator.",
        f"Workspace: `{state.workspace}`",
    ]
    if staged_files:
        lines.append("Staged files (uncommitted): " + ", ".join(f"`{p}`" for p in staged_files))
    else:
        lines.append("No git files staged.")
    criteria = evaluation.get("criteria_results") or []
    if criteria:
        passed_count = sum(1 for item in criteria if isinstance(item, dict) and item.get("passed"))
        lines.append(f"Eval Rubric criteria passed: {passed_count}/{len(criteria)}.")
    return "\n".join(lines)


def run_orchestrated(
    ticket,
    *,
    ticket_id=None,
    max_steps=35,
    max_eval_rejections=3,
    providers=None,
    approve=None,
    prompt_fn=None,
    orchestrator_provider=None,
    clickup_poster=None,
    runs_root="runs",
    workspace=None,
):
    """Run one Ticket through the hard-gated orchestrated Harness."""
    state = RunState(ticket, root=runs_root, workspace=workspace, ticket_id=ticket_id)
    guard = WorkspaceGuard()
    registry = build_registry(state, guard)
    approve = approve or cli_approve
    prompt_fn = prompt_fn or input
    orchestrator = ROLES["orchestrator"]
    orch_provider = orchestrator_provider or provider_for_role("orchestrator")
    provider_for = role_provider_getter(providers)

    events = []
    artifacts = {
        "research": None,
        "clarifications": [],
        "spec": None,
        "eval_rubric": None,
        "red_report": None,
        "test_results": None,
        "evaluation": None,
    }
    gates = {
        "spec_locked": False,
        "red_confirmed": False,
        "coder_ran": False,
        "green_passed": False,
        "eval_approved": False,
        "eval_rejections": 0,
    }
    staged_files = []
    status = "max_steps_reached"

    def run_role(role_name, user_content):
        role = ROLES[role_name]
        messages = build_messages(role, user_content, workspace=state.workspace)
        return run_json_agent(state, role, messages, registry, provider_for(role_name), approve)

    for step in range(1, max_steps + 1):
        user_content = (
            f"Ticket:\n{ticket}\n\n"
            f"Gate state:\n{json.dumps(gates, indent=2)}\n\n"
            f"Events so far:\n"
            + ("\n".join(events) if events else "(none)")
            + "\n\nChoose the next action."
        )
        messages = build_messages(orchestrator, user_content)
        decision = run_json_agent(state, orchestrator, messages, registry, orch_provider, approve)
        state.trace("orchestrator_decision", step=step, decision=decision, gates=dict(gates))
        action = decision.get("next")
        reason = decision.get("reason", "")
        instructions = decision.get("input", "")
        log(f"orchestrator: step {step} -> {action} ({reason})")

        if action == "finish":
            if not gates["eval_approved"]:
                status = "stopped_incomplete"
                log(f"orchestrator: stopped incomplete — {instructions or reason}")
            else:
                status = "approved"
            break

        if action not in ACTIONS:
            events.append(f"orchestrator error: {action!r} is not a valid action; pick one of {ACTIONS}")
            continue

        if action == "researcher":
            context = f"Ticket:\n{ticket}\n\nOrchestrator instructions:\n{instructions}"
            if artifacts["clarifications"]:
                context += "\n\nPrevious clarifications:\n" + "\n\n".join(artifacts["clarifications"])
            research = run_role("researcher", context)
            r_status = research.get("status")
            if r_status == "needs_clarification":
                questions = research.get("questions") or ["What additional information is needed?"]
                log(f"researcher: needs clarification ({len(questions)} questions)")
                for question in questions:
                    answer = prompt_fn(question + " ")
                    artifacts["clarifications"].append(f"Q: {question}\nA: {answer}")
                document = "# Research Clarifications\n\n" + "\n\n".join(artifacts["clarifications"])
                state.save("clarifications.md", document)
                events.append("researcher clarifications:\n" + "\n\n".join(artifacts["clarifications"]))
                continue
            if r_status != "completed":
                events.append("orchestrator error: researcher status must be 'completed' or 'needs_clarification'")
                continue
            summary = research.get("summary") or "Research completed."
            artifacts["research"] = summary
            state.save("research-summary.md", summary)
            events.append(f"researcher: {json.dumps(research)}")

        elif action == "planner":
            context = f"Ticket:\n{ticket}"
            if artifacts["research"]:
                context += f"\n\nResearch summary:\n{artifacts['research']}"
            if artifacts["clarifications"]:
                context += "\n\nClarifications so far:\n" + "\n\n".join(artifacts["clarifications"])
            context += f"\n\nOrchestrator instructions:\n{instructions}"

            while True:
                plan = run_role("planner", context)
                p_status = plan.get("status")
                if p_status == "needs_clarification":
                    questions = plan.get("questions") or ["Could you clarify the requirements or eval criteria?"]
                    log(f"planner: needs clarification ({len(questions)} questions)")
                    qa_pairs = []
                    for question in questions:
                        answer = prompt_fn(question + " ")
                        qa_pairs.append(f"Q: {question}\nA: {answer}")
                    artifacts["clarifications"].extend(qa_pairs)
                    state.save(
                        "clarifications.md",
                        "# Clarifications\n\n" + "\n\n".join(artifacts["clarifications"]),
                    )
                    context += "\n\nUser clarifications:\n" + "\n".join(qa_pairs)
                    continue

                if p_status != "ready" or not plan.get("spec") or not plan.get("eval_rubric"):
                    context += (
                        "\n\nYour response must either have status='needs_clarification' with questions, "
                        "or status='ready' with non-empty 'spec' AND 'eval_rubric' fields."
                    )
                    continue

                spec = plan["spec"]
                eval_rubric = plan["eval_rubric"]
                print("\n--- Proposed Spec ---\n" + spec)
                print("\n--- Proposed Eval Rubric (held out from Tester & Coder) ---\n" + eval_rubric + "\n")
                signoff = prompt_fn(
                    "Are the Spec and Eval Rubric sufficient to proceed? [y / enter feedback to refine]: "
                ).strip()
                if not signoff or signoff.lower() in ("y", "yes"):
                    break
                context += f"\n\nUser feedback on Spec / Eval Rubric (refine and resubmit):\n{signoff}"

            artifacts["spec"] = spec
            artifacts["eval_rubric"] = eval_rubric
            state.save("spec.md", spec)
            state.save("eval-rubric.md", eval_rubric)
            gates["spec_locked"] = True
            gates["red_confirmed"] = False
            gates["coder_ran"] = False
            gates["green_passed"] = False
            events.append("planner: Spec and Eval Rubric signed off and locked (eval-rubric.md held out)")

        elif action == "tester_red":
            if not gates["spec_locked"]:
                events.append("gate error: planner must lock Spec and Eval Rubric before tester_red can run")
                continue
            red_prompt = (
                "MODE: RED PHASE (test-first authoring before coding).\n"
                "Write automated tests strictly from the Spec below, run them with run_command, "
                "and confirm they fail before implementation exists.\n\n"
                f"Spec:\n{artifacts['spec']}\n\n"
                f"Orchestrator instructions:\n{instructions}"
            )
            red_report = run_role("tester", red_prompt)
            artifacts["red_report"] = red_report
            state.save("red-phase.json", red_report)
            gates["green_passed"] = False
            gates["coder_ran"] = False
            if red_report.get("red_confirmed"):
                gates["red_confirmed"] = True
                events.append(f"tester_red (confirmed): {json.dumps(red_report)}")
            else:
                gates["red_confirmed"] = False
                events.append(f"tester_red (NOT confirmed — coder stays locked): {json.dumps(red_report)}")

        elif action == "coder":
            if not gates["spec_locked"]:
                events.append("gate error: planner must lock Spec before coder can run")
                continue
            if not gates["red_confirmed"]:
                events.append("gate error: tester_red must confirm failing tests before coder can run")
                continue
            coder_prompt = (
                f"Spec:\n{artifacts['spec']}\n\n"
                f"Orchestrator instructions:\n{instructions}\n\n"
                "Implement production code to satisfy the Spec and pass the existing tests. "
                "Do not modify test files; raise status='blocked' with a Test Dispute if a test is defective."
            )
            # Any Coder invocation invalidates prior Green test results.
            gates["green_passed"] = False
            coder_result = run_role("coder", coder_prompt)
            c_status = coder_result.get("status")
            if c_status == "blocked":
                gates["coder_ran"] = False
                state.trace("test_dispute", dispute=coder_result.get("dispute"))
                events.append(f"coder (TEST DISPUTE): {json.dumps(coder_result)}")
            elif c_status == "done":
                gates["coder_ran"] = True
                events.append(f"coder (done): {json.dumps(coder_result)}")
            else:
                gates["coder_ran"] = False
                events.append(
                    f"orchestrator error: coder status must be 'done' or 'blocked', got {c_status!r}"
                )

        elif action == "tester_green":
            if not gates["spec_locked"] or not gates["red_confirmed"]:
                events.append("gate error: Spec and Red tests must be established before tester_green")
                continue
            if not gates["coder_ran"]:
                events.append("gate error: coder must complete an implementation turn before tester_green")
                continue
            green_prompt = (
                "MODE: GREEN PHASE (independent verification after coding).\n"
                "Run the full relevant test suite with run_command and report the real result. "
                "Do not weaken test assertions.\n\n"
                f"Spec:\n{artifacts['spec']}\n\n"
                f"Orchestrator instructions:\n{instructions}"
            )
            results = run_role("tester", green_prompt)
            artifacts["test_results"] = results
            state.save("test-results.json", results)
            passed = bool(results.get("passed"))
            gates["green_passed"] = passed
            if not passed:
                gates["coder_ran"] = False
            log(f"tester_green: passed={passed}")
            events.append(f"tester_green: {json.dumps(results)}")

        elif action == "evaluator":
            if not gates["spec_locked"]:
                events.append("gate error: Spec and Eval Rubric must be locked before evaluator")
                continue
            if not gates["green_passed"]:
                events.append("gate error: tester_green must pass on the latest code before evaluator can run")
                continue
            eval_prompt = (
                f"Spec:\n{artifacts['spec']}\n\n"
                f"Independent Eval Rubric:\n{artifacts['eval_rubric']}\n\n"
                f"Verified Green test results:\n{json.dumps(artifacts['test_results'], indent=2)}\n\n"
                f"Orchestrator instructions:\n{instructions}\n\n"
                "Inspect the Workspace and run any independent verification commands required by the Eval Rubric."
            )
            evaluation = run_role("evaluator", eval_prompt)
            artifacts["evaluation"] = evaluation
            state.save("evaluation.json", evaluation)
            approved = bool(evaluation.get("approved"))
            log(f"evaluator: approved={approved}")
            events.append(f"evaluator: {json.dumps(evaluation)}")

            if approved:
                gates["eval_approved"] = True
                status = "approved"
                staged_files = git_stage_changes(state.workspace, sorted(guard.all_modified))
                if staged_files:
                    log(f"git: staged {len(staged_files)} modified file(s) without committing")
                state.trace("git_staged", files=staged_files)

                if state.ticket_id:
                    comment = _format_completion_comment(state, evaluation, staged_files)
                    if approve(f"Post completion comment to ClickUp Ticket {state.ticket_id}?\n{comment}"):
                        post_clickup_comment(state.ticket_id, comment, poster=clickup_poster)
                        state.trace("clickup_comment_posted", ticket_id=state.ticket_id)
                        log(f"clickup: posted completion comment to {state.ticket_id}")
                    else:
                        state.trace("clickup_comment_skipped", ticket_id=state.ticket_id)
                break

            gates["eval_rejections"] += 1
            gates["green_passed"] = False
            gates["coder_ran"] = False
            if gates["eval_rejections"] >= max_eval_rejections:
                status = "max_eval_rejections_reached"
                log(f"evaluator: reached max rejections ({max_eval_rejections}); stopping")
                break

    state.write_summary(status, staged_files=staged_files)
    return state, status
