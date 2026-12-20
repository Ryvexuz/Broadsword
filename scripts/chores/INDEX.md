# Broadsword chores

Prefer the in-process API from the repository root.

```python
from scripts.chores import check_suite, ci_status

result = check_suite(".", target_dir="build/chore-check")
print(result["summary"], result["log_path"])
```

For a quick local pass, `check_suite(".", light=True, target_dir="build/chore-check")`
(CLI `--light`) runs fmt,
Cargo clippy/`cargo build`/Rust tests only when Rust paths changed, and only the
Python test suites touched by changes since the merge base with origin/main. It
fails safe: unknown changes select every suite, and any changed path other than
Rust source, clients code or prose under docs/, evidence/ or review/ selects the
full scripts suite. It is an opt-in convenience, not a gate. The default full
suite and CI are unchanged. Light v2 flags (`scope="changed"`, `compact=True`,
`max_errors`, `lock_mode="none"`; CLI `--scope changed --compact`) narrow
fmt/Clippy/`cargo check`/Rust tests to the touched crates and print a short
PASS/FAIL summary, and `verify(".")` (CLI `python -m scripts.chores.verify`)
runs that in one call, stopping at the first failing step; both are opt-in
conveniences, not gates.

Each call returns a `ChoreResult` dictionary with `ok` (bool), `summary` (str),
`counts` (str to int), `key_lines` (list of str), `wall_s` (seconds elapsed)
and `log_path` (full output). Locations accept strings and pathlib paths.
The module CLIs print one JSON result and exit 0 on success or 1 when `ok` is false
(results without an `ok` field exit 0; `bs_cargo` and `bs_lock` preserve nonzero command,
setup and launch exit codes). Append `--help` for arguments.
Place `--gh` or `--claude` last. The remaining arguments form the command prefix,
including flags such as `python -c`. Full logs accumulate in `~/.cache/bs-chores/logs`
or the selected log directory. The tools do not prune them.
Run `python -B scripts/chores/gen_index.py` to refresh this index and the stub.
Use `--check` to compare without writing.

## Cargo targets

When run inside a Broadsword checkout, Cargo reads `.cargo/config.toml`.
Its relative `target-dir = "build"` already gives each worktree its own
`build/` with no override. This was also the previous default for
`bs-cargo`, `check_suite` and `pre_push_report`. Raw Cargo still works
that way. A nested checkout without its own config, such as a Forge
worktree under Broadsword, can pick up the enclosing checkout's `build/`.
Cargo looks up configuration from the invocation directory even when
`--manifest-path` points elsewhere. Broadsword itself previously sent
all jobs to one `build_dir`.

K05 moves automatic wrapper output for linked Git worktrees and Broadsword
task output outside the source tree to `~/.cache/bs-target-<name>-<hash>`.
The name uses up to 24 safe characters. The hash uses the first 16 hex
digits of SHA-256 of the resolved root, with Windows case and path prefixes
normalized. Subdirectories and branch changes reuse the cache. Moving a
tree changes the key. Existing worktree `build/` folders stay in place.

- `bs-cargo` uses the checkout containing `--manifest-path` when supplied,
  otherwise the caller's checkout. The suites use their `worktree` argument.
  On main they leave Cargo's configuration in effect. The example above
  keeps suite output separate from Broadsword's managed main artifacts.
- A Cargo `--target-dir DIR` or `--target-dir=DIR` before `--` wins for
  `bs-cargo`. A suite's `target_dir` wins for that suite. Next comes a
  nonempty `CARGO_TARGET_DIR`, then automatic selection. Both wrapper
  test phases use the same target. The wrapper's own `--target` selects
  the usage ledger.
- **Before merging K05, unset any shared launcher export** such as
  `CARGO_TARGET_DIR=~/.cache/bs-target-OCIO` and restart affected agents.
  That absolute path sends every inheriting wrapper, suite and raw Cargo
  invocation there unless overridden per call. It defeats both worktree
  defaults. Use `env -u CARGO_TARGET_DIR` for a single automatic invocation.
- Broadsword CLI and MCP jobs ignore the server's inherited
  `CARGO_TARGET_DIR`. Main uses `build_dir` from `broadsword.toml`. Only a
  direct Cargo argv in `run` can specify `--target-dir` before `--`. A task
  can select another target. A conflicting main flag fails before Cargo
  runs. Arbitrary shell commands can change their own output paths.

The chores use `~/.cache/bs-locks/heavy-build.lock`. Broadsword jobs use
`state/build.lock`. These locks are independent. Only Cargo's own locking
serializes Cargo writers from both paths to the same target. The chore log
and `bs-cargo` ledger record the selection. Broadsword records it in the job
record and `scratch/logs/jobs/` log.

Each job checks free space on the root and its selected target volume,
including explicit overrides. Outside jobs, status, watch, cleanup and
resume check the root and managed build volume. Explicit `broadsword cleanup`
lists `~/.cache/bs-target-*` and `<worktrees_dir>/<project>/<id>/build/` with
logical file sizes when available. It leaves those directories intact.
Package cleaning, `cargo sweep` and install provenance apply only to the
managed main build folder. The fresh-clone check also refuses a nonempty
`BROADSWORD_RUN_HOLDS_BUILD_LOCK` because a nested run can deadlock even
when the parent uses a private target.

## usage_log

Read one agent run. wall_s times the parser, wall_ms times the agent.

Provider fields, total_tokens, duration_ms and wall_ms when known. Cost in key_lines and JSON log. Input includes cache hits. Codex uses the last cumulative turn.completed input. Claude adds cache creation and reads to input. cached uses Codex cached_input_tokens, Claude cache_read_input_tokens or agy cache_read_tokens. agy adds cache reads to input and maps thinking_tokens to reasoning. Output already includes reasoning. Cache writes use Claude cache_creation_input_tokens or Codex cache_write_input_tokens. Unknown fields are null. Plain Codex totals exclude cache hits unless a matching session is supplied. A Claude result with result_index > 0 (a later result of a resumed session) reports usage for its last segment only, so tokens come from modelUsage, matching total_cost_usd.

CLI `python -m scripts.chores.usage usage_log`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `path` | `Location` | `required` | One Claude/agy JSON or Codex JSONL/text log. |
| `sessions` | `Location \| None` | `None` | Optional local Codex sessions directory to recover cache and output from plain logs by session ID. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## usage_scan

Index recorded agent runs under review, including interrupted runs with usage.

Runs and total_tokens (all input plus output). Unresolved plain Codex totals appear separately as uncached_total_tokens. Read log_path as JSONL for each run's path, counts, timing and USD.

CLI `python -m scripts.chores.usage usage_scan`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `review_dir` | `Location` | `required` | Root to search recursively for .json, .jsonl, .log, .txt and .out runs. |
| `sessions` | `Location \| None` | `None` | Optional local Codex sessions directory to recover cache and output from plain logs by session ID. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## log_job

Append a finished job to the usage ledger. ok describes logging, independent of the job verdict.

Appended and skipped rows. Key lines give the ledger path. Input includes cache hits. Codex uses the last cumulative turn.completed input. Claude adds cache creation and reads to input. cached uses Codex cached_input_tokens, Claude cache_read_input_tokens or agy cache_read_tokens. agy adds cache reads to input and maps thinking_tokens to reasoning. Output already includes reasoning. Cache writes use Claude cache_creation_input_tokens or Codex cache_write_input_tokens. Unknown fields are null. Plain Codex totals exclude cache hits unless a matching session is supplied. A Claude result with result_index > 0 (a later result of a resumed session) reports usage for its last segment only, so tokens come from modelUsage, matching total_cost_usd. scripts_called lists the distinct tools the job ran (first word of each shell command, python -m module, scripts/ path, bin wrapper name such as bs-cargo, mcp__server__tool), from the Claude session transcript with its subagents, the agy conversation with its swarm members, or Codex --json command items. null when no transcript is found or the log is plain Codex text. model_calls counts Claude assistant messages, agy planner steps or Codex token_usage_record entries in the thread's session rollout (null without a rollout). tool_calls counts every tool call (Codex: --json command, file change, MCP and web search items). behavior holds wait_calls, empty_wait_yields, reads_whole, reads_targeted, build_test_calls and orientation_calls; cache_miss_full, gap_before_s, compaction_calls and compaction_tokens follow (definitions in scripts/chores/_behavior.py). session_id is the CLI's session (Claude session_id, agy conversation_id, Codex thread_id), the job_id of bs-cargo rows run without BS_JOB_ID. turns stays the CLI's own count. agy's JSON usage covers the swarm lead only, so agy rows add transcript_tokens (input with cache reads, cached, output) summed over the lead and the swarm members it added. Agent names are lowercased.

CLI `python -m scripts.chores.usage log_job`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `job_id` | `str` | `required` | Agent job identifier. |
| `agent` | `str` | `required` | Agent name. |
| `model` | `str` | `required` | Model used. |
| `chore_type` | `str` | `required` | Job category. |
| `files` | `Sequence[Location]` | `required` | Output files in preference order. Uses the first with usage. With only a result or exit code, logs the first file with null counters. |
| `start_file` | `Location \| None` | `None` | Start epoch file. Defaults to the .start sibling. |
| `exit_file` | `Location \| None` | `None` | Exit code and finish mtime. Defaults to the .exit sibling. |
| `result` | `str \| None` | `None` | Override the verdict or exit-derived pass/fail. |
| `git_sha` | `str \| None` | `None` | Tip revision if known. |
| `commands` | `Sequence[str]` | `()` | Short command descriptions. Defaults to provider command. |
| `wait_s` | `float \| None` | `None` | Seconds waiting for a lock. |
| `hold_s` | `float \| None` | `None` | Seconds holding the lock. |
| `peak_rss_mb` | `float \| None` | `None` | Peak RSS in MB. |
| `backfilled` | `bool` | `False` | Historical job. Skip an existing log_path or matching receipt SHA-256 (log_sha256). |
| `target` | `Location \| None` | `None` | Append-only JSONL destination. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. Feed link in feed/. |
| `sessions` | `Location \| None` | `None` | Optional local Codex sessions directory to recover cache and output from plain logs by session ID. |
| `claude_dir` | `Location \| None` | `None` | Claude projects directory for session transcripts. Defaults to BS_CLAUDE_PROJECTS or ~/.claude/projects. |
| `agy_dir` | `Location \| None` | `None` | agy brain directory for conversation transcripts. Defaults to BS_AGY_BRAIN or ~/.gemini/antigravity-cli/brain. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
| `codex_dir` | `Location \| None` | `None` | Codex sessions directory for rollouts of --json jobs (model_calls, cache misses, compactions). Defaults to BS_CODEX_SESSIONS or ~/.codex/sessions. |

## backfill

Append team jobs, CH1 and OP-C1 once by log path or SHA-256. Qualify repeated names by wave.

Appended and skipped rows. Key lines give the ledger path. Same token and scripts_called definitions as log_job.

CLI `python -m scripts.chores.usage backfill`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `review_dir` | `Location` | `required` | Archive containing team-wave* and chores-wave1. |
| `target` | `Location \| None` | `None` | Append-only JSONL destination. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. Feed link in feed/. |
| `sessions` | `Location \| None` | `None` | Optional local Codex sessions directory to recover cache and output from plain logs by session ID. |
| `claude_dir` | `Location \| None` | `None` | Claude projects directory for session transcripts. Defaults to BS_CLAUDE_PROJECTS or ~/.claude/projects. |
| `agy_dir` | `Location \| None` | `None` | agy brain directory for conversation transcripts. Defaults to BS_AGY_BRAIN or ~/.gemini/antigravity-cli/brain. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
| `codex_dir` | `Location \| None` | `None` | Codex sessions directory for rollouts of --json jobs (model_calls, cache misses, compactions). Defaults to BS_CODEX_SESSIONS or ~/.codex/sessions. |

## check_suite

Run fmt, Clippy, offline Rust tests and both isolated Python suites, or a light subset.

Rust passed/failed/ignored, Python ran/failures/errors/skipped (combined and per suite). Key lines show the first failure and both layout probes. The log ends with "[done] <summary>". A lock give-up adds a wait_for resume line. With detach, returns at once: summary "DETACHED | handle chk-xxxx | log <path>" (pre-xxxx for pre_push_report), CLI exit 0. Light mode adds light_changed and a key line naming the selected steps. Light v2 (opt-in: scope, compact, lock_mode) adds a "light scope" key line; compact replaces key_lines with the compact text and adds counts.exit_code.

CLI `python -m scripts.chores.suite check_suite`

Commands covered `cargo fmt`, `cargo build`, `cargo check`, `python -I -B -m unittest discover`, `git diff`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `worktree` | `Location` | `required` | Broadsword checkout. |
| `target_dir` | `Location \| None` | `None` | Override CARGO_TARGET_DIR. |
| `stop_on_failure` | `bool` | `False` | Return after the first failed check. |
| `lock` | `bool` | `True` | Serialize heavy commands with flock. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
| `light` | `bool` | `False` | Opt-in quick subset: fmt, Cargo clippy/build/test only when Rust paths changed, and only the Python test suites touched by paths changed since base (both sides of renames), plus untracked files. Unknown changes select every suite; unclassified paths select the full scripts suite. Not a gate; the default runs the full suite. |
| `base` | `str \| None` | `None` | Light mode diff base. Defaults to the merge base with origin/main. |
| `lock_wait_s` | `float \| None` | `None` | Give up after this many seconds if the lock stays busy, exit 125 naming the holder. Defaults to BS_LOCK_WAIT_S, else wait forever. |
| `detach` | `bool` | `False` | Start the run in its own session and return at once with "DETACHED | handle <id> | log <path>". Wait on it with wait_for(job=<id>). The run survives the caller exiting; nothing restarts it. |
| `compact` | `bool` | `False` | Light mode only, opt-in: print a one-line PASS/FAIL summary plus the first max_errors error lines instead of JSON ("LIGHT PASS|FAIL | <passed>/<total> steps | crates: <list|workspace> | <wall>s | lock <mode> wait <s>s", then "file:line: message" or "FAILED <test>" lines, then "log: <path>"). The in-process result keeps the summary and puts these lines in key_lines. CLI exit 0 pass, 1 failed check, 125 lock give-up or lock setup error, 75 when detached. An opt-in convenience, not a gate. |
| `max_errors` | `int` | `10` | Compact mode: maximum error lines shown (default 10). The full output is always in log_path. |
| `scope` | `str` | `'workspace'` | Light mode only: 'changed' scopes fmt, Clippy, cargo check (instead of cargo build) and Rust tests to the crates touched since base, plus the crates that depend on them; no touched crate skips Clippy, check and Rust tests. 'workspace' (default) keeps the current commands. Workspace-level changes (root Cargo.toml, Cargo.lock, .cargo/, toolchain files) and unknown changes use workspace scope. |
| `lock_mode` | `str` | `'heavy'` | Light mode only: 'heavy' (default) as today; 'none' skips the lock, like lock=False. |

## pre_push_report

Include local Git status with the same checks, without pushing.

Rust passed/failed/ignored, Python ran/failures/errors/skipped (combined and per suite). Key lines show the first failure and both layout probes. The log ends with "[done] <summary>". A lock give-up adds a wait_for resume line. With detach, returns at once: summary "DETACHED | handle chk-xxxx | log <path>" (pre-xxxx for pre_push_report), CLI exit 0. Adds branch, upstream, changed paths and ahead/behind when tracked.

CLI `python -m scripts.chores.suite pre_push_report`

Commands covered `git status`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `worktree` | `Location` | `required` | Broadsword checkout. |
| `target_dir` | `Location \| None` | `None` | Override CARGO_TARGET_DIR. |
| `stop_on_failure` | `bool` | `False` | Return after the first failed check. |
| `lock` | `bool` | `True` | Serialize heavy commands with flock. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
| `lock_wait_s` | `float \| None` | `None` | Give up after this many seconds if the lock stays busy, exit 125 naming the holder. Defaults to BS_LOCK_WAIT_S, else wait forever. |
| `detach` | `bool` | `False` | Start the run in its own session and return at once with "DETACHED | handle <id> | log <path>". Wait on it with wait_for(job=<id>). The run survives the caller exiting; nothing restarts it. |

## sdk_build

Run a native recipe, audit with sdk_elf.py and test the relocated package.

Counts missing packages, build_ms (including lock wait), ELF files and system libraries. Key lines show missing apt packages, receipt SHA-256 or first failure.

CLI `python -m scripts.chores.sdk`

Commands covered `native/build/build-*.sh`, `native/build/test-relocation.sh`, `readelf`, `ldd`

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

Commands covered `git add`, `git commit`, `git push`, `git ls-remote`, `git write-tree`, `git commit-tree`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `repo` | `Location` | `required` | Local checkout root. |
| `paths` | `Sequence[Location]` | `required` | Git paths relative to the repo root, staged against HEAD. |
| `message` | `str` | `required` | Commit message. |
| `branch` | `str` | `required` | Local and remote branch name. |
| `remote` | `str` | `'origin'` | Named Git remote. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## review_run

Run a read-only Opus review from the packet directory.

Token fields and duration_ms. Key lines include verdict, USD and saved JSON. A reviewer's verdict is informational, including CHANGES and BLOCKED.

CLI `python -m scripts.chores.review`

Commands covered `claude -p`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `packet_dir` | `Location \| None` | `None` | Existing packet or destination, defaults to a unique directory beside the log. |
| `prompt` | `str` | `'Review this packet. Return PASS, CHANGES or BLOCKED.'` | Prompt passed to claude -p. |
| `worktree` | `Location \| None` | `None` | Source checkout and Claude --add-dir. |
| `base` | `str \| None` | `None` | Base revision for the three-dot diff. |
| `tip` | `str` | `'HEAD'` | Tip revision. |
| `handoff` | `Location \| None` | `None` | Handoff file to copy. |
| `extra_files` | `Sequence[Location]` | `()` | Additional files to copy. |
| `build_packet` | `bool` | `False` | Build indexed per-file diffs from worktree or the current repo. |
| `forge_sha` | `str \| None` | `None` | Optional Forge tip for indexed packets. |
| `forge_repo` | `Location \| None` | `None` | Forge checkout. |
| `forge_base` | `str \| None` | `None` | Override the Forge merge base. |
| `result_json` | `Location \| None` | `None` | check_suite result for indexed packets. |
| `cache_ttl` | `str \| None` | `None` | Optional CLAUDE_CODE_PROMPT_CACHE_TTL in the child environment. |
| `target` | `Location \| None` | `None` | Usage JSONL. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. |
| `claude` | `Sequence[str]` | `('claude',)` | Claude argv prefix. Put last on CLI. Claude and @anthropic-ai/claude-code get dynamic prompt exclusion. Other launchers keep their flags unless using cache_ttl or build_packet. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## ci_status

Report the latest run for a branch or one run by ID, saving failed logs.

Jobs, failed jobs, first failed job and step, first panic or error, run URL. Failed runs use gh's --exit-status. Pending runs set pending=1 and return immediately.

CLI `python -m scripts.chores.ci`

Commands covered `gh run list`, `gh run view`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `repo` | `Location` | `required` | Local checkout for gh. |
| `branch` | `str \| None` | `None` | Branch to query, defaults to the current branch. |
| `run_id` | `int \| None` | `None` | Explicit run ID instead of branch lookup. |
| `gh` | `Sequence[str]` | `('gh',)` | GitHub CLI argv prefix. Put last on CLI. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## merge_main

Compare a topic with remote main, report CI and optionally fast-forward the remote.

Counts ahead/behind, overlapping_files when main is checked out, checks_passed/failed, main_ci_pending/missing and branch_ci_pending/missing, CI run IDs, ci_failed, pin_mirrors_matched, main_mirrors_matched and local mirrors_matched, verified pushes and post-push run ID when available. Key lines report CI for each commit, overlap, Forge pin and native mirrors.

CLI `python -m scripts.chores.merge`

Commands covered `git fetch`, `git merge-base`, `git push`, `git ls-remote`, `gh run list`, `gh run view`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `repo` | `str` | `required` | root or forge. |
| `worktree` | `Location` | `required` | Topic checkout for the selected repository. |
| `head` | `str` | `'HEAD'` | Commit to compare and optionally publish. Checks run on the supplied worktree. |
| `remote` | `str` | `'origin'` | Named Git remote. |
| `push` | `bool` | `False` | Request a plain fast-forward push to main. |
| `prepush` | `bool` | `True` | Run the selected repository's local checks. |
| `main_checkout` | `Location \| None` | `None` | Override main worktree discovery. |
| `gh` | `Sequence[str]` | `('gh',)` | GitHub CLI executable or argv prefix. Put last on CLI. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## nvidia_probe

Run NVIDIA qualification, probe or parity, or parse a recording offline.

Test counts, first nonzero rc, signal, peak RSS in KB, summed timed wall_ms, validation/sync evidence and guard kills. Key lines show adapter, compile times, RMSE, throughput and frame hashes.

CLI `python -m scripts.chores.nvidia`

Commands covered `nvidia-smi`, `/usr/bin/time`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `worktree` | `Location` | `required` | Forge checkout. |
| `cargo_target_dir` | `Location` | `required` | Cargo target, relative to the checkout or absolute. |
| `mode` | `str` | `'qualification'` | qualification, probe or parity. |
| `timeout_s` | `int \| None` | `None` | Seconds per step, defaults to 1200/900/1500 by mode. |
| `use_lock` | `bool` | `True` | Serialize heavy commands with flock. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `sample` | `bool` | `False` | Sample nvidia-smi during runs. |
| `memory_guard` | `bool` | `False` | Stop this run if RSS exceeds 7000 MiB or available RAM falls below 2500 MiB. |
| `recording` | `Location \| None` | `None` | Replay a saved log without starting any commands. |
| `cargo` | `Sequence[str]` | `('cargo',)` | Cargo executable or argv prefix. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## scratch_clean

List scratch candidates and items for Lazlo without changing the inspected files.

Counts candidates, candidate bytes, needs_lazlo and deleted (always zero). Key lines give build lock state and TSV and Markdown paths.

CLI `python -m scripts.chores.scratch`

Commands covered `du -sb`, `git check-ignore`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `root` | `Location` | `required` | Broadsword root. |
| `worktree` | `Location \| None` | `None` | Optional explicit checkout for fixture inspection only. |
| `fixture_pids` | `Sequence[int]` | `()` | Restrict PID-named fixtures to these process IDs. |
| `groups` | `Sequence[str]` | `()` | Group codes S1-S9, L1-L5 and A1-A11. Empty selects all. |
| `out_dir` | `Location \| None` | `None` | Report directory, defaults to a unique directory beside the log. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## bs_cargo

bs-cargo takes the flock itself for check, build, clippy and test --no-run.
Invoke directly. An outer bs-lock or flock holds through both test phases.
Nested chores reuse BS_HEAVY_LOCK_FD. See bs_lock for Python pass_fds,
Linux ancestor verification and stale markers. Plain flock nesting needs
Linux fdinfo and a preserved exclusive descriptor. After a descriptor is
dropped, protection depends on the verified ancestor keeping its lock.
Only the outer holder records wait and hold. Daemons retaining the fd
prolong the lock and their descendants can reuse it concurrently. Start
them outside bs-cargo or close the fd and unset BS_HEAVY_LOCK_FD and
BS_HEAVY_LOCK_ID before launch.
The standalone run phase is unlocked, including rustdoc compiling doctests.
Only compilation sets a private BROADSWORD_HEAVY_LOCK, so build scripts
watching that variable may trigger an unlocked rebuild in the run phase.

Phase count and final exit_code. Key lines show timings or the first failure. The ledger records cmd, wait_s, hold_s, peak_rss_mb (largest child RSS) and MemAvailable_mb at command start. BS_JOB_ID, BS_JOB_AGENT and BS_JOB_MODEL identify the run. Without them job_id falls back to the calling agent's session (agy ANTIGRAVITY_SOURCE_METADATA rootConversationId, CODEX_THREAD_ID or CODEX_SESSION_ID, CLAUDE_CODE_SESSION_ID), then the git branch of the working directory, and agent to the branch's linux/<agent>/ segment, then the session's CLI (lowercased). job_source and branch record which was used. With none of these each log is a separate holder. Setup errors exit 125, launch errors 126 or 127 (command missing). A started command supplies its own exit status (128 + signal if terminated by a signal), or 1 if the command exited 0 but chore logging failed. With detach, returns at once: summary "DETACHED | handle cargo-xxxx | log <path>". With detach_after, waits up to that duration and returns the foreground result if done, or the detached handle otherwise.

CLI `python -m scripts.chores.cargo`

Executable `scripts/chores/bin/bs-cargo`

Commands covered `cargo test`, `cargo build`, `cargo check`, `cargo clippy`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `action` | `str` | `required` | Cargo subcommand. |
| `args` | `Sequence[str]` | `()` | Remaining cargo arguments including test filters. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `target` | `Location \| None` | `None` | Usage JSONL. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
| `lock_wait_s` | `float \| None` | `None` | Give up after this many seconds if the lock stays busy, exit 125 naming the holder. Defaults to BS_LOCK_WAIT_S, else wait forever. |
| `detach` | `bool` | `False` | Start the run in its own session and return at once with "DETACHED | handle <id> | log <path>". Wait on it with wait_for(job=<id>). The run survives the caller exiting; nothing restarts it. |
| `detach_after` | `str \| float \| int \| None` | `None` | Start the run detached and wait up to DUR (seconds or forms like 500ms, 8s, 15s, 1m, 1m30s). If it finishes in time, print the same result and exit code as a foreground run; otherwise return "DETACHED | handle <id> | log <path>" (exit 0) while the run keeps going in its own session. Cannot be combined with --detach. |

## bs_lock

bs-lock LABEL -- COMMAND takes the flock itself. Invoke it directly.
BS_HEAVY_LOCK_FD names the inherited descriptor and BS_HEAVY_LOCK_ID
records device:inode@wrapper_pid. Only the outer holder records wait and hold.
If a subprocess drops the descriptor, Linux can verify an ancestor's
exclusive flock via /proc. Protection then lasts only while that ancestor
keeps the lock. An unrelated marker or a completed search with no holder
allows normal waiting. If inspection is unavailable for a matching marker
or a shared lock is inherited, a nonblocking conflict returns 125.
For portable nesting pass_fds=(int(os.environ["BS_HEAVY_LOCK_FD"]),)
preserves the lock across Python subprocesses. Plain flock nesting needs
Linux fdinfo and a preserved exclusive descriptor.
A daemon retaining the descriptor prolongs the lock and its descendants
can reuse it without waiting for each other. Start daemons outside the
wrapper or close the descriptor and unset both markers before launch.
Native build scripts reopen BROADSWORD_HEAVY_LOCK, so the child gets
a private inner lock.
While the lock is busy stderr names the holder (pid and command line)
and repeats a "still waiting" line every BS_LOCK_REPORT_S seconds (30).
The default waits forever. --lock-wait-s or BS_LOCK_WAIT_S gives up with
exit 125 and says how to proceed, with a wait_for resume line.

Phase count and final exit_code. Key lines show timings or the first failure. The ledger records cmd, wait_s, hold_s, peak_rss_mb (largest child RSS) and MemAvailable_mb at command start. BS_JOB_ID, BS_JOB_AGENT and BS_JOB_MODEL identify the run. Without them job_id falls back to the calling agent's session (agy ANTIGRAVITY_SOURCE_METADATA rootConversationId, CODEX_THREAD_ID or CODEX_SESSION_ID, CLAUDE_CODE_SESSION_ID), then the git branch of the working directory, and agent to the branch's linux/<agent>/ segment, then the session's CLI (lowercased). job_source and branch record which was used. With none of these each log is a separate holder. Setup errors exit 125, launch errors 126 or 127 (command missing). A started command supplies its own exit status (128 + signal if terminated by a signal), or 1 if the command exited 0 but chore logging failed. With detach, returns at once: summary "DETACHED | handle lock-xxxx | log <path>".

CLI `python -m scripts.chores.locking`

Executable `scripts/chores/bin/bs-lock`

Commands covered `flock`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `label` | `str` | `required` | Chore type for this command. |
| `command` | `Sequence[str]` | `required` | Command argv after --. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `target` | `Location \| None` | `None` | Usage JSONL. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
| `lock_wait_s` | `float \| None` | `None` | Give up after this many seconds if the lock stays busy, exit 125 naming the holder. Defaults to BS_LOCK_WAIT_S, else wait forever. |
| `detach` | `bool` | `False` | Start the run in its own session and return at once with "DETACHED | handle <id> | log <path>". Wait on it with wait_for(job=<id>). The run survives the caller exiting; nothing restarts it. |

## lock_stats

Report the ten jobs holding the lock longest and wait times by chore.

Counts measured holds, distinct job IDs and chore types. Key lines give the Markdown path.

CLI `python -m scripts.chores.locks`

Executable `scripts/chores/bin/lock-stats`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `target` | `Location \| None` | `None` | Read Usage JSONL. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. |
| `output` | `Location` | `'~/Desktop/Broadsword/review/feed/lock-stats.md'` | Markdown destination. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## make_review_packet

make-review-packet ROOT_SHA [FORGE_SHA] DIR writes one diff per included file and tip instructions.

Included files, hunks and omissions. Key lines give the packet index or first Git failure.

CLI `python -m scripts.chores.packet`

Executable `scripts/chores/bin/make-review-packet`

Commands covered `git diff`, `git merge-base`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `root_sha` | `str` | `required` | Broadsword tip. |
| `packet_dir` | `Location` | `required` | Destination directory. |
| `forge_sha` | `str \| None` | `None` | Optional Forge tip before the directory on the CLI. |
| `repo` | `Location` | `'.'` | Broadsword checkout. |
| `forge_repo` | `Location \| None` | `None` | Forge checkout, defaults to projects/forge under repo. |
| `base` | `str \| None` | `None` | Root base. Defaults to the merge base with origin/main. |
| `forge_base` | `str \| None` | `None` | Independent Forge base, same default. |
| `result_json` | `Location \| None` | `None` | check_suite result JSON. |
| `handoff` | `Location \| None` | `None` | Handoff path. Include its text and any check_suite summary. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## find_repeats

Rank uncovered sequences of two to six commands shared by at least three jobs.

Counts by source, qualifying sequences and reported sequences. Key lines give the Markdown path.

CLI `python -m scripts.chores.repeats`

Executable `scripts/chores/bin/find-repeats`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `review_dir` | `Location` | `'~/Desktop/Broadsword/review'` | Root for Codex logs and chore-log.md. |
| `claude_dir` | `Location` | `'~/.claude/projects'` | Read-only Claude transcript tree. |
| `index` | `Location \| None` | `None` | Generated chore index. Defaults to the package INDEX.md. |
| `output` | `Location \| None` | `None` | Markdown destination. Defaults to review_dir/feed/repeats.md. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## scoreboard

Report runs, median seconds and tokens, and success rates before and after each module landed.
Optional sections summarize agent jobs over a time window and per rollout stage.

Counts included runs, chore types, known landing dates and archived duplicates, plus window_jobs, window_legacy_logger (legacy logger rows among window_jobs) and staged_jobs when those sections are requested, and v1b_jobs, v1b_detach_used, v1b_detach_not_used and v1b_detach_unknown when stages has a V1b stage. Key lines give the report.

CLI `python -m scripts.chores.scores`

Executable `scripts/chores/bin/scoreboard`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `target` | `Location \| None` | `None` | Read Usage JSONL. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. |
| `repo` | `Location` | `'.'` | Broadsword checkout for git log. |
| `landed` | `dict[str, str] \| Location \| None` | `None` | Override chore types with ISO dates or timestamps in a JSON object or JSON file. |
| `output` | `Location` | `'~/Desktop/Broadsword/review/feed/scoreboard.md'` | Markdown destination. |
| `since` | `str \| None` | `None` | Window start (ISO date or timestamp, naive means UTC). Adds a Window section with medians by chore type and agent with 95% ranges, and limits the Staged rollout section. |
| `until` | `str \| None` | `None` | Window end, exclusive. Same format as since. |
| `window` | `str \| None` | `None` | Window length such as 4h, 90m or 1d. Counts back from until (default now), or forward from since. |
| `stages` | `list[Any] \| dict[str, Any] \| Location \| None` | `None` | Staged rollout plan: a JSON list, or an object with a stages list, inline or in a file. Each stage has stage, commit, landed_at (defaults to the commit date in repo) and marks: scripts_called names (such as find-repeats or python -m scripts.chores.ci) that show a job used it. No marks makes a baseline row. Rows are per chore type and agent, with 95% ranges, tokens per success and a plain reading; an unresolvable commit shows as pending. |
| `rates` | `list[Any] \| dict[str, Any] \| Location \| None` | `None` | Cost-weighted token rates (Window and Staged rollout): a JSON list, or an object with a rates list, inline or in a file. Each rate has model (prefix) and/or agent, cached (weight of cached input, such as 0.05), optional cache_write and output weights, and source. output is the output/input price ratio used only by the incl.-output figures. They take precedence over the defaults in scripts/chores/_rates.py. |
| `detach_adoption_json` | `Location \| None` | `None` | V1b close-out: write the per-job bs-cargo --detach-after adoption (job, agent, chore_type, transcript, bs_cargo_calls (cargo runs), detach_after_calls, bs_cargo_other_calls (--help, wait-for), adopted yes/no/unknown) to this JSON file. Needs stages with a V1b stage (stage V1b, or marks naming detach-after); the scoreboard then also renders a V1b --detach-after adoption section from the jobs' transcripts. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## swarm_breakdown

Break agy (Neon) jobs down by swarm member: swarm or single, member count, and per member uncached
input, cached input, output, model calls and empty wait yields, lead first.

Counts agy_jobs, swarm_jobs, single_jobs, members (conversations read, leads included), missing (agy jobs with no lead transcript) and legacy_logger rows among agy_jobs. Key lines give the report.

CLI `python -m scripts.chores.swarms`

Executable `scripts/chores/bin/swarm-breakdown`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `target` | `Location \| None` | `None` | Read Usage JSONL. Defaults to BS_USAGE_LOG or ~/Desktop/Broadsword/review/usage-log.jsonl. |
| `output` | `Location` | `'~/Desktop/Broadsword/review/feed/swarm-breakdown.md'` | Markdown destination. |
| `since` | `str \| None` | `None` | Window start (ISO date or timestamp, naive means UTC); rows finished at or after it. |
| `until` | `str \| None` | `None` | Window end, exclusive. Same format as since. |
| `agy_dir` | `Location \| None` | `None` | agy brain directory, defaults to BS_AGY_BRAIN or ~/.gemini/antigravity-cli/brain. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## test_failure_summary

Index test outcomes, coverage, suites, and failure line references from CI logs or bs_cargo receipts.

Outcome/coverage counts, failing test IDs with normalized 1-based line references, and full test.failure_summary JSON written to log_path. Accepts raw logs or bs_cargo receipts. Read-only and opt-in.

CLI `python -m scripts.chores.failure_summary`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `path` | `Location \| ChoreResult` | `required` | CI/test log file (.log, .txt, .gz), a bs_cargo receipt JSON file/dict, or '-' for stdin. |
| `exit_status` | `int \| None` | `None` | Optional process exit status to cross-check against parsed evidence (defaults to receipt exit_code when a bs_cargo receipt is supplied). |
| `expected_suites` | `Sequence[str]` | `()` | Optional expected suite names (e.g. 'unittests src/lib.rs'). Required for Rust logs to return pass. |
| `truncated` | `bool` | `False` | Whether transport truncation occurred before parsing. |
| `cargo_receipt` | `Location \| ChoreResult \| None` | `None` | Optional bs_cargo ChoreResult dict or receipt JSON file to use as phase/exit evidence alongside a raw log. Pairing stdin ('-') with --cargo-receipt always yields unknown (fail-safe, since log_path pairing cannot be verified). |
| `job` | `str \| None` | `None` | Optional CI job identifier or name. |
| `lane` | `str \| None` | `None` | Optional lane identifier (e.g. build-test, python-scripts). |
| `project` | `str \| None` | `None` | Optional project name for provenance metadata. |
| `revision` | `str \| None` | `None` | Optional Git SHA or revision. |
| `run_id` | `str \| None` | `None` | Optional CI/local run identifier. |
| `attempt` | `int \| None` | `None` | Optional attempt number. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## ppm_accounting

Summarize PPM pilot accounting JSONL after deduplicating by task, run, and attempt.

Deduplicated per-job PPM pilot accounting summary (distinct runs, retries, diagnosis counts, and null-preserving token/wall totals written as JSON to log_path).

CLI `python -m scripts.chores.pilot_accounting`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `path` | `Location` | `required` | JSONL file of pilot accounting records or usage-log.jsonl rows. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## run_ppm_benchmark

Replay unseen CI runs through current_agent, one_off_parser, and test_failure_summary.

Three-path read-only PPM pilot benchmark (current_agent vs one_off_parser vs test_failure_summary) over unseen CI logs; writes full JSON report to log_path and optionally exports JSON/Markdown/JSONL to output_dir.

CLI `python -m scripts.chores.ppm_benchmark`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `manifest` | `Location \| None` | `None` | Path to unseen CI fixture manifest.json (defaults to scripts/chores/fixtures/ppm/benchmark_ci/manifest.json). |
| `warm_passes` | `int` | `20` | In-process warm timing passes per job for p50/p95 warm latency. |
| `cold_passes` | `int` | `1` | Fresh-process cold timing passes per job for p50/p95 cold latency (0 skips cold subprocess timing). |
| `tokenizer` | `str` | `'auto'` | Payload token estimator: 'auto' (tiktoken o200k_base if installed else chars_div_4_ceil), 'o200k_base', or 'chars_div_4_ceil'. |
| `output_dir` | `Location \| None` | `None` | Optional directory to write results.json, results.md, and accounting.jsonl (omitted = strictly read-only). |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## wait_for

Block until a lock is free, a pid exits, a detached job or agy background task finishes, or a log
marker appears, then report once. On timeout print a handle; wait_for(job=handle) resumes the same wait.

One status line: DONE pass/fail with exit, waited seconds and lock wait/hold when known, or WAITING with a resumable handle and the waited seconds. On failure adds up to tail log lines and the log path. CLI exit 0 pass, 1 fail, 75 timeout or return-by (handle printed), 125 bad input or unknown handle; --json prints the ChoreResult instead. counts: code, waited_s, total_s, target_exit (-1 when unknown). Appends a usage-log row with chore_type wait_for and wait_s. Never kills or restarts the target.

CLI `python -m scripts.chores.wait`

Executable `scripts/chores/bin/wait-for`

Commands covered `tail -f`, `while sleep`, `sleep; cat`, `flock --wait`, `manage_task status`, `write_stdin poll`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `lock` | `Location \| None` | `None` | Flock file to wait on until it is free. Probed with a shared nonblocking lock and never held or created. POSIX only; on Windows wait on a job handle or pid. |
| `pid` | `int \| None` | `None` | Process id to wait on until it exits (exit code unknown unless it is a detached job's pid). |
| `job` | `str \| None` | `None` | Handle from --detach or an earlier WAITING result. Restores the target, offset and start time; never restarts the target. |
| `log` | `Location \| None` | `None` | Log file to watch for marker. |
| `marker` | `str \| None` | `None` | Regex; done when it matches a line written after since. A matched '[done] <step> failed | ' line counts as a failure. Chore logs end with '[done] <summary>', so marker '^\[done\] ' works. |
| `since` | `int \| None` | `None` | Byte offset to start matching from. Defaults to the log size when the wait starts. |
| `task_log` | `Location \| None` | `None` | agy background task log (.../brain/<conversation>/.system_generated/tasks/task-N.log, or the file:// URL agy prints). Done when agy records the task finished or canceled (its messages file, else the transcript); the exit code comes from that record. |
| `timeout_s` | `float \| None` | `None` | Seconds to block before returning WAITING with a handle. Default 110 (under Claude Code's 120 s Bash default), or return_by when only that is given. |
| `return_by` | `str \| None` | `None` | Opt-in keep-alive: return WAITING with the handle after this long (seconds or forms like 13m, 90s, 1m30s) even if timeout_s is longer, so the agent wakes before a prompt cache expires. Unset changes nothing. |
| `tail` | `int` | `20` | Log lines shown on failure (default 20). |
| `detach` | `bool` | `False` | Return a handle immediately instead of blocking. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |

## bs_code

Use `scripts/chores/bin/bs code` or `bs-code` for Rust, Python, shell and Markdown.
Try `bs code outline FILE`, `read FILE --symbol NAME`, `read FILE --lines A:B`,
`find QUERY [--kind def] [--limit N]`, `callers NAME` or `sig NAME`.
Callers resolves a unique definition and checks lexical references without type inference.

Plain text or --json. Omission counts cover source outside displayed spans, or matching lines beyond --limit. Tokens are estimated at four characters each. No usage ledger or log writes.

CLI `python -m scripts.chores.code`

Executable `scripts/chores/bin/bs-code`

Commands covered `bs code`, `rg --json`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `action` | `str` | `required` | outline, read, find, callers or sig. |
| `target` | `Location` | `required` | File for outline/read, literal query for find, symbol for sig/callers. |
| `symbol` | `str \| None` | `None` | Read one name, e.g. Type::method, Class.method or 'impl Type'. |
| `lines` | `str \| None` | `None` | Read an inclusive 1-based range a:b. |
| `kind` | `str` | `'any'` | Find any matches or just def lines. Strings and prose are labelled comment. |
| `limit` | `int \| None` | `None` | Show this many matching lines after sorting definitions first. Unset shows all. |
| `root` | `Location` | `'.'` | Search directory, including projects/forge when present. File arguments are relative to it. |

## verify

Run fmt, lint/check and the touched tests in sequence, stopping at the first failing step.

Compact text, not JSON. First line "VERIFY PASS|FAIL | steps <passed>/<total> | crates: <list|workspace|none> | <wall>s | lock wait <s>s"; on failure "failed: <step>", then up to max_errors lines "file:line: message" or "FAILED <test>" ("+N more error lines in log" when cut), then "log: <path>". The in-process result has the first line as summary, all lines in key_lines and counts.exit_code. CLI exit 0 pass, 1 a check failed, 75 detached (still running), 125 lock give-up or lock setup error, 2 invalid option. With detach, returns at once with "DETACHED | handle ver-xxxx | log <path>"; the run's log ends with the compact summary and wait_for(job=...) reports it. Executable `scripts/chores/bin/bs-verify`. An opt-in convenience, not a gate: the full check_suite and CI are unchanged.

CLI `python -m scripts.chores.verify`

Commands covered `cargo fmt`, `cargo clippy`, `cargo check`, `cargo test`, `python -I -B -m unittest discover`, `git diff`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `worktree` | `Location` | `'.'` | Broadsword checkout (default: current directory). |
| `scope` | `str` | `'changed'` | 'changed' (default) scopes fmt, Clippy, cargo check and Rust tests to the crates touched since base plus their dependents (check_suite light v2); 'workspace' uses light mode's current commands. Workspace-level and unknown changes fall back to workspace scope. |
| `light` | `bool` | `True` | True (default): check_suite light selection (fmt, Rust steps only when Rust changed, touched Python suites). False: the full check_suite steps; scope is then ignored. |
| `detach` | `bool` | `False` | Start the run in its own session and return at once with "DETACHED | handle <id> | log <path>" (CLI exit 75). Wait on it with wait_for(job=<id>). |
| `max_errors` | `int` | `10` | Maximum error lines shown (default 10). The full output is always in the log. |
| `base` | `str \| None` | `None` | Diff base for changed paths. Defaults to the merge base with origin/main. |
| `log_dir` | `Location \| None` | `None` | Directory for full logs, defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs. |
| `target_dir` | `Location \| None` | `None` | Override CARGO_TARGET_DIR. |
| `lock` | `bool` | `True` | Serialize heavy commands with flock. |
| `lock_path` | `Location` | `'~/.cache/bs-locks/heavy-build.lock'` | Path to the shared flock file. |
| `lock_wait_s` | `float \| None` | `None` | Give up after this many seconds if the lock stays busy, exit 125 naming the holder. Defaults to BS_LOCK_WAIT_S, else wait forever. |

## orient

Print date, memory, disk, branch, HEAD, dirty count, remote, toolchains, heavy-lock holder and
AGENTS.md only when it changed since this agent's last orient here. CLI bs-orient or 'bs orient'.

Compact plain text, not JSON. Lines: 'ORIENT <worktree> | <date time zone>', 'mem: ... | disk: ...', 'git: <branch> | HEAD <sha> <subject> | dirty <n> | remote <url> | upstream <ref> <ahead/behind>', 'toolchain: rustc ... | cargo ... | python ...', 'heavy lock: free|held by ...', and 'AGENTS.md: unchanged since last orient ...' or the AGENTS.md text when its hash changed since this agent's last orient in this worktree (first call counts as changed). The in-process result has key_lines with these lines. CLI exit 0 ok, 1 not a directory, 2 invalid option. Executables scripts/chores/bin/bs-orient and 'scripts/chores/bin/bs orient'. An opt-in convenience that can replace free/df/date/git status/pwd style startup commands.

CLI `python -m scripts.chores.orient`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `worktree` | `Location` | `'.'` | Worktree to describe (default: current directory). |
| `agent` | `str \| None` | `None` | Agent name for the AGENTS.md hash memory (default: $BS_AGENT, else $USER). Each agent and worktree remembers the AGENTS.md hash of its own last orient. |

## packet

Write one starter packet file for a job and print its path plus a 3-5 line summary.
CLI bs-packet or 'bs packet'.

Prints the packet path on the first line, then 3-5 summary lines (task, orient, files/symbols, commits and notes, size vs budget). The packet file holds: task text, orient block, files and symbols named in the task with signatures (Stage 2 index), recent commits touching those files, relevant STATE/LESSONS/handoff lines, and a list by path of the full documents. The in-process result has the path as summary and the printed lines in key_lines. CLI exit 0 ok, 1 bad task or worktree, 2 invalid option. Executables scripts/chores/bin/bs-packet and 'scripts/chores/bin/bs packet'. Opt-in: useful only if read instead of separate discovery.

CLI `python -m scripts.chores.starter`

| Argument | Type | Default | Meaning |
|---|---|---|---|
| `task` | `str` | `required` | Task text, or a path to a file holding it (a prompt file works). |
| `worktree` | `Location` | `'.'` | Worktree the job runs in (default: current directory). |
| `repo` | `str` | `'root'` | 'root' (default), 'forge' or 'both': which checkout to search for named files and symbols. |
| `budget_tokens` | `int` | `4000` | Approximate token budget for the packet file, about 4 characters per token (default 4000, minimum 200). |
| `out_dir` | `Location \| None` | `None` | Directory for the packet file (default $BS_PACKET_DIR or ~/.cache/bs-chores/packets). |
| `agent` | `str \| None` | `None` | Agent name for the orient block's AGENTS.md hash memory (default: $BS_AGENT, else $USER). |
