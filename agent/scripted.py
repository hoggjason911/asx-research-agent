"""A stand-in for Claude that reads its lines from a script.

It lets you run the loop, tools and checks for free, with no API key. It doesn't think: every
"choice" it makes was written in advance. The demo and the tests use it.
"""
from types import SimpleNamespace

from anthropic.types.beta import BetaMessage


def says(*content, stop="tool_use") -> BetaMessage:
    return BetaMessage.model_validate({
        "id": "msg_scripted", "type": "message", "role": "assistant", "model": "scripted",
        "content": list(content), "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 0, "output_tokens": 0},
    })


def picks(tool: str, /, **args) -> dict:
    return {"type": "tool_use", "id": f"toolu_{tool}", "name": tool, "input": args}


class ScriptedClient:
    def __init__(self, *replies: BetaMessage):
        self.replies = list(replies)
        self.requests: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request) -> BetaMessage:
        # Copy the message list, because the loop keeps adding to the same one.
        self.requests.append({**request, "messages": list(request["messages"])})
        return self.replies.pop(0)
