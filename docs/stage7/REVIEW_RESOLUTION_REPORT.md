# Stage 7 Review Resolution Report

**Registry Source:** `docs/stage7/REVIEW_RESOLUTION_REGISTRY.json` (`broadsword-review-resolution-v1`)  
**Verified Baseline:** `Broadsword@8371ca1` (`cbc2d19` code/tests), `projects/forge@3f4086e`, `LL@93aa30c` (strictly read-only quarantined)  
**Latest Verified Status Update:** `Broadsword@6c6dab6` + M7 Final Closeout / `projects/forge@ab17c48` (Repair Rounds 1 & 2)  
**Inputs Synthesized:** External review pack (`review/00_SUMMARY.md`–`07_ACTION_PLAN.md`, `review/per_crate/*`, `review/tool_output/*`), late review addenda (`d93c2a1`, `d525fd0`, `dynlib`/FFmpeg, GPU device multiplication, license compliance, Linux `crash-sim` determinism, `window-input` hang), Stage 6 verifier caveats (`scratch/render_evidence_v6/`, RTX 4050 NeDO vs XPBD, deferred harness items `mcp.rs`, `slot_gate.rs`, `BrokenPipe`, `install_dir`), Stage 7 pre-edit empirical baseline (`BASELINE_REPORT.md`: `nedo_soft_body.rs` `-1073740791` / `VUID-StandaloneSpirv-MemorySemantics-10871` halt, `4737.79s` Windows harness run, `127` unique Forge clippy warnings, `78` Codex template errors), and Greg's independent NeDO audit (`NEDO_ASSESSMENT.greg-review.md`).

---

## 1. Executive Summary & Disposition Totals

A total of **86 unique substantive findings** were cataloged and triaged under independent engineering judgment. At M0 baseline, zero findings were marked `resolved` pending verification evidence; following execution of M0–M7, Repair Rounds 1 & 2 (`a0c7b1a`/`6c6dab6` root, `601705d`/`ab17c48` Forge), and M7 final closeout (`PROGRESS.md` & `LAB_LOG.md` updated), current registry status counts stand at **`76 resolved`, `2 in_progress`, `1 open`, `5 deferred_user_auth`, and `2 rejected_with_rationale` (`86` total)**.

| Disposition | Count | Share | Engineering Meaning |
|---|---:|---:|---|
| **`accepted`** | 66 | 76.7% | Review/audit diagnosis and remediation accepted directly into Stage 7 milestones (`M0`–`M7`). |
| **`adapted`** | 14 | 16.3% | Underlying defect accepted, but raw recommendation adapted to a stronger, safer, or ADR 0005 / R1-compliant implementation. |
| **`rejected_with_rationale`** | 2 | 2.3% | Recommendation rejected with documented technical or guardrail rationale (`E3` LARE/TEMPER violation of R1; naive deletion of independent correctness oracles). |
| **`deferred_user_auth`** | 4 | 4.7% | Action explicitly gated on user authorization (`R1` / `SPEC.md` §6): outbound license choice, remote push/off-machine backup, archival sibling deletion, and physical hardware / `\\EVO-X3`. |
| **Total** | **86** | **100%** | `2 critical`, `31 high`, `33 medium`, `17 low`, `3 info`. |

---

## 2. Detailed Synthesis by Disposition

### 2.1 `accepted` (66 Findings)
All critical and high-risk security, provenance, reliability, standalone-config, duplication, determinism, and scientific-integrity findings are accepted into explicit milestone ownership:
- **Gate 0 (`M0`):** Untracked `3d image test/` (412 MB) and `review/` `.gitignore` isolation (`REV-HYG-02`), and Stage 7 feature/acquisition freeze & `max_agents = 2` hold (`REV-PROC-01`).
- **Wave 7A Harness Security (`M1a`):** Default-off ignored capture + broadened secret filter (`REV-SEC-S1`), `queue/add.rs` brief provenance & `brief_sha256` binding (`REV-SEC-S2`), `reviewer.rs` randomized diff fencing + directive detection + high-risk mechanical donecheck & disagreement blocking (`REV-SEC-S3`), `scrub.rs` rolling-tail redaction (`REV-SEC-S6`), `SSH_AUTH_SOCK`/`GIT_AUTHOR_*` allowlist (`REV-SEC-S11`), `pause.rs` `install_dir` canonical matching (`REV-SEC-S8`) + `json::parse` (`REV-SEC-S9`), `main.rs` fail-closed hook stdin (`REV-SEC-S10`), and single secret boundary for `reviewer.rs` (`REV-HAR-16`).
- **Wave 7A Forge Security (`M1b` + `M1c`):** Delete `dynlib.rs` `LoadLibraryW` fallback, enforce absolute canonical paths, consolidate 4 DLL loaders, and call `SetDefaultDllDirectories` on Win32 hosts (`REV-SEC-S4`); fail-closed FFmpeg & all 9 native loaders (`REV-SEC-FFMPEG`); `gdal_native.rs` `extern "C"` callback ABI (`REV-FORGE-06`); `audio-dsp` `Sync` lifetime coupling (`REV-SEC-S5`); `capability_pipeline.rs` server-side WASM fuel/payload/memory bounds (`REV-SEC-CAP1`) and strict finite-float / unknown-key rejection (`REV-SEC-CAP2`); Codex prompt template restoration + `SECURITY_REMEDIATION_REPORT.md` (`REV-PY-01`).
- **Wave 7B CI, Policy & Harness Structure (`M2a`, `M2b`, `M2c`):** Root & Forge `rust-toolchain.toml`, `rust-version = "1.89"`, `fmt --check`, `clippy`, Python CI, `Swatinem/rust-cache`, `ubuntu-latest` `cargo check`, `broadsword-evidence-v1` merge/swarm gates (`REV-CI-01`, `REV-CI-02`, `REV-SEC-S7`, `REV-STYLE-01`); permanent 4-part verification policy & `brief_lint.py` (`REV-VER-02`); `crates/broadsword/src/lib.rs`, removal of `#[path]` test includes, single `flake` module, unified `GitCmd` + batched `cat-file`, memoised `scrub::child_env`, typed `Error` enum, `BrokenPipe`-only filter, explicit non-Windows `sys.rs` handling, and single `Config::default_test_toml()` (`REV-BASE-01`, `REV-HAR-01`, `REV-HAR-03`–`05`, `REV-HAR-07`–`09`).
- **Wave 7C Requalification & NeDO Correction (`M3`):** Feature-gate `core/numerics` NeDO weights behind `default = []` + unit-test embedded SHA-256 (`REV-NEDO-01`); record `k_his = 1` / `113,574` params discrepancy (`REV-NEDO-03`); enforce `propose -> verify -> fallback` boundary (`REV-NEDO-04`); reproduce Greg's E0/E1 quadratic, fairing, cloth, and FEM benchmarks against strong comparators (L-BFGS, PR-NCG, Jacobi-PCG, IC(0)-PCG, AMG, Chebyshev-GS) including all losing cases (`REV-NEDO-05`, `REV-NEDO-06`); accurately requalify `render_evidence_v6/` glass/OIDN/1024spp caveats (`REV-VER-01`).
- **Wave 7D–7H Forge Independence, Consolidation, Capabilities, Crash-Sim & GPU (`M4a`, `M4b`, `M5a`, `M5b-1`, `M5b-2`, `M5c`):** Eliminate 30 `broadsword.toml` couplings via `forge.toml` / `FORGE_NATIVE_ROOT`, gate `kernel32` / Win32 behind `cfg(windows)`, and fix `window-input` 8+ min hang (`REV-FORGE-01`, `REV-FORGE-05`, `REV-FORGE-11`); ADR 0005 consolidation (`live-link` PNG/WAV moved up to `mediaio`, `window-input` Win32, `foundation` math/hash/JSON/f16) + `forge_merge.py` duplicate-concept lint (`REV-FORGE-02`); `CapabilityProvider` trait registry (`REV-FORGE-08`); single `GpuContext` + explicit `is_software_fallback` / `require_hardware` + fix `nedo_soft_body.rs` `-1073740791` teardown crash & Vulkan `VUID-StandaloneSpirv-MemorySemantics-10871` / `10684` (`REV-FORGE-03`, `REV-FORGE-12`, `REV-BASE-NEDO-CRASH`); poison-tolerant `jobs.rs` + `catch_unwind` (`REV-FORGE-04`); `CRASH_ARCHITECTURE_REPORT.md` + Linux determinism fix + NaN/Inf audit (`REV-CRASH-02`, `REV-NUM-01`); modular `crash-sim` split & parallel beam solver benchmark (`REV-CRASH-01`, `REV-CRASH-03`).
- **Wave 7I–7J Dev Infra, Repo Hygiene, Licensing & Qualification (`M6a`, `M6b`, `M6c`, `M7`):** Test tiers 0–4 & wait elimination (`REV-HAR-10`), `mcp.rs` concurrent read-only worker (`REV-HAR-12`), `slot_gate.rs` RAM/commit-charge admission (`REV-HAR-13`), `install_dir` relocation + SHA stamping (`REV-HAR-14`), `rust-lld` + `[profile.release]` + `tests/it/main.rs` (`REV-CI-03`), Python CI/`skipUnless`/spend-lock hardening (`REV-PY-02`–`04`); `timeline` merge & bundle/archive retirement (`REV-HYG-03`, `REV-HYG-04`), host/scaffold consolidation (`REV-FORGE-09`), single `ROADMAP.md` + `DEVELOPMENT_PLAN.md` + generated `STATUS.md` (`REV-DOC-01`–`03`, `REV-SEC-S12`); complete `THIRD_PARTY_NOTICES.md` with Apache-2.0 text & zero-GPL verification (`REV-LIC-01`); local Linux/WSL cross-checks & explicit target reporting (`REV-VER-04`).

### 2.2 `adapted` (14 Findings — Engineering Judgment Rationale)
Where a raw review suggestion introduced build breakage, violated zero-dep / ADR 0005 / R1 invariants, or removed safety guarantees prematurely, Stage 7 adapts the remediation:
1. **`REV-CI-04` & `REV-FORGE-07` (Ratcheted Clippy & `unsafe` Documentation):** Raw suggestion to enable `clippy::undocumented_unsafe_blocks = "warn"` with workspace `-D warnings` immediately would fail across ~780 undocumented `unsafe` sites (`1,434` total minus `654` `SAFETY:` comments). *Adaptation:* Enforce `-D warnings` immediately on root `broadsword` (`M2b`), use a zero-new-warnings per-crate ratchet on Forge in `M2b`, and in `M6c` unify `[workspace.dependencies]`, edition 2024, `unsafe_op_in_unsafe_fn = "deny"`, and `undocumented_unsafe_blocks = "warn"` alongside adding `SAFETY:` comments (tracking any remaining legacy allowlist explicitly).
2. **`REV-FORGE-10` (Solver & BVH Consolidation):** Instead of deleting all secondary solvers/BVHs, make `rapier3d` the default in `rigid-body` and Embree primary in `path-tracer` while retaining `studio_bvh.rs` (f32 SAH fallback) and explicit determinism-reference gates where needed.
3. **`REV-NEDO-02` (`d93c2a1` NeDO Solver Path):** Clean all 34 clippy warnings while retaining `PureXPBD` as default and keeping `numerics::nedo::cpu` as the deterministic CPU reference oracle.
4. **`REV-NEDO-08` (Greg §9 Experiments E0–E3):** Reproduce E0/E1 sparse SPD/quadratic/fairing/cloth/FEM probes against strong comparators in `M3`; decline building a new learned SAT solver (`E2`) under R1 feature freeze; strictly block `E3` (`LL`/`TEMPER`/`LARE` access).
5. **`REV-HAR-06` (Harness Config Parser):** Preserve `crates/broadsword`'s zero-dependency `std`-only invariant rather than adding a `toml` crate, while fixing `config.rs` to reject duplicate keys, parse `\"`/`\\` escapes identically to Python `tomllib`, default `native_*_dir` from `manifest.toml`, and expose `Config::default_test_toml()`.
6. **`REV-HAR-11` (`buildsrc/` vs Per-Worktree Target):** Do not delete the 3.2k-line `buildsrc/` provenance subsystem before measuring; run an empirical `BUILD_INFRASTRUCTURE_COMPARISON.md` benchmark in `M6a` comparing shared `build/` vs per-worktree `target/` (+ `sccache` availability) under the 20 GB disk floor.
7. **`REV-HAR-15` (`queue/` Crate Split):** Stabilize `lib.rs`, `Error`, and `GitCmd` in `M2a` first; defer evaluating/partitioning `queue/` (8.1k LOC) to `M6a` to avoid unnecessary workspace churn during Wave 7A/7B security work.
8. **`REV-HAR-02` (Dead Modules `affected.rs` & `deprule.rs`):** Either wire cleanly into `broadsword check` (eliminating Python/Rust drift) OR delete cleanly in `M2a` and update `ROADMAP_V2` / `ROADMAP.md` claims, recording the decision in `ARCHITECTURAL_BASELINE.md`.
9. **`REV-ARCH-01` (`foundation::dynlib` L0 Placement):** Keep `DynLib` in zero-dep L0 `core/foundation` (deleting the duplicate `plugin.rs` loader) rather than moving it to L1 `platform/*`, because L0 `core/scene` and L1 `mediaio`/`color`/`editor-shell` all require it without violating ADR 0005 DAG rules.
10. **`REV-ARCH-02` (`windows-sys` vs `std`-only Win32 FFI):** Consolidate all 6 Forge Win32 window loops onto `platform/window-input` (`M4a`) behind `cfg(windows)` (`M4b`), while keeping `crates/broadsword` zero-dep `std`-only and auditing `sys.rs` `#[repr(C)]` layouts directly.
11. **`REV-SEC-S1` (Checkpoint History GC):** Stop capturing ignored secrets at the source (`M1a`), prune old checkpoint refs safely, and treat destructive `git gc --prune=now` on shared history as a user-authorization stop (`R1`) rather than executing it automatically.
12. **`REV-DOC-04` (Large Evidence / Bench Dumps):** Preserve historical `evidence/` and `bench/` files without destructive Git history rewriting (`R1`/`R2`), indexing Stage 6/7 summaries cleanly under `docs/stage7/`.
13. **`REV-HYG-06` (Forge Repo Topology):** Evaluate monorepo vs pinned submodule empirically in `FORGE_INDEPENDENCE_REPORT.md` (`M4b`/`M6b`); stop for user sign-off before executing any remote submodule/monorepo conversion.

### 2.3 `rejected_with_rationale` (2 Findings)
1. **`REV-NEDO-07` (`Greg §9 E3` LARE Replay on TEMPER R1–8 & Crash-Sim NeDO):** Experiment E3 requires accessing/replaying `TEMPER` R1–8 data inside `C:\Users\setup\Desktop\LL`, which is strictly read-only quarantined under Stage 7 `R1`. Likewise, NeDO is permanently rejected for `crash-sim` (6-DOF Belytschko-Tsay shells, J2 Cowper-Symonds plasticity, erosion, microsecond explicit timesteps). Instead, `M6a` prepares LARE-compatible `broadsword-evidence-v1` structures strictly inside Broadsword.
2. **`REV-REJ-01` (Removal of Independent Correctness Oracles):** Any blanket deduplication that removes deliberate differential correctness oracles (`PureRust` OpenUSD vs `PixarNative`, `numerics::nedo::cpu` vs GPU WGSL, `StudioBvh` vs Embree) or replaces wrap-first C/C++ engines (`OCCT`, `FFmpeg`, `OCIO`, `PROJ/GDAL`, `Embree`, `OIDN`) with `std`-only reimplementations is explicitly rejected. All preserved oracles will be documented in `COMPUTATIONAL_FOUNDATION_REGISTRY.json`.

### 2.4 `deferred_user_auth` (4 Dispositioned + 1 Topology Status)
- **`REV-LIC-02`:** Outbound BROADSWORD/Forge distribution license selection (`LICENSE.PENDING_USER_AUTH.md` prepared in `M6c`).
- **`REV-HYG-01`:** Remote GitHub push (`Broadsword`, `projects/forge`), off-machine backup, or remote CI trigger.
- **`REV-HYG-05`:** Deletion/archiving of sibling `.git` folders (`projects/{foundation,render,crash-sim}`).
- **`REV-VER-03`:** Physical stylus calibration (`1.1`/`2.2`), audio loopback (`1.10`), and `\\EVO-X3` CCSA Camry validation.
- *(Plus `REV-HYG-06` `status = deferred_user_auth` for any final remote topology conversion after `M6b` analysis.)*

---

## 3. Dependency Order & Milestone Verification Summary

All 86 findings map to disjoint file owners across `M0` → (`M1a`, `M1b`, `M2b`, `M2c`, `M3`) → (`M1c`, `M2a`, `M4b`) → `M4a` → (`M5a`, `M5b-1`) → `M5c` → `M5b-2` → `M6a` → `M6b` → `M6c` → `M7` + Repair Round 1 (`a0c7b1a` / `601705d`). No finding transitions to `resolved` until verified code/test/doc evidence exists in Stage 7.

---

## 4. Post-Verification Status Reconciliation (`Broadsword@6c6dab6` + M7 / `forge@ab17c48`)

| Status | Count | Findings | Notes |
|---|---:|---|---|
| **`resolved`** | **76** | All verified M0–M7 closures (`REV-DOC-01` closed at M7 alongside `PROGRESS.md` & `LAB_LOG.md`) + Repair R1/R2 closures (`REV-SEC-S6`, `REV-SEC-S12`, `REV-CI-02`, `REV-HAR-09`) | Backed by concrete commit SHAs, passing unit/integration/mutation suites, and `STAGE7_BENCHMARK_RESULTS.json` / `SECURITY_REMEDIATION_REPORT.md` / `VERIFICATION_QUALIFICATION_REPORT.md` / `STAGE7_INDEPENDENT_REVIEW.md`. |
| **`in_progress`** | **2** | `REV-HAR-07`, `REV-PY-02` | `REV-HAR-07`: `error.rs` / `RunOpts` / `rustfmt` landed, ~220 `Result<_, String>` sites & statics remain. `REV-PY-02`: Python CI, `skipUnless`, and `test_{roadmap_status,shadow_canary,housekeeping}` pass, while `pyproject.toml`, `test_review_costs.py`, and `move_check.py` `git -z` remain incomplete. |
| **`open`** | **1** | `REV-PY-03` | Orphaned Nov-2026 scripts (`ledger_check.py`, `sync_playbook.py`, `review_dispute.py`, `shadow_*.py`) remain in `scripts/` and `broadsword.toml`. |
| **`deferred_user_auth`** | **5** | `REV-HYG-01`, `REV-HYG-05`, `REV-HYG-06`, `REV-LIC-02`, `REV-VER-03` | Gated on explicit user authorization or physical hardware / `\\EVO-X3` (`R1` / `SPEC.md` §6). |
| **`rejected_with_rationale`** | **2** | `REV-NEDO-07`, `REV-REJ-01` | Strictly excluded under R1 (`LL@93aa30c` quarantine, no NeDO in `crash-sim`) and oracle preservation (`COMPUTATIONAL_FOUNDATION_REGISTRY.json`). |
| **Total** | **86** | — | Matches `docs/stage7/REVIEW_RESOLUTION_REGISTRY.json` (`66 accepted`, `14 adapted`, `4 deferred_user_auth`, `2 rejected_with_rationale`). |
