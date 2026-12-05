# Broadsword — Working Rules

## Project & Repo Map
Broadsword is a modular Rust engineering, simulation, and creation ecosystem (`crates/broadsword` provides the build/test runner, disk guard, worktree manager, and MCP tooling).

Workload repositories live under `projects/` (git-ignored at the root except `projects/timeline/`):
- `projects/foundation` — Tier 0 std-only core (math, data structures, jobs, serialization, undo, plugins, tracing/logging).
- `projects/forge` — Unified ADR 0004 workspace (`core/*` shared crates and `groups/*` mode crates).
- `projects/crash-sim` — Soft-body/node-beam crash simulator, racing core, and CAD/Voronoi slices.
- `projects/render` — Software PBR/Lambert renderer, glTF directory player, and golden-image tests.
- `projects/timeline` — Headless timeline crate (also tracked in root repo / `publish/timeline.bundle`).

## Engineering Quality
- **Real tests only:** Never stub, fake, weaken, or skip assertions to make a test pass. Fix root causes, not symptoms.
- **Portability:** Never hardcode absolute paths or machine-specific tool locations in source files or `broadsword.toml`.
- **Simplicity:** Keep modules focused and cohesive. Do not invent new rule files, lint gates, or process bureaucracy unless asked.

## Build & Disk Discipline
- **Use Broadsword:** Prefer `build/bin/broadsword.exe build|test|check <project>` (or `broadsword run <project> -- cargo ...`) so builds share the `build/` target directory and respect the disk guard.
- **Shared build folder:** All crates use the root `build/` target directory (`.cargo/config.toml`). Never create per-worktree or per-crate `target/` copies.
- **Scratch area:** Put temporary files and logs in `scratch/` only; anything in `scratch/` is disposable.
- **Disk reserve:** Maintain at least the `disk_floor_gb` (20 GB) free-space reserve defined in `broadsword.toml`.

## Architecture Boundaries (ADR 0004)
Inside `projects/forge`:
- `groups/* -> core/*` is allowed.
- `groups/* -> groups/*` is forbidden (modes communicate through shared `core/` types only).
- `core/* -> groups/*` is forbidden.

## Safety Boundaries
- **Secrets:** Never read, print, log, or commit `.env`, API keys, or credentials.
- **Destructive & external actions:** Never delete source files or Git history, force-push, publish, push to remotes, or spend money / call paid external APIs without explicit user approval.

## Continuity
- Commit verified work locally in small, logical steps; run the relevant test suite before committing.
- Keep `ROADMAP.md` and `PROGRESS.md` factual and backed by verified files, commits, and test results.
