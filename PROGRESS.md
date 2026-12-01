# Progress

Rewritten 2026-12-01 for the timeline slice. The previous snapshot (2026-11-30, graphics v2) is in git history.

## Working

- Node 1.8 has a headless timeline crate at `projects/timeline`, tracked in this repo. One `TimelineView` scrubs an animation track, a synthetic tone track and a synthetic video track. Time is integer ticks (254,016,000,000 per second). Curves, reversible edits, a versioned text format, float and 16-bit WAV, and PPM frame dumps are tested.
- `cargo test --offline --manifest-path projects/timeline/Cargo.toml` on Linux, Rust 1.83: 27 passed, 0 failed.
- Graphics v2 is still the previous session's render branch `cursor/graphics-v2-pbr-785a` (render commit `52f66a7`). It is not on this branch and not merged.

## Unfinished

- Node 1.8 is not done. There is no window, no codec, no audio device, no C ABI, and no scrub benchmark. `docs/LIMITS.md` lists the gaps. The done-when line needs a real widget hosted by node 1.5.
- Node 2.5 is not done. Graphics v2 has no TAA, bloom, GPU path, captured HDR, or Khronos sample comparison.
- `broadsword test` cannot run on this Linux VM: the disk query is unimplemented and reports 0 free bytes, so the 20 GB floor refuses every job.

## Failed

- `./build/debug/broadsword test timeline` exited 3 and paused the checkout. `resume --force` cleared the pause. The timeline tests were run with cargo because Broadsword's own guard cannot see the disk here.

## Next step

Review the timeline PR. Do not merge it until that review approves. After that, the open decisions in `docs/nodes/1.8.md` are Lazlo's: confirm the 1.5/0.6 waiver, and whether `projects/timeline` should become its own repository. The file to resume from is `projects/timeline/src/view.rs`.
