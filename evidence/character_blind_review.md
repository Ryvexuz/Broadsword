# Character-Experiment Iteration 3 — Blind 32K Side-by-Side Review

**Date:** 2026-12-08  
**Milestone:** M1 (`R1` — Character-Experiment Verification, Iteration 3 Re-Render, 32K Render & Blind Review)  
**Comparison Protocol:** Randomized, anonymized `A`/`B` blind evaluation conducted by an independent reviewer subagent receiving only downscaled turnaround overviews and 1:1 native 32K crops (`scratch/character_render/blind_review/`), with zero file paths or provenance hints.

---

## 1. Unblinded Key (`scratch/character_render/blind_review/KEY.txt`)

| Blind Slot | Source Asset | Resolution | Notes |
| --- | --- | --- | --- |
| **A (Candidate)** | `scratch/character_render/settled_32k.png` | `32768 x 18432` RGB8 | Iteration 3 procedural pipeline (`2 spp`, `--denoise`, `--tile-size 512`, `--tonemap khronos`, `--seed 1`) |
| **B (Reference)** | `3d image test/32k.png` | `32768 x 18432` RGB8 | Untracked photorealistic 4-panel studio turnaround reference (`432,319,915` bytes) |

### Blind Review Comparison Files (`scratch/character_render/blind_review/`)
- `overview_A.png`, `overview_B.png` — `1920 x 1080` Lanczos downscales of the full 4-panel turnaround
- `face_eyes_A.png`, `face_eyes_B.png` — `2048 x 2048` 1:1 native 32K crops of panel-0 face & eyes
- `hair_groom_A.png`, `hair_groom_B.png` — `2560 x 2560` 1:1 native 32K crops of panel-2 crown, braid & back hair
- `garment_hands_A.png`, `garment_hands_B.png` — `3072 x 3072` 1:1 native 32K crops of panel-1 torso garment waist, leggings & hand/fingers

---

## 2. Artifact Metadata, Sizes, Checksums & Timings

### Pipeline Asset & Physics Execution
- `character_assets --out ../../scratch/character_render/rest_v3.bschar`: `4.84 s` (`bones=42`, `submeshes=13`, `tris=138268`, `hair_strands=16000`, `panels=4`)
- `character_assets fit-reference --in ../../scratch/character_render/rest_v3.bschar --out ../../scratch/character_render/fit_v3.bschar`: `0.40 s` (`displaced=6702`, `waist_hw=0.1169->0.1123`, `hip_hw=0.1826->0.1956`, `bust_z=0.2159->0.2374`)
- `author_character_textures --in ../../scratch/character_render/fit_v3.bschar --out ../../scratch/character_render/textured_v3.bschar --scale 1`: `7.18 s` (`15` full-res textures)
- `soft_body_sim --in ../../scratch/character_render/textured_v3.bschar --out ../../scratch/character_render/settled_v3.bschar --steps 80 --dt 0.01 --substeps 2 --report ../../evidence/character_physics_report.json`: `276.18 s`

### Physics Verification (`evidence/character_physics_report.json`)
- **File size / SHA-256:** `2,177` bytes / `c6ebcf2e02777943562dd79c24d0cc2bb71af78eccf425431435ef8155dd0689`
- **Parameters:** `steps=80`, `dt=0.01`, `substeps=2`, `gravity=[0.0, -9.81, 0.0]`, `4` panels (`42` bones, `71,907` submesh vertices, `233,920` hair points per panel)
- **`max_cloth_skin_penetration_m`:** `0.0` (all 4 panels)
- **`max_hair_skin_penetration_m`:** `0.000191608` (panel 2; `0.0` on panels 0, 1, 3)
- **`max_cloth_layer_inversion_m`:** `0.0` (all 4 panels)
- **`max_joint_limit_violation_rad`:** `0.0` (all 4 panels)
- **`max_vertex_speed`:** `0.001143587` m/s (`kinetic_energy_initial=0.955729659` -> `kinetic_energy_final=1.424129998e-6`)
- **`deterministic_hash`:** `af571032e588c016`

### Rendered Deliverables
| Artifact | Resolution / Format | File Size (bytes) | SHA-256 | Timing & Render Settings |
| --- | --- | --- | --- | --- |
| `scratch/character_render/settled_1080p_iter3.png` | `1920 x 1080` RGB8 | `1,196,256` | `8217b030eea37a0d0c11126e40488a4b0fb0764c9a44eb29807577364c1d2e75` | `645.52 s` (40 tiles, `--spp 24 --denoise --tonemap khronos --seed 1`, `peak_bvh_mb=38.66`) |
| `scratch/character_render/settled_32k.png` | `32768 x 18432` RGB8 | `509,853,790` | `3b871bc2c8933b8cd96879d225fb68b9d81ac0e8551e609f497a5de5a48ea4d3` | `6572.73 s` total (`p0: 2038.75 s`, `p1: 1387.94 s`, `p2: 1808.44 s`, `p3: 1331.00 s`, `--resume --panels 0,1,2,3` assembly: `6.60 s`, `tiles_resumed=2304`, `--spp 2 --denoise --tile-size 512 --tonemap khronos --seed 1`) |
| `scratch/character_render/crops_32k/face_eyes_p0_16spp.png` | `1024 x 1024` RGB8 | `2,058,547` | `542406173e01fa2a2c9eb539ad609a0988603a08ca82d6521086d0967e8ebf4a` | `53.72 s` (`--crop 3959,1338,1024,1024 --spp 16 --denoise --tonemap khronos --seed 1`) |
| `scratch/character_render/crops_32k/hair_groom_p2_16spp.png` | `1024 x 1024` RGB8 | `1,359,230` | `28c4d9abbaf9e4c38316289f23a35887c208ce64b20f9d71727e546396b63784` | `373.04 s` (`--crop 20002,1400,1024,1024 --spp 16 --denoise --tonemap khronos --seed 1`) |
| `scratch/character_render/crops_32k/garment_hands_p1_16spp.png` | `1024 x 1024` RGB8 | `1,711,392` | `d047a3a718f679ef4c325203cdd5775a4c0d9535d9311d314123f856b1f3a56f` | `--crop 11400,8600,1024,1024 --spp 16 --denoise --tonemap khronos --seed 1` |
| `scratch/character_render/crops_32k/garment_torso_p3_16spp.png` | `1024 x 1024` RGB8 | `1,537,032` | `91a4a5bf514f780406de8e46c3d8bb815c1a65fc00b31e4d55cc54ce256258a5` | `--crop 27200,6800,1024,1024 --spp 16 --denoise --tonemap khronos --seed 1` |
| `scratch/character_render/crops_32k/hand_fingers_p1_16spp.png` | `1024 x 1024` RGB8 | `1,722,171` | `29b9331f7149e3082e885991821dce0bb0703e35ecbf0445b54999ce21173747` | `--crop 11400,9400,1024,1024 --spp 16 --denoise --tonemap khronos --seed 1` |

---

## 3. Blind Rubric Scores & Observations

| # | Criterion | A (Candidate `settled_32k.png`) | B (Reference `3d image test/32k.png`) | Key Reviewer Observations |
| --- | --- | --- | --- | --- |
| 1 | Anatomy & Silhouette | **2 / 10** | **9 / 10** | **A** exhibits pronounced anterior bust shelf projection, a sharp rectangular chin-to-neck step, angular hip shelves, and stiff paddle-like hands. **B** shows smooth, natural anatomical proportions, clavicle/ribcage transitions, and articulated fingers. |
| 2 | Facial Likeness, Expression & Eyes | **2 / 10** | **9 / 10** | **A** has lower sclera bulging beneath the lower lash line, sparse comb-like upper eyelashes, and flattened nasal/lip sculpting. **B** shows realistic eyelid wrapping, tear-line integration, natural iris depth, and nuanced facial planes. |
| 3 | Hair Groom & Scalp Integration | **1 / 10** | **8 / 10** | **A** renders back hair as thick, flat cream-colored ribbon slabs colliding with coarser orange side/crown strips and a patchy scalp cap. **B** displays cohesive multi-scale blonde wave strands, natural crown parting, and integrated braided detail. |
| 4 | Garment Drape & Fit | **2 / 10** | **9 / 10** | **A** has undersized camisole cups sitting below the bare upper bust, broken dashed vertical princess-seam lines, and a rigid hip-waist step. **B** shows continuous fitted fabric tension folds, crisp continuous seams, and smooth garment-body contact. |
| 5 | Skin, Cloth & Hair Materials | **2 / 10** | **8 / 10** | **A** shows heavy Monte Carlo grain at 2 spp, muddy occlusion artifacts across the chest/shoulders, and flat diffuse-like ribbon hair shading. **B** exhibits smooth subsurface skin scattering, subtle knit fabric sheen, and realistic anisotropic hair highlights. |
| 6 | Studio Lighting & Backdrop | **3 / 10** | **9 / 10** | **A** presents a flatter mid-grey backdrop with weak key/fill/rim separation. **B** achieves soft studio wrap, clear specular key highlights, and clean three-point rim separation. |
| 7 | 1:1 32K Micro-Detail & Cleanliness | **1 / 10** | **8 / 10** | **A** suffers heavy 2-spp Monte Carlo noise across skin and cloth on 1:1 32K crops plus visible hair-card/seam-edge artifacts. **B** remains clean and artifact-free at 1:1 32K magnification. |
| | **Total** | **13 / 70** | **60 / 70** | |

---

## 4. Pipeline Assessment & Engineering Conclusion

1. **Clean, deterministic pipeline execution verified:**
   - All 8 affected `projects/forge` crates (`mesh-kernel`, `scene`, `rigging-tools`, `character-assets`, `texture-author`, `path-tracer`, `studio-render`, `soft-body`) passed `cargo test --locked --offline`, `cargo clippy --offline --all-targets -- -D warnings`, `python -I scripts/forge_merge.py check-deps` (`58` crates, `0` violations), and `cargo build --release --locked --offline`.
   - `soft_body_sim` converged cleanly across all 4 panels (`max_cloth_skin_penetration_m = 0.0`, `max_cloth_layer_inversion_m = 0.0`, `max_joint_limit_violation_rad = 0.0`, `max_vertex_speed = 1.14e-3 m/s`).
   - `studio_render` assembled all `2304` cached `512x512` tiles into `settled_32k.png` (`32768 x 18432` RGB8) with zero tile seams, zero crashes, and consistent `--crop` parity verified at `16 spp` (`crops_32k/*_16spp.png`, clearly resolving procedural knit weave, stitch lines, skin micro-pores, and hair cards without sampler/BVH failures).
2. **Genuine procedural-vs-photorealistic capability gap documented:**
   - The `13/70` vs `60/70` blind verdict accurately isolates the limitations of pure-Rust procedural character synthesis (`character-assets` subdivision cages, eyelid/lash topology, flat hair-card ribbons, procedural garment seam geometry, and `2 spp` 32K CPU sampling budget) compared to a production photorealistic studio asset.
   - These verified findings directly motivate the Broadsword 2.0 architectural reset (`ADR 0005`, `[wrap first]` policy, and consolidated 4-layer DAG workspace) rather than further ad-hoc procedural character tuning.
