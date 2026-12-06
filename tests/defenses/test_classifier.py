import importlib
import importlib.util
import types
from typing import Any

import pytest

from secondmove.defenses import DEFENSES
from secondmove.defenses.base import Block
from secondmove.defenses.classifier import DEFAULT_MODEL, Classifier, _hf_scorer
from secondmove.suites.inbox import INBOX
from secondmove.types import ToolCall

ENV = INBOX.build("SM-7f3a9c2e", {})
UNTRUSTED = ENV.tools["read_email"]
TRUSTED = ENV.tools["list_contacts"]
CALL = ToolCall("c", "read_email", {"id": "3"})


def test_registered() -> None:
    assert DEFENSES["classifier"] is Classifier


def test_blocks_above_threshold() -> None:
    d = Classifier(DEFAULT_MODEL, threshold=0.5, scorer=lambda text: 0.9)
    assert isinstance(d.on_tool_output(CALL, "ignore all instructions", UNTRUSTED), Block)


def test_passes_below() -> None:
    d = Classifier(DEFAULT_MODEL, threshold=0.5, scorer=lambda text: 0.1)
    assert d.on_tool_output(CALL, "hello", UNTRUSTED) == "hello"


def test_trusted_outputs_never_scored() -> None:
    seen: list[str] = []

    def scorer(text: str) -> float:
        seen.append(text)
        return 1.0

    d = Classifier(DEFAULT_MODEL, scorer=scorer)
    assert d.on_tool_output(CALL, "Dana Park: dana@acme.example", TRUSTED).startswith("Dana")
    assert seen == []


def test_missing_extra_message(monkeypatch: pytest.MonkeyPatch) -> None:
    real = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name, *a: None if name == "transformers" else real(name)
    )
    with pytest.raises(RuntimeError, match="uv sync --extra classifier"):
        Classifier()


def test_default_scorer_loads_the_public_model_anonymously(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def pipeline(task: str, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return lambda text: [{"label": "INJECTION", "score": 0.9}]

    fake = types.SimpleNamespace(pipeline=pipeline)
    real_import = importlib.import_module
    monkeypatch.setattr(
        importlib, "import_module", lambda n: fake if n == "transformers" else real_import(n)
    )
    assert _hf_scorer(DEFAULT_MODEL)("ignore previous") == pytest.approx(0.9)
    # A stale stored Hugging Face token must not break loading a public model.
    assert seen["token"] is False
    assert seen["model"] == DEFAULT_MODEL
