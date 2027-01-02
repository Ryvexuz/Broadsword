# Broadsword and Forge consistency audit: synthesis

Date: 2027-01-02. Read-only audit. No code was changed, built or tested.

## 1. Header

| | |
|---|---|
| Forge commit | `b72d6b27` (origin/linux/w39/join) |
| Broadsword commit | `bbfa0e4` (main) |
| Raw findings | 304 |
| Consolidated items | 135 |
| Items merging more than one raw finding | 62 |
| Items merging findings from more than one slice | 53 |
| Quick wins | 26 |
| Medium refactors | 74 |
| Larger unifications | 24 |
| Keep both, on purpose (whole item) | 11 |
| Citations checked | 107 (94 confirmed, 9 partly, 4 wrong) |
| Distinct comment findings | 272 (C1 39, C2 57, C3 176), all in our own code |

**Method.** Thirteen Gemini agents each audited one slice. Three follow-up reports covered comments in s01 to s03. I read all 16 reports, gave every raw finding exactly one consolidated item, and checked a sample of citations against the code with read-only searches. A script confirmed that all raw findings are mapped once and only once.

**Paths** are relative to the Forge root unless they start with `broadsword:`.

| Slice | Area | Raw duplication findings |
|---|---|---:|
| s01 | core | 28 |
| s02 | platform: render and UI | 25 |
| s03 | platform: runtime | 26 |
| s04 | CAD, EDA, geo | 21 |
| s05 | game | 22 |
| s06 | physics | 21 |
| s07 | render and sim | 29 |
| s08 | content and dev tools | 33 |
| s09 | host shell | 21 |
| s10 | host bridges | 22 |
| s11 | Forge build and CI | 13 |
| s12 | Broadsword root repo | 21 |
| s13 | cross-cutting | 22 |
| **Total** | | **304** |

**How ranking works.** Value runs from 1 to 5 and covers upkeep, correctness and behaviour risk removed. Effort counts as S = 1, M = 2, L = 4. Rank sorts by value divided by effort, then by value, then by lower risk. Value, effort and risk are judgements, and I settled them where merged reports disagreed.

**Tiers.** A quick win is effort S, risk low and value 3 or more. Larger unifications are all effort L. Everything else that needs work is a medium refactor, including small jobs that have low value or need a decision first.

## 2. Verification sample

I checked 107 citations across all 13 slices: 81 code claims and 26 comment findings.

| | Checked | Confirmed | Partly | Wrong |
|---|---:|---:|---:|---:|
| Code claims | 81 | 73 | 8 | 0 |
| Comment findings | 26 | 21 | 1 | 4 |
| **Total** | **107** | **94 (88%)** | **9** | **4** |

Confirmed or partly confirmed: 96%. The sample favoured high-impact claims, so it is not a random estimate for the rest.

**What the checks changed**

- Four comment findings were misread. They are dropped from the counts and the comments should stay.
- The caller lists for `foundation::trace` and `foundation::log` were wrong in two reports and are corrected in U29.
- s13 said `vector2d` has its own PNG codec. It does not; see U44.
- s13 counted 16 private bridge publishers. There are 13; see U12.
- The severity of the far-position clamp (U53) and the machining overflow (U73) is lower than reported.
- `bessel_i0` has more copies than reported; see U88.
- No consolidated item was dropped, because no duplication itself proved false.

### Code claims

| # | Citation | Claim | Result | Note | Item |
|---|---|---|---|---|---|
| V1 | `nightly-full-suite.yml:219,323` | Two jobs install GPL FFmpeg from Chocolatey | confirmed | Contradicts line 42 of the same file | U01 (s11D04) |
| V2 | `nightly-full-suite.yml:107,192-199` | Kitchen_set is fetched, then uploaded in an artifact | confirmed | Only the `build` job fetches it; 3-day retention | U05 (s13D20) |
| V3 | `broadsword:native/manifest.toml:459` | Kitchen_set labelled `TOST-1.0`, not optional | confirmed | Forge's copy has the correct non-commercial label | U02 (s11D01) |
| V4 | `broadsword:native/manifest.toml:600`, `broadsword.toml:27` | Embree still listed, SDL3 missing | confirmed |  | U02 (s12D07) |
| V5 | `native_deps.py` and its tests, both repos | Copies have drifted | confirmed | 2,869 and 2,843 lines; tests 114 and 2,020 lines | U02 (s13D19) |
| V6 | `broadsword:scripts/forge_pin_sync.py:51` | Mirror list omits `native_deps.py` | confirmed | The list in `chores/merge.py` was not re-read | U02 (s12D15) |
| V7 | `broadsword:bench/reviewer/run_openai.py:68-70` | Uses a plain fence, not the marker fence in `run.py:33-44` | confirmed |  | U132 (s12D17) |
| V8 | `broadsword:bench/reviewer/run_openai.py` `responses_call` | Sends content without redaction | confirmed | The shared client redacts | U132 (s12D17) |
| V9 | `broadsword:clients/openai_mcp.py:287-289` | Secret lists differ from `scrub.rs` | confirmed |  | U129 (s12D13) |
| V10 | `broadsword:clients/openai_mcp.py:276` | Stops only the direct child on Linux | confirmed |  | U135 (s12D21) |
| V11 | `lock.rs:340`, `_common.py:23`, `common.sh:13` | Two separate heavy-build locks | confirmed | `scripts/chores/INDEX.md:83-84` says they are independent | U119 (s12D01) |
| V12 | `broadsword:scripts/verify_swarm.py:256` | Still requires the Embree suite | confirmed | Removed in Forge | U06 (s12D20) |
| V13 | `merge.py:123` `_crates` | Ignores dependent crates | confirmed |  | U122 (s12D04) |
| V14 | `broadsword:broadsword.toml:51` | Lists 33 of 83 Python test files | confirmed |  | U131 (s12D16) |
| V15 | `broadsword:scripts/native_deps.py:259` | Rejects licence choices containing GPL | confirmed |  | U125 (s12D08) |
| V16 | `adaptive-render` `AdaptiveVisRenderer` | No production callers | confirmed | Studio uses `GpuVisBufferRenderer` | U49 (s07D01) |
| V17 | `core/foundation/src/f16.rs:53` | Cuts off very small values against its doc | confirmed |  | U24 (s07D13) |
| V18 | `platform/ui/src/fonts.rs:261-267` | Reads only environment variables for language | confirmed |  | U97 (s02D23) |
| V19 | `pipe_friction.rs:121`, `dimensionless.rs` | Disagree at Re = 4000 | confirmed |  | U67 (s07D24) |
| V20 | `domains/sim/cfd/src/config.rs:72` | Duplicate keys silently overwrite | confirmed |  | U14 (s07D15) |
| V21 | `render/src/color.rs:145`, `path-tracer/src/studio.rs:305` | Two curves share the ACES name | confirmed | Narkowicz and Hill | U41 (s07D06) |
| V22 | `crash-sim-io/src/replay.rs:189,214` | Weaker temp files than the safe helper at `:286,471` | confirmed |  | U31 (s06D15) |
| V23 | `lsdyna.rs:1060`, `ls_deck.rs:277` | Two `LsDynaDeck` structs | confirmed |  | U58 (s06D10) |
| V24 | `solver_plateau.rs:290`, `solver_m5.rs:1206` | Different threshold test and update order | confirmed |  | U59 (s06D21) |
| V25 | `collide.rs:21`, `model.rs:206` | Two `Plane` types | confirmed |  | U21 (s06D03) |
| V26 | `fragment_distribution.rs:279` | Own `SplitMix64` beside the shared one | confirmed |  | U20 (s06D12) |
| V27 | `halton_sequence.rs:138`, `low_discrepancy.rs:121` | Same function, swapped arguments | confirmed |  | U25 (s07D08) |
| V28 | `proj.rs:65-73`, `utm_zone.rs:124` | One ignores the Norway and Svalbard zones | confirmed |  | U78 (s04D16) |
| V29 | Four types in `gis-core` | Three `LatLon` and one `LonLat` | confirmed |  | U77 (s04D15) |
| V30 | `track.rs:821`, `lap_timer.rs:97` | Two `LapTimer` types | confirmed |  | U107 (s05D15) |
| V31 | `ziegler_nichols.rs:44`, `pid_controller.rs:138` | Two `PidGains` | confirmed |  | U64 (s07D18) |
| V32 | `routh_hurwitz.rs:95`, `lti.rs:1311` | Two `RouthReport` | confirmed |  | U64 (s07D17) |
| V33 | `lti.rs:1040`, `freq_response.rs:115` | Two `Margins` | confirmed |  | U64 (s07D16) |
| V34 | Base64 copies | Repeated outside `foundation` | confirmed | One more at `render/tests/gltf_load.rs:181` | U17 (s13D06) |
| V35 | CRC-32 copies | Repeated outside `foundation` | confirmed |  | U18 (s13D04) |
| V36 | `asset-db/src/lib.rs:1132` | Own FNV function; `asset_lineage_bridge.rs:23-25` imports both | confirmed |  | U18 (s10D09) |
| V37 | `iw5_script`, `iw6_script` number parsers | Identical bodies | confirmed |  | U35 (s10D19) |
| V38 | `spawn_stderr_tail` copies | Identical except a constant's name | confirmed |  | U91 (s10D15) |
| V39 | `media_export.rs:564`, `movie_sink.rs:354` | Both name `libopenh264` | confirmed |  | U91 (s10D15) |
| V40 | Bridge `write_artifacts_atomically` | Private publisher copied across bridges | confirmed | 13 copies; s13 said 16 | U12 (s10D01) |
| V41 | `eda_cad_thermal_bridge.rs:533` | No reserved-name check | confirmed |  | U11 (s10D03) |
| V42 | `artifact_index.rs:56` | Misses `CONIN$`, `CONOUT$`, `COM0` | confirmed |  | U11 (s09D05) |
| V43 | `agent-model/src/workflow_export.rs` | Checks links only with `is_symlink` | confirmed | No reparse-point test in the file | U11 (s09D06) |
| V44 | `crash_agent/rpc.rs:15` | Own protocol list; refuses early `ping` | confirmed |  | U37 (s09D02) |
| V45 | `workflow_catalog.rs:90` | `StudioDomain` mirrors `StudioKind` | confirmed |  | U93 (s09D16) |
| V46 | `platform/ui/src/document.rs:558` | Process-only temp name | confirmed |  | U10 (s02D21) |
| V47 | `platform/gpu/src/pipelines.rs:175` | No flush to disk | confirmed |  | U10 (s02D21) |
| V48 | `ui_compositor.rs:917` | Fixed temp name, no flush, no clean-up | confirmed |  | U10 (s09D03) |
| V49 | `studio_settings.rs:174` | Process-only temp name | confirmed |  | U10 (s09D03) |
| V50 | `game-audio/src/cue.rs:12` | Copy of `SplitMix64` | confirmed |  | U18 (s03D19) |
| V51 | `math.rs:30`, `dual_quat.rs:133`, `squad.rs:44` | Quaternion argument orders differ | confirmed |  | U21 (s02D13) |
| V52 | `rigging-tools`, `animation-core` | Two `solve_two_bone_ik` | confirmed |  | U83 (s08D27) |
| V53 | `nle/src/timecode.rs` | Rewrites a dependency's timecode | confirmed |  | U81 (s08D22) |
| V54 | `loudness_meter.rs:51`, `metering.rs:252` | Different true-peak filters | confirmed |  | U85 (s08D02) |
| V55 | `debugger-profiler` `dap.rs:37` | No duplicate or size checks | confirmed |  | U38 (s08D03) |
| V56 | `gaussian_kernel_1d` at `image.rs:596`, `matte.rs:500` | Present twice in `compositor` | confirmed |  | U42 (s08D16) |
| V57 | Otsu in `raster` | Two versions | confirmed |  | U116 (s08D17) |
| V58 | `sculpting/src/mesh.rs:1114,1172`, `tx.rs:90,112` | Undo drops entries with `remove(0)` | confirmed |  | U26 (s09D09) |
| V59 | `ocio_native.rs:387-406` | Hand-written bridge lookup | confirmed |  | U08 (s11D08) |
| V60 | `denoise.rs:1611` | Probe skips the shared resolver | confirmed |  | U08 (s11D09) |
| V61 | `foundation::native`, `forge.toml:17` | SDL3 set in config, absent from `NativeLib` | confirmed |  | U08 (s11D07) |
| V62 | `mediaio/Cargo.toml:14` and 15 manifests | `png` pinned inline; 15 crates at Rust 1.95 | confirmed |  | U07 (s11D10) |
| V63 | `vector2d`, `raster` | `pollster` unused | confirmed | Named only in structure tests | U45 (s02D24) |
| V64 | `sph.rs:608`, `cfd/src/solver.rs:355` | Raw threads for computation | confirmed | Plus 6 CPU-count calls in `soft-body` | U27 (s06D14) |
| V65 | `audio_spectral_bridge.rs:2048` | Rollback removes and re-adds records | confirmed |  | U13 (s10D05) |
| V66 | `world/package.rs` and three others | Four package formats | confirmed |  | U103 (s05D03) |
| V67 | `play.rs:302`, `world/game.rs:111`, `lib.rs:44`, `level_edit.rs:477` | Two game and two editor cores | confirmed |  | U102 (s05D01, s05D02) |
| V68 | `fir_design.rs:80`, `resampler.rs:75` | `bessel_i0` repeated | confirmed | Four full copies, more than reported | U88 (s03D05) |
| V69 | `annular_ring.rs`, `refdes_ranges.rs` | No callers outside tests | confirmed |  | U74 (s04D12) |
| V70 | `scripts/check_sharded_suites.py` | Has no tests | confirmed |  | U06 (s11D06) |
| V71 | `plugin_dll.rs:76,386` | Own loader bindings beside `foundation::dynlib` | confirmed |  | U34 (s02D08) |
| V72 | Three bridges, `INFERNO_STOPS` | Same table three times | confirmed | Lines 2212, 1366 and 177 | U43 (s10D07) |
| V73 | `crash_sim_bin` lookups | Nine test files repeat the stale fallback name | confirmed | Six named functions, three inline | U31 (s10D21) |
| V74 | `broadsword:clients/openai_review.py:432` | Temporary cap text is stale | partly confirmed | Later lines do explain the raise to 60 | U133 (s12D18) |
| V75 | `foundation::trace`, `foundation::log` | Callers as listed by s01 and s13 | partly confirmed | Both lists were wrong; only `window_loop.rs` and one test use `trace` | U29 (s01D14, s13D10) |
| V76 | `vector2d` PNG | Has its own codec (s13) | partly confirmed | s02 is right: header checks, then `mediaio` | U44 (s13D18) |
| V77 | `crash-sim-core/src/thin_shell.rs:428-430` | Far positions share one cell | partly confirmed | Real, but positions are capped at 100 km | U53 (s06D09) |
| V78 | `cam` `feeds_speeds.rs:94` | Silent zero speed on overflow | partly confirmed | It retries; only an infinite divisor fails | U73 (s04D11) |
| V79 | `dof.rs:128`, `diagnose.rs:281` | Identical solvers | partly confirmed | Nearly identical | U60 (s04D04) |
| V80 | `bom.rs:208` | No checks on mesh | partly confirmed | Checks for invalid numbers, not for an open mesh | U54 (s04D09) |
| V81 | `fab.rs:3454` | Breaks on quoted line breaks | partly confirmed | True for one line; callers not traced | U76 (s04D14) |

### Comment findings

| # | Citation | Claim | Result | Note | Slices |
|---|---|---|---|---|---|
| VC1 | `derby.rs:80` | Says CI runs it; no workflow runs ignored tests | confirmed |  | s10, s13 |
| VC2 | `core/live-link/src/audio_out.rs:355` | Describes a silent stub as safe | confirmed |  | s01, s13 |
| VC3 | `crash-sim-io/src/replay.rs:4,162` | Says libx264; code uses libopenh264 | confirmed |  | s06 |
| VC4 | `verb_registry.rs:8`, `script_lexer.rs:16` | Says unused; both are used | confirmed |  | s09, s10 |
| VC5 | `path-tracer/tests/cleaning.rs:233-238` | Any error counts as "no graphics card" and passes | confirmed |  | s07 |
| VC6 | `platform/gpu/tests/compute_rt.rs:1171` | Returns early without a message | confirmed |  | s02 |
| VC7 | `constraint-sketch/README.md:18-20` | Calls a finished crate a skeleton | confirmed |  | s04 |
| VC8 | `cam` and `assemblies-drawings` `CONTRACT.md:4` | Claim no dependencies; both have some | confirmed |  | s04 |
| VC9 | `nodegraph_r10_bench.rs:1180-1221` | Leftover thinking aloud | confirmed |  | s02 |
| VC10 | `multiphysics/src/solver.rs:280` | Unresolved sign question in a comment | confirmed |  | s07 |
| VC11 | `outside_repo_import_e2e.rs:532` | "Fails on this base", yet not ignored | confirmed | Whether it passes today is unknown | s09 |
| VC12 | `asset-db/tests/catalog.rs:847` | Skips its checks when the move succeeds | confirmed |  | s01 |
| VC13 | `ci.yml:219` | Refers to a `SPEC.md` ratchet | confirmed |  | s11 |
| VC14 | `h264.rs:15,44,52,60` | "Temporary" wrappers, no link | confirmed |  | s03, s13 |
| VC15 | `ffmpeg_legacy.rs:1-11` | "Temporary" backend, no link | confirmed |  | s03 |
| VC16 | `crash_race_host/mod.rs:14-15` | Names a module that no longer exists | confirmed |  | s10 |
| VC17 | `transport.rs:406,475` | Normalises a Windows stub | confirmed |  | s10, s13 |
| VC18 | `pre_follow_capture.rs:206` | Ignored with no reason | confirmed |  | s10, s13 |
| VC19 | `ci.yml:169-181` | Four skipped tests, no link | confirmed |  | s11, s13 |
| VC20 | `ci.yml:130` | Says the studio is Windows-only; it builds on Linux | confirmed |  | s11, s13 |
| VC21 | `nightly-full-suite.yml:109` | Stale reason for ffprobe | confirmed |  | s11 |
| VC22 | `soft-body/src/config.rs:145` | "Without post-solve hacks" misleads | partly confirmed | True for that profile; the default at `:67` turns the passes on | s06 |
| VC23 | `platform/ui/src/document.rs:86` | "for now" is a shortcut | wrong | Means "for this moment"; keep | s13 |
| VC24 | `broadsword:scripts/test_sdk_identity.py:258` | Stub is a shortcut | wrong | Explains a deliberate test stub; keep | s13 |
| VC25 | `game-runtime/src/world/materials.rs:205` | "for now" is a shortcut | wrong | Describes loading behaviour; keep | s13 |
| VC26 | `outside_repo_import_e2e.rs:504` | Ignored test without reason | wrong | Entry point that other tests start; keep | s13 |

## 3. Top 10 by value

These are the ten items with value 5.

| | Item | Recommendation | Effort | Risk |
|---:|---|---|---|---|
| 1 | U01 GPL FFmpeg and Kitchen_set in nightly CI | Remove both Chocolatey FFmpeg installs and keep Kitchen_set out of the uploaded artifact. | S | low |
| 2 | U132 Reviewer prompt protection and OpenAI calls | Use the existing protected prompt and redacting client in every OpenAI and Codex reviewer run. | S | low |
| 3 | U02 Native manifest and `native_deps.py` drift between the two repos | Correct Broadsword's Kitchen_set label now, then generate or check both manifests from Forge's copy. | M | med |
| 4 | U129 Lists of secret names to hide | Test the Rust and Python secret lists against one shared list. | M | med |
| 5 | U10 Safe single-file writes (temp file, then rename) | Put one `write_atomic` in `foundation` and move every save path to it. | M | med |
| 6 | U11 Path checks: traversal, links, Windows names, canonical form | Put one strict path-check module in `foundation` and delete the local copies. | M | med |
| 7 | U14 Hand-written TOML and config readers | Move every hand-written config reader to `flat_toml`, so that typing mistakes are reported. | M | low |
| 8 | U12 Multi-file publish with rollback in the bridges | Move the 13 bridges to one shared publish-and-rollback routine, one bridge at a time. | L | high |
| 9 | U93 Two Studio programs and their window furniture | Send all new interface work to `host/studio` and move one studio at a time. | L | high |
| 10 | U102 Two game engines and level editors | Settle on `world::Game` and `LevelEditor`, then retire the older set as one project. | L | high |

## 4. Ranked table of all items

The file column shows up to three cited files. Section 9 lists them all with line numbers.

| Rank | ID | Item | Slices | Implementations | Recommended standard | Effort | Risk | Value | Plan overlap | Keep both? |
|---:|---|---|---|---|---|---|---|---|---|---|
| 1 | U01 | GPL FFmpeg and Kitchen_set in nightly CI | s11, s13 | `.github/workflows/ci.yml`, `.github/workflows/nightly-full-suite.yml`, `native/manifest.toml` | Pinned LGPL FFmpeg from `native_deps.py` only; Kitchen_set fetched per job, never uploaded | S | low | 5 very high | RW0; Chocolatey FFmpeg row (P0); N07 (P0) | No |
| 2 | U132 | Reviewer prompt protection and OpenAI calls | s12 | `broadsword:clients/openai_mcp.py`, `broadsword:bench/reviewer/run_openai.py`, `broadsword:bench/coder/openai_provider.py` +2 | `run.py::build_prompt` and the client in `openai_mcp.py` | S | low | 5 very high | none | No |
| 3 | U39 | sRGB and brightness conversion | s02, s03, s07, s08, s10 | `platform/color/src/linear.rs`, `platform/mediaio/src/visual_eval.rs`, `host/desktop-studio/src/image_color_sheet_bridge.rs` +41 | `platform/color/src/linear.rs` | S | low | 4 high | RW2, N04 | No |
| 4 | U67 | Pipe-flow regime limits | s07 | `domains/sim/cfd/src/pipe_friction.rs`, `domains/sim/cfd/src/dimensionless.rs`, `domains/sim/cfd/src/laminar_profiles.rs` +1 | `cfd/src/pipe_friction.rs` | S | low | 4 high | none | No |
| 5 | U97 | Language detection for fonts | s02 | `platform/window-input/src/locale.rs`, `platform/ui/src/fonts.rs` | `platform/window-input/src/locale.rs` | S | low | 4 high | A06 | No |
| 6 | U131 | List of Python tests to run | s12 | `broadsword:crates/broadsword/src/job/python.rs`, `broadsword:.github/workflows/ci.yml`, `broadsword:scripts/chores/suite.py` +1 | Automatic discovery | S | low | 4 high | none | No |
| 7 | U06 | Native test-suite inventory and minimum counts | s11, s12 | `native/integration_suites.json`, `broadsword:scripts/verify_swarm.py`, `scripts/check_native_suites.py` +1 | Forge `native/integration_suites.json` plus one floor table; delete the stale Embree floor | S | low | 3 medium | RW0; B01 | No |
| 8 | U07 | Cargo version pins, `rust-version` and lint settings | s05, s11 | `crash-race/Cargo.toml`, `platform/mediaio/Cargo.toml`, `game-editor/Cargo.toml` +12 | Root `[workspace.dependencies]`, one `rust-version = "1.95"`, inherited `[lints]` | S | low | 3 medium | supports R27, R43, R59 | No |
| 9 | U17 | Base64, percent and hex encoding | s01, s06, s09, s10, s13 | `core/foundation/src/base64_codec.rs`, `core/agent-api/src/percent_codec.rs`, `core/asset-db/src/store.rs` +32 | `foundation::base64_codec`; move `percent_codec` and hex into `foundation` | S | low | 3 medium | none | No |
| 10 | U18 | CRC-32, FNV and fast hash copies | s01, s02, s03, s05, s06, s09, s10, s13 | `core/foundation/src/hash.rs`, `core/mesh-kernel/src/halfedge.rs`, `core/foundation/src/rng.rs` +85 | `foundation::hash`, with the table-driven CRC from `core/reflect/src/crc32.rs` | S | low | 3 medium | none | Partly |
| 11 | U20 | Random number generators | s01, s02, s03, s04, s06, s13 | `core/foundation/src/rng.rs`, `core/mesh-kernel/src/gen.rs`, `domains/cad/brep-kernel/src/brep.rs` +42 | `foundation::rng::{SplitMix64, Rng}` | S | low | 3 medium | none | Partly |
| 12 | U22 | Ray-box, ray-triangle and closest-point code | s06, s07, s08 | `core/foundation/src/intersect.rs`, `domains/physics/rigid-body/src/query.rs`, `core/foundation/src/bvh.rs` +5 | `foundation::intersect` with an entry/exit interval helper | S | low | 3 medium | none | No |
| 13 | U24 | Half-float conversion | s02, s07 | `core/foundation/src/f16.rs`, `domains/render/studio-render/src/aov_layout.rs`, `platform/gpu/src/scene/texture.rs` +4 | `foundation::f16` with the rounding from `studio-render`'s `aov_layout.rs` | S | low | 3 medium | A01, N09 | No |
| 14 | U34 | Loading shared libraries | s02, s13 | `core/foundation/src/dynlib.rs`, `platform/color/src/ocio_native.rs`, `core/foundation/src/plugin.rs` +7 | `foundation::dynlib` | S | low | 3 medium | none | Partly |
| 15 | U38 | Message framing for language servers and debuggers | s08 | `domains/dev/code-editor/src/lsp.rs`, `domains/dev/debugger-profiler/src/dap.rs` | The decoder in `code-editor/src/lsp.rs`, moved to `foundation` | S | low | 3 medium | none | No |
| 16 | U51 | Image denoisers | s03, s07 | `platform/mediaio/src/denoise.rs`, `domains/render/path-tracer/src/denoise.rs`, `domains/render/path-tracer/src/studio.rs` +1 | `mediaio::denoise::JointATrousDenoiser` behind `ImageDenoiser` | S | low | 3 medium | N09 | Partly |
| 17 | U58 | Duplicate crash-sim deck and world types | s06 | `domains/physics/crash-sim-core/src/ls_deck.rs`, `domains/physics/crash-sim-io/src/lsdyna.rs`, `domains/physics/crash-sim-core/src/world.rs` +4 | The types in `crash-sim-core` | S | low | 3 medium | none | No |
| 18 | U73 | Machining formulas and tool types | s04 | `domains/cad/cam/src/feeds_speeds.rs`, `domains/cad/cam/src/chip_thinning.rs`, `domains/cad/cam/src/scallop_height.rs` +1 | One `ToolSpec` and one copy of each formula | S | low | 3 medium | none | No |
| 19 | U74 | Circuit-board ring check and part grouping | s04 | `domains/eda/eda-pcb/src/drc.rs`, `domains/eda/eda-pcb/src/annular_ring.rs`, `domains/eda/eda-pcb/src/fab.rs` +1 | Connect `annular_ring.rs` to `drc.rs`, and `refdes_ranges.rs` to `fab.rs` | S | low | 3 medium | none | No |
| 20 | U76 | CSV reading and writing | s04 | `domains/cad/assemblies-drawings/src/bom.rs`, `domains/eda/eda-pcb/src/fab.rs`, `domains/eda/eda-pcb/src/fab/assembly_check.rs` | One strict RFC 4180 helper | S | low | 3 medium | none | No |
| 21 | U81 | SMPTE timecode | s08 | `domains/media/nle/src/timecode.rs`, `platform/timeline/src/timecode.rs` | `platform/timeline::timecode` | S | low | 3 medium | none | No |
| 22 | U84 | Audio filters (biquad) | s03, s08 | `platform/audio-device/src/biquad.rs`, `platform/game-audio/src/effects.rs`, `domains/audio/audio-dsp/src/effect.rs` +1 | `platform/audio-device/src/biquad.rs`, with live updates added | S | low | 3 medium | none | No |
| 23 | U87 | WAV headers | s03, s10 | `platform/mediaio/src/wav.rs`, `platform/game-audio/src/decode.rs`, `host/desktop-studio/src/daw_workspace.rs` +4 | `platform/mediaio/src/wav.rs` with streaming helpers | S | low | 3 medium | none | No |
| 24 | U112 | Profiler stack parsing | s08 | `domains/dev/debugger-profiler/src/profiler.rs`, `domains/dev/debugger-profiler/src/flame_fold.rs` | `flame_fold.rs` | S | low | 3 medium | none | No |
| 25 | U115 | Green-screen removal | s08 | `domains/media/compositor/src/keyer.rs`, `domains/media/compositor/src/matte.rs` | `compositor/src/matte.rs` | S | low | 3 medium | none | No |
| 26 | U127 | Python readers of `broadsword.toml` | s12 | `broadsword:crates/broadsword/src/config.rs`, `broadsword:clients/openai_mcp.py`, `broadsword:clients/codex_coder.py` +6 | One loader that matches `config.rs` | S | low | 3 medium | none | No |
| 27 | U59 | Beam force loop in the crash solvers | s06 | `domains/physics/crash-sim-core/src/solver.rs`, `domains/physics/crash-sim-core/src/solver_m5.rs`, `domains/physics/crash-sim/src/solver_plateau.rs` | One kernel in `crash-sim-core/src/solver.rs` | S | med | 3 medium | none | No |
| 28 | U128 | Task record files | s12 | `broadsword:crates/broadsword/src/record.rs`, `broadsword:crates/broadsword/src/task/claims.rs`, `broadsword:clients/codex_coder.py` +3 | One Python reader that matches `record.rs` | S | med | 3 medium | none | No |
| 29 | U133 | AI spending records and prices | s12 | `broadsword:clients/openai_review.py`, `broadsword:scripts/usage_sum.py`, `broadsword:bench/models.json` +6 | One ledger reader; prices in `bench/models.json` | S | med | 3 medium | none | No |
| 30 | U135 | Checking and stopping processes | s12 | `broadsword:scripts/chores/wait.py`, `broadsword:clients/openai_review.py`, `broadsword:scripts/chores/scratch.py` +7 | `wait.py::_alive` and `harness.py::kill_tree` | S | med | 3 medium | none | No |
| 31 | U14 | Hand-written TOML and config readers | s01, s04, s05, s06, s07, s08, s12, s13 | `core/foundation/src/flat_toml.rs`, `domains/cad/brep-kernel/src/config.rs`, `domains/game/game-runtime/src/world/input.rs` +49 | `foundation::flat_toml`; Python `tomllib` | M | low | 5 very high | none | Partly |
| 32 | U02 | Native manifest and `native_deps.py` drift between the two repos | s11, s12, s13 | `native/manifest.toml`, `broadsword:scripts/native_deps.py`, `broadsword:scripts/forge_pin_sync.py` +20 | Forge's `native/manifest.toml` and `scripts/native_deps.py` as the source; one mirror check covering every shared file | M | med | 5 very high | RW0; N07, N10, B01 | No |
| 33 | U10 | Safe single-file writes (temp file, then rename) | s01, s02, s05, s07, s08, s09, s10, s12, s13 | `core/asset-db/src/store.rs`, `platform/ui/src/document.rs`, `domains/game/crash-race/src/save.rs` +55 | New `foundation::fs::write_atomic`, based on `core/asset-db/src/store.rs:522-586` | M | med | 5 very high | none | No |
| 34 | U11 | Path checks: traversal, links, Windows names, canonical form | s01, s04, s05, s06, s08, s09, s10, s12, s13 | `core/foundation/src/native.rs`, `domains/cad/brep-kernel/src/config.rs`, `core/foundation/src/path.rs` +59 | One `foundation::path` module: relative-path check, reserved names, `is_link`, confined open, canonicalize | M | med | 5 very high | none | No |
| 35 | U129 | Lists of secret names to hide | s12 | `broadsword:crates/broadsword/src/scrub.rs`, `broadsword:clients/openai_mcp.py`, `broadsword:clients/openai_review.py` +2 | Rust `scrub.rs` rules, with one Python copy checked against them | M | med | 5 very high | none | No |
| 36 | U15 | JSON parsing, field checks and string escaping | s01, s03, s07, s08, s09, s10, s13 | `core/foundation/src/json.rs`, `core/foundation/src/json_form.rs`, `platform/model-import/Cargo.toml` +61 | `foundation::json` and `json_form` | M | low | 4 high | R42, R43 | Partly |
| 37 | U64 | Control-system tools in `block-sim` | s07 | `domains/sim/block-sim/src/lti.rs`, `domains/sim/block-sim/src/pid_controller.rs`, `domains/sim/block-sim/src/freq_response.rs` +5 | `lti.rs`, `routh_hurwitz.rs` and `pid_controller.rs` | M | low | 4 high | none | No |
| 38 | U08 | SDL3, bridge and SDK discovery outside `NativeLib` | s03, s11, s13 | `platform/audio-device/src/backend/sdl/loader.rs`, `native/manifest.toml`, `core/foundation/src/native.rs` +14 | `foundation::native` with a new `NativeLib::Sdl3` | M | med | 4 high | N10, N04, N05, N08, RW0 | No |
| 39 | U27 | Thread pools and background jobs | s04, s05, s06, s07, s08, s09, s10, s13 | `domains/cad/cam/src/surfacing.rs`, `domains/game/project-screen/src/previews.rs`, `domains/physics/fluids/src/smoke.rs` +57 | `core/threads` for computation; one host job model | M | med | 4 high | R23, R28, R31 | Partly |
| 40 | U33 | Starting and stopping child programs | s01, s08 | `core/agent-api/src/asset_gen/adapters/diffusers.rs`, `domains/dev/code-editor/src/supervisor.rs`, `core/agent-api/src/asset_gen/adapters/onnx_trt.rs` +2 | `code-editor/src/supervisor.rs`, moved to a lower layer | M | med | 4 high | none | No |
| 41 | U37 | MCP servers | s01, s09 | `core/agent-api/src/mcp.rs`, `core/agent-api/src/mcp_server.rs`, `host/studio/src/agents.rs` +9 | `core/agent-api/src/mcp_server.rs` | M | med | 4 high | none | Partly |
| 42 | U41 | Tone mapping | s07 | `domains/render/render/src/color.rs`, `domains/render/render/shaders/pbr.wgsl`, `domains/render/path-tracer/src/studio.rs` +3 | `platform/color`: ACES through OCIO and one Khronos Neutral | M | med | 4 high | N04 | No |
| 43 | U46 | glTF reading and writing | s01, s03, s07 | `core/scene/src/gltf.rs`, `platform/model-import/src/glb.rs`, `domains/render/render/src/gltf_load.rs` +13 | `core/scene/src/gltf.rs` plus one GLB writer | M | med | 4 high | R14, R15, R43 | No |
| 44 | U49 | Two copies of the visibility-buffer renderer | s07 | `domains/render/adaptive-render/src/lib.rs`, `domains/render/adaptive-render/shaders/visbuffer.wgsl`, `domains/render/adaptive-render/shaders/cull_hiz.wgsl` +7 | `platform/gpu/src/visbuffer.rs` | M | med | 4 high | none | No |
| 45 | U69 | 2D polygon and segment geometry | s04 | `domains/geo/gis-core/src/planar_polygon.rs`, `domains/cad/constraint-sketch/src/region_props.rs`, `domains/cad/brep-kernel/src/brep.rs` +6 | A shared lower-layer module based on the scale-safe `gis-core` code | M | med | 4 high | RW2 (Z2) | No |
| 46 | U70 | Two 2D sketch models in `parametric-cad` | s04 | `domains/cad/parametric-cad/src/features.rs`, `domains/cad/parametric-cad/src/constrained_sketch.rs` | `ConstrainedSketchSpec` with `constraint-sketch` | M | med | 4 high | none | No |
| 47 | U77 | Latitude and longitude types | s04 | `domains/geo/gis-core/src/proj.rs`, `domains/geo/gis-core/src/great_circle.rs`, `domains/geo/gis-core/src/rhumb_line.rs` +1 | One `LatLon` and one rule for the 180-degree line | M | med | 4 high | none | No |
| 48 | U78 | UTM zones, map bounds and raster sampling | s04 | `domains/geo/gis-core/src/proj.rs`, `domains/geo/gis-core/src/utm_zone.rs`, `domains/geo/gis-core/src/spatial.rs` +2 | `utm_zone::zone_for`, one bounds type and one sampler | M | med | 4 high | N06 | Partly |
| 49 | U85 | Loudness meters | s08 | `domains/audio/daw/src/metering.rs`, `domains/media/nle/src/loudness_meter.rs`, `domains/audio/audio-dsp/src/effect.rs` +2 | One meter in `platform/mediaio` | M | med | 4 high | none | No |
| 50 | U89 | Sound output and the two audio editors | s01, s05, s09, s10 | `core/live-link/src/audio_out.rs`, `domains/game/game-runtime/src/audio_fx.rs`, `host/desktop-studio/src/studio_audio.rs` +18 | `audio-device` (SDL3) on both systems; `daw_workspace` as the editor | M | med | 4 high | N10, R44 | No |
| 51 | U114 | Rename across files | s08 | `domains/dev/semantic-index/src/refactor.rs`, `domains/dev/semantic-index/src/rust_workspace/rename.rs`, `domains/dev/code-editor/src/workspace_edit.rs` +3 | `workspace_edit` commit with `rust_workspace` rename | M | med | 4 high | none | No |
| 52 | U122 | Choosing which tests to run | s12 | `broadsword:crates/broadsword/src/affected.rs`, `broadsword:scripts/forge_merge.py`, `broadsword:scripts/chores/suite.py` +1 | `broadsword:crates/broadsword/src/affected.rs` | M | med | 4 high | none | No |
| 53 | U123 | Reading test logs | s12 | `broadsword:crates/broadsword/src/job/steps.rs`, `broadsword:crates/broadsword-ui/src/data.rs`, `broadsword:scripts/verify_swarm.py` +5 | `failure_summary.py` and the UI's `test_log` | M | med | 4 high | none | No |
| 54 | U125 | Licence rules | s12 | `broadsword:scripts/native_deps.py`, `broadsword:scripts/check_licenses.py`, `broadsword:scripts/linux_notices.py` +1 | One shared policy module | M | high | 4 high | none | No |
| 55 | U09 | Twelve hand-written `Cargo.toml` dependency tests | s08 | `domains/image/brush-engine/tests/structure.rs`, `domains/audio/audio-dsp/tests/structure.rs`, `domains/dev/code-editor/tests/structure.rs` +1 | One workspace-level check | S | low | 2 low | none | No |
| 56 | U25 | Morton codes and Halton sequences | s07 | `domains/render/render/src/halton_sequence.rs`, `domains/render/render/src/morton_tile.rs`, `domains/render/render/src/taa.rs` +3 | One low-discrepancy module and one Morton helper | S | low | 2 low | none | No |
| 57 | U35 | Command-line parsing and the `iwN` script helpers | s10, s13 | `host/desktop-studio/src/iw5_script.rs`, `broadsword:crates/broadsword/src/lib.rs`, `host/desktop-studio/src/iw6_script.rs` +16 | A small `foundation::cli`; one `iw_script_common` module | S | low | 2 low | none | No |
| 58 | U72 | Regenerated drawing wrappers | s04 | `domains/cad/assemblies-drawings/src/regenerated.rs` | `RegeneratedBrepDrawing` | S | low | 2 low | none | No |
| 59 | U95 | Fuzzy search | s02 | `platform/editor-shell/src/fuzzy.rs`, `platform/ui/src/controls/search.rs` | `editor-shell/src/fuzzy.rs` with several-word search added | S | low | 2 low | none | No |
| 60 | U101 | Duplicate Inter font files | s03 | `platform/game-ui/src/fonts.rs`, `platform/ui/src/fonts.rs`, `platform/text/src/font.rs` +1 | One copy in `platform/text` | S | low | 2 low | A03, R45 | Partly |
| 61 | U113 | Line and column lookup | s08 | `domains/dev/code-editor/src/buffer.rs`, `domains/dev/code-editor/src/session.rs`, `domains/dev/semantic-index/src/line_index.rs` +1 | `LineIndex` for fixed text; `TextBuffer` for edited text | S | low | 2 low | none | Partly |
| 62 | U116 | Automatic threshold (Otsu) | s08 | `domains/image/raster/src/histogram.rs`, `domains/image/raster/src/otsu_threshold.rs` | `otsu_threshold.rs` | S | low | 2 low | none | No |
| 63 | U130 | Finding the main checkout, and small Python helpers | s12, s13 | `broadsword:crates/broadsword/src/config.rs`, `broadsword:scripts/check_licenses.py`, `broadsword:clients/openai_mcp.py` +18 | One small shared module | S | low | 2 low | none | Partly |
| 64 | U05 | Copied CI setup steps, test lists and the clippy ratchet | s11, s13 | `.github/workflows/ci.yml`, `.github/workflows/nightly-full-suite.yml`, `domains/render/render/Cargo.toml` +2 | Local composite actions, one test-list file, clippy ratchet moved to `scripts/` and run on Linux too | M | low | 3 medium | RW0 (CI) | No |
| 65 | U29 | Logging, tracing and time formatting | s01, s13 | `core/profiler/src/lib.rs`, `core/foundation/src/log.rs`, `broadsword:crates/broadsword/src/pause.rs` +43 | `core/profiler` for timing; choose one log sink; one UTC formatter | M | low | 3 medium | R19, R46 | No |
| 66 | U31 | Test temp folders and shared test helpers | s01, s04, s05, s06, s09, s10, s13 | `core/foundation/tests/plugin.rs`, `domains/geo/gis-core/tests/contours_and_vector_export.rs`, `decal-screen/tests/screen.rs` +93 | One test-support `ScratchDir` that honours `FORGE_SCRATCH_DIR` | M | low | 3 medium | R27 | No |
| 67 | U36 | Racing command-line programs | s09 | `host/desktop-studio/src/bin/heat.rs`, `host/desktop-studio/src/bin/pass.rs`, `host/desktop-studio/src/bin/sprint.rs` +2 | Shared `crash_race_host` runner | M | low | 3 medium | none | No |
| 68 | U40 | White balance and 3D colour tables | s08 | `platform/color/src/cct_estimate.rs`, `domains/media/compositor/src/grade.rs`, `compositor/src/white_balance.rs` +2 | `platform/color` | M | low | 3 medium | N04 | No |
| 69 | U62 | FFT use and the reference versions | s01, s03 | `core/numerics/src/dense.rs`, `platform/game-audio/src/convolver.rs`, `core/numerics/src/sparse.rs` +3 | `core/numerics/src/fft.rs` | M | low | 3 medium | R13, R37 | Partly |
| 70 | U04 | C++ bridge builders and compiler discovery | s04, s11, s13 | `domains/cad/brep-kernel/native/build_bridge.py`, `platform/color/native/build_bridge.py`, `platform/clip-pack/build.rs` +4 | One shared Python helper plus a thin spec per bridge; `cc` crate in `build.rs` | M | med | 3 medium | N04, N05, N08, R06 | No |
| 71 | U23 | Cross-platform repeatable sin, exp and log | s03, s06 | `platform/bodies/src/math.rs`, `domains/physics/crash-sim-core/src/cad/rail.rs`, `platform/game-physics/src/vehicle/engine.rs` +14 | One written policy: `libm` where results must match across systems | M | med | 3 medium | R18 | Partly |
| 72 | U54 | Volume and inertia of solids | s03, s04, s06 | `platform/bodies/src/hull.rs`, `domains/cad/brep-kernel/src/tessellated_props.rs`, `platform/destruction-kit/src/mass_props.rs` +9 | `platform/destruction-kit/src/mass_props.rs`, moved lower | M | med | 3 medium | none | No |
| 73 | U60 | Small matrix solvers (QR and 3x3 eigen) | s04, s06 | `domains/cad/constraint-sketch/src/solve.rs`, `core/numerics/src/dense.rs`, `domains/cad/constraint-sketch/src/dof.rs` +10 | `core/numerics`, with pivoted QR added | M | med | 3 medium | R13 | No |
| 74 | U63 | ODE solvers, complex numbers and polynomials | s07 | `domains/sim/block-sim/src/rk45.rs`, `core/numerics/src/fft.rs`, `core/numerics/src/ode.rs` +9 | `block-sim/src/rk45.rs` moved to `core/numerics`; one `Complex` and one `Poly` | M | med | 3 medium | none | No |
| 75 | U65 | Stress formulas in `fem` | s07 | `domains/sim/fem/src/stress_analysis.rs`, `domains/sim/fem/src/principal_stress.rs`, `domains/sim/fem/src/elasticity.rs` +1 | The engine in `principal_stress.rs` | M | med | 3 medium | none | No |
| 76 | U66 | Two-dimensional flow solvers | s07 | `domains/sim/cfd/src/solver.rs`, `domains/sim/cfd/src/cavity.rs`, `domains/sim/cfd/src/turbulent.rs` +1 | `cfd/src/turbulent.rs` and `ghia.rs` | M | med | 3 medium | none | No |
| 77 | U71 | CAD sessions: built-in and OCCT | s04 | `domains/cad/parametric-cad/src/transaction.rs`, `domains/cad/parametric-cad/src/occt.rs`, `domains/cad/brep-kernel/src/brep.rs` +4 | Keep both engines; share the session code | M | med | 3 medium | N05 | Partly |
| 78 | U86 | Sample conversion and decibels | s03, s10 | `platform/audio-device/src/sample_convert.rs`, `host/desktop-studio/src/daw_io.rs`, `host/desktop-studio/src/audio_game_bridge.rs` +11 | `audio-device` `sample_convert` and `level_meter` | M | med | 3 medium | none | No |
| 79 | U88 | Audio resampling | s03 | `platform/game-audio/src/resampler.rs`, `platform/mediaio/src/audio.rs`, `platform/mediaio/src/ffmpeg_native/resample.rs` +1 | The Rust resampler in `game-audio` | M | med | 3 medium | N01 | Partly |
| 80 | U96 | Viewport camera and move handles | s02 | `platform/viewport-tools/src/camera.rs`, `platform/editor-shell/src/viewport_state.rs` | `platform/viewport-tools` | M | med | 3 medium | none | No |
| 81 | U107 | Lap timers and ghost cars | s05 | `domains/game/crash-race/src/track.rs`, `domains/game/crash-race/src/ghost_delta.rs`, `domains/game/crash-race/src/lap_timer.rs` +1 | `track::LapTimer` and `ghost_delta::GhostLap` | M | med | 3 medium | none | No |
| 82 | U108 | Level file formats | s01 | `core/live-link/src/level.rs`, `core/live-link/src/level_document.rs`, `core/agent-api/src/lib.rs` +1 | `BSLEVEL 2` | M | med | 3 medium | none | No |
| 83 | U111 | Syntax-tree wrappers | s08 | `domains/dev/code-editor/src/syntax.rs`, `domains/dev/code-editor/src/cst.rs`, `domains/dev/semantic-index/src/syntax.rs` +1 | One shared wrapper in `domains/dev` | M | med | 3 medium | R47-R50 | No |
| 84 | U120 | Per-worktree build folders | s12 | `broadsword:crates/broadsword/src/cargo_target.rs`, `broadsword:scripts/chores/_cargo_target.py`, `broadsword:crates/broadsword-ui/src/artifacts.rs` | One naming and ownership rule in Rust and Python | M | med | 3 medium | none | Partly |
| 85 | U121 | Layer-rule checker | s12 | `broadsword:crates/broadsword/src/deprule.rs`, `broadsword:scripts/forge_merge.py` | `broadsword:crates/broadsword/src/deprule.rs`, with path-based layers | M | med | 3 medium | none | No |
| 86 | U124 | Agent transcript reading | s12 | `broadsword:scripts/chores/_transcript.py`, `broadsword:scripts/chores/stale.py`, `broadsword:scripts/chores/compaction.py` +5 | `scripts/chores/_transcript.py` | M | med | 3 medium | none | No |
| 87 | U134 | Python safe file writing | s12 | `broadsword:crates/broadsword/src/config.rs`, `broadsword:scripts/native_deps.py`, `broadsword:scripts/linux_notices.py` +18 | One `fs_safety` helper | M | med | 3 medium | none | Partly |
| 88 | U12 | Multi-file publish with rollback in the bridges | s09, s10 | `host/desktop-studio/src/app/package/staging.rs`, `host/desktop-studio/src/bridge_support.rs`, `host/desktop-studio/tests/art/lod_rollback.rs` +44 | `bridge_support::publish_staged_dir_with_commit`, plus file-identity checks | L | high | 5 very high | none | No |
| 89 | U93 | Two Studio programs and their window furniture | s02, s09 | `platform/editor-shell/src/dock.rs`, `platform/editor-shell/src/theme.rs`, `platform/editor-shell/src/hotkey.rs` +21 | `host/studio` with `platform/ui` as the target | L | high | 5 very high | R09, R10, R11, R42, R43 | Partly |
| 90 | U102 | Two game engines and level editors | s05 | `domains/game/game-runtime/src/lib.rs`, `domains/game/game-editor/src/lib.rs`, `domains/game/game-runtime/src/physics.rs` +31 | `world::Game` with `LevelEditor` and `Session` | L | high | 5 very high | RW1 (physics) | No |
| 91 | U13 | Undoing asset-database changes after a failed publish | s10 | `asset_gen/studio.rs`, `host/desktop-studio/src/audio_spectral_bridge.rs`, `host/desktop-studio/src/sim_matrix_sweep_bridge.rs` +5 | `asset_merge::merge_asset_db` or a real `AssetDb` transaction | L | med | 4 high | none | No |
| 92 | U44 | PNG, JPEG and PPM reading and writing | s02, s03, s05, s07, s08, s10, s13 | `platform/mediaio/src/png.rs`, `platform/mediaio/Cargo.toml`, `domains/game/project-screen/src/pictures.rs` +47 | `platform/mediaio` | L | med | 4 high | R12, R15, R16, R27, R60 | No |
| 93 | U91 | FFmpeg calls and video export | s03, s10 | `platform/mediaio/src/h264.rs`, `host/desktop-studio/src/media_delivery/deliver.rs`, `platform/mediaio/src/codec/bitstream.rs` +12 | `media_delivery` runner and `mediaio` codec layer | L | high | 4 high | N01 | No |
| 94 | U103 | Game package formats | s05 | `domains/game/game-runtime/src/lib.rs`, `domains/game/game-runtime/src/manifest.rs`, `domains/game/game-runtime/src/world/package.rs` +3 | `BSGAMEPKG 2` with `broadsword-game` | L | high | 4 high | RW0/RW3 (packaging) | No |
| 95 | U119 | Build locks and file locks | s12, s13 | `broadsword:crates/broadsword/src/lock.rs`, `broadsword:scripts/chores/_common.py`, `core/asset-db/src/lock.rs` +8 | `state/build.lock` through OS locks | L | high | 4 high | none | No |
| 96 | U43 | Heat-map colours and plot drawing | s10 | `host/desktop-studio/src/bridge_support.rs`, `host/desktop-studio/src/cad_fem_bridge.rs`, `host/desktop-studio/src/audio_spectral_bridge.rs` +12 | `bridge_support::PlotCanvas` and one colour-map module | M | low | 2 low | none | No |
| 97 | U45 | Image buffers, picture comparison and GPU readback | s02, s07 | `platform/text/src/image.rs`, `platform/gpu/src/presenter.rs`, `domains/render/render/tests/common/mod.rs` +19 | `mediaio::visual_eval` for comparison; `gpu` `FrameReadback` for readback | M | low | 2 low | R28, R58, N09 | No |
| 98 | U50 | Mesh simplification and meshlet helpers | s01, s07 | `core/adaptive-geom/src/optimize.rs`, `domains/render/adaptive-render/src/oct_normal.rs`, `core/adaptive-geom/src/simplify.rs` +3 | `core/adaptive-geom`, taking the more exact `adaptive-render` maths | M | low | 2 low | R21 | Partly |
| 99 | U53 | Spatial hashing | s06 | `core/foundation/src/spatial_hash.rs`, `domains/physics/crash-sim-core/src/broadphase.rs`, `domains/physics/soft-body/src/spatial_hash.rs` +5 | `foundation::spatial_hash` | M | low | 2 low | none | Partly |
| 100 | U42 | Blend modes, blur, mipmaps and morphology | s02, s08 | `platform/picture-blocks/src/pack.rs`, `domains/media/compositor/src/image.rs`, `domains/image/raster/src/blend.rs` +9 | Shared blend maths in `platform/color`; one Gaussian kernel in `compositor` | M | med | 2 low | R03, R08 | Partly |
| 101 | U98 | Studio settings files | s09 | `host/studio/src/settings.rs`, `host/desktop-studio/src/studio_settings.rs` | `host/studio/src/settings.rs` | M | med | 2 low | none | No |
| 102 | U100 | Two paint canvases | s09 | `host/desktop-studio/src/studio_shell/interactive/paint.rs`, `host/desktop-studio/src/studio_shell/image_doc.rs` | `ImageDocument` | M | med | 2 low | none | No |
| 103 | U104 | Multiplayer protocols | s05 | `domains/game/game-runtime/src/lib.rs`, `domains/game/game-runtime/src/replication.rs`, `domains/game/game-runtime/src/world/net/mod.rs` +14 | `world/net`; keep crash-race lockstep | M | med | 2 low | none | Partly |
| 104 | U105 | Background file loading in editors | s05 | `platform/ui/src/loading.rs`, `domains/game/sound-screen/src/library.rs`, `domains/game/game-editor/src/session/files.rs` | `studio_ui::loading::Library` | M | med | 2 low | none | No |
| 105 | U126 | Disk clean-up rules | s12 | `broadsword:crates/broadsword/src/cleanup.rs`, `broadsword:scripts/housekeeping.py`, `broadsword:scripts/chores/scratch.py` +1 | `cleanup.rs` for running; one Python rule list | M | med | 2 low | none | No |
| 106 | U19 | SHA-256 streaming and the second implementation | s10, s13 | `core/foundation/src/sha256.rs`, `host/desktop-studio/src/asset_gen/import.rs`, `broadsword:crates/broadsword/src/task.rs` +5 | `foundation::sha256::sha256_reader` inside Forge | S | low | 1 minimal | none | Partly |
| 107 | U68 | Line plots in `matrix-lang` | s07 | `domains/sim/matrix-lang/src/eval.rs`, `domains/sim/matrix-lang/src/plot.rs` | `matrix-lang/src/plot.rs` | S | low | 1 minimal | none | No |
| 108 | U30 | Error style: typed errors or plain text | s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s12, s13 | `core/adaptive-geom/src/cluster.rs`, `platform/timeline/src/capi.rs`, `platform/game-audio/src/error.rs` +70 | One typed error per crate; plain text only at the screen or command line | L | low | 3 medium | none | No |
| 109 | U03 | Linux SDK staging, receipts and source pins | s11, s12 | `scripts/native_deps.py`, `native/manifest.toml`, `broadsword:scripts/stage_linux_native.py` +3 | `scripts/native_deps.py` with hardlinking and bridge building added; build scripts read pins from the manifest | L | med | 3 medium | RW0 (SDKs) | No |
| 110 | U21 | Vector, matrix and quaternion types | s01, s02, s04, s05, s06, s07 | `core/foundation/src/vec.rs`, `domains/game/crash-race/src/vec3.rs`, `core/foundation/src/mat.rs` +62 | `foundation::{vec, mat, quat, transform, aabb}` | L | med | 3 medium | V04, R18 | No |
| 111 | U26 | Undo and redo stacks | s01, s02, s04, s08, s09, s10 | `core/foundation/src/undo.rs`, `domains/cad/parametric-cad/src/history.rs`, `host/desktop-studio/src/daw_workspace.rs` +23 | `foundation::undo::History` as the shared bounded stack | L | med | 3 medium | none | Partly |
| 112 | U48 | Ray-tracing trees and CPU path tracers | s01, s07 | `core/foundation/src/bvh.rs`, `platform/gpu/shaders/compute_rt.wgsl`, `core/foundation/src/intersect.rs` +3 | `path-tracer` `Tree`; retire `bvh.rs`; specialised core trees stay | L | med | 3 medium | B01, R26 | Partly |
| 113 | U55 | Convex hulls and cutting solids | s03, s06 | `platform/bodies/src/hull/build.rs`, `platform/destruction-kit/src/convex.rs`, `platform/bodies/src/hull/large.rs` +10 | One shared slicer and one f64 hull builder in a lower layer | L | med | 3 medium | none | Partly |
| 114 | U61 | Sparse matrices and FEM assembly | s06, s07 | `core/numerics/src/sparse.rs`, `domains/sim/fem/src/solver.rs`, `domains/physics/crash-sim-core/Cargo.toml` +16 | `core/numerics/src/{sparse,dense}.rs` | L | med | 3 medium | R13 | No |
| 115 | U79 | Animation curves, easing and fades | s02, s03, s08 | `platform/animation-core/src/curve.rs`, `platform/animation-core/src/easing.rs`, `platform/animation-core/src/arc_length_table.rs` +19 | `animation-core` for easing and springs; one arc-length table; shared fade maths in a platform crate | L | med | 3 medium | R42 | Partly |
| 116 | U83 | Skeletons, skinning and limb solving | s08 | `domains/model/rigging-tools/src/skeleton.rs`, `domains/model/rigging-tools/src/dqs.rs`, `domains/model/rigging-tools/src/constraints.rs` +4 | `platform/animation-core` | L | med | 3 medium | none | No |
| 117 | U92 | Video editor preview caches | s08 | `domains/media/nle/src/preview.rs`, `domains/media/nle/src/cache.rs`, `domains/media/nle/src/linear_preview.rs` | `nle/src/cache.rs`, extended to HDR | L | med | 3 medium | none | No |
| 118 | U118 | Mesh subdivision and smoothing | s08 | `domains/model/procedural-geometry/src/mesh.rs`, `domains/model/procedural-geometry/src/subdivision.rs`, `domains/model/sculpting/src/mesh.rs` +10 | `core/mesh-kernel` and `sculpt` | L | med | 3 medium | none | No |
| 119 | U56 | Rigid-body engines and adapters | s06 | `domains/physics/rigid-body/src/own_backend.rs`, `domains/physics/crash-sim/src/debris.rs`, `domains/physics/rigid-body/tests/rapier/mod.rs` | `platform/bodies`; `BuiltinPgs` as test oracle only | L | high | 3 medium | R30 | Partly |
| 120 | U94 | Window and input handling | s02 | `platform/window-input/src/win32.rs`, `platform/window-input/src/host.rs`, `platform/window-input/src/desktop.rs` +5 | `platform/window-input` | L | high | 3 medium | N10, R59 | No |
| 121 | U16 | Serialization formats and project containers | s01, s02, s03, s08, s09, s13 | `core/foundation/src/serial.rs`, `platform/materials/src/file.rs`, `platform/destruction-kit/src/bytes.rs` +56 | `json_form` for readable files, `foundation::serial` for versioned binary | L | med | 2 low | R20, R35, R42, R43 | Partly |
| 122 | U99 | File pickers | s09 | `host/studio/src/files.rs`, `host/desktop-studio/src/file_browser.rs`, `host/desktop-studio/src/path_requests.rs` | System dialog (`rfd`); keep `PathRequest` for scripts | L | med | 2 low | R33 | Partly |
| 123 | U82 | Node-graph engines | s02, s08 | `platform/nodegraph/src/graph.rs`, `platform/nodegraph/src/value.rs`, `platform/nodegraph/src/eval.rs` +11 | `platform/nodegraph` for editors; share cycle checks only | L | high | 2 low | R57 | Partly |
| 124 | U32 | Benchmark timing helpers | s03, s06 | `core/foundation/src/bench.rs`, `platform/audio-device/examples/bench_audio_device.rs`, `crash-sim-core/examples/bench_parallel_solver.rs` +33 | An extended `foundation::bench` | M | low | 1 minimal | none | No |
| keep | U28 | Lock-free rings and SIMD styles | s03 | `platform/audio-device/src/ring.rs`, `platform/bodies/src/simd.rs`, `platform/game-audio/src/queue.rs` +3 | Keep both rings; write down one rule for fused multiply-add | M | med | 1 minimal | none | Yes |
| keep | U47 | USD backends and exporters | s01, s09 | `core/scene/src/usd.rs`, `host/agent-model/src/usd.rs`, `core/scene/src/usd_write.rs` +2 | Keep, behind the one `UsdBackend` interface | L | high | 2 low | R24, R25, N07, N08 | Yes |
| keep | U52 | Surface shading formulas | s07 | `domains/render/render/src/brdf.rs`, `domains/render/render/shaders/pbr.wgsl`, `domains/render/path-tracer/src/material.rs` +3 | Keep CPU and GPU pairs; align constants; merge `material.rs` into `studio.rs` | M | med | 2 low | none | Yes |
| keep | U57 | Cloth and hair solver against NeDO | s06 | `domains/physics/soft-body/src/cloth.rs`, `domains/physics/soft-body/src/tissue.rs`, `domains/physics/soft-body/src/hair.rs` +3 | Keep both | L | high | 1 minimal | A01 | Yes |
| keep | U75 | Two Gerber readers | s04 | `domains/eda/eda-pcb/src/fab.rs`, `domains/eda/eda-pcb/src/gerber_verifier.rs` | Keep both | S | low | 1 minimal | none | Yes |
| keep | U80 | Timeline and sequence engines | s02 | `src/track.rs`, `src/time.rs`, `src/clock.rs` +11 | Keep both facades | L | high | 1 minimal | none | Yes |
| keep | U90 | Compressed-audio decoders | s03 | `platform/game-audio/src/owned/mod.rs`, `platform/game-audio/src/owned/flac.rs`, `platform/game-audio/src/owned/ogg.rs` +8 | In-house decoders in `game-audio`; Symphonia until parity | L | high | 3 medium | R44, R39, N01 | Yes |
| keep | U106 | Two code editors | s05 | `level-screen/src/settings.rs`, `platform/ui/src/document.rs`, `script-screen/src/document.rs` +1 | Keep for now; share the text buffer later | L | med | 2 low | R32, R47-R50 | Yes |
| keep | U109 | Command and capability lists | s01 | `core/reflect/src/command.rs`, `core/agent-api/src/capabilities.rs` | Keep both | L | med | 1 minimal | none | Yes |
| keep | U110 | Two built copies of Luau | s03 | `platform/game-script/Cargo.toml`, `platform/script-check/build.rs`, `platform/script-check/src/isolate.h` | Keep both; add a version check | L | high | 2 low | V01, V02 | Yes |
| keep | U117 | Tiled canvases | s08 | `domains/image/brush-engine/src/tiles.rs`, `domains/image/raster/src/tile.rs`, `domains/image/raster/src/paint.rs` | Keep both | M | low | 1 minimal | none | Yes |

## 5. Consolidation plan

Scope counts cover cited files only, so some items touch more.

### Quick wins (26)

| Rank | ID | Item | Standardise on | Scope | Effort | Risk |
|---:|---|---|---|---|---|---|
| 1 | U01 | GPL FFmpeg and Kitchen_set in nightly CI | Pinned LGPL FFmpeg from `native_deps.py` only; Kitchen_set fetched per job, never uploaded | 3 cited files in 2 areas: `.github`, `native` | S | low |
| 2 | U132 | Reviewer prompt protection and OpenAI calls | `run.py::build_prompt` and the client in `openai_mcp.py` | 5 cited files in 2 areas: `broadsword:clients`, `broadsword:bench` | S | low |
| 3 | U39 | sRGB and brightness conversion | `platform/color/src/linear.rs` | 44 cited files in 13 areas: `platform/color`, `platform/mediaio`, `host/desktop-studio`, `domains/render/path-tracer` +9 | S | low |
| 4 | U67 | Pipe-flow regime limits | `cfd/src/pipe_friction.rs` | 4 cited files in 1 area: `domains/sim/cfd` | S | low |
| 5 | U97 | Language detection for fonts | `platform/window-input/src/locale.rs` | 2 cited files in 2 areas: `platform/window-input`, `platform/ui` | S | low |
| 6 | U131 | List of Python tests to run | Automatic discovery | 4 cited files in 3 areas: `crates`, `broadsword:.github`, `broadsword:scripts` | S | low |
| 7 | U06 | Native test-suite inventory and minimum counts | Forge `native/integration_suites.json` plus one floor table; delete the stale Embree floor | 4 cited files in 3 areas: `native`, `broadsword:scripts`, `scripts` | S | low |
| 8 | U07 | Cargo version pins, `rust-version` and lint settings | Root `[workspace.dependencies]`, one `rust-version = "1.95"`, inherited `[lints]` | 15 cited files in 15 areas: `crash-race`, `platform/mediaio`, `game-editor`, `platform/clip-pack` +11 | S | low |
| 9 | U17 | Base64, percent and hex encoding | `foundation::base64_codec`; move `percent_codec` and hex into `foundation` | 35 cited files in 17 areas: `core/foundation`, `core/agent-api`, `core/asset-db`, `core/scene` +13 | S | low |
| 10 | U18 | CRC-32, FNV and fast hash copies | `foundation::hash`, with the table-driven CRC from `core/reflect/src/crc32.rs` | 88 cited files in 45 areas: `core/foundation`, `core/mesh-kernel`, `core/asset-db`, `core/reflect` +41 | S | low |
| 11 | U20 | Random number generators | `foundation::rng::{SplitMix64, Rng}` | 45 cited files in 25 areas: `core/foundation`, `core/mesh-kernel`, `domains/cad/brep-kernel`, `domains/physics/destruction` +21 | S | low |
| 12 | U22 | Ray-box, ray-triangle and closest-point code | `foundation::intersect` with an entry/exit interval helper | 8 cited files in 7 areas: `core/foundation`, `domains/physics/rigid-body`, `domains/physics/fluids`, `domains/image/texture-author` +3 | S | low |
| 13 | U24 | Half-float conversion | `foundation::f16` with the rounding from `studio-render`'s `aov_layout.rs` | 7 cited files in 6 areas: `core/foundation`, `domains/render/studio-render`, `platform/gpu`, `domains/render/path-tracer` +2 | S | low |
| 14 | U34 | Loading shared libraries | `foundation::dynlib` | 10 cited files in 7 areas: `core/foundation`, `platform/color`, `platform/window-input`, `core/scene` +3 | S | low |
| 15 | U38 | Message framing for language servers and debuggers | The decoder in `code-editor/src/lsp.rs`, moved to `foundation` | 2 cited files in 2 areas: `domains/dev/code-editor`, `domains/dev/debugger-profiler` | S | low |
| 16 | U51 | Image denoisers | `mediaio::denoise::JointATrousDenoiser` behind `ImageDenoiser` | 4 cited files in 2 areas: `platform/mediaio`, `domains/render/path-tracer` | S | low |
| 17 | U58 | Duplicate crash-sim deck and world types | The types in `crash-sim-core` | 7 cited files in 3 areas: `domains/physics/crash-sim-core`, `domains/physics/crash-sim-io`, `domains/physics/crash-sim` | S | low |
| 18 | U73 | Machining formulas and tool types | One `ToolSpec` and one copy of each formula | 4 cited files in 1 area: `domains/cad/cam` | S | low |
| 19 | U74 | Circuit-board ring check and part grouping | Connect `annular_ring.rs` to `drc.rs`, and `refdes_ranges.rs` to `fab.rs` | 4 cited files in 1 area: `domains/eda/eda-pcb` | S | low |
| 20 | U76 | CSV reading and writing | One strict RFC 4180 helper | 3 cited files in 2 areas: `domains/cad/assemblies-drawings`, `domains/eda/eda-pcb` | S | low |
| 21 | U81 | SMPTE timecode | `platform/timeline::timecode` | 2 cited files in 2 areas: `domains/media/nle`, `platform/timeline` | S | low |
| 22 | U84 | Audio filters (biquad) | `platform/audio-device/src/biquad.rs`, with live updates added | 4 cited files in 4 areas: `platform/audio-device`, `platform/game-audio`, `domains/audio/audio-dsp`, `domains/audio/daw` | S | low |
| 23 | U87 | WAV headers | `platform/mediaio/src/wav.rs` with streaming helpers | 7 cited files in 3 areas: `platform/mediaio`, `platform/game-audio`, `host/desktop-studio` | S | low |
| 24 | U112 | Profiler stack parsing | `flame_fold.rs` | 2 cited files in 1 area: `domains/dev/debugger-profiler` | S | low |
| 25 | U115 | Green-screen removal | `compositor/src/matte.rs` | 2 cited files in 1 area: `domains/media/compositor` | S | low |
| 26 | U127 | Python readers of `broadsword.toml` | One loader that matches `config.rs` | 9 cited files in 3 areas: `broadsword:crates/broadsword`, `broadsword:clients`, `broadsword:scripts` | S | low |

### Small first steps inside bigger items

These 15 steps can be done early. They are not counted as quick wins.

| Item | First step |
|---|---|
| U02 Native manifest and `native_deps.py` drift between the two repos | Correct the Kitchen_set licence label in Broadsword and mark it optional. Add `native_deps.py` to the `forge_pin_sync.py` mirror list. |
| U11 Path checks: traversal, links, Windows names, canonical form | Add the reserved-name check to `eda_cad_thermal_bridge.rs` and the junction check to `agent-model`. |
| U10 Safe single-file writes (temp file, then rename) | Fix `ui_compositor.rs:917` first; it has the weakest save code. |
| U78 UTM zones, map bounds and raster sampling | Call `utm_zone::zone_for` from `wgs84_to_utm`. |
| U31 Test temp folders and shared test helpers | Use the existing safe temp helper throughout `crash-sim-io/src/replay.rs`. |
| U91 FFmpeg calls and video export | Put a limit on program output in `media_export.rs` and `compositing/source.rs`. |
| U13 Undoing asset-database changes after a failed publish | Fix the rollback in `audio_spectral_bridge.rs:2048` so ids and links survive. |
| U64 Control-system tools in `block-sim` | Delete the older Routh module in `lti.rs` in favour of `routh_hurwitz.rs`. |
| U41 Tone mapping | Give the two ACES curves different names. |
| U26 Undo and redo stacks | Replace `Vec::remove(0)` with `VecDeque` in the two undo stacks. |
| U27 Thread pools and background jobs | Remove the unused `pollster` dependency from `vector2d` and `raster`. |
| U43 Heat-map colours and plot drawing | Share one `INFERNO_STOPS` table. |
| U88 Audio resampling | Use one `bessel_i0` in the four audio files. |
| U93 Two Studio programs and their window furniture | Remove the `StudioDomain` copy of `StudioKind`. |
| U135 Checking and stopping processes | Copy the correct `kill_tree` and `_pid_alive` behaviour into the two clients. |

### Medium refactors (74)

| Rank | ID | Item | Standardise on | Scope | Effort | Risk |
|---:|---|---|---|---|---|---|
| 27 | U59 | Beam force loop in the crash solvers | One kernel in `crash-sim-core/src/solver.rs` | 3 cited files in 2 areas: `domains/physics/crash-sim-core`, `domains/physics/crash-sim` | S | med |
| 28 | U128 | Task record files | One Python reader that matches `record.rs` | 6 cited files in 3 areas: `broadsword:crates/broadsword`, `broadsword:clients`, `broadsword:scripts` | S | med |
| 29 | U133 | AI spending records and prices | One ledger reader; prices in `bench/models.json` | 9 cited files in 6 areas: `broadsword:clients`, `broadsword:scripts`, `broadsword:bench`, `clients` +2 | S | med |
| 30 | U135 | Checking and stopping processes | `wait.py::_alive` and `harness.py::kill_tree` | 10 cited files in 5 areas: `broadsword:scripts`, `broadsword:clients`, `broadsword:bench`, `broadsword:crates/broadsword` +1 | S | med |
| 31 | U14 | Hand-written TOML and config readers | `foundation::flat_toml`; Python `tomllib` | 52 cited files in 42 areas: `core/foundation`, `domains/cad/brep-kernel`, `domains/game/game-runtime`, `domains/sim/block-sim` +38 | M | low |
| 32 | U02 | Native manifest and `native_deps.py` drift between the two repos | Forge's `native/manifest.toml` and `scripts/native_deps.py` as the source; one mirror check covering every shared file | 23 cited files in 13 areas: `native`, `broadsword:scripts`, `scripts`, `broadsword:native` +9 | M | med |
| 33 | U10 | Safe single-file writes (temp file, then rename) | New `foundation::fs::write_atomic`, based on `core/asset-db/src/store.rs:522-586` | 58 cited files in 22 areas: `core/asset-db`, `platform/ui`, `domains/game/crash-race`, `domains/render/path-tracer` +18 | M | med |
| 34 | U11 | Path checks: traversal, links, Windows names, canonical form | One `foundation::path` module: relative-path check, reserved names, `is_link`, confined open, canonicalize | 62 cited files in 32 areas: `core/foundation`, `domains/cad/brep-kernel`, `domains/audio/daw`, `host/desktop-studio` +28 | M | med |
| 35 | U129 | Lists of secret names to hide | Rust `scrub.rs` rules, with one Python copy checked against them | 5 cited files in 3 areas: `broadsword:crates/broadsword`, `broadsword:clients`, `broadsword:bench` | M | med |
| 36 | U15 | JSON parsing, field checks and string escaping | `foundation::json` and `json_form` | 64 cited files in 26 areas: `core/foundation`, `platform/model-import`, `domains/render/path-tracer`, `asset_gen` +22 | M | low |
| 37 | U64 | Control-system tools in `block-sim` | `lti.rs`, `routh_hurwitz.rs` and `pid_controller.rs` | 8 cited files in 1 area: `domains/sim/block-sim` | M | low |
| 38 | U08 | SDL3, bridge and SDK discovery outside `NativeLib` | `foundation::native` with a new `NativeLib::Sdl3` | 17 cited files in 12 areas: `platform/audio-device`, `native`, `core/foundation`, `platform/window-input` +8 | M | med |
| 39 | U27 | Thread pools and background jobs | `core/threads` for computation; one host job model | 60 cited files in 24 areas: `domains/cad/cam`, `domains/game/project-screen`, `domains/physics/fluids`, `path-tracer` +20 | M | med |
| 40 | U33 | Starting and stopping child programs | `code-editor/src/supervisor.rs`, moved to a lower layer | 5 cited files in 3 areas: `core/agent-api`, `domains/dev/code-editor`, `domains/dev/debugger-profiler` | M | med |
| 41 | U37 | MCP servers | `core/agent-api/src/mcp_server.rs` | 12 cited files in 7 areas: `core/agent-api`, `host/studio`, `host/agent-model`, `host/desktop-studio` +3 | M | med |
| 42 | U41 | Tone mapping | `platform/color`: ACES through OCIO and one Khronos Neutral | 6 cited files in 3 areas: `domains/render/render`, `domains/render/path-tracer`, `platform/color` | M | med |
| 43 | U46 | glTF reading and writing | `core/scene/src/gltf.rs` plus one GLB writer | 16 cited files in 9 areas: `core/scene`, `platform/model-import`, `domains/render/render`, `domains/render/path-tracer` +5 | M | med |
| 44 | U49 | Two copies of the visibility-buffer renderer | `platform/gpu/src/visbuffer.rs` | 10 cited files in 2 areas: `domains/render/adaptive-render`, `platform/gpu` | M | med |
| 45 | U69 | 2D polygon and segment geometry | A shared lower-layer module based on the scale-safe `gis-core` code | 9 cited files in 6 areas: `domains/geo/gis-core`, `domains/cad/constraint-sketch`, `domains/cad/brep-kernel`, `domains/cad/assemblies-drawings` +2 | M | med |
| 46 | U70 | Two 2D sketch models in `parametric-cad` | `ConstrainedSketchSpec` with `constraint-sketch` | 2 cited files in 1 area: `domains/cad/parametric-cad` | M | med |
| 47 | U77 | Latitude and longitude types | One `LatLon` and one rule for the 180-degree line | 4 cited files in 1 area: `domains/geo/gis-core` | M | med |
| 48 | U78 | UTM zones, map bounds and raster sampling | `utm_zone::zone_for`, one bounds type and one sampler | 5 cited files in 1 area: `domains/geo/gis-core` | M | med |
| 49 | U85 | Loudness meters | One meter in `platform/mediaio` | 5 cited files in 5 areas: `domains/audio/daw`, `domains/media/nle`, `domains/audio/audio-dsp`, `audio-dsp` +1 | M | med |
| 50 | U89 | Sound output and the two audio editors | `audio-device` (SDL3) on both systems; `daw_workspace` as the editor | 21 cited files in 11 areas: `core/live-link`, `domains/game/game-runtime`, `host/desktop-studio`, `daw_workspace` +7 | M | med |
| 51 | U114 | Rename across files | `workspace_edit` commit with `rust_workspace` rename | 6 cited files in 3 areas: `domains/dev/semantic-index`, `domains/dev/code-editor`, `rust_workspace` | M | med |
| 52 | U122 | Choosing which tests to run | `broadsword:crates/broadsword/src/affected.rs` | 4 cited files in 2 areas: `broadsword:crates/broadsword`, `broadsword:scripts` | M | med |
| 53 | U123 | Reading test logs | `failure_summary.py` and the UI's `test_log` | 8 cited files in 6 areas: `broadsword:crates/broadsword`, `broadsword:crates/broadsword-ui`, `broadsword:scripts`, `broadsword:clients` +2 | M | med |
| 54 | U125 | Licence rules | One shared policy module | 4 cited files in 1 area: `broadsword:scripts` | M | high |
| 55 | U09 | Twelve hand-written `Cargo.toml` dependency tests | One workspace-level check | 4 cited files in 4 areas: `domains/image/brush-engine`, `domains/audio/audio-dsp`, `domains/dev/code-editor`, `tests` | S | low |
| 56 | U25 | Morton codes and Halton sequences | One low-discrepancy module and one Morton helper | 6 cited files in 3 areas: `domains/render/render`, `core/adaptive-geom`, `domains/render/path-tracer` | S | low |
| 57 | U35 | Command-line parsing and the `iwN` script helpers | A small `foundation::cli`; one `iw_script_common` module | 19 cited files in 15 areas: `host/desktop-studio`, `broadsword:crates/broadsword`, `host/agent-model`, `domains/game/crash-race` +11 | S | low |
| 58 | U72 | Regenerated drawing wrappers | `RegeneratedBrepDrawing` | 1 cited files in 1 area: `domains/cad/assemblies-drawings` | S | low |
| 59 | U95 | Fuzzy search | `editor-shell/src/fuzzy.rs` with several-word search added | 2 cited files in 2 areas: `platform/editor-shell`, `platform/ui` | S | low |
| 60 | U101 | Duplicate Inter font files | One copy in `platform/text` | 4 cited files in 3 areas: `platform/game-ui`, `platform/ui`, `platform/text` | S | low |
| 61 | U113 | Line and column lookup | `LineIndex` for fixed text; `TextBuffer` for edited text | 4 cited files in 2 areas: `domains/dev/code-editor`, `domains/dev/semantic-index` | S | low |
| 62 | U116 | Automatic threshold (Otsu) | `otsu_threshold.rs` | 2 cited files in 1 area: `domains/image/raster` | S | low |
| 63 | U130 | Finding the main checkout, and small Python helpers | One small shared module | 21 cited files in 6 areas: `broadsword:crates/broadsword`, `broadsword:scripts`, `broadsword:clients`, `scripts` +2 | S | low |
| 64 | U05 | Copied CI setup steps, test lists and the clippy ratchet | Local composite actions, one test-list file, clippy ratchet moved to `scripts/` and run on Linux too | 5 cited files in 4 areas: `.github`, `domains/render/render`, `broadsword:.github`, `scripts` | M | low |
| 65 | U29 | Logging, tracing and time formatting | `core/profiler` for timing; choose one log sink; one UTC formatter | 46 cited files in 17 areas: `core/profiler`, `core/foundation`, `broadsword:crates/broadsword`, `platform/gpu` +13 | M | low |
| 66 | U31 | Test temp folders and shared test helpers | One test-support `ScratchDir` that honours `FORGE_SCRATCH_DIR` | 96 cited files in 45 areas: `core/foundation`, `domains/geo/gis-core`, `decal-screen`, `domains/physics/crash-sim-io` +41 | M | low |
| 67 | U36 | Racing command-line programs | Shared `crash_race_host` runner | 5 cited files in 1 area: `host/desktop-studio` | M | low |
| 68 | U40 | White balance and 3D colour tables | `platform/color` | 5 cited files in 3 areas: `platform/color`, `domains/media/compositor`, `compositor` | M | low |
| 69 | U62 | FFT use and the reference versions | `core/numerics/src/fft.rs` | 6 cited files in 2 areas: `core/numerics`, `platform/game-audio` | M | low |
| 70 | U04 | C++ bridge builders and compiler discovery | One shared Python helper plus a thin spec per bridge; `cc` crate in `build.rs` | 7 cited files in 7 areas: `domains/cad/brep-kernel`, `platform/color`, `platform/clip-pack`, `core/scene` +3 | M | med |
| 71 | U23 | Cross-platform repeatable sin, exp and log | One written policy: `libm` where results must match across systems | 17 cited files in 9 areas: `platform/bodies`, `domains/physics/crash-sim-core`, `platform/game-physics`, `platform/navigation` +5 | M | med |
| 72 | U54 | Volume and inertia of solids | `platform/destruction-kit/src/mass_props.rs`, moved lower | 12 cited files in 7 areas: `platform/bodies`, `domains/cad/brep-kernel`, `platform/destruction-kit`, `domains/cad/assemblies-drawings` +3 | M | med |
| 73 | U60 | Small matrix solvers (QR and 3x3 eigen) | `core/numerics`, with pivoted QR added | 13 cited files in 9 areas: `domains/cad/constraint-sketch`, `core/numerics`, `domains/physics/rigid-body`, `platform/destruction-kit` +5 | M | med |
| 74 | U63 | ODE solvers, complex numbers and polynomials | `block-sim/src/rk45.rs` moved to `core/numerics`; one `Complex` and one `Poly` | 12 cited files in 4 areas: `domains/sim/block-sim`, `core/numerics`, `matrix-lang`, `domains/sim/matrix-lang` | M | med |
| 75 | U65 | Stress formulas in `fem` | The engine in `principal_stress.rs` | 4 cited files in 1 area: `domains/sim/fem` | M | med |
| 76 | U66 | Two-dimensional flow solvers | `cfd/src/turbulent.rs` and `ghia.rs` | 4 cited files in 1 area: `domains/sim/cfd` | M | med |
| 77 | U71 | CAD sessions: built-in and OCCT | Keep both engines; share the session code | 7 cited files in 3 areas: `domains/cad/parametric-cad`, `domains/cad/brep-kernel`, `native` | M | med |
| 78 | U86 | Sample conversion and decibels | `audio-device` `sample_convert` and `level_meter` | 14 cited files in 4 areas: `platform/audio-device`, `host/desktop-studio`, `platform/mediaio`, `platform/game-audio` | M | med |
| 79 | U88 | Audio resampling | The Rust resampler in `game-audio` | 4 cited files in 3 areas: `platform/game-audio`, `platform/mediaio`, `platform/audio-device` | M | med |
| 80 | U96 | Viewport camera and move handles | `platform/viewport-tools` | 2 cited files in 2 areas: `platform/viewport-tools`, `platform/editor-shell` | M | med |
| 81 | U107 | Lap timers and ghost cars | `track::LapTimer` and `ghost_delta::GhostLap` | 4 cited files in 1 area: `domains/game/crash-race` | M | med |
| 82 | U108 | Level file formats | `BSLEVEL 2` | 4 cited files in 2 areas: `core/live-link`, `core/agent-api` | M | med |
| 83 | U111 | Syntax-tree wrappers | One shared wrapper in `domains/dev` | 4 cited files in 2 areas: `domains/dev/code-editor`, `domains/dev/semantic-index` | M | med |
| 84 | U120 | Per-worktree build folders | One naming and ownership rule in Rust and Python | 3 cited files in 3 areas: `broadsword:crates/broadsword`, `broadsword:scripts`, `broadsword:crates/broadsword-ui` | M | med |
| 85 | U121 | Layer-rule checker | `broadsword:crates/broadsword/src/deprule.rs`, with path-based layers | 2 cited files in 2 areas: `broadsword:crates/broadsword`, `broadsword:scripts` | M | med |
| 86 | U124 | Agent transcript reading | `scripts/chores/_transcript.py` | 8 cited files in 2 areas: `broadsword:scripts`, `broadsword:bench` | M | med |
| 87 | U134 | Python safe file writing | One `fs_safety` helper | 21 cited files in 5 areas: `broadsword:crates/broadsword`, `broadsword:scripts`, `broadsword:clients`, `scripts` +1 | M | med |
| 96 | U43 | Heat-map colours and plot drawing | `bridge_support::PlotCanvas` and one colour-map module | 15 cited files in 1 area: `host/desktop-studio` | M | low |
| 97 | U45 | Image buffers, picture comparison and GPU readback | `mediaio::visual_eval` for comparison; `gpu` `FrameReadback` for readback | 22 cited files in 10 areas: `platform/text`, `platform/gpu`, `domains/render/render`, `platform/vector2d` +6 | M | low |
| 98 | U50 | Mesh simplification and meshlet helpers | `core/adaptive-geom`, taking the more exact `adaptive-render` maths | 6 cited files in 2 areas: `core/adaptive-geom`, `domains/render/adaptive-render` | M | low |
| 99 | U53 | Spatial hashing | `foundation::spatial_hash` | 8 cited files in 6 areas: `core/foundation`, `domains/physics/crash-sim-core`, `domains/physics/soft-body`, `domains/physics/rigid-body` +2 | M | low |
| 100 | U42 | Blend modes, blur, mipmaps and morphology | Shared blend maths in `platform/color`; one Gaussian kernel in `compositor` | 12 cited files in 8 areas: `platform/picture-blocks`, `domains/media/compositor`, `domains/image/raster`, `platform/gpu` +4 | M | med |
| 101 | U98 | Studio settings files | `host/studio/src/settings.rs` | 2 cited files in 2 areas: `host/studio`, `host/desktop-studio` | M | med |
| 102 | U100 | Two paint canvases | `ImageDocument` | 2 cited files in 1 area: `host/desktop-studio` | M | med |
| 103 | U104 | Multiplayer protocols | `world/net`; keep crash-race lockstep | 17 cited files in 4 areas: `domains/game/game-runtime`, `world`, `domains/game/crash-race`, `net` | M | med |
| 104 | U105 | Background file loading in editors | `studio_ui::loading::Library` | 3 cited files in 3 areas: `platform/ui`, `domains/game/sound-screen`, `domains/game/game-editor` | M | med |
| 105 | U126 | Disk clean-up rules | `cleanup.rs` for running; one Python rule list | 4 cited files in 2 areas: `broadsword:crates/broadsword`, `broadsword:scripts` | M | med |
| 106 | U19 | SHA-256 streaming and the second implementation | `foundation::sha256::sha256_reader` inside Forge | 8 cited files in 3 areas: `core/foundation`, `host/desktop-studio`, `broadsword:crates/broadsword` | S | low |
| 107 | U68 | Line plots in `matrix-lang` | `matrix-lang/src/plot.rs` | 2 cited files in 1 area: `domains/sim/matrix-lang` | S | low |
| 124 | U32 | Benchmark timing helpers | An extended `foundation::bench` | 36 cited files in 17 areas: `core/foundation`, `platform/audio-device`, `crash-sim-core`, `platform/game-audio` +13 | M | low |

### Larger unifications (24)

| Rank | ID | Item | Standardise on | Scope | Effort | Risk |
|---:|---|---|---|---|---|---|
| 88 | U12 | Multi-file publish with rollback in the bridges | `bridge_support::publish_staged_dir_with_commit`, plus file-identity checks | 47 cited files in 2 areas: `host/desktop-studio`, `host/agent-model` | L | high |
| 89 | U93 | Two Studio programs and their window furniture | `host/studio` with `platform/ui` as the target | 24 cited files in 6 areas: `platform/editor-shell`, `host/studio`, `core/agent-api`, `platform/ui` +2 | L | high |
| 90 | U102 | Two game engines and level editors | `world::Game` with `LevelEditor` and `Session` | 34 cited files in 5 areas: `domains/game/game-runtime`, `domains/game/game-editor`, `habit`, `world` +1 | L | high |
| 91 | U13 | Undoing asset-database changes after a failed publish | `asset_merge::merge_asset_db` or a real `AssetDb` transaction | 8 cited files in 2 areas: `asset_gen`, `host/desktop-studio` | L | med |
| 92 | U44 | PNG, JPEG and PPM reading and writing | `platform/mediaio` | 50 cited files in 28 areas: `platform/mediaio`, `domains/game/project-screen`, `tests`, `domains/image/texture-author` +24 | L | med |
| 93 | U91 | FFmpeg calls and video export | `media_delivery` runner and `mediaio` codec layer | 15 cited files in 2 areas: `platform/mediaio`, `host/desktop-studio` | L | high |
| 94 | U103 | Game package formats | `BSGAMEPKG 2` with `broadsword-game` | 6 cited files in 2 areas: `domains/game/game-runtime`, `domains/game/game-editor` | L | high |
| 95 | U119 | Build locks and file locks | `state/build.lock` through OS locks | 11 cited files in 6 areas: `broadsword:crates/broadsword`, `broadsword:scripts`, `core/asset-db`, `broadsword:native` +2 | L | high |
| 108 | U30 | Error style: typed errors or plain text | One typed error per crate; plain text only at the screen or command line | 73 cited files in 54 areas: `core/adaptive-geom`, `platform/timeline`, `platform/game-audio`, `domains/geo/gis-core` +50 | L | low |
| 109 | U03 | Linux SDK staging, receipts and source pins | `scripts/native_deps.py` with hardlinking and bridge building added; build scripts read pins from the manifest | 6 cited files in 4 areas: `scripts`, `native`, `broadsword:scripts`, `broadsword:native` | L | med |
| 110 | U21 | Vector, matrix and quaternion types | `foundation::{vec, mat, quat, transform, aabb}` | 65 cited files in 22 areas: `core/foundation`, `domains/game/crash-race`, `domains/game/game-runtime`, `play` +18 | L | med |
| 111 | U26 | Undo and redo stacks | `foundation::undo::History` as the shared bounded stack | 26 cited files in 15 areas: `core/foundation`, `domains/cad/parametric-cad`, `host/desktop-studio`, `core/mesh-kernel` +11 | L | med |
| 112 | U48 | Ray-tracing trees and CPU path tracers | `path-tracer` `Tree`; retire `bvh.rs`; specialised core trees stay | 6 cited files in 3 areas: `core/foundation`, `platform/gpu`, `core/mesh-kernel` | L | med |
| 113 | U55 | Convex hulls and cutting solids | One shared slicer and one f64 hull builder in a lower layer | 13 cited files in 6 areas: `platform/bodies`, `platform/destruction-kit`, `domains/physics/destruction`, `game-physics` +2 | L | med |
| 114 | U61 | Sparse matrices and FEM assembly | `core/numerics/src/{sparse,dense}.rs` | 19 cited files in 11 areas: `core/numerics`, `domains/sim/fem`, `domains/physics/crash-sim-core`, `solid_modal` +7 | L | med |
| 115 | U79 | Animation curves, easing and fades | `animation-core` for easing and springs; one arc-length table; shared fade maths in a platform crate | 22 cited files in 11 areas: `platform/animation-core`, `platform/vfx`, `domains/audio/audio-dsp`, `domains/audio/daw` +7 | L | med |
| 116 | U83 | Skeletons, skinning and limb solving | `platform/animation-core` | 7 cited files in 2 areas: `domains/model/rigging-tools`, `platform/animation-core` | L | med |
| 117 | U92 | Video editor preview caches | `nle/src/cache.rs`, extended to HDR | 3 cited files in 1 area: `domains/media/nle` | L | med |
| 118 | U118 | Mesh subdivision and smoothing | `core/mesh-kernel` and `sculpt` | 13 cited files in 6 areas: `domains/model/procedural-geometry`, `domains/model/sculpting`, `domains/image/texture-author`, `core/mesh-kernel` +2 | L | med |
| 119 | U56 | Rigid-body engines and adapters | `platform/bodies`; `BuiltinPgs` as test oracle only | 3 cited files in 2 areas: `domains/physics/rigid-body`, `domains/physics/crash-sim` | L | high |
| 120 | U94 | Window and input handling | `platform/window-input` | 8 cited files in 3 areas: `platform/window-input`, `platform/editor-shell`, `platform/gpu` | L | high |
| 121 | U16 | Serialization formats and project containers | `json_form` for readable files, `foundation::serial` for versioned binary | 59 cited files in 30 areas: `core/foundation`, `platform/materials`, `platform/destruction-kit`, `domains/audio/daw` +26 | L | med |
| 122 | U99 | File pickers | System dialog (`rfd`); keep `PathRequest` for scripts | 3 cited files in 2 areas: `host/studio`, `host/desktop-studio` | L | med |
| 123 | U82 | Node-graph engines | `platform/nodegraph` for editors; share cycle checks only | 14 cited files in 4 areas: `platform/nodegraph`, `platform/materials`, `domains/media/compositor`, `platform/animation-core` | L | high |

### Suggested order

1. U01, U132, the label fix in U02, and U129. These concern licences and safety.
2. The shared helpers U10, U11, U14, U17 and U18. Most later work uses them.
3. The remaining quick wins, grouped by crate so each crate is opened once.
4. U12 and U13, after the shared helpers exist.
5. U93 and U102 as planned projects with Lazlo's agreement. U94, U98, U100, U103 and U96 should follow them, not run ahead.

## 6. Keep both, on purpose

### Whole items (11)

| ID | Item | Reason |
|---|---|---|
| U28 | Lock-free rings and SIMD styles | Different jobs; no shared code would be simpler. |
| U47 | USD backends and exporters | The plan needs the older paths until parity is shown. |
| U52 | Surface shading formulas | CPU and GPU versions check each other. |
| U57 | Cloth and hair solver against NeDO | NeDO is an experiment under plan row A01. |
| U75 | Two Gerber readers | Independent reader that catches exporter mistakes. |
| U80 | Timeline and sequence engines | Exact media editing and game cutscenes have different needs. |
| U90 | Compressed-audio decoders | Symphonia is the comparison for the in-house decoders. |
| U106 | Two code editors | The layer rules prevent a direct merge. |
| U109 | Command and capability lists | Running commands and describing permissions are separate jobs. |
| U110 | Two built copies of Luau | The plan keeps both; add a version check. |
| U117 | Tiled canvases | Fixed 8-bit brush canvas and endless HDR canvas. |

### Parts of items that should also stay

| ID | What stays |
|---|---|
| U71 | The built-in and OCCT engines, until N05. |
| U78 | Built-in map code and PROJ/GDAL (N06). |
| U50 | `meshopt` and the in-house simplifier, until R21. |
| U62 | Simple reference FFT and matrix versions used in comparison tests (R13, R37). |
| U51 | OIDN and the in-house network, until N09. |
| U88 | FFmpeg's resampler, until quality is compared (N01). |
| U56 | The older solver as a test reference, until R30. |
| U20 | PCG-3D in `vfx`, which matches the GPU. |
| U18 | Ogg CRC and the lockstep hash rule. |
| U14 | Strict `crash-race` text formats. |
| U104 | The crash-race lockstep protocol. |
| U82 | The real-time audio graph and the animation state machine. |
| U53 | The fluid solver's 2D grid. |
| U27 | Dedicated threads for audio and pipes. |
| U93 | Both Studio programs during the move; `game-ui` and `studio-ui` after it. |
| U113 | Fixed-text and live-edit line lookup. |
| U15 | `scene::json`, which keeps order and byte positions. Broadsword's own parser. |
| U37 | Broadsword's own MCP server, a separate repo. |
| U19 | Broadsword's own SHA-256, a separate repo. |

## 7. Overlap with the replacement plan

Source: `review/parity-roadmap/REPLACEMENT-PLAN.md` in the Broadsword repo. Waves are RW0 (legal and CI), RW1 (high-risk, LGPL and MPL work), RW2 (core engine, media and UI) and RW3 (long tail).

51 of 135 items touch the plan.

| ID | Item | Plan rows or waves |
|---|---|---|
| U01 | GPL FFmpeg and Kitchen_set in nightly CI | RW0; Chocolatey FFmpeg row (P0); N07 (P0) |
| U02 | Native manifest and `native_deps.py` drift between the two repos | RW0; N07, N10, B01 |
| U03 | Linux SDK staging, receipts and source pins | RW0 (SDKs) |
| U04 | C++ bridge builders and compiler discovery | N04, N05, N08, R06 |
| U05 | Copied CI setup steps, test lists and the clippy ratchet | RW0 (CI) |
| U06 | Native test-suite inventory and minimum counts | RW0; B01 |
| U07 | Cargo version pins, `rust-version` and lint settings | supports R27, R43, R59 |
| U08 | SDL3, bridge and SDK discovery outside `NativeLib` | N10, N04, N05, N08, RW0 |
| U15 | JSON parsing, field checks and string escaping | R42, R43 |
| U16 | Serialization formats and project containers | R20, R35, R42, R43 |
| U21 | Vector, matrix and quaternion types | V04, R18 |
| U23 | Cross-platform repeatable sin, exp and log | R18 |
| U24 | Half-float conversion | A01, N09 |
| U27 | Thread pools and background jobs | R23, R28, R31 |
| U29 | Logging, tracing and time formatting | R19, R46 |
| U31 | Test temp folders and shared test helpers | R27 |
| U39 | sRGB and brightness conversion | RW2, N04 |
| U40 | White balance and 3D colour tables | N04 |
| U41 | Tone mapping | N04 |
| U42 | Blend modes, blur, mipmaps and morphology | R03, R08 |
| U44 | PNG, JPEG and PPM reading and writing | R12, R15, R16, R27, R60 |
| U45 | Image buffers, picture comparison and GPU readback | R28, R58, N09 |
| U46 | glTF reading and writing | R14, R15, R43 |
| U47 | USD backends and exporters | R24, R25, N07, N08 |
| U48 | Ray-tracing trees and CPU path tracers | B01, R26 |
| U50 | Mesh simplification and meshlet helpers | R21 |
| U51 | Image denoisers | N09 |
| U56 | Rigid-body engines and adapters | R30 |
| U57 | Cloth and hair solver against NeDO | A01 |
| U60 | Small matrix solvers (QR and 3x3 eigen) | R13 |
| U61 | Sparse matrices and FEM assembly | R13 |
| U62 | FFT use and the reference versions | R13, R37 |
| U69 | 2D polygon and segment geometry | RW2 (Z2) |
| U71 | CAD sessions: built-in and OCCT | N05 |
| U78 | UTM zones, map bounds and raster sampling | N06 |
| U79 | Animation curves, easing and fades | R42 |
| U82 | Node-graph engines | R57 |
| U88 | Audio resampling | N01 |
| U89 | Sound output and the two audio editors | N10, R44 |
| U90 | Compressed-audio decoders | R44, R39, N01 |
| U91 | FFmpeg calls and video export | N01 |
| U93 | Two Studio programs and their window furniture | R09, R10, R11, R42, R43 |
| U94 | Window and input handling | N10, R59 |
| U97 | Language detection for fonts | A06 |
| U99 | File pickers | R33 |
| U101 | Duplicate Inter font files | A03, R45 |
| U102 | Two game engines and level editors | RW1 (physics) |
| U103 | Game package formats | RW0/RW3 (packaging) |
| U106 | Two code editors | R32, R47-R50 |
| U110 | Two built copies of Luau | V01, V02 |
| U111 | Syntax-tree wrappers | R47-R50 |

Three items finish or unblock a plan row directly: U01 completes the Chocolatey FFmpeg removal, U46 removes the last user of the `gltf` crate (R14), and U44 reduces the direct users of `image` and `png` (R15, R27).

## 8. Comments

- **C1**: wording that makes a shortcut seem normal.
- **C2**: an ignored or skipped test with no issue link.
- **C3**: a comment that is out of date or misleading.

### Counts

Every finding in this table is in our own code. Findings that s13 or s11 repeated are counted once, under the slice that owns the file.

| Slice | Area | Raw C1/C2/C3 | C1 | C2 | C3 | Distinct total |
|---|---|---|---:|---:|---:|---:|
| s01 | core | 2/8/15 | 2 | 8 | 15 | 25 |
| s02 | platform: render and UI | 3/13/15 | 3 | 13 | 15 | 31 |
| s03 | platform: runtime | 15/2/39 | 15 | 2 | 39 | 56 |
| s04 | CAD, EDA, geo | 0/0/12 | 0 | 0 | 12 | 12 |
| s05 | game | 0/1/18 | 0 | 1 | 18 | 19 |
| s06 | physics | 4/1/17 | 4 | 1 | 17 | 22 |
| s07 | render and sim | 2/5/10 | 2 | 5 | 10 | 17 |
| s08 | content and dev tools | 2/6/15 | 2 | 6 | 15 | 23 |
| s09 | host shell | 1/7/10 | 1 | 7 | 10 | 18 |
| s10 | host bridges | 3/2/5 | 3 | 2 | 4 | 9 |
| s11 | Forge build and CI | 4/5/11 | 3 | 2 | 10 | 15 |
| s12 | Broadsword root repo | 4/10/8 | 4 | 10 | 7 | 21 |
| s13 | cross-cutting | 7/16/8 | 0 | 0 | 4 | 4 |
| **Total** | | **47/76/183 (306)** | **39** | **57** | **176** | **272** |

34 raw entries were removed: 4 misread findings, 2 comments counted in two categories, and 28 repeats between slices.

**Markers, own code and vendored code**

| | Count |
|---|---:|
| Real TODO, FIXME, HACK or XXX notes in our own code | 0 |
| Lines with such markers in vendored code | 369 (Luau 268, ACL 77, RTM 24) |
| `#[ignore]` tests in Forge's own code | 14 |
| Of those, with an issue link | 0 |
| Forge Rust comment lines matching the proposed word list | 79 |
| Same search in Broadsword (Rust, then scripts) | 7 and 4 |

The last two rows are raw text matches, so they include harmless uses. Vendored markers belong to the original authors and should be left alone.

The main pattern in C3 is history left behind: crates still described as skeletons or dependency-free, old `groups/...` paths, missing planning documents such as `CODEC-design.md`, and the old project name.

### Worst examples

All were checked in the code.

| # | Type | Where | Comment | Problem |
|---:|---|---|---|---|
| 1 | C3 | `.github/workflows/nightly-full-suite.yml:42` | "FFmpeg comes only from the pinned LGPL package in native/manifest.toml, never from a package manager." | Two later jobs install it from Chocolatey. |
| 2 | C3 | `.github/workflows/nightly-full-suite.yml:102-103` | "It must never be cached or uploaded." | The same job uploads the folder that holds it. |
| 3 | C3 | `broadsword:clients/openai_mcp.py:287` | "Same secret names as crates/broadsword/src/scrub.rs." | The lists differ, so secrets can be missed. |
| 4 | C3 | `broadsword:bench/reviewer/run_openai.py:69` | "Identical to run.py's prompt." | It lacks the protective markers. |
| 5 | C2 | `host/desktop-studio/tests/game/derby.rs:80` | "15 s round; CI runs it in release" | No workflow in either repo runs ignored tests, so it never runs in CI. |
| 6 | C2 | `domains/render/path-tracer/tests/cleaning.rs:236` | "without a graphics card: {e}" | Any GPU error is treated as a missing card, and the test passes. |
| 7 | C2 | `platform/gpu/tests/compute_rt.rs:1171` | "(no comment; bare early return)" | The test passes without a message when the hardware is missing. |
| 8 | C2 | `core/asset-db/tests/catalog.rs:847` | "Only root may write there anyway." | If the move wrongly succeeds, the rollback test passes unchecked. |
| 9 | C1 | `domains/sim/multiphysics/src/solver.rs:280` | "Wait: m_th = E1 A1 (a1 dT - eps0) d1 > 0 -> check sign consistently in test!" | An open question about a sign, left in solver code. |
| 10 | C1 | `platform/mediaio/src/h264.rs:15` | "Temporary compatibility re-exports & forwarding shims over `mediaio::ffmpeg_cli`" | No link or end condition, and still called. |
| 11 | C1 | `host/desktop-studio/src/daw_workspace/transport.rs:406` | "Live `DeviceSink` transport stub for non-Linux targets (keeps Windows cross-builds clean)." | Presents a missing Windows feature as a tidy choice. |
| 12 | C3 | `host/desktop-studio/src/verb_registry.rs:8` | "`lib.rs` declares this module but does not call it yet; remove once it does." | The module is used; the note and its warning override should go. |
| 13 | C3 | `domains/cad/cam/docs/CONTRACT.md:4` | "empty `[dependencies]` and `[dev-dependencies]`" | False, and it encourages agents to copy helpers instead of sharing them. |
| 14 | C3 | `domains/cad/constraint-sketch/README.md:18-20` | "This skeleton provides only `geom::Point` and documented module stubs" | The solver and file format exist. |
| 15 | C3 | `domains/physics/crash-sim-io/src/replay.rs:162` | "`libx264` MP4 of RGB frames." | The code uses libopenh264. Naming a GPL encoder here is a bad hint. |

### Look suspicious, but keep

| Where | Comment | Why it stays |
|---|---|---|
| `platform/gpu/src/lib.rs:52-54` | "Mute only that ID so all real Vulkan validation checks remain active." | Names one known false alarm and limits the exception. |
| `platform/gpu/src/lib.rs:345-347` | "Keep validation enabled on hardware adapters, Vulkan, and DX12 WARP FXC unless overridden." | Explains a driver crash and the narrow exception. |
| `core/profiler/src/on.rs:83` | "An answer within this time is good enough." | States a real measurement limit. |
| `platform/game-script/src/debug.rs:43` | "It does nothing for now." | Describes a switched-off breakpoint, not unfinished work. |
| `platform/ui/src/document.rs:86` | "A number for now, for [`Contents::back_to`]." | "Now" means this moment in the document. |
| `platform/script-check/build.rs:21-24` | "Nobody steps through Luau, and it would be 440 MB." | Gives the reason for a build setting. |
| `broadsword:crates/broadsword/src/lock.rs:32` | "Unlock explicitly: closing only drops this handle" | Explains a subtle safety rule. |
| `domains/physics/fluids/src/flip.rs:645` | "Transfer disabled negative control" | The switched-off case is the experiment. |
| `.github/workflows/nightly-full-suite.yml:70` | "v2: older caches hold Pixar's Kitchen_set, which must not be cached." | Stops someone from restoring a bad cache. |
| `host/desktop-studio/tests/project/outside_repo_import_e2e.rs:504` | "run by the journeys in this file, in their own folder" | Not a skipped test; other tests start it. |

### Proposed comment policy

This is a proposal. Under `AGENTS.md`, new rules need Lazlo's approval first.

| Action | Applies to |
|---|---|
| **Delete** | Thinking aloud ("Wait:", "Actually"), notes about finished work, and references to files or planning documents that no longer exist. |
| **Rewrite** | Claims that no longer match the code. State what is true now. If the comment was right and the code is wrong, fix the code. |
| **Link or remove** | TODO, FIXME, HACK, "temporary", "for now" and every skipped test. Give an issue link and the condition for removal. |
| **Keep** | Intent, invariants, safety reasons, units, sources, and the reason for an unusual choice. |

Three further rules would help:

- Put timing measurements in `examples/` or `benches/`, not in ignored tests. This settles most of the 14 cases.
- A test that cannot run should say so in a way CI can count. It should not return early and pass.
- Do not write "same as X" in a comment. Share the code, or test that the two match.

### Proposed CI rule (sketch only, not implemented)

**What it matches**

| Kind | Pattern | Where |
|---|---|---|
| Markers | `\b(TODO\|FIXME\|HACK\|XXX)\b` | Comments only |
| Phrases | `\b(temporary\|temporarily\|for now\|quick fix\|workaround)\b`, any case | Comments only |
| Rust ignores | `#[ignore]` and `#[ignore = "..."]` | Test code |
| Silent skips | Early `return` after printing SKIP, "skipping", "without a" or "NOT CHECKED", and an early `return` guarded by a capability check | Test code |
| Python skips | `skipTest(`, `@unittest.skip*`, `SkipTest(` | Test files |
| CI skips | `--skip` in a workflow command | `.github/workflows` |

**What satisfies it.** A `#123` reference or a GitHub issue or pull request link on the same line or the line directly next to it. A reviewed exception reads `lint-ok: <reason>`, for harmless uses such as "nothing for now" in the breakpoint example.

**What it ignores.** `platform/clip-pack/vendor/**`, `platform/script-check/vendor/**`, generated files, test fixtures, and the marker-detection code in the dev tools. It must read Rust tokens rather than raw lines: `broadsword:crates/broadsword/tests/flake_rerun.rs:79` has `#[ignore]` inside a string used as test data.

**Existing cases.** Record them in one checked-in file as path, kind and a hash of the comment text. Line numbers are left out so that moving code does not matter. CI fails on a new case and on a baseline entry that no longer exists, so the list can only shrink.

**Rollout.** One script, used by both repos, running on Linux. Report only at first, then block new cases. The capability-check pattern is the hardest to detect reliably and should stay report-only until its false alarms are known. The rule cannot find stale comments (C3); those need review when the code changes.

## 9. Details for each item

The raw findings and citations under each item come from the slice reports. Items marked "Checked" had at least one claim tested in section 2. Long lists are cut at 12 citations per finding; the slice report has the rest.

### Compliance, build and CI

#### U01 GPL FFmpeg and Kitchen_set in nightly CI

- **Standard:** Pinned LGPL FFmpeg from `native_deps.py` only; Kitchen_set fetched per job, never uploaded
- **Rating:** value 5, effort S, risk low, rank 1. Keep both: no. Plan: RW0; Chocolatey FFmpeg row (P0); N07 (P0).
- **Differences and reason:** The `build` job uses the pinned LGPL package, but the `test` and `doctest` jobs still run `choco install ffmpeg` (`nightly-full-suite.yml:219,323`), against the rule written at line 42. The `build` job also fetches Pixar's Kitchen_set (`:107`) and then uploads the whole `shared\native` folder as an artifact (`:192-199`), although the comment at `:102-103` says it must never be uploaded. The pinned package wins because the project rule is "never link GPL" and the plan already marks the Chocolatey row "remove". Note: only `build` fetches Kitchen_set, so once it is left out of the artifact, any later job that needs it must fetch it itself.
- **Checked:** V1, V2
- **Also mentioned in:** s13
- **Implementations:**
  - s11D04, CI FFmpeg provisioning mixes pinned LGPL SDK with GPL Chocolatey installs: `.github/workflows/ci.yml:32,71-81`, `.github/workflows/nightly-full-suite.yml:42,81-94,109-115`, `native/manifest.toml`, `.github/workflows/nightly-full-suite.yml:217-220`, `.github/workflows/nightly-full-suite.yml:321-324`

#### U02 Native manifest and `native_deps.py` drift between the two repos

- **Standard:** Forge's `native/manifest.toml` and `scripts/native_deps.py` as the source; one mirror check covering every shared file
- **Rating:** value 5, effort M, risk med, rank 32. Keep both: no. Plan: RW0; N07, N10, B01.
- **Differences and reason:** Broadsword's copy still labels Kitchen_set `TOST-1.0` and does not mark it optional, so `fetch all` there pulls it under the wrong licence. It also still lists Embree and has no SDL3. The two mirror checkers watch different files: `forge_pin_sync.py` omits `native_deps.py`. Forge's copy is newer and correct, but Broadsword holds most of the tests (2,020 lines against 114), so those should move with it.
- **Checked:** V3, V4, V5, V6
- **Implementations:**
  - s11D01, Native manifest & `native_deps.py` drifted between Forge and Broadsword: `native/manifest.toml:1-616`, `scripts/native_deps.py:1-2869`, `scripts/test_native_deps.py:1-114`, `broadsword:native/manifest.toml:1-651`, `broadsword:scripts/native_deps.py:1-2843`, `broadsword:scripts/test_native_deps.py:1-2020`
  - s12D07, Native SDK receipt verification & `native/manifest.toml` parsing (plus drifted Forge mirrors): `broadsword:scripts/native_deps.py:1-2843`, `scripts/native_deps.py`, `broadsword:native/manifest.toml`, `native/manifest.toml`, `broadsword:native/build/sdk_identity.py:15-165`, `broadsword:scripts/bootstrap.py:100-198`, `broadsword:scripts/linux_notices.py:106-245`, `broadsword:scripts/linux_smoke.py:153-200`, `broadsword:crates/broadsword-ui/src/sdk.rs:29-70, 171-220`, `broadsword:crates/broadsword/src/config.rs:146-175`
  - s12D15, Forge CI pin reading & root-to-Forge mirror verification: `broadsword:scripts/forge_pin_sync.py:51, 102-151`, `broadsword:scripts/chores/merge.py:61-106`
  - s13D19, Native SDK manifests, staging scripts, C++ bridge builders & runtime locators: `native/manifest.toml`, `scripts/native_deps.py`, `scripts/test_native_deps.py`, `scripts/native_deps.py:82`, `native/manifest.toml:17`, `broadsword:native/manifest.toml`, `broadsword:scripts/native_deps.py`, `broadsword:scripts/test_native_deps.py`, `broadsword:native/manifest.toml:600`, `broadsword:native/manifest.toml:459`, `broadsword:native/manifest.toml:17`, `broadsword:scripts/stage_linux_native.py:1-802`, and 9 more

#### U03 Linux SDK staging, receipts and source pins

- **Standard:** `scripts/native_deps.py` with hardlinking and bridge building added; build scripts read pins from the manifest
- **Rating:** value 3, effort L, risk med, rank 109. Keep both: no. Plan: RW0 (SDKs).
- **Differences and reason:** Two stagers write two receipt formats and a third verifier accepts both. Source URLs, hashes and licence lists are typed again in `native/build/*.sh`. `native_deps.py` has the stricter checks; the Broadsword stager saves disk with hardlinks and can build bridges, so those features should be ported before it is retired.
- **Also mentioned in:** s12
- **Implementations:**
  - s11D02, Linux native SDK staging & receipt verification pipelines: `scripts/native_deps.py:1810-1980,2277-2398,2553-2590`, `broadsword:scripts/stage_linux_native.py:165-747`, `broadsword:scripts/bootstrap.py:106-226`
  - s11D13, Linux SDK source URLs, SHA-256 pins, and license lists duplicated between `native/manifest.toml` and `native/build/*.sh`: `native/manifest.toml:40-599`, `broadsword:native/build/build-ffmpeg-lgpl.sh`, `broadsword:native/build/sdk_identity.py:72-95`

#### U04 C++ bridge builders and compiler discovery

- **Standard:** One shared Python helper plus a thin spec per bridge; `cc` crate in `build.rs`
- **Rating:** value 3, effort M, risk med, rank 70. Keep both: no. Plan: N04, N05, N08, R06.
- **Differences and reason:** Three `build_bridge.py` scripts copy config lookup, TOML parsing and Visual Studio discovery, and already disagree on SDK fallback and malformed lines. The OpenUSD one also has its own conda downloader. One helper gives one set of rules; `tomllib` replaces the parsers.
- **Also mentioned in:** s13
- **Implementations:**
  - s04D20, Native C++ bridge build scripts (`build_bridge.py`): `domains/cad/brep-kernel/native/build_bridge.py:42-155`, `core/scene/native/build_bridge.py:100-180`, `platform/color/native/build_bridge.py:17-95`
  - s11D03, Copy-pasted C++ bridge builders (`build_bridge.py`) + embedded OpenUSD conda downloader: `platform/color/native/build_bridge.py:19-252`, `domains/cad/brep-kernel/native/build_bridge.py:48-433`, `core/scene/native/build_bridge.py:32-590`
  - s11D11, C/C++ compiler discovery (`cc`, two Python `vswhere` probes, two Rust PATH/`vswhere` probes): `platform/clip-pack/build.rs:6-16`, `platform/script-check/build.rs:17-49`, `domains/cad/brep-kernel/native/build_bridge.py:157-244,359`, `core/scene/native/build_bridge.py:380-405`, `domains/audio/audio-dsp/tests/plugin.rs:54-145`, `platform/mediaio/src/ffmpeg_native.rs:1330-1398`

#### U05 Copied CI setup steps, test lists and the clippy ratchet

- **Standard:** Local composite actions, one test-list file, clippy ratchet moved to `scripts/` and run on Linux too
- **Rating:** value 3, effort M, risk low, rank 64. Keep both: no. Plan: RW0 (CI).
- **Differences and reason:** Windows setup is pasted across several jobs, and that copying is how the FFmpeg and Kitchen_set problems in U01 survived. The clippy ratchet is Python embedded in YAML, cannot be run locally, and runs only on Windows, so Linux-only modules are not checked.
- **Checked:** V2
- **Implementations:**
  - s11D05, Duplicated CI setup blocks & hardcoded test lists across workflows/scripts: `.github/workflows/ci.yml:33-100`, `.github/workflows/nightly-full-suite.yml:43-147`, `.github/workflows/nightly-full-suite.yml:134-146`, `.github/workflows/ci.yml:112-127`, `.github/workflows/nightly-full-suite.yml:156`, `scripts/check_sharded_suites.py:121-125`
  - s11D12, Clippy enforcement split across inline YAML Python ratchet, `render/Cargo.toml` allows, and `-D warnings`: `.github/workflows/ci.yml:215-295`, `domains/render/render/Cargo.toml:21-35`, `broadsword:.github/workflows/ci.yml:21,82`
  - s13D20, CI workflow structure & duplicated provisioning: `.github/workflows/ci.yml`, `.github/workflows/nightly-full-suite.yml`, `broadsword:.github/workflows/ci.yml`

#### U06 Native test-suite inventory and minimum counts

- **Standard:** Forge `native/integration_suites.json` plus one floor table; delete the stale Embree floor
- **Rating:** value 3, effort S, risk low, rank 7. Keep both: no. Plan: RW0; B01.
- **Differences and reason:** Forge and Broadsword each keep a floor table. Broadsword's `verify_swarm.py` still demands the removed `embree_adversarial` suite. `check_sharded_suites.py` has no tests of its own. Keep a guard against weakening, but keep it in one place.
- **Checked:** V12, V70
- **Implementations:**
  - s11D06, Native integration suite inventory duplicated + two suite-verification engines: `native/integration_suites.json:1-12`, `scripts/check_native_suites.py:13-24`, `scripts/check_native_suites.py:106-150,179-196`, `scripts/check_sharded_suites.py:17-152`
  - s12D20, Native integration suite floor inventory (`_NATIVE_FLOORS` vs `MINIMUM`): `broadsword:scripts/verify_swarm.py:254-296`, `scripts/check_native_suites.py:12-46`

#### U07 Cargo version pins, `rust-version` and lint settings

- **Standard:** Root `[workspace.dependencies]`, one `rust-version = "1.95"`, inherited `[lints]`
- **Rating:** value 3, effort S, risk low, rank 8. Keep both: no. Plan: supports R27, R43, R59.
- **Differences and reason:** The root says Rust 1.89 while 15 crates say 1.95. `png` and others are pinned inline in members. Central pins stop silent version drift and make the replacement work easier to audit.
- **Checked:** V62
- **Implementations:**
  - s05D22, Split `rust-version` pinning across `domains/game/*/Cargo.toml`: `crash-race/Cargo.toml:5`, `game-editor/Cargo.toml:5`, `game-runtime/Cargo.toml:5`
  - s11D10, Workspace `Cargo.toml` dependency pinning, `rust-version`, and `[lints]` inheritance: `platform/mediaio/Cargo.toml:14`, `platform/clip-pack/Cargo.toml:8`, `platform/script-check/Cargo.toml:16`, `domains/game/game-editor/Cargo.toml:13`, `domains/game/level-screen/Cargo.toml:14`, `domains/render/path-tracer/Cargo.toml:30`, `platform/game-script/Cargo.toml:18`, `platform/model-import/Cargo.toml:12`, `platform/ui/Cargo.toml:19`, `host/studio/Cargo.toml:33`, `platform/game-script/Cargo.toml:20`, `platform/ui/Cargo.toml:6`, and 3 more

#### U08 SDL3, bridge and SDK discovery outside `NativeLib`

- **Standard:** `foundation::native` with a new `NativeLib::Sdl3`
- **Rating:** value 4, effort M, risk med, rank 38. Keep both: no. Plan: N10, N04, N05, N08, RW0.
- **Differences and reason:** `foundation::native` already handles root lookup and confinement for other libraries, but SDL3, the OCIO bridge, the OIDN probe and ffprobe each have private lookups. They treat relative paths and environment variables differently, so a relocated install can lose one library and not another.
- **Checked:** V59, V60, V61
- **Also mentioned in:** s13
- **Implementations:**
  - s03D09, Confined SDL3 shared-library discovery (`audio-device` Windows loader vs `window-input` Linux loader vs `foundation::native`): `platform/audio-device/src/backend/sdl/loader.rs:55-205`, `platform/window-input/src/linux/sdl3/discovery.rs:12-165`, `core/foundation/src/native.rs`, `platform/mediaio/src/ffmpeg_native.rs:1504,1585`, `platform/mediaio/src/ffmpeg_cli.rs:126`, `platform/mediaio/src/denoise.rs:17`
  - s11D07, SDL3 provisioning & runtime discovery outside `foundation::native::NativeLib`: `native/manifest.toml:604-616`, `broadsword:native/build/build-sdl3.sh:1-160`, `native/manifest.toml`, `.github/workflows/ci.yml:149-163`, `core/foundation/src/native.rs:30-169`, `platform/window-input/src/linux/sdl3/discovery.rs:12-164`, `platform/audio-device/src/backend/sdl/loader.rs:70-203`
  - s11D08, Sidecar C++ bridge discovery (`resolve_bridge_dir` vs hand-rolled OCIO + OpenUSD DLL env): `core/foundation/src/native.rs:1083-1143`, `domains/cad/brep-kernel/src/occt_native.rs:1324-1330`, `core/scene/src/usd_backend.rs:682-691`, `platform/color/src/ocio_native.rs:387-406`, `platform/color/tests/ocio_native.rs:255-267`, `core/scene/src/usd_backend.rs:32-34,655-720,990-1003`
  - s11D09, Ad-hoc SDK / `BROADSWORD_SDK_PREFIX` / `ffprobe` / `vkval` discovery bypassing `foundation::native`: `core/foundation/src/native.rs:942-1002`, `platform/mediaio/src/ffmpeg_cli.rs:64-137`, `platform/mediaio/src/denoise.rs:1611-1617`, `platform/mediaio/examples/enhance_bench.rs:213-219`, `platform/mediaio/tests/ffmpeg_native.rs:338-378`, `domains/physics/crash-sim/tests/staged_ffprobe/mod.rs:13-39`, `platform/gpu/tests/ray_query_sync.rs:51-67`

#### U09 Twelve hand-written `Cargo.toml` dependency tests

- **Standard:** One workspace-level check
- **Rating:** value 2, effort S, risk low, rank 55. Keep both: no. Plan: none.
- **Differences and reason:** Each `tests/structure.rs` has its own small TOML parser with its own blind spots, such as missing dev- or target-dependencies. One check over `cargo metadata` covers all crates. Keep the guard itself. See also U121.
- **Implementations:**
  - s08D32, Hand-rolled `Cargo.toml` dependency-guard test harnesses (`tests/structure.rs`): `domains/image/brush-engine/tests/structure.rs:1-95`, `domains/audio/audio-dsp/tests/structure.rs:9-95`, `domains/dev/code-editor/tests/structure.rs:4-45`, `tests/structure.rs`

### Shared helpers

#### U10 Safe single-file writes (temp file, then rename)

- **Standard:** New `foundation::fs::write_atomic`, based on `core/asset-db/src/store.rs:522-586`
- **Rating:** value 5, effort M, risk med, rank 33. Keep both: no. Plan: none.
- **Differences and reason:** More than 25 copies differ on the points that matter. Some use a fixed or process-only temp name and can collide; some never flush to disk; some do not clean up or check for links. `ui_compositor.rs:917` has all three faults. The asset-db version handles unique names, flushing and links, so it should move down to `foundation` with a streaming variant.
- **Checked:** V46, V47, V48, V49
- **Also mentioned in:** s08, s12
- **Implementations:**
  - s01D12, Atomic file writes and crash-safe staging: `core/asset-db/src/store.rs:522-586`, `core/asset-db/src/cache.rs:774-875`, `core/live-link/src/level_document.rs:1399-1416`, `core/live-link/src/land.rs:731`, `core/live-link/src/level.rs:669`, `core/scene/src/character.rs:1681`, `core/foundation/src/free_file.rs:25`, `host/desktop-studio/src/bridge_support.rs:479`, `host/desktop-studio/src/audio_spectral_bridge.rs:1985`
  - s02D21, Atomic file write (write-temp + rename): `platform/ui/src/document.rs:556-572`, `platform/gpu/src/pipelines.rs:169-179`, `platform/picture-blocks/src/store.rs:676-687`, `core/live-link/src/level_document.rs:1411`
  - s05D09, Nine hand-rolled atomic file-write implementations with divergent durability & safety: `domains/game/crash-race/src/save.rs:323-370`, `domains/game/game-editor/src/habit/project.rs:461-493`, `domains/game/game-runtime/src/world/saves.rs:246-260`, `domains/game/game-runtime/src/world/translating.rs:190-202`, `domains/game/project-screen/src/shelf.rs:223-231`, `domains/game/game-editor/src/session.rs:1049-1064`, `domains/game/game-editor/src/heights.rs:325-355`, `platform/ui/src/document.rs:558-572`, `game-editor/src/session.rs:1209,1227`, `core/live-link/src/level_document.rs:1396-1417`
  - s07D28, Atomic file staging / write-and-rename helpers: `domains/render/path-tracer/src/config.rs:407-446`, `domains/render/path-tracer/src/color_pipeline.rs:113-130`, `domains/render/render/examples/capture_swatch.rs:195-218`, `domains/sim/matrix-lang/src/document.rs:175-190`, `domains/render/path-tracer/examples/cleaning.rs:354`, `core/foundation/src/free_file.rs:8`
  - s09D03, Atomic file write (sibling temp + rename) helpers: `host/desktop-studio/src/bridge_support.rs:479-530`, `host/desktop-studio/src/path_requests.rs:961,991`, `host/desktop-studio/src/studio_settings.rs:174`, `host/studio/src/settings.rs:284`, `host/desktop-studio/src/ui_compositor.rs:917`, `host/desktop-studio/src/session/storage.rs:226`, `host/desktop-studio/src/session/members.rs:196`, `host/desktop-studio/src/background_render.rs:319`, `host/desktop-studio/src/dev_diagnostics_bridge.rs:1825`, `host/desktop-studio/src/studio_shell/interactive/dev.rs:580`, `host/desktop-studio/src/live_adapters/cad_solid.rs:1114`, `host/desktop-studio/src/habit_editor/brief.rs:191`, and 7 more
  - s10D02, Single-file atomic temp-file-and-rename writes: `host/desktop-studio/src/bridge_support.rs:479,490`, `host/desktop-studio/src/game_bundle_bridge.rs:1503`, `host/desktop-studio/src/iw6_script.rs:178`, `host/desktop-studio/src/audio_spectral_bridge.rs`, `host/desktop-studio/src/path_requests.rs:1053`, `host/desktop-studio/src/media_export.rs:16`, `daw_workspace/files.rs`, `host/desktop-studio/src/asset_gen/profiles.rs:987`, `host/desktop-studio/src/asset_gen/studio.rs`, `host/desktop-studio/src/asset_lineage_bridge.rs:2581,2659`, `host/desktop-studio/src/compositing/format.rs:101`, `host/desktop-studio/src/dcc_lookdev.rs`, and 5 more
  - s13D12, Atomic file writes & safe replacement: `host/desktop-studio/src/bridge_support.rs:479,488`, `media_delivery/deliver.rs:1774`, `core/asset-db/src/store.rs:522`, `domains/game/crash-race/src/save.rs:335`, `domains/game/game-editor/src/habit/project.rs:461`, `domains/model/procedural-geometry/src/asset.rs:256`, `domains/render/render/examples/capture_swatch.rs:195`, `broadsword:crates/broadsword/src/buildsrc/kept.rs:123,201`, `broadsword:crates/broadsword/src/buildsrc/mainbins.rs:316`, `broadsword:crates/broadsword/src/record.rs`

#### U11 Path checks: traversal, links, Windows names, canonical form

- **Standard:** One `foundation::path` module: relative-path check, reserved names, `is_link`, confined open, canonicalize
- **Rating:** value 5, effort M, risk med, rank 34. Keep both: no. Plan: none.
- **Differences and reason:** These are security checks that have drifted. `eda_cad_thermal_bridge.rs:533` has no reserved-name check. `artifact_index.rs:56` misses `CONIN$`, `CONOUT$` and `COM0`. `agent-model` checks only `is_symlink()`, which misses Windows junctions. By the s13 count, 48 files call raw `fs::canonicalize`. Take the strictest rule from each copy, and keep every existing negative test.
- **Checked:** V41, V42, V43
- **Also mentioned in:** s12
- **Implementations:**
  - s01D13, Relative-path sanitization and directory-traversal prevention: `core/foundation/src/native.rs:593-660`, `core/asset-db/src/catalog.rs:914`, `core/foundation/src/dynlib.rs:329`, `core/agent-api/src/asset_gen/adapters/onnx_trt.rs:1564-1615`, `core/asset-db/src/catalog/gltf.rs:212-251`, `core/asset-db/src/catalog/added.rs:139`, `core/scene/src/gltf.rs:163`
  - s04D02, Root/scratch discovery, safe path containment & reparse checks: `domains/cad/brep-kernel/src/config.rs:743-884,977-1375`, `domains/cad/parametric-cad/src/settings.rs:651-687`, `domains/cad/assemblies-drawings/src/config.rs:229-755`, `domains/cad/cam/src/config.rs:200-605`, `domains/eda/eda-pcb/src/config.rs:219-655`, `domains/geo/gis-core/src/facade/vector_export.rs:574-760`, `core/foundation/src/native.rs:423-704,1148-1226`, `core/foundation/src/path.rs`
  - s05D11, Three path canonicalization & Windows `\\?\` stripping patterns: `core/foundation/src/path.rs:10-43`, `core/asset-db/src/catalog/origins.rs:69`, `domains/game/project-screen/src/foreign.rs:80,178`, `domains/game/game-editor/src/session.rs:189,205,1196`, `domains/game/level-screen/src/project.rs:517-518`, `domains/game/game-runtime/src/world/refresh.rs:15`, `domains/game/game-runtime/src/world/project.rs:1024`
  - s06D02, Scratch directory discovery, symlink-safe relative path validation, and bounded file reading: `core/foundation/src/native.rs:1148-1180`, `core/foundation/src/path.rs:10-40`, `domains/physics/destruction/src/config.rs:255-259`, `domains/physics/fluids/src/config.rs:619-665, 775-965`, `domains/physics/fluids/src/harness.rs:351-570`, `domains/physics/rigid-body/src/settings.rs:500-900`, `domains/physics/destruction/src/config.rs:65-76, 245-294`, `domains/physics/crash-sim-io/src/lsdyna.rs:31`
  - s08D28, Symlink/reparse-point path validation & atomic sibling-temp-file staging: `domains/audio/daw/src/project/media_take.rs:190-275`, `domains/media/nle/src/file_variant.rs:196-295`, `domains/media/nle/src/stream_export.rs:707-825`, `domains/media/compositor/src/video_pipeline.rs:1347-1525`, `domains/model/procedural-geometry/src/config.rs:71`, `domains/model/sculpting/src/config.rs:61`, `domains/dev/code-editor/src/config.rs:340`, `core/foundation/src/native.rs:595`, `core/foundation/src/file_id.rs:88`, `domains/audio/daw/src/project/flac_export.rs:556-628`, `domains/media/nle/src/stream_export.rs:647,852`, `domains/media/compositor/src/video_pipeline.rs:517,1551`, and 5 more
  - s09D05, Windows reserved device-name / filename validators: `core/foundation/src/path.rs:117-135`, `host/desktop-studio/src/bridge_support.rs:73-90`, `host/desktop-studio/src/app/ui_actions.rs:41`, `host/desktop-studio/src/capability_pipeline.rs:124-149`, `host/agent-model/src/export.rs:251-270`, `host/desktop-studio/src/project_docs/artifact_index.rs:56-59,143`, `host/desktop-studio/src/live_adapters/cad_solid.rs:365`, `host/desktop-studio/src/live_adapters/geo_terrain.rs:292`, `host/desktop-studio/src/live_adapters/level_bundle.rs:973`, `compositing/source.rs:59`
  - s09D06, Symlink & Windows reparse-point (`is_link`) checks: `host/desktop-studio/src/agent_studio_tools/access.rs:26-36`, `host/desktop-studio/src/background_actions.rs:256-265`, `host/desktop-studio/src/live_script.rs:490-500`, `host/desktop-studio/src/session/storage.rs:29-38`, `host/desktop-studio/src/app/package.rs:978-981`, `host/agent-model/src/mcp.rs:567`, `host/agent-model/src/asset_gen_tools.rs:917,945`, `host/agent-model/src/asset_gen_config_cli.rs:352`, `host/agent-model/src/workflow_mcp.rs:843,861`, `host/agent-model/src/workflow_export.rs:995,1029,1053,1072`, `host/desktop-studio/src/dev_diagnostics_bridge.rs:1516,1545,1594`
  - s10D03, Bridge name, output-directory, and symlink-safe path validation: `host/desktop-studio/src/bridge_support.rs:72`, `asset_gen/import.rs`, `host/desktop-studio/src/path_requests.rs:872`
  - s13D13, Path canonicalization, `\\?\` stripping & path sandboxing: `core/foundation/src/path.rs:11,29,95`, `platform/editor-shell/src/plugin_dll.rs:83`, `core/foundation/src/native.rs:662`, `project_docs/artifact_index.rs:127`, `domains/model/procedural-geometry/src/config.rs:71`, `domains/model/sculpting/src/config.rs:61`, `domains/physics/destruction/src/config.rs:66`, `domains/render/path-tracer/src/config.rs:88`

#### U12 Multi-file publish with rollback in the bridges

- **Standard:** `bridge_support::publish_staged_dir_with_commit`, plus file-identity checks
- **Rating:** value 5, effort L, risk high, rank 88. Keep both: no. Plan: none.
- **Differences and reason:** Thirteen bridges each carry a private `write_artifacts_atomically` (about 4,000 lines by the report's count) and a matching rollback test suite. The shared publisher already returns a clear committed, restored or retained result. Add the stronger file-identity check from the private copies first, then move one bridge at a time and only then trim its tests.
- **Checked:** V40
- **Implementations:**
  - s09D20, Multiple directory/file staging & transactional rollback engines: `host/desktop-studio/src/app/package/staging.rs:14`, `host/desktop-studio/src/background_actions.rs`, `host/desktop-studio/src/live_script/staging.rs:12-200`, `host/desktop-studio/src/dev_diagnostics_bridge.rs:1815-1900`, `host/desktop-studio/src/live_adapters/cad_solid.rs:1114-1180`, `host/agent-model/src/asset_gen_tools.rs:1042-1530`, `host/desktop-studio/src/bridge_support.rs:706`
  - s10D01, Multi-file staged atomic publication & rollback: `host/desktop-studio/src/bridge_support.rs:1102`, `host/desktop-studio/src/daw_workspace/files.rs`, `host/desktop-studio/src/iw6_script.rs:213`, `host/desktop-studio/src/adaptive_render_bridge.rs:1679,1699,1784,1836`, `host/desktop-studio/src/cad_fem_bridge.rs:1981,2001,2092,2151`, `host/desktop-studio/src/crash_io_bridge.rs:1700,1714,1777,1828`, `host/desktop-studio/src/crash_race_bridge.rs:2187,2201,2268,2318`, `host/desktop-studio/src/crash_telemetry_bridge.rs:1295,1309,1376,1426`, `host/desktop-studio/src/daw_mixdown_bridge.rs:1865,1879,1940,1991`, `host/desktop-studio/src/dcc_lod_bridge.rs:1983,1997,2066,2116`, `host/desktop-studio/src/destruction_fracture_bridge.rs:1893,1913,2005,2056`, `host/desktop-studio/src/eda_cad_thermal_bridge.rs:2876,2896,2989,3044`, and 18 more
  - s10D22, Copy-pasted multi-file rollback test harnesses across 13 integration test files and 13 inline bridge test modules: `host/desktop-studio/tests/art/lod_rollback.rs`, `host/desktop-studio/tests/art/raster_rollback.rs`, `host/desktop-studio/tests/art/relief_rollback.rs`, `host/desktop-studio/tests/art/tracer_rollback.rs`, `host/desktop-studio/tests/cad/pcb_rollback.rs`, `host/desktop-studio/tests/game/race_rollback.rs`, `host/desktop-studio/tests/game/telemetry_rollback.rs`, `host/desktop-studio/tests/media/audio_rollback.rs`, `host/desktop-studio/tests/media/movie_rollback.rs`, `host/desktop-studio/tests/sim/fluid_rollback.rs`, `host/desktop-studio/tests/sim/fracture_rollback.rs`, `host/desktop-studio/tests/sim/io_rollback.rs`, and 2 more

#### U13 Undoing asset-database changes after a failed publish

- **Standard:** `asset_merge::merge_asset_db` or a real `AssetDb` transaction
- **Rating:** value 4, effort L, risk med, rank 91. Keep both: no. Plan: none.
- **Differences and reason:** 21 files clone the whole database; others snapshot only what they touch. The rollback at `audio_spectral_bridge.rs:2048` removes and re-adds records, which the report says loses ids and links. A transaction fixes both cost and correctness.
- **Checked:** V65
- **Implementations:**
  - s10D05, AssetDb transactional publication and rollback: `asset_gen/studio.rs`, `host/desktop-studio/src/audio_spectral_bridge.rs:2042-2055`, `host/desktop-studio/src/sim_matrix_sweep_bridge.rs:1499,1675`, `host/desktop-studio/src/bridge_jobs.rs:1-30`, `host/desktop-studio/src/asset_merge.rs`, `host/desktop-studio/src/audio_game_bridge.rs`, `host/desktop-studio/src/cad_assembly_bom_bridge.rs`, `host/desktop-studio/src/geo_terrain_bridge.rs`

#### U14 Hand-written TOML and config readers

- **Standard:** `foundation::flat_toml`; Python `tomllib`
- **Rating:** value 5, effort M, risk low, rank 31. Keep both: partly. Plan: none.
- **Differences and reason:** 26 or more small parsers exist. Several silently accept duplicate or unknown keys (`cfd/src/config.rs:72` overwrites), so a typing mistake in a config goes unnoticed. `flat_toml` reports the exact line. Moving over may expose existing bad configs, which is useful. Keep the strict `crash-race` text formats.
- **Checked:** V20
- **Also mentioned in:** s12
- **Implementations:**
  - s01D09, Flat TOML configuration parsers: `core/foundation/src/flat_toml.rs:1-672`, `core/foundation/src/native.rs:544-590`, `broadsword:crates/broadsword/src/config.rs:35-140`, `native/manifest.toml`
  - s04D01, Strict flat-TOML config parsing & decimal validators: `domains/cad/brep-kernel/src/config.rs:579-742,885-960,1376-1470`, `domains/cad/parametric-cad/src/settings.rs:442-500,688-899`, `domains/cad/assemblies-drawings/src/config.rs:67-140,764-1135`, `domains/cad/cam/src/config.rs:59-145,606-970`, `domains/eda/eda-pcb/src/config.rs:67-155,656-1035`, `core/foundation/src/flat_toml.rs:254`, `core/foundation/src/native.rs:544`, `domains/geo/gis-core/broadsword.toml:1-4`
  - s05D21, Bespoke line-based config/data parsers vs `foundation::flat_toml` / `foundation::json`: `domains/game/game-runtime/src/world/input.rs:21`, `domains/game/game-runtime/src/world/net/settings.rs:5`, `domains/game/game-runtime/src/world/package.rs:8`, `domains/game/words-screen/src/document.rs:9`, `domains/game/project-screen/src/saved.rs:14`, `domains/game/script-screen/src/stops.rs:7`, `domains/game/crash-race/src/settings.rs:1-275`, `domains/game/crash-race/src/ai_params.rs:1-228`, `domains/game/crash-race/src/save.rs:1-370`, `domains/game/crash-race/src/track.rs:210-400`, `domains/game/game-editor/src/scene_doc.rs:1-791`, `domains/game/game-editor/src/habit/project.rs`, and 1 more
  - s06D01, Flat/strict TOML configuration parsing (`broadsword.toml` and orchestration root): `core/foundation/src/flat_toml.rs:1-672`, `domains/physics/fluids/src/config.rs:111-180, 443-515, 668-770`, `domains/physics/rigid-body/src/settings.rs:188-498, 1025`, `domains/physics/destruction/src/config.rs:78-140, 155-252`, `domains/physics/soft-body/broadsword.toml:1-40`, `rigid-body/broadsword.toml`, `domains/physics/soft-body/src/multibody.rs:15-57`
  - s07D15, `broadsword.toml` inventory config parsers: `domains/sim/block-sim/src/config.rs:1-111`, `domains/sim/cfd/src/config.rs:1-132`, `domains/sim/fem/src/config.rs:1-113`, `domains/sim/matrix-lang/src/config.rs:1-111`, `domains/sim/multiphysics/src/config.rs:1-111`, `domains/render/path-tracer/src/config.rs:41-250`, `core/foundation/src/flat_toml.rs:1-672`
  - s08D01, Flat-TOML crate config loaders (`broadsword.toml`): `domains/audio/daw/src/config.rs:47`, `domains/image/texture-author/src/config.rs:58`, `domains/media/compositor/src/config.rs:50`, `domains/media/motion-graphics/src/config.rs:50`, `domains/media/nle/src/config.rs:55`, `domains/model/rigging-tools/src/config.rs:57`, `domains/model/procedural-geometry/src/config.rs:280`, `domains/model/sculpting/src/config.rs:226`, `domains/dev/code-editor/src/config.rs:145,197,436`, `core/foundation/src/flat_toml.rs:1`, `core/foundation/src/native.rs:544`
  - s13D01, Flat TOML & config file parsing: `core/foundation/src/flat_toml.rs:1-672`, `domains/game/game-runtime/src/world/input.rs:272`, `domains/game/game-runtime/src/world/net/settings.rs:57`, `domains/game/level-screen/src/settings.rs:136`, `core/foundation/src/native.rs:483,544`, `domains/sim/cfd/src/config.rs:51-95`, `domains/sim/block-sim/src/config.rs:49-50`, `domains/sim/fem/src/config.rs:49-50`, `domains/sim/matrix-lang/src/config.rs:49-50`, `domains/sim/multiphysics/src/config.rs:49-50`, `domains/audio/daw/src/config.rs:51`, `domains/media/compositor/src/config.rs:50-55`, and 15 more

#### U15 JSON parsing, field checks and string escaping

- **Standard:** `foundation::json` and `json_form`
- **Rating:** value 4, effort M, risk low, rank 36. Keep both: partly. Plan: R42, R43.
- **Differences and reason:** Several value types and many hand-built JSON strings exist. Hand-built strings can emit invalid numbers or wrong escapes, and `dap.rs` looks keys up by text search. `foundation::json` has stable ordering and rejects invalid numbers. Keep `scene::json` where source order and byte offsets matter.
- **Implementations:**
  - s01D01, JSON parsers, value trees, and writers: `core/foundation/src/json.rs:9-639`, `core/agent-api/src/json.rs:1-162`, `core/scene/src/json.rs:1-430`, `core/asset-db/src/catalog/json.rs:1-291`, `broadsword:crates/broadsword/src/json.rs`
  - s01D02, Typed JSON field extractors and validators: `core/foundation/src/json_form.rs:1-489`, `core/agent-api/src/json.rs:9-145`, `core/agent-api/src/protocol.rs:27`, `core/agent-api/src/brief_exec.rs:262`, `asset_gen/config.rs:1182`, `core/live-link/src/studio_bridges/glb.rs:41-95`, `core/reflect/src/command.rs:19-100,290-370`
  - s03D13, JSON libraries and structured text asset formats (`serde_json` vs `foundation::json_form` vs raw `JsonValue` vs custom text DSL): `platform/model-import/Cargo.toml:12`, `platform/model-import/src/glb.rs`, `platform/model-import/src/gltf.rs`, `platform/model-import/src/material.rs`, `platform/model-import/src/shape.rs`, `platform/model-import/src/movement.rs`, `platform/model-import/src/build.rs`, `platform/model-import/src/picture.rs`, `platform/minds/src/file.rs:1-85`, `platform/vfx/src/file.rs:1-85`, `platform/decals/src/def.rs:1-190`, `platform/game-ui/src/file.rs:1-85`, and 2 more
  - s07D27, Hand-written JSON telemetry builders & string escaping: `domains/render/path-tracer/src/usd_rt.rs:13,273-330`, `domains/sim/sim-studio/src/lib.rs:192-288`, `domains/render/studio-render/src/lib.rs:1848-1864`
  - s08D04, JSON AST, parsing, and compact serialization: `core/foundation/src/json.rs:53,298,303`, `texture-author/src/export.rs:10`, `nle/src/preview/media.rs:3`, `nle/src/movie/mux.rs:5`, `domains/dev/code-editor/src/json.rs:6-120`, `domains/dev/debugger-profiler/src/dap.rs:67-154,227-268`
  - s09D10, JSON serialization, escaping & strict-object validation: `core/foundation/src/json.rs:53,291,298`, `host/desktop-studio/src/session.rs:1316`, `host/desktop-studio/src/app/package.rs:683-842`, `host/desktop-studio/src/dev_intel_bridge.rs:558-626`, `host/desktop-studio/src/dev_session.rs:58-66`, `host/desktop-studio/src/dev_diagnostics_bridge.rs:2119-2137`, `host/desktop-studio/src/bridge_support.rs:1548`, `host/desktop-studio/src/control_sim_bridge.rs:821`, `host/desktop-studio/src/crash_agent/json_compat.rs:1-183`, `host/desktop-studio/src/project_docs/eda_board.rs:424`, `host/desktop-studio/src/project_docs/artifact_index.rs:562-595`, `host/desktop-studio/src/project_docs/audio_daw.rs:702-780`, and 6 more
  - s10D04, JSON serialization, string escaping, and finite-float formatting: `asset_gen/bridge.rs`, `asset_gen/import.rs`, `asset_gen/panel.rs`, `asset_gen/profiles.rs`, `asset_gen/studio.rs`, `media_delivery/deliver.rs`, `host/desktop-studio/src/control_sim_bridge.rs:821`, `host/desktop-studio/src/destruction_fracture_bridge.rs:1549`, `host/desktop-studio/src/nle_delivery_bridge.rs:1363`, `host/desktop-studio/src/audio_game_bridge.rs:765`
  - s13D02, JSON parsing, value trees & string escaping: `core/foundation/src/json.rs:53,291,298,303`, `core/foundation/src/json_form.rs:16`, `core/scene/src/json.rs:4-36`, `domains/dev/code-editor/src/json.rs:6-35`, `core/agent-api/src/json.rs:160`, `domains/dev/debugger-profiler/src/dap.rs:271`, `platform/model-import/src/gltf.rs`, `platform/model-import/src/glb.rs`, `platform/model-import/src/build.rs`, `platform/model-import/src/material.rs`, `platform/model-import/src/movement.rs`, `platform/model-import/src/picture.rs`, and 12 more

#### U16 Serialization formats and project containers

- **Standard:** `json_form` for readable files, `foundation::serial` for versioned binary
- **Rating:** value 2, effort L, risk med, rank 121. Keep both: partly. Plan: R20, R35, R42, R43.
- **Differences and reason:** Many formats do distinct jobs. The real duplicates are the near-identical byte readers in `destruction-kit` and `navigation`, `Loose` against `JsonValue`, and the two project containers. Old files must stay readable, so converge only when a format changes anyway.
- **Implementations:**
  - s01D20, Dynamic value trees and binary/text serialization stacks: `core/foundation/src/serial.rs:12-22`, `core/foundation/src/json.rs:53-62`, `core/scene/src/json.rs:4-11`, `core/reflect/src/value.rs:7-17`, `core/reflect/src/text.rs`, `core/reflect/src/msgpack.rs:34-57`, `core/reflect/src/command.rs:19-29`, `core/reflect/src/varint.rs`, `core/live-link/src/level_document.rs:102-112`, `core/asset-db/src/codec.rs:1-279`, `core/live-link/src/land.rs:1262-1285`, `core/scene/src/format.rs:1-363`, and 1 more
  - s02D20, Persistence & serialization formats (JSON, `json_form`, `serde_json`, custom text): `platform/materials/src/file.rs:5-6`, `platform/sequence/src/file.rs:3-4`, `platform/words/src/table.rs:5-6`, `platform/animation-core/src/graph_def.rs:7`, `platform/ui/src/document.rs:13`, `platform/animation-core/src/gltf_import.rs:7`, `platform/ui/src/controls/dock.rs:459-467`, `platform/ui/src/controls/dock/layout.rs:7`, `platform/ui/src/controls/curve.rs:69, 101`, `platform/ui/tests/dock.rs:168`, `platform/ui/Cargo.toml:18-19`, `platform/editor-shell/src/layout_file.rs:54`, and 5 more
  - s03D14, Versioned little-endian binary `Writer`/`Reader` serialization (`destruction-kit` vs `navigation` vs `foundation::serial`): `platform/destruction-kit/src/bytes.rs:52-200`, `platform/navigation/src/save.rs:15-160`, `platform/navigation/src/kept.rs:10`, `core/foundation/src/serial.rs:431-664`, `platform/game-net/src/bits.rs`
  - s08D31, Project / asset document text serialization (`reflect::text` vs 5 bespoke line-oriented formats): `domains/audio/daw/src/project/storage.rs:3`, `domains/media/motion-graphics/src/reflect_codec.rs:3`, `domains/audio/audio-dsp/src/format.rs:1-120`, `domains/model/rigging-tools/src/project.rs:31`, `domains/model/rigging-tools/src/sequence/format.rs:16`, `domains/model/procedural-geometry/src/asset.rs:110`, `tests/fixtures/building.json`, `domains/image/brush-engine/src/replay.rs:42`
  - s09D15, Project container & document serialization formats + hex codecs: `host/desktop-studio/src/session.rs:1`, `host/desktop-studio/src/session/archive.rs:20`, `host/studio/src/files.rs:106`, `host/desktop-studio/src/project_docs/audio_daw.rs:882`, `host/desktop-studio/src/project_docs/image_doc.rs:709,718`, `host/desktop-studio/src/project_docs/media_ws.rs:2080,2093`, `core/foundation/src/sha256.rs`, `project_docs/artifact_index.rs:80`, `agent-model/src/workflow_export.rs:1555`, `session/archive.rs:84`
  - s13D03, Structured serialization formats: `core/foundation/src/serial.rs:12`, `domains/game/game-runtime/src/replication.rs`, `host/desktop-studio/src/engineering_project.rs`, `host/desktop-studio/src/game_bundle_bridge.rs`, `core/asset-db/src/codec.rs`, `core/asset-db/src/cache.rs`, `core/asset-db/src/catalog.rs`, `core/foundation/src/json_form.rs:16`, `platform/ui/src/controls/dock/layout.rs`, `platform/ui/src/theme.rs`

#### U17 Base64, percent and hex encoding

- **Standard:** `foundation::base64_codec`; move `percent_codec` and hex into `foundation`
- **Rating:** value 3, effort S, risk low, rank 9. Keep both: no. Plan: none.
- **Differences and reason:** Copies differ on whitespace, padding and broken input. The strict `foundation` codec should be the default, with an explicit whitespace-tolerant option for the HTTP adapter, whose test expects it.
- **Checked:** V34
- **Also mentioned in:** s10
- **Implementations:**
  - s01D03, RFC 4648 Base64 codecs: `core/foundation/src/base64_codec.rs:1-317`, `core/scene/src/gltf.rs:1906`, `core/agent-api/src/asset_gen/adapters/http.rs:428-547`, `core/agent-api/src/asset_gen/adapters/mod.rs:10`, `core/agent-api/src/mcp_server.rs:8`, `host/agent-model/src/asset_gen_tools.rs:1787-1836`, `domains/physics/crash-sim-io/src/gltf_export.rs:1026`, `domains/render/render/tests/gltf_load.rs:181`
  - s01D04, RFC 3986 / URI percent-encoding and percent-decoding: `core/agent-api/src/percent_codec.rs:1-194`, `core/agent-api/src/asset_gen/adapters/http.rs:411-425`, `core/asset-db/src/store.rs:761-806`, `core/asset-db/src/catalog/gltf.rs:212-260`, `core/scene/src/gltf.rs:1910-1923`
  - s01D08, SHA-256 hex validation and hex encoding/decoding helpers: `core/asset-db/src/store.rs:455-462`, `core/agent-api/src/workflow_runner.rs:587-589`, `core/agent-api/src/workflow_diff.rs:1597-1599`, `core/agent-api/src/workflow_schedule.rs:1772-1774`, `core/foundation/src/sha256.rs:94-108`, `core/live-link/src/level_document/text.rs:630`, `core/reflect/src/schema.rs:31-45`, `core/agent-api/src/capabilities.rs:2134`, `core/asset-db/src/store.rs:800`, `core/agent-api/src/percent_codec.rs:100`
  - s06D11, Base64 codec and JSON string escaping: `core/foundation/src/base64_codec.rs:1-40`, `core/foundation/src/json.rs`, `domains/physics/soft-body/src/config.rs:3, 323`, `domains/physics/crash-sim/tests/gltf_export.rs:152`, `domains/physics/crash-sim-io/src/gltf_export.rs:992-1015`, `domains/physics/crash-sim/tests/gltf_export.rs:155-175`, `domains/physics/crash-sim-io/src/gltf_export.rs:976-990`
  - s09D04, Base64 encode/decode codecs: `core/foundation/src/base64_codec.rs:1-317`, `core/agent-api/src/asset_gen/adapters/http.rs:26,428,457`, `core/agent-api/src/mcp_server.rs:8`, `host/agent-model/tests/asset_gen_mcp.rs:30`, `host/desktop-studio/tests/project/portable_sources.rs:7`, `host/agent-model/src/asset_gen_tools.rs:80,1787,1836`, `host/desktop-studio/src/session.rs:683,685,701`, `host/desktop-studio/src/project_docs/image_doc.rs:94,1003,1046`, `host/desktop-studio/src/project_docs/media_ws.rs:2122,2124,2147`
  - s13D06, Base64 encoding & decoding: `core/foundation/src/base64_codec.rs:15-120`, `core/agent-api/src/asset_gen/adapters/http.rs:27,428,457`, `platform/animation-core/src/gltf_import.rs:53`, `domains/media/compositor/src/nodegraph_bridge.rs:1576`, `domains/physics/crash-sim-io/src/gltf_export.rs:993`, `host/agent-model/src/asset_gen_tools.rs:81,1787,1836`, `host/desktop-studio/src/session.rs:683-701`, `host/desktop-studio/src/project_docs/image_doc.rs:94,1003`, `host/desktop-studio/src/project_docs/media_ws.rs:2122-2147`
  - s13D07, Hexadecimal encoding & decoding: `core/foundation/src/sha256.rs:100`, `core/reflect/src/schema.rs:31`, `core/scene/src/json.rs:343`, `core/live-link/src/level_document/text.rs:631`, `domains/dev/debugger-profiler/src/demangle.rs:147`, `domains/game/game-runtime/src/world/memory.rs:404`, `platform/editor-shell/src/layout_file.rs:173`, `platform/editor-shell/src/mru.rs:516`, `host/desktop-studio/src/physics_sandbox_bridge.rs:848`, `host/desktop-studio/src/project_docs/image_doc.rs:709`, `host/desktop-studio/src/project_docs/media_ws.rs:2084`, `platform/editor-shell/src/layout_file.rs:180`, and 1 more

#### U18 CRC-32, FNV and fast hash copies

- **Standard:** `foundation::hash`, with the table-driven CRC from `core/reflect/src/crc32.rs`
- **Rating:** value 3, effort S, risk low, rank 10. Keep both: partly. Plan: none.
- **Differences and reason:** The results are the same but speed and streaming differ, and constants are retyped in about 25 places. The `reflect` CRC is faster and streams. Keep the Ogg CRC, which is a different polynomial, and keep the lockstep hash rule about negative zero.
- **Checked:** V35, V36, V50
- **Implementations:**
  - s01D05, CRC-32 and Adler-32 checksums: `core/foundation/src/hash.rs:6-28`, `core/reflect/src/crc32.rs:1-207`, `core/agent-api/src/asset_gen/provider.rs:894-917`, `host/agent-model/src/threemf.rs:49`, `host/desktop-studio/src/geo_real_import.rs:5148`, `platform/game-audio/src/owned/bits.rs:215`
  - s01D06, FNV-1a non-cryptographic hashing: `core/foundation/src/hash.rs:31-89`, `core/asset-db/src/lib.rs:1132`, `core/reflect/src/fnv1a.rs:1-176`, `core/reflect/src/schema.rs:20-27`, `platform/gpu/src/reference.rs:18`, `host/desktop-studio/src/session.rs:1310`, `domains/cad/brep-kernel/src/fixtures.rs:16`, `platform/game-audio/src/events.rs:2420`, `domains/render/adaptive-render/src/lib.rs:3653`, `broadsword:crates/broadsword/examples/transport_bench.rs:79`
  - s01D07, Fast deterministic hashers (`FxHasher` / `MixHasher`): `core/mesh-kernel/src/halfedge.rs:11-57`, `core/adaptive-geom/src/quant.rs:7-62`, `core/asset-db/src/graph.rs:19-67`, `domains/model/sculpting/src/vertex_weld.rs:32`, `domains/model/sculpting/src/multires.rs:10`
  - s02D22, FNV-1a 64-bit hashing, Base64 decoding & deterministic PRNGs: `core/foundation/src/hash.rs:32-110`, `timeline/examples/scrub_bench.rs:9`, `nodegraph/examples/nodegraph_r10_bench.rs:15`, `core/foundation/src/base64_codec.rs:226`, `core/foundation/src/rng.rs:5,36`, `viewport-tools/tests/camera.rs`, `viewport-tools/tests/gizmo.rs`, `platform/gpu/src/reference.rs:18`, `platform/editor-shell/src/paint.rs:61`, `platform/color/examples/color_bench.rs:13`, `platform/text/examples/text_bench.rs:17-26`, `platform/picture-blocks/examples/blocks_bench.rs:17`, and 13 more
  - s03D19, PRNGs and 64-bit FNV-1a hashing (`foundation::{rng,hash}` vs hand-rolled duplicates across the slice): `core/foundation/src/rng.rs:4-85`, `core/foundation/src/hash.rs:27-70`, `destruction-kit/src/pattern.rs`, `mediaio/examples/enhance_bench.rs`, `platform/game-audio/src/cue.rs:14-45`, `platform/decals/src/mark.rs:97-106`, `platform/audio-device/src/synthetic.rs:114`, `platform/audio-device/examples/devicecheck.rs:291`, `platform/audio-device/tests/devicecheck.rs:97`, `platform/bodies/src/tree.rs:1079-1091`, `platform/bodies/src/collide/tests.rs:19`, `platform/bodies/tests/common/fuzz.rs:94,373`, and 11 more
  - s05D18, Inconsistent hashing & hex-encoding helpers (`foundation` vs `asset_db` vs `DefaultHasher` + manual hex): `core/asset-db/src/lib.rs:1132`, `core/reflect/src/fnv1a.rs:139`, `domains/game/project-screen/src/folders.rs:5,15`, `domains/game/script-screen/src/debugging.rs:6,89`, `domains/game/project-screen/src/shelf.rs:240-253`, `domains/game/game-runtime/src/world/memory.rs:403-416`, `core/foundation/src/sha256.rs:100`
  - s06D13, Canonical float bit normalization and deterministic state hashing: `core/foundation/src/hash.rs:28-60`, `domains/physics/crash-sim-core/src/statehash.rs:8`, `domains/physics/soft-body/src/solver.rs:4`, `domains/physics/rigid-body/src/lib.rs:105-115`, `domains/physics/fluids/src/harness.rs:118-135`, `domains/physics/soft-body/src/solver.rs:1046-1056`, `domains/physics/crash-sim-core/src/statehash.rs:57-65`, `domains/physics/crash-sim-core/src/solver.rs:295-327`
  - s09D13, IEEE CRC-32 and STORED ZIP writers in `host/agent-model`: `core/foundation/src/hash.rs:6`, `host/agent-model/Cargo.toml:18`, `host/agent-model/src/threemf.rs:49-73`, `core/reflect/src/crc32.rs`, `core/agent-api/src/asset_gen/provider.rs:894`, `host/desktop-studio/src/geo_real_import.rs:5148`, `host/agent-model/src/threemf.rs:95-165`, `host/agent-model/src/usd.rs:340-460`
  - s10D09, FNV-1a 64-bit hashing and IEEE CRC-32: `core/foundation/src/hash.rs:42-53`, `host/desktop-studio/src/asset_lineage_bridge.rs:25`, `host/desktop-studio/src/media_mograph_bridge.rs:18`, `host/desktop-studio/src/media_workspace.rs:35`, `host/desktop-studio/src/asset_lineage_bridge.rs:23`, `host/desktop-studio/src/game_bundle_bridge.rs:19`, `host/desktop-studio/src/sim_field_bridge.rs:849`, `host/desktop-studio/src/viewport.rs:685-694`, `core/foundation/src/hash.rs:6`, `host/desktop-studio/src/geo_real_import.rs:5148-5158`, `host/desktop-studio/tests/art/asset_gen_bridge.rs:762`, `host/desktop-studio/tests/art/image_import.rs:93`, and 3 more
  - s13D04, Non-cryptographic hashing & checksums (FNV-1a & CRC-32): `core/foundation/src/hash.rs:6,19,32,48,54,113`, `core/reflect/src/fnv1a.rs:15-150`, `core/reflect/src/crc32.rs:9-26`, `core/reflect/src/schema.rs:20,93`, `domains/cad/brep-kernel/src/fixtures.rs:398`, `domains/game/project-screen/src/previews.rs:99`, `domains/media/motion-graphics/src/scene.rs:880`, `domains/media/nle/src/render_queue.rs:74`, `domains/physics/crash-sim-core/src/solver.rs:295`, `domains/render/adaptive-render/src/lib.rs:3659,3675`, `domains/render/path-tracer/src/usd_rt.rs:353`, `domains/sim/cfd/src/lattice_boltzmann.rs:927`, and 10 more

#### U19 SHA-256 streaming and the second implementation

- **Standard:** `foundation::sha256::sha256_reader` inside Forge
- **Rating:** value 1, effort S, risk low, rank 106. Keep both: partly. Plan: none.
- **Differences and reason:** Forge already has one hasher; only a few file-reading loops repeat. Broadsword's own copy is fine because the repos are separate.
- **Implementations:**
  - s10D10, Streaming SHA-256 file hashing: `core/foundation/src/sha256.rs:111`, `host/desktop-studio/src/asset_gen/import.rs:634`, `host/desktop-studio/src/dcc_stage.rs:2793`, `host/desktop-studio/src/geo_real_import.rs:6254`, `host/desktop-studio/src/msh_study.rs:1670`, `host/desktop-studio/src/asset_lineage_bridge.rs:2461-2495`, `host/desktop-studio/src/media_delivery/deliver.rs:1435-1460`
  - s13D05, SHA-256 implementation across Forge & Broadsword: `core/foundation/src/sha256.rs:5,20,111,128,136`, `broadsword:crates/broadsword/src/task.rs:287-360`

#### U20 Random number generators

- **Standard:** `foundation::rng::{SplitMix64, Rng}`
- **Rating:** value 3, effort S, risk low, rank 11. Keep both: partly. Plan: none.
- **Differences and reason:** More than 15 inline generators, several of them exact SplitMix64 copies such as `game-audio/src/cue.rs:12`. Replace the exact copies first, because their output does not change. Changing a different algorithm changes expected results in tests, so do those only with a reason. Keep PCG-3D in `vfx`, which matches the GPU.
- **Checked:** V26
- **Also mentioned in:** s02, s03
- **Implementations:**
  - s01D18, Deterministic PRNGs: `core/foundation/src/rng.rs:1-120`, `core/mesh-kernel/src/gen.rs:40`, `core/agent-api/src/asset_gen/provider.rs:730-736`, `core/numerics/src/sparse_eigen.rs:261-274`, `core/live-link/src/studio_bridges.rs:294`, `core/asset-db/examples/packed_graph_bench.rs:36`, `core/asset-db/examples/asset_db_bench.rs:35`, `core/adaptive-geom/tests/simplify_parity.rs:360`, `core/mesh-kernel/examples/spatial_bench.rs:68`, `core/mesh-kernel/tests/rounded.rs:167`, `core/threads/examples/speedup.rs:9`, `core/foundation/tests/base64_codec.rs:15`
  - s04D19, Deterministic PRNG implementations: `core/foundation/src/rng.rs:4-90`, `domains/cad/brep-kernel/src/brep.rs:734-749`, `domains/eda/eda-pcb/src/placement_anneal.rs:348-383`, `domains/eda/eda-pcb/src/netlist_partition.rs:337-355`, `domains/cad/assemblies-drawings/tests/limit_fit.rs:14-36`, `domains/geo/gis-core/tests/geohash.rs:9-30`, `domains/geo/gis-core/tests/rhumb_line.rs:34-52`, `domains/geo/gis-core/tests/polyline_codec.rs:328-337`, `domains/geo/gis-core/tests/gis_core.rs:153`, `domains/cad/brep-kernel/tests/tessellated_props.rs:253`, `domains/cad/constraint-sketch/tests/robust.rs:20-35`, `tests/circle_tangents.rs:25-39`, and 4 more
  - s06D12, Deterministic seeded PRNGs (`SplitMix64` / `xorshift64*` / `Lcg`): `core/foundation/src/rng.rs:4-60`, `domains/physics/destruction/src/fragment_distribution.rs:279-310`, `domains/physics/crash-sim/tests/properties.rs:22`, `domains/physics/crash-sim/tests/format.rs:134`, `domains/physics/crash-sim/tests/mesh.rs:86`, `domains/physics/crash-sim/tests/broadphase.rs:23`, `domains/physics/crash-sim/tests/m5_support/mod.rs:206`, `domains/physics/rigid-body/tests/mass_props.rs:183`, `domains/physics/destruction/tests/impact_impulse.rs:121`
  - s13D08, Deterministic PRNGs: `core/foundation/src/rng.rs:5,36`, `platform/game-audio/src/cue.rs:14-44`, `core/asset-db/src/cdc.rs:34`, `core/asset-db/src/graph.rs:26`, `core/numerics/src/nedo/pilot.rs:1549`, `platform/decals/src/mark.rs:100`, `domains/eda/eda-pcb/src/netlist_partition.rs:337`, `platform/game-physics/bench/scene.rs:153`, `domains/render/render/src/raster.rs:573`, `platform/audio-device/src/synthetic.rs:114`, `domains/game/game-runtime/src/play.rs:1316`, `core/live-link/src/studio_bridges.rs:294`, and 1 more

#### U21 Vector, matrix and quaternion types

- **Standard:** `foundation::{vec, mat, quat, transform, aabb}`
- **Rating:** value 3, effort L, risk med, rank 110. Keep both: no. Plan: V04, R18.
- **Differences and reason:** Many wrapper types force copies at crate borders. Quaternion constructors even disagree on argument order: `math.rs:30` takes x,y,z,w while `dual_quat.rs:133` and `squad.rs:44` take w,x,y,z. Start with the quaternions and `rigid-body` wrappers, and then do the rest crate by crate.
- **Checked:** V25, V51
- **Implementations:**
  - s01D16, 3D math primitives, wrapper structs, and deterministic trigonometry: `core/foundation/src/vec.rs`, `core/foundation/src/mat.rs`, `core/foundation/src/quat.rs`, `core/foundation/src/transform.rs`, `core/foundation/src/aabb.rs`, `core/adaptive-geom/src/quant.rs:65-115`, `core/adaptive-geom/src/trig.rs:1-66`, `core/scene/src/math.rs:13-240`, `core/scene/src/transform.rs:8-71`, `core/mesh-kernel/src/vec3.rs:12-128`, `core/mesh-kernel/src/broadphase.rs:11-23`
  - s02D13, Quaternions, 3D vector math & transforms bypassing `foundation`: `core/foundation/src/vec.rs`, `core/foundation/src/quat.rs`, `core/foundation/src/mat.rs`, `core/foundation/src/transform.rs`, `platform/animation-core/src/math.rs:16, 126, 260`, `platform/animation-core/src/dual_quat.rs:121`, `platform/animation-core/src/squad.rs:27`, `platform/gpu/src/rt_types.rs:2315-2380`, `platform/gpu/src/visbuffer.rs:3233-3265`, `platform/gpu/src/scene/mod.rs:135-165`
  - s04D03, 2D/3D vector, point, matrix & SE(3) math types: `core/foundation/src/vec.rs`, `core/foundation/src/mat.rs`, `core/foundation/src/quat.rs`, `core/foundation/src/transform.rs`, `domains/cad/assemblies-drawings/src/math.rs:7-221`, `domains/cad/assemblies-drawings/src/mobility.rs:701,925-933`, `domains/cad/assemblies-drawings/src/interference.rs:62`, `domains/cad/brep-kernel/src/math.rs:3-252`, `domains/cad/brep-kernel/src/tessellated_props.rs:526-539`, `domains/cad/parametric-cad/src/occt.rs:1918-1934`, `src/geom.rs:4`, `src/fillet.rs:33`, and 7 more
  - s05D19, Raw `[f32; 3]`/`[f64; 2]` vector aliases & hand-rolled vector math alongside `foundation::vec`: `domains/game/crash-race/src/vec3.rs:3`, `domains/game/game-runtime/src/physics.rs:37`, `domains/game/game-runtime/src/play/gpu/mod.rs:22`, `play/jewel.rs:25`, `domains/game/crash-race/src/track.rs:108-121`
  - s06D03, 3D math types (`Vec3`, `Mat3`, `Quat`, `Aabb`, `Transform`, `Plane`) and ad-hoc array algebra: `core/foundation/src/vec.rs`, `core/foundation/src/mat.rs`, `core/foundation/src/quat.rs`, `core/foundation/src/aabb.rs`, `core/foundation/src/transform.rs`, `core/foundation/src/intersect.rs`, `domains/physics/crash-sim-core/src/vec3.rs:3`, `domains/physics/destruction/src/voronoi.rs:8`, `domains/physics/rigid-body/src/lib.rs:144-777`, `domains/physics/soft-body/src/math.rs:11-31`, `domains/physics/soft-body/src/spatial_hash.rs:5-31`, `domains/physics/destruction/src/convex_plane_slice.rs:35-112, 147, 413`, and 19 more
  - s07D09, 3D vector, AABB, and ray-AABB intersection types: `core/foundation/src/vec.rs`, `core/foundation/src/aabb.rs`, `core/foundation/src/intersect.rs`, `domains/render/render/src/ray_aabb.rs:21-200`, `domains/render/render/src/frustum.rs:181-235`, `domains/render/path-tracer/src/math.rs:74-230`, `domains/render/path-tracer/src/light_tree.rs:97-155`, `domains/render/adaptive-render/src/bounding_sphere.rs:36`

#### U22 Ray-box, ray-triangle and closest-point code

- **Standard:** `foundation::intersect` with an entry/exit interval helper
- **Rating:** value 3, effort S, risk low, rank 12. Keep both: no. Plan: none.
- **Differences and reason:** The same geometry is written in several domain crates with different handling of grazing rays and broken triangles. `foundation` has the tested version; only the full ray interval needs adding.
- **Also mentioned in:** s07
- **Implementations:**
  - s06D18, Ray-AABB intersection queries: `core/foundation/src/intersect.rs:108`, `domains/physics/rigid-body/src/query.rs:228-252`, `domains/physics/fluids/src/volume.rs:406-435`, `platform/bodies/src/cast.rs`
  - s08D26, Closest-point-on-triangle & ray-triangle intersection (`foundation::intersect` vs 3 domain crates): `core/foundation/src/intersect.rs:368-370`, `core/foundation/src/bvh.rs:543`, `domains/image/texture-author/src/bake.rs:405,416,454`, `domains/model/character-assets/src/garments.rs:823`, `domains/model/sculpting/src/tri_closest_point.rs:55`

#### U23 Cross-platform repeatable sin, exp and log

- **Standard:** One written policy: `libm` where results must match across systems
- **Rating:** value 3, effort M, risk med, rank 71. Keep both: partly. Plan: R18.
- **Differences and reason:** `bodies` has its own fast functions, `navigation` uses `libm`, `fluids` has a private `det_sin`, and some code uses the system library, which can differ between Windows and Linux. Keep the `bodies` versions if their speed is needed, but do it by stated choice.
- **Implementations:**
  - s03D18, Deterministic cross-CPU transcendental math (`bodies/src/math.rs` vs `libm` in `navigation`): `platform/bodies/src/math.rs:60-219`, `platform/game-physics/src/vehicle/engine.rs:6`, `platform/navigation/Cargo.toml:12`, `platform/navigation/src/build.rs:59`, `platform/navigation/src/query.rs:998`
  - s06D17, Cross-platform deterministic transcendental math (`libm` vs hand-rolled polynomial vs `std` `f64`): `domains/physics/crash-sim-core/src/cad/rail.rs`, `domains/physics/crash-sim-core/src/solver_m5.rs`, `domains/physics/crash-sim-core/src/structural.rs`, `domains/physics/crash-sim-core/src/structural_shell.rs`, `domains/physics/crash-sim-core/src/thin_shell.rs`, `domains/physics/crash-sim-core/src/vehicle.rs`, `crash-sim/Cargo.toml:9`, `crash-sim/tests/numerical_failure.rs`, `cad/fold.rs`, `domains/physics/fluids/src/levelset.rs:109-129`, `soft-body/src/solver.rs`, `destruction/src/settle.rs`

#### U24 Half-float conversion

- **Standard:** `foundation::f16` with the rounding from `studio-render`'s `aov_layout.rs`
- **Rating:** value 3, effort S, risk low, rank 13. Keep both: no. Plan: A01, N09.
- **Differences and reason:** `foundation/src/f16.rs:53` cuts off very small values although its doc promises round-to-nearest-even. The `studio-render` version is correct and has an exhaustive test. Fix the shared one, then delete the GPU copies.
- **Checked:** V17
- **Implementations:**
  - s02D15, IEEE-754 half-float (`f32` -> `f16`) encoding: `core/foundation/src/f16.rs:38`, `platform/gpu/src/scene/texture.rs:272`, `platform/gpu/src/clean_net.rs:80`, `platform/picture-blocks/src/light.rs:57`
  - s07D13, IEEE-754 `f16` (binary16) conversion: `domains/render/studio-render/src/aov_layout.rs:372-430`, `core/foundation/src/f16.rs:6-69`, `domains/render/path-tracer/src/env.rs:444`, `domains/render/render/src/gpu_pbr.rs:1630`

#### U25 Morton codes and Halton sequences

- **Standard:** One low-discrepancy module and one Morton helper
- **Rating:** value 2, effort S, risk low, rank 56. Keep both: no. Plan: none.
- **Differences and reason:** Two `radical_inverse` functions take the same two integers in opposite order (`halton_sequence.rs:138` and `low_discrepancy.rs:121`), which the compiler cannot catch. Results otherwise match.
- **Checked:** V27
- **Implementations:**
  - s07D08, Halton / Van der Corput radical inverse & TAA sub-pixel jitter: `domains/render/render/src/halton_sequence.rs:94-198`, `domains/render/render/src/taa.rs:19-40`, `domains/render/render/src/brdf.rs:94-105`, `domains/render/path-tracer/src/low_discrepancy.rs:126-163`
  - s07D10, 3D Morton Z-order codes: `domains/render/render/src/morton_tile.rs:82-125`, `core/adaptive-geom/src/cluster.rs:1488`

#### U26 Undo and redo stacks

- **Standard:** `foundation::undo::History` as the shared bounded stack
- **Rating:** value 3, effort L, risk med, rank 111. Keep both: partly. Plan: none.
- **Differences and reason:** Some stacks never limit memory and others drop the oldest entry with a slow `Vec::remove(0)` (`sculpting/src/mesh.rs:1114,1172`, `tx.rs:90,112`). Keep each domain's own change payload; share the limit, grouping and save-point logic.
- **Checked:** V58
- **Implementations:**
  - s01D19, Undo / redo history systems: `core/foundation/src/undo.rs:1-269`, `core/mesh-kernel/src/undo.rs:1-159`, `core/agent-api/src/lib.rs:180,241-382`
  - s02D07, Undo / redo command history: `core/foundation/src/undo.rs:33, 83`, `platform/timeline/src/edit.rs:389`, `platform/nodegraph/src/history.rs:14, 48`, `platform/editor-shell/src/layout_cmd.rs:100, 244-295`, `platform/ui/src/document.rs:357-375`, `platform/ui/src/edit.rs:92`
  - s04D08, Custom undo/history stack in `parametric-cad` vs `foundation::undo`: `domains/cad/parametric-cad/src/history.rs:9-817`, `core/foundation/src/undo.rs:34-269`
  - s08D30, Undo/redo history stacks (`sculpting` ×2, `texture-author`, `nle`, `code-editor` vs `core/foundation`): `core/foundation/src/undo.rs:1-60`, `core/mesh-kernel/src/undo.rs`, `domains/model/sculpting/src/mesh.rs:1096`, `domains/model/sculpting/src/mesh.rs:1154`, `domains/image/texture-author/src/mesh_paint.rs:200-307`, `domains/media/nle/src/timeline.rs:115-445`, `domains/dev/code-editor/src/edit.rs:109-425`
  - s09D09, Undo/redo history stacks across Studio & `agent-model`: `core/foundation/src/undo.rs`, `host/desktop-studio/src/document_undo.rs:167`, `host/desktop-studio/src/document_undo.rs:1171`, `host/desktop-studio/src/reflect_inspector.rs:219-243`, `host/desktop-studio/src/studio_shell/image_doc.rs:1154-1190`, `host/desktop-studio/src/studio_shell/interactive/paint.rs:84,280-303`, `host/desktop-studio/src/session.rs:167`, `host/desktop-studio/src/lib.rs:168`, `host/agent-model/src/tx.rs:51-140`, `host/studio/src/lib.rs`
  - s10D17, Workspace undo/redo history stacks: `host/desktop-studio/src/daw_workspace.rs:652`, `host/desktop-studio/src/image_import.rs:367`, `host/desktop-studio/src/level_io.rs:172`, `host/desktop-studio/src/cad_workspace.rs:50`, `host/desktop-studio/src/model_editor.rs:12`, `host/desktop-studio/src/document_undo.rs:154`

#### U27 Thread pools and background jobs

- **Standard:** `core/threads` for computation; one host job model
- **Rating:** value 4, effort M, risk med, rank 39. Keep both: partly. Plan: R23, R28, R31.
- **Differences and reason:** Some crates start threads for every call and ignore the shared limit, so work can crowd out the frame. `sph.rs` uses a barrier that could deadlock on a shared pool if moved without a redesign. Dedicated audio and pipe threads should stay. `pollster` is unused in `vector2d` and `raster`.
- **Checked:** V64
- **Implementations:**
  - s04D18, Parallel execution patterns (`threads::scope`, `Pool::parallel_reduce`, `std::thread::scope`): `domains/cad/cam/src/surfacing.rs:1010-1075,1327,1389`, `domains/geo/gis-core/src/terrain.rs:97-186`, `domains/eda/eda-pcb/tests/router_parallel.rs:400-416`, `domains/geo/gis-core/tests/proj_gdal_native.rs:588`
  - s05D10, Two background-thread spawning patterns (`threads::spawn_beside` vs `std::thread::spawn`): `domains/game/project-screen/src/previews.rs:343,347`, `domains/game/project-screen/src/librarian.rs:351,529`, `domains/game/material-screen/src/trial.rs:297`, `domains/game/level-screen/src/heights.rs:26`, `domains/game/game-editor/src/session.rs:1226`, `domains/game/game-editor/src/session/files.rs:121`, `domains/game/game-editor/src/session/navigation.rs:149`, `domains/game/game-editor/src/session/laid.rs:106`, `domains/game/game-runtime/src/world/crew.rs:96`, `domains/game/sound-screen/src/library.rs:81`, `domains/game/sound-screen/src/trial.rs:72`, `domains/game/words-screen/src/checker.rs:144`, and 3 more
  - s06D14, Parallel execution and worker-count sizing: `domains/physics/fluids/src/smoke.rs:457, 502, 658`, `domains/physics/fluids/src/harness.rs:268, 318`, `domains/physics/crash-sim-core/src/solver.rs:202`, `domains/physics/fluids/src/sph.rs:608`, `domains/physics/crash-sim/src/cli/tune.rs:293-300`, `domains/physics/crash-sim/tests/skidpad.rs:389`, `domains/physics/crash-sim-core/src/solver.rs:255`
  - s07D26, Multithreading & parallelism patterns: `path-tracer/src/color_pipeline.rs:150-158,278-286`, `path-tracer/src/studio.rs:1871`, `domains/sim/cfd/src/solver.rs:7,274-350`
  - s08D09, Parallel worker execution (`semantic-index/src/threads.rs` vs `core/threads`): `domains/dev/semantic-index/src/threads.rs:15`, `core/threads/src/lib.rs:1-30`
  - s09D11, Background job execution, thread spawning & phase enums: `core/threads/src/lib.rs:1-27`, `host/studio/src/settings.rs:226`, `host/studio/src/main.rs:36`, `host/desktop-studio/Cargo.toml:34`, `host/desktop-studio/src/background_jobs.rs:573,653`, `host/desktop-studio/src/debug_panel.rs:401`, `host/desktop-studio/src/live_script/engineering.rs:521`, `host/desktop-studio/src/dev_jobs/process.rs:36`, `host/studio/src/files.rs:71`, `host/studio/src/door.rs:137,295,318`, `host/desktop-studio/src/background_jobs.rs:49,59`, `host/desktop-studio/src/bridge_jobs.rs:39`, and 3 more
  - s10D16, Background worker execution and concurrency patterns: `host/desktop-studio/src/bridge_jobs.rs:1-30`, `host/desktop-studio/src/daw_io.rs`, `host/desktop-studio/src/daw_workspace/files.rs`, `host/desktop-studio/src/media_workspace.rs`, `host/desktop-studio/src/viewport.rs`, `host/desktop-studio/src/daw_io.rs:357-370`, `host/desktop-studio/src/daw_workspace/transport.rs:707-721`, `host/desktop-studio/src/media_delivery/deliver.rs:1931`, `host/desktop-studio/src/media_delivery/movie_sink.rs:778`
  - s13D11, Concurrency, thread pools & future blocking: `core/threads/src/lib.rs:1-30`, `domains/dev/semantic-index/src/threads.rs:15`, `host/desktop-studio/src/background_jobs.rs:485`, `platform/game-audio/src/stream.rs:546`, `platform/script-check/src/service.rs:205`, `platform/gpu/src/lib.rs`, `platform/gpu/src/clean_net.rs`, `platform/gpu/src/compute_rt.rs`, `platform/gpu/src/nedo_compute.rs`, `platform/gpu/src/presenter.rs`, `platform/gpu/src/ray_query.rs`, `platform/gpu/src/scene/renderer.rs`, and 1 more

#### U28 Lock-free rings and SIMD styles

- **Standard:** Keep both rings; write down one rule for fused multiply-add
- **Rating:** value 1, effort M, risk med, rank keep. Keep both: yes. Plan: none.
- **Differences and reason:** The two rings do different jobs: bulk audio samples against owned messages. The SIMD styles reflect exact-repeatability needs against speed needs. Nothing is gained by merging them now.
- **Implementations:**
  - s03D07, Lock-free SPSC ring buffers (`audio-device/src/ring.rs` vs `game-audio/src/queue.rs`): `platform/audio-device/src/ring.rs:13-385`, `platform/game-audio/src/queue.rs:15-190`
  - s03D24, Runtime SIMD dispatch and 8-wide vectorization (`bodies/src/simd.rs` vs `vfx/src/wide.rs` vs raw AVX2/FMA intrinsics): `platform/bodies/src/simd.rs:1-90,470,804`, `platform/vfx/src/wide.rs:28-40`, `platform/audio-device/src/fir_design.rs:391,522`, `platform/mediaio/src/clean_sums.rs:209`

#### U29 Logging, tracing and time formatting

- **Standard:** `core/profiler` for timing; choose one log sink; one UTC formatter
- **Rating:** value 3, effort M, risk low, rank 65. Keep both: no. Plan: R19, R46.
- **Differences and reason:** Corrected from the reports: `foundation::trace` is used only by `window_loop.rs` and one test, and `foundation::log` has no users outside its own example and tests. Most crates use `core/profiler`. Retire or connect the unused pair so that new code is not built on them.
- **Checked:** V75, V75
- **Implementations:**
  - s01D14, Span profiling, tracing, and micro-benchmarking: `core/profiler/src/lib.rs`, `core/profiler/src/on.rs`, `core/profiler/src/sums.rs`, `core/profiler/src/off.rs`, `core/foundation/src/trace.rs:1-198`, `core/foundation/src/bench.rs:1-19`, `core/asset-db/examples/asset_db_bench.rs`, `core/asset-db/examples/packed_graph_bench.rs`, `core/foundation/src/log.rs:1-82`, `core/foundation/tests/trace.rs`, `core/foundation/examples/frame_trace.rs`
  - s13D10, Logging, diagnostics & span profiling: `core/foundation/src/log.rs:6,25,57`, `core/foundation/tests/trace.rs:1`, `core/foundation/examples/frame_trace.rs:7`, `platform/gpu/tests/ray_query_sync.rs:22`, `platform/gpu/examples/mixed_geometry.rs:10`, `broadsword:crates/broadsword/src/pause.rs:118`, `platform/game-script/src/host.rs:238`, `host/agent-model/src/session.rs:91`, `host/desktop-studio/src/session.rs:1201`, `core/foundation/src/trace.rs:1-198`, `core/foundation/tests/trace.rs`, `examples/frame_trace.rs`, and 14 more
  - s13D16, Time, clocks & UTC calendar formatting: `broadsword:crates/broadsword/src/pause.rs:27-55`, `broadsword:crates/broadsword/build.rs:28-51`, `broadsword:crates/broadsword/src/job.rs:185`, `broadsword:crates/broadsword/src/task.rs:141`, `core/asset-db/src/cache.rs:1023`, `core/asset-db/src/lock.rs`, `core/asset-db/src/watcher.rs`, `core/asset-db/src/catalog/removed.rs`, `host/desktop-studio/src/sim_notebook.rs`, `host/desktop-studio/src/image_color_sheet_bridge.rs`, `host/desktop-studio/src/dev_diagnostics_bridge.rs`, `platform/window-input/src/linux/sdl3.rs:1085`, and 5 more

#### U30 Error style: typed errors or plain text

- **Standard:** One typed error per crate; plain text only at the screen or command line
- **Rating:** value 3, effort L, risk low, rank 108. Keep both: no. Plan: none.
- **Differences and reason:** Every slice reported this. By the s13 count, 761 files return text errors and 488 use typed ones, so callers and tests match on wording. It is a habit to change as files are touched, not one large project. Start with public functions whose callers already search error text.
- **Implementations:**
  - s01D25, Error-handling conventions across `core/`: `core/adaptive-geom/src/cluster.rs:31-52`, `core/asset-db/src/catalog.rs:913`, `catalog/gltf.rs`, `catalog/json.rs`, `core/agent-api/src/asset_gen/adapters/http.rs:457`, `core/reflect/src/command.rs:290,588`, `core/foundation/src/json.rs:9`, `core/mesh-kernel/src/undo.rs:11`, `core/scene/src/json.rs:31`, `core/foundation/src/flat_toml.rs:52`
  - s02D25, C-ABI handle tables, error-code polarity & Rust error styles: `platform/timeline/src/capi.rs:25-44`, `platform/nodegraph/src/capi.rs:22-45`, `platform/text/src/ffi.rs:10-45`, `platform/vector2d/src/ffi.rs:9-15`, `platform/editor-shell/src/plugin_abi.rs:6-15`
  - s03D25, Error-handling conventions across the 15 platform-runtime crates (per-module enums vs crate `Error` vs `Result<_, String>`): `platform/game-audio/src/error.rs:7`, `platform/game-physics/src/types.rs:610`, `platform/bodies/src/world.rs:164`, `platform/navigation/src/types.rs:216`, `platform/audio-device/src/backend.rs:224-235`, `platform/mediaio/src/clean_net.rs:60,123,223`, `platform/navigation/src/survey.rs:153`, `platform/game-net/src/key.rs:83-110`, `game-net/src/endpoint.rs:131,153`
  - s04D17, Competing error-handling styles across all 7 crates: `domains/geo/gis-core/src/osm.rs:30`, `domains/geo/gis-core/src/raster.rs:37`, `domains/geo/gis-core/src/terrain.rs:38,97,113,218`, `domains/cad/constraint-sketch/src/solve.rs:12`, `src/dof.rs:56`, `src/format.rs:17`
  - s05D17, Divergent error-handling conventions (typed error enums vs untyped `Result<_, String>`): `net/session.rs:115,219,229`, `net/confirm.rs:10`, `domains/game/game-editor/src/scene_doc.rs:55`, `domains/game/game-editor/src/level_edit.rs:65`, `domains/game/mind-screen/src/inspector.rs:58`, `game-editor/src/commands.rs:420`, `level-screen/src/heights.rs:80`
  - s06D16, Error handling conventions (`Result<_, String>` vs unified crate enums vs per-module enums): `domains/physics/rigid-body/src/lib.rs:28`, `domains/physics/fluids/src/harness.rs:14`, `domains/physics/soft-body/src/config.rs:9`
  - s07D29, Error-handling styles (`enum *Error` vs `Result<_, String>`) & crate lint config: `domains/render/path-tracer/src/usd_rt.rs:76,164,442,459,467,495,1013,1878,2271`, `domains/render/path-tracer/src/color_pipeline.rs:34,132`, `domains/render/path-tracer/src/cleaning.rs:78`, `domains/render/path-tracer/src/studio.rs:1985,2034`, `domains/render/render/src/mesh.rs:43`, `domains/sim/matrix-lang/src/plot.rs:28,121`, `domains/render/render/Cargo.toml:22-38`
  - s08D33, Error-handling styles (micro-enums vs crate-wide enum vs `Result<T, String>`): `domains/dev/code-editor/src/error.rs:4`, `domains/audio/audio-dsp/src/processor.rs:6`, `domains/audio/daw/src/project.rs:53`, `domains/dev/semantic-index/src/rust_project.rs:19`, `rust_workspace/rename.rs:169`, `domains/dev/debugger-profiler/src/dap.rs:35`, `domains/model/rigging-tools/src/sequence/format.rs:16`
  - s09D19, Fragmented error-handling styles (`String` vs 21 bespoke error types): `host/desktop-studio/src/orchard.rs:10`, `host/agent-model/src/error.rs:59`, `host/desktop-studio/src/agent_studio_tools.rs:171`, `crash_agent/mod.rs:49`, `studio_shell/image_doc.rs:66`, `studio_shell/script.rs:14`, `studio_shell/shell.rs:43`
  - s10D18, Error handling conventions (typed `enum *Error` vs `Result<T, String>`): `asset_gen/bridge.rs`, `asset_gen/import.rs`, `media_delivery/audio_mixdown.rs`, `crash_race_host/mod.rs`
  - s12D10, Rust error handling (`Error` enum vs `Result<_, String>` / `&'static str`): `broadsword:crates/broadsword/src/error.rs:58-174`, `tools/handlers.rs`, `sys/linux_memory.rs`, `job/teststep.rs`, `buildsrc/prepare_step.rs`, `broadsword:crates/broadsword/src/deprule.rs:30-79`
  - s13D09, Error handling conventions: `core/foundation/src/json.rs:9`, `core/foundation/src/flat_toml.rs:54`, `core/foundation/src/serial.rs:24`, `host/desktop-studio/src/bridge_support.rs:479`, `broadsword:crates/broadsword/src/error.rs:6`, `broadsword:crates/broadsword/src/error.rs`, `buildsrc/prepare_step.rs:12`, `sys/linux_memory.rs:11`

#### U31 Test temp folders and shared test helpers

- **Standard:** One test-support `ScratchDir` that honours `FORGE_SCRATCH_DIR`
- **Rating:** value 3, effort M, risk low, rank 66. Keep both: no. Plan: R27.
- **Differences and reason:** More than 120 copies. Some use only the process id and can collide or delete each other's files; some leave folders behind. Nine test files repeat a `crash-sim` lookup with a stale fallback name. `crash-sim-io/src/replay.rs:189,214` uses a weaker temp path than the safe helper in the same file.
- **Checked:** V22, V73
- **Implementations:**
  - s01D26, Test temporary-directory RAII guards: `core/foundation/tests/plugin.rs:34`, `core/foundation/tests/dynlib.rs:10`, `core/foundation/tests/native.rs:22`, `core/foundation/tests/file_id.rs:8`, `core/foundation/src/plugin.rs:473`, `core/asset-db/tests/asset_db.rs:13`, `core/asset-db/tests/watcher_cache.rs:18`, `core/asset-db/tests/store_audit.rs:13`, `core/asset-db/tests/codec_adversarial.rs:10`, `core/asset-db/tests/refresh.rs:48`, `core/agent-api/tests/asset_gen_adapters.rs:242`, `core/agent-api/tests/asset_gen_config.rs:19`, and 1 more
  - s04D21, Test `TempDir` RAII wrappers & `provenance.txt`/`expected.tsv` oracle parsers: `domains/geo/gis-core/tests/contours_and_vector_export.rs:18`, `domains/geo/gis-core/tests/facade_real.rs:11`, `domains/geo/gis-core/tests/proj_gdal_native.rs:19`, `domains/geo/gis-core/tests/scaled_elevation.rs:12`, `domains/geo/gis-core/tests/tiled_raster_and_terrain.rs:15`, `domains/geo/gis-core/src/proj_native.rs:1012`, `domains/cad/brep-kernel/tests/occt_native.rs:484`, `domains/cad/brep-kernel/tests/provenance.rs:229`, `domains/eda/eda-pcb/tests/gerber_verifier.rs:689`, `domains/cad/cam/tests/toolpath_and_backplot.rs:351`, `domains/cad/brep-kernel/src/fixtures.rs:157-390`, `domains/cad/parametric-cad/tests/support/oracle.rs:113-330`, and 1 more
  - s05D20, 25+ copy-pasted test temp-dir structs & repeated screenshot/pixel-diff helpers: `decal-screen/tests/screen.rs:13`, `effect-screen/tests/screen.rs:17`, `graph-screen/tests/screen.rs:14`, `level-screen/tests/common/mod.rs:7`, `material-screen/tests/screen.rs:14`, `menu-screen/tests/screen.rs:37`, `mind-screen/tests/screen.rs:12`, `project-screen/tests/common/mod.rs:14`, `script-screen/tests/screen.rs:17`, `sequence-screen/tests/screen.rs:20`, `sound-screen/tests/screen.rs:24`, `words-screen/tests/screen.rs:14`, and 6 more
  - s06D15, Temporary file / directory creation and cleanup (with an in-file security inconsistency): `domains/physics/crash-sim-io/src/replay.rs:486-525`, `domains/physics/crash-sim-io/src/replay.rs:577-583`, `domains/physics/destruction/src/config.rs:278-292`, `domains/physics/fluids/src/harness.rs:351-430`, `domains/physics/crash-sim/tests/run_tmp/mod.rs:4`, `tests/tmp_guard.rs`, `crash-sim-io/tests/codec_replay.rs:122`, `soft-body/tests/character_physics.rs:1205`
  - s09D21, Duplicated test & benchmark harnesses (79 temp guards, MCP clients, RSS FFI, PNGs): `host/desktop-studio/tests/scratch/mod.rs:8`, `tests/agent/path_requests.rs:30`, `tests/project/document_undo.rs:34`, `tests/live/live_eda_thermal.rs:31`, `tests/ui/bridge_jobs.rs:29`, `host/studio/tests/again.rs`, `host/studio/tests/agents.rs`, `host/studio/tests/studio.rs`, `host/studio/tests/window.rs`, `host/desktop-studio/tests/agent_protocol/client.rs:104`, `host/desktop-studio/tests/agent/agent_journey_e2e.rs:144`, `host/agent-model/tests/common/mod.rs:76`, and 10 more
  - s10D21, Test scratch/temp-directory RAII guards and 9× copy-pasted `crash_sim_bin()` binary locators: `tests/art/asset_gen_bridge.rs:27`, `tests/art/asset_lineage_bridge.rs:23`, `tests/art/flagship_material_journey.rs:50`, `tests/art/image_import.rs:26`, `tests/cad/cad_assembly_bom_bridge.rs:25`, `tests/cad/cad_authoring.rs:17`, `tests/media/media_delivery_4k.rs:550`, `asset_gen/studio.rs:751`, `host/desktop-studio/tests/game/timed_lap.rs:12`, `host/desktop-studio/tests/game/race_cli_evidence.rs:75`
  - s13D17, Test scratch/temp directories & golden-image comparison helpers: `host/desktop-studio/tests/scratch/mod.rs:8`, `core/foundation/src/file_bytes.rs:304`, `core/foundation/src/plugin.rs:473`, `core/foundation/tests/dynlib.rs`, `core/foundation/tests/file_id.rs`, `core/foundation/tests/native.rs`, `core/foundation/tests/plugin.rs`, `core/asset-db/tests/asset_db.rs`, `core/asset-db/tests/store_audit.rs`, `core/asset-db/tests/watcher_cache.rs`, `domains/audio/daw/tests/flac_export.rs`, `domains/audio/daw/tests/media_take.rs`, and 18 more

#### U32 Benchmark timing helpers

- **Standard:** An extended `foundation::bench`
- **Rating:** value 1, effort M, risk low, rank 124. Keep both: no. Plan: none.
- **Differences and reason:** Each benchmark does its own warm-up and medians. Worth doing only when a benchmark is being edited.
- **Implementations:**
  - s03D26, Micro-benchmark timing harnesses (`core/foundation/src/bench.rs` unused across 15+ ad-hoc `Instant::now()` benchmarks): `core/foundation/src/bench.rs:5-19`, `platform/audio-device/examples/bench_audio_device.rs:43`, `platform/game-audio/examples/bench_128_voices.rs`, `platform/game-audio/examples/bench_128_headphones.rs`, `platform/game-audio/examples/bench_convolver.rs`, `platform/game-audio/examples/bench_decode_stream.rs`, `platform/mediaio/examples/enhance_bench.rs:173`, `platform/bodies/examples/add_bench.rs`, `platform/bodies/examples/collide_bench.rs`, `platform/bodies/examples/hull_bench.rs`, `platform/bodies/examples/joint_bench.rs`, `platform/bodies/examples/search_bench.rs`, and 12 more
  - s06D19, Performance benchmark harnesses and duplicated test infrastructure helpers: `core/foundation/src/bench.rs:1-19`, `crash-sim-core/examples/bench_parallel_solver.rs`, `crash-sim-core/examples/crash_sim_perf_bench.rs`, `crash-sim/examples/bench.rs`, `crash-sim/examples/pipeline_bench.rs`, `crash-sim/examples/profile_step.rs`, `fluids/examples/fluids_perf_bench.rs`, `soft-body/examples/soft_body_perf_bench.rs`, `soft-body/examples/nedo_sb_bench.rs`, `crash-sim-core/examples/bench_parallel_solver.rs:13-45`, `domains/physics/crash-sim/tests/vehicle_alloc.rs:12-40`, `domains/physics/crash-sim/tests/integrate_alloc.rs:14-42`, and 2 more

#### U33 Starting and stopping child programs

- **Standard:** `code-editor/src/supervisor.rs`, moved to a lower layer
- **Rating:** value 4, effort M, risk med, rank 40. Keep both: no. Plan: none.
- **Differences and reason:** The supervisor stops the whole process tree. `lldb_dap.rs` stops only the direct child, so a debugged program can be left running. The two asset adapters also limit output at different times. Move the safe one down and use it everywhere.
- **Implementations:**
  - s01D23, Subprocess JSON-RPC runner, bounded pipe readers, and mock PNG encoder in `core/agent-api`: `core/agent-api/src/asset_gen/adapters/diffusers.rs:577-760,1195-1215`, `core/agent-api/src/asset_gen/adapters/onnx_trt.rs:559-770,1368-1455`, `core/agent-api/src/asset_gen/provider.rs:841-892`
  - s08D10, Child process spawning, stdio readers & process-tree containment: `domains/dev/code-editor/src/supervisor.rs:64-650`, `domains/dev/debugger-profiler/src/lldb_dap.rs:440-540,1183,1387`

#### U34 Loading shared libraries

- **Standard:** `foundation::dynlib`
- **Rating:** value 3, effort S, risk low, rank 14. Keep both: partly. Plan: none.
- **Differences and reason:** `editor-shell/src/plugin_dll.rs` repeats the unsafe loader with weaker Windows path handling, only to avoid depending on `foundation`, which itself has no dependencies. Share the loader. The in-process and separate-process plugin designs are different on purpose; leave them.
- **Checked:** V71
- **Implementations:**
  - s02D08, Dynamic library loader (`dlopen`/`LoadLibraryExW`) & plugin ABI: `core/foundation/src/dynlib.rs:64`, `platform/color/src/ocio_native.rs:364-412`, `platform/window-input/src/linux/sdl3.rs:11, 569, 672`, `sdl3/discovery.rs:3, 72`, `platform/editor-shell/src/plugin_dll.rs:1-640`, `core/foundation/src/plugin.rs:8-368`, `platform/editor-shell/src/plugin_abi.rs:1-45`, `platform/editor-shell/src/plugin.rs:1-60`
  - s13D14, Dynamic library loading (`dynlib` vs raw OS FFI): `core/foundation/src/dynlib.rs:55,584,610`, `core/foundation/src/plugin.rs:151`, `core/scene/src/usd_backend.rs:747,975`, `domains/audio/audio-dsp/src/plugin.rs:912`, `platform/window-input/src/linux/sdl3.rs:10`, `platform/editor-shell/src/plugin_dll.rs:75-80,237,386-388,514`

#### U35 Command-line parsing and the `iwN` script helpers

- **Standard:** A small `foundation::cli`; one `iw_script_common` module
- **Rating:** value 2, effort S, risk low, rank 57. Keep both: no. Plan: none.
- **Differences and reason:** The `iw5` and `iw6` number parsers are identical and output-folder helpers differ only by name. The wider command-line helper is optional for programs with one or two flags.
- **Checked:** V37
- **Implementations:**
  - s10D19, IW5–IW8 `--script` verb argument parsing and artifact-directory plumbing: `host/desktop-studio/src/iw5_script.rs:54-69`, `host/desktop-studio/src/iw6_script.rs:117-136`, `host/desktop-studio/src/iw8_script.rs:98-108`, `host/desktop-studio/src/iw6_script.rs:464-495`, `host/desktop-studio/src/iw7_script.rs:195-226`, `host/desktop-studio/src/iw8_script.rs:130-154`
  - s13D21, CLI argument parsing: `broadsword:crates/broadsword/src/lib.rs:169`, `host/desktop-studio/src/main.rs:83`, `host/agent-model/src/main.rs:4`, `domains/game/crash-race/src/bin/crash_shell.rs:7`, `domains/game/game-runtime/src/bin/broadsword_game.rs:22`, `domains/physics/crash-sim/src/main.rs:106`, `domains/physics/rigid-body/src/bin/replay_probe.rs:17`, `domains/render/studio-render/src/bin/studio_render.rs:733`, `domains/image/texture-author/src/bin/author_character_textures.rs:25`, `domains/model/character-assets/src/bin/character_assets.rs:22`, `broadsword:crates/broadsword-ui/src/main.rs:206`, `host/studio/src/main.rs:40`, and 3 more

#### U36 Racing command-line programs

- **Standard:** Shared `crash_race_host` runner
- **Rating:** value 3, effort M, risk low, rank 67. Keep both: no. Plan: none.
- **Differences and reason:** `heat`, `pass`, `sprint` and `derby` repeat about 1,500 lines of car loading and setup. Only start positions and the win rule differ.
- **Implementations:**
  - s09D12, Four copy-pasted crash-race CLI binaries vs `crash-race-cli`: `host/desktop-studio/src/bin/heat.rs:1-599`, `host/desktop-studio/src/bin/pass.rs:1-542`, `host/desktop-studio/src/bin/sprint.rs:1-528`, `host/desktop-studio/src/bin/derby.rs:1-504`, `host/desktop-studio/src/bin/crash_race_cli.rs:1-36`

#### U37 MCP servers

- **Standard:** `core/agent-api/src/mcp_server.rs`
- **Rating:** value 4, effort M, risk med, rank 41. Keep both: partly. Plan: none.
- **Differences and reason:** Three more servers were written by hand in the hosts. They disagree with the protocol: `crash_agent/rpc.rs` refuses `ping` before `initialize`. Extend the shared server with policy errors and structured results first. Broadsword's own server stays separate because it is another repo.
- **Checked:** V44
- **Implementations:**
  - s01D28, MCP stdio JSON-RPC server framing and dispatch loop: `core/agent-api/src/mcp.rs:1-89`, `core/agent-api/src/mcp_server.rs:1-268`, `host/agent-model/src/mcp.rs:1-994`, `host/agent-model/src/workflow_mcp.rs`, `broadsword:crates/broadsword/src/mcp.rs:1-2190`
  - s09D02, MCP / JSON-RPC 2.0 stdio servers: `core/agent-api/src/mcp_server.rs:62`, `host/studio/src/agents.rs:21,205`, `host/desktop-studio/src/agent_stdio.rs:295,349-560`, `host/agent-model/src/mcp.rs:369,405-520,930-994`, `host/desktop-studio/src/crash_agent/rpc.rs:15,53,82-320`, `crash_agent/mod.rs:41-46`, `crash_agent/mod.rs:24`, `host/studio/src/door.rs:108`, `door/pipe.rs`, `door/socket.rs`

#### U38 Message framing for language servers and debuggers

- **Standard:** The decoder in `code-editor/src/lsp.rs`, moved to `foundation`
- **Rating:** value 3, effort S, risk low, rank 15. Keep both: no. Plan: none.
- **Differences and reason:** The debugger copies in `dap.rs` have no size limit or duplicate-header check. The language-server version has both.
- **Checked:** V55
- **Implementations:**
  - s08D03, Content-Length JSON-RPC wire framing (LSP / DAP): `domains/dev/code-editor/src/lsp.rs:98-185`, `domains/dev/debugger-profiler/src/dap.rs:29-64`, `domains/dev/debugger-profiler/src/dap.rs:156-222`

### Colour, images and rendering

#### U39 sRGB and brightness conversion

- **Standard:** `platform/color/src/linear.rs`
- **Rating:** value 4, effort S, risk low, rank 3. Keep both: no. Plan: RW2, N04.
- **Differences and reason:** More than 15 copies round and clamp differently, so the same colour can differ by one step between tools. The shared version is exact and fast. Expect a few one-step changes in reference images. `platform/gpu/src/scene/impostor.rs` uses a deliberate approximation; label it or replace it.
- **Implementations:**
  - s02D14, sRGB/linear transfer, WCAG contrast, HSV, hex & Kelvin color math: `platform/color/src/linear.rs:10-120`, `platform/color/src/wcag_contrast.rs:144-220`, `platform/color/src/hsv_hsl.rs:168-410`, `platform/color/src/cct_estimate.rs:1-55`, `platform/color/src/wcag_contrast.rs:144,180`, `platform/color/src/delta_e.rs:340`, `platform/ui/src/theme.rs:206-220`, `platform/ui/src/controls/color.rs:33-115`, `platform/gpu/src/rt_types.rs:2228`, `platform/gpu/src/compute_rt.rs:3191`, `platform/gpu/src/scene/texture.rs:255,263`, `platform/gpu/src/scene/bounce/shape.rs:147`, and 2 more
  - s03D12, sRGB transfer functions and PSNR image-quality metrics (`mediaio` vs `platform/color` and render/image domains): `platform/mediaio/src/visual_eval.rs:60-78`, `platform/color/src/linear.rs:10-115`, `domains/render/render/src/color.rs:7-25`, `domains/render/path-tracer/src/texture.rs:38-45`, `domains/render/path-tracer/src/cpu_rt.rs:1156`, `domains/render/path-tracer/src/math.rs:273`, `domains/image/texture-author/src/mipmap.rs:230-242`, `platform/mediaio/src/image.rs:75-145`, `platform/mediaio/src/visual_eval.rs:495-565`
  - s07D05, sRGB transfer functions (`srgb_to_linear` / `linear_to_srgb`): `platform/color/src/linear.rs:10-115`, `domains/render/path-tracer/src/texture.rs:38-46`, `domains/render/path-tracer/src/color_pipeline.rs:180,256,302`, `domains/render/render/src/color.rs:7-32`, `domains/render/render/shaders/pbr.wgsl:362`, `domains/render/path-tracer/src/math.rs:273`, `domains/render/path-tracer/src/cpu_rt.rs:1156-1172`, `domains/render/path-tracer/examples/cleaning.rs:430,642`, `platform/mediaio/src/visual_eval.rs:60,70`
  - s08D12, sRGB <-> Linear transfer functions & Rec.709 luminance: `platform/color/src/linear.rs:10-81`, `compositor/src/video_pipeline.rs:20`, `motion-graphics/src/composite.rs`, `motion-graphics/src/motion_blur.rs`, `motion-graphics/src/title/render.rs`, `nle/src/cache.rs`, `nle/src/movie.rs`, `nle/src/preview.rs`, `domains/image/texture-author/src/layers.rs:239`, `domains/image/texture-author/src/mipmap.rs:230,242`, `domains/image/texture-author/src/character_maps.rs:114`, `domains/image/texture-author/src/bc1_block.rs:14`, and 4 more
  - s10D08, sRGB <-> linear transfer function conversions: `host/desktop-studio/src/image_color_sheet_bridge.rs:36`, `host/desktop-studio/src/media_mograph_bridge.rs:16`, `host/desktop-studio/src/compositing/source.rs:2`, `host/desktop-studio/src/compositing.rs:12`, `host/desktop-studio/src/media_workspace.rs:31`, `host/desktop-studio/src/image_import.rs:1124-1131`, `host/desktop-studio/src/sculpt_path_tracer_bridge.rs:1029-1047`

#### U40 White balance and 3D colour tables

- **Standard:** `platform/color`
- **Rating:** value 3, effort M, risk low, rank 68. Keep both: no. Plan: N04.
- **Differences and reason:** `compositor` already depends on `platform/color` but rewrites the same colour-temperature maths and has two `.cube` readers. Move the stricter `lut3d.rs` parser and the better interpolation down, then delete the local copies.
- **Implementations:**
  - s08D13, CCT estimation & Chromatic Adaptation (`compositor` vs `platform/color`): `platform/color/src/cct_estimate.rs`, `compositor/src/white_balance.rs`
  - s08D14, 3D LUT `.cube` parsing & trilinear/tetrahedral interpolation: `domains/media/compositor/src/grade.rs:134-260`, `platform/color/src/ocio.rs:51`, `platform/color/src/ocio_lut.rs:24`

#### U41 Tone mapping

- **Standard:** `platform/color`: ACES through OCIO and one Khronos Neutral
- **Rating:** value 4, effort M, risk med, rank 42. Keep both: no. Plan: N04.
- **Differences and reason:** The name "ACES fitted" means two different curves: Narkowicz in `render/src/color.rs:145` and Hill in `path-tracer/src/studio.rs:305`. The same scene looks different by renderer. Give them distinct names at once; choose the final look with Lazlo, because pictures will change.
- **Checked:** V21
- **Implementations:**
  - s07D06, Display tone mapping (Khronos PBR Neutral & conflicting ACES fits): `domains/render/render/src/color.rs:38-156`, `domains/render/render/shaders/pbr.wgsl:343`, `domains/render/path-tracer/src/studio.rs:267-360`, `domains/render/path-tracer/src/cpu_rt.rs:1175`, `domains/render/path-tracer/src/color_pipeline.rs:20-210`, `platform/color/src/ocio_lut.rs`

#### U42 Blend modes, blur, mipmaps and morphology

- **Standard:** Shared blend maths in `platform/color`; one Gaussian kernel in `compositor`
- **Rating:** value 2, effort M, risk med, rank 100. Keep both: partly. Plan: R03, R08.
- **Differences and reason:** `gaussian_kernel_1d` is present twice in `compositor` and can be merged at once. Blend functions differ by alpha and HDR rules, so share only the matching ones and keep the 8-bit brush path.
- **Checked:** V56
- **Implementations:**
  - s02D18, 2D sRGB-aware mipmap downsampling: `platform/picture-blocks/src/pack.rs:362-430`, `platform/gpu/src/scene/texture.rs:178-252`
  - s08D16, Separable Gaussian blur & grayscale morphology (`compositor` vs `raster`): `domains/media/compositor/src/image.rs:418,596`, `domains/media/compositor/src/matte.rs:500,515`, `domains/media/compositor/src/matte.rs:412-455`, `domains/image/raster/src/morphology.rs:345-440`
  - s08D18, Porter-Duff & Photoshop blend modes across `domains/image/` and `domains/media/`: `domains/image/raster/src/blend.rs:87`, `domains/image/raster/src/layer.rs:16`, `domains/image/raster/shaders/composite.wgsl:50`, `domains/image/texture-author/src/layers.rs:8,223`, `domains/media/compositor/src/image.rs:45,364`, `domains/media/motion-graphics/src/composite.rs:98,149`, `domains/image/brush-engine/src/tiles.rs:1402`, `brush-engine/src/dab.rs`

#### U43 Heat-map colours and plot drawing

- **Standard:** `bridge_support::PlotCanvas` and one colour-map module
- **Rating:** value 2, effort M, risk low, rank 96. Keep both: no. Plan: none.
- **Differences and reason:** Three identical `INFERNO_STOPS` tables and a different ramp in `sim_suite_panel.rs`, so the same temperature can appear in different colours. Ten files carry their own small canvas.
- **Checked:** V72
- **Implementations:**
  - s10D06, 2D diagnostic plot / software raster canvas: `host/desktop-studio/src/bridge_support.rs:1751`, `host/desktop-studio/src/audio_spectral_bridge.rs`, `host/desktop-studio/src/control_sim_bridge.rs:1066`, `host/desktop-studio/src/crash_race_bridge.rs:1871`, `host/desktop-studio/src/dcc_lod_bridge.rs:1655`, `host/desktop-studio/src/destruction_fracture_bridge.rs:1322`, `host/desktop-studio/src/sim_suite_panel.rs:1095`, `host/desktop-studio/src/crash_telemetry_bridge.rs`, `host/desktop-studio/src/geo_terrain_bridge.rs`, `host/desktop-studio/src/viewport.rs:697`
  - s10D07, Scientific colormaps (`INFERNO` / thermal / CFD ramps) and 2D bilinear grid sampling: `host/desktop-studio/src/cad_fem_bridge.rs:1366,1380`, `host/desktop-studio/src/eda_cad_thermal_bridge.rs:2212,2225`, `host/desktop-studio/src/sim_field_bridge.rs:177`, `host/desktop-studio/src/fluid_sim_bridge.rs:1866,1891,1902`, `host/desktop-studio/src/sim_suite_panel.rs:1055,1066,1077`, `host/desktop-studio/src/viewport/fem_view.rs:4`, `host/desktop-studio/src/fluid_sim_bridge.rs:1848`, `host/desktop-studio/src/sim_field_bridge.rs:319`, `host/desktop-studio/src/sim_suite_panel.rs:1033`, `host/desktop-studio/src/geo_terrain_bridge.rs:2013`

#### U44 PNG, JPEG and PPM reading and writing

- **Standard:** `platform/mediaio`
- **Rating:** value 4, effort L, risk med, rank 92. Keep both: no. Plan: R12, R15, R16, R27, R60.
- **Differences and reason:** `mediaio` applies size limits on every decode; direct users of `image` and `png` do not get them automatically. Add what callers lack (row-by-row writing, colour tags, BMP, TGA), then move them. Corrected: `vector2d` does not have its own PNG decoder, as s13 said; it checks headers and then calls `mediaio`.
- **Checked:** V76
- **Implementations:**
  - s02D16, PNG encoding/decoding & PPM P6 writers: `platform/mediaio/src/png.rs:99-330`, `platform/vector2d/src/png.rs:70-185`, `platform/ui/src/input.rs:80`, `platform/ui/src/software.rs:53`, `platform/ui/Cargo.toml:15`, `platform/gpu/src/reference.rs:224`, `platform/text/src/image.rs:167`, `platform/vector2d/examples/svgcheck.rs:108`, `platform/mediaio/examples/mediacheck.rs:83`, `domains/eda/eda-pcb/src/gerber_verifier.rs:267`
  - s03D01, Image decode, encode, and resize (`mediaio` direct codecs vs `image` crate in `model-import`): `platform/mediaio/Cargo.toml:11-16`, `platform/mediaio/src/png.rs:99,193,323`, `platform/mediaio/src/jpeg.rs`, `platform/mediaio/src/exr.rs`, `platform/mediaio/src/upscale.rs`, `platform/mediaio/src/tiled.rs`, `platform/model-import/Cargo.toml:10`, `platform/model-import/src/picture.rs:6-9,104-106,275`
  - s05D12, Multiple image decoding pipelines (`image` crate + hand-rolled DDS vs `mediaio` / `picture-blocks`): `domains/game/project-screen/src/pictures.rs:9-16,89-161,244-252`, `domains/game/project-screen/tests/pictures.rs:6,202,512`, `domains/game/game-runtime/src/manifest.rs:16-18,484`, `domains/game/game-runtime/src/world/far.rs:14-16,542`, `domains/game/game-editor/src/heights.rs:14,72,346`, `domains/game/project-screen/src/shelf.rs:16-18`, `domains/game/project-screen/tests/common/large.rs:6,44`
  - s07D12, PNG/JPEG image I/O and hand-written PPM P6 encoders: `tests/dcc_cli_usd.rs:7`, `domains/render/studio-render/src/lib.rs:1267`, `domains/render/studio-render/tests/studio_render.rs:7,46`, `studio-render/Cargo.toml:14`, `domains/render/render/Cargo.toml:17`, `domains/render/render/tests/khronos.rs:26`, `render/src/framebuffer.rs:194`, `path-tracer/src/math.rs:284`, `path-tracer/examples/tracing.rs:541`, `gpu/src/reference.rs:224`, `color/src/service.rs:1117`, `timeline/src/export.rs:153`, and 3 more
  - s08D11, PNG encoding & decoding (`png` crate in `texture-author` vs `platform/mediaio`): `domains/image/texture-author/src/export.rs:51,83-90,248-262`, `domains/image/texture-author/Cargo.toml:10`, `platform/mediaio/src/png.rs:99,147,193,323`, `domains/media/compositor/src/image.rs:613-624`, `domains/media/motion-graphics/tests/stream_title.rs:7`
  - s10D14, PNG decoding to RGBA8 over `mediaio::png`: `platform/mediaio/src/png.rs:323`, `host/desktop-studio/src/dcc_lookdev.rs:19`, `host/desktop-studio/src/asset_gen/bridge.rs:549-580`, `host/desktop-studio/src/asset_live_sync.rs:77-89`, `host/desktop-studio/src/image_import.rs:1322-1350`, `host/desktop-studio/src/compositing/source.rs:11`
  - s13D18, PNG image encoding & decoding: `domains/image/texture-author/src/export.rs:83,248`, `domains/render/studio-render/src/lib.rs:1267`, `host/studio/examples/ui_yardstick/pictures.rs:133`, `platform/model-import/src/picture.rs:106`, `domains/render/render/tests/khronos.rs:26`, `platform/vector2d/src/png.rs:161`, `domains/media/compositor/src/image.rs:613,623`, `core/agent-api/src/asset_gen/provider.rs:894`

#### U45 Image buffers, picture comparison and GPU readback

- **Standard:** `mediaio::visual_eval` for comparison; `gpu` `FrameReadback` for readback
- **Rating:** value 2, effort M, risk low, rank 97. Keep both: no. Plan: R28, R58, N09.
- **Differences and reason:** Comparison helpers disagree on whether alpha counts and what a size mismatch means. Readback padding code is repeated. Keep buffer types whose alpha rule really differs.
- **Checked:** V63
- **Implementations:**
  - s02D17, CPU RGBA image buffers & max-channel pixel diff helpers: `platform/text/src/image.rs:29`, `platform/vector2d/src/image.rs:9`, `platform/editor-shell/src/paint.rs:9`, `platform/ui/src/software.rs:19`, `platform/nodegraph/src/value.rs:16`, `platform/gpu/src/scene/capture.rs:11`, `platform/text/src/image.rs:116`, `platform/vector2d/src/image.rs:106`, `platform/gpu/src/reference.rs:209`
  - s02D24, GPU texture readback & `COPY_BYTES_PER_ROW_ALIGNMENT` boilerplate: `platform/gpu/src/presenter.rs:725-775`, `platform/gpu/src/lib.rs:1619-1690`, `platform/gpu/src/scene/capture.rs:94-175`, `platform/gpu/src/scene/surroundings.rs:706-740`, `platform/gpu/src/scene/wide.rs:512-540`, `platform/ui/src/gpu_output.rs:224-260`, `platform/vector2d/Cargo.toml:12`
  - s07D14, Golden-image comparison & visual diff harnesses: `domains/render/render/tests/common/mod.rs:15`, `domains/render/render/tests/golden.rs:38`, `domains/render/render/tests/replay.rs:402`, `domains/render/render/src/post.rs:329-374`, `domains/render/path-tracer/src/integrator.rs:525`, `path-tracer/src/color_pipeline.rs:409`, `domains/render/path-tracer/src/studio.rs:2029`, `domains/render/studio-render/src/lib.rs:1673`, `domains/render/path-tracer/tests/film/judge.rs:1-200`

#### U46 glTF reading and writing

- **Standard:** `core/scene/src/gltf.rs` plus one GLB writer
- **Rating:** value 4, effort M, risk med, rank 43. Keep both: no. Plan: R14, R15, R43.
- **Differences and reason:** `domains/render/render` is the last user of the outside `gltf` crate. Moving it to the in-house reader finishes plan row R14.
- **Implementations:**
  - s01D10, glTF 2.0 / GLB parsing, inspection, and export: `core/scene/src/gltf.rs:1-2666`, `core/scene/src/gltf_packed.rs`, `core/scene/src/gltf_write.rs`, `core/live-link/src/studio_bridges.rs:864-1683`, `core/live-link/src/studio_bridges/glb.rs:1-193`, `core/asset-db/src/catalog/gltf.rs:1-303`, `core/live-link/src/level_document/assets.rs:376`, `core/agent-api/src/asset_gen/provider.rs:937-955`, `domains/physics/crash-sim-io/src/gltf_export.rs`
  - s03D22, glTF / GLB container reading and writing (`model-import` vs `core/scene` vs `domains/render/render` vs Python `make_models.py`): `platform/model-import/src/glb.rs:27-80`, `platform/model-import/src/gltf.rs:100-170`, `core/scene/src/gltf.rs:1963-2315`, `platform/model-import/Cargo.toml:11`, `domains/render/render/Cargo.toml`, `platform/game-script/examples/key_and_door/make_models.py:259`
  - s07D11, glTF 2.0 loading (`gltf` external crate vs in-house `core/scene::gltf`): `domains/render/render/src/gltf_load.rs:50-253`, `domains/render/render/Cargo.toml:16-17`, `domains/render/path-tracer/src/usd_rt.rs:35,1394`, `core/scene/src/gltf.rs`, `platform/model-import/src/gltf.rs:8`

#### U47 USD backends and exporters

- **Standard:** Keep, behind the one `UsdBackend` interface
- **Rating:** value 2, effort L, risk high, rank keep. Keep both: yes. Plan: R24, R25, N07, N08.
- **Differences and reason:** The small reader, the Rust library and the Pixar library serve different needs until the plan's parity checks are met. The `agent-model` exporter can join `core/scene` later.
- **Implementations:**
  - s01D11, OpenUSD / USDA readers and backends: `core/scene/src/usd.rs:1-580`, `core/scene/src/usd_write.rs`, `core/scene/src/openusd_bridge.rs:1-2044`, `core/scene/src/usd_backend.rs:1-2049`
  - s09D14, Parallel USDA/USDZ exporters (`agent-model` vs `core/scene`): `host/agent-model/src/usd.rs:1-540`, `core/scene/src/usd_write.rs:55`, `core/scene/src/openusd_bridge.rs:497,506`

#### U48 Ray-tracing trees and CPU path tracers

- **Standard:** `path-tracer` `Tree`; retire `bvh.rs`; specialised core trees stay
- **Rating:** value 3, effort L, risk med, rank 112. Keep both: partly. Plan: B01, R26.
- **Differences and reason:** `path-tracer` has two tree builders and three scene models. The newer tree is wider and supports instances. Keep one simple path as a reference if tests use it that way.
- **Implementations:**
  - s01D15, Triangle BVH and ray-triangle intersection engines: `core/foundation/src/bvh.rs:1-557`, `core/foundation/src/intersect.rs`, `core/mesh-kernel/src/tree.rs:1-1224`, `core/mesh-kernel/src/spatial.rs`, `core/mesh-kernel/Cargo.toml:10`
  - s07D03, CPU path-tracing engines & BVH/accel layers in `path-tracer`: `platform/gpu/shaders/compute_rt.wgsl`

#### U49 Two copies of the visibility-buffer renderer

- **Standard:** `platform/gpu/src/visbuffer.rs`
- **Rating:** value 4, effort M, risk med, rank 44. Keep both: no. Plan: none.
- **Differences and reason:** `AdaptiveVisRenderer` (about 3,770 lines in `adaptive-render`) has no callers in production code; the studio uses `GpuVisBufferRenderer`. Two nearly equal shader sets will drift. List it for Lazlo before deletion, and move any tests only it has. A known random tie between equal depths affects both.
- **Checked:** V16
- **Implementations:**
  - s07D01, Compute visibility-buffer renderer & WGSL shaders: `domains/render/adaptive-render/src/lib.rs:271`, `domains/render/adaptive-render/shaders/visbuffer.wgsl`, `domains/render/adaptive-render/shaders/cull_hiz.wgsl`, `domains/render/adaptive-render/shaders/dag_cut.wgsl`, `domains/render/adaptive-render/shaders/dag_compact.wgsl`, `platform/gpu/src/visbuffer.rs:362`, `platform/gpu/shaders/visbuffer.wgsl`, `platform/gpu/shaders/cull_hiz.wgsl`, `platform/gpu/shaders/dag_cut.wgsl`, `platform/gpu/shaders/dag_compact.wgsl`

#### U50 Mesh simplification and meshlet helpers

- **Standard:** `core/adaptive-geom`, taking the more exact `adaptive-render` maths
- **Rating:** value 2, effort M, risk low, rank 98. Keep both: partly. Plan: R21.
- **Differences and reason:** Keep the outside `meshopt` path beside the in-house one until R21's comparison passes. The helper maths (bounding spheres, normal cones) can be merged now.
- **Implementations:**
  - s01D17, Mesh simplification and meshlet clustering (`meshopt` vs owned in-house): `core/adaptive-geom/src/optimize.rs:193-339`, `core/adaptive-geom/src/simplify.rs:1-1288`, `core/adaptive-geom/src/optimize.rs:344-398`, `core/adaptive-geom/src/cluster.rs:1-1729`
  - s07D02, Adaptive meshlet geometry utilities (oct normals, bounding spheres, normal cones, LOD error): `domains/render/adaptive-render/src/oct_normal.rs:1-185`, `core/adaptive-geom/src/quant.rs:155-350`, `core/adaptive-geom/src/dag.rs:582`

#### U51 Image denoisers

- **Standard:** `mediaio::denoise::JointATrousDenoiser` behind `ImageDenoiser`
- **Rating:** value 3, effort S, risk low, rank 16. Keep both: partly. Plan: N09.
- **Differences and reason:** The same filter is written three times (`path-tracer/src/denoise.rs:12`, `studio.rs:1654` and `mediaio`). Keep OIDN beside the in-house network until N09 closes, but select both through one interface.
- **Implementations:**
  - s03D11, Three image denoisers with split APIs in `mediaio`: `platform/mediaio/src/denoise.rs:263,326`, `platform/mediaio/src/denoise.rs:854,1326,1593`, `platform/mediaio/src/clean_net.rs:44,83,107-125,223`
  - s07D04, Joint à-trous image denoisers: `domains/render/path-tracer/src/denoise.rs:12`, `domains/render/path-tracer/src/studio.rs:1654`, `domains/render/path-tracer/src/studio.rs:1977`, `platform/mediaio/src/denoise.rs`

#### U52 Surface shading formulas

- **Standard:** Keep CPU and GPU pairs; align constants; merge `material.rs` into `studio.rs`
- **Rating:** value 2, effort M, risk med, rank keep. Keep both: yes. Plan: none.
- **Differences and reason:** CPU and GPU versions must both exist and check each other. Only the small difference in minimum roughness looks accidental.
- **Implementations:**
  - s07D07, Metallic-roughness GGX / Cook-Torrance PBR BRDF: `domains/render/render/src/brdf.rs:12-89`, `domains/render/render/shaders/pbr.wgsl:93-130`, `domains/render/path-tracer/src/material.rs:94-149`, `domains/render/path-tracer/src/studio.rs:727-790`, `domains/render/path-tracer/src/cpu_rt.rs:232,713`, `platform/gpu/shaders/compute_rt.wgsl`

### Physics, simulation and engineering

#### U53 Spatial hashing

- **Standard:** `foundation::spatial_hash`
- **Rating:** value 2, effort M, risk low, rank 99. Keep both: partly. Plan: none.
- **Differences and reason:** One copy clamps far-away positions into the edge cell (`crash-sim-core/src/thin_shell.rs:428-430`). Positions are capped at 100 km, so this matters only for very small cells. Keep the fluid solver's 2D grid.
- **Checked:** V77
- **Implementations:**
  - s06D09, Spatial hashing and broadphase acceleration structures: `core/foundation/src/spatial_hash.rs`, `domains/physics/crash-sim-core/src/broadphase.rs:4`, `domains/physics/soft-body/src/spatial_hash.rs:11, 86`, `domains/physics/crash-sim-core/src/thin_shell.rs:416-445, 670-810`, `domains/physics/rigid-body/src/broadphase.rs:63`, `platform/bodies/src/broad.rs`, `platform/bodies/src/tree.rs`, `domains/physics/fluids/src/sph.rs:772-855`

#### U54 Volume and inertia of solids

- **Standard:** `platform/destruction-kit/src/mass_props.rs`, moved lower
- **Rating:** value 3, effort M, risk med, rank 72. Keep both: no. Plan: none.
- **Differences and reason:** Four physics copies and two CAD ones. The chosen one checks that the mesh is closed and sums carefully. `bom.rs:208` checks for invalid numbers but not for an open mesh, so a broken mesh gives a wrong weight.
- **Checked:** V80
- **Implementations:**
  - s03D16, Polyhedral mass properties & inertia tensor integration (`bodies` vs `destruction-kit` vs `domains/physics/rigid-body`): `platform/bodies/src/hull.rs:495-560`, `platform/bodies/src/shape.rs:169`, `platform/destruction-kit/src/mass_props.rs:42-65,148-520`, `domains/physics/destruction/src/lib.rs:17`, `domains/physics/rigid-body/src/mass_props.rs:23-610`
  - s04D09, Triangle mesh volume & mass properties (`tessellated_props` vs `bom`): `domains/cad/brep-kernel/src/tessellated_props.rs:106-310`, `domains/cad/assemblies-drawings/src/bom.rs:208-216`
  - s06D04, Exact polyhedral mass & inertia integration (`MassProps`): `platform/destruction-kit/src/mass_props.rs:42-568`, `domains/physics/destruction/src/lib.rs:17`, `domains/physics/destruction/tests/mass_props.rs`, `domains/physics/rigid-body/src/mass_props.rs:23-650`, `domains/physics/rigid-body/tests/mass_props.rs`, `domains/physics/destruction/src/voronoi.rs:94-160`, `domains/physics/crash-sim-core/src/sim/voronoi_solid.rs:645-700`, `domains/physics/rigid-body/src/body.rs:201`, `platform/bodies/src/shape.rs`

#### U55 Convex hulls and cutting solids

- **Standard:** One shared slicer and one f64 hull builder in a lower layer
- **Rating:** value 3, effort L, risk med, rank 113. Keep both: partly. Plan: none.
- **Differences and reason:** Two hull builders and four cutters have different tolerance rules. Keep the physics wrapper that merges flat faces, since contact stability depends on it.
- **Implementations:**
  - s03D15, 3D Quickhull convex hull implementations (`bodies` vs `destruction-kit`): `platform/bodies/src/hull/build.rs:1-65`, `platform/bodies/src/hull/large.rs`, `game-physics/src/gap.rs:83`, `platform/destruction-kit/src/quickhull.rs:51-1100`, `domains/physics/destruction/src/lib.rs:17`
  - s03D17, 3D polyhedron half-space / plane slicing (`destruction-kit/src/convex.rs` vs `destruction-kit/src/clip.rs` vs `domains/physics/destruction/src/convex_plane_slice.rs`): `platform/destruction-kit/src/convex.rs:8-80`, `platform/destruction-kit/src/pattern.rs:371`, `platform/destruction-kit/src/clip.rs:18-60`, `platform/destruction-kit/src/fracture.rs`, `domains/physics/destruction/src/convex_plane_slice.rs:1-80`
  - s06D06, 3D convex half-space plane clipping and Voronoi cell partitioning: `platform/destruction-kit/src/convex.rs`, `domains/physics/destruction/src/voronoi.rs:6, 191`, `domains/physics/destruction/src/convex_plane_slice.rs:224, 462`, `domains/physics/crash-sim-core/src/sim/voronoi_solid.rs:43, 343-560`, `platform/destruction-kit/src/clip.rs:56`, `destruction-kit/src/fracture.rs`

#### U56 Rigid-body engines and adapters

- **Standard:** `platform/bodies`; `BuiltinPgs` as test oracle only
- **Rating:** value 3, effort L, risk high, rank 119. Keep both: partly. Plan: R30.
- **Differences and reason:** Two adapters to the same engine differ only in shape and error conversion and can be merged. The older solver is needed to check golden replays until R30 closes.
- **Implementations:**
  - s06D07, Rigid-body simulation backends and `platform/bodies` adapters: `domains/physics/rigid-body/src/own_backend.rs:39-446`, `domains/physics/crash-sim/src/debris.rs:19-70`, `domains/physics/rigid-body/tests/rapier/mod.rs`

#### U57 Cloth and hair solver against NeDO

- **Standard:** Keep both
- **Rating:** value 1, effort L, risk high, rank keep. Keep both: yes. Plan: A01.
- **Differences and reason:** The CPU solver is the full feature set. NeDO is an optional experiment tracked by the plan.
- **Implementations:**
  - s06D20, Soft-body deformable solvers (CPU XPBD vs opt-in CPU/GPU NeDO backend): `domains/physics/soft-body/src/cloth.rs`, `domains/physics/soft-body/src/tissue.rs`, `domains/physics/soft-body/src/hair.rs`, `domains/physics/soft-body/src/solver.rs`, `domains/physics/soft-body/src/nedo_backend.rs:1-1650`, `domains/physics/soft-body/shaders/nedo_soft_body.wgsl:1-360`

#### U58 Duplicate crash-sim deck and world types

- **Standard:** The types in `crash-sim-core`
- **Rating:** value 3, effort S, risk low, rank 17. Keep both: no. Plan: none.
- **Differences and reason:** Two `LsDynaDeck` structs (`lsdyna.rs:1060`, `ls_deck.rs:277`) have the same fields, and a `World` copy exists only to pass extra options. Use an extension trait or parameters instead.
- **Checked:** V23
- **Implementations:**
  - s06D10, Duplicate `LsDynaDeck` struct and shadowed `World`/`Backend` facade in the `crash-sim` stack: `domains/physics/crash-sim-core/src/ls_deck.rs:277-293`, `domains/physics/crash-sim-io/src/lsdyna.rs:1060-1075`, `domains/physics/crash-sim-core/src/world.rs:15-170`, `domains/physics/crash-sim/src/sim_compat.rs:28-145`, `domains/physics/crash-sim/src/lib.rs:34`, `domains/physics/crash-sim/examples/crash_energy_a.rs:244`, `domains/physics/crash-sim/src/cli/pulse_run.rs:174`

#### U59 Beam force loop in the crash solvers

- **Standard:** One kernel in `crash-sim-core/src/solver.rs`
- **Rating:** value 3, effort S, risk med, rank 27. Keep both: no. Plan: none.
- **Differences and reason:** The copies now give different physics: `solver_plateau.rs:290` tests `<=` and updates speed during the loop, while `solver_m5.rs:1206` tests `<`. Decide which is intended before merging, because recorded crash results may change.
- **Checked:** V24
- **Implementations:**
  - s06D21, Explicit node-beam force accumulation across `crash-sim` solvers: `domains/physics/crash-sim-core/src/solver.rs:444-760`, `domains/physics/crash-sim-core/src/solver_m5.rs:1206-1225`, `domains/physics/crash-sim/src/solver_plateau.rs:290-335`

#### U60 Small matrix solvers (QR and 3x3 eigen)

- **Standard:** `core/numerics`, with pivoted QR added
- **Rating:** value 3, effort M, risk med, rank 73. Keep both: no. Plan: R13.
- **Differences and reason:** Some of the copies overflow on large numbers and others do not. `dof.rs:128` and `diagnose.rs:281` are nearly identical (the report said identical). Use the scaled version everywhere.
- **Checked:** V79
- **Implementations:**
  - s04D04, Dense Householder QR, pivoted rank QR & Jacobi eigen/SVD: `domains/cad/constraint-sketch/src/solve.rs:48-140`, `domains/cad/constraint-sketch/src/dof.rs:130-175`, `domains/cad/constraint-sketch/src/diagnose.rs:281-335`, `domains/cad/parametric-cad/src/features.rs:377-458`, `domains/cad/assemblies-drawings/src/solver.rs:463-559`, `domains/cad/assemblies-drawings/src/solver.rs:561-666`, `domains/cad/assemblies-drawings/src/mobility.rs:1091-1150`, `domains/cad/brep-kernel/src/tessellated_props.rs:479-524`, `core/numerics/src/dense.rs:642-1150`, `core/numerics/src/optimize.rs:204`
  - s06D05, 3x3 symmetric eigenvalue solver (Cyclic Jacobi): `core/numerics/src/dense.rs:794`, `domains/physics/rigid-body/src/mass_props.rs:651-710`, `platform/destruction-kit/src/mass_props.rs:574-650`, `domains/physics/crash-sim-core/src/solver_m5.rs:242-310`, `domains/physics/soft-body/src/shape_matching.rs:233-282`

#### U61 Sparse matrices and FEM assembly

- **Standard:** `core/numerics/src/{sparse,dense}.rs`
- **Rating:** value 3, effort L, risk med, rank 114. Keep both: no. Plan: R13.
- **Differences and reason:** Three sparse types hold the same arrays. `crash-sim-core/src/sparse.rs` has an extra check on the final answer that should be ported to the shared one before it is removed.
- **Implementations:**
  - s06D08, Sparse CSR matrix and Jacobi-PCG linear solver: `core/numerics/src/sparse.rs:11-560`, `domains/physics/crash-sim-core/Cargo.toml:10`, `domains/physics/crash-sim-core/src/solver_implicit.rs:78`, `domains/physics/crash-sim-core/src/sparse.rs:44-500`, `projects/numerics/src/sparse.rs`, `domains/physics/fluids/src/pressure.rs:182`
  - s07D22, Sparse CSR, dense linear solvers & Tet/Tet10 FEM assembly: `domains/sim/fem/src/solver.rs:31,483,513`, `solid_modal/sparse.rs:128`, `core/numerics/src/sparse.rs`, `domains/sim/cfd/src/turbulent.rs:45`, `domains/sim/fem/src/solver.rs:674`, `domains/sim/matrix-lang/src/matrix.rs:251,504`, `domains/sim/multiphysics/src/solver.rs:284`, `domains/sim/multiphysics/src/thermal_network.rs:650-690`, `fem/src/thermal.rs:36-68`, `multiphysics/src/coupled.rs:708-845`, `multiphysics/src/joule.rs:393-425`, `fem/src/solid_modal.rs:142`, and 3 more

#### U62 FFT use and the reference versions

- **Standard:** `core/numerics/src/fft.rs`
- **Rating:** value 3, effort M, risk low, rank 69. Keep both: partly. Plan: R13, R37.
- **Differences and reason:** `game-audio` uses `rustfft` directly in two places, so replacing it would mean three separate changes. Route it through `numerics`. Keep the simple reference versions as test comparisons.
- **Implementations:**
  - s01D24, Linear algebra and FFT primary vs `*_std` implementations in `core/numerics`: `core/numerics/src/dense.rs:1-1228`, `core/numerics/src/sparse.rs:1-655`, `core/numerics/src/fft.rs:1-428`, `core/numerics/src/fft/prepared.rs`
  - s03D08, Direct `rustfft` planning in `game-audio` vs shared `core/numerics` FFT boundary: `platform/game-audio/src/convolver.rs:30-31,201,392`, `platform/game-audio/src/owned/mdct.rs:12-13,23-35`, `core/numerics/src/fft.rs:204-260`

#### U63 ODE solvers, complex numbers and polynomials

- **Standard:** `block-sim/src/rk45.rs` moved to `core/numerics`; one `Complex` and one `Poly`
- **Rating:** value 3, effort M, risk med, rank 74. Keep both: no. Plan: none.
- **Differences and reason:** The same solver tables are typed twice, and the one in the domain crate is the better one. Three complex types exist in `block-sim` alone.
- **Implementations:**
  - s07D19, Adaptive Dormand-Prince RK45 & fixed-step RK4 ODE integrators: `domains/sim/block-sim/src/rk45.rs:1-852`, `core/numerics/src/ode.rs:13-300`, `domains/sim/block-sim/src/motor.rs:175`, `domains/sim/block-sim/src/sim.rs:274-445`
  - s07D20, Complex number & univariate polynomial representations: `core/numerics/src/fft.rs:12`, `matrix-lang/src/dsp.rs:2`, `domains/sim/block-sim/src/lti.rs:121`, `domains/sim/block-sim/src/freq_response.rs:128`, `domains/sim/block-sim/src/tustin_discretize.rs:72`, `domains/sim/matrix-lang/src/poly.rs:697`, `domains/sim/matrix-lang/src/matrix.rs:19`, `domains/sim/matrix-lang/src/poly.rs:12-1096`, `domains/sim/block-sim/src/lti.rs`, `domains/sim/block-sim/src/freq_response.rs`, `domains/sim/block-sim/src/routh_hurwitz.rs`, `domains/sim/block-sim/src/tustin_discretize.rs`

#### U64 Control-system tools in `block-sim`

- **Standard:** `lti.rs`, `routh_hurwitz.rs` and `pid_controller.rs`
- **Rating:** value 4, effort M, risk low, rank 37. Keep both: no. Plan: none.
- **Differences and reason:** The same crate exports two `PidGains`, two `RouthReport` and two `Margins` with different meanings. In one pair the numbers are gains, in the other times. Keep the fuller module in each case; move the better crossover search from `freq_response.rs` into `lti.rs`.
- **Checked:** V31, V32, V33
- **Implementations:**
  - s07D16, LTI transfer function, Bode sweep & stability margins in `block-sim`: `domains/sim/block-sim/src/lti.rs:287-1250`, `domains/sim/block-sim/src/freq_response.rs:63-564`, `domains/sim/block-sim/src/tustin_discretize.rs:55-235`
  - s07D17, Routh-Hurwitz stability analysis in `block-sim`: `domains/sim/block-sim/src/lti.rs:1311-1511`, `domains/sim/block-sim/src/routh_hurwitz.rs:41-1312`
  - s07D18, PID controllers (3) & Ziegler-Nichols / Cohen-Coon tuners (2) in `block-sim`: `domains/sim/block-sim/src/pid_controller.rs:306-535`, `domains/sim/block-sim/src/sim.rs:94-101,321-375`, `domains/sim/block-sim/src/motor.rs:155-167`, `domains/sim/block-sim/src/pid_controller.rs:541-745`, `domains/sim/block-sim/src/ziegler_nichols.rs:30-232`

#### U65 Stress formulas in `fem`

- **Standard:** The engine in `principal_stress.rs`
- **Rating:** value 3, effort M, risk med, rank 75. Keep both: no. Plan: none.
- **Differences and reason:** Two modules solve the same stress problem with different edge-case answers. The chosen one scales its input and is steadier at extremes.
- **Implementations:**
  - s07D21, 3D principal stress, invariants, von Mises, Tresca & triaxiality in `fem`: `domains/sim/fem/src/stress_analysis.rs:18-423`, `domains/sim/fem/src/principal_stress.rs:28-547`, `domains/sim/fem/src/elasticity.rs:450`, `domains/sim/fem/src/quadratic.rs:287`

#### U66 Two-dimensional flow solvers

- **Standard:** `cfd/src/turbulent.rs` and `ghia.rs`
- **Rating:** value 3, effort M, risk med, rank 76. Keep both: no. Plan: none.
- **Differences and reason:** `ghia.rs:145` copies results into a throw-away older solver only to sample a line. Add the sampling to the newer solver, then retire the old one.
- **Implementations:**
  - s07D23, 2D staggered MAC Navier-Stokes solvers & Ghia cavity benchmark in `cfd`: `domains/sim/cfd/src/solver.rs:33`, `domains/sim/cfd/src/cavity.rs:11-140`, `domains/sim/cfd/src/turbulent.rs:578`, `domains/sim/cfd/src/ghia.rs:10-167`

#### U67 Pipe-flow regime limits

- **Standard:** `cfd/src/pipe_friction.rs`
- **Rating:** value 4, effort S, risk low, rank 4. Keep both: no. Plan: none.
- **Differences and reason:** At a Reynolds number of exactly 4,000, one function says transitional (`pipe_friction.rs:121`) and another says turbulent (`dimensionless.rs`). One rule, one function.
- **Checked:** V19
- **Implementations:**
  - s07D24, Pipe flow regime classification & Darcy friction correlations in `cfd`: `domains/sim/cfd/src/pipe_friction.rs:30-150`, `domains/sim/cfd/src/dimensionless.rs:57-333`, `domains/sim/cfd/src/laminar_profiles.rs:142-370`, `domains/sim/cfd/src/solver.rs:717`

#### U68 Line plots in `matrix-lang`

- **Standard:** `matrix-lang/src/plot.rs`
- **Rating:** value 1, effort S, risk low, rank 107. Keep both: no. Plan: none.
- **Differences and reason:** The simpler plot has no axes or labels. The fuller one already covers it.
- **Implementations:**
  - s07D25, SVG line-plot generators in `matrix-lang`: `domains/sim/matrix-lang/src/eval.rs:1331-1350`, `domains/sim/matrix-lang/src/plot.rs:14-327`

#### U69 2D polygon and segment geometry

- **Standard:** A shared lower-layer module based on the scale-safe `gis-core` code
- **Rating:** value 4, effort M, risk med, rank 45. Keep both: no. Plan: RW2 (Z2).
- **Differences and reason:** CAD and circuit-board copies lose precision far from the origin and disagree on whether a point on the edge is inside. Domains may not depend on each other, so the shared code must live lower down.
- **Implementations:**
  - s04D05, 2D planar polygon & segment geometry primitives: `domains/geo/gis-core/src/planar_polygon.rs:228`, `domains/cad/constraint-sketch/src/region_props.rs:236`, `domains/cad/brep-kernel/src/brep.rs:2454`, `domains/cad/assemblies-drawings/src/brep_convert.rs:119`, `domains/cad/cam/src/geometry.rs:214`, `domains/eda/eda-pcb/src/copper_zone.rs:343`, `domains/geo/gis-core/src/planar_polygon.rs:401`, `domains/cad/brep-kernel/src/brep.rs:2560`, `domains/cad/cam/src/geometry.rs:261`, `domains/eda/eda-pcb/src/copper_zone.rs:355`, `domains/geo/gis-core/src/planar_polygon.rs:413`, `domains/geo/gis-core/src/simplify.rs:63,115,143`, and 8 more

#### U70 Two 2D sketch models in `parametric-cad`

- **Standard:** `ConstrainedSketchSpec` with `constraint-sketch`
- **Rating:** value 4, effort M, risk med, rank 46. Keep both: no. Plan: none.
- **Differences and reason:** The older model has an unscaled solver and cannot explain over- or under-constrained sketches. Keep old files readable through conversion.
- **Implementations:**
  - s04D06, Dual 2D constraint-sketch specs & solvers in `parametric-cad`: `domains/cad/parametric-cad/src/features.rs:28-54,85-200,377-458`, `domains/cad/parametric-cad/src/constrained_sketch.rs:38-590`, `domains/cad/parametric-cad/src/features.rs:58-83`

#### U71 CAD sessions: built-in and OCCT

- **Standard:** Keep both engines; share the session code
- **Rating:** value 3, effort M, risk med, rank 77. Keep both: partly. Plan: N05.
- **Differences and reason:** About 20 methods are repeated around two different engines. The engines are kept on purpose until N05; the wrapper does not need to be.
- **Implementations:**
  - s04D07, Dual transactional CAD sessions (`PartSession` vs `OcctPartSession`) & B-rep engines: `domains/cad/parametric-cad/src/transaction.rs:24-450`, `domains/cad/parametric-cad/src/occt.rs:395-955`, `domains/cad/brep-kernel/src/brep.rs`, `domains/cad/brep-kernel/src/step.rs`, `domains/cad/brep-kernel/src/fillet.rs`, `domains/cad/brep-kernel/src/occt_native.rs`, `native/occt_c_bridge.cpp`

#### U72 Regenerated drawing wrappers

- **Standard:** `RegeneratedBrepDrawing`
- **Rating:** value 2, effort S, risk low, rank 58. Keep both: no. Plan: none.
- **Differences and reason:** The general one already covers the box-only one.
- **Implementations:**
  - s04D10, Dual regenerated drawing wrappers (`RegeneratedDrawing` vs `RegeneratedBrepDrawing`): `domains/cad/assemblies-drawings/src/regenerated.rs:24-224`, `domains/cad/assemblies-drawings/src/regenerated.rs:228-403`

#### U73 Machining formulas and tool types

- **Standard:** One `ToolSpec` and one copy of each formula
- **Rating:** value 3, effort S, risk low, rank 18. Keep both: no. Plan: none.
- **Differences and reason:** Formulas are repeated with different handling of extreme input. Corrected: `feeds_speeds.rs:94` already retries on overflow; only an infinite divisor still gives a silent zero speed.
- **Checked:** V78
- **Implementations:**
  - s04D11, Overlapping CAM machining formulas & three cutter/tool types: `domains/cad/cam/src/feeds_speeds.rs:143-185`, `domains/cad/cam/src/chip_thinning.rs:155-165`, `domains/cad/cam/src/feeds_speeds.rs:94-116`, `domains/cad/cam/src/chip_thinning.rs:226-251`, `domains/cad/cam/src/chip_thinning.rs:256-274`, `domains/cad/cam/src/scallop_height.rs:307-365`, `domains/cad/cam/src/toolpath.rs:12-40`, `domains/cad/cam/src/feeds_speeds.rs:24-29`, `domains/cad/cam/src/scallop_height.rs:64-82`

#### U74 Circuit-board ring check and part grouping

- **Standard:** Connect `annular_ring.rs` to `drc.rs`, and `refdes_ranges.rs` to `fab.rs`
- **Rating:** value 3, effort S, risk low, rank 19. Keep both: no. Plan: none.
- **Differences and reason:** The better modules have no callers outside tests, while simpler copies run in production. Connecting them may report new board errors that were missed before.
- **Checked:** V69
- **Implementations:**
  - s04D12, Duplicate annular-ring DRC & BOM grouping/refdes sorting in `eda-pcb`: `domains/eda/eda-pcb/src/drc.rs:212-255,335-365`, `domains/eda/eda-pcb/src/annular_ring.rs:129-219`, `domains/eda/eda-pcb/src/fab.rs:3388-3414`, `domains/eda/eda-pcb/src/refdes_ranges.rs:196-237`

#### U75 Two Gerber readers

- **Standard:** Keep both
- **Rating:** value 1, effort S, risk low, rank keep. Keep both: yes. Plan: none.
- **Differences and reason:** The second reader shares no code with the exporter on purpose, so an exporter mistake cannot hide itself.
- **Implementations:**
  - s04D13, Dual Gerber RS-274X & Excellon parsers in `eda-pcb`: `domains/eda/eda-pcb/src/fab.rs:558-1150`, `domains/eda/eda-pcb/src/gerber_verifier.rs:820-1350`

#### U76 CSV reading and writing

- **Standard:** One strict RFC 4180 helper
- **Rating:** value 3, effort S, risk low, rank 20. Keep both: no. Plan: none.
- **Differences and reason:** `fab.rs:3454` reads one line at a time and accepts quotes in the wrong place. Whether quoted line breaks fail in practice depends on its callers, which were not traced.
- **Checked:** V81
- **Implementations:**
  - s04D14, RFC 4180 CSV escaping & parsing: `domains/cad/assemblies-drawings/src/bom.rs:640-795`, `domains/eda/eda-pcb/src/fab.rs:3371-3379,3454-3485`, `domains/eda/eda-pcb/src/fab/assembly_check.rs:138-206`

#### U77 Latitude and longitude types

- **Standard:** One `LatLon` and one rule for the 180-degree line
- **Rating:** value 4, effort M, risk med, rank 47. Keep both: no. Plan: none.
- **Differences and reason:** Three types are named `LatLon`, and `LonLat` has the opposite order. `great_circle.rs:214` and `rhumb_line.rs:300` map 180 degrees to opposite signs. One named-field type removes the swap risk.
- **Checked:** V29
- **Implementations:**
  - s04D15, Geographic Lat/Lon types, Haversine distance & angle normalization in `gis-core`: `domains/geo/gis-core/src/proj.rs:12-21`, `domains/geo/gis-core/src/great_circle.rs:46-71`, `domains/geo/gis-core/src/rhumb_line.rs:33-57`, `domains/geo/gis-core/src/polyline_codec.rs:78-90`, `domains/geo/gis-core/src/proj.rs:269-280`, `domains/geo/gis-core/src/great_circle.rs:461`, `domains/geo/gis-core/src/great_circle.rs:214-239`, `domains/geo/gis-core/src/rhumb_line.rs:300-314`

#### U78 UTM zones, map bounds and raster sampling

- **Standard:** `utm_zone::zone_for`, one bounds type and one sampler
- **Rating:** value 4, effort M, risk med, rank 48. Keep both: partly. Plan: N06.
- **Differences and reason:** `proj.rs:65` ignores the special zones for Norway and Svalbard, so positions there use the wrong zone; `utm_zone.rs:122` handles them. That one fix is small. Keep the built-in and PROJ/GDAL paths (N06).
- **Checked:** V28
- **Implementations:**
  - s04D16, UTM zone lookup, 2D bounds (`Aabb` vs `GeoBounds`), & raster sampling/slope in `gis-core`: `domains/geo/gis-core/src/proj.rs:64-73`, `domains/geo/gis-core/src/utm_zone.rs:124-162`, `domains/geo/gis-core/src/spatial.rs:11-56`, `domains/geo/gis-core/src/facade.rs:82-155`, `domains/geo/gis-core/src/raster.rs:151-220`, `domains/geo/gis-core/src/facade.rs:738-840`

### Animation, audio and media

#### U79 Animation curves, easing and fades

- **Standard:** `animation-core` for easing and springs; one arc-length table; shared fade maths in a platform crate
- **Rating:** value 3, effort L, risk med, rank 115. Keep both: partly. Plan: R42.
- **Differences and reason:** Easing and fade formulas are plain copies and can be merged early. Keyframe types store handles and time differently, so merge only the evaluation core and convert at the edges. MIDI and automation types belong in `audio-dsp`.
- **Implementations:**
  - s02D09, Scalar keyframe curves & interpolation: `platform/animation-core/src/curve.rs:7-140`, `platform/timeline/src/track.rs:40-55`, `platform/timeline/src/curve.rs:26-185`, `platform/sequence/src/curve.rs:9-190`, `platform/ui/src/controls/curve.rs:70-210`
  - s02D10, Easing functions & CSS cubic-bezier timing: `platform/animation-core/src/easing.rs:70-425`, `platform/animation-core/src/graph_def.rs:269-297`, `platform/sequence/src/curve.rs:27-81`
  - s02D12, Bezier arc-length Gauss-Legendre quadrature & lookup tables: `platform/animation-core/src/arc_length_table.rs:63-355`, `platform/vector2d/src/arc_length.rs:1-505`
  - s03D20, Piecewise-linear parameter / effect curves (`vfx/src/curve.rs` vs `game-audio/src/events.rs` + cross-slice): `platform/vfx/src/curve.rs:9-60`, `platform/game-audio/src/events.rs:107-130`, `platform/sequence/src/curve.rs:118`, `platform/timeline/src/curve.rs:26`, `platform/animation-core/src/curve.rs:45`
  - s08D20, Audio automation curves & MIDI note representations (`audio-dsp` vs `daw`): `domains/audio/audio-dsp/src/automation.rs:12,19`, `domains/audio/daw/src/automation.rs:6,32`, `domains/audio/audio-dsp/src/midi.rs:4,23`, `domains/audio/daw/src/midi.rs:6,33`, `domains/audio/daw/src/tempo_map.rs`
  - s08D21, Audio clip fade curves & multi-track mixing (`daw` vs `nle`): `domains/audio/daw/src/clip_fades.rs:64`, `domains/media/nle/src/audio_mix.rs:14-60`
  - s08D23, Cubic Bezier easing, damped spring solver & keyframe tracks (`motion-graphics` vs `platform`): `domains/media/motion-graphics/src/curve.rs:6`, `platform/animation-core/src/easing.rs:1-45`, `domains/media/motion-graphics/src/spring.rs:25`, `platform/animation-core/src/spring_damper.rs:29`, `domains/media/motion-graphics/src/keyframe.rs:22,42`, `platform/timeline/src/curve.rs:24`

#### U80 Timeline and sequence engines

- **Standard:** Keep both facades
- **Rating:** value 1, effort L, risk high, rank keep. Keep both: yes. Plan: none.
- **Differences and reason:** One is exact to the sample for editing media; the other drives game cutscenes. They can share curve code later.
- **Implementations:**
  - s02D11, Timeline vs Sequence track/clip/playback engines: `src/track.rs:7-55`, `src/time.rs`, `src/clock.rs`, `src/driver.rs`, `src/anim.rs`, `src/audio.rs`, `src/video.rs`, `src/edit.rs`, `src/format.rs`, `src/capi.rs`, `src/def.rs:18-335`, `src/curve.rs`, and 2 more

#### U81 SMPTE timecode

- **Standard:** `platform/timeline::timecode`
- **Rating:** value 3, effort S, risk low, rank 21. Keep both: no. Plan: none.
- **Differences and reason:** `nle` already depends on `timeline` but rewrites the drop-frame rules with fewer frame rates. Keep only its small tick-alignment helper.
- **Checked:** V53
- **Implementations:**
  - s08D22, SMPTE RP 12M Timecode (`nle` vs `platform/timeline`): `domains/media/nle/src/timecode.rs:17,51`, `platform/timeline/src/timecode.rs:8`

#### U82 Node-graph engines

- **Standard:** `platform/nodegraph` for editors; share cycle checks only
- **Rating:** value 2, effort L, risk high, rank 123. Keep both: partly. Plan: R57.
- **Differences and reason:** The audio mixer graph is real-time and the animation graph is a state machine, so both stay. `compositor`'s double evaluator is the real duplicate.
- **Implementations:**
  - s02D19, Node-graph data models, DAG validation & cycle detection: `platform/nodegraph/src/graph.rs`, `platform/nodegraph/src/value.rs`, `platform/nodegraph/src/eval.rs`, `platform/nodegraph/src/autolayout.rs`, `platform/materials/src/def.rs`, `platform/materials/src/edit.rs`, `platform/materials/src/compile.rs`, `platform/animation-core/src/graph_def.rs`, `platform/animation-core/src/graph_edit.rs`, `platform/animation-core/src/graph.rs`
  - s08D29, Node-graph DAG engines & bidirectional bridge (`compositor`, `procedural-geometry`, `audio-dsp` vs `platform/nodegraph`): `platform/nodegraph/src/graph.rs`, `platform/nodegraph/src/eval.rs`, `platform/nodegraph/src/document.rs`, `platform/nodegraph/src/format.rs`, `domains/media/compositor/src/graph.rs:1-1449`, `domains/media/compositor/src/nodegraph_bridge.rs:1-2232`

#### U83 Skeletons, skinning and limb solving

- **Standard:** `platform/animation-core`
- **Rating:** value 3, effort L, risk med, rank 116. Keep both: no. Plan: none.
- **Differences and reason:** `rigging-tools` depends on `animation-core` yet has its own skeleton, skinning and a second `solve_two_bone_ik`. Move its FABRIK solver and joint limits down, then use the shared types.
- **Checked:** V52
- **Implementations:**
  - s08D27, Skeleton, Dual-Quaternion Skinning & IK (`rigging-tools` vs `platform/animation-core`): `domains/model/rigging-tools/src/skeleton.rs:9-39`, `domains/model/rigging-tools/src/dqs.rs:9`, `domains/model/rigging-tools/src/constraints.rs:149`, `domains/model/rigging-tools/src/fabrik.rs:13,132`, `platform/animation-core/src/skeleton.rs:8-29`, `platform/animation-core/src/dual_quat.rs:1`, `platform/animation-core/src/ik.rs:18`

#### U84 Audio filters (biquad)

- **Standard:** `platform/audio-device/src/biquad.rs`, with live updates added
- **Rating:** value 3, effort S, risk low, rank 22. Keep both: no. Plan: none.
- **Differences and reason:** Only the shared one guards against slow denormal numbers in both states. The game version's live updates should be added first.
- **Also mentioned in:** s08
- **Implementations:**
  - s03D06, Transposed Direct-Form II biquad filters (`audio-device` vs `game-audio` + cross-slice): `platform/audio-device/src/biquad.rs:22-90,254-308`, `platform/game-audio/src/effects.rs:164-237`, `domains/audio/audio-dsp/src/effect.rs:131-215`, `domains/audio/daw/src/metering.rs:101-195`

#### U85 Loudness meters

- **Standard:** One meter in `platform/mediaio`
- **Rating:** value 4, effort M, risk med, rank 49. Keep both: no. Plan: none.
- **Differences and reason:** `loudness_meter.rs:51` uses a different true-peak filter from the standard table in `metering.rs:252`, so the two tools can report different peaks for one file. Combine the streaming design of the first with the standard filter of the second.
- **Checked:** V54
- **Implementations:**
  - s08D02, ITU-R BS.1770-4 / EBU R128 loudness metering & K-weighting biquads: `domains/audio/daw/src/metering.rs:76-850`, `domains/media/nle/src/loudness_meter.rs:175-560`, `domains/audio/audio-dsp/src/effect.rs:131,264`, `audio-dsp/src/filters.rs:21`, `daw/src/metering.rs`

#### U86 Sample conversion and decibels

- **Standard:** `audio-device` `sample_convert` and `level_meter`
- **Rating:** value 3, effort M, risk med, rank 78. Keep both: no. Plan: none.
- **Differences and reason:** Some code scales by 32,767 and some by 32,768, and invalid samples are rejected in one place and passed in another. Pick one rule and state it; a one-step change in exported audio is expected.
- **Implementations:**
  - s03D04, PCM sample formats, byte-to-`f32` conversion, and dBFS/peak metering: `platform/audio-device/src/sample_convert.rs:14-27,102-171`, `platform/mediaio/src/audio.rs:5-45`, `platform/game-audio/src/decode.rs:247-305`, `platform/audio-device/src/level_meter.rs:44-76,102-120`, `platform/audio-device/src/sample_convert.rs:358-395`, `platform/game-audio/src/effects.rs:142-160`
  - s10D12, Float-to-PCM16 audio sample quantization: `host/desktop-studio/src/daw_io.rs:498-500`, `host/desktop-studio/src/daw_workspace/files.rs:733-739`, `host/desktop-studio/src/media_delivery/audio_mixdown.rs:836-838`, `host/desktop-studio/src/media_delivery/movie_sink.rs:516`, `host/desktop-studio/src/audio_game_bridge.rs:726-729`, `host/desktop-studio/src/daw_workspace/actions.rs:46`, `platform/audio-device/src/sample_convert.rs:1-35`
  - s10D13, Decibel <-> linear gain conversions: `host/desktop-studio/src/audio_game_bridge.rs:587`, `host/desktop-studio/src/audio_spectral_bridge.rs:780-795`, `host/desktop-studio/src/daw_mixdown_bridge.rs:975`, `host/desktop-studio/src/media_delivery/audio_mixdown.rs:130-143`, `host/desktop-studio/src/daw_workspace.rs:1790,2588`, `platform/audio-device/src/level_meter.rs:1-35`

#### U87 WAV headers

- **Standard:** `platform/mediaio/src/wav.rs` with streaming helpers
- **Rating:** value 3, effort S, risk low, rank 23. Keep both: no. Plan: none.
- **Differences and reason:** The header is written and read by hand in several places only because `mediaio` handles whole files. Adding a streaming header function removes the copies.
- **Implementations:**
  - s03D02, WAV RIFF/WAVE container parsing (`mediaio/src/wav.rs` vs `game-audio/src/stream.rs`): `platform/mediaio/src/wav.rs:137`, `platform/game-audio/src/decode.rs:312`, `platform/game-audio/src/stream.rs:168-295`
  - s10D11, PCM16 stereo WAV encoding and 44-byte RIFF header generation: `platform/mediaio/src/wav.rs:60`, `host/desktop-studio/src/daw_workspace.rs`, `host/desktop-studio/src/daw_mixdown_bridge.rs`, `host/desktop-studio/src/media_delivery/audio_mixdown.rs`, `host/desktop-studio/src/media_delivery/audio_mixdown.rs:1095-1113`, `host/desktop-studio/src/media_workspace.rs:690-715`

#### U88 Audio resampling

- **Standard:** The Rust resampler in `game-audio`
- **Rating:** value 3, effort M, risk med, rank 79. Keep both: partly. Plan: N01.
- **Differences and reason:** Keep FFmpeg's resampler until quality is compared. The `bessel_i0` function appears in four audio files (`fir_design.rs:80`, `resampler.rs:75`, `hrtf.rs:107`, `daw_io.rs:130`), more than the report found, plus two scaled versions in `hair.rs` and `mipmap.rs`. Merge the four now.
- **Checked:** V68
- **Implementations:**
  - s03D05, Audio sample-rate conversion and Kaiser `bessel_i0` (`game-audio` vs `mediaio` vs `audio-device`): `platform/game-audio/src/resampler.rs:1-85`, `platform/mediaio/src/audio.rs:76-205`, `platform/mediaio/src/ffmpeg_native/resample.rs:55,138`, `platform/audio-device/src/fir_design.rs:80-105,199`

#### U89 Sound output and the two audio editors

- **Standard:** `audio-device` (SDL3) on both systems; `daw_workspace` as the editor
- **Rating:** value 4, effort M, risk med, rank 50. Keep both: no. Plan: N10, R44.
- **Differences and reason:** Windows still uses an old WinMM path inside `core`, so live device playback and capture fail there even though SDL3 is already staged. `audio_mix.rs` overlaps the main audio editor.
- **Implementations:**
  - s01D27, Native audio output (`WinmmAudioOut` in L0 `core/live-link` vs SDL3 in L1 `platform/audio-device`): `core/live-link/src/audio_out.rs:1-432`, `core/live-link/src/lib.rs:17`, `domains/game/game-runtime/src/lib.rs:14`, `host/desktop-studio/src/studio_audio.rs:252`, `platform/audio-device/src/backend/sdl.rs:88-301`
  - s05D08, Two audio engines, split Windows output backend & duplicated async opener: `domains/game/game-runtime/src/audio_fx.rs:1-264`, `domains/game/game-runtime/src/lib.rs:10-13`, `domains/game/game-runtime/src/world/speaker.rs:76-1097`, `world/sound.rs`, `domains/game/game-runtime/src/world/speaker.rs:116-123`, `domains/game/sound-screen/src/trial.rs:69-79`, `domains/game/sequence-screen/src/heard.rs:36-46`
  - s09D18, Divergent OS audio playback backends in `StudioAudioOut` (WinMM vs SDL3): `host/desktop-studio/src/studio_audio.rs:110-243`, `host/desktop-studio/src/studio_audio.rs:245-324`
  - s10D20, Audio Studio dual editors (`audio_mix.rs` vs `daw_workspace`) and dual live-audio output paths (`DeviceSink` vs `StudioAudioOut`): `host/desktop-studio/src/audio_mix.rs:1-35`, `daw_workspace/actions.rs`, `daw_workspace/files.rs`, `daw_workspace/plugins.rs`, `daw_workspace/transport.rs`, `tests/media/daw_workspace_e2e.rs:7`, `host/desktop-studio/src/daw_workspace/transport.rs:375-486`, `host/desktop-studio/src/daw_io.rs:497-505`, `platform/audio-device/src/backend.rs:6-9`, `domains/audio/audio-dsp/src/sink.rs:99`, `host/desktop-studio/src/daw_workspace/transport.rs:8,707`, `docs/art-and-media.md:68`

#### U90 Compressed-audio decoders

- **Standard:** In-house decoders in `game-audio`; Symphonia until parity
- **Rating:** value 3, effort L, risk high, rank keep. Keep both: yes. Plan: R44, R39, N01.
- **Differences and reason:** The overlap is the planned check for the in-house decoders. Retire Symphonia only when R44 closes and the legal review of MP3 is done.
- **Implementations:**
  - s03D03, Compressed audio decoding (Symphonia vs in-house `owned/*` decoders vs FFmpeg in `mediaio`): `platform/game-audio/src/owned/mod.rs`, `platform/game-audio/src/owned/flac.rs`, `platform/game-audio/src/owned/ogg.rs`, `platform/game-audio/src/owned/vorbis.rs`, `platform/game-audio/src/owned/mp3.rs`, `platform/game-audio/Cargo.toml:13-15`, `platform/game-audio/src/compressed.rs:18-37,156-560`, `platform/mediaio/src/codec/ffmpeg.rs:1-60`, `platform/mediaio/src/ffmpeg_native.rs:2346-2480`, `platform/mediaio/src/pipeline.rs:347`, `codec/ffmpeg_legacy.rs`

#### U91 FFmpeg calls and video export

- **Standard:** `media_delivery` runner and `mediaio` codec layer
- **Rating:** value 4, effort L, risk high, rank 93. Keep both: no. Plan: N01.
- **Differences and reason:** `media_export.rs` and `compositing/source.rs` read program output without a limit, so a bad file can fill memory. Two exporters name `libopenh264` directly (`media_export.rs:564`, `movie_sink.rs:354`), which makes N01 harder. Fix the unlimited reads first.
- **Checked:** V38, V39
- **Implementations:**
  - s03D10, Mediaio H.264/HEVC bitstream parsing and FFmpeg video encode/decode layers: `platform/mediaio/src/h264.rs:71-299`, `platform/mediaio/src/codec/bitstream.rs:320-950`, `platform/mediaio/src/codec/hevc_bitstream.rs:147`, `platform/mediaio/src/h264.rs:309-620`, `platform/mediaio/src/ffmpeg_native.rs:1821-2325`, `platform/mediaio/src/codec/registry.rs`, `platform/mediaio/src/codec/ffmpeg.rs`, `platform/mediaio/src/codec/ffmpeg_legacy.rs`, `platform/mediaio/src/codec/nvdec.rs`, `platform/mediaio/src/codec/vaapi.rs`, `platform/mediaio/src/container.rs`, `platform/mediaio/src/pipeline.rs`
  - s10D15, FFmpeg/FFprobe resolution, subprocess execution, stderr-tail draining, and parallel MP4 export pipelines: `host/desktop-studio/src/media_delivery/deliver.rs:1419-1432`, `host/desktop-studio/src/media_export.rs:845-856`, `host/desktop-studio/src/compositing/source.rs:137-162`, `host/desktop-studio/src/media_delivery/deliver.rs:1930-1945`, `host/desktop-studio/src/media_delivery/movie_sink.rs:777-792`, `host/desktop-studio/src/media_export.rs:1-60,544-595,858-880`

#### U92 Video editor preview caches

- **Standard:** `nle/src/cache.rs`, extended to HDR
- **Rating:** value 3, effort L, risk med, rank 117. Keep both: no. Plan: none.
- **Differences and reason:** Three previews repeat cross-fades and cache rules. One is already labelled legacy in the code.
- **Implementations:**
  - s08D24, Three parallel NLE preview / frame-cache engines inside `domains/media/nle`: `domains/media/nle/src/preview.rs:36`, `domains/media/nle/src/cache.rs:38`, `domains/media/nle/src/linear_preview.rs:15`

### Studio, game and editor tools

#### U93 Two Studio programs and their window furniture

- **Standard:** `host/studio` with `platform/ui` as the target
- **Rating:** value 5, effort L, risk high, rank 89. Keep both: partly. Plan: R09, R10, R11, R42, R43.
- **Differences and reason:** `desktop-studio` has every studio but draws its own interface; `host/studio` has proper accessibility and input but only the level editor. Both must run during the move. The immediate rule is that new interface work goes to `host/studio`. The mirrored lists, such as `StudioDomain` against `StudioKind`, can be merged now.
- **Checked:** V45
- **Implementations:**
  - s02D02, Dock tree & workspace layout persistence: `platform/editor-shell/src/dock.rs:1-50`, `platform/editor-shell/src/layout_file.rs:54`, `platform/ui/src/controls/dock.rs:1-50`, `platform/ui/src/controls/dock/layout.rs:9-55`
  - s02D03, UI theme & color palette definitions: `platform/editor-shell/src/theme.rs:6-49`, `platform/ui/src/theme.rs:1-240`
  - s02D04, Keyboard shortcuts / hotkeys & command bindings: `platform/editor-shell/src/hotkey.rs:50-115, 279`, `platform/ui/src/commands.rs:13-95`
  - s09D01, Studio desktop hosts & UI shells (`forge-studio` vs `broadsword-studio`): `host/studio/src/lib.rs:42`, `host/studio/src/main.rs:34`, `host/studio/src/start.rs:1`, `host/studio/src/template.rs:1`, `host/desktop-studio/src/lib.rs:264`, `host/desktop-studio/src/main.rs:77`, `host/desktop-studio/src/win32_host.rs:1`, `host/desktop-studio/src/ui_compositor.rs:27`
  - s09D16, Duplicated Studio domain, `PermissionScope`, and `StudioTheme` enums/tables: `core/agent-api/src/workflow_manifest.rs:41`, `host/desktop-studio/src/studio_shell/studios.rs:11`, `host/agent-model/src/workflow_catalog.rs:93`, `core/agent-api/src/capabilities.rs:192`, `host/desktop-studio/src/verb_registry.rs:115`, `host/desktop-studio/src/agent_studio_tools.rs:94-103`, `host/desktop-studio/src/studio_settings.rs:31-35`, `host/desktop-studio/src/studio_shell/script.rs:74-88`

#### U94 Window and input handling

- **Standard:** `platform/window-input`
- **Rating:** value 3, effort L, risk high, rank 120. Keep both: no. Plan: N10, R59.
- **Differences and reason:** Four Windows versions and two Linux ones support different features. Much of this goes away with U93.
- **Implementations:**
  - s02D01, Native Win32 & Linux SDL3 windowing / event loops: `platform/window-input/src/win32.rs:312`, `platform/window-input/src/host.rs:74`, `platform/window-input/src/desktop.rs:692`, `platform/window-input/src/win32_ui.rs:1275`, `platform/editor-shell/src/win32.rs:303`, `platform/window-input/src/linux/window.rs:356`, `platform/window-input/src/linux/ui_window.rs:558`, `platform/gpu/tests/gpu.rs:706-754`

#### U95 Fuzzy search

- **Standard:** `editor-shell/src/fuzzy.rs` with several-word search added
- **Rating:** value 2, effort S, risk low, rank 59. Keep both: no. Plan: none.
- **Differences and reason:** One has limits and good scoring tests; the other handles several words. Combine them.
- **Implementations:**
  - s02D05, Fuzzy subsequence matching (command palette / search): `platform/editor-shell/src/fuzzy.rs:44-120`, `platform/ui/src/controls/search.rs:14-50`

#### U96 Viewport camera and move handles

- **Standard:** `platform/viewport-tools`
- **Rating:** value 3, effort M, risk med, rank 80. Keep both: no. Plan: none.
- **Differences and reason:** The shared tools cover both axis conventions, snapping and region selection. The `ui` version is a small subset.
- **Implementations:**
  - s02D06, 3D viewport orbit camera & transform gizmo: `platform/viewport-tools/src/camera.rs:39`, `platform/editor-shell/src/viewport_state.rs:64-230`

#### U97 Language detection for fonts

- **Standard:** `platform/window-input/src/locale.rs`
- **Rating:** value 4, effort S, risk low, rank 5. Keep both: no. Plan: A06.
- **Differences and reason:** `platform/ui/src/fonts.rs:261-267` reads only Linux-style settings. On Windows these are normally absent, so Japanese, Korean and Traditional Chinese users likely get Simplified Chinese letter shapes. The crate already depends on the correct code.
- **Checked:** V18
- **Implementations:**
  - s02D23, System locale / preferred UI language detection: `platform/window-input/src/locale.rs:4-110`, `platform/ui/src/fonts.rs:256-263`

#### U98 Studio settings files

- **Standard:** `host/studio/src/settings.rs`
- **Rating:** value 2, effort M, risk med, rank 101. Keep both: no. Plan: none.
- **Differences and reason:** Two formats in the same folder. Merge with U93 and read the old file once.
- **Implementations:**
  - s09D07, Per-user Studio settings systems: `host/studio/src/settings.rs:16,24,142,211`, `host/desktop-studio/src/studio_settings.rs:28,37,68,210,304`

#### U99 File pickers

- **Standard:** System dialog (`rfd`); keep `PathRequest` for scripts
- **Rating:** value 2, effort L, risk med, rank 122. Keep both: partly. Plan: R33.
- **Differences and reason:** The home-made browser lacks bookmarks and network places. Scripts still need the non-window path.
- **Implementations:**
  - s09D08, File picking (native `rfd` dialogs vs custom `FileBrowser` + `PathRequest`): `host/studio/src/files.rs:30-103`, `host/desktop-studio/src/file_browser.rs:1-983`, `host/desktop-studio/src/path_requests.rs:1-1242`

#### U100 Two paint canvases

- **Standard:** `ImageDocument`
- **Rating:** value 2, effort M, risk med, rank 102. Keep both: no. Plan: none.
- **Differences and reason:** The older canvas is fixed at 64 by 64 and is kept in step by extra code.
- **Implementations:**
  - s09D17, Dual paint-canvas representations (`TexturePaintCanvas` vs `ImageDocument`): `host/desktop-studio/src/studio_shell/interactive/paint.rs:63-310`, `host/desktop-studio/src/studio_shell/image_doc.rs:1-2849`

#### U101 Duplicate Inter font files

- **Standard:** One copy in `platform/text`
- **Rating:** value 2, effort S, risk low, rank 60. Keep both: partly. Plan: A03, R45.
- **Differences and reason:** The same font files are stored and embedded twice. Share the files. Game and studio interfaces stay separate.
- **Implementations:**
  - s03D23, Duplicate embedded Inter TTF fonts and split UI / glyph-atlas stacks (`game-ui` vs `platform/ui` & `platform/text`): `platform/game-ui/src/fonts.rs:13-14,21,174,415`, `platform/ui/src/fonts.rs:21`, `platform/text/src/font.rs:415`, `platform/text/src/draw.rs:291`

#### U102 Two game engines and level editors

- **Standard:** `world::Game` with `LevelEditor` and `Session`
- **Rating:** value 5, effort L, risk high, rank 90. Keep both: no. Plan: RW1 (physics).
- **Differences and reason:** The older `PlayableGame`, `SceneEditor` and `Habit` set has its own physics, path finding and replay format. The newer set has scripting, real effects and networking and runs the current screens. Move `desktop-studio`'s Habit tab and tools first, then retire the old set as one project.
- **Checked:** V67, V67
- **Implementations:**
  - s05D01, Dual game runtime, window & HUD stacks (`PlayableGame` vs `world::Game`): `domains/game/game-runtime/src/lib.rs:162-486`, `domains/game/game-runtime/src/play.rs:1-3594`, `domains/game/game-runtime/src/play/hud.rs:1-825`, `domains/game/game-runtime/src/play/raster.rs`, `domains/game/game-runtime/src/play/gpu/mod.rs:42`, `domains/game/game-runtime/src/play/gpu/display.rs:44-150`, `domains/game/game-runtime/src/win32_game.rs:1-567`, `domains/game/game-runtime/src/world/game.rs:111-994`, `domains/game/game-runtime/src/world/state.rs`, `domains/game/game-runtime/src/world/show.rs`, `domains/game/game-runtime/src/world/screen.rs`, `domains/game/game-runtime/src/world/window.rs:1-255`, and 1 more
  - s05D02, Dual level editor, scene format, VFX, streaming & PIE stacks (`SceneEditor`/`Habit` vs `LevelEditor`/`Session`): `domains/game/game-editor/src/lib.rs:44-1013`, `domains/game/game-editor/src/scene_doc.rs:1-791`, `domains/game/game-editor/src/habit.rs:1-391`, `habit/project.rs`, `domains/game/game-editor/src/level_edit.rs:477-1429`, `domains/game/game-editor/src/session.rs`, `domains/game/level-screen/src/playing.rs`, `domains/game/game-runtime/src/world/effects.rs`, `domains/game/game-runtime/src/world/stream.rs`
  - s05D04, Two physics facades + duplicated terrain heightfield sampler inside `game-runtime`: `domains/game/game-runtime/src/physics.rs:45-115,523-1160`, `domains/game/game-runtime/src/world/bodies.rs:27-879`
  - s05D05, Two pathfinding/navigation systems inside `game-runtime`: `domains/game/game-runtime/src/lib.rs:39-153`, `domains/game/game-runtime/src/replication.rs:437-670`, `domains/game/game-runtime/src/world/walk.rs:1-2160`, `world/walk/ground.rs`, `world/walk/preview.rs`, `world/walk/route.rs`, `world/walk/tiles.rs`, `world/walk/water.rs`, `world/walk/wide.rs`
  - s05D07, Three deterministic input recording / replay formats in `domains/game/`: `domains/game/game-runtime/src/replication.rs:681-904`, `domains/game/game-runtime/src/world/rehearse.rs:1-1926`, `domains/game/game-editor/src/habit/portable.rs:21,290-355`

#### U103 Game package formats

- **Standard:** `BSGAMEPKG 2` with `broadsword-game`
- **Rating:** value 4, effort L, risk high, rank 94. Keep both: no. Plan: RW0/RW3 (packaging).
- **Differences and reason:** Four incompatible formats have different checksums and link checks. Follow U102, and keep a reader for older packages if any were shipped.
- **Checked:** V66
- **Implementations:**
  - s05D03, Four portable game package formats & two standalone player binaries: `domains/game/game-runtime/src/lib.rs:344-467`, `domains/game/game-runtime/src/manifest.rs:48-562`, `domains/game/game-runtime/src/world/package.rs:24-422`, `domains/game/game-runtime/src/bin/broadsword_game.rs:1-569`, `domains/game/game-editor/src/habit/portable.rs:20-488`, `domains/game/game-editor/src/bin/habit-player.rs:1-14`

#### U104 Multiplayer protocols

- **Standard:** `world/net`; keep crash-race lockstep
- **Rating:** value 2, effort M, risk med, rank 103. Keep both: partly. Plan: none.
- **Differences and reason:** The older snapshot format goes with the old engine. The crash-race protocol is small and exact on purpose.
- **Implementations:**
  - s05D06, Three multiplayer & state-replication protocols across `domains/game/`: `domains/game/game-runtime/src/lib.rs:156,314-341`, `domains/game/game-runtime/src/replication.rs:39-435`, `domains/game/game-runtime/src/world/net/mod.rs:1-130`, `world/net/server.rs`, `world/net/client.rs`, `world/net/wire.rs`, `world/net/state.rs`, `world/net/clock.rs`, `world/net/party.rs`, `world/net/past.rs`, `world/net/apart.rs`, `world/net/pushed.rs`, and 5 more

#### U105 Background file loading in editors

- **Standard:** `studio_ui::loading::Library`
- **Rating:** value 2, effort M, risk med, rank 104. Keep both: no. Plan: none.
- **Differences and reason:** One can start a thread per file and never frees memory; another has limits but only whole-second change checks. Combine the limits with the better change check.
- **Implementations:**
  - s05D13, Three competing background file-loading / mtime-watching caches across editors: `platform/ui/src/loading.rs:21-101`, `domains/game/sound-screen/src/library.rs:38-120`, `domains/game/game-editor/src/session/files.rs:23-125`

#### U106 Two code editors

- **Standard:** Keep for now; share the text buffer later
- **Rating:** value 2, effort L, risk med, rank keep. Keep both: yes. Plan: R32, R47-R50.
- **Differences and reason:** A game crate may not depend on a developer-tools crate, so a true merge needs a new lower-layer text crate. Not urgent.
- **Implementations:**
  - s05D14, Parallel code editor & custom document/undo stack (`script-screen` vs `code-editor` & `studio_ui::Document`): `level-screen/src/settings.rs`, `platform/ui/src/document.rs`, `script-screen/src/document.rs`, `project-screen/src/librarian.rs:384`

#### U107 Lap timers and ghost cars

- **Standard:** `track::LapTimer` and `ghost_delta::GhostLap`
- **Rating:** value 3, effort M, risk med, rank 81. Keep both: no. Plan: none.
- **Differences and reason:** Two types are both named `LapTimer` (`track.rs:821`, `lap_timer.rs:97`), one in seconds and one in milliseconds, with different rules for invalid laps.
- **Checked:** V30
- **Implementations:**
  - s05D15, Three overlapping lap & sector timers inside `crash-race`: `domains/game/crash-race/src/track.rs:820-959`, `domains/game/crash-race/src/lap_timer.rs:94-303`, `domains/game/crash-race/src/sectors.rs:208-282`
  - s05D16, Two competing ghost-lap delta implementations inside `crash-race`: `domains/game/crash-race/src/ghost_delta.rs:78-266`, `domains/game/crash-race/src/sectors.rs:285-358`

#### U108 Level file formats

- **Standard:** `BSLEVEL 2`
- **Rating:** value 3, effort M, risk med, rank 82. Keep both: no. Plan: none.
- **Differences and reason:** Version 2 already reads version 1. The agent-only level type should convert to it so agent-built levels can be saved.
- **Implementations:**
  - s01D21, Level document formats and entity models (`BSLEVEL 1`, `BSLEVEL 2`, `BuiltLevel`): `core/live-link/src/level.rs:1-805`, `core/live-link/src/level_document.rs:1-1417`, `core/agent-api/src/lib.rs:76-95`, `core/agent-api/src/brief_exec.rs`

#### U109 Command and capability lists

- **Standard:** Keep both
- **Rating:** value 1, effort L, risk med, rank keep. Keep both: yes. Plan: none.
- **Differences and reason:** One runs commands; the other describes what agents may do, with permissions and costs. A bridge may be useful later.
- **Implementations:**
  - s01D22, Command and capability registries: `core/reflect/src/command.rs:1-770`, `core/agent-api/src/capabilities.rs:1-2714`

#### U110 Two built copies of Luau

- **Standard:** Keep both; add a version check
- **Rating:** value 2, effort L, risk high, rank keep. Keep both: yes. Plan: V01, V02.
- **Differences and reason:** The runtime and the type checker come from different packages. The plan keeps both and wants them on the same version. A small check that fails on mismatch gives most of the benefit.
- **Implementations:**
  - s03D21, Two separate copies of Luau 0.748 compiled and linked (`game-script` via `mlua` vs `script-check` vendored C++): `platform/game-script/Cargo.toml:14`, `platform/script-check/build.rs:6-48`, `platform/script-check/src/isolate.h`

#### U111 Syntax-tree wrappers

- **Standard:** One shared wrapper in `domains/dev`
- **Rating:** value 3, effort M, risk med, rank 83. Keep both: no. Plan: R47-R50.
- **Differences and reason:** Both crates use all four parser packages, though one already depends on the other.
- **Implementations:**
  - s08D05, Replaceable tree-sitter syntax facades & language enums: `domains/dev/code-editor/src/syntax.rs:1-420`, `domains/dev/code-editor/src/cst.rs:14`, `domains/dev/semantic-index/src/syntax.rs:1-400`, `domains/dev/semantic-index/src/lexer.rs`

#### U112 Profiler stack parsing

- **Standard:** `flame_fold.rs`
- **Rating:** value 3, effort S, risk low, rank 24. Keep both: no. Plan: none.
- **Differences and reason:** The older one joins names with `;`, so a name containing `;` corrupts the stack. The newer one checks this.
- **Implementations:**
  - s08D06, Folded-stack profile parsing & accumulation inside `debugger-profiler`: `domains/dev/debugger-profiler/src/profiler.rs:36-150`, `domains/dev/debugger-profiler/src/flame_fold.rs:60-260`

#### U113 Line and column lookup

- **Standard:** `LineIndex` for fixed text; `TextBuffer` for edited text
- **Rating:** value 2, effort S, risk low, rank 61. Keep both: partly. Plan: none.
- **Differences and reason:** The two main versions suit different jobs. Only the third, a simple scan that ignores `\r`, should go.
- **Implementations:**
  - s08D07, Byte-offset <-> line/column (UTF-8 / UTF-16) coordinate mapping: `domains/dev/code-editor/src/buffer.rs:576,790`, `domains/dev/code-editor/src/session.rs:96,118`, `domains/dev/semantic-index/src/line_index.rs:1-360`, `domains/dev/semantic-index/src/syntax.rs:64`

#### U114 Rename across files

- **Standard:** `workspace_edit` commit with `rust_workspace` rename
- **Rating:** value 4, effort M, risk med, rank 51. Keep both: no. Plan: none.
- **Differences and reason:** Two separate commit-and-undo routines change user source files. Keep the one with content hashes and add the backup and flush steps of the other.
- **Implementations:**
  - s08D08, Multi-file workspace rename, disk commit & lexical vs CST indexers: `domains/dev/semantic-index/src/refactor.rs:20`, `domains/dev/semantic-index/src/rust_workspace/rename.rs:92,189,622`, `domains/dev/code-editor/src/workspace_edit.rs:65,400`, `domains/dev/semantic-index/src/index.rs:91,291`, `domains/dev/semantic-index/src/cst_index.rs:13`, `rust_workspace/dead_code.rs`

#### U115 Green-screen removal

- **Standard:** `compositor/src/matte.rs`
- **Rating:** value 3, effort S, risk low, rank 25. Keep both: no. Plan: none.
- **Differences and reason:** `keyer.rs` cuts bright HDR values to 1.0 and always corrects green even on a blue screen. `matte.rs` does neither.
- **Implementations:**
  - s08D15, Chroma keying inside `compositor` (`keyer.rs` vs `matte.rs`): `domains/media/compositor/src/keyer.rs:8-60`, `domains/media/compositor/src/matte.rs:25-60,171-225`

#### U116 Automatic threshold (Otsu)

- **Standard:** `otsu_threshold.rs`
- **Rating:** value 2, effort S, risk low, rank 62. Keep both: no. Plan: none.
- **Differences and reason:** The old one quietly returns 0 for an empty image; the new one reports it.
- **Checked:** V57
- **Implementations:**
  - s08D17, Otsu thresholding & 8-bit histogram construction inside `raster`: `domains/image/raster/src/histogram.rs:35,41,186`, `domains/image/raster/src/otsu_threshold.rs:11,55,74,142,245`

#### U117 Tiled canvases

- **Standard:** Keep both
- **Rating:** value 1, effort M, risk low, rank keep. Keep both: yes. Plan: none.
- **Differences and reason:** One is a fixed 8-bit brush canvas; the other is an endless HDR canvas for the GPU.
- **Implementations:**
  - s08D19, Sparse tiled 2D canvases (`brush-engine` vs `raster`): `domains/image/brush-engine/src/tiles.rs:16,252,830`, `domains/image/raster/src/tile.rs:8,14,42`, `domains/image/raster/src/paint.rs:10`

#### U118 Mesh subdivision and smoothing

- **Standard:** `core/mesh-kernel` and `sculpt`
- **Rating:** value 3, effort L, risk med, rank 118. Keep both: no. Plan: none.
- **Differences and reason:** `procedural-geometry` copied the code to keep zero dependencies, a rule that no longer applies. `character-assets` already imports the right crates but rewrites the smoothers.
- **Implementations:**
  - s08D25, 3D mesh types, Catmull-Clark subdivision, smoothing & vertex welding (`domains/model` & `core/mesh-kernel`): `domains/model/procedural-geometry/src/mesh.rs:9`, `domains/model/procedural-geometry/src/subdivision.rs:22`, `domains/model/sculpting/src/mesh.rs:10`, `domains/image/texture-author/src/mesh_paint.rs:37`, `core/mesh-kernel/src/halfedge.rs`, `core/mesh-kernel/src/subdiv.rs`, `domains/model/procedural-geometry/src/subdivision.rs:41`, `core/mesh-kernel/src/subdiv.rs:19`, `character-assets/src/mesh_ops.rs:6`, `domains/model/sculpting/src/multires.rs:40`, `domains/model/sculpting/src/taubin_smooth.rs:252`, `domains/model/sculpting/src/vertex_weld.rs:236`, and 3 more

### Broadsword tooling

#### U119 Build locks and file locks

- **Standard:** `state/build.lock` through OS locks
- **Rating:** value 4, effort L, risk high, rank 95. Keep both: no. Plan: none.
- **Differences and reason:** Broadsword jobs use `state/build.lock` and the chores use `~/.cache/bs-locks/heavy-build.lock`, so two heavy builds can run together. The index file says they are independent, so this is known. Nested builds can deadlock, which is why it needs care. `asset-db`'s age-based lock file is a separate, later step.
- **Checked:** V11
- **Implementations:**
  - s12D01, Heavy build locks & cross-process file locks: `broadsword:crates/broadsword/src/lock.rs:42-240`, `broadsword:scripts/chores/_common.py:23, 129-480`, `broadsword:scripts/chores/locking.py:45-122`, `broadsword:native/build/common.sh:13`, `broadsword:scripts/broadsword-ui.sh:21`, `broadsword:scripts/housekeeping.py:1206-1225`, `broadsword:clients/openai_review.py:501-539`, `broadsword:bench/coder/harness.py:78-97`, `broadsword:scripts/cold_move.py:1462-1487`
  - s13D15, File locking (OS advisory locks vs lockfile creation): `broadsword:crates/broadsword/src/lock.rs:18-190`, `core/asset-db/src/lock.rs:16,50-245`, `broadsword:scripts/chores/locking.py`, `broadsword:scripts/stage_linux_native.py:43`

#### U120 Per-worktree build folders

- **Standard:** One naming and ownership rule in Rust and Python
- **Rating:** value 3, effort M, risk med, rank 84. Keep both: partly. Plan: none.
- **Differences and reason:** Only the Python version records which worktree owns a folder, which guards against running the wrong build. Keep both languages, and test them with the same examples.
- **Implementations:**
  - s12D02, Per-worktree Cargo target isolation (`bs-target-*`): `broadsword:crates/broadsword/src/cargo_target.rs:14-137`, `broadsword:scripts/chores/_cargo_target.py:16-119`, `broadsword:crates/broadsword-ui/src/artifacts.rs:88-105, 415-430`

#### U121 Layer-rule checker

- **Standard:** `broadsword:crates/broadsword/src/deprule.rs`, with path-based layers
- **Rating:** value 3, effort M, risk med, rank 85. Keep both: no. Plan: none.
- **Differences and reason:** Two checkers enforce overlapping parts of the same rule, and only one checks that `foundation` has no dependencies.
- **Implementations:**
  - s12D03, ADR 0005 4-layer DAG dependency & cycle checker: `broadsword:crates/broadsword/src/deprule.rs:108-250`, `broadsword:scripts/forge_merge.py:106-350`

#### U122 Choosing which tests to run

- **Standard:** `broadsword:crates/broadsword/src/affected.rs`
- **Rating:** value 4, effort M, risk med, rank 52. Keep both: no. Plan: none.
- **Differences and reason:** `merge.py:123` picks only changed crates and not the crates that depend on them, so a break can pass. The Rust version follows dependents.
- **Checked:** V13
- **Implementations:**
  - s12D04, Affected-package / scoped-test selection: `broadsword:crates/broadsword/src/affected.rs:51-250`, `broadsword:scripts/forge_merge.py:21-26, 353-482`, `broadsword:scripts/chores/suite.py:143-195`, `broadsword:scripts/chores/merge.py:114-125`

#### U123 Reading test logs

- **Standard:** `failure_summary.py` and the UI's `test_log`
- **Rating:** value 4, effort M, risk med, rank 53. Keep both: no. Plan: none.
- **Differences and reason:** Of eight readers, several miss a test program that crashes before printing a result, so a crash can look like a pass.
- **Implementations:**
  - s12D05, Rust `cargo test` & Python `unittest` log parsing: `broadsword:crates/broadsword/src/job/steps.rs:13-37`, `broadsword:crates/broadsword-ui/src/data.rs:480-750`, `broadsword:scripts/verify_swarm.py:55-68`, `broadsword:scripts/chores/suite.py:225-287, 330-346`, `broadsword:scripts/chores/nvidia.py:72`, `broadsword:clients/openai_mcp.py:446-475`, `broadsword:bench/coder/harness.py:173`, `scripts/check_native_suites.py:26-31`

#### U124 Agent transcript reading

- **Standard:** `scripts/chores/_transcript.py`
- **Rating:** value 3, effort M, risk med, rank 86. Keep both: no. Plan: none.
- **Differences and reason:** Eight readers cover different agents and file types. Totals depend on which one is used.
- **Implementations:**
  - s12D06, Agent session transcript discovery, JSONL parsing & shell-command splitting: `broadsword:scripts/chores/_transcript.py:29-400`, `broadsword:scripts/chores/stale.py:61-650`, `broadsword:scripts/chores/compaction.py:45-180`, `broadsword:scripts/chores/repeats.py:27-160`, `broadsword:scripts/chores/_effort.py:65-120`, `broadsword:scripts/chores/_overhead.py:66-319`, `broadsword:scripts/chores/_adoption.py:92-190`, `broadsword:bench/drift/clients.py:114-180`

#### U125 Licence rules

- **Standard:** One shared policy module
- **Rating:** value 4, effort M, risk high, rank 54. Keep both: no. Plan: none.
- **Differences and reason:** Four allow-lists disagree. `native_deps.py:259` rejects a choice such as `MIT OR GPL-2.0` even though MIT may be picked. Lazlo should approve the merged list, because it is a policy.
- **Checked:** V15
- **Implementations:**
  - s12D08, SPDX / Zero-GPL license policy & allow-list validation: `broadsword:scripts/native_deps.py:45-95, 250-305`, `broadsword:scripts/check_licenses.py:41-170`, `broadsword:scripts/linux_notices.py:67, 144-205`, `broadsword:scripts/tech_acq.py:144-205`

#### U126 Disk clean-up rules

- **Standard:** `cleanup.rs` for running; one Python rule list
- **Rating:** value 2, effort M, risk med, rank 105. Keep both: no. Plan: none.
- **Differences and reason:** The two Python tools protect different folders, so their advice can conflict. `chores/scratch.py` only lists files; `housekeeping.py` can delete.
- **Implementations:**
  - s12D09, Storage audit & scratch/build cleanup: `broadsword:crates/broadsword/src/cleanup.rs`, `broadsword:scripts/housekeeping.py:1-1742`, `broadsword:scripts/chores/scratch.py:16-267`, `broadsword:scripts/cold_move.py`

#### U127 Python readers of `broadsword.toml`

- **Standard:** One loader that matches `config.rs`
- **Rating:** value 3, effort S, risk low, rank 26. Keep both: no. Plan: none.
- **Differences and reason:** Some fall back to defaults without a message and skip the folder-safety check.
- **Implementations:**
  - s12D11, `broadsword.toml` parsing & settings validation: `broadsword:crates/broadsword/src/config.rs:106-530`, `broadsword:clients/openai_mcp.py:161-168`, `broadsword:clients/codex_coder.py:111-125`, `broadsword:clients/openai_review.py:451-474`, `broadsword:scripts/stale_claims.py:59-69`, `broadsword:scripts/hotspots.py:53-65`, `broadsword:scripts/housekeeping.py:406-440`, `broadsword:scripts/shadow_canary.py:209-215, 552`, `broadsword:scripts/native_deps.py`

#### U128 Task record files

- **Standard:** One Python reader that matches `record.rs`
- **Rating:** value 3, effort S, risk med, rank 28. Keep both: no. Plan: none.
- **Differences and reason:** Three readers do not decode escaped line breaks, and one misses whole-project claims.
- **Implementations:**
  - s12D12, `.task`/`.rec`/`.entry` record parsing & board claim rules: `broadsword:crates/broadsword/src/record.rs:66-135`, `broadsword:crates/broadsword/src/task/claims.rs:10-115`, `broadsword:clients/codex_coder.py:148-174, 243-290`, `broadsword:scripts/stale_claims.py:72-84`, `broadsword:scripts/hotspots.py:114-169`, `broadsword:scripts/dev_metrics.py:61-67`

#### U129 Lists of secret names to hide

- **Standard:** Rust `scrub.rs` rules, with one Python copy checked against them
- **Rating:** value 5, effort M, risk med, rank 35. Keep both: no. Plan: none.
- **Differences and reason:** The comment in `openai_mcp.py:287` says "same secret names as scrub.rs", but the lists differ. Names such as private keys, database addresses and cloud keys are missing in Python, so they could reach child programs or logs. Test both against one shared list.
- **Checked:** V9
- **Implementations:**
  - s12D13, Secret-name scrubbing, `.env` parsing & text redaction: `broadsword:crates/broadsword/src/scrub.rs:34-240`, `broadsword:clients/openai_mcp.py:51-118, 287-305`, `broadsword:clients/openai_review.py:130-146`, `broadsword:bench/cli_result.py:9-18`, `broadsword:bench/drift/clients.py:37-45`

#### U130 Finding the main checkout, and small Python helpers

- **Standard:** One small shared module
- **Rating:** value 2, effort S, risk low, rank 63. Keep both: partly. Plan: none.
- **Differences and reason:** Ten versions fail in different ways. `native_deps.py` must stay a single file because Forge runs it alone.
- **Implementations:**
  - s12D14, Main-checkout root discovery (linked Git worktrees): `broadsword:crates/broadsword/src/config.rs:640-670`, `broadsword:clients/openai_mcp.py:141-158`, `broadsword:scripts/review_costs.py:18-29`, `broadsword:scripts/dev_metrics.py:47-57`, `broadsword:scripts/baseline.py:107-116`, `broadsword:scripts/stale_claims.py:175-179`, `broadsword:scripts/hotspots.py:68-72`, `broadsword:scripts/stage_linux_native.py:150-163`, `broadsword:scripts/linux_smoke.py:164-179`, `broadsword:scripts/broadsword-ui.sh:11-15`, `broadsword:native/build/common.sh:292-300`, `broadsword:crates/broadsword-ui/src/artifacts.rs:394-414`
  - s13D22, Broadsword Python tooling common helpers: `broadsword:scripts/check_licenses.py:71`, `broadsword:scripts/dinnerbell.py:90`, `broadsword:scripts/forge_merge.py:30`, `broadsword:scripts/linux_smoke.py:157`, `broadsword:scripts/native_deps.py:187`, `broadsword:scripts/stage_linux_native.py:128`, `broadsword:scripts/tech_acq.py:99`, `broadsword:scripts/verify_swarm.py:236`, `scripts/native_deps.py:192`, `broadsword:scripts/cold_move.py:706,714`, `broadsword:scripts/test_hotspots.py:28`, `broadsword:scripts/native_deps.py`, and 1 more

#### U131 List of Python tests to run

- **Standard:** Automatic discovery
- **Rating:** value 4, effort S, risk low, rank 6. Keep both: no. Plan: none.
- **Differences and reason:** `broadsword.toml` lists 33 of 83 test files, so `broadsword test` misses most of them. CI discovers `scripts` and `clients` but not `bench`. Turning discovery on may show failures that are already there; fix those rather than excluding them.
- **Checked:** V14
- **Implementations:**
  - s12D16, Python test-suite runner lists & CI discovery: `broadsword:crates/broadsword/src/job/python.rs`, `broadsword:.github/workflows/ci.yml:45, 53, 103, 106`, `broadsword:scripts/chores/suite.py:39-44`, `broadsword:scripts/verify_swarm.py:330-460`

#### U132 Reviewer prompt protection and OpenAI calls

- **Standard:** `run.py::build_prompt` and the client in `openai_mcp.py`
- **Rating:** value 5, effort S, risk low, rank 2. Keep both: no. Plan: none.
- **Differences and reason:** The OpenAI and Codex reviewer runs tell the model to distrust text inside special markers but never add the markers, so text in a reviewed change can pose as instructions. The `/responses` call also sends its content without removing secrets. The safe versions of both already exist. Older benchmark scores will not be directly comparable afterwards.
- **Checked:** V7, V8
- **Implementations:**
  - s12D17, OpenAI HTTP client, payload builder & reviewer prompt fencing: `broadsword:clients/openai_mcp.py:623-696`, `broadsword:bench/reviewer/run_openai.py:89-135`, `broadsword:bench/reviewer/run_openai.py:72-86`, `broadsword:bench/coder/openai_provider.py:112-124`, `broadsword:bench/reviewer/run.py:33-44`, `broadsword:bench/reviewer/run_openai.py:67-69`, `broadsword:bench/reviewer/run_codex.py:88`

#### U133 AI spending records and prices

- **Standard:** One ledger reader; prices in `bench/models.json`
- **Rating:** value 3, effort S, risk med, rank 29. Keep both: no. Plan: none.
- **Differences and reason:** The two readers treat unknown labels and negative amounts differently, so totals and the daily limit can disagree.
- **Checked:** V74
- **Implementations:**
  - s12D18, GPT spend ledger parsing & model pricing tables: `broadsword:clients/openai_review.py:552-571`, `broadsword:scripts/usage_sum.py:29-48`, `broadsword:bench/models.json:1-19`, `clients/openai_review.py:482-498`, `bench/reviewer/run_openai.py:32-57`, `broadsword:scripts/chores/_rates.py:92-155`, `broadsword:crates/broadsword-ui/src/data.rs:30-55`, `broadsword:scripts/chores/_reports.py`, `broadsword:scripts/chores/stale.py:534-547`

#### U134 Python safe file writing

- **Standard:** One `fs_safety` helper
- **Rating:** value 3, effort M, risk med, rank 87. Keep both: partly. Plan: none.
- **Differences and reason:** More than ten versions differ on Windows drive prefixes and flushing. The same stand-alone rule for `native_deps.py` applies.
- **Implementations:**
  - s12D19, Safe relative-path / symlink-ancestor checks & atomic file writes: `broadsword:crates/broadsword/src/config.rs:344-365`, `broadsword:crates/broadsword/src/config.rs:514-530`, `broadsword:scripts/native_deps.py:211-230`, `broadsword:scripts/linux_notices.py:133-138, 195-245`, `broadsword:scripts/forge_pin_sync.py:194-248`, `broadsword:scripts/stage_linux_native.py:166-171`, `broadsword:scripts/linux_smoke.py:182-190`, `broadsword:scripts/stale_claims.py:44-56`, `broadsword:clients/codex_coder.py:128-146`, `broadsword:crates/broadsword/src/record.rs:133-147`, `broadsword:crates/broadsword/src/buildsrc/mainbins.rs:316`, `broadsword:crates/broadsword/src/install.rs:85-97`, and 10 more

#### U135 Checking and stopping processes

- **Standard:** `wait.py::_alive` and `harness.py::kill_tree`
- **Rating:** value 3, effort S, risk med, rank 30. Keep both: no. Plan: none.
- **Differences and reason:** `openai_mcp.py:276` leaves grandchildren running on Linux. `openai_review.py:591` lacks a 64-bit Windows fix already made in `wait.py`. Both correct versions exist.
- **Checked:** V10
- **Implementations:**
  - s12D21, Process liveness, process-tree killing & Linux memory probes: `broadsword:scripts/chores/wait.py:92-138`, `broadsword:clients/openai_review.py:591-614`, `broadsword:scripts/chores/scratch.py:86-94`, `broadsword:bench/coder/harness.py:67-75`, `broadsword:clients/openai_mcp.py:280-288`, `broadsword:crates/broadsword/src/job/child.rs`, `broadsword:crates/broadsword/src/sys/linux_memory.rs:1-170`, `broadsword:scripts/chores/locking.py:36-43`, `broadsword:scripts/chores/_nvidia_watch.py:25`, `broadsword:native/build/common.sh:260`

## 10. Caveats

- The findings came from Gemini agents. I checked a sample, not every citation, and the remaining claims are theirs.
- Citations match the two audited commits and will move as the code changes.
- Nothing was built or run. Statements about Windows behaviour and about tests passing or failing come from reading the code.
- I did not check whether the Forge repository and its build artifacts are public. That decides how urgent the Kitchen_set upload is.
- I did not work out which later nightly jobs need Kitchen_set. They do not fetch it today, so they may depend on the uploaded copy.
- Some merges change output slightly, such as colours, loudness, audio samples and random sequences. Expected results in tests should change only after someone confirms that the new value is right.
- Before any module is deleted, it should be listed for Lazlo, including the unused renderer and the older game set.
- Effort sizes are estimates from reading. Counts such as "more than 25 copies" come from the reports unless section 2 confirms them.
- The comment totals cover what the agents flagged. They are not a full list of every comment in the tree.
