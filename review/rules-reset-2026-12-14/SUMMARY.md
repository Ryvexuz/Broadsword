# Broadsword and Forge rules reset

14 December 2026 · Local branch `linux/astra/rules-reset` in both repositories · No push or CI trigger

Both repositories use the same short instructions. The harness no longer schedules or limits agents, queues merges, chooses reviewers or requires verification forms. Use Opus in Claude Code for review. The root crate passed all 618 tests. Some Python integrations could not run in this sandbox.

## AGENTS.md in both repositories

```markdown
# Broadsword and Forge

## Working rules

- Fix the root cause. Never fake a test, stub behavior, weaken an assertion or skip it to get a pass.
- Keep needed source code, Git history and real assets. If you're unsure about deleting something, list it for Lazlo.
- Clean up stale builds, scratch and temp files, unused Windows executables, PowerShell scripts, paths and DLL copies, dead docs and duplicates. List removals in the commit message.
- Propose new rules, limits, gates or process files to Lazlo before adding them.
- Keep secrets out of Git, including `.env`, keys and credentials.
- Never link GPL code. Use LGPL libraries only unmodified and dynamically linked. Leave the outbound license choice to Lazlo.
- Keep LL, TEMPER, LARE, LGRM, WARTHOG and LAZARUS read-only. Their Linux location is to be confirmed.
- Push to the GitHub remotes as part of normal work. CI runs in the background. Don't wait for it.

## Project map

Broadsword's `crates/broadsword` runs builds and tests, manages worktrees, provides MCP tools and monitors disk space. Builds share `build/` with a 20 GB disk floor. Forge lives in the separate `projects/forge` repository. The old foundation, render and crash-sim repositories are archives.

Forge's local dependencies stay in the workspace and form an acyclic graph.

- **Core** (`core/*`) uses core. The foundation crate has no dependencies.
- **Platform** (`platform/*`) uses core and platform, including timeline.
- **Domains** (`domains/<domain>/*`) use core, platform and their own domain. Render, physics and game share interfaces through the lower layers.
- **Host** (`host/*`) can use all four layers. Desktop Studio brings the domains together.
```

## Where the rules lived

- Root `AGENTS.md` was the project instruction file. Forge had no equivalent, so it now has the same file. Neither worktree had a `CLAUDE.md`, a `.claude/` tree, instructions under `.codex/` or `.agents/`, or a separate editor or Copilot instruction file. Forge’s `domains/physics/crash-sim/docs/AGENT.md` describes the application interface.
- Removed the four-part verification policy, mandatory comparator and mutation records, second-reviewer signoff, SHA and artifact paperwork, prescriptive wrapping and build procedures, commit and roadmap rituals, local-only Git restrictions, the obsolete Windows research path and other agent instructions outside Lazlo’s list.
- Updated the root README, development plan, roadmap, architecture, configuration, delivery and parallel plans, baseline, migration, client sandbox and Python tool docs. The Codex prompt now describes the task and its sandbox claims without the mandatory self-check. Historical Stage 7 plans and reports describe earlier work.
- Checked both `.github/workflows/ci.yml` files. Neither workflow requires the deleted forms or merge tools. The root workflow checks formatting, Clippy, builds, Rust and Python. `scripts/check_ci_workflow.py` compares that workflow with the approved CI definition. Forge checks compilation, native suites and lint regressions. Its `scripts/check_native_suites.py` checks actual test targets. These stayed intact.
- Checked `broadsword.toml`, the Rust configuration parser, task board, jobs, CLI, MCP, tool descriptions and tests, the Python entry points in `pyproject.toml`, client defaults and benchmark callers. Forge’s `forge.toml` locates SDKs. Its per-crate `broadsword.toml` files describe packages. Neither sets agent policy.

## Removed settings and behavior

The reset removed 45 keys from the shipped root configuration. The three lock waits are still accepted as explicit positive overrides. Omitted waits default to unlimited. All other keys below lost their associated process or configuration path.

- **Agent admission, restarts and scheduling** · `auto_agent_max_starts_per_day`, `auto_agent_min_gap_minutes`, `auto_agent_timeout_minutes`, `max_agents`, `max_queued`, `stall_restart_lines`, `stall_restart_timeout_seconds`
- **Jobs, MCP, done checks and lock waits** · `build_lock_wait_seconds`, `codex_coder_timeout_seconds`, `done_check_tail_lines`, `done_check_timeout_seconds`, `mcp_call_timeout_seconds`, `recover_lock_wait_seconds`, `task_lock_wait_seconds`
- **Merge queue, trains and performance gates** · `bash_projects`, `main_full_check_every_minutes`, `merge_fast_tests`, `merge_train_lanes`, `merge_train_max`, `merge_train_wait_minutes`, `perf_gate`, `perf_runs`, `queue_auto_revert`, `queue_entry_read_wait_ms`, `queue_lock_wait_seconds`, `queue_main_check_async`, `queue_per_project`
- **Reviewer selection, call limits per entry, byte limits and shadow review** · `review_parallel`, `reviewer_backend`, `reviewer_brief_max_kb`, `reviewer_check_tail_kb`, `reviewer_cli`, `reviewer_diff_max_kb`, `reviewer_effort_high`, `reviewer_max_calls_per_entry`, `reviewer_model_high`, `reviewer_model_high_fallback`, `reviewer_model_high_gpt`, `reviewer_model_low`, `reviewer_model_low_advisory`, `reviewer_timeout_seconds`, `shadow_reviewer`, `shadow_reviewer_model`, `shadow_reviewer_timeout_seconds`
- **Brief readiness and lint** · `ready_lint_args`

The Rust queue, review, train, automatic revert, done-check, slot and performance modules and their CLI and MCP commands are gone. So are Python start throttling, brief lint, queue provenance checks, adjudication, session checks, driver scripts and playbook sync. The harness no longer pins `gpt-6.1-sol`, `gpt-6.2-sol` or a fallback model. Optional client timeouts default to off for MCP calls and standalone reviews. Benchmark model catalogs, price tests and old results still identify the models they measured.

`scripts/verify_swarm.py` and `scripts/forge_merge.py` no longer generate or validate `broadsword-evidence-v1`, project records into LARE, or check evidence bundles, comparators, artifact hashes or headroom before a merge. Removed the corresponding options and the `verify-evidence` command. The ordinary test lanes, counts, failure reporting, dependency checks and manual merge helper remain independent of the retired forms. The roadmap checker still checks links to supporting work and commit references.

## Deleted documents, scripts and tests

- **Documents and templates** under `docs/` · `SCALING.md`, `direct-merges.txt`, `queue-split.md`, `stage7/VERIFICATION_METHODOLOGY.md`, `templates/task_brief.md`, `templates/verification_evidence.json`
- **Scripts** under `scripts/` · `auto_agent.py`, `brief_lint.py`, `brief_preflight.py`, `ledger_check.py`, `main_provenance.py`, `qadd.ps1`, `queue-driver-project.ps1`, `readiness.py`, `reapply.py`, `restart-orch.ps1`, `review_dispute.py`, `session_end_check.py`, `shadow_adjudicate.py`, `shadow_report.py`, `shadow_spotcheck.py`, `slot_check.py`, `stall_restart.py`, `start-driver.ps1`, `sync_playbook.py`, `wake_on_event.py`
- **Python test files** under `scripts/` · `test_auto_agent.py`, `test_brief_lint.py`, `test_brief_preflight.py`, `test_ledger_check.py`, `test_main_provenance.py`, `test_readiness.py`, `test_reapply.py`, `test_review_dispute.py`, `test_session_end_check.py`, `test_shadow_adjudicate.py`, `test_shadow_report.py`, `test_shadow_spotcheck.py`, `test_slot_check.py`, `test_stall_restart.py`, `test_start_driver.py`, `test_sync_playbook.py`, `test_wake_on_event.py`
- **Rust test files and test helper** under `crates/broadsword/tests/` · `donecheck.rs`, `perfgate.rs`, `queue.rs`, `queue/check.rs`, `queue/entry.rs`, `queue/locks.rs`, `queue/merge.rs`, `queue/review.rs`, `queue_advisory.rs`, `queue_bash.rs`, `queue_bisect.rs`, `queue_postcheck.rs`, `queue_shadow.rs`, `queue_train.rs`, `queue_train_python.rs`, `support/fake_claude.rs`, `tasks/caps.rs`

Tests removed or updated inside retained files include the following.

- `scripts/test_verify_swarm.py` lost the evidence and headroom test class and the LARE projection checks. The lane selection and unit-library assertions remain. `scripts/test_forge_merge.py` lost both evidence prerequisite tests. `scripts/test_python_tools.py` dropped the three deleted console entry points.
- `clients/test_codex_coder.py` lost the two forced termination tests, mandatory self-check and oversized brief rejection. The replacement verifies that a long brief arrives intact. Client tests cover unlimited defaults and explicit overrides. The sandbox and benchmark tests read the old prompt from `bench/reviewer/replay-prompt.txt`.
- Rust unit tests lost required-key checks for the removed settings, the universal required-key scan, queue provenance and status tests and help-text tests for admission caps, trains, locks and the performance gate. Lock tests cover both unlimited defaults and finite overrides. The MCP elapsed-time kill test is gone. Cancellation and output handling remain covered.
- The old task cap suite’s unreadable and missing board tests moved into `tests/tasks.rs`. Three concurrent rounds now check that all 24 disjoint tasks can run. Separate overlap tests still require exclusion.

## What remains and why

- Shared `build/`, the 20 GB disk floor, the job disk reserve and automatic cleanup protect the machine. File claims and OS locks prevent simultaneous conflicting writes. RAM and CPU thresholds provide warnings. No agent count is enforced.
- `max_resumes` prevents crash recovery loops. `test_output_wait_seconds` applies after a child has exited when a descendant holds a pipe open. Test worker counts, retained output sizes, cancellation and secret scrubbing still serve the runner. The MCP request buffer is unrelated to merging.
- The standalone API clients keep spending controls, HTTP response timeouts and sandbox probes. `scripts/shadow_canary.py` checks tool isolation for the client, with an explicit model required for a live probe. It never approves a merge. Coder benchmarks still bound deliberately hanging submissions. Historical queue analytics, benchmark inputs, reports, checkpoint refs, Windows support used by CI and the archived capture script remain useful. No external research files, assets, Git history or licenses changed.
- Linux fixes cover portable process launches and termination, executable Git hooks, Windows drive-prefix rejection, stable checkpoint dates, worktree-local test directories, zstd archive fixtures, and handling failed Codex usage and reused file inodes. The benchmark harness uses the native binary and process groups. Its list-timeout test forces an expired deadline so fast hosts still exercise the failure path.
- Forge’s sweep test expected the old 0.015 damping value. The barrier-contact change documented in `domains/physics/crash-sim/validation/CAR.md` and the checked-in scenarios use 0.018. The test now checks 0.018 with the same five-place precision. No simulation or calibration data changed.

## Verification on Linux

Rust 1.100.0 and Python 3.14.4. Root Cargo commands used `CARGO_TARGET_DIR=/home/theobeast/.cache/bs-rules-target` and offline resolution, with one heavy build at a time. The linked Forge worktree was temporarily visible at `projects/forge`. The coder harness ran in a temporary local checkout using the real Linux executable, so it could take checkpoints without writing to the read-only main checkout.


| Root Rust command | Result |
| --- | --- |
| `cargo fmt --all -- --check` | Passed after formatting. The baseline failed in 51 files. Formatting is in a separate commit. |
| `cargo clippy -j 2 --locked --offline -p broadsword --all-targets -- -D warnings` | Passed |
| `cargo build -j 2 --offline --locked -p broadsword` | Passed |
| `cargo test --locked --offline -p broadsword -j 2 --no-fail-fast -- --test-threads=2` | 618 passed, 0 failed, 0 ignored |
| `cargo test -j 2 --locked --offline -p broadsword --test worktrees -- --test-threads=2` | 43 passed again after normalizing the expected worktree path |

Python discovery used `python3 -I -B -m unittest discover -s <directory> -v` in each repository. The first six directories belong to Broadsword. The last two belong to Forge.

| Directory | Ran | Passed | Failures | Test errors | Existing skips |
| --- | ---: | ---: | ---: | ---: | ---: |
| `scripts` | 531 | 509 | 2 | 2 | 18 |
| `clients` | 198 | 143 | 0 | 36 | 19 |
| `bench/coder` | 80 | 58 | 0 | 22 | 0 |
| `bench/drift` | 33 | 33 | 0 | 0 | 0 |
| `bench/instruct` | 31 | 31 | 0 | 0 | 0 |
| `bench/reviewer` | 71 | 50 | 0 | 21 | 0 |
| Forge `scripts` | 6 | 6 | 0 | 0 | 0 |
| Forge `domains/physics/crash-sim/validation` | 100 | 98 | 0 | 0 | 2 |

**Python remains partially blocked.** Of 1,050 tests run, 928 passed, 39 had existing skips and 83 reported failures or errors. The client runner also reported a class setup error, bringing its error count to 37. The 64 tests in `test_openai_review.ReviewTests` could not start and are outside the table’s run count.

- The sandbox denied creation of local sockets with `PermissionError [Errno 1]`. That affected the Dinnerbell HTTP server, two Codex canary tests, MCP and client spending tests, both benchmark HTTP suites and the review class setup. No networked or paid call was needed for the reset.
- Forge’s locked dependencies are unavailable offline, starting with `meshopt`. This blocked `test_real_workspace_passes_supply_chain_gate` and `test_live_forge_passes_check_deps`. The `test_missing_native_target_fails_the_lane` negative control received the missing dependency error before Cargo could report the missing test target. The real Cargo checks and assertions remain. No full Forge Rust build is claimed.
- Root skips cover 36 platform-specific checks, including NTFS features, and one opt-in real Codex canary. The two Forge skips require `reference/nhtsa-pairs`. No skip was added to make a suite pass.

## Local checkout details

Broadsword started at `c5c4bb5`. Commit `e7b00be` replaces the rules and removes evidence requirements. Commit `96ae828` removes the queue, scheduling and reviewer machinery. Commit `04c878c` contains Rust formatting and a test path correction. The summary commit also removes the one-hour defaults in `scripts/node_check.py` and `scripts/fresh_clone_check.py`. Both still accept an explicit `--timeout`. Forge advanced from `6570c3a` to `c0fa33e`.

The sandbox mounted both worktree Git metadata directories read-only. The shared Git repositories were writable. I used temporary indexes, created local commit objects and advanced each existing branch with the previous commit as a guard. Both worktrees matched the committed trees when verified with the temporary indexes. The ordinary indexes still describe the starting commits, so normal Git status can show misleading staged reversals. Before staging any further edits, run `git restore --staged -- :/` once in each worktree from a shell with writable Git metadata. This refreshes only the index and leaves working files unchanged.
