# Broadsword Architecture (`docs/ARCHITECTURE.md`)

Concise architectural reference for the Broadsword harness and the `projects/forge` workload workspace.

---

## 1. Repository Topology

| Component | Location | Language / Edition | Responsibility |
|---|---|---|---|
| **Broadsword Harness** | `crates/broadsword/` | Pure-`std` Rust 2021 (`lib.rs` + thin `main.rs`) | CLI & stdio MCP server, task board, worktrees, checkpoints, merge queue + LLM reviewer + `donecheck` + `perfgate`, RAM/CPU `slot_gate`, disk guard |
| **Python Sidecar** | `scripts/`, `clients/`, `bench/` | Python 3.11+ (stdlib only) | `forge_merge.py` (ADR 0005 DAG & duplication lint), `native_deps.py`, `verify_swarm.py`, `roadmap_status.py`, `housekeeping.py`, `check_ci_workflow.py`, `dinnerbell.py`, `tech_acq.py`, OpenAI/Codex wrappers |
| **Native `[wrap first]` SDKs** | `shared/native/`, `native/manifest.toml` | Prebuilt C/C++ DLLs & tools | 10 SHA-256-pinned, zero-GPL packages (`ffmpeg-lgpl`, `clap`, `lldb-dap`, `opencolorio`, `occt`, `proj-gdal`, `openusd-fixtures`, `openusd`, `oidn`, `embree`) |
| **Forge Workspace** | `projects/forge/` | Rust (`63` workspace crates) | Standalone 4-layer acyclic DAG product suite (`core/*` -> `platform/*` -> `domains/*/*` -> `host/*`) |
| **Archival Provenance** | `projects/{foundation,render,crash-sim}/` | Separate read-only Git repos | Pre-consolidation commit history retained for `ROADMAP.md` `commit:<repo>@<sha>` verification |

---

## 2. Broadsword Harness Lifecycle

1. **Configuration (`crates/broadsword/src/config.rs`, `docs/CONFIG.md`):**
   - Loads `broadsword.toml` with strict duplicate-key rejection, `\"`/`\\` escape parity with Python `tomllib`, disjoint managed-directory invariants (`scratch_dir`, `build_dir`, `state_dir`, `install_dir`, `worktrees_dir`), and `disk_floor_gb >= 20`.
2. **Task & Worktree Isolation (`task.rs`, `worktree.rs`, `slot_gate.rs`):**
   - Enforces disjoint file claims, RAM/commit-charge + CPU admission (`slot_gate.rs`), and isolated task worktrees under `worktrees/<project>/<task_id>` sharing root `build/`.
3. **Checkpoint, Scrubbing & Execution (`git.rs`, `wtgit.rs`, `scrub.rs`, `job/*`):**
   - Unified `GitCmd` + memoised `scrub::child_env` strips `.env` secrets and `*_KEY`/`*_TOKEN`/`*_SECRET` vars, filters SSH/TLS keys & credential files out of checkpoints, and injects `FORGE_NATIVE_ROOT` + `FORGE_ALLOW_HARNESS_CONFIG=1` into Forge runs.
4. **Merge Queue & Review Gate (`queue/*`, `reviewer.rs`, `donecheck.rs`, `perfgate.rs`):**
   - Verifies brief provenance (`main` briefs dir + `brief_sha256`), fences untrusted diffs with per-call random delimiters (`<<<BEGIN_UNTRUSTED_DIFF_<id>>>>`), scans for prompt-injection directives, runs mechanical `donecheck` + release `perfgate` headroom/CV checks, and requires independent/shadow agreement on `--risk high`.

---

## 3. Forge 4-Layer Acyclic DAG (`ADR 0005`)

Enforced mechanically by `python -I scripts/forge_merge.py check-deps` (DAG boundaries, L0 `foundation` zero-dependency rule, workspace containment, cycle detection, and conceptual duplication lint):

```text
Layer 3: host/* (1 crate)
  └── desktop-studio (unified Win32/wgpu host, CapabilityPipeline, ProviderRegistry, studio_shell)
        │
Layer 2: domains/<domain>/* (43 crates across 12 domains; zero cross-domain edges)
  ├── audio (audio-dsp, daw)          ├── image (brush-engine, raster, texture-author)
  ├── cad (5 crates)                  ├── media (compositor, motion-graphics, nle)
  ├── dev (3 crates)                  ├── model (5 crates)
  ├── eda (eda-pcb)                   ├── physics (crash-sim, crash-sim-core, crash-sim-io, destruction, fluids, rigid-body, soft-body)
  ├── game (crash-race, game-editor, game-runtime)
  ├── geo (gis-core)                  ├── render (adaptive-render, path-tracer, render, studio-render)
  └── sim (6 crates)
        │
Layer 1: platform/* (10 crates; core/* + acyclic platform/*)
  └── audio-device, color, editor-shell, gpu (single GpuContext), mediaio (FFmpeg/OIDN/PNG/WAV),
      nodegraph (wasmi bounded), text, timeline (merged export.rs -> mediaio::wav), vector2d, window-input (DesktopWindow)
        │
Layer 0: core/* (9 crates; acyclic core/* only)
  └── foundation (ZERO deps: math, spatial, hash, sha256, f16, json, dynlib, jobs, native, undo, trace)
      adaptive-geom, agent-api, asset-db, live-link, mesh-kernel, numerics (opt-in nedo), reflect, scene
```

---

## 4. Native SDK Resolution (`forge.toml` / `FORGE_NATIVE_ROOT`)

`projects/forge/core/foundation/src/native.rs` (`NativeLocator`) resolves native SDKs fail-closed in strict order:
1. `FORGE_<LIB>_DIR` (with compat fallback `BROADSWORD_<LIB>_DIR` when set).
2. `FORGE_NATIVE_ROOT` (`<root>/<pkg>` or `<root>/shared/native/<pkg>`, traversal-checked).
3. Walk-up discovery for `forge.toml` (ignoring crate-local `[crate]` TOMLs).
4. Walk-up fallback to `broadsword.toml` **only** when `FORGE_ALLOW_HARNESS_CONFIG=1` is explicitly injected by the harness.

All DLL/shared-library loads pass through fail-closed `foundation::dynlib::DynLib` (canonical regular paths + `LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` on Windows; zero `LoadLibraryW` bare-name fallbacks).

---

## 5. Git Push & Checkpoint Ref Hygiene (`REV-SEC-S12`)

- **Local-Only Operational Refs:** Checkpoint refs under `refs/broadsword/*` (`refs/broadsword/checkpoints/*`, `refs/broadsword/checkpoints-ignored/*`) are strictly local operational state and must never be pushed to remote repositories.
- **No Unbounded Mirror Pushes:** `git push --mirror` (and any refspec publishing `refs/broadsword/*`) is prohibited without explicit user authorization.
- **Remote Push Gate:** All `git push`, `--force`, or remote CI actions require explicit user authorization; `M1a` also keeps ignored-file checkpoint capture disabled by default unless project-explicitly allowlisted.
