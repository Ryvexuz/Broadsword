# Broadsword

Broadsword is a Windows-first Rust engineering, simulation, and AI-orchestrated development ecosystem consisting of two local repositories:

1. **Broadsword Harness (this root repo):**
   - `crates/broadsword/` — Pure-`std` Rust CLI & stdio MCP orchestrator (task board, Git worktrees, fail-closed checkpoints/secret scrubbing, and disk guard enforcing `>= 20 GB` free space).
   - `scripts/` & `clients/` — Stdlib-only Python governance gates (`forge_merge.py`, `native_deps.py`, `verify_swarm.py`, `roadmap_status.py`, `housekeeping.py`) and model wrappers.
   - `shared/native/` — 10 SHA-256-pinned, zero-GPL `[wrap first]` C/C++ packages (`FFmpeg`, `CLAP`, `LLDB-DAP`, `OpenColorIO`, `OpenCASCADE`, `PROJ/GDAL`, `OpenUSD`, `OIDN`, `Embree`).
2. **Forge Product Workspace (`projects/forge/`):**
   - Standalone **63-crate** Rust workspace following the ADR 0005 4-layer acyclic DAG (`core/*` -> `platform/*` -> `domains/<domain>/*` -> `host/desktop-studio`), decoupled from `broadsword.toml` via `forge.toml` / `FORGE_NATIVE_ROOT`.

> **Platform Status:** Windows-first (`x86_64-pc-windows-msvc` primary verified host; `platform/window-input`, `render`, `desktop-studio`, and `crates/broadsword` gate Win32 FFI explicitly behind `cfg(windows)`).

---

## Offline Windows bootstrap

One command: `python -I -B scripts/bootstrap.py`

Run in the root from a terminal with Git, Python 3.11+, Rust 1.89+ for x86_64 Windows MSVC, the MSVC linker and Windows SDK. Restore two Git checkouts (this root and `projects/forge`), their tracked lockfiles, the matching Cargo cache and the pinned native packages under `shared/native` first. See [MOVING.md](docs/MOVING.md) for the required and optional SDKs.

This builds the CLI and Forge mediaio offline, runs the root JSON tests, Forge arena tests and FFmpeg dynamic-library version and LGPL check, and installs the tested CLI at `build/bin/broadsword.exe` only when absent. Existing installations stay untouched. These are smoke tests. Run the wider suites separately. To repeat in disposable clean copies of both local main branches, use `python -I -B scripts/fresh_clone_check.py` directly outside a Broadsword job.

**Linux (`x86_64-unknown-linux-gnu`):** Run the same command (`python3 -I -B scripts/bootstrap.py` when `python` is not aliased) in a terminal with Git, Python 3.11+, Rust 1.89+ for `x86_64-unknown-linux-gnu`, and a C/C++ linker. Stage the local Linux native SDKs into `shared/native` first via `python3 -I -B scripts/stage_linux_native.py` (or point `FORGE_NATIVE_ROOT` at a verified staged Linux native root). Bootstrap runs the same offline CLI, Forge `foundation`, and `mediaio` FFmpeg LGPL checks and installs the tested executable at `build/bin/broadsword` only when absent. To rehearse against disposable clean copies of both local `main` branches on Linux, run `python3 -I -B scripts/fresh_clone_check.py` outside any Broadsword job.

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

## Broadsword UI

On Linux run `scripts/broadsword-ui.sh`. It builds under the shared heavy-build lock when needed, copies the icon and launcher to `build/release/`, and opens a Firefox window with an `xdg-open` fallback. A linked worktree builds its own UI and reads the main checkout. Add `--no-open` to print the launch link to stdout instead of opening a browser.

The session key never appears on a command line, where other local users could read it through `/proc/<pid>/cmdline`. The browser is opened on a one-time link, `http://127.0.0.1:<port>/launch/<code>`. On first use the server replies with a redirect to `/#<key>`. The page moves the key into `sessionStorage` and removes it from the address bar. After that the code is dead, so a copy left in a process list, terminal scrollback or browser history can't start another session. An unused launch link expires after 60 seconds (or 10 minutes with `--no-open`). On Linux the server also checks that the redeeming connection belongs to the same user, which closes the race against another user reading the browser's command line. `--no-open` prints only this one-time link, never the session key. Paste it into the browser yourself instead of passing it to a command, and run the command again if the link expired or was already used. The key is compared in constant time.

The server exits after 10 minutes without API traffic, for example after a suspend. An open page then shows a notice: "Refresh failed · <error> Reopen Broadsword if the session expired." Run the launcher again for a new session. With `--no-open` the server keeps running until you stop it. It handles at most 12 connections at once. Further connections are closed without a reply until one finishes, and the page shows a refresh error that clears on the next successful refresh.

Run `scripts/install-ui-launcher.sh` once from the checkout you want to keep. It creates the executable, gitignored `Broadsword.desktop` here and installs the GNOME app entry and icon under `$XDG_DATA_HOME` (default `~/.local/share`). Use Activities → Broadsword or `gio launch ./Broadsword.desktop` if Files opens it in Text Editor. Rerun setup after moving the checkout.

Forge’s interactive presenter still requires Win32. This Rust binary reuses the harness JSON parser and embeds its own web assets, so Linux works independently of Studio development. The session listens on loopback only. Local evidence refreshes every 30 seconds and `gh run list` every two minutes. **Try it** runs fixed commands on trusted local builds, preferring `build/` over agent caches in `~/.cache/bs-target-*/`. Studio runs a headless model and material script. The survey and roadmap describe recorded results.

The 256 and 512 PNGs in `crates/broadsword-ui/assets/icon/` were rendered from `broadsword.svg` with the installed PyGObject GdkPixbuf 2.0 API, using `Pixbuf.new_from_file_at_scale(path, n, n, True)` then `savev(output, "png", [], [])` for each size.

---

## Authoritative Documentation

- `AGENTS.md` — Working rules, project map and Forge layers.
- `ROADMAP.md` — Single authoritative 71-node capability roadmap (`0.1`–`5.4`), engineering phase summary, waivers, and open decisions.
- `STATUS.md` — Machine-generated capability status matrix (`python -I scripts/roadmap_status.py --write-status`; do not hand-edit).
- `DEVELOPMENT_PLAN.md` — Repo topology, build order and backlog.
- `docs/ARCHITECTURE.md` — Harness lifecycle, Forge 4-layer DAG, and native SDK resolution architecture.
- `docs/CONFIG.md` — Complete `broadsword.toml` configuration key reference.
- `docs/MOVING.md` — Machine migration and bootstrap instructions.
- `docs/stage7/` — Stage 7 ("The Reforging") engineering reports, registries, and benchmarks.
