# Roadmap to parity

How Broadsword reaches equal terms with the best existing products. [ROADMAP.md](../ROADMAP.md) holds the status of each node and
the product it is compared with; this file says in what order the gaps close and what proves it. Based on the audits of
2026-12-24: **71 nodes, 0 at parity, 17 close, 54 far.**

## How a node gets finished

1. **List** what professionals rely on in the reference product, from its own documentation.
2. **Build** the missing parts, or adopt a proven library. Rust is not required where something else performs better.
   No GPL code is linked. Comparing against a GPL program from outside is fine.
3. **Connect** it. It counts only when a person can use it in the product, on Linux and on Windows.
4. **Measure** quality, speed and size limits against the reference. Use a free program or published data we can run here.
   Paid products are compared through their documentation, published results and public exercises.
5. **Review** by someone who did not build it, given the evidence and not the conclusion.
6. **Mark it done** only when no gap from step 1 is left and the proof is stored. Otherwise it stays in progress.

An impressive demo is not parity. A result from an old or shared build does not count.

## Order

Phases 1 to 3 come first and run side by side where they do not touch the same files. Later phases start as the earlier ones free
people, builds and shared parts. Phase 4 goes before 5 and 7 to 10, so their screens are built once. Finished work that only needs
connecting may jump ahead.

Each phase's finish line is its headline check. Its nodes must still pass all six steps above, so for the renderer that includes
Unreal's own strengths: huge detailed scenes, live bounced light and reflections, many shadowed lights and upscaling.

### Phase 1. Renderer

**Goal:** A real-time renderer that stands beside Unreal's in quality and speed.

**Steps:** New GPU renderer in the game → glTF models and HDR light → Khronos comparison → reflections and many lights → huge scenes and upscaling → Studio's 3D view on the same renderer.

**Finished when:** At or below the typical published real-time renderer's error on the Khronos scenes. Blind review prefers or ties it. Steady 60 frames a second at 1080p on this PC, with timings recorded.

**Nodes:** 2.5

### Phase 2. Game engine core

**Goal:** Someone can make their own game without touching the engine.

**Steps:** Levels with own models and sounds → Luau game rules → animated characters → physics → game sound → menus and saves → streaming worlds → networking.

**Finished when:** A second, different game made from files and scripts only, packaged and played on Linux and Windows.

**Nodes:** 1.2, 2.6, 3.1, 4.1

### Phase 3. Level editor and assets

**Goal:** Build levels in 3D in Studio.

**Steps:** Move, rotate and scale tools → prefabs → terrain → asset browser → play in place → AI agent that can see its work.

**Finished when:** A full level made from nothing in Studio by a person, and one by the agent, both reviewed.

**Nodes:** 0.8, 4.2, 5.1, 5.3

### Phase 4. Interface

**Goal:** Every studio looks sharp and works the same way.

**Steps:** Decide the toolkit by measuring it → real fonts → shared controls → move each studio over → several windows and screen readers.

**Finished when:** No pixel font and no home-made controls left. Correct at 100%, 150% and 200% scale.

**Nodes:** 1.1, 1.3, 1.4, 1.5, 1.6, 5.4

### Phase 5. Image, texture and sculpting

**Goal:** Put the fast engine code that exists into people's hands.

**Steps:** GPU layers in Studio → full-size canvas → brushes → painting on 3D models → GPU sculpting.

**Finished when:** A hero asset finished in Studio, with quality against Krita and Blender.

**Nodes:** 0.6, 1.7, 2.1, 2.2, 3.7, 3.8, 4.4

### Phase 6. Simulation for games and film

**Goal:** 3D fluids, destruction, a detailed crash car, film-quality stills.

**Steps:** Break any mesh → 3D GPU fluids → detailed car → path tracer volumes and motion blur.

**Finished when:** Published measurements matched, and Cycles compared at equal time.

**Nodes:** 3.2, 3.3, 3.4, 3.5

### Phase 7. Video, colour and motion

**Goal:** Finish a film in Studio.

**Steps:** One export path → colour everywhere → hardware encoding and HDR → GPU compositing → timeline tools → motion graphics.

**Finished when:** A ten-minute 4K film with grade, titles and sound, nothing dropped.

**Nodes:** 1.8, 1.9, 1.11, 3.15, 3.16, 3.17, 4.6

### Phase 8. Audio production

**Goal:** Record and mix a song live.

**Steps:** Low-delay device layer → live mixer → outside plugins → recording and takes → edit and mix windows.

**Finished when:** A song recorded and mixed in Studio, with measured delay under 10 ms.

**Nodes:** 1.10, 2.7, 3.18, 4.7

### Phase 9. Modelling and characters

**Goal:** Make a character from nothing.

**Steps:** Polygon editing → UVs → USD editing → rigging → procedural graphs → live link.

**Finished when:** A character modelled, rigged, animated and used in the game.

**Nodes:** 2.3, 2.4, 3.6, 3.9, 4.3, 5.2

### Phase 10. Engineering, science, code and maps

**Goal:** Bring your own problem, not a preset.

**Steps:** Show what exists (debugger, maps, code tools) → CAD sketching and picking → simulation set-up → deeper solvers → circuit boards and machining.

**Finished when:** Each area repeats a public tutorial of its reference product from start to finish.

**Nodes:** 2.8, 2.9, 2.10, 3.10, 3.11, 3.12, 3.13, 3.14, 3.19, 3.20, 3.21, 3.22, 3.23, 3.24, 3.25, 3.26, 4.5, 4.8, 4.9, 4.10, 4.11

### Phase 11. Foundations

**Goal:** Fast, proven building blocks.

**Steps:** Only where a phase above needs it, or where a measurement shows we are slow.

**Finished when:** A recorded speed or feature comparison for each one.

**Nodes:** 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 0.9

## Now

Only work that has started. Update this list when a job lands or a new one starts.

| Job | Phase | State on 2026-12-30 |
| --- | --- | --- |
| GPU renderer: lighting quality, glTF and the Khronos comparison | 1 | game part merged; [third blind review](nodes/2.5.md#third-blind-picture-review-2026-12-25) 3 to 6 of 10, held back most by plain materials, crude figures and empty scenes. On the candidate: scanned people with recorded movements in the Foundry and Night Watch (Microsoft Rocketbox, MIT), the guard with a hand lamp; shading in corners and under things, a fifth closer to traced light than before; hot metal, screens and windows light what is around them; light shows in misty air (0.6 to 1.8 ms on a Radeon 740M), without bright blocks where a lamp is near; exposure follows the picture, and bright colours stay colours; metal shows the room around it (16 to 25 % off exact, before up to 100 %); small things throw short shadows in the light of lamps too; no more dark seams at low steps and no white dots along outlines; surfaces take 15 to 20 % less with the same picture (Foundry 29 ms at high, before 34); now: light in the air and shadows of lamps for less, then a fourth review once levels have better materials |
| A game from levels, own models, sounds and Luau scripts, with menus, saves and packages | 2 | merged, works on Linux ([limits](nodes/4.1.md#version-2-levels-2026-12-24)) |
| Second, different game from files and scripts only, by a helper who did not build the engine | 2 | finished: Foundry, played through without a window (`--rehearse`) alone and with several players; first played by hand on 2026-12-30. What that person found is repaired: workers run with weight, the furnace has a real fire that follows its heat, steam guns help until the end and say why when they starve, and standing at the furnace no longer wins (rehearsal `camp`). It listed what the engine lacked; pausing, slow time, playing together from a menu, lights and visibility from scripts and more were added since |
| Multiplayer: server, prediction, replication, scripts | 2 | built, being finished and reviewed; crates and balls that a player pushes move at once and not after the way to the server and back; cars answer their driver at once, and drivers see each other within 2 to 28 cm of where they are at the server with 100 ms of delay; only tried on one computer |
| Animated characters in the game | 2 | state machines and blend spaces run in levels and scripts, with clips from other files, shapes that scripts or clips change, and feet that stand on steps and slopes; heads and bodies that look and aim at things, and hands that hold on to them, within 1 mm in every picture; capes, hair and tails that swing, blow in the wind and slide off the body (0.02 ms per figure); figures that find their movement by themselves in long recordings (motion matching: a look through an hour of them takes about 0.1 ms); Studio edits the graphs with a live figure beside the level, not yet the last two; clips that end exactly where a script wants, as at a ledge or handle (motion warping), also for guests; an hour of recorded clips takes 35 MB in place of 277, and each clip also plays with left and right exchanged for no more memory |
| Physics: walking, moving platforms, breakable objects, joints, vehicles | 2 | walls, crates and panes break in levels, scripts, saved games and multiplayer, and the work of breaking is spread over steps; joints and motors with a view in the level editor; cars have gears, tyres that slip and skid, a hand brake, axles that lock and stabilizers, checked against theory (cornering, braking, ice, slopes); the game now uses several cores: a pile of 10,000 pieces takes 14 to 26 ms per step instead of 41 to 63, Jolt about a third less; the moment when ten walls break at once is spread over steps; now: an engine of our own from the best parts of Box3D, Jolt and Rapier, next row |
| Our own rigid-body engine under the game's physics, decided on 2026-12-30 | 2 | works alone and, on `linux/w38/bridge`, under the games; being finished and reviewed, Rapier stays on the candidate until then. A step with 10,000 loose pieces takes 7.2 instead of 24.4 ms while they fall and 2.5 instead of 24.2 after a blow (six threads); walkers, cars, balls and ragdolls take a fifth to two thirds less. Slower so far: ragdolls that lie still, on one thread (1.83 instead of 1.40 ms), and rain of many pieces against Box3D (3.1 instead of 1.9 ms) |
| Our own in place of other people's libraries, decided on 2026-12-30, in this order | 1, 2, 4, 6 | All of it comes together on Forge's `linux/w39/join`, which the games people play do not use yet; on 2026-12-31 it passed 5,854 tests, 21 of 21 rehearsals and all lints. 1. the rest of physics: crash simulator and general physics on our engine, modelling tools off Parry: done, in the joined tests. 2. simpler versions and pieces of models in place of meshoptimizer: 1 to 16 % fewer triangles and no more strongly wrong pixels in four test scenes; on average about twice as close to the full models in the Foundry and the yard, but 4 % further off in the wood and 12 % in the Bistro, where the lead written here before was grain of the light. House and fir still jump more while one walks closer. Ready on `linux/w39/simplify`; whether to switch is being decided. 3. finding the way in place of Recast: a map of 1 km² in 1.07 instead of 2.11 s, and crowds no longer freeze beside a free doorway: 2,141 of 6,500 did, 0 of 13,000 do now. 4. film pictures: traced with our own tree in place of Embree, 1.08 to 2.4 times as fast (building the tree with care takes 1.5 to 3.1 times as long); our own cleaner is 5 to 9 % behind Open Image Denoise and blotchy in dark rooms, so Intel's stays the default and ours stands in where it is missing. 5. Studio's interface: egui stays unless decided otherwise, its screens draw in up to half the time |
| Decals: bullet holes, skid marks and signs that lie on whatever is there | 2 | done on the candidate: placed in the level editor or left by scripts, on walls, ground, cars and figures, with tracks of tyres, in multiplayer, with an editor of their own and seven ready-made ones; 100 of 20 cm cost 0.2 ms on a Radeon 740M, 1,000 cost 1.5 ms, a track of 1,000 points 2.3 ms; not kept in saved games |
| Trees, bushes, stones and grass that grow on the ground by rule | 2 | done on the candidate: by layer, slope, height and in groups, in the level editor with brushes that clear places; simpler versions and wind made by the game; trunks in the way of bodies and walkers; scripts fell trees, also in multiplayer and saved games; grass of up to four thin blades a root, in tufts, that covers as much from far as from near (within 25 %) and darkens the ground below it (within 5 % of theory); grass and flowers lie down below feet, crates, fallen trunks and wheels, along the slope, and stand again within nine seconds; crowns that let the sun through and needles that cover as much from far as from near; plants far away, which are flat pictures, are as bright as their leaves from every side (they were up to four times as bright); the example wood takes 41 to 46 ms on a Radeon 740M in 1080p at high with all of today's light, the goal is 16; leaves, bark, stones, stumps, ferns and ground from scans (ambientCG and Poly Haven, CC0), about as fast as before; simpler versions keep the leaves of a tree; missing: painting single plants, shadows of blades |
| Characters that decide by themselves: what they see and hear, and what they do then | 2 | done on the candidate: trees of what to do and when in files of their own, sight, hearing, searching, finding cover, in levels, scripts, saved games and multiplayer; an editor that shows what somebody is at while the level plays, with five to start from; 200 of them cost 0.56 ms per step, 800 cost 2.9 ms |
| Games in several languages | 2 | done on the candidate: texts in files by language with plurals, numbers and dates, chosen by the player and changed at once, also right to left; pictures, sounds and screens per language; a table of all texts in Studio; missing: line breaks for Thai, Lao and Khmer, and a font for Chinese, Japanese and Korean |
| Figures that fall (ragdolls), get up again, and stagger from blows | 2 | works in levels, scripts, saved games and multiplayer; limbs can keep some strength and follow an animation while they fall; a blow on somebody standing bends them and a shot names the limb it hits; the editor draws the limbs; 64 lying figures cost 0.13 ms per step once they rest; whoever falls puts their hands out and saves their head (37 to 49 % softer knocks in 24 falls); whoever is pushed leans, steps to where they can stop, or falls, without any clip and with feet that do not slide; their arms help; figures from other programs fall and balance as well as the engine's own, whatever their collar bones and hips hang on; next: holding on to things nearby |
| Cutscenes: who moves where, cameras with cuts and blends, clips, lights, sounds, spoken lines, events for scripts | 2 | play in levels, scripts, saved games and multiplayer, where everybody sees the same at the same time; made in an editor with a timeline |
| Finding the way: navigation for game characters | 2 | works in levels and scripts, as fast as Recast/Detour on the same map, and in the level editor; the first step of 200 walkers on a map of 1 km² takes 3.3 ms of scripts and not 10.7; on large ground that loads in parts a rough map leads walkers around lakes and walls that are longer than what is loaded, and tells them when there is no way; 20 walkers at 30 m/s cost 1.5 ms per step, 7 ms at the most; the surfaces are built once and kept on the disk, and exported games bring theirs; missing: links and moving bodies on that map |
| Particle effects from files, in levels, scripts and multiplayer | 2 | done on the candidate: simulation (100,000 particles in about 3 ms on one core), drawing (3.4 to 3.8 ms on a Radeon 740M; the goal of 2 ms is not reached), an editor, ready-made effects with pictures of simulated fire and smoke, and effects that run in the level view |
| Large worlds loaded in parts, with sleep and saves | 2 | joined with sound, effects and menus; ground of many kilometres in tiles, with holes, brushes and pictures; particles fall on it, and characters walk all over it |
| Game sound: events, interactive music, rooms, muffling behind walls | 2 | works in levels and scripts; Studio edits sound banks (events, music, mixer) and plays them while they change; FLAC, Vorbis, Opus and MP3 play without anything installed, and loop without a gap |
| Menus and displays inside games | 2 | done on the candidate: layouts, controls, own fonts, mouse, keyboard and gamepad; made in a visual editor or by scripts, with five ready-made screens; not tried in a real window on Windows; missing: text input for Chinese, Japanese and Korean while it is composed, and long lists that build only what shows |
| Level editor with the real picture, and the game running inside it | 3 | works as `forge-studio`, tested on Linux without a look at the window by a person; a view that was made smaller to stay fast is drawn sharp once nothing moves |
| Game scripts checked and written in the level editor, with completion and marked mistakes | 3 | done on the candidate: Luau's own type checker finds mistakes before anybody plays (21 scripts in about 0.1 s), in an editor beside the level; scripts stop at a line and show their values, and all scripts can be searched |
| Light that bounces from surface to surface, without preparing anything | 1 | done on the candidate: follows lamps, sun and doors as they move; 3.9 of 255 off a path tracer in a room with windows, 121 without it; costs 2.4 to 6.5 ms on a Radeon 740M in 1080p (the Bistro 6.5 instead of 12.4 since rays walk both trees at once; now 4.2, and 2.7 where the graphics card has units for rays); figures shade it, and lamps without shadow maps, for 1.1 ms more; lamps in photographed skies light rooms through windows, and nothing of the day stays when night comes at once; [against published pictures](https://github.com/KhronosGroup/glTF-Render-Fidelity) 34 of 44 scenes are as close to Blender Cycles as the median of five real-time renderers or closer, and 35 with bounced light, which those do not have; leaves let it through and count as open from both sides, so the ground of a wood has no pale patches any more; missing: figures that pass it on, and the hall of Sponza gets about half of the light that it should |
| Mirrors: what stands around in smooth surfaces | 1 | done on the candidate: wet floors, polished metal and glass show the lamps and walls that are in the picture, within 1.2 % of an exact mirror; costs 1.4 ms on a Radeon 740M, 5.7 ms with a wet floor over half of the picture; windows, paint and water also show what is outside the picture, from places around the eye that rays look from: polished metal is 9 instead of 49 % off, for 0.8 to 1.6 ms in the Bistro; really smooth surfaces such as windows send rays of their own, so they show the house across the street with its windows and ivy, 7 % off where it was 31 %, for 2.3 ms in the Bistro; missing: figures and grass outside the picture, the same for ground and materials of nodes, softer edges on rougher surfaces |
| A sky worked out from the sun and the air | 1 | done on the candidate: day, evening and haze without choosing colours, within 12 % of traced light at every height of the sun; its colours are 1 % off those of the whole spectrum, where the usual three wavelengths make evenings up to twice too red, so there is a blue hour; costs about 1 ms of 46 in the wood on a Radeon 740M; stars at night, one by one as it gets dark; a moon with the real face and phases that takes over when the sun has set; missing: the view from high up, the moon in levels and scripts |
| Clouds with depth that pass over and shade the land | 1 | done on the candidate: as many as asked for within 3 %, by day, in the evening and at night, sharp on the screen with rays for each view at half its size, and one picture of the whole sky for mirrors and light; 0.6 to 1.0 ms on a Radeon 740M; missing: flying through and above them, other kinds, maps of where they are |
| Materials that are ready to use: stone, brick, wood, metal and more | 1 | twelve done on the candidate, for walls, models, ground, roads and fences, with sounds and dust; the yard of Night Watch, the stone room and the Foundry wear them; cost 2 to 5 ms on a Radeon 740M; stones and joints have depth and roads turn their stones; missing: dirt on ground layers, things that are not all alike |
| Detail chosen for parts of very large models, and nothing drawn that is hidden | 1 | first half done on the candidate: between three cliffs of 2 million triangles each the picture takes 16.0 instead of 26.8 ms on a Radeon 740M; a model of 2 million takes 3 to 4 s to load; choosing the pieces takes 0.7 instead of 4.7 ms in the Bistro; what stands behind other things is not drawn where that is quicker (0.17 of 1.15 million triangles left in a street, 20.6 instead of 23.8 ms; nothing gained in the Bistro, where pixels cost more than triangles); missing: loading models in parts |
| Shadows of the sun that stay from frame to frame | 1 | done on the candidate: the middle map takes 0.3 instead of 1.9 ms in the wood and 0.2 instead of 1.0 ms in the Foundry on a Radeon 740M; the near one is kept too, 0.5 instead of 2.8 ms while walking in the Bistro; those of lamps are drawn again only where something moved, 0.5 to 0.7 in place of 1.2 to 1.7 ms in the Foundry |
| Pictures as from a camera: focus, motion blur and colours | 1 | done on the candidate, in levels, scripts, cutscenes and the editor; within 1.1 to 2.8 of 255 of the average of many exact pictures, where a sharp one is 2.9 to 7.1 off; colour tables from other programs (`.cube`), grain and colour fringes; a player can turn the blurs off; places in a level can have a look of their own; each blur costs about 3 ms on a Radeon 740M in 1080p with other work beside it; missing: a colour table for each such place |
| Pictures of models kept small on the graphics card (BC7 and BC5) | 1 | done on the candidate, with a store on the disk and KTX2 files; exported games bring theirs (Foundry 157 instead of 78 MB, exported in 15 s); only the sizes that can be seen are loaded, with the same picture (pictures of the Bistro 85 to 147 MB instead of about 245); files are only unpacked when their compressed picture is missing, and simpler versions of models, skies and pictures of decals are kept as well: the Foundry shows its first picture after 1.9 s instead of 3.0 and needs 352 MB at most instead of 548, the wood after 2.1 instead of 5.0 s with 299 instead of 463 MB; everything changes to compressed pictures while the game runs; missing: tiles of very large pictures, a soft change from one size to the next |
| A large scene from outside, the Bistro street, to test against | 1 | runs: 45 to 48 ms by day and 39 to 41 at night in 1080p on a Radeon 740M; starts in 4.0 s; looks good by day; edges at night are smooth, and a level in one large file has bounced light and lamps too; at night the strongest lamps light every pixel for themselves with sharp shadows, and a camera's white and exposure can be set; on the laptop's own graphics card, a GeForce RTX 4050, `high` takes 5.7 ms by day and 7.7 at night, `low` 2.9 and 2.4; the Foundry, Night Watch and the wood take 4.5 to 6.5 there, below the firs 9.2; now: the 5 ms that the strongest lamps cost |
| One pool of threads for everything, and Tracy to see where time goes | 11 | done on the candidate, 7,031 tests passed; 400 deciding characters take 2.3 ms in the test that took 10.9 to 23.6, a step of the Foundry gains little |
| Speed of everything, in one night of measuring and changing (2026-12-28 to 29) | all | done on the candidate, with the same pictures (at most 0.42 of 255 apart on average). On a Radeon 740M in 1080p with the settings a player starts with, the graphics card needs 14.2 instead of 18.1 ms in the Foundry, 12.0 instead of 14.6 in Night Watch, 17.4 instead of 20.9 in the Bistro at night and 17.1 instead of 22.7 at the ferry; the goal of 12 ms is reached in one place only. On an RTX 4050 the whole picture takes 5.9 instead of 6.9 ms in the Foundry and 7.2 instead of 9.4 at the ferry, and the processor prepares the ferry in 5.1 instead of 9.1 ms. The wood has new trees made from scans and costs more than the old one (22 instead of 19 ms). A level starts in 5 to 6 s instead of 30 to 42 when the driver has kept nothing (10 to 22 s the very first time). 100,000 objects take 568 instead of 1,042 MB, or 80 instead of 238 when they load in parts. Steps of a game with 20,000 still things take 0.31 instead of 1.15 ms, scripts run 2 to 3 times faster, particles 2.4 times. Studio shows a large level 0.9 instead of 2.0 s after its start, and a frame at rest takes 16 instead of about 50 ms. Brushes, sound mixing, circuit boards, cutting paths, fluids, crash and flow simulation are 1.2 to 100 times faster with the same results. Studio's code tools read all of Forge (3,701 files) in 2 instead of 14 s. Tests of game worlds need less than half the time |
| Memory that a large level takes | 1 | the Bistro takes 0.53 instead of 3.3 GB beside the graphics card and starts in 4.0 instead of 5.2 s; pictures are read in parts as they are needed; done on the candidate |
| The three best methods for every node | all | [written down](research/METHODS.md), with sources |
| Simpler versions of every model, made while it loads | 1 | done on the candidate: a field of 2,500 machines draws 1.9 instead of 10.7 million triangles, 19.9 instead of 24.2 ms |
| Materials made by joining nodes | 1 | done on the candidate, with an editor; missing: graphs within graphs, light bent by glass, and materials of ground and plants |
| Fewer pixels drawn and more shown: smoothing and upscaling over time | 1 | wins against four samples for each pixel, standing and in motion, and so `high` and `best` start with it (a player can choose): the wood is 4.9 instead of 7.3 of 255 off the exact picture and takes 31.8 instead of 41.9 ms on a Radeon 740M, the Bistro 5.1 instead of 6.4 off and 33.8 instead of 37.1 ms, Night Watch 1.4 instead of 1.8 off for 1 ms more; far firs have no dots before the sky any more; missing: fine detail in motion is a little soft, wires thinner than a pixel break up, and the limit of 8 ms on a 740M is not kept yet (17 to 18 ms) |
| Paths for things to follow, then water | 2 | done on the candidate: seas, lakes and rivers in levels, scripts, the editor and multiplayer; things float, figures swim; a lake over half of the picture takes 2.5 ms on a Radeon 740M in 1080p, 2.0 with smoothing over time (the goal was 2); missing: wakes, bright lines on the ground below waves, glass and bubbles under water |
| Models and movements from other programs: FBX, OBJ and glTF | 3 | done on the candidate: shapes, skeletons, takes, face shapes, materials and pictures, brought in with a menu or by dropping them on Studio, figures turned to look the right way, those of glTF files too; glTF files packed with meshoptimizer are read, those packed with Draco not yet; when the original changes, the new version takes its place in every level with one click, and Undo takes it back; missing: lamps and cameras, glass and coats |
| Everything in the level editor as commands, for scripts and AI agents | 3 | done on the candidate: every menu entry, key, button and drag is a command with checked values; what is done by hand can be recorded and played again; agents work inside the open window through a private socket, and the person sees and can undo each step; scripts alone made Foundry and Night Watch again, 84 files, and they play the same; now: gaps on Windows, and a whole new level made by an agent |
| Project catalogue: search, where-used, labels, safe moves | 3 | merged, [measured on 100,000 files](nodes/5.1.md); its Studio screen shows a picture of models, levels, effects, menus and sounds |
| Interface toolkit: egui chosen after [measuring it](nodes/1.5.md#toolkit-for-parity-egui-measured-2026-12-24) | 4 | look, fonts, controls and recovery after a graphics card reset done; windows that dock and tear off, big lists and picture grids done, not yet tried by a person |
| Linked media in portable projects | 3 | works on Linux; projects below a linked folder being built |
| Windows: what the last full run found | all | the causes are fixed, one test left; Studio's 328 test programs become a handful, to save hours per run |

Landed on the candidate branch on 2026-12-24: exported Linux games carry SDL3 and open for play; MATLAB-style notebooks with a
published spectral analysis; published measurements for the flow, beam and stroke solvers; animation state machines, blend spaces, layers,
root motion and basic retargeting, as a library; the game sound engine; terrain brushes; the project catalogue; wgpu 30; safe renaming
across a Rust project; printable maps.

## Every node

Size of the remaining gap is the audit's rating. "First work" is what to do next, not everything that is left.

| Node | Name | Reach | Now | Phase | First work | Proof |
| --- | --- | --- | --- | --- | --- | --- |
| 0.1 | Build and repo discipline | Bazel with GitHub Actions | close | 11 | Test the current Forge commit in CI; cache builds; remove the pinned old commit | A fresh clone builds and tests on Linux and Windows from one command, on every push |
| 0.2 | Math library | Eigen | close | 11 | SIMD vectors and matrices where profiling shows a need | Speed table against Eigen and glam on the same operations |
| 0.3 | Data structures and memory | Abseil containers | close | 11 | Use what exists or remove it; adopt a proven hash map and small vector | Speed table against Abseil on real workloads |
| 0.4 | Job system | oneTBB | close | 11 | Work stealing, priorities, parallel sort and scan | Speed table against oneTBB, including uneven work |
| 0.5 | Serialization and asset format | FlatBuffers | far | 11 | Read assets without copying; versioned schemas | Gigabytes per second against FlatBuffers; old files still load |
| 0.6 | Command and undo system | Photoshop history | close | 5 | Memory budget, named snapshots, branches | A long editing session stays inside its budget and any state can be restored |
| 0.7 | Plugin/module system | Unreal Engine Live Coding | far | 11 | Use it for real tools; several modules with versions | Change a tool's code while Studio runs, on Linux and Windows |
| 0.8 | Scripting and automation API | Blender Python API | far | 3 | The Luau scripting layer, then the same API over all of Studio | A script recreates a full project; every command a button can do is in the API |
| 0.9 | Logging, tracing, test harness | Tracy | far | 11 | Live view of CPU, GPU, locks and memory | Overhead and detail compared with Tracy on the same run |
| 1.1 | Window and input | SDL3 | close | 4 | Text entry for all languages, touch, vibration, drag and drop, Windows controllers | SDL3's own test list; tablet curve and delay measured on real hardware |
| 1.2 | GPU abstraction | Unreal Engine RHI | far | 2 | Shared frame scheduling for all GPU work | One frame graph runs renderer, images and simulation; memory use measured |
| 1.3 | 2D vector renderer | Skia | close | 4 | Filters, missing SVG parts, GPU text | Pictures and speed against Skia on a public SVG set |
| 1.4 | Text and fonts | HarfBuzz and DirectWrite | close | 4 | Add Inter and a wide-coverage fallback font; colour emoji; variable fonts | Same shaping as HarfBuzz on its public test text |
| 1.5 | UI framework and editor shell | Qt | far | 4 | Shared controls: tree, table, text entry, menus, dialogs, floating windows, screen readers | Every studio uses them; sharp at 1080p and 4K; usable by keyboard and screen reader |
| 1.6 | Reflection and properties | Unreal Engine property system | close | 4 | Use it for every inspector panel and for scripting | No hand-written property panels left |
| 1.7 | Node graph framework | Houdini networks | close | 5 | Inline expressions, reusable versioned assets | 5,000-node graph timed against Houdini's published behaviour and Blender |
| 1.8 | Timeline framework | Premiere Pro and After Effects timelines | far | 7 | Nested sequences, ripple, roll, slip, slide, time remapping, curve editor | A published edit exercise done with only the timeline tools |
| 1.9 | Media I/O | FFmpeg | far | 7 | Hardware encoding, 10-bit and HDR, ProRes and DNxHR, subtitles, timecode | Files open correctly in other players; quality and speed against the ffmpeg command line |
| 1.10 | Audio device layer | JUCE with ASIO | far | 8 | Low-delay sound on Linux and Windows, MIDI | Under 10 ms round trip and an hour without a dropout, measured on hardware |
| 1.11 | Color management | OpenColorIO as used in Nuke | close | 7 | Same colour pipeline on the GPU and in every view | Every view matches OpenColorIO's own output within one step of 255 |
| 2.1 | Raster image engine | Photoshop | far | 5 | GPU compositing in Studio, large files on disk, groups, adjustments, filters, 16 and 32 bit | Results against Krita and published blend formulas; 16k by 16k with 50 layers stays smooth |
| 2.2 | Brush engine | Photoshop and Krita brushes | far | 5 | Pressure curves, image tips, texture, scatter, smoothing, presets | Stroke delay against Krita on the same tablet |
| 2.3 | Mesh kernel | Maya and Blender modelling | far | 9 | Edit polygons of any size: extrude, bevel, inset, loop cut, bridge; UV unwrapping; live modifiers | Same operations against Blender, run headless |
| 2.4 | Scene system | OpenUSD with Omniverse | far | 9 | Edit USD layers, variants and references; export | Pixar's usdchecker passes; round trips keep everything |
| 2.5 | Real-time renderer | Unreal Engine 5 | far | 1 | glTF models, all materials, HDR lighting, reflections, many shadowed lights, huge scenes, upscaling | 44 Khronos scenes at or below the typical real-time renderer's error; steady 60 frames a second at 1080p |
| 2.6 | Animation core | Unreal Engine 5 animation | far | 2 | State machine, blend spaces, root motion, layers, retargeting; skinning on the GPU | Joint positions against Blender; feet do not slide |
| 2.7 | Audio DSP engine | REAPER | far | 8 | Load outside CLAP and VST3 plugins safely; side-chains; no allocation while playing | Ten free plugins run for an hour; output matches a second host |
| 2.8 | Numerics core | MATLAB and SciPy | close | 10 | N-dimensional FFT, stiff equations with events, constrained optimisation, sparse solvers | SciPy's own test problems: accuracy and speed |
| 2.9 | 2D constraint solver and sketcher | SolidWorks sketcher | far | 10 | Arcs, splines, slots, 15 or more constraint types, drag to edit | A published sketch set solves; dragging stays above 60 updates a second |
| 2.10 | Code editor core | Visual Studio Code | close | 10 | Hover help, live errors, quick fixes, search across files, terminal | The same editing tasks timed in VS Code |
| 3.1 | Rigid-body physics | Havok and Jolt | close | 2 | an engine of our own from the best parts of Box3D, Jolt and Rapier, as the user decided on 2026-12-30 (alone, on the same piles, Box3D took a quarter to a half of the time of the others); vehicle, character, ragdoll | Same scenes as Jolt's own speed test; motion against worked-out physics |
| 3.2 | Soft body and deformables | Houdini Vellum; BeamNG.drive for the crash simulator | far | 6 | Cars with hundreds of nodes, tyres, drivetrain, damage; better cloth | Crash energy and crush distance against published tests; still real time |
| 3.3 | Fluids and smoke | Houdini FLIP and Pyro | far | 6 | 3D liquids and smoke on the GPU, sparse grids | Published 3D dam-break measurements; speed against Blender's fluid solver |
| 3.4 | Destruction | Unreal Engine Chaos and Houdini RBD | far | 6 | Break any mesh, with support, clusters and dust | 10,000 pieces in real time; mass is conserved |
| 3.5 | Path tracer | Arnold and Cycles | far | 6 | Volumes, motion blur, displacement, noise-based stopping | Same scenes and time budget as Cycles, error against a converged image |
| 3.6 | Procedural geometry | Houdini | far | 9 | General building blocks, small programs per point, volumes, reusable assets in a graph view | Three public Houdini exercises rebuilt |
| 3.7 | Sculpting | ZBrush | far | 5 | GPU sculpting in Studio, symmetry, masks, layers, remeshing | 5 million polygons at 60 frames a second inside Studio |
| 3.8 | Texture painting and material authoring | Substance 3D Painter | far | 5 | Paint on the 3D model, all channels, smart masks, tiled UV sets | Bakes against Blender; a public texturing exercise finished |
| 3.9 | Rigging tools | Maya | far | 9 | Skeleton and weight tools, automatic binding, face shapes, controls | A character rigged from nothing, checked against Blender's deformation |
| 3.10 | B-rep CAD kernel | Parasolid | far | 10 | Loft, sweep, shell, draft, repair, direct edits | Public STEP files import, edit and reopen in FreeCAD |
| 3.11 | Parametric feature tree | SolidWorks | close | 10 | Patterns, mirror, shell, loft, configurations | A 100-feature part rebuilds; volumes against FreeCAD |
| 3.12 | Assemblies and drawings | SolidWorks | far | 10 | Sub-assemblies, mechanical mates, section and detail views, tolerances, PDF | A public assembly exercise drawn and dimensioned |
| 3.13 | CAM | Mastercam | far | 10 | Rest machining, 3D roughing, more tools, 4 and 5 axis, turning | Outside simulator shows no gouges; a real part is cut |
| 3.14 | EDA | Altium Designer | far | 10 | Many layers, matched pairs, standard footprints, better routing, 3D view | KiCad's rule check passes on the same board; factory check passes |
| 3.15 | Compositor and color grading | Nuke and DaVinci Resolve | far | 7 | Node graph on the GPU, curves, windows, roto, 3D camera tracking | 4K in real time; public tracking footage with known camera |
| 3.16 | Nonlinear video editing | Premiere Pro and DaVinci Resolve | far | 7 | Everything reachable in Studio, multicam, speed changes, project exchange | Ten-minute 4K export with every frame accounted for; opens in another editor |
| 3.17 | Motion graphics | After Effects | far | 7 | 3D layers and cameras, nested comps, mattes, expressions | A full title sequence rebuilt and compared frame by frame |
| 3.18 | DAW features | Pro Tools and Ableton Live | far | 8 | Live mixing, delay compensation, time stretching, takes, instruments | A multitrack song recorded and mixed live, start to finish |
| 3.19 | FEM solver | Ansys Mechanical | far | 10 | Contact, shells, beams, plasticity, buckling, vibration, meshing of CAD parts | The public NAFEMS problems, and CalculiX on the same models |
| 3.20 | CFD | Ansys Fluent | far | 10 | 3D flow on real shapes, turbulence, moving parts, two fluids | Published wind tunnel cases, and OpenFOAM on the same meshes |
| 3.21 | Multiphysics | COMSOL Multiphysics | far | 10 | General equations and coupling between any of them | Ten published COMSOL examples within their stated accuracy |
| 3.22 | Block-diagram simulation | Simulink | far | 10 | Drawn diagrams, nested blocks, stiff solvers, event detection, code export | Published Simulink examples, same curves |
| 3.23 | Matrix language and notebook | MATLAB | far | 10 | Loops, functions, tables, toolboxes, larger data | A set of public MATLAB examples run unchanged; checks against GNU Octave |
| 3.24 | GIS core | ArcGIS Pro | far | 10 | Overlay analysis, watersheds, laser scans, web layers, very large files | Same operations against QGIS and GDAL |
| 3.25 | Debugger and profiler | Visual Studio debugger | far | 10 | Show what exists: conditions, watches, threads, charts; attach; live sampling | Debugging tasks timed against VS Code with LLDB |
| 3.26 | Semantic code index | JetBrains RustRover | far | 10 | Extract, inline, change signature, live warnings | Each refactoring compiles and passes tests on public Rust projects |
| 4.1 | Game runtime | Unreal Engine 5 | far | 2 | Own models, sounds and rules; animated characters; menus; saves; streaming worlds; networking | A second, different game made without engine edits, packaged and played on another PC |
| 4.2 | Game editor | Unreal Editor | far | 3 | 3D editing with move, rotate, scale; prefabs; terrain tools; play in place | A level built from nothing in Studio, and the same level timed in Unreal or Godot |
| 4.3 | DCC Studio | Maya and Blender | far | 9 | Bring modelling, UV, rigging and animation together | A character made from nothing and used in the game |
| 4.4 | Image and Texture Studio | Photoshop and Substance 3D Painter | far | 5 | Full-size painting view in 2D and 3D | A hero asset finished without leaving Studio |
| 4.5 | CAD Studio | SolidWorks | far | 10 | Sketch, click faces and edges, add features | A public CAD exercise finished by hand; the part printed |
| 4.6 | Media Studio | DaVinci Resolve Studio | far | 7 | One export path; colour, titles, effects and scopes pages | A finished short film delivered with nothing dropped |
| 4.7 | Audio Studio | Pro Tools | far | 8 | Edit and mix windows, piano roll | A finished song mixed only in Studio |
| 4.8 | Sim and Analysis Studio | Ansys Workbench and MATLAB | far | 10 | Bring your own shape, materials and loads; live progress; 3D results | A public Ansys tutorial repeated from start to finish |
| 4.9 | Dev Studio | Visual Studio Code and JetBrains IDEs | far | 10 | File tree, tabs, search, Git, several projects | Broadsword is developed in Broadsword for a week |
| 4.10 | EDA Studio | Altium Designer | far | 10 | Draw schematics and boards by hand | A board designed, made and working |
| 4.11 | Geo Studio | ArcGIS Pro | far | 10 | Layers, styles, page layouts | A map designed and printed; terrain used in the game |
| 5.1 | Unified asset database | Unreal Engine asset registry | far | 3 | Asset browser with previews, where-used, history | 100,000 assets searched instantly; change shows live everywhere |
| 5.2 | Live link and round-trip | NVIDIA Omniverse | far | 9 | Live link between running programs | Edit in Blender, see it in Studio in under a second |
| 5.3 | AI agent layer | Unity AI | close | 3 | Let the agent see, test and fix what it builds | A level from a sentence, checked by a separate reviewer |
| 5.4 | Studio UI shell | DaVinci Resolve pages | close | 4 | Sharp interface, several screens, saved workspaces | Every page reaches its own studio's target |

## Needs a person or hardware

These cannot be proven by an agent on this PC: tablet pressure and delay (1.1, 2.2), sound delay through a cable (1.10), a second PC
(4.1), a cut or printed part (3.13, 4.5), a manufactured board (3.14, 4.10), a printed map (4.11), Windows with a real graphics card
and screen (all studios).

## Decisions for Lazlo

- Whether the products in the "Reach" column are the right ones.
- Whether the new renderer replaces the two older real-time ones, with one kept only for checking.
- Outbound licence, and any library whose licence is not clearly fine.

## Risks

- **Size.** Large teams have worked on these products for decades. Many far nodes will stay in progress for a long time.
- **Builds are the bottleneck**, not writing code: one build at a time keeps this PC usable.
- **Breadth.** Eleven phases at once would finish nothing. Keep a few jobs open and close them.
