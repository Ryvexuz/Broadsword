# What this slice is, and what it is not

Node 1.8's done-when line is: one timeline widget drives an animation track, an audio track and a video track. This crate is the headless part of that. `one_widget_drives_three_track_kinds` builds one `TimelineView`, scrubs it, and checks the three drivers. That is not an on-screen widget. Nothing here opens a window, talks to a GPU, or plays audio on a device.

## Validated on this machine

`cargo test --offline --manifest-path projects/timeline/Cargo.toml` on Linux, Rust 1.83: 27 tests, 0 failed. `broadsword test timeline` was then refused on this machine: the disk query is not implemented on Linux, so free space is reported as 0 and the 20 GB floor blocks the job. That is a platform gap in Broadsword, not a timeline failure. The checkout was resumed with `resume --force` so it was not left paused. The suite was not repeated on Windows.

What those tests actually check:

- Tick conversions for every allowed rate, every index in 10 minutes, exact integers.
- Overflow and a zero, negative, or unlisted rate return `TimeError`, and do not wrap.
- Curve samples against `tests/fixtures/curve_golden.csv`, written by `scripts/gen_curve_golden.py` (Python standard library only). Absolute tolerance 1e-9.
- Bad curve input is a named error. Samples outside the keys clamp.
- Seeded edits keep key times strictly increasing. A refused edit leaves the timeline unchanged.
- Split then join restores the clip. The right-hand source offset equals the left length. Splits on the first or last tick are refused.
- Five seeds of 10,000 edits, then full undo, equal the start timeline. Redo restores the end. A new edit after an undo clears redo.
- `tests/fixtures/timeline_v1.tl` parses and writes back byte for byte. A v1 file migrates to v2 with gain 1. Bad files return named errors.
- Animation samples against `anim_golden.csv` (150 frames, three channels). Frame 0 is the key at tick 0, not the end of the first frame.
- A 1 second tone at 0.25 s on a 48 kHz timeline: sample 11999 is 0, sample 12001 is the second tone sample, sample 60000 is 0. An exact half sample rounds down; one tick past a half rounds up.
- The same mix rendered in blocks of 1, 64, 480, 1000 and 4096 matches one full render bit for bit (`f32` patterns).
- That mix matches `audio_golden.bin` within 1e-6 per sample. The golden is `sin` from Python, stored as little-endian `f32`.
- Video frame indices for 10 minutes at four rate pairs, including a trim, including the pixels of the synthetic frame. Anchors are literal: 30 fps frame 5 against 24 fps source is frame 4.
- A fake audio clock of 480-sample blocks at 48 kHz for 3600 seconds stays on exact ticks. The video frame at each block matches integer division. This is simulated time. It did not take an hour and it did not open a sound device.
- Hit testing at zoom 1, 100 and 96000, at scroll 0 and at 10 hours, round-trips within one pixel of ticks. Ruler, trim, body, keyframe and empty use literal pixel coordinates.
- Three draw lists match committed text files. A software raster of the mid-playhead view has the playhead colour and three clip colours. The PPM of that image round-trips.
- Float WAV round-trips bit for bit, including a NaN payload and `-0.0`. The 8-sample 16-bit WAV matches Python's `wave` module byte for byte. A timeline render written as float WAV reads back the same bits.

## Not validated

- No window, no GPU, no tablet, no audio interface. `rasterize` draws rectangles and vertical lines. It does not draw the text items. Nobody has looked at the picture.
- No codec and no container. Output is float WAV, 16-bit PCM WAV, and binary PPM. There is no PNG, JPEG, EXR, H.264 or MP4. Node 1.9 is not started.
- No real-time playback and no latency measurement. The one-hour check is an integer loop.
- The scrub budget in the node plan (100,000 clips, 2 ms) was not run. Clip lookup is a linear scan.
- No C ABI, no shared library, no Python `ctypes` driver. `TrackDriver` is declared and re-exported. The three built-in drivers are functions. No second mode implements the trait, so it is not evidence that the shape fits MIDI or B-frames.
- Bezier handles with x inside `[0, 1]` that fold the curve are accepted. The solver is 64 bisections and assumes one root.
- Rates outside the whitelist are refused. Drop-frame timecode and 47,952 Hz audio are not supported. The tick count is baked into every saved file.
- Fades are linear ramps in samples. They are not checked by ear. Overlapping fades multiply.
- The undo stack is a local copy of the command pattern. It does not use node 0.6, and node 1.5 does not host the view. Lazlo waived both for this headless view and this local stack on 2026-12-01. The waiver closes if a shell hosts the view, or if a timeline edit must share foundation `History`. See `ROADMAP.md` (Waivers).
- The node plan puts this crate in its own Git repository. The tracked copy is still in Broadsword. A byte-identical copy with the directory's history is `publish/timeline.bundle` (split commit `13a468a`, from Broadsword `5c99864`). Nothing was removed. The time base and the saved files are unchanged.
- Sanitizers were not run. There is no `unsafe`.
- Windows CI was not run here. Text fixtures are LF (`.gitattributes`). Comparisons are integer, `f32` bits from one process, or an absolute tolerance, not a hash of a rendered image.
- This does not record a crash, edit a crash compilation, or deliver a soundtrack. Stage 9's done checks are not met.
