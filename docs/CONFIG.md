# Broadsword configuration

The root [broadsword.toml](../broadsword.toml) sets the harness paths and operating settings. Paths are relative to `root`. Forge has a separate `forge.toml` for native libraries.

Tasks can start without a headcount limit. Overlapping file claims still conflict. Jobs, MCP calls and Codex coding sessions have no elapsed-time limit in the harness. There is no merge queue or automatic review step. For review, use Opus through Claude Code (`claude --model opus`). GitHub CI runs in the background after a push.

## Directories and disk space

| Setting | Effect |
| --- | --- |
| `root`, `projects_dir`, `worktrees_dir` | Workspace base, project checkouts and task worktrees. |
| `build_dir`, `install_dir` | Main Cargo output in `build/` and installed binaries in `build/bin/`. Task worktrees default to private [Cargo targets](../scripts/chores/INDEX.md#cargo-targets) under `~/.cache/`. |
| `state_dir`, `scratch_dir` | Durable jobs, tasks and locks live in state. Temporary files and logs live in scratch. |
| `native_dir`, `native_manifest`, `native_*_dir` | SDK root, package manifest and per-package directories for FFmpeg, OpenColorIO, CLAP, LLDB, OCCT, PROJ/GDAL, USD fixtures, OpenUSD, OIDN and Embree. |
| `disk_floor_gb`, `job_disk_reserve_gb` | Keep 20 GB free. Jobs need 2 GB of additional headroom to start. |
| `disk_check_every_seconds`, `job_disk_poll_seconds` | Free-space polling intervals for watch and running jobs. |
| `cleanup_every_hours`, `scratch_max_age_hours`, `sweep_older_than_days` | Cleanup frequency, scratch retention and the age passed to Cargo sweep. |
| `log_max_mb`, `mcp_output_max_kb` | Amount of log or MCP output retained. |
| `ram_warn_percent`, `cpu_warn_percent`, `alert_command` | Resource warnings and optional notification command. |

## Jobs and tasks

| Setting | Effect |
| --- | --- |
| `build_lock_wait_seconds`, `recover_lock_wait_seconds`, `task_lock_wait_seconds` | Optional positive waits for busy locks. Omitting them lets a caller wait until the shared build, recovery or board lock is available. |
| `max_resumes` | Prevents an interrupted job from restarting indefinitely. |
| `checkpoint_keep_last`, `checkpoint_ignored_max_mb` | Completed checkpoint families kept per repo (default 20) and the size budget for opt-in ignored files. |
| `stale_claim_hours`, `task_archive_days` | When to report inactive claims and archive ended tasks. |
| `python_tests` | Project names and relative Python test scripts. |
| `test_parallel_binaries`, `python_parallel` | Number of copied Rust binaries or Python test scripts to run concurrently. |
| `test_output_wait_seconds` | Grace period for inherited output pipes after a child exits. |
| `flaky_tests_file`, `redact_min_chars` | Optional flaky-test list (empty by default) and minimum length for redacting secret values from output. |
| `hotspot_lines`, `hotspot_window_hours`, `hotspot_wait_hours`, `hotspot_claims`, `hotspot_commits` | Reporting thresholds used by `scripts/hotspots.py`. |

### Ignored files and run recovery

**Back up important ignored files before running a command.** A `run` checkpoint normally covers tracked and non-ignored untracked regular files. It excludes secret files and leaves Git-ignored files out by default. A successful rollback can leave an ignored asset changed or missing.

To opt in for a source folder named `p`, put one relative path or pattern per line in `state/checkpoint-ignored/p.allow` **before** starting the job. For example, to save one ignored asset and ignored files under one directory, use

```text
assets/local.png
fixtures/inputs/
```

- Use the configured `state_dir` and the source folder's final name. For a task worktree, use its own folder name. For the Broadsword root, `broadsword.allow` takes precedence over the folder name.
- Blank lines and lines starting with `#` are ignored. Without a readable list containing at least one rule, capture stays off. Matching ignores ASCII case and accepts exact paths, directory prefixes ending in `/`, suffixes like `*.png`, prefixes like `cache-*`, or `*` for every eligible file. Prefer narrow rules. Matching is by name, so keep sensitive data out of the list.
- Only matching regular files within the total size limit are saved. The ignored-file snapshot excludes `target` directories, the configured build, scratch and state directories, and recognized secret names such as `.env`, `*.key` and `credentials.json`. The job warns when a file exceeds the remaining limit.

`run` prints the ignored-file ref or says none were saved. Plain `broadsword recover` lists interrupted runs and their original coverage. From the source folder, inspect the saved paths with `git ls-tree -r --name-only refs/broadsword/checkpoints-ignored/<job-id>` if that ref was recorded. Only those ignored paths are candidates for restoration with `broadsword recover <job-id>`. Changing the list after the job starts cannot add earlier bytes. Keep the rules in place through recovery so it can save the current copies before overwriting them. A partial rollback lists files it cannot safely replace. New ignored files stay in place.
