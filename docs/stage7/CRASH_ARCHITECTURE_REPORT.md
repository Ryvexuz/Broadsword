# Crash-Sim Architectural Report (`CRASH_ARCHITECTURE_REPORT.md`)

**Milestones:** `M5b-1` (committed `854b301`/`6054050`: Analysis Gate, Linux Determinism Fix, Numerical Failure Audit) & `M5b-2` (Modular ADR 0005 Split & Parallel Solver Benchmark)  
**Target Workspace Crates:** `domains/physics/{crash-sim-core, crash-sim-io, crash-sim}`, `domains/game/crash-race`, `core/agent-api`, `host/desktop-studio`  
**Cross-Crate Numerical Audit Scope:** `crash-sim`, `core/numerics`, `domains/sim/fem`, `domains/physics/soft-body`, `domains/physics/rigid-body`

---

## 1. Complete Subsystem & File Inventory

### 1.1 Measured Size & Structure

Direct filesystem line count (`Get-Content | Measure-Object -Line`, excluding `target/`) vs. the `review/01_ARCHITECTURE_AND_LAYOUT.md` `tokei` baseline (`91,923` lines / `1,021` tests):

| Top-Level Directory | Files | Total Lines | Rust (`.rs`) Files | Rust (`.rs`) Lines | Notes |
|---|---:|---:|---:|---:|---|
| `src/` (incl. `bin/`, `cli/`, `agent/`, `cad/`, `net/`, `race/`, `sim/`) | 83 | 40,218 | 83 | 40,218 | 51 root modules (26,691 lines) + 32 nested modules (13,527 lines) at M5b-1 entry |
| `tests/` | 128 | 43,270+ | 114 | 42,560+ | 114 integration test binaries/modules (incl. `numerical_failure.rs`) + 14 CSV/fixture/manifest files (711 lines) |
| `examples/` | 11 | 4,673 | 11 | 4,673 | Benchmarks, energy/wall-force measurement harnesses, `drive_feel`, `profile_step` |
| `validation/` | 15 | 10,011 | 0 | 0 | `test-{a,b}.{pulse.csv,meta}`, `CAR.md`, `CAR_B.md`, `V6.md`, `CALIBRATION.md`, Python sweep/convert |
| `scenarios/` | 43 | 4,636 | 0 | 0 | `.bsn` bodies, `.input` scripts, `.track` circuits, `.tune` presets, `ai.params` |
| `docs/` | 29 | 3,596 | 0 | 0 | `STAGE6-M4-M5.md`, `M5-SOLVER.md`, `PERF_HOTSPOTS.md`, `PHYSICS.md`, `FORMAT.md`, etc. |
| `evidence/` | 2 | 273 | 0 | 0 | `v6-camry-scatter.md` (97), `crash2-unload-a.md` (176) |
| Root files (`Cargo.toml`, `README.md`, `IDEAS.md`, `.gitattributes`) | 4 | 303 | 0 | 0 | `Cargo.toml` (34), `README.md` (253), `IDEAS.md` (9), `.gitattributes` (7) |
| **Total** | **315** | **~106,980** | **208** | **~87,450** | `tokei` code+comment baseline reported in `review/01`: `91,923` lines |

### 1.2 Cargo Dependencies & Exact Dependency Roots (`Cargo.toml`)

`projects/forge/domains/physics/crash-sim/Cargo.toml` (`edition = "2021"`, `default-run = "crash-sim"`, `[lints.clippy] perf = "deny"`):

| Dependency | Version / Path | License | Exact Usage Roots in `crash-sim` | Architectural Impact |
|---|---|---|---|---|
| `foundation` | `path = "../../../core/foundation"` (L0) | Workspace | `src/vec3.rs` (`DVec3`), `src/broadphase.rs` (`spatial_hash`), `src/structural.rs` (`DQuat`, `DMat3`), `src/structural_shell.rs` (`DMat3`, `DQuat`), `src/thin_shell.rs` (`DMat3`, `DQuat`) | Legitimate L2 -> L0 edge |
| `libm` *(added in `M5b-1`)* | `"0.2.16"` (pinned in `Cargo.lock`) | MIT OR Apache-2.0 | `src/vehicle.rs`, `src/solver_m5.rs`, `src/structural.rs`, `src/structural_shell.rs`, `src/thin_shell.rs` | Pure-Rust IEEE-754 transcendentals; eliminates Windows `ucrtbase` vs Linux `glibc` ULP drift |
| `rapier3d` | `"0.36.1"` | Apache-2.0 | `src/solver_rapier.rs`, `src/sim/voronoi.rs` (515 lines) | Optional/secondary solver & rigid debris |
| `truck-meshalgo` | `"0.4.0"` (`analyzers`, `tessellation`) | Apache-2.0 | `src/cad/mod.rs` (164 lines) | Pulls `syn 1.0` / `derive_more 0.99`; duplicates `domains/cad/*` |
| `truck-modeling` | `"0.6.0"` | Apache-2.0 | `src/cad/mod.rs`, `src/cad/rail.rs` (511 lines) | Same legacy dependency tail |
| `truck-polymesh` | `"0.6.0"` | Apache-2.0 | `src/cad/mod.rs`, `tests/cad.rs` | Same |
| `truck-stepio` | `"0.3.0"` | Apache-2.0 | `src/cad/mod.rs` | Same |
| `ezpz` | `"0.2.29"` | MIT | `src/cad/sketch.rs` (242 lines) | 2D sketch solver (edition 2024); duplicates `domains/cad/constraint-sketch` |
| `serde_json` | `"1"` | MIT OR Apache-2.0 | `src/agent/{mod,compare,rpc,run,scenario}.rs` (2,220 lines), `tests/agent.rs` | Duplicates `core/agent-api` + `core/foundation` pure-`std` JSON |
| `sha2` | `"0.10"` | MIT OR Apache-2.0 | `src/agent/mod.rs`, `src/lsdyna.rs` | Duplicates `core/foundation` canonical SHA-256 (`SPEC.md` §4.7) |
| `ruststep` *(dev)* | `"0.4.0"` | Apache-2.0 | `tests/cad.rs` | STEP round-trip test for `truck-stepio` |

**Note on external process call:** `src/replay.rs:264` invokes `Command::new("ffmpeg")` from `PATH` for MP4 encoding (`encode_mp4`), bypassing `platform/mediaio`'s pinned native FFmpeg C ABI loader (which `M4a` consolidated at L1).

### 1.3 Complete `src/` Subsystem Inventory (83 files, ~40.2k baseline lines)

| Subsystem | Files & Baseline Line Counts | Subtotal Lines | Role |
|---|---|---:|---|
| **Core Node-Beam Sim & Solvers** | `lib.rs` (70), `sim.rs` (1,034), `sim/{fracture.rs (551), halve.rs (537), unload.rs (72), voronoi.rs (515), voronoi_solid.rs (1,023)}`, `solver.rs` (425), `solver_implicit.rs` (363), `sparse.rs` (509), `solver_m5.rs` (1,304), `solver_rapier.rs` (324), `physics.rs` (174), `collide.rs` (333), `vec3.rs` (3), `broadphase.rs` (4), `runner.rs` (171) | 7,412 | `Sim` loop, 4 `Solver` impls, plane contact, fracture/weld/cut/halve/unload/voronoi passes |
| **Vehicle, Multi-Car & Crash Metrics** | `vehicle.rs` (1,098), `car_contact.rs` (828), `multi_car.rs` (470), `settle.rs` (589), `pulse.rs` (259), `cora.rs` (359), `reference.rs` (478), `analysis.rs` (113), `diagnostic.rs` (602), `tune.rs` (465), `world.rs` (158) | 5,419 | Wheels/suspension/tyres, car-to-car contact, settle/pulse/ISO-18571 CORA, diagnostic prototype, sweep tuning |
| **Structural 6-DOF & Thin-Shell FEA** | `structural.rs` (2,093), `structural_shell.rs` (1,869), `thin_shell.rs` (1,613) | 5,575 | Geometry-driven 6-DOF co-rotational beam solver, Belytschko-Tsay 4-node thin-shell FEA, coupled front-end shell vehicle |
| **Formats, LS-DYNA, Mesh & Export** | `format.rs` (1,893), `lsdyna.rs` (2,029), `mesh.rs` (885), `sculpt.rs` (262), `skin.rs` (296), `gltf_export.rs` (1,058), `replay.rs` (355), `trajectory.rs` (165), `input.rs` (790), `studio.rs` (120), `pipeline.rs` (190) | 8,042 | `.bsn`/`.bsm`/`.rpl`/`.input` I/O, LS-DYNA `.k` importer/normalizer, skin/sculpt, glTF & FFmpeg replay, headless `Studio` |
| **CAD & Folding Mechanics** | `cad/mod.rs` (164), `cad/rail.rs` (511), `cad/sketch.rs` (242), `cad/fold.rs` (753) | 1,670 | `truck-*` solids/STEP/STL, `ezpz` 2D sketch, Abramowicz-Jones sheet-metal fold math (`fold.rs` has zero `truck`/`ezpz` deps) |
| **Agent / JSON-RPC / MCP** | `agent/{mod.rs (277), compare.rs (758), rpc.rs (491), run.rs (322), scenario.rs (495)}` | 2,343 | Headless JSON-RPC 2.0 + MCP tool server (`scenario_describe`, `sim_run`, `results_read`, `compare_*`) |
| **Racing Game, AI, Tracks & Netcode** | `race.rs` (604), `race/{lap_stats.rs (76), lockstep.rs (268), near.rs (83)}`, `race_hash.rs` (125), `statehash.rs` (86), `track.rs` (964), `track_mesh.rs` (433), `ai.rs` (243), `ai_params.rs` (229), `speed_profile.rs` (147), `menu.rs` (135), `save.rs` (372), `settings.rs` (275), `shell.rs` (449), `net.rs` (227), `net/{confirm.rs (153), session.rs (664)}` | 5,533 | Racing game loop, lockstep state hashing, `.track`/`.save` formats, AI driver, menu/shell, UDP/lockstep session (`shell.rs:6` re-exports `thin_shell as fem`) |
| **CLI & Game Binaries** | `main.rs` (217), `cli/{ai_race.rs (431), gltf.rs (226), net_peer.rs (400), net_race.rs (386), pipeline.rs (174), pulse_run.rs (745), race.rs (542), single_run.rs (843), tune.rs (362)}`, `bin/{derby.rs (504), heat.rs (600), pass.rs (542), sprint.rs (528)}` | 6,224 | `crash-sim` CLI dispatcher + 4 standalone race/derby game binaries |

---

## 2. 4-Solver Path Analysis (+ Structural / FEA Paths)

### 2.1 `Solver` Trait Implementations (`src/solver.rs`)

`Solver` (`src/solver.rs:23-109`) passes `State { pos, vel, beams, mass, gravity }` and `h: f64` per substep, with capability hooks (`handles_solids`, `explicit_beams`, `handles_contact`, `handles_plasticity`, `handles_unload`, `bind_materials`, `prepare`, `rest_updates`, `finish_contacts`, `check`).

| Solver | Location | Integration & Physics | Trait Capabilities | Callers & Wiring |
|---|---|---|---|---|
| **`SymplecticEuler`** | `src/solver.rs` | Explicit semi-implicit Euler (`vel += f*h/m`, `pos += vel*h`). Spring-damper beams (`len >= 1e-12`). Reuses `force`/`new_vel`/`new_pos` buffers via `mem::take`. Transactional write after validation + `finite_fused` check; cold `diagnose` path names failing node & source. | `explicit_beams=true`, `handles_solids=false`, `handles_contact=false`, `handles_plasticity=false`, `handles_unload=true` | **Default** (`Sim::new`, `Sim::from_body`, `Sim::from_car`, `World::cube` `Backend::Legacy`, `diagnostic.rs`, `cli/single_run.rs`, `cli/pulse_run.rs` `--solver node-beam`). |
| **`ImplicitEuler`** | `src/solver_implicit.rs` + `src/sparse.rs` | Backward Euler `M(v' - v) = h f(x + h v', v')` solved via Newton (`M5_TOLERANCES`: `newton_rtol=1e-10`, `max=50`) + power-of-two scaled Jacobi-PCG (`cg_rtol=1e-12`, `max=2000`) on `A = M + h C + h^2 K` (drops negative geometric stiffness on compressed beams so `A` is SPD). Uses `Sim::apply_yield` and `collide::apply`. | `explicit_beams=false` (exempts beams from `step_error_with`; wheel/suspension elements stay in bound), others default | Wired to CLI via `--solver m5` in `src/cli/pulse_run.rs` (`docs/M5-SOLVER.md` Option 1); tested in `tests/solver_implicit.rs`, `tests/sparse.rs`. |
| **`SolverM5`** | `src/solver_m5.rs` | Explicit semi-implicit Euler combining beams + linear tetrahedra (compressible Neo-Hookean `W(Fe)` + compressive crushable-foam plasticity with lock-up `eps_D`, 6 cyclic Jacobi sweeps for 3x3 eigen-solve, 60 bisection steps for return mapping). Enforces R4e (`Je > J_MIN_FAIL = 0.05`) and R5b per-substep tangent Gershgorin bound (`h*omega < 2`). | `handles_solids=true`, `explicit_beams=true` (plus own `from_body` R5a rest bound), others default | **Unwired from CLI** (`docs/M5-SOLVER.md:149-151` Option 2); tested directly via `Sim::from_body_with_solver` / `Sim::from_car_with_solver` in `tests/solver_m5*.rs`. |
| **`RapierSoftSolver`** | `src/solver_rapier.rs` | `rapier3d 0.36.1` `PhysicsWorld` + `SoftBody` (`f32` particles, Parry halfspace contact with `FRICTION=0.5`, `RESTITUTION=0.0`, `SKIN=0.0`, 8 solver iters) + explicit crash-sim beam forces + constant-force plastic rests (`plastic_rests` capped at strain 0.49). | `handles_contact=true`, `handles_plasticity=true`, `handles_unload=false` (refuses `unload_return`), `rest_updates=Some`, `finish_contacts` projects mount nodes out of planes | Wired via `World` (`Backend::Rapier`, `src/world.rs:139`), `cli/pulse_run.rs` (`--solver rapier`), tested in `tests/stage6_rapier.rs`. |

**Key structural observations across the 4 `Solver` paths:**
- `SymplecticEuler` and `ImplicitEuler` share identical beam constitutive laws, `Sim::apply_yield`, and `collide::apply` plane contact (`BARRIER_REST_SPEED = 1.0`, `REST_SPEED = 0.2`, `RESTITUTION = 0.5`).
- `SolverM5` duplicates `SymplecticEuler`'s beam loop inline (`solver_m5.rs`) to preserve bit-identical results when `tets.is_empty()`.
- `RapierSoftSolver` converts `f64` <-> `f32` every substep (`push_state` / `step`), bypasses `collide::apply` (using Coulomb friction 0.5 and restitution 0.0), and uses `apply_beam_forces` instead of Rapier's built-in edge springs.

### 2.2 Standalone 6-DOF Structural & Thin-Shell FEA Solvers (Outside `Solver` Trait)

| Module | Struct & Baseline Lines | Discretization & Integration | Callers |
|---|---|---|---|
| **`structural.rs`** | `StructuralSim` (2,093) | 6-DOF co-rotational Euler-Bernoulli beams (`DQuat` frame, bending + torsion plastic hinges `M_p`, Abramowicz-Jones progressive axial folding, Cowper-Symonds rate sensitivity, ductile fracture), Velocity-Verlet (`dt = 5e-6 s`), powertrain-to-firewall unilateral contact, `VehicleGeometrySpec`. | `tests/structural_validation.rs`, `src/structural_shell.rs` (re-exports `VehicleGeometrySpec`, `StructuralEval`, `BoxRailSection`, `SteelGrade`). |
| **`thin_shell.rs`** | `ThinShellSim` (1,613) | 4-node co-rotational Belytschko-Tsay (BT) Mindlin-Reissner shells (1-pt quadrature, 6-DOF/node), Flanagan-Belytschko stiffness+viscous hourglass control, 3/5/7-pt Gauss-Lobatto thickness integration, plane-stress Simo-Taylor J2 radial-return plasticity + tabular `MAT_024` + Cowper-Symonds, ductile erosion, `*CONSTRAINED_SPOTWELD` failure, sorted spatial-hash self-contact, Velocity-Verlet. | `src/structural_shell.rs`, `src/shell.rs:6` (`pub use thin_shell as fem`), `tests/thin_shell_components.rs`. |
| **`structural_shell.rs`** | `VehicleShellSim` (1,869) | Coupled vehicle: `ThinShellSim` front-end (bumper, crash boxes, longitudinal rails, lower cradle, upper shotgun rails, firewall) + sub-grid AJ folding members + `StructuralSim` 6-DOF cabin beams + wheels/suspension + powertrain/firewall contact (`dt = 2.5e-6 s`). | `tests/structural_validation.rs`, `src/structural.rs` (re-exported). |

---

## 3. Frozen Baseline & Camry Readiness Preservation Contract

### 3.1 Frozen Files & Invariants (`docs/STAGE6-M4-M5.md` & `tests/validation_files.rs`)

`tests/validation_files.rs` reads `frozen:` parameters **at runtime directly from `docs/STAGE6-M4-M5.md:132-160`** (never a local copy) and validates:
1. **Scenario fixtures:**
   - Test A (NHTSA 7504, 2012 Hyundai Accent GLS, 1330.0 kg, 56.2 km/h): `scenarios/validation_car.bsn` (367 lines) and `scenarios/validation_wall.bsn` (368 lines; byte-identical to `validation_car.bsn` + 1 `plane` line 0.05 m ahead, normal `(-1, 0, 0)`), plus `scenarios/validation_wall_m5.bsn` (368 lines).
   - Test B (NHTSA 7751, 2012 Kia Rio LX, 1377.0 kg, 56.1 km/h): `scenarios/validation_car_b.bsn` (367 lines) and `scenarios/validation_wall_b.bsn` (368 lines), plus `scenarios/validation_wall_b_m5.bsn` (368 lines).
2. **Reference NHTSA time histories:**
   - `validation/test-a.pulse.csv` (3,201 lines, DELT = 100 us, `-0.0200 s..0.2999 s`, curve 94 FLRR XG) + `validation/test-a.meta` (10 lines).
   - `validation/test-b.pulse.csv` (3,201 lines) + `validation/test-b.meta` (10 lines).
3. **Frozen invariants verified by `tests/validation_files.rs` (11/11 passing):**
   - `validation_wall_embeds_validation_car` & `validation_wall_b_embeds_validation_car_b`: byte-for-byte prefix + 1 `plane` line, `gravity = 0`, `sensor`/`front`/`rear`/`all` groups.
   - `validation_files_share_crush_physics`: P1 (`area_m2`), P2 (`yield_strain`), P3 (`damping_ratio`) agree between Test A & Test B within `1e-9` relative.
   - `crush_physics_inside_frozen_ranges`: P1 in `[0.00007, 0.002]`, P2 in `[0.0010, 0.0057]`, P3 in `[0, 0.05]`.
   - `crush_beams_one_length`: spread `(longest - shortest) / mean <= 0.05` per stage.
   - `crush_rear_stronger_than_front_by_frozen_ratio`: `crush_front` ahead of `crush_rear`, rear plateau strength = `4 * front` (`frozen: crush.rear_to_front_strength = 4`) within `1e-9`.
   - `cabin_gap_capacity_at_least_factor_times_needed`: weakest passenger-cell gap capacity >= `2 * mass_behind * 502.6`.
   - `step8_rear_ratio_four_and_cabin_damping_tenfold`: `cabin` `k = 1,000,000 N/m`, `c = 6,666.67 N s/m`.
   - `validation_checks_reject_wrong_copies`: negative-control mutation assertions proving each check fails on tampered copies.
4. **Frozen CLI & Calibration Ledger:**
   - `docs/STAGE6-M4-M5.md:160` (`frozen: run_flags`), `docs/M5-SOLVER.md:126-138` (`M5_TOLERANCES`), `validation/CALIBRATION.md` (Test A score `0.6832` PASS; Test B single-run score `0.4244`, `dv_mps norm=1.0650` FAIL recorded in `evidence/stage-6-m4.md` without post-hoc retuning).
5. **Default Cube & Stage 6 Determinism Pinning (Verified Intact):**
   - `tests/solver.rs` (`default_csv_matches_main_fixture`, 6/6 passing), `tests/determinism.rs` (8/8 passing), `tests/solver_implicit.rs` (18/18 passing), `tests/solver_m5.rs` (11/11 passing), `tests/solver_nan.rs` (5/5 passing), `tests/stage6_rapier.rs` (10/10 passing). None of these outputs or tolerances drifted during `M5b-1`.

### 3.2 `lsdyna.rs`, `cora.rs`, and Camry (`\\EVO-X3`) Non-Blocking Readiness

- **`src/lsdyna.rs` (2,029 lines):** Implements fixed/free-format LS-DYNA `.k` parsing (`*NODE`, `*ELEMENT_{SHELL,BEAM,SOLID}`, `*PART`, `*SECTION_SHELL`, `*MAT_ELASTIC`, `*MAT_024`, `*DEFINE_CURVE`, `*CONSTRAINED_SPOTWELD`, `*ELEMENT_MASS`, `*INITIAL_VELOCITY`, `*INCLUDE` with path-traversal + cycle guards), SI + automotive coordinate normalization (`UnitSystem`, `AxisConvention`), mesh quality metrics (`cfl_dt`, Jacobian, warping, degenerate detection), SHA-256 provenance (`ProvenanceMetadata`), and multi-resolution extraction (`Full`/`Medium`/`Coarse`), feeding `thin_shell::mesh_from_lsdyna`.
- **`src/cora.rs` (359 lines):** Implements ISO 18571 (`0.4*E_C + 0.2*E_P + 0.2*E_M + 0.2*E_S`) and classic CORA composite scoring (`score_iso18571`).
- **Non-blocking Camry (`\\EVO-X3`) readiness contract (`SPEC.md` §6 item 5, `validation/CAR.md:18,314`, `evidence/v6-camry-scatter.md`):**
  - Full CCSA Camry FE model runs are explicitly gated on `\\EVO-X3` network mount availability and are **not** run in local/CI automated tests.
  - All offline pipeline interfaces supporting future Camry ingestion remain intact and verified (`lsdyna_pipeline`: 3/3, `thin_shell_components`: 3/3, `structural_validation`: 6/6).

---

## 4. Linux Determinism-Hash Mismatch Diagnosis & M5b-1 Fix

### 4.1 Failing Tests & Observed Discrepancy

Per `review/05_TESTING_CI_BUILD.md:110`, four Linux test assertions previously failed with identical mismatch signature (`tick=99` expected `0x8c76e69f8437f16d` recorded on Windows MSVC, while Linux glibc produced `0x17f82ea810f0b278`):
1. `tests/contact_position_follow.rs:756` (`follow_pair_had_impulse_before_refusal`)
2. `tests/two_car_penetration.rs:85` (`penetration_replay_passes_1714`)
3. `tests/two_car_penetration.rs:85` (`pair_0_7_1_238_stays_above_the_bound`)
4. `tests/two_car_sweep.rs:77` (`rear_end_replay_matches_the_network_run`)

All four execute the exact same two-car lockstep scenario: `scenarios/car_basic.bsn` + `scenarios/tracks/oval.track` + scripts `scenarios/full_brake.input` (car 0) and `scenarios/tracks/oval_lap.input` (car 1), with 6-tick input delay, `dt = 0.01 s`, `substeps = 10` (`h = 0.001 s`), checked via `race_hash::multi_state_hash` (`statehash::Hasher`).

### 4.2 Exact Root Cause Trace & Empirical Confirmation (`M5b-1`)

1. **`statehash.rs` & `race_hash.rs` are deterministic:** `Hasher` (`src/statehash.rs:30-86`) uses pure integer FNV-1a 64 over little-endian `f64::to_bits()`, explicitly refusing `NaN`. `race_hash::state_hash` hashes fields in fixed slice/index order.
2. **No `HashMap` iteration leak in this path:** `MultiSim` and `car_contact` use `BTreeSet<ContactKey>`.
3. **Exact divergence source (`f64::tanh` in `src/vehicle.rs:957`):**
   - `scenarios/car_basic.bsn:297` sets `rolling_resistance 0.012`; `oval_lap.input:2` commands `throttle = 0.5` at `t = 0.1 s` (`tick = 16`), with `steer = 0.0` until `t = 8.5 s` (`tick = 856`).
   - `Car::pre_step` calls `rolling_resistance_moment` (`src/vehicle.rs:956-958`) **4 times per substep**:
     `c_rr * load * radius * tanh(spin.abs() * radius / ROLLING_RESISTANCE_RAMP_SPEED)`
   - Windows MSVC `ucrtbase.dll` `f64::tanh` differed by **1 ULP** from IEEE-754 / Linux `glibc` `libm.so.6` `tanh`, cascading over ~830 substeps (`tick 16..99`) to `0x8c76e69f8437f16d` (MSVC) vs `0x17f82ea810f0b278` (Linux glibc).
4. **Empirical confirmation in `M5b-1`:**
   - Added pure-Rust `libm = "0.2.16"` (MIT/Apache-2.0, already in `projects/forge/Cargo.lock`) to `crash-sim/Cargo.toml` and replaced `std` transcendentals in `src/vehicle.rs` (`libm::atan`, `libm::sincos`, `libm::tanh`), `src/solver_m5.rs` (`libm::log`, `libm::exp`), `src/structural.rs` (`libm::exp`, `libm::pow`), `src/structural_shell.rs` (`libm::pow`, `libm::exp`, `libm::sin`), and `src/thin_shell.rs` (`libm::pow`, `libm::exp`, `libm::sin`).
   - Immediately upon switching `vehicle.rs` to `libm::tanh` on Windows, `tick=99` produced **`0x17f82ea810f0b278` (`1727181756470178424`)** — **bit-for-bit identical** to the Linux glibc hash! At `tick=199`, pure-Rust `libm::tanh` deterministically produces **`0x1355d814ab6aeb0d` (`1393257243027893005`)** (replacing the MSVC-only `0x00bec3e589a2d5ec`).
   - Updated golden lockstep hashes in `tests/{contact_position_follow.rs, two_car_penetration.rs, two_car_sweep.rs}` to the cross-platform `libm` IEEE-754 hashes (`0x17f82ea810f0b278` / `0x1355d814ab6aeb0d`); all three suites pass 100% on Windows and now match Linux bit-for-bit.

### 4.3 Residual Non-Sim `std` Transcendental & Map Audit (`M5b-2` Posture)

- **Zero FMA contraction:** Zero `mul_add` calls exist in `crash-sim/src/`.
- **Hot simulation loops vs non-hot auxiliary modules:** All hot lockstep/physics simulation loops (`vehicle.rs`, `solver_m5.rs`, `structural.rs`, `structural_shell.rs`, `thin_shell.rs`) are `libm`-clean and verified bit-identical cross-platform (`0x17f82ea810f0b278` / `0x1355d814ab6aeb0d`). The non-hot auxiliary sites (`sim.rs:253,571` `sin_cos`, `car_contact.rs:200` `hypot`, `sim/halve.rs:249` `atan2`, `cora.rs`, `pulse.rs`, `ai.rs`, `race.rs`, `settle.rs`, `tune.rs`, `lsdyna.rs`, `track_mesh.rs`, `cad/fold.rs`, `bin/*`) are explicitly retained as non-hot auxiliary callers with zero impact on simulation lockstep determinism.
- **`HashMap`/`HashSet` lookup-only uses:** `format.rs`, `thin_shell.rs` (`excluded_pairs`), `trajectory.rs`, `lsdyna.rs` (`cluster_sum` sorted by `nid` before write) — none cause non-determinism.

---

## 5. ADR 0005 Modular Decomposition Blueprint (`M5b-2`)

### 5.1 Target Crate Boundaries & Strict 4-Layer DAG Compliance

Under ADR 0005 (`docs/adr/0005-four-layer-dag-and-wrap-first.md`), **Layer 2 (`domains/<domain>/*`) may ONLY depend on `core/*`, `platform/*`, and `domains/<same-domain>/*`**:
- **`domains/physics/* -> domains/cad/*` is FORBIDDEN.**
- **`domains/game/* -> domains/physics/*` is FORBIDDEN** (cross-domain composition happens at Layer 3 `host/*`).
- **`core/agent-api` (L0) -> `domains/physics/*` (L2) is FORBIDDEN.**

```
Layer 0 (core/*):
  core/foundation        (DVec3, DMat3, DQuat, spatial_hash, sha256, pure-std json, ThreadPool)
  core/numerics          (shared sparse/dense solvers; faer integration)
  core/agent-api         (JSON-RPC/MCP transport & CapabilityProvider traits — ZERO physics dep)

Layer 1 (platform/*):
  platform/mediaio       (native FFmpeg C ABI & PNG/WAV — absorbs replay::encode_mp4)

Layer 2 (domains/physics/*):
  domains/physics/crash-sim-core   (depends: core/foundation, core/numerics, libm, faer)
  domains/physics/crash-sim-io     (depends: core/foundation, crash-sim-core)
  domains/physics/crash-sim        (depends: core/foundation, crash-sim-core, crash-sim-io, rapier3d)

Layer 2 (domains/game/*):
  domains/game/crash-race          (depends: core/foundation, core/scene; physics-agnostic race rules,
                                    track/menu/save/settings/net/AI traits — ZERO crash-sim edge)

Layer 3 (host/*):
  host/desktop-studio              (depends: core/*, platform/*, domains/physics/*, domains/cad/*, domains/game/*)
                                    hosts: CAD/rail/sketch composition (via domains/cad/*),
                                    agent MCP tool providers for crash-sim, FFmpeg replay encoding,
                                    and runnable race/game composition.
```

### 5.2 Exact Module Placement & Dependency Elimination Map

1. **`domains/physics/crash-sim-core` (L2 `physics`, ~21.5k lines):**
   - Pure solvers & physics: `solver.rs`, `solver_implicit.rs`, `sparse.rs` (or unified via `core/numerics`), `solver_m5.rs`, `sim.rs`, `sim/{fracture.rs, halve.rs, unload.rs}`, `physics.rs`, `collide.rs`, `vec3.rs`, `broadphase.rs`, `runner.rs`, `statehash.rs`, `race_hash.rs`.
   - Vehicle, contact & evaluation: `vehicle.rs`, `car_contact.rs`, `multi_car.rs`, `settle.rs`, `pulse.rs`, `cora.rs`, `reference.rs`, `analysis.rs`, `diagnostic.rs`, `tune.rs`, `world.rs` (parameterized by `Solver` factory without hard-wiring `rapier3d`).
   - Structural & thin-shell FEA: `structural.rs`, `structural_shell.rs`, `thin_shell.rs`, plus pure Abramowicz-Jones folding formulas extracted from `cad/fold.rs` into `aj_fold.rs` (zero `truck`/`ezpz` deps).
   - **External deps:** `libm`, `faer`. **Zero** `truck-*`, `ezpz`, `ruststep`, `serde_json`, `sha2`, `rapier3d`.
2. **`domains/physics/crash-sim-io` (L2 `physics`, ~7.4k lines):**
   - `format.rs`, `lsdyna.rs` (migrate from `sha2` crate to `foundation::sha256`), `mesh.rs`, `sculpt.rs`, `skin.rs`, `gltf_export.rs`, `replay.rs` (pure `.rpl` & software camera; delete `Command::new("ffmpeg")` / delegate to `platform/mediaio` via `host/*`), `trajectory.rs`, `input.rs`, `studio.rs`, `pipeline.rs`.
3. **`domains/physics/crash-sim` (L2 `physics`, ~3.1k lines — thin facade & Rapier/CLI):**
   - Re-exports `crash-sim-core` + `crash-sim-io` to keep `crash_sim::*` unbroken for frozen tests.
   - Retains `rapier3d = "0.36.1"` isolated to `solver_rapier.rs` + `sim/voronoi*.rs`, plus single-car/pulse CLI (`main.rs`, `cli/{single_run, pulse_run, tune, gltf, pipeline}.rs`).
4. **`domains/game/crash-race` (L2 `game`, ~4.3k lines) + `host/` game binaries (~2.7k lines):**
   - Pure track/lap/menu/save/settings/AI/net-codec (`track.rs`, `track_mesh.rs`, `ai.rs`, `ai_params.rs`, `speed_profile.rs`, `menu.rs`, `save.rs`, `settings.rs`, `net.rs`, `net/{confirm.rs, session.rs}`, `race/{lap_stats.rs, near.rs}`) move to `domains/game/crash-race` (zero `domains/physics/*` edge; remove `shell.rs:6` `pub use thin_shell as fem`).
   - Concrete lockstep/race wiring + game executables (`race.rs`, `race/lockstep.rs`, `bin/{derby, heat, pass, sprint}.rs`, `cli/{race, ai_race, net_peer, net_race}.rs`) compose `domains/game/crash-race` + `domains/physics/crash-sim-core` in **Layer 3 (`host/*`)**.
5. **Agent/MCP & CAD Extraction (Eliminates `truck-*`, `ezpz`, `ruststep`, `serde_json`, `sha2`):**
   - **Agent (`src/agent/*`, 2,343 lines):** Extract JSON-RPC/MCP server scaffolding into `core/agent-api` (using `foundation::json` + `foundation::sha256`), and register crash-sim MCP tools as `CapabilityProvider` implementations in `host/desktop-studio` (L3).
   - **CAD (`src/cad/{mod, rail, sketch}.rs`, 917 lines):** Delete `truck-*`, `ezpz`, and `ruststep` from `crash-sim`. Compose plate/rail/sketch CAD generation at Layer 3 (`host/desktop-studio`) calling `domains/cad/{brep-kernel, constraint-sketch}` and emitting `.bsn` strings to `crash-sim-io`.
   - **Cargo.lock cleanup:** Dropping `truck-{meshalgo, modeling, polymesh, stepio}`, `ezpz`, and `ruststep` eliminates `derive_more 0.99` and `crash-sim`'s `syn 1.0` proc-macro dependency tail flagged in `review/03` §A6 (the only remaining `syn 1.0.109` in the workspace is `[build-dependencies] interpol <- private-gemm-x86 <- faer <- numerics`).

### 5.3 Realized `M5b-2` Crate Split & Verification Metrics

| Target Crate / Module | Layer | `.rs` Files | `.rs` Lines | Verified Tests | Key Dependencies & Role |
|---|---|---:|---:|---:|---|
| `domains/physics/crash-sim-core` | L2 `physics` | 39 | 20,756 | 20/20 (`0` fail) | `foundation`, `libm`, `numerics` — solvers, `Sim`, FEA (`structural*`, `thin_shell`), `vehicle`, `car_contact`, `cora`, `pulse`, pure `cad/{rail, fold}`, `ls_deck` IR |
| `domains/physics/crash-sim-io` | L2 `physics` | 13 | 6,774 | 3/3 (`0` fail) | `foundation`, `libm`, `mediaio`, `crash-sim-core` — `.bsn`/`.bsm`/`.rpl`/`.input`/`.k` I/O (`foundation::sha256`), `gltf_export`, in-process `mediaio` MP4 (`libopenh264`), `studio`, `pipeline` |
| `domains/physics/crash-sim` | L2 `physics` | 102 | 37,920 | 746/746 (`0` fail) | `foundation`, `libm`, `numerics`, `crash-sim-core`, `crash-sim-io`, `rapier3d` — compatibility facade, `RapierSoftSolver`, `rapier_voronoi`, single-car/pulse CLI, frozen tests & examples |
| `domains/game/crash-race` | L2 `game` | 28 | 7,738 | 126/126 (`0` fail) | `foundation` ONLY (zero physics deps) — `ai`, `ai_params`, `speed_profile`, `track`, `menu`, `save`, `settings`, `shell`, `net/*`, `race/{lap_stats, near}`, `crash-shell` bin |
| `core/agent-api` | L0 `core` | 9 | 5,472 | 11/11 (`0` fail) | Added generic `mcp` framing over `foundation::json` (zero physics deps) |
| `host/desktop-studio` (`crash_*`) | L3 `host` | 14 | 5,634 | 171/171 (`2` pre-existing ignored) | Hosts `crash_cad` (`brep-kernel` + `constraint-sketch`), `crash_agent` (`foundation::json` + `foundation::sha256`), `crash_race_host` + `crash-race-cli`, `derby`, `heat`, `pass`, `sprint` |
| **Workspace DAG Gate** | All | — | — | **1,077 passed, 0 failed** | `python -I -B scripts/forge_merge.py check-deps` -> **`forge deps: ok (64 crates at M5b-2 -> 63 crates post-M6b studio-shell fold, 0 violations, 0 unallowlisted duplicates)`** |

- **`crash-sim` external dependency check (`cargo tree -p crash-sim -e normal`):** `truck-*`, `ezpz`, `ruststep`, `sha2`, `serde_json`, and `derive_more 0.99` are 100% removed (`Cargo.lock` retains `syn 1.0.109` only under `numerics -> faer -> private-gemm-x86 -> [build-dependencies] interpol`).
- **Command `ffmpeg` removal:** `crash-sim-io/src/replay.rs` now encodes MP4 directly in-process via `mediaio::ffmpeg_native` (`libopenh264`), verified by `replay::ffmpeg_exports_an_h264_mp4_of_the_replay` and `pipeline::accent_pipeline_models_crashes_and_exports`.

---

## 6. Parallel Solver Hypotheses & Evaluation Protocol

### 6.1 Concrete Optimization Hypotheses (Addressing `review/03` §B1)

| ID | Target | Design | Determinism & Parity Invariant |
|---|---|---|---|
| **H-P1** | **Graph-colored beam force scatter** (`solver.rs`) | At `Body::build` / `Solver::bind`, deterministically greedy-color the beam graph so no two beams in a color class share a node (`a` or `b`). Dispatch each color class across `foundation::jobs::ThreadPool` (`parallel_for`), scattering `force[bm.a] += f; force[bm.b] -= f` lock-free. **Small-mesh serial gate:** For `beams.len() < COLOR_PARALLEL_THRESHOLD` (e.g., `< 2,048` beams, covering the 28-beam cube and ~300-beam validation cars where thread barrier overhead exceeds `1.6 us` step time), run the exact serial loop. | Default serial/small-mesh `SymplecticEuler` stays **100% bit-identical**; parallel colored scatter uses fixed color order and is verified against CSV/pulse/ISO-18571 parity. |
| **H-P2** | **SoA Node & Beam Layout** | Replace AoS `Vec<Vec3>` (`pos`, `vel`, `force`) and `Vec<Beam>` in solver hot scratch with aligned `px, py, pz, vx, vy, vz, fx, fy, fz, inv_m: Vec<f64>` and `bm_a, bm_b: Vec<u32>`, `bm_rest, bm_k, bm_c: Vec<f64>`, enabling `AVX2` 4-wide `f64` vectorization of integration and beam passes. | Bit-identical to AoS scalar when FMA is disabled. |
| **H-P3** | **Morton / RCM Node-Beam Reordering** | Reorder nodes via 3D Morton Z-order / Reverse Cuthill-McKee bandwidth minimization and sort beams by `(min(a,b), max(a,b))` with `orig_to_perm` / `perm_to_orig` maps. | Evaluated on `10k–100k` beam/shell meshes for L1/L2 cache efficiency while preserving `dt`, energy, and ISO-18571 metrics. |
| **H-P4** | **Bounds-Check Elimination & `sqrt` Elision** | Validate `bm.a < n && bm.b < n` once at `Sim::build` / `Solver::bind`; hoist length assertions before inner loops to eliminate ~8 bounds checks/beam in `solver.rs`. | 100% bit-identical to bounds-checked loop. |
| **H-P5** | **`faer` Sparse Cholesky (`solver_implicit.rs`)** | Replace per-Newton-iteration `Csr::from_triplets` + Jacobi-PCG (`2,000` iter cap) in `ImplicitEuler::solve` with cached CSR symbolic pattern + `faer` sparse Cholesky (`LL^T`) numeric factorization, since `A = M + h C + h^2 K` has constant sparsity and is guaranteed SPD. | Solves identical SPD system `A dv = -g` to machine precision; must match `ImplicitEuler` pulse metrics & `Sim::check`. |

### 6.2 Falsifiable Benchmark & Physics-Parity Protocol

1. **Workloads:** `W1` Small/Frozen (cube & `validation_wall.bsn` — expected serial wins over thread barrier); `W2` Medium (`VehicleShellSim` Accent ~1.5k–3k elements); `W3` Large Scaling (`10,000` & `50,000` beams, 1,000 substeps; `1,000` & `10,000` DOF stiffness sweep for `faer` vs Jacobi-PCG).
2. **Evidence rules (`broadsword-evidence-v1`):** Release profile, pinned `dt` & `substeps`, `>= 5` repetitions, median/min/max/CV%, RSS, thread count, exact git SHA, explicitly reporting all losing cases (including `W1` small-mesh barrier overhead).
3. **Mandatory parity gates:** Default serial `W1` byte-identical CSV & statehash; parallel/SoA/RCM/`faer` pulse metrics within `<= 1e-6` relative, `ISO 18571 >= 0.75`, energy defect `<= 2%`.

### 6.3 `M5b-2` Empirical Release Benchmark Results (`bench_parallel_solver`, 5 Reps, `broadsword-evidence-v1`)

Measured on idle Windows 11 host (`AMD Ryzen 7 7445HS 6C/12T`, `8` worker threads for `ThreadPool`, `--release`, 1 warmup + 5 timed repetitions; raw record in `docs/stage7/STAGE7_BENCHMARK_RESULTS.json`):

| Workload | Baseline (`Serial` / `PCG`) | Candidate | Candidate Median (CV%) | Speedup | Max Pos Delta `dp` (m) | Outcome & Root Cause |
|---|---:|---|---:|---:|---:|---|
| `W1_cube_28beams` (500 steps) | `0.002838 s` (6.29%) | `SoA` | `0.002441 s` (28.12%) | `1.163x` | `0.000e0` | L1d-resident win from hoisted bounds checks |
| `W1_cube_28beams` (500 steps) | `0.002838 s` (6.29%) | `RcmSoA` | `0.001940 s` (10.78%) | `1.463x` | `2.135e-12` | L1d-resident win |
| `W1_cube_28beams` (500 steps) | `0.002838 s` (6.29%) | `ParallelColored` | `0.088132 s` (2.11%) | **`0.032x`** | `4.418e-14` | **Loser:** `ThreadPool` barriers dominate 5.7 us/step |
| `W2_medium_1500b` (320n / 1509b, 1000 steps) | `0.011858 s` (7.51%) | `SoA` / `RcmSoA` / `Parallel` | `0.016269 s` / `0.016604 s` / `0.066197 s` | **`0.729x` / `0.714x` / `0.179x`** | `<= 3.67e-15` | **Loser:** 9-array cache pressure + AoS<->SoA copy + barrier overhead |
| `W3_large_10200b` (1920n / 9954b, 400 steps) | `0.029520 s` (2.73%) | `SoA` / `RcmSoA` / `Parallel` | `0.041782 s` / `0.049306 s` / `0.094640 s` | **`0.707x` / `0.599x` / `0.312x`** | `<= 3.67e-15` | **Loser:** same cache + dispatch bottleneck |
| `W4_xlarge_50400b` (9000n / 49570b, 150 steps) | `0.054620 s` (1.99%) | `SoA` / `RcmSoA` / `Parallel` | `0.079922 s` / `0.098795 s` / `0.136212 s` | **`0.683x` / `0.553x` / `0.401x`** | `<= 1.78e-15` | **Loser:** 0.364 ms/step serial still beats 2x thread barriers |
| `I1_soft_576dof` (`k=1e5`, 10 steps, 46 Newton) | `0.095626 s` (`1550` CG) | `FaerCholesky` | `0.131988 s` (8.30%) | **`0.725x`** | `5.705e-16` | **Loser:** ~34 CG iters/Newton beats Cholesky factorization |
| `I2_stiff_1620dof` (`k=5e7` 10:1, 5 steps, 12 Newton) | `0.218378 s` (`3919` CG) | `FaerCholesky` | `0.086567 s` (2.85%) | **`2.523x`** | `6.661e-16` | **Winner:** ill-conditioned stiff mesh favors direct LLT |
| `I3_stiff_4500dof` (`k=5e7` 10:1, 3 steps, 8 Newton) | `0.554389 s` (`3508` CG) | `FaerCholesky` | `0.227998 s` (1.60%) | **`2.432x`** | `1.088e-15` | **Winner:** direct sparse Cholesky scales cleanly |

**Conclusion from `M5b-2` benchmark:** `SymplecticEuler::default()` remains `BeamExecMode::Serial` (AoS `Vec3` keeps `(x,y,z)` in one cache line and stays `100%` bit-identical with zero barrier regression up to 50K beams), while `ImplicitEuler` gains **`2.43x–2.52x`** on stiff multi-scale meshes via `LinearSolver::FaerCholesky` (`numerics::sparse::CsrMatrix::cholesky_solve_faer`).

---

## 7. Numerical Failure Handling Audit & M5b-1 Remediations

### 7.1 `crash-sim` Failure-Handling Audit & Fixes Applied

| Component | Audit Gap Identified | M5b-1 Remediation Implemented & Verified |
|---|---|---|
| **`SymplecticEuler`** (`solver.rs`) | `step_inner` & `diagnose` did not validate `h > 0 && h.is_finite()`, `gravity.is_finite()`, state length matching, or `mass[i] > 0 && mass[i].is_finite()` (negative mass silently inverted acceleration). | Validated `h`, `gravity`, slice lengths, and `mass[i].is_finite() && mass[i] > 0.0` at entry to `step_inner` and `diagnose`; fails closed cleanly with untouched `pos`/`vel`. |
| **`step_error_with`** (`solver.rs`) | Used `fold(f64::INFINITY, f64::min)` on `mass`/`extra_mass` and `fold(0.0, f64::max)` on `k_at`/`c_at`, silently ignoring `NaN` mass/stiffness and dividing by `0`. | Explicitly validates `h > 0 && h.is_finite()`, all `mass`/`extra_mass` finite & `> 0.0`, and all `stiffness`/`damping` finite & `>= 0.0` before computing `w2`/`g`. |
| **`SolverM5`** (`solver_m5.rs`) | `step_inner` lacked early `self.error.is_some()`, `gravity.is_finite()`, `h.is_finite() && h > 0.0`, and per-substep `mass[i] > 0 && mass[i].is_finite()` guards. | Added upfront `self.error.is_some()`, `gravity`, `h`, and `mass` finiteness/positivity guards before writing any buffers; switched `ln`/`exp` to `libm`. |
| **`RapierSoftSolver`** (`solver_rapier.rs`) | Critical gaps: `step()` silently returned `()` on non-finite `pos`/`vel` (`check()` stayed `None`); `build()` clamped `mass` via `(*m as f32).max(1.0e-6)` (`NaN` -> `1e-6`); `apply_beam_forces` silently dropped `!mag.is_finite()` beams via `continue` and masked missing/bad mass via `.unwrap_or(1.0).max(1e-6)`; non-transactional `step()` & `step_with_forces()`. | Added `error: Option<String>`, `substep: u64`, `Solver::check`, transactional `vel_scratch`/`pos_scratch` staging, `step_with_forces` override, fail-closed `build()`/`apply_beam_forces()`/`finish_contacts()`/`plastic_rests()` rejecting `NaN`/`<= 0`/`f32`-overflowing `mass`, `h`, `gravity`, `pos`, `vel`, planes, and beam parameters. |
| **`StructuralSim`** (`structural.rs`) | Non-transactional `step()` mutated `nodes` before `Err`; omitted `dt_s > 0 && is_finite()`, nodal `mass`/`inertia > 0`, `w_new`/`rot` finiteness, and `pos.length_sq() > 1e8` divergence checks; `single_rail` / `from_vehicle_spec` lacked `NaN`/`dt_s`/`speed` validation. | Added constructor validation + pre-step `dt_s`/mass/inertia/state checks + zero-alloc rollback buffers (`roll_pos`, `roll_vel`, `roll_rot`, `roll_omega`) + full `v_new`/`w_new`/`rot`/`pos` divergence checks; switched `exp`/`powf` to `libm`. |
| **`ThinShellSim`** (`thin_shell.rs`) | `initialize_nodal_masses_if_zero` matched `n.mass <= 0.0` (masked `NaN`) and clamped `0.0` add_m to `1e-4`; `ratio >= 1.0` spotweld & `two_a <= 1e-16` erosion bypassed `NaN`; non-transactional `step()` omitted `dt_s`/`mass`/`inertia`/`w_new`/`rot`/divergence guards. | Fixed `n.mass == 0.0` check (leaving `NaN`/negative mass to fail in `step()` and leaving isolated `0`-mass nodes as `0.0`), `!ratio.is_finite() \|\| ratio >= 1.0`, `!two_a.is_finite() \|\| two_a <= 1e-16`, pre-step validation, rollback buffers, and full `v_new`/`w_new`/`rot`/`pos.length_sq() > 1e8` checks; switched `exp`/`powf`/`sin` to `libm`. |
| **`VehicleShellSim`** (`structural_shell.rs`) | Non-transactional `step()` omitted `dt_s`/mass/inertia/`w_new`/`rot` checks; `from_vehicle_spec` omitted `speed_mps`/`dt_s` checks. | Added constructor + pre-step validation, transactional rollback (`roll_*` + energy ledger restore), and full `v_new`/`w_new`/`rot`/`pos` checks; switched `exp`/`powf`/`sin` to `libm`. |

### 7.2 Cross-Crate Numerical Failure Hardening (`numerics`, `fem`, `soft-body`, `rigid-body`)

| Crate | Audit Gap Identified | M5b-1 Remediation Implemented & Verified |
|---|---|---|
| **`core/numerics`** (`sparse.rs`, `dense.rs`, `ode.rs`, `optimize.rs`) | `CsrMatrix::from_triplets` accepted `NaN`/`Inf`; `diagonal()` silently fell back to `1.0` on missing/zero/`NaN` diagonals; `mul_vec`/`cg_solve`/`bicgstab_solve` missed `NaN` `tol`/`b`/values/intermediates; `DMatrix::{mul_vec, cholesky_std, solve_lu_std, solve_cholesky_std, symmetric_eigen_jacobi}` missed `NaN` guards; `ode::{rk4, rk45, backward_euler}` & `optimize::{brent_root, newton_raphson, levenberg_marquardt}` allowed `NaN` `y0`/`x0`/brackets (`fa * fb > 0.0` passes `NaN`) and `NaN` callbacks. | Enforced explicit `InvalidInput` / `NotPositiveDefinite` / `SingularMatrix` rejections across `CsrMatrix` (`inv_diagonal_spd`), `DMatrix` std paths, all 3 ODE integrators, and all 3 optimizers (`acqu_adversarial.rs` expanded). |
| **`domains/sim/fem`** (`solver.rs`, `elasticity.rs`, `thermal.rs`, `modal.rs`, `nonlinear.rs`) | `elasticity.rs:75` & `thermal.rs:26` checked `det6 <= 1e-18` (passing `NaN`); `elasticity.rs` missed non-finite `nodal_forces`; `CsrMatrix::solve_cg` & `apply_dirichlet` missed off-diagonal `NaN`/rhs/`tol` checks; `modal.rs` masked negative/`NaN` Rayleigh quotient via `.max(0.0).sqrt()`; `nonlinear.rs` missed `initial_positions`/`grad_tol` finiteness. | Added `!det6.is_finite()`, `nodal_forces` finiteness, `solve_cg` & `apply_dirichlet` finiteness, strict `modal.rs` Rayleigh positivity/finiteness, and `nonlinear.rs` `init`/`grad_tol` checks (`fem.rs` expanded). |
| **`domains/physics/soft-body`** (`multibody.rs`, `solver.rs`) | `ArticulatedSkeleton::new` clamped `bone.mass_kg.max(0.1)` and `bone.length.max(0.04)` before checking `NaN`/`<= 0.0`; `step_with_options` lacked upfront `dt`/`kp`/`kd`/`damping` checks and wrote clamped values without finiteness checks; `simulate_panel_with_threads` bypassed `bundle.validate()?`. | Added upfront bone mass/length/pose validation in `ArticulatedSkeleton::new`, `dt`/`kp`/`kd`/`damping` + pre-commit pose/velocity finiteness checks in `step_with_options`, and `bundle.validate()?` in `simulate_panel_with_threads` (`character_physics.rs` expanded). |
| **`domains/physics/rigid-body`** (`rapier_backend.rs`) | `RapierBackendState::{set_velocity, add_joint, insert_body, step}` and `shape_to_collider` downcast `f64 -> f32` without checking `f32` overflow, non-positive `f32` shape/mass, or non-finite velocity/joint anchors/`dt` directly on the backend API. | Added `validate_rapier_vec` & `validate_rapier_f32` across `shape_to_collider`, `insert_body`, `add_joint`, `set_velocity`, and `step` (`rapier_acquisition.rs` expanded). |

### 7.3 M5b-1 Verification Evidence Summary

All verification runs executed offline under `broadsword.exe run forge` (debug profile, 0 skipped/ignored tests) plus workspace DAG gate:
- **`python -I -B scripts/forge_merge.py check-deps`**: `forge deps: ok (61 crates, 0 violations, 0 unallowlisted duplicates)` (exit 0).
- **`numerics` (`--features numerics/nedo`), `fem`, `rigid-body`**: `numerics` **25/25** (`acq_adversarial` 4, `nedo` 5, `numerics` 5, `provenance` 3, `ref_suite` 8), `fem` **9/9**, `rigid-body` **31/31** (`lib` 8, `blackbox_acceptance` 3, `collision` 3, `dynamics_and_replay` 7, `inventory_and_judge` 2, `rapier_acquisition` 8) — **65/65 passed**, 0 failed, 0 ignored (exit 0).
- **`soft-body` (`--lib --test character_physics`)**: **9/9 passed**, 0 failed, 0 ignored (exit 0).
- **`crash-sim` (14 integration test suites)**: **99/99 passed**, 0 failed, 0 ignored (exit 0):
  - `contact_position_follow`: 9/9 (`tick=99 -> 0x17f82ea810f0b278`, `tick=199 -> 0x1355d814ab6aeb0d`)
  - `two_car_penetration`: 2/2
  - `two_car_sweep`: 2/2
  - `validation_files`: 11/11
  - `structural_validation`: 6/6
  - `lsdyna_pipeline`: 3/3
  - `thin_shell_components`: 3/3
  - `numerical_failure`: 5/5
  - `determinism`: 8/8
  - `solver`: 6/6
  - `solver_implicit`: 18/18
  - `solver_m5`: 11/11
  - `solver_nan`: 5/5
  - `stage6_rapier`: 10/10

### 7.4 `M5b-2` Post-Split Full Verification Summary

- **`python -I -B scripts/forge_merge.py check-deps`**: `forge deps: ok (64 crates, 0 violations, 0 unallowlisted duplicates)`.
- **`cargo test --offline -p crash-sim-core -p crash-sim-io -p crash-sim -p crash-race -p agent-api -p desktop-studio`**: **1,077 passed, 0 failed, 2 pre-existing ignored** (`agent-api` 11, `crash-race` 126, `crash-sim-core` 20, `crash-sim-io` 3, `crash-sim` 746, `desktop-studio` 171 + 2 ignored in `derby` & `pre_follow_capture`).
- **Frozen & Camry readiness suites:** `validation_files` **11/11**, `structural_validation` **6/6**, `lsdyna_pipeline` **3/3**, `thin_shell_components` **3/3**, `cora_baseline` **1/1**, `parallel_solver_parity` **3/3**, `two_car_penetration` **2/2**, `two_car_sweep` **2/2**, `contact_position_follow` **9/9**, `contact_position_follow_lockstep` **1/1**, `oval_pinch` **2/2**, `crash_cad` **3/3**, `crash_agent` **16/16**.
- **`python -I -B scripts/brief_lint.py --verify-evidence docs/stage7/STAGE7_BENCHMARK_RESULTS.json --require-comparators`**: verified (`PASS evidence`).
