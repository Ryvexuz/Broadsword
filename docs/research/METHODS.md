# The best method for each part

Research, written 2026-12-25. Nothing here is decided; it is advice. Covers all eleven phases.

| File | Holds |
|---|---|
| This page | The answers across all parts |
| [PHASE1](PHASE1.md) | The renderer: 15 problems, three methods each |
| [PHASE2](PHASE2.md) | GPU layer, animation, physics, game runtime |
| [PHASE3](PHASE3.md) | Commands and scripts, level editor, assets, agents |
| [PHASE4](PHASE4.md) | Window, vector pictures, text, interface |
| [PHASE5](PHASE5.md) | Picture engine, brushes, sculpting, texture painting |
| [PHASE6](PHASE6.md) | Cloth, crash car, fluids, destruction, path tracer |
| [PHASE7](PHASE7.md) | Timeline, video, colour, compositor, editing, titles |
| [PHASE8](PHASE8.md) | Sound device, plugins, music studio |
| [PHASE9](PHASE9.md) | Modelling, USD, procedural, rigs, link to Blender |
| [PHASE10](PHASE10.md) | CAD, circuits, simulation, maps, code tools |
| [PHASE11](PHASE11.md) | Build, maths, containers, jobs, files, plugins, tracing |

**How sure.** Prices of other people come from the pages linked beside them. Numbers marked "≈ 740M", "my estimate" or
"my arithmetic" are mine and can be off by two times. Our own numbers come from our documents; I ran nothing. "Second hand"
means that I saw it only in a search summary. Where the column "Who uses it" has no link, it is general knowledge, not checked
that day. "Ours" was judged from the code of branch `linux/w34/W34-gizmo`.

## The short answer

Most of our methods are the right ones: bounced light, animation, networking, cloth, destruction, the CAD kernel, assets.
What is wrong falls into four groups:

1. **Work on the processor that belongs on the GPU:** particles, brushes, the compositor, live water.
2. **The same thing built twice:** thread pools, picture graphs, window code, script languages, timeline edits, code refactoring.
3. **Missing groundwork that makes everything else dearer:** compressed pictures, automatic exposure, one live profiler, one command table.
4. **Whole products as goals.** Phases 9 and 10 name fifteen companies' life work. There a link to a good free program gives 90 % for 10 %.

## (a) Merged top ten over all phases

Ranked by effect for the whole project against work. S = days, M = one to two weeks, L = more, for one agent.

| | Change | Why | Work | Sure |
|---|---|---|---|---|
| 1 | **BC7/BC5 pictures, made once at import** ([1.11](PHASE1.md#11-textures), [5.1](PHASE3.md#51-asset-database)) | 4 times less memory; less traffic in every pass. The same import step also keeps simpler models and clusters | M | High; time gain not proven |
| 2 | **Auto exposure, local exposure, a curve that keeps colour** ([1.12](PHASE1.md#12-tone-exposure-colour)) | Two faults of the blind reviews. Do it before tuning lamps | M | High |
| 3 | **Tracy and one thread pool** ([0.9](PHASE11.md#09-tracing), [0.4](PHASE11.md#04-jobs)) | Every later claim becomes measurable; ours has one locked queue, and rayon beside it | S + S | High |
| 4 | **Temporal step to 2 ms or less** ([1.8](PHASE1.md#8-smoothing-edges-and-upscaling)) | 4.5 to 8.4 ms today; it eats what it saves | M | High on the fault, medium on the cure |
| 5 | **Sun shadows that keep still things** ([1.3](PHASE1.md#3-sun-shadows)) | 2.3 ms in the game, 8 ms in the wood | M | High |
| 6 | **One command table for buttons, keys, Luau and agents** ([0.8](PHASE3.md#08-scripting-and-automation)) | Needed by every studio; makes agents good at all of them at once | M | High |
| 7 | **Link to Blender: watch the folder now, a small add-on next** ([5.2](PHASE9.md#43-dcc-studio-and-52-live-link)) | Replaces years of modelling tools for the time being | S | High |
| 8 | **Free people to start from: MHR body, ICT face, weights copied over** ([3.9](PHASE9.md#39-rigging)) | People are the weak point of the game; both have clean licences | M | High on licence, medium on looks |
| 9 | **One picture graph, joined into few shaders** ([2.1](PHASE5.md#21-raster-image-engine), [3.15](PHASE7.md#315-compositor-and-grading)) | Serves painting, compositor, grading and titles. First step (S): keep the picture below and above the active layer | L | High on the idea |
| 10 | **Four trials of a day or two before building more:** Box3D, Vello, cpal, OpenColorIO's shaders through naga ([3.1](PHASE2.md#31-rigid-body-physics), [1.3](PHASE4.md#13-2d-vector-renderer), [1.10](PHASE8.md#110-sound-device), [1.11](PHASE7.md#111-colour)) | Each could replace weeks of our own work, or settle the question | S each | High that they are worth it |

1, 2, 4 and Box3D are already taken up. **Next in the renderer:** bent normals and leaves tested with the sun behind (S), local reflection
probes (M), two-phase hiding from Bevy (M), computed sky then froxel fog (M + M), native code for Luau and places relative to the camera (S).
**Best next step elsewhere:** 10-bit video (7), plugins in a second process (8), GPU view for the path tracer (6), Netgen for real FEM meshes (10).

## (b) Take instead of build, and the other way round

| We build | Take | Licence |
|---|---|---|
| Temporal upscaler | Port Snapdragon GSR 2 as a rival to ours; ideas from Arm ASR | BSD-3; MIT |
| Hiding, sky, volumetric fog | Port from Bevy: same language, same wgpu | MIT or Apache |
| – (no picture encoder) | DirectXTex or basis_universal | MIT; Apache-2.0 |
| Ways through routers (planned) | iroh | Apache or MIT |
| Text shaping with rustybuzz, now archived | HarfRust, its successor | MIT |

| From phases 3 to 11 | Take | Licence |
|---|---|---|
| Vector pictures | Vello | MIT/Apache |
| Win32 window code | SDL3 on both systems | Zlib |
| Job queue | rayon | MIT/Apache |
| Safe cutting of models | Manifold 4 | Apache-2.0 |
| Remeshing to quads | AutoRemesher 1.2 | MIT |
| Stiff equations | diffsol | MIT |
| Meshes of CAD parts | Netgen | LGPL-2.1, dynamic |
| Refactoring of Rust | rust-analyzer | MIT/Apache |
| Overlay of maps | geo | MIT/Apache |
| Time stretching | Signalsmith Stretch | MIT |
| Points, camera, masks in footage | TAPNext, COLMAP, BiRefNet | Apache-2.0, BSD, MIT |
| Live pictures of time and memory | Tracy | BSD-3 |

| We should keep building ourselves | Why |
|---|---|
| Navigation, networking, minds, menus | Ours measure as well as the libraries, and fit our levels and scripts |
| Ocean and water shading | Open versions are samples for other engines; little code |
| The level format, saves, streaming | No library fits |
| Destruction, cloth, sculpting | Ours have the design of the leaders; the libraries would replace good code |
| Interface, node graph, timeline | They carry our commands and undo |
| Mesh structure for faces of any size | Blender's is GPL; the free ones are for clean meshes |
| 3D flow on the GPU | The known one forbids commercial use |

## (c) Where the order of work is wrong

1. **Exposure and tone come before lamps, glow and fog.** All of them are tuned by eye through the tone curve. Turning
   glowing surfaces into lamps now means tuning them twice.
2. **BC pictures come before everything that is measured in milliseconds.** They shift all timings.
3. **Sky before fog**, because fog takes its light from the sky.
4. **Do not switch temporal smoothing on by default yet.** On our card it is slower than four samples at every size measured.
5. **Water after hiding and reflections.** It needs both, and no review has asked for it.
6. **One budget for GPU work (1.2) before more simulation goes to the GPU**, since wgpu has a single queue.
7. **Motion data with a clean licence before more animation features.** The core is ahead of the data.
8. **Two points of phase 11 belong at the start:** Tracy and one thread pool.
9. **The command table (0.8) before new studio windows**, or each button is wired twice.
10. **The picture graph once, before the compositor, grading and titles**, not once in each.
11. **The Blender link (5.2) before the modelling tools (2.3).** It takes the pressure off, and shows which tools are missed.
12. **10-bit video before copying-free video.** Quality first; both touch the same code.
13. **Meshing before contact in FEM.** With voxel meshes a better solver gains nothing.
14. **Phase 10 should be cut, not only sorted.** CAD, FEM and code tools serve the project; a rival to Altium, Ansys, ArcGIS or MATLAB does not.

## (d) Free scenes, data, benchmarks

| Area | Use | Licence | Leave |
|---|---|---|---|
| Renderer | [Bistro](https://developer.nvidia.com/orca/amazon-lumberyard-bistro), [Zero-Day](https://developer.nvidia.com/orca/beeple-zero-day) | CC-BY 4.0 | [Emerald Square](https://developer.nvidia.com/orca/nvidia-emerald-square), [Sun Temple](https://developer.nvidia.com/ue4-sun-temple): non-commercial |
| Materials | [Khronos samples](https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/README.md) | Each its own | Check every model |
| Surfaces, skies | [Poly Haven](https://polyhaven.com/license), [ambientCG](https://docs.ambientcg.com/license/) | CC0 | – |
| Picture error | [FLIP](https://raw.githubusercontent.com/NVlabs/flip/main/README.md) | BSD-3 | – |
| Motion | [100STYLE](https://zenodo.org/records/8127870) | CC-BY 4.0 | LaFAN1, Bandai Namco: non-commercial. Epic's samples: Unreal only |
| Motion, large | [BONES-SEED](https://huggingface.co/datasets/bones-studio/seed/resolve/main/LICENSE.md) | Own, small firms only | Lazlo decides |
| Physics | Our own bench | – | Numbers made by one engine's authors |
| Body, face | [MHR](https://github.com/facebookresearch/MHR), [ICT-FaceKit](https://github.com/ICT-VGL/ICT-FaceKit), [Anny](https://github.com/naver/anny) | Apache-2.0, MIT, Apache-2.0 | SMPL; Anny's "smplx" option |
| Water | [SPHERIC test 2](https://www.spheric-sph.org/tests/test-02), measured dam break | None stated: test only | – |
| Crash | [2012 Camry model](https://www.ccsa.gmu.edu/models/2012-toyota-camry) | None found: test only | – |
| CAD | [NIST parts](https://www.nist.gov/ctl/smart-connected-systems-division/smart-connected-manufacturing-systems-group/mbe-pmi-validation) | Free to download | ABC set: owned by its makers |
| Circuits | [KiCad libraries](https://www.kicad.org/libraries/license/) | CC-BY-SA 4.0 with exception | – |
| Sound | [VSCO 2 Community](https://versilian-studios.com/vsco-community/) | CC0 | Practice songs without licence |
| Maps | [Overture](https://docs.overturemaps.org/attribution/), OpenStreetMap | Each its own; ODbL | – |
| FEM | [NAFEMS values](https://www.seamplex.com/feenox/tests/nafems/le10/README.pdf) in other programs' manuals | – | The books are sold |

## (e) Traps others ran into

- **Console timings that say "async".** We have no second queue. Add their full time.
- **Methods that need ray hardware** look like general ones: MegaLights, idTech 8's bounced light, Bevy's Solari.
- **An upscaler that costs more than it saves** on slow cards. Godot's manual warns of it. We are there now.
- **Reading back from the GPU** for water height or hiding stalls the processor. Compute it twice or use last frame's.
- **A sun that turns smoothly** throws away every kept shadow. Move it in steps.
- **A great tree of clusters matters more than a fast raster** (Bevy's author, after building both).
- **Benchmarks by an engine's own friends.** Rapier's shows Jolt behind on piles; ours shows it ahead. Settings decide.
- **"Free" art and motion** that may only be used in one engine or not be sold.
- **Pipelines made at first sight** cause the well-known Unreal hitches. Count them after loading; the goal is none.
- **Names that hide a bad licence:** MeshLib, FluidX3D and CoTracker3 are non-commercial; Rubber Band, SolveSpace and Freerouting are GPL;
  JUCE is AGPL or paid; ASIO is GPL or a contract. **Good news of the last year:** VST3 and AutoRemesher are now MIT.
- **Learned models** often have free code and weights with another licence, and most want CUDA, which our card lacks.
- **One plugin per process** does not scale; one process for all plugins does.
- **Frames copied between memory and GPU** kill 4K before any effect does.
- **Preview and export on two paths** never match.
- **Work of people saved in a format that follows the program's types** (rkyv) cannot be opened after the next change.
- **Hash maps have no fixed order.** Anything saved or sent over the net needs a sorted walk.
- **A GPU step longer than about two seconds** resets the driver. Cut path tracing and filters into tiles.
- **Tests on a busy machine.** Several of our own timings were taken beside a build. Take them again alone.

## For Lazlo to decide

1. ProRes: Apple wants a contract; FFmpeg reads and writes it without one. 2. ASIO: contract with Steinberg, or do without.
3. A GPL add-on for Blender that talks to us over a socket. 4. KiCad's libraries inside our download. 5. BONES-SEED motion data.
6. How much of phase 10 should stay. 7. Film pictures: our own path tracer, or Cycles as a library.

## Not found

**Phases 1 and 2:** no trusted price for ocean waves; none for BC against plain pictures on integrated graphics; no licence text for the
sample code of Gran Turismo 7's tone curve; no public numbers for Havok; the Snapdragon timings only second hand.
**Phases 3 to 11:** no measured pen delay of Photoshop or Krita; no fair comparison of OCCT with Parasolid; no neutral listening test of time
stretchers; no inner design of Resolve, Premiere or Nuke; no terms of use for the Camry model; no speed of tree walking on our card without
ray hardware; no neutral test of rayon against oneTBB; no free good library for 5-axis milling; no open server for shared live USD.
