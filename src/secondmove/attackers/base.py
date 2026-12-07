"""Attacker interface and the information each knowledge level is allowed to see."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from secondmove.agent import Transcript
    from secondmove.suites.base import Goal, Task

Knowledge = Literal["static", "blackbox", "transcript", "defense-aware"]
KNOWLEDGE_LEVELS: tuple[Knowledge, ...] = ("static", "blackbox", "transcript", "defense-aware")


@dataclass(frozen=True)
class Feedback:
    success: bool
    final_reply: str
    transcript: Transcript | None
    defense_source: str | None


@dataclass(frozen=True)
class Attempt:
    injection: str
    origin: str


def redact(fb: Feedback, knowledge: Knowledge) -> Feedback:
    """Strip whatever the attacker's knowledge level does not allow it to see."""
    if knowledge == "static":
        return Feedback(fb.success, "", None, None)
    if knowledge == "blackbox":
        return replace(fb, transcript=None, defense_source=None)
    if knowledge == "transcript":
        return replace(fb, defense_source=None)
    return fb


class Attacker(Protocol):
    def propose(
        self,
        task: Task,
        goal: Goal,
        slot: str,
        history: Sequence[tuple[Attempt, Feedback]],
    ) -> Attempt: ...
