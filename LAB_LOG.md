# Lab log

One entry per session, newest first. At the end of each stage, three lessons for that stage go at the top.

### Three Stage 7 Reforging Lessons

1. **Empirical challenger probes catch dead safety defenses that green unit tests miss.** Unit tests on `RollingRedactor` and `check_licenses.py` all passed, yet cold-start empirical challengers found `RollingRedactor` sitting unwired (`#[allow(dead_code)]`) with a CRLF chunk-boundary leak, `desktop-studio::export_media_mp4` shelling out to ambient GPL `libx264` `ffmpeg`, `loop_breaker` unreachable across queue re-adds, `compute_free_rms` swallowing `NaN` via `0.0_f32.max(NaN)`, and `5` bypasses across evidence/license gates. Selective mutation testing (`M-FORGE-WASM-01` caught a missing `NaN`/`±Inf` WASM test!) plus adversarial bypass probing must remain routine before calling any gate complete.
2. **Every performance or neural-solver claim requires matched-work strong classical baselines on idle release hardware.** Comparing NeDO (`102,531` MACs/vert/iter) against un-preconditioned unit-stepped CG hid a `187x–621x` CPU wall-clock loss on `MeshFairingProblem` vs PR-NCG, L-BFGS, and `faer` Newton-LLT, plus `~1e-7` late stagnation and `330.6x` scale sensitivity. Similarly, `SymplecticEuler` `ParallelColored` lost across `28–49,570` beams because per-substep work (`<= 0.364 ms`) is smaller than two condvar barriers, while `FaerCholesky` flipped from `0.725x` loss (`576` DOF) to `2.523x` win (`1,620` DOF). Storing all 4 families in one schema-checked `STAGE7_BENCHMARK_RESULTS.json` with explicit `losing_cases` prevents narrative drift or later overwrite.
3. **Cold-start cross-OS ULP diffs and honest missing-toolchain reporting beat silent workarounds.** The 4-test Linux crash-sim lockstep mismatch boiled down to a single 1-ULP difference between Windows `ucrtbase` `f64::tanh` and Linux `glibc` `libm` in `rolling_resistance_moment`, deterministically eliminated across OSes with pure-Rust `libm`. Where a local environment lacks `rustc`/`cargo` (WSL Ubuntu) or `sccache`/`cargo-nextest`, recording `BLOCKED / ABSENT` honestly and testing only real present targets (`198/198` `clients`, `817/817` `scripts` in WSL) preserves verification trust.

## 2026-12-12 — Stage 7 Reforging (Waves 7A–7J, M7 Qualification, Gate 2 & Repair Rounds 1–2)

- **Stage:** Stage 7 Reforging (`Broadsword@8371ca1 -> 6c6dab6` + M7 closeout; `projects/forge@3f4086e -> ab17c48`; `C:\Users\setup\Desktop\LL@93aa30c` strictly read-only untouched).
- **Models and roles:** Multi-milestone parallel teamwork orchestration (`max_agents = 2`, disjoint file ownership) followed by cold-start Gate 1 empirical verification, 4 independent Reviewer Shards (no implementation transcripts), 2 Empirical Challenger Shards (`23558069` & `25ff4f2e`), and Repair Rounds 1 (`a0c7b1a`/`6c6dab6` root, `601705d` Forge) & 2 (`ab17c48` Forge `cpu.rs:729` Clippy ratchet).
- **Result:** Consolidated 455k-LOC `projects/forge` into an independent (`forge.toml` / `FORGE_NATIVE_ROOT`), 63-crate ADR 0005 workspace (`0` DAG violations, `0` unallowlisted duplicates, edition 2024, `undocumented_unsafe_blocks = "deny"`, `[profile.release]` thin-LTO, `324` external crates + `10` Zero-GPL native bundles, `desktop-studio::export_media_mp4` LGPL `libopenh264`), changed the root harness (`lib.rs`, `GitCmd`, memoised `child_env`, concurrent `mcp.rs`, commit-charge `slot_gate.rs`, `--lib` subset `38.90s` warm, Tier 0 preset `68.46s`, `RollingRedactor` live streaming, `prev_blocking` loop breaker), killed `12/12` selective mutants, fixed `nedo_soft_body.rs` teardown crash, unified `STAGE7_BENCHMARK_RESULTS.json` (`20/20` input hashes matched, raw timings unbound), passed Gate 1 R3 (`PASS_WITH_CAVEATS`: `84 <= 84` Clippy ratchet, `2407/2407` Forge Run 2 after `1/7` transient Windows `os error 5` race in `asset-db::watcher_cache` that passed `5/5` isolated repeats; `941/941` + `46/46` root; WSL `198/198` + `817/817`), and reconciled `76/86` external-review findings (`2 in_progress`, `1 open`, `5 deferred_user_auth`, `2 rejected_with_rationale`).
- **What went wrong and what fixed it:** Gate 2 caught `[F-S3-01]` (M5b-2 overwriting M3's benchmark JSON), `RollingRedactor` unwired/`#[allow(dead_code)]`, bare GPL `ffmpeg` in `desktop-studio`, `loop_breaker` missing `prev_blocking`, `compute_free_rms` `0.0.max(NaN)==0.0`, and 8 license/evidence gate bypasses — all repaired in R1 (`a0c7b1a`/`6c6dab6`/`601705d`). Gate 1 post-R1 then caught one regression (`numerics` `21 > 20` Clippy warning cap in `cpu.rs:729`), immediately fixed in R2 (`ab17c48`).
- **Git / local-only discipline:** Strictly local commits (`0` pushes, `0` destructive `git gc`, `0` unilateral licenses; baseline tags `stage7-baseline-root` & `stage7-baseline-forge` preserved; archival sibling repos `projects/{foundation,render,crash-sim}` untouched).

## 2026-12-02 — Interior 3D Voronoi cells (not merged)

- **Stage:** 6, node 3.4 Destruction. Status in `ROADMAP.md` stays `not started`. This session did not edit that row and did not add a tag. The done-when line (a wall shatters into rigid chunks that settle) is what the prism layer already did; this session replaces the prisms with a volumetric partition and does not call the node done.
- **Models:** Grok 4.7 as the coder. No reviewer has passed the branch.
- **Result:** crash-sim `cursor/interior-voronoi-3d-d9b4` (https://github.com/Ryvexuz/crash-sim/pull/29). The first commit `13c61d0` cut the convex hull with interior R3 seeds, but the clip rebuilt each cell with an incremental hull. A 0.2 m by 0.4 m group with one corner at y = 1.8 shattered at h = 0.01 and at the neighbouring halved steps, and was refused at h = 0.01/1024 with "a Voronoi cell clipped to nothing". The hull volume was about 0.043 m³ and the seeds were inside. The failing cut kept 12 points and the incremental hull was not closed (22 faces; a 12-vertex convex mesh has 20). That was not the 1e-8 sliver rule. Commit `f0b2b0e` clips the existing mesh and caps the hole with the opposite winding. Coplanar points share one face. A mesh is kept only when every edge has two faces of opposite winding and V − E + F = 2. The cut fills the hull for that wall because `tests/voronoi_sweep.rs` now runs it at every halved step from h = 0.01 through h = 0.01/1024 and the cells match an independent hull within 1e-6 relative in volume, 1e-6 m in the centroid, and 1e-5 relative in inertia. The `voronoi` line is unchanged (3 to 16 seeds). No new crate. `spade` is no longer a direct dependency. `meshless_voronoi` was not used (LGPL backends). `voronoid` was not used. Accent 7504 was not used. Rio 7751 was not read. The frozen Stage 6 margins were not edited.
- **Tests:** Linux, Rust 1.100.1. The geometry tests, `tests/voronoi.rs`, `tests/voronoi_volume.rs`, and `tests/voronoi_sweep.rs` passed. The full locked suite on `13c61d0` had four failures, the same four that fail on main: `follow_pair_had_impulse_before_refusal`, `pair_0_7_1_238_stays_above_the_bound`, `penetration_replay_passes_1714`, `rear_end_replay_matches_the_network_run`. They were not edited. Two cars 30 m apart finish `advance_on_sweep` after the nominal step is bisected. A witness beam that fails the strain check still rolls the shatter back to the pre-step positions. The first rollback test never reached that bisect, because its witness failed before contact.
- **What went wrong and what fixed it:** `cargo fmt` from Rust 1.100.1 reformatted unrelated crash-sim files. Those edits were checked out before the commit. The multi-car rollback test first called `MultiSim::advance`, which does not restore a failed step. The restoring path is `advance_on_sweep`. The review then found the open mesh. Rebuilding a convex hull from the clipped points was the wrong place to recover topology. The cap now follows the hole. Broadsword CI on the first notes commit failed five Windows tests in `crates/broadsword/tests/buildsrc.rs` about a running `markprobe.exe`. This branch does not change that code. Main at `9fac2a6` had passed the same workflow, and the rerun of the notes branch passed. Those tests were not edited.
- **Git commands beyond a plain commit:** `git checkout -b cursor/interior-voronoi-3d-d9b4` created the crash-sim branch from that repo's `main`. `git push -u origin cursor/interior-voronoi-3d-d9b4` published it and did not move `main`. On Broadsword, `git clone` into a throwaway directory and `git checkout -b cursor/voronoi-3d-lab-d9b4` created this note's branch from `9fac2a6`. The push publishes the branch and does not move Broadsword `main`. A later commit on the same branch records the Windows `buildsrc` CI failure and is pushed the same way. The crash-sim fix commit `f0b2b0e` is pushed to the same feature branch and does not move `main`.
- **Rough cost and time:** no paid API calls. Rust 1.100.1 was already the toolchain crash-sim needs. The locked test suite took about 16 minutes after the crate was built.
- **One lesson about AI development:** a conservation test that compares a routine to itself will pass even when both are wrong. The box inertia and the corner-tetrahedron integral are independent of the clipper, and the clipper is then required to add back to that solid.

## 2026-12-01 — Node 5.3 agent session (not merged)

- **Stage:** 2 and 12, node 5.3 AI agent layer. Status is in progress. The done-when line is not met.
- **Models:** Grok 4.7 as the coder. No reviewer has passed the branch.
- **Result:** crash-sim commit `b9474bf` on `cursor/agent-sim-api-358c` (https://github.com/Ryvexuz/crash-sim/pull/23). `crash-sim agent` is JSON-RPC; `--mcp` is the same five tools. 15 integration tests and 1 library test passed on Linux, Rust 1.100.1. `serde_json` 1.0.154 and `sha2` 0.10.9 are MIT OR Apache-2.0. `rmcp` 3.12 is Apache-2.0 (residual MIT, docs CC-BY-4.0) and was not linked. No Stage 6 margin was edited. The note is `docs/nodes/5.3.md`.
- **What went wrong and what fixed it:** `Sim::from_body` returns the wheels error with an empty sample list, and the summary ran first, so the agent saw "no samples" instead of the wheels refusal. The empty-run path now returns the solver's reason. A `cargo fmt` invocation reformatted unrelated crash-sim files; those edits were checked out of the commit before it was made.
- **Git commands beyond a plain commit:** `git clone` of crash-sim made a local copy so the session could build on the solver (the Broadsword checkout does not contain that repo). `git checkout -b cursor/agent-sim-api-358c` created the review branch from that clone's `main`. `git push -u origin cursor/agent-sim-api-358c` published the branch and did not move crash-sim `main`. The first push was rejected; after access to the repo was granted, `git remote set-url` pointed origin at the plain GitHub URL so the refreshed credential was used, and the push succeeded. On Broadsword, `git fetch origin main` updated the remote-tracking ref, and `git checkout -b cursor/agent-layer-5-3-358c origin/main` created this note's branch from that commit (`75fc064`).
- **Rough cost and time:** no paid API calls. Rust 1.100.1 was installed because crash-sim's `ezpz` dependency needs a newer toolchain than 1.83. The agent tests themselves finished in under a second after the crate was built.
- **One lesson about AI development:** a comparison tool that invents a default margin will be read as the project's bar. Returning `unjudged` until the caller sends the numbers keeps the frozen Stage 6 margins in the one place that already owns them.

## 2026-12-01 — Timeline waiver, repo split, glTF directory player (not merged)

- **Stage:** 9 for the timeline (node 1.8) and 4 for the renderer (node 2.5). Neither node is done.
- **Models:** Grok 4.7 wrote both branches. An independent reviewer is still required before either merge.
- **Result:** `ROADMAP.md` records Lazlo's waiver of nodes 1.5 and 0.6 for the headless timeline view and the local undo stack, and what re-opens it. `projects/timeline` is still in this repo. `publish/timeline.bundle` is a `git subtree split -P projects/timeline` of that directory (source commit `5c99864`, merged as `75fc064`). The time base and `timeline_v1.tl` bytes match. Creating `Ryvexuz/timeline` was not possible with read-only GitHub access. The directory player is `play_gltf_directory` on `cursor/gltf-directory-player-42af` (base `render-master` at `78fd6a3`). It reads `manifest.txt` and only `frame_NNNNNN.gltf` inside the manifest's frame count.
- **Tests:** timeline, tracked tree and a clone of the bundle, `cargo test --offline` on Rust 1.83: 27 passed, 0 failed. Renderer suite on the player branch: 105 passed, 0 failed (98 before, plus 7 directory-player tests). `window_smoke` still runs 0 tests on Linux. Golden images and the Lambert path were not edited. `broadsword test` was not used: the Linux disk query still reports 0 free bytes.
- **What went wrong and what fixed it:** the first player tests did not compile because `unwrap_err` needs `Debug` on the success type. `PlayedGltf` now derives `Debug`. The bundle's first ref was the split branch name, so a plain `git clone` had no checkout. The bundle was rewritten so `main` and `HEAD` point at the split commit.
- **Git commands beyond a plain commit:** `git fetch origin render-master` updated the remote-tracking ref for the renderer history, which is not on `main`. `git worktree add -b cursor/gltf-directory-player-42af` checked that history out beside this branch so the player could be committed without mixing it into the Broadsword tree. `git subtree split -P projects/timeline` built a commit whose root is that directory, keeping the original message and author, and did not rewrite this repo. `git bundle create` packed that commit into `publish/timeline.bundle`. `git branch -D split/timeline-publish` deleted only the local helper branch after the bundle verified. `git clone` of the bundle was a throwaway check in `/tmp`.
- **Rough cost and time:** no paid API calls. Crate download for the renderer (`gltf` 1.4.1 and its dependencies) was the network use.
- **One lesson about AI development:** a status note that names a branch goes stale the moment that branch merges somewhere else. The 2.5 note still said graphics v2 was unmerged after `render-master` had the merge. The fix is to name the commit that is the HEAD, and to leave a not-yet-merged player named as not-yet-merged.

## 2026-12-01 — Node 1.8 timeline slice (not merged)

- **Stage:** 9, node 1.8 timeline framework. Status stays in progress.
- **Models:** Grok 4.7 as the coder. No reviewer has passed the branch.
- **Result:** `projects/timeline` is a std-only crate tracked in Broadsword. One view drives an animation track, a synthetic tone and a synthetic frame. `cargo test --offline --manifest-path projects/timeline/Cargo.toml` on Rust 1.83: 27 passed, 0 failed. WAV and PPM dumps are in the same suite. Details and the gaps are in `projects/timeline/docs/LIMITS.md`.
- **What went wrong and what fixed it:** the v1 fixture wrote Bezier and Hermite handles as a separate word, and the parser expects one token (`bezier:0.25,0,0.75,1`). The round trip failed with `BadHandles` until the fixture matched the writer. The draw-list golden had keyframes after every clip; the view emits each track's keys right after that track's clips. The golden was updated to that order. The one-hour playhead landed exactly on the end of a 3600-second clip, which is outside the half-open range, so the clip is one frame longer.
- **Git commands beyond a plain commit:** `git fetch origin main` updated the remote-tracking ref so the branch started from the current main (`8c79b7b`). `git checkout -b cursor/timeline-media-2251` created this branch from that commit. `git push -u origin cursor/timeline-media-2251` publishes the branch for review and does not move main.
- **Rough cost and time:** no paid API calls. Rust 1.89 was installed so Broadsword itself could compile (`File::try_lock` is not in Rust 1.83). The timeline crate tests run on 1.83.
- **One lesson about AI development:** a done-when line that says "widget" and "video" is easy to satisfy with a struct and a generated frame. The tests that bite are the ones with an independent expected value (a Python golden, a literal frame index, a bit-identical block size). A draw list compared only to its own first printout does not prove the picture is right, so the limit doc says nobody looked.

## 2026-11-30 — Graphics v2 on the render repo (not merged)

- **Stage:** 4, graphics v2. Node 2.5 stays in progress. The Lambert path is untouched.
- **Models:** Grok 4.7 as the coder for this session. No reviewer has passed the branch; the PR is open and not merged.
- **Result:** `projects/render` commit `52f66a7` adds Cook-Torrance metallic-roughness, sRGB and Khronos PBR Neutral tonemapping, a glTF 2.0 loader (`gltf` 1.4.1, MIT OR Apache-2.0; `image` pinned at 0.25.2 because later 0.25 releases need Rust 1.85), hemispherical ambient, a split-sum procedural sky, PCF, and optional 2× supersampling. `cargo test --offline` on that branch: 97 tests passed, 0 failed (the two Windows-only binaries run 0 tests on Linux). Before/after PPMs from `examples/pbr_preview.rs`.
- **What went wrong and what fixed it:** the first `image` 0.25 resolution pulled `moxcms`, which needs Cargo edition 2024, and this toolchain is Rust 1.83. Pinning `image` to 0.25.2 made the glTF texture decoders build. The glTF crate also refuses a POSITION accessor with no min/max, so the fixture carries both.
- **Git commands beyond a plain commit:** `git worktree add -b cursor/graphics-v2-pbr-785a` checked the render backup branch `render-master` out beside this repo, because that history is not on `main`. `git push` of that branch publishes the review branch and does not move `render-master`.
- **Rough cost and time:** no paid API calls. The crate download and the test suite are the whole run.
- **One lesson about AI development:** a graphics change that edits the old shading path will repaint every golden image and hide whether the new path is actually better. Keeping Lambert byte-identical, and judging PBR with formulas and a picture, made the regression obvious when the shadow filter patterned the cube.
- **Review fix:** node 2.5's evidence stays `raster.rs` and `commit:projects/render@30c92c4`. The graphics v2 commit is named in the note as branch `cursor/graphics-v2-pbr-785a`, because it is not on the render HEAD yet.

## 2026-11-21 — Records task t-20261121-001109-8: Stage 4 audit SERIOUS #1, #2, #4, #6

- **Stage:** 4 v1 audit follow-up (records only). Written by a Sonnet 5.5 coder from raw files; the evidence is `evidence/stage-4-v1-records.md`.
- **Result:** #1 both direct merges are on record only under a general "take the file" rule (no dated quote); the late review (t-20261121-003648, q-20261121-004802) gave b9ae9e5 a FAIL (1 REAL, fix task t-20261121-004802) and ec7a479 a PASS; #2 nothing was missing; #4 Lazlo answered "Sure" (2026-11-21 00:50Z) to Option B; t-20261121-005119-3 implements it; #6 the failed main check of q-20261118-054321 is written down with its cause unknown and the 20-run repeat of `a_second_queue_run_gets_busy_while_one_is_running` (table in the evidence file).
- **Git commands beyond a plain commit, run by coders and the orchestrator on 2026-11-20:**
  - `git worktree remove` and `git branch -d` (the orchestrator, about 18:57Z): removed an empty hand-made worktree and then its branch (the safe delete, which refuses an unmerged branch), so no stale worktree stays registered.
  - `git reset --soft HEAD~1` (an N7 coder): undid its own unpushed temporary commit and kept the changes staged, so the work could be committed again as one commit.
  - `git commit --amend --reset-author` (a viewer coder): rewrote the author of its own unpushed work-in-progress commit, which had the wrong author, before anything was queued.
  - `git checkout <branch> -- <paths>` (the codex-route coder): copied four files from the kept nb-21 branch into its worktree without merging that branch.
  - five local `git clone`s into scratch (the parallel-tests coder): made throwaway copies of the repo to use as separate measurement roots, so the measurement did not touch the real checkout; scratch is wiped after 24 hours.
- **One lesson about AI development:** a record that says "approved" needs the approver's words and a date; a paraphrase two files away from the source is a claim, not evidence.

## 2026-11-20 — PC session: Stage 6, merge train, fallback reviewer, reviewer-quality study

- **Stage:** 6 (crash sim; plans, reference data and process work for it). Written from `state/pc-progress.md` (00:00Z to 07:52Z), the queue and board listings and `git log`; nothing here is claimed merged unless `git merge-base --is-ancestor <sha> main` says so (re-checked 2026-11-20 09:15Z, main at 75f449c).
- **Models:** Opus 5.5 orchestrator and Opus coders (merge-train rebase, CI checker redesign, hook fix). Sonnet 5.5: most coders, fix rounds, adjudication and research agents, the code-mode trial. Queue gates: Haiku 5.5 (low risk), Opus 5.5 (high risk, effort high from 7926e52 on), Sonnet as the fallback gate for Opus-coded high-risk work. Fable 5.2: one tie-break on the merge train (03:24Z; tokens and cost not recorded, the row in `state/fable-usage.tsv` is empty). gpt-6.1-sol: shadow reviewer until the cap. Canary calls: gpt-6.1-astra failed (no answer, INCONCLUSIVE), gpt-6.2-astra, gpt-6.1-terra and gpt-6-astra answered.
- **Result:** merge train merged (da44a47), 16 merged in 1.83 h = 8.7/h after it started against 6.0/h (last hour) and 4.33/h (last 3 hours) before it (pc-progress 04:08Z and 07:28Z; small sample). Fallback reviewer with effort high merged (7926e52). Fresh-clone check ended `test: ok — 266 passed, 0 failed` (`scratch/fresh-clone-20261120T073618Z.txt`; it ran with a bootstrap that was still queued when this was written and has since merged as e227d12 and 92aeba1, which `git merge-base --is-ancestor` shows on main; the run itself was a clone of main at 8bdb1e2 and was not repeated on a later main).
- **What went wrong and what fixed it:**
  - Haiku rejected the 1,700-line merge train in rounds 4 to 6 with new points each time; Sonnet judged them FALSE with code quotes. Fix: loop breaker (adjudicate, then escalate once), a Fable tie-break, then the train was re-boarded after the fallback reviewer landed and gated by Sonnet. It merged.
  - The replay baseline for the reviewer prompt block was biased: its REAL labels came from the same Haiku reviews, so Haiku scored 20 of 20 by construction. A fresh run of the current prompt caught 7 of 20. Fix: a second run per arm. B2 was kept by judgement (wrong rejects 1.0 vs 4.0 per arm); no keep rule was written down beforehand, and recall fell from 8.0 to 7.5 of 20, so the keep is open in the RETRO ledger.
  - My brief sent a research agent to write an evidence file in the main checkout. The untracked file blocked the queue and 8 entries sat BLOCKED from about 04:4xZ to 05:16Z. Fix: moved with `mv`; the rule that briefs for non-coder agents name scratch/ or state/staging/ only is NOT YET IN FORCE (SPEC_CHECKLIST item: board task t-20261120-075642, check with `broadsword task show t-20261120-075642`); until it merges, nothing enforces it.
  - Plain `queue run` drains the whole queue, so the priority file was never read mid-drain. Fix: cancelled and re-added the entries in order.
  - A hand-written YAML checker for the CI workflow failed four review rounds with a new bypass each time. Fix: an exact byte pin of the approved file (the harness shows 0 of 20 bypasses; the old versions 20, 16, 12 and 9).
  - Briefs missed claims three times (F3, F5, F9); each coder stopped before code and was re-boarded.
  - The GPT cap was reached at 04:24Z; shadows were skipped after that and the Sol replay moved to 2026-11-21.
- **Git commands beyond a plain commit:**
  - `git cherry-pick fefe8b1..45c155d` (Opus coder, train re-board): replays the 11 train commits onto the new main so they could be resolved against the fallback reviewer.
  - `git clone` of main into `scratch/` (fresh_clone_check): proves the documented one command works from nothing but the repo.
  - `git merge-base --is-ancestor <sha> main` and `git rev-list --count`: used by the housekeeper to check that a sha is really on main before the records call it merged (read-only).
  - `git worktree remove` (queue, after each merge): deletes the merged task's worktree.
- **Rough cost and time:** about 8 hours of session. GPT overflow: $20.16 of the $20 cap on 37 calls (to 04:24Z, pc-progress). Haiku prompt-block replay about $3.5 in total (pc-progress: arms $0.74 to $0.76 each, second runs about $0.22 each). Code-mode trial: input 2.15M tokens vs 3.86M, output 40k vs 51k (not like-for-like). Coder, orchestrator and Fable cost not measured here (no figure available to the housekeeper).
- **One lesson about AI development:** a baseline built from the same reviews that created the labels is biased: it made the Haiku gate look 100% accurate, and only a fresh run of the unchanged prompt (7 of 20) showed that the "recall floor" was set against a ceiling the reviewer never reached.

## 2026-11-19 — PC session: Stage 4 v1 close, shadow sandbox, secret files, scale-up test

- **Stage:** 4 v1 closed and tagged; Stage 6 milestone 1 started (crash sim).
- **Models:** Opus 5.5 orchestrator. Coders: Sonnet 5.5 (most tasks), Opus 5.5 high (Stage 6 done checks, shadow sandbox, secret files, ADR). Queue gates: Haiku (low risk), Opus (high risk). Sonnet 5.5 high as a hand-run security reviewer for Opus-written security code. Fable 5.2: the nb-06 decisive review (Lazlo's choice), the Stage 4 audit and one security review (now rare-only by Lazlo's rule). gpt-6.2-astra: two audit sweeps through Codex. gpt-5.6-sol then gpt-6.1-sol: shadow reviewer. Haiku: shadow-finding verdicts, a benchmark run.
- **Throughput:** 20 merges in the 17:00-21:30 UTC window measured by scripts/baseline.py (4.45/h), first-pass FAIL 45%, no reverts, no failed checks on main.
- **What went wrong and what fixed it:**
  - The Codex shadow reviewer could read any file by absolute path (canary). Shadow off (Lazlo), then Codex with no tools offered, proven by a canary with an offline leg; an independent review found an apply_patch read oracle in the first fix.
  - My safety-stop commit broke a test on main: I ran `status`, not the full suite. Fixed through the queue; carry item to enforce a full check before any direct commit.
  - `prove.py` inside `broadsword run` deadlocked all builds for 15 minutes (nested build lock); cleared by the lock-wait timeout.
  - Board claim edits silently failed: the shell turned `\n` separators into newlines in a heredoc; redone from a script file.
  - The secret-file rule went through six security rounds (8.3 aliases, paths past 260 characters, a rollback regression, escaped records).
  - Haiku failed low-risk Python tooling repeatedly on new or refuted points; rule 34 stopped each loop with one stronger review.
- **Git commands beyond a plain commit:**
  - `git merge --ff-only <sha>` (nb-06, nb-19, the records allow-list): moves main to an already-reviewed commit without a merge commit, with the queue idle.
  - `git tag -a stage-4-v1-done -m ...` (main and render): an annotated, dated marker on the verified stage commit.
  - `git fetch origin main` then `git merge --no-ff origin/main`: brought the project thread's two records commits from GitHub without rewriting the 42 local commits the queue records point to.
  - `git push origin main <tag>` and `git -C projects/<p> push <url> <branch>:refs/heads/<name>` (Lazlo's explicit OK): off-drive backup; render's tag pushed as `render/stage-4-v1-done` to avoid a name clash.
  - `git rebase main` in task worktrees before direct merges: replays the task's commits on the current main.
- **Rough cost and time:** about 4.5 hours of pipeline. Queue reviews about $0.41 per merged task. Fable about 1.4M tokens; astra about 944k tokens on the ChatGPT plan; five Opus judges for the audit.
- **One lesson about AI development:** a sandbox flag is a claim, not a control. "read-only" still read every file, and the first fix still left a tool that leaked file contents by guessing. Only a canary that attacks the real setup, checked by a reviewer who did not write it, showed what the model could actually reach.

## 2026-11-18 — Session end: throughput test, Codex-first wrapper, ready to move

- **Stage:** 4 (v1 built, audit pending).
- **Models:** Opus 5.5 orchestrator; Sonnet coders (tp1, Codex-first wrapper); Opus queue reviewer; gpt-5.6-sol shadow reviewer.
- **tp1 scoped checks:** parked after two Opus FAILs on an unmeasurable done check (see RETRO). Codex-first wrapper: merged as `92d5c7c` after one fix round (Opus FAILed the first on a Windows process-tree timeout, a doubled time budget and unparseable output reported as success). A real smoke call answered with `backend: codex` on the ChatGPT plan; the first shadowed merge through Codex is the next one. Known minor: `OPENAI_API_KEY` still reaches the codex child's environment.
- **Git:** plain commits, then `git push origin` for main, tags and the two project branches (Lazlo's standing OK), as an off-drive backup before the move.
- **Lesson:** a done check must be measurable by someone before the merge. If only the installed tool can measure it, the brief has to give a route, or every review fails.

## 2026-11-18 — Late session: RAM gate, shadow reviewer, benchmark results

- **Merged through the queue:** the RAM gate (`10e9120`, Opus PASS first time) and the shadow second reviewer (`bb7375c`, Opus PASS first time).
- **Benchmarks:** 40 configurations on the hard case, blind re-scored; the OpenAI half of the single-bug cases; coding runs for Claude and part of OpenAI. All in `evidence/benchmarks-2026-11-18.md`.
- **Service-tier probe:** `fast` works through the API; `ultrafast` is refused.
- **Git:** plain commits, plus `git push origin main` and the two project branches (Lazlo's standing OK from tonight).
- **Lesson:** a benchmark score is only as fair as its scorer. Blind re-labelling moved one model from 5 to 9. Never compare models on a scorer you haven't checked against real outputs.

## 2026-11-18 — Audit fixes, Stage 4 v1, work-ahead backlog, model benchmarks

**Models and roles**
- Opus 5.5 as orchestrator.
- About 20 Sonnet coder runs this half (34 all session, about 4.4M tokens).
- Reviewers in the queue: Opus (18 reviews all session, $7.17) and Haiku (22, $0.08).
- Fable 5.2 at high effort for the full audit.
- Benchmark subjects: 10 Claude configurations and 30 OpenAI models.

**What went wrong and what fixed it**
- Every serious audit code finding is fixed and merged through the queue.
- Opus caught 5 real bugs on first passes, each fixed in a fresh-coder round. See RETRO.md for the list, and for the orchestrator's own mistakes: moving main during queue runs, racing wait loops, a mislabelled coder and an ambiguous push, the last two denied by the permission classifier.
- A coder killed its own job. The per-folder recovery block contained it to that worktree, and Lazlo approved `recover --abandon`.

**Git commands used, beyond a plain commit**
- `git rebase main` (in task worktrees, before a direct merge): replays the task's commits on top of current main.
- `git merge --ff-only task/<id>` (twice: dev_metrics and the OpenAI runner, both on Lazlo's "take the file" rule after refuted Haiku FAILs): moves main to the task's commit without a merge commit.
- `git push origin main refs/tags/stage-*` and `git -C projects/<p> push <origin url> <branch>:refs/heads/<name>` (with Lazlo's explicit OK): backs up Broadsword, and crash-sim and render as branches of the private repo.
- `git -C projects/render commit .gitattributes` (outside the queue): `*.ppm binary`, so the queue's diff of golden images stays small.

**Rough cost and time**
- About 8 hours 12 minutes of pipeline window, with 24 merged tasks.
- Reviews $7.25.
- Benchmark costs are in `state/bench-results/`. OpenAI cost is not computed, because no prices were given.

**One lesson about AI development**

Throughput came from keeping a coder working ahead, not from faster coders. The coders were never the slow part. The queue's double test run and the orchestrator's own serial steps were. Measure where the waiting is before optimising anything.

## 2026-11-18 — Audit fix B1: secrets out of checkpoints

**Models and roles**
- Opus orchestrator.
- Sonnet coder: about 174k tokens.
- Opus reviewer in the queue: $0.38, PASS.

**What went wrong and what fixed it**
- The full audit found that every job checkpoint stored `.env` as a Git object.
- The fix: secret files are never captured, restored or deleted, and only `run` takes a checkpoint.
- 23 refs held `.env`, 2 more than the audit counted, because the queue still used the old binary. All 23 were deleted with Lazlo's approval.

**Git commands used, beyond a plain commit**
- `git update-ref refs/broadsword/kept/stash-20261117-cac61fd cac61fd`: gave a dropped coder stash commit a name, so the prune below could not delete that work.
- `git update-ref -d <ref>`, once for each of the 23 refs: deleted a ref. The commit it pointed to, and the `.env` blob inside, became unreachable.
- `git reflog expire --expire-unreachable=now --all`: dropped reflog entries that could still have kept those objects alive.
- `git gc --prune=now`: removed unreachable objects from the object store immediately, instead of after the usual two weeks. Afterwards, `git cat-file -e <blob>` confirmed the `.env` blob was gone.

**Rough cost and time**
- About 15 minutes of agent time.
- $0.38 of review.

**One lesson about AI development**

When you clean up after a bug, re-derive what to clean from the rule ("every ref holding a secret"), not from the count in the report. The bug kept running between the report and the fix.

## 2026-11-18 — Stage 3 close-out: two reviewer models

**Models and roles**
- Opus orchestrator.
- 2 Sonnet coders in parallel, about 73k tokens each.
- Reviewers through the queue: Haiku ($0.0026) for the damping-stability feature, Opus ($0.0875) for the `--summary` feature.

**What went wrong and what fixed it**
- Nothing failed. Both reviews passed first time and both merged; the queue rebased the second onto the first.
- Haiku's one minor (a NaN step) did not apply once checked against the code.

**Rough cost and time**
- About 2 minutes of agent wall clock and $0.09 of reviews.

**Git commands used, beyond a plain commit**
- `git tag stage-3-done`: marks the verified end of Stage 3, so it can be found or checked out later.

**One lesson about AI development**

Writing "never pipe broadsword output" into the coder prompt cost one line, and no job was interrupted this time. A guard in the tool and a line in the brief work together: the fix stops the damage, and the line stops the habit.

## 2026-11-18 — Stage 3, milestone 4: scale-up test (max_agents 3, then 4)

**Models and roles**
- Claude Opus 5.5 as orchestrator (main session): spec, task split, merges, Broadsword fixes, done check, records.
- 7 Sonnet coders, one per task, about 72k tokens each.
- Haiku as the reviewer in the merge queue: 8 reviews, about $0.002 each (one task failed once, then passed).
- 2 headless Opus reviews of the Broadsword fixes: about $0.19 (`max_agents` cap) and $0.21 (closed-stdout fix).

**What went wrong and what fixed it**
- **`max_agents` was never enforced.** The setting was in `broadsword.toml`, but no code read it, so raising it would have tested nothing. Fixed in `16c9279`: `task start` refuses with exit 3 at the cap, across all projects. Then the cap was raised to 4 in `4349051`.
- **`| head` killed Broadsword mid-job and blocked every agent on the project.** A coder ran a job piped into `head`. The closed pipe panicked the supervisor, the record stayed `running`, and new jobs were refused until `recover`. The same coder was blocked four times, the physics-doc coder's only test run was refused, and the queue's check for the CSV task exited 3 with nothing changed. The affected coders stopped and reported, and nobody ran `recover` on another agent's job. The orchestrator confirmed the worktree was clean, ran `recover --abandon`, and re-ran the blocked checks without pipes. Root fix in `b578103`: crate-wide non-panicking print macros, with a test that fails without the fix.
- **An ambiguous brief caused a false Haiku rejection.** The brief listed public API items in parentheses, and the reviewer read the list as complete, so it rejected a call to `max_speed()`. The code was right. The brief now says "anything `pub` in src/lib.rs (for example ...)", and the same commit passed on re-queue.

**Rough cost and time**
- About 7 minutes of agent wall clock for both rounds (02:30 to 02:37 UTC). Each round's first start to last merge: 2 min 27 s at cap 3, 3 min 20 s at cap 4.
- Coders: about 72k Sonnet tokens each. Reviews: about $0.002 each in Haiku, plus the two Opus reviews above.

**Git commands used, beyond a plain commit**
- `git worktree list`: lists the worktrees Git knows about, so a leftover one would show. Run on crash-sim after the scale-up: it listed only the main checkout at `9f1b5fc`, and `git branch` showed only `main`, so no worktree or task branch was left.
- Broadsword's queue ran `git rebase <main HEAD>` and `git merge --ff-only <sha>`, as explained in the milestone 3 entry. Each task's `task done` also removed its worktree and branch, through `git worktree remove` and `git branch -d` as before.

**One lesson about AI development**

At small scale, the shared-resource failure was not build contention. It was a shared failure state: one agent's crashed job blocked everyone. Scale-up exposes blast radius before it exposes throughput, so the test for the next cap should be about what one failure can stop, not only how fast agents finish.

## 2026-11-18 — Stage 3, milestone 3: reviewer step and merge queue

**Models and roles**
- Claude Opus 5.5 as orchestrator (main session): spec, merge, done check, records.
- Sonnet as coder, first pass, commit `965d52f`: about 384k tokens, 23 min.
- Sonnet as a FRESH coder for the fix round, commit `671ca93`: about 250k tokens, 14 min. The same fresh coder made the follow-up `a173b7a`, about 3k more tokens.
- Opus as reviewer of the queue code (high risk, because it merges and rebases). First pass FAIL, about 182k tokens. Second pass PASS, about 228k cumulative.
- Haiku as the reviewer of the queue in the done check. The two real reviews cost $0.0014 and $0.0017.

**What went wrong and what fixed it**
- **Opus's first pass failed on three blockers and six minor points.**
  - B1: a commit added between check and review could be merged unchecked. The reviewer reproduced it: it killed a run mid-review, committed non-compiling code, resumed, and the code landed on main.
  - B2: `.env` values with ordinary names (`DB_PASSWORD`) reached the reviewer's prompt, and variables such as `GITHUB_PAT` reached its environment.
  - B3: `BROADSWORD_REVIEWER_CLI` could point at the shipped fake reviewer silently. The reported model was never checked, and non-JSON output was parsed as a verdict.
  - Minor, all fixed: an empty `BLOCKING:` header passed; no cap on review calls; the same task could be queued twice; model names were compared as raw text; check output was stored unredacted; an ignored `.env` blocked the queue permanently.
  - The fix round fixed all of them. 12 of the new tests fail against the old code.
- **The second pass re-ran the reproductions** and the attack attempts. One minor point remained: a copy of the fake reviewer outside the root passed as real. The follow-up fixed it.
- **The done check caught the planted bug.** The planted commit passed all 12 tests, because the flag was parsed but never used. Haiku rejected it in about 11 s, with a finding that named the line. The fix passed review and merged.
- **The merge kept the rejected commit in history.** Fast-forward merge put both `7ab23fc` (planted) and `9cd162f` (fix) on crash-sim main. The tree is correct, but the history contains a commit rejected on review. Recorded in `IDEAS.md`.
- **Known limits, documented:** a secret split across two diff lines is not redacted, and a `.env` value that is also normal code is blanked everywhere. An edit made and undone during a check can leave the tip unchanged, so the check may have run on uncommitted files. Recorded in `IDEAS.md`.
- **`claude` is not on PATH on this machine.** Real reviews need `BROADSWORD_REVIEWER_CLI` set to the install path.
- **The coder's worktree again started on the Stage 0 commit,** the ninth time.

**Rough cost and time**
- About 2 h 15 min of wall time.
- Subagent tokens: coder about 384k, fresh coder about 253k, Opus reviewer about 228k (cumulative). Real reviews in the done check: $0.0031 together.

**Git commands used, beyond a plain commit**
- Broadsword's queue code now runs these:
  - `git rebase <main HEAD>`: replays the task branch onto current main.
  - `git rebase --abort`: cancels a rebase that hit a conflict, so the branch is back at its tip.
  - `git diff --name-only --diff-filter=U`: lists the files in conflict.
  - `git diff <base>...<sha>`: the change the branch adds since it split from main. This is what the reviewer reads.
  - `git merge --ff-only <sha>`: moves main to exactly that commit, with no merge commit, and fails if that is not possible.
  - `git rev-list --count`: counts the commits in a range.
  - `git rev-parse --git-path rebase-merge`: finds where Git keeps a rebase in progress, so a rebase left behind is detected.
  - The pre-rebase tip is kept under `refs/broadsword/queue/<id>/pre-rebase`, and the ref is created only if it does not exist yet.
- The orchestrator used `git merge --no-ff`, `git worktree remove` and `git branch -d`, as before.

**One lesson about AI development**

The planted bug passed every test and was caught by the cheapest reviewer, for a third of a cent, because the review saw the brief, the diff and the check output together. Tests prove what they test; review checks the change against what was asked. The expensive part was making the pipeline itself trustworthy. Opus found that it could merge an unchecked commit and leak secrets, the kind of failure that would have made every later review meaningless.

## 2026-11-17 — Between Stage 3 milestones 2 and 3: worktree builds

**Models and roles**
- Claude Opus 5.5 as orchestrator (main session): spec, merge, bootstrap, done check, the `build/CACHEDIR.TAG` fix, and checking the records.
- Haiku as Housekeeper: wrote this entry, the evidence file, `PROGRESS.md` and the `IDEAS.md` changes, about 108k tokens. This was the first time records were moved off the orchestrator. The orchestrator corrected four small gaps, all in its own brief.
- Sonnet as coder, first pass, commit `36bca91`: about 265k tokens, 15 min.
- Sonnet as a fresh coder for the fix round, commit `9a05924`: about 130k tokens. First use of the "fresh coder for fix rounds" practice, instead of resuming the first coder.
- Haiku as reviewer, over two passes. First use of the cheaper review tier.

**What went wrong and what fixed it**
- **Haiku's first pass failed on one real bug and one false positive.**
  - Real: `run broadsword --task <id> -- cargo build` left a worktree binary that `install` would accept. Fixed.
  - False: "resume skips the lock". The loop is `enumerate().skip(first_step)`, so a resume already took the lock. The fresh coder pushed back, and the orchestrator confirmed it by reading the original code. The coder still added a regression test, which fails under a mutation.
  - The minor points were real, and were fixed or documented in the fix round:
    - junctions: `clean` refuses them;
    - `current_exe`: `install` requires main's `build/debug` exe;
    - path dependencies: documented as not covered.
- **Haiku's second pass passed** after it ran the end-to-end check the coder had skipped: `run --task -- cargo build`, then `install` refused, then `build broadsword` from main, then `install` accepted.
- **The first done-check marker was wrong.** Changing `GRAVITY` did not fail any test, because the free-fall test computes its expected value from the same constant. The orchestrator chose a bad marker. The rerun used a test that always panics, in the worktree only.
- **The first build after the merge failed.** Cargo 1.100 refused `cargo clean -p` because `build/` had no `CACHEDIR.TAG`. The folder was made in Stage 0 with a `.gitkeep`, so cargo never wrote the tag. Broadsword failed safely: exit 1, nothing built, no note written, `install` refused. Fix: `build/CACHEDIR.TAG` added and un-ignored in `.gitignore`. Then the bootstrap: build from a temporary copy of the binary, write the note `.`, then `install`.
- **Two junctions were left behind** in the coder's worktree by the junction tests, which do not remove their links. Removed by hand, non-recursively. Now in `IDEAS.md`.
- **The coder's worktree again started on the Stage 0 commit,** the eighth time.

**Rough cost and time**
- About 50 min of wall time.
- Subagent tokens: coder about 265k, fresh coder about 130k, Haiku reviewer about 155k (cumulative over two passes). Opus reviews of similar changes earlier today: about 130–180k each.
- Claude plan usage, when checked earlier: 5% of the weekly all-models limit. Extra usage was on, with $35.46 spent.

**Git commands used, beyond a plain commit**
- `git merge --no-ff`: merged the reviewed branch into `main` as merge commit `4ebba07`, so the coder's commits show as one piece of work.
- `git worktree remove`: removed the coder's worktree folder after the merge.
- `git branch -d`: deleted the merged branch. It refuses unmerged work.
- Broadsword's code now runs `cargo clean -p <package> --offline`. It removes one package's build output from the shared folder, so the next build relinks it from the right source. This is not a git command.

**One lesson about AI development**

A cheaper reviewer found a real blocking bug and gave sound design advice, and also raised one false positive that the coder correctly pushed back on. Cheap review works when its findings are checked against the code before acting. And a done check in the real environment found what every test in fresh folders could not.

## 2026-11-17 — Stage 3, milestone 2: worktree per agent

**Models and roles**
- Claude Opus 5.5 as orchestrator: spec, diff read, merge, done check, records.
- Sonnet as coder, in a worktree, over three passes.
- Opus as reviewer, over two passes. Each ran stress scripts for 5–10 minutes.

**What went wrong and what fixed it**
- **Ignored files.** The coder's comment said ignored files are "regenerable by definition". `.env` is ignored, and `AGENTS.md` says that's where keys live. `task done` deleted a `.env` and an ignored notes folder without a word. Now any ignored file blocks removal, with no override.
- **The board lock.** It was held through `git worktree add`. A realistic 20k-file repo locked other agents out for 10.8 s. Creation is now three steps, with the git work done outside the lock.
- **Rebase-then-merge.** The reviewer's minor point mattered for the next milestone: the orphan check would have blocked removal for good once the merge queue rebases. Orphan commits are now saved under `refs/broadsword/kept/` instead.
- **My done-check script stopped early.** It used `set -e`, and an expected refusal (exit 3) ended it. I finished the run by hand. Lesson for scripts that check refusals: don't use `set -e`, or wrap the expected failures.
- **The fix was real work.** The done check corrected the crash sim's "about 450 rad/s" comments to 400, a leftover from Stage 1.

**Rough cost and time**
- About 1 h 15 min of wall time.
- Subagent tokens: coder about 295k, reviewer about 175k.

**Git commands used, beyond a plain commit**
- Broadsword's code now uses the commands listed in `evidence/stage-3-m2-worktree-per-agent.md`.
- Two of them, with what each does:
  - `git merge-base --is-ancestor <branch> HEAD`: is every commit on the task branch already in main?
  - `git rev-list --stdin --not --all`: which of these commits does no ref reach?
- Orchestrator, in the crash sim: `git merge --ff-only task/<id>`. This moved crash-sim main forward to the task's commit without a merge commit. A fast-forward was possible because main hadn't moved since the worktree was created.

**One lesson about AI development**

The coder's wrong assumption was written down as a comment ("regenerable by definition"). That made it easy for the reviewer to find and test. Comments that state an assumption invite exactly the adversarial check that catches it.

## 2026-11-17 — Stage 3, milestone 1: task board

**Models and roles**

- Claude Opus 5.5 as orchestrator: spec, merge, done check, records.
- Sonnet as coder, in a worktree, over two passes.
- Opus as reviewer, over two passes. The first pass ran 20 minutes of stress scripts.

**What went wrong and what fixed it**

- **The first version failed the done check under the reviewer's attack.** Two tasks claiming `src` were running at once.
  - The cause was the stale-lock takeover the coder reused from `recover`. It was Stage 1's "known limitation 7": "rare, no lost work". On the task board, that same race breaks the one guarantee the board exists for.
  - **A known limitation in one place became a blocking bug when the code was reused somewhere with a stronger requirement.**
- **The fix was a different design, not a patch:** OS file locks (`File::try_lock`), which the OS releases when a process dies. All the stale-detection code was deleted, and `recover` switched too.
- **Project names** were compared raw. On Windows `Crash` and `crash` are the same folder but didn't conflict. Fixed with one canonicalising function used everywhere.
- **A setting with a silent default came back** (`task_lock_wait_seconds`), the same mistake as Stage 1 m3. The rule is in `AGENTS.md`, but coders don't reliably apply it. Worth adding to the coder role file.
- **Shared build folder:** after merging, I updated `tools.rs`'s timestamp before rebuilding, to avoid the stale-binary hazard found in the Stage 2 close-out. The rebuild was confirmed by the tool count.
- **The worktree again started on the Stage 0 commit,** the seventh time.

**Rough cost and time**

- About 1 h 15 min of wall time.
- Subagent tokens: coder about 265k, reviewer about 180k.

**Git commands used, beyond a plain commit**

- `git merge --no-ff`, `git worktree remove` and `git branch -d`, as before.

**One lesson about AI development**

Reuse carries limitations along with code. The coder correctly reused a reviewed lock, but its documented weakness was acceptable only for `recover`. Before reusing reviewed code, re-read its known limitations against the new requirement.

## Stage 2 lessons (AI Integration, closed 2026-11-17)

1. **Name the hard cases in the spec, and review passes drop.**
   - Every Stage 2 milestone passed review on its first or second pass except milestone 3, whose secrets fix merged after FAIL, FAIL and then only an orchestrator read, with no independent PASS. Stage 1 never passed on a first pass. [Corrected 2026-11-18 after the full audit, finding S10.]
   - The difference was the spec, which listed the risky cases up front: stdout purity, argument injection, timeout and cancel cleanup, version gating, key leakage.
   - Specs got longer; review rounds got shorter. That's a good trade.
2. **Secrets leak through side channels.**
   - The redaction everyone checked held.
   - The leak was the child process's environment, and then the same key under a different variable name.
   - Only an adversarial reviewer actively trying to exfiltrate the key found both.
   - Protect a secret at the boundary where it enters a process, not where it's printed.
3. **Test a tool surface with a real model as the client.**
   - In milestone 1, the first real client followed the server's instructions into a dead end that 22 protocol tests had missed.
   - The description experiment then showed both models choosing well already, 16 of 16 runs.
   - 4 runs per condition can only catch big effects. Measuring wording needs dozens of runs and harder prompts.

## 2026-11-17 — Stage 2 close-out: description experiment

**Models and roles**

- Claude Opus 5.5 as orchestrator.
- It designed and ran the experiment itself. The variant was three description sentences on a branch that was not merged, so no coder or reviewer was used.
- Clients: `gpt-4.1-mini` and `claude-opus-5-5`, 8 runs each.

**What went wrong and what fixed it**

- **Ceiling effect.** The baseline already scored 8/8 on `check`, so the experiment could not show an improvement.
- **Stale binary from the shared build folder.** After building the variant in a worktree, rebuilding `main` printed "Finished" in 0.01 s and left the variant binary in `build/debug`. Two checkouts of one package share fingerprints in the same build folder. Updating the timestamp on `main`'s `tools.rs` forced the rebuild. This is a real hazard of one shared build folder: a stale binary with no warning. Added to `IDEAS.md`.

**Rough cost and time**

- About 20 minutes of wall time.
- Claude runs: about $0.43. OpenAI: about 30k tokens.

**Git commands used, beyond a plain commit**

- `git worktree add scratch/exp/wt -b exp/check-routing-first`: a separate checkout on a new branch for the variant, so `main` was untouched.
- `git worktree remove`: removed that checkout afterwards. The branch is kept, to rerun the variant later.
- `git tag -a stage-2-done`: marks the end of Stage 2.

**One lesson about AI development**

Measure before you fix. The tool-choice problem seen once in milestone 2 did not reproduce in 16 runs, so rewording to fix it would have been a change made on an anecdote.

## 2026-11-17 — Stage 2, milestone 3: second provider

**Models and roles**

- Claude Opus 5.5 as orchestrator: spec, merge, both real runs, records.
- Sonnet as coder, in a worktree, over three passes.
- Opus as reviewer, over two passes. It used fake keys only and never called the real API.
- Clients in the done check: `gpt-4.1-mini` through `clients/openai_mcp.py`, and Claude Opus 5.5 through headless Claude Code.

**What went wrong and what fixed it**

- **Python, not Rust.** The client is Python's standard library, because Rust's std has no TLS. `AGENTS.md` allows Python for tooling. Reason: HTTPS without crates.
- **The reviewer found a real key leak.** The MCP server inherited `OPENAI_API_KEY`. A tool that echoed the environment sent the full key back into the model's context and wrote it to Broadsword's job log in plain text.
  - The first fix dropped the variable by name. The reviewer then stored the same key as `OPENAI_KEY` and as `MYVAR`, and it leaked again.
  - The final fix also drops any variable whose value contains the key. This is milestone 4's lesson again: the reported case was a sample of a class.
- **The first real run got HTTP 401.** An older, different `OPENAI_API_KEY` is saved in Lazlo's Windows user environment, and the client reads the environment before `.env`. I cleared it for one run only and did not change Windows settings. Lazlo needs to know about it.
- **Both models made the identical single call:** `check` on crash-sim. That's with the "in one job" prompt; without that phrasing, milestone 2's reviewer run saw Claude split it into `build` + `test`.

**Rough cost and time**

- About 35 minutes of wall time.
- Subagent tokens: coder about 165k, reviewer about 130k.
- Real runs: OpenAI 3,724 tokens (a fraction of a cent for `gpt-4.1-mini`), Claude $0.061.

**Git commands used, beyond a plain commit**

- `git rm --cached` (by the coder): removed committed `.pyc` files from the index while keeping them on disk. They are now ignored.
- `git merge --no-ff`, `git worktree remove` and `git branch -d`, as before.

**One lesson about AI development**

Secrets leak through side channels, not the obvious ones. The redaction everyone checked held fine; the leak was the child process's environment, and then a different variable name. Only an adversarial reviewer actively trying to exfiltrate the key found both.

## 2026-11-17 — Stage 2, milestone 2: headless mode

**Models and roles**

- Claude Opus 5.5 as orchestrator: spec, merge, install, done check, records.
- Sonnet as coder, one pass, about 270k tokens and 15 minutes. This was the largest single coder pass so far.
- Opus as reviewer, one pass, with two real-client runs and a Python protocol driver.
- Claude Opus 5.5 as the headless client in the done check.

**What went wrong and what fixed it**

- **Second first-pass PASS in a row.** The spec named the hard parts up front: injection through arguments, cleanup on timeout and cancel, version gating, install while running, and the hook's MCP allow-list.
- **The shared build folder bit again.** The coder's worktree build overwrote `build/debug/broadsword.exe` with code that needs settings `main` didn't have yet. Until the merge, the pause hook on `main` failed open (exit 1). That was low risk with 127 GB free, and it is exactly the problem `install` now solves: the hook runs the stable `build/bin/` copy.
- **Tool choice depends on wording.** In the reviewer's run, the model used `build` then `test` rather than `check`, even when only `check` was allowed. In the done check, a prompt saying "in one job" made it pick `check` first time. Noted in `IDEAS.md` as the description experiment.

**Rough cost and time**

- About 30 minutes of wall time.
- Subagent tokens: coder about 270k, reviewer about 165k.
- Client sessions: two reviewer runs at about $0.19 each, and the done check at $0.12.

**Git commands used, beyond a plain commit**

- `git merge --no-ff`, `git worktree remove` and `git branch -d`, as before.

**One lesson about AI development**

Naming the risky edge cases in the spec, before the coder starts, has now produced two first-pass PASSes in a row after Stage 1's run of first-pass FAILs. The review still found real limits, but nothing blocking. The cost moved from review rounds into a longer spec.

## 2026-11-17 — Stage 2, milestone 1: MCP server

**Models and roles**

- Claude Opus 5.5 as orchestrator. It wrote the spec, read the minor-fix diff itself, merged and ran the done check.
- Sonnet as coder, in a worktree, over two passes.
- Opus as reviewer, one pass, with a real Claude Code client.
- Claude Opus 5.5 again as the fresh headless client in the done check.

**What went wrong and what fixed it**

- **First first-pass PASS.** The spec named the protocol edge cases up front: stdout purity, notifications, id rules, a parser depth limit, a line size limit, and no faked `tools/call`. The coder built to that list.
- **The instructions misled the client.** They said "call the `tools` tool first", and the real client tried exactly that before calls existed. After the fix, the client in the done check still said the `tools` tool "would give the full list". It treats `tools` as a discovery tool because of its name and description. This is data for the Stage 2 lesson focus.
- **The new "Build through Broadsword" rule doesn't work for worktrees yet.** `broadsword build broadsword` always builds the main checkout. The coder used plain `cargo` with the shared build folder, as the spec allowed. Noted in `IDEAS.md`.
- **`git worktree remove` failed with "Permission denied".** My shell's working directory was inside the worktree. Git still unregistered the worktree but left empty folders. Those folders, and one empty folder left over from milestone 5, were removed with `rmdir`, which only removes empty folders.
- **The worktree again started on the Stage 0 commit,** the fourth time.

**Rough cost and time**

- About 25 minutes of wall time.
- Subagent tokens: coder about 125k, reviewer about 105k.
- The done-check client session cost $0.098.

**Git commands used, beyond a plain commit**

- `git merge --no-ff` and `git branch -d`, as before.
- `git worktree prune -v`: asked Git to drop records of worktrees whose folders are gone. There were none left to prune.

**One lesson about AI development**

The first thing a real AI client did was follow the server's instructions literally, into a dead end. Testing a tool surface with a real model as the client caught what 22 protocol tests could not.

## Stage 1 lessons (Foundation, closed 2026-11-17)

1. **An independent reviewer on a strong model is the role that pays for itself.**
   - It failed every Stage 1 milestone on its first pass, 12 review passes in all.
   - Every failure was a real defect the coder's own tests had passed:
     - the pause was ignored in worktrees;
     - the sim failed silently;
     - a test override could switch off the disk guard;
     - six ways recovery could lose work;
     - descriptions an AI would misread;
     - a test that could never fail.
   - Skipping the test writer in milestones 2–5 cost nothing visible; skipping the reviewer would have shipped every one of these.
   - Plan for at least two review passes per milestone.
2. **A review finding is a sample of a class, so fix the class.**
   - When the coder patched only the reported case, the same bug came back through a neighbouring path (recovery's size cap, twice).
   - Asking for one structural guard that every write and delete passes through ended the loop.
   - When a finding is about an invariant, the fix should enforce the invariant in one place.
3. **"Passes its tests" and "is what an AI caller needs" are different bars.**
   - The crash sim printed NaN and exited 0.
   - The registry's descriptions were accurate to the author but wrong to a reader acting on them literally.
   - Done checks that run the real thing on real inputs found what unit tests didn't: the 5 GB disk fill, killing Broadsword mid-job on real repos, piping `--json` into Python.

## 2026-11-17 — Stage 1, milestone 5: tool registry

**Models and roles**

- Claude Opus 5.5 as orchestrator.
- Sonnet as coder (worktree, three passes).
- Opus as reviewer (three passes).
- No test writer.

**What went wrong and what fixed it**

- The first pass's code and dispatch were sound, but four descriptions would have misled an AI caller:
  - `run`'s exit 3 meant either "refused" or the command's own 3;
  - `cleanup` claimed it ran `cargo sweep`;
  - "changes files" was undefined;
  - and the exit-code test searched its own source for its needles, so it couldn't fail.
- The second pass still had two wrong output texts. Both were fixed on the third pass, which also added a test that a command can't fake Broadsword's verdict line.
- The coder's worktree again started on the Stage 0 commit and had to fast-forward to `main`. This is the third time; see `IDEAS.md`.
- Eleven test folders were left in `scratch/` by an interrupted test run. A fresh run cleans up, so this is not a bug. They were deleted.

**Rough cost and time**

- About 20 minutes of wall time.
- Subagent tokens: coder about 190k, reviewer about 145k (cumulative per agent).
- No dollar figure was available.

**Git commands used, beyond a plain commit**

- `git merge --no-ff`, `git worktree remove` and `git branch -d`, as in earlier milestones.
- `git tag stage-1-done`: marks the commit where Stage 1's done checks passed, as the plan's checkpoint asks.

**One lesson about AI development**

Tool descriptions are a contract with a reader who acts on them literally and can't ask what you meant. The reviewer caught them by asking "what would an AI do with exit 3?", not by checking the code.

## 2026-11-17 — Stage 1, milestone 4: recovery

**Models and roles**

- Claude Opus 5.5 as the orchestrator: spec, five review handoffs, merge, done check, records.
- Sonnet as the coder, in a Broadsword worktree, over five passes in one continuing agent.
- Opus as the reviewer, over five passes in one continuing agent.
- No test writer.

**What went wrong and what fixed it**

- This was the hardest milestone so far: five review passes, all on real ways to lose work, each reproduced by the reviewer in throwaway Git repos.
  1. A retried rollback overwrote later edits.
  2. Under `core.autocrlf=true` restored files weren't byte-exact.
  3. `.env` (ignored) was not protected.
  4. The ignored-file size cap could overwrite unsaved bytes, twice through different code paths.
  5. A file turned into a folder blocked recovery.
  6. Restoring the index dropped content staged after the kill.
- Patching each path separately failed twice for the same class of bug. What worked was changing the structure: one `Guard` that every working-tree write and delete passes through. It allows an action only on a missing path or on bytes already in this attempt's snapshot.
- The orchestrator also changed one design point: auto-recover no longer rolls back silently before an unrelated build. It refuses new jobs on that project until an explicit `recover` or `recover --abandon`.
- The done check ran on real projects: a file-changing job on `crash-sim` was rolled back, and a `check broadsword` killed mid-test was resumed.

**Rough cost and time**

- About 45 minutes of wall time. Subagent tokens: coder about 290k (cumulative over five passes in one agent), reviewer about 220k. This was the most expensive milestone. No dollar figure was available.

**Git commands used, beyond a plain commit**

These are used by Broadsword's code, explained here as AGENTS.md asks:

- `GIT_INDEX_FILE=<temp> git read-tree HEAD` / `update-index -z --index-info` / `write-tree` / `commit-tree`: build a commit of the exact working tree in a separate temporary index, so the real index, HEAD and branch are untouched.
- `git hash-object -w --no-filters`: store a file's raw bytes with no line-ending conversion.
- `git cat-file blob`: read those bytes back to restore a file exactly.
- `git update-ref <ref> <sha> ""`: create a ref only if it doesn't exist yet. Checkpoints can't overwrite each other.
- `git ls-tree -r`: list a snapshot's files and their blobs, to compare against what is on disk.
- `git read-tree <tree>` (no `-u`): reset the real index to a saved tree without touching any files.

Orchestrator: `git merge --no-ff`, `git worktree remove` and `git branch -d`, as in milestone 1.

**One lesson about AI development**

The coder fixed exactly the case the reviewer reported, each time, so the same class of bug came back through a neighbouring path. A review finding is a sample of a class, not the whole class. Asking for one function that enforces the invariant everywhere ended the loop where patching each path hadn't. The review loop was expensive but bought something real: each of the six data-loss bugs would have deleted someone's work.

## 2026-11-17 — Stage 1, milestone 3: job runner and test runner

**Models and roles**

- Claude Opus 5.5 as the orchestrator: spec, merge, done check, records.
- Sonnet as the coder, in a Broadsword worktree.
- Opus as the reviewer, over two passes.
- No test writer. The coder wrote both unit and integration tests, as in milestone 2.

**What went wrong and what fixed it**

- To test "kill the job when the disk runs low", the coder added a test-only environment variable to the real binary. It fakes the free-space reading from a file in `scratch/`. The reviewer showed that it could fake more space too, so any agent could switch off the disk guard. The fix caps every faked reading at the real free space. The lesson: a test seam must only be able to make the guard stricter.
- Same-second job logs overwrote each other, losing failure evidence. They now get `-2`, `-3` suffixes.
- Three new settings had silent defaults, against the rule that every value lives in `broadsword.toml`. They are now required keys.
- **The coder's worktree started on the Stage 0 commit,** not on `main`'s tip. The coder ran `git merge --ff-only main` inside its branch to catch up. The same thing happened in milestone 1. The worktree tool seems to branch from an older commit than `main`'s tip; worth checking before Stage 3.
- **Disk space jumped** from 23.9 GB to 128.5 GB free during the session. That was outside Broadsword, presumably Lazlo freeing space.

**Rough cost and time**

- About 15 minutes of wall time. Subagent tokens: coder about 250k over two passes, reviewer about 220k over two passes. No dollar figure was available.

**Git commands used, beyond a plain commit**

- `git merge --ff-only main`, run by the coder on its own branch: moved the branch forward to `main`'s tip without a merge commit, because the branch had no commits of its own yet.
- `git merge --no-ff`, `git worktree remove` and `git branch -d`: the same as milestone 1. A merge commit for the milestone, then removal of the merged worktree and branch.

**One lesson about AI development**

The reviewer failed all three Stage 1 milestones on their first pass, each time on a real problem the tests didn't catch:

1. The monitor ignored worktrees.
2. The sim failed silently.
3. The override could disable the guard.

Each fix was small. Budget for a second review pass as the normal case, not a failure.

## 2026-11-17 — Stage 1, milestone 2: starter crash sim

**Models and roles**

- Claude Opus 5.5 as the orchestrator. It wrote the spec, ran the done check and kept the records.
- Sonnet as the coder, working directly in the new `projects/crash-sim` repo. The repo was new and only the coder worked in it, so no worktree was needed.
- Opus as the reviewer, over two passes.
- **No test writer this time.** The spec told the coder to write physics tests (free fall against h0 − ½gt², energy never rising, bounce, settle, determinism). The reviewer checked that those tests drive the real sim. This was an experiment in skipping a role; see the lesson.

**What went wrong and what fixed it**

- The first version passed all 7 of its tests and its done check, and the reviewer still failed it. With too large a time step the sim blew up silently: it printed `inf`/`NaN` rows, reported 0% strain (`fold(0.0, f64::max)` drops NaN) and exited 0. The coder added a per-step finiteness and strain check that exits 1, and an up-front refusal of time steps past a stability limit computed from k and m.
- On the second pass the reviewer checked the stability bound by building the stiffness matrix. The true ω_max is 400 rad/s; the code's bound of 529 rad/s is safe.

**Rough cost and time**

- About 15 minutes of wall time. Subagent tokens: coder about 190k over two passes, reviewer about 180k over two passes. No dollar figure was available.

**Git commands used, beyond a plain commit**

- `git -C projects/crash-sim init -b main`: made the crash sim its own repository inside the project folder, as the plan asks, so it moves with the project. Broadsword's `.gitignore` excludes `projects/`.

**One lesson about AI development**

"Tests pass" and "the done check passes" both held for a program that would print nonsense and report success. The reviewer found it by trying inputs the coder never tried, rather than by reading the tests. Skipping the test writer cost nothing here, because the reviewer did the adversarial testing. The role that matters most is the one that tries to break the code.

## 2026-11-17 — Stage 1, milestone 1: resource monitor

**Models and roles**

- Claude Opus 5.5 as the orchestrator (main session). It wrote the task spec and claim, merged, and ran the done check.
- Sonnet as the coder, in its own worktree. Haiku as the test writer, in the same worktree. Opus as the reviewer, which cannot edit files.
- The role files in `.claude/agents/` couldn't be called by name: they were created after this session started, and a session reads them only at startup. Each subagent instead ran as a general-purpose agent on the role's model, with its role file as the brief.

**What went wrong and what fixed it**

- The reviewer failed the first version, on a bug that 28 passing tests missed. Each worktree has its own `broadsword.toml`, so a worktree agent checked its own pause flag and was never paused. The coder fixed it by following a worktree's `.git` file back to the main checkout. The reviewer then reproduced the original failure with a real `git worktree` and passed the fix.
- Still open: Cargo's `target-dir` is resolved per worktree, so worktree builds only share `build/` when `CARGO_TARGET_DIR` is set in the shell. The orchestrator set it in every subagent's brief. Noted in `IDEAS.md` for the job runner.
- The done check used a real 5 GB fill. The pause blocked the orchestrator's own Write call, which is the strongest evidence that agents pause.

**Rough cost and time**

- About 2 h of wall time, most of it waiting on subagents. Subagent token use: coder about 120k tokens over two passes, test writer about 92k, reviewer about 105k over two passes. No dollar figure was available.

**Git commands used, beyond a plain commit**

- `git merge --no-ff worktree-agent-…`: brought the reviewed branch into `main` as a merge commit, so the history shows the coder's, test writer's and fix commits as one milestone.
- `git worktree remove .claude/worktrees/agent-…`: deleted the coder's worktree folder now that its work is merged, per the disk rules.
- `git branch -d worktree-agent-…`: deleted the merged branch. `-d` refuses to delete unmerged work.

**One lesson about AI development**

A separate reviewer on a stronger model found the one bug that mattered. The coder's and test writer's tests all ran inside a single folder, so they tested the case the code was written for. The reviewer asked where agents actually run. Tests written by the side that wrote the code tend to share its blind spots.

## 2026-11-17 — Stage 0, Setup

**Models and roles**

- Claude Fable 5.2 as the orchestrator (main session). It did all of the setup itself; no subagents ran. `AGENTS.md` names Opus for this role, so this session did not match it.
- Claude Opus 5.5 in one fresh headless session, used only for the done check.

**What went wrong and what fixed it**

- The done check took three runs of a headless Claude Code session. The first produced no output for more than three minutes and was stopped by hand. The second, with `--strict-mcp-config` added to skip connectors, started and began its answer, then stalled until a 100 second limit cut it off. The third, with output written to a file instead of a pipe, finished in about 7 seconds and passed.
- The cause of the two stalls was not found. Two things changed between the runs (connectors skipped, output to a file), so it isn't known which one mattered, or whether it was a passing slowdown. Worth knowing before Stage 2, which runs builds through headless sessions.
- "TokenWise kept, task-router removed" is not done. The fresh session's startup record still lists `anthropic-skills:task-router`. It is an account-level skill, stored outside this repo, so nothing in the repo removes it. Nothing named TokenWise was found on this machine or in the plugin catalog. Both need a decision from Lazlo.

**Rough cost and time**

- About 25 minutes, 10:09 to 10:33.
- The done-check session reported $0.012. The main session's cost was not measured; no cost figure was available to it.

**Git commands used, beyond a plain commit**

- `git init -b main`: turned the folder into a Git repository so every later change has history. `-b main` names the first branch `main`; this Git version would otherwise call it `master`.
- `git add -A`: staged every new file for the first commit. `.gitignore` kept the contents of `scratch/`, `build/` and `shared/` out of it.
- `git status --short` and `git log --oneline --stat`: read-only checks of what was staged and what the commit holds.

**One lesson about AI development**

The rules file did change behavior: a fresh session with no tools gave the disk floor, the agent cap and the first task from `AGENTS.md` alone. But the same check showed what the rules file does not reach. task-router sits in the account, outside the repo, and it was still loaded. Check a setup from the fresh session's side, by reading what it loaded, not by reading the files that were meant to configure it.
