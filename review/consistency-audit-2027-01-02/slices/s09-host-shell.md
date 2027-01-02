# Slice s09-host-shell: Forge host: studio shell, sessions, projects, agents, jobs
Audited commit: forge b72d6b27 / broadsword main.
Scope summary: Audited all 487 files (409 Rust files, 231,062 lines) across `host/agent-model/`, `host/studio/`, the listed shell/session/project/agent/job/dev/live/bin modules in `host/desktop-studio/src/`, and the listed test suites in `host/desktop-studio/tests/`. Focused on functional duplications across desktop hosting, MCP/JSON-RPC servers, atomic I/O, codecs, path/link validation, undo stacks, job pools, settings, persistence formats, CLI binaries, and test harnesses, plus shortcut-encouraging or stale comments.
Number of duplications found: 21.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | Studio desktop hosts & UI shells (`forge-studio` vs `broadsword-studio`) | 2 | Keep both during transition; standardize new UI on `host/studio` (`studio-ui`) | L | high | yes | high |
| D02 | MCP / JSON-RPC 2.0 stdio servers | 4 | `core/agent-api::mcp_server::Server<T>` (extended for policy/structuredContent) | M | med | yes | high |
| D03 | Atomic file write (sibling temp + rename) helpers | 12+ | Single `foundation::fs::write_atomic` (based on `bridge_support`/`export.rs` `FileId` checks) | M | med | yes | high |
| D04 | Base64 encode/decode codecs | 6 | `core/foundation::base64_codec` | S | low | yes | high |
| D05 | Windows reserved device-name / filename validators | 8+ | Public `foundation::path::is_windows_reserved_name` (from `ordinary_component`) | S | low | yes | high |
| D06 | Symlink & Windows reparse-point (`is_link`) checks | 2 patterns (11+ sites) | Public `foundation::path::is_link` checking `FILE_ATTRIBUTE_REPARSE_POINT` | S | low | yes | high |
| D07 | Per-user Studio settings systems | 2 | `host/studio/src/settings.rs` (JSON + explicit `Store` + `threads::spawn_beside`) | M | med | no | med |
| D08 | File picking (native `rfd` dialogs vs custom `FileBrowser` + `PathRequest`) | 2 | `host/studio/src/files.rs` (`rfd`) for desktop; keep `PathRequest` only for scripted/headless paths | L | med | yes | med |
| D09 | Undo/redo history stacks across Studio & agent-model | 8 | `foundation::undo::History` wrapped with `TrackedHistory` save-point & capacity bounds | L | med | yes | high |
| D10 | JSON serialization, escaping & strict-object validation | 4 | `foundation::json` + shared strict-object reader helpers | M | low | yes | high |
| D11 | Background job execution, thread spawning & phase enums | 5 | `core/threads` for compute + one unified host `BackgroundComputePool` job model | L | med | yes | high |
| D12 | Four copy-pasted crash-race CLI binaries vs `crash-race-cli` | 5 | Consolidate `derby`/`heat`/`pass`/`sprint` onto shared `crash_race_host` runner / `crash-race-cli` | M | low | yes | high |
| D13 | IEEE CRC-32 and STORED ZIP writers in `host/agent-model` | 2 CRC / 2 ZIP | `foundation::hash::crc32` + one parameterized `zip_store` helper | S | low | yes | med |
| D14 | Parallel USDA/USDZ exporters (`agent-model` vs `core/scene`) | 2 | Keep both short-term; merge `agent-model`'s stdlib USDZ/USDA writer into `core/scene` | M | med | yes | med |
| D15 | Project container & document serialization formats + hex codecs | 3 containers / 3 doc styles / 3 hex | Unify on `foundation::json` + shared hex codec; converge `BSSESSION`/`BSPROJECT` | L | high | yes | med |
| D16 | Duplicated Studio domain, `PermissionScope`, and `StudioTheme` enums/tables | 3 Studio / 2 Scope / 2 Theme | Canonical `StudioKind` in `agent-api`, unified `PermissionScope`, single `StudioTheme` codec | S | low | yes | med |
| D17 | Dual paint-canvas representations (`TexturePaintCanvas` vs `ImageDocument`) | 2 | `studio_shell::image_doc::ImageDocument` (retire 64x64 `TexturePaintCanvas` sync shim) | M | med | no | med |
| D18 | Divergent OS audio playback backends in `StudioAudioOut` (WinMM vs SDL3) | 2 | `audio_device::backend::Playback` (SDL3) on both Linux and Windows | M | med | yes | med |
| D19 | Fragmented error-handling styles (`String` vs 21 bespoke error types) | 2 styles (21+ types) | Structured domain errors at crate/module boundaries; avoid lossy `String` flattening | M | low | yes | low |
| D20 | Multiple directory/file staging & transactional rollback engines | 5 | Shared staging/transaction primitive in `foundation` or `desktop-studio::session` | M | med | yes | med |
| D21 | Duplicated test & benchmark harnesses (79 temp guards, MCP clients, RSS FFI, PNGs) | 4 clusters | Shared test-support modules (`scratch`, `agent_protocol::client`, `foundation` RSS, `mediaio::png`) | M | low | yes | high |

---

## Findings

### D01: Studio desktop hosts & UI shells (`forge-studio` vs `broadsword-studio`)
- **Job:** Provide the interactive desktop Studio window, layout chrome, viewport presentation, settings persistence, project open/save, and headless `--script`/`--agent` entry points.
- **Implementations:**
  - A: `host/studio/src/lib.rs:42` (`Studio`), `host/studio/src/main.rs:34` (`forge-studio`), `host/studio/src/start.rs:1`, `host/studio/src/template.rs:1` — newer desktop host built on `platform/ui` (`studio-ui` / `egui` + `egui-wgpu` + `egui_tiles`), `rfd` native dialogs, `reflect::command`, `game_editor::session::Session`, and `agent_api::mcp_server`.
  - B: `host/desktop-studio/src/lib.rs:264` (`DesktopStudioApp`), `host/desktop-studio/src/main.rs:77` (`broadsword-studio`), `host/desktop-studio/src/win32_host.rs:1` (`Win32Window`), `host/desktop-studio/src/ui_compositor.rs:27` (`StudioDockLayout`), `host/desktop-studio/src/studio_shell/` — monolithic 9-studio host drawing into a CPU `StudioFramebuffer` with `editor-shell`/`vector2d`/`text`, custom hit-test rectangles (`modes_ui.rs`, `file_browser.rs`, `exit_prompt.rs`), and its own `verb_registry` + `agent_stdio`.
- **How they differ:** A has real OS accessibility (`accesskit`), IME, native file dialogs, GPU-composited widgets, and clean decoupled screens (`level-screen`), but currently hosts only the Start page and Level Editor. B covers all 9 studios (DCC, Image, CAD, Media, Audio, Sim, Dev, EDA, Geo), headless script verbs, and cross-studio bridges, but maintains a bespoke pixel-blitted UI compositor with hardcoded pixel rects (e.g., `file_browser.rs:34-39`, `exit_prompt.rs:10-11`).
- **Pros/cons:** A: modern widget/accessibility/DPI foundation, small clean host (`~2.5k` LOC), uses `core/threads` and `agent_api::mcp_server`; limited to Level Editor so far. B: complete 9-studio feature coverage and deep E2E test suite; huge maintenance burden (`>150k` LOC) with custom UI chrome that diverges from `platform/ui`.
- **Recommended winner and why:** Keep both during the transition, with `host/studio` (`studio-ui`) as the long-term host shell target as each studio screen migrates off the CPU framebuffer shell. Avoid adding new shell chrome primitives to `host/desktop-studio`.
- **Migration effort:** L — requires migrating each studio screen and bridge panel from `desktop-studio`'s framebuffer `modes_ui`/`studio_shell` into `studio-ui` screens.
- **Risk:** high — `broadsword-studio` currently owns all non-game studios, project persistence (`BSSESSION`/`BSPROJECT`), and 100+ integration tests.
- **Crosses slice boundaries:** yes (`platform/ui`, `platform/editor-shell`, `platform/window-input`, `domains/game/level-screen`, and all domain studio crates).
- **Replacement-plan overlap:** `R09` (`egui`), `R10` (`egui-wgpu`), `R11` (`egui_tiles`) in RW3 (`replace-in-house`, P3, revisit only after v1 evidence).

### D02: MCP / JSON-RPC 2.0 stdio servers
- **Job:** Serve bounded newline-delimited JSON-RPC 2.0 and Model Context Protocol (`initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`) over stdin/stdout with protocol version negotiation and malformed/oversized line handling.
- **Implementations:**
  - A: `core/agent-api/src/mcp_server.rs:62` (`Server<T: Tools>`) consumed by `host/studio/src/agents.rs:21,205` (`impl Tools for Agent`) — reusable trait-based stdio MCP server with `MAX_LINE_BYTES`, `NOT_INITIALIZED`, version negotiation, `readOnlyHint`/`openWorldHint` annotations, and text + base64 PNG `Part` responses.
  - B: `host/desktop-studio/src/agent_stdio.rs:295,349-560` (`AgentStdioServer`, `serve`, `discard_line`, `handle_line`, `dispatch`, `tool_result`) — hand-rolled stdio server supporting both `--mcp` and direct JSON-RPC modes, `structuredContent`, and `--grant`/`--deny`/`--max-commands` policy gates; imports only low-level `agent_api::mcp::{rpc_result, rpc_error, negotiate_mcp_version}`.
  - C: `host/agent-model/src/mcp.rs:369,405-520,930-994` (`McpServer`, `serve`, `discard_line`, `handle_line`, `dispatch`, `tool_result`) — second hand-rolled stdio MCP server duplicating line capping, `discard_line`, `initialize`, `tools/list`, `tools/call`, and `NOT_INITIALIZED`.
  - D: `host/desktop-studio/src/crash_agent/rpc.rs:15,53,82-320` (`serve`, `read_capped`, `discard_until_newline`, `dispatch`, `mcp_result`) — third hand-rolled JSON-RPC/MCP stdio server that bypasses `agent_api::mcp` entirely, redeclares `MCP_VERSIONS` (`rpc.rs:15`) and JSON-RPC error codes (`crash_agent/mod.rs:41-46`), and sets `MAX_LINE_BYTES = 4 MiB` (`crash_agent/mod.rs:24`) instead of `1 MiB`.
  - *(Distinct local IPC note: `host/studio/src/door.rs:108`, `door/pipe.rs`, `door/socket.rs` run a live-window Unix-socket/named-pipe JSON-line protocol for sharing an open editor window; that transport serves a different job than stdio MCP.)*
- **How they differ:** Real protocol divergences have already appeared across the 4 copies: `crash_agent/rpc.rs:265` rejects `ping` before `initialize` (whereas A, B, and C allow `ping` pre-init), returns `INVALID_REQUEST` (`-32600`) instead of `NOT_INITIALIZED` (`-32003`) before `initialize` (`rpc.rs:306`), and returns `PARSE_ERROR` (`-32700`) for oversized lines (`rpc.rs:102`) whereas A, B, and C return `INVALID_REQUEST` (`-32600`). Only A emits MCP tool `annotations` (`readOnlyHint`), while only B/C emit `structuredContent` and support `AgentGrant` policy errors.
- **Pros/cons:** A: clean reusable framing, zero duplication per host, supports binary PNG parts; lacks optional raw JSON-RPC mode, `structuredContent`, and custom RPC error codes. B/C: support `structuredContent` and policy/budget RPC errors (`-32001`, `-32002`); duplicate ~200 LOC of framing/handshake each. D: completely disconnected from `agent_api::mcp`, drifts on error codes and handshake rules.
- **Recommended winner and why:** Standardize on `core/agent-api::mcp_server::Server<T>` extended with optional `structuredContent`, typed RPC error returns (`ToolCallError::Rpc(code, msg, data)`), configurable `max_line_bytes`, and an optional raw-JSON-RPC dispatch toggle. That lets `host/studio`, `host/agent-model`, `agent_stdio`, and `crash_agent` share one audited framing and MCP handshake implementation.
- **Migration effort:** M — extend `core/agent-api/src/mcp_server.rs` and adapt `agent_stdio.rs`, `agent-model/src/mcp.rs`, and `crash_agent/rpc.rs` to implement `Tools`.
- **Risk:** medium — protocol error codes and `crash_agent` pre-init `ping`/oversized-line behavior are asserted by existing E2E tests (`tests/agent/*`, `tests/agent/crash_agent.rs`, `host/agent-model/tests/mcp_e2e.rs`).
- **Crosses slice boundaries:** yes (`core/agent-api`).
- **Replacement-plan overlap:** none.

### D03: Atomic file write (sibling temp + rename) helpers
- **Job:** Write a file atomically via a unique sibling temporary file, flush/fsync, verify target/link safety, rename or hard-link into place, and clean up the staging file on error.
- **Implementations:**
  - A: `host/desktop-studio/src/bridge_support.rs:479-530` (`atomic_write` / `atomic_write_with`) — unique sibling temp, symlink checks, `sync_all`, rename, cleanup on error.
  - B: `host/desktop-studio/src/path_requests.rs:961,991` (`staging_path`, `write_bytes_atomic`, `write_bytes_atomic_checked`) — `.tmp.forge_path.{pid}.{seq}`, Windows trailing dot/space alias avoidance, optional no-overwrite via `hard_link`.
  - C: `host/desktop-studio/src/studio_settings.rs:174` (`write_atomically`) — `.{pid}.tmp` (no sequence counter!), follows symlinks via `foundation::path::canonicalize`, `File::create` (not `create_new`), `sync_all` + rename.
  - D: `host/studio/src/settings.rs:284` (`write_whole`) — `.{pid}.tmp` (no sequence counter!), uses `Path::canonicalize()` directly (keeps `\\?\` prefix on Windows), `File::create`, `sync_all` + rename.
  - E: `host/desktop-studio/src/ui_compositor.rs:917` (`save_layout`) — fixed `path.with_extension("layout.tmp")`, uses `std::fs::write` (no `create_new`, no `sync_all`, no cleanup of `.layout.tmp` if `rename` fails).
  - F: `host/desktop-studio/src/session/storage.rs:226` (`publish`) & `host/desktop-studio/src/session/members.rs:196` (`stage`/`commit`) — `.tmp.session.{pid}.{seq}` / `.tmp.asset.{pid}.{seq}`, `create_new`, `FileId` identity check before cleanup/commit, Windows `share_mode(0x1)` in `members.rs:203`, `hard_link` or `rename`.
  - G: `host/desktop-studio/src/background_render.rs:319` (`.bg-{pid}-{seq}.tmp`, `create_new`, `sync_all`, `hard_link`), `host/desktop-studio/src/dev_diagnostics_bridge.rs:1825` (`.tmp.{name}.{pid}.{seq}`, `FileId`), `host/desktop-studio/src/studio_shell/interactive/dev.rs:580` (`replace_dev_file`, `.broadsword-save-{pid}-{seq}.tmp`, preserves permissions), `host/desktop-studio/src/live_adapters/cad_solid.rs:1114` (`write_files`), `host/desktop-studio/src/habit_editor/brief.rs:191` (directory stage + `foundation::path::rename_folder`).
  - H: `host/agent-model/src/export.rs:345-380` (`write_atomic` / `publish_staged` — `.forge-model.{pid}.{id}.tmp`, `create_new`, `FileId` check) and `host/agent-model/src/workflow_export.rs:1115-1140` (`.forge-workflow-report-{pid}-{seq}.{ext}.tmp`, `create_new`, `sync_all`, rename).
  - I (cross-slice): `platform/ui/src/document.rs:558` (`studio_ui::document::write`, called by `host/studio/src/agents.rs:193`), `core/asset-db/src/store.rs:522` (`atomic_write_file`), `host/desktop-studio/src/asset_lineage_bridge.rs:2557`, `host/desktop-studio/src/audio_spectral_bridge.rs:1985`.
- **How they differ:** Security and durability guarantees vary wildly: `ui_compositor.rs:919` lacks `create_new`, `sync_all`, unique temp naming, and error cleanup; `studio_settings.rs:181` and `studio/src/settings.rs:289` omit a monotonic sequence counter (same-process collision risk) and use `File::create` instead of `create_new`; only `export.rs`, `session/{storage,members}.rs`, and `dev_diagnostics_bridge.rs` verify `foundation::file_id::FileId` before unlinking/publishing.
- **Pros/cons:** Scattered inline implementations are easy to get subtly wrong on Windows/symlinks/crashes; a single `foundation` helper with options (`OverwritePolicy::{Replace, CreateNew}`, `SymlinkPolicy::{Refuse, FollowTarget}`, `preserve_permissions`) centralizes all edge cases and `FileId` verification.
- **Recommended winner and why:** Extract one canonical `foundation::fs::write_atomic` (building on the `create_new` + `sync_all` + `FileId` verification pattern in `host/agent-model/src/export.rs:345` and `host/desktop-studio/src/session/storage.rs:226`) and migrate all 12+ callers onto it.
- **Migration effort:** M — add `foundation::fs::write_atomic` with options and replace call sites one module at a time.
- **Risk:** medium — several tests specifically assert staging filename patterns (e.g., `tests/agent/path_requests.rs:674`, `tests/ui/shell_responsive.rs:389`) and error message wording; those tests must be updated alongside migration.
- **Crosses slice boundaries:** yes (`core/foundation`, `core/asset-db`, `platform/ui`, and `host/desktop-studio/src/bridge_support.rs` + domain bridges).
- **Replacement-plan overlap:** none.

### D04: Base64 encode/decode codecs
- **Job:** Encode binary payloads to RFC 4648 Base64 and strictly decode Base64 strings with canonical padding and trailing-bit checks.
- **Implementations:**
  - A: `core/foundation/src/base64_codec.rs:1-317` — canonical strict RFC 4648 Base64 and Base64url codec with 256-entry precomputed decode tables and structured `Base64Error`.
  - B: `core/agent-api/src/asset_gen/adapters/http.rs:26,428,457` (`BASE64_TABLE`, `base64_encode`, `base64_decode`) — imported by `core/agent-api/src/mcp_server.rs:8`, `host/agent-model/tests/asset_gen_mcp.rs:30`, and `host/desktop-studio/tests/project/portable_sources.rs:7`.
  - C: `host/agent-model/src/asset_gen_tools.rs:80,1787,1836` (`BASE64_TABLE`, `base64_encode`, `base64_decode`).
  - D: `host/desktop-studio/src/session.rs:683,685,701` (`BASE64`, `encode_base64`, `decode_base64`).
  - E: `host/desktop-studio/src/project_docs/image_doc.rs:94,1003,1046` (`BASE64_TABLE`, `encode_base64`, `decode_base64_strict`).
  - F: `host/desktop-studio/src/project_docs/media_ws.rs:2122,2124,2147` (`B64_TABLE`, `encode_base64`, `decode_base64`).
- **How they differ:** `core/agent-api/.../http.rs:457` silently strips ASCII whitespace (tested in `core/agent-api/tests/asset_gen_adapters.rs:374`), whereas `foundation::base64_codec`, `asset_gen_tools.rs`, `image_doc.rs`, and `media_ws.rs` reject whitespace; `image_doc.rs` and `media_ws.rs` add pre-decode `max_bytes` caps; `session.rs` writes into `&mut String`.
- **Pros/cons:** A (`foundation::base64_codec`) is already depended on by every single one of these crates, uses fast const 256-byte LUTs, validates RFC 4648 §3.5 canonical trailing bits, and has typed errors. B–F duplicate 60–100 LOC each with subtle whitespace/padding divergences.
- **Recommended winner and why:** `core/foundation::base64_codec`. Where a caller needs a size cap (`image_doc.rs`, `media_ws.rs`), check `input.len() > max_bytes.div_ceil(3) * 4` before calling `foundation::base64_codec::decode_standard`; where whitespace tolerance is intentionally required for external HTTP APIs (`agent-api/.../http.rs`), filter ASCII whitespace before delegating to `foundation::base64_codec`.
- **Migration effort:** S — mechanical replacement in 5 files plus deleting ~400 LOC of duplicated codec tables and unit tests.
- **Risk:** low — strict RFC 4648 standard encoding is identical across all implementations; just preserve whitespace stripping where external HTTP responses expect it.
- **Crosses slice boundaries:** yes (`core/foundation`, `core/agent-api`, and `platform/animation-core/src/gltf_import.rs:53`).
- **Replacement-plan overlap:** none.

### D05: Windows reserved device-name / filename validators
- **Job:** Reject Windows reserved DOS device names (`CON`, `PRN`, `AUX`, `NUL`, `CONIN$`, `CONOUT$`, `COM0–9`, `LPT0–9`, superscripts `¹²³`) and illegal filename characters so project/export paths stay portable and never open a Windows device.
- **Implementations:**
  - A: `core/foundation/src/path.rs:117-135` (`ordinary_component`, private) — checks `CON`/`PRN`/`AUX`/`NUL`/`CONIN$`/`CONOUT$`, `COM1–9`/`LPT1–9`, superscripts `¹`/`²`/`³`, trailing spaces/dots, and illegal chars.
  - B: `host/desktop-studio/src/bridge_support.rs:73-90` (`pub fn is_windows_reserved_name`) — imported by `host/desktop-studio/src/app/ui_actions.rs:41`; checks `CONIN$`/`CONOUT$` and `COM0–9`/`LPT0–9`.
  - C: `host/desktop-studio/src/capability_pipeline.rs:124-149` (`local_part_name`) — checks `CONIN$`/`CONOUT$`, `COM0–9`/`LPT0–9`, and superscripts `\u{b9}`/`\u{b2}`/`\u{b3}`.
  - D: `host/agent-model/src/export.rs:251-270` (`validate_stem`) — checks `CON`/`PRN`/`AUX`/`NUL`/`COM0–9`/`LPT0–9`, omits `CONIN$`/`CONOUT$` and superscripts.
  - E: `host/desktop-studio/src/project_docs/artifact_index.rs:56-59,143` (`WINDOWS_RESERVED_NAMES` 22-entry array) — misses `CONIN$`/`CONOUT$`, `COM0`/`LPT0`, and superscripts.
  - F: `host/desktop-studio/src/live_adapters/cad_solid.rs:365`, `host/desktop-studio/src/live_adapters/geo_terrain.rs:292`, `host/desktop-studio/src/live_adapters/level_bundle.rs:973` — each hand-rolls its own `CON|PRN|AUX|NUL` + `COM`/`LPT` match.
  - G (cross-slice): 12+ other bridge files in `host/desktop-studio/src/*_bridge.rs`, `msh_study.rs:485`, `compositing/source.rs:59`.
- **How they differ:** Inconsistent edge-case coverage: `artifact_index.rs` accepts `CONIN$`, `CONOUT$`, `COM0`, and `COM¹` while `capability_pipeline.rs` and `bridge_support.rs` reject them; `foundation::path::ordinary_component` accepts `COM0`/`LPT0` while `export.rs` and `capability_pipeline.rs` reject them.
- **Pros/cons:** Centralizing in `foundation::path` makes every crate enforce the exact superset (`CON`, `PRN`, `AUX`, `NUL`, `CONIN$`, `CONOUT$`, `COM0–9`, `LPT0–9`, superscripts `¹²³`, trailing dot/space trimming before stem split) with one test suite.
- **Recommended winner and why:** Expose `pub fn is_windows_reserved_name(segment: &str) -> bool` (and `is_portable_filename_segment`) in `core/foundation/src/path.rs` using the complete superset from `capability_pipeline.rs:124` + `path.rs:117`, and delete all 20+ local copies.
- **Migration effort:** S — add one public function in `core/foundation/src/path.rs` and swap callers.
- **Risk:** low — only tightens inconsistent gaps (e.g., rejecting `CONIN$`/`COM¹` everywhere) and preserves all valid names.
- **Crosses slice boundaries:** yes (`core/foundation` and ~14 non-slice bridge modules in `host/desktop-studio/src/`).
- **Replacement-plan overlap:** none.

### D06: Symlink & Windows reparse-point (`is_link`) checks
- **Job:** Determine from `fs::Metadata` (from `symlink_metadata`) whether a filesystem entry is a symbolic link or Windows NTFS directory junction/reparse point so sandboxed writes and reads fail closed.
- **Implementations:**
  - A (checks both `FILE_ATTRIBUTE_REPARSE_POINT (0x400)` on Windows and `is_symlink()`):
    - `host/desktop-studio/src/agent_studio_tools/access.rs:26-36` (`pub(crate) fn is_link`)
    - `host/desktop-studio/src/background_actions.rs:256-265` (`fn is_link`)
    - `host/desktop-studio/src/live_script.rs:490-500` (`fn is_link`)
    - `host/desktop-studio/src/session/storage.rs:29-38` (`pub(super) fn is_link`)
    - `host/desktop-studio/src/app/package.rs:978-981` (inline `meta.file_attributes() & 0x400 != 0`)
  - B (checks ONLY `meta.file_type().is_symlink()`, missing Windows reparse-point junctions):
    - `host/agent-model/src/mcp.rs:567`
    - `host/agent-model/src/asset_gen_tools.rs:917,945`
    - `host/agent-model/src/asset_gen_config_cli.rs:352`
    - `host/agent-model/src/workflow_mcp.rs:843,861`
    - `host/agent-model/src/workflow_export.rs:995,1029,1053,1072`
    - `host/desktop-studio/src/dev_diagnostics_bridge.rs:1516,1545,1594`
- **How they differ:** Pattern A explicitly guards against Windows NTFS directory junctions (`FILE_ATTRIBUTE_REPARSE_POINT == 0x400`), which can be created without elevated privileges on Windows and redirect sandboxed paths. Pattern B relies solely on `FileType::is_symlink()`, leaving a security inconsistency on Windows across `agent-model` and `dev_diagnostics_bridge`.
- **Pros/cons:** Pattern A is strictly safer and already written 5 times verbatim in `desktop-studio`. Pattern B is shorter but misses non-symlink reparse points on Windows.
- **Recommended winner and why:** Move `is_link(meta: &fs::Metadata) -> bool` (Pattern A) into `core/foundation/src/path.rs` and call it from all 11+ sites (and `core/foundation/src/native.rs:707`).
- **Migration effort:** S — add one 10-line helper in `foundation::path` and replace the 5 local copies + 6 `.is_symlink()` sandbox checks.
- **Risk:** low — only closes a Windows junction bypass in sandboxed paths.
- **Crosses slice boundaries:** yes (`core/foundation/src/native.rs:707` and other crates checking `is_symlink()`).
- **Replacement-plan overlap:** none.

### D07: Per-user Studio settings systems
- **Job:** Resolve the per-user config directory (`APPDATA` / `XDG_CONFIG_HOME` / `HOME/.config`), allow env-var override, parse and validate persisted preferences, preserve damaged files untouched with a user warning, and save changes atomically.
- **Implementations:**
  - A: `host/studio/src/settings.rs:16,24,142,211` — env var `FORGE_STUDIO_SETTINGS`, stores versioned JSON in `<config>/broadsword/forge-studio.json`, explicit `Store` injected into `Studio::new`, writes asynchronously on a background thread via `threads::spawn_beside("settings", ...)`.
  - B: `host/desktop-studio/src/studio_settings.rs:28,37,68,210,304` — env var `BROADSWORD_STUDIO_SETTINGS`, stores custom `schema=1` `key=value` text (with tab-separated `bind=<chord>\t<action>`) in `<config>/broadsword/studio.settings`, opts in via `thread_local! OPTED_IN`, writes synchronously on the UI thread with `write_atomically`.
- **How they differ:** Both resolve the exact same `<config>/broadsword/` folder via identical `APPDATA`/`XDG_CONFIG_HOME`/`HOME` logic (`studio/src/settings.rs:168-174` vs `studio_settings.rs:58-63`), but store different formats (JSON vs line `key=value`), use different env vars, different concurrency models (non-blocking coalesced writer thread vs blocking UI-thread write), and different DI patterns (explicit `Store` vs `thread_local!`).
- **Pros/cons:** A: standard `foundation::json`, non-blocking writes that coalesce rapid updates and never stall frames, no hidden thread-local global state. B: synchronous I/O can stall UI frames on slow/networked home directories, uses a bespoke parser/serializer, and relies on `thread_local!` opt-in.
- **Recommended winner and why:** Standardize on A's design (`foundation::json` + explicit `Store` + coalesced `threads::spawn_beside` writer + shared `foundation::path` config-dir lookup), adding theme/keymap fields into one shared settings schema as `host/studio` absorbs `desktop-studio`.
- **Migration effort:** M — extract config-dir resolution and async `Store` into a shared helper; migrate `studio_settings.rs` with one-time fallback read of legacy `studio.settings`.
- **Risk:** medium — must preserve backward readability of existing user `studio.settings` files and keep headless/test opt-out guarantees.
- **Crosses slice boundaries:** no (both live in `s09-host-shell`).
- **Replacement-plan overlap:** none.

### D08: File picking (native `rfd` dialogs vs custom `FileBrowser` + `PathRequest`)
- **Job:** Let the user pick files or folders for Open, Save As, Import, and Export without blocking the UI thread.
- **Implementations:**
  - A: `host/studio/src/files.rs:30-103` (`Files`, `Question`, `system_dialogs`) — spawns a thread opening native OS dialogs via `rfd::FileDialog` (XDG desktop portal on Linux, Win32 Common Item Dialog on Windows) with an injectable `Asker` closure for headless tests.
  - B: `host/desktop-studio/src/file_browser.rs:1-983` (`FileBrowser`) + `host/desktop-studio/src/path_requests.rs:1-1242` (`PathRequestKind`, `PathRequestState`) — 2,225 lines of custom framebuffer directory listing, keyboard filtering, Windows `A:\..Z:\` drive enumeration (`file_browser.rs:113`), typed path prompt, and overwrite confirmation modal.
- **How they differ:** A integrates with the host OS (bookmarks, network mounts, Wayland/Flatpak portals, OS accessibility) in ~130 lines and stays testable via `Asker`. B renders its own pixel-blitted file list inside a 680x560 rect, handles manual path normalization and overwrite modals, and avoids `rfd` entirely.
- **Pros/cons:** A: native UX, accessibility, minimal code, already classified `keep-for-now` in `REPLACEMENT-PLAN.md` (`R33`). B: zero external dialog dependencies and works in pure framebuffer/offscreen tests, but is 17x more code and feels non-native.
- **Recommended winner and why:** Standardize interactive file picking on A (`rfd` behind the injectable `Asker` abstraction in `host/studio/src/files.rs`) as studios migrate to `host/studio`; keep only the non-UI path validation/normalization logic from `path_requests.rs` for scripted/CLI workflows.
- **Migration effort:** L — tied to the `host/desktop-studio` → `host/studio` UI migration (D01).
- **Risk:** medium — 30+ `desktop-studio` UI tests drive `FileBrowser` and `PathRequestState` directly (`tests/ui/file_browser.rs`, `tests/agent/path_requests.rs`).
- **Crosses slice boundaries:** yes (`rfd` dependency in `host/studio/Cargo.toml`).
- **Replacement-plan overlap:** `R33` (`rfd` 0.18.0, `keep-for-now`, P3).

### D09: Undo/redo history stacks across Studio & `agent-model`
- **Job:** Record reversible document edits with bounded memory/depth, redo clearing on new edits, undo grouping, and dirty/save-point tracking.
- **Implementations:**
  - A: `core/foundation/src/undo.rs` (`History<D>`, `Command<D>`) wrapped by `host/desktop-studio/src/document_undo.rs:167` (`TrackedHistory` with `SavePoint`, capacity `128`, undo groups) — used for EDA, Sim, and Audio patterns.
  - B: `host/desktop-studio/src/document_undo.rs:1171` (`CadUndoTracker` wrapping `parametric_cad::history::CommandHistory`) and `daw_workspace::DawUndoHistory` (integrated alongside `document_undo.rs`).
  - C: `host/desktop-studio/src/reflect_inspector.rs:219-243` (`Inspector::undo`/`redo`) — custom **unbounded** `Vec<Change>` `undo`/`redo` stacks.
  - D: `host/desktop-studio/src/studio_shell/image_doc.rs:1154-1190` (`ImageDocument::undo`/`redo`) — custom bounded `VecDeque<TileRevision>` (cap 64) + `Vec<TileRevision>` redo stack.
  - E: `host/desktop-studio/src/studio_shell/interactive/paint.rs:84,280-303` (`TexturePaintCanvas::undo`/`redo`) — custom **unbounded** `Vec<Vec<[u8; 4]>>` full-canvas clones plus parallel `layer.undo`/`layer.redo` vectors.
  - F: `host/desktop-studio/src/session.rs:167` (`ProceduralTextureGraph::undo` delegating to `nodegraph`) and `timeline::edit::UndoStack` (`host/desktop-studio/src/lib.rs:168`).
  - G: `host/agent-model/src/tx.rs:51-140` (`TxLog`) — custom bounded `Vec<State>` (`remove(0)` on overflow) + named checkpoints.
  - H: `game_editor::session::Session` undo used in `host/studio/src/lib.rs`.
- **How they differ:** Capacity bounding, memory accounting, save-point tracking, and grouping are inconsistent: `reflect_inspector.rs` and `paint.rs` are unbounded (`Vec::push` forever), `tx.rs` uses O(n) `Vec::remove(0)` instead of `VecDeque`, `image_doc.rs` has no `SavePoint` tracking, and `document_undo.rs` has to maintain 3,315 lines of adapter glue across 5 different backends.
- **Pros/cons:** `foundation::undo::History` + `TrackedHistory`'s `SavePoint` design provides uniform capacity bounds, merging, grouping, and exact dirty tracking. Hand-rolled `Vec` stacks lack bounds and save-point semantics.
- **Recommended winner and why:** Promote `TrackedHistory` (bounded `foundation::undo::History` + `SavePoint` + optional byte budget) into `core/foundation/src/undo.rs` and migrate `reflect_inspector.rs`, `image_doc.rs`, `paint.rs`, and `tx.rs` (adding checkpoints as a thin layer) onto it. Keep domain-owned kernels (`parametric_cad`, `nodegraph`, `timeline`) behind thin adapters only where required by kernel invariants.
- **Migration effort:** L — touch `core/foundation/src/undo.rs` plus 6+ host/domain undo stacks.
- **Risk:** medium — undo/redo ordering, dirty-state close prompts, and `tests/project/document_undo.rs` (2,260 lines) have strict behavioral contracts.
- **Crosses slice boundaries:** yes (`core/foundation`, `platform/timeline`, `platform/nodegraph`, `domains/cad/parametric-cad`, `domains/audio/daw`, `domains/game/game-editor`).
- **Replacement-plan overlap:** none.

### D10: JSON serialization, escaping & strict-object validation
- **Job:** Construct, escape, serialize, and strictly parse/validate JSON documents using zero external JSON crates.
- **Implementations:**
  - A: `core/foundation/src/json.rs:53,291,298` (`JsonValue`, `escape_json_string`, `parse_json`, `to_json_compact`, `to_json_pretty`, `to_json_canonical`) — canonical workspace JSON library.
  - B (hand-concatenated JSON strings + duplicate `json_escape` functions):
    - `host/desktop-studio/src/session.rs:1316` (`pub fn json_escape` wrapping `to_json_compact`) used to hand-build JSON via `writeln!`/`format!` in `host/desktop-studio/src/app/package.rs:683-842`, `host/desktop-studio/src/dev_intel_bridge.rs:558-626`, and `host/desktop-studio/src/dev_session.rs:58-66`.
    - `host/desktop-studio/src/dev_diagnostics_bridge.rs:2119-2137` — hand-rolled `fn json_escape` used in `format_sarif_json` (`2167-2230`) and summary JSON (`2292-2390`).
    - Cross-slice: `host/desktop-studio/src/bridge_support.rs:1548` (`escape_json_str`), `host/desktop-studio/src/control_sim_bridge.rs:821` (`json_escape`).
  - C: `host/desktop-studio/src/crash_agent/json_compat.rs:1-183` — private `crash_json!` macro, `IntoJson` trait, `set()`, and `json_string()` duplicating `agent_api::mcp::json_obj` and `foundation::json`.
  - D (8 separate copies of strict-key JSON object extractors):
    - `host/desktop-studio/src/project_docs/eda_board.rs:424` (`require_exact_object`)
    - `host/desktop-studio/src/project_docs/artifact_index.rs:562-595` (`require_exact_object`, `require_str`, `require_u64`)
    - `host/desktop-studio/src/project_docs/audio_daw.rs:702-780` (`require_exact_object`, `require_str`, `require_bool`, `require_f64`, `require_array`)
    - `host/desktop-studio/src/project_docs/dev_workspace.rs:840-885` (`require_str`, `require_bool`, `require_u64`)
    - `host/desktop-studio/src/project_docs/geo_scene.rs:810-865` (`require_exact_object`, `require_bool`)
    - `host/desktop-studio/src/project_docs/sim_analysis.rs:310` (`require_exact_object`)
    - `host/desktop-studio/src/project_docs/cad_part.rs:956` (`require_exact_object`)
    - `host/desktop-studio/src/crash_agent/mod.rs:106-160` (`object`, `take_bool`, `take_f64`, `take_u32`, `take_string`, `finish_params`) and `host/agent-model/src/workflow_catalog.rs:2840` (`req_str`, etc.).
- **How they differ:** Hand-formatted JSON strings risk trailing-comma, NaN/Inf, or key-ordering bugs (e.g., `to_json_canonical` guarantees deterministic sorted keys and rejects non-finite floats, whereas string builders do not). The 8 strict-object parsers have slightly different integer/float coercion and error wording.
- **Pros/cons:** `foundation::json` guarantees RFC 8259 validity, sorted canonical output, and depth/size limits; adding a small `JsonObjectReader` (exact-key check + typed getters) and `json_obj!` helper to `foundation::json` eliminates both hand-escaped JSON strings and 8 copies of `require_exact_object`.
- **Recommended winner and why:** Standardize on `foundation::json::JsonValue` + `to_json_canonical`/`to_json_pretty`, add a shared `ObjectReader` (for `require_exact_keys`, `str`, `u64`, `f64`, `bool`, `array`) in `foundation::json`, and retire `crash_json!`, local `json_escape` functions, and manual JSON string formatting.
- **Migration effort:** M — add `ObjectReader` to `foundation::json`, then refactor `project_docs/*`, `app/package.rs`, `dev_diagnostics_bridge.rs`, `dev_intel_bridge.rs`, `dev_session.rs`, and `crash_agent`.
- **Risk:** low — byte-for-byte output of `dev_diagnostics_bridge` SARIF/summary and `app/package.rs` manifests must be checked against existing golden/hash tests.
- **Crosses slice boundaries:** yes (`core/foundation`, `core/agent-api`, and `host/desktop-studio/src/bridge_support.rs`).
- **Replacement-plan overlap:** `R42`/`R43` (`serde`/`serde_json`, `replace-in-house`, P2/P3, RW2/RW3 — strengthening `foundation::json` directly supports R43).

### D11: Background job execution, thread spawning & phase enums
- **Job:** Run compute and I/O work off the UI thread with bounded concurrency, cancellation, progress reporting, and main-thread result delivery.
- **Implementations:**
  - A: `core/threads/src/lib.rs:1-27` (`threads::Pool::shared`, `threads::Pool::beside`, `threads::spawn_beside`, `threads::Later`, `threads::TaskGraph`) — workspace thread-pool crate; used by `host/studio/src/settings.rs:226` (`threads::spawn_beside`) and `host/studio/src/main.rs:36` (`threads::for_frames`), listed in `host/desktop-studio/Cargo.toml:34` yet bypassed by `desktop-studio`'s own pool.
  - B: `host/desktop-studio/src/background_jobs.rs:573,653` (`BackgroundComputePool`) — custom FIFO job queue spawning a fresh OS thread (`thread::Builder::new().name("bs-bg-job-{id}")`) per slot instead of using `core/threads`.
  - C: Raw `std::thread::spawn` / `thread::Builder` bypassing both pools:
    - `host/desktop-studio/src/debug_panel.rs:401` (`thread::Builder::new().name("studio-rust-debug")` polled via `JoinHandle::is_finished()`)
    - `host/desktop-studio/src/live_script/engineering.rs:521` (raw `thread::spawn` for tessellation)
    - `host/desktop-studio/src/dev_jobs/process.rs:36` (pipe-reader threads — justified for blocking I/O)
    - `host/studio/src/files.rs:71` (`std::thread::spawn` for `rfd`) and `host/studio/src/door.rs:137,295,318` (blocking IPC accept/client threads — justified for blocking I/O, though unnamed in `files.rs`).
  - D (4 overlapping job lifecycle/phase enums + 2 completion mechanisms):
    - `host/desktop-studio/src/background_jobs.rs:49,59` (`BackgroundJobOutcome`, `BackgroundJobPhase`)
    - `host/desktop-studio/src/bridge_jobs.rs:39` (`BridgeJobPhase` — cross-slice)
    - `host/desktop-studio/src/jobs_panel.rs:50,98` (`JobStatus`, `JobPhase`, `JobCancelToken`)
    - `host/desktop-studio/src/dev_jobs.rs:173` (`JobPoll<T>` polling a `Mutex<Option<T>>` slot) vs `host/desktop-studio/src/live_runs.rs:800` (closure completion queue `completions.push(...)` drained every frame) vs `debug_panel.rs:418` (`JoinHandle::is_finished()`).
- **How they differ:** `core/threads` explicitly separates frame-critical compute (`Pool::shared`), background compute (`Pool::beside`), and blocking I/O (`spawn_beside`) with physical-core sizing (`for_frames()`). `BackgroundComputePool` spawns unbounded-over-time OS threads with its own concurrency cap, while `debug_panel.rs` and `live_script/engineering.rs` bypass `BackgroundComputePool` completely (invisible to `jobs_panel` and uncancellable on project switch/close).
- **Pros/cons:** `core/threads` avoids OS thread churn and prevents background compute from starving frame threads; `BackgroundComputePool` provides rich UI job metadata/cancellation/FIFO queueing that `core/threads` lacks.
- **Recommended winner and why:** Keep `core/threads` as the single compute execution backend (running `BackgroundComputePool` compute closures on `threads::Pool::beside`, and using `threads::spawn_beside` for blocking I/O like `files.rs` and `debug_panel.rs`), collapse the 4 overlapping job-phase enums (`BackgroundJobPhase`, `BridgeJobPhase`, `JobStatus`, `JobPhase`) into one shared state machine, and route `debug_panel.rs` / `live_script/engineering.rs` through it.
- **Migration effort:** L — unify job state machine across `background_jobs`, `bridge_jobs`, `jobs_panel`, and `dev_jobs`, and back compute workers with `core/threads`.
- **Risk:** medium — job cancellation timing and F9 phase-accounting tests (`tests/ui/job_phase_accounting.rs`, `tests/project/background_jobs.rs`, `tests/dev/queued_job_cancel.rs`) are timing-sensitive.
- **Crosses slice boundaries:** yes (`core/threads`, `host/desktop-studio/src/bridge_jobs.rs`).
- **Replacement-plan overlap:** `R23` (`num_cpus`) and `R31` (`rayon`) in `core/threads` (RW2, `replace-in-house`, P2).

### D12: Four copy-pasted crash-race CLI binaries vs `crash-race-cli`
- **Job:** Parse CLI arguments, load a car `.bsn` body + track + AI params + input script / `--live` stdin controls, settle multi-car `MultiSim`, step AI pure-pursuit drivers with substep retry, print `obs` lines, and report race winners.
- **Implementations:**
  - A: `host/desktop-studio/src/bin/heat.rs:1-599` (lap race: `Args`, `Geometry`, `Course`, `load_body`, `parse_args`, `print_obs`, `read_live`).
  - B: `host/desktop-studio/src/bin/pass.rs:1-542` (overtake race: near-verbatim copy of `heat.rs`'s `CONTROL_DT`, `SKIN`, `Args`, `Geometry`, `Course`, `load_body`, `parse_args`, `read_live`, setup & stepping loop).
  - C: `host/desktop-studio/src/bin/sprint.rs:1-528` (sprint race: third near-verbatim copy of `heat.rs`/`pass.rs`).
  - D: `host/desktop-studio/src/bin/derby.rs:1-504` (arena demolition derby: duplicates `main`, `Args`, `parse_args`, `load_body`, `read_live`, `script_at`, `car_state`, and stepping loop).
  - E: `host/desktop-studio/src/bin/crash_race_cli.rs:1-36` — thin 36-line dispatcher delegating to `desktop_studio::crash_race_host::{cli_race, cli_ai_race, cli_net_race, cli_net_peer}`.
- **How they differ:** `heat.rs`, `pass.rs`, and `sprint.rs` duplicate ~350–400 lines each of identical `Geometry`, `Course`, `load_body`, `read_live`, `CONTROL_DT`/`SKIN` validation, and `MultiSim` setup; only the starting grid slot formula and win condition differ. Meanwhile `crash_race_cli.rs` already shows the thin-dispatcher pattern calling `desktop_studio::crash_race_host`.
- **Pros/cons:** Separate copy-pasted 500-line binaries mean any physics/contact/CLI bug fix (e.g., substep retry or `--live` parsing) must be applied 4–5 times and silently drifts; a shared library runner in `crash_race_host` eliminates ~1,500 lines of duplicate code.
- **Recommended winner and why:** Extract the shared race harness (`Geometry`, `Course`, `load_body`, `read_live`, common `Args` parsing, and `MultiSim` step loop) into `desktop_studio::crash_race_host`, and either fold `derby`/`heat`/`pass`/`sprint` as subcommands of `crash-race-cli` or reduce each `src/bin/*.rs` to a ~40-line thin wrapper around the shared runner.
- **Migration effort:** M — extract shared structs/functions into `crash_race_host` and shrink the 4 binaries.
- **Risk:** low — each binary has a clear stdin/stdout protocol (`obs` lines and exit codes) easy to keep byte-identical.
- **Crosses slice boundaries:** yes (`host/desktop-studio/src/crash_race_host/` and `domains/game/crash-race`).
- **Replacement-plan overlap:** none.

### D13: IEEE CRC-32 and STORED ZIP writers in `host/agent-model`
- **Job:** Compute IEEE 802.3 CRC-32 checksums and package byte slices into deterministic STORED (uncompressed) ZIP archives.
- **Implementations:**
  - CRC-32:
    - A: `core/foundation/src/hash.rs:6` (`foundation::hash::crc32`) — canonical IEEE 802.3 CRC-32 in `foundation` (already a direct dependency of `host/agent-model/Cargo.toml:18`).
    - B: `host/agent-model/src/threemf.rs:49-73` (`pub fn crc32`) — hand-rolled 256-entry const CRC-32 table and loop (also duplicated cross-slice in `core/reflect/src/crc32.rs`, `core/agent-api/src/asset_gen/provider.rs:894`, and `host/desktop-studio/src/geo_real_import.rs:5148`).
  - STORED ZIP writer:
    - C: `host/agent-model/src/threemf.rs:95-165` (`pub fn zip_store`) — writes classic STORED ZIP local headers (`0x04034b50`), central directory (`0x02014b50`), and EOCD (`0x06054b50`) with fixed DOS timestamp (`1980-01-01`).
    - D: `host/agent-model/src/usd.rs:340-460` (`pub fn usdz_package`) — copies the exact same `DOS_DATE`/`DOS_TIME`/`ZIP_VERSION`, `u16_field`/`u32_field`, local header, central directory, and EOCD serialization from `threemf.rs`, differing only by adding a 64-byte alignment extra field (`PAD_EXTRA_ID = 0x1986`).
- **How they differ:** `threemf::crc32` computes the exact same IEEE 802.3 CRC-32 as `foundation::hash::crc32`. `usd::usdz_package` adds entry-name deduplication and 64-byte alignment padding that `threemf::zip_store` lacks, while duplicating ~90 lines of byte-packed ZIP header emission.
- **Pros/cons:** Delegating CRC-32 to `foundation::hash::crc32` removes redundant checksum code; unifying `zip_store` with an `align: Option<usize>` parameter (or moving it to a small `zip` helper) keeps 3MF and USDZ ZIP framing identical and avoids drift in ZIP64 bounds checks.
- **Recommended winner and why:** Use `foundation::hash::crc32` everywhere, and unify `threemf::zip_store` and `usd::usdz_package` on one shared `zip_store_aligned(entries, align)` helper (keeping `usdz_package`'s root-layer check as a thin wrapper).
- **Migration effort:** S — ~100 LOC refactor inside `host/agent-model/src/{threemf,usd}.rs`.
- **Risk:** low — deterministic ZIP bytes are covered by `host/agent-model/tests/phase4_usd.rs` and `threemf.rs` unit tests.
- **Crosses slice boundaries:** yes (`core/foundation/src/hash.rs`, plus other CRC-32 copies in `core/reflect`, `core/agent-api`, and `desktop-studio/src/geo_real_import.rs`).
- **Replacement-plan overlap:** none.

### D14: Parallel USDA/USDZ exporters (`agent-model` vs `core/scene`)
- **Job:** Export 3D meshes and preview materials to OpenUSD ASCII (`.usda`) layers and 64-byte-aligned `.usdz` packages.
- **Implementations:**
  - A: `host/agent-model/src/usd.rs:1-540` — pure-stdlib deterministic `.usda` and `.usdz` exporter (`session_usda`, `session_usdz`, `usdz_package`, `sanitize_identifier`, `prim_names`) with Z-up millimetres, flat faceVarying normals, LSCM UVs, and `UsdPreviewSurface`.
  - B (cross-slice): `core/scene/src/usd_write.rs:55` (`export_usda`) and `core/scene/src/openusd_bridge.rs:497,506` (`export_usd`, `package_usdz` via the external `openusd` crate).
- **How they differ:** A has zero external dependencies (pure stdlib) and produces byte-deterministic output for `agent-model`'s `MeshPart` assemblies, whereas B operates on `core/scene::Scene` and relies on `openusd` (`usd_utils::create_usdz_package`) for USDZ packaging.
- **Pros/cons:** A is self-contained and aligns with the in-house USD replacement direction, but duplicates identifier sanitization, `.usda` formatting, and `.usdz` packaging in a Layer-3 host crate where other domains cannot reuse it. B serves the rest of Forge via `core/scene`, but still depends on the external `openusd` crate for USDZ.
- **Recommended winner and why:** Keep both short-term while `openusd` is being replaced, then move A's pure-Rust `.usda` / 64-byte-aligned `.usdz` writer down into `core/scene` (Layer 0) so both `agent-model` and `core/scene` share one owned USD writer.
- **Migration effort:** M — generalize `usd.rs` mesh/material input structs in `core/scene` and have `agent-model/src/usd.rs` adapt `ModelSession` into `core/scene`.
- **Risk:** medium — must preserve `agent-model`'s exact deterministic formatting and millimeter/Z-up schema tested in `host/agent-model/tests/phase4_usd.rs`.
- **Crosses slice boundaries:** yes (`core/scene`).
- **Replacement-plan overlap:** `R24` (`openusd`), `R25` (`openusd-schemas`), `N08` (`openusd-native`) — `replace-in-house`, P2/P3, RW2/RW3.

### D15: Project container & document serialization formats + hex codecs
- **Job:** Persist Studio projects and their per-studio documents deterministically with strict fail-closed validation and binary/string encoding.
- **Implementations:**
  - Project containers:
    - A: `host/desktop-studio/src/session.rs:1` (`BSSESSION 6`) — monolithic single-file line-oriented text format with inline Base64-encoded `studio_docs`.
    - B: `host/desktop-studio/src/session/archive.rs:20` (`BSPROJECT 1`) — opt-in content-addressed manifest referencing `assets/<sha256>` blobs and 128 KiB block indexes.
    - C: `host/studio/src/files.rs:106` + `game-editor::session::Session` — folder-based `.bslevel` projects.
  - Per-studio document formats in `host/desktop-studio/src/project_docs/`:
    - D: 7 modules serialize canonical JSON (`foundation::json::to_json_canonical`): `artifact_index.rs:551`, `audio_daw.rs:631`, `cad_part.rs:883`, `dev_workspace.rs:321`, `eda_board.rs:413`, `geo_scene.rs:799`, `sim_analysis.rs:135`.
    - E: 1 module serializes pretty JSON (`to_json_pretty`): `dcc_stage.rs:141`.
    - F: 2 modules serialize bespoke line-oriented ASCII envelopes (`BSIMG 1` in `image_doc.rs:26`; `BSMEDIA 1` in `media_ws.rs:64`) with custom RLE/hex/base64 framing.
  - Duplicated lowercase hex codecs across `project_docs/`:
    - `host/desktop-studio/src/project_docs/audio_daw.rs:882` (`decode_hex`)
    - `host/desktop-studio/src/project_docs/image_doc.rs:709,718` (`encode_hex`, `decode_hex_utf8`)
    - `host/desktop-studio/src/project_docs/media_ws.rs:2080,2093` (`encode_hex_str`, `decode_hex_str`)
    - (Whereas `core/foundation/src/sha256.rs` already exports `bytes_to_hex`, and `project_docs/artifact_index.rs:80`, `dev_diagnostics_bridge.rs:1139`, `agent-model/src/workflow_export.rs:1555`, and `session/archive.rs:84` each re-roll 64-char lowercase SHA-256 hex validation.)
- **How they differ:** `BSSESSION 6` vs `BSPROJECT 1` double the save/load/recovery/portable-export surface (`project_docs/mod.rs:112-135` branches on `separate` for `image_doc` and `audio_daw`). Inside `project_docs/`, JSON vs `BSIMG 1`/`BSMEDIA 1` require completely different parsers, validators, and hex/base64 codecs.
- **Pros/cons:** `BSPROJECT 1` avoids multi-megabyte inline text files and deduplicates assets via SHA-256; canonical JSON (`to_json_canonical`) gives uniform strict parsing and deterministic hashes without bespoke line parsers.
- **Recommended winner and why:** Standardize project-document metadata on `foundation::json::to_json_canonical` (making `dcc_stage` canonical too, and keeping binary pixel/audio payloads as content-addressed `BSPROJECT` blobs rather than hex/base64 inside text envelopes), move a single `hex::{encode, decode, is_sha256_hex}` utility into `core/foundation`, and plan eventual retirement of inline `BSSESSION` once `BSPROJECT` is default.
- **Migration effort:** L for container unification; S for consolidating the 3 hex codecs and 4 `is_sha256_hex` validators into `foundation`.
- **Risk:** high for container/doc format changes (must keep reading existing `.bssession` / `BSIMG 1` / `BSMEDIA 1` files); low for hex/SHA-256 validation consolidation.
- **Crosses slice boundaries:** yes (`core/foundation`, `core/asset-db/src/store.rs:455`, `domains/game/game-editor`).
- **Replacement-plan overlap:** RW2/RW3 (`L1`/`L3` save and cache migration; keep old project files readable).

### D16: Duplicated Studio domain, `PermissionScope`, and `StudioTheme` enums/tables
- **Job:** Identify the 9 Broadsword studios, classify agent/verb permission scopes, and serialize/parse built-in `StudioTheme` names consistently across shell, scripts, settings, and agent manifests.
- **Implementations:**
  - 9-studio enum (3 identical 9-variant enums):
    - A1: `core/agent-api/src/workflow_manifest.rs:41` (`StudioKind`)
    - A2: `host/desktop-studio/src/studio_shell/studios.rs:11` (`StudioId`)
    - A3: `host/agent-model/src/workflow_catalog.rs:93` (`StudioDomain` — explicitly documents "Mirrors `StudioKind` one-to-one with identical canonical wire names", while already importing `StudioKind` on line 19!)
  - `PermissionScope` enum (2 distinct enums with the same name):
    - B1: `core/agent-api/src/capabilities.rs:192` (`ReadOnly | SceneMutate | Compute | Destructive`)
    - B2: `host/desktop-studio/src/verb_registry.rs:115` (`ReadOnly | ViewState | MutateDocument | WriteOutput | External | RunWorkflow`), manually mapped to B1 in `host/desktop-studio/src/agent_studio_tools.rs:94-103` (`required_scope`).
  - `StudioTheme` string tables (2 inconsistent mappings):
    - C1: `host/desktop-studio/src/studio_settings.rs:31-35` (`THEMES`: `"dark_forge"`, `"daylight_cad"`, `"high_contrast"`)
    - C2: `host/desktop-studio/src/studio_shell/script.rs:74-88` (`parse_theme` accepts both `"dark"|"dark_forge"` and `"daylight"|"daylight_cad"`, while `theme_name` outputs `"dark"` and `"daylight"` — disagreeing with `studio_settings.rs`!).
- **How they differ:** `StudioDomain` is a pure 1:1 mirror of `StudioKind` forcing conversion boilerplate. Having two `PermissionScope` types forces aliased imports (`PermissionScope as VerbScope` in `agent_stdio.rs:38`, `agent_studio_tools.rs:28`) and an extra mapping table. `StudioTheme` serializes to `"dark_forge"` in settings vs `"dark"` in script query output.
- **Pros/cons:** Reusing `StudioKind` eliminates a redundant enum; giving `StudioTheme` canonical `as_str()`/`parse()` methods on `StudioTheme` itself guarantees one wire spelling; keeping `VerbEffect` clearly distinguished (renamed from `PermissionScope`) or unifying with `agent_api::PermissionScope` removes name collision.
- **Recommended winner and why:** Delete `StudioDomain` in favor of `agent_api::workflow_manifest::StudioKind` (and consider re-exporting/aliasing `StudioId`), put `as_str`/`from_str` directly on `StudioTheme` in `studio_shell/shell.rs`, and rename `verb_registry::PermissionScope` to `VerbEffect` (since its finer-grained `ViewState`/`MutateDocument`/`WriteOutput`/`RunWorkflow` distinction is genuinely used for path-argument confinement in `agent_stdio.rs:163`).
- **Migration effort:** S — localized type/method cleanup across 5 files.
- **Risk:** low — keep `parse_theme` accepting both short (`dark`/`daylight`) and long (`dark_forge`/`daylight_cad`) spellings for backward compatibility.
- **Crosses slice boundaries:** yes (`core/agent-api`).
- **Replacement-plan overlap:** none.

### D17: Dual paint-canvas representations (`TexturePaintCanvas` vs `ImageDocument`)
- **Job:** Hold editable raster paint pixel data, apply brush/eraser strokes, track undo/redo, and feed texture output to materials and viewports.
- **Implementations:**
  - A: `host/desktop-studio/src/studio_shell/interactive/paint.rs:63-310` (`TexturePaintCanvas`) — legacy fixed 64x64 flat `Vec<[u8; 4]>` sRGB buffer with custom circle dab rasterizer, unbounded `Vec` undo/redo, and a single optional `PaintLayer` mask.
  - B: `host/desktop-studio/src/studio_shell/image_doc.rs:1-2849` (`ImageDocument`) — full multi-layer tiled linear RGBA32F document backed by `raster` + `texture-author` with dirty tiles, masks, blend modes, stylus tilt/stabilizer, bounded `VecDeque` undo, and PBR baking, PLUS a compatibility synchronization layer keeping `TexturePaintCanvas` in sync.
- **How they differ:** `TexturePaintCanvas` is fixed 64x64 sRGB with unbounded undo and no blend modes/tiles; `ImageDocument` is arbitrary size (up to 4096x4096) linear RGBA32F tiled with bounded undo and PBR layers. Maintaining both forces dual-write sync hooks (`pending_brush_sync`, `sync_to_paint_canvas`) and two separate persistence paths (base session hero texture vs `project_docs/image_doc.rs`).
- **Pros/cons:** B is the real production raster engine (`domains/image/raster`); A is a legacy 64x64 prototype retained only for backward compatibility with early Habit/DCC hero-texture tests.
- **Recommended winner and why:** Standardize on `ImageDocument` (`studio_shell/image_doc.rs`) and generate the 64x64 hero texture / preview on demand from `ImageDocument` rather than maintaining a second mutable paint canvas with its own brush engine and unbounded undo stack.
- **Migration effort:** M — route remaining `TexturePaintCanvas` stroke/query callers through `ImageDocument` and read legacy 64x64 session textures into a single-layer `ImageDocument`.
- **Risk:** medium — legacy `BSSESSION` hero-texture roundtrip tests and Habit level material pinning depend on exact 64x64 RGBA8 digests.
- **Crosses slice boundaries:** no (both live in `host/desktop-studio/src/studio_shell/`).
- **Replacement-plan overlap:** none.

### D18: Divergent OS audio playback backends in `StudioAudioOut` (WinMM vs SDL3)
- **Job:** Open a low-latency PCM16 audio output stream, submit frames, track playback progress and ring underflows, and detect device loss.
- **Implementations:**
  - A: `host/desktop-studio/src/studio_audio.rs:110-243` (`#[cfg(target_os = "linux")]`) — wraps `audio_device::backend::Playback` (SDL3 audio backend), validates sample rate/channels, exposes exact `PlaybackPosition::Callback(frames)` and `ring_underflows: Some(n)`, and supports `finish(timeout)` with `PlaybackEvidence`.
  - B: `host/desktop-studio/src/studio_audio.rs:245-324` (`#[cfg(not(target_os = "linux"))]`) — wraps `live_link::WinmmAudioOut` with a 4-slot wall-clock estimator (`QueueClock`, `studio_audio.rs:63-106`), silently ignores `ring_capacity_frames`, reports `PlaybackPosition::Estimated(...)`, always returns `ring_underflows: None`, and lacks `finish()`. Note also `playback_config` on Linux (`studio_audio.rs:146`) passes hardcoded `backend: "wasapi-exclusive"` to `AudioDeviceConfig`.
- **How they differ:** Completely different OS APIs, telemetry accuracy, buffer-sizing semantics, and error behavior between Linux and Windows — even though `desktop-studio` already stages and packages SDL3 (`PACKAGED_SDL3`) on Windows as well.
- **Pros/cons:** A (`audio_device::backend::Playback` via SDL3) gives uniform cross-platform behavior, real callback counters, and underflow detection; B keeps legacy WinMM code and a synthetic clock estimator alive solely for Windows.
- **Recommended winner and why:** Standardize on `audio_device::backend::Playback` (SDL3) on both Linux and Windows, removing `QueueClock` and the WinMM branch in `studio_audio.rs` once Windows SDL3 audio parity is verified under `N10` / `M1`.
- **Migration effort:** M — enable `audio_device::backend::Playback` on Windows in `studio_audio.rs` and verify Windows audio tests.
- **Risk:** medium — audio device enumeration and latency on Windows hosts must be verified on real hardware/CI.
- **Crosses slice boundaries:** yes (`platform/audio-device`, `core/live-link`).
- **Replacement-plan overlap:** `N10` (`sdl3` 3.4.22, `keep-for-now`, P2 — "Linux SDL windows and devices, staged Windows audio and gamepad boundary").

### D19: Fragmented error-handling styles (`String` vs 21 bespoke error types)
- **Job:** Represent and propagate operational, validation, I/O, and policy errors across host crates and modules.
- **Implementations:**
  - A (stringly-typed `Result<T, String>` / `Box<dyn Error>`): used pervasively in `host/studio/src/*`, `host/desktop-studio/src/{app,session,project_docs,project_lifecycle,background_*,dev_jobs,live_runs,path_requests,file_browser,studio_settings,studio_audio}.rs`, plus `Box<dyn std::error::Error>` in `host/desktop-studio/src/orchard.rs:10`.
  - B (21 separate structured error types): `host/agent-model/src/error.rs:59` (`ModelError` + `ErrorCode`), `mcp.rs:215` (`ToolError`), `workflow_catalog.rs:190` (`CatalogError`), `workflow_export.rs:94` (`WorkflowReportError`), `workflow_mcp.rs:63` (`WorkflowInspectError`), `host/desktop-studio/src/agent_studio_tools.rs:171` (`StudioError`), `crash_agent/mod.rs:49` (`AgentError`), `dev_diagnostics_bridge.rs:391` (`DevDiagnosticsError`), `graph_kinds_host.rs:138` (`GraphKindsError`), `model_agent.rs:77` (`ModelAgentError`), `reflect_inspector.rs:24` (`InspectorError`), `studio_shell/image_doc.rs:66` (`ImageDocError`), `studio_shell/script.rs:14` (`ScriptError`), `studio_shell/shell.rs:43` (`KeymapError`), plus 6 separate `live_adapters/*Error` enums (`cad_solid.rs:59`, `eda_thermal.rs:175`, `geo_terrain.rs:65`, `level_bundle.rs:54`, `pbr_layers.rs:23`, `sim_case.rs:90`).
- **How they differ:** Structured errors in `live_adapters/*`, `dev_diagnostics_bridge`, and `studio_shell` are routinely flattened via `.map_err(|e| e.to_string())` when entering `app/`, `live_script`, or `project_docs`, forcing callers and tests to match error prose strings (e.g., `err.contains("cancelled")`, `err.contains("OCCT")`, `err.starts_with("cannot read stdin")` in `crash_agent/rpc.rs:96`). Conversely, `orchard.rs` uses `Box<dyn Error>` unlike every sibling module.
- **Pros/cons:** `Result<_, String>` is terse for leaf UI status messages (`mode_status`), but makes programmatic error classification (cancellation vs staleness vs I/O vs missing SDK) brittle. Structured enums with a shared error-kind/code convention enable exact matching and clean JSON-RPC error mapping.
- **Recommended winner and why:** Standardize on structured enums for reusable library/protocol/adapter boundaries (with a small common `Io`/`Cancelled`/`InvalidInput`/`Unavailable` shape, and replacing `orchard::Result`'s `Box<dyn Error>`), reserving `String` only for top-level UI status formatting where no programmatic branching happens.
- **Migration effort:** M — incremental; start with `live_runs`/`live_script` cancellation & staleness classification and `crash_agent/rpc.rs:96` (which currently branches on `err.starts_with("cannot read stdin")`).
- **Risk:** low — mostly internal host signatures; keep `Display` output unchanged for UI messages.
- **Crosses slice boundaries:** yes (`core/agent-api::AgentError`, `host/desktop-studio/src/bridge_support::BridgeSupportError`).
- **Replacement-plan overlap:** none.

### D20: Multiple directory/file staging & transactional rollback engines
- **Job:** Stage multi-file outputs in a private sibling directory, track directory/file identities (`FileId`) against concurrent replacement/symlinks, commit outputs atomically (or with backup/restore rollback on partial failure), and clean up only owned entries on drop or error.
- **Implementations:**
  - A: `host/desktop-studio/src/app/package/staging.rs:14` (`PackageStage`) + `host/desktop-studio/src/background_actions.rs` (`StagedFiles`, `StagingDir`) — pinned `FolderRevision`, `FileStamp` backups, owned-only `Drop` cleanup.
  - B: `host/desktop-studio/src/live_script/staging.rs:12-200` (`Staging`, `Directory` with Unix `_pin: Arc<File>`, `BridgeTarget`) — separate inode-pinned directory & file ownership tracker with backup/undo rollback (`live_script.rs:663`).
  - C: `host/desktop-studio/src/dev_diagnostics_bridge.rs:1815-1900` — inline multi-file staging + `TrackedFile` + backup/rollback loop.
  - D: `host/desktop-studio/src/live_adapters/cad_solid.rs:1114-1180` (`write_files`, `commit`, `backup_path`) — separate directory staging + `.previous` backup/restore transaction.
  - E: `host/agent-model/src/asset_gen_tools.rs:1042-1530` (`Directory`, `capture`, `prepare`, `finish`) — fifth staged multi-file set commit/rollback engine.
  - F (cross-slice): `host/desktop-studio/src/bridge_support.rs:706` (transactional multi-file publish/undo).
- **How they differ:** All six solve the exact same TOCTOU-hardened multi-file commit problem on Linux and Windows, with slightly different subtleties: `live_script/staging.rs:15` pins Unix directory FDs with `Arc<File>` to prevent inode reuse, `app/package/staging.rs` tracks `FileStamp` creation times on Windows, while `cad_solid.rs:1114` omits `FileId` checks and `remove_dir_all`s its staging directory.
- **Pros/cons:** Six complex filesystem transaction engines (~1,500 LOC combined) are very hard to audit and keep free of Windows/Unix edge-case regressions. Consolidating them into one hardened `StagedCommit` transaction primitive gives every bridge and exporter the strongest guarantees (`FileId` + Unix FD pin + Windows creation-time/share-mode safety + backup/restore).
- **Recommended winner and why:** Build one reusable `StagedCommit` module (combining `live_script/staging.rs`'s FD pinning and `app/package/staging.rs`'s owned-only cleanup) in `core/foundation` (or `desktop-studio::session` if host-only, though `host/agent-model` also needs it), and migrate A–F onto it.
- **Migration effort:** M — extract and unify after D03 (`write_atomic`) and D06 (`is_link`).
- **Risk:** medium — heavily tested against adversarial symlink/TOCTOU/permission-failure scenarios (`tests/project/package_transaction.rs`, `tests/live/live_staging_identity.rs`, `host/agent-model/tests/generated_set_commit.rs`).
- **Crosses slice boundaries:** yes (`host/desktop-studio/src/bridge_support.rs`, `core/foundation`).
- **Replacement-plan overlap:** none.

### D21: Duplicated test & benchmark harnesses (79 temp guards, MCP clients, RSS FFI, PNGs)
- **Job:** Provide RAII scratch/temp directories, spawned-process MCP stdio test clients, process RSS & allocation counters, and PNG encode/decode verification in tests and examples.
- **Implementations:**
  - Temp directory RAII guards:
    - A1: `host/desktop-studio/tests/scratch/mod.rs:8` (`scratch::create_dir`) exists as a shared helper, yet **79 distinct test files** across `host/desktop-studio/tests/{agent,agent_protocol,dev,live,project,ui}/`, `host/agent-model/tests/`, and `host/studio/tests/` each define their own `struct Scratch` / `TempDir` / `TempDirGuard` / `TempTestDir` / `ScratchDir` / `TempOutDir` / `Folder` / `Site` / `Root` / `Dir` / `WorkDir` + `impl Drop` (e.g., `tests/agent/path_requests.rs:30`, `tests/project/document_undo.rs:34`, `tests/live/live_eda_thermal.rs:31`, `tests/ui/bridge_jobs.rs:29`, `host/studio/tests/{again,agents,studio,window}.rs`).
  - Spawned MCP stdio test clients:
    - B1: `host/desktop-studio/tests/agent_protocol/client.rs:104` (`pub struct AgentSessionClient` — spawns stdout/stderr drainer threads, enforces `MAX_LINE_BYTES`, kills child on `Drop`).
    - B2: `host/desktop-studio/tests/agent/agent_journey_e2e.rs:144` (`struct AgentSessionClient` — copy without stderr drainer thread or `Drop` child cleanup, risking pipe deadlock or leaked child processes on panic).
    - B3: `host/agent-model/tests/common/mod.rs:76` (`pub struct Client` — third spawned stdio MCP client).
  - Process RSS & allocation counters:
    - C1: Identical `unsafe` Win32 `ProcessMemoryCounters` + `K32GetProcessMemoryInfo` FFI duplicated in `host/desktop-studio/tests/desktop_studio.rs:2186-2209` and `host/desktop-studio/tests/live/live_viewport.rs:273-295`, while `host/studio/examples/ui_yardstick/memory.rs:48` reads Linux-only `/proc/self/status`.
    - C2: Identical `struct Counted` `#[global_allocator]` + `CALLS`/`BYTES` thread-locals copy-pasted verbatim between `host/studio/examples/editor_cost.rs:33-70` and `host/studio/examples/ui_yardstick/memory.rs:6-41`.
  - PNG encode/decode in tests & examples:
    - D1: `mediaio::png::{decode_png_raw, decode_png, encode_png_raw, export_rgba_png_bytes}` — used across `agent-model/src/preview.rs:245`, `desktop-studio/src/providers/rendering.rs:21`, and most `desktop-studio/tests/*`.
    - D2: `vector2d::png::decode_png` — used in `host/desktop-studio/tests/project/package_privacy.rs:510`.
    - D3: Direct external `png::Encoder` / `png::Decoder` in `host/studio/examples/ui_yardstick/pictures.rs:133,147` (requiring `png` in `host/studio/Cargo.toml:56`), right next to `studio_ui`'s `shown.encode_png()` on line `223` of the same file.
- **How they differ:** Duplicated test harnesses cause real reliability discrepancies (`agent_journey_e2e.rs`'s `AgentSessionClient` lacks concurrent stderr draining and `Drop` kill), duplicate `unsafe` Win32 FFI blocks, and keep extra crate dependencies (`png` in `host/studio/Cargo.toml`) alive.
- **Pros/cons:** Consolidating onto `scratch::TempDir` (RAII wrapper around `tests/scratch/mod.rs`), `agent_protocol::client::AgentSessionClient`, one cross-platform RSS helper, and `mediaio::png` cuts ~2,000+ lines of test boilerplate and eliminates `unsafe` FFI duplication.
- **Recommended winner and why:** Standardize on a shared RAII `TempDir` helper (extending `tests/scratch/mod.rs`), reuse `tests/agent_protocol/client.rs::AgentSessionClient` in `agent_journey_e2e.rs`, move `process_rss_mib()` into `core/profiler` or `core/foundation`, share `Counted` across `host/studio` examples, and replace `vector2d::png` / direct `png` crate calls with `mediaio::png` (or `studio_ui`'s owned PNG path).
- **Migration effort:** M — straightforward mechanical cleanup across test files.
- **Risk:** low — test-only and example-only code.
- **Crosses slice boundaries:** yes (`core/profiler`, `platform/mediaio`, `platform/vector2d`, `platform/ui`).
- **Replacement-plan overlap:** `R27` (`png` 0.17.16, `replace-in-house`, P2, RW2 — `host/studio` dev-dependency listed directly in `R27`).

---

## Comments
Counts: C1 hack-normalizing: 1; C2 ignored/skipped tests without issue link: 7; C3 stale/misleading: 10.
TODO/FIXME/HACK/XXX markers: 0 real work-item markers exist in the audited slice (8 raw keyword hits appear only inside `dev_diagnostics_bridge.rs`'s `style/todo-marker` linter documentation/unit test and integration-test fixture strings; 0 carry an issue link).

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C1 | `host/agent-model/src/contacts.rs:440` | `// The solver only needs a placeholder shape; the interference check uses shapes.` | Normalizes feeding a synthetic bounding-box placeholder into the `assemblies-drawings` solver instead of real solid geometry, inviting future shortcuts when extending assembly checks. | rewrite (document the exact contract/invariant that `Assembly` only tracks `PartId`/poses here while OCCT performs exact interference) |
| 2 | C2 | `host/agent-model/tests/phase2_ops.rs:149-153` | `// OCCT: the boss junction fillet re-resolves after a dimension edit.` (followed by `if !occt::available() { eprintln!(...); return; }`) | Silently passes the test when OCCT is absent without failing or linking a tracking issue/gate, unlike tests that assert absent-OCCT refusal. | add issue link (or fail/gate explicitly via feature/CI matrix instead of silent early `return`) |
| 3 | C2 | `host/agent-model/tests/phase2_ops.rs:354-357` | `if !occt::available() { eprintln!("OCCT unavailable: {:?}", occt::status()); return; }` (in `occt_mirror_replays_fillets`) | Entire test silently returns pass when OCCT is unavailable with no issue link or assertion. | add issue link (or gate explicitly / require OCCT in OCCT shard) |
| 4 | C2 | `host/agent-model/tests/selectors.rs:304-310` | `if !occt::available() { eprintln!("OCCT bridge unavailable; analytic checks skipped: {:?}", occt::status()); return; }` | Explicitly logs "analytic checks skipped" and returns pass without an issue link or tracking gate. | add issue link (or gate explicitly in OCCT test shard) |
| 5 | C2 | `host/desktop-studio/tests/linux_studio_window.rs:4-5` | `//! Skips ONLY when neither WAYLAND_DISPLAY nor DISPLAY is available (e.g. headless CI), with an explicit skip message.` (lines 11, 31-35 print `SKIP ...` and return `Ok(())`) | Headless runs silently report pass on a display test with no issue/CI-tracking reference explaining where the display lane actually runs. | add issue link / CI lane reference |
| 6 | C2 | `host/desktop-studio/tests/project/outside_repo_import_e2e.rs:603-609` | `/// ... Skips without a display, like linux_studio_window.` (`println!("SKIP ...: no display"); return;`) | Silently skips the real-window per-user settings test on headless Linux without an issue link or CI-lane reference. | add issue link / CI lane reference |
| 7 | C2 | `host/desktop-studio/tests/agent/path_requests.rs:692-697` | `// If running as root (uid 0), Unix ignores directory mode bits; verify our probe first.` (`if fs::write(&probe, b"").is_ok() { ... return; }`) | Early-return skip when permissions are not enforced with no issue link or skip counter; could mask a broken sandbox/container CI config. | add issue link (or print explicit warning/require non-root CI runner) |
| 8 | C2 | `host/desktop-studio/tests/project/bridge_support_publish.rs:801` | `// Running as root or under a filesystem that ignores mode 0555.` (and un-commented early `return;` at `1077-1079`) | Silently passes two permission/rollback tests when `chmod 0555` is ignored, with no issue link. | add issue link |
| 9 | C3 | `host/desktop-studio/src/verb_registry.rs:8` | `// lib.rs declares this module but does not call it yet; remove once it does.` (above `#![allow(dead_code)]`) | Completely stale: `verb_registry` is actively called by `app/script_dispatch.rs`, `command_palette.rs`, `agent_studio_tools.rs`, and `agent_stdio.rs`, yet `#![allow(dead_code)]` still silences dead-code warnings across the entire 2,042-line file. | delete (remove both the comment and `#![allow(dead_code)]`) |
| 10 | C3 | `host/desktop-studio/src/lib.rs:403` | `// Empty state for the Wave 15-17 modules, so their tracks need no edits here.` (above 11 `#[allow(dead_code)]` fields lines 404–425) | Stale scaffolding comment: all 11 modules (`live_runs`, `document_undo`, `studio_settings`, `cad_authoring`, `daw_io`, `media_import`, `image_import`, `eda_authoring`, `background_actions`, `file_browser`, `msh_study`) are now fully populated and actively used. | delete (remove comment and obsolete `#[allow(dead_code)]` attributes) |
| 11 | C3 | `host/desktop-studio/tests/project/outside_repo_import_e2e.rs:529-530` | `/// Fails on this base: the project file has no section for an imported mesh, so a saved and reopened project shows the terrain again, without any warning.` | Stale red-phase TDD comment: `IMPORTED_MESH_DOC` is now implemented and persisted (`project_lifecycle.rs:23`), so claiming this passing test "Fails on this base" is directly misleading. | rewrite (describe what `an_imported_mesh_survives_a_restart` verifies) |
| 12 | C3 | `host/desktop-studio/src/lib.rs:1` | `//! Broadsword Studio desktop application host (groups/shell/desktop-studio).` | Stale pre-reorganization path `groups/shell/desktop-studio` (now `host/desktop-studio`). | rewrite |
| 13 | C3 | `host/desktop-studio/src/lib.rs:724` | `/// Evaluates ProceduralTextureGraph (groups/shell/nodegraph), fills TexturePaintCanvas,` | Stale pre-reorganization path `groups/shell/nodegraph` (now `platform/nodegraph`). | rewrite |
| 14 | C3 | `host/desktop-studio/src/lib.rs:803` | `/// Evaluates groups/shell/timeline AnimationDriver, AudioDriver, and VideoDriver at the current playhead.` | Stale pre-reorganization path `groups/shell/timeline` (now `platform/timeline`). | rewrite |
| 15 | C3 | `host/desktop-studio/src/modes_ui/media.rs:320` | `// Multi-track live timeline (groups/shell/timeline: Anim + Audio + Video)` | Stale pre-reorganization path `groups/shell/timeline` (now `platform/timeline`). | rewrite |
| 16 | C3 | `host/desktop-studio/src/crash_agent/mod.rs:5` | `//! crash-sim agent is JSON-RPC 2.0, one object per line. ... The text contract is docs/AGENT.md.` | Stale binary name (`crash-sim agent`, now `crash-race-cli agent`) and broken doc reference (`docs/AGENT.md` does not exist in Forge or Broadsword). | rewrite |
| 17 | C3 | `host/desktop-studio/src/crash_agent/rpc.rs:8-11` | `crash-sim agent [--mcp] ... docs/AGENT.md` (inside `pub const USAGE`) | Same stale `crash-sim` CLI name and non-existent `docs/AGENT.md` reference shown to users in `--help`. | rewrite |
| 18 | C3 | `host/studio/src/agents.rs:149` | `/// What play takes. docs/WORLD.md has all of it.` | References `docs/WORLD.md`, which does not exist anywhere in the Forge or Broadsword repositories. | rewrite (link actual doc path or delete broken reference) |

### Suspicious-looking comments that should be KEPT
1. **`host/desktop-studio/tests/project/outside_repo_import_e2e.rs:502-504`** — `/// Not a test on its own: the body of one launched process. See [launch].` + `#[ignore = "run by the journeys in this file, in their own folder"]`: Looks like a C2 ignored test without an issue link, but `launch()` at line `132` actively executes it as a child test binary via `--exact ... --ignored --nocapture` so each journey runs in an isolated process and working directory. Keep as-is.
2. **`host/desktop-studio/tests/ui/studio_smoke_matrix.rs:896-897`** — `// Every IW1-B document must survive save and reopen. A skipped OCCT part means the native OCCT bridge is missing, which leaves CAD unverified.`: Contains the word "skipped", but actually explains why a skipped OCCT part MUST fail the assertion below it — enforcing the no-fake-pass rule. Keep as-is.
3. **`host/desktop-studio/src/live_viewport.rs:1331`** — `// rt_scene.bvh_dirty stays false so ensure_bvh_built is skipped!`: Contains "skipped!", but documents a deliberate performance invariant (material/lighting-only updates must avoid rebuilding the BVH). Keep as-is.

---

## Notes
- **Cross-slice areas for sibling audits to check:**
  - `host/desktop-studio/src/bridge_support.rs` and the ~14 domain `*_bridge.rs` files outside `s09-host-shell` contain additional copies of Windows reserved-name checks (D05), atomic writes (D03), `json_escape` (D10), and CRC-32 (`geo_real_import.rs:5148`, D13).
  - `core/foundation` is the natural consolidation home for `write_atomic` (D03), `is_windows_reserved_name` (D05), `is_link` (D06), `ObjectReader` in `foundation::json` (D10), `hex` utilities (D15), and `TrackedHistory` in `foundation::undo` (D09).
  - `core/agent-api` already has `mcp_server::Server<T>` (D02) and `StudioKind` (D16), plus a duplicate Base64 codec in `core/agent-api/src/asset_gen/adapters/http.rs` (D04) and a duplicate CRC-32 in `core/agent-api/src/asset_gen/provider.rs:894` (D13) — relevant to the core-layer slice.
- **Unchecked areas:** Per read-only rules, no `cargo` build/test/clippy runs were executed, and `host/desktop-studio/src/` modules outside the listed `s09-host-shell` manifest (domain bridges, `viewport.rs`, `daw_workspace`, `asset_gen/`, `crash_race_host/`) were only sampled where directly referenced by `s09-host-shell`.
