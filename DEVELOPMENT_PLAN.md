# BROADSWORD — Development Plan

Authoritative engineering workflow, architecture build order, verification gates, and active backlog for Broadsword and `projects/forge`. Behavioral rules live in `AGENTS.md`; capability status lives in `ROADMAP.md` and generated `STATUS.md`.

---

## 1. Two-Repo Architecture & Build Order

Broadsword is organized into two local Git repositories:

1. **Broadsword Harness & Sidecar (Root Repository):**
   - `crates/broadsword/` — Windows-first Rust orchestrator (`lib.rs` + thin `main.rs`, stdio MCP server, task board, Git worktrees, fail-closed checkpoints/scrubbing, merge queue with LLM review fencing + `donecheck` + `perfgate`, RAM/CPU `slot_gate`, and shared `build/` target discipline).
   - `scripts/` & `clients/` — Stdlib-only Python governance, verification, benchmarking, and OpenAI/Codex adapters (`forge_merge.py`, `native_deps.py`, `verify_swarm.py`, `roadmap_status.py`, `housekeeping.py`, `check_ci_workflow.py`, `dinnerbell.py`, `tech_acq.py`).
   - [Native manifest](native/manifest.toml) — ten bundles with pinned archive digests. Nine have runtime or ABI tests. The tenth supplies the OpenUSD Kitchen_set fixture. The [N01 replay](PROGRESS.md) found legacy receipts on all ten installed bundles. Strict status and offline bootstrap require a verified extraction recipe and staged file digests. Runtime success alone cannot establish provenance.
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

Use the [delivery plan](docs/DELIVERY_PLAN.md) for prerequisites and [progress log](PROGRESS.md) for completed work and remaining limits. The [Stage 7 entry baseline](docs/stage7/ARCHITECTURAL_BASELINE.md) counted 61 crates before consolidation and splitting finished. The current [workspace](projects/forge/Cargo.toml) has 63 crates. Preserve the original measurement with its revision.

### Proposed corrections to historical node descriptions · 13 December 2026

The following working descriptions preserve the milestone decisions in [ROADMAP.md](ROADMAP.md). The linked node notes include older plans and results. Use the remaining checks below when scheduling new work. The [editor decision](docs/nodes/2.10.md) retired the former second language target on 6 December 2026. Keep it in historical records only.

| Node | Current evidence | Remaining check |
|---|---|---|
| [1.7](docs/nodes/1.7.md) | The [shared graph document](projects/forge/platform/nodegraph/src/document.rs) supports edits, nested assets and history. Studio scripts exercise a material subset. | Keep the framework milestone. Check visual authoring and round trips separately. The old 500-node timings describe their fixtures. |
| [1.10](docs/nodes/1.10.md) | Audio is in progress. [Synthetic duplex tests](projects/forge/platform/audio-device/tests/synthetic.rs) cover latency and continuity. | Measure physical loopback below 10 ms and zero dropouts over one hour (X03). |
| [1.11](docs/nodes/1.11.md) | [Native OpenColorIO](projects/forge/platform/color/tests/ocio_native.rs) runs alongside the simpler transforms. | Compare one reference image across Studio modes, including display and transfer settings (R02). |
| [2.10](docs/nodes/2.10.md) | [Editor checks](projects/forge/domains/dev/code-editor/examples/editorcheck/servers.rs) cover Rust completion and shifted definitions. The 100 MB workload passed locally. | Keep Rust as the active language. Verify editor integration separately from the headless server probe. |
| [3.10](docs/nodes/3.10.md) | [OpenCASCADE](projects/forge/domains/cad/brep-kernel/tests/step_fillet.rs) imports STEP, fillets a selected edge and reopens the export. | Obtain an independent CAD application’s solidity, units and topology results (X04). |
| [3.11](docs/nodes/3.11.md) | [Feature regeneration](projects/forge/domains/cad/parametric-cad/src/features.rs) already uses B-rep solids and semantic references. | Recheck downstream face resolution, invalidation, suppression, undo and failed dimension edits (C02). |
| [3.12](docs/nodes/3.12.md) | [Assembly dependencies](projects/forge/domains/cad/assemblies-drawings/Cargo.toml) include foundation. The drawing fixture is separate from the regenerated part. | Drive ten parts from current geometry, test conflicting mates and reimport dimensioned DXF after an edit (C03). |
| [3.24](docs/nodes/3.24.md) | [PROJ and GDAL](projects/forge/domains/geo/gis-core/tests/proj_gdal_native.rs) exercise transforms, geodesics, rasters and vector data. | Validate a real OSM and elevation pair with independently checked coordinates, units and distances (Y01). |
| [3.25](docs/nodes/3.25.md) | [LLDB-DAP](projects/forge/domains/dev/debugger-profiler/tests/lldb_dap_e2e.rs) runs breakpoint and variable tests against a compiled C fixture. | Debug a Rust program from the editor and exercise failure and cleanup (DVE02). |
| [3.26](docs/nodes/3.26.md) | [Tree-sitter extraction](projects/forge/domains/dev/semantic-index/src/cst_index.rs) covers Rust, Python and JSON syntax. | Check project-wide binding identity, rename collisions and dead-code results against compiler or language-service evidence (DVE03). |
| [5.1](docs/nodes/5.1.md) | The [asset store](projects/forge/core/asset-db/docs/CONTRACT.md) persists verified revisions. The scripted material path reached Game View and DCC. | Exercise larger artist-authored textures, invalidation and reload through both consumers (S05). |
| [5.2](docs/nodes/5.2.md) | [LiveDocument](projects/forge/core/live-link/src/lib.rs) binds supported CAD parts, analysis records and physical revisions. | Carry the revised part through qualified stress analysis into a running level (F02, G05, H04). |
| [5.3](docs/nodes/5.3.md) | The [operation inventory](docs/stage7/STUDIO_COMMAND_MATRIX.json) maps providers and exposes UI and parameter gaps. | Implement missing public bindings and build a playable level from a brief through that interface (API02–03). |
| [5.4](docs/nodes/5.4.md) | [Shell context](projects/forge/host/desktop-studio/src/shell_context.rs) survives Model, Paint, Engine and Edit switches. | Complete the remaining domain adapters and validate the combined workflows in one window (H05–06). |

### Forge Domain & Studio Priorities (`ROADMAP.md` Phases D–F)
- **Domain integration.** Follow the C, W, L, F and DVE packages. Compose media and audio across domains in the host or through platform interfaces. CFD already uses shared numerical norms. Verify each remaining connection against a real workflow.
- **Hardware-Blocked Nodes (`1.1`, `1.10`, `2.2`, `3.2` Camry):** Physical stylus pressure/tilt curve calibration (`1.1`, `2.2`), 1-hour physical audio loopback soak (`1.10`), and full CCSA Camry LS-DYNA validation (`\\EVO-X3` network archive) remain explicitly blocked on hardware/archive availability.
- **Asset & Rendering Quality:** Ingest open-licensed artist `.usd` human assets (`4.3`), address remaining path-tracer glass shadow-halo / 1024spp variance, and evaluate future `wgpu` cooperative-matrix support for `NeDO`.

### Broadsword Harness & Sidecar Improvements
- **CLI and MCP.** Keep the [native argument and cancellation regressions](crates/broadsword/tests/mcp_call.rs) from K01–02. Single shell lines retain shell semantics. Recheck subprocess containment under contention (J03–04).
- **Merge queue.** `queue run --all` already drains runnable entries. Keep the [ownership tests](crates/broadsword/tests/queue/locks.rs) and [reviewed-tip attributes](crates/broadsword/src/wtgit.rs). Q02 releases the lane before advisory comparisons. The original driver still waits and interrupted advisory work can remain deferred. Address shared state and selective verification in Q03–04.
- **Checkpoint exclusions.** [Path checks](crates/broadsword/src/git.rs) already allow `.envoy.yaml` and protect `.env`, `.envrc` and variants starting with `.env.`, `.env-` or `.env_`. Keep the [escaped list format](crates/broadsword/src/record.rs) for `secret_skipped` compatible with existing records. Repeat the synthetic delimiter checks with real Unix filenames when that platform is available.
- **Benchmark scoring.** The [CLI receipt handler](bench/cli_result.py) records bounded, redacted diagnostics. The reviewer and coder share [Chat and Responses parsing](bench/reviewer/run_openai.py). New replay receipts bind the prompts and model. Legacy inputs remain unverified. Keep live-provider rankings separate from offline checks. [O02](docs/DELIVERY_PLAN.md#o02) covers long-task rule adherence.
- **Unix Done-Check Containment:** Add Linux cgroup / `PR_SET_CHILD_SUBREAPER` process-tree containment for off-Windows `donecheck` execution.
