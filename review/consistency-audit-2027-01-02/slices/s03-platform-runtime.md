# Slice s03-platform-runtime: Forge platform: bodies, audio, media I/O, navigation, scripting, game services
Audited commit: forge b72d6b27 / broadsword main.
Scope summary: Read-only consistency audit of the 15 runtime platform crates in Forge (`platform/bodies`, `platform/audio-device`, `platform/game-audio`, `platform/mediaio`, `platform/navigation`, `platform/game-physics`, `platform/game-net`, `platform/game-script`, `platform/game-ui`, `platform/minds`, `platform/vfx`, `platform/decals`, `platform/destruction-kit`, `platform/model-import`, `platform/script-check`), including tests, examples, scripts, and cross-slice overlap with `core/*`, sibling `platform/*`, and `domains/*`.
Number of duplications found: 26.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|------|-------------------------|--------------------|--------------|-------------------|-----------------|--------------------|
| D01 | Image decode, encode, and resize | 2 in slice (3+ workspace) | `platform/mediaio` (extended with BMP/TGA) | M | med | yes | high |
| D02 | WAV RIFF/WAVE container parsing | 2 | `platform/mediaio/src/wav.rs` (add streaming header API) | S | low | no | high |
| D03 | Compressed audio decoding (FLAC/Vorbis/Opus/MP3) | 3 | `platform/game-audio/src/owned/*` (+ `rusty-opus`), retire Symphonia & unify with `mediaio` | L | high | no | high |
| D04 | PCM sample formats, byte-to-`f32`, and dBFS/peak math | 3 format/convert; 4 dB/peak | `platform/audio-device` (`sample_convert` + `level_meter`) | M | low | yes | med |
| D05 | Audio sample-rate conversion and Kaiser `bessel_i0` | 3 (2 resamplers + 2 `bessel_i0`) | Pure-Rust polyphase sinc (`game-audio/src/resampler.rs`) + `audio-device::fir_design::bessel_i0` | M | med | no | high |
| D06 | Transposed Direct-Form II biquad filters | 2 in slice (4 workspace) | `platform/audio-device/src/biquad.rs` (add `set_coeffs`) | S | low | yes | med |
| D07 | Lock-free SPSC ring buffers | 2 | Keep two specialized primitives, co-located in one shared module with cache-line padding | M | med | no | med |
| D08 | Direct `rustfft` planning vs `core/numerics` FFT | 3 | `core/numerics/src/fft.rs` (`FftPlanF32`) | M | low | yes | high |
| D09 | Confined SDL3 shared-library discovery | 3 | `core/foundation/src/native.rs` (`NativeLib::Sdl3` + shared confined helper) | S | med | yes | high |
| D10 | Mediaio H.264/HEVC bitstream parsing and FFmpeg video layers | 2 bitstream parsers; 3 FFmpeg layers | `platform/mediaio/src/codec/` + `container.rs` + `pipeline.rs` | M | med | no | high |
| D11 | Image denoisers with split APIs in `mediaio` | 3 backends / 2 APIs | `ImageDenoiser` + `DenoiserSelector` in `mediaio/src/denoise.rs` (wrap `clean_net::Net`) | S | low | no | high |
| D12 | sRGB transfer functions and PSNR image metrics | 2 PSNR; 2+ sRGB | `platform/color/src/linear.rs` for sRGB; `mediaio/src/visual_eval.rs` for metrics | S | low | yes | med |
| D13 | JSON libraries and structured text asset formats | 4 | `foundation::json` + `foundation::json_form` | M | med | yes | high |
| D14 | Versioned little-endian binary `Writer`/`Reader` | 3 | Shared bounded little-endian codec helper in `core/foundation` (or `serial.rs`) | M | low | yes | med |
| D15 | 3D Quickhull convex hull algorithms | 2 | Unify core `f64` Quickhull (keep physics face-cap wrapper on top) | L | high | yes | med |
| D16 | Polyhedral mass properties & inertia integration | 2 in slice (3 workspace) | `platform/destruction-kit/src/mass_props.rs` (promoted to shared lower layer) | M | med | yes | med |
| D17 | 3D polyhedron half-space / plane slicing | 2 in slice (3 workspace) | `platform/destruction-kit/src/clip.rs` (general) + fast convex specialization in one module | M | med | yes | med |
| D18 | Deterministic cross-CPU transcendental math | 2 | Standardize on one policy (`libm` everywhere or shared `foundation` deterministic math) | M | med | yes | high |
| D19 | PRNGs and 64-bit FNV-1a hashing | 2+ standards, 10+ inline copies | `core/foundation/src/{rng,hash}.rs` (keep `vfx` PCG-3D for GPU parity) | S | low | yes | med |
| D20 | Piecewise-linear parameter / effect curves | 2 in slice (5 workspace) | Shared lightweight `Curve` / `ParamCurve` helper (keep rich spline curves separate) | S | low | yes | low |
| D21 | Two separate copies of Luau 0.748 compiled & linked | 2 | Share one Luau 0.748 C++ source tree (or keep isolated with version lock & minimal targets) | L | high | no | high |
| D22 | glTF / GLB container reading and writing | 2 in slice (4 workspace) | `core/scene/src/gltf.rs` + shared GLB writer over `foundation::json` | M | med | yes | high |
| D23 | Duplicate embedded Inter TTF fonts and split UI stacks | 2+ | Single font asset home in `platform/text`; keep `game-ui` vs `studio-ui` distinct for now | S | low | yes | med |
| D24 | Runtime SIMD dispatch and 8-wide vectorization | 3 idioms across 6 crates | Shared deterministic `Wide` / dispatch policy (strict no-FMA vs opt-in FMA clearly split) | L | med | yes | med |
| D25 | Error-handling conventions across platform crates | 3 styles (often mixed in-crate) | Typed crate-level (or subsystem-level) `Error` enums; retire `Result<_, String>` on public APIs | M | low | yes | med |
| D26 | Micro-benchmark timing harnesses | 2 (1 shared unused + 15+ ad-hoc) | Extend and use `core/foundation/src/bench.rs` (warmup, median, p95/p99) | S | low | yes | low |

## Findings

### D01: Image decode, encode, and resize (`mediaio` direct codecs vs `image` crate in `model-import`)
- **Job:** Decode, encode, and resize 2D raster images (PNG, JPEG, BMP, TGA, EXR).
- **Implementations:**
  - A: `platform/mediaio/Cargo.toml:11-16`, `platform/mediaio/src/png.rs:99,193,323`, `platform/mediaio/src/jpeg.rs`, `platform/mediaio/src/exr.rs`, `platform/mediaio/src/upscale.rs`, `platform/mediaio/src/tiled.rs` — direct `png`, `zune-jpeg`, `jpeg-encoder`, and `exr` wrappers enforcing explicit `DecodeLimits`, plus in-house Lanczos3/tiled resizers. (Also pins `png = "=0.17.16"` directly instead of `png = { workspace = true }`.)
  - B: `platform/model-import/Cargo.toml:10`, `platform/model-import/src/picture.rs:6-9,104-106,275` — uses the `image` crate (`DynamicImage`, `image::load_from_memory_with_format`, `image::codecs::jpeg::JpegEncoder`, `imageops::FilterType`) with `["png", "jpeg", "bmp", "tga"]`.
- **How they differ:** `mediaio` enforces explicit `DecodeLimits` on every decode to block decompression bombs, returns structured errors, and separates color tags and 16-bit/float pixels; `model-import` uses `image` with default limits, pulls in a second JPEG encoder/decoder stack (`image`'s transitive codecs alongside `zune-jpeg`/`jpeg-encoder`), and uses `imageops` resampling instead of `mediaio`'s resizers.
- **Pros/cons:** A: explicit safety limits, unified codec stack, aligns with in-house codec replacement; lacks BMP and TGA readers today. B: supports BMP/TGA out of the box and has convenient `DynamicImage` resizing, but duplicates PNG/JPEG dependency closures and bypasses `DecodeLimits`.
- **Recommended winner and why:** `platform/mediaio`. Add small pure-Rust BMP and TGA decoders (and a simple resize entry point) to `mediaio`, then route `model-import/src/picture.rs` (and cross-slice `image` callers) through `mediaio` so every image ingress enforces `DecodeLimits` and shares one codec stack.
- **Migration effort:** M — add bounded BMP/TGA decode to `mediaio`, port `model-import/src/picture.rs`, and migrate the two other workspace `image` consumers (`domains/render/render`, `domains/game/project-screen`).
- **Risk:** medium — BMP/TGA edge cases (RLE, top-down vs bottom-up, 16-bit/indexed) and JPEG quality/resize parity in imported FBX textures need golden tests.
- **Crosses slice boundaries:** yes; `domains/render/render/Cargo.toml:17` and `domains/game/project-screen/Cargo.toml:20` also depend on `image`, while `platform/ui/Cargo.toml:15`, `domains/render/studio-render/Cargo.toml:15`, and `host/studio/Cargo.toml:54` depend directly on `png`.
- **Replacement-plan overlap:** REPLACEMENT-PLAN R15 (`image`, replace-in-house, P1), R16 (`jpeg-encoder`, P2), R27 (`png`, P2), R60 (`zune-jpeg`, P2), R12 (`exr`, P2).

### D02: WAV RIFF/WAVE container parsing (`mediaio/src/wav.rs` vs `game-audio/src/stream.rs`)
- **Job:** Parse RIFF/WAVE container headers, walk chunks to locate `fmt ` and `data`, validate format tags and `block_align`, and enforce safety limits.
- **Implementations:**
  - A: `platform/mediaio/src/wav.rs:137` (`decode_wav`) — full in-memory WAV decoder used by `platform/game-audio/src/decode.rs:312` (`load_wav_bytes`).
  - B: `platform/game-audio/src/stream.rs:168-295` (`WavStreamDecoder::open`) — reimplements RIFF/WAVE header reading, chunk iteration, `fmt ` tag/channel/sample-rate/`block_align` validation, and `data` chunk slicing directly over `BufReader<File>`.
- **How they differ:** A operates on `&[u8]` and returns `AudioBuffer` with `WavError`; B streams from `File`/`BufReader` with seeking and maps failures to `AudioError::DamagedFile`. Chunk validation edge cases (such as `WAVE_FORMAT_EXTENSIBLE`, unknown padding chunks, or RIFF size truncation) must be kept in sync manually across both parsers.
- **Pros/cons:** A: canonical WAV implementation shared across Forge, with golden fixtures (`mediaio/tests/fixtures/wav/`), but currently only offers whole-buffer `decode_wav(&[u8], ...)`. B: supports constant-memory disk streaming and frame seeking without reading whole files, but duplicates RIFF parsing inside a crate that already depends on `mediaio`.
- **Recommended winner and why:** `platform/mediaio/src/wav.rs`. Add a streaming `WavHeader` / `parse_wav_header<R: Read + Seek>` API in `mediaio/src/wav.rs` (sharing the `fmt ` validation with `decode_wav`), and have `game-audio/src/stream.rs` delegate header parsing to it.
- **Migration effort:** S — extract header/chunk parsing in `mediaio/src/wav.rs` and replace `WavStreamDecoder::open` header logic in `game-audio/src/stream.rs`.
- **Risk:** low — both already share `mediaio::audio::AudioSampleFormat` and have thorough WAV tests (`mediaio/tests/wav.rs`, `game-audio/tests/decode_and_stream.rs`).
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none (both are owned Rust code).

### D03: Compressed audio decoding (Symphonia vs in-house `owned/*` decoders vs FFmpeg in `mediaio`)
- **Job:** Decode FLAC, Ogg/Vorbis, Ogg/Opus, and MP3 compressed audio streams with seeking and speaker-order normalization.
- **Implementations:**
  - A: `platform/game-audio/src/owned/{mod.rs,flac.rs,ogg.rs,vorbis.rs,mp3.rs}` — in-house pure-Rust decoders for FLAC, Ogg, Vorbis (active) and MP3 (behind `owned-mp3` Cargo feature).
  - B: `platform/game-audio/Cargo.toml:13-15`, `platform/game-audio/src/compressed.rs:18-37,156-560` — MPL-2.0 `symphonia` git pin (`a0fded45`) kept as comparison oracle and default MP3 decoder, plus `rusty-opus` (`1.2.2`) for Opus.
  - C: `platform/mediaio/src/codec/ffmpeg.rs:1-60`, `platform/mediaio/src/ffmpeg_native.rs:2346-2480`, `platform/mediaio/src/pipeline.rs:347` — LGPL FFmpeg `libavcodec` decoding/encoding FLAC, Opus, Vorbis, PCM (and temporary legacy AAC in `codec/ffmpeg_legacy.rs`).
- **How they differ:** A and B live inside `game-audio` with RT-friendly frame seeking and WAV speaker remapping (`SPEAKERS`); C lives in `mediaio` over dynamic `libavcodec` C FFI for film/NLE container pipelines (`AudioStreamReader`). Having three decoders for FLAC and Vorbis across `game-audio` and `mediaio` means bug fixes, corruption fuzzing, and channel-mapping fixes happen in separate stacks.
- **Pros/cons:** A: owned permissive code, zero MPL/LGPL obligations, fuzzed (`game-audio/fuzz/`), fast; MP3 still awaits legal/parity gate. B: mature comparison oracle and current default MP3 path, but MPL-2.0 git pin adds compliance overhead. C: handles arbitrary media containers (MKV/WebM/MP4) and encoding, but depends on LGPL FFmpeg.
- **Recommended winner and why:** Standardize decoding of FLAC, Ogg, and Vorbis on A (`game-audio/src/owned/*`, potentially extracted into a shared lower crate so `mediaio` can reuse it as FFmpeg is replaced), keep `rusty-opus` for Opus, and retain B strictly as a dev/comparison oracle until MP3 legal review + parity gates close.
- **Migration effort:** L — finish MP3 parity/legal gate, move Symphonia to dev-only then remove, and share owned FLAC/Vorbis decoders with `mediaio` during RW1.
- **Risk:** high — subtle multichannel speaker-ordering, sample-accurate loop seeking, and malformed-stream DoS edge cases.
- **Crosses slice boundaries:** no (all within `game-audio` and `mediaio`, though `domains/audio/daw` consumes `mediaio`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN R44 (`symphonia`, replace-in-house P1, RW1 G8/M4), R39 (`rusty-opus`, keep-for-now), N01 (`ffmpeg-lgpl`, replace-in-house P0, RW1). Coexistence of A and B is intentional during qualification.

### D04: PCM sample formats, byte-to-`f32` conversion, and dBFS/peak metering
- **Job:** Represent raw PCM sample encodings, decode packed little-endian PCM bytes to normalized `f32`, and convert linear amplitude to/from dBFS or compute peak dBFS.
- **Implementations:**
  - Sample format & byte-to-`f32` conversion:
    - A: `platform/audio-device/src/sample_convert.rs:14-27,102-171` — `SampleFormat::{I16, I24Packed, I24In32, I32, F32}`, `decode_to_f32`, `encode_from_f32`, `interleave`, `deinterleave` (lacks `U8`).
    - B: `platform/mediaio/src/audio.rs:5-45` — `AudioSampleFormat::{U8, I16, I24, I32, F32}` and `AudioBuffer`.
    - C: `platform/game-audio/src/decode.rs:247-305` — `append_audio_buffer_as_f32`, an inline `U8`/`I16`/`I24`/`I32`/`F32` -> `f32` decoder duplicating `sample_convert.rs` even though `game-audio` depends on both `audio-device` and `mediaio`.
  - dB / peak conversions:
    - D: `platform/audio-device/src/level_meter.rs:44-76,102-120` — `amplitude_to_dbfs(f64)`, `dbfs_to_amplitude(f64)`, `peak(&[f32])` (empty slice returns `Err(LevelError::Empty)`).
    - E: `platform/audio-device/src/sample_convert.rs:358-395` — `peak_dbfs(&[f32])` in the **same crate**, with an 8-way unrolled loop and different empty-slice behavior (returns `Ok(f64::NEG_INFINITY)` instead of error).
    - F: `platform/game-audio/src/effects.rs:142-160` — `db_to_linear(f32)` and `linear_to_db(f32)` floored at `-160.0` dB.
- **How they differ:** `SampleFormat` vs `AudioSampleFormat` disagree on `U8` and `I24In32`; `sample_convert::decode_to_f32` allocates a new `Vec<f32>` while `game-audio`'s `append_audio_buffer_as_f32` appends into a caller `Vec<f32>` (avoiding re-allocs on streaming); `peak_dbfs` and `level_meter::peak` + `amplitude_to_dbfs` disagree on empty slices and error types (`ConvertError` vs `LevelError`); `game-audio` clamps silence to `-160 dB` while `audio-device` uses `-inf`.
- **Pros/cons:** A/D: thoroughly tested, exact IEEE power-of-two scaling, clear contracts; missing `U8` and append-into-buffer API. B: clean minimal format enum for file I/O. C/E/F: duplicate conversion logic and split conventions.
- **Recommended winner and why:** Standardize PCM conversion on `platform/audio-device/src/sample_convert.rs` (add `U8` and a `decode_into_f32` append helper, and share or convert cleanly with `mediaio::AudioSampleFormat`), and remove duplicate `peak_dbfs` from `sample_convert.rs` in favor of `audio-device/src/level_meter.rs` (keeping `game-audio`'s `-160 dB` RT floor as a thin wrapper if game DSP relies on finite floors).
- **Migration effort:** M — add `U8` + `decode_into_f32` in `audio-device`, replace `append_audio_buffer_as_f32` in `game-audio`, reconcile `peak_dbfs` callers.
- **Risk:** low — rounding/scaling formulas are identical (`1.0 / 32768.0`, `1.0 / 8388608.0`, `1.0 / 2147483648.0`); only empty-slice sentinel handling in `peak_dbfs` tests needs care.
- **Crosses slice boundaries:** yes; `domains/audio/daw/src/metering.rs:756` (`gain_to_db`, `sample_peak_dbfs`) and `domains/audio/audio-dsp/src/format.rs` also implement PCM/dB conversions.
- **Replacement-plan overlap:** none.

### D05: Audio sample-rate conversion and Kaiser `bessel_i0` (`game-audio` vs `mediaio` vs `audio-device`)
- **Job:** Resample audio between sample rates and evaluate the modified Bessel function `I_0(x)` for Kaiser-windowed sinc filters.
- **Implementations:**
  - A: `platform/game-audio/src/resampler.rs:1-85` — pure-Rust polyphase Kaiser-windowed sinc resampler (`SincTable`, 128 phases, AVX2+FMA fast path, zero-alloc RT loop) with its own private `fn bessel_i0(x: f64) -> f64` at line 76.
  - B: `platform/mediaio/src/audio.rs:76-205` & `platform/mediaio/src/ffmpeg_native/resample.rs:55,138` — `Pcm16StereoResampler` and `resample_audio_buffer` wrapping LGPL FFmpeg's `libswresample`.
  - C: `platform/audio-device/src/fir_design.rs:80-105,199` — `pub fn bessel_i0(x: f64) -> f64` and Kaiser-windowed sinc FIR designer (already a dependency of `game-audio`).
- **How they differ:** A is pure Rust, supports arbitrary ratios/pitch sweeps and zero-alloc RT audio, and uses `f32` interleaved samples; B wraps `libswresample` over C FFI for `i16` stereo / `AudioBuffer` media export pipelines and inherits `i32` byte-count chunk limits (`PCM16_STEREO_MAX_CHUNK_FRAMES` in `mediaio/src/audio.rs:57`). Meanwhile `bessel_i0` is duplicated verbatim between `audio-device/src/fir_design.rs:80` and `game-audio/src/resampler.rs:76`.
- **Pros/cons:** A: owned pure Rust, fast, SIMD-accelerated, no LGPL dependency. B: supports multi-format `AudioBuffer` resampling in FFmpeg pipelines today, but keeps `mediaio` tied to `libswresample`. C: already public and tested in `audio-device`.
- **Recommended winner and why:** Reuse `audio_device::fir_design::bessel_i0` immediately inside `game-audio/src/resampler.rs`, and standardize streaming audio resampling on a shared pure-Rust polyphase sinc resampler (evolving A) so `mediaio` can drop `libswresample` as part of FFmpeg replacement.
- **Migration effort:** M — trivial S edit for `bessel_i0`; M to generalize/share the pure-Rust streaming resampler with `mediaio` (and verify SNR/passband parity against `libswresample`).
- **Risk:** medium — audio export resampling requires strict stopband attenuation and streaming partition invariance (`mediaio/tests/resample_stream.rs`).
- **Crosses slice boundaries:** no (though `domains/audio/daw` consumes `mediaio` resampling).
- **Replacement-plan overlap:** REPLACEMENT-PLAN N01 (`ffmpeg-lgpl` / `libswresample`, replace-in-house P0, RW1/RW2 M4).

### D06: Transposed Direct-Form II biquad filters (`audio-device` vs `game-audio` + cross-slice)
- **Job:** Compute RBJ Audio EQ Cookbook biquad coefficients (`b0, b1, b2, a1, a2`) and filter audio samples in `f64` Transposed Direct Form II with denormal flushing.
- **Implementations:**
  - A: `platform/audio-device/src/biquad.rs:22-90,254-308` — `FilterKind`, `Coeffs`, `design()`, `Biquad` (`f64` TDF-II with coupled `DENORMAL_FLUSH`).
  - B: `platform/game-audio/src/effects.rs:164-237` — `SmoothBiquad`: delegates coefficient calculation to `audio_device::biquad::design` and imports `DENORMAL_FLUSH`, yet duplicates the five coefficient fields, `z1`/`z2` state, and the exact TDF-II `process()` loop solely because `audio_device::biquad::Biquad` exposes no `set_coeffs(&mut self, coeffs: Coeffs)` method!
  - C (cross-slice): `domains/audio/audio-dsp/src/effect.rs:131-215` — `BiquadCoeffs::lowpass_rbj` and `BiquadEffect` reimplementing RBJ cookbook formulas and `f64` TDF-II.
  - D (cross-slice): `domains/audio/daw/src/metering.rs:101-195` — `BiquadCoefficients` and `BiquadState` implementing `f64` TDF-II (with BS.1770 K-weighting coefficient generators).
- **How they differ:** A has full RBJ filter kinds, stability checks, and coupled denormal flush, but immutable coefficients; B adds live coefficient updates without resetting `z1`/`z2`; C and D do not reuse `audio_device::biquad::Coeffs`/`Biquad` and lack coupled denormal flushing in `BiquadState`.
- **Pros/cons:** A: complete RBJ design, stability tests, documented coupled denormal flush. B/C/D: duplicate TDF-II state and math across 4 crates.
- **Recommended winner and why:** `platform/audio-device/src/biquad.rs`. Add `Biquad::set_coeffs(&mut self, coeffs: Coeffs)` and `Biquad::passthrough()` to `audio-device`, replace `SmoothBiquad`'s duplicated fields/loop with a thin wrapper (or direct use) of `Biquad`, and let `audio-dsp`/`daw` reuse `Coeffs`/`Biquad`.
- **Migration effort:** S — add two methods to `audio-device/src/biquad.rs`, simplify `game-audio/src/effects.rs`, and optionally migrate `audio-dsp` and `daw`.
- **Risk:** low — `SmoothBiquad::process` is already line-for-line identical to `Biquad::process`.
- **Crosses slice boundaries:** yes (`domains/audio/audio-dsp`, `domains/audio/daw`).
- **Replacement-plan overlap:** none.

### D07: Lock-free SPSC ring buffers (`audio-device/src/ring.rs` vs `game-audio/src/queue.rs`)
- **Job:** Bounded, wait-free, single-producer single-consumer (SPSC) lock-free ring buffer for passing data between real-time audio callbacks and control threads without allocations or locks.
- **Implementations:**
  - A: `platform/audio-device/src/ring.rs:13-385` — `SpscRing<T: Copy + Default>` / `SpscProducer<T>` / `SpscConsumer<T>`, storing `Box<[UnsafeCell<T>]>` of size `min_cap + 1`, slice-oriented `push_slice`/`pop_slice` using `ptr::copy_nonoverlapping`, overflow/underflow counters, and error latch.
  - B: `platform/game-audio/src/queue.rs:15-190` — `spsc_queue<T>` / `QueueProducer<T>` / `QueueConsumer<T>`, storing power-of-two `Box<[UnsafeCell<MaybeUninit<T>>]>`, supporting arbitrary non-`Copy` `Send` values (`Arc<SoundData>`, commands), single-item `try_push`/`try_pop`/`peek` with proper `Drop` cleanup.
- **How they differ:** A optimizes bulk `Copy` sample streaming (modulo wrap, slice memcpy, underrun/overrun counters); B handles owned non-`Copy` message passing (power-of-two bitmask, `MaybeUninit` + `Drop`). Both hand-roll `unsafe` `UnsafeCell` + `AtomicUsize` Acquire/Release protocols in separate crates (even though `game-audio` depends on `audio-device`), and neither pads `head` and `tail` onto separate cache lines (risking false sharing under high RT contention).
- **Pros/cons:** A: fast bulk sample transfer and RT telemetry, cannot hold `Arc`/non-`Copy`. B: safe ownership transfer of `Send` types, no bulk slice memcpy or telemetry.
- **Recommended winner and why:** Keep both specialized APIs (bulk `Copy` sample ring vs owned `Send` message queue — genuinely distinct performance/ownership needs), but co-locate them in one audited lock-free primitives module (e.g., `core/threads` or `platform/audio-device/src/ring.rs`) with cache-line alignment (`#[repr(align(64))]`) on `head`/`tail` and shared concurrency stress tests.
- **Migration effort:** M — move `spsc_queue` next to `SpscRing` (or into `core/threads`), add cache-line padding, and re-export from `game-audio`.
- **Risk:** medium — touching `unsafe` Acquire/Release atomics and `Drop` requires careful review and stress/Miri validation.
- **Crosses slice boundaries:** no (optionally yes if promoted to `core/threads`).
- **Replacement-plan overlap:** none.

### D08: Direct `rustfft` planning in `game-audio` vs shared `core/numerics` FFT boundary
- **Job:** Plan and execute `f32` Fast Fourier Transforms (used by partitioned convolution and Vorbis IMDCT).
- **Implementations:**
  - A: `platform/game-audio/src/convolver.rs:30-31,201,392` — directly imports `rustfft::{Fft, FftPlanner}` and constructs `FftPlanner::<f32>::new()` per convolver.
  - B: `platform/game-audio/src/owned/mdct.rs:12-13,23-35` — directly imports `rustfft` with a separate global `OnceLock<Mutex<FftPlanner<f32>>>` and allocates a fresh `vec![Complex32::new(0.0, 0.0); n]` per `imdct_fft` call.
  - C (cross-slice): `core/numerics/src/fft.rs:204-260` — `FftPlanF32`, a zero-allocation reusable `f32` FFT plan specifically created as the workspace wrapper over `rustfft`.
- **How they differ:** `game-audio` declares `rustfft = { workspace = true }` directly in `platform/game-audio/Cargo.toml:14` and uses two different planning lifetimes internally (per-instance in `convolver.rs`, global `Mutex` in `mdct.rs`), bypassing `core/numerics::fft::FftPlanF32`. When `rustfft` is replaced in-house (R37), both `core/numerics` and two modules inside `game-audio` must be rewritten separately.
- **Pros/cons:** A/B: avoids a `numerics` dependency edge for `game-audio`, but duplicates `rustfft` coupling and leaks per-call heap allocations in `mdct.rs`. C: centralizes FFT implementation behind one crate boundary (`core/numerics`), making R37 a single swap.
- **Recommended winner and why:** `core/numerics/src/fft.rs` (`FftPlanF32`) — or a tiny FFT crate in `core/*` if `game-audio` should not pull `faer` via `numerics`. (Note: `core/numerics` depends on `faer`, so either feature-gate `faer` in `numerics` or put the owned FFT in a lean `core` module; do not leave two independent `rustfft` consumers when replacing `rustfft`.) Also reuse scratch buffers in `owned/mdct.rs` instead of allocating per frame.
- **Migration effort:** M — expose a lightweight FFT boundary without `faer` overhead, switch `convolver.rs` and `owned/mdct.rs` to it, and drop direct `rustfft` from `game-audio/Cargo.toml`.
- **Risk:** low — identical `Complex32` math and bit-compatible output.
- **Crosses slice boundaries:** yes (`core/numerics`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN R37 (`rustfft`, replace-in-house P2, tracks N1 and G8/M4).

### D09: Confined SDL3 shared-library discovery (`audio-device` Windows loader vs `window-input` Linux loader vs `foundation::native`)
- **Job:** Locate the pinned `sdl3-3.4.22` shared library (`SDL3.dll` on Windows, `libSDL3.so.0` on Linux) inside confined SDK directories, reject symlink escapes and `SDL_DYNAMIC_API`/`SDL3_DYNAMIC_API` hijacking, and load it via `foundation::dynlib::DynLib`.
- **Implementations:**
  - A: `platform/audio-device/src/backend/sdl/loader.rs:55-205` — Windows-only confined SDL3 discovery (`WINDOWS_SDL3_SDK_SUBDIRS`, `find_dll_confined`, `find_sdl3_dll_with`, checking `SDL3_DYNAMIC_API`, `SDL_DYNAMIC_API`, `FORGE_SDL3_DIR`, `NativeLib::Base`, `BROADSWORD_SDK_PREFIX`, `LOCALAPPDATA`/`USERPROFILE`). On Linux it delegates to `window_input`.
  - B (cross-slice): `platform/window-input/src/linux/sdl3/discovery.rs:12-165` — Linux-only confined SDL3 discovery (`SDL3_SDK_SUBDIRS`, `find_sdl3_library_confined`, `find_sdl3_library_with`) with nearly line-for-line identical env-var, symlink-confinement, and fallback logic.
  - C (cross-slice): `core/foundation/src/native.rs` (`NativeLocator` / `NativeLib`) — used by `platform/mediaio/src/ffmpeg_native.rs:1504,1585`, `platform/mediaio/src/ffmpeg_cli.rs:126`, and `platform/mediaio/src/denoise.rs:17` for FFmpeg and OIDN, while SDL3 bypasses `NativeLib` and hardcodes `"sdl3-3.4.22-*"` directory names in two separate crates.
- **How they differ:** Every SDL3 version bump (e.g., `3.4.22` -> `3.4.23`) or SDK root policy change must be edited identically in `audio-device/src/backend/sdl/loader.rs` and `window-input/src/linux/sdl3/discovery.rs` (plus `native/manifest.toml`), and SDL3 discovery cannot be driven through `NativeLocator` like FFmpeg/OIDN.
- **Pros/cons:** A/B: strict security confinement and good unit tests, but duplicated across two crates and version-hardcoded. C: single source of truth for native SDK resolution (`FORGE_NATIVE_ROOT`, `forge.toml`, `BROADSWORD_SDK_PREFIX`) across OSes.
- **Recommended winner and why:** `core/foundation/src/native.rs` (`NativeLocator` + a `NativeLib::Sdl3` variant and a single confined-library helper). Have both `window-input` (Linux) and `audio-device` (Windows) call it so SDL3 version pins and confinement rules live in one place.
- **Migration effort:** S — add `NativeLib::Sdl3` + confined lookup helper in `core/foundation/src/native.rs`, replace A and B with thin wrappers.
- **Risk:** medium — security-sensitive dynamic library confinement; preserve all existing negative tests (symlink escape, relative `FORGE_SDL3_DIR`, `SDL_DYNAMIC_API` rejection).
- **Crosses slice boundaries:** yes (`core/foundation`, `platform/window-input`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN N10 (`sdl3`, keep-for-now P2).

### D10: Mediaio H.264/HEVC bitstream parsing and FFmpeg video encode/decode layers
- **Job:** (1) Parse H.264 Annex-B NAL units, strip emulation-prevention bytes (`0x00 0x00 0x03`), read Exp-Golomb bitstreams, and parse SPS dimensions; (2) encode, decode, and mux video streams via FFmpeg / hardware codecs.
- **Implementations:**
  - Annex-B / RBSP / SPS parsing:
    - A: `platform/mediaio/src/h264.rs:71-299` — `split_annex_b_nals`, `strip_emulation_prevention`, `BitReader` (`read_ue`/`read_se`), `parse_sps_dimensions`, `parse_annexb_dimensions`.
    - B: `platform/mediaio/src/codec/bitstream.rs:320-950` — `strip_epb_bounded`, `RbspReader`, `H264Sps::parse` (with bounds caps `MAX_PARAM_SET_RBSP_BYTES`), plus `platform/mediaio/src/codec/hevc_bitstream.rs:147` (`strip_epb_with_counts`, reusing `RbspReader`).
  - Video encode/decode/mux execution:
    - C: `platform/mediaio/src/h264.rs:309-620` — `encode_h264_annexb` and `H264Decoder` spawn the external `ffmpeg` CLI subprocess via `std::process::Command` plus two fresh OS threads (`std::thread::spawn` at lines 383, 388, 489, 494) to pump pipes.
    - D: `platform/mediaio/src/ffmpeg_native.rs:1821-2325` — `encode_mux_yuv420_to_file` and `demux_decode_yuv420_from_file` run a direct raw `libavformat`/`libavcodec` FFI loop (whereas `encode_mux_audio_to_file` at line 2374 already delegates to `CodecRegistry` + `container::Muxer`).
    - E: `platform/mediaio/src/codec/{registry.rs,ffmpeg.rs,ffmpeg_legacy.rs,nvdec.rs,vaapi.rs}`, `platform/mediaio/src/container.rs`, `platform/mediaio/src/pipeline.rs` (`VideoStreamReader`, `AudioStreamReader`, `MediaStreamWriter`) — unified registry-dispatched hardware/software pipeline.
- **How they differ:** A has unbounded allocation on untrusted NALs (`Vec::with_capacity(nal.len())`) and only parses SPS dimensions; B is bounded, full-spec, and feeds VAAPI/NVDEC. C spawns external CLI processes and OS threads per call and uses compatibility wrappers over `ffmpeg_cli` (`h264.rs:45-68`); D duplicates raw libavformat/libavcodec setup instead of routing through E (`CodecRegistry` + `container::Muxer`/`Demuxer`).
- **Pros/cons:** A/C: legacy simplicity, high overhead, subprocess/pipe failure modes, unbounded EPB stripping. D: direct in-process convenience wrapper, duplicates mux/codec loop. B/E: bounded, hardware-accelerated (NVDEC/VAAPI), policy-enforced (`CodecPolicy`), royalty-free vs legacy cleanly separated.
- **Recommended winner and why:** Standardize bitstream parsing on `platform/mediaio/src/codec/bitstream.rs` (make `parse_annexb_dimensions` delegate to `H264Sps::parse`), route `ffmpeg_native::encode_mux_yuv420_to_file` / `demux_decode_yuv420_from_file` through `CodecRegistry` + `container` (just like `encode_mux_audio_to_file` already does), and deprecate/remove CLI-spawning `h264.rs` encode/decode once callers migrate.
- **Migration effort:** M — rewire `parse_annexb_dimensions` (S), convert `ffmpeg_native` video helpers to `CodecRegistry` + `container` (S), migrate/retire `h264.rs` subprocess callers (M).
- **Risk:** medium — check `mediaio/tests/h264.rs` and any downstream `domains/media/*` or `crash-sim` callers of `h264.rs` before removal.
- **Crosses slice boundaries:** yes (downstream callers in `domains/media/*` and `domains/physics/crash-sim`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN N01 (`ffmpeg-lgpl`, P0), RW0 CI cleanup, WP-1b (`FfmpegBundledLegacy` deletion).

### D11: Three image denoisers with split APIs in `mediaio`
- **Job:** Denoise noisy Monte Carlo / path-traced images using beauty + auxiliary AOVs (albedo, normal).
- **Implementations:**
  - A: `platform/mediaio/src/denoise.rs:263,326` — `JointATrousDenoiser` (pure-Rust feature-guided à-trous + temporal filter), implementing `ImageDenoiser`.
  - B: `platform/mediaio/src/denoise.rs:854,1326,1593` — `OidnDenoiser` (dynamic Intel OIDN 2.5.1 C-ABI loader), implementing `ImageDenoiser` and selected alongside A via `DenoiserSelector` / `DenoiseInput` / `DenoiseOutput` / `DenoiseError`.
  - C: `platform/mediaio/src/clean_net.rs:44,83,107-125,223` — `Net` + `Seen<'a>` + embedded `clean_net.bin` weights, an in-house 5-level CNN denoiser whose API takes `Seen<'_>` + `samples: u32` + `&Pool` and returns `Result<Vec<[f32; 3]>, String>`, without implementing `ImageDenoiser` or integrating with `DenoiserSelector` / `EnhancementEngine`.
- **How they differ:** A and B share one trait (`ImageDenoiser`), one validated `DenoiseInput`/`DenoiseOutput` contract, `DenoiseError`, and workload selection (`DenoiserSelector`); C defines a parallel input struct (`Seen`), uses `Result<_, String>`, and cannot be selected or benchmarked through `ImageDenoiser` (`mediaio/examples/enhance_bench.rs` can only benchmark `ImageDenoiser` trait objects).
- **Pros/cons:** Keeping all three backends during OIDN qualification is intentional (fast temporal fallback A, reference OIDN B, in-house neural successor C), but keeping C behind a completely separate API forces callers (e.g., path tracer, studio render, `EnhancementEngine`) to write custom adapter code.
- **Recommended winner and why:** Keep all three implementations during the N09 parity gate, but standardize the interface on `ImageDenoiser` + `DenoiserSelector` in `platform/mediaio/src/denoise.rs` by implementing `ImageDenoiser` for `clean_net::Net` (adding `DenoiserBackendKind::CleanNet`) and converting `clean_net` errors to `DenoiseError`.
- **Migration effort:** S — add an `ImageDenoiser` impl + `DenoiserBackendKind::CleanNet` adapter over `clean_net::Net`.
- **Risk:** low — additive trait implementation; existing direct callers of `clean_net::Net` remain unbroken during transition.
- **Crosses slice boundaries:** yes (callers in `domains/render/path-tracer`, `domains/render/studio-render`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN N09 (`oidn` / `clean_net`, replace-in-house P1, tracks DN/F4/X5).

### D12: sRGB transfer functions and PSNR image-quality metrics (`mediaio` vs `platform/color` and render/image domains)
- **Job:** (1) Convert between sRGB and linear light RGB; (2) compute MSE/PSNR between two images.
- **Implementations:**
  - sRGB <-> linear:
    - A: `platform/mediaio/src/visual_eval.rs:60-78` — `pub fn srgb_to_linear(c: f32) -> f32` and `pub fn linear_to_srgb(c: f32) -> f32`.
    - B (cross-slice): `platform/color/src/linear.rs:10-115` — `srgb_to_linear_f32/f64`, `linear_to_srgb_f32/f64`, and LUT-accelerated `linear_to_srgb_u8`.
    - C (cross-slice): additional copies in `domains/render/render/src/color.rs:7-25`, `domains/render/path-tracer/src/texture.rs:38-45`, `domains/render/path-tracer/src/cpu_rt.rs:1156`, `domains/render/path-tracer/src/math.rs:273`, `domains/image/texture-author/src/mipmap.rs:230-242` & `layers.rs:239`.
  - MSE / PSNR:
    - D: `platform/mediaio/src/image.rs:75-145` — `mse_and_psnr_u8` computing per-channel `u8` MSE and PSNR (`PsnrError`).
    - E: `platform/mediaio/src/visual_eval.rs:495-565` — `evaluate_with_options` computing combined RGB MSE/RMSE/PSNR alongside SSIM and CIEDE2000 on `EvalImage`.
- **How they differ:** `visual_eval.rs` computes sRGB transfer functions locally instead of depending on `platform/color` (or sharing via `core/foundation`); `image::mse_and_psnr_u8` computes per-plane `u8` PSNR (useful for Y/U/V planar codec tests) while `visual_eval::evaluate` computes combined 3-channel display-RGB PSNR on `EvalImage`.
- **Pros/cons:** B (`platform/color/src/linear.rs`) is the authoritative colorimetry module with reference-tested `f32`/`f64`/LUT conversions; A duplicates the IEC 61966-2-1 formula. For PSNR, D and E serve slightly different shapes (arbitrary planar `u8` vs RGB `EvalImage`), though both duplicate the MSE->PSNR formula and error boilerplate.
- **Recommended winner and why:** Standardize sRGB/linear conversions on `platform/color/src/linear.rs` (or move the pure-math transfer functions to `core/foundation` if `mediaio` shouldn't depend on `platform/color`, so every crate can call them). Keep `visual_eval` for full visual QA and have `image::mse_and_psnr_u8` stay focused on raw planar/YUV byte buffers or move into `visual_eval`.
- **Migration effort:** S — add `color` dependency (or move `linear.rs` into `foundation`) and delete duplicate sRGB functions in `mediaio/src/visual_eval.rs` (and cross-slice copies).
- **Risk:** low — IEC 61966-2-1 transfer function constants are standard; verify threshold (`0.04045` vs `0.0031308`) parity in existing tests.
- **Crosses slice boundaries:** yes (`platform/color`, `domains/render/*`, `domains/image/*`).
- **Replacement-plan overlap:** none.

### D13: JSON libraries and structured text asset formats (`serde_json` vs `foundation::json_form` vs raw `JsonValue` vs custom text DSL)
- **Job:** Parse and serialize structured game/asset definitions and glTF JSON documents.
- **Implementations:**
  - A: `platform/model-import/Cargo.toml:12`, `platform/model-import/src/{glb,gltf,material,shape,movement,build,picture}.rs` — external `serde_json` (`Map`, `Value`, `json!`, `serde_json::from_slice`).
  - B: `platform/minds/src/file.rs:1-85`, `platform/vfx/src/file.rs:1-85`, `platform/decals/src/def.rs:1-190` — `foundation::json` + declarative `foundation::json_form` (`Form`, `Record`, `json_record!`, `json_words!`, `Types` schema generation).
  - C: `platform/game-ui/src/file.rs:1-85`, `platform/game-script/src/value.rs:5-85` — `foundation::json::JsonValue` with hand-written object/type traversal (`read_text`, `read_value`, `write_value`, tagged `$number`/`$vec3`/`$entity`) instead of `json_form::Record`.
  - D: `platform/game-audio/src/events.rs:23-70,1018-1190` — bespoke line/indentation-oriented text format (`EVENT_FORMAT_VERSION = 1`, `EventParseLimits`, `EventParseError`, custom tokenizer and serializer) instead of `foundation::json_form` or `foundation::flat_toml`.
- **How they differ:** A pulls in external `serde_json` (inconsistent with `core/scene/src/gltf.rs`, which already parses glTF using `foundation::json`); B gives automatic round-tripping, default omission, unknown-field rejection, and generated Luau/human schema docs (`Types::describe`); C manually repeats field decoding/encoding without auto-generated schema descriptions; D introduces a completely different syntax and hand-written parser for `.events` banks that cannot share tooling, schema checks, or JSON editors with `.bsfx`, `.bsdecal`, `.bsui`, and minds.
- **Pros/cons:** A: ergonomic `json!` macro, but external crate slated for replacement (R43). B: zero external deps, consistent schema + docs + validation across Forge game assets. C: justified in `game-script/src/value.rs` for dynamic Lua values, but unnecessary boilerplate in `game-ui/src/file.rs`. D: gives exact 1-based line numbers in `EventParseError`, but adds ~600 lines of bespoke parser/serializer maintenance.
- **Recommended winner and why:** `foundation::json` + `foundation::json_form` (B). Migrate `model-import` off `serde_json` onto `foundation::json` (closing R43 for this slice), consider adopting `json_form::Record` for `game-ui/src/file.rs`, and evaluate whether `game-audio` event banks should add/migrate to a `json_form` representation (keeping v1 text reader if existing files depend on it).
- **Migration effort:** M — `model-import` migration to `foundation::json` is bounded (~7 small files); `game-audio` event format migration would be M if backwards compatibility with v1 text files is retained.
- **Risk:** medium — `serde_json` float formatting and duplicate-key handling differ slightly from `foundation::json`; verify byte/semantic parity on GLB fixtures (`model-import/tests/convert.rs`).
- **Crosses slice boundaries:** yes (`core/foundation`, `core/scene`, `platform/ui/Cargo.toml:19` also uses `serde_json`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN R43 (`serde_json`, replace-in-house P2, track K2/D24: "Replace application JSON conversion where compatible" with `foundation` JSON).

### D14: Versioned little-endian binary `Writer`/`Reader` serialization (`destruction-kit` vs `navigation` vs `foundation::serial`)
- **Job:** Encode and decode versioned little-endian binary asset/cache blobs with magic headers, version tags, bounded counts, finite `Vec3` checks, and truncation/corruption guards.
- **Implementations:**
  - A: `platform/destruction-kit/src/bytes.rs:52-200` — `Writer(Vec<u8>)` and `Reader<'a>` (8-byte magic, `u32` version, `FAR = 1e6` coordinate bounds, `LoadError`, no integrity digest).
  - B: `platform/navigation/src/save.rs:15-160` (reused by `platform/navigation/src/kept.rs:10`) — `Writer(Vec<u8>)` and `Reader<'a>` (4-byte magic `FGNV`/`FGNT`, `u32` version, `usable_point` validation, SHA-256 trailer via `foundation::sha256`, `Error::Load`).
  - C (cross-slice): `core/foundation/src/serial.rs:431-664` — generic tagged binary/text `Value` codec (`encode_binary`, `decode_binary`, `Envelope`, `MigrationRegistry`).
  - *(Note: `platform/game-net/src/bits.rs` is bit-level wire packing for QUIC datagrams — a genuinely distinct job and intentionally kept separate.)*
- **How they differ:** A and B are nearly identical private `struct Writer(Vec<u8>)` / `struct Reader<'a>(&'a [u8])` little-endian cursor helpers with subtle inconsistencies (A lacks SHA-256 integrity checks and uses `f32::to_le_bytes`, B appends SHA-256 and uses `f32::to_bits`; A has `FAR = 1e6`, B has `usable_point`). C is self-describing tagged values, which is heavier than packed flat binary arrays (vertices/tiles).
- **Pros/cons:** A/B: compact, fast, zero-overhead packed arrays, but duplicate cursor/bounds-checking boilerplate and inconsistent checksum policies. C: version migration registry, but higher space/CPU overhead for dense mesh/navmesh arrays.
- **Recommended winner and why:** Extract a small, zero-overhead, bounded little-endian `BinWriter`/`BinReader` (with optional SHA-256 envelope helper) into `core/foundation` alongside `serial.rs`, and have `destruction-kit/src/bytes.rs` and `navigation/src/{save,kept}.rs` build on it. Keep `foundation::serial` for self-describing structured documents.
- **Migration effort:** M — add `BinWriter`/`BinReader` to `core/foundation`, port `destruction-kit/src/bytes.rs` and `navigation/src/save.rs`.
- **Risk:** low — wire format of existing saved files (`FGNV` v4, destruction cooked blobs) stays byte-for-byte identical.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D15: 3D Quickhull convex hull implementations (`bodies` vs `destruction-kit`)
- **Job:** Compute the 3D convex hull of an arbitrary 3D point cloud in `f64` precision with degeneracy handling.
- **Implementations:**
  - A: `platform/bodies/src/hull/build.rs:1-65` & `platform/bodies/src/hull/large.rs` — half-edge `f64` Quickhull (Box3D/Dirk Gregorius style) with incremental coplanar face merging and vertex-count caps (`MOST_HULL` / `MOST_LARGE`), exposed indirectly via `game-physics/src/gap.rs:83` (`hull_faces`).
  - B: `platform/destruction-kit/src/quickhull.rs:51-1100` — standalone 1,100-line `f64` Quickhull producing `Hull` (`vertices`, `faces`, `volume()`, `surface_area()`, `centroid()`, `contains()`, `euler_characteristic()`), also re-exported by `domains/physics/destruction/src/lib.rs:17`.
- **How they differ:** A merges coplanar triangles into polygonal faces (critical for stable rigid-body contact manifolds) and supports capping vertices for physics hulls; B outputs triangulated `f64` hulls with rich geometric queries (`DegenerateKind`, `HullError`, Euler check) for Voronoi fracture fragments. Two separate Quickhull implementations mean numerical robustness fixes (near-coplanar vertices, tiny slivers, horizon edge extraction) are maintained twice.
- **Pros/cons:** A: tuned for physics contact manifolds and vertex-capped hulls, coplanar face merging, fast. B: clean public geometry API (`convex_hull(&[[f64; 3]]) -> Result<Hull, HullError>`) with extensive geometric predicates and exact volume/containment helpers.
- **Recommended winner and why:** Unify on one core `f64` Quickhull kernel (ideally in `core/mesh-kernel` or `core/foundation`, preserving coplanar face merging as an option and vertex capping as a parameter), with `bodies` and `destruction-kit` wrapping the shared core for their respective output structs. If keeping both short-term due to `bodies`'s tight internal half-edge layout, document the split explicitly and cross-fuzz them against each other.
- **Migration effort:** L — careful unification of coplanar face merging, tolerance rules, and determinism guarantees across both physics and fracture test suites.
- **Risk:** high — Quickhull numerical edge cases can break rigid-body replay hashes (`game-physics/tests/fixtures/cross_platform.hash`) and Voronoi fragment watertightness.
- **Crosses slice boundaries:** yes (`domains/physics/destruction` re-exports `destruction_kit::quickhull`; `core/mesh-kernel` is the natural home).
- **Replacement-plan overlap:** none.

### D16: Polyhedral mass properties & inertia tensor integration (`bodies` vs `destruction-kit` vs `domains/physics/rigid-body`)
- **Job:** Integrate exact volume, mass, center of mass, and 3×3 inertia tensor of a closed 3D polyhedron using signed tetrahedra / divergence theorem.
- **Implementations:**
  - A: `platform/bodies/src/hull.rs:495-560` (`weigh`) — signed-tetrahedron `f64` integration over polygonal hull faces returning `f32` `(volume, centroid, Mat3)`, plus primitive formulas in `platform/bodies/src/shape.rs:169` and `round.rs:178`.
  - B: `platform/destruction-kit/src/mass_props.rs:42-65,148-520` (`MassProps`, `is_closed`, `compute(&TriMesh, density)`, `merge`, `merge_all`) — full `f64` closed-triangle-mesh mass/inertia integration with parallel-axis theorem merging; re-exported by `domains/physics/destruction/src/lib.rs:17`.
  - C (cross-slice): `domains/physics/rigid-body/src/mass_props.rs:23-610` (`MassProps`, `inertia_about`) — third `f64` mass/inertia implementation with its own `V3`/`M3` types.
- **How they differ:** A accepts polygonal hull faces (`&[Vec3]` + face loops) and shifts to a reference tip vertex for precision before outputting `f32`; B accepts `TriMesh` (`&[[f64; 3]]` + `&[[u32; 3]]`), checks closedness, returns `f64` `MassProps` + parallel-axis `merge`/`merge_all`; C lives in `domains/physics/rigid-body` with a separate `MassProps` struct and error enum (`MassError`).
- **Pros/cons:** B is the cleanest, most complete `f64` polyhedral integrator (handles closedness validation, parallel-axis merging, and arbitrary meshes); A is specialized to `bodies`'s hull representation (zero triangle fan allocation); C duplicates B in a domain crate.
- **Recommended winner and why:** Promote `platform/destruction-kit/src/mass_props.rs` (B) into a shared lower-layer geometry/physics utility (e.g., `core/mesh-kernel` or `core/foundation`) with a streaming triangle-iterator entry point `compute_from_triangles(iter, density)` so `bodies/src/hull.rs` can feed polygon fans without allocation and `domains/physics/rigid-body` can retire C.
- **Migration effort:** M — extract iterator-based `f64` integrator to `core`, adapt `bodies`, `destruction-kit`, and `rigid-body`.
- **Risk:** medium — check floating-point rounding order if `bodies` replay hashes depend on exact summation order (verify with `game-physics` cross-platform hash tests).
- **Crosses slice boundaries:** yes (`domains/physics/destruction`, `domains/physics/rigid-body`, `core/mesh-kernel`).
- **Replacement-plan overlap:** none.

### D17: 3D polyhedron half-space / plane slicing (`destruction-kit/src/convex.rs` vs `destruction-kit/src/clip.rs` vs `domains/physics/destruction/src/convex_plane_slice.rs`)
- **Job:** Clip a closed 3D polyhedron against a plane/half-space and close the cut with a planar cap polygon.
- **Implementations:**
  - A: `platform/destruction-kit/src/convex.rs:8-80` (`PolygonSoup`, `make_box_soup`, `clip_soup_halfspace`) — convex-only polygon soup half-space clipper used by `platform/destruction-kit/src/pattern.rs:371` to build Voronoi cells.
  - B: `platform/destruction-kit/src/clip.rs:18-60` (`Solid`, `Face`, `Plane`, `Solid::cut`) — general non-convex solid plane clipper preserving holes via directed edge loops, used by `platform/destruction-kit/src/fracture.rs`.
  - C (cross-slice): `domains/physics/destruction/src/convex_plane_slice.rs:1-80` (`ConvexPoly`, `slice`) — indexed convex polyhedron two-sided plane slicer that even defines its own `pub struct Vec3 { x: f64, y: f64, z: f64 }` duplicating `foundation::vec::DVec3`, despite `domains/physics/destruction` depending on both `destruction-kit` and `foundation`!
- **How they differ:** A keeps only one half-space on unindexed `Vec<Vec<DVec3>>` polygons; B supports concave faces with holes and tags cut vs original surface faces; C returns both halves on an indexed convex mesh with vertex snapping, sliver volume rejection, and transcendental-free rational pseudo-angle cap sorting.
- **Pros/cons:** A: simple and fast for Voronoi half-space intersection, unindexed. B: handles arbitrary concave/holed meshes needed for real game geometry. C: superior robustness guarantees (canonical edge intersection, vertex deduplication, no trig, fail-closed validation), but lives in `domains/physics/destruction` instead of `destruction-kit` and redefines `Vec3`.
- **Recommended winner and why:** Keep B (`destruction-kit/src/clip.rs`) for general concave/holed fracture meshes, and unify the two convex-only clippers (A and C) into one indexed, `foundation::vec::DVec3`-based convex slicer in `platform/destruction-kit/src/convex.rs` (adopting C's canonical edge-intersection and rational-angle cap sorting), then re-export it to `domains/physics/destruction` (just like `quickhull`, `mass_props`, and `support_graph` already are at `domains/physics/destruction/src/lib.rs:17`).
- **Migration effort:** M — port `convex_plane_slice.rs` onto `DVec3`, move into `destruction-kit`, adapt `pattern.rs` and `domains/physics/destruction`.
- **Risk:** medium — Voronoi cell generation and destruction tests depend on winding and sliver thresholds (`SLIVER_VOLUME_FRACTION`).
- **Crosses slice boundaries:** yes (`domains/physics/destruction`).
- **Replacement-plan overlap:** none.

### D18: Deterministic cross-CPU transcendental math (`bodies/src/math.rs` vs `libm` in `navigation`)
- **Job:** Compute bit-identical `f32` transcendental functions (`sin`, `cos`, `sin_cos`, `atan2`, `asin`, `acos`, `exp`, `ln`) across Linux/Windows/x86/ARM CPUs for deterministic simulation and replay.
- **Implementations:**
  - A: `platform/bodies/src/math.rs:60-219` — hand-written minimax polynomials (`unwind`, `sin_cos`, `sin`, `cos`, `atan2`, `asin`, `acos`, `exp`, `ln`) using only `+`, `-`, `*` so no FMA or host `libm.so`/`ucrtbase.dll` drift occurs; also imported by `platform/game-physics/src/vehicle/engine.rs:6`.
  - B: `platform/navigation/Cargo.toml:12`, `platform/navigation/src/build.rs:59`, `platform/navigation/src/query.rs:998` — depends on the external `libm` crate (`libm::cosf`, `libm::sinf`), which is also used across slices in `domains/physics/crash-sim*`.
- **How they differ:** A is zero-dependency and fast (~1e-6–1e-7 accuracy tuned for physics), but is private to `bodies` (forcing `game-physics` to import `bodies::math::{exp, ln}`) and has lower ULP accuracy than IEEE-754 libm; B (`libm`) provides full ~0.5–1 ULP IEEE accuracy across the entire C math library (`f32` and `f64`), is already in `[workspace.dependencies]`, and is classified `keep-for-now` in REPLACEMENT-PLAN R18.
- **Pros/cons:** A: zero external dependency, very fast, no FMA. B: standard IEEE-accuracy deterministic math already used by `navigation` and `crash-sim`, zero custom polynomial maintenance.
- **Recommended winner and why:** Standardize on one project-wide policy: either use `libm` (`R18`, already `keep-for-now`) across `navigation`, `crash-sim`, and `bodies` where cold/non-inner-loop trig/exp is called, OR if `bodies` needs its faster minimax approximations in hot paths, promote `bodies/src/math.rs`'s deterministic math into `core/foundation` (and drop `libm` from `navigation`, which only calls `cosf`/`sinf` twice!). Right now `navigation` pulls in `libm` for just two call sites (`build.rs:59`, `query.rs:998`) while `bodies` hand-rolls 8 functions.
- **Migration effort:** M (S if simply replacing `navigation`'s two `libm` calls or exposing a `foundation::det_math` module; M if replacing `bodies/src/math.rs` with `libm` and re-blessing replay hashes).
- **Risk:** medium — changing trig/exp ULP rounding changes deterministic physics/navmesh bit hashes (`game-physics/tests/fixtures/cross_platform.hash`, `navigation/src/kept.rs`).
- **Crosses slice boundaries:** yes (`domains/physics/crash-sim*`, `core/foundation`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN R18 (`libm`, keep-for-now P3, tracks PH1/G2).

### D19: PRNGs and 64-bit FNV-1a hashing (`foundation::{rng,hash}` vs hand-rolled duplicates across the slice)
- **Job:** Generate deterministic seeded pseudo-random numbers (SplitMix64, Xoshiro256++, LCG, XorShift64*) and compute 64-bit FNV-1a hashes.
- **Implementations:**
  - Canonical (`core/foundation`): `core/foundation/src/rng.rs:4-85` (`SplitMix64`, `Rng` Xoshiro256++) and `core/foundation/src/hash.rs:27-70` (`FNV1A64_OFFSET`, `FNV1A64_PRIME`, `fnv1a64`, `fnv1a64_update`, `Fnv1a64Hasher`) — already used in `game-script`, `minds`, `game-net`, `game-ui`, `destruction-kit/src/pattern.rs`, `navigation` tests, and `mediaio/examples/enhance_bench.rs`.
  - Hand-rolled PRNG copies in slice:
    - `platform/game-audio/src/cue.rs:14-45` (`DeterministicRng` — verbatim copy of `SplitMix64` constants and mix).
    - `platform/decals/src/mark.rs:97-106` (`three` — verbatim inline `SplitMix64` despite `decals` depending on `foundation`).
    - `platform/audio-device/src/synthetic.rs:114` (inline 64-bit Knuth LCG, duplicated in `platform/audio-device/examples/devicecheck.rs:291` and `platform/audio-device/tests/devicecheck.rs:97`).
    - `platform/bodies/src/tree.rs:1079-1091` (`Dice`, XorShift64*), `platform/bodies/src/collide/tests.rs:19`, `platform/bodies/tests/common/fuzz.rs:94,373`, `platform/bodies/src/graph.rs:196`, `platform/mediaio/src/clean_sums.rs:390`, `platform/mediaio/src/codec/bitstream.rs:2580`, `platform/mediaio/src/codec/hevc_bitstream.rs:3241`.
    - *(Note: `platform/vfx/src/random.rs:3-15` uses PCG-3D specifically so CPU particles match WGSL GPU shaders bit-for-bit — keep on purpose.)*
  - Hand-rolled FNV-1a 64 copies in slice:
    - `platform/game-physics/src/world.rs:1029-1046` (`state_hash` — inline FNV-1a despite depending on `foundation`).
    - `platform/game-audio/src/events.rs:2420-2434` (`fnv1a_str`, `fnv1a_u64`).
    - `platform/navigation/src/kept.rs:22-29` (`const fn mixed` — hand-rolled only because `foundation::hash::fnv1a64_update` is not yet `const fn`).
    - `platform/bodies/tests/common/mod.rs:124`, `platform/bodies/tests/common/fuzz.rs:436`, `platform/destruction-kit/examples/scene_bench.rs:90`.
- **How they differ:** Multiple PRNG algorithms (SplitMix64, XorShift64*, Knuth LCG, glibc LCG) with inconsistent float conversion (`>> 40` vs `>> 11` vs modulo) and duplicated magic constants (`0x9e3779b97f4a7c15`, `0x100000001b3`).
- **Pros/cons:** `foundation::{rng,hash}` is already in Tier 0, tested, and widely adopted; inline copies risk typos in constants and make seeding/reproducibility inconsistent.
- **Recommended winner and why:** `core/foundation/src/{rng,hash}.rs` (make `fnv1a64_update` a `const fn`, and add `next_f32_unit`/`range_f32` to `SplitMix64` so `cue.rs` and `decals/src/mark.rs` can use it directly). Keep `platform/vfx/src/random.rs` (PCG-3D) on purpose for CPU/GPU shader bit-parity.
- **Migration effort:** S — small mechanical swaps (plus adding `foundation` dep to `game-audio` if desired, or keeping `SplitMix64` in `foundation` which `audio-device` already depends on).
- **Risk:** low — `SplitMix64` and FNV-1a 64 outputs are bit-identical when replacing identical formulas; only LCG/XorShift test-seed replacements change test inputs (not golden fixtures if excluded).
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D20: Piecewise-linear parameter / effect curves (`vfx/src/curve.rs` vs `game-audio/src/events.rs` + cross-slice)
- **Job:** Store sorted `(x, y)` control points and evaluate piecewise-linear interpolation with endpoint clamping.
- **Implementations:**
  - A: `platform/vfx/src/curve.rs:9-60` — `Curve(pub Vec<(f32, f32)>)` using `partition_point` binary search (`between`), plus `Gradient` and a 64-step prebaked `Table<T>` LUT.
  - B: `platform/game-audio/src/events.rs:107-130` — `ParamCurve { pub points: Vec<(f32, f32)> }` using linear `windows(2)` scan, NaN-safe clamping (`!x.is_finite()`), and duplicate-x guard (`span > 1e-7`).
  - C (cross-slice): `platform/sequence/src/curve.rs:118`, `platform/timeline/src/curve.rs:26`, `platform/animation-core/src/curve.rs:45` — richer keyframe curves supporting Bezier/Hermite/step tangents in `f64`.
- **How they differ:** A panics if `points` is empty or divides by zero if two points share an `x` (relies on load-time validation), uses `O(log n)` `partition_point`, and assumes `[0, 1]` for `Table`; B handles empty slices, NaN, and coincident `x` defensively in `evaluate()`, using `O(n)` linear scan.
- **Pros/cons:** A: fast, generic `between<T>` works for scalars and RGBA gradients, has LUT baking. B: safer against NaN/empty/coincident points on untrusted audio event inputs. C: serves full animation/timeline editing (genuinely richer).
- **Recommended winner and why:** Keep C (rich spline animation/timeline curves) separate from lightweight game-runtime piecewise-linear curves, and unify A and B into one small, NaN/empty-safe `PiecewiseCurve` utility (with binary search + coincident-x guard + optional `Table` baker) if a shared home exists (e.g., `core/foundation`).
- **Migration effort:** S — small self-contained type (~60 lines) and trivial call-site updates in `vfx` and `game-audio`.
- **Risk:** low — identical linear interpolation math; check `vfx` JSON `Form` impl and `game-audio` event curve tests.
- **Crosses slice boundaries:** yes (`platform/sequence`, `platform/timeline`, `platform/animation-core`).
- **Replacement-plan overlap:** none.

### D21: Two separate copies of Luau 0.748 compiled and linked (`game-script` via `mlua` vs `script-check` vendored C++)
- **Job:** Parse, analyze, compile, and execute Luau 0.748 gameplay scripts.
- **Implementations:**
  - A: `platform/game-script/Cargo.toml:14` — `mlua = { version = "0.12.3", features = ["luau-jit"] }`, which compiles C++ Luau 0.748 via `luau0-src` (`0.24.1+luau748`).
  - B: `platform/script-check/build.rs:6-48` & `platform/script-check/vendor/luau/` — compiles a second full vendored C++ copy of Luau 0.748 (`Common`, `Ast`, `Bytecode`, `Compiler`, `VM`, `Config`, `Analysis`) via `cc::Build`, force-including a 19 KB preprocessor macro header `platform/script-check/src/isolate.h` (`-include` / `/FI`) to rename every C++ symbol so the linker does not collide with A!
- **How they differ:** Both compile Luau 0.748 C++ from scratch (`Common`, `Ast`, `Bytecode`, `Compiler`, `VM` are built twice!), doubling C++ compile time and binary size in host targets (Studio/editor) that link both `game-script` and `script-check`. Any upgrade to `mlua`/`luau0-src` can silently desync the runtime language version from the vendored type checker unless `vendor/luau` and `isolate.h` are manually updated in lockstep.
- **Pros/cons:** Current split avoids forking `mlua`/`luau0-src` (which doesn't expose `Luau::Analysis`), and `isolate.h` prevents ODR UB; however, maintaining a 19 KB symbol-renaming header and compiling `VM`+`Compiler` twice is fragile and heavy.
- **Recommended winner and why:** Keep both operational units only if `mlua` cannot expose `Analysis`, **or** consolidate the C++ build so both `mlua` (via `luau0-src` or a single workspace Luau static lib) and `script-check` compile against one pinned Luau 0.748 source tree—and at minimum, trim `script-check/build.rs:6` if any of `VM`/`Bytecode` aren't needed by `Analysis`, and add a build/test assertion pinning `script-check/vendor/luau` version == `mlua` Luau runtime version.
- **Migration effort:** L — unifying the C++ build requires coordinating with `mlua`/`luau0-src` FFI build flags; adding a version-lock check is S.
- **Risk:** high — C++ ODR violations across two Luau builds cause silent memory corruption if `isolate.h` misses even one new symbol on upgrade.
- **Crosses slice boundaries:** no (affects `host/*` link targets).
- **Replacement-plan overlap:** REPLACEMENT-PLAN V01 (`Luau runtime` via `mlua`, keep-for-now) & V02 (`Luau checker` vendored C++, keep-for-now), explicitly noting they must stay aligned.

### D22: glTF / GLB container reading and writing (`model-import` vs `core/scene` vs `domains/render/render` vs Python `make_models.py`)
- **Job:** Read and write glTF 2.0 / GLB 2.0 binary containers (`glTF` magic, 4-byte aligned JSON + BIN chunks, buffer views, accessors).
- **Implementations:**
  - A: `platform/model-import/src/glb.rs:27-80` & `platform/model-import/src/gltf.rs:100-170` — hand-rolled GLB chunk slicing (`bytes.starts_with(b"glTF")`) and `serde_json`-based GLB writer/repacker.
  - B (cross-slice): `core/scene/src/gltf.rs:1963-2315` — in-house `foundation::json`-based glTF/GLB/VRM reader (note: `model-import` already depends on `scene` in `platform/model-import/Cargo.toml:11`!).
  - C (cross-slice): `domains/render/render/Cargo.toml` — external `gltf` crate (`=1.4.1`).
  - D: `platform/game-script/examples/key_and_door/make_models.py:259` — standalone Python script manually packing GLB headers/chunks with `struct.pack("<4sII", b"glTF", 2, length)`.
- **How they differ:** `model-import` re-parses raw GLB chunk bytes in `gltf.rs:108-126` and builds JSON with `serde_json` even though `scene` already parses the same file into `GlbDocument` (`gltf.rs:103`); `render` uses the external `gltf` crate; `make_models.py` duplicates GLB binary framing in Python for example assets.
- **Pros/cons:** B (`core/scene/src/gltf.rs`) is already owned, uses `foundation::json`, and enforces bounds; A duplicates GLB chunk framing and pulls in `serde_json`; C is scheduled for removal (R14).
- **Recommended winner and why:** Standardize glTF/GLB reading and writing in `core/scene/src/gltf.rs` (add a `foundation::json`-based GLB writer/chunk splitter shared with `model-import`), remove C (`gltf` crate) per R14, and keep `make_models.py` only as an offline fixture generator or replace with a small Rust example using the shared GLB writer.
- **Migration effort:** M — add shared GLB framing/writing helpers over `foundation::json` and migrate `model-import/src/{glb,gltf}.rs`.
- **Risk:** medium — preserve exact glTF 2.0 4-byte chunk padding (spaces `0x20` for JSON, zeroes `0x00` for BIN) and morph/skin accessor compatibility (`model-import/tests/convert.rs`).
- **Crosses slice boundaries:** yes (`core/scene`, `domains/render/render`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN R14 (`gltf`, remove P1, track K2/X1) and R43 (`serde_json`, replace-in-house P2).

### D23: Duplicate embedded Inter TTF fonts and split UI / glyph-atlas stacks (`game-ui` vs `platform/ui` & `platform/text`)
- **Job:** Bundle the Inter font family, rasterize glyphs into an atlas, and lay out/render UI screens.
- **Implementations:**
  - A: `platform/game-ui/src/fonts.rs:13-14,21,174,415` — embeds `Inter-Regular.ttf` and `Inter-SemiBold.ttf` via cross-crate relative paths `include_bytes!("../../text/assets/fonts/...")`, implements a custom `Fonts` + `Atlas` glyph packer calling `text::raster::rasterize_coverage`, and uses `taffy` for HUD flexbox/grid layout.
  - B (cross-slice): `platform/ui/src/fonts.rs:21` & `platform/ui/assets/fonts/` — commits a **byte-for-byte duplicate copy** of `Inter-Regular.ttf` (SHA-256 `40d692fc...`) and `Inter-SemiBold.ttf` (SHA-256 `78a843fa...`) identical to `platform/text/assets/fonts/`, and renders Studio UI via `egui`/`egui-wgpu` + `ttf-parser` without using `platform/text`.
  - C (cross-slice): `platform/text/src/font.rs:415` & `platform/text/src/draw.rs:291` — canonical font assets (`platform/text/assets/fonts/`) and text shaping/rasterization engine.
- **How they differ:** Two identical pairs of TTF files are checked into Git and embedded separately; `game-ui` reaches outside its own crate directory (`../../text/assets/...`) instead of importing font byte constants exported by `platform/text`; and Studio UI (`platform/ui` on `egui`) vs in-game HUD UI (`platform/game-ui` on `taffy` + `platform/text`) are completely separate UI/font/input stacks.
- **Pros/cons:** Keeping `game-ui` (lightweight in-game HUD/menus with localization and zero egui dependency) separate from `studio-ui` (desktop editor docking/accessibility on egui) is justified for v1 (REPLACEMENT-PLAN R09–R11). However, duplicating TTF binaries in Git and using fragile `../../text/...` `include_bytes!` paths has no benefit.
- **Recommended winner and why:** Keep `game-ui` and `studio-ui` separate for v1, but consolidate all Inter TTF assets into `platform/text` as exported `pub const` byte slices (`text::fonts::INTER_REGULAR`, `INTER_SEMIBOLD`, `INTER_MEDIUM`), delete the duplicate TTFs in `platform/ui/assets/fonts/`, and remove the relative `../../text/...` `include_bytes!` from `game-ui/src/fonts.rs`.
- **Migration effort:** S — export font constants from `platform/text`, update `game-ui/src/fonts.rs` and `platform/ui/src/fonts.rs`, delete duplicate TTF copies.
- **Risk:** low — byte-identical TTF files (`sha256sum` verified).
- **Crosses slice boundaries:** yes (`platform/text`, `platform/ui`).
- **Replacement-plan overlap:** REPLACEMENT-PLAN A03 (`Inter`, keep-for-now), R09–R11 (`egui*`, replace-in-house P3), R45 (`taffy`, replace-in-house P2).

### D24: Runtime SIMD dispatch and 8-wide vectorization (`bodies/src/simd.rs` vs `vfx/src/wide.rs` vs raw AVX2/FMA intrinsics)
- **Job:** Vectorize hot loops across 8 `f32` lanes with runtime CPU feature detection (`is_x86_feature_detected!`) and portable scalar fallback.
- **Implementations:**
  - A: `platform/bodies/src/simd.rs:1-90,470,804` — generic `Wide` trait + `Wide3<W>` + `on_widest!` macro dispatching AVX2 / SSE2 / scalar, strictly forbidding FMA and approximate reciprocals so all CPUs produce bit-identical results.
  - B: `platform/vfx/src/wide.rs:28-40` — manual `is_x86_feature_detected!("avx2")` + `#[target_feature(enable = "avx2")]` wrapper over auto-vectorized `[f32; 8]` arrays (also forbidding FMA for determinism).
  - C: Hand-written `std::arch::x86_64` intrinsics with ad-hoc `is_x86_feature_detected!` checks scattered across `platform/audio-device/src/fir_design.rs:391,522` (AVX2), `platform/mediaio/src/clean_sums.rs:209` & `clean_net.rs:389` (AVX2), and `platform/game-audio/src/{resampler.rs:217,1032, convolver.rs:1412,1502, hrtf.rs:901,1351}` (AVX2+FMA).
- **How they differ:** Three different idioms (trait+macro generic kernel, `#[target_feature]` auto-vectorization, and raw intrinsics) with inconsistent FMA policies (deterministic no-FMA in `bodies`/`vfx`/`fir_design`/`clean_net` vs FMA-enabled in `game-audio`) and inconsistent x86-only `#[cfg]` boilerplate (none except scalar fallback handles ARM64 NEON).
- **Pros/cons:** A: write-once generic kernel, guaranteed cross-CPU bit-exactness, clean AVX2+SSE2+scalar dispatch; adds trait boilerplate. B: concise and safe, relies on LLVM auto-vectorization. C: peak throughput for specialized audio DSP (FMA dot products), high `unsafe` surface and duplicated detection logic.
- **Recommended winner and why:** Promote `platform/bodies/src/simd.rs`'s deterministic `Wide` + `on_widest!` abstraction into `core/foundation` (or `core/numerics`) for deterministic 8-wide workloads (`bodies`, `vfx`, `clean_net`, `fir_design`), while keeping opt-in FMA audio intrinsics (`game-audio`) clearly marked as non-bit-identical RT DSP kernels behind a shared CPU-capability probe.
- **Migration effort:** L — extracting `Wide` is M; migrating `vfx`, `clean_net`, and audio kernels incrementally is L.
- **Risk:** medium — SIMD changes require verifying both performance regressions and cross-CPU bit-determinism tests.
- **Crosses slice boundaries:** yes (`core/foundation`, and SIMD in `domains/*`).
- **Replacement-plan overlap:** none.

### D25: Error-handling conventions across the 15 platform-runtime crates (per-module enums vs crate `Error` vs `Result<_, String>`)
- **Job:** Represent and propagate recoverable errors across crate boundaries.
- **Implementations:**
  - A (many per-module error enums implementing `Display + Error`): `platform/mediaio` (18 enums: `PngError`, `JpegError`, `ExrError`, `WavError`, `YuvError`, `H264Error`, `FfmpegError`, `FfmpegCliError`, `CodecError`, `ContainerError`, `PlayError`, `DenoiseError`, `EnhanceError`, `UpscaleError`, `TiledError`, `HdrError`, `PsnrError`, `VisualEvalError`), `platform/audio-device` (10 enums: `ConfigError`, `BackendError`, `ConvertError`, `BiquadError`, `FirError`, `LevelError`, `LatencyError`, `ChannelMapError`, `DcBlockerError`, `RunError`), `platform/destruction-kit` (6 enums: `LoadError`, `HullError`, `FractureError`, `SupportGraphError`, `MassError`, `MeshError`).
  - B (single/primary crate `Error` enum): `platform/game-audio/src/error.rs:7` (`AudioError` + `EventParseError`), `platform/game-physics/src/types.rs:610` (`Error`), `platform/bodies/src/world.rs:164` (`Error` + `ShapeError`, `JointError`), `platform/navigation/src/types.rs:216` (`Error` + `PathError`).
  - C (untyped `Result<_, String>`): `platform/game-script`, `platform/game-ui`, `platform/minds`, `platform/vfx`, `platform/decals`, `platform/model-import`, `platform/script-check`.
  - **In-crate inconsistency:** Several typed-error crates also return raw `Result<_, String>` on major public APIs: `platform/audio-device/src/backend.rs:224-235` (`enumerate`, `open_playback`, `open_capture`, `enumerate_devices` return `String` even though `pub enum BackendError` exists at line 24 of the same file!), `platform/mediaio/src/clean_net.rs:60,123,223`, `platform/navigation/src/survey.rs:153`, and `platform/game-net/src/key.rs:83-110` (while `game-net/src/endpoint.rs:131,153` defines `SendError` and `ConnectError(pub String)`).
- **How they differ:** Callers composing multiple platform crates (e.g., `domains/game/game-runtime`, `host/studio`) must bridge `String`, `Error`, and dozens of module-specific error enums with manual `.map_err(|e| e.to_string())`, losing structured error categories (e.g., `LimitsExceeded` vs `MissingLibrary` vs `Io` vs `InvalidInput`).
- **Pros/cons:** A: very precise per-subsystem matching, high API surface. B: ergonomic single crate `Error` enum with structured variants (`Io`, `LimitsExceeded`, `Invalid`, etc.). C: minimal boilerplate, but impossible to match programmatically without brittle string-substring assertions (as seen in `window-input` / `audio-device` SDL3 loader tests).
- **Recommended winner and why:** Standardize on **B** (one crate-level `Error` enum with clear structured variants, plus focused sub-errors only where callers genuinely match per-operation like `SendError`), and first eliminate the in-crate splits (`audio-device/src/backend.rs` using `BackendError`, `mediaio/src/clean_net.rs` using `DenoiseError`).
- **Migration effort:** M — fixing in-crate splits is S; migrating the 7 `Result<_, String>` crates to typed crate `Error` enums is M.
- **Risk:** low — compile-time checked API refactors; update downstream `.map_err` call sites.
- **Crosses slice boundaries:** yes (same 3-way split appears across `core/*`, `platform/*`, and `domains/*`).
- **Replacement-plan overlap:** none.

### D26: Micro-benchmark timing harnesses (`core/foundation/src/bench.rs` unused across 15+ ad-hoc `Instant::now()` benchmarks)
- **Job:** Run warmed-up, black-boxed micro-benchmarks and report median / p95 / p99 timings and throughput across crates.
- **Implementations:**
  - A (cross-slice): `core/foundation/src/bench.rs:5-19` — `pub fn measure` and `pub fn speedup_ratio` using `std::hint::black_box`. Used by **zero** benchmarks in this slice.
  - B: 15+ independent hand-rolled `Instant::now()` timing loops across the slice: `platform/audio-device/examples/bench_audio_device.rs:43`, `platform/game-audio/examples/bench_{128_voices,128_headphones,convolver,decode_stream}.rs`, `platform/mediaio/examples/enhance_bench.rs:173`, `platform/bodies/examples/{add,collide,hull,joint,search,solver,surface}_bench.rs`, `platform/game-physics/examples/{character,ground,parity}_bench.rs`, `platform/navigation/examples/nav_bench.rs:138`, `platform/game-script/examples/script_bench.rs:183`, `platform/game-ui/examples/ui_bench.rs:75`, `platform/vfx/examples/vfx_bench.rs:44`, `platform/destruction-kit/examples/{break,scene}_bench.rs`. Also `platform/mediaio/src/play.rs:40` defines `nearest_rank_ns` for p95/p99 calculation.
- **How they differ:** `foundation::bench::measure` is too bare (no warmup, no per-iteration percentiles/median, no output formatting), so every crate reimplements warmup iterations, sorting, median/p95/p99 math, and `black_box` (some omit `black_box` altogether) with incompatible output formats.
- **Pros/cons:** A: centralized, prevents dead-code elimination via `black_box`, but lacks percentile/warmup features. B: tailored to each benchmark's needs, but inconsistent statistics and boilerplate across ~20 files.
- **Recommended winner and why:** Extend `core/foundation/src/bench.rs` with warmup + sample collection + nearest-rank percentile helpers (median, p95, p99, unifying `mediaio/src/play.rs:40`), and adopt it in new and updated crate benchmarks.
- **Migration effort:** S — expand `foundation/src/bench.rs` and gradually migrate benchmark examples.
- **Risk:** low — examples/benches only; no production runtime impact.
- **Crosses slice boundaries:** yes (`core/foundation` and benchmark examples in other slices).
- **Replacement-plan overlap:** none.

## Notes
- **Intentional / domain-appropriate separations verified (not counted as defects):**
  - `platform/game-script/src/headless.rs` and `headless/nav.rs`: intentionally implement a minimal AABB/open-floor mock game host so script tests run without physics/navmesh/audio hardware.
  - `platform/game-script/src/space.rs` (`place`/`unplace`): intentionally computes shear-free parent-child transform composition (different semantics from `foundation::transform::Transform::try_compose`).
  - `platform/vfx/src/random.rs` (PCG-3D): intentionally distinct from `foundation::rng` so CPU particle random streams match GPU shaders bit-for-bit.
  - `platform/game-net/src/bits.rs` (`BitWriter`/`BitReader`): bit-level wire packing for UDP/QUIC packets, distinct from byte-aligned binary file formats (`D14`).
  - Dedicated OS threads (`std::thread::Builder`) in `platform/script-check/src/{once,service}.rs` (128 MiB stack for deep Luau AST recursion) and `platform/game-audio/src/{stream,output}.rs` (long-lived disk streamer and RT callback worker) are legitimately distinct from `threads::Pool` data-parallelism; only `platform/mediaio/src/h264.rs`'s per-call subprocess pipe threads (`D10`) are avoidable duplication.
- **Small / borderline duplicates noticed for completeness (not elevated to main findings):**
  - `platform/vfx/src/ready.rs` and `platform/decals/src/ready.rs` duplicate the `ReadyMade` struct + `ready!` macro + `bring()` extraction pattern over `foundation::free_file::write_beside` (while `platform/game-ui/src/ready.rs` uses a different `&[(&str, &str)]` tuple pattern).
  - `platform/vfx/examples/make_pictures.py:25-33` and `platform/decals/examples/make_pictures.py:21-31` copy-paste the same `numpy` FFT band-pass `noise()` helper (separate from `platform/mediaio/scripts/gen_png_golden.py`, which is intentionally stdlib-only).
- **Cross-slice areas recommended for other slice audits:**
  - **Physics & spatial geometry overlap (`domains/physics/*`, `core/mesh-kernel`, `core/foundation`):** GJK/EPA convex distance & penetration is implemented independently in `platform/bodies/src/distance.rs`, `core/mesh-kernel/src/convex.rs`, and `domains/physics/rigid-body/src/{gjk,epa}.rs`; similarly, static/dynamic BVHs exist across `core/foundation/src/bvh.rs` (2-wide), `core/mesh-kernel/src/tree.rs` (4-wide watertight `f64`), `platform/bodies/src/surface/mesh.rs` (8-wide byte-quantized + edge adjacency), `platform/bodies/src/tree.rs` (dynamic broadphase BVH), and `domains/physics/rigid-body/src/broadphase.rs` (SAP).
  - **Audio DSP overlap (`domains/audio/audio-dsp`, `domains/audio/daw`):** Re-check overlap between `platform/audio-device`, `platform/game-audio`, and `domains/audio/*` for filters (`D06`), metering/dB (`D04`), and PCM format handling.
  - **Stale doc noted during audit:** `platform/mediaio/docs/DEPENDENCIES.md` still references GPL Gyan.dev `ffmpeg` / `PATH` (already flagged as P0 in `REPLACEMENT-PLAN.md`).
