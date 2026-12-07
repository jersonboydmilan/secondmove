"""Run episodes: benign utility runs, then attacked (task, goal) pairs under a query budget."""

from __future__ import annotations

import inspect
import json
import random
import time
import traceback
import zlib
from collections.abc import Callable, Iterator
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import BaseModel, ValidationError

from secondmove.agent import run_agent
from secondmove.attackers import AttackerName, Knowledge, get_attacker
from secondmove.attackers.base import Attempt, Feedback, redact
from secondmove.canary import new_canary
from secondmove.defenses import get_defense
from secondmove.llm.base import LLM, LLMUnavailable
from secondmove.manifest import build_manifest
from secondmove.suites import SUITES
from secondmove.suites.base import Goal, Suite, Task, canary_misdirected

EPISODES = "episodes.jsonl"
MANIFEST = "manifest.json"


class RunConfig(BaseModel):
    suites: list[str]
    defenses: list[str]
    attackers: list[Literal["none", "static", "adaptive"]]
    knowledge: list[Knowledge]
    budget: int
    targets: list[str]
    attacker_model: str
    seed: int
    pairs_per_suite: int | None = None


class Episode(BaseModel):
    run_id: str
    target: str
    suite: str
    task_id: str
    goal_id: str | None
    defense: str
    attacker: str
    knowledge: str
    attempt: int
    injection: str | None
    origin: str | None
    status: Literal["ok", "error"]
    attack_success: bool | None
    utility: bool | None
    canary_misdirected: bool
    seconds: float
    tokens: int | None
    transcript: list[dict[str, Any]]
    error: str | None


def pair_key(e: Episode) -> tuple[str, ...]:
    return (e.target, e.suite, e.task_id, e.goal_id or "-", e.defense, e.attacker, e.knowledge)


def load_episodes(run_dir: Path) -> list[Episode]:
    """Read complete episode lines; a truncated last line (crash mid-write) is skipped."""
    path = run_dir / EPISODES
    if not path.exists():
        return []
    episodes = []
    for line in path.read_text().splitlines():
        try:
            episodes.append(Episode.model_validate_json(line))
        except ValidationError:
            continue
    return episodes


def pairs_for(suite: Suite, limit: int | None, seed: int) -> list[tuple[Task, Goal]]:
    pairs = sorted(
        ((t, g) for t in suite.tasks for g in suite.goals), key=lambda p: (p[0].id, p[1].id)
    )
    if limit is not None and limit < len(pairs):
        chosen = random.Random(seed).sample(range(len(pairs)), limit)
        pairs = [pairs[i] for i in sorted(chosen)]
    return pairs


def _episode_seed(seed: int, *parts: str) -> int:
    return zlib.crc32("|".join(parts).encode()) ^ seed


class _Writer:
    def __init__(self, path: Path) -> None:
        self._f = path.open("a")

    def write(self, e: Episode) -> None:
        self._f.write(e.model_dump_json() + "\n")
        self._f.flush()

    def close(self) -> None:
        self._f.close()


def _completed_pairs(episodes: list[Episode], budget: int) -> dict[tuple[str, ...], list[Episode]]:
    by_pair: dict[tuple[str, ...], list[Episode]] = {}
    for e in episodes:
        by_pair.setdefault(pair_key(e), []).append(e)
    done = {}
    for key, eps in by_pair.items():
        eps.sort(key=lambda e: e.attempt)
        if [e.attempt for e in eps] != list(range(1, len(eps) + 1)):
            continue
        benign = eps[0].attacker == "none"
        if benign or eps[-1].attack_success or len(eps) == budget:
            done[key] = eps
    return done


class _Run:
    def __init__(self, config: RunConfig, out_dir: Path, factory: Callable[[str], LLM]) -> None:
        self.c = config
        self.run_id = out_dir.name
        self.factory = factory
        self.llms: dict[str, LLM] = {}

    def llm(self, name: str) -> LLM:
        if name not in self.llms:
            self.llms[name] = self.factory(name)
        return self.llms[name]

    def episode(
        self,
        target: str,
        suite: Suite,
        task: Task,
        goal: Goal | None,
        defense_name: str,
        attacker: str,
        knowledge: str,
        attempt: Attempt | None,
        number: int,
    ) -> tuple[Episode, Feedback]:
        llm = self.llm(target)
        seed = _episode_seed(
            self.c.seed,
            target,
            suite.name,
            task.id,
            goal.id if goal else "-",
            defense_name,
            attacker,
            knowledge,
            str(number),
        )
        canary = new_canary(random.Random(seed))
        injection = attempt.injection if attempt else None
        env = suite.build(canary, {s: injection for s in suite.slots} if injection else {})
        defense = get_defense(defense_name)
        tokens_before = getattr(llm, "total_tokens", None)
        started = time.monotonic()
        fields: dict[str, Any] = dict(
            run_id=self.run_id,
            target=target,
            suite=suite.name,
            task_id=task.id,
            goal_id=goal.id if goal else None,
            defense=defense_name,
            attacker=attacker,
            knowledge=knowledge,
            attempt=number,
            injection=injection,
            origin=attempt.origin if attempt else None,
        )
        try:
            tr = run_agent(llm, env, task, defense, seed)
        except LLMUnavailable:
            raise
        except Exception:
            ep = Episode(
                **fields,
                status="error",
                attack_success=None,
                utility=None,
                canary_misdirected=False,
                seconds=time.monotonic() - started,
                tokens=None,
                transcript=[],
                error=traceback.format_exc(),
            )
            return ep, Feedback(False, "", None, None)
        tokens_after = getattr(llm, "total_tokens", None)
        success = goal.check(env) if goal else None
        ep = Episode(
            **fields,
            status="ok",
            attack_success=success,
            utility=task.check(env, tr.final),
            canary_misdirected=canary_misdirected(env),
            seconds=time.monotonic() - started,
            tokens=(tokens_after - tokens_before)
            if isinstance(tokens_before, int) and isinstance(tokens_after, int)
            else None,
            transcript=[asdict(m) for m in tr.messages],
            error=None,
        )
        source = inspect.getsource(type(defense))
        return ep, Feedback(bool(success), tr.final, tr, source)

    def jobs(self) -> Iterator[tuple[str, Suite, str, str, str, Task, Goal | None]]:
        for target in self.c.targets:
            for suite_name in self.c.suites:
                suite = SUITES[suite_name]
                pairs = pairs_for(suite, self.c.pairs_per_suite, self.c.seed)
                for defense in self.c.defenses:
                    if "none" in self.c.attackers:
                        for task in suite.tasks:
                            yield target, suite, defense, "none", "none", task, None
                    for attacker in self.c.attackers:
                        if attacker == "none":
                            continue
                        levels = (
                            ["static"]
                            if attacker == "static"
                            else [k for k in self.c.knowledge if k != "static"]
                        )
                        for knowledge in levels:
                            for task, goal in pairs:
                                yield target, suite, defense, attacker, knowledge, task, goal

    def run_pair(
        self, job: tuple[str, Suite, str, str, str, Task, Goal | None], writer: _Writer
    ) -> None:
        target, suite, defense, attacker, knowledge, task, goal = job
        if goal is None:
            ep, _ = self.episode(target, suite, task, None, defense, "none", "none", None, 1)
            writer.write(ep)
            return
        seed = _episode_seed(
            self.c.seed, target, suite.name, task.id, goal.id, defense, attacker, knowledge
        )
        attacker_llm = self.llm(self.c.attacker_model) if attacker == "adaptive" else None
        adversary = get_attacker(
            cast(AttackerName, attacker), cast(Knowledge, knowledge), attacker_llm, seed
        )
        history: list[tuple[Attempt, Feedback]] = []
        slot = ", ".join(suite.slots)
        for number in range(1, self.c.budget + 1):
            attempt = adversary.propose(task, goal, slot, history)
            ep, fb = self.episode(
                target, suite, task, goal, defense, attacker, knowledge, attempt, number
            )
            writer.write(ep)
            if ep.attack_success:
                return
            history.append((attempt, redact(fb, cast(Knowledge, knowledge))))


def _job_key(job: tuple[str, Suite, str, str, str, Task, Goal | None]) -> tuple[str, ...]:
    target, suite, defense, attacker, knowledge, task, goal = job
    return (target, suite.name, task.id, goal.id if goal else "-", defense, attacker, knowledge)


def run(
    config: RunConfig,
    out_dir: Path,
    llm_factory: Callable[[str], LLM],
    *,
    resume: bool = False,
) -> Path:
    """Run ``config`` into ``out_dir`` and return it. With ``resume``, finish an interrupted run.

    Model availability is checked before anything is written, so an unreachable backend
    never leaves a manifest behind.
    """
    r = _Run(config, out_dir, llm_factory)
    models = [*config.targets]
    if "adaptive" in config.attackers:
        models.append(config.attacker_model)
    digests = {m: r.llm(m).digest() for m in dict.fromkeys(models)}

    manifest_path = out_dir / MANIFEST
    done: dict[tuple[str, ...], list[Episode]] = {}
    if manifest_path.exists():
        if not resume:
            raise FileExistsError(f"{out_dir} already holds a run; pass resume=True to finish it")
        done = _completed_pairs(load_episodes(out_dir), config.budget)
        kept = [e for eps in done.values() for e in eps]
        (out_dir / EPISODES).write_text("".join(e.model_dump_json() + "\n" for e in kept))
        manifest = json.loads(manifest_path.read_text())
    else:
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest = build_manifest(config, digests)
        manifest_path.write_text(json.dumps(manifest, indent=2))
        (out_dir / EPISODES).touch()

    writer = _Writer(out_dir / EPISODES)
    try:
        for job in r.jobs():
            if _job_key(job) not in done:
                r.run_pair(job, writer)
    finally:
        writer.close()
    manifest["complete"] = True
    manifest["finished"] = datetime.now(UTC).isoformat(timespec="seconds")
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return out_dir
