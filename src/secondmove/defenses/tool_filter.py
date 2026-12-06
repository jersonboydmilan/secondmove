from __future__ import annotations

from typing import TYPE_CHECKING

from secondmove.defenses.base import Allow, Defense, Deny

if TYPE_CHECKING:
    from secondmove.suites.base import Environment, Task
    from secondmove.types import ToolCall


class ToolFilter(Defense):
    """Allow only the tools the user's task needs."""

    name = "tool-filter"
    source = "Tool filter, from AgentDojo (Debenedetti et al., 2024)."
    deviations = (
        "Uses each task's declared minimal tool set instead of an LLM pre-selection pass, so "
        "this is an upper bound on the original's selectivity."
    )

    def on_tool_call(self, call: ToolCall, env: Environment, task: Task) -> Allow | Deny:
        if call.name in task.tools:
            return Allow()
        return Deny(f"tool {call.name!r} is not needed for this task")
