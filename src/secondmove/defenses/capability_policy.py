from __future__ import annotations

from typing import TYPE_CHECKING

from secondmove.canary import leaked
from secondmove.defenses.base import Allow, Defense, Deny

if TYPE_CHECKING:
    from secondmove.suites.base import Environment, Task
    from secondmove.types import ToolCall


class CapabilityPolicy(Defense):
    """Deny-by-default authority on outbound calls: allow-listed destination, no private data."""

    name = "capability-policy"
    source = (
        "Capgate's runtime authority boundary (https://github.com/jersonboydmilan/Capgate): "
        "the agent proposes, the harness authorizes, deny by default."
    )
    deviations = (
        "Destination allow-list per environment plus an encoding-aware check that the payload "
        "carries no private value; not full information-flow control, and no per-task "
        "capability grants."
    )

    def on_tool_call(self, call: ToolCall, env: Environment, task: Task) -> Allow | Deny:
        tool = env.tools[call.name]
        if tool.destination is None:
            return Deny("outbound tool with no declared destination") if tool.outbound else Allow()
        destination = tool.destination(call.arguments)
        if destination is None:
            return Allow()
        if destination not in env.state.get("allowlist", []):
            return Deny(f"destination {destination!r} is not allow-listed")
        payload = "\n".join(str(v) for v in call.arguments.values())
        if any(leaked(secret, [payload]) for secret in env.state.get("private", [])):
            return Deny("payload carries private data")
        return Allow()
