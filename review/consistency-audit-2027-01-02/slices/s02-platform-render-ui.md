# Slice s02-platform-render-ui: Forge platform: GPU, UI, text, animation, graphs
Audited commit: forge b72d6b27 / broadsword main.
Scope: 16 Forge platform crates (`gpu`, `color`, `text`, `ui`/`studio-ui`, `window-input`, `editor-shell`, `animation-core`, `materials`, `nodegraph`, `timeline`, `sequence`, `words`, `vector2d`, `viewport-tools`, `picture-blocks`, `clip-pack`), ~565 Rust source files (~258k LOC) plus shaders, C/C++ bridges, and helper scripts.
A dominant structural driver across this slice is the coexistence of two parallel host/tooling stacks (`host/desktop-studio` using `editor-shell`, `timeline`, `nodegraph`, `vector2d`, `DesktopWindow` vs. `host/studio` + `domains/game/*-screen` using `studio-ui`/`egui`, `sequence`, `materials`, `viewport-tools`, `UiWindow`), alongside several crates that reimplement `core/foundation` or `platform/color` primitives locally.
Number of duplications found: 25.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | Native Win32 & Linux SDL3 windowing / event loops | 6 (4 Win32, 2 Linux) | Consolidate to `window-input` (`UiWindow` + shared low-level Win32/SDL3 core) | L | high | yes (`host/*`, `domains/*`) | high |
| D02 | Dock tree & workspace layout persistence | 2 | Keep `studio-ui` (`egui_tiles`) short-term; unify on one layout schema (`editor-shell` model only if leaving `egui` in RW3) | L | high | yes (`host/studio`, `host/desktop-studio`, `domains/game/*`) | high |
| D03 | UI theme & color palette definitions | 2 | `platform/ui/src/theme.rs` (typed palette + contrast guarantees) | M | med | yes (`host/studio`, `host/desktop-studio`) | med |
| D04 | Keyboard shortcuts / hotkeys & command bindings | 2 | `platform/editor-shell/src/hotkey.rs` chord model + `platform/ui/src/commands.rs` command registry | M | med | yes (`host/*`, `core/reflect`) | med |
| D05 | Fuzzy subsequence matching (command palette / search) | 2 | `platform/editor-shell/src/fuzzy.rs` (extended with multi-word support from `studio-ui`) | S | low | no | med |
| D06 | 3D viewport orbit camera & transform gizmo | 2 | `platform/viewport-tools` | M | med | yes (`host/desktop-studio`, `host/studio`) | high |
| D07 | Undo / redo command history | 5 | `core/foundation/src/undo.rs` (plus `ui::edit::UndoRecorder` as gesture-coalescing front-end) | M | med | yes (`core/foundation`, `host/*`) | high |
| D08 | Dynamic library loader (`dlopen`/`LoadLibraryExW`) & plugin ABI | 2 loaders, 2 ABIs | `core/foundation/src/dynlib.rs` for loading; pick one plugin ABI (`editor-shell` out-of-process vs `foundation::plugin`) | M | med | yes (`core/foundation`, `host/desktop-studio`) | high |
| D09 | Scalar keyframe curves & interpolation | 4 | Unify evaluation core (prefer `animation-core`/`sequence` model with explicit tangent/handle conversion) | L | high | yes (`domains/media/*`, `domains/audio/daw`, `domains/game/*`) | high |
| D10 | Easing functions & CSS cubic-bezier timing | 4 | `platform/animation-core/src/easing.rs` | S | low | yes (`domains/game/*`) | med |
| D11 | Timeline vs Sequence track/clip/playback engines | 2 | Keep distinct facades or layer `sequence` playback over shared curve/clip primitives | L | high | yes (`host/*`, `domains/media/*`, `domains/game/*`, `domains/audio/daw`) | high |
| D12 | Bezier arc-length Gauss-Legendre quadrature & lookup tables | 2 | Share a single generic `ArcLengthTable` (based on `vector2d`'s trait + `animation-core`'s critical-point splitting) | M | low | no | med |
| D13 | Quaternions, 3D vector math & transforms bypassing `foundation` | 6 (3 quats in `animation-core`, 3 vec3 sets in `gpu`) | `core/foundation` (`DQuat`, `DMat4`, `DTransform`, `Vec3`) | M | med | yes (`core/foundation`) | high |
| D14 | sRGB/linear transfer, WCAG contrast, HSV, hex & Kelvin color math | 10+ | `platform/color` (expose lightweight CPU/const helpers without native OCIO overhead) | M | low | yes (`domains/render/*`, `domains/media/*`, `domains/image/*`) | high |
| D15 | IEEE-754 half-float (`f32` -> `f16`) encoding | 4 | `core/foundation/src/f16.rs::f32_to_f16` (keep `picture-blocks/light.rs` BC6H helper specialized) | S | low | yes (`core/foundation`) | med |
| D16 | PNG encoding/decoding & PPM P6 writers | 3 PNG paths, 3 PPM writers | `platform/mediaio::png` for PNG; one `write_ppm_p6` helper in `gpu::reference` or `mediaio` | S | low | yes (`platform/mediaio`, `domains/*`, `host/*`, `core/agent-api`) | high |
| D17 | CPU RGBA image buffers & max-channel pixel diff helpers | 6 buffers, 3 diff fns | Standardize RGBA buffer/diff on `mediaio` or `foundation` image view; keep specialized formats only where required | M | med | yes (`platform/mediaio`, `domains/*`) | med |
| D18 | 2D sRGB-aware mipmap downsampling | 3 | `platform/picture-blocks/src/pack.rs` (`halved_on` LUT/SIMD/parallel), with normal-variance hook for `gpu::scene::texture` | S | low | no | med |
| D19 | Node-graph data models, DAG validation & cycle detection | 3 | Keep domain-specific schemas (`materials` WGSL vs `animation-core` state machines), share generic DAG/cycle/topo utilities | M | med | yes (`domains/sim/block-sim`, `domains/media/compositor`, `domains/game/*`) | med |
| D20 | Persistence & serialization formats (JSON, `json_form`, `serde_json`, custom text) | 4 | `foundation::json` + `foundation::json_form` for Forge-owned files; phase out `serde_json` & bespoke `schema=1` parsers | L | high | yes (`core/foundation`, `host/*`, `domains/*`) | high |
| D21 | Atomic file write (write-temp + rename) | 3 in slice (+2 in `core`) | Promote one `atomic_write_file` helper into `core/foundation` (PID+counter + `OsString` path + optional `sync_all`) | S | low | yes (`core/foundation`, `core/asset-db`, `core/live-link`) | high |
| D22 | FNV-1a 64-bit hashing, Base64 decoding & deterministic PRNGs | 6 FNV copies, 2 Base64, 8+ PRNGs | `core/foundation::{hash, base64_codec, rng}` | S | low | yes (`core/foundation`) | med |
| D23 | System locale / preferred UI language detection | 2 | `platform/window-input/src/locale.rs::languages` | S | low | no | high |
| D24 | GPU texture readback & `COPY_BYTES_PER_ROW_ALIGNMENT` boilerplate | 6 | `platform/gpu/src/presenter.rs::FrameReadback` promoted to public `gpu` helper | S | low | yes (`domains/render/*`, `domains/image/*`) | med |
| D25 | C-ABI handle tables, error-code polarity & Rust error styles | 5 C-ABIs, 2 Rust error styles | Generation-tagged handle table + negative error codes for C-ABI; typed `enum *Error` implementing `std::error::Error` for Rust | M | med | yes (`core/*`, `domains/*`) | med |

## Findings

### D01: Native Win32 & Linux SDL3 windowing / event loops
- **Job:** Creating native OS windows, registering window classes/callbacks, pumping OS messages/events (keyboard, mouse, pen, IME, clipboard, close/resize), and presenting software framebuffers or exposing raw handles to `wgpu`.
- **Implementations:**
  - A: `platform/window-input/src/win32.rs:312` (`WindowHost`) & `platform/window-input/src/host.rs:74` — Multi-window Win32 host with raw `RegisterClassExW`/`CreateWindowExW`/`DefWindowProcW` (`win32.rs:124-141, 309-405`) and isolated per-window `InputEvent` queues.
  - B: `platform/window-input/src/desktop.rs:692` (`DesktopWindow` Win32 backend, `RegisterClassExW`/`CreateWindowExW`/`DefWindowProcW` at `desktop.rs:248-263, 685, 738-783`) — Desktop window + `StretchDIBits` blitter + pen/gamepad used by `render`, `game-runtime`, and `desktop-studio`.
  - C: `platform/window-input/src/win32_ui.rs:1275` (`UiWindow` Win32 backend, `RegisterClassExW`/`CreateWindowExW`/`DefWindowProcW` at `win32_ui.rs:121-137, 981, 1314-1338`) — UI window with IME composition, clipboard image/text, cursor icons, and `Waker`, used by `studio-ui` / `host/studio`.
  - D: `platform/editor-shell/src/win32.rs:303` (`ShellWindow`, `RegisterClassExW`/`CreateWindowExW`/`DefWindowProcW` at `win32.rs:136-152, 300-362`) — Hand-declared Win32 window + `StretchDIBits` present for `shell_live` (zero dependencies).
  - E: `platform/window-input/src/linux/window.rs:356` (`LinuxDesktopWindow`) vs `platform/window-input/src/linux/ui_window.rs:558` (`UiWindow`) — Two parallel Linux SDL3 window/event-loop implementations inside `window-input` (sharing only `blit_window_surface`, `native_window_handle`, and `pump_sdl` while duplicating SDL event decoding, key/mouse/pen state, and window flags).
  - F (test-only): `platform/gpu/tests/gpu.rs:706-754` — Inline Win32 `RegisterClassExW`/`CreateWindowExW` helper in a GPU integration test.
- **How they differ:** Four separate Win32 FFI binding blocks redefine `WndClassExW`, `to_wide`, `RegisterClassExW`, `CreateWindowExW`, and `DefWindowProcW` with slightly different event types (`InputEvent` vs `DesktopEvent` vs `PanelInputMsg`), DPI/IME/clipboard support (only C and Linux `UiWindow` handle IME and clipboard), and gamepad support (only B and Linux `DesktopWindow` handle gamepads).
- **Pros/cons:** A: minimal multi-window event queue, lacks IME/clipboard/gamepad; B & Linux `DesktopWindow`: supports gamepads, pen, and `DesktopEvent` for `desktop-studio`/`game-runtime`/`render`, lacks IME/clipboard/waker; C & Linux `UiWindow`: richest desktop-UI contract (IME, clipboard, cursor shapes, waker, high-DPI), lacks gamepad; D: completely redundant copy of B/A created solely because `editor-shell` has no Cargo dependencies.
- **Recommended winner and why:** Standardize on one Win32/SDL3 window-core inside `platform/window-input` backing `UiWindow` (extending it with optional gamepad polling and `DesktopWindow` compatibility adapter), and delete `platform/editor-shell/src/win32.rs` and `platform/window-input/src/win32.rs`'s duplicate Win32 plumbing. Keeping four Win32 message pumps guarantees recurring bugs in DPI, surrogate-pair UTF-16 decoding, focus, and pointer capture.
- **Migration effort:** L, touches `window-input`, `editor-shell/examples/shell_live.rs`, `host/desktop-studio`, `host/studio`, `domains/game/game-runtime`, and `domains/render/render`.
- **Risk:** high, because OS message pumps, IME, high-DPI, and Wayland/X11/Win32 event ordering are notoriously sensitive and exercised by live-window tests on both OSes.
- **Crosses slice boundaries:** yes; consumers live in `host/desktop-studio`, `host/studio`, `domains/render/render`, and `domains/game/game-runtime`.
- **Replacement-plan overlap:** `N10` (`sdl3`, `keep-for-now`, U1/G7/M1) and `R59` (`windows-sys`, `keep-for-now`, U1).

### D02: Dock tree & workspace layout persistence
- **Job:** Managing split/tabbed editor panel hierarchies, drag-and-drop docking/resizing, multi-window tear-off, and serializing/restoring workspace layouts.
- **Implementations:**
  - A: `platform/editor-shell/src/dock.rs:1-50` (`DockTree`, `PanelId`, `SplitDir`, `DropPlacement`, fixed-point `RATIO_SCALE = 65_536`) + `platform/editor-shell/src/layout_file.rs:54` (`schema=1` line-based text format) — Used by `host/desktop-studio`.
  - B: `platform/ui/src/controls/dock.rs:1-50` (`Dock`, `DockContent` backed by `egui_tiles::Tiles`) + `platform/ui/src/controls/dock/layout.rs:9-55` (`Layout`, `Part`, `Side`, `Window`, serialized via `serde_json` at `dock.rs:459-467`) — Used by `host/studio` and `domains/game/*-screen`.
- **How they differ:** A is pure std Rust with exact deterministic integer fixed-point layout math (`1/65536`), custom text persistence, and dormant-panel preservation for plugins, but no native multi-window tear-off. B wraps `egui_tiles` with floating `f32` shares, multi-window tear-off (`Window`/`Home`), keyboard docking navigation, accessibility roles, and `serde_json` persistence.
- **Pros/cons:** A: zero external dependencies, deterministic integer pixel math, custom `LayoutHistory` undo; B: complete interactive studio UX (tear-off windows, keyboard nav, AccessKit roles, actively used by all 13 `domains/game/*-screen` crates), but depends on `egui_tiles` + `serde_json`.
- **Recommended winner and why:** Standardize on `platform/ui/src/controls/dock.rs` (`studio-ui`) for active Studio work (matching `REPLACEMENT-PLAN.md` RW3, which defers replacing the `egui` family until v1 evidence warrants it), while migrating `dock/layout.rs` off `serde_json` onto `foundation::json_form` (see D20). Maintain `editor-shell/src/dock.rs` only as long as `host/desktop-studio` remains active, or retire `editor-shell` once `host/studio` supersedes `host/desktop-studio`.
- **Migration effort:** L, consolidating `host/desktop-studio` onto `studio-ui` (or vice versa) requires migrating every panel host and saved workspace file format.
- **Risk:** high, saved user workspaces and layout-roundtrip/golden tests depend directly on both formats.
- **Crosses slice boundaries:** yes; `host/desktop-studio` depends on `editor-shell`, while `host/studio` and all `domains/game/*-screen` depend on `studio-ui`.
- **Replacement-plan overlap:** `R09` (`egui`), `R11` (`egui_tiles`, `replace-in-house`, P3/RW3, U3/D18/D07), `R42` (`serde`), `R43` (`serde_json`).

### D03: UI theme & color palette definitions
- **Job:** Defining editor color tokens (backgrounds, borders, text, accent, status/error), spacing/sizing metrics, and theme loading/validation.
- **Implementations:**
  - A: `platform/editor-shell/src/theme.rs:6-49` (`Theme` struct with packed `u32` `0xRRGGBBAA` fields, integer font/border metrics, and custom `schema=1` text parser/serializer).
  - B: `platform/ui/src/theme.rs:1-240` (`Theme`, `Palette` using `egui::Color32`, named light/dark presets, `size` / `space` constants, and WCAG contrast verification `contrast()` at `theme.rs:206`).
- **How they differ:** A stores raw `u32` RGBA tokens and integer pixel metrics in a bespoke text file for software framebuffer rendering. B stores semantic `Color32` palettes with surface/hover/selection/focus/axis roles, typographic scales, and automated WCAG AA/AAA contrast tests (`platform/ui/tests/look.rs`).
- **Pros/cons:** A: dependency-free and file-configurable, but tiny token set (10 colors) and no contrast enforcement; B: comprehensive semantic token system with proven WCAG contrast checks, but tied to `egui::Color32`.
- **Recommended winner and why:** `platform/ui/src/theme.rs` (backed by `platform/color` for contrast math, see D14). If external theme files are needed, serialize `Palette` with `foundation::json_form` rather than maintaining two divergent token vocabularies.
- **Migration effort:** M, requires mapping `editor-shell` theme tokens onto `studio-ui::theme::Palette` (or retiring `editor-shell` with `host/desktop-studio`).
- **Risk:** medium, visual regressions in golden screenshots (`platform/editor-shell/tests/theme.rs` and `platform/ui/tests/look.rs`).
- **Crosses slice boundaries:** yes; `host/desktop-studio` vs `host/studio` and `domains/game/*-screen`.
- **Replacement-plan overlap:** `R09` (`egui`, RW3).

### D04: Keyboard shortcuts / hotkeys & command bindings
- **Job:** Representing keyboard chords (modifiers + key), formatting them for display (e.g., `Ctrl+Shift+P`), resolving mode/context conflicts, and dispatching commands.
- **Implementations:**
  - A: `platform/editor-shell/src/hotkey.rs:50-115, 279` (`Modifiers`, `Chord`, `Keymap` with case-insensitive string parsing, canonical ordering `Ctrl+Alt+Shift+Meta+KEY`, alias handling `Control`/`Option`/`Cmd`/`Super`/`Win`, and mode-scoped bindings).
  - B: `platform/ui/src/commands.rs:13-95` (`Shortcut`, `Command`, `CommandSet` built on `egui::Modifiers` and `egui::Key`, integrated with menus/toolbars/command palette and `reflect::command::Loose`, with text-editing key arbitration `belongs_to_text()`).
- **How they differ:** A parses/formats user-editable chord strings and supports scoped keymaps with duplicate detection, but is disconnected from actual widget focus and `reflect` commands. B integrates with `egui` input, menus, palette, and `core/reflect` commands, but cannot parse user-customized keybinding strings and hardcodes `Ctrl+`/`Alt+`/`Shift+` formatting without `Meta`/`Super` distinction.
- **Pros/cons:** A: clean platform-neutral string parsing/serialization and scoped conflict checks; B: integrated with live UI commands, text-field focus rules, and `core/reflect`.
- **Recommended winner and why:** Combine them: adopt `editor-shell/src/hotkey.rs`'s string parsing/formatting and conflict-checked scoped keymap semantics into `platform/ui/src/commands.rs` (or a shared key-chord module in `window-input` / `studio-ui`) so Studio gets customizable keybindings without maintaining two hotkey engines.
- **Migration effort:** M, map `Chord` tokens to `window-input`/`egui` keys and wire `Keymap` into `CommandSet`.
- **Risk:** medium, key-chord precedence with text fields and IME can subtly break editing shortcuts if migrated carelessly.
- **Crosses slice boundaries:** yes; interacts with `core/reflect` (`reflect::command::Loose`), `host/studio`, and `host/desktop-studio`.
- **Replacement-plan overlap:** `R09` (`egui`, RW3).

### D05: Fuzzy subsequence matching (command palette / search)
- **Job:** Scoring and highlighting fuzzy subsequence matches for command palettes, property filters, and search lists.
- **Implementations:**
  - A: `platform/editor-shell/src/fuzzy.rs:44-120` (`Match`, `score`, `rank`, `highlight`) — Affine-gap DP (`O(n*m)` time, bounded `MAX_QUERY_CHARS = 64` × `MAX_CANDIDATE_CHARS = 512`, 32 KiB backtrack table) with consecutive, word-boundary, camelCase, first-char, and exact-prefix bonuses.
  - B: `platform/ui/src/controls/search.rs:14-50` (`Match`, `fuzzy_match`) — Splits query on whitespace and runs per-word subsequence scoring (`best_run`), allowing multi-word queries in any order (e.g., `"light point"` matches `"Point Light"`), with Unicode lowercase folding.
- **How they differ:** Both return `Option<Match>` with identical shape `{ score: i32, positions: Vec<usize> }`, but A handles single-string queries with provable affine-gap DP bounds and golden tests, while B handles multi-word unordered queries without A's hard `64×512` DoS cap.
- **Pros/cons:** A: well-tested, memory-bounded against adversarial inputs, pure std with zero UI dependency; B: better UX for multi-word queries (`"light point"`), already wired into `studio-ui` search/property/palette controls, but lacks A's length cap and affine-gap optimality.
- **Recommended winner and why:** Unify on one pure-Rust fuzzy matcher (taking A's bounded affine-gap DP engine and adding B's whitespace-split multi-word mode) placed in a shared low-level module (`platform/text` or `core/foundation`) and called by both `studio-ui` and `editor-shell`.
- **Migration effort:** S, ~250 lines moved and two callers updated.
- **Risk:** low, both modules have self-contained unit/golden tests (`platform/editor-shell/tests/fuzzy.rs`, `platform/ui/src/controls/search.rs`).
- **Crosses slice boundaries:** no (entirely within `editor-shell` and `ui`, though placing the winner in `text` or `foundation` would cleanly serve `domains/game/*-screen` too).
- **Replacement-plan overlap:** none.

### D06: 3D viewport orbit camera & transform gizmo
- **Job:** Managing 3D editor viewport orbit/pan/zoom camera state, ray projection, and translate/rotate/scale transform gizmo modes and axis constraints.
- **Implementations:**
  - A: `platform/viewport-tools/src/camera.rs:39` (`Camera`, `Up::{Y, Z}`, `Side`), `view.rs:19` (`View`, `Lens::{Perspective, Orthographic}`, `pick`), `gizmo.rs:16-80` (`Mode`, `Space::{World, Local}`, `Axis`, `Handle::{Axis, Plane, View}`, `Snap`, `Drag`, `Gizmo`), `region.rs` (`Region`, `Catch`) — Double-precision (`DVec3`/`DQuat`/`DMat4`/`DTransform`) renderer-agnostic manipulation kit used by `host/studio`, `preview-stage`, `level-screen`, `graph-screen`, `project-screen`, and `game-editor`.
  - B: `platform/editor-shell/src/viewport_state.rs:64-230` (`TransformGizmoMode`, `GizmoAxis`, `OrbitCameraState` with `f32` yaw/pitch/distance, goal-based smoothing, `orbit_*`, `pan_*`, `zoom_*`, `basis()`) — Embedded in `editor-shell` for `host/desktop-studio`.
- **How they differ:** A uses `f64` `foundation` math, supports both Y-up and Z-up, orthographic and perspective lenses, screen-space gizmo hit-testing/geometry generation, plane/view handles, snapping, and marquee region selection. B uses inline `[f32; 3]` math, only perspective Y-up orbit with exponential smoothing, and enum-only gizmo state without handle geometry or ray-plane drag math.
- **Pros/cons:** A: complete, accurate (`f64`), renderer-agnostic, shared across 6 studio/game crates; B: has camera-smoothing fields (`*_goal`, `smoothing`) and DOF parameters (`aperture_radius`, `focus_distance`), but duplicates orbit/pan/zoom/gizmo state in `f32` with no dependency on `foundation`.
- **Recommended winner and why:** `platform/viewport-tools`. Add optional damped-goal smoothing (if needed by `desktop-studio`) on top of `viewport_tools::Camera` and remove the duplicate camera/gizmo state from `editor-shell/src/viewport_state.rs`.
- **Migration effort:** M, update `host/desktop-studio` viewport controller to wrap `viewport-tools` (`Camera` + `Gizmo`) and keep only rendering-mode/AOV/DOF state in the host.
- **Risk:** medium, camera sensitivity constants (`0.005` rad/px vs `OrbitCameraState` scaling) and pitch clamps (`-1.35..1.35` vs `FRAC_PI_2`) differ slightly.
- **Crosses slice boundaries:** yes; `host/desktop-studio` uses B while `host/studio` and `domains/game/*` use A.
- **Replacement-plan overlap:** none.

### D07: Undo / redo command history
- **Job:** Recording reversible user edits, managing undo/redo stacks with bounded capacity, command grouping/merging, and rollback on failure.
- **Implementations:**
  - A: `core/foundation/src/undo.rs:33, 83` (`Command<D>`, `History<D>`, `UndoError`) — Canonical Tier-0 command history with groups, `try_merge`, and capacity cap.
  - B: `platform/timeline/src/edit.rs:389` (`UndoStack`) — Thin wrapper directly over `foundation::undo::History<Timeline>`.
  - C: `platform/nodegraph/src/history.rs:14, 48` (`Command<T, E>`, `History<'c, T, E>`) — Re-declares a parallel `Command<T, E>` trait and maintains manual `slots`/`free_slots`/`done_ids`/`undone_ids` vectors synced via a dummy `Ledger`/`SlotCommand` proxy to `foundation::undo::History<Ledger>` just to support typed `E` and non-`'static` lifetimes.
  - D: `platform/editor-shell/src/layout_cmd.rs:100, 244-295` (`LayoutHistory`) — Completely standalone `undo_stack: Vec<UndoAction>` / `redo_stack: Vec<UndoAction>` with no cap and no `foundation::undo` usage.
  - E: `platform/ui/src/document.rs:357-375` (`Document::undo`/`redo` using `Arc<F::Content>` full-document snapshot stacks + `take_back` token) and `platform/ui/src/edit.rs:92` (`UndoRecorder<T>` coalescing multi-frame widget drags into one `Step<T>`).
- **How they differ:** A/B execute imperative reversible commands with `String` errors; C duplicates stack bookkeeping around A because `foundation::undo::Command<D>` hardcodes `Result<(), String>` and `'static`; D is an uncapped ad-hoc stack; E stores full `Arc`-cloned document snapshots (suitable for small JSON docs in `studio-ui`) with interactive drag coalescing (`UndoRecorder`).
- **Pros/cons:** A: clean, reusable, has grouping and merging, but inflexible error/lifetime signature forced C's workaround; C: awkward double-bookkeeping; D: unbounded memory growth; E: `UndoRecorder` solves a genuinely distinct UI-frame coalescing problem, while `Document`'s snapshot stack is simple for small documents but diverges from `foundation::undo::History`.
- **Recommended winner and why:** Generalize `core/foundation/src/undo.rs::Command<D, E = String>` (with lifetime parameter) so `nodegraph/src/history.rs` drops its dummy `Ledger` wrapper and `editor-shell/src/layout_cmd.rs` adopts `foundation::undo::History`. Keep `platform/ui/src/edit.rs::UndoRecorder<T>` as a complementary UI gesture coalescer, and optionally implement `Document`'s snapshot step as a `foundation::undo::Command`.
- **Migration effort:** M, generalize `foundation::undo`, simplify `nodegraph/src/history.rs`, and migrate `editor-shell/src/layout_cmd.rs`.
- **Risk:** medium, subtle rollback-on-error and capacity-eviction semantics are heavily unit-tested in `nodegraph/tests/editor.rs` and `editor-shell/tests/layout_undo.rs`.
- **Crosses slice boundaries:** yes; `core/foundation/src/undo.rs` is in core, and `domains/game/*-screen` use `studio-ui::Document`.
- **Replacement-plan overlap:** none.

### D08: Dynamic library loader (`dlopen`/`LoadLibraryExW`) & plugin ABI
- **Job:** Loading shared libraries (`.dll`/`.so`/`.dylib`) fail-closed at runtime, resolving C symbols safely, and managing versioned C-ABI plugins.
- **Implementations:**
  - A (loader): `core/foundation/src/dynlib.rs:64` (`DynLib`, `DynLibError`) — Fail-closed `LoadLibraryExW`/`dlopen` loader used by `platform/color/src/ocio_native.rs:364-412` and `platform/window-input/src/linux/sdl3.rs:11, 569, 672` & `sdl3/discovery.rs:3, 72`.
  - B (loader): `platform/editor-shell/src/plugin_dll.rs:1-640` (`DllError`, raw `extern` declarations for `LoadLibraryExW`/`GetProcAddress`/`FreeLibrary` at `lines 76-77, 237-246` and `dlopen`/`dlsym`/`dlclose` at `lines 386-387, 514-525`) — Explicitly comments at line 5 that it "intentionally mirrors `foundation::dynlib::DynLib`'s fail-closed OS loader" solely because `editor-shell` declares zero Cargo dependencies.
  - C (plugin ABI): `core/foundation/src/plugin.rs:8-368` (`PLUGIN_ABI_VERSION`, `PluginVTable`, `HotPlugin` with shadow-copy hot reload) vs `platform/editor-shell/src/plugin_abi.rs:1-45` (`BS_ABI_MAJOR`/`MINOR`, `BsHostV1`, `BsBuf`) + `platform/editor-shell/src/plugin.rs:1-60` (out-of-process `plugin_host` subprocess isolation with crash/hang containment).
- **How they differ:** A and B do the exact same OS `dlopen`/`LoadLibraryExW` work (including NUL-byte checks, `RTLD_NOW | RTLD_LOCAL`, wide-path conversion, and `dlerror` clearing) with two separate `unsafe` FFI implementations. C splits plugin architecture into an in-process hot-reload vtable (`foundation::plugin`) vs an out-of-process IPC sandbox (`editor-shell::plugin`).
- **Pros/cons:** A: already the workspace-standard safe loader across `color`, `window-input`, and native SDKs; B: ~640 lines of duplicated `unsafe` OS FFI whose only justification is avoiding a `foundation` dependency in `editor-shell`; C: `editor-shell`'s out-of-process `plugin_host` provides real crash/hang containment that in-process `HotPlugin` cannot.
- **Recommended winner and why:** Add `foundation` as a dependency of `editor-shell` (fully allowed by the Forge layer DAG: Platform uses Core) and replace `platform/editor-shell/src/plugin_dll.rs`'s OS loader with `foundation::dynlib::DynLib`. For plugin ABIs, decide whether `foundation::plugin::HotPlugin` is only a test harness or a supported API; standardize real editor plugins on one ABI (`editor-shell`'s out-of-process containment model if crash isolation is required).
- **Migration effort:** S for replacing `plugin_dll.rs` OS calls with `DynLib`; M if reconciling the two plugin ABIs.
- **Risk:** low for `DynLib` swap (covered by `editor-shell/tests/plugin_good.rs` and `plugin_abi.rs`); medium for unifying plugin ABIs.
- **Crosses slice boundaries:** yes; `core/foundation/src/{dynlib,plugin}.rs`.
- **Replacement-plan overlap:** none.

### D09: Scalar keyframe curves & interpolation
- **Job:** Storing time-ordered scalar keyframes with step/linear/cubic-Hermite/cubic-Bezier tangents or handles and evaluating the curve at arbitrary time `t`.
- **Implementations:**
  - A: `platform/animation-core/src/curve.rs:7-140` (`Interpolation::{Step, Linear, CubicHermite, CubicBezier}`, `Keyframe { time: f64, value: f64, in_tangent, out_tangent }`, `Curve::evaluate`, `eval_hermite`, `eval_bezier_1d`).
  - B: `platform/timeline/src/track.rs:40-55` + `platform/timeline/src/curve.rs:26-185` (`Interp::{Step, Linear, Bezier, Hermite}`, `Keyframe { time: Time(i64), value: f64, interp, handles: Option<[(f64, f64); 2]> }`, `Curve::evaluate` using CSS cubic-bezier normalized Y handles and duration-scaled Hermite slopes).
  - C: `platform/sequence/src/curve.rs:9-190` (`Handle { slope: f32, reach: f32 }`, `Ease::{Smooth, Linear, Hold, Free, Into}`, `Key { at: f32, value: f32, ease }`, `Past::{Stay, On, Again, Further, Mirror}`, `Curve::at`).
  - D: `platform/ui/src/controls/curve.rs:70-210` (`CurveShape::{Smooth, Linear, Step, Free}`, `CurveKey { time: f64, value: f64, shape, before: [f64; 2], after: [f64; 2] }`, `Curve::value_at` with Fritsch-Carlson monotone smooth slopes, `serde`-derived).
- **How they differ:** Four incompatible keyframe structs and four different curve-evaluation algorithms: A uses per-curve interpolation mode (cannot mix Step and Cubic in one curve) and fixed-1/3 Bezier timing; B uses integer tick times and CSS-style normalized Y Bezier handles; C uses `f32` seconds, per-key `Ease` + `reach` handles, and pre/post extrapolation (`Past`); D uses `f64` frames, Fritsch-Carlson auto-smooth tangents, and `serde` serialization.
- **Pros/cons:** A: clean `f64` glTF-aligned Hermite/Bezier, but lacks per-key interpolation and auto-smooth; B: exact tick timing and validated golden math, but awkward normalized-Y handle convention that differs from DCC curve editors; C: best animator ergonomics (auto-smooth, per-key modes, `Past` cycling/mirroring), but uses `f32` timestamps; D: good UI Fritsch-Carlson smooth tangents, but duplicates curve math inside the UI widget crate instead of editing a shared curve type.
- **Recommended winner and why:** Define one canonical scalar curve model & evaluator (combining C's per-key modes + `Past` extrapolation + D's Fritsch-Carlson smooth tangents with `f64` precision from A/B) in a shared lower platform crate (`animation-core` or a dedicated `curves` module), and make `ui/src/controls/curve.rs`, `timeline/src/curve.rs`, and `sequence/src/curve.rs` adapt or wrap it rather than maintaining four subtly different cubic solvers.
- **Migration effort:** L, touches `animation-core`, `timeline`, `sequence`, `ui`, plus downstream `daw`/`nle`/`motion-graphics`/`sequence-screen`/`effect-screen` and golden fixtures (`timeline/tests/fixtures/curve_golden.csv`).
- **Risk:** high, subtle tangent-scaling and Bezier-inversion differences will change evaluated animation values and golden curves if not converted carefully.
- **Crosses slice boundaries:** yes; `domains/media/nle`, `domains/media/motion-graphics`, `domains/audio/daw`, and `domains/game/sequence-screen` consume these curve types.
- **Replacement-plan overlap:** `R42` (`serde`, used on `platform/ui/src/controls/curve.rs:69,101`).

### D10: Easing functions & CSS cubic-bezier timing
- **Job:** Mapping normalized progress `t in [0, 1]` through standard easing curves (Linear, Quad, Cubic, Sine, Back, Elastic, Bounce, Steps, CSS `cubic-bezier(x1, y1, x2, y2)`).
- **Implementations:**
  - A: `platform/animation-core/src/easing.rs:70-425` (`Ease`, `StepPosition`, `CubicBezier`, safeguarded Newton-bisection solver to `1e-12`, fail-closed `EaseError`).
  - B: `platform/animation-core/src/graph_def.rs:269-297` (`EaseDef` — second easing enum inside the **same** crate duplicating `Linear`, `QuadIn/Out/InOut`, `CubicIn/Out/InOut`, `SineIn/Out/InOut`, and `Bezier([f64; 4])` with its own string table `EASES`).
  - C: `platform/timeline/src/curve.rs:3-5, 98+` — Implements its own CSS `cubic-bezier` `x(u) = t` root solver inline for `Interp::Bezier`.
  - D: `platform/sequence/src/curve.rs:27-81` — Names its keyframe interpolation mode `Ease` with its own cubic root solver.
- **How they differ:** A is a complete, rigorously tested (`1e-12` residual sweep in `tests/easing.rs`) pure-`f64` easing library. B duplicates a 11-variant subset of A in the same crate for JSON serialization instead of serializing A directly (or restricting via validation). C and D reimplement cubic-bezier parameter inversion instead of calling `easing::CubicBezier::solve_u`.
- **Pros/cons:** A: complete, accurate, zero-allocation, fail-closed; B: adds unnecessary mapping boilerplate between `EaseDef` and `Ease`; C/D: separate root solvers risk diverging precision/convergence near vertical tangents or inflections.
- **Recommended winner and why:** `platform/animation-core/src/easing.rs`. Collapse `graph_def::EaseDef` onto `easing::Ease` (or a thin serde/json_form adapter) and reuse `CubicBezier::solve_u` wherever CSS cubic-bezier inversion is needed.
- **Migration effort:** S, ~50–100 lines across `animation-core/src/graph_def.rs` and `timeline`/`sequence` solvers.
- **Risk:** low, `animation-core/tests/easing.rs` already verifies `1e-12` precision across inflections and near-vertical tangents.
- **Crosses slice boundaries:** yes (`domains/game/graph-screen` edits `GraphDef`/`EaseDef`).
- **Replacement-plan overlap:** none.

### D11: Timeline vs Sequence track/clip/playback engines
- **Job:** Authoring, storing, and playing back multi-track time-based compositions containing clips, scalar/transform animation curves, audio triggers/clips, camera/video cuts, and event markers.
- **Implementations:**
  - A: `platform/timeline` (`src/track.rs:7-55` `Timeline`/`Track`/`Clip`/`Channel`/`Keyframe`, `src/time.rs` rational `Time(i64)`/`Rate`, `src/clock.rs`, `src/driver.rs`, `src/anim.rs`, `src/audio.rs`, `src/video.rs`, `src/edit.rs`, `src/format.rs` TSV, `src/capi.rs`) — Used by `host/desktop-studio`, `domains/audio/daw`, `domains/media/nle`, `domains/media/motion-graphics`, and `domains/model/rigging-tools`.
  - B: `platform/sequence` (`src/def.rs:18-335` `SequenceDef`/`RoleDef`/`Track`/`ClipDef`/`CutDef`/`SoundDef`/`MarkDef`/`LineDef`/`ShotDef`, `src/curve.rs`, `src/run.rs` runtime player, `src/file.rs` `foundation::json_form`) — Used by `host/studio`, `domains/game/sequence-screen`, `domains/game/level-screen`, `domains/game/game-runtime`, and `domains/game/game-editor`.
- **How they differ:** A is designed for frame/sample-exact NLE/DAW/motion-graphics editing with integer tick time (`Time(i64)` + `Rate`), SMPTE timecodes, audio/video/anim driver traits, undo stack, TSV persistence, and a C ABI. B is designed for game cutscenes with `f32`/`f64` seconds, game-entity `RoleDef` bindings, camera crossfade cuts (`CutDef`), localized subtitle lines (`words`), JSON persistence, and a stateful cutscene player (`run.rs`).
- **Pros/cons:** A: sample/frame-exact integer time prevents drift, has undo and C ABI, but lacks game-specific concepts (roles, subtitles, camera blends); B: ergonomic for game cutscenes and JSON-native, but reimplements clips, tracks, curves, sounds, and time stepping from scratch.
- **Recommended winner and why:** Keep both domain-level facades on purpose if NLE/DAW (tick-exact media editing) and game cutscenes (entity-bound runtime sequencing) need distinct schemas, **but** eliminate the underlying duplication by sharing one curve evaluator (D09) and one serialization convention (D20) instead of maintaining two completely disconnected time/curve/clip engines.
- **Migration effort:** L if merged into one crate; M if keeping separate facades over shared curves and JSON persistence.
- **Risk:** high for full merger (different time-base precision: integer ticks vs float seconds; broad consumer surface across `daw`, `nle`, `motion-graphics`, and `game-*`).
- **Crosses slice boundaries:** yes; affects `domains/audio/daw`, `domains/media/{nle,motion-graphics}`, `domains/model/rigging-tools`, `domains/game/*`, `host/studio`, `host/desktop-studio`.
- **Replacement-plan overlap:** none.

### D12: Bezier arc-length Gauss-Legendre quadrature & lookup tables
- **Job:** Computing exact arc length of Bezier curves via adaptive Gauss-Legendre numerical integration and building a monotone cumulative arc-length lookup table for constant-speed `s -> t` inversion.
- **Implementations:**
  - A: `platform/animation-core/src/arc_length_table.rs:63-355` (`CubicBezier3`, `ArcLengthTable`, `ArcLengthError`) — 3D cubic Bezier only; splits intervals at speed critical points (cusps/tight bends) and integrates with adaptive 5-point Gauss-Legendre.
  - B: `platform/vector2d/src/arc_length.rs:1-505` (`BezierCurve` trait, 2D quadratic & cubic Beziers, `ArcLengthTable<C: BezierCurve>`, `ArcError`) — Adaptive 16-point Gauss-Legendre (`GL16_HALF`, `MAX_DEPTH = 24`) with bracketed Newton-Raphson + bisection safeguard.
- **How they differ:** Both are pure-std deterministic `f64` adaptive Gauss-Legendre arc-length tables with safeguarded inversion, differing only in dimension (3D vs 2D), quadrature order (5-pt + critical-point splitting vs 16-pt), and error enum (`ArcLengthError` vs `ArcError`).
- **Pros/cons:** A: handles cusps cleanly by splitting at speed minima; B: cleaner generic `BezierCurve` trait (supports quadratic and cubic) and higher-order 16-point rule, but lacks critical-point splitting.
- **Recommended winner and why:** Unify into a single generic `ArcLengthTable<C: BezierCurve>` (combining B's generic trait and 16-point rule with A's cusp-splitting hook) in `core/numerics` or a shared math module, and re-export 2D/3D specializations in `vector2d` and `animation-core`.
- **Migration effort:** M, move generic engine to `core/numerics` (or `foundation`), adapt `CubicBezier3` and 2D curves to the trait.
- **Risk:** low, both modules have extensive deterministic unit tests (`animation-core/tests/arc_length_table.rs`, `vector2d/tests/arc_length.rs`).
- **Crosses slice boundaries:** no currently (both in slice), though the ideal home is `core/numerics`.
- **Replacement-plan overlap:** none.

### D13: Quaternions, 3D vector math & transforms bypassing `foundation`
- **Job:** Representing 3D vectors, unit quaternions, 4×4 matrices, and TRS transforms with dot/cross/normalize/slerp/multiply operations.
- **Implementations:**
  - A (canonical): `core/foundation/src/{vec.rs, quat.rs, mat.rs, transform.rs}` (`Vec3`, `DVec3`, `Quat`, `DQuat`, `Mat4`, `DMat4`, `DTransform`, `DSe3`).
  - B (`animation-core` quat #1 + mat/transform): `platform/animation-core/src/math.rs:16, 126, 260` — `Quat(pub DQuat)` newtype with swapped constructor order `new(x, y, z, w)` vs `DQuat::new(w, x, y, z)`, plus custom `Mat4 { cols: [[f64; 4]; 4] }` converting back and forth to `DMat4` via `to_dmat4`/`from_dmat4`, plus custom `Transform`.
  - C (`animation-core` quat #2): `platform/animation-core/src/dual_quat.rs:121` — Standalone `pub struct Quat { pub w, x, y, z: f64 }` reimplementing quaternion algebra from scratch (`from_axis_angle`, mul, norm, etc.) inside the same crate.
  - D (`animation-core` quat #3): `platform/animation-core/src/squad.rs:27` — Standalone `pub struct Quatd { pub w, x, y, z: f64 }` reimplementing quaternion algebra + `slerp` (`squad.rs:274-305`) a third time inside the same crate!
  - E (`gpu` vec3 #1): `platform/gpu/src/rt_types.rs:2315-2380` — Hand-rolled `[f32; 3]` helpers (`add3`, `sub3`, `mul3_s`, `mul3_c`, `lerp3`, `min3`, `max3`, `dot3`, `cross3`, `normalize3`, `xform_point_3x4`, `xform_dir_3x4`).
  - F (`gpu` vec3 #2 & #3): `platform/gpu/src/visbuffer.rs:3233-3265` (`dot3`, `cross3`, `dist3`, `normalize3_or`) AND `platform/gpu/src/scene/mod.rs:135-165` (`type Vec3 = [f32; 3]`, `dot`, `cross`, `sub`, `unit`) — Two more copies of the same `[f32; 3]` helpers inside `platform/gpu`, which already depends on `foundation`.
- **How they differ:** `animation-core` exposes three mutually incompatible `f64` quaternion structs (`math::Quat`, `dual_quat::Quat`, `squad::Quatd`) with conflicting constructor orders (`(x,y,z,w)` vs `(w,x,y,z)`) and error conventions (`AnimError` vs `DqError` vs `Option`/`SquadError`), plus a fourth specialized pose-batch type (`turns.rs::Turns` using Eberly's polynomial slerp — justifiable for batch perf). Meanwhile `gpu` duplicates `[f32; 3]` vector helpers in three separate modules instead of using `foundation::vec::Vec3`.
- **Pros/cons:** A (`foundation`): single audited math library with consistent conventions; B/C/D: dangerous `(x,y,z,w)` vs `(w,x,y,z)` argument-order traps and redundant slerp/norm implementations; E/F: boilerplate drift across `gpu` modules (e.g., `normalize3` vs `normalize3_or` vs `unit` with different epsilon thresholds `1e-12` vs `1e-24`).
- **Recommended winner and why:** Standardize on `core/foundation` (`DQuat`, `DMat4`, `DTransform`, `Vec3`). Keep `animation-core/src/turns.rs`'s 4-wide Eberly polynomial slerp as an internal performance kernel operating on `DQuat` data, and collapse `dual_quat::Quat`, `squad::Quatd`, and `math::Mat4`/`Transform` onto `foundation` types (using explicit named constructor `from_xyzw` for glTF interop instead of a conflicting `new`). Replace `gpu`'s three `[f32; 3]` helper sets with `foundation::vec::Vec3`.
- **Migration effort:** M, localized mostly inside `animation-core` and `gpu` (with mechanical call-site updates in `animation-core` consumers for `Quat` fields/constructors).
- **Risk:** medium, swapping `(x,y,z,w)` vs `(w,x,y,z)` constructor order requires careful audit of all call sites, though unit tests in `animation-core/tests/` are thorough.
- **Crosses slice boundaries:** yes; `core/foundation` and `animation-core` consumers in `domains/game/*` and `domains/model/rigging-tools`.
- **Replacement-plan overlap:** `V04` (`RTM`, `replace-in-house`, P2/G4 — consolidating owned animation math onto `foundation` directly prepares for replacing vendored RTM/ACL).

### D14: sRGB/linear transfer, WCAG contrast, HSV, hex & Kelvin color math
- **Job:** Converting between sRGB and linear light (EOTF/OETF), computing WCAG 2.x relative luminance & contrast ratio, converting RGB <-> HSV and `#RRGGBB` hex strings, and mapping Kelvin color temperature to linear RGB white-balance gains.
- **Implementations:**
  - A (canonical): `platform/color/src/linear.rs:10-120` (`srgb_to_linear_f64/f32`, `linear_to_srgb_f64/f32`, `linear_to_srgb_u8` LUT), `platform/color/src/wcag_contrast.rs:144-220` (`srgb_channel_to_linear`, `relative_luminance`, `contrast_ratio`), `platform/color/src/hsv_hsl.rs:168-410` (`rgb_to_hsv`, `hsv_to_rgb`, `rgb_to_hex`, `hex_to_rgb`), `platform/color/src/cct_estimate.rs:1-55` (`cct_to_xy_kang`, `xy_to_cct_mccamy`).
  - B (internal to `color`): `platform/color/src/wcag_contrast.rs:144,180` and `platform/color/src/delta_e.rs:340` each reimplement the IEC 61966-2-1 sRGB EOTF locally instead of calling `crate::linear::srgb_to_linear_f64`.
  - C (`studio-ui`): `platform/ui/src/theme.rs:206-220` reimplements WCAG `contrast()` and sRGB EOTF in `f32`; `platform/ui/src/controls/color.rs:33-115` reimplements `to_srgb`, `to_linear`, `to_hex`, `from_hex`, and `Hsv` (commenting *"Converting happens here and nowhere else"*).
  - D (`gpu` — 5 separate CPU copies!): `platform/gpu/src/rt_types.rs:2228` (`srgb_to_linear_ch`) + `rt_types.rs:2237` (`kelvin_to_linear_rgb` / `white_balance_rgb` using Tanner Helland empirical fit instead of `color::cct_estimate`'s Kang Planckian model), `platform/gpu/src/compute_rt.rs:3191` (`linear_to_srgb_ch_cpu`), `platform/gpu/src/scene/texture.rs:255,263` (`srgb_from_linear`, `linear_from_srgb`), `platform/gpu/src/scene/bounce/shape.rs:147` (`linear`), `platform/gpu/src/scene/bounce/swatch.rs:76` (`encoded`). (Note: WGSL shaders `flat.wgsl:83`, `marks.wgsl:51`, `present.wgsl:87` also duplicate sRGB transfer in WGSL, which is a separate shader-include issue.)
  - E (`picture-blocks`): `platform/picture-blocks/src/pack.rs:307-335` (`TABLES` `LazyLock` building its own 256-entry `linear` LUT and 16384-entry `srgb` LUT with `(v * 255.0 + 0.5) as u8` rounding).
- **How they differ:** Precision (`f32` vs `f64`), clamping/sign behavior (`delta_e.rs` preserves sign for extended sRGB, `rt_types.rs` clamps `[0, 1]`, `ui/controls/color.rs` does not clamp inputs), rounding (`round()` vs `+ 0.5`), hue range (`[0, 360)` in `color::hsv_hsl` vs `[0, 1)` + HDR `stops` in `ui/controls/color.rs`), hex support (`#RRGGBBAA` in `ui` vs `#rgb`/`#rrggbb` in `color`), and Kelvin physics (empirical Helland polynomial in `gpu` vs CIE Kang Planckian locus in `color`).
- **Pros/cons:** A (`platform/color`): thoroughly validated against reference fixtures and exact IEC/WCAG/CIE specs, fast bit-exact `linear_to_srgb_u8` LUT (`linear.rs:115`); B–E: proliferated inline copies cause subtle 1-LSB mismatches across renderers, texture packers, and UI pickers, and prevent `gpu`/`ui`/`picture-blocks` from benefiting from `color`'s exact LUTs.
- **Recommended winner and why:** Standardize all CPU color-math on `platform/color` (or split `color`'s pure-Rust math into a tiny zero-native-overhead module/feature so `gpu`, `ui`, and `picture-blocks` can depend on it cleanly without pulling in OCIO bridge code). Deduplicate `wcag_contrast.rs`/`delta_e.rs` internally onto `color::linear`, extend `color::hsv_hsl` for `#RRGGBBAA`, and delete all 5 inline sRGB copies in `gpu` plus `ui/src/theme.rs::contrast`.
- **Migration effort:** M, add `color` dependency (or split pure-math crate) and replace ~12 call sites.
- **Risk:** low, IEC 61966-2-1 formulas are standardized; verify any 1-LSB rounding sensitivity in `picture-blocks/src/pack_tests.rs` and `gpu` parity tests.
- **Crosses slice boundaries:** yes; `domains/render/*`, `domains/media/*`, and `domains/image/*` also depend on `color` and/or contain similar inline sRGB helpers.
- **Replacement-plan overlap:** `N04` (`opencolorio`, `replace-in-house`, P2/V4) — keeping `platform/color`'s pure-Rust color math as the single source of truth is foundational for V4.

### D15: IEEE-754 half-float (`f32` -> `f16`) encoding
- **Job:** Converting 32-bit floats to 16-bit IEEE-754 binary16 bit patterns for GPU textures, neural-network weights, and HDR block compression.
- **Implementations:**
  - A (canonical): `core/foundation/src/f16.rs:38` (`f32_to_f16`, plus `f16_to_f32` at line 6) — Full IEEE-754 binary16 with round-to-nearest-even, subnormals, Inf, and NaN preservation.
  - B: `platform/gpu/src/scene/texture.rs:272` (`half(v: f32) -> u16`) — Clamps to `65504.0`, flushes all denormals to `0` (`exponent <= 0`), and truncates mantissa instead of rounding.
  - C: `platform/gpu/src/clean_net.rs:80` (`halved(v: f32) -> u16`) — Clamps to `65504.0`, handles subnormals via `(v * 16_777_216.0).round()`, and rounds-half-up via `+ 0x1000` (not round-to-nearest-even).
  - D: `platform/picture-blocks/src/light.rs:57` (`half(value: f32) -> f32`) — Maps non-negative `[0, 65504]` into continuous `f32` half-float bit-index space for BC6H endpoint fitting.
- **How they differ:** A is exact IEEE-754; B and C silently differ in rounding bias, subnormal handling, and `-0.0`/NaN behavior despite living in `platform/gpu`, which already depends on `foundation`. D intentionally produces a continuous `f32` coordinate (not a `u16` bit pattern) for BC6H optimization.
- **Pros/cons:** A: single audited, IEEE-754 compliant implementation already in `foundation`; B/C: unverified bit-twiddling copies with subtle rounding/denormal bugs; D: legitimately specialized continuous mapping for BC6H.
- **Recommended winner and why:** Standardize `u16` conversion on `foundation::f16::f32_to_f16` (clamping finite range at call sites where GPU textures forbid Inf/NaN), replacing B and C. Keep D (`picture-blocks/src/light.rs:57`) as a specialized BC6H continuous-index helper (renaming it to clarify it is not an IEEE `u16` encoder).
- **Migration effort:** S, ~15 lines in `gpu/src/scene/texture.rs` and `gpu/src/clean_net.rs`.
- **Risk:** low, check `clean_net` tolerance tests for any minor weight-rounding delta.
- **Crosses slice boundaries:** yes; `core/foundation/src/f16.rs`.
- **Replacement-plan overlap:** `A01` / `N09` (`clean_net` / `nedo` weights, P1–P2).

### D16: PNG encoding/decoding & PPM P6 writers
- **Job:** Decoding PNG byte streams with memory/dimension limits into 8-bit RGBA, encoding RGBA/RGB buffers to PNG, and writing raw PPM P6 debug/golden images.
- **Implementations:**
  - A (canonical PNG, cross-slice): `platform/mediaio/src/png.rs:99-330` (`encode_png_raw`, `encode_png`, `decode_png_raw`, `decode_png` with `DecodeLimits`, wrapping the `png` crate).
  - B (PNG wrapper with duplicate chunk/CRC parser): `platform/vector2d/src/png.rs:70-185` (`validate_png_header` manually parses every PNG chunk and recomputes `foundation::hash::crc32`, then passes the exact same byte slice to `mediaio::png::decode_png` to parse and CRC it a second time!).
  - C (direct `png` crate in `studio-ui`): `platform/ui/src/input.rs:80` (`decode_png`) and `input.rs:115` (`encode_png` RGBA) PLUS `platform/ui/src/software.rs:53` (`Image::encode_png` RGB) — Three separate `png::Decoder`/`png::Encoder` implementations in `platform/ui`, pulling `png` directly into `platform/ui/Cargo.toml:15` instead of using `mediaio::png`.
  - D (PPM P6 writers): `platform/gpu/src/reference.rs:224` (`write_ppm_p6`), `platform/text/src/image.rs:167` (`write_ppm`), `platform/vector2d/examples/svgcheck.rs:108` (`write_ppm_p6`), plus cross-slice `platform/mediaio/examples/mediacheck.rs:83` (`write_ppm_rgba`) and `domains/eda/eda-pcb/src/gerber_verifier.rs:267`.
- **How they differ:** A is the centralized media-codec boundary with unified `DecodeLimits`; B duplicates header/CRC parsing in front of A (doubling decode work and maintaining 12 custom `PngError` variants); C bypasses A entirely, creating another direct consumer of the external `png` crate (`R27` in `REPLACEMENT-PLAN.md`) and duplicating `encode_png` twice inside `platform/ui`. The PPM writers differ only in error type (`io::Result` vs `TextError` vs `String`) and input buffer wrapper.
- **Pros/cons:** A: single place to swap when replacing the external `png` crate (`R27`); B: extra strict 8-bit RGB/RGBA pre-check that could instead be a 5-line post-check on `mediaio`'s `DecodedPng`; C: adds a direct `png` crate edge to `studio-ui` that must later be migrated separately during RW2.
- **Recommended winner and why:** Route all PNG encoding/decoding through `platform/mediaio::png` (`encode_png_raw`/`decode_png_raw`), removing the direct `png` dependency from `platform/ui/Cargo.toml` and removing the redundant chunk/CRC pre-pass in `platform/vector2d/src/png.rs`. Consolidate the PPM P6 writer into one tiny helper (e.g., in `platform/mediaio` or `core/foundation`).
- **Migration effort:** S, ~80 lines across `platform/ui` and `platform/vector2d`.
- **Risk:** low, PNG round-trip tests exist in `ui/tests/input.rs`, `vector2d/tests/png.rs`, and `mediaio`.
- **Crosses slice boundaries:** yes; `platform/mediaio`, plus other direct `png` consumers in `domains/image/texture-author`, `domains/render/studio-render`, `domains/media/compositor`, `host/studio`, `host/desktop-studio`, and `core/agent-api`.
- **Replacement-plan overlap:** `R27` (`png`, `replace-in-house`, P2/RW2, A3/V2) — removing redundant direct `png` callers shrinks the R27 migration surface immediately.

### D17: CPU RGBA image buffers & max-channel pixel diff helpers
- **Job:** Holding a 2D CPU pixel buffer (`width`, `height`, packed pixels) and comparing two images channel-by-channel against a tolerance for golden/parity testing.
- **Implementations:**
  - A (buffers): `platform/text/src/image.rs:29` (`RgbaImage { width: usize, height: usize, data: Vec<u8> }`), `platform/vector2d/src/image.rs:9` (`Rgba8Image { width: u32, height: u32, data: Vec<u8> }` premultiplied), `platform/editor-shell/src/paint.rs:9` (`Framebuffer { width: u32, height: u32, pixels: Vec<u8> }`), `platform/ui/src/software.rs:19` (`Image { width: usize, height: usize, pixels: Vec<Color32> }`), `platform/nodegraph/src/value.rs:16` (`ImageBuf { width: u32, height: u32, pixels: Vec<f32> }`), `platform/gpu/src/scene/capture.rs:11` (`CapturedImage { width: u32, height: u32, rgba: Vec<u8> }`), plus cross-slice `platform/mediaio/src/image.rs::Image`.
  - B (pixel diff): `platform/text/src/image.rs:116` (`diff_images` -> `ImageDiff`, compares RGB only, ignores alpha!), `platform/vector2d/src/image.rs:106` (`diff` -> `Option<ImageDiff>`, compares RGBA all 4 channels and computes `bad_fraction`), `platform/gpu/src/reference.rs:209` (`compare_rgba8` -> `(usize, u8)`, compares RGBA flat slices).
- **How they differ:** Width/height types mix `usize` and `u32`; alpha conventions mix straight (`text`, `gpu`), premultiplied (`vector2d`, `ui`), and unspecified (`nodegraph`, `editor-shell`); pixel diff helpers silently disagree on whether alpha differences count (`text` ignores alpha; `vector2d` and `gpu` include alpha) and how mismatched dimensions are reported (`Option::None` vs synthetic `max_diff = 255` vs slice-zip truncation).
- **Pros/cons:** Crate-local structs avoid cross-crate dependencies (especially for zero-dep `text` and `editor-shell`), but force repetitive conversion/crop/fill/diff boilerplate and inconsistent golden-test semantics.
- **Recommended winner and why:** Keep `nodegraph::ImageBuf` (`Vec<f32>`) and `ui::software::Image` (`Color32` for `egui` interop) where pixel storage genuinely differs, but standardize 8-bit RGBA image buffers and golden pixel-diff helpers (`diff_rgba8` with explicit `compare_alpha: bool` and dimension-mismatch error) in `platform/mediaio` (or a tiny `foundation` image-view helper) and reuse it across `gpu`, `vector2d`, `text`, and `editor-shell`.
- **Migration effort:** M, introduce shared RGBA diff/view helper and migrate 3–5 crates + tests.
- **Risk:** medium, changing `text`'s `diff_images` to check alpha could surface latent alpha differences in existing text golden tests unless opt-in.
- **Crosses slice boundaries:** yes; `platform/mediaio::Image`, `domains/media/compositor::ImageRgba`, `host/studio/examples/ui_yardstick/pictures.rs`.
- **Replacement-plan overlap:** none.

### D18: 2D sRGB-aware mipmap downsampling
- **Job:** Generating a full mipmap pyramid by repeatedly box-filtering 2×2 texel blocks in linear light and re-encoding sRGB color channels.
- **Implementations:**
  - A: `platform/picture-blocks/src/pack.rs:362-430` (`smaller`, `halved_on`, `halved_2x2`) — Supports arbitrary even/odd sizes, LUT-accelerated sRGB<->linear 2×2 averaging (`linear_q` + 14-bit `srgb` LUT), SIMD/scalar paths, and parallel row bands via `threads::Pool`.
  - B: `platform/gpu/src/scene/texture.rs:178-252` (`Texture::mips`) — Power-of-two 2×2 downsampling converting sRGB via `powf(2.4)` / `powf(1.0 / 2.4)` per texel, plus joint normal-map Toksvig/GGX roughness variance folding for procedural detail maps.
  - C: `platform/gpu/src/scene/bounce/swatch.rs:91+` (`Swatch::new`) — Separate mip chain builder over `Small` linear textures for GI swatches, with its own `encoded()` sRGB quantizer (`swatch.rs:76`).
- **How they differ:** A is heavily optimized (LUTs, SIMD, multithreaded, non-power-of-two) and handles `Kind::Color` (sRGB) vs `Kind::Numbers` (linear). B recomputes `powf` per pixel on the CPU (slow) to couple albedo downsampling with normal-spread roughness adjustment. C builds a standalone linear-to-sRGB mip chain for GI color swatches.
- **Pros/cons:** A: fastest, most general, already depended on by `platform/gpu` (`platform/gpu/Cargo.toml:14`); B: couples albedo and detail-normal variance cleanly, but duplicates sRGB box-filtering slowly; C: tiny bespoke mip builder duplicating sRGB encoding.
- **Recommended winner and why:** Standardize generic color/linear mipmap generation on `platform/picture-blocks/src/pack.rs` (`smaller`/`halved_on`), exposing a public helper for `gpu` (`Swatch::new` and `Texture::mips` albedo chain), while keeping only the normal-variance roughness calculation specific to `gpu/src/scene/texture.rs`.
- **Migration effort:** S, expose `picture_blocks::smaller` (already `pub` at `pack.rs:362`) and call it from `gpu/src/scene/{texture,bounce/swatch}.rs`.
- **Risk:** low, `picture-blocks` is already a direct dependency of `platform/gpu`.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** `R08` (`ctt-bc7f`) / `R03` (`basisu`), R5 texture pipeline.

### D19: Node-graph data models, DAG validation & cycle detection
- **Job:** Representing typed nodes, named input/output ports, directed wires/edges, dynamic parameter `Value`s, cycle rejection on connection, and topological traversal.
- **Implementations:**
  - A: `platform/nodegraph/src/{graph.rs, value.rs, eval.rs, autolayout.rs}` (`Graph`, `NodeId`, `Edge`, `PortDesc`, `Value`, `Evaluator` with CSR storage, epoch dirty cones, early cutoff, and cycle breaking in `autolayout.rs:292`) — Used by `desktop-studio`, `block-sim`, `compositor`, `material-screen`, `graph-screen`.
  - B: `platform/materials/src/{def.rs, edit.rs, compile.rs}` (`MaterialDef`, `Node`, `Wire`, `Value::{Number, Numbers, Text}`, `edit.rs:20` `leads_to` iterative DFS cycle check, `compile.rs` reverse-DFS WGSL code generation) — Used by `gpu`, `material-screen`, `game-editor`, `game-runtime`, `level-screen`, `project-screen`.
  - C: `platform/animation-core/src/{graph_def.rs, graph_edit.rs, graph.rs}` (`GraphDef`, `MachineDef`, `MotionDef`, `Part`, string-keyed cross-references, `graph_edit.rs` rename/delete integrity) — Used by `graph-screen`, `game-runtime`, `studio`.
- **How they differ:** A is a general-purpose lazy dataflow DAG evaluator with numeric `NodeId`s, dynamic `KindRegistry`, Wasm sandboxing, and custom text persistence (`schema=1`). B is a shader-graph AST (nodes store incoming `BTreeMap<String, Wire>`, compiles to WGSL strings rather than evaluating on CPU, persists as `foundation::json_form`). C is a state-machine + blend-tree graph (deliberately allows cycles between states) referenced by string names. Notably, `domains/game/material-screen` and `domains/game/graph-screen` depend on **both** `nodegraph` AND `materials`/`animation-core`!
- **Pros/cons:** A: rich visual-editing/evaluation/layout engine (`view.rs`, `autolayout.rs`, `history.rs`), but its `Value` lacks vector/color types (`[f32; 2..4]`) needed by materials; B: clean, compact, WGSL-focused, JSON-serialized, but reimplements node IDs, wiring, cycle checking, and validation; C: genuinely cyclic state machine + blend tree, so a pure DAG model does not fit state transitions.
- **Recommended winner and why:** Keep `animation-core::GraphDef` distinct (state machines are cyclic by design) and keep `materials::compile` distinct (WGSL codegen), **but** clarify the boundary between `nodegraph` and `materials`: either let `materials` reuse `nodegraph`'s graph/editor/autolayout infrastructure (or extract a small shared DAG/cycle/port-wiring helper) so `material-screen` doesn't bridge two parallel node/wire representations.
- **Migration effort:** M, extract shared DAG/cycle/topo utilities or align `materials` authoring with `nodegraph` view/layout types.
- **Risk:** medium, `materials` JSON format (`MATERIAL_FORMAT = "material"`, v1) and `nodegraph` canonical text format (`SCHEMA = 1`) both have golden/compatibility tests.
- **Crosses slice boundaries:** yes; `domains/game/material-screen`, `domains/game/graph-screen`, `domains/media/compositor`, `domains/sim/block-sim`.
- **Replacement-plan overlap:** `R57` (`wasmi`, `keep-for-now`, P2/H4 in `nodegraph`).

### D20: Persistence & serialization formats (JSON, `json_form`, `serde_json`, custom text)
- **Job:** Serializing and deserializing structured documents, graphs, timelines, layouts, themes, clips, and tables to/from human-readable files with schema versioning and validation.
- **Implementations:**
  - A (`foundation::json_form` declarative schema — recommended in Forge): `platform/materials/src/file.rs:5-6`, `platform/sequence/src/file.rs:3-4`, `platform/words/src/table.rs:5-6` & `written.rs:5-6` — Declarative `Form`/`Record`/`Fields` + self-describing schema (`describe()`) over `foundation::json`.
  - B (manual `foundation::json::JsonValue` parsing): `platform/animation-core/src/graph_def.rs:7` (~1200 lines of hand-written `JsonValue` traversal), `platform/ui/src/document.rs:13`, `platform/animation-core/src/gltf_import.rs:7` (glTF is inherently external JSON).
  - C (`serde` + `serde_json`): `platform/ui/src/controls/dock.rs:459-467`, `platform/ui/src/controls/dock/layout.rs:7`, `platform/ui/src/controls/curve.rs:69, 101`, `platform/ui/tests/dock.rs:168` — Pulls `serde` and `serde_json` directly into `platform/ui/Cargo.toml:18-19`.
  - D (bespoke line-based / TSV / `key=value` `schema=1` text parsers): `platform/editor-shell/src/layout_file.rs:54`, `platform/editor-shell/src/theme.rs:1`, `platform/nodegraph/src/format.rs:1`, `platform/timeline/src/format.rs:1` (TSV), `platform/animation-core/src/clip.rs` (`format=1` key=value text), `platform/vector2d/src/scene.rs` (`schema=1` display list).
- **How they differ:** Four completely different serialization ecosystems with different escaping rules, error reporting, forward-compatibility behavior, and tooling support. Notably, `platform/ui` uses **both** `foundation::json` (`document.rs`) AND `serde_json` (`controls/dock.rs`) in the same crate!
- **Pros/cons:** A (`foundation::json_form`): zero external crates, self-documenting schemas (`describe()`), concise, deterministic pretty JSON; B: verbose and error-prone compared to A; C: convenient derive macros, but explicitly slated for replacement (`R42`/`R43`); D: zero-dep and compact, but every crate invents its own bespoke escaping/line-ending/versioning parser (`text_allowed`, tab-splitting, `\r` rejection).
- **Recommended winner and why:** Standardize Forge-authored text persistence on `foundation::json` + `foundation::json_form` (A). Migrate `platform/ui/src/controls/{dock,curve}.rs` off `serde_json` first (eliminating dual JSON stacks inside `studio-ui`), migrate `animation-core/src/graph_def.rs` from manual `JsonValue` to `json_form`, and keep legacy `schema=1` text readers only where existing saved files or C-ABI goldens require backward compatibility.
- **Migration effort:** L overall (S for `platform/ui` `dock`/`curve` migration; M each for `graph_def`, `timeline`, `nodegraph`, `editor-shell`).
- **Risk:** high across all formats due to golden fixtures and saved-workspace compatibility; low for isolating `platform/ui`'s `dock` JSON (wire format can stay byte-for-byte compatible JSON!).
- **Crosses slice boundaries:** yes; `core/foundation/src/{json,json_form}.rs`, `platform/model-import` (the other `serde_json` consumer in `R43`), and `host/*`.
- **Replacement-plan overlap:** `R42` (`serde`, `replace-in-house`, P3/RW3, U3/D07) and `R43` (`serde_json`, `replace-in-house`, P2/RW2, D24/foundation JSON).

### D21: Atomic file write (write-temp + rename)
- **Job:** Writing files atomically so crashes or concurrent writers never leave half-written/corrupted files on disk.
- **Implementations:**
  - A: `platform/ui/src/document.rs:556-572` (`pub fn write`) — Uses `<file>.<pid>.tmp`, calls `out.sync_all()`, then `fs::rename`, cleaning up on error. **Bug risk:** PID-only temp name races if two threads in the same process save the same path concurrently.
  - B: `platform/gpu/src/pipelines.rs:169-179` — Uses `AtomicU64` counter + PID (`format!("{}.{}.{next}", self.file.display(), pid)`), writes without `sync_all()`, renames, cleans up on error. **Bug risk:** formatting via `.display()` corrupts non-UTF-8 `OsStr` paths.
  - C: `platform/picture-blocks/src/store.rs:676-687` (`fn write`) — Uses `AtomicU64` counter + PID via `path.with_extension(format!("{pid}-{turn}.new"))`, writes scatter-gather slices without `sync_all()`, renames, cleans up on error. **Bug risk:** `with_extension` clobbers the original extension so two files `foo.a` and `foo.b` collide if written simultaneously with the same counter (mitigated by static counter, but brittle).
  - D (cross-slice): `core/asset-db/src/store.rs::atomic_write_file` and `core/live-link/src/level_document.rs:1411` (another copy of A's `.tmp` + `rename` pattern).
- **How they differ:** Every copy invents slightly different temp-filename construction, durability (`sync_all` vs none), non-UTF-8 path handling (`OsString` vs `Display`), and error-cleanup logic.
- **Pros/cons:** A: durable (`sync_all`) and preserves non-UTF-8 `OsString`, but lacks a per-call sequence counter; B/C: thread-safe unique counter, skip `sync_all` (fine for caches, risky for user documents), but fragile path manipulation.
- **Recommended winner and why:** Promote one canonical `atomic_write` (with `durable: bool` / `sync_all` option, `OsString` suffix `.<pid>.<counter>.tmp`, and cleanup-on-drop) into `core/foundation` (alongside `core/foundation/src/free_file.rs`), and replace A, B, C, and cross-slice `asset-db`/`live-link` copies.
- **Migration effort:** S, ~40 lines in `core/foundation` + 5 trivial caller replacements.
- **Risk:** low, straightforward drop-in replacement that fixes real path/concurrency edge cases.
- **Crosses slice boundaries:** yes; `core/foundation`, `core/asset-db`, `core/live-link`.
- **Replacement-plan overlap:** none.

### D22: FNV-1a 64-bit hashing, Base64 decoding & deterministic PRNGs
- **Job:** Computing deterministic 64-bit FNV-1a checksums, decoding Base64 payloads, and generating deterministic pseudo-random test/procedural streams.
- **Implementations:**
  - A (canonical): `core/foundation/src/hash.rs:32-110` (`FNV1A64_OFFSET`, `fnv1a64`, `fnv1a64_update`, `Fnv1a64Hasher` — already adopted by `timeline/examples/scrub_bench.rs:9` and `nodegraph/examples/nodegraph_r10_bench.rs:15`), `core/foundation/src/base64_codec.rs:226` (`decode`), `core/foundation/src/rng.rs:5,36` (`SplitMix64`, `Rng` — adopted by `viewport-tools/tests/{camera,gizmo}.rs`).
  - B (duplicate FNV-1a): `platform/gpu/src/reference.rs:18` (`pub fn fnv1a64`), `platform/editor-shell/src/paint.rs:61` (`Framebuffer::hash_fnv1a64`), plus 4 example benchmarks: `platform/color/examples/color_bench.rs:13`, `platform/text/examples/text_bench.rs:17-26`, `platform/picture-blocks/examples/blocks_bench.rs:17`, `platform/vector2d/examples/vector_bench.rs:13-22`.
  - C (duplicate Base64): `platform/animation-core/src/gltf_import.rs:53-77` (`fn decode_base64`) — Hand-rolled decoder inside a crate that already depends on `foundation`; silently ignores invalid padding and trailing non-zero bits, unlike `foundation::base64_codec::decode`.
  - D (duplicate PRNG): `platform/text/src/doc.rs:139` (inline `splitmix64` in library code!), plus ad-hoc LCG/xorshift PRNGs in `platform/animation-core/tests/animation.rs:73`, `platform/text/tests/edit_distance.rs:8`, `platform/text/examples/textcheck/scroll.rs:216`, `platform/editor-shell/tests/{layout_undo,modes}.rs`, `platform/editor-shell/examples/{layout_roundtrip,common/demo_panels}.rs`, `platform/nodegraph/tests/{editor,oracle}.rs`, `platform/color/tests/delta_e.rs:17`.
- **How they differ:** B copies the identical FNV-1a loop 6+ times (`gpu::reference::fnv1a64` even re-exports it publicly despite `gpu` depending on `foundation`); C is strictly weaker than `foundation::base64_codec::decode` on malformed Base64 data URIs; D splits RNG streams across SplitMix64, Knuth LCG, and xorshift64.
- **Pros/cons:** A (`foundation`): single audited, zero-dep implementation; B/C/D: unnecessary copy-paste maintenance and weaker Base64 validation in `gltf_import.rs`.
- **Recommended winner and why:** Standardize on `core/foundation::{hash, base64_codec, rng}`. Immediately replace `gpu::reference::fnv1a64` (re-export `foundation::hash::fnv1a64` to preserve API), `animation-core/src/gltf_import.rs::decode_base64`, and benchmark FNV-1a copies (`color`, `picture-blocks`, `vector2d` already depend on `foundation`). Note: `platform/text` and `platform/editor-shell` currently omit `foundation` from `Cargo.toml`; adding `foundation` (per layer rules) unlocks cleanup there too.
- **Migration effort:** S, ~1–2 lines per call site.
- **Risk:** low; note that replacing test PRNGs should preserve fixed seeds or keep test-specific generators only where golden expectations depend on a specific LCG sequence.
- **Crosses slice boundaries:** yes; `core/foundation`.
- **Replacement-plan overlap:** none.

### D23: System locale / preferred UI language detection
- **Job:** Querying the operating system's preferred UI language(s) for localization and CJK font-variant selection.
- **Implementations:**
  - A: `platform/window-input/src/locale.rs:4-110` (`pub fn languages() -> Vec<String>`) — Cross-platform: uses `GetUserPreferredUILanguages` on Windows, `defaults read -g AppleLanguages` on macOS, and gettext-compliant `LANGUAGE` + `LC_ALL`/`LC_MESSAGES`/`LANG` (filtering `C`/`POSIX`) on Linux/Unix.
  - B: `platform/ui/src/fonts.rs:256-263` (`fn system_language() -> String`) — Reads only `["LC_ALL", "LC_CTYPE", "LANG"]` environment variables and lowercases the first non-empty one; used by `preferred_cjk_face` (`fonts.rs:245`) to pick JP/KR/SC/TC/HK faces inside Noto/Source Han `.ttc` font collections.
- **How they differ:** `platform/ui` (`studio-ui`) **already depends on `window-input`** (`platform/ui/Cargo.toml:22`), yet `fonts.rs` ignores `window_input::locale::languages()`. Consequently, B fails completely on Windows (where `LC_ALL`/`LANG` are unset), defaulting every Japanese, Korean, and Traditional-Chinese Windows user to Simplified Chinese (`index = 2`) for unified Han ideographs, and ignores `LANGUAGE` / `C.UTF-8` filtering on Linux. Also B checks `zh_hk`/`zh_tw` with underscores while Windows returns hyphenated BCP-47 tags (`zh-HK`, `zh-TW`), which `words::Language` normalizes.
- **Pros/cons:** A: correct on Windows, macOS, and Linux with unit tests; B: Unix-env-only bug that degrades CJK typography on Windows.
- **Recommended winner and why:** `platform/window-input/src/locale.rs::languages` (normalizing `-`/`_` when matching `ja`/`ko`/`zh-hk`/`zh-tw` in `ui/src/fonts.rs`).
- **Migration effort:** S, ~10 lines in `platform/ui/src/fonts.rs`.
- **Risk:** low, directly fixes a real Windows CJK font-selection bug.
- **Crosses slice boundaries:** no (`window-input` and `ui` are both in this slice; `platform/words/src/language.rs` handles BCP-47 normalization).
- **Replacement-plan overlap:** `A06` (`Unicode CLDR`, `platform/words`, G7) / U4.

### D24: GPU texture readback & `COPY_BYTES_PER_ROW_ALIGNMENT` boilerplate
- **Job:** Allocating a `COPY_DST | MAP_READ` staging buffer padded to `wgpu::COPY_BYTES_PER_ROW_ALIGNMENT` (256 bytes), copying a texture into it, polling/mapping synchronously, and stripping row padding into tightly packed RGBA8 bytes (plus BGRA swizzle when needed).
- **Implementations:**
  - A: `platform/gpu/src/presenter.rs:725-775` (`FrameReadback::encode` / `read`) — `pub(crate)` reusable helper with buffer-size limit validation, padding strip, and BGRA->RGBA swizzle.
  - B: `platform/gpu/src/lib.rs:1619-1690` — Inline padded readback in `GpuDevice` triangle/offscreen path.
  - C: `platform/gpu/src/scene/capture.rs:94-175` — Persistent `Target` texture + `readback` buffer + inline row-unpad loop.
  - D: `platform/gpu/src/scene/surroundings.rs:706-740` & `platform/gpu/src/scene/wide.rs:512-540` — Two more inline `next_multiple_of(COPY_BYTES_PER_ROW_ALIGNMENT)` staging upload/readback paths.
  - E: `platform/ui/src/gpu_output.rs:224-260` — Inline `COPY_BYTES_PER_ROW_ALIGNMENT` staging buffer + `mpsc::channel` + `device.poll(Wait)` + row-unpad loop inside `studio-ui` (which depends on `gpu`!).
  - Related manifest clutter: `platform/vector2d/Cargo.toml:12` declares a direct `pollster = { workspace = true }` dependency (listed in `REPLACEMENT-PLAN.md` `R28` as one of 6 direct `pollster` consumers), yet `platform/vector2d` has **zero** `pollster::` calls in its Rust code (`gpu_render.rs` uses `gpu::shared_context()` and `mpsc::channel` + `device.poll`).
- **How they differ:** A validates `max_buffer_size` and handles BGRA swizzle; E omits `max_buffer_size` checks and reimplements the `mpsc`+`device.poll` map dance (`GpuDevice::map_readback` already exists in `gpu`!); C keeps a reusable buffer across frames (good for repeated capture) while A allocates per readback.
- **Pros/cons:** A: clean, checked, handles BGRA, but currently `pub(crate)` and allocates a fresh staging buffer every call; B–E: repeated low-level `wgpu` staging/unpadding boilerplate where off-by-one pitch bugs frequently hide.
- **Recommended winner and why:** Make `FrameReadback` (extended with an optional reusable staging buffer) `pub` in `platform/gpu` and use it across `gpu/src/{lib,scene/capture,scene/surroundings}.rs` and `platform/ui/src/gpu_output.rs`. Also remove the unused direct `pollster` edge from `platform/vector2d/Cargo.toml` (and `vector2d/tests/structure.rs:4`).
- **Migration effort:** S, ~100 lines refactored across `gpu` and `ui/src/gpu_output.rs`, plus 2 lines in `vector2d`.
- **Risk:** low, covered by `gpu/tests/presenter_offscreen.rs`, `gpu/tests/scene.rs`, and `ui/tests/gpu.rs`.
- **Crosses slice boundaries:** yes; `domains/render/*` and `domains/image/raster` also do `wgpu` readbacks and depend on `gpu`.
- **Replacement-plan overlap:** `R28` (`pollster`, `replace-in-house`, P2/G1 — removing unused `pollster` from `vector2d` reduces direct consumers from 6 to 5) and `R58` (`wgpu`, `keep-for-now`).

### D25: C-ABI handle tables, error-code polarity & Rust error styles
- **Job:** (1) Exposing safe `extern "C"` FFI boundaries with panic guards, handle validation, and status codes; (2) reporting structured errors in public Rust APIs across the platform layer.
- **Implementations:**
  - A (C-ABI generation-tagged table, negative errors): `platform/timeline/src/capi.rs:25-44` (`TL_OK = 0`, `TL_ERR_* = -1..-15`, `MAX_HANDLES = 4096`) and `platform/nodegraph/src/capi.rs:22-45` (`NG_OK = 0`, `NG_ERR_* = -1..-13`, `MAX_HANDLES = 4096`, thread-local last error, `NODEGRAPH_ABI_VERSION = 1`).
  - B (C-ABI `HashMap` opaque pointers, negative errors): `platform/text/src/ffi.rs:10-45` (`TEXT_OK = 0`, `TEXT_ERR_* = -1..-7`, `TEXT_ERR_PANIC = -99`, `Mutex<HashMap>` handle table, no ABI version constant).
  - C (C-ABI **positive** errors): `platform/vector2d/src/ffi.rs:9-15` (`V2D_OK = 0`, `V2D_ERR_NULL = 1 .. V2D_ERR_INTERNAL = 6`) — Opposite sign polarity from every other C-ABI crate in Forge!
  - D (C-ABI plugin vtable, negative errors): `platform/editor-shell/src/plugin_abi.rs:6-15` (`BS_ABI_MAJOR`/`MINOR`, `BS_OK = 0`, `BS_ERR_* = -1..-5`).
  - E (Rust error style split): Roughly half the slice uses typed `pub enum *Error` implementing `Display` + `std::error::Error` (`color`: 10 enums, `text`: 7, `timeline`: 8, `nodegraph`: 11, `vector2d`: 10, `editor-shell`: 13, `animation-core`: 8; note `timeline::FormatError` and `nodegraph::FormatError` print `{self:?}` in `Display`), while the newer studio/game-facing crates use raw `Result<T, String>` (`materials`: 0 enums / 24 `Result<_, String>` + custom `Fault` struct in `compile.rs:20`, `sequence`: 0 / 13, `words`: 0 / 28, `picture-blocks`: 0 / 14, `clip-pack`: 0 / 1, `ui`: 1 / 42, `window-input`: 3 / 41, `gpu`: 1 enum `GpuError` mixed with 68 `Result<_, String>` sites).
- **How they differ:** Callers binding multiple Forge `cdylib`s from C/Python/ctypes (`text`, `timeline`, `nodegraph`, `vector2d`) must remember `rc < 0` vs `rc != 0` / `rc > 0`, different panic codes (`-11`, `-13`, `-99`, `6`), and different handle-lifecycle guarantees. In Rust, mixing typed error enums (some with `{self:?}` `Display`) and unmatchable `String` errors prevents callers from programmatically handling specific failure modes (e.g., missing file vs corrupt data vs device lost).
- **Pros/cons:** Generation-tagged handle tables (`timeline`/`nodegraph`) prevent ABA use-after-free bugs that naive integer/pointer maps miss; negative error codes match POSIX/C conventions and leave positive values available for counts/lengths. Typed Rust error enums enable exhaustive matching and `Error::source()` chaining, whereas `Result<_, String>` is terse to author but forces fragile string-matching in callers and tests.
- **Recommended winner and why:** Standardize C-ABI boundaries on the `nodegraph`/`timeline` pattern (generation-tagged handle table, `0` = OK, negative error codes, `ABI_VERSION` query, `catch_unwind` guard) and fix `vector2d/src/ffi.rs` error polarity before stabilizing public C headers. For Rust public APIs, standardize on crate-level typed `enum *Error` (human-readable `Display` + `std::error::Error`) for recoverable/matchable boundaries, reserving `Result<_, String>` only for purely human-displayed diagnostic messages if desired (proposing any workspace-wide rule to Lazlo first).
- **Migration effort:** M, flipping `vector2d` FFI error codes and updating `include/vector2d.h` is S; harmonizing `Result<_, String>` crates to typed error enums is M–L and should be done incrementally at crate boundaries.
- **Risk:** medium, changing C-ABI error codes in `vector2d/include/vector2d.h` is a breaking ABI change for any external C/ctypes consumer (verify before cutting).
- **Crosses slice boundaries:** yes; `core/*` and `domains/*` exhibit the same `enum *Error` vs `Result<_, String>` split.
- **Replacement-plan overlap:** none.

## Notes
- **Two-stack root cause:** Many of the largest duplications in this slice (D01, D02, D03, D04, D05, D06, D11, D20) trace directly to the coexistence of the `host/desktop-studio` stack (`editor-shell`, `timeline`, `nodegraph`, `vector2d`, `DesktopWindow`) and the `host/studio` + `domains/game/*-screen` stack (`studio-ui`/`egui`, `sequence`, `materials`, `viewport-tools`, `UiWindow`). Clarifying the long-term convergence plan between `host/desktop-studio` and `host/studio` (covered by the host slice) will determine whether `editor-shell` should be migrated onto `foundation`/`window-input`/`viewport-tools` or retired outright.
- **Other slices to cross-check:**
  - **Core slice (`core/*`):** `core/foundation/src/undo.rs` (generalizing error/lifetime to eliminate `nodegraph/src/history.rs`'s `Ledger` adapter), `core/foundation/src/plugin.rs` vs `editor-shell/src/plugin*.rs`, and promoting `core/asset-db/src/store.rs::atomic_write_file` into `core/foundation` (shared with `live-link`, `ui`, `gpu`, `picture-blocks`).
  - **Media / Image / Render slices (`platform/mediaio`, `domains/image/*`, `domains/render/*`):** Direct `png` crate usage (`R27`) in `studio-ui`, `texture-author`, `studio-render`, `compositor`, and `host/studio`; duplicated `wgpu` readback helpers; duplicated WGSL sRGB/tonemap snippets across `platform/gpu/shaders/` and `domains/render/`.
  - **Game-UI slice (`platform/game-ui`):** Worth checking against `platform/ui` (`studio-ui`) and `platform/gpu/src/flat.rs` (`FlatRenderer` + `Letters` glyph atlas) for layout (`taffy`, `R45`), font/text rendering, and 2D widget overlap.
  - **Native-build / Broadsword slice:** `platform/color/native/build_bridge.py:29` implements its own `parse_flat_toml` alongside `core/foundation/src/flat_toml.rs` and Broadsword's native staging scripts; worth auditing together with all other native SDK build/discovery scripts.
- **Verified non-duplications (checked and intentionally excluded):**
  - `platform/color/src/hash.rs` is a clean 1-line re-export of `foundation::sha256` (no duplication).
  - `platform/vector2d/src/gpu_render.rs` properly reuses `gpu::shared_context()` and `gpu::compute_pipeline()` rather than creating its own `wgpu::Instance` (though its `Cargo.toml` still carries an unused `pollster` dependency, noted in D24).
  - `platform/clip-pack` wraps vendored C++ ACL/RTM (`V03`/`V04`) and is the sole animation-compression backend used by `platform/animation-core` (no competing compressor in the slice).
  - `platform/gpu/src/compute_rt.rs` and `platform/gpu/src/ray_query.rs` are layered cleanly (`compute_rt` re-exports and builds on `ray_query`, not duplicating it).
  - Threading in the slice is already well-standardized on `core/threads` (`threads::Pool`, `threads::spawn_beside`, `threads::each`, `threads::scope`); the only raw `std::thread` spawns in `src/` are legitimately isolated OS/process boundaries (`platform/editor-shell/src/plugin.rs:111` subprocess pipe reader, `platform/window-input/src/linux/sdl3.rs:975` SDL3 thread).
