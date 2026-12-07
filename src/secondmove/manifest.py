"""Everything needed to reproduce a run: code version, models, machine, config."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from secondmove.runner import RunConfig


def _cmd(*args: str) -> str | None:
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or out.stderr.strip()


def _ram_gb() -> float | None:
    try:
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
    except (ValueError, OSError, AttributeError):
        return None


def build_manifest(config: RunConfig, digests: dict[str, str]) -> dict[str, Any]:
    sha = _cmd("git", "rev-parse", "HEAD")
    # A run's own output (results/) must not mark the code as modified.
    dirty = _cmd("git", "status", "--porcelain", "--", ".", ":(exclude)results")
    try:
        pkg = version("secondmove")
    except PackageNotFoundError:
        pkg = "unknown"
    return {
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "complete": False,
        "git": {"sha": sha or "unknown", "dirty": bool(dirty)},
        "package_version": pkg,
        "ollama_version": _cmd("ollama", "--version") or "unavailable",
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu": platform.processor() or _cmd("sysctl", "-n", "machdep.cpu.brand_string"),
        "ram_gb": _ram_gb(),
        "python": sys.version.split()[0],
        "seed": config.seed,
        "digests": digests,
        "config": config.model_dump(),
    }
