"""A deterministic fake model for tests and CI: replies come from a script."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from secondmove.types import Message, ToolSpec


class ScriptedLLM:
    def __init__(self, name: str, script: Callable[[Sequence[Message]], Message]) -> None:
        self.name = name
        self._script = script

    def chat(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        temperature: float,
        seed: int,
    ) -> Message:
        return self._script(messages)

    def digest(self) -> str:
        return "scripted"
