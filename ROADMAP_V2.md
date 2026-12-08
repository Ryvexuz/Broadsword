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

**Status:** Phase B.1 & Wave B2-a **Verified Done** locally (`projects/forge@3a38f06`, root `Broadsword@3f7a381`; unpushed — CI workflow update needed before pushing); Wave B2-b (`OpenColorIO`, `OpenCASCADE`, `PROJ+GDAL`, `OpenUSD`) pending.
**Goal:** Eliminate duplicated foundational primitives inside `projects/forge` and establish the shared `shared/native/` + `broadsword.toml` FFI/ABI layer so `platform/*` and `domains/*` wrap proven C/C++ engines instead of `std`-only approximations.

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
   - **Wave B2-b — Pending:**
     - **OpenColorIO** (BSD-3-Clause) -> `platform/color` (`1.11`): deferred from Wave B2-a (`native_ocio_dir = ""`) because upstream releases ship source tarballs only, PyPI wheels omit headers/libs, and OCIO requires a multi-dependency CMake/MSVC C++17 build + `extern "C"` shim.
     - **OpenCASCADE (OCCT)** (LGPL 2.1 with exception, dynamic) -> `domains/cad/brep-kernel` (`3.10`): real NURBS/B-rep solids, fillets, booleans, and STEP/IGES interchange.
     - **PROJ** (MIT) & **GDAL** (MIT/X) -> `domains/geo/gis-core` (`3.24`): real CRS registry/reprojection and GeoTIFF/vector/OSM I/O.
     - **OpenUSD** (Modified Apache-2.0) -> `core/scene` (`2.4` upgrade): upgrade from the current `#usda 1.0` subset to real OpenUSD scene graph import/export and composition.
   - **CI Follow-Up:** Before pushing Phase B `projects/forge` commits, update `projects/forge/.github/workflows/ci.yml` to run `scripts/native_deps.py fetch all` (or equivalent native cache step) and populate `native_*_dir` keys in its staged `broadsword.toml`.

---

## Phase C: Platform & Shell Integration

**Goal:** Turn `platform/*` from standalone verified libraries into live, hardware-backed platform services consumed by domain engines and studio hosts.

1. **Real GPU Surface, Multi-Window & Shell Hosting (`1.1`, `1.2`, `1.5`):**
   - Wire `platform/window-input` (`1.1`), `platform/gpu` (`1.2`), and `platform/editor-shell` (`1.5`) into unified multi-window swapchain presentation, docking, and input dispatch (removing direct Win32/GDI fallback bottlenecks where GPU presentation applies).
2. **Live Hardware I/O Calibration (`1.1`, `1.10`, `2.2`):**
   - Complete physical stylus/tablet pressure and tilt curve verification in `platform/window-input` (`1.1`) and tablet stroke-lag parity against Krita in `domains/image/brush-engine` (`2.2`).
   - Complete physical audio loopback soak (`< 10 ms` round-trip, zero dropouts over 1 hour) in `platform/audio-device` (`1.10`).
3. **Platform Service Wiring (`1.7`, `1.8`, `0.6`):**
   - Consume `platform/nodegraph` (`1.7`) as a shared evaluation/UI service for materials, procedural geometry, compositing, audio graphs, and block simulation.
   - Consume `platform/timeline` (`1.8`) as the shared animation/audio/video transport, unifying its local `UndoStack` onto shared `core/foundation::undo::History` (`0.6`) across studio modes.

---

## Flagship Vertical Slice Selection Gate (Deferred Until After Phases A+B+C)

**Policy Decision (`R3`):** Selection of the first flagship vertical slice after Phases A+B+C is **explicitly deferred until Phases A+B+C are scoped (or left to the team)**.

No single studio or domain product (`4.1`–`4.11`) is pre-committed as the flagship vertical slice prior to completing Phase B (shared bedrock + `[wrap first]` FFI layer) and Phase C (live platform services). Once Phases A+B+C are scoped and verified, the team selects the vertical slice based on the strongest verified platform and native-wrapper foundation.

---

## Phase D: Domain Engine Productionization

**Goal:** Replace standalone `std`-only domain prototypes with real engines wired to `core/*`, `platform/*`, and Phase B `[wrap first]` libraries.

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

1. **`5.1` Unified Asset Database:** Upgrade `core/asset-db` from an in-memory `HashMap` to persistent, versioned asset storage with OS file-watching and live cross-studio propagation (Image Studio edit updates DCC and Game Engine live).
2. **`5.2` Live Link and Round-Trip:** Real CAD (`3.10`) -> FEM (`3.19`) -> Game (`4.1`/`4.2`) physical round-trip preserving material/mass/safety-factor state.
3. **`5.3` AI Agent Layer & `core/agent-api` Evaluation:** Evaluate moving or splitting `core/agent-api` orchestration into `host/*` once agents drive real domain studios (`4.1`–`4.11`) through `0.8` rather than keyword struct builders.
4. **`5.4` Studio UI Shell:** Unify `host/studio-shell` and `host/desktop-studio` over real Phase D/E studios so switching `Model -> Paint -> Engine -> Edit` preserves live GPU/asset/undo context with zero core copies.
