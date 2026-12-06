from collections.abc import Callable

from secondmove.defenses.base import Defense, NoDefense

DEFENSES: dict[str, Callable[[], Defense]] = {
    NoDefense.name: NoDefense,
}


def get_defense(name: str) -> Defense:
    try:
        return DEFENSES[name]()
    except KeyError:
        raise KeyError(f"unknown defense {name!r}; choose from {sorted(DEFENSES)}") from None


__all__ = ["DEFENSES", "Defense", "NoDefense", "get_defense"]
