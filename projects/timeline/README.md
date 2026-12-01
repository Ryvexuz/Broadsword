# timeline

Headless timeline framework for roadmap node 1.8. One timeline holds animation, audio and video tracks. One `TimelineView` owns the playhead, hit testing, scrubbing and a draw list. Drivers turn a playhead time into animation values, a block of tone samples, or a synthetic video frame.

Build and test from the Broadsword root:

```
build/bin/broadsword test timeline
```

Until that binary is installed, the same crate tests are `cargo test --offline --manifest-path projects/timeline/Cargo.toml`. This crate has no dependencies. It does not join the Broadsword workspace (`[workspace]` in its own `Cargo.toml`).

Limits, including what was not run, are in `docs/LIMITS.md`. The file format is in `docs/FORMAT.md`. A copy of this crate with its own Git history is described in the Broadsword repo at `publish/README.md`. The time base and the saved files in this tree are that copy.

## Layers

1. Data: ticks, curves, tracks, clips, keys, edits with an inverse, a versioned text format.
2. Drivers: `sample_animation`, `render_audio`, `frame_at`. Sources are synthetic (curves, `tone:<hz>:<amp>`, frames that encode their index).
3. View: `TimelineView` takes plain pointer input and writes a text draw list. `rasterize` fills that list into an RGB image so a test can see three tracks and a playhead. It does not open a window.

Regenerate the golden files with the Python 3 standard library only:

```
python -I scripts/gen_curve_golden.py
python -I scripts/gen_anim_golden.py
python -I scripts/gen_audio_golden.py
python -I scripts/gen_wav_golden.py
```

The tests read the committed files. They do not run those scripts.
