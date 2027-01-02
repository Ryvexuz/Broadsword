# Slice s01-core: Forge core layer (L0)
Audited commit: forge b72d6b27 / broadsword main. Audited all 11 crates under `core/` (`adaptive-geom`, `agent-api`, `asset-db`, `foundation`, `live-link`, `mesh-kernel`, `numerics`, `profiler`, `reflect`, `scene`, `threads`; ~181k lines of Rust including tests and examples) plus cross-slice overlaps in `platform/`, `domains/`, `host/`, and `broadsword:`. Number of duplications found: 28.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | JSON parsers, value trees, and writers | 3 in core (+2 cross-slice) | `foundation::json` (extended with optional order/span mode) | M | med | yes | high |
| D02 | Typed JSON field extractors and validators | 4 styles / 10+ sites | `foundation::json_form` + shared `agent-api` helper module | M | low | no | high |
| D03 | RFC 4648 Base64 codecs | 2 in core (+3 cross-slice) | `foundation::base64_codec` | S | low | yes | high |
| D04 | RFC 3986 / URI percent-encoding & decoding | 5 in core | Move `agent-api::percent_codec` into `foundation` | S | low | yes | high |
| D05 | CRC-32 and Adler-32 checksums | 3 CRC-32, 2 Adler-32 (+4 cross-slice) | Table-driven `reflect::crc32` promoted to `foundation::hash` | S | low | yes | high |
| D06 | FNV-1a non-cryptographic hashing | 3 in core (+12 cross-slice) | `foundation::hash` (extended with 32-bit & `Hasher` impl) | S | low | yes | high |
| D07 | Fast deterministic hashers (`FxHasher`/`MixHasher`) | 3 in core (+2 cross-slice) | Promote `MixHasher`/`FastMap` (or `FxHasher`) to `foundation::hash` | S | low | yes | med |
| D08 | SHA-256 hex validation and hex codec helpers | 4 validators, 6 hex helpers | `foundation::sha256` (`bytes_to_hex` + new `is_sha256_hex`/`decode_hex`) | S | low | yes | med |
| D09 | Flat TOML configuration parsers | 2 in core (+1 cross-slice) | `foundation::flat_toml` (for Forge); align `broadsword:` separately | S | med | yes | med |
| D10 | glTF 2.0 / GLB parsing, inspection, and export | 4 in core (+2 cross-slice) | `scene::gltf` for full parse + shared lightweight GLB chunk reader | L | med | yes | high |
| D11 | OpenUSD / USDA readers and backends | 3 in `core/scene` | Keep during RW2/RW3 transition; unify callers behind `UsdBackend` | L | high | yes | high |
| D12 | Atomic file writes and crash-safe staging | 3 staged + 4 non-atomic (+2 cross-slice) | Promote `asset-db::store::atomic_write_file` to `foundation` | M | med | yes | high |
| D13 | Relative-path & directory-traversal validation | 6 in core | `foundation::native::validate_relative_path` moved to `foundation::path` | S | low | yes | high |
| D14 | Span profiling, tracing, and micro-benchmarking | 2 profilers + ad-hoc benches | `core/profiler` (`tracy` + `sums`); retire or bridge `foundation::trace` | M | med | yes | high |
| D15 | Triangle BVH & ray-triangle intersection | 2 in core (+2 cross-slice) | Keep specialized roles or promote `mesh-kernel::tree` QBVH to `foundation` | L | high | yes | med |
| D16 | 3D math primitives, wrapper structs & deterministic trig | 3 math surfaces + custom trig | `foundation::{vec,mat,quat,transform,aabb}` + shared deterministic trig | M | med | yes | med |
| D17 | Mesh simplification & meshlet clustering | 2 simplify, 2 meshlet in `adaptive-geom` | Keep both during R21 parity gate; converge on owned `simplify` + cluster | L | high | yes | med |
| D18 | Deterministic PRNGs | 4+ in core | `foundation::rng::{Rng, SplitMix64}` | S | low | yes | med |
| D19 | Undo / redo history systems | 3 in core | `foundation::undo::History` (with typed error / no-group option) | M | med | no | med |
| D20 | Dynamic value trees & binary/text serialization | 6 value enums, 5 formats | Keep distinct roles intentionally, collapse redundant `Loose`/`MpValue`/LZ4 | L | med | yes | med |
| D21 | Level document formats (`BSLEVEL 1`, `BSLEVEL 2`, `BuiltLevel`) | 3 in core | `live-link::level_document` (`BSLEVEL 2`) | M | med | yes | high |
| D22 | Command & capability registries | 2 in core | Keep distinct layers or bridge `reflect::command` into `agent-api` | L | med | yes | med |
| D23 | Subprocess JSON-RPC, bounded pipes & PNG mock in `agent-api` | 2 runners + 1 inline PNG | Shared `adapters::subprocess` helper; keep or delegate mock PNG | M | low | yes | med |
| D24 | Linear algebra & FFT (`faer`/`rustfft` vs `*_std`) | 2 dense/sparse, 2 FFT in `numerics` | Keep both on purpose per R13/R37 parity gates | S | low | yes | low |
| D25 | Error-handling conventions | 3 styles across core | Domain error `enum`s (`Display + Error`); migrate `Result<_, String>` | M | low | yes | med |
| D26 | Test temporary-directory RAII guards | 13 copies in core tests | Shared `TempDir` helper in `foundation` (or test-support module) | S | low | yes | med |
| D27 | Native audio output (`WinmmAudioOut` in L0 vs SDL3 in L1) | 1 in core (+1 in platform) | `platform/audio-device` SDL3 backend; deprecate L0 `WinmmAudioOut` | M | med | yes | high |
| D28 | MCP stdio JSON-RPC server loop | 1 in core (+2 cross-slice) | `agent-api::mcp_server::Server` for Forge hosts | M | med | yes | med |

## Findings

### D01: JSON parsers, value trees, and writers
- **Job:** Parse RFC-8259 JSON into an in-memory value tree, navigate fields, and serialize JSON strings.
- **Implementations:**
  - A: `core/foundation/src/json.rs:9-639` — Canonical std-only JSON parser & writer (`JsonValue` with `BTreeMap`, separate `Int(i64)`/`Float(f64)`, `JsonOptions` with byte/depth/duplicate-key limits, `to_json_canonical`/`to_json_compact`/`to_json_pretty`, `escape_json_string`). Wrapped thinly by `core/agent-api/src/json.rs:1-162`.
  - B: `core/scene/src/json.rs:1-430` — Completely independent 430-line JSON parser and writer (`Value` with `Vec<(String, Value)>` preserving key order and duplicates, single `Number(f64)`, `MAX_DEPTH = 128`, structured `Error { kind: ErrorKind, offset }`).
  - C: `core/asset-db/src/catalog/json.rs:1-291` — Uses `foundation::json` for validation, plus a custom low-level JSON lexer/scanner (`texts_under`, `members`, `items`, `skip`, `Rewriter`) to locate raw byte spans for surgical in-place URI rewriting without reformatting numbers or key order.
  - Cross-slice D/E: External `serde_json` in `model-import` and `studio-ui` (`REPLACEMENT-PLAN.md` R43), and `broadsword:crates/broadsword/src/json.rs` (`J`).
- **How they differ:** `foundation::json` enforces sorted unique keys (`BTreeMap`), distinguishes `i64`/`f64`, and uses `JsonError(String)`. `scene::json` preserves insertion order and duplicate keys (`Vec<(String, Value)>`), stores all numbers as `f64`, and returns byte-offset structured `Error`. `catalog/json.rs` needs exact source byte offsets for lossless edits.
- **Pros/cons:** A: deterministic canonical output, already used by `asset-db`, `live-link`, `agent-api`, `reflect`, `platform/`, `host/`, but lacks byte-offset errors and order-preserving mode; B: preserves key order and gives byte-offset errors, but duplicates 430 lines of lexer/string-escape/surrogate-pair logic and loses 64-bit integer precision (`f64`-only); C: justified for surgical span rewriting, though its scanner duplicates JSON string/token skipping.
- **Recommended winner and why:** Standardize on `foundation::json`. Add structured byte-offset errors (or `ErrorKind`) and, if `core/scene` genuinely needs duplicate-key / order-preserving glTF JSON parsing, either use `JsonOptions { reject_duplicate_keys: false, .. }` on `foundation::json` (glTF 2.0 keys are unique objects) or offer an opt-in ordered object mode in `foundation::json`. Keep C's surgical span rewriter only where lossless byte-preserving edits are required, or share a token scanner in `foundation::json`.
- **Migration effort:** M — migrate `core/scene/src/gltf.rs`, `core/scene/src/gltf_write.rs`, and `core/scene/tests/json.rs` from `scene::json::Value` to `foundation::json::JsonValue`.
- **Risk:** medium — `scene::json` uses `f64`-only numbers and allows duplicate keys; glTF accessor/error-offset tests must be checked carefully.
- **Crosses slice boundaries:** yes; `domains/model/model-import` and `host/studio-ui` (`serde_json`), `broadsword:crates/broadsword/src/json.rs`.
- **Replacement-plan overlap:** R43 (`serde_json`, `replace-in-house`, P2, RW2 — explicitly references `foundation JSON`).

### D02: Typed JSON field extractors and validators
- **Job:** Extract required/optional typed fields from `foundation::json::JsonValue`, reject unknown keys, and serialize canonical JSON with contextual errors.
- **Implementations:**
  - A: `core/foundation/src/json_form.rs:1-489` — Declarative bidirectional `Form`/`Record`/`Fields` schema trait with default elision, unknown-key tracking, path-prefixed errors, and Luau type generation.
  - B: `core/agent-api/src/json.rs:9-145` — `AgentJsonValueExt` trait + `obj_req_*` helpers returning `AgentError`, plus duplicated `check_keys` in `core/agent-api/src/protocol.rs:27` and `core/agent-api/src/brief_exec.rs:262`.
  - C: Five private reimplementations of `req_str` / `req_u64` / `req_bool` / `req_arr` / `req_obj` / `canonical` inside `core/agent-api/src/`: `workflow_manifest.rs:667`, `workflow_runner.rs:910,969`, `workflow_diff.rs:1640,1728-1768`, `workflow_schedule.rs:1791,1936-1981`, and `asset_gen/config.rs:1182`.
  - D: `core/live-link/src/studio_bridges/glb.rs:41-95` (`items`, `integer`, `vector`) and `core/reflect/src/command.rs:19-100,290-370` (`Loose` intermediate JSON tree + `read`).
- **How they differ:** `json_form` enforces single-definition read/write parity (`Result<_, String>`). `agent-api`'s workflow modules each define their own error type (`WorkflowError`, `WorkflowRunError`, `WorkflowDiffError`, `WorkflowScheduleError`) and copy-paste identical `req_*` and `canonical` helpers to map errors.
- **Pros/cons:** A: prevents read/write drift and generates schema docs, but returns `String` errors; B/C: copy-pasted across 7 files in `agent-api` alone, making error wording and integer-range checks inconsistent (`u64` via `i64` vs string fallback in `asset_gen/types.rs:13`).
- **Recommended winner and why:** Standardize on `foundation::json_form` for declarative config/document schemas, and consolidate `agent-api`'s repeated `req_*`, `check_keys`, and `canonical` helpers into one internal `core/agent-api/src/json.rs` helper layer generic over an error constructor `F: FnOnce(String) -> E`.
- **Migration effort:** M — refactor 7 files in `core/agent-api/src/` to call shared generic extractors.
- **Risk:** low — pure internal refactoring; error strings can be preserved verbatim.
- **Crosses slice boundaries:** no (confined to `core/`, though `platform/` and `host/` also consume `foundation::json_form`).
- **Replacement-plan overlap:** none (supports R43 migration off `serde_json`).

### D03: RFC 4648 Base64 codecs
- **Job:** Encode bytes to RFC 4648 Base64 and decode Base64 strings back to bytes.
- **Implementations:**
  - A: `core/foundation/src/base64_codec.rs:1-317` — Table-driven (256-byte LUT), zero-unsafe, supports `Alphabet::{Standard, UrlSafe}` and `Padding::{Required, Omit, Optional}`, rejects non-canonical trailing bits, returns structured `Base64Error` with byte index. Already used by `core/scene/src/gltf.rs:1906`.
  - B: `core/agent-api/src/asset_gen/adapters/http.rs:428-547` — Hand-rolled `base64_encode` / `base64_decode` (Standard alphabet only, strips ASCII whitespace via heap allocation before decoding, returns `Result<Vec<u8>, String>`). Re-exported by `core/agent-api/src/asset_gen/adapters/mod.rs:10` and imported by `core/agent-api/src/mcp_server.rs:8`, `onnx_trt.rs:23`, `diffusers.rs:21`, `comfyui.rs:17`.
  - Cross-slice C/D/E: `host/agent-model/src/asset_gen_tools.rs:1787-1836` (`base64_encode`/`base64_decode`), `domains/physics/crash-sim-io/src/gltf_export.rs:1026`, `domains/render/render/tests/gltf_load.rs:181`.
- **How they differ:** `core/agent-api` already depends on `foundation` (`core/agent-api/Cargo.toml:16`), yet maintains a separate codec. Behavioral difference: `http.rs::base64_decode` ignores ASCII whitespace (`" Zm9v \r\n "`, tested at `core/agent-api/tests/asset_gen_adapters.rs:374`), whereas `foundation::base64_codec` is strict and rejects whitespace.
- **Pros/cons:** A: faster (LUT), richer (URL-safe + optional padding), typed errors with offsets, single source of truth; B: allocates an extra filtered buffer and duplicates encoding/validation logic, only adding whitespace stripping.
- **Recommended winner and why:** Standardize on `foundation::base64_codec`. Add a small `decode_ignoring_whitespace` helper (or option) in `foundation::base64_codec` if adapter HTTP payloads genuinely contain wrapped Base64 lines, then delete the duplicate in `core/agent-api/src/asset_gen/adapters/http.rs` and point `mcp_server.rs` and adapters to `foundation::base64_codec`.
- **Migration effort:** S — replace 2 functions in `http.rs` (re-exporting/wrapping `foundation::base64_codec`) and update `mcp_server.rs`.
- **Risk:** low — RFC 4648 vectors are identical; preserving whitespace-skipping for HTTP adapter decode avoids any wire regression.
- **Crosses slice boundaries:** yes; `host/agent-model`, `domains/physics/crash-sim-io`, `domains/render/render`.
- **Replacement-plan overlap:** none.

### D04: RFC 3986 / URI percent-encoding and percent-decoding
- **Job:** Percent-encode strings into `%XX` triplets and decode `%XX` escapes back to bytes/UTF-8.
- **Implementations:**
  - A: `core/agent-api/src/percent_codec.rs:1-194` — Complete RFC 3986 codec with `EncodeSet::{Component, Path, Query}`, `encode`, `decode`, `decode_bytes`, `decode_form`, and structured `DecodeError { offset }`.
  - B: `core/agent-api/src/asset_gen/adapters/http.rs:411-425` — `percent_encode_query`, hand-rolled inside the same crate as A; encodes everything outside RFC 3986 unreserved characters (identical to `percent_codec::encode(v, EncodeSet::Component)`).
  - C: `core/asset-db/src/store.rs:761-806` — `percent_encode`, `percent_decode`, `hex_nibble` (leaves `/` and `:` unencoded, fail-closed `AssetDbError::CorruptStore`).
  - D: `core/asset-db/src/catalog/gltf.rs:212-260` — Inline `%XX` decoder in `resolve_uri` (via `u8::from_str_radix`) and inline `%XX` encoder in `relative_uri` (leaves non-ASCII Unicode chars unencoded!) — a second independent percent codec inside `asset-db`.
  - E: `core/scene/src/gltf.rs:1910-1923` — Inline `%XX` decoder inside `glb_resource`.
- **How they differ:** Five separate implementations with subtle semantic divergences! Most notably, E (`scene/src/gltf.rs:1910`) is lenient and keeps malformed `%` sequences verbatim instead of failing, whereas A, C, and D fail closed on truncated/invalid hex. C leaves `/` and `:` unencoded; D leaves non-ASCII UTF-8 unencoded; B duplicates A's `EncodeSet::Component` byte-for-byte.
- **Pros/cons:** A: clean, tested (`core/agent-api/tests/percent_codec.rs`), fail-closed, supports multiple `EncodeSet`s and byte offsets, but currently trapped in `agent-api` (above `asset-db` and `scene`); B/C/D/E: fragmented, inconsistent error handling, risk of subtle URI/manifest mismatch bugs.
- **Recommended winner and why:** Move `core/agent-api/src/percent_codec.rs` down to `core/foundation` (with a re-export in `agent-api` for API compatibility) and add an `EncodeSet` or custom-keep predicate for `asset-db`'s manifest format (`/` and `:`). Replace B immediately with `percent_codec::encode(_, EncodeSet::Component)`, and migrate C, D, and E to use `foundation::percent_codec`.
- **Migration effort:** S — move one std-only 194-line file to `foundation` and update 4 call sites.
- **Risk:** low — verify `scene/src/gltf.rs` tests do not rely on passing unescaped literal `%` in glTF URIs (RFC 3986 forbids unescaped `%`).
- **Crosses slice boundaries:** yes (other slices using `agent-api` or URI paths benefit once promoted to `foundation`).
- **Replacement-plan overlap:** none.

### D05: CRC-32 and Adler-32 checksums
- **Job:** Compute IEEE 802.3 CRC-32 (and Castagnoli CRC-32C / RFC 1950 Adler-32) checksums.
- **Implementations:**
  - A: `core/foundation/src/hash.rs:6-28` — One-shot bit-by-bit `crc32(&[u8]) -> u32` (IEEE only, no lookup table, no streaming) and `adler32(&[u8]) -> u32`.
  - B: `core/reflect/src/crc32.rs:1-207` — Table-driven (compile-time 256-entry LUT), streaming `Crc32` supporting both `Crc32Kind::Ieee` and `Crc32Kind::Castagnoli`, plus GF(2) `combine`. (`reflect` already depends on `foundation`.)
  - C: `core/agent-api/src/asset_gen/provider.rs:894-917` — Private bit-by-bit `crc32(chunk_type: &[u8; 4], data: &[u8]) -> u32` and private `adler32(data: &[u8]) -> u32` used for PNG chunk writing. (`agent-api` already depends on `foundation`.)
  - Cross-slice D+: `host/agent-model/src/threemf.rs:49`, `host/desktop-studio/src/geo_real_import.rs:5148`, `host/desktop-studio/tests/art/{asset_gen_bridge.rs:762,image_import.rs:93}`, `platform/game-audio/src/owned/bits.rs:215` (Ogg CRC-32).
- **How they differ:** `foundation::hash::crc32` is ~8× slower (bit-by-bit loop) and cannot stream (`chunk_type` + `data` without concatenation, which is why `provider.rs` wrote its own). `reflect::crc32` is table-driven, streaming, supports Castagnoli and `combine`, and has full test coverage (`core/reflect/tests/crc32.rs`).
- **Pros/cons:** B: strictly superior implementation (fast, streaming, dual polynomial, zero-unsafe, pure std), currently misplaced in `core/reflect`; A: located in the right crate (`foundation`) but slow and non-streaming; C: pure duplication of both `crc32` and `adler32`.
- **Recommended winner and why:** Promote `core/reflect/src/crc32.rs` into `core/foundation/src/hash.rs` (or `foundation::crc32`), re-export from `reflect::crc32` for compatibility, make `foundation::hash::crc32` call the table-driven implementation, and delete the duplicate `crc32`/`adler32` in `core/agent-api/src/asset_gen/provider.rs`.
- **Migration effort:** S — move 207 lines to `foundation`, re-export in `reflect`, update `provider.rs` to call `foundation::hash::{Crc32, adler32}`.
- **Risk:** low — bit-identical IEEE 802.3 and RFC 1950 outputs; verified by standard vectors.
- **Crosses slice boundaries:** yes; `host/agent-model`, `host/desktop-studio`, `platform/game-audio` (note Ogg uses non-reflected polynomial `0x04C11DB7`, distinct from reflected IEEE).
- **Replacement-plan overlap:** none.

### D06: FNV-1a non-cryptographic hashing
- **Job:** Compute deterministic 64-bit (and 32-bit) FNV-1a hashes for schema fingerprinting, asset hashing, and deterministic test digests.
- **Implementations:**
  - A: `core/foundation/src/hash.rs:31-89` — `FNV1A64_OFFSET`, `FNV1A64_PRIME`, `fnv1a64`, `fnv1a64_update`, `Fnv1a64Hasher` (64-bit only, does not implement `std::hash::Hasher`). Re-wrapped by `core/asset-db/src/lib.rs:1132`.
  - B: `core/reflect/src/fnv1a.rs:1-176` — `Fnv1a32`, `Fnv1a64` (implements `std::hash::Hasher`), `fnv1a_32`, `fnv1a_64`, `fnv1a_64_lazy_mod`, `xor_fold_32_to_bits`, `FnvError`. (`reflect` already depends on `foundation`.)
  - C: `core/reflect/src/schema.rs:20-27` — Standalone `pub fn fnv1a64(bytes: &[u8]) -> u64`, duplicating both A and B inside the very same crate (`core/reflect`)!
  - Cross-slice D+: 12+ separate copies across the workspace, including `platform/gpu/src/reference.rs:18`, `host/desktop-studio/src/session.rs:1310`, `domains/cad/brep-kernel/src/fixtures.rs:16`, `platform/game-audio/src/events.rs:2420`, `domains/render/adaptive-render/src/lib.rs:3653`, and 6+ benchmark examples (`brush_bench`, `blocks_bench`, `color_bench`, `text_bench`, `vector_bench`, `broadsword:crates/broadsword/examples/transport_bench.rs:79`).
- **How they differ:** All compute the exact same FNV-1a 64 algorithm; B additionally provides 32-bit FNV-1a, `std::hash::Hasher`, and lazy-mod/XOR-fold utilities. Naming also drifts (`fnv1a64` vs `fnv1a_64`).
- **Pros/cons:** A: right crate (`foundation`), already used by `asset-db` and `soft-body`; B: richer API (`Hasher`, 32-bit, fold) but misplaced in `reflect`; C: completely redundant even inside `reflect`.
- **Recommended winner and why:** Standardize on `foundation::hash`, adding `std::hash::Hasher` to `Fnv1a64Hasher` and moving `Fnv1a32` / helpers from `reflect::fnv1a` if needed outside `reflect`. Have `core/reflect/src/schema.rs:20` and `core/reflect/src/fnv1a.rs` delegate to `foundation::hash`.
- **Migration effort:** S — replace bodies in `reflect/src/{schema,fnv1a}.rs` with calls to `foundation::hash`.
- **Risk:** low — mathematically identical algorithm; existing published-vector tests lock exact outputs.
- **Crosses slice boundaries:** yes; widespread duplication across `platform/`, `domains/`, `host/`, and `broadsword:`.
- **Replacement-plan overlap:** none.

### D07: Fast deterministic hashers (`FxHasher` / `MixHasher`)
- **Job:** Provide a fast, deterministic, non-cryptographic `std::hash::Hasher` and `HashMap`/`HashSet` alias for internal integer/coordinate/edge tables where `SipHash` overhead is too high.
- **Implementations:**
  - A: `core/mesh-kernel/src/halfedge.rs:11-57` — `pub(crate) struct FxHasher` (`K = 0x517cc1b727220a95`, `rotate_left(5)`), `FxHashMap`, `FxHashSet`.
  - B: `core/adaptive-geom/src/quant.rs:7-62` — `pub(crate) struct FxHasher` (`K = 0x517cc1b727220a95`, `rotate_left(5)`), `FxHashMap` — near byte-for-byte copy-paste of A.
  - C: `core/asset-db/src/graph.rs:19-67` — `pub struct MixHasher(u64)` (uses SplitMix64 `mix64` finalizer for better avalanche on sequential integer keys), `pub type FastMap<K, V>`, `pub type FastSet<K>`.
  - Cross-slice D/E: `domains/model/sculpting/src/vertex_weld.rs:32` and `domains/model/sculpting/src/multires.rs:10` define two more private `FxHasher`s.
- **How they differ:** `FxHasher` uses a single multiply-rotate per word (very fast, weaker avalanche on sequential integer keys); `MixHasher` runs the SplitMix64 avalanche mixer per word (explicitly documented in `graph.rs:16` as avoiding collisions on sequential `AssetId` keys). `adaptive-geom` does not currently depend on `foundation`, forcing it to copy `FxHasher`.
- **Pros/cons:** A/B: fastest for multi-word coordinate keys (`[u64; 3]`, `[i64; 3]`), duplicated across 4+ crates; C: stronger distribution for sequential integer IDs, publicly exported from `asset-db` (wrong layer for a generic container helper).
- **Recommended winner and why:** Provide `foundation::hash::{FxHasher, FxHashMap, FxHashSet}` (and optionally `MixHasher` / `FastMap` for sequential IDs, or benchmark `FxHasher` vs `MixHasher` on `asset-db`'s CSR graph) in `core/foundation`. Add a `foundation` dependency to `core/adaptive-geom` (or keep it optional if `adaptive-geom` must stay standalone — note `adaptive-geom` already depends on `threads` and `meshopt`).
- **Migration effort:** S — add `FxHasher`/`FxHashMap`/`FxHashSet` to `foundation::hash`, replace duplicates in `mesh-kernel`, `adaptive-geom`, and `asset-db`.
- **Risk:** low — deterministic iteration order only matters where maps are iterated without sorting (callers already sort or use key-only lookups).
- **Crosses slice boundaries:** yes; `domains/model/sculpting` duplicates `FxHasher` twice more.
- **Replacement-plan overlap:** none.

### D08: SHA-256 hex validation and hex encoding/decoding helpers
- **Job:** Validate 64-character lowercase SHA-256 hex strings, encode byte slices to hex, and decode hex strings to bytes.
- **Implementations:**
  - SHA-256 hex validators (4 identical copies):
    - A: `core/asset-db/src/store.rs:455-462` (`validate_sha256_hex`)
    - B: `core/agent-api/src/workflow_runner.rs:587-589` (`is_sha256_hex`)
    - C: `core/agent-api/src/workflow_diff.rs:1597-1599` (`is_sha256_hex`)
    - D: `core/agent-api/src/workflow_schedule.rs:1772-1774` (`is_sha256_hex`)
  - Hex encode/decode helpers (6 copies):
    - E: `core/foundation/src/sha256.rs:94-108` (`digest_to_hex`, `bytes_to_hex`)
    - F: `core/live-link/src/level_document/text.rs:630` (`fn hex(bytes: &[u8]) -> String`)
    - G: `core/reflect/src/schema.rs:31-45` (`hex16_bytes`, `hash_hex`)
    - H: `core/agent-api/src/capabilities.rs:2134` (`decode_hex_bytes`)
    - I: `core/asset-db/src/store.rs:800` (`hex_nibble`) and `core/agent-api/src/percent_codec.rs:100` (`hex_value`)
- **How they differ:** Note that SHA-256 hashing itself is already cleanly consolidated in `foundation::sha256` (`asset-db/src/sha256.rs:3`, `numerics/src/nedo/weights.rs:73`, and `agent-api/src/asset_gen/types.rs:9` all delegate to it). However, hex validation and byte-to-hex/hex-to-byte helpers remain copy-pasted across `asset-db`, `agent-api`, `live-link`, and `reflect`. Also note `core/agent-api/tests/workflow_diff.rs:759` computes `sha256_hex` via a dummy `StepExecutionOutput` instead of calling `foundation::sha256::sha256_hex`.
- **Pros/cons:** Centralizing `is_sha256_hex` and `hex_to_bytes` alongside `foundation::sha256::bytes_to_hex` eliminates subtle uppercase/lowercase acceptance inconsistencies across crates.
- **Recommended winner and why:** Standardize on `foundation::sha256` (adding `is_sha256_hex(&str) -> bool` and `hex_to_bytes(&str) -> Result<Vec<u8>, HexError>` next to `bytes_to_hex`).
- **Migration effort:** S — add two tiny functions to `foundation::sha256` and replace 8 call sites.
- **Risk:** low — trivial pure functions with exhaustive unit tests.
- **Crosses slice boundaries:** yes (other slices validate SHA-256 digests and decode hex too).
- **Replacement-plan overlap:** none.

### D09: Flat TOML configuration parsers
- **Job:** Parse simple flat `key = value` TOML configuration files (`forge.toml`, crate configs, `broadsword.toml`).
- **Implementations:**
  - A: `core/foundation/src/flat_toml.rs:1-672` — Strict typed flat TOML parser supporting `[section]` headers (`SectionPolicy`), strings, decimal/`0x` ints, floats, bools, multi-line arrays, duplicate-key/section rejection, size limits, and 1-based line `FlatTomlError`.
  - B: `core/foundation/src/native.rs:544-590` — `pub fn parse_flat_toml(text: &str, config_path: &Path) -> Result<BTreeMap<String, String>, NativeError>`, a second flat TOML parser inside `core/foundation` itself that parses `key = "string"` and skips integer values (`val.parse::<i64>().is_ok()`). Explicitly called out as separate in `flat_toml.rs:11`.
  - C (cross-slice): `broadsword:crates/broadsword/src/config.rs:35-140` — Third flat TOML parser (`Value::{Int, Str}`, `strip_comment`, `parse_basic_string` with `\u`/`\U` escapes) for `broadsword.toml` and `native/manifest.toml`.
- **How they differ:** `native::parse_flat_toml` accepts only top-level string and integer values (silently dropping integers from the returned `BTreeMap<String, String>`) and has no sections/arrays/size limit; `flat_toml` handles all flat TOML types with `SectionPolicy::Only(&[])` for sectionless files and strict diagnostics; `broadsword:` has zero external crate deps and lives in a separate repo.
- **Pros/cons:** A: complete, well-tested (`core/foundation/tests/flat_toml.rs`), strict, already in `foundation`; B: duplicates comment stripping, basic-string unescaping, and duplicate-key checks right inside `foundation`, and its escape handling can drift from A; C: lives in separate repo `broadsword` (which intentionally keeps 0 dependencies on Forge).
- **Recommended winner and why:** Standardize Forge on `core/foundation/src/flat_toml.rs` — rewrite `native::parse_flat_toml` as a thin adapter over `flat_toml::parse` with `SectionPolicy::Only(&[])`, mapping `FlatTomlError` into `NativeError::InvalidConfigSyntax` and filtering string entries (while verifying integers are valid `Int`). Keep `broadsword:crates/broadsword/src/config.rs` independent because Broadsword does not depend on Forge, but align escape/comment rules.
- **Migration effort:** S — ~30-line internal refactor in `core/foundation/src/native.rs`; keep public `parse_flat_toml` signature intact.
- **Risk:** medium — `core/foundation/tests/native.rs:484-515` tests exact `forge.toml` syntax edge cases (e.g. duplicate keys, barewords, escapes); must verify full compatibility.
- **Crosses slice boundaries:** yes (`broadsword:crates/broadsword/src/config.rs` and `platform/`/`host/` configs using `flat_toml`).
- **Replacement-plan overlap:** none.

### D10: glTF 2.0 / GLB parsing, inspection, and export
- **Job:** Read binary `.glb` / text `.gltf` containers, inspect meshes/buffers/images/URI dependencies, and write glTF/GLB assets.
- **Implementations:**
  - A: `core/scene/src/gltf.rs:1-2666`, `core/scene/src/gltf_packed.rs`, `core/scene/src/gltf_write.rs` — Full glTF 2.0 / GLB / VRM reader (`import_gltf`, `import_glb`, `import_gltf_file`, `import_gltf_held` with `FileBytes` lazy reads, sparse accessors, extensions, meshopt-compressed buffers) and glTF `.gltf`+`.bin` exporter (`export_gltf`). Uses `scene::json`.
  - B: `core/live-link/src/studio_bridges.rs:864-1683` + `core/live-link/src/studio_bridges/glb.rs:1-193` — Completely separate GLB container parser (`import_glb_mesh_bytes`, `import_glb_mesh_with_report`, `read_glb_accessor_meta`, `read_glb_vec3_f32`, `read_glb_colors`, `read_glb_indices`) AND separate GLB binary writer (`export_glb_bytes`, `export_glb_textured_bytes`, `assemble_glb_container`). Uses `foundation::json`.
  - C: `core/asset-db/src/catalog/gltf.rs:1-303` — Third GLB header/chunk parser (`glb_json_range`), triangle/vertex/bone counter (`describe`), URI dependency extractor (`uris`), and surgical JSON relinker (`relink`). Reused by `core/live-link/src/level_document/assets.rs:376`. Uses `foundation::json`.
  - D: `core/agent-api/src/asset_gen/provider.rs:937-955` — Fourth minimal GLB writer (`encode_minimal_glb`) for deterministic mock asset generation.
  - Cross-slice E/F: External `gltf` crate in `domains/render/render` (`REPLACEMENT-PLAN.md` R14, scheduled for removal) and `domains/physics/crash-sim-io/src/gltf_export.rs` (another glTF exporter).
- **How they differ:** A parses full scenes/materials/skins/morphs/VRM/meshopt on top of `scene::json`, but has no binary `.glb` writer (only `.gltf` + `.bin` in `gltf_write.rs`). B parses only primary-primitive triangle meshes with a `GlbImportReport` on top of `foundation::json` and exports self-contained `.glb` files. C reads only the first 20 bytes + JSON chunk so multi-GB `.glb` files are indexed without reading BIN chunks. D emits a tiny header-only GLB for mocks.
- **Pros/cons:** A: most complete glTF 2.0 reader in the workspace (supports sparse accessors, quantized/normalized components, `EXT_meshopt_compression`, `FileBytes`), but lives above `asset-db` and `live-link` in the crate DAG (`live-link` does not currently depend on `scene`, though both are in `core/`); B: duplicates accessor/bufferView/stride/component decoding and GLB chunk framing from A, risking spec drift; C: legitimately avoids loading BIN chunks and needs surgical URI rewriting.
- **Recommended winner and why:** Standardize full glTF/GLB mesh import and export in `core/scene` (adding binary `.glb` export + `GlbImportReport` to `scene::gltf` / `scene::gltf_write`, and migrating `core/scene` onto `foundation::json` per D01). Let `core/live-link/src/studio_bridges.rs` delegate GLB import/export to `core/scene` (valid within L0 `core/*` acyclic graph since `scene` only depends on `foundation`). Keep `core/asset-db/src/catalog/gltf.rs` as a lightweight header-only catalog indexer/relinker, sharing only the 20-byte GLB header parser helper if desired.
- **Migration effort:** L — unify GLB export and `GlbImportReport` into `core/scene`, add `scene` dep to `live-link` (no cycle: `scene` depends only on `foundation`), migrate `studio_bridges` callers and tests.
- **Risk:** medium — `core/live-link/tests/glb_primary.rs` asserts exact `GlbImportReport` counts and error strings; `studio_bridges` GLB export is consumed by Studio bridges.
- **Crosses slice boundaries:** yes; `domains/render/render` (R14 external `gltf` crate), `domains/physics/crash-sim-io/src/gltf_export.rs`, `host/desktop-studio`.
- **Replacement-plan overlap:** R14 (`gltf` crate, `remove`, P1, RW1) and K2 (owned model/glTF interchange).

### D11: OpenUSD / USDA readers and backends
- **Job:** Load, inspect, and author OpenUSD (`.usd`, `.usda`, `.usdc`, `.usdz`) scenes.
- **Implementations:**
  - A: `core/scene/src/usd.rs:1-580` + `core/scene/src/usd_write.rs` — Pure-Rust in-house strict ASCII USDA subset parser/writer (no composition arcs, no layers, no binary crate).
  - B: `core/scene/src/openusd_bridge.rs:1-2044` — Pure-Rust bridge backed by external crates `openusd 0.9.0` + `openusd-schemas 0.9.0` (supports `.usd`/`.usda`/`.usdc`/`.usdz`, composition, lights, cameras, materials, `UsdSkel`).
  - C: `core/scene/src/usd_backend.rs:1-2049` — Unified `UsdBackend` trait with `PureRustUsdBackend` (delegating to B) and `PixarNativeUsdBackend` (dynamically loading `bsw_usd_bridge.dll` / `libpxr_usd_c_bridge.so` via `foundation::dynlib::DynLib`).
- **How they differ:** A is a small deterministic subset used for fast zero-dep round-trip tests and strict authoring; B is the default full-format Rust reader; C adds optional native Pixar C++ OpenUSD parity and advanced composition.
- **Pros/cons:** Having three USD code paths inside `core/scene` creates maintenance overhead (e.g., matrix transpose conventions, TRS decomposition, and error enums `UsdError` vs `OpenUsdError` vs `UsdBackendError` are defined three times), but this coexistence is explicitly mandated by the replacement plan.
- **Recommended winner and why:** Keep all three on purpose during the RW2/RW3 transition per `REPLACEMENT-PLAN.md` (R24, R25, N08), while requiring external callers (`domains/render`, `host/`) to go exclusively through the `UsdBackend` facade in `core/scene/src/usd_backend.rs` and incrementally expanding A's owned subset until it reaches parity with B and C on RW0 original fixtures.
- **Migration effort:** L — multi-wave parity track (K3) already planned in `REPLACEMENT-PLAN.md`.
- **Risk:** high — USD composition, binary crate (`.usdc`), and `UsdSkel` skinning semantics are subtle; premature removal breaks renderer/USD tests.
- **Crosses slice boundaries:** yes; `domains/render/{path-tracer,studio-render}`, `host/desktop-studio`, native SDK staging (`openusd-native`).
- **Replacement-plan overlap:** R24 (`openusd`, `replace-in-house`, P2), R25 (`openusd-schemas`, `replace-in-house`, P2), N08 (`openusd-native`, `replace-in-house`, P3), N07 (`openusd-fixtures`, P0).

### D12: Atomic file writes and crash-safe staging
- **Job:** Write a file durably so a crash, power loss, or concurrent reader never observes a truncated or half-written file.
- **Implementations:**
  - A: `core/asset-db/src/store.rs:522-586` — `atomic_write_file` / `write_staged_file`: exclusive `create_new(true)` staging file `.tmp.{name}.{pid}.{seq}`, `FileId` ownership check against directory/symlink TOCTOU, `write_all` + `sync_all`, metadata length verification, `fs::rename`, cleanup-on-error only if `still_ours()`.
  - B: `core/asset-db/src/cache.rs:774-875` — `StagedBlob::write` + `promote_staged_blob`: streaming write to `.tmp.derived.{pid}-{seq}` (`create_new(true)`), advisory lock held during staging so concurrent GC ignores active temp files, incremental SHA-256, `sync_all`, symlink check on target, `fs::rename`.
  - C: `core/live-link/src/level_document.rs:1399-1416` — `write_level`: uses `fs::File::create` (NOT `create_new`!) on `<path>.<pid>.tmp` (NO sequence counter, so two threads in the same process saving the same level clobber each other's temp file!), `write_all` + `sync_all` + `fs::rename`, no symlink/FileId guard.
  - D: Non-atomic direct writes in `core/` persistence APIs: `core/live-link/src/land.rs:731` (`File::create`), `core/live-link/src/level.rs:669` (`fs::write`), `core/scene/src/character.rs:1681` (`fs::write`), `core/foundation/src/free_file.rs:25` (`fs::write` after TOCTOU `fs::read` check).
  - Cross-slice E/F: `host/desktop-studio/src/bridge_support.rs:479` (`atomic_write` / `atomic_write_with`), `host/desktop-studio/src/audio_spectral_bridge.rs:1985` (`atomic_write_verified`).
- **How they differ:** A is hardened against symlinks, TOCTOU swaps, and intra-process races. B adds streaming + lock-tagged staging for multi-process derived caches. C is racy across threads in the same process (`<path>.<pid>.tmp` with `File::create`) and skips symlink checks. D can leave corrupted/truncated files on crash.
- **Pros/cons:** A: rock-solid, already depends only on `std` + `foundation::file_id::FileId`, currently locked inside `asset-db` as `pub(crate)`; B: legitimately specialized for WAL/content-addressed streaming blobs; C: bug-prone duplication; D: non-atomic.
- **Recommended winner and why:** Promote `asset-db::store::atomic_write_file` (and a streaming `atomic_write_with` variant) into `core/foundation` (e.g. `foundation::atomic_fs` or `foundation::path`), using `create_new(true)` + atomic sequence counter + `FileId` check + `sync_all` + `fs::rename`. Migrate `live-link::level_document::write_level`, `live-link::level::save`, `scene::character`, and cross-slice `desktop-studio::bridge_support` to it. Keep `asset-db::cache::StagedBlob` for WAL-coordinated blob staging (sharing the temp-creation primitive).
- **Migration effort:** M — extract ~80 lines from `asset-db/src/store.rs` to `foundation`, preserve test rename-injection hook, update `live-link`, `scene`, and `asset-db`.
- **Risk:** medium — Windows `fs::rename` replacement semantics and symlink/reparse-point handling must remain identical to `asset-db/tests/store_containment.rs`.
- **Crosses slice boundaries:** yes; `host/desktop-studio/src/{bridge_support,audio_spectral_bridge}.rs`, plus any other slice writing state/project files.
- **Replacement-plan overlap:** none.

### D13: Relative-path sanitization and directory-traversal prevention
- **Job:** Validate that an untrusted relative path (config path, artifact path, glTF URI, asset catalog path) cannot escape a root directory via `..`, leading `/` or `\`, Windows drive prefixes, UNC paths, or NUL bytes.
- **Implementations:**
  - A: `core/foundation/src/native.rs:593-660` — `validate_relative_path` + `normalize_lexical` (rejects empty, NUL, leading `/` or `\`, drive prefix `C:`, `..` segments). Reused by `core/asset-db/src/catalog.rs:914` (`check_path`).
  - B: `core/foundation/src/dynlib.rs:329` — Separate `Component::ParentDir` check for library filenames.
  - C: Three copy-pasted artifact-path validators inside `core/agent-api/src/`: `workflow_runner.rs:593-618` (`validate_artifact_path`), `workflow_diff.rs:1602-1620` (`validate_artifact_path`), `workflow_schedule.rs:1697,1735`.
  - D: `core/agent-api/src/asset_gen/adapters/onnx_trt.rs:1564-1615` — Artifact `work_dir` containment check rejecting `ParentDir | RootDir | Prefix(_)`.
  - E: `core/asset-db/src/catalog/gltf.rs:212-251` (`resolve_uri`) and `core/asset-db/src/catalog/added.rs:139`.
  - F: `core/scene/src/gltf.rs:163` — Substring check `uri.contains("..")` (incorrectly rejects legitimate filenames containing `..` like `mesh..v2.bin`!).
- **How they differ:** Security-critical checks are subtly inconsistent: `workflow_diff.rs:1616` and `workflow_runner.rs:614` disallow `.` and `..` and `\`, `native.rs:593` allows `.` and normalizes `\`, `scene/src/gltf.rs:163` uses a naive substring match `contains("..")`, and `resolve_uri` allows relative `..` as long as it stays inside the project root.
- **Pros/cons:** Centralizing path validation in `foundation::path` eliminates security gaps (forgotten Windows drive-letter or NUL checks) and fixes naive substring checks like `uri.contains("..")`.
- **Recommended winner and why:** Move `validate_relative_path` (plus a strict POSIX-only variant rejecting `.` and `\` for manifest/artifact keys, and a `resolve_under_root` helper) into `core/foundation/src/path.rs`, re-exporting from `foundation::native`. Replace C, D, F, and `dynlib.rs`'s ad-hoc checks with it.
- **Migration effort:** S — promote existing `validate_relative_path` to `foundation::path` and replace 6 sites.
- **Risk:** low — verify `resolve_uri` keeps supporting valid sibling `../textures/foo.png` references that remain inside the project root.
- **Crosses slice boundaries:** yes; `host/agent-model/src/export.rs` and other slices also perform path containment checks.
- **Replacement-plan overlap:** none.

### D14: Span profiling, tracing, and micro-benchmarking
- **Job:** Instrument hot scopes to measure execution time (and allocations) across engine subsystems and run micro-benchmarks.
- **Implementations:**
  - A: `core/profiler/src/{lib,on,sums,off}.rs` — Compile-time feature-gated (`tracy` via `tracy-client 0.19.1` R46, or zero-dep `sums` hierarchical timing + `GlobalAlloc` allocation counter, or zero-cost `off`). Used across `platform/gpu`, `domains/game/game-runtime`, `host/studio`, `host/desktop-studio`.
  - B: `core/foundation/src/trace.rs:1-198` — Runtime-toggled (`AtomicBool`) span tracer (`span`, `scope`, `record_event`) with thread-local buffers flushing into a global `Mutex<Vec<TraceEvent>>` and Chrome Trace Event JSON export. Used by `platform/navigation`, `platform/game-physics`, `platform/ui`, `domains/dev/debugger-profiler`, and `foundation` examples.
  - C: `core/foundation/src/bench.rs:1-19` (`measure`, `speedup_ratio`) vs bespoke `Instant::now()` timing harnesses across `core/*/examples/*_bench.rs` (e.g., `core/asset-db/examples/{asset_db_bench,packed_graph_bench}.rs`, `core/adaptive-geom/examples/*_bench.rs`, `core/mesh-kernel/examples/*_bench.rs`, `core/scene/examples/*_bench.rs`).
  - Related note: `core/foundation/src/log.rs:1-82` defines a structured `Logger`/`LogSink`/`MemorySink` that has **zero** callers outside `core/foundation/{tests/trace.rs,examples/frame_trace.rs}`, while `platform/gpu` uses the external `log` crate (R19) as a dev-dep.
- **How they differ:** `profiler` has zero runtime cost in default builds, supports live Tracy + hierarchical `sums` + memory allocation tracking, and is used by renderer/runtime hot paths. `foundation::trace` always checks an `AtomicBool` at every span, records flat `TraceEvent`s (unbounded memory if enabled), and exports Chrome `chrome://tracing` JSON. Because two systems exist, a Tracy capture misses `navigation`/`game-physics`/`ui` spans, while a Chrome trace misses `gpu`/`game-runtime` zones!
- **Pros/cons:** A: zero-cost when off, supports both live Tracy and standalone `sums` rehearsal reports, tracks allocations; B: supports runtime toggle and Chrome JSON offline export without rebuilding, but fragments instrumentation across the engine.
- **Recommended winner and why:** Standardize engine instrumentation on `core/profiler` (`zone!`/`open!`/`plot!`). If Chrome Trace JSON export is still needed (e.g., by `domains/dev/debugger-profiler`), implement it as a feature/sink backend of `core/profiler` (or bridge `foundation::trace` into `profiler`), so every subsystem is visible in one timeline. Audit whether `foundation::log` should be adopted or removed as unused code.
- **Migration effort:** M — add optional Chrome JSON export feature to `core/profiler` (if needed), migrate `navigation`/`game-physics`/`ui` call sites from `foundation::trace` to `profiler::zone!`.
- **Risk:** medium — `domains/dev/debugger-profiler` tests (`profile_formats.rs`, etc.) and `host/desktop-studio/src/dev_intel_bridge.rs` depend on `foundation::trace` event snapshots; keep a thin compatibility bridge until those migrate.
- **Crosses slice boundaries:** yes; `platform/{gpu,navigation,game-physics,ui}`, `domains/game/game-runtime`, `domains/dev/debugger-profiler`, `host/{studio,desktop-studio}`.
- **Replacement-plan overlap:** R46 (`tracy-client`, `keep-for-now`, P3) and R19 (`log`, `keep-for-now`, P3).

### D15: Triangle BVH and ray-triangle intersection engines
- **Job:** Build a Bounding Volume Hierarchy over triangles and answer ray-intersection and AABB/spatial queries.
- **Implementations:**
  - A: `core/foundation/src/bvh.rs:1-557` + `core/foundation/src/intersect.rs` — Binary 2-wide SAH BVH (`Bvh` for `f32`, `DBvh` for `f64`), 8-bin SAH, Möller-Trumbore `ray_triangle`/`dray_triangle`, supporting `closest_hit`, `any_hit`, and AABB overlap queries.
  - B: `core/mesh-kernel/src/tree.rs:1-1224` + `core/mesh-kernel/src/spatial.rs` — 4-wide QBVH (`Tree`, 64-byte cache-aligned `Node` with outward-rounded `f32` bounds scaled relative to mesh center + 4-lane `f64` triangle leaves), 16-bin SAH, watertight Woop-Benthin-Wald ray-triangle intersection, closest-point-on-mesh, and AABB overlap queries.
  - Cross-slice C/D: `parry3d` dev oracle in `core/mesh-kernel/Cargo.toml:10` (R26, scheduled for removal) and `TreeAccel` / raytracing BVHs in `domains/render`.
- **How they differ:** B is substantially more advanced and numerically robust: watertight ray-triangle intersection (no edge/vertex cracks), outward-rounded `f32` child boxes normalized to mesh scale (so large coordinates don't lose precision), 4-wide cache-aligned layout, and closest-point queries. A is simpler, generic over `f32`/`f64`, and exposed publicly from `foundation`, but uses non-watertight Möller-Trumbore and 2-wide nodes.
- **Pros/cons:** A: already public in L0 `foundation` for any crate to use, simple; B: faster and watertight for solid classification/booleans/CAD, currently `mod tree` (private to `mesh-kernel`).
- **Recommended winner and why:** Either keep both intentionally with clearly documented roles (`foundation::bvh` as lightweight general-purpose f32/f64 ray/AABB query vs `mesh-kernel::tree` as precision watertight `f64` mesh spatial index) OR, better long-term, promote `mesh-kernel::tree`'s watertight QBVH into `foundation` (or a shared `bvh` module) so `domains/render`, `domains/physics`, and `mesh-kernel` share one high-performance watertight BVH without duplicating a third copy.
- **Migration effort:** L — exposing QBVH generically across `f32`/`f64` and reconciling callers across `foundation`, `mesh-kernel`, and `domains/render`.
- **Risk:** high — `mesh-kernel/tests/spatial_{facade,hard,robust}.rs` test extreme subnormal/far-origin watertight edge cases; any regression breaks solid booleans.
- **Crosses slice boundaries:** yes; `domains/render/path-tracer`, `domains/physics`, `parry3d` (R26), `broadsword:` residual Embree (B01).
- **Replacement-plan overlap:** R26 (`parry3d`, `remove`, P1, RW1) and B01 (`embree`, `remove`, P1, RW1).

### D16: 3D math primitives, wrapper structs, and deterministic trigonometry
- **Job:** Represent 3D vectors, quaternions, 4×4 matrices, transforms, and AABBs, and compute cross-platform deterministic `sin`/`cos`.
- **Implementations:**
  - A: `core/foundation/src/{vec,mat,quat,transform,aabb}.rs` — Canonical `Vec3`/`DVec3`, `Mat4`/`RowMat4`/`DMat3`, `Quat`/`DQuat`, `Transform`, `Aabb3`/`DAabb3`.
  - B: `core/adaptive-geom/src/quant.rs:65-115` — Raw `[f32; 3]` math functions (`add3`, `sub3`, `scale3`, `dot3`, `cross3`, `len_sq3`, `len3`, `normalize3_or`, `compute_aabb`) because `adaptive-geom` does not depend on `foundation`. Plus `core/adaptive-geom/src/trig.rs:1-66` — custom Taylor-series deterministic `sin_cos(f32)` to avoid OS libm rounding differences (while `libm 0.2.16` is already in workspace dependencies and used by `crash-sim`/`navigation`, R18).
  - C: Nominal compatibility wrapper types in `core/scene/src/math.rs:13-240` (`scene::math::{Vec3, Quat, Mat4}`), `core/scene/src/transform.rs:8-71` (`scene::transform::Transform`), `core/mesh-kernel/src/vec3.rs:12-128` (`mesh_kernel::vec3::Vec3`), and `core/mesh-kernel/src/broadphase.rs:11-23` (`mesh_kernel::broadphase::Aabb`). These delegate internally to `foundation` (good!), but remain distinct nominal Rust types requiring conversions at crate boundaries.
- **How they differ:** `scene` and `mesh-kernel` have already migrated their implementations onto `foundation`, leaving only nominal wrapper structs (`scene::math::Vec3` vs `foundation::vec::Vec3`, `mesh_kernel::vec3::Vec3` vs `foundation::vec::DVec3`). `adaptive-geom`, however, still reimplements basic 3D vector ops and AABB calculation from scratch and adds a private deterministic `sin_cos` whose accuracy degrades outside a few turns (`trig.rs:9`).
- **Pros/cons:** A: single tested math foundation; B: avoids a `foundation` edge in `adaptive-geom` at the cost of duplicating vector/AABB math and maintaining a limited-range trig polynomial; C: preserves legacy crate APIs but forces `.into()`/`.to_foundation()` boilerplate across callers.
- **Recommended winner and why:** Standardize on `foundation::{vec,mat,quat,transform,aabb}`: migrate `adaptive-geom` to depend on `foundation` (or share deterministic `sin_cos` via `foundation` / workspace `libm` R18 so every crate needing bit-exact cross-OS trig uses one implementation), and gradually replace nominal wrapper types in `scene` and `mesh-kernel` with `pub use foundation::...` type aliases where API stability permits.
- **Migration effort:** M — `adaptive-geom` internal cleanup is S; collapsing nominal wrapper structs in `scene`/`mesh-kernel` touches downstream `platform/`/`domains/` callers (M).
- **Risk:** medium — `scene::math::Mat4` is row-major (`RowMat4`) while `foundation::mat::Mat4` is column-major; `mesh_kernel::vec3::Vec3::normalized` has a fast-path + scaled-hypot fallback; care is needed not to break conventions or precision contracts.
- **Crosses slice boundaries:** yes; `domains/physics/{crash-sim,crash-sim-core,crash-sim-io}` and `platform/navigation` use `libm` (R18); `domains/render` and `host/` convert between `scene::math` and `foundation`.
- **Replacement-plan overlap:** R18 (`libm`, `keep-for-now`, P3) and V04 (`RTM`, `replace-in-house`, P2).

### D17: Mesh simplification and meshlet clustering (`meshopt` vs owned in-house)
- **Job:** Simplify triangle meshes via Quadric Error Metrics (QEM) and partition meshes into bounded GPU/LOD meshlet clusters.
- **Implementations:**
  - Simplification:
    - A: `core/adaptive-geom/src/optimize.rs:193-339` — `simplify_qem` and `simplify_qem_with_locks` backed by external `meshopt 0.7.0` (runtime default).
    - B: `core/adaptive-geom/src/simplify.rs:1-1288` (and wrappers `simplify_qem_owned` / `simplify_qem_with_locks_owned` at `optimize.rs:230-285`) — In-house Garland-Heckbert QEM with Hoppe attribute quadrics (`simplify_owned`, `simplify_owned_with_attributes`).
  - Meshlet clustering:
    - C: `core/adaptive-geom/src/optimize.rs:344-398` — `build_meshlets` backed by `meshopt::build_meshlets` + `compute_meshlet_bounds`.
    - D: `core/adaptive-geom/src/cluster.rs:1-1729` — In-house Morton-code spatial meshlet clusterizer (`clusterize_mesh`, `clusterize_mesh_chunked`, `MAX_CLUSTER_TRIS = 128`, `MAX_CLUSTER_VERTS = 128`) with quantized bounds & normal cones (`quant.rs`).
- **How they differ:** A/C delegate to C++ `meshoptimizer` via `meshopt`; B/D are pure-Rust owned implementations designed to replace `meshopt` after parity proof (`core/adaptive-geom/tests/simplify_parity.rs`, `examples/simplify_parity_bench.rs`). Note that C produces `MeshletBatch` (`u8` local indices) whereas D produces quantized `Cluster` / `ClusterGroup` for `ClusterDag`.
- **Pros/cons:** Intentional parallel development lets differential parity tests compare triangle counts, Hausdorff error, runtime, and RSS directly against `meshopt`, at the temporary cost of maintaining two simplifiers and two meshlet builders.
- **Recommended winner and why:** Keep both on purpose until the R21 parity gate (`REPLACEMENT-PLAN.md` R21, RW1) passes; then make `simplify_owned` the runtime default, retire `optimize.rs`'s `meshopt` runtime path (keeping `meshopt` dev-only as oracle per X6), and unify meshlet generation around `cluster.rs` (adding vertex-cache/overdraw/fetch optimization if needed).
- **Migration effort:** L — gated on R21/R10/R12 parity proof and `adaptive-render` integration.
- **Risk:** high — LOD silhouette quality, crack-free border locking, and frame-time budgets are sensitive to QEM collapse order.
- **Crosses slice boundaries:** yes; `domains/render/adaptive-render` consumes `adaptive-geom`.
- **Replacement-plan overlap:** R21 (`meshopt`, `replace-in-house`, P1, RW1).

### D18: Deterministic PRNGs
- **Job:** Generate deterministic pseudo-random numbers for reproducible procedural geometry, mock assets, randomized numerical algorithms, tests, and benchmarks.
- **Implementations:**
  - A: `core/foundation/src/rng.rs:1-120` — `Rng` (SplitMix64 seeding + Xoshiro256++) and `SplitMix64` (re-exported by `core/mesh-kernel/src/gen.rs:40` as `SeededRng`).
  - B: `core/agent-api/src/asset_gen/provider.rs:730-736` — Private `fn splitmix64(state: &mut u64) -> u64`, exact duplicate of `foundation::rng::SplitMix64` even though `agent-api` depends on `foundation`.
  - C: `core/numerics/src/sparse_eigen.rs:261-274` — Private `pseudo_random` using xorshift64 (note `foundation` is an optional dep of `numerics` behind `feature = "nedo"`).
  - D: Ad-hoc LCG (`state.wrapping_mul(6364136223846793005).wrapping_add(1)`) and `xorshift64*` copies in `core/live-link/src/studio_bridges.rs:294`, `core/asset-db/examples/packed_graph_bench.rs:36` (`Rng64`), `core/asset-db/examples/asset_db_bench.rs:35`, `core/adaptive-geom/tests/simplify_parity.rs:360`, `core/mesh-kernel/examples/spatial_bench.rs:68`, `core/mesh-kernel/tests/rounded.rs:167`, `core/threads/examples/speedup.rs:9`, and `core/foundation/tests/base64_codec.rs:15`.
- **How they differ:** `foundation::rng` provides well-tested SplitMix64 + Xoshiro256++ with float/range helpers. Inline LCGs have weaker low-bit quality and scatter magic constants across 10+ files.
- **Pros/cons:** A: clean, documented, good statistical properties; B/C/D: unnecessary copy-paste (especially B and `foundation/tests/base64_codec.rs` which is inside `foundation` itself!).
- **Recommended winner and why:** Standardize on `foundation::rng::{Rng, SplitMix64}` across `core/` (keep `sparse_eigen.rs`'s tiny 12-line xorshift only if `numerics` must remain zero-workspace-dep when `nedo` is disabled, or make `foundation` a non-optional dep of `numerics`).
- **Migration effort:** S — swap ~10 small call sites to `foundation::rng`.
- **Risk:** low — for `provider.rs` (B), `foundation::rng::SplitMix64` produces identical bits if initialized identically, preserving deterministic mock asset digests; verify `tests/asset_gen_core.rs`.
- **Crosses slice boundaries:** yes (other slices likely also have inline LCGs).
- **Replacement-plan overlap:** none.

### D19: Undo / redo history systems
- **Job:** Record reversible mutations against a document, support undo/redo stacks with bounded capacity, and allow command coalescing or replay.
- **Implementations:**
  - A: `core/foundation/src/undo.rs:1-269` — `Command<D>` (returns `Result<(), String>`, `try_merge`), `History<D>` with `VecDeque` capacity cap, `dropped` counter, undo groups (`begin_group`/`commit_group`/`abort_group`), `undo`/`try_undo`, `redo`/`try_redo`, `UndoError`.
  - B: `core/mesh-kernel/src/undo.rs:1-159` — Wraps `foundation::undo::History<D>`, but defines a parallel, incompatible public API: `CommandError`, `UndoError` (`InvalidCap`/`ApplyFailed`/`UndoFailed`/`RedoFailed`), `Command<D>` (returns `Result<(), CommandError>`, `merge` instead of `try_merge`), and `History<D>` (omits groups, `undo`/`redo` return `Result<bool, UndoError>`).
  - C: `core/agent-api/src/lib.rs:180,241-382` — `AgentSession` maintains its own `history: Vec<HistoryEntry>` cloning the full `entities`/`spawn_pos`/`goal_pos` snapshot on every `apply`, with custom `undo()` (no redo, no cap beyond `budget.max_commands`) and `replay()`.
- **How they differ:** A and B share the same backing implementation via an adapter (`CommandAdapter`), yet callers face two subtly incompatible `Command` traits and `UndoError` enums. C uses state-snapshot undo rather than reversible `Command` objects, and doesn't support redo or grouped transactions.
- **Pros/cons:** A: complete (groups, cap, merge, `try_undo`/`try_redo`), lives in `foundation`; B: cleaner error distinction (`ApplyFailed` vs `UndoFailed` vs `RedoFailed`), but duplicates 159 lines of wrapper boilerplate; C: simple for small `AgentSession` state, but O(N) memory per step and no redo.
- **Recommended winner and why:** Standardize on `foundation::undo::History` — upgrade `foundation::undo::UndoError` to distinguish apply/undo/redo failures (absorbing B's one improvement) so `mesh-kernel` can re-export `foundation::undo` directly rather than wrapping it with a divergent trait. Evaluate migrating `AgentSession` to `foundation::undo::History` if redo or grouped brief execution is needed (otherwise keep C's snapshot log as a specialized deterministic audit/replay log).
- **Migration effort:** M — update `foundation::undo::UndoError` and migrate `mesh-kernel/tests` + callers.
- **Risk:** medium — breaking trait/error changes for existing `foundation::undo` and `mesh-kernel::undo` callers.
- **Crosses slice boundaries:** no within `core/` (check `host/desktop-studio` and `platform/ui` in other slices for additional undo stacks!).
- **Replacement-plan overlap:** none.

### D20: Dynamic value trees and binary/text serialization stacks
- **Job:** Represent dynamically typed data trees and serialize/deserialize versioned structures to text and compact binary formats.
- **Implementations:**
  - Value trees (6 distinct enums in `core/`):
    - A: `core/foundation/src/serial.rs:12-22` (`foundation::serial::Value` — Null/Bool/Int/Float/Str/Bytes/List/Map) with canonical text (`bstext 1`), canonical binary (`BSBN`), and schema migration pipeline.
    - B: `core/foundation/src/json.rs:53-62` (`JsonValue`) and `core/scene/src/json.rs:4-11` (`scene::json::Value`).
    - C: `core/reflect/src/value.rs:7-17` (`reflect::Value` — typed Bool/I64/U64/F64/Text/List/Struct/Option/Enum) + `core/reflect/src/text.rs` (versioned schema-checked text) + `core/reflect/src/msgpack.rs:34-57` (`MpValue` + MessagePack codec) + `core/reflect/src/command.rs:19-29` (`Loose`, an untyped JSON-like tree duplicating `JsonValue`!) + `core/reflect/src/varint.rs` (LEB128/zigzag).
    - D: `core/live-link/src/level_document.rs:102-112` (`level_document::Value` — Bool/Number/Text/Vec3/Entity/Asset).
  - Binary/compressed persistence codecs:
    - E: `core/asset-db/src/codec.rs:1-279` — `bsdc-rkyv-lz4` (`rkyv 0.8` + `bytecheck` + `lz4_flex` with pre-allocation size cap `decompress_lz4_size_prepended_guarded`).
    - F: `core/live-link/src/land.rs:1262-1285` — Direct `lz4_flex::block::compress_prepend_size` + manual size-prefix check + `decompress_size_prepended` (duplicating `asset-db::codec::decompress_lz4_size_prepended_guarded` even though `live-link` already depends on `asset-db`!).
    - G: `core/scene/src/format.rs:1-363` (`SceneFile` custom schema-1 text format + `Migration`) and `core/asset-db/src/store.rs:1-60` (`bsdb-v1` key-value text manifest).
- **How they differ:** Some formats have distinct domain needs (`reflect::Value` is descriptor-driven; `bsdc-rkyv-lz4` is zero-copy indexed cache; `level_document::Value` has `Entity`/`Asset` refs). However, there is unnecessary overlap: `reflect::command::Loose` is a near-clone of `foundation::json::JsonValue` (with conversion methods right at `command.rs:48-84`), `reflect::msgpack::MpValue` duplicates `foundation::serial::Value`, `live-link/src/land.rs` reimplements guarded LZ4 block decompression instead of reusing `asset_db::codec`, and `foundation::serial` (`bstext 1`/`BSBN`) overlaps with `reflect::{text,msgpack}` and `scene::format`.
- **Pros/cons:** Proliferating ad-hoc value enums and wire formats increases maintenance, security audit surface (decompression bombs, depth limits, non-finite float handling), and conversion glue.
- **Recommended winner and why:** Keep domain-specific schemas (`reflect::Value`, `level_document::Value`, `rkyv` zero-copy index during R35 transition), but collapse redundant generic copies: replace `reflect::command::Loose` with `foundation::json::JsonValue`, have `live-link/src/land.rs` call `asset_db::codec::decompress_lz4_size_prepended_guarded` (simplifying R20 `lz4_flex` replacement later), and decide whether `foundation::serial` (`bstext`/`BSBN`) or `reflect::{text,msgpack}` is the canonical general-purpose binary/text persistence layer for RW3 (R35/R42).
- **Migration effort:** L — incremental: LZ4 guard dedup is S; replacing `Loose` is S/M; consolidating `foundation::serial` vs `reflect` codecs is L.
- **Risk:** medium — persisted file/cache compatibility must be preserved for existing project files (`D07`/`D08` in `REPLACEMENT-PLAN.md`).
- **Crosses slice boundaries:** yes; `host/studio-ui` (`serde`, R42) and `platform/`/`domains/` consumers of `rkyv`/`lz4_flex`/`foundation::serial`.
- **Replacement-plan overlap:** R20 (`lz4_flex`, `replace-in-house`, P3), R35 (`rkyv`, `replace-in-house`, P2), R42 (`serde`, `replace-in-house`, P3).

### D21: Level document formats and entity models (`BSLEVEL 1`, `BSLEVEL 2`, `BuiltLevel`)
- **Job:** Represent a playable game level (entities, transforms, spawn/goal, assets, terrain) and persist/load it.
- **Implementations:**
  - A: `core/live-link/src/level.rs:1-805` — `BSLEVEL 1` (`LEVEL_HEADER`, `LevelBiome`, `LevelEntity`, `LevelEntityKind::{PlayerSpawn, Crystal, PatrolDrone, Prop}`, `TerrainHeightfield`, non-atomic `fs::write`).
  - B: `core/live-link/src/level_document.rs:1-1417` — `BSLEVEL 2` (`LEVEL_DOCUMENT_HEADER`, `LevelDocument`, asset manifest, prefabs, arbitrary components, land/water/paths/plants/sequences, atomic `write_level`, and `LevelDocument::from_text` already imports `BSLEVEL 1` via `convert.rs`).
  - C: `core/agent-api/src/lib.rs:76-95` + `core/agent-api/src/brief_exec.rs` — `agent_api::LevelEntity` (`id: String`, `role: String`, `pos: [f64; 3]`, `scale: [f64; 3]`, `asset_id`, `material`) and `BuiltLevel`, a third disconnected level representation built by text briefs without emitting a `LevelDocument`.
- **How they differ:** A is a fixed-game v1 format (`f32` positions, 4 hardcoded entity kinds). B is the general v2 level format with asset hashing, prefabs, and backward-compatible v1 reading. C is an agent-sandbox-only struct (`f64` positions, string IDs) that cannot be directly saved/loaded as a `BSLEVEL 2` file.
- **Pros/cons:** B supersedes A and already converts v1 files on load; keeping A's writer alive splits tooling (`desktop-studio` / `game-editor` / `game-runtime`) across two schemas. C forces agents and games to use incompatible level representations.
- **Recommended winner and why:** Standardize on `live_link::level_document::LevelDocument` (`BSLEVEL 2`). Keep `BSLEVEL 1` read-only for backward-compatible import in `level_document/convert.rs` (deprecating v1 save), and add a converter or direct emission from `agent-api::brief_exec` into `LevelDocument`.
- **Migration effort:** M — migrate remaining v1 writers to `LevelDocument` and bridge `BuiltLevel` -> `LevelDocument`.
- **Risk:** medium — `BSLEVEL 1` tests and older sample levels must remain readable via `LevelDocument::from_text`.
- **Crosses slice boundaries:** yes; `domains/game/{game-editor,game-runtime}`, `host/desktop-studio`.
- **Replacement-plan overlap:** none (relates to L1/L3 old-file compatibility in RW2).

### D22: Command and capability registries
- **Job:** Register named, versioned, machine-discoverable operations with typed input/output schemas, readiness/permission checks, and JSON invocation for UI, scripts, and AI agents.
- **Implementations:**
  - A: `core/reflect/src/command.rs:1-770` — `Commands<C>`, `Command<C>`, `CommandDesc` (versioned `area.action@v`, `Effect`, `TypeDesc` inputs/answer via `reflect!`, `ready` predicate, `Loose`/JSON dispatch, `Refusal`). Explicitly states at lines 3-5: *"Buttons, menus, keys, scripts and agents all call the same commands, by name and with the same inputs."*
  - B: `core/agent-api/src/capabilities.rs:1-2714` — `CapabilityRegistry`, `CapabilityDescriptor`, `CapabilityContract`, `ParameterSpec`, `ParamValue`, `OutputShapeSpec`, `PermissionScope`, `CapabilityBudget`, `ProviderRegistry`, `BackendDescriptor` (`BackendMaturity`), with its own JSON schema serialization and parameter validation.
- **How they differ:** A is generic over a mutable context `C` and derives input/output schemas automatically from `reflect::TypeDesc`. B is hand-authored metadata for 14 engine capability domains (with backend maturity, licensing, and sandbox budgets/permissions) and validates untyped `JsonValue` maps via `ParamValue` instead of `reflect`. `agent-api` does not depend on `reflect`.
- **Pros/cons:** A: DRY (schemas cannot drift from Rust structs) and unifies UI/script/agent commands; B: models multi-backend providers, licensing, maturity, and permission/budget policies that `reflect::command` lacks, but requires manually maintaining 2,700 lines of hand-built descriptors and param validation.
- **Recommended winner and why:** Keep distinct responsibilities (provider/policy/budget metadata in `agent-api` vs runtime command execution in `reflect`), OR bridge `reflect::command::CommandDesc` as the schema source for `agent-api` contracts so command parameter schemas are not defined twice when studio/host tools are exposed to agents.
- **Migration effort:** L — introducing `reflect` as a dependency of `agent-api` and generating `CapabilityContract` parameter/output specs from `TypeDesc`.
- **Risk:** medium — `core/agent-api/tests/capabilities_protocol.rs` pins exact `v1` capability JSON wire format.
- **Crosses slice boundaries:** yes; `host/studio`, `host/desktop-studio`, `host/agent-model` expose commands/tools over both mechanisms.
- **Replacement-plan overlap:** none.

### D23: Subprocess JSON-RPC runner, bounded pipe readers, and mock PNG encoder in `core/agent-api`
- **Job:** Spawn a local worker subprocess, write a JSON request to stdin, read bounded stdout/stderr concurrently with timeout & kill-on-timeout, and decode inline Base64 or file-backed artifacts; also synthesize deterministic PNG bytes for mock providers.
- **Implementations:**
  - Subprocess JSON-RPC + bounded pipe readers (two independent copies in the same directory):
    - A: `core/agent-api/src/asset_gen/adapters/diffusers.rs:577-760,1195-1215` — `read_stream_bounded`, `BoundedReadOutcome`, `run_subprocess_json` (3 detached `thread::spawn` pipe workers, `try_wait` poll loop, `kill_and_wait`, inline `data_base64`/`bytes_base64` artifact decoding).
    - B: `core/agent-api/src/asset_gen/adapters/onnx_trt.rs:559-770,1368-1455` — `read_bounded` / `read_bounded_lossy`, `ReadBoundedError`, CLI runner (3 detached `thread::spawn` pipe workers, `try_wait` poll loop, `recv_before_deadline`, inline `data_base64`/`bytes_base64` + `work_dir`-contained `path`/`file_path` artifact decoding).
  - Uncompressed PNG encoder:
    - C: `core/agent-api/src/asset_gen/provider.rs:841-892` — Hand-rolled uncompressed zlib-stored RGBA PNG writer (`encode_png_rgba`, `write_png_chunk`, plus duplicated `crc32`/`adler32` per D05). Cross-slice: `png` crate (`REPLACEMENT-PLAN.md` R27) is used across 4 crates (`mediaio`, `studio-render`, `studio-ui`, `texture-author`).
- **How they differ:** A and B do the exact same bounded subprocess JSON-RPC job with slightly different error/timeout/oversized-stdout handling: A kills the child immediately during the poll loop when stdout exceeds `MAX_RESPONSE_BYTES` (`diffusers.rs:744`), whereas B only checks `stdout_rx` after the child exits (`onnx_trt.rs:766`), meaning a runaway child in B can run until `timeout_ms` even after tripping the byte limit!
- **Pros/cons:** A's early-kill on oversized stdout is strictly safer than B's post-exit check; duplicating ~300 lines of subtle pipe/thread/timeout/artifact code across two sibling files guarantees bug fixes only land in one of them. C's tiny uncompressed PNG writer avoids pulling `png` into L0 `agent-api`, which is reasonable once it reuses `foundation::hash::{Crc32, adler32}`.
- **Recommended winner and why:** Extract one shared `core/agent-api/src/asset_gen/adapters/subprocess.rs` (based on `diffusers.rs`'s early-kill polling logic + `onnx_trt.rs`'s `work_dir` containment) and shared `decode_artifacts` helper used by both `diffusers.rs` and `onnx_trt.rs`. Keep `encode_png_rgba` in `provider.rs` (to keep L0 `agent-api` dependency-free) after replacing its inline `crc32`/`adler32` with `foundation::hash` (D05) — or replace it once R27's owned PNG encoder lands in a lower layer.
- **Migration effort:** M — extract ~250 shared lines inside `core/agent-api/src/asset_gen/adapters/`.
- **Risk:** low — both adapters are heavily covered by `core/agent-api/tests/asset_gen_adapters.rs` using `fake-asset-worker`.
- **Crosses slice boundaries:** yes (for PNG encoding, R27 in `platform/mediaio` & `domains/`).
- **Replacement-plan overlap:** R27 (`png`, `replace-in-house`, P2, RW2) for `encode_png_rgba`; none for subprocess runner.

### D24: Linear algebra and FFT primary vs `*_std` implementations in `core/numerics`
- **Job:** Perform dense linear algebra decompositions (LU, Cholesky, QR, SVD, symmetric eigen) and Fast Fourier Transforms (FFT/IFFT).
- **Implementations:**
  - Dense/sparse linear algebra:
    - A: `core/numerics/src/dense.rs:1-1228` & `core/numerics/src/sparse.rs:1-655` — Primary `faer 0.24.4`-backed decompositions (`lu`, `cholesky`, `solve_qr_least_squares`, `svd`, `lstsq`, `symmetric_eigen_faer`, sparse `Llt`/`Lu`) alongside pure-`std` `*_std` reference implementations (`lu_std`, `cholesky_std`, etc.) and SIMD AVX2+FMA `dot_slice_f64`.
  - FFT:
    - B: `core/numerics/src/fft.rs:1-428` + `core/numerics/src/fft/prepared.rs` — Primary `rustfft 6.4.1`-backed `FftPlan`/`FftPlanF32`/`PreparedFft` (arbitrary lengths) alongside pure-`std` radix-2 Cooley-Tukey `fft_std`/`ifft_std`.
- **How they differ:** `faer`/`rustfft` handle arbitrary sizes and SIMD performance; `*_std` versions are simpler reference implementations (`fft_std` is power-of-two only) preserved for differential parity testing and benchmarking.
- **Pros/cons:** Keeping `*_std` in library source adds maintenance surface, but provides zero-dependency numerical oracles and (for FFT) a stepping stone toward R37 replacement.
- **Recommended winner and why:** Keep both on purpose per `REPLACEMENT-PLAN.md`: `faer` is `keep-for-now` (R13) and `rustfft` is `replace-in-house` (R37, RW2). Consider gating `dense::*_std` behind `#[cfg(any(test, feature = "std-oracle"))]` if they are unused at runtime, while expanding owned FFT toward mixed-radix parity for R37.
- **Migration effort:** S — optional feature-gating of unused `*_std` paths after verifying benchmark/test callers.
- **Risk:** low — parity suites (`tests/ref_suite.rs`, `tests/fft_prepared.rs`, `tests/solver_rechecks.rs`) lock exact tolerances.
- **Crosses slice boundaries:** yes; `platform/game-audio` also depends directly on `rustfft` (R37) — N1/G8/M4 should share one owned FFT rather than building two.
- **Replacement-plan overlap:** R13 (`faer`, `keep-for-now`, P2) and R37 (`rustfft`, `replace-in-house`, P2, RW2).

### D25: Error-handling conventions across `core/`
- **Job:** Report fallible operation outcomes cleanly across public crate APIs.
- **Implementations:**
  - A: Typed domain `enum FooError` implementing `fmt::Display + std::error::Error` — dominant pattern across `foundation` (`UndoError`, `SerialError`, `NativeError`, `DynLibError`, `PluginError`, `Base64Error`, `BroadphaseError`, `TransformError`), `asset-db` (`AssetDbError`, `CdcError`), `agent-api` (`AgentError`, `Workflow*Error`, `GlobError`, `PatchError`, `PointerError`, `DecodeError`), `scene` (`GltfError`, `UsdError`, `FormatError`, `CharacterError`, etc.), `mesh-kernel`, `numerics`, `reflect`, `threads`, `live-link` (`LiveLinkError`, `LevelError`, `JitterError`).
  - B: Raw `Result<T, String>` in public APIs — `core/foundation/src/{json_form.rs:16-376,free_file.rs:8,undo.rs:34-35,serial.rs:640}`, `core/live-link/src/{land.rs:188-731,studio_bridges.rs:6-1600,studio_bridges/glb.rs:41-129,audio_out.rs:13}`, `core/adaptive-geom/src/cluster.rs:31-52`, `core/asset-db/src/catalog.rs:913` & `catalog/{gltf,json}.rs`, `core/agent-api/src/asset_gen/adapters/http.rs:457` (`base64_decode`), `core/reflect/src/command.rs:290,588`.
  - C: Opaque string-wrapper error structs (`core/foundation/src/json.rs:9` `JsonError(pub String)`, `core/mesh-kernel/src/undo.rs:11` `CommandError { pub message: String }`) vs structured `{ kind, offset/line }` error structs (`core/scene/src/json.rs:31`, `core/foundation/src/flat_toml.rs:52`, `core/reflect/src/{semver.rs:584,varint.rs:50}`).
- **How they differ:** Callers of A/C can programmatically match failure categories (e.g., `NotFound` vs `Io` vs `CorruptStore`) and chain `std::error::Error::source()`; callers of B cannot match error causes without fragile substring matching (`err.contains(...)`, seen in tests like `audio_out.rs:398`). Also note `core/reflect/src/text.rs:48` uses a clean local `errors!` macro while other crates hand-write verbose `Display` impls.
- **Pros/cons:** A: idiomatic, composable, matchable; B: quick to write for internal/prototype modules, leaks untyped strings into public APIs (`live-link::land`, `studio_bridges`, `foundation::json_form`).
- **Recommended winner and why:** Standardize public `core/` APIs on typed error enums (or `{ kind, location }` structs for parsers) implementing `Display + std::error::Error`. Reserve `Result<_, String>` only for closure callbacks where callers supply arbitrary domain failures (or generic `E: Display`).
- **Migration effort:** M — introduce `LandError` / `BridgeError` / `JsonFormError` incrementally without breaking all crates at once.
- **Risk:** low — compile-time checked by Rust; test assertions on formatted `Display` strings remain valid.
- **Crosses slice boundaries:** yes; `platform/`, `domains/`, and `host/` inherit `Result<_, String>` from `core/` APIs like `foundation::json_form` and `live-link`.
- **Replacement-plan overlap:** none.

### D26: Test temporary-directory RAII guards
- **Job:** Create an isolated, collision-free temporary directory for integration/unit tests and clean it up automatically on drop.
- **Implementations:**
  - 13 separate definitions across `core/`:
    - `core/foundation/tests/plugin.rs:34` (`struct TempDir(PathBuf)`)
    - `core/foundation/tests/dynlib.rs:10` (`struct TempDir`)
    - `core/foundation/tests/native.rs:22` (`struct TempDir`)
    - `core/foundation/tests/file_id.rs:8` (`struct TempDir(PathBuf)`)
    - `core/foundation/src/plugin.rs:473` (`struct TempDir(PathBuf)`)
    - `core/asset-db/tests/asset_db.rs:13` (`struct TempDir`)
    - `core/asset-db/tests/watcher_cache.rs:18` (`struct TempDir`)
    - `core/asset-db/tests/store_audit.rs:13` (`struct TempDir`)
    - `core/asset-db/tests/codec_adversarial.rs:10` (`fn temp_dir` — no Drop cleanup!)
    - `core/asset-db/tests/refresh.rs:48` (PID-only path, no atomic counter, no Drop!)
    - `core/agent-api/tests/asset_gen_adapters.rs:242` (`struct TempDirGuard`)
    - `core/agent-api/tests/asset_gen_config.rs:19` (`struct TempDirGuard`)
    - `core/agent-api/tests/{workflow_manifest.rs:140,workflow_schedule.rs:149,cached_provenance.rs:50}` (`scratch_dir` / PID-only path) and `core/scene/examples/usd_bench.rs:100`.
- **How they differ:** Some use `AtomicU64` + PID + `Drop` (`asset_db.rs`, `asset_gen_adapters.rs`); others use PID-only without a counter (`refresh.rs:48`, `cached_provenance.rs:50`, `free_file.rs:41`), which can collide if two tests run concurrently in the same binary; others leak directories in `/tmp` on panic (`codec_adversarial.rs:10`).
- **Pros/cons:** Copy-pasting 13 variations wastes effort and creates flaky parallel test runs and `/tmp` clutter.
- **Recommended winner and why:** Add one tiny, zero-dependency `foundation::test_temp_dir` (or `TempDir` helper gated or in a small `foundation` module) using PID + `AtomicU64` + `create_dir_all` + `Drop` cleanup, and migrate all 13 sites to it.
- **Migration effort:** S — mechanical test-only replacement across 4 crates.
- **Risk:** low — test-only code; eliminates existing race hazards in PID-only tests.
- **Crosses slice boundaries:** yes; `platform/`, `domains/`, `host/`, and `broadsword:` tests almost certainly have dozens more copies.
- **Replacement-plan overlap:** none.

### D27: Native audio output (`WinmmAudioOut` in L0 `core/live-link` vs SDL3 in L1 `platform/audio-device`)
- **Job:** Open the OS audio playback endpoint and stream PCM16 audio buffers.
- **Implementations:**
  - A: `core/live-link/src/audio_out.rs:1-432` — `WinmmAudioOut`, directly linking Win32 `winmm` (`waveOutOpen`, `waveOutPrepareHeader`, `waveOutWrite`, etc.) with 4 heap-stable PCM16 slots on Windows and a no-op stub on Linux/non-Windows. Re-exported by `core/live-link/src/lib.rs:17` and `domains/game/game-runtime/src/lib.rs:14` (`GameAudioOut`), and wrapped on Windows by `host/desktop-studio/src/studio_audio.rs:252`.
  - B (cross-slice): `platform/audio-device/src/backend/sdl.rs:88-301` — Cross-platform SDL3 audio stream backend (`SDL_OpenAudioDeviceStream`), using staged `sdl3` (`REPLACEMENT-PLAN.md` N10).
- **How they differ:** A is Windows-only legacy `winmm` FFI sitting inside L0 `core/live-link` (violating the architectural separation where OS device backends belong in L1 `platform/`), and degrades silently on Linux. B is cross-platform (Linux + Windows via staged SDL3) and lives in L1 `platform/audio-device`. `host/desktop-studio/src/studio_audio.rs` currently maintains bridge code to keep `WinmmAudioOut` on Windows while using SDL3/Linux paths elsewhere.
- **Pros/cons:** A: zero external deps on Windows, but Windows-only, higher latency (`waveOut`), and misplaced in L0 `live-link`; B: cross-platform, supports capture + playback + hot-plug, proper L1 placement, backed by `sdl3` (`keep-for-now`, N10).
- **Recommended winner and why:** Standardize on `platform/audio-device` (SDL3 backend, N10) for both Linux and Windows, and remove `WinmmAudioOut` from L0 `core/live-link` once `game-runtime` and `desktop-studio` Windows audio parity is verified under M1/U1/G7.
- **Migration effort:** M — migrate `domains/game/game-runtime` and `host/desktop-studio/src/studio_audio.rs` on Windows to `platform/audio-device`, then remove `core/live-link/src/audio_out.rs`.
- **Risk:** medium — requires verifying headless Windows CI and live Windows device playback/latency under SDL3.
- **Crosses slice boundaries:** yes; `platform/audio-device`, `domains/game/game-runtime`, `host/desktop-studio`.
- **Replacement-plan overlap:** N10 (`sdl3`, `keep-for-now`, P2 — explicitly notes *"staged Windows audio and gamepad boundary"*).

### D28: MCP stdio JSON-RPC server framing and dispatch loop
- **Job:** Serve Model Context Protocol (MCP) tools over newline-delimited JSON-RPC 2.0 on stdio, with protocol version negotiation, line-size caps, `initialize` gating (`NOT_INITIALIZED = -32003`), and `tools/list` / `tools/call` dispatch.
- **Implementations:**
  - A: `core/agent-api/src/mcp.rs:1-89` + `core/agent-api/src/mcp_server.rs:1-268` — Shared JSON-RPC 2.0 helpers (`parse_rpc_line`, `rpc_result`, `rpc_error`, `negotiate_mcp_version`) AND reusable `Server<T: Tools>` stdio loop (`MAX_LINE_BYTES = 1 MiB`, `NOT_INITIALIZED = -32003`, `ToolInfo`, `Part::{Text, Png}`).
  - B (cross-slice): `host/agent-model/src/mcp.rs:1-994` (and `host/agent-model/src/workflow_mcp.rs`) — Uses `agent_api::mcp` low-level helpers, but reimplements the entire stdio server loop, `MAX_LINE_BYTES = 1 MiB` (`mcp.rs:34`), `NOT_INITIALIZED = -32003` (`mcp.rs:32`), and `initialize`/`tools/list`/`tools/call` framing instead of using `agent_api::mcp_server::Server`.
  - C (cross-slice): `broadsword:crates/broadsword/src/mcp.rs:1-2190` — Independent MCP stdio server (same `SUPPORTED_VERSIONS`, `MAX_LINE_BYTES = 1 MiB`, two-lane concurrent reader + child-process execution) built on `broadsword`'s own `crate::json::J`.
- **How they differ:** A provides a clean trait-based `Server<T: Tools>` in `core/agent-api`. B adds `POLICY_DENIED = -32001` and custom structured payloads, which is why it bypassed `Server<T>` and rewrote the transport loop. C lives in the separate `broadsword` repo and intentionally isolates tool calls in child processes with concurrent read/write lanes.
- **Pros/cons:** Extending A (`mcp_server::Server`) with optional structured/policy error codes (like `POLICY_DENIED`) lets all Forge hosts (`host/studio`, `host/agent-model`, `host/desktop-studio`) share one protocol-compliant MCP transport instead of duplicating framing/versioning bugs.
- **Recommended winner and why:** Standardize Forge MCP servers on `core/agent-api/src/mcp_server.rs` (adding policy/custom JSON-RPC error support to `Tools::call`), migrating `host/agent-model/src/mcp.rs` onto it. Keep `broadsword:crates/broadsword/src/mcp.rs` separate because Broadsword has zero Forge dependencies and requires multi-lane child-process isolation.
- **Migration effort:** M — extend `agent_api::mcp_server::Tools` error return and refactor `host/agent-model/src/mcp.rs` to implement `Tools`.
- **Risk:** medium — MCP handshake, `notifications/initialized`, and `POLICY_DENIED` error codes are tested by `host/agent-model/tests/*mcp*.rs` and `host/desktop-studio/tests/agent/agent_mcp.rs`.
- **Crosses slice boundaries:** yes; `host/agent-model`, `host/studio`, `host/desktop-studio`, `broadsword:crates/broadsword/src/mcp.rs`.
- **Replacement-plan overlap:** none.

## Notes
- **Cleanly consolidated patterns verified (NOT listed as duplications):**
  - **SHA-256 hashing:** `core/asset-db/src/sha256.rs:3`, `core/numerics/src/nedo/weights.rs:73`, and `core/agent-api/src/asset_gen/types.rs:9` all delegate directly to `core/foundation/src/sha256.rs`.
  - **IEEE-754 `f16` conversion:** `core/numerics/src/nedo/weights.rs:73` re-exports `foundation::f16::{f16_to_f32, f32_to_f16}` cleanly (no duplicate in `core/`).
  - **Dynamic library loading:** `core/foundation/src/plugin.rs:122` and `core/scene/src/usd_backend.rs:20` both delegate to `core/foundation/src/dynlib.rs` (no duplicate `dlopen`/`LoadLibrary` in `core/`).
  - **DAG/graph cycle checks:** `core/threads/src/graph.rs` (`TaskGraph`), `core/asset-db/src/refresh.rs` (slot-indexed CSR Kahn batching), and `core/agent-api/src/workflow_schedule.rs` (workflow DAG scheduler) operate on very different graph representations and scheduling contracts, so they are legitimately separate.
  - **Thread pools vs blocking I/O threads:** `core/threads` (`Pool::shared`, `Pool::beside`, `spawn_beside`, R23/R31) is used by `asset-db` and `adaptive-geom` for CPU work, while raw `std::thread::spawn` in `agent-api/src/asset_gen/adapters/{diffusers,onnx_trt}.rs` is used only for blocking pipe I/O (consistent with `core/threads/src/lib.rs:9`), though the subprocess runner itself is duplicated (D23).
- **Suggestions for other slices to inspect:**
  - `platform/` and `domains/` slices should check how many copies of `fnv1a64`, `crc32`, `base64_encode`/`decode`, `FxHasher`, `atomic_write`, and `TempDir` exist outside `core/` (initial cross-slice scans already surfaced 12+ `fnv1a` copies, 3 `base64` copies, 4 `crc32` copies, 2 `FxHasher` copies in `domains/model/sculpting`, and 2 `atomic_write` copies in `host/desktop-studio`).
  - `platform/game-audio` and `core/numerics` both depend on `rustfft` (R37); the platform slice should ensure R37 builds one shared owned FFT rather than two.
  - `host/studio-ui`, `host/desktop-studio`, and `platform/ui` should be audited for additional undo stacks (relating to D19), JSON parsers (`serde_json` R43 vs `foundation::json`), and profiling calls (`foundation::trace` vs `profiler` D14).
  - `broadsword:` slice should check overlap between `broadsword:crates/broadsword/src/config.rs` (`NATIVE_DIR_KEYS`, still including residual `native_embree_dir` B01) and `core/foundation/src/native.rs` (`NativeLocator` / `NativeLib`).
