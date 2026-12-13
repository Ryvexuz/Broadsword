# Moving Broadsword to another drive or PC

Broadsword is portable by design: every path is relative to the project root, and the pause hook finds the root through Git. A few things are tied to one machine, so after a move, do these once.

## Before unplugging

1. **Nothing running.**
   - `broadsword task list --status running` is empty (or only tasks you deliberately leave for later).
   - `broadsword queue list` has no `running` entry.
   - `broadsword jobs` shows nothing `running`.
2. **Everything committed.**
   - `git status` is clean in the root and `projects/forge`.
3. **Backed up.**
   - Keep a verified local backup of both histories, the Cargo cache and staged native SDKs.
   - An external drive is a single copy that travels, so don't skip this.

## On the new PC (or at the new drive letter)

1. **Install the tools:** Rust (stable, MSVC on Windows), Python 3, Git, and Claude Code.
2. **Repair the worktrees.** Git stores worktree locations as full paths. In the root and `projects/forge`, run `git worktree repair`, then `git worktree prune` to drop any that no longer exist.
3. **Point the reviewer at this PC's Claude CLI.** Set `BROADSWORD_REVIEWER_CLI` to its full path. Find it with `where claude` or under `%LOCALAPPDATA%`. It is never written into a file.
4. **Bootstrap offline from the root.** Run `python -I -B scripts/bootstrap.py` in a plain terminal. This bootstraps Windows x86_64 MSVC with Git, Python 3.11+, Rust 1.89+, MSVC build tools and Windows SDK. Reviewer tools and accounts are unnecessary for this check.
   - Restore both repositories including their Git metadata and Cargo.lock, with Forge at `projects/forge`. Supply the local Cargo cache for both lockfiles. No download, registration or automatic cleanup runs.
   - Restore the SDK trees under `shared/native`, or point `FORGE_NATIVE_ROOT` at that directory. Match `native/manifest.toml` including licenses, required files and staging receipts. Required packages are FFmpeg LGPL, CLAP, LLDB-DAP, OpenColorIO, OpenCASCADE, PROJ/GDAL and OpenUSD fixtures. OpenUSD native, OIDN and Embree are optional for this check. The script checks layout and receipts, without recomputing upstream archive hashes.
   - The dedicated nonincremental `bootstrap` profile under the shared `build/` folder leaves normal debug and release outputs alone. The script builds the CLI and Forge mediaio, runs JSON, arena and staged FFmpeg version and LGPL tests, and tries the new CLI. It uses a same-volume hard link for a first install in `build/bin`. A pre-existing runner is inventoried and preserved. To upgrade one deliberately, follow the usual build and install procedure separately.
   - To test local main branches without uncommitted changes, run `python -I -B scripts/fresh_clone_check.py` outside any job. That command borrows Git objects into a scratch path containing spaces and reads the parent’s SDKs. It installs only in that disposable root. Save its timestamped log before scratch expires.
5. **Restore the playbook.** Run `python -I scripts/sync_playbook.py`. It writes the playbook into this PC's `~/.claude/AI_DEV_PLAYBOOK.md`. Then copy `state/claude-memory/CLAUDE.md` to `~/.claude/CLAUDE.md` if that file doesn't exist yet.
6. **Restore Claude's notes.** Claude Code keys its project memory to the folder path, so at a new path it starts empty. The notes from the old PC are in `state/claude-memory/`. In the first session, ask Claude to read them and save them into its memory again.
7. **OpenAI through ChatGPT:** run `npm install -g @openai/codex`, then `codex login` (use `--device-auth` if no browser opens). It is needed for the `codex` reviewer and benchmark backend.
8. **The `.env` file** moves with the drive. If this PC has its own `OPENAI_API_KEY` in its environment, the OpenAI client warns when that key and the `.env` key differ.

## Machine-dependent settings

- `ram_warn_percent` is a percentage, so it scales from a 16 GB PC to a 128 GB one. `task start` will refuse new tasks above it once the RAM-gate task is merged; until then, the orchestrator checks it by hand.
- `disk_floor_gb` and `job_disk_reserve_gb` are absolute numbers for the drive that holds the project. Check they suit the external drive.
- `max_agents` (6) is the ceiling. With more RAM, it can go higher; raise it in `broadsword.toml`.

## The 128 GB unified-memory PC

That PC is a GMKtec mini PC, probably the EVO-X3; confirm the model on it. Its published specs:
- an AMD Ryzen AI Max+ 395, with 16 cores and 32 threads;
- a Radeon 8060S integrated GPU (40 CUs);
- 128 GB of soldered LPDDR5X-8000, of which up to 96 GB can go to the GPU;
- two PCIe 4.0 M.2 slots;
- USB4;
- OCuLink with PCIe x4 for an external GPU (not hot-plug).

Its 128 GB is shared between the CPU and the GPU, and the split (for example 64/64) is set in that PC's BIOS (the UMA frame buffer or GPU memory size setting). It is quick to change, so pick the split that fits the work at the time. It may be on an auto mode. Use the USB4 port for the project drive, the fastest external link it has. Usually that means the GPU gets a small fixed share, and Windows lends it more system RAM on demand, so most of the 128 GB shows up as system RAM. Task Manager shows this as a small "dedicated" and a large "shared" GPU memory. If so, the RAM gate already counts what the GPU borrows, because it measures used RAM. Confirm on the PC before relying on it. Windows only reports the CPU's share as RAM.

1. **Check the split.** Task Manager â†’ Performance: Memory shows the system share and GPU shows the dedicated share. Or run `systeminfo | findstr Memory`.
2. **What Broadsword needs:** coders, cargo builds and test runs use system RAM. The GPU share only matters for local models (Stage 2's optional local model) and later GPU rendering. With no local model planned yet, a system-heavy split such as 96/32 runs more agents. Keep a big GPU share only if a local model is coming soon. Lazlo decides. Its OCuLink port could later take an external GPU for local models or the path tracer. That is an idea, not a plan.
3. **The RAM gate adapts by itself:** `ram_warn_percent` is a percentage of the RAM Windows reports, so it is right for any split.
4. **Raise `max_agents`** in `broadsword.toml` from 6 once the first merges on that PC are clean. With 32 threads, cargo builds share the cores, so the build-lock wait is the limit to watch, not RAM. Watch the RAM gate and build-lock waits as it goes up.
