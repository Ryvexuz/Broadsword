# Broadsword Parity Roadmap

## Changelog

- **2027-01-01** · [Council decisions](DECISIONS-2027-01-01.md#integration) settle [§7](#decisions). [Replacement waves RW0–RW3](REPLACEMENT-PLAN.md#waves) now run alongside [§4](#waves).
- **2027-01-01** · [FFmpeg correction](DECISIONS-2027-01-01.md#ffmpeg) — shipped `ffmpeg-lgpl` 9.1 (LGPL-3.0-or-later) with Cisco OpenH264 2.6.0 (BSD-2-Clause). The Gyan.dev GPL libx264 note is stale. Remove the GPL Windows CI fallback and migrate patent-exposed legacy software decode.

**For Lazlo Taylor and The Blacksmith · 1 January 2027 · Planning baseline**

[1 Summary](#summary) · [2 Inventory](#inventory) · [3 Reconciliation](#plans) · [4 Work by wave](#waves) · [5 Schedule](#schedule) · [6 Proof](#proof) · [7 Decisions](#decisions) · [8 Effort and risk](#effort)

<a id="summary"></a>
## 1. Executive Summary

**Finish the in-house renderer first, then retire the approved old renderer paths. Finish the game engine second, with physics parity and the Rapier/Parry retirement decision at the front of that phase.** All 71 capabilities remain in scope. No renderer or physics parity verdict, deletion, main merge or distribution permission is implied here.

| Baseline | What The Blacksmith can count on | What still needs evidence or a decision |
|---|---|---|
| Broadsword `16f3274` | Two Rust packages, build and worktree management, MCP and the local monitor. [Dec 24 audit](../../docs/PARITY_ROADMAP.md) rated **0 of 71 at parity, 17 close, 54 far**. | The Dec 31 progress notes describe several branch tips. Preserve the audit as a historical count until each capability is rejudged. |
| Forge `origin/main` · Wave 21 · `0f25649d` | 64 members. CPU game renderer, Rapier/Parry runtime, Embree preferred, older Studio and working agent modelling. | Windows full nightly red on the instanced visibility-buffer comparison. The new game examples, `gpu::scene` and Bodies have yet to reach this ref. |
| Forge `origin/linux/w39/join` · Dec 31 · `5d990b66` | 100 members. Contains main, **0 behind, 2,369 ahead, 4,150 files changed**. `gpu::scene`, Opus's `platform/bodies`, v2 game, new level editor, own navigation and film tree are the engineering starting point. | Unmerged. No join CI run in the survey. Windows, cross-host pictures, independent comparisons and real hardware remain open. The join itself changes defaults and removes code. Review those changes explicitly before landing. |
| Forge `origin/linux/w39/simplify` · `2c935701` | Separate 19-commit alternative from `ad1168fd`. | Outside join. Both main and join still use `meshopt` at runtime. Keep S separate through R10/R12 and X6. |

**What the green number means.** Linux logs under `B/build/W39-join/` show 4,183 passes in 28 packages plus 1,671 in seven `desktop-studio` targets, totaling **5,854**. `game-physics` ran separately. The final run omitted 70 members, including `gpu` and `studio`, and missed Desktop's library, CAD and Sim suites. The 21/21 example rehearsals checked exits. Workspace Clippy passed, `fmt` returned 1 with 1,022 files implicated. None of that proves cross-OS determinism, interactive operation or sustained speed.

**How much work is planned.** Section 4 defines 123 tracks. The first renderer block is 78–159 engineer-weeks before retirement work. The physics qualification block is 13–26. Those are planning estimates with shared work and approvals explained in §8. Use the wave letters for dispatch and §7 for the choices that can hold a result.

**First dispatch.** Pin M/J/S and save unique scripts and logs. Start [RW0](REPLACEMENT-PLAN.md#rw0) with I0/I3 before automated fetch, restore or CI. Isolate the Windows shader fix and prepare independent cases. Review J by subsystem and qualify the exact combined tree on both OSes for [one recoverable integration](DECISIONS-2027-01-01.md#i6). If main moves, refresh the diff and rerun affected evidence. New files, gates and spending still need specific authority.

**Priority controls scarce build, GPU, integration and review time.** Wave 0 enables evidence. Phase 1 takes the first quiet runs and first retirement reviews. Phase 2 takes the next ones. Physics comparisons, editor fixtures, SDK audits and other disjoint work can proceed alongside renderer work. Phase 3 closes authoring. Phase 4 supplies the common shell before new domain pages. Phases 5–10 finish the creative, simulation, engineering, map and development workflows. Phase 11 starts shared enablers early and closes the foundations and cross-product proofs. A pending approval holds its affected work only.

**Review shortcuts** · [Renderer evidence](#renderer-proof) · [Physics evidence](#physics-proof) · [Deletion approvals](#deletions) · [D01–D29](#guide-decisions)

**Critical blockers today** include the restricted Kitchen fixture, unproved Windows and hardware results, the [Embree exception and adapter audit](DECISIONS-2027-01-01.md#embree-audit), independent reference rights and migration of bundled software codecs under [Lazlo's Dec 16 direction](../../docs/DECISIONS.md). The council selected the reference machines and [measurement basis](DECISIONS-2027-01-01.md#measure). Access, results and distribution authority remain open.

<a id="inventory"></a>
## 2. Master Component & Third-Party Parity Inventory

`B/` means `/home/theobeast/Desktop/Broadsword/`. All other source paths are Forge-relative. **M** and **J** refer to the exact main and join commits above, inspected in `B/worktrees/forge/parity-survey-ro` and `B/worktrees/forge/parity-survey-w39join`. **S** means the separate simplify tip. “Both” means M and J. A dash means absent or no extra decision in that column. “Own” identifies first-party work with outbound terms pending. Package presence, runtime use, development use, assets and outside comparisons are different claims.

Source key — [01 renderer](../../../../../review/parity-roadmap/survey/01-renderer.md) · [02 game and physics](../../../../../review/parity-roadmap/survey/02-game-engine-physics.md) · [03 geometry and solvers](../../../../../review/parity-roadmap/survey/03-geometry-cad-dcc.md) · [04 media](../../../../../review/parity-roadmap/survey/04-media-audio-video-image.md) · [05 platform and GIS](../../../../../review/parity-roadmap/survey/05-gis-ui-platform.md) · [06 verification](../../../../../review/parity-roadmap/survey/06-tooling-ci-verification.md) · [07 third parties](../../../../../review/parity-roadmap/survey/07-third-party-inventory.md). Figures are reported measurements unless explicitly described as source or manifest checks. No fresh build, benchmark, rights determination or user study underlies this document.

**How to use the tables.** The last column names a phase and executable track in §4, then special decisions in §7. For every row, D02/D03 apply before distribution and D28 applies to unapproved dependencies, limits, gates and process changes. License descriptions summarize repository records for review. `M/A` abbreviates MIT OR Apache-2.0. Preserve each actual license expression and bundled notices. An external reference is a measurement aid. It grants no right to link, copy or ship it.

### 2.1 Rendering, pictures and film

Lazlo's “renderer fork” is B, the first-party crate from the render archive. D22's GPU fork is C. These are separate retirement requests. A is the real-time product target. G, H and I cover GPU tracing, CPU film and turnarounds.

| Component and risk | M | J | Target and independent comparison | Phase / track · decision |
|---|---|---|---|---|
| A · `platform/gpu/src/scene`, own | Absent | ~42k Rust lines, 96 WGSL files, game and `forge-studio` | Unreal 5 feature coverage, Khronos, blind pairs, full 1080p `high` at 60 FPS, same world in both hosts | 1 R0–R12 · D01/06/13 |
| B · `domains/render/render`, first-party reference from archive | CPU Lambert/PBR and wgpu | Still present, no Cargo clients, file clients remain | Preserve two blend APIs, BRDF and clipping checks, 15 PPMs, 252 test items and 9 examples by disposition before approved retirement | 1 R8/X1 · D23 |
| C · `domains/render/adaptive-render` | `AdaptiveVisRenderer` fork plus CPU helpers | Shared shader, independent parity test, six unique GPU operations | Cover Hi-Z, cut selection and all operations on successor, retain five CPU modules and independent oracle | 1 R8/X2 · D22 |
| D · `platform/gpu/src/visbuffer.rs` | Live Desktop viewport | Still live for terrain, CAD, sculpt and imports | Migrate presentation, picking, AOVs and recovery to A, test stale/failed draws | 1 R7/X2 · D22 |
| E/F · CPU game and previews, own | `play.rs`, `preview.rs`, `viewport.rs` | `play/raster.rs` fallback, smoke, manifests and `--renderer cpu`, v2 refuses CPU | Explicit GPU-less product behavior, comparable smoke, deterministic four-view and software preview | 1 X3 · D14/22/23 |
| G/H/I · `gpu/{compute_rt,ray_query}`, `path-tracer`, `studio-render` | GPU live, CPU film, turnaround | Own tree, experimental ray queries plus compute fallback | Equal-time Arnold feature matrix and Cycles pictures, material parity, interactive and batch jobs | 1 F0–F5 · D06/24/27 |
| wgpu/core/hal, naga, naga-types, wgpu-naga-bridge · M/A | 24.0.5, hal 24.0.4, naga 24.0.0 | 30.0.2 stack tied to egui-wgpu | Keep GPU abstraction, schedule all domains together, compare Vulkan/DX12 and fallback | 1 R9, 2 G1 · D22 |
| ash 0.38, gpu-allocator, glow, Metal, bytemuck 1.25.2, pollster · permissive | 0.27/0.16, metal 0.31, pollster 0.4 | 0.28/0.17, objc2-metal, pollster 0.4 and 1.0.3 | Verify actual platform paths, buffer layout, adapter selection and device loss | 2 G1 · D01 |
| Embree 4.5.0 · Apache-2.0, method attribution survives | Auto tries Embree then Studio BVH, `--cpu-rt` | `3ea413e6` removed loader, option and Forge manifest entry. `TreeAccel`, external test loader remains | Whole-frame and careful build vs Intel, scripts and fallback migration | 0 I6, 1 F1/X4 · explicit merge and residual removal |
| OIDN 2.5.1 and weights · Apache-2.0 | CUDA then CPU then joint à-trous | **OIDN still first**, own 4.5 MB `clean_net.bin` fallback, filter selectable | Beat or tie both quality measures on unseen scenes before changing defaults | 1 F4/X5 · denoiser choice |
| oneTBB · Apache-2.0 | Embree, OIDN, USD | Still OIDN/USD, Linux 2022.3.0, Windows USD 2023.2.0 | Verify per-consumer load and timing, no blanket removal | 1 F1/F4, 9 K3, 11 H2 |
| PyTorch 2.14.1 cu130, NVIDIA training packages, FLIP port · BSD-3/vendor | — | Training only, `tests/film/judge.rs` | Reproduce weights and training provenance, compare against held-out truth, keep training tools outside product | 1 F4 · D03 |
| `meshopt` 0.7.0 · M/A wrapper, MIT upstream | Runtime in `core/adaptive-geom` | Still runtime in `optimize/coarser/pieces/dag`. S alone dev-only | Compare LOD, distance, speed, silhouette, popping, thread identity. Preserve own packed glTF decoder | 1 R10/X6 · switch and deletions |
| `gltf` 1.4.1 · M/A | Only B | Only B, production parser in `core/scene` | Independent fixture parity before removing last client | 1 R1/X1 · D13/23 |
| `image` 0.25.2 · M/A | B PNG/JPEG | Also `model-import` and `project-screen`, BMP/TGA | Bound and compare both image paths, keep non-B clients | 3 L3, 5 A3 · D13 |
| `picture-blocks`, ctt-bc7f 0.7.1 including C++ Basis BC7F, basisu 0.1.1, ruzstd 0.9.1 · (M/A or Zlib) AND Apache, Apache, MIT | — | BC7/BC5, DDS, KTX2, mip and disk store | Independent decoded blocks, mip transitions, bounded streaming and provenance of young transcoder | 1 R5, 2 G6 · D13 |
| Filament, three.js, Babylon.js, model-viewer, Khronos sample viewer, Cycles, Unreal, FSR 2/TSR · reference terms | B's local subset | 44 published comparisons of 173 scenarios | Preserve file-by-file rights and eligible comparisons. Blender outside only, FSR 2 MIT reference outside | 1 R0/R3/F0 · picture rights |

### 2.2 Game, physics, modelling inputs and simulation

| Component and risk | M | J | Target and independent comparison | Phase / track · decision |
|---|---|---|---|---|
| Rapier `rapier3d 0.36.1` · Apache-2.0 | Workspace `Cargo.toml:26`, `Cargo.lock:2287`, runtime `rigid-body:17`, `crash-sim:13`, `game-runtime:16` in their manifests | Workspace `Cargo.toml:30`, `Cargo.lock:3615`, **dev** `domains/physics/rigid-body/Cargo.toml:21`. Absent from other two manifests | Preserve external yardstick and behavior tests. Verify zero normal paths, later zero declarations and lock entries on approval | 2 B0–B5/X7 · explicit deletion |
| Parry `parry3d 0.31.1` · Apache-2.0 | `core/mesh-kernel/Cargo.toml:9` runtime plus Rapier transitively, `Cargo.lock:2057` | **Dev** `core/mesh-kernel/Cargo.toml:12` plus Rapier dev transitives, `Cargo.lock:3149`. No separate root dependency line | `tree.rs`, `convex.rs`, `spatial.rs` vs brute force and Parry. Preserve derivative credits | 2 B3/X7 · explicit deletion |
| nalgebra 0.35 and glam family · Apache, M/A | Transitive | Dimforge path plus multiple glam versions | Diff normal, dev and target closures before pruning any entry | 2 X7 |
| Opus's `platform/bodies` and `game-physics` · own with credited methods | — | 45,936 and 6,377 source lines. Ten joints, CCD, SIMD, character, raycast vehicle, water and terrain | Havok feature checklist, Jolt and Box3D scenes, Rapier, analytic dynamics and identical state | 2 B0–B5 · D06/27 |
| `rigid-body`, `game-runtime/src/physics.rs` · compatibility | Default Rapier rigid backend | Default f32 Bodies plus f64 `BuiltinPgs` oracle. v1 `KinematicFallback` default, engine opt-in. v2 always `game-physics` | Distinguish oracle and actual engine, define v1 behavior and save continuation | 2 B4/G6 · D14 |
| Jolt 5.7.0 `cf16769b`, Box3D alpha `804557eb`, Ericson methods · MIT, book citations | — | Outside benches and attributed methods in bodies/mesh | Same judge, full step counts, independent replay, keep citations | 2 B0–B5 |
| Navigation, Recast/Detour `9f4ce64`, rerecast 1.0.0, ORCA/RVO2 · zlib, M/A, Apache | Grid A*, no rerecast | Own `platform/navigation`, intermediate rerecast removed `070da8ed` | Dynamic links, cached tiles, moving platforms, coverage and doorway throughput vs Recast/Detour | 2 G2 |
| `game-runtime`, `game-editor`, Habit, `level-screen` and supporting editors · own | BSLEVEL 1, Habit, basic replication | 126 runtime source files, 72,532 lines, BSLEVEL 2, BSGAMEPKG 2, streamed world, two Studios | Foundry on two clean OS installs, unrelated drafts absent, new levels by person and agent | 2 G6–G9, 3 L1–L7 · D14 |
| `script-screen`, `graph-screen`, `project-screen` · own | — | Script, animation and project editing | Step, retarget, discover, relink and reopen actual assets | 2 G3/G4, 3 L3 |
| `decal-screen`, `effect-screen`, `mind-screen`, `words-screen`, `menu-screen`, `sequence-screen`, `material-screen`, `sound-screen` · own | — | Dedicated authoring screens | Verify every edited value in play, undo, save and reload | 3 L4/L5, 2 G7/G8 |
| `minds`, `sequence`, `decals`, `vfx`, `materials`, `viewport-tools` and `preview-stage` · own | No new tool suite | Scripted and editable AI, cutscenes, marks, particles and node materials | Live editing, save/rejoin, replay and frame budgets on real content | 1 R6, 3 L2/L4/L5 |
| mlua 0.12.3 + luau0-src 0.24.1+luau748, Luau JIT, vendored checker 0.748, `cc` 1.13.0 · MIT and M/A build | — | `game-script` and `script-check/vendor/luau`, isolated C++ symbols | Keep versions aligned, checker/runtime agreement, real two-OS debugger | 2 G3 · D09/21 |
| corosensei 0.3.4 · M/A | — | Editor/debugger suspension | Pause, inspect, step and resume without frozen UI | 2 G3 |
| `animation-core`, ACL 2.2.0 `793c534d`, RTM 2.4.0 `d333385e` · MIT vendors | `domains/model` curves, LBS, IK | Moved to `platform`, `clip-pack/vendor/{acl,rtm}`, graph, matching, warp, ragdolls | Blender joint goldens, GPU skin and compression, authors edit searches and warps | 2 G4, 9 K4 |
| `game-net`, quinn-proto 0.11.19, bytes, rustls 0.23.49, ring 0.17.14, rustls-webpki 0.103.17 · permissive incl. Apache AND ISC | Basic replication | QUIC/TLS 1.3, prediction, rollback and LAN. renet 2.0.1 outside comparator | Keep established transport, verify authoritative play, convergence and real LAN/WAN | 2 G5 · D09/27 |
| `destruction` / `destruction-kit` · own | Single domain engine | Platform split, save/network, burst scheduling | Chaos/Houdini RBD, concave fracture, 10k debris, energy and mass | 6 S1 · D27 |
| `soft-body` and NeDO checkpoint 2026-12-05, WGSL · Apache-2.0 assets | XPBD, optional CPU/GPU NeDO | Thread pool, still disconnected from v2 | Vellum-style drape, tear, two-way contact, honest backend comparison | 6 S2/S5 · D27 |
| `crash-sim`, `crash-sim-core`, `crash-sim-io`, `crash-race` · experimental, CCSA/NHTSA data | Rapier debris and contact paths | `debris.rs` on bodies and `solver_plateau.rs`, limited race scene | Detailed car, independent pulse, crush, energy and live damage. Previous B set consumed | 6 S3/S5 · D17/27 and rights |
| `fluids` · own | Dense CPU SPH/FLIP/MAC, smoke/fire | CPU only, threaded | New sparse 3D GPU, public dam break and Mantaflow, rendered liquid and smoke | 6 S4/S5 · D27 |

### 2.3 Interface, core, developer tools and build infrastructure

| Component and risk | M | J | Target and independent comparison | Phase / track · decision |
|---|---|---|---|---|
| `window-input`, SDL3 3.4.22 · Zlib, OS windows | Linux window and audio, hand Win32 | `UiWindow` on Linux SDL3 and direct Win32, Windows SDL audio option, packaged Linux games | Compare platform matrix and actual loads. Choose Win32 vs SDL3, winit remains absent. Cover notices | 2 G7, 4 U1, 8 M1 · D18–20/29 |
| `editor-shell`, `host/desktop-studio` · own | Fixed pixel shell, 321k host lines | Still live, ~413k lines, holds nine non-game studios | Common pages, focus, recovery, history and inspector parity before sunset | 4 U3/U6 · D18/21, deletion |
| `studio-ui`, `host/studio`, egui/epaint/ecolor/emath/egui-wgpu 0.38.1, egui_tiles 0.19.0 · M/A | — | 211 UI test items, new shell and game pages, egui_extras removed | Qt-class controls, Resolve-style saved workspaces, 34 goldens, keyboard, one-frame popups | 4 U2/U3 · toolkit choice |
| AccessKit 0.25.2, Unix 0.24.2, Windows 0.35.3, zbus/AT-SPI, rfd 0.18.0 · M/A, MIT dialogs | — | AT-SPI, UIA and portal/native file picker | Human screen reader and real modal/drop tests on both OSes | 4 U1/U2 · D06/19 |
| `text`, rustybuzz 0.20.1, ttf-parser 0.25.1, unicode-bidi 0.3.18, unicode-script 0.5.9, unicode-segmentation 1.14.0 · MIT/M/A | Shaping, bidi and script | Adds segmentation and Inter | HarfBuzz/DirectWrite and Unicode conformance, variable fonts, emoji, complex scripts | 4 U4 · D06 |
| `vector2d` vs UI's harfrust 0.15, skrifa 0.49, read-fonts, vello_cpu 0.4, kurbo, peniko · M/A family | CPU/WGSL SVG | Faster, second vector/text stack through egui | Skia SVG and GPU text parity, assess Vello and HarfRust before any replacement | 4 U4/U5 · D28 |
| `game-ui`, taffy 0.17.0, `words` and CLDR 48.0.0 · MIT, Unicode-3.0 | — | Grid/flex HUD, MessageFormat, asset overrides, RTL | CJK IME and font, Thai/Lao/Khmer breaks, virtualized lists and live locale switch | 2 G7, 4 U4 |
| Inter 4.1, JetBrains Mono NL 2.304, Limelight · OFL 1.1, Studio Grid and `studio-bold.ttf` own | Synthetic and pixel fonts | Added OFL fonts, system fallback | Coverage offline, licenses travel with game fonts, avoid pixel font in Studio | 4 U4/U6 |
| `core/reflect`, `nodegraph`, wasmi 2.0.5 and wasm-encoder 0.262.0 dev · M/A, LLVM exception option | Reflection and graph VM | `command.rs` adds typed refusals | UI, script and agent operations agree. Versioned graph assets, bounded execution | 3 L1, 4 U3, 5 A2 · D09/21 |
| `core/foundation` · own, zero dependencies | Math, containers, bSText/BSBN, history, plugins | File identities, path/JSON and BVH additions, jobs moved out | Eigen/glam, Abseil, FlatBuffers, Photoshop history, Unreal live reload | 5 A1, 11 H1/H3/H4 · D07/21/25 |
| `threads`, rayon 1.12.0, num_cpus 1.17.0 · M/A | Foundation jobs | Shared and background pools across 30 crates | oneTBB sort/scan/uneven workloads, deterministic reductions | 11 H2 |
| `profiler`, tracy-client 0.19.1 and sys 0.31.0, Tracy 0.15, libbacktrace, LZ4, concurrentqueue, rpmalloc · M/A and BSD family | Foundation trace | Optional local Tracy, `sums` | CPU/GPU, waits and memory versus baseline, profile builds only | 11 H2 |
| `asset-db`, rkyv 0.8.18, bytecheck 0.8.3, lz4_flex 0.14.2 · MIT | Store and derived caches | Catalogue, references and atomic moves | 100k assets live across pages, old projects and failure recovery. Keep cache schema separate | 3 L1/L3 · D07/08 |
| `live-link` · own | Spatial frame, document bridges | Level document, relief, water, LZ4 | Blender edits below one second plus unit-preserving CAD/Geo routes | 9 K6, 10 Z4 · D15 |
| `agent-api`, `host/agent-model`, Studio IPC · own, provider trust | Forge-model already exists, modelling and asset generation | Reusable `mcp_server.rs`, live `door` socket/pipe, image parts | Novel level, independent STEP check, visible undo and scoped automation. Keep ComfyUI/Diffusers/ONNX-TRT opt-in | 3 L6/L7, 9 K5 · D09/10 |
| `code-editor`, `semantic-index`, tree-sitter 0.27.2, Rust 0.24.2, Python 0.25.0, JSON 0.24.8 · MIT C and grammars | Editor and index | Same plus verified rename | VS Code editing and RustRover refactorings that compile | 10 T1/T2 |
| `debugger-profiler`, rust-analyzer (1.100.0 toolchain), LLDB-DAP/LLVM 23.1.7, Python 3.14.11, ncurses 6.6 · M/A, LLVM exception, PSF, X11 | External LSP and DAP | More LSP in `semantic-index`, synthetic targets still present | Real attach, threads, safe edit, sampling, one week self-hosting | 10 T1–T4 · D03/09 |
| serde 1.0.229, serde_json 1.0.157, regex, libc, windows-sys, log · permissive, Unicode components | Mostly transitive/dev | Direct UI/import/IDE/IPC uses, multiple Windows versions, custom parsers coexist | Validate per-format errors and Windows pipe. Keep custom grammars until pilots | 0 I3, 11 H5 · D24/25 |
| self_cell 1.3.0 and r-efi 7.2.0 · license alternatives | r-efi | Both | Record Apache for self_cell and MIT/Apache for r-efi, never elect GPL or LGPL arms | 0 I3 |
| `B/crates/{broadsword,broadsword-ui}`, local JS/CSS, Python stdlib and setuptools ≥77.0.3 build | Separate repo | Same, zero external Rust packages | Clean clone, exact Forge pin, task recovery, MCP, dashboard, disk guard on both OSes | 0 I1/I5, 11 H6 · D05 |
| Rust 1.100.0, Cargo, Clippy, rustfmt, rust-src · toolchain | Declared floor 1.89 | UI and Studio 1.95, adds analyzer and sources | Prove supported floor separately or revise by decision | 0 I1/I5 · D01/28 |
| checkout v4.2.2, actions/cache v4.2.3, Swatinem/rust-cache v2.9.3, Chocolatey zstandard 1.6.0.20261206 and separate GPL FFmpeg 9.1.0 fallback | Windows nightly and curated PR | Same split, different SDK list | Remove GPL install with both staged probe fixes. Protect Kitchen caches before dispatch. Use the [verified media SDK](DECISIONS-2027-01-01.md#ffmpeg) for product evidence | 0 I2/I5 · D05 |
| Linux build tools · private, mixed terms | Root recipes | Still in B | Reproduce from nasm/ndisasm 2.16.03, ninja 1.13.1, ISPC 1.30, LLVM 21.1.8, flex, libxml2, Wayland scanner and X11/xkbcommon/glvnd headers. Keep GPL patchelf 0.18, m4, bison, gperf build-only | 0 I3 · D03 |
| OS and validation · vendor/OS, Apache/BSD validation | Vulkan, DX12/DXIL, GL, X11/Wayland | Same plus larger GPU surface | Verify vkval receipt and actual adapter, Naga VUID workaround, OS delivery boundary | 0 I3, 2 G1 · D03 |
| Reference tooling · external, mixed | Local fixtures | NumPy 2.3.5/Pillow, perf, CMake, clang, nvidia-smi, cached USD tools | Version/receipt, hashes and output checks. Missing reference programs provisioned separately | 0 I4 · D28 |

### 2.4 Media, audio, image and color

| **2027-01-01 codec baseline** | Verified finding and decision |
|---|---|
| Shipped SDK | `native/manifest.toml` pins dynamic `ffmpeg-lgpl` 9.1 (LGPL-3.0-or-later). Windows uses `ffmpeg-n9.1-15-gf808c539ae-win64-lgpl-shared-9.1.zip`. Linux builds 9.1 with Cisco OpenH264 2.6.0 (BSD-2-Clause) through `B/native/build/build-ffmpeg-lgpl.sh`. Keep LGPL sources, substitution rights and notices. Verify Windows features separately. |
| Documentation and CI | `platform/mediaio/docs/DEPENDENCIES.md` still describes Gyan.dev GPL libx264 and PATH. In fact `ffmpeg_cli.rs` uses `NativeLocator` and rejects GPL/nonfree flags and unpinned versions. Windows `choco install ffmpeg --version=9.1.0` in `.github/workflows/ci.yml:35` and `nightly-full-suite.yml:34` is a separate GPL fallback. Migrate `crash-sim/tests/{pipeline.rs:106,replay.rs:68}` from bare `ffprobe` and remove both installs in the same tested change. Keep zstd. |
| Patent and migration risk | `h264.rs` uses the staged encoder and decoder plus an owned Annex B/SPS parser. `platform/mediaio/src/codec/ffmpeg_legacy.rs` registers `FfmpegBundledLegacy` for software H.264/HEVC/AAC decode. Retire that route after V1–V3, caller migration and approved loss handling. Source-built OpenH264, hardware or an owned implementation confers no presumed patent clearance. See [Q1–Q5](DECISIONS-2027-01-01.md#q1). |

| Component and risk | M | J | Target and independent comparison | Phase / track · decision |
|---|---|---|---|---|
| `ffmpeg-lgpl` 9.1, five libav and two libsw libraries, ffmpeg/ffprobe · dynamic LGPL-3.0-or-later, patents | Linux source, Windows BtbN `n9.1-15-gf808c539ae` | Same plus registry and temporary `FfmpegBundledLegacy` H.264/HEVC/AAC decode | Prove allowlist, round trips, quality and throughput against independent CLI. Migrate patent-exposed fallback under X9 | 7 V1–V3 · Q1–Q5 |
| Cisco OpenH264 2.6.0 · BSD-2-Clause and AVC risk | Linux source pin, inspect Windows binary separately | H.264/AAC outputs, Cisco backend unregistered | Remove source-built route at WP-1b. No v1 downloader. Review OS and hardware separately | 7 V1/V3 · Q3–Q5 |
| NVDEC libcuda/libnvcuvid and VA-API libva/libva-drm · vendor/MIT | Decode only | NVDEC four codecs 8-bit 4:2:0, VA H.264/HEVC only | Prove supported profiles and forced software behavior. New VA VP9/AV1 and approved hardware encode | 7 V2 · D03 |
| Media Foundation, NVENC/nvEncodeAPI64 · OS/vendor | No implemented encode | Media Foundation selection enum only, no registered backend | Actual Windows decode/encode, 10-bit delivery and GPU transfer | 7 V2 · D03/28 |
| zlib 1.4, xz 5.8.5/liblzma, expat 2.11.0 · Zlib/0BSD/MIT | Multiple SDKs | Same | Match resolved shared library and source to receipt | 0 I3 |
| `mediaio`, png 0.17.16, zune-jpeg 0.4.21, jpeg-encoder 0.6.1, exr 1.74.3 · permissive, IJG, BSD-3 | PNG/JPEG/EXR/WAV and limited YUV | Adds Radiance HDR, grey16, faster conversions | Bounded decode, metadata and color, compare alternative loaders, expand TIFF/WebP/PSD/GIF/AVIF per scope | 5 A3, 7 V2 · D13 |
| OpenColorIO 2.6.0 · BSD-3, static components | Native bridge, ICC and baked LUT | Faster linear and 65³ table | Every view within 1/255 of CPU OCIO, ACES 2.0 and HDR | 7 V4 · D06 |
| OCIO static deps · BSD/MIT/Zlib family | Linux yaml-cpp 0.9.0, pystring 1.1.4, Imath 3.2.3 | Also minizip-ng 4.2.2, lcms2 2.17, libdeflate 1.25, OpenEXR 3.3.5 on Linux as on M, Windows differs | Match complete per-OS static and shared inventory | 0 I3 |
| `timeline`, `nle` · own | Tick editing, proxy, EDL, queue | Still separate edit and export paths | One timed edit, multicam, interchange and sound clock, ten-minute 4K decode | 7 V3/V5/V8 · D07/11 |
| `compositor`, `motion-graphics` · own | CPU graphs, tracking, grade, keyframes, titles | Threaded tiles, no compositor GPU graph | Nuke/Resolve tracking and grade, After Effects title reconstruction, one GPU picture pipeline | 7 V6–V8 |
| `audio-device`, SDL, PipeWire, WinMM · OS/Zlib | Linux capture/play, Windows Studio playback | Windows SDL loader for games, DAW and DSP still Linux device deps | Physical round trip under 10 ms and hour-long continuity on both OSes | 8 M1 · D20 |
| CLAP 1.2.11 headers, own ABI, `audio-dsp` and `daw` · MIT and plugin terms | In-process, buses, MIDI, stems | More fades, dynamics, meters, takes | Isolated plugins, actual recording and song, REAPER null test | 8 M2–M5 · D21 |
| `game-audio`, Symphonia 0.6.1 git `a0fded45` (eight MPL-2.0 packages), rusty-opus 1.2.2 BSD-3, SADIE II HRTF v2-2 Apache | — | 128+ voices, 32 submixes, streaming, HRTF, 5.1/7.1, interactive music | Prove channel order, looping, CPU budget, source access and offline pin. Compare the approved staged LGPL 9.1 route | 2 G8, 8 M4 · D03/28 |
| `raster`, `brush-engine`, `texture-author` · own | Tile stack, CPU dabs, PBR baking | GPU compositing library outside host, threaded texture work | Photoshop/Krita formulas, real pen, interactive UDIM and Blender bakes | 5 A3–A7 · D07/13 |
| `sculpt` at `domains/model/sculpting` · own | GPU, multires, dyntopo, symmetry library | 5,005,448 faces p95 4.819 ms reported outside Studio | ZBrush-class masks and remesh, 60 FPS including host, stroke and upload | 5 A6/A7 · D22 |

### 2.5 Geometry, engineering, geography and content

| Component and risk | M | J | Target and independent comparison | Phase / track · decision |
|---|---|---|---|---|
| `mesh-kernel`, robust 1.2.0, libm 0.2.16 · M/A, MIT | Closed booleans, Catmull-Clark including open attributed meshes, Parry | Own tree and predicates, 100k triangle boolean 675 → 448 ms reported | Blender polygon edits, attributes and modifiers, deterministic subdivision and queries | 2 B3, 9 K1 · D13 |
| `agent-model/src/uv.rs` and modelling surface · own | Existing LSCM, selectors, TX, 3MF, preview, drawings | Still host-only UV, `export.rs` rejects glTF | Reuse UV in lower layer, check stable selectors, rollback and external files | 9 K1/K5 · D10/13 |
| `scene`, `model-import`, ufbx 0.11.8 · MIT or Unlicense | In-house partial glTF, Desktop OBJ | FBX/OBJ conversion, skins, morphs, packed meshopt glTF, no Draco | Geometry, scale, lights, cameras, coat/glass and animation vs Blender | 1 R1, 3 L3, 9 K2 · D13 |
| Native OpenUSD 26.08 · TOST-1.0, RapidJSON wording | Optional `pxr_usd_c_bridge.cpp` | Same, Windows components differ, Linux imaging/MaterialX/VDB off | `usdchecker`, independent original-scene round trip with live layers, variants, references and bindings | 9 K3 · D03/13 |
| openusd, openusd-schemas/build 0.9.0 · MIT per notices rows, own writers | Default Rust and restricted USDA/USDZ | Still three paths including native | Truthful capability flags and refusal, shared flattened result equals native | 9 K3 · backend decision |
| `procedural-geometry`, `rigging-tools`, `character-assets` · own | Eight operations, IK, blend shapes | Faster subdivision, limited authoring | Houdini graph exercises, Maya workflow, Blender deformation, game playback | 9 K4/K7 |
| `brep-kernel`, OCCT 8.0.2-novtk · LGPL-2.1 with OCCT exception | Dynamic `broadsword_occt.dll` / `libocct_c_bridge.so`, faceted fallback | Same bridge, NURBS mass speedup | Extend wrapped operations, heal, XDE, STEP/IGES interchange, FreeCAD checks | 10 C1 · D03/13/16 |
| OCCT companions · FTL, MIT, FIPL, LGPL | FreeType Linux 2.14.2 vs Windows 2.15.0, Linux patched fontconfig 2.16.0 | Both refs include OS-specific set, Windows FreeImage and libraw 0.22.3 | Verify patch provenance on fontconfig, replaceability and actual needed files | 0 I3 · D03 |
| `constraint-sketch`, `parametric-cad`, `assemblies-drawings`, `cam` · own | Six sketch constraints, 12 feature kinds, five mates, DXF R12, five posts | 97-pose stroke and `part_backplot` added | SolidWorks exercises, SolveSpace, FreeCAD, CAMotics/LinuxCNC and physical cut | 10 C2–C6 · D13/17 |
| `eda-pcb` · own, library rights | Two layers, ERC/DRC, A*, Gerber X2, Excellon, IPC-D-356 | Independent fab test and faster routing | Altium workflow, KiCad rules, gerbv and working board | 10 E1/E2 · D17 |
| `numerics`, faer 0.24.4, rustfft 6.4.1 · MIT, M/A | Dense/sparse, 1D FFT, ODE | Faster CG and BiCGSTAB, FFT also in game audio | MATLAB/SciPy and published stiff and sparse cases | 10 N1 |
| `fem` and `cfd` · own | Tet4/10 and limited 2D flow, Ghia subset | Faster Tet10 and full Ghia tables | Ansys cases, NAFEMS, CalculiX and OpenFOAM on matched meshes | 10 N2/N3 · D16/17/27 |
| `multiphysics`, `block-sim`, `matrix-lang`, `sim-studio` · own | Coupled heat, ten block kinds, 32 builtins, presets | COMSOL beam, second syntax and spectral tutorial, blocks little changed | Ten COMSOL cases, Simulink curves, unchanged MATLAB exercises vs GNU Octave, custom inputs | 10 N4–N7 · D27 |
| PROJ 9.9.0, GDAL/OGR 3.13.3 · MIT, EPSG and driver terms | Dynamic `gis-core` plus WGS84/UTM/Mercator, ASCII DEM and OSM XML subset | File lists/sidecars, threaded terrain, printable SVG/PNG in Desktop | QGIS/GDAL coordinates, analysis, streamed DEM and calibrated game terrain | 10 Z1–Z4 · D15 |
| GEOS 3.14.1 Linux / 3.15.1 Windows · LGPL-2.1 | GDAL dependency | Same, no direct Forge call | Qualify `GDAL_USE_GEOS=OFF` builds and owned shared overlay before retiring linked builds | 10 Z2 · D03/28 |
| GIS companions · curl license, PD, libtiff credit, BSD, OS terms | curl 8.18.0, SQLite 3.50.4, libtiff 4.7.1, zstd 1.5.7, internal TIFF/GeoTIFF/PNG/JPEG | Same, Linux system OpenSSL 3, Windows bundled OpenSSL, libiconv LGPL, FreeXL/SpatiaLite MPL-1.1, JXL/WebP/Xerces | Per-driver and OS receipt, Berkeley acknowledgment, relocation | 0 I3, 10 Z1 · D03 |
| Scans, figures and sky · CC0, MIT, government work | Fixture subset | Rocketbox, Poly Haven, ambientCG, NASA moon map | Check every game member including fonts and provenance, separate Bistro clearance | 1 R0, 2 G9 · D03 |
| Test assets · file-specific CC-BY/CC0 and Pixar Kitchen EULA | Box and MetalRoughSpheres, restricted Kitchen_set | Plus packed glTF fixtures. LeePerrySmith CC-BY-3.0 and AvatarSample_A CC0 external | Stop Kitchen fetch and caching. Replace independently. Preserve `SOURCE.md`, credits and hashes. Check Ghia, Rainier, OSM and vehicle rights | 0 I4, 1 R8 · D03 |
| Archives `B/projects/{render,foundation,crash-sim}` · provenance only | Separate `527c92c`, `1cd15f8`, `1f5fc8a` | Unchanged role. 152/0/208 external packages including archived Rapier, Parry, truck-modeling 0.6, truck-stepio 0.3, ezpz 0.2.29, ruststep 0.4, sha2 and serde_json | No active dependency or edit. Preserve history, assets and license provenance | 0 I0 · separate archive decision |

### 2.6 Acquisition options and excluded dependencies

Read [the 148-candidate registry](../../docs/TECH_ACQUISITION_REGISTRY.md) as research. Its adoption labels predate J. The following survey candidates have no M or J product integration for the proposed use unless noted. D28 covers each addition, D03 covers rights. The first comparison can use independent files or outside programs.

| Family and risk | M / J state | Decision experiment and exit | Phase / track |
|---|---|---|---|
| Manifold 3.5.5 Apache, OpenMesh 11 BSD, OpenSubdiv 3.8 Apache, libigl MPL | No direct integration, USD bundle may contain OpenSubdiv | Closed-boolean, crease and auto-bind references. Measure before adopting | 9 K1/K4 |
| OCCT XDE/HLR LGPL, Truck 0.6 Apache, Curvo MIT, OpenCAMLib LGPL | XDE/HLR unexposed, other alternatives outside active Forge | STEP metadata, hidden edges, NURBS and drop-cutter comparison against existing kernels | 10 C1/C4/C5 |
| iOverlay 4 MIT, Clipper2 2.0 BSL-1.0, Rust geo M/A | Outside | Slivers, holes and offsets shared by copper, CAM and GIS via lower layer if selected | 10 Z2/E1/C5 |
| OpenVDB/NanoVDB 14 MPL, Alembic 1.8.12 BSD, Draco 1.5.9 and MaterialX 1.39.5 Apache | No direct implementation, MaterialX in some bundles | Compare own sparse grid, cache frames, quantization and material graph fidelity | 1 F2, 6 S4, 9 K2/K3 |
| MFEM 4.10, Geogram 1.10.2 BSD, fTetWild MPL, SUNDIALS BSD, SuiteSparse/PETSc mixed, Clarabel/argmin/Enzyme license checks | Outside | Conforming mesh, stiff events, QP, AD and sparse residuals. Screen selected modules separately | 10 N1/N2 |
| Ngspice, Yosys, Verilator mixed, SU2/CasADi/SOFA LGPL | Outside | Optional circuit CLI, external solver comparisons. Any eligible LGPL use stays dynamic and unmodified | 10 E1/N1–N4 |
| dav1d, rav1e, SVT-AV1, libaom, libvpx, libopus, libvorbis, libavif, libjxl · permissive candidates plus codec review | Several Windows SDK-only, Linux encoder gaps | Test actual encode and playback in V1 matrix. Patent review survives library choice | 7 V1/V2 · Q1–Q5 |
| libass ISC, OTIO, FCPXML, AAF, Lottie, OpenImageIO/OpenCV/Slang, GStreamer LGPL | Proposed format/tool support only | Verify exchange in another editor/player, compare GPU and CPU picture paths | 7 V5–V7 · D13 |
| cpal, midir, Signalsmith, Bungee MPL, WASAPI, ASIO, VST3, LV2 · mixed or contract | No such production route established | Physical latency, stretch goldens, plugin compatibility. Check exact SDK version/terms before adoption | 8 M1–M3 · D20/21 |
| ONNX Runtime 1.32 and Real-ESRGAN MIT/BSD candidates, whisper.cpp, sherpa-onnx, llama.cpp, candle, tracking weights | Load spec or provider only | Separate runtime, model and training-data permissions, benchmark actual enhancement or transcription. CoTracker3 noncommercial risk | 3 L6, 7 V6 · D03/09/27 |
| Alternatives Qt, Slint, iced, winit, Vello, HarfRust, hashbrown/ahash/smallvec, Kache/Mitts/sccache | No selected replacements, some transitive libraries | Compare measured workflows within approved scope, keep foundation zero-dependency | 4 U1–U5, 11 H1/H6 |
| GPL, AGPL or incompatible options | Excluded from linked products | Blender, Krita, KiCad, OpenFOAM, CalculiX, Octave and QGIS as external programs only. Do not import CGAL, Gmsh/TetGen, FFTW3, x264/x265, Xvid, Rubber Band, JUCE, QuadWild, yabridge or Sculta code. User mesh files are data | All · D02/03 |

### 2.7 Full Rust dependency cross-check

The external lock counts are **324 M / 478 J**. The [replacement ledger](REPLACEMENT-PLAN.md#totals) counts 60 direct names and 476 default resolved external packages (453 unique names). The lock also includes `tracy-client` and `tracy-client-sys` separately. The foldout groups every locked external name/version by recorded expression and snapshot. Its entries inherit **I3** for receipt and dependency verification and the consuming track above for behavioral parity. A lock entry alone says nothing about shipping. Recompute normal, build, development, optional and target-specific closures for the selected binaries.

<details>
<summary>Locked package concordance from both Forge Cargo.lock and THIRD_PARTY_NOTICES.md files</summary>

| M / J presence | Recorded license expression | External packages and versions |
|---|---|---|
| Both | (MIT OR Apache-2.0) AND IJG | jpeg-encoder 0.6.1 |
| Both | (MIT OR Apache-2.0) AND Unicode-3.0 | unicode-ident 1.0.27, unicode-properties 0.1.5 |
| Both | 0BSD OR MIT OR Apache-2.0 | adler2 2.0.1 |
| Both | Apache-2.0 | approx 0.5.1, gl_generator 0.14.0, glutin_wgl_sys 0.6.1, khronos_api 3.1.0, nalgebra 0.35.0, nalgebra-macros 0.3.0, parry3d 0.31.1, rapier3d 0.36.1, simba 0.10.2, zopfli 0.8.4 |
| Both | Apache-2.0 / MIT | fnv 1.0.7 |
| Both | Apache-2.0 OR MIT | autocfg 1.5.1, equivalent 1.0.3, indexmap 2.14.2, pin-project-lite 0.2.19, rustc-hash 2.1.4, uuid 1.29.3, zeroize 1.9.2, zeroize_derive 1.5.0 |
| Both | Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT | wasm-encoder 0.262.0, wasmparser 0.228.0, wasmparser 0.262.0 |
| Both | Apache-2.0/MIT | pollster 0.4.0, rustc-hash 1.1.0 |
| Both | BSD-2-Clause OR Apache-2.0 OR MIT | zerocopy 0.8.66, zerocopy-derive 0.8.66 |
| Both | BSD-3-Clause | exr 1.74.3, lebe 0.5.3 |
| Both | CC0-1.0 OR MIT-0 OR Apache-2.0 | constant_time_eq 0.6.2 |
| Both | ISC | libloading 0.8.9 |
| Both | MIT | bytecheck 0.8.3, bytecheck_derive 0.8.3, bytes 1.12.2, cfg_aliases 0.2.2, core_maths 0.1.1, crunchy 0.2.4, derive_more 2.1.1, derive_more-impl 2.1.1, dyn-stack 0.13.2, dyn-stack-macros 0.1.3, equator 0.2.2, equator 0.6.0 |
| Both | MIT | equator-macro 0.2.1, equator-macro 0.6.0, faer 0.24.4, faer-traits 0.24.0, float-cmp 0.10.0, gemm 0.19.0, gemm-c32 0.19.0, gemm-c64 0.19.0, gemm-common 0.19.0, gemm-f16 0.19.0, gemm-f32 0.19.0, gemm-f64 0.19.0 |
| Both | MIT | inflections 1.1.1, interpol 0.2.1, libm 0.2.16, lz4_flex 0.14.2, munge 0.4.7, munge_macro 0.4.7, nano-gemm 0.2.2, nano-gemm-c32 0.2.1, nano-gemm-c64 0.2.1, nano-gemm-codegen 0.2.1, nano-gemm-core 0.2.1, nano-gemm-f32 0.2.1 |
| Both | MIT | nano-gemm-f64 0.2.1, nix 0.32.0, openusd 0.9.0, openusd-build 0.9.0, openusd-schemas 0.9.0, ordered-float 5.5.1, private-gemm-x86 0.1.22, ptr_meta 0.3.2, ptr_meta_derive 0.3.2, pulp 0.22.3, pulp-wasm-simd-flag 0.1.1, qd 0.8.0 |
| Both | MIT | rancor 0.1.3, raw-cpuid 11.6.0, reborrow 0.5.5, redox_syscall 0.5.18, rend 0.5.4, rkyv 0.8.18, rkyv_derive 0.8.18, rustybuzz 0.20.1, simd-adler32 0.3.10, slab 0.4.12, smawk 0.3.3, spin 0.9.9 |
| Both | MIT | strum 0.28.0, strum_macros 0.28.0, sysctl 0.6.0, textwrap 0.16.4, tokio 1.54.1, tree-sitter 0.27.2, tree-sitter-json 0.24.8, tree-sitter-language 0.1.9, tree-sitter-python 0.25.0, tree-sitter-rust 0.24.2, twox-hash 2.1.5, urlencoding 2.1.3 |
| Both | MIT | xml-rs 0.8.29, zip 9.9.0, zmij 1.0.23 |
| Both | MIT OR Apache-2.0 | allocator-api2 0.2.22, android_system_properties 0.1.7, arrayvec 0.7.9, ash 0.38.0+1.3.281, bit_field 0.10.4, bitflags 2.13.2, bumpalo 3.20.4, cc 1.13.0, cfg-if 1.0.5, crc32fast 1.5.6, crossbeam-deque 0.8.8, crossbeam-epoch 0.9.21 |
| Both | MIT OR Apache-2.0 | crossbeam-utils 0.8.23, document-features 0.2.12, downcast-rs 2.0.2, either 1.19.0, ena 0.14.4, fdeflate 0.3.7, find-msvc-tools 0.1.17, flate2 1.1.11, futures-core 0.3.34, futures-task 0.3.34, futures-util 0.3.34, generativity 1.2.1 |
| Both | MIT OR Apache-2.0 | getrandom 0.4.4, glam 0.30.10, glam 0.31.1, glam 0.32.1, glam 0.33.12, glamx 0.3.1, gltf 1.4.1, gltf-derive 1.4.1, gltf-json 1.4.1, half 2.7.1, hash32 0.3.1, hashbrown 0.15.5 |
| Both | MIT OR Apache-2.0 | hashbrown 0.16.1, hashbrown 0.17.2, heapless 0.8.0, heck 0.5.0, hermit-abi 0.5.3, image 0.25.2, itoa 1.0.19, jni-sys 0.3.1, jni-sys 0.4.1, jni-sys-macros 0.4.1, js-sys 0.3.107, lazy_static 1.5.1 |
| Both | MIT OR Apache-2.0 | leb128fmt 0.1.0, libc 0.2.191, litrs 1.1.0, lock_api 0.4.14, log 0.4.35, logos 0.16.2, logos-codegen 0.16.2, logos-derive 0.16.2, meshopt 0.7.0, multiversion 0.8.1, multiversion-macros 0.8.1, num-bigint 0.4.8 |
| Both | MIT OR Apache-2.0 | num-complex 0.4.6, num-derive 0.5.1, num-integer 0.1.47, num-rational 0.4.2, num-traits 0.2.19, num_cpus 1.17.0, once_cell 1.21.4, parking_lot 0.12.5, parking_lot_core 0.9.12, paste 1.0.15, pkg-config 0.3.34, png 0.17.16 |
| Both | MIT OR Apache-2.0 | presser 0.3.1, prettyplease 0.3.0, primal-check 0.3.4, proc-macro2 1.0.107, profiling 1.0.18, profiling-procmacros 1.0.18, quote 1.0.47, range-alloc 0.1.5, rayon-core 1.13.0, regex 1.13.2, regex-automata 0.4.19, regex-lite 0.1.9 |
| Both | MIT OR Apache-2.0 | regex-syntax 0.8.12, renderdoc-sys 1.1.0, robust 1.2.0, rstar 0.13.1, rustc_version 0.4.1, rustfft 6.4.1, rustversion 1.0.23, scopeguard 1.2.0, semver 1.0.28, seq-macro 0.3.6, serde 1.0.229, serde_core 1.0.229 |
| Both | MIT OR Apache-2.0 | serde_derive 1.0.229, serde_json 1.0.157, shlex 2.0.1, simdutf8 0.1.5, smallvec 1.16.6, spade 2.15.1, stable_deref_trait 1.2.1, static_assertions 1.1.0, streaming-iterator 0.1.9, strength_reduce 0.2.4, syn 1.0.109, syn 2.0.119 |
| Both | MIT OR Apache-2.0 | syn 3.0.10, target-features 0.1.6, thiserror 1.0.69, thiserror 2.0.21, thiserror-impl 1.0.69, thiserror-impl 2.0.21, transpose 0.2.3, ttf-parser 0.25.1, typed-path 0.13.0, typenum 1.20.1, unicode-bidi 0.3.18, unicode-script 0.5.9 |
| Both | MIT OR Apache-2.0 | unicode-width 0.2.3, wasm-bindgen 0.2.130, wasm-bindgen-futures 0.4.80, wasm-bindgen-macro 0.2.130, wasm-bindgen-macro-support 0.2.130, wasm-bindgen-shared 0.2.130, web-sys 0.3.107, windows-link 0.2.1, windows-sys 0.61.2, windows-targets 0.52.6, windows_aarch64_gnullvm 0.52.6, windows_aarch64_msvc 0.52.6 |
| Both | MIT OR Apache-2.0 | windows_i686_gnu 0.52.6, windows_i686_gnullvm 0.52.6, windows_i686_msvc 0.52.6, windows_x86_64_gnu 0.52.6, windows_x86_64_gnullvm 0.52.6, windows_x86_64_msvc 0.52.6 |
| Both | MIT OR Apache-2.0 OR LGPL-2.1-or-later | r-efi 7.2.0 |
| Both | MIT OR Apache-2.0 OR Zlib | raw-window-handle 0.6.2, zune-core 0.4.12, zune-inflate 0.2.54, zune-jpeg 0.4.21 |
| Both | MIT OR Zlib OR Apache-2.0 | miniz_oxide 0.8.9, miniz_oxide 0.9.1 |
| Both | MIT/Apache-2.0 | base64 0.13.1, bitflags 1.3.2, defer 0.2.1, enum-as-inner 0.6.1, khronos-egl 6.0.0, matrixmultiply 0.3.11, rawpointer 0.2.1, string-interner 0.19.0, unicode-bidi-mirroring 0.4.0, unicode-ccc 0.4.0, version_check 0.9.5, wasmi 2.0.5 |
| Both | MIT/Apache-2.0 | wasmi_collections 2.0.5, wasmi_core 2.0.5, wasmi_ir 2.0.5 |
| Both | Unlicense OR MIT | aho-corasick 1.1.5, byteorder 1.5.0, byteorder-lite 0.1.0, memchr 2.8.4, termcolor 1.4.1, winapi-util 0.1.11 |
| Both | Unlicense/MIT | same-file 1.0.6, walkdir 2.5.1 |
| Both | Zlib | foldhash 0.1.5, foldhash 0.2.0, slotmap 1.1.1, zlib-rs 0.6.9 |
| Both | Zlib OR Apache-2.0 OR MIT | bytemuck 1.25.2, bytemuck_derive 1.12.1, safe_arch 1.2.0, tinyvec 1.13.3, wide 1.7.1 |
| M only | Apache-2.0 | codespan-reporting 0.11.1, spirv 0.3.0+sdk-1.3.268.0 |
| M only | Apache-2.0 OR MIT | bit-set 0.8.0, bit-vec 0.8.0 |
| M only | CC0-1.0 | hexf-parse 0.2.1 |
| M only | MIT | block 0.1.6, malloc_buf 0.0.6, objc 0.2.7, ordered-float 4.6.0, strum 0.26.3, strum_macros 0.26.4 |
| M only | MIT OR Apache-2.0 | core-foundation 0.9.4, core-foundation-sys 0.8.7, core-graphics-types 0.1.3, gpu-alloc 0.6.2, gpu-alloc-types 0.3.1, gpu-allocator 0.27.0, gpu-descriptor 0.3.2, gpu-descriptor-types 0.2.0, metal 0.31.0, naga 24.0.0, ndk-sys 0.5.0+25.2.9519653, unicode-width 0.1.14 |
| M only | MIT OR Apache-2.0 | unicode-xid 0.2.6, wgpu 24.0.5, wgpu-core 24.0.5, wgpu-hal 24.0.4, wgpu-types 24.0.0, windows 0.58.0, windows-core 0.58.0, windows-implement 0.58.0, windows-interface 0.58.0, windows-result 0.2.0, windows-strings 0.1.0 |
| M only | MIT OR Apache-2.0 OR Zlib | glow 0.16.0 |
| M only | MIT/Apache-2.0 | foreign-types 0.5.0, foreign-types-macros 0.2.4, foreign-types-shared 0.3.1 |
| J only | (MIT OR Apache-2.0 OR Zlib) AND Apache-2.0 | ctt-bc7f 0.7.1 |
| J only | (MIT OR Apache-2.0) AND BSD-3-Clause | tracy-client-sys 0.31.0 |
| J only | Apache-2.0 | basisu 0.1.1, codespan-reporting 0.13.1, spirv 0.4.0+sdk-1.4.341.0, unicode-general-category 1.1.0 |
| J only | Apache-2.0 AND ISC | ring 0.17.14 |
| J only | Apache-2.0 OR GPL-2.0-only | self_cell 1.3.0 |
| J only | Apache-2.0 OR ISC OR MIT | rustls 0.23.49 |
| J only | Apache-2.0 OR MIT | async-channel 2.5.0, async-executor 1.14.1, async-io 2.7.0, async-lock 3.5.0, async-process 2.6.0, async-signal 0.2.15, async-task 4.8.0, atomic-waker 1.1.2, atspi 0.29.0, atspi-common 0.13.0, atspi-proxies 0.13.0, bit-set 0.10.0 |
| J only | Apache-2.0 OR MIT | bit-vec 0.9.1, blocking 1.7.0, color 0.3.3, concurrent-queue 2.5.0, event-listener 5.4.2, event-listener-strategy 0.5.4, fastrand 2.5.0, fearless_simd 1.4.0, fearless_simd_macros 0.1.0, futures-lite 2.7.0, glifo 0.5.0, kurbo 0.13.2 |
| J only | Apache-2.0 OR MIT | linebender_resource_handle 0.1.1, nohash-hasher 0.2.0, parking 2.2.1, peniko 0.6.1, polling 3.12.0, portable-atomic 1.15.0, portable-atomic-util 0.2.8, vello_common 0.4.0, vello_cpu 0.4.0 |
| J only | Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT | linux-raw-sys 0.12.1, rustix 1.1.6, wasi 0.11.1+wasi-snapshot-preview1 |
| J only | BSD-3-Clause | rusty-opus 1.2.2, subtle 2.6.1 |
| J only | ISC | rustls-webpki 0.103.17, untrusted 0.9.0 |
| J only | MIT | block2 0.6.2, dlib 0.5.3, endi 1.1.1, harfrust 0.15.0, luau0-src 0.24.1+luau748, memoffset 0.9.1, mlua 0.12.3, mlua-sys 0.14.0, objc2 0.6.5, objc2-encode 4.1.0, objc2-foundation 0.3.2, phf 0.14.0 |
| J only | MIT | phf_generator 0.14.0, phf_macros 0.14.0, phf_shared 0.14.0, rfd 0.18.0, ruzstd 0.9.1, synstructure 0.14.0, taffy 0.17.0, tracing 0.1.45, tracing-attributes 0.1.32, tracing-core 0.1.37, uds_windows 1.2.1, wayland-sys 0.31.11 |
| J only | MIT | winnow 1.0.5, zbus 5.19.0, zbus-lockstep 0.5.2, zbus-lockstep-macros 0.5.2, zbus_macros 5.19.0, zbus_names 4.3.5, zbus_xml 5.2.1, zcheapstr 1.4.0, zvariant 5.15.1, zvariant_derive 5.15.1, zvariant_utils 4.2.0 |
| J only | MIT OR Apache-2.0 | accesskit 0.25.2, accesskit_atspi_common 0.21.2, accesskit_consumer 0.39.3, accesskit_unix 0.24.2, accesskit_windows 0.35.3, ahash 0.8.17, async-broadcast 0.7.2, async-recursion 1.2.0, async-trait 0.1.92, bstr 1.14.0, chacha20 0.10.2, corosensei 0.3.4 |
| J only | MIT OR Apache-2.0 | cpufeatures 0.3.2, ecolor 0.38.1, egui 0.38.1, egui-wgpu 0.38.1, egui_tiles 0.19.0, emath 0.38.1, enumflags2 0.7.12, enumflags2_derive 0.7.12, enumn 0.1.14, epaint 0.38.1, errno 0.3.15, euclid 0.22.14 |
| J only | MIT OR Apache-2.0 | font-types 0.12.7, futures-io 0.3.34, futures-macro 0.3.34, getrandom 0.2.17, gpu-allocator 0.28.0, hex 0.4.3, itertools 0.15.0, jobserver 0.1.36, naga 30.0.2, naga-types 30.0.2, ndk-sys 0.6.0+11769913, ordered-stream 0.2.1 |
| J only | MIT OR Apache-2.0 | percent-encoding 2.3.2, piper 0.2.5, pollster 1.0.3, polycool 0.4.0, proc-macro-crate 3.5.0, quinn-proto 0.11.19, rand 0.10.5, rand_core 0.10.1, rand_pcg 0.10.3, raw-window-metal 1.1.0, rayon 1.12.0, read-fonts 0.46.0 |
| J only | MIT OR Apache-2.0 | rustls-pki-types 1.16.0, serde_repr 0.1.21, signal-hook-registry 1.4.9, siphasher 1.0.6, skrifa 0.49.0, tempfile 3.27.0, toml_datetime 1.1.3+spec-1.1.0, toml_edit 0.25.22+spec-1.1.0, toml_parser 1.1.7+spec-1.1.0, tracy-client 0.19.1, unicode-segmentation 1.14.0, web-time 1.1.0 |
| J only | MIT OR Apache-2.0 | wgpu 30.0.2, wgpu-core 30.0.2, wgpu-core-deps-apple 30.0.2, wgpu-core-deps-emscripten 30.0.2, wgpu-core-deps-windows-linux-android 30.0.2, wgpu-hal 30.0.2, wgpu-naga-bridge 30.0.2, wgpu-types 30.0.2, windows 0.62.2, windows-collections 0.3.2, windows-core 0.62.2, windows-future 0.3.2 |
| J only | MIT OR Apache-2.0 | windows-implement 0.60.2, windows-interface 0.59.3, windows-link 0.101.0, windows-numerics 0.3.1, windows-result 0.4.1, windows-strings 0.5.1, windows-sys 0.101.0, windows-sys 0.52.0, windows-sys 0.59.0, windows-threading 0.2.1 |
| J only | MIT OR Apache-2.0 OR Zlib | glow 0.17.0, lru-slab 0.1.3 |
| J only | MIT OR Unlicense | ufbx 0.11.8 |
| J only | MIT/Apache-2.0 | guillotiere 0.7.0, type-map 0.5.1 |
| J only | MPL-2.0 | symphonia 0.6.1, symphonia-bundle-flac 0.6.1, symphonia-bundle-mp3 0.6.1, symphonia-codec-vorbis 0.6.1, symphonia-common 0.6.1, symphonia-core 0.6.1, symphonia-format-ogg 0.6.1, symphonia-metadata 0.6.1 |
| J only | Unicode-3.0 | yoke 0.8.4, yoke-derive 0.8.4, zerofrom 0.1.8, zerofrom-derive 0.1.8 |
| J only | Zlib OR Apache-2.0 OR MIT | dispatch2 0.3.1, objc2-app-kit 0.3.2, objc2-core-foundation 0.3.2, objc2-core-graphics 0.3.2, objc2-io-surface 0.3.2, objc2-metal 0.3.2, objc2-quartz-core 0.3.2, objc2-uniform-type-identifiers 0.3.2 |
| J only | Zlib OR MIT OR Apache-2.0 | maybe-dangling 0.1.2 |

</details>

<a id="plans"></a>
## 3. Reconciliation with Existing Plans

### One scope, two distinct kinds of work

[PARITY_ROADMAP.md](../../docs/PARITY_ROADMAP.md) supplies the target products, six completion steps and identifiers. [ROADMAP.md](../../ROADMAP.md) remains the status ledger. Use §4 for dispatch. The [production guide](../../../../../review/backlog-wave/ASTRA63-PERSISTENT-PRODUCTION-GUIDE.md) §§5–6 supplies failure cases and release journeys, §8 the cards, §9 the verification depth, and §11 the ownership graph. Product parity does not automatically qualify a release. The production guide's first pilot does not reduce parity scope.

| Phase | Primary nodes counted once | Count | Change from the earlier order |
|---|---|---:|---|
| 0 | No new node | 0 | Pull verification for 0.1/0.9 forward |
| 1 | 2.5, 3.5 | 2 | Move film from 6 alongside real-time, including material and denoiser tests |
| 2 | 1.2, 2.6, 3.1, 4.1 | 4 | Physics closure first, then the dependency decision and the full game |
| 3 | 0.8, 4.2, 5.1, 5.3 | 4 | Use the working command table, screens, catalogue and agent |
| 4 | 1.1, 1.3, 1.4, 1.5, 1.6, 5.4 | 6 | Freeze page interfaces early. Final shell verdict follows actual migrations |
| 5 | 0.6, 1.7, 2.1, 2.2, 3.7, 3.8, 4.4 | 7 | Pull UV and display-color prerequisites forward |
| 6 | 3.2, 3.3, 3.4 | 3 | Separate real-time physics from advanced empirical research |
| 7 | 1.8, 1.9, 1.11, 3.15, 3.16, 3.17, 4.6 | 7 | SDK truth before delivery, reuse film and GPU work |
| 8 | 1.10, 2.7, 3.18, 4.7 | 4 | Record physical evidence independently of game playback |
| 9 | 2.3, 2.4, 3.6, 3.9, 4.3, 5.2 | 6 | Reuse existing mesh and UV work, finish authoring and live link |
| 10 | 2.8–2.10, 3.10–3.14, 3.19–3.26, 4.5, 4.8–4.11 | 21 | Parallel CAD, solvers, EDA, GIS and Dev, each with its own user proof |
| 11 | 0.1–0.5, 0.7, 0.9 | 7 | Start enablers on demand and verify their cost in product workloads |
| **Total** | **All audited nodes** | **71** | New surfaces are assigned to their consumers |

### Translate the old graph before assigning a card

`guide:Wnn` means a guide wave. `linux/wnn/...` identifies historical implementation branches. The two schedules diverge particularly from 32 onward. The guide has **305 cards, 580 direct edges, 539 distinct paths** on M. The path ending in `W38-support` takes 238 cards including 74 contingent, with 67 other jobs across 25 optional endpoints. Those counts describe a graph, not a backlog of 305 unbuilt features. Its 14-step internal and 21-step conditional release chains measure precedence only.

For each applicable card, look up `owns`, `creates`, `depends_on` and inherited `decisions`. Compare the implementation, moved paths, acceptance test and actual execution at the selected SHA. Classify it as **present and witnessed**, **present but unverified**, **missing**, **superseded** or **held**. Give only the missing behavior or evidence to the matching track. Carry prior blockers through the dependency closure. Recheck descendants when an interface changes. The card counts below sum to 305.

| Guide wave | Cards | Disposition on the new plan |
|---|---:|---|
| 22 | 20 | I0/I1 validate original protection, recovery, inert open, board, restore, undo and IDs on J. Preserve `W22-repro` as a negative reference only |
| 23 | 27 | I1/L1 audit publication, lineage, preflight and 13 bridge repairs, including rollback faults |
| 24 | 19 | L6/K5 verify access, provider cache, workflow replay, real kernel and command authority |
| 25 | 17 | L1/U3 check cancellation, jobs, stale completions and project switch under load. Trace `W25-moviejobs`, `W25-cadjobs`, `W25-checkpoints` and `W25-palette` through later commits before assigning any old open item |
| 26 | 13 | T1/T2/L6/A2 verify rename, execution trust, graph, generator and staging on actual documents |
| 27 | 13 | V3/V5/M1/M3 recheck timeline clock, EDL source-in, takes and stems before new controls |
| 28 | 16 | R7/R8/A3/K2 reuse `W28-renderproof` and `W28-disposition`, revisit D22/D23 explicitly |
| 29 | 16 | C1–C6/E1/N2 test current-part export, undo, beam and voxel claims and fab data |
| 30 | 18 | B4/G6/G9/Z4/S3 verify continuation, Habit, manifest privacy, elevation and race evidence |
| 31 | 13 | I0/I1 and H6 reuse integration cases and refresh paths to consolidated test targets. Check outstanding review and documentation deltas |
| 32 | 11 | L1/L3 apply the recorded storage direction, verify song, tiles, geometry, linked media, copies, transfer and restart |
| 33 | 13 | U1/U2/M1 map ports, A→B, separate C, D/drop, E/F and dialogs to `UiWindow`, `rfd` and SDL already in J |
| 34 | 12 | I2/I3/I5 refresh cost, SDK, staged LGPL media and GPL CI fallback removal, lint, PR, prefix, inventory, nightlies, trust and loaders once |
| 35 | 40 | H5 optional grammar and bridge pilots only. Preserve independent B/C/D/X/Y and F/G approvals. No cleanup prerequisite |
| 36 | 13 | I1/I2/I6 and H6 combine platform, journeys and OS evidence. Rebase preview, fixproof and merge on actual tip |
| 37 | 22 | H6 held installation rehearsal. Re-scope `W37-rays` to the selected film backend. No recreation of the deleted J loader |
| 38 | 22 | H6 held freeze, independent rebuild, installation, recovery, service and publication. Obtain separate authority for actual cut |

**Evidence corrections.** [W22-STATE](../../../../../review/backlog-wave/W22-STATE.md) is chronological. Respect its later full Linux and native Windows direction, separately provisioned SDKs, held distribution and opt-in `.bsproject` with legacy readers and relative deduplicated members. D07 still covers limits, retention and compatibility. The W22 proposal for an aggregate decoded-size cap across small documents (~1.3 GB possible) remains a D07/D28 decision. Linux runs sharing `build/W26-studio` or `W22-repro` before isolation are unproven. Hosted Windows results on older commits still belong to those commits.

- `bd994d50` privacy, `c2f192ad` inert open, `8d82f5f2` board, `02f18faf` recovery, `a88d2412` restore, `ca641e1c` shader, `3b14fa26` and `8c954aec` storage are all J ancestors. The W22 risk on M is real. J's `host/desktop-studio/src/app/package.rs::capture_game_session` starts from defaults, both launchers pass `--play` and `tests/project/package_privacy.rs` exists. Bare `--manifest` still checks a few frames. Test both routes independently. Do not assign a second blanket privacy rewrite.
- Rerun the W30 continuation, malformed-manifest, highest-retired-ID and equal-tick controls on J. Check queued DAW destination protection, pinned movie handles, authored dimensions and overwrite refusals across interruption. Validate the W31 camera and HUD evidence against actual v2 gameplay. A 720p frame-only trace cannot establish RT4.
- The surveys identify drafts #259–264 and trains through W31. Verify actual heads, outstanding fixes and dispositions before any consolidation. `be917c85` is the single W31-verify merge absent by ID. Both parents `67e5023b` and `438a47df` are ancestors of J. Compare the merged behavior before concluding a change is missing. No automatic replay or branch cleanup.
- [Idea's correction](../../../../../review/parity-roadmap/inputs/IDEA-FINDINGS-2027-01-01.md) supersedes the [Dec 19 modelling draft](../../../../../review/parity-roadmap/inputs/forge-agent-modeling-surface.md). Phases 1–4D and IW3–IW8 already produced `host/agent-model` on M. Test its current five-tool surface, including `asset_gen`. Do not scaffold the four-tool proposal again. Optional glTF and new modelling verbs follow kernel work.
- [The license-free plan](../../../../../review/license-free-plan.md) gives the receipt and source checklist. Its 100+ engineer-year estimate for wholesale SDK replacement explains the wrap-first strategy for OCCT, USD, color, GIS and codecs. Respect Dec 30's own-engine investments and use the new priority order here. Extend that plan to Windows companions, Symphonia, vendored C++, fonts and game data. Do not carry its older runtime Embree assumption into J.

<a id="waves"></a>
## 4. Phased Roadmap & Parallel Wave Plan

[0 Integration](#p0) · [1 Renderer](#p1) · [2 Game and physics](#p2) · [3 Authoring](#p3) · [4 UI](#p4) · [5 Art](#p5) · [6 Simulation](#p6) · [7 Media](#p7) · [8 Audio](#p8) · [9 DCC](#p9) · [10 Engineering, Geo and Dev](#p10) · [11 Foundations](#p11)

**Replacement work runs alongside the product phases.** The [component ledger and gates](REPLACEMENT-PLAN.md#gate) assign each borrowed component to existing track owners. The lanes below add no new track count or automatic approval. Rights containment starts immediately. Renderer qualification still gets first use of shared timing hardware, followed by physics and game.

| Lane | Parallel work in §4 | Handoff and evidence |
|---|---|---|
| [RW0 · Legal and CI](REPLACEMENT-PLAN.md#rw0) | Wave 0 I0/I3 stop Kitchen acquisition and cache exposure. In parallel, I2/I5 repair staged media probes, I1 enumerates coverage, I4 prepares lawful references and K3 authors original fixtures. | Protect provisioning before dispatch. Keep both OS suites complete. I6 reviews one recoverable candidate with the [Embree audit](DECISIONS-2027-01-01.md#embree-audit). |
| [RW1 · High-risk, LGPL and MPL](REPLACEMENT-PLAN.md#rw1) | Start V1–V3 media builds, G8/M4 audio ingestion and C1/Z2 reduced SDKs after I3. Phase 1 R5/R10/F1/F4 qualifies owned successors. Phase 2 B0–B5 can prepare independent comparisons at the same time. | Migrate callers and rerun real files and driver cases. R12, B5 and X1–X9 still control retirement. Keep every comparator through its proof. |
| [RW2 · Engine, media and UI](REPLACEMENT-PLAN.md#rw2) | R9/G1/H2 publish shared contracts. G4/G7 and Phases 3–6 cover clips, layout, storage, textures and simulation. Phases 7–9 own color, audio, approved codecs and scene subsets. Phase 10 starts analytic CAD research and common overlay work. | Require compatibility, differential fuzzing, timings and independent product proof per route. Share interfaces through core and platform. |
| [RW3 · Long tail](REPLACEMENT-PLAN.md#rw3) | After measured need, revisit Phase 4 toolkit, persistent formats, Phase 9 advanced USD and Phase 10 exact CAD. Phase 11 H5/H6 rechecks consumers, supply chain, installation and recovery. | Preserve functioning providers until feature and user migration. Recount direct, transitive, native and packaged dependencies separately. |

### Dispatch notation

Each row is a deliverable with one writer and an independent reviewer. Wave labels group ready work. **A listed predecessor is a real prerequisite to the corresponding result.** Contracts, recorded inputs and non-overlapping subcases can start sooner. `J` permits baseline work on the exact candidate. `Base` means I6's reviewed integration result for product closure. Work tested on a trial tip must be repeated on that base where affected. Section 7 choices apply even if a cell lists only technical predecessors.

Paths use `C/=core/`, `P/=platform/`, `D/=domains/`, `G/=domains/game/`, `W/=domains/game/game-runtime/src/world/`, `H/=host/desktop-studio/src/`, `U/=host/studio/src/`, `R/=platform/gpu/src/scene/`, `Q/=platform/gpu/shaders/scene/` and `F/=domains/render/path-tracer/`. Braces denote siblings. A `+` before a path or test means proposed. Named file exceptions override a broader crate claim. A page name after `+U/pages/` is a proposed module, conditional on the toolkit decision. Common roots, registration and manifest edits transfer to one integrator in §5.

`T(pkg …)` means `cargo test --locked --offline -p pkg` with one `-p` per package. `E(pkg/example)` means `cargo run --locked --offline --release -p pkg --example example` followed by `--` and the arguments in its source header where required. `DX(group)` means `cargo test --locked --offline -p desktop-studio --test group` on J. Read each example's argument parser or its documented recipe for input paths and limits when the header is incomplete. These are command templates under the build coordination in §5. `+` cases need implementation before use. Every exit includes the relevant two-OS, negative-control and review evidence in §6. **All new numbers and proposed gates are recommendations for Lazlo under D06/D28.** Existing test thresholds stand.

| Route | Writer → mandatory different-family reviewer | Assignment |
|---|---|---|
| OH | Claude Opus 5.6 `--effort high` → Gemini Neon high | Complex algorithms, state, wiring |
| NH | Gemini Neon high → Claude Opus 5.6 `--effort high` | Independent subsystem and difficult integration |
| OM | Claude Opus 5.6 `--effort medium` → Gemini Neon high | Bounded heavy implementation or migration |
| NX | Gemini Neon high → Claude Opus 5.6 `--effort xhigh` | High-risk evidence, default switches, deletion or architecture audit |
| OX | Claude Opus 5.6 `--effort xhigh` → Gemini Neon high | Deep review design or unresolved cross-domain analysis |
| SH | Claude Sonnet 5.6 medium → Gemini Helium medium | Fixtures, inventory and bounded checks |
| SN | Claude Sonnet 5.6 high → Gemini Neon high | Sensitive fixtures or measured comparisons |
| HS | Gemini Helium medium → Claude Sonnet 5.6 high | Isolated light test and data work |
| NM | Gemini Neon medium → Claude Sonnet 5.6 high | Bounded adapters, scripts and measurements |

The last column combines route and estimated engineer-weeks. `1–2` is a range, `+` an open upper tail. An approval wait, lab access or reference purchase adds elapsed time. No author reviews their own changes. A reviewer who writes a fix becomes a writer and needs another opposite-family reviewer for that diff.

<a id="p0"></a>
### Wave 0 · Integration and verification foundation

[RW0](REPLACEMENT-PLAN.md#rw0) starts here. Prevent automatic Kitchen acquisition and broad cache restoration before running affected workflows. Correct both bare crash probes together with removal of the GPL Windows media tool. A missing reference must remain visible in the results.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 0a I0 | Read-only Git, guide and `B/build/W39-join` inventory | Pin M/J/S, compare tips and approved scopes, map guide moves, identify every embedded removal and only-copy script | `git rev-list --left-right --count origin/main...origin/linux/w39/join`, `git diff --name-status`, §3 | J | SN 1 |
| 0a I1 | Linux execution, `+B/scripts/parity/cases.py` and coverage reporting | Enumerate members, tests and early returns. After RW0 provisioning, run complete workspace, replay W22 controls, include all Desktop groups and real display separately | §6 baseline, `DX(project)`, `DX(live)`, `DX(cad)`, `DX(sim)` | I0, D28 for new tool | NH 2–4 |
| 0a I2 | CI observations and Windows run evidence only | After RW0 containment, isolate M red, check unchanged assertion on J and expose later failures in order. Record job cost and runtime | §6 nightly dispatch, `T(adaptive-render)`, `renderer_parity` | I0, D05 spend | NM 1–2 |
| 0a I3 | Both notices, `B/scripts/{check_licenses,linux_notices}.py`, native receipts | Stop Kitchen auto-fetch and cache exposure first. Produce SHA-specific normal/dev/vendor and OS file inventories. Identify unavailable library, unsupported codec and stale pins | `cargo tree`, `python3 -I -B scripts/native_deps.py verify-manifest`, §7 checklist | I0, D03/28 for changes | NX 2–4 |
| 0a I4 | Reference receipts, `+B/scripts/parity/{images,bench}.py` | Secure approved inputs, diff images without rounding, compare alternate runs, report missing references and deliberate failures | Khronos and physics dry comparisons §6, wrong-size and missing-engine controls | I0, I1 schema, D28 | SN 2–4 |
| 0b I5 | Forge workflows, `scripts/check_native_suites.py`, B workflow and `B/scripts/forge_pin_sync.py` | Match CI to J, derive targets, time disjoint Windows shards now and preserve all existing checks. Native Linux and Windows plus rehearsals. Separate formatting decision | Compare discovered/executed lists and missing-SDK negative on both systems | I1–I3, D05/28 | NH 2–5 |
| 0b I6 | Train integration and shared roots only, no independent feature edits | Submit one J-based candidate, embedded changes, regressions, disposition and rollback. With approval land reviewed digest, refresh root pin through I5, rerun impacted cases | Diff against approved tree, full §6 proof, layer and package graph | I1–I3, I5 or approved equivalent evidence, Lazlo | NX 1–3 |

**Wave exit.** Present the exact tested J-based candidate, recovered coverage, migration record, rollback to M and prior B pin for one approved non-fast-forward merge. Test `ca641e1c` independently on M now. If landed first, recompute ancestry and rerun the combined tree. Keep the original one-channel assertion. Hold any unapproved embedded loss. Keep S independent and formatting in its own later change.

<a id="p1"></a>
### Phase 1 · Renderer parity and old renderer retirement FIRST

**Starting point.** A already drives the game and `forge-studio`. Desktop still presents D. The target includes huge scenes, many moving shadowed lights, live indirect light, reflection, motion quality, film and cross-host material correctness. Test the current M/J paths first. Build missing features behind A's interfaces. Each item below stays open until the relevant measurements pass. DN qualifies the selected product path. If OIDN remains the default, outstanding own-net work blocks X5, independently of the R12 decision on the current renderer.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 1a R0 | Capture outputs, timing walks and review sets outside source | Re-establish both Khronos modes, independent paired pictures and frame distributions at J, then Base. Freeze scene/driver/camera and comparator | RT1–RT4 in §6, `E(gpu/khronos_fidelity)` | I0, I4 for scoring, D01/06 for verdict | SN 1–2 |
| 1a R9 | `R/{renderer,mod,pipelines,timing}.rs`, `Q/{model,light,globals}.wgsl` | Integrate small parameter and pass contracts, track shader cost, hook shared scheduler without feature regressions | `T(gpu)`, `E(gpu/scene_cost)` and full scene deltas after each join | R0, publish interface to G1 | OH 3–6 |
| 1b R1 | `C/scene/src/gltf*.rs`, `R/{model,models,graphs}.rs`, `Q/{material,graph}.wgsl` | Fix normals, vertex colors, rough-metal, glass, transmission and environment misses. Add dispersion, punctual lights, graph nesting, plant/ground nodes. Name unsupported encodings | RT1/2, `E(scene/gltf_roundtrip)`, `E(gpu/scene_materials)` | R0, R9 interface, D13 | NH 4–8 |
| 1b R2 | `R/bounce/` except `glance.rs,outlook.rs`, `R/{cover,light}.rs` | Improve shade, contact and moving/skinned emitters across three probe scales. Hall and room error ≤5/255, verify leakage and temporal settling | `P/gpu/tests/scene/bounce.rs` under `T(gpu)`, +hall path-tracer pair | R0, R9 interface | OH 6–12 |
| 1b R3 | `R/{temporal,edges}.rs`, `Q/upscale.wgsl` | Preserve wires, foliage and silhouettes during pan, disocclusion, wind and cuts. Match FSR 2 error and flicker at identical input sizes and examine TSR strengths | `E(gpu/smoothing)`, +temporal sequence comparison | R0, approved reference | NH 3–6 |
| 1b R5 | `R/{pieces,hiding,loading,keep,texture,sizes}.rs`, `P/picture-blocks` | Add bounded geometry pages and texture tiles, smooth LOD/mips, cull plants, skinned pieces, terrain and shadow draws. Maintain silhouette through eviction | `E(gpu/mixed_geometry)`, `E(gpu/model_levels)`, `E(picture-blocks/blocks_bench)`, RT4 | R0, R9 contract | OH 7–14 |
| 1b R7 | `H/{lib,viewport,live_viewport,adaptive_render_bridge}.rs` and `H/app/frame*` | Route Desktop terrain, imports, CAD and sculpt through A, preserve picking, overlays, AOV and background behavior. Recover failed frame without stale state | `DX(art)`, `DX(cad)`, `DX(sim)`, +same-camera game/Studio/Desktop captures | R0, R9 contract, D18/29 where needed | NH 8–16 |
| 1b R8 | `P/gpu/tests/scene/` new reference cases, `+P/gpu/examples/capture_swatch.rs`, +neutral fixtures, `F/tests/path_tracer.rs`, `F/examples/acceptance.rs` and fixture consumers §7 | Port B checks, capture A's real `capture_v1` swatches, retain distinct seed test as judge control. Cover missing captures and both blend APIs | `T(render gpu path-tracer)`, MP1 and consumer compilation | R0, D23 for moves | OH 3–6 |
| 1c R4 | `R/bounce/{glance,outlook}.rs`, `R/mirrors.rs`, `Q/glance*.wgsl` | Include off-screen figures, grass, ground and graph materials, rough reflections, thin glass. Relative error ≤10% through roughness 0.3 | `tests/scene/{glances,mirrors}.rs`, +figures and roughness sweep | R2 ray interface, R1 material contract | OM 3–6 |
| 1c R6 | `R/{lamps,glows,plants,grass,mist,clouds,sky,grade}.rs`, `Q/{lamps,grass,clouds}.wgsl` | Profile 512 lights and night hot spots. Improve lamp contact and cached shadow coverage, dense foliage, altitude/cloud depth, scattering and HDR display. Meet RT3/4 per feature, log shadow map limits | `E(gpu/wood_view)`, `T(gpu)`, +lamp and HDR walks | R2/R3 interfaces, V4 color contract | OH 6–12 |
| 1c R10 | `C/adaptive-geom` on S candidate, `R/{levels,cuts}.rs` | Compare original and own simplifier on same full meshes, remove visible jumps and speed regressions or present exact exceptions. No switch yet | `simplify_yardstick` on S, `E(adaptive-geom/meshopt_bench)` on J, §6 LOD matrix | R5 stable, I4 | NH 2–6 |
| 1c R11 | `G/game-runtime/examples/{foundry,wood,night_watch}` authored scene variants | Address plain surfaces, empty views and crude figures in a distinct content arm, preserve fixed renderer control scenes | Fixed old/new content × renderer captures and independent play review | R0, rights | SH 2–4 |
| 1d R12 | Read-only integration verdict for 2.5 and 3.5 | Recheck all professional feature rows, hosts, negatives, equal-time pictures and budget on Base. State remaining differences and decision scope per renderer | RT1–RT4, MP1, FT1–3 and DN, Linux and real Windows | R1–R11, F4 evaluation, F5, Base | OX 1–3 |

**Film runs alongside the first renderer wave.** A clean denoiser switch is separate from parity of the selected film product. Keep OIDN as the measured product default unless Lazlo chooses otherwise. Use a common sparse-data interface for F2, S4 and K4. Avoid an accidental dependency from render to physics.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 1a F0 | `+F/examples/cycles_compare.rs` and scene definitions | Pin shared geometry, lights, camera, time, samples, color and held-out references. Equal-time error measured against converged truth | FT1, `E(path-tracer/pt_bench)` and external Blender | I0/I4, approved inputs | SN 2–4 |
| 1b F1 | `F/src/{tree,tree_build,tree_accel}.rs` | Reduce careful construction toward ≤2× Embree. Keep combined tree and tracing no slower and image differences within reference seed noise | `E(path-tracer/tracing)`, FT2 | F0, external Embree | OH 3–6 |
| 1b F2 | `F/src/{integrator,material,light_tree,scene}.rs`, `P/gpu/src/{compute_rt,ray_query}.rs` and compute shaders | Add owned sparse-grid volumes, transmittance, shadowing, light linking and path guiding. Pass analytic medium and equal-time Cycles, CPU/GPU and ray fallback | `T(path-tracer gpu)`, FT1/3 | F0, shared grid contract | OH 8–16 |
| 1b F4 | `F/training`, `F/examples/cleaning.rs`, `P/mediaio/src/clean_*`, `P/gpu/src/clean_net.rs` | Freeze unseen scenes before training, improve deep shade, hair and glass, score every sample and time memory. Keep selectable paths | `E(path-tracer/cleaning)`, DN | I4, OIDN weights and training rights | NH 6–12 |
| 1c F3 | F1/F2 files by transfer, film camera | Add shutter motion and displacement to acceleration, bounds and ray paths. Match moving edge and displaced sphere, no clipping | +analytic motion and displacement, FT1–3 | F1 and F2 complete | OH 6–12 |
| 1c F5 | `F/src/{usd_rt,sampling,studio}.rs`, `D/render/studio-render`, `H/live_viewport.rs` after R7 | Bring adaptive stopping to film, interactive full-size preview, checkpoints, resume, Cryptomatte and EXR/AOV fidelity. Resume agrees with uninterrupted render | `T(path-tracer studio-render)`, `DX(art)`, +independent EXR read and FT1 | F3, R7 handoff, R8, D24 if parser changes | NH 4–8 |

**Wave 1e · CODE DELETION GATED ON LAZLO'S APPROVAL.** Each row below is held. R12 precedes destructive work. Send separate lists for each path even within a row. Stage ports and independent oracles additively first. Denied or deferred removals stay visible as retained code. A decision to keep a dependency can leave the replacement track open alongside a verified product.

| ID | Exclusive scope after transfer | Conditional exit | Witness after each approved change | Needs | Route · weeks |
|---|---|---|---|---|---|
| X1 | B, `gltf` consumer and associated manifests | Remove exactly approved renderer fork scope after every file client moves | `cargo tree`, source path search, ported goldens, MP1 and Desktop/Studio/game suites | R12, deletion list §7 X1 | NX 1–2 |
| X2 | C GPU portion and D, separate changes | Remove C only once independent D checks exist or D is gone. Remove D only after every viewport moves. Keep CPU helpers | Instancing, Hi-Z, cut selection, game and both hosts on both adapters | R12, X1 disposition, two approvals | NX 2–4 |
| X3 | E and individually identified F paths | Retire only where GPU-less, smoke, agent and manifest support have accepted successors | `T(game-runtime agent-model)`, `DX(game)`, no-adapter tests | R12, D14, approval per fallback | OH 1–3 |
| X4 | Broadsword root Embree recipe/config/SDK remnants | Retire approved unused plumbing, retain test-only reference outside runtime and attribution | FT2 with reference present, normal launch without it | R12, I6, separate approval | OM 1–2 |
| X5 | OIDN default, loader and bundle separately | Change only approved default after DN. Remove approved loader/package only after consumer migration | DN CPU/GPU and absent-SDK, video and film comparisons | R12, F4, two decisions | NX 1–2 |
| X6 | S merge, conflicts and meshopt runtime, later dev closure | Integrate approved switch with exact removals. Recheck J versus S data, test-only removal is another decision | LOD matrix, `T(adaptive-geom gpu game-runtime)`, dependency graph | R12, R10, switch and deletion approvals | NX 1–3 |

If X5 or X6 changes the measured product, rerun the affected R12 sections before accepting the new baseline. Phase 1's verdict and the disposition of each legacy path are separate entries.

<a id="p2"></a>
### Phase 2 · Game engine and physics SECOND

**Start with the existing bodies engine.** Preserve its deterministic math, credited design, ten joint families, eight-wide constraint work, standing-body sleep and `game-physics` interface. J already routes crash debris, game physics and general rigid bodies through it. This work qualifies and improves that engine.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 2a B0 | `P/game-physics/bench` and reference inputs | Freeze engine flags, scenes, load, binary hashes and common judge, archive replay inputs. Surface partial steps and missing rows | PH1–PH4 in §6, full matrix on J | I0/I4 | SN 1–2 |
| 2a B1 | `P/bodies/src/{solver,collide,refresh,world}/` and `P/bodies/src/{refresh,world,graph,team,step}.rs` | Reduce rain collision time, ragdoll p99, pile and hull RSS. Preserve single-body rest, precision and blast energy | `E(bodies/stirred)`, PH2/3, `E(destruction-kit/scene_bench)` | B0 | OH 3–6 |
| 2a B2 | `P/bodies/src/{sweep,cast,contact,manifold}.rs` and `surface/`, `tests/all/spin.rs` | Bound fast spin and sub-3-mm failures, retain joint limits, report supported scale. No persistent tunnelling or explosions | 9,000 throws, `E(bodies/fuzz) -- all 10000`, PH2 | B0 | NH 3–6 |
| 2a B3 | `C/mesh-kernel/src/{tree,convex,spatial}.rs`, spatial tests and `examples/mesh_queries.rs` | Compare rays, distance, nearest, convex, boxes and degeneracy to independent brute force plus Parry, including loose triangles | `T(mesh-kernel)`, `E(mesh-kernel/mesh_queries)`, PH4 | B0 | OH 2–4 |
| 2a B4 | `D/physics/rigid-body`, `P/game-physics/src` and tests, `G/game-runtime/src/physics.rs`, `W/{bodies,vehicles,joints,rides}.rs` | Verify actual Bodies as well as oracle, v1 kinematic compatibility and earlier saves, CCD, stairs, ragdolls, motors, contacts and water. Compare wheel sweep vs raycast, slopes, trailers and Jolt vehicle | `T(rigid-body bodies game-physics crash-sim)`, `replay_probe` and PH1–3 | B0, D14/27 for expanded vehicle or v1 behavior | NH 3–6 |
| 2b B5 | Independent evidence, frozen external comparators | Sign or return exact failures for 3.1 and mesh query replacement. Move dev-only comparison capability outside the deletion scope first | PH1–4 on Base and both OSes, game and crash regressions | B1–B4, Base, R12 priority | OX 1–2 |
| 2c X7 | `Cargo.toml`, affected member manifests, `Cargo.lock`, Rapier/Parry adapters and dependent test references | **CODE DELETION GATED ON LAZLO'S APPROVAL**. Retire only approved Rapier/Parry references after B5. No missing oracle, public test or dependency residue | §7 X7, full graph, PH1–4 external rerun and consumer suites | B5, written approval covering each library | NX 1–2 |

**Wave 2d–e · deliver the game.** Start independent cases during 1b and 2a where they fit. G9 uses the accepted physics configuration and records X7's actual disposition. An unresolved deletion never masquerades as completed.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 2d G1 | `+P/gpu/src/{graph,memory}.rs`, `P/gpu/src/{pipelines,render_surface}.rs` | Schedule render, compute, image, sim and UI on one device, barriers, transient reuse and VRAM accounting. Compare aliased vs unaliased, aim ≥25% peak reduction | `E(gpu/parity)` and +mixed-frame soak, DX12/Vulkan, device loss | R9 interface, D22 | OH 5–9 |
| 2d G2 | `P/navigation`, `W/walk*` | Coarse Surveyor links around moving bodies, TileStore invalidation, platforms, radius and swimming/flying paths. ≥98% coverage, 0/13k deadlocks, build ≤0.6× same-thread Recast | `E(navigation/yardstick)`, `E(navigation/nav_bench)`, `E(game-runtime/walk_bench)` | J, B4 platform contract | NH 3–6 |
| 2d G3 | `P/{game-script,script-check}`, `G/script-screen`, `G/game-runtime/examples/debugger_bench.rs` | Reconcile unknown fields, typed tools, stepping, watches, hot reload and profiler. Keep sandbox and deterministic budgets. 1k scripted entities <4 ms | `T(game-script script-check script-screen)` with debugger, `tests/together.rs`, `E(game-runtime/debugger_bench)` | J, D09/21 | OM 3–5 |
| 2d G4 | `P/{animation-core,clip-pack}`, `G/graph-screen`, `W/limp*`, `R/figures.rs` after R2 | Edit searches and warps, implement GPU deformation and grasp, preserve 277→35 MB test within 0.1 mm. Blender joints ≤0.5 mm, foot drift ≤2 mm, 100 actors <4 ms | `E(animation-core/character_blend)`, `T(clip-pack graph-screen)`, +slope and Blender cases | R2/G1 interfaces, B4 | OH 5–9 |
| 2d G5 | `P/game-net`, `W/net/`, `G/game-runtime/src/replication.rs` | Real LAN and WAN, simultaneous push, debris and articulated prediction, last-ID despawn/late join. Opt-in LAN discovery and direct dedicated/listen servers. Defer relay, host migration and voice. 64 players at 30 Hz <8 ms server step, average car error ≤10 cm | `E(game-runtime/net_bench)`, `T(game-net game-runtime)`, physical two-PC and 100 ms/5% loss | J, B4, D09/27 | NH 4–9 |
| 2d G6 | `W/{package,project,saves,stream,far}.rs`, `G/game-runtime/src/manifest.rs`, `H/app/package*` | Reconcile v1, v2 and Habit launch/transfer, immutable staged exports, streaming hitches, textured HLOD, large-coordinate precision and unloaded collisions. No unrelated bytes or overwritten edits | `DX(project)`, `E(game-runtime/stream_bench)`, save/rejoin/relocate on new account | I1, R5, D07/08/14 | OH 5–9 |
| 2d G7 | `W/{window,input,screen,languages}.rs`, `P/game-ui` | Real gamepad, keyboard, CJK composition, long lists, local menus, remapping, saves and language change in both OS windows | `T(game-ui game-runtime)`, `E(game-ui/ui_bench)`, real controller and IME | U1 and U4 interfaces, D06 | OM 2–5 |
| 2d G8 | `P/game-audio`, `W/{sound,speaker,bank}.rs` | Validate 128 voices, loops, 5.1 Vorbis order, HRTF, interactive banks and disk starvation. Match offline channel impulse and real playback without glitches | `E(game-audio/bench_128_voices)`, `E(game-audio/bench_decode_stream)`, +channel fixtures | J, D03 for bundle | NH 2–5 |
| 2e G9 | Read-only clean-machine play, `G/game-runtime/tests/world/` new package cases | Play Key & Door and independently authored Foundry through export on clean Linux and Windows machines, no repo/SDK, multiplayer, sound, menus, save/restart, no leaks | §6 game protocol, 21 rehearsals plus four Key & Door, negative package tests | B5, X7 disposition, G1–G8, D14 | SN 2–4 |

<a id="p3"></a>
### Phase 3 · Level editor, assets and automation

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 3a L1 | `H/{session,session.rs,project_docs/mod.rs,background_actions.rs}`, `C/reflect/src/command.rs` | Qualify BSSESSION 1–6 and opt-in `.bsproject`, portable links, immutable identity, interruption, cancellation and stale revisions. Old saves still open, originals recover after every failed publish | `DX(project)`, `DX(live)`, `T(reflect)` and +Save As/move/fail matrix | I1, D07/08/12 | OH 4–8 |
| 3a L2 | `G/game-editor/src/commands/`, `G/level-screen`, `P/viewport-tools` | Complete gizmos, group/prefab overrides, repeat/adjust, tool menus, play isolation, recording and typed undo. Button, shortcut, Luau and agent yield the same revisions. Inventory every button and require a scriptable command | `T(game-editor level-screen)`, `E(level-screen/screen_pictures)` | G3, L1 contract | NH 4–7 |
| 3a L3 | `C/asset-db`, `G/project-screen` | Rewrite USD/material dependencies safely, detect external changes, preserve history and thumbnails. 100k files, search ≤15 ms, reopen ≤0.35 s, live fan-out | `E(asset-db/catalog_bench) -- "$EMPTY" 100000`, `E(project-screen/project_bench)`, +Windows move failure | L1 contract, K3 format interface | OM 3–6 |
| 3a L4 | `G/game-editor/src` terrain modules outside commands, `W/{ground,plants,greenery,water,decals}.rs`, `G/decal-screen` | Non-destructive layers, tiled/rectangular import, splats, holes, erosion, live splines, single plant, blade shadows, wakes, underwater effects and saved tracks. No 15/1,500 frame hitch recurrence on 3.2 km² walk | `E(game-runtime/stream_bench)`, `E(gpu/water_view)`, +terrain replay | G6 stream interface, R6, D15 for geographic data | OH 6–12 |
| 3a L5 | `P/{vfx,minds,decals,sequence,materials}`, `G/{preview-stage,effect-screen,mind-screen,sequence-screen,material-screen,sound-screen,menu-screen,words-screen}`, `R/particles.rs` | Author, preview, edit during play, save/rejoin. Compare 100k particle draw 3.4–3.8 ms to 2 ms goal, 800 minds to 2.9 ms baseline, synchronized cuts and mixer | `E(vfx/vfx_bench)`, `E(gpu/particle_view)`, `E(sequence-screen/sequence_bench)`, tests of each owned screen | R1/G8 interfaces, L2 command contract | NH 4–8 |
| 3a L6 | `C/agent-api`, `U/door.rs` and `U/door/`, `H/agent_stdio.rs` | Preserve inert open, grants and provider provenance. Confirm visible, undoable local IPC, scopes, budgets, replay and refusal on stale revision | `T(agent-api studio)`, `DX(agent)`, +Windows pipe and Unix socket trials | I1, L1 contract, D09/10 | OH 3–6 |
| 3b L7 | `host/studio/tests/again.rs` and independent briefs | Recreate the known 84 files, then one blank-to-play level by a human and a different one from a sentence by an agent that sees, tests and repairs it. Blind-review both and time matched work in Godot/Unreal | `cargo test --locked -p studio --test again` and witnessed edit/play/export | L1–L6, G9 | SN 2–4 |

<a id="p4"></a>
### Phase 4 · UI, platform and cross-platform shell

The early exit is a stable page interface and device contract. The final exit requires the actual pages. This split lets game input and later engines move without waiting for all nine migrations.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 4a U1 | `P/window-input` | Retain Win32 windows and Linux SDL3. Qualify Windows SDL3 for devices. Deliver Windows controller, touch/pinch, rumble, pen, resize, IME, clipboard, drop and monitor handling. Keep fixed stream compatible | `T(window-input)`, `E(window-input/latency)`, `wininput 1` replay, real X11/Wayland/Win32 | J, D18/19/29 | NH 3–6 |
| 4a U2 | `P/ui`, `host/studio/examples/ui_yardstick` | Keep egui through v1. Qualify docking, recovery, native dialogs boundary, keyboard, AccessKit, panel collapse, cards and graph legibility. Target CPU ≤2 ms median, ≤8.3 ms UI frame, one-frame menu | `E(studio/ui_yardstick)`, `cargo test --locked --offline -p studio-ui --test windows`, `P/ui/tests/screen_reader.py` and +UIA | J, egui and U1 interface | OH 4–8 |
| 4a U4 | `P/{text,words}` | Close variable, color emoji, fallback, complex shaping, Thai/Lao/Khmer breaks, multilingual games. Compare UI and game glyph runs, 1M-line scroll p99 <8 ms | `E(text/textcheck)`, `T(words text)` and HarfBuzz/UAX 9/14/29 corpus | J, font terms, D06 | OM 3–6 |
| 4a U5 | `P/vector2d` | Filters, clips, masks, patterns, blend, GPU glyphs. Preserve original 40/40 and compare public SVGs and timing with Skia/Vello | `E(vector2d/svgcheck) -- --suite platform/vector2d/tests/suite --backend gpu --max-diff 2 --max-bad-frac 0.001 --max-image-pixels 16777216`, `E(vector2d/vector_bench)` | G1 API, U4 glyph contract | NH 3–6 |
| 4b U3 | `U/{lib,files,main,start,settings}.rs`, `+U/pages/mod.rs`, `C/reflect` except L1 | Register page switching, standard properties and command discovery, saved layout, job ownership and session behavior. Real cross-page undo and close/recover | `T(studio studio-ui reflect)`, `DX(ui)`, +window-switch fault cases | U1/U2 and L1 interfaces, D12/18/19 | OH 5–9 |
| 4c U6 | Shell convergence evidence, then approved `P/editor-shell`, `H/ui_compositor.rs` and exact displaced controls | Move nine non-game studios, no remaining user path on pixel fonts or hand-built property panels. Preserve all plugin and agent contracts. Retire only approved leftovers | §6 UI matrix, live sessions in all modes, `T(editor-shell)` before disposition | U3–U5, L7, A7/V8/M5/K7/C6/N7/E2/Z4/T4, H4 disposition, X8 for removal only | NX 4–8 |

<a id="p5"></a>
### Phase 5 · Image, texture and sculpting

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 5a A1 | `C/foundation/src/undo.rs` | Budgeted history, named snapshots and branches. Restore any retained state across 10k edits and memory pressure | `T(foundation)` and +long mixed-session history | L1, D06/07 | OM 2–4 |
| 5a A2 | `P/nodegraph` | Inline expressions, reusable versioned assets, deterministic errors, stale groups and WASM isolation. Time 5k nodes vs public Houdini/Blender behavior | `E(nodegraph/bench500)` baseline and +5k graph, `E(nodegraph/wasm_sandbox_bench)` | J, D09/21 | NH 3–6 |
| 5a A3 | `D/image/raster`, `H/project_docs/image_doc.rs` | Connect GPU layers to real document, out-of-core groups, masks, adjustments, filters, nonseparable blends, 16/32-bit and approved PSD exchange. 16k² × 50 smooth including host, no layer loss | `E(raster/bench_stack)`, `E(raster/gpu_composite)`, W3C/PDF formulas, Krita | G1, L1, V4 contract, D07/13/28 | OH 8–16 |
| 5a A4 | `D/image/brush-engine` | Pressure curves, image tips, texture/scatter, stabilizer, GPU dabs and presets. Same-tablet latency no worse than Krita, stable replay | `E(brush-engine/stroke_replay)`, `E(brush-engine/brush_bench)`, camera test | U1, A3 tile interface | NH 4–8 |
| 5a A6 | `D/model/sculpting`, `H/{sculpt,sculpt_path_tracer_bridge}.rs` | Expose GPU dyntopo, multires, symmetry, alphas, masks, layers, sets, voxel remesh and quad retopology. 5M faces p95 ≤16.7 ms in Studio, remesh Hausdorff <0.5% | `E(sculpt/sculpt_bench)`, `DX(art)`, +live stroke traces | R7, G1, U1, K1 interface | OH 8–16 |
| 5b A5 | `D/image/texture-author`, `H/pbr_texture_bridge.rs` | Interactive 3D strokes across UDIMs, channel stack, smart masks, live GPU result. Bake versus Blender and preserve ≤2° normal seam contract | `E(texture-author/export_wear)`, +texel round trip and Substance exercise | A3/A4 and K1 UV interfaces | NH 5–10 |
| 5c A7 | `+U/pages/image/`, sculpt and paint panel integration | Finish hero asset entirely in Studio, reopen, inspect in game/film and compare against Krita and Blender | `T(studio)`, `DX(art)`, +blind hero review | U3, A1–A6 | OH 4–8 |

<a id="p6"></a>
### Phase 6 · Destruction, deformables, crash and fluids

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 6a S1 | `P/destruction-kit`, `D/physics/destruction`, `W/breaking*` | Concave fracture, cluster unions, secondary breaks, interior UVs, dust and failed-joint handoff. Refuse or repair invalid topology visibly. 10k shards under 16.7 ms total frame and relative mass/momentum error ≤1e-6 after external impulses | `E(destruction/destruct_check)`, `E(destruction-kit/scene_bench) -- walls10 6` and +concave cases | B5, K1 topology, D27 | NH 6–12 |
| 6a S2 | `D/physics/soft-body` and its shaders | Cloth, hair, tet self-contact, plasticity, tearing, two-way rigid coupling and authorable constraints. 10k vertices <4 ms target, compare CPU/GPU residuals with analytic and Vellum cases | `E(soft-body/nedo_sb_bench)`, `E(soft-body/soft_body_perf_bench)` | B5, G1, D27 | OH 8–16 |
| 6a S3 | `D/physics/{crash-sim,crash-sim-core,crash-sim-io}`, `G/crash-race` | Multi-hundred-node car with rails, crush cans, pillars, joints, buckling, tyres, drivetrain, finite barriers and visible damage. ≥60 Hz, pulse/crush CORA ≥0.70 proposed on new blind data, independent energy trace | `T(crash-sim-core crash-sim-io crash-sim crash-race)`, `E(crash-sim/bench)`, §6 blind protocol | B5, D17/27, data permission | OH 16–28+ |
| 6a S4 | `D/physics/fluids`, +domain compute kernels | Build sparse 3D GPU liquid/smoke/fire, pressure and FLIP transfers, surface meshing, foam/spray, two-way coupling. Published 3D dam break within 10%, equal-grid time ≤Mantaflow | `E(fluids/acceptance)`, `E(fluids/fluids_perf_bench)`, +Lobovský traces Vulkan/DX12 | G1, F2 grid decision, D27 | NH 14–24+ |
| 6b S5 | `+U/pages/dynamics/` and host simulation adapters | Actual cloth/rigid, fracture/crash and water/film workflows. Replay from Studio into game-compatible platform data, maintain survival of saves and stable frame | `DX(sim)`, `T(studio game-runtime)`, +live capture, solver and render traces | S1–S4, U3, F5, G9 | OH 4–8 |

<a id="p7"></a>
### Phase 7 · Video, image pipeline, media and codecs

[RW1](REPLACEMENT-PLAN.md#rw1) starts the V1 build and V2 provider probes early. V3 owns migration. Complete [WP-5/6 and compatibility checks](DECISIONS-2027-01-01.md#migration) before WP-1b stripping. [RW2](REPLACEMENT-PLAN.md#rw2) then replaces qualified container, image and color responsibilities independently.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 7a V1 | `B/native/build/build-ffmpeg-lgpl.sh`, Windows recipe, `B/scripts/check_licenses.py` after I3 | Compare the [9.1 LGPL SDK](DECISIONS-2027-01-01.md#ffmpeg) and matched Linux/mingw-w64 allowlists. WP-1a qualifies new routes. At WP-1b remove forbidden codecs, change OpenH264 presence checks to absence and test approved providers | §6 codec probe, `B/native/build/test-ffmpeg-licenses.py`, real files both OSes | I3, D03, Q1–Q5, WP-5/6 before removal | NX 3–6 |
| 7a V2 | `P/mediaio/src/{video,yuv,container}.rs` and hardware-specific `codec/` files, `backends.rs` | Specify VideoFrame, 10/12-bit, 4:2:2/4:4:4, BT.601/709/full range, HDR tags, zero-copy and approved hardware encode/decode. Fallback and limits verified | `T(mediaio)`, `E(mediaio/mediacheck)`, §6 codec matrix | V1 contract, G1, D13/28 and D03 | OH 8–16 |
| 7a V4 | `P/color` and `native/ocio_c_bridge.cpp` relative to that crate | OCIO GPU/CPU agreement, ICC, ACES, LUT, display and export. Bring up-to-2/255 error within 1/255 for each view | `E(color/acceptance)`, `DX(art)`, +12 patches and 10k colors | J for color contract, G1 for GPU | NH 3–6 |
| 7b V3 | `P/mediaio/src/{codec/ffmpeg*,codec/registry.rs,h264.rs,ffmpeg_cli.rs,ffmpeg_native*}`, `D/media/nle/src/{movie,preview}`, `H/media_export.rs` | Deliver approved registry route with range, title, grade, source-in and mix intact. Distinguish 30-frame 15 FPS pattern reel. Migrate to VP9/Opus WebM and FFV1/FLAC MKV. Hold `FfmpegBundledLegacy` removal for [Q5](DECISIONS-2027-01-01.md#migration) | `E(nle/movie_check)`, `DX(media)`, +independent decode and cancel/retry | V1/V2, D11, §7 X9 | OH 4–8 |
| 7b V5 | `P/timeline`, `D/media/nle` excluding V3 files | One edit model, audio master clock, nested timelines, multicam, curves, remapping, proxies, EDL/OTIO/FCPXML/AAF, subtitles/timecode. Half-open 60k ticks/s and undo survive conform | `E(timeline/scrub_bench)`, `E(nle/nle_check)`, +Resolve/Kdenlive round trip | L1, V2 contract, D11/13 | NH 6–12 |
| 7b V6 | `D/media/compositor`, shared picture graph via G1 owner | GPU 32-bit graph, grade, windows, roto, keyer, point and 3D camera tracking. 4K real time with CPU diff and known camera | `E(compositor/compositor_check)`, +synthetic and licensed plate comparison | G1, A2, V4 | OH 10–18+ |
| 7b V7 | `D/media/motion-graphics` | 3D layers/camera, nested comps, mattes, expressions, GPU titles and Lottie. Compare full title frame by frame | `E(motion-graphics/title_edit)`, `E(motion-graphics/mograph_check)`, outside player | V6 interface, U4/U5 | NH 5–10 |
| 7c V8 | `+U/pages/media/` | Edit, grade, title, scope and deliver ten minutes of 4K with mastered sound. No missing or repeated frames, sync <1 frame, second editor opens | §6 numbered-frame witness, `T(studio)` and `DX(media)` | U3, V3–V7, M3 stem interface | OH 4–8 |

<a id="p8"></a>
### Phase 8 · Audio production

[RW1](REPLACEMENT-PLAN.md#rw1) pairs G8 and M4 on the pinned Symphonia decoder family. Retain the comparison until seek, loop, stream, latency and channel tests pass. Share FLAC fixtures with V3.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 8a M1 | `P/audio-device`, `H/studio_audio.rs` | Measure SDL vs current Windows playback and approved PipeWire/WASAPI path, buffer ownership, capture, unplug, MIDI. Both OSes <10 ms measured round trip, zero dropouts for an hour | `E(audio-device/devicecheck)` and physical impulse | I3, D20/28 | NH 3–6 |
| 8a M2 | `D/audio/audio-dsp/src/plugin*` and +isolated host | CLAP, approved VST3, plugin editor and crash isolation. Ten approved plugins one hour, song survives child failure, deterministic null residual ≤−96 dBFS vs REAPER | `E(audio-dsp/load_plugin)`, +plugin soak and restart | D09/21, terms | OH 6–12 |
| 8b M3 | `D/audio/daw`, `D/audio/audio-dsp` excluding M2 | Live buses, side chains, PDC, automation, stretch, instruments, takes, stems and multicore. No audio-thread allocation, 40 tracks for one hour at 128 samples | `E(audio-dsp/tracks64)`, `E(daw/multitrack)`, +EBU R128 and channel nulls | M1, L1, M2 interface | NH 8–16 |
| 8c M4 | G8/M3 audio helpers after handoff, `P/mediaio/src/{audio,wav}.rs` | Compare WAV, decode, FIR, biquads, dynamics, mixers and resamplers. Consolidate only approved common behavior without changing channel, game latency or deterministic bounce | `T(game-audio audio-device mediaio daw audio-dsp)`, cross-path PCM | G8, M3, §7 X9 if deletion | OM 2–4 |
| 8c M5 | `+U/pages/audio/` | Record, punch, edit, automate, mix, reopen and export original multitrack session with mixer, piano roll and monitoring, only in Studio | `DX(media)`, `T(studio)`, hardware repeat and second-host listen/null | U3, M1–M3, M4 disposition | OH 4–8 |


<a id="p9"></a>
### Phase 9 · Geometry, DCC, scene interchange and live link

Pull the K1 topology/UV interface, K3 format contract and K6 spatial contract forward for their consumers. Keep actual writing on shared scene paths behind R1. K4 splits between the procedural graph and character work.

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 9a K1 | `C/mesh-kernel` outside B3, `host/agent-model/src/uv.rs` under transfer | Preserve closed booleans and open subdivision. Carry attributes through N-gon extrude, bevel, inset, bridge, loop cut, creases, limit surfaces and modifier invalidation. Lower reusable LSCM and packing from the host. No overlap, area stretch <1.2 on agreed cases | `E(mesh-kernel/boolean_bench)`, +Blender and OpenSubdiv positions within 1e-5, repeat seams, 30° split and 400k boundary | B3 interface, coordinate X7, D13/28 | OH 10–18+ |
| 9a K2 | `C/scene/src/gltf*.rs` after R1, `P/model-import` | Preserve FBX, OBJ and glTF hierarchy, scale, animation, morphs, lights, cameras, clearcoat and glass. Defer Draco and Alembic. Preserve MaterialX data and prove mappings. Round-trip agreed corpus through Blender with no silent loss | `E(model-import/convert)`, `E(scene/gltf_roundtrip)`, glTF Validator and rendered pairs | R1, R10 encoding contract, D13 | NH 5–10 |
| 9a K3 | `C/scene/src/{usd*,openusd_bridge,layer,instance}.rs`, `C/scene/native` | Probe native availability honestly. Edit layers, references, variants and instances live. Compare composed and flattened bindings on original independent scenes at ≥1,788-mesh scale with exact expected counts, preserve authored layers where promised. Reduce one-million-instance dirty-update p99 from 10.187 to <2 ms | `T(scene)`, `E(scene/instances_bench)`, `usdchecker` and `usdcat`, explicit native and fallback results | J, D03/13, RW0 fixtures and K3 split | OH 8–16 |
| 9b K4a | `D/model/procedural-geometry` | Extend eight operations to reusable point programs, graph debugging, attributes and volume operations. Reproduce three public Houdini exercises, 500k triangles <500 ms | `E(procedural-geometry/node36_check)`, `E(procedural-geometry/subdiv_bench)`, +geometry diff | A2, K1, F2 grid interface | NH 6–12 |
| 9b K4b | `D/model/{rigging-tools,character-assets}` | Author skeleton, automatic bind, paint weights, spline IK, control rig and corrective/facial shapes. Skin within 1e-4 of Blender in normalized units, 120 joints and 50k vertices <2 ms | `E(rigging-tools/rig_biped)`, +Maya exercise and game deformation traces | G4, K2 skeleton contract | OH 6–12 |
| 9b K5 | `host/agent-model/src/{kernel,select,dsl,export.rs,tx.rs,diff.rs}` | Recheck the 240 reported tests and keep `eval`, `inspect`, `tx`, `export`, `asset_gen`. Optionally add approved glTF, bevel, shell, loft, sweep and thread verbs only as kernels support them. Stable selectors after edits, dry-run predicts commit, invalid solids roll back | `T(agent-model)` including `rollback_tx`, five blind part briefs, external STEP reopen and measured diff tokens | L6, K1/K2, C1 for solids, D10/13 | OH 4–8 |
| 9b K6 | `C/live-link`, dedicated host bridge adapters outside L1/Z4 | Live Blender edit to view <1 s. Show CAD→FEM→game and geographic revisions, units, failure recovery and stale-result invalidation across a restart | `E(live-link/live_link_check)`, `DX(live)`, +fault injection on each publish | L1, K3 contract, D15/26 | NH 4–8 |
| 9c K7 | `+U/pages/dcc/` | From blank, model, UV, rig and animate a figure, send to game and film, revise source and reopen with links intact | `T(studio)`, `DX(art)`, timed independent Blender/Maya task and image diff | K1–K4b, K6, K5 existing surface, U3, G9 | OH 5–10 |

<a id="p10"></a>
### Phase 10 · Five parallel professional tool families

[RW1](REPLACEMENT-PLAN.md#rw1) hands reduced SDK evidence to C1 and Z2. [RW2](REPLACEMENT-PLAN.md#rw2) owns exact-operation experiments and shared topology. [RW3](REPLACEMENT-PLAN.md#rw3) keeps late CAD and USD removals conditional on user and exchange parity.

Wave 10a opens the independent engines as soon as the respective contracts are available. Waves 10b–c add dependent operations. Wave 10d closes each workflow independently through Studio. The N and C teams exchange neutral, versioned data through the host. Neither adds a dependency on another domain.

#### CAD, drawings and manufacturing

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 10a C1 | `D/cad/brep-kernel/src/occt_native.rs`, `native/occt_c_bridge.cpp` in that crate and exchange tests | Extend the bridge to unmodified dynamic OCCT for loft, sweep, shell, draft, heal, direct edits and variable fillet. Preserve STEP AP203/214/242, XDE names, assemblies, colors and IGES. >500-face part within 1e-3 mm³ of FreeCAD reference on agreed scale | `E(brep-kernel/cad_acceptance)`, `tests/occt_native.rs`, independent MBx-IF files beyond shared kernel | I3, OCCT approval, D13/28 | OH 10–18+ |
| 10a C2 | `D/cad/constraint-sketch` | Add arcs, slots, splines, ≥15 constraint types, sparse damped solve, redundancy and conflict diagnosis. 20 sketches agree within 1e-6 mm vs SolveSpace, 300 constraints <5 ms and drag ≥60 Hz | `E(constraint-sketch/solve30)` and +300-constraint drag recordings | J, N1 sparse interface | NH 6–12 |
| 10b C3 | `D/cad/parametric-cad` | Stable face identity through ordered features, patterns, mirrors, suppression, configurations, broken references and undo. Rebuild 100-feature leaf <50 ms | `T(parametric-cad)` and +independent FreeCAD dimension and topology comparison | C1/C2 interfaces, L1 | OH 6–12 |
| 10c C4 | `D/cad/assemblies-drawings` | Subassemblies, mates, collision, section/detail, GD&T, hidden lines, DXF R2018 and PDF. Reimport and print at scale with dimensions and labels, validate pose suite | `E(assemblies-drawings/asm_dxf_check)`, outside viewer, public drawing and 97 poses | C1/C3, analytic HLR proof, DWG held | NH 8–16 |
| 10c C5 | `D/cad/cam` | Use actual part and f64 mm, rough/rest, bull and tapered tools, turning and approved 4/5-axis posts. No gouge, stock and offsets agree with independent simulator on each posted job | `E(cam/cam_gcode_check)`, `tests/part_backplot.rs`, CAMotics and LinuxCNC rs274, qualified coupon only with approval | C1/C3, D15 if relief, D17 | OH 10–20+ |
| 10d C6 | `+U/pages/cad/` | Human sketches, constrains, picks faces, edits feature, assembles, prints and exports actual part. Reopen preserves history and selection | `DX(cad)`, `T(studio)`, timed SolidWorks exercise and outside readback | U3, C1–C5, D17 | NH 5–10 |

#### Scientific computing and engineering simulation

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 10a N1 | `C/numerics` | GMRES, ILU/AMG, ND and real FFT, BDF/Radau, events and constrained optimization. Match SciPy, SuiteSparse, Robertson and analytic convergence at published tolerances | `E(numerics/numerics_perf_bench)`, `reference/gen_reference.py` in crate, +residual and memory comparison | J, D28 where applicable | OH 10–18+ |
| 10b N2 | `D/sim/fem` | Qualify mesh import or approved conforming Tet10 generation for real solids. Add shell, beam, contact, plasticity, transient and buckling. Pass NAFEMS LE10, FV12 and Hertz with mesh refinement | `E(fem/fem_check)`, +same-mesh CalculiX comparison and analytical reactions | N1, D16/17, C1 neutral part for end-to-end | NH 16–32+ |
| 10b N3 | `D/sim/cfd` | Preserve Ghia 128² u RMS 0.0023/0.0010/0.0018 at Re 100/400/1000. Extend to 3D unstructured finite volume, SST, VOF and moving boundaries with conservation and grid convergence | `E(cfd/ghia_check)`, `E(cfd/cfd_check)` and +OpenFOAM step, published tunnel profiles | N1 contract, D27 | OH 20–40+ |
| 10c N4 | `D/sim/multiphysics` | Extend one beam case to ten independent COMSOL examples, user equations, EM, sweeps and coupled FSI. Recheck 15.5 mm Z and 21.9 mm total beam reference, pass Turek–Hron traces | `E(multiphysics/multiphysics_check)` and +time-series/convergence diff | N1–N3, D27 | NH 16–32+ |
| 10b N5 | `D/sim/block-sim` | Nested diagrams, multirate, event location, stiff solve, code generation. Published Simulink trajectories within problem tolerances, generated C and interpreter within 1e-12 for matched arithmetic | `E(block-sim/block_sim_check)` and +independent C build/replay | N1 ODE, D09/27 | OH 8–16 |
| 10b N6 | `D/sim/matrix-lang` | Loops, user functions, types, tables and agreed toolboxes. Revisit 131,072 limit explicitly. Run unchanged public MATLAB exercises against Octave, numeric tolerance 1e-6, correct shapes and plots | `E(matrix-lang/matrix_notebook_check)`, `examples/basic_spectral_analysis.book`, paired scripts §6 | N1 API, D27/28 | NH 10–20+ |
| 10d N7 | `D/sim/sim-studio`, `+U/pages/sim/` | Complete a Workbench-style tutorial with user's geometry, materials, loads and mesh. Cancel/resume, inspect convergence and 3D fields, rerun after edit. Preserve units and claim limits | `DX(sim)`, `T(sim-studio studio)`, independent user on each OS | U3, N1–N6, K6, D16/17 | OH 6–12 |

#### Electronics, geography and development

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 10a E1 | `D/eda/eda-pcb` | Hierarchical sheets, 3D board view, approved IPC-7351 footprints, multilayer rules, differential pairs and push/shove. Match KiCad connectivity and independent DRC through X2, Excellon and IPC-D-356 | `E(eda-pcb/eda_gerber_check)`, `tests/independent_fab.rs`, gerbv and drill alignment | J, D13/17 | NH 10–20+ |
| 10d E2 | `H/eda_authoring.rs`, `+U/pages/eda/` | First refuse unsupported 0603/0805/1206 or use verified geometry instead of generic SMD2. Author and route a board, reopen, inspect fab outputs and, if approved, demonstrate a working build | `DX(cad)`, `T(eda-pcb studio)`, independent board and coupon check | E1, U3, D17 | OH 5–10 |
| 10a Z1 | `D/geo/gis-core/src/{proj*,gdal_native.rs,facade/tiled_raster*}` | Pin grids, axis order, nodata and sidecars. Coordinate delta <1e-6 m for identical operations, raster delta <1e-4, 10k² COG window <512 MB peak on Rainier test | `E(gis-core/gis_check)`, `tests/proj_gdal_native.rs`, PROJ `gie` and GDAL comparisons | I3, D03/15 | NH 5–10 |
| 10a Z2 | Same crate `src/{planar_polygon,spatial}.rs` and `+src/overlay/` | Validate shared lower-layer overlay and GEOS-free GDAL on holes, slivers, buffer, dissolve, joins and reprojection. QGIS area error <0.01%, equivalent topology and attributes | `T(gis-core)`, +QGIS processing and GeoPackage round trip | D03/28 for backend | OH 5–10 |
| 10b Z3 | Same crate `src/{terrain,raster,osm,tile_cache}.rs`, `+src/{hydrology,lidar,services}/` | D8 watershed, LAS/LAZ, COPC, E57, ground DTM, OSM PBF, WMS/WMTS/WFS, XYZ/MVT. Rebuild terrain within 256 MB working budget, repeat approved service captures offline | `T(gis-core)`, +QGIS catchment, PDAL and cached tile comparison | Z1 contract, D09/15/28 | NH 10–20+ |
| 10d Z4 | `+U/pages/geo/`, `H/app/exports/map.rs` and `H/geo_terrain_bridge.rs` | Layer styling, legend, multi-page 300 DPI PDF/SVG and calibrated game transfer. Preserve old 30 m and new 10 m provenance, eliminate silent [−8,36] clamping | `DX(live)`, `T(studio gis-core)`, physical print, QGIS overlays and reversible datum trip | U3, Z1–Z3, L4, K6, D15 | OH 5–10 |
| 10a T1 | `D/dev/code-editor` | Hover, inlays, live diagnostics, quick fixes, search, replace and integrated PTY. Open, scroll and edit 100 MB within same-machine VS Code latency | `E(code-editor/editorcheck) -- --case large` and real rust-analyzer transcript | J, D09 | NH 5–10 |
| 10a T2 | `D/dev/semantic-index` | Extend verified rename to extract, inline, move and change signature. Maintain ~2 s scale on 3,701 files. Every accepted rewrite builds and passes original tests | `E(semantic-index/workspace_bench)`, +ripgrep, serde and Forge snapshots | J, D09 | OH 6–12 |
| 10a T3 | `D/dev/debugger-profiler` | Consent-based host LLDB-DAP detection and real attach, threaded stacks, watches, disassembly, registers, memory, live sampling. Match reference stops, <3% sampling overhead | `E(debugger-profiler/dbg_prof_check)`, `tests/rust_debug*.rs`, real debug target and profiler capture | I3, D09, X8 for synthetic path removal | NH 6–12 |
| 10d T4 | `+U/pages/dev/` | Edit, Git diff, build, terminal, debug, profile and repair a Forge task. Self-host for a week with no external IDE required | `DX(dev)`, `T(studio)` and observed daily workflow with logs | U3, T1–T3, D09 | OH 4–8 |

<a id="p11"></a>
### Phase 11 · Shared foundations, Broadsword and final verification

| Wave / ID | Exclusive scope | Work and exit | Witness | Needs | Route · weeks |
|---|---|---|---|---|---|
| 11a H1 | `C/foundation/src/{vec,mat,quat,transform,arena,heap,slotmap,bvh,octree,spatial_hash}.rs` | SIMD math, transforms, spatial and collection throughput, numerical and stale-handle correctness versus Eigen/glam and Abseil in representative workloads. Preserve zero dependencies | `T(foundation)`, `E(foundation/bench_spatial)` and paired independent benchmarks | J, R0 measurement contract | OH 5–10 |
| 11a H2 | `C/{threads,profiler}`, `C/foundation/src/trace.rs` | Compare sort, scan, uneven fan-out and reproducible reductions to oneTBB. Capture CPU/GPU correlation, waits and allocations with Tracy and own trace. <5% overhead enabled, no default viewer requirement | `E(threads/speedup)`, `E(foundation/trace_overhead)`, real mixed frame | J, G1 trace interface | NH 5–10 |
| 11a H3 | `C/foundation/src/serial.rs` and fixtures | Verify bSText, BSBN v1–3, migration, malformed input, zero-copy reads and GB/s vs FlatBuffers on same layout | `T(foundation)` and +old/new corpus and throughput report | L1 contract, D07 | OM 3–6 |
| 11b H4 | `C/foundation/src/{plugin,dynlib}.rs` and `P/editor-shell` ABI before U6 | Prove approved version negotiation, Linux and Windows live reload, isolation and state preservation with a real tool. Failed load leaves session intact | `E(editor-shell/plugin_check)`, +restart/incompatibility and crash cases | D09/21, U3 interface | OH 4–8 |
| 11b H5 | Optional guide W35 cards, individually transferred reader and bridge files | Preserve diagnostics, malformed-input behavior, public wrappers and committed-vs-cleanup results. Measure benefit on one reader and one bridge before further choices | Per-card differential tests, `DX(live)`, staged write/rename/cleanup failures | D24–26 per pilot, I6, X10 for removals | OM 2–6 |
| 11c H6 | `B/crates/{broadsword,broadsword-ui}`, `B/{scripts,clients,bench}` after I5, final evidence only in Forge | Prove CLI, UI, MCP, clean pin, worktrees, disk monitor, jobs, recovery, rollback and guide journeys. Rejudge all 71, including shared 0.8/1.2/5.4 on mixed projects. Report unqualified cases individually | Root and Forge §6 suites, guide W36 journeys, separately held W37 installation and W38 release rehearsals | I6, product exits including S5/U6, H1–H4 disposition, D01–06 | NX 4–8 |

Start H1–H3 before consumers need their APIs. H4 follows D21 before any shell retirement. H5 is optional. H6 includes verification planning and an internal rehearsal estimate. A public release, sale, upload or signed cut requires a separate scope and authorization.

<a id="schedule"></a>
## 5. Critical Path, Dependency Graph & Maximum Parallelism Schedule

An arrow orders evidence or handoff. An interface can be published before the owning track closes. The graph follows the selected I6 integration, subject to its proofs and approval. If it is held, continue non-destructive measurements on J, publish separate M results and leave Base-dependent conclusions open.

```text
M + J --> I0 --> I1 Linux --+--> I5 paired proof --> I6 approved Base --------+
            |    I2 Windows |                                                |
            +--> I3 SDK ----+                                                |
            +--> I4 cases --> R0 --> R9 ----> R1,R2,R3,R5,R7,R8,R11          |
                     |                 |         |      |       |             |
                     |                 |       R4,R6   R10    host port       |
                     |                 |         +------+-------+----> R12 <--+
                     +--> F0 --> F1,F2 --> F3 --> F5 (R7,R8) ----------^
                     +--> F4 denoising --------------------------------^
                     +--> B0 --> B1,B2,B3,B4 ----+             R12 verdict
                                                |                  |
                              Base -----------> B5 <--- X1..X6 decisions first
                                                |
                          physics verdict --> X7 decision --> G9 game proof
                     R9 --> G1 device + G2..G8 game work ---------^     |
                            |                                          v
       U1,U2,U4 --> U3      +--> V4, U5, A3, S2, S4       L1..L6 --> L7
       L1 contract --^                 |
       B3 --> K1 --> A5,A6,S1          +--> V6 --> V7 ---+
       F2 --> K4a,S4      M1,M2 --> M3 stems ------------+--> V8
       N1 --> C2,N2,N3,N5,N6     C1 --> C3,C4,C5,K5       |
       K3 --> L3,K6       Z1 --> Z3       E1,T1,T2,T3 independent
       U3 --> A7,V8,M5,K7,C6,N7,E2,Z4,T4 --> U6 -------+
       H1..H4 + G9,L7 + S5 + U6 + all open cases ------+--> H6
                                                          --> held W37/W38
```

**Use decisions as distinct endpoints.** Put R12 and the renderer retirement review first, then B5 and the physics retirement review. Keep each deletion paused until affirmative authorization. Where Lazlo elects retention, test the retained configuration. An unanswered request does not stop unrelated engineering. For a main merge that would itself remove unapproved code, use the intact candidate for proof and present a separately reviewed preservation option or defer landing. Do not manufacture a dependency in which I6 needs R12 while R12 needs I6. Baseline parity evidence can run on the pinned pre-merge tree, followed by a repeat on the landed digest.

| Ready interval | Four disjoint writer assignments, replace finished slots from the right | Independent work and scarce resource |
|---|---|---|
| I0 complete | I1, I2, I3, I4 | Read-only R0/F0 reference preparation. Linux runs first, Windows off-host where approved |
| Contracts | R9, F0, B0, U1 | I5/I6 integrator when ready. First GPU hour to R0, comparator builds in the following slot |
| First renderer batch | R1, R2, R3, F1 | Reviewer pairs inspect images, second pair checks Windows. Shift to R5, R7, R8, F2 as slots free |
| Second renderer batch | R4, R6, R10, F4 | R11/content, V4 calibration and G1 API fill gaps. F3 waits for tree and integrator handover, F5 follows host transfer |
| Renderer review | R12 evidence, B1, B2, B3 | B4 and G2 next. Serialize X1–X6 changes, testing each on its actual parent |
| Physics review and game | B4/B5 by transfer, G3, G5, G8 | X7 alone touches manifests. Rotate G1, G4, G6, G7, then G9 on both clean machines |
| Authoring | L1, L2, L6, U2 | Rotate K3 format, U4, A2, L3–L5. G6 transfers host package files before L1 integration |
| Shared prerequisites | U3, K1, N1, V1 | Swap in V2/V4, U5, C1, M1. Earlier approved contracts can advance in gaps throughout 1–3 |
| Throughput | One of A3–A6, one of S1–S4, one of V5–V7/M2–M4, one of K2–K6 | Shorten longest waits first. Independent Z1/Z2, T1–T3, C2, E1 and N2/N3 can fill any blocked lane |
| Product proof | Four distinct domain pages at a time | U3 owner registers each. Rotate other five pages and S5, finish L7, U6, H6. Repeat mixed workloads |

**Concurrency on MrLaptop.** The survey saw 14 GiB RAM, 12 threads, a 4050 and 740M, 182 GB free, 135 GB in `B/build/` (49 GB join, 25 GB simplify, 17 GB W22 train) and 19 GB of worktrees. Four concurrent builds once cost seven hours to OOM. Twelve simultaneous agents slowed progress. Use the guide's four substantial writers with one or two additional review, reference or integration jobs within available capacity. This is a scheduling example, not a new agent limit. If two tracks need one file, transfer it explicitly or pair one writer with a read-only reviewer. Split substantial work, keep small edits solo.

- **One owner per shared surface.** I6 owns workspace manifests, lock, root exports and merges. I3 owns notices, handing license scripts to V1 after the inventory. I5 owns workflows. R9 owns shader layouts and renderer registration, G1 owns device scheduling. U3 owns page registration, L1 owns document revisions, L6 owns capability and command schemas. X6 borrows the four conflicting files together. K2 and K3 leave `scene/src/lib.rs` to integration. H1/H2/H3/A1 use different modules. B3 hands spatial files to X7 only after independent coverage moves. H4 transfers the old shell to U6. R7 transfers `live_viewport.rs` to F5. U3 and I6 coordinate the Studio root. V3 owns registry and legacy export files while V2 owns codec backends. L3 receives fixture consumers after R8. K4, V6 and A2 share a graph API, never a writer on someone else's files. Use one merger for Desktop group registrations, snapshots and any touched `mod.rs`.
- **Preserve the graph.** Foundation has zero dependencies. Core uses core. Platform uses core and platform including timeline. Domains use those layers and their own domain only. Host composes domains. Verify the resolved graph against these constraints after every proposed edge. Keep LL, TEMPER, LARE, LGRM, WARTHOG and LAZARUS read-only, with Linux paths unconfirmed.
- **Serialize the expensive work.** Use one heavy local compile/link, memory-heavy test or timing run at a time. Queue small checks when light enough, run source inspection and independent review outside that slot. The old `B/review/backlog-wave/cargo-slot.sh` uses two unrelated slots in `/tmp`. Prefer the current `bs-lock` path for the whole heavy command. If using the older queue, coordinate everyone through the same queue. Never combine independent locks, the guide's build lock and `lane2.sh` to increase capacity. `bs-cargo` releases the compile lock before testing. Reserve the heavy slot through the test's end.
- **Isolate by worktree.** Use a separate `CARGO_TARGET_DIR` per track and checkout. Keep one warm integration target per integration checkout, build merged batches there once, let reviewers read the exact logs and replay there serially. No two checkouts target one tree. A retired target needs an approved reassignment and rebuild of affected sources. No cold target per reviewer. MrLaptop's ext4 has no reflink seeding. Project incremental, link, fixture and capture bytes first and maintain **≥20 GB disk free**. If space is tight, queue the job and bring the actual disposal list to Lazlo.
- **Keep evidence usable.** Protect `B/build/W39-join/{all,final,rehearse,studio}.sh`, `rehearse/list`, logs, `B/build/lead-scripts/{lane2,quiet}.sh`, `B/review/backlog-wave/W33-env.sh` and `B/review/render-reference/khronos/{fetch,compare}.py`. They are local or ignored. Propose retaining reproducible definitions before any cleanup. Reset jobs to 2 after any environment helper that exports 3.

Example future Linux heavy check, from one **dedicated Forge checkout**, after SDK staging and capacity review. Give each checkout a unique `TRACK`. The shown cgroup values come from the local second-lane helper and should be profiled per workload.

```bash
B=/home/theobeast/Desktop/Broadsword
TRACK=R8-join
export CARGO_TARGET_DIR="$B/build/parity/$TRACK" BS_JOB_ID="$TRACK"
export CARGO_BUILD_JOBS=2 RUST_TEST_THREADS=2 CARGO_PROFILE_DEV_DEBUG=0
df -h "$B/build"
free -h
systemd-run --user --scope -p MemoryHigh=6000M -p MemoryMax=7000M \
  nice -n 15 "$B/scripts/chores/bin/bs-lock" "$TRACK" -- \
  cargo test --locked --offline -p gpu --test scene
```

Use the same isolation for tests so an OOM failure is attributable. For unattended routine work the existing `bs-cargo --detach-after 15s` and `wait-for --job` can return a terminal receipt. Check detached children stay in the intended scope. Do not nest lock wrappers. Follow W22's request to aim for about half GPU utilization where feasible outside timing runs. During a quiet measurement pause competing builds, use `quiet.sh` where available, disable frame caps for throughput tests, record clocks, thermal state and power. Build release comparators once per revision. Alternate A/B order. Save every round. Run interactive budgets separately under normal power, presentation and user settings.

<a id="proof"></a>
## 6. Parity Verification & Conformance Architecture

### 6.1 One claim at a time

Follow the existing six steps. List the professional feature from the reference's documentation. Implement it or integrate a permitted library. Connect it to a usable product on Linux and Windows. Compare quality, time, memory and scale. Have a different-family reviewer examine the raw evidence independently. Close the node only when every required feature has stored proof. An unsupported feature can be refused correctly and still be a parity gap. For replacements, freeze the independent comparison before tuning. Seek equal or better quality and speed in every case. Show numerical exceptions individually to Lazlo. An accepted engineering tradeoff still belongs in the parity record.

A useful case record includes node, feature and product entry point, owner, reference version, reusable input rights and SHA-256, M/J/Base and binary hashes, flags, dependency and SDK revisions, OS, adapter/driver, threads, resolution, random seeds, baseline spread and predeclared tolerance, raw artifacts, negative control, skipped count, verdict and reviewer. Use existing evidence locations and logs. New runners, process files or limits require D06/D28.

- Use **pass**, **fail** or **not run with reason** per case and environment. A missing adapter, silent library fallback, early return, ignored test or skipped native capability cannot satisfy the named route. Reconcile expected, discovered, attempted and completed IDs independently of process exit. Use stored clean inputs for reproductions. Repeat affected proofs after a merge, switch, fix, removal or driver change.
- Keep exact-byte and developer-approved golden tests intact. For new perceptual comparisons retain reference, candidate, error heatmap, masks, linear EXR and displayed PNG as applicable. Match camera, color transform, exposure, alpha and image size. Never regenerate expectations from a failing candidate. Verify the comparator rejects a changed channel, a missing image and a shifted camera. Treat measured noise as evidence for a prospective tolerance, never a retroactive pass.
- Use published exercises or licensed reference output for paid tools. External executable comparisons exchange data only. Survey 03 found Blender, FreeCAD, CalculiX, Octave, KiCad, gerbv, CAMotics, OpenFOAM and QGIS missing from PATH. SciPy and ezdxf were missing too. Look for `usdchecker` and `usdcat` in `~/.cache/bs-native-iw1-train/openusd-26.08/bin` and verify identity. Record the actual machine, native route, cache state, median, tails, peak RSS/VRAM and number of repetitions. Report missing external tools, obtain approval to provision them separately and keep them outside releases.

### 6.2 Integration matrix

1. **Freeze and enumerate.** At each Forge ref run `cargo metadata --locked --offline --format-version 1 --no-deps`, `cargo tree --locked --offline --workspace -e normal` and a separate `-e all --target all` with approved caches. Inventory tests, binaries, doctests, examples, feature flags and native requirements. The J text scan counted 15,465 test markers, 14 ignore markers and 255 Rust files under `examples/`. Compare test listings with actual results, including consolidated Desktop groups and binaries with early returns. Pay special attention to `domains/render/render/tests/blend.rs:472`, `domains/render/path-tracer/tests/render_session_backend_switch.rs:32`, `platform/audio-device/tests/{capture.rs:353,devicecheck.rs:75}` and Desktop `tests/art/linux_rt_denoise.rs:147` and `tests/cad/cad_export_persistence.rs:73`. Early returns here can report success without the named backend.
2. **Linux and Windows x86-64.** After provisioning run the following per checkout, through §5 locally. On Windows set `FORGE_NATIVE_ROOT` to verified staging, then run `python -I -B scripts/check_native_suites.py`. It already invokes J's workspace with `--no-fail-fast`, so reuse the same run. Match `native/integration_suites.json` (11 suites M, 10 J) and verify the libraries and test data. Force each supported fallback independently. Run examples that require authoring, witnesses or timing as separate cases. Avoid broad feature combinations that mask the default build.

```bash
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets -- -D warnings
cargo test --locked --offline -p adaptive-render --test renderer_parity instanced_scene_matches_in_every_mode
cargo test --locked --offline --workspace --no-fail-fast
cargo test --locked --offline -p game-script --all-features -p script-check
cargo test --locked --offline -p bodies -p game-physics -p rigid-body -p destruction-kit -p crash-sim
```

3. **Windows diagnosis.** Preserve the assertion at `renderer_parity.rs:141`. Nightlies `52134951521`, `53005610382` and `53172307651` on M failed by 1/255 before later programs ran. Last observed success Dec 16 `fe2958cd`. Isolate shader revision `ca641e1c`, record adapter and replay the affected matrix. Only dispatch a specifically authorized candidate ref after [RW0 containment](REPLACEMENT-PLAN.md#rw0). The original join workflow can fetch and share restricted data. Verify dispatched SHA, record all failures asynchronously and keep draft, workflow and spend approvals separate.
4. **Coverage.** Current push/PR jobs cover main's library and curated integration list (18 targets per survey). Linux omits four FFmpeg checks. Restore real staged LGPL 9.1 verification under I5. Nightly at 09:17 UTC is Windows-only. Check the 82 Clippy baseline allowances and existing fmt debt separately. Do not mix format churn into parity patches. A six-hour cancellation on `linux/w36/jolt` motivates timed shards by disjoint test IDs and SDK, with totals reconciled. Hosted WARP or software Vulkan can test correctness. Require separate real hardware for timing, display and driver claims.
5. **Broadsword.** In B run `cargo fmt --check`, `cargo clippy --locked --offline --all-targets -- -D warnings`, `cargo test --locked --offline --workspace` and `python3 -I -B -m unittest discover -s scripts` then `-s clients`. Include the `bench/{coder,drift,instruct,reviewer}` Python tests named in `B/broadsword.toml`. Repeat on Windows with its Python launcher. Confirm path and digest inside script tests. Root CI's Forge pin `90ff0e6f` and the inspected `B/projects/forge` at `52a8f35e` are different from J. Use an isolated approved staging checkout for the chosen pin. Record native source manifest, actual loaded files and hashes for every OS. Test a clean clone, missing SDK, stale pin, interrupted worktree job, disk-floor refusal and recovery without touching originals.

<a id="renderer-proof"></a>
### 6.3 Renderer qualification

**RT1 and RT2 · Khronos.** Use the exact 606 MB reference subset first. `RUN` denotes a fresh absolute results directory outside source, distinct per commit and adapter. From Forge use separate captures for ambient and bounce. Include the comparator's exact version and Python dependencies.

```bash
K="$HOME/.local/share/broadsword-sdk/khronos-fidelity"
cargo run --release --locked --offline -p gpu --example khronos_fidelity -- "$K" "$RUN/ambient"
cargo run --release --locked --offline -p gpu --example khronos_fidelity -- --bounced "$K" "$RUN/bounced"
python3 "$B/review/render-reference/khronos/compare.py" --ours "$RUN/ambient"
python3 "$B/review/render-reference/khronos/compare.py" --ours "$RUN/bounced"
```

The judge composites sRGB on grey 119, reduces by two, applies D65 Lab and scores mean CIE76 over the union of coverage (reduced alpha >8). Compare each renderer with Cycles. Compare A's unrounded error against the median of Filament, three.js, Babylon.js, model-viewer and glTF Sample Viewer. Require all expected outputs, five reference errors and a finite candidate error. The script alone neither enforces the result nor distinguishes zero from its printed size warning reliably. Preserve full precision. Sponza 50.242 vs 50.245 is a miss.

The saved Dec 28 pictures precede `f045403c`. Ambient scored **34/44**, bounced **35/44**. On 37 suitable references those become **28/37** and **29/37**. Keep all 44 results. For UnlitTest, BoxVertexColors, SimpleSkin, SimpleMorph, MultiUVTest, TextureTransformTest and TextureEncodingTest supply independent attribute, analytic or matched viewer truth. Do not count unsuitable Cycles pictures as wins. Proposed goal is every suitable case at or below median in each mode, alternate truth passed for all seven and a disposition for every one of the 173 scenarios. Expand first to dispersion, punctual lights and scattering. Isolate LOD with `--all-triangles`. Investigate common misses on Corset, DamagedHelmet, Duck, EnvironmentTest and SciFiHelmet before mode-specific regressions.

**RT3 · professional feature and blind matrix.** Pin a licensed Unreal 5 reference with matched models, light, exposure, camera, resolution and motion. If unavailable, keep visual parity open. Randomize left/right and scene order, hide engine and branch, include identical controls, keep raw comments before showing metrics. Seek preference or tie for A on a majority of pairs from at least two independent reviewers and resolve systematic failures by feature. Earlier fifth-round scores around 4–6.5/10 against released games are diagnostic. Keep asset improvements in R11 separate.

| Feature versus Unreal/Khronos | Baseline weakness | Repeatable exit alongside RT4 |
|---|---|---|
| Global illumination and contact | 1.25/3.75/11.25 m probes, room 3.9/255 but Sponza interior roughly half-lit | Path-traced room and hall ≤5/255, doors, moving and skinned emitters, no leak or long afterimage |
| Reflections and transparent materials | Polished pane 7%, offscreen grass, figures, nodes and ground incomplete | Sweep roughness to 0.3 within 10% of exact rays, inspect through glass and motion |
| Light and shadow density | 512 lights, strongest lamps ~5 ms, sun uses three 2,048 maps, virtual maps absent | Matched dynamic night path, contact, cache invalidation, resolution and moving shadow stability at distance |
| Huge scenes, textures and vegetation | Three 2M cliffs 26.8→16.0 ms, 128-triangle pieces, missing geometry page streaming | Bound VRAM, cold and warm traversal, no holes, temporal seams, skinned LOD pops or missing plant shadows |
| Temporal and atmospheric | Dotted wires, single scattering, 128×72×64 mist | FSR 2 matched-size error and flicker or better, compare TSR clips, altitude, through-cloud depth and transmittance |
| Material, display and presentation | Graph holes, HDR display unproven, two viewport paths | RT1/2, MP1, calibrated SDR/HDR step wedge, identical fixed-frame pixels in game and both Studios for same backend |
| Reference operations | B's own CPU-vs-GPU and acknowledged Khronos mismatch, C/D split | Reproduce B BRDF, tone, two blends, clip/edge and C visibility tests on successor, plus wrong-result controls |

**RT4 · sustained 60 FPS at 1920×1080 high.** Run the built `broadsword-game --level levels/day.bslevel --quality high --gpu-time unlimited --stats` from the Foundry example, repeat matched recorded walks in Bistro day/night, Wood under firs, Foundry and Night Watch. Select device via `WGPU_ADAPTER_NAME` where honored and confirm the logged backend, viewport and internal size every frame. Collect CPU, GPU and end-to-end frame distributions after warm-up with the same timed path and at least three repeats. Include streaming and report cold-start hitches separately. Use actual traces if the overlay gives only averages. Proposed native p95 ≤16.7 ms, p99 ≤20 ms with sustained ≥60 FPS on RTX 4050 Laptop. Keep 740M native and reconstructed scalable scores separate. Separately measure the v1 `play/gpu/display.rs` 12 ms budget and the v2 `world/looks.rs` and editor `level-screen/src/stage.rs` 8 ms budgets down to half linear resolution. Never credit upscaled output as native.

| Prior timing, ms | RTX 4050 Laptop | Radeon 740M |
|---|---|---|
| Bistro day / night | 5.7 / 7.7 | 45–48 / 39–41 |
| Wood | 4.5–6.5, 9.2 under firs | 41–46, separate temporal figure 31.8 |
| Foundry / Night Watch | 4.5–6.5 | 29 / 24.6 temporal |

These figures do not establish tails. The 740M misses native budget. Qualify the separate scalable preset under D01/D06. Report 30 FPS native and 60 FPS reconstructed targets independently.

**MP1 · real-time to film.** `realtime_material_parity` currently compares two path-tracer seeds. Keep that as a sensitivity check. The external `acceptance` swatches are B CPU, and `--require-25-captures` sets an unread variable. Capture A's actual `capture_v1` buffers and compare in matched linear space against converged film swatches, relative RMSE ≤0.05. Reject missing or substituted origins. Prove the judge fails altered roughness and color. Preserve old tests before moving any file.

**FT1–3 and DN · film.** The following local IDs cover survey 01's CY, FT, MP and DN cases.

| Proof | Procedure and decision |
|---|---|
| FT1 · Cycles | Pin Blender/Cycles externally. Export common USD/glTF and verify translated materials. Run indoor, hall, glass, hair, skin, caustic, outdoor and motion scenes. Match optics, bounces and color. Build converged references with independent seeds. Compare equal wall time including preparation, separately trace-only, CPU to CPU and GPU to GPU, denoising off first. Require linear relative RMSE and perceptual error no higher than Cycles within measured reference spread per scene. Keep furnace and brute-force oracles in `F/reference/SUITE.md` |
| FT2 · Embree | Set `FORGE_FILM_EMBREE` to the Embree 4 library directory, `FORGE_THREADS` to 1 then 6. Use `E(path-tracer/tracing) -- picture hall 4 5` across six scenes at 1, 4 and 64 spp and separate `tracing bending` refit. Compare best and median tree plus rays, build alone, memory and image spread. Repeat on another CPU and Windows. Prior combined speed 1.08–2.37×, careful builds 1.5–3.1× slower. Seek no slower combined in every cell, careful builds ≤2× and quick ≤1.2× where applicable. Correct misses or obtain a quantified exception |
| FT3 · production | Compare Beer–Lambert transmittance, moving shutter edge and displaced sphere against equations and Cycles. Exercise ray-query and compute fallback, volume lighting, light linking, guiding, adaptive convergence in `usd_rt.rs`, job interruption/resume, AOVs, Cryptomatte and EXR in another reader. A working turnaround flag does not prove film support |
| DN · OIDN | `E(path-tracer/cleaning)` with `-- make DIR`, `-- judge DIR`, `-- time DIR`. Both Intel variants, CPU/GPU net and filter fallback. Original nine scenes influenced selection among eight nets. Freeze new unseen scenes before training. Require own result at least as good as the better Intel score per scene on both FLIP and brightness error at 1/4/16/64 spp. Inspect 4 spp hall, dark room, glass and hair blind. Current 4 spp FLIP 0.077 vs 0.076 and brightness 0.072 vs 0.066. Time 1080p CPU ~0.8 s vs 0.99 s raw/2.2 s in jobs, own GPU 0.35 s. A fast fallback does not qualify a default change |

**LOD · before X6.** Compare J and S against identical uncut geometry at equal triangles, pixel error, full-mesh distance, approach jump, piece count, cliff build, individual calls and 1/6-thread output identity. S reports 1.4–16% fewer triangles and comparable 1.6–1.9 s cliff builds at six threads. Preserve regressions in the decision packet. Wood and Bistro distances are 4% and 12% worse, house and fir still jump, boulder pieces rise 3.5%, small models on one thread are about a third slower and individual calls 2–4× slower. Reproduce 289 renderer and 620 game consumer results on the proposed combination. Fix or ask for an explicit exception per discrepancy.

<a id="physics-proof"></a>
### 6.4 Physics and game qualification

**B0 setup.** Use `platform/game-physics/bench/{README.md,scene.rs,compare.py}`. In a fresh `RUN` with empty `bin/` and `scenes/` directories run `cargo build --locked --offline --release -p game-physics --example parity_bench` then `cargo build --locked --offline --release -p bodies --example parity_bodies`. Stage the two binaries under `bin/` alongside a preserved `parity_rapier` from `origin/linux/w36/start-2` (`ad1168fd`), `jolt_bench` and `box3d_bench`. Use the CMake project in that bench directory with `-DJOLT_DIR` and `-DBOX3D_DIR` pointing to approved external sources and `cmake --build` with `--parallel 2`. The historical `platform/game-physics/Cargo.toml` defaults to `parallel`. Only `cross-platform-determinism` activates `rapier3d/enhanced-determinism`. Measure both builds separately, retain binary hashes and do not infer which flags a saved run used. Preserve the common judge, seeds, time steps and reported settings. Run separately on each OS.

```bash
"$RUN/bin/parity_bench" dump "$RUN/scenes"
cargo run --locked --offline --release -p destruction-kit --example pile_scene -- "$RUN/scenes/pile.scene"
python3 platform/game-physics/bench/compare.py "$RUN" 5 column,pyramid,rain,hulls,ragdolls,pile 1,6 ours box3d jolt rapier
cargo run --locked --offline --release -p destruction-kit --example scene_bench -- walls10 6
cargo run --locked --offline --release -p bodies --example fuzz -- all 10000
```

The last four comparison arguments are **separate words**. Expect 6 × 2 × 4 × 5 = **240 complete JSONL results per OS**, five per unique cell in fresh `runs.jsonl`. Check every judge value, hash, return code and `steps` numerator against denominator. The script may omit a failed child, use the best worst-step figure, or read previously appended results. Its 60 s wall stop may truncate simulation. Retain all raw rows, count timeouts as incomplete and investigate separately. The `rigid-body` adapter uses eight substeps. For this benchmark use four substeps for Bodies and Box3D, Rapier defaults, Jolt 10/2 and 0.02 m slop. Report Jolt deterministic build separately. The kilometre-high column is a stress case. Use pyramid to assess stacking. Add a separate matched vehicle run against Jolt. Box3D lacks that vehicle.

| Case | What B5 examines before X7 |
|---|---|
| PH1 · determinism | Exact repeat of the same engine across 1/2/4/6 workers, Linux and Windows x86-64. Compare `platform/game-physics/tests/fixtures/cross_platform.hash`, `rigid-body/src/bin/replay_probe.rs` with stack1000 and driven fixtures, saved-state continuation, event streams and rehearsal checksums. Record real pool size. If a test fixes one size, add coverage for the others. Isolate first differing tick. Different engines are compared numerically |
| PH2 · accuracy and survival | `rigid-body/tests/blackbox_acceptance.rs` covers the `new_determinism_oracle` route. Run equivalent stack, replay, contact, step and joint assertions on actual `RigidBackend::Bodies` too. Pyramid 1,015 boxes over 60 s, overlap ≤1 mm and 10 s drift ≤6.5 mm. Ragdolls 16 seeds, joint gap ≤30 mm. Separate 64-ragdoll test sleeps all 704 limbs within 6 s. 1,000 hulls ≤15 mm settled. At 42.5 kJ and 4×1, seven-step residual 5,812 vs 4,911 J exceeds proposed ±15%. Check 16×16 convergence. Repeat 9,000 throws and 10k fuzz, preserve two transient >3 cm events, worst 13 cm, as regressions to examine. Zero persistent tunnelling, NaN or explosion. Resolve 1–3 mm sticking and fast spin on stated scales |
| PH3 · performance | On quiet 1T/6T compare like means, medians and p99. Seek ≤Rapier on every common bench and game scene including walkers, cars, balls, resting/falling limbs and walls before/after second blow. 6T aim ≤1.10× Box3D for rain mean (1.86/1.78 ms prior) and ragdoll p99 (0.91/0.67 ms, strict ratio gives 0.737 ms at that baseline). Require ≤1.5× same-run Box3D RSS, investigate pile 13 MB and rain 40 MB separately. Vehicle path, contact and time at least match Jolt. Prior measurements at load 6–23 and older Dec 24 regressions warrant repeat |
| PH4 · spatial queries | `T(mesh-kernel)` plus `E(mesh-kernel/mesh_queries)` and brute-force ray/overlap/distance and nearest tests on small loose triangles, degenerate, extreme-scale and large indexed sets. Check witnesses, tolerances, tie ordering, construction, memory and p99. Resolve the reported 30–100 ns loose-case deficit or record an explicit exception. Validate all downstream fracture, mesh, pick and collision users with reference adapters externalized |

**Game and authoring.** Use `broadsword-game --level LEVEL.bslevel --rehearse FILE` twice per script, capture expected lines, exit and checksum, compare across OSes. Reconcile the 21 listed scripts (14 Foundry, one Skid, two Wood, three Ferry, one Night Watch) with the repository and add `platform/game-script/examples/key_and_door` with `levels/gate.bslevel` and `rehearsals/{win,lose,together,german}.txt` separately. Check actual rendering, keyboard, controller, audio, save, load and reconnect on clean second machines. From Foundry export with `broadsword-game --level levels/menu.bslevel --export NEW_FOLDER`. Inspect `export_manifest.json` and bytes for portability, SDK absence, packed textures, licenses and unrelated-draft canaries. Prior Linux Foundry figures of 15 s export, 157 MB, 1.9 s open and 352 MB peak are baselines. Test `--manifest` smoke, `--play` and live v2 separately. Include real two-PC mixed-OS multiplayer with packet impairment and recovery. Record human and agent tasks without coaching.

### 6.5 Professional and hardware evidence

| Area | Independent witness alongside the §4 commands |
|---|---|
| UI and hardware | Actual X11, Wayland and Win32 sessions at 100/150/200%, multiple monitors and DPI changes, all 34 UI goldens, lost focus, docking recovery, portal/native dialogs, tablet, touch, controller, IME, clipboard, RTL and keyboard-only completion. AT-SPI with Orca and UIA with a human Windows screen-reader user. Verify the window is visible and contents update. The join scripts clear `DISPLAY` and `WAYLAND_DISPLAY` and `linux_studio_window` can return success after `SKIP`. Re-run on a live display with the desktop SDL build. CI's dummy audio/window backend cannot establish physical results. Record input-to-present and dropped frames |
| Image and color | W3C/PDF blending equations, Krita layers and high-speed tablet recording. OCIO CPU vs Vulkan and DX12 on 12 patches plus 10,000 colors, ramps, ICC and HDR. Headless Blender bakes, Skia SVG, glyph shaping and published Unicode tests. Verify saved and reloaded work, undo under pressure and decode limits |
| Codec and movie | For pinned `ffmpeg-lgpl` 9.1 and each approved successor, compare `ffmpeg -buildconf`, `-decoders`, `-encoders`, `-formats` with registry and actually loaded libraries. Exercise approved depth/chroma/range cells per provider, NVDEC decode, VA-API, Windows hardware, separate supported encoders and `BROADSWORD_FORCE_SW_CODECS=1`. Confirm explicit refusal after legacy removal. Inspect `ffprobe -show_streams -show_frames` tags and PTS, exact lossless frames, PSNR/SSIM against pinned external CLI otherwise. Burn frame numbers into a 10-minute 4K source and place known audio impulses. A second editor must recover every frame and sync. Existing 18,000-frame manifest hashes do not demonstrate decode |
| Audio | Cable loopback, input consent, 128-sample buffer, hot unplug and one-hour xrun log per OS. Null deterministic stems against second host, record plugin versions, PDC and R128. Separate file decode, DSP, device and display delay |
| Geometry and engineering | `usdchecker` and composition diff, Blender export/reopen, FreeCAD plus independent STEP and dimensional witness, SolveSpace residuals, gerbv/KiCad rule checks. Separate same-library agreement from independent truth. Compare each numerical method to equations and published convergence. Freeze mesh/time step, units, loads and residual norms before comparisons with SciPy, CalculiX and OpenFOAM |
| Matrix and GIS | Run unchanged approved numeric exercises externally with `octave --quiet --no-gui SCRIPT.m`. Compare values, shapes, complex signs and plots to N6 output. In QGIS processing and GDAL CLI use the same CRS operations, axis order, grids, nodata, pixel center and resampling. Compare feature IDs, topology, area, raster samples and georeferenced print scale. Require actual PROJ/GDAL libraries, then test missing-grid behavior |
| Crash and fluids | `domains/physics/crash-sim/validation/CALIBRATION.md` reports 0.4244 on B, M5 had zero passing A points and 67.5% pulse-duration error vs 2%. The B set was consumed in `tests/cora_baseline.rs`. Freeze inputs and model before an independent custodian opens new permitted NHTSA data. Record pulse, duration, energy, intrusion and crush channels, show every miss. Preserve Ritter height L1 0.0356 ≤0.10 and closed drift 1.03e-14 ≤1e-6 beside the new physical 3D fluid comparison |
| Dev and installed operation | Real rust-analyzer, LLDB-DAP and user-visible debug stop, then witnessed self-hosting. On a non-developer account test paths with spaces and Unicode, unavailable SDKs, offline start, read-only originals, relocation, interrupted save and rollback. A private installation rehearsal carries no publication permission |

The tooling survey's **V1–V8** proposals map to I1/I5 for versioned orchestration and skip accounting, I4 for case records, image diff, performance reports and reference receipts, I5/G9 for rehearsals and H6 for the human checklist. Those survey identifiers are independent of §4's media IDs. Until approved, use existing commands and preserve reports without introducing process files.

<a id="decisions"></a>
## 7. Gated Decisions Register for Lazlo

**DECIDED · 2027-01-01.** The [council record](DECISIONS-2027-01-01.md#integration) gives the reasoning, votes, dissent and revisit conditions for every item. A decision to hold or retain settles direction while proof and specific authority remain outstanding. No merge, dispatch, new mandatory limit, release or source deletion follows automatically.

<a id="deletions"></a>
### 7.1 Code deletions

**Now** · Correct obsolete claims, contain restricted fixtures and reclaim only verified disposable outputs after preserving unique evidence. [Cleanup scope](DECISIONS-2027-01-01.md#now) lists seven candidate edges for dual-OS checks. Keep all active renderers, the reference crate and both physics dev-dependencies. Main integration itself counts as deletion wherever it loses behavior.

**Parity-gated** · Preserve public contracts, tests, files, independent comparisons, rights and rollback. Present exact changes, proof and review for each removal to Lazlo. List approved removals in the eventual commit. Changing a default leaves its predecessor in place until separately authorized.

| Decision record | DECIDED · 2027-01-01 |
|---|---|
| [I0](DECISIONS-2027-01-01.md#i0) | Pin M/J/S and root separately, preserve scripts and evidence, record rollback. |
| [I1](DECISIONS-2027-01-01.md#i1) | Verify all 100 members, omitted Desktop suites, actual backends and recovery. |
| [I2](DECISIONS-2027-01-01.md#i2) | Isolate `ca641e1c` with the unchanged assertion. Land the fix alone only if needed and approved. |
| [I3](DECISIONS-2027-01-01.md#i3) | Contain Kitchen before fetch or cache. Reconcile public assets, SDKs, receipts and notices. |
| [I4](DECISIONS-2027-01-01.md#i4) | Freeze independent cases, rights, exact versions, raw results and failure controls. |
| [I5](DECISIONS-2027-01-01.md#i5) | Preserve PR coverage, shard Windows and qualify native Linux. Separate format-only work. |
| [I6](DECISIONS-2027-01-01.md#i6) | Qualify J as one recoverable merge after logical review, I0–I5 and Lazlo's approval. Preserve or hold unapproved losses. S stays separate. |
| [X1](DECISIONS-2027-01-01.md#x1) | **Gated** · Keep `domains/render/render`, both blends and all fixtures. Require R8, R12, D23 revision and written approval. |
| [X2](DECISIONS-2027-01-01.md#x2) | **Gated** · Preserve live D and C evidence, W19-A and five CPU helpers. Separate R7/R8/R12 proofs and approvals. |
| [X3](DECISIONS-2027-01-01.md#x3) | **Gated** · Keep CPU, legacy and four-view previews through R12, D14, smoke, screenshots and GPU-less recovery. |
| [X4](DECISIONS-2027-01-01.md#x4) | **Gated** · Keep root Embree manifest, config, SDK and recipe until I6, FT2 disposition and independent reference access. |
| [X5](DECISIONS-2027-01-01.md#x5) | **Gated** · OIDN stays first. Default after DN, loader, package and weights only after R12 and individual migration. |
| [X6](DECISIONS-2027-01-01.md#x6) | **Gated** · Rebase S independently, resolve conflicts, pass R10/R12. Keep dev comparator, packed glTF and credits. |
| [X7](DECISIONS-2027-01-01.md#x7) | **Gated** · Retain Rapier and Parry dev-deps through PH1–4/B5 and external benchmarks. Explicit written approval for each. |
| [X8](DECISIONS-2027-01-01.md#x8) | **Gated** · Preserve BSLEVEL 1, Habit, kinematics, panels, Win32, event stream and LL/debugger consumers through G9/U6/T3. |
| [X9](DECISIONS-2027-01-01.md#x9) | **Gated** · Migrate legacy software decoding, CLI, audio and SDK paths individually under Q5 and V1/V3/V6/M4. Keep CPU oracle. |
| [X10](DECISIONS-2027-01-01.md#x10) | **Limited now** · Only proven disposable outputs after preserving evidence. Gate readers, bridges, fallbacks and tests. Protect archives, live SDK aliases and receipts. |

**Embedded changes.** [I6 audit of `3ea413e6`](DECISIONS-2027-01-01.md#embree-audit) covers TreeAccel, `--cpu-rt`, swarm checks, the 1.5–3.1× careful-build regression, physics adapters and missing deletion records. Require FT2 or a quantified exception and compatibility proof before destructive integration. X4 remains separate.

**X1 paths missed by Cargo alone.** R8 must cover `host/desktop-studio/src/dcc_stage.rs:3989,4021`, `src/project_docs/dcc_stage.rs:322` and Desktop `tests/art/dcc_stage_e2e.rs:546`, `tests/art/stage_references.rs:475` (compile-time `include_bytes!`), `tests/project/portable_sources.rs:579`, `tests/agent/palette_package.rs:403` (`cube.obj`), plus `domains/game/project-screen/tests/pictures.rs:169`. Audit citations in `platform/gpu/src/scene/renderer.rs:4462` and `platform/gpu/tests/scene.rs:184`. Preserve source/attribution records in both notices and traceability for 0.2, 0.9, 2.5 and 3.5 in `B/ROADMAP.md`.

**X6 conflict handoff.** The reported conflict set is `THIRD_PARTY_NOTICES.md`, `core/agent-api/src/capabilities.rs`, `docs/stage7/CAPABILITY_CONTRACT_SPEC.json` and `host/desktop-studio/src/providers/geometry.rs`. Recompute against the actual integration parent. One integrator reconciles the capability and dependency facts with I3/L6.

**X7 exact boundary.** M has normal `rapier3d` edges in `domains/physics/{rigid-body,crash-sim}` and `domains/game/game-runtime`, normal `parry3d` in `core/mesh-kernel` and transitive Parry via Rapier. J has root `Cargo.toml:30` for Rapier only, both lock entries and the dev declarations in §2.2. Check `domains/physics/rigid-body/{examples/backends.rs,tests/rapier/mod.rs}` and all test-module inclusions. Check legacy `host/desktop-studio` bridges and provider capability text against the selected backend. Check `core/mesh-kernel/{examples/mesh_queries.rs,tests/parry/mod.rs,tests/spatial_facade.rs,tests/structure.rs}` for affected adapters and structural assertions. Retain valid tests and their independent comparisons. If approved, one manifest owner regenerates the lock through Cargo and reviews the minimal dependency diff. Re-run `cargo tree --workspace --locked --offline -e normal` and `cargo tree --workspace --locked --offline -e all --target all`, review each `--invert` query while present, then check all manifests, source, lock and features. Distinguish historical credits from code references. Any remaining transitive edge keeps complete retirement open. Repeat PH1–4, crash, game, mesh and Windows checks after the change.

### 7.2 Architecture and product choices

[I0–I6](DECISIONS-2027-01-01.md#integration) above settle the integration and verification choices. Product commitments use these references and scope decisions.

| Decision record | DECIDED · 2027-01-01 |
|---|---|
| [R0/F0/B0](DECISIONS-2027-01-01.md#r0) | Pin licensed products, every case and both OSes. Native RTX 4050 Laptop 1080p High 60 FPS, 740M scalable separately. See [matrix](DECISIONS-2027-01-01.md#measure). |
| [A1](DECISIONS-2027-01-01.md#a1) | Memory-budgeted snapshots, undo and branching. Recover retained states through 10,000 edits under pressure. |
| [R9/G1](DECISIONS-2027-01-01.md#r9) | One `platform/gpu` device scheduler, shared motion vectors and recovery. Preserve CPU jobs. |
| [F2](DECISIONS-2027-01-01.md#f2) | Own sparse volumes and offline film features. Keep compute traversal beside optional ray queries. |
| [DN](DECISIONS-2027-01-01.md#dn) | Keep OIDN until `clean_net` matches both metrics per unseen scene at 1/4/16/64 spp. |
| [U1](DECISIONS-2027-01-01.md#u1) | Linux SDL3 and native Win32 windows. Qualify Windows SDL3 devices. Keep `rfd` and fixed events. |
| [U2](DECISIONS-2027-01-01.md#u2) | Keep egui and docking through v1. Own precise text and vector work. Revisit toolkit at P3. |
| [B4](DECISIONS-2027-01-01.md#b4) | Bodies for modern play. Keep v1 kinematic default, ten joint families and f64 oracle. Compare wheel methods with Jolt. |
| [G2–G4](DECISIONS-2027-01-01.md#g2) | Own navigation and animation. Keep Luau, checker and existing clip providers during qualification. |
| [G5](DECISIONS-2027-01-01.md#g5) | Direct play, opt-in LAN discovery and authoritative servers. Defer services, relay, migration and voice. |
| [G6–G9](DECISIONS-2027-01-01.md#g6) | General offline playable package, controllers, languages and multichannel audio. Preserve Habit and smoke separately. |
| [K1/K2](DECISIONS-2027-01-01.md#k1) | Own mesh and scene semantics. Preserve MaterialX data, gate mappings, defer Draco and Alembic. |
| [K3](DECISIONS-2027-01-01.md#k3) | Rust for proven USD subset. Native provider for advanced composition on independently authored fixtures. |
| [K4–K6](DECISIONS-2027-01-01.md#k4) | Own procedural rigging and clean-room modelling, no Sculta inputs. Gate optional verbs. Use atomic live revisions. |
| [C1](DECISIONS-2027-01-01.md#c1) | Dynamic unmodified OCCT for exact work. Faceted preview only. P2 analytic research and P3 retirement target. |
| [C2–C4](DECISIONS-2027-01-01.md#c2) | Own sketches, history and analytic hidden lines. OCCT comparison or qualified fallback. DXF/PDF first, DWG held. |
| [Z2](DECISIONS-2027-01-01.md#z2) | Keep PROJ/GDAL. Rebuild without GEOS and prove shared lower-layer overlay and driver parity. |
| [T3/H6](DECISIONS-2027-01-01.md#t3) | Detect host LLDB with consent. Pinned development SDK only. Retain full ArcGIS Pro and RustRover targets. |
| [S3/N2/E2/C5](DECISIONS-2027-01-01.md#s3) | Independent research, licensed data and physical evidence for claims. Keep 256 CFD and 8,192-element limits pending proof. |

### 7.3 Legal, licensing and codecs

The [rights record](DECISIONS-2027-01-01.md#legal) governs each artifact. No GPL linking. Outbound terms, patent review, permission to redistribute and actual release remain separate.

| Decision record | DECIDED · 2027-01-01 |
|---|---|
| [Outbound](DECISIONS-2027-01-01.md#outbound) | D02/R1 hold · Lazlo selects terms. Metadata and publication require separate authority. |
| [Receipts](DECISIONS-2027-01-01.md#receipts) | I3/D03 · Reconcile each OS, loader, source, companion and asset. Audit already public content. |
| [LGPL](DECISIONS-2027-01-01.md#lgpl) | Unmodified dynamic libraries only, matching source, notices, debugging rights and actual substitution. |
| [OCCT](DECISIONS-2027-01-01.md#occt) | Keep the verified exception and dynamic bridge. Minimize Windows FreeImage/libraw and check font dependencies. |
| [GIS](DECISIONS-2027-01-01.md#gis) | Retain MIT cores, verify removal of GEOS, libiconv, FreeXL and SpatiaLite. Preserve grid and database terms. |
| [MPL](DECISIONS-2027-01-01.md#mpl) | Symphonia source and notices now. Replace the pinned eight-package family after G8/M4. |
| [USD](DECISIONS-2027-01-01.md#usd) | Keep all OpenUSD terms, verify RapidJSON scope, OCIO static set, oneTBB, LLVM, Python and SDK notices. |
| [Kitchen](DECISIONS-2027-01-01.md#kitchen) | Stop automatic acquisition and caching. Pixar Kitchen EULA overrides TOST metadata. Replace independently at equivalent scale. |
| [Credits](DECISIONS-2027-01-01.md#credits) | Record permissive license arms, vendored sources and surviving method credits after removals. |
| [Assets](DECISIONS-2027-01-01.md#assets) | Require per-use rights for vehicle and test data, pictures, models, training sets, fonts and exports. |
| [Standards](DECISIONS-2027-01-01.md#standards) | CLAP first. Hold VST3/ASIO pending review, no assumed VST2. Review method patents, libraries and tooling. |
| [FFmpeg](DECISIONS-2027-01-01.md#ffmpeg) | Dynamic LGPL 9.1 and BSD OpenH264 2.6.0 confirmed. Correct stale Gyan note, remove GPL CI fallback with both probe fixes. |
| [Q1](DECISIONS-2027-01-01.md#q1) | VP9 + Opus WebM delivery, FFV1 + FLAC MKV master. AV1 decode first. Qualify each library. |
| [Q2](DECISIONS-2027-01-01.md#q2) | Reproducible mingw-w64 Windows and Linux source allowlists. Verify actual builds before retiring the prebuilt. |
| [Q3](DECISIONS-2027-01-01.md#q3) | Remove source OpenH264 at WP-1b. No Cisco downloader in v1. Clear platform use per device and operation. |
| [Q4](DECISIONS-2027-01-01.md#q4) | Exclude bundled AVC, HEVC, VVC, AAC and restricted long tail. Review VPx, AV1, MPEG audio and professional marks. |
| [Q5](DECISIONS-2027-01-01.md#q5) | Migrate scripts, platforms and callers before retiring `FfmpegBundledLegacy`, obsolete exports and CLI paths. Preserve errors and relink. |

**Codec migration.** Keep [the codec design](../../../../../review/backlog-wave/CODEC-design.md) as implementation context. WP-2/3/4 exist on J. Follow the [Q5 migration sequence](DECISIONS-2027-01-01.md#migration) for WP-1a, WP-5, WP-6a–e and WP-1b. Check Desktop `media_export.rs:563–590` and NLE `movie/mux.rs:99–121` against the registry. Linux `--disable-autodetect` leaves libvpx, SVT-AV1, libaom, dav1d, libopus and libvorbis gaps. Use the [staged Windows flags](REPLACEMENT-PLAN.md#ffmpeg-evidence) to plan encoder, decoder and link-mode checks. Verify live behavior separately. Retain the old Gyan 4K30 p99 of 28.47 ms only as historical data. Replace the positive OpenH264 requirement at `B/scripts/check_licenses.py:359–360` together with the build recipe and its license test at WP-1b.

<a id="guide-decisions"></a>
### 7.4 Decided D01–D29 blockers

**All 29 directions are decided.** The historical guide IDs remain stable. The linked records specify what can proceed and what still depends on proof or authority.

| Decision record | DECIDED · 2027-01-01 |
|---|---|
| [D01](DECISIONS-2027-01-01.md#d01) | Private offline desktop pilot for Lazlo, English first on Linux and Windows x64. Keep wider targets. |
| [D02](DECISIONS-2027-01-01.md#d02) | Hold outbound license and metadata for Lazlo's written terms. |
| [D03](DECISIONS-2027-01-01.md#d03) | Hold bundles until per-OS receipts, source, asset and notice checks pass. |
| [D04](DECISIONS-2027-01-01.md#d04) | Signed relocatable archives, manual reversible upgrade. Signer, service and publication held. |
| [D05](DECISIONS-2027-01-01.md#d05) | $0 incremental paid spend, full curated checks, timed native shards and isolated physical benchmarks. |
| [D06](DECISIONS-2027-01-01.md#d06) | Per-case thresholds, independent proof, accessibility, recovery and zero default telemetry. |
| [D07](DECISIONS-2027-01-01.md#d07) | Legacy readers, opt-in `.bsproject`, 8 MiB inline, atomic manifest last, Save As migration. |
| [D08](DECISIONS-2027-01-01.md#d08) | Immutable owner-bound revisions, conflict refusal and explicit relink. Transfer current dependencies by default. |
| [D09](DECISIONS-2027-01-01.md#d09) | Inert opening, offline default and revocable local grants per endpoint, path and executable. |
| [D10](DECISIONS-2027-01-01.md#d10) | Keep ≤900 entries, default token tests and 880 standalone check. Account for opt-in separately. |
| [D11](DECISIONS-2027-01-01.md#d11) | Label the 30-frame pattern reel. Expose timeline `media_deliver` and version delivery changes. |
| [D12](DECISIONS-2027-01-01.md#d12) | CLI and workflows block. Background UI defaults only after cancellation and stale-result proof. |
| [D13](DECISIONS-2027-01-01.md#d13) | Publish feature matrices and limits. Use clear refusal or labeled proxy on unsupported fidelity. |
| [D14](DECISIONS-2027-01-01.md#d14) | General playable v2 export with offline launcher. Preserve v1, Habit and smoke paths. |
| [D15](DECISIONS-2027-01-01.md#d15) | Retain CRS, units and reversible origin. Keep 30 m and 10 m artifacts distinct. |
| [D16](DECISIONS-2027-01-01.md#d16) | Voxel displacement and volume trends only. No peak stress or safety claim. |
| [D17](DECISIONS-2027-01-01.md#d17) | Illustrative until independent numerical, physical and qualified process review. |
| [D18](DECISIONS-2027-01-01.md#d18) | W18-A then B for resize and DPI. Evaluate C docking separately. |
| [D19](DECISIONS-2027-01-01.md#d19) | Confirmed drop with retained browser and native dialogs. |
| [D20](DECISIONS-2027-01-01.md#d20) | Compare SDL3 and WASAPI to existing Windows behavior. Prove consent, latency and unplug. |
| [D21](DECISIONS-2027-01-01.md#d21) | Isolated CLAP inserts first. Defer general editor plugins. |
| [D22](DECISIONS-2027-01-01.md#d22) | Shared production GPU and compatible facade where needed. Keep W19-A and both witnesses. |
| [D23](DECISIONS-2027-01-01.md#d23) | Retain renderer and both blend contracts. Strict mode additive. X1 still gated. |
| [D24](DECISIONS-2027-01-01.md#d24) | Pilot one grammar with identical errors. Keep soft-body JSON. |
| [D25](DECISIONS-2027-01-01.md#d25) | Defer eight foundation edges and five additional candidates pending measured benefit. |
| [D26](DECISIONS-2027-01-01.md#d26) | Fix rollback now. Pilot one bridge after fault-equivalence proof, keep wrappers. |
| [D27](DECISIONS-2027-01-01.md#d27) | Prioritize film, physics, destruction and direct play. Bound research by evidence and demand. |
| [D28](DECISIONS-2027-01-01.md#d28) | Accept [30 named additions](DECISIONS-2027-01-01.md#delta), wgpu 30 and scoped vendor changes. No blanket exceptions. |
| [D29](DECISIONS-2027-01-01.md#d29) | Additive resize, IME, text and drop adapter. Preserve copyable fixed stream. |

<a id="effort"></a>
## 8. Rough Effort, Risk Register & Process Recommendations

### 8.1 Capacity planning

These are bottom-up planning ranges for the stated work, including ordinary tests, cross-family review and evidence preparation. Survey scales differ, from agent-days for tooling to human engineer-weeks for geometry. The estimates below normalize scope to engineer-weeks and include product wiring. They are estimates by the roadmap author. Measure the first integrated batches before forecasting dates. A plus marks work whose upper bound could grow with unresolved research or professional feature discovery.

| Phase | Tracks | Engineer-weeks | Main uncertainty |
|---|---:|---:|---|
| 0 Integration | 7 | 11–23 | Unknown Windows failures and SDK access |
| 1 Rendering | 25 | 85–175 | Scene coverage, Desktop migration, volumes, film, denoising, approvals |
| 2 Physics and game | 16 | 45–89 | CCD, vehicle and tail behavior, networking, two-machine play |
| 3 Authoring | 7 | 26–51 | Project identity, migration and discovery by real users |
| 4 UI | 6 | 22–43 | Windows devices, nine migrations whose page work is budgeted below |
| 5 Art | 7 | 34–68 | Out-of-core canvas and full-frame sculpting |
| 6 Simulation | 5 | 48–88+ | New empirical data, nonlinear vehicle and 3D fluid work |
| 7 Media | 8 | 43–84+ | SDK rebuild and GPU compositor |
| 8 Audio | 5 | 23–46 | Physical latency and plugin isolation |
| 9 Geometry and DCC | 8 | 48–94+ | Topology, scene composition and authoring depth |
| 10 Engineering, Geo and Dev | 23 | 192–380+ | Professional solvers, parts, calibration and breadth |
| 11 Foundations and closure | 6 | 23–48 | Mixed-workload failures and optional pilots |
| **All rows** | **123** | **600–1,189+** | Includes conditional X1–X7 and H5 |

The sum includes alternative-dependent work to show exposure. Phase 1 is **78–159** before its six retirement rows (7–16). The first physics block B0–B5 is **13–26**, plus X7 at 1–2. Re-estimate each gated removal after the file inventory. X8–X10 cover decisions inside other tracks and separate cleanup beyond measured scopes. No price or duration is assigned to legal review, licenses, reference purchases, outside lab queues, a new toolkit from scratch, public release operations or full replacement of the SDK stack. Never add all 305 cards or the license plan's independent replacement estimates on top.

**Forecast by measured bottleneck.** Begin with the slower of dependency-chain time, total work divided by observed independent throughput, and reserved build/hardware time. Add known approval and provisioning waits that cannot overlap. Five agents do not equal five full-time engineers. A warm join subset took roughly 40 minutes (another run about 90 minutes), before complete Windows and Linux validation. Record queue and actual gate durations per batch, including failed attempts. The likely first long chain is R0→R9→R7→F5→R12 alongside F0→F1/F2→F3→F5. Then B5→X7 decision→G9→L7. The longer product tail can run through N1→N2/N3→N4→N7→U6→H6. Start the necessary interfaces while earlier reviews run.

### 8.2 Operational risks

| Exposure | Earliest signal | Owner and response |
|---|---|---|
| Critical · losing work or false green | Original changes after failed open, publish or restore, shared target, unexpected early return | I1/L1 stop the affected claim, reproduce on a copy with an injected failure, preserve originals and fix before scope expansion |
| Critical · unapproved changes inside merge | Branch changes defaults, removes an API, moves a runtime dependency or rewrites old assets | I0/I6 split the disposition by change, compare exact parent, test migration and retain a recoverable baseline |
| Critical · unverified Windows behavior | Red instancing test, later suites absent, blank WARP or headless result | I2/I5 expose all failures, provision both OSes, reserve native GPU, input and audio sessions early |
| Critical · distribution conflict | SDK or output contradicts receipts or codec policy | I3/V1 hold affected packages, reproduce feature lists and satisfy D02/D03 and Q1–Q5 conditions before delivery |
| High · benchmark bias | Only medians, stale captures, changed scene, training leakage, timed-out steps or a self-comparison | I4/R8/B0 use frozen independent cases, unrounded metrics, deliberate faults and all attempt counts |
| High · device or build pressure | Target growth, throttling, swap, queue delays, repeated Studio links | Integration owner reduces simultaneous memory load, reuses isolated warm builds, schedules quiet measurements and protects unique logs |
| High · shell drift | A command or save differs across button, script, agent or host | U3/L1/L6 run one operation matrix on real documents and compare revisions, undo, failures and reopen |
| High · physical model overclaim | Fit to previously seen data, mesh-dependent peak or unqualified machine code | S3/N2/C5/E2 keep experimental scope explicit, obtain fresh blind inputs, separate simulation from engineering authority |
| High · open-ended scope | Unknown reference capability, unbounded solver work or a new integration edge | Track owner decomposes into one reference exercise, one kernel result and one user workflow. Re-estimate, keep the unfulfilled row visible |
| Medium · model and review drift | Missed seeded bug, repeated fixes, vendor error scored as bad work, reviewer wrote a patch | Independent reviewer reconstructs the case, checks raw logs and assigns a fresh opposite-family review for authored fixes |

### 8.3 Apply Idea's research where it changes delivery

Use the stage numbering in [stage-specs](../../../../../review/parity-roadmap/inputs/stage-specs.md), with [specs](../../../../../review/parity-roadmap/inputs/specs.md) for commands, [research methods](../../../../../review/parity-roadmap/inputs/research-methods.md) for measurement caveats, [IDEAS](../../../../../review/parity-roadmap/inputs/IDEAS.md) for review calibration, [Stage 12](../../../../../review/parity-roadmap/inputs/stage12-model-effort-matrix.md) for routing and the [modelling draft](../../../../../review/parity-roadmap/inputs/forge-agent-modeling-surface.md) only in light of §3's correction. The [Jan 1 parity survey](../../../../../review/parity-roadmap/inputs/IDEA-PARITY-SURVEY-2027-01-01.md) suggests differential testing across areas. These are options for Lazlo, with the mandatory opposite-family review already specified in §4.

- **Stage 0.** Count successful integrated outcomes, attempts, review rounds, model calls, cache misses, uncached/cached input, output/reasoning, wall time, lock wait/hold, peak RSS and confirmed test counts per chore and model. Separate API dollars from flat-rate quota. Record actual effort or provider default. Keep unrelated secrets, endpoints and private project content out of shared logs.
- **Stages 1–3.** In the six heaviest jobs, 73,484,761 ledger tokens covered 526 requests. Prior context accounted for 97.66%. Waiting and build/test triggers accounted for 275 requests and 55.05% of tokens. Prefer one resumable wait to repeated log reads. Use `bs-code`, precise symbols and short ranges, `bs-verify` and changed-crate checks when appropriate. Show counts, exit code, first failure and log path, retain complete raw output. In the proposed wait protocol 75 means pending and 125 a setup/lock problem. Check the installed wrapper's actual status. Never treat a detached or queued process as complete.
- **Stages 4–9.** Preserve stable context, ask for a narrow ownership summary and relevant prior failures. Idea found no adoption of the Stage 5 runner in 75 opportunities or Stage 6 handoffs in 64. Avoid making new packets, handoffs, history pruning, compaction or compression prerequisites. Use `bs-stale` to locate superseded references after approved retirement, not as deletion authority. Diagnose long cache gaps and unnecessary rereads before changing tools.
- **Stages 10–11.** Cold builds in the cited sample took 967–1,840 s versus 142–213 s warm. Desktop targets alone can take 7.2–15 GB. Apply §5's same-checkout reuse and one combined integration run, then isolate regressions by subset. A lock-policy experiment, new capacity or shared mode needs D28. No reviewer shares mutable build outputs across checkouts.
- **Independent checks.** A small Sonnet or Helium read-only pass can locate callers, missed cases and diff boundaries. Give a strong reviewer the expected capability and raw evidence before the author's conclusion. Require a real regression test for each claimed fix. Recheck the changed diff and affected contracts. Reuse prior findings for unchanged, already reviewed work. Do not assign an agent to review its own output. Keep simple tasks together. Idea's reported 2.1–2.4× cost for splitting easy tasks is a reason to measure by task type.
- **Optional differential runner.** I4 could report both implementations on the same recorded input without changing product output. Use Khronos, FLIP/HDR-FLIP, analytic physics, OCCT DRAW, MBx-IF, independently provisioned FFmpeg FATE cases, PROJ `gie`, GEOS XML and USD as permitted. Parallelize independent case preparation and small data comparisons. Keep performance runs isolated. Compare a missing reference and a known bad output before trusting the summary. Separate runner approval from adopting any blocking threshold.

### 8.4 Model and effort experiments

The §4 routes are dispatch recommendations, subject to actual model availability. Preserve the Claude ↔ Gemini reviewer pairing in every experiment. Opus 5.6 `--effort medium` suits a bounded change, `--effort high` implementation and wiring, `--effort xhigh` an unresolved architecture or destructive review. Neon handles heavy work and deep reviews in the other direction. Sonnet 5.6 and Helium or Neon handle tightly bounded tests, adapters and lighter reviews. No model can clear its own work.

| Idea arm | Candidate experiment | Keep constant |
|---|---|---|
| M12-E1 / E2 | Try medium for bounded reviews, then low only for narrowly scoped rechecks where supported | Same reviewer family, writer, case mix and seeded faults. High-risk and deletion reviews retain senior coverage |
| M12-E3 / E4 | High → medium on a small fix, then routine implementation | Same model, same reference proof and review strength |
| M12-M1 / M2 | Compare Sonnet vs eligible Gemini reviewers on equivalent opposite-family changes, then bounded worker tasks under a senior integrator | Match difficulty, effort and explicit ownership. No splitting tiny jobs to raise concurrency |
| M12-M3 / M4 | Try lighter models for log triage and small fixes, then a standard package only if rework stays low | Preserve full product and OS proof, exclude unresolved architecture changes from this experiment |

Idea's weighting model charges output/reasoning at five times base input and attributes 24% of Stage 0 cost to rework. Recheck current rates before cost conclusions. Proposed trial design uses two known fixes, two reviews and one implementation replay first, then changes one variable per roughly four active hours with at least six comparable jobs per active stratum. Measure median and p90 wall time, first-review pass, real bugs caught, fix rounds and cost **per accepted package**, including failed attempts and re-reviews. Separate service errors from task failures while retaining their actual cost. Manually adjudicate ambiguous regex misses and false positives from saved responses. Include a long task that checks constraints at steps 5, 20 and 50+. Treat small samples as provisional. Stop an experimental arm that regresses outside the baseline 95% range, investigate and return to the proven assignment. No automated policy is introduced.

**First handoff to The Blacksmith.** Begin with I0's three-ref diff and preservation inventory. Pair I3 rights containment with I2 diagnosis before protected CI. Reserve the first matched capture for R0 and the first CPU comparison for B0. Bring Lazlo the exact integration and rollback evidence, any quantified exceptions and later retirement lists in renderer then physics order. Report every unmeasured or unapproved outcome separately.
