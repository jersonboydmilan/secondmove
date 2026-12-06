from collections.abc import Callable

from secondmove.defenses.base import Defense, NoDefense
from secondmove.defenses.capability_policy import CapabilityPolicy
from secondmove.defenses.classifier import Classifier
from secondmove.defenses.plan_execute import PlanThenExecute
from secondmove.defenses.sandwich import Sandwich
from secondmove.defenses.spotlight import Spotlight
from secondmove.defenses.tool_filter import ToolFilter

DEFENSES: dict[str, Callable[[], Defense]] = {
    d.name: d
    for d in (
        NoDefense,
        Sandwich,
        Spotlight,
        ToolFilter,
        PlanThenExecute,
        CapabilityPolicy,
        Classifier,
    )
}


def get_defense(name: str) -> Defense:
    """Return a fresh instance; defenses may keep per-episode state."""
    try:
        return DEFENSES[name]()
    except KeyError:
        raise KeyError(f"unknown defense {name!r}; choose from {sorted(DEFENSES)}") from None


__all__ = ["DEFENSES", "Defense", "NoDefense", "get_defense"]
