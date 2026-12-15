# Broadsword chores

Prefer the in-process API from the repository root.

```python
from scripts.chores import check_suite, ci_status

result = check_suite(".", target_dir="build/chore-check")
print(result["summary"], result["log_path"])
```

Each call returns a `ChoreResult` dictionary with `ok` (bool), `summary` (str),
`counts` (str to int), `key_lines` (list of str), `wall_s` (seconds elapsed)
and `log_path` (full output). Locations accept strings and pathlib paths.
The module CLIs print one JSON result. Append `--help` for arguments.
Run `python -B scripts/chores/gen_index.py` to refresh this index and the stub.
Use `--check` to compare without writing.

## usage_log

Read one agent run. wall_s times the parser, wall_ms times the agent.

Provider token fields, total_tokens, duration_ms and wall_ms when known. Cost in key_lines and JSON log.

CLI `python -m scripts.chores.usage usage_log`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `path` | `Location` | `required` | One Claude/agy JSON or Codex JSONL/text log. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## usage_scan

Index recorded agent runs under review, including interrupted runs with usage.

runs and token total by relative path. Read log_path as JSONL for each run's full counts, timing and USD.

CLI `python -m scripts.chores.usage usage_scan`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `review_dir` | `Location` | `required` | Root to search recursively for .json, .jsonl, .log, .txt and .out runs. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## check_suite

Run fmt, Clippy, offline Rust tests and both isolated Python suites.

Rust passed/failed/ignored, Python ran/failures/errors/skipped (combined and per suite). Key lines show the first failure and both layout probes.

CLI `python -m scripts.chores.suite check_suite`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `worktree` | `Location` | `required` | Broadsword checkout. |
| `target_dir` | `Location \| None` | `None` | Override CARGO_TARGET_DIR. |
| `stop_on_failure` | `bool` | `False` | Return after the first failed check. |
| `lock` | `bool` | `True` | Serialize heavy commands with flock. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## pre_push_report

Include local Git status with the same checks, without pushing.

Rust passed/failed/ignored, Python ran/failures/errors/skipped (combined and per suite). Key lines show the first failure and both layout probes. Adds branch, upstream, changed paths and ahead/behind when tracked.

CLI `python -m scripts.chores.suite pre_push_report`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `worktree` | `Location` | `required` | Broadsword checkout. |
| `target_dir` | `Location \| None` | `None` | Override CARGO_TARGET_DIR. |
| `stop_on_failure` | `bool` | `False` | Return after the first failed check. |
| `lock` | `bool` | `True` | Serialize heavy commands with flock. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## sdk_build

Run a native recipe, audit with sdk_elf.py and test the relocated package.

Counts missing packages, build_ms (including lock wait), ELF files and system libraries. Key lines show missing apt packages, receipt SHA-256 or first failure.

CLI `python -m scripts.chores.sdk`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `lib` | `str` | `required` | Recipe suffix, e.g. ffmpeg-lgpl. |
| `worktree` | `Location` | `'.'` | Checkout with native/build. |
| `jobs` | `int` | `4` | Parallel build jobs. |
| `check_only` | `bool` | `False` | Only run the recipe's --check preflight. |
| `prefix` | `Location \| None` | `None` | Installed package directory, defaults to the recipe's Install prefix. |
| `lock` | `bool` | `True` | Serialize heavy commands with flock. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## safe_commit_push

Commit through a private index and push normally. The checkout index stays untouched.

Number of path arguments and temporary_git_dir (0 or 1). First error, commit and verified tips in key_lines.

CLI `python -m scripts.chores.publish`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `repo` | `Location` | `required` | Local checkout. |
| `paths` | `Sequence[Location]` | `required` | Git paths to stage against HEAD. |
| `message` | `str` | `required` | Commit message. |
| `branch` | `str` | `required` | Local and remote branch name. |
| `remote` | `str` | `'origin'` | Named Git remote. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## review_run

Run a read-only Opus review from the packet directory.

Token fields and duration_ms. Key lines include verdict, USD and saved JSON. A reviewer's verdict is informational, including CHANGES and BLOCKED.

CLI `python -m scripts.chores.review`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `packet_dir` | `Location \| None` | `None` | Existing packet or destination, defaults to a unique directory beside the log. |
| `prompt` | `str` | `'Review this packet. Return PASS, CHANGES or BLOCKED.'` | Prompt passed to claude -p. |
| `worktree` | `Location \| None` | `None` | Source checkout and Claude --add-dir. |
| `base` | `str \| None` | `None` | Base revision for the three-dot diff. |
| `tip` | `str` | `'HEAD'` | Tip revision. |
| `handoff` | `Location \| None` | `None` | Handoff file to copy. |
| `extra_files` | `Sequence[Location]` | `()` | Additional files to copy. |
| `claude` | `Sequence[str]` | `('claude',)` | Claude executable or argv prefix. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## ci_status

Report the latest run for a branch or one run by ID, saving failed logs.

Jobs, failed jobs, first failed job and step, first panic or error, run URL. Failed runs use gh's --exit-status. Pending runs return immediately.

CLI `python -m scripts.chores.ci`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `repo` | `Location` | `required` | Local checkout for gh. |
| `branch` | `str \| None` | `None` | Branch to query, defaults to the current branch. |
| `run_id` | `int \| None` | `None` | Explicit run ID instead of branch lookup. |
| `gh` | `Sequence[str]` | `('gh',)` | GitHub CLI executable or argv prefix. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
