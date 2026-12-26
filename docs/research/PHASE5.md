# Phase 5: pictures, brushes, sculpting, texture painting

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Licences and dates read on GitHub that day. "Work" as before.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 0.6 Undo | Right | Budget counted in bytes, tiles shared |
| 1.7 Node graph | Right | Same view in every studio |
| 2.1 Picture engine | **Right parts, missing the main idea** | Turn the layer stack into **one shader** |
| 2.2 Brushes | Right but on the processor | Dabs on the GPU; pen prediction |
| 3.7 Sculpting | Right but unfinished | Layers of detail over a base, not one dense mesh |
| 3.8 Texture painting | Right but unfinished | Paint through the 3D view, masks as programs |

# 2.1 Raster image engine

**The best product, news of 2026.** Adobe rebuilds Photoshop's core. Its author writes that all filters and blends
of a document are joined into one large shader made for that document. Nothing is written in between, pixels are float
only while on their way, and this gives about ten times on top of the GPU's own ten
([post, 2026-09](https://community.adobe.com/the-evolution-of-photoshop-835/introducing-the-tech-of-nextgen-engine-1641818)).
They also say that pure GPU engines struggled with huge files
([post](https://community.adobe.com/the-evolution-of-photoshop-835/rebuilding-photoshop-s-engine-35-years-in-1633349)).
These are the maker's own words; there is no outside measurement yet.

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Layer stack compiled to one WGSL shader, run per visible tile, at the zoom shown** | Photoshop's new engine; [Graphite](https://github.com/GraphiteEditor/Graphite) goes the same way with a node graph, Apache-2.0 | Filters stay editable | One pass over the screen, not one per layer. On our shared memory traffic is the limit, so the gain should be larger than on big cards (my reasoning) | Yes. We have a node graph, WGSL and wgpu | L |
| 2 | One GPU pass per layer and tile (ours) | Most GPU painters | Same picture | 50 layers = 50 reads and writes per pixel | Yes | have it |
| 3 | Tiles on the processor | Krita, older Photoshop | Exact, any size | Slow with many layers | Yes | have it as fallback |

**Ours is 2, with 3 as fallback.** Way to 1: join runs of per-pixel layers (blend, curves, levels, masks). Break only
at blurs and other filters that need neighbours. Keep one finished picture below and one above the active layer: then
painting costs three layers, whatever the document has. **That cache alone is most of the gain for painting. Do it first
(S).**
Large files: tiles on disk in the working folder, only tiles in view on the GPU, and a small version for zoomed out.
**Traps:** compile time of a new shader: draw with 2 until 1 is ready. 16 textures per stage in base wgpu limits, so
put tiles in arrays. Blend in the same space as Photoshop (usually not linear) or files will look different.
**Test:** 16k × 16k, 50 layers, stroke with 60 frames; blend results against the W3C formulas and Krita.
**Sure:** high for the idea, medium for the size of the gain.

# 2.2 Brush engine

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Dabs stamped by the GPU into the active tiles** | GPU painting apps in general; I found no engine write-up from a leading one | Large soft brushes cost nothing | A few draws per frame | Yes | M |
| 2 | Dabs on several processor threads (ours) | Krita computes strokes there | Exact, easy smudging | Large brushes at high resolution lag | Yes | have it |
| 3 | [libmypaint](https://github.com/mypaint/libmypaint), ISC licence, last release 2020 | MyPaint, Krita's MyPaint brushes | Loved natural brushes, settings by curves | Processor | Yes, C | S as an extra |

Feel matters more than looks: (1) read every pen event, not one per frame; (2) draw the stroke straight to the screen
before the document is ready; (3) guess the next 10–20 ms of the pen and take the guess back. I found **no measured
delays** for Photoshop or Krita, only users' guesses, so the test in the roadmap needs a camera and a tablet.
Same stroke, same result on both paths: keep ours as the judge. Read Photoshop's `.abr` tips and Krita's bundles for
content, but check each pack's licence. [Ciallo](https://github.com/ShenCiao/Ciallo) shows vector strokes on the GPU;
it is AGPL, so read only the paper. **Sure:** high.

# 3.7 Sculpting

**Blender's lesson.** Its 4.3 rewrite made brushes about 8 times and opening 5 times faster, mostly by better search
trees and by sending only what changed to the card; 16 million faces open in 1.9 s
([post](https://code.blender.org/2024/11/this-summers-sculpt-mode-refactor/)). ZBrush stays the measure; I found only
opinions about its speed.

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Base mesh + levels of subdivision with stored offsets (multires)**, brushes on processor threads, changed pieces sent to the card | ZBrush, Mudbox, Blender | Go down, change shape, go up: detail stays. Animation-ready | Offsets are small | Yes; we have `multires` | M |
| 2 | One dense mesh that grows and shrinks under the brush (ours, `dyntopo`) | ZBrush Sculptris, Blender | Free start | Slow above some millions; no levels | Yes | have it |
| 3 | Volume of distances, meshed as you go | 3D-Coat, SDF modellers | Joins and holes without thought | Memory; soft edges | OpenVDB, Apache-2.0 | L |

Work goes 2 → remesh → 1. That is why remeshing is the missing link:

| Rank | Quads from any mesh | Licence and state | Quality |
|---|---|---|---|
| 1 | **[AutoRemesher](https://github.com/huxingyi/autoremesher)** | **MIT since 2026** (was GPL), 1.2 of 2026-08; on Geogram and libigl | Good, sharp edges; try it on our models |
| 2 | [Instant Meshes](https://raw.githubusercontent.com/wjakob/instant-meshes/master/LICENSE.txt) | BSD-style, no change since 2019 | Fast, small faults |
| 3 | [QuadriFlow](https://github.com/hjwdzh/QuadriFlow) | BSD-style main licence, some MPL-2.0 parts, none since 2019; Blender has it | Fewer odd points |

[QuadWild](https://github.com/nicopietroni/quadwild) is better by reputation but GPL: **no**. For a quick even mesh, use
our own voxel remesh. **Speed on our machine:** draw through the cluster path of the renderer, and store pieces of about
1,000 faces, so a stroke sends a few pieces only. 5 million at 60 frames then is mostly a question of drawing.
**Test:** a script of strokes at 1, 5, 10 million; same in Blender. **Sure:** high.

# 3.8 Texture painting and materials

**The best product.** Substance Painter keeps strokes, not pixels, so resolution can change later; it uses sparse
virtual textures for the view since 2018.3 ([Adobe's docs](https://helpx.adobe.com/substance-3d-painter/features/sparse-virtual-textures.html),
from a search summary, the page refused my reader).

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| **Paint on the model** | **Project the dab from the view: draw the mesh in UV space, test depth, write all channels at once.** One draw per dab, no seams if the edge is widened by a few pixels. M | Ray to surface, stamp in UV: seams, distorted. | Paint flat. | near 2, on the processor |
| **Smart masks** | **Small WGSL programs over baked maps (curvature, corners, height, position)**, joined into one shader as in 2.1. M | Baked masks | By hand | wear layers exist |
| **Baking** | **Own rays with Embree** ([Apache-2.0, 4.5](https://github.com/RenderKit/embree)), already in our path tracer: normal, corners, curvature, thickness. S–M | On the GPU by compute | By nearest point | own baker |
| **UV tiles (UDIM)** | **Every tile its own page set, only pages in view on the card**, as with 2.1 | All at full size | One tile | none |
| **Material format** | **[MaterialX](https://github.com/AcademySoftwareFoundation/MaterialX) 1.39.6 with OpenPBR**, Apache-2.0 | glTF sets | Own | glTF sets |

[ArmorPaint](https://raw.githubusercontent.com/armory3d/armortools/main/license.md) is under the zlib licence and
active: the best open code to learn from, node-based. **Test:** bakes against Blender's; one public tutorial.
**Sure:** high.

# 0.6 Undo and 1.7 Node graph

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Undo of pictures and meshes | **Keep old tiles or pieces, shared, with a budget in bytes; oldest go to disk** | Command and its reverse | Whole copies | 2 for documents, 1 where tiles exist |
| Branches | Snapshots by name | Tree, as in Emacs | Straight line | 3; names are enough |
| Large node graphs | **Compute only what changed and what is looked at; results kept by hash** (as Houdini does, by its reputation) | All in order | – | 1 |
| Reuse | **Subgraph as a file with a version** | Copy | – | 1 |

Give budgets one owner: undo, tiles and previews share 14 GB with the graphics card. **Test:** two hours of recorded
painting inside 1 GB. **Sure:** high.

# 4.4 The studio

Not a method but an order: big view in the middle, 2D and 3D side by side on the same document, one brush for both.
Build 2.1's cache, then GPU dabs, then painting on the model: each is useful alone, and all share tiles and shader.
