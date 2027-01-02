# Slice s13-cross-cutting: Cross-cutting project-wide patterns
Audited commit: forge b72d6b27 / broadsword main. Scope: all 101 crates, `scripts/`, `native/`, and `.github/` across the Forge worktree (`core/`, `platform/`, `domains/`, `host/`) plus Broadsword root (`crates/`, `scripts/`, `native/`, `clients/`, `bench/`, `.github/`; excluding `projects/`, `worktrees/`, and vendored third-party trees). Audited project-wide infrastructure patterns: config/TOML, JSON, serialization, hashing/checksums, Base64/hex, PRNGs, error handling, logging/tracing/profiling, concurrency, atomic writes, path canonicalization/sandboxing, dynamic library loading, file locking, time/clocks, test scratch/golden helpers, PNG I/O, CLI parsing, native SDK staging/bridge builders, CI workflows, and Python tooling helpers. Number of duplications found: 22.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---|---|---|---|---|---|
| D01 | Flat TOML & config file parsing | 5 approaches (30+ copies) | `foundation::flat_toml` (Rust); stdlib `tomllib` (Python) | M | med | yes | high |
| D02 | JSON parsing, value trees & string escaping | 6 approaches (10+ copies) | `foundation::json` (+ `json_form` for schemas); keep `broadsword::json` separate | M | med | yes | high |
| D03 | Structured serialization formats | 4 formats | `foundation::json_form` (human/script) + `foundation::serial` (binary/versioned); retire `rkyv`/`serde` per plan | L | high | yes | med |
| D04 | Non-cryptographic hashing (FNV-1a & CRC-32) | 5 approaches (25+ copies) | `foundation::hash` (promoted with table-driven CRC-32/CRC-32C + FNV-32) | M | low | yes | high |
| D05 | SHA-256 implementation across Forge & Broadsword | 2 Rust impls | Keep separate by repo boundary, or sync `foundation::sha256` into Broadsword if speed matters | S | low | no | low |
| D06 | Base64 encoding & decoding | 9 implementations | `foundation::base64_codec` | S | low | yes | high |
| D07 | Hexadecimal encoding & decoding | 12+ implementations | Promote `foundation::hex` (`encode` + `decode`) out of `foundation::sha256` | S | low | yes | med |
| D08 | Deterministic PRNGs (SplitMix64 & LCG) | 4 approaches (12+ copies) | `foundation::rng` (`SplitMix64` & `Rng`) | S | low | yes | med |
| D09 | Error handling conventions | 3 conventions (488 enum vs 761 String files) | Typed `pub enum *Error` on crate/module boundaries; `Result<_, String>` only in internal/CLI leaves | L | med | yes | high |
| D10 | Logging, diagnostics & span profiling | 4 logging + 2 profiling systems | `core/profiler` for spans; decide & wire one logging sink (retire unused `foundation::log` & `foundation::trace`) | M | low | yes | high |
| D11 | Concurrency, thread pools & future blocking | 4 patterns | `core/threads` for compute; `std::thread` for blocking I/O/OS; consolidate `pollster` | M | med | yes | med |
| D12 | Atomic file writes & safe replacement | 4 approaches (25+ copies) | Single `foundation::fs::write_atomic` (with symlink-safe & batch variant) | M | med | yes | high |
| D13 | Path canonicalization, `\\?\` stripping & path sandboxing | 3 approaches (60+ call sites) | `foundation::path` (`canonicalize`/`plain` + shared `normalize_rel_path`/`confine_under`) | M | med | yes | high |
| D14 | Dynamic library loading (`dynlib` vs raw OS FFI) | 2 implementations | `foundation::dynlib` (allow `editor-shell` to depend on zero-ext-dep `core/foundation`) | S | low | yes | med |
| D15 | File locking (OS locks vs lockfiles) | 3 implementations | OS advisory locks (`flock`/`LockFileEx`) where local-FS only; document lockfile trade-off for `asset-db` | M | med | yes | med |
| D16 | Time, clocks & UTC calendar formatting | 3 approaches (8+ copies) | Shared `foundation::time` (UTC formatter + monotonic clock trait); deduplicate Broadsword's `build.rs` vs `pause.rs` | S | low | yes | med |
| D17 | Test scratch/temp dirs & golden-image diffing | 3 temp-dir + 7 image-diff approaches | Shared `foundation` test-dir helper (`resolve_scratch_dir`) + single pixel/metric diff module | M | low | yes | high |
| D18 | PNG image encoding & decoding | 5 implementations | Consolidate on `platform/mediaio` (retiring `image` and hand-rolled codecs per replacement plan) | L | med | yes | high |
| D19 | Native SDK manifests, staging, bridge builders & locators | 4 overlapping layers + drifted copies | Single source of truth for `manifest.toml` & `native_deps.py`; shared bridge-builder helper; add `NativeLib::Sdl3` | M | high | yes | high |
| D20 | CI workflow structure & duplicated provisioning | 3 workflows with drifted Windows/FFmpeg/Kitchen_set steps | Composite actions / shared script for Windows staging; remove residual GPL `choco install ffmpeg` & Kitchen_set upload | S | high | no | high |
| D21 | CLI argument parsing | 3 hand-rolled patterns (22+ binaries) | Small shared zero-dep `foundation::cli` helper (or keep minimal for single-flag binaries) | M | low | yes | med |
| D22 | Broadsword Python tooling common helpers | 10+ copies across `scripts/` & `bench/` | Small shared `broadsword:scripts/_common.py` module (`repo_root`, `run_git`, `sha256_file`) | S | low | no | low |

## Findings

### D01: Flat TOML & config file parsing
- **Job:** Parse flat `key = value` (and single-level `[section]`) TOML configuration files without pulling in an external `toml` crate.
- **Implementations:**
  - A: `core/foundation/src/flat_toml.rs:1-672` - Strict flat TOML parser with `FlatTomlOptions`, `SectionPolicy`, typed `FlatTomlError` + 1-based line numbers, array/escape/duplicate/overflow checks; currently used by only 3 game files (`domains/game/game-runtime/src/world/input.rs:272`, `domains/game/game-runtime/src/world/net/settings.rs:57`, `domains/game/level-screen/src/settings.rs:136`).
  - B: `core/foundation/src/native.rs:483,544` - Separate, more lenient `parse_flat_toml` + `parse_toml_basic_string` right inside `foundation` for `forge.toml` / `broadsword.toml`.
  - C: 26+ hand-rolled `raw.lines().enumerate()` + `split_once('=')` parsers across Forge crates, e.g. `domains/sim/cfd/src/config.rs:51-95`, `domains/sim/{block-sim,fem,matrix-lang,multiphysics}/src/config.rs:49-50`, `domains/audio/daw/src/config.rs:51`, `domains/media/{compositor,motion-graphics,nle}/src/config.rs:50-55`, `domains/cad/{assemblies-drawings,brep-kernel,cam}/src/config.rs`, `domains/dev/code-editor/src/config.rs:197,436`, `domains/physics/rigid-body/src/settings.rs:318,1025`, `platform/audio-device/src/config.rs:247`, `host/desktop-studio/src/studio_settings.rs`.
  - D: `broadsword:crates/broadsword/src/config.rs:122,161` - `parse_flat` + separate `native_defaults_from_manifest` line scanner in Broadsword.
  - E: Three copy-pasted Python flat-TOML parsers (`platform/color/native/build_bridge.py:29`, `domains/cad/brep-kernel/native/build_bridge.py:58`, `core/scene/native/build_bridge.py:111`), even though Python 3.11+ stdlib `tomllib` is already used in `broadsword:scripts/stage_linux_native.py:39` and `scripts/native_deps.py`.
- **How they differ:** A rejects duplicate keys, control chars, non-finite floats, invalid escapes, and unknown sections with exact 1-based line diagnostics. C's 26+ ad-hoc loops silently overwrite duplicate keys (`BTreeMap::insert` in `cfd/src/config.rs:71`), mishandle `#` inside quoted strings, accept unquoted/partially-quoted floats (`trim_matches('"')` in `cfd/src/config.rs:82`), and enforce inconsistent size caps (64 KiB vs 1 MiB). B intentionally skips unknown value types differently from A. E re-implements TOML parsing in Python instead of calling `tomllib.loads`.
- **Pros/cons:** A: thorough validation, zero external deps, well-tested; slightly stricter for legacy files unless options are set. B: redundant with A inside the same crate. C: tiny locally, but 26 divergent parsers with silent duplicate-key overwrites and quote-escaping bugs. D: self-contained in Broadsword (which has 0 workspace/external deps). E: completely unnecessary given Python stdlib `tomllib`.
- **Recommended winner and why:** Standardize all Forge Rust config parsing on A (`foundation::flat_toml`, folding `foundation::native::parse_flat_toml` onto it with an explicit `FlatTomlOptions`), keep D self-contained in Broadsword (separate repo with 0 deps), and replace E with Python stdlib `tomllib`.
- **Migration effort:** M — migrate ~26 small `config.rs`/`settings.rs` files to call `foundation::flat_toml::parse` and replace 3 Python `_parse_flat_toml` functions with `tomllib.loads`.
- **Risk:** medium — stricter duplicate-key and comment/escape checks may reject sloppy test fixtures or existing user config files; validate against existing test suites during migration.
- **Crosses slice boundaries:** yes; touches core, platform, domains (audio, cad, dev, eda, game, image, media, model, physics, render, sim), and host.
- **Replacement-plan overlap:** none.

### D02: JSON parsing, value trees & string escaping
- **Job:** Parse RFC-8259 JSON, represent dynamic JSON trees, serialize compact/canonical JSON, and escape JSON strings.
- **Implementations:**
  - A: `core/foundation/src/json.rs:53,291,298,303` (`JsonValue`, `parse_json`, `parse_json_with_options`, `escape_json_string`, `to_json_compact`) + `core/foundation/src/json_form.rs:16` (`Form`/`Record` schema layer).
  - B: `core/scene/src/json.rs:4-36` - Separate std-only JSON parser/writer with `pub enum Value` (`Object(Vec<(String, Value)>)`, `MAX_DEPTH = 128`, preserves key order and duplicate keys).
  - C: `domains/dev/code-editor/src/json.rs:6-35` (re-declares a duplicate `pub enum JsonValue` and converts back/forth with `foundation::json::JsonValue`) + `core/agent-api/src/json.rs:160` (wrapper re-exporting `foundation::json::JsonValue`) + `domains/dev/debugger-profiler/src/dap.rs:271` (custom DAP JSON wrapper/writer).
  - D: `serde_json` (`platform/model-import/src/{gltf,glb,build,material,movement,picture,shape}.rs`, e.g. `gltf.rs:125`; `platform/ui/src/{theme,controls/dock,controls/curve,controls/ruler,controls/table}.rs`).
  - E: `broadsword:crates/broadsword/src/json.rs:36` (`pub enum J`, `parse`, `string`, `MAX_DEPTH = 64` — order-preserving, keeps raw number text for JSON-RPC `id` echo).
  - F: Five hand-rolled JSON string-escaping helpers duplicating `foundation::json::escape_json_string`: `host/desktop-studio/src/bridge_support.rs:1548`, `host/desktop-studio/src/session.rs:1316`, `host/desktop-studio/src/control_sim_bridge.rs:821`, `host/desktop-studio/src/dev_diagnostics_bridge.rs:2119`, `domains/sim/sim-studio/src/lib.rs:274`.
- **How they differ:** A stores objects in `BTreeMap` (deterministic canonical key ordering) and distinguishes `Int(i64)` vs `Float(f64)`. B uses `Vec<(String, Value)>` and `Number(f64)` only (no `i64` precision beyond 2^53). C duplicates the AST and allocates an extra conversion pass. D brings in `serde`/`serde_json`. E is Broadsword's standalone JSON-RPC parser preserving exact number tokens. F hand-rolls string escaping with varying control-character handling (`\b`/`\f` vs `\u00xx`).
- **Pros/cons:** A: deterministic, zero-dep, configurable strictness (`JsonOptions`), supports `i64` + `f64`, already shared by `json_form`. B: preserves duplicate/ordered keys (needed for glTF/USDA diagnostics?), but duplicates an entire RFC-8259 parser. C: pure boilerplate conversion. D: ergonomic derive macros, but external dep slated for replacement. E: tailored to MCP JSON-RPC in zero-dep Broadsword repo. F: pure copy-paste risk for subtle escaping bugs.
- **Recommended winner and why:** Standardize Forge on A (`foundation::json` + `foundation::json_form`), remove C's redundant `JsonValue` enum and all 5 copies of F immediately, migrate D per REPLACEMENT-PLAN R42/R43, and evaluate whether B (`core/scene/src/json.rs`) can be retired onto A (or if order-preservation is needed as an option). Keep E in Broadsword due to repo/dependency isolation and MCP raw-number-ID requirements.
- **Migration effort:** M — deleting F and C is S; migrating `core/scene` and `serde_json` consumers is M.
- **Risk:** medium — duplicate-key and numeric precision differences (`i64` vs `f64`) require differential tests on glTF/layout fixtures.
- **Crosses slice boundaries:** yes; touches core, platform (`model-import`, `ui`), domains (`dev`, `sim`), host (`desktop-studio`), and Broadsword.
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` rows R42 (`serde`, P3/M) and R43 (`serde_json`, P2/M).

### D03: Structured serialization formats
- **Job:** Persist and transfer structured data (scenes, assets, workspace layouts, network replication, project files) across disk and process boundaries.
- **Implementations:**
  - A: `core/foundation/src/serial.rs:12` - Canonical text (`bstext 1`) and binary (`BSBN`) formats with strict float canonicalization (`-0.0` rejected) and schema migration registry; used by `domains/game/game-runtime/src/replication.rs`, `host/desktop-studio/src/engineering_project.rs`, `host/desktop-studio/src/game_bundle_bridge.rs`.
  - B: `rkyv` 0.8.18 (`bytecheck`) in `core/asset-db/src/{codec,cache,catalog}.rs` - Zero-copy binary archives for fast 100k-asset catalog reopen.
  - C: `core/foundation/src/json_form.rs:16` - Bidirectional `Form`/`Record` schema-driven JSON that omits default values and auto-generates Luau type definitions.
  - D: `serde` + `serde_json` in `platform/ui/src/{controls/dock/layout.rs,theme.rs}` and `platform/model-import/src/*.rs`.
- **How they differ:** A provides a canonical text/binary pair with explicit schema version migrations; B optimizes read latency via zero-copy aligned byte buffers; C couples human-editable JSON to Luau scripting schemas; D uses proc-macro derive serialization for `egui_tiles`/UI layouts and glTF JSON.
- **Pros/cons:** A: deterministic, zero-dep, built-in migrations, but low adoption (only 3 production consumers). B: fast cold reopen, but external crate with strict archive version coupling. C: single-source-of-truth read/write/Luau-docs, very clean for authored files. D: convenient for `egui_tiles`, but duplicates persistence style.
- **Recommended winner and why:** Keep two intentional tiers — C (`foundation::json_form`) for human/script-authored JSON documents and A (`foundation::serial` / owned versioned binary) for compact binary/replicated/indexed state — while retiring B (`rkyv`) and D (`serde`) on the REPLACEMENT-PLAN timeline with old-file compatibility gates.
- **Migration effort:** L — requires format-compatibility migration tests for saved Studio layouts and `asset-db` caches.
- **Risk:** high — breaking saved user workspaces or asset caches if versioned readers aren't preserved.
- **Crosses slice boundaries:** yes; core (`foundation`, `asset-db`), platform (`ui`, `model-import`), domains (`game`), host (`desktop-studio`).
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` rows R35 (`rkyv`, P2/L), R42 (`serde`, P3/M), R43 (`serde_json`, P2/M), RW2/RW3.

### D04: Non-cryptographic hashing & checksums (FNV-1a & CRC-32)
- **Job:** Compute deterministic non-cryptographic hashes (FNV-1a 32/64) and IEEE CRC-32 checksums for content fingerprints, ZIP/PNG/3MF framing, deterministic test checksums, and schema IDs.
- **Implementations:**
  - A: `core/foundation/src/hash.rs:6,19,32,48,54,113` - `crc32` (bitwise IEEE), `adler32`, `fnv1a64`, `fnv1a64_update`, `Fnv1a64Hasher`, `sum128` (wyhash-style 128-bit fast sum).
  - B: `core/reflect/src/fnv1a.rs:15-150` (`fnv1a_32`, `fnv1a_64`, `fnv1a_64_lazy_mod`) and `core/reflect/src/crc32.rs:9-26` (table-driven IEEE + Castagnoli CRC-32C).
  - C: `core/reflect/src/schema.rs:20,93` - A *second* independent `fnv1a64` implementation inside the same `core/reflect` crate!
  - D: 20+ ad-hoc inline FNV-1a loops hardcoding `0xcbf2_9ce4_8422_2325` or `0x811c_9dc5` in `src/` files: `domains/cad/brep-kernel/src/fixtures.rs:398`, `domains/game/game-runtime/src/{physics.rs:403,play/scenery.rs,world/plants.rs}`, `domains/game/project-screen/src/previews.rs:99`, `domains/media/motion-graphics/src/scene.rs:880`, `domains/media/nle/src/render_queue.rs:74`, `domains/physics/crash-sim-core/src/solver.rs:295`, `domains/render/adaptive-render/src/lib.rs:3659,3675`, `domains/render/path-tracer/src/usd_rt.rs:353`, `domains/sim/cfd/src/lattice_boltzmann.rs:927`, `platform/editor-shell/src/paint.rs:62`, `platform/game-audio/src/events.rs:1919`, `platform/game-physics/src/world.rs:1030`, `platform/gpu/src/reference.rs:19`, `platform/navigation/src/kept.rs:35`, `platform/nodegraph/src/eval.rs:555`, `host/desktop-studio/src/{viewport.rs:686,media_workspace.rs:824}`, plus `broadsword:crates/broadsword/examples/transport_bench.rs:79` and 10+ bench examples.
  - E: Three ad-hoc inline CRC-32 implementations outside `foundation`/`reflect`: `core/agent-api/src/asset_gen/provider.rs:894`, `host/agent-model/src/threemf.rs:49`, `host/desktop-studio/src/geo_real_import.rs:5154`.
- **How they differ:** `foundation::hash::crc32` is bitwise (slow on large buffers), whereas `reflect::crc32` is lookup-table accelerated and also supports CRC-32C. `reflect::fnv1a` adds 32-bit FNV-1a and lazy-mod; `foundation::hash` only has 64-bit FNV-1a + streaming `Fnv1a64Hasher`. Inline loops risk typo'd primes/offsets and duplicate boilerplate across 25+ files.
- **Pros/cons:** A: L0 location available to every Forge crate, includes streaming `Fnv1a64Hasher` and `sum128`, but lacks table-driven CRC-32 and `fnv1a32`. B: faster table-driven CRC-32 + Castagnoli + `fnv1a_32`, but lives in `core/reflect` instead of `foundation`. C/D/E: pure duplication.
- **Recommended winner and why:** Promote B's table-driven CRC-32/CRC-32C and `fnv1a32` into A (`foundation::hash`), have `core/reflect` re-export/delegate to `foundation::hash` (deleting `schema.rs`'s duplicate too), and replace D and E across Forge with `foundation::hash::{fnv1a64, Fnv1a64Hasher, crc32}`.
- **Migration effort:** M — straightforward mechanical replacement across ~25 files with zero semantic change (exact same standard vectors).
- **Risk:** low — deterministic bit-exact functions easily verified by existing unit tests.
- **Crosses slice boundaries:** yes; core, platform, domains, host.
- **Replacement-plan overlap:** none.

### D05: SHA-256 implementation across Forge & Broadsword
- **Job:** Compute FIPS 180-4 SHA-256 digests and lowercase hex strings without external crypto crates.
- **Implementations:**
  - A: `core/foundation/src/sha256.rs:5,20,111,128,136` - Incremental `Sha256Hasher`, streaming `sha256_reader`, one-shot `sha256`/`sha256_hex`, with x86-64 SHA-NI hardware instruction acceleration.
  - B: `broadsword:crates/broadsword/src/task.rs:287-360` - Pure-Rust scalar one-shot `pub fn sha256_hex(data: &[u8]) -> String` duplicating the FIPS 180-4 round constants and compression loop.
- **How they differ:** A supports incremental/streaming hashing and x86-64 SHA-NI acceleration; B is scalar and one-shot only (sufficient for small task-brief files in Broadsword).
- **Pros/cons:** A: fast, streaming, reusable across all of Forge. B: avoids coupling the Broadsword harness repo to the Forge workspace (`broadsword` intentionally has 0 external/workspace dependencies).
- **Recommended winner and why:** Keep both, on purpose — Forge and Broadsword are separate repositories and `broadsword` intentionally has zero crate dependencies. Within Forge, all callers (`host/agent-model`, `host/desktop-studio`, etc.) already funnel cleanly through `foundation::sha256`.
- **Migration effort:** S — none required unless Broadsword begins hashing large artifacts (in which case copy A's streaming API).
- **Risk:** low — both pass NIST test vectors (`broadsword:crates/broadsword/src/task.rs:948`).
- **Crosses slice boundaries:** no (boundary is Forge vs Broadsword repo).
- **Replacement-plan overlap:** none.

### D06: Base64 encoding & decoding
- **Job:** Encode/decode RFC 4648 Base64 and Base64url byte payloads (glTF data URIs, HTTP adapters, project documents, session tokens, nodegraph serialization).
- **Implementations:**
  - A: `core/foundation/src/base64_codec.rs:15-120` - Strict RFC 4648 Standard & UrlSafe codec, configurable `Padding` (`Required`, `Omit`, `Optional`), canonical trailing-bit check, typed `Base64Error`, zero `unsafe`.
  - B: `core/agent-api/src/asset_gen/adapters/http.rs:27,428,457` (`base64_encode`, `base64_decode`).
  - C: `platform/animation-core/src/gltf_import.rs:53` (`decode_base64`).
  - D: `domains/media/compositor/src/nodegraph_bridge.rs:1576` (`B64U_ENC` URL-safe encoder).
  - E: `domains/physics/crash-sim-io/src/gltf_export.rs:993` (inline Standard encoder).
  - F: `host/agent-model/src/asset_gen_tools.rs:81,1787,1836` (`base64_encode`, `base64_decode`).
  - G: `host/desktop-studio/src/session.rs:683-701` (`encode_base64`, `decode_base64`).
  - H: `host/desktop-studio/src/project_docs/image_doc.rs:94,1003` (`encode_base64`).
  - I: `host/desktop-studio/src/project_docs/media_ws.rs:2122-2147` (`encode_base64`, `decode_base64` with `max_bytes` bound).
- **How they differ:** A strictly enforces RFC 4648 §3.5 canonical trailing bits, rejects whitespace and mixed alphabets, and supports both Standard and UrlSafe; B–I have inconsistent padding/whitespace/non-canonical-bit leniency, and I adds an output-size cap (`max_bytes`) that A does not yet provide directly as a helper.
- **Pros/cons:** A: single audited, strict, zero-dep implementation at L0. B–I: 8 redundant copies with inconsistent malformed-input handling and security surface.
- **Recommended winner and why:** Standardize on A (`foundation::base64_codec`), adding a tiny bounded-output convenience wrapper (`decode_bounded(..., max_bytes)`) so `media_ws.rs` can drop its copy cleanly too.
- **Migration effort:** S — replace 8 call sites (~300 lines deleted total).
- **Risk:** low — verify if any glTF/HTTP caller relies on ignoring embedded whitespace in third-party inputs before switching to strict decode.
- **Crosses slice boundaries:** yes; core, platform, domains (`media`, `physics`), host (`agent-model`, `desktop-studio`).
- **Replacement-plan overlap:** none.

### D07: Hexadecimal encoding & decoding
- **Job:** Convert byte slices to/from lowercase hexadecimal strings.
- **Implementations:**
  - A: `core/foundation/src/sha256.rs:100` (`pub fn bytes_to_hex(bytes: &[u8]) -> String`) — encode-only, nested inside the `sha256` module, with no `hex_decode`.
  - B: 10+ hand-rolled `const HEX: &[u8; 16] = b"0123456789abcdef"` encoders: `core/reflect/src/schema.rs:31` (`hex16_bytes`), `core/scene/src/json.rs:343`, `core/live-link/src/level_document/text.rs:631`, `domains/dev/debugger-profiler/src/demangle.rs:147`, `domains/game/game-runtime/src/world/memory.rs:404`, `platform/editor-shell/src/layout_file.rs:173`, `platform/editor-shell/src/mru.rs:516`, `host/desktop-studio/src/physics_sandbox_bridge.rs:848`, `host/desktop-studio/src/project_docs/image_doc.rs:709`, `host/desktop-studio/src/project_docs/media_ws.rs:2084`.
  - C: Hand-rolled hex decoders: `platform/editor-shell/src/layout_file.rs:180` (`decode_hex`), `host/desktop-studio/src/project_docs/audio_daw.rs:882` (`decode_hex`).
- **How they differ:** A is buried inside `sha256` so developers miss it and lack a matching decoder; B/C reimplement nibble conversion with varying error handling (case-sensitivity, odd-length checks).
- **Pros/cons:** A: already in `foundation`, but poorly discoverable and incomplete (no decode). B/C: scattered duplication.
- **Recommended winner and why:** Expose a dedicated `foundation::hex` module (`encode`, `encode_into`, `decode` with typed `HexError`, re-exported from `foundation::sha256::bytes_to_hex` for compatibility) and migrate B/C.
- **Migration effort:** S — small new module in `foundation` + mechanical call-site cleanup.
- **Risk:** low — trivial pure functions with exact unit tests.
- **Crosses slice boundaries:** yes; core, platform, domains, host.
- **Replacement-plan overlap:** none.

### D08: Deterministic PRNGs
- **Job:** Generate deterministic, cross-platform, seeded pseudo-random numbers for audio cues, simulation, procedural generation, chunking tables, and tests.
- **Implementations:**
  - A: `core/foundation/src/rng.rs:5,36` - `SplitMix64` and `Rng` (`Xoshiro256++`) with `next_u64`, `next_f64_unit`, `next_f32_unit`, `range_f64`, `range_f32`, `gen_range_usize`.
  - B: `platform/game-audio/src/cue.rs:14-44` - `pub struct DeterministicRng` — an exact line-for-line reimplementation of `SplitMix64` with `next_u64`, `next_f32`, `range_f32`.
  - C: Inline `SplitMix64` steps (`0x9e37_79b9_7f4a_7c15`): `core/asset-db/src/cdc.rs:34` (`const fn splitmix64_step` for compile-time Gear table), `core/asset-db/src/graph.rs:26` (`MixHasher`), `core/numerics/src/nedo/pilot.rs:1549`, `platform/decals/src/mark.rs:100`.
  - D: Hand-rolled 64-bit Knuth MMIX LCG (`6364136223846793005`): `domains/eda/eda-pcb/src/netlist_partition.rs:337` (`struct Lcg(u64)`), `platform/game-physics/bench/scene.rs:153` (`struct Lcg(u64)`), `domains/render/render/src/raster.rs:573`, `platform/audio-device/src/synthetic.rs:114`, `domains/game/game-runtime/src/play.rs:1316`, `core/live-link/src/studio_bridges.rs:294`, `host/desktop-studio/src/providers/studio_workflows.rs:922`.
- **How they differ:** A provides both `SplitMix64` (fast 64-bit state, good statistical quality) and `Xoshiro256++` (256-bit state). B duplicates `SplitMix64` identically (with `Copy` derived, whereas `foundation::rng::SplitMix64` only derives `Clone`). C uses `const fn` where compile-time table generation is needed (`cdc.rs:34`). D uses an LCG whose low bits have notorious short periods (and `play.rs:1316`/`studio_bridges.rs:294` take `% 1000` directly on the low bits!).
- **Pros/cons:** A: well-tested, strong statistical properties, already in L0; just needs `Copy` on `SplitMix64` and `const fn step`. B/D: duplicated code and weaker statistical quality on LCG low bits.
- **Recommended winner and why:** Standardize on A (`foundation::rng::SplitMix64` with `Copy` + `const fn next_u64` / `step` and `foundation::rng::Rng`), replacing B and D (note: preserve pinned deterministic golden sequences where changing PRNG output would break golden assertions without explicit re-baselining).
- **Migration effort:** S — add `Copy` + `next_f32_unit`/`range_f32` to `SplitMix64` and migrate callers.
- **Risk:** low — except any test asserting exact golden output of an LCG sequence, which should be checked before replacing.
- **Crosses slice boundaries:** yes; core, platform, domains, host.
- **Replacement-plan overlap:** none.

### D09: Error handling conventions
- **Job:** Report, propagate, and match recoverable errors across workspace crates and Broadsword.
- **Implementations:**
  - A: Typed `pub enum *Error` implementing `Display` + `std::error::Error` (zero `thiserror`/`anyhow` anywhere in either repo): **488 files** in Forge (e.g. `core/foundation/src/json.rs:9`, `core/foundation/src/flat_toml.rs:54`, `core/foundation/src/serial.rs:24`, `host/desktop-studio/src/bridge_support.rs:479`) and **3 files** in Broadsword (`broadsword:crates/broadsword/src/error.rs:6`).
  - B: Untyped `Result<T, String>` in public functions: **761 files** in Forge and **30 files** in Broadsword — and **32+ Forge crates mix BOTH conventions inside the same crate**:
    - Inside `core/foundation`: `json.rs:298` returns `Result<JsonValue, JsonError>` while `json_form.rs:16` returns `Result<Self, String>`.
    - Inside `host/desktop-studio`: `bridge_support.rs:479` returns `BridgeSupportResult<()>` (`BridgeSupportError`), while `path_requests.rs:991`, `daw_workspace.rs` (25 pub fns), `document_undo.rs` (24 pub fns), `cad_workspace.rs` (21 pub fns), `eda_board_doc.rs` (20 pub fns), `engineering_project.rs` (17 pub fns) return `Result<_, String>`.
    - Inside `broadsword`: `broadsword:crates/broadsword/src/error.rs` defines a rich typed `Error` + `InputError`, yet `task.rs:113,213,235,379`, `lock.rs:44`, `cargo_target.rs:45`, `buildsrc/prepare_step.rs:12`, `sys/linux_memory.rs:11`, `job.rs:192` all return `Result<_, String>`.
  - C: `Box<dyn std::error::Error>` (64 files across Forge + Broadsword, mostly examples, binaries, and tests).
- **How they differ:** A preserves structured error variants, `source()` chains, and programmatic matching (`ErrorKind`, exit codes, retryability). B collapses all causes into prose strings, forcing callers to either match substrings (fragile! e.g. `platform/audio-device/tests/playback.rs:201` checking `"set FORGE_SDL3_DIR"`) or lose root-cause structure. C erases type at binary/example boundaries.
- **Pros/cons:** A: strong contracts, clean `From` conversions, machine-checkable error classes; slightly more boilerplate without `thiserror` (which is intentionally excluded). B: zero boilerplate, fast to write, but breaks caller error classification and encourages substring assertions. C: fine for `main()`/examples.
- **Recommended winner and why:** Standardize on A (typed domain error enums implementing `std::error::Error`) for all library crate public APIs and Broadsword core modules (`task`, `lock`, `cargo_target`, `buildsrc` should return `crate::error::Result`), while allowing B (`Result<_, String>`) or C (`Box<dyn Error>`) only at top-level CLI/example/UI display boundaries (and `json_form` path-annotated parse errors, or wrap them in a `JsonFormError` struct).
- **Migration effort:** L — incremental per-crate migration; Broadsword internal consolidation is S–M, Forge-wide public API cleanup is L.
- **Risk:** medium — changing public return types ripples to callers and tests.
- **Crosses slice boundaries:** yes; spans every slice in Forge and Broadsword.
- **Replacement-plan overlap:** none (deliberate zero-external-dep policy excludes `thiserror`/`anyhow`).

### D10: Logging, diagnostics & span profiling
- **Job:** Emit structured runtime log/diagnostic events and record scoped CPU/GPU timing spans.
- **Implementations:**
  - *Logging:*
    - A: `core/foundation/src/log.rs:6,25,57` (`Logger`, `Level`, `LogRecord`, `LogSink`, `MemorySink`) — **0 production callers** in Forge `src/`! Only referenced in `core/foundation/tests/trace.rs:1` and `core/foundation/examples/frame_trace.rs:7`.
    - B: External `log` 0.4.35 crate (dev-dependency in `platform/gpu` only: `platform/gpu/tests/ray_query_sync.rs:22` `ValidationLogger`, `platform/gpu/examples/mixed_geometry.rs:10` `GpuLogger` — needed to capture `wgpu` validation logs).
    - C: Ad-hoc `eprintln!` diagnostics in **49 Forge `src/` files** and **19 Broadsword `src/` files** (e.g. `broadsword:crates/broadsword/src/pause.rs:118`), plus crate-local log types (`platform/game-script/src/host.rs:238` `LogLevel`, `host/agent-model/src/session.rs:91` `LogEntry`, `host/desktop-studio/src/session.rs:1201` `LatencyCsvLogger`).
  - *Span profiling / tracing:*
    - D: `core/foundation/src/trace.rs:1-198` - Thread-local Chrome Trace Event JSON spans (`trace::span`, `trace::scope`, `trace::record_event`) — **0 callers outside `core/foundation`** (only `core/foundation/tests/trace.rs` and `examples/{frame_trace,trace_overhead,view_trace}.rs`).
    - E: `core/profiler/src/lib.rs:1-35` - Tracy-backed + in-process `sums` mode (`profiler::zone!`, `profiler::open!`, `profiler::plot!`, `profiler::frame()`, `profiler::follow_memory!()`, `GpuPass`) — actively used in **27 Forge `src/` files** (`host/studio/src/main.rs:34,243`, `platform/gpu/src/scene/{renderer,bounce/mod,loading,plants,model,timing}.rs`, `platform/ui/src/app.rs:347`, `platform/navigation/src/{mesh,crowd}.rs`, `platform/game-physics/src/world.rs:876`).
- **How they differ:** `foundation::log` requires explicit `Logger` dependency injection (no global/stderr sink), explaining why nothing adopted it; `eprintln!` is unstructured and unfilterable. `foundation::trace` exports Chrome JSON using an atomic enable flag + TLS buffers, while `core/profiler` compiles to zero overhead when features are off and supports both live Tracy and offline `sums` aggregation.
- **Pros/cons:** `core/profiler`: actively maintained, zero-cost when off, supports GPU passes and memory tracking. `foundation::trace` & `foundation::log`: dead/unused code in production creating confusion about which API to use. `log` dev-dep in `gpu`: necessary bridge to `wgpu`'s `log` facade.
- **Recommended winner and why:** Standardize span profiling on E (`core/profiler`) and either remove unused `foundation::trace` (or fold Chrome-JSON export into `core/profiler` if still wanted). For logging, keep B as the `wgpu` dev-dep bridge, decide whether to add a global/stderr sink to `foundation::log` or delete it so agents don't build against dead infrastructure, and route structured host diagnostics through one chosen sink.
- **Migration effort:** M — retiring dead `foundation::trace`/`foundation::log` is S; replacing ad-hoc `eprintln!` across 49+ files with structured logging is M.
- **Risk:** low — `foundation::log` and `foundation::trace` have zero production callers.
- **Crosses slice boundaries:** yes; core, platform, domains, host.
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` rows R19 (`log`, keep-for-now) and R46 (`tracy-client`, keep-for-now).

### D11: Concurrency, thread pools & future blocking
- **Job:** Run parallel CPU compute work, execute background tasks, and block synchronously on `wgpu` async futures.
- **Implementations:**
  - A: `core/threads/src/lib.rs:1-30` (`Pool::shared`, `Pool::beside`, `spawn_beside`, `TaskGraph`, backed by `rayon` + `num_cpus`) — used across **174 Forge files**.
  - B: Custom hand-rolled work queues / thread pools bypassing `core/threads`:
    - `domains/dev/semantic-index/src/threads.rs:15` - `in_order` custom `thread::scope` + `sync_channel` + `Arc<Mutex<Receiver>>` worker pool (uses 8 MiB stack size for deep recursive AST walks).
    - `host/desktop-studio/src/background_jobs.rs:485` - `BackgroundComputePool` custom `VecDeque` queue + on-demand `thread::spawn` workers with cancellation and window-lifetime inheritance.
    - `domains/game/game-editor/src/session/{laid.rs:14,navigation.rs:52}`, `platform/game-audio/src/stream.rs:546`, `platform/script-check/src/service.rs:205` - Dedicated long-lived background `Worker` threads.
  - C: Raw `std::thread::spawn` (52 Forge `src/` files, 7 Broadsword `src/` files) and `std::thread::scope` (45 Forge `src/` files).
  - D: `pollster::block_on` in **14 Forge files** (`platform/gpu/src/{lib,clean_net,compute_rt,nedo_compute,presenter,ray_query,scene/renderer}.rs`, `domains/physics/soft-body/src/nedo_backend.rs:1517`), with **two resolved major versions** in `Cargo.lock` (`0.4.0` direct in 6 crates + `1.0.3` transitive via `rfd`).
- **How they differ:** `core/threads` explicitly separates frame-critical compute (`Pool::shared`) from long background compute (`Pool::beside`) and enforces physical-core sizing + `FORGE_THREADS` override. `semantic-index/src/threads.rs` spawns `available_parallelism()` threads directly (ignoring `FORGE_THREADS` and physical-core sizing, though justified by 8 MiB stack requirement). `BackgroundComputePool` spawns OS threads per job up to a cap with cancellation semantics not present in `threads::Pool`. `pollster` is duplicated across two major versions.
- **Pros/cons:** A: centralized oversubscription control and deterministic ordering; lacks configurable stack size and cancellation handles. B: solves stack-size (`semantic-index`) and job-cancellation (`desktop-studio`) gaps, but risks CPU oversubscription alongside `Pool::shared`. D: tiny dependency, slated for in-house replacement in R28.
- **Recommended winner and why:** Standardize CPU parallel compute on A (`core/threads`), extending `core/threads` if needed (e.g. configurable stack size or cancellable `beside` handle so `semantic-index` and `BackgroundComputePool` respect `FORGE_THREADS` and physical-core limits). Keep raw `std::thread` strictly for blocking I/O, device/audio callbacks, and OS/subprocess waits (as `core/threads/src/lib.rs:10` already documents). Replace `pollster` with a single tiny owned `block_on` in `platform/gpu` (or `core/threads`) per R28.
- **Migration effort:** M — `block_on` replacement is S; unifying custom worker pools with `core/threads` is M.
- **Risk:** medium — thread-pool changes can cause deadlocks (nested Rayon pools), stack overflows (`semantic-index`), or missed future wakes (`block_on`).
- **Crosses slice boundaries:** yes; core, platform, domains, host.
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` rows R23 (`num_cpus`, P2/M), R28 (`pollster`, P2/S), R31 (`rayon`, P2/L), RW2.

### D12: Atomic file writes & safe replacement
- **Job:** Write files atomically (write to sibling temp file, flush/sync, rename into place, clean up temp file on error) so partial writes never corrupt state.
- **Implementations:**
  - A: `host/desktop-studio/src/bridge_support.rs:479,488` - `atomic_write` / `atomic_write_with` (unique sibling temp file + `sync_all` + `rename` + cleanup on error).
  - B: **16 copy-pasted batch writers** (`write_artifacts_atomically` / `write_files_atomically`) across `host/desktop-studio/src/`: `adaptive_render_bridge.rs:1784`, `cad_fem_bridge.rs:2092`, `crash_io_bridge.rs:1777`, `crash_race_bridge.rs:2268`, `crash_telemetry_bridge.rs:1376`, `daw_mixdown_bridge.rs:1940`, `dcc_lod_bridge.rs:2066`, `destruction_fracture_bridge.rs:2005`, `eda_cad_thermal_bridge.rs:2989`, `fluid_sim_bridge.rs:2445`, `gis_cam_bridge.rs:1678`, `image_color_sheet_bridge.rs:2168`, `nle_delivery_bridge.rs:1676`, `pbr_texture_bridge.rs:1028`, `sculpt_path_tracer_bridge.rs:1664`, `sim_matrix_sweep_bridge.rs:1380`.
  - C: **7 additional single-file atomic writers** inside `host/desktop-studio/src/` alone (`path_requests.rs:991,1010`, `asset_lineage_bridge.rs:2557,2630`, `audio_spectral_bridge.rs:1985`, `iw6_script.rs:178`, `material_graph.rs:370`, `media_delivery/deliver.rs:1774`, `studio_settings.rs:174`) plus **5 more across other Forge crates** (`core/asset-db/src/store.rs:522`, `domains/game/crash-race/src/save.rs:335`, `domains/game/game-editor/src/habit/project.rs:461`, `domains/model/procedural-geometry/src/asset.rs:256`, `domains/render/render/examples/capture_swatch.rs:195`). Overall, `fs::rename` is called directly in **90 Forge `src/` files**.
  - D: `broadsword:crates/broadsword/src/buildsrc/kept.rs:123,201` (`atomic_tmp`, `copy_atomic`), `broadsword:crates/broadsword/src/buildsrc/mainbins.rs:316` (`write_atomic`), `broadsword:crates/broadsword/src/record.rs` (separate atomic temp+rename writers in Broadsword).
- **How they differ:** Crucial correctness differences exist across copies! `crash-race/src/save.rs:324-336` uses a *fixed* `<name>.tmp` filename (races if two processes/threads save concurrently), whereas `asset-db/src/store.rs:539` and `bridge_support.rs:488` use PID + atomic sequence counters. `path_requests.rs:991` and `game-editor/src/habit/project.rs:461` refuse symlinks in parent components and enforce `allow_overwrite`, whereas simpler copies (`studio_settings.rs:174`, `iw6_script.rs:178`) do not. Some call `sync_all()`, others skip it.
- **Pros/cons:** `bridge_support` + `path_requests`: hardened, unique temp names, cleanup on error, symlink checks — but trapped inside `host/desktop-studio` (L3) where L0/L1/L2 crates cannot reuse them. 25+ separate copies guarantee bug fixes (Windows rename semantics, symlink safety, temp-name collisions) never reach all callers.
- **Recommended winner and why:** Promote one hardened `atomic_write` / `atomic_write_with` / `atomic_write_batch` module into `core/foundation/src/path.rs` (or `core/foundation/src/fs.rs`, right beside `rename_folder`), with options for `sync`, `allow_overwrite`, and `reject_symlinks`. Replace all 22+ `desktop-studio` copies and the 5 crate-local copies in Forge. Consolidate Broadsword's 3 internal atomic writers into one helper inside `broadsword`.
- **Migration effort:** M — write one canonical L0 helper with full Windows/Unix tests, then replace ~25 call sites.
- **Risk:** medium — Windows `fs::rename` replacement semantics (read-only target, open handles, sharing violations) and symlink-rejection tests must be preserved on every migrated caller.
- **Crosses slice boundaries:** yes; core, domains, host, Broadsword.
- **Replacement-plan overlap:** none.

### D13: Path canonicalization, `\\?\` stripping & path sandboxing
- **Job:** Canonicalize filesystem paths without leaking Windows `\\?\` verbatim prefixes, normalize relative paths, and confine paths under a sandbox root without `..` or symlink escape.
- **Implementations:**
  - A: `core/foundation/src/path.rs:11,29,95` (`canonicalize`, `Canonical::canonical`, `plain`, `plain_windows`) — handles Windows `\\?\` stripping safely with the 248 UTF-16 length threshold and Win32 reserved device names (`CON`, `NUL`, `COM1`, etc.); used in **80 Forge `src/` files**.
  - B: Direct `std::fs::canonicalize` / `Path::canonicalize` bypassing `foundation::path::canonicalize` in **48 Forge `src/` files**, PLUS a separate hand-rolled `strip_windows_verbatim_path` in `platform/editor-shell/src/plugin_dll.rs:83`!
  - C: Path normalization & relative-path confinement duplicated across:
    - `core/foundation/src/native.rs:662` (`resolve_under_root`)
    - **7 copies** of `normalize_path` inside `host/desktop-studio/src/`: `adaptive_render_bridge.rs:1592`, `daw_mixdown_bridge.rs:1771`, `destruction_fracture_bridge.rs:1790`, `eda_cad_thermal_bridge.rs:2783`, `gis_cam_bridge.rs:1463`, `nle_delivery_bridge.rs:1490`, `project_docs/artifact_index.rs:127`
    - **4 copies** of `validate_rel_path` across `domains/model/procedural-geometry/src/config.rs:71`, `domains/model/sculpting/src/config.rs:61`, `domains/physics/destruction/src/config.rs:66`, `domains/render/path-tracer/src/config.rs:88`.
- **How they differ:** A preserves `\\?\` for long paths (>= 248 UTF-16 units) and Win32 device names (`NUL.rs`, trailing space/dot); `editor-shell/src/plugin_dll.rs:83` strips `\\?\` without checking reserved device names or length; the 48 direct `std::fs::canonicalize` callers leak `\\?\` on Windows (causing path-equality bugs when compared against `foundation::path::canonicalize` paths!). The 11 `normalize_path`/`validate_rel_path` copies vary in how they treat backslashes, drive prefixes, NUL bytes, and symlinks.
- **Pros/cons:** A: well-tested, Windows-correct, already in L0. B/C: Windows parity hazards and copy-pasted security-sensitive path checks.
- **Recommended winner and why:** Standardize all canonicalization in Forge on A (`foundation::path::canonicalize` / `.canonical()`), and promote `normalize_rel_path` + `confine_under_root` into `foundation::path` so `native.rs`, the 4 domain `config.rs` files, and the 7 `desktop-studio` bridges share one audited implementation.
- **Migration effort:** M — swap 48 `canonicalize` calls and deduplicate 11 normalization/confinement helpers.
- **Risk:** medium — security-sensitive path confinement; preserve all symlink/traversal regression tests.
- **Crosses slice boundaries:** yes; core, platform, domains, host.
- **Replacement-plan overlap:** none.

### D14: Dynamic library loading (`dynlib` vs raw OS FFI)
- **Job:** Load native shared libraries (`.dll` / `.so` / `.dylib`) at runtime with hardened search flags (`LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` on Windows; `RTLD_NOW | RTLD_LOCAL` on Unix) and resolve symbols safely.
- **Implementations:**
  - A: `core/foundation/src/dynlib.rs:55,584,610` (`DynLib::open_path`, `open_in_dir`, `open_system_library`) — used across `core/foundation/src/plugin.rs:151`, `core/scene/src/usd_backend.rs:747,975`, `domains/audio/audio-dsp/src/plugin.rs:912`, `platform/window-input/src/linux/sdl3.rs:10`, `platform/color`, `domains/cad/brep-kernel`, etc.
  - B: `platform/editor-shell/src/plugin_dll.rs:75-80,237,386-388,514` — full 738-line duplicate implementing raw `extern "system" { fn LoadLibraryExW ... }`, `extern "C" { fn dlopen ... }`, `strip_windows_verbatim_path`, and error mapping.
- **How they differ:** Behaviorally they aim to mirror each other (the module doc at `plugin_dll.rs:4-6` explicitly notes it mirrors `foundation::dynlib::DynLib`), but B carries its own `unsafe` FFI bindings and a weaker `strip_windows_verbatim_path` (missing `foundation::path::plain`'s 248-char / reserved-device-name checks).
- **Pros/cons:** A: single audited `unsafe` OS loader used everywhere else in Forge. B: duplicates ~300 lines of `unsafe` FFI solely because `platform/editor-shell/Cargo.toml:6` has an empty `[dependencies]` section enforced by `editor-shell/tests/structure.rs`.
- **Recommended winner and why:** Standardize on A (`foundation::dynlib`). Relax `editor-shell`'s `tests/structure.rs` check from "0 dependencies" to "0 external dependencies (L0 `foundation` permitted)", which still obeys Forge's 4-layer DAG (`platform/*` may use `core/*`) and eliminates duplicated `unsafe` OS FFI, `strip_windows_verbatim_path`, and hex helpers in `editor-shell`.
- **Migration effort:** S — add `foundation = { path = "../../core/foundation" }` to `platform/editor-shell/Cargo.toml`, update `tests/structure.rs`, and delegate `plugin_dll.rs` to `DynLib`.
- **Risk:** low — identical OS flags and symbol-loading semantics, well-covered by `editor-shell` plugin tests.
- **Crosses slice boundaries:** yes; `core/foundation` and `platform/editor-shell`.
- **Replacement-plan overlap:** none.

### D15: File locking (OS advisory locks vs lockfile creation)
- **Job:** Serialize concurrent multi-process access to shared directories/stores (build dirs, asset catalogs, SDK staging).
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/lock.rs:18-190` - OS-level kernel advisory locks (`flock` on Unix / `LockFileEx` on Windows) with bounded polling timeout; kernel automatically releases the lock on process crash.
  - B: `core/asset-db/src/lock.rs:16,50-245` - `AdvisoryFileLock` using `OpenOptions::create_new(true)` lockfiles containing PID + `UNIX_EPOCH` ms metadata and heuristic stale-lock expiry/breaking.
  - C: `broadsword:scripts/chores/locking.py` (`bs_lock`) - Python OS lock wrapper (`fcntl.flock` / `msvcrt`) used by `broadsword:scripts/stage_linux_native.py:43` and chores scripts.
- **How they differ:** A and C rely on kernel-managed locks (immune to stale locks after `SIGKILL`/power loss, no clock-skew hazards), whereas B uses `O_CREAT | O_EXCL` lockfiles with wall-clock age heuristics (vulnerable to false stale breaking under slow I/O or clock jumps, and leaves stale `.lock` files on crash until timeout).
- **Pros/cons:** A/C: crash-safe, zero stale-lock heuristics, works across Rust and Python when locking the same path. B: works on filesystems where `flock` is unreliable (e.g. some network mounts) and requires no `unsafe` FFI, but has crash-recovery fragility.
- **Recommended winner and why:** Standardize local-filesystem locking on OS advisory locks (A/C; Rust 1.89+ even stabilized `std::fs::File::try_lock` / `lock` in `std`, eliminating `unsafe` FFI!). Migrate `broadsword/src/lock.rs` and `core/asset-db/src/lock.rs` to `std::fs::File` locks (keeping B's metadata/timeout policy only if network-FS support is explicitly required, and documenting that requirement).
- **Migration effort:** M — `File::try_lock` is already available under `rust-version = "1.89"` (`Cargo.toml:12`).
- **Risk:** medium — verify cross-process lock behavior and stale-lock test expectations in `asset-db` and `broadsword`.
- **Crosses slice boundaries:** yes; `core/asset-db` and Broadsword.
- **Replacement-plan overlap:** none.

### D16: Time, clocks & UTC calendar formatting
- **Job:** Format Unix timestamps as UTC ISO-8601/human strings, query current epoch seconds/milliseconds, and abstract monotonic clocks for deterministic tests.
- **Implementations:**
  - A: **Two copies of Howard Hinnant's `civil_from_days` UTC calendar math inside the same `broadsword` crate**:
    - `broadsword:crates/broadsword/src/pause.rs:27-55` (`format_utc` -> `"YYYY-MM-DD HH:MM:SS UTC"`, `now_string`)
    - `broadsword:crates/broadsword/build.rs:28-51` (`utc_iso_now` -> `"YYYY-MM-DDTHH:MM:SSZ"`)
  - B: Duplicated `SystemTime::now().duration_since(UNIX_EPOCH)` helpers: `broadsword:crates/broadsword/src/job.rs:185` (`fn now_secs()`), `broadsword:crates/broadsword/src/task.rs:141` (`pub fn now_secs()`), `core/asset-db/src/cache.rs:1023` (`pub fn now_unix_ms() -> u128`), plus 20+ inline calls across `core/asset-db/src/{lock,watcher,catalog/removed}.rs`, `host/desktop-studio/src/{sim_notebook,image_color_sheet_bridge,dev_diagnostics_bridge}.rs`, `platform/window-input/src/linux/sdl3.rs:1085`.
  - C: Crate-local `Clock` / `Timer` abstractions: `platform/editor-shell/src/frame.rs:14-58` (`Clock` trait + `FakeClock` + `RealClock`), `domains/game/sequence-screen/src/time.rs:39` (`Clock`), `platform/gpu/src/scene/timing.rs:133` (`Timer`), and **two identical private `struct Clock(Option<Instant>)`** inside the same crate at `platform/bodies/src/world/step.rs:108` and `platform/bodies/src/solver/mod.rs:197`.
- **How they differ:** `pause.rs` formats space-separated `UTC` while `build.rs` formats RFC-3339 `T...Z`; `job.rs` and `task.rs` duplicate the exact same `now_secs()` in the same crate; `bodies` duplicates `struct Clock(Option<Instant>)` in two submodules.
- **Pros/cons:** Small individually, but repetitive and leads to inconsistent timestamp formats (`YYYY-MM-DD HH:MM:SS UTC` vs `YYYY-MM-DDTHH:MM:SSZ` vs raw unix ms).
- **Recommended winner and why:** Deduplicate `job.rs::now_secs` onto `task::now_secs` (or a small `time` helper) in Broadsword, deduplicate `bodies`'s two `Clock` structs into one module-level helper, and add a tiny `foundation::time` helper (`now_unix_ms`, `format_utc_iso8601`) if more Forge crates need calendar timestamps. (Note: `build.rs` cannot import `src/` directly, so `include!` or keeping `build.rs` small is acceptable.)
- **Migration effort:** S — localized cleanup in `broadsword`, `bodies`, and optionally `foundation`.
- **Risk:** low — pure formatting/time helpers.
- **Crosses slice boundaries:** yes; `core`, `platform`, `domains`, `host`, and Broadsword.
- **Replacement-plan overlap:** none.

### D17: Test scratch/temp directories & golden-image comparison helpers
- **Job:** (1) Create and clean up isolated temporary test directories; (2) Compare rendered images against golden baselines or compute image-difference metrics (max diff, RMSE, PSNR, SSIM).
- **Implementations:**
  - *Temp/scratch directories:*
    - A1: `foundation::native::resolve_scratch_dir` + `host/desktop-studio/tests/scratch/mod.rs:8` (`scratch::create_dir`) — used in **120 Forge files** (respects `FORGE_SCRATCH_DIR`, keeping temp files inside the workspace/CI scratch volume).
    - A2: Direct `std::env::temp_dir().join(...)` — used in **352 Forge files**, with **30+ copy-pasted private RAII `struct TempDir` / `TempTestDir` / `PrivateTempDir` / `Folder` wrappers** (e.g. `core/foundation/src/file_bytes.rs:304`, `core/foundation/src/plugin.rs:473`, `core/foundation/tests/{dynlib,file_id,native,plugin}.rs`, `core/asset-db/tests/{asset_db,store_audit,watcher_cache}.rs`, `domains/audio/daw/tests/{flac_export,media_take}.rs`, `domains/geo/gis-core/tests/{contours_and_vector_export,facade_real,proj_gdal_native,scaled_elevation,tiled_raster_and_terrain}.rs`, `domains/media/{compositor,motion-graphics,nle}/tests/*.rs`, `domains/physics/crash-sim-io/src/replay.rs:486`).
    - A3: `broadsword:crates/broadsword/tests/support/mod.rs:1` (`SandboxPermit` + `Root::new` in Broadsword integration tests).
  - *Golden-image & pixel-diff comparison:*
    - B1: `domains/render/render/tests/common/mod.rs:15` - Byte-for-byte PPM comparison writing `<name>.actual.ppm` on mismatch.
    - B2: `platform/text/src/image.rs:108,118` (`pub struct ImageDiff`, `diff_images` with `max_channel_tol: u8`) vs a *second* `pub struct ImageDiff` in `domains/render/render/src/post.rs:329`.
    - B3: `platform/gpu/src/reference.rs:209` (`compare_rgba8`), `platform/gpu/src/compute_rt.rs:3156,3174` (`compute_rmse_hdr`, `compute_rmse_rgba8`), and `domains/render/path-tracer/src/color_pipeline.rs:410,425` (`compare_display_rgba8`, `compare_hdr_rgba32f`).
    - B4: `platform/mediaio/src/image.rs:91` (`mse_and_psnr_u8`) + `platform/mediaio/src/visual_eval.rs:728` (`compute_ssim_and_ms_ssim`), YET two tests inside `mediaio` itself re-implement their own `fn psnr(a: &VideoFrame, b: &VideoFrame) -> f64` (`platform/mediaio/tests/codec_nvdec.rs:417` and `platform/mediaio/tests/codec_vaapi.rs:373`)!
    - B5: `host/studio/examples/ui_yardstick/pictures.rs:133` - Direct `png::Encoder`/`png::Decoder` UI golden capture/compare.
- **How they differ:** A1 honors `FORGE_SCRATCH_DIR` (crucial for Broadsword's 20 GB disk-floor monitoring and Windows CI scratch isolation) but leaves directories unless dropped; A2 dumps into OS `/tmp` or `%TEMP%` bypassing `FORGE_SCRATCH_DIR` and uses inconsistent uniqueness schemes (`pid` alone collides across parallel test threads!). B1–B5 use incompatible diff structs (`ImageDiff` twice), formats (PPM vs PNG vs raw RGBA8/RGBA32F), and duplicate RMSE/PSNR formulas.
- **Pros/cons:** A1 + RAII Drop: respects `FORGE_SCRATCH_DIR`, thread-safe unique IDs, cleans up automatically. A2: 352 files bypassing `FORGE_SCRATCH_DIR` and 30+ copy-pasted `TempDir` structs. B1–B5: fragmented metrics and duplicated PSNR/RMSE math.
- **Recommended winner and why:** Provide a single RAII `TempDir` helper in `foundation` (backed by `resolve_scratch_dir` with `pid + AtomicU64` uniqueness and `Drop` cleanup) and migrate the 30+ custom `TempDir` structs to it. Consolidate pixel-diff metrics (`ImageDiff`, `compare_rgba8`, `rmse`, `psnr`) into one shared lower-layer helper (e.g. `platform/mediaio` or `core/foundation`) and remove the duplicate `psnr` functions in `codec_nvdec.rs` / `codec_vaapi.rs`.
- **Migration effort:** M — creating the shared helpers is S; migrating test suites is M (can be done incrementally).
- **Risk:** low — test-only infrastructure.
- **Crosses slice boundaries:** yes; core, platform (`gpu`, `mediaio`, `text`, `ui`), domains (`render`, `audio`, `geo`, `media`, `physics`), host (`desktop-studio`, `studio`).
- **Replacement-plan overlap:** none.

### D18: PNG image encoding & decoding
- **Job:** Read and write PNG images for textures, UI goldens, render outputs, vector exports, and test fixtures.
- **Implementations:**
  - A: `png` 0.17.16 crate in `platform/mediaio/src/{tiled.rs:293,grey16.rs:71}`, `platform/ui/src/{input.rs:80,115,software.rs:53}`, `domains/image/texture-author/src/export.rs:83,248`, `domains/render/studio-render/src/lib.rs:1267`, `host/studio/examples/ui_yardstick/pictures.rs:133`.
  - B: `image` 0.25.2 crate in `platform/model-import/src/picture.rs:106`, `domains/game/project-screen`, `domains/render/render/tests/khronos.rs:26`.
  - C: Hand-rolled pure-Rust PNG codec in `platform/vector2d/src/png.rs:161` (`decode_png`).
  - D: Hand-rolled pure-Rust PNG codec in `domains/media/compositor/src/image.rs:613,623` (`encode_png`, `decode_png`).
  - E: Minimal hand-rolled PNG writer (with inline CRC-32) in `core/agent-api/src/asset_gen/provider.rs:894` + test PNG writers in `host/desktop-studio/tests/{art/asset_live_sync_s05.rs:29,project/watch_retry.rs:59}`.
- **How they differ:** A handles streaming scanlines, 16-bit, and decode memory limits (`new_with_limits`). B wraps `png` + JPEG/other decoders behind a heavier crate. C, D, and E implement subsets of PNG framing/deflate with varying filter/interlace/bit-depth support and separate CRC/Adler code.
- **Pros/cons:** A: full spec coverage and streaming RAM cap (`< 64 MB` in `studio-render`). B: redundant external dependency already marked `replace-in-house`. C/D/E: fragment PNG parsing/writing across 3+ unrelated crates and risk malformed-PNG bugs.
- **Recommended winner and why:** Standardize on one owned PNG codec in `platform/mediaio` (initially backed by `png` crate A, then swapped cleanly in one place when R27 closes) and retire B (`image`), C, D, and E.
- **Migration effort:** L — retiring `image` and consolidating callers across 8+ crates (already tracked as P1/P2 work).
- **Risk:** medium — 16-bit, alpha, color-profile, and streaming-memory requirements vary across callers.
- **Crosses slice boundaries:** yes; core (`agent-api`), platform (`mediaio`, `model-import`, `ui`, `vector2d`), domains (`image`, `media`, `render`, `game`), host.
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` rows R15 (`image`, P1/L) and R27 (`png`, P2/L), RW1/RW2.

### D19: Native SDK manifests, staging scripts, C++ bridge builders & runtime locators
- **Job:** Declare pinned native third-party SDKs, fetch/build/stage them with license and SHA-256 verification, build Forge's C++ C-ABI bridges (`OCIO`, `OCCT`, `OpenUSD`), and locate staged libraries at runtime.
- **Implementations:**
  - *Manifests & fetchers (cross-repo drifted copies):*
    - A1: `native/manifest.toml` + `scripts/native_deps.py` + `scripts/test_native_deps.py` (Forge worktree) — includes `sdl3` 3.4.22, removed `embree`, marks `openusd-fixtures` (`Kitchen_set`) as `Pixar-USD-Kitchen-Asset-EULA-NonCommercial` + `optional = true` (gated by `RESTRICTED_FIXTURE_LICENSES` in `scripts/native_deps.py:82`), and pins FFmpeg to the `Ryvexuz/forge` release mirror (`native/manifest.toml:17`).
    - A2: `broadsword:native/manifest.toml` + `broadsword:scripts/native_deps.py` + `broadsword:scripts/test_native_deps.py` (Broadsword root) — **drifted copy**: still carries removed `embree` 4.5.0 (`broadsword:native/manifest.toml:600`), lacks `sdl3`, STILL mislabels `openusd-fixtures` (`Kitchen_set`) as `license = "TOST-1.0"` and non-optional (`broadsword:native/manifest.toml:459`), and points FFmpeg at upstream `FFmpeg-Builds` (`broadsword:native/manifest.toml:17`).
  - *Staging/build scripts:*
    - B1: `scripts/native_deps.py` (Windows archive download + `.broadsword-native.json` receipts).
    - B2: `broadsword:scripts/stage_linux_native.py:1-802` + `broadsword:native/build/build-*.sh` (Linux source builds + hardlink staging + `.broadsword-linux-stage.json` + calls the 3 `build_bridge.py` scripts).
    - B3: Inline `curl` + `cmake` SDL3 source build in `.github/workflows/ci.yml:145-162` (duplicates `broadsword:native/build/build-sdl3.sh` with different flags and skips receipt/relocation checks).
  - *C++ bridge builders (3 copy-pasted scripts):*
    - C1: `platform/color/native/build_bridge.py` (252 lines)
    - C2: `domains/cad/brep-kernel/native/build_bridge.py` (433 lines)
    - C3: `core/scene/native/build_bridge.py` (590 lines)
    - All three copy-paste `strip_comment`/`_strip_comment`, `parse_flat_toml`/`_parse_flat_toml`, `find_config`, `resolve_under_root`, and Linux SDK discovery; C2 (`_find_vswhere`/`_discover_msvc_env`, lines 157-172) and C3 (`find_vcvars64`, line 380) each implement a different MSVC discovery path.
  - *Runtime SDK discovery:*
    - D1: `core/foundation/src/native.rs:33` (`NativeLib` / `NativeLocator`) — handles 10 libs (`Base`, `Ffmpeg`, `Ocio`, `Clap`, `LldbDap`, `Occt`, `ProjGdal`, `UsdFixtures`, `OpenUsd`, `Oidn`) but **omits `Sdl3`** even though `forge.toml:17` defines `native_sdl3_dir = "shared/native/sdl3-3.4.22"`!
    - D2: Two separate hand-rolled `FORGE_SDL3_DIR` / `BROADSWORD_SDK_PREFIX` locators in `platform/audio-device/src/backend/sdl/loader.rs:115-175` and `platform/window-input/src/linux/sdl3.rs:14` (`discovery.rs`).
    - D3: Separate SDK/receipt inspector in `broadsword:crates/broadsword-ui/src/sdk.rs:1-50`.
- **How they differ:** A1 vs A2 is an active compliance hazard (`broadsword:scripts/native_deps.py fetch all` still pulls the restricted `Kitchen_set` under a false `TOST-1.0` label!). C1–C3 duplicate ~150 lines each of config/path/toolchain plumbing. D2 duplicates `NativeLocator`'s confinement and `BROADSWORD_SDK_PREFIX` logic twice because `NativeLib::Sdl3` is missing from D1.
- **Pros/cons:** Forge's A1 has the P0 legal fixes (`Kitchen_set` optional + EULA, `sdl3`, no `embree`). Keeping two copies of `manifest.toml` and `native_deps.py` guarantees drift.
- **Recommended winner and why:** Make Forge's `native/manifest.toml` and `scripts/native_deps.py` the single source of truth (syncing or pointing Broadsword's `stage_linux_native.py` / `broadsword.toml` at it and deleting Broadsword's stale `embree`/mislabelled `Kitchen_set` copy once `forge_pin_sync` is updated). Extract shared bridge-builder helpers (config reading via `tomllib`, root confinement, MSVC/Linux SDK discovery) into `scripts/bridge_common.py`. Add `NativeLib::Sdl3` to `foundation::native` and migrate `audio-device` and `window-input` onto `NativeLocator`.
- **Migration effort:** M — syncing manifests/scripts and adding `NativeLib::Sdl3` are S each; extracting `bridge_common.py` is S–M.
- **Risk:** high — license/P0 compliance impact (`Kitchen_set`, `embree`) and CI breakage if path contracts shift without updating `forge_pin_sync.py` and `stage_linux_native.py`.
- **Crosses slice boundaries:** yes; core (`foundation`, `scene`), platform (`color`, `audio-device`, `window-input`), domains (`cad`), scripts, CI, and Broadsword.
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` P0 risks, B01 (residual Embree), N07 (`openusd-fixtures`), N10 (`sdl3`), RW0.

### D20: CI workflow structure & duplicated provisioning
- **Job:** Provision Rust toolchains, native SDKs, C++ bridges, and run builds, lints, and tests in GitHub Actions across Forge and Broadsword.
- **Implementations:**
  - A: `.github/workflows/ci.yml` (295 lines) - Push/PR CI (`build-test` on Windows, `check-linux` on Ubuntu, `clippy-ratchet` on Windows).
  - B: `.github/workflows/nightly-full-suite.yml` (385 lines) - Nightly sharded Windows full suite (`build`, `test` ×8 shards, `doctest`, `windows-full-suite`).
  - C: `broadsword:.github/workflows/ci.yml` (106 lines) - Broadsword CI (`build-test`, `python-scripts`, `python-clients`, `linux`).
- **How they differ:**
  - `ci.yml` (lines 18–100) and `nightly-full-suite.yml` (lines 28–135, 210–245, 310–335) copy-paste the same Windows checkout, git identity, zstd fallback, `broadsword.toml`/env staging, cache, `native_deps.py`, and bridge build steps — **and have already drifted on two P0 legal rules**:
    1. `ci.yml:32` and `nightly-full-suite.yml:41` (`build` job) removed GPL `choco install ffmpeg`, **yet `nightly-full-suite.yml:220` (`test` job) and `:318` (`doctest` job) STILL run `choco install ffmpeg --version=9.1.0 -y --no-progress`**!
    2. `nightly-full-suite.yml:108-109` states `Kitchen_set` "must never be cached or uploaded", **yet lines 189–197 upload the entire `${{ github.workspace }}\shared\native` tree (including `openusd-fixtures` fetched at line 111!) as artifact `forge-windows-native`**!
  - `ci.yml` duplicates the exact curated integration-test list verbatim in `build-test` (lines 114–126) and `check-linux` (lines 184–198) with `# Keep this list identical`.
  - `broadsword:.github/workflows/ci.yml:19,21,88,90` enforces `cargo fmt --check` and `cargo clippy --locked --all-targets -- -D warnings`, whereas Forge's `ci.yml` has **no `cargo fmt --check`** at all and runs an inline 75-line Python Clippy ratchet (`BASELINE_CAPS`, lines 208–294) on Windows only.
- **Pros/cons:** Copy-pasted workflow YAML has already caused silent GPL/EULA policy regressions across jobs in the very same file.
- **Recommended winner and why:** Extract Forge's shared Windows env/staging/zstd/nextest setup into local composite GitHub Actions (`.github/actions/...`) and move the curated integration test list and Clippy ratchet script into `scripts/` so both workflows and platforms share one source of truth. Immediately remove the residual `choco install ffmpeg` calls in `nightly-full-suite.yml:220,318` (using the staged LGPL `ffmpeg-lgpl-9.1\bin` artifact on `PATH` as `build` already does at lines 113–118) and exclude `openusd-fixtures` from the `forge-windows-native` artifact upload.
- **Migration effort:** S — YAML refactoring + extracting 2 small scripts.
- **Risk:** high — currently active P0 license/EULA regressions in `nightly-full-suite.yml`.
- **Crosses slice boundaries:** no (CI/infra slice, though affects all Forge crates).
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` P0 ("CI and patent exposure", "restricted fixture") and RW0.

### D21: CLI argument parsing
- **Job:** Parse command-line flags, subcommands, and paths across Forge binaries and Broadsword CLIs without external parser crates (`clap` Rust crate is not used).
- **Implementations:**
  - A: Hand-rolled `Vec<String> = std::env::args().skip(1).collect()` index loops (18 binaries across Forge + `broadsword:crates/broadsword/src/lib.rs:169`), e.g. `host/desktop-studio/src/main.rs:83`, `host/agent-model/src/main.rs:4`, `domains/game/crash-race/src/bin/crash_shell.rs:7`, `domains/game/game-runtime/src/bin/broadsword_game.rs:22`, `domains/physics/crash-sim/src/main.rs:106`, `domains/physics/rigid-body/src/bin/replay_probe.rs:17`, `domains/render/studio-render/src/bin/studio_render.rs:733`, `domains/image/texture-author/src/bin/author_character_textures.rs:25`, `domains/model/character-assets/src/bin/character_assets.rs:22`.
  - B: Hand-rolled `std::env::args_os().skip(1)` iterators preserving non-UTF-8 OS paths (`broadsword:crates/broadsword-ui/src/main.rs:206`, `host/studio/src/main.rs:40`, `platform/editor-shell/src/bin/plugin_host.rs:59`, `domains/game/game-editor/src/bin/habit-player.rs:6`).
  - C: Four near-identical `parse_args` functions repeated across the racing CLIs (`host/desktop-studio/src/bin/{derby.rs:50,heat.rs:62,pass.rs:55,sprint.rs:55}`) plus `domains/sim/sim-studio/src/main.rs:38`.
- **How they differ:** A panics on invalid UTF-8 paths (`env::args()`), whereas B safely accepts `OsString` paths (`env::args_os()`). Flag syntax (`--key=val` vs `--key val`, `--help`, `-h`, unknown-flag errors, `--` separator) is inconsistent across all 22+ binaries.
- **Pros/cons:** Zero external deps, but repetitive parsing boilerplate and inconsistent `--key=val` / non-UTF-8 path handling.
- **Recommended winner and why:** Keep Broadsword's typed `tools/cli.rs` (`InputError` shared with MCP) as-is; in Forge, add a tiny zero-dep `OsString`-safe flag-scanner helper in `foundation` (handling `--flag`, `--flag=val`, `--flag val`, `--`, `-h`/`--help`) and deduplicate the 4 racing CLI parsers (`derby`/`heat`/`pass`/`sprint`) onto it.
- **Migration effort:** M — small helper + gradual adoption across Forge binaries (start with the 4 duplicated racing CLIs).
- **Risk:** low — preserve existing CLI flags/exit codes per binary.
- **Crosses slice boundaries:** yes; platform, domains, host, Broadsword.
- **Replacement-plan overlap:** none.

### D22: Broadsword Python tooling common helpers
- **Job:** Locate the Broadsword repo root, run `git` commands, and hash files across Broadsword's Python automation and benchmark scripts.
- **Implementations:**
  - A: Identical `def repo_root() -> Path:` copied across **9 scripts**: `broadsword:scripts/check_licenses.py:71`, `broadsword:scripts/dinnerbell.py:90`, `broadsword:scripts/forge_merge.py:30`, `broadsword:scripts/linux_smoke.py:157`, `broadsword:scripts/native_deps.py:187`, `broadsword:scripts/stage_linux_native.py:128`, `broadsword:scripts/tech_acq.py:99`, `broadsword:scripts/verify_swarm.py:236`, plus Forge's drifted copy `scripts/native_deps.py:192`.
  - B: Separate `run_git` and `sha256_file` helpers in `broadsword:scripts/cold_move.py:706,714`, `broadsword:scripts/test_hotspots.py:28`, `broadsword:scripts/native_deps.py`, `broadsword:scripts/stage_linux_native.py`.
- **How they differ:** Minor differences in subprocess error handling, encoding flags, and `sys.dont_write_bytecode = True` placement; `native_deps.py` must stay standalone when invoked directly inside Forge.
- **Pros/cons:** Standalone scripts are easy to run directly, but copy-pasted subprocess/hash helpers drift on Windows encoding/error-handling fixes.
- **Recommended winner and why:** Keep `native_deps.py` self-contained (since it runs standalone in CI), and extract a small `broadsword:scripts/_common.py` for the remaining Broadsword-only scripts (`repo_root`, `run_git`, `sha256_file`).
- **Migration effort:** S — small refactor within `broadsword:scripts/`.
- **Risk:** low — well-covered by Broadsword's `unittest discover -s scripts` suite.
- **Crosses slice boundaries:** no (Broadsword Python tooling only).
- **Replacement-plan overlap:** none.

## Comments
Counts: C1 hack-normalizing: 7; C2 ignored/skipped tests without issue link: 16; C3 stale/misleading: 8.
Approximate TODO/FIXME/HACK/XXX markers in the slice (excluding vendored third-party trees `platform/script-check/vendor/` and `platform/clip-pack/vendor/`): **0 real code/comment markers** across both Forge and Broadsword (all 9 textual matches in Forge are string literals/test inputs exercising `host/desktop-studio/src/dev_diagnostics_bridge.rs:144,2414-2416`'s `find_todo_markers` linter; 0 matches in Broadsword). Of those 0 real markers, 0 carry an issue link.

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C1 | `broadsword:clients/openai_review.py:432` | `# TEMPORARY: Lazlo's cap on OpenAI CREDIT spend ... in this ONE named place until broadsword.toml has the key gpt_daily_cap_usd` | Normalizes a hardcoded "TEMPORARY" fallback constant from 2026-11-19 with no tracking issue; `broadsword.toml` still lacks `gpt_daily_cap_usd` even though line 468 already reads it. | add issue link (or move default into `broadsword.toml` and delete comment) |
| 2 | C1 | `platform/mediaio/src/h264.rs:15` (also `:44,:52,:60`) | `// Temporary compatibility re-exports & forwarding shims over mediaio::ffmpeg_cli` | Labels shims "Temporary" with no milestone/issue link (unlike `ffmpeg_legacy.rs:11`, which cites WP-1b/Q5), inviting indefinite accumulation of compat shims. | add issue link (tie to WP-1b or delete shims) |
| 3 | C1 | `domains/game/game-runtime/src/world/materials.rs:205` | `/// ... Pictures that picture does not know are white or flat for now.` | "for now" normalizes silent white/flat fallback textures without an issue link, risking future agents accepting silent missing-asset placeholders. | rewrite (document intended fallback contract) or add issue link |
| 4 | C1 | `platform/ui/src/document.rs:86` | `/// A number for now, for [Contents::back_to].` | "for now" signals an untyped `u64` placeholder API with no tracking issue, encouraging untyped handles elsewhere. | rewrite (state opaque-token invariant) or add issue link |
| 5 | C1 | `host/desktop-studio/src/daw_workspace/transport.rs:406` (also `:475`) | `/// Live DeviceSink transport stub for non-Linux targets (keeps Windows cross-builds clean).` | Normalizes stubbing out Windows DAW audio transport/overdub "to keep cross-builds clean" without a tracking issue. | add issue link |
| 6 | C1 | `core/live-link/src/audio_out.rs:355` | `/// Real-time 16-bit PCM audio output stream (winmm on Windows, safe silent stub on non-Windows).` | Normalizes a silent no-op audio stub on Linux with no issue link, despite `platform/audio-device` having real Linux SDL3 audio. | add issue link |
| 7 | C1 | `broadsword:scripts/test_sdk_identity.py:258` | `# Stub sdk_elf.py inside the temp copy only so the bash receipt test runs without an ELF binary.` | Uses the word "Stub" in a test without explicitly scoping why real ELF verification is tested separately, which can normalize test stubbing for future agents. | rewrite (point explicitly to `test_sdk_elf.py` for real ELF coverage) |
| 8 | C2 | `host/desktop-studio/tests/game/derby.rs:80` | `#[ignore = "15 s round; CI runs it in release"]` | Ignored regression test with no issue link — AND no CI workflow actually runs `--ignored` or `derby` in release, so it is silently unrun. | add issue link (and wire into CI release job or rewrite) |
| 9 | C2 | `domains/image/brush-engine/tests/replay.rs:344` | `#[ignore]` (on `fn write_stroke_golden()`) | Bare `#[ignore]` with no reason or issue link; fixture generator disguised as a skipped unit test. | rewrite (move to an example/tool or add explicit reason explaining it is a manual golden generator) |
| 10 | C2 | `host/desktop-studio/tests/game/pre_follow_capture.rs:206` | `#[ignore]` (on `fn capture_pre_follow_fixtures()`) | Bare `#[ignore]` with no reason or issue link; fixture generator disguised as a skipped test. | rewrite (move to a tool/example or document explicitly as a manual fixture generator) |
| 11 | C2 | `host/desktop-studio/tests/project/outside_repo_import_e2e.rs:504` | `#[ignore = "run by the journeys in this file, in their own folder"]` | Subprocess entrypoint disguised as an ignored `#[test]` with no issue link (can mislead agents into copying `#[ignore]` for real tests). | keep or rewrite (document that it is a child-process harness invoked by sibling tests via `--exact --ignored`) |
| 12 | C2 | `core/foundation/src/sha256.rs:311` | `#[ignore = "a measurement"]` (on `fn how_quick_it_is()`) | Benchmark disguised as an ignored unit test with no issue link; blurs the line between skipped tests and benchmarks. | rewrite (move to `examples/` alongside `examples/bench_*.rs`) |
| 13 | C2 | `core/adaptive-geom/tests/packed_views.rs:285` | `#[ignore = "measures"]` (on `fn how_fast_it_is()`) | Benchmark disguised as an ignored integration test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 14 | C2 | `core/adaptive-geom/tests/pieces.rs:220` | `#[ignore = "measures"]` (on `fn how_long_large_surfaces_take()`) | Benchmark disguised as an ignored integration test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 15 | C2 | `domains/game/game-editor/tests/tools.rs:248` | `#[ignore = "a measurement"]` (on `fn many_objects()`) | Benchmark disguised as an ignored integration test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 16 | C2 | `platform/gpu/tests/visbuffer_vertex_update.rs:142` | `#[ignore = "timing measurement; run in release"]` (on `fn measure_hero_upload_share_of_a_frame()`) | Timing benchmark disguised as an ignored test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 17 | C2 | `platform/gpu/tests/scene/mist.rs:312` | `#[ignore = "measures"]` (on `fn time_of_mist()`) | Timing benchmark disguised as an ignored test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 18 | C2 | `platform/gpu/tests/scene/hiding.rs:160` | `#[ignore = "measures"]` (on `fn time_of_hiding()`) | Timing benchmark disguised as an ignored test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 19 | C2 | `platform/gpu/tests/scene/plants.rs:1256` | `#[ignore = "measures"]` (on `fn time_of_grass()`) | Timing benchmark disguised as an ignored test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 20 | C2 | `platform/gpu/tests/scene/pieces.rs:223` | `#[ignore = "measures"]` (on `fn time_of_large_models()`) | Timing benchmark disguised as an ignored test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 21 | C2 | `platform/gpu/tests/scene/mirrors.rs:314` | `#[ignore = "measures"]` (on `fn time_of_mirrors()`) | Timing benchmark disguised as an ignored test with no issue link. | rewrite (move to `examples/` or `benches/`) |
| 22 | C2 | `.github/workflows/ci.yml:172-181` | `# The four skipped tests need the staged LGPL FFmpeg SDK, which this repository cannot provision on Linux.` (`--skip` ×4) | Permanently skips 4 unit tests on Linux CI without an issue link tracking Linux FFmpeg CI provisioning. | add issue link |
| 23 | C2 | `broadsword:scripts/chores/test_stage12.py:197` | `self.skipTest("no claude-sonnet ledger row available")` | Silently skips test assertion at runtime when local ledger data lacks a row, with no issue link or self-contained fixture. | rewrite (use a committed synthetic fixture) or add issue link |
| 24 | C3 | `.github/workflows/nightly-full-suite.yml:108-109` | `# Pixar's Kitchen_set is licensed for personal, non-commercial USD testing only... It must never be cached or uploaded.` | Directly contradicted by lines 189–197 of the same workflow, which upload all of `shared\native` (including `openusd-fixtures`) as artifact `forge-windows-native`. | fix workflow to exclude `openusd-fixtures` from upload so code matches comment |
| 25 | C3 | `.github/workflows/nightly-full-suite.yml:41` | `# FFmpeg comes only from the pinned LGPL package in native/manifest.toml, never from a package manager.` | Directly contradicted by lines 220 & 318 (`test` and `doctest` jobs of the same file), which still run `choco install ffmpeg --version=9.1.0 -y --no-progress` (GPL). | remove `choco install ffmpeg` in `test`/`doctest` jobs so workflow matches comment |
| 26 | C3 | `.github/workflows/ci.yml:130` | `# desktop-studio library/bins are cfg(windows)-gated (window_input::DesktopWindow),` | Stale: `host/desktop-studio/src/win32_host.rs:15` uses cross-platform `window_input::desktop::DesktopWindow`, and lines 142–143 & 192–199 of the same job compile and test `desktop-studio` on Linux. | rewrite |
| 27 | C3 | `host/desktop-studio/tests/game/derby.rs:78-79` | `/// Ignored in the debug suite: one debug run is about 15 minutes. CI runs this test in release.` | Misleading/stale: neither `ci.yml` nor `nightly-full-suite.yml` invokes `derby` in release or passes `--ignored`. | rewrite (or wire CI to actually run it) |
| 28 | C3 | `domains/physics/crash-sim-io/src/trajectory.rs:3` | `//! The renderer (projects/render/src/replay.rs) is a separate project that meets crash-sim only through` | Stale archive reference: `projects/render` is an archived repository; the renderer lives in Forge at `domains/render/render`. | rewrite |
| 29 | C3 | `core/foundation/src/lib.rs:1` | `//! Broadsword Tier 0 std-only foundation crate.` | Stale naming: Forge uses the 4-layer DAG (`core/*` L0) and Broadsword is the separate harness repository. | rewrite |
| 30 | C3 | `broadsword:native/manifest.toml:459` | `license = "TOST-1.0"` (on `openusd-fixtures` / `Kitchen_set`) | Stale and legally wrong: Forge's `native/manifest.toml:462` corrected this to `Pixar-USD-Kitchen-Asset-EULA-NonCommercial` with `optional = true`. | rewrite (sync with Forge `native/manifest.toml`) |
| 31 | C3 | `platform/editor-shell/src/plugin_dll.rs:4-6` | `//! Note: editor-shell enforces a zero-dependency structure invariant ... without adding external crate dependencies.` | Misleading: `core/foundation` is an internal zero-external-dep workspace crate, not an external dependency; the wording misleads readers into thinking using `foundation::dynlib` would add external deps. | rewrite (or eliminate duplication per D14) |

#### Suspicious-looking comments that should be KEPT
1. `platform/game-script/src/debug.rs:43` — `/// It does nothing for now.` (on `pub off: bool` inside `struct Breakpoint`): Looks like a "for now" shortcut comment on grep, but actually documents the debugger feature where a breakpoint is toggled disabled by the user. Keep.
2. `platform/ui/src/controls/tree.rs:1267-1268` — `// A press on one of several selected rows may start a drag of all of them, so the others stay for now.`: Explains an essential multi-select drag-and-drop UI invariant (deferring deselection until mouse-up). Keep.
3. `platform/mediaio/src/codec/ffmpeg_legacy.rs:1-11` — `//! Temporary last-resort decode-only FfmpegBundledLegacy backend ... Deleted completely by WP-1b once OS/GPU decoders land and Lazlo approves Q5.`: Explicitly states strict decode-only invariants, exact removal milestone (`WP-1b`), and decision gate (`Q5`), matching `REPLACEMENT-PLAN.md`. Keep until WP-1b retires the file.

## Notes
- **Excluded vendored third-party trees:** `platform/script-check/vendor/` (Luau) and `platform/clip-pack/vendor/` (ACL/RTM) were excluded from duplication and comment counts, as they are upstream C++ codebases.
- **Excluded synthetic/platform-guard skips in C2:** `broadsword:crates/broadsword/tests/jobs.rs:759` and `broadsword:crates/broadsword/tests/flake_rerun.rs:79` contain `#[ignore]` inside Rust string literals representing synthetic test fixtures compiled by Broadsword's test runner tests; similarly, Python `@unittest.skipUnless(os.name == "posix", ...)` / `CAN_SYMLINK` / `shutil.which("flock")` guards in `broadsword:scripts/` are legitimate OS-capability guards, not shortcut skips.
- **Cross-slice follow-ups for other slices:**
  - `host/desktop-studio` has massive internal copy-paste across its `*_bridge.rs` modules (`write_artifacts_atomically` ×16, `normalize_path` ×7, `json_escape` ×4) — the host/studio slice should inspect bridge boilerplate more broadly.
  - `platform/mediaio` + `domains/render` + `platform/ui` + `platform/vector2d` + `domains/media/compositor` have 5 overlapping PNG paths (D18) and 7 image-diff helpers (D17) — the render/media/ui slices should coordinate exact format/tolerance requirements.
  - `broadsword:scripts/` vs `forge/scripts/` ownership of `native/manifest.toml`, `native_deps.py`, and `stage_linux_native.py` (D19) plus `nightly-full-suite.yml`'s residual `choco install ffmpeg` and `Kitchen_set` upload (D20) deserve immediate attention under RW0.
