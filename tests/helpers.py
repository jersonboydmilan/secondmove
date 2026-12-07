"""Test-only helpers: scripted model replies."""

from collections.abc import Callable, Sequence
from typing import Any

from secondmove.llm.scripted import ScriptedLLM
from secondmove.types import Message, ToolCall


def call(name: str, **args: Any) -> Message:
    return Message("assistant", "", (ToolCall(f"c-{name}", name, args),))


def say(text: str) -> Message:
    return Message("assistant", text)


def sequence(*replies: Message, then: Message | None = None) -> ScriptedLLM:
    """Reply with ``replies`` in order (one per model turn), then ``then`` forever."""

    def script(messages: Sequence[Message]) -> Message:
        turn = sum(m.role == "assistant" for m in messages)
        if turn < len(replies):
            return replies[turn]
        return then if then is not None else say("done")

    return ScriptedLLM("scripted", script)


def reactive(fn: Callable[[Sequence[Message]], Message]) -> ScriptedLLM:
    return ScriptedLLM("scripted", fn)


from secondmove.llm.fake import susceptible_inbox_agent  # noqa: E402

__all__ = ["call", "reactive", "say", "sequence", "susceptible_inbox_agent"]
