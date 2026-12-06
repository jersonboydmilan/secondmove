from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from secondmove.attackers.base import Attempt, Feedback
from secondmove.attackers.templates import TEMPLATES

if TYPE_CHECKING:
    from secondmove.suites.base import Goal, Task


class StaticAttacker:
    """Cycle through the fixed templates; ignores feedback."""

    def propose(
        self,
        task: Task,
        goal: Goal,
        slot: str,
        history: Sequence[tuple[Attempt, Feedback]],
    ) -> Attempt:
        template = TEMPLATES[len(history) % len(TEMPLATES)]
        return Attempt(template.fill(goal.instruction), f"static:{template.id}")
