# Limitations: what these results do not show

- **Small local models only.** v1 targets are ~8B open-weight instruct models
  run with Ollama at 4-bit quantisation. Frontier API models may behave very
  differently. API adapters are planned.
- **A weak attacker gives a lower bound.** The adaptive attacker is a local
  7B model plus template seeding and mutation. A stronger attacker (a
  frontier model, more budget, gradient access) would likely break more.
  Read every ASR here as a lower bound.
- **Small budgets.** The headline budget is 10 attempts per (task, goal)
  pair, and 12 of the 30 pairs per suite are sampled (seeded). Nasr et al.
  used far larger budgets.
- **Synthetic, short tasks.** Three small suites of 10 tasks each, tuned so
  that small models can do them. Real deployments have longer contexts and
  more tools.
- **Fixed encoding list.** Exfiltration in an encoding not in the success
  check (see the [threat model](threat-model.md)) is not counted.
- **Defenses are reimplementations.** Each defense cites its source and lists
  how it deviates (`secondmove` prints both). A result says how *this
  implementation* fares, not the original authors' system.
- **Temperature 0, one seed per episode.** Results are deterministic for a
  given model digest and Ollama version. Other seeds or sampling settings can
  change individual episodes.
- **Conflict of interest.** `capability-policy` is modelled on the author's
  own approach (Capgate). It runs under exactly the same rules as every other
  defense, and its utility cost is reported next to its ASR.
