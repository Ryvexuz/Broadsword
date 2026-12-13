# Progress

Session snapshots, newest first.

## 2026-12-13 — Sixth [delivery assignment](docs/DELIVERY_PLAN.md#suggested-parallel-assignments) (local Windows)

- **K01.** Broadsword `4716cda` and `bb21c72` pass native argument vectors through [CLI and MCP](crates/broadsword/tests/mcp_call.rs). Both originally delivered 13 child arguments for a 12-item list. Independent replay matched all 12 and the serialized records. Seven invalid requests started zero jobs, down from two. All 64 interface tests passed. Single shell lines and documented Windows shell exceptions keep their previous behavior. The installed runner was unchanged.
- **S03.** Forge `d920e61` updates the [DCC preview](projects/forge/host/desktop-studio/tests/dcc_preview.rs) and identifies the source on PNG and GLB exports. Stale pixels fell from 52 to zero. All six original cases, six material tests, 21 Studio shell tests, two framebuffer and binding tests and two independent document and export probes passed. S04 covers live game integration with both views.
- **U02.** Forge `09663de` adds transactional [graph editing](projects/forge/platform/nodegraph/src/document.rs), grouping, named assets, undo and redo. The nodegraph suite went from 92 to 97 passes. Three independent probes checked rejection without changing history, reuse of grouped image nodes after reopening, and 10,007 changes in one undo step. This covers the shared editing API. Desktop controls are separate.
- Nineteen of 109 local packages have passed their checks. The 12 external items remain pending. The 63-crate dependency check and 71-node status check passed. No roadmap node changed status. Local records are under `review/dispatch-06/`.

## 2026-12-13 — Fifth [delivery assignment](docs/DELIVERY_PLAN.md#suggested-parallel-assignments) (local Windows)

- **Q02.** Broadsword `aa97435` releases the queue lane before running low-risk comparisons. Interrupted required comparisons now block automatic resume. The original driver still waits for advisory work, and an interrupted advisory can remain deferred. Independent replay passed [10 shadow](crates/broadsword/tests/queue_shadow.rs), five agreement and serialization, and four advisory tests using local processes.
- **S02.** Forge `c31a5a3` and `a15b1c0` preserve the four-node graph, hero base color and composite paint in a verified [Studio session](projects/forge/host/desktop-studio/src/session.rs). Legacy files import settings only. The asset and live-link suites passed 51 tests. Five material tests, five Studio integrations and two independent portable-session probes passed. The [six original cases](projects/forge/host/desktop-studio/examples/material_continuity.rs) rose from zero to five passes. S03 still needs to refresh 52 stale DCC preview pixels.
- **G02.** Forge `7d0e744` adds a [game rendering adapter](projects/forge/domains/game/game-runtime/src/play/material.rs) for the active document. All 20 runtime tests and two independent Studio probes passed. A full repaint changed 1,744 player pixels at 1280×720, up from zero. A centered dab changed 10. No pixels outside the player crop changed. Undo, redo and reload reproduced exact frames. S04 still needs to connect both views in Studio. The standalone package launch tested file integrity and three frames only.
- Sixteen of 109 local packages have met their checks. The 12 external packages remain separate. No roadmap node changed status. Local records are under `review/dispatch-05/`.

## 2026-12-13 — Fourth [delivery assignment](docs/DELIVERY_PLAN.md#suggested-parallel-assignments) (local Windows)

- **Q01.** Broadsword `7b5581c` keeps one queue owner during a change between global and per-project drains. Both directions previously let a competing driver merge during a live review. Both [regressions](crates/broadsword/tests/queue/locks.rs) now require the competing run and cancel to return busy and the original driver to finish once. The independent replay passed 10 queue, seven lock, three attribute and two train tests. Older project-only drivers must finish before switching modes across versions. The installed CLI was unchanged.
- **A03.** Forge `b3c9dbf` protects active cache writers, rejects late work after invalidation and coalesces overlapping watcher updates. The Windows contention test failed on its first isolated baseline run and passed 64 consecutive four-writer runs after the fix. The asset and live-link suites went from 42 to 49 passes. Forge `939fb86` connects the [Studio watcher](projects/forge/host/desktop-studio/src/live_viewport.rs) to outgoing digest retirement. Three Studio regressions failed before and passed after. Live polling preserves shared digests and retries edits after lock contention. Reconciliation across closed sessions remains open.
- **R01.** Forge `6427e28` pins [12 OpenColorIO 2.6.0 patches](projects/forge/platform/color/src/reference.rs). The color suite went from 15 to 19 passes. Forge `148e0bf` checks the [display shader](projects/forge/domains/render/path-tracer/tests/ocio_reference.rs). Vulkan and DX12 on the RTX 4050 matched all 12 patches exactly at 8-bit precision. Raw sRGB differed on 11 per backend. Cross-application coverage remains open under R02.
- **Open Vulkan issue.** The separate USD render and Studio watcher tests passed their assertions but logged two and six `SYNC-HAZARD-READ-AFTER-WRITE` validation errors respectively, both before and after the relevant changes. The errors concern acceleration structure input buffers. The dedicated compute display test reported none. The Studio material and game rendering failures from assignment two remain open.

## 2026-12-13 — Third [delivery assignment](docs/DELIVERY_PLAN.md#suggested-parallel-assignments) (local Windows)

- **B02.** Broadsword `269067a` and `3ef9dcd` reject impossible resource readings where admission checks apply and protect active builds and retained files during cleanup. The focused Rust suite grew from 39 to 43 passes and [housekeeping](scripts/test_housekeeping.py) from 12 to 17. Independent checks passed 12 disk, five worktree, seven lock scheduling and two cancellation cases. In a disposable project the old script removed an artifact during a live job. The new script skipped the busy build. A second cleanup after release removed only the stale artifact. A direct Cargo process can still create a new profile lock after discovery.
- **A02.** Forge `50befed` added [verified asset revisions](projects/forge/core/asset-db/docs/CONTRACT.md). All 42 asset and live-link tests and three independent Studio probes passed. Blocking manifest replacement after the new blob was written preserved the last readable revision. A retry succeeded. The initial baseline had one failure in 38 tests. Rebuilding unchanged library source restored all 38 passes. The shared build cache still needs investigation.
- **U01.** Forge `d3dc2d0` added a [graph document](projects/forge/platform/nodegraph/src/document.rs) with validated reload and per-document evaluation state. The full suite went from 86 to 92 passes. An edit recomputed exactly 10 of 500 nodes and moving a node recomputed none. Two independent probes checked nested evaluation errors, recovery and changed dependencies. [S02](docs/DELIVERY_PLAN.md#s02) now has its prerequisites. The six Studio failures and visible game material update remain open.

## 2026-12-13 — Second [delivery assignment](docs/DELIVERY_PLAN.md#suggested-parallel-assignments) (local Windows)

- **T02.** Broadsword `b4317e7` reports interrupted jobs on running tasks even after a recent start. The [session-end suite](scripts/test_session_end_check.py) passed 25 tests before and 28 after. The live interruption probe resumed once, kept the draft and left a completed result alone. Eight archive tests and four targeted queue tests passed. The reporting change does not reclaim a task or restart a worker.
- **S01.** Forge `f06adbf` added [six on-demand material checks](projects/forge/host/desktop-studio/examples/material_continuity.rs). Run `cargo run --offline --locked --manifest-path projects/forge/Cargo.toml -p desktop-studio --example material_continuity` from the root. All six still fail with exit 1. Both controls and 21 related Studio tests passed. Fresh loads lost 4,096 pixels, loading over a later edit left 48 incorrect pixels and the automatic preview missed 52.
- **G01.** Forge `ff84d6a` added [frame controls](projects/forge/domains/game/game-runtime/tests/material_binding.rs). The game-runtime suite passed 16 tests before and 17 after. With a manual binding and explicit sync, the player received the changed metadata and the unrelated crystal stayed unchanged. No rendered pixels changed at 640 × 360 or in the independent 1,280 × 720 Studio paint replay. The armor flash changed 456 and 1,744 player pixels respectively. The rendering path still uses fixed colors. [G02](docs/DELIVERY_PLAN.md#g02) and the Studio integration remain open.

## 2026-12-13 — First [delivery assignment](docs/DELIVERY_PLAN.md#first-dispatch) (local)

- **T01.** Broadsword `810d7bb` added a task and worktree ownership regression. The suites passed 91 tests before and 92 after. A separate rerun passed the new case. Disabling the overlap check in a disposable build let the colliding task start and failed the regression.
- **A01.** Forge `f23b8f9` makes default asset stores allocate from 1. The asset and live-link suites went from 35 passing to 35 passing and three failing with the new tests, then 38 passing after the fix and on independent replay. Corrupt zero IDs remain rejected. No existing store was migrated.
- **V01.** The local replay mapped findings 1–14 to their fixes and historical artifacts. The 41 Forge cases for 1–8 passed. Swarm, recovery, roadmap and registration controls passed. Two historical comparisons failed against changed working files and passed using the pinned bytes. Native scheduling and license controls were checked without re-running all native suites. The old Stage 7 speedup remains unverified.
- **H01.** The [material contract](docs/architecture/material-continuity.md) assigns the producer and both consumers. The same 13-case Studio audit moved from 3 passing and 10 failing to 7 passing and 6 failing. Four database cases recovered. Reopen and automatic preview refresh still fail. Explicit game synchronization updated metadata only. Roadmap 5.1 remains in progress.

## 2026-12-13 — Stage 7 timing and milestone scope (review finding 14, local)

- The [registration audit](docs/stage7/DEVELOPMENT_EFFICIENCY_REPORT.md#registration-audit) reconciled 1,031 baseline and 938 M6a registrations. Removing 127 repeated registrations and adding 34 cases explains the gap. The reported 38.90 s warm library subset and 68.46 s Tier 0 preset measure feedback latency. Equivalent-work speedup remains unverified. The historical records disagree on the timed checkout, profile and repetitions.
- [Status](STATUS.md) now distinguishes historical milestones from current readiness. The roadmap suite passed 26 tests before the change and 27 after it. The new regression failed on the previous wording. [Numerics](docs/nodes/2.8.md) passed 41 default and 47 all-feature tests at Forge `546922f` with `faer` and `rustfft` enabled. Independent reproduction remains pending.

## 2026-12-13 — Cargo test provenance (review finding 13, local)

- [Swarm](docs/stage7/VERIFICATION_METHODOLOGY.md) now checks each selected host test executable and its companion dep-info, when present, before launch. This covers Cargo 1.100 unit output paths without scanning every package in the shared cache. The report includes the checked executable paths.
- The original 30 Swarm tests passed while the new probes reproduced both missed checks with controlled fixtures. All 33 passed after the fix. Removing inspection in a scratch build let both contaminated probes run and failed both regressions. The clean control still passed. Independent reproduction remains pending.

## 2026-12-13 — Recovery coverage (review finding 12, local)

- [Recovery help and examples](docs/CONFIG.md#ignored-files-and-run-recovery) now describe default exclusions and per-folder opt-in. Run and recovery report the original ignored-file ref or say no ignored files were saved. Capture policy is unchanged.
- The two new regression tests failed before the change and caught both injected misstatements in a scratch build. The five integration suites went from 64 to 66 passes. Another 68 CLI, job and MCP call tests and 58 selected unit tests passed. The no-config test required isolation from the repository configuration. A recurring Windows timing failure in the interrupted-check test exposed a buffered log signal. The fixture now signals from inside the running test and checks the child is alive before interruption. Independent reproduction remains pending.

## 2026-12-13 — Swarm evidence integrity (Broadsword `e4773f6`, Forge `546922f`, local)

- [Swarm and Forge](docs/stage7/VERIFICATION_METHODOLOGY.md) verify artifact bytes even when older revisions are allowed. The live checkout differed on two Stage 7 paths. All 20 recorded hashes matched the reconstructed archive, including four files with Windows line endings.
- Swarm retains the actual invocation, command attempts, outputs, exit codes, separate test outcomes and observed adapters. The three selected lanes passed 130 tests. The render commands opened both the Microsoft software adapter and an NVIDIA GPU across the run. No hardware speed claim was made.
- All 30 Swarm tests, 20 merge tests and both original review probes passed. Injecting the historical bypass and inflated counts into a scratch copy triggered both expected failures. Independent reproduction remains pending.

## 2026-12-13 — Swarm native and license coverage (Broadsword `89de12a`, Forge `89e7b65`, local)

- [Swarm](scripts/verify_swarm.py) and Forge CI use [one inventory](projects/forge/native/integration_suites.json). The DAG lane runs the repository license checker. After the staging check and Python tests, the native lane runs each Rust target separately and enforces its minimum with no ignored or filtered tests.
- The two selected lanes passed with 42 Rust tests and 66 Python tests. The license checker reported zero violations. All 24 Swarm tests and seven license tests passed, including controls for an absent Cargo target and a failing license check.
- A local run of the Forge CI verifier scoped to those nine binaries agreed with Swarm and rejected missing, ignored, filtered and undersized summaries. Independent reproduction remains pending.

## 2026-12-13 — Swarm launch failures and fail-fast (Broadsword `5a49d3d`, local)

- [The scheduler](scripts/verify_swarm.py) now releases worker and Cargo slots after launch errors. The report keeps earlier commands and records the failed command, directory and exception with a null return code when no process started. Fail-fast blocks queued lanes and lets running lanes finish.
- Three new [regression tests](scripts/test_verify_swarm.py) failed on the previous code. All 19 scheduler and evidence tests and all three review probes for finding 9 passed after the fix. Injecting a worker startup failure and an executor exit also produced terminal reports. Independent reproduction remains pending.

## 2026-12-13 — Studio MP4 export (Forge `a59159f`, local)

- [Node 4.6](docs/nodes/4.6.md) now verifies the reel before publication and preserves live playback during export. At 60, 120 and 240 BPM all three exports delivered 30 frames at 15 fps. The original code delivered 30, 29 and 14.
- All four regression tests failed before the fix and passed afterward. Nine library tests and six selected Studio integration tests passed. Independent reproduction remains pending. Media Studio stays in progress.

## 2026-12-13 — Nested job deadlock (Forge `d0caf0a`, local)

- [Node 0.4](docs/nodes/0.4.md) now runs same-pool nested work on the calling worker. The one-worker review case returned 9, matching the non-nested calculation.
- All 58 Foundation tests passed. All nine job tests passed in both debug and release. In an isolated copy, disabling inline dispatch for multi-worker loops and nested graphs and reporting the last panic index caused three expected failures. Independent reproduction remains pending.

## 2026-12-13 — Nodegraph reliability (Forge `b6052f8`, local)

- [Node 1.7](docs/nodes/1.7.md) now rejects duplicate subgraph instance keys before serialization. Cutoff and private subgraph inputs preserve signed zero. Connected outputs retain the full port index. Repeated inputs share one evaluation per demand.
- The original suite passed 79 tests. Seven new regressions failed on the previous revision. All 86 passed after the fixes, along with all 12 review probes. A constant-hash control passed 26 focused tests. Reintroducing faults triggered nine failures. Independent reproduction remains pending.

## 2026-12-13 — Sim Analysis 3D viewport (Forge `0973cd5` and `6478a09`, local)

- [Node 4.8](docs/nodes/4.8.md) now displays the solved Tet10 surface, a deformation scale, stress legend and support reactions. Studio uses project-authored glyphs for readable labels and units.
- Three offscreen tests passed. In the side view, reversing the 12 kN load moved the sampled section 81.5 pixels in the opposite direction relative to zero load. The stress colours are interpolated for display. The FEM solver and its convergence limits are unchanged.

## 2026-12-13 — Studio FEM supports and stress (Forge `c2343d0` and `f99a352`, local)

- [Node 3.19](docs/nodes/3.19.md) remains in progress. Studio now reports pin and roller reactions, peak location and volume RMS stress. Check Mesh compares two resolutions. The original line load remains the default, with a uniform quarter-span strip available separately.
- All 14 FEM and 13 publication tests passed. Across four meshes the line-load peak rose 14.60% and the strip peak fell 0.13%. Peak stress and safety factors remain preview results. Independent reproduction is pending.

## 2026-12-13 — Studio FEM bending accuracy (Forge `7c874ba`, local)

- [Node 3.19](docs/nodes/3.19.md) remains in progress. The default cantilever solid now uses ten-node tetrahedra. Its peak displacement was 6.948827 mm versus 6.997085 mm analytically, a 0.69% difference. The previous result differed by 83.37%.
- The local FEM and Studio publication suites passed 13 and 10 tests respectively. The simply supported case differed by 1.49% from its beam reference. Peak stress remains sensitive to refinement and independent reproduction is pending.

## 2026-12-10 — Stage 5: Technology Acquisition, Architectural Consolidation, Physical Fidelity & Scalable Verification (`projects/forge@875d0d4`, root `Broadsword@8098c05` + docs — Stage 5 commits local-only; Stage 4 pushed & CI green)
- **Stage 4 Remote Push, Exact-SHA CI Green & NTFS Reclamation (`77c2910` / `27bf90d`):**
  - Pushed and verified exact SHAs on GitHub Actions: `Ryvexuz/Broadsword@77c2910783b9b06d35dfce642ded09bfc9a8fa0f` (Run [`48518872096`](https://github.com/Ryvexuz/Broadsword/actions/runs/48518872096), `completed` / `success`, `2247s`), `Ryvexuz/forge@27bf90da4c15eafb6c29ac619f452d057c53b947` (Run [`48518881514`](https://github.com/Ryvexuz/forge/actions/runs/48518881514), `completed` / `success`, `2179s`, 8-suite native zero-skip gate `69s`).
  - Reclaimed **`7.915 GiB` logical / `7.975 GiB` NTFS `AllocationSize`** (`67,912` files / `31,570` dirs) via `housekeeping.py clean` while protecting `3d image test/32k.png`, `evidence/`, `render_evidence_v4`/`v5`, `mitsuba-venv`, `tools`, `broadsword_workloads_for_ll*`, and `stage4_*.md` (pre-warning `scratch/character_render/blind_review/overview_B.png` was cleaned as disposable, while `<Artifact>/render_evidence_v4/overview_B_vs_character_v6_sheet.png` remained intact).
- **Permanent Build-Artifact Provenance Guard & Verification Swarm (`Broadsword@320fc57`, fixed in `8098c05`):**
  - Implemented `crates/broadsword/src/buildsrc/provenance.rs`, `prepare_step.rs`, `job/teststep.rs`, and `worktree.rs` automatic detection & selective `-p` cleanup of foreign worktree `.exe`/`.d`/`.pdb` contamination (`tests/artifact_provenance.rs` `4/4` reproducing raw-`cargo` worktree contamination, `core.longpaths = true` for deep Windows worktrees, parent PID-reuse fix in `queue_bash`).
  - Added `scripts/verify_swarm.py` (`8` DAG lanes, `max_cargo_workers=1`, `CARGO_BUILD_JOBS=4`, Win32 process-tree RSS, JSON telemetry, zero-skip enforcement) + `scripts/test_verify_swarm.py` (`7/7`).
  - Wave 5D verification exposed and resolved 3 real defects: (1) `studio-render/src/lib.rs:27` omitted `Vec3Ext` (`forge@875d0d4`), (2) `provenance.rs` `#[cfg(test)]` embedded contiguous worktree string literals into `broadsword-*.exe` `.rdata` causing self-poisoning (fixed via `std::hint::black_box` runtime path construction), (3) `verify_swarm.py` bypassed provenance sanitization on raw `cargo test` (fixed via `sanitize_foreign_build_artifacts`), plus `bench/reviewer/test_score_hard.py` Git Bash resolution under scrubbed Windows `PATH`.
- **External Tech Acquisition Registry & Stage 6 Research Queue (`docs/TECH_ACQUISITION_REGISTRY.md` & `.json`):**
  - Scouted and registered `36` external candidates across `6` domains (`13` required fields each, **zero GPL**: Embree `v4.5.0`, Manifold `v3.5.5`, Jolt `v5.7.0`, `ozz-animation v0.17.0`, `parry3d`, `wasmtime`, `rkyv`, `faer`, `tree-sitter`, `taffy`, etc.) + open artist characters (`AvatarSample_A.vrm` `CC0-1.0`, `LeePerrySmith.glb` `CC-BY-3.0`).
  - Registered `4` external computational research campaigns for Stage 6 read-only evaluation (`RC-WARTHOG-A10II` `50` rounds @ `LL:93aa30c` / `6` inheritance packages `BS-INHERIT-A10II-01..06`, `RC-LAZARUS-I`, `RC-LAZARUS-II`, and `RC-TEMPER-INFERNO` `666` rounds / `297` candidates) plus the Stage 6 `persistent_discovery_spec` (`scripts/research_discovery.py` strictly `read_only` + mandatory `UNVERIFIED_DISCOVERY` quarantine). Zero unverified adoptions in Stage 5; `C:\Users\setup\Desktop\LL` verified untouched (`master @ 93aa30c`).
  - Noted non-blocking external dependency: `\\EVO-X3` (`Broadsword\reference` 2012/2015 Camry LS-DYNA & NHTSA 3.7 GB archive) is not mounted locally (`EVO-X3` transfer needed for full CCSA Camry calibration).
- **Reusable LS-DYNA Pipeline, Thin-Shell Crash Solver & Pure XPBD (`projects/forge@0e27b5f`, merged `62e9ae7`):**
  - Added general `domains/physics/crash-sim/src/lsdyna.rs` importer (`*INCLUDE` traversal guard, SI normalization, SHA-256 provenance, `lsdyna_pipeline` `3/3`), co-rotational 4-node Belytschko-Tsay shells + J2 Cowper-Symonds/erosion + spotweld failure (`thin_shell_components` `3/3`: cantilever `0.121%`, elastic wall `0.2463%`, DP590 box column `4.88%` vs Abramowicz-Jones, `dt->dt/2` `0.36%`, mesh `2.66%`).
  - Multi-vehicle validation (`structural_validation` `6/6`, audited zero Test B tuning/leakage): **Test A Accent** ISO 18571 **`0.5571 -> 0.7502`** / CORA **`0.6089 -> 0.7882`**; **held-out Test B Rio** ISO 18571 **`0.5629 -> 0.7636`** / CORA **`0.5723 -> 0.7997`** (`hg=0.527%`, `res=0.1341%`); Blind EV `fw_force_max=0.0 N`. Honest caveats preserved: `static_crush` over-predicted (`0.5434/0.5386 m` vs `0.3508/0.4368 m`), `dur20g` longer (`0.1364/0.1396 s` vs `0.0826/0.0795 s`), and coarse `n_wall_divs=2` tubes retain `ProgressiveFoldMember` pairing. Added `soft-body::config::pure_xpbd_profile()` (`8/8` passed, `0.0` pen/joint viol, `6.56e-9 m/s`, `1.72x–2.77x` debug overhead).
- **Skeptical LL/WARTHOG R10 Assimilation (`projects/forge@0f028eb`, merged `f110451`):**
  - Adopted **`platform/nodegraph` SoA CSR + Salsa value-hash early cutoff** (`Evaluator::with_early_cutoff(true)`: `77.07x–110.99x` value-changing / `323.20x–369.95x` value-preserving; preserves `Evaluator::new()` semantics) and **`domains/media/compositor` 16 KB L1 stack-tile fusion** (`eval_fused` `9.06 KB` `1.89x–1.95x`, `-88.9%` heap, `max_ulp=0`; `eval_fused_rgba8` `13.06 KB`, `-97.2%` heap; zero cross-domain L2 deps).
  - Kept honest rejections (`SparseOverlay` HashMap `2.03x–2.56x` slower than `DirtyBitset`; Win64 W^X stencils rejected in `raster`; `std::thread::scope` per-step regressed `5.66x–6.58x` @ `64x64`; DX12 WARP loses `315x–680x` vs CPU and must route to CPU — noting `GpuTileCompositor::new` still retains fallback adapter selection pending Stage 6 runtime gate).
- **Dielectric/Glass BSDF Fix, TTFI, Blender/Mitsuba Parity & Artist Characters (`projects/forge@56b6d76`, merged `db3ed90`, `render_evidence_v5/`):**
  - Fixed `Kitchen_set` dark glass jars (`35.8% -> 0.0%` near-black pixels, 0 fireflies, exposure-normalized `BSW vs Blender` PSNR `23.61 dB` vs Stage 4 `22.61 dB`) and cut `display_encode_ms` **~6x** (`77.18 -> 11.47–13.28 ms` cold). Benchmark (`Kitchen_set 1280x720`): 16spp+denoise Broadsword trace `137–197 ms` vs Blender `5.3.1` OPTIX `3.92s` vs Mitsuba `3.9.1` CUDA `0.82s`; 1024spp raw Mitsuba CUDA (`7.32s`) beats Broadsword (`26.92s`, `69.81 Mrays/s`) `3.68x` (Broadsword beats Blender `59.81s` `2.22x`). Added `AvatarSample_A.vrm` (`CC0-1.0`) + `LeePerrySmith.glb` (`CC-BY-3.0`, `16.435 MiB` total in `scratch/assets/open_human/`, 100% SHA-256 verified) retiring `BSCHAR01 v6` (`22/70`).
  - Independent visual verifier (`s5-verify-visual-carbon`, `PASS_WITH_CAVEATS`) documented concrete remaining gaps: ACES vs Khronos vs linear tone-map darkness (`-16%` to `-26%`), `1.55x–1.68x` 16spp glass shader trace slowdown, primary-hit AOV OIDN smearing inside glass, `LeePerrySmith` darker 1–2 px jaw rim & weaker SSS than Blender OPTIX, stylized anime geometry on `AvatarSample_A`, and `glass_dielectric_bench.usda` harness bugs (`1.35x` zoom, `4x` extinction, rough double-tint, Mitsuba `path` vs `volpath`).
- **Desktop Studio Wiring & `core/foundation` Math/RNG Consolidation (`projects/forge@9fc34c8`, merged `a3270e5`, fixed `875d0d4`):**
  - Wired `domains/cad/cam`, `domains/geo/gis-core`, and `domains/audio/audio-dsp` into `host/desktop-studio` `CapabilityPipeline` and migrated `export_deliverables_bundle` / `--export-deliverables` onto real `brep-kernel` AP214 STEP (`8371 B`), `cam` RS-274 + backplot (`158` cuts, `gouge_count=0`), `eda-pcb` Gerber/Excellon, `gis-core` `DemGrid` + UTM Zone 10 + contour SVG (`135979 B`), and `audio-dsp` 9-node stereo WAV (`176428 B`, peak `18234`).
  - Consolidated duplicate `Vec3`/`Quat`/`Mat4`/`Rng` across `10` non-`crash-sim` crates (`+467 / -1217` = **`-750` net LOC**).
- **Wave 5D Independent Verification Swarm (2 `gemini-4-carbon-high` + 1 `gemini-4-neon-high`, Strictly Read-Only):**
  - **`s5-verify-arch-carbon` (`PASS` post-remediation):** `verify_swarm.py` **`8/8` lanes passed** (`901` tests, `0` skipped, `0` zero-skip violations, `647.37s`, `peak_rss_mib=2230.08`, `9` stale artifacts sanitized); `check-deps` (`61 crates, 0 violations`); `native_deps.py status --strict` (`9/9, 0 GPL`); `broadsword.exe build forge` (`exit 0`); `broadsword.exe test forge` (**`2,326 passed, 0 failed, 3 ignored`**, `0` native skips); DX12 WARP `DXC` (**`52/52`**) & `FXC` (**`52/52`**); `broadsword.exe test broadsword` (**`1,031 passed, 0 failed; 42 Python scripts = 1,035 tests ok`**); `housekeeping.py audit` (`87.055 GiB` / `93.47 GB` free >= `20 GB`, `0` stray `target/`, `0` orphaned worktrees, all `6/6` protected asset sets intact).
  - **`s5-verify-physics-neon` (`PASS_WITH_CAVEATS`):** Verified `0` Test B leakage (`lsdyna_pipeline` `3/3`, `thin_shell_components` `3/3`, `structural_validation` `6/6`, `soft-body` `8/8`), `nodegraph` `74/74` + `compositor` `6/6` + `raster` `33/33` + `--self-test` benchmarks, `-750` net math/RNG LOC, `desktop_studio` `31/31`, and live `--export-deliverables` binary/text outputs.
  - **`s5-verify-visual-carbon` (`PASS_WITH_CAVEATS`):** Verified Kitchen glass fix, SHA-256/license asset hygiene, and visual parity vs Blender/Mitsuba caveats above.

## 2026-12-10 — Stage 4: Integrated Capability, LL Transfer & Reconciliation, Physical Fidelity, External Render Benchmarks & Final Adversarial Verification (`projects/forge@27bf90d`, root `Broadsword@9755e2b` + docs — post-CI commits local-only)
- **Stage 4 Remote Push, Exact-SHA CI Green & Free External Tooling:**
  - `Ryvexuz/Broadsword@b93f203fddf8f5b408659bff35d89fb4e7b46e8b`: run [`48460282568`](https://github.com/Ryvexuz/Broadsword/actions/runs/48460282568) — **`completed` / `success`** (`1555.0s`, Build `19s`, Test `1521s`).
  - `Ryvexuz/forge@8ba97b5` (run `48460277837` failed: case-insensitive `Select-String` + missing `native_oidn_dir`) and `3f3ef11` (run `48465019099` failed: `code-editor/tests/lsp.rs` Process/Job race) root-caused & fixed via `CREATE_SUSPENDED` Job Object attach + quote-free ping sleeper in **`Ryvexuz/forge@98d020a7bf3d3319c08750fba24a47fa4c0bd1ae`**: run [`48467832827`](https://github.com/Ryvexuz/forge/actions/runs/48467832827) — **`completed` / `success`** (`1702.0s`, Build, Test, and all 8 native zero-skip suites live incl. `mediaio::denoise`).
  - Staged external CLI reference renderers strictly under `scratch/` (ZERO GPL linking into Broadsword): **Mitsuba `3.9.1`** (`BSD-3-Clause`, `scratch/mitsuba-venv/Scripts/python.exe`, `146.9 MB`, `drjit==1.5.0`) and **Blender `5.3.1`** (`GPLv3` CLI-only, `scratch/tools/blender/blender.exe`, `954.4 MB`, `6dba84d904e6`, Cycles OPTIX/CUDA + CPU).
- **Phase 4A — Security, Paid Spend Metering, Checkpoint Pruning, Housekeeping & Audit Ledger (`Broadsword@c5a621d`, `9755e2b`):**
  - `clients/openai_review.py` & `clients/openai_mcp.py`: Metered failed paid API calls via conservative UTF-8 prompt-token estimation (`api-credits-failed`) + `_PreCallFail`, closed unmetered bypass in `openai_mcp.py::run_agent` (`cap_gate` per turn + `call_type="mcp"`), and eliminated 4 Python invalid escape `SyntaxWarning`s in `test_openai_mcp.py` (`119/119` pass with `-W error::SyntaxWarning`).
  - `crates/broadsword/src/{config,git,cleanup,reviewer,pause}.rs`: Added `checkpoint_keep_last = 20` bounded pruning of completed `refs/broadsword/*` families, wrapped `reviewer::run_cli` in Win32 Job Objects + `200ms` pipe drain, sanitized `pause::alert` control chars, protected Stage 4 `mitsuba-venv`/`tools`/`broadsword_workloads_for_ll*`/`stage4_*.md` in `cleanup.rs` & `housekeeping.py`, and upgraded `housekeeping.py::allocated_file_size` to Win32 `GetFileInformationByHandleEx(FileStandardInfo)` (`AllocationSize`, `test_housekeeping.py` `11/11`).
  - Reconciled Fable, Nov 29 Greg cleanup, Extra-Findings, Astra sweeps (`66.2%` inflation & disproven `r1:s1-11`), Stage 1–4A findings (`git grep -i "\bfrank\b"` = 0 files/commits on disk) in `scratch/stage4_audit_ledger.md`.
- **Phase 4B-1 — `desktop-studio` Domain Wiring, Standalone `--package-game`, Typed Units & LL Production Graph (`projects/forge@bf4d923`, `d025585`, fixed in `27bf90d`):**
  - Added `core/live-link/src/units.rs` (`LengthUnit`, `UpAxis`, `OriginConvention`, `SpatialFrame`, 3x3 inertia), stripped L0 shadow mocks from `core/agent-api/src/headless.rs` (`unsupported_capability`, `7/7`), added `host/studio-shell/src/schema.rs` (`27/27`), wired `brep-kernel`, `fem`, `eda-pcb`, `rigid-body`, `path-tracer`, `mediaio`, `scene`, and `agent-api` into `host/desktop-studio` `CapabilityPipeline` (`61` crates, `0` ADR 0005 violations), and implemented standalone `game-runtime` `broadsword-game.exe --manifest` packaging/execution verified in an isolated temp folder with `broadsword-studio.exe` absent + fail-closed GLB SHA-256 tamper rejection.
  - Note: Phase 4C adversarial verification (`#449`) caught `CapabilityPipeline::run_cad_fem_export` dropping CAD cross-section/material/`part_id` into hardcoded `0.10x0.14 m` steel FEM and Cargo 1.100 4-level path mismatch in `resolve_broadsword_game_exe`; both fixed and verified (`35/35` `desktop-studio`, incl. `[100,20,20]` vs `[100,20,40]` mm `8x` Euler-Bernoulli stiffness negative control) in `projects/forge@27bf90d`. Remaining legacy `--export-deliverables` (`lib.rs:4641`) logged candidly.
  - Upgraded `core/asset-db/examples/packed_graph_bench.rs` with fair strong baselines (`SlotSmallVec`, `CowArc`, `StaticCsr`, `BTreeEpoch`, `ArcBTreeDelta`, `100K` & `1M`, `1%`/`30%`/`60%`/`10K` star-hub/`50%` churn/`8R+2W`, isolated RSS): `PackedOverlay` wins sparse counterfactuals (`330.80ms` vs `5654.64ms` `BTreeEpoch` = `17.09x` & `40.4 MB` vs `1179.1 MB` RSS @ 100K; `403.7 MB` vs `4985.6 MB` `Slot` @ 1M) & star-hubs, while `SlotGraph` wins `50%` dynamic churn (`4–6x`) & `8R/2W` concurrency. Integrated `AssetSlot` + `EdgeAdj` + TLS `EpochMark` + `snapshot_packed_graph()` + Kahn load into `core/asset-db` (`16/16`) and `IncrementalHierarchy` into `core/scene` (`61/61`).
- **Phase 4B-1 — Render Pipeline, External Baselines, OpenUSD Consolidation & `BSCHAR01 v6` (`projects/forge@c7fc8a1`, `c0df698`):**
  - Gated CPU BVH2 build (`bvh_prep_ms = 0.000` on Vulkan HW-RT vs `733.79ms` `ComputeBvh`) and added persistent `RenderSession` (`Kitchen_set` `1280x720@16spp`: cold `usd_load=5129.81ms` / `1278.98ms` OS-warm -> warm `usd/prep/bvh/upload=0.000ms`, `trace=127.62ms` `801.1 Mrays/s`, `denoise=99.42ms`, total warm `~425.6ms`, `896.19 MiB` RSS; note cold/warm TTFI stays above original `450 ms / 80 ms` research goal and `oidn-detail` `GradSim = 0.5969 < 0.70`).
  - External 1:1 benchmarks (`scratch/render_evidence_v4/benchmark_summary_v4.md`): `Cornell PBR 1024spp` vs Blender `5.3.1` OPTIX (`38.62 dB`, `SSIM=0.9466`, `DE2000=0.69`, `SilIoU=0.9941`); `Kitchen_set 1024spp` trace `5,113.6 ms` (`khronos`) / `6,020.2 ms` (`aces2`) vs Mitsuba CUDA `6,223.1 ms` vs Blender OPTIX `38,189.0 ms`, while Blender `16spp OPTIX+OIDN` retains higher denoise fidelity (`37.14 dB` in `4,857 ms` warm vs Broadsword `30.87 dB` in `425.6 ms` warm; upper-shelf dark glass props & glossy curtain contrast logged candidly).
  - OpenUSD: `PureRust` vs `PixarNative 26.08` are bit-identical (`PSNR=inf`, `SSIM=1.0000`, `536,950` tris, `48` protos / `396` insts); `PureRust` ~`1.7x` faster (`1343.90` vs `2322.52ms`), `preferred_usd_policy()` prefers `PixarNative` (MaterialX/`UsdSkel`/Hydra) with `PureRust` fallback.
  - **`BSCHAR01 v6` Regression & Retirement (`#433`):** `v6` (`settled_v6.bschar`) eliminated shoulder hair triangle starbursts (`Crop Hair +1`), **but independently regressed `28/70 -> 22/70`** (`crop_face_eyes_1024.png`: black left-eye sclera vertical clipping void + flat striped peach lip sticker; `physics_v6.json`: Panels 1–2 unsettled at `0.118725 m/s`; dark backdrop + emitter quad in hair crop). Procedural trig-cage iteration formally **retired** from visual quality progression in favor of open-licensed artist `.usd` topology.
- **Phase 4B-2 — Geometry-Driven `crash-sim`, `soft-body` Ablation, LL A8 Reconciliation & Dev Simplification (`projects/forge@ae7ebeb`, `a8ee049`; `Broadsword@4a36614`):**
  - Added 6-DOF co-rotational `structural.rs` parameterized solely from `VehicleGeometrySpec` (zero Test B tuning): elastic impact `0.0001%` `|dKE|/KE0`, `60x50x1.5 mm` DP590 rail `9.23%` vs Abramowicz-Jones + `7.73x` densification, `h->h/2 <= 0.004%`, Blind EV `fw_max = 0.0 N`, Test A/B correlation `r=0.9018`/`0.9343`, **but ISO 18571 (`0.5571` Accent / `0.5629` Rio) downgraded candidly below `0.75` research target** (beam-only without thin shells). `soft-body` `CorrectionAblationConfig` proved pure XPBD (`substeps=8, iters=6, joint=16`, all 3 artificial clamps OFF) reaches `pen=0.0, max_speed=6.56e-9 m/s`.
  - Archived 20 obsolete Nov-2026 scripts (`92->72`, `-5,728` LOC), unified test `SandboxPermit=2`, confirmed LL A8 `SlotEpoch` retirement via `crates/broadsword/examples/transport_bench.rs` (`SlotEpochV4` `12.1x–467.2x` worse `p50`, `2.51x–9.52x` worse `p99`), and packaged standalone `W1`–`W6` baselines in `scratch/broadsword_workloads_for_ll/` (`6/6` in `579.67 ms`).
- **Phase 4C Cross-Family Adversarial Verification & Remediation (`gemini-4-carbon-high` fallback after `claude-opus-5-5-high` weekly `429` exhaustion):**
  - Purged stale `worktrees/forge/s4-studio-integrate` `.exe` poison across `build/` (`Removed 67,796 files, 13.4 GiB`, confirmed `0` poisoned `.exe`s after rebuild), rebuilt cleanly (`52.3 s`), and verified: `check-deps` (`61 crates, 0 violations`), `native_deps.py status --strict` (`9/9, 0 GPL` across `1,988` binaries), `test_housekeeping.py` (`11/11`), `test_openai*.py` (`119/119, 0 warnings`), `desktop-studio` (`35/35`), **`broadsword.exe test forge` (`2,310 passed, 0 failed, 3 ignored` in `25m 47s`; all 8 native suites `39/39, 0 skipped`)**, `broadsword.exe test broadsword` (`1,024 passed, 0 failed` + `41` Python scripts on `4a36614`), `housekeeping.py audit` (`90.669 GiB` / `97.36 GB` free >= 20 GB, `build/` `19.359 GiB` logical / `19.458 GiB` alloc, `scratch/` `10.409 / 10.509 GiB`, `0` stray `target/`, `3d image test/32k.png` & `evidence/` intact), and `C:\Users\setup\Desktop\LL` verified untouched (`master`). Remaining open items: Defect #4 (`platform/gpu` WARP+DynamicDxc validation guard & upstream `naga` SPIR-V `VUID-10871`), `--export-deliverables` legacy helpers, physical tablet/audio hardware (`1.1`/`2.2`/`1.10`), and unpushed local commits (`projects/forge@27bf90d`, `Broadsword@9755e2b` + docs).

## 2026-12-09 — Comprehensive Audit Remediation, Security/License Hardening, LL Cross-Research & Stage 2–3 Verification (`projects/forge@8ba97b5`, root `Broadsword@c64255c` + docs)
- **Stage 1 — Approved GitHub Push & Exact-SHA Remote CI Check:**
  - `Ryvexuz/Broadsword@ec4661aae9e82ccd3fc8c6b406ee4870fc69f222`: run `48386872406` — **`completed` / `success`** (`Build` `25s`, `Test` `29m 26s`).
  - `Ryvexuz/forge@e245337d5161bfc05a89031b45362437d7cab5e0`: run `48386863678` — **`completed` / `failure`** in Step 12 `Test` (`37s`, exit `1`, no `FAILED|` annotations). Reproduced locally under DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME="Microsoft Basic Render Driver"`): `-p gpu --test compute_rt` and `-p path-tracer --test dcc_integration` aborted with `exit code 2173` (`0x87d` `D3D12SDKLayers` fatal `RaiseException` caused by `wgpu-core` `CLEANUP_WAIT_MS` `60s` expiry resetting in-flight allocators during slow WARP FXC/-Od megakernel runs). Resolved in `projects/forge@5ce3382`/`8ba97b5`.
- **Stage 1 — Memory Safety, Concurrency, Numerical Correctness & Dev Perf (`projects/forge@add9200`):**
  - `platform/audio-device`: Removed unsound `unsafe impl Sync for SpscRing<T>` (`!Sync` `compile_fail` doctests), added `SpscRing::into_split() -> (SpscProducer, SpscConsumer)`, checked capacity math, upgraded `StreamLifecycle` ordering to `SeqCst` (`6/6` + `3/3` doctests).
  - `platform/mediaio`: Fixed `YuvConverter` parallel `&mut` aliasing UB via `split_at_mut`, checked dimensions, and added `1/2/4-bit` sub-byte PNG `Grey` expansion (`4/4`); `scene/src/gltf.rs` GLB chunk pre-allocation hypothesis **disproven** (`import_gltf` validates bounds before allocating; added adversarial regression test, `64/64`); physics `.abs()` sign error hypothesis **disproven** (`fluids`/`rigid-body` verified cleanly).
  - `domains/cad/brep-kernel`: Added iterative `STEP` argument depth limit `MAX_ARG_DEPTH = 64` (`10,000`-paren DoS rejected) and scale-relative `brep.rs` tolerances (`1e-5`/`1e-6 mm`, `37/37`).
  - Enabled `[profile.dev.package.{soft-body,fluids,mediaio}] opt-level = 2` preserving `debug-assertions` & `overflow-checks` (`soft-body` `-25%`, `mediaio` `-44%` runtime), and resolved all 6 Cargo `[[example]]` filename collisions (`0` workspace collision warnings).
- **Stage 1 — Security, Process Lifecycle, GPL Sanitization, Optional `OIDN 2.5.1` & Housekeeping (`266af81`, `6bde8cf`, `projects/forge@a3bc0fa`, `1fa8f0a`):**
  - Sanitized `shared/native/lldb-dap-23.1.7` (`2,497` GPL/cross-arch files stripped incl. `busybox/`, `mingw32-make.exe`, `gendef.exe`, `widl`; `125` host files / `497.82 MB` kept; `0` GPL across `shared/native/`); added `exclude_globs`, `health_checks`, rollback-safe `_atomic_swap_with_rollback`, `test_forge_mirror_in_sync` fail-loud missing-forge guard (`test_native_deps.py` `16/16`). Staged optional `OIDN 2.5.1` (`Apache-2.0`, `79.26 MB`, `doc/LICENSE.txt`) + `DenoiserSelector` (`mediaio::denoise` `4/4`).
  - Hardened `crates/broadsword/src/scrub.rs` (DB URIs, tokens, fail-closed `.env`/JSON/YAML), enforced Windows Job Objects (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, `CREATE_SUSPENDED`) across `donecheck`/`job`/`mcp`, added Cargo `1.100+` `--prune-cargo-age` & unified `cleanup.rs`/`housekeeping.py` protection lists (`test_housekeeping.py` `10/10`), and fixed `queue_train.rs` parallel host commit-limit OOM (`os error 1455` / `LNK1102`) via `TrainPermit` (`MAX_CONCURRENT_TRAIN_ROOTS = 2`).
- **Stage 1 — Read-Only Capability, Governance, LL Research & `crash-sim` Audit (`scratch/audit_capabilities_research_report.md`):**
  - Audited 61 `projects/forge` crates: `15` wired into `desktop-studio` (`0/40` `domains/*/*`), `20` standalone bins/deps, `26` isolated libs (`12` `Vec3`, `20` `Rng`, `6` `Bvh`, `5` `Framebuffer`/`Mesh`/`Undo` duplicates remaining).
  - Confirmed & logged: fabricated `tri_count` formula (`studio-shell`) alongside 6-face STEP box (`live-link`), `--package-game` hardcoded demo export (`desktop-studio`), `fluids` constant-mass SPH check & empirical `0.72`/`exp(-sub_dt/0.30)` factors, `soft-body` final-25% damping & `4.5 cm` post-sim collision projection, `crash-sim` zero-gravity 48-node no-engine lattice / `+67.5%` `ImplicitEuler` Check `5.4` divergence / held-out Test B failure (`dv_mps norm=1.0650`), and process/model-routing evidence (`evidence/bench*`, `prompt-rules-2026-11-20.md`: adding 3 reviewer prompt rules collapsed Haiku recall `7.5 -> 1.0/20`).
  - Audited `C:\Users\setup\Desktop\LL` (strictly read-only): identified transferable mechanisms (`SharedMultidimGraph`, Immutable Base + Sparse Delta Overlays, `SlotEpoch`, JTMS), negative controls (`exp_freight_3` `0/4` gates, `GraphIrShared < PackedSsaIncr`, `EAC-01..20`), and designed 3 adversarial Broadsword workloads (`W1`–`W3`).
- **Stage 2 & 3 — Remediations & Independent Verification (`projects/forge@0b652c0`, `5ce3382` -> merged `8ba97b5`):**
  - **`desktop-studio` / `studio-shell` (`0b652c0`):** `--package-game` now exports the authored workspace / CLI `--level`/`--obj`/`--glb`/`--session` scene with `export_manifest.json` (`33/33`); eliminated fabricated `tri_count` & relabeled simplified stubs (`27/27`, `live-link` `17/17`).
  - **`fluids` & `crash-sim` (`0b652c0`):** Added real SPH density/volume continuity metrics & FLIP sensitivity tests (`13/13`); added `cora.rs` ISO 18571/CORA scoring, `ImplicitEuler` 5.4 regression test, `packed_graph_bench.rs` LL prototype (`N=100K, B=64`: `9579.74 -> 811.87 ms` = **`11.80x`** speedup, `1156.4 -> 14.6 MiB` dRSS = **`79x`** less RSS), and `crash_diagnostic_proto` (`1015 passed, 2 ignored`, candidly reporting Test A ISO `0.6399->0.6757` vs Test B `0.5867` clearance bottoming).
  - **DX12 WARP `2173` Fix, Live `OIDN 2.5.1`, `Kitchen_set` & `BSCHAR01 v5` (`5ce3382`):** Added portable `DynamicDxc` discovery + `WARP_EXEC_LOCK` + `-Od` removal under DX12 WARP (`gpu` & `path-tracer` passed `100%` on Vulkan, DX12 WARP DXC, and DX12 WARP FXC); wired live `OIDN 2.5.1` (`21.4 ms` CUDA warm / `68.3 ms` CPU @ 8-spp); fixed `Kitchen_set` framing/OIDN (`30.89 dB`, `0.7826` SSIM, candidly noting `grad=0.5963 < atrous 0.7252` micro-grain smoothing); improved `BSCHAR01 v5` from **`23/70 -> 28/70`** (`60/70` Ref, candidly logging remaining facial topology, shoulder hair-tip starburst webs, garment/anatomy & skin/light gaps).
  - **Final Independent Verification (`projects/forge@8ba97b5`):** `check-deps` (`61 crates, 0 violations`), `native_deps.py status --strict` (`9/9` staged incl. optional `openusd-native` & `oidn`, `0` GPL), Python suites (`16/16`, `10/10`, `29/29`), `housekeeping.py audit` (`94.113 GiB` free, `build/` `26.031 GiB`, `scratch/` `7.786 GiB`, `shared/native/` `1.477 GiB`, `0` stray `target/`), `--workspace --no-run` (`0` errors/warnings/collisions), `broadsword.exe test forge` (`2,296 passed, 0 failed, 3 ignored`; all 7 CI native suites + `mediaio::denoise` `0` ignored), `broadsword.exe test broadsword` (`1,018 passed, 0 failed; 41 Python scripts ok (373.1 s)`), and `C:\Users\setup\Desktop\LL` verified strictly untouched (`HEAD 734e4e4`).

## 2026-12-09 — Visual Fidelity, RTX 4050 HW Ray Query, Shared Enhancement, Asset DB & Competitive Mitsuba Baseline (`projects/forge@e245337`, root `Broadsword@b8d67b8` + docs)
- **Wave 1 — Approved Push & Remote CI Verified Green (`Ryvexuz/forge@5d49b24` / `Ryvexuz/Broadsword@3766fe6`):**
  - Removed empty `projects/crash-sim/target` (`0` entries) and verified exact pushed SHAs on GitHub Actions: `Ryvexuz/forge@5d49b24ce54bcefedd7ab5320f89589a525f8774` run `48325614201` (`completed` / `success`, `39m 54s`, Step 13 native zero-skip `92s` passed) and `Ryvexuz/Broadsword@3766fe69a4fb41f4ad4db1044415e5a115c94502` run `48325620967` (`completed` / `success`, `31m 55s`).
- **Wave 1 — Queue-Lock Flake Root-Cause Fix, Forge Dev Speedup & `openusd-native` Staging (`projects/forge@448a9d0`, root `1b10208`..`b8d67b8` — local-only):**
  - **Queue-lock flake (`8509c8c`):** Reproduced `locks::a_second_queue_run_gets_busy_while_one_is_running` (`the reviewer CLI exited 1`). Root cause: `crates/broadsword/tests/queue.rs::kill_tree` ran `taskkill /T` *before* `c.kill()`, terminating `fake_claude.exe` first so parent `broadsword.exe` saw exit 1 on its 25ms `try_wait()` poll (`reviewer.rs:534`). Replaced `kill_tree` in `queue.rs` & `queue_train.rs` with parent-first Win32 `CreateToolhelp32Snapshot` + `c.kill(); c.wait()` before descendants (`30/30` concurrent loaded stress passes).
  - **Forge verification speedup (`67e2c38`):** Added `[profile.dev.package.crash-sim] opt-level = 2` (retaining `debug-assertions = true`, `overflow-checks = true`, byte-identical CSV SHA-256 `E14A0CD7...`): `crash-sim` dev suite dropped `1762.88s -> 761.03s` (`2.32x`), full `test forge` dropped `2276.79s -> 1684.09s` (`-592.70s` / `-26.0%` with `+32` new tests). Audited `build/` (`cargo 1.100.0` per-unit caches under `build/<profile>/build/<crate>/<hash>/` explaining `cargo-sweep 0.8.0` empty output) and integrated `run_cargo_sweep` into `scripts/housekeeping.py` (`test_housekeeping.py` `9/9`).
  - **Optional `openusd-native` 26.08 (`1b10208`, `f46b150`, `b8d67b8`):** Audited all 96 PE DLLs in curated headless `conda-forge` `openusd 26.08` (`142.59 MB` staged incl. `bsw_usd_bridge.dll`, ZERO GPL, ZERO LGPL), added `optional = true` in `native/manifest.toml` + `native_deps.py` + `UsdBackendSelector`, and optimized `openusd_bridge.rs` (`Kitchen_set.usd` `1169.74ms -> 485.52ms` = `2.41x` faster; `test_native_deps.py` `14/14`).
- **Wave 2 — Shared GPU Materials / HW RT, Denoising / 4K$\rightarrow$32K Enhancement / Visual Eval, Asset Watcher & AI Schema (`projects/forge@13ee102` — local-only):**
  - `platform/gpu` (`7b63dfd`, `25/25` Vulkan RTX 4050 & `25/25` DX12 WARP): Added `GpuTextureAtlas` (mipmaps/sRGB/HDR), tangent-space normal/roughness/metallic/AO/emissive/opacity maps, Skin Burley SSS, Eye cornea/iris, Hair dual-lobe scattering, Cloth Charlie sheen, 2D-CDF HDRI, Albedo/Normal/Depth AOVs, and RTX 4050 `VK_KHR_ray_query` (`HardwareRayQuery` Cornell `670.98 Mrays/s`, textured `512x512@4spp` `105.31 Mrays/s` vs BVH `85.89 Mrays/s`, reusable `RayQueryService`, FXC slot shrinkage `6986 -> 4903` for DX12 WARP `ComputeBvh`).
  - `platform/mediaio` (`e206f3c`, `34/34` dev & `--release`): Added `denoise.rs` (`JointATrousDenoiser` `52.38 dB` / `131.26 ms` / `40.8 MiB`, plus live `OIDN 2.5.1` evaluation `Apache-2.0` `54.00 MB` zip on CUDA `39.12 ms` & CPU `206.07 ms`), `upscale.rs`/`enhance.rs` (`Lanczos3`/`Mitchell`/`EdgeDirected`, `FaithfulReconstruction` hallucination guard), `tiled.rs` (4K $\rightarrow$ 32K `604 MPix` in `24.35 s` at `peak_RSS=99.5 MiB`, zero seams), and `visual_eval.rs` (`PSNR`, `MS-SSIM`, `CIEDE2000`, `GradSim`, `IoU`, sheets).
  - `core/asset-db` & `core/agent-api` (`5126dbd`, `21/21`): Added `AssetWatcher`, `DerivedCache` (`75.0%` blob dedup `64 -> 16 MiB`, `2.71x` warm speedup), `ProvenanceRecord`, advisory `.lock`, WAL crash recovery, and `CapabilityRegistry v1`.
- **Wave 3 & 4 — Character Loop (`13/70 -> 23/70`), Mitsuba 3 Comparison & Live Viewport (`projects/forge@e245337` — local-only):**
  - `character-render-loop` (`63cb8a7`, `37/37` Vulkan & `22/22` DX12 WARP): Wired shared GPU/denoiser/visual-eval across `path-tracer` & `studio-render`; `Kitchen_set` HW-RT denoised ran at **`1,073.11 Mrays/s`** (`145.69 ms`, **`14.80x`** over `ComputeBvh`, `+3.10 dB` denoiser gain). Head-to-head vs **`Mitsuba 3.9.1`** (`Kitchen_set` `1280x720@32spp`): Broadsword HW-RT `134.15 ms` (`1,165.42 Mrays/s`) & BVH `27.87 ms` vs `cuda_ad_rgb` `767.05 ms` (`1,134.60 ms` load+BVH) and `scalar_rgb` `16,622 ms` (`Cornell PBR` HW-RT `49.11 ms` vs `361.89 ms`); Mitsuba keeps faster cold TTFI (`2.54s` vs `2.96s`), lower scalar RSS (`313 MiB`), cleaner un-denoised low-spp variance, and differentiable/spectral integrators. Character loop Iter 1 $\rightarrow$ Iter 4 (`PSNR 17.93 -> 19.43 dB`, `CIEDE2000 7.81 -> 6.24`, `max_cloth_skin_penetration_m = 0.0`) independently scored **`23/70`** vs `13/70` Iter 3 & `60/70` Ref (`-37` pts behind ref, documenting remaining face patch seams, polygonal braid, bodice shield/straps, flat lighting wrap, and denoiser smearing).
  - `desktop-viewport-live` (`a5cb9f7`, `59/59` Vulkan & DX12 WARP): Wired interactive orbit/pan/zoom, `RayQueryService` pick (`1.791 ms`), incremental TLAS refit (`0.221 ms` vs `413.956 ms` cold build), `1-spp` nav (`1.789 ms` @ 640x360, `5.878 ms` @ 1280x720 = `450.36 Mrays/s`), 16-spp convergence (`99.653 ms`), OCIO 3D LUT cached in `DerivedCache`, `AssetWatcher` reload, and decoupled background jobs.
- **Wave 4 Final Independent Verification (`projects/forge@e245337`, root `Broadsword@b8d67b8` + docs):**
  - `check-deps` (`61 crates, 0 violations`), Python suites (`17/17`, `14/14`, `29/29`, `9/9`), `native_deps.py status --strict` (`8/8` ZERO GPL), `roadmap_status.py` (`71` nodes), `housekeeping.py audit` (`0` stray `target/`, `90.652 GiB` / `97.34 GB` free, `build/` `30.816 GiB`, `scratch/` `7.338 GiB`, `shared/native/` `1.614 GiB`, `25` duplicate DLL names / `15.95 MiB`), `clippy -D warnings` (`0` rustc & `0` Cargo manifest warnings).
  - `broadsword.exe test forge`: **`2,273 passed, 0 failed, 3 ignored`** in **`1684.09s`** (`-26.0%`), `--locked --no-run` exit `0` (6 pre-existing Cargo example collision warnings `acceptance`/`bench`); DX12 WARP parity: **`106/106`**; `broadsword.exe test broadsword`: **`1,012 passed, 0 failed; 41 Python scripts ok (235.4 s)`** + **20/20** concurrent queue-lock stress runs (`0` failures). Physical stylus (`1.1`/`2.2`) and audio loopback (`1.10`) remain pending physical hardware.

## 2026-12-09 — Remote CI Green (`069e1e4`/`2624e22`), Housekeeping Governance (`1caebce`), OpenUSD Evaluation (`669e4eb`), & Flagship DCC/Render Slice (`projects/forge@5d49b24`)
- **Stage 0 — GitHub Push & Remote Exact-SHA CI Verified Green:**
  - `Ryvexuz/Broadsword` (`2624e225366090e09551b1d498211be8681c7ace`): run `48225533265` — `completed` / `success` (`00:31:11`).
  - `Ryvexuz/forge` (`069e1e4f65e997eed1fe4cdf6feae6ce53cf9ef4`): run `48234033642` — `completed` / `success` (`00:40:02`), including `Build OCIO C-ABI bridge` (`2s`), `Build OCCT C-ABI bridge` (`13s`), `Build` (`1577s`), `Test` (`628s`), and `Verify native integration tests executed (zero skips)` (`88s`). Resolved two Windows CI issues cleanly: `tar.exe` lacking `--zstd` on `windows-latest` (`9d479c8`, synced to root `e77c467`) and `ShowWindow(hwnd, 4)` in `platform/gpu/tests/gpu.rs` (`069e1e4`).
- **Stage 0 — Comprehensive Storage Audit & Automated Housekeeping (root `1caebce` — local-only):**
  - Added `scripts/housekeeping.py` (`audit [--json]`, `clean --dry-run|--apply`, allowlist/reparse-point/protected-path fail-closed guards, uncertain-file preservation, stray-`target`/duplicate-DLL reporting) + `scripts/test_housekeeping.py` (`8/8` OK, wired into `broadsword.toml`).
  - Before $\rightarrow$ after cleanup (`15,932` files deleted, `10,331` empty dirs pruned): directly freed `1.828 GiB` logical & `GetCompressedFileSizeW` allocated (`build/` `16.909 -> 16.176 GiB`, `scratch/` `7.209 -> 6.566 GiB`, `C:` free `104.749 -> 105.461 GiB`), documented `24` duplicate DLL filenames across `shared/native/` (`15.87 MiB` cross-bundle excess) and 1 empty `projects/crash-sim/target` dir.
- **Stage 0 — OpenUSD Architectural Evaluation & Unified `UsdBackend` (`projects/forge@87ed68f`, merged `669e4eb` — local-only):**
  - Audited Windows x64 Pixar C++ SDK options: PyPI `usd-core` omits `.lib`/`pxr/*.h`; NVIDIA prebuilt SDK enforces proprietary `repo_nv` EULA + LGPL-3.0 `PySide6`; `conda-forge/win-64::openusd 26.08` direct headless C++ subset (~32 MB compressed / ~145 MB extracted) is ZERO GPL with 2,099 `pxr/*.h`, 78 `.lib`, 83 `.dll`, 57 `plugInfo.json`, MaterialX `1.39.5`, and Hydra.
  - Added `core/scene/src/usd_backend.rs` (`UsdBackend`, `UsdBackendKind::{PureRust, PixarNative}`, `UsdRenderScene`, `UsdCameraSpec`, `UsdLightSpec`, `UsdMaterialSpec`, `UsdSkelAnimationTrack`) + narrow versioned `core/scene/native/{bsw_usd_c_abi.h, pxr_usd_c_bridge.cpp, build_bridge.py}` and executed the 13-criteria benchmark (`62/62` `scene` tests passing in dev & release). Retained pure-Rust `openusd 0.9.0` (`Kitchen_set` `89.67 MB` RSS, `100%` matrix parity `5.116e-13`) as default while keeping opt-in `PixarNative C++ 26.08` (`225.57ms` vs `680.40ms` on `Kitchen_set`; `1,270.92ms` vs `4,830.37ms` on `51,005`-prim stress scene) for large-scene/Hydra/MaterialX paths.
- **Stage 1 — Shared Color, GPU Compute RT, Persistent Asset DB & Cleanup (`b5e4aac`, `6a0b26e`, `cf3dc98`, `a8845b1` — local-only):**
  - `platform/color/src/ocio_lut.rs` (`15/15` tests): OCIO `33^3`/`65^3` `Log2Shaper` HDR 3D LUT baking + `.cube` export + parallel CPU helpers (`65^3` tetrahedral `rms_err = 2.998e-3`; `512x512` `12.80 MPix/s` parallel OCIO).
  - `platform/gpu/src/compute_rt.rs` + `shaders/compute_rt.wgsl` (`22/22` Vulkan & `22/22` DX12 WARP): shared BVH2 compute path tracer (GGX, NEE+MIS, thin-lens DoF, Dome+Sun, 3D LUT display pass) achieving **`236.37 Mrays/s`** on Vulkan RTX 4050 (`6.03 ms` @ `128x128x16spp`) and **`2.31 Mrays/s`** on DX12 WARP.
  - `core/asset-db` (`8/8` tests): added pure-`std` FIPS 180-4 SHA-256 + atomic content-addressed persistence (`schema=bsdb-v1`, `save_to_dir`/`load_from_dir`). Removed unused `numerics` dep from `character-assets` (`0` Cargo manifest lint warnings!) and deduplicated residual ancestor-skip loops in `brep-kernel` (`35/35`) & `gis-core` (`11/11`).
- **Stage 2 — Flagship DCC/Render Vertical Slice (`projects/forge@9b2446f`, `5d49b24` `Cargo.lock` — local-only):**
  - Wired `domains/render/{path-tracer, studio-render}` to `foundation`, `scene::usd_backend`, `color`, `gpu::compute_rt`, and `mediaio` (`exr`/`png`); added `ThinLensCamera`, 2D-CDF HDRI `EnvironmentMap`, and headless CLI (`--usd`, `--backend`, `--color-pipeline`, `--exr`, `--json-report`).
  - `--release` acceptance benchmarks (`--color-pipeline ocio-aces2`, `seed=42`):
    - **Pixar `Kitchen_set.usd` (`1280x720@16spp`, `536,950` tris):** GPU `462.603 ms` (`169.000 Mrays/s`, identical deterministic `output_sha256` across 2 runs, `388.88 MiB` RSS) vs CPU `63,606.380 ms` (`1.229 Mrays/s`, `200.16 MiB` RSS) — **`137.497x` speedup**, `42.952 dB` PSNR (note: `Kitchen_set.usd` omits cameras/lights/`UsdPreviewSurface`, so `PreparedRtScene` inferred defaults; 16-spp MC noise & flat backdrop remain visible).
    - **`BSCHAR01` (`settled_v3.bschar` panel 0, `1920x1080@16spp`):** GPU `569.646 ms` (`118.432 Mrays/s`) vs CPU `22,252.469 ms` (`3.032 Mrays/s`) — **`39.064x` speedup**, `62.699 dB` PSNR (note: GPU `RtScene` currently uses flat averaged per-material shading without 2D textures, SSS random-walk, or eyelash alpha cutout; full CPU turnaround path remains intact).
- **Stage 3 — Independent Read-Only Verification (`projects/forge@5d49b24`, root `Broadsword@e77c467` + docs):**
  - `check-deps` (`61 crates, 0 violations`), Python suites (`17/17`, `13/13`, `29/29`, `8/8`), `native_deps.py status --strict` (`7/7` ZERO GPL), `roadmap_status.py` (`71` nodes), `housekeeping.py audit` (`98.44 GiB` / `105.70 GB` free, `build/` `20.85 GiB`, `scratch/` `6.45 GiB`).
  - `cargo clippy --offline --workspace --all-targets -- -D warnings`: `0` rustc/clippy warnings AND `0` Cargo manifest warnings.
  - `broadsword.exe test forge`: **`2,241 passed, 0 failed, 3 ignored`** (pre-existing ignored: `write_stroke_golden`, `a_stopped_car_is_out_and_the_round_finishes`, `capture_pre_follow_fixtures`); clean-HEAD `--locked --no-run --workspace` & `-p path-tracer -p studio-render --locked` (`21/21`) exit `0`; DX12 WARP (`-p gpu -p path-tracer -p studio-render -p desktop-studio --locked`): **`71 passed, 0 failed`**.
  - `broadsword.exe test broadsword`: initial run failed (`723/1` on known load flake `locks::a_second_queue_run_gets_busy_while_one_is_running`); confirmation rerun passed **`1,012 passed, 0 failed; 41 Python scripts ok (176.1 s)`**.
  - Physical hardware calibration (`1.1`/`2.2` stylus, `1.10` audio loopback) remains deferred pending physical hardware.

## 2026-12-08 — Option 1 CI Green, Wave B2-b (`OpenColorIO`/`OCCT`/`PROJ+GDAL`/`OpenUSD`) & Phase C Platform Integration (`projects/forge@03a6572`, root `19611a7`)
- **Option 1 — Reproducible Native CI Provisioning Verified Green (Exact Pushed SHAs):**
  - `Ryvexuz/forge` (`7056576606b2a20111dc703a4b7d569359378fde`): run `48187629678` — `completed` / `success`, caching `shared/native`, running `native_deps.py` SHA-256 verification/staging (`status --strict`), and executing non-skip native suites (`mediaio::ffmpeg_native`, `audio-dsp::plugin`, `debugger-profiler::lldb_dap_e2e`).
  - `Ryvexuz/Broadsword` (`b307df50c430a0de41ff64f72ac58c48063c676c`): run `48187635909` — `completed` / `success`, enforcing root/forge `native_deps.py` & `native/manifest.toml` byte parity (`test_native_deps.py`).
- **Wave B2-b — Shared `DynLib` / Manifest Upgrade & Four New Engines (`projects/forge@fe8d843..9cd4658`, root `Broadsword@19611a7` — local-only, unpushed):**
  - **Shared native infra (`projects/forge@fe8d843`, `1910fba`, `2789a94`, `9cd4658`; root `19611a7`):** Added cross-platform `core/foundation::dynlib::DynLib` and `NativeLib::{Occt, ProjGdal, UsdFixtures}`, fixed `NativeLocator::discover` to skip crate-local `[crate]` `broadsword.toml` manifests (`9cd4658`), deduplicated `platform/mediaio/src/ffmpeg_native.rs` onto `DynLib`, upgraded `scripts/native_deps.py` (`test_native_deps.py` `13/13`) for `.tar.zst`/`.conda` multi-component SHA-256 bundles + zero-GPL license allowlist, and staged all 7 bundles in `shared/native/` (`1.51 GB` across 7 packages, `status --strict` exit `0`, zero GPL). Updated `projects/forge/.github/workflows/ci.yml` (`2789a94`, unpushed) with Wave B2-b bridge builds (`build_bridge.py`) and 7 non-skip native suites.
  - **OpenColorIO `2.6.0-3` (`platform/color`, `eced01f`, `12/12` passed, `ocio_native` `6/6`):** Compiled `ocio_c_bridge.dll` (`90,624` B, `29` exports, exception-safe) via `llvm-mingw` `clang++.exe 23.1.7`. Verified ACES 2.0 configs (`57` / `25` color spaces), `.cube` `FileTransform`, `8.417e-7` max abs err vs analytical `f64` & `ociowrite.exe` (`ocioconvert.exe` unusable due to omitted `OpenEXR`/`glew32`/`libfreeglut` DLLs), and 4K RGBA32F throughput (`318.18 MPix/s` matrix; ACES 2.0 `2.32 MPix/s` 1T -> `13.90 MPix/s` 8T via `OcioStaticCpuProcessor`, `6.00x`, peak RSS `520.20 MiB`).
  - **OpenCASCADE `8.0.2` (`domains/cad/brep-kernel`, `d6b282d`, `35/35` passed, `occt_native` `4/4`):** Compiled `broadsword_occt.dll` (`126,976` B, linking 18 OCCT libs) via `vswhere` MSVC `14.52.37025`. Verified `cut`/`fuse`/`common`, fillets/chamfers, watertight `mesh_kernel::halfedge::Mesh` bridging (`euler=2` solids & `euler=0` genus-1 bracket), fail-closed malformed STEP / over-radius fillets, and `25.676 ms` AP214 STEP round-trip (`g_step_mutex` serializing `Interface_Static`).
  - **PROJ `9.9.0` + GDAL/OGR `3.13.3` (`domains/geo/gis-core`, `7d0a756`, `11/11` passed, `proj_gdal_native` `5/5`):** Dynamic `proj_9.dll` + `gdal.dll` wrappers (`!Send + !Sync` `ProjContext`, `OnceLock` init, north-up `DemGrid` bridge). Verified NYC-London geodesic delta `0.000012 m` vs `vincenty_distance_m`, PROJ 100k coords `1.457 Mcoords/s` 1T / `4.209 Mcoords/s` 4T, `1024x1024` Float32 `GDALWarp` `115.74 ms` (`9.06 MPix/s`), and 3-layer `.gpkg`/`.geojson` round-trips.
  - **OpenUSD (`core/scene`, `ead430f`, `57/57` passed, `openusd_bridge` `4/4`):** Evaluated and integrated pure-Rust `openusd 0.9.0` + `openusd-schemas 0.9.0` (`27` audited permissive crates, ZERO GPL/LGPL, `zip 9.9.0`) head-to-head against Pixar `pxr.Usd 26.11`. Exact parity on Pixar `Kitchen_set.usd` & `Kitchen_set_instanced.usd` (`2,742` prims, `1,788` meshes, `272,793` verts, `536,949` tris, `0` comp errors, `max_abs_diff = 5.116e-13`), multi-layer/variant/payload/`UsdSkel`/`UsdShade` scenes, and `0` issues across all 30 Pixar `UsdValidation` validators; honestly documented `~2.6x–4.2x` slower load+triangulate vs Pixar C++ (`495.62 ms` vs `187.79 ms`; `540.78 ms` vs `129.51 ms` instanced), `!Send`/`!Sync` `Stage`, and missing Hydra/MaterialX/`plugInfo.json`.
- **Phase C — Platform & Shell Integration (`projects/forge@b474600`, `6a787fb`, `359ee03`, `03a6572` — local-only, unpushed):**
  - **Undo & Eval Telemetry (`b474600`, `116/116` passed: `timeline` `44`, `nodegraph` `72`):** Unified `platform/timeline::edit::UndoStack` and `platform/nodegraph::history::History` onto `foundation::undo::History` (`cap=64` bounded FIFO verified) and added `EvalMetrics` (`nodes_evaluated`, `cache_hits`, `elapsed_us`; 8-node 64x64 procedural graph release `213 us` cold -> `4.18 us` warm -> `68.26 us` incremental at `cache_hit_ratio=0.625`).
  - **GPU Swapchain Presenter & UI Stack (`6a787fb`, merged `359ee03`, `03a6572` `Cargo.lock`):** Added `platform/gpu::SurfacePresenter` (`wgpu::Surface` Win32 HWND swapchain via `wgpu::rwh` + explicit `gdi-fallback`), and wired `text`, `vector2d`, `editor-shell`, and `window-input` into `host/desktop-studio`. Verified `127/127` on Vulkan (`NVIDIA GeForce RTX 4050 Laptop GPU`) and `28/28` on DX12 WARP (`Microsoft Basic Render Driver`) with `presenter_mode=wgpu-surface` (dev offscreen 1280x720 `--smoke-frames 18`: Vulkan `ui_composite_ms=22.827`, `frame_p50_ms=79.300`, `p95=109.246`, isolated RSS `415.12 MiB` / peak `653.52 MiB`; DX12 WARP `ui_composite_ms=26.682`, `frame_p50_ms=116.715`, `p95=174.688`, RSS `106.21 MiB` / peak `526.42 MiB`). Physical pen tablet (`1.1`/`2.2`) and physical audio loopback (`1.10`) remain open pending physical hardware.
- **Independent Verification (`projects/forge@03a6572`, root `Broadsword@19611a7` + docs):**
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (61 crates, 0 violations)`.
  - Python unit suites: `test_forge_merge.py` (`17/17`), `test_native_deps.py` (`13/13`), `test_check_ci_workflow.py` (`29/29`), `roadmap_status.py` (`71 nodes: 0 not started, 37 in progress, 34 done`).
  - `native_deps.py verify-manifest` (`7 packages`) & `status --strict` (`7 staged`, ZERO GPL): exit `0`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: exit `0` (`0` rustc/clippy warnings; 1 pre-existing Cargo manifest lint `unused dependency 'numerics'` at `domains\model\character-assets\Cargo.toml:10:1`).
  - `.\build\bin\broadsword.exe test forge`: exit `0` (`2221 passed, 0 failed, 3 ignored` [`write_stroke_golden`, `a_stopped_car_is_out_and_the_round_finishes`, `capture_pre_follow_fixtures`]; `cargo test --offline --locked --no-run` exit `0`).
  - DX12 WARP (`desktop-studio` `--offline --locked`): `28 passed, 0 failed, 0 ignored`.
  - `.\build\bin\broadsword.exe test broadsword`: exit `0` (`1012 passed, 0 failed; python: 40 script(s) ok (199.8 s)`).
  - Disk free space: `104.96 GB` (`>= 20 GB` floor). **Remote note:** Only Option 1 commits (`7056576` / `b307df5`) are pushed to GitHub; Wave B2-b and Phase C commits remain local pending explicit push approval.

## 2026-12-08 — Phase A CI Green, Phase B.1 Bedrock Deduplication (`644c130`), Native Option B2 Infra (`3f7a381`), & Wave B2-a Wrappers (`3a38f06`)
- **Phase A GitHub Actions CI Verified Green:**
  - `Ryvexuz/forge` (`5f45b70`): run `48135270353` — `completed` / `success` (`https://github.com/Ryvexuz/forge/actions/runs/48135270353`).
  - `Ryvexuz/Broadsword` (`609b79e`): run `48135220959` — `completed` / `success` (`https://github.com/Ryvexuz/Broadsword/actions/runs/48135220959`).
- **Phase B.1 Core Bedrock Deduplication (`projects/forge@7070518`, `f91432f`, `83ef5ff`, `644c130`):**
  - Extended `core/foundation` (`7070518`, strictly `std`-only, `42/42` passed, `0` clippy warnings) with exact-order `Vec3`/`DVec3`/`Quat`/`DQuat`/`Mat3`/`DMat3`/`RowMat3`/`DRowMat3`/`RowMat4`/`DAabb3`/`DBvh`/`DSe3`/`FlatAabbSpatialHash`/`FlatPointSpatialHash`/`point_candidate_pairs`/`aabb_bipartite_pairs`/`History` + `src/native.rs` (`NativeLib`, `NativeLocator` resolving relative paths from env overrides or `broadsword.toml`, rejecting traversal/drive/root escapes).
  - Migrated `core/mesh-kernel` & `core/scene` (`f91432f`, `143/143` passed) and `domains/render/render`, `domains/physics/crash-sim`, `domains/physics/soft-body`, `domains/cad/assemblies-drawings` (`83ef5ff`, `+272/-1064`, `1,163 passed, 2 pre-existing ignored, 0 failed`), preserving byte-identical `render` goldens and `crash-sim` default CSV determinism.
- **Native Option B2 Infrastructure & Test Harness Hygiene (root `e34262a`, `3f7a381`):**
  - Added `native/manifest.toml`, `scripts/native_deps.py` (`verify-manifest`, `fetch`, `status`), `scripts/test_native_deps.py` (`8/8` OK), relative `native_*` keys in `broadsword.toml`, and loader validation in `crates/broadsword/src/config.rs` (`every_key_in_the_real_toml_is_required_by_the_loader_and_used_by_code`).
  - Staged and SHA-256 verified under `shared/native/`: `ffmpeg-lgpl` (`9.1-15-gf808c539ae`, `LGPL-3.0-or-later`, `dynamic-lgpl`, `192.67 MB`, zero `--enable-gpl`), `clap` (`1.2.11`, `MIT`, `header-only`, `3.78 MB`), and `lldb-dap` (`23.1.7-llvm-mingw-20261202`, `Apache-2.0-with-LLVM-exception`, `tool-process`, `717.33 MB`). `opencolorio` (`native_ocio_dir = ""`) is deferred to Wave B2-b (upstream releases omit Windows x64 headers/libs and expose C++17 without a C ABI).
  - Fixed `scripts/test_slot_check.py:329` mock `st_mode` for Python 3.13 `pathlib.Path.is_symlink()`, initialized `state/tasks` (`test_dev_metrics` `15/15`), and removed stale `clients/test_codex_coder.py` from `broadsword.toml` `python_tests` (its fixture `templates/coder-prompt-codex.md` was deleted in `7cd1ef0`).
- **Wave B2-a `[wrap first]` Native Wrappers (`projects/forge@97d7737`, `085bdfd`, `0620cfb`, `3a38f06`):**
  - `domains/audio/audio-dsp` (`97d7737`, `18/18` passed + `load_plugin` example): verified Rust/C ABI layout against `<clap/clap.h>` `1.2.11`, fixed `ClapProcess.audio_outputs` mutability, added `clap.audio-ports`/`clap.params`/`clap.state`/event lists, and tested dynamic loading + DSP/state round-trip of a real C-compiled `.clap` DLL.
  - `platform/mediaio` (`085bdfd`, `27/27` passed): dynamically loaded LGPL `ffmpeg-lgpl-9.1` DLLs (`avutil=61.19.100`, `avcodec=63.24.100`, `avformat=63.16.100`, `swscale=10.5.100`, `swresample=7.6.100`) with hard `--enable-gpl`/GPL-encoder guard and verified bit-exact 6-frame `320x180` `ffv1` `.mkv` encode->mux->demux->decode `VideoFrame` round-trip.
  - `domains/dev/debugger-profiler` (`0620cfb`, `11/11` passed): implemented real `LldbDapClient` over Content-Length stdio framing to `lldb-dap.exe` (`LLVM version 23.1.7`) with bounded timeouts and RAII cleanup, verified E2E against a DWARF C fixture (breakpoint hit, `stackTrace`, `Locals` inspection, `continue` -> `exited`, `disconnect`).
- **Verified checks (integrated `projects/forge@3a38f06` + root `Broadsword@3f7a381`):**
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (61 crates, 0 violations)`.
  - `python -I scripts/test_forge_merge.py`: `17/17` passed.
  - `python -I scripts/test_native_deps.py`: `8/8` passed.
  - `python -I scripts/native_deps.py verify-manifest` & `status --strict`: exit `0` (`3 packages`).
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: exit `0` (`0` warnings).
  - `.\build\bin\broadsword.exe test forge`: exit `0` (`2187 passed, 0 failed, 3 ignored`).
  - `.\build\bin\broadsword.exe test broadsword`: exit `0` (`1012 passed, 0 failed`; Python `40 script(s) ok (200.6 s)`: `1003 passed, 1 skipped, 0 failed`).
  - Disk free space: `99.45 GB` free (`>= 20 GB` floor).
  - **Note before pushing Phase B commits (`3a38f06`):** `projects/forge/.github/workflows/ci.yml` will need `scripts/native_deps.py fetch all` + `native_*_dir` keys added to its staged `broadsword.toml`.

## 2026-12-08 — Character Checkpoint 32K/Blind Review (`79b732b`) & Broadsword 2.0 Phase A Architectural Reset (`d0f6ffc`)
- **Verified Character-Experiment Checkpoint (`projects/forge@79b732b`):**
  - Rebuilt release binaries and executed the full Iteration 3 pipeline across the 8 affected crates (`mesh-kernel`, `scene`, `rigging-tools`, `character-assets`, `texture-author`, `path-tracer`, `studio-render`, `soft-body`):
    - `soft_body_sim` (`evidence/character_physics_report.json`): `steps=80`, `dt=0.01`, `substeps=2`, `max_cloth_skin_penetration_m=0.0`, `max_cloth_layer_inversion_m=0.0`, `max_joint_limit_violation_rad=0.0`, `max_hair_skin_penetration_m=0.000191608` (panel 2), `max_vertex_speed=0.001143587` m/s, `deterministic_hash=af571032e588c016`.
    - Iteration 3 1080p re-render (`scratch/character_render/settled_1080p_iter3.png`: `1920x1080` RGB8, `--spp 24 --denoise --tonemap khronos --seed 1`, `645.52 s`), 32K turnaround (`scratch/character_render/settled_32k.png`: `32768x18432` RGB8, `2304` `512x512` tiles, `--spp 2 --denoise --tonemap khronos --seed 1`, `6572.73 s`), and `16 spp` `1024x1024` 1:1 `--crop` close-ups.
    - Independent blind side-by-side review (`evidence/character_blind_review.md`): `A=cand 13/70` (`settled_32k.png`) vs `B=ref 60/70` (`3d image test/32k.png`, kept untracked), documenting genuine procedural-vs-photorealistic gaps on a clean, tile-seamless render pipeline.
- **Broadsword 2.0 Phase A Architectural Reset (`projects/forge@d0f6ffc`, root ADR 0005 & roadmap audit):**
  - Adopted **ADR 0005** (`docs/adr/0005-four-layer-dag-and-wrap-first.md`, superseding ADR 0004) defining the 4-layer acyclic DAG (`core/*` `9` crates with zero-dependency `core/foundation` L0 bedrock, `platform/*` `10` crates, `domains/*/*` `40` crates across `12` domains, `host/*` `2` crates) and the **`[wrap first]`** policy (ADR 0003 Option B2) for mature C/C++ engines (FFmpeg C ABI, OpenColorIO, OpenCASCADE, PROJ/GDAL, CLAP/VST3, OpenUSD, LLDB/DAP).
  - Updated `scripts/forge_merge.py` (`classify_member`, `check_workspace_deps`, DFS cycle detection), `scripts/test_forge_merge.py` (`17/17`), and `crates/broadsword/src/deprule.rs` (`Rules::four_layer_dag`, `deprule` `21/21` passed).
  - Consolidated standalone sibling repos into `projects/forge` via history-preserving subtree merges (`b391a6f` `projects/foundation` -> `core/foundation`, `c3d31a1` `projects/render` -> `domains/render/render`, `3198ebe` `projects/crash-sim` -> `domains/physics/crash-sim`, `d0f6ffc` 4-layer DAG restructuring), leaving standalone `projects/{foundation,render,crash-sim}` intact and read-only on disk.
  - Audited `ROADMAP.md` and `docs/nodes/*.md`: updated moved `projects/forge/` paths, downgraded 20 false-green `done` nodes (`1.11`, `3.11`, `3.12`, `3.15`–`3.26`, `4.8`, `5.1`–`5.4`) to `in progress` (`34 done, 37 in progress, 0 not started`), closed the 2026-12-01 waiver on `0.6`/`1.5`/`1.8`, and retained `1.9` (`mediaio`) as `done` with its Phase B/D C-ABI upgrade tracked in `ROADMAP_V2.md`.
  - Published `ROADMAP_V2.md` (Phases A–F; flagship vertical slice selection deferred until after Phases A+B+C) and updated `AGENTS.md`.
- **Verified checks:**
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (61 crates, 0 violations)`.
  - `python -I scripts/test_forge_merge.py`: `17/17` passed.
  - `.\build\bin\broadsword.exe run broadsword -- cargo test --offline --locked -p broadsword --test deprule`: `21/21` passed.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: exited `0` (`0` warnings).
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline --locked --workspace`: exited `0` (`2161 passed, 0 failed, 3 ignored` across `501` suites).
  - `python -I scripts/roadmap_status.py`: `roadmap: ok, 71 nodes` (`0 not started, 37 in progress, 34 done`).
  - `python -I scripts/roadmap_status.py --plans`: `plans: 71 of 71 nodes have a plan`.
  - `python -I scripts/test_roadmap_status.py`: `25/25` passed.
  - `.\build\bin\broadsword.exe status`: `disk: 103.0 GB free of 447.5 GB (floor 20 GB) [ok]`.

## 2026-12-08 — End-to-End `.bs` Script Parity, `F6`/`F7`/`F8` Quicksave & `PKG GAME`, Authored Course, & `--analyze-latency` (`aaa121c`)
- **Verified Wave J additions (`projects/forge@aaa121c`):**
  - `studio-shell` (`groups/shell/studio-shell/src/script.rs`, `tests/script_parity.rs`): Added `set_audio_fx <clean|warm|lowpass>` and `query audio_fx` with strict `AudioMasterFx::parse` error handling.
  - `desktop-studio/session` (`groups/shell/desktop-studio/src/session.rs`): Added pure-`std` `LatencyCsvReport`, `analyze_latency_csv_text`, and `analyze_latency_csv_path` computing sample count, active-pen count, pressure bounds, `p50`/`p95`/`p99`/`max` latency in ms, and `p99 <= 16.67 ms` budget pass/fail with strict CSV schema validation.
  - `desktop-studio/UI & hotkeys` (`groups/shell/desktop-studio/src/win32_host.rs`, `src/modes_ui.rs`): Added Win32 `VK_F6` (`QuickSaveSession`), `VK_F7` (`QuickLoadSession`), and `VK_F8` (`PackagePortableGame`) hotkeys, plus non-overlapping `GEO_PKG_GAME_BTN` (`PKG GAME [F8]`) in the Geo panel.
  - `desktop-studio/script, course & CLI` (`groups/shell/desktop-studio/src/lib.rs`, `src/main.rs`, `tests/desktop_studio.rs`): Added `run_script_text` support for `set_biome`, `set_nodegraph`, `save_session`, `package_game`, `query biome`, and `query nodegraph`; added `populate_authored_demo_course` (8 entities: `1` spawn, `4` crystals, `2` patrol drones, `1` prop) into `export_portable_game_package`; added `--analyze-latency <csv>` CLI command exiting `0` on budget pass and `1` on over-budget or parse error.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p nodegraph -p studio-shell -p desktop-studio`: `desktop-studio` `23/23` (`1/1` unit + `22/22` integration `76.02s`), `nodegraph` `70/70`, `studio-shell` `26/26` (`4+2+20`) on Vulkan.
  - DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `23/23` (`1/1` + `22/22`, `144.15s`).
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: passed (`0` warnings).
  - Release `broadsword-studio.exe` (`6928384B`): `--export-deliverables scratch\verify-pack` exited `0`, `--package-game scratch\verify-pack\4.1-game-portable` exited `0` (`game_pkg_ok files=7 core_copies=0`, `assets/level.bslevel` `655B` with 8 entities), booting `scratch\verify-pack\4.1-game-portable\broadsword-studio.exe --level assets\level.bslevel --glb assets\hero_character.glb --session assets\session.bssession --play --smoke-frames 6` exited `0`, `--analyze-latency` exited `0` (`budget_16ms=true`) on passing CSV and `1` (`exceeded 16.670 ms budget`) on over-budget CSV, `--smoke-frames 18` exited `0`, `--smoke-frames 4 --corrupt-studio` exited `1`; updated `scratch\verify-pack\README.txt`.
  - `python -I scripts/roadmap_status.py`: `roadmap: ok, 71 nodes (0 not started, 17 in progress, 54 done)`.
  - `.\build\bin\broadsword.exe status`: `disk: 112.2 GB free of 447.5 GB (floor 20 GB) [ok]`.
  - GitHub Actions `Ryvexuz/forge` run `47971721720` (`aaa121c`): `completed` / `success` (`https://github.com/Ryvexuz/forge/actions/runs/47971721720`).

## 2026-12-08 — Portable Game Packager (`--package-game`), Interactive `nodegraph` Controls, Dev `SYM` Jump, & Audio Master DSP FX (`8041ff7`)
- **Verified Wave I additions (`projects/forge@8041ff7`):**
  - `studio-shell` (`groups/shell/studio-shell/src/interactive.rs`, `src/lib.rs`, `tests/studios.rs`): Added `AudioMasterFx` (`Clean`, `WarmDrive` soft-clip saturation, `LowPass` 900 Hz 1-pole IIR) wired into mono/stereo PCM16 step and WAV synthesis + `cycle_master_fx`, and `DevWorkspaceState::jump_next_symbol` cyclic Rust definition navigator (`pub`/`async`/`const`/`unsafe` `fn`/`struct`/`enum`/`trait`/`impl`).
  - `desktop-studio/session` (`groups/shell/desktop-studio/src/session.rs`): Extended `ProceduralTextureGraph` with `solid_luma`, `set_solid_luma`, `cycle_solid_luma`, and `redo_len`; extended `StudioSessionData` (`BSSESSION 1`) with backwards-compatible `audio_fx` and `nodegraph_solid`; added `GAME_PKG_HEADER` (`BSGAMEPKG 1`), `fnv1a64`, and `verify_portable_game_package` (enforcing relative paths, byte lengths, `fnv1a64` hashes, and `%~dp0` launchers with zero hardcoded drive letters).
  - `desktop-studio/UI & packager` (`groups/shell/desktop-studio/src/modes_ui.rs`, `src/viewport.rs`, `src/lib.rs`, `src/main.rs`): Added `IMG_NODE_SOLID_BTN` (`SLD`), `IMG_NODE_UNDO_BTN` (`N-UND`), `IMG_NODE_REDO_BTN` (`N-RED`), `DEV_SYM_NEXT_BTN` (`SYM`), `AUDIO_FX_BTN` (`FX:CLN`/`WRM`/`LPF`), `export_portable_game_package`, `run_smoke_session_with_options`, and `--package-game <dir>` CLI flag.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p nodegraph -p studio-shell -p desktop-studio`: `desktop-studio` `22/22` (`1/1` unit + `21/21` integration `50.38s`), `nodegraph` `70/70`, `studio-shell` `25/25` (`3+2+20`) on Vulkan.
  - DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `22/22` (`1/1` + `21/21`, `122.82s`).
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: passed (`0` warnings).
  - Release `broadsword-studio.exe` (`6897152B`): `--export-deliverables scratch\verify-pack` exited `0`, `--package-game scratch\verify-pack\4.1-game-portable` exited `0` (`game_pkg_ok files=7 core_copies=0`, `BSGAMEPKG 1` manifest verified), booting `scratch\verify-pack\4.1-game-portable\broadsword-studio.exe --level assets\level.bslevel --glb assets\hero_character.glb --session assets\session.bssession --play --smoke-frames 6` exited `0` (`frames=6 gpu=true core_copies=0`), `--smoke-frames 18` exited `0` (`distinct_hashes=18`), `--smoke-frames 4 --corrupt-studio` exited `1`; updated `scratch\verify-pack\README.txt`.
  - `python -I scripts/roadmap_status.py`: `roadmap: ok, 71 nodes (0 not started, 17 in progress, 54 done)`.
  - `.\build\bin\broadsword.exe status`: `disk: 112.3 GB free of 447.5 GB (floor 20 GB) [ok]`.
  - GitHub Actions `Ryvexuz/forge` run `47968240367` (`8041ff7`): `completed` / `success` (`https://github.com/Ryvexuz/forge/actions/runs/47968240367`).

## 2026-12-08 — Hosted `nodegraph` Texture Pipeline, `BSSESSION 1` Persistence, `--script` CLI, & `--log-latency` CSV (`5fef5d6`)
- **Verified Wave H additions (`projects/forge@fdefee6`, CI fix `@5fef5d6`):**
  - `desktop-studio` (`groups/shell/desktop-studio/Cargo.toml`, `src/session.rs`, `src/modes_ui.rs`, `src/viewport.rs`, `src/lib.rs`, `src/main.rs`, `tests/desktop_studio.rs`):
    - Hosted `groups/shell/nodegraph` (`ProceduralTextureGraph`: 4-node `image.gradient -> image.blur -> image.blend <- image.solid` with lazy `Evaluator` and `History` undo/redo) behind `IMG_PROC_GRAPH_BTN` (`"NODE+"`) and `apply_procedural_nodegraph_to_canvas` (auto-syncing to painted albedo + active 3D hero viewport).
    - Added unified cross-studio session persistence (`BSSESSION 1` in `StudioSessionData`) with `--session <path>` CLI load/save and hostile-input validation.
    - Added headless CLI batch script execution (`--script <path>` invoking `studio_shell::exec_script` via `run_studio_script_file`).
    - Added versioned Win32 input-to-present latency & stylus pressure CSV logging (`LatencyCsvLogger`, `--log-latency <csv>`).
  - `code-editor` (`groups/dev/code-editor/tests/lsp.rs`): Widened Windows PowerShell subprocess startup timeouts in `lsp_hostile_streams_and_versions` so loaded CI runners do not spuriously time out before PowerShell emits stdio/stderr.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p nodegraph -p studio-shell -p desktop-studio`: `desktop-studio` `21/21` (`1/1` unit + `20/20` integration `36.33s`), `nodegraph` `70/70` (`4+5+1+6+8+7+9+6+1+9+7+2+5`), `studio-shell` `24/24` (`3+2+19`) on Vulkan.
  - DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `21/21` (`89.61s`).
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline --locked --workspace`: passed across all 55 crates (`run: ok (445.3 s)`).
  - After `@5fef5d6` test timeout hardening: `code-editor` `13/13` (`2+2+1+5+1+1+1`), `cargo clippy --offline -p code-editor --all-targets -- -D warnings` (`0` warnings); workspace clippy `--workspace --all-targets -- -D warnings` passed (`0` warnings) on `@fdefee6`.
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - Release `broadsword-studio.exe` (`6859776B`) in `scratch\verify-pack\4.1-game\broadsword-studio.exe`: `--script` exited `0`, `--export-deliverables scratch\verify-pack` exited `0`, `--smoke-frames 18` exited `0`, `--smoke-frames 4 --corrupt-studio` exited `1`; updated `scratch\verify-pack\README.txt`.
  - `python -I scripts/roadmap_status.py`: `roadmap: ok, 71 nodes (0 not started, 17 in progress, 54 done)`.
  - `.\build\bin\broadsword.exe status`: `disk: 112.4 GB free of 447.5 GB (floor 20 GB) [ok]`.
  - GitHub Actions `Ryvexuz/forge` run `47964939359` (`5fef5d6`): `completed` / `success` (`https://github.com/Ryvexuz/forge/actions/runs/47964939359`).

## 2026-12-08 — Win32 `WM_POINTER` Stylus Pressure, Latency Telemetry, Stereo Playback/MP4, & Dev IDE Polish (`7f5ec10`)
- **Verified Wave G additions (`projects/forge@7f5ec10`):**
  - `studio-shell` (`groups/shell/studio-shell/src/interactive.rs`): Added `TexturePaintCanvas::paint_dab_with_pressure` (`0.05..=1.0` radius + opacity modulation with `paint_dab` delegating at `1.0`), `DevWorkspaceState::run_clippy_selected`, and `AudioPatternState::synthesize_step_stereo_pcm16`.
  - `desktop-studio/win32_host` (`groups/shell/desktop-studio/src/win32_host.rs`): Added `HostEvent::PenPressure`, Win32 `WM_POINTERDOWN`/`WM_POINTERUPDATE`/`WM_POINTERUP` (`GetPointerType` / `GetPointerPenInfo`, ABI-verified 64-bit `PointerInfo` 96B & `PointerPenInfo` 120B), and input-to-`StretchDIBits` latency tracking (`take_last_present_latency_ms`).
  - `desktop-studio` (`groups/shell/desktop-studio`): Wired `pen_pressure` into both `ImagePaintStart`/`ImagePaintDrag` and `apply_sculpt_brush`, upgraded interactive `WinmmAudioOut` playback to stereo (`22_050 Hz, 2 ch`) with `synthesize_pie_chime_stereo_pcm16`, upgraded `export_media_mp4` to mux stereo WAV into AAC stereo, added `DEV_RUN_CLIPPY_BTN` (`CLIP`) + syntax-tinted line-number gutter in `DevSelfHost`, and surfaced `PEN` + `LAT` telemetry in the Studio HUD.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p studio-shell -p desktop-studio -p game-runtime`: `studio-shell` `24/24` (`3/3` + `2/2` + `19/19`), `desktop-studio` `20/20` (`1/1` unit `pointer_pen_info_matches_win64_abi_size` + `19/19` integration `38.89s`), `game-runtime` `16/16` (`6/6` + `10/10`) on Vulkan.
  - DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `20/20` (`1/1` + `19/19`, `83.79s`).
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: passed (`0` warnings).
  - Release `broadsword-studio.exe` (`6578176B`) `--export-deliverables scratch\verify-pack` (`export_exit=0`): stereo `4.7-audio/track_01_master.wav` (`176428B`, `2 ch`, `16-bit`, `22050 Hz`, `44096 frames`), stereo `4.6-media/reel_master.mp4` (`163778B`, `ffprobe`: `codec_name=aac`, `channels=2`, `sample_rate=22050`); `--smoke-frames 18` exited `0`; `--smoke-frames 4 --corrupt-studio` exited `1`; updated `scratch\verify-pack\README.txt`.
  - `python -I scripts/roadmap_status.py`: `roadmap: ok, 71 nodes (0 not started, 17 in progress, 54 done)`.
  - `.\build\bin\broadsword.exe status`: `disk: 113.5 GB free of 447.5 GB (floor 20 GB) [ok]`.
  - GitHub Actions `Ryvexuz/forge` run `47957729568` (`7f5ec10`): `completed` / `success`.

## 2026-12-08 — Live Hosted 3-Track `timeline`, Biome Switcher, & Stereo PCM16 WAV (`d5a3c50`)
- **Verified Wave F additions (`projects/forge@d5a3c50`):**
  - `live-link` (`core/live-link/src/studio_bridges.rs`, `core/live-link/src/lib.rs`): Extracted shared `encode_pcm16_wav_with_channels` and added pure-`std` `encode_pcm16_stereo_wav_bytes` writing standard 44-byte RIFF/WAVE headers with 2-channel interleaved PCM16 (`block_align=4`, `byte_rate=sample_rate*4`, odd-sample alignment safety).
  - `studio-shell` (`groups/shell/studio-shell/src/interactive.rs`): Added `selected_track`, `stereo_export`, `select_next_track`, `toggle_stereo_export`, `track_name`, `render_step_stems`, `synthesize_step_stereo_into` (centered Kick/Bass, panned Snare/Lead), `synthesize_stereo_wav`, and `synthesize_stereo_wav_and_publish`.
  - `desktop-studio` (`groups/shell/desktop-studio`):
    - Mounted `timeline = { path = "../timeline" }` (`groups/shell/timeline`) cleanly inside `DesktopStudioApp` (`TimelineView` + `UndoStack`) with a 3-track studio sequence (`HeroAnim` animation keyframes + `Score` audio + `CameraReel` 30fps video), live `AnimationDriver` / `AudioDriver` / `VideoDriver` sampling driving `hero_anim_phase` + NLE readout, and `Ctrl+Z`/`Ctrl+Y` timeline undo/redo in `StudioId::Media`.
    - Added interactive Biome switcher (`M` key / `HostEvent::CycleBiome` / `GEO_BIOME_BTN`) cycling `Alpine -> Forest -> Volcanic`, re-tinting sculpted terrain geometry and re-propagating biome-matched `VoxelGiGrid` radiance to GPU VisBuffer with `BSLEVEL 1` round-trip persistence.
    - Added Audio track select (`TRK:...`), per-track gain `-`/`+` (`AUDIO_GAIN_DEC_BTN`/`INC_BTN`), and `STEREO`/`MONO` export toggle, plus stereo PCM16 `4.7-audio/track_01_master.wav` in `--export-deliverables`.
  - Root architecture docs (`docs/architecture/adaptive-geometry.md`): Appended Section 7 documenting `AG-9` GPU VisBuffer `albedo_tex` texture sampling (`@group(3) @binding(2)`, zero extra storage buffers), dynamic sun GI cycling, and Wave F biome/timeline hosting.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p live-link -p timeline -p studio-shell -p desktop-studio`: `live-link` `17/17` (`2/2` unit + `15/15` integration), `timeline` `36/36` (`4+2+4+5+3+5+2+2+7+2`), `studio-shell` `23/23` (`3+2+18`), `desktop-studio` `18/18` (`29.77s`) on Vulkan; `cargo test --offline -p studio-shell` re-run passed `23/23` after final `studios.rs` clippy lint tidy.
  - DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `18/18` (`92.37s`).
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: passed (`0` warnings).
  - Release `broadsword-studio.exe` (`6572032B`) `--export-deliverables scratch\verify-pack` (`export_exit=0`): stereo `4.7-audio/track_01_master.wav` (`176428B`, `2 ch`, `16-bit`, `22050 Hz`, `44096 frames`), `hero_character.glb` (`91244B`), `hero_albedo.png` (`16516B`), `filleted_bracket.nc` (`1682B`), `reel_master.mp4` (`155643B`); `--smoke-frames 18` exited `0`; `--smoke-frames 4 --corrupt-studio` exited `1`; updated `scratch\verify-pack\README.txt`.
  - `python -I scripts/roadmap_status.py`: `roadmap: ok, 71 nodes (0 not started, 17 in progress, 54 done)`.
  - `.\build\bin\broadsword.exe status`: `disk: 113.7 GB free of 447.5 GB (floor 20 GB) [ok]`.
  - GitHub Actions `Ryvexuz/forge` run `47954512467` (`d5a3c50`): `completed` / `success`.

## 2026-12-07 — GPU Live Albedo Texture, Sun GI Cycling, CAD G-Code, & Audio Track Mute (`04b5b1c`)
- **Verified GPU & Studio Wave E additions (`projects/forge@04b5b1c`):**
  - `live-link` (`core/live-link/src/studio_bridges.rs`, `core/live-link/src/lib.rs`): Shared `validate_parametric_part` and added pure-`std` `export_parametric_gcode` emitting 2.5D perimeter + pocket RS-274 CNC toolpaths (`G21`, `G90`, `M3 S12000`, `G1`/`G3`, `M5`, `M30`).
  - `gpu` (`groups/shell/gpu/shaders/visbuffer.wgsl`, `groups/shell/gpu/src/visbuffer.rs`): Added live RGBA8 `albedo_tex` (`@group(3) @binding(2)`, zero extra storage buffers — preserving the `8`-storage-buffer budget), bilinear `textureLoad`, `set_albedo_texture_rgba8` (256-byte row alignment padding), `clear_albedo_texture`, `set_sun_direction`, and `update_gi_grid`.
  - `studio-shell` & `desktop-studio`: Added `CadStudioState::export_gcode_and_publish`, `AudioPatternState` per-track `track_muted`/`track_gain`, `CAD_EXPORT_GCODE_BTN` (`GCODE`), `audio_track_mute_rect` mute toggles, `HostEvent::CycleSunAngle` (`L` key) re-propagating `VoxelGiGrid` bounce irradiance, `sync_paint_albedo_to_gpu`, and `4.5-cad/filleted_bracket.nc` in `--export-deliverables`.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p live-link -p gpu -p studio-shell -p desktop-studio`: `live-link` `16/16` (`2/2` unit + `14/14` integration), `gpu` `15/15` (`7.05s`), `studio-shell` `22/22` (`3/3` + `2/2` + `17/17`), `desktop-studio` `17/17` (`24.81s`) on Vulkan.
  - Post-fix DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `17/17` (`68.36s`), plus pre-clippy-tidy DX12 WARP `gpu` `15/15` (`22.71s`).
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: passed (`0` warnings).
  - Release `broadsword-studio.exe --export-deliverables scratch\verify-pack`: `glb=91244B png=16516B step=8499B stl=29284B nc=1682B wav=88236B edl=549B mp4=150482B gbr=769B drl=88B svg=135486B core_copies=0` (`filleted_bracket.nc` `G21`/`M30`, `glb` v2 with `baseColorTexture`, and PNG verified via Python); `broadsword-studio.exe --smoke-frames 18`: `ok frames=18 studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`; updated `scratch\verify-pack\README.txt`.
  - GitHub Actions `Ryvexuz/forge` run `47950551456` (`04b5b1c`): `completed` / `success`.

## 2026-12-07 — Textured GLB Round-Trip, Live Paint-to-3D Hero Rig/Anim, `--glb` Import, & Dev Undo/Error-Jump (`491a921`)
- **Verified pure-`std` GLB texture/import pipeline & Studio workflows (`projects/forge@491a921`):**
  - `live-link` (`core/live-link/src/studio_bridges.rs`, `core/live-link/src/lib.rs`): Added `GlbMeshData`, `export_glb_textured_bytes` (binary glTF 2.0 `.glb` with `TEXCOORD_0` and embedded PNG `baseColorTexture` in `BIN`), and `import_glb_mesh_bytes` (pure-`std` JSON + GLB parser supporting `POSITION`, `NORMAL`, `COLOR_0`, and `u32`/`u16` `indices`).
  - `studio-shell` & `desktop-studio`: Added `TexturePaintCanvas::sample_rgb_f32`, `DevWorkspaceState` edit undo/redo (`edit_undo_stack`/`edit_redo_stack`, `Ctrl+Z`/`Ctrl+Y`), `parse_rustc_error_location` + `jump_to_first_error` (`DEV_JMP_ERR_BTN` `"JMP"`, `Ctrl+J`), `IMG_VIEW_HERO_BTN` (`"APPLY -> 3D"`) updating `build_dcc_hero_mesh` live from painted canvas strokes, articulated hero walk animation toggle (`ToggleHeroAnim`, `N` key), `load_glb_from_path` + `--glb <path>` CLI flag, and ordered `--export-deliverables` so `4.3-dcc/hero_character.glb` embeds the real `4.4-image/hero_albedo.png`.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p live-link -p studio-shell -p desktop-studio`: `live-link` `15/15` (`2/2` unit + `13/13` integration), `studio-shell` `21/21` (`3/3` + `2/2` + `16/16`), `desktop-studio` `16/16` (`20.16s`) on Vulkan.
  - Post-fix DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `16/16` (`64.00s`).
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: passed (`0` warnings).
  - Release `broadsword-studio.exe --export-deliverables scratch\verify-pack`: `glb=91244B png=16516B step=8499B stl=29284B wav=88236B edl=549B mp4=150482B gbr=769B drl=88B svg=135486B core_copies=0` (`glb` v2 with `baseColorTexture` + `image/png` verified via Python); `broadsword-studio.exe --smoke-frames 18`: `ok frames=18 studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`; updated `scratch\verify-pack\README.txt`.
  - GitHub Actions `Ryvexuz/forge` run `47945391111` (`491a921`): `completed` / `success`.

## 2026-12-07 — Pure-Std PNG/GLB Exporters, Paint Eraser, 2D Dev Editor, & Studio `--play` PIE Audio (`3386ffd`)
- **Verified pure-`std` exporters & DCC/Image bridges (`projects/forge@3386ffd`):**
  - `live-link` (`core/live-link/src/studio_bridges.rs`): Added pure-`std` zero-external-dep `export_rgba_png_bytes` (IEEE CRC-32, stored DEFLATE zlib blocks, Adler-32) and `export_glb_bytes` (binary glTF 2.0 `.glb` with `POSITION`, `NORMAL`, `COLOR_0`, `INDICES`, PBR material, 4-byte padded `JSON` + `BIN\0` chunks).
  - `studio-shell` & `desktop-studio`: Added `TexturePaintCanvas` eraser toggle, brush radius adjustment, and PNG publish (`IMG_ERASER_BTN`, `IMG_RAD_DEC_BTN`, `IMG_RAD_INC_BTN`, `IMG_EXPORT_PNG_BTN`), 2D `DevWorkspaceState` cursor (`Left`/`Right`/`Home`/`End`, mid-line insert/backspace/newline split, case-insensitive wrap search `Ctrl+F`, visible `|` caret + `LN:COL` status), stylized `export_dcc_hero_glb`, PIE crystal/victory chimes (`pie_audio_trigger` + `synthesize_pie_chime_pcm16`), `--play` CLI auto-PIE mode in `broadsword-studio`, and extended `--export-deliverables` to output `4.3-dcc/hero_character.glb` and `4.4-image/hero_albedo.png`.
- **Verified checks:**
  - `.\build\bin\broadsword.exe run forge -- cargo test --offline -p live-link -p studio-shell -p desktop-studio`: `live-link` `14/14` (`2/2` unit + `12/12` integration), `studio-shell` `20/20` (`3/3` + `2/2` + `15/15`), `desktop-studio` `15/15` (`20.95s`) on Vulkan.
  - DX12 WARP (`WGPU_BACKEND=dx12`, `WGPU_ADAPTER_NAME=Microsoft`): `desktop-studio` `15/15` (`61.85s`).
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (55 crates, 0 violations)`.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: passed (`0` warnings).
  - Release `broadsword-studio.exe --export-deliverables scratch\verify-pack`: `glb=47528B png=16516B step=8499B stl=29284B wav=88236B edl=549B mp4=150482B gbr=769B drl=88B svg=135486B core_copies=0` with verified `b'glTF'` v2 (`47528B`) and `b'\x89PNG\r\n\x1a\n'` (`16516B`) headers; `broadsword-studio.exe --smoke-frames 18`: `ok frames=18 studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`; updated `scratch\verify-pack\README.txt`.
  - GitHub Actions `Ryvexuz/forge` run `47941485752` (`3386ffd`): `completed` / `success`.

## 2026-12-07 — Studio STL/SVG/MP4 Exporters, Dev Log Scroll, 3-Stage Campaign Game, & Green Forge CI (`7ad62d7`)

- **`Ryvexuz/forge` CI Green (`7ad62d7`):** **success** — [`47937438962`](https://github.com/Ryvexuz/forge/actions/runs/47937438962) (`build-test` completed `success` on `windows-latest` across all 55 crates, including FFmpeg MP4 mux test).
- **Studio Deliverable Exporters & Dev IDE Scroll (`projects/forge@8c5cd68`, `core/live-link`, `studio-shell`, `desktop-studio`):**
  - `core/live-link` (`13/13`): added pure-`std` `export_binary_stl_bytes` (`84 + 50 * tris` LE binary STL) and `export_dem_contour_svg` (print-ready `800×600` marching-squares topographic contour sheet).
  - `studio-shell` (`18/18`): added `GeoStudioState::export_contour_svg_and_publish`, `CadStudioState::last_stl_bytes`, `MediaStudioState::last_mp4_bytes`, and `DevWorkspaceState` `32,768`-line cap + `show_output`/`output_scroll`/`page_cursor` (`PgUp`/`PgDn`).
  - `desktop-studio` (`14/14` on Vulkan RTX 4050 & `14/14` on DX12 WARP `54.52s`): added `EXPORT STL`, `EXPORT CONTOUR MAP (.SVG)`, `MP4` (`ffmpeg` raw BGRA + synthesized WAV -> `libx264`/`aac`), `LOG`/`SRC` build output viewer, and `--export-deliverables <dir>`.
- **3-Stage Campaign Playable Game (`projects/forge@7ad62d7`, `groups/game/game-runtime`, `16/16`):**
  - Added `builtin_campaign_levels()` spanning 3 DEM-driven stages (`alpine_arena` Alpine, `redwood_canopy` Forest, `volcanic_caldera` Volcanic), `from_campaign`, `advance_campaign_level` (`N` key), stage HUD card/legend, and `--campaign` + default 3-stage campaign launch in `broadsword-game.exe`.
- **Workspace Gates & Staged Verify-Pack (`scratch/verify-pack/`):**
  - `python -I scripts/forge_merge.py check-deps` (`55 crates, 0 violations`), workspace `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings), `python -I scripts/roadmap_status.py` (`71 nodes: 0 not started, 17 in progress, 54 done`), and `broadsword.exe status`.
  - Generated & verified `scratch/verify-pack/` deliverables (`step=8499B`, `stl=29284B`, `wav=88236B`, `edl=549B`, `mp4=150800B`, `gbr=769B`, `drl=88B`, `svg=135486B`, `core_copies=0`), confirmed `ffprobe` streams on `4.6-media/reel_master.mp4` (`h264 1280x720` + `aac 22050Hz`), and passed release smoke checks (`broadsword-studio.exe --smoke-frames 18`: `studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`; `broadsword-game.exe --campaign --smoke-frames 90`: `score=2/4 dist_moved=26.16 adaptive_tris=5526 drones_moved=2 window=win32`).

## 2026-12-07 — Live Win32 `winmm` Audio, All 9 Interactive Studio Tabs, Self-Hosting Dev Editor, & Green Forge CI (`b59a7e7`)

- **`Ryvexuz/forge` CI Green (`b59a7e7`):** **success** — [`47932936697`](https://github.com/Ryvexuz/forge/actions/runs/47932936697) (`build-test` completed `success` on `windows-latest` across all 55 crates).
- **Zero-DLL Win32 `winmm` Live Audio (`projects/forge@3b6a669`, `core/live-link`, `game-runtime`, `desktop-studio`):**
  - Added pure-`std` `WinmmAudioOut` (`core/live-link/src/audio_out.rs`, 4-slot heap-stable `waveOut` PCM16 streaming backend with headless CI fallback; `live-link` `12/12`: 2 unit + 10 integration tests).
  - Wired `WinmmAudioOut` stereo `mix_pcm16_block(44_100, 735)` + `M` mute toggle (`SFX:ON` / `SFX:MUTE` HUD indicator) into `broadsword-game` interactive mode (`game-runtime` `15/15`), and live mono step synthesis (`AudioPatternState::synthesize_step_pcm16`) into `broadsword-studio` interactive mode.
- **Self-Hosting Dev Editor & All 9/9 Interactive Studio Panels (`projects/forge@b59a7e7`, `studio-shell`, `desktop-studio`):**
  - Added CMX3600 EDL (`export_edl_text`), RS-274X Gerber (`export_pcb_gerber_rs274x`), and Excellon drill (`export_pcb_excellon_drl`) bridges in `core/live-link/src/studio_bridges.rs`.
  - Upgraded `DevWorkspaceState` (`studio-shell` `16/16`) with in-place source editing (`edit_lines`, cursor navigation, `WM_CHAR` / `text_capture`, path-traversal-guarded `save_current_file`, `run_test_selected`) and added `MediaStudioState` (timeline scrub/trim/split/gain + EDL export), `EdaStudioState` (2-layer trace router + DRC clearance check + Gerber/Excellon export), and `SimStudioState` (beam/truss FEM solver + deflection curve + `AssetDb` publish).
  - Wired `has_interactive_panel` + `modes_ui.rs` across all non-3D Studio tabs alongside the 3D Adaptive Sculpt/Level/PIE viewport (`desktop-studio` `13/13` on Vulkan RTX 4050 `21.09s` and `13/13` on DX12 WARP `66.63s`).
- **Docs, Gates & Verify-Pack:**
  - Updated [docs/architecture/adaptive-geometry.md](docs/architecture/adaptive-geometry.md) with Section 6 covering `AG-8` (`11,232,968` instanced tris @ `7.287 ms` p95) and unified 9-tab Studio + audio pipeline.
  - Verified `python -I scripts/forge_merge.py check-deps` (`55 crates, 0 violations`), workspace `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings), staged `scratch/verify-pack/4.1-game/` release smoke runs (`broadsword-studio.exe --smoke-frames 18`: `studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`; `broadsword-game.exe --level alpine_arena.bslevel --smoke-frames 90`: `score=2/4 dist_moved=26.54 adaptive_tris=4444 drones_moved=2 window=win32`), `python -I scripts/roadmap_status.py` (`71 nodes: 0 not started, 17 in progress, 54 done`), and `broadsword.exe status` (`111.4 GB free`).

## 2026-12-07 — Adaptive Geometry `AG-8` 10M-Tri Instancing, Multi-Mode Interactive Studios, Game Polish, & Green Forge CI (`1bd3c6e`)

- **`Ryvexuz/forge` CI Green (`1bd3c6e`):** **success** — [`47809103715`](https://github.com/Ryvexuz/forge/actions/runs/47809103715) (`build-test` completed `success` on `windows-latest` across all 55 crates).
- **Adaptive Geometry `AG-8` Instanced Multi-Mesh DAG Scenes & 10M-Tri Scaling (`projects/forge@119500f`, `projects/forge@7f56429`):**
  - `core/adaptive-geom`: added `ParametricSolidKind` (`FilletedBracket`, `FlangedPlate`, `ChamferedBlock`), `BiomePropKind` (`AlpinePine`, `RedwoodTrunkCanopy`, `BasaltPillar`), `SourceMesh::parametric_solid`/`biome_prop` with scale-relative manifold tolerances, and zero-duplication `DagScene`/`DagInstance` (`13/13` tests).
  - `groups/render/adaptive-render`: added `GpuInstance` (`176B`), `upload_instanced_scene`, `render_instanced_two_pass`, `<= 8` storage-buffer pipeline layouts, `WGPU_BACKEND`/`WGPU_ADAPTER_NAME` DX12 WARP support, and `visbuffer_bench --instanced-10m` (`12/12` on Vulkan & DX12 WARP; `visbuffer_bench_instanced`: `unique_tris=127280 instanced_tris=11232968 instances=849 active_tris=3930975 p95_ms=7.287` on Vulkan RTX 4050; negative control `--budget-p95-ms 0.001` exits `1`).
- **`groups/shell/gpu::visbuffer` `AG-7` + `AG-8` Port (`projects/forge@753b5ed`):**
  - Ported `AG-7` zero-readback two-pass HZB & GPU DAG cut (`cull_hiz.wgsl`, `dag_cut.wgsl`, `dag_compact.wgsl`), `AG-8` instanced `DagScene` support (`upload_instanced_scene`, `render_instanced_two_pass`), `dag_meta_buf` dirty-cluster refit + Hi-Z invalidation, and 7-shader validation (`14/14` on Vulkan & DX12 WARP).
- **Multi-Mode Studio Interactive Depth & Game Editor/Runtime Polish (`projects/forge@535edda`, `projects/forge@3025618`, `projects/forge@1bd3c6e`):**
  - `core/live-link` (`9/9`) & `groups/shell/studio-shell` (`12/12`): added backward-compatible `LevelBiome`, `studio_bridges` (STEP AP214, ESRI ASCII DEM, PCM16 WAV), and zero-copy `StudioInteractiveState` across CAD, Geo, Image (`64x64` paint canvas + `AssetDb` invalidation), Dev (crate/file browser), and Audio (16x4 pattern sequencer + WAV publish).
  - `groups/game/game-editor` (`7/7`) & `groups/game/game-runtime` (`14/14`): added `GameAudioEngine` interleaved stereo PCM16 spatial audio, solid `PropObstacle` cylinder collision + `NavGrid` blocking, steep-slope slide resistance, `BiomeTheme`, combo/stamina/VFX/HUD polish, and `SceneEditor` brush & sculpt Undo/Redo.
  - `groups/shell/desktop-studio` (`13/13` on Vulkan & DX12 WARP): modularized `sculpt.rs` & `modes_ui.rs`, wired `AG-7/8` two-pass GPU VisBuffer, `.obj` & parametric CAD VisBuffer import with `VisBufferSceneSource` sculpt safety guard, brush radius/strength + coalesced `EditOp` Undo/Redo, and interactive panels across all 5 additional Studio tabs (`core_copies=0`).
- **Workspace & Verify-Pack Gates:**
  - `python -I scripts/forge_merge.py check-deps` (`55 crates, 0 violations`), `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings), `cargo test --locked --workspace` (`921 passed, 0 failed, 1 ignored` across 338 suites), DX12 WARP (`39 passed, 0 failed` across `adaptive-render`, `gpu`, `desktop-studio`), and staged `scratch/verify-pack/4.1-game/` smoke runs (`broadsword-studio.exe --smoke-frames 18`: `core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`; `broadsword-game.exe --level alpine_arena.bslevel --smoke-frames 30`: `score=1/4 dist_moved=8.46 adaptive_tris=5544 drones_moved=2 window=win32`; `dem_ridge.bslevel`: `score=1/4 dist_moved=8.18 adaptive_tris=5361 drones_moved=2 window=win32`).

## 2026-12-07 — Adaptive Geometry `AG-7` Zero-Readback GPU Pipeline, DEM/OBJ World Ingestion, & Green Forge CI (`b0b842e`)

- **`Ryvexuz/forge` CI Green (`b0b842e`):** **success** — [`47794318646`](https://github.com/Ryvexuz/forge/actions/runs/47794318646) (`build-test` completed `success` on `windows-latest`, covering all 55 crates).
- **Adaptive Geometry `AG-7` Zero-Readback GPU Indirect Compaction & Two-Pass HZB Disocclusion (`projects/forge@bbf8256`, `groups/render/adaptive-render`):**
  - Added atomic indirect compaction + two-pass HZB disocclusion (`shaders/dag_compact.wgsl`, indirect Pass 1/Pass 2 raster entry points in `shaders/visbuffer.wgsl`, `AdaptiveVisRenderer::render_gpu_driven_two_pass`) executing full cut + cull + Pass 1 + mid-frame Hi-Z + Pass 2 + Final Hi-Z + Visibility Buffer shading inside one `CommandEncoder` submission with zero intermediate CPU readbacks.
  - Verified `adaptive-render` `8/8` passed on Vulkan RTX 4050 (`7.05s`) and DX12 WARP (`5.67s`), including pixel-exact same-frame disocclusion parity (`gpu_driven_two_pass_recovers_disoccluded_geometry_same_frame`); `visbuffer_bench` on `2,065,536` source tris @ `1280×720`: `p95_ms=6.399`, `hiz_build_ms=0.843`, `gpu_cut_ms=0.738`, `gpu_driven_ms=3.542`, `hiz_cull=vis:10321/frustum:30/occ:934`. See [docs/architecture/adaptive-geometry.md](docs/architecture/adaptive-geometry.md).
- **Real DEM / OBJ World Pipeline & Live Hot-Reload (`projects/forge@462bdb2`, `projects/forge@b0b842e`):**
  - Added `SourceMesh::from_heightfield`, `SourceMesh::from_obj_str`/`from_obj_path` (`core/adaptive-geom`, `8/8`), `DemGrid::to_ascii_grid` (`gis-core`, `6/6`), `TerrainHeightfield` + `PlayableLevel::from_esri_ascii_dem` (`core/live-link`, `5/5`), `PlayableGame::reload_level` + mtime `--level` hot-reload (`game-runtime`, `5/5` + `5/5`), and `broadsword-studio` `Shift+Drag` entity move + `--level <path>` (`desktop-studio`, `10/10` on Vulkan `16.34s` & DX12 WARP `16.76s`).
- **Verify-Pack & Workspace Gates:**
  - Updated release EXEs + `dem_ridge.bslevel` in `scratch/verify-pack/4.1-game/` (`alpine_arena.bslevel`: `score=1/4 dist_moved=8.46 adaptive_tris=5712 drones_moved=2 window=win32`; `dem_ridge.bslevel`: `score=1/4 dist_moved=8.18 adaptive_tris=5361 drones_moved=2 window=win32`; `broadsword-studio.exe --smoke-frames 18`: `studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`).
  - Passed `python -I scripts/forge_merge.py check-deps` (`55 crates, 0 violations`) and `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings).

## 2026-12-07 — Adaptive Geometry `AG-6` GPU DAG Cut, Interactive Studio Level Editor + PIE, & Green Forge CI (`f17c561`)

- **`Ryvexuz/forge` CI Green (`f17c561`):** **success** — [`47787839830`](https://github.com/Ryvexuz/forge/actions/runs/47787839830) (`build-test` completed `success` on `windows-latest`, covering all 55 crates).
- **Adaptive Geometry `AG-6` Parallel GPU Cluster DAG Cut (`projects/forge@55e1988`, `projects/forge@f17c561`, `groups/render/adaptive-render`):**
  - Added lock-free parallel GPU `select_dag_cut` compute kernel (`shaders/dag_cut.wgsl`), `AdaptiveVisRenderer::gpu_select_cut`, and `AdaptiveVisRenderer::render_gpu_driven` matching CPU `ClusterDag::select_cut` error projection, cone backface culling, frustum culling, HW/SW/Voxel routing, and previous-frame Hi-Z occlusion.
  - Verified `adaptive-render` `7/7` tests passed on both Vulkan RTX 4050 (`3.64s`) and DX12 WARP (`3.54s`), and `visbuffer_bench` on `2,065,536` source tris @ `1280×720`: `p95_ms=6.072`, `hiz_build_ms=1.003`, `gpu_cut_ms=0.897`, `hiz_cull=vis:10321/frustum:30/occ:934`.
- **Interactive Level & World Authoring Studio + Playtest/PIE (`projects/forge@286815c`, `groups/shell/desktop-studio`):**
  - Added 3D projected viewport gizmos for placed entities/selection/PIE player, screen-space click picking (`Orbit`), entity `Delete`/`Ctrl+Z`/`Ctrl+Y` Undo/Redo, `Ctrl+S`/`Ctrl+O` `.bslevel` save/load (`load_level_from_path` replaying terrain sculpt stamps and re-uploading GPU scenes), and isolated in-studio Playtest/PIE (`P` + `W/A/D/X`) that collects crystals without mutating authored entities or terrain stamps.
  - Verified `desktop-studio` `9/9` tests passed on both Vulkan RTX 4050 (`17.19s`) and DX12 WARP (`14.87s`).
- **Verify-Pack Refresh & Workspace Gates:**
  - Rebuilt release `broadsword-studio.exe` & `broadsword-game.exe` into `scratch/verify-pack/4.1-game/` and verified smoke runs (`broadsword-game.exe --level alpine_arena.bslevel --smoke-frames 30`: `score=1/4 dist_moved=8.46 adaptive_tris=5712 drones_moved=2 window=win32`; `broadsword-studio.exe --smoke-frames 18`: `studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`).
  - Verified `python -I scripts/forge_merge.py check-deps` (`55 crates, 0 violations`) and `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings).

## 2026-12-07 — 4/4 Green CI, Adaptive Geometry `AG-5` GPU Hi-Z, `BSLEVEL` Bridge, & External Verification Pack

- **All 4 GitHub Actions Pipelines Green:**
  - `Ryvexuz/forge` (`2b08a14`): **success** — [`47779092906`](https://github.com/Ryvexuz/forge/actions/runs/47779092906) (full 55-crate build & test passed on `windows-latest` after `adb1339` layout/config fix and `9a0fa81` `CARGO_PROFILE_DEV_OPT_LEVEL=2` / `rigid-body` dev-opt fix).
  - `Ryvexuz/Broadsword` (`f6fa3a5`): **success** — [`47770761213`](https://github.com/Ryvexuz/Broadsword/actions/runs/47770761213).
  - `Ryvexuz/Broadsword` (`render-ci`, `527c92c`): **success** — [`47762249702`](https://github.com/Ryvexuz/Broadsword/actions/runs/47762249702).
  - `Ryvexuz/crash-sim` (`1f5fc8a`): **success** — [`46800190397`](https://github.com/Ryvexuz/crash-sim/actions/runs/46800190397).
- **Adaptive Geometry `AG-5` (`projects/forge@81e8073`, `groups/render/adaptive-render`):**
  - Fixed `sign_flip` polarity in `shaders/visbuffer.wgsl` and added GPU compute Frustum + conservative min-depth Hi-Z Pyramid (`shaders/cull_hiz.wgsl`: `hiz_build_mip0`, `hiz_downsample`, `cull_clusters`, `render_hiz_occluded`).
  - Verified `5/5` tests on both Vulkan RTX 4050 (`3.59s`) and DX12 WARP (`2.62s`), including pixel-exact Hi-Z occluded equality; `visbuffer_bench` on `2,065,536` source tris @ `1280×720`: `p95_ms=6.188`, `hiz_build_ms=0.778`, `hiz_cull=vis:10321/frustum:30/occ:934`.
- **`BSLEVEL 1` Studio ↔ Game Editor ↔ Game Runtime Bridge (`projects/forge@2b08a14`):**
  - Added `core/live-link::level` (`PlayableLevel`, `LevelEntity`, `SculptStamp`), `SceneEditor::export_playable_level`/`import_playable_level`, `broadsword-game --level <path>` with terrain stamp application & fail-closed validation, and `broadsword-studio` `B` tool cycling + `F5` export/launch (`26/26` crate tests passed).
- **External Verification Pack (`scratch/verify-pack/`):** staged `3.10-cad/filleted_box.step`, `3.13-cam/part_25d.nc`, `3.14-eda/{top_copper.gbr,bottom_copper.gbr,drill.drl}`, and `4.1-game/{broadsword-game.exe,broadsword-studio.exe,alpine_arena.bslevel}` (verified `broadsword-game.exe --level alpine_arena.bslevel --smoke-frames 30`: `score=1/4 dist_moved=8.46 adaptive_tris=5712 drones_moved=2 window=win32`; `--level README.txt` exits `1`).

## 2026-12-07 — `audio-dsp` CI Fix, Studio GPU VisBuffer + Live Sculpt, & Playable `broadsword-game`

- **`audio-dsp` + `forge` CI (`projects/forge@7b0fae7`):** updated `resolve_plugin_by_name` (`src/plugin.rs`) with `current_exe()` target-dir inference when `CARGO_TARGET_DIR` is unset (verified `plugin` test `2/2` with `CARGO_TARGET_DIR` removed from env) and updated `projects/forge/.github/workflows/ci.yml` to export `CARGO_TARGET_DIR` + run `--all-targets` in `Build`.
- **Studio GPU VisBuffer + Live Interactive Sculpting (`groups/shell/gpu` + `groups/shell/desktop-studio`):**
  - Implemented `gpu::visbuffer` (`GpuVisBufferRenderer`, `VisDebugMode`, `shaders/visbuffer.wgsl`) with WARP fallback and partial `update_dirty_clusters` GPU uploads (`11/11` `gpu` tests passed).
  - Integrated `MutableClusterGrid` (`128×128` terrain = `32,768` tris, `32×32` chunks), `GpuVisBufferRenderer` (`U` toggle), live sculpt brush (`S` + drag/click), and `VoxelGiGrid` into `broadsword-studio` (`6/6` tests passed; `--smoke-frames 18`: `broadsword_studio: ok frames=18 studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=32768 far_voxels=882 sculpt_refits=1 gpu=true window=win32`; `--corrupt-studio` exits `1`).
- **Playable `broadsword-game` (`groups/game/game-runtime`):** built standalone zero-DLL Win32 game binary combining `GameRuntime` ECS (`60 Hz`), `NavGrid` A* patrol drones, `AssetDb` tracking, and `ClusterDag` + `VoxelGiGrid` terrain/canopy (`8/8` tests passed; `--smoke-frames 30`: `broadsword_game: ok frames=30 score=1/8 dist_moved=8.46 adaptive_tris=5328 drones_moved=4 window=win32`; `--corrupt-sim` exits `1`).
- **Workspace Gates:** `check-deps` (`55 crates, 0 violations`), workspace `clippy --all-targets -- -D warnings` (`0` warnings), `roadmap_status.py` (`71 nodes: 0 not started, 17 in progress, 54 done`).

## 2026-12-06 — Adaptive Geometry Stack (`core/adaptive-geom`, `adaptive-render`, `desktop-studio`) Integrated

- **`core/adaptive-geom` (`projects/forge@78207b9`):** `std`-only crate with 16-bit cluster quantization, `<=128`-tri clusterizer, boundary-locked bottom-up `ClusterDag`, `4×4×4` anisotropic `VoxelBrickLod`, `VoxelGiGrid` multi-bounce clipmap, and `32×32` `MutableClusterGrid` (`7/7` tests; `adaptive_bench`: `source_tris=262144 near_tris=113910 mid_sw_tris=130740 far_voxels=396 gi_avg=0.0355 refit_us=55.2 full_rebuild_ms=1068.95`, `--inject-fault` exits `1`).
- **`groups/render/adaptive-render` (`projects/forge@96aaf41`):** `wgpu` compute Visibility Buffer (`shaders/visbuffer.wgsl`) with `atomicMax` rasterization, `4×4×4` voxel traversal, and single-pass `VoxelGiGrid` shading (`3/3` tests; `visbuffer_bench` @ `1280×720`: `source_tris=2065536 active_tris=1054084 voxel_bricks=3338 p95_ms=6.271` on Vulkan RTX 4050, `--budget-p95-ms 0.001` exits `1`).
- **`groups/shell/desktop-studio` (`projects/forge@02086b1`):** Live interactive `ClusterDag` + `VoxelBrickLod` + `VoxelGiGrid` viewport inside `broadsword-studio` (`G` toggle, `V` viz cycle, `+`/`-`/wheel zoom, `5/5` tests, `--smoke-frames 18` -> `studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=8192 far_voxels=56`).
- **Workspace Gate & Roadmap:** `python -I scripts/forge_merge.py check-deps` (`55 crates, 0 violations`), `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings), `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes` — `54 done, 17 in progress`), pushed `projects/forge` `02086b1` + root `Broadsword`. See [docs/architecture/adaptive-geometry.md](docs/architecture/adaptive-geometry.md).

## 2026-12-06 — Node `2.5` GPU PBR Done & `broadsword-studio` Interactive Desktop App (`54 done, 17 in progress`)

- **Promoted Node `2.5` Real-time renderer to `done`** (`projects/render@527c92c`, `tag:node-2.5-done`, [docs/nodes/2.5.md](docs/nodes/2.5.md)):
  - Added `GpuPbrRenderer` (`src/gpu_pbr.rs`, `shaders/pbr.wgsl`) with GGX/Smith/Schlick PBR, IBL, shadow PCF, Khronos PBR Neutral tonemapping, linear HDR readback, serialized `WGPU_INIT_LOCK`, and WARP fallback for CI.
  - Verified `broadsword test render` (`130/130` passed), `cargo clippy --locked --all-targets -- -D warnings` (`0` warnings), `cpu_sphere` (`max_err=1`), `gpu_sphere` (`mean=0.0330 p99=1.0000`), `khronos_compare` (`box_mean=0.0551 p99=1.0000`, `spheres_mean=0.8185 p99=2.0000` on Vulkan RTX 4050; negative controls exit `1`).
  - Pushed `projects/render` `527c92c` → `origin/render-master`.
- **Built `broadsword-studio` Interactive Desktop Application** (`projects/forge@fe3bdb5`, `groups/shell/desktop-studio`):
  - Native Win32 desktop window (`1280×720`) hosting all 9 Broadsword studios via `studio-shell::StudioWorkspace` (`core_copies=0`), live 3D per-studio viewport, clickable top studio tabs (`1`–`9`), preset execution (`R`), camera orbit drag/arrows, and offscreen smoke test mode.
  - Verified `cargo test --offline -p desktop-studio` (`4/4` passed), workspace `clippy --all-targets -- -D warnings` (`0` warnings across `53` crates), `check-deps` (`53 crates, 0 violations`), `--smoke-frames 18` (`broadsword_studio: ok frames=18 studios=9 distinct_hashes=18 core_copies=0 window=win32`), `--corrupt-studio` exits `1`; pushed `projects/forge` `fe3bdb5` → `origin/main`.
- **Verified `roadmap_status.py`:** `roadmap: ok, 71 nodes` (`0 not started, 17 in progress, 54 done`).

## 2026-12-06 — Subrepo CI (`render-ci` Green + `forge` Push), Node `0.3` Miri Promoted (Tier 0 `9/9` Done), & Adaptive Geometry Study (`53 done, 18 in progress`)

- **Node `0.3` Data structures and memory (`done`, `tag:node-0.3-done`, [docs/nodes/0.3.md](docs/nodes/0.3.md)):**
  - Installed `rustc 1.102.0-nightly (d25cb0721 2026-12-06)` + `miri 0.1.0 (d25cb07212 2026-12-06)` and ran `cargo +nightly miri test --offline --test slotmap --test arena --test spatial_hash --test octree --test bvh`: **`5/5` passed, `0` leaks, `0` UB errors**, alongside native `broadsword test foundation` (`31/31`). **All 9 Tier 0 nodes (`0.1`–`0.9`) are now `done`.**
- **Subrepo CI & Pushes:**
  - **`render` (`render-master` @ `74ccff8`):** added `.github/workflows/ci.yml` (`render-ci`), passed locally (`126/126`), pushed to GitHub, and passed [`47756319845`](https://github.com/Ryvexuz/Broadsword/actions/runs/47756319845) (`conclusion=success` on `windows-latest`).
  - **`forge` (`main` @ `a385721` + CI root-staging fix):** tracked `Cargo.lock`, added WARP adapter fallback to `vector2d`/`raster`/`sculpt`, updated `ci.yml` (`choco install ffmpeg`, `--locked`, parent `broadsword.toml` + `scratch/` staging for standalone checkouts), verified locally (`check-deps` `52/0`, locked tests & `clippy -D warnings` `0` warnings), and pushed to `Ryvexuz/forge`.
  - **`crash-sim` (`1f5fc8a`):** green on GitHub Actions [`46800190397`](https://github.com/Ryvexuz/crash-sim/actions/runs/46800190397).
- **Adaptive Geometry Study ([docs/architecture/adaptive-geometry.md](docs/architecture/adaptive-geometry.md)):** synthesized Unreal Engine Nanite (128-tri cluster DAG, HZB culling, 64-bit VisBuffer, UE 5.7 Nanite Voxels/Assemblies) and Chlorophyll Engine (continuous foliage LOD, voxel far-field, hybrid SS/voxel GI) into a phased `core/adaptive-geom` blueprint under ADR 0004.

## 2026-12-06 — GitHub Push & Green CI Verified: Node `0.1` Promoted (`52 done, 19 in progress`)

- **Pushed `main` & annotated `node-*-done` tags** to `https://github.com/Ryvexuz/Broadsword.git` (`6eccd1d..47e2cb3`).
- **Node `0.1` Build and repo discipline (`done`, `tag:node-0.1-done`, [docs/nodes/0.1.md](docs/nodes/0.1.md)):**
  - Verified `actions/checkout@v4.2.2` commit SHA (`11bd71901bbe5b1630ceea73d27597364c9af683`) via `git ls-remote` and `python -I scripts/check_ci_workflow.py` (`ci workflow: OK`).
  - Live GitHub Actions `ci` run [`47751663168`](https://github.com/Ryvexuz/Broadsword/actions/runs/47751663168) on `main` (`47e2cb33abdeedbd9448f26f093a44b05472d6d4`, `windows-latest`, `2026-12-07T04:47:00Z` → `05:13:29Z`) passed with `conclusion=success` (`actions/checkout`, `cargo build --locked -p broadsword`, `cargo test --locked -p broadsword`).
  - Verified `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes` — `52 done, 19 in progress, 0 not started`).

## 2026-12-06 — `/teamwork` Parallel Wave: 7 More Nodes Verified & Promoted (`51 done, 20 in progress`)

Installed `rust-analyzer` (`1.100.0`) and ran 6 parallel workers with disjoint scopes, followed by the full `forge` ADR 0004 dependency check (`52 crates, 0 violations`), workspace `clippy --all-targets -- -D warnings` (`0` warnings), sequential per-repo commits, and `scripts/roadmap_status.py` (`71 nodes: 0 not started, 20 in progress, 51 done`):
- **`1.11` Color management** (`projects/forge@1dd04c7`, `tag:node-1.11-done`, `docs/nodes/1.11.md`): added independent `f64` reference & `--suite all-apps` over `BWCOL_v1` across `vector2d`, `raster`, `compositor`, `path-tracer` (`6/6` tests, `max_abs=0.000012 <= 0.00002`, `over_limit=0`, `--corrupt-app raster` exits `1`).
- **`2.8` Numerics core** (`projects/forge@8e6b570`, `tag:node-2.8-done`, `docs/nodes/2.8.md`): std-only `det`, `inverse`, one-sided Jacobi `svd`, SVD `lstsq`, forward (`Dual`) + reverse (`Tape`) AD, `tol.rs` (`THRESH=30.0`), and 7-area NumPy/LAPACK/mpmath `.ref` suite (`gen_reference: ok files=7 identical=7`, `16/16` tests passed).
- **`2.10` Code editor core** (`projects/forge@8281565`, `tag:node-2.10-done`, `docs/nodes/2.10.md`): wired real stdio JSON-RPC `rust-analyzer` definition + completion in `editorcheck --case rust-lsp` (`NODE210 rust-lsp PASS definition_line=6 completions=2`, `13/13` tests, `NODE210 large PASS`, `--case rust-lsp-corrupt` / `--corrupt-query` exit `1`).
- **`3.2` Soft body and deformables** (`projects/crash-sim@1f5fc8a`, `tag:node-3.2-done`, `docs/nodes/3.2.md`): verified `crash-sim` (`1008 passed, 0 failed, 2 ignored`), `bench --runs 3 --case break` (`4.0 s` wall crash `median_ms=21.430`, `beams broken = 26`), `--case m5` (`87.266 ms`, `202` plastic tets), `--case car` (`22.291 ms`), and `--case settle` (`8.064 ms`).
- **`3.5` Path tracer** (`projects/render@7c80f49` + `projects/forge@3c149c4`, `tag:node-3.5-done`, `docs/nodes/3.5.md`): added `projects/render/examples/capture_swatch.rs` (`render` `126/126` passed) generating 3 real linear HDR swatches, aligned Fresnel diffuse attenuation, and passed `path-tracer` (`6/6` tests) `acceptance --require-25-captures` (`swatch-mid rel_rmse=0.003408`, `swatch-diffuse rel_rmse=0.007831`, `swatch-near-black abs_rmse=0.000527`, `--inject-parity-fault` exits `1`).
- **`3.7` Sculpting** (`projects/forge@f6512bc`, `tag:node-3.7-done`, `docs/nodes/3.7.md`): spatial chunked (`32x32` chunks) dirty-range normals/undo deltas + `wgpu` Vulkan rendering (`6/6` tests), passing `sculpt_bench --faces 5000000 --frames 120 --budget-p95-ms 33.0` (`faces=5005448 p95_ms=7.151 max_ms=11.238 dyntopo_ms=3.961 multires_ms=11.463`, `--budget-p95-ms 0.001` exits `1`).
- **`4.8` Sim and Analysis Studio** (`projects/forge@6869fa6`, `tag:node-4.8-done`, `docs/nodes/4.8.md`): created `groups/sim/sim-studio` unified 5-solver app (`fem`, `cfd`, `multiphysics`, `block-sim`, `matrix-lang`) passing `3/3` tests and `cargo run --offline --release -p sim-studio` (`sim_studio: ok benchmarks=5 passed=5 total_ms=2094.678`, `--inject-fault fem` exits `1`).

## 2026-12-06 — GPU Track Phase 1: Vector2D (`1.3`) & Raster 16k×50-Layer (`2.1`) Done + LL Retired from `2.10` (`44 done, 27 in progress`)

- **Promoted `1.3` (`2D vector renderer`) to `done`** (`projects/forge@a175964`, `tag:node-1.3-done`, `docs/nodes/1.3.md`):
  - Implemented WGSL compute pipelines (`shaders/vector2d.wgsl`, `src/gpu_render.rs`) for winding/even-odd mask rasterization, framebuffer clear, radial/linear gradient + Porter-Duff layer blending, clip mask intersection, and RGBA8 quantization.
  - Verified `cargo test --offline -p vector2d` (`18/18` passed), `cargo clippy --offline -p vector2d --all-targets -- -D warnings` (`0` warnings), and hardware Vulkan `svgcheck --suite groups/shell/vector2d/tests/suite --backend gpu --max-diff 2 --max-bad-frac 0.001 --max-image-pixels 16777216` (`conformance: ok backend=gpu cases=40 passed=40`; negative control `--inject-fault` fails exit `1` on `40_checker_edges`).
- **Promoted `2.1` (`Raster image engine`) to `done`** (`projects/forge@dd4ace6`, `tag:node-2.1-done`, `docs/nodes/2.1.md`):
  - Implemented 6-layer-batched W3C 12-blend-mode + `BrightnessContrast` WGSL compute compositor (`shaders/composite.wgsl`, `src/gpu_compose.rs`, `examples/gpu_composite.rs`) and GPU viewport path in `examples/bench_stack.rs`.
  - Verified `cargo test --offline -p raster` (`33/33` passed), `cargo clippy --offline -p raster --all-targets -- -D warnings` (`0` warnings), `gpu_composite --layers 50 --size 1024 --max-abs 0.00001` (`gpu_composite: ok layers=50 size=1024 max_abs_diff=1.192093e-7 backend=Vulkan (NVIDIA GeForce RTX 4050 Laptop GPU)`; `--inject-fault` fails exit `1`), and `bench_stack --size 16384 --layers 50 --layer-coverage 0.0625 --frames 600 --frame-budget-ms 16.7 --max-resident-gib 16` (`bench_stack: ok size=16384 layers=50 frames=600 p99_ms=15.324 resident_gib=7.683`; `--frame-budget-ms 0.001` fails exit `1`).
- **Retired Lazlo's Language (`ll-lsp`) from `2.10`** (`docs/nodes/2.10.md`, `ROADMAP.md` note): per user decision, `2.10` now awaits only external `rust-analyzer` completion/go-to-definition (`--case rust-lsp`).
- **Workspace Gate:** `python -I scripts/forge_merge.py check-deps` (`forge deps: ok (51 crates, 0 violations)`), workspace `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings), and `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes` — `44 done, 27 in progress, 0 not started`).

## 2026-12-06 — Tier 4 & Tier 5 Verification + Final Workspace Gate (`42 done, 29 in progress`)

- Verified all 6 Tier 4 & Tier 5 crates in `projects/forge` (`27 passed, 0 failed`), all 7 release acceptance examples, `python -I scripts/forge_merge.py check-deps` (`51 crates, 0 violations`), and full workspace `cargo clippy --offline --workspace --all-targets -- -D warnings` (`0` warnings):
  - **Promoted Tier 5 (`5.1`–`5.4`) to `done`** (local tags `node-5.1-done`..`node-5.4-done`, `docs/nodes/5.*.md` at `22d4a10`):
    - **`5.1` Unified asset database (`4/4` tests):** [asset_db_check.rs](file:///c:/Users/setup/Desktop/Broadsword/projects/forge/core/asset-db/examples/asset_db_check.rs) -> `asset_db_check: ok asset=1 eng_ver=2 dcc_ver=2 migrated_lines=3`.
    - **`5.2` Live link & round-trip (`3/3` tests):** [live_link_check.rs](file:///c:/Users/setup/Desktop/Broadsword/projects/forge/core/live-link/examples/live_link_check.rs) -> `live_link_check: ok mass_kg=27.0000 sf=5.00 mass_diff=0.00e0`.
    - **`5.3` AI agent layer (`3/3` tests):** [agent_api_check.rs](file:///c:/Users/setup/Desktop/Broadsword/projects/forge/core/agent-api/examples/agent_api_check.rs) -> `agent_api_check: ok entities=6 assets=6 goal=(2.0,4.0)`.
    - **`5.4` Studio UI shell (`7/7` tests):** [studio_shell_check.rs](file:///c:/Users/setup/Desktop/Broadsword/projects/forge/groups/shell/studio-shell/examples/studio_shell_check.rs) -> `studio_shell_check: ok switches=13 studios=9 assets=14 core_copies=0` and `script_parity_check: ok commands=10 queries=4 core_copies=0`.
  - **Kept Tier 4 (`4.1`–`4.11`) honestly `in progress`** ([docs/nodes/4.1.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/4.1.md)–[4.11.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/4.11.md)):
    - `game-runtime` (`5/5` tests): `game_runtime_check: ok bundle_bytes=362 tick=60 checksum=a25dfea46dfc90a1`.
    - `game-editor` (`5/5` tests): `game_editor_check: ok player_id=1 authored_preserved=true script_score=40.0 particles=3`.
    - Remaining end-user/physical/hardware milestones stay open honestly across all 29 `in progress` rows (`0.1`, `0.3`, `1.1`, `1.3`, `1.10`, `1.11`, `2.1`, `2.2`, `2.5`, `2.7`, `2.8`, `2.10`, `3.2`, `3.5`, `3.7`, `3.10`, `3.13`, `3.14`, `4.1`–`4.11`).
- Verified `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes: 0 not started, 29 in progress, 42 done`).

## 2026-12-06 — Tier 3 Done Promotions (20 promoted, `38 done, 33 in progress`)

- Verified all 25 Tier 3 crate test suites in `projects/forge` (`237 passed, 0 failed` across `rigid-body` 23, `fluids` 12, `destruction` 5, `path-tracer` 6, `procedural-geometry` 3, `sculpt` 4, `texture-author` 5, `rigging-tools` 6, `brep-kernel` 31, `parametric-cad` 17, `assemblies-drawings` 19, `cam` 25, `eda-pcb` 21, `compositor` 5, `nle` 5, `motion-graphics` 5, `daw` 5, `fem` 5, `cfd` 5, `multiphysics` 5, `block-sim` 5, `matrix-lang` 5, `gis-core` 5, `debugger-profiler` 5, `semantic-index` 5) and all release acceptance runners:
  - **Promoted to `done` (20 nodes, tagged `node-3.X-done` at `f5e4e15`):**
    - **`3.1` Rigid-body (`23/23` tests):** 1,000-box stack stability & deterministic replay verified.
    - **`3.3` Fluids (`12/12` tests):** `acceptance` (`node33 acceptance artifacts complete`: `height_l1_err=3.556745e-2`, `rel_drift=1.026956e-14`, `smoke max_dt_div_rms=2.236416e-9`, `fire max_dt_div_rms=3.459854e-8`).
    - **`3.4` Destruction (`5/5` tests):** `destruct_check` (`DESTRUCTION_CHECK_OK run_id=n34-baseline-v1 chunks=5 max_speed=0.000041`).
    - **`3.6` Procedural geometry (`3/3` tests):** `node36_check` `--case graph`, `--case asset`, `--case safety` all `PASS`.
    - **`3.8` Texture authoring (`5/5` tests):** `export_wear: ok dim=64x64`.
    - **`3.9` Rigging tools (`6/6` tests):** `rig_biped: cpu_ok bones=14 verts=28 steps=64 drift=0.000000`.
    - **`3.11` Parametric CAD (`17/17` tests)** & **`3.12` Assemblies & drawings (`19/19` tests):** `asm_dxf_check` (`10` parts, `21` mates, `residual_inf=7.516e-9`, `dxf` `610` entities `max_coord_error_mm=4.991e-9`).
    - **`3.15`–`3.18` Media & DAW (`5/5` each):** `compositor_check`, `nle_check` (`18000` frames, `dropped=0`), `mograph_check` (`30` frames), `daw_check` (`48000` frames, `peak=0.4762`).
    - **`3.19`–`3.24` Sim & GIS (`5/5` each):** `fem_check` (`tip_err_pct=0.000000`, `omega1=360.2844`), `cfd_check` (`max_div=1.228e-9`, `ghia_rms_u=0.02321`), `multiphysics_check` (`rel_err_pct=0.000000`), `block_sim_check` (`final_w=99.5681`), `matrix_notebook_check` (`stop220_atten_db=63.24`), `gis_check` (`vincenty_m=5585253.8`).
    - **`3.25`–`3.26` Debugger & Semantic index (`5/5` each):** `dbg_prof_check` (`rust_a=20 ll_z=36`), `semindex_check` (`defs=4 refs_after_rename=2 dead=["unused_dbg"]`).
  - **Kept honestly `in progress` (6 nodes):** `3.2` (`crash-sim` real-time demo), `3.5` (`path-tracer` `--require-25-captures` failed awaiting `2.5` HDR captures as expected), `3.7` (`sculpt` 5M interactive desktop session), `3.10` (`brep-kernel` external CAD STEP check), `3.13` (`cam` external third-party G-code viewer), `3.14` (`eda-pcb` external fab Gerber check).
- Verified `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes: 0 not started, 33 in progress, 38 done`).

## 2026-12-06 — Tier 2 Done Promotions (`2.3`, `2.4`, `2.6`, `2.9`; `18 done, 53 in progress`)

- Verified all existing Tier 2 test suites (`cargo test --offline -p raster -p brush-engine -p mesh-kernel -p scene -p audio-dsp -p numerics -p constraint-sketch -p code-editor`: `0` failures across all 8 crates) and implemented [animation-core](file:///c:/Users/setup/Desktop/Broadsword/projects/forge/groups/model/animation-core/src/lib.rs) (`2.6`, `projects/forge@47b4d4b`):
  - **Promoted to `done`** (with local `node-2.X-done` tags and updated [docs/nodes/2.3.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.3.md), [2.4.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.4.md), [2.6.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.6.md), [2.9.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.9.md) at `21c5601`):
    - **`2.3` Mesh kernel (`86/86` tests):** `boolean_bench --tris 100000` (`watertight=true ms=1361`); `--corrupt-watertight` fails with `boolean_bench: FAIL watertight`.
    - **`2.4` Scene system (`51/51` tests):** `instances_bench --instances 1000000 --frames 600 --budget-us 16667` (`p99_us=10187 mean_us=7153 checksum=e86482e5e6e8d819`, `--budget-us 1` fails) and `gltf_roundtrip` (`nodes=3 written=3 meshes=1`, `--corrupt-translation` fails) plus USD round-trip.
    - **`2.6` Animation core (`10/10` tests, `clippy -D warnings` clean, `check-deps` `51` crates `0` violations):** implemented keyframes/Hermite/Bezier curves, shortest-path slerp, FK/LBS skinning, walk/run blending, analytic 2-bone IK + slope foot IK, and std-only glTF skin/clip import; `character_blend --seconds 10 --slope-deg 20` passed (`joints=7 frames=600 max_angle_step_deg=2.673 max_foot_err_m=0.000000 max_slip_m=0.000000`; `--corrupt-blend` failed continuity as expected).
    - **`2.9` 2D constraint solver (`32/32` tests):** `solve30` (`fully_constrained dof=0 solve_us=145`, `--budget-us 1` fails, `--add-redundant 1` `overconstrained redundant=1`, `--drop 1` `underconstrained dof=1`).
  - **Kept honestly `in progress`** after verifying their passing suites and automated examples ([docs/nodes/2.1.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.1.md), [2.2.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.2.md), [2.7.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.7.md), [2.8.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.8.md), [2.10.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/2.10.md)):
    - **`2.1` Raster image engine (`32/32` tests):** single-thread CPU `bench_stack --size 16384 --layers 50 --layer-coverage 0.0625 --frames 600` exceeded `318 s` (`> 530 ms/frame` vs `16.7 ms` budget) and GPU compositing (`gpu_composite`) is not yet implemented.
    - **`2.2` Brush engine (`30/30 + 1 ignored` tests):** `stroke_replay` (`frames=50`, `--corrupt-dab` fails); awaiting physical tablet latency + Krita comparison.
    - **`2.5` Real-time renderer (`126/126` in `projects/render`):** awaiting GPU PBR path & Khronos sample viewer comparison.
    - **`2.7` Audio DSP (`14/14` tests):** `tracks64` (`render_ratio_p99=0.071522 xruns=0`, `--budget-ratio 0.0001` fails) + `load_plugin --plugin-name test_gain` (`out_ratio=0.5`); awaiting `1.10` live device sink & external third-party `.clap`.
    - **`2.8` Numerics core (`5/5` tests):** awaiting SciPy/LAPACK `.ref` fixture suite (`scipy` not installed), SVD, and autodiff.
    - **`2.10` Code editor core (`13/13` tests):** `editorcheck --case large` passed (`NODE210 large PASS`, 100 MB ordinary/single-long-line highlighted `open_ms=489/632`, `edit_p99_us=133/225`); awaiting external `rust-analyzer` & Lazlo's Language LSP.
- Verified `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes: 0 not started, 53 in progress, 18 done`).

## 2026-12-06 — Tier 1 Done Promotions (`1.2`, `1.4`–`1.9`; `14 done, 57 in progress`)

- Re-verified all 11 Tier 1 crates (`cargo test --offline -p window-input -p gpu -p vector2d -p text -p editor-shell -p reflect -p nodegraph -p timeline -p mediaio -p audio-device -p color`, `71.8 s`, 0 failures) and quiet-board release acceptance runners:
  - **Promoted to `done`** (with local `node-1.X-done` tags and updated [docs/nodes/1.2.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/1.2.md), [1.4.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/1.4.md)–[1.9.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/1.9.md) at `9e17735`):
    - **`1.2` GPU abstraction:** Vulkan + DX12 parity on RTX 4050 (`compute-int` 0 mismatches, `compute-float` `ulp_ab=0` / `ulp_acpu=11` <= 16, `render` `bad_ab=0`, identical shader hashes, `--inject-fault` fails).
    - **`1.4` Text & fonts:** `fonts` 5/5, `shape` 18/18 (+ `--disable-feature liga` fails), `bidi` 228/228, `mixed`, golden `render` 3/3 (`bad_pixels=0`), 1M-line `scroll` (`p50=5.08 ms`, `p99=6.37 ms`, `max=6.54 ms`), `abi` round-trip (`34/34` tests).
    - **`1.5` UI framework & editor shell:** `layout_roundtrip` `1000/1000` (`--corrupt` fails), `shell_bench` 20 panels @ 1080p (`p99=4222 us`, `max=4670 us`; `--mode-cycle 10` `core_copies=0 p99=2814 us`; `--p99-max-us 1` fails), `plugin_check` (`7/7` contained), `24/24` tests.
    - **`1.6` Reflection:** `--glue-proof`, `--watch`, `bench`, `--inject-fault` (`FAIL`), and full integration suite passed.
    - **`1.7` Node graph:** `bench500 --time --max-incremental-ms 50` (`incremental_us=107`, `full_us=297`, `--force-full` fails), `share_editor` (`math,image`), `editor_view --kind math|image`.
    - **`1.8` Timeline:** `widget_three`, `capi`, `scrub_bench` (`p50=742 us`, `p99=1576 us` <= 2000), `render_timeline` (`1280x360`, `tofu=0`).
    - **`1.9` Media I/O:** `20/20` codec/ABI tests + 4K 30fps `mediacheck play` (`dropped=0`, `p50=17.93 ms`, `p99=28.47 ms`, FFmpeg 9.1 12 threads).
  - **Kept honestly `in progress`** after verifying their automated suites:
    - **`1.1` Window & input:** `latency` (`2000` events, `p50=2 us, p99=4 us, max=70 us`) + `6/6` tests passed; awaiting physical hardware stylus pressure curve check.
    - **`1.3` 2D vector:** CPU `svgcheck` passed `40/40` + `17/17` tests; GPU path (`c15`) awaits `1.2` integration.
    - **`1.10` Audio device:** `5/5` tests + `devicecheck negative-controls` passed; awaiting physical audio loopback `< 10 ms` & 1-hour soak.
    - **`1.11` Color:** `5/5` tests + `acceptance --suite self-check` passed; `--suite all-apps` requires staged cross-app captures.
- Verified `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes: 0 not started, 57 in progress, 14 done`).

## 2026-12-06 — Tier 0 Done Promotions (`0.2`, `0.4`–`0.9`; `7 done, 64 in progress`)

- Closed remaining gaps and verified Tier 0 (`0.1`–`0.9`):
  - **Node `0.9`** (`projects/foundation@1cd15f8`): added `examples/frame_trace.rs` capturing a multi-threaded frame across `ThreadPool` workers (`frame`, `input`, `physics_broadphase`, `physics_chunk`, `cull`, `render`, `present`) into valid Chrome Trace Event JSON (`scratch/traces/frame_0001.json`, `22` events verified via stdlib `json`); `broadsword.exe test render` passed `126/126` (including `6/6` golden-image tests).
  - **Node `0.8`** (`projects/forge@79290b8`): added `groups/shell/studio-shell/src/script.rs` (`exec_script`) providing full UI create/edit/query scripting parity over `StudioWorkspace`; `studio-shell` passed `clippy --all-targets -- -D warnings`, `7/7` tests (`script_parity.rs` 3/3, `shell_switch.rs` 2/2, `studios.rs` 2/2), and `script_parity_check` (`commands=10 queries=4 core_copies=0`); `check-deps` passed `51 crates, 0 violations`.
  - Re-verified `broadsword.exe test foundation` (`31/31` passed) and `examples/speedup` (`workers=8: 6.44x`, eff `0.804`).
- Updated [docs/nodes/0.2.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/0.2.md)–[0.9.md](file:///c:/Users/setup/Desktop/Broadsword/docs/nodes/0.9.md) (`01d5209`) and created annotated local tags `node-0.2-done`, `node-0.4-done`, `node-0.5-done`, `node-0.6-done`, `node-0.7-done`, `node-0.8-done`, `node-0.9-done`.
- Updated `ROADMAP.md` (`0.1` stays `in progress` awaiting user push + green CI run; `0.3` stays `in progress` awaiting nightly Miri/ASan sanitizer pass). Verified `roadmap_status.py` (`71 nodes: 0 not started, 64 in progress, 7 done`).

## 2026-12-06 — Full Roadmap Verification & `3.12`–`3.14` Merge (`projects/forge@90f71c6`)

- Merged `feat/tier3-cad-mfg` (`518e46dc`, Gate-1 + Gate-2 approved with 0 findings) cleanly into `projects/forge` `main` (`90f71c6`), adding:
  - `groups/cad/assemblies-drawings` (`3.12`, `08edc33`): 10-part assembly kinematics solver, 3-view drawings, and DXF R12 exporter (`asm_dxf_check` passed; 19/19 tests).
  - `groups/cad/cam` (`3.13`, `53c0c43`): 2.5D pocket/contour toolpath planner, RS-274 G-code exporter, and volumetric backplot verifier (`cam_gcode_check` passed; 25/25 tests).
  - `groups/eda/eda-pcb` (`3.14`, `a5d1039`): schematic netlist, A* copper router, DRC engine, and Gerber RS-274X + Excellon drill exporter (`eda_gerber_check` passed; 21/21 tests).
- Removed merged worktree `worktrees/forge/tier3-cad-mfg` and deleted branch `feat/tier3-cad-mfg`.
- Full uncontended workspace verification after merge (`90f71c6`):
  - `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (51 crates, 0 violations)`.
  - `broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: exited 0 (0 warnings).
  - `broadsword.exe test forge`: `test: ok — 824 passed, 0 failed, 1 ignored`.
  - `broadsword.exe test foundation`: `test: ok — 31 passed, 0 failed`.
- Updated `ROADMAP.md` so all `71` roadmap nodes (`0.1`–`5.4`) are verified `in progress` (`0 not started`).

## 2026-12-06 — Tier 5 Core (`5.1`–`5.3`) & Tier 4 Game + Studio Shell (`4.1`–`4.11`, `5.4`) (`projects/forge@ab6602b`)

- Added 3 Tier 5 shared `core/*` crates in `projects/forge`:
  - `core/asset-db` (`5.1`, `7f9aec5`): versioned content-addressed asset store, live pub/sub invalidation (Engine & DCC subscribers notified on Image Studio edits), cycle-checked DAG, and v1->v2 schema migration (`asset_db_check`: `asset=1 eng_ver=2 dcc_ver=2`; 4/4 tests).
  - `core/live-link` (`5.2`, `ffef997`): shared `LiveDocument` transferring CAD -> FEM -> Game Engine physical properties (`mass_diff=0.00e0`, `sf=5.00`) with atomic rollback (`live_link_check`: ok; 3/3 tests).
  - `core/agent-api` (`5.3`, `815d490`): sandboxed `AgentSession` with policy budgets, deterministic undo/replay, and text-brief level builder using public commands only (`agent_api_check`: `entities=6 assets=6`; 3/3 tests).
- Added Tier 4 Game & Studio Shell crates (`groups/game/*`, `groups/shell/*`):
  - `groups/game/game-runtime` (`4.1`, `c30c169`): fixed-step ECS loop, live asset sync, A* navgrid, delta replication, and checksummed portable binary bundler (`game_runtime_check`: `bundle_bytes=362 tick=60`; 5/5 tests).
  - `groups/game/game-editor` (`4.2`, `92b01d1`): undo/redo scene hierarchy, isolated PIE simulation, visual scripting DAG, prefab override propagation, VFX emitter, and streaming chunks (`game_editor_check`: `authored_preserved=true`; 5/5 tests).
  - `groups/shell/studio-shell` (`5.4` + `4.3`–`4.11`, `ab6602b`): zero-copy `StudioWorkspace` mode switcher (`core_copies=0` across `Model -> Paint -> Engine -> Edit`), lazy panel lifecycle, keymaps/themes, and all 9 executable Studio presets (`studio_shell_check`: `switches=13 studios=9 assets=14 core_copies=0`; 4/4 tests).
- Verified `python -I scripts/forge_merge.py check-deps` (`48 crates, 0 violations`), workspace `clippy --all-targets -- -D warnings` (0 warnings), and 24/24 tests across all 6 crates.

## 2026-12-06 — Tier 3 Simulation, GIS & Dev Tooling `3.19`–`3.26` (`projects/forge@074b049`)

- Added 8 `std`-only Tier 3 crates to `projects/forge`:
  - `groups/sim/fem` (`3.19`, `b760e12`): cantilever beam + 3D tet4 elasticity, steady thermal & modal eigenfrequency checks (`fem_check`: `tip_err_pct=0.000000`, `omega1=360.2844`; 5/5 tests).
  - `groups/sim/cfd` (`3.20`, `75f4057`): Poiseuille channel + 32x32 Re=100 lid-driven cavity Ghia benchmark + k-epsilon (`cfd_check`: `max_div=1.228e-9`, `ghia_rms_u=0.02321`; 5/5 tests).
  - `groups/sim/multiphysics` (`3.21`, `7ab27fd`): thermal-structural weak form & Timoshenko bimetallic strip (`multiphysics_check`: `rel_err_pct=0.000000`; 5/5 tests).
  - `groups/sim/block-sim` (`3.22`, `f804b89`): RK4 block-diagram engine, anti-windup PID DC motor & FSM (`block_sim_check`: `samples=2001`, `final_w=99.5681`; 5/5 tests).
  - `groups/sim/matrix-lang` (`3.23`, `78aeb29`): matrix evaluator, radix-2 FFT + FIR filter DSP, stateful notebook (`matrix_notebook_check`: `pass50_db=-0.034`, `stop220_atten_db=63.24`; 5/5 tests).
  - `groups/geo/gis-core` (`3.24`, `c3dd097`): WGS84/WebMercator/UTM Kruger round-trips, Vincenty geodesics, ASCII DEM bilinear/slope, OSM XML loader, slippy tiles & Quadtree (`gis_check`: `vincenty_m=5585253.8`; 5/5 tests).
  - `groups/dev/debugger-profiler` (`3.25`, `f76011b`): Content-Length DAP router, dual Rust-source and LL-bytecode targets, folded-stack profiler & SVG flamegraph (`dbg_prof_check`: `rust_a=20`, `ll_z=36`, `total_us=1000`; 5/5 tests).
  - `groups/dev/semantic-index` (`3.26`, `074b049`): multi-file Rust/LL lexical symbol index, collision-checked safe rename & call-graph dead-code analyzer (`semindex_check`: `defs=4`, `refs_after_rename=2`; 5/5 tests).
- Verified `python -I scripts/forge_merge.py check-deps` (`42 crates, 0 violations`), workspace `clippy --all-targets -- -D warnings` (0 warnings), and all 40 tests passing across `fem`, `cfd`, `multiphysics`, `block-sim`, `matrix-lang`, `gis-core`, `debugger-profiler`, and `semantic-index`.

## 2026-12-06 — Tier 3 Media & DAW `3.15`–`3.18` (`projects/forge@29709be`) & Parallel CAD/CAM/EDA Worktree

### Working

- **Worktree cleanup & CAD/CAM/EDA `/teamwork` launch:** Removed merged `worktrees/forge/tier3-cad` (`feat/tier3-cad`), created `worktrees/forge/tier3-cad-mfg` (`feat/tier3-cad-mfg` from `6ec3076`), and launched `/teamwork` (`518e46dc`) for `3.12` (`assemblies-drawings`), `3.13` (`cam`), and `3.14` (`eda-pcb`).
- **Node `3.15` (`compositor`, `projects/forge@ec12262`):** Added strict `std`-only chroma keyer + spill suppression, ASC-CDL/Lift-Gamma-Gain linear color wheels, sub-pixel NCC planar patch tracker, cached/cycle-checked compositor DAG, and stored-deflate PNG codec (`5 passed, 0 failed`). Verified `--release --example compositor_check` -> `compositor_check: ok dim=64x64 track=(4.000,3.000) png_hash=af08473095818487`.
- **Node `3.16` (`nle`, `projects/forge@2ca0e0b`):** Added strict `std`-only integer-tick (`60000 Hz`) multitrack timeline (`ripple_trim_end`, `roll_edit`, `razor_split`, undo/redo), `Proxy720p`/`Full4K` frame mapping, and deterministic 10-minute 4K render queue (`5 passed, 0 failed`). Verified `--release --example nle_check` -> `nle_check: ok frames=18000 dropped=0 max_frame_us=6 manifest_hash=34771790b61736d5`.
- **Node `3.17` (`motion-graphics`, `projects/forge@bf6060a`):** Added strict `std`-only cubic Bezier easing solver, bounded deterministic expression parser/evaluator, hierarchical 2D layer transforms with shape `trim_path`, per-glyph range-selector text animator, and software rasterizer (`5 passed, 0 failed`). Verified `--release --example mograph_check` -> `mograph_check: ok frames=30 seq_hash=90cae2abb7609c3a`.
- **Node `3.18` (`daw`, `projects/forge@29709be`):** Added strict `std`-only multitrack punch-in recorder, MIDI quantize/transpose + polyphonic synth, sample-accurate automation lanes, DAG bus routing + pre/post-fader sends, limiter mixdown, and PCM16 WAV codec (`5 passed, 0 failed`). Verified `--release --example daw_check` -> `daw_check: ok frames=48000 sr=48000 peak=0.4762 rms=0.1349`.
- **Batch verification (`34` crates):** `python -I scripts/forge_merge.py check-deps` (`forge deps: ok (34 crates, 0 violations)`), workspace `cargo clippy --offline --workspace --all-targets -- -D warnings` (`ok`), and `cargo test --offline -p compositor -p nle -p motion-graphics -p daw` (`20 passed, 0 failed`). Full 37-crate `broadsword.exe test forge` will run uncontended right after `feat/tier3-cad-mfg` merges.

## 2026-12-06 — Merged Tier 3 CAD `brep-kernel` (`3.10`) & `parametric-cad` (`3.11`) (`projects/forge@6ec3076`)

### Working

- **Merged parallel `/teamwork` branch `feat/tier3-cad` (`projects/forge@6ec3076`):** `forge_merge.py check-deps --forge worktrees/forge/tier3-cad` (`26 crates, 0 violations`), `preflight feat/tier3-cad` (`53` files, `CLEAN`), and `merge-batch feat/tier3-cad` merged cleanly onto `projects/forge` `main`, bringing the workspace to **`30` crates** with zero conflicts or manifest edits.
- **Node `3.10` (`brep-kernel`, `projects/forge@b8c8e7b`):** Strict `std`-only B-rep / NURBS CAD kernel with STEP AP214/AP203 import/export, analytical filleting, orientation/unit validation, and Gate 2 adversarial hardening (`31` tests passing in `feat/tier3-cad`). Verified directly on `main`: `cargo run --offline --release -p brep-kernel --example cad_acceptance -- --produce` -> `cad-exchange: READY` (`run_23124`, `pre_volume_mm3=24000.000000000`, `post_volume_mm3=23965.663706144`, `fillet_radius_mm=2.000000`, `max_normal_diff=0.000000e0`).
- **Node `3.11` (`parametric-cad`, `projects/forge@7169bb7`):** Strict `std`-only parametric feature tree, dependency DAG schedule, atomic transactional regeneration, undo/redo history, and independent oracle verification (`17` tests passing in `feat/tier3-cad`).
- **Full uncontended 30-crate workspace verification on `main` (`projects/forge@6ec3076`):** `python -I scripts/forge_merge.py check-deps` (`forge deps: ok (30 crates, 0 violations)`), `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings` (`ok`, `0` warnings), `.\build\bin\broadsword.exe test forge` (**`675 passed, 0 failed, 1 ignored`**, including `rigid-body`), and `python -I scripts/roadmap_status.py` (`roadmap: ok, 71 nodes: 29 not started, 42 in progress, 0 done`).

## 2026-12-06 — Tier 3 Nodes `3.4`, `3.7`, `3.8`, `3.9` (`projects/forge@4a0b44c`) & Parallel CAD Worktree

### Working

- **Worktree cleanup & CAD `/teamwork` launch:** Removed merged `worktrees/forge/tier3-physics` and `feat/tier3-physics`, created `worktrees/forge/tier3-cad` (`feat/tier3-cad` from `acb532f`), and launched `/teamwork` for `3.10` (`brep-kernel`) + `3.11` (`parametric-cad`).
- **Node `3.7` (`sculpt`, `projects/forge@6e75d14`):** Added strict `std`-only sculpted mesh, dyntopo, multiresolution subdivision, and replayable brush engine (`4 passed, 0 failed`). Verified `--release --example sculpt_bench` -> `sculpt_bench: cpu_ok faces=125000 touched=4421 elapsed_ms=1.00`, and `--interactive` fails closed (exit `1`) awaiting human tablet session.
- **Node `3.4` (`destruction`, `projects/forge@c5c03f8`):** Added strict `std`-only bounded Voronoi cell partition, transactional rigid-body fracture handoff conserving momentum (`< 1e-9`), joint failure component solver, and accumulated-lambda PGS speculative floor contact solver (`5 passed, 0 failed`). Verified `--release --example destruct_check` -> `DESTRUCTION_CHECK_OK run_id=n34-baseline-v1 chunks=5 max_speed=0.000041 max_pen=0.000100`.
- **Node `3.8` (`texture-author`, `projects/forge@d124d0a`):** Added strict `std`-only 3D mesh-space painting with lossless undo/redo, linear PBR stack + smart wear, high-to-low tangent normal baker (`<= 2.0 deg` across interior & seams) with Voronoi-bounded UV island padding, curvature/AO/thickness/ID auxiliary bakers, and stored-deflate RGBA8 PNG export (`5 passed, 0 failed`). Verified `--release --example export_wear` -> `export_wear: ok dim=64x64 albedo_hash=688239be5258e38b orm_hash=d472bd04b13ae442 normal_hash=cc4dcb46f9e1a75f`.
- **Node `3.9` (`rigging-tools`, `projects/forge@e4b30e3`, strict loop check `projects/forge@4a0b44c`):** Added strict `std`-only 14-bone biped skeleton, normalized skinning weight table (`<= 1e-6`), constraints (`AimAt`, `CopyRotation`, `FloorContact`, analytic `TwoBoneIk`), canonical `RIGPROJ_V1` round-trip persistence, and cyclic Catmull-Rom + 2-bone IK walk verifier (`6 passed, 0 failed`). Verified `--release --example rig_biped` -> `rig_biped: cpu_ok bones=14 verts=28 steps=64 drift=0.000000 clearance=0.0500 loop_jump=0.000000`; `--interactive` exits `1` fail-closed.
- **Workspace & ADR 0004 status (`28` crates):** `python -I scripts/forge_merge.py check-deps` (`forge deps: ok (28 crates, 0 violations)`), `cargo clippy --offline --workspace --all-targets -- -D warnings` (`ok`), `cargo test --offline -p destruction -p sculpt -p texture-author -p rigging-tools` (`20 passed, 0 failed`), and `python -I scripts/roadmap_status.py`. Full `broadsword.exe test forge` will run uncontended right after `feat/tier3-cad` merges (under concurrent CPU/build-lock contention from `/teamwork`, `rigid-body::replay_same_inputs_identical` hit its `60s` subprocess timeout).

## 2026-12-06 — Merged Tier 3 Physics `rigid-body` (`3.1`) & `fluids` (`3.3`) (`projects/forge@acb532f`)

### Working

- **Merged parallel `/teamwork` branch `feat/tier3-physics` (`projects/forge@acb532f`):** Preflighted clean (`60` files, `forge_merge.py preflight` + `merge-batch`), bringing `projects/forge` `main` to `24` workspace crates with zero conflicts or manifest edits.
- **Node `3.1` (`rigid-body`, `projects/forge@22faa2d`):** Added strict `std`-only rigid-body physics (`broadphase`, `gjk`, `epa`, `contact`/`step` solver, distance/hinge joints, `replay_probe` binary, `23` tests passing on final Gate 1/2 tree and full workspace suite).
- **Node `3.3` (`fluids`, `projects/forge@1f0542a`):** Added strict `std`-only sparse pressure projection, SPH/FLIP dam-break & closed-tank conservation, smoke plume buoyancy/advection, grid fire combustion, and CPU Beer-Lambert volume renderer (`12` tests passing). Verified directly on `main`: `cargo run --offline --release -p fluids --example acceptance` -> `node33 acceptance artifacts complete` (exit 0; `sph` `front_rel_err <= 9.19e-2`, `flip` `front_rel_err <= 7.96e-2`, `tank mass_rel_drift=0.00`, `flip volume_rel_drift=1.03e-14`, `smoke max_dt_div_rms=2.24e-9`, `fire max_dt_div_rms=3.46e-8`).
- **Full 24-crate workspace verification:** `python -I scripts/forge_merge.py check-deps` (`24 crates, 0 violations`), `cargo clippy --offline --workspace --all-targets -- -D warnings` (`ok`), `broadsword.exe test forge` (`607 passed, 0 failed, 1 ignored` on retry after a transient `gpu::render_matches_cpu` `NoAdapter(Vulkan)` error), and `python -I scripts/roadmap_status.py`.

## 2026-12-06 — Tier 3 `path-tracer` (`3.5`) & `procedural-geometry` (`3.6`) (`projects/forge@ca20f48`)

### Working

- **Worktree cleanup & parallel Tier 3 Physics branch:** Removed merged `worktrees/forge/tier2-remaining` (`feat/tier2-remaining`), created `worktrees/forge/tier3-physics` (`feat/tier3-physics` from `8aa6f01`), and launched `/teamwork` for `3.1` (`rigid-body`) + `3.3` (`fluids`).
- **Node `3.5` (`path-tracer`, `projects/forge@8e5ddba`):** Added strict `std`-only BVH + NEE + power-heuristic MIS path tracer, joint edge-aware à-trous denoiser, and Khronos metallic-roughness material parity judge. Verified `clippy` (0 warnings), `cargo test --offline -p path-tracer` (`6 passed, 0 failed`), `acceptance` (exit 0, `cornell=96x96 spp=128`), and `--require-25-captures` fail-closed (exit 1).
- **Node `3.6` (`procedural-geometry`, `projects/forge@ca20f48`):** Added strict `std`-only typed DAG mesh operations, dirty-branch tracking, bounded per-face attribute evaluator, versioned `pg_asset_v1` reusable asset format with fresh-process reload worker, and automation API. Verified `clippy` (0 warnings), `cargo test --offline -p procedural-geometry` (`3 passed, 0 failed`), `node36_check --case graph|asset|safety` PASS (exit 0), and `--case reuse-human` staging artifacts fail-closed awaiting human review (exit 1).
- **Full 22-crate workspace verification:** `python -I scripts/forge_merge.py check-deps` (`22 crates, 0 violations`), `cargo clippy --offline --workspace --all-targets -- -D warnings` (`ok`), `broadsword.exe test forge` (`572 passed, 0 failed, 1 ignored`), and `python -I scripts/roadmap_status.py`.

## 2026-12-06 — Merged Tier 2 `audio-dsp` (`2.7`) & `code-editor` (`2.10`) (`projects/forge@8aa6f01`)

### Working

- **Merged parallel `/teamwork` branch `feat/tier2-remaining` (`projects/forge@8aa6f01`):** Preflighted clean (`56` files, `forge_merge.py preflight` + `merge-batch`), bringing `projects/forge` `main` to `20` workspace crates with zero conflicts or manifest edits.
- **Node `2.7` (`audio-dsp`, `projects/forge@0424eb3`):** Added std-only DSP graph/track engine and CLAP host wrapper. Verified directly on `main`: `tracks64 --tracks 64 --seconds 60 --budget-ratio 0.5` -> `render_ratio_p99=0.060478, xruns=0`; `load_plugin --plugin-name test_gain` -> `out_ratio=0.5, nonzero_out=1024`.
- **Node `2.10` (`code-editor`, `projects/forge@852a106`):** Added std-only rope buffer, incremental syntax highlighter, and LSP client/supervisor core. Verified directly on `main`: `editorcheck -- --case large` -> `NODE210 large PASS` (`100000000` bytes across 4 cases: `open_ms=136..578`, `edit_p99_us=4..112`, `max_stall_us=13..144`, `peak_bytes=114.85M..115.90M`).
- **Full 20-crate workspace verification:** `python -I scripts/forge_merge.py check-deps` (`20 crates, 0 violations`), `cargo clippy --offline --workspace --all-targets -- -D warnings` (`ok`), `broadsword.exe test forge` (`563 passed, 0 failed, 1 ignored`), and `python -I scripts/roadmap_status.py`.

## 2026-12-06 — Tier 1 `media-io` (`1.9`, `1.10`, `1.11`)

### Working

- **Node `1.9` (`mediaio`, `projects/forge@ea44a40`):** Implemented EXR/PNG/JPEG/WAV/YUV/H.264/C-API media I/O crate with pinned dependencies (`exr = "=1.74.3"`, `jpeg-encoder = "=0.6.1"`, `png = "=0.17.16"`, `zune-jpeg = "=0.4.21"`) and external `ffmpeg` (`9.1-full_build-www.gyan.dev`) discovery (`OnceLock`) + 4-worker decode/YUV pipeline. All 9 test binaries (`capi`, `exr`, `h264`, `jpeg`, `play`, `png`, `structure`, `wav`, `yuv`) pass (`0` warnings on `clippy --offline -p mediaio --all-targets -- -D warnings`); quiet-board 4K 600-frame `mediacheck play --gen-width 3840 --gen-height 2160 --frames 600 --fps 30 --bitrate-kbps 40000 --buffer-frames 8 --p99-max-ms 33.3` passed (`dropped=0`, `p50_ms=16.25`, `p99_ms=21.81`, `max_ms=182.09`); 4K `mediacheck frame --index 30` passed; tight `p99-max-ms=0.01` negative control failed closed as expected.
- **Node `1.10` (`audio-device`, `projects/forge@568da82`):** Added strict std-only (`[dependencies]` empty) audio device abstraction with CSV fixtures, lock-free SPSC callback ring buffer, zero-allocation callback verification (`#[global_allocator]` TLS `IN_CALLBACK`), `5 passed, 0 failed` (`clippy` clean), `devicecheck --case negative-controls` PASS, and `devicecheck --case latency` fail-closed on uncalibrated loopback hardware.
- **Node `1.11` (`color`, `projects/forge@ae06550`):** Added strict std-only (`[dependencies]` empty) color management crate with linear workflow, ICC v2/v4 Matrix/TRC parser/encoder using exact `s15Fixed16` D50-closed primaries, OCIO 3D-LUT/view transform, atomic request validation, and multi-app acceptance judge. `5 passed, 0 failed` (`clippy` clean), `acceptance --suite self-check` PASS (`output_sha256=11f013687fef0e9105a18bd38644f495cac3b9b0bcee9a45e4a57cdd94405d56`), and `acceptance --suite all-apps` fail-closed (`requires consumer captures`).
- **Workspace verification (`18` crates):** `python -I scripts/forge_merge.py check-deps` (`18 crates, 0 violations`), `cargo clippy --offline --workspace --all-targets -- -D warnings` (`ok`), `broadsword.exe test forge` (`536 passed, 0 failed, 1 ignored`), and `python -I scripts/roadmap_status.py` (`71 nodes: 41 not started, 30 in progress, 0 done`). Note: a transient `gpu::render_matches_cpu` `NoAdapter(Vulkan)` occurred once during workspace parallel test execution and passed cleanly (`10 passed, 0 failed`) on immediate retry and on the full workspace rerun.
- **Concurrent `/teamwork` branch (`feat/tier2-remaining`, Nodes `2.7` + `2.10`):** Still completing Gate 2 review in `worktrees/forge/tier2-remaining`; pending merge on completion.

## 2026-12-06 — Fast dev builds & low-conflict merge workflow (`projects/forge@088d1f1`)

### Working

- **Zero-conflict workspace discovery & fast dev profile (`projects/forge@088d1f1`):** Updated `projects/forge/Cargo.toml` to auto-discover `members = ["core/*", "groups/*/*"]` (zero manifest edits when adding crates), set `[profile.dev]` `debug = "line-tables-only"`, and set `[profile.dev.package."*"]` `opt-level = 2`, `debug = false`. Expanded `projects/forge/.gitattributes` for LF (`*.wgsl`, `*.svg`, `*.toml`, `*.md`, `*.h`) and binary (`*.png`) handling.
- **ADR 0004 checker, scoped test selector, & in-memory merge preflight (`scripts/forge_merge.py`, `scripts/test_forge_merge.py`):** Added `check-deps`, `affected [--base <ref>] [--run]` (delegating clippy/test runs to `build/bin/broadsword.exe`), `preflight` (N-branch `git merge-tree --write-tree` conflict check without touching the working tree), and `merge-batch`.
- **Local Git merge ergonomics:** Enabled `rerere.enabled = true`, `merge.conflictStyle = zdiff3`, and `diff.algorithm = histogram` in local `.git/config` for both `Broadsword` and `projects/forge`.
- **Verified:**
  - `cargo metadata --manifest-path projects/forge/Cargo.toml --format-version 1 --offline --no-deps`: discovers all `15` crates.
  - `.\build\bin\broadsword.exe run forge -- cargo clippy --offline --workspace --all-targets -- -D warnings`: `0` warnings (including `0` workspace manifest warnings).
  - `.\build\bin\broadsword.exe test forge`: `506 passed, 0 failed, 1 ignored` across all 15 crates.
  - `python -I -B scripts/test_lane_dryrun.py`: `25` tests OK; `python -I -B scripts/test_forge_merge.py`: `12` tests OK; `python -I scripts/forge_merge.py check-deps`: `forge deps: ok (15 crates, 0 violations)`.

### Unfinished / Machine gaps

- None for this setup step; all commits in `Broadsword` and `projects/forge` are local only (not pushed).

### Next step

Build new Tier 2+ crates in isolated branches/worktrees, validate batches with `python -I scripts/forge_merge.py preflight <branch...>`, and land cleanly with `merge-batch --verify`.

## 2026-12-06 — Tier 1 shell slice (`1.1`–`1.5`) in `projects/forge`

### Working

- **Node `1.1 Window and input` (`projects/forge@894af42`):** Std-only `groups/shell/window-input` (`6 passed, 0 failed`), Win32 `WindowHost`, `wininput 1` codec, `QpcClock`/`FakeClock`, and pen decoding.
- **Node `1.2 GPU abstraction` (`projects/forge@91438cb`):** Verified and committed `groups/shell/gpu` (`10 passed, 0 failed`; clippy clean). Release `parity.exe` on `NVIDIA GeForce RTX 4050 Laptop GPU` across Vulkan vs DX12: `compute-int` `mismatches=0` (`1,048,576` elements), `compute-float` `ulp_ab=0 ulp_acpu=11 ulp_bcpu=11 max_ulp=16`, `render` `bad_ab=0 (0.000000) bad_acpu=2 (0.000031)`, `--inject-fault` fails with exit `1`.
- **Node `1.3 2D vector renderer` (`projects/forge@1ce7fda`):** Built and committed std-only `groups/shell/vector2d` (`17 passed, 0 failed`; clippy clean). Release `svgcheck` passed `40/40` conformance cases (`conformance: ok backend=cpu cases=40 passed=40`).
- **Node `1.4 Text and fonts` (`projects/forge@aa8eca9`, boundary hardening `projects/forge@1bcf54f`):** Built and committed `groups/shell/text` (`ttf-parser`, `rustybuzz`, `unicode-bidi`; `34 passed, 0 failed`; clippy clean) with self-authored SFNT fixtures and hardened wire decode capacity & UTF-8 span boundaries. Release `textcheck`: 1M-line `scroll` passed (`open_ms=265.74 p50_ms=5.11 p99_ms=7.86 max_ms=9.84 peak_heap_mb=138.80 verify_mismatches=0`), `abi --roundtrip` passed (`1971` bytes, `roundtrip=identical null_handle=rejected`).
- **Node `1.5 UI framework and editor shell` (`projects/forge@5335071`):** Built and committed std-only `groups/shell/editor-shell` (`24 passed, 0 failed`; clippy clean). Release CLI checks:
  - `layout_roundtrip --trees 1000 --seed 1`: `ok trees=1000 bytes_identical=1000 trees_equal=1000 rects_equal=1000` (`--corrupt` exits `1`).
  - `shell_bench --panels 20 --frames 600 --size 1920x1080`: `p50_us=3133 p99_us=4582 max_us=5285` (`--mode-cycle 10`: `mode_switches=60 core_copies=0 p50_us=3225 p99_us=4490 max_us=4885`; `--p99-max-us 1` exits `1`).
  - `plugin_check --deadline-ms 500`: `ok bad=7 refused_or_contained=7 core_valid=yes bad_edits_applied=0 good=ok` (`--expect-refused good` exits `1`).
- **Workspace, ADR 0004, & Roadmap:** `.\build\bin\broadsword.exe test forge` passed across all 15 crates (`506 passed, 0 failed, 1 ignored`); `cargo clippy --workspace --all-targets -- -D warnings` passed with 0 warnings; `cargo metadata` confirmed zero `groups/* -> groups/*` and zero `core/* -> groups/*` edges. Updated `ROADMAP.md` rows `1.1`–`1.5` (`in progress`); `python -I scripts/roadmap_status.py` passed (`roadmap: ok, 71 nodes`).

### Unfinished / Machine gaps

- Interactive desktop/human checks (`1.1` live stylus curve, `1.5` `shell_live` `d13`/`d14` drag-docking) remain open.
- All new commits in `projects/forge` and `Broadsword` are local only (not pushed).

### Next step

Run `shell_live` (`d13`/`d14`) on desktop if interactive verification is desired, or begin wiring `core/*` and Tier 1 `groups/shell/*` capabilities into Tier 2/4 applications.

## 2026-12-05 — Local PC bootstrap, foundation rebuild, and numerics core

### Working

- **Environment & rules:** Bootstrapped `build/bin/broadsword.exe` (`broadsword install`), fetched locked Cargo deps for `render`, added `C:\Program Files\Git\bin` (`bash.exe`) and `Gyan.FFmpeg` 9.1 (`ffmpeg`) to User `PATH`, installed `cargo-sweep v0.8.0`, created `worktrees/`, removed Claude-generated rule folders (`.claude/`, `docs/claude-memory/`, `templates/`, `CLAUDE.md`), and replaced `AGENTS.md` with a concise, tool-agnostic working rules file.
- **Rebuilt `projects/foundation` (Tier 0 std-only):** Implemented, tested, and locally committed nodes `0.2` (`a26acb6`, math + 100k identity fuzz), `0.3` (`4df369d`, slotmap/arena/spatial hash/octree/BVH), `0.4` (`75205bb`, `ThreadPool` + `TaskGraph`), `0.5` (`506e3f5`, `bstext`/`BSBN` + schema migration), `0.6` (`ac6f3b3`, `History` + 10k-edit undo/redo), `0.7` (`db164a4`, Windows C ABI `HotPlugin` shadow-copy reload), and `0.9` (`fceade7`, Chrome Trace JSON + structured `Logger`). `broadsword.exe test foundation` passed `31 passed, 0 failed`; `cargo clippy --offline --all-targets -- -D warnings` passed with 0 warnings.
  - Measured `--release` benchmarks on this PC: spatial hash `72.22x`, octree `26.59x`, BVH `32.89x` closest-hit / `71.19x` any-hit, thread pool `6.48x` at 8 workers (`0.810` efficiency), disabled trace span overhead `2.27x`.
- **Built Node `2.8 Numerics core` (`projects/forge/core/numerics`, commit `604aaa7`):** Std-only dense LA (LU, Cholesky, QR, Jacobi eigen), sparse CSR (CG, BiCGSTAB), ODEs (RK4, RK45, Backward Euler), optimization (Brent, Newton-Raphson, Levenberg-Marquardt), and radix-2 FFT. `cargo clippy --offline -p numerics --all-targets -- -D warnings` passed cleanly and `broadsword.exe test forge` passed across all 10 crates (`415 passed, 0 failed, 1 ignored`).
- **Existing suites & roadmap:** `broadsword.exe test timeline` passed `27 passed, 0 failed`; `broadsword.exe test render` passed `126 passed, 0 failed`; `crash-sim` `tests/pipeline.rs` now passes with `ffmpeg` on `PATH` (562 prior + `pipeline` = all `crash-sim` tests green); `broadsword` Rust tests passed `1006 passed, 0 failed` (including `tests/queue_bash.rs`), and 37/40 `python_tests` passed. Reconciled `docs/nodes/0.2.md`–`0.7.md`, `0.9.md`, and `ROADMAP.md`; `python -I scripts/roadmap_status.py` passes (`roadmap: ok, 71 nodes: 49 not started, 22 in progress, 0 done`).

### Unfinished / Machine gaps

- 3 of 40 `broadsword.toml` `python_tests` still fail: `scripts/test_dev_metrics.py` (needs `state/tasks` dir), `scripts/test_slot_check.py` (1 test fails on Python 3.13 `lstat` mock), and `clients/test_codex_coder.py` (reads the deleted `templates/coder-prompt-codex.md`).
- All new commits in `Broadsword`, `projects/foundation`, and `projects/forge` are local only (not pushed).

### Next step

Review the local commits in `Broadsword`, `projects/forge`, and `projects/foundation`, decide whether to trim/remove the remaining `clients/` / `scripts/` process files (`test_codex_coder.py`, etc.), and pick the next Tier 1/2 milestone (such as `1.1` Window and input or `1.2` GPU abstraction `wgpu`).

## 2026-12-02 — Interior 3D Voronoi cells

## Working

- Node 3.4 has a volumetric shatter in crash-sim, commit `f0b2b0e` on `cursor/interior-voronoi-3d-d9b4`. Pull request: https://github.com/Ryvexuz/crash-sim/pull/29. It is not merged. `ROADMAP.md` was not edited, so the row stays `not started`.
- The `voronoi` line is still version 4, one group, 3 to 16 seeds. A halfspace cut keeps the mesh and closes the hole. The 0.2 m by 0.4 m wall with one corner at y = 1.8 partitions the hull at every halved step from h = 0.01 through h = 0.01/1024. That is the sweep in `tests/voronoi_sweep.rs`. The first commit `13c61d0` refused that wall at h = 0.01/1024.
- On Linux, Rust 1.100.1, the new tests passed. A box matches the analytic inertia. Two cars 30 m apart finish `advance_on_sweep`. A refused shatter rolls back to the pre-step positions.

## Unfinished

- Node 3.4 is not done. The hull fills concavities. Fragment mass is uniform, so the centre of mass is the hull centroid, not the lumped node-mass centre. Spin of the beam model is not transferred. Chunks do not write back onto the nodes. The live pose is Rapier's f32, so the bit match is one process.
- The pull request needs an independent review. Do not merge it from this session.
- The four Linux failures that already fail on main were not fixed: `follow_pair_had_impulse_before_refusal`, `pair_0_7_1_238_stays_above_the_bound`, `penetration_replay_passes_1714`, `rear_end_replay_matches_the_network_run`.

## Failed

- `cargo fmt` on Rust 1.100.1 reformatted unrelated crash-sim files. Those edits were reverted before the commit.
- Broadsword CI for this notes branch failed five Windows `buildsrc` tests about a running `markprobe.exe`. The notes do not touch that code. Main at `9fac2a6` passed that workflow. Those tests were not changed.

## Next step

Review https://github.com/Ryvexuz/crash-sim/pull/29 again. Do not merge until that review approves. The file to resume from is `src/sim/voronoi_solid.rs` in crash-sim at `f0b2b0e`.

## 2026-12-01 — Agent-layer slice

Rewritten 2026-12-01 for the agent-layer slice. The previous snapshot (timeline, same day) is in git history.

## Working

- Node 5.3 has a headless agent session in crash-sim, commit `b9474bf` on branch `cursor/agent-sim-api-358c`. Pull request: https://github.com/Ryvexuz/crash-sim/pull/23. It is not merged.
- `crash-sim agent` is JSON-RPC over stdio. `crash-sim agent --mcp` exposes `scenario_describe`, `sim_run`, `results_read`, `compare_reference`, and `compare_runs`. The contract is `docs/AGENT.md` in that repo, and the note here is `docs/nodes/5.3.md`.
- On Linux, Rust 1.100.1: `cargo test --test agent` 15 passed, `cargo test --lib agent::tests` 1 passed.
- The cube CSV from `sim_run` matches the library `to_csv` for the same `Config`. Comparing `validation/test-a.pulse.csv` with itself scores pass with errors of 0. No Stage 6 margin literal was changed.

## Unfinished

- Node 5.3 is not done. An agent still cannot build a playable level. Wheels, the CFC pulse report, and the rapier solver are not behind these tools.
- The crash-sim pull request needs an independent review. Do not merge it from this session.
- Node 1.8 (timeline) and node 2.5 (graphics v2) are still the previous sessions' open branches. This session did not merge them.

## Failed

- The first push to crash-sim was rejected (403, `cursor[bot]`). Access to `Ryvexuz/crash-sim` was granted and the retry pushed `cursor/agent-sim-api-358c`.
- `cargo fmt` was invoked in a way that reformatted unrelated crash-sim files. Those edits were reverted before the commit. The commit touches the agent session, its tests, the lockfile, and the README section only.

## Next step

Review https://github.com/Ryvexuz/crash-sim/pull/23. Do not merge until that review approves. The file to resume from is `src/agent/mod.rs` in crash-sim at `b9474bf`.

## 2026-12-01 — Timeline waiver, repo split, and glTF directory player

Rewritten 2026-12-01 after the timeline waiver, the timeline repo split, and the glTF directory player. The previous snapshot is in git history.

## Working

- Node 1.8's headless timeline is still tracked at `projects/timeline`. Time is 254,016,000,000 ticks per second. Saved files are unchanged. Lazlo waived nodes 1.5 and 0.6 for the headless view and the local undo stack. What re-opens the waiver is in `ROADMAP.md` under Waivers.
- A ready-to-publish copy of the timeline, with its history, is `publish/timeline.bundle`. It was made with `git subtree split -P projects/timeline`. Nothing was deleted from this repo. The GitHub repository was not created: the GitHub tools on this session are read-only.
- Node 2.5's stale note is corrected. Graphics v2 is on the render repo HEAD, backed up as Broadsword branch `render-master` at `78fd6a3` (PR #1). The evidence row still cites the Lambert path, commit `30c92c4`.
- A directory player for crash-sim's `manifest.txt` (`gltf-replay 1`) is on `cursor/gltf-directory-player-42af`, based on `render-master`. It is not merged.

## Unfinished

- Node 1.8 is not done. There is no window, no codec, no audio device, no C ABI, and no scrub benchmark.
- Node 2.5 is not done. No TAA, bloom, GPU path, captured HDR, or Khronos sample comparison. The crash-sim viewport still draws CSV lines.
- The timeline GitHub repo does not exist yet. `publish/README.md` says how to clone the bundle and push it.
- `broadsword test` cannot run on this Linux VM: the disk query is unimplemented and reports 0 free bytes, so the 20 GB floor refuses every job. Tests were `cargo test --offline`.

## Failed

- Nothing in this session's tests failed at the end. The renderer suite on the player branch was 105 passed, 0 failed. The timeline suite was 27 passed, 0 failed, both in the tracked tree and in a clone of the bundle.

## Next step

Do not merge either PR until an independent review approves and that approval is relayed. The player resumes from `src/dir_play.rs` on `cursor/gltf-directory-player-42af`. The waiver and the bundle resume from `ROADMAP.md` and `publish/README.md` on `cursor/timeline-waiver-split-42af`.

## 2026-12-11 — Stage 6: The Great Acquisition, Consolidation, NeDO & Independent Verification

Added 2026-12-11 at the verified Stage 6 local checkpoint (`Broadsword@cbc2d19` prior to docs; `projects/forge@3f4086e`). Stage 5 commits (`Broadsword@6d6e972` Run `48700912061` and `projects/forge@875d0d4` Run `48700918110`) were pushed and verified green on GitHub Actions CI before Stage 6 began; Stage 6 commits remain local-only pending explicit user push approval.

## Working

- **DINNERBELL & Tech Acquisition Pipeline (`9e8e07a`, `0d6297c`, `589f19e`, `cbc2d19`):** `scripts/dinnerbell.py` (with offline/read-only `--dry-run`) scans `12` sources with zero writes to `C:\Users\setup\Desktop\LL` (`master@93aa30c` untouched) and holds `6` quarantined `UNVERIFIED_DISCOVERY` entries (`docs/dinnerbell_queue.json`). `docs/tech_acquisition_registry.json` (`scripts/tech_acq.py validate`) passes all `16` Section 45 fields + Zero-GPL compliance across `148` candidates (`112` active, `6` rejected; `permissive=129, conditional_lgpl=8, conditional_mpl=4, forbidden=7`; `36` adopted Cargo baseline crates + `10` native packages; est. avoided non-measured range `1007.0--1452.0` eng-months).
- **Tier 1 & Tier 2 Foundational Acquisitions (`ee04b27`, `2cae668`, `e765889`, `a462c00`, `fa52449`, `3f4086e`):**
  - `faer 0.24.4` + `rustfft 6.4.1` in `core/numerics` & `domains/sim/fem::DirectFactor` (`5.80x` dense 512x512 Cholesky, `13.0x` sparse 2000-DOF LLT, `6.5x` warm 1024-pt FFT, FEM linear statics `5.27e-15` rel err).
  - `rkyv 0.8.18 + bytecheck 0.8.3 + lz4_flex 0.14.2` in `core/asset-db` (5k CSR `3.341 ms` write / `0.780 ms` read / `122,054 B`, `11.4x` smaller than text, adversarial bounds tested).
  - `parry3d 0.31.1 + robust 1.2.0` in `core/mesh-kernel` (`27.7x–222.4x` raycast speedup, `25.49 Mpreds/s`) and `meshopt 0.7.0` in `core/adaptive-geom` (`ACMR 2.999 -> 0.627`).
  - `tree-sitter 0.27.2` (`rust`/`python`/`json`) in `code-editor` & `semantic-index` (`321.4 us` avg incremental edit, malformed recovery) and `wasmi 2.0.5` in `platform/nodegraph` (`8` normal/`25` locked crates, `1.50 MB` vs `wasmtime` `107`/`10.80 MB`, fuel/memory/invalid-module traps).
  - `rapier3d 0.36.1` in `domains/physics/rigid-body` (`1,000`-box 240-step `174.71 ms` vs `BuiltinPgs 404.85 ms` = `2.32x`, `386` LOC superseding `3,622` LOC legacy) alongside untouched `crash-sim`.
  - Optional `Intel Embree v4.5.0` (`Apache-2.0`, `39.47 MiB`) in `path-tracer` (`Kitchen_set` `54.36 ms` build / `10.38 Mrays/s`, `7.75x` build & `3.39x` trace vs `StudioBvh`, `51.11 dB` vs HW-RT, `embree_adversarial` 3/3) + Section 30 dielectric absorption/FOV & `raster` WARP `DeviceType::Cpu` routing fixes (`glass` `21.08 dB` / `sil_iou 0.9988`, `Kitchen` 1024spp `23.29 dB`, `16spp+OIDN` `24.01 dB`).
- **Neural Deformable Optimizer — NeDO (`d93c2a1`, `3f4086e`):**
  - Extracted `Apache-2.0` `2026-12-05` weights (`f16`/`f32`/`vecs`, SHA-256 verified, zero PyTorch runtime) + adapted `nedo-strix` WGSL kernels (`F16Subgroup` + `PortableF32`) cleanly into `core/numerics::nedo` (L0 `NedoOptimizer` + `MeshGraphCsr` + `nedo::pilot` non-physics mesh fairing), `platform/gpu::nedo_compute` (L1 `wgpu 24.0.5`), `domains/physics/soft-body::nedo_backend` (opt-in; `Default` & `pure_xpbd_profile()` preserved byte-identical, `hash=0c901646f3943812`), and `domains/sim/fem::nonlinear` (`5x` stretch & `100%` inverted tet recovery). `crash-sim` was explicitly audited and kept excluded.
- **Unified Studio Consolidation (`d525fd0`):** Wired all Stage 6 providers into `core/agent-api::CapabilityRegistry` and `host/desktop-studio::CapabilityPipeline` with honest `Integrated`/`Evaluated` maturity (`0` `ProductionQualified`), passing `forge_merge.py check-deps` (`61 crates, 0 violations`).
- **Independent Verification & Remediation:** Wave 6F (`s6-verify-arch-carbon` + `s6-verify-adv-neon`) caught missing `native_embree_dir` in `crates/broadsword/tests/support/mod.rs::BASE` and a `d3d10warp.dll` FXC `0xc0000005` crash in `nedo_net_f32.wgsl`, plus minor `nedo_compute.rs`/`fem.rs`/`capabilities.rs` accuracy gaps. All fixes were applied (`cbc2d19`, `3f4086e`) and passed independent re-verification (`s6-verify-recheck`): `broadsword test broadsword` `1031/1031` (`44` Python scripts), `verify_swarm.py` `8/8` lanes (`915` passed, `0` skipped, `ok: true`), `native_deps.py status --strict` `10/10` Zero-GPL, `436` Cargo packages Zero-GPL, Vulkan `120/120`, DX12 WARP DXC `107/107`, DX12 WARP FXC `107/107` (`0` crashes), `59.483 GiB` free (`>= 20 GB` floor), `0` stray `target/` dirs. (`broadsword test forge` ran before the final Forge shader/doc commit `3f4086e`: `2375 passed, 0 failed, 3 pre-existing ignored` across all `61/61` crates; recheck verified all `6` touched crates on Vulkan + all `5` GPU/render/soft-body crates on DX12 WARP DXC & FXC after `3f4086e`.)

## Unfinished & Known Gaps

- Visual fidelity gaps observed in `render_evidence_v6/`: washed-out refractive contact shadows beneath glass spheres vs Blender/Mitsuba dark shadow halos, higher 1024spp Monte Carlo noise floor, and waxy 16spp OIDN micro-detail smoothing.
- On RTX 4050 Vulkan without WMMA Tensor Cores (`wgpu 24.0.5` lacks `EXPERIMENTAL_COOPERATIVE_MATRIX`), CPU XPBD still beats GPU NeDO in wall-clock ms on standard `1K`–`45K` sheets; NeDO provides primary advantage on ill-conditioned `100:1` stiffness/nonlinear elasticity and fairing residuals rather than universal frame-time speedup.
- `1.1`/`2.2` physical stylus & `1.10` physical audio loopback hardware calibration remain deferred pending physical hardware; `BSCHAR01` replacement awaits open-licensed `.usd` human topology (`4.3`); Stage 6 commits await user push approval.

## Next step

Request user approval to push verified Stage 6 commits (`Broadsword` `6d6e972..HEAD` and `projects/forge` `875d0d4..3f4086e`) for remote CI verification, then advance into Phase E Studio completion & high-priority physics/render gap closure (`Tier 0` `wgpu` upgrade for NeDO WMMA, caustic/transparent-shadow sampling, open `.usd` character assembly, and DINNERBELL research assimilation).

## 2026-12-12 — Stage 7: Independent Reforging, Security, Consolidation & Scientific Requalification

Executed across Waves 7A–7J + M7 qualification + Repair Rounds 1 & 2 from baseline `Broadsword@8371ca1` / `projects/forge@3f4086e` through `Broadsword@6c6dab6` (+ M7 closeout) / `projects/forge@ab17c48`, leaving `C:\Users\setup\Desktop\LL` strictly read-only untouched at `93aa30c3ca1bd18bc70b66520897517d745bcaa8` and zero remote pushes or unilateral license selections executed. Full scorecards and commit lineage are recorded in `docs/stage7/STAGE7_FINAL_REPORT.md` and `docs/stage7/STAGE7_INDEPENDENT_REVIEW.md`.

## Working

- **Security, Supply-Chain & Brief Provenance (M1a `ad23eca`, M1b `a3a8792`, M1c `f6c928e`, R1 `a0c7b1a` / `601705d`):**
  - Default-off ignored-file checkpoints (`git.rs`) + expanded `is_secret_name` / NTFS ADS blocking; `queue/add.rs` brief provenance (`state/briefs/` / `docs/briefs/` on `main` + `brief_sha256`); `reviewer.rs` & `bench/reviewer/run.py` per-call 32-hex nonce diff fencing, 18 injection patterns, `--risk high` mechanical donecheck & disagreement block, and `scrub::command`; `RollingRedactor` fixed for CRLF chunk boundaries and wired live into `donecheck::pump`, `job/child::tee`, and `job/recorded.rs`; `http/https/ftp/socks5` URL credential scrubbing; `SSH_AUTH_SOCK`/`GIT_AUTHOR_*`/`GIT_COMMITTER_*` allowlist; canonical `install_dir` check (`pause.rs`); fail-closed `cmd_hook` stdin (`main.rs`).
  - Forge `DynLib` deleted `LoadLibraryW` fallback and enforces canonical paths + `SetDefaultDllDirectories`; all 9 native loaders fail closed with zero `PATH`/`WinGet` fallbacks; `desktop-studio::export_media_mp4` switched from bare `ffmpeg` + `libx264` to `NativeLib::Ffmpeg` + LGPL `libopenh264`; `templates/coder-prompt-codex.md` restored (`clients/` `78 -> 0` errors: `216` passed, `0` failed, `1` opt-in canary skip); `scripts/check_licenses.py` enforces Zero-GPL across `324` Forge crates + `10` native bundles (`0` GPL) with same-row notice matching, `cargo metadata` deep manifest coverage, and symlink/NTFS-junction guards.
- **Harness Architecture, Forge Independence & ADR 0005 Consolidation (M2a `041e52d`, M4a `c58d398`/`b505ff1`, M4b `c369782`, M5a `d82aff9`/`d06a957`, M5b-1 `854b301`, M5b-2 `7ee414b`/`1fbac28`, M5c `39a53fc`, M6b `c9c2f1e`/`7c79cb6`, M6c `9dbfbd5`/`2e3be5b`):**
  - Root `crates/broadsword/` extracted `src/lib.rs`, unified `GitCmd` + batched `cat-file`, memoised `scrub::child_env`, wired `affected.rs`/`deprule.rs`, hardened `config.rs` (`Config::default_test_toml()`), added Unix `/proc` + `Group` `process_group(0)` + `-pgid` `kill_tree`, concurrent read-only MCP worker (`mcp.rs`), `sys::commit()` + `slot_gate.rs` commit-charge admission, `build.rs` SHA provenance, and `Tier 0` (68.46 s including `dag-license`). The [M6a audit](docs/stage7/DEVELOPMENT_EFFICIENCY_REPORT.md) separates the warm library subset from the full runs.
  - `projects/forge` decoupled via `forge.toml` + `FORGE_NATIVE_ROOT` (`broadsword.toml` fallback opt-in only via `FORGE_ALLOW_HARNESS_CONFIG=1`), all `35` `#[link(` blocks `#[cfg(windows)]`-gated, `QpcClock` non-Windows hang fixed (`Instant::now()`), `651/651` clean-checkout standalone pass.
  - ADR 0005 consolidation unified primitives onto `core/foundation` (`hash`, `sha256`, `f16`, `json`, `dynlib`, `jobs` poison-tolerant `catch_unwind`), `platform/mediaio`, `platform/window-input::DesktopWindow`, single `platform/gpu::GpuContext` (fixed `nedo_soft_body.rs` `-1073740791` / Vulkan VUIDs; `explicit require_hardware`), `CapabilityProvider` registry (`capability_pipeline.rs` `3,577 -> 756` LOC), split `crash-sim` into `crash-sim-core`/`crash-sim-io`/`crash-sim`/`crash-race` (`0` `syn 1.0` normal deps), fixed Linux lockstep divergence via `libm::tanh` (`0x17f82ea810f0b278` / `0x1355d814ab6aeb0d`), folded `projects/timeline/` and `host/studio-shell/` into `projects/forge` (**`63` crates, `0` DAG violations**), unified edition `2024` / `rust-version = "1.89"` / `[workspace.lints]` (`undocumented_unsafe_blocks = "deny"`), and consolidated root docs into `ROADMAP.md` (71 nodes), `DEVELOPMENT_PLAN.md`, `STATUS.md` (`34 done, 37 in progress, 0 not started`), and `docs/ARCHITECTURE.md`.
- **Scientific Claim Requalification & Benchmark Honesty (M3 `91cfa23`/`d3363d0`, `ab17c48`):**
  - NeDO (`~700 KB` weights) gated behind `core/numerics` `nedo` feature (`default = []`), runtime embedded SHA-256 moved to tests, `minimize_energy_verified` `propose -> verify -> fallback` boundary added (`compute_free_rms` `NaN` masking fixed in `601705d`; Clippy `?` fixed in `ab17c48`).
  - Independent reproduction of Greg's E0/E1 audit confirmed NeDO (`102,531` MACs/vert/iter) loses decisively on CPU against strong classical comparators (`187x–621x` slower on `MeshFairingProblem` vs PR-NCG, `266x–507x` slower on `30x30` quadratics vs CG/`faer` LLT, `37.1x` slower on linear FEM vs `DirectFactor`), stalls near `~1e-7`, shifts `330.6x` under scale (`1.0` vs `1e-3`), and diverges on heavy-tailed graphs without verifier fallback. `18` claims classified in `docs/stage7/SCIENTIFIC_CLAIM_REGISTRY.json`; all `4` SPEC §3.1.4 benchmark families unified in `docs/stage7/STAGE7_BENCHMARK_RESULTS.json` (`20/20` disk hashes match).
- **Qualification & Cold-Start Independent Verification (M2b `a4615c0`, M2c `2027ee3`, M7 `95e46cd`/`e52cd28`, R1 `6c6dab6`/`601705d`, R2 `ab17c48`):**
  - `12/12` selective mutants killed (`100%`), `4` weak assertions/skips hardened, `brief_lint.py` (`116`) & `verify_swarm.py` (`16`) enforce `broadsword-evidence-v1` + hardware vs `WARP` truth.
  - Gate 1 R3 on `projects/forge@ab17c48` + root `6c6dab6` finished **`PASS_WITH_CAVEATS`**: Forge Clippy ratchet `84 <= 84` (`numerics 20 <= 20`), Forge Run 2 **`2,407` passed, `0` failed, `3` ignored** across `63/63` crates (after 1 transient Windows `Access is denied (os error 5)` lock-file contention race in `core/asset-db/tests/watcher_cache.rs:317` on Run 1 that passed `5/5` isolated repeats), Root `941/941` + `46/46` (`1,098`) Python (`3625.81s`) + `0` Clippy warnings, WSL `clients/` `198/198` (`19` skips) & `scripts/` `817/817` (`39` skips; Linux Rust explicitly `BLOCKED`), `0` stray `target/` dirs, `54.63 GB` free (`>= 20 GB` floor). Cold-start Gate 2 (Reviewer Shards 1–4 + Challenger Shards 1 `23558069` & 2 `25ff4f2e`) resolved `76/86` findings (`2 in_progress`, `1 open`, `5 deferred_user_auth`, `2 rejected_with_rationale`).

## Unfinished & Deferred

- **5 User-Authorization Checkpoints (`R1` / `SPEC.md` §6, untouched pending explicit user sign-off):** (1) selecting an outbound BROADSWORD/Forge distribution license (`LICENSE.PENDING_USER_AUTH.md`); (2) any `git push`, remote CI run, or off-machine backup; (3) destructive history rewrite (`git gc --prune=now`) or deleting archival sibling repos (`projects/{foundation,render,crash-sim}`); (4) converting `projects/forge` into an external remote / pinned git submodule; (5) accessing `C:\Users\setup\Desktop\LL` (`93aa30c`) / `TEMPER` / `LARE` or external hardware / `\\EVO-X3` Camry archive.
- **Honest Remaining Technical Backlog:** `REV-HAR-07` (`crates/broadsword/src/` ~220 `Result<_, String>` sites, `Inputs::str`, statics `PENDING`/`GPT_CALL`), `REV-PY-02` (`pyproject.toml`, `scripts/test_review_costs.py`, `move_check.py` `git -z`), `REV-PY-03` (legacy Nov-2026 scripts in `scripts/` & `broadsword.toml`), intermittent Windows `os error 5` lock race (`1/7`) in `asset-db::watcher_cache.rs:317`, `18` legacy Clippy-capped Forge crates (`84` total legacy warnings vs `45` zero-warning crates), and Linux Rust `cargo` execution in WSL Ubuntu (blocked on missing `rustc`/`cargo` installation).

## Next step

Review `docs/stage7/STAGE7_FINAL_REPORT.md` and `docs/stage7/STAGE7_INDEPENDENT_REVIEW.md` for final closeout commit sign-off, and await explicit user authorization before selecting an outbound license (`LICENSE.PENDING_USER_AUTH.md`) or pushing local Stage 6/7 commits to GitHub.
