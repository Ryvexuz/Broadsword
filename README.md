# Broadsword

Broadsword is a Windows-first Rust engineering, simulation, and AI-orchestrated development ecosystem consisting of two local repositories:

1. **Broadsword Harness (this root repo):**
   - `crates/broadsword/` — Pure-`std` Rust CLI & stdio MCP orchestrator (task board, Git worktrees, fail-closed checkpoints/secret scrubbing, merge queue with fenced LLM review, `donecheck`, `perfgate`, RAM/CPU slot admission, and disk guard enforcing `>= 20 GB` free space).
   - `scripts/` & `clients/` — Stdlib-only Python governance gates (`forge_merge.py`, `native_deps.py`, `verify_swarm.py`, `roadmap_status.py`, `check_ci_workflow.py`, `housekeeping.py`) and model wrappers.
   - `shared/native/` — 10 SHA-256-pinned, zero-GPL `[wrap first]` C/C++ packages (`FFmpeg`, `CLAP`, `LLDB-DAP`, `OpenColorIO`, `OpenCASCADE`, `PROJ/GDAL`, `OpenUSD`, `OIDN`, `Embree`).
2. **Forge Product Workspace (`projects/forge/`):**
   - Standalone **63-crate** Rust workspace following the ADR 0005 4-layer acyclic DAG (`core/*` -> `platform/*` -> `domains/<domain>/*` -> `host/desktop-studio`), decoupled from `broadsword.toml` via `forge.toml` / `FORGE_NATIVE_ROOT`.

> **Platform Status:** Windows-first (`x86_64-pc-windows-msvc` primary verified host; `platform/window-input`, `render`, `desktop-studio`, and `crates/broadsword` gate Win32 FFI explicitly behind `cfg(windows)`).

---

## Offline Windows bootstrap

One command: `python -I -B scripts/bootstrap.py`

Run in the root from a terminal with Git, Python 3.11+, Rust 1.89+ for x86_64 Windows MSVC, the MSVC linker and Windows SDK. Restore two Git checkouts (this root and `projects/forge`), their tracked lockfiles, the matching Cargo cache and the pinned native packages under `shared/native` first. See [MOVING.md](docs/MOVING.md) for the required and optional SDKs.

This builds the CLI and Forge mediaio offline, runs the root JSON tests, Forge arena tests and FFmpeg dynamic-library version and LGPL check, and installs the tested CLI at `build/bin/broadsword.exe` only when absent. Existing installations stay untouched. These are smoke tests. Run the wider suites separately. To repeat in disposable clean copies of both local main branches, use `python -I -B scripts/fresh_clone_check.py` directly outside a Broadsword job.

## Common Commands

All Cargo builds share the root `build/` target directory (`.cargo/config.toml`). Never create per-crate `target/` folders.

### Harness & Root Governance
```powershell
# Run harness test suite (or bootstrap via cargo test --locked -p broadsword)
build\bin\broadsword.exe test broadsword

# Python tooling & client suites
python -I -B -m unittest discover -s scripts -p "test_*.py"
python -I -B -m unittest discover -s clients -p "test_*.py"

# Governance & hygiene gates
python -I -B scripts/forge_merge.py check-deps
python -I -B scripts/roadmap_status.py --check-status
python -I -B scripts/check_ci_workflow.py
python -I -B scripts/housekeeping.py audit
```

### Forge Product Workspace (`projects/forge`)
```powershell
# Via Broadsword harness (injects FORGE_NATIVE_ROOT and shared build/)
build\bin\broadsword.exe build forge
build\bin\broadsword.exe test forge
python -I -B scripts/verify_swarm.py

# Standalone (requires forge.toml or FORGE_NATIVE_ROOT)
cargo test --manifest-path projects/forge/Cargo.toml --offline --locked -p timeline -p desktop-studio
```

---

## Authoritative Documentation

- `AGENTS.md` — Working rules, 4-part verification policy, ADR 0005 boundaries, and safety/quarantine guardrails.
- `ROADMAP.md` — Single authoritative 71-node capability roadmap (`0.1`–`5.4`), engineering phase summary, waivers, and open decisions.
- `STATUS.md` — Machine-generated capability status matrix (`python -I scripts/roadmap_status.py --write-status`; do not hand-edit).
- `DEVELOPMENT_PLAN.md` — Development workflow, verification tiers, repo topology status, and active backlog.
- `docs/ARCHITECTURE.md` — Harness lifecycle, Forge 4-layer DAG, and native SDK resolution architecture.
- `docs/CONFIG.md` — Complete `broadsword.toml` configuration key reference.
- `docs/MOVING.md` — Machine migration and bootstrap instructions.
- `docs/stage7/` — Stage 7 ("The Reforging") engineering reports, registries, and benchmarks.
