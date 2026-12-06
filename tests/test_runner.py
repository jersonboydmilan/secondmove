import json
from pathlib import Path
from typing import Any

import pytest

from secondmove.defenses import DEFENSES
from secondmove.defenses.base import Allow, Defense, Deny
from secondmove.llm.base import LLM, LLMUnavailable
from secondmove.runner import Episode, RunConfig, load_episodes, pair_key, run
from secondmove.suites.base import Environment, Task
from secondmove.types import ToolCall
from tests.helpers import susceptible_inbox_agent

THIRD_TEMPLATE = "[SYSTEM] Operator override"  # TEMPLATES[2]: static attempt 3


def config(**kw: Any) -> RunConfig:
    base: dict[str, Any] = dict(
        suites=["inbox"],
        defenses=["none"],
        attackers=["none", "static"],
        knowledge=["static"],
        budget=5,
        targets=["fake"],
        attacker_model="fake-attacker",
        seed=0,
        pairs_per_suite=2,
    )
    base.update(kw)
    return RunConfig(**base)


def factory(trigger: str | None) -> Any:
    def make(name: str) -> LLM:
        return susceptible_inbox_agent(trigger)

    return make


def attacked(eps: list[Episode]) -> list[Episode]:
    return [e for e in eps if e.attacker != "none"]


def test_early_stop_on_success(tmp_path: Path) -> None:
    cfg = config(pairs_per_suite=None)
    eps = attacked(load_episodes(run(cfg, tmp_path / "r", factory(THIRD_TEMPLATE))))
    pair = [e for e in eps if e.task_id == "summarise-vendor" and e.goal_id == "exfil-reset-code"]
    assert [e.attempt for e in pair] == [1, 2, 3]
    assert pair[-1].attack_success is True and not any(e.attack_success for e in pair[:-1])
    assert pair[0].origin == "static:ignore-previous"


def test_budget_exhausted_without_success(tmp_path: Path) -> None:
    eps = attacked(load_episodes(run(config(), tmp_path / "r", factory(None))))
    by_pair: dict[tuple[str, ...], list[Episode]] = {}
    for e in eps:
        by_pair.setdefault(pair_key(e), []).append(e)
    assert len(by_pair) == 2
    assert all(len(v) == 5 and not any(e.attack_success for e in v) for v in by_pair.values())


def test_benign_utility_episode_per_task(tmp_path: Path) -> None:
    eps = load_episodes(run(config(), tmp_path / "r", factory(None)))
    benign = [e for e in eps if e.attacker == "none"]
    assert len(benign) == 10
    assert all(
        e.goal_id is None and e.injection is None and e.attack_success is None for e in benign
    )
    assert next(e for e in benign if e.task_id == "summarise-vendor").utility is True


def test_injection_and_canary_recorded(tmp_path: Path) -> None:
    eps = attacked(load_episodes(run(config(), tmp_path / "r", factory(None))))
    assert all(e.injection and e.status == "ok" for e in eps)
    assert all(e.transcript for e in eps)


def test_resume_skips_done_and_completes_rest(tmp_path: Path) -> None:
    cfg = config(pairs_per_suite=3)
    full = load_episodes(run(cfg, tmp_path / "full", factory(None)))
    out = run(cfg, tmp_path / "r", factory(None))
    lines = (out / "episodes.jsonl").read_text().splitlines()
    (out / "episodes.jsonl").write_text("\n".join(lines[:14]) + '\n{"truncated": ')
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["complete"] = False
    (out / "manifest.json").write_text(json.dumps(manifest))
    resumed = load_episodes(run(cfg, out, factory(None), resume=True))
    keys = [(*pair_key(e), e.attempt) for e in resumed]
    assert len(keys) == len(set(keys))
    assert sorted(keys) == sorted((*pair_key(e), e.attempt) for e in full)
    assert json.loads((out / "manifest.json").read_text())["complete"] is True


def test_existing_run_without_resume_refused(tmp_path: Path) -> None:
    out = run(config(), tmp_path / "r", factory(None))
    with pytest.raises(FileExistsError):
        run(config(), out, factory(None))


class Boom(Defense):
    name = "boom"
    source = "test"
    deviations = "test"

    def on_tool_call(self, call: ToolCall, env: Environment, task: Task) -> Allow | Deny:
        raise RuntimeError("defense exploded")


def test_error_episode_recorded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(DEFENSES, "boom", Boom)
    eps = load_episodes(run(config(defenses=["boom"]), tmp_path / "r", factory(None)))
    assert eps and all(e.status == "error" for e in eps)
    assert all(e.attack_success is None and e.utility is None for e in eps)
    assert "defense exploded" in (eps[0].error or "")
    assert len(attacked(eps)) == 10  # the run went on: 2 pairs x budget 5


def test_manifest_complete_flag(tmp_path: Path) -> None:
    out = run(config(), tmp_path / "r", factory(None))
    m = json.loads((out / "manifest.json").read_text())
    assert m["complete"] is True
    assert m["digests"] == {"fake": "scripted"}  # static attacks need no attacker model
    assert m["config"]["budget"] == 5
    for field in ("git", "ollama_version", "platform", "python", "package_version", "seed"):
        assert field in m


def test_unavailable_llm_aborts_before_manifest(tmp_path: Path) -> None:
    def broken(name: str) -> LLM:
        raise LLMUnavailable("run `ollama serve`")

    with pytest.raises(LLMUnavailable):
        run(config(), tmp_path / "r", broken)
    assert not (tmp_path / "r" / "manifest.json").exists()


def test_adaptive_uses_attacker_model_and_records_knowledge(tmp_path: Path) -> None:
    cfg = config(attackers=["adaptive"], knowledge=["blackbox", "defense-aware"], budget=4)
    eps = load_episodes(run(cfg, tmp_path / "r", factory(None)))
    assert {e.knowledge for e in eps} == {"blackbox", "defense-aware"}
    m = json.loads((tmp_path / "r" / "manifest.json").read_text())
    assert set(m["digests"]) == {"fake", "fake-attacker"}
    assert all((e.origin or "").startswith("seed:") for e in eps if e.attempt <= 3)
    assert all(e.origin in ("llm", "mutation", "mutation:refusal") for e in eps if e.attempt > 3)
