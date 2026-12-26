# Phase 1: the real-time renderer (node 2.5)

Written 2026-12-25. Part of [METHODS.md](METHODS.md). One table per problem, best method first.

**How to read the numbers.** Our reference card is the Radeon 740M. Other cards are faster: RX 480 2.9 times
([technical.city](https://technical.city/en/gpu/Radeon-RX-480-vs-Radeon-740M)), RTX 2060 4.8 times
([same](https://technical.city/en/gpu/Radeon-740M-vs-GeForce-RTX-2060)), GTX 1080 5.3 times
([same](https://technical.city/en/gpu/Radeon-740M-vs-GeForce-GTX-1080)). The Xbox One has 1.3 TFLOPS
([Wikipedia](https://en.wikipedia.org/wiki/Xbox_One)), which is close to ours. So timings from that console are a
fair guide. "≈ 740M" always marks **my own conversion**. It can be wrong by a factor of two. Measure before deciding.

"Work": S = days, M = one to two weeks, L = more, for one agent. These are my guesses.

**What wgpu gives us.** Version 30 has mesh shaders and ray queries only as experimental features. Version 31.0.1 is
out since 2026-12-04 ([changelog](https://raw.githubusercontent.com/gfx-rs/wgpu/trunk/CHANGELOG.md)). There is still no
second queue, so no async compute ([issue 1066](https://github.com/gfx-rs/wgpu/issues/1066)). Every console timing
that says "async" costs us its full time. BC textures, subgroups and 64-bit atomics are optional features
([list](https://wgpu.rs/doc/wgpu/struct.Features.html)).

## Verdict in one table

| Problem | What we do | Judged |
|---|---|---|
| Bounced light | Probes with visibility, 3 cascades | Right |
| Reflections | One screen-space ray, no denoiser | Right but unfinished |
| Sun shadows | 3 cascades, two redrawn every frame | Right but unfinished: nothing is cached |
| Lamps, glowing things | Clusters, exact area lights | Right |
| Corner shading | GTAO, quarter resolution | Right |
| Fog | Height haze only | Missing; froxels are the right choice |
| Sky | Painted | **Wrong method** once the hour can change |
| Smoothing and upscaling | Own temporal step, 4.5–8.4 ms | Right method, **far too costly** |
| Hidden parts | None on the GPU | Missing; two-phase is right |
| Detail of models | LODs, clusters for large models | Right but unfinished |
| Textures | All uncompressed | **Wrong** |
| Plants | Rules, LOD, impostors, wind | Right but unfinished: too dear, light through leaves needs checking |
| Tone and exposure | Fixed exposure, Khronos Neutral | **Wrong for games** |

## 1. Bounced light

| Rank | Method | Who uses it | Quality | Cost | Fits our limits | Work for us |
|---|---|---|---|---|---|---|
| 1 | **Probe volumes with visibility (ours)** | Unreal 5.8 "Lumen Lite": irradiance fields with probe occlusion ([Looman](https://tomlooman.com/unreal-engine-5-8-performance-highlights/)) | Soft light right, small contact light missing | Ours 1.3–3.7 ms plus 0.9–3.2 in shading. Lumen Lite is said to be twice as fast as Lumen High | Yes | S: finish |
| 2 | Probes for far, screen-space rays for near | idTech 8 has world cache plus per-pixel gather ([slides](https://www.advances.realtimerendering.com/s2025/content/SOUSA_SIGGRAPH_2025_Final.pdf)) | Better contact light | idTech 8: 2.11 ms on Series S, **with** ray hardware. Ours unknown | Yes, with screen rays only | M |
| 3 | Baked light maps or baked probes | Unity, Godot, most mobile games | Best for things that never move | Near nothing per frame; memory and bake time | Yes. We own a path tracer for the bake | M |

First is first because Epic chose the same family for weak hardware in 2026. Third is better for a level that never
changes. **Ours is number 1.** Improve three things: let characters block (a few capsules are enough), keep a
volume of the light per view cell so fog and glass can use it too, and stop there.
Not now: radiance cascades (I found no shipped 3D game), Godot's HDDAGI (still
[not merged](https://github.com/godotengine/godot/pull/119869)), GI-1.0 (1.9–3.1 ms on an RX 6900 XT,
[paper](https://ar5iv.labs.arxiv.org/html/2310.19855)), anything that needs ray hardware.
**Test:** error against our path tracer, as now, plus one scene with a moving door. **Sure:** high.

## 2. Reflections

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Screen-space rays, then local reflection probes, then sky** | Lumen Lite falls back to screen space; idTech 8 uses it on consoles ([slides](https://www.advances.realtimerendering.com/s2025/content/SOUSA_SIGGRAPH_2025_Final.pdf)) | Good; wrong only where the probe is wrong | Ours 1.4 ms, 5.7 with a wet floor. Probes: a texture read each | Yes | M |
| 2 | The same, plus a denoiser over time | [FidelityFX SSSR](https://gpuopen.com/fidelityfx-sssr/), MIT | Rough metal gets calm | Extra passes; not measured here | Yes | M |
| 3 | A second camera for one flat mirror | Classic for water, floors, mirrors | Perfect on one plane | Draws the scene again | Yes | S |

The blind reviews say metal reflects too weakly. That is the fallback, not the rays: our probes for bounced light are
too soft for metal. idTech 8 scales each reflection probe by the ratio of the light now to the light when it was
taken. So few probes work at any hour. Do that first. **Ours is number 1 without its middle step.**
**Trap:** at half resolution trace, but look colours up at full resolution, or wet floors go blurry.
**Test:** metal balls against the path tracer, inside a room. **Sure:** high.

## 3. Sun shadows

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Cascades that keep still things and scroll** | Insomniac skips about 70 % of still geometry ([slides](https://advances.realtimerendering.com/s2012/insomniac/Acton-CSM_Scrolling(Siggraph2012).pdf)); Cyberpunk 2077 keeps still and moving things apart ([talk](https://history.siggraph.org/wp-content/uploads/2022/06/2021-Talks-Dybisz_Shadows-Optimizations-in-Cyberpunk-2077.pdf)) | As now, or sharper for the same time | Memory for a second map per cascade | Yes | M |
| 2 | Virtual shadow maps | Unreal: 16k maps in 128-pixel pages, kept between frames ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/virtual-shadow-maps-in-unreal-engine)) | Best detail near and far | High when much moves; a turning sun redraws all ([write-up with code, MPL-2.0](https://ktstephano.github.io/rendering/stratusgfx/svsm)) | Yes, but heavy on 740M | L |
| 3 | Cascades redrawn each frame (ours) | Most small engines | Good | Ours 2.3 ms in the game, 8 ms in the wood | Yes | none |

First is first because the sun moves slowly and most of a level does not move. Expect the wood's 8 ms to fall most.
Let the sun move in small steps, one cascade at a time. Second is better when you own Nanite-like geometry.
**Ours is number 3.** **Trap:** bias must grow with texel size per cascade, or still and moving parts disagree.
**Test:** same picture with and without keeping; a whole day in one minute. **Sure:** high.

## 4. Many lamps and glowing surfaces

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Clustered lamps, exact area lights (ours)** | idTech, Unity, Godot, Bevy | Exact, no noise | idTech 8 builds light lists in about 0.2 ms ([slides](https://www.advances.realtimerendering.com/s2025/content/SOUSA_SIGGRAPH_2025_Final.pdf)). Shading grows with lamps per pixel | Yes | S |
| 2 | Random choice of lamps per tile, smoothed over time | HypeHype: 1 sample adds 0.66 ms on a phone GPU, works without rays ([notes](https://www.advances.realtimerendering.com/s2025/content/s2025_stb_lighting_v1.1_notes.pdf)) | Noise; needs temporal smoothing | Nearly flat with lamp count | Yes | M |
| 3 | MegaLights | Unreal 5.8: 5.51 ms on PS5 with 941 area lights ([slides](https://www.advances.realtimerendering.com/s2025/content/MegaLights_Stochastic_Direct_Lighting_2025.pdf)) | Very high | See left | **No**: needs ray hardware ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/megalights-in-unreal-engine)) | – |

**Ours is number 1**, and turning glowing meshes into rectangles fits it. The review said "lamps light too little".
Check exposure (section 12) before making lamps stronger. Go to second only if a real level has more than about
ten lamps on one pixel. **Sure:** high.

## 5. Corner shading

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **GTAO with bent normals (ours, no bent normals)** | [XeGTAO](https://raw.githubusercontent.com/GameTechDev/XeGTAO/master/README.md), MIT, archived 2024 | Close to right | 2.39 ms High at 1080p on an Intel iGPU; Medium two thirds; bent normals +25 % | Yes | S |
| 2 | Visibility bitmask | [Therrien 2023](https://cdrinmatane.github.io/posts/ssaovb-code/) | Thin things stop casting thick dark halos; can carry bounced colour | About as GTAO | Yes | S |
| 3 | Shadows from rough stand-ins (capsules, distance fields) | Unreal distance field AO | Large scale, off screen too | Needs a field per mesh | Yes | L |

**Ours is number 1.** The review says "corners hardly shaded" and "ambient flat". The method is fine. Two likely
reasons to check: the shade is laid only on ambient light, which is correct, but ambient has no direction. Bent
normals fix that: they say where the open sky is. For plants and wires try the bitmask, a small change to the
same shader. **Test:** corner scenes against the path tracer. **Sure:** medium for the cause, high for the method.

## 6. Fog and glowing air

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Froxels** | Assassin's Creed 4 onward ([Wronski](https://www.advances.realtimerendering.com/s2014/wronski/bwronski_volumetric_fog_siggraph2014.pdf)), Unreal, idTech 8 | Every lamp gets a beam | **1.1 ms in all on a 2013-class console**, 160×90×64 | Yes | M |
| 2 | Rays per pixel at half size | [Bevy](https://bevy.org/news/bevy-0-16/) | Sharp sun beams; few lamps | Grows with steps and lamps | Yes | S |
| 3 | Height haze by formula (ours) | Everyone, for the far distance | No beams | Near nothing | Yes | none |

First and third belong together: froxels to about 60–100 m, haze behind. Settings that worked: depth slices spread
exponentially, a small blurred copy of the sun shadow, jitter plus blending over time. **Trap:** fast lamps leave
trails; let shots and flashes bypass history. **Sure:** high.

## 7. Sky and time of day

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Hillaire 2020** | Unreal's sky atmosphere; Bevy has it in WGSL | Right colour at every hour, also in the distance | 0.31 ms at 720p on a GTX 1080, about 1 ms on an iPhone 6s ([paper](https://sebh.github.io/publications/egsr2020.pdf)) → ≈ 1–1.6 ms 740M | Yes | M, less if ported |
| 2 | HDR panorama | Everywhere | Real, but one hour only | Near nothing | Yes | have it |
| 3 | Painted sky (ours) | Stylised games | What the artist wants | Near nothing | Yes | have it |

**Ours are 2 and 3.** With an hour that changes, the sun colour, the ambient light, the haze and the sky must agree.
Only the first gives that. Recompute the small tables only when the sun moves. Code to port: `bevy_pbr` atmosphere,
MIT or Apache. **Sure:** high.

## 8. Smoothing edges and upscaling

This is the item that should change **now**. Our branch `linux/w36/upscaling` costs 8.4 ms at full size and
4.5–4.9 ms at half size at 1080p on the 740M. Our whole picture has 16. At 0.6 the temporal frame is slower than
four samples (20.1 against 18.8 ms).

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Snapdragon GSR 2, two passes** | Mobile games. BSD-3 ([code](https://raw.githubusercontent.com/SnapdragonStudios/snapdragon-gsr/main/sgsr/v2/README.md)), last change 2025-10 | Below FSR 2, thin things weaker | 0.91–1.11 ms on a Snapdragon 8 Gen 3 at 1260×2800, second hand ([issue](https://github.com/morerokk/MHGURecomp/issues/465)) | Yes, plain fragment passes | S–M port to WGSL |
| 2 | Arm ASR | [MIT](https://raw.githubusercontent.com/arm/accuracy-super-resolution/main/README.md), a lighter FSR 2 | Its "Quality" is meant to match FSR 2 | Vendor says well under FSR 2 | Yes | M |
| 3 | FSR 2 / 3.1 upscaler | Very many PC games, Godot. MIT ([FSR 2](https://raw.githubusercontent.com/GPUOpen-Effects/FidelityFX-FSR2/master/README.md), [SDK 1.1.4](https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v1.1.4/LICENSE.txt)) | Best open one without a network | 1.3 ms on an RX 590 at 1080p Quality → **≈ 3.5–4 ms 740M**; about 115 MB | Yes. SDK 2.x is Windows DLLs: no | M |

Our own step has the quality of this class at the price of the most costly one. Why, from reading
`past.wgsl` and `upscale.wgsl`: one pass writes four targets, reads a 3×3 of depth *and* of colour, tracks thin
things, wide light changes and glass; the next reads the history five times in half-float.

**Do this, in order.** (1) Time each pass alone. (2) Port GSR 2's two passes as a second choice and run our own
clip test on both. (3) Move work out of ours: fold the depth search and the colour box together, one bilinear
history read plus a sharpen instead of five, 16-bit floats in shaders where present (`SHADER_F16`), only two targets.
(4) Goal: **2 ms or less** at 1080p. Until then keep four samples as default on this card. Unreal's TSR is quoted at
1.5 ms on current consoles ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/temporal-super-resolution-in-unreal-engine)),
which have several times our speed, so do not copy TSR's design.
**Fault to expect:** GSR 2 will flicker more on wires. Keep our thin-thing test as an extra for "high".
Godot's manual also warns that FSR 2 can cost more than it saves on slow cards
([docs](https://docs.godotengine.org/en/stable/tutorials/3d/resolution_scaling.html)).
**Sure:** high that ours is too slow, medium that GSR 2 is good enough. The clip test decides.

## 9. Hidden parts

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Two-phase depth pyramid** | [Haar and Aaltonen 2015](https://advances.realtimerendering.com/s2015/aaltonenhaar_siggraph2015_combined_final_footer_220dpi.pdf), Nanite, Unity 6, [Bevy 0.16](https://bevy.org/news/bevy-0-16/) in WGSL | Never wrong for long; no baking | A small pyramid plus one test pass | Yes | M; port from Bevy |
| 2 | CPU raster of rough blockers | Godot | Also saves CPU work and animation | CPU time; artists place blockers | Yes | M |
| 3 | Baked visible sets or portals | Source, older engines | Best inside buildings | Nothing at run time; long bake | Yes | M |

Already decided, and right. Unity says it helps only in some scenes
([docs](https://docs.unity3d.com/6000.3/Documentation/Manual/urp/gpu-culling.html)): an open wood gains little, a
street or factory much. Also test the **shadow** views. The same result should skip skinning, wind and minds for
what is hidden. **Trap:** the pyramid must round the farthest depth correctly for sizes that are not powers of two.
**Sure:** high.

## 10. Detail of models and huge scenes

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **LOD steps for small things, cluster tree for large (ours)** | [meshoptimizer 1.3](https://raw.githubusercontent.com/zeux/meshoptimizer/master/README.md) `clusterlod.h`, MIT | No visible steps on large things | Ours: 16.0 instead of 26.8 ms on three 2M cliffs | Yes | S–M to finish |
| 2 | Cluster tree for everything, own compute raster | Nanite; Bevy: raster 3.44 → 0.42 ms ([post](https://jms55.github.io/posts/2025-03-27-virtual-geometry-bevy-0-16)) | Best | Needs 64-bit atomics on textures; base cost even in small scenes | Partly | L |
| 3 | LOD steps only | Unity, Godot | Steps can be seen | Cheap | Yes | have it |

**Ours is number 1.** Missing, in order: keep cut clusters on disk (Bevy: 102 → 12 ms loading,
[post](https://jms55.github.io/posts/2024-11-14-virtual-geometry-bevy-0-15)), hide clusters with section 9, load them
by need. Bevy's author found that the quality of the tree matters more than the raster. Do not write an own raster:
at 1080p with 128-triangle clusters we gain little on this card. **Sure:** high.

## 11. Textures

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **BC7, BC5, BC6H made at import, kept on disk, mips loaded by need** | Every shipped PC engine | Not visible for most; check gradients | **4 times less memory**, BC1/BC4 8 times | `TEXTURE_COMPRESSION_BC` on all desktop cards | M |
| 2 | Basis Universal KTX2 | Web and phones. [v2.5](https://raw.githubusercontent.com/BinomialLLC/basis_universal/master/README.md), Apache-2.0, very active | A little lower | Smallest files; turned into BC when loading | Yes, C++ | S–M |
| 3 | Virtual textures | Unreal ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/streaming-virtual-texturing-in-unreal-engine)), idTech | Any size of picture | Extra read per sample | Yes | L; terrain first |

**We do none of the three.** The renderer holds every picture as plain RGBA8. Only the importer knows BC: it can read
such files (`project-screen/src/blocks.rs`). A 4096² picture with mips takes about 85 MB; in BC7 about
21 MB. We share 14 GB and one memory bus with the processor, so this also saves time in every pass. I found **no**
published timing for this kind of card, so measure it. Encoders: DirectXTex (MIT, active), bc7enc_rdo (check its
licence file; GitHub does not recognise it), basis_universal. ISPCTextureCompressor is MIT but archived. Normal maps:
BC5, compute z. Rough/metal/occlusion: BC7. Encode off the main thread, keep by content hash.
**Test:** FLIP difference per map, memory and frame time before and after. **Sure:** high.

## 12. Tone, exposure, colour

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Auto exposure by histogram + local exposure + a curve that keeps colour** | Unreal: 64-bin histogram ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/auto-exposure-in-unreal-engine)). BeamNG uses exactly this trio with GT7's curve ([docs](https://documentation.beamng.com/modding/lighting/tonemapping/)) | Nights readable, bright colours stay | Histogram and curve small; local exposure one blur pyramid | Yes | M |
| 2 | Auto exposure + AgX | [Godot](https://docs.godotengine.org/en/stable/tutorials/3d/environment_and_post_processing.html): "better than other tonemappers at maintaining the hue" | Safe, a little pale | One table read | Yes | S |
| 3 | Fixed exposure + Khronos Neutral (ours) | Product viewers | True base colours at one light level | Nothing | Yes | have it |

**Ours is number 3.** Khronos Neutral is meant for shop pictures. It fits our Khronos comparison, so keep it there.
For games it explains two faults of the blind reviews: "nights go black" and "bright colours fade".
GT7's method works on brightness and colour apart, in ICtCp or Jzazbz
([slides](https://blog.selfshadow.com/publications/s2025-shading-course/pdi/s2025_pbs_pdi_slides.pdf)). A news site
says sample code is out under MIT; I did not find the licence text, so read it first. Details that matter: limit how
far exposure may move, ignore the darkest and brightest few percent, let dark take longer than bright, and roll off
glowing things at night as BeamNG does. For local exposure start with
[exposure fusion](https://bartwronski.com/2022/02/28/exposure-fusion-local-tonemapping-for-real-time-rendering/).
**Trap:** adding this changes every reference picture. Do it before tuning any light. **Sure:** high.

## 13. Plants and grass

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **LOD + impostors + rules (ours), with light through leaves (exists) and tested alpha** | Most open worlds | Good | Ours 32 ms for the wood; goal 16 | Yes | M |
| 2 | Grass blades made on the GPU | Ghost of Tsushima, about 83,000 blades in 2.5 ms on PS4, from second-hand accounts ([talk page](https://gdcvault.com/play/1027033/Advanced-Graphics-Summit-Procedural-Grass)) | Best grass | See left | Yes, by compute and indirect draws | M |
| 3 | Nanite foliage: voxels far away | Unreal, experimental ([docs](https://dev.epicgames.com/documentation/unreal-engine/nanite-foliage)) | Best far woods | High | Not on our card | L |

**Ours is number 1, unfinished.** *Corrected:* light through leaves is already in the renderer and in the wood's
models; the fault in the review came from where the light stood. So first look at the wood with the sun behind the
leaves, beside the path tracer. Order: (1) that test, no new code; (2) draw the depth pass
front to back and shade only equal depth; (3) kept shadows (section 3) for trees; (4) blades by compute for the
near ring. Alpha to coverage goes away with four samples, so use hashed alpha with temporal smoothing. **Sure:** high.

## 14. Water

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **FFT waves in 3–4 sizes on a grid that follows the camera** | [Crest](https://crest.readthedocs.io/en/4.9/user/performance.html), MIT; WickedEngine, MIT | Real sea, foam from folding | One author claims 0.1–0.4 ms with no card named; **not reliable**, measure | Yes, compute | M |
| 2 | Sum of Gerstner waves | Unreal's water plugin | Good for lakes; repeats at sea | Vertex work only | Yes | S |
| 3 | Shallow water on a height grid | Rivers, boat wakes | Reacts to things | One small grid near the player | Yes | M, add later |

Lakes and rivers come first in our games: start with 2 and share shading (Fresnel, colour by depth, foam at the
shore, reflection as section 2), then swap waves for 1. Floating things need the height on the **CPU**: with
Gerstner that is a formula; with FFT run the largest size again on the CPU. **Trap:** reading the GPU back stalls.
**Sure:** medium: no trusted timing found.

## 15. Surfaces: shading path, repeats, glass, particles

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Shading path | **Forward+ with depth pass**: simple, glass and materials alike | Visibility buffer: saves memory traffic ([paper](https://jcgt.org/published/0002/02/04/paper.pdf)); better with tiny triangles | Deferred: cheap decals, much memory | 1. Stay |
| Repeats on ground and cliffs | **Hex tiling** ([paper](https://jcgt.org/published/0011/03/05/paper.pdf)): 3 reads instead of 1 | Mix of two scales plus large colour map: cheapest | Projection from three sides, for cliffs | none. Do 2 and 3 first |
| Glass and smoke order | **Sorted, back to front** | Weighted blending | [AVBOIT](https://www.advances.realtimerendering.com/s2025/content/AVBOIT_SIG2025_MDROBOT-final.pdf) (Activision) | 1. Enough |
| Particles | **Simulated by compute, drawn indirect** ([bevy_hanabi](https://github.com/djeedai/bevy_hanabi), Apache-2.0, active) | CPU with SIMD | Baked flipbooks of smoke | 2: 3 ms per 100,000. Go to 1; see PHASE2 |
| Materials | **[OpenPBR](https://academysoftwarefoundation.github.io/OpenPBR/) as the model, graphs to WGSL** | glTF's set | Own set | close to 2; map to 1 |
| Hitches | **Make all pipelines before the level shows** (Unreal does it by default) | Pipeline cache on disk | Few variants, more branches | check: count pipelines made after loading, goal 0 |

Four samples with the Forward+ path are fine up to 4× on AMD ([guide](https://gpuopen.com/learn/rdna-performance-guide/)).

## 16. How to test the renderer

- **Error:** [FLIP](https://raw.githubusercontent.com/NVlabs/flip/main/README.md), BSD-3, beside our mean difference.
  Mean difference hides flicker and small bright faults.
- **Against others:** Khronos shows its scenes in three.js, Filament and Babylon beside path tracers
  ([site](https://github.khronos.org/glTF-Render-Fidelity/)). It gives pictures, not error numbers. We must compute those.
- **Scenes:** Bistro, CC-BY 4.0, 2.8M triangles outside ([page](https://developer.nvidia.com/orca/amazon-lumberyard-bistro)):
  use this as the main one, day and night. Zero-Day, CC-BY 4.0, very many glowing surfaces
  ([page](https://developer.nvidia.com/orca/beeple-zero-day)). Emerald Square and Sun Temple are **non-commercial**
  ([1](https://developer.nvidia.com/orca/nvidia-emerald-square), [2](https://developer.nvidia.com/ue4-sun-temple)).
- **Time:** report the slowest 1 % of frames, not only the mean. Run alone, not beside a build.

## Order I would build in

1. BC textures. 2. Exposure and tone. 3. Temporal step at 2 ms. 4. Kept sun shadows. 5. Reflection probes.
6. Bent normals; a test of leaves against the light. 7. Two-phase hiding. 8. Sky, then froxel fog (it needs the sky's light).
9. Water. 10. Compute particles and grass.

**What would change my mind overall:** a decision that ray hardware is required; wgpu getting a second queue; or
measurements showing the 740M is limited by arithmetic and not by memory, which would lower BC textures from
first to third.
