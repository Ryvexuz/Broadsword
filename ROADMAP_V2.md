# Broadsword 2.0 Roadmap (`ROADMAP_V2.md`)

**Baseline:** ADR 0005 (`docs/adr/0005-four-layer-dag-and-wrap-first.md`), `[wrap first]` policy, and the post-audit `ROADMAP.md` baseline (`71` nodes: `34 done, 37 in progress, 0 not started`).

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

**Verification Classification Discipline:** Broadsword distinguishes four maturity levels: **Software Verified**, **Simulated Hardware Verified** (DX12 WARP `71/71`), **Physical Hardware Verified** (deferred for `1.1`/`2.2` physical stylus & `1.10` physical audio loopback), and **Production-Qualified**.

---

## Phase D: Domain Engine Productionization

**Goal:** Replace standalone `std`-only domain prototypes with real engines wired to `core/*`, `platform/*`, and Phase B `[wrap first]` libraries.

**In-Progress Verified Foundations & Flagship Vertical Slice (`projects/forge@5d49b24`, root `e77c467` — local-only):**
- **OpenUSD Abstraction (`core/scene`, `2.4` upgrade):** Added backend-agnostic `UsdBackend` (`PureRustUsdBackend` default + opt-in `PixarNativeUsdBackend` C-ABI `bsw_usd_c_abi.h`), extracted camera/light/shader/Skel data, and benchmarked 13 criteria against `conda-forge` `openusd 26.08` C++ and PyPI `pxr.Usd 26.11` (`62/62` tests).
- **Shared Color LUT & GPU Compute Path Tracing (`platform/color`, `platform/gpu`):** Added `ocio_lut` (`33^3`/`65^3` `Log2Shaper` HDR 3D LUTs) and `compute_rt` (BVH2, GGX, NEE+MIS, thin-lens DoF, Dome+Sun, 3D LUT pass) verified at `236.37 Mrays/s` (Vulkan RTX 4050) and `71/71` on DX12 WARP.
- **Persistent Content-Addressed Assets & Cleanliness (`core/asset-db` `5.1`, `brep-kernel`, `gis-core`, `character-assets`):** Added FIPS 180-4 SHA-256 `save_to_dir`/`load_from_dir` (`bsdb-v1`), eliminated the pre-existing `numerics` unused-dep warning, and deduplicated crate-local config discovery loops.
- **DCC/Render Flagship Slice (`domains/render/{path-tracer, studio-render}` `3.5`):** Wired shared `foundation`, `scene`, `color`, `gpu`, and `mediaio` (`exr`/`png`), added `ThinLensCamera` + 2D-CDF `EnvironmentMap` + headless CLI (`--usd`, `--backend`, `--color-pipeline ocio-aces2`, `--exr`, `--json-report`), and demonstrated `137.497x` GPU speedup on `Kitchen_set.usd` (`462.6 ms`, `42.952 dB` PSNR) and `39.064x` on `BSCHAR01` (`569.6 ms`, `62.699 dB` PSNR). GPU 2D texturing, GPU random-walk SSS, GPU denoising, and alpha cutout remain queued before Production-Qualified sign-off.
- **Storage Governance:** Added `scripts/housekeeping.py` + `scripts/test_housekeeping.py` (`8/8` in `broadsword.toml`), auditing logical & allocated bytes and reclaiming `1.828 GiB` safely.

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

1. **`5.1` Unified Asset Database:** Content-addressed disk persistence (`core/asset-db/src/{sha256.rs, store.rs}`, `bsdb-v1`) verified in Phase D kickoff (`8/8`); live OS file-watching and cross-studio propagation (Image Studio edit updating DCC and Game Engine live) remain to complete `5.1`.
2. **`5.2` Live Link and Round-Trip:** Real CAD (`3.10`) -> FEM (`3.19`) -> Game (`4.1`/`4.2`) physical round-trip preserving material/mass/safety-factor state.
3. **`5.3` AI Agent Layer & `core/agent-api` Evaluation:** Evaluate moving or splitting `core/agent-api` orchestration into `host/*` once agents drive real domain studios (`4.1`–`4.11`) through `0.8` rather than keyword struct builders.
4. **`5.4` Studio UI Shell:** Unify `host/studio-shell` and `host/desktop-studio` over real Phase D/E studios so switching `Model -> Paint -> Engine -> Edit` preserves live GPU/asset/undo context with zero core copies.
