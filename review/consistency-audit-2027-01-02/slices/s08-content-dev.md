# Slice s08-content-dev: Forge domains: audio, image, media, model, dev tools
Audited commit: forge b72d6b27 / broadsword main. Audited all 15 crates (~184.4k lines of Rust across `src/`, `tests/`, `examples/`, plus docs and scripts) in `domains/audio/` (`audio-dsp`, `daw`), `domains/dev/` (`code-editor`, `debugger-profiler`, `semantic-index`), `domains/image/` (`brush-engine`, `raster`, `texture-author`), `domains/media/` (`compositor`, `motion-graphics`, `nle`), and `domains/model/` (`character-assets`, `procedural-geometry`, `rigging-tools`, `sculpting`), cross-referencing lower-layer implementations in `core/` and `platform/`. Number of duplications found: 33.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---|---|---|---|---|---|
| D01 | Flat-TOML crate config loaders (`broadsword.toml`) | 4 families / 10 impls | `core/foundation::flat_toml` | M | low | yes | high |
| D02 | ITU-R BS.1770-4 / EBU R128 loudness metering & K-weight biquads | 3 | Shared BS.1770-4 meter in `platform/mediaio` (or `platform/audio-*`) | M | med | yes | high |
| D03 | Content-Length JSON-RPC wire framing (LSP / DAP) | 3 | Hardened incremental codec from `code-editor/src/lsp.rs` in `core/foundation` | S | low | yes | high |
| D04 | JSON AST, parsing, and compact serialization | 3 | `core/foundation::json` directly | M | low | yes | high |
| D05 | Replaceable tree-sitter syntax facades & language enums | 2 | Single shared facade in `domains/dev/` | M | med | no | high |
| D06 | Folded-stack profile parsing & accumulation (`debugger-profiler`) | 2 | `debugger-profiler/src/flame_fold.rs` (`FoldedProfile`) | S | low | no | high |
| D07 | Byte-offset <-> line/column (UTF-8 / UTF-16) mapping | 3 | `LineIndex` for `&str` + `TextBuffer` for mutable ropes, shared coord types | S | low | no | med |
| D08 | Multi-file workspace rename, disk commit & lexical vs CST indexers | 3 rename / 2 index | `workspace_edit` transactional commit + `rust_workspace` CST/RA rename | M | med | no | high |
| D09 | Parallel worker execution (`semantic-index/src/threads.rs` vs `core/threads`) | 2 | `core/threads` (`Pool::shared` / `Pool::beside`) | S | low | yes | high |
| D10 | Child process spawning, stdio readers & process-tree containment | 2 | `code-editor/src/supervisor.rs` promoted to `core/foundation` | M | med | yes | high |
| D11 | PNG encoding & decoding (`png` crate in `texture-author` vs `mediaio`) | 2 | `platform/mediaio::png` (extended with sRGB/gAMA metadata) | S | low | yes | high |
| D12 | sRGB <-> Linear transfer functions & Rec.709 luminance | 4+ | `platform/color::linear` | S | low | yes | high |
| D13 | CCT estimation & Chromatic Adaptation (`compositor` vs `platform/color`) | 2 | `platform/color::{cct_estimate, chromatic_adaptation}` | S | low | yes | high |
| D14 | 3D LUT `.cube` parsing & trilinear/tetrahedral interpolation | 3 | Unified `Lut3D` in `platform/color` | M | med | yes | high |
| D15 | Chroma keying inside `compositor` (`keyer.rs` vs `matte.rs`) | 2 | `compositor/src/matte.rs` (`ColorDiffKeyParams`, HDR-preserving) | S | low | no | med |
| D16 | Separable Gaussian blur & grayscale morphology | 2 blur / 2 morph | Single `gaussian_kernel_1d` in `compositor`; shared `f32` morphology | S | low | no | med |
| D17 | Otsu thresholding & 8-bit histogram construction inside `raster` | 2 | `otsu_threshold::otsu` + `histogram::Histogram` | S | low | no | med |
| D18 | Porter-Duff & Photoshop blend modes across image & media domains | 5 | Shared float blend math in `platform/color` (keep `brush-engine` RGBA8 separate) | M | med | yes | high |
| D19 | Sparse tiled 2D canvases (`brush-engine` vs `raster`) | 2 | Keep both on purpose, unify tile-grid / dirty-rect vocabulary | M | low | no | low |
| D20 | Audio automation curves & MIDI note types (`audio-dsp` vs `daw`) | 2 each | Canonical types in `domains/audio/audio-dsp` | M | med | no | high |
| D21 | Audio clip fade curves & multi-track mixing (`daw` vs `nle`) | 2 | Shared fade-curve & gain math in `platform/mediaio` or `platform/timeline` | S | low | yes | med |
| D22 | SMPTE RP 12M Timecode (`nle` vs `platform/timeline`) | 2 | `platform/timeline::timecode` | S | low | yes | high |
| D23 | Cubic Bezier easing, damped spring solver & keyframe tracks | 2 each | `platform/animation-core` (easing/spring) + `platform/timeline` (curves) | M | low | yes | high |
| D24 | Three parallel NLE preview / frame-cache engines (`nle`) | 3 | `nle/src/cache.rs` (`FrameCache` / `StreamingPreview`) generalized for linear | L | med | no | high |
| D25 | 3D mesh types, Catmull-Clark subdivision, smoothing & vertex welding | 4 mesh / 3 subdiv / 2 smooth+weld | `core/mesh-kernel/src/subdiv.rs` + `sculpt` smooth/weld; explicit layout adapters | L | med | yes | high |
| D26 | Closest-point-on-triangle & ray-triangle intersection | 4 | `core/foundation::intersect` (`dclosest_point_triangle_with_feature`, `dray_triangle`) | S | low | yes | high |
| D27 | Skeleton, Dual-Quaternion Skinning & IK (`rigging-tools` vs `animation-core`) | 2 each | `platform/animation-core` (absorbing `fabrik` & joint limits) | L | med | yes | high |
| D28 | Symlink/reparse-point path validation & atomic sibling-temp staging | 5 path / 8 atomic | Shared `AtomicFile` + `open_regular_no_follow` in `core/foundation` | M | med | yes | high |
| D29 | Node-graph DAG engines & bidirectional bridge (`compositor` + others) | 4 | `platform/nodegraph` for editor/compositor/proc-geom (keep `audio-dsp` graph) | L | high | yes | med |
| D30 | Undo/redo history stacks (`sculpting` ×2, `texture-author`, `nle`, `code-editor`) | 6 | `core/foundation::undo` (or keep delta-specific engines on a shared bounded ring) | M | med | yes | med |
| D31 | Project / asset document text serialization (`reflect::text` vs bespoke) | 6 | `core/reflect::text` for structured project/asset metadata | M | med | yes | med |
| D32 | Hand-rolled `Cargo.toml` dependency-guard test harnesses (`tests/structure.rs`) | 4 in slice (12 total) | One shared workspace check (or helper crate / `broadsword` CLI check) | S | low | yes | med |
| D33 | Error-handling styles (micro-enums vs crate-wide enum vs `Result<T, String>`) | 3 styles (70+ enums) | One crate-level typed `Error` enum per crate (retire `Result<T, String>`) | L | med | yes | med |

## Findings

### D01: Flat-TOML crate config loaders (`broadsword.toml`)
- **Job:** Parsing bounded flat `key = value` TOML configuration files (`broadsword.toml`) for crate limits and harness parameters.
- **Implementations:**
  - A (6 copy-pasted naive parsers): `domains/audio/daw/src/config.rs:47`, `domains/image/texture-author/src/config.rs:58`, `domains/media/compositor/src/config.rs:50`, `domains/media/motion-graphics/src/config.rs:50`, `domains/media/nle/src/config.rs:55`, `domains/model/rigging-tools/src/config.rs:57` — identical `split_once('=')` loops with `HARD_CAP = 1_048_576`.
  - B (2 stricter narrow-TOML parsers): `domains/model/procedural-geometry/src/config.rs:280` and `domains/model/sculpting/src/config.rs:226` — `HARD_CAP = 256 * 1024`, rejects bare CR, duplicate keys, unknown keys, and bundles `validate_rel_path` + `write_scratch_artifact`.
  - C (`code-editor` TOML + env parser): `domains/dev/code-editor/src/config.rs:145,197,436` — `from_toml_str_strict` / `parse_toml_inner` / `parse_toml_string`.
  - D (canonical lower layer): `core/foundation/src/flat_toml.rs:1` (`foundation::flat_toml::parse`) and `core/foundation/src/native.rs:544` (`foundation::native::parse_flat_toml`).
- **How they differ:** Family A silently overwrites duplicate keys, silently ignores unknown keys, mishandles inline `#` comments inside or after values, and fails to unescape strings. Family B catches bare CR, duplicates, and unknown keys, but uses a different hard cap (256 KiB vs 1 MiB) and hand-parses strings without escapes. Family C supports strict vs lenient modes plus env overrides. `foundation::flat_toml` enforces strict flat-TOML grammar with 1-based line numbers, configurable `max_bytes`, `SectionPolicy`, duplicate detection, and proper string/number/array parsing.
- **Pros/cons:** A: tiny, but buggy on duplicates/unknown keys/inline comments and copy-pasted 6 times. B: stricter, still duplicated twice and incompatible with `foundation::flat_toml`. C: featureful, bespoke to `code-editor`. D: already maintained in `core/foundation`, tested, and used by `domains/game/*`.
- **Recommended winner and why:** `core/foundation::flat_toml::parse` (with `SectionPolicy::Only(&[])`). Every crate keeps only its own strongly-typed config struct and field-range checks, eliminating ~1,200 lines of divergent hand-rolled TOML parsing and closing silent duplicate/unknown-key bugs in Family A.
- **Migration effort:** M — replace the parser body in all 9 `config.rs` files (and add `foundation` dep to `procedural-geometry` and `sculpting` or keep `procedural-geometry` std-only if required).
- **Risk:** low — config tests in every crate already cover valid `broadsword.toml` and malformed lines; error enum mappings remain local.
- **Crosses slice boundaries:** yes — canonical parser lives in `core/foundation`; `domains/physics/rigid-body/src/settings.rs:318` also duplicates it while `domains/game/*` uses `foundation::flat_toml`.
- **Replacement-plan overlap:** none.

### D02: ITU-R BS.1770-4 / EBU R128 loudness metering & K-weighting biquads
- **Job:** Measuring BS.1770-4 / EBU R128 momentary (400 ms), short-term (3 s), and dual-gated integrated loudness (-70 LKFS / -10 LU), EBU Tech 3342 LRA (-70 / -20 LU, P95-P10), and 4× oversampled true-peak, plus evaluating 2nd-order IIR biquads.
- **Implementations:**
  - A: `domains/audio/daw/src/metering.rs:76-850` — `BiquadCoefficients`, `BiquadState`, `KWeightFilter`, `TruePeakDetector` (BS.1770-4 Annex 2 48-tap FIR), offline stereo-only `measure_stereo`, `measure_pcm16`, `normalize_to_lufs`, `normalize_to_true_peak`, `MeterError`.
  - B: `domains/media/nle/src/loudness_meter.rs:175-560` — `BiquadCoeffs`, `BiquadState`, `k_weighting_coeffs`, streaming multi-channel `LoudnessMeter` (`ChannelRole`, `push_interleaved`, `report`), Blackman-windowed sinc 48-tap FIR true-peak, `LoudnessError`.
  - C (biquad sub-duplication): `domains/audio/audio-dsp/src/effect.rs:131,264` (`BiquadCoeffs` + scalar/SSE2 `run_biquad`, reused by `audio-dsp/src/filters.rs:21`), ignored by `daw/src/metering.rs` even though `daw` depends on `audio-dsp`.
- **How they differ:** `daw` is offline stereo-only (`&[[f64; 2]]`), hardcodes the verbatim 48 kHz BS.1770-4 table and Annex 2 polyphase FIR coefficients, and provides LUFS/true-peak normalizers. `nle` is streaming (`push_interleaved(&[f32])`), supports arbitrary channel layouts via `ChannelRole` weights (including LFE=0, surround=+1.5 dB), derives 48 kHz via bilinear transform, and uses a Blackman-windowed sinc FIR that will report slightly different dBTP values than `daw`'s Annex 2 FIR on identical audio.
- **Pros/cons:** A: normative BS.1770-4 Annex 2 true-peak and normalization helpers, but stereo-only and non-streaming. B: streaming and surround-capable, but non-Annex-2 FIR and lacks normalizers.
- **Recommended winner and why:** Unify into one shared loudness module in `platform/mediaio` (which both `domains/audio/daw` and `domains/media/nle` already depend on, respecting Forge's domain isolation rule). Combine `nle`'s streaming multi-channel `LoudnessMeter` API with `daw`'s normative BS.1770-4 Annex 2 true-peak filter and normalization helpers so DAW and NLE never disagree on broadcast loudness or dBTP.
- **Migration effort:** M — move unified meter to `platform/mediaio`, re-export or wrap in `daw::metering` and `nle::loudness_meter`, and align true-peak test tolerances in `nle`.
- **Risk:** medium — switching `nle` from Blackman-sinc to Annex 2 FIR changes true-peak values by small fractions of a dB on inter-sample peaks, requiring test review.
- **Crosses slice boundaries:** yes — recommended home is `platform/mediaio` (already a dependency of both `daw` and `nle`).
- **Replacement-plan overlap:** none.

### D03: Content-Length JSON-RPC wire framing (LSP / DAP)
- **Job:** Encoding and decoding `Content-Length: <N>\r\n\r\n<UTF-8 JSON>` protocol frames for language servers (LSP) and debug adapters (DAP).
- **Implementations:**
  - A: `domains/dev/code-editor/src/lsp.rs:98-185` — `encode_lsp_message` and incremental byte-push `LspWireDecoder` (rejects duplicate `Content-Length`, zero length, integer overflow, oversized headers, and oversized bodies).
  - B: `domains/dev/debugger-profiler/src/dap.rs:29-64` — `encode_dap_frame` and slice-based `decode_dap_frame` (silently accepts duplicate `Content-Length`, zero length, and unchecked body addition).
  - C: `domains/dev/debugger-profiler/src/dap.rs:156-222` — `read_dap_frame` / `read_dap_frame_limited` (`BufRead`-based framing with 8 KiB header cap and `MAX_DAP_FRAME_BYTES`, separate from `decode_dap_frame` in the same file).
- **How they differ:** A is incremental, non-blocking-friendly, and enforces strict RFC/LSP header validation (duplicate/zero/overflow rejection). B & C duplicate the same framing inside `dap.rs` with looser validation (B lacks size caps and duplicate-header checks; C duplicates header parsing for `BufRead`).
- **Pros/cons:** A: hardened against framing smuggling and tested thoroughly in `code-editor/tests/lsp.rs`. B/C: simpler `BufRead` interface for synchronous threads, but inconsistent security invariants and duplicated twice within `dap.rs`.
- **Recommended winner and why:** Standardize on A's strict `Content-Length` framing rules (`LspWireDecoder` / `encode_lsp_message`), extracted to a small shared wire-framing module in `core/foundation` (or a `domains/dev` helper) with a thin `BufRead` adapter on top so both LSP (`code-editor`, `semantic-index`) and DAP (`debugger-profiler`) share identical security bounds.
- **Migration effort:** S — extract framing codec (~150 lines) and back `dap.rs` (`encode_dap_frame`, `decode_dap_frame`, `read_dap_frame_limited`) with it.
- **Risk:** low — framing wire format is identical between LSP and DAP; only malformed-header edge cases become stricter.
- **Crosses slice boundaries:** yes — if promoted to `core/foundation`.
- **Replacement-plan overlap:** none.

### D04: JSON AST, parsing, and compact serialization
- **Job:** Representing, parsing, querying, and compact-serializing RFC-8259 JSON values.
- **Implementations:**
  - A (canonical lower layer): `core/foundation/src/json.rs:53,298,303` — `foundation::json::{JsonValue, JsonOptions, parse_json, parse_json_with_options, to_json_compact, to_json_pretty}` (used directly by `texture-author/src/export.rs:10`, `nle/src/preview/media.rs:3`, `nle/src/movie/mux.rs:5`).
  - B: `domains/dev/code-editor/src/json.rs:6-120` — defines a parallel `code_editor::JsonValue` enum (`Integer(i64)` instead of `Int(i64)`), delegates parsing to `foundation::json`, and deep-clones the entire tree via `From<FoundationJson>` / `to_foundation()` on every parse and encode (re-exported and used throughout `semantic-index`).
  - C: `domains/dev/debugger-profiler/src/dap.rs:67-154,227-268` — re-exports `foundation::json::JsonValue` for `parse_json`, yet ALSO maintains hand-rolled string-scanning `extract_json_string` / `extract_json_u64` in `parse_dap_request_json` AND a hand-rolled `write_dap_json` / `JsonValueDapExt::to_json_string` duplicating `foundation::json::to_json_compact`.
- **How they differ:** B adds unnecessary heap allocations and an incompatible enum variant name (`Integer` vs `Int`), preventing `code-editor`/`semantic-index` values from interoperating with `foundation::json`. C's `extract_json_string` uses `json.find("\"key\"")`, which can match keys inside string values or nested objects, and `write_dap_json` maps non-finite floats to `null` instead of delegating to `to_json_compact`.
- **Pros/cons:** A: single zero-copy AST across Forge, supports strict options (`JsonOptions::strict`). B: zero benefit now that `foundation::json` already supports `max_bytes`, `max_depth`, and `reject_duplicate_keys`. C: fragile ad-hoc string scanning in `parse_dap_request_json`.
- **Recommended winner and why:** `core/foundation::json` directly. Re-export `foundation::json::JsonValue` from `code-editor` (adding any convenience accessors to `foundation::json`), replace `parse_dap_request_json` with `parse_json`, and replace `write_dap_json` with `to_json_compact`.
- **Migration effort:** M — update `JsonValue::Integer` matches to `JsonValue::Int` in `code-editor` and `semantic-index`, and clean up `dap.rs`.
- **Risk:** low — compile-time checked enum rename; `parse_dap_request_json` gains correctness on nested/escaped strings.
- **Crosses slice boundaries:** yes — `core/foundation/src/json.rs`.
- **Replacement-plan overlap:** none.

### D05: Replaceable tree-sitter syntax facades & language enums
- **Job:** Isolating `tree-sitter` and `tree-sitter-{rust,python,json}` behind replaceable Broadsword-owned syntax tree/node/backend traits.
- **Implementations:**
  - A: `domains/dev/code-editor/src/syntax.rs:1-420` (`EditorSyntaxBackend`, `EditorSyntaxTree`, `EditorSyntaxCursor`, `EditorSyntaxNode`, `EditorSyntaxPoint`, `TreeSitterEditorBackend`) + `domains/dev/code-editor/src/cst.rs:14` (`SyntaxLanguage::{Rust, Python, Json}`).
  - B: `domains/dev/semantic-index/src/syntax.rs:1-400` (`SyntaxBackend`, `SyntaxTree`, `SyntaxNode`, `SyntaxSpan`, `TreeSitterBackend`) + `domains/dev/semantic-index/src/lexer.rs` (`Lang::{Rust, Ll, Python, Json}`).
- **How they differ:** Both crates directly depend on all 4 `tree-sitter*` crates in `Cargo.toml` even though `semantic-index` already depends on `code-editor`. A is cursor-oriented and supports incremental `Tree::edit` reparsing; B eagerly materializes owned `SyntaxTree`/`SyntaxNode` arenas with `SyntaxSpan` (byte + row/col bounds) and adds `Lang::Ll`.
- **Pros/cons:** A: supports incremental editing and zero-copy tree traversal via cursors. B: simpler immutable snapshot API for batch workspace indexing. Maintaining two independent `tree-sitter` wrappers doubles grammar-upgrade and backend-replacement work.
- **Recommended winner and why:** Unify the `tree-sitter` adapter into one shared syntax facade in `domains/dev/` (either inside `code-editor::syntax` or a small `domains/dev/syntax-facade` crate) exposing incremental cursor traversal plus a one-shot snapshot/materializer for `semantic-index`, so `tree-sitter*` is imported in exactly one crate.
- **Migration effort:** M — reconcile `SyntaxLanguage` / `Lang`, remove direct `tree-sitter*` deps from `semantic-index/Cargo.toml`, and adapt `semantic-index/src/cst_index.rs` + `tests/syntax_facade.rs`.
- **Risk:** medium — both crates have extensive custom-backend facade tests (`code-editor/tests/syntax_facade.rs`, `semantic-index/tests/syntax_facade.rs`) that will need signature alignment.
- **Crosses slice boundaries:** no — both crates are in `domains/dev/`.
- **Replacement-plan overlap:** REPLACEMENT-PLAN rows **R47–R50** (`tree-sitter`, `tree-sitter-json`, `tree-sitter-python`, `tree-sitter-rust`; `keep-for-now`, P3). Consolidating the facade halves the integration surface if/when R47–R50 are updated or replaced.

### D06: Folded-stack profile parsing & accumulation inside `debugger-profiler`
- **Job:** Parsing, merging, validating, summarizing (self/inclusive counts), and serializing Brendan Gregg folded-stack (`a;b;c 42`) profile text.
- **Implementations:**
  - A: `domains/dev/debugger-profiler/src/profiler.rs:36-150` — `StackProfiler` storing `BTreeMap<String, u64>`, with `record_sample`, `from_folded_text`, `merge_folded_text`, `to_folded_text`, returning `Result<_, String>`, skipping `#` comment lines, and rejecting count `0`.
  - B: `domains/dev/debugger-profiler/src/flame_fold.rs:60-260` — `FoldedProfile` storing `BTreeMap<Vec<String>, u64>`, with `parse_folded`, `to_folded`, `add`, `merge`, `filter_prefix`, returning typed `Result<_, FoldError>` with 1-based line numbers, validating `;`/newline/whitespace in frame names, and accepting count `0` (as no-op).
- **How they differ:** Both live in the same crate (`debugger-profiler`) and neither calls the other. A stores pre-joined `";"` strings (so frame names containing `;` silently corrupt stacks in `record_sample`) and uses untyped `String` errors; B stores `Vec<String>` frames with strict round-trip validation and checked `u64` overflow guarantees across `total()`, self, and inclusive counts, while A adds SVG flamegraph/speedscope/Chrome-trace export (`profiler/formats.rs`) and profile diffing.
- **Pros/cons:** A: already wired to SVG/speedscope/diff formats, but weaker validation and untyped errors. B: cleaner invariant-preserving data model and typed `FoldError`, but disconnected from `StackProfiler`.
- **Recommended winner and why:** `flame_fold::FoldedProfile` as the canonical folded-stack store and parser, backing `StackProfiler` internally (with explicit policy options if `#` comments or zero-weight rejection are required by `profiler.rs` tests).
- **Migration effort:** S — replace `StackProfiler.folded` with `FoldedProfile` inside `debugger-profiler` and delegate `from_folded_text`/`merge_folded_text`/`to_folded_text`.
- **Risk:** low — self-contained within one crate with strong unit tests (`tests/flame_fold.rs`, `tests/profile_formats.rs`).
- **Crosses slice boundaries:** no — intra-crate (`domains/dev/debugger-profiler`).
- **Replacement-plan overlap:** none.

### D07: Byte-offset <-> line/column (UTF-8 / UTF-16) coordinate mapping
- **Job:** Converting between UTF-8 byte offsets and 0-based `(line, column)` coordinates under UTF-8, UTF-16 (LSP), or UTF-32 column encodings.
- **Implementations:**
  - A: `domains/dev/code-editor/src/buffer.rs:576,790` (`TextBuffer::utf16_to_byte`, `line_col_to_byte`) + `domains/dev/code-editor/src/session.rs:96,118` (`buffer_pos_to_lsp`, `lsp_pos_to_buffer`, `PositionEncoding::{Utf8, Utf16}`).
  - B: `domains/dev/semantic-index/src/line_index.rs:1-360` (`LineIndex`, `ColumnEncoding::{Utf8, Utf16, Utf32}`, `LineCol`, `MultibyteTable`, `LineIndexError`).
  - C: `domains/dev/semantic-index/src/syntax.rs:64` (`byte_to_row_col`: O(N) linear scan over `&src.as_bytes()[..offset]` called twice per `SyntaxSpan::from_bytes`).
- **How they differ:** A is embedded inside the B-tree rope (`TextBuffer`) for O(log N) live editing; B precomputes line starts + per-non-ASCII-line `MultibyteTable` for O(1)/O(log k) lookups over immutable `&str` with fail-closed surrogate-pair and CRLF-split checks; C does a naive linear scan that doesn't handle `\r` or UTF-16.
- **Pros/cons:** A: necessary for mutable rope buffers. B: clean, fast, fail-closed index for immutable files and supports UTF-32 too. C: slow O(N) duplicate inside the same crate that already owns B.
- **Recommended winner and why:** Keep A for mutable `TextBuffer` ropes and B (`LineIndex`) for immutable `&str` indexing, delete C (`syntax.rs::byte_to_row_col`) in favor of `LineIndex`, and unify the `PositionEncoding`/`ColumnEncoding` and `LspPosition`/`LineCol` types across `code-editor` and `semantic-index`.
- **Migration effort:** S — replace `byte_to_row_col` with `LineIndex` and alias/unify the encoding enum.
- **Risk:** low — coordinate semantics are well-tested in both crates.
- **Crosses slice boundaries:** no — both crates live in `domains/dev/`.
- **Replacement-plan overlap:** none.

### D08: Multi-file workspace rename, disk commit & lexical vs CST indexers
- **Job:** Indexing source symbols/call graphs and performing safe multi-file renames across a workspace.
- **Implementations:**
  - A (legacy heuristic rename): `domains/dev/semantic-index/src/refactor.rs:20` (`safe_rename`: in-memory `&[(&str, &str, Lang)]`, `RenameError`, explicitly doc-marked legacy).
  - B (workspace rename + disk staging): `domains/dev/semantic-index/src/rust_workspace/rename.rs:92,189,622` + `resolved_rename.rs` (`WorkspaceRename`, rust-analyzer verified `plan_rename` and `plan_rename_syntax_only`, disk staging `.rename-<pid>-<id>.tmp` + `.original` backup recovery, `PlanError`).
  - C (LSP `WorkspaceEdit` disk staging): `domains/dev/code-editor/src/workspace_edit.rs:65,400` (`parse_workspace_edit`, `apply_workspace_edit_to_disk`: multi-file validation, SHA-256 race check, sibling `create_new` temp files + rename + rollback on failure, `EditorError`).
  - D (dual indexers & dead-code detectors in `semantic-index`): `domains/dev/semantic-index/src/index.rs:91,291` (legacy brace-depth lexical indexer + name-based dead-code estimate) vs `domains/dev/semantic-index/src/cst_index.rs:13` + `rust_workspace/dead_code.rs`.
- **How they differ:** Both B (`semantic-index`) and C (`code-editor`) independently implement two-phase validate-all-then-stage-siblings-then-rename-with-rollback on disk, with subtly different conflict/TOCTOU handling (C uses SHA-256 + `TextBuffer`; B uses `sha256_bytes` + metadata version + `.original` backup files + `sync_all`). Meanwhile A and D retain legacy lexical implementations alongside the CST/rust-analyzer pipelines.
- **Pros/cons:** B: compiler/rust-analyzer verified and `sync_all`-durable. C: handles LSP `WorkspaceEdit` with document-version checks. A/D: retained only for legacy tests/benchmarks while adding maintenance surface.
- **Recommended winner and why:** Unify the two-phase disk commit engine between `code-editor/src/workspace_edit.rs` and `semantic-index/src/rust_workspace/rename.rs` into one shared transactional multi-file writer (combining B's `sync_all` + `.original` recovery with C's workspace-root confinement), and retire `refactor::safe_rename` and the legacy lexical baseline in `index.rs` once benchmarks no longer depend on them.
- **Migration effort:** M — extract shared transactional multi-file commit helper and migrate `rename.rs` + `workspace_edit.rs`.
- **Risk:** medium — rename transaction tests (`tests/rename_transaction.rs`, `tests/workspace_edit.rs`) test crash/symlink/hardlink failure injection in detail.
- **Crosses slice boundaries:** no — both crates are in `domains/dev/`.
- **Replacement-plan overlap:** none.

### D09: Parallel worker execution (`semantic-index/src/threads.rs` vs `core/threads`)
- **Job:** Running CPU-bound parallel map operations across worker threads while preserving deterministic output order.
- **Implementations:**
  - A: `domains/dev/semantic-index/src/threads.rs:15` — hand-rolled `in_order` using `std::thread::scope`, `std::thread::Builder::new().stack_size(8 << 20)`, `mpsc::sync_channel`, and `Arc<Mutex<Receiver>>`, querying `thread::available_parallelism()` directly.
  - B (canonical lower layer): `core/threads/src/lib.rs:1-30` (`Pool::shared`, `Pool::beside`, `for_frames`, `FORGE_THREADS`), already used by `domains/image/raster`, `domains/image/texture-author`, and `domains/media/compositor`.
- **How they differ:** A spawns fresh OS threads per call, ignores `FORGE_THREADS` and `threads::for_frames` CPU reservations (so indexing can oversubscribe frame threads when hosted inside Desktop Studio), and sets an explicit 8 MiB stack size for recursive CST walks. B manages persistent work-stealing Rayon pools with deterministic ordering (`Pool::shared` / `Pool::beside`).
- **Pros/cons:** A: guarantees 8 MiB worker stacks, but spawns threads repeatedly and bypasses global thread budgeting. B: centralizes thread budgets across the whole process, avoids thread-spawn overhead, and separates foreground (`shared`) from background (`beside`) work.
- **Recommended winner and why:** `core/threads` (`Pool::beside` for background workspace indexing), ensuring `core/threads` configures sufficient worker stack size (8 MiB) or bounding AST walk recursion so `semantic-index` respects `FORGE_THREADS` and host thread budgets.
- **Migration effort:** S — add `threads` path dependency to `semantic-index/Cargo.toml`, confirm worker stack size in `core/threads/src/pool.rs`, and delete `semantic-index/src/threads.rs`.
- **Risk:** low — `in_order` is `pub(crate)` with a single call pattern (`rust_workspace.rs`).
- **Crosses slice boundaries:** yes — `core/threads`.
- **Replacement-plan overlap:** none.

### D10: Child process spawning, stdio readers & process-tree containment
- **Job:** Spawning external dev-tool subprocesses (LSP servers, `lldb-dap`), reading framed stdout + bounded stderr on background threads, enforcing request timeouts, and tearing down child process trees cleanly.
- **Implementations:**
  - A: `domains/dev/code-editor/src/supervisor.rs:64-650` — `ChildSupervisor` with Win32 Job Objects (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), Unix process groups (`setsid`/`setpgid`) + Linux `PR_SET_PDEATHSIG`, bounded stdout/stderr reader threads, and deterministic teardown before thread join.
  - B: `domains/dev/debugger-profiler/src/lldb_dap.rs:440-540,1183,1387` — `LldbDapClient::spawn_configured` spawning `Command` directly, rolling its own `lldb-dap-stdout` and `lldb-dap-stderr` threads, bounded `sync_channel(8)`, and plain `child.kill()` on drop without process-group or Job Object containment.
- **How they differ:** A kills the entire process tree (child + grandchildren, including pipe-holding sub-processes) even if the host crashes; B only kills the immediate `lldb-dap` child, risking orphaned debuggee grandchildren on crash or timeout, and duplicates stdout/stderr pump threads and stderr buffering.
- **Pros/cons:** A: battle-tested OS containment on Windows and Linux (`tests/process_containment.rs`). B: simpler, but lacks tree containment and duplicates stdio-pump plumbing.
- **Recommended winner and why:** Extract `ChildSupervisor`'s OS process-tree containment and bounded stdio transport into `core/foundation` (or a shared `domains/dev` process-supervision crate) and run `LldbDapClient` on top of it.
- **Migration effort:** M — generalize `ChildSupervisor` to be protocol-agnostic (accepting a framing reader or raw framed bytes) and migrate `lldb_dap.rs`.
- **Risk:** medium — process-lifecycle and signal-handling interactions with `lldb-dap` (which itself spawns and signals debuggees) must be tested carefully on both Linux and Windows.
- **Crosses slice boundaries:** yes — if promoted to `core/foundation` (also useful for `mediaio/src/ffmpeg_cli.rs` and `semantic-index/src/analyzer_session.rs`).
- **Replacement-plan overlap:** none.

### D11: PNG encoding & decoding (`png` crate in `texture-author` vs `platform/mediaio`)
- **Job:** Encoding and decoding 8-bit RGBA PNG files with color-space metadata (`sRGB` / `gAMA`).
- **Implementations:**
  - A: `domains/image/texture-author/src/export.rs:51,83-90,248-262` — calls `mediaio::png::decode_png` on line 51, yet ALSO calls `png::Encoder` (lines 83-90, to emit `sRGB` / linear `gAMA = 1.0` chunks) and `png::Decoder` (lines 248-262, to inspect those chunks), keeping a direct `png.workspace = true` dependency in `domains/image/texture-author/Cargo.toml:10`.
  - B (canonical lower layer): `platform/mediaio/src/png.rs:99,147,193,323` (`encode_png`, `encode_png_raw`, `decode_png`, `decode_png_raw`, `export_rgba_png_bytes`), used exclusively by `domains/media/compositor/src/image.rs:613-624` and `domains/media/motion-graphics/tests/stream_title.rs:7`.
- **How they differ:** `mediaio::png` enforces `DecodeLimits` and centralizes PNG I/O behind Forge's platform layer, but does not yet expose optional `sRGB`/`gAMA` chunk writing or inspection, forcing `texture-author` to bypass `mediaio` for export/verification while still calling `mediaio` for decode.
- **Pros/cons:** A: supports `sRGB`/`gAMA` chunks, but leaks the third-party `png` crate into a domain crate. B: single platform choke point with memory/dimension limits, ready for the planned in-house PNG replacement.
- **Recommended winner and why:** `platform/mediaio::png`. Add optional `PngColorSpace` (`SrgbPerceptual` / `LinearGamma1`) encode/inspect support to `mediaio::png` and remove `png.workspace = true` from `texture-author/Cargo.toml`.
- **Migration effort:** S — ~40 lines in `platform/mediaio/src/png.rs` + swap 2 call sites in `texture-author/src/export.rs`.
- **Risk:** low — byte-identical PNG output can be verified directly against existing `texture-author` export tests.
- **Crosses slice boundaries:** yes — `platform/mediaio`.
- **Replacement-plan overlap:** REPLACEMENT-PLAN row **R27** (`png`, `replace-in-house`, P2, L — `texture-author` is one of only 4 direct normal-dep users of `png`; removing it unblocks R27).

### D12: sRGB <-> Linear transfer functions & Rec.709 luminance
- **Job:** Converting 8-bit/f32 sRGB <-> linear light per IEC 61966-2-1 and computing Rec.709 linear luminance `0.2126*R + 0.7152*G + 0.0722*B`.
- **Implementations:**
  - A (canonical lower layer): `platform/color/src/linear.rs:10-81` (`srgb_to_linear_f64`, `linear_to_srgb_f64`, `srgb_to_linear_f32`, `linear_to_srgb_f32`, LUT-accelerated exact `linear_to_srgb_u8`), used by `compositor/src/video_pipeline.rs:20`, `motion-graphics/src/{composite,motion_blur,title/render}.rs`, and `nle/src/{cache,movie,preview}.rs`.
  - B (3 duplicate copies inside `texture-author`):
    - `domains/image/texture-author/src/layers.rs:239` (`pub fn linear_to_srgb_u8(v: f32) -> u8` using per-pixel `f32::powf`),
    - `domains/image/texture-author/src/mipmap.rs:230,242` (`pub fn srgb_to_linear_f32`, `pub fn linear_to_srgb_f32`),
    - `domains/image/texture-author/src/character_maps.rs:114` (`fn srgb_u8_to_linear`).
  - C (scattered inline formulas & Rec.709 luma): `domains/media/compositor/src/{grade.rs:42, image.rs:313, matte.rs:19, scopes.rs:9, secondary.rs:8, tracker.rs:159, graph.rs:1330}`, `domains/image/texture-author/src/bc1_block.rs:14`, `domains/image/raster/src/histogram.rs:56` (integer approx), plus inline sRGB formulas in `motion-graphics/tests/stream_title.rs:124`, `motion-graphics/tests/keyframe_motion_blur.rs:106`, and `nle/tests/preview.rs:374`.
- **How they differ:** `color::linear` evaluates transfer math in `f64` and uses a precomputed exact monotone boundary LUT for `linear_to_srgb_u8` (faster and free of `f32::powf` rounding drift across libm implementations). `texture-author`'s three copies use raw `f32::powf` and clamp inputs before transfer.
- **Pros/cons:** A: fastest, bit-exact LUT, single source of truth. B: 3 copies in one crate, slower per-pixel `powf`, minor rounding divergence from `platform/color`.
- **Recommended winner and why:** `platform/color::linear`. Add `color` as a dependency of `texture-author` (replacing all three local sRGB copies), and expose a `rec709_luma` helper in `color::linear` so `compositor` and `texture-author` stop repeating `0.2126/0.7152/0.0722` across 8+ files.
- **Migration effort:** S — add `color` dep to `texture-author`, replace 3 functions, and replace repeated luma constants.
- **Risk:** low — 1-ULP differences at exact midpoint rounding boundaries are possible in `texture-author` tests and easy to verify.
- **Crosses slice boundaries:** yes — `platform/color`.
- **Replacement-plan overlap:** none.

### D13: CCT estimation & Chromatic Adaptation (`compositor` vs `platform/color`)
- **Job:** Mapping correlated color temperature (Kelvin, 1667–25000 K) and Duv tint to CIE 1931 `(x, y)` / CIE 1960 `(u, v)` chromaticities, and computing Bradford, CAT02, Von Kries, and XYZ-scaling chromatic adaptation matrices.
- **Implementations:**
  - A: `domains/media/compositor/src/white_balance.rs:1-250+` — Kim/Kang (2002) Planckian cubic spline (`PLANCKIAN_MIN_K = 1667.0`, `PLANCKIAN_MAX_K = 25_000.0`), CIE daylight locus, Duv tint, D65/D50/A constants, `SRGB_TO_XYZ_D65`, and Bradford / CAT02 / Von Kries / XYZ scaling (`WhiteBalanceError`).
  - B (canonical lower layer): `platform/color/src/cct_estimate.rs:1-60+` (`KANG_MIN_CCT = 1667.0`, `KANG_MAX_CCT = 25_000.0`, `cct_to_xy_kang`, `xy_to_cct_mccamy`, `xy_to_uv1960`, `duv`, `CctError`) + `platform/color/src/chromatic_adaptation.rs:1-60+` (XYZ Scaling, Von Kries, Bradford, CAT02).
- **How they differ:** `compositor` already depends on `platform/color`, yet re-implements the exact same Planckian spline, CIE chromaticity conversions, and all 4 chromatic adaptation matrices from scratch with its own error type (`WhiteBalanceError` vs `CctError`), while adding CIE daylight locus (4000–25000 K) and image-level white-balance application.
- **Pros/cons:** A: includes CIE daylight locus and `ImageRgba` integration, but duplicates ~500 lines of color science already in `platform/color`. B: shared across all domains (`render`, `compositor`, `nle`, `studio`).
- **Recommended winner and why:** `platform/color::{cct_estimate, chromatic_adaptation}`. Move the CIE daylight locus helper into `platform/color/src/cct_estimate.rs`, and make `compositor/src/white_balance.rs` a thin image-processing wrapper over `platform/color`.
- **Migration effort:** S — delegate spline & CAT matrix math in `white_balance.rs` to `color`.
- **Risk:** low — cone matrices and Kang polynomial constants are standard literature values; unit tests in `compositor` verify numerical parity.
- **Crosses slice boundaries:** yes — `platform/color`.
- **Replacement-plan overlap:** none.

### D14: 3D LUT `.cube` parsing & trilinear/tetrahedral interpolation
- **Job:** Parsing/serializing Adobe/Resolve `.cube` 3D LUT files and evaluating RGB triples via nearest, trilinear, or tetrahedral interpolation.
- **Implementations:**
  - A: `domains/media/compositor/src/lut3d.rs:20-200+` — standalone `Lut3d`, `Lut3d::parse_cube`, `to_cube_string`, `Interp::{Nearest, Trilinear, Tetrahedral}`, `NanPolicy`, `LutError`, lattice sizes `2..=256`.
  - B: `domains/media/compositor/src/grade.rs:134-260` — `Lut3DSource::{Cube(color::ocio::Lut3D), Baked(color::ocio_lut::BakedLut3D)}`, `Lut3DInterpolation::{Trilinear, Tetrahedral}`, plus a local `sample_cube_tetrahedral` (line 238) wired into `CompGraph` and `nodegraph_bridge`.
  - C (canonical lower layer): `platform/color/src/ocio.rs:51` (`Lut3D::parse_cube`, `sample_trilinear`, lattice size `2..=65`) and `platform/color/src/ocio_lut.rs:24` (`BakedLut3D`, `LutDomain::{Linear, Log2Shaper}`, `sample_trilinear`, `sample_tetrahedral`).
- **How they differ:** `compositor` ships TWO unrelated `.cube` LUT implementations side by side: `grade.rs` wraps `color::ocio::Lut3D` (which lacks tetrahedral interpolation, forcing `grade.rs` to bolt on `sample_cube_tetrahedral`), while `lut3d.rs` implements a second complete `.cube` parser/serializer/evaluator with stricter duplicate-keyword checks, `NanPolicy`, `Nearest` mode, and `size <= 256`, which is NOT even wired into `CompGraph`.
- **Pros/cons:** A: cleanest `.cube` parser/serializer, `NanPolicy`, and all 3 interpolation modes, but disconnected from `ColorPipeline` / `CompGraph`. B/C: integrated with OCIO, `BakedLut3D`, and `CompGraph`, but weaker `.cube` validation and missing tetrahedral on `color::ocio::Lut3D`.
- **Recommended winner and why:** Consolidate into `platform/color` by upgrading `color::ocio::Lut3D` with `lut3d.rs`'s strict `.cube` parser/serializer, `NanPolicy`, and tetrahedral/nearest sampling; then delete `compositor/src/lut3d.rs` (or re-export from `color`) and remove `grade.rs::sample_cube_tetrahedral`.
- **Migration effort:** M — merge `lut3d.rs` capabilities into `platform/color` and update `compositor/src/{grade.rs, lut3d.rs, lib.rs}`.
- **Risk:** medium — lattice size limits (`65` vs `256`) and strict `.cube` error variants need coordinated test updates across `color` and `compositor`.
- **Crosses slice boundaries:** yes — `platform/color`.
- **Replacement-plan overlap:** none.

### D15: Chroma keying inside `compositor` (`keyer.rs` vs `matte.rs`)
- **Job:** Extracting a green/blue-screen alpha matte and applying linear spill suppression to `ImageRgba`.
- **Implementations:**
  - A: `domains/media/compositor/src/keyer.rs:8-60` — `ChromaKeyParams`, `chroma_key_pixel`, `apply_chroma_key` (Euclidean RGB distance to arbitrary `screen_rgb`, green-only spill cap, clamps output RGB to `[0.0, 1.0]`, wired into `CompGraph` and `nodegraph_bridge`).
  - B: `domains/media/compositor/src/matte.rs:25-60,171-225` — `ScreenKind::{Green, Blue}`, `ColorDiffKeyParams`, `apply_color_diff_key` (color-difference keyer, supports green and blue screens, configurable `despill_balance`, preserves HDR RGB `> 1.0`, NOT wired into `CompGraph`).
- **How they differ:** A destroys HDR highlights by clamping RGB to `[0.0, 1.0]` and hardcodes green-channel despill even if `screen_rgb` is blue, whereas B obeys `compositor/docs/CONTRACT.md`'s HDR linear-light invariant and supports both green and blue screens.
- **Pros/cons:** A: already parallelized with `threads::Pool` and wired into `CompGraph`/`nodegraph_bridge`, but SDR-clamped and green-only. B: cleaner HDR color-difference model, but missing graph integration and parallel row execution.
- **Recommended winner and why:** Standardize on `matte.rs`'s HDR-preserving keying architecture (either unifying `ChromaKeyParams` as a mode alongside `ColorDiffKeyParams` without SDR clamping, or wiring `apply_color_diff_key` into `CompOp` and deprecating the SDR-clamping `keyer.rs`).
- **Migration effort:** S — wire `ColorDiffKeyParams` into `CompGraph`/`nodegraph_bridge` and fix or deprecate `keyer.rs`.
- **Risk:** low — intra-crate; existing `keyer.rs` callers/goldens can be preserved during transition.
- **Crosses slice boundaries:** no — intra-crate (`domains/media/compositor`).
- **Replacement-plan overlap:** none.

### D16: Separable Gaussian blur & grayscale morphology (`compositor` vs `raster`)
- **Job:** (1) Generating 1D normalized Gaussian kernels and running separable 2-pass blur; (2) Morphological erode/dilate on 2D `f32` planes.
- **Implementations:**
  - A (Gaussian blur): `domains/media/compositor/src/image.rs:418,596` (`apply_gaussian_blur` + `gaussian_kernel_1d`) vs `domains/media/compositor/src/matte.rs:500,515` (`gaussian_kernel_1d` + `gaussian_blur_alpha`).
  - B (Morphology): `domains/media/compositor/src/matte.rs:412-455` (`erode_matte`, `dilate_matte`, `choke_matte` using `VecDeque` 1D sliding min/max on `f32` alpha) vs `domains/image/raster/src/morphology.rs:345-440` (`erode`, `dilate`, `open`, `close`, `morphological_gradient`, `top_hat`, `black_hat` on `f32` buffers with structuring elements and border modes).
- **How they differ:** Inside `compositor`, `gaussian_kernel_1d` is literally duplicated between `image.rs:596` and `matte.rs:500`. For morphology, `matte.rs` implements a fast separable square erode/dilate specialized for alpha mattes, while `raster/src/morphology.rs` implements general structuring elements (box, cross, disk) and border policies on `&[f32]`.
- **Pros/cons:** `gaussian_kernel_1d`: pure copy-paste duplication within `compositor`. Morphology: `raster/src/morphology.rs` is far more complete, while `matte.rs` is locked to `compositor` because domains cannot import across domains (`domains/image` vs `domains/media`).
- **Recommended winner and why:** Immediately deduplicate `gaussian_kernel_1d` inside `compositor` (make `image::gaussian_kernel_1d` `pub(crate)`). For `f32` image filters/morphology, promote `raster/src/morphology.rs` (which is pure `std`) to a shared platform crate (e.g., `platform/picture-blocks`) so both `raster` and `compositor` share one tested filter kernel.
- **Migration effort:** S — trivial inside `compositor` for Gaussian kernel; M if promoting `morphology.rs` to `platform/`.
- **Risk:** low — pure deterministic `f32` math with extensive reference tests (`raster/tests/morphology.rs`, `compositor/tests/matte.rs`).
- **Crosses slice boundaries:** yes (for morphology promotion to `platform/`), no (for `gaussian_kernel_1d` inside `compositor`).
- **Replacement-plan overlap:** none.

### D17: Otsu thresholding & 8-bit histogram construction inside `raster`
- **Job:** Building a 256-bin 8-bit grayscale histogram and computing Otsu's optimal global threshold.
- **Implementations:**
  - A: `domains/image/raster/src/histogram.rs:35,41,186` — `Histogram`, `Histogram::from_u8`, `Histogram::from_rgba8_luma`, `otsu_threshold(&Histogram) -> u8` (returns `0` on empty histogram).
  - B: `domains/image/raster/src/otsu_threshold.rs:11,55,74,142,245` — standalone `histogram(&[u8]) -> [u64; 256]`, `otsu(&[u64; 256]) -> Result<OtsuResult, OtsuError>` (with `between_class_variance` and `effectiveness`), `otsu_multi` (2–4 classes), and `binarize`.
- **How they differ:** Both live in `domains/image/raster` and do not share code. A silently returns `0` on an empty histogram and exposes only the `u8` threshold; B fails closed with `OtsuError::EmptyHistogram`, returns variance + separability metrics, and adds multi-level Otsu.
- **Pros/cons:** A: richer histogram type (`Histogram` with CDF equalization, percentile, contrast stretch, RGBA8 luma). B: superior, fail-closed Otsu implementation with multi-level support.
- **Recommended winner and why:** Keep `histogram::Histogram` as the single 8-bit histogram builder and `otsu_threshold::otsu`/`otsu_multi` as the single Otsu algorithm; make `histogram::otsu_threshold` a thin 3-line wrapper around `otsu_threshold::otsu(&h.bins)` (or deprecate it) and have `otsu_threshold` accept `&Histogram` or reuse `Histogram::from_u8`.
- **Migration effort:** S — ~20 lines inside `domains/image/raster/src/`.
- **Risk:** low — tie-breaking behavior (lowest threshold on tie) should be verified identical between the two before delegating.
- **Crosses slice boundaries:** no — intra-crate (`domains/image/raster`).
- **Replacement-plan overlap:** none.

### D18: Porter-Duff & Photoshop blend modes across `domains/image/` and `domains/media/`
- **Job:** Compositing foreground and background RGBA pixels with Porter-Duff Source-Over and Photoshop/W3C blend modes (`Normal`, `Multiply`, `Screen`, `Overlay`, `Add`/`Plus`, etc.).
- **Implementations:**
  - A: `domains/image/raster/src/blend.rs:87` + `domains/image/raster/src/layer.rs:16` — 12 W3C premultiplied `f32` blend modes (`BlendMode::ALL`) plus mirrored WGSL in `domains/image/raster/shaders/composite.wgsl:50`.
  - B: `domains/image/texture-author/src/layers.rs:8,223` — `BlendMode::{Normal, Multiply, Add, Overlay}` + `blend_scalar` on straight linear `f32` channels.
  - C: `domains/media/compositor/src/image.rs:45,364` — `MergeMode::{Over, Plus, Multiply, Screen, ...}` + `merge_pixel` on linear `f32` RGBA (with HDR-aware `Screen = max(b, f)` for values `> 1.0`).
  - D: `domains/media/motion-graphics/src/composite.rs:98,149` — linear-light Porter-Duff Source-Over on RGBA8 (`composite_premul_rgba8_over_straight_rgba8`).
  - E: `domains/image/brush-engine/src/tiles.rs:1402` (`blend_straight_rgba`) + `brush-engine/src/dab.rs` — straight-alpha RGBA8 dab compositing (zero-dep crate).
- **How they differ:** A operates in premultiplied `[0, 1]` `f32` matching W3C Compositing Level 1; B operates per-channel straight linear `f32`; C operates straight HDR `f32` with special `> 1.0` `Screen` semantics; D decodes sRGB8->linear->Source-Over->sRGB8 inline; E operates directly in straight RGBA8 with `f64` coverage math.
- **Pros/cons:** A: broadest W3C coverage with GPU parity. C: HDR-safe. E: intentionally dependency-free. Duplicating `Multiply`/`Screen`/`Overlay`/Source-Over across 4 float pipelines risks subtle visual inconsistencies between texture painting, raster painting, compositing, and motion graphics.
- **Recommended winner and why:** Keep E (`brush-engine`) independent (zero-dep design), but extract a shared float blend-math module into `platform/color` (or `platform/picture-blocks`) with explicit SDR-premultiplied and HDR-straight entry points consumed by `raster`, `texture-author`, `compositor`, and `motion-graphics`.
- **Migration effort:** M — extract pure blend kernels to `platform/` and wire 4 crates (keeping `raster`'s WGSL shader tested against the shared CPU kernel).
- **Risk:** medium — SDR clamping vs HDR preservation and premultiplied vs straight alpha conventions must remain explicit at every call site.
- **Crosses slice boundaries:** yes — recommended shared home is `platform/color` or `platform/picture-blocks`.
- **Replacement-plan overlap:** none.

### D19: Sparse tiled 2D canvases (`brush-engine` vs `raster`)
- **Job:** Representing sparse 2D tile grids with dirty-tile tracking for incremental brush painting.
- **Implementations:**
  - A: `domains/image/brush-engine/src/tiles.rs:16,252,830` — `SparseTileCanvas`, `DirtyTiles`, `TileCoord`, `TileRect`, `TileError`, `DEFAULT_TILE_SIZE = 64`, `BTreeMap<TileCoord, ...>`, straight-alpha RGBA8 `u8`.
  - B: `domains/image/raster/src/tile.rs:8,14,42` — `Tile`, `TileStore`, `TileError`, `TILE_SIZE = 256`, `HashMap<(i32, i32), Tile>`, COW `Arc<Vec<[f32; 4]>>` premultiplied `f32` RGBA. `domains/image/raster/src/paint.rs:10` imports `brush_engine::tiles::{DirtyTiles, TileError as BrushTileError, TileRect}` and aliases `TileError` to avoid colliding with its own `TileError`!
- **How they differ:** A is a bounded canvas-size RGBA8 dab-replay store; B is an unbounded signed `(i32, i32)` infinite-canvas COW `f32` store tuned for GPU compute compositing.
- **Pros/cons:** Both storage formats serve genuinely different workloads (zero-dep 8-bit brush engine vs COW `f32` GPU layer stack), but having two colliding `TileError` types and separate tile-coordinate conventions adds friction in `raster/src/paint.rs`.
- **Recommended winner and why:** **Keep both storage backends on purpose**, because `brush-engine` is intentionally dependency-free RGBA8 while `raster` needs COW `Arc` `f32` 256×256 tiles for GPU uploads; however, standardize dirty-tile coordinate conversion and rename colliding error types (`BrushTileError` vs `RasterTileError`) to remove ambiguity.
- **Migration effort:** M — minor API cleanup in `raster/src/paint.rs` and `brush-engine/src/tiles.rs`.
- **Risk:** low — mostly naming and boundary adapter hygiene.
- **Crosses slice boundaries:** no — both crates live in `domains/image/`.
- **Replacement-plan overlap:** none.

### D20: Audio automation curves & MIDI note representations (`audio-dsp` vs `daw`)
- **Job:** (1) Representing and evaluating sample-indexed automation breakpoints; (2) Representing MIDI notes and mapping musical ticks to audio samples.
- **Implementations:**
  - A (Automation): `domains/audio/audio-dsp/src/automation.rs:12,19` (`AutomationPoint`, `AutomationCurve`, `Interpolation::{Step, Linear}`, `f32`, stable-sorts duplicate samples, returns `initial_value` before first point) vs `domains/audio/daw/src/automation.rs:6,32` (`AutoPoint`, `AutomationLane`, linear-only, `f64`, rejects duplicate/unsorted samples, returns `points[0].value` before first point).
  - B (MIDI): `domains/audio/audio-dsp/src/midi.rs:4,23` (`MidiNote { track, tick, length, key, velocity }`, constant-BPM `tick_to_sample`, `schedule_notes`) vs `domains/audio/daw/src/midi.rs:6,33` (`MidiNote { pitch, velocity, start_tick, duration_ticks }`, `MidiClip`, quantize/transpose/synth) + `domains/audio/daw/src/tempo_map.rs` (piecewise tempo-map tick-to-sample).
- **How they differ:** `daw` ALREADY depends on `audio-dsp`, yet defines incompatible `MidiNote` structs (different field names: `key`/`tick`/`length` vs `pitch`/`start_tick`/`duration_ticks`) and incompatible automation curves with opposite pre-first-point semantics (`initial_value` vs clamping to `points[0].value`) and `f32` vs `f64` values.
- **Pros/cons:** `audio-dsp`: supports `Step`+`Linear` and integrates with the real-time `Processor` trait, but lacks tempo maps and `f64` precision. `daw`: supports tempo maps, SMF, quantization, and `f64` automation, but duplicates the core data types.
- **Recommended winner and why:** Standardize on one canonical `MidiNote` and one `AutomationCurve` in `domains/audio/audio-dsp` (promoting `daw`'s `TempoMap` or exposing an `f64` curve with explicit `PreFirstMode` + `Step`/`Linear`), and build `daw`'s `MidiClip` and session lanes directly on `audio-dsp`'s types.
- **Migration effort:** M — unify struct definitions in `audio-dsp` and update `daw/src/{automation.rs, midi.rs, session.rs, project.rs, smf.rs}`.
- **Risk:** medium — pre-first-point automation semantics differ (`initial_value` vs `points[0].value`), so callers must explicitly choose behavior rather than silently changing audio output.
- **Crosses slice boundaries:** no — both crates live in `domains/audio/`.
- **Replacement-plan overlap:** none.

### D21: Audio clip fade curves & multi-track mixing (`daw` vs `nle`)
- **Job:** Computing linear and equal-power (`sin(pi*x/2)`) clip fade gain envelopes and applying clip gain/fades to audio buffers.
- **Implementations:**
  - A: `domains/audio/daw/src/clip_fades.rs:64` — `FadeCurve::{Linear, EqualPower, ...}`, N-channel interleaved in-place fade-in/out and two-clip crossfades, `ClipFadesError`.
  - B: `domains/media/nle/src/audio_mix.rs:14-60` — `FadeCurve::{Linear, EqualPower}`, `Fade`, `MixClip`, stereo `f32` block mixer with per-clip dB gain, `pcm16_to_f32`, and overload/NaN `MixStats`.
- **How they differ:** Both define a `FadeCurve` enum with identical `Linear` and `EqualPower` (`sin(x * FRAC_PI_2)`) laws, but cannot share code directly because `domains/audio` and `domains/media` are sibling domains. A supports N-channel buffers and additional curve shapes (exponential); B integrates clip fades into a streaming timeline block mixer.
- **Pros/cons:** A: richer curve library and strict fail-closed layout validation. B: block-streaming friendly for long video timelines.
- **Recommended winner and why:** Extract `FadeCurve` and gain/crossfade envelope math (taking `daw/src/clip_fades.rs`'s fuller curve set and validation) into `platform/mediaio` (or `platform/timeline::audio`) so both `daw` and `nle` share identical fade laws and dB conversions.
- **Migration effort:** S — move pure fade-curve math (~150 lines) to `platform/mediaio` or `platform/timeline` and re-export in `daw` and `nle`.
- **Risk:** low — pure deterministic math with exact unit tests in both crates.
- **Crosses slice boundaries:** yes — `platform/mediaio` or `platform/timeline`.
- **Replacement-plan overlap:** none.

### D22: SMPTE RP 12M Timecode (`nle` vs `platform/timeline`)
- **Job:** Parsing, formatting, and frame-count converting SMPTE RP 12M non-drop-frame and drop-frame (29.97 DF, 59.94 DF) timecodes.
- **Implementations:**
  - A: `domains/media/nle/src/timecode.rs:17,51` — `TimecodeRate`, `Timecode`, `TimecodeError`, exact 29.97 DF (`17_982` frames/10 min) and 59.94 DF (`35_964` frames/10 min) conversion + tick-alignment helpers.
  - B (canonical lower layer): `platform/timeline/src/timecode.rs:8` — `FrameRate` (including `Fps23976`, `Fps2997Ndf`, `Fps5994Ndf`, `Fps2997Df`, `Fps5994Df`, `Fps24/25/30/50/60`), `Timecode`, exact drop-frame frame-count conversion.
- **How they differ:** `domains/media/nle/Cargo.toml:12` ALREADY depends on `platform/timeline`, yet `nle/src/timecode.rs` re-implements all SMPTE drop-frame math from scratch with a narrower `TimecodeRate` enum and adds tick-to-timecode alignment helpers (`UnalignedTicks`).
- **Pros/cons:** A: includes NLE tick alignment, but duplicates broadcast drop-frame math already in `platform/timeline`. B: supports more broadcast rates (including 23.976 and NDF 29.97/59.94) and is shared across Forge.
- **Recommended winner and why:** `platform/timeline::timecode`. Move `nle`'s tick-alignment convenience helper onto `timeline::timecode` (or keep it as a thin 20-line wrapper in `nle`) and delete the duplicate drop-frame implementation in `nle/src/timecode.rs`.
- **Migration effort:** S — replace `nle::timecode` internals with `timeline::timecode` and adapt `nle/src/edl.rs` + `nle/tests/timecode_edl.rs`.
- **Risk:** low — SMPTE RP 12M arithmetic is exact and well-tested in both crates.
- **Crosses slice boundaries:** yes — `platform/timeline`.
- **Replacement-plan overlap:** none.

### D23: Cubic Bezier easing, damped spring solver & keyframe tracks (`motion-graphics` vs `platform`)
- **Job:** (1) CSS `cubic-bezier(x1,y1,x2,y2)` easing inversion; (2) Closed-form analytical damped harmonic oscillator (`m*y'' + c*y' + k*y = 0`) + settle time; (3) Multi-keyframe scalar animation tracks (Hold / Linear / Bezier / Hermite).
- **Implementations:**
  - A (Bezier easing): `domains/media/motion-graphics/src/curve.rs:6` (`CubicBezierEase`, `CurveError`) vs `platform/animation-core/src/easing.rs:1-45` (`CubicBezier`, `Ease`, `EaseError`, safeguarded Newton-bisection at `1e-12`).
  - B (Damped spring): `domains/media/motion-graphics/src/spring.rs:25` (exact closed-form 3-regime damped spring + `settle_time`, `SpringError`) vs `platform/animation-core/src/spring_damper.rs:29` (exact closed-form 3-regime damped spring + `settle_time`, `SpringError`).
  - C (Keyframe tracks): `domains/media/motion-graphics/src/keyframe.rs:22,42` (`KeyframeTrack`, `KeyframeInterp::{Hold, Linear, Bezier, Hermite}` in `f64` seconds + `to_timeline_curve` export) vs `platform/timeline/src/curve.rs:24` (`Curve`, Hold/Linear/Bezier/Hermite over integer `Time` ticks — and `motion-graphics` ALREADY depends on `platform/timeline`!).
- **How they differ:** `motion-graphics` does not depend on `animation-core`, so it re-implemented both `CubicBezier` and the exact analytical damped spring ODE solver independently. For keyframes, `motion-graphics` evaluates in `f64` seconds and converts to `timeline::curve::Curve` only on export, maintaining two full Hermite/Bezier evaluators.
- **Pros/cons:** `animation-core` has the full Penner/CSS easing library plus semigroup-tested `spring_damper`; `timeline::curve::Curve` is already the platform keyframe evaluator. Keeping separate copies in `motion-graphics` risks solver tolerance and settle-time drift.
- **Recommended winner and why:** Standardize easing and damped springs in `platform/animation-core` (adding `animation-core` to `motion-graphics/Cargo.toml`, which is legal under Forge's layer rules since domains may use platform) and back `motion-graphics::KeyframeTrack` directly with `timeline::curve::Curve`.
- **Migration effort:** M — add `animation-core` dep to `motion-graphics`, delegate `curve.rs` and `spring.rs`, and unify `keyframe.rs` onto `timeline::curve`.
- **Risk:** low — all three modules are pure deterministic `f64` math with comprehensive unit tests.
- **Crosses slice boundaries:** yes — `platform/animation-core` and `platform/timeline`.
- **Replacement-plan overlap:** none.

### D24: Three parallel NLE preview / frame-cache engines inside `domains/media/nle`
- **Job:** Caching decoded video frames and resolving/compositing NLE timeline frames (including overlays and cross-dissolves) for preview and render.
- **Implementations:**
  - A: `domains/media/nle/src/preview.rs:36` — legacy `Preview` with `VecDeque<Entry>` LRU hard-capped at `1280x720` and `16` frames (`CacheStats`, sRGB8 `PreviewFrame`).
  - B: `domains/media/nle/src/cache.rs:38` — `FrameCache` + `StreamingPreview` with `HashMap` + `BTreeMap` LRU bounded by both entry count AND byte budget up to 8K (`StreamCacheStats`, `FrameSource` trait, used by `streaming_render.rs` and `stream_export.rs`).
  - C: `domains/media/nle/src/linear_preview.rs:15` — `LinearFrame` (`RGBA32F`) + `LinearPreview`, a third standalone timeline resolver and linear-light cross-dissolve path backed by `color::ColorPipeline`.
- **How they differ:** A is explicitly documented in `cache.rs:3` as legacy (`1280x720`, 16 frames), yet remains a separate code path with its own `VecDeque` LRU and inline sRGB cross-dissolve (`preview.rs:165`). B fixes A's caps and adds byte-budgeted eviction, but only handles `u8` sRGB8 frames. C duplicates timeline resolution and cross-dissolve logic again for `RGBA32F` HDR frames without using `FrameCache`.
- **Pros/cons:** B has the best cache architecture and streaming integration; C has proper scene-linear HDR + OCIO display transform; A is strictly superseded by B.
- **Recommended winner and why:** Unify on `FrameCache` + `StreamingPreview` (`cache.rs`), parameterized or tagged by pixel format (`Rgba8` / `Rgba32f`) with optional `ColorPipeline` display transform from `linear_preview.rs`, and retire legacy `preview.rs`.
- **Migration effort:** L — unify `Preview`, `StreamingPreview`, and `LinearPreview` APIs and migrate `nle/tests/{preview, linear_preview, streaming_render}.rs`.
- **Risk:** medium — touches NLE preview, linear HDR display, and streaming export tests.
- **Crosses slice boundaries:** no — intra-crate (`domains/media/nle`).
- **Replacement-plan overlap:** none.

### D25: 3D mesh types, Catmull-Clark subdivision, smoothing & vertex welding (`domains/model` & `core/mesh-kernel`)
- **Job:** Representing indexed polygon/triangle meshes, performing Catmull-Clark/Loop/midpoint subdivision, smoothing vertex positions, and welding coincident vertices.
- **Implementations:**
  - A (Mesh structs): `domains/model/procedural-geometry/src/mesh.rs:9` (`IndexedMesh`, quads), `domains/model/procedural-geometry/src/subdivision.rs:22` (`PolyMesh`, n-gons — two mesh structs in the same crate), `domains/model/sculpting/src/mesh.rs:10` (`SculptMesh`, triangles — even though `sculpting` depends on `mesh-kernel` and `procedural-geometry`), `domains/image/texture-author/src/mesh_paint.rs:37` (`MeshSurface`, custom `Vec2` + `foundation::DVec3`), plus `core/mesh-kernel/src/{halfedge,subdiv}.rs` (`Mesh`, `PolyMesh`).
  - B (Subdivision): `domains/model/procedural-geometry/src/subdivision.rs:41` (Catmull-Clark + Loop with `BoundaryRule::{Smooth, Crease}`, `u32` face indices) vs `core/mesh-kernel/src/subdiv.rs:19` (Catmull-Clark + `try_catmull_clark_open_uv`, `usize` face indices, used by `character-assets/src/mesh_ops.rs:6`) vs `domains/model/sculpting/src/multires.rs:40` (midpoint subdivision with local `FxHasher`).
  - C (Smoothing & welding): `domains/model/sculpting/src/taubin_smooth.rs:252` (`smooth`) and `domains/model/sculpting/src/vertex_weld.rs:236` (`weld`) vs hand-rolled `smooth_sculpt_mesh` (`domains/model/character-assets/src/mesh_ops.rs:437`), `smooth_tangential_preserving_clearance` (`character-assets/src/garments.rs:762`), and `weld_boundary_pair` (`character-assets/src/lib.rs:111`), even though `character-assets` ALREADY depends on `sculpt`!
- **How they differ:** `procedural-geometry` has zero dependencies (for historical ADR-0004 isolation) and therefore rolled its own `IndexedMesh`, `PolyMesh`, and Catmull-Clark/Loop subdivision, duplicating `core/mesh-kernel/src/subdiv.rs`. `character-assets` already imports `mesh-kernel` AND `sculpt`, yet still rolls its own Laplacian smoothers and boundary vertex welder instead of calling `sculpt::{taubin_smooth, vertex_weld}`.
- **Pros/cons:** `procedural-geometry/src/subdivision.rs` has cleaner boundary rules (`Smooth`/`Crease`) and Loop support; `mesh-kernel/src/subdiv.rs` has UV-attribute preservation (`try_catmull_clark_open_uv`). Keeping two Catmull-Clark engines splits bug fixes and performance work.
- **Recommended winner and why:** Consolidate Catmull-Clark and Loop subdivision into `core/mesh-kernel/src/subdiv.rs` (importing `procedural-geometry`'s boundary rules and Loop scheme), and have `character-assets` call `sculpt`'s smoothing/welding where geometry matches (note `character-assets` procedural anatomy is already marked deprecated in `lib.rs:4`). Keep `SculptMesh` (chunked SoA for 5M+ polys) and `MeshSurface` (UV-island paint layout) as specialized domain layouts with explicit `mesh-kernel` adapters.
- **Migration effort:** L — merge subdivision features into `core/mesh-kernel/src/subdiv.rs`, allow `procedural-geometry` to depend on `core/mesh-kernel`, and unify `IndexedMesh`/`PolyMesh`.
- **Risk:** medium — subdivision and sculpt mesh contracts have strict bit-determinism and watertightness tests.
- **Crosses slice boundaries:** yes — `core/mesh-kernel`.
- **Replacement-plan overlap:** none.

### D26: Closest-point-on-triangle & ray-triangle intersection (`foundation::intersect` vs 3 domain crates)
- **Job:** Computing the closest point (and barycentric coordinates / Voronoi feature) on a 3D triangle and intersecting rays with triangles (Möller–Trumbore).
- **Implementations:**
  - A (canonical lower layer): `core/foundation/src/intersect.rs:368-370` (`dray_triangle`, `dclosest_point_on_triangle`, `dclosest_point_triangle_with_feature`) and `core/foundation/src/bvh.rs:543` (`DBvh`).
  - B: `domains/image/texture-author/src/bake.rs:405,416,454` — private `ray_triangle`, `ray_triangle_two_sided`, and `closest_point_on_triangle` (even though `texture-author` ALREADY depends on `foundation`!).
  - C: `domains/model/character-assets/src/garments.rs:823` — private `closest_point_on_tri` on `[f64; 3]` (even though `character-assets` ALREADY depends on `foundation`!).
  - D: `domains/model/sculpting/src/tri_closest_point.rs:55` — public `closest_point`, `TriRegion`, `ClosestPoint`, `barycentric`, `point_in_triangle` on `V3 = [f64; 3]`.
- **How they differ:** A operates on `foundation::vec::DVec3` / `DTriangle` / `DRay` and returns Voronoi features; B returns `(Vec3, [f64; 3])` barycentrics; C returns raw `[f64; 3]`; D adds strict NaN/degenerate-triangle `TriError` validation and explicit `TriRegion` classification.
- **Pros/cons:** A: shared, tested, paired with `DBvh` for O(log N) queries (note `texture-author/src/bake.rs` can also benefit from `foundation::bvh::DBvh`). B/C: pure private duplicates of `foundation::intersect`. D: cleanest fail-closed API, but re-implements the same Ericson Voronoi region test.
- **Recommended winner and why:** `core/foundation::intersect`. Migrate `texture-author/src/bake.rs` and `character-assets/src/garments.rs` directly to `foundation::intersect`, and back `sculpting/src/tri_closest_point.rs` with `foundation::intersect::dclosest_point_triangle_with_feature` once `sculpting` adds `foundation`.
- **Migration effort:** S — swap private helpers in `bake.rs` and `garments.rs` (trivial) and delegate `tri_closest_point.rs`.
- **Risk:** low — deterministic geometric primitives covered by brute-force optimality tests (`sculpting/tests/tri_closest_point.rs`).
- **Crosses slice boundaries:** yes — `core/foundation`.
- **Replacement-plan overlap:** none.

### D27: Skeleton, Dual-Quaternion Skinning & IK (`rigging-tools` vs `platform/animation-core`)
- **Job:** Representing articulated bone hierarchies, computing forward kinematics, solving 2-bone/multi-bone IK, and performing Dual-Quaternion Skinning (DQS).
- **Implementations:**
  - A: `domains/model/rigging-tools/src/skeleton.rs:9-39` (`Bone`, `LocalPose`, `WorldPose`, `Skeleton` using `foundation::{DVec3, DQuat}`), `domains/model/rigging-tools/src/dqs.rs:9` (`DualQuat` + antipodal hemisphere DQS skinning), `domains/model/rigging-tools/src/constraints.rs:149` (`solve_two_bone_ik`), and `domains/model/rigging-tools/src/fabrik.rs:13,132` (`IkChain` FABRIK with cone/pole constraints).
  - B (canonical lower layer): `platform/animation-core/src/skeleton.rs:8-29` (`Joint`, `Skeleton`, `Pose`, `SkinVertex`), `platform/animation-core/src/dual_quat.rs:1` (`DualQuat`, ScLERP, DLB, `skin_vertices`, `DqError`), and `platform/animation-core/src/ik.rs:18` (`solve_two_bone_ik`).
- **How they differ:** `domains/model/rigging-tools/Cargo.toml:10` ALREADY depends on `platform/animation-core` (currently used ONLY in `rigging-tools/src/sequence.rs:2`!), yet maintains a parallel `Skeleton`, parallel `DualQuat` + DQS skinning, and a second `solve_two_bone_ik` function with the exact same name! Meanwhile `rigging-tools` has FABRIK and joint-limit clamping that `animation-core` lacks, while `animation-core` has ScLERP, inverse-bind matrices, retargeting, and blend spaces.
- **Pros/cons:** Maintaining two skeletons and two `DualQuat`/IK stacks forces `character-assets` and `rigging-tools/src/sequence.rs` to translate between `rigging_tools::Skeleton` and `animation_core::Skeleton`.
- **Recommended winner and why:** `platform/animation-core` as the single runtime/math skeleton, DQS, and IK layer — promote `rigging-tools`'s `fabrik.rs` and `limits.rs` into `animation-core`, replace `rigging-tools`'s `dqs.rs` and `constraints::solve_two_bone_ik` with `animation-core`, and have `rigging-tools` focus on biped builders, weight painting, and project persistence.
- **Migration effort:** L — align `Skeleton`/`Joint` vs `Bone` (including `length` / `rest_height`), promote FABRIK + limits to `animation-core`, and update `rigging-tools` and `character-assets`.
- **Risk:** medium — quaternion layout (`x,y,z,w` vs `w,x,y,z` conventions) and `RigProject` round-trip serialization must be preserved bit-for-bit.
- **Crosses slice boundaries:** yes — `platform/animation-core`.
- **Replacement-plan overlap:** none.

### D28: Symlink/reparse-point path validation & atomic sibling-temp-file staging
- **Job:** (1) Rejecting `..`, symlinks, and Windows reparse points on every path component + opening regular files without following links; (2) Staging outputs into sibling `create_new` temporary files, syncing, atomically publishing, and removing temps on drop/error.
- **Implementations:**
  - A (Symlink/reparse-point validators & no-follow open — 4 near-verbatim duplicates + 3 rel-path validators):
    - `domains/audio/daw/src/project/media_take.rs:190-275` (`is_symlink_or_reparse`, `FILE_FLAG_OPEN_REPARSE_POINT`),
    - `domains/media/nle/src/file_variant.rs:196-295` (near-identical copy, including verbatim Windows comments!),
    - `domains/media/nle/src/stream_export.rs:707-825` (`is_symlink_or_reparse`, `validate_and_prepare_destination`),
    - `domains/media/compositor/src/video_pipeline.rs:1347-1525` (`is_symlink_or_reparse`, `validate_basic_path`, `validate_input_path`, `validate_destination_path`),
    - Relative-path validators: `domains/model/procedural-geometry/src/config.rs:71`, `domains/model/sculpting/src/config.rs:61`, `domains/dev/code-editor/src/config.rs:340` — alongside `core/foundation/src/native.rs:595` (`validate_relative_path`) and `core/foundation/src/file_id.rs:88`.
  - B (Atomic sibling-temp-file staging — 8 separate implementations):
    - `domains/audio/daw/src/project/flac_export.rs:556-628` (`TempFile::create`/`publish`, `create_new`, `hard_link` no-clobber or `rename`, Drop cleanup),
    - `domains/media/nle/src/stream_export.rs:647,852` (`.nle-export-{pid}-{seq}.tmp`, `create_new`, `rename`, Drop cleanup),
    - `domains/media/compositor/src/video_pipeline.rs:517,1551` (`.comp-video-{pid}-{seq}.tmp`, `create_new`, no-clobber/rename, Drop cleanup),
    - `domains/dev/code-editor/src/buffer.rs:329` & `domains/dev/code-editor/src/workspace_edit.rs:670` (`create_new` sibling temp + rename),
    - `domains/dev/semantic-index/src/rust_workspace/rename.rs:831-848` (`create_new`, `sync_all`, `.original` backup),
    - `domains/model/procedural-geometry/src/config.rs:306` & `domains/model/sculpting/src/config.rs:252` (`write_scratch_artifact`: uses `create(true).truncate(true)` with `.tmp.{pid}` — NOT thread-safe and lacks `create_new`!).
- **How they differ:** Security and durability properties vary widely across the 8 implementations: `procedural-geometry` and `sculpting` use `.tmp.{pid}` with `truncate(true)` (race-prone across concurrent threads and doesn't reject symlinked temp names); `rename.rs` calls `sync_all()` while `flac_export`/`stream_export`/`video_pipeline` differ on no-clobber vs overwrite rename semantics; `media_take.rs` and `file_variant.rs` literally copy-paste 100+ lines of Windows/Unix `FILE_FLAG_OPEN_REPARSE_POINT` / `same_file` verification.
- **Pros/cons:** Centralizing security-critical path/TOCTOU and atomic-publish logic avoids subtle platform regressions (especially Windows reparse points and file-handle-before-unlink ordering).
- **Recommended winner and why:** Promote one hardened `foundation::safe_fs` (or extend `foundation::path` + `foundation::file_id`) providing `validate_no_symlink_path`, `open_regular_no_follow`, `validate_relative_path`, and `StagedTempFile` (with `create_new`, `Drop` cleanup, optional `sync_all`, and `publish(Overwrite | NoClobber)`), then retire all 8 local copies.
- **Migration effort:** M — build one well-tested module in `core/foundation` and swap call sites across 7 crates.
- **Risk:** medium — security-critical code; every crate already has symlink/TOCTOU/overwrite regression tests to validate the migration.
- **Crosses slice boundaries:** yes — `core/foundation` (and likely also used by `platform/mediaio` and `host/`).
- **Replacement-plan overlap:** none.

### D29: Node-graph DAG engines & bidirectional bridge (`compositor`, `procedural-geometry`, `audio-dsp` vs `platform/nodegraph`)
- **Job:** Modeling typed directed acyclic node graphs, validating acyclicity, tracking dirty subgraphs, and evaluating nodes in topological order.
- **Implementations:**
  - A (canonical platform layer): `platform/nodegraph/src/{graph, eval, document, format}.rs` (`GraphDocument`, `KindRegistry`, `Evaluator`, schema-1 `.bsg` persistence).
  - B (compositor private DAG + 2,232-line bridge): `domains/media/compositor/src/graph.rs:1-1449` (`CompGraph`, `CompOp`, cycle check, dirty cache, `BTreeMap` storage) AND `domains/media/compositor/src/nodegraph_bridge.rs:1-2232` (bidirectional mirror translating every `CompOp` to/from `platform/nodegraph`).
  - C: `domains/model/procedural-geometry/src/graph.rs:1-400+` (`ProceduralGraph`, `NodeId`, `PortKind`, `GraphValue`, `NodeOp`, cycle rejection, dirty-branch tracking).
  - D: `domains/audio/audio-dsp/src/graph.rs:1-200+` (`MixerGraph`, zero-alloc deterministic topological ordering for real-time audio blocks).
- **How they differ:** `compositor` effectively maintains TWO complete graph evaluators for the same ops — native `CompGraph` and the `nodegraph` bridge — doubling every new node op's boilerplate. `procedural-geometry` implements a third typed DAG with dirty tracking because it has zero crate dependencies. `audio-dsp`'s `MixerGraph` is specialized for lock-free real-time audio block scheduling.
- **Pros/cons:** `platform/nodegraph` provides `.bsg` serialization, subgraphs, history, and Studio UI integration. Keeping `CompGraph` parallel to `nodegraph_bridge` adds ~3,600 lines of synchronized graph code. `audio-dsp::MixerGraph` has real-time audio constraints that justify staying separate.
- **Recommended winner and why:** Standardize authoring/eval DAGs (`compositor`, `procedural-geometry`, and future `raster/src/graph_bridge.rs`) directly on `platform/nodegraph` (collapsing `CompGraph` into a thin typed builder over `GraphDocument` rather than maintaining a second evaluator), while **keeping `audio-dsp::MixerGraph` separate on purpose** for real-time audio scheduling.
- **Migration effort:** L — refactor `compositor` to evaluate directly via `nodegraph` (or share op descriptors) and wire `procedural-geometry` onto `nodegraph`.
- **Risk:** high — `compositor/examples/compositor_r10_bench.rs` and `tests/nodegraph_bridge.rs` test tight stack-tile fusion performance and exact dirty-set invariants.
- **Crosses slice boundaries:** yes — `platform/nodegraph`.
- **Replacement-plan overlap:** none.

### D30: Undo/redo history stacks (`sculpting` ×2, `texture-author`, `nle`, `code-editor` vs `core/foundation`)
- **Job:** Recording reversible edits with bounded undo/redo stacks and redo invalidation on new edits.
- **Implementations:**
  - A (canonical lower layer): `core/foundation/src/undo.rs:1-60` (`Command<D>`, `History`, with transaction groups, command merging, capacity cap, `UndoError`) and `core/mesh-kernel/src/undo.rs`.
  - B (TWO separate undo stacks in one file!): `domains/model/sculpting/src/mesh.rs:1096` (`ChunkUndoHistory`, compact `SculptDelta` vertex deltas + dirty GPU chunk spans) AND `domains/model/sculpting/src/mesh.rs:1154` (`SculptHistory`, full `SculptMesh` clones — both use `Vec::remove(0)` O(N) eviction!).
  - C: `domains/image/texture-author/src/mesh_paint.rs:200-307` (`undo_stack: Vec<LayerSnapshot>`, `redo_stack`, unbounded).
  - D: `domains/media/nle/src/timeline.rs:115-445` (`undo_stack: Vec<TimelineState>`, `redo_stack`, unbounded).
  - E: `domains/dev/code-editor/src/edit.rs:109-425` (`undo_stack: Vec<Transaction>`, `redo_stack` with multi-cursor transaction reversal).
- **How they differ:** `foundation::undo::History` uses a `VecDeque` with O(1) bounded eviction, grouping, and command merging. None of the 5 domain stacks use it: `sculpting` maintains two separate stacks (`ChunkUndoHistory` and `SculptHistory`) using O(N) `Vec::remove(0)`; `texture-author` and `nle` clone full snapshots into unbounded `Vec`s (risking unbounded memory growth on long sessions); `code-editor` tracks cursor selections per transaction.
- **Pros/cons:** Snapshot stacks (`texture-author`, `nle`, `SculptHistory`) are simple to write, but unbounded memory or full-mesh cloning doesn't scale; `foundation::undo::History` already solves grouping, merging, and O(1) ring caps.
- **Recommended winner and why:** Standardize on `core/foundation::undo::History` (or a thin bounded `SnapshotHistory<T>` helper in `foundation::undo` built on `VecDeque`) for `texture-author`, `nle`, and `sculpting` (merging `SculptHistory` and `ChunkUndoHistory` into one `Command`-based history that handles both vertex deltas and topology-changing dyntopo snapshots); `code-editor` may wrap `foundation::undo` or keep its specialized rope-transaction engine if cursor restoration requires tight coupling.
- **Migration effort:** M — add bounded `SnapshotHistory<T>` or `Command` adapters and retire duplicate stacks across 4 crates.
- **Risk:** medium — undo/redo ordering and cursor/GPU-span return values are heavily tested (`sculpt.rs`, `timeline.rs`, `edit.rs`).
- **Crosses slice boundaries:** yes — `core/foundation/src/undo.rs` and `core/mesh-kernel/src/undo.rs`.
- **Replacement-plan overlap:** none.

### D31: Project / asset document text serialization (`reflect::text` vs 5 bespoke line-oriented formats)
- **Job:** Deterministically serializing and deserializing versioned domain project/session/asset documents with size/depth limits.
- **Implementations:**
  - A (canonical platform reflection codec): `core/reflect` (`reflect::text::{load_text, save_text}` with `Limits`), used by `domains/audio/daw/src/project/storage.rs:3` (inside `BSDAW1LE`/`BSDAW2LE` + SHA-256 framing) and `domains/media/motion-graphics/src/reflect_codec.rs:3`.
  - B: `domains/audio/audio-dsp/src/format.rs:1-120` — custom `format=1` line-oriented session text (`Session::save`/`load`).
  - C: `domains/model/rigging-tools/src/project.rs:31` — custom `RIGPROJ_V1` whitespace-delimited text (`REST_HEIGHT`, `BONE`, `W`).
  - D: `domains/model/rigging-tools/src/sequence/format.rs:16` — custom `RIG_SEQUENCE_V1` wrapping `RigProject::to_canonical_string()` + `timeline::format::write()`.
  - E: `domains/model/procedural-geometry/src/asset.rs:110` — custom `pg_asset_v1` `key=val` + pipe-delimited `param_0=a|b|c|d|e|f` format (despite `tests/fixtures/building.json` having a `.json` extension!).
  - F: `domains/image/brush-engine/src/replay.rs:42` — custom text pen-event stroke log (zero-dep crate).
- **How they differ:** A provides schema-driven, limits-bounded, versioned serialization with no hand-written string splitters. B–E each write custom line/whitespace/pipe parsers with inconsistent escaping, float formatting (`{:.17e}` vs `{}`), and size bounds.
- **Pros/cons:** A: uniform limits, schema introspection, and Studio inspector/undo interop. B–E: zero external deps when originally written, but fragile (e.g., whitespace in bone names breaks `RIGPROJ_V1`, `|` in tags breaks `pg_asset_v1`) and duplicate parser boilerplate.
- **Recommended winner and why:** Standardize structured project/asset metadata on `core/reflect::text` (like `daw` and `motion-graphics`) for new schemas and future major format versions (v2), while keeping read-only compatibility loaders for committed v1 fixtures (and **keeping F `brush-engine/src/replay.rs` separate on purpose** because `brush-engine` is zero-dep).
- **Migration effort:** M — add `reflect` schema records for `rigging-tools`, `audio-dsp`, and `procedural-geometry` while keeping v1 readers for backward compatibility.
- **Risk:** medium — golden fixture files (`v1_project.daw`, `session_v1.txt`, `building.json`) must remain readable per project rules.
- **Crosses slice boundaries:** yes — `core/reflect` and `platform/timeline/src/format.rs`.
- **Replacement-plan overlap:** REPLACEMENT-PLAN line 79 ("Replace remaining project-specific serialization ... where old files remain readable").

### D32: Hand-rolled `Cargo.toml` dependency-guard test harnesses (`tests/structure.rs`)
- **Job:** Verifying in integration tests that a crate's `Cargo.toml` declares no `[workspace]` and only allowlisted dependencies (and optionally no unauthorized `use` imports in `src/`).
- **Implementations:**
  - A: `domains/image/brush-engine/tests/structure.rs:1-95` — exact line-by-line manifest allowlist (`matches_dependency_free_scaffold`).
  - B: `domains/image/raster/tests/structure.rs:1-300+` — custom restricted TOML manifest parser (`check_manifest`) + full hand-written Rust lexer and `use`-statement checker (`check_uses`).
  - C: `domains/audio/audio-dsp/tests/structure.rs:9-95` — `check_manifest_only_foundation` parsing `[dependencies]` inline path tables + Linux `[target...]` table.
  - D: `domains/dev/code-editor/tests/structure.rs:4-45` — `cargo_toml_has_no_dependencies_and_no_workspace` checking `[dependencies]` only (silently ignores `[dev-dependencies]`, `[build-dependencies]`, and `[target.*.dependencies]`!).
  - Plus 8 more `tests/structure.rs` copies outside our slice (`core/{mesh-kernel,scene}`, `domains/cad/constraint-sketch`, `platform/{editor-shell,mediaio,nodegraph,timeline,vector2d}`).
- **How they differ:** Every crate implements a subtly different mini-TOML parser with different bypass blind spots (e.g., D misses `[dev-dependencies]` and `[target.*.dependencies]`; C splits `#` naively before quote handling; B is 300+ lines of custom Rust + TOML lexing).
- **Pros/cons:** Centralizing the dependency-boundary check guarantees uniform enforcement of Forge's layer DAG (`core` -> `platform` -> `domains/<domain>` -> `host`) without copy-pasting 12 fragile TOML parsers.
- **Recommended winner and why:** Replace all 12 per-crate `tests/structure.rs` parsers with a single shared workspace dependency-policy test (or `broadsword` CLI check reading `cargo metadata` / `foundation::flat_toml` across every workspace member).
- **Migration effort:** S — write one workspace-level layer/allowlist check and retire the per-crate copies (proposing any new gate to Lazlo first per `AGENTS.md`).
- **Risk:** low — test-only code; keep mutation-rejection unit tests on the single shared checker.
- **Crosses slice boundaries:** yes — 12 crates across `core/`, `platform/`, and `domains/` (plus `broadsword:crates/broadsword`).
- **Replacement-plan overlap:** none.

### D33: Error-handling styles (micro-enums vs crate-wide enum vs `Result<T, String>`)
- **Job:** Reporting recoverable domain errors across public crate APIs.
- **Implementations:**
  - A (per-module micro-error enums — 70+ enums across 11 crates): e.g. `domains/model/sculpting/src/` (11 separate error enums: `ConfigError`, `MeshError`, `BrushError`, `FalloffError`, `GpuSculptError`, `ModelError`, `QualityError`, `SmoothError`, `SymmetryError`, `TriError`, `WeldError`), `domains/image/texture-author/src/` (12 enums), `domains/image/raster/src/` (11 enums), `domains/image/brush-engine/src/` (10 enums), `domains/media/nle/src/` (10 enums), `domains/audio/daw/src/` (9 enums), `domains/model/rigging-tools/src/` (8 enums).
  - B (single crate-wide typed error enum): `domains/dev/code-editor/src/error.rs:4` (`EditorError`) and `domains/audio/audio-dsp/src/processor.rs:6` (`DspError`).
  - C (untyped `Result<T, String>` — mixed inside the SAME crates that use A!):
    - `domains/audio/daw/src/project.rs:53` (`type Result<T> = std::result::Result<T, String>`),
    - `domains/dev/semantic-index/src/rust_project.rs:19` (`type Result<T> = std::result::Result<T, String>`) & `rust_workspace/rename.rs:169`,
    - `domains/dev/debugger-profiler/src/dap.rs:35` & `profiler.rs:58`,
    - `domains/media/nle/src/{preview.rs:48, cache.rs:47, linear_preview.rs:24, streaming_render.rs:45}`,
    - `domains/model/rigging-tools/src/sequence/format.rs:16`.
- **How they differ:** Callers composing operations within a single crate like `nle`, `daw`, `sculpting`, or `debugger-profiler` must juggle 8–12 unrelated error types plus raw `String` errors with no shared crate `Error` type or `From` conversions (e.g., `daw/src/project/render.rs:34` repeatedly writes `.map_err(|e| e.to_string())?` to collapse typed errors into `String`).
- **Pros/cons:** A: tight per-module exhaustiveness, but forces `.map_err(...)` boilerplate everywhere in host/caller code. B: clean `?` ergonomics across an entire crate (`code-editor`, `audio-dsp`). C: zero type safety, prevents programmatic matching on failure causes, and degrades error handling inside crates that already invested in typed errors.
- **Recommended winner and why:** Standardize on **B (a single crate-wide typed `Error` enum per crate, optionally wrapping focused sub-enums via `From`)** and systematically eliminate `Result<T, String>` from public APIs (starting with `daw::project`, `nle::{preview, cache, linear_preview, streaming_render}`, `debugger-profiler::{dap, profiler}`, `rigging-tools::sequence`, and `semantic-index::rust_project`).
- **Migration effort:** L — incremental per-crate refactor introducing a top-level `<Crate>Error` enum and replacing `Result<T, String>` signatures.
- **Risk:** medium — breaking public API signature changes for downstream callers (`host/desktop-studio`, `host/studio`, tests).
- **Crosses slice boundaries:** yes — affects callers in `host/` and mirrors error-style divergence in `core/` and `platform/`.
- **Replacement-plan overlap:** none.

## Comments
Counts: C1 hack-normalizing: 2; C2 ignored/skipped tests without issue link: 6; C3 stale/misleading: 15.
Approximate TODO/FIXME/XXX/HACK markers in the slice: **0** in comments (only 1 non-comment string literal `"xxx"` in `domains/dev/code-editor/tests/fuzzy.rs:527`), of which **0** carry an issue link.

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C1 | `domains/image/raster/src/graph_bridge.rs:1` | `//! Reserved for the R10 graph integration after its architecture prerequisites.` | Empty 1-line placeholder module checked into `src/` with no issue/PR link; normalizes leaving stub modules in production code. | delete (or add issue link) |
| 2 | C1 | `domains/dev/semantic-index/src/index.rs:91` | `/// Legacy brace-depth lexical indexer retained as a BEFORE baseline for benchmarks.` | Keeps a superseded, known-fragile parser in public `src/` indefinitely without an issue link or sunset condition. | add issue link |
| 3 | C2 | `domains/image/brush-engine/tests/replay.rs:344` | `#[ignore]` (on `fn write_stroke_golden()`, no comment or reason) | Bare `#[ignore]` with no explanation or issue link; golden regenerator disguised as an ignored test. | rewrite (add reason or move to `examples/`/`scripts/`) |
| 4 | C2 | `domains/dev/debugger-profiler/tests/rust_debug_advanced.rs:5` | `// The fake-adapter shebang script (chmod 0755) and ELF sample_bin fixture are Unix-specific.` (above `#![cfg(unix)]`) | Gates the entire advanced Rust-debug test file off on Windows with no issue link tracking Windows coverage. | add issue link |
| 5 | C2 | `domains/dev/code-editor/tests/workspace_edit.rs:1-3` | `//! ... driven by a real Unix child process speaking framed LSP over stdio through ChildSupervisor.` (above `#![cfg(unix)]`) | Gates the entire `workspace_edit.rs` integration suite off on Windows without an issue link. | add issue link |
| 6 | C2 | `domains/audio/daw/tests/flac_export.rs:754-757` | `/// A project with a CLAP insert cannot render without its instance...` (above `#[cfg(target_os = "linux")]`) | Gates a CLAP-insert rejection test to Linux-only with no comment explaining why non-Linux is excluded and no issue link. | add issue link |
| 7 | C2 | `domains/audio/audio-dsp/tests/device_sink.rs:1-4` | `//! Live DeviceSink on SDL3's headless drivers...` (above `#![cfg(target_os = "linux")]`) | Gates the entire live-sink integration suite to Linux-only without an issue link tracking non-Linux audio-device support. | add issue link |
| 8 | C2 | `domains/audio/daw/tests/song.rs:3-6` | `//! ... live transport through audio_dsp::sink::DeviceSink on SDL3's headless drivers...` (above `#![cfg(target_os = "linux")]`) | Gates the entire song-transport integration suite to Linux-only without an issue link. | add issue link |
| 9 | C3 | `domains/image/raster/src/lib.rs:1-3` | `//! Standard-library-only raster data, maths, edits, and future integration points. This skeleton declares documentation-only modules; pixel APIs come in later briefs.` | Completely stale: `raster` depends on `brush-engine`, `gpu`, `bytemuck`, `pollster`, `threads`, `wgpu`, and has 15 full implementation modules. | rewrite |
| 10 | C3 | `domains/model/sculpting/src/lib.rs:3` | `//! Strict Rust std-only manifold sculpt mesh, dynamic topology split/collapse, multiresolution` | Stale: `sculpting/Cargo.toml` depends on `mesh-kernel`, `procedural-geometry`, `scene`, `gpu`, `bytemuck`, and `wgpu`. | rewrite |
| 11 | C3 | `domains/dev/debugger-profiler/src/lib.rs:1` | `//! Broadsword Debugger & Profiler (groups/dev/debugger-profiler, Node 3.25).` | Stale directory path: crate lives in `domains/dev/debugger-profiler`, not `groups/dev/debugger-profiler`. | rewrite |
| 12 | C3 | `domains/dev/semantic-index/src/lib.rs:1` | `//! Broadsword Semantic Code Index (groups/dev/semantic-index, Node 3.26).` | Stale directory path: crate lives in `domains/dev/semantic-index`, not `groups/dev/semantic-index`. | rewrite |
| 13 | C3 | `domains/dev/debugger-profiler/src/lldb_dap.rs:5` | `//! spawns lldb-dap.exe with piped stdio, and speaks Content-Length framed DAP JSON.` | Stale platform assumption: spawns `lldb-dap` on Linux/Unix, not `lldb-dap.exe`. | rewrite |
| 14 | C3 | `domains/dev/debugger-profiler/src/lldb_dap.rs:428` | `/// Resolves NativeLib::LldbDap via [NativeLocator] and spawns lldb-dap.exe.` | Stale symbol and platform: `NativeLocator` is neither imported nor used (`resolve_from_manifest_or_cwd` is used), and the binary has no `.exe` on Linux. | rewrite |
| 15 | C3 | `domains/image/brush-engine/tests/structure.rs:4` | `// without introducing a parser dependency into this skeleton.` | Stale: `brush-engine` is a full 12-module crate, no longer a skeleton. | rewrite |
| 16 | C3 | `domains/dev/code-editor/tests/structure.rs:4` | `fn cargo_toml_has_no_dependencies_and_no_workspace()` | Misleading test name: the test actually permits 5 dependencies (`foundation`, `tree-sitter`, `tree-sitter-{rust,python,json}`). | rewrite |
| 17 | C3 | `domains/audio/audio-dsp/tests/structure.rs:9` | `fn check_manifest_only_foundation(manifest: &str)` | Stale helper name: actually allows `foundation`, `numerics`, and Linux `audio-device`. | rewrite |
| 18 | C3 | `domains/image/raster/README.md:4,16` | `groups/image/raster/ workspace member. This first brief provides the module ... paint will stamp strokes` | Stale `groups/` path and stale future-tense skeleton description. | rewrite |
| 19 | C3 | `domains/model/sculpting/reference/SUITE.md:4` | `Home: groups/model/sculpting (package = "sculpt", strict Rust std-only; empty [dependencies] and [dev-dependencies]).` | Stale `groups/` path and false `std`-only / empty-dependencies claim. | rewrite |
| 20 | C3 | `domains/model/rigging-tools/docs/CONTRACT.md:3` | `1. Strict std-only crate under projects/forge/groups/model/rigging-tools (ADR 0004 compliant).` | Stale `groups/` path and false `std`-only claim (depends on `animation-core`, `foundation`, `timeline`). | rewrite |
| 21 | C3 | `domains/model/procedural-geometry/docs/CONTRACT.md:1,4,5` | `projects/forge/groups/model/procedural-geometry ... groups/shell/nodegraph` | Stale `groups/` paths (`domains/model/procedural-geometry`, `platform/nodegraph`). | rewrite |
| 22 | C3 | `domains/dev/code-editor/README.md:9,14` | `Win32 Job Object containment ...` (and PowerShell-only run snippets) | Outdated platform docs: `supervisor.rs` also implements Unix process-group and Linux `PR_SET_PDEATHSIG` containment. | rewrite |
| 23 | C3 | `domains/image/brush-engine/docs/FORMAT.md:96,178-187` (and `scripts/gen_stroke_v1.py:2`) | `build/bin/broadsword.exe ... groups/image/brush-engine/scripts/gen_stroke_v1.py` | Stale `groups/` path and Windows `.exe` runner path. | rewrite |

### Suspicious-looking comments that should be KEPT
1. `domains/audio/audio-dsp/src/plugin.rs:2469` — `/// Stub for unsupported targets returning a clear unsupported error.` Looks like a C1 "stub" comment, but it lives inside `#[cfg(not(any(windows, unix)))]` and documents an intentional fail-closed compile-time fallback for targets without OS dynamic-library loading. **Keep.**
2. `domains/media/nle/src/file_variant.rs:291` (and `domains/audio/daw/src/project/media_take.rs:317`) — `/// Stable Rust exposes no file ID on Windows; the reparse-point open and the ...` Looks like a workaround rationalization, but it accurately documents a real Rust stdlib/Windows constraint and the exact TOCTOU mitigation invariant. **Keep** (and move alongside the shared helper in D28).
3. `domains/model/procedural-geometry/src/subdivision.rs:633` — `/// Warren's simplified Loop weight.` Contains "simplified", which can look like a shortcut, but "Warren's simplified weights" is the standard published literature name (Warren, 1995) for the Loop subdivision vertex mask (`3/(8n)` for `n > 3`). **Keep.**

## Notes
- **Unused `pollster` dependency in `domains/image/raster/Cargo.toml:11`:** `pollster` is declared in `domains/image/raster/Cargo.toml` and allowlisted in `domains/image/raster/tests/structure.rs:6-7`, but has zero imports anywhere in `domains/image/raster/src/` (`gpu_compose.rs` waits via `gpu::wait_idle`). Dropping this unused dep directly shrinks REPLACEMENT-PLAN row **R28** (`pollster`, P2, S, `replace-in-house`).
- **glTF 2.0 importers (mostly outside this slice):** `domains/image/texture-author/src/gltf_import.rs:26` cleanly delegates `.glb` parsing to `core/scene::gltf::import_glb`, whereas `platform/animation-core/src/gltf_import.rs` implements a separate standalone JSON + base64 glTF importer and `platform/model-import/src/{gltf,glb}.rs` is a third. Other slices covering `core/scene` and `platform/` should audit that triplication.
- **Cross-slice `tests/structure.rs` and `flat_toml` duplicates:** Eight additional `tests/structure.rs` files live in `core/`, `platform/`, and `domains/cad/`, and `domains/physics/rigid-body/src/settings.rs:318` plus three `native/build_bridge.py` scripts also hand-roll flat-TOML parsers; slices covering those areas should coordinate with D01 and D32.
- **Deprecated procedural character anatomy (`domains/model/character-assets`):** `domains/model/character-assets/src/lib.rs:4-6` formally deprecates `fit`, `head_eyes`, and `body` in favor of `open_human` `.glb`/`.vrm` ingestion; refactoring `character-assets`'s duplicated smoothing/welding/closest-point helpers (D25, D26) should be weighed against eventually retiring the deprecated procedural modules.
- **Read-only audit constraints:** No builds, tests, clippy runs, or git-state commands were executed; all findings are verified directly from source inspection at Forge commit `b72d6b27`.
