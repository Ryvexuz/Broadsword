# Stage 5 External Technology Acquisition Registry & Open Character Asset Selection

**Scope:** Sections 5, 6, 7, and 14 of the Stage 5 Execution Plan.  
**Policy Compliance:** [ADR 0003](file:///C:/Users/setup/Desktop/Broadsword/docs/adr/0003-dependency-policy.md) and [ADR 0005](file:///C:/Users/setup/Desktop/Broadsword/docs/adr/0005-four-layer-dag-and-wrap-first.md) (`ZERO GPL` linked or bundled inside Broadsword; permissive `MIT`/`BSD`/`Apache-2.0` preferred; unmodified dynamic `LGPL` allowed only with license notices shipped; machine-readable mirror at [tech_acquisition_registry.json](file:///C:/Users/setup/Desktop/Broadsword/docs/tech_acquisition_registry.json)).

---

## 1. Already-Adopted Baseline (Excluded from New Acquisition)

These dependencies are already adopted in [projects/forge/Cargo.toml](file:///C:/Users/setup/Desktop/Broadsword/projects/forge/Cargo.toml) (member crates) or [native/manifest.toml](file:///C:/Users/setup/Desktop/Broadsword/native/manifest.toml) and are **not** re-scouted as new acquisitions:

- **Rust crates in `projects/forge`:** `wgpu` (`24`), `bytemuck`, `pollster` (`0.4`), `rapier3d` (`0.36.1`), `ezpz` (`0.2.29`), `ruststep` (`0.4.0`), `truck-{modeling,polymesh,meshalgo,stepio}`, `gltf` (`1.4.1`), `image` (`0.25.2`), `exr` (`1.74.3`), `png` (`0.17.16`), `jpeg-encoder` (`0.6.1`), `zune-jpeg` (`0.4.21`), `rustybuzz` (`0.20.1`), `ttf-parser` (`0.25.1`), `unicode-bidi` (`0.3.18`), `serde_json` (`1`), `sha2` (`0.10`), `openusd` / `openusd-schemas` (`0.9.0`, optional).
- **Prebuilt native C/C++ packages in `native/manifest.toml`:** `ffmpeg-lgpl` (`9.1-15`, dynamic LGPL-3.0-or-later), `clap` (`1.2.11`, MIT header), `lldb-dap` (`23.1.7`, Apache-2.0-with-LLVM-exception tool), `opencolorio` (`2.6.0-3`, BSD-3-Clause), `occt` (`8.0.2-novtk`, dynamic LGPL-2.1), `proj-gdal` (`9.9.0` / `3.13.3`, MIT / dynamic LGPL-2.1), `openusd-native` (`26.08-py313` optional: OpenUSD + TBB `2023.2.0` + MaterialX `1.39.5` + OpenSubdiv `3.7.0`), `oidn` (`2.5.1` optional, Apache-2.0), `openusd-fixtures` (`Kitchen_set`).

---

## 2. Executive Wave 5B Acquisition Priorities

1. **Wrap C-ABI / Native (High Leverage, Zero GPL):**
   - **Intel Embree `v4.5.0`** (`Apache-2.0`): CPU BVH + native hair/curve primitives + dielectric/SSS CPU ground-truth path tracing (solves DX12 WARP CI slowness & hair/groom intersections; pairs with staged TBB & OIDN).
   - **Manifold `v3.5.5`** (`Apache-2.0`): Guaranteed-watertight mesh Booleans via official C99 ABI (`manifoldc.h`) for `core/mesh-kernel` & `brep-kernel` tessellation.
   - **JoltPhysics `v5.7.0`** (`MIT`) & **ozz-animation `v0.17.0`** (`MIT`): Production rigid/soft-body/hair physics and SIMD skeletal animation/IK.
2. **Integrate Pure-Rust Crates (`shared/vendor/` + `cargo-deny`):**
   - **`parry3d` `v0.31.1`** (`Apache-2.0`): Immediate physics broadphase/BVH/GJK/EPA/VHACD unification (shares `dimforge` stack with already-adopted `rapier3d 0.36.1`).
   - **`wasmtime` `v51.0.1`** (`Apache-2.0 WITH LLVM-exception`): Safe plugin/script sandbox replacing bespoke JIT/effect-checker TCBs (validated by LL A10 `CleanSlate-A10`).
   - **`rkyv` `v0.7.46`**, **`faer` `v0.21.6`**, **`tree-sitter` `v0.27.2`**, **`taffy`**, **`hecs`**, **`rerecast`**, **`usearch`**.
3. **Isolated CLI Oracles / Preprocessors:**
   - **`lasso-python`** (`BSD-3-Clause`) + **`lsdyna-mesh-reader`** (`MIT`) for NHTSA LS-DYNA `.k` / `d3plot` ingestion into `crash-sim` (`dynars 1.1.0` flagged `UNVERIFIED` license until inspected).
   - **`SU2` `v8.6.0`** (`LGPL-2.1` CLI) over GPL-3.0 `OpenFOAM`; **`ngspice`/`yosys`/`verilator`** as isolated EDA CLIs over GPL-3.0 `KiCad`.
4. **Open-Licensed Artist Character Assets (Section 14):**
   - **`AvatarSample_A.vrm`** (`CC0-1.0`, ~10–20 MB binary glTF 2.0 with eye meshes/bones, hair cards + `VRMSpringBone`, and full facial blendshapes).
   - **`LeePerrySmith.glb`** (`CC-BY-3.0`, ~400 KB `.glb` + 2K/4K PBR maps with photorealistic scanned lip/ear/skin topology).

---

## 3. Domain-by-Domain Technology Acquisition Registry (13 Required Fields)

> Every candidate below records all 13 required fields: (1) Source & Version, (2) License & Redistribution Obligations, (3) Capabilities, (4) Architecture, (5) Dependencies, (6) Maturity/Maintenance, (7) Security, (8) Performance Evidence, (9) Integration Complexity, (10) Estimated Effort Avoided *(explicitly labeled as estimate)*, (11) Storage Requirements, (12) Recommended Adoption Strategy, and (13) Stage 5 Verification Status.

### Domain 1: Computational Foundations

| Field | `TA-FOUND-01`: Wasmtime | `TA-FOUND-02`: Salsa | `TA-FOUND-03`: egglog / egg | `TA-FOUND-04`: rkyv | `TA-FOUND-05`: faer |
|---|---|---|---|---|---|
| **1. Source & Version** | `bytecodealliance/wasmtime` `v51.0.1` | `salsa-rs/salsa` `v0.24.0+` | `egraphs-good/egglog` `v3.0.0` / `egg` `0.11.0` | `rkyv/rkyv` `v0.7.46` (`v0.8` dev) | `sarah-quinones/faer-rs` `v0.21.6` |
| **2. License & Obligations** | `Apache-2.0 WITH LLVM-exception`; ship notices | `Apache-2.0 OR MIT`; ship notices | `MIT`; ship notices | `MIT`; ship notices | `MIT`; ship notices |
| **3. Capabilities** | W3C WASM + WIT Component Model, fuel/epoch traps, pooled linear memory | Demand-driven incremental query memoization + early cutoff | Equality saturation, Datalog/e-graph algebraic rewrite + extraction | Zero-copy mmap/byte-slice deserialization + `bytecheck` | Pure-Rust SIMD dense/sparse LA (LU, QR, Cholesky, SVD) |
| **4. Architecture** | Rust host runtime + Cranelift backend | Trait/macro Red-Green query DB | Pure-Rust union-find e-graph + e-matcher | Relative-pointer archived structs + proc macros | Blocked AVX2/FMA microkernels + optional `rayon` |
| **5. Dependencies** | `cranelift`, `regalloc2`, etc. (medium-large crate tree) | `dashmap`, `parking_lot`, `rustc-hash` | `hashbrown`, `smallvec`, etc. | `bytecheck`, `ptr_meta`, `rend` | `pulp`, `gemm`, `dyn-stack` |
| **6. Maturity / Maintenance** | Tier-1 Bytecode Alliance flagship; active releases | Mature; powers `rust-analyzer` | Mature; `egglog v3.0.0` (Aug 2026) | Widely adopted; `0.7.46` stable | Active flagship pure-Rust LA |
| **7. Security** | OS guard-page bounds + Cranelift sandboxing; replaces risky custom JIT TCB | Safe Rust; deterministic cycle recovery | Safe Rust; cap iteration/node counts vs e-graph blowup DoS | **Require `bytecheck`** on untrusted disk/IPC bytes | Minimal unsafe in audited SIMD kernels; zero C/Fortran ABI |
| **8. Performance Evidence** | LL `CleanSlate-A10`: `16.3 us` warm; RAT-03 `1.37x` safety tax, `4/4` traps caught | LL RAT-02 early-cutoff `2.40x` (`776.83 -> 324.05 ms`, `347k` cutoffs); loses to SoA CSR at 1M nodes | LL RAT-01 `30.86x` on W3 (`88.2 -> 2.86 ms`), but `200.78 ms` cold compile wall | Eliminates `O(N)` parse/alloc on cached CSR & `bsdc-v1` blobs | Approaches OpenBLAS on multi-thread `f64` GEMM/Cholesky |
| **9. Integration Complexity** | Medium (WIT host ABI for plugins/scripts) | Low-Medium (adapt early-cutoff into `nodegraph/eval.rs`) | Medium (amortization gate + soundness checks) | Low (derive on `DerivedCache` / CSR cache structs) | Low-Medium (wire in `core/numerics` & `domains/sim/fem`) |
| **10. Estimated Effort Avoided** | *Estimate:* 12–24 eng-months | *Estimate:* 2–4 eng-months | *Estimate:* 4–8 eng-months | *Estimate:* 2–3 eng-months | *Estimate:* 10–18 eng-months |
| **11. Storage Requirements** | ~40–70 MB src; ~150–250 MB `build/` | < 5 MB src (0 B if algorithm adapted) | ~10–20 MB src | < 5 MB src | ~10–15 MB src |
| **12. Recommended Strategy** | **`integrate`** | **`adapt algorithm`** (for `nodegraph`) | **`integrate`** (amortized/offline only) | **`integrate`** | **`integrate`** |
| **13. Stage 5 Status** | Verified remotely | Verified remotely | Verified remotely | Verified remotely | Verified remotely |

---

### Domain 2: Graphics & Visual Production (Dielectric/Glass, Hair/Groom, Rigging)

| Field | `TA-GFX-01`: Intel Embree | `TA-GFX-02`: OpenVDB / NanoVDB | `TA-GFX-03`: ozz-animation | `TA-GFX-04`: Epic OpenRigLogic | `TA-GFX-05`: meshoptimizer |
|---|---|---|---|---|---|
| **1. Source & Version** | `RenderKit/embree` `v4.5.0` | `AcademySoftwareFoundation/openvdb` `v14.0.0` | `guillaumeblanc/ozz-animation` `v0.17.0` | `EpicGames/OpenRigLogic` (MetaHuman release) | `zeux/meshoptimizer` `v1.3` |
| **2. License & Obligations** | `Apache-2.0`; ship notices | `MPL-2.0`; retain notices | `MIT`; retain notice | `MIT`; retain notice | `MIT`; retain notice |
| **3. Capabilities** | SIMD CPU BVH, native **hair/curve** primitives, instancing, **dielectric/SSS** CPU RT | Sparse hierarchical VDB grids, SDFs, smoke/fire, **hair/dielectric volume** fields; NanoVDB GPU read | SIMD SoA skeletal sampling, blending, two-bone & aim IK, skinning matrices | `.dna` facial rig solver: FACS/ARKit -> PSD joints, corrective blendshapes, animated masks | Vertex cache/overdraw opt, **meshlet/cluster** DAG builders, QEM simplifier, glTF codec |
| **4. Architecture** | C++20/C99 API (`embree4/rtcore.h`), AVX2 kernels | C++ B+tree (`OpenVDB`) + compact header-only GPU grid (`NanoVDB`) | Cache-friendly SoA C++11 runtime (0 allocs on eval) | C++ SIMD evaluator + `.dna` binary stream reader | Small C++11 library + pure C API (`meshoptimizer.h`) |
| **5. Dependencies** | TBB (already staged in `openusd-native`) | TBB, Imath, Blosc/zlib (all already in `manifest.toml`); NanoVDB standalone | Zero external runtime deps | Self-contained C++ std | Zero external deps |
| **6. Maturity / Maintenance** | Industry standard; `v4.5.0` active | ASWF flagship; `v14.0.0` | Battle-tested (`v0.17.0`) | Production MetaHuman runtime | Universal glTF/Nanite standard (`v1.3`) |
| **7. Security** | In-memory buffer API; no untrusted file parser | Validate `.vdb` voxel/grid bounds on untrusted files | Offline asset validation | Validate `.dna` chunk/joint bounds | Bounded slice API; small auditable codebase |
| **8. Performance Evidence** | 5x–15x CPU RT speedup vs scalar BVH; resolves DX12 WARP `2.31 Mrays/s` bottleneck | O(active voxels) vs dense `O(N^3)` grids | Sub-ms SoA SIMD skinning for thousands of characters | Real-time `< 0.5 ms` facial rig + blendshape eval | Standard 2x–4x vertex-cache & mesh compression wins |
| **9. Integration Complexity** | Low-Medium (thin C-ABI `-sys` crate) | Low (NanoVDB) / Medium (OpenVDB C-ABI) | Low-Medium (`extern "C"` shim) | Medium (C-ABI shim over RigLogic) | Low (pure C API wrapper) |
| **10. Estimated Effort Avoided** | *Estimate:* 18–30 eng-months | *Estimate:* 12–24 eng-months | *Estimate:* 4–8 eng-months | *Estimate:* 6–12 eng-months | *Estimate:* 3–5 eng-months |
| **11. Storage Requirements** | ~80–150 MB prebuilt DLL/headers | < 5 MB (NanoVDB) / ~80–150 MB (OpenVDB) | ~15–30 MB prebuilt lib | ~20–40 MB prebuilt lib | < 5 MB source/prebuilt |
| **12. Recommended Strategy** | **`wrap C-ABI`** | **`wrap C-ABI`** | **`wrap C-ABI`** | **`wrap C-ABI`** | **`wrap C-ABI`** |
| **13. Stage 5 Status** | Verified remotely | Verified remotely | Verified remotely | Verified remotely | Verified remotely |

| Field | `TA-GFX-06`: Mitsuba 3 | `TA-GFX-07`: Vello | `TA-GFX-08`: Alembic & Google Draco |
|---|---|---|---|
| **1. Source & Version** | `mitsuba-renderer/mitsuba3` (BSD-3-Clause release) | `linebender/vello` (crates.io rolling) | `alembic/alembic` `v1.8.12` & `google/draco` `v1.5.9` |
| **2. License & Obligations** | `BSD-3-Clause`; retain notice | `Apache-2.0 OR MIT`; retain notices | Alembic: `BSD-3-Clause`; Draco: `Apache-2.0` |
| **3. Capabilities** | Spectral/RGB RT, rough dielectric/glass, Marschner hair, SSS, differentiable rendering | Compute-shader-first 2D vector renderer on `wgpu` | Alembic: `.abc` deforming mesh/hair cache; Draco: `KHR_draco_mesh_compression` glTF decode |
| **4. Architecture** | C++ / Dr.Jit JIT + Python bindings | Pure Rust + WGSL compute pipelines on `wgpu` | C++ libs (Alembic Ogawa/HDF5; Draco C-ABI decoder) |
| **5. Dependencies** | Python + Dr.Jit/LLVM or OptiX (isolated venv) | `wgpu`, `peniko`, `kurbo`, `bytemuck` | Alembic: Imath (staged); Draco: zero deps |
| **6. Maturity / Maintenance** | EPFL flagship; active maintenance | Linebender flagship; active dev | Industry standards (`1.8.12`, `1.5.9`) |
| **7. Security** | Isolated external oracle; never linked into Broadsword | Safe Rust + WGSL compute; bounded tile buffers | Enforce vertex/index/frame caps on untrusted streams |
| **8. Performance Evidence** | Validated in Stage 4 `scratch/mitsuba-venv` ground-truth parity | GPU prefix-sum rasterization scales to 1000s of paths | Draco cuts glTF mesh size 5x–20x; Alembic streams multi-GB caches |
| **9. Integration Complexity** | Low (external CLI/Python oracle comparison) | Medium (align `wgpu 24` crate version) | Low-Medium (thin C-ABI decode shims) |
| **10. Estimated Effort Avoided** | *Estimate:* 24+ eng-months | *Estimate:* 6–12 eng-months | *Estimate:* 4–8 eng-months |
| **11. Storage Requirements** | ~200–400 MB isolated venv | ~10–15 MB crates | ~20–50 MB prebuilt libs/headers |
| **12. Recommended Strategy** | **`external isolated CLI`** | **`adapt algorithm`** | **`wrap C-ABI`** |
| **13. Stage 5 Status** | Verified remotely & via Stage 4 `mitsuba-venv` | Verified remotely (`vector2d` already 40/40 SVG) | Verified remotely |

---

### Domain 3: Physics & Scientific Simulation (LS-DYNA `.k`, Thin Shells, XPBD, FEM, Collision)

| Field | `TA-PHYS-01`: JoltPhysics | `TA-PHYS-02`: parry3d | `TA-PHYS-03`: MFEM | `TA-PHYS-04`: lasso-python / lsdyna-mesh-reader | `TA-PHYS-05`: libigl |
|---|---|---|---|---|---|
| **1. Source & Version** | `jrouwe/JoltPhysics` `v5.7.0` | `dimforge/parry` `v0.31.1` | `mfem/mfem` `v4.10` | `open-lasso-python/lasso-python` & `akaszynski/lsdyna-mesh-reader` (`dynars 1.1.0` unverified license) | `libigl/libigl` (core release) |
| **2. License & Obligations** | `MIT`; retain notice | `Apache-2.0`; retain notice | `BSD-3-Clause`; build WITHOUT GPL optional plugins | `BSD-3-Clause` (`lasso-python`) / `MIT` (`lsdyna-mesh-reader`) | `MPL-2.0` core; **MUST exclude GPL-3.0 CGAL/copyleft modules** |
| **3. Capabilities** | Multi-thread rigid/ragdoll, **XPBD soft-body**, **hair compute** | 3D BVH/Qbvh, GJK/EPA, CCD/TOI, VHACD, raycast | High-order FEM (`H1/Hcurl/Hdiv`), AMR, **thin shells**, multiphysics | LS-DYNA `.k` (`*NODE`, `*ELEMENT_SHELL`, `*INCLUDE`) & `d3plot`/`binout` parsing | Discrete diff-geom, ARAP **thin-shell deformation**, cotangent Laplacians, UV unwrapping |
| **4. Architecture** | C++17 SIMD (AVX2/SSE4.2) | Pure Rust (matches `rapier3d 0.36.1` lineage) | Modular C++ library | Python/Cython pre-processor / converter | Header-only C++ on Eigen (`MPL-2.0`) |
| **5. Dependencies** | Zero external deps | `nalgebra`, `simba`, `smallvec` (already via `rapier3d`) | Serial mode: zero required deps | Python 3.13 + NumPy | Eigen3 (`MPL-2.0`) |
| **6. Maturity / Maintenance** | AAA production (`v5.7.0`) | Active Dimforge flagship (`v0.31.1`) | LLNL flagship (`v4.10`) | Mature CAE tooling | Premier geometry library |
| **7. Security** | Bounded pools; zero file parser surface | Safe Rust API | Validate mesh dims/counts before assembly | Run isolated offline; guard `*INCLUDE` path traversal | Pure in-memory arrays; avoid optional parsers |
| **8. Performance Evidence** | 2x–4x multi-core scaling; deterministic 1k+ stacks | Powers `rapier3d`; deduplicates physics BVH/GJK | High-order AMR >> linear P1 tets in accuracy/DOF | Eliminates custom fixed-width `.k` card bugs on NHTSA decks | Reference thin-shell/ARAP formulations |
| **9. Integration Complexity** | Medium (`extern "C"` C-ABI bridge) | Low (integrates directly with `rapier3d 0.36.1`) | Medium-High (serial C-ABI or CLI oracle) | Low (isolated CLI preprocessor for `crash-sim`) | Low-Medium (adapt formulas in Rust) |
| **10. Estimated Effort Avoided** | *Estimate:* 18–36 eng-months | *Estimate:* 6–12 eng-months | *Estimate:* 24+ eng-months | *Estimate:* 3–6 eng-months | *Estimate:* 4–8 eng-months |
| **11. Storage Requirements** | ~30–60 MB prebuilt DLL/headers | < 5 MB additional crates | ~60–120 MB prebuilt serial lib | < 30 MB isolated venv | < 20 MB headers (0 B if adapted) |
| **12. Recommended Strategy** | **`wrap C-ABI`** | **`integrate`** | **`wrap C-ABI`** | **`external isolated CLI`** | **`adapt algorithm`** |
| **13. Stage 5 Status** | Verified remotely | Verified remotely | Verified remotely | Verified remotely (`dynars` flagged unverified) | Verified remotely |

| Field | `TA-PHYS-06`: Salva (`salva3d`) | `TA-PHYS-07`: SU2 (CFD) | `TA-PHYS-08`: OpenFOAM & CalculiX (GPL Negative Controls) |
|---|---|---|---|
| **1. Source & Version** | `dimforge/salva` (`salva3d`) | `su2code/SU2` `v8.6.0` | `openfoam.com` (`v2606`) / `CalculiX` |
| **2. License & Obligations** | `Apache-2.0`; retain notice | `LGPL-2.1`; ONLY unmodified dynamic DLL or isolated CLI | OpenFOAM: `GPL-3.0`; CalculiX: `GPL-2.0` (**FORBIDDEN per ADR 0003**) |
| **3. Capabilities** | Pure-Rust 3D SPH/IISPH/DFSPH fluids + rigid coupling | Compressible/incompressible RANS, Euler, adjoint, CHT | Industrial FVM CFD & nonlinear FEM |
| **4. Architecture** | Pure Rust spatial hash + pressure/viscosity solvers | C++ / MPI / Python finite-volume solver | C++ / Fortran monolithic solver suites |
| **5. Dependencies** | `nalgebra`, `parry3d`/`rapier3d` | Self-contained external CLI binary | N/A (rejected) |
| **6. Maturity / Maintenance** | Dimforge ecosystem crate | Mature aerospace CFD suite (`v8.6.0`) | Mature, license-incompatible |
| **7. Security** | Safe Rust; deterministic fixed-step | Isolated subprocess on validated `.su2`/`.cfg` meshes | N/A (rejected) |
| **8. Performance Evidence** | DFSPH/IISPH stable at larger steps than WCSPH | Validates CFD beyond 2D lid-driven cavity toy grids | N/A (use SU2 `LGPL-2.1` or MFEM `BSD-3-Clause` instead) |
| **9. Integration Complexity** | Low (adapt DFSPH solver into `fluids`) | Low (isolated CLI oracle) / High (in-process) | N/A (forbidden) |
| **10. Estimated Effort Avoided** | *Estimate:* 3–6 eng-months | *Estimate:* 24+ eng-months | *Estimate:* 0 (disallowed) |
| **11. Storage Requirements** | < 5 MB crates | ~150–300 MB external install | 0 B |
| **12. Recommended Strategy** | **`adapt algorithm`** | **`external isolated CLI`** | **`reject`** |
| **13. Stage 5 Status** | Verified remotely | Verified remotely | Verified remotely (REJECTED under ZERO-GPL) |

---

### Domain 4: Engineering CAD / CAM / EDA / GIS

| Field | `TA-ENG-01`: Manifold | `TA-ENG-02`: OpenCAMLib | `TA-ENG-03`: Curvo | `TA-ENG-04`: PDAL | `TA-ENG-05`: Ngspice / Yosys / Verilator |
|---|---|---|---|---|---|
| **1. Source & Version** | `elalish/manifold` `v3.5.5` | `aewallin/opencamlib` `2023.01.11` | `mattatz/curvo` `~v0.3.3` | `PDAL/PDAL` `v2.10.2` | `ngspice/ngspice` `v47` / `YosysHQ/yosys` / `verilator/verilator` |
| **2. License & Obligations** | `Apache-2.0`; retain notice | `LGPL-2.1-or-later`; **ONLY dynamic unmodified DLL + license text** or isolated CLI | `MIT`; retain notice | `BSD-3-Clause`; retain notice | Ngspice: `BSD-3-Clause`/`MIT` (exclude GPL XSPICE/CIDER); Yosys: `ISC`; Verilator: `LGPL-3.0 OR Artistic-2.0` |
| **3. Capabilities** | Guaranteed-watertight 3D mesh Booleans, hull, extrude, SDF | 3-axis/5-axis CNC drop-cutter, push-cutter, waterline toolpaths | Pure-Rust NURBS curves/surfaces, loft, sweep, tessellation | LiDAR/LAS/LAZ/COPC point-cloud ETL & DEM rasterization | SPICE analog simulation, RTL Verilog synthesis & cycle-accurate simulation |
| **4. Architecture** | C++17 + official C99 ABI (`manifoldc.h`) | C++ k-d tree + optional OpenMP | Pure Rust on `nalgebra` | C++ pipeline + `pdal.exe` CLI | Standalone C/C++ CLI tools |
| **5. Dependencies** | Clipper2 (`BSL-1.0`); optional TBB (staged) | Boost (`BSL-1.0`) build-time | `nalgebra`, `approx`, `num-traits` | PROJ/GDAL/GEOS (already staged in `manifest.toml`!) | Isolated external binaries |
| **6. Maturity / Maintenance** | Rapidly adopted industry standard (`v3.5.5`) | Mature (`FreeCAD CAM` core); slower release cadence | Actively maintained Rust NURBS | OSGeo flagship (`v2.10.2`) | Industry-standard open EDA tools |
| **7. Security** | Symbolic perturbation prevents self-intersection crashes | Validate cutter radius/mesh bounds | Validate knot monotonicity & degree | Bounded LAS/COPC header reads | Isolated subprocesses with timeouts |
| **8. Performance Evidence** | 10x–100x faster & watertight vs naive BSP Booleans | Validated CNC waterline/clearing accuracy | Fast pure-Rust NURBS eval for CAD previews | Streams multi-million-point LAZ/COPC tiles cleanly | Enables real SPICE/HDL verification beyond `eda-pcb` Gerber export |
| **9. Integration Complexity** | Low (`manifoldc.h` `-sys` wrapper) | Medium (thin C-ABI DLL shim or isolated CLI) | Low (Rust crate) | Low (isolated `pdal.exe` CLI) | Low (isolated CLI runner) |
| **10. Estimated Effort Avoided** | *Estimate:* 12–18 eng-months | *Estimate:* 6–12 eng-months | *Estimate:* 4–6 eng-months | *Estimate:* 8–14 eng-months | *Estimate:* 36+ eng-months |
| **11. Storage Requirements** | ~10–25 MB prebuilt DLL/headers | ~15–30 MB prebuilt DLL | < 5 MB vendored crates | ~40–80 MB conda-forge pkg | ~50–120 MB external CLI tools |
| **12. Recommended Strategy** | **`wrap C-ABI`** | **`wrap C-ABI`** (dynamic LGPL) | **`integrate`** | **`external isolated CLI`** | **`external isolated CLI`** |
| **13. Stage 5 Status** | Verified remotely | Verified remotely | Verified remotely | Verified remotely | Verified remotely |

| Field | `TA-ENG-06`: KiCad (GPL Negative Control) |
|---|---|
| **1. Source & Version** | `kicad.org` `v10.0.8` |
| **2. License & Obligations** | `GPL-3.0`; **FORBIDDEN to link, vendor, or embed per ADR 0003** |
| **3. Capabilities** | Full EDA PCB schematic/layout/Gerber/STEP suite |
| **4. Architecture** | C++ wxWidgets desktop application |
| **5. Dependencies** | N/A (rejected) |
| **6. Maturity / Maintenance** | Mature, license-incompatible (`GPL-3.0`) |
| **7. Security** | N/A (rejected) |
| **8. Performance Evidence** | N/A (use online/non-bundled fab DRC checks instead) |
| **9. Integration Complexity** | N/A (forbidden) |
| **10. Estimated Effort Avoided** | *Estimate:* 0 (disallowed) |
| **11. Storage Requirements** | 0 B |
| **12. Recommended Strategy** | **`reject`** |
| **13. Stage 5 Status** | Verified remotely (REJECTED under ZERO-GPL) |

---

### Domain 5: Game & App Dev

| Field | `TA-GAME-01`: hecs / bevy_ecs | `TA-GAME-02`: Recast / rerecast | `TA-GAME-03`: Kira (tesselode/kira) | `TA-GAME-04`: Taffy |
|---|---|---|---|---|
| **1. Source & Version** | `Ralith/hecs` / `bevyengine/bevy` (`bevy_ecs`) | `recastnavigation/recastnavigation` / `janhohenheim/rerecast` | `tesselode/kira` | `DioxusLabs/taffy` |
| **2. License & Obligations** | `MIT OR Apache-2.0`; retain notices | Recast: `Zlib`; `rerecast`: `MIT OR Apache-2.0` | `MIT OR Apache-2.0`; retain notices | `MIT`; retain notice |
| **3. Capabilities** | Archetype SoA ECS + parallel query iteration | Automatic voxel navmesh + Detour pathfinding/crowds | Lock-free game audio clocks, tweens, modulators, spatial DSP | Pure-Rust Flexbox, CSS Grid, and Block UI layout |
| **4. Architecture** | Pure Rust archetype tables | C++ (`recastnavigation`) or pure-Rust (`rerecast`) | Lock-free SPSC ring audio command graph | Pure-Rust slotmap layout tree with dirty cache |
| **5. Dependencies** | `hecs`: ~5 crates; `bevy_ecs`: ~25 crates | `rerecast`: `glam`, `bitflags`; C++: 0 deps | `ringbuf`, optional `cpal`/`symphonia` (disable codecs -> FFmpeg) | `slotmap`, `grid`, `smallvec` |
| **6. Maturity / Maintenance** | Flagship Rust ECS crates | Universal industry navmesh standard | Mature Rust game audio crate | Dioxus/Bevy UI flagship layout engine |
| **7. Security** | Safe public Rust API | Bound voxel grid cell size vs OOM | Pure Rust | Safe Rust; bounded tree traversal |
| **8. Performance Evidence** | Fits 1M-instance 60fps Node 2.4 & RAT-09 SoA locality | Sub-ms runtime path queries | Zero-alloc audio thread callback (`< 10 ms` Node 1.10) | Sub-ms layout pass (fits 20-panel 60fps `editor-shell`) |
| **9. Integration Complexity** | Low (`hecs`) to Medium (`bevy_ecs`) | Low (`rerecast`) | Low-Medium | Low |
| **10. Estimated Effort Avoided** | *Estimate:* 3–6 eng-months | *Estimate:* 4–8 eng-months | *Estimate:* 3–6 eng-months | *Estimate:* 4–7 eng-months |
| **11. Storage Requirements** | < 5 MB (`hecs`) / ~15 MB (`bevy_ecs`) | < 5 MB | ~5–10 MB crates | < 3 MB crates |
| **12. Recommended Strategy** | **`integrate`** | **`integrate`** | **`adapt algorithm`** | **`integrate`** |
| **13. Stage 5 Status** | Verified remotely | Verified remotely | Verified remotely | Verified remotely |

---

### Domain 6: AI-Native Dev

| Field | `TA-AI-01`: tree-sitter | `TA-AI-02`: ONNX Runtime (`ort`) | `TA-AI-03`: USearch | `TA-AI-04`: tower-lsp-server | `TA-AI-05`: llama.cpp (`llama-cpp-2`) |
|---|---|---|---|---|---|
| **1. Source & Version** | `tree-sitter/tree-sitter` `v0.27.2` | `microsoft/onnxruntime` `v1.32.0` / `pykeio/ort` | `unum-cloud/USearch` | `tower-lsp-community/tower-lsp-server` | `ggml-org/llama.cpp` / `llama-cpp-2` `v0.1.161` |
| **2. License & Obligations** | `MIT` (+ MIT language grammars) | `MIT`; retain notices | `Apache-2.0`; retain notice | `MIT OR Apache-2.0`; retain notices | `MIT`; retain notice |
| **3. Capabilities** | Incremental error-recovering CST, S-expr queries, AI structural code chunking | Local CPU (AVX2) + DirectML/CUDA ONNX model inference | Single-file HNSW vector search (`f32`/`f16`/`i8`) + mmap | JSON-RPC LSP server scaffolding (`lsp-types`) | Local CPU/Vulkan/CUDA GGUF LLM inference |
| **4. Architecture** | C99 runtime + safe Rust bindings | C++ runtime DLL + dynamic-load `ort` crate | Header-only C++11 + Rust crate | Rust async trait server (`tower` + `tokio`) | C/C++ `ggml` + `llama-server` CLI or FFI |
| **5. Dependencies** | `cc` build-time C compiler; 0 runtime DLLs | Pinned `onnxruntime.dll` under `shared/native/` | Zero runtime deps | `lsp-types`, `serde_json`, `tokio` | Isolated `llama-server` binary (or Vulkan SDK) |
| **6. Maturity / Maintenance** | Universal AI-IDE parsing standard (`v0.27.2`) | Industry-standard ML runtime (`v1.32.0`) | Actively maintained | Community-maintained `tower-lsp` successor | Premier local LLM runtime |
| **7. Security** | Iterative GLR parser with timeout/cancel hooks | Validate model opset/checksums; pinned Microsoft DLLs | Validates mmap index header/dims | Strict JSON-RPC Content-Length framing | Isolated subprocess with token/RAM caps & no network |
| **8. Performance Evidence** | Sub-ms incremental re-parse on large files (Node 2.10) | DirectML runs across AMD Radeon 8060S & RTX 4050 | Sub-ms ANN search at `< 10%` `f32` RAM | Production Rust LSP scaffolding | Runs on EVO-X3 Vulkan 96 GB unified memory |
| **9. Integration Complexity** | Low-Medium | Medium | Low | Low (or use `lsp-types` alone to avoid `tokio`) | Low (isolated CLI) to Medium (`llama-cpp-2`) |
| **10. Estimated Effort Avoided** | *Estimate:* 8–15 eng-months | *Estimate:* 24+ eng-months | *Estimate:* 3–5 eng-months | *Estimate:* 1–2 eng-months | *Estimate:* 18+ eng-months |
| **11. Storage Requirements** | ~15–30 MB crates | ~80–200 MB DLLs | < 5 MB crates | ~5–15 MB crates | ~30–80 MB binary (excl. weights) |
| **12. Recommended Strategy** | **`integrate`** | **`wrap C-ABI`** | **`integrate`** | **`integrate`** | **`external isolated CLI`** |
| **13. Stage 5 Status** | Verified remotely | Verified remotely | Verified remotely | Verified remotely | Verified remotely |

---

## 4. Section 14: Open-Licensed Artist Character Asset Selection (Wave 5B)

Target acquisition folder for Wave 5B: `scratch/assets/open_human/` (budget `< 100 MB`, strictly `CC0`/`MIT`/`Apache-2.0`/`CC-BY`, zero NC/GPL restrictions).

### Selected Complementary Pair

| Field | Candidate 1 (Primary Rigged + Eye + Blendshapes + Hair): **`AvatarSample_A.vrm`** | Candidate 2 (Photorealistic Skin/Lip/Ear PBR Scan): **`LeePerrySmith.glb`** |
|---|---|---|
| **Exact Download URL** | `https://raw.githubusercontent.com/madjin/vrm-samples/master/vroid/stable/AvatarSample_A.vrm` | `https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/models/gltf/LeePerrySmith/LeePerrySmith.glb` *(+ `Map-COL.jpg`, `Map-SPEC.jpg`, `Infinite-Level_02_Tangent_SmoothUV.jpg`, `Infinite-Level_02_Disp_NoSmoothUV-4096.jpg` in same directory)* |
| **Repository** | `https://github.com/madjin/vrm-samples` (VRoid/Pixiv sample) | `https://github.com/mrdoob/three.js/tree/dev/examples/models/gltf/LeePerrySmith` |
| **SPDX License** | **`CC0-1.0`** (Public Domain — zero attribution, commercial, and redistribution restrictions) | **`CC-BY-3.0`** (Attribution required: *Lee Perry-Smith / Infinite-Realities*; zero NC/GPL restrictions) |
| **Format & File Size** | `.vrm` (standard binary glTF 2.0 `.glb` container + VRM metadata), ~10–20 MB (`< 100 MB`) | `.glb` (~400 KB) + external JPG PBR maps (~5–15 MB total, `< 100 MB`) |
| **Polycount & Textures** | ~15,000–30,000 triangles; embedded PBR/stylized skin, iris, hair, and garment textures | ~17,700 triangles / ~9,280 vertices; 2048x2048 Color/Specular/Tangent-Normal + 4096x4096 Displacement |
| **Anatomy & Features** | Separate eye/iris/sclera/eyelash meshes, eye `lookAt` bones, articulated mouth/lip topology, hair cards with `VRMSpringBone` physics, full facial blendshapes (visemes + blink + expressions) | High-resolution photorealistic human head scan with anatomical lip, nostril, eyelid, and ear loops + 4K skin displacement/normal detail (single static mesh bust; no separate eye submeshes or blendshapes) |
| **Wave 5B Role** | Primary `.glb`/`.vrm` humanoid ingestion, eye-gaze, facial blendshapes, and hair-card grooming benchmark for `core/scene` + `character-assets` | Photorealistic skin PBR / SSS / normal & displacement benchmark for `domains/render/path-tracer` & `render` |

### Rejected / Flagged Character Candidates (License Hygiene)
- **`met4citizen/TalkingHead` `brunette.glb`** (`Ready Player Me`): **REJECTED** — `CC-BY-NC-4.0` non-commercial restriction.
- **USC ICT `DigitalEmily2`**: **REJECTED** — research/educational/non-commercial license.
- **`mrdoob/three.js` `facecap.glb`** (`Bannaflak Face Cap`): **SKIPPED** — bundled as `"model by Face Cap"` without an explicit unambiguous `CC0`/`CC-BY` SPDX grant in the repo.

---

## 5. Independent Computational Research Campaigns & Persistent Read-Only Discovery Spec (Stage 6 Acquisition Queue)

> **Policy:** Broadsword maintains strictly **read-only** access to external computational research repositories (`C:\Users\setup\Desktop\LL`, remote research mirrors, or EVO-X3 endpoints). Discoveries are quarantined as `UNVERIFIED_DISCOVERY` and are **never automatically adopted** until independently evaluated against actual Broadsword/Forge workloads via the 10-stage acquisition pipeline after Stage 5 closes.

### 5.1 Registered Research Campaigns (`4` Campaigns)

| Campaign ID | Scope & Observed State (2026-12-10) | Provenance & Artifacts Observed | Inheritance / Candidate Packages | Caveats & Stage 6 Evaluation Priority |
|---|---|---|---|---|
| **`RC-WARTHOG-A10II`** (**WARTHOG A10-II**) | **Completed (`50/50` rounds, `R1..R50`, 5 epochs)**; Track A `7/7` suites PASS (`87.67s`, `186.88 J`), Track B `W10` `162/176` (`$0.00`). Local read-only repo inspected via `git --no-optional-locks`. | Local read-only mirror at `C:\Users\setup\Desktop\LL` (`master` @ `93aa30c`, decennial tags `bucket-r10`..`bucket-r50`, `a10_ii_summary.json`, `broadsword_inheritance_a10_ii.json`, `a10_ii_epoch_assessments.json`, `EVOLUTION_LEDGER.jsonl`). | **6 Inheritance Packages (`BS-INHERIT-A10II-01..06`, `0` Broadsword edits):** (1) SoA CSR + Salsa early-cutoff + Elias-Fano + 32-way persistent HAMT (`5.635x` over Vec clone @ 256 branches); (2) Strymonas L1 stack-tile fusion + Pluto polyhedral + Zen4/4c morsels; (3) Win64 W^X Copy-and-Patch (`~35 us`) + 69-LOC PCC + pooled WASM sandbox; (4) Roofline CPU/CUDA/OpenCL + Carson-Higham certified FP32/64 (`1.87x`) + TACO; (5) Arrow C Data zero-copy + `SlotEpochFence`; (6) WIT frontier contracts + Z3 outcome solver. | `nodegraph` SoA CSR + Salsa cutoff & `compositor` L1 tile fusion already assimilated in Stage 5 (`W5C-01..04`). External `gpt-6.2-astra` verdict was `PASS_WITH_CAVEATS`: (a) `BS-INHERIT-A10II-05` `SlotEpochFence` conflicts with LL A8's earlier retirement of `SlotEpoch` vs SPSC rings — benchmark head-to-head before adopting; (b) `RAT-08` Elias-Fano pays `4x-9x` decode tax inside 8 MB L3; (c) `RAT-12` Pluto regressed `0.391x` on small L1/L2 grids; (d) `RAT-05` Win64 W^X JIT has W^X/cross-platform portability risks; (e) `gpt-6.2-sol` regressed `22/24 -> 16/24` on `LLA-R50` `AlienFlow` (`6x F10`). |
| **`RC-LAZARUS-I`** (**LAZARUS**) | **Completed external campaign** investigating previously rejected historical architectures to identify salvageable mechanisms vs structural dead-ends. Status: **`REGISTERED_EXTERNAL_AWAITING_ENDPOINT`** (not mounted on this laptop's local filesystem). | User notification `2026-12-10`; source repo/endpoint to be configured via `[research_sources]` once mounted/mirrored. | Salvage audit of historically rejected/demoted architectures (`UNVERIFIED_DISCOVERY` until manifest & reproducers arrive). | **Strict anti-resurrection quarantine:** Historically killed LL designs (`ll_sexpr` syntax, bespoke unsafe alias/bounds compiler TCBs, flat `V>=256` binary heads) remain blocked unless independent reproducers isolate a genuinely sound mechanism. |
| **`RC-LAZARUS-II`** (**LAZARUS II — The Crucible**) | **Completed/expanded external campaign** extending computational architectural research across adversarial/resilience crucibles. Status: **`REGISTERED_EXTERNAL_AWAITING_ENDPOINT`** (not mounted on this laptop's local filesystem). | User notification `2026-12-10`; await read-only manifest sync into configured discovery endpoint. | Expanded architectural synthesis & stress-tested candidates (`UNVERIFIED_DISCOVERY`). | Must pass Broadsword Forge workload benchmarks + negative probe verification before Stage 6+ integration. |
| **`RC-TEMPER-INFERNO`** (**TEMPER — The Inferno**) | **Active / underway external campaign:** targeting `666` evolutionary rounds with `297` starting candidates, dedicated architectural development, and controlled mutations. Status: **`REGISTERED_EXTERNAL_IN_PROGRESS`** (not mounted on this laptop; do NOT interrupt execution). | User notification `2026-12-10`; configure read-only discovery watch on milestone tags/inheritance bundles without polling hot run dirs. | Future evolutionary candidates / inheritance bundles (`UNVERIFIED_DISCOVERY` once published at checkpoint boundaries). | **Never interrupt active evolutionary runs or read unsealed mid-round scratch files.** Only ingest sealed milestone checkpoints (round-tagged summaries + inheritance packages) for Stage 6+ Forge evaluation. |

### 5.2 Persistent Read-Only Research Discovery Mechanism (Stage 6 Specification)

To eliminate manual notification between research campaigns without coupling Broadsword to any external research repo or unverified results, Stage 6 introduces a lightweight, read-only discovery watcher (`scripts/research_discovery.py` configured via `broadsword.toml` `[research_sources]` and/or `BROADSWORD_RESEARCH_SOURCES` env var):

1. **Portable, Non-Blocking Source Registry:** Avoids hardcoded absolute machine paths in source/config. Supports local read-only checkouts, optional SMB shares (e.g., EVO-X3 when mounted), or explicit offline skip with clean diagnostic status (`OFFLINE` / `REACHABLE`) when an endpoint is unavailable.
2. **Zero-Mutation Read-Only Access:** Inspects external repos strictly via read-only OS file opens and `git --no-optional-locks` (zero writes, zero `.git/index.lock` acquisition, zero script execution inside research workspaces, zero copying of large raw trees/weights).
3. **Checkpoint-Only Cursor & Hash Tracking:** Watches stable milestone index files (`RESEARCH_INDEX.md`, `RESEARCH_INHERITANCE.md`, `MECHANISM_INVENTORY.json`, `broadsword_inheritance_*.json`, `*_summary.json`, `EVOLUTION_LEDGER.jsonl`, and Git tags/HEAD) and compares `(git_head_sha, manifest_sha256, max_round)` against the persisted cursor in `docs/tech_acquisition_registry.json`. Never reads or ingests in-flight unsealed round scratch files while a campaign (such as TEMPER) is actively mutating them.
4. **Mandatory `UNVERIFIED_DISCOVERY` Quarantine:** Newly detected packages or mechanisms are appended solely as `status: "UNVERIFIED_DISCOVERY"` queue entries recording source commit/tag, claimed ablations, license notes, and caveats. They **cannot** modify Forge code or auto-promote into `broadsword.toml`/`Cargo.toml` until a Stage 6+ engineer/verifier puts each candidate through the 10-stage external technology acquisition pipeline on real Forge workloads (`nodegraph`, `compositor`, `raster`, `fem`, `soft-body`, `path-tracer`, `crash-sim`, `desktop-studio`).
