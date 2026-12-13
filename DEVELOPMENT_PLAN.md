# BROADSWORD — Development Plan

Authoritative engineering workflow, architecture build order, verification gates, and active backlog for Broadsword and `projects/forge`. Behavioral rules live in `AGENTS.md`; capability status lives in `ROADMAP.md` and generated `STATUS.md`.

---

## 1. Two-Repo Architecture & Build Order

Broadsword is organized into two local Git repositories:

1. **Broadsword Harness & Sidecar (Root Repository):**
   - `crates/broadsword/` — Windows-first Rust orchestrator (`lib.rs` + thin `main.rs`, stdio MCP server, task board, Git worktrees, fail-closed checkpoints/scrubbing, merge queue with LLM review fencing + `donecheck` + `perfgate`, RAM/CPU `slot_gate`, and shared `build/` target discipline).
   - `scripts/` & `clients/` — Stdlib-only Python governance, verification, benchmarking, and OpenAI/Codex adapters (`forge_merge.py`, `native_deps.py`, `verify_swarm.py`, `roadmap_status.py`, `housekeeping.py`, `check_ci_workflow.py`, `dinnerbell.py`, `tech_acq.py`).
   - `shared/native/` & `native/manifest.toml` — 10 SHA-256-pinned, zero-GPL `[wrap first]` C/C++ packages (`ffmpeg-lgpl 9.1`, `clap 1.2.11`, `lldb-dap 23.1.7`, `opencolorio 2.6.0`, `occt 8.0.2`, `proj-gdal 3.13.3`, `openusd-fixtures`, `openusd 26.08`, `oidn 2.5.1`, `embree 4.5.0`).
2. **Forge Product Workspace (`projects/forge/`, 63 crates):**
   - Enforces the strict **ADR 0005 4-Layer Acyclic DAG** (`python -I scripts/forge_merge.py check-deps`):
     - **Layer 0 (`core/*`, 9 crates):** `foundation` (zero dependencies), `adaptive-geom`, `agent-api`, `asset-db`, `live-link`, `mesh-kernel`, `numerics`, `reflect`, `scene`.
     - **Layer 1 (`platform/*`, 10 crates):** `audio-device`, `color`, `editor-shell`, `gpu`, `mediaio`, `nodegraph`, `text`, `timeline` (consolidated from `projects/timeline` in Stage 7 M6b), `vector2d`, `window-input`.
     - **Layer 2 (`domains/<domain>/*`, 43 crates across 12 domains):** `audio`, `cad`, `dev`, `eda`, `game` (incl. `crash-race`), `geo`, `image`, `media`, `model`, `physics` (incl. modular `crash-sim`, `crash-sim-core`, `crash-sim-io`), `render`, `sim`. Cross-domain edges are forbidden.
     - **Layer 3 (`host/*`, 1 crate):** `desktop-studio` (unified desktop application host + `studio_shell` presets/scripting, consolidated in M6b).
   - **Standalone Independence:** `projects/forge` resolves native SDKs from `forge.toml` / `FORGE_NATIVE_ROOT` without requiring `broadsword.toml`, while harness runs inject `FORGE_NATIVE_ROOT` and `FORGE_ALLOW_HARNESS_CONFIG=1`.
   - **Repo Topology Status:** `projects/forge` remains a separate local Git repository (git-ignored at root). Converting `projects/forge` to a pinned Git submodule vs merging into a monorepo is evaluated in `docs/stage7/FORGE_INDEPENDENCE_REPORT.md` §4 and requires explicit user authorization before modifying remotes or submodule topology.
   - **Archival Sibling Repos:** `projects/{foundation,render,crash-sim}` remain intact and read-only on disk for historical `ROADMAP.md` `commit:<repo>@<sha>` verification.

---

## 2. Standard Engineering Workflow

1. **Task Claims & Worktrees:** Every parallel task gets disjoint file claims (`broadsword task start`) and an isolated worktree under `worktrees/<project>/<task_id>` sharing root `build/` (`CARGO_TARGET_DIR = build/`). Maintain `disk_floor_gb >= 20` (`python -I scripts/housekeeping.py audit`).
2. **4-Part Verification Policy (`AGENTS.md`, `docs/stage7/VERIFICATION_METHODOLOGY.md`):**
   - **Implementation Verification:** Exact command, exit code `0`, exact pass/fail/ignored/skipped counts (`0` skips in zero-skip native suites).
   - **Test Qualification:** Zero tautological tests; negative/adversarial controls and selective mutation/fault-injection probes verify tests catch real defects.
   - **Comparative Qualification:** Performance/accuracy claims compare against strong, matched comparators (`faer`, L-BFGS, PCG/AMG, Rapier3d, Mitsuba/Blender) and report losing/failing cases candidly.
   - **Independent Reproduction:** Separate reviewer/verifier checks raw `broadsword-evidence-v1` artifacts and exact 40-hex SHAs.
3. **Tiered Verification Gates (`docs/stage7/DEVELOPMENT_EFFICIENCY_REPORT.md`):**
   - **Tier 0 (Pre-commit / local):** `cargo fmt --check`, `forge_merge.py check-deps`, targeted `cargo clippy` / `cargo test` on affected crates, `roadmap_status.py --check-status`, `check_ci_workflow.py`.
   - **Tier 1 (Harness & sidecar):** `build/bin/broadsword.exe test broadsword`, Python `scripts/` + `clients/` unittest suites.
   - **Tier 2 (Forge zero-skip native + GPU/physics gates):** `python -I scripts/verify_swarm.py` (`8/8` lanes, `9/9` native suites with `0` skips).
   - **Tier 3–4 (Full workspace & release qualification):** `cargo test --locked --workspace`, release `perfgate` headroom/CV checks, and independent review.
4. **Continuity:** Update `ROADMAP.md`, regenerate `STATUS.md` via `python -I scripts/roadmap_status.py --write-status`, and record verified SHAs in `PROGRESS.md` and `LAB_LOG.md`.

---

## 3. Active Engineering & Infrastructure Backlog

Use the [Broadsword delivery plan](docs/DELIVERY_PLAN.md) to assign root, Forge and integration work. It maps each roadmap goal to proposed work packages, prerequisites, ownership boundaries and acceptance checks. Start with [the first dispatch](docs/DELIVERY_PLAN.md#first-dispatch). Check current behavior before implementing an older backlog entry.

*(Consolidated from retired `IDEAS.md` — resolved Stage 7 M1a–M6b items removed; remaining genuine engineering items retained below.)*

### Forge Domain & Studio Priorities (`ROADMAP.md` Phases D–F)
- **Domain DAG Wiring (`3.11`–`3.26`):** Wire `assemblies-drawings` onto `brep-kernel`/`parametric-cad`; wire `compositor`, `nle`, `motion-graphics`, and `daw` onto `nodegraph`/`timeline`/`mediaio`/`audio-dsp`; wire `sim/*` (`fem`, `cfd`, `multiphysics`, `block-sim`, `matrix-lang`) onto `core/numerics` + `core/mesh-kernel` + `nodegraph`; wire `debugger-profiler`/`semantic-index` into `code-editor`.
- **Hardware-Blocked Nodes (`1.1`, `1.10`, `2.2`, `3.2` Camry):** Physical stylus pressure/tilt curve calibration (`1.1`, `2.2`), 1-hour physical audio loopback soak (`1.10`), and full CCSA Camry LS-DYNA validation (`\\EVO-X3` network archive) remain explicitly blocked on hardware/archive availability.
- **Asset & Rendering Quality:** Ingest open-licensed artist `.usd` human assets (`4.3`), address remaining path-tracer glass shadow-halo / 1024spp variance, and evaluate future `wgpu` cooperative-matrix support for `NeDO`.

### Broadsword Harness & Sidecar Improvements
- **MCP `run` Argument Boundary & Queue Cancel:** Preserve element boundaries instead of flattening through `cmd /C`, and support cancelling a queued (not-yet-running) MCP call.
- **Queue Operational Ergonomics:** Add `queue run --all` to drain runnable entries serially without multi-caller `exit 4` races; run the non-gating shadow reviewer asynchronously *after* merge fast-forward rather than holding the merge window; inspect `.gitattributes` via `git diff --attr-source=<tip>` during `wtgit` diffing.
- **Secret Filter Precision:** Narrow `.env*` matching to `.env` / `.env.<name>` where safe so unrelated filenames like `.envoy.yaml` retain checkpoint coverage, and replace `|`-delimited `secret_skipped` serialization with unambiguous escaping.
- **Bench & Scorer Hygiene:** Forward Claude CLI `stderr` into `bench/reviewer/run.py` `error` JSON, support OpenAI Responses API models cleanly in benchmark runners, and test long-horizon multi-step agent rule adherence.
- **Unix Done-Check Containment:** Add Linux cgroup / `PR_SET_CHILD_SUBREAPER` process-tree containment for off-Windows `donecheck` execution.
