# Progress

Rewritten 2026-12-01 for the brush slice, on top of the rebased node-graph branch (main `c457348`). The previous snapshot is in git history.

## Working

- Node 1.8's headless timeline is still tracked at `projects/timeline`. Time is 254,016,000,000 ticks per second. Saved files are unchanged. Lazlo waived nodes 1.5 and 0.6 for the headless view and the local undo stack. What re-opens the waiver is in `ROADMAP.md` under Waivers.
- A ready-to-publish copy of the timeline, with its history, is `publish/timeline.bundle`. It was made with `git subtree split -P projects/timeline`. Nothing was deleted from this repo. The GitHub repository was not created: the GitHub tools on this session are read-only.
- Node 2.5's stale note is corrected. Graphics v2 is on the render repo HEAD, backed up as Broadsword branch `render-master` at `78fd6a3` (PR #1). The evidence row still cites the Lambert path, commit `30c92c4`.
- A directory player for crash-sim's `manifest.txt` (`gltf-replay 1`) is on `cursor/gltf-directory-player-42af`, based on `render-master`. It is not merged.
- Node 1.7 has a headless graph crate at `projects/nodegraph`. One `Editor` drives a math registry and a grid registry. A 500-node chain graph reruns 10 nodes after one edit. A subgraph file is a reusable asset. `cargo test --offline --manifest-path projects/nodegraph/Cargo.toml` on Linux, Rust 1.83: 39 passed, 0 failed. `petgraph` 0.6.5 (MIT OR Apache-2.0) is a dev-dependency used as an independent dirty-set oracle. Production dependencies are empty.
- Node 2.2 has a headless brush crate at `projects/brush`. Dabs, pressure, tilt, a 16-sample average, smudge, and 256-pixel tiles are tested. `cargo test --offline --manifest-path projects/brush/Cargo.toml` on Linux, Rust 1.83: 11 passed, 0 failed.
- Node 3.7 has `projects/sculpt` on that brush. A 5,000,000 triangle grid's neighbourhood stroke was 0.017 ms and 0.021 ms on two release runs. A walk of every triangle was about 12 ms. 5 tests passed. No window.

## Unfinished

- Node 1.7 is not done. There is no window and no dockable panel. The C API does not cover save, load, or subgraphs, and it was not compiled as C. See `projects/nodegraph/docs/LIMITS.md`.
- Node 2.2 is not done. There is no tablet measurement and no Krita capture. See `projects/brush/docs/LIMITS.md`.
- Node 3.7 is not done. There is no window, no tablet, and no collapse. See `projects/sculpt/docs/LIMITS.md`.
- Node 1.8 is not done. There is no window, no codec, no audio device, no C ABI, and no scrub benchmark.
- Node 2.5 is not done. No TAA, bloom, GPU path, captured HDR, or Khronos sample comparison. The crash-sim viewport still draws CSV lines.
- The timeline GitHub repo does not exist yet. `publish/README.md` says how to clone the bundle and push it.
- `broadsword test` cannot run on this Linux VM: the disk query is unimplemented and reports 0 free bytes, so the 20 GB floor refuses every job. Tests were `cargo test --offline`.

## Failed

- Nothing in the nodegraph suite failed on the final Linux run: 39 passed, 0 failed. Nothing in the brush suite failed on the final Linux run: 11 passed, 0 failed. `lag_live` without a tablet exits 2 on purpose. The renderer suite on the player branch was 105 passed, 0 failed. The timeline suite was 27 passed, 0 failed, both in the tracked tree and in a clone of the bundle.

## Next step

Review the sculpt pull request after the brush pull request. Do not merge either until that review approves. The file to resume from is `projects/sculpt/src/topo.rs`.
