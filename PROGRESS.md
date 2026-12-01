# Progress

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

The Windows running-exe change is on `cursor/windows-running-exe-d933`. It is not in the node pull requests. `in_use` does not run on Linux. See `docs/windows-running-exe.md`. Do not merge it until a Windows run of the install test is seen and a review approves.

Do not merge the timeline or player work until an independent review approves and that approval is relayed. The player resumes from `src/dir_play.rs` on `cursor/gltf-directory-player-42af`. The waiver and the bundle resume from `ROADMAP.md` and `publish/README.md`.
