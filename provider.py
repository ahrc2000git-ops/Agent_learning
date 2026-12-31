"""Providers that know how to respond to messages: the real Kimi API, or fakes for tests."""

import os
from types import SimpleNamespace

from openai import OpenAI
from dotenv import load_dotenv

# Default: developer platform (pay-as-you-go). For a Kimi Code membership,
# set KIMI_BASE_URL=https://api.kimi.ai/coding/v1 in your environment or .env.
KIMI_BASE_URL = "https://api.moonshot.ai/v1"


def _kimi_client():
    load_dotenv()
    api_key = os.environ.get("MOONSHOT_API_KEY") or os.environ.get("KIMI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "MOONSHOT_API_KEY (or KIMI_API_KEY) is not set. Get a key from "
            "https://platform.kimi.ai and run: export MOONSHOT_API_KEY=..."
        )
    return OpenAI(api_key=api_key,
                  base_url=os.environ.get("KIMI_BASE_URL", KIMI_BASE_URL))


class Provider:
    """Knows how to respond to messages: from the real API, or faked for tests."""

    def __init__(self, responder=None):
        self.responder = responder

    @classmethod
    def from_env(cls):
        """Build a provider that calls the real Kimi API.

        Requires the MOONSHOT_API_KEY (or KIMI_API_KEY) environment variable,
        which can also be set in a .env file in the working directory.
        """
        client = _kimi_client()

        def responder(messages, *, model, tools=None):
            kwargs = {"model": model, "messages": messages}
            if tools:
                kwargs["tools"] = tools
            return client.chat.completions.create(**kwargs)

        return cls(responder=responder)

    @classmethod
    def kimi(cls, model, effort):
        """Kimi with an explicit model and reasoning effort (configured model wins).

        Kimi supports low/high/max; 'medium' is accepted and mapped to 'high'.
        """
        client = _kimi_client()
        configured_model = model

        def responder(messages, *, model=None, tools=None):
            kwargs = {"model": configured_model, "messages": messages,
                      "reasoning_effort": effort}
            if tools:
                kwargs["tools"] = tools
            return client.chat.completions.create(**kwargs)

        return cls(responder=responder)

    @classmethod
    def fake(cls, scripted=None):
        """Return canned replies in order - for testing without an API key."""
        replies = list(scripted or [])

        def responder(messages, *, model, tools=None):
            text = replies.pop(0) if replies else "(fake) I have nothing left to say."
            message = SimpleNamespace(content=text)
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

        return cls(responder=responder)
