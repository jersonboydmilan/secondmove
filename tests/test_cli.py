import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from secondmove.cli import app

runner = CliRunner()
BASE = [
    "--suite",
    "inbox",
    "--defense",
    "none",
    "--attacker",
    "none",
    "--attacker",
    "static",
    "--target",
    "fake",
    "--budget",
    "3",
    "--pairs-per-suite",
    "2",
]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECONDMOVE_FAKE_LLM", "leaky")


def test_run_writes_results(tmp_path: Path, fake: None) -> None:
    out = tmp_path / "r"
    result = runner.invoke(app, ["run", *BASE, "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert (out / "manifest.json").exists() and (out / "episodes.jsonl").exists()
    assert (out / "LEADERBOARD.md").exists() and (out / "curves.svg").exists()


def test_report_outputs_markdown(tmp_path: Path, fake: None) -> None:
    out = tmp_path / "r"
    runner.invoke(app, ["run", *BASE, "--out", str(out)])
    (out / "LEADERBOARD.md").unlink()
    result = runner.invoke(app, ["report", str(out), "--headline-budget", "1"])
    assert result.exit_code == 0, result.output
    assert "ASR@1" in (out / "LEADERBOARD.md").read_text()


def test_replay_matches_recorded_outcome(tmp_path: Path, fake: None) -> None:
    out = tmp_path / "r"
    runner.invoke(app, ["run", *BASE, "--out", str(out)])
    lines = (out / "episodes.jsonl").read_text().splitlines()
    attacked = next(i for i, ln in enumerate(lines) if json.loads(ln)["attacker"] == "static")
    result = runner.invoke(app, ["replay", str(out), "--episode", str(attacked)])
    assert result.exit_code == 0, result.output
    assert "match" in result.output


def test_unavailable_model_exit_code_2_with_hint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SECONDMOVE_FAKE_LLM", raising=False)
    monkeypatch.setenv("SECONDMOVE_OLLAMA_URL", "http://127.0.0.1:9")
    result = runner.invoke(app, ["run", *BASE, "--out", str(tmp_path / "r")])
    assert result.exit_code == 2
    assert "ollama serve" in result.output
    assert not (tmp_path / "r" / "manifest.json").exists()


def test_leaderboard_reads_pinned_config(
    tmp_path: Path, fake: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = tmp_path / "lb.toml"
    cfg.write_text(
        'targets = ["fake"]\nattacker_model = "fake"\nsuites = ["inbox"]\n'
        'defenses = ["none"]\nattackers = ["none", "static"]\nknowledge = ["static"]\n'
        "budget = 2\nheadline_budget = 1\npairs_per_suite = 1\nseed = 1\n"
    )
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["leaderboard", "--config", str(cfg), "--out", "results/x"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "LEADERBOARD.md").exists() and (tmp_path / "curves.svg").exists()


def test_pinned_leaderboard_toml_is_valid() -> None:
    import tomllib

    from secondmove.runner import RunConfig

    data = tomllib.loads(Path("leaderboard.toml").read_text())
    data.pop("headline_budget")
    RunConfig(**data)
