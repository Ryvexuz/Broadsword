# Stage 7 Reforging Final Report (`STAGE7_FINAL_REPORT.md`)

**Date:** 2026-12-12  
**Baseline Checkpoints (`R1` Tags Preserved):** Root `Broadsword@8371ca17641423426995de13634d47653d0f58f2` (`stage7-baseline-root`), `projects/forge@3f4086e037040b86fa3f27f32cf3de54b125d799` (`stage7-baseline-forge`)  
**Reforged State:** Root `Broadsword@6c6dab620cd45b1f63aa87dfedeb81b97d442f41` + M7 final closeout docs; `projects/forge@ab17c483ceb446dd46c2f6e8df073df28fc26fad`  
**External Quarantine:** `C:\Users\setup\Desktop\LL@93aa30c3ca1bd18bc70b66520897517d745bcaa8` (strictly read-only; `0` modifications)

---

## 1. Executive Summary & Commit Progression

Stage 7 (**Reforging**) consolidated Forge into a four-layer workspace, changed the Broadsword test harness and reviewed NeDO against classical solvers. These scorecards summarize historical runs at the revisions above. They do not certify the current checkout.

**Harness correction.** The warm library subset took 38.90 s for 419 tests. The Tier 0 preset including `dag-license` took 68.46 s. The baseline ran the full package. The [test inventory audit](DEVELOPMENT_EFFICIENCY_REPORT.md#registration-audit) reconciles the different full-run counts, but the records establish neither an equivalent-work speedup nor unchanged coverage.

| Wave | Milestone(s) | Root Commit(s) | Forge Commit(s) | Core Deliverable |
|---|---|---|---|---|
| Baseline & Gate 0 | `M0` | `05ec1fc` | `stage7-baseline-forge` | Tag baselines, `.gitignore` (`review/`, `3d image test/`), `REVIEW_RESOLUTION_REGISTRY.json` (`86` findings), `STAGE7_EXECUTION_PLAN.md`, `BASELINE_REPORT.md`. |
| Wave 7A | `M1a`, `M1b`, `M1c` | `ad23eca`, `f6c928e` | `a3a8792` | Default-off ignored checkpoints, `brief_sha256`, S3 diff fencing + mechanical donecheck, `RollingRedactor`, `DynLib` fail-closed (`LoadLibraryW` deleted), all 9 native loaders, `wasm_sandbox` limits, Codex prompt template restoration (`78 -> 0` errors). |
| Wave 7B | `M2a`, `M2b`, `M2c` | `041e52d`, `a4615c0`, `2027ee3` | `49e2cf6` | `broadsword::lib`, `GitCmd`, memoised `child_env`, Unix `/proc` + `Group`, `Config::default_test_toml()`, toolchain/CI pinning, 4-part verification policy + `brief_lint.py` + `verify_swarm.py`. |
| Wave 7C | `M3` | `d3363d0` | `91cfa23` | `numerics` `nedo` feature gate (`default = []`), `minimize_energy_verified` fallback, Greg E0/E1 strong-comparator benchmarks, `SCIENTIFIC_CLAIM_REGISTRY.json` (`18` claims), `NEDO_CORRECTED_ASSESSMENT.md`, `HISTORICAL_CLAIM_REQUALIFICATION.md`. |
| Wave 7D–7E | `M4a`, `M4b` | `b505ff1`, `03b3c09` | `c58d398`, `c369782` | `core/foundation` pure-`std` primitives (`-2,648` net LOC), L0->L1 PNG/WAV fix, `DesktopWindow`, `forge_merge.py` dup lint; `forge.toml` / `FORGE_NATIVE_ROOT`, `cfg(windows)` Win32 gating, `QpcClock` fix, `651/651` standalone tests. |
| Wave 7F–7H | `M5a`, `M5b-1`, `M5b-2`, `M5c` | `d06a957`, `6054050`, `d6c0391`, `1fbac28` | `d82aff9`, `854b301`, `7ee414b`, `39a53fc` | `CapabilityProvider` registry (`3,577 -> 756` LOC), `libm` cross-OS lockstep fix, `NaN`/failure audit, `crash-sim` ADR 0005 split (`truck`/`ezpz` dropped), parallel/`faer` benchmarks, single `GpuContext`, `jobs.rs` `catch_unwind`, `nedo_soft_body.rs` crash fix. |
| Wave 7I–7J | `M6a`, `M6b`, `M6c` | `8d7d198`, `a5d9e3c`, `c9c2f1e`, `2e3be5b` | `7c79cb6`, `9dbfbd5` | Warm library subset (`38.90s`), concurrent MCP, `sys::commit()`, `build.rs` SHA, `20 GB` floor, `BUILD_INFRASTRUCTURE_COMPARISON.md`; `projects/timeline` & `studio-shell` merged (`63` crates), single `ROADMAP.md`/`DEVELOPMENT_PLAN.md`/generated `STATUS.md`; `THIRD_PARTY_NOTICES.md`, `check_licenses.py`, edition `2024`, `[workspace.lints]` + thin-LTO. |
| M7 & Repair R1/R2 | `M7`, `R1`, `R2` | `95e46cd`, `a0c7b1a`, `6c6dab6` (+ M7 closeout) | `e52cd28`, `601705d`, `ab17c48` | `12/12` mutants killed, `RollingRedactor` live + URL creds, `prev_blocking` loop breaker, `export_media_mp4` LGPL `libopenh264`, evidence/license gate bypass closures, `STAGE7_BENCHMARK_RESULTS.json` unified, `cpu.rs:729` Clippy `?` fix (`ab17c48`). |

---

## 2. Historical Scorecards

### 2.1 Architectural Scorecard

| Dimension | Stage 6 Baseline (`8371ca1` / `3f4086e`) | Stage 7 Reforged (`6c6dab6` / `ab17c48`) |
|---|---|---|
| **Forge Workspace Topology & ADR 0005 DAG** | `61` crates (`90` edges), tracked root `projects/timeline/` fork + `publish/timeline.bundle`, separate `host/studio-shell` | **`63` crates**, `0` DAG violations, `0` unallowlisted duplicates; `projects/timeline` & `host/studio-shell` consolidated cleanly inside Forge |
| **`broadsword.toml` & Standalone Coupling** | `30` Forge `src/` files coupled back to root `broadsword.toml`; `31` standalone test failures | **`forge.toml` + `FORGE_NATIVE_ROOT`** (`broadsword.toml` fallback off unless `FORGE_ALLOW_HARNESS_CONFIG=1`); **`651/651`** standalone clean-checkout tests pass; all `35` `#[link(` Win32-gated |
| **Duplication & Primitive Ownership** | `6+` SHA-256, `4` CRC32/Adler32, `3` `f16`, `7+` JSON parsers, L0->L1 PNG/WAV inversion (`live-link`), `6` Win32 loops, `12` `request_device` sites | Unified in `core/foundation`, `platform/mediaio`, `platform/window-input::DesktopWindow`, and single `platform/gpu::GpuContext` (**`1` `request_device`** at `platform/gpu/src/lib.rs:839`; `-2,648` net LOC in M4a) |
| **Capability Dispatcher & `crash-sim` God Crate** | `3,577`-line monolithic `match` in `capability_pipeline.rs`; `91,923`-LOC `crash-sim` pulling `truck-*`, `ezpz`, `ruststep`, `serde_json`, `sha2` | **`756`-line** `CapabilityPipeline` + `20` `CapabilityProvider`s (`15` capabilities); `crash-sim` split into `crash-sim-core`/`crash-sim-io`/`crash-sim`/`crash-race`/`agent-api`/`desktop-studio`, **`0` `syn 1.0`** normal deps |
| **Harness Structure & Root Docs** | Binary-only `main.rs` (`#[path]` test includes, dead `affected.rs`/`deprule.rs`, duplicate `GitCmd`, 151 overlapping docs) | `lib.rs` extracted, unified `GitCmd`, `affected`/`deprule` wired, `Config::default_test_toml()`, single `ROADMAP.md` (`71` nodes), `DEVELOPMENT_PLAN.md`, generated `STATUS.md` (34 marked done, 37 in progress, 0 not started). These counts reflect milestone references. See [Numerics 2.8](../nodes/2.8.md) for a subsequent dependency change. |

### 2.2 Development Efficiency Scorecard

| Metric | Stage 6 Baseline (`BASELINE_REPORT.md`) | Stage 7 Measured (`DEVELOPMENT_EFFICIENCY_REPORT.md`, `GATE_RESULT.md`) |
|---|---|---|
| **Full package** | `broadsword test broadsword` recorded 4,737.79 s and 1,031 passes. `queue.rs` took 1,482.56 s. | M6a `cargo test --offline --locked -p broadsword` recorded 3,218.47 s and 938 passes. `queue.rs` took 663.43 s with a changed test list. |
| **Feedback latency** | No isolated library target | M6a `--lib` recorded 58.82 s cold and 38.90 s warm (419 passes). `verify_swarm.py --tier tier-0` recorded 68.46 s including `dag-license`. |
| **Gate 1** | Separate verification scope | 3,625.81 s reported with 941 Rust passes and 46 Python scripts. |
| **Warm Workspace Check & Disk Guard** | No shared/isolated comparison; `broadsword` `install_dir` inside `build/` unisolated | Shared `build/` warm check **`0.925s`** (avoiding `~47 GiB x N` worktree bloat under `20 GB` floor; `50.218 GiB` free, `0` stray `target/` dirs) |
| **Observability, Concurrency & Memory Guard** | `broadsword.exe` had no Git SHA stamp; `mcp.rs` blocked read-only queries; `slot_gate.rs` ignored OS commit charge; blind test sleeps | `build.rs` embeds SHA/dirty/UTC into binary & `.rec`; `mcp.rs` runs read-only worker concurrently; `sys::commit()` + `slot_gate.rs` enforce commit charge; marker sync + LARE schema (`broadsword-lare-experiment-v1`) |

### 2.3 Verification Effectiveness Scorecard

| Metric | Stage 6 Baseline (`BASELINE_REPORT.md`) | Stage 7 Measured (`VERIFICATION_QUALIFICATION_REPORT.md`, `GATE_RESULT.md`, R1) |
|---|---|---|
| **Forge Full Suite (`broadsword test forge`)** | **FAILED / HALTED (`exit 101`, `1479.92s`)**: `nedo_soft_body.rs` crashed `-1073740791` (`0xC0000409` + Vulkan VUIDs), leaving `22` crates unrun | **`PASS_WITH_CAVEATS`** on `ab17c48`: Run 2 **`2,407` passed, `0` failed, `3` pre-existing ignored** (`1917.925s`, `63/63` crates) after 1 transient Windows `os error 5` race (`1/7`) in `core/asset-db/tests/watcher_cache.rs:317` (`5/5` isolated repeats passed) |
| **Codex / `clients/` Unittest Suite** | **FAILED (`136` passed, `78` errors, `1` skip)** due to deleted `templates/coder-prompt-codex.md` | **`PASS` (`216` passed, `0` failed, `0` errors, `1` opt-in canary skip)** |
| **Clippy Hygiene (`broadsword` & `forge`)** | Root un-gated in CI; Forge had **`127` unique (`232` total)** warnings across `19` crates | Root `cargo clippy -- -D warnings` **`0` warnings**; Forge **`127 -> 84` (`-33.9%`)** verified passing CI ratchet on `ab17c48` (**`numerics 20 <= 20`, total `84 <= 84`**, `45/63` zero-warning crates; `[workspace.lints]` `undocumented_unsafe_blocks = "deny"`) |
| **Selective Mutation Testing** | `0` probes | **`12 / 12` killed (`100%`)** (`M-FORGE-WASM-01` caught and closed missing `NaN`/`±Inf` WASM test) |
| **Cross-OS WSL Python Suites & Honest Linux Gap** | Unverified on Linux | WSL `clients/`: **`198/198` (`19` skips)**; WSL `scripts/`: **`817/817` (`39` skips)**; `roadmap_status` & `check_ci_workflow` pass; Linux `rustc`/`cargo` explicitly **`BLOCKED / NOT EXECUTED`** (no WSL Rust installed) |
| **Adversarial Evidence & License Gates** | `0` raw-evidence / license bypass tests | `brief_lint.py` (`116/116`), `verify_swarm.py` (`16/16`), `check_licenses.py` (`7/7`), `forge_merge.py` (`20/20`), `20/20` top-level hashes matched historical sources, manifests and weights. They do not cover raw timing logs. |

### 2.4 Runtime Performance Scorecard (`docs/stage7/STAGE7_BENCHMARK_RESULTS.json`)

| Benchmark Family | Baseline / Comparator | Measured Stage 7 Outcome (Including Explicit Losses) |
|---|---|---|
| **M3: NeDO vs Classical Solvers** (`900v` E0/E1 quadratics, `MeshFairingProblem`, FEM, Soft-Body) | CG, Jacobi-PCG, IC(0)-PCG, L-BFGS (`m=10`), PR-NCG, Chebyshev-GS, `faer` Sparse LLT, `DirectFactor`, CPU `PureXPBD` | **NeDO (`102,531` MACs/v-iter) loses decisively on CPU:** `186x–621x` slower on `16x16`–`64x64` fairing vs PR-NCG (`6733.3 ms` vs `35.9 ms` at `64x64 100:1`); `266x–507x` slower on `30x30` quadratics vs CG (`4.62 ms`)/`faer` LLT (`2.43 ms`); `37.1x` slower on linear FEM (`53.14 ms` vs `1.43 ms` `DirectFactor`); `~1e-7` plateau, `330.6x` scale sensitivity, `11` fallbacks on heavy-tailed graphs, and `3.76x` slower on RTX 4050 Vulkan vs 4-color Chebyshev-GS (`17.86 ms` vs `4.75 ms`). Opt-in `nedo` feature + `minimize_energy_verified` prevents silent divergence. |
| **M5b-2: `crash-sim` Explicit & Implicit Solvers** | `SymplecticEuler` Serial AoS vs `SoA`/`RcmSoA`/`ParallelColored` (`8` threads); `ImplicitEuler` `Jacobi-PCG` vs `FaerCholesky` | **`ParallelColored` loses across all `28..49,570` beams** (`0.032x–0.401x`: two ThreadPool barriers > `0.364 ms` serial substep); `RcmSoA` wins L1d-resident `W1` (`1.463x`, `0.001940 s`), loses on `W2–W4`; **`FaerCholesky` flips from `0.725x` loss (`I1 576 DOF`) to `2.523x` / `2.432x` wins (`I2 1620 DOF` / `I3 4500 DOF`)** at `<= 1.09e-15 m` parity. `SymplecticEuler::default()` stays Serial AoS. |
| **M6a: Linker & Target Layout** | MSVC `link.exe` vs sysroot `rust-lld.exe`; shared `build/` vs isolated `target/` | `rust-lld.exe` ties on single `--bin` (`12.923s` vs `12.911s`) and **loses `+14.94%`** (`29.754s` vs `25.886s`) on 31 test binaries (`MSVC link.exe` kept as default); shared `build/` wins `0.925s` warm checks & disk safety (`47.37 GiB` single vs `N x 47 GiB`). |
| **M6c: Forge `[profile.release]` (`lto = "thin"`, `codegen-units = 1`)** | Default release (`lto = false`, `codegen-units = 16`) | Shrinks `broadsword-studio.exe` by **`-13.36%`** (`14.52 MB -> 12.58 MB`) and speeds `crash-sim` `bench` by **`1.39x`** (`box`: `5.681 -> 4.088 ms`) and **`1.03x`** (`car`: `39.783 -> 38.599 ms`), at **`+41.1%` (`+120.78s`) release compile-time cost** (`broadsword.exe` thin-LTO: `-2.02%` size at `3.11x` build time). |

### 2.5 Historical Claim Integrity Scorecard (`docs/stage7/SCIENTIFIC_CLAIM_REGISTRY.json`)

| Dimension | Stage 6 State | Stage 7 Requalified State |
|---|---|---|
| **Classified Scientific Claims** | Overbroad NeDO narratives (`"Universal Learned Optimizer"`, `"4x–372x"` vs weak CG); `k_his = 3` (`98 min`) paper metadata vs `k_his = 1` (`48m47s`) checkpoints; mixed render/physics claim framing | **`18` claims audited & classified (`SCIENTIFIC_CLAIM_REGISTRY.json`):** **`6` `VerifiedWithStrongComparator`** (`faer`, `asset-db`, `Embree`, `OpenUSD`, `PureXPBD`, `Rapier3d`), **`5` `VerifiedNarrowDomain`** (`nedo-strix`, `nedo::pilot`/`fem::nonlinear`, `render_evidence_v6/`, Stage 5 BT shells, DX12 WARP CI), **`3` `RefutedOrRegressed`** (`CLAIM-NEDO-01`, `CLAIM-NEDO-02`, `CLAIM-PHYS-01` M4/M5 calibration), **`3` `Retired`** (`crash-sim` NeDO, `SlotEpoch`, `BSCHAR01`), **`1` `UnverifiedClaim`** (hardware stylus / loopback / `\\EVO-X3` Camry / Linux Rust). |
| **DINNERBELL & Preservation** | Potential confusion around Greg's E2/E3 suggestions | Historical Stage 1–6 evidence preserved untouched (`0` history deletion); E0/E1 reproduced honestly; E2 declined (`R1`); **E3 (`LARE`/`TEMPER R1–8`) strictly quarantined** (`C:\Users\setup\Desktop\LL@93aa30c` untouched). |

### 2.6 Economic, Licensing & Supply-Chain Scorecard

| Metric | Stage 6 Baseline | Stage 7 Verified State (`check_licenses.py`, `native_deps.py`, `housekeeping.py`) |
|---|---|---|
| **Third-Party Crate & Bundle Coverage** | Notice inventory stale/unverified in CI; `h264.rs` & `desktop-studio::export_media_mp4` fell back to ambient `PATH` (`Gyan.FFmpeg` GPL `libx264`) | **`0` root external + `324` Forge external crates + `10` `shared/native/` bundles** verified with **`0` GPL/AGPL/missing-notice violations**; both `h264.rs` and `desktop-studio::export_media_mp4` enforce pinned LGPL `ffmpeg-lgpl-9.1` (`libopenh264`), zero `libx264`. |
| **Outbound License Neutrality** | No unilateral `LICENSE` files | Preserved **`0` unilateral `LICENSE` / `package.license` fields** across both repos (`LICENSE.PENDING_USER_AUTH.md` present at root & Forge); `check_licenses.py` fails closed on deep nested manifests, same-row notice mismatches, symlinks, and NTFS junctions. |
| **Disk Headroom (`20.0 GB` Floor)** | `56.43 GB` (`58.26 GiB`) free, `0` stray `target/` | **`54.63 GB` free** (`51.236 GiB` in `housekeeping.py audit`) post-Gate-1 R3 (`>= 20.0 GB` floor), **`0` stray `target/` directories**. |

---

## 3. Explicit Deferred & User-Authorization Checkpoints (Zero Unilateral Action Executed)

Per `R1` / `SPEC.md` §6, the following **5 checkpoints** remain **strictly deferred** awaiting explicit user authorization or external physical hardware:

1. **Outbound Distribution License Selection (`REV-LIC-02`):** Choosing and committing a root/Forge outbound license (`LICENSE.PENDING_USER_AUTH.md` awaits decision; `0` `LICENSE` or `package.license` fields committed).
2. **Remote Git Pushes, CI Triggers & Off-Machine Backups (`REV-HYG-01`):** All Stage 7 commits across `Broadsword` (`05ec1fc..HEAD`) and `projects/forge` (`49e2cf6..ab17c48`) remain **100% local-only** (`0` `git push` calls, `0` remote CI triggers).
3. **Destructive History Operations & Archival Sibling Deletion (`REV-HYG-01`, `REV-HYG-05`):** Zero `git gc --prune=now`, `git filter-repo`, or `push --force` executed; archival sibling repos `projects/{foundation,render,crash-sim}/` remain intact on disk.
4. **External Repository Topology Conversion (`REV-HYG-06`):** `FORGE_INDEPENDENCE_REPORT.md` §4 evaluates monorepo vs pinned Git submodule; `projects/forge` remains an independent git-ignored local Git repo pending user topology decision.
5. **Quarantined Research Repos & Unavailable Hardware (`REV-VER-03`, `REV-NEDO-07`):** `C:\Users\setup\Desktop\LL` (`93aa30c3`) and research efforts `LL`, `TEMPER`, `LARE`, `LGRM`, `WARTHOG`, `LAZARUS` remain untouched; physical stylus (`1.1`/`2.2`), audio loopback (`1.10`), and `\\EVO-X3` CCSA Camry archive remain deferred.

---

## 4. Honest Remaining Known Backlog

The closeout recorded the following open issues. For subsequent work and revision-specific checks, see [Progress](../../PROGRESS.md).

1. **`REV-HAR-07` (`crates/broadsword/src/` typed errors & global statics — `in_progress`):** `src/error.rs`, `RunOpts`, and `rustfmt` landed, but `~220` `Result<_, String>` sites, `Inputs::str(...)` in `tools.rs`, and statics `PENDING` (`postcheck.rs:284`) / `GPT_CALL` (`shadow.rs:8`) remain.
2. **`REV-PY-02` (`scripts/` packaging & helper tests — `in_progress`):** Root Python CI, `skipUnless` guards, `test_roadmap_status.py`, `test_shadow_canary.py`, and `test_housekeeping.py` all pass, while `pyproject.toml`, `scripts/test_review_costs.py`, and `move_check.py` `git -z` remain open.
3. **`REV-PY-03` (Orphaned Nov-2026 scripts — `open`):** `ledger_check.py`, `sync_playbook.py`, `review_dispute.py`, and `shadow_*` scripts remain present in `scripts/` and `broadsword.toml` `python_tests`.
4. **Legacy Forge Clippy Cap Burn-Down (`84` unique warnings across `18` crates):** `45 / 63` Forge crates enforce strict `0` warnings (`ci.yml` `clippy-ratchet`), while `18` legacy crates retain capped budgets (`numerics 20`, `path-tracer 20`, `destruction 9`, `nodegraph 5`, `soft-body 5`, `asset-db 4`, `desktop-studio 4`, etc.) totaling `84` warnings (`127 -> 84` reduction achieved in Stage 7).
5. **Local Linux Rust Target Coverage:** Windows suites and WSL Python suites (`198/198` `clients`, `817/817` `scripts`) are verified locally; Linux `cargo check --workspace` is configured in GitHub Actions `ci.yml` (`ubuntu-latest`) but remains unexecuted locally in WSL Ubuntu pending user authorization/installation of `rustc`/`cargo` inside WSL.
6. **Intermittent Windows `asset-db::watcher_cache` Lock Race (Gate 1 R3 Caveat):** `GATE_RESULT.md` reports `PASS_WITH_CAVEATS` on `projects/forge@ab17c48` + root `6c6dab6` — Forge Run 1 hit `Access is denied (os error 5)` once (`1/7` total attempts) in `core/asset-db/tests/watcher_cache.rs:317` (`advisory_lock_detects_contention_and_serializes_concurrent_cache_puts`), followed by `5/5` isolated passes (`6/6` each) and `2,407 passed, 0 failed, 3 ignored` on Forge Run 2 (`Clippy ratchet 84 <= 84`, `numerics 20 <= 20`). Track Windows advisory lock retry hardening for future follow-up.
