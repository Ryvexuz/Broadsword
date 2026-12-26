# Phase 6: soft bodies, crashes, fluids, destruction, film pictures

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Licences and dates read on GitHub that day. "Second hand" means I
saw it only in a search summary.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 3.2 Cloth | Right method, one part missing | Contact that cannot pass through |
| 3.2 Crash car | Right for driving, thin for crash proof | More nodes, contact of parts with each other, beams that bottom out |
| 3.3 Fluids | **Right equations, wrong place** | MLS-MPM on the GPU for the game; bake smoke to pictures |
| 3.4 Destruction | Right, and further than the roadmap says | A tree of clusters, small dust as particles |
| 3.5 Path tracer | Right but unfinished | **Move the preview to the GPU; noise-based stopping first** |

# 3.2 Soft bodies

**The best product.** Houdini's Vellum is [extended position based dynamics (XPBD)](https://www.sidefx.com/docs/houdini/vellum/overview.html).
**Ours is the same method:** small steps, stretch, seams and bending solved as XPBD. So we do not need a new solver.

| Rank | Cloth and flesh | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **XPBD with many small steps** (ours) | Vellum | Good looks; stiffness depends a little on steps | Low, runs on threads | Yes | have it |
| 2 | **[Vertex block descent, AVBD](https://graphics.cs.utah.edu/research/projects/avbd/)** | Roblox research; a solver in [Newton](https://github.com/newton-physics/newton) | Always stable; stiff and soft together | Makers: 3.5 ms for a large scene on an RTX 4090 without contact search (second hand) | Demo code is MIT: [2D](https://github.com/savant117/avbd-demo2d), [3D](https://github.com/savant117/avbd-demo3d); a [WebGPU port](https://github.com/sbobyn/three-avbd), MIT | M |
| 3 | Barrier methods, never pass through: [IPC Toolkit](https://github.com/ipc-sim/ipc-toolkit) (MIT), [ppf-contact-solver](https://github.com/st-tech/ppf-contact-solver) (Apache-2.0) | Film, fashion | The best contact | Seconds per picture; ppf wants a GPU with CUDA, ROCm or Metal | As an offline judge only | S to compare |

**Why 1.** We have it, and it is what the best product uses. Take 2 if one solver should do stiff boxes, ropes and flesh
on the GPU: the WebGPU port proves that it runs without CUDA. Use 3 once, to make the answer our cloth is measured against.
**What is missing:** passing through at speed. Add continuous contact for points against triangles and a thickness.
**Test:** cloth on a turning ball, three layers, hard pull; count crossings; the goal is none. **Sure:** high.

## The crash car

**The best product.** BeamNG: [points with mass, beams that only hold a length](https://beamng.com/game/about/physics),
moved 2,000 times a second ([their manual](https://documentation.beamng.com/beamng_tech/tools/cosimulationeditor/tight_coupling/),
second hand). Community rule: about one car per core. **Ours is the same method** at 1,000 steps a second by default,
with 40 nodes and 240 beams; our own notes give 0.005 ms per step. A car of 400 nodes and 4,000 beams would then
cost roughly 0.1 ms per step, or 10 to 20 % of one core at 2,000 steps (my estimate). **There is room for a real car now.**

| Rank | Method | Who uses it | Quality | Cost | Work |
|---|---|---|---|---|---|
| 1 | **Points and beams, 300 to 700 nodes, explicit, 2,000 steps/s**, a skin that follows | BeamNG | Best driving feel and credible dents | Part of one core | M |
| 2 | 1 + solid elements that harden in the crush zone (our own plan M5) | – | Better crash curve | Our note: 5 to 10 times slower than real time | L |
| 3 | Shell elements, as crash laboratories do | LS-DYNA | True folds | The public car model needs [11 hours on 16 cores for 0.12 s](https://www.ccsa.gmu.edu/models/2012-toyota-camry) | not for us |

**Take 1 for the game.** For proof against tests, do the two cheap things in our notes before 2: beams that stiffen when
squeezed flat, and contact between the car's own parts. We have neither.
**Data:** the 2012 Camry model has 2.25 million elements and was checked against full crash tests. I did not find its terms
of use: ask before shipping anything made from it. **Hard:** tyres and suspension decide the feel, not the body.
**Sure:** high for 1, medium for the price.

# 3.3 Fluids and smoke

**The best product.** Houdini solves water with particles in a grid (FLIP) and smoke in sparse grids. Games do not run
these live: Epic advises [2D gas live, 3D for films, or baked into picture strips](https://dev.epicgames.com/documentation/en-us/unreal-engine/fluid-simulation-in-unreal-engine-overview).
**Ours:** FLIP, SPH, smoke, fire and pressure solver exist, on the processor, on a dense grid. Good as a judge, not as a tool.

| Rank | Live water in the game | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **MLS-MPM in compute shaders + surface drawn from depth** | [WaterBall](https://github.com/matsuoka-601/WaterBall), MIT, WebGPU | Splashes, pours, buckets | Author: [about 100,000 particles live on an integrated GPU, SPH only 30,000](https://tympanus.net/codrops/2025/02/26/webgpu-fluid-simulations-high-performance-real-time-rendering/) | Yes, atomics are enough | M |
| 2 | Heights on a grid (see phase 1, water) | Most games | Rivers, waves; no splashes | Under 1 ms | Yes | S |
| 3 | FLIP on the GPU | Houdini, films | Best large water | Pressure solve is heavy for us | Yes | L |

| Rank | Smoke and fire | Quality | Cost | Work |
|---|---|---|---|---|
| 1 | **Simulate offline, bake to a strip of pictures with motion vectors and light directions** | What most games ship | A textured card | S: we have the solver |
| 2 | 2D live on the GPU, or a small 3D box | Reacts to the player | Users report about 6 ms just to draw a kept 3D gas (second hand) | M |
| 3 | [NVIDIA Flow](https://github.com/NVIDIA-Omniverse/PhysX) (BSD-3, sparse, Vulkan and D3D12) | Live 3D fire | Made for large cards; not wgpu, so its shaders must be ported | L |

| Rank | Film quality, offline | Licence |
|---|---|---|
| 1 | **Our FLIP and smoke, on threads and in sparse blocks, saved as [OpenVDB](https://github.com/AcademySoftwareFoundation/openvdb)** | Apache-2.0, release 14 of 2026-10 |
| 2 | [SPlisHSPlasH](https://github.com/InteractiveComputerGraphics/SPlisHSPlasH), particles only | MIT, 3.0 of 2026-12 |
| 3 | Newton's implicit MPM: sand, snow, mud | Apache-2.0, wants CUDA |

**Why this order.** Two different jobs. The game needs 100,000 cheap particles; the studio needs a good answer overnight.
One solver for both serves neither. **Pressure:** ours uses conjugate gradients with SSOR; with a multigrid
as preconditioner the count of rounds stops growing with the grid. That is the best single step for the offline part.
**Test:** dam break with free data: [SPHERIC test 2](https://www.spheric-sph.org/tests/test-02) gives the measured heights
and pressures as a spreadsheet; no licence text there. **Trap:** our blue water needs a drawn surface that hides the
grains; most of the look is in the smoothing of depth. **Sure:** high.

# 3.4 Destruction

**The best product.** Unreal Chaos breaks models beforehand, then holds pieces in
[clusters that move as one body; links have a strain limit; a cache plays large scenes back](https://dev.epicgames.com/documentation/en-us/unreal-engine/destruction-overview).
Epic names no number of pieces. **Ours** has cutting of closed models, a graph of what holds what, stress, and walls of
10,000 pieces. That is the same design. The node says "far"; I would say the core is close and the rest is missing.

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Cut beforehand, clusters in levels, links with limits; below a hand's size only particles** | Chaos | Whole wall is one body until hit | Only broken parts cost | Yes; ours + levels | M |
| 2 | [Blast](https://github.com/NVIDIA-Omniverse/PhysX) (BSD-3, inside the PhysX repository) | NVIDIA's games | Support graph, stress solver, ready | Processor, engine-neutral C++ | Yes, bind | M |
| 3 | Bake the great collapse, play it back | Films, set pieces | As good as Houdini | Almost none | Yes | S, needs a recorder |

**Why 1.** We have most of Blast's parts, so 2 would replace good code. Read its stress solver as a second opinion.
Do 3 for the set pieces of the game: 10,000 pieces that fly at once are hard for every solver, but cheap to replay.
**Feel:** dust, splinters, sound and a camera shake at the moment of breaking hide the cut lines. Give inner faces their
own material and bent edges. **Traps:** pieces that never sleep; models that are not closed. **Test:** mass before =
mass after; 10,000 pieces with 60 frames; a bridge falls when its pillar goes. **Sure:** high.

# 3.5 Path tracer

**The best product.** Arnold and Cycles: all light by paths, many-light tree, guided paths, noise-based stopping, volumes,
motion blur, and a learned denoiser. [Cycles](https://www.cycles-renderer.org/) is Apache-2.0. **Ours** has a tree of
triangles, lamps chosen by a light tree, hair, skin, Embree and OIDN as options. It has no volumes, no motion blur, no
displacement, and stops after a fixed count.

| Rank | Where it runs | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Compute shaders with an 8-wide packed tree**, one step of all paths at a time | [tinybvh](https://github.com/jbikker/tinybvh) (MIT) builds the tree; [three-gpu-pathtracer](https://github.com/gkjohnson/three-gpu-pathtracer) (MIT) as example | Same pictures | tinybvh's author: up to 5 billion rays/s on an RTX 5080 laptop without its ray hardware. **≈ 740M: 100 to 400 million** (my conversion) | Yes, needs no ray hardware | L |
| 2 | Processor with Embree (ours) | Arnold, Cycles | The reference | Embree 4.5, Apache-2.0 | Yes | have it |
| 3 | **Cycles as a library** or by file | Blender | Everything finished | C++; large; processor only on our card, as its AMD path needs HIP | Apache-2.0 | M |

**My advice: 1 for the view in Studio, 2 for the last picture, 3 as judge.** If film pictures are wanted soon and
owning the renderer does not matter, 3 is "90 % for 10 %": send USD to Cycles. That is a choice for Lazlo.

Order of features, by gain per day:

| | Feature | Best method | Work |
|---|---|---|---|
| 1 | Stop by noise | Compare two halves of the samples per tile, stop below a limit | S |
| 2 | Denoiser on by default | [OIDN](https://github.com/RenderKit/oidn) 2.5.1, Apache-2.0. Supports RDNA 2 and newer; ours is RDNA 3 | S |
| 3 | Motion blur | A random time per path, two poses per tree node | M |
| 4 | Volumes | Null-collision tracking over a coarse grid of maximum density; NanoVDB for data | M |
| 5 | Guided paths | [Open PGL](https://github.com/OpenPathGuidingLibrary/openpgl), Apache-2.0. Its own page warns against production use | M, later |
| 6 | Displacement | Cut to small triangles at load. Simple, eats memory | S |

**Trap:** the display driver resets when one compute call runs too long. Split the picture into tiles of a few ms.
**Test:** same scene in Cycles, same minutes, error against a picture with very many samples, measured with FLIP.
**Sure:** high for the order; medium for the speed on our card.
