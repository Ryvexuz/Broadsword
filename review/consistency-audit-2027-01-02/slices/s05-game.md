# Slice s05-game: Forge domains: game
Audited commit: forge b72d6b27 / broadsword main. Scope: all 16 crates under `domains/game/` (`crash-race`, `decal-screen`, `effect-screen`, `game-editor`, `game-runtime`, `graph-screen`, `level-screen`, `material-screen`, `menu-screen`, `mind-screen`, `preview-stage`, `project-screen`, `script-screen`, `sequence-screen`, `sound-screen`, `words-screen`), ~237k lines of Rust across `src/`, `tests/`, and `examples/`. Number of duplications found: 22.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | Dual game runtime, window & HUD stacks (`PlayableGame` vs `world::Game`) | 2 | `game-runtime/src/world/` (`world::Game`) | L | high | yes (`host/desktop-studio`) | high |
| D02 | Dual level editor, scene format, VFX, streaming & PIE stacks (`SceneEditor`/`Habit` vs `LevelEditor`/`Session`) | 2 | `level_edit`/`session` + `platform/{vfx,game-script}` | L | high | yes (`host/desktop-studio`) | high |
| D03 | Four portable game package formats & two player binaries | 4 | `BSGAMEPKG 2` (`world/package.rs`) + `broadsword-game` | L | high | yes (`host/desktop-studio`) | high |
| D04 | Two physics facades + duplicated terrain heightfield sampler | 2 | `world/bodies.rs` (`platform/game-physics`) | M | med | yes (`platform/bodies`, `platform/game-physics`) | high |
| D05 | Two navigation/pathfinding systems (`NavGrid` vs `world/walk`) | 2 | `world/walk` (`platform/navigation`) | M | med | yes (`platform/navigation`, `host/desktop-studio`) | med |
| D06 | Three multiplayer & state-replication protocols | 3 | `world/net` (general) + keep `crash-race/src/net` (lockstep) | M | med | yes (`platform/game-net`, `host/desktop-studio`) | med |
| D07 | Three deterministic input recording / replay formats | 3 | `world/rehearse.rs` (general); retire `InputTape`/`controls.txt` with D01/D03 | M | med | yes (`host/desktop-studio`) | med |
| D08 | Two audio engines, split Windows output backend & duplicated async opener | 2 | `world/speaker.rs` (`platform/game-audio`) + shared async open helper | M | med | yes (`platform/game-audio`, `platform/audio-device`, `core/live-link`) | high |
| D09 | Nine hand-rolled atomic file-write implementations | 9 | Shared `foundation::io::write_atomic` (based on `habit/project.rs` + `crash-race/src/save.rs`) | S | low | yes (`core/foundation`, `platform/ui`, `core/live-link`) | high |
| D10 | Two background-thread spawning patterns (`threads::spawn_beside` vs `std::thread::spawn`) | 2 | `threads::spawn_beside` | S | low | yes (`core/threads`) | high |
| D11 | Three path canonicalization & Windows `\\?\` stripping patterns | 3 | `foundation::path::canonicalize` / `Canonical::canonical` | S | low | yes (`core/foundation`, `core/asset-db`) | high |
| D12 | Multiple image decoding pipelines (`image` crate + hand-rolled DDS vs `mediaio`/`picture-blocks`) | 2 | `platform/mediaio` + `platform/picture-blocks` | M | med | yes (`platform/mediaio`, `platform/picture-blocks`, `platform/model-import`, `domains/render`) | high |
| D13 | Three competing background file-loading / mtime-watching caches | 3 | Unified configurable `studio_ui::loading::Library` (worker + optional LRU/stamp) | M | med | yes (`platform/ui`, `core/asset-db`) | med |
| D14 | Parallel code editor & custom document/undo stack (`script-screen` vs `code-editor` & `studio_ui::Document`) | 3 | Keep `script-screen` lightweight for ≤1 MiB Luau, or extract shared text-buffer/undo to `platform/` | L | med | yes (`domains/dev/code-editor`, `platform/ui`) | med |
| D15 | Three overlapping lap & sector timers inside `crash-race` | 3 | Consolidate on `track::LapTimer` (geometry) + unified sector/best tracker | M | med | no | high |
| D16 | Two competing ghost-lap delta implementations inside `crash-race` | 2 | `ghost_delta::GhostLap` (extended with ms/arc adapter if needed) | S | low | no | med |
| D17 | Divergent error-handling conventions (typed error enums vs untyped `Result<_, String>`) | 2 | Typed error enums in library/domain APIs; `String` only at UI toast/CLI edges | L | low | yes (workspace-wide) | med |
| D18 | Inconsistent hashing & hex-encoding helpers (`foundation` vs `asset_db` vs `DefaultHasher` + manual hex) | 4 | `foundation::hash::Fnv1a64Hasher` & `foundation::sha256::{sha256_hex, bytes_to_hex}` | S | low | yes (`core/foundation`, `core/asset-db`, `core/reflect`) | med |
| D19 | Raw `[f32; 3]`/`[f64; 2]` vector aliases & hand-rolled vector math alongside `foundation::vec` | 2 | `foundation::vec::{Vec3, DVec3, DVec2}` | S | low | yes (`core/foundation`) | med |
| D20 | 25+ copy-pasted test temp-dir structs & repeated screenshot/pixel-diff helpers | 3 | Shared test scratch helper over `CARGO_TARGET_TMPDIR` / `foundation::native::resolve_scratch_dir` + shared `studio_ui::harness` screenshot helper | S | low | yes (`core/foundation`, `platform/ui`) | med |
| D21 | Bespoke line-based config/data parsers vs `foundation::flat_toml` / `foundation::json` | 2 | `foundation::flat_toml` / `foundation::json` for new configs; keep strict `crash-race` formats on purpose | M | low | yes (`core/foundation`) | low |
| D22 | Split `rust-version` pinning across `domains/game/*/Cargo.toml` (`"1.95"` vs workspace `"1.89"`) | 2 | Single workspace `rust-version` (or explicit `studio-ui` MSRV bump in root `Cargo.toml`) | S | low | yes (`Cargo.toml`, `platform/ui`, `host/studio`) | low |

## Findings

### D01: Dual game runtime, window & HUD stacks (`PlayableGame` vs `world::Game`)
- **Job:** Run the fixed-timestep game loop, manage entities/camera/input, render frames in an OS window with GPU device-loss recovery, and draw an in-game HUD.
- **Implementations:**
  - A: `domains/game/game-runtime/src/lib.rs:162-486` (`GameRuntime`, `RuntimeEntity`), `domains/game/game-runtime/src/play.rs:1-3594` (`PlayableGame`), `domains/game/game-runtime/src/play/hud.rs:1-825` (5×7 bitmap CPU HUD on BGRA buffer), `domains/game/game-runtime/src/play/raster.rs` (CPU software rasterizer), `domains/game/game-runtime/src/play/gpu/mod.rs:42` & `domains/game/game-runtime/src/play/gpu/display.rs:44-150` (`GameScene` + `Display`), `domains/game/game-runtime/src/win32_game.rs:1-567` (`Win32GameWindow`, hardcoded `InputState`).
  - B: `domains/game/game-runtime/src/world/game.rs:111-994` (`world::Game`), `domains/game/game-runtime/src/world/state.rs` (`World`), `domains/game/game-runtime/src/world/show.rs` (`Show` GPU scene sync), `domains/game/game-runtime/src/world/screen.rs` + `overlay.rs` (`platform/game-ui` HUD), `domains/game/game-runtime/src/world/window.rs:1-255` (`Display`), `domains/game/game-runtime/src/world/input.rs:1-1163` (`input.toml` action map).
- **How they differ:** A is the earlier Node 4.1 runner built around hardcoded crystal-collecting gameplay, `adaptive-geom` Cluster DAG, BGRA CPU rasterizer + optional `SceneWindow` GPU adapter, hardcoded WASD/gamepad `InputState`, and a 5×7 pixel HUD. B is the general data-driven engine (`BSLEVEL 2`, Luau scripts, `game-physics`, `navigation`, `game-audio`, `vfx`, `sequence`, `game-ui`, `words`, `game-net`). Even low-level window glue (`NativeWindowHandle -> NativeSurfaceTarget` match, `SceneWindow::open`, and 30 s `RELAPSE` GPU-loss recovery) is duplicated nearly verbatim between `play/gpu/display.rs:70-148` and `world/window.rs:180-254`.
- **Pros/cons:** A: has a zero-GPU CPU software rasterizer fallback (`play/raster.rs`) and powers legacy `desktop-studio` smoke/Habit flows, but is completely separate from the production `world` engine and adds ~8,000+ lines of parallel runtime surface. B: full-featured, scriptable, data-driven, and actively used by Studio's `level-screen` and example games (`ferry`, `foundry`, `skid_yard`, etc.), but currently requires a GPU (`world/window.rs:174`).
- **Recommended winner and why:** `world::Game` (`domains/game/game-runtime/src/world/`). It is the real engine architecture; once `host/desktop-studio` migrates off `PlayableGame`/`GameRuntime`, A can be retired (and the shared `DesktopWindow -> SceneWindow` + `RELAPSE` recovery helper should be deduplicated immediately into one helper).
- **Migration effort:** L — requires migrating `host/desktop-studio` (`game_bundle_bridge.rs`, `game_preview/study.rs`, `habit_editor.rs`) and `broadsword-game` legacy CLI flags (`--campaign`, `--smoke-frames`) to `world::Game`, then removing A.
- **Risk:** high — `desktop-studio` tests (`game_bundle_bridge.rs`, `game_journey_matrix.rs`, `live_level_bundle.rs`, `habit_*`) depend directly on `GameRuntime` and `PlayableGame`.
- **Crosses slice boundaries:** yes — `host/desktop-studio` (`src/game_bundle_bridge.rs`, `src/game_preview/study.rs`, `src/habit_editor.rs`, `tests/game/*`).
- **Replacement-plan overlap:** none directly (internal architecture transition).

### D02: Dual level editor, scene format, VFX, streaming & PIE stacks (`SceneEditor`/`Habit` vs `LevelEditor`/`Session`)
- **Job:** Author hierarchical scenes/levels with undo/redo, prefabs, terrain sculpting, scripting, VFX emitters, spatial streaming, save/load, and Play-In-Editor (PIE).
- **Implementations:**
  - A: `domains/game/game-editor/src/lib.rs:44-1013` (`SceneEditor` with whole-`BTreeMap` snapshot undo stacks, `SceneNode`, `PrefabTemplate`, `PieSession`, `ScriptGraph`/`ScriptOp` visual DAG, `VfxEmitter`/`VfxEmitterSpec`, `StreamingWorld`), `domains/game/game-editor/src/scene_doc.rs:1-791` (`BSSCENE 1` format), `domains/game/game-editor/src/habit.rs:1-391` & `habit/project.rs` (`HabitProject`, `HabitPie`, `HABIT 1/2` format).
  - B: `domains/game/game-editor/src/level_edit.rs:477-1429` & `level_edit/*` (`LevelEditor` with transactional delta `Parts` swap undo, prefabs, terrain, paths, water, marks, navigation), `domains/game/game-editor/src/session.rs` & `session/*` (`Session` for `BSLEVEL 2`), `domains/game/game-editor/src/commands/*` (reflected + Luau-scriptable editor commands), `domains/game/level-screen/src/playing.rs` (PIE over `world::Game`), `domains/game/game-runtime/src/world/effects.rs` (`platform/vfx`), and `domains/game/game-runtime/src/world/stream.rs` (entity-group + tiled ground streaming).
- **How they differ:** A stores whole-scene copies per undo step, uses a toy 5-op numeric `ScriptGraph`, a 10-line gravity-only `VfxEmitter`, a grid-set `StreamingWorld`, and exports `BSSCENE 1` / `HABIT 1/2` / `BSLEVEL 1`. B uses bounded delta undo (`MAX_STEPS = 1000`, `MAX_BYTES = 512 MiB`), validates invariants transactionally on every `Tx`, edits `BSLEVEL 2`, integrates real `platform/vfx`, `platform/game-script` (Luau), and budgeted async streaming (`world/stream.rs`).
- **Pros/cons:** A: simple self-contained types still wired to `desktop-studio`'s Habit tab and MCP `habit.*` tools, but completely disconnected from `level-screen` and the other 11 `*-screen` editors. B: production architecture powering all Studio screens and real games.
- **Recommended winner and why:** B (`LevelEditor`, `Session`, `BSLEVEL 2`, `platform/vfx`, `platform/game-script`, `world/stream.rs`). Maintaining two full editors inside `game-editor` doubles cognitive load and causes feature drift (e.g., `VfxEmitter` vs `platform/vfx`).
- **Migration effort:** L — retarget `host/desktop-studio` (`habit_editor.rs`, `agent_stdio.rs` `habit.*` tools, `game_bundle_bridge.rs`) onto `LevelEditor`/`Session`, then archive or remove A.
- **Risk:** high — breaks `desktop-studio`'s Habit UI/MCP surface and `BSSCENE 1`/`HABIT 1/2` fixtures unless migrated with compatibility shims or explicit deprecation.
- **Crosses slice boundaries:** yes — `host/desktop-studio` (`src/habit_editor.rs`, `src/agent_stdio.rs`, `src/game_bundle_bridge.rs`, `tests/game/habit_*`).
- **Replacement-plan overlap:** none directly.

### D03: Four portable game package formats & two standalone player binaries
- **Job:** Package a playable game with integrity checksums and launch it standalone without the editor.
- **Implementations:**
  - A: `domains/game/game-runtime/src/lib.rs:344-467` (`GameRuntime::pack_portable_bundle` / `unpack_portable_bundle` — single-file `BSWGAME1` text snapshot with trailing `sha=` FNV-1a-64).
  - B: `domains/game/game-runtime/src/manifest.rs:48-562` (`BSGAMEPKG 1` — directory with `export_manifest.json` v1, optional `PACKAGE_MANIFEST.txt`, fixed `assets/{level.bslevel,hero_character.glb,hero_albedo.png,soundtrack.wav}`, `broadsword-game`, launcher script, symlink/hardlink checks).
  - C: `domains/game/game-runtime/src/world/package.rs:24-422` + `domains/game/game-runtime/src/bin/broadsword_game.rs:1-569` (`BSGAMEPKG 2` — staged directory renamed with `foundation::path::rename_folder`, `export_manifest.json` v2 with SHA-256 + byte lengths for arbitrary project assets, packed GPU textures, SDL3 + license, `THIRD_PARTY_NOTICES.md`, `broadsword-game`, launcher).
  - D: `domains/game/game-editor/src/habit/portable.rs:20-488` + `domains/game/game-editor/src/bin/habit-player.rs:1-14` (`HABIT-BUILD 1` — flat directory with `manifest.sha256`, `level.habit`, `hero.rgba`, `hero.pin`, `geometry.mesh`, `controls.txt`, `music.s16le`, and a separate `habit-player` executable).
- **How they differ:** Four completely incompatible manifest formats (`BSWGAME1`, `BSGAMEPKG 1`, `BSGAMEPKG 2`, `HABIT-BUILD 1`), three different checksum schemes (FNV-1a-64 trailer, JSON SHA-256+FNV-1a, JSON SHA-256, plain-text `manifest.sha256`), two separate player binaries (`broadsword-game` and `habit-player`), and inconsistent staging/symlink defenses (`manifest.rs:94-142` checks hardlink `nlink == 1` + dev/ino + reparse points; `package.rs:97-105` stages atomically in `.partial` dir; `habit/portable.rs:64-85` writes directly into destination without staging cleanup on error).
- **Pros/cons:** C (`BSGAMEPKG 2` + `broadsword-game`) is the only format supporting arbitrary multi-level projects, packed GPU textures, SDL3 staging + license notices, and atomic directory staging. A/B/D are tied to legacy `GameRuntime`/`PlayableLevel`/`HabitProject`.
- **Recommended winner and why:** C (`BSGAMEPKG 2` in `world/package.rs` + `broadsword-game`), adopting the `manifest.rs` symlink/reparse-point/hardlink verification hardenings into `package.rs` verification. Retire A, B, and D alongside D01/D02.
- **Migration effort:** L — migrate `desktop-studio` export/verify flows and `broadsword-game --manifest` v1 callers to `BSGAMEPKG 2`, then retire `habit-player` and `BSWGAME1`/`BSGAMEPKG 1`.
- **Risk:** high — affects packaging, CI/smoke harnesses, and `host/desktop-studio` export tests.
- **Crosses slice boundaries:** yes — `host/desktop-studio` (`src/game_bundle_bridge.rs`, `docs/engineering-and-play.md`, `tests/live/live_level_bundle.rs`).
- **Replacement-plan overlap:** RW0/RW3 (packaging & notice bundling, `THIRD_PARTY_NOTICES.md`, SDL3 N10 staging).

### D04: Two physics facades + duplicated terrain heightfield sampler inside `game-runtime`
- **Job:** Expose rigid-body/character simulation, heightfield ground, raycasts, and contact reports to gameplay code.
- **Implementations:**
  - A: `domains/game/game-runtime/src/physics.rs:45-115,523-1160` (`PhysicsWorld` trait, `KinematicFallback`, `EnginePhysicsWorld` wrapping `platform/bodies` directly with custom `BodyId`, `BodyShape`, `BodyState`, `RayHit`, `ContactReport`, `TerrainField`). Inside the same file, `sample_terrain_height` (`physics.rs:45-77`) and `sample_terrain_height_rect` (`physics.rs:81-114`) are copy-pasted bodies differing only in `world_size` vs `(world_size_x, world_size_z)`.
  - B: `domains/game/game-runtime/src/world/bodies.rs:27-879` (`Bodies` wrapping `platform/game-physics`, which itself wraps `platform/bodies`, supporting tiled ground, characters, joints, ragdoll `limps`, destructible `breaking`, and `vehicles`).
- **How they differ:** A talks directly to `platform/bodies` (bypassing `platform/game-physics`) and duplicates shape/body/terrain adapter code purely for `PlayableGame`. B goes through `platform/game-physics` for `world::Game`. Meanwhile `game-runtime/Cargo.toml` has to depend on BOTH `bodies` and `game-physics`.
- **Pros/cons:** A: maintains bit-for-bit replay of legacy `PlayableGame` via `KinematicFallback`, but forces `game-runtime` to carry two physics integration layers. B: single unified physics stack with full game features and deterministic `Pool` threading.
- **Recommended winner and why:** B (`world/bodies.rs` via `platform/game-physics`). Immediately deduplicate `sample_terrain_height` to delegate to `sample_terrain_height_rect(heights, grid_n, world_size, world_size, x, z)` (trivial win), and remove `physics.rs` + the direct `bodies` dependency in `game-runtime/Cargo.toml` when `PlayableGame` retires (D01).
- **Migration effort:** M — S for deduplicating the terrain sampler; M for retiring `physics.rs` once D01 finishes.
- **Risk:** medium — `physics.rs:42` notes bit-for-bit replay sensitivity for `PlayableGame` tests (`engine_physics.rs`, `playable_game.rs`).
- **Crosses slice boundaries:** yes — `platform/bodies` vs `platform/game-physics`.
- **Replacement-plan overlap:** RW1/Phase 2 (`Bodies` qualification).

### D05: Two pathfinding/navigation systems inside `game-runtime`
- **Job:** Build walkable space from level geometry and compute paths for game agents.
- **Implementations:**
  - A: `domains/game/game-runtime/src/lib.rs:39-153` (`NavGrid` 2D grid with 4-way A*) extended by `domains/game/game-runtime/src/replication.rs:437-670` (8-way octile A*, supercover LOS, greedy path smoothing).
  - B: `domains/game/game-runtime/src/world/walk.rs:1-2160` + `world/walk/{ground,preview,route,tiles,water,wide}.rs` (3D tiled navmesh, multi-size agents, crowd steering, off-mesh links, water/area filters, async tile rebuilds wrapping `platform/navigation`).
- **How they differ:** A is a flat 2D boolean grid with no elevation, agent radius, or dynamic obstacles, used by `GameRuntime`, `PlayableGame` patrol drones, and `desktop-studio/src/game_bundle_bridge.rs`. B is a full 3D tiled navmesh system backed by `platform/navigation`.
- **Pros/cons:** A: tiny and fast to construct in unit tests, but cannot handle multi-story geometry, slopes, or real levels. B: complete production navigation integrated with `world::Game` and `level-screen` nav preview.
- **Recommended winner and why:** B (`world/walk` over `platform/navigation`). Retire `NavGrid` with `GameRuntime` (D01).
- **Migration effort:** M — migrate `host/desktop-studio/src/game_bundle_bridge.rs` reachability verification off `NavGrid`, then drop `NavGrid`.
- **Risk:** medium — `game_bundle_bridge.rs` and `tests/replication_nav_replay.rs` directly test `NavGrid`.
- **Crosses slice boundaries:** yes — `platform/navigation`, `host/desktop-studio/src/game_bundle_bridge.rs`.
- **Replacement-plan overlap:** none directly (note `navigation` uses `libm` R18).

### D06: Three multiplayer & state-replication protocols across `domains/game/`
- **Job:** Synchronize game simulation state and player inputs between peers/server with integrity checks.
- **Implementations:**
  - A: `domains/game/game-runtime/src/lib.rs:156,314-341` (`StateDelta` position/velocity diff) + `domains/game/game-runtime/src/replication.rs:39-435` (`FullStateDelta` with spawns/updates/despawns, atomic rollback, `BSWDELTA1` binary codec with trailing FNV-1a-64).
  - B: `domains/game/game-runtime/src/world/net/mod.rs:1-130` & `world/net/{server,client,wire,state,clock,party,past,apart,pushed,slack,settings}.rs` (authoritative server/client over `platform/game-net` QUIC with client prediction, reconciliation/replay, lag-compensated rewind, bandwidth budgeting, interest distance).
  - C: `domains/game/crash-race/src/net.rs:1-227` + `net/session.rs` + `net/confirm.rs` (peer-to-peer lockstep TCP printable-ASCII text-line protocol with integer `1/1000` inputs and periodic tick-hash confirmation).
- **How they differ:** A is an in-memory/wire snapshot codec for `GameRuntime` without transport, prediction, or interest management (and even inside A, `StateDelta` and `FullStateDelta` duplicate delta representation). B is a complete QUIC client-server engine for `world::Game`. C is a std-only deterministic lockstep TCP protocol tailored to `crash-race`.
- **Pros/cons:** A: dead-end prototype superseded by B (while `StateDelta` is already superseded by `FullStateDelta`). B: full production multiplayer over `platform/game-net`. C: intentionally tiny, std-only, deterministic lockstep for `crash-race` (no QUIC/TLS dependency needed for a zero-physics racing crate).
- **Recommended winner and why:** Standardize general games on B (`world/net`); **keep C (`crash-race/src/net`) on purpose** as a lightweight std-only lockstep module while `crash-race` remains a standalone zero-dependency crate; retire A (`StateDelta` and `FullStateDelta`) with `GameRuntime` (D01).
- **Migration effort:** M — remove `StateDelta`/`FullStateDelta` after migrating `desktop-studio/src/game_bundle_bridge.rs`.
- **Risk:** medium — `game_bundle_bridge.rs` and `tests/replication_nav_replay.rs` assert `BSWDELTA1` round-trips.
- **Crosses slice boundaries:** yes — `platform/game-net`, `host/desktop-studio/src/game_bundle_bridge.rs`.
- **Replacement-plan overlap:** none directly (`game-net` keeps `quinn-proto`/`rustls`/`ring`/`bytes`, R05/R29/R34/R38).

### D07: Three deterministic input recording / replay formats in `domains/game/`
- **Job:** Record or script player inputs and replay them deterministically for headless testing, verification, and regression capture.
- **Implementations:**
  - A: `domains/game/game-runtime/src/replication.rs:681-904` (`InputTape`, `BSWTAPE1` text format recording per-tick `InputState` for `PlayableGame` + final `playable_game_checksum`).
  - B: `domains/game/game-runtime/src/world/rehearse.rs:1-1926` (`broadsword-game --rehearse FILE` scripted DSL with `wait`, `until`, `repeat`, `expect`, `hold`, `tap`, `go`, `aim`, `press`, `picture`, `measure`, and multiplayer `SimNet` rehearsal for `world::Game`).
  - C: `domains/game/game-editor/src/habit/portable.rs:21,290-355` (`controls.txt` line-per-tick key format replayed by `habit-player --replay`, capturing `first.bgra`, `final.bgra`, `mix.s16le`).
- **How they differ:** Three different text formats (`BSWTAPE1`, rehearsal script, `controls.txt`) driving three different runtime wrappers (`PlayableGame`, `world::Game`, `HabitPie`), each with its own parser, verification assertions, and output capture format.
- **Pros/cons:** B (`world/rehearse.rs`) is far more expressive, supports action bindings, UI interaction, assertions, GPU frame capture, and deterministic networking. A and C only exist for the legacy `PlayableGame` / `HabitPie` runtimes.
- **Recommended winner and why:** B (`world/rehearse.rs`). Retire A and C when `PlayableGame` and `HabitProject` are retired (D01–D03).
- **Migration effort:** M — port `desktop-studio` replay tests from `InputTape`/`controls.txt` to rehearsal scripts as part of D01/D03.
- **Risk:** medium — tied to `game_bundle_bridge.rs`, `game_journey_matrix.rs`, and `habit-player --replay` tests.
- **Crosses slice boundaries:** yes — `host/desktop-studio`.
- **Replacement-plan overlap:** none.

### D08: Two audio engines, split Windows output backend & duplicated async opener
- **Job:** Synthesize/play spatial 3D game audio, route audio to the OS output device, and open the live audio device asynchronously without blocking UI/game startup.
- **Implementations:**
  - A: `domains/game/game-runtime/src/audio_fx.rs:1-264` (`GameAudioEngine` procedural 6-sound synth with manual distance/pan math) + `domains/game/game-runtime/src/lib.rs:10-13` (`GameAudioOut` = `audio_device::backend::Playback` on Linux vs `live_link::audio_out::WinmmAudioOut` on Windows!).
  - B: `domains/game/game-runtime/src/world/speaker.rs:76-1097` + `world/sound.rs` + `world/bank/*` (`Speaker` wrapping `platform/game-audio::AudioEngine`, which uses `platform/audio-device`/SDL3 on both Linux and Windows, with banks, events, music, reverb zones, and physics occlusion).
  - C (duplicated async device opener): `domains/game/game-runtime/src/world/speaker.rs:116-123`, `domains/game/sound-screen/src/trial.rs:69-79`, and `domains/game/sequence-screen/src/heard.rs:36-46` each independently spawn an unnamed `std::thread::spawn` + `mpsc::channel` to call `AudioEngine::new_live(...)` because opening the OS audio device can exceed 1 s.
- **How they differ:** On Windows, A routes through `live_link::audio_out::WinmmAudioOut` while B routes through `platform/game-audio` -> `audio-device` (SDL3). A only generates 6 hardcoded procedural waveforms; B plays full authored sound banks and music. The 3 async live-engine openers duplicate channel/thread/repaint plumbing and all bypass `threads::spawn_beside` (see D10).
- **Pros/cons:** A: zero external asset/codec dependency for legacy `PlayableGame`/`HabitPie`, but diverges on Windows audio backend (`WinmmAudioOut` vs SDL3) and duplicates spatial math. B: unified cross-platform audio engine.
- **Recommended winner and why:** B (`world/speaker.rs` / `platform/game-audio`) for gameplay audio, plus a single `AudioEngine::open_live_async(config, on_ready)` helper (or `threads::spawn_beside` helper in `game-audio`/`sound-screen`) shared by `speaker.rs`, `sound-screen/src/trial.rs`, and `sequence-screen/src/heard.rs`.
- **Migration effort:** M — S to unify the 3 async openers and switch `GameAudioOut` on Windows to `audio_device::backend::Playback`; M to retire `audio_fx.rs` with D01.
- **Risk:** medium — Windows audio device behavior needs verification if changing `WinmmAudioOut` before `PlayableGame` retires.
- **Crosses slice boundaries:** yes — `platform/game-audio`, `platform/audio-device`, `core/live-link`.
- **Replacement-plan overlap:** RW1 (`symphonia` R44, `sdl3` N10).

### D09: Nine hand-rolled atomic file-write implementations with divergent durability & safety
- **Job:** Write a file atomically via stage-then-rename so crashes or concurrent readers never observe partial/corrupted files, cleaning up the temp file on failure.
- **Implementations:**
  - A: `domains/game/crash-race/src/save.rs:323-370` (`write_atomic`: `<name>.tmp`, removes leftover temp, `OpenOptions::create_new(true)`, `write_all` + `flush` + `sync_all`, `fs::rename`, removes temp on error).
  - B: `domains/game/game-editor/src/habit/project.rs:461-493` (`write_bytes_atomic_safe`: `.{name}.{pid}.{seq}.tmp`, validates no symlinked parent or target, `File::create_new`, `write_all` + `sync_all`, `fs::rename`, removes temp on error).
  - C: `domains/game/game-runtime/src/world/saves.rs:246-260` (`write`: `with_extension("{pid}.tmp")`, `File::create`, `write_all` + `sync_all`, `fs::rename`).
  - D: `domains/game/game-runtime/src/world/translating.rs:190-202` (`save_table`: `with_extension("{pid}.tmp")`, `fs::write` — **no `sync_all`**, `fs::rename`).
  - E: `domains/game/project-screen/src/shelf.rs:223-231` (`write`: `new-{pid}-{seq}`, `fs::write` — **no `sync_all`**, `fs::rename`).
  - F: `domains/game/game-editor/src/session.rs:1049-1064` (`write_land`: `with_extension("land.part")`, `land.save(&part)` — **no `sync_all`**, `fs::rename`).
  - G: `domains/game/game-editor/src/heights.rs:325-355` (`<path>.part`, `File::create` + `BufWriter::flush` — **no `sync_all`**, `fs::rename`).
  - H (cross-slice, used by 10 `*-screen` crates): `platform/ui/src/document.rs:558-572` (`<path>.{pid}.tmp`, `File::create`, `write_all` + `sync_all`, `fs::rename`).
  - I (cross-slice, used by `game-editor/src/session.rs:1209,1227`): `core/live-link/src/level_document.rs:1396-1417` (`<path>.{pid}.tmp`, `File::create`, `write_all` + `sync_all`, `fs::rename`).
- **How they differ:**
  - **Durability:** A, B, C, H, I call `sync_all()`; D, E, F, G omit `sync_all()` (risking zero-length/corrupt files on power loss).
  - **Concurrency / temp collision:** B and E include an atomic sequence counter (`{pid}.{seq}`); C, D, H, I use only `{pid}` (two threads in the same process writing the same path or same stem can collide; note `with_extension` in C/D also collides for `foo.json` vs `foo.txt`!). A, F, G use fixed `.tmp`/`.part` names.
  - **Symlink safety:** Only A and B use `create_new(true)` (and B checks symlinked target/parents); C–I use `File::create` / `fs::write`, which will silently follow a pre-existing symlink at the temp path.
- **Pros/cons:** B (`habit/project.rs`) has the strongest concurrency + symlink safety (`.{name}.{pid}.{seq}.tmp` + `create_new` + `sync_all` + cleanup), while A (`crash-race/src/save.rs`) also explicitly flushes and returns structured `io::Error`.
- **Recommended winner and why:** Add a single `foundation::fs::write_atomic(path, bytes)` (and streaming `write_atomic_with(path, |file| ...)`) in `core/foundation` combining B's `.{name}.{pid}.{seq}.tmp` + `create_new(true)` + optional symlink check + `sync_all()` + cleanup on error. Replace all 9 sites (including `platform/ui` and `core/live-link`).
- **Migration effort:** S — add ~40-line helper in `core/foundation` and swap 9 localized call sites (note `crash-race/tests/shell_core.rs:300,489` and `crash-race/tests/save.rs` test the exact `.tmp` filename for injected failure, so update or parameterize `temp_path` there).
- **Risk:** low — drop-in improvement to crash safety and thread safety; only the 2 temp-name tests in `crash-race` need adjustment.
- **Crosses slice boundaries:** yes — `core/foundation`, `platform/ui`, `core/live-link` (likely other slices too).
- **Replacement-plan overlap:** none.

### D10: Two background-thread spawning patterns (`threads::spawn_beside` vs `std::thread::spawn`)
- **Job:** Spawn a background I/O, audio-open, or check thread beside the UI/game main thread.
- **Implementations:**
  - A (`threads::spawn_beside(name, ...)`): `domains/game/project-screen/src/previews.rs:343,347`, `domains/game/project-screen/src/librarian.rs:351,529`, `domains/game/material-screen/src/trial.rs:297`, `domains/game/level-screen/src/heights.rs:26`, `domains/game/game-editor/src/session.rs:1226`, `domains/game/game-editor/src/session/files.rs:121`, `domains/game/game-editor/src/session/navigation.rs:149`, `domains/game/game-editor/src/session/laid.rs:106`, `domains/game/game-runtime/src/world/crew.rs:96`.
  - B (raw `std::thread::spawn`): `domains/game/sound-screen/src/library.rs:81`, `domains/game/sound-screen/src/trial.rs:72`, `domains/game/words-screen/src/checker.rs:144`, `domains/game/sequence-screen/src/heard.rs:39`, `domains/game/game-runtime/src/world/online.rs:335`, `domains/game/game-runtime/src/world/speaker.rs:118`.
- **How they differ:** `core/threads/src/pool.rs:378-386` shows `threads::spawn_beside` both assigns a human-readable OS thread name (for profilers/debuggers) AND sets the thread-local `BESIDE = true` flag so any nested `threads::Pool::shared()` / `threads::each()` work runs on `Pool::beside` instead of starving the frame thread pool (`core/threads/src/lib.rs:10-12`). Raw `std::thread::spawn` leaves threads unnamed, does not set `BESIDE`, and panics unconditionally on OS thread-creation failure instead of returning `io::Result`.
- **Pros/cons:** A: consistent profiling names, prevents frame-pool starvation, and returns `io::Result`. B: slightly shorter (no `threads` dependency in `sound-screen`, `words-screen`, `sequence-screen`), but breaks the `core/threads` contract.
- **Recommended winner and why:** `threads::spawn_beside` everywhere for background work in `domains/game/` (add `threads` dependency to `sound-screen`, `words-screen`, `sequence-screen`).
- **Migration effort:** S — add 3 Cargo edges (`core/threads` is in `core/*`, allowed by every domain crate) and replace 6 `std::thread::spawn` calls with named `threads::spawn_beside`.
- **Risk:** low — behavior is strictly safer and more observable.
- **Crosses slice boundaries:** yes — `core/threads`.
- **Replacement-plan overlap:** RW2 (`rayon` R31 / `num_cpus` R23 in `core/threads`, H2 thread contracts).

### D11: Three path canonicalization & Windows `\\?\` stripping patterns
- **Job:** Canonicalize filesystem paths without exposing Windows verbatim `\\?\` prefixes that break display and equality comparisons.
- **Implementations:**
  - A (canonical, unused in `domains/game/`): `core/foundation/src/path.rs:10-43` (`foundation::path::canonicalize`, `Canonical::canonical`, `plain`).
  - B (duplicate stripper): `core/asset-db/src/catalog/origins.rs:69` (`plain_path`), called after raw `.canonicalize()` in `domains/game/project-screen/src/foreign.rs:80,178`.
  - C (raw `.canonicalize()`, keeps `\\?\` on Windows): `domains/game/game-editor/src/session.rs:189,205,1196`, `domains/game/level-screen/src/project.rs:517-518`, `domains/game/game-runtime/src/world/refresh.rs:15`, `domains/game/game-runtime/src/world/project.rs:1024`, plus ~17 test files (`sound-screen`, `project-screen`, `graph-screen`, `material-screen`, `menu-screen`, `sequence-screen`, `level-screen`, `decal-screen`, `mind-screen`, `words-screen`, `effect-screen`, `script-screen`, `crash-race`, `game-editor`).
- **How they differ:** `core/foundation/src/path.rs:3-5` explicitly warns that `std::fs::canonicalize` on Windows returns `\\?\`, which breaks user-visible paths and equality against normal paths (`Project::root_of(&path) != self.root` in `game-editor/src/session.rs:1201` is directly vulnerable if one side is verbatim-prefixed and the other is not). Yet zero sites in `domains/game/` use `foundation::path::canonicalize`, while `project-screen` reaches into `asset_db::catalog::plain_path` (which duplicates `foundation::path::plain`).
- **Pros/cons:** A: handles long-path (>248 UTF-16) edge cases and drive/component validation properly (`core/foundation/src/path.rs:28-120`). B: duplicates A in `asset-db`. C: silently introduces Windows-only path bugs.
- **Recommended winner and why:** `foundation::path::canonicalize` / `Canonical::canonical` everywhere; have `asset_db::catalog::plain_path` delegate to (or re-export) `foundation::path::plain`.
- **Migration effort:** S — mechanical replacement across 6 production call sites in `domains/game/`, `asset-db/src/catalog/origins.rs`, and test `Folder` helpers (see D20).
- **Risk:** low — strictly fixes Windows path consistency while remaining a no-op on Linux.
- **Crosses slice boundaries:** yes — `core/foundation`, `core/asset-db`.
- **Replacement-plan overlap:** none.

### D12: Multiple image decoding pipelines (`image` crate + hand-rolled DDS vs `mediaio` / `picture-blocks`)
- **Job:** Decode raster and GPU texture image files (PNG, JPEG, HDR, EXR, BMP, TGA, DDS, KTX2) for previews, runtime loading, and test verification.
- **Implementations:**
  - A: `domains/game/project-screen/src/pictures.rs:9-16,89-161,244-252` uses `mediaio` (`decode_png`, `decode_jpeg`, `decode_hdr`, `decode_exr`, `StreamingPngSource`), `picture-blocks` (KTX2 + compressed DDS), the external `image` crate (`ImageFormat::Bmp`, `ImageFormat::Tga`), AND a hand-rolled 45-line uncompressed DDS parser (`pictures.rs:117-161`); `domains/game/project-screen/tests/pictures.rs:6,202,512` uses `image::open` and `image::RgbaImage`.
  - B: `domains/game/game-runtime/src/manifest.rs:16-18,484`, `domains/game/game-runtime/src/world/far.rs:14-16,542`, `domains/game/game-editor/src/heights.rs:14,72,346`, `domains/game/project-screen/src/shelf.rs:16-18`, and `domains/game/project-screen/tests/common/large.rs:6,44` use `mediaio` and `picture-blocks` exclusively (no `image` crate).
- **How they differ:** `project-screen` is one of only 3 direct consumers of the external `image` crate in the entire Forge workspace (`REPLACEMENT-PLAN.md` R15), pulling it in solely for BMP/TGA thumbnail previews and a few test helpers, while also carrying an ad-hoc uncompressed DDS reader outside `picture-blocks`/`mediaio`.
- **Pros/cons:** A: gave quick BMP/TGA support, but keeps the external `image` crate alive in the dependency graph and splits DDS decoding across `picture-blocks` (compressed) and `project-screen` (uncompressed). B: single owned decode pipeline with unified `DecodeLimits`.
- **Recommended winner and why:** `platform/mediaio` + `platform/picture-blocks`. Move BMP/TGA decoding into `platform/mediaio` and uncompressed DDS support into `platform/picture-blocks`, then drop `image` from `project-screen/Cargo.toml` and migrate `project-screen/tests/pictures.rs` to `mediaio`.
- **Migration effort:** M — add small BMP/TGA decoders in `platform/mediaio`, move the 45-line uncompressed DDS reader into `platform/picture-blocks`, update `project-screen/src/pictures.rs` and `tests/pictures.rs`.
- **Risk:** medium — preview golden/fuzz coverage for malformed BMP/TGA/DDS inputs must be preserved.
- **Crosses slice boundaries:** yes — `platform/mediaio`, `platform/picture-blocks`, `platform/model-import`, `domains/render`.
- **Replacement-plan overlap:** **R15** (`image` 0.25.2, `replace-in-house`, P1, RW1/RW2 — `project-screen` is explicitly listed as 1 of the 3 direct consumers).

### D13: Three competing background file-loading / mtime-watching caches across editors
- **Job:** Load project assets asynchronously off the UI thread, cache decoded results, detect on-disk changes via metadata polling, and trigger UI repaints.
- **Implementations:**
  - A: `platform/ui/src/loading.rs:21-101` (`studio_ui::loading::Library<T>`, used across `decal-screen`, `effect-screen`, `graph-screen`, `material-screen`, `level-screen`, `sequence-screen` — spawns a brand-new `threads::spawn_beside` thread per cache miss, caches by `String`, checks `modified()` only, unbounded memory).
  - B: `domains/game/sound-screen/src/library.rs:38-120` (`sound_screen::Library` — single persistent `std::thread::spawn` worker, keyed by `(path, Option<sample_rate>)`, checks `modified()` only, enforces 512 MiB LRU eviction).
  - C: `domains/game/game-editor/src/session/files.rs:23-125` (`Files` — single persistent `threads::spawn_beside` worker, checks `Stamp { bytes, modified }` every 500 ms, tracks multi-file GLTF dependency stamps).
- **How they differ:** A can spawn unbounded OS threads when a level references hundreds of textures/materials simultaneously and has no memory eviction; B fixes thread explosion and adds a 512 MiB LRU cap but rolls its own channel/cache/mtime logic and uses raw `std::thread::spawn`; C improves change detection by checking `(bytes, modified)` (catching same-second edits) and handles multi-file dependencies.
- **Pros/cons:** A: generic and already shared by 6 crates, but lacks worker pooling, byte-size stamp checks, and memory bounds. B/C: better resource discipline, but duplicate cache/watch plumbing.
- **Recommended winner and why:** Enhance `studio_ui::loading::Library<K, T>` (generalized key `K`, persistent `threads::spawn_beside` worker or bounded queue, `(len, modified)` stamp, optional byte-budget LRU) and migrate `sound-screen/src/library.rs` onto it. Keep C's multi-file GLTF dependency tracker as a thin layer or specialized client if its dependency graph stays unique to `game-editor`.
- **Migration effort:** M — generalize `platform/ui/src/loading.rs` and replace `sound-screen/src/library.rs`'s thread/cache machinery.
- **Risk:** medium — touchpoint for 7 UI crates; needs careful repaint and panic-isolation testing.
- **Crosses slice boundaries:** yes — `platform/ui` (and check overlap with `core/asset-db`'s `AssetWatcher`).
- **Replacement-plan overlap:** none.

### D14: Parallel code editor & custom document/undo stack (`script-screen` vs `code-editor` & `studio_ui::Document`)
- **Job:** Edit source text with undo/redo, dirty tracking, external-file conflict detection, syntax highlighting, multi-caret editing, and search/replace.
- **Implementations:**
  - A: `domains/game/script-screen/src/{text.rs:25, document.rs:82-470, editing.rs, colors.rs, find.rs, search.rs, view.rs}` — flat `String` + line-starts index (`Text`), custom `Document` with edit-list undo/redo/CRLF/file-polling, multi-caret editing, hand-written Luau lexer/highlighter, `regex`-based search.
  - B (cross-slice): `domains/dev/code-editor/src/{buffer.rs:1-1361, edit.rs, highlight.rs, session.rs, view.rs}` — B-tree rope `TextBuffer` with line-ending handling, undo/redo, tree-sitter highlighting, search/replace.
  - C (cross-slice, used by 9 `*-screen` crates + `level-screen/src/settings.rs`): `platform/ui/src/document.rs` (`studio_ui::document::Document<F>`) — shared document wrapper for dirty state, undo/redo, atomic save, and external-edit conflict detection. (Only `script-screen/src/document.rs` and `project-screen/src/librarian.rs:384` implement separate undo stacks among the 12 screens.)
- **How they differ:** Under Forge's dependency graph (`AGENTS.md`), `domains/game/script-screen` cannot depend directly on `domains/dev/code-editor`. As a result, `script-screen` reimplemented an entire 8,300-line code editor from scratch, including its own text buffer, undo stack, CRLF handling, file-change polling, search/replace, and viewport rendering, plus pulling in external `regex` (R32) solely for `script-screen`.
- **Pros/cons:** A: simple and fast for ≤1 MiB Luau scripts (`text.rs:3`), tightly integrated with `script-check` and `game-script/debugger` breakpoints. B: scales to large files via B-tree rope and tree-sitter. Having two independent editors doubles maintenance for caret movement, IME, selection, undo coalescing, and search semantics.
- **Recommended winner and why:** Short-term: **keep both on purpose** due to the domain-layer boundary and `script-screen`'s Luau-specific debugger/1 MiB scope, while aligning `script-screen/src/document.rs`'s file-watch/save helpers with `studio_ui::document` (it already calls `studio_ui::document::write` at line 397). Long-term: if Forge ships both a Dev IDE and Studio Script Editor, extract a shared text-editing core into `platform/` so both `domains/dev/code-editor` and `domains/game/script-screen` share buffer, selection, undo, and find/replace.
- **Migration effort:** L — extracting a shared platform text-editing crate touches two domains (`domains/dev`, `domains/game`) and `platform/`.
- **Risk:** medium — high UI/keyboard-interaction surface (tested extensively in `script-screen/tests/screen.rs`).
- **Crosses slice boundaries:** yes — `domains/dev/code-editor`, `platform/ui`.
- **Replacement-plan overlap:** R32 (`regex` 1.13.2, `keep-for-now`, direct consumer ×1 = `script-screen`), R47–R50 (`tree-sitter*` in `code-editor`).

### D15: Three overlapping lap & sector timers inside `crash-race`
- **Job:** Track checkpoint crossings, validate lap completion order, compute lap and sector split times, and track best laps/sectors.
- **Implementations:**
  - A: `domains/game/crash-race/src/track.rs:820-959` (`track::LapTimer`, `track::LapRecord`, `track::LapEvent`, `track::TimerError`) — geometric gate crossings on a `Track`, f64 interpolated crossing times, off-track & missed-checkpoint invalidation. Its doc comment (`track.rs:814-815`) claims *"The lap rule ... lives here and nowhere else."*
  - B: `domains/game/crash-race/src/lap_timer.rs:94-303` (`lap_timer::LapTimer`, `lap_timer::LapRecord`, `lap_timer::CrossEvent`, `lap_timer::LapError`) — abstract checkpoint-index timer in `u64` ms, `min_lap_ms` anti-jitter threshold, per-sector splits, best-lap & best-sector tracking, and live sector-boundary delta queries.
  - C: `domains/game/crash-race/src/sectors.rs:208-282` (`sectors::SectorTimer`) — arc-length sector-boundary split timer in `u64` ms (derived from `SectorMap::from_track`).
- **How they differ:** Two types share the exact name `LapTimer` and `LapRecord` in the same crate (`crash_race::track::LapTimer` vs `crash_race::lap_timer::LapTimer`) with incompatible units (`f64` seconds vs `u64` ms), incompatible invalidation rules (A marks laps invalid for off-track/missed-checkpoint; B silently ignores out-of-order or `< min_lap_ms` crossings), and incompatible sector representations (A has no sector splits, B uses checkpoint indices, C uses equal arc-length boundaries).
- **Pros/cons:** A: grounded in real 2D track geometry and interpolated crossing timestamps. B: clean pure state machine with best-lap/sector aggregation and `min_lap_ms` debounce. C: supports arbitrary equal-distance sectors independent of checkpoints.
- **Recommended winner and why:** Compose them into a single layered pipeline: keep A (`track.rs`) purely for geometric gate/off-track detection emitting crossing events, feed those into a unified `LapTimer` (combining B's sector/best tracking with A's invalidation reasons), and fold C's `SectorMap` boundary events into the same sector-split abstraction so `crash-race` has one `LapTimer` and one `LapRecord`.
- **Migration effort:** M — reconcile `track.rs`, `lap_timer.rs`, `sectors.rs`, `race/lap_stats.rs`, and their 4 test files (`tests/{track,lap_timer,sectors,race_continuation}.rs`).
- **Risk:** medium — unit tests assert exact error enums and struct layouts in each module.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D16: Two competing ghost-lap delta implementations inside `crash-race`
- **Job:** Record a reference lap mapping track distance to elapsed time and interpolate the live time delta at a given distance.
- **Implementations:**
  - A: `domains/game/crash-race/src/ghost_delta.rs:78-266` (`GhostLap`, `GhostSample { distance_m: f64, time_s: f64 }`, `GhostLap::time_at`, `delta_at`, `delta_trace`, `GhostError`).
  - B: `domains/game/crash-race/src/sectors.rs:285-358` (`Ghost`, `Vec<(f64, u64)>`, `Ghost::record`, `Ghost::delta_ms`, `SectorError`).
- **How they differ:** Both store sorted `(distance, time)` samples and do `partition_point` binary search + linear interpolation, yet diverge on: units (`f64` seconds vs `u64` ms / `i64` delta), distance monotonicity (A requires strictly increasing distance; B allows equal distances and later guards `denom == 0.0`), and out-of-range queries (A fails closed with `GhostError::OutOfRange`; B silently clamps to the first/last sample).
- **Pros/cons:** A: richer API (`delta_trace`, strict validation, `f64` precision matching `track.rs`, fail-closed out-of-range). B: incremental `.record()` builder and integer millisecond deltas, but duplicates the exact interpolation logic.
- **Recommended winner and why:** A (`ghost_delta::GhostLap`). Add an optional builder/ms convenience method if callers need `i64` ms deltas, and remove `sectors::Ghost` (updating `tests/sectors.rs`).
- **Migration effort:** S — replace `sectors::Ghost` with `ghost_delta::GhostLap` (or a thin wrapper) and update `domains/game/crash-race/tests/sectors.rs`.
- **Risk:** low — self-contained inside `crash-race`.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D17: Divergent error-handling conventions (typed error enums vs untyped `Result<_, String>`)
- **Job:** Represent, propagate, and match recoverable errors across crate boundaries.
- **Implementations:**
  - A (structured `enum *Error: Display + Error`): all 14+ modules in `crash-race` (`lap_timer.rs:65`, `sectors.rs:11`, `ghost_delta.rs:25`, `track.rs:785`, `save.rs:46`, `net.rs:46`, `net/session.rs:115,219,229`, `net/confirm.rs:10`, `elo_rating.rs:114`, `standings.rs:57`, `start_grid.rs:60`, `speed_profile.rs:21`, `race_points.rs:90`, `knockout_bracket.rs:44`, `settings.rs:65`, `ai_params.rs:45`), plus `domains/game/game-editor/src/scene_doc.rs:55` (`SceneDocError`) and `domains/game/game-editor/src/level_edit.rs:65` (`EditError`).
  - B (untyped `Result<T, String>`): pervasive across `domains/game/game-runtime/src/world/*` (all ~100 files), `domains/game/game-editor/src/{commands/*, heights.rs, habit/*}`, and all 12 `*-screen` crates (with `domains/game/mind-screen/src/inspector.rs:58` defining a local `type Result<T = ()> = std::result::Result<T, String>`). Even where `EditError` exists, callers immediately flatten it with `.map_err(|e| e.to_string())` (`game-editor/src/commands.rs:420`, `level-screen/src/heights.rs:80`).
- **How they differ:** A enables exhaustive matching, structured error codes/line numbers, and preserving `io::ErrorKind` without fragile string parsing. B loses error categories at every call boundary (forcing callers to re-match error strings or pass generic failure text).
- **Pros/cons:** A: clean API contracts and reliable programmatic handling, slightly more boilerplate. B: rapid prototyping and direct toast display in UI code, but poor for library APIs (`game-runtime/src/world`, `game-editor/src/session`).
- **Recommended winner and why:** Typed error enums at library boundaries (`crash-race`, `game-runtime`, `game-editor`) and `Result<T, String>` only at final UI/CLI/toast edges (or `Display` formatting at the screen boundary). Adopt incrementally for new/refactored APIs rather than a giant churn PR.
- **Migration effort:** L — spans `game-runtime/src/world` and `game-editor/src/{session,commands}`.
- **Risk:** low — mostly signature/refactoring work, zero runtime behavior risk if `Display` strings are preserved.
- **Crosses slice boundaries:** yes — matches wider Forge split between `core/`/`platform/` typed errors and `domains/` string errors.
- **Replacement-plan overlap:** none.

### D18: Inconsistent hashing & hex-encoding helpers (`foundation` vs `asset_db` vs `DefaultHasher` + manual hex)
- **Job:** Compute deterministic 64-bit hashes / SHA-256 digests and format/parse hex strings.
- **Implementations:**
  - A (`core/foundation`): `foundation::hash::Fnv1a64Hasher` and `foundation::sha256::{sha256, sha256_hex, Sha256Hasher, bytes_to_hex}` — used across `domains/game/game-runtime/src/world/{game.rs:9, walk.rs:24, state.rs:9, sequences.rs:13, rides.rs:9, breaking.rs:25, package.rs:9}`, `domains/game/project-screen/src/{pictures.rs:8, previews.rs:17}`.
  - B (`core/asset-db` re-exports / duplicate `fnv1a_64`): `asset_db::fnv1a_64` (`core/asset-db/src/lib.rs:1132`) and `asset_db::sha256_hex` — imported by `domains/game/game-runtime/src/{lib.rs:22, replication.rs:16, manifest.rs:12, play.rs:12}` and `domains/game/game-editor/src/{lib.rs:5, habit/portable.rs:4}`. (Cross-slice: `core/reflect/src/fnv1a.rs:139` defines a third `fnv1a_64`.)
  - C (`std::hash::DefaultHasher`, explicitly unstable across Rust versions): used to hash paths/scopes into `u64` UI tree IDs in `domains/game/project-screen/src/folders.rs:5,15` and `domains/game/script-screen/src/debugging.rs:6,89`.
  - D (manual hex encode/decode): `domains/game/project-screen/src/shelf.rs:240-253` (`fn hex(sum: &Sum) -> String` + manual 2-char hex loop) and `domains/game/game-runtime/src/world/memory.rs:403-416` (`fn hex(bytes: &[u8]) -> String` + `fn bytes(hex: &str)`) duplicate `foundation::sha256::bytes_to_hex` (`core/foundation/src/sha256.rs:100`).
- **How they differ:** `asset_db::sha256_hex` re-exports `foundation::sha256::sha256_hex`, whereas `asset_db::fnv1a_64` is a separate implementation; `DefaultHasher` is SipHash with no cross-version stability guarantee (even within one process, `Fnv1a64Hasher` is deterministic and faster for short strings); manual `hex()` helpers allocate per-byte (`format!("{byte:02x}")` in `shelf.rs:252`) unlike `foundation::sha256::bytes_to_hex`.
- **Pros/cons:** A (`foundation`) is the bottom layer with zero dependencies and already provides fast, allocation-efficient `Fnv1a64Hasher` and `bytes_to_hex`.
- **Recommended winner and why:** Standardize on `foundation::hash::Fnv1a64Hasher` (plus a one-shot `foundation::hash::fnv1a_64` helper) and `foundation::sha256::{sha256_hex, bytes_to_hex}` (adding a `hex_to_bytes` companion in `foundation`). Replace `DefaultHasher` in `folders.rs`/`debugging.rs` and manual `hex()` in `shelf.rs`/`memory.rs`.
- **Migration effort:** S — small import/helper cleanup in ~8 files.
- **Risk:** low — deterministic hashes keep existing values; UI tree `u64` IDs in `folders.rs`/`debugging.rs` are ephemeral per session.
- **Crosses slice boundaries:** yes — `core/foundation`, `core/asset-db`, `core/reflect`.
- **Replacement-plan overlap:** none.

### D19: Raw `[f32; 3]`/`[f64; 2]` vector aliases & hand-rolled vector math alongside `foundation::vec`
- **Job:** Represent 2D/3D vectors and compute dot products, cross products, normalization, and linear interpolation.
- **Implementations:**
  - A (`foundation::vec`): `Vec3` / `DVec3` used throughout `domains/game/game-runtime/src/world/*`, `domains/game/game-editor/src/level_edit/*`, `domains/game/crash-race/src/vec3.rs:3` (`pub use foundation::vec::DVec3 as Vec3`), `preview-stage`, and `*-screen` crates.
  - B (local `[f32; 3]` aliases & free math helpers): `type Vec3 = [f32; 3]` in `domains/game/game-runtime/src/physics.rs:37` and `domains/game/game-runtime/src/play/gpu/mod.rs:22`; hand-rolled `normalize` (`physics.rs:436`), `dot3`/`cross3` (`play.rs:2654-2662`), `sub3_f64`/`dot3_f64`/`cross3_f64` (`play.rs:3091-3105`), `lerp` (`play/jewel.rs:25`), manual norm/dot in `audio_fx.rs:78-115`, and 2D `sub`/`cross`/`dot`/`len` on `[f64; 2]` in `domains/game/crash-race/src/track.rs:108-121`.
- **How they differ:** `type Vec3 = [f32; 3]` shadows the `foundation::vec::Vec3` type name inside the same `game-runtime` crate, forcing manual array indexing and re-implementing `dot`/`cross`/`normalize`/`lerp` with slightly different epsilon guards (`1e-12` in `physics.rs:438` & `audio_fx.rs:78` vs `1e-6` in `audio_fx.rs:105`).
- **Pros/cons:** A: type-safe, uniform methods, zero ambiguity. B: avoids `Vec3::from_array` conversions in legacy `play`/`physics` code, but clutters the crate with competing `Vec3` meanings and duplicate helpers.
- **Recommended winner and why:** `foundation::vec::{Vec3, DVec3, DVec2}`. Most of B lives in legacy `play`/`physics`/`audio_fx` (retires with D01); for `crash-race/src/track.rs` (which already depends on `foundation` via `vec3.rs`), switch `[f64; 2]` helpers to `foundation::vec::DVec2` if convenient, keeping exact f64 operation order where `orient` requires it.
- **Migration effort:** S — localized to `track.rs` now; rest retires with D01.
- **Risk:** low — check floating-point determinism tests in `play.rs` and `track.rs` before altering operation order.
- **Crosses slice boundaries:** yes — `core/foundation`.
- **Replacement-plan overlap:** none.

### D20: 25+ copy-pasted test temp-dir structs & repeated screenshot/pixel-diff helpers
- **Job:** Create and auto-clean isolated temporary directories in integration/unit tests, dump visual test screenshots, and compare rendered frames.
- **Implementations:**
  - A (24+ copy-pasted `struct Folder(PathBuf)` / `struct Scratch(PathBuf)` over `std::env::temp_dir()`): `decal-screen/tests/screen.rs:13`, `effect-screen/tests/screen.rs:17`, `graph-screen/tests/screen.rs:14`, `level-screen/tests/common/mod.rs:7`, `material-screen/tests/screen.rs:14`, `menu-screen/tests/screen.rs:37`, `mind-screen/tests/screen.rs:12`, `project-screen/tests/common/mod.rs:14`, `script-screen/tests/screen.rs:17`, `sequence-screen/tests/screen.rs:20`, `sound-screen/tests/screen.rs:24`, `words-screen/tests/screen.rs:14`, `game-editor/tests/{slices.rs:12, recording.rs:25, portable.rs:64, cutscene.rs:18, commands.rs:18, tools.rs:13, session.rs:24}`, `game-runtime/tests/world/support.rs:14`, `game-runtime/src/world/{saves.rs:367, net/hostile.rs:70}`, `crash-race/tests/race_continuation.rs:110`, `project-screen/src/{foreign.rs:26, shelf.rs:259}`.
  - B (`CARGO_TARGET_TMPDIR` helper): `domains/game/crash-race/tests/run_tmp/mod.rs:3` (writes under Cargo's target temp dir instead of OS `/tmp`, avoiding leaking into system temp).
  - C (cross-slice canonical scratch resolver, 0 callers in `domains/game/`): `core/foundation/src/native.rs:1147` (`resolve_scratch_dir`, used by `host/desktop-studio` tests).
  - D (duplicated screenshot/diff helpers): `fn picture(h: &Screen, name: &str)` is copy-pasted in 6 `*-screen/tests/screen.rs` files (`sound-screen:172`, `graph-screen:735`, `words-screen:139`, `sequence-screen:314`, `effect-screen:395`, `project-screen:14`), and pixel-diff logic is re-written in `game-runtime/tests/gpu_renderer.rs:21` (`differing`) vs `game-runtime/tests/runner_material.rs:55-76` (`changes`/`compare`).
- **How they differ:** Many A variants omit an atomic counter (using only `format!("...-{name}-{}", std::process::id())`, so two tests passing the same `name` in parallel collide and wipe each other via `remove_dir_all`), call raw `.canonicalize()` (D11), and ignore `CARGO_TARGET_TMPDIR` (unlike B and C).
- **Pros/cons:** Copy-pasting avoids a shared dev-dependency, but has already bred 25 slightly inconsistent copies with subtle concurrency and Windows `\\?\` hazards.
- **Recommended winner and why:** Provide a tiny RAII `TempDir` helper in `core/foundation` (backed by `resolve_scratch_dir` / `CARGO_TARGET_TMPDIR`, `pid + AtomicU64`, `foundation::path::canonicalize`, auto-cleanup on `Drop`) and a `Harness::save_picture_if_requested(name)` helper on `studio_ui::harness::Harness`.
- **Migration effort:** S — add two tiny helpers in `core/foundation` and `platform/ui`, then delete boilerplate across test suites.
- **Risk:** low — test-only code.
- **Crosses slice boundaries:** yes — `core/foundation`, `platform/ui` (and `core/foundation/src/plugin.rs:473` already has another `struct TempDir(PathBuf)`).
- **Replacement-plan overlap:** none.

### D21: Bespoke line-based config/data parsers vs `foundation::flat_toml` / `foundation::json`
- **Job:** Parse and serialize structured key/value configuration and game save/data files with strict validation.
- **Implementations:**
  - A (`foundation::flat_toml` & `foundation::json`): `domains/game/game-runtime/src/world/input.rs:21` (`input.toml`), `domains/game/game-runtime/src/world/net/settings.rs:5` (`network.toml`), `domains/game/game-runtime/src/world/package.rs:8` (`export_manifest.json`), `domains/game/words-screen/src/document.rs:9`, `domains/game/project-screen/src/saved.rs:14`, `domains/game/script-screen/src/stops.rs:7`.
  - B (bespoke strict line parsers): `domains/game/crash-race/src/settings.rs:1-275` (`settings 1` + `key = value`), `domains/game/crash-race/src/ai_params.rs:1-228` (`ai 1` + `key value`), `domains/game/crash-race/src/save.rs:1-370` (`save 2` + `best ...`), `domains/game/crash-race/src/track.rs:210-400` (`track 1`), `domains/game/game-editor/src/scene_doc.rs:1-791` (`BSSCENE 1`), `domains/game/game-editor/src/habit/project.rs` (`HABIT 1/2`), `domains/game/game-runtime/src/world/saves.rs` (`SAVE` line format).
- **How they differ:** A shares one tested parser/serializer with consistent escaping, comments, and error messages. B hand-rolls line splitting, CR/tab/final-newline checks, and error types per file (even inside `crash-race`, `settings.rs` uses `key = value` while `ai_params.rs` uses `key value` with completely different error types `SettingsError` vs `ParseError`).
- **Pros/cons:** B gives byte-identical canonical round-tripping and versioned headers (`save 1`/`save 2`) without extra dependencies; A eliminates parser drift across config files.
- **Recommended winner and why:** Standardize all new config/settings files on `foundation::flat_toml` or `foundation::json`, **keep existing `crash-race` and `world/saves.rs` versioned text formats on purpose** where existing v1/v2 fixture compatibility and byte-canonical contracts are tested, and retire `BSSCENE 1`/`HABIT 1/2` with D02.
- **Migration effort:** M — only worthwhile for retiring `BSSCENE 1`/`HABIT 1/2` and any future `crash-race` configs; no need to break existing `crash-race` v1/v2 fixtures.
- **Risk:** low — keeping existing on-disk formats avoids fixture breakage.
- **Crosses slice boundaries:** yes — `core/foundation`.
- **Replacement-plan overlap:** RW3 (project-specific serialization review where old files must stay readable).

### D22: Split `rust-version` pinning across `domains/game/*/Cargo.toml`
- **Job:** Declare the crate minimum supported Rust version (MSRV) consistently across the workspace.
- **Implementations:**
  - A (hardcoded `rust-version = "1.95"` with `# studio-ui needs it.`): 13 crates — `decal-screen`, `effect-screen`, `graph-screen`, `level-screen`, `material-screen`, `menu-screen`, `mind-screen`, `preview-stage`, `project-screen`, `script-screen`, `sequence-screen`, `sound-screen`, `words-screen` (line 6 of each `Cargo.toml`).
  - B (`rust-version.workspace = true`, which resolves to `"1.89"` in root `Cargo.toml:14`): 3 crates — `crash-race/Cargo.toml:5`, `game-editor/Cargo.toml:5`, `game-runtime/Cargo.toml:5`.
- **How they differ:** Every crate depending on `studio-ui` manually duplicates `rust-version = "1.95"` because root `Cargo.toml:14` still pins `"1.89"` while `platform/ui/Cargo.toml:6` bumped to `"1.95"` for `egui 0.38`. Any future MSRV bump requires editing 15+ manifests by hand.
- **Pros/cons:** A: lets non-UI crates claim 1.89, but scatters manual `1.95` pins across 15 manifests (including `platform/ui` and `host/studio`). B: single source of truth in workspace `Cargo.toml`.
- **Recommended winner and why:** Bump `workspace.package.rust-version` to `"1.95"` in root `Cargo.toml` (since the workspace toolchain is already ≥1.95, per `platform/ui/Cargo.toml:5`) and use `rust-version.workspace = true` in all 16 crates.
- **Migration effort:** S — 1-line edit in root `Cargo.toml` + 15 crates.
- **Risk:** low — workspace already requires 1.95 to build Studio.
- **Crosses slice boundaries:** yes — `Cargo.toml`, `platform/ui/Cargo.toml:6`, `host/studio/Cargo.toml:6`.
- **Replacement-plan overlap:** none.

## Comments
Counts: C1 hack-normalizing: 0; C2 ignored/skipped tests without issue link: 1; C3 stale/misleading: 18.
TODO/FIXME/XXX/HACK markers in `domains/game/`: **0** total (0 with issue links, 0 without).

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C2 | `domains/game/game-editor/tests/tools.rs:246-248` | `/// How long scripts take that make a lot. Run it with --ignored --nocapture in a release build.` + `#[ignore = "a measurement"]` | Ignored test with no issue/PR link; easy for future agents to imitate `#[ignore = "..."]` for slow tests instead of putting benchmarks in `examples/*_bench.rs` like `sequence_bench.rs` and `world_bench.rs`. | rewrite (move to `examples/` benchmark or add issue link/policy note) |
| 2 | C3 | `domains/game/crash-race/src/net.rs:10` | `// Explicit path to the session file under src/net/. The tests reach it as crash_sim::net::session.` | Wrong crate name (`crash_sim` was the archived repo; crate is `crash_race`), and `#[path]` attributes are redundant under Rust 2018+ module layout. | delete (and remove redundant `#[path]` attributes) |
| 3 | C3 | `domains/game/crash-race/src/net.rs:4` | `//! The wire format is documented in docs/NET.md.` | `domains/game/crash-race/docs/NET.md` does not exist (lived in archived `crash-sim` repo). | rewrite (document inline or point to real doc) |
| 4 | C3 | `domains/game/crash-race/src/net/session.rs:2` | `//! exchange only inputs and state hashes, as the one-line messages of net.rs (docs/NET.md).` | References nonexistent `docs/NET.md`. | rewrite |
| 5 | C3 | `domains/game/crash-race/src/net/session.rs:32` | `//! D and N are not carried in hello (its wire format is fixed in docs/NET.md), so both peers` | References nonexistent `docs/NET.md`. | rewrite |
| 6 | C3 | `domains/game/crash-race/tests/net_codec.rs:1` | `//! Net message codec tests (n20-25a). The module is included by path; lib.rs is not touched.` | Contradicts code: line 4 is `use crash_race::net;` and `src/lib.rs` already exports `pub mod net;`. | rewrite |
| 7 | C3 | `domains/game/crash-race/tests/menu.rs:1` | `//! Menu state machine tests (n20-23). The module is included by path; lib.rs is not touched.` | Contradicts code: line 4 is `use crash_race::menu;` and `src/lib.rs` already exports `pub mod menu;`. | rewrite |
| 8 | C3 | `domains/game/crash-race/tests/track.rs:1-2` | `//! Tests for src/track.rs (nb-43, docs/STAGE7.md check 1.1). The module is included by path / because src/lib.rs registers it in a later one-line task.` | Double stale: line 4 is `use crash_race::track;` (`lib.rs` already registers it) and `docs/STAGE7.md` does not exist. | rewrite |
| 9 | C3 | `domains/game/crash-race/src/track.rs:1-2` | `//! Tracks and lap timing (Stage 7 m1, nb-43; docs/STAGE7.md "Shared definitions" and "The track file"; the grammar is in docs/FORMAT.md, "The .track format").` | Neither `docs/STAGE7.md` nor `docs/FORMAT.md` exists in `domains/game/crash-race/`. | rewrite |
| 10 | C3 | `domains/game/crash-race/src/track.rs:15` | `/// Which rule a refused file broke. Each is a named error (docs/FORMAT.md, "Refusals").` | References nonexistent `docs/FORMAT.md`. | rewrite |
| 11 | C3 | `domains/game/crash-race/src/track.rs:210` | `/// Parse a .track file. See docs/FORMAT.md for the grammar and every refusal.` | References nonexistent `docs/FORMAT.md`. | rewrite |
| 12 | C3 | `domains/game/crash-race/src/track.rs:814-815` | `/// Lap timing. The lap rule (docs/STAGE7.md "Shared definitions", rules 1 to 5) lives here and nowhere else.` | Double stale & actively misleading: `docs/STAGE7.md` is missing AND a second `LapTimer` now exists in `crash-race/src/lap_timer.rs` (D15). | rewrite |
| 13 | C3 | `domains/game/crash-race/src/ai_params.rs:1` | `//! Strict reader for scenarios/ai_driver.params (provided by a later slice).` | `scenarios/ai_driver.params` does not exist (actual fixtures are `scenarios/{derby,heat,pass,sprint}/ai.params`), and `ai_params.rs:13` cites nonexistent `race::run`. | rewrite |
| 14 | C3 | `domains/game/crash-race/src/race/near.rs:5` | `//! ... The later CLI slice prints these statistics as the cars line.` | Leftover from archived `crash-sim`; `crash-race` has no `cars` CLI line and `STAGE7` doc is absent. | rewrite |
| 15 | C3 | `domains/game/crash-race/tests/ai.rs:1` | `//! AI driver tests: a kinematic bicycle model (no crash-sim physics) closes the loop.` | References archived `crash-sim` name rather than `crash-race` / Forge physics. | rewrite |
| 16 | C3 | `domains/game/game-runtime/src/play.rs:2220,2225,2234` | `/// Runs an off-screen Win32 autoplay smoke session ...` | Outdated platform claim: `Win32GameWindow` is backed by cross-platform `DesktopWindow` (SDL3 on Linux, Win32 on Windows) and runs headless on Linux. | rewrite |
| 17 | C3 | `domains/game/game-runtime/src/manifest.rs:5` | `//! any dependency on desktop-studio or broadsword-studio.exe.` | Windows-only executable name (`broadsword-studio.exe`) in a cross-platform crate. | rewrite |
| 18 | C3 | `domains/game/game-editor/examples/package_habit.rs:3-9` | `//! From Broadsword in PowerShell, use new sibling directories for each run. ... package_habit.exe ... habit-player.exe` | Windows/PowerShell-only instructions in a cross-platform example. | rewrite |
| 19 | C3 | `domains/game/level-screen/src/cutscene.rs:487` | `/// Exactly what a game can change of a role, see docs/SEQUENCES.md.` | `domains/game/level-screen/docs/SEQUENCES.md` does not exist; the actual file is `platform/sequence/docs/SEQUENCES.md` (compare `world/languages.rs:2`, which uses full repo path `platform/words/docs/WORDS.md`). | rewrite |

*(Note: `domains/game/game-runtime/src/win32_game.rs:15` also cites `review/linux-window-plan/PLAN.md`, which lives in the parent `broadsword:` repo rather than inside `projects/forge`; worth prefixing `broadsword:` if kept.)*

### Suspicious-looking comments that should be KEPT
1. **`domains/game/game-runtime/src/play.rs:620`** — `// Placeholder until reset builds the world for the level terrain.`
   - *Why keep:* Although "Placeholder" looks like a stub, `game.reset()` is called 4 lines later (`play.rs:624`) to construct the real physics world from the level's terrain. The comment accurately explains why the initial value is intentionally temporary within `PlayableGame::from_level`.
2. **`domains/game/game-runtime/src/world/materials.rs:205`** — `/// Pictures that picture does not know are white or flat for now.`
   - *Why keep:* Although "for now" can sound hack-normalizing, here it documents intentional progressive async texture loading: textures still decoding on background threads render as white/flat until they arrive and replace the fallback.
3. **`domains/game/crash-race/src/save.rs:342-344`** — `// A leftover temp from an earlier crash is removed first (removing a symlink or hard link drops the name, never the file it points at); a directory at that name fails. The new temp is then created exclusively, so it can never be an existing file or link.`
   - *Why keep:* Mentions "temp", but explains a subtle filesystem security and crash-recovery invariant that must not be weakened during refactoring.

## Notes
- **Clean areas verified (not false positives):**
  - `domains/game/crash-race/src/vec3.rs` already delegates cleanly to `foundation::vec::DVec3`.
  - `domains/game/level-screen/src/heights.rs` is a thin UI wrapper calling `game-editor/src/heights.rs`, not a duplicate heightmap importer.
  - `domains/game/game-editor/src/commands/scripts.rs` and `domains/game/level-screen/src/stepping.rs` both use `corosensei`, but for genuinely distinct jobs (time-slicing editor tool scripts vs suspending a live game at a Luau debugger breakpoint).
  - `decal-screen`, `effect-screen`, `graph-screen`, `material-screen`, `menu-screen`, `mind-screen`, `sequence-screen`, `sound-screen`, `words-screen`, and `level-screen/src/settings.rs` all consistently share `studio_ui::document::Document<F>`, and the 3D preview screens (`decal-screen`, `effect-screen`, `material-screen`, `graph-screen`, `menu-screen`) cleanly share `preview-stage` and `effect_screen::{Pictures, Light}`.
  - `game-runtime/src/world/project.rs` reuses `screen::picture_size` rather than duplicating header parsing.
- **Suggested handoffs to other slices:**
  - **Host slice (`host/desktop-studio`):** Drives the retention of legacy `GameRuntime`, `PlayableGame`, `SceneEditor`, `HabitProject`, `NavGrid`, `FullStateDelta`, `InputTape`, and `BSGAMEPKG 1`/`HABIT-BUILD 1` (D01–D07). Retiring these in `domains/game/` depends on migrating `host/desktop-studio`.
  - **Core slice (`core/foundation`, `core/asset-db`, `core/live-link`, `core/reflect`):** Consolidate `asset_db::catalog::plain_path` -> `foundation::path::plain` (D11), unify `fnv1a_64` across `foundation`/`asset-db`/`reflect` (D18), and provide canonical `foundation::fs::write_atomic` (D09) + test `TempDir` helper (D20).
  - **Platform slice (`platform/ui`, `platform/mediaio`, `platform/picture-blocks`, `platform/game-audio`):** Move BMP/TGA into `mediaio` and uncompressed DDS into `picture-blocks` to drop `image` (R15, D12); upgrade `studio_ui::loading::Library` with a worker + optional LRU so `sound-screen` stops rolling its own (D13); unify `platform/ui/src/document.rs:558` onto shared atomic write (D09).
  - **Dev slice (`domains/dev/code-editor`):** Cross-check whether text-buffer, multi-caret, and find/replace primitives should be shared with `domains/game/script-screen` via `platform/` (D14).
