# The best method for each part

Research, written 2026-12-25. Nothing here is decided; it is advice. Covers phases 1 and 2 so far.

| File | Holds |
|---|---|
| This page | The answers across all parts |
| [PHASE1.md](PHASE1.md) | The renderer: 15 problems, three methods each |
| [PHASE2.md](PHASE2.md) | GPU layer, animation, physics, game runtime |
| PHASE3.md to PHASE11.md | Not written yet |

**How sure.** Prices of other people come from the pages linked beside them. Numbers marked "≈ 740M" are my own
conversion and can be off by two times. Our own numbers come from our documents; I ran nothing. What I only saw in a
search summary is marked so.

## The short answer

Most of our methods are the right ones. Unreal chose the same kind of bounced light for weak hardware in 2026, our
animation core uses the best open library, our networking has the standard shape. Three things are wrong and cheap to
fix: **pictures are not compressed, exposure is fixed, particles run on the processor.** One thing is right but far too
costly: **temporal smoothing takes 4.5 to 8.4 ms** of a 16 ms picture.

## (a) Ten changes, most effect for least work first

| | Change | Why | Work | Sure |
|---|---|---|---|---|
| 1 | **BC7/BC5 pictures, made at import** ([1.11](PHASE1.md#11-textures)) | 4 times less memory; less traffic in every pass. We use none | M | High; time gain not proven |
| 2 | **Auto exposure, local exposure, a curve that keeps colour** ([1.12](PHASE1.md#12-tone-exposure-colour)) | Two faults of the blind reviews: black nights, pale colours. Do it before tuning lamps | M | High |
| 3 | **Temporal step to 2 ms or less** ([1.8](PHASE1.md#8-smoothing-edges-and-upscaling)) | Today it eats what it saves | M | High on the fault, medium on the cure |
| 4 | **Sun shadows that keep still things** ([1.3](PHASE1.md#3-sun-shadows)) | 2.3 ms in the game, 8 ms in the wood | M | High |
| 5 | **Light through leaves; bent normals** ([1.13](PHASE1.md#13-plants-and-grass), [1.5](PHASE1.md#5-corner-shading)) | Two more faults of the reviews, some shader lines each | S | High, medium |
| 6 | **Local reflection probes, scaled by the light now** ([1.2](PHASE1.md#2-reflections)) | Metal has nothing to mirror outside the picture | M | High |
| 7 | **Two-phase hiding, ported from Bevy** ([1.9](PHASE1.md#9-hidden-parts)) | Streets and factories; also saves shadows, skins, minds | M | High |
| 8 | **Froxel fog and a computed sky** ([1.6](PHASE1.md#6-fog-and-glowing-air), [1.7](PHASE1.md#7-sky-and-time-of-day)) | Glowing air; an hour that can change. Fog cost 1.1 ms on a 2013-class console | M + M | High |
| 9 | **Box3D as third column in the physics bench** ([3.1](PHASE2.md#31-rigid-body-physics)) | One day, before a choice that binds for years | S | High that it is worth a day |
| 10 | **Native code for Luau; places relative to the camera** ([scripts](PHASE2.md#scripts), [worlds](PHASE2.md#streaming-stand-ins-large-worlds)) | Two small switches with wide effect | S | Medium, high |

Just below: keep cut clusters on disk, fade stand-ins, large smoke at half size, compute particles, iroh for routers.

## (b) Take instead of build, and the other way round

| We build | Take | Licence |
|---|---|---|
| Temporal upscaler | Port Snapdragon GSR 2 as a rival to ours; ideas from Arm ASR | BSD-3; MIT |
| Hiding, sky, volumetric fog | Port from Bevy: same language, same wgpu | MIT or Apache |
| – (no picture encoder) | DirectXTex or basis_universal | MIT; Apache-2.0 |
| Ways through routers (planned) | iroh | Apache or MIT |
| Text shaping with rustybuzz, now archived | HarfRust, its successor | MIT |

| We should keep building ourselves | Why |
|---|---|
| Navigation, networking, minds, menus | Ours measure as well as the libraries, and fit our levels and scripts |
| Ocean and water shading | Open versions are samples for other engines; little code |
| The level format, saves, streaming | No library fits |

## (c) Where the order of work is wrong

1. **Exposure and tone come before lamps, glow and fog.** All of them are tuned by eye through the tone curve. Turning
   glowing surfaces into lamps now means tuning them twice.
2. **BC pictures come before everything that is measured in milliseconds.** They shift all timings.
3. **Sky before fog**, because fog takes its light from the sky.
4. **Do not switch temporal smoothing on by default yet.** On our card it is slower than four samples at every size measured.
5. **Water after hiding and reflections.** It needs both, and no review has asked for it.
6. **One budget for GPU work (1.2) before more simulation goes to the GPU**, since wgpu has a single queue.
7. **Motion data with a clean licence before more animation features.** The core is ahead of the data.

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
- **Tests on a busy machine.** Several of our own timings were taken beside a build. Take them again alone.

## Not found

No trusted price for ocean waves; none for BC against plain pictures on integrated graphics; no licence text for the
sample code of Gran Turismo 7's tone curve; no public numbers for Havok; the Snapdragon timings only second hand.
