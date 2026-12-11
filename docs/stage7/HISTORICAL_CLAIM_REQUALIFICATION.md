# Historical Claim Requalification (Stages 1–6 -> Stage 7)

**Date:** 2026-12-11  
**Revisions:** Wave 7A Baseline `Broadsword@8371ca1` / `forge@3f4086e`; Wave 7C Measured `Broadsword@f6c928e` / `forge@c369782`; `C:\Users\setup\Desktop\LL@93aa30c` (strictly read-only quarantined)  
**Machine-Readable Registry:** `docs/stage7/SCIENTIFIC_CLAIM_REGISTRY.json` (`broadsword-scientific-claim-registry-v1`)  
**Policy Basis:** Stage 7 `R3` & `R5` (`docs/stage7/VERIFICATION_METHODOLOGY.md`) — preserve all historical evidence intact without erasing Stage 1–6 records, while classifying every consequential numerical, rendering, physics, and infrastructure claim strictly under:
- `VerifiedWithStrongComparator`
- `VerifiedNarrowDomain`
- `UnverifiedClaim`
- `RefutedOrRegressed`
- `Retired`

---

## 1. Executive Summary Matrix

| Claim ID | Domain | Consequential Historical Claim | Stage 7 Classification | Primary Reason / Comparator |
|---|---|---|---|---|
| `CLAIM-NEDO-01` | Numerical | Pure NeDO (`2026-12-05`) as general-purpose iterative optimizer | **`RefutedOrRegressed`** | ~102.5k MACs/vert/iter vs ~20–40 sparse matvec; loses CPU wall-clock vs L-BFGS / PR-NCG / PCG / `faer` LLT; late `~1e-7` plateau; unit/axis sensitivity; off-domain divergence without verifier (`NEDO_ASSESSMENT.greg-review.md`, `STAGE7_BENCHMARK_RESULTS.json`). |
| `CLAIM-NEDO-02` | Numerical | NeDO paper metadata (`k_his=3`, 21 channels, 98 min training) | **`RefutedOrRegressed`** | Released checkpoints (`2026-12-05.pt`, `2026-12-08.pt`) actually use `k_his=1` (9 channels, `113,574` params); README reports `48m 47s`. |
| `CLAIM-NEDO-03` | Physics (Soft-Body) | `nedo-strix` / GPU NeDO (`wgpu 24` `F16Subgroup` & `PortableF32`) | **`VerifiedNarrowDomain`** | PyTorch parity (`<= 4.80e-6`) is verified, but physics step uses hybrid 3x3 block-Newton gating (`propose_vertex`), 4-color Chebyshev-GS is `3.76x` faster on RTX 4050 Vulkan without WMMA (`4.75 ms` vs `17.863 ms`), CPU PureXPBD stays faster on `1K–45K` sheets, and Stage 7 baseline hit SPIR-V `VUID-10871`/`10684` + teardown crash (M5c). |
| `CLAIM-NEDO-04` | Numerical / FEM | NeDO mesh fairing (`nedo::pilot`) & hyperelastic FEM (`fem::nonlinear`) | **`VerifiedNarrowDomain`** | `faer DirectFactor` (`5.27e-15` rel err) & L-BFGS / PR-NCG beat pure NeDO on linear statics and CPU fairing; NeDO is opt-in only as warm-starter / matrix-free large-strain proposer behind `propose -> verify -> fallback`. |
| `CLAIM-NEDO-05` | Physics (Crash-Sim) | Exclusion of NeDO from explicit `crash-sim` | **`Retired`** | Permanently excluded: 6-DOF Belytschko-Tsay shells, rate-dependent J2 Cowper-Symonds plasticity, erosion, and microsecond explicit steps are incompatible with 3-DOF primal implicit-Euler NeDO. |
| `CLAIM-NUM-01` | Numerical | `faer 0.24.4` Cholesky & `fem::DirectFactor` (`5.80x` dense, `13.0x` sparse, `5.27e-15` err) | **`VerifiedWithStrongComparator`** | Verified at matched `f64` precision against analytical FEM & `std` Cholesky. |
| `CLAIM-NUM-02` | Infrastructure | LL A8 `SlotEpoch` zero-copy ring/epoch transport | **`Retired`** | `transport_bench` measured `SlotEpochV4` `12.1x–467.2x` worse `p50` and `2.51x–9.52x` worse `p99`; retired in Stage 4. |
| `CLAIM-NUM-03` | Asset DB | `asset-db` Packed CSR + `rkyv` + `lz4_flex` (`17.09x` sparse counterfactual) | **`VerifiedWithStrongComparator`** | Benchmarked against 5 distinct comparators (`SlotSmallVec`, `CowArc`, `StaticCsr`, `BTreeEpoch`, `ArcBTreeDelta`) with losing cases (`50%` dynamic churn & `8R+2W`) candidly reported. |
| `CLAIM-REND-01` | Rendering (Char) | `BSCHAR01` procedural trig-cage character (`v3 13/70 -> v5 28/70 -> v6 22/70`) | **`Retired`** | `v6` regressed `28/70 -> 22/70` (`crop_face_eyes_1024.png` sclera clipping void); formally retired in favor of open `.vrm`/`.glb`/`.usd` assets. |
| `CLAIM-REND-02` | Rendering (RT) | `Kitchen_set` & dielectric glass HW Ray-Query vs Blender OPTIX & Mitsuba CUDA (`render_evidence_v6/`) | **`VerifiedNarrowDomain`** | Raw ray-trace throughput wins (`8.28 s` vs Mitsuba `25.25 s` vs Blender `63.69 s` at 1024spp Kitchen), and dark-glass zero-energy extinction dropped `35.8% -> 0.0%`; however, `render_evidence_v6/` retains washed-out refractive contact shadows under glass spheres, higher 1024spp MC noise, waxy 16spp OIDN primary-hit smoothing, and TTFI above `450ms/80ms`. |
| `CLAIM-REND-03` | Rendering (CPU RT) | Intel Embree `v4.5.0` CPU RT (`7.75x` build, `3.39x` trace vs `StudioBvh`) | **`VerifiedWithStrongComparator`** | Verified on matched `536,950`-tri `Kitchen_set` (`54.36 ms` build / `4.63 s` trace vs `421.11 ms` / `15.75 s`) and `glass_dielectric_bench.usda` (`23.62` vs `6.47 Mrays/s`). |
| `CLAIM-REND-04` | Scene (USD) | Pure-Rust `openusd 0.9.0` vs `PixarNative 26.08` parity | **`VerifiedWithStrongComparator`** | Bit-identical geometry/matrix parity (`5.116e-13`) on `Kitchen_set`, candidly noting `2.6x–4.2x` slower load+triangulate and missing MaterialX/`UsdSkel`/Hydra. |
| `CLAIM-PHYS-01` | Physics (Crash) | Stage 6 M4/M5 node-beam calibration (`Test A 0.6832`, `Test B 0.4244 FAIL`) | **`RefutedOrRegressed`** | Preserved candid record (`evidence/stage-6-m4.md`): `0/140` formal grid points passed, `Test B` failed `dv_mps norm=1.0650`, `4.6b` failed `surface_changed_since_freeze=25` (CRLF). |
| `CLAIM-PHYS-02` | Physics (Crash) | Stage 5 co-rotational BT thin-shell crash solver (ISO `0.7502`/`0.7636`) | **`VerifiedNarrowDomain`** | Zero Test B leakage and `4.88%` DP590 vs Abramowicz-Jones, but `static_crush` over-predicts, `dur20g` runs long, `n_wall_divs=2` retains pairing, 4 Linux determinism hashes mismatch (`M5b-1`), and Camry awaits `\\EVO-X3`. |
| `CLAIM-PHYS-03` | Physics (Soft-Body) | Pure XPBD profile (`SoftBodyConfig::pure_xpbd_profile`) | **`VerifiedWithStrongComparator`** | Ablation removing all 3 artificial clamps hits `0.0` penetration and `6.56e-9 m/s` at `1.72x–2.77x` debug overhead. |
| `CLAIM-PHYS-04` | Physics (Rigid) | `rapier3d 0.36.1` default solver (`2.32x` vs `BuiltinPgs`) | **`VerifiedWithStrongComparator`** | Matched 1,000-box 240-step (`174.71 ms` vs `404.85 ms`) + CCD (`15.0 m -> 1.96 m`). |
| `CLAIM-INFRA-01` | Infrastructure | DX12 WARP (`Microsoft Basic Render Driver`) GPU coverage | **`VerifiedNarrowDomain`** | Valid shader/pipeline CI (`0.191 Mrays/s`, `63.07 s` @ 2spp Kitchen), strictly CPU software emulation — never hardware GPU acceleration. |
| `CLAIM-INFRA-02` | Infrastructure | Physical stylus (`1.1`/`2.2`), audio loopback (`1.10`), Camry `\\EVO-X3`, Linux Rust | **`UnverifiedClaim`** | Blocked on missing physical hardware, unmounted `\\EVO-X3`, and missing `rustc`/`cargo` in WSL Ubuntu; never faked. |

---

## 2. Detailed Historical Requalification Notes

### 2.1 Numerical & NeDO Claims (`CLAIM-NEDO-01..05`, `CLAIM-NUM-01..03`)
- **NeDO (`Stage 6 d93c2a1` -> `Stage 7 M3`):** Stage 6 initially described NeDO in broad terms ("Universal Learned Optimizer", "4x–372x tighter residual than CG at 16x16/32x32") without running matched-work L-BFGS (`m=10`), properly configured PR-NCG, Jacobi-PCG, IC(0)-PCG, Chebyshev-GS, or `faer` sparse Cholesky baselines, and compiled ~700 KB of weights unconditionally into L0 `core/numerics` with redundant runtime SHA-256 re-hashing. Greg's independent audit (`NEDO_ASSESSMENT.greg-review.md`) and Stage 7 Wave 7C reproductions (`NEDO_CORRECTED_ASSESSMENT.md`, `STAGE7_BENCHMARK_RESULTS.json`) establish that pure NeDO is `RefutedOrRegressed` as a general-purpose solver and `VerifiedNarrowDomain` only when gated behind `numerics` `nedo` feature (`default = []`) with explicit `propose -> verify -> fallback` (`minimize_energy_verified`).
- **`faer` (`CLAIM-NUM-01`) & `asset-db` (`CLAIM-NUM-03`):** Both already incorporated multi-comparator matched-work measurements and candid losing-case reporting (`SlotGraph` winning 50% churn and 8R/2W concurrency), earning `VerifiedWithStrongComparator`.
- **`SlotEpoch` (`CLAIM-NUM-02`):** Retained as `Retired` based on Stage 4 `transport_bench` negative measurements (`12.1x–467.2x` p50 regression).

### 2.2 Rendering Claims (`CLAIM-REND-01..04`, `render_evidence_v6/`)
- **Dielectric Glass & `Kitchen_set` (`CLAIM-REND-02`):** Stage 6 (`PROGRESS.md#798, #806`) fixed the Stage 4/5 zero-energy dark glass jar defect (`35.8% -> 0.0%` near-black pixels) and demonstrated high raw RTX 4050 HW ray-query throughput (`8,284.56 ms` at 1024spp Kitchen vs `25,248.07 ms` Mitsuba CUDA `volpath` and `63,690.42 ms` Blender Cycles OPTIX; `1,864.70 ms` at 256spp glass vs `9,955.62 ms` Blender OPTIX and `6,435.46 ms` Mitsuba). However, independent visual verification (`REV-VER-01`, `render_evidence_v6/`) confirmed persistent physical-lighting gaps against Blender/Mitsuba:
  1. Washed-out refractive contact shadows beneath glass spheres (`glass_bsw_khronos_256spp.png`, SHA-256 `96c8c7a5...`) relative to Blender/Mitsuba dark caustic/shadow halos (`ed26a12d...` / `71fd72c2...`);
  2. Higher 1024spp Monte Carlo variance floor (`kitchen_bsw_khronos_1024spp.png`, SHA-256 `92547ee9...`);
  3. Waxy micro-detail smoothing from primary-hit AOV OIDN (`kitchen_bsw_khronos_16spp.png`, SHA-256 `26862a3d...`, `denoise_ms=724.335`);
  4. Cold/warm TTFI (`~892 ms` cold 16spp Kitchen incl. `501.3 ms` USD load + `148.5 ms` prep + `183.2 ms` trace) exceeding the original `450 ms / 80 ms` research goal.
  Therefore `CLAIM-REND-02` is classified **`VerifiedNarrowDomain`** (raw HW-RT speed verified; full Cycles/Mitsuba photorealism & caustic parity NOT claimed).
- **`Embree v4.5.0` (`CLAIM-REND-03`) & `openusd` (`CLAIM-REND-04`):** Classified **`VerifiedWithStrongComparator`** on matched `Kitchen_set` and `glass_dielectric_bench.usda` scenes with exact limitations (`HW-RT` faster than Embree; `PixarNative` faster than `PureRust` USD) explicitly preserved.
- **`BSCHAR01` (`CLAIM-REND-01`):** Preserved as **`Retired`** (`v6` regressed `28/70 -> 22/70`).

### 2.3 Physics Claims (`CLAIM-PHYS-01..04`)
- **Stage 6 M4/M5 Node-Beam (`CLAIM-PHYS-01`):** Preserved verbatim as **`RefutedOrRegressed`** (`evidence/stage-6-m4.md`: Test B `pulse: FAIL dv_mps norm=1.0650`, `pulse_score=0.4244`; `4.6b` CRLF failure; `0/140` formal grid pass).
- **Stage 5 Thin-Shell Co-Rotational Solver (`CLAIM-PHYS-02`):** Classified **`VerifiedNarrowDomain`** — genuine progress over Stage 6 node-beam (`ISO 0.7502 / 0.7636`, zero Test B tuning leakage, `4.88%` vs Abramowicz-Jones), bounded by over-predicted `static_crush`, long `dur20g`, `n_wall_divs=2` coarse pairing, 4 Linux cross-platform determinism hash mismatches (`M5b-1`), and pending `\\EVO-X3` Camry calibration.
- **Pure XPBD (`CLAIM-PHYS-03`) & `rapier3d` (`CLAIM-PHYS-04`):** Classified **`VerifiedWithStrongComparator`** with explicit runtime/memory tradeoffs documented.

### 2.4 Infrastructure & Hardware Claims (`CLAIM-INFRA-01..02`)
- **DX12 WARP (`CLAIM-INFRA-01`):** Classified **`VerifiedNarrowDomain`** (`bench_kitchen_warp.json`: `0.191 Mrays/s`, `63,065.2 ms` for 2spp Kitchen_set). Software rasterizer output is strictly forbidden from being labeled as hardware GPU acceleration (`M5c` enforces `is_software_fallback: true`).
- **Physical Hardware & Linux Rust (`CLAIM-INFRA-02`):** Classified **`UnverifiedClaim`** pending physical stylus/audio hardware, `\\EVO-X3`, and Linux Rust toolchain provisioning.
