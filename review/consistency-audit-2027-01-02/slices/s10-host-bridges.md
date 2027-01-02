# Slice s10-host-bridges: Forge host: desktop-studio domain bridges and workspaces
Audited commit: forge b72d6b27 / broadsword main.
Scope summary: Read-only audit of all non-shell domain bridges, workspaces, scripts, fixtures, tests, examples, and docs under `host/desktop-studio/` (322 text/source files: 105 `src/*.rs`, 203 `tests/{art,cad,game,media,media_fixture,material_continuity,sim}/*.rs`, 9 `examples/*.rs`, and 5 `docs/*.md`). Excludes shell, session, app, live-script, agent, dev, and habit-editor modules owned by other host slices, noting cross-slice overlaps where observed.
Number of duplications found: 22.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | Multi-file staged atomic publication & rollback | 6 families (~22 sites) | Unified `bridge_support::publish_staged_dir_with_commit` upgraded with `FileId` verification | L | high | yes (shell) | high |
| D02 | Single-file atomic temp-file-and-rename writes | 3 families (~14 sites) | `bridge_support::atomic_write` / `atomic_write_with` (or promoted `foundation::fs`) | M | med | yes (shell, core) | high |
| D03 | Bridge name, output-dir & symlink path validation | 3 families (~20 sites) | `bridge_support::{validate_name, validate_output_dir, ensure_output_dir, resolve_child_path}` | M | med | yes (shell) | high |
| D04 | JSON serialization, string escaping & float formatting | 3 families (~38 files) | `foundation::json::JsonValue` + `to_json_canonical` / `to_json_pretty` | M | low | yes (core) | high |
| D05 | AssetDb transactional publication & rollback | 4 approaches (~25 sites) | Isolated worker/delta `AssetDb` + `asset_merge::merge_asset_db` (or `AssetDb` transaction API) | L | med | yes (core, shell) | high |
| D06 | 2D diagnostic plot / software raster canvas | 3 approaches (10 files) | `bridge_support::PlotCanvas` (extended with z-buffer / circle helpers if needed) | M | low | no | med |
| D07 | Scientific colormaps (`INFERNO`/thermal) & 2D bilinear grid sampling | 6 colormaps, 4 samplers | Shared colormap + bilinear sampler module in `bridge_support` or `sim-studio` | S | low | yes (domains/sim) | med |
| D08 | sRGB <-> linear transfer conversions | 2 approaches (7 files) | `color::linear::{srgb_to_linear_f32, linear_to_srgb_u8, linear_to_srgb_f64}` | S | low | yes (platform/color) | med |
| D09 | FNV-1a 64-bit hashing & IEEE CRC-32 | 3 FNV-1a, 2 CRC-32 | `foundation::hash::{fnv1a64, crc32}` | S | low | yes (core, host) | med |
| D10 | Streaming SHA-256 file hashing | 3 approaches (6 files) | `foundation::sha256::sha256_reader` (plus cancellable wrapper if needed) | S | low | yes (core) | med |
| D11 | PCM16 stereo WAV encoding & 44-byte RIFF header | 3 approaches (4 files) | `mediaio::wav` (add streaming header/writer helper there) | S | low | yes (platform/mediaio) | med |
| D12 | Float-to-PCM16 audio sample quantization | 3 formulas (6 sites) | Single shared helper (or `audio_device::sample_convert`) with explicit scaling contract | S | med | yes (platform/audio-device) | med |
| D13 | Decibel <-> linear gain conversions | 5 local copies | Single shared dB helper (`audio_dsp` or `audio_device::level_meter`) | S | low | yes (platform/audio-device, domains/audio) | low |
| D14 | PNG decoding to RGBA8 over `mediaio::png` | 4 wrappers | `mediaio::png::decode_png` / shared strict RGBA8 helper in `mediaio` | M | med | yes (platform/mediaio) | med |
| D15 | FFmpeg/FFprobe resolution, invocation, stderr tail & MP4 export pipelines | 3 subprocess wrappers; 2 MP4 exporters | Shared `media_delivery` subprocess runner + single consolidated movie export path | L | high | yes (platform/mediaio, shell) | high |
| D16 | Background worker execution & raw thread spawning | 3 concurrency models | `BackgroundComputePool` / `BridgeJob` for compute jobs; keep dedicated threads only for real-time audio I/O & pipe drain | M | med | yes (shell) | med |
| D17 | Workspace undo/redo history stacks | 6 stacks (5 in-slice + shell) | Keep domain-specific snapshots where payloads differ, but extract a shared bounded stack/save-point core | L | high | yes (shell) | med |
| D18 | Error handling style (typed `enum *Error` vs `Result<T, String>`) | 2 styles (60 files mix both) | Typed `enum *Error` on public bridge/workspace APIs; map to `String` only at UI/script boundaries | L | low | yes (shell) | med |
| D19 | IW5–IW8 `--script` verb arg parsing & artifact-dir resolution | 4 files (3–4 copies) | Shared `iw_script_common` helper module | S | low | no | med |
| D20 | Audio Studio offline editor (`audio_mix.rs`) vs `daw_workspace` & Linux-only `DeviceSink` vs `StudioAudioOut` | 2 editors; 2 live audio paths | Retire or delegate `audio_mix.rs` to `daw_workspace`; unify Windows/Linux SDL3 `DeviceSink` | L | med | yes (domains/audio, platform/audio-device) | high |
| D21 | Test temp-dir RAII guards (`Scratch`/`TempDir`) & 9× `crash_sim_bin()` copies | 49 temp guards; 9 binary locators | Shared test-support `ScratchDir` + `env!("CARGO_BIN_EXE_crash-race-cli")` | M | low | yes (tests/*) | med |
| D22 | Copy-pasted multi-file rollback test suites across bridges & `tests/*_rollback.rs` | 13 integration files + 13 inline suites | Consolidate publisher in D01 and run one thorough test suite on the shared publisher plus thin per-bridge smoke tests | M | low | yes (shell) | high |

## Findings

### D01: Multi-file staged atomic publication & rollback
- **Job:** Publish a set of generated artifacts (JSON manifests, PNG previews, WAVs, meshes, reports) into a target output directory all-or-nothing, refusing symlinks and rolling back replaced files if an intermediate write/backup/rename fails.
- **Implementations:**
  - A (`bridge_support` shared publisher): `host/desktop-studio/src/bridge_support.rs:1102` (`publish_staged_dir_impl`, `publish_staged_dir_with_commit`, `publish_staged_dir`) — used by `host/desktop-studio/src/daw_workspace/files.rs` and `host/desktop-studio/src/iw6_script.rs:213`.
  - B (13 copy-pasted `TrackedFile` + `StageCleanup` + `write_artifacts_atomically` + `stage_and_commit` implementations):
    - `host/desktop-studio/src/adaptive_render_bridge.rs:1679,1699,1784,1836`
    - `host/desktop-studio/src/cad_fem_bridge.rs:1981,2001,2092,2151`
    - `host/desktop-studio/src/crash_io_bridge.rs:1700,1714,1777,1828`
    - `host/desktop-studio/src/crash_race_bridge.rs:2187,2201,2268,2318`
    - `host/desktop-studio/src/crash_telemetry_bridge.rs:1295,1309,1376,1426`
    - `host/desktop-studio/src/daw_mixdown_bridge.rs:1865,1879,1940,1991`
    - `host/desktop-studio/src/dcc_lod_bridge.rs:1983,1997,2066,2116`
    - `host/desktop-studio/src/destruction_fracture_bridge.rs:1893,1913,2005,2056`
    - `host/desktop-studio/src/eda_cad_thermal_bridge.rs:2876,2896,2989,3044`
    - `host/desktop-studio/src/fluid_sim_bridge.rs:2339,2359,2445,2495`
    - `host/desktop-studio/src/gis_cam_bridge.rs:1567,1587,1678,1729`
    - `host/desktop-studio/src/nle_delivery_bridge.rs:1593,1607,1676,1727`
    - `host/desktop-studio/src/sculpt_path_tracer_bridge.rs:1558,1578,1664,1716`
    (Crosses into shell slice: `host/desktop-studio/src/dev_diagnostics_bridge.rs:1616` carries a 14th `TrackedFile` copy.)
  - C (`TrackedFile` + `SheetSwap` sibling-backup publisher): `host/desktop-studio/src/image_color_sheet_bridge.rs:2000,2019,2168`.
  - D (`Entry` + `Boundary` `FileId`-tracked publishers): `host/desktop-studio/src/media_delivery/deliver/publication.rs:32` and `host/desktop-studio/src/msh_study.rs:1597` (`publish_solution` at `msh_study.rs:995`).
  - E (In-memory byte-backup + `fs::write` rollback): `host/desktop-studio/src/audio_spectral_bridge.rs:1941,1985` (`atomic_write_verified`), `host/desktop-studio/src/sim_matrix_sweep_bridge.rs:1351` (`WriteRollbackGuard`), and `host/desktop-studio/src/control_sim_bridge.rs:1517` (`write_files_with_rollback`, which uses plain `fs::write`).
  - F (No multi-file rollback or non-atomic writes): `host/desktop-studio/src/pbr_texture_bridge.rs:1028` (`write_files_atomically` cleans unrenamed temps on error but does not roll back already-renamed targets), `host/desktop-studio/src/game_bundle_bridge.rs:1503` (sequential `bridge_support::atomic_write`), and direct `fs::write` in `host/desktop-studio/src/audio_game_bridge.rs:955`, `host/desktop-studio/src/cad_assembly_bom_bridge.rs:1891`, `host/desktop-studio/src/geo_terrain_bridge.rs:2533`.
  - (Cross-slice shell sibling: `host/desktop-studio/src/background_actions.rs:403` `StagingDir` / `StagedFiles` / `Publication`, used by `host/desktop-studio/src/media_export.rs:11-14`.)
- **How they differ:** Family A (`bridge_support`) verifies unchanged targets on rollback by reading back file bytes (`SwappedFile::undo`, `bridge_support.rs:781`) and returns structured `PublishOutcome` (`CommittedPublication { target, cleanup_warning }` vs `PublishFailure::{Rejected, Restored, Retained}`) with an infallible `adopt` callback. Families B/C/D track `foundation::file_id::FileId` + `Metadata` (avoiding full-file byte re-reads on rollback and detecting inode replacement even with identical bytes) and log cleanup warnings directly to `stderr` (`adaptive_render_bridge.rs:1826`, `cad_fem_bridge.rs:2133`, `crash_io_bridge.rs:1819`). Family E keeps old bytes in RAM and restores via non-atomic `fs::write`. Family F can leave mixed old/new artifacts on disk on mid-publish failure.
- **Pros/cons:** A: centralized, single API, supports commit/adopt hooks and structured `PublishFailure::Retained` backup reporting, but currently reads full file bytes on rollback instead of checking `FileId`. B/C/D: strong `FileId` identity verification and battle-tested rollback behavior, but ~4,000+ lines of copy-pasted filesystem code that drifts per bridge (e.g., stderr logging vs returning cleanup warning). E/F: short, but non-atomic or incomplete rollback.
- **Recommended winner and why:** Standardize on `bridge_support::publish_staged_dir_with_commit` (`host/desktop-studio/src/bridge_support.rs:1102`), upgraded once to incorporate `foundation::file_id::FileId` identity checks from Families B/C/D. Every bridge then inherits identical symlink refusal, Windows-reserved-name checks, `FileId` rollback protection, and structured `PublishOutcome` without ~300 lines of copy-pasted staging code per file.
- **Migration effort:** L — port 14+ bridges, `msh_study.rs`, `media_delivery/deliver/publication.rs`, and the remaining E/F bridges onto `bridge_support::publish_staged_dir_with_commit`, and adapt error mappings.
- **Risk:** high — rollback and symlink-refusal edge cases on both Linux and Windows (file-in-use locks, read-only dirs, cleanup-denied adoption) are heavily tested; subtle regressions can corrupt user outputs or break rollback tests.
- **Crosses slice boundaries:** yes — `host/desktop-studio/src/dev_diagnostics_bridge.rs:1616` and `host/desktop-studio/src/background_actions.rs:403` (shell slice) solve the same staged publication problem.
- **Replacement-plan overlap:** none.

### D02: Single-file atomic temp-file-and-rename writes
- **Job:** Atomically write a single file via a sibling temporary file and `fs::rename`, cleaning up the temp file on error so readers never observe a half-written file.
- **Implementations:**
  - A (`bridge_support` shared helper): `host/desktop-studio/src/bridge_support.rs:479,490` (`atomic_write`, `atomic_write_with`) — used by `host/desktop-studio/src/game_bundle_bridge.rs:1503`, `host/desktop-studio/src/iw6_script.rs:178`, `host/desktop-studio/src/audio_spectral_bridge.rs`.
  - B (shell `path_requests` helper): `host/desktop-studio/src/path_requests.rs:1053` (`write_file_staged`), used by `host/desktop-studio/src/media_export.rs:16`, `daw_workspace/files.rs`, `eda_project.rs`, `motor_panel.rs`.
  - C (10+ hand-rolled temp+`fs::rename` helpers across the slice):
    - `host/desktop-studio/src/asset_gen/profiles.rs:987`
    - `host/desktop-studio/src/asset_gen/studio.rs` (custom `fs::rename`)
    - `host/desktop-studio/src/asset_lineage_bridge.rs:2581,2659`
    - `host/desktop-studio/src/compositing/format.rs:101`
    - `host/desktop-studio/src/dcc_lookdev.rs` (`with_safe_staged_png_output`)
    - `host/desktop-studio/src/dcc_stage.rs:207`
    - `host/desktop-studio/src/material_graph.rs:393`
    - `host/desktop-studio/src/media_delivery/audio_mixdown.rs:1115` (`temp_sibling_path` using `SystemTime::now()` + `AtomicU64`)
    - `host/desktop-studio/src/model_editor.rs:144`
    - `host/desktop-studio/src/audio_mix.rs:31-100` (uses `SystemTime::now()` temp file)
- **How they differ:** `bridge_support::atomic_write_with` validates the parent dir against symlinks, creates a unique sibling via `OpenOptions::create_new(true)` with `(pid, AtomicU64)`, calls `file.sync_all()`, verifies the destination is not a directory, and cleans up via `TempFileGuard` on drop/panic. Several hand-rolled copies omit `sync_all()`, use `SystemTime::now()` for temp naming, or omit symlink/directory checks on parent/target.
- **Pros/cons:** A: complete safety invariants, RAII drop guard, streaming closure variant (`atomic_write_with`). B: tailored to UI path-request prompts with read-only target checks. C: ad-hoc and uneven durability/symlink safety.
- **Recommended winner and why:** Standardize on `bridge_support::atomic_write` / `atomic_write_with` (`host/desktop-studio/src/bridge_support.rs:479,490`) for non-prompt single-file writes (and consider backing `path_requests::write_file_staged` by the same low-level primitive in `foundation`).
- **Migration effort:** M — replace ~10 local temp+rename helpers with calls to `bridge_support::atomic_write` / `atomic_write_with`.
- **Risk:** medium — error message wording or parent-dir creation assumptions may be asserted by existing tests.
- **Crosses slice boundaries:** yes — `host/desktop-studio/src/path_requests.rs:1053` (shell slice) and `core/foundation/src/path.rs` (core).
- **Replacement-plan overlap:** none.

### D03: Bridge name, output-directory, and symlink-safe path validation
- **Job:** Validate artifact/bridge names (length, safe characters, no traversal, Windows reserved device names like `CON`/`NUL`/`COM1`) and output directory paths (no `..`, no control chars, no symlinks along ancestors or target, create missing real directories safely).
- **Implementations:**
  - A (`bridge_support` shared validators): `host/desktop-studio/src/bridge_support.rs:72` (`is_windows_reserved_name`), `109` (`validate_name`), `254` (`validate_output_dir`), `262` (`ensure_output_dir`), `357` (`resolve_child_path`) — used fully by `asset_gen/import.rs`, `iw6_script.rs`, and partially (`is_windows_reserved_name` only) by a few bridges like `crash_race_bridge.rs:41`.
  - B (17+ hand-rolled local validators across bridges and workspaces):
    - `validate_out_dir` in `adaptive_render_bridge.rs:604`, `cad_assembly_bom_bridge.rs:499`, `cad_fem_bridge.rs`, `control_sim_bridge.rs:380`, `crash_io_bridge.rs`, `crash_race_bridge.rs`, `crash_telemetry_bridge.rs`, `daw_mixdown_bridge.rs`, `dcc_lod_bridge.rs`, `destruction_fracture_bridge.rs`, `fluid_sim_bridge.rs`, `game_bundle_bridge.rs`, `gis_cam_bridge.rs`, `msh_study.rs`, `nle_delivery_bridge.rs`, `sim_matrix_sweep_bridge.rs`, `sculpt_path_tracer_bridge.rs`.
    - `validate_name` / `validate_bridge_name` / `validate_ident` in `crash_io_bridge.rs:455`, `eda_cad_thermal_bridge.rs:533`, `adaptive_render_bridge.rs`, `crash_race_bridge.rs`, `crash_telemetry_bridge.rs`, `dcc_lod_bridge.rs`, `destruction_fracture_bridge.rs`, `fluid_sim_bridge.rs`, `gis_cam_bridge.rs`, `msh_study.rs`, `nle_delivery_bridge.rs`, `sculpt_path_tracer_bridge.rs`, `sim_field_bridge.rs`.
    - Local `lstat` / `require_real_dir` / `require_real_ancestors` / `create_real_dir_all` / `check_publication_dir` duplicated in 13+ of the same bridge files.
  - C (shell `path_requests` validator): `host/desktop-studio/src/path_requests.rs:872` (`check_parent_folder`, `check_writable_target`).
- **How they differ:** Subtle security and portability divergences have already crept in: `crash_io_bridge.rs:474` rejects Windows reserved device names and leading `'-'`, whereas `eda_cad_thermal_bridge.rs:533-549` (`validate_bridge_name`) does **not** check `is_windows_reserved_name` or leading `'-'`. `cad_fem_bridge.rs:1895` skips symlink checks on the OS temp root, whereas `bridge_support::validate_output_dir` walks every prefix component. `adaptive_render_bridge.rs:605` requires UTF-8 `out_dir`, whereas `control_sim_bridge.rs:386` uses `to_string_lossy()`.
- **Pros/cons:** A: one audited policy for Windows reserved names (including Unicode superscripts `COM¹..³`), traversal, control chars, and symlink checks. B: inconsistent security rules across bridges and ~1,000+ lines of duplicated path logic.
- **Recommended winner and why:** Standardize on `bridge_support::{validate_name, validate_output_dir, ensure_output_dir, resolve_child_path}` (`host/desktop-studio/src/bridge_support.rs:109-357`), adding a strict ASCII-identifier helper (`validate_slug` / `validate_bridge_ident`) in `bridge_support` for bridges that restrict names to `[A-Za-z0-9_-]` without leading `'-'`.
- **Migration effort:** M — add `validate_bridge_ident` to `bridge_support.rs` and delegate all ~17 bridge validators to it.
- **Risk:** medium — tightening name/symlink rules on bridges that previously omitted Windows-reserved-name or ancestor-symlink checks could reject previously accepted edge-case test inputs (though macOS/Linux `/tmp` symlink handling must be verified carefully).
- **Crosses slice boundaries:** yes — `host/desktop-studio/src/path_requests.rs:872` (shell slice) duplicates parent-dir/symlink checks.
- **Replacement-plan overlap:** none.

### D04: JSON serialization, string escaping, and finite-float formatting
- **Job:** Emit deterministic JSON manifests, reports, and telemetry artifacts with proper RFC-8259 string escaping and finite-number handling.
- **Implementations:**
  - A (`foundation::json::JsonValue` AST + canonical/pretty serializer): used in `adaptive_render_bridge.rs`, `asset_gen/{bridge,import,panel,profiles,studio}.rs`, `asset_lineage_bridge.rs:26`, `cad_assembly_bom_bridge.rs`, `cad_fem_bridge.rs`, `crash_io_bridge.rs`, `dcc_character_bridge.rs`, `dcc_lod_bridge.rs`, `dcc_stage.rs`, `fluid_sim_bridge.rs`, `geo_real_import.rs`, `geo_terrain_bridge.rs`, `image_color_sheet_bridge.rs`, `lookdev_turntable.rs:14`, `media_delivery/deliver.rs`, `msh_study.rs:1008`, `pbr_texture_bridge.rs`, `sculpt_path_tracer_bridge.rs` (28 files total).
  - B (`bridge_support` string/number formatters with manual `writeln!` JSON templates): `bridge_support.rs:1555-1586` (`escape_json_str`, `json_quoted`, `push_json_quoted`, `json_number`), used in `audio_spectral_bridge.rs`, `crash_race_bridge.rs:41`, `crash_telemetry_bridge.rs:1138`, `daw_mixdown_bridge.rs`, `eda_cad_thermal_bridge.rs`, `gis_cam_bridge.rs`, `media_mograph_bridge.rs`, `sim_matrix_sweep_bridge.rs`.
  - C (Hand-rolled local string-escaping & float-formatting helpers):
    - `host/desktop-studio/src/control_sim_bridge.rs:821` (`fn json_escape`)
    - `host/desktop-studio/src/destruction_fracture_bridge.rs:1549` (`fn json_str`)
    - `host/desktop-studio/src/nle_delivery_bridge.rs:1363` (`fn json_str`)
    - `host/desktop-studio/src/audio_game_bridge.rs:765` (`fn jnum`)
    - Local `JsonValue` float wrappers (`fn jf`) with divergent rounding/NaN behavior in `dcc_lod_bridge.rs:1468`, `image_color_sheet_bridge.rs:1679`, `pbr_texture_bridge.rs:781`, `fluid_sim_bridge.rs`, `sculpt_path_tracer_bridge.rs`.
- **How they differ:** `destruction_fracture_bridge.rs:1549` escapes `\n`/`\r`/`\t` as `\u000a`/`\u000d`/`\u0009` instead of `\n`/`\r`/`\t`, whereas `nle_delivery_bridge.rs:1363` and `control_sim_bridge.rs:821` use `\n`/`\r`/`\t` (and `control_sim_bridge.rs:830` escapes Unicode control characters >= `0x80` too). For floats, `pbr_texture_bridge.rs:781` (`JsonValue::Float((v * 1e6).round() / 1e6)`) does **not** guard against non-finite values or `-0.0`, whereas `dcc_lod_bridge.rs:1468` maps non-finite to `JsonValue::Null` and normalizes `-0.0` to `0.0`, and `image_color_sheet_bridge.rs:1679` rounds to 6 decimals with `clean_zero`. Manual `writeln!` builders are also vulnerable to missing commas/escaping bugs.
- **Pros/cons:** A: structurally valid JSON guaranteed by construction, canonical key ordering, reuses `core/foundation`. B: zero-AST-allocation streaming, but still manually formats punctuation/braces. C: duplicated escaping and inconsistent float/NaN/-0.0 semantics.
- **Recommended winner and why:** Standardize on `foundation::json::JsonValue` + `to_json_canonical`/`to_json_pretty` (plus a single shared finite/rounded float helper in `bridge_support` if fixed-precision manifest floats are desired), and at minimum immediately delete all hand-rolled `json_escape`/`json_str` copies in favor of `foundation::json::write_escaped_str` / `bridge_support::json_quoted`.
- **Migration effort:** M — remove local `json_escape`/`json_str`/`jnum`/`jf` helpers in ~12 bridges and migrate manual JSON string assembly to `foundation::json::JsonValue`.
- **Risk:** low — manifests remain valid JSON; golden byte-comparison tests on manifest formatting may need updating if whitespace or key order changes.
- **Crosses slice boundaries:** yes — `core/foundation/src/json.rs`.
- **Replacement-plan overlap:** aligns with R43 (`serde_json` → `foundation::json`, RW2).

### D05: AssetDb transactional publication and rollback
- **Job:** Ensure that if artifact writing or dependency-edge registration fails partway through a bridge run, the caller's `AssetDb` is left completely unchanged.
- **Implementations:**
  - A (Full `AssetDb` deep clone + swap on commit): `let mut staged_db = db.clone(); ... *db = staged_db;` used across **21 files**: `adaptive_render_bridge.rs`, `asset_gen/studio.rs`, `asset_lineage_bridge.rs`, `asset_live_sync.rs`, `cad_fem_bridge.rs`, `crash_io_bridge.rs`, `crash_race_bridge.rs`, `crash_telemetry_bridge.rs`, `daw_mixdown_bridge.rs`, `dcc_lod_bridge.rs`, `destruction_fracture_bridge.rs`, `eda_cad_thermal_bridge.rs`, `eda_project.rs`, `fluid_sim_bridge.rs`, `gis_cam_bridge.rs`, `image_color_sheet_bridge.rs`, `media_export.rs`, `media_workspace.rs`, `msh_study.rs:1020`, `nle_delivery_bridge.rs`, `sculpt_path_tracer_bridge.rs`.
  - B (Manual per-URI record snapshot + `rollback_db`): `host/desktop-studio/src/audio_spectral_bridge.rs:2042-2055` (`snapshot_records`, `rollback_db`) and `host/desktop-studio/src/sim_matrix_sweep_bridge.rs:1499,1675` (`rollback_db_entries`).
  - C (Fresh private worker `AssetDb` + atomic `asset_merge::merge_asset_db` / `merge_worker_assets`): `host/desktop-studio/src/bridge_jobs.rs:1-30` (using `host/desktop-studio/src/asset_merge.rs`).
  - D (Direct non-transactional `db.upsert` with no DB rollback): `host/desktop-studio/src/audio_game_bridge.rs`, `host/desktop-studio/src/cad_assembly_bom_bridge.rs`, `host/desktop-studio/src/geo_terrain_bridge.rs`.
- **How they differ:** A is simple and genuinely atomic, but clones the entire `AssetDb` (metadata, graph, and `Arc`/payload structures) on every bridge call regardless of how large the project DB is. B only snapshots touched URIs, but `audio_spectral_bridge.rs:2048-2055` deletes and re-upserts records (which can assign new `AssetId`s and lose prior incoming/outgoing edges or provenance!). C builds only the newly produced records/edges in a fresh `AssetDb` and merges them atomically into the target DB on commit without cloning existing target records. D can leave partial records on failure.
- **Pros/cons:** A: easy, lossless rollback, but $O(|DB|)$ clone overhead on every publish. B: $O(k)$ memory, but brittle and buggy wrt `AssetId` preservation and dependency edges. C: $O(k)$ work, already proven for background jobs and cycle-checked on merge. D: unsafe on partial failure.
- **Recommended winner and why:** Standardize on isolated delta/worker `AssetDb` + `asset_merge::merge_asset_db` (Approach C, or an explicit `AssetDb::transaction` / delta commit in `core/asset-db`), and immediately replace Approach B (`audio_spectral_bridge.rs:2048`, `sim_matrix_sweep_bridge.rs:1499`) and Approach D so rollback never corrupts IDs or dependency edges.
- **Migration effort:** L — touch ~25 bridges/workspaces or introduce a lightweight transaction API in `asset-db` used by all publishers.
- **Risk:** medium — `asset_merge` ID remapping and derived-ancestry replacement semantics must preserve existing `AssetId` stability expected by callers.
- **Crosses slice boundaries:** yes — `core/asset-db`, `host/desktop-studio/src/live_runs.rs`, `host/desktop-studio/src/background_actions.rs`.
- **Replacement-plan overlap:** none.

### D06: 2D diagnostic plot / software raster canvas
- **Job:** Render deterministic 2D diagnostic plots, track maps, scatter overlays, and wireframe/preview PNGs into an in-memory RGBA8 pixel buffer with pixel-set, rectangle fill, Bresenham line drawing, and PNG export.
- **Implementations:**
  - A (`bridge_support::PlotCanvas`): `host/desktop-studio/src/bridge_support.rs:1751` (`PlotCanvas`, `PlotBounds`, `set_pixel`, `fill_rect`, `draw_line`, `draw_axes_and_grid`, `to_png_bytes`) — used directly by `host/desktop-studio/src/audio_spectral_bridge.rs` and wrapped by `host/desktop-studio/src/control_sim_bridge.rs:1066` (`struct Canvas(PlotCanvas)`).
  - B (Hand-rolled `struct Canvas` copies):
    - `host/desktop-studio/src/crash_race_bridge.rs:1871` (`struct Canvas { w: i64, h: i64, px: Vec<u8> }` with `put`, `dot`, line/rect drawing)
    - `host/desktop-studio/src/dcc_lod_bridge.rs:1655` (`struct Canvas { w, h, rgba, depth }` with `put`, `draw_line`, depth buffer)
    - `host/desktop-studio/src/destruction_fracture_bridge.rs:1322` (`struct Canvas { width, height, rgba }`)
  - C (Standalone free-function pixel/line rasterizers):
    - `host/desktop-studio/src/sim_suite_panel.rs:1095` (`fn draw_line_rgba`)
    - `host/desktop-studio/src/crash_telemetry_bridge.rs` (local `fn draw_line`)
    - `host/desktop-studio/src/geo_terrain_bridge.rs` (local `fn set_pixel`)
    - `host/desktop-studio/src/viewport.rs:697` (`put_pixel`, `fill_rect`, `draw_line_clipped` on `u32` BGRA `StudioFramebuffer`).
- **How they differ:** `bridge_support::PlotCanvas` validates overflow-checked dimensions, uses `i64` Bresenham arithmetic and Cohen-Sutherland `f64` clipping, and exports via `mediaio::export_rgba_png_bytes`. The hand-rolled `Canvas` structs duplicate the exact same pixel-buffer boilerplate with differing integer types (`i64`/`usize`/`u32`), no shared clipping, and ad-hoc helpers (`dot`, `stroke_rect`, depth buffer in `dcc_lod_bridge.rs`). (`viewport.rs` operates on a packed `u32` interactive framebuffer, so keeping its specialized fast path is reasonable.)
- **Pros/cons:** A: tested, overflow-safe, clipping-safe, single implementation. B/C: repeated Bresenham and bounds-checking loops across bridges.
- **Recommended winner and why:** Standardize all offline diagnostic bridge plots (`crash_race_bridge`, `destruction_fracture_bridge`, `crash_telemetry_bridge`, `sim_suite_panel`, `control_sim_bridge`) on `bridge_support::PlotCanvas` (`host/desktop-studio/src/bridge_support.rs:1751`), adding `stroke_rect` and `fill_circle`/`dot` methods to `PlotCanvas`. Keep `viewport.rs`'s packed-`u32` framebuffer path and `dcc_lod_bridge.rs`'s z-buffered 3D rasterizer separate (or compose `PlotCanvas` + `depth: Vec<f64>`).
- **Migration effort:** M — add 2 small drawing primitives to `PlotCanvas` and migrate ~6 bridge plotters.
- **Risk:** low — offline diagnostic plots; pixel-level golden tests may see 1-px differences only if clipping/rounding changes.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D07: Scientific colormaps (`INFERNO` / thermal / CFD ramps) and 2D bilinear grid sampling
- **Job:** Map normalized scalar simulation fields (`[0.0, 1.0]`) to perceptually uniform RGB/RGBA colors (`inferno`, `coolwarm`, thermal/CFD ramps) and sample 2D regular scalar grids via bilinear interpolation.
- **Implementations:**
  - Colormaps (6 copies):
    - A: `host/desktop-studio/src/cad_fem_bridge.rs:1366,1380` (`const INFERNO_STOPS: [[u8; 3]; 9]` + `pub fn inferno_colormap(t: f64) -> [u8; 4]`)
    - B: `host/desktop-studio/src/eda_cad_thermal_bridge.rs:2212,2225` (`const INFERNO_STOPS: [[u8; 3]; 9]` + `pub fn inferno(t: f64) -> [u8; 4]`)
    - C: `host/desktop-studio/src/sim_field_bridge.rs:177` (`const INFERNO_STOPS: [[u8; 3]; 9]`)
    - D: `host/desktop-studio/src/fluid_sim_bridge.rs:1866,1891,1902` (`eval_ramp`, `inferno_ramp`, `coolwarm_ramp` returning `[u8; 3]`)
    - E: `host/desktop-studio/src/sim_suite_panel.rs:1055,1066,1077` (`cfd_colormap`, `thermal_colormap`, `sample_ramp` using 5 `[f32; 3]` stops)
    - F: `host/desktop-studio/src/viewport/fem_view.rs:4` (`fn ramp(x: f32) -> [f32; 3]`)
  - 2D bilinear grid samplers (4 copies):
    - G: `host/desktop-studio/src/fluid_sim_bridge.rs:1848` (`sample_bilinear_2d`)
    - H: `host/desktop-studio/src/sim_field_bridge.rs:319` (`FieldGrid::bilinear`)
    - I: `host/desktop-studio/src/sim_suite_panel.rs:1033` (`sample_bilinear_grid`)
    - J: `host/desktop-studio/src/geo_terrain_bridge.rs:2013` (`bilinear_grid`)
- **How they differ:** `cad_fem_bridge`, `eda_cad_thermal_bridge`, and `sim_field_bridge` each duplicate a 9-stop `INFERNO_STOPS` table (`[[u8; 3]; 9]`), while `sim_suite_panel` uses a 5-stop `f32` thermal approximation — so the same physical temperature field renders with different color palettes in the live Sim panel vs exported bridge heatmaps. NaN handling also varies (`cad_fem_bridge.rs:1381` explicitly maps `NaN -> 0.0`, while `sim_suite_panel.rs:1078` relies on `f32::clamp`).
- **Pros/cons:** Centralizing the ramps and bilinear grid sampler ensures visual consistency between interactive panels and exported PNG heatmaps and eliminates 9 redundant implementations.
- **Recommended winner and why:** Extract one shared colormap (`inferno`, `coolwarm`, `viridis`/CFD) + `sample_bilinear_grid` helper into `bridge_support` (or `domains/sim/sim-studio` so both bridges and panels share the exact same color scale).
- **Migration effort:** S — move the 9-stop `INFERNO_STOPS` / `coolwarm` ramps and bilinear sampler into one shared module and update 6–7 callers.
- **Risk:** low — visually identical for the 9-stop callers; `sim_suite_panel` thermal tests (if pixel-pinned) would be updated to the unified 9-stop ramp.
- **Crosses slice boundaries:** yes — `domains/sim/sim-studio` is the natural domain home if shared beyond `desktop-studio`.
- **Replacement-plan overlap:** none.

### D08: sRGB <-> linear transfer function conversions
- **Job:** Convert normalized sRGB channel values (`u8` or `f32`) to linear light and encode linear `f32`/`f64` back to sRGB `u8`/`f64` using the IEC 61966-2-1 piecewise transfer function.
- **Implementations:**
  - A (Shared `color::linear` crate): imported and used by `host/desktop-studio/src/image_color_sheet_bridge.rs:36`, `host/desktop-studio/src/media_mograph_bridge.rs:16`, `host/desktop-studio/src/compositing/source.rs:2`, `host/desktop-studio/src/compositing.rs:12`, and `host/desktop-studio/src/media_workspace.rs:31` (`srgb_to_linear_f32`, `linear_to_srgb_u8`, `linear_to_srgb_f64`).
  - B (Hand-rolled `f32` sRGB-to-linear): `host/desktop-studio/src/image_import.rs:1124-1131` (`fn srgb_f32_to_linear(s: f32) -> f32`).
  - C (Hand-rolled `f64` sRGB <-> linear): `host/desktop-studio/src/sculpt_path_tracer_bridge.rs:1029-1047` (`fn srgb_u8_to_linear_f32`, `fn linear_f32_to_srgb_u8`).
- **How they differ:** `color::linear` is already a direct dependency of `desktop-studio` (`host/desktop-studio/Cargo.toml:42`). `image_import.rs` computes in `f32`, while `sculpt_path_tracer_bridge.rs` promotes to `f64` before clamping/rounding, risking 1-LSB drift against `color::linear`.
- **Pros/cons:** A: single audited color-math source of truth shared across Forge. B/C: needless copy-paste of magic constants (`0.04045`, `0.0031308`, `12.92`, `2.4`).
- **Recommended winner and why:** Standardize on `color::linear` (`platform/color`) everywhere in `desktop-studio`.
- **Migration effort:** S — replace 3 local functions in 2 files with `use color::linear::*`.
- **Risk:** low — standard IEC 61966-2-1 formula; verify no 1-LSB golden hash breaks in `sculpt_path_tracer_bridge`.
- **Crosses slice boundaries:** yes — `platform/color`.
- **Replacement-plan overlap:** aligns with RW2 (`V4` color transforms).

### D09: FNV-1a 64-bit hashing and IEEE CRC-32
- **Job:** Compute deterministic 64-bit FNV-1a hashes (for frame/content fingerprints) and IEEE 802.3 CRC-32 checksums (for PNG chunk injection and test fixtures).
- **Implementations:**
  - FNV-1a 64-bit (3 ways):
    - A: `foundation::hash::{fnv1a64, fnv1a64_update, FNV1A64_OFFSET}` (`core/foundation/src/hash.rs:42-53`) — used by `host/desktop-studio/src/asset_lineage_bridge.rs:25`, `host/desktop-studio/src/media_mograph_bridge.rs:18`, `host/desktop-studio/src/media_workspace.rs:35`.
    - B: `asset_db::fnv1a_64` — used by `host/desktop-studio/src/asset_lineage_bridge.rs:23` (which imports **both** `asset_db::fnv1a_64` and `foundation::hash::fnv1a64_update` on consecutive lines 23–25!), `host/desktop-studio/src/game_bundle_bridge.rs:19`, `host/desktop-studio/src/sim_field_bridge.rs:849`.
    - C (Hand-rolled FNV-1a loop): `host/desktop-studio/src/viewport.rs:685-694` (`StudioFramebuffer::fnv1a_hash` using hardcoded `0xcbf2_9ce4_8422_2325` and `0x0100_0000_01b3`).
  - IEEE CRC-32 (2 ways):
    - D: `foundation::hash::crc32` (`core/foundation/src/hash.rs:6`).
    - E (Hand-rolled bitwise CRC-32 loops): `host/desktop-studio/src/geo_real_import.rs:5148-5158` (`fn crc32_ieee`), `host/desktop-studio/tests/art/asset_gen_bridge.rs:762` (`fn crc32`), and `host/desktop-studio/tests/art/image_import.rs:93` (`fn crc32_ieee`).
    (Cross-slice duplicates of IEEE CRC-32 also exist in `core/reflect/src/crc32.rs:26`, `core/agent-api/src/asset_gen/provider.rs:894`, and `host/agent-model/src/threemf.rs:49`.)
- **How they differ:** All compute the exact same mathematical functions (`FNV-1a 64` and `CRC-32 0xEDB88320`), yet callers import from two different crates (`foundation::hash` vs `asset_db`) or re-type the bit loops locally.
- **Pros/cons:** `foundation::hash` is the zero-dependency bottom-layer crate (`core/foundation`) with unit-tested standard vectors (`core/foundation/tests/consolidation_primitives.rs:44`). Local bit loops add noise and typo risk.
- **Recommended winner and why:** Standardize on `foundation::hash::{fnv1a64, fnv1a64_update, crc32}` across the slice (and re-export or deprecate `asset_db::fnv1a_64`).
- **Migration effort:** S — swap 4 local loops and 3 `asset_db::fnv1a_64` imports to `foundation::hash`.
- **Risk:** low — bit-identical outputs.
- **Crosses slice boundaries:** yes — `core/foundation`, `core/asset-db`, `core/reflect`, `core/agent-api`, `host/agent-model`.
- **Replacement-plan overlap:** none.

### D10: Streaming SHA-256 file hashing
- **Job:** Compute `(byte_count, sha256_hex)` by streaming a file on disk without loading large payloads into memory.
- **Implementations:**
  - A (`foundation::sha256::sha256_reader`): `core/foundation/src/sha256.rs:111` — used by `host/desktop-studio/src/asset_gen/import.rs:634`, `host/desktop-studio/src/dcc_stage.rs:2793`, `host/desktop-studio/src/geo_real_import.rs:6254`, `host/desktop-studio/src/msh_study.rs:1670`.
  - B (Custom streaming `Sha256Hasher` loop with byte limit): `host/desktop-studio/src/asset_lineage_bridge.rs:2461-2495` (`hash_regular_file` using `asset_db::Sha256Hasher`).
  - C (Custom cancellable 64 KiB `Sha256Hasher` loop): `host/desktop-studio/src/media_delivery/deliver.rs:1435-1460` (`sha256_file` / `sha256_file_cancellable` using `foundation::sha256::Sha256Hasher`).
- **How they differ:** `asset_gen/import.rs:634` and `msh_study.rs:1670` enforce a byte ceiling cleanly by passing `file.take(max + 1)` to `foundation::sha256::sha256_reader`, whereas `asset_lineage_bridge.rs:2461` manually reimplements the read loop to enforce `max_bytes`. `media_delivery/deliver.rs:1440` adds cooperative `AtomicBool` cancellation checks between 64 KiB chunks.
- **Pros/cons:** A: one canonical reader in `core/foundation`. B: unnecessary reimplementation of bounded `sha256_reader`. C: genuinely needs cancellation for multi-GB 4K movies, though `sha256_file` (non-cancellable) duplicates `sha256_reader`.
- **Recommended winner and why:** Standardize on `foundation::sha256::sha256_reader` (using `Read::take` for size caps), and optionally add a cancellable reader helper in `foundation::sha256` if multiple callers need cancellation.
- **Migration effort:** S — replace `asset_lineage_bridge::hash_regular_file` inner loop with `sha256_reader` and delegate `deliver::sha256_file` to `sha256_reader`.
- **Risk:** low — FIPS 180-4 SHA-256 produces identical digests.
- **Crosses slice boundaries:** yes — `core/foundation/src/sha256.rs` and `core/asset-db`.
- **Replacement-plan overlap:** none.

### D11: PCM16 stereo WAV encoding and 44-byte RIFF header generation
- **Job:** Build valid 44-byte RIFF/WAVE headers and write PCM16 stereo `.wav` files (both in-memory and streamed to disk).
- **Implementations:**
  - A (`mediaio::wav::encode_pcm16_stereo_wav_bytes`): `platform/mediaio/src/wav.rs:60` — used by `host/desktop-studio/src/daw_workspace.rs`, `host/desktop-studio/src/daw_mixdown_bridge.rs`, and `host/desktop-studio/src/media_delivery/audio_mixdown.rs` (for in-memory cases).
  - B (Hand-rolled 44-byte header + `wav_data_len` in `media_delivery`): `host/desktop-studio/src/media_delivery/audio_mixdown.rs:1095-1113` (`pub fn wav_header_pcm16_stereo`, `wav_data_len`).
  - C (Second hand-rolled 44-byte header + `wav_data_len` + streaming writer in `media_workspace`): `host/desktop-studio/src/media_workspace.rs:690-715` (`fn wav_header`, `wav_data_len`, `write_wav_stream`).
- **How they differ:** `mediaio::wav` only exposes whole-buffer `Vec<u8>` encoders (`platform/mediaio/src/wav.rs:54-84`), forcing both `media_delivery/audio_mixdown.rs` and `media_workspace.rs` to hand-write identical 44-byte little-endian RIFF/WAVE header builders and RIFF 4 GiB overflow checks (`wav_data_len`) for streaming WAV output. (`media_workspace.rs` even has a unit test `streamed_wav_matches_the_whole_buffer_encoder_bit_for_bit` proving they duplicate `mediaio::wav`'s exact format!)
- **Pros/cons:** Moving `wav_header_pcm16_stereo` and `wav_data_len` (or a `WavStreamWriter`) into `platform/mediaio/src/wav.rs` keeps all RIFF/WAVE byte-layout knowledge in one crate.
- **Recommended winner and why:** Promote `wav_header_pcm16_stereo` / `wav_data_len` (and streaming writer) into `platform/mediaio/src/wav.rs`, and delete both hand-rolled copies in `media_delivery/audio_mixdown.rs` and `media_workspace.rs`.
- **Migration effort:** S — add ~30 lines to `platform/mediaio/src/wav.rs` and call it from the 2 host modules.
- **Risk:** low — 44-byte PCM16 stereo header is bit-exact and already cross-tested against `mediaio::wav`.
- **Crosses slice boundaries:** yes — `platform/mediaio/src/wav.rs`.
- **Replacement-plan overlap:** aligns with RW2 (`V3`/`M4` owned audio containers).

### D12: Float-to-PCM16 audio sample quantization
- **Job:** Quantize normalized floating-point audio samples (`[-1.0, 1.0]`) to signed 16-bit PCM (`i16`).
- **Implementations:**
  - A (Asymmetric `32_768.0` scaling, clamped to `[-32_768.0, 32_767.0]`): `host/desktop-studio/src/daw_io.rs:498-500` (`capture_to_pcm16`) and `host/desktop-studio/src/daw_workspace/files.rs:733-739` (`sample_to_pcm16` for `AudioSampleFormat::F32`, also rejecting non-finite).
  - B (Symmetric `32_767.0` scaling, clamped to `[-1.0, 1.0]`): `host/desktop-studio/src/media_delivery/audio_mixdown.rs:836-838` (`pub fn f32_to_pcm16`), `host/desktop-studio/src/media_delivery/movie_sink.rs:516` (inline `(s.clamp(-1.0, 1.0) * 32767.0).round() as i16` in the **same** `media_delivery` module!), and `host/desktop-studio/src/audio_game_bridge.rs:726-729` (`quantize_pcm16` in `f64`).
  - C (Unclamped `32768.0` scaling): `host/desktop-studio/src/daw_workspace/actions.rs:46` (`(v * 32768.0).round() as i16`).
  - (Cross-slice canonical converter: `platform/audio-device/src/sample_convert.rs:1-35` already implements bit-exact PCM sample conversion with `ClipPolicy::{Clamp, Reject}`.)
- **How they differ:** Scaling by `32768.0` maps `-1.0 -> -32768` and `+1.0 -> +32767`, while scaling by `32767.0` maps `-1.0 -> -32767` (introducing a 1-LSB difference on negative full-scale and slight gain asymmetry). `movie_sink.rs:513` and `daw_workspace/files.rs:735` reject `NaN`/`Inf`, whereas `audio_mixdown.rs:836` silently clamps `NaN` via `f32::clamp` (`NaN.clamp(-1.0, 1.0)` is `NaN`, then `as i16` yields `0`!).
- **Pros/cons:** Inconsistent quantization between DAW capture/import, media mixdown, movie muxing, and game audio causes subtle 1-LSB mismatches and inconsistent NaN handling.
- **Recommended winner and why:** Standardize on one shared converter (reusing `audio_device::sample_convert` or exposing a single explicit helper in `mediaio::audio` / `audio_dsp`) with documented scaling and fail-closed non-finite checks. At minimum, have `movie_sink.rs:516` call `audio_mixdown::f32_to_pcm16` (or the shared helper).
- **Migration effort:** S — replace 6 inline/private helpers with calls to one shared function.
- **Risk:** medium — 1-LSB change in WAV/PCM output could shift SHA-256 golden digests in audio/media tests if scaling changes between `32767.0` and `32768.0`.
- **Crosses slice boundaries:** yes — `platform/audio-device/src/sample_convert.rs`, `platform/mediaio`.
- **Replacement-plan overlap:** none.

### D13: Decibel <-> linear gain conversions
- **Job:** Convert gain values between decibels (dB) and linear amplitude multipliers (`10^(db/20)` and `20 * log10(lin)`).
- **Implementations:**
  - A: `host/desktop-studio/src/audio_game_bridge.rs:587` (`fn db_to_gain(db: f64) -> f64`).
  - B: `host/desktop-studio/src/audio_spectral_bridge.rs:780-795` (`db_to_lin`, `lin_to_db`, `power_to_db` with `DB_FLOOR`).
  - C: `host/desktop-studio/src/daw_mixdown_bridge.rs:975` (`fn db_to_lin(db: f64) -> f64`) plus inline `20.0 * peak.log10()` at `1215`.
  - D: `host/desktop-studio/src/media_delivery/audio_mixdown.rs:130-143` (`pub fn db_to_linear(db: f32) -> f32`, `pub fn linear_to_db(linear: f32) -> Result<f32, String>`).
  - E: Inline `20.0 * gain.log10()` in `host/desktop-studio/src/daw_workspace.rs:1790,2588`.
  - (Cross-slice: `platform/audio-device/src/level_meter.rs:1-35` also provides fail-closed dBFS conversion.)
- **How they differ:** Differing precision (`f32` vs `f64`), differing zero/negative handling (`DB_FLOOR` clamp in `audio_spectral_bridge.rs:786` vs `Result::Err` in `media_delivery/audio_mixdown.rs:136` vs raw `log10` in `daw_workspace.rs`).
- **Pros/cons:** Small math helpers, but duplicating floor/validation rules across 5 audio files causes inconsistent handling of silence (`0.0`) and non-finite inputs.
- **Recommended winner and why:** Standardize on shared dB conversion functions in `audio-dsp` (or `audio-device::level_meter`) with explicit floor vs checked variants.
- **Migration effort:** S — replace 5 local copies with imports.
- **Risk:** low.
- **Crosses slice boundaries:** yes — `platform/audio-device`, `domains/audio/audio-dsp`.
- **Replacement-plan overlap:** none.

### D14: PNG decoding to RGBA8 over `mediaio::png`
- **Job:** Decode PNG bytes under `DecodeLimits` into validated RGBA8 / linear pixel buffers.
- **Implementations:**
  - A (`mediaio::png::decode_png` high-level API): `platform/mediaio/src/png.rs:323` — used by `host/desktop-studio/src/dcc_lookdev.rs:19`.
  - B (Custom `decode_png_rgba8` with manual IHDR/budget checks around `decode_png_raw`): `host/desktop-studio/src/asset_gen/bridge.rs:549-580`.
  - C (Second custom `decode_png_rgba8` widening via `to_rgba16` and shifting `>> 8`): `host/desktop-studio/src/asset_live_sync.rs:77-89`.
  - D (Custom `decode_png_picture` around `decode_png_raw` with manual `tRNS` chunk parsing and EXIF orientation): `host/desktop-studio/src/image_import.rs:1322-1350`.
  - E (Custom `decode_png_raw` + profile check): `host/desktop-studio/src/compositing/source.rs:11`.
- **How they differ:** `asset_gen/bridge.rs` and `asset_live_sync.rs` both implement `decode_png_rgba8` with different color/bit-depth conversion paths and different budget calculations (`PNG_METADATA_HEADROOM` vs `DecodeLimits::standard_4k()`). `image_import.rs` manually parses `tRNS` and PNG EXIF orientation chunks in host code instead of `mediaio::png`.
- **Pros/cons:** Keeping `tRNS`, EXIF orientation, and RGBA8 normalization inside `mediaio::png` guarantees every studio consumer (Asset Gen, Live Sync, Image Studio, Compositing, Lookdev) handles 16-bit, palette, greyscale, and `tRNS` PNGs identically.
- **Recommended winner and why:** Standardize on `mediaio::png` (`decode_png` / a new `decode_png_rgba8` in `platform/mediaio/src/png.rs` that handles `tRNS` and optional EXIF orientation cleanly), deleting the duplicate decoders in `asset_gen/bridge.rs` and `asset_live_sync.rs`.
- **Migration effort:** M — move `tRNS`/RGBA8 normalization into `platform/mediaio/src/png.rs` and update 4 host callers.
- **Risk:** medium — `asset_gen/bridge.rs` has strict adversarial-PNG decode budget tests that must remain satisfied.
- **Crosses slice boundaries:** yes — `platform/mediaio/src/png.rs`.
- **Replacement-plan overlap:** directly overlaps **R27 (`png` crate → owned PNG codec, RW2)** and **R15 (`image` crate consolidation, RW1)** — fewer host-level wrappers around `decode_png_raw` makes swapping the underlying decoder in `mediaio` much cleaner.

### D15: FFmpeg/FFprobe resolution, subprocess execution, stderr-tail draining, and parallel MP4 export pipelines
- **Job:** Locate `ffprobe` beside staged `ffmpeg`, execute `ffmpeg`/`ffprobe` with bounded output capture, and render/encode/verify MP4 movies from Studio timelines.
- **Implementations:**
  - `ffprobe` path resolution + invocation (3 separate implementations):
    - A: `host/desktop-studio/src/media_delivery/deliver.rs:1419-1432` (`resolve_ffprobe_for_ffmpeg`) + `1483-1510` (bounded stdout via `read_bounded`, `spawn_stderr_tail` at `1930-1945`, timeout, file existence check).
    - B: `host/desktop-studio/src/media_export.rs:845-856` (`probe_movie` inline `ffmpeg.with_file_name("ffprobe[.exe]")`) + `723-734` (`fn run` using unbounded `Command::output()`).
    - C: `host/desktop-studio/src/compositing/source.rs:137-162` (inline `resolve_studio_ffmpeg()?.with_file_name(...)` + unbounded `Command::output()`, checking `out.stdout.len() > 65536` only *after* buffering everything in memory).
  - Verbatim copy-pasted `spawn_stderr_tail` thread helper (2 copies inside the same module!):
    - D: `host/desktop-studio/src/media_delivery/deliver.rs:1930-1945`
    - E: `host/desktop-studio/src/media_delivery/movie_sink.rs:777-792` (literally line-for-line identical except the byte-limit constant name `DEFAULT_FFPROBE_STDERR_LIMIT_BYTES` vs `STDERR_TAIL`).
  - Two separate Studio MP4/H.264/AAC export & verification pipelines:
    - F: `host/desktop-studio/src/media_export.rs:1-60,544-595,858-880` (`export_media_mp4` / `start_mp4_export`: renders viewport at `VIEWPORT_WIDTH x VIEWPORT_HEIGHT`, hardcodes `-c:v libopenh264` + `aac`, probes timing + re-decodes PCM via `ffmpeg`).
    - G: `host/desktop-studio/src/media_delivery/` (`deliver.rs`, `movie_sink.rs:349-360,682-705`, `render_4k.rs`, `audio_mixdown.rs`: streams 4K UHD frames into `ffmpeg -c:v libopenh264` + `aac`/`pcm_s16le`, verifies with `ffprobe`, writes `<stem>.manifest.json`).
- **How they differ:** `media_delivery/deliver.rs` enforces bounded stdout/stderr streaming and timeouts, preventing a runaway/malformed media probe from exhausting memory or hanging; `media_export.rs` and `compositing/source.rs` use unbounded `Command::output()`. Both `media_export.rs:564` and `media_delivery/movie_sink.rs:354` independently hardcode `-c:v libopenh264` and `-c:a aac` (doubling the migration surface for removing OpenH264 / transitioning codecs!).
- **Pros/cons:** `media_delivery` has much stronger resource bounds, streaming memory discipline, and error handling; `media_export.rs` is simpler and tied to viewport capture (`REEL_FRAMES`), but duplicates FFmpeg/FFprobe wiring, codec flags, and verification.
- **Recommended winner and why:** Extract one shared FFmpeg/FFprobe runner (`resolve_ffprobe`, bounded stdout, single `spawn_stderr_tail`) used by `media_delivery`, `media_export`, and `compositing/source.rs` (or move it into `platform/mediaio`). Long-term, route `media_export.rs` through `media_delivery::movie_sink` so codec flags (and OpenH264 exit) live in one place.
- **Migration effort:** L — sharing `spawn_stderr_tail` & `resolve_ffprobe` is S, while unifying `media_export` onto `movie_sink` is L.
- **Risk:** high — media delivery and AV sync tests are strict on PTS, edit lists, and bounded-memory behavior.
- **Crosses slice boundaries:** yes — `platform/mediaio` (staged native locator / FFmpeg wrappers) and shell `resolve_studio_ffmpeg` / `background_actions.rs`.
- **Replacement-plan overlap:** **P0 / RW1 — `N01` (`ffmpeg-lgpl`) and Cisco `OpenH264` removal (`WP-1b`, `Q1–Q5`)**. Consolidating the two `libopenh264`/`aac` call sites (`media_export.rs:564` and `media_delivery/movie_sink.rs:354`) directly simplifies RW1 caller migration to VP9/Opus WebM and FFV1/FLAC MKV.

### D16: Background worker execution and concurrency patterns
- **Job:** Run slow domain compute, bounce, export, or I/O operations off the UI thread with cancellation, progress reporting, and safe main-thread commit.
- **Implementations:**
  - A (`BridgeJob` over `BackgroundComputePool` + isolated `AssetDb` merge): `host/desktop-studio/src/bridge_jobs.rs:1-30` (used by shell `live_runs.rs:25` and `background_actions.rs:40`, with 0 direct callers inside this slice's `src/`).
  - B (Direct `BackgroundComputePool` submission without `BridgeJob`): `host/desktop-studio/src/daw_io.rs`, `host/desktop-studio/src/daw_workspace/files.rs`, `host/desktop-studio/src/media_workspace.rs`, `host/desktop-studio/src/viewport.rs`.
  - C (Raw `std::thread::Builder` / `std::thread::spawn` + custom `Arc<Mutex<...>>` / `AtomicBool` state machines):
    - `host/desktop-studio/src/daw_io.rs:357-370` (`"daw-record"` capture thread)
    - `host/desktop-studio/src/daw_workspace/transport.rs:707-721` (`"daw-song"` live playback refill thread)
    - `host/desktop-studio/src/media_delivery/deliver.rs:1931` & `host/desktop-studio/src/media_delivery/movie_sink.rs:778` (pipe stderr drain threads).
- **How they differ:** `BridgeJob` provides unified cancellation tokens, panic catching, observer phases (`BridgeJobPhase`), and atomic `AssetDb` merges. Direct `BackgroundComputePool` callers roll their own `mpsc`/result polling. Raw threads in `daw_io.rs` and `daw_workspace/transport.rs` are long-running real-time audio pump threads (where occupying a compute-pool worker would starve compute jobs), and `spawn_stderr_tail` prevents OS pipe deadlocks.
- **Pros/cons:** Keep dedicated threads for blocking real-time audio I/O (`daw-record`, `daw-song`) and subprocess pipe draining (do **not** put blocking I/O on `BackgroundComputePool`), while routing compute/publish jobs consistently through `BridgeJob` / `BackgroundComputePool`.
- **Recommended winner and why:** Keep both on purpose, with a clear boundary: use `BridgeJob` / `BackgroundComputePool` for all finite compute/render/export jobs (and unify the direct pool callers onto consistent cancellation/observer conventions), and reserve named `std::thread::Builder` threads strictly for real-time audio I/O pumps and child-process pipe drainers.
- **Migration effort:** M — standardize direct `BackgroundComputePool` users (`daw_workspace/files.rs`, `media_workspace.rs`, `viewport.rs`) on shared progress/cancellation helpers; name the `spawn_stderr_tail` helper thread via `Builder` once deduplicated in D15.
- **Risk:** medium — threading and audio-callback timing require care to avoid deadlocks or xruns.
- **Crosses slice boundaries:** yes — `host/desktop-studio/src/background_jobs.rs`, `background_actions.rs`, `live_runs.rs`, `jobs_panel.rs` (shell slice).
- **Replacement-plan overlap:** none (note RW2 `H2` thread-contract work).

### D17: Workspace undo/redo history stacks
- **Job:** Track reversible user edits with bounded capacity, grouping/transactions, dirty/save-point tracking, and undo/redo execution.
- **Implementations:**
  - A (`DawUndoHistory` with capacity, memory budget, and undo groups): `host/desktop-studio/src/daw_workspace.rs:652` (`DawUndoMemoryStats`, `begin_undo_group`, `commit_undo_group`, `abort_undo_group`).
  - B (`ImportHistory` for image-layer import undo): `host/desktop-studio/src/image_import.rs:367` (`ImportUndoEntry`, `check_undo`, `undo_imported_layer`).
  - C (Dual bespoke sculpt + entity snapshot stacks): `host/desktop-studio/src/level_io.rs:172` (`sculpt_undo_stack`/`sculpt_redo_stack`, `push_entity_undo`/`undo_entity_edit`/`redo_entity_edit`).
  - D (Domain-crate command history): `host/desktop-studio/src/cad_workspace.rs:50` (`parametric_cad::history::CommandHistory`) and `host/desktop-studio/src/model_editor.rs:12` (`sculpt_model::model_scene::ModelScene` undo).
  - E (Cross-slice shell coordinator): `host/desktop-studio/src/document_undo.rs:154` (`DocumentUndoStatus`, `SavePoint` with capacity, dropped counts, and open-group save-point tracking).
- **How they differ:** Each stack independently solves capacity eviction, redo truncation, undo-group nesting, and dirty-state tracking — with uneven features (e.g., `DawUndoHistory` tracks byte budgets and groups; `ImportHistory` is an unbounded `Vec` with manual doc-id invalidation; `level_io.rs` has two separate raw `Vec` stacks with no shared save-point logic).
- **Pros/cons:** Domain command/snapshot payloads legitimately differ (audio punch overlays vs CAD feature trees vs terrain chunks), so forcing a single enum payload would couple unrelated domains. However, reimplementing stack mechanics, capacity limits, grouping, and save-point dirty tracking in every workspace breeds subtle dirty-flag and eviction bugs.
- **Recommended winner and why:** Keep domain-specific undo payloads, but extract a single generic bounded undo/redo + group + `SavePoint` engine (from `document_undo.rs` / `DawUndoHistory`) so `daw_workspace`, `image_import`, `level_io`, and `document_undo` share one tested history state machine.
- **Migration effort:** L — design a generic `HistoryStack<T>` (with optional byte-size estimator) and adapt 4–5 workspace histories.
- **Risk:** high — undo/redo and unsaved-changes dirty prompts have extensive edge-case tests (`daw_undo.rs`, `cad_authoring.rs`, `take_transition.rs`).
- **Crosses slice boundaries:** yes — `host/desktop-studio/src/document_undo.rs` (shell), `domains/cad/parametric-cad`, `domains/model/sculpting`.
- **Replacement-plan overlap:** none.

### D18: Error handling conventions (typed `enum *Error` vs `Result<T, String>`)
- **Job:** Report validation, I/O, solver, and domain failures from bridge and workspace functions.
- **Implementations:**
  - A (Typed `pub enum *Error` implementing `Display + std::error::Error`): used exclusively in **35** slice files (e.g., `adaptive_render_bridge.rs`, `asset_gen/bridge.rs`, `audio_game_bridge.rs`, `audio_spectral_bridge.rs`, `bridge_jobs.rs`, `bridge_support.rs`, `cad_assembly_bom_bridge.rs`, `cad_fem_bridge.rs`, `control_sim_bridge.rs`, `crash_io_bridge.rs`, `crash_race_bridge.rs`, `crash_telemetry_bridge.rs`, `daw_mixdown_bridge.rs`, `dcc_lod_bridge.rs`, `destruction_fracture_bridge.rs`, `eda_cad_thermal_bridge.rs`, `fluid_sim_bridge.rs`, `gis_cam_bridge.rs`, `image_color_sheet_bridge.rs`, `msh_study.rs`, `sculpt_path_tracer_bridge.rs`, `sim_matrix_sweep_bridge.rs`).
  - B (`Result<T, String>` or mixed typed-enum + `Result<T, String>` in the **same** module): **60** slice files return `Result<T, String>` from public/internal APIs, including bridges that define a typed error enum in the same file (`asset_gen/import.rs`, `asset_lineage_bridge.rs`, `dcc_character_bridge.rs`, `media_mograph_bridge.rs`, `nle_delivery_bridge.rs`, `physics_sandbox_bridge.rs`, `sim_field_bridge.rs`, `media_delivery/audio_mixdown.rs`, `crash_race_host/mod.rs`).
- **How they differ:** Typed error enums allow callers and tests to match failure classes (`InvalidName`, `InvalidOutputDir`, `Io`, `Cancelled`, `Verification`) programmatically, whereas `Result<T, String>` forces brittle substring matching on error messages. Mixing both in a single bridge module adds repetitive `.map_err(|e| e.to_string())` and loses error structure midway through a pipeline.
- **Pros/cons:** A: structured, matchable, self-documenting, clean boundary conversion to `String` for UI/script status lines. B: quick to write, but encourages string-matching assertions and inconsistent error taxonomy.
- **Recommended winner and why:** Standardize on typed `enum *Error` (embedding or converting `BridgeSupportError` where applicable) for all bridge and workspace library functions; convert to `String` only at the outermost UI/script-verb dispatch boundary (`iw*_script.rs`, `DesktopStudioApp` UI handlers).
- **Migration effort:** L — touch 60 files incrementally (high-churn if done all at once; best done per-domain as modules are touched).
- **Risk:** low — compile-time checked in Rust, though tests checking exact error string text must preserve `Display` formatting.
- **Crosses slice boundaries:** yes — shell script dispatch and UI actions expect `Result<_, String>`.
- **Replacement-plan overlap:** none.

### D19: IW5–IW8 `--script` verb argument parsing and artifact-directory plumbing
- **Job:** Parse finite `f64`/optional integer arguments from script tokens and resolve/create `<project_stem>_artifacts/<area>` output directories and project roots for `--script` bridge verbs.
- **Implementations:**
  - Argument parsers:
    - A: `host/desktop-studio/src/iw5_script.rs:54-69` (`parse_f64`, `parse_count`).
    - B: `host/desktop-studio/src/iw6_script.rs:117-136` (`pub(crate) fn parse_f64`, `pub(crate) fn parse_count` — verbatim copy of `iw5_script.rs`!).
    - C: `host/desktop-studio/src/iw8_script.rs:98-108` (`parse_int<T: FromStr>`).
  - Artifact root / project dir resolution (3 verbatim copies):
    - D: `host/desktop-studio/src/iw6_script.rs:464-495` (`iw6_output_root`, `iw6_output_dir`, `iw6_workflow_root`).
    - E: `host/desktop-studio/src/iw7_script.rs:195-226` (`iw7_output_root`, `iw7_output_dir`, `iw7_project_dir`).
    - F: `host/desktop-studio/src/iw8_script.rs:130-154` (`iw8_output_root`, `iw8_output_dir`).
- **How they differ:** `iw6_output_root`, `iw7_output_root`, and `iw8_output_root` are literally line-for-line identical except for the scratch fallback name (`"iw6_artifacts"` / `"iw7_artifacts"` / `"iw8_artifacts"`). `iw6_output_dir` returns `PathBuf` while `iw7_output_dir` and `iw8_output_dir` return `(PathBuf, PathBuf)`. `iw6_workflow_root` and `iw7_project_dir` are byte-for-byte identical.
- **Pros/cons:** Copy-pasting per wave (`iw5` → `iw6` → `iw7` → `iw8`) multiplies boilerplate and means any change to project artifact path resolution must be patched in 3–4 files.
- **Recommended winner and why:** Extract shared `parse_f64`, `parse_int`/`parse_count`, `script_output_root(scratch_name)`, `script_output_dir(scratch_name, area)`, and `script_project_dir()` into a small shared `script_common` helper (or keep in `iw6_script` / `bridge_support` and call from `iw5`/`iw6`/`iw7`/`iw8`).
- **Migration effort:** S — delete ~110 duplicated lines across 4 files.
- **Risk:** low — pure internal refactor with identical runtime paths and error messages.
- **Crosses slice boundaries:** no (though `app/script_dispatch.rs` in the shell slice dispatches into all four modules).
- **Replacement-plan overlap:** none.

### D20: Audio Studio dual editors (`audio_mix.rs` vs `daw_workspace`) and dual live-audio output paths (`DeviceSink` vs `StudioAudioOut`)
- **Job:** Edit and mix multi-track DAW projects (`daw::project::Project`) and play them back over a live host audio device.
- **Implementations:**
  - Dual DAW editors on the same `daw::project::Project` model:
    - A (`audio_mix.rs`): `host/desktop-studio/src/audio_mix.rs:1-35` (`//! Offline four-strip editor. The sequencer remains a separate document.`) — manages a separate 4-strip `daw::project::Project`, custom UI buttons, and its own temp-file save path.
    - B (`daw_workspace.rs` + `daw_workspace/{actions,files,plugins,transport}.rs`): full multi-track v2 DAW workspace with undo history, CLAP plugins, MIDI, audio takes, live transport, and `bridge_support` publishing. (`tests/media/daw_workspace_e2e.rs:7` explicitly notes `"leaving legacy audio_mix.rs untouched"`.)
  - Dual live playback device paths:
    - C (`play_live_device` / `record_capture_overdub` via `audio_dsp::sink::DeviceSink` / `audio_device::backend::Capture`): `host/desktop-studio/src/daw_workspace/transport.rs:375-486` and `host/desktop-studio/src/daw_io.rs:497-505` — gated to `#[cfg(target_os = "linux")]` with `#[cfg(not(target_os = "linux"))]` error stubs, even though `platform/audio-device/src/backend.rs:6-9` now compiles SDL3 `Playback`/`Capture` on **both** Linux and Windows (`cfg(any(target_os = "linux", target_os = "windows"))`), while `domains/audio/audio-dsp/src/sink.rs:99` still gates `DeviceSink` on `target_os = "linux"`.
    - D (`play_song` via `crate::studio_audio::StudioAudioOut`): `host/desktop-studio/src/daw_workspace/transport.rs:8,707` — uses SDL on Linux and WinMM (with estimated frame position, per `transport.rs:34-35` and `docs/art-and-media.md:68`) on Windows.
- **How they differ:** Users and scripts face two overlapping DAW surfaces (`audio_mix.rs` vs `daw_workspace.rs`) and two live-device playback APIs where `play_live_device` and `record_capture_overdub` hard-fail on Windows while `play_song` falls back to WinMM estimation instead of using the already-staged cross-platform SDL3 backend in `audio-device`.
- **Pros/cons:** Keeping `audio_mix.rs` preserves older CLI/UI journeys short-term, but duplicates project persistence and UI code. Keeping WinMM alongside SDL3 splits timing/xrun fidelity between OSes.
- **Recommended winner and why:** Standardize on `daw_workspace` as the single DAW editor (migrating or retiring `audio_mix.rs` once its legacy script verbs/journeys are moved), and unlock `audio_dsp::sink::DeviceSink` + `daw_workspace/transport.rs` + `daw_io.rs` for `#[cfg(any(target_os = "linux", target_os = "windows"))]` so both OSes share the staged SDL3 `audio-device` backend.
- **Migration effort:** L — retiring `audio_mix.rs` touches legacy UI/tests (`tests/media/audio_mix.rs`), and enabling SDL3 `DeviceSink`/capture on Windows requires cross-OS verification in `audio-dsp` + `desktop-studio`.
- **Risk:** medium — Windows audio device behavior and legacy `audio_mix` test journeys must be verified on real hardware/dummy SDL drivers.
- **Crosses slice boundaries:** yes — `domains/audio/audio-dsp/src/sink.rs:99`, `platform/audio-device/src/backend.rs:6`, and shell `host/desktop-studio/src/studio_audio.rs`.
- **Replacement-plan overlap:** aligns with **N10 (`sdl3` 3.4.22 — staged Windows audio and gamepad boundary, `M1`/`D20`)**.

### D21: Test scratch/temp-directory RAII guards and 9× copy-pasted `crash_sim_bin()` binary locators
- **Job:** Create isolated per-test temporary directories cleaned up on `Drop`, and locate the compiled `crash-race-cli` executable in integration tests.
- **Implementations:**
  - Temp-directory RAII structs (**49 copies** across the slice!):
    - A: **37** separate `Scratch` / `ScratchDir` / `TempDir` / `TempDirGuard` / `ScratchGuard` structs across `host/desktop-studio/tests/{art,cad,game,media,sim}/` (e.g., `tests/art/asset_gen_bridge.rs:27`, `tests/art/asset_lineage_bridge.rs:23`, `tests/art/flagship_material_journey.rs:50`, `tests/art/image_import.rs:26`, `tests/cad/cad_assembly_bom_bridge.rs:25`, `tests/cad/cad_authoring.rs:17`, `tests/media/media_delivery_4k.rs:550`, plus 30 more).
    - B: **12** inline `struct Scratch` copies inside `#[cfg(test)]` modules of `src/` (`asset_gen/studio.rs:751`, `crash_io_bridge.rs:2371`, `crash_race_bridge.rs:2761`, `crash_telemetry_bridge.rs:1878`, `daw_mixdown_bridge.rs`, `dcc_lod_bridge.rs`, `destruction_fracture_bridge.rs`, `fluid_sim_bridge.rs`, `gis_cam_bridge.rs`, `iw6_script.rs:1066`, `iw7_script.rs:692`, `nle_delivery_bridge.rs`).
  - `crash-race-cli` binary locator (**2 approaches, 10 files**):
    - C (9 copy-pasted `fn crash_sim_bin()` helpers): `host/desktop-studio/tests/game/timed_lap.rs:12`, `oval_pinch.rs:33`, `race_core.rs:125`, `grid_slot.rs:16`, `race_lap_stats.rs:97`, `two_player.rs:263`, `ai_race.rs:141`, `net_reference.rs:10`, `ai_race_save_guard.rs:41`.
    - D (Direct Cargo macro): `host/desktop-studio/tests/game/race_cli_evidence.rs:75` (`Command::new(env!("CARGO_BIN_EXE_crash-race-cli"))`).
- **How they differ:** Temp-dir helpers diverge on collision avoidance (`AtomicU64` + `pid` vs `SystemTime::now()`), canonicalization (some canonicalize `/tmp`, others don't — which matters for symlink-refusal tests!), and cleanup on panic. Even worse, all **9** copies of `crash_sim_bin()` check `CARGO_BIN_EXE_crash-race-cli` at runtime, then fall back to `format!("crash-sim{}", EXE_SUFFIX)` (`race_core.rs:130`) — a **stale binary name** from before `crash-sim` was renamed to `crash-race-cli` in `host/desktop-studio/Cargo.toml:26`!
- **Pros/cons:** One shared test-support `ScratchDir` (with canonicalized root option and `(pid, AtomicU64)` uniqueness) eliminates ~1,000+ lines of repetitive boilerplate; `env!("CARGO_BIN_EXE_crash-race-cli")` (or a single shared helper in `tests/game/main.rs`) removes the stale `"crash-sim"` fallback immediately.
- **Recommended winner and why:** Extract one shared `ScratchDir` helper for tests (in a shared `tests/common` or `#[cfg(test)]` `bridge_support::test_util`) and replace all 9 `crash_sim_bin()` copies with one helper using `CARGO_BIN_EXE_crash-race-cli` (with `"crash-race-cli"` if a fallback is kept for Broadsword's runner).
- **Migration effort:** M — mechanical replacement across test files (and fixing the 9 `crash_sim_bin` copies is S).
- **Risk:** low — test-only code.
- **Crosses slice boundaries:** yes — `tests/ui/`, `tests/agent/`, and other test suites also define local `Scratch` structs.
- **Replacement-plan overlap:** none.

### D22: Copy-pasted multi-file rollback test harnesses across 13 integration test files and 13 inline bridge test modules
- **Job:** Verify that multi-file publication refuses symlinks, preserves foreign files arriving after backup, rolls back all prior installs when the last member fails or is in-use/read-only, preserves backups when restore fails, and adopts assets while reporting cleanup warnings.
- **Implementations:**
  - A (13 separate `*_rollback.rs` integration test files, ~2,600 lines total):
    - `host/desktop-studio/tests/art/lod_rollback.rs` (212 lines)
    - `host/desktop-studio/tests/art/raster_rollback.rs` (196 lines)
    - `host/desktop-studio/tests/art/relief_rollback.rs` (214 lines)
    - `host/desktop-studio/tests/art/tracer_rollback.rs` (197 lines)
    - `host/desktop-studio/tests/cad/pcb_rollback.rs` (274 lines)
    - `host/desktop-studio/tests/game/race_rollback.rs` (199 lines)
    - `host/desktop-studio/tests/game/telemetry_rollback.rs` (171 lines)
    - `host/desktop-studio/tests/media/audio_rollback.rs` (195 lines)
    - `host/desktop-studio/tests/media/movie_rollback.rs` (211 lines)
    - `host/desktop-studio/tests/sim/fluid_rollback.rs` (236 lines)
    - `host/desktop-studio/tests/sim/fracture_rollback.rs` (225 lines)
    - `host/desktop-studio/tests/sim/io_rollback.rs` (175 lines)
    - `host/desktop-studio/tests/sim/study_rollback.rs` (178 lines)
  - B (13 inline `#[cfg(test)]` rollback suites inside `src/*_bridge.rs` with near-identical `enum Change` / `enum Obstruction` and test names like `blocked_restore_retains_the_backup`, `a_late_regular_file_is_preserved`, `missing_last_member_restores_all_files`, `permission_denied_on_install_and_all_restores`, `cleanup_denied_after_publication_adopts_assets_and_reports_stage`): `adaptive_render_bridge.rs:2144`, `cad_fem_bridge.rs:2573`, `crash_io_bridge.rs:2489,2567`, `crash_race_bridge.rs:2700,2913`, `crash_telemetry_bridge.rs:1817,2030`, `daw_mixdown_bridge.rs:2378,2609`, `dcc_lod_bridge.rs:2989,3265`, `destruction_fracture_bridge.rs:2583,2674`, `eda_cad_thermal_bridge.rs:3655`, `fluid_sim_bridge.rs:3048`, `gis_cam_bridge.rs:2287,2341`, `nle_delivery_bridge.rs:2593`, `sculpt_path_tracer_bridge.rs`.
  - C (`bridge_support.rs` rollback tests): tests `publish_staged_dir` directly via `PublishHook` / `PublishStep` (`host/desktop-studio/src/bridge_support.rs:1451-1535`).
- **How they differ:** Because each bridge copy-pasted its own `stage_and_commit` (D01), every bridge also had to copy-paste 6–9 fault-injection tests (including spawning a subprocess of `current_exe()` on Unix to test read-only cleanup/restore in 9 bridges!). Each new bridge adds ~400–500 lines of duplicated rollback tests and lengthens CI compile/run time.
- **Pros/cons:** Testing every bridge's copy-pasted publisher was necessary *only* because the publisher wasn't shared. Once D01 unifies publication in `bridge_support`, exhaustive fault-injection lives once in `bridge_support` (using `PublishStep` hooks), and each bridge needs only a small integration test proving it wires its artifacts + `adopt` DB commit through the shared publisher.
- **Recommended winner and why:** Standardize exhaustive rollback fault-injection tests in `bridge_support` (Approach C) once D01 is completed, and shrink the 13 `*_rollback.rs` + 13 inline suites to thin wiring checks (keeping domain-specific DB-adoption checks).
- **Migration effort:** M — follows directly after D01; deletes thousands of lines of duplicate fault-injection test scaffolding.
- **Risk:** low — coverage stays equivalent or stronger (every bridge benefits from the single canonical fault-injection suite).
- **Crosses slice boundaries:** yes — `dev_diagnostics_bridge.rs` (shell) has the same inline rollback pattern.
- **Replacement-plan overlap:** none.

## Comments
Counts: C1 hack-normalizing: 3; C2 ignored/skipped tests without issue link: 2; C3 stale/misleading: 5 (1 overlap with C2 at `tests/game/derby.rs:78-80`).
Approximate TODO/FIXME/HACK/XXX markers in the slice: 0 total (0 with an issue link).

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C1 | `host/desktop-studio/src/daw_workspace/transport.rs:406` | `/// Live DeviceSink transport stub for non-Linux targets (keeps Windows cross-builds clean).` | Normalizes keeping an OS-gated runtime error stub on Windows ("keeps Windows cross-builds clean") with no issue link, even though `audio-device::backend::sdl` already compiles on Windows (`platform/audio-device/src/backend.rs:6`). | rewrite + add issue link (or remove stub once `audio-dsp::sink::DeviceSink` enables Windows) |
| 2 | C1 | `host/desktop-studio/src/daw_workspace/transport.rs:475` | `/// Capture overdub stub for non-Linux targets (keeps Windows cross-builds clean).` | Same stub-normalizing pattern for live audio capture on Windows without a tracking issue. | rewrite + add issue link |
| 3 | C1 | `host/desktop-studio/tests/game/race_core.rs:124` | `/// Copied from timed_lap: Broadsword's runtime override, else Cargo's layout.` | Normalizes copy-pasting test binary locators instead of sharing a helper; this helper was copied 9 times and propagated a stale `"crash-sim"` fallback binary name. | delete (consolidate helper per D21) |
| 4 | C2 | `host/desktop-studio/tests/game/derby.rs:78-80` | `/// Ignored in the debug suite: one debug run is about 15 minutes. CI runs this test in release.` / `#[ignore = "15 s round; CI runs it in release"]` | Ignored test has no issue/PR link, and no workflow under `.github/` references `a_stopped_car_is_out_and_the_round_finishes` or `--ignored`, so it may silently never run in CI. | add issue link + verify/wire CI release run |
| 5 | C2 | `host/desktop-studio/tests/game/pre_follow_capture.rs:206` | `#[ignore]` (on `fn capture_pre_follow_fixtures()`) | Bare `#[ignore]` gives no reason string or issue link; future developers cannot tell at the attribute site whether it is a broken test or a manual fixture generator. | rewrite (`#[ignore = "manual fixture regenerator; run explicitly to recapture snapshots"]`) |
| 6 | C3 | `host/desktop-studio/src/script_lexer.rs:16` | `// lib.rs declares this module but does not call it yet; remove once it does.` (above `#![allow(dead_code)]`) | Stale: `script_lexer::tokenize` is actively called in `app/script_dispatch.rs:193`, `app/ui_actions.rs:861`, and `agent_studio_tools.rs:976`. Keeping `#![allow(dead_code)]` can hide real dead code. | delete comment and remove `#![allow(dead_code)]` |
| 7 | C3 | `host/desktop-studio/src/crash_race_host/mod.rs:14-15` | `//! place_on_grid copies cli::race::place_on_grid operation for operation until the CLI slice replaces that copy with a call here.` | Stale: `cli::race` no longer exists, and `host/desktop-studio/src/crash_race_host/cli_race.rs:406` already calls `crate::crash_race_host::place_on_grid`. | delete those two doc lines |
| 8 | C3 | `host/desktop-studio/tests/game/timed_lap.rs:11-12` (and 8 copies: `oval_pinch.rs:32`, `grid_slot.rs:15`, `race_core.rs:124`, `race_lap_stats.rs:97`, `two_player.rs:263`, `ai_race.rs:141`, `net_reference.rs:10`, `ai_race_save_guard.rs:41`) | `/// CARGO_BIN_EXE_crash-race-cli at, else the cargo layout next to the test executable.` + `fn crash_sim_bin()` falling back to `format!("crash-sim{}", ...)` | Stale/misleading binary name: the fallback searches for `crash-sim` even though the binary in `host/desktop-studio/Cargo.toml:26` is named `crash-race-cli`. | rewrite (replace all 9 copies with a shared `crash-race-cli` helper) |
| 9 | C3 | `host/desktop-studio/tests/media/daw_transport.rs:237` | `/// Hosts without SDL use StudioAudioOut.` (under `#[cfg(not(target_os = "linux"))]`) | Stale/misleading: `platform/audio-device/src/backend.rs:6` now compiles SDL3 on both Linux and Windows (`cfg(any(target_os = "linux", target_os = "windows"))`); only `audio-dsp::sink::DeviceSink` remains Linux-gated. | rewrite to accurately name the `DeviceSink` Linux gate / WinMM `StudioAudioOut` path |
| 10 | C3 | `host/desktop-studio/tests/game/derby.rs:78-80` | `/// Ignored in the debug suite: one debug run is about 15 minutes. CI runs this test in release.` | Misleading if CI does not actually invoke `--ignored` for `derby` (no `.github/` reference found in Forge or Broadsword); encourages assuming CI covers it when it may not. | rewrite after verifying CI configuration (or add CI job) |

#### Suspicious-looking comments that should be KEPT
1. **`host/desktop-studio/src/cad_authoring.rs:23-24`** — `/// The solver uses a voxel mesh. That is good enough to compare designs and for displacement, but not to judge peak surface stress. The mark comes first because panels cut long status lines.`
   - **Why keep:** Although `"good enough"` matches C1 keyword scans, this comment does not excuse a hack; it documents a genuine physical-modeling limitation of the voxel FEM solver and explains why the UI puts `"approximate FEM"` at the front of the status string so truncation never hides the caveat.
2. **`host/desktop-studio/src/bridge_support.rs:1155-1158` and `1426-1435`** — `// Best-effort check against a target appearing during staging...` and `/// - **Abrupt termination mid-swap**: on an existing target_dir, the per-file backup-and-swap loop is not crash-atomic across multiple files...`
   - **Why keep:** Phrases like `"best-effort"` and `"not crash-atomic"` look like shortcut rationalizations out of context, but they accurately document POSIX/Windows filesystem atomicity boundaries and recovery paths so callers know to serialize publishes and where `.bridge.publish-*.tmp/backup` resides after a power loss.
3. **`host/desktop-studio/src/msh_study.rs:55-66`** — `/// Whether fem::msh_import currently preserves named physical groups.` (`IMPORTER_PRESERVES_NAMED_GROUPS = false`) and `BOUNDARY_SELECTION_NOTE`.
   - **Why keep:** Uses `"currently"`, which often indicates drift, but we verified `domains/sim/fem/src/` genuinely does not parse `$PhysicalNames` and the comment explains a visible report-level engineering invariant (`BOUNDARY_SELECTION_NOTE`) rather than hiding a workaround.

## Notes
- **Cross-slice pointers for other audit slices:**
  - **Shell slice (`host/desktop-studio/src/{dev_diagnostics_bridge,background_actions,path_requests,document_undo,studio_audio}.rs`)**: `dev_diagnostics_bridge.rs:1616` carries another copy of `TrackedFile` (D01), `background_actions.rs:403` and `path_requests.rs:1053` duplicate staging/atomic-write/path-validation primitives from `bridge_support.rs` (D01–D03), and `document_undo.rs:154` is the natural consolidation home for the workspace undo stack mechanics (D17).
  - **Core/Platform slices**: IEEE CRC-32 (`foundation::hash::crc32`) is duplicated in `core/reflect/src/crc32.rs:26`, `core/agent-api/src/asset_gen/provider.rs:894`, and `host/agent-model/src/threemf.rs:49` (D09); `asset_db::fnv1a_64` duplicates `foundation::hash::fnv1a64` (D09); `domains/audio/audio-dsp/src/sink.rs:99` still gates `DeviceSink` on `target_os = "linux"` even though `platform/audio-device/src/backend.rs:6` already enables SDL3 on Windows (D20).
  - **CI / Broadsword slice**: Verify whether `tests/game/derby.rs:80` (`a_stopped_car_is_out_and_the_round_finishes`, marked `#[ignore = "15 s round; CI runs it in release"]`) is actually executed by any release-mode runner outside `.github/` (e.g., Broadsword scripts or external CI config).
- **Binary/non-text assets**: `host/desktop-studio/assets/studio-bold.ttf` (1 binary font file) was not inspected for text comments; font licensing/attribution is already tracked in `REPLACEMENT-PLAN.md` (`A03`).
- **Verification constraint**: Per read-only audit rules, no `cargo check`/`cargo test`/`cargo clippy` commands were executed; all findings are grounded in direct static inspection of the cited files and line numbers.
