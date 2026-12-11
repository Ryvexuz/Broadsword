# `broadsword.toml` Configuration Reference

All harness limits, directory paths, queue policies, and external tool settings live in `broadsword.toml` at the repository root. Every setting is documented below along with its operational rationale and revert notes.

---

## Core Root, Agents & Monitoring

| Key | Value / Type | Description |
| --- | --- | --- |
| `root` | `"."` | Base directory; all relative paths resolve from here. |
| `disk_floor_gb` | integer (`20`) | Free-space floor in GB; jobs pause and cleanup runs below this threshold. |
| `cleanup_every_hours` | positive int | Minimum interval between automatic scratch/build sweeps. |
| `scratch_max_age_hours` | positive int | Age after which files in `scratch_dir` are deleted by `cleanup`. |
| `max_agents` | positive int | Maximum active coder tasks across all projects (`task start` refuses at cap). Reduced from 30 to 2 (2026-11-29) to prevent RAM exhaustion; raise only after clean merges. |
| `max_queued` | positive int | Maximum open merge-queue entries before `task start` refuses new work. |
| `queue_entry_read_wait_ms` | positive int | Total backoff budget while `task start` re-reads a queue entry file on transient sharing/antivirus holds; short next to `task_lock_wait_seconds`. |
| `stall_restart_lines` | positive int | Consecutive `ORCH STALL` lines before `scratch/tick-loop.ps1` calls `scripts/restart-orch.ps1`. |
| `stall_restart_timeout_seconds` | positive int | Timeout for stall restart execution. |
| `ready_lint_args` | string | Arguments passed to `scripts/readiness.py` for brief lint bounds. |
| `stale_claim_hours` | positive int | Hours without commit or worktree change before `scripts/stale_claims.py` flags a running task (report-only). |
| `auto_agent_timeout_minutes` | positive int | `scripts/auto_agent.py` process-tree timeout per audit/review job. |
| `auto_agent_min_gap_minutes` | positive int | Minimum cooldown in minutes between starts of the same `auto_agent` job. |
| `auto_agent_max_starts_per_day` | positive int | Per-job UTC daily start cap enforced by `scripts/auto_agent.py`. |

---

## Managed Directories & Native Dependencies

| Key | Default / Shipped | Description |
| --- | --- | --- |
| `scratch_dir` | `"scratch"` | Disposable scratch workspace (logs, copied test executables). |
| `build_dir` | `"build"` | Shared `CARGO_TARGET_DIR` across all workspace and project builds. |
| `projects_dir` | `"projects"` | Directory holding workload project repositories. |
| `state_dir` | `"state"` | Durable job records, locks, task board, and merge queue state (git-ignored, never cleaned). |
| `install_dir` | `"build/bin"` | Stable installed binary location used by `broadsword install`, MCP server, and pause hook. |
| `worktrees_dir` | `"worktrees"` | Git worktrees per task at `<worktrees_dir>/<project>/<task_id>` on branch `task/<task_id>`. Run `broadsword worktree repair` if moved. |
| `native_dir` | `"shared/native"` *(optional)* | Root folder of prebuilt wrap-first native C/C++ packages. Defaults to `shared/native` if omitted; injected into Forge builds as `FORGE_NATIVE_ROOT`. |
| `native_manifest` | `"native/manifest.toml"` *(optional)* | Pinned upstream native dependency manifest for `scripts/native_deps.py`. Defaults to `native/manifest.toml` if omitted. |
| `native_*_dir` | derived *(optional)* | Override subdirectories for `ffmpeg`, `ocio`, `clap`, `lldb_dap`, `occt`, `proj_gdal`, `usd_fixtures`, `openusd`, `oidn`, `embree`. When omitted from `broadsword.toml`, Rust defaults derive from `native/manifest.toml`; keep explicit entries if running legacy manifest checks in `scripts/native_deps.py`. |

Managed folder separation rule: `scratch_dir`, `build_dir`, `state_dir`, `install_dir`, and `worktrees_dir` must be strictly disjoint (except `install_dir` may sit inside `build_dir`).

---

## Resource Monitor & Job Runner

| Key | Description |
| --- | --- |
| `disk_check_every_seconds` | Polling cadence for `broadsword watch` free-space checks. |
| `log_max_mb` | Maximum size of `*.log` files under `scratch_dir` before tail-truncation. |
| `ram_warn_percent` / `cpu_warn_percent` | Thresholds above which `broadsword status` warns. |
| `sweep_older_than_days` | Age threshold passed to `cargo sweep --time N` during cleanup or low-disk recovery. |
| `alert_command` | Optional shell command invoked with alert text (empty disables alerts). |
| `job_disk_reserve_gb` | Headroom above `disk_floor_gb` required before starting a job. |
| `job_disk_poll_seconds` | Free-space polling cadence inside active `run`/`build`/`test`/`check` jobs. |
| `checkpoint_ignored_max_mb` | Max total git-ignored bytes saved by `run` checkpoints; `build`, `scratch`, `state`, and `target` are always excluded. Projects only capture git-ignored files when opted in via `state/checkpoint-ignored/<project>.allow`. Secret files (`.env`, `.envrc`, `.env.*`, `.env-*`, `.env_*` in any case or NTFS short-name/stream) are **never** saved or touched. |
| `checkpoint_keep_last` *(optional)* | Number of newest completed `refs/broadsword/*` checkpoint families kept per repo during cleanup (defaults to `20`). |
| `recover_lock_wait_seconds` | Wait timeout on `state/recover.lock`. |
| `max_resumes` | Maximum consecutive automatic resumes of an interrupted job before marking failed. |
| `mcp_call_timeout_seconds` | Process-tree kill timeout for MCP `tools/call` executions. |
| `mcp_output_max_kb` | Max retained stdout/stderr tail KB per MCP tool response. |
| `task_lock_wait_seconds` / `task_archive_days` | Task board lock timeout (`state/tasks/board.lock`) and archival age in days. |
| `build_lock_wait_seconds` | Wait timeout for `state/build.lock`. Held across compilation (`test` releases once binaries are copied to scratch; `run` holds to completion). Sized to outlast a full `check`. |

---

## Merge Queue, Review Gates & Execution Concurrency

| Key | Description |
| --- | --- |
| `reviewer_backend` / `reviewer_cli` | Reviewer backend (`"claude"`) and CLI binary on `PATH`. Machine-specific overrides use `BROADSWORD_REVIEWER_CLI` (must be outside repo root or inside `scratch_dir`; build outputs are rejected). |
| `reviewer_model_low` / `reviewer_model_low_advisory` | Low-risk gating model (`haiku`) and optional non-gating advisory Claude pass (`off`). |
| `reviewer_model_high` / `reviewer_model_high_fallback` | High-risk gating model (`opus`) and fallback (`sonnet`) when coder matches high model family. |
| `reviewer_model_high_gpt` | OpenAI high-risk gate via `clients/openai_review.py` under the shared daily budget cap; falls back to `reviewer_model_high_fallback` on skip/cap/error, or `"off"` to disable. |
| `reviewer_effort_high` | Effort flag (`low`, `medium`, `high`, `xhigh`, `max`) passed on `--risk high` calls. |
| `reviewer_timeout_seconds` / `reviewer_max_calls_per_entry` | Per-call timeout and total review call cap per entry before marking `blocked`. |
| `reviewer_diff_max_kb` / `reviewer_brief_max_kb` / `reviewer_check_tail_kb` | Size limits for diffs, briefs (`queue add --brief`), and check tails included in prompts. |
| `queue_lock_wait_seconds` | Wait timeout for `queue.lock` or `entries.lock` (exit 4 on busy). |
| `merge_train_max` | Max review-passed, claim-disjoint entries chained into one train (`1` disables merge trains). |
| `merge_train_wait_minutes` | Maximum wait before dispatching a short train for a project whose oldest approved entry is waiting. |
| `merge_train_lanes` | Concurrent claim-disjoint stacked train lanes (`1` serializes; projects with perf baselines always stay serial). |
| `review_parallel` | Parallel review workers under merge train (`1` serializes reviews). GPT calls stay serialized for daily cap accounting. |
| `perf_gate` / `perf_runs` | `"on"` runs `cargo run --release --offline --example bench -- --runs <N>` on checked commits for projects with `state/perf/<project>-baseline.json`, judging medians over `perf_runs` runs. |
| `queue_per_project` | `"on"` uses per-project `state/queue/<project>.queue.lock` (requires `--project` or `--entry`); `"off"` uses one global `queue.lock`. |
| `queue_auto_revert` | `"on"` automatically `git revert`s merged commits whose post-merge main check fails and holds the lane; `"off"` reports failures without reverting. |
| `queue_main_check_async` / `main_full_check_every_minutes` | `"on"` runs train main checks asynchronously (settled before fast-forward/drain exit); `main_full_check_every_minutes = 0` runs full main check on every merge. |
| `merge_fast_tests` | Optional pre-merge subset `"<project>: <test> ...; ..."`; requires `queue_auto_revert = "on"`. Test targets are verified against `cargo metadata` at check time. `""` runs full check before every merge. |
| `python_tests` | Per-project Python test scripts (`python -I -B <script>`) executed after Cargo tests pass (`""` disables). |
| `flaky_tests_file` | Optional root-relative (e.g. `state/...`) allow-list for single serial retry of flaky tests (`""` disables). |
| `bash_projects` | Space-separated projects whose queue checks require runnable `bash` on `PATH`. |
| `done_check_timeout_seconds` / `done_check_tail_lines` | Timeout (> `build_lock_wait_seconds`) and output tail limit for brief done-check commands (`donecheck.rs`). |
| `test_parallel_binaries` / `python_parallel` / `test_output_wait_seconds` | Parallelism for copied Rust test executables, post-Cargo Python test scripts, and pipe-drain wait after child exit. |
| `redact_min_chars` | Minimum secret length redacted from output/logs (all `.env` secrets are always stripped from child env regardless of length). |
| `shadow_reviewer` / `shadow_reviewer_model` / `shadow_reviewer_timeout_seconds` | Non-gating shadow review configuration (`openai` or `off`) via `clients/openai_review.py`. |
| `codex_coder_timeout_seconds` | Process-tree timeout for `clients/codex_coder.py` runs. |
| `hotspot_lines` / `hotspot_window_hours` / `hotspot_wait_hours` / `hotspot_claims` / `hotspot_commits` | Thresholds used exclusively by `scripts/hotspots.py`. |
