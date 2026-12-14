# Broadsword parallel plan from Assignment 39

14 December 2026 · [Delivery packages](DELIVERY_PLAN.md) · [Product goals](../ROADMAP.md) · [Last handoff](../PROGRESS.md)

**First delivery.** Build a game from a saved Studio level, an actual playthrough and an authored soundtrack. Compare the same scene before and after one visible graphics improvement. Someone else must be able to unpack the game locally, finish it and trace what they see and hear back to the project.

This schedule starts at root `4edd4f55c54fa92482ed4d0cda6d47bbcfe5037e` and Forge `cf02b05b5cc1c03f6312fa0211ee7450645ddc3b`. [Board 38](../review/dispatch-38/index.html) predates the Studio overlay correction. It has **86 verified local packages, nine blocked, thirteen waiting, H05 ready and twelve external items**. The local [planning board](../review/parallel-39/index.html) explores this snapshot. The tables below also work without local review files. No package changes state here.

## How to run two tasks at once

The [current configuration](../broadsword.toml) admits **two active tasks total**. The eight teams below describe specialties. The coordinator may occupy one seat. Independent reproduction uses a released seat. Check live claims before starting. The pairs are ordered suggestions, with no requirement to wait for a whole row or spend a fixed number of days on it.

- **At launch** pin both heads, register narrow disjoint claims in the existing task board and isolate concurrent edits. Read shared inputs at the pinned revision. The integrator alone changes host registration, manifests, lockfiles and shared documentation. Route cross-domain work through the host or a shared lower layer. Keep the [four-layer boundary](adr/0005-four-layer-dag-and-wrap-first.md).
- **On this laptop** use one heavy build, GPU measurement or full suite at a time. Prefer the existing runner, one shared `build/`, one Cargo job and a second seat doing source review, fixture work or log analysis. Respect slot admission, the 20 GB floor and 2 GB job headroom. Stop launching heavy jobs under memory pressure. O04 already had an interrupted trial. Record waits and retries before suggesting more concurrency.
- **At handoff** finish a small local commit, then release the claim. The other agent reproduces it on the landed revision with a different input. The author can work on a disjoint next item. If both finish together, swap reviews. Only one reviewer uses the build slot at once. If scope overlaps, queue the integration change.
- **When blocked** record the exact missing input and move to the first independent task with available inputs. Use a fixture to develop against an interface, then repeat with the actual artifact before accepting the result. Start with the [blocked work](#what-unblocks-the-most-work) if the other seat owns the host. No need to idle both seats for a missing device.
- **At acceptance** follow [the existing verification method](stage7/VERIFICATION_METHODOLOGY.md). Keep the failure, passing control, selective fault, exact commands and counts including filters, both SHAs, environment, raw hashes, losing comparisons, rollback and independent replay in the normal `broadsword-evidence-v1` packet. Keep temporary logs under `scratch/` and final evidence under `review/`. A green component test cannot close a product journey.

## Assignment 39 in detail

**Seat 1 · B, game editor.** Begin with [Habit in Studio](../projects/forge/host/desktop-studio/src/habit_editor.rs) and its [integration tests](../projects/forge/host/desktop-studio/tests/habit_editor.rs). Use a copy of the [saved example](../review/dispatch-h05-engine/example/) and a second original layout requiring a strafe. First demonstrate that a saved trail alone cannot reproduce the user's run through the portable player. Keep the saved artwork independent of subsequent Paint edits.

**Seat 2 · A, rendering.** Start in a separate capture directory using the same original build, level and camera. Trace [the runtime draw path](../projects/forge/domains/game/game-runtime/src/play.rs). Preserve the existing CPU reference. Compare the world region at identical resolution, tick, inputs, lighting and exposure. Keep overlays separate. A test must detect the wrong material or camera. This can start before the recorder is ready. Replace scripted inputs with Seat 1's recording when available.

| Exchange | Concrete check |
|---|---|
| Game → graphics | Freeze the level and art hashes, camera, tick and effective controls. Studio advances ten ticks per movement. The player stops on the final crystal. Record the exact completion tick even mid-batch and assert 735 stereo frames per tick at 60 Hz. Translate the Studio X key to the player's S key and preserve sprint eligibility. Compare positions, pickup ticks and score after restart. A changed trail must invalidate the old run. |
| Audio → game | [Studio exports 48 kHz stereo](../projects/forge/host/desktop-studio/src/audio_mix.rs). [The existing packager](../projects/forge/domains/game/game-editor/src/habit/portable.rs) takes 44.1 kHz stereo PCM16, at most 60 seconds of music and 3,600 input ticks. Use a checked resampler or an explicit 44.1 kHz render. Test duration, pitch, channel order, clipping and exact tick count with an asymmetric signal and a real mix. Reject oversized or incomplete input. |
| Studio → player | Stage the saved level, pinned art, music and completed input via `HabitProject::write_portable_source`. Use the matching trusted [habit-player](../projects/forge/domains/game/game-editor/src/bin/habit-player.rs) to `pack` a new directory. Archive only its eight declared files locally. Pin player and ZIP SHA-256 separately. Extract into an empty location, run `--verify` with the trusted player and launch the extracted player's `--replay` from an unrelated empty working directory. Inspect first and final frames, pickup ticks, geometry and mixed audio against a direct run. Missing music, changed art, a truncated run or a mismatched executable must fail without overwriting the last good export. |
| Graphics → integration | First target ground contact and lighting on the runner and props. Follow with a real-time GPU comparison on the same project. Compare a fixed camera and moving camera. Verify unchanged simulation and audio. Report the actual renderer and any fallback, before/after images, median and p95 frame time, worst frame and memory. Review detail, shadows and flicker at gameplay scale. Keep the old path available if the candidate loses. Record any quality or performance regression. |

**First checks.** Run the existing `desktop-studio` test target `habit_editor`, then `game-editor` targets `habit` and `portable`, then the relevant `game-runtime` targets `playable_game` and `runner_material`. Recheck host commands and the dependency graph after integration. The [earlier portable proof](../review/dispatch-g04/README.md) is a reference. A developer-made portable example and the editor's own exported project are distinct tests. Another PC remains X06.

## Paired assignments

Read each pair left to right as two independent claims. The first three pairs form Assignment 39. Further pair numbers indicate a proposed order. The **Needs** column controls when each part can land. References to verified packages mean reuse their artifacts. Proposed improvements can start as isolated probes while their corresponding acceptance package is blocked.

**Teams** · A graphics · B games · C modeling and paint · D engineering and geography · E unified Studio · F audio and media · G automation and development · H infrastructure and independent checks.

Paths under `host/`, `platform/`, `domains/` and `core/` are relative to `projects/forge/`. Each path is a starting point. Claim just the files being changed. Evidence-only tasks get separate local output directories.

| Pair | Team | Deliverable | Starting scope | Needs | Handoff and failure check |
|---|---|---|---|---|---|
| 1 | B | Record a playable Studio run | host/desktop-studio/src/habit_editor.rs | H05 partial, G03, G04 | Save tick inputs for two trails. Replay after reopen. Reject stale art or a changed layout. |
| 1 | A | Capture the current game renderer | domains/game/game-runtime/tests | G02, saved trail | Save matched frames and timing at spawn and pickup. Deliberately change the camera to prove the comparison is sensitive. |
| 2 | F | Prepare the authored soundtrack | host/desktop-studio/src/audio_mix.rs | L04, audio format above | Reopen the mix and produce verified 44.1 kHz samples. Swapping channels or declaring the wrong rate must fail. |
| 2 | A | Improve one visible scene feature | domains/game/game-runtime/src/play.rs | Pair 1 captures | Compare contact shadows and lighting at the same ticks. Keep CPU fallback and reject changed gameplay or a hidden renderer switch. |
| 3 | B | Export from Studio and finish offline | host/desktop-studio/src/habit_editor | Pair 1 run, pair 2 audio, G04 and graphics decision | Add a visible export action. Verify both levels and damage controls with the trusted player. Repeat on the integrated graphics build. |
| 3 | H | Audit native inputs and recovery | scripts/native_deps.py | N01 and B04 evidence | Identify trusted archive gaps for every bundle. Rehearse a local restore in isolation. Reject a modified staged file. Keep missing history visible. |
| 4 | B | Make play continuous | host/desktop-studio/src/win32_host.rs | Pair 3 export | Play the live mix during held movement. Test key release, focus loss, mute and controller or audio disconnect. Check two presentation rates for stuck movement and audio drift. |
| 4 | A | Match color and renderer references | platform/color | R01, R02 and R03 losses | Compare reordered patches through the lit view and decoded video. Pin reference camera and exposure. Retain failing layouts and unavailable references. |
| 5 | E | Recover real projects after interruption | host/desktop-studio/src/session.rs | H02, H03, saved drafts | Interrupt saves across Model, Paint and open editor drafts. Recover last good revisions and unsaved changes where supported. Never replace a newer edit. |
| 5 | A | Qualify the high-detail renderer | domains/render/path-tracer | R04 fixtures, then R05 | Test glass, denoising, synchronization and large scenes. Name the actual backend and compare error, variance and cost. Force a fallback. |
| 6 | E | Edit graphs visually | host/desktop-studio/src/material_graph.rs | U01, U02, H03 | Build and rewire a material with visible controls. Group, reopen and undo. A broken edge must leave the last valid result intact. |
| 6 | D | Validate thermal and structural studies | domains/sim | F02, F03, F04 reference | Compare displacement, support balance and stress convergence. Match the published thermal case before F07. Change a coefficient to expose errors. |
| 7 | C | Paint a production asset | domains/image | P02, P03, R02 before S05 | Bake, layer, paint and correct a high/low mesh. Reopen in two consumers. Detect stale textures and test real pen input separately. |
| 7 | D | Correct vehicle simulation discrepancies | domains/physics/crash-sim | Z02 losses | Isolate initial contact, energy residual, crush and long-run parity. Preserve failed comparisons. Withhold vehicle validation until X09. |
| 8 | C | Model, rig and animate a character | domains/model | M01, M03, S05 and R05 for M04 | Start empty. Reload midway, change a key and render again. Catch lost joints or materials. Test a cleared USD character separately for M02. |
| 8 | F | Record and monitor a mix | domains/audio | L01–L04, X03 for hardware | Route a new take through effects and stems. Mute one track and check the result. Separate offline renders from live device dropout evidence. |
| 9 | F | Edit and deliver the short film | domains/media | W05, revised shot and mix | Scrub and monitor a real timeline, replace a shot, export and decode. Detect a shifted audio cue or lost frame and report stalls. |
| 9 | D | Build a manufacturable assembly | domains/cad | C01–C04, H04 | Edit a dimension, regenerate mates, drawings, analysis and simulation. Refuse stale geometry. External review and physical inspection stay with X04. |
| 10 | D | Route a real board | domains/eda | E01, E02 | Edit more than the fixed two-net example, check connectivity and reopen layer exports independently. Catch a broken net before X05. |
| 10 | G | Develop Broadsword inside Studio | domains/dev | DVE01–DVE04 | Navigate, rename, debug, test and inspect a real project change. Reopen at the edit. Reject a conflicting or stale rename. |
| 11 | D | Bring surveyed terrain into play | domains/geo | Y01, G03 before Y02 | Verify coordinate system, axes, height and scale. Show a surveyed landmark on the map and in the game. Reject a swapped axis. |
| 11 | G | Build a level through the public API | core/agent-api | API01–API03, pair 3 export | Use an unseen brief, edit and save via public operations, then finish the resulting game. Reject ambiguous or unauthorized changes without writes. |
| 12 | E | Complete Studio integration | host/desktop-studio | Reviewed domain handoffs | Land adapters one at a time. Exercise cross-mode undo, reopen, cancellation and changed inputs. Keep missing modes explicit until H05 closes. |
| 12 | H | Rehearse installation and review | scripts/verify_swarm.py | N01 for V03 and N02 | Reconcile local and CI coverage, dependencies, notices and provenance. Prove a missing lane and a wrong library fail. Preserve exceptions for V04. |

**Graphics follow-through.** After the matched CPU run, assign A a hardware experiment alongside one disjoint task. Reserve a later seat for host integration. Reuse the existing [render domain](../projects/forge/domains/render) through the host or a shared platform interface. Keep the game domain independent of sibling domains. Feed the same scene, edited material and animation to the real-time GPU path. Measure both paths on the same hardware at the same resolution. Add geometry, richer materials, shadows and vegetation in separately reversible steps. Compare the packaged game as well as Studio. A path-tracer result cannot certify the game renderer.

**How the smaller tasks fit.** Work feeding H05 can land incrementally. Work inside each blocked package addresses its recorded failure. These proposals leave the original [prerequisites](DELIVERY_PLAN.md#assignment-details) in force. A verified package can still have a narrow scope. For example, the local planner demonstrated a constrained grammar. Track broader language support separately. Repeat Z03 solver comparisons on matched work before changing defaults. Keep conventional solvers where they win.

## What unblocks the most work

These are the **nine blocked packages** from Board 38. Start input checks as soon as a seat is free. Count only direct releases here. For example, N01 affects seven downstream local packages but immediately releases two.

| Package | Evidence or missing input | Next work |
|---|---|---|
| N01 | All ten native receipts are legacy. Verify trusted original archives or staged backups, extraction recipes and file hashes offline. | N02 isolation and V03 coverage can proceed independently. |
| R02 | Resolve H.264 color errors on reordered and moving panels and compare the lit 3D view. Preserve the failing files and tolerance. | S05 hero texture workflow. |
| R04 | Compare glass, noise and GPU validation against the same scene and sample count. The optional filter increased variance in all 60 groups. | R05 renderer provenance and fallback. |
| F04 | Pin an approved published thermal model, version, units and fields. Repeat the coupling comparison and its fault control. | F07 unified simulation results. |
| Y01 | Obtain licensed real map and elevation data with surveyed points. Verify units and positions in the native path. | Y02 map and terrain delivery. |
| M02 | Use a cleared artist-authored USD character. Check reimport of skeleton, materials, motion, units and hierarchy. | One prerequisite of H06. Original character work can proceed separately. |
| R03 | Match viewer inputs, lighting, exposure and agreed thresholds. Retain the two unmatched failures. | Another H06 prerequisite. |
| B04 | Restore both histories, tags, native inputs and evidence in isolation. The Drive source snapshot predates Engine and omits history. | One prerequisite of V05. |
| O04 | Repeat the interrupted comparison of one and two workers under adequate memory. Reserve both seats during the comparison. Measure accepted work per hour including rework. | One prerequisite of D04. No speed claim yet. |

**Parallel routes to finish.** Under the current dependency graph, R02 → S05 and R04 → R05 join at M04. F04 → F07 and Y01 → Y02 run separately. With those results, M02, R03 and H05 plus the previously verified inputs, run H06 on a common pair of revisions. Check all prerequisites again after integration.

In parallel, take N01 → N02 → N03 → D03 for native isolation, acquisition decisions and an operator handoff. Take N01 → V03 → V04 for test coverage and verification debt. V05 needs V04, B04, H06 and the other verified harness inputs. Rehearse bootstrap, workspace, full Swarm, licensing and release checks locally. D04 combines V05, D03 and O04. Record unresolved external requirements separately.

## Six projects and fifteen acceptance checks

These six projects are proposed demonstrations. Run each local journey from real inputs through save, a fresh process, a deliberate edit, export and independent inspection. Preserve both revisions. For H06 include an artifact and independent reviewer or a precise blocker on each row. Check accessibility, undo, cancellation, damaged inputs and recovery. Evaluate each against its [original criterion](../ROADMAP.md#capability-nodes-71). An absent device or external test stays open. A project can demonstrate several goals without completing all of them.

| Project | Goal | What the reviewer must be able to do |
|---|---|---|
| Game | 4.1 Runtime | Unpack, start, control and finish the authored game offline. Repeat with the same hash on a clean second PC under X06. |
| Game | 4.2 Editor | Start empty, create a level with original art, change it, play, reopen and package the revised version from Studio. |
| Game | 4.11 Geography | Import real terrain, locate a surveyed landmark in play and match scale and projection on the printed map under X07. |
| Game | 5.3 Agent | Build a different playable level from a brief via public operations only. Trace each operation and reject unsupported instructions. |
| Animated short | 4.3 Modeling and animation | Model, texture, rig, key and render an original character. Reopen, change a key and render the revised shot. |
| Animated short | 4.4 Image and texture | Paint a hero asset using layers, bake and export it, then correct a visible defect after reopening. Include the X02 tablet comparison separately. |
| Animated short | 4.6 Media | Deliver a finished cut with compositing, titles and a mixed soundtrack. Decode and check frame timing, color, transitions and audio sync. |
| Animated short | 4.7 Audio | Record and mix a multitrack song, reopen stems and master, and verify monitoring. X03 requires physical loopback under 10 ms, one dropout-free hour, 64 live tracks and a cleared third-party plugin. |
| Animated short | 5.1 Shared assets | Edit in Image and see the live Engine and DCC views update before saving. A frozen Habit package must stay unchanged. Undo and reload. Verify the exported pixels. |
| Animated short | 5.4 Shared shell | Switch Model → Paint → Engine → Edit in one window while preserving selection, document identity and unsaved work. Exercise cancellation. |
| Mechanical assembly | 4.5 CAD | Regenerate a dimensioned assembly, review independent STEP and CAM results, and inspect a printed or milled part under X04. |
| Mechanical assembly | 5.2 Physical properties | Follow one revised CAD part through FEM into a running game. Verify mass, units, material and motion. Reject an old result after a geometry change. |
| Vehicle study | 4.8 Simulation | Pass the full benchmark suite in one app, including structural, flow, thermal, controls and notebook cases. Compare vehicle forces, displacement and energy to independent data under X09. Keep local calibration failures visible. |
| Electronics | 4.10 EDA | Reopen and independently inspect the exported board, then retain fabrication acceptance and a functional test of the matching revision under X05. |
| Self-hosting | 4.9 Development | Make a real Broadsword change inside Broadsword, navigate references, debug, test, inspect the diff and resume the same project. |

**Independent decisions.** X01 covers repository topology and protection. X08 needs an authorized native target. X10 covers redistribution and licensing. X11 covers historical wording. X12 requires a separate publication decision after V05, X01 and X10. The [external register](DELIVERY_PLAN.md#group-x) lists all twelve. Nothing in this schedule authorizes device purchases, off-machine transfers, fabrication, publication, outside services, or changes to protected repositories.
