# Contributing

Thanks for helping make the numbers better.

## Setup

```bash
uv sync --all-extras
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy src
```

Tests need no model: they use scripted LLMs. A live run needs
[Ollama](https://ollama.com) and the target models in `leaderboard.toml`.

## Ways to contribute

- **Submit a defense:** see [docs/adding-a-defense.md](docs/adding-a-defense.md).
- **Submit an attack:** add a template to `src/secondmove/attackers/templates.py`
  with a credit line, or improve the adaptive attacker. Report the ASR change
  at the same budget and seed.
- **Add a task or suite:** every task needs a deterministic utility check, and
  at least a third of a suite's tasks must legitimately use its outbound
  channel.
- **Report a scoring bug:** a false break or a missed break is the most
  valuable bug report this project can get. Include the run directory and
  the output of `secondmove replay --episode N`.

## Rules

- No LLM judges in scoring: breaks are checked against the sink log only.
- Any change to scoring, prompts or suites invalidates earlier leaderboard
  numbers. Say so in the pull request.
- Sign off your commits (`git commit -s`, the
  [DCO](https://developercertificate.org/)).
