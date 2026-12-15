# Stage 7 ("The Reforging") — Execution Plan

Historical plan. The verification policy and agent procedures described here were retired on 14 December 2026.

**Baseline Snapshot:** `Broadsword@8371ca1` (`cbc2d19` code/tests), `projects/forge@3f4086e`, `C:\Users\setup\Desktop\LL@93aa30c` (strictly read-only quarantined).  
**Authoritative Spec:** `SPEC.md` §5 (`teamwork_orchestrator_stage7`).  
**Scope Mode:** Local-only development (`R1` feature/acquisition freeze; 20 GB disk floor; zero GPL; real tests only).

---

## 1. Dependency-Ordered Milestone DAG

```text
M0 (Baseline, Checkpoints, .gitignore & Review Registry)
 ├──► M1a (Harness Security & Provenance: git, scrub, pause, queue/add, task, tools, reviewer, queue/review)
 ├──► M1b (Forge Security: dynlib, ffmpeg & 9 native loaders fail-closed, Win32 SetDefaultDllDirectories, capability_pipeline bounds)
 ├──► M2b (CI Workflows, check_ci_workflow.py, Toolchains, Clippy Ratchet, verify_swarm.py Raw Evidence Gate)
 ├──► M2c (4-Part Verification Policy in AGENTS.md, VERIFICATION_METHODOLOGY.md, brief_lint.py, templates)
 └──► M3  (Wave 7C: NeDO Audit Reproduction, Feature Gate + consumer Cargo.tomls, DINNERBELL records, Claim Requalification)
        │
  [M1a + M1b]──────────────────────► M1c (Codex Template & SECURITY_REMEDIATION_REPORT.md)
  [M1a + M2b]──────────────────────► M2a (Harness lib.rs, Error, Config, GitCmd, sys.rs, Dead Modules, BrokenPipe, FORGE_* env)
  [M1b]────────────────────────────► M4b (Wave 7E: forge.toml / FORGE_NATIVE_ROOT, Delete ~20 config.rs, cfg(windows) Win32 gating)
                                       │
  [M2b + M3 + M4b]─────────────────► M4a (Wave 7D: Duplication Inventory, ADR 0005 Consolidation incl. live-link->mediaio, forge_merge Lint)
                                       │
        [M4a + M4b]────────────────┼──► M5a (Wave 7F: CapabilityProvider Trait Refactor & CAPABILITY_CONTRACT_SPEC)
                                   │       │
                                   │       └──► M5c (Wave 7H: Single GpuContext, Software-Fallback Label, jobs.rs Poison/Unwind)
                                   │               │
                                   └──► M5b-1 (Wave 7G-1: CRASH_ARCHITECTURE_REPORT, Linux Determinism Fix, Numerical Failure Audit)
                                                   │
                                   [M5b-1 + M5c]──► M5b-2 (Wave 7G-2: crash-sim Split, game/agent extraction, Parallel Solver Benchmark)
                                                   │
  [M1c + M2a + M2b + M4b + M5c]───────────────────► M6a (Wave 7I: Build Infra Comparison, Tiers 0-4, mcp.rs/slot_gate.rs/install_dir, Swarm)
  [M2b + M4a + M5a + M5b-2 + M6a]─────────────────► M6b (Wave 7J: Timeline+Mediaio Merge, Host Surface, Root Docs & STATUS.md)
  [M3 + M4a + M5b-2 + M6b]────────────────────────► M6c (Supply Chain: workspace.deps/lints/edition 2024, SAFETY audit, THIRD_PARTY_NOTICES, LICENSE placeholder)
                                                    │
  [M1..M6c Complete]──────────────────────────────► M7 (Full Windows + Local Linux/WSL Verif, Tautological-Test Replacement & Mutation Qual,
                                                        Independent Adversarial Review, Final STATUS.md, PROGRESS.md, LAB_LOG.md, STAGE7_FINAL_REPORT.md)
```

### Critical Serialization Constraints (Zero-Collision File Ownership)
1. **`crates/broadsword/src/main.rs` (`M1a -> M2a`):** `M1a` patches `cmd_hook` stdin fail-closed check first; `M2a` runs strictly after `M1a` (and `M2b`) to introduce `lib.rs`, shrink `main.rs` to `<= 60` lines, and tighten the `BrokenPipe`-only stdout filter.
2. **`host/desktop-studio` (`M5a -> M5c -> M5b-2`):** `M5a` refactors `capability_pipeline.rs` into `CapabilityProvider`/`ProviderRegistry`; `M5c` migrates `desktop-studio` GPU device creation onto `GpuContext`; `M5b-2` performs host-level CAD/agent extraction after `M5c` finishes so `desktop-studio` never faces concurrent edits.
3. **`projects/forge/Cargo.toml` & Member `Cargo.toml`s (`M6b -> M6c`):** `M6b` modifies workspace members/host consolidation first (`timeline` merge, host surface); `M6c` runs strictly after `M6b` to hoist `[workspace.dependencies]`, `[workspace.lints]`, `[profile.release]`, and migrate all crates to `edition = "2024"`.
4. **Sequential Analysis Gate (`M5b-1 -> M5b-2`):** `docs/stage7/CRASH_ARCHITECTURE_REPORT.md` MUST be completed and verified before any structural splitting of the 92k-LOC `crash-sim` crate begins.

---

## 2. Wave 7A–7J Gates & Milestone Ownership Map

| Wave | Milestone(s) | Exclusive File Ownership | Gate Criteria & Negative/Adversarial Probes |
|---|---|---|---|
| **Gate 0** | **M0** | `.gitignore`; `docs/stage7/{STAGE7_EXECUTION_PLAN.md, REVIEW_RESOLUTION_REGISTRY.json, REVIEW_RESOLUTION_REPORT.md, ARCHITECTURAL_BASELINE.md}` | Verify exact baseline SHAs (`8371ca1`/`cbc2d19` root, `3f4086e` Forge), local checkpoint tags created, `LL@93aa30c` untouched, free disk `>= 20 GB`, 86 findings across review + Greg + Stage 6 + `BASELINE_REPORT.md` mapped. |
| **Wave 7A (Harness Sec)** | **M1a** | `crates/broadsword/src/{git.rs,scrub.rs,pause.rs,main.rs,task.rs,tools.rs,reviewer.rs,queue/add.rs,queue/review.rs}`; `crates/broadsword/tests/{checkpoint_secret.rs,secrets.rs,queue.rs,scrub.rs,tasks.rs}` | Planted `id_rsa`, `service-account.json`, `.npmrc`, `.env.local` -> `0` secret blobs in `git rev-list --objects --all`; `queue add --brief worktrees/...` or tampered `brief_sha256` -> exit 2; `reviewer.rs` random fences + directive scan + mechanical donecheck & block on disagreement for `risk=high`; `pause::tool_name` uses `json::parse`; `SSH_AUTH_SOCK` preserved; split-line secret redacted; hook stdin error -> exit 2. |
| **Wave 7A (Forge Sec)** | **M1b** | `projects/forge/core/foundation/src/{dynlib.rs,plugin.rs}`; `platform/mediaio/src/ffmpeg_native.rs`; `domains/audio/audio-dsp/src/plugin.rs`; `platform/editor-shell/src/plugin_dll.rs`; `domains/geo/gis-core/src/gdal_native.rs`; `host/desktop-studio/src/{win32_host.rs,capability_pipeline.rs}`; `domains/game/game-runtime/src/win32_game.rs`; `platform/window-input/src/win32.rs`; `platform/editor-shell/src/win32.rs`; other native loader audits | `DynLib::open_path("relative.dll")` refused; `0` `LoadLibraryW` fallbacks; FFmpeg + all 9 native loaders fail closed when pinned bundle missing (never load system libs); `gdal_native.rs` uses `extern "C"`; `SetDefaultDllDirectories` called on Win32 hosts (`studio-shell` documented headless); `capability_pipeline.rs` rejects unknown keys (`ValidationFailed` naming key), `NaN`/`Inf`, `wasm_hex > 256 KiB`, `max_fuel == 0` or `> 1_000_000`; infinite-loop WASM traps on fuel/16 MiB memory. |
| **Wave 7A (Closeout)** | **M1c** | `templates/coder-prompt-codex.md` (or `clients/codex_coder.py` + `test_codex_coder.py`); `docs/stage7/SECURITY_REMEDIATION_REPORT.md` | Runs after `M1a + M1b`. `python -I -B -m unittest discover -s clients -p "test_*.py"` passes `0` errors (fixing 78 Windows / 63 Linux missing-template errors). Complete security report with exact SHAs & probe logs. |
| **Wave 7B (CI & Gates)** | **M2b** | `rust-toolchain.toml`; `Cargo.toml`; `.github/workflows/ci.yml`; `scripts/{check_ci_workflow.py,test_check_ci_workflow.py,verify_swarm.py,test_verify_swarm.py,forge_merge.py}`; `docs/nodes/0.1.md`; `projects/forge/{rust-toolchain.toml,.github/workflows/ci.yml}` | Root CI pins toolchain, `rust-version = "1.89"`, `fmt --check`, `clippy -D warnings`, Python `scripts/`+`clients/`, `projects/timeline`; `check_ci_workflow.py` passes; Forge CI pins toolchain/choco, adds `Swatinem/rust-cache`, drops `CARGO_PROFILE_DEV_OPT_LEVEL=2`, adds `ubuntu-latest` `cargo check` + ratcheted clippy; `verify_swarm.py`/`forge_merge.py` enforce `broadsword-evidence-v1` + headroom gates. |
| **Wave 7B (Policy)** | **M2c** | `AGENTS.md`; `docs/stage7/VERIFICATION_METHODOLOGY.md`; `scripts/brief_lint.py`; `docs/templates/` | Permanent 4-part verification policy, `broadsword-evidence-v1` schema, headroom gates, and tautological-test ban embedded; negative test rejects briefs/records missing comparators or raw evidence. |
| **Wave 7B (Harness Debt)** | **M2a** | `crates/broadsword/src/{lib.rs,error.rs,config.rs,git.rs,wtgit.rs,scrub.rs,pause.rs,tools.rs,flake.rs,affected.rs,deprule.rs,sys.rs,buildsrc.rs,perfgate.rs,job/*,queue/add.rs}`; `crates/broadsword/tests/*.rs`; `docs/CONFIG.md` | Runs after `M1a + M2b`. `main.rs <= 60` lines; `BrokenPipe`-only stdout filter; `0` `#[path]` includes in `tests/*.rs`; `flake.rs` single module; `affected.rs`/`deprule.rs` resolved; duplicate config keys rejected; `\"` escapes match Python `tomllib`; `native_*_dir` defaults from `manifest.toml`; single `Config::default_test_toml()`; `GitCmd` + memoised `child_env`; `FORGE_NATIVE_ROOT` & `FORGE_ALLOW_HARNESS_CONFIG=1` injected; `perfgate.rs` CV/headroom gates; `sys.rs` explicit non-Windows handling. |
| **Wave 7C (Requalification)** | **M3** | `projects/forge/core/numerics/{Cargo.toml,src/nedo/*,tests/nedo.rs}`; `{gpu,soft-body,fem,desktop-studio}/Cargo.toml`; `docs/{tech_acquisition_registry.json,TECH_ACQUISITION_REGISTRY.md,dinnerbell_queue.json,dinnerbell_sources.json}`; `scratch/{s6_nedo_assessment.md,s6_nedo_registry.json}`; `docs/stage7/{STAGE7_BENCHMARK_RESULTS.json,SCIENTIFIC_CLAIM_REGISTRY.json,NEDO_CORRECTED_ASSESSMENT.md,HISTORICAL_CLAIM_REQUALIFICATION.md}` | Greg E0/E1 quadratic + fairing + cloth/FEM benchmarks vs L-BFGS / PR-NCG / Jacobi-PCG / IC(0)-PCG / AMG / Chebyshev-GS with FLOPs, wall-clock, & losing cases; `E3` LARE quarantined under R1; `core/numerics` NeDO weights gated behind `default = []` `nedo` feature & runtime SHA-256 moved to test; `render_evidence_v6/` & Stage 1-6 claims classified accurately. |
| **Wave 7E (Independence)** | **M4b** | `projects/forge/core/foundation/src/native.rs`; `projects/forge/native/manifest.toml`; `projects/forge/scripts/native_deps.py`; ~20 duplicate `config.rs`/`native_locator.rs`/`settings.rs`; `render/src/window.rs`, `window-input/src/win32.rs`, `editor-shell/src/win32.rs`, `game-runtime/src/win32_game.rs`, `desktop-studio/src/win32_host.rs`; `docs/stage7/FORGE_INDEPENDENCE_REPORT.md` | Runs after `M1b`. Isolated clean-env copy of `projects/forge` with NO `broadsword.toml` or `broadsword.exe` passes `cargo test --locked --workspace` + render/physics/packaging; `0` non-compat `broadsword.toml` refs in Forge `src/`; `window-input` hang fixed; Linux `cargo check --workspace --all-targets` passes cleanly (`cfg(windows)`). |
| **Wave 7D (Consolidation)** | **M4a** | `projects/forge/{core/foundation,asset-db,scene,mesh-kernel,live-link,platform/mediaio,vector2d,window-input,editor-shell,domains/*/src}/**` (non-config/non-capability); `scripts/{forge_merge.py,test_forge_merge.py}`; `docs/stage7/{DUPLICATION_ANALYSIS.md,COMPUTATIONAL_FOUNDATION_REGISTRY.json}` | Runs after `M2b + M3 + M4b`. Strictly obeys `SPEC.md` §4.7 canonical owners (`live-link` PNG/WAV moved UP to `mediaio`, `0` L0->L1 edges; `window-input` single Win32 loop; `rapier3d` default; Embree + 1 Rust BVH); `forge_merge.py check-deps` passes `0` violations and catches planted duplicate `Vec3`/`crc32`/`CreateWindowExW`/`LoadLibraryW`; preserved oracles documented. |
| **Wave 7F (Capabilities)** | **M5a** | `projects/forge/core/agent-api/src/{capabilities.rs,protocol.rs,headless.rs,lib.rs}`; `host/desktop-studio/src/capability_pipeline.rs`; `host/desktop-studio/tests/*`; `docs/stage7/{CAPABILITY_CONTRACT_SPEC.md,CAPABILITY_CONTRACT_SPEC.json}` | Runs after `M4a + M4b`. Monolithic 3,450-line `match` replaced by `CapabilityProvider` + `BTreeMap` `ProviderRegistry`; deterministic selection & honest maturity; M1b security bounds preserved. |
| **Wave 7H (GPU & Jobs)** | **M5c** | `projects/forge/core/foundation/src/jobs.rs`; `projects/forge/platform/gpu/src/*.rs`; GPU callers in `adaptive-render`, `raster`, `sculpting`, `render`, `vector2d`, `path-tracer`, `desktop-studio`; `domains/physics/soft-body/tests/nedo_soft_body.rs` (verification) | Runs after `M5a`. Panicking task in `ThreadPool::parallel_for` returns `Err(idx)` without poisoning; `grep request_device projects/forge` hits ONLY `platform/gpu`; `require_hardware = true` fails closed on WARP/CPU; WARP reports `is_software_fallback: true`; NeDO SPIR-V `VUID-10871`/`VUID-10684` & `nedo_soft_body.rs` `-1073740791` teardown crash fixed so all 61 Forge crates run cleanly. |
| **Wave 7G-1 (Crash Audit)** | **M5b-1** | `docs/stage7/CRASH_ARCHITECTURE_REPORT.md`; `projects/forge/domains/physics/crash-sim/src/{solver.rs,solver_implicit.rs,solver_m5.rs,statehash.rs,lib.rs}`; numerical NaN/Inf fixes in `{numerics,fem,soft-body,rigid-body}` | Runs after `M4a + M4b`. Report completed BEFORE split; Linux determinism hashes fixed; `validation_files.rs` & default CSV preserved 100%; NaN/Inf inputs across all 5 numerical crates fail explicitly. |
| **Wave 7G-2 (Crash Split)** | **M5b-2** | `projects/forge/Cargo.toml`; `domains/physics/crash-sim/**`; `domains/game/*`; `core/agent-api`; `host/desktop-studio` | Runs after `M5b-1 + M5c`. Modular split (`crash-sim-core`, `crash-sim-io`, game, agent/host CAD composition, dropping `truck`/`ezpz` from physics) passes `check-deps` (`0` violations); frozen CSVs & Camry readiness preserved; parallel beam solver (graph coloring, SoA, Morton/RCM, `faer` Cholesky) benchmarked vs serial on equivalent physics. |
| **Wave 7I (Dev Infra)** | **M6a** | `scripts/{baseline.py,dev_metrics.py,auto_agent.py,verify_swarm.py,test_*.py}`; `clients/{codex_coder.py,openai_mcp.py,openai_review.py}`; `crates/broadsword/src/{mcp.rs,slot_gate.rs,install.rs,build.rs,queue/review/*}`; `docs/stage7/{DEVELOPMENT_EFFICIENCY_REPORT.md,BUILD_INFRASTRUCTURE_COMPARISON.md}` | Runs after `M1c + M2a + M2b + M4b + M5c`. Shared `build/` vs per-worktree `target/` (+ `sccache` check), `rust-lld.exe` from sysroot, consolidated `tests/it/main.rs`, Tiers 0-4, LARE evidence schema, `mcp.rs` read-only worker, `slot_gate.rs` RAM/commit-charge admission, `install_dir` relocation & SHA stamping, Python `@skipUnless(win32)` & orphaned script cleanup. |
| **Wave 7J (Consolidation)** | **M6b** | `projects/forge/platform/timeline/**`; retire `projects/timeline/`, `publish/timeline.bundle`, `archive/process-2026-11/`; `projects/forge/Cargo.toml`; `host/{desktop-studio,studio-shell}/**`; root `ROADMAP.md`, `DEVELOPMENT_PLAN.md`, `STATUS.md`, `README.md`, `docs/{ARCHITECTURE.md,CONFIG.md}`; retire `ROADMAP_V2.md`/`CAPABILITY_ROADMAP.md`/`IDEAS.md`; `scripts/{roadmap_status.py,housekeeping.py,check_ci_workflow.py}`; `.github/workflows/ci.yml`; `.gitignore`; `docs/nodes/*.md` | Runs after `M2b + M4a + M5a + M5b-2 + M6a`. Exactly 1 roadmap, 1 dev plan, 1 generated `STATUS.md`; `forge/platform/timeline` passes incl. `export.rs` goldens without duplicating WAV; host surface unified; `roadmap_status.py`, `check_ci_workflow.py`, `housekeeping.py audit` all pass `0` errors. |
| **Supply Chain** | **M6c** | `projects/forge/Cargo.toml` (`[workspace.dependencies]`, `[workspace.lints]`, `[profile.release]`); member `Cargo.toml`s (edition 2024) + `SAFETY:` audit/ratchet; `THIRD_PARTY_NOTICES.md` (root & forge); `LICENSE.PENDING_USER_AUTH.md` (root & forge); `scripts/native_deps.py` | Runs after `M3 + M4a + M5b-2 + M6b`. Zero GPL across Rust crates + `shared/native/` + assets; all Forge crates edition 2024 with `unsafe_op_in_unsafe_fn = "deny"` and ratcheted `undocumented_unsafe_blocks`; `[profile.release]` thin-LTO measured; complete notices; no BROADSWORD license selected. |
| **Qualification & Review** | **M7** | `crates/broadsword/tests/*.rs`, `scripts/test_*.py`, `projects/forge/**/tests/*.rs`; `docs/stage7/{VERIFICATION_QUALIFICATION_REPORT.md,STAGE7_INDEPENDENT_REVIEW.md,STAGE7_FINAL_REPORT.md}`; `PROGRESS.md`; `LAB_LOG.md`; final `STATUS.md` | Runs after `M1–M6c`. Replace tautological tests + run selective mutation/fault-injection probes; run full Windows suite + available local Linux/WSL checks (reporting unavailable Linux Rust targets honestly); independent cross-family / distinct-role adversarial review checks every deliverable against raw outputs & exact SHAs; regenerate final `STATUS.md`. |

---

## 3. Checkpointing, Rollback & Disk Reserve Discipline

### 3.1 Local Checkpoint & Rollback Protocol
1. **Pre-Edit Baseline Tags (M0):** Create lightweight/annotated local recovery tags before any Stage 7 file mutations:
   - Root `Broadsword`: `stage7-baseline-root` at `8371ca17641423426995de13634d47653d0f58f2` (code `cbc2d19`).
   - Product `projects/forge`: `stage7-baseline-forge` at `3f4086e037040b86fa3f27f32cf3de54b125d799`.
2. **Per-Wave Checkpoints:** Commit verified milestones locally in small, logical steps after running the milestone's verification gate. Record exact commit SHAs in `PROGRESS.md` and `REVIEW_RESOLUTION_REGISTRY.json`.
3. **Rollback Safety:** Never run `git push --force`, `git filter-repo`, `git gc --prune=now`, or `git branch -D` on unbacked work. Always inspect `git status` before staging so `3d image test/` and `review/` are never committed accidentally.

### 3.2 Disk Floor Invariant (`disk_floor_gb = 20`)
- Baseline free space on `C:` is `~57.80 GiB` (`62,066,503,680` bytes).
- All Cargo commands in root/Forge use the shared `build/` target directory (`CARGO_TARGET_DIR = build/`) unless running the controlled `M6a` isolated benchmark (which must clean temporary target directories immediately after measurement).
- If free space drops near `25 GB`, pause non-essential builds and run `python -I -B scripts/housekeeping.py clean --apply` (preserving protected assets).

### 3.3 Strict Read-Only Quarantine (`LL@93aa30c` & Sibling Repos)
- `C:\Users\setup\Desktop\LL` (`93aa30c`) and efforts `LL`, `TEMPER`, `LARE`, `LGRM`, `WARTHOG`, `LAZARUS` are strictly read-only. Never write, edit, delete, or run mutating git commands there.
- `projects/foundation`, `projects/render`, and `projects/crash-sim` remain untouched on disk unless explicit user authorization is granted after provenance migration.

---

## 4. Mandatory User-Authorization Stops (`SPEC.md` §6)

Execution MUST pause and escalate to the user with evidence + tradeoffs before taking any of these actions:
1. **BROADSWORD & Forge Distribution License Choice (M6c / R1):** Selecting an outbound license (`Apache-2.0`, `MIT`, dual `MIT OR Apache-2.0`, or proprietary/source-available). Stage 7 ships `LICENSE.PENDING_USER_AUTH.md` + `THIRD_PARTY_NOTICES.md`.
2. **Remote Push, Off-Machine Forge Backup & Remote CI Trigger (R1 / Review #2):** Pushing `Broadsword` (`8371ca1`+) or `projects/forge` (`3f4086e`+) to GitHub, configuring a private remote or off-machine `git bundle` backup, or triggering remote GitHub Actions.
3. **Destructive History Cleanup / Archival Removal (R1 / Review S1 & 06 §3):** Running `git gc --prune=now` on unreachable historical checkpoint objects or deleting archival sibling folders (`projects/{foundation,render,crash-sim}`).
4. **Monorepo vs Pinned Git Submodule Topology Conversion (M6b / Wave 7J):** Converting `projects/forge` into a formal submodule or merging into a single monorepo involving remotes (`FORGE_INDEPENDENCE_REPORT.md` provides the engineering tradeoff analysis first).
5. **Physical Hardware Calibration & `\\EVO-X3` Camry Archive:** Stylus (`1.1`/`2.2`), audio loopback (`1.10`), and full CCSA Camry LS-DYNA validation remain blocked on hardware/network availability and are reported honestly rather than mocked.
