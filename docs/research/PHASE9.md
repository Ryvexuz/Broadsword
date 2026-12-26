# Phase 9: making 3D models, rigs and links to other programs

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Licences and dates read on GitHub that day. "Second hand" means I
saw it only in a search summary.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 2.3 Mesh kernel | **Wrong base for modelling by hand** (triangles only) | A second structure for faces of any size |
| 2.4 Scene | Right | Real layers and variants through the same edit commands |
| 3.6 Procedural | Right frame, almost empty | Fields: one small program over all points; reuse the kernel |
| 3.9 Rigging | Right but unfinished | Weights by copying from a good body, face shapes from ICT |
| 4.3 DCC Studio | – | Do not chase Blender; link it, own the level and the character |
| 5.2 Live link | Right inside, nothing outside | A small Blender add-on that sends changes |

**The honest question for phase 9.** Blender is free, and people like modelling in it. A full modeller is years of
work. **90 % for 10 %: the live link to Blender first (5.2), then the few modelling tools that a level needs, then the rest.**

# 2.3 Mesh kernel

**The best product.** Blender's BMesh: faces with any number of corners, each corner linked round its face and round its
edge; loose edges and edges with three faces are allowed (second hand; their pages refuse my reader).
**Ours** stores half-edges of **triangles only**. That is right for cutting, collisions and remeshing, wrong for modelling: a loop
cut needs quads, and extrude makes them.

| Rank | Base structure | Who uses it | Quality | Fits | Work |
|---|---|---|---|---|---|
| 1 | **Corner-based faces of any size, with radial links (as BMesh), written in Rust; triangles made only for drawing** | Blender | Every tool possible | Yes. Read the papers and docs, not Blender's GPL code | L |
| 2 | Half-edges with n-sided faces: [geometry-central](https://github.com/nmwsharp/geometry-central), MIT, C++ | Research | Clean, needs manifold faces | Yes | M |
| 3 | Triangles with quads marked on top (ours extended) | Some CAD viewers | Breaks at bevel | Yes | S, dead end |

**Why 1.** Users make broken geometry all day; a structure that forbids it fights them. Keep the triangle kernel for the rest.

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Union, cut | **[Manifold](https://github.com/elalish/manifold)** 4.0 (2026-12), Apache-2.0, C++: guarantees a closed result | Our boolean with exact predicates | CGAL: GPL parts, no | 2; race them on 1,000 random pairs |
| Subdivision | **Ours (Catmull-Clark) on the processor** | [OpenSubdiv](https://github.com/PixarAnimationStudios/OpenSubdiv) 3.8: limit surface, creases, GPU; Pixar's own licence, Apache-like | – | 1 |
| Bevel | **Own: offset edges, a small grid at each corner** | – | – | none. The hardest tool; allow 2 to 4 times the time of the others |
| Quads from triangles | See [phase 5, sculpting](PHASE5.md#37-sculpting) | | | |

Order of tools: extrude, inset, loop cut, bridge, dissolve, knife, **bevel last**. Live modifiers: keep the list as a small graph
of 3.6, so there is one engine only.
**Leave** MeshLib: its licence is [non-commercial](https://raw.githubusercontent.com/MeshInspector/MeshLib/master/LICENSE).

| Rank | UV unwrapping | Who | Quality | Licence |
|---|---|---|---|---|
| 1 | **Seams by hand or by angle, then angle-true start (ours: LSCM) and some rounds of SLIM** | Blender's "minimum stretch" is SLIM; author: 5 rounds beat the old ways (second hand) | Little stretch, no flips | [libigl](https://github.com/libigl/libigl) has SLIM: MPL-2.0 core; keep away from its GPL folder |
| 2 | [xatlas](https://github.com/jpcy/xatlas) or [UVAtlas](https://github.com/microsoft/UVAtlas), fully automatic | Godot, Bevy tools; DirectX | Many small islands. Good for light maps | MIT both; xatlas is quiet, UVAtlas alive |
| 3 | [PartUV](https://github.com/EricWang12/PartUV): learned parts, few islands | Research 2025 | Best automatic by its paper | Apache-2.0 code; packing needs a paid tool; made for CUDA |

**Test:** same operation in headless Blender, compare point by point; 10,000 random operations with our integrity check.
**Sure:** high.

# 2.4 Scene and USD

**The best product.** Pixar's OpenUSD 26.11. **Ours** reads and writes through the Rust crate
[openusd](https://github.com/mxpv/openusd) (MIT, 0.9 of 2026-11, layers and variants, no C++) and, as an option, Pixar's own library.

| Rank | Method | Quality | Work |
|---|---|---|---|
| 1 | **Rust crate for daily work, Pixar's as judge and for odd files** (ours) | Good; the crate is young, one main author | have it |
| 2 | Pixar's library only | Complete | Large C++ build, many plugins to ship | 
| 3 | Own small format + USD export | Fast, but loses layers | – |

Add: edits go to a chosen layer; variants shown as a menu; `usdchecker` in the tests. The level format stays ours
([phase 2](PHASE2.md)); USD is for exchange. **Trap:** units and up-axis; every program differs. **Sure:** high.

# 3.6 Procedural geometry

**The best product.** Houdini: every step is a node, small programs run over all points at once, and
[chains without outside references run in place and in parallel](https://www.sidefx.com/docs/houdini/model/compile.html).
**Ours**: typed graph, asset format and undo are there, but only a handful of steps (box, move, repeat, merge, one script per face).

| Rank | Method | Who uses it | Quality | Fits | Work |
|---|---|---|---|---|---|
| 1 | **Fields: a formula drawn as nodes, compiled once, run over blocks of points on all cores** | Blender's Geometry Nodes | Easy to learn, fast | Our node graph; fits | M |
| 2 | Text programs per point: Luau, native code on | Houdini's VEX in spirit | Free, for experts | Have Luau; slower than 1 (no wide registers) | S, add after 1 |
| 3 | Same formulas on the GPU | Houdini with OpenCL | Millions of points | WGSL from the same nodes | L, later |

First twenty steps by use: grid, line, circle, scatter, copy to points, extrude, boolean, subdivide, bevel, sweep along curve, resample
curve, noise, attribute set, attribute from neighbour, ray, group by formula, delete, merge, switch, for each piece. With these,
fences, roads, houses and stairs work. Attributes are columns, shared until written. Volumes: OpenVDB later.
**Test:** three public Houdini exercises; time against Blender. **Sure:** high.

# 3.9 Rigging

**The best product.** Maya with mGear or Advanced Skeleton. **Ours:** skeleton, weights, dual quaternions, FABRIK, constraints. The
shape is right. Missing: tools to bind and paint, face shapes, corrections, controls.

| Rank | Automatic weights | Quality | Cost | Fits |
|---|---|---|---|---|
| 1 | **Copy from one well-made body to any other figure or garment**, with [fill-in where the match is poor](https://github.com/rin-23/RobustSkinWeightsTransferCode) (MIT) | Best for people and clothes; keeps handwork | One sparse solve | Yes, Rust |
| 2 | Heat or biharmonic weights ([libigl](https://github.com/libigl/libigl), MPL-2.0) | Good for any figure | Needs a clean, closed mesh | Yes |
| 3 | Learned: [UniRig](https://github.com/VAST-AI-Research/UniRig) (MIT), [Puppeteer](https://github.com/Seed3D/Puppeteer) (Apache-2.0) | Also finds the bones; animals, monsters | Wants CUDA; trained on models with mixed licences | Beside the program only |

| Rank | Body and face to start from | Licence | Note |
|---|---|---|---|
| 1 | **[MHR](https://github.com/facebookresearch/MHR)**: body with 7 levels of detail, 72 face expressions, learned corrections | Apache-2.0, active | Best free one I found; also runs without their C++ |
| 2 | [Anny](https://github.com/naver/anny): all ages, on MakeHuman's CC0 data | Apache-2.0 | **Its "smplx" option is non-commercial: leave it off** |
| 3 | [ICT-FaceKit](https://github.com/ICT-VGL/ICT-FaceKit): head with Apple's 52 face shapes, split left and right | MIT, unchanged since 2020 | Best base for faces: matches phone capture |

MakeHuman's output is [CC0, its code GPL](https://raw.githubusercontent.com/makehumancommunity/mpfb2/master/LICENSE.md): use the results, not the code.
SMPL needs a paid licence for products (second hand). **Why this matters:** the game's people were the weak point; 1 + 3 give a clean start.
Deformation: keep dual quaternions, add corrective shapes at elbow, shoulder, hip. For the game bake to ordinary blend shapes.
**Test:** same pose in Blender with same weights, largest distance under 0.1 mm. **Sure:** high on method, medium on MHR's look.

# 4.3 DCC Studio and 5.2 Live link

| Rank | Link | Who uses it | Quality | Work |
|---|---|---|---|---|
| 1 | **Small Blender add-on: listens for changes, sends only changed objects as glTF or raw arrays over a local socket** | Paid Unreal links do this; an old open example, [BlenderLiveUpdate](https://github.com/CedricGuillemet/BlenderLiveUpdate), MIT, 2022 | Under a second for normal objects | S |
| 2 | Watch the folder: Blender saves, we load again | Godot, Bevy | 1 to 5 seconds; no code in Blender | S: have a file watcher |
| 3 | USD layers shared live | Omniverse with its server Nucleus | Many people at once | L; I found no open server for it |

**Do 2 today, 1 next.** The add-on would be GPL-3: [Blender's own add-on site demands it](https://extensions.blender.org/terms-of-service/). It only talks to us
over a socket, so I believe our code stays free. I am no lawyer: **Lazlo should confirm that reading.** Send name, transform, mesh, material, one message each; an
identity stored in the object, not its name. The way back (level to Blender) later. **Test:** move one point of a 100,000-face mesh, time to picture.

**4.3:** one window, three modes: model, bind, animate; the same edit commands as the level. **Sure:** high.
