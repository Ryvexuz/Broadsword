# Broadsword 2.0 Roadmap (`ROADMAP_V2.md`)

**Baseline:** ADR 0005 (`docs/adr/0005-four-layer-dag-and-wrap-first.md`), `[wrap first]` policy, and the post-audit `ROADMAP.md` baseline (`71` nodes: `34 done, 37 in progress, 0 not started`). **Stage 5 Milestone (`2026-12-10`)** passed remote CI (`Broadsword@6d6e972` Run `48700912061`, `projects/forge@875d0d4` Run `48700918110`). **Stage 6 Milestone (`2026-12-11`, verified locally at `projects/forge@3f4086e` & `Broadsword@cbc2d19` + docs, awaiting push approval)**: DINNERBELL + `tech_acq.py` Zero-GPL registry (`148` candidates, `36` baseline crates, `10` native pkgs), Wave 6C/6D acquisitions (`faer`, `rustfft`, `rkyv`/`bytecheck`/`lz4_flex`, `parry3d`, `robust`, `meshopt`, `tree-sitter`, `wasmi`, `rapier3d`, optional `Embree v4.5.0` + Section 30 glass/Kitchen fixes), domain-agnostic Layer 0–2 **NeDO** optimizer acquisition (`2026-12-05` weights, `GpuNedoKernel` Vulkan `F16Subgroup` + `PortableF32` + DX12 WARP DXC/FXC, `nedo::pilot`, opt-in `soft-body`/`fem`), unified `CapabilityRegistry`/`CapabilityPipeline` studio wiring, and independent adversarial verification + FXC/fixture remediation (`verify_swarm.py` `8/8` lanes `915/915` `0` skips, `broadsword test broadsword` `1031/1031` + `44` Python scripts, DX12 WARP DXC & FXC `107/107`).

`ROADMAP.md` continues to track the 71 individual nodes required by `CAPABILITY_ROADMAP.md` and `scripts/roadmap_status.py`. `ROADMAP_V2.md` tracks the dependency-ordered engineering phases (**Phases A–F**) that take Broadsword from the consolidated 4-layer workspace to production capability.

---

## Phase A: Architectural Reset & Consolidation — Verified Done

**Status:** Complete (`projects/forge@d0f6ffc`, root ADR 0005 + `scripts/forge_merge.py` + `ROADMAP.md` audit).

1. **4-Layer Acyclic DAG (`ADR 0005`, superseding `ADR 0004`):**
   - **Layer 0 — `core/*` (`9` crates):** `adaptive-geom`, `agent-api`, `asset-db`, `foundation`, `live-link`, `mesh-kernel`, `numerics`, `reflect`, `scene`. `core/foundation` is the strict **L0 bedrock** with zero internal or external dependencies.
   - **Layer 1 — `platform/*` (`10` crates):** `audio-device`, `color`, `editor-shell`, `gpu`, `mediaio`, `nodegraph`, `text`, `timeline`, `vector2d`, `window-input`.
   - **Layer 2 — `domains/<domain>/*` (`40` crates across `12` domains):** `audio`, `cad`, `dev`, `eda`, `game`, `geo`, `image`, `media`, `model`, `physics`, `render`, `sim`. Cross-domain Cargo dependencies are forbidden; domains communicate through `core/*`, `platform/*`, or `host/*` composition.
   - **Layer 3 — `host/*` (`2` crates):** `desktop-studio`, `studio-shell`.
2. **Non-Destructive Repo Consolidation (`projects/forge`):**
   - `projects/foundation` (`main`) -> `projects/forge/core/foundation` (`b391a6f`)
   - `projects/render` (`master`) -> `projects/forge/domains/render/render` (`c3d31a1`)
   - `projects/crash-sim` (`main`) -> `projects/forge/domains/physics/crash-sim` (`3198ebe`)
   - `groups/*/*` -> `platform/*`, `domains/*/*`, `host/*` (`d0f6ffc`)
   - Standalone `projects/foundation`, `projects/render`, and `projects/crash-sim` remain intact and read-only on disk for `ROADMAP.md` commit provenance and rollback safety. `projects/timeline` remains tracked at the root repository.
3. **Automated Dependency & Cycle Gate:**
   - `scripts/forge_merge.py check-deps` (`61` crates, `0` violations) enforces layer rules, `core/foundation` zero-dependency L0 isolation, workspace containment, and DFS acyclicity. `crates/broadsword/src/deprule.rs` provides `Rules::four_layer_dag` alongside preserved `Rules::shipped()`.
4. **Formal `[wrap first]` Policy & `ROADMAP.md` False-Green Audit:**
   - Adopted `[wrap first]` per ADR 0003 Option B2 for mature C/C++ engines instead of `std`-only re-implementations.
   - Downgraded 20 false-green `done` nodes (`1.11`, `3.11`, `3.12`, `3.15`–`3.26`, `4.8`, `5.1`–`5.4`) to `in progress` (`34 done, 37 in progress`) and closed the stale 2026-12-01 waiver on `0.6`/`1.5`/`1.8`.
   - Retained `1.9` (`mediaio`) as `done` based on real `exr`/`png`/`zune-jpeg` codecs and real `ffmpeg 9.1` 4K H.264 playback, while scheduling its C-ABI upgrade below.

---

## Phase B: Core Bedrock Deduplication & Real `[wrap first]` Native Layer

**Status:** Phase B.1, Wave B2-a, & Wave B2-b **Verified Done** locally (`projects/forge@9cd4658`, root `Broadsword@19611a7`; Wave B2-b CI gates updated locally in `projects/forge@2789a94` — Option 1 CI already green on `7056576`/`b307df5`, Wave B2-b push pending user approval).
**Goal:** Eliminate duplicated foundational primitives inside `projects/forge` and establish the shared `shared/native/` + `broadsword.toml` FFI/ABI layer (`foundation::dynlib::DynLib`, `native_deps.py`) so `platform/*` and `domains/*` wrap proven engines instead of `std`-only approximations.

1. **Core Bedrock Deduplication onto `core/foundation` (`0.2`, `0.3`, `0.9`) — Verified Done (`projects/forge@644c130`):**
   - Extended `core/foundation` (`7070518`, strictly `std`-only) with exact-order math/spatial/transform/undo/tracing APIs plus `native.rs`, and migrated `core/mesh-kernel`, `core/scene`, `domains/render/render`, `domains/physics/crash-sim`, `domains/physics/soft-body`, and `domains/cad/assemblies-drawings` (`f91432f`, `83ef5ff`).
   - Preserved byte-identical `crash-sim` default CSV outputs and `render` golden images across migration (`2,172` -> `2,187` Forge tests passing, `0` DAG violations).
2. **Native Artifact & Binding Infrastructure (`shared/native/` + `broadsword.toml`, ADR 0003 Option B2) — Verified Done (`Broadsword@e34262a`):**
   - Added `native/manifest.toml`, `scripts/native_deps.py`, `scripts/test_native_deps.py`, and relative `native_*` config keys validated by `crates/broadsword/src/config.rs`, enforcing SHA-256 verification, relative path containment, dynamic-only unmodified LGPL, and **zero GPL linking**.
3. **Target `[wrap first]` FFI/ABI Crates & Upgrades:**
   - **Wave B2-a — Verified Done (`projects/forge@3a38f06`):**
     - **FFmpeg C ABI** (`ffmpeg-lgpl` `9.1-15-gf808c539ae`, LGPL-3.0-or-later dynamic) -> `platform/mediaio` (`1.9` upgrade, `085bdfd`): in-process dynamic C-ABI loader (`avutil`/`avcodec`/`avformat`/`swscale`), hard `--enable-gpl` guard, bit-exact `ffv1` `.mkv` `VideoFrame` round-trip.
     - **CLAP** (`1.2.11`, MIT C ABI) -> `domains/audio/audio-dsp` (`2.7`, `97d7737`): ABI layout verified against `<clap/clap.h>`, `clap.audio-ports`/`clap.params`/`clap.state`/events, real C-compiled `.clap` DLL dynamic round-trip.
     - **LLDB / DAP** (`lldb-dap` `23.1.7-llvm-mingw-20261202`, Apache-2.0-with-LLVM-exception) -> `domains/dev/debugger-profiler` (`3.25`, `0620cfb`): real piped `lldb-dap.exe` DAP client verified E2E with DWARF breakpoint, stack trace, locals, and teardown.
   - **Wave B2-b — Verified Done Locally (`projects/forge@9cd4658`, root `Broadsword@19611a7`):**
     - **Shared `DynLib` & Provisioning (`projects/forge@fe8d843`, `9cd4658`, `2789a94`; root `19611a7`):** Added cross-platform `foundation::dynlib::DynLib` (deduplicating `mediaio`), fixed `[crate]` `broadsword.toml` shadowing in `NativeLocator`, and upgraded `native_deps.py` for `.tar.zst`/`.conda` multi-component SHA-256 bundles + zero-GPL verification (`7/7` staged, `test_native_deps.py` `13/13`).
     - **OpenColorIO (`2.6.0-3`, BSD-3-Clause)** -> `platform/color` (`1.11`, `eced01f`): Exception-safe `ocio_c_bridge.dll` (`29` exports, `clang++ 23.1.7`) + `!Send`/`OcioStaticCpuProcessor`, `ocio_native` `6/6` (`8.417e-7` max abs err vs `f64`/`ociowrite.exe`, 4K ACES 2.0 `13.90 MPix/s` 8T). Note: `ocioconvert.exe` lacks `OpenEXR`/`glut` runtime DLLs.
     - **OpenCASCADE (`8.0.2-novtk`, LGPL-2.1-only dynamic)** -> `domains/cad/brep-kernel` (`3.10`, `d6b282d`): `broadsword_occt.dll` (`vswhere` MSVC `14.52.37025`, 18 OCCT libs) + `mesh-kernel` watertight tessellation + AP214 STEP round-trip (`35/35`, `occt_native` `4/4`).
     - **PROJ (`9.9.0`, MIT) & GDAL (`3.13.3`, MIT/X + dynamic-lgpl `geos`/`libiconv`)** -> `domains/geo/gis-core` (`3.24`, `7d0a756`): Dynamic `proj_9.dll` + `gdal.dll`, `proj_geod` parity, `1024x1024` `GDALWarp` bilinear (`9.06 MPix/s`), GeoPackage/GeoJSON round-trips (`11/11`, `proj_gdal_native` `5/5`).
     - **OpenUSD (`openusd 0.9.0`, MIT / schema `TOST-1.0`)** -> `core/scene` (`2.4` upgrade, `ead430f`): Pure-Rust USD/.usdc/.usdz composition + `UsdShade`/`UsdSkel` + `Send+Sync` `UsdSceneSnapshot` (`57/57`, `openusd_bridge` `4/4`). Head-to-head vs Pixar `pxr.Usd 26.11`: exact `Kitchen_set` & complex-composition parity (`5.116e-13` matrix diff, `0` issues across 30 `UsdValidation` validators), while `~2.6x–4.2x` slower than Pixar C++ and lacking Hydra/MaterialX/`plugInfo`.
   - **CI Status:** Option 1 CI passed on exact SHAs (`forge@7056576`, `Broadsword@b307df5`); Wave B2-b CI workflow (`build_bridge.py` + 7 non-skip native suites) is updated locally in `projects/forge@2789a94` and awaiting push approval.

---

## Phase C: Platform & Shell Integration

**Status:** Software, GPU Swapchain & Platform Service Integration **Verified Done** locally (`projects/forge@03a6572`, unpushed); Live Physical Hardware Calibration (`1.1`/`2.2` physical stylus, `1.10` physical audio loopback) remains open pending physical hardware.
**Goal:** Turn `platform/*` from standalone verified libraries into live, hardware-backed platform services consumed by domain engines and studio hosts.

1. **Real GPU Surface, Multi-Window & Shell Hosting (`1.1`, `1.2`, `1.5`) — Verified Done Locally (`6a787fb`, `359ee03`):**
   - Added `platform/gpu::SurfacePresenter` (`wgpu::Surface` Win32 HWND swapchain via `wgpu::rwh` + explicit `gdi-fallback`), and integrated `platform/text`, `platform/vector2d`, `platform/editor-shell`, and `platform/window-input` into `host/desktop-studio` (`127/127` Vulkan RTX 4050, `28/28` DX12 WARP). Multi-window tear-off docking and live interactive release display profiling remain Phase D/E follow-ups.
2. **Live Hardware I/O Calibration (`1.1`, `1.10`, `2.2`) — Open Pending Physical Hardware:**
   - Software `WM_POINTER*`/`window-input::pen` scaling and `LatencyRecorder` integration are wired (`desktop-studio` `28/28`), while physical stylus/tablet pressure/tilt calibration (`1.1`), Krita tablet stroke-lag parity (`2.2`), and physical audio loopback 1-hour soak (`1.10` in `platform/audio-device`) remain unverified without attached physical tablet/audio-loopback hardware.
3. **Platform Service Wiring (`1.7`, `1.8`, `0.6`) — Verified Done Locally (`b474600`, `116/116`):**
   - Unified `platform/timeline::edit::UndoStack` (`1.8`) and `platform/nodegraph::history::History` (`1.7`) onto shared `core/foundation::undo::History` (`0.6`), added `EvalMetrics` (`nodes_evaluated`, `cache_hits`, `elapsed_us`), and preserved host/C-ABI compatibility (`check-deps` 0 violations). Domain-side nodegraph consumers remain Phase D (`3.15`, `3.22`, `3.6`).

---

## Flagship Vertical Slice Selection (`R3`) & Phase D DCC/Render Kickoff

**Policy Decision:** With Phases A+B+C verified on both local hardware and remote Windows CI (`projects/forge@069e1e4`, `Broadsword@2624e22`), **DCC/Render** is selected as the flagship Phase D/E vertical slice, built strictly over shared `core/*` and `platform/*` capabilities (`UsdBackend`, `asset-db`, `color::ocio_lut`, `gpu::compute_rt`, `mediaio::exr`).

**Verification Classification Discipline:** Broadsword distinguishes six maturity levels: **Implemented**, **Software Verified**, **Simulated Hardware Verified** (DX12 WARP `106/106`), **Physical Hardware Verified** (deferred for `1.1`/`2.2` physical stylus & `1.10` physical audio loopback), **Independently Validated** (Mitsuba `3.9.1`, Pixar `pxr.Usd 26.11`, OIDN `2.5.1`, Visual Evaluator `23/70` vs `60/70` Ref), and **Production-Qualified**.

---

## Phase D: Domain Engine Productionization

**Goal:** Replace standalone `std`-only domain prototypes with real engines wired to `core/*`, `platform/*`, and Phase B `[wrap first]` libraries.

**Verified Audit Remediation, Security/License Hardening, LL Cross-Research & Stage 2–3 Progress (`projects/forge@8ba97b5`, root local `Broadsword` — Stage 0 pushed commits: `Broadsword@ec4661a` remote CI green `48386872406`, `projects/forge@e245337` remote CI failed `48386863678` -> DX12 WARP root cause fixed locally in `5ce3382`/`8ba97b5`, unpushed):**
- **Audit Remediation & Native Integrity (`add9200`, `266af81`, `1fa8f0a`, `6bde8cf`):** Fixed `audio-device` `SpscRing` `Sync`/lifecycle ordering, parallel YUV `&mut` aliasing, PNG 1/2/4-bit `Grey` expansion, `brep-kernel` `MAX_ARG_DEPTH = 64` + scale-relative tolerances, `lldb-dap-23.1.7` GPL/cross-arch sanitization (`2,497` files stripped, `0` GPL across `shared/native/`), `scrub.rs` fail-closed redaction, Windows Job Object enforcement, `queue_train` `TrainPermit` commit-limit fix (`1,018` Broadsword tests + `41` Python scripts passing), and optional `OIDN 2.5.1` (`Apache-2.0`, `79.26 MB`) staging + `DenoiserSelector`.
- **Capability Honesty, Simulation & LL Transfer (`0b652c0`):** Logged `0/40` `domains/*/*` crates wired into `host/desktop-studio` (`26` isolated libs, `soft-body` final-pass projection caveat); fixed `--package-game` to export authored scenes + `export_manifest.json`, eliminated fabricated `studio-shell` triangle/stub indicators, added `fluids` SPH continuity/FLIP sensitivity checks, implemented `crash-sim` ISO 18571/CORA scoring + `ImplicitEuler` Check 5.4 regression + Accent/Rio powertrain/unloading diagnostic prototype (`1,015 passed`), and verified an LL-inspired `asset-db` Dense CSR + Epoch + Sparse Overlay prototype (`11.80x` faster, `79x` less RSS at `100K` x `64` branches).
- **DX12 WARP CI Fix, Live OIDN 2.5.1 & `BSCHAR01 v5` (`5ce3382`):** Eliminated DX12 WARP `exit code 2173` (`wgpu-core` `CLEANUP_WAIT_MS` timeout / `-Od` megakernel stall) via portable `DynamicDxc` discovery + `WARP_EXEC_LOCK` (`8/8` `compute_rt` & `5/5` `dcc_integration` on both DXC and FXC WARP), wired live `OIDN 2.5.1` CUDA/CPU into `path-tracer`/`studio-render`, improved `Kitchen_set` framing/denoising (`30.89 dB`, noting OIDN micro-grain smoothing), and advanced `BSCHAR01 v5` (`23/70 -> 28/70` vs `60/70` Ref). Total `test forge`: `2,296 passed, 0 failed, 3 ignored`.

**Verified Wave 1–4 Shared Foundations & DCC/Render Progress (`projects/forge@e245337`, root `Broadsword@b8d67b8` + docs — Wave 1 `5d49b24`/`3766fe6` remotely CI-green; Waves 2–4 local-only):**
- **Optional OpenUSD 26.08 & Pure-Rust Optimization (`core/scene`, `2.4` upgrade):** Added optional headless `conda-forge::openusd 26.08` staging (`142.59 MB`, 96 PE DLLs ZERO GPL/LGPL, `native/manifest.toml` `optional = true`), `UsdBackendSelector`, and optimized `openusd_bridge.rs` (`Kitchen_set.usd` `1169.74ms -> 485.52ms` = `2.41x`; live `PixarNative` parity verified).
- **Shared GPU Materials, HW Ray Query & 3D LUTs (`platform/color`, `platform/gpu`):** Added `GpuTextureAtlas` (mipmaps/sRGB/HDR, tangent-space normal/roughness/metallic/AO/opacity), Skin Burley SSS, Eye cornea/iris, Hair dual-lobe scattering, Cloth Charlie sheen, 2D-CDF HDRI, AOVs, reusable `RayQueryService`, and RTX 4050 `VK_KHR_ray_query` (`670.98 Mrays/s` Cornell, `105.31 Mrays/s` 512x512 textured, automatic DX12 WARP `ComputeBvh` fallback).
- **Shared Denoising, Upscaling, 4K$\rightarrow$32K Out-of-Core Tiled Engine & Visual Eval (`platform/mediaio`):** Added `JointATrousDenoiser`, live-verified `OIDN 2.5.1` wrapper (`39.12 ms` CUDA / `206.07 ms` CPU), `EnhancementEngine` (`Lanczos3`/`Mitchell`/`EdgeDirected`, `FaithfulReconstruction` no-hallucination guard), out-of-core `4K->32K` (`604 MPix`) streaming in `24.35 s` at `99.5 MiB` RSS, and `visual_eval.rs` (`PSNR`, `MS-SSIM`, `CIEDE2000`, `GradSim`, `IoU`).
- **DCC/Render Vertical Slice, Mitsuba Baseline & Interactive Viewport (`path-tracer`, `studio-render`, `desktop-studio`, `editor-shell`):** Re-rendered `Kitchen_set` (`1,073.11 Mrays/s` HW-RT denoised = `14.80x` over BVH, `+3.10 dB` denoiser gain), benchmarked feature-matched against `Mitsuba 3.9.1`, improved `BSCHAR01` visual fidelity (`13/70` $\rightarrow$ `23/70` vs `60/70` Ref across 4 iterations with `max_cloth_skin_penetration_m = 0.0`, candidly logging remaining facial patch, polygonal braid, bodice, and denoiser-blotch gaps), and integrated progressive `LiveViewportEngine` (`5.878 ms` 1-spp @ 1280x720, `0.221 ms` TLAS refit) + decoupled `BackgroundComputePool`.
- **Reliability, Perf & Housekeeping Governance:** Fixed queue-lock `kill_tree` race (`30/30` + `20/20` stress passes), sped up `test forge` `-26.0%` (`2276.79s -> 1684.09s` via `[profile.dev.package.crash-sim] opt-level = 2`), removed empty `projects/crash-sim/target`, and integrated `cargo-sweep` + Cargo `1.100` unit-cache auditing into `scripts/housekeeping.py` (`test_housekeeping.py` `9/9`).

**Verified Stage 4 Integrated Capability, Physical Fidelity, LL Transfer & External Validation (`projects/forge@27bf90d`, root `Broadsword@9755e2b` + docs — `Broadsword@b93f203` Run `48460282568` & `projects/forge@98d020a` Run `48467832827` remotely CI-green; subsequent Stage 4 commits local-only pending push approval):**
- **`desktop-studio` Wiring & Standalone Packaging (`27bf90d`, `bf4d923`, `61` crates `0` violations):** Wired `brep-kernel`, `fem`, `eda-pcb`, `rigid-body`, `path-tracer`, `mediaio`, `scene`, and `agent-api` into `host/desktop-studio` `CapabilityPipeline`; added `live_link::SpatialFrame` typed units (`mm`/`Z-up` <-> `m`/`Y-up`); stripped L0 mocks from `core/agent-api/src/headless.rs` (`7/7`); wired CAD cross-section/material/`part_id` end-to-end into `fem` (`[100,20,20]` vs `[100,20,40]` mm `8x` stiffness negative control); and shipped standalone `broadsword-game.exe --manifest` execution verified with `broadsword-studio.exe` absent (`35/35` `desktop-studio`). Legacy `--export-deliverables` helpers remain open.
- **LL Production Graph Transfer & `SlotEpoch` Retirement (`bf4d923`, `4a36614`):** Integrated `AssetSlot`/`EdgeAdj`/TLS `EpochMark`/`snapshot_packed_graph()`/`O(V+E)` Kahn load into `core/asset-db` (`16/16`) and `IncrementalHierarchy` into `core/scene` (`61/61`), backed by fair `100K`/`1M` strong baselines (`PackedOverlay` wins sparse counterfactuals & star-hubs; `SlotGraph` wins `50%` churn & `8R/2W` concurrency). Independently confirmed LL A8 `SlotEpoch` retirement via `transport_bench` (`SlotEpochV4` `12.1x–467.2x` worse `p50`, `2.51x–9.52x` worse `p99`) and packaged `W1`–`W6` baselines (`run_all.py` `6/6`).
- **Rendering, External Baselines, OpenUSD & `BSCHAR01` Decision (`c7fc8a1`, `#433`):** Gated CPU BVH2 build (`bvh_prep_ms = 0.000` on Vulkan HW-RT), added persistent `RenderSession`, benchmarked equal-budget/equal-quality against **Blender `5.3.1` Cycles OPTIX** (`38.62 dB` Cornell, `37.14 dB` `16spp+OIDN` Kitchen) and **Mitsuba `3.9.1` CUDA** (`6.3x–7.5x` faster `1024spp` Kitchen trace vs OPTIX), confirmed bit-identical `PureRust`/`PixarNative` OpenUSD parity (`preferred_usd_policy()` prefers `PixarNative`), and **formally retired `BSCHAR01` procedural trig-cage iteration** after `v6` regressed **`28/70 -> 22/70`** (`#433`) — pivoting next character work (`4.3`) to open-licensed artist `.usd` human topology.
- **Physics, Security & Process Simplification (`ae7ebeb`, `c5a621d`, `4a36614`, `9755e2b`):** Added geometry-driven 6-DOF `crash-sim::structural` (`r=0.9018`/`0.9343`, zero Test B tuning, ISO `0.5571`/`0.5629` candidly below `0.75` research target pending shell elements) + `soft-body` pure-XPBD ablation (`6.56e-9 m/s`); metered failed & MCP OpenAI API spend; pruned completed `refs/broadsword/*`; archived 20 obsolete Nov-2026 scripts; rebuilt & passed `broadsword.exe test forge` (**`2,310 passed, 0 failed, 3 ignored`** incl. all 8 native suites `39/39, 0 skipped`).

1. **CAD & Fabrication (`domains/cad/*`, `domains/eda/*`):**
   - `3.10` `brep-kernel` backed by OpenCASCADE (STEP round-trip verified in external CAD).
   - `3.11` `parametric-cad` wired to `constraint-sketch` (`2.9`), `brep-kernel` (`3.10`), and `core/foundation` `History` (`0.6`) with topological naming.
   - `3.12` `assemblies-drawings` wired to `parametric-cad`/`brep-kernel` and `platform/vector2d` (`1.3`) for real 3D assembly mates and DXF views.
   - `3.13` `cam` wired to `brep-kernel` (`3.10`) with external third-party G-code simulation sign-off.
   - `3.14` `eda-pcb` validated against external online Gerber fab DRC checks.
2. **Media & Audio (`domains/media/*`, `domains/audio/*`):**
   - `3.15` `compositor` wired to `platform/nodegraph` (`1.7`), `domains/image/raster` (`2.1`), and `platform/color` (`1.11` OCIO).
   - `3.16` `nle` wired to `platform/timeline` (`1.8`) and `platform/mediaio` (`1.9` FFmpeg C ABI) for real 4K decode/scrub/encode delivery.
   - `3.17` `motion-graphics` wired to `platform/timeline` (`1.8`), `platform/vector2d` (`1.3`), and scripting (`0.8`).
   - `2.7` `audio-dsp` + `3.18` `daw` wired to `platform/audio-device` (`1.10`), `platform/timeline` (`1.8`), and CLAP/VST3 plugins.
3. **Simulation, Numerical Computing & Geo (`domains/sim/*`, `domains/geo/*`):**
   - `3.19` `fem` wired to `core/numerics` (`2.8`) and `core/mesh-kernel` (`2.3`) for real 3D tet meshing and elasticity/thermal/modal solves.
   - `3.20` `cfd` wired to `core/numerics` (`2.8`) and `core/foundation` job system (`0.4`).
   - `3.21` `multiphysics` wired to `fem` (`3.19`) and `cfd` (`3.20`) via weak-form coupled PDEs.
   - `3.22` `block-sim` wired to `platform/nodegraph` (`1.7`) and `core/numerics` (`2.8`).
   - `3.23` `matrix-lang` wired to `core/numerics` (`2.8`), scripting (`0.8`), and `platform/vector2d` (`1.3`).
   - `3.24` `gis-core` wired to PROJ/GDAL, `core/foundation` spatial indices (`0.3`), and `platform/vector2d` (`1.3`).
4. **Developer Tooling (`domains/dev/*`):**
   - `3.25` `debugger-profiler` wired to `domains/dev/code-editor` (`2.10`), `core/foundation` tracing (`0.9`), and LLDB/DAP.
   - `3.26` `semantic-index` wired to `code-editor` (`2.10`) and compiler-accurate `rust-analyzer`/LSP semantics.
5. **3D Creation, Imaging & Physics Wiring (`domains/model/*`, `domains/physics/*`, `domains/render/*`):**
   - Wire `destruction` (`3.4`) directly to `rigid-body` (`3.1`) and `mesh-kernel` (`2.3`), and wire `procedural-geometry` (`3.6`) directly to `platform/nodegraph` (`1.7`) and `core/mesh-kernel` (`2.3`).
   - Address procedural vs. production-asset capability gaps documented in `evidence/character_blind_review.md` (`13/70` vs `60/70` blind review) via real artist/OpenUSD asset ingestion, shader/material parity, and GPU path-tracing scalability rather than ad-hoc procedural character meshes.

---

## Phase E: Studio Presets & End-to-End Workflows

**Goal:** Deliver real multi-domain Studio applications (`4.1`–`4.11`) on top of Phase D domain engines inside `host/studio-shell` and `host/desktop-studio`.

- **`4.1` Game runtime & `4.2` Game editor:** Portable playable build verified on a second PC; complete EVOLUTION/Habit level authored end-to-end inside Broadsword.
- **`4.3` DCC Studio & `4.4` Image and Texture Studio:** End-to-end hero character/asset modeling, sculpting, texturing, rigging, animation, and rendering.
- **`4.5` CAD Studio & `4.10` EDA Studio:** Designed mechanical part 3D-printed or milled (`3.10`–`3.13`); manufactured PCB verified working (`3.14`).
- **`4.6` Media Studio & `4.7` Audio Studio:** Delivered 4K graded/composited video with mixed multitrack soundtrack (`3.15`–`3.18`).
- **`4.8` Sim and Analysis Studio:** `domains/sim/sim-studio` upgraded from a prototype runner to execute the real Phase D `fem`/`cfd`/`multiphysics`/`block-sim`/`matrix-lang` engines.
- **`4.9` Dev Studio:** Self-hosting Broadsword development inside Broadsword (`2.10`, `3.25`, `3.26`).
- **`4.11` Geo Studio:** Printed topographic map and real terrain feeding into the game engine (`3.24`).

---

## Phase F: Unified Asset DB, Live Link & Agent Orchestration

**Goal:** Deliver real cross-studio Tier 5 integration (`5.1`–`5.4`) across production Phase E studios.

1. **`5.1` Unified Asset Database:** Content-addressed disk persistence (`bsdb-v1`), `AssetWatcher` change polling, cross-domain `DerivedCache` (`75.0%` physical blob dedup), `ProvenanceRecord`, advisory `.lock`, and WAL crash recovery verified in `core/asset-db` (`14/14`) and `desktop-studio`; OS kernel watcher hooks and remaining non-DCC studio wiring (`4.5`–`4.11`) remain open to complete `5.1`.
2. **`5.2` Live Link and Round-Trip:** Real CAD (`3.10`) -> FEM (`3.19`) -> Game (`4.1`/`4.2`) physical round-trip preserving material/mass/safety-factor state.
3. **`5.3` AI Agent Layer & `core/agent-api` Evaluation:** Versioned `CapabilityRegistry v1` and headless `AgentSession` request/response protocol across 8 domains verified in `core/agent-api` (`7/7`); evaluating splitting or keeping orchestration in `host/*` once agents drive all Phase E studios (`4.1`–`4.11`).
4. **`5.4` Studio UI Shell:** Unify `host/studio-shell` and `host/desktop-studio` over real Phase D/E studios so switching `Model -> Paint -> Engine -> Edit` preserves live GPU/asset/undo context with zero core copies.

---

## Stage 6: The Great Acquisition & NeDO Integration — Verified Locally (`projects/forge@3f4086e`, unpushed)

1. **Automated External Discovery & Zero-GPL Gate:** `scripts/dinnerbell.py` (`--offline --dry-run`) + `scripts/tech_acq.py` manage `148` external candidates across 16 domains (`129` permissive, `8` conditional LGPL, `4` conditional MPL, `7` flagged GPL/NC = `6` rejected + `1` `SuiteSparse` subset audit), enforcing zero GPL linkage and quarantining `6` unverified `LL@93aa30c` discoveries (`0` edits to `LL`).
2. **Tier 1 & Tier 2 Production Library Adoption:** Integrated `faer 0.24.4`, `rustfft 6.4.1`, `rkyv 0.8.18 + bytecheck 0.8.3 + lz4_flex 0.14.2`, `parry3d 0.31.1`, `robust 1.2.0`, `meshopt 0.7.0`, `tree-sitter 0.27.2`, `wasmi 2.0.5`, `rapier3d 0.36.1`, and optional `Intel Embree v4.5.0`, plus unified `CapabilityRegistry` (`core/agent-api`) and `CapabilityPipeline` (`host/desktop-studio`) invocation (`61` crates, `0` ADR 0005 DAG violations).
3. **Reusable Neural Deformable Optimizer (`NeDO`):** Acquired `Apache-2.0` `2026-12-05` checkpoints and adapted `nedo-strix` WGSL kernels (`F16Subgroup` + `PortableF32`) into L0 `core/numerics::nedo` (incl. non-physics mesh fairing pilot), L1 `platform/gpu::nedo_compute` (`wgpu 24.0.5`, DX12 WARP DXC & FXC clean), and L2 opt-in `soft-body` / `fem::nonlinear` solvers while preserving `PureXPBD` (`Default`) and `crash-sim` unchanged. Future `wgpu` upgrades can enable Tier-0 `WmmaCoopMat` for faster GPU cloth steps alongside resolving remaining glass shadow-halo and 1024spp path-tracer variance gaps.
