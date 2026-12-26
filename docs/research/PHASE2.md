# Phase 2: GPU layer, animation, physics, game runtime

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Best method first in each table. "Work": S = days, M = one to
two weeks, L = more, for one agent; my guesses. "Ours" numbers come from our own documents, not from a new run.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 1.2 GPU layer | Right but unfinished | One small graph for all GPU work, with pools instead of true memory sharing |
| 2.6 Animation | Right | Motion data with a licence that allows a sold game; check why clips pack 8:1 |
| 3.1 Physics | Right to try Jolt | **Add Box3D to the same bench before the final switch** |
| 4.1 Scripts | Right but unfinished | **Native code for Luau is switched off. Try it** |
| 4.1 Networking | Right | Ways through home routers |
| 4.1 Sound | Right | Sound around corners |
| 4.1 Particles | **Wrong place** (processor) | Move to compute |
| 4.1 Terrain, streaming | Right but unfinished | Stand-ins with a baked picture and a fade |

---

# 1.2 GPU abstraction

**The best product.** Unreal's render graph orders passes, drops unused ones, shares memory between short-lived
textures and places async compute fences
([docs](https://dev.epicgames.com/documentation/unreal-engine/render-dependency-graph-in-unreal-engine?lang=en-US)).
Filament's is small and readable ([notes](https://google.github.io/filament/notes/framegraph.html)).

| Rank | Method | Who uses it | Quality | Cost | Fits our limits | Work |
|---|---|---|---|---|---|---|
| 1 | **Small graph: passes state what they read and write; the graph orders, drops, times, and hands out textures from a pool** | Filament | Most of the use for little code | Near nothing | Yes | M |
| 2 | Full graph with shared memory and async compute | Unreal, Frostbite | Least memory | About 5 % lost to barriers in one engine ([SEED notes](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/wihlidal-halcyonarchitecture-notes.pdf), from a search summary) | **No**: I found no way to place two textures in one memory in wgpu, and there is no second queue ([1066](https://github.com/gfx-rs/wgpu/issues/1066)) | L |
| 3 | A hand-written list of passes (the renderer today, mostly) | Small engines | Clear, hard to share with other domains | None | Yes | none |

First is best because wgpu already does the barriers. A pool keyed by size and format gives part of the memory
saving. `TRANSIENT_ATTACHMENT` exists for depth and multisample targets that are never read later
([changelog](https://raw.githubusercontent.com/gfx-rs/wgpu/trunk/CHANGELOG.md)); it saves memory only where
`AdapterInfo::transient_saves_memory` says so.
**One scheduler for all.** Renderer, images and simulation share one queue. So long simulation work must be cut into
slices with a time budget, or the window stutters. This matters more than the graph.
**Also:** wait with wgpu 31 for a point release or two, then move: it has a better swapchain for Vulkan on Windows,
off by default. **Test:** peak memory of a frame; a 200 ms simulation job beside a window that must stay at 60.
**Sure:** high. **Would change my mind:** wgpu adding placed memory or queues.

---

# 2.6 Animation core

We have more here than most engines give for free. Unreal leads by tools and data, not by the core.

### Choosing motion

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Motion matching (ours)** | Unreal 5 ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/motion-matching-in-unreal-engine)), Ubisoft | High, as good as the data | Paper: 52 MB, 90 µs per search for walking; 996 MB for a huge set | Yes. Ours 0.1 ms per hour of clips | have it |
| 2 | State machine with blend spaces (ours too) | Everyone | Predictable, few clips | Least | Yes | have it |
| 3 | Learned motion matching | Ubisoft research ([paper](https://www.theorangeduck.com/media/uploads/other_stuff/Learned_Motion_Matching.pdf)) | As motion matching | **5.3 MB instead of 52**, 197 µs a frame; 15–29 hours training | Small network on the processor. I did not find a game known to ship it, nor its patent state | L |

**Ours are 1 and 2.** Third is only for very large data. Our compressed clips take 35 MB per hour, so memory is not
our problem. Do not build it now.

### Going from one motion to the next

| Rank | Method | Quality | Cost | Work |
|---|---|---|---|---|
| 1 | **Inertialization (ours)** ([article](https://www.theorangeduck.com/page/spring-roll-call)) | No foot pops; may overshoot after big changes | One pose, not two | have it |
| 2 | Dead blending ([article with code](https://www.theorangeduck.com/page/dead-blending)) | Same, without the overshoot | One pose | S |
| 3 | Cross fade | Feet slide in the middle | Both clips play | have it |

**Ours is 1** (`platform/animation-core/src/inertial.rs`, which already limits overshoot). Try 2 only if somebody sees
limbs swing too far at a change.

### Compression and library

| Rank | Method | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|
| 1 | **[ACL](https://raw.githubusercontent.com/nfrechette/acl/develop/README.md) (ours, inside `platform/clip-pack`)** | Error 99 % below 0.01 cm; 21:1 on the CMU set ([numbers](https://raw.githubusercontent.com/nfrechette/acl/develop/docs/cmu_performance.md)), 26:1 on Paragon ([numbers](https://raw.githubusercontent.com/nfrechette/acl/develop/docs/paragon_performance.md)) | 0.7–22 µs per pose by size ([numbers](https://raw.githubusercontent.com/nfrechette/acl/develop/docs/decompression_performance.md)) | MIT, C++11, active | have it |
| 2 | [ozz-animation](https://raw.githubusercontent.com/guillaumeblanc/ozz-animation/master/LICENSE.md) | A whole sampled and blended runtime | Good | MIT, active | would replace ours: no |
| 3 | Own key reduction | Lower | Low | Yes | no |

**Ours is 1.** But we get 8:1 (35 MB instead of 277), where ACL's own tables show 21:1 and more at the same 0.1 mm.
Causes may be harmless: other raw size, other joints, noisy recordings. Look for two that are not: is every joint
stored in local space with constant tracks found, and is the error measured at a realistic distance from the joint?

### Data to move with

| Set | Size | Licence | For us |
|---|---|---|---|
| [100STYLE](https://zenodo.org/records/8127870) | Walking and running in 100 styles | **CC-BY 4.0** | **Yes.** [Retargeted](https://github.com/orangeduck/100style-retarget) version also CC-BY |
| [BONES-SEED](https://huggingface.co/datasets/bones-studio/seed/resolve/main/LICENSE.md) | 142,220 motions, 288 hours | Own: firms under 1 M USD yearly income; end of the right must be reported when that changes; needs an account | Lazlo's decision. Not in the repository |
| [LaFAN1](https://github.com/ubisoft/ubisoft-laforge-animation-dataset) | Good locomotion | CC BY-NC-ND (from search) | No, tests at home only |
| [Bandai Namco](https://github.com/BandaiNamcoResearchInc/Bandai-Namco-Research-Motiondataset) | Styles | CC BY-NC 4.0 | No |
| Epic Game Animation Sample | 500+ clips | Only with Unreal ([report](https://www.cgchannel.com/2024/06/get-500-free-game-ready-animations-for-use-in-unreal-engine)) | **No** |
| CMU mocap | 2,534 clips | Site did not answer; not confirmed | Read its page first |

**Trap:** many "free" game animations are licensed for one engine only. Keep the source and licence beside every clip.
**Test:** foot slide in cm per second at contact; joints against Blender; the same clip in ACL. **Sure:** high.

---

# 3.1 Rigid-body physics

**The best product.** Havok; I have no public numbers for it. Best open: Jolt, used by Horizon Forbidden West and
Death Stranding 2 ([README](https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/README.md)).

| Rank | Library | State | Speed (third party, [godot-rapier](https://godot.rapier.rs/blog/v0-35-0), 2026-08) | Missing | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Jolt 5.7** | MIT, C++, 2026-11-14 ([notes](https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/Docs/ReleaseNotes.md)). Proven in large games | Pyramid 26.9 ms, pile 13.7, smash 12.1 (version 5.5) | Nothing we need | Yes; `cxx` bridge | M, running |
| 2 | **Box3D 0.1** | MIT, plain C17, by the author of Box2D ([announcement](https://box2d.org/posts/2026/06/announcing-box3d/)). Its author calls it **alpha** | Pyramid 13.5, pile 9.7, smash 9.6: fastest in three of five, unstable in the joint grid | Finished characters; I saw no vehicles; full docs | Yes; C is easy to bind | S for the bench |
| 3 | **Rapier 0.36 (ours)** | Apache-2.0, Rust | Pyramid 14.6, pile 11.3, smash 19.1; fastest for queries and joints | Speed in blown walls | Yes | none |

Read this table with care. It was made by the Rapier plugin's own authors, through Godot, with an older Jolt.
In our own bench Jolt needs about a third less time than Rapier on 10,000 loose pieces. That is the opposite of their
pile. So settings decide a lot, and only our scenes count.

**What to do in the trial that runs now**
1. **Add Box3D as a third column.** The scenes are already written to a file, so it is one more C harness: about a day.
   It has two features made for our case: 50,000 fixed shapes cooked into one, and quick building of meshes.
2. Test Rapier with `simd8` once more. It excludes cross-platform determinism, so it is no fair rival for network play.
3. Take a Jolt **after** 5.7.0 or carry the fix: the anti-roll bar was too strong and depended on the step length
   ([notes](https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/Docs/ReleaseNotes.md)). It affects our vehicle scene.
4. Hide the engine behind our own interface (bodies, joints, queries, events). Then the choice can change next year.
5. Judge by the slowest 1 % of steps after the blow, not by the mean.

**My recommendation:** Jolt now, if characters, vehicles and ragdolls pass. Look at Box3D again at version 1.0.
Large worlds: Jolt is precise to about 5 km from the middle; double positions cost 5–10 %
([docs](https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/Docs/Architecture.md)). Our worlds reach 16 km, so
**build it with double positions from the start**; saved shapes change with that switch.
Pieces that lie still far away should become one fixed shape: that saves more than any engine change.
Not now: PhysX 5 (BSD-3, active; its fast path needs CUDA), AVBD ([paper page](https://graphics.cs.utah.edu/research/projects/avbd/);
very good for tall stacks, no finished engine).
**Traps:** inner edges of triangle meshes kick wheels and rolling things. We fix that for Rapier height fields; Jolt needs
its own setting for it, so compare rolling balls and wheels on a flat mesh in both.
Determinism needs the same build switches everywhere. **Sure:** high for the trial, medium for the winner.

---

# 4.1 Game runtime, problem by problem

## Scripts

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Luau with native code (ours, but switched off)** | Roblox; also Alan Wake 2 and others ([README](https://raw.githubusercontent.com/luau-lang/luau/master/README.md)) | Types, sandbox, debugger | Fast interpreter ([page](https://luau.org/performance/)) | MIT, active | **S** |
| 2 | WebAssembly modules | Mods in many languages | Hard sandbox | Fast; slow start, poor debugging | Yes | L |
| 3 | Visual graphs that become Luau | Unreal Blueprints | Best for non-programmers | As Luau | Yes | L, later |

**Finding.** `platform/game-script/Cargo.toml` takes mlua with only `luau`. Native code needs the feature `luau-jit`
([mlua](https://raw.githubusercontent.com/mlua-rs/mlua/main/README.md)). Since late 2026 Luau can turn hot functions
native by itself, without marks in the script ([recap, 2026-12-18](https://luau.org/news/2026-12-18-luau-recap-runtime-2026)).
Whether mlua's Luau version already has that I did not check. **Try:** switch it on, run our script benchmarks.
**Check:** breakpoints, time limits for scripts, and same results on all machines in network play. If the debugger is
open, use the interpreter. **Sure:** medium: I expect gain in arithmetic, little in calls into the engine.

## Networking

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Server decides, clients predict, changes only (ours)** | Unreal, Source | Best for action games | Ours 12.2 ms per step for 128 players | Yes | finish |
| 2 | Deterministic, inputs only, roll back | Fighting and strategy games | Little traffic, no server | The whole world steps again | Few players only | L |
| 3 | State owned by each client | Co-op games | Simple | Low; open to cheats | Yes | S |

**Ours is 1.** Unreal's Iris keeps one packed copy of the state and shares the work between connections
([docs](https://dev.epicgames.com/documentation/unreal-engine/introduction-to-iris-in-unreal-engine)); it became beta in
5.7 and is still off by default ([forum](https://forums.unrealengine.com/t/5-7-iris-strategy/2699685.md)). We
round places once, but write the difference anew for every client (`write_state` in `net/state.rs`). First measure where
the 12.2 ms go. If it is there: clients who confirmed the same state can share the bits, and clients can be written in
parallel.

Ways through home routers, the largest hole:

| Rank | Library | State | Notes |
|---|---|---|---|
| 1 | **[iroh](https://docs.iroh.computer/concepts/nat-traversal)** | Apache/MIT, Rust, QUIC, very active | Finds a direct way in about 9 of 10 networks, by its makers' word; else through a relay that somebody must run. Closest to our quinn |
| 2 | [GameNetworkingSockets](https://raw.githubusercontent.com/ValveSoftware/GameNetworkingSockets/master/README.md) | BSD-3, C++, active | Proven by Valve; own transport, replaces ours |
| 3 | [matchbox](https://github.com/johanhelsing/matchbox) | Apache-2.0, Rust, active | WebRTC; best for browsers |

Matchmaking and a relay need a server that costs money: Lazlo decides. **Test:** two home networks and a phone
hotspot. **Sure:** high for 1, medium for iroh under game load: measure added delay.

## Finding the way and crowds

| Rank | Method | Quality | Cost | Work |
|---|---|---|---|---|
| 1 | **Recast for the mesh, own code for the rest (ours)**: [`rerecast`](https://docs.rs/crate/rerecast/latest), a Rust port of Recast, builds each tile | As Recast, crowds faster by our own measure | – | keep |
| 2 | [Recast/Detour](https://github.com/recastnavigation/recastnavigation) itself, C++, zlib | The original | Same | Use it as a **test**: same maps, compare paths |
| 3 | Flow fields | Hundreds with one goal | One field per goal | M, for crowds later |

For dense crowds: [RVO2](https://github.com/snape/RVO2), Apache-2.0, active. **Trap:** islands that connect
only by jumps, and doors: rebuild single tiles, never the whole mesh. **Sure:** high.

## Characters that decide

| Rank | Method | Who uses it | Good for | Work |
|---|---|---|---|---|
| 1 | **Behaviour trees with a memory (ours)** | Unreal, most games | Clear order, easy to watch | have it |
| 2 | State trees | Unreal's newer way | Fewer tests per step, crowds | S: allow states inside our tree |
| 3 | Scoring of actions (utility) | The Sims kind of life | Many equal wishes | S: one node type that picks by score |

**Ours is 1.** Add 3 as a node. Language models for characters: not on this machine. **Sure:** high.

## Sound in the world

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Rays for "is it hidden", baked reverb and paths for the room** | [Steam Audio](https://valvesoftware.github.io/steam-audio/doc/capi/guide.html), Apache-2.0, active | Sound comes through the door, not the wall | Low when baked, high when live ([settings](https://valvesoftware.github.io/steam-audio/doc/unity/settings)) | Yes; its Radeon Rays path is Windows only | M |
| 2 | Room boxes with a reverb each | Most games | Good if set by hand | Nothing | Yes | S |
| 3 | Baked waves | Project Triton: Gears of War, Sea of Thieves ([Microsoft](https://www.microsoft.com/en-us/research/project/project-triton/)) | Best | Needs a computer cluster to bake | No | – |

**Ours is 2, plus rays for occlusion and HRTF.** Missing: sound that comes around the corner. Cheap way: ask our
navigation mesh for the way, and place the sound at its last corner with the length of the way. It fails for windows and
holes, where 1 is right. Then fill in reverb zones by our own rays at export, so nobody has to set them by hand. **Sure:** medium: judged by ear, no measured comparison.

## Particles

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Compute, indirect draw, collision with the depth picture** | Unreal Niagara, [bevy_hanabi](https://raw.githubusercontent.com/djeedai/bevy_hanabi/main/README.md) (Apache-2.0, wgpu, active) | Very many | Small next to drawing | Yes | M |
| 2 | Processor with SIMD (ours) | For particles that scripts must see | Exact events | Ours 3 ms per 100,000 on one core | Yes | keep for small ones |
| 3 | Films of baked smoke with motion vectors | Most explosions | Best look per particle | A few quads | Yes | S–M |

Our drawing (3.4–3.8 ms) costs more than our motion. **Overdraw is the real enemy**: draw large soft particles at half
size and lay them over by depth. Do that and 3 first, then 1. **Sure:** high.

## Terrain

| Rank | Method | Who uses it | Quality | Cost | Fits | Work |
|---|---|---|---|---|---|---|
| 1 | **Rings of a grid around the camera (ours)** | Many; [Terrain3D](https://github.com/TokisanGames/Terrain3D) for Godot, MIT | Even, simple, smooth change | Low | Yes | have it |
| 2 | Tree of simplified patches, loaded by need | Call of Duty ([talk](https://www.advances.realtimerendering.com/s2023/Etienne(ATVI)-Large%20Scale%20Terrain%20Rendering%20with%20notes%20(Advances%202023).pdf)) | Fewer triangles on flat land | Bake needed | Yes | L |
| 3 | Terrain as cluster mesh | Unreal, Nanite landscape | Overhangs, one path | Heavy | Partly | L |

**Ours is 1.** The gap is the *surface*, not the mesh: layers mixed into a kept picture (a virtual texture, as in the
same talk) instead of mixing in every pixel, hex tiling, and a large colour map against repeats. Then tools:
import and export of 16-bit height maps, splines for roads, erosion. **Sure:** high.

## Streaming, stand-ins, large worlds

| Rank | Stand-in by | Good for | Fits | Work |
|---|---|---|---|---|
| 1 | **One simplified mesh per cell with one baked picture** | Buildings, rocks. Unreal's "Simplified" and "Approximated" layers ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/world-partition-hierarchical-level-of-detail-in-unreal-engine)) | Yes; meshoptimizer and [xatlas](https://github.com/jpcy/xatlas), MIT, quiet since 2024 | M |
| 2 | Instances of the lowest LOD or impostors | Woods | Yes, have impostors | S |
| 3 | Mesh without picture (ours) | Very far things | Yes | have it |

Ours change with a jump and have one colour. **Order:** a dithered fade (hides more than any mesh work), then the
baked picture made in the editor or at export, BC7, and only in the far cascade of shadows. Making them while the game
runs should stay for changed cells only.

Large coordinates: 1. **Double positions in the world, single relative to the camera when drawing** (Unreal, Jolt).
2. Move the origin: works with single precision but is hard with several players
([Godot](https://docs.godotengine.org/en/stable/tutorials/physics/large_world_coordinates.html)).
3. Single everywhere (ours, to 16 km). At 16 km a single-precision step is about 1 to 2 mm: it can show as
jitter in hands and weapons. Our shaders take world places and subtract `g.eye`, so the error is already in the vertices.
Send places relative to the camera instead: a small job that solves half of it. Do it before more shaders exist. **Sure:** high.

## Menus and text

| Rank | Method | Who uses it | Fits | Work |
|---|---|---|---|---|
| 1 | **Own menus on [Taffy](https://github.com/DioxusLabs/taffy) (ours)**, MIT, active | Bevy uses Taffy | Yes, Rust | finish |
| 2 | [RmlUi](https://github.com/mikke89/RmlUi): HTML and CSS, C++, MIT, active | Several games | Yes | M |
| 3 | egui for game menus | Tools | Poor style and scaling | none |

**Ours is 1**, with shaping and right-to-left lines done. Two gaps. (1) We shape with rustybuzz, which is **archived**
([repo](https://github.com/harfbuzz/rustybuzz)); its successor by the same group is
[HarfRust](https://raw.githubusercontent.com/harfbuzz/harfrust/main/README.md) (MIT, active). Move when convenient.
(2) I found no text entry by IME in the game runtime, only in the tools. Chinese, Japanese and Korean players need it for
chat and names. Translations: [Fluent](https://github.com/projectfluent/fluent-rs) (Apache-2.0) if plural
rules are missing in ours. **Sure:** high.

## Saves, scenes, talk, decals

| Problem | 1 | 2 | 3 | Ours |
|---|---|---|---|---|
| Saves | **Only what changed against the level, versioned, written to a new file and renamed** | Whole world | Hand-picked values | 1. Test: cut the power while saving |
| Cut scenes | **Timeline over the same animation and camera systems** | Film clips | Script only | 1 |
| Talk | **[Yarn Spinner](https://github.com/YarnSpinnerTool/YarnSpinner) format**, MIT, active | [Ink](https://github.com/inkle/ink), MIT, active | Own Luau | Offer an import, S |
| Decals | **In clusters (ours)** | Projected into a G-buffer | Meshes on the surface | 1, finished |

## Tests and data for phase 2

- Second game without engine edits stays the best test. Give it to an agent that knows only the public docs.
- Physics: our bench with Jolt and Box3D columns. Navigation: Recast's own test maps.
- Networking: `--net-sim` at 100 ms, 20 ms jitter, 5 % loss is right; add bursts of loss and one real mobile line.
- Text: the Unicode test files for line breaks and direction.
