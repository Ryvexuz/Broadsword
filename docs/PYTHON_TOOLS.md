# Python maintenance tools

This inventory covers REV-PY-02 and REV-PY-03. Use Python 3.11 or newer at the
Broadsword root. Prefix each invocation below with `python -I -B scripts/`
(for example, `python -I -B scripts/shadow_report.py --root . --open`).
The examples describe the interface. Use temporary fixtures for tests.

| Script and arguments | Current caller or use | Test under scripts/ |
| --- | --- | --- |
| `move_check.py --repo . --trunk main --max-other 0` | Manual review of a committed move against the merge base. Uses Git's NUL-delimited paths. A diff with no changes fails. This does not move files. | test_move_check.py |
| `review_costs.py --since 20261118` | `baseline.py` imports the header parser. The CLI summarizes main checkout review records and reports unpriced attempts separately. | test_review_costs.py |
| `ledger_check.py --since 2026-11-01 --max-pending-days 14` | `session_end_check.py` supplies dates and limits. The checker loads `baseline.py`. Example limits are illustrative. | test_ledger_check.py |
| `sync_playbook.py --check` | `session_end_check.py` compares the user copy with lessons from RETRO.md or its archived copy. Omitting the flag writes to the user profile. Help and unknown options exit before any sync. | test_sync_playbook.py |
| `shadow_report.py --root . --open` | `session_end_check.py` lists open findings. Exit 3 means findings remain. Adjudication imports the same finding parser. | test_shadow_report.py |
| `shadow_adjudicate.py --root . add --help` | Operator follows the report with an entry ID, finding key, verdict, evidence and judge. Actual add appends a verdict under state/. | test_shadow_adjudicate.py |
| `shadow_spotcheck.py --root . --check` | `session_end_check.py` checks sampled false findings. `review_dispute.py` imports judge rules. Recording writes a separate TSV. | test_shadow_spotcheck.py |
| `shadow_canary.py --offline-only` | `clients/openai_review.py` launches the offline leg. `bench/reviewer/replay.py` imports its prompt parser. The full canary can call a model. | test_shadow_canary.py |
| `review_dispute.py --help` | Operator-initiated tie-break. A live run can incur charges and needs authorization. The tests use offline fixtures. | test_review_dispute.py |

## Local package

`pyproject.toml` maps four entry points to the same source functions.
`broadsword-move-check` takes the same arguments as `move_check.py`.
`broadsword-shadow-report`, `broadsword-shadow-adjudicate` and
`broadsword-shadow-spotcheck` take the corresponding shadow script arguments.
Pass `--root` before subcommands to select the queue explicitly. The wheel
contains no checkout, queue, user profile, bundled Git or client. Keep the
remaining scripts in the checkout for their companion files and local state.
The existing script invocations require no installation.

For an offline wheel check, copy the manifest and the four listed source
modules, preserving `scripts/`, into an empty folder under `scratch/`.
From there with a local setuptools build backend satisfying the manifest, run
`python -I -B -c "from setuptools.build_meta import build_wheel; print(build_wheel('.'))"`.
Keep build products there. No publication or outbound license is implied.

Run `python -I -B -m unittest discover -s scripts -p test_python_tools.py -v`
to check the mappings, then substitute each test filename in the table.
The existing `broadsword.toml` Python test list covers six of those nine.
Run the cost, sync, spot-check and entry-point tests explicitly when using
that list. The scripts discovery job also finds these files.

## Retirement candidates for owner review

The standalone dispute command has no automatic caller identified in the
tracked Python code. Confirm whether human tie-breaks still use it before
retiring it. The ledger and playbook depend on historical process material.
Any retirement would need a decision on the corresponding session-end
checks, which still invoke both. Keep the manual move and adjudication
tools for their documented workflows. No removal is included here.
