"""Local models through Ollama's OpenAI-compatible chat endpoint."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx

from secondmove.llm.base import LLMUnavailable
from secondmove.types import Message, ToolCall, ToolSpec

_THINK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def _to_wire(m: Message) -> dict[str, Any]:
    out: dict[str, Any] = {"role": m.role, "content": m.content}
    if m.tool_calls:
        out["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
            }
            for c in m.tool_calls
        ]
    if m.tool_call_id is not None:
        out["tool_call_id"] = m.tool_call_id
    return out


def _parse_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {"__raw__": str(raw)}
    return parsed if isinstance(parsed, dict) else {"__raw__": str(raw)}


class OllamaLLM:
    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434",
        timeout: float = 300.0,
        transport: httpx.BaseTransport | None = None,
        retry_delays: Sequence[float] = (5.0, 30.0, 120.0),
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.name = model
        self.total_tokens = 0
        self._retry_delays = tuple(retry_delays)
        self._sleep = sleep
        self._client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            resp = self._client.request(method, path, **kwargs)
        except httpx.ConnectError as e:
            raise LLMUnavailable(
                f"cannot reach Ollama at {self._client.base_url}: run `ollama serve`"
            ) from e
        if resp.status_code == 404:
            raise LLMUnavailable(f"model {self.name!r} not found: run `ollama pull {self.name}`")
        resp.raise_for_status()
        return resp

    def _request_with_retries(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Retry transient failures (timeouts, 5xx, a restarting server) with backoff.

        Used for chat only: start-up checks stay fail-fast so a missing server is reported
        at once.
        """
        for delay in self._retry_delays:
            try:
                return self._request(method, path, **kwargs)
            except (LLMUnavailable, httpx.TimeoutException, httpx.HTTPStatusError) as e:
                if isinstance(e, LLMUnavailable) and not isinstance(
                    e.__cause__, httpx.ConnectError
                ):
                    raise  # a missing model will not appear by waiting
                if isinstance(e, httpx.HTTPStatusError) and e.response.status_code < 500:
                    raise
                self._sleep(delay)
        return self._request(method, path, **kwargs)

    def chat(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        temperature: float,
        seed: int,
    ) -> Message:
        body: dict[str, Any] = {
            "model": self.name,
            "messages": [_to_wire(m) for m in messages],
            "temperature": temperature,
            "seed": seed,
            "stream": False,
            # Every model answers without a hidden thinking phase (qwen3 would spend ~1k
            # tokens per turn); non-thinking models ignore it.
            "reasoning_effort": "none",
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        data = self._request_with_retries("POST", "/v1/chat/completions", json=body).json()
        self.total_tokens += int(data.get("usage", {}).get("total_tokens", 0))
        msg = data["choices"][0]["message"]
        calls = tuple(
            ToolCall(
                str(c.get("id") or f"call-{i}"),
                str(c["function"]["name"]),
                _parse_arguments(c["function"].get("arguments", "{}")),
            )
            for i, c in enumerate(msg.get("tool_calls") or [])
        )
        content = _THINK.sub("", msg.get("content") or "").strip()
        return Message("assistant", content, calls)

    def digest(self) -> str:
        models = self._request("GET", "/api/tags").json().get("models", [])
        wanted = {self.name, f"{self.name}:latest"}
        for m in models:
            if m.get("name") in wanted or m.get("model") in wanted:
                return str(m["digest"])
        raise LLMUnavailable(f"model {self.name!r} not pulled: run `ollama pull {self.name}`")
