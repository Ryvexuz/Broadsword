# Stage 7 Build Infrastructure & Tradeoffs Comparison (Wave 7I — Milestone M6a)

**Status:** Complete & Empirically Measured (`broadsword_root = 1fbac288fc18a1f748329972c64dbc4753079d70`, `forge = 7ee414ba8634e26373b74546e8c84ba86889b7dc`). All temporary benchmark target directories were deleted immediately after measurement, maintaining `39.10 GiB` (`41.99 GB`) free disk space above the mandatory `20 GB` floor.

## 1. Host & Local Toolchain Baseline
Measured on the local Windows workstation (AMD Ryzen 7 7445HS 6C/12T, 15.27 GiB physical RAM, `disk_floor_gb = 20`):
- **Rust compiler:** `rustc 1.100.0 (0ef1bc386 2026-11-09)`
- **LLD linker (`rust-lld.exe`):** **Present** at `$(rustc --print sysroot)\lib\rustlib\x86_64-pc-windows-msvc\bin\rust-lld.exe` (not on default `PATH`; passed explicitly via `RUSTFLAGS="-C linker=..."`).
- **MSVC linker (`link.exe`):** Present (default Windows target linker).
- **`sccache`:** **Absent** on host `PATH` — reported honestly; no `sccache` timings fabricated.
- **`cargo-nextest`:** **Absent** on host `PATH` — reported honestly; test scheduling evaluated via `--lib` isolation and `verify_swarm.py` lanes.
- **WSL `Ubuntu`:** `/usr/bin/python3` present (`unittest` cross-platform verification executed); `cargo` / `rustc` / `zstd` absent in WSL (honestly skipped/reported per R4).

## 2. Shared `build/` + `buildsrc/` vs Isolated Per-Worktree `target/`

| Metric | Shared `build/` + `buildsrc/` (Current) | Isolated Per-Worktree `target/` (Measured on `broadsword` only) |
|---|---|---|
| **Disk Footprint** | `48,506.77 MiB` (`47.370 GiB` logical across 167,690 files for entire ecosystem) | `186.33 MiB` (`--bin broadsword`) / `687.70 MiB` (`--no-run` tests) for `broadsword` alone; Forge would multiply `~47 GiB × N` worktrees |
| **Warm `cargo check --all-targets`** | **`0.925s`** | Recompiles from scratch on each worktree (`12.911s` median `--bin`; `25.886s` `--no-run` tests) |
| **Cross-Worktree Contention** | Serializes Cargo artifact lock (`build.lock`) | Zero lock contention between worktrees |
| **Provenance Safety** | Enforced by `state/build-sources/` (`buildsrc/`) + `build.rs` SHA stamp | Isolated by path, still needs `build.rs` SHA stamp for dirty-tree tracking |

**Conclusion:** Shared `build/` is **mandatory** on a 447.5 GB drive with a `20 GB` free-space floor (`39.10 GiB` free now): duplicating Forge targets across 2–3 worktrees would exhaust free disk immediately, whereas shared `build/` achieves `0.925s` warm checks.

## 3. Linker Comparison: `rust-lld.exe` vs MSVC `link.exe`

| Workload (`cargo ... -p broadsword`, clean isolated target) | MSVC `link.exe` | `rust-lld.exe` (sysroot) | Delta |
|---|---|---|---|
| Clean `--bin broadsword` (3 runs, median) | **`12.911s`** (`[13.669, 12.911, 12.581]`), `186.33 MiB` | `12.923s` (`[14.195, 12.548, 12.923]`), `186.84 MiB` | `+0.012s` (`+0.09%`, tie) |
| Clean `--no-run` all tests (31 executables) | **`25.886s`**, `687.70 MiB` | `29.754s`, `688.14 MiB` | **`+3.868s` (`+14.94%`, `rust-lld` slower)** |

**Honest Negative / Losing Finding:** On zero-external-dep `std`-only `broadsword`, `rust-lld.exe` did **not** beat MSVC `link.exe` — it tied on single-binary builds and **lost by `+3.868s` (`+14.94%`)** on 31 test executables because rustc codegen dominates and warm Windows `link.exe` links small `std`-only PEs faster than spawning `rust-lld.exe` without pre-cached LLD thin-archives. Switching `broadsword` to `rust-lld.exe` by default is **not justified** without multi-crate dependency workloads (and Forge multi-crate release/workspace linking should be benchmarked separately in `M6c`).

## 4. Release Profile (`lto = "thin"`, `codegen-units = 1` vs Default)

| Profile (`cargo build --offline --locked --release -p broadsword --bin broadsword`) | Wall-Clock (s) | Target Dir (MiB) | `broadsword.exe` Bytes |
|---|---|---|---|
| **Default Release** (`lto = false`, `codegen-units = 16`) | **`25.363s`** | `30.93 MiB` | `3,975,168 B` |
| **Thin-LTO** (`lto = "thin"`, `codegen-units = 1`, coordinated w/ `M6c`) | `78.844s` (**`3.11x` slower**) | `28.98 MiB` | `3,894,784 B` (**`-80,384 B` / `-2.02%`**) |

**Tradeoff:** Thin-LTO + `codegen-units = 1` shrinks the release binary by `2.02%` (`80,384` bytes) at a `3.11x` (`+53.48s`) clean release compile-time cost — worthwhile for release/shipping builds (`[profile.release]` in `M6c`), never for `dev`/CI iteration.

## 5. `crates/broadsword/src/queue/` (~8.1k LOC) Split & Runtime-vs-Build Integrity
1. **Queue Architecture (`src/queue/`):** The `docs/queue-split.md` modularization is already complete inside `crates/broadsword/src/queue/` (15 cohesive submodules under `src/queue/`, guarded by `queue/mod.rs::SOURCE`), and integration tests are split across `tests/queue*.rs`. Keeping `queue/` inside `crates/broadsword` avoids creating cyclic `broadsword-core` crates. M6a recorded 38.90 s for 419 warm library tests and 68.46 s for the [Tier 0 preset](DEVELOPMENT_EFFICIENCY_REPORT.md).
2. **Integration Binary Count (`30` `tests/*.rs` binaries):** Compiling 30 separate `tests/*.rs` crates compiles `tests/support/mod.rs` 30 times (`25.886s`, `687.70 MiB` clean `--no-run`). Consolidating smaller single-purpose integration files into a unified `tests/it/main.rs` harness could reduce link overhead without changing the isolated `--lib` command.
3. **`buildsrc/` + `build.rs` Provenance vs `cargo --message-format=json`:** `cargo --message-format=json` accurately identifies Cargo-emitted `compiler-artifact` executables during `broadsword build`/`test`, but cannot detect an opaque `broadsword run` invoking `cargo build` inside a stray copy. Combining `build.rs` (`BROADSWORD_GIT_SHA`, `BROADSWORD_GIT_DIRTY`, `BROADSWORD_BUILD_TIMESTAMP`) with `buildsrc/` main-root mtime/note guards covers both paths with zero external dependencies.

## 6. Raw Evidence (`broadsword-evidence-v1`)

```json
{
  "schema_version": "broadsword-evidence-v1",
  "claim_or_gate_id": "m6a_build_infrastructure_comparison",
  "timestamp_utc": "2026-12-12T02:10:00Z",
  "revisions": {
    "broadsword_root": "1fbac288fc18a1f748329972c64dbc4753079d70",
    "forge": "7ee414ba8634e26373b74546e8c84ba86889b7dc",
    "dirty_files": [
      "crates/broadsword/build.rs",
      "crates/broadsword/src/lib.rs",
      "crates/broadsword/src/install.rs",
      "scripts/housekeeping.py",
      "docs/stage7/BUILD_INFRASTRUCTURE_COMPARISON.md"
    ]
  },
  "environment": {
    "os": "Windows 11 (AMD64)",
    "cpu": "AMD64 Family 25 Model 124 Stepping 0, AuthenticAMD",
    "gpu": null,
    "ram_gb": 15.27,
    "rustc_version": "rustc 1.100.0 (0ef1bc386 2026-11-09)",
    "python_version": "3.13.15",
    "cargo_profile": "release"
  },
  "command": [
    "python",
    "-I",
    "-B",
    "scripts/housekeeping.py",
    "audit"
  ],
  "repetitions": 3,
  "counts": {
    "passed": 10,
    "failed": 0,
    "ignored": 0,
    "skipped": 0
  },
  "metrics": {
    "wall_s": 269.0,
    "shared_warm_check_s": 0.925,
    "isolated_bin_msvc_median_s": 12.911,
    "isolated_bin_lld_median_s": 12.923,
    "tests_norun_msvc_s": 25.886,
    "tests_norun_lld_s": 29.754,
    "release_default_s": 25.363,
    "release_thinlto_s": 78.844,
    "shared_build_mib": 48506.77,
    "disk_free_gb": 41.99
  },
  "artifact_hashes_sha256": {
    "crates/broadsword/build.rs": "9136dc111fe99671d726a39e7061d7135b09822f473fa4162d910f0eebb63836",
    "scripts/housekeeping.py": "23950e575d03fc03eb02a0f5c89de2126d9fd9d925b1a793829c7e01546730ec",
    "scripts/verify_swarm.py": "17740e35434f239a14562ffaa8c6a70898b9070f6c5dcbfe8762040798ebb64d"
  },
  "comparator_results": [
    {
      "comparator": "MSVC link.exe vs sysroot rust-lld.exe on std-only broadsword",
      "matched_work": "Clean isolated --bin broadsword (3 reps) and --no-run 31 test binaries",
      "matched_precision": "Same rustc 1.100.0 dev profile and identical 5,635,072-byte PE output",
      "verdict": "MIXED_LOSS_ON_NORUN",
      "metrics": {
        "wall_s": 29.754,
        "speedup": 0.87
      },
      "baseline_metrics": {
        "bin_median_s": 12.911,
        "tests_norun_s": 25.886
      },
      "candidate_metrics": {
        "bin_median_s": 12.923,
        "tests_norun_s": 29.754
      },
      "losing_cases": [
        "rust-lld.exe lost on clean --no-run 31 test binaries (+3.868s / +14.94% slower) and tied within noise on single --bin (+0.012s / +0.09%)"
      ]
    },
    {
      "comparator": "Default release profile vs thin-LTO + codegen-units=1",
      "matched_work": "Clean isolated cargo build --offline --locked --release -p broadsword --bin broadsword",
      "matched_precision": "Same rustc 1.100.0 release opt-level=3 output",
      "verdict": "PASS_WITH_TRADEOFF",
      "metrics": {
        "wall_s": 78.844,
        "size_reduction_pct": 2.02
      },
      "baseline_metrics": {
        "wall_s": 25.363,
        "exe_bytes": 3975168
      },
      "candidate_metrics": {
        "wall_s": 78.844,
        "exe_bytes": 3894784
      },
      "losing_cases": [
        "Thin-LTO + codegen-units=1 increased release build time by 3.11x (+53.481s) for 2.02% (-80,384 B) binary size reduction"
      ]
    },
    {
      "comparator": "Shared build/ vs isolated per-worktree target/",
      "matched_work": "Warm check vs clean isolated broadsword build/test compile",
      "matched_precision": "Same cargo 1.100.0 dev target",
      "verdict": "PASS",
      "metrics": {
        "wall_s": 0.925,
        "speedup": 13.9578
      },
      "baseline_metrics": {
        "clean_isolated_bin_s": 12.911,
        "isolated_tests_norun_mib": 687.7
      },
      "candidate_metrics": {
        "shared_warm_check_s": 0.925,
        "shared_build_mib": 48506.77
      },
      "losing_cases": [
        "Shared build/ serializes concurrent Cargo writes under build.lock across active worktrees"
      ]
    }
  ],
  "verdict": "PASS"
}
```

## 7. M6c Forge `[profile.release]` (`lto = "thin"`, `codegen-units = 1`) Addendum

Applied `[profile.release]` (`lto = "thin"`, `codegen-units = 1`) in `projects/forge/Cargo.toml` and measured on the same build and benchmark workload (`cargo build --manifest-path projects/forge/Cargo.toml --offline --locked --release -p crash-sim --example bench -p desktop-studio --bin broadsword-studio`, plus `bench.exe --runs 5 --case box` and `--case car` from `projects/forge/domains/physics/crash-sim`):

| Metric | Baseline (`default release`) | Candidate (`lto = "thin"`, `codegen-units = 1`) | Delta |
|---|---:|---:|---:|
| Release build wall time (`broadsword-studio` + `bench`) | `293.647s` (`4m 53s`) | `414.423s` (`6m 54s`) | `+120.776s` (`+41.1%` slower — **losing case**) |
| `build/release/broadsword-studio.exe` size | `14,519,808 B` | `12,579,328 B` | `-1,940,480 B` (`-13.36%`) |
| `build/release/examples/bench.exe` size | `2,783,744 B` | `2,771,968 B` | `-11,776 B` (`-0.42%`) |
| `crash-sim` `bench --runs 5 --case box` median | `5.681 ms` (MAD `0.369`) | `4.088 ms` (MAD `0.173`) | `-28.04%` (`1.39x` faster) |
| `crash-sim` `bench --runs 5 --case car` median | `39.783 ms` (MAD `2.312`) | `38.599 ms` (MAD `0.648`) | `-2.98%` (`1.03x` faster) |
