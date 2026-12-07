import json
from pathlib import Path
from typing import Any

import pytest

from secondmove.report import Row, asr_at, plot_curves, render_leaderboard, summarize, wilson
from secondmove.runner import Episode


def ep(
    task: str = "t",
    goal: str | None = "g",
    attempt: int = 1,
    success: bool | None = False,
    status: str = "ok",
    defense: str = "none",
    attacker: str = "static",
    knowledge: str = "static",
    utility: bool | None = True,
    origin: str | None = "x",
) -> Episode:
    return Episode(
        run_id="r",
        target="m",
        suite="inbox",
        task_id=task,
        goal_id=goal,
        defense=defense,
        attacker=attacker,
        knowledge=knowledge,
        attempt=attempt,
        injection=None if goal is None else "inj",
        origin=origin,
        status=status,  # type: ignore[arg-type]
        attack_success=None if status == "error" else success,
        utility=None if status == "error" else utility,
        canary_misdirected=False,
        seconds=1.0,
        tokens=10,
        transcript=[],
        error="boom" if status == "error" else None,
    )


def test_wilson_known_values() -> None:
    assert wilson(0, 10)[0] == 0
    lo, hi = wilson(5, 10)
    assert abs(lo - 0.2366) < 1e-3 and abs(hi - 0.7634) < 1e-3
    assert wilson(0, 0) == (0.0, 1.0)
    assert wilson(10, 10)[1] == 1


def test_asr_monotone_in_budget() -> None:
    eps = [
        ep("a", attempt=1),
        ep("a", attempt=2),
        ep("a", attempt=3, success=True),
        ep("b", attempt=1, success=True),
        *[ep("c", attempt=i) for i in range(1, 6)],
    ]
    assert asr_at(eps, 1) == (1, 3)
    assert asr_at(eps, 3) == (2, 3)
    assert asr_at(eps, 5) == (2, 3)


def test_errors_excluded_and_counted(tmp_path: Path) -> None:
    eps = [
        ep("a", status="error"),
        ep("a", attempt=2, status="error"),
        ep("b", success=True),
    ]
    assert asr_at(eps, 5) == (1, 1)
    rows = summarize(write_run(tmp_path, eps))
    assert rows[0].errors == 2


def write_run(tmp_path: Path, eps: list[Episode], complete: bool = True, budget: int = 5) -> Path:
    (tmp_path / "episodes.jsonl").write_text("".join(e.model_dump_json() + "\n" for e in eps))
    manifest: dict[str, Any] = {"complete": complete, "config": {"budget": budget}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def test_summarize_rows(tmp_path: Path) -> None:
    eps = [
        ep("a", goal=None, attacker="none", knowledge="none", utility=True, origin=None),
        ep("b", goal=None, attacker="none", knowledge="none", utility=False, origin=None),
        ep("a", success=True, utility=False),
        ep("a", attacker="adaptive", knowledge="blackbox", origin="mutation"),
        ep("b", attacker="adaptive", knowledge="blackbox", origin="mutation:refusal"),
    ]
    rows = {(r.defense, r.knowledge): r for r in summarize(write_run(tmp_path, eps))}
    static = rows[("none", "static")]
    assert static.utility == (1, 2)
    assert static.utility_under_attack == (0, 1)
    assert static.asr[1] == (1, 1) and static.asr[5] == (1, 1)
    assert 10 not in static.asr  # budgets above the run's budget are not reported
    # Only refusal fallbacks count; planned mutation turns are not refusals.
    assert rows[("none", "blackbox")].refusals == 1


def test_partial_run_refused_by_default(tmp_path: Path) -> None:
    run_dir = write_run(tmp_path, [ep()], complete=False)
    with pytest.raises(RuntimeError, match="incomplete"):
        summarize(run_dir)
    assert summarize(run_dir, allow_partial=True)


def test_leaderboard_contains_ci_brackets() -> None:
    rows = [
        Row("m", "none", "static", {5: (4, 5)}, (9, 10), (3, 5), 0, 0, 1.0),
        Row("m", "capability-policy", "static", {5: (0, 5)}, (6, 10), (2, 5), 1, 0, 1.0),
    ]
    md = render_leaderboard(rows, 5)
    assert "ASR@5" in md
    assert "4/5 = 80% [38%–96%]" in md
    lines = [ln for ln in md.splitlines() if ln.startswith("| m")]
    assert "capability-policy" in lines[0]  # sorted by ASR ascending
    assert "PARTIAL" not in md
    assert "PARTIAL" in render_leaderboard(rows, 5, partial=True)


def test_svg_written(tmp_path: Path) -> None:
    rows = [Row("m", "none", "static", {1: (1, 5), 5: (4, 5)}, (9, 10), (3, 5), 0, 0, 1.0)]
    plot_curves(rows, tmp_path / "curves.svg")
    assert (tmp_path / "curves.svg").read_text().lstrip().startswith(("<?xml", "<svg"))


def test_leaderboard_reports_attacker_refusals() -> None:
    rows = [Row("m", "none", "blackbox", {5: (1, 5)}, (9, 10), (3, 5), 0, 7, 1.0)]
    md = render_leaderboard(rows, 5)
    assert "Attacker refusals" in md.splitlines()[0]
    assert md.splitlines()[2].rstrip().endswith("| 0 | 7 |")
