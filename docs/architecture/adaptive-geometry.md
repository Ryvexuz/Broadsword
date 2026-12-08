# General-Purpose Adaptive Geometry Architecture (`core/adaptive-geom`)

**Status:** Proposed architecture study (2026-12-06) synthesizing **Unreal Engine Nanite** (UE 5.0–5.7 cluster DAG + Visibility Buffer + Nanite Voxels/Assemblies) and **Chlorophyll Engine** (Toni Macaroni's continuous foliage/voxel far-field + hybrid SS/voxel GI pipeline) for **Broadsword** under **ADR 0004**.

---

## 1. Reference Architecture Analysis

### 1.1 Unreal Engine Nanite (UE 5.0–5.7)
Nanite replaces per-mesh discrete LODs and traditional hardware draw-call loops with a GPU-driven virtualized micropolygon pipeline:
- **128-Triangle Cluster DAG:** Source meshes are partitioned into cache-friendly clusters (~128 triangles per cluster) paired into a bottom-up Directed Acyclic Graph (DAG). Simplification merges clusters in groups (typically 2–4 clusters) while locking shared group boundary edges so sibling cuts stay crack-free.
- **Continuous Screen-Space Cut:** Compute shaders traverse the DAG per frame, selecting a wavefront cut where parent error exceeds the pixel-scale tolerance (target ~1 triangle per screen pixel) while child error stays below it—eliminating LOD popping.
- **Two-Pass HZB GPU Culling:**
  1. Main pass tests instance and cluster bounds against frustum, sub-pixel area, and the previous frame's Hierarchical Z-Buffer (HZB).
  2. Post pass builds an updated HZB from pass-1 depth and re-tests newly disoccluded clusters in a single frame.
- **Hybrid Rasterizer → 64-Bit Visibility Buffer:** Micro-triangles suffer 2×2 quad over-shading on hardware rasterizers. Nanite routes large triangles to hardware rasterization and sub/few-pixel micro-triangles to a compute software rasterizer (`InterlockedMax` packing `[depth | cluster_id | tri_id]` / `[depth | vis_id]` into a 64-bit `R64_UINT` / dual `R32` Visibility Buffer).
- **Decoupled Material Evaluation:** Material evaluation runs strictly **once per surviving visible pixel** via programmable material classification bins/compute passes, avoiding shading overdraw on overlapping geometry.
- **UE 5.6 / 5.7 Extensions — Nanite Voxels & Assemblies:**
  - *Nanite Voxels* solves foliage/needle/grass alpha-card overdraw by transitioning distant/sub-pixel thin geometry from explicit triangle clusters into anisotropic volumetric voxel bricks evaluated with conservative pixel occupancy instead of thin overlapping slivers.
  - *Nanite Assemblies* batches hierarchical multi-part assemblies (modular architecture, instanced branch/trunk parts) so hierarchical culling and cluster streaming share instance transforms cleanly.

### 1.2 Chlorophyll Engine (Toni Macaroni)
Chlorophyll Engine demonstrates smooth high-frame-rate rendering of ~10M dense trees across ~15 km² on modest consumer GPUs without hardware ray tracing cores by specializing geometry representation by screen scale:
- **Continuous Detail Without Billboard Impostors:** Eliminates harsh 2D card cross-fades by smoothly scaling detail along camera distance so silhouettes and canopy gaps remain consistent into the horizon.
- **Polygon Mid-Field → Volumetric Voxel Far-Field:** Rather than pushing millions of needle/leaf triangles through triangle rasterizers at distance, sub-pixel foliage blocks transition into compact 3D **voxel bricks** storing directional opacity, albedo, and normal/coverage moments.
- **Instance-Free Ultra-Far Horizon Proxies:** Far-horizon terrain/forest bands collapse per-tree instance transforms into spatial cell/tile proxies with negligible per-object buffer overhead.
- **Hybrid Screen-Space + Voxel Global Illumination:** Combines short-range screen-space AO/GI with multi-bounce coarse voxel cone/radiance propagation in world/clipmap grids—producing deep forest canopy bounced light and soft shadowing without hardware RT BVH traversal.

### 1.3 Synthesis: Why Both Together Matter for Broadsword
| Mechanism | Handles Solid Surfaces / CAD / Sculpt | Handles Foliage / Porous / Dense Sets | Handles Mutable / Deforming Meshes |
| --- | --- | --- | --- |
| Cluster DAG + VisBuffer (Nanite) | Optimal (~1 tri/px, 0 overdraw) | Struggles on thin/alpha needles | Needs local refit / chunking |
| Sparse Voxel Brick LOD + GI (Chlorophyll / UE 5.7) | Lossy up close, great far-field GI | Optimal (0 alpha overdraw, cheap canopy GI) | Fast clipmap/brick injection |
| Chunked Spatial Grid (`32×32`, `sculpt` Node `3.7`) | Works up to 5M+ tris today | N/A | O(dirty chunks) updates (`7.15 ms` @ 5M tris) |

Combining **Cluster DAGs** for close/solid detail, **Anisotropic Voxel Bricks** for sub-pixel/porous/far-field detail + cheap GI, and **Chunk-Scoped Refit** for dynamic authoring gives Broadsword a single geometry backbone spanning **Rendering (`2.5`/`3.5`)**, **Sculpting (`3.7`)**, **CAD B-rep (`3.10`)**, **Simulation/Crash (`3.2`)**, and **Games (`4.1`/`4.2`)**.

---

## 2. Proposed Broadsword Crate: `core/adaptive-geom` (ADR 0004)

Under ADR 0004, geometry representations belong in **`projects/forge/core/adaptive-geom/`**:
- `core/* -> core/*` (depends only on `mesh-kernel`, `scene`, and optionally `numerics`; **zero** `wgpu` or windowing dependencies in the core representation).
- Consumer crates in `groups/render/*`, `groups/model/*`, `groups/cad/*`, `groups/game/*`, `groups/geo/*`, plus standalone `projects/render`, consume the packed CPU/GPU-ready buffers via clean traits and bytes.

```
         CAD B-rep (3.10)        Sculpt 32x32 Chunks (3.7)        Crash-Sim / Soft-Body (3.2)
                 \                          |                               /
                  v                         v                              v
           +----------------------------------------------------------------------+
           |             core/adaptive-geom (std + core/* only)                   |
           |  1. Quantized Cluster (<=128 tris, 16-bit local verts, sphere/cone)  |
           |  2. Lock-Boundary DAG Levels (continuous screen-error cut)           |
           |  3. Sparse Voxel Brick LOD (4^3 / 8^3 directional coverage/albedo)   |
           |  4. Chunk Dirty-Bit Refit & Page Eviction API                        |
           +----------------------------------------------------------------------+
                  |                                                |
                  v                                                v
     Renderers (2.5 VisBuffer, 4.1 Game)             Path Tracer (3.5 BVH Leaf Clusters)
```

### 2.1 Core Data Layout (Zero Pointer Chasing, Upload-Ready)
1. **Cluster Page (`ClusterGroup` / `Cluster`):**
   - Up to `128` triangles and `64–128` vertices per cluster.
   - Local positions quantized relative to cluster origin/precision exponent (`[u16; 3]` or packed bit-stream in GPU storage buffers), normals in octahedral `u16×2`.
   - Bounding sphere `(center, radius)`, bounding AABB, backface cone `(axis, cos_half_angle)`, and DAG error metrics `(parent_error, cluster_error)`.
2. **DAG Edge Lock & Refit Metadata:**
   - Static assets build full bottom-up DAGs offline/on-import.
   - Dynamic assets (`sculpt` `3.7`, `crash-sim` `3.2`) pin leaf clusters inside existing **`32×32` spatial chunks** (`groups/model/sculpting/src/mesh.rs`), recomputing only dirty leaf cluster AABBs/cones and dirty chunk vertex pages without touching global DAG topology (`upload_dirty_spans`).
3. **Anisotropic Voxel Brick (`VoxelBrickLod`):**
   - Used once a cluster group's projected sphere/extent drops below configurable triangle-vs-voxel cross-over (`~1.5 px` per leaf average edge or foliage flag enabled).
   - Stores compact `4×4×4` bitmask/opacity-6-direction bricks + base color + roughness + emissive, feeding both far-field splat/raymarch and Chlorophyll-style coarse clipmap GI without hardware RT cores.

### 2.2 `wgpu` Execution Pipeline (`projects/render` / GPU Consumers)
1. **Pass 1 — Instance & Cluster DAG Walk (Compute):** Evaluates projected screen error `e_px = (error * proj_scale) / dist`; emits visible cluster indices (`< 128` tris each) separated into two indirect queues: `hw_clusters` (larger screen triangles) and `sw_clusters` (micro-triangles `< 16 px` area). Also emits `voxel_bricks` where leaf clusters transition past the voxel threshold.
2. **Pass 2 — Two-Pass HZB Culling:** Frustum + backface-cone + previous-frame HZB occlusion check; builds current HZB mip pyramid after pass 1 and disoccludes newly visible clusters.
3. **Pass 3 — Hybrid VisBuffer Rasterization (`64-bit`):**
   - Note on `wgpu` portability: strict WGSL core does not universally expose `u64` image atomics everywhere without `SHADER_INT64_ATOMIC_MIN_MAX`; on adapters lacking 64-bit storage atomics, fall back cleanly to packed `(depth_u32 << 32)` split via compute atomic max on `atomic<u32>` tile-local shared memory (`16×16` workgroup tile buffer in LDS -> atomic/single write to VisBuffer), guaranteeing Vulkan/DX12 parity (`1.2`).
4. **Pass 4 — Deferred Material + Hybrid Voxel GI:** Evaluates PBR BRDF + directional/IBL + clipmap voxel GI strictly **once per winning VisBuffer pixel**, reading cluster vertex attributes analytically (with finite-difference screen-space derivatives `ddx`/`ddy` for mip selection).

---

## 3. Phased Adoption Roadmap Inside Broadsword

| Phase | Scope | Target Crates / Nodes | Done Criteria |
| --- | --- | --- | --- |
| **AG-1** | Quantized `Cluster` builder + locked-edge DAG simplifier + CPU cut selector | `core/adaptive-geom`, `core/mesh-kernel`, `core/scene` | 10M-tri mesh builds crack-free DAG; any camera cut stays watertight with `<= target_err_px` |
| **AG-2** | Workgroup compute VisBuffer SW/HW rasterizer + two-pass HZB culling on `wgpu` | `projects/render` (`2.5`), `groups/shell/gpu` (`1.2`) | Renders `>= 10M` source triangles inside `16.7 ms` frame budget on RTX 4050 (`<= 1 px` error vs HW reference) |
| **AG-3** | `VoxelBrickLod` far-field transition + clipmap SS/voxel GI | `core/adaptive-geom`, `groups/render/*`, `groups/game/*` | Dense 100k–1M tree foliage scene avoids alpha overdraw stalls; voxel GI matches reference bounce direction |
| **AG-4** | Mutable `32×32` chunk cluster refit + CAD B-rep direct cluster tessellation | `sculpt` (`3.7`), `brep-kernel` (`3.10`), `crash-sim` (`3.2`) | 5M+ sculpted mesh streams via VisBuffer with `<= 16.7 ms` stroke+render p95 |

---

## 4. Implemented Foundation (2026-12-06)

The initial end-to-end adaptive geometry stack is implemented and verified under ADR 0004 (`forge` workspace `55 crates, 0 violations`, workspace `clippy --all-targets -- -D warnings` `0` warnings):

1. **`core/adaptive-geom` (`projects/forge@78207b9`):** `std`-only core implementing 16-bit local vertex quantization + octahedral normals (`quant.rs`), `<= 128`-triangle spatial clusters + procedural terrain/icosphere/canopy builders (`cluster.rs`), boundary-locked bottom-up DAG + continuous screen-space cut selector (`dag.rs`), `4×4×4` anisotropic `VoxelBrickLod` + coarse `VoxelGiGrid` multi-bounce clipmap (`voxel.rs`), and `32×32` spatial `MutableClusterGrid` (`mutable.rs`).
   - Verified: `cargo test --offline -p adaptive-geom` (`7/7` passed); `adaptive_bench` (`source_tris=262144 near_tris=113910 mid_sw_tris=130740 far_voxels=396 gi_avg=0.0355 refit_clusters=2 refit_us=55.2 full_rebuild_ms=1068.95`, negative control `--inject-fault` exits `1`).
2. **`groups/render/adaptive-render` (`projects/forge@96aaf41`):** `wgpu` compute Visibility Buffer (`shaders/visbuffer.wgsl`, `src/lib.rs`) using portable WGSL `atomicMax` visibility rasterization + 2-pass large-cut fallback, `4×4×4` voxel DDA traversal, and `VoxelGiGrid` single-pass deferred shading (`Shaded`, `ClusterIds`, `VoxelBricks`, `GiRadiance`).
   - Verified: `cargo test --offline -p adaptive-render` (`3/3` passed); `visbuffer_bench` at `1280×720` (`source_tris=2065536 active_tris=1054084 voxel_bricks=3338 frames=60 p95_ms=6.271 backend=Vulkan:NVIDIA_GeForce_RTX_4050_Laptop_GPU`, `--budget-p95-ms 0.001` exits `1`).
3. **`groups/shell/desktop-studio` (`projects/forge@02086b1`):** Live integration inside `broadsword-studio` with interactive `G` (adaptive toggle), `V` (Lit+GI / ClusterIDs / VoxelFarField visualization cycle), `+`/`-`/mouse wheel camera zoom triggering near→mid→far DAG cuts, and HUD telemetry.
   - Verified: `cargo test --offline -p desktop-studio` (`5/5` passed); `--smoke-frames 18` (`broadsword_studio: ok frames=18 studios=9 distinct_hashes=18 core_copies=0 adaptive_tris=8192 far_voxels=56 window=win32`, `--corrupt-studio` exits `1`).

---

## 5. GPU-Driven Pipeline & World Authoring Extensions (`AG-5` – `AG-7`, 2026-12-07)

Building on Section 4, Broadsword now executes a full Nanite + Chlorophyll GPU-driven loop inside `groups/render/adaptive-render` without intermediate CPU readbacks:

1. **`AG-5` Two-Pass Reverse-Z + Conservative Hi-Z Pyramid (`projects/forge@81e8073`):**
   - `shaders/cull_hiz.wgsl` constructs a conservative min-depth mip pyramid (`hiz_build_mip0`, `hiz_downsample`) directly from the Visibility Buffer and culls cluster AABBs against frustum planes and cached Hi-Z texels.
2. **`AG-6` Parallel Lock-Free GPU Cluster DAG Cut (`projects/forge@55e1988`, `projects/forge@f17c561`):**
   - `shaders/dag_cut.wgsl` (`select_dag_cut`) evaluates `child_ok && parent_split` per cluster in parallel on GPU, applying frustum, normal-cone backface, subpixel, and Hi-Z tests before routing into HW tris, SW tris, or `4×4×4` `VoxelBrickLod`.
3. **`AG-7` Zero-Readback GPU Indirect Compaction & Two-Pass HZB Disocclusion (`projects/forge@bbf8256`):**
   - `shaders/dag_compact.wgsl` + indirect entry points in `shaders/visbuffer.wgsl` encode Pass 1 (`dag_cut_compact_pass1` -> `build_indirect_pass1` -> Depth/ID raster), mid-frame Hi-Z rebuild, and Pass 2 (`dag_cut_compact_pass2` -> `build_indirect_pass2` -> disoccluded Depth/ID raster) inside one `CommandEncoder` submission before Final Hi-Z + Visibility Buffer shading.
   - Verified `adaptive-render` `8/8` on Vulkan RTX 4050 (`7.05s`) and DX12 WARP (`5.67s`), including same-frame disocclusion parity (`gpu_driven_two_pass_recovers_disoccluded_geometry_same_frame`).
   - Verified `visbuffer_bench` (`2,065,536` source tris @ `1280×720` on Vulkan RTX 4050): `p95_ms=6.399`, `hiz_build_ms=0.843`, `gpu_cut_ms=0.738`, `gpu_driven_ms=3.542`, `hiz_cull=vis:10321/frustum:30/occ:934`.
4. **DEM / OBJ World Pipeline (`projects/forge@462bdb2`):**
   - `SourceMesh::from_heightfield`, `SourceMesh::from_obj_str`/`from_obj_path`, ESRI ASCII DEM ↔ `BSLEVEL 1` heightfields (`gis-core`, `live-link`), `broadsword-studio` interactive entity picking/`Shift+Drag` move/Undo/Redo/PIE + `--level <path>`, and `broadsword-game --level <path>` mtime live hot-reload.

---

## 6. Multi-Instance Scene Rendering & Unified 9-Tab Interactive Studio (`AG-8`, 2026-12-07)

1. **`core/adaptive-geom` (`projects/forge@119500f`):**
   - Added zero-duplication `DagScene` / `DagInstance` instanced scene descriptors, `ParametricSolidKind` (`FilletedBracket`, `FlangedPlate`, `ChamferedBlock`), and `BiomePropKind` (`AlpinePine`, `RedwoodTrunkCanopy`, `BasaltPillar`).
2. **`groups/render/adaptive-render` & `groups/shell/gpu::visbuffer` (`projects/forge@7f56429`, `projects/forge@753b5ed`):**
   - Added `GpuInstance` (`176B`), `upload_instanced_scene`, `render_instanced_two_pass`, `dag_meta_buf` partial dirty-cluster refit + Hi-Z invalidation, and `visbuffer_bench --instanced-10m`.
   - Verified `visbuffer_bench --instanced-10m` (`127,280` unique tris, `849` instances = `11,232,968` instanced tris @ `1280×720` on Vulkan RTX 4050): `active_tris=3,930,975`, `p95_ms=7.287`, `gpu_driven_ms=5.417`; `--budget-p95-ms 0.001` exits `1`.
3. **Real-Time Win32 Audio + 9/9 Interactive Studio Panels (`broadsword-studio`, `broadsword-game`):**
   - Shared zero-dependency Win32 `winmm` (`waveOut`) quad-buffered PCM16 audio output (`core/live-link/src/audio_out.rs`) wired into interactive `broadsword-game` (`M` mute toggle + `SFX` HUD badge) and `broadsword-studio` Audio pattern playback.
   - Interactive UI panels and live state engines across all Studio modes: 3D Adaptive Sculpt/Level/PIE (`Dcc`), Parametric CAD + STEP + VisBuffer (`Cad`), DEM + `BSLEVEL` Terrain (`Geo`), 64×64 Paint + `AssetDb` (`ImageTexture`), Self-Host In-Place Code Editor + `Ctrl+S` Save + `cargo test` (`DevSelfHost`), 16×4 Step Sequencer + WAV (`Audio`), NLE Timeline + EDL Export (`Media`), 2-Layer PCB Trace Router + DRC + RS-274X Gerber/Excellon Export (`Eda`), and Analytical Beam/Truss FEM Solver (`SimAnalysis`).

---

## 7. Live GPU Albedo Sampling & Dynamic Sun/Biome GI (`AG-9`, `projects/forge@04b5b1c`, 2026-12-08)

1. **`groups/shell/gpu::visbuffer` (`projects/forge@04b5b1c`):**
   - **Zero-extra-storage-buffer `albedo_tex` binding:** `bgl_frame (1) + bgl_scene (5) + bgl_output (2)` already sits at `wgpu`'s portable `8`-storage-buffer limit across Vulkan and DX12 WARP. Live GPU texture sampling therefore binds an `Rgba8Unorm` 2D texture at `@group(3) @binding(2)` (`wgpu::BindingType::Texture`, zero storage buffer cost) with a default `1×1` white fallback (`[255, 255, 255, 255]`).
   - **Bilinear `textureLoad` shading in `shaders/visbuffer.wgsl`:** Compute shade pass maps surface positions into normalized `(u, v)` coordinates and performs clamped bilinear `textureLoad` without requiring non-filterable sampler bindings; `set_albedo_texture_rgba8(width, height, rgba, world_half_extent, blend_weight)` and `clear_albedo_texture()` control live paint-to-3D texture overlays from `broadsword-studio`.
   - **Dynamic sun direction & GI grid upload:** `set_sun_direction(dir)` and `update_gi_grid(&VoxelGiGrid)` update the directional light uniform and `gi_grid` storage buffer in place on both Vulkan and DX12 WARP without re-uploading cluster geometry.
2. **`groups/shell/desktop-studio` Interactive Lighting, Biome & Timeline Integration (`AG-9` + Wave F):**
   - `L` (`HostEvent::CycleSunAngle`) cycles 4 lighting presets (`MORNING`, `NOON`, `GOLDEN`, `SUNSET`), rebuilding multi-bounce `VoxelGiGrid` sky/sun irradiance and updating GPU VisBuffer live.
   - `M` / `GEO_BIOME_BTN` (`HostEvent::CycleBiome`) cycles `Alpine -> Forest -> Volcanic -> Alpine`, re-tinting sculpted terrain geometry vertices, re-propagating biome-matched `VoxelGiGrid` radiance to GPU, and persisting biome metadata through `BSLEVEL 1`.
   - Live `groups/shell/timeline` hosting (`TimelineView` + `UndoStack` + `AnimationDriver` / `AudioDriver` / `VideoDriver`) inside `broadsword-studio` drives articulated hero animation phases (`N` / `Media` scrubbing) and reversible timeline edits (`Ctrl+Z`/`Ctrl+Y`).
