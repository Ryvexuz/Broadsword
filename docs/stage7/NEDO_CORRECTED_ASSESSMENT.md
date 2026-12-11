# NeDO Corrected Scientific Assessment (Stage 7 Wave 7C / M3)

**Date:** 2026-12-11  
**Measured Revisions:** Root `Broadsword@f6c928ed99bad69d764514a407949c3a76b8bbcb`, `projects/forge@c3697827dc697031d3854fff28d85c508e56b160`, `C:\Users\setup\Desktop\LL@93aa30c3ca1bd18bc70b66520897517d745bcaa8` (strictly read-only quarantined)  
**Independent Audit Reviewed:** `C:\Users\setup\Desktop\LL\GREG_REVIEW\nedo_assessment\NEDO_ASSESSMENT.greg-review.md` (`SHA-256: ba4b781b081c91ca47f9f86413f8034f64c6e77bf2c08a81209af5be40af7189`)  
**Raw Measurements:** `docs/stage7/STAGE7_BENCHMARK_RESULTS.json` (`broadsword-evidence-v1`)  
**Claim Registry:** `docs/stage7/SCIENTIFIC_CLAIM_REGISTRY.json`

---

## 1. Executive Verdict

**NeDO is a narrow-domain, hardware-fit learned proposer — NOT a general-purpose optimizer, NOT a replacement for classical sparse/nonlinear solvers on CPU, and permanently excluded from `crash-sim`.**

Independent reproduction of Greg's E0/E1 audit workloads (`NEDO_ASSESSMENT.greg-review.md`) alongside matched-work, matched-precision strong classical comparators (**L-BFGS `m=10`**, **strong Polak-Ribiere+ NCG**, **Jacobi-PCG**, **IC(0)-PCG**, **Chebyshev-GS**, and **`faer` Sparse Cholesky `LL^T`**) confirms:

1. **Arithmetic Cost (`~102.5k` vs `~20–40` MACs/vertex/iter):** Each NeDO forward pass executes `102,531` multiply-adds per vertex per iteration (`9->96->96`, `96->96`, `96->384->96`, `96->96->3`, `96->96->3` + 3 LayerNorms), roughly **2,500x–5,000x** more arithmetic per iteration than a sparse triangle-mesh matrix-vector product (`~20–40` MACs/vertex).
2. **CPU Wall-Clock Loss:** Because of that `~10^3x` arithmetic gap, pure NeDO loses decisively in CPU wall-clock against L-BFGS (`m=10`), strong PR-NCG, Jacobi-PCG, IC(0)-PCG, Chebyshev-GS, and `faer` sparse Cholesky on SPD quadratics, irregular surface fairing, and linear FEM statics.
3. **Late Stagnation & Off-Domain Divergence:** Pure NeDO plateaus around `~1e-7` relative energy gap (while CG/PCG/IC(0)-PCG/L-BFGS reach `1e-12..1e-13`), exhibits `~100x` sensitivity to initial error scale (`1.0` vs `1e-3`) and `~5x` world-axis asymmetry (`x` vs `y`), and stalls with energy-increasing steps on non-mesh heavy-tailed random graphs when run without a verifier.
4. **RTX 4050 Vulkan (`wgpu 24.0.5`) Hardware Reality:** Without `EXPERIMENTAL_COOPERATIVE_MATRIX` (WMMA Tensor Cores), the neural network consumes **64.8%–95.9%** of GPU step time, **4-color Chebyshev-GS (`4.75 ms`) runs `3.76x` faster than 10-iteration WMMA NeDO (`17.863 ms`)**, and CPU `PureXPBD` remains faster on `1K–45K` cloth sheets.
5. **Architectural & Packaging Remediation (M3):**
   - `core/numerics` now gates all NeDO code and ~700 KB weight blobs behind Cargo feature **`nedo` (`default = []`)**, enabling `nedo` only in `platform/gpu`, `domains/physics/soft-body`, `domains/sim/fem`, and `host/desktop-studio` while keeping `audio-dsp` and unrelated crates free of embedded blobs.
   - Redundant runtime SHA-256 re-hashing of compile-time-constant embedded blobs was removed from `NedoWeights::embedded_2026_12_05()` and placed in `tests/nedo.rs` (preserving full SHA-256 validation in `NedoWeights::from_bytes` for external weights).
   - `NedoCpuOptimizer::minimize_energy_verified` implements an explicit **`propose -> verify -> fallback`** boundary (non-monotone / monotone Armijo sufficient decrease -> Polak-Ribiere+ NCG Armijo fallback), preserving pure `NedoCpuOptimizer::step` intact as the deterministic PyTorch parity oracle.

---

## 2. Verified Discrepancies Between Paper/Marketing & Released Artifacts

| Item | Paper / Stage 6 Narrative | Verified Artifact Reality | Source / Evidence |
|---|---|---|---|
| **History length `k_his`** | Paper Sec. 3.1.1/4.6 states `k_his = 3` (21 input channels) | Released code (`network.py`) and both `2026-12-05.pt` / `2026-12-08.pt` checkpoints use **`k_his = 1`** (`input_encoder.0.weight` is `96 x 9` = 9 channels) and **`113,574` params** (a `k_his = 3` model has `114,726` params) | Greg §1 #1, `scratch/s6_nedo_assessment.md` |
| **Training duration** | Paper & project page state `98 min` | Official repo README reports `48 min 47 s` on RTX 4090 | Greg §1 #4 |
| **Runtime verification** | "The equations remain authoritative" | Upstream `solver/solver.py` executes fixed iterations with unconditional `iterate -> accept`; DAT guarantees only penetration-freeness, not physical accuracy (paper Breakdancing 5-iter run diverges) | Greg §1 #2 |
| **`nedo-strix` physics solver** | Often cited as pure NeDO GPU port | `propose_vertex` in `physics.wgsl` is a **hybrid `3x3` diagonal-Hessian block-Newton gated solver** (`propose_raw` is pure NeDO), uses orthotropic C2D + `C^1` contact barrier, and README reports time/step without classical residual comparisons | Greg §1 #6, `scratch/s6_nedo_assessment.md` |
| **Stage 6 `nedo::pilot` CG comparator** | Reported NeDO `4x–372x` tighter residual than CG | Original `compare_fairing_solvers` initialized CG with `alpha = 1 / max(edge_weights)` without step expansion or preconditioning; against strong L-BFGS / PR-NCG / `faer` Newton-LLT / PCG, classical solvers converge tighter and faster on CPU | `pilot.rs`, `STAGE7_BENCHMARK_RESULTS.json` |

---

## 3. Scope of Greg's Proposed Experiments (E0–E3) Under Stage 7 R1

| Experiment | Greg §9 Proposal | Stage 7 Wave 7C Disposition | Rationale |
|---|---|---|---|
| **E0** | Zero-shot `2026-12-05` probe on 7 synthetic SPD quadratics | **Reproduced in Rust (`run_greg_e0_quadratic_suite`)** | Confirms PCG-like early phase, late `~1e-7` plateau, `~100x` scale sensitivity, `~5x` x/y asymmetry, and non-mesh energy increases without verifier. |
| **E1** | Sparse SPD / fairing / FEM vs L-BFGS, PR-NCG, Jacobi-PCG, IC(0)-PCG, Chebyshev-GS, `faer` LLT + Arm A (`NeDO early -> PCG`) | **Executed (`nedo_fairing_bench`, `STAGE7_BENCHMARK_RESULTS.json`)** | Quantifies CPU wall-clock losses (`~102.5k` MACs/vert/iter), strong-comparator wins, and `propose -> verify -> fallback` recovery. |
| **E2** | Learned branching / variable ordering on small SAT/CSP family | **Out-of-Scope (`OUT_OF_SCOPE_R1_FEATURE_FREEZE`)** | Stage 7 `R1` suspends new solver/capability R&D outside security, consolidation, reliability, and measurement. |
| **E3** | Offline `LARE` replay on `TEMPER R1–8` | **Strictly Quarantined (`QUARANTINED_OUT_OF_BOUNDS_R1`)** | Stage 7 `R1` strictly forbids reading/replaying `TEMPER R1–8` or modifying `LL@93aa30c`. Recorded in `docs/dinnerbell_queue.json` & `docs/dinnerbell_sources.json`. |

---

## 4. Live Comparative Benchmark Results (`--release`, 5 Repetitions, Idle CPU)

Measured on `AMD Ryzen 7 7445HS (6C/12T)`, `15.27 GB RAM`, Windows 11 Home `10.0.26300`, `rustc 1.100.0`, via `.\build\bin\broadsword.exe run forge -- cargo run --offline --release -p numerics --features nedo --example nedo_fairing_bench` (`total wall_s = 288.7 s`, raw `broadsword-evidence-v1` JSON in `docs/stage7/STAGE7_BENCHMARK_RESULTS.json`).

### 4.1 Greg E0/E1 Synthetic SPD Quadratics (`900` verts, `100` iters, `5` reps median)

| Workload | Pure NeDO `med_ms` / `r100` (`inc`) | NeDO + Verify/FB `med_ms` / `r100` (`fb`) | ArmA `NeDO<=15->JPCG` `med_ms` / `r100` | CG `med_ms` / `r100` | Jacobi-PCG `med_ms` / `r100` | IC(0)-PCG `med_ms` / `r100` | L-BFGS `m=10` `med_ms` / `r100` | `faer` LLT `med_ms` / `r100` |
|---|---|---|---|---|---|---|---|---|
| `30x30_k100_scale_1e-3` | `1230.5` / `5.74e-5` (`1`) | `1214.6` / `2.07e-7` (`1`) | `16.20` / `1.35e-10` | `4.62` / `8.05e-13` | `4.66` / `1.26e-12` | `6.09` / `1.03e-25` | `14.27` / `1.51e-10` | `2.43` / `1.56e-25` |
| `30x30_k100_scale_1.0` | `1220.9` / `1.74e-7` (`0`) | `1238.8` / `1.74e-7` (`0`) | `185.94` / `1.33e-12` | `4.62` / `8.05e-13` | `4.64` / `1.26e-12` | `6.49` / `2.17e-31` | `14.17` / `1.51e-10` | `2.55` / `1.56e-31` |
| `30x30_k1000_scale_1e-3` | `1215.8` / `1.47e-4` (`1`) | `1236.8` / `8.34e-7` (`1`) | `16.15` / `1.17e-7` | `4.62` / `1.91e-9` | `4.64` / `1.54e-9` | `6.74` / `2.95e-25` | `14.48` / `1.00e-7` | `2.33` / `2.32e-25` |
| `30x30_hetero_1_1e3` | `1221.7` / `7.59e-5` (`1`) | `1222.8` / `1.97e-7` (`1`) | `16.13` / `6.02e-8` | `4.63` / `1.71e-7` | `4.61` / `1.24e-8` | `6.68` / `2.34e-25` | `14.41` / `5.06e-7` | `2.58` / `4.07e-25` |
| `heavy_tailed_nonmesh` | `1233.0` / `1.34e-4` (`1`) | `1228.4` / `4.23e-6` (`11`) | `17.39` / `1.85e-23` | `5.89` / `7.04e-7` | `5.92` / `7.86e-24` | `6.60` / `7.75e-24` | `15.09` / `7.70e-6` | `10.24` / `9.34e-24` |
| `30x30_axis_x` | `1232.1` / `5.42e-5` (`3`) | `1301.2` / `6.45e-7` (`1`) | `16.12` / `9.55e-11` | `4.72` / `5.98e-13` | `4.59` / `3.98e-13` | `6.00` / `3.50e-26` | `14.15` / `8.46e-11` | `2.43` / `1.89e-25` |
| `30x30_axis_y` | `1223.2` / `3.82e-5` (`3`) | `1220.6` / `2.55e-7` (`1`) | `16.19` / `1.17e-10` | `4.57` / `1.22e-12` | `4.57` / `1.38e-12` | `5.95` / `3.75e-26` | `14.17` / `1.06e-10` | `2.43` / `1.98e-25` |

### 4.2 Nonlinear `MeshFairingProblem` (`120` iters max, `tol = 1e-7`, `5` reps median)

| Mesh & Stiffness | Pure NeDO `med_ms` / `grad_rms` (`inc`) | NeDO + Verify/FB `med_ms` / `grad_rms` (`fb`) | PR-NCG (strong) `med_ms` / `grad_rms` | L-BFGS (`m=10`) `med_ms` / `grad_rms` | Newton + `faer` LLT `med_ms` (`it`) / `grad_rms` | NeDO Wall-Clock Ratio vs Winner |
|---|---|---|---|---|---|---|
| `16x16` `1:1` | `416.64` / `2.84e-7` (`1`) | `112.31` / `5.04e-5` (`95`) | `0.671` / `8.69e-8` | `1.554` / `6.36e-8` | `6.357` (`3`) / `2.80e-13` | **621x slower** vs PR-NCG |
| `16x16` `100:1` | `409.92` / `9.45e-6` (`0`) | `194.17` / `1.71e-3` (`69`) | `2.025` / `2.55e-7` | `4.829` / `9.86e-8` | `12.477` (`7`) / `2.45e-7` | **202x slower** vs PR-NCG |
| `32x32` `1:1` | `1653.04` / `1.99e-6` (`0`) | `1206.30` / `2.51e-5` (`37`) | `5.608` / `9.12e-8` | `13.246` / `8.52e-8` | `36.441` (`3`) / `2.20e-13` | **295x slower** vs PR-NCG |
| `32x32` `100:1` | `1668.88` / `4.07e-3` (`0`) | `1670.47` / `4.07e-3` (`0`) | `8.766` / `8.73e-5` | `19.796` / `6.92e-5` | `87.540` (`8`) / `1.11e-7` | **190x slower** vs PR-NCG |
| `64x64` `1:1` | `6673.89` / `1.41e-4` (`1`) | `6722.35` / `1.34e-4` (`1`) | `35.841` / `1.09e-6` | `79.774` / `2.86e-6` | `123.915` (`3`) / `1.26e-13` | **186x slower** vs PR-NCG |
| `64x64` `100:1` | `6733.25` / `1.02e-2` (`1`) | `6690.59` / `1.01e-2` (`1`) | `35.943` / `2.56e-3` | `79.506` / `1.67e-3` | `244.095` (`6`) / `6.43e-8` | **187x slower** vs PR-NCG; **27.6x slower & 159,000x worse grad** vs Newton |

### 4.3 Domain Probes (`--release` `fem` & `soft-body`)
- **`fem` Linear Statics (`cargo test --offline --release -p fem --test fem -- --nocapture`):** `faer DirectFactor` finishes in **`1.432 ms`** (`rel_err = 5.27e-15`) vs NeDO `60` iters **`53.138 ms`** (`grad_ratio = 4.23e-3`) -> **`DirectFactor` is `37.1x` faster and `~10^12x` more accurate**. On `5x` StVK large strain + inverted-tet recovery (`fem_nedo_solves_large_strain_and_inversion_without_refactorization`), NeDO recovers inversion (`min_J = 0.716`) without refactorization, while `stvk_grad_ratio` remains `0.9537` (not yet beaten damped Newton-Raphson).
- **`soft-body` RTX 4050 (`cargo test --offline --release -p soft-body --test nedo_soft_body -- --nocapture`):** `4/4` parity/invariance/unseen-topology tests pass in `5.72 s` (`PureXPBD` remains `Default`; GPU NeDO on RTX 4050 Vulkan without WMMA loses `3.76x` to 4-color Chebyshev-GS (`17.863 ms` vs `4.75 ms`) and loses to CPU `PureXPBD` on `1K–45K` cloth sheets).

---

## 5. Corrected Broadsword Domain Applicability Matrix

| Domain / Crate | Fit | Stage 7 Classification | Engineering Rule |
|---|---|---|---|
| **General Optimization / Linear SPD (`core/numerics`)** | **LOW (CPU)** | `RefutedOrRegressed` (as general default) | Use `faer` (`DirectFactor`), L-BFGS, PR-NCG, Jacobi/IC(0)-PCG, or Chebyshev-GS. Keep `numerics::nedo` gated behind `nedo` Cargo feature (`default = []`) as reference oracle + opt-in `minimize_energy_verified`. |
| **Mesh Fairing (`numerics::nedo::pilot`)** | **LOW–MED (CPU)** | `VerifiedNarrowDomain` | Strong L-BFGS / PR-NCG / `faer` Newton-LLT win CPU wall-clock and final tolerance. NeDO is opt-in only. |
| **Soft-Body / Cloth (`domains/physics/soft-body`)** | **NARROW OPT-IN** | `VerifiedNarrowDomain` | Preserve `SoftBodyConfig::pure_xpbd_profile()` as default (`Default`). `NedoSoftBodyBackend` remains opt-in behind `nedo` feature + `propose -> verify -> fallback` (RTX 4050 Vulkan SPIR-V/teardown fix tracked in M5c). |
| **FEM (`domains/sim/fem`)** | **NARROW OPT-IN** | `VerifiedNarrowDomain` | `DirectFactor` (`faer` sparse Cholesky) is canonical for linear statics (`5.27e-15` rel err). `fem::nonlinear` is opt-in only for large-strain hyperelasticity / inverted-tet recovery with verified Armijo + SD fallback. |
| **Rigid-Body (`domains/physics/rigid-body`)** | **REJECTED / DEFERRED** | `Retired` / `DEFER` (`TA-PHYS-18`) | Keep `rapier3d 0.36.1`. |
| **Vehicle Crash Simulation (`domains/physics/crash-sim`)** | **PERMANENTLY EXCLUDED** | `Retired` (`CLAIM-NEDO-05`) | 6-DOF Belytschko-Tsay shells, J2 Cowper-Symonds rate-dependent plasticity, erosion, and microsecond explicit Velocity-Verlet are fundamentally incompatible with 3-DOF primal implicit-Euler NeDO. Zero `nedo` dependencies permitted. |
