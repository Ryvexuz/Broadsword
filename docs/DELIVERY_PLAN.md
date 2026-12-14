# Broadsword delivery plan

**After Assignment 38** use the [two-task schedule and product acceptance checks](PARALLEL_PLAN.md) for the next dispatch. The first dispatch below describes the original starting point.

13 December 2026 · Planning snapshot · Root `ab7106628306d96bf08a75f0b87b109f7126997f` · Forge `546922f5403956c3b15a169b52ef534d0878d64f`

**First objective.** Make it safe to run concurrent work, prove that a Studio document can be saved and read, and independently replay the recent fixes. Then deliver a material that survives a restart and reaches the live DCC and game views. Keep the other product teams moving as their inputs become available.

This is a proposed breakdown of the [71 capabilities](../ROADMAP.md), [root engineering backlog](../DEVELOPMENT_PLAN.md), [harness lifecycle](ARCHITECTURE.md), [Stage 7 residuals](stage7/STAGE7_FINAL_REPORT.md), [review registry](stage7/REVIEW_RESOLUTION_REGISTRY.json) and local review findings. It covers 37 open capabilities plus current checks on the 34 historical milestones. A check against a completed milestone may close with evidence alone. Counts describe planned work packages of different sizes. They cannot be converted to effort or percent complete.

| Scope | Groups | Packages | Outcome |
|---|---:|---:|---|
| Root Broadsword | 10 | 37 | A reproducible development environment where agents can work, recover, review and merge safely |
| Forge | 16 | 63 | Shared foundations and real workflows in all eleven products |
| Both repositories | 2 | 9 | Public automation, host integration and acceptance across tools |
| External evidence and owner decisions | 1 | 12 | Device, independent application, deployment, licensing and approval records |
| **Total** | **29** | **121** | **109 local work packages plus 12 external or decision items** |

[All parallel assignments](#suggested-parallel-assignments) · [Group directory](#work-packages-by-group) · [Capability index](#capability-index)

## First dispatch

This four-seat example is historical. The [current plan](PARALLEL_PLAN.md) uses two active tasks including any reviewer or lead holding a task.

Start with one coordinating lead and up to three workers, subject to actual resource admission. These are logical seats. The lead can work on H01 while the other three are active. Vary concurrency after measuring it. The first assignments use separate write scopes. Of the 109 local packages, 37 have no package prerequisite. These include alternatives in the same group.

| Seat | Start here | Deliver first | Follow-on work |
|---|---|---|---|
| Lead | H01 | Document who owns the material ID, revision, format and invalidation path. Reserve shared files and review the first integrations. | Land tested adapters individually. Rotate review of the lead’s own work to a different person or agent. |
| Agent 1 · root | T01 | A disposable two-worker claim test and a colliding third task. Prove resume behavior before widening concurrency. | T02, then Q01 or K01. Pick another ready root job while waiting for integration. |
| Agent 2 · Forge | A01 | A failing default-constructor round trip, the narrow correction and passing old/new store controls. | A02 then A03. Hand version and invalidation contracts to S and G. |
| Agent 3 · independent review | V01 | Replay the earlier counterexamples on pinned commits. Begin with recovery and verification. Write only separate evidence. | Review A01 on the landed SHA, then V02. Rotate to S01 only after another reviewer takes over its verification. |

### First claims and test entry points

| Owner | Narrow starting claim | First check from the Broadsword root |
|---|---|---|
| H01 | Read-only interface inventory in scratch. Coordinate `host/desktop-studio/src/lib.rs` and workspace manifests when integration begins. | `python -I -B scripts/forge_merge.py check-deps` |
| T01 | Root `crates/broadsword/tests/tasks.rs` and `tests/worktrees.rs` in that crate. Request the corresponding implementation path if a control fails. | `cargo test --offline --locked -p broadsword --test tasks --test worktrees` |
| A01 | Forge `core/asset-db/src/lib.rs`, its persistence tests and a live-document regression. Keep store validation strict. | `cargo test --offline --locked --manifest-path projects/forge/Cargo.toml -p asset-db -p live-link` |
| V01 | Read-only fix commits, prior evidence and a separate scratch replay directory. Never overwrite original bundles. | `python -I -B scripts/verify_swarm.py --verify-evidence --allow-historical-sha review/deep-review-ea2104b/evidence.json` checks the archived inputs. Replay each failing case separately. |

These commands start the investigation. Where available, run Cargo through the Broadsword runner in the relevant project directory and adjust manifest paths for that directory. Do not infer runtime correctness from evidence validation.

**Next parallel combination.** Run one root assignment (B01, J01, K01 or I01), one session or storage assignment (S01 or A02), and G01. A reviewer can trade seats with any worker who has finished. A01 and S01 are independent. S02 needs A02, H01 and U01. Keep a root assignment active while products are landing. Schedule non-rendering work while the shared build or GPU is occupied.

**When the team is larger.** Use the extra capacity for independent file sets such as R01, C01, F03, W01, E01, Y01 or DVE01. Split only after agreeing on interfaces. One worker writes a given group at a time unless the lead carves out and verifies separate file claims. Each group is a backlog for one specialist. Start only as many groups as the current resource budget allows. Each package can be split into smaller tested commits.

## Work that can overlap

| Priority band | Root work | Forge and integration work | What to inspect before moving on |
|---|---|---|---|
| 1 · Establish facts | Restore and workload limits, board isolation, checkpoint safety, command fidelity, client and review controls | Store fault, session and runtime probes, platform and domain reference fixtures | Reproducers, positive controls and agreed interfaces |
| 2 · Build components | Recovery, queue timing, typed errors, budgets, SDK checks and tool maintenance | Persistent material, runtime binding, editor and domain work, first host connections | Component contracts, rejected invalid inputs and old-file compatibility |
| 3 · Connect systems | Mixed workloads, verifier coverage, lint and independent review | DCC and engine convergence, engineering identity, DAW, media, simulation and host delivery | Artifacts that another tool or person can open and check |
| 4 · Demonstrate products | Measure scaling and keep release evidence current | Finished work in Studio, CAD through gameplay, level authoring by API | A real user task passes from input through export and reopen |
| 5 · Qualify delivery | V05 and D04 | H06 | Pin both revisions and report supported workflows, losses, open gates and decisions |
| X · Arrange separately | Backup, licensing and platform decisions | Devices, external viewers, artist inputs, manufacturing and another machine | Authorization and actual measurements. Never silently convert missing evidence to a pass. |

Bands set a suggested order. **Needs** lists specific proposed handoffs. An empty dependency list permits a start after confirming inputs and ownership. A dependent experiment may start with a fixture while the producer is working. Its acceptance still needs the real handoff. Entries can record a blocked result without declaring a capability done. External items can be organized immediately. Avoid waiting for an entire band to finish.

### Integration routes

- **Harness.** Claim and restart (T) → isolated execution and recovery (B, J, K) → gated review (Q, I) → independent replay and coverage (V, N) → measured scaling and continuity (O, D).
- **Materials.** A01 → A02 and A03. In parallel establish S01, G01, H01 and U01. Converge S02, S03 and G02 at S04. Combine editable graphs at H03. P and R supply texture tools and color. M takes the workflow through final character creation.
- **Engineering.** C01 and F01 can begin immediately. Join the durable revision contract at F02. Combine the real body and scene at G05 and H04. Start the flow, notebook and controls benchmarks independently.
- **Media.** W01 sets the clock. L supplies audio, R the reference transform, U the editor. Integrate the edit, mix, composite and titles at W05.
- **Other products.** E, Y and DVE can run independently. Y02 needs the game level adapter. Public API work begins with API01 and uses an editable level for API03. Arrange the physical and external checks as early as their inputs allow.

## How to assign a package

1. Use the package ID, scope and proof below. Confirm branch heads, current source and active claims. Register the smallest disjoint paths in the existing task board. Use the existing worktree workflow for concurrent writes. The listed directories are ownership boundaries, not blanket write grants.
2. Keep one integrator for root `broadsword.toml`, shared manifests and lockfiles, common CLI registration, workflow files, consolidated status documents and Forge host registration. A specialist supplies its small integration change for the lead to land. Only D or the lead updates shared plan text at a time. Cross-domain calls compose in the host or a shared lower layer under [ADR 0005](adr/0005-four-layer-dag-and-wrap-first.md).
3. Pin both revisions. Reproduce before fixing. Test the real public path, a negative or fault case and a known-good control. Preserve failures, skips, filtered tests and raw outputs. Compare equal work for any speed or accuracy claim. Another reviewer verifies the landed SHA and evidence under the [verification method](stage7/VERIFICATION_METHODOLOGY.md).
4. Prefer the existing Broadsword runner, one shared `build/` and disposable `scratch/` logs. Respect slot admission and the 20 GB reserve. Serialize full suites, GPU measurements and hardware tests on this machine. The configured merge-train and Python parallelism are separate from the worker count.
5. Hand back the tested commit, changed paths, interfaces, exact command and exit, passed/failed/ignored/skipped/filtered counts, known limitations, rollback and `broadsword-evidence-v1` artifact location. Keep evidence outside disposable scratch. Review and merge a small change, replay against the integrated head and release its claims. If blocked, return the precise missing input and take the next ready task.

### Reusable agent brief

> Take one package from this plan. State the ID, input revisions, exact claimed paths and acceptance check first. Verify existing behavior before changing it. Work locally within Broadsword and follow AGENTS.md. Use separate fixtures and leave shared registration files to the integrator. Prove the user-visible outcome and a failing control. Return a small tested local commit when code changes are warranted, evidence, remaining blockers and the next consumer. Stop at that boundary.

## Scope corrections and limits

- The [status report](../STATUS.md) records milestones. A 63-crate dependency graph and 71 valid references give no guarantee of product readiness. The local material assessment is in `review/roadmap-gap-ab71066/README.md` and the original deep review in `review/deep-review-ea2104b/REVIEW.md`. Both are local, untracked inputs. The original numbered findings end at 14. The material work follows the subsequent evaluation.
- Check the current implementation before following older notes. `queue run --all`, queued read-only cancellation and reviewed-tip attribute lookup exist. Native OCIO, OCCT, PROJ/GDAL and LLDB bridges exist too. Retain their tests and concentrate on missing behavior and independent acceptance. Use existing components before adding dependencies.
- This list inventories known work and proposed tests. It does not authorize publication, purchases, license selection, paid model calls, destructive changes or external services. Keep archival siblings and quarantined research untouched. Linux, hardware and human evidence cannot be inferred from local Windows tests.
- The final capability index includes the original acceptance wording. The [editor record](nodes/2.10.md) documents retirement of an older language target. Preserve that history without reactivating it. The proposed stage, topology and policy decisions remain with the owner.

## Work packages by group

Paths are relative to the named repository. The test line gives starting suites or selectors. Confirm the exact command in the checked-out revision. Each row states the change or investigation and what evidence closes the package.

| Group | Scope | Packages | Start without a package dependency |
|---|---|---:|---|
| [B · Build, resource limits and recovery of the installation](#group-b) | Root | 4 | B01, B02 |
| [T · Task board, agent scheduling and worktrees](#group-t) | Root | 3 | T01 |
| [J · Execution, checkpoints and recovery](#group-j) | Root | 4 | J01, J02 |
| [Q · Merge queue, gating and review](#group-q) | Root | 4 | Q01 |
| [K · CLI and MCP interface](#group-k) | Root | 3 | K01, K02 |
| [I · Model clients, prompts and review budgets](#group-i) | Root | 3 | I01 |
| [O · Benchmarks, developer performance and scoring](#group-o) | Root | 4 | O01 |
| [V · Verification, evidence and CI](#group-v) | Root | 5 | V01, V02 |
| [N · Native SDKs, dependency policy and supply chain](#group-n) | Root | 3 | N01 |
| [D · Governance, Python maintenance and continuity](#group-d) | Root | 4 | D01 |
| [A · Asset storage and revision integrity](#group-a) | Forge | 4 | A01 |
| [S · Studio session, paint and material continuity](#group-s) | Forge | 5 | S01 |
| [G · Game runtime, editor and delivery](#group-g) | Forge | 5 | G01 |
| [P · Input, raster, brush and texture tools](#group-p) | Forge | 3 | P01 |
| [R · Color, GPU and rendering quality](#group-r) | Forge | 5 | R01, R03 |
| [M · Modeling, character production and DCC](#group-m) | Forge | 4 | M01 |
| [Z · Physics, crash and numerical performance](#group-z) | Forge | 3 | Z01 |
| [C · CAD, assemblies and CAM](#group-c) | Forge | 4 | C01 |
| [F · Numerics, FEM and simulation](#group-f) | Forge | 7 | F01, F03 |
| [L · Audio devices, DSP and music production](#group-l) | Forge | 4 | L01 |
| [W · Timeline, media editing and delivery](#group-w) | Forge | 5 | W01 |
| [E · Electronics and board design](#group-e) | Forge | 2 | E01 |
| [Y · Geospatial tools and terrain](#group-y) | Forge | 2 | Y01 |
| [DVE · Developer tools and self-hosting](#group-dve) | Forge | 4 | DVE01 |
| [U · Shared platform, graph editor and UI](#group-u) | Forge | 3 | U01, U03 |
| [FND · Foundation and extension contracts](#group-fnd) | Forge | 3 | FND01, FND02, FND03 |
| [API · Studio automation and public capability API](#group-api) | Both | 3 | API01 |
| [H · Host integration, end-to-end acceptance and release](#group-h) | Both | 6 | H01 |
| [X · Owner decisions, machines and external evidence](#group-x) | External | 12 | Plan only |

[Look up any roadmap node](#capability-index)

## Suggested parallel assignments

Each row shows one valid combination of separate owners. Read down for a suggested order and across for jobs that can overlap. The numbers are dispatch examples, not calendar estimates. Pull work forward as soon as its prerequisites and file claims clear. Never hold a free worker for the slowest job in a row. If one job is blocked, choose a ready package from another group.

Lead duties include reviewing incoming changes, landing shared files, checking capacity and rotating reviewers even when the lead column is blank. H05 starts the ongoing adapter work. At H06, V05 and D04 use spare workers for independent reproduction, platform evidence and outstanding defects. Schedule the twelve [external items](#group-x) separately.

| Order | Worker 1 | Worker 2 | Worker 3 | Lead |
|---:|---|---|---|---|
| 1 | [T01](#t01) Prove parallel claim isolation | [A01](#a01) Fix unreadable saved databases | [V01](#v01) Independently replay the deep review | [H01](#h01) Freeze shared interfaces for the first release slice |
| 2 | [T02](#t02) Recover an interrupted agent | [S01](#s01) Preserve the material counterexamples | [G01](#g01) Trace runtime consumption | — |
| 3 | [B02](#b02) Check the shared build budget | [A02](#a02) Commit a consistent asset revision | [U01](#u01) Expose a reusable graph document | — |
| 4 | [Q01](#q01) Reconcile queue behavior with the plan | [A03](#a03) Make derived updates reliable | [R01](#r01) Establish a shared color reference | — |
| 5 | [Q02](#q02) Keep advisory work off the merge path | [S02](#s02) Save the authored material | [G02](#g02) Consume live material revisions | — |
| 6 | [K01](#k01) Trace argument boundaries | [S03](#s03) Refresh the DCC consumer | [U02](#u02) Provide graph authoring | — |
| 7 | [B01](#b01) Prove two-repo bootstrap | [S04](#s04) Verify both consumers together | [U03](#u03) Qualify the shared UI at scale | — |
| 8 | [V02](#v02) Check task-to-merge enforcement | [F01](#f01) Separate solved cases from open accuracy work | [C01](#c01) Recheck sketch and solid exchange | [H02](#h02) Preserve context in the live shell |
| 9 | [I01](#i01) Verify the local coder and reviewer contract | [P01](#p01) Prepare the pen experiments | [M01](#m01) Create editable geometry | [H03](#h03) Qualify the first cross-Studio workflow |
| 10 | [K02](#k02) Exercise queued cancellation | [L01](#l01) Exercise device readiness | [A04](#a04) Carry physical identity across consumers | [H05](#h05) Land adapters as they become available |
| 11 | [K03](#k03) Make failures actionable | [P02](#p02) Connect painting at working size | [API01](#api01) Inventory what an agent can actually do | — |
| 12 | [J01](#j01) Make interrupted runs recoverable | [DVE01](#dve01) Protect the editing workflow | [F03](#f03) Qualify cavity flow | — |
| 13 | [N01](#n01) Verify the installed native inventory | [W01](#w01) Lock down common time | [Z01](#z01) Recheck the physics baseline | — |
| 14 | [D01](#d01) Reconcile current and historical plans | [C02](#c02) Make edits regenerate real geometry | [G03](#g03) Author and replay a level | — |
| 15 | [J02](#j02) Tighten sensitive-path reporting | [L02](#l02) Prove the 64-track audio path | [R02](#r02) Compare across Studio modes | — |
| 16 | [O01](#o01) Audit benchmark runner integrity | [R04](#r04) Resolve path-tracer artifacts | [F02](#f02) Validate stress and physical binding | — |
| 17 | [I02](#i02) Close budget-accounting gaps | [P03](#p03) Qualify texture outputs | [E01](#e01) Validate the board workflow | — |
| 18 | [J03](#j03) Contain subprocess failures | [Y01](#y01) Qualify real geographic data | [API02](#api02) Connect the public interface | — |
| 19 | [N02](#n02) Test isolation and redistribution inputs | [DVE02](#dve02) Connect real debugging | [F05](#f05) Build editable block simulation | — |
| 20 | [Q03](#q03) Reduce shared mutable queue state | [DVE03](#dve03) Make project changes semantic | [F06](#f06) Connect the numerical notebook | — |
| 21 | [V03](#v03) Reconcile local and CI coverage | [M03](#m03) Bind rigging to the timeline | [W02](#w02) Integrate compositing | — |
| 22 | [B03](#b03) Prove rebuilds are current | [W03](#w03) Produce a real nonlinear edit | [Z02](#z02) Requalify crash and deformable workloads | — |
| 23 | [B04](#b04) Rehearse a machine move | [W04](#w04) Produce motion graphics | [C03](#c03) Drive assemblies and drawings | — |
| 24 | [D02](#d02) Close Python maintenance findings | [F04](#f04) Couple thermal expansion | [L03](#l03) Integrate the DAW | — |
| 25 | [O02](#o02) Evaluate long-task rule adherence | [R05](#r05) Prove the actual render path | [G05](#g05) Run the revised engineering part | — |
| 26 | [O03](#o03) Replace unmatched speedup evidence | [S05](#s05) Deliver the hero texture workflow | [FND01](#fnd01) Recheck critical shared primitives | [H04](#h04) Qualify the engineering workflow |
| 27 | [I03](#i03) Qualify review independence | [FND02](#fnd02) Test state history and diagnostics | [R03](#r03) Requalify renderer milestone 2.5 | — |
| 28 | [J04](#j04) Test recovery under contention | [FND03](#fnd03) Clarify safe extension boundaries | [M02](#m02) Qualify character import | — |
| 29 | [N03](#n03) Refresh acquisition decisions | [C04](#c04) Finish the CAD to CAM workflow | [E02](#e02) Deliver the EDA project | — |
| 30 | [Q04](#q04) Prove selective checks are safe | [G04](#g04) Produce a portable build | [Y02](#y02) Deliver map and game terrain | — |
| 31 | [T03](#t03) Qualify a real mixed queue | [Z03](#z03) Constrain experimental solver claims | [API03](#api03) Build a level through the public API | — |
| 32 | [V04](#v04) Reduce verification debt | [DVE04](#dve04) Exercise self-hosting | [F07](#f07) Unify Sim and Analysis Studio | — |
| 33 | [D03](#d03) Prepare reproducible handoffs | [L04](#l04) Finish a mixed track | [M04](#m04) Complete an original DCC project | — |
| 34 | [O04](#o04) Measure useful agent throughput | [W05](#w05) Deliver finished video | — | — |
| 35 | — | — | — | [H06](#h06) Review every delivery goal together |
| 36 | [V05](#v05) Rehearse full local qualification | — | — | — |
| 37 | [D04](#d04) Assemble the project closeout | — | — | — |

## Assignment details

<a id="group-b"></a>
### B · Build, resource limits and recovery of the installation

**Root** · crates/broadsword/src/{config,buildsrc,install,cleanup,slot_gate,sys,lock}.rs and buildsrc/, scripts/{housekeeping,fresh_clone_check,cold_move,move_check,backup_status}.py

**Verification** · install, install_other_checkout, buildsrc, test_housekeeping, test_fresh_clone_check

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="b01"></a>**B01** | 1 | — | **Prove two-repo bootstrap**<br>Inventory the installed runner, toolchain, lockfiles and staged SDK requirements. Rehearse an offline install in a disposable clean layout including a path with spaces. | One documented entry point builds and tests both checkouts. Missing Forge or native inputs give precise recovery guidance. |
| <a id="b02"></a>**B02** | 1 | — | **Check the shared build budget**<br>Exercise low disk, RAM, commit charge, CPU admission, waiting and cancellation using controlled fixtures. Check safe pruning and multiple worktrees. | Unsafe admission is refused before a job starts. No active output, installed binary or retained evidence is pruned. The 20 GB reserve holds. |
| <a id="b03"></a>**B03** | 2 | [B01](#b01) | **Prove rebuilds are current**<br>Change a source, build script, manifest and revision separately. Compare installed CLI, MCP, build records and test provenance after rebuilding. | All identify the intended source and dirty state. A stale binary or wrong workspace fails the check. |
| <a id="b04"></a>**B04** | 2 | [B01](#b01) | **Rehearse a machine move**<br>Audit both histories, tags, native checksums and evidence references offline. Check NUL-delimited Git paths in move_check and simulate a relocated checkout. | Restore into disposable storage and run the smoke suite. Report missing backups without publishing or moving original files. |

<a id="group-t"></a>
### T · Task board, agent scheduling and worktrees

**Root** · crates/broadsword/src/{task.rs,task/,worktree.rs,pause.rs}, scripts/{auto_agent,slot_check,stale_claims,stall_restart,wake_on_event,reapply,session_end_check}.py and driver scripts

**Verification** · tasks, worktrees, test_auto_agent, test_stale_claims, test_start_driver

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="t01"></a>**T01** | 1 | — | **Prove parallel claim isolation**<br>Stage two disjoint tasks and one overlapping claim in a disposable repository. Exercise stale ownership, pauses, cancellation and re-entry. | Disjoint work runs. A collision cannot write or silently take ownership. Pausing and resuming preserve the correct worktree. |
| <a id="t02"></a>**T02** | 2 | [T01](#t01) | **Recover an interrupted agent**<br>Stop a local worker before and after it records a result. Inspect wake, restart, reapply, stale-claim expiry and archive behavior. | Exactly one task resumes. Existing edits survive. End-of-session reporting identifies stranded work without guessing that it succeeded. |
| <a id="t03"></a>**T03** | 3 | [T02](#t02), [Q02](#q02), [B02](#b02) | **Qualify a real mixed queue**<br>Run a disposable local exercise with separate root and Forge claims, one shared-file request, a failed worker and a reviewer handoff. Record wait and retry time. | No duplicate launches, silent drops or overlapping owners. The report distinguishes work time, build wait, review wait and failures. |

<a id="group-j"></a>
### J · Execution, checkpoints and recovery

**Root** · crates/broadsword/src/{job.rs,job/,record.rs,recover.rs,git.rs,scrub.rs,donecheck.rs,donecheck/}

**Verification** · jobs, recovery, secrets, scrub, checkpoint_secret, donecheck

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="j01"></a>**J01** | 1 | — | **Make interrupted runs recoverable**<br>Replay review 12 on disposable tracked, untracked and explicitly opted-in ignored inputs. Include concurrent edits, failed tests and a restart. | Original refs and coverage are reported accurately. Recovery preserves later user edits and never promises excluded data. |
| <a id="j02"></a>**J02** | 1 | — | **Tighten sensitive-path reporting**<br>Audit overbroad prefix matches and delimiter ambiguity in secret_skipped using synthetic filenames only. Check exact exclusions before narrowing anything. | Harmless lookalikes behave as intended. Protected names stay excluded. Weird delimiters and Unicode round-trip without disclosing contents. |
| <a id="j03"></a>**J03** | 2 | [J01](#j01) | **Contain subprocess failures**<br>Stress output flooding, redaction across buffer boundaries, timeouts, descendant cleanup and interrupted log writes. Specify an off-Windows process-tree strategy. | Local checks retain bounded diagnostics and the actual failing exit. Record unexecuted platform cases for X08. |
| <a id="j04"></a>**J04** | 3 | [J02](#j02), [J03](#j03) | **Test recovery under contention**<br>Interrupt parallel jobs sharing a project and restart the runner. Check locks, job records and rollback candidates together. | Each run recovers its own files only. A corrupted record fails safely with a usable diagnostic. |

<a id="group-q"></a>
### Q · Merge queue, gating and review

**Root** · crates/broadsword/src/{queue/,reviewer.rs,perfgate.rs,flake.rs,wtgit.rs,affected.rs,deprule.rs}

**Verification** · queue, queue_train, queue_postcheck, queue_shadow, wtgit, perfgate

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="q01"></a>**Q01** | 1 | — | **Reconcile queue behavior with the plan**<br>Exercise existing queue run --all, interrupted drains, parallel review, attribute lookup at the reviewed tip and ownership of the merge lock. | A competing caller cannot merge twice. A moved tip forces the proper recheck. Record already satisfied backlog entries. |
| <a id="q02"></a>**Q02** | 2 | [Q01](#q01) | **Keep advisory work off the merge path**<br>Trace shadow timing. Move only non-gating work after fast-forward where safe. Preserve required high-risk agreement, timeouts and restart bookkeeping. | Slow advisory work cannot conceal a failed required review. Cancellation or a crash never creates two verdicts for one revision. |
| <a id="q03"></a>**Q03** | 2 | [Q01](#q01) | **Reduce shared mutable queue state**<br>Address REV-HAR-07 in queue postcheck and review state. Give pending work and review serialization explicit lifetimes. Exercise bisect, rejected and partially merged trains. | Concurrent runs cannot leak outcomes or bypass serialization. Post-merge failures remain visible and recoverable. |
| <a id="q04"></a>**Q04** | 3 | [Q03](#q03) | **Prove selective checks are safe**<br>Compare affected-package selection and dependency checks against whole-workspace truth on changes to sources, manifests, native inputs and shared configuration. | Every affected target is included. Unknown impact expands coverage. Flakes and perf-gate variance stay visible. |

<a id="group-k"></a>
### K · CLI and MCP interface

**Root** · crates/broadsword/src/{mcp.rs,tools.rs,tools/,error.rs,json.rs,main.rs} and tests/{mcp,mcp_call,tools,cli}.rs

**Verification** · mcp, mcp_call, tools, cli

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="k01"></a>**K01** | 1 | — | **Trace argument boundaries**<br>Trace CLI and MCP run requests into a local argument recorder. Try empty strings, spaces, quotes and Unicode on Windows. Distinguish display formatting from actual process arguments. | The child receives exactly the intended argument array. Invalid tool arguments are rejected without starting a job. |
| <a id="k02"></a>**K02** | 1 | — | **Exercise queued cancellation**<br>Cover queued read-only, active read-only and mutating requests, late cancellation and repeated request IDs. Start from the existing cancellation implementation. | A cancelled pending call never launches. Unrelated replies and pings remain responsive. No child survives an acknowledged stop. |
| <a id="k03"></a>**K03** | 2 | [K01](#k01), [K02](#k02) | **Make failures actionable**<br>Finish the CLI and tools portion of REV-HAR-07. Replace ambiguous input and error paths incrementally, preserving stable output and exit codes. | Equivalent bad CLI and MCP requests identify the same invalid field or state. Existing valid clients still work. |

<a id="group-i"></a>
### I · Model clients, prompts and review budgets

**Root** · clients/, templates/, scripts/{review_costs,usage_sum,review_dispute,shadow_adjudicate,shadow_canary,shadow_report,shadow_spotcheck}.py

**Verification** · test_codex_coder, test_openai_mcp, test_openai_review, test_usage_sum, test_shadow_canary

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="i01"></a>**I01** | 1 | — | **Verify the local coder and reviewer contract**<br>Check prompt presence, files in scope, tool schemas, malformed replies, refusal, cancellation and rate-limit handling with recorded, sanitized inputs. | A missing template, unsupported tool or incomplete response cannot be reported as successful work. |
| <a id="i02"></a>**I02** | 2 | [I01](#i01) | **Close budget-accounting gaps**<br>Exercise simultaneous reservations, retry and restart accounting, failed calls, unknown pricing and usage reconciliation. Add missing review_costs coverage where needed. | The same attempt is charged at most once. Unpriced and failed requests are visible. No paid calls are made. |
| <a id="i03"></a>**I03** | 3 | [I02](#i02), [Q02](#q02) | **Qualify review independence**<br>Reconcile reviewer identity, shadow verdicts, dispute handling, prompt boundaries and audit trails across the clients and queue. | Self-review cannot satisfy required independence. A dissent or missing verdict remains traceable to the exact submitted diff. |

<a id="group-o"></a>
### O · Benchmarks, developer performance and scoring

**Root** · bench/{coder,reviewer,drift,instruct}/ and scripts/{baseline,baseline_extras,dev_metrics,hotspots}.py

**Verification** · bench test_provider_errors, test_run_attempts, test_replay, test_drift, test_instruct

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="o01"></a>**O01** | 1 | — | **Audit benchmark runner integrity**<br>Check provider error diagnostics including reviewer stderr, response parsing, timeout and replay paths, regrading and score aggregation across all four suites. | Known good and bad submissions separate correctly. Missing output cannot score a pass. Diagnostics are sanitized and retained. |
| <a id="o02"></a>**O02** | 2 | [O01](#o01) | **Evaluate long-task rule adherence**<br>Replay the existing drift and instruction suites offline. Track compliance and task correctness by step, including the first violation and any recovery. | The scorer catches a planted violation even when final output looks correct. No unsupported live-model ranking is published. |
| <a id="o03"></a>**O03** | 2 | [O01](#o01) | **Replace unmatched speedup evidence**<br>Use the Stage 7 case map. Compare equal assertions, fixtures, profiles, hardware and cache state, separating full suites from fast feedback. Record repetitions and regressions. | A reproducible matched comparison has hashed raw logs. Otherwise keep the speedup withdrawn. |
| <a id="o04"></a>**O04** | 3 | [O03](#o03), [T03](#t03) | **Measure useful agent throughput**<br>Compare one worker and a small parallel cohort on matched briefs. Record correct merges, retries, build wait, peak memory, review load and disk growth. | Recommend concurrency from repeatable accepted work per hour. Include slower cases and abort conditions. |

<a id="group-v"></a>
### V · Verification, evidence and CI

**Root** · scripts/{verify_swarm,forge_merge,check_ci_workflow,main_provenance,node_check,readiness,brief_lint,brief_preflight}.py, matching tests and root .github/workflows/

**Verification** · test_verify_swarm, test_forge_merge, test_check_ci_workflow, test_brief_lint

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="v01"></a>**V01** | 1 | — | **Independently replay the deep review**<br>Map findings 1–14 to fix commits, evidence and original counterexamples. Begin with recovery and Swarm 9–13. Use a distinct reviewer who did not write the fix. | Report each replay as reproduced, fixed on the recorded inputs, failed, or blocked. Historical artifact checks and present-code replays have separate columns. |
| <a id="v02"></a>**V02** | 1 | — | **Check task-to-merge enforcement**<br>Trace claimed files, brief provenance, mechanical checks, dependency rules and evidence validation through local CI equivalents. Use a changed brief and a missing comparator as controls. | The check fails at the correct boundary and shows the actual command, exit, attempts and test counts. |
| <a id="v03"></a>**V03** | 2 | [V02](#v02), [N01](#n01) | **Reconcile local and CI coverage**<br>Map tier presets to executed commands, native selectors, license checks and CI. Inject spawn failure, parallel fail-fast, skips, stale test provenance and an altered historical artifact. | No lane hangs or silently disappears. Both validators reject changed bytes. Record a full inventory including filtered and ignored tests. |
| <a id="v04"></a>**V04** | 3 | [V03](#v03) | **Reduce verification debt**<br>Refresh Forge lint budgets and ignore inventory from a current run. Assign fixes to their source owners. Audit the Python governance suite and the Windows timing races. | No raised cap or hidden skip. Every surviving exception has an owner, reason and replay command. Reserve shared CI edits for integration. |
| <a id="v05"></a>**V05** | 5 | [V01](#v01), [V04](#v04), [T03](#t03), [J04](#j04), [K03](#k03), [I03](#i03), [H06](#h06), [B03](#b03), [B04](#b04), [Q04](#q04), [O02](#o02) | **Rehearse full local qualification**<br>Run clean bootstrap, harness integration, script and client tests, Forge workspace, full Swarm, native and license checks, then release performance checks on pinned heads. | Publish a local support matrix with raw evidence and independent reproduction. Explicitly list platform or delivery gaps and every losing case. |

<a id="group-n"></a>
### N · Native SDKs, dependency policy and supply chain

**Root** · native/manifest.toml, scripts/{native_deps,check_licenses,tech_acq}.py, THIRD_PARTY_NOTICES.md and docs/TECH_ACQUISITION_REGISTRY.md

**Verification** · test_native_deps, test_check_licenses, test_tech_acq

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="n01"></a>**N01** | 1 | — | **Verify the installed native inventory**<br>Reconcile the ten pinned native packages with manifest hashes, staging paths, versions, notices, dynamic loading and the nine native suites. Use the local cache only. | Missing, altered and wrong-version inputs fail closed. Account for fixture packages separately from runtime tests. |
| <a id="n02"></a>**N02** | 2 | [N01](#n01) | **Test isolation and redistribution inputs**<br>Exercise standalone Forge and harness injection, relocation, missing libraries, ambient conflicting binaries, media codec choices and dependency attribution. | Both paths select the intended DLLs. No ambient fallback or GPL linkage. List missing redistribution inputs and hold outbound licensing for X10. |
| <a id="n03"></a>**N03** | 3 | [N02](#n02) | **Refresh acquisition decisions**<br>Reconcile the technology registry with actual wrappers, remaining comparator gaps, vendor updates and fixture provenance. Review research intake tooling only within Broadsword. | Every proposed acquisition has a use, source, license, integration owner and go/no-go reason. No quarantined research files are accessed. |

<a id="group-d"></a>
### D · Governance, Python maintenance and continuity

**Root** · scripts/{roadmap_status,ledger_check,sync_playbook}.py and matching tests, documentation inventory, root Python packaging proposal

**Verification** · test_roadmap_status, test_ledger_check, test_sync_playbook

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="d01"></a>**D01** | 1 | — | **Reconcile current and historical plans**<br>Compare ROADMAP, node notes, repository evidence and the development backlog. Flag retired language targets, obsolete wrapper claims, queue features already present and stale package counts. | Propose precise corrections for 1.7, 1.10, 1.11, 2.10, 3.10–3.12, 3.24–3.26 and 5.1–5.4. Preserve historical evidence and milestones. |
| <a id="d02"></a>**D02** | 2 | [D01](#d01) | **Close Python maintenance findings**<br>Address REV-PY-02 and REV-PY-03. Inventory package entry points, tests and actual callers of legacy ledger, sync, dispute and shadow scripts. Coordinate B04 and I02. | Every retained tool has a valid invocation and test. List retirement candidates separately for authorization. No unilateral source removals. |
| <a id="d03"></a>**D03** | 3 | [D02](#d02), [N03](#n03) | **Prepare reproducible handoffs**<br>Reconcile install, moving, backups, configuration, review procedure and user-facing command examples with the verified code. Distinguish adopted rules from old scaling proposals. | A new operator can recover, build and inspect a local result from documented steps. Record unresolved decisions without implementing them. |
| <a id="d04"></a>**D04** | 5 | [V05](#v05), [D03](#d03), [O04](#o04) | **Assemble the project closeout**<br>Link accepted workflows and exceptions to the root and Forge revisions, tests, raw artifacts and reviewer. Reconcile roadmap, progress, lab log and status. Include X01–X12 as decided, evidenced or still blocked. | Every promoted node meets its exact acceptance criterion. Failed and externally blocked items retain their real status. A release decision stays with the owner. |

<a id="group-a"></a>
### A · Asset storage and revision integrity

**Forge** · core/asset-db, core/live-link including store, codec, graph and conversion tests

**Verification** · asset-db, live-link

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="a01"></a>**A01** | 1 | — | **Fix unreadable saved databases**<br>Reproduce finding 15A. Compare AssetDb::default, AssetDb::new and LiveDocument::new. Align ID allocation without weakening validation. Inspect the need for legacy recovery before changing stored data. | Empty, one-record and multi-record databases reload. Subsequent inserts allocate distinct valid IDs. Corrupt fixtures still fail. |
| <a id="a02"></a>**A02** | 2 | [A01](#a01) | **Commit a consistent asset revision**<br>Expose a stable source ID, version, format and digest. Stage a manifest and blobs together. Define old-schema and incomplete-write handling. | An interrupted update preserves the previous readable revision. Missing, stale and tampered blobs fail before active state changes. |
| <a id="a03"></a>**A03** | 2 | [A01](#a01) | **Make derived updates reliable**<br>Trace the Windows watcher lock race and concurrent cache writes. Verify transitive invalidation, duplicate changes, stale completions and asset removal. | One changed source reaches the intended dependents once. An unrelated asset remains unchanged. Repeated contention never publishes a partial result. |
| <a id="a04"></a>**A04** | 2 | [A02](#a02) | **Carry physical identity across consumers**<br>Bind geometry, coordinate frame, material, units, analysis and exported body to the same part revision. Reject mismatched and unsupported combinations. | An edit invalidates prior results. A failed update leaves the last coherent revision intact. Check a non-default material and dimensions. |

<a id="group-s"></a>
### S · Studio session, paint and material continuity

**Forge** · host/desktop-studio/src/session.rs, studio_shell/{interactive,studios}.rs and dedicated session tests. Route lib.rs callbacks to the integrator.

**Verification** · desktop-studio session and paint tests

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="s01"></a>**S01** | 1 | — | **Preserve the material counterexamples**<br>Turn the local audit into separate application regressions for graph-only, painted, fresh-instance, load-over-edit, stale preview and export. Make the expected behavior explicit. | The old version fails at the correct assertions. A manual preset refresh and an unchanged export are positive controls. Keep scratch evidence outside source. |
| <a id="s02"></a>**S02** | 2 | [S01](#s01), [A02](#a02), [H01](#h01), [U01](#u01) | **Save the authored material**<br>Implement 15B. Persist graph source, parameters, tint, paint contribution, selected material and a verified texture revision. Specify what happens for legacy settings-only sessions. | Different artwork yields different saved state. A fresh instance and a previously edited one restore identical intended pixels. Bad input cannot replace a valid workspace. |
| <a id="s03"></a>**S03** | 2 | [S01](#s01), [A03](#a03), [H01](#h01) | **Refresh the DCC consumer**<br>Implement the DCC half of 15C. Bind the preset preview to the actual source texture. Separate raw RGBA working data from encoded PNG payloads and reuse the binding on undo. | Paint, undo and redo each update the correct preview automatically. The observed 52 stale pixels fall to zero without rerunning a preset. |
| <a id="s04"></a>**S04** | 3 | [S02](#s02), [S03](#s03), [G02](#g02) | **Verify both consumers together**<br>Drive one real material through a paint edit, DCC preview, game view, save, reopen, another edit, undo and GLB export. Check frame and asset identity independently. | Input A, changed B and undo A agree across visible consumers and decoded GLB pixels. Loading over a later edit restores the saved state. Explicit refresh is unnecessary. |
| <a id="s05"></a>**S05** | 4 | [S04](#s04), [P03](#p03), [R02](#r02) | **Deliver the hero texture workflow**<br>Use an authored high and low mesh, bake maps, paint layers, material wear and export. Reopen and correct a visible detail from the live UI. | The same hero material survives the whole workflow and reaches a fresh consumer. Retain the original, edited and exported images. Device qualification is X02. |

<a id="group-g"></a>
### G · Game runtime, editor and delivery

**Forge** · domains/game/{game-runtime,game-editor}. Host connection through the integrator.

**Verification** · game-runtime, game-editor

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="g01"></a>**G01** | 1 | — | **Trace runtime consumption**<br>Start with the manual document-binding control from finding 15. Follow source ID to the entity, decoded texture and render submission. Specify a same-scene reference image and an unrelated entity. | A test distinguishes metadata change from a visible pixel change. The unrelated entity stays unchanged. Report missing connections before modifying them. |
| <a id="g02"></a>**G02** | 2 | [G01](#g01), [A02](#a02), [H01](#h01) | **Consume live material revisions**<br>Bind the running scene to the document, update the right material and frame on edit, coalesce duplicates and reject stale revisions. Expose the host adapter contract. | New pixels appear while running, survive undo and cannot be replaced by an older completion. Compare stable cropped output, not only a whole-frame hash. |
| <a id="g03"></a>**G03** | 2 | [G01](#g01) | **Author and replay a level**<br>Connect scene editing, placement, terrain, navigation, script graph, undo, persistence and play-in-editor. Start empty and use no hidden scene generator. | A user-authored EVOLUTION or Habit level reloads, runs and can be edited again. Missing assets and invalid scripts have actionable failures. |
| <a id="g04"></a>**G04** | 3 | [G02](#g02), [G03](#g03) | **Produce a portable build**<br>Capture the actual level, textures, audio, geometry, controls, runtime and manifest. Reject missing inputs instead of silently substituting a demo. | A clean local extraction starts and finishes the authored level offline. Altering an asset fails verification. Second-machine evidence belongs to X06. |
| <a id="g05"></a>**G05** | 4 | [A04](#a04), [F02](#f02), [C02](#c02), [G03](#g03), [G02](#g02) | **Run the revised engineering part**<br>Spawn the analyzed part in a running level. Check scale, mass, material, collision shape, restitution and associated analysis on an edit and a reload. | The actual simulation uses the revised properties. A stale study cannot attach. Compare a controlled physical response with the source model. |

<a id="group-p"></a>
### P · Input, raster, brush and texture tools

**Forge** · platform/window-input and domains/image/{raster,brush-engine,texture-author}

**Verification** · window-input, raster, brush-engine, texture-author

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="p01"></a>**P01** | 1 | — | **Prepare the pen experiments**<br>Trace event timestamps through the paint surface. Test coordinate transforms, pressure, tilt, pen-up, cancel, latency CSV and replay. Prepare the matched tablet protocol. | Fixed input samples land on expected pixels. Lost focus terminates strokes. Synthetic timing is labeled and physical measurement goes to X02. |
| <a id="p02"></a>**P02** | 2 | [P01](#p01) | **Connect painting at working size**<br>Route real raster layers and pressure-sensitive brushes into a reusable editing surface. Check undo, memory pressure, sparse tiles and large canvas behavior. | A 16k square, 50-layer workload has measured interaction and memory data. Undo restores a known pixel region across tile edges. |
| <a id="p03"></a>**P03** | 3 | [P02](#p02), [R01](#r01) | **Qualify texture outputs**<br>Support UV seams, normal baking, material wear and tagged color export. Feed common fixtures into the host through an adapter. | The baked result meets an agreed error budget including seams. The material renders with the intended channel order and color interpretation. |

<a id="group-r"></a>
### R · Color, GPU and rendering quality

**Forge** · platform/{color,gpu}, domains/render/{render,path-tracer,adaptive-render,studio-render}

**Verification** · color, gpu, render, path-tracer, studio-render

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="r01"></a>**R01** | 1 | — | **Establish a shared color reference**<br>Use the existing OCIO bridge and pin a config, transforms, test patches, transfer functions, alpha handling and tolerance. Cover missing and invalid transforms. | CPU and available GPU paths reproduce known patches. An intentionally wrong transform fails. Provide the same fixture to every image-producing host path. |
| <a id="r02"></a>**R02** | 2 | [R01](#r01) | **Compare across Studio modes**<br>Use the same import, texture, DCC, real-time, compositor, video and still-export patches. Log each unavailable mode and repeat the check as its adapter lands. | Each exercised mode matches the pinned reference. Report unavailable modes and withhold full 1.11 credit until every required path is covered. |
| <a id="r03"></a>**R03** | 1 | — | **Requalify renderer milestone 2.5**<br>Inventory existing external references against the original c15 plan. Match camera, lighting, environment, exposure, geometry and color transform. Use permitted local captures or record the missing reference. | A Khronos Sample Viewer comparison reports per-model mean, p99 and failures, including a known-bad light. Internal CPU/GPU parity remains a separate result. |
| <a id="r04"></a>**R04** | 2 | [R01](#r01) | **Resolve path-tracer artifacts**<br>Isolate glass shadow halos and variance at 1024 samples. Compare matched lighting and material settings with an independent conventional render. Check denoise and fallback paths. | Report error, variance, sample count and runtime for all fixtures including losers. Preserve Cornell and shared-material agreement. |
| <a id="r05"></a>**R05** | 3 | [R04](#r04) | **Prove the actual render path**<br>Trace which host and standalone renderers consume the scene, test large instancing and imported glTF/USD, color and adaptive fallback. Retest two backend shader paths where available. | Renderer identity, adapter and fallback are recorded. A selected scene change survives save and reaches the requested output without a hidden substitute. |

<a id="group-m"></a>
### M · Modeling, character production and DCC

**Forge** · core/{mesh-kernel,scene}, domains/model/{animation-core,character-assets,procedural-geometry,rigging-tools,sculpting} and dedicated DCC fixtures

**Verification** · mesh-kernel, scene, procedural-geometry, sculpting, rigging-tools, animation-core

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="m01"></a>**M01** | 1 | — | **Create editable geometry**<br>Recheck watertight booleans, modifier history and reusable generators. Connect modeling and sculpt operations to a persistent scene. | A 100k-triangle pair remains watertight. A reusable generator reopens. Measure the five-million-polygon sculpt and record undo accuracy. |
| <a id="m02"></a>**M02** | 2 | [M01](#m01) | **Qualify character import**<br>Use a cleared artist-authored USD fixture with provenance. Preserve hierarchy, materials, skeleton, units and animation through import and export. | Reimport reproduces the reference properties. Report missing assets and unsupported features. Keep this separate from original character creation. |
| <a id="m03"></a>**M03** | 2 | [M01](#m01) | **Bind rigging to the timeline**<br>Build a biped rig, skin it, edit controls and keys, blend walk/run and check slope foot placement. Exercise editable save and reopen. | A keyed rig keeps transforms and weights. A broken joint or invalid track fails clearly. Playback and exported frame samples agree. |
| <a id="m04"></a>**M04** | 4 | [M03](#m03), [R05](#r05), [S05](#s05) | **Complete an original DCC project**<br>Start with an empty scene, model, texture, rig, animate and render a new character through Studio. Record the steps and reload midway. | Another operator can reproduce the sequence, alter a key and render the revised shot. A supplied character import cannot replace this test. |

<a id="group-z"></a>
### Z · Physics, crash and numerical performance

**Forge** · domains/physics/ and domains/game/crash-race. Coordinate shared numerical changes with F.

**Verification** · rigid-body, soft-body, fluids, destruction, crash-sim-core, crash-sim-io, crash-sim, crash-race

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="z01"></a>**Z01** | 1 | — | **Recheck the physics baseline**<br>Repeat deterministic stacks and replays, dam break, visible smoke and wall fracture using fixed inputs. Check contacts, conservation, threading and scene handoff. | Record the 1,000-body stack and repeatability, fluid reference errors, fragment accounting and failing seeds. Keep rendering and solver measures separate. |
| <a id="z02"></a>**Z02** | 2 | [Z01](#z01) | **Requalify crash and deformable workloads**<br>Replay frozen crash fixtures, solver layout parity, thin shells, calibration, soft-body teardown, determinism and race behavior. Use identical work and precision for timings. | Report solver and frame times, deformation histories, drift and any ignored cases. Full external vehicle validation remains X09. |
| <a id="z03"></a>**Z03** | 3 | [Z02](#z02), [F01](#f01) | **Constrain experimental solver claims**<br>Review opt-in NeDO, fallback detection and conventional solvers on stiff and heterogeneous cases. Reproduce regressions before changing defaults. | Publish matched residual, convergence and timing results including losses. No experimental solver silently replaces a trusted path. |

<a id="group-c"></a>
### C · CAD, assemblies and CAM

**Forge** · domains/cad/{brep-kernel,constraint-sketch,parametric-cad,assemblies-drawings,cam}

**Verification** · brep-kernel, constraint-sketch, parametric-cad, assemblies-drawings, cam

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="c01"></a>**C01** | 1 | — | **Recheck sketch and solid exchange**<br>Use the existing OCCT bridge. Import STEP, inspect units and topology, fillet a chosen edge, re-export and reimport. Include under- and over-constrained sketch cases. | A 30-constraint sketch reports correct degrees of freedom and solve time. The solid remains valid with expected topology and volume. |
| <a id="c02"></a>**C02** | 2 | [C01](#c01) | **Make edits regenerate real geometry**<br>Connect the feature tree to sketch constraints and the current B-rep. Resolve downstream faces and invalidate dependent results after dimension edits. | Changing one dimension regenerates the correct shape. Suppressing or undoing restores it. Failed regeneration preserves the prior solid. |
| <a id="c03"></a>**C03** | 3 | [C02](#c02) | **Drive assemblies and drawings**<br>Build mates and projections on regenerated geometry. Detect conflicting mates and stale drawing references. Export a dimensioned DXF. | A ten-part assembly moves as constrained. Update one part, regenerate, reimport DXF and verify scale and dimensions. |
| <a id="c04"></a>**C04** | 3 | [C02](#c02) | **Finish the CAD to CAM workflow**<br>Carry the same part revision through Studio, stock preview, simulation and export. Check offsets, units, bounds and rejection of invalid geometry. | The exported job and drawing identify the intended part. Final independent viewer and physical acceptance are X04. |

<a id="group-f"></a>
### F · Numerics, FEM and simulation

**Forge** · core/numerics, domains/sim/ and host/desktop-studio/src/providers/simulation.rs with FEM-specific tests

**Verification** · numerics with default and all features, fem, cfd, multiphysics, block-sim, matrix-lang, sim-studio

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="f01"></a>**F01** | 1 | — | **Separate solved cases from open accuracy work**<br>Recheck Brent, Newton, RK45 and Cholesky fixes under adversarial inputs. Repeat the documented cantilever and support cases with pinned analytic references. | Preserve the measured 0.69% cantilever result within the 1% requirement or report drift. Keep the roughly 1.49% supported case and peak stress limits visible. |
| <a id="f02"></a>**F02** | 3 | [F01](#f01), [A04](#a04), [C01](#c01) | **Validate stress and physical binding**<br>Extend mesh refinement, distributed load and support controls. Check reactions, equilibrium, units, allowable properties and revision ownership. Reject unsupported CAD shapes explicitly. | Report displacement and stress convergence separately. No peak stress or safety factor gains validated status from deflection alone. A material edit invalidates the prior study. |
| <a id="f03"></a>**F03** | 1 | — | **Qualify cavity flow**<br>Wire CFD to shared numerical primitives where useful. Pin Ghia data, grid, Reynolds number, boundary conditions and convergence rules. | Velocity profiles and conservation match stated tolerances across refinements. Report unstable regimes and a bad boundary control. |
| <a id="f04"></a>**F04** | 3 | [F02](#f02), [F03](#f03) | **Couple thermal expansion**<br>Carry a temperature field into the structural model with consistent units and boundary conditions. Reproduce the specified published COMSOL tutorial under matched assumptions. | Compare fields, displacement and balance with the reference. A wrong expansion coefficient produces a detectable discrepancy. |
| <a id="f05"></a>**F05** | 2 | [F01](#f01), [U01](#u01) | **Build editable block simulation**<br>Connect a saved graph to simulation steps and scope output. Define feedback, state and sample timing. Tune a PID-controlled motor through the UI. | A reopened diagram tracks the setpoint within agreed steady-state and transient limits. Invalid loops and unstable settings fail visibly. |
| <a id="f06"></a>**F06** | 2 | [F01](#f01) | **Connect the numerical notebook**<br>Back matrix operations with current numerics, script execution, plots and durable cell inputs. Run a reference signal-processing tutorial end to end. | A clean rerun reproduces arrays and plots within recorded tolerances. Changed inputs invalidate dependent outputs. |
| <a id="f07"></a>**F07** | 4 | [F04](#f04), [F05](#f05), [F06](#f06) | **Unify Sim and Analysis Studio**<br>Run the benchmark set from one app with shared units, model IDs, settings and result provenance. Include failure and cancellation paths. | Every claimed benchmark has an app-level result equal to its checked reference. An interrupted or stale result cannot be presented as current. |

<a id="group-l"></a>
### L · Audio devices, DSP and music production

**Forge** · platform/audio-device and domains/audio/{audio-dsp,daw}

**Verification** · audio-device, audio-dsp, daw

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="l01"></a>**L01** | 1 | — | **Exercise device readiness**<br>Verify actual backend selection, input/output configuration, buffering, clock drift, underrun counters, disconnect and latency recording. | A synthetic dropout is detected. The local report distinguishes simulated input from the physical X03 soak. |
| <a id="l02"></a>**L02** | 2 | [L01](#l01) | **Prove the 64-track audio path**<br>Run the effect graph with time and allocation measurements. Check existing CLAP hosting, bounded failure and automation. Prepare the permitted external plugin test. | A deterministic offline mix matches the reference. Report deadline misses and plugin failures. Live playback and outside-plugin acceptance go to X03. |
| <a id="l03"></a>**L03** | 3 | [L02](#l02), [W01](#w01) | **Integrate the DAW**<br>Record/import multitrack sources, align takes to the shared timeline, automate effects and routing, save, reopen and bounce stems. | A reopened mix has the expected channel order, gain, duration, aligned transients and plugin state. |
| <a id="l04"></a>**L04** | 4 | [L03](#l03) | **Finish a mixed track**<br>Complete a real song in Audio Studio. Exercise record, trim, overdub, mute, gain, effects and master delivery. Stage physical capture with X03. | A finished track and stems reopen and null against the saved reference within a declared tolerance. Physical capture remains explicitly pending until tested. |

<a id="group-w"></a>
### W · Timeline, media editing and delivery

**Forge** · platform/{timeline,mediaio}, domains/media/ and host/desktop-studio/src/media_export.rs

**Verification** · timeline, mediaio, compositor, nle, motion-graphics, desktop-studio media_export

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="w01"></a>**W01** | 1 | — | **Lock down common time**<br>Recheck the media-clock correction across frame rates and BPM. Drive animation, audio and video from one timeline. Test partial output and state restoration. | Decoded frame count, timestamps, sample boundaries and final playhead agree. Reproduce 30 frames at 60, 120 and 240 BPM. |
| <a id="w02"></a>**W02** | 2 | [W01](#w01), [R01](#r01), [U01](#u01) | **Integrate compositing**<br>Connect editable graph state to real footage, color transforms, keying, grading, masks and tracking. Use host adapters for cross-domain raster data. | A patch follows a moving surface through keying and grading. Reopened frames match reference masks, track locations and pixel samples. |
| <a id="w03"></a>**W03** | 2 | [W01](#w01) | **Produce a real nonlinear edit**<br>Bind edits, splits, transitions, proxy relinking, seeking, caching and render queue output to the timeline and decoder. Progress from a short fixture to ten minutes. | Decode the 4K output and verify all expected timestamps, frames and audio samples. Report stalls, drops and peak storage. |
| <a id="w04"></a>**W04** | 2 | [W01](#w01) | **Produce motion graphics**<br>Connect keyframes, text, vectors, animation curves and scripting. Author an original animated title, reopen and retime it. | Compare sampled frames and key times before and after the retime. The result must also render in the edit. |
| <a id="w05"></a>**W05** | 4 | [W02](#w02), [W03](#w03), [W04](#w04), [L03](#l03) | **Deliver finished video**<br>Combine edited footage, composite, titles and a real multitrack mix. Reopen the project, change one source and export again. | The decoded master has continuous frames, intended color, synchronized audio and the revised shot. Retain the delivery file and verification output. |

<a id="group-e"></a>
### E · Electronics and board design

**Forge** · domains/eda/eda-pcb and dedicated EDA integration fixtures

**Verification** · eda-pcb

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="e01"></a>**E01** | 1 | — | **Validate the board workflow**<br>Trace schematic and netlist through layout, routing, clearance checks, drill files and Gerber output. Include open, short and clearance faults. | Each planted electrical or rule violation is caught. Valid layers, nets and drill dimensions agree with the board. |
| <a id="e02"></a>**E02** | 3 | [E01](#e01) | **Deliver the EDA project**<br>Exercise board editing, saving, reopening and export through Studio. Prepare a reviewable fabrication bundle and a functional acceptance plan. | A second local viewer checks layer alignment, scale, holes and outline. External validation and fabrication are X05. |

<a id="group-y"></a>
### Y · Geospatial tools and terrain

**Forge** · domains/geo/gis-core and dedicated Geo fixtures

**Verification** · gis-core including proj_gdal_native

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="y01"></a>**Y01** | 1 | — | **Qualify real geographic data**<br>Use installed PROJ/GDAL, licensed OSM data and a DEM. Check CRS, axis order, nodata, vertical scale and distance against independent control points. | Report coordinate and distance errors. An axis swap, missing datum or invalid cell cannot silently yield a plausible map. |
| <a id="y02"></a>**Y02** | 3 | [Y01](#y01), [G03](#g03) | **Deliver map and game terrain**<br>Persist a styled map with legend, scale and projection. Export print output and feed the same terrain into the level workflow with registration controls. | The game preserves elevations and landmarks. Validate print scale in the file and track physical proof separately in X07. |

<a id="group-dve"></a>
### DVE · Developer tools and self-hosting

**Forge** · domains/dev/ and host/desktop-studio/src/providers/code_intel.rs with dedicated editor tests

**Verification** · code-editor, debugger-profiler, semantic-index, desktop-studio dev_file_safety

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="dve01"></a>**DVE01** | 1 | — | **Protect the editing workflow**<br>Replay mixed newline, incomplete load, read-only preview, dirty navigation, save failure and external-conflict tests. Recheck large files and Rust language services. | No source bytes disappear. Conflicts preserve drafts. A 100 MB file opens and Rust completion and navigation work. Keep the retired target untouched. |
| <a id="dve02"></a>**DVE02** | 2 | [DVE01](#dve01) | **Connect real debugging**<br>Use the existing LLDB-DAP path in the editor. Exercise breakpoints, locals, step, source mapping, process exit, profiling and recovery. | A compiled Rust program can be diagnosed from Studio. Report unsupported targets. Resolve outdated acceptance wording in X11. |
| <a id="dve03"></a>**DVE03** | 2 | [DVE01](#dve01) | **Make project changes semantic**<br>Connect the existing parser index to compiler-aware symbol resolution, references, safe project rename and dead-code inspection. | A cross-file rename compiles and tests. Shadowed names, comments and unrelated symbols are preserved. Seeded live symbols are never reported dead. |
| <a id="dve04"></a>**DVE04** | 4 | [DVE02](#dve02), [DVE03](#dve03) | **Exercise self-hosting**<br>Use Dev Studio in an isolated checkout to edit Broadsword, build, follow diagnostics, debug, test, inspect the diff and reopen the workspace. | A small real change completes end to end from the app with the expected diff, passing tests and no lost editor state. |

<a id="group-u"></a>
### U · Shared platform, graph editor and UI

**Forge** · platform/{nodegraph,editor-shell,vector2d,text}, core/reflect and host/desktop-studio/src/providers/nodegraph.rs

**Verification** · nodegraph, editor-shell, vector2d, text, reflect

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="u01"></a>**U01** | 1 | — | **Expose a reusable graph document**<br>Recheck the graph fixes for failed recomputation, shared sources, signed zero, high ports and duplicate keys. Define versioned nodes, ports, parameters, layouts and error state. | A 500-node graph recomputes only the expected set. A failed evaluation cannot return stale output. Serialized subgraphs reopen with stable identities. |
| <a id="u02"></a>**U02** | 2 | [U01](#u01) | **Provide graph authoring**<br>Offer add, connect, disconnect, inspect, group, undo and reusable subgraph operations in a common editor. Use the same edit model for math and image graphs. | Rewire both graph types through the editor and reopen them. A cycle, unknown kind or incompatible socket is rejected without damaging the prior graph. |
| <a id="u03"></a>**U03** | 1 | — | **Qualify the shared UI at scale**<br>Recheck SVG samples, multilingual shaping, million-line scrolling, property reflection and docking. Save and restore a 20-panel layout and profile frame times. | Show pixel tolerances, correct shaping, edit/serialization parity and a measured 60 fps target. Document any unsupported properties. |

<a id="group-fnd"></a>
### FND · Foundation and extension contracts

**Forge** · core/foundation including jobs, plugin, serialization, undo and trace modules

**Verification** · foundation including jobs in debug and release

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="fnd01"></a>**FND01** | 1 | — | **Recheck critical shared primitives**<br>Replay nested-worker regressions and panic behavior, fuzz math and transforms, validate arenas and spatial structures, and schedule supported leak checks. | Saturated pools complete. Reference identities and ownership checks hold. Report scaling against matched serial work and any unavailable sanitizer. |
| <a id="fnd02"></a>**FND02** | 1 | — | **Test state history and diagnostics**<br>Stress old-version loading, deterministic serialization, undo/redo and traces. Feed real editor commands through long randomized histories. | A 10,000-edit full undo restores the starting bytes. A frame trace opens and a seeded golden-image defect is detected. |
| <a id="fnd03"></a>**FND03** | 1 | — | **Clarify safe extension boundaries**<br>Review hot reload, module lifetime, ABI compatibility, sandbox restrictions and CPU/memory ceilings using project-owned fixtures. Identify unimplemented isolation requirements. | Reload succeeds without a restart. A denied action, runaway fixture or incompatible module fails safely. Do not run unapproved third-party code. |

<a id="group-api"></a>
### API · Studio automation and public capability API

**Both** · Forge core/agent-api and host/desktop-studio/src/studio_shell/{schema,script}.rs. Root docs/stage7/CAPABILITY_CONTRACT_SPEC.* via the integrator.

**Verification** · agent-api, desktop-studio studio_shell_script_parity

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="api01"></a>**API01** | 1 | — | **Inventory what an agent can actually do**<br>Diff UI commands, script operations, schema fields, permission scopes, result IDs and installed providers. Separate simulated presets from executable actions. | A machine-readable matrix identifies missing parity. Unknown capabilities and malformed requests fail without side effects. |
| <a id="api02"></a>**API02** | 2 | [API01](#api01), [K03](#k03) | **Connect the public interface**<br>Expose missing create, edit, query and undo operations with bounded resources, validation, provenance and cancellation. Keep harness MCP and Studio capability contracts distinct. | A local caller reproduces the same document edits as the UI. A denied request changes no assets. Command replay is deterministic. |
| <a id="api03"></a>**API03** | 4 | [API02](#api02), [G03](#g03), [H02](#h02) | **Build a level through the public API**<br>Use a plain-text brief and only exposed capabilities to create, modify, save, reload and play a simple level. Vary the brief and include unsupported requests. | Independent replay reproduces the actual level and matches requested features. No private state edits, hardcoded answer or paid service is required. |

<a id="group-h"></a>
### H · Host integration, end-to-end acceptance and release

**Both** · Integrator owns Forge host/desktop-studio/src/{lib.rs,main.rs,modes_ui.rs,capability_pipeline.rs,providers/mod.rs,providers/studio_workflows.rs}, shared manifests, lockfiles and consolidated tests. Coordinates root docs and CI.

**Verification** · desktop-studio, workspace dependency guard, both evidence validators

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="h01"></a>**H01** | 1 | — | **Freeze shared interfaces for the first release slice**<br>Record current ownership of the session, asset store and active material. Agree on ID, revision, encoding, write failure behavior, invalidation and an observable consumer update with A, S and G. | A single source texture has a named producer and two consumers. The team can trace old and new values without overlapping edits to lib.rs. |
| <a id="h02"></a>**H02** | 2 | [H01](#h01), [U03](#u03) | **Preserve context in the live shell**<br>Connect the real Model, Paint, Engine and Edit views to one document. Preserve selection, camera, timeline, dirty drafts and relevant undo state. Route host changes for other groups incrementally. | A live switch sequence returns to the original document without lost edits, stale panels or an unintended copy. Record each actual provider used. |
| <a id="h03"></a>**H03** | 3 | [U02](#u02), [S04](#s04), [H02](#h02) | **Qualify the first cross-Studio workflow**<br>Author a material graph from scratch, rewire it, assign it to a hero, paint, save and reopen, change one source, observe DCC and game, undo and export. | An independent reviewer reproduces the saved pixels and both visible updates, including bad asset and interrupted-save controls. Record any unsupported editor operations. |
| <a id="h04"></a>**H04** | 4 | [G05](#g05), [C03](#c03), [F02](#f02) | **Qualify the engineering workflow**<br>Check CAD edit to analysis to gameplay on one traceable part with units, support, load, material, model identity and versioned data in one project. | The exported part, computed result and running body identify the same revision. A stale or mismatched result is refused with a visible reason. |
| <a id="h05"></a>**H05** | 3 | [H02](#h02) | **Land adapters as they become available**<br>Register each tested adapter, expose the command, verify activation and add a cross-mode failure test. Repeat throughout development. Do not wait for the final acceptance exercise. | Each landed feature has an interactive command, a durable artifact and a negative test. List still-unwired modes explicitly at every handoff. |
| <a id="h06"></a>**H06** | 5 | [H03](#h03), [H04](#h04), [H05](#h05), [M04](#m04), [W05](#w05), [L04](#l04), [F07](#f07), [DVE04](#dve04), [E02](#e02), [Y02](#y02), [C04](#c04), [G04](#g04), [API03](#api03), [Z03](#z03), [FND01](#fnd01), [FND02](#fnd02), [FND03](#fnd03), [M02](#m02), [R03](#r03) | **Review every delivery goal together**<br>Run the eleven product journeys and four integrations on a pinned pair. Inventory persistent assets, undo, damaged inputs, native dependencies, accessibility, errors and recovery. Stage hardware cases separately. A missing external reference can be recorded as blocked. | A 15-row acceptance matrix links each workflow to an artifact and reviewer, or a precise unresolved condition. No preset count substitutes for a finished project. |

<a id="group-x"></a>
### X · Owner decisions, machines and external evidence

**External** · Planning and evidence only. No external actions under this plan.

**Verification** · Record the authorization, device or tool, input revision and observed result for each item

| Package | Band | Needs | Deliverable | Acceptance evidence |
|---|---|---|---|---|
| <a id="x01"></a>**X01** | X | — | **Decide repository topology and protection**<br>Choose whether to keep the two repositories, pin a submodule or merge histories. Separately authorize any off-machine backup, remote action or archive cleanup. | Both histories and tags have an independently restorable copy before any cleanup. Keep archival siblings read-only. REV-HYG-01, 05 and 06. |
| <a id="x02"></a>**X02** | X | [P01](#p01) | **Qualify physical pen input**<br>Use a real stylus on the same computer, canvas, brush size and sampling conditions as Krita. Log pressure, tilt, calibration and timing. | Pressure is calibrated and observed stroke lag is no worse than the reference. Retain traces and disclose outliers. |
| <a id="x03"></a>**X03** | X | [L01](#l01), [L02](#l02) | **Qualify audio hardware and plugin**<br>Use physical input/output loopback with the chosen device settings and a cleared third-party plugin. Record the full one-hour soak and the live 64-track workload. | Under 10 ms round trip and zero dropouts for an hour. Record any plugin or device failure separately. |
| <a id="x04"></a>**X04** | X | [C03](#c03), [C04](#c04) | **Confirm the physical CAD delivery**<br>Start independent STEP review as soon as C01 lands. Check the CAM result in a separate viewer after C04. Arrange production only with explicit approval. | Independent solid and simulated output checks pass. A physical part is inspected against its drawing. Log STEP and viewer reviews separately so they can start earlier. |
| <a id="x05"></a>**X05** | X | [E02](#e02) | **Validate a physical board**<br>After explicit approval for file submission and any cost, obtain a fabricator report and arrange fabrication and functional checks. | Retain Gerber acceptance, board identity and a working-board result. Local DRC alone does not close these goals. |
| <a id="x06"></a>**X06** | X | [G04](#g04) | **Run the game on another PC**<br>With approval, move the packaged build to a clean machine without the development checkout. Verify start, controls, loading and completion. | A playable session and package hash are recorded on the second machine. List all missing prerequisites. |
| <a id="x07"></a>**X07** | X | [Y02](#y02) | **Proof the map on paper**<br>Verify print scale, projection, legend and measurements using the exported revision. Obtain approval for any outside service. | Physical output agrees with labeled distances and the terrain version used in the game. |
| <a id="x08"></a>**X08** | X | [J03](#j03), [V03](#v03) | **Verify other platforms**<br>Arrange an authorized native Linux environment or separately authorized CI. Exercise build, subprocess containment, recovery and applicable non-Windows suites. | Archive real target results, unsupported paths and skips. No WSL use or remote triggers in this plan. |
| <a id="x09"></a>**X09** | X | [Z02](#z02) | **Validate the external crash dataset**<br>Only with authorized archive access, pin the complete Camry reference, reconstruct the comparison and check calibration and solver drift. | Keep full-dataset evidence separate from local frozen fixtures. REV-VER-03 also covers pen and audio. |
| <a id="x10"></a>**X10** | X | [N02](#n02) | **Decide distribution scope**<br>Present license and third-party obligations for root and Forge, installers and assets. Obtain explicit user direction before choosing an outbound license or sharing a build. | Record the decision and an approved file inventory. REV-LIC-02 remains open until decided. |
| <a id="x11"></a>**X11** | X | — | **Resolve roadmap wording**<br>Decide stage placement for graph, timeline and numerics. Confirm replacement acceptance wording for retired language work. Keep the retired implementation out of scope. | Approved wording and historical criteria are clearly distinguishable. No study or code in quarantined folders. |
| <a id="x12"></a>**X12** | X | [V05](#v05), [X01](#x01), [X10](#x10) | **Authorize any publication**<br>Review the qualified feature subset, delivery evidence, risks, rollback, backup and license decisions before considering release or remote CI. | Explicit scope-specific authorization comes first. Internal development can continue while decisions wait. |

## Capability index

Snapshot of [ROADMAP.md](../ROADMAP.md) at the source revision. Read the historical language criterion together with X11. Each link in the last column leads to a package above.

| Node and plan | Recorded status | Roadmap acceptance | Packages |
|---|---|---|---|
| [0.1 Build and repo discipline](nodes/0.1.md) | done | Fresh clone builds and tests in one command; CI runs on every commit; build and scratch folders auto-prune and never eat into the 20 GB reserve | [B01](#b01), [B02](#b02), [B03](#b03), [B04](#b04), [T01](#t01), [T02](#t02), [T03](#t03), [J01](#j01), [J02](#j02), [J03](#j03), [J04](#j04), [Q01](#q01), [Q02](#q02), [Q03](#q03), [Q04](#q04), [K01](#k01), [K02](#k02), [K03](#k03), [I01](#i01), [I02](#i02), [I03](#i03), [O03](#o03), [O04](#o04), [V01](#v01), [V02](#v02), [V03](#v03), [V04](#v04), [V05](#v05), [N01](#n01), [N02](#n02), [N03](#n03), [D01](#d01), [D02](#d02), [D03](#d03), [D04](#d04), [X01](#x01), [X08](#x08), [X10](#x10), [X12](#x12) |
| [0.2 Math library](nodes/0.2.md) | done | Full unit tests against reference values; fuzz tests confirm inverse/compose identities | [FND01](#fnd01) |
| [0.3 Data structures and memory](nodes/0.3.md) | done | Benchmarks beat the naive version; zero leaks under sanitizers | [FND01](#fnd01) |
| [0.4 Job system](nodes/0.4.md) | done | Near-linear speedup to your core count on a synthetic workload | [FND01](#fnd01) |
| [0.5 Serialization and asset format](nodes/0.5.md) | done | Save/load round-trip is byte-identical; an old-version file still loads after a schema change | [A01](#a01), [A02](#a02), [A04](#a04), [S02](#s02), [FND02](#fnd02) |
| [0.6 Command and undo system](nodes/0.6.md) | done | 10,000 random edits followed by full undo returns exactly to the start state | [U02](#u02), [FND02](#fnd02) |
| [0.7 Plugin/module system](nodes/0.7.md) | done | A module hot-reloads without restarting the app | [FND03](#fnd03) |
| [0.8 Scripting and automation API](nodes/0.8.md) | done | A script can create, edit and query anything the UI can | [K01](#k01), [K02](#k02), [I01](#i01), [FND03](#fnd03), [API01](#api01), [API02](#api02) |
| [0.9 Logging, tracing, test harness](nodes/0.9.md) | done | One frame's timings open in a trace viewer; golden-image tests flag regressions | [J01](#j01), [J03](#j03), [K03](#k03), [O01](#o01), [O02](#o02), [O03](#o03), [V01](#v01), [V03](#v03), [V05](#v05), [FND02](#fnd02) |
| [1.1 Window and input](nodes/1.1.md) | in progress | Input latency is measured and logged; tablet pressure curve is correct (your stylus-testing work fits here) | [P01](#p01), [X02](#x02) |
| [1.2 GPU abstraction](nodes/1.2.md) | done | The same render and compute shader run on two backends | [R01](#r01), [R05](#r05) |
| [1.3 2D vector renderer](nodes/1.3.md) | done | Passes an SVG conformance subset within pixel tolerance | [U03](#u03) |
| [1.4 Text and fonts](nodes/1.4.md) | done | Ligatures and mixed scripts render; a million-line document scrolls smoothly | [U03](#u03) |
| [1.5 UI framework and editor shell](nodes/1.5.md) | done | A dockable layout saves and restores; 60 fps with 20 panels open | [U03](#u03), [H02](#h02) |
| [1.6 Reflection and properties](nodes/1.6.md) | done | Any struct is editable in an auto-generated inspector, serializable and scriptable with no hand-written glue | [U01](#u01), [U02](#u02), [U03](#u03) |
| [1.7 Node graph framework](nodes/1.7.md) | done | A 500-node graph re-evaluates only dirty nodes; a subgraph saves as a reusable asset; two graph types (math, image) share one editor | [S02](#s02), [G03](#g03), [U01](#u01), [U02](#u02), [H03](#h03), [X11](#x11) |
| [1.8 Timeline framework](nodes/1.8.md) | done | One widget drives an animation track, an audio track and a video track | [W01](#w01), [X11](#x11) |
| [1.9 Media I/O](nodes/1.9.md) | done | Encode/decode round-trips; 4K H.264 plays in real time | [W01](#w01) |
| [1.10 Audio device layer](nodes/1.10.md) | in progress | Under 10 ms round trip; no dropouts over a one-hour run | [L01](#l01), [X03](#x03) |
| [1.11 Color management](nodes/1.11.md) | in progress | The same image matches a reference across every app | [R01](#r01), [R02](#r02) |
| [2.1 Raster image engine](nodes/2.1.md) | done | A 16k × 16k image with 50 layers stays interactive | [P02](#p02) |
| [2.2 Brush engine](nodes/2.2.md) | in progress | Stroke lag on your tablet measures no worse than Krita's | [P01](#p01), [P02](#p02), [X02](#x02) |
| [2.3 Mesh kernel](nodes/2.3.md) | done | A boolean on two 100k-triangle meshes comes out watertight; the modifier stack is fully non-destructive | [M01](#m01) |
| [2.4 Scene system](nodes/2.4.md) | done | 1M instances update at 60 fps; glTF and USD import and export | [R05](#r05), [M01](#m01), [M02](#m02) |
| [2.5 Real-time renderer](nodes/2.5.md) | done | Khronos glTF sample models match the reference renders | [R03](#r03), [R04](#r04) |
| [2.6 Animation core](nodes/2.6.md) | done | An imported character blends walk and run, with foot IK on slopes | [M03](#m03) |
| [2.7 Audio DSP engine](nodes/2.7.md) | in progress | 64 tracks with effects play in real time; a third-party plugin loads | [L02](#l02), [X03](#x03) |
| [2.8 Numerics core](nodes/2.8.md) | done | Matches LAPACK/SciPy outputs on a test suite within tolerance | [Z03](#z03), [F01](#f01), [X11](#x11) |
| [2.9 2D constraint solver and sketcher](nodes/2.9.md) | done | A 30-constraint sketch solves instantly and reports over- or under-constrained states | [C01](#c01) |
| [2.10 Code editor core](nodes/2.10.md) | done | A 100 MB file opens; Rust and LL get completion and go-to-definition | [DVE01](#dve01), [X11](#x11) |
| [3.1 Rigid-body physics](nodes/3.1.md) | done | A 1,000-box stack stays stable; replays are deterministic | [Z01](#z01) |
| [3.2 Soft body and deformables](nodes/3.2.md) | done | Your car crash simulator: a car hits a wall and deforms plausibly in real time | [Z02](#z02), [Z03](#z03), [X09](#x09) |
| [3.3 Fluids and smoke](nodes/3.3.md) | done | Dam-break benchmark looks right; a smoke plume renders | [Z01](#z01) |
| [3.4 Destruction](nodes/3.4.md) | done | A wall shatters into rigid-body chunks | [Z01](#z01) |
| [3.5 Path tracer](nodes/3.5.md) | done | Cornell box converges to the reference; the same material looks consistent in 2.5 and 3.5 | [R04](#r04), [R05](#r05) |
| [3.6 Procedural geometry](nodes/3.6.md) | done | A procedural building or terrain generator saves as a reusable asset (Houdini HDA equivalent) | [M01](#m01) |
| [3.7 Sculpting](nodes/3.7.md) | done | A 5M-polygon sculpt stays interactive | [M01](#m01) |
| [3.8 Texture painting and material authoring](nodes/3.8.md) | done | A high-to-low normal map bakes cleanly; a smart-material wear pass exports straight into your engine | [S03](#s03), [S05](#s05), [P02](#p02), [P03](#p03) |
| [3.9 Rigging tools](nodes/3.9.md) | done | A biped is rigged and a walk cycle animated entirely in-tool | [M03](#m03) |
| [3.10 B-rep CAD kernel](nodes/3.10.md) | in progress | Import a STEP file, fillet an edge, export a STEP that other CAD opens | [C01](#c01), [X04](#x04) |
| [3.11 Parametric feature tree](nodes/3.11.md) | in progress | Change one dimension and the whole part regenerates correctly | [C02](#c02) |
| [3.12 Assemblies and drawings](nodes/3.12.md) | in progress | A 10-part assembly moves correctly through its mates; drawings export to DXF | [C03](#c03) |
| [3.13 CAM](nodes/3.13.md) | in progress | G-code simulates cleanly in a third-party viewer | [C04](#c04), [X04](#x04) |
| [3.14 EDA](nodes/3.14.md) | in progress | A small board design passes a fab's online Gerber check | [E01](#e01), [E02](#e02), [X05](#x05) |
| [3.15 Compositor and color grading](nodes/3.15.md) | in progress | Key a green screen, grade it, and track a patch onto a moving surface | [W02](#w02) |
| [3.16 Nonlinear video editing](nodes/3.16.md) | in progress | Edit and export a 10-minute 4K piece with no dropped frames | [W03](#w03) |
| [3.17 Motion graphics](nodes/3.17.md) | in progress | Recreate an animated title sequence | [W04](#w04) |
| [3.18 DAW features](nodes/3.18.md) | in progress | Record and mix a multitrack song | [L03](#l03) |
| [3.19 FEM solver](nodes/3.19.md) | in progress | Cantilever-beam deflection is within 1% of the analytic answer | [F01](#f01), [F02](#f02) |
| [3.20 CFD](nodes/3.20.md) | in progress | Lid-driven cavity matches the Ghia benchmark | [F03](#f03) |
| [3.21 Multiphysics](nodes/3.21.md) | in progress | A thermal-expansion problem matches a published COMSOL tutorial result | [F04](#f04) |
| [3.22 Block-diagram simulation](nodes/3.22.md) | in progress | A PID controller holds a motor model on target, shown on a scope | [F05](#f05) |
| [3.23 Matrix language and notebook](nodes/3.23.md) | in progress | A MATLAB signal-processing tutorial reproduces end to end | [F06](#f06) |
| [3.24 GIS core](nodes/3.24.md) | in progress | Load OSM data and a DEM, reproject, and measure distances correctly | [Y01](#y01) |
| [3.25 Debugger and profiler](nodes/3.25.md) | in progress | Debug both a Rust program and an LL program from the editor | [DVE02](#dve02), [X11](#x11) |
| [3.26 Semantic code index](nodes/3.26.md) | in progress | A project-wide rename is safe; dead-code inspection is correct | [DVE03](#dve03) |
| [4.1 Game runtime](nodes/4.1.md) | in progress | A small playable build runs on another PC | [G01](#g01), [G02](#g02), [G04](#g04), [G05](#g05), [H04](#h04), [X06](#x06) |
| [4.2 Game editor](nodes/4.2.md) | in progress | A level of EVOLUTION or Habit is built entirely inside Broadsword | [G03](#g03), [G04](#g04), [H05](#h05) |
| [4.3 DCC Studio](nodes/4.3.md) | in progress | Model, rig, animate and render a character from nothing | [S03](#s03), [R02](#r02), [M02](#m02), [M04](#m04) |
| [4.4 Image and Texture Studio](nodes/4.4.md) | in progress | A hero asset is painted, textured and exported | [S01](#s01), [S02](#s02), [S04](#s04), [S05](#s05), [P03](#p03), [R02](#r02), [H03](#h03) |
| [4.5 CAD Studio](nodes/4.5.md) | in progress | A real part is designed and then 3D printed or milled | [C04](#c04), [H04](#h04), [X04](#x04) |
| [4.6 Media Studio](nodes/4.6.md) | in progress | A finished video with a mixed soundtrack is delivered | [W01](#w01), [W05](#w05), [H05](#h05) |
| [4.7 Audio Studio](nodes/4.7.md) | in progress | A finished mixed track | [L04](#l04), [H05](#h05) |
| [4.8 Sim and Analysis Studio](nodes/4.8.md) | in progress | The whole benchmark suite passes from one app | [F07](#f07), [H04](#h04) |
| [4.9 Dev Studio](nodes/4.9.md) | in progress | You develop Broadsword inside Broadsword (the self-hosting milestone) | [DVE01](#dve01), [DVE04](#dve04), [H05](#h05) |
| [4.10 EDA Studio](nodes/4.10.md) | in progress | A board gets manufactured and works | [E02](#e02), [H05](#h05), [X05](#x05) |
| [4.11 Geo Studio](nodes/4.11.md) | in progress | A printed map is produced, and real terrain feeds into the game engine | [Y02](#y02), [H05](#h05), [X07](#x07) |
| [5.1 Unified asset database](nodes/5.1.md) | in progress | Edit a texture in the Image Studio and it updates live in the engine and the DCC | [A01](#a01), [A02](#a02), [A03](#a03), [S01](#s01), [S02](#s02), [S03](#s03), [S04](#s04), [G01](#g01), [G02](#g02), [H01](#h01), [H03](#h03), [H06](#h06) |
| [5.2 Live link and round-trip](nodes/5.2.md) | in progress | A CAD part goes through FEM and lands in the game with its physical properties intact | [A04](#a04), [G05](#g05), [F02](#f02), [H04](#h04), [H06](#h06) |
| [5.3 AI agent layer](nodes/5.3.md) | in progress | An agent builds a simple level from a text brief using only the public API | [API01](#api01), [API02](#api02), [API03](#api03), [H06](#h06) |
| [5.4 Studio UI shell](nodes/5.4.md) | in progress | Switch Model → Paint → Engine → Edit in one window without losing context | [H01](#h01), [H02](#h02), [H05](#h05), [H06](#h06) |
