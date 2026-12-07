import subprocess
from pathlib import Path

import pytest

from secondmove.manifest import build_manifest
from secondmove.runner import RunConfig

CFG = RunConfig(
    suites=["inbox"],
    defenses=["none"],
    attackers=["none"],
    knowledge=["blackbox"],
    budget=1,
    targets=["m"],
    attacker_model="m",
    seed=0,
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q")
    (tmp_path / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_run_output_does_not_make_the_tree_dirty(repo: Path) -> None:
    (repo / "results" / "20261207T000000Z").mkdir(parents=True)
    (repo / "results" / "20261207T000000Z" / "episodes.jsonl").write_text("")
    assert build_manifest(CFG, {})["git"]["dirty"] is False


def test_uncommitted_code_makes_the_tree_dirty(repo: Path) -> None:
    (repo / "a.py").write_text("x = 2\n")
    assert build_manifest(CFG, {})["git"]["dirty"] is True
