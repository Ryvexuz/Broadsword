# Moving Broadsword to another drive or PC

Broadsword is portable by design: every path is relative to the project root, and the pause hook finds the root through Git. A few things are tied to one machine, so after a move, do these once.

## Before unplugging

1. **Nothing running.**
   - `broadsword task list --status running` is empty (or only tasks you deliberately leave for later).
   - `broadsword jobs` shows nothing `running`.
2. **Everything committed.**
   - `git status` is clean in the root and `projects/forge`.
3. **Backed up.**
   - Keep a verified local backup of both histories, the Cargo cache and staged native SDKs.
   - An external drive is a single copy that travels, so don't skip this.

## On the new PC (or at the new drive letter)

1. **Install the tools:** Rust (stable, MSVC on Windows), Python 3, Git, and Claude Code.
2. **Repair the worktrees.** Git stores worktree locations as full paths. In the root and `projects/forge`, run `git worktree repair`, then `git worktree prune` to drop any that no longer exist.
3. **Bootstrap offline from the root.** Run `python -I -B scripts/bootstrap.py` in a plain terminal. This bootstraps Windows x86_64 MSVC with Git, Python 3.11+, Rust 1.89+, MSVC build tools and Windows SDK. Reviewer tools and accounts are unnecessary for this check.
   - Restore both repositories including their Git metadata and Cargo.lock, with Forge at `projects/forge`. Supply the local Cargo cache for both lockfiles. No download, registration or automatic cleanup runs.
   - Restore the SDK trees under `shared/native`, or point `FORGE_NATIVE_ROOT` at that directory. Match `native/manifest.toml` including licenses, required files and staging receipts. Required packages are FFmpeg LGPL, CLAP, LLDB-DAP, OpenColorIO, OpenCASCADE, PROJ/GDAL and OpenUSD fixtures. OpenUSD native, OIDN and Embree are optional for this check. The script checks layout and receipts, without recomputing upstream archive hashes.
   - The dedicated nonincremental `bootstrap` profile under the shared `build/` folder leaves normal debug and release outputs alone. The script builds the CLI and Forge mediaio, runs JSON, arena and staged FFmpeg version and LGPL tests, and tries the new CLI. It uses a same-volume hard link for a first install in `build/bin`. A pre-existing runner is inventoried and preserved. To upgrade one deliberately, follow the usual build and install procedure separately.
   - To test local main branches without uncommitted changes, run `python -I -B scripts/fresh_clone_check.py` outside any job. That command borrows Git objects into a scratch path containing spaces and reads the parent's SDKs. It installs only in that disposable root. Save its timestamped log before scratch expires.
   - **Linux (`x86_64-unknown-linux-gnu`):** Run `python3 -I -B scripts/bootstrap.py` (or `python -I -B scripts/bootstrap.py`) with Git, Python 3.11+, Rust 1.89+ for `x86_64-unknown-linux-gnu`, and a C/C++ linker. Stage the locally built Linux SDKs from `~/.local/share/broadsword-sdk` (and platform-neutral packages `clap` and `openusd-fixtures`) into `shared/native` via `python3 -I -B scripts/stage_linux_native.py` (or set `FORGE_NATIVE_ROOT`), so `build-receipt.json` and `.broadsword-linux-stage.json` (or `.broadsword-native.json`) match `native/manifest.toml`. The first install writes the executable `build/bin/broadsword` (without `.exe`) via hard link only when absent, preserving any existing runner. Run `python3 -I -B scripts/fresh_clone_check.py` outside any job to verify disposable clean clones of both local `main` branches on Linux.

## Machine-dependent settings

- `disk_floor_gb` and `job_disk_reserve_gb` are absolute numbers for the drive that holds the project. Check they suit the external drive.

## The 128 GB unified-memory PC

That PC is a GMKtec mini PC, probably the EVO-X3; confirm the model on it. Its published specs:
- an AMD Ryzen AI Max+ 395, with 16 cores and 32 threads;
- a Radeon 8060S integrated GPU (40 CUs);
- 128 GB of soldered LPDDR5X-8000, of which up to 96 GB can go to the GPU;
- two PCIe 4.0 M.2 slots;
- USB4;
- OCuLink with PCIe x4 for an external GPU (not hot-plug).

Its 128 GB is shared between the CPU and the GPU, and the split (for example 64/64) is set in that PC's BIOS (the UMA frame buffer or GPU memory size setting). It is quick to change, so pick the split that fits the work at the time. It may be on an auto mode. Use the USB4 port for the project drive, the fastest external link it has. Usually that means the GPU gets a small fixed share, and Windows lends it more system RAM on demand, so most of the 128 GB shows up as system RAM. Task Manager shows this as a small "dedicated" and a large "shared" GPU memory. If so, the RAM gate already counts what the GPU borrows, because it measures used RAM. Confirm on the PC before relying on it. Windows only reports the CPU's share as RAM.

1. **Check the split.** Task Manager → Performance: Memory shows the system share and GPU shows the dedicated share. Or run `systeminfo | findstr Memory`.
2. **What Broadsword needs:** coders, cargo builds and test runs use system RAM. The GPU share only matters for local models (Stage 2's optional local model) and later GPU rendering. With no local model planned yet, a system-heavy split such as 96/32 runs more agents. Keep a big GPU share only if a local model is coming soon. Lazlo decides. Its OCuLink port could later take an external GPU for local models or the path tracer. That is an idea, not a plan.
