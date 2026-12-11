# Stage 6 -> Stage 7 Architectural Baseline

**Verification Date:** 2026-12-11  
**Baseline Revisions (Verified Live):**
- **Root `Broadsword`:** `8371ca17641423426995de13634d47653d0f58f2` (docs continuity over `cbc2d19a8e4595bc48981fae830e40c1bd4daefd` code/tests, over `589f19e` registry, over `ca2a370` Embree v4.5.0 config)
- **Product `projects/forge`:** `3f4086e037040b86fa3f27f32cf3de54b125d799` (WARP FXC / `ZeroNonFinite` / metadata fixes over `d525fd0` capability pipeline wiring, over `d93c2a1` NeDO integration, over `fa52449` Embree v4.5.0)
- **Quarantined Research Repo (`C:\Users\setup\Desktop\LL`):** `93aa30c3ca1bd18bc70b66520897517d745bcaa8` (strictly read-only; untouched)

---

## 1. Repository & Codebase Inventory

Broadsword is structured as two separate Git repositories plus legacy/archival directories:

| Component | Location | Tracked Status | Size / Metrics (from `review/tool_output/tokei*.txt` & live tree) | Role |
|---|---|---|---|---|
| **Broadsword Harness** | `crates/broadsword/` | Tracked in root | `33,043` lines `src/` (`22,325` prod + `10,718` inline tests), `20,556` lines `tests/`, `~1k` examples; **0 external deps**, edition 2021, binary-only (`main.rs`, no `lib.rs`) | Windows-first AI agent orchestrator: CLI + stdio MCP server, task board, git worktrees, checkpoints/rollback, merge queue + LLM reviewer + donecheck + perfgate, disk guard, secret scrubbing |
| **Python Sidecar** | `scripts/`, `clients/`, `bench/` | Tracked in root | `45,402` lines (`39,222` code) across `121` `.py` files (`scripts/` 40 tools + 37 tests; `clients/` 3 tools + 3 tests; `bench/`). Stdlib-only (`tomllib` / Python 3.11+) | `forge_merge.py` (live ADR 0005 gate), `native_deps.py`, `verify_swarm.py`, `housekeeping.py`, `dinnerbell.py`, `tech_acq.py`, `roadmap_status.py`, `codex_coder.py`, `openai_{mcp,review}.py` |
| **Root Docs & Evidence** | `*.md`, `docs/`, `evidence/`, `bench/` | Tracked in root | `151` Markdown files (`26,096` lines); `~415 KB` overlapping root status/planning prose; `212 KB` `TECH_ACQUISITION_REGISTRY.md`; `1.1 MB` `evidence/` | Planning, node records (`docs/nodes/*.md`), ADRs (`docs/adr/`), verification evidence |
| **Forge Product Workspace** | `projects/forge/` | Separate Git repo (`git-ignored` by root) | `1,532` files, `497,780` total lines: **`455,205` lines Rust (`1,168` `.rs` files)**, `9,464` WGSL (`21` files), `3,305` C++, `691` C headers. **61 crates**, `436` packages in `Cargo.lock` (`46` dup-version entries in `cargo tree -d`), mixed editions (`20` x 2021, `41` x 2024) | Engineering, simulation, CAD/CAM/EDA/GIS, rendering, media, audio, game, and studio applications |
| **Tracked Timeline Fork** | `projects/timeline/` + `publish/timeline.bundle` | Tracked in root | `2.6k` src lines + `1.7k` tests, `0` deps, has `export.rs`, lacks `capi.rs` | Diverged fork of `projects/forge/platform/timeline` (which has `capi.rs` + `foundation::undo::History`, lacks `export.rs`) |
| **Archival Sibling Repos** | `projects/{foundation,render,crash-sim}/` | Separate Git repos (`git-ignored`, read-only) | Intact on disk | Pre-consolidation history kept read-only for `ROADMAP.md` `commit:<repo>@<sha>` verification |
| **Untracked Root Inputs** | `3d image test/`, `review/`, `worktrees/` | Untracked | `3d image test/` `412 MB`; `review/` external review pack; `worktrees/{forge,scratch}` | Must remain outside product commits (`.gitignore`d in M0) |

```text
+-----------------------------------------------------------------------------+
| Root Repo: Broadsword@8371ca1 (cbc2d19 code)                                |
|  crates/broadsword (33k src / 20.6k tests, 0 external deps, no lib.rs)      |
|  scripts/ + clients/ + bench/ (45.4k Python, 121 files, untested in CI)     |
|  docs/ + evidence/ + 7 overlapping root planning/status docs (~415 KB)      |
|  projects/timeline (tracked fork #1) + publish/timeline.bundle              |
+-----------------------+-----------------------------------+-----------------+
                        | orchestrates via broadsword.toml  | native_deps.py
                        v                                   v
+-----------------------------------------------+   +-------------------------+
| Git-Ignored Product Repo: projects/forge@3f4086e | | shared/native/ (10 pkgs)|
|  61 crates / 455k LOC Rust / 436 lock pkgs     |  | 0 GPL, SHA-256 pinned   |
|  L0 core/* (9) -> L1 platform/* (10)           |  | ffmpeg, clap, lldb-dap, |
|  -> L2 domains/*/* (40) -> L3 host/* (2)       |  | ocio, occt, proj-gdal,  |
|  30 src/ files coupled back to broadsword.toml |  | usd-fixtures, openusd,  |
|  crash-sim = 91,923 LOC (20% of workspace)     |  | oidn, embree            |
+-----------------------------------------------+   +-------------------------+
```

---

## 2. Forge 4-Layer DAG Architecture (ADR 0005)

`scripts/forge_merge.py check-deps` confirms **61 workspace crates, 90 internal path edges, 0 DAG violations** (`review/tool_output/forge_layers.txt`):

| Layer | Directory | Crate Count | Crates & Architectural Notes |
|---|---|---:|---|
| **L0: `core/*`** | `projects/forge/core/` | 9 | `foundation` (9.5k LOC, `0` external deps, 87 `unsafe`, holds `dynlib` + `plugin` + `jobs` + unused `bvh`), `adaptive-geom` (5.9k, `meshopt`), `agent-api` (3.9k, own JSON), `asset-db` (8.0k, `rkyv`/`lz4_flex`, own SHA-256), `live-link` (4.2k, duplication hotspot `studio_bridges.rs`), `mesh-kernel` (10.2k, `parry3d`/`robust`, own `Vec3`/`Aabb`), `numerics` (4.9k, `faer`/`rustfft` + unconditional `nedo` weights), `reflect` (9.4k, 46 `unsafe`), `scene` (15.9k, 113 `unsafe`, default-on `openusd`, own `Vec3`/`Quat`/`Mat4`). |
| **L1: `platform/*`** | `projects/forge/platform/` | 10 | `audio-device` (2.2k, winmm), `color` (5.9k, OCIO C-ABI bridge), `editor-shell` (11.2k, own Win32 + `LoadLibraryW`), `gpu` (14.0k, `wgpu 24`, **6** internal `request_device` sites), `mediaio` (13.4k, FFmpeg C-ABI + OIDN + `png`/`exr`/`jpeg`), `nodegraph` (13.8k, `wasmi`), `text` (8.0k, `rustybuzz`/`ttf-parser`), `timeline` (6.3k, fork #2 with `capi.rs`), `vector2d` (7.7k, hand-rolled PNG/CRC32/Adler32), `window-input` (1.2k, canonical Win32 crate with 8+ min hang on Linux). |
| **L2: `domains/*/*`** | `projects/forge/domains/` | 40 | 12 domains: `audio` (`audio-dsp`, `daw`), `cad` (`assemblies-drawings`, `brep-kernel`, `cam`, `constraint-sketch`, `parametric-cad`), `dev` (`code-editor`, `debugger-profiler`, `semantic-index`), `eda` (`eda-pcb`), `game` (`game-editor`, `game-runtime`), `geo` (`gis-core`), `image` (`brush-engine`, `raster`, `texture-author`), `media` (`compositor`, `motion-graphics`, `nle`), `model` (`animation-core`, `character-assets`, `procedural-geometry`, `rigging-tools`, `sculpting`), `physics` (`crash-sim` **91.9k LOC**, `destruction`, `fluids`, `rigid-body`, `soft-body`), `render` (`adaptive-render`, `path-tracer`, `render`, `studio-render`), `sim` (`block-sim`, `cfd`, `fem`, `matrix-lang`, `multiphysics`, `sim-studio`). Includes ~10-12 thin scaffold crates (<1k LOC, 3-7 tests). |
| **L3: `host/*`** | `projects/forge/host/` | 2 | `desktop-studio` (19.5k LOC, depends on 24 crates, 5,289-line `lib.rs`, ~3,450-line monolithic `capability_pipeline.rs`, own `win32_host.rs`, unconditional `kernel32` link via `render`/`window-input`), `studio-shell` (4.4k LOC, headless state machine). |

---

## 3. Staged Native Layer (`shared/native/` & `native/manifest.toml`)

All **10** native packages are staged and SHA-256 / zero-GPL verified (`python -I scripts/native_deps.py status --strict`):

| Package ID | Version | License | Linkage | Optional | Target Forge Consumer |
|---|---|---|---|---|---|
| `ffmpeg-lgpl` | `9.1-15-gf808c539ae` | `LGPL-3.0-or-later` | `dynamic-lgpl` | No | `platform/mediaio` (gap: fell back to system FFmpeg 7.1.6 when missing) |
| `clap` | `1.2.11` | `MIT` | `header-only` | No | `domains/audio/audio-dsp` |
| `lldb-dap` | `23.1.7-llvm-mingw-20261202` | `Apache-2.0-with-LLVM-exception` | `tool-process` | No | `domains/dev/debugger-profiler` |
| `opencolorio` | `2.6.0-3-clang64` | `BSD-3-Clause` | `dynamic-permissive` | No | `platform/color` (`ocio_c_bridge.dll`) |
| `occt` | `8.0.2-novtk` | `LGPL-2.1-only` | `dynamic-lgpl` | No | `domains/cad/brep-kernel` (`broadsword_occt.dll`) |
| `proj-gdal` | `9.9.0-3.13.3` | `LGPL-2.1-only` + permissive | `dynamic-lgpl` | No | `domains/geo/gis-core` (gap: `extern "system"` callback ABI) |
| `openusd-fixtures` | `Kitchen_set` | `TOST-1.0` | `header-only` | No | `core/scene`, `domains/render/*` |
| `openusd-native` | `26.08-py313` | `TOST-1.0` + permissive | `dynamic-permissive` | Yes | `core/scene` (`bsw_usd_bridge.dll`) |
| `oidn` | `2.5.1` | `Apache-2.0` | `dynamic-permissive` | Yes | `platform/mediaio`, `domains/render/*` |
| `embree` | `4.5.0` | `Apache-2.0` | `dynamic-permissive` | Yes | `domains/render/path-tracer` |

---

## 4. Key Architectural & Structural Hotspots (Measured)

### 4.1 `crash-sim` 92k-LOC God Crate Inventory
- **Scale:** `91,923` Rust LOC (**20% of Forge**), `83` files in `src/`, `127` files in `tests/`, `1,021` `#[test]` functions.
- **Bundled Subsystems Inside L2 Physics:**
  - *Solvers (4):* explicit node-beam `solver.rs` (425 lines, single-threaded scatter), `solver_implicit.rs` (363 lines + hand-rolled `sparse.rs` 509 lines), `solver_m5.rs` (1,304 lines), `solver_rapier.rs` (324 lines), plus `structural.rs` (2,093 lines), `structural_shell.rs` (1,869 lines), `thin_shell.rs` (1,613 lines).
  - *Cross-Domain CAD/Sketch:* `cad/{mod,fold,rail,sketch}.rs` pulling `truck-{meshalgo,modeling,polymesh,stepio}` + `ezpz` (bringing `syn 1.0.109` & `derive_more 0.99.20` into `Cargo.lock`).
  - *Cross-Domain Game & Networking:* `race.rs`, `race/{lap_stats,lockstep,near}.rs`, `track.rs`, `track_mesh.rs`, `ai.rs`, `ai_params.rs`, `menu.rs`, `net.rs`, `net/{confirm,session}.rs`, `bin/{derby,heat,pass,sprint}.rs`.
  - *Cross-Domain Agent/MCP:* `agent/{mod,compare,rpc,run,scenario}.rs` (`serde_json` + `sha2`).
  - *LS-DYNA / I/O:* `lsdyna.rs` (2,029 lines), `format.rs` (1,893 lines), `gltf_export.rs` (1,058 lines), `cora.rs` (359 lines).
- **Determinism Defect:** 4 Linux determinism tests (`contact_position_follow.rs:756`, `two_car_penetration.rs:85` x2, `two_car_sweep.rs:77`) fail with mismatched hashes (`tick=99 hash=17f82ea810f0b278`).

### 4.2 Forge Coupling to `broadsword.toml`
Live workspace scan confirms **65 `.rs` files** in `projects/forge` mention `broadsword.toml`, including **30 `src/` files**:
- Canonical (1): `core/foundation/src/native.rs` (`CONFIG_FILE = "broadsword.toml"`).
- Platform (4): `platform/audio-device/src/config.rs`, `platform/mediaio/src/{denoise,ffmpeg_native}.rs`.
- Domains (25): `daw/config.rs`, `assemblies-drawings/config.rs`, `brep-kernel/config.rs`, `cam/config.rs`, `parametric-cad/settings.rs`, `code-editor/config.rs`, `debugger-profiler/lldb_dap.rs`, `eda-pcb/config.rs`, `gis-core/native_locator.rs`, `texture-author/config.rs`, `compositor/config.rs`, `motion-graphics/config.rs`, `nle/config.rs`, `procedural-geometry/config.rs`, `rigging-tools/config.rs`, `sculpting/config.rs`, `destruction/config.rs`, `fluids/config.rs`, `rigid-body/settings.rs`, `path-tracer/{config,embree_rt}.rs`, `block-sim/config.rs`, `cfd/config.rs`, `fem/config.rs`, `matrix-lang/config.rs`, `multiphysics/config.rs`.
- Consequence: `31` Forge tests fail in a clean standalone checkout without `broadsword.toml`.

### 4.3 Conceptual Duplication Hotspots
- **SHA-256 (5x):** `core/asset-db/src/sha256.rs`, `core/numerics/src/nedo/weights.rs`, `domains/dev/code-editor/src/digest.rs`, `domains/render/render/examples/capture_swatch.rs`, `sha2` crate in `crash-sim`.
- **PNG Encode (4+):** hand-rolled in `core/live-link/src/studio_bridges.rs`, `texture-author/src/export.rs`, `compositor/src/image.rs`, `vector2d/src/png.rs` alongside `png`/`image` crates in `mediaio`/`render`/`studio-render`.
- **WAV Write (4x):** `platform/mediaio/src/wav.rs`, `domains/audio/daw/src/session.rs`, `core/live-link/src/studio_bridges.rs`, `host/desktop-studio/src/capability_pipeline.rs` (plus `projects/timeline/src/export.rs`).
- **JSON Parsers (5+):** `core/agent-api/src/json.rs`, `core/live-link/src/studio_bridges.rs`, `code-editor/src/json.rs`, `debugger-profiler/src/dap.rs`, `animation-core/src/gltf_import.rs`, `serde_json` in `crash-sim`, plus `crates/broadsword/src/json.rs`.
- **FP16 Decode (3x):** `core/numerics/src/nedo/weights.rs:172`, `path-tracer/src/env.rs:444`, `render/src/gpu_pbr.rs:1237`.
- **Win32 Window Loops (6x):** `platform/window-input/src/win32.rs`, `platform/editor-shell/src/win32.rs`, `host/desktop-studio/src/win32_host.rs`, `domains/render/render/src/window.rs`, `domains/game/game-runtime/src/win32_game.rs`, etc.
- **DLL Loaders (4x):** `foundation/src/dynlib.rs`, `foundation/src/plugin.rs`, `audio-dsp/src/plugin.rs`, `editor-shell/src/plugin_dll.rs`.
- **GPU Device Constructors (12x):** 6 inside `platform/gpu` (`lib`, `presenter`, `visbuffer`, `ray_query`, `compute_rt`, `nedo_compute`) + `adaptive-render`, `raster`, `sculpting`, `render`, `vector2d`, `desktop-studio`.
- **Math / Spatial / Solvers:** Duplicate `Vec3`/`Quat`/`Mat4`/`Aabb` in `mesh-kernel`, `scene`, `rigid-body`, `crash-sim`, `animation-core`; unused `foundation::bvh`; dual BVHs in `path-tracer` (`bvh.rs` + `studio_bvh.rs` + Embree); dual rigid-body engines in `rigid-body` (~9k in-house + `rapier3d`).

### 4.4 Harness & Python Tooling Structural Gaps
- **Harness (`crates/broadsword`):** No `lib.rs` (`#[path]` includes in tests); `affected.rs` (386 LOC) & `deprule.rs` (368 LOC) dead in binary; `flake.rs` compiled twice; 2 git runners (`git.rs` vs `wtgit.rs`); `scrub::command_in` re-parses `broadsword.toml` + `.env` twice per git spawn; `config.rs` lacks `\"`/`\\` escapes and silently overwrites duplicate keys; `204` `Result<_, String>` signatures; `sys.rs` returns fake `Alive` on non-Windows; `5m18s` sleep-bound suite (`31s` CPU); `mcp.rs` single-worker serialization; `slot_gate.rs` CPU-only; `install_dir = "build/bin"` inside Cargo target dir; `main.rs` blanket stdout error suppression.
- **Python (`scripts/`, `clients/`):** Untested in CI; `clients/codex_coder.py:90` broken on deleted `templates/coder-prompt-codex.md` (63 test errors); 40 `importlib.util` dynamic loads; orphaned Nov-2026 process scripts; Windows-only `cmd`/PowerShell tests fail unguarded on Linux.

---

## 5. Local Toolchain, Hardware & Pre-Edit Empirical Baseline (Measured)

| Resource / Suite | Measured Baseline (`BASELINE_REPORT.md`, 2026-12-11) |
|---|---|
| **Host Hardware / OS** | Windows 11 Home `10.0.26300` 64-bit; AMD Ryzen 7 7445HS (6C/12T); `15.27 GB` RAM |
| **Windows Rust Toolchain** | `rustc 1.100.0` (`0ef1bc386 2026-11-09`), `cargo 1.100.0` (`stable-x86_64-pc-windows-msvc`); `rust-lld.exe` in sysroot; `Python 3.13.15` |
| **Optional Build Tools** | `sccache`: **not on PATH**; `cargo-nextest`: **not on PATH** |
| **WSL `Ubuntu 26.04.1 LTS`** | `/usr/bin/python3` (`3.14.4`), `gcc 14.3.0`, `clang 21.1.8`; **no `rustc`/`cargo`/`rustup`/`pkg-config`/`cmake`** |
| **Disk Space (`C:`)** | `58.25 GB` (`62.55 GB` pre-suite) -> `56.43 GB` (`60.59 GB` post-suite) free; `build/` `36.532 GiB`, `scratch/` `4.177 GiB`, `shared/native/` `1.516 GiB`, `0` stray `target/` dirs (hard floor: `20.0 GB`) |
| **`broadsword test broadsword`** | **PASS (`4737.79s` / ~78m 58s):** `1031 passed, 0 failed, 0 ignored` (31 Rust binaries; `queue.rs` `1482.56s`) + `44/44` Python scripts (`1049` tests; `test_cold_move.py` `skipped=1`) |
| **`broadsword test forge`** | **FAILED / HALTED (`1479.92s`, exit `101`):** `1812 passed, 0 failed, 3 ignored` across `335` binaries / `39` crates before `soft-body/tests/nedo_soft_body.rs` (`4/4` ok in `15.85s`) exited `-1073740791` (`0xC0000409`) after Vulkan `VUID-StandaloneSpirv-MemorySemantics-10871` & `VUID-StandaloneSpirv-None-10684`, leaving `22` crates unexecuted |
| **`forge clippy --offline --workspace --all-targets`** | Exit `0` (without `-D warnings`): **`127` unique warnings (`232` total)** across `19` crates (`numerics` 24, `path-tracer` 22, `desktop-studio` 17, `crash-sim` 14, `destruction` 9, etc.) |
| **`python -I -m unittest discover -s clients`** | **FAILED (`127.31s`):** `136 passed, 78 errors, 1 skipped` — all `78` errors in `clients/test_codex_coder.py` (`templates/coder-prompt-codex.md` missing) |
| **Governance Gates** | `forge_merge.py check-deps` (`61 crates, 0 violations`), `native_deps.py status --strict` (`10/10`), `tech_acq.py validate` (`148 candidates, 0 GPL`), `dinnerbell.py scan --dry-run` (`12 sources, total_quarantine=11, LL@93aa30c untouched`) |
| **Dead-Module Disposition Baseline** | `affected.rs` (386 LOC) & `deprule.rs` (368 LOC) tracked for M2a decision (wire into `broadsword check` OR delete cleanly + align docs) |

---

## 6. Baseline Scorecard (Stage 6 -> Stage 7 Entry)

| Dimension | Harness (`Broadsword`) | Product (`forge`) | Primary Stage 7 Remediation Wave |
|---|---:|---:|---|
| **Architecture & Layering** | 7 / 10 | 6 / 10 | M2a (`lib.rs`), M4a (duplication), M4b (`forge.toml`), M5b-2 (`crash-sim` split), M6b (host/timeline) |
| **Code Quality & Unsafe Hygiene** | 7 / 10 | 5 / 10 | M2a (`Error` enum, `config.rs`), M5c (`jobs.rs`), M6c (`[workspace.lints]`, edition 2024, `SAFETY:` audit) |
| **Performance & Dev Efficiency** | 6 / 10 | 5 / 10 | M2a (`GitCmd` + memoised `child_env`), M5b-2 (parallel beam solver), M5c (single `GpuContext`), M6a (tiers + build infra) |
| **Security & Supply Chain** | 6 / 10 | 5 / 10 | M1a (secret filter, brief provenance, S3 fencing, `pause.rs`), M1b (`dynlib`, FFmpeg, WASM/capability bounds), M6c (`THIRD_PARTY_NOTICES`) |
| **Verification & Scientific Rigor** | 5 / 10 | 7 / 10 | M2b (CI + evidence gate), M2c (4-part policy), M3 (NeDO + claim requalification), M7 (mutation qual + independent review) |
| **Documentation & Repo Hygiene** | 3 / 10 | 5 / 10 | M0 (`.gitignore`), M6b (`ROADMAP.md` + `DEVELOPMENT_PLAN.md` + generated `STATUS.md`, retire forks/archives) |
