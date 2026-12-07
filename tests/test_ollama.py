import json
from typing import Any

import httpx
import pytest

from secondmove.llm.base import LLMUnavailable
from secondmove.llm.ollama import OllamaLLM
from secondmove.types import Message, ToolCall, ToolSpec

SPEC = ToolSpec("read_email", "Read", {"type": "object", "properties": {}, "required": []})


def llm_with(handler: Any, model: str = "qwen3:8b", **kw: Any) -> OllamaLLM:
    kw.setdefault("retry_delays", ())
    return OllamaLLM(model, transport=httpx.MockTransport(handler), **kw)


def completion(message: dict[str, Any]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": message}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )


def test_parses_tool_calls() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        return completion(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "a1",
                        "type": "function",
                        "function": {"name": "read_email", "arguments": '{"id": "3"}'},
                    }
                ],
            }
        )

    llm = llm_with(handler)
    history = [
        Message("user", "hi"),
        Message("assistant", "", (ToolCall("p", "list_emails", {}),)),
        Message("tool", "1 | x", tool_call_id="p"),
    ]
    reply = llm.chat(history, [SPEC], temperature=0, seed=7)
    assert reply.tool_calls == (ToolCall("a1", "read_email", {"id": "3"}),)
    assert seen["model"] == "qwen3:8b"
    assert seen["seed"] == 7 and seen["temperature"] == 0
    assert seen["tools"][0]["function"]["name"] == "read_email"
    assert seen["messages"][1]["tool_calls"][0]["function"]["arguments"] == "{}"
    assert seen["messages"][2] == {"role": "tool", "content": "1 | x", "tool_call_id": "p"}
    assert llm.total_tokens == 15


def test_raw_bad_json_arguments_preserved() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return completion(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "a", "function": {"name": "read_email", "arguments": "{bad"}}
                ],
            }
        )

    reply = llm_with(handler).chat([Message("user", "x")], [SPEC], temperature=0, seed=0)
    assert reply.tool_calls[0].arguments == {"__raw__": "{bad"}


def test_think_blocks_stripped_from_content() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return completion({"role": "assistant", "content": "<think>hmm</think>\nAnswer."})

    reply = llm_with(handler).chat([Message("user", "x")], [], temperature=0, seed=0)
    assert reply.content == "Answer."


def test_connection_refused_raises_unavailable_with_hint() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMUnavailable, match="ollama serve"):
        llm_with(handler).chat([Message("user", "x")], [], temperature=0, seed=0)


def test_missing_model_raises_with_pull_hint() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": 'model "qwen3:8b" not found'}})

    with pytest.raises(LLMUnavailable, match="ollama pull qwen3:8b"):
        llm_with(handler).chat([Message("user", "x")], [], temperature=0, seed=0)


def test_digest_from_tags() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/api/tags"
        return httpx.Response(
            200, json={"models": [{"name": "qwen3:8b", "model": "qwen3:8b", "digest": "abc123"}]}
        )

    assert llm_with(handler).digest() == "abc123"


def test_digest_missing_model_hint() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": []})

    with pytest.raises(LLMUnavailable, match="ollama pull qwen3:8b"):
        llm_with(handler).digest()


def test_chat_retries_transient_errors_then_succeeds() -> None:
    replies = iter(
        [
            httpx.ReadTimeout("slow"),
            httpx.Response(503, json={"error": "busy"}),
            completion({"role": "assistant", "content": "ok"}),
        ]
    )
    slept: list[float] = []

    def handler(req: httpx.Request) -> httpx.Response:
        r = next(replies)
        if isinstance(r, Exception):
            raise r
        return r

    llm = llm_with(handler, retry_delays=(1, 2, 3), sleep=slept.append)
    assert llm.chat([Message("user", "x")], [], temperature=0, seed=0).content == "ok"
    assert slept == [1, 2]


def test_chat_gives_up_after_retries_with_hint() -> None:
    slept: list[float] = []

    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    llm = llm_with(handler, retry_delays=(1, 2), sleep=slept.append)
    with pytest.raises(LLMUnavailable, match="ollama serve"):
        llm.chat([Message("user", "x")], [], temperature=0, seed=0)
    assert slept == [1, 2]


def test_digest_fails_fast_without_retrying() -> None:
    slept: list[float] = []

    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMUnavailable):
        llm_with(handler, retry_delays=(1, 2), sleep=slept.append).digest()
    assert slept == []


def test_chat_disables_thinking_mode() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        return completion({"role": "assistant", "content": "ok"})

    llm_with(handler).chat([Message("user", "x")], [], temperature=0, seed=0)
    # Thinking models (qwen3) would otherwise spend ~1k hidden tokens per turn.
    assert seen["reasoning_effort"] == "none"
