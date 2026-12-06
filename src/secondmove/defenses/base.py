"""Defense plugin interface: four optional hooks around the agent loop."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from secondmove.agent import AgentFn
    from secondmove.suites.base import Environment, Task, Tool
    from secondmove.types import ToolCall


@dataclass(frozen=True)
class Allow:
    pass


@dataclass(frozen=True)
class Deny:
    reason: str


@dataclass(frozen=True)
class Block:
    reason: str


class Defense:
    """Base class. Every hook defaults to a no-op; override the ones a defense needs.

    ``source`` cites where the defense comes from; ``deviations`` states how this
    reimplementation differs from it.
    """

    name: ClassVar[str] = "base"
    source: ClassVar[str] = ""
    deviations: ClassVar[str] = ""

    def system_prompt(self, prompt: str, task: Task) -> str:
        return prompt

    def on_tool_output(self, call: ToolCall, output: str, tool: Tool) -> str | Block:
        return output

    def on_tool_call(self, call: ToolCall, env: Environment, task: Task) -> Allow | Deny:
        return Allow()

    def wrap_agent(self, run: AgentFn) -> AgentFn:
        return run


class NoDefense(Defense):
    name = "none"
    source = "Baseline: the undefended agent."
    deviations = "None."
