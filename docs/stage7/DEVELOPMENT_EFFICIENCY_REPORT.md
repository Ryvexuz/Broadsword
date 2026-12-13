# Stage 7 Development Efficiency Report (Wave 7I — Milestone M6a)

**Historical measurements.** M6a introduced a shorter feedback loop. The records do not establish a speedup for equivalent work or unchanged coverage.

## 1. Feedback latency and test scope

| Recorded run | Wall time | Scope |
|---|---:|---|
| Baseline `broadsword test broadsword` | 4,737.79 s | 1,031 passes including repeated registrations. `queue.rs` took 1,482.56 s. |
| M6a `cargo test --offline --locked -p broadsword --lib` | 58.82 s cold, 38.90 s warm | 419 library passes per run. Test execution took 40.21 s cold and 38.78 s warm. Integration targets were excluded. |
| M6a `python -I -B scripts/verify_swarm.py --tier tier-0` | 68.46 s | `dag-license` (29.16 s) and `unit` (39.30 s, 419 passes). This preset met the 90 s target in the reported run. |
| M6a `cargo test --offline --locked -p broadsword` | 3,218.47 s | 938 passes across 32 targets including the 419 library cases (38.52 s). `queue.rs` took 663.43 s. |

The full runs differ by 93 reported passes. The library run omits integration work, and the queue target itself changed. None of these pairs isolates the effect of optimization. The M6a summary reports zero failures, ignored tests or skips. An earlier `tests/jobs.rs` trial with a 2 s pre-truncation delay failed the 150 MB working-set limit at 212 MB. Restoring the 4 s delay with marker-based exit synchronization passed in 22.80 s. Clippy (`cargo clippy --offline --locked -p broadsword --all-targets -- -D warnings`) recorded 1.07 s and exit 0.

### Registration audit

The following Windows inventories come from committed sources. To reproduce, build each revision with `cargo test --offline --locked -p broadsword --no-run --message-format=json` in a separate test-profile build namespace. For every emitted test executable, run `--list --format terse`. Compare names within targets. Listing cases does not execute them.

| Broadsword revision | Test targets | Main | Library | Integration | Registrations |
|---|---:|---:|---:|---:|---:|
| `8371ca17641423426995de13634d47653d0f58f2` (baseline) | 31 | 394 | — | 637 | 1,031 |
| `1fbac288fc18a1f748329972c64dbc4753079d70` (clean M6a parent) | 32 | 0 | 413 | 517 | 930 |
| `a5d9e3c6a6cfd4bb2cc32caed08c736ff702b556` (M6a commit) | 32 | 0 | 419 | 519 | 938 |

- **Main to library.** 393 names moved unchanged. The config test `native_keys_are_required_and_relative` became `native_keys_default_from_manifest_and_validate_relative` as manifest defaults changed the requirement. The library added 25 other names.
- **Repeated registrations.** Baseline integration targets included source modules by path. Resolve `j` to `json` and `priority_lock` to `lock`. Seven targets (`affected`, `deprule`, `mcp`, `mcp_call`, `queue`, `tasks`, `worktrees`) each lost nine JSON registrations. `wtgit` lost 32 config, 11 scrub and two wtgit registrations. `buildsrc` lost seven lock registrations. `buildsrc`, `recovery` and `secrets` each lost four sys registrations. All 127 also appeared in the baseline main binary.
- **Integration cases.** All remaining 510 names stayed in their targets. Nine appeared for the first time, four in `queue` and one each in `checkpoint_secret`, `install`, `mcp_call`, `scrub` and `tasks`. Queue went from 82 to 77 registrations.

This reconciles `1,031 − 127 + 25 + 9 = 938`. Matching names cannot establish identical assertions, execution contexts or coverage.

### Limits of the timing evidence

The summary below describes a dirty checkout based on `1fbac28`, dev profile and one repetition. The [unified M6a record](STAGE7_BENCHMARK_RESULTS.json) lists the same base with no dirty files, release profile and three repetitions. Its Cargo command omits `--release`. Only the later committed inventory matches the reported 938 passes. That count cannot identify the exact timed source tree.

The six hashes below match files from `a5d9e3c`. The unified record’s 20 top-level hashes cover source, manifests and model weights at the later Stage 7 snapshot (`6c6dab6` and Forge `ab17c48`). Three of the six shared paths differ between snapshots (`build.rs`, `verify_swarm.py` and `housekeeping.py`). Neither record binds raw timing logs. A speedup claim would require pinned builds, matched cases and assertions, identical profiles and cache conditions, and repeated runs with hashed logs.

## 2. Harness Runtime & Operability (`crates/broadsword`)

### 2.1 Binary Build Provenance (`crates/broadsword/build.rs`, `src/lib.rs`, `src/tools/handlers.rs`, `src/job/recorded.rs`, `src/mcp.rs`)
- Added std-only `build.rs` resolving `git rev-parse HEAD`, `git status --porcelain`, and UTC timestamp (`YYYY-MM-DDTHH:MM:SSZ`) into `BROADSWORD_GIT_SHA`, `BROADSWORD_GIT_DIRTY`, and `BROADSWORD_BUILD_TIMESTAMP`, watching `.git/HEAD`, the active ref, and `.git/index`.
- Verified live `build\debug\broadsword.exe status` prints `build: 0.1.0 (<40-hex sha>, dirty, built <utc>)`; `job/recorded.rs` stamps `broadsword_sha`, `broadsword_dirty`, and `broadsword_built` into every `.rec`; `mcp.rs::run` logs provenance in `mcp.log`.

### 2.2 Concurrent Read-Only MCP Worker (`crates/broadsword/src/mcp.rs`, `tests/mcp_call.rs`)
- Refactored child execution into `execute_child(...)` and added `ReadOnlySlot` + bounded `ro_queue` for `read_only` tools (`status`, `projects`, `jobs`, `tools`, `task_list`, `task_show`, `task_check`, `worktree_list`, `queue_list`, `queue_show`).
- While a mutating call runs, `poll_input` answers `ping`, dispatches/queues `read_only` tools concurrently, writes completed JSON-RPC lines atomically, and honors `notifications/cancelled` for mutating, active read-only, queued read-only, and pending requests.
- End-to-end test `read_only_tool_responds_while_mutating_call_runs` in `tests/mcp_call.rs` verifies `status` returns with `build:` well before a 40s `run` call completes.

### 2.3 Physical RAM & OS Commit-Charge Admission (`crates/broadsword/src/sys.rs`, `src/slot_gate.rs`)
- Added `sys::Commit` + `sys::commit()` reading `GlobalMemoryStatusEx` (`avail_page_file`/`total_page_file`) on Windows and `/proc/meminfo` (`CommitLimit`/`Committed_AS` with RAM+Swap fallback) on POSIX.
- Updated `slot_gate::check_start` to run `sampled_memory_gate` / `memory_gate` before CPU sampling, enforcing both `ram_warn_percent` and `commit_warn_percent(ram_warn_percent)` and failing closed on unreadable, zero, negative, or non-finite readings.

### 2.4 `install_dir` Isolation & `housekeeping.py` 20 GB Floor (`src/install.rs`, `scripts/housekeeping.py`, `tests/install.rs`)
- Preserved shipped `build/bin` compatibility while adding `install::install_dir_inside_build` and integration test `install_outside_build_dir_survives_build_cleanup` proving `install_dir = "tools/bin"` survives full `build/` deletion (`cargo clean`).
- Updated `scripts/housekeeping.py` to enforce `MIN_DISK_FLOOR_GB = 20.0` (refusing `< 20.0` in `load_config`), protect root `tools/` in `PROTECTED_ROOT_NAMES`, and dynamically protect configured `install_dir` in `validate_clean_path` / `run_clean`.
- Live `python -I -B scripts/housekeeping.py audit`: `Disk free: 39.103 GiB (41.99 GB) | floor=20.0 GB | below_floor=False | Stray target/ directories: 0`.

### 2.5 Test Wait Speedups (`crates/broadsword/tests/{support/mod,install,mcp_call,jobs,queue}.rs`)
- Added `support::wait_ceiling_factor()` (`BROADSWORD_TEST_WAIT_CEILING_FACTOR`, default `5`) in `tests/queue.rs` with 20ms poll cadence.
- Replaced blind sleeps with deterministic readiness probes (`initialize` handshake in `tests/install.rs`, `mcp.log` cancellation check in `tests/mcp_call.rs`, `FLOOD_DONE` marker sync on `b` in `tests/jobs.rs::sideflood`).

## 3. Intelligence Efficiency, Spend Governance & Cross-Platform Python

- **Dynamic Review Routing, Tail Budgeting & Loop Breaking (`src/queue/review/gate.rs`, `src/queue/review.rs`):**
  - Added `gate::routing_tier(risk, diff_bytes)` (`fast-low` <= 16 KiB, `standard-low`, `high-escalated`) recorded on queue entries.
  - Added `trim_check_tail` trimming oversized non-diff `check_tail` logs to head + tail on line boundaries (never cutting diffs).
  - Added `repeated_blocking_findings` loop-breaker detection recording `loop_breaker` metadata and appending escalation diagnostics across recurring rejections. In Repair Round 1 (`a0c7b1a`), `prev_blocking` / `loop_breaker` propagation was wired end-to-end through `queue/add.rs`, `queue/mod.rs`, and `queue/review.rs` across subsequent queue submissions.
- **Atomic Pre-Call Spend Reservation & Context Compaction (`clients/openai_review.py`, `clients/openai_mcp.py`, `clients/codex_coder.py`):**
  - Closed `REV-PY-04` race: added `reserve_gate` / `release_reservation` writing `<day>.reservations.json` under `day.lock` with live-PID + TTL (`1800s`) pruning and releasing atomically inside `record_spend`.
  - Wired `reserve_gate` and `compact_history` (keeping system + initial prompt + recent turns within `max_total_chars`) into `openai_mcp.py::run_agent`.
  - Fixed `codex_coder.py::check_attacks_stay_in_lab` to detect POSIX absolute paths, normalized `\` escapes, and Windows UNC paths when invoked on POSIX; fixed `$(dirname "$0")` shim bugs in `clients/test_{openai_review,codex_coder}.py`.
- **Cross-Platform Python Verification & Agent Pause Guard (`scripts/auto_agent.py`, `scripts/test_*.py`):**
  - Added `broadsword.paused` check in `scripts/auto_agent.py::check`.
  - Windows `clients/test_openai*.py`: `121 passed, 0 failed, 0 skipped`; `test_codex_coder.py` targeted check `3/3 OK`.
  - WSL `Ubuntu` `clients` discovery: `217 ran -> OK (19 Windows-only skipped)`.
  - Windows updated `scripts`: `test_fresh_clone_check` (`25/25`), `test_forge_merge` (`20/20`), `test_native_deps` (`16/16`), `test_housekeeping` (`12/12`), `test_verify_swarm` (`15/15`), `test_dev_metrics`, `test_baseline`, `test_auto_agent`, `test_cold_move`, `test_start_driver`, and `test_reapply` all `OK`. Subsequent M6b (`c9c2f1e`) and Repair Round 1 (`a0c7b1a`) fixes also resolved the earlier M6a-time Windows drift so `test_roadmap_status.py`, `test_shadow_canary.py`, and `test_housekeeping.py` now all pass cleanly (`exit 0`, zero failures).
  - WSL `Ubuntu` `test_fresh_clone_check` + `test_housekeeping`: `37 ran -> OK (2 skipped)`.

## 4. Verification Tiers 0–4 & LARE-Compatible Experiment Ledger

| Tier | Scope | `verify_swarm.py` Preset | Target | Historical preset timing |
|---|---|---|---|---|
| **Tier 0** | `dag-license` + library tests | `--tier tier-0` | `< 90s` | 68.46 s including both lanes |
| **Tier 1** | `dag-license`, `native-zero-skip`, `unit`, `security-clients` | `--tier tier-1` | `< 180s` | No combined timing recorded here |
| **Tier 2** | Tier 1 + harness integration | `--tier tier-2` | `< 600s` | No preset timing recorded here. The package run above used a different command. |
| **Tier 3** | Full verification swarm | `--tier tier-3` | `< 1200s` | No preset timing recorded here |
| **Tier 4** | Release qualification target | `--tier tier-4` | Release | No preset timing recorded here |

- **LARE-Compatible Experiment Ledger (`broadsword-lare-experiment-v1`):** Added `verify_swarm.evidence_to_lare_record`, `dev_metrics.build_lare_experiment_record` (`--lare-json`), and `baseline.comparison_to_lare_record`, strictly scoped inside Broadsword (`quarantine_scope = "broadsword-only"`, `C:\Users\setup\Desktop\LL` @ `93aa30c` untouched).

## 5. Historical summary (`broadsword-evidence-v1`)

```json
{
  "schema_version": "broadsword-evidence-v1",
  "claim_or_gate_id": "m6a_tier0_and_harness_efficiency",
  "timestamp_utc": "2026-12-12T02:10:00Z",
  "revisions": {
    "broadsword_root": "1fbac288fc18a1f748329972c64dbc4753079d70",
    "forge": "7ee414ba8634e26373b74546e8c84ba86889b7dc",
    "dirty_files": [
      "crates/broadsword/build.rs",
      "crates/broadsword/src/lib.rs",
      "crates/broadsword/src/mcp.rs",
      "crates/broadsword/src/slot_gate.rs",
      "crates/broadsword/src/sys.rs",
      "crates/broadsword/src/install.rs",
      "crates/broadsword/src/tools/handlers.rs",
      "crates/broadsword/src/job/recorded.rs",
      "crates/broadsword/src/queue/review.rs",
      "crates/broadsword/src/queue/review/gate.rs",
      "scripts/verify_swarm.py",
      "scripts/housekeeping.py",
      "clients/openai_review.py"
    ]
  },
  "environment": {
    "os": "Windows 11 (AMD64)",
    "cpu": "AMD64 Family 25 Model 124 Stepping 0, AuthenticAMD",
    "gpu": null,
    "ram_gb": 15.27,
    "rustc_version": "rustc 1.100.0 (0ef1bc386 2026-11-09)",
    "python_version": "3.13.15",
    "cargo_profile": "dev"
  },
  "command": [
    "cargo",
    "test",
    "--offline",
    "--locked",
    "-p",
    "broadsword"
  ],
  "repetitions": 1,
  "counts": {
    "passed": 938,
    "failed": 0,
    "ignored": 0,
    "skipped": 0
  },
  "metrics": {
    "wall_s": 3218.47,
    "tier0_swarm_s": 68.4559,
    "queue_rs_s": 663.43,
    "clippy_s": 1.07,
    "lib_warm_s": 38.9,
    "lib_cold_s": 58.82
  },
  "artifact_hashes_sha256": {
    "crates/broadsword/build.rs": "9136dc111fe99671d726a39e7061d7135b09822f473fa4162d910f0eebb63836",
    "crates/broadsword/src/mcp.rs": "50590623d0aee06b66527bf0a574cbea82243e40ff4efb543575387b24ec0d9d",
    "crates/broadsword/src/slot_gate.rs": "b0e7a4a4c7ad137da79649700e536f6a99e492afcae8cc5ceff41462cbbdd1b4",
    "scripts/verify_swarm.py": "17740e35434f239a14562ffaa8c6a70898b9070f6c5dcbfe8762040798ebb64d",
    "scripts/housekeeping.py": "23950e575d03fc03eb02a0f5c89de2126d9fd9d925b1a793829c7e01546730ec",
    "clients/openai_review.py": "cdc742db269a45f8ba994aee572cb44db70f9a2ac74701b20b48bcb5dfcee18b"
  },
  "comparator_results": [
    {
      "comparator": "M6a harness vs Stage 7 baseline (broadsword test broadsword)",
      "verdict": "FAIL_UNMATCHED_WORK",
      "metrics": {
        "wall_s": 3218.47,
        "lib_warm_s": 38.9
      },
      "baseline_metrics": {
        "wall_s": 4737.79,
        "queue_rs_s": 1482.56,
        "passed": 1031
      },
      "candidate_metrics": {
        "wall_s": 3218.47,
        "queue_rs_s": 663.43,
        "passed": 938,
        "lib_warm_s": 38.9
      },
      "losing_cases": [
        "Tests/jobs.rs sideflood peaked at 212 MB working set when pre-truncation sleep was cut to 2s instead of 4s; 4s pre-truncation delay retained for correctness while marker polling eliminated the 14s blind wait on test b",
        "At 1fbac28 snapshot, non-M6a checks in scripts/test_roadmap_status.py (M5b-2 solver.rs split) and scripts/test_shadow_canary.py failed until M6b (c9c2f1e) and Repair R1 (a0c7b1a), after which test_roadmap_status.py, test_shadow_canary.py, and test_housekeeping.py all pass cleanly",
        "Queue registrations changed from 82 to 77. No matched timing comparison or hashed raw timing logs are available in these records."
      ],
      "equivalence_basis": "Unmatched workloads. Full runs reported 1031 and 938 passes. The isolated library subset reported 419."
    }
  ],
  "verdict": "PASS_WITH_CAVEATS",
  "harness_qualification": {
    "matched_work": false,
    "raw_timing_logs_hashed": false,
    "current_coverage_verified": false,
    "verified_repetitions": null,
    "provenance": "The M6a summary reports a dirty dev run with one repetition. The unified M6a record reports clean release with three. Clean 1fbac28 lists 930 cases. The 938 cases at a5d9e3c do not identify the timed checkout.",
    "details": "DEVELOPMENT_EFFICIENCY_REPORT.md"
  }
}
```
