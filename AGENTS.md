# Broadsword — Working Rules

## Project & Repo Map
Broadsword is a modular Rust engineering, simulation, and creation ecosystem (`crates/broadsword` provides the build/test runner, disk guard, worktree manager, and MCP tooling).

Workload repositories live under `projects/` (git-ignored at the root except `projects/timeline/`):
- `projects/forge` — Unified ADR 0005 4-layer DAG workspace (`core/*`, `platform/*`, `domains/*/*`, `host/*`, `61` crates) including consolidated `core/foundation`, `domains/render/render`, and `domains/physics/crash-sim`.
- `projects/timeline` — Headless timeline crate (also tracked in root repo / `publish/timeline.bundle`; hosted crate lives at `projects/forge/platform/timeline`).
- `projects/foundation`, `projects/render`, `projects/crash-sim` — **Archival / read-only sibling repos on disk** (consolidated into `projects/forge` in Phase A while kept intact on disk for `ROADMAP.md` `commit:<repo>@<sha>` verification and rollback safety; do not develop new features there).

## Engineering Quality
- **Real tests only (Zero-tautological-test rule):** Never stub, fake, weaken, or skip assertions to make a test pass. Tests that assert mock echoes, `assert!(true)`, `x == x`, `.unwrap_or_default()` error masking, or finiteness without correctness are banned. Fix root causes, not symptoms.
- **4-Part Verification Policy (`docs/stage7/VERIFICATION_METHODOLOGY.md`):** Every fix, benchmark, and roadmap promotion MUST satisfy: (1) **Implementation Verification** (exact command, exit code `0`, exact pass/fail/ignored/skipped counts, `0` skips in zero-skip suites), (2) **Test Qualification** (negative/adversarial controls + selective mutation/fault-injection probes), (3) **Comparative Qualification** (speedup/optimization/accuracy claims compared against strong, properly configured conventional comparators on matched work/precision/models, explicitly reporting all **losing/failing cases**), and (4) **Independent Reproduction** (distinct reviewer role verifying raw artifacts and exact SHAs).
- **Mandatory Raw Evidence (`broadsword-evidence-v1`):** Verification and benchmark records MUST emit `broadsword-evidence-v1` JSON (`docs/templates/verification_evidence.json`) with exact 40-hex SHAs, command `argv`, hardware/software environment (never labeling `WARP`/CPU software fallback as hardware GPU acceleration, and never faking unsupported Linux targets), repetitions, counts, metrics, SHA-256 artifact hashes, and comparator results.
- **`[wrap first]` policy (ADR 0005):** Wrap mature C/C++ engineering libraries (FFmpeg C ABI, OpenColorIO, OpenCASCADE, PROJ/GDAL, CLAP/VST3, OpenUSD, LLDB/DAP) behind thin, bounded Rust FFI/ABI crates under `shared/native/` + `broadsword.toml` per ADR 0003 Option B2 (LGPL dynamic unmodified; permissive MIT/BSD/Apache-2.0 preferred; zero GPL linking) rather than re-implementing them in `std`-only Rust.
- **Portability:** Never hardcode absolute paths or machine-specific tool locations in source files or `broadsword.toml`.
- **Simplicity:** Keep modules focused and cohesive. Do not invent new rule files, lint gates, or process bureaucracy unless asked.

## Build & Disk Discipline
- **Use Broadsword:** Prefer `build/bin/broadsword.exe build|test|check <project>` (or `broadsword run <project> -- cargo ...`) so builds share the `build/` target directory and respect the disk guard.
- **Shared build folder:** All crates use the root `build/` target directory (`.cargo/config.toml`). Never create per-worktree or per-crate `target/` copies.
- **Scratch area:** Put temporary files and logs in `scratch/` only; anything in `scratch/` is disposable.
- **Disk reserve:** Maintain at least the `disk_floor_gb` (20 GB) free-space reserve defined in `broadsword.toml`.

## Architecture Boundaries (ADR 0005 — 4-Layer DAG)
Inside `projects/forge` (`python -I scripts/forge_merge.py check-deps` gate):
- **Layer 0 (`core/*`):** Allowed: `core/*` (acyclic). `core/foundation` is the L0 bedrock with **zero** internal or external dependencies. Forbidden: `platform/*`, `domains/*/*`, `host/*`.
- **Layer 1 (`platform/*`):** Allowed: `core/*`, `platform/*` (acyclic). Forbidden: `domains/*/*`, `host/*`.
- **Layer 2 (`domains/<domain>/*`):** Allowed: `core/*`, `platform/*`, `domains/<same-domain>/*` (acyclic). Forbidden: `domains/<other-domain>/*` (communicate through `core/*`/`platform/*` or compose in `host/*`), `host/*`.
- **Layer 3 (`host/*`):** Allowed: `core/*`, `platform/*`, `domains/*/*`, `host/*` (acyclic).
- **Workspace invariants:** Every `path =` dependency stays inside `projects/forge`, and no dependency cycles are permitted.

## Safety Boundaries
- **Secrets:** Never read, print, log, or commit `.env`, API keys, or credentials; checkpoint capture must never snapshot ignored secrets.
- **Local-Only Git & External Actions:** Operate strictly locally. Never run `git push`, remote CI triggers, off-machine uploads, `git gc --prune=now`, `git filter-repo`, or `push --force` without explicit user authorization.
- **Strict DINNERBELL Quarantine:** Keep `C:\Users\setup\Desktop\LL` (`93aa30c`) and research efforts `LL`, `TEMPER`, `LARE`, `LGRM`, `WARTHOG`, `LAZARUS` strictly read-only and untouched.
- **No Unilateral License Choice:** Do NOT select or commit an outbound distribution license for BROADSWORD or Forge without explicit user authorization; maintain `THIRD_PARTY_NOTICES.md` and `zero-GPL` linkage.
- **Destructive & Paid Actions:** Never delete source files or Git history, publish, or spend money / call paid external APIs without explicit user approval.

## Continuity
- Commit verified work locally in small, logical steps; run the relevant test suite before committing.
- Keep `ROADMAP.md` and `PROGRESS.md` factual and backed by verified files, commits, and test results.
