# ADR 0005: 4-Layer DAG Architecture, `[wrap first]` Policy, and Phase A Consolidation

**Status: Accepted** (Broadsword 2.0 Phase A Architectural Reset).  
**Supersedes:** [ADR 0004](0004-roadmap-repo-map.md) (`docs/adr/0004-roadmap-repo-map.md`).  
**Related:** [ADR 0001](0001-shared-core.md), [ADR 0003](0003-dependency-policy.md).

## Context

ADR 0004 established `projects/forge` as a unified Cargo workspace split into two tiers: `core/*` and `groups/*/*`. Experience building out the 71-node capability roadmap surfaced three structural problems with that two-tier layout and its implementation practice:

1. **Platform infrastructure vs. host applications were conflated in `groups/shell`:** Shared platform services (`gpu`, `window-input`, `vector2d`, `text`, `editor-shell`, `nodegraph`, `timeline`, `color`, `mediaio`, `audio-device`) sat at the same tier as top-level studio shells (`desktop-studio`, `studio-shell`). Domain crates could not cleanly depend on shared platform engines without blurring group boundaries or pushing UI/device concerns into `core/*`.
2. **Stand-alone sibling repos left `core/` without an L0 bedrock and split key engines:** `projects/foundation` (std-only Tier 0 primitives), `projects/render` (golden-image renderer), and `projects/crash-sim` (node-beam & vehicle crash simulator) still lived outside `projects/forge`, preventing in-process integration and leaving `core/` without a strict zero-dependency L0 foundation crate.
3. **`std`-only re-implementations stalled mature C/C++ domains:** Several nodes marked `[wrap first]` in `CAPABILITY_ROADMAP.md` (such as OpenColorIO `1.11`, OpenCASCADE `3.10`, PROJ/GDAL `3.24`, and debugger/semantic backends `3.25`/`3.26`) accumulated toy `std`-only prototypes instead of wrapping mature libraries as envisioned by ADR 0003 Option B2.

This ADR replaces ADR 0004's two-tier `core`/`groups` map with an explicit **4-layer acyclic dependency DAG**, formally adopts **`[wrap first]`** for mature C/C++ domains, and defines the **non-destructive Phase A consolidation** into `projects/forge`.

---

## Decision 1: The 4-Layer DAG (`core`, `platform`, `domains`, `host`)

Inside `projects/forge`, workspace members are organized into four strictly ordered layers (`Cargo.toml` `members = ["core/*", "platform/*", "domains/*/*", "host/*"]`, 61 crates after Phase A consolidation).

### Layer 0 — `core/*` (9 crates)

- **Allowed dependencies:** `core/*` (acyclic).
- **L0 Bedrock invariant:** `core/foundation` (consolidated from `projects/foundation`) MUST have **zero** dependencies on any other `core/*` crate or any external crate (`std`-only).
- **Acyclic intra-core hierarchy:**
  `core/foundation` -> `core/{numerics, reflect, asset-db, mesh-kernel, adaptive-geom}` -> `core/{scene, live-link}` -> `core/agent-api`.
- **Forbidden dependencies:** `platform/*`, `domains/*/*`, `host/*`.
- **Crates (`9`):**
  `adaptive-geom`, `agent-api`, `asset-db`, `foundation`, `live-link`, `mesh-kernel`, `numerics`, `reflect`, `scene`.
- **Note on `core/agent-api`:** Retained in `core/*` during Phase A to preserve `host/studio-shell -> core/agent-api -> core/{live-link, asset-db}` compatibility; moving or splitting agent orchestration into `host/*` is evaluated in Phase F once agents span real domain studios.

### Layer 1 — `platform/*` (10 crates)

- **Allowed dependencies:** `core/*`, `platform/*` (acyclic).
- **Forbidden dependencies:** `domains/*/*`, `host/*`.
- **Crates (`10`):**
  `audio-device`, `color`, `editor-shell`, `gpu`, `mediaio`, `nodegraph`, `text`, `timeline`, `vector2d`, `window-input`.

### Layer 2 — `domains/<domain>/*` (40 crates across 12 domains)

- **Allowed dependencies:** `core/*`, `platform/*`, `domains/<same-domain>/*` (acyclic).
- **Forbidden dependencies:** `domains/<other-domain>/*`, `host/*`. Cross-domain communication MUST flow through `core/*` and `platform/*` interfaces or be composed in `host/*`.
- **Domains and crates (`12` domains, `40` crates):**
  - `audio`: `audio-dsp`, `daw`
  - `cad`: `assemblies-drawings`, `brep-kernel`, `cam`, `constraint-sketch`, `parametric-cad`
  - `dev`: `code-editor`, `debugger-profiler`, `semantic-index`
  - `eda`: `eda-pcb`
  - `game`: `game-editor`, `game-runtime`
  - `geo`: `gis-core`
  - `image`: `brush-engine`, `raster`, `texture-author`
  - `media`: `compositor`, `motion-graphics`, `nle`
  - `model`: `animation-core`, `character-assets`, `procedural-geometry`, `rigging-tools`, `sculpting`
  - `physics`: `crash-sim`, `destruction`, `fluids`, `rigid-body`, `soft-body`
  - `render`: `adaptive-render`, `path-tracer`, `render`, `studio-render`
  - `sim`: `block-sim`, `cfd`, `fem`, `matrix-lang`, `multiphysics`, `sim-studio`

### Layer 3 — `host/*` (2 crates)

- **Allowed dependencies:** `core/*`, `platform/*`, `domains/*/*`, `host/*` (acyclic).
- **Crates (`2`):** `desktop-studio`, `studio-shell`.

### Workspace & DAG Invariants

1. **Workspace containment:** Every `path =` dependency in every workspace `Cargo.toml` MUST resolve inside `projects/forge` (`workspace_root`).
2. **Acyclicity:** The workspace member dependency graph (normal, dev, and build edges) MUST be a strict DAG (zero cycles across or within layers).
3. **Fail-closed layout:** Any member manifest outside `core/*`, `platform/*`, `domains/*/*`, or `host/*` is rejected.

---

## Decision 2: Formal Adoption of `[wrap first]`

Mature, high-complexity C/C++ engineering domains MUST be wrapped via thin, bounded Rust FFI/ABI crates rather than re-implemented from scratch in `std`-only Rust:

- **Target domains & libraries:**
  - Media I/O (`platform/mediaio`): **FFmpeg C ABI** (`libavcodec` / `libavformat` / `libavutil` / `libswscale`, LGPL dynamic) and OpenEXR.
  - Color management (`platform/color`): **OpenColorIO** (BSD-3-Clause).
  - B-rep CAD kernel & downstream CAD (`domains/cad/*`): **OpenCASCADE (OCCT)** (LGPL 2.1 with exception, dynamic).
  - Geospatial projections & raster/vector I/O (`domains/geo/gis-core`): **PROJ** (MIT) and **GDAL** (MIT/X).
  - Audio plugin hosting (`domains/audio/*`): **CLAP** (MIT C ABI) first; **VST3** only where exact SDK license terms permit distribution.
  - Universal scene interchange (`core/scene` / import-export bridges): **OpenUSD** (Modified Apache-2.0).
  - Native debugging & protocol integration (`domains/dev/debugger-profiler`): **LLDB / DAP**.
- **Binding & licensing discipline (per ADR 0003 Option B2):**
  - Pre-built native libraries and headers live under `shared/native/<library>-<version>/` and are located via explicit `broadsword.toml` keys (no ad-hoc system probing or per-task C/C++ source builds).
  - Permissive licenses (MIT, BSD, Apache-2.0) are preferred; LGPL libraries are permitted **only** when linked dynamically and unmodified with required license notices shipped.
  - **Zero GPL linking:** GPL libraries or proprietary agreements incompatible with free redistribution are forbidden.
- **Role of pure Rust:** Pure Rust remains the standard for novel algorithms, orchestration, safety-critical interfaces, data models, GPU shaders/pipelines (`wgpu`), and small self-contained formats.

---

## Decision 3: Non-Destructive Phase A Consolidation

Phase A consolidates the standalone sibling repositories into `projects/forge` without rewriting or deleting any Git history:

1. **Consolidated crates & paths:**
   - `projects/foundation` (`main`) -> `projects/forge/core/foundation` (package `"foundation"`)
   - `projects/render` (`master`) -> `projects/forge/domains/render/render` (package `"render"`)
   - `projects/crash-sim` (`main`) -> `projects/forge/domains/physics/crash-sim` (package `"crash-sim"`)
2. **History preservation:** Consolidation uses collision-free subtree merges (`git fetch` + `git merge -s ours --no-commit --allow-unrelated-histories` + `git read-tree --prefix=<dest>/ -u`) so `git log --follow` traces full file history across the merge.
3. **Archival sibling repos:** Standalone `projects/foundation`, `projects/render`, and `projects/crash-sim` remain intact and read-only on disk to preserve `ROADMAP.md` `commit:<repo>@<sha>` verification and rollback safety.
4. **`projects/timeline`:** Remains in the root Broadsword repository per `.gitignore` (`!/projects/timeline/`); `projects/forge`'s Node 1.8 timeline crate moves from `groups/shell/timeline` to `platform/timeline`.
5. **Determinism & Phase B deferral:** Phase A preserves `crash-sim` default CSV output and `render` golden images byte-for-byte. Cross-crate math, spatial, and tracing deduplication onto `core/foundation` is deferred to Phase B.
6. **Shared build folder:** All Cargo builds continue to use the root `build/` directory (`.cargo/config.toml`) and respect `disk_floor_gb = 20` (`broadsword.toml`); no per-crate `target/` directories are copied or created.

---

## Enforcement

- **Live workspace gate:** `scripts/forge_merge.py check-deps` runs `cargo metadata --format-version 1 --offline` on `projects/forge` and enforces:
  1. `classify_member` layout classification (`core`, `platform`, `domains/<domain>`, `host`; fail closed otherwise),
  2. Layer 0..3 dependency rules (and optional `--strict-no-intra-group` flagging `domains/<d> -> domains/<d>` edges),
  3. `core/foundation` zero-dependency L0 bedrock invariant,
  4. Relative `path =` containment within `workspace_root`, and
  5. DFS cycle detection over the workspace member dependency graph.
- **Broadsword Rust rule engine:** `crates/broadsword/src/deprule.rs` provides `Rules::four_layer_dag` (plus cycle detection in `check_edges` / `find_cycles`), while preserving `Rules::shipped()` and the `broadsword.exe` CLI intact so existing `broadsword` tests remain unbroken.
