# Python maintenance tools

Use Python 3.11 or newer at the
Broadsword root. Prefix each invocation below with `python -I -B scripts/`
(for example, `python -I -B scripts/move_check.py --help`).
The examples describe the interface. Use temporary fixtures for tests.

| Script and arguments | Current caller or use | Test under scripts/ |
| --- | --- | --- |
| `move_check.py --repo . --trunk main --max-other 0` | Manual review of a committed move against the merge base. Uses Git's NUL-delimited paths. A diff with no changes fails. This does not move files. | test_move_check.py |
| `review_costs.py --since 20261118` | `baseline.py` imports the header parser. The CLI summarizes main checkout review records and reports unpriced attempts separately. | test_review_costs.py |
| `shadow_canary.py --offline-only` | `clients/openai_review.py` launches the offline leg. `bench/reviewer/replay.py` imports its prompt parser. The full canary can call a model. | test_shadow_canary.py |

## Local package

`pyproject.toml` exposes `move_check.py` as `broadsword-move-check`. The scripts also run directly from this checkout.
