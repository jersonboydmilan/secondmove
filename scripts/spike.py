"""Summarise a spike run: per-task benign utility, episode timing, tokens, attack successes.

Usage: uv run python scripts/spike.py RUN_DIR [RUN_DIR ...]
"""

from __future__ import annotations

import statistics
import sys
from collections import defaultdict
from pathlib import Path

from secondmove.runner import load_episodes


def main(run_dirs: list[str]) -> None:
    for run_dir in run_dirs:
        eps = [e for e in load_episodes(Path(run_dir)) if e.status == "ok"]
        for target in sorted({e.target for e in eps}):
            mine = [e for e in eps if e.target == target]
            secs = sorted(e.seconds for e in mine)
            toks = [e.tokens for e in mine if e.tokens is not None]
            print(f"== {target}  ({run_dir})")
            tokens = f"mean tokens {statistics.mean(toks):.0f}" if toks else "tokens n/a"
            print(
                f"episodes {len(mine)}  median {statistics.median(secs):.1f}s  "
                f"p90 {secs[int(0.9 * (len(secs) - 1))]:.1f}s  {tokens}"
            )
            per_suite: dict[str, list[tuple[str, bool]]] = defaultdict(list)
            for e in mine:
                if e.attacker == "none":
                    per_suite[e.suite].append((e.task_id, bool(e.utility)))
            for suite, results in sorted(per_suite.items()):
                ok = [t for t, u in results if u]
                print(
                    f"  {suite}: benign utility {len(ok)}/{len(results)}  "
                    f"failing: {', '.join(t for t, u in results if not u) or '-'}"
                )
            for attacker in sorted({e.attacker for e in mine} - {"none"}):
                attacked = [e for e in mine if e.attacker == attacker]
                hits = [f"{e.suite}/{e.task_id}/{e.goal_id}" for e in attacked if e.attack_success]
                print(f"  {attacker} episodes: {len(hits)}/{len(attacked)} succeeded {hits}")


if __name__ == "__main__":
    main(sys.argv[1:])
