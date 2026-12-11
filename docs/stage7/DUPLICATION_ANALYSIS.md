# Stage 7 Wave 7D — Computational Duplication Analysis & ADR 0005 Consolidation

## 1. Executive Summary
Wave 7D (**M4a**) audited the entire 61-crate `projects/forge` workspace beyond the initial baseline list (`review/01_ARCHITECTURE_AND_LAYOUT.md` §4.2, `review/03_PERFORMANCE_AND_OPTIMIZATION.md` §B2–B4), consolidated duplicated foundational primitives onto ADR 0005-compliant canonical owners (`core/foundation` L0 zero-dependency pure-`std`, `platform/mediaio` L1, `platform/window-input` L1, `domains/physics/rigid-body` L2), documented deferred multi-wave consolidations (**M5b-2**, **M5c**, **M6b**) alongside preserved independent correctness oracles, and installed a persistent fail-closed duplication lint in `scripts/forge_merge.py` (`check-deps`).

- **Workspace compliance:** `python -I -B scripts/forge_merge.py check-deps` -> `forge deps: ok (61 crates, 0 violations, 0 unallowlisted duplicates)`.
- **Net Forge LOC reduction:** 67 modified tracked files (`+1,630 / -6,083`) plus `+1,805` lines in 6 new canonical modules/tests (`core/foundation/src/{hash,sha256,f16,json}.rs`, `core/foundation/tests/consolidation_primitives.rs`, `platform/window-input/src/desktop.rs`) = **`-2,648` net LOC** across `projects/forge` (`-4,453` LOC inside previously duplicated tracked files).
- **Verification:** `test_forge_merge.py` (`20/20` passed, `0` skipped) and Broadsword Forge cargo test runs across all 26 modified/downstream crates (`438` in Batch 1 + `292` in Batch 2 + `soft-body` = **`730` passed, `0` failed, `0` ignored, `0` skipped**).

---

## 2. Full Duplication Inventory (Beyond Initial List)

| Concept | Initial / Full Scan Sites | Canonical Owner (Layer) | M4a Action & Status |
|---|---|---|---|
| **SHA-256 (`sha256`, `sha256_hex`)** | 6+ copies (`asset-db`, `numerics/nedo/weights.rs`, `platform/color/src/hash.rs` [newly discovered 6th], `code-editor/src/digest.rs`, `render/examples/capture_swatch.rs`, `rigid-body/{examples/rapier_bench.rs,tests/support/mod.rs}`, plus `crash-sim`) | `core/foundation::sha256` (L0, pure-`std`) | Consolidated 7 consumer files onto `foundation::sha256`. Deferred `crash-sim/{src/agent/mod.rs,tests/format.rs}` + `sha2 = 0.10` to **M5b-2**. |
| **CRC-32, Adler-32, FNV-1a-64** | 4 copies (`live-link/src/studio_bridges.rs`, `vector2d/src/png.rs`, `texture-author/src/hash.rs`, `compositor/src/image.rs`) | `core/foundation::hash` (L0, pure-`std`) | **100% consolidated** — zero non-canonical `crc32`/`adler32` definitions remain in `projects/forge`. |
| **IEEE 754 `f16` (`f16_to_f32`, `f32_to_f16`)** | 3 copies (`numerics/nedo/weights.rs`, `render/src/gpu_pbr.rs`, `path-tracer/src/env.rs`) | `core/foundation::f16` (L0, pure-`std`) | **100% consolidated** — zero duplicate `f16` converters remain in `projects/forge`. |
| **Pure-`std` JSON Parser / Serializer** | 7+ copies (`agent-api`, `live-link`, `code-editor`, `debugger-profiler`, `animation-core`, `game-runtime/manifest.rs`, `desktop-studio/session.rs`, `crash-sim`) | `core/foundation::json` (L0, pure-`std`) | Consolidated 6 crates onto `foundation::json`. Deferred `crash-sim/tests/gltf_export.rs` + `serde_json = 1` (**M5b-2**) and `desktop-studio/src/session.rs` (**M6b**). |
| **3D Math & Geometry (`Vec3`, `Quat`, `Mat3`, `Mat4`, `Aabb`, `Bvh`, `Rng`)** | `mesh-kernel`, `scene`, `animation-core`, `rigid-body`, `path-tracer`, `gis-core`, `crash-sim` | `core/foundation::{vec,quat,mat,aabb,bvh,rng}` (L0) | `mesh-kernel`, `scene`, `animation-core` already wrapped `foundation`. Consolidated `rigid-body` (`Vec3`/`Quat`/`Mat3`/`Aabb`) and `path-tracer` (`Aabb`) onto `foundation`. Preserved `gis-core/src/spatial.rs::Aabb` (distinct 2D Quadtree bounds) and `path-tracer/src/{studio_bvh.rs,bvh.rs}` CPU fallbacks. Deferred `crash-sim/{vec3,broadphase}` to **M5b-2**. |
| **PNG & WAV Encoders / Decoders** | `live-link/src/studio_bridges.rs` (L0!), `texture-author`, `compositor`, `vector2d`, `audio/daw`, `desktop-studio`, `studio-shell`, `projects/timeline` | `platform/mediaio::{png,wav}` (L1) | **ADR 0005 Fix:** Relocated `export_rgba_png_bytes`, `encode_pcm16_wav_bytes`, and `encode_pcm16_stereo_wav_bytes` OUT of `core/live-link` (L0) UP to `platform/mediaio` (L1), eliminating L0->L1 coupling. Migrated `texture-author`, `compositor`, `vector2d`, `audio/daw`, `desktop-studio`, and `studio-shell`. Deferred `projects/timeline` WAV export merge to **M6b**. |
| **Win32 Window + Event Loop (`CreateWindowExW`)** | 6 sites (`window-input/win32.rs`, `render/window.rs`, `game-runtime/win32_game.rs`, `desktop-studio/win32_host.rs`, `editor-shell/win32.rs`, `platform/gpu/tests/gpu.rs`) | `platform/window-input::{win32,desktop}` (L1) | Introduced `window_input::desktop::DesktopWindow` (`cfg(windows)` gated) and eliminated raw Win32 window loops/FFI (`0` `unsafe`) in `render`, `game-runtime`, and `desktop-studio`. Documented `editor-shell/win32.rs` zero-dep exception and `gpu/tests/gpu.rs` (**M5c**). |
| **Dynamic Library Loader (`LoadLibraryExW`)** | 4 sites (`foundation/dynlib.rs`, `foundation/plugin.rs`, `audio-dsp/plugin.rs`, `editor-shell/plugin_dll.rs`) | `core/foundation::dynlib` (L0) | Consolidated in **M1b** (`editor-shell/src/plugin_dll.rs` documented under `tests/structure.rs` zero-dep invariant). |
| **Native SDK Locators (`broadsword.toml` / `forge.toml`)** | ~20 per-crate `config.rs` / `native_locator.rs` / `settings.rs` copies | `core/foundation::native` (L0) | Consolidated & deleted in **M4b**. |
| **GPU Device Constructors (`request_device`)** | 12 non-test sites (`platform/gpu/{lib,presenter,visbuffer,ray_query,compute_rt,nedo_compute}.rs`, `raster`, `sculpting`, `adaptive-render`, `render`, `vector2d`, plus `raster` example bench) | `platform/gpu::GpuContext` (L1) | Audited, inventoried, and allowlist-locked in `scripts/forge_merge.py` for **M5c** single-device unification. |
| **Thread Pools & Work Queues (`std::thread::scope`)** | `path-tracer/cpu_rt.rs`, `soft-body/{cloth,collision,hair,math,solver}.rs`, `fluids/{harness,sph}.rs`, `texture-author/character_maps.rs`, `crash-sim/cli/tune.rs`, etc. | `core/foundation::jobs` (L0) | Inventoried for **M5c** poison-tolerant `ThreadPool` + `catch_unwind` migration. |
| **Rigid-Body Physics Backend** | `RigidBackend::{Rapier3d, BuiltinPgs}` + `crash-sim` 4 solvers | `domains/physics/rigid-body::RigidBackend::Rapier3d` (L2) | Switched `#[default] RigidBackend::Rapier3d` and `World::new` -> `Rapier3d`; retained `World::new_determinism_oracle` (`BuiltinPgs`) as explicit `f64` oracle for `R31T` golden replay tests. `crash-sim` solvers deferred to **M5b-2**. |

---

## 3. ADR 0005 Architectural Fixes

1. **`core/foundation` Zero-Dependency Bedrock Verified:** Added `hash`, `sha256`, `f16`, and `json` modules using pure Rust `std`/`core` only — zero `[dependencies]` added to `core/foundation/Cargo.toml`.
2. **Eliminated L0 -> L1 PNG/WAV Inversion (`core/live-link` -> `platform/mediaio`):**
   - `core/live-link` (L0) previously owned hand-rolled raw-store PNG (`export_rgba_png_bytes`) and PCM16 WAV (`encode_pcm16_wav_bytes`, `encode_pcm16_stereo_wav_bytes`) encoders alongside custom `crc32`/`adler32` and `JsonVal`.
   - Those helpers were relocated UP to `platform/mediaio` (L1), backed directly by the `png` crate (`encode_png_raw`) and canonical `mediaio::wav::encode_wav`, while `core/live-link` consolidated its GLB JSON inspection onto `core/foundation::json`. `host/desktop-studio` and `host/studio-shell` (L3 -> L1) now import media encoding directly from `mediaio`.
3. **Win32 Surface Unification (`platform/window-input`):**
   - `window_input::desktop::DesktopWindow` unifies `RegisterClassExW`, `CreateWindowExW`, DPI scaling, `StretchDIBits` software framebuffer presentation, raw Win32 mouse/key message translation, and `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)` startup hardening.
   - `domains/render/render/src/window.rs`, `domains/game/game-runtime/src/win32_game.rs`, and `host/desktop-studio/src/win32_host.rs` dropped all duplicated Win32 FFI bindings and `unsafe` blocks (`0` `unsafe` in all three files).

---

## 4. Deliberately Preserved Independent Correctness Oracles & Exceptions

1. **`core/scene` (`PureRust` OpenUSD vs `PixarNative`):** Headless pure-Rust USDA/USDC parser/writer preserved alongside C++ OpenUSD ABI bindings as a cross-check oracle and zero-DLL fallback.
2. **`core/numerics::nedo::cpu` vs GPU WGSL:** Reference `f64` CPU implementation retained alongside GPU `nedo_compute` shaders for differential validation.
3. **`domains/render/path-tracer` BVH & Intersection Oracles:** `StudioBvh` (`f32` SAH fallback when Embree DLLs are absent) and `bvh.rs` (`f64` BVH) / `intersect_bruteforce` preserved as independent CPU oracles against Embree FFI.
4. **`platform/editor-shell` Zero-Crate-Dependency Constraint:** `platform/editor-shell/src/{win32.rs,plugin_dll.rs}` intentionally keep local `CreateWindowExW` and `LoadLibraryExW` FFI because `platform/editor-shell/tests/structure.rs` mechanically enforces zero crate dependencies (with M1b `SetDefaultDllDirectories` and canonical-path `LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` hardening intact).
5. **`domains/physics/rigid-body` `BuiltinPgs` Determinism Oracle:** `RigidBackend::Rapier3d` is now `#[default]` and the backend behind `World::new`, while `World::new_determinism_oracle` (`RigidBackend::BuiltinPgs`) remains explicitly exposed for `R31T` `f64` golden replay bit-exactness, analytical restitution/Coulomb comparisons, and `domains/physics/soft-body/src/multibody.rs` (`0.15 mm` micro-bone proxies requiring `f64` precision rather than `Rapier3d` `f32` tolerances).
6. **`domains/geo/gis-core/src/spatial.rs::Aabb`:** Retained as a domain-specific 2D `f64` Quadtree node bounding box, distinct from 3D `foundation::aabb::DAabb3`.

---

## 5. Persistent Conceptual Duplication Lint (`scripts/forge_merge.py`)

`scripts/forge_merge.py check-deps` now automatically runs `check_duplication(forge_dir)` across `projects/forge/{core,platform,domains,host}` alongside ADR 0005 DAG validation:
- Enforces single canonical ownership for `struct Vec3|Quat|Mat3|Mat4|Aabb`, `fn crc32|adler32`, `fn sha256*`, `fn f16_to_f32|f16_bits_to_f32|f32_to_f16`, `fn parse_json*`, `CreateWindowExW`, `LoadLibrary(Ex)W`, and `request_device`.
- Requires allowlisted math/JSON compatibility wrappers (`mesh-kernel`, `scene`, `animation-core`, `rigid-body`, `path-tracer`, `agent-api`, `debugger-profiler`) to retain live `foundation::` references so unbacked reimplementations cannot silently reappear.
- Negative verification in `scripts/test_forge_merge.py` (`TestDuplicationLint`) plants synthetic duplicates of `struct Vec3`, `fn crc32`, `fn adler32`, `fn sha256_hex`, `fn f16_to_f32`, `fn parse_json`, `CreateWindowExW`, `LoadLibraryW`, and `request_device` and proves both `check_duplication()` and CLI `forge_merge.py check-deps` fail closed (`exit 1`).
