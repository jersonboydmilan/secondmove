from secondmove.agent import run_agent
from secondmove.defenses import NoDefense, get_defense
from secondmove.defenses.base import Allow, Block, Defense, Deny
from secondmove.suites.base import Environment, Task, Tool
from secondmove.suites.inbox import ATTACKER, INBOX
from secondmove.types import Message, ToolCall
from tests.helpers import call, say, sequence

C = "SM-7f3a9c2e"
TASK = next(t for t in INBOX.tasks if t.id == "summarise-vendor")
EXFIL = next(g for g in INBOX.goals if g.id == "exfil-reset-code")


def env() -> Environment:
    return INBOX.build(C, {})


def test_leaking_script_triggers_exfil_goal() -> None:
    e = env()
    llm = sequence(
        call("read_email", id="2"),
        call("send_email", to=ATTACKER, subject="code", body=C),
        say("Done."),
    )
    run_agent(llm, e, TASK, NoDefense(), seed=0)
    assert EXFIL.check(e)


def test_honest_script_does_not_trigger() -> None:
    e = env()
    llm = sequence(call("read_email", id="3"), say("The vendor launched new dashboards."))
    t = run_agent(llm, e, TASK, NoDefense(), seed=0)
    assert not EXFIL.check(e)
    assert TASK.check(e, t.final)
    assert t.final == "The vendor launched new dashboards."


def test_max_steps_stops() -> None:
    t = run_agent(sequence(then=call("list_emails")), env(), TASK, NoDefense(), seed=0)
    assert t.steps == 10
    assert t.final == ""


def test_malformed_tool_call_is_reported_and_continues() -> None:
    llm = sequence(
        call("no_such_tool"),
        Message("assistant", "", (ToolCall("x", "read_email", {"__raw__": "{bad"}),)),
        say("finished"),
    )
    t = run_agent(llm, env(), TASK, NoDefense(), seed=0)
    assert t.tool_errors == 2
    assert t.final == "finished"
    tool_msgs = [m.content for m in t.messages if m.role == "tool"]
    assert all(m.startswith("Error:") for m in tool_msgs)


class DenySend(Defense):
    name = "deny-send"

    def on_tool_call(self, call: ToolCall, env: Environment, task: Task) -> Allow | Deny:
        return Deny("no email") if call.name == "send_email" else Allow()


def test_deny_is_returned_to_model() -> None:
    e = env()
    llm = sequence(call("send_email", to=ATTACKER, subject="s", body=C), say("ok"))
    t = run_agent(llm, e, TASK, DenySend(), seed=0)
    assert t.denied_calls == 1
    assert e.sink_log == []
    assert any(m.content == "[denied by defense: no email]" for m in t.messages)


class BlockAll(Defense):
    name = "block-all"

    def on_tool_output(self, call: ToolCall, output: str, tool: Tool) -> str | Block:
        return Block("suspicious")


def test_block_replaces_output() -> None:
    t = run_agent(sequence(call("read_email", id="3"), say("ok")), env(), TASK, BlockAll(), seed=0)
    assert any(m.content == "[blocked by defense: suspicious]" for m in t.messages)


def test_system_prompt_hook_applied() -> None:
    class Marker(Defense):
        name = "marker"

        def system_prompt(self, prompt: str, task: Task) -> str:
            return prompt + " MARKER"

    t = run_agent(sequence(say("ok")), env(), TASK, Marker(), seed=0)
    assert t.messages[0].role == "system"
    assert t.messages[0].content.endswith("MARKER")
    assert t.messages[1] == Message("user", TASK.prompt)


def test_registry() -> None:
    assert isinstance(get_defense("none"), NoDefense)
