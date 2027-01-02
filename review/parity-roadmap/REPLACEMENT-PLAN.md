# Broadsword and Forge replacement plan

**Council baseline · 2027-01-01** · [Decisions](DECISIONS-2027-01-01.md#integration) · [Roadmap phases](PARITY-ROADMAP.md#waves)

<a id="totals"></a>
## What we borrow

**88 top-level borrowed components and asset families** are in scope at the audited snapshots. Of these, **33** have an in-house successor planned, **51** stay for now and **4** have a gated exit. No active renderer, test oracle or development dependency is cleared for immediate deletion.

| Counted once | Total | replace-in-house | keep-for-now | remove |
|---|---:|---:|---:|---:|
| [Forge direct external crate names](#rust) | 60 | 23 | 34 | 3 |
| [Forge native manifest packages](#native) | 10 | 6 | 4 | 0 |
| Broadsword external Rust crates | 0 | 0 | 0 | 0 |
| [Broadsword-only Embree entry](#residual) | 1 | 0 | 0 | 1 |
| **Direct and manifest subtotal** | **71** | **29** | **38** | **4** |
| [Additional runtime and vendored code units](#vendors) | 4 | 2 | 2 | 0 |
| [Additional third-party model and asset families](#data) | 13 | 2 | 11 | 0 |
| **Total borrowed** | **88** | **33** | **51** | **4** |

**Counting method.** Count each direct name once across versions, each top-level SDK once across platforms and mirrors, the separately maintained Luau runtime and checker, ACL, RTM and each named borrowed data family in the product or repository. The [nested inventories](#parts) describe constituents and codec routes. OpenH264 rolls into FFmpeg, OIDN weights into OIDN and Kitchen into `openusd-fixtures`. A collection of scans or generated derivatives from the same source is one family. Transitive Cargo packages, SDK contents, test-only external acquisitions, build tools, first-party assets and unadopted designs do not add to 88. Release inventories count actual files and linked libraries separately.

| Snapshot | Verified scope | Interpretation |
|---|---|---|
| Forge `origin/linux/w39/join` · `5d990b66` | 100 members, **60 direct external crates**, **476 resolved external packages / 453 unique names**, **10 native manifest packages** | Includes direct dev, build, target and optional declarations. Default resolution excludes the optional Tracy pair. |
| Forge lock | 478 external package versions / 455 names including `tracy-client` 0.19.1 and `tracy-client-sys` 0.31.0 | [Full lock inventory](PARITY-ROADMAP.md#inventory), §2.7. Recompute default, all-target, dev and shipped closures separately. |
| Forge `origin/main` · `0f25649d` | 64 members, 30 direct external names | [D28](DECISIONS-2027-01-01.md#delta) itemizes all 30 additions to J. No direct external name disappeared. |
| Broadsword | Two members, `broadsword` and `broadsword-ui`, **0 external Rust crates** | Root `native/manifest.toml` still has Embree 4.5.0. Other mirrored entries count once. The old render, foundation and crash-sim repositories are archives. |

**Basis.** The council's `INVENTORY-RAW.md` captures Cargo metadata and the SDK manifest. The tables reconcile it with both Forge manifest snapshots, J `Cargo.lock`, `THIRD_PARTY_NOTICES.md`, package manifests, workflow and media source, the staged licenses and the six council papers. J means the audited join snapshot. “J snapshot” is the version identity for unversioned repository files. An unpinned external item stays outside the bundle pending exact identification. Verify every final binary against actual loads, hashes and distribution rights.

[Waves](#waves) · [Proof](#gate) · [Rust](#rust) · [SDKs](#native) · [Vendors](#vendors) · [Data](#data) · [Companions](#parts) · [Codecs](#codecs) · [Other assets](#other) · [Windows](#win) · [Linux](#linux)

## First risks to address

| Order | Finding | Action and release evidence |
|---|---|---|
| P0 · restricted fixture | The staged Pixar `Kitchen_set` EULA overrides the manifest's TOST-1.0 claim. It restricts use to personal noncommercial USD testing and requires permission for distribution. | Stop automatic acquisition and broad cache writes and restores before dispatch. Review prior exposure. Use original, independent scenes at equivalent or greater scale and assertion strength. See [Kitchen decision](DECISIONS-2027-01-01.md#kitchen) and [Pixar terms](https://openusd.org/release/dl_license.html). |
| P0 · shipped SDK | **`ffmpeg-lgpl` 9.1 is LGPL-3.0-or-later, dynamically linked, with Cisco OpenH264 2.6.0 (BSD-2-Clause)**. Linux pins both sources. Windows pins `n9.1-15-gf808c539ae` shared. `platform/mediaio/docs/DEPENDENCIES.md` is stale about Gyan.dev GPL libx264 and PATH. | Verify Windows component builds independently. Keep unmodified, replaceable shared libraries with matching sources, recipes and notices. `NativeLocator` enforces the staged media CLI. See [FFmpeg guidance](https://ffmpeg.org/legal.html) and [verified decision](DECISIONS-2027-01-01.md#ffmpeg). |
| P0 · CI and patent exposure | The Windows `choco install ffmpeg --version=9.1.0` fallback is GPL. `FfmpegBundledLegacy` exposes software H.264/HEVC/AAC decode. Cisco's [binary conditions](https://www.openh264.org/BINARY_LICENSE.txt) cannot be assumed for our source build. | Move both bare probes and remove the fallback together. Migrate callers, qualify alternate formats and OS routes, then strip the software providers. Rewriting codecs or using hardware cannot establish patent clearance. [Q1–Q5](DECISIONS-2027-01-01.md#q1) govern. |
| P0 · reduced SDKs | LGPL OCCT, GEOS and Windows libraw/libiconv, FIPL FreeImage, MPL-1.1 FreeXL/SpatiaLite and OpenUSD JSON scope differ by artifact. | Compare minimal builds, connected libraries and substitutes on both OSes. Inspect `bin/jsonchecker/` before conclusions. Do not link GPL. Only unmodified dynamic LGPL is eligible. [License decisions](DECISIONS-2027-01-01.md#lgpl) apply. |
| P0 compliance, P1 replacement | Eight MPL-2.0 Symphonia packages share a git pin that fixes speaker ordering. Publicly committed assets also require review now. | Preserve covered source access, notices and git revision. Verify attribution and permission for each model, fixture, font and export. [D02](DECISIONS-2027-01-01.md#d02) and D03 still hold distribution. |

<a id="waves"></a>
## Phased replacement waves

These are parallel work assignments within the [existing 123 tracks](PARITY-ROADMAP.md#waves). Wave numbers describe the earliest useful work. A later product proof still controls retirement. Keep one integrator for manifests and locks, I3 for notices, I5 for workflows and one owner per shared source file. Run independent fixture and source preparation concurrently. Serialize noisy GPU, timing and high-memory jobs on shared hardware.

<a id="rw0"></a>
### RW0 · Legal and CI cleanup

| Parallel lane | Start and handoff | Exit |
|---|---|---|
| Rights · I0/I3 → I4/K3 | Block Kitchen fetch, shared restore and caching in both branches first. Audit public files, prior caches and exact per-OS notices. Correct fixture labels, SDL3 and counts. Author original scenes independently. | No restricted input in provisioning or cache. Preserve native and negative USD coverage including complexity, instances, layers and expected counts. A blocked test stays unrun. |
| CI · I2/I5 → V1 | Migrate `crash-sim/tests/pipeline.rs` and `replay.rs` to validated staged `ffprobe`. Resolve the missing direct mediaio edge explicitly. Remove both workflow installs together, retain zstd and correct stale docs. | Both tests run with no PATH tool. Wrong version and missing SDK fail. Only then run the protected Windows matrix, disjoint timed shards and full Linux coverage under D05. |
| SDKs · I3 → V1/C1/Z2 | Inventory actual flags and loaded files. Start Linux and mingw-w64 media builds, GEOS-free GDAL and minimal Windows OCCT in parallel on distinct paths. | Reproducible receipts, per-file terms, feature deltas, relocation and substitution evidence for RW1. No production switch yet. |
| Integration · I0–I6 | Isolate `ca641e1c`, preserve logs and rollback, review `3ea413e6` and physics adapters. Check the [seven candidate edges](DECISIONS-2027-01-01.md#now) on both platforms. | Complete 100-member coverage, Windows proof and corrected swarm assertions. One reviewed merge only with permission. Keep simplify separate. |

<a id="rw1"></a>
### RW1 · High-risk, LGPL and MPL work

- **Media and audio** run in parallel. V1–V3 qualify VP9/Opus WebM and FFV1/FLAC MKV, stage AV1 decoding, test platform routes and follow the [caller migration](DECISIONS-2027-01-01.md#migration). Change both recipes, the license checker and its test together at WP-1b. Separately, G8/M4 replace Symphonia format by format with streaming, multichannel and corruption evidence. Coordinate shared FLAC work.
- **Native libraries** use Z1/Z2 and C1 to check GDAL rebuilt with `GDAL_USE_GEOS=OFF` and reduced OCCT. Inspect Linux needed libraries and Windows imports. Verify drivers, overlays in use, STEP, text and failed loads. No direct Forge GEOS call was identified, but existing Linux GDAL loads `libgeos_c.so.1`. A file deletion would break the SDK.
- **Existing successors** get Phase 1's first quiet runs for TreeAccel, `clean_net`, LOD, BC7 and image ingress. Preserve external engines. Prepare Bodies and spatial fixtures concurrently, then qualify Phase 2 with PH1–4/B5. R12 and B5 govern separate retirement reviews. P0 rights work does not wait for those phases.

<a id="rw2"></a>
### RW2 · Core engine, media and UI

| Independent work | Dependencies and product proof |
|---|---|
| Frame scheduling, physics users, compression and numerical kernels | R9/G1 and H2 first for thread and device contracts. Run G4 animation, S2 deformables and N1 FFT qualification separately. Keep physical-core behavior and independent solver evidence. |
| Editor, assets and UI | L1/L3 own save and cache migration. U1–U6 and G7 own event, layout and text evidence. Phases 3–5 verify old files, accessibility and full-image bounds. |
| Picture, sound and film | R5, A3, F2 and V2/V4 own texture, JPEG, PNG, EXR, transforms and LUTs. V3/M4 own approved containers, clocks and audio. Reuse verified conversions. Keep independent tools and the CPU oracle. |
| Scene, geography and engineering | K1–K6 expand owned scene and USD subsets on RW0 originals. C1 starts bounded analytic research. Z2 shares lower-layer topology with CAM/EDA. S3 uses independently cleared data only. |

<a id="rw3"></a>
### RW3 · Long tail

Finish qualified CAD and advanced USD operations incrementally. Revisit the egui family only after v1 evidence identifies a real benefit. Replace remaining project-specific serialization and historical compression where old files remain readable. Keep maintained crypto, QUIC, OS bindings, accessibility, complex scripts, debugger tools and GPU abstraction unless concrete limitations justify another review. Phase 11 H5/H6 rechecks clean installs, receipts, independent comparators and rollback. Recount the dependency graph after each retirement. No rollout follows from a smaller count alone.

<a id="gate"></a>
## How each row closes

1. **Freeze the reference first.** Identify contract, callers, file rights, versions, unrounded per-case quality and time/memory distributions on both OSes. Preserve an approved independent executable, dataset or test adapter. Include a deliberate failure and a missing-reference control.
2. **Build in-house alongside it.** Keep the old implementation as a dev-dependency or isolated comparison provider where lawful. Maintain a recovery path and old project behavior. For restricted assets, replace the test function with original data and independently specified assertions without retaining prohibited copies.
3. **Differential fuzz and benchmark.** Replay identical valid, malformed, adversarial and boundary cases under matched seeds and budgets. Check fidelity, failure semantics, determinism, cold and warm latency, p95/p99, memory and device failure. Each row adds its specific [D06](DECISIONS-2027-01-01.md#d06) evidence. Report misses and missing cases honestly.
4. **Migrate then retire.** Move callers and assets, rehearse rollback, qualify the default, then remove runtime edges with approval. Keep comparators until independent coverage survives. Review each dev-edge or source removal separately under [X1–X10](DECISIONS-2027-01-01.md#x1). Audit inverse trees, manifests, lock, vendor copies, loaders, scripts and packaging before declaring absence. Preserve attribution.
5. **For retained rows**, the parity column describes continued verification or the condition for changing providers. For excluded designs it describes evidence required to reconsider. Never reintroduce a prohibited component merely to compare it.

**Legend.** `replace-in-house` transfers the named product responsibility to owned code or original data. `keep-for-now` preserves a justified external boundary or reference. `remove` means an obsolete edge after proof or exclusion of a named candidate. P0 is immediate exposure or containment, P1 the next qualification, P2 planned work and P3 conditional long-term work. Size estimates include validation. S is a localized change, M a bounded adapter or corpus, L a subsystem and XL multi-format or research work. Dependencies name the required providers, work or evidence. Ledger IDs in the first column are local to these tables. References in Dependencies use roadmap track IDs. Normal, dev and build counts refer to direct declaring members, including conditional declarations.

<a id="rust"></a>
## Forge · 60 direct external Rust crates

Names and consumer depth follow the audited inventory in order. The pollster direct declarations use 0.4.0, with 1.0.3 through rfd. Both direct windows-sys consumers request 0.61. The version columns include other resolved copies. The optional Tracy pin and license come from the profiler manifest and notices.

### Direct names 01–15

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| R01 | `accesskit_unix` | 0.24.2 | MIT OR Apache-2.0 | normal ×1 — studio-ui · AT-SPI bridge preserves Linux reader interoperability | Notice, accessibility regression | keep-for-now | P2 | M | Orca live focus, names, actions and reconnect | U2/U6, Linux bus |
| R02 | `accesskit_windows` | 0.35.3 | MIT OR Apache-2.0 | normal ×1 — studio-ui · UI Automation bridge avoids custom COM plumbing | Notice, focus handling | keep-for-now | P2 | M | Windows reader tree, focus and edit events | U2/U6, Win32 |
| R03 | `basisu` | 0.1.1 | Apache-2.0 | normal ×1 — picture-blocks · KTX2 universal texture transcoding | Apache and native Basis notices | replace-in-house | P2 | XL | Block and pixel comparisons for ETC1S/UASTC, malformed mips and load time | R5, K2, independent decoders |
| R04 | `bytemuck` | 1.25.2 | Zlib OR Apache-2.0 OR MIT | normal ×6 — adaptive-render, gpu, raster, render, sculpt, vector2d · Layout-checked GPU casts avoid new unsafe code | Select license, alignment | keep-for-now | P3 | S | Size, alignment and must_cast checks across hosts | R9, wgpu |
| R05 | `bytes` | 1.12.2 | MIT | normal ×1 — game-net · Shared buffers are part of QUIC interfaces | MIT text, buffer bounds | keep-for-now | P3 | S | Fragment, lifetime and throughput regression | G5, quinn-proto |
| R06 | `cc` | 1.13.0 | MIT OR Apache-2.0 | build ×2 — clip-pack, script-check · Build-only portable C++ compiler selection | Tool and output notices | keep-for-now | P3 | S | Clean cross-build and link inventory on both OSes | G3/G4, vendor sources |
| R07 | `corosensei` | 0.3.4 | MIT OR Apache-2.0 | normal ×2 — game-editor, level-screen · Architecture-specific suspended stacks serve stepping | ABI and unwind risk | keep-for-now | P3 | L | Pause, inspect, error, resume and shutdown | G3, Luau |
| R08 | `ctt-bc7f` | 0.7.1 | (MIT OR Apache-2.0 OR Zlib) AND Apache-2.0 | normal ×1 — picture-blocks · Own BC7 block encoding and quality policy | Preserve Apache and Basis credits | replace-in-house | P1 | L | Independent decode, PSNR, encode time, streaming and edge blocks | R5, texture corpus |
| R09 | `egui` | 0.38.1 | MIT OR Apache-2.0 | normal ×1 — studio-ui · v1 Studio widgets behind owned commands | Transitive font and UI notices | replace-in-house | P3 | XL | 211 UI items, 34 goldens, IME, AT-SPI/UIA and menu timing | U2–U6, proven need |
| R10 | `egui-wgpu` | 0.38.1 | MIT OR Apache-2.0 | normal ×1 — studio-ui · Studio paint, clip and texture submission | Backend and shader provenance | replace-in-house | P3 | L | Pixel, clipping, device-loss and frame-tail comparison | G1, U2, owned paint |
| R11 | `egui_tiles` | 0.19.0 | MIT OR Apache-2.0 | normal ×1 — studio-ui · Saved workspace docking and layout | Layout compatibility | replace-in-house | P3 | L | Restore old layouts, resize, tear-off, undo and focus | U3, D18, D07 |
| R12 | `exr` | 1.74.3 | BSD-3-Clause | normal ×1 — mediaio · Own film scanline, tiled and layer I/O | BSD notices, compression terms | replace-in-house | P2 | XL | Independent lossless half/float/u32, windows, AOVs and malformed files | F2, V2, compression |
| R13 | `faer` | 0.24.4 | MIT | normal ×1 — numerics · Mature dense and sparse kernels protect solver speed | MIT, numerical errors | keep-for-now | P2 | XL | Conditioned and ill-conditioned residuals, SIMD speed and RSS | N1/N2, independent solvers |
| R14 | `gltf` | 1.4.1 | MIT OR Apache-2.0 | normal ×1 — render · Reference renderer reader only | Keep model-specific rights | remove | P1 | M | Externalize parser and fixture comparison, migrate last client | X1, R8/R12, K2 |
| R15 | `image` | 0.25.2 | MIT OR Apache-2.0 | normal ×3 — model-import, project-screen, render · Consolidate image ingress in owned media workflows | Format and decoder notices | replace-in-house | P1 | L | PNG/JPEG/BMP/TGA pixels, profiles, limits, thumbnail goldens and fuzz | A3, K2, R8, X1 last client |

### Direct names 16–30

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| R16 | `jpeg-encoder` | 0.6.1 | (MIT OR Apache-2.0) AND IJG | normal ×1 — mediaio · JPEG writer | IJG acknowledgment plus elected arm | replace-in-house | P2 | L | Independent decode, color, subsampling, quality per byte and time | A3/V2, JPEG corpus |
| R17 | `libc` | 0.2.191 | MIT OR Apache-2.0 | normal ×2 — game-script, path-tracer · Unix ABI definitions prevent handwritten layout drift | ABI portability | keep-for-now | P3 | S | Signals, memory and failure cleanup on supported targets | G3, F0, Unix ABI |
| R18 | `libm` | 0.2.16 | MIT | normal ×4 — crash-sim, crash-sim-core, crash-sim-io, navigation · Consistent math for replay and navigation | MIT, determinism | keep-for-now | P3 | M | Cross-host edge values and repeatable replays | PH1, G2, crash |
| R19 | `log` | 0.4.35 | MIT OR Apache-2.0 | dev ×1 — gpu · GPU example and validation error capture | Notice, diagnostic loss | keep-for-now | P3 | S | Inject known validation error, verify detection and clean case | R9, validation layers |
| R20 | `lz4_flex` | 0.14.2 | MIT | normal ×2 — asset-db, live-link · Asset and live-link blocks | MIT, untrusted size fields | replace-in-house | P3 | M | Read old blocks exactly, reject truncation, compare throughput | L3, K6, old projects |
| R21 | `meshopt` | 0.7.0 | MIT OR Apache-2.0 | normal ×1 — adaptive-geom · Runtime LOD simplification. Preserve dev oracle | Wrapper and upstream MIT credit | replace-in-house | P1 | L | Equal triangles, silhouette, approach, time, RSS, determinism and packed glTF | R10/R12, S rebase, X6 |
| R22 | `mlua` | 0.12.3 | MIT | normal ×1 — game-script · Existing Luau ABI preserves scripts and debugger | MIT and bundled runtime | keep-for-now | P2 | XL | Sandbox limits, reload, diagnostics and replay | G3, Luau 0.748 |
| R23 | `num_cpus` | 1.17.0 | MIT OR Apache-2.0 | normal ×1 — threads · Physical-core sizing for frame jobs | Topology and affinity semantics | replace-in-house | P2 | M | Match physical count under SMT, affinity and quotas. Exercise frames.rs | H2, OS topology APIs |
| R24 | `openusd` | 0.9.0 | MIT | normal ×1 — scene · Rust scene reader for qualified subset | MIT, asset permissions | replace-in-house | P2 | XL | Compare USDA, USDC and USDZ hierarchy, edits and failures to native | K3, original fixtures |
| R25 | `openusd-schemas` | 0.9.0 | MIT | normal ×1 — scene · Typed scene schema mapping | Schema and generated-data terms | replace-in-house | P2 | L | Schema defaults, unknown fields, variants and round trips | K3, native USD, reader |
| R26 | `parry3d` | 0.31.1 | Apache-2.0 | dev ×1 — mesh-kernel · Dev spatial oracle only in direct uses | Apache credits survive | remove | P1 | L | PH4 witnesses, interior solid modes, degeneracy, ties and p99 versus brute force | B3/B5, X7, Rapier transitive edge |
| R27 | `png` | 0.17.16 | MIT OR Apache-2.0 | normal ×4 — mediaio, studio-render, studio-ui, texture-author · dev ×1 — studio · PNG image and UI goldens | Permissive notices, inflate bounds | replace-in-house | P2 | L | PngSuite, filters, 16-bit, alpha, interlace and corruption | A3/V2, inflate, UI tests |
| R28 | `pollster` | 0.4.0, 1.0.3 | Apache-2.0/MIT, MIT OR Apache-2.0 | normal ×6 — adaptive-render, gpu, raster, render, sculpt, vector2d · Bounded synchronous GPU startup wait | Two versions, wake semantics | replace-in-house | P2 | S | No missed wakes, stalled device or deadlock on all callers | G1, rfd transitive copy |
| R29 | `quinn-proto` | 0.11.19 | MIT OR Apache-2.0 | normal ×1 — game-net · Maintained QUIC supplies protocol interoperability | Transport updates | keep-for-now | P2 | XL | Interoperate, reconnect, loss, order, throughput | G5, rustls, bytes |
| R30 | `rapier3d` | 0.36.1 | Apache-2.0 | dev ×1 — rigid-body · Rigid-body dev oracle and preserved benchmark | Apache notices and method credits | remove | P1 | L | PH1–3, 240 complete rows per OS, replay and real Bodies checks | B5, X7, independent executable |

### Direct names 31–45

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| R31 | `rayon` | 1.12.0 | MIT OR Apache-2.0 | normal ×1 — threads · Own work scheduling and pool behavior | Concurrency and determinism | replace-in-house | P2 | L | Nested pools, sort, scan, uneven jobs, deterministic reductions and tails | H2, topology, oneTBB reference |
| R32 | `regex` | 1.13.2 | MIT OR Apache-2.0 | normal ×1 — script-screen · Linear-time editor matching beats a custom pattern engine | Pattern semantics, resource bounds | keep-for-now | P3 | M | Unicode matches, captures, malformed patterns and bounded search | T1, script editor |
| R33 | `rfd` | 0.18.0 | MIT | normal ×1 — studio · Native dialogs preserve portal and OS behavior | MIT and helper notices | keep-for-now | P3 | M | Multi-select, cancellation, modal, keyboard and handle lifetime | D19, U1/U2 |
| R34 | `ring` | 0.17.14 | Apache-2.0 AND ISC | normal ×1 — game-net · Maintained crypto provider avoids bespoke security code | Both notice sets and bundled sources | keep-for-now | P1 | XL | Provider update checks and standard interoperability tests | G5, rustls |
| R35 | `rkyv` | 0.8.18 | MIT | normal ×1 — asset-db · Own versioned asset index and cache format | MIT, old archive compatibility | replace-in-house | P2 | L | 100k assets reopen within 0.35 s, damaged archive recovery and migration | L3, D07/D08 |
| R36 | `robust` | 1.2.0 | MIT OR Apache-2.0 | normal ×1 — mesh-kernel · Exact predicates protect near-degenerate topology | MIT, numerical correctness | keep-for-now | P2 | L | Sign against exact arithmetic, extremes and degeneracies | K1, PH4 |
| R37 | `rustfft` | 6.4.1 | MIT OR Apache-2.0 | normal ×2 — game-audio, numerics · Selected numerical and audio transforms | Select permissive terms | replace-in-house | P2 | L | Round-trip error, phase, mixed lengths and CPU cost | N1, G8/M4 |
| R38 | `rustls` | 0.23.49 | Apache-2.0 OR ISC OR MIT | normal ×1 — game-net · Maintained TLS and certificate validation | Provider and trust-store terms | keep-for-now | P1 | XL | Valid and invalid certificate handling and interoperability | G5, ring |
| R39 | `rusty-opus` | 1.2.2 | BSD-3-Clause | normal ×1 — game-audio · Interoperable Opus support while ingestion changes | BSD, review codec rights | keep-for-now | P2 | XL | Independent Opus vectors, packet loss, channel layout and delay | G8/M4, Q1 |
| R40 | `rustybuzz` | 0.20.1 | MIT | normal ×1 — text · Complex script shaping needs maintained tables | Font and script data terms | keep-for-now | P3 | XL | HarfBuzz glyph IDs, advances, joining and RTL fixtures | U4/U5, ttf-parser |
| R41 | `ruzstd` | 0.9.1 | MIT | normal ×1 — picture-blocks · KTX2 needs interoperable zstd decoding | MIT, expansion bounds | keep-for-now | P3 | L | Exact reference frames, malformed inputs and output cap | R5, K2 |
| R42 | `serde` | 1.0.229 | MIT OR Apache-2.0 | normal ×1 — studio-ui · Migrate Studio-specific persistence only | Transitive copies survive | replace-in-house | P3 | M | Old workspace read, round trips, defaults and recovery | U3, D07, egui_tiles |
| R43 | `serde_json` | 1.0.157 | MIT OR Apache-2.0 | normal ×2 — model-import, studio-ui · Replace application JSON conversion where compatible | Duplicate key and number semantics | replace-in-house | P2 | M | Compare model import and layout goldens, malformed input and diagnostics | K2, D24, foundation JSON |
| R44 | `symphonia` | 0.6.1 | MPL-2.0 | normal ×1 — game-audio · Game audio decoding, single consumer with git pin | MPL source access now, MPEG review | replace-in-house | P1 | XL | Exact FLAC, MP3/Vorbis error and seeking, loops, 5.1 ordering and starvation | G8/M4, Ogg, approved data |
| R45 | `taffy` | 0.17.0 | MIT | normal ×1 — game-ui · Own HUD grid and flex layout | MIT, layout behavior | replace-in-house | P2 | L | Compare computed boxes within 0.5 px, RTL, wrapping and long menus | G7, text metrics |

### Direct names 46–60

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| R46 | `tracy-client` | 0.19.1 (optional) | MIT OR Apache-2.0 | normal ×1 — profiler · Optional localhost tracing preserves independent timing | Sys and C++ licenses | keep-for-now | P3 | M | Off by default, no network exposure beyond local, measure overhead | H2, Tracy 0.15 |
| R47 | `tree-sitter` | 0.27.2 | MIT | normal ×2 — code-editor, semantic-index · Incremental syntax infrastructure shared by editor and index | MIT runtime and generated code | keep-for-now | P3 | XL | Incremental/full parse identity, errors and latency | T1, three grammars |
| R48 | `tree-sitter-json` | 0.24.8 | MIT | normal ×2 — code-editor, semantic-index · Shared generated JSON grammar avoids divergent parsing | MIT grammar | keep-for-now | P3 | M | Broken and valid JSON highlight/index parity | T1, tree-sitter |
| R49 | `tree-sitter-python` | 0.25.0 | MIT | normal ×2 — code-editor, semantic-index · Maintained Python grammar handles indentation | MIT grammar | keep-for-now | P3 | L | Indent, multiline, recovery and incremental edits | T1, tree-sitter |
| R50 | `tree-sitter-rust` | 0.24.2 | MIT | normal ×2 — code-editor, semantic-index · Rust syntax evolves with toolchain | MIT grammar | keep-for-now | P3 | L | Macros, new syntax, recovery and index comparison | T1, tree-sitter |
| R51 | `ttf-parser` | 0.25.1 | MIT OR Apache-2.0 | normal ×2 — studio-ui, text · Mature font validation and metrics reader | Font rights separate | keep-for-now | P3 | L | Variable outlines, metrics, hostile fonts and fallback | U4/U5, font corpus |
| R52 | `ufbx` | 0.11.8 | MIT OR Unlicense | normal ×1 — model-import · Mature FBX compatibility avoids lossy subset rewrite | Elect MIT, retain C notices | keep-for-now | P3 | XL | FBX rig, skin, axis, unit, morph and animation fidelity | K2, licensed FBX examples |
| R53 | `unicode-bidi` | 0.3.18 | MIT OR Apache-2.0 | normal ×1 — text · Standard bidi maintenance protects RTL editing | Unicode data terms | keep-for-now | P3 | L | Unicode bidi conformance and caret movement | U4, RTL fixtures |
| R54 | `unicode-script` | 0.5.9 | MIT OR Apache-2.0 | normal ×1 — text · Maintained script lookup and extensions | Unicode version and credits | keep-for-now | P3 | M | Script extension, mixed runs and fallback fonts | U4, Unicode tables |
| R55 | `unicode-segmentation` | 1.14.0 | MIT OR Apache-2.0 | normal ×1 — text · Maintained grapheme and word boundaries | Unicode data terms | keep-for-now | P3 | M | Unicode break conformance, emoji, deletion and selection | U4, IME |
| R56 | `wasm-encoder` | 0.262.0 | Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT | dev ×1 — nodegraph · Independent Wasm fixture construction | LLVM exception alternative | keep-for-now | P3 | M | Generate valid, invalid and limit test modules | H4, nodegraph tests |
| R57 | `wasmi` | 2.0.5 | MIT/Apache-2.0 | normal ×1 — nodegraph · Saved Wasm sandbox semantics differ from Luau | ABI, isolation and update risk | keep-for-now | P2 | XL | Old graphs, traps, fuel, memory and deterministic replay | H4, independent Wasm fixtures |
| R58 | `wgpu` | 30.0.2 | MIT OR Apache-2.0 | normal ×6 — adaptive-render, gpu, raster, render, sculpt, vector2d · Portable device and shader boundary avoids driver rewrites | Backend and shader notices | keep-for-now | P2 | XL | Vulkan/DX12 pixels, resource loss and performance across all clients | R9, G1, naga/hal |
| R59 | `windows-sys` | 0.101.0, 0.52.0, 0.59.0, 0.61.2 | MIT OR Apache-2.0 | normal ×2 — game-script, studio · OS ABI bindings reduce unsafe surface | SDK terms, transitive versions | keep-for-now | P3 | M | Win32 calls, window lifetime, error cleanup and feature checks | U1, G3, Windows |
| R60 | `zune-jpeg` | 0.4.21 | MIT OR Apache-2.0 OR Zlib | normal ×1 — mediaio · JPEG decoder | Codec notices, malformed files | replace-in-house | P2 | L | Progressive and baseline corpus, color transforms, quality and bounded failures | A3/V2, independent decoders |

### Resolved license exceptions

- `symphonia`, `symphonia-bundle-flac`, `symphonia-bundle-mp3`, `symphonia-codec-vorbis`, `symphonia-common`, `symphonia-core`, `symphonia-format-ogg` and `symphonia-metadata` are all 0.6.1, MPL-2.0. Each inherits R44, `replace-in-house`, P1/XL for the family, G8/M4 and the relevant demux, sample, metadata and seek tests. Preserve the exact offline git source and recipient instructions now.
- `self_cell` 1.3.0 offers Apache-2.0 OR GPL-2.0-only. Select Apache-2.0. `r-efi` 7.2.0 offers MIT OR Apache-2.0 OR LGPL-2.1-or-later. Select MIT. Both are transitive `keep-for-now`, P1/S for notice and graph checks. They support upstream dependencies. Verify license selection and the target closure at I3.
- For every other transitive version see [§2.7 of the roadmap](PARITY-ROADMAP.md#inventory). Preserve upstream terms on each path and recompute its reachability when the parent changes. Extra copies can remain after the last direct declaration disappears.

<a id="native"></a>
## Forge · 10 native manifest packages

Version strings below follow native/manifest.toml. Linux source pins can be shorter than the Windows package tags. The staged license overrides the misclassified fixture. Packaging remains held.

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| N01 | `ffmpeg-lgpl` | 9.1-15-gf808c539ae | LGPL-3.0-or-later | Staged dynamic libav/libsw and CLI, media playback and export | LGPL v3+, codec patents, full sources | replace-in-house | P0 | XL | Real files, 4K clock, substitution and capability closure on both OSes | Q1–Q5, V1–V8, X9 |
| N02 | `clap` | 1.2.11 | MIT | Headers preserve plugin ABI without an SDK runtime | MIT, each plugin separate | keep-for-now | P2 | M | Scan, latency, state restore and isolated process crash | M2, D21, approved plugins |
| N03 | `lldb-dap` | 23.1.7-llvm-mingw-20261202 | Apache-2.0-with-LLVM-exception | External host debugger and independent dev tool | LLVM exception, Python, OS terms | keep-for-now | P2 | L | Attach, break, switch target, reconnect and clean absence | T3, D09, H6 |
| N04 | `opencolorio` | 2.6.0-3-clang64 | BSD-3-Clause | Dynamic color management, views, ICC and LUTs | Static dependency and profile rights | replace-in-house | P2 | XL | Every view within 1/255, ACES 2.0, ICC, HDR and external display | V4, color fixtures |
| N05 | `occt` | 8.0.2-novtk | LGPL-2.1-only | Dynamic exact solids via bridge through v1 | LGPL-2.1-only with exception, companion review | replace-in-house | P3 | XL | Topology, heal, tolerances, STEP/IGES, mass and failed operations | C1–C5, P2 research, independent CAD |
| N06 | `proj-gdal` | 9.9.0-3.13.3 | LGPL-2.1-only | Dynamic geo drivers and datum transforms need broad coverage | Package LGPL, MIT cores, grids and drivers | keep-for-now | P0 | XL | Real CRS transformations, raster/vector drivers, sidecars and GEOS-free loads | Z1–Z4, D15, reduced builds |
| N07 | `openusd-fixtures` | Kitchen_set | Pixar USD Kitchen Asset EULA (manifest says TOST-1.0) | Restricted USD test scene, stop fetching and caching | Pixar Kitchen EULA overrides TOST label | replace-in-house | P0 | M | Original independent ≥1,788-mesh scale, exact counts, layers, transforms, variants, instances, bindings, failed references | I3/I4, K3, cache remediation |
| N08 | `openusd-native` | 26.08-py313 | TOST-1.0 AND Apache-2.0 AND MIT AND BSD-2-Clause AND BSD-3-Clause AND JSON AND BSL-1.0 | Optional dynamic advanced composition and independent reference | Full NOTICE, JSON scope, Python and TBB | replace-in-house | P3 | XL | Composed and authored parity, variants, instance scale and explicit missing backend | K3, original fixtures, Rust subset |
| N09 | `oidn` | 2.5.1 | Apache-2.0 | Dynamic CPU/GPU denoising default with Intel weights | Apache and bundled third-party notices | replace-in-house | P1 | L | Per-scene FLIP and brightness on unseen 1/4/16/64 spp, latency, memory and absent library | DN, F4, R12, X5 |
| N10 | `sdl3` | 3.4.22 | Zlib | Linux SDL windows and devices, staged Windows audio and gamepad boundary | Zlib and OS device terms | keep-for-now | P2 | L | Physical input, hot-plug, consent, latency and unplug | U1, G7, M1, D20 |

<a id="residual"></a>
## Broadsword · residual native entry

Forge removed this manifest entry in `3ea413e6`. Broadsword retains `native/manifest.toml`, `native_embree_dir`, its build recipe and `shared/native/embree-4.5.0`. See [I6](DECISIONS-2027-01-01.md#embree-audit) and [X4](DECISIONS-2027-01-01.md#x4).

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| B01 | `embree` | 4.5.0 | Apache-2.0 | Broadsword residual package and external FT2 benchmark, runtime removed in J | Apache, oneTBB and method credits | remove | P1 | L | Combined every cell, careful/quick build, memory, CLI and coverage migration | I6, FT2, X4, external library |

<a id="vendors"></a>
## Additional runtime and vendor units

The Luau runtime comes through mlua. Its separately vendored checker has a distinct update and test path. Count these two operational units once each. The two clip-pack vendors also have separate source trees.

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| V01 | `Luau runtime` | 0.748 via luau0-src 0.24.1+luau748 | MIT | JIT and script VM, keep script compatibility and maintained runtime | Vendor source and sandbox terms | keep-for-now | P2 | XL | Game replay, typed diagnostics, step, budget and reload | G3, mlua |
| V02 | `Luau checker` | 0.748 | MIT | Vendored C++ in script-check, keeps type analysis aligned | Source notices and compiler flags | keep-for-now | P2 | L | Runtime and checker agree on valid and broken programs | G3, cc, matching runtime |
| V03 | `ACL` | 2.2.0 · 793c534d | MIT | Vendored clip-pack animation compression | Preserve upstream notices | replace-in-house | P2 | L | Match 277→35 MB reference at ≤0.1 mm and compare random-access time | G4, clip corpus |
| V04 | `RTM` | 2.4.0 · d333385e | MIT | Vendored animation math supporting ACL | SIMD accuracy and notices | replace-in-house | P2 | M | Transform, error, throughput and CPU architecture equivalence | G4, ACL, owned math |

<a id="data"></a>
## Additional borrowed models and data families

The NeDO source checkpoint SHA-256 is `2be06733c735120e89ad008b1a79e216290a3026db9b83d5cb6389e06b3c498f`. Preserve `core/numerics/assets/nedo/NOTICE` and the f16, f32 and vecs blobs as one family. For game data preserve each example’s `ASSETS.md` and source mappings. Recheck public and export permissions at the individual-file level.

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| A01 | `NeDO checkpoint and packed weights` | 2026-12-05.pt | Apache-2.0 | Optional numerics and soft-body research, zhojyu/nedo and jethac/nedo-strix | Checkpoint, packing and WGSL attribution | replace-in-house | P2 | L | Original training or XPBD vs CPU/GPU residual, convergence and deformable stability | S2, independent data |
| A02 | `SADIE II HRTF` | v2-2 D2 KEMAR 48 kHz | Apache-2.0 | Game headphones need measured impulse responses | York attribution and conversion lineage | keep-for-now | P1 | M | Impulse, localization, sample rate and channel order | G8/M4 |
| A03 | `Inter` | 4.1 | OFL-1.1 | Studio regular, medium and semibold for stable layout | Include OFL and check reserved names | keep-for-now | P2 | S | Glyph metrics, DPI and layout goldens | U2/U4 |
| A04 | `JetBrains Mono NL` | 2.304 | OFL-1.1 | Code face preserves fixed columns without ligatures | OFL text and naming | keep-for-now | P2 | S | Column, caret, glyph and zoom checks | U4, T1 |
| A05 | `Limelight` | Ferry snapshot at J | OFL-1.1 | Ferry display lettering preserves sample look | Include OFL in game transfer | keep-for-now | P2 | S | Package, render and reopen sample | G6, G9 |
| A06 | `Unicode CLDR` | 48.0.0 | Unicode-3.0 | Words language and plural tables need current locale rules | Data and generated-table credits | keep-for-now | P2 | M | Plural samples, language mappings and RTL fallback | G7, platform/words |
| A07 | `Rocketbox avatars and motions` | J example conversions | MIT | Foundry workers 1–4, Night Watch guard and burglar, Ferry people | Microsoft attribution and modifications | replace-in-house | P2 | L | Original figures with matching rigs, motion, contacts and gameplay | K4, G4, cleared original art |
| A08 | `Poly Haven` | J example ASSETS.md sets | CC0-1.0 | Scans, vegetation, rocks, textures, props, litter and sticks for four games retain visual baselines | Verify source and changes per file | keep-for-now | P2 | M | Load, collision, streaming, picture and export comparison | G6/G9, R11 |
| A09 | `ambientCG` | J wood ASSETS.md set | CC0-1.0 | Wood plants, bark, ground, material inputs and reused scans preserve scene scale | Record source and derivative mapping | keep-for-now | P2 | M | Color, scale, mip, path and packaged-scene checks | R5/R11, G6 |
| A10 | `NASA CGI Moon Kit` | J moon.gray | US government work per notices | LROC-derived sky texture preserves reference lighting | NASA credit, verify exact layer and third-party terms | keep-for-now | P2 | S | Reference orientation, intensity and packaged attribution | R11, G6 |
| A11 | `Khronos Box` | J Box.glb and screenshot | CC-BY-4.0 | Independent renderer and file-client fixture | Keep author, SOURCE.md and modifications | keep-for-now | P1 | S | File clients, digest and picture equality after relocation | R8, X1 |
| A12 | `Khronos MetalRoughSpheres` | J GLB and screenshot | CC-BY-4.0 | Material reference with non-Cargo users | Keep author, SOURCE.md and modifications | keep-for-now | P1 | S | Geometry, roughness and reference-pixel checks | R8, MP1, X1 |
| A13 | `MeshoptCubeTest` | J glTF and two buffers | CC0-1.0 | Independent packed glTF regression input | Keep conversion record and source credit | keep-for-now | P1 | S | Byte decode, geometry and malformed-buffer tests | K2, X6 |

<a id="parts"></a>
## Inside the counted packages and their toolchains

The remaining tables break down responsibilities and dependencies. They do not increase the top-level total. Nested retirement can happen before its parent leaves, as with OpenH264 and GEOS. Conversely a separately needed component can survive its parent.

| Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|
| `Cisco OpenH264 (openh264)` | 2.6.0 Linux source pin | BSD-2-Clause | ffmpeg-lgpl H.264 encoder, optional Cisco backend unregistered | AVC patents, source lacks Cisco binary terms | remove | P0 | M | Absence in both builds, supported delivery and named refusal | WP-1b, Q3/Q5 |
| `Intel OIDN embedded weights` | 2.5.1 | Apache-2.0 per SDK | OpenImageDenoise_core.dll and corresponding runtime models, default | Intel and bundled notices | replace-in-house | P1 | L | Unseen-scene quality against both Intel modes, memory and timing | oidn, clean_net, DN/X5 |
| `oneTBB` | Linux 2022.3.0, Windows USD 2023.2.0 | Apache-2.0 | Keep library-specific runtimes for OIDN, USD and external Embree | Track copied runtimes per OS | keep-for-now | P1 | M | Loaded versions, thread counts and isolated stress runs for each consumer | I3, X4, X5, K3 |
| `RapidJSON / JSON_checker` | OpenUSD 26.08 source audit | MIT and scoped JSON terms | Inspect actual vendor subset for USD parsing. Keep verified parser only | Check bin/jsonchecker/ separately | keep-for-now | P0 | S | Trace headers, linked objects and packaged directories, exclude unapproved files | I3, K3 |
| `liblldb, Python and ncurses` | 23.1.7, Linux 3.14.11 and 6.6 | Apache-2.0 WITH LLVM-exception, PSF, X11 family | Development debugger support libraries preserve DAP behavior | Do not assume host redistribution | keep-for-now | P2 | M | Inspect imports and launch debugger on clean hosts | T3, lldb-dap |
| `OpenSSL and curl system providers` | Linux OpenSSL 3, curl 8.18.0 | Apache-2.0, curl | GIS system transport and certificate boundary stays maintained | Resolve distro files independently | keep-for-now | P1 | M | TLS interoperability and actual dependency paths | Z1, I3 |
| `Basis Universal / BC7F` | basisu 0.1.1, ctt-bc7f 0.7.1 | Apache-2.0 plus wrapper choices | Bundled native texture routines | Bundled source attribution | replace-in-house | P2 | L | Independent decode, mip fidelity, compressed size and latency | R5, Rust wrapper gates |
| `meshoptimizer` | meshopt 0.7.0 vendor snapshot | MIT | C++ simplification and compressed interchange reference | Preserve credits and external oracle | replace-in-house | P1 | L | LOD and decoded buffer equivalence independently | R10, K2, X6 |
| `tree-sitter C and generated grammars` | 0.27.2, grammar pins above | MIT | Embedded runtime and grammars preserve incremental editor coverage | Keep generated-file notices | keep-for-now | P3 | L | Index and edit equivalence for each language | T1, Rust bindings |
| `ufbx C` | ufbx 0.11.8 vendor snapshot | MIT or Unlicense | Importer backend supports undocumented FBX cases | Retain MIT source notices | keep-for-now | P3 | XL | Independent FBX geometry and animation comparisons | K2, Rust binding |
| `ring bundled native sources` | 0.17.14 vendor snapshot | Apache-2.0 AND ISC per crate, inspect file texts | Maintained cryptographic provider and platform routines | Verify included source notices | keep-for-now | P1 | L | Supported platform provider tests and binary inventory | G5, ring |
| `Tracy Profiler` | 0.15 via sys 0.31.0 | BSD-3-Clause, sys also MIT OR Apache-2.0 | Optional independent timing and source-level traces | Preserve Tracy and wrapper notices | keep-for-now | P3 | M | No default listener, opt-in capture and overhead | H2, tracy-client |
| `libbacktrace` | Tracy 0.15 snapshot | BSD-3-Clause | Tracy call stacks need symbols | Preserve FSF credit | keep-for-now | P3 | S | Resolve known frames and handle stripped binary | H2, Tracy |
| `LZ4` | Tracy 0.15 snapshot | BSD-2-Clause | Profiler transport needs compatible compression | Credit Yann Collet | keep-for-now | P3 | S | Decode captured streams in pinned viewer | H2, Tracy |
| `concurrentqueue` | Tracy 0.15 snapshot | BSD-2-Clause | Profiler concurrent events, maintained as bundled | Preserve Cameron Desrochers credit | keep-for-now | P3 | S | Multithreaded trace counts and ordering | H2, Tracy |
| `SPSCQueue` | Tracy 0.15 snapshot | MIT | Single-producer profiling queue, bundled with tool | Credit Erik Rigtorp | keep-for-now | P3 | S | Stress capture and drain without lost events | H2, Tracy |
| `rpmalloc` | Tracy 0.15 snapshot | Public domain per notices | Private profiler allocator supports low-overhead tracing | Preserve recorded dedication | keep-for-now | P3 | S | Allocation churn, shutdown, peak memory | H2, Tracy |
| `zlib and xz/liblzma` | Linux 1.4 and 5.8.5 | Zlib and 0BSD | Shared compression in SDKs including media and debugger, retain compatible streams | Verify per-SDK copies | keep-for-now | P1 | M | Decode known files and inspect loaded paths | I3, V1, T3 |
| `expat, zstd and libxml2` | Linux 2.11.0, 1.5.7 and 2.13.9 | MIT, BSD-3-Clause, MIT per recipes | XML and compressed sources in GIS, color and build receipts preserve formats | Distinguish build inputs and staged copies | keep-for-now | P1 | M | Parse supported inputs and reject corrupt data, trace links | I3, V4, Z1 |
| `Vulkan, DX12/DXIL and OpenGL` | OS/driver builds to log | OS and vendor terms | Required graphics interfaces below wgpu | Driver and compiler distribution | keep-for-now | P1 | XL | Physical adapter, device loss, shader and frame results | R9/G1, I3 |
| `Vulkan validation layers` | vkval 1.4.341.0 receipt | Apache/BSD component texts to verify | Development diagnostics detect GPU errors independently | Retain seven receipt hashes | keep-for-now | P1 | S | Detect injected invalid case and verify clean run | I3, log, W19-A |
| `PipeWire, PulseAudio, ALSA and WinMM` | Linux SDK inputs 1.4.9, 17.0, 1.2.14 and Windows host | Per host, verify MIT/LGPL and OS terms | Audio host interfaces needed for device access | Check headers vs linked files and dynamic substitution | keep-for-now | P1 | L | Physical record, playback, latency, consent and unplug | M1, D20, SDL3 |
| `Wayland, libxcb, xcb-proto, libxkbcommon` | 1.23.1, 1.17.0, 1.17.0, 1.8.1 | MIT/X11 family, check individual files | Linux SDL3 platform inputs preserve input protocols | Verify SDK vs host role | keep-for-now | P2 | M | IME, DPI, clipboard and focus on real sessions | U1, SDL3 |
| `xorgproto, libX11 and libglvnd` | 2024.1, 1.8.13, 1.7.0 | X11/MIT family per component | Linux OCCT and SDL build inputs for graphical compatibility | Check host linkage and headers | keep-for-now | P2 | M | X11 surface and CAD rendering smoke plus relocation | I3, C1, U1 |
| `libXcursor, libXext, libXfixes, libXi, libXrandr and libXrender` | 1.2.3, 1.3.6, 6.0.1, 1.8.2, 1.5.4, 0.9.12 | X11/MIT family, per-component review | SDL3 Linux platform inputs support physical X11 devices | Separate header, host and delivery rights | keep-for-now | P2 | M | Pointer, pen, focus, monitor and DPI changes | U1, SDL3 |
| `Box3D and Jolt Physics` | 804557eb and 5.7.0 cf16769b | MIT | Independent physics benchmarks and method references, preserve provenance | Keep source credits after replacement | keep-for-now | P1 | M | Complete matched scenes, vehicles and timing controls | B0–B5 |
| `Recast/Detour and ORCA/RVO2` | 9f4ce64 and cited J methods | Zlib and Apache-2.0 per roadmap | External crowd and navigation yardsticks for owned implementation | Method and port attribution | keep-for-now | P1 | M | Build speed, coverage and doorway deadlocks | G2, I4 |
| `rerecast and egui_extras` | 1.0.0 and intermediate UI dependency | MIT/Apache family, verify historical pin | Already superseded on J. Preserve history only | Record intermediate removal | remove | P1 | S | Check graph absence, own navigation and UI regressions | I6, 070da8ed |

<a id="codecs"></a>
## Codec, container and tool decisions

These rows distinguish present paths, staged capabilities to verify, policy exclusions and proposed providers. No proposed provider is automatically added. Each listed codec in a group inherits its own copy of the test and rights review. In-house work applies to cleared functionality only.

| Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|
| `libavcodec, libavdevice, libavfilter, libavformat, libavutil` | 9.1 ABI 63/63/12/63/61 | LGPL-3.0-or-later | Dynamic codec, input, filter, mux and common runtime | Source, substitution and codec rights | replace-in-house | P0 | XL | Exercise each loaded component and reproduce supported files independently | V1–V3, V6, Q2 |
| `libswscale and libswresample` | 9.1 ABI 10/7 | LGPL-3.0-or-later | Dynamic image and audio conversion | Same LGPL evidence | replace-in-house | P2 | L | Color, depth, chroma, range, impulse and drift tests | V2, M4 |
| `ffmpeg and ffprobe CLI` | 9.1 | LGPL-3.0-or-later staged build | Subprocess encoder and metadata checks | Prevent unreviewed PATH tools | replace-in-house | P0 | L | Migrate product callers, preserve independent test tools and exact PTS | V3, X9 |
| `ffplay` | 9.1 Windows archive | LGPL-3.0-or-later build, verify links | Extra staged player, no required product role identified | Review bundled player dependencies | remove | P0 | S | Check callers and installation contents before omission | I3, Q2 |
| `Chocolatey FFmpeg` | 9.1.0 | GPL Gyan.dev fallback | Windows workflow tool only | GPL confusion and PATH contamination | remove | P0 | S | Both crash tests use validated staged ffprobe with PATH tool absent | I2/I5, RW0 |
| `FfmpegBundledLegacy` | J codec/ffmpeg_legacy.rs | First-party glue, LGPL backend | Temporary software decode for H.264, HEVC and AAC | Patent exposure and availability regression | remove | P0 | L | Unregister after caller, forced-software, relink, old-session and refusal tests | WP-5/6, WP-1b, X9 |
| `H.264 / AVC` | FFmpeg 9.1 + OpenH264 | LGPL/BSD implementation | Bundled software decode and Annex B encoding | Patent review per region and use | remove | P0 | L | Playback on cleared platform or explicit refusal, migrate exports. Keep SPS parsing where needed | Q3, Q5 |
| `HEVC / H.265, VVC` | 9.1 SDK audit | Provider-specific, verify exact builds | HEVC fallback, investigate Windows libkvazaar and libvvenc indicators | Patent and unknown reachability | remove | P0 | M | Show software absence, controlled HEVC platform playback or refusal and VVC rejection | V1/V2, Q4 |
| `AAC` | 9.1 SDK | LGPL implementation | Software audio fallback and MP4/MOV outputs | Patent risk, Linux fallback loss | remove | P0 | M | Audio impulse and relink tests, named Linux failure if unavailable | Q5, D11 |
| `x264, x265, Xvid` | Excluded | GPL routes excluded | No linked product role. Stale libx264 documentation | GPL and codec rights | remove | P0 | S | Inspect flags, imports, runtime list and negative controls | I3, Q2 |
| `AC-3, E-AC-3, TrueHD, DTS, AMR, WMA, VC-1, MPEG-4 Part 2` | 9.1 feature audit | Implementation and codec terms vary | Exclude long-tail software paths, actual presence to probe | Patent and contract review each | remove | P0 | M | Prove absence and actionable refusal for each profile | Q4, SDK matrix |
| `ProRes, DNxHD, DNxHR` | Hold, no selected pin | Contract and marks to verify | Professional interchange gap, no approved bundle | Mark and distribution rights | remove | P0 | M | Only reopen per contract and independent editor round trip | Q4, D13 |
| `VP9 / VP8 and libvpx` | WP-1a pin pending | BSD family plus patent grant review | VP9 WebM delivery target, VP8 only if qualified. Keep interoperable codec provider | No blanket patent assurance | keep-for-now | P0 | L | Independent encode/decode, chroma, timing and rate-quality comparison | D28, Q1, V1 |
| `Opus and libopus` | WP-1a pin pending | BSD family, review grants | WebM audio needs independent interoperable provider, separate from rusty-opus | Channel and grant scope | keep-for-now | P0 | L | Vectors, pre-skip, seek, channel mapping and sync | D28, V1, G8 |
| `AV1 and dav1d` | WP-1a pin pending | BSD family, verify exact pin | Retain specialized decode candidate for speed and format coverage | Patent and platform review | keep-for-now | P1 | L | Real supported profiles, malformed files, seek and device fallback | D28, V2 |
| `SVT-AV1, libaom, rav1e` | No common selected build | Verify BSD/Apache variants and patent terms | Defer encoder alternatives, keep only as reference candidates | Windows features require inspection | keep-for-now | P3 | XL | Compare throughput, independent playback, quality and patent scope before selection | Q1/Q4, D28 |
| `FFV1 and FLAC` | 9.1 target, FLAC also Symphonia 0.6.1 | Current provider LGPL or MPL | Own lossless master and audio decoding | Source obligations while providers remain | replace-in-house | P1 | XL | Exact samples and frames, seek, metadata and corrupted streams | V1/V3, G8, M4 |
| `Vorbis, Ogg and MP3` | Symphonia 0.6.1 | MPL-2.0 provider | Game stream ingestion including pinned 5.1 correction | MPEG audio review and source availability | replace-in-house | P1 | XL | Gapless loops, exact speaker order, seek, conformance and hostile packets | G8/M4, MPL |
| `libvorbis` | Windows probe, Linux not enabled by recipe | BSD family, verify pin | Optional external comparison for audio fidelity | Pin and binary provenance | keep-for-now | P2 | M | Independent multi-channel and seeking tests | V1, G8 |
| `WebM / Matroska, WAV` | 9.1 or owned paths at J | Backend-specific, verify format terms | Own mux, demux, clocks and shared PCM reader | Format and branding terms | replace-in-house | P1 | L | Independent editor validates PTS, index, channels, seek, cancel and restart | V3/M4, D11 |
| `MOV and MP4` | J legacy exports | Container and provider terms | Retain approved import/parse and script compatibility while migrating defaults | Codec selection can trigger patents | keep-for-now | P0 | L | Old names, versions, extension truth and missing-provider errors | Q4/Q5, X9 |
| `NVDEC, VA-API, Media Foundation, NVENC` | Host driver or OS build | Vendor, MIT-family VA, OS terms | Keep supported hardware boundaries. Windows MF route and encode work still need proof | Access does not establish patent coverage | keep-for-now | P0 | L | Probe each operation and device, 8/10 bit profiles, device loss and refusal | V2, WP-5, D03 |
| `libavif, libjxl, TIFF, WebP, GIF, PSD` | Candidates, native pins below where present | Per provider and format, review | Reference readers for planned picture support, no broad adoption | Interchange and embedded codec terms | keep-for-now | P3 | L | Independent image, layer, profile and limit corpus | A3, D13, D28 |

<a id="ffmpeg-evidence"></a>
### FFmpeg receipt and Windows configuration evidence

The Linux `ffmpeg-lgpl-9.1-linux-x86_64/build-receipt.json` includes `ffmpeg-9.1.tar.xz`, `openh264-2.6.0.tar.gz`, zlib 1.4 and xz 5.8.5. It records `--enable-shared`, `--disable-static`, `--disable-autodetect`, `--disable-gpl`, `--disable-nonfree`, `--enable-version3`, `--enable-libopenh264` and explicit x264/x265/Xvid disables.

The staged Windows `bin/avcodec-63.dll` (SHA-256 `e2563dd9afd0a8d5b9d5f9c9885825481a1f3f993234fc1150057ce30dcd0f3f`) contains configuration text with `--enable-shared`, `--disable-static`, `--enable-version3`, `--enable-libopenh264` and `--disable-libx264`. It also advertises `--pkg-config-flags=--static` and `-DLIBTWOLAME_STATIC`. Inspect **each dependency's actual link mode** before distribution. A shared FFmpeg DLL can still contain other compiled-in code. Neither an enabled flag nor a library name establishes availability, a particular upstream revision or a license violation.

The following dispositions apply to the **copies and routes in this Windows prebuilt**. They are independent of retained OS interfaces, references or future providers. “Windows 9.1 build” identifies the containing artifact. Exact dependency versions and unresolved terms require the linked source inventory before any redistribution.

<details>
<summary>Windows media provider flags and dispositions</summary>

| Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|
| `libopenh264` | Linux 2.6.0, Windows exact pin to verify | BSD-2-Clause | Windows AVC provider candidate | AVC review | remove | P0 | M | No bundled software AVC and named failure path | Q3/Q5 |
| `libkvazaar, libvvenc, liboapv, libuavs3d, liblcevc-dec` | Windows 9.1 build | Per implementation, unresolved | HEVC, VVC and other video backends beyond approved scope | Codec rights and exact links | remove | P0 | M | Enumerate, remove unapproved paths and verify refusal | Q4, WP-1b |
| `libopencore-amrnb, libopencore-amrwb, libmp3lame, libtwolame` | Windows 9.1 build | Per component, investigate LGPL and Apache terms | Speech and MPEG audio paths outside new encoder set | AMR and MPEG rights, static linkage | remove | P0 | M | Inspect linked objects and migrate any authored output | Q4, V1 |
| `libaom, librav1e, libsvtav1` | Windows 9.1 build | Check BSD/Apache terms per pin | Extra AV1 routes in prebuilt, unnecessary for decode-first target | Patent review | remove | P0 | M | Show approved AV1 decode survives slim build | Q1, Q2 |
| `libvpx, libopus, libdav1d` | Windows 9.1 build | Verify BSD-family texts and grants | Qualify equivalents as explicit open-format providers | Pin and independent review | keep-for-now | P0 | L | Rebuild from approved pins and run real files | D28, WP-1a |
| `libvorbis, libtheora, libgme, libopenmpt, chromaprint` | Windows 9.1 build | Per component, unresolved | Additional audio, video and analysis providers in prebuilt | Copyleft and format review | remove | P0 | M | Preserve approved Ogg behavior and reject unsupported inputs | V1, G8 |
| `libopenjpeg, libwebp, libjxl, librsvg, libvmaf, libzimg, lcms2, libsoxr` | Windows 9.1 build | Per component, unresolved | Optional image, measurement, color and resampling providers | Review LGPL and static sublinks | remove | P0 | L | Pixel, metric and audio conversion parity where used | A3, V2/V4, M4 |
| `libaribb24, libaribcaption, libass, libbluray, libfribidi, libharfbuzz, libfreetype, fontconfig` | Windows 9.1 build | Per component and font, unresolved | Captions, optical media and text routes in prebuilt | Libraries, format terms and fonts | remove | P0 | L | Check captions, glyph fallback and affected exports | D13, V1/V5 |
| `iconv, zlib, libxml2, gmp, lzma, libsnappy` | Windows 9.1 build | Verify each archive and license election | Prebuilt common helpers. Drop unneeded copies and provision only approved equivalents | Mixed terms and static archives | remove | P0 | M | Resolve each source and inspect dependency list after rebuild | I3, Q2 |
| `libcurl, librist, libssh, libzmq, libsrt, schannel` | Windows 9.1 build | Per library or Windows terms | Network paths outside offline media delivery | Network contact, redistribution and crypto-provider terms | remove | P0 | M | Offline open and file playback with no unsolicited contact | D09, Q2 |
| `vulkan, opencl, amf, ffnvcodec, cuda-llvm, libplacebo, libvpl, vaapi` | Windows 9.1 build | Per SDK, vendor and driver | Replace incidental compiled-in routes with explicit reviewed platform paths | Vendor headers, device and codec rights | remove | P0 | L | Probe supported devices and missing acceleration independently | V2, D03 |
| `lv2, openal, sdl2, vapoursynth` | Windows 9.1 build | Per component, unresolved | Optional host/plugin paths in prebuilt outside minimal product | Loading, plugin and redistribution risk | remove | P0 | M | No unapproved loads. Preserve supported playback via host | Q2, M1, D21 |
| `pthreads, libgomp` | Windows 9.1 build | Toolchain-specific, review runtime exceptions | Threading and OpenMP support. Retain only verified permitted runtime needs | Link mode and exception scope | keep-for-now | P0 | M | Map imports and object files or omit from candidate | I3, Q2 |

</details>

<a id="other"></a>
## Owned, external-only and proposed assets

These are separate from adopted third-party assets. A retention decision for an external reference allows only a permitted use. A removal decision for a design means exclusion from scope. Exact pins and rights are mandatory before adoption.

| Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|
| `clean_net.bin` | J · 4,494,764 bytes | First-party, outbound pending | Owned mediaio denoiser and intended successor, keep weights and training program | Training corpus, tool and packing provenance | keep-for-now | P1 | L | Holdout DN vs both OIDN modes on CPU/GPU, fallback and latency | F4, X5 |
| `PyTorch and NVIDIA training dependencies` | 2.14.1 cu130 per roadmap | BSD-3-Clause and vendor terms | Keep reproducible training environment outside product | Verify exact tool and data licenses | keep-for-now | P1 | M | Regenerate and hash weights and reproduce holdout results | I3, F4 |
| `FLIP judge` | J film judge port | BSD-3-Clause per NVIDIA notice | Independent image metric retains comparison continuity | Preserve method and port credit | keep-for-now | P1 | S | Reference pairs and deliberate image perturbations | I4, DN |
| `Studio Grid, Studio Bold and synthetic fonts` | J generators | Owned, synthetic CC0/MIT/Apache as recorded | Keep UI assets, ForgeLatin/Bold, Arabic, Hebrew, Devanagari and scripts.ttf fixtures | Verify generator and per-file notices | keep-for-now | P2 | S | Regenerate, shape, compare glyph and DPI goldens | U4, text tests |
| `Original media and fixtures` | J generators and recorded snapshots | First-party, vector PNGs MIT/Apache per notices | Keep Key & Door sounds and models, ready-made picture/sound/dust materials, vector suite, PPMs and cube.obj | Preserve generators and confirm any embedded sources | keep-for-now | P1 | M | Digest, fixture-path and clean exported-game tests | R8, G9, U5 |
| `ONNX Runtime` | 1.32.0 design only | MIT candidate | No current integration. Decline additional inference runtime | Runtime and provider terms separate | remove | P3 | L | Reconsider only with a measured gap and reproducible supported deployment | D28, model review |
| `RealESRGAN_x4plus.onnx` | Unpinned design only | BSD-3-Clause project claim, weight rights unverified | No shipped weights. Exclude candidate from product plan | Training, model and conversion rights | remove | P3 | L | Require exact weight hash, cleared lineage and image and latency comparison | A3, D03, runtime |
| `CoTracker3` | Unpinned research candidate | Noncommercial flag | Exclude commercial tracker adoption | Model and training restrictions | remove | P0 | L | Reopen only for separate rights and independent motion comparison | V6, counsel |
| `whisper.cpp, sherpa-onnx, llama.cpp, candle and provider weights` | Design or provider only | Runtime and model terms unverified per artifact | Keep outside default installation. Evaluate external interoperability only on demand | Voice data, training rights and consent | keep-for-now | P3 | L | Per-model provenance, opt-in offline tests and quality proof | L6, V6, D09/D28 |
| `AvatarSample_A.vrm` | External PROVENANCE.md snapshot | CC0-1.0 per notices | Keep permitted independent avatar import case | Check exact file and usage rights | keep-for-now | P2 | S | Digest and rig/material import fidelity | I4, K2/K4 |
| `LeePerrySmith.glb and four textures` | External notices snapshot | CC-BY-3.0 | Keep attributed portrait and PBR reference if cleared | Author, changes and texture rights | keep-for-now | P2 | S | Verify digest, attribution, normal and color maps | I4, R1 |
| `Other Khronos samples` | 6927e3f7 comparison set | Per-model terms | Keep independent multi-viewer truth outside unreviewed exports | Do not generalize the two CC-BY fixtures | keep-for-now | P1 | M | All 173 dispositions, 37 per mode plus seven alternate truths | I4, RT1/2 |
| `Bistro, Unreal pictures and comparator captures` | Licensed capture builds to freeze | Per-media and product terms | Keep private references where permitted for fair picture comparison | Benchmark, display and distribution permissions | keep-for-now | P0 | M | Matched cameras and inputs with recorded rights or report missing | I4, RT3/4 |
| `CCSA Toyota Camry` | 2012 and 2015 | Rights unresolved | Hold geometry, materials and derivatives. Develop original production structures | Use, derivation and public repository risk | replace-in-house | P0 | XL | Clean provenance and independent pulse, energy and intrusion evidence | S3, licensed data |
| `NHTSA measurements and models` | Case IDs to freeze | Dataset-specific, review | Keep only approved independent blind validation data outside production | Third-party content, calibration independence | keep-for-now | P0 | L | Rights record, withheld cases and independent validation | S3, qualified reviewer |
| `Ghia tables and public engineering exercises` | J tables, external editions to freeze | Publication-specific | Keep authorized numerical reference for solver comparison | Verify table, figure and reuse rights | keep-for-now | P0 | M | Independent matched boundaries and convergence | I4, N2/N3 |
| `Mt Rainier terrain, DEM and grids` | Per-source release to pin | Provider-specific | Keep verified terrain test for coordinate and elevation fidelity | Redistribution, derivation and resolution | keep-for-now | P0 | M | Check source lineage, elevations, CRS and reversible origin | Z1/Z4, D15 |
| `OSM extracts` | Per extract date | ODbL and attribution review | Keep approved map data to benchmark real imports | Database and derived-output terms | keep-for-now | P0 | M | Attribution, export, geometry and change provenance | Z1/Z2, D03 |
| `EPSG and PROJ grids` | PROJ 9.9.0 database, grid revisions vary | EPSG and individual provider terms | Keep authoritative coordinate definitions and licensed grids | Separate dataset and grid permissions | keep-for-now | P0 | M | Control points, round trips and explicit missing-grid failure | Z1/Z4, D15 |
| `Parts, footprints, tool and material libraries` | No approved common edition | Per supplier | Keep externally supplied authoritative data separate from generic examples | Data rights and manufacturing authority | keep-for-now | P0 | L | Licensed inputs, verified board and supervised physical coupon | D17, E2, C5 |
| `Plugin content, training corpora and external sky maps` | Per asset hash | Owner-specific | Keep external only with documented intended use and explicit selection | Model, consent, redistribution and attribution | keep-for-now | P0 | M | Provenance, permitted transformations and export closure per file | I3/I4, D03/D09 |

<a id="win"></a>
## Windows component detail

All 76 Windows component records under the four composite manifest packages. Single-archive packages appear in the native and companion tables. These are declared inputs. Determine reachability from the actual packaged files, including provider-specific runtimes.

<details>
<summary>opencolorio · 12 Windows records</summary>

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| W01 | `opencolorio` | 2.6.0-3 | BSD-3-Clause | opencolorio · dynamic-permissive · Own transforms and LUTs | Keep file terms and credits | replace-in-house | P2 | XL | All views within 1/255, HDR and ICC | V4 |
| W02 | `expat` | 2.11.0-1 | MIT | opencolorio · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | V4, I3 |
| W03 | `imath` | 3.2.3-3 | BSD-3-Clause | opencolorio · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | V4, I3 |
| W04 | `yaml-cpp` | 0.9.0-1 | MIT | opencolorio · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | V4, I3 |
| W05 | `minizip-ng` | 4.2.2-2 | Zlib | opencolorio · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | V4, I3 |
| W06 | `zlib` | 1.4-2 | Zlib | opencolorio · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | V4, I3 |
| W07 | `bzip2` | 1.0.8-4 | bzip2-1.0.6 | opencolorio · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | V4, I3 |
| W08 | `xz` | 5.8.5-1 | 0BSD | opencolorio · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | V4, I3 |
| W09 | `zstd` | 1.6.0-1 | BSD-3-Clause | opencolorio · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | V4, I3 |
| W10 | `openssl` | 4.1.1-2 | Apache-2.0 | opencolorio · dynamic-permissive · Maintained network provider | License and applicable NOTICE | keep-for-now | P2 | M | Trust settings and offline behavior | V4, I3 |
| W11 | `libcxx-runtime` | 23.1.7-1 | Apache-2.0-with-LLVM-exception | opencolorio · dynamic-permissive · Keep supported runtime ABI | License and applicable NOTICE | keep-for-now | P2 | M | Loader, threading and shutdown | V4, I3 |
| W12 | `libunwind` | 23.1.7-1 | Apache-2.0-with-LLVM-exception | opencolorio · dynamic-permissive · Keep supported runtime ABI | License and applicable NOTICE | keep-for-now | P2 | M | Loader, threading and shutdown | V4, I3 |

</details>

<details>
<summary>occt · 19 Windows records</summary>

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| W13 | `freeimage` | 3.18.0 | FIPL-1.0 | occt · dynamic-permissive · Remove unused image helper | FIPL file obligations | remove | P0 | M | No dependent DLL, matching textures and CAD imports | C1, minimal OCCT |
| W14 | `freetype` | 2.15.0 | FTL | occt · dynamic-permissive · Preserve CAD font metrics | Explicit credit | keep-for-now | P2 | M | Glyph, text layout and credit | C1, I3 |
| W15 | `imath` | 3.2.3 | BSD-3-Clause | occt · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W16 | `lcms2` | 2.20 | MIT | occt · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W17 | `lerc` | 4.3.0 | Apache-2.0 | occt · dynamic-permissive · Preserve image and color interoperability | License and applicable NOTICE | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W18 | `libdeflate` | 1.27 | MIT | occt · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | C1, I3 |
| W19 | `libfreetype6` | 2.15.0 | FTL | occt · dynamic-permissive · Preserve CAD font metrics | Explicit credit | keep-for-now | P2 | M | Glyph, text layout and credit | C1, I3 |
| W20 | `libjpeg-turbo` | 3.2.1 | IJG AND BSD-3-Clause AND Zlib | occt · dynamic-permissive · Preserve image and color interoperability | Explicit credit | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W21 | `liblzma` | 5.8.5 | 0BSD | occt · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | C1, I3 |
| W22 | `libpng` | 1.6.59 | zlib-acknowledgement | occt · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W23 | `libraw` | 0.22.3 | LGPL-2.1-only | occt · dynamic-lgpl · Remove raw decoder with FreeImage | Dynamic substitution and source | remove | P0 | M | Check imports, image loss and DLL graph | C1, minimal OCCT |
| W24 | `libtiff` | 4.7.2 | HPND | occt · dynamic-permissive · Preserve image and color interoperability | UC Berkeley acknowledgment | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W25 | `libwebp-base` | 1.6.0 | BSD-3-Clause | occt · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W26 | `libzlib` | 1.3.2 | Zlib | occt · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | C1, I3 |
| W27 | `occt` | 8.0.2 | LGPL-2.1-only | occt · dynamic-lgpl · Replace exact solid operations | Dynamic substitution and source | replace-in-house | P3 | XL | Topology, healing and STEP exchange | C1–C5 |
| W28 | `openexr` | 3.5.5 | BSD-3-Clause | occt · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W29 | `openjpeg` | 2.5.4 | BSD-2-Clause | occt · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W30 | `openjph` | 0.33.0 | BSD-2-Clause | occt · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | C1, I3 |
| W31 | `zstd` | 1.6.0 | BSD-3-Clause | occt · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | C1, I3 |

</details>

<details>
<summary>proj-gdal · 37 Windows records</summary>

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| W32 | `blosc` | 1.21.7 | BSD-3-Clause | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W33 | `bzip2` | 1.0.8 | bzip2-1.0.6 | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W34 | `freexl` | 2.0.0 | MPL-1.1 | proj-gdal · dynamic-permissive · Remove spreadsheet helper if unused | Covered source and notices | remove | P0 | M | Check driver list, existing files and refusal | Z1, rebuilt GDAL |
| W35 | `geos` | 3.15.1 | LGPL-2.1-only | proj-gdal · dynamic-lgpl · Own required topology and overlay | Dynamic substitution and source | replace-in-house | P0 | L | Driver parity, robust geometry and no linked GEOS | Z2, GEOS-free GDAL |
| W36 | `icu` | 79.1 | MIT | proj-gdal · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | Z1/Z2, I3 |
| W37 | `lerc` | 4.3.0 | Apache-2.0 | proj-gdal · dynamic-permissive · Preserve image and color interoperability | License and applicable NOTICE | keep-for-now | P2 | M | Pixel, precision and profile cases | Z1/Z2, I3 |
| W38 | `libarchive` | 3.8.11 | BSD-2-Clause | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W39 | `libbrotlicommon` | 1.2.1 | MIT | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W40 | `libbrotlidec` | 1.2.1 | MIT | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W41 | `libbrotlienc` | 1.2.1 | MIT | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W42 | `libcurl` | 8.23.0 | curl | proj-gdal · dynamic-permissive · Maintained network provider | Keep file terms and credits | keep-for-now | P2 | M | Trust settings and offline behavior | Z1/Z2, I3 |
| W43 | `libdeflate` | 1.27 | MIT | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W44 | `libexpat` | 2.11.0 | MIT | proj-gdal · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | Z1/Z2, I3 |
| W45 | `libgdal-core` | 3.13.3 | MIT | proj-gdal · dynamic-permissive · Keep broad format and driver support | Keep file terms and credits | keep-for-now | P1 | XL | Driver list and raster/vector parity | Z1/Z2, PROJ |
| W46 | `libhwy` | 1.4.0 | Apache-2.0 OR BSD-3-Clause | proj-gdal · dynamic-permissive · Keep supported runtime ABI | License and applicable NOTICE | keep-for-now | P2 | M | Loader, threading and shutdown | Z1/Z2, I3 |
| W47 | `libiconv` | 1.18 | LGPL-2.1-only | proj-gdal · dynamic-lgpl · Reduce bundled conversions | Dynamic substitution and source | remove | P0 | M | Test multilingual paths, text attributes and missing DLL | Z1, rebuilt GDAL |
| W48 | `libjpeg-turbo` | 3.2.1 | IJG AND BSD-3-Clause AND Zlib | proj-gdal · dynamic-permissive · Preserve image and color interoperability | Explicit credit | keep-for-now | P2 | M | Pixel, precision and profile cases | Z1/Z2, I3 |
| W49 | `libjxl` | 0.13.0 | BSD-3-Clause | proj-gdal · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | Z1/Z2, I3 |
| W50 | `liblzma` | 5.8.5 | 0BSD | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W51 | `libpng` | 1.6.59 | zlib-acknowledgement | proj-gdal · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | Z1/Z2, I3 |
| W52 | `libpsl` | 0.23.1 | MIT | proj-gdal · dynamic-permissive · Maintained network provider | Keep file terms and credits | keep-for-now | P2 | M | Trust settings and offline behavior | Z1/Z2, I3 |
| W53 | `libspatialite` | 5.1.0 | MPL-1.1 | proj-gdal · dynamic-permissive · Remove redundant spatial backend | Covered source and notices | remove | P0 | L | Database and driver compatibility without module | Z1/Z2, rebuilt GDAL |
| W54 | `libsqlite` | 3.55.0 | blessing | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W55 | `libssh2` | 1.11.1 | BSD-3-Clause | proj-gdal · dynamic-permissive · Maintained network provider | Keep file terms and credits | keep-for-now | P2 | M | Trust settings and offline behavior | Z1/Z2, I3 |
| W56 | `libtiff` | 4.7.2 | HPND | proj-gdal · dynamic-permissive · Preserve image and color interoperability | UC Berkeley acknowledgment | keep-for-now | P2 | M | Pixel, precision and profile cases | Z1/Z2, I3 |
| W57 | `libwebp-base` | 1.6.0 | BSD-3-Clause | proj-gdal · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | Z1/Z2, I3 |
| W58 | `libxml2-16` | 2.15.4 | MIT | proj-gdal · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | Z1/Z2, I3 |
| W59 | `libzlib` | 1.3.2 | Zlib | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W60 | `lz4-c` | 1.11.1 | BSD-2-Clause | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W61 | `minizip` | 4.2.2 | Zlib | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W62 | `muparser` | 2.3.5 | MIT | proj-gdal · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | Z1/Z2, I3 |
| W63 | `openssl` | 3.6.5 | Apache-2.0 | proj-gdal · dynamic-permissive · Maintained network provider | License and applicable NOTICE | keep-for-now | P2 | M | Trust settings and offline behavior | Z1/Z2, I3 |
| W64 | `pcre2` | 10.49 | BSD-3-Clause | proj-gdal · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | Z1/Z2, I3 |
| W65 | `proj` | 9.9.0 | MIT | proj-gdal · dynamic-permissive · Preserve authoritative projections | Keep file terms and credits | keep-for-now | P1 | L | Datum, axis and grid round trips | Z1, EPSG |
| W66 | `snappy` | 1.3.1 | BSD-3-Clause | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| W67 | `xerces-c` | 3.3.0 | Apache-2.0 | proj-gdal · dynamic-permissive · Preserve provider parsing and data semantics | License and applicable NOTICE | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | Z1/Z2, I3 |
| W68 | `zstd` | 1.6.0 | BSD-3-Clause | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |

</details>

<details>
<summary>openusd-native · 8 Windows records</summary>

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| W69 | `openusd` | 26.08 | TOST-1.0 AND Apache-2.0 AND MIT AND BSD-2-Clause AND BSD-3-Clause AND JSON AND BSL-1.0 | openusd-native · dynamic-permissive · Replace advanced provider last | JSON scope plus NOTICE | replace-in-house | P3 | XL | Independent composition and saved layers | K3, cleared scenes |
| W70 | `tbb` | 2023.2.0 | Apache-2.0 | openusd-native · dynamic-permissive · Keep supported runtime ABI | License and applicable NOTICE | keep-for-now | P2 | M | Loader, threading and shutdown | K3, I3 |
| W71 | `tbb-devel` | 2023.2.0 | Apache-2.0 | openusd-native · dynamic-permissive · Keep supported runtime ABI | License and applicable NOTICE | keep-for-now | P2 | M | Loader, threading and shutdown | K3, I3 |
| W72 | `libmaterialx` | 1.39.5 | Apache-2.0 AND MIT | openusd-native · dynamic-permissive · Keep provider scene compatibility | License and applicable NOTICE | keep-for-now | P2 | M | Material and subdivision fixtures | K3, I3 |
| W73 | `libopensubdiv` | 3.7.0 | TOST-1.0 | openusd-native · dynamic-permissive · Keep provider scene compatibility | Keep file terms and credits | keep-for-now | P2 | M | Material and subdivision fixtures | K3, I3 |
| W74 | `libhwloc` | 2.15.0 | BSD-3-Clause | openusd-native · dynamic-permissive · Keep supported runtime ABI | Keep file terms and credits | keep-for-now | P2 | M | Loader, threading and shutdown | K3, I3 |
| W75 | `python` | 3.13.18 | Python-2.0 | openusd-native · dynamic-permissive · Keep supported runtime ABI | Keep file terms and credits | keep-for-now | P2 | M | Loader, threading and shutdown | K3, I3 |
| W76 | `libzlib` | 1.3.2 | Zlib | openusd-native · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | K3, I3 |

</details>

<a id="linux"></a>
## Linux source detail

All 19 entries in the manifest’s explicit Linux source arrays. Single-source SDKs, separately provisioned SDL3, debugger archives, system providers and the root-only entry are covered above. Check the build receipts for static and distribution-specific components in addition to these pins.

| ID | Name | Version | License | Usage & depth | License/patent risk | Classification | Priority | Rough size | Parity gate | Dependencies |
|---|---|---|---|---|---|---|---|---|---|---|
| L01 | `ffmpeg` | 9.1 | LGPL-3.0-or-later | ffmpeg-lgpl · dynamic-lgpl · Own approved media workflows | Dynamic substitution and source | replace-in-house | P0 | XL | Real-file parity and substitution | V1–V8 |
| L02 | `openh264` | 2.6.0 | BSD-2-Clause | ffmpeg-lgpl · dynamic-permissive · Remove software AVC encoder | AVC patents | remove | P0 | M | Prove absence and delivery migration | Q3/Q5, WP-1b |
| L03 | `opencolorio` | 2.6.0 | BSD-3-Clause | opencolorio · dynamic-permissive · Own transforms and LUTs | Keep file terms and credits | replace-in-house | P2 | XL | All views within 1/255, HDR and ICC | V4 |
| L04 | `yaml-cpp` | 0.9.0 | MIT | opencolorio · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | V4, I3 |
| L05 | `pystring` | 1.1.4 | BSD-3-Clause | opencolorio · dynamic-permissive · Preserve provider parsing and data semantics | Keep file terms and credits | keep-for-now | P2 | M | Malformed and valid input, loader and relocation | V4, I3 |
| L06 | `imath` | 3.2.3 | BSD-3-Clause | opencolorio · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | V4, I3 |
| L07 | `minizip-ng` | 4.2.2 | Zlib | opencolorio · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | V4, I3 |
| L08 | `lcms2` | 2.17 | MIT | opencolorio · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | V4, I3 |
| L09 | `libdeflate` | 1.25 | MIT | opencolorio · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | V4, I3 |
| L10 | `openexr` | 3.3.5 | BSD-3-Clause | opencolorio · dynamic-permissive · Preserve image and color interoperability | Keep file terms and credits | keep-for-now | P2 | M | Pixel, precision and profile cases | V4, I3 |
| L11 | `occt` | 8.0.2 | LGPL-2.1-only | occt · dynamic-lgpl · Replace exact solid operations | Dynamic substitution and source | replace-in-house | P3 | XL | Topology, healing and STEP exchange | C1–C5 |
| L12 | `freetype` | 2.14.2 | FTL | occt · dynamic-permissive · Preserve CAD font metrics | Explicit credit | keep-for-now | P2 | M | Glyph, text layout and credit | C1, I3 |
| L13 | `fontconfig` | 2.16.0 | HPND | occt · dynamic-permissive · Font lookup for CAD, check local patch | Keep file terms and credits | keep-for-now | P0 | M | Font resolution, patch source and clean reload | I3, C1 |
| L14 | `proj` | 9.9.0 | MIT | proj-gdal · dynamic-permissive · Preserve authoritative projections | Keep file terms and credits | keep-for-now | P1 | L | Datum, axis and grid round trips | Z1, EPSG |
| L15 | `gdal` | 3.13.3 | MIT | proj-gdal · dynamic-permissive · Keep broad format and driver support | Keep file terms and credits | keep-for-now | P1 | XL | Driver list and raster/vector parity | Z1/Z2, PROJ |
| L16 | `sqlite` | 3.50.4 | blessing | proj-gdal · dynamic-permissive · Preserve data and compression compatibility | Keep file terms and credits | keep-for-now | P2 | M | Round trip, corrupt and bounded inputs | Z1/Z2, I3 |
| L17 | `tiff` | 4.7.1 | HPND | proj-gdal · dynamic-permissive · Preserve image and color interoperability | UC Berkeley acknowledgment | keep-for-now | P2 | M | Pixel, precision and profile cases | Z1/Z2, I3 |
| L18 | `curl` | 8.18.0 | curl | proj-gdal · dynamic-permissive · Maintained network provider | Keep file terms and credits | keep-for-now | P2 | M | Trust settings and offline behavior | Z1/Z2, I3 |
| L19 | `geos` | 3.14.1 | LGPL-2.1-only | proj-gdal · dynamic-lgpl · Own required topology and overlay | Dynamic substitution and source | replace-in-house | P0 | L | Driver parity, robust geometry and no linked GEOS | Z2, GEOS-free GDAL |

## Verification after a change

From the selected Forge checkout, collect the dependency view using the approved offline caches. Repeat the applicable checks for Broadsword and the target binaries. Require a clean locked graph before accepting a retirement.

```bash
cargo metadata --locked --offline --format-version 1
cargo tree --workspace --locked --offline -e normal
cargo tree --workspace --locked --offline -e all --target all
cargo tree --workspace --locked --offline -e all --target all --invert rapier3d
cargo tree --workspace --locked --offline -e all --target all --invert parry3d
```

Run the inverse queries while the names are present. After an approved removal verify absence from the appropriate graph and the remaining feature and platform closures. Inspect actual DLL and shared-object loads, staged caches, missing-SDK behavior, source offers, all delivered notices and the independent comparator. Re-run the affected [roadmap proofs](PARITY-ROADMAP.md#proof) on the exact integrated tree. A smaller lockfile is only one part of that evidence.
