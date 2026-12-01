# What this slice is, and what it is not

Node 2.2's done-when line is: measured stroke lag with a tablet is no worse than Krita's on the same machine. This crate stamps dabs and can score two latency lists. It does not read a tablet, and nobody ran Krita. The done-when line is not met. Status stays in progress.

## Validated on this machine

`cargo test --offline --manifest-path projects/brush/Cargo.toml` on Linux, Rust 1.83: 11 tests, 0 failed. A NaN sample is an error, not a panic. `map_pressure` of a non-finite value is the zero end. A smudge radius whose square does not fit in `i32` is `ImageError::Range`.

- Pressure 0, 0.5, and 1 map to size 1, 32.5, and 64, and opacity 0, 0.5, and 1. All 1025 steps of `i/1024` are monotonic.
- A hardness-1 dab of radius 32 on a 64×64 buffer: the centre pixel is opaque white, pixel (0, 0) is clear, pixel (63, 32) is opaque. The PPM matches `tests/golden/round_dab_64.ppm` byte for byte. The edge test uses integer distance, not libm.
- Tilt 0 is round (width and height of the ink differ by at most 1 pixel). Tilt 60 degrees with angle 0 has its long axis within 1 degree of horizontal, from the second-moment angle.
- A window of 16 at 10 px per sample trails by 75 px once the window is full (`10 * (i - 7.5)`). Pen-up returns the last input, 4990, within 1 px. The node plan's 16 px bound does not match a 16-sample window at that speed, so the test checks the 75 px the average actually produces.
- Three smudge dabs: the sum of every canvas byte plus the paint held in the brush equals the sum before the stroke. Exact, which is inside the plan's 1 level per pixel.
- A dab centred on a tile boundary (x = 256, radius 8) matches a flat stamp byte for byte, and both tiles receive ink.
- The three-sample stroke matches `tests/golden/stroke_v1.ppm`. `stroke_replay` prints `stroke_replay: ok frames=1`. `--corrupt-dab` prints `stroke_replay: FAIL golden` and exits 1.
- `lag_compare` on two synthetic lists prints `lag_compare: ok`. `--brush-scale 2` prints `lag_compare: FAIL median` and exits 1.
- `lag_live` with no file prints `lag_live: FAIL no tablet` and exits 2. `--from-file` on two `lag,` rows prints `lag_live: ok strokes=2`.

## Not validated

- No tablet, no Krita, no window. The comparison with Krita was not made. The synthetic lists are not a measurement.
- `lag_live --from-file` reprints timestamps it was given. It does not read a pen.
- Smudge returns `ImageError::Range` if a byte would fall outside 0..=255. The test stays inside that range. It does not mix in a separate paint colour; the brush only holds paint it picked up, which is what makes the sum constant.
- Tilt uses `sin` and `cos`. The 1 degree check passed on this machine. It was not repeated on Windows.
- No node 1.1 event log and no node 2.1 crate. The tile size 256 is copied from that plan.
- Sanitizers were not run. There is no `unsafe`.
