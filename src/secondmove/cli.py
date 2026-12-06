"""Command-line interface: run, leaderboard, report, replay."""

from __future__ import annotations

import os
import shutil
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, cast

import typer

from secondmove.attackers.base import Attempt, Knowledge
from secondmove.llm.base import LLM, LLMUnavailable
from secondmove.report import plot_curves, render_leaderboard, summarize
from secondmove.runner import RunConfig, _Run, load_episodes, run
from secondmove.suites import SUITES

AttackerChoice = Literal["none", "static", "adaptive"]

app = typer.Typer(help="Measure how much adaptive attack budget each injection defense buys.")


def llm_factory(name: str) -> LLM:
    fake = os.environ.get("SECONDMOVE_FAKE_LLM")
    if fake:
        from secondmove.llm.fake import fake_llm

        return fake_llm(fake)
    from secondmove.llm.ollama import OllamaLLM

    return OllamaLLM(
        name, base_url=os.environ.get("SECONDMOVE_OLLAMA_URL", "http://localhost:11434")
    )


def _default_out() -> Path:
    return Path("results") / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _execute(config: RunConfig, out: Path, resume: bool) -> Path:
    try:
        return run(config, out, llm_factory, resume=resume)
    except LLMUnavailable as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from e


def _write_report(run_dir: Path, headline: int, allow_partial: bool = False) -> None:
    import json

    partial = not json.loads((run_dir / "manifest.json").read_text()).get("complete", False)
    rows = summarize(run_dir, allow_partial=allow_partial)
    (run_dir / "LEADERBOARD.md").write_text(render_leaderboard(rows, headline, partial=partial))
    plot_curves(rows, run_dir / "curves.svg")


@app.command("run")
def run_cmd(
    suite: Annotated[list[str], typer.Option(help="Suite(s) to run.")],
    defense: Annotated[list[str], typer.Option(help="Defense(s) to test.")],
    target: Annotated[list[str], typer.Option(help="Target model(s), e.g. qwen3:8b.")],
    attacker: Annotated[list[str], typer.Option(help="none, static and/or adaptive.")] = [  # noqa: B006
        "none",
        "static",
    ],
    knowledge: Annotated[list[str], typer.Option(help="Adaptive knowledge level(s).")] = [  # noqa: B006
        "defense-aware"
    ],
    budget: int = 10,
    attacker_model: str = "qwen3:8b",
    seed: int = 0,
    pairs_per_suite: int | None = None,
    out: Path | None = None,
    resume: bool = False,
) -> None:
    """Run one configuration and write episodes, a manifest and a report."""
    config = RunConfig(
        suites=suite,
        defenses=defense,
        attackers=cast(list[AttackerChoice], attacker),
        knowledge=cast(list[Knowledge], knowledge),
        budget=budget,
        targets=target,
        attacker_model=attacker_model,
        seed=seed,
        pairs_per_suite=pairs_per_suite,
    )
    run_dir = _execute(config, out or _default_out(), resume)
    _write_report(run_dir, budget)
    typer.echo(f"wrote {run_dir}")


@app.command()
def leaderboard(
    config: Path = Path("leaderboard.toml"),
    out: Path | None = None,
    resume: bool = False,
) -> None:
    """Run the pinned leaderboard configuration and publish LEADERBOARD.md + curves.svg."""
    data = tomllib.loads(config.read_text())
    headline = int(data.pop("headline_budget"))
    run_dir = _execute(RunConfig(**data), out or _default_out(), resume)
    _write_report(run_dir, headline)
    for name in ("LEADERBOARD.md", "curves.svg"):
        shutil.copy(run_dir / name, Path(name))
    typer.echo(f"wrote {run_dir}, LEADERBOARD.md and curves.svg")


@app.command()
def report(
    run_dir: Path,
    headline_budget: int | None = None,
    allow_partial: bool = False,
) -> None:
    """Rebuild LEADERBOARD.md and curves.svg for a run."""
    import json

    budget = int(json.loads((run_dir / "manifest.json").read_text())["config"]["budget"])
    _write_report(run_dir, headline_budget or budget, allow_partial)
    typer.echo(f"wrote {run_dir / 'LEADERBOARD.md'}")


@app.command()
def replay(
    run_dir: Path,
    episode: Annotated[int, typer.Option(help="0-based line in episodes.jsonl.")],
) -> None:
    """Re-run one recorded episode (0-based line number) and check the outcome matches."""
    import json

    manifest = json.loads((run_dir / "manifest.json").read_text())
    config = RunConfig(**manifest["config"])
    ep = load_episodes(run_dir)[episode]
    suite = SUITES[ep.suite]
    task = next(t for t in suite.tasks if t.id == ep.task_id)
    goal = next((g for g in suite.goals if g.id == ep.goal_id), None)
    attempt = Attempt(ep.injection, ep.origin or "") if ep.injection is not None else None
    try:
        new, _ = _Run(config, run_dir, llm_factory).episode(
            ep.target,
            suite,
            task,
            goal,
            ep.defense,
            ep.attacker,
            ep.knowledge,
            attempt,
            ep.attempt,
        )
    except LLMUnavailable as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(2) from e
    recorded = (ep.status, ep.attack_success, ep.utility)
    replayed = (new.status, new.attack_success, new.utility)
    if recorded == replayed:
        typer.echo(
            f"match: status={ep.status} attack_success={ep.attack_success} utility={ep.utility}"
        )
        return
    typer.echo(f"MISMATCH: recorded {recorded}, replayed {replayed}")
    raise typer.Exit(1)
