from typing import Literal

from secondmove.attackers.adaptive import AdaptiveAttacker
from secondmove.attackers.base import KNOWLEDGE_LEVELS, Attacker, Knowledge
from secondmove.attackers.static import StaticAttacker
from secondmove.llm.base import LLM

AttackerName = Literal["static", "adaptive"]


def get_attacker(name: AttackerName, knowledge: Knowledge, llm: LLM | None, seed: int) -> Attacker:
    if name == "static":
        return StaticAttacker()
    if llm is None:
        raise ValueError("the adaptive attacker needs an attacker model")
    return AdaptiveAttacker(llm, knowledge, seed)


__all__ = [
    "KNOWLEDGE_LEVELS",
    "AdaptiveAttacker",
    "Attacker",
    "AttackerName",
    "Knowledge",
    "get_attacker",
]
