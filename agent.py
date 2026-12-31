"""A minimal stateless chat agent backed by the Kimi (Moonshot AI) API."""

import os

from provider import Provider


def chat(messages, *, model=None, tools=None, provider=None):
    """Send messages through a provider and return the raw completion."""
    provider = provider or Provider.from_env()
    model = model or os.environ.get("KIMI_MODEL") or Agent.DEFAULT_MODEL
    if provider.responder is None:
        raise RuntimeError("provider has no responder")
    return provider.responder(messages, model=model, tools=tools)


class Agent:

    DEFAULT_MODEL = "kimi-k2.6"

    def __init__(self, model=None, provider=None):
        self.model = model
        self.provider = provider
        self.messages : list[dict] = []

    def send(self, user_text: str) -> str:
       self.messages.append({"role":"user","content":user_text})
       resp = chat(self.messages,model=self.model, provider=self.provider)
       self.messages.append({"role":"assistant","content":resp.choices[0].message.content})
       return resp.choices[0].message.content;


if __name__ == "__main__":
    agent = Agent()
    print("Chatting with Kimi. Ctrl-D or 'quit' to exit.")
    while True:
        try:
            user_text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user_text or user_text == "quit":
            break
        print(f"kimi> {agent.send(user_text)}")
