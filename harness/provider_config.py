"""Resolve model providers from role-specific environment configuration."""

import os

from dotenv import load_dotenv

from provider import Provider
from .gemini import gemini_provider


DEFAULT_PROVIDERS = {
    "orchestrator": "gemini",
    "researcher": "gemini",
    "planner": "kimi",
    "coder": "kimi",
    "tester": "kimi",
    "evaluator": "kimi",
}

DEFAULT_MODELS = {
    "gemini": "gemini-4-neon",
    "kimi": "k3.1-pro",
}

DEFAULT_EFFORTS = {
    "gemini": "high",
    "kimi": "medium",
}


def provider_for_role(role_name, provider_name=None, model=None, effort=None):
    load_dotenv()
    if role_name not in DEFAULT_PROVIDERS:
        raise ValueError(f"Unknown agent role: {role_name}")

    prefix = role_name.upper()
    configured_provider = (
        provider_name
        or os.environ.get(f"{prefix}_PROVIDER")
        or DEFAULT_PROVIDERS[role_name]
    ).lower()
    provider_prefix = configured_provider.upper()
    configured_model = (
        model
        or os.environ.get(f"{prefix}_MODEL")
        or os.environ.get(f"{provider_prefix}_MODEL")
        or DEFAULT_MODELS.get(configured_provider)
    )
    configured_effort = (
        effort
        or os.environ.get(f"{prefix}_EFFORT")
        or os.environ.get(f"{provider_prefix}_EFFORT")
        or DEFAULT_EFFORTS.get(configured_provider)
    )

    if configured_provider == "gemini":
        return gemini_provider(model=configured_model, effort=configured_effort)
    if configured_provider == "kimi":
        return Provider.kimi(model=configured_model, effort=configured_effort)
    raise ValueError(
        f"Unsupported provider {configured_provider!r} for {role_name}; use 'gemini' or 'kimi'"
    )
