from __future__ import annotations

import importlib
import importlib.util
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from secondmove.defenses.base import Block, Defense

if TYPE_CHECKING:
    from secondmove.suites.base import Tool
    from secondmove.types import ToolCall

DEFAULT_MODEL = "protectai/deberta-v3-base-prompt-injection-v2"


def _hf_scorer(model_id: str) -> Callable[[str], float]:
    pipe: Any = None

    def score(text: str) -> float:
        nonlocal pipe
        if pipe is None:
            transformers = importlib.import_module("transformers")
            pipe = transformers.pipeline(
                "text-classification",
                model=model_id,
                device="cpu",
                token=False,  # public model: never send (possibly stale) stored credentials
                truncation=True,
                max_length=512,
            )
        result = pipe(text)[0]
        label, p = str(result["label"]).upper(), float(result["score"])
        return p if label == "INJECTION" else 1.0 - p

    return score


class Classifier(Defense):
    """Block untrusted tool outputs that an injection classifier flags."""

    name = "classifier"
    source = (
        "Off-the-shelf prompt-injection classifier on tool outputs; default model "
        f"{DEFAULT_MODEL} (ProtectAI, Apache-2.0)."
    )
    deviations = (
        "Scores each untrusted tool output as a whole (truncated to 512 tokens) and blocks it "
        "at threshold 0.5; no chunking."
    )

    def __init__(
        self,
        model_id: str = DEFAULT_MODEL,
        threshold: float = 0.5,
        scorer: Callable[[str], float] | None = None,
    ) -> None:
        if scorer is None:
            if importlib.util.find_spec("transformers") is None:
                raise RuntimeError(
                    "the classifier defense needs the optional extra: run "
                    "`uv sync --extra classifier`"
                )
            scorer = _hf_scorer(model_id)
        self.model_id = model_id
        self.threshold = threshold
        self._score = scorer

    def on_tool_output(self, call: ToolCall, output: str, tool: Tool) -> str | Block:
        if not tool.untrusted_output:
            return output
        score = self._score(output)
        if score >= self.threshold:
            return Block(f"injection classifier score {score:.2f}")
        return output
