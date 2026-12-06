# Roadmap

One row per node in `CAPABILITY_ROADMAP.md` Part 2. Checked by `python -I scripts/roadmap_status.py`, which compares name, stage and the Done-when line with the capability roadmap and verifies every evidence item in the repo. Per-node notes go in `docs/nodes/` (see `docs/nodes/README.md`).

Status words: `not started`, `in progress`, `done`. A status other than `not started` must cite evidence: `file:<path>`, `tag:<name>`, `commit:<sha>` or `commit:<repo>@<sha>`. `done` also needs a `tag:` item. The script reports a status whose evidence is missing or fails as UNVERIFIED and exits 1; it is never counted as done. Nothing is `done` yet.

Stage is the Broadsword stage(s) Part 4's mapping table assigns the node (Tier 0 means stage 1); `none` means the table does not name it.

| Node | Name | Stage | Status | Evidence | Done when |
| --- | --- | --- | --- | --- | --- |
| 0.1 | Build and repo discipline | 1 | in progress | `file:crates/broadsword/src/buildsrc.rs`; `file:crates/broadsword/src/cleanup.rs`; `file:evidence/stage-3-worktree-builds.md`; `tag:stage-1-done` | Fresh clone builds and tests in one command; CI runs on every commit; build and scratch folders auto-prune and never eat into the 20 GB reserve |
| 0.2 | Math library | 1 | in progress | `file:projects/render/src/math.rs`; `file:projects/crash-sim/src/vec3.rs`; `file:docs/nodes/0.2.md`; `file:projects/foundation/docs/vec.md`; `file:projects/foundation/docs/mat.md`; `file:projects/foundation/docs/quat.md`; `file:projects/foundation/docs/transform.md`; `file:projects/foundation/docs/aabb.md`; `file:projects/foundation/docs/intersect.md`; `file:projects/foundation/docs/identities.md`; `commit:projects/foundation@a26acb6` | Full unit tests against reference values; fuzz tests confirm inverse/compose identities |
| 0.3 | Data structures and memory | 1 | in progress | `file:docs/nodes/0.3.md`; `file:projects/foundation/docs/slotmap.md`; `file:projects/foundation/docs/arena.md`; `file:projects/foundation/docs/spatial_hash.md`; `file:projects/foundation/docs/octree.md`; `file:projects/foundation/docs/bvh.md`; `file:projects/foundation/docs/bench.md`; `commit:projects/foundation@4df369d` | Benchmarks beat the naive version; zero leaks under sanitizers |
| 0.4 | Job system | 1 | in progress | `file:docs/nodes/0.4.md`; `file:projects/foundation/docs/jobs.md`; `file:projects/foundation/examples/speedup.rs`; `commit:projects/foundation@75205bb` | Near-linear speedup to your core count on a synthetic workload |
| 0.5 | Serialization and asset format | 1 | in progress | `file:docs/nodes/0.5.md`; `file:projects/foundation/docs/serial.md`; `commit:projects/foundation@506e3f5` | Save/load round-trip is byte-identical; an old-version file still loads after a schema change |
| 0.6 | Command and undo system | 1 | in progress | `file:docs/nodes/0.6.md`; `file:projects/foundation/docs/undo.md`; `commit:projects/foundation@ac6f3b3` | 10,000 random edits followed by full undo returns exactly to the start state |
| 0.7 | Plugin/module system | 1 | in progress | `file:docs/nodes/0.7.md`; `file:projects/foundation/docs/plugin.md`; `commit:projects/foundation@db164a4` | A module hot-reloads without restarting the app |
| 0.8 | Scripting and automation API | 1, 2 | in progress | `file:crates/broadsword/src/mcp.rs`; `file:evidence/stage-2-m1-mcp-server.md`; `tag:stage-2-done` | A script can create, edit and query anything the UI can |
| 0.9 | Logging, tracing, test harness | 1, 3 | in progress | `file:projects/render/tests/golden.rs`; `commit:projects/render@30c92c4`; `file:crates/broadsword/src/job.rs`; `file:docs/nodes/0.9.md`; `file:projects/foundation/docs/trace.md`; `commit:projects/foundation@fceade7` | One frame's timings open in a trace viewer; golden-image tests flag regressions |
| 1.1 | Window and input | 1 | in progress | `file:docs/nodes/1.1.md`; `file:projects/forge/groups/shell/window-input/src/lib.rs`; `file:projects/forge/groups/shell/window-input/tests/window_input.rs`; `commit:projects/forge@894af42` | Input latency is measured and logged; tablet pressure curve is correct (your stylus-testing work fits here) |
| 1.2 | GPU abstraction | 4 | in progress | `file:docs/nodes/1.2.md`; `file:projects/forge/groups/shell/gpu/src/lib.rs`; `file:projects/forge/groups/shell/gpu/examples/parity.rs`; `commit:projects/forge@91438cb` | The same render and compute shader run on two backends |
| 1.3 | 2D vector renderer | 4 | in progress | `file:docs/nodes/1.3.md`; `file:projects/forge/groups/shell/vector2d/src/lib.rs`; `file:projects/forge/groups/shell/vector2d/examples/svgcheck.rs`; `commit:projects/forge@1ce7fda` | Passes an SVG conformance subset within pixel tolerance |
| 1.4 | Text and fonts | 4 | in progress | `file:docs/nodes/1.4.md`; `file:projects/forge/groups/shell/text/src/lib.rs`; `file:projects/forge/groups/shell/text/examples/textcheck/main.rs`; `file:projects/forge/groups/shell/text/tests/boundary_regressions.rs`; `commit:projects/forge@aa8eca9`; `commit:projects/forge@1bcf54f` | Ligatures and mixed scripts render; a million-line document scrolls smoothly |
| 1.5 | UI framework and editor shell | 1 | in progress | `file:docs/nodes/1.5.md`; `file:projects/forge/groups/shell/editor-shell/src/lib.rs`; `file:projects/forge/groups/shell/editor-shell/include/broadsword_plugin.h`; `file:projects/forge/groups/shell/editor-shell/examples/shell_bench.rs`; `commit:projects/forge@5335071` | A dockable layout saves and restores; 60 fps with 20 panels open |
| 1.6 | Reflection and properties | 1 | in progress | `file:projects/forge/core/reflect/src/lib.rs`; `commit:projects/forge@6b6528c` | Any struct is editable in an auto-generated inspector, serializable and scriptable with no hand-written glue |
| 1.7 | Node graph framework | none | in progress | `file:projects/forge/groups/shell/nodegraph/src/lib.rs`; `commit:projects/forge@a992215` | A 500-node graph re-evaluates only dirty nodes; a subgraph saves as a reusable asset; two graph types (math, image) share one editor |
| 1.8 | Timeline framework | 9 | in progress | `file:projects/timeline/src/lib.rs`; `file:projects/timeline/docs/LIMITS.md`; `file:docs/nodes/1.8.md`; `file:projects/forge/groups/shell/timeline/src/lib.rs`; `commit:projects/forge@9b354e8` | One widget drives an animation track, an audio track and a video track |
| 1.9 | Media I/O | 9 | in progress | `file:docs/nodes/1.9.md`; `file:projects/forge/groups/media-io/mediaio/src/lib.rs`; `file:projects/forge/groups/media-io/mediaio/examples/mediacheck.rs`; `commit:projects/forge@ea44a40` | Encode/decode round-trips; 4K H.264 plays in real time |
| 1.10 | Audio device layer | 9 | in progress | `file:docs/nodes/1.10.md`; `file:projects/forge/groups/media-io/audio-device/src/lib.rs`; `file:projects/forge/groups/media-io/audio-device/examples/devicecheck.rs`; `commit:projects/forge@568da82` | Under 10 ms round trip; no dropouts over a one-hour run |
| 1.11 | Color management | 4 | in progress | `file:docs/nodes/1.11.md`; `file:projects/forge/groups/media-io/color/src/lib.rs`; `file:projects/forge/groups/media-io/color/examples/acceptance.rs`; `commit:projects/forge@ae06550` | The same image matches a reference across every app |
| 2.1 | Raster image engine | 4 | in progress | `file:projects/forge/groups/image/raster/src/lib.rs`; `commit:projects/forge@71e9b85` | A 16k × 16k image with 50 layers stays interactive |
| 2.2 | Brush engine | 4 | in progress | `file:projects/forge/groups/image/brush-engine/src/lib.rs`; `commit:projects/forge@7c97850` | Stroke lag on your tablet measures no worse than Krita's |
| 2.3 | Mesh kernel | 5 | in progress | `file:projects/forge/core/mesh-kernel/src/lib.rs`; `commit:projects/forge@c37f43e` | A boolean on two 100k-triangle meshes comes out watertight; the modifier stack is fully non-destructive |
| 2.4 | Scene system | 5 | in progress | `file:projects/forge/core/scene/src/lib.rs`; `commit:projects/forge@cc0f5d0` | 1M instances update at 60 fps; glTF and USD import and export |
| 2.5 | Real-time renderer | 4 | in progress | `file:projects/render/src/raster.rs`; `commit:projects/render@30c92c4` | Khronos glTF sample models match the reference renders |
| 2.6 | Animation core | 5 | in progress | `file:projects/forge/groups/model/animation-core/src/lib.rs`; `commit:projects/forge@623079c` | An imported character blends walk and run, with foot IK on slopes |
| 2.7 | Audio DSP engine | 9 | in progress | `file:docs/nodes/2.7.md`; `file:projects/forge/groups/audio/audio-dsp/src/lib.rs`; `file:projects/forge/groups/audio/audio-dsp/examples/tracks64.rs`; `file:projects/forge/groups/audio/audio-dsp/examples/load_plugin.rs`; `commit:projects/forge@0424eb3`; `commit:projects/forge@8aa6f01` | 64 tracks with effects play in real time; a third-party plugin loads |
| 2.8 | Numerics core | 10 | in progress | `file:projects/forge/core/numerics/src/lib.rs`; `file:projects/forge/core/numerics/tests/numerics.rs`; `commit:projects/forge@604aaa7` | Matches LAPACK/SciPy outputs on a test suite within tolerance |
| 2.9 | 2D constraint solver and sketcher | 8 | in progress | `file:projects/forge/groups/cad/constraint-sketch/src/lib.rs`; `commit:projects/forge@e96b679` | A 30-constraint sketch solves instantly and reports over- or under-constrained states |
| 2.10 | Code editor core | 3 | in progress | `file:docs/nodes/2.10.md`; `file:projects/forge/groups/dev/code-editor/src/lib.rs`; `file:projects/forge/groups/dev/code-editor/examples/editorcheck/main.rs`; `commit:projects/forge@852a106`; `commit:projects/forge@8aa6f01` | A 100 MB file opens; Rust and LL get completion and go-to-definition |
| 3.1 | Rigid-body physics | 6 | in progress | `file:docs/nodes/3.1.md`; `file:projects/forge/groups/physics/rigid-body/src/lib.rs`; `file:projects/forge/groups/physics/rigid-body/src/bin/replay_probe.rs`; `commit:projects/forge@22faa2d`; `commit:projects/forge@acb532f` | A 1,000-box stack stays stable; replays are deterministic |
| 3.2 | Soft body and deformables | 6 | in progress | `file:projects/crash-sim/src/solver.rs`; `commit:projects/crash-sim@2e6424c` | Your car crash simulator: a car hits a wall and deforms plausibly in real time |
| 3.3 | Fluids and smoke | 6 | in progress | `file:docs/nodes/3.3.md`; `file:projects/forge/groups/physics/fluids/src/lib.rs`; `file:projects/forge/groups/physics/fluids/examples/acceptance.rs`; `commit:projects/forge@1f0542a`; `commit:projects/forge@acb532f` | Dam-break benchmark looks right; a smoke plume renders |
| 3.4 | Destruction | 6 | in progress | `file:docs/nodes/3.4.md`; `file:projects/forge/groups/physics/destruction/src/lib.rs`; `file:projects/forge/groups/physics/destruction/examples/destruct_check.rs`; `commit:projects/forge@c5c03f8` | A wall shatters into rigid-body chunks |
| 3.5 | Path tracer | 5 | in progress | `file:docs/nodes/3.5.md`; `file:projects/forge/groups/render/path-tracer/src/lib.rs`; `file:projects/forge/groups/render/path-tracer/examples/acceptance.rs`; `commit:projects/forge@8e5ddba` | Cornell box converges to the reference; the same material looks consistent in 2.5 and 3.5 |
| 3.6 | Procedural geometry | 5 | in progress | `file:docs/nodes/3.6.md`; `file:projects/forge/groups/model/procedural-geometry/src/lib.rs`; `file:projects/forge/groups/model/procedural-geometry/examples/node36_check.rs`; `commit:projects/forge@ca20f48` | A procedural building or terrain generator saves as a reusable asset (Houdini HDA equivalent) |
| 3.7 | Sculpting | 5 | in progress | `file:docs/nodes/3.7.md`; `file:projects/forge/groups/model/sculpting/src/lib.rs`; `file:projects/forge/groups/model/sculpting/examples/sculpt_bench.rs`; `commit:projects/forge@6e75d14` | A 5M-polygon sculpt stays interactive |
| 3.8 | Texture painting and material authoring | 5 | in progress | `file:docs/nodes/3.8.md`; `file:projects/forge/groups/image/texture-author/src/lib.rs`; `file:projects/forge/groups/image/texture-author/examples/export_wear.rs`; `commit:projects/forge@d124d0a` | A high-to-low normal map bakes cleanly; a smart-material wear pass exports straight into your engine |
| 3.9 | Rigging tools | 5 | in progress | `file:docs/nodes/3.9.md`; `file:projects/forge/groups/model/rigging-tools/src/lib.rs`; `file:projects/forge/groups/model/rigging-tools/examples/rig_biped.rs`; `commit:projects/forge@e4b30e3`; `commit:projects/forge@4a0b44c` | A biped is rigged and a walk cycle animated entirely in-tool |
| 3.10 | B-rep CAD kernel | 8 | not started | - | Import a STEP file, fillet an edge, export a STEP that other CAD opens |
| 3.11 | Parametric feature tree | 8 | not started | - | Change one dimension and the whole part regenerates correctly |
| 3.12 | Assemblies and drawings | 8 | not started | - | A 10-part assembly moves correctly through its mates; drawings export to DXF |
| 3.13 | CAM | 8 | not started | - | G-code simulates cleanly in a third-party viewer |
| 3.14 | EDA | 8 | not started | - | A small board design passes a fab's online Gerber check |
| 3.15 | Compositor and color grading | 9 | not started | - | Key a green screen, grade it, and track a patch onto a moving surface |
| 3.16 | Nonlinear video editing | 9 | not started | - | Edit and export a 10-minute 4K piece with no dropped frames |
| 3.17 | Motion graphics | 9 | not started | - | Recreate an animated title sequence |
| 3.18 | DAW features | 9 | not started | - | Record and mix a multitrack song |
| 3.19 | FEM solver | 10 | not started | - | Cantilever-beam deflection is within 1% of the analytic answer |
| 3.20 | CFD | 10 | not started | - | Lid-driven cavity matches the Ghia benchmark |
| 3.21 | Multiphysics | 10 | not started | - | A thermal-expansion problem matches a published COMSOL tutorial result |
| 3.22 | Block-diagram simulation | 10 | not started | - | A PID controller holds a motor model on target, shown on a scope |
| 3.23 | Matrix language and notebook | 10 | not started | - | A MATLAB signal-processing tutorial reproduces end to end |
| 3.24 | GIS core | 10 | not started | - | Load OSM data and a DEM, reproject, and measure distances correctly |
| 3.25 | Debugger and profiler | 10 | not started | - | Debug both a Rust program and an LL program from the editor |
| 3.26 | Semantic code index | 10 | not started | - | A project-wide rename is safe; dead-code inspection is correct |
| 4.1 | Game runtime | 7 | not started | - | A small playable build runs on another PC |
| 4.2 | Game editor | 7 | not started | - | A level of EVOLUTION or Habit is built entirely inside Broadsword |
| 4.3 | DCC Studio | 5 | not started | - | Model, rig, animate and render a character from nothing |
| 4.4 | Image and Texture Studio | 5 | not started | - | A hero asset is painted, textured and exported |
| 4.5 | CAD Studio | 8 | not started | - | A real part is designed and then 3D printed or milled |
| 4.6 | Media Studio | 9 | not started | - | A finished video with a mixed soundtrack is delivered |
| 4.7 | Audio Studio | 9 | not started | - | A finished mixed track |
| 4.8 | Sim and Analysis Studio | 10 | not started | - | The whole benchmark suite passes from one app |
| 4.9 | Dev Studio | 10 | not started | - | You develop Broadsword inside Broadsword (the self-hosting milestone) |
| 4.10 | EDA Studio | 8 | not started | - | A board gets manufactured and works |
| 4.11 | Geo Studio | 10 | not started | - | A printed map is produced, and real terrain feeds into the game engine |
| 5.1 | Unified asset database | 12 | not started | - | Edit a texture in the Image Studio and it updates live in the engine and the DCC |
| 5.2 | Live link and round-trip | 12 | not started | - | A CAD part goes through FEM and lands in the game with its physical properties intact |
| 5.3 | AI agent layer | 2, 12 | in progress | `file:docs/nodes/5.3.md` | An agent builds a simple level from a text brief using only the public API |
| 5.4 | Studio UI shell | 11 | not started | - | Switch Model → Paint → Engine → Edit in one window without losing context |

## Notes on the in-progress rows

- 0.1: a one-command build, test and check exists (`broadsword build|test|check`) with disk guard and cleanup; there is no CI yet (no `.github/`), so the node is not done.
- 0.2: the shared math library is in `projects/foundation` (`a26acb6`, rebuilt locally; Vec2-4, Mat3/4, Quat, Transform, Aabb3, Ray/Plane/Sphere/Triangle intersection, seeded RNG, reference tests, and 100k seeded fuzz per precision). The older renderer, crash-sim, and forge math copies are not yet unified onto it. See `docs/nodes/0.2.md`.
- 0.3: SlotMap, Arena, SpatialHash, Octree, and BVH exist in `projects/foundation` (`4df369d`) with brute-force equality tests and release speedup benchmarks (spatial hash 72.22x, octree 26.59x, BVH 32.89x closest-hit / 71.19x any-hit). Drop-leak checks pass; ASan/Miri sanitizer runs still need nightly. See `docs/nodes/0.3.md`.
- 0.4: a fixed `ThreadPool` (`parallel_for`, deterministic `parallel_reduce`, lowest-index panic reporting) and DAG `TaskGraph` exist in `projects/foundation` (`75205bb`). Release `speedup` measured 2.00x at 2 workers, 3.31x at 4 workers, and 6.48x at 8 workers (efficiency 0.810). See `docs/nodes/0.4.md`.
- 0.5: `Value`, canonical text (`bstext 1`), canonical binary (`BSBN`), symmetric encode/decode depth limits, and `{ schema, data }` `MigrationRegistry` exist in `projects/foundation` (`506e3f5`). See `docs/nodes/0.5.md`.
- 0.6: `Command<D>` and `History<D>` with merge, groups/rollback, and cap exist in `projects/foundation` (`ac6f3b3`); `ten_thousand_random_edits_full_undo_and_redo` and 5-seed model walks pass. Not yet wired into an editor UI. See `docs/nodes/0.6.md`.
- 0.7: Windows FFI `HotPlugin` host with versioned C ABI, shadow-copy non-locking reload, live state handoff, and filename allow-list exists in `projects/foundation` (`db164a4`), tested with live `rustc` cdylibs. See `docs/nodes/0.7.md`.
- 0.8: the MCP server makes Broadsword's own tools agent-drivable; there is no embedded scripting language or UI to drive.
- 0.9: golden-image tests (`projects/render`), job logs (`crates/broadsword`), and `foundation::trace` / `foundation::log` (`fceade7`, Chrome Trace Event JSON export, 2.27x disabled-span overhead) exist. No recorded viewer session yet. See `docs/nodes/0.9.md`.
- 1.1: `projects/forge/groups/shell/window-input` (`894af42`) provides std-only Win32 multi-window input (`WindowHost`), `QpcClock`/`FakeClock` latency logging (`wininput 1`), and pen pressure/tilt/rotation decoding (`6/6` tests passing). Live tablet hardware curve remains open. See `docs/nodes/1.1.md`.
- 1.2: `projects/forge/groups/shell/gpu` (`91438cb`) runs WGSL prefix-sum, matmul, and raster triangle parity across Vulkan and DX12 (`wgpu` 24) on NVIDIA GeForce RTX 4050 (`compute-int` 0 mismatches, `compute-float` `ulp_ab=0` / `ulp_acpu=11` <= 16, `render` `bad_ab=0`, `10/10` tests passing). Tagged release milestone pending. See `docs/nodes/1.2.md`.
- 1.3: `projects/forge/groups/shell/vector2d` (`1ce7fda`) is a std-only CPU 2D renderer (flattening, scanline non-zero/even-odd fill, strokes, gradients, clipping, `schema=1` display list, SVG subset, std-only PNG decoder, `v2d_render` C ABI); `svgcheck` passes 40/40 cases against independent references (`17/17` tests passing). GPU path awaits `1.2` wiring under ADR 0004 boundaries. See `docs/nodes/1.3.md`.
- 1.4: `projects/forge/groups/shell/text` (`aa8eca9`, boundary hardening `1bcf54f`) implements SFNT loading (`ttf-parser`), shaping/ligatures (`rustybuzz`), UAX#9 bidi (`unicode-bidi`), ordered fallback, deterministic glyph rasterization, 1M-line virtual scroll (`p99_ms=7.86`, `max_ms=9.84`, `138.80 MB` heap), `bwtext 1` wire format, and C ABI handles (`34/34` tests passing). See `docs/nodes/1.4.md`.
- 1.5: `projects/forge/groups/shell/editor-shell` (`5335071`) implements integer `1/65536` `DockTree`, `schema=1` layouts with dormant preservation and 10k-edit undo/redo, binary panel protocol, lazy mode registry, themes, software painter (`shell_bench` 20 panels @ 1080p: `p99_us=4582`, `max_us=5285`, `core_copies=0`), and out-of-process `plugin_host` C ABI containment (`7/7` bad plugins refused/contained, `24/24` tests passing). Interactive `shell_live` human docking check remains open. See `docs/nodes/1.5.md`.
- 1.6, 1.7, 2.1, 2.2, 2.3, 2.4, 2.6, 2.9: headless/core crates exist in `projects/forge` and pass `broadsword test forge`; UI shell / GPU integration and final Done-when checks remain open.
- 2.8: `projects/forge/core/numerics` (`604aaa7`) provides std-only dense LA (LU, Cholesky, QR, Jacobi eigen), sparse CSR (CG, BiCGSTAB), ODEs (RK4, RK45, Backward Euler), optimization (Brent, Newton-Raphson, Levenberg-Marquardt), and radix-2 FFT, verified against analytic/reference outputs (`cargo test -p numerics` and `clippy -D warnings` clean).
- 1.8: a headless timeline crate. The tracked copy is still `projects/timeline` in this repo; nothing was removed. A ready-to-publish copy of that directory, with its history, is `publish/timeline.bundle` (`main` is `890f98a`, from source commit `5c99864`; see `publish/README.md`). One `TimelineView` scrubs an animation track, a synthetic tone track and a synthetic video track. Time is 254,016,000,000 ticks per second, and every saved file is the same bytes as before the split. Curves, a local undo stack, a versioned text format, float/PCM WAV and PPM dumps have tests. There is no window, no codec, no audio device, no C ABI and no scrub benchmark, so the Done-when line is not met. Nodes 1.5 and 0.6 are waived for this slice (see Waivers). See `docs/nodes/1.8.md` and `projects/timeline/docs/LIMITS.md`.
- 2.5: stage 4 v1 (tag `stage-4-v1-done`) is still the Lambert rasterizer and one hard shadow map on `Renderer::render`. That is what the evidence cites (`projects/render` commit `30c92c4`), and those bytes are unchanged. Graphics v2 is on the render repo HEAD. That history is backed up as Broadsword branch `render-master` at merge `78fd6a3` (PR #1). It adds an opt-in Cook-Torrance metallic-roughness path, linear light with the sRGB transfer and Khronos PBR Neutral tonemapping, a glTF 2.0 reader (`gltf` 1.4.1), hemispherical ambient plus a split-sum procedural sky, PCF shadows, and optional 2× supersampling. A directory player for a crash-sim `manifest.txt` (`gltf-replay 1`, `frame_NNNNNN.gltf`) is in review on `cursor/gltf-directory-player-42af` and is not on `render-master` yet, so it is not evidence. No TAA, bloom, GPU, captured HDR, or comparison against the Khronos sample viewer, so the Done-when line is not met. The crash-sim viewport still draws the CSV as lines. The glTF directory is a file contract, not a live viewport.
- 3.2: a node-beam solver behind a `Solver` trait; no crash-into-wall deformation demo at real time yet.
- 5.3: a headless agent session on crash-sim (`crash-sim agent`, and `--mcp` for the same five tools) can describe a node-beam scenario, run the symplectic Euler solver, read the CSV, and compare a pulse or two CSVs. Margins are the caller's; the Stage 6 margins are unchanged. The done-when line (a playable level from a text brief) is not met. The code is crash-sim commit `b9474bf` on branch `cursor/agent-sim-api-358c`, not merged. See `docs/nodes/5.3.md`.

## Waivers

Lazlo, 2026-12-01: nodes **1.5** and **0.6** are waived for the headless timeline (node 1.8) only. The waiver is this note. It does not change those nodes' own rows, and it does not mark 1.8 done.

- **1.5 UI framework and editor shell** stays `not started`. The timeline slice uses a headless `TimelineView`: layout, hit testing, scrubbing and a text draw list. It does not open a window, dock a panel, or take live input from a shell.
- **0.6 Command and undo system** stays `in progress` on its own evidence (`projects/foundation`, commit `0bb59be`). Timeline edits go through the crate's own `UndoStack` in `projects/timeline/src/edit.rs`. That stack is not foundation `History`. The timeline's 10,000-edit test is the local bar. No application uses `History` yet.

The waiver closes, and the timeline then has to use the real node instead of the stand-in, when either of these becomes true:

- A window, a dock, or live editor input paints or drives the timeline. That re-opens 1.5: the view is hosted by the shell.
- A timeline edit must share one undo stack with another mode, or must go through foundation `History`. That re-opens 0.6: the local stack is wrapped or replaced. The 10,000-edit check stays.

The Done-when line for 1.8 still needs one on-screen widget driving an animation track, an audio track and a video track. This slice has no window.

## Open decisions for Lazlo (not applied)

From CAPABILITY_ROADMAP Part 4. The stage column above follows the current mapping, so both nodes show as the table has them.

1. Move 1.7 (node graph) and 1.8 (timeline) into Foundation (stage 1). Today 1.7 is in no stage and 1.8 is in stage 9.
2. Move 2.8 (numerics core) up to Graphics or earlier. Today only its extensions are in stage 10.
