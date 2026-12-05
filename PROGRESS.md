# Progress

Session snapshots, newest first.

## 2026-12-05 — Local PC bootstrap, foundation rebuild, and numerics core

### Working

- **Environment & rules:** Bootstrapped `build/bin/broadsword.exe` (`broadsword install`), fetched locked Cargo deps for `render`, added `C:\Program Files\Git\bin` (`bash.exe`) and `Gyan.FFmpeg` 9.1 (`ffmpeg`) to User `PATH`, installed `cargo-sweep v0.8.0`, created `worktrees/`, removed Claude-generated rule folders (`.claude/`, `docs/claude-memory/`, `templates/`, `CLAUDE.md`), and replaced `AGENTS.md` with a concise, tool-agnostic working rules file.
- **Rebuilt `projects/foundation` (Tier 0 std-only):** Implemented, tested, and locally committed nodes `0.2` (`a26acb6`, math + 100k identity fuzz), `0.3` (`4df369d`, slotmap/arena/spatial hash/octree/BVH), `0.4` (`75205bb`, `ThreadPool` + `TaskGraph`), `0.5` (`506e3f5`, `bstext`/`BSBN` + schema migration), `0.6` (`ac6f3b3`, `History` + 10k-edit undo/redo), `0.7` (`db164a4`, Windows C ABI `HotPlugin` shadow-copy reload), and `0.9` (`fceade7`, Chrome Trace JSON + structured `Logger`). `broadsword.exe test foundation` passed `31 passed, 0 failed`; `cargo clippy --offline --all-targets -- -D warnings` passed with 0 warnings.
  - Measured `--release` benchmarks on this PC: spatial hash `72.22x`, octree `26.59x`, BVH `32.89x` closest-hit / `71.19x` any-hit, thread pool `6.48x` at 8 workers (`0.810` efficiency), disabled trace span overhead `2.27x`.
- **Built Node `2.8 Numerics core` (`projects/forge/core/numerics`, commit `604aaa7`):** Std-only dense LA (LU, Cholesky, QR, Jacobi eigen), sparse CSR (CG, BiCGSTAB), ODEs (RK4, RK45, Backward Euler), optimization (Brent, Newton-Raphson, Levenberg-Marquardt), and radix-2 FFT. `cargo clippy --offline -p numerics --all-targets -- -D warnings` passed cleanly and `broadsword.exe test forge` passed across all 10 crates (`415 passed, 0 failed, 1 ignored`).
- **Existing suites & roadmap:** `broadsword.exe test timeline` passed `27 passed, 0 failed`; `broadsword.exe test render` passed `126 passed, 0 failed`; `crash-sim` `tests/pipeline.rs` now passes with `ffmpeg` on `PATH` (562 prior + `pipeline` = all `crash-sim` tests green); `broadsword` Rust tests passed `1006 passed, 0 failed` (including `tests/queue_bash.rs`), and 37/40 `python_tests` passed. Reconciled `docs/nodes/0.2.md`–`0.7.md`, `0.9.md`, and `ROADMAP.md`; `python -I scripts/roadmap_status.py` passes (`roadmap: ok, 71 nodes: 49 not started, 22 in progress, 0 done`).

### Unfinished / Machine gaps

- 3 of 40 `broadsword.toml` `python_tests` still fail: `scripts/test_dev_metrics.py` (needs `state/tasks` dir), `scripts/test_slot_check.py` (1 test fails on Python 3.13 `lstat` mock), and `clients/test_codex_coder.py` (reads the deleted `templates/coder-prompt-codex.md`).
- All new commits in `Broadsword`, `projects/foundation`, and `projects/forge` are local only (not pushed).

### Next step

Review the local commits in `Broadsword`, `projects/forge`, and `projects/foundation`, decide whether to trim/remove the remaining `clients/` / `scripts/` process files (`test_codex_coder.py`, etc.), and pick the next Tier 1/2 milestone (such as `1.1` Window and input or `1.2` GPU abstraction `wgpu`).

## 2026-12-02 — Interior 3D Voronoi cells

## Working

- Node 3.4 has a volumetric shatter in crash-sim, commit `f0b2b0e` on `cursor/interior-voronoi-3d-d9b4`. Pull request: https://github.com/Ryvexuz/crash-sim/pull/29. It is not merged. `ROADMAP.md` was not edited, so the row stays `not started`.
- The `voronoi` line is still version 4, one group, 3 to 16 seeds. A halfspace cut keeps the mesh and closes the hole. The 0.2 m by 0.4 m wall with one corner at y = 1.8 partitions the hull at every halved step from h = 0.01 through h = 0.01/1024. That is the sweep in `tests/voronoi_sweep.rs`. The first commit `13c61d0` refused that wall at h = 0.01/1024.
- On Linux, Rust 1.100.1, the new tests passed. A box matches the analytic inertia. Two cars 30 m apart finish `advance_on_sweep`. A refused shatter rolls back to the pre-step positions.

## Unfinished

- Node 3.4 is not done. The hull fills concavities. Fragment mass is uniform, so the centre of mass is the hull centroid, not the lumped node-mass centre. Spin of the beam model is not transferred. Chunks do not write back onto the nodes. The live pose is Rapier's f32, so the bit match is one process.
- The pull request needs an independent review. Do not merge it from this session.
- The four Linux failures that already fail on main were not fixed: `follow_pair_had_impulse_before_refusal`, `pair_0_7_1_238_stays_above_the_bound`, `penetration_replay_passes_1714`, `rear_end_replay_matches_the_network_run`.

## Failed

- `cargo fmt` on Rust 1.100.1 reformatted unrelated crash-sim files. Those edits were reverted before the commit.
- Broadsword CI for this notes branch failed five Windows `buildsrc` tests about a running `markprobe.exe`. The notes do not touch that code. Main at `9fac2a6` passed that workflow. Those tests were not changed.

## Next step

Review https://github.com/Ryvexuz/crash-sim/pull/29 again. Do not merge until that review approves. The file to resume from is `src/sim/voronoi_solid.rs` in crash-sim at `f0b2b0e`.

## 2026-12-01 — Agent-layer slice

Rewritten 2026-12-01 for the agent-layer slice. The previous snapshot (timeline, same day) is in git history.

## Working

- Node 5.3 has a headless agent session in crash-sim, commit `b9474bf` on branch `cursor/agent-sim-api-358c`. Pull request: https://github.com/Ryvexuz/crash-sim/pull/23. It is not merged.
- `crash-sim agent` is JSON-RPC over stdio. `crash-sim agent --mcp` exposes `scenario_describe`, `sim_run`, `results_read`, `compare_reference`, and `compare_runs`. The contract is `docs/AGENT.md` in that repo, and the note here is `docs/nodes/5.3.md`.
- On Linux, Rust 1.100.1: `cargo test --test agent` 15 passed, `cargo test --lib agent::tests` 1 passed.
- The cube CSV from `sim_run` matches the library `to_csv` for the same `Config`. Comparing `validation/test-a.pulse.csv` with itself scores pass with errors of 0. No Stage 6 margin literal was changed.

## Unfinished

- Node 5.3 is not done. An agent still cannot build a playable level. Wheels, the CFC pulse report, and the rapier solver are not behind these tools.
- The crash-sim pull request needs an independent review. Do not merge it from this session.
- Node 1.8 (timeline) and node 2.5 (graphics v2) are still the previous sessions' open branches. This session did not merge them.

## Failed

- The first push to crash-sim was rejected (403, `cursor[bot]`). Access to `Ryvexuz/crash-sim` was granted and the retry pushed `cursor/agent-sim-api-358c`.
- `cargo fmt` was invoked in a way that reformatted unrelated crash-sim files. Those edits were reverted before the commit. The commit touches the agent session, its tests, the lockfile, and the README section only.

## Next step

Review https://github.com/Ryvexuz/crash-sim/pull/23. Do not merge until that review approves. The file to resume from is `src/agent/mod.rs` in crash-sim at `b9474bf`.

## 2026-12-01 — Timeline waiver, repo split, and glTF directory player

Rewritten 2026-12-01 after the timeline waiver, the timeline repo split, and the glTF directory player. The previous snapshot is in git history.

## Working

- Node 1.8's headless timeline is still tracked at `projects/timeline`. Time is 254,016,000,000 ticks per second. Saved files are unchanged. Lazlo waived nodes 1.5 and 0.6 for the headless view and the local undo stack. What re-opens the waiver is in `ROADMAP.md` under Waivers.
- A ready-to-publish copy of the timeline, with its history, is `publish/timeline.bundle`. It was made with `git subtree split -P projects/timeline`. Nothing was deleted from this repo. The GitHub repository was not created: the GitHub tools on this session are read-only.
- Node 2.5's stale note is corrected. Graphics v2 is on the render repo HEAD, backed up as Broadsword branch `render-master` at `78fd6a3` (PR #1). The evidence row still cites the Lambert path, commit `30c92c4`.
- A directory player for crash-sim's `manifest.txt` (`gltf-replay 1`) is on `cursor/gltf-directory-player-42af`, based on `render-master`. It is not merged.

## Unfinished

- Node 1.8 is not done. There is no window, no codec, no audio device, no C ABI, and no scrub benchmark.
- Node 2.5 is not done. No TAA, bloom, GPU path, captured HDR, or Khronos sample comparison. The crash-sim viewport still draws CSV lines.
- The timeline GitHub repo does not exist yet. `publish/README.md` says how to clone the bundle and push it.
- `broadsword test` cannot run on this Linux VM: the disk query is unimplemented and reports 0 free bytes, so the 20 GB floor refuses every job. Tests were `cargo test --offline`.

## Failed

- Nothing in this session's tests failed at the end. The renderer suite on the player branch was 105 passed, 0 failed. The timeline suite was 27 passed, 0 failed, both in the tracked tree and in a clone of the bundle.

## Next step

Do not merge either PR until an independent review approves and that approval is relayed. The player resumes from `src/dir_play.rs` on `cursor/gltf-directory-player-42af`. The waiver and the bundle resume from `ROADMAP.md` and `publish/README.md` on `cursor/timeline-waiver-split-42af`.
