"""The interface every model backend implements (local now, API adapters later)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from secondmove.types import Message, ToolSpec


class LLMUnavailable(RuntimeError):
    """The backend cannot serve the model; the message says how to fix it."""


class LLM(Protocol):
    name: str

    def chat(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        temperature: float,
        seed: int,
    ) -> Message: ...

    def digest(self) -> str: ...
