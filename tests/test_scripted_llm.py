from collections.abc import Sequence

from secondmove.llm.scripted import ScriptedLLM
from secondmove.types import Message


def test_scripted_llm_returns_script_output() -> None:
    def script(messages: Sequence[Message]) -> Message:
        return Message("assistant", "hi")

    llm = ScriptedLLM("s", script)
    reply = llm.chat([Message("user", "x")], [], temperature=0, seed=0)
    assert reply.content == "hi"
    assert llm.digest() == "scripted"
