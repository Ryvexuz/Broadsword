# Milestone M4b — Forge Independence, `cfg(windows)` Win32 Gating & `window-input` Hang Fix

Date: 2026-12-11
Scope: Milestone M4b (Wave 7E) — Decouple `projects/forge` from root `broadsword.toml`, enforce fail-closed standalone native SDK discovery via `forge.toml` and `FORGE_NATIVE_ROOT`, gate Win32 FFI behind `#[cfg(windows)]` with explicit non-Windows stubs, fix the `window-input` non-Windows `latency_detects_known_delay` hang, and verify Forge in an isolated standalone checkout.

---

## 1. Forge-Owned Configuration & Resolution Architecture

### 1.1 `projects/forge/forge.toml` & `foundation::native` (`projects/forge/core/foundation/src/native.rs`)
- Created `projects/forge/forge.toml` containing Forge-owned relative native paths (`native_dir = "shared/native"`, `native_manifest = "native/manifest.toml"`, and all 10 `native_*_dir` package entries) with zero `..` traversal and zero Broadsword harness keys.
- Updated `CONFIG_FILE` in `projects/forge/core/foundation/src/native.rs` to `"forge.toml"` and implemented the 4-step fail-closed resolution order:
  1. `FORGE_<LIB>_DIR` environment override (with legacy compatibility fallback to `BROADSWORD_<LIB>_DIR` when non-empty).
  2. `FORGE_NATIVE_ROOT` environment variable, resolving either `<root>/<pkg>` or `<root>/shared/native/<pkg>` while rejecting `..` traversal, drive prefixes, UNC paths, NUL bytes, and absolute escape paths.
  3. Walk-up discovery from `start_dir` (`CARGO_MANIFEST_DIR` / `current_dir` / `current_exe().parent()`) for `forge.toml`, skipping crate-local `[crate]` metadata TOMLs.
  4. Walk-up fallback to `broadsword.toml` **strictly gated** on `FORGE_ALLOW_HARNESS_CONFIG=1` (disabled by default; fails closed when unset).
- Hardened the flat TOML parser in `foundation::native` to reject duplicate keys (`NativeError::InvalidConfigSyntax`), support `\"`, `\\`, `\n`, `\r`, and `\t` escapes, and expose `resolve_scratch_dir` using `CARGO_TARGET_TMPDIR` or `std::env::temp_dir().join("forge-scratch")` rather than walking up to a harness root.

### 1.2 Eliminated Harness Couplings & Duplicate Locators
- Deleted `1` duplicate walk-up locator (`projects/forge/domains/geo/gis-core/src/native_locator.rs`), consolidating `ProjGdalLayout`, `resolve_layout`, and `discover_proj_gdal_root` into `gis-core/src/proj_native.rs` backed by `foundation::native::resolve_from_manifest_or_cwd`.
- Routed all remaining native-SDK discovery callers across `core/scene`, `platform/mediaio`, `platform/color`, `domains/cad/brep-kernel`, `domains/dev/debugger-profiler`, `domains/render/path-tracer`, and `domains/audio/audio-dsp` through `foundation::native::resolve_from_manifest_or_cwd`.
- Decoupled crate-local `[crate]` `config.rs`/`settings.rs` modules and example binaries (`assemblies-drawings`, `brep-kernel`, `cam`, `eda-pcb`, `destruction`, `path-tracer`, `procedural-geometry`, `sculpting`, `code-editor`, `fluids`, `rigid-body`, `desktop-studio`, `frame_trace`, `editorcheck/servers`, `capture_swatch`, `color/examples/acceptance`, `demo_panels`, `textcheck/paths`) so default resolution uses `forge.toml` / `FORGE_NATIVE_ROOT` cleanly (adding `RootLayout::Standalone` in `rigid-body/src/settings.rs`, keeping `platform/editor-shell` zero-dependency per `tests/structure.rs`, and keeping local `parse_orchestration_root_toml` helpers across 6 crate `config.rs`/`settings.rs` modules + `fluids/tests/foundation.rs` gated behind `FORGE_ALLOW_HARNESS_CONFIG=1`).
- Updated `scripts/native_deps.py` via `load_native_config` to support `forge.toml` natively alongside `broadsword.toml`, keeping `scripts/native_deps.py`, `projects/forge/scripts/native_deps.py`, `native/manifest.toml`, and `projects/forge/native/manifest.toml` byte-identical.

---

## 2. Cross-Platform `cfg(windows)` Win32 Gating & `window-input` Hang Fix

- **Root Cause of `platform/window-input` `latency_detects_known_delay` Hang:** On `#[cfg(not(windows))]`, `QpcClock::now_us()` in `projects/forge/platform/window-input/src/latency.rs` previously returned constant `0`, causing `while real.now_us().saturating_sub(start) < 5000` in `latency_detects_known_delay` to spin indefinitely on Linux.
- **Fixes Implemented:**
  - Replaced the `0` non-Windows `QpcClock` stub in `projects/forge/platform/window-input/src/latency.rs` with `std::time::Instant::now()`.
  - Bounded `latency_detects_known_delay` in `projects/forge/platform/window-input/tests/window_input.rs` with a `Condvar` and a 2-second `Instant` deadline, gated `two_windows_run_at_once` behind `#[cfg(windows)]`, and added `#[cfg(not(windows))]` `window_host_reports_unsupported_on_non_windows`.
  - Gated Win32 `#[link(name = ...)]` (`user32`, `gdi32`, `kernel32`) FFI blocks in `projects/forge/domains/render/render/src/window.rs` behind `#[cfg(windows)]` with explicit `#[cfg(not(windows))]` unsupported-platform errors, and gated `K32GetProcessMemoryInfo` / `Win32Window::open` checks in `host/desktop-studio/tests/{desktop_studio.rs, live_viewport.rs}` behind `#[cfg(windows)]`.
  - Static workspace audit confirmed all 35 `#[link(` attributes across `projects/forge` are gated behind `#[cfg(windows)]`.
- **Cross-Compilation Scope Limitation (Explicit):** This host only has the `x86_64-pc-windows-msvc` target installed (`rustup target list --installed`); neither the `x86_64-unknown-linux-gnu` Rust target nor a WSL `rustc`/`cargo` toolchain is installed locally. Therefore Linux target compilation was NOT executed on this machine and is documented as unverified locally rather than simulated.

---

## 3. Standalone Clean-Environment & In-Place Verification

### 3.1 Standalone Checkout Isolation Test
- Copied `projects/forge` into an isolated directory outside the Broadsword workspace (`C:\Users\setup\.gemini\antigravity\scratch\teamwork_tmp\m4b_standalone\forge`) with **no** `broadsword.toml` in any ancestor directory, **no** `broadsword.exe`, `FORGE_ALLOW_HARNESS_CONFIG` unset, `BROADSWORD_*` unset, `FORGE_NATIVE_ROOT=c:\Users\setup\Desktop\Broadsword\shared\native`, and `CARGO_TARGET_DIR=c:\Users\setup\Desktop\Broadsword\build` (shared target dir to avoid exceeding the 20 GB disk floor; note: cleaned the affected packages afterward because Cargo caches baked `CARGO_MANIFEST_DIR` paths per target dir, as noted in `review/01_ARCHITECTURE_AND_LAYOUT.md` §2.4).
- **Standalone Git Requirement Note:** `rigid-body/tests/dynamics_and_replay.rs` invokes `git rev-parse HEAD`, so `git init` was run inside the standalone copy prior to running `rigid-body` tests.
- **Standalone Suite Coverage (4 batches, 25 crates):** 197 test binaries, **651 passed, 0 failed, 0 ignored** (exit 0).
- **Standalone CLI Probes (exit 0):**
  - `cargo run --locked --offline -p crash-sim -- --duration 0.2 --summary`: `first_contact_s=none,peak_strain=0.000000,final_center_y=2.3860`.
  - `cargo run --locked --offline -p desktop-studio -- --smoke-frames 3`: `broadsword_studio: ok frames=3 studios=3 distinct_hashes=3 core_copies=0 adaptive_tris=32768 far_voxels=55 sculpt_refits=1 gpu=true window=win32 presenter_mode=wgpu-surface adapter="NVIDIA GeForce RTX 4050 Laptop GPU" ui_composite_ms=23.820 frame_p50_ms=73.786 frame_p95_ms=73.786 frame_p99_ms=73.786` (pre-existing Vulkan validation warnings `VUID-StandaloneSpirv-MemorySemantics-10871` tracked under M5c).
- **Negative & Opt-In Probes:**
  - **Fail-Closed Negative Probe:** Renamed `forge.toml` -> `forge.toml.bak`, unset `FORGE_NATIVE_ROOT` and `FORGE_ALLOW_HARNESS_CONFIG`, and placed a `broadsword.toml` in parent directory `m4b_standalone/`. Running `cargo test --locked --offline -p mediaio --test ffmpeg_native -- ffmpeg_native_versions_and_lgpl_guard` failed closed (exit 101: `could not locate forge.toml walking up from ... (or FORGE_NATIVE_ROOT)`), proving `broadsword.toml` is ignored by default.
  - **Explicit Opt-In Probe:** Setting `FORGE_ALLOW_HARNESS_CONFIG=1` enabled `forge_native_root_and_harness_opt_in_resolution_order` to pass (`1 passed, 0 failed, 0 ignored`, exit 0).
- Removed `m4b_standalone` completely after verification and cleared stale standalone artifacts from `build/`.

### 3.2 `broadsword-evidence-v1` Verification Records

```json
{
  "schema_version": "broadsword-evidence-v1",
  "claim_or_gate_id": "M4b-STANDALONE-SUITES",
  "timestamp_utc": "2026-12-11T19:00:00Z",
  "revisions": {
    "broadsword_root": "05ec1fcd944af9d7110adc68c9b58edfe64952ed",
    "forge": "a3a8792f189fdf42cbb948c695437a8e4aa443bb",
    "dirty_files": [
      "scripts/native_deps.py",
      "projects/forge/forge.toml (new)",
      "projects/forge/{core,platform,domains,host,scripts} (49 modified, 1 deleted)"
    ]
  },
  "environment": {
    "os": "Microsoft Windows 11 Home 10.0.26300 N/A Build 26300",
    "cpu": "AMD Ryzen 7 7445HS (6C/12T)",
    "gpu": "NVIDIA GeForce RTX 4050 Laptop GPU",
    "is_software_fallback": false,
    "ram_gb": 15.64,
    "rustc_version": "rustc 1.100.0 (0ef1bc386 2026-11-09)",
    "python_version": "3.13.15",
    "cargo_profile": "test (dev)"
  },
  "command": [
    "cargo", "test", "--locked", "--offline",
    "(4 standalone batches covering 25 crates: foundation, window-input, editor-shell, render, game-runtime, code-editor, audio-device, mediaio, path-tracer, scene, rigid-body, sculpt, desktop-studio, color, brep-kernel, gis-core, debugger-profiler, audio-dsp, assemblies-drawings, cam, eda-pcb, parametric-cad, fluids, destruction, procedural-geometry)"
  ],
  "repetitions": 1,
  "counts": {
    "passed": 651,
    "failed": 0,
    "ignored": 0,
    "skipped": 0
  },
  "metrics": {
    "test_binaries": 197,
    "crates_verified": 25
  },
  "artifact_hashes_sha256": {
    "projects/forge/forge.toml": "01b85465d64a466f4f14fbe732d5b4aa4e794b78e4c38e2addeae42e4c797904",
    "projects/forge/core/foundation/src/native.rs": "8225c476c9c809e77764105ccc0a487fee186fbf65fe585493d7aabb14474a6c",
    "projects/forge/core/foundation/tests/native.rs": "9c60812c65147a00def6872c737c6212980877ab2705cd14d6b19b334a8c18d7",
    "projects/forge/native/manifest.toml": "1521370ee0636055b5e28e4453ae1c3a622cb615e0e090dd14c16555d9905288",
    "projects/forge/scripts/native_deps.py": "1b7ce8aa641c2b4c1d50554f84bbd4c1736a640bbb24a32277d78895991fb4a1",
    "scripts/native_deps.py": "1b7ce8aa641c2b4c1d50554f84bbd4c1736a640bbb24a32277d78895991fb4a1",
    "projects/forge/domains/render/render/src/window.rs": "7ebf53b59971dea74658a9a958e56df762b785c078d34a5fd629198e09ac02ee",
    "projects/forge/platform/window-input/src/latency.rs": "22200e7db2c50728eb9af4dc11f706f0937c9ecc7c76771113f42b9c927fbc88",
    "projects/forge/platform/window-input/tests/window_input.rs": "6c8ce48dce6471f701eef94f78fb9e3c4bb7f00cf2c08db98c732efa4b7c98fd"
  },
  "comparator_results": [
    {
      "comparator": "In-place projects/forge cargo test (same 25 crates, FORGE_NATIVE_ROOT set)",
      "matched_work": "197 test binaries across 25 crates",
      "matched_precision": "exact test assertions",
      "baseline_metrics": { "passed": 651, "failed": 0, "ignored": 0 },
      "candidate_metrics": { "passed": 651, "failed": 0, "ignored": 0 },
      "losing_cases": [
        "Linux cross-compile (cargo check --target x86_64-unknown-linux-gnu) not executed: target and WSL rustc/cargo not installed locally",
        "soft-body/tests/nedo_soft_body.rs excluded from batch run due to pre-existing M5c Vulkan SPIR-V teardown bug"
      ]
    }
  ],
  "verdict": "PASS"
}
```

Additional verified gates (latest run):
- `python -I -B scripts/test_native_deps.py`: **16 passed, 0 failed** (exit 0; includes `test_forge_mirror_in_sync` confirming `scripts/native_deps.py` and `native/manifest.toml` match `projects/forge/`).
- `python -I -B scripts/forge_merge.py check-deps`: **`forge deps: ok (61 crates, 0 violations)`** at M4b (`c369782`), expanding cleanly to **`63 crates, 0 violations`** post-M6b (`c9c2f1e`/`7c79cb6`, `studio-shell` merged into `desktop-studio`).
- `python -I -B projects/forge/scripts/native_deps.py --root projects/forge verify-manifest`: **`verify-manifest: ok (10 packages in native/manifest.toml)`** (exit 0).
- `cargo check --manifest-path projects/forge/Cargo.toml --locked --offline --workspace --all-targets`: **exit 0, 0 errors, 0 warnings**.

---

## 4. Monorepo vs. Pinned Git Submodule Tradeoff Evaluation

Decoupling `projects/forge` from root `broadsword.toml` via `forge.toml` and `FORGE_NATIVE_ROOT` removes runtime/build config coupling in either topology, leaving repository boundary choice purely an engineering/release tradeoff (no remote or submodule conversion is executed without explicit user authorization per SPEC §6):

| Dimension | Current Layout (`projects/forge` nested standalone Git repo, git-ignored at root) | Monorepo Merge (single root repo tracking `projects/forge`) | Pinned Git Submodule (`projects/forge` tracked by exact SHA in root `.gitmodules`) |
|---|---|---|---|
| **Atomic Cross-Repo Changes** | Manual two-repo commits (`root` + `projects/forge`). | **Best:** Single commit updates `broadsword` harness + `forge` + `native/manifest.toml`. | Two commits required, plus submodule SHA bump in root repo. |
| **Product vs. Harness Isolation** | Clean git boundary, but root `git status` does not record which Forge SHA was tested unless captured in `ROADMAP.md`/evidence JSON. | Mixes ~455k LOC Forge product history with ~33k LOC Broadsword harness/benchmark tooling. | **Best:** Keeps 455k-LOC Forge product history, releases, and external CI completely independent while pinning exact tested SHAs (`git submodule status`) in Broadsword. |
| **Shared `build/` & Native SDK Cache** | Works via `.cargo/config.toml` + `FORGE_NATIVE_ROOT` injection. | Simplest (`CARGO_TARGET_DIR` + relative paths in one repo). | Works cleanly with `FORGE_NATIVE_ROOT` (current M2a/M4b model) and avoids rebuilding 36 GB target caches when switching worktrees. |
| **Synchronized Mirrors (`native_deps.py`, `manifest.toml`)** | Requires mirror sync check (`test_forge_mirror_in_sync`). | Eliminates duplication altogether. | Can remain mirrored via `test_forge_mirror_in_sync` or consume Forge's manifest/helper directly. |
| **Verdict for M4b+** | — | Preferable only if Forge is never shipped/released separately from Broadsword. | **Recommended if Forge is developed/released as an independent product**, now viable with zero harness config leakage because `forge.toml` + `FORGE_NATIVE_ROOT` work standalone without `broadsword.toml`. |

### Wave 7J (M6b) Topology Consolidation Note
- Stage 7 **M6b** consolidated the previously tracked root `projects/timeline/` fork (and `publish/timeline.bundle`) directly into `projects/forge/platform/timeline` (delegating WAV I/O to `platform/mediaio`) and unified `host/studio-shell` into `host/desktop-studio` (`63` workspace crates, `0` ADR 0005 DAG violations).
- Consequently, Broadsword now has **zero active product code tracked outside `projects/forge/`** (aside from the read-only archival sibling repos `projects/{foundation,render,crash-sim}` retained for historical `commit:` provenance).
- **Local-Only Boundary (SPEC §6):** Both repos remain independent local Git repositories on disk (`projects/forge` git-ignored at root). Converting `projects/forge` into a formal pinned Git submodule or merging its history into a single remote monorepo requires explicit user authorization.

---

## 5. Modified, Created & Deleted Files (Owned Scope)

- **Root (`broadsword`):**
  - Modified: `scripts/native_deps.py`
  - Created: `docs/stage7/FORGE_INDEPENDENCE_REPORT.md`
- **Forge (`projects/forge` — 1 created, 49 modified, 1 deleted):**
  - Created: `forge.toml`
  - Deleted: `domains/geo/gis-core/src/native_locator.rs`
  - Modified:
    - `core/foundation/{src/native.rs, tests/native.rs, examples/frame_trace.rs}`
    - `core/scene/{src/usd_backend.rs, tests/{gltf_round_trip.rs, openusd_bridge.rs, usd_backend.rs}, examples/{gltf_roundtrip.rs, usd_bench.rs}}`
    - `platform/color/{src/ocio_native.rs, examples/acceptance.rs}`
    - `platform/editor-shell/examples/common/demo_panels.rs`
    - `platform/mediaio/{src/{denoise.rs, ffmpeg_native.rs, h264.rs}, tests/ffmpeg_native.rs, examples/enhance_bench.rs}`
    - `platform/text/examples/textcheck/paths.rs`
    - `platform/window-input/{src/latency.rs, tests/window_input.rs}`
    - `domains/audio/audio-dsp/tests/plugin.rs`
    - `domains/cad/assemblies-drawings/src/config.rs`
    - `domains/cad/brep-kernel/src/{config.rs, occt_native.rs}`
    - `domains/cad/cam/src/config.rs`
    - `domains/dev/code-editor/{src/config.rs, examples/editorcheck/servers.rs}`
    - `domains/dev/debugger-profiler/{src/lldb_dap.rs, tests/lldb_dap_e2e.rs}`
    - `domains/eda/eda-pcb/src/config.rs`
    - `domains/geo/gis-core/src/{gdal_native.rs, lib.rs, proj_native.rs}`
    - `domains/model/procedural-geometry/src/config.rs`
    - `domains/model/sculpting/src/config.rs`
    - `domains/physics/destruction/src/config.rs`
    - `domains/physics/fluids/{src/config.rs, tests/{blackbox_acceptance.rs, foundation.rs}}`
    - `domains/physics/rigid-body/{src/settings.rs, tests/inventory_and_judge.rs}`
    - `domains/render/path-tracer/src/{config.rs, embree_rt.rs}`
    - `domains/render/render/{src/window.rs, examples/capture_swatch.rs}`
    - `host/desktop-studio/{src/modes_ui.rs, tests/{desktop_studio.rs, live_viewport.rs}}`
    - `scripts/native_deps.py`
