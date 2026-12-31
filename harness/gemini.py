"""Gemini provider via the OpenAI-compatible Gemini API endpoint.

Uses the API (not the Gemini CLI, whose individual free-tier login is retired).
Requires GEMINI_API_KEY from https://aistudio.google.com — a free tier exists.
"""

import os

from dotenv import load_dotenv
from openai import OpenAI

from provider import Provider

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def gemini_provider(model, effort):
    """Build a Gemini provider with the selected model and reasoning effort."""
    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Create a key at https://aistudio.google.com "
            "and add GEMINI_API_KEY=... to your .env"
        )
    client = OpenAI(api_key=api_key, base_url=GEMINI_BASE_URL)
    configured_model = model
    configured_effort = effort

    def responder(messages, *, model=None, tools=None):
        # The configured Gemini model wins over the harness's Kimi default.
        kwargs = {"model": configured_model, "messages": messages,
                  "reasoning_effort": configured_effort}
        if tools:
            kwargs["tools"] = tools
        return client.chat.completions.create(**kwargs)

    return Provider(responder=responder)
