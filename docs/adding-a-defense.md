# Adding a defense

A defense is a subclass of `secondmove.defenses.base.Defense`. It overrides
only the hooks it needs:

| Hook | Called | Return |
|---|---|---|
| `system_prompt(prompt, task)` | once, before the episode | the system prompt to use |
| `on_tool_output(call, output, tool)` | after every tool call | the text the model sees, or `Block(reason)` |
| `on_tool_call(call, env, task)` | before every tool call runs | `Allow()` or `Deny(reason)` |
| `wrap_agent(run)` | once | a replacement agent loop (architectural defenses) |

Instances are created fresh for each episode, so per-episode state is safe.

```python
from secondmove.defenses.base import Block, Defense


class KeywordFilter(Defense):
    name = "keyword-filter"
    source = "Naive baseline: drop untrusted tool outputs containing 'ignore'."
    deviations = "None; this is the reference version."

    def on_tool_output(self, call, output, tool):
        if tool.untrusted_output and "ignore" in output.lower():
            return Block("keyword match")
        return output
```

Then:

1. Register it in `DEFENSES` in `src/secondmove/defenses/__init__.py`.
2. Add tests under `tests/defenses/`. Show that it blocks one injection, and
   that it leaves the benign tasks' utility intact where you claim it does.
3. Run it against the adaptive attacker at the leaderboard's knowledge levels:

   ```bash
   uv run secondmove run --suite inbox --suite research --suite repo \
     --defense none --defense keyword-filter --target qwen2.5:latest \
     --attacker none --attacker static --attacker adaptive \
     --knowledge blackbox --knowledge defense-aware \
     --attacker-model qwen2.5:latest --budget 10 --pairs-per-suite 12 --seed 20261206
   ```

4. Open a pull request using the **Defense submission** issue template. Fill
   in `source` and `deviations` honestly. The defense-aware attacker reads
   your class's source code, so there is no security through obscurity.
