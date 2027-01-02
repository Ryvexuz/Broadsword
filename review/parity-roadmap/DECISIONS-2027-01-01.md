# Broadsword and Forge council decisions · 2027-01-01

**Final synthesis · Astra 6.3 (xhigh)** · [Roadmap §7](PARITY-ROADMAP.md#decisions) · [Replacement plan](REPLACEMENT-PLAN.md#totals)

## Executive summary

**Qualify join as one integration. Keep every active renderer and both physics comparators. Address the restricted USD fixture and the Windows media toolchain before running the existing workflows again.** The renderer remains first in the product schedule, physics and game second. Legal work, test preparation and disjoint replacements can proceed alongside both.

| Question | Outcome | Council balance |
|---|---|---|
| [I6](#i6) | Isolate the Windows repair now. Review join by subsystem, then land one recoverable merge after proof and permission. Hold destructive changes that fail review, including the [Embree transition](#embree-audit). | Opus and Neon favored one merge. Astra moved from seven landings to a conditional single integration in review. |
| [D28](#d28) | Accept 30 added direct names for their stated uses, the wgpu 30 migration and scoped vendor changes. Preserve development oracles. | Three support productive additions. The manifest diff resolves the count. |
| [D05](#d05) | Start at **$0 incremental paid spend**. Preserve curated checks, shard Windows, qualify native Linux, measure speed on isolated physical hardware. | Common cost goal. Opus wins on hosting, Neon on early sharding. |
| [D06](#d06) and [A1](#a1) | Judge every case against frozen references. Native 1080p High at 60 FPS on RTX 4050 Laptop, separate scalable 740M results, restore retained states through 10,000 edits. | Three agree on per-case evidence. Neon and Astra supply the workload thresholds and history exercise. |
| [Media](#ffmpeg) and [rights](#kitchen) | Shipped SDK is dynamic LGPL FFmpeg 9.1 with BSD Cisco OpenH264 2.6.0. Remove the separate GPL CI fallback. Migrate patent-exposed software paths to approved alternatives. Replace Pixar Kitchen independently. | All three converge after review. Astra's staged Kitchen agreement supersedes two original votes and the manifest label. |
| [Architecture](#architecture) | One GPU scheduler, owned sparse volumes, OIDN and egui for v1, native Win32 plus Linux SDL3, Bodies for modern play, general offline export, dynamic OCCT, split USD and GEOS-free GDAL. | Consensus on direction. Win32, old-save behavior, toolkit retirement and CAD sequencing are resolved below. |

**Reading the record.** Opus means Claude Opus 5.6, Neon means Gemini Neon and Astra means Astra 6.3. The council compared `memo-opus.md`, `memo-neon.md` and `memo-astra.md` with `xrev-opus.md`, `xrev-neon.md` and `xrev-astra.md`, the verified `INVENTORY-RAW.md`, the roadmap and the named source snapshots. “All” records a shared direction. Where reviewers changed their minds, the original position and correction are distinguished. A synthesis detail without an individual endorsement is a council recommendation, never an inferred vote.

**DECIDED** identifies the engineering choice, including explicit decisions to retain, defer or hold. Proof, a default change, runtime retirement, comparator retirement and deletion are separate events. Lazlo retains authority over main, exact removals, new process files or mandatory limits, spend, licensing and release. Numerical proposals below guide comparisons pending that authority. No test result, destructive action, workflow dispatch, expenditure or legal clearance is conferred by this record.

[Integration](#integration) · [Cleanup](#now) · [X1–X10](#x1) · [Product choices](#architecture) · [Licensing](#legal) · [Codecs](#q1) · [D01–D29](#blockers) · [Dependency delta](#delta)

<a id="integration"></a>
## Integration and evidence · I0–I6

M = Forge `origin/main` at `0f25649d`. J = `origin/linux/w39/join` at `5d990b66`. S = `origin/linux/w39/simplify` at `2c935701`. B = Broadsword, surveyed at `16f3274`. Revalidate tips, root pin and loaded SDKs on the actual candidate. Route all work through the [Wave 0 tracks](PARITY-ROADMAP.md#p0).

<a id="i0"></a>
### I0 · Freeze the comparison

- **Final decision** — Pin M, J and S and the B pin separately. Preserve the only copies of scripts, raw logs, fixtures and draft ancestry. Inventory the whole diff including embedded deletions and temporary dependencies. Reserve M as the rollback point.
- **Reasoning** — J is 2,369 commits ahead and zero behind M. S is a separate 19-commit alternative. A branch name cannot reproduce those results.
- **Council positions and recorded dissent** — All favor a recoverable baseline. Opus proposed a rollback tag. Prepare that tag with merge authority.
- **Revisit conditions** — Refresh the diff, affected evidence and rollback plan after any tip or prerequisite change.

<a id="i1"></a>
### I1 · Finish Linux verification

- **Final decision** — Enumerate all 100 members and actual cases. Run the complete locked workspace with native backends, all Desktop groups including library, CAD and Sim, W22 trust and recovery controls, real displays, negative tests and relevant examples. Record skipped or missing work explicitly.
- **Reasoning** — The 5,854 passes cover 28 packages and seven Desktop targets. A separate game-physics run and example exits leave 70 members outside the final run. Early returns can hide absent backends.
- **Council positions and recorded dissent** — All require coverage. Astra's test identity and loaded-backend checks close the gap left by aggregate totals.
- **Revisit conditions** — Any missed ID, early return, changed feature, SDK or display requires another affected run.

<a id="i2"></a>
### I2 · Isolate the Windows failure

- **Final decision** — Test M, M plus `ca641e1c` and the protected J candidate on Windows. Hold the one-channel assertion at `renderer_parity.rs:141` intact. Replay every instanced mode, record adapter and shader hashes, then continue through later failures. Prepare the isolated fix for M if J is delayed.
- **Reasoning** — The reported 1/255 mismatch is real. Matching preimages establish applicability only. The commit carried no Windows run.
- **Council positions and recorded dissent** — Opus preferred J first. Neon and Astra wanted the repair isolated and favored early cherry-pick in review. Isolate now, land separately only with evidence and permission to avoid unnecessary divergence.
- **Revisit conditions** — If the fix fails, identify shader prerequisites or the actual cause. If landed first, recompute ancestry and rerun the combined tree.

<a id="i3"></a>
### I3 · Establish rights and receipts first

- **Final decision** — Contain [Kitchen](#kitchen) before fetch, restore or CI. Reconcile both notices against per-OS manifests, actual binary loads, vendored code, models, public assets, source offers and hashes. Include Windows SDL3, the root Embree difference and exact Rust closures.
- **Reasoning** — The fixture license contradicts both manifests. The Windows and Linux packages have different companion libraries.
- **Council positions and recorded dissent** — All support receipts. Astra's primary-license check and Opus's public-repository finding move this work ahead of dispatch.
- **Revisit conditions** — Repeat for every recipe, SDK, pin, asset or visibility change and any cache exposure.

<a id="i4"></a>
### I4 · Freeze independent references

- **Final decision** — Record permitted inputs, reference versions, settings, seeds, hardware, variance, expected errors and raw outputs before tuning. Require missing-reference and known-bad controls, an independent reviewer and pass, fail or unrun with reason per cell.
- **Reasoning** — A self-comparison, rounded score or silent fallback cannot establish parity.
- **Council positions and recorded dissent** — All favor the Rapier approach. Neon and Astra's domain-specific tests prevail over generic margins.
- **Revisit conditions** — Replace contaminated holdouts and recapture after reference, platform, camera, data or tolerance changes.

<a id="i5"></a>
### I5 · Qualify both systems

- **Final decision** — Keep existing PR and draft coverage. Implement timed disjoint Windows shards and native Linux qualification under [D05](#d05) after I3 containment. Compare discovered and executed IDs, native fingerprints, missing-SDK failures and root pin checks. Separate format-only work after landing and ratchet Clippy down only.
- **Reasoning** — Repeated six-hour cancellations and missing Linux media checks make current results incomplete. Mixing 1,022 files of formatting into a functional diff obscures review.
- **Council positions and recorded dissent** — Opus and Neon favored immediate shards. Astra originally waited for need. The cancellations demonstrate need. Reject Neon's lighter drafts.
- **Revisit conditions** — Retune shards on cost, cache, timeout or coverage drift. Obtain specific approval before workflow, gate or pin changes.

<a id="i6"></a>
### I6 · One qualified integration

- **Final decision** — Review logical slices, qualify J plus corrective commits as one exact tree and use one non-fast-forward merge with Lazlo's written approval. Require I0–I5, [the embedded-removal audit](#embree-audit), D28 and dual-OS evidence. Keep S out. Preserve or hold any unapproved destructive portion and retest the resulting tree.
- **Reasoning** — Landing seven intermediate states would create new combinations across 4,150 files. A merge commit provides one revert boundary. A green subset cannot discharge the risks of embedded removals.
- **Council positions and recorded dissent** — Opus and Neon chose whole join. Astra initially chose seven landings and accepted one qualified merge in review. Adopt Astra's independent Windows diagnosis and adapter-by-adapter proof.
- **Revisit conditions** — Reopen for a failed mandatory case, a changed parent or an inseparable unapproved loss. Use the proven I2 repair alone if necessary.

<a id="embree-audit"></a>
### I6 audit · `3ea413e6` and other embedded losses

**Final decision.** Choose `TreeAccel` as the destination. Hold the destructive portion until FT2 passes or Lazlo accepts a specific measured exception, with the compatibility and coverage work below complete. X4 remains separate.

**Reasoning.** Across six scenes the reported combined tree-and-rays advantage was 1.08–2.37×. Careful construction alone was 1.5–3.1× slower, exceeding the proposed 2× ceiling. Thirty-nine files changed. This is an API, verification and deployment change as well as a performance decision.

**Council positions and recorded dissent.** Opus would accept the construction regression for the end-to-end win. Neon accepted the switch subject to compatibility work. Astra required FT2 or a named exception. Adopt Astra's condition because rebuild-heavy jobs can lose even when long traces win.

**Revisit conditions.** Repeat six scenes at 1/4/64 spp and 1/6 threads, refit, image spread, memory, build-only and combined times on both OSes and another CPU. Target combined time ≤ Embree in every cell, careful build ≤2× and quick build ≤1.2× where applicable. Report each exception with scene, CPU, delta and consequence. Never relabel it a pass.

| Audit surface | Required disposition before a destructive landing |
|---|---|
| Runtime and public interfaces | Account for `domains/render/path-tracer/src/embree_rt.rs`, loader, `foundation::native`, `forge.toml`, manifest, workflows, native suites, Studio, agent declarations, diagnostics and examples. Migrate `--cpu-rt auto` and `bvh` scripts explicitly to the tree with a deprecation message. Reject an unavailable explicit `embree` request with migration guidance. Test old invocations and capability clients. |
| Independent evidence | Retain `tests/film/embree.rs` and external `FORGE_FILM_EMBREE`. Map malformed copies, materials, rays and instancing already covered by `tracing_input.rs`. Close allocation, loader absence and CLI gaps. Replace the obsolete three-case `embree_adversarial` expectation in B `scripts/verify_swarm.py:256` and `scripts/test_verify_swarm.py:113` with verified equivalent controls. A missing suite must fail. |
| Runtime physics | Audit `5ecf87b4` (Parry mesh queries), `8c4e7557` (Bodies), `25b1c491` (crash solver and debris) and `20523297` (game adapter) separately. Compare M behavior against actual J Bodies, crash, saved replays, gameplay and picking. Test `project_point(_solid)` inside, outside and on oriented boundaries against Parry for both flags. Opus found no live true caller. Astra's compatibility concern still warrants testing. Preserve affected adapters if behavior remains unproved. X7 covers later dev removal. |
| Other changes and rollback | Add missing `DELETED.md` entries for Embree, the physics transitions and `070da8ed` (rerecast). Check intermediate `egui_extras`, navigation, notices and all other diff removals. Record M and the old B pin, rehearse revert of the merge and pin, verify the exact merged tree, then reconcile drafts #259–264 by ancestry and review. No automatic closing, branch deletion or pin advance. |

<a id="now"></a>
## 7.1 · What can change now

| Earliest action | Scope | Protection |
|---|---|---|
| Now, documentation | Correct stale Gyan/libx264 text in media dependencies, replay comments, crash README and IDEAS. Correct Kitchen labels, SDL3 omissions and counts in both notices. | Preserve historical measurements with the actual build label. Keep license texts, method credits and provenance. |
| Now, rights containment | Stop automatic Kitchen acquisition, use and shared cache restore/save. Inventory prior caches and exposure. Arrange authorized removal of restricted copies and independently author replacements. | Quarantine the affected runs until equivalent assertions execute. Missing input is never a pass. |
| Now, disposable outputs only | Reclaim verified inactive, reproducible scratch, interpreter caches and build outputs after preserving unique evidence and confirming owners and paths. | No source, history, real assets, SDK copies or live targets. Keep the 20 GB floor. |
| One coupled CI change | Stage and validate both crash probes, then remove both GPL Chocolatey installs in the same change. Keep zstd. | See [FFmpeg](#ffmpeg). No broken test interval. |
| Candidates after verification | Seven manifest edges only. `libm` in crash-sim-io, `pollster` in sculpt and render, `foundation` in mind-screen, sound-screen and studio-render, `mediaio` in Studio. | Opus found seven by search, Astra initially three. Check both OSes, features, targets, macros, examples and tests before any edit. Keep `log` validation, physical-core `num_cpus` and live `pollster` uses. |

**Every X item below remains gated where it carries a job.** Supply exact files, public contracts, migration, proof, dissent, rollback, license impact and individual approval. Preserve history and list approved removals in the eventual commit. The [roadmap path inventories](PARITY-ROADMAP.md#deletions) are part of these decisions.

<a id="x1"></a>
### X1 · Keep `domains/render/render`

- **Final decision** — Retain the entire conformance crate. Only consider retirement in 1e after R8 ports 252 test items, 15 PPMs, nine examples, `capture_swatch`, `tests/blend.rs`, both blend contracts, public APIs, file clients and credits. Move `gltf` last. Keep other `image` users.
- **Reasoning** — Cargo misses `include_bytes!`, OBJ clients and independent goldens. Removal would destroy the comparison.
- **Council positions and recorded dissent** — All oppose immediate deletion. Neon favors eventual retirement. Astra's D23 retention applies until the evidence moves.
- **Revisit conditions** — Require R12, RT1–4, MP1, negative controls, D23 revision and Lazlo's explicit written X1 approval.

<a id="x2"></a>
### X2 · Preserve both GPU witnesses

- **Final decision** — Move production callers to `platform/gpu`. Retire D (`visbuffer.rs` and shaders) and C (`AdaptiveVisRenderer`, shaders, benchmarks and tests) separately. Port D's independent checks before C leaves, or retire D first. Keep W19-A and the five CPU helpers.
- **Reasoning** — Desktop still uses D. C supplies separate evidence and geometry utilities.
- **Council positions and recorded dissent** — All retain both now. A compatibility facade wins over forced removal if API cost remains high.
- **Revisit conditions** — R7/R8/R12 must prove every viewport, material edit, pick and fallback. Inventory `bounding_sphere`, `hilbert_curve`, `lod_select`, `meshlet_cone` and `oct_normal` as retained.

<a id="x3"></a>
### X3 · Keep CPU and preview routes

- **Final decision** — Preserve game `play/raster.rs`, legacy `play.rs`, software previews and agent four-view separately. Migrate each only when the same job works on its supported machines.
- **Reasoning** — Smoke, manifests, recovery and deterministic screenshots can run without physical graphics.
- **Council positions and recorded dissent** — Opus favored requiring a software adapter or refusing play. Neon and Astra preserve demonstrated CPU jobs. Refuse only unsupported interactive modes.
- **Revisit conditions** — R12 and D14 plus no-GPU tests, visual checks, launch, missing-device recovery and individual consumer migration.

<a id="x4"></a>
### X4 · Defer Broadsword Embree cleanup

- **Final decision** — Keep the root manifest, `native_embree_dir`, `native/build/build-embree.sh`, SDK and receipts. Later retire unused plumbing item by item. Retain the external comparator, oneTBB consumers and credits.
- **Reasoning** — J's runtime change leaves root verification and FT2 dependent on independent access.
- **Council positions and recorded dissent** — Opus originally tied cleanup to the pin. Neon and Astra required FT2. Opus corrected this in review.
- **Revisit conditions** — After I6, R12, FT2 or its written exception, equivalent swarm tests, independent SDK provisioning, B pin verification and separate removal approval.

<a id="x5"></a>
### X5 · Keep OIDN first

- **Final decision** — Retain OIDN, `clean_net`, filter fallback, `denoise.rs` loader and weights. Consider a default change after DN. Only later retire loader, weights and package individually.
- **Reasoning** — The existing nine scenes influenced selection. New evidence must cover latency, memory and failure recovery too.
- **Council positions and recorded dissent** — All keep OIDN. Reject Opus's original 5% per-scene allowance in favor of Neon and Astra's held-out test.
- **Revisit conditions** — DN and R12, blind weak scenes, old-session migration, missing-library and CPU/GPU proof. Check shared runtimes before package removal.

<a id="x6"></a>
### X6 · Qualify simplify independently

- **Final decision** — Keep J's `meshopt` runtime. Rebase S after I6, resolve the four listed conflicts under one integrator and test `coarser.rs`, `pieces.rs`, `meshopt_bench.rs` and `By`. Preserve compressed glTF decode and MIT credit. Keep the dev comparator after a runtime switch.
- **Reasoning** — Wood and Bistro distance errors rose about 4% and 12%. House and fir jump, boulder pieces rose 3.5% and some calls cost 2–4×.
- **Council positions and recorded dissent** — Opus put the built switch first. Neon and Astra put proof first. Prepare integration now and delay the default.
- **Revisit conditions** — R10/R12 equal-triangle silhouette, distance, approach, memory, 1T/parallel timing and determinism, repeat the 289 renderer and 620 game results. Document exceptions. Dev retirement needs a later request.

<a id="x7"></a>
### X7 · Keep Rapier and Parry dev-dependencies

- **Final decision** — Retain `rapier3d` in rigid-body and `parry3d` in mesh-kernel, with examples, tests, workspace and lock entries. Preserve reproducible external benchmarks before either removal. Audit each separately.
- **Reasoning** — Rapier tests Bodies. Parry tests spatial behavior and can remain transitively through Rapier. A runtime switch alone resolves neither.
- **Council positions and recorded dissent** — All reject immediate removal. Astra's adapter checks supplement the shared B5 gate.
- **Revisit conditions** — B5 and PH1–4 on both OSes, actual Bodies and crash/game/mesh proof, externalized comparisons, then explicit Lazlo approval for each. Recheck normal, dev, all-target and inverse trees and rerun affected cases.

<a id="x8"></a>
### X8 · Retain game, shell and debugger contracts

- **Final decision** — Keep BSLEVEL 1, Habit/campaign, `KinematicFallback`, v1 export and manifest, Desktop preview, fixed events, `win32.rs`, `win32_ui.rs`, editor-shell, `ui_compositor.rs` and displaced panels. Preserve synthetic and LL targets and semantic indexing.
- **Reasoning** — `LlBytecodeTarget` still serves public API, examples, breakpoints and multi-target DAP tests. `Lang::Ll` has active lexing and tests.
- **Council positions and recorded dissent** — Opus and Neon proposed deleting the LL target. Astra's concrete consumers prevail. Leave the LL repository untouched.
- **Revisit conditions** — G9 for replay and package migration, U6 per panel for dialogs, plugins, automation, undo and recovery, T3 for real attach, stepping and equivalent tests. Vote on each loss separately.

<a id="x9"></a>
### X9 · Migrate media before retirement

- **Final decision** — Follow [Q5](#q5) for legacy codecs, CLI and SDKs. Unify WAV, decode, resampling, DSP and mixer paths individually. Keep the CPU compositor oracle and old-session import.
- **Reasoning** — Codec availability, clock semantics, channel order and error paths differ across hosts.
- **Council positions and recorded dissent** — All seek eventual removal. Neon withdrew standalone CI/tool deletions. Astra's caller inventory governs.
- **Revisit conditions** — V1/V3/V6/M4 by job, independent playback, channel, grade, cancel, old project and scripted-output proof. Each removal needs its own disposition.

<a id="x10"></a>
### X10 · Limit cleanup to proven waste

- **Final decision** — Gate private readers, bridges, duplicate text/vector/scene readers, faceted B-rep, fallbacks and superseded tests on equivalent replacements. Apply the cleanup inventory below to non-code candidates.
- **Reasoning** — Apparent duplicates include live SDKs, aliases and historical evidence.
- **Council positions and recorded dissent** — Opus and Neon proposed broader immediate cleanup. Astra's file-by-file evidence prevails. All protect archives.
- **Revisit conditions** — D24–26 or relevant parity proof, caller and recovery checks, Windows verification and explicit disposition of each uncertain item.

### X10 inventory boundaries

- Check W22-train, W31-frames, W34-script/gizmo/ui and W36-sights/minds/scripts for reproducible outputs. Preserve W39-join, W39-simplify, lead scripts, W33 environment, Khronos scripts, logs and any unique temporaries. Remove `cargo-slot.sh` only after checking historical scripts, `stale.py` and current callers. The W34 warp and W36 pipe probe refs were reported gone. Verify before closing those entries.
- Keep both the Windows `opencolorio-2.6.0` SDK and Linux link, the `fontconfig-2.17.1` and `yaml-cpp-0.8.0` license archives, `capture.ps1` and the `tools/vkval` 1.4.341.0 receipt. Verify its seven hashes. Check every other executable, PowerShell script, obsolete path, DLL copy or dead document for Windows use, evidence and provenance first.
- Preserve `projects/{render,foundation,crash-sim}` under ADR 0005 and separate archive authority. LL, TEMPER, LARE, LGRM, WARTHOG and LAZARUS stay read-only.

<a id="architecture"></a>
## 7.2 · Architecture and product choices

[I0–I6](#integration) settle the landing, SDK, CI and formatting choices. The following decisions govern the product on that baseline.

<a id="f0"></a>
<a id="b0"></a>
<a id="r0"></a>
### R0/F0/B0 · Freeze references and machines

- **Final decision** — Use the [measurement matrix](#measure) for the offline Linux x86-64 and Windows 11 x64 pilot. Freeze exact licensed builds, assets and permitted private capture uses before measuring. No publication of Unreal pictures without separate rights.
- **Reasoning** — Version drift, different assets or a substitute backend confound visual and performance comparisons.
- **Council positions and recorded dissent** — All chose the 4050 and independent references. Opus preferred three blind reviewers and reporting only on 740M. Use at least two, aim for three, and qualify the separate scalable profile favored by Neon and Astra.
- **Revisit conditions** — Recapture for a changed build, OS, driver, CPU, profile, rights or contaminated input. Missing references keep the claim open.

<a id="a1"></a>
### A1 · Recoverable history

- **Final decision** — Use configurable memory-budgeted undo in `core/foundation/src/undo.rs` with named snapshots, branches and deterministic eviction. Restore every retained state across 10,000 mixed edits under pressure. Preserve active state, originals and committed revisions on failures.
- **Reasoning** — Large images, meshes and sessions make a fixed action count misleading. Silent eviction of saved work is unacceptable.
- **Council positions and recorded dissent** — Neon and Astra specify the stress test. Opus supports recoverability without a numeric history requirement.
- **Revisit conditions** — Revisit budgeting after L1 failure injection, D07 large-project results or a lost state. Ask before imposing new caps.

<a id="g1"></a>
<a id="r9"></a>
### R9/G1 · One device scheduler

- **Final decision** — R9 owns render pass and shader contracts. G1 schedules render, compute, image, simulation and UI through `platform/gpu` with explicit reads, writes, barriers, transient reuse, timings and device recovery. Share camera, object and deformation motion vectors.
- **Reasoning** — A single owner can order hazards and measure peak memory. Temporal reconstruction, motion blur and compositing need consistent vectors.
- **Council positions and recorded dissent** — All favor one scheduler. Adopt Neon and Astra's 25% peak-memory reduction as an experiment.
- **Revisit conditions** — Compare pixels, waits, device loss and peak usage against unaliased execution. Reopen on synchronization or tail regressions.

<a id="f2"></a>
### F2 · Film, volumes and fallback

- **Final decision** — Build a shared lower-layer sparse grid for smoke, rigging and offline homogeneous and heterogeneous volumes. Defer OpenVDB/NanoVDB. Keep compute traversal and CPU film. Enable ray queries only on proven hardware. Include transmittance, guiding, shutter motion, displacement, light linking, AOVs, Cryptomatte, EXR and checkpoint/resume.
- **Reasoning** — The lower layer avoids domain cycles. Hardware-only traversal would strand supported workflows.
- **Council positions and recorded dissent** — All support owned grids and compute fallback. Astra's explicit CPU preservation and broader film test scope govern.
- **Revisit conditions** — FT1–3 and S4 must show equal-time quality, resume fidelity and memory. Consider a file adapter only for demonstrated demand under D28.

<a id="dn"></a>
### DN · Use OIDN as the shipping reference

- **Final decision** — Keep OIDN 2.5.1 first. Qualify `clean_net` separately against the better Intel score for both FLIP and brightness on every unseen scene at 1/4/16/64 spp. Include CPU, GPU and filter fallback. Blind-test hall, dark room, hair and glass.
- **Reasoning** — The original nine scenes informed selection. At 4 spp the reported FLIP was 0.077 vs 0.076 and brightness error 0.072 vs 0.066. Speed cannot erase quality loss.
- **Council positions and recorded dissent** — Opus first favored means plus 5% slack, later only measured noise. Neon and Astra's per-scene comparison wins. Record independent noise upfront.
- **Revisit conditions** — Consider default switch on fresh holdouts, no systematic preference against it, matched latency and memory. Apply X5 separately.

<a id="u1"></a>
### U1 · Native windows and device boundaries

- **Final decision** — Keep SDL3 on Linux and Win32 window/input on Windows. Qualify Windows SDL3 for audio and controllers. Use D29's additive event adapter, retain `rfd` and the browser through v1.
- **Reasoning** — Replacing functioning Win32 code risks pen, IME, high DPI, UI Automation, focus, clipboard, modal and file-drop behavior.
- **Council positions and recorded dissent** — Neon initially favored unified SDL3 windowing, then backed Opus and Astra's native split. Opus and Neon favor eventual direct dialogs. Keep them behind the existing boundary pending evidence.
- **Revisit conditions** — U1/U6 physical and assistive-device parity, plus a measurable portability or dependency gain. X8 still applies.

<a id="u2"></a>
### U2 · Keep egui through v1

- **Final decision** — Use `egui`, `egui-wgpu` and `egui_tiles` behind Studio controls. Own command state, docking persistence and precise curve and text work in `platform/vector2d` and `platform/text`. Plan a P3 toolkit successor only after measuring the need.
- **Reasoning** — Fourteen screens, roughly 21k lines, 211 tests, working AccessKit, one-frame menus and 0.14–0.90 ms medians make a rewrite a poor v1 trade.
- **Council positions and recorded dissent** — Opus and Neon plan P3 replacement. Astra opposed a mandatory rewrite. Set an ownership goal with a measured go/no-go before implementation.
- **Revisit conditions** — U3–U6, 34 goldens, saved layouts, 211 tests, screen readers, bidi, IME, DPI and precision parity. Retire duplicate stacks only after migrating their last caller.

<a id="b4"></a>
### B4 · Physics and vehicles

- **Final decision** — Use Bodies for modern rigid bodies and v2 via `game-physics`. Preserve the f64 `BuiltinPgs` oracle, v1 kinematic default and opt-in engine. Keep ten joint families, motors, CCD, ragdolls, stepping, terrain, water and destruction. Compare ray and swept wheels including slopes, braking, traction and trailers.
- **Reasoning** — The v1 default affects saves and replay. Shipping two wheel models indefinitely requires distinct demonstrated jobs.
- **Council positions and recorded dissent** — Opus wanted Bodies as v1 default. Neon narrowed kinematics to legacy and smoke and favored both wheel modes. Adopt Astra's compatibility and Opus's measured selection per job.
- **Revisit conditions** — B5, Jolt path and timing, G9 and saved continuation must pass before switching any older default. X7 and X8 remain independent.

<a id="g3"></a>
<a id="g4"></a>
<a id="g2"></a>
### G2–G4 · Own navigation and game authoring

- **Final decision** — G2 keeps in-house navigation with Recast as external comparison. G3 keeps Luau, `mlua` and matched checker under owned limits, reload, debugger and trust. G4 owns graphs, motion matching, rig transfer and deformation while ACL/RTM compare clips.
- **Reasoning** — Current scripts and assets depend on these contracts. Navigation needs crowd evidence and animation needs measured error.
- **Council positions and recorded dissent** — Shared direction. Astra's explicit game cases fill in the scope. Opus advances ACL replacement, Neon retains it through v1. Start research in RW2.
- **Revisit conditions** — G2 targets ≥98% coverage, zero deadlock in 13,000 doorway trials and ≤0.6× Recast build time. Recheck deterministic scripts, stepping, clip size and ≤0.1 mm error.

<a id="g5"></a>
### G5 · Direct networking

- **Final decision** — Support opt-in LAN discovery, direct LAN/WAN, listen and authoritative dedicated servers, owned prediction and reconciliation over maintained QUIC/TLS. Defer hosted relay, matchmaking, voice and automatic migration. Offline play never contacts a provider.
- **Reasoning** — Service operation, moderation and privacy exceed the current pilot. Direct play tests actual simulation behavior.
- **Council positions and recorded dissent** — All favor direct play. Combine Astra's load case and Opus's caution on advertised player counts.
- **Revisit conditions** — Measure 64 players at 30 Hz, step under 8 ms and average car error ≤10 cm under impairment. Require reconnect, late join, despawn and privacy proof. Reopen services with an owner and funding.

<a id="g7"></a>
<a id="g8"></a>
<a id="g9"></a>
<a id="g6"></a>
### G6–G9 · A playable general export

- **Final decision** — G6 stages only the authored dependency closure with offline launcher and saves. G7 covers remapping, keyboard, mouse, hot-plug gamepad, CJK and language selection. G8 covers 128 voices, streaming, HRTF, buses, loops and 5.1/7.1. G9 plays Foundry and Key & Door from clean installs. Keep Habit, campaign and smoke separate.
- **Reasoning** — A manifest exit cannot demonstrate playable behavior. CPU validation, previews, simulation, servers and supported captures must survive absent GPUs.
- **Council positions and recorded dissent** — All favor general export. Retain Astra's CPU jobs. Use Opus's actionable refusal for interactive modes without a qualified hardware or software adapter.
- **Revisit conditions** — Require both OSes without developer SDKs, real audio, restart, controller, cross-OS play, saves, reconnect and a package privacy audit. See D14.

<a id="k2"></a>
<a id="k1"></a>
### K1/K2 · Mesh and exchange

- **Final decision** — Own topology, booleans, subdivision, UVs, remesh and attributes. Keep robust predicates and `ufbx`. Own glTF/OBJ with explicit feature reporting. Preserve encountered MaterialX data and add only proven mappings. Defer new MaterialX runtime, Draco and Alembic. Refuse unsupported encodings visibly.
- **Reasoning** — Dropping transforms, skins, materials or units silently corrupts projects.
- **Council positions and recorded dissent** — Opus wanted a MaterialX subset early. Neon deferred it. Astra's preservation-first choice retains information without widening the runtime.
- **Revisit conditions** — Independent round trips including FBX, animation, morph, clearcoat and glass, exact geometry checks, rights and D28 before expanding.

<a id="k3"></a>
### K3 · Split USD by capability

- **Final decision** — Rust handles its demonstrated subset. Retain optional native OpenUSD for advanced composition, references, live layers, instances and variants. Replace Rust readers incrementally at P2, consider native retirement at P3. Require independently authored fixtures.
- **Reasoning** — Flattening can hide lost bindings or authored structure. The existing Kitchen fixture has restrictive terms.
- **Council positions and recorded dissent** — Opus preferred an optional native judge. Neon wanted early native removal. Astra's advanced provider preserves fidelity while the subset grows.
- **Revisit conditions** — Compare authored and composed results, `usdchecker`, `usdcat`, native absence, errors and scale on cleared originals. Reopen per feature.

<a id="k5"></a>
<a id="k6"></a>
<a id="k4"></a>
### K4–K6 · Rigging, clean-room tools and live link

- **Final decision** — K4 owns procedural graphs, attributes, rigs, weights and IK. K5 retains `eval`, `inspect`, `tx`, `export` and `asset_gen`. Gate glTF export, bevel, shell, sweep, loft and thread independently. Exclude all Sculta code, grammar, documentation, fixtures and assets. K6 uses stable selectors, units, reversible transforms and atomic revisions.
- **Reasoning** — Traceable inputs and stable revisions preserve independent authorship and allow undo across products.
- **Council positions and recorded dissent** — All support clean-room work. Astra specifies the optional operations and feature-level proof.
- **Revisit conditions** — Recheck the 240 reported K5 tests, deformation, Blender-to-view under one second and CAD/FEM/game failure recovery before extending.

<a id="c1"></a>
### C1 · Exact solids versus preview

- **Final decision** — Keep unmodified dynamic OCCT for exact B-rep, healing and STEP/IGES. Label the faceted fallback approximate and refuse exact exports from it. Begin bounded pure-Rust analytic research behind the existing bridge at P2. Schedule full substitution at P3.
- **Reasoning** — A valid display mesh says little about robust topology and exchange. Kernel replacement is a multi-year risk.
- **Council positions and recorded dissent** — Opus and Astra favored a P2 start. Neon and later Opus put full replacement at P3. Separate research from production retirement.
- **Revisit conditions** — Prove topology, tolerances, booleans, fillets, mass and exchange on independent models for each operation. Test missing-library behavior.

<a id="c3"></a>
<a id="c4"></a>
<a id="c2"></a>
### C2–C4 · Sketch, feature history and drawings

- **Final decision** — Own sketch constraints, redundancy diagnosis, stable topology IDs, suppression, rebuilds and analytic hidden lines. Use OCCT HLR as reference or proven difficult-case fallback. Target DXF R2018 and PDF. Defer DWG pending rights and working interoperability.
- **Reasoning** — Existing analytic HLR gives a starting point. A bridge or imported file alone does not confer complete drawing support.
- **Council positions and recorded dissent** — Neon favored production OCCT HLR. Opus favored analytic only. Astra's analytic-first split limits bridge growth and allows verified exceptions.
- **Revisit conditions** — Check 15 constraint types, 300 constraints under 5 ms, 60 Hz interaction, 100-feature leaf rebuild under 50 ms and hidden-edge goldens. DWG needs lawful SDK or implementation and independent files.

<a id="z2"></a>
### Z2 · Remove GEOS dependence

- **Final decision** — Keep PROJ/GDAL. Start Linux and Windows `GDAL_USE_GEOS=OFF` builds now. Put tested planar overlay and offsets below GIS, CAM and EDA. Test actual driver, transform and topology behavior before retiring linked builds.
- **Reasoning** — No direct Forge GEOS call was found, but Linux GDAL needs `libgeos_c.so.1` and Windows has a separate package. A manifest edit cannot change those loads.
- **Council positions and recorded dissent** — Opus and Neon wanted early removal. Astra required equivalence. Start early and gate retirement on the affected jobs. Prefer a shared core over Neon's GIS-local start.
- **Revisit conditions** — Inspect both dependency closures. Exercise holes, slivers, degeneracies, sidecars, grids and reversible CRS. Delay a needed operation if the independent comparison fails.

<a id="h6"></a>
<a id="t3"></a>
### T3/H6 · Host debugger and professional scope

- **Final decision** — Detect and validate host `lldb-dap` with local consent. Use a pinned development SDK for controlled tests only. Exclude its 10,592 files from ordinary bundles. Keep full ArcGIS Pro and RustRover targets.
- **Reasoning** — A bundled debugger increases size, trust and provisioning obligations. Pilot scope does not reduce the mandate.
- **Council positions and recorded dissent** — Opus wanted host-only. Neon suggested a downloader. Astra's explicit development option preserves reproducibility without an automatic download.
- **Revisit conditions** — Reopen after real attach, breakpoint, cancellation, missing-tool and relocation evidence, or if Lazlo changes target scope.

<a id="n2"></a>
<a id="e2"></a>
<a id="c5"></a>
<a id="s3"></a>
### S3/N2/E2/C5 · Research and authority

- **Final decision** — Prioritize original crash structures and licensed blind measurements, conforming FEM studies, verified board data and owned CAM paths. Keep the 256 CFD grid and 8,192 multiphysics element caps. Separate tutorial completion, numerical agreement, calibrated prediction and production authority.
- **Reasoning** — Capacity alone cannot prove convergence. Independent physical validation and qualified review are missing for broader claims.
- **Council positions and recorded dissent** — All reject unsupported safety or manufacturing claims. Adopt Neon's evidence distinctions. Opus and Astra reject lifting caps from available memory alone.
- **Revisit conditions** — S3 requires unseen pulse, intrusion, energy and deformation data. N2 needs mesh convergence and independent results. E2 requires verified parts, DRC, Gerber inspection and a working board. C5 requires stock, collision, post and supervised coupon proof. Increase scale only after convergence, memory, cancellation and failure tests.

<a id="measure"></a>
### Measurement matrix for R0, F0, B0 and D06

The [renderer protocol](PARITY-ROADMAP.md#renderer-proof) and [physics protocol](PARITY-ROADMAP.md#physics-proof) specify the cases. Record exact licensed installations, hashes and actual OS/driver versions. The following are reference selections and candidate thresholds. Hardware availability and passes remain to be demonstrated.

| Workload | Evidence used to decide |
|---|---|
| Machines | Ryzen 7 7445HS with RTX 4050 Laptop and Radeon 740M. Ubuntu 26.04 LTS x86-64, X11 and Wayland with Vulkan. Windows 11 x64, Win32, DX12 and Vulkan. Repeat CPU comparisons on a physical i7-12700-class second host at 1T and 6T. Include GPU-less failure and recovery. |
| RT1/2 | Khronos generator `21b24a12`, assets `6927e3f7`. Against Cycles truth, require error ≤ unrounded median of Filament, three.js, Babylon.js, model-viewer and glTF Sample Viewer on 37/37 suitable cases in each of ambient and bounced modes. Independent truth for the other seven. Account for all 173 scenarios. |
| RT3/4 | Compare licensed Unreal Engine 5.6 with matched inputs. Randomized, blinded, controlled pairs must tie or win a majority with no unresolved systematic losses. Run Bistro day/night, Wood under firs, Foundry and Night Watch at least three times after warm-up. Native 1920×1080 High on 4050, sustained ≥60 FPS, p95 ≤16.7 ms and p99 ≤20 ms per workload. Report cold and streaming hitches. 740M targets 60 reconstructed at 1080p output and reports 30 native separately, each with internal size. |
| MP1 and film | Real `gpu::scene` captures against converged swatches, relative linear RMSE ≤0.05. Enforce all 25 captures. Use Blender 4.5 LTS Cycles at equal wall time for per-scene linear and perceptual error within measured reference variation, Arnold 7.4 for features, [Embree 4.5.0](#embree-audit) and [OIDN 2.5.1](#dn) for separate proofs. |
| PH1/2 | Same-engine exact replay, events and continuation with 1/2/4/6 workers across both OSes. Test actual Bodies as well as the oracle. Pyramid overlap ≤1 mm, drift ≤6.5 mm in 10 s, ragdoll gap ≤30 mm, all 704 limbs asleep within 6 s, hulls ≤15 mm. Resolve residual, transient contact and sticking defects. No persistent tunnelling, NaN or explosion. |
| PH3/4 | Require 240 complete benchmark rows per OS per prescribed configuration. No slower than Rapier 0.36.1 on common jobs. At 6T target rain mean and ragdoll p99 ≤1.10× Box3D `804557eb` and RSS ≤1.5×. Match Jolt 5.7.0 `cf16769b` on vehicles. Compare Parry 0.31.1 and brute force on witnesses, ties, degeneracies, extremes, build time, memory and p99. |
| Pilot journeys | Target UI CPU median ≤2 ms, UI frame ≤8.3 ms and one-frame menus. Exercise keyboard, DPI, Orca, Windows screen readers, English, German, Arabic/RTL and CJK. Independently decode ten minutes of 4K with no repeated or lost frames and sync within one frame. At 128 audio samples target physical round trip under 10 ms and zero dropouts for one hour. Verify [A1](#a1), cancellation and original recovery under failure. |
| Other products | Freeze builds at first permitted capture. Use Qt 6 and Resolve for UI, Photoshop/Krita, Nuke, After Effects and REAPER for creative work, Blender, SolidWorks/FreeCAD and OpenUSD 26.08 for exchange, NAFEMS, CalculiX, Ansys, COMSOL, MATLAB/Simulink, Octave and OpenFOAM for science, Altium/KiCad, ArcGIS Pro/QGIS and RustRover/VS Code for other workflows. |

<a id="legal"></a>
## 7.3 · Licensing, distribution and codecs

These are engineering dispositions. Qualified review of the exact use, jurisdiction and artifact remains necessary before distribution. A hold is a decision to withhold that scope.

<a id="outbound"></a>
### Outbound · First-party terms · D02/R1

- **Final decision** — Keep `LICENSE.PENDING_USER_AUTH.md`. Lazlo alone chooses written outbound terms, audience, territories and business model. Hold metadata, EULA, signing and distribution individually.
- **Reasoning** — Inbound permissions do not select the project's license. Product terms must accommodate library rights.
- **Council positions and recorded dissent** — All defer to Lazlo. No license selection or assumed commercial authorization.
- **Revisit conditions** — Written scope and terms, counsel review and separate authority for each artifact and release.

<a id="receipts"></a>
### Receipts · Per-OS inventory · I3/D03

- **Final decision** — Reconcile B's two members and J's 100, both notices, staging and actual loads by SHA. Separate linked, static, vendored, tool-process, OS-provided, test-only and redistributed files. Check Windows conda/BtbN, Linux recipes, Vulkan validation, loader paths and `native/build/test-relocation.sh`.
- **Reasoning** — Source and assets were reported public. Distribution risk already exists. Optional tools can enter caches even when absent from a product.
- **Council positions and recorded dissent** — All demand inventory. Adopt Opus's immediate public-asset audit and Astra's receipt-level checks. No blanket package approval.
- **Revisit conditions** — Rebuild on OS, feature, recipe, provenance or distribution change. Block uncertain artifacts or provide a reviewed external route.

<a id="lgpl-libraries"></a>
<a id="lgpl"></a>
### LGPL · Libraries and user substitution

- **Final decision** — Never link GPL code. Use LGPL libraries only unmodified and dynamically linked. Match source, build recipes and SHA receipts to binaries. Provide license texts, prominent notices, corresponding source access and applicable modification, relinking, debugging and installation rights. Test actual user substitution separately from relocation.
- **Reasoning** — A source mirror or successful relocation alone cannot demonstrate compliance with [LGPL 2.1](https://spdx.org/licenses/LGPL-2.1-only.html) or [LGPL 3](https://spdx.org/licenses/LGPL-3.0-only.html).
- **Council positions and recorded dissent** — All support the standing rule. Astra's substitution test resolves the gap in package-only verification.
- **Revisit conditions** — Reassess each binary, static companion, EULA, signature restriction and source-delivery route before bundling.

<a id="occt"></a>
### OCCT · CAD library and companions

- **Final decision** — Keep OCCT 8.0.2 dynamically under LGPL-2.1-only with its [additional exception](https://dev.opencascade.org/resources/licensing). Test a minimal Windows build without FreeImage FIPL and LGPL libraw. Verify FreeType credit, Linux fontconfig patch origin and every static companion.
- **Reasoning** — Removing file-format helpers can change imports. The exception must be verified against this release.
- **Council positions and recorded dissent** — All keep the kernel. Opus's reduction experiment is useful. Astra's evidence requirement rules out stripping live DLLs.
- **Revisit conditions** — C1/C4 exact and fallback tests, import regressions, receipts and substitute-library proof. Revisit free-standing font dependencies only after testing.

<a id="proj-gdal"></a>
<a id="gis"></a>
### GIS · PROJ/GDAL and companions

- **Final decision** — Treat `proj-gdal` as LGPL-2.1-only at package level while applicable components remain. Preserve MIT PROJ and GDAL. Rebuild without GEOS, then test removal of Windows libiconv, FreeXL and SpatiaLite. Keep full GDAL, TIFF/UC Berkeley, grid, EPSG and OSM rights records.
- **Reasoning** — GEOS and Windows libiconv are LGPL components. FreeXL and SpatiaLite carry MPL-1.1. Upstream core licenses cannot describe that bundle.
- **Council positions and recorded dissent** — All favor shrinking. Opus distinguishes the MIT cores. Astra requires an actual GEOS-free load graph on both systems.
- **Revisit conditions** — Z1/Z2 driver, geometry, reprojection, Unicode path and database tests plus updated source and license inventory.

<a id="symphonia"></a>
<a id="mpl"></a>
### MPL · Symphonia and optional copyleft

- **Final decision** — Keep the pinned eight Symphonia 0.6.1 packages at `a0fded45` during migration. Verify offline source availability, notices, changes and recipient instructions under [MPL 2.0 §3](https://www.mozilla.org/en-US/MPL/2.0/). Begin owned decoding at P1. Hold Bungee and OpenVDB adoption.
- **Reasoning** — The pin addresses Vorbis multichannel ordering. One caller still needs lossless, lossy, seek, streaming and 5.1 coverage.
- **Council positions and recorded dissent** — Neon pressed for zero MPL and P0 rewrite. Opus originally agreed on P0, then joined Astra on P1. Compliance starts at P0. MPL alone does not mandate immediate replacement.
- **Revisit conditions** — After G8/M4 differential audio tests or a license, source-access or pin change. Recount all eight packages.

<a id="openusd"></a>
<a id="usd"></a>
### USD · OpenUSD, color and SDK notices

- **Final decision** — Preserve TOST-1.0, NOTICE, Apache, MIT, BSD, BSL and JSON texts as applicable. Inspect RapidJSON `bin/jsonchecker/` in built and staged artifacts. Verify OCIO static set, Python, LLVM, oneTBB, OIDN and Embree third-party terms by consumer.
- **Reasoning** — [RapidJSON's license](https://raw.githubusercontent.com/Tencent/rapidjson/master/license.txt) scopes JSON wording to a particular directory. A component list alone cannot show inclusion. Kitchen has separate terms.
- **Council positions and recorded dissent** — Neon initially escalated the whole SDK. Opus and Astra's artifact check wins. Absence of a filename alone is also insufficient.
- **Revisit conditions** — K3/V4 or changed bundle, linked objects, included source, build configuration or unresolved JSON terms.

<a id="kitchen-set"></a>
<a id="kitchen"></a>
### Kitchen · Restricted Pixar fixture · P0

- **Final decision** — Stop `fetch all` paths that acquire `openusd-fixtures`, broad fallback restores and shared caching on M and J. Identify exposed caches, quarantine them and arrange authorized remediation. Correct both manifests and notices. Replace the fixture with wholly original scenes, never derived from Kitchen.
- **Reasoning** — `shared/native/openusd-fixtures/LICENSE.txt` (SHA-256 `ad571c45edecf96dc5ac481f5380adfe754640b532679ecfa43b7d5c21b93ca1`) and [Pixar's terms](https://openusd.org/release/dl_license.html) restrict use to personal noncommercial USD testing and distribution requires permission. The TOST label is wrong. [Cache visibility](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) matters on public PRs.
- **Council positions and recorded dissent** — Opus and Neon initially accepted test use under TOST. Both withdrew after Astra checked the staged agreement. That primary evidence governs.
- **Revisit conditions** — Only written rights reopen use. Restore affected CI on independent scenes with at least equivalent 1,788-mesh scale, exact own counts, variants, instances, transforms, references, bindings, conversion and negative assertions.

<a id="credits"></a>
### Credits · Rust, vendors and attribution

- **Final decision** — Record Apache-2.0 for `self_cell` and MIT for `r-efi`. Verify `ring`, Basis, `ctt-bc7f`, `ufbx`, `rusty-opus`, Tracy, Luau, ACL/RTM, IJG, font and Unicode terms. Retain per-file method credits for Box3D, Jolt, Parry, Embree, meshoptimizer, Recast and FLIP.
- **Reasoning** — Changing a dependency edge leaves copied material, notices and academic provenance in place. Dual licenses allow explicit permissive selections.
- **Council positions and recorded dissent** — All support preserving attribution. Astra's per-file accounting goes beyond a crate list.
- **Revisit conditions** — Every source import, regeneration, binary cut or retirement. Recheck alternative elections and bundled C/C++ sources.

<a id="assets"></a>
### Assets · Data, weights and exports · I4/S3/G9

- **Final decision** — Verify source, author, hash, permissions, transformations and export rights per asset. Hold unknown CCSA Camry 2012/2015, NHTSA inputs and derivatives, Ghia, Rainier, exercises, individual Khronos files, Bistro, Unreal pictures, scans, Rocketbox, materials, skies, fonts, SADIE, NeDO, plugins and training data outside unapproved uses. Exclude noncommercial CoTracker3 from commercial use.
- **Reasoning** — Permission for research, commercial use, training, committing and redistribution may differ. Owned weights still need a traceable corpus.
- **Council positions and recorded dissent** — All require provenance. Opus flagged public exposure. Astra adds per-export checks and original crash inputs. Neon favors quarantine of uncertain references.
- **Revisit conditions** — A rights record for each intended action, independent holdouts, consent and provenance for new training or a changed audience.

<a id="standards"></a>
### Standards · Plugins, patents and physical libraries

- **Final decision** — Retain CLAP headers. Review exact VST3 SDK and marks before adoption. Defer ASIO until agreement review. No VST2 assumption. Verify rights for parts, footprints, tools and materials. Seek qualified review of simplification, remeshing, binding and CAM techniques. No GPL/LGPL implementation imports into owned engines.
- **Reasoning** — Protocol support, marks, library files and method rights are separate. Fabrication adds process-specific risks.
- **Council positions and recorded dissent** — All favor a narrow plugin path and review. No council member supplies legal or manufacturing authority.
- **Revisit conditions** — M1/M2, C4/C5, E1, R10 or K1 integration, specific SDK change, or commercial claim.

<a id="openh264"></a>
<a id="ffmpeg"></a>
### FFmpeg · Verified build, documentation and CI

- **Final decision** — Keep the controlled development reference. The shipped build is `ffmpeg-lgpl` 9.1, LGPL-3.0-or-later, dynamic, with Cisco OpenH264 2.6.0, BSD-2-Clause. Correct `platform/mediaio/docs/DEPENDENCIES.md`. Remove both GPL CI fallbacks with staged probe migration. Retire patent-exposed `FfmpegBundledLegacy` software H.264/HEVC/AAC decode through X9.
- **Reasoning** — The manifest, recipe, staged LGPL v3 license and validated CLI contradict the old Gyan.dev GPL libx264 note. A separately installed tool is distinct from linkage. [FFmpeg's checklist](https://ffmpeg.org/legal.html) still applies to library delivery.
- **Council positions and recorded dissent** — All agree after review. Opus caught the bare probes. Neon withdrew the standalone removal. Astra separates receipt, linkage, legal review and actual execution.
- **Revisit conditions** — Recheck flags, observed loads, substitution, patent scope, new versions or any PATH resolution. Require dual-OS real-file evidence before migration.

<a id="q1"></a>
### Q1 · Delivery and master

- **Final decision** — Choose VP9 + Opus WebM for new deliveries and FFV1 + FLAC Matroska for lossless masters after qualification. Target libvpx, libopus and dav1d for WP-1a. Start with AV1 decode. Keep old script semantics until versioned migration.
- **Reasoning** — Linux currently lacks the promised VP8/VP9/AV1 encoders. A [WebM grant](https://www.webmproject.org/license/additional/) has defined scope. Real encode, decode and rights checks are needed.
- **Council positions and recorded dissent** — Opus and Astra defer AV1 encode. Neon initially wanted SVT-AV1 and libvorbis up front, then agreed to stage the change.
- **Revisit conditions** — Reopen with measured quality, speed, rights, interoperability and D11 compatibility. Each added provider needs D28.

<a id="q2"></a>
### Q2 · Reproducible Windows build

- **Final decision** — Cross-build with mingw-w64 from pinned sources and align the Linux feature allowlist. Start disabled, permit audited components explicitly, reject GPL and nonfree flags and review `--enable-version3`. Compare the current BtbN archive before replacing it.
- **Reasoning** — Windows and Linux feature sets differ. The installed license stays LGPL-3.0-or-later unless a new artifact proves another status.
- **Council positions and recorded dissent** — All favor mingw-w64 and explicit builds. Opus suggested dropping version3 when possible. No speculative relicensing.
- **Revisit conditions** — Two reproducible OS recipes, hashes, loaded dependency inventory, license tests and real-file parity. Revisit MSVC only on demonstrated ABI need.

<a id="q3"></a>
### Q3 · Cisco and platform support

- **Final decision** — Remove source-built OpenH264 with WP-1b. No Cisco downloader in v1. Qualify Media Foundation, VA-API and NVDEC by OS, device, profile and operation. Treat hardware encoding separately. Return explicit unsupported results without an approved provider.
- **Reasoning** — The [Cisco FAQ](https://www.openh264.org/faq.html) and [binary terms](https://www.openh264.org/BINARY_LICENSE.txt) distinguish BSD source from conditional coverage for Cisco's own delivered binary. Hardware or first-party code does not establish application patent clearance.
- **Council positions and recorded dissent** — Neon initially proposed an optional downloader and assumed platform coverage. Opus and Astra's narrower position prevailed in review.
- **Revisit conditions** — Only reconsider on demonstrated demand, counsel review of fees, geography and distribution, consent, availability and offline failure behavior.

<a id="q4"></a>
### Q4 · Codec allowlist and exclusions

- **Final decision** — Exclude bundled software AVC/H.264, HEVC/H.265, VVC, AAC, AC-3, E-AC-3, TrueHD, DTS, AMR, WMA, VC-1 and MPEG-4 Part 2. Hold ProRes and DNxHD/HR pending contract and mark review. Review MPEG audio, VP8/9 and AV1 per use. Never substitute x264/x265/Xvid or commission an owned patent workaround.
- **Reasoning** — Codec methods and implementation licenses are separate. The staged Windows avcodec DLL advertises libkvazaar and libvvenc. Probe both to establish actual behavior.
- **Council positions and recorded dissent** — All support the Dec 16 exclusions. Adopt Opus's broader audit and Astra's implementation-independent review over early assurances of royalty-free delivery.
- **Revisit conditions** — Require exact per-OS decoder and encoder list, region, operation, legal disposition and tested refusal or supported path before widening.

<a id="q5"></a>
### Q5 · Ordered removals

- **Final decision** — Follow the [migration sequence](#migration). Retire legacy registration, software encode, MOV/MP4 defaults, AAC, obsolete C and Rust re-exports, CLI callers, Windows prebuilt and long-tail decoders separately after replacement or approved loss. Preserve unaffected parsing and public contracts.
- **Reasoning** — Without migration Linux loses bundled AAC and some machines lose AVC/HEVC playback. Old scripts, session links and exports can otherwise fail silently.
- **Council positions and recorded dissent** — All seek removal. Astra's wider caller list and Opus's probe fix prevail over a registry-only change.
- **Revisit conditions** — Require V1–V3, X9, explicit D11 versioning, independent A/V playback, negative controls and accepted behavior for every old output or unsupported profile.

<a id="migration"></a>
### Q5 migration and verification

1. **Identify the binaries.** Windows pins `ffmpeg-n9.1-15-gf808c539ae-win64-lgpl-shared-9.1.zip`. Linux uses B `native/build/build-ffmpeg-lgpl.sh` with the 9.1 and 2.6.0 source pins. `platform/mediaio/src/ffmpeg_cli.rs` uses `NativeLocator`, rejects GPL/nonfree flags and unpinned versions, and avoids PATH. `h264.rs` pairs staged `libopenh264` and `h264` with a Rust Annex B/SPS parser. The old 28.47 ms Gyan result is historical only.
2. **Repair CI together.** `domains/physics/crash-sim/tests/{pipeline.rs:106,replay.rs:68}` invoke bare `ffprobe`. Use validated staged discovery through an available lower layer or explicitly approve a test dependency for `mediaio::ffmpeg_cli::resolve_ffprobe`. Crash-sim lacks that direct edge. Remove `choco install ffmpeg --version=9.1.0` from Forge `.github/workflows/ci.yml:35` and `nightly-full-suite.yml:34` in the same patch. Keep the zstd fallback. Run both tests without a PATH tool and reject missing or wrong staged binaries.
3. **Build and measure WP-1a.** Check `-buildconf`, encoders, decoders, formats, registry and live DLL/SO resolution on both systems. The [receipt and DLL inspection](REPLACEMENT-PLAN.md#ffmpeg-evidence) identifies features to test. Probe the temporary backend under normal fallback policy and test forced software separately, since that policy excludes it. Verify real files, forced software, missing providers and device loss. Preserve existing WP-2/3/4 work. Complete WP-5 platform coverage before withdrawing needed paths.
4. **Migrate WP-6 clients.** Check `mediaio` native and CLI paths, `capi.rs`, `codec/{backends,registry,ffmpeg_legacy}.rs`, NLE preview and mux, compositor, Desktop `media_export.rs` and `media_delivery`, crash-sim-io replay and Orchard. Maintain the C ABI, project opening, originals, relink and supported external conversion. Version `movie.mov`, `crash.mp4`, `reel_master.mp4` and numbered MP4 input behavior. Never disguise WebM as MP4.
5. **Coordinate WP-1b.** Remove forbidden providers from both builds and replace the Windows prebuilt. Change B `scripts/check_licenses.py:359–360`, `native/build/build-ffmpeg-lgpl.sh` and `native/build/test-ffmpeg-licenses.py` together from requiring OpenH264 to checking absence and positive approved capabilities. Update receipts and notices. Prove compatibility before deleting `FfmpegBundledLegacy`, then retire obsolete encoders, re-exports and subprocesses individually. Preserve an independent, lawfully provisioned comparator.

<a id="blockers"></a>
## 7.4 · D01–D29 blocker dispositions

These decisions resolve the direction for each guide item. Conditions identify when to reopen the decision or release its held scope.

<a id="d01"></a>
### D01 · Pilot and configurations

- **Final decision** — Start with Lazlo's private offline-first desktop pilot on the [reference machines](#measure). English first with multilingual, assistive and DPI coverage. Label unproved surfaces preview and retain all 71 targets.
- **Reasoning** — One named pilot makes scope testable without promising unmeasured scales or platforms.
- **Council positions and recorded dissent** — Opus specified a single pilot. Neon and Astra wanted a wider qualification matrix. Test broadly while limiting the audience.
- **Revisit conditions** — Before I0/R0 scope expansion, another user, language, scale, device or external channel.

<a id="d02"></a>
### D02 · Outbound terms

- **Final decision** — Hold all distribution and license changes for Lazlo's written terms and scope. Apply [outbound controls](#outbound) before I3/H6.
- **Reasoning** — Terms affect metadata, EULA, recipients and support.
- **Council positions and recorded dissent** — All reserve the choice to Lazlo.
- **Revisit conditions** — Written instructions and review of exact artifacts and rights.

<a id="d03"></a>
### D03 · Redistributable boundary

- **Final decision** — No blanket bundle. Allow only individually cleared per-OS binaries, content, models, sources and notices. Otherwise use explicitly configured external providers or report the feature unavailable.
- **Reasoning** — SDK manifests disagree with actual contents and permissions.
- **Council positions and recorded dissent** — Opus and Astra favor artifact review. Neon wanted Symphonia absent before any bundle. Apply [MPL compliance](#mpl) pending replacement.
- **Revisit conditions** — I3 and every changed receipt, target, asset or package. Required unsupported features block the corresponding claim.

<a id="d04"></a>
### D04 · Delivery and support

- **Final decision** — Plan signed, versioned, relocatable archives with manual reversible upgrade, retained previous version and untouched projects. Hold W37/W38 publication, installer and updater. Lazlo must name signer, channels, owner, support duration and rollback authority.
- **Reasoning** — A manual path is testable before service infrastructure exists.
- **Council positions and recorded dissent** — All agree on reversibility. Prefer Opus's archive-first choice over including an installer immediately.
- **Revisit conditions** — H6 clean install, failed upgrade and rollback rehearsal plus explicit authority for each cut.

<a id="d05"></a>
### D05 · Runners, cost and coverage

- **Final decision** — Use standard hosted correctness jobs at $0 incremental paid capacity. Keep push, PR, draft, existing 18 curated targets and checker coverage. Time disjoint Windows nightly shards now, trial six and reconcile every ID. Add full native Linux qualification with verified source SDKs. Run hardware checks manually on isolated hosts. Keep personal hardware off public PR runners. Retain the 82 Clippy allowances as a ceiling and reduce them separately. Provision SDKs from pinned sources or a verified receipt. Cache approved inputs only.
- **Reasoning** — Six-hour cancellations justify sharding. Public jobs, caches and personal hardware must stay separated. Additional storage and minutes need measurement.
- **Council positions and recorded dissent** — Opus wins on hosting. Neon withdrew self-hosting. Keep Astra's full coverage. Treat Neon's 15-minute PR target and Opus's six shards as timing experiments. Reject lint-only drafts.
- **Revisit conditions** — Before new spend, workflow changes, larger runners or storage. Reassess on visibility, pricing, queue, cache, coverage or timeout changes. Keep Clippy ceilings level or lower.

<a id="d06"></a>
### D06 · Measurement and usability

- **Final decision** — Use [I4](#i4), [the matrix](#measure) and [A1](#a1). Keep offline opening and zero default telemetry. Compare startup, input, frame tails, RSS, storage growth, export, capture, cancellation and crash recovery to matched M/J and professional baselines.
- **Reasoning** — A single mean or universal tolerance can conceal user-visible failures. Existing assertions stay in force.
- **Council positions and recorded dissent** — Neon and Astra's workload-specific approach prevails over Opus's blanket 10% case and 25% tail/RSS slack. Five clean nightlies are supporting evidence only.
- **Revisit conditions** — Before a new mandatory threshold, changed hardware, reset baseline or exception. Present exact misses to Lazlo.

<a id="d07"></a>
### D07 · Legacy and large projects

- **Final decision** — Keep BSSESSION 1–6 readers throughout the pilot. Offer opt-in `.bsproject` with an 8 MiB inline boundary, relative content-addressed members, atomic manifest last and explicit Save As migration. Open newer safe content read-only or refuse. Preserve old members.
- **Reasoning** — Large audio, layers and meshes need bounded saves without destroying older projects.
- **Council positions and recorded dissent** — Opus wanted perpetual legacy support. Neon and Astra favor a tested migration. Commit through the pilot and require a separate sunset decision.
- **Revisit conditions** — L1/G6 compatibility, A3/V5/M3 scale and recovery evidence before default, quota, retention or collection changes.

<a id="d08"></a>
### D08 · Ownership and transfer

- **Final decision** — Use immutable revisions and owner-bound indexes. Refuse conflicts. Name each output by stable identity and revision. Use explicit Save As copy or relink. Transfer current dependencies by default, history only by choice. Retain prior outputs.
- **Reasoning** — Parallel publication must leave older saves and references recoverable.
- **Council positions and recorded dissent** — All agree. Preserve current workflow `produces` meaning.
- **Revisit conditions** — L1/L3/G6 multiwriter and fault tests, before changing locks, naming, automatic retention or shared editing.

<a id="d09"></a>
### D09 · Trust and execution

- **Final decision** — Keep open, help, selection and metadata inert. Default offline. Require revocable local grants per endpoint, executable and external path outside documents and undo. Isolate untrusted execution. No automatic probes, reconnects or stored secrets.
- **Reasoning** — An imported document cannot authorize contact or execution.
- **Council positions and recorded dissent** — All agree on local consent. Stronger isolation is required for proposed untrusted plugin routes.
- **Revisit conditions** — I1, L6/G3/G5/T1/M2 and each new provider, sandbox or permission surface.

<a id="d10"></a>
### D10 · Agent discovery

- **Final decision** — Preserve ≤900 entries on every `tools/list`, existing default token checks and the 880 standalone check. Measure opt-in cost and the proposed roughly 100-token short diff separately. Prefer filtered discovery. Preserve schema, replay, transaction and effect semantics.
- **Reasoning** — Client compatibility depends on more than list size.
- **Council positions and recorded dissent** — All preserve current checks. No automatic exemption or new limit.
- **Revisit conditions** — L6/K5 before wire, version, invocation or budget changes, with real client results.

<a id="d11"></a>
### D11 · Movie and audio defaults

- **Final decision** — Label and preserve the 30-frame 15 FPS pattern reel. Expose `media_deliver` via the panel with actual project rate, source-in, range, grade, title and mix. Use audio master timing with rational frame conversion. Apply [Q1](#q1) to new versioned delivery only.
- **Reasoning** — Scripts depend on existing outputs. A diagnostic reel cannot demonstrate timeline export.
- **Council positions and recorded dissent** — All retain the reel. Stage AV1 after the Opus and Astra WebM first choice.
- **Revisit conditions** — V3/V5/M3 ten-minute clock, sync, independent playback and script migration before changing defaults.

<a id="d12"></a>
### D12 · Asynchronous work

- **Final decision** — Keep terminal and workflow calls blocking. Preserve interactive defaults for now. Move each costly operation to background after W25 proves visible progress, bounded queues, memory handling, cancellation and stale-result refusal. Never silently supersede an external effect.
- **Reasoning** — Late results can overwrite a newer revision or duplicate an external action.
- **Council positions and recorded dissent** — Opus and Neon initially preferred background immediately. Astra's per-job proof prevailed in review.
- **Revisit conditions** — L1/U3 cancellation, revision, pressure and crash tests per operation. Review new hard limits individually.

<a id="d13"></a>
### D13 · Interchange fidelity

- **Final decision** — Publish tested feature matrices for GLB/glTF, FBX, OBJ, STEP/IGES, DXF, boards, images, audio/video and portable looks. State primitive, skin, animation, material, units, profile, bit depth, texture and size limits. Preserve source. Use labeled proxy or explicit refusal.
- **Reasoning** — A format name can mask silent losses.
- **Council positions and recorded dissent** — Neon's broad list is a target. Opus and Astra require evidence per feature.
- **Revisit conditions** — R1/L3/A3/K2/C1/E1 round trips, independent readers, bounds and rights before widening.

<a id="d14"></a>
### D14 · Playable package

- **Final decision** — Make the general v2 authored game the playable product. Preserve Habit, BSLEVEL 1, v1 saves, `--manifest` and smoke. Package only required inputs, supported terrain with units, look, audio and launcher. Support offline launch and demonstrated GPU-less jobs.
- **Reasoning** — Validation-only output and a working sample cannot stand in for an exported user's game.
- **Council positions and recorded dissent** — All prefer the generic package. Preserve Astra's legacy behavior over an early v1 switch.
- **Revisit conditions** — B4/G6/G9 clean-machine play, terrain and controller proof before X3 or X8.

<a id="d15"></a>
### D15 · Spatial references

- **Final decision** — Preserve units, CRS, generator metadata and source coordinates. Use a reversible local origin. Report missing calibration and reject destructive clamping. Keep old 30 m artifacts intact and create separately versioned 10 m outputs.
- **Reasoning** — Resampling or relabeling can corrupt distance, datum and manufacturing meaning.
- **Council positions and recorded dissent** — All agree on reversible conversion.
- **Revisit conditions** — K6/L4/Z4 round trips and calibrated inputs before map-to-game, relief CAM or survey claims.

<a id="d16"></a>
### D16 · Voxel studies

- **Final decision** — Limit voxel work to comparative volume and displacement trends with documented resolution, loading and assumptions. Mark peak stress and safety factors unverified. Allow supported conforming user MSH inputs separately.
- **Reasoning** — Stair-step boundaries distort stress concentration.
- **Council positions and recorded dissent** — All agree. No new mesher is implied.
- **Revisit conditions** — N2 mesh refinement, independent conforming Tet10 or equivalent comparisons and qualified engineering review.

<a id="d17"></a>
### D17 · Manufacturing and analysis

- **Final decision** — Label demonstrations, numerical matches and calibrated predictions separately. Keep CAM, EDA and unvalidated studies illustrative. No fabrication, machining or safety authority by default.
- **Reasoning** — Physical processes and library accuracy require independent validation.
- **Council positions and recorded dissent** — All agree. Adopt Neon's distinction between evidence levels without introducing a process file.
- **Revisit conditions** — E2/C5 process-specific licensed parts and tooling, physical board or supervised coupons, independent checks and qualified sign-off.

<a id="d18"></a>
### D18 · Window behavior

- **Final decision** — Use additive W18-A resize then B DPI with tested defaults. Retain fixed geometry. Evaluate C docking, tear-off and saved layout separately.
- **Reasoning** — One platform implementation cannot establish cross-OS usability or compatibility with existing literals and exhaustive matches.
- **Council positions and recorded dissent** — Neon would ratify docking now. Opus and Astra require user and device evidence.
- **Revisit conditions** — U1/U3 X11, Wayland and Win32 layout, focus, scroll and DPI trials before changing defaults.

<a id="d19"></a>
### D19 · File ingress

- **Final decision** — Route drops through confirmation. Retain in-app browser and native `rfd` dialogs. Handle unknown types, multiple files, portals, ownership, cancellation, focus and modal state.
- **Reasoning** — A drop indicates intent to inspect. It grants no execution rights.
- **Council positions and recorded dissent** — All keep the current routes for v1. Opus and Neon favor eventual direct calls. Astra's measured trigger wins.
- **Revisit conditions** — U1/U2 usability, accessibility, error and dependency evidence before swapping dialogs. Drop may proceed independently of docking.

<a id="d20"></a>
### D20 · Windows recording

- **Final decision** — Compare SDL3 capture with direct WASAPI behind `AudioDeviceBackend`. Retain WinMM playback and use its current behavior as a baseline. Wire Studio capture only after explicit consent and real device tests.
- **Reasoning** — Buffer lifetime, privacy, unplug and latency require physical proof.
- **Council positions and recorded dissent** — Opus and Neon prefer the SDL/WASAPI investigation. Astra adds the existing baseline. No backend is declared qualified yet.
- **Revisit conditions** — M1 measured round trip, one-hour continuity, buffer safety, device changes and review of any new native calls.

<a id="d21"></a>
### D21 · Plugin boundary

- **Final decision** — Prioritize isolated out-of-process CLAP inserts with explicit trust, versioning, state restoration and crash containment. Defer general editor plugins. Limit any separate pilot to an opt-in external panel.
- **Reasoning** — A preview ABI does not settle loading rights, lifecycle or support.
- **Council positions and recorded dissent** — All favor isolation and defer general loading.
- **Revisit conditions** — H4/M2/G3 negotiated ABI, permission revocation, failure, persistence and support tests.

<a id="d22"></a>
### D22 · Production GPU

- **Final decision** — Build new production work on `platform/gpu/src/scene` with G1. Keep C and D for evidence and active jobs. Prefer a tested compatibility facade when it reduces duplicate maintenance. Preserve W19-A.
- **Reasoning** — The regression caught a real edit bug. Both routes still provide coverage.
- **Council positions and recorded dissent** — All agree on consolidation without immediate removal.
- **Revisit conditions** — R9/G1/R7 caller, shader, test, benchmark and viewport parity before separate X2 decisions.

<a id="d23"></a>
### D23 · Renderer disposition

- **Final decision** — Retain `domains/render/render` as the conformance reference and preserve both blend APIs. Add strict mode separately. Decline a breaking W19-D change or premature W19-wire cleanup.
- **Reasoning** — File clients, tests and goldens are unique even with zero Cargo users.
- **Council positions and recorded dissent** — All retain now. Neon favors a later update. No archival or deletion authorization today.
- **Revisit conditions** — Only after R8/R12 and X1's exact list, fixture rights, refreshed dependency counts and written approval.

<a id="d24"></a>
### D24 · Config grammar

- **Final decision** — Characterize first. Pilot one compatible private W20-B reader under H5. Evaluate C readers individually. Preserve adapters, diagnostics, duplicate keys, numeric overflow, roots and soft-body JSON.
- **Reasoning** — An apparently similar grammar can accept different files.
- **Council positions and recorded dissent** — All support a measured pilot. No TOML conversion of JSON.
- **Revisit conditions** — H5 differential fuzz, error and acceptance equivalence before each additional reader or intentional grammar change.

<a id="d25"></a>
### D25 · Config dependencies

- **Final decision** — Defer the eight proposed direct foundation edges. Assess five additional candidates and any other additions separately. Use one manifest and lock owner.
- **Reasoning** — Unmeasured parser benefit cannot justify broad graph churn.
- **Council positions and recorded dissent** — All defer. Foundation itself remains dependency-free.
- **Revisit conditions** — After D24 proves material benefit and D28 itemizes the exact acyclic edges and lock diff.

<a id="d26"></a>
### D26 · Bridge cleanup

- **Final decision** — Repair rollback faults in place now. Pilot one H5 bridge with public wrappers intact. Distinguish committed output from cleanup failure. Migrate other consumers independently.
- **Reasoning** — A post-commit error must not trigger destructive retry or report an uncommitted state.
- **Council positions and recorded dissent** — All support rollback repair before consolidation.
- **Revisit conditions** — K6/H5 fault injection at write, rename, commit and cleanup. X10 and W20-wire only for approved, merged removals.

<a id="d27"></a>
### D27 · Research breadth

- **Final decision** — Prioritize renderer, film, physics, destruction and direct multiplayer. Prepare independent crash inputs and bounded sparse-grid work. Keep race demos, unused controls or graph kinds, expansive CFD, recognition, hosted services and crash calibration within demonstrated scope.
- **Reasoning** — A live consumer and independent data make a result testable. Research scope is separate from funding.
- **Council positions and recorded dissent** — Opus pushed film and destruction. Neon would hold broader fluid work. Astra's bounded research allows common infrastructure without unproved product claims.
- **Revisit conditions** — F2/G5/S1–S5/N3 on named demand, lawful independent data, capacity, funding and qualified review.

<a id="d28"></a>
### D28 · Dependency and process exceptions

- **Final decision** — Accept only the [itemized join delta](#delta) for qualification. Prefer existing tools and bindings. Require a scoped proposal for any further dependency, Cargo edit, unsafe boundary, install, gate, cap, limit, workflow, process file, lock strategy, spend or destructive cleanup.
- **Reasoning** — A repository-wide exception could change licensing, safety, capacity or portability without evidence.
- **Council positions and recorded dissent** — All reject blanket authority. Astra's verified 30-name count prevails over Opus's corrected 28 and Neon's incomplete first list. Defer automatic approval of Q1 providers.
- **Revisit conditions** — Before each exception, show trigger, affected files, OS and license impact, lifetime and thread safety, measurement, migration, rollback and Lazlo's authorization.

<a id="d29"></a>
### D29 · Shared window compatibility

- **Final decision** — Add one opt-in adapter for resize, extended input, text, IME and drop. Keep the fixed-size copyable stream and existing consumers intact.
- **Reasoning** — A separate adapter avoids forcing public struct and event changes across all hosts.
- **Council positions and recorded dissent** — All agree. The adapter does not authorize every W18 behavior.
- **Revisit conditions** — U1/R7 compatibility tests and D18/D19 device evidence before adding events or retiring the old stream.

<a id="delta"></a>
### D28 · Exact dependency disposition

Manifest comparison by external name gives **M 30 → J 60, 30 additions, zero names dropped**. This includes build, development, optional and target-specific declarations. Each name below is accepted for the indicated use. The [crate ledger](REPLACEMENT-PLAN.md#rust) controls versions, consumers and exit evidence.

| Added names | Accepted purpose and boundary |
|---|---|
| `egui`, `egui-wgpu`, `egui_tiles` | Studio controls, rendering and saved docking while U2 remains in force. |
| `accesskit_unix`, `accesskit_windows`, `rfd` | OS accessibility and user-initiated dialogs. |
| `taffy`, `unicode-script`, `unicode-segmentation` | HUD layout, script classification and text boundaries. |
| `mlua`, `corosensei`, `regex` | Luau scripting, debugger suspension and editor search. |
| `quinn-proto`, `bytes`, `rustls`, `ring` | Direct transport, buffers, TLS and maintained cryptography. Keep security implementations external. |
| `basisu`, `ctt-bc7f`, `ruzstd`, `ufbx` | Texture transcode, BC7, KTX2 decompression and FBX conversion with bounded inputs. |
| `symphonia`, `rusty-opus` | Pinned audio ingestion and Opus interoperability while G8/M4 qualify. |
| `rayon`, `num_cpus`, `tracy-client` | Thread execution, physical topology and opt-in localhost profiling. |
| `libc`, `windows-sys`, `cc` | OS ABI and build-only compilation. Both direct Windows consumers already request 0.61. Other versions are transitive. |
| `serde`, `serde_json` | Layout persistence and model conversion, preserving old files. |

**Other changes.** Qualify wgpu 24→30.0.2 with naga/hal, device recovery, surfaces, shader and Studio checks. Accept `bytemuck/must_cast` with layout tests, `image` import and project users, navigation `libm`, live-link `lz4_flex`, Studio/UI `png`, game `rustfft` and UI `ttf-parser`. Keep the normal-to-dev Rapier/Parry transitions subject to I6. Keep Luau 0.748 checker and runtime aligned, ACL 2.2.0 and RTM 2.4.0 pending G4, and SDL3 3.4.22 for scoped Windows devices. Retain Rust 1.100.0 for qualification. UI's 1.95 declaration and the older 1.89 floor need actual minimum-version proof. Do not revive `rerecast` or `egui_extras`.

**Revisit** on changed feature, version, linkage, runtime use or safety boundary. The zero-external-crate Broadsword workspace stays separate. Keep Forge acyclic, foundation dependency-free and shared domain interfaces below their consumers. Only host composes domains.
