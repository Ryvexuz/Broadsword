# Slice s07-render-sim: Forge domains: render and simulation
Audited commit: forge b72d6b27 / broadsword main. Scope: all 10 crates under `domains/render/` (`adaptive-render`, `path-tracer`, `render`, `studio-render`) and `domains/sim/` (`block-sim`, `cfd`, `fem`, `matrix-lang`, `multiphysics`, `sim-studio`), including source, shaders, tests, examples, and manifests (~192k LOC). Cross-slice overlaps with `core/*`, `platform/*`, and `host/*` were verified directly against the worktree. Number of duplications found: 29.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---|---|---|---|---|---|
| D01 | Compute visibility-buffer renderer & WGSL shaders | 2 | `platform/gpu/src/visbuffer.rs` (`GpuVisBufferRenderer`) | M | med | yes (`platform/gpu`, `host/desktop-studio`) | high |
| D02 | Adaptive meshlet geometry utilities (oct normals, spheres, cones, LOD error) | 2 | Consolidate into `core/adaptive-geom` (adopting `adaptive-render`'s higher-precision algorithms) | M | low | yes (`core/adaptive-geom`, `host/desktop-studio`) | high |
| D03 | CPU path-tracing engines & BVH/accel layers in `path-tracer` | 3 | `Tree` (`tree.rs`/`tree_accel.rs`) + `cpu_rt.rs` (film) & `studio.rs` (lookdev); retire `bvh.rs` | L | med | yes (`platform/gpu`) | high |
| D04 | Joint à-trous image denoisers | 3 | `platform/mediaio/src/denoise.rs` (`JointATrousDenoiser`) | S | low | yes (`platform/mediaio`) | high |
| D05 | sRGB transfer functions (`srgb_to_linear` / `linear_to_srgb`) | 5 | `platform/color/src/linear.rs` (plus shared WGSL include) | S | low | yes (`platform/color`, `platform/mediaio`) | high |
| D06 | Display tone mapping (Khronos PBR Neutral & conflicting ACES fits) | 4 | `platform/color` (OCIO ACES 2.0 + canonical Khronos PBR Neutral) | M | med | yes (`platform/color`, `platform/gpu`) | high |
| D07 | Metallic-roughness GGX / Cook-Torrance PBR BRDF | 5 | Keep CPU/WGSL parity pairs on purpose; align `MIN_ALPHA` & unify `path-tracer` `material.rs` into `studio.rs` | M | med | yes (`platform/gpu`) | med |
| D08 | Halton / Van der Corput radical inverse & TAA sub-pixel jitter | 4 | Consolidate into `path-tracer/src/low_discrepancy.rs` (or `core/foundation`) with consistent arg order | S | low | no (candidate for `core/foundation`) | med |
| D09 | 3D vector, AABB, and ray-AABB intersection types | 6 | `core/foundation/src/{vec.rs, aabb.rs, intersect.rs}` (promote slab-with-normal helper) | M | low | yes (`core/foundation`, `domains/physics/*`) | high |
| D10 | 3D Morton Z-order codes | 2 | `render/src/morton_tile.rs` moved into `core/foundation` (or `core/adaptive-geom`) | S | low | yes (`core/adaptive-geom`) | low |
| D11 | glTF 2.0 loading (`gltf` crate vs in-house `core/scene::gltf`) | 2 | `core/scene/src/gltf.rs` (`import_glb` / `import_gltf_file`) | M | med | yes (`core/scene`, `platform/model-import`) | high |
| D12 | PNG/JPEG image I/O and hand-written PPM P6 encoders | 3 (PNG) + 3 (PPM) | `platform/mediaio` (add streaming PNG + shared PPM helper) | M | low | yes (`platform/mediaio`, `platform/*`) | high |
| D13 | IEEE-754 `f16` (binary16) conversion | 2 | `core/foundation/src/f16.rs` upgraded with `aov_layout.rs`'s RNE subnormal rounding | S | low | yes (`core/foundation`) | med |
| D14 | Golden-image comparison & visual diff harnesses | 4 | One shared `render/tests/common/mod.rs` PPM harness + `mediaio::visual_eval` for perceptual/RMSE metrics | S | low | yes (`platform/mediaio`, `platform/gpu`) | med |
| D15 | `broadsword.toml` inventory config parsers | 7 (2 styles in slice + `foundation`) | `core/foundation/src/flat_toml.rs` | M | low | yes (`core/foundation`, ~15 other domain crates) | high |
| D16 | LTI transfer function, Bode sweep & stability margins in `block-sim` | 3 | `block-sim/src/lti.rs` (absorbing `freq_response.rs`'s bracketed crossover refinement) | M | low | no | high |
| D17 | Routh-Hurwitz stability analysis in `block-sim` | 2 | `block-sim/src/routh_hurwitz.rs` | S | low | no | high |
| D18 | PID controllers (3) & Ziegler-Nichols / Cohen-Coon tuners (2) in `block-sim` | 3 + 2 | `pid_controller.rs` (`Pid`, `PidGains` + `ziegler_nichols::zn_ultimate` merged in) | M | med | no | high |
| D19 | Adaptive Dormand-Prince RK45 & fixed-step RK4 ODE integrators | 3 | Promote `block-sim/src/rk45.rs` to `core/numerics/src/ode.rs`; keep `stream_rk4` specialized or unify | M | med | yes (`core/numerics`) | high |
| D20 | Complex number & univariate polynomial representations | 5 (complex) + 2 (poly) | Shared `Complex` in `core/numerics` and `Poly` promoted from `matrix-lang/src/poly.rs` | M | low | yes (`core/numerics`) | med |
| D21 | 3D principal stress, invariants, von Mises, Tresca & triaxiality in `fem` | 2 (+ 3 von Mises) | Merge `principal_stress.rs` and `stress_analysis.rs` into one canonical stress module | M | med | no | high |
| D22 | Sparse CSR, dense linear solvers & Tet/Tet10 FEM assembly | 3 | `core/numerics/src/{sparse.rs, dense.rs}` + shared FEM tet-assembly helpers in `fem` | L | med | yes (`core/numerics`) | high |
| D23 | 2D staggered MAC Navier-Stokes solvers & Ghia cavity benchmark in `cfd` | 2 | `cfd/src/turbulent.rs` (`TurbulentFlow`) + `cfd/src/ghia.rs` (add centerline samplers to `TurbulentFlow`) | M | med | no | high |
| D24 | Pipe flow regime classification & Darcy friction correlations in `cfd` | 3 | `cfd/src/pipe_friction.rs` (resolve `Re == 4000` conflict; delegate from `dimensionless.rs`) | S | low | no | high |
| D25 | SVG line-plot generators in `matrix-lang` | 2 | `matrix-lang/src/plot.rs` (`Figure::to_svg`) | S | low | no | med |
| D26 | Multithreading & parallelism patterns | 3 | `core/threads::Pool::shared()` (`parallel_for` / `each` / `scope`) | S | low | yes (`core/threads`) | med |
| D27 | Hand-written JSON telemetry builders & string escaping | 3 | `core/foundation/src/json.rs` (`escape_json_string` + structured writer) | S | low | yes (`core/foundation`) | med |
| D28 | Atomic write-and-rename staging helpers | 6 | Shared helper in `core/foundation` (unifying `free_file.rs` + safe atomic replace) | S | low | yes (`core/foundation`) | med |
| D29 | Error-handling styles (`enum *Error` vs `Result<_, String>`) & crate lint config | 2 | Structured domain error enums (`Display + Error`) + `[lints] workspace = true` | M | low | no | med |

---

## Findings

### D01: Compute visibility-buffer renderer & WGSL shaders
- **Job:** GPU compute visibility-buffer rendering of `adaptive-geom` `ClusterDag` / `DagScene` / `VoxelGiGrid` with two-pass Hi-Z occlusion culling and GPU DAG cut compaction.
- **Implementations:**
  - A: `domains/render/adaptive-render/src/lib.rs:271` (`AdaptiveVisRenderer`, 3,770 LOC) + `domains/render/adaptive-render/shaders/{visbuffer,cull_hiz,dag_cut,dag_compact}.wgsl`.
  - B: `platform/gpu/src/visbuffer.rs:362` (`GpuVisBufferRenderer`, 3,303 LOC) + `platform/gpu/shaders/{visbuffer,cull_hiz,dag_cut,dag_compact}.wgsl`.
- **How they differ:** Both define nearly identical constants (`MAX_ACTIVE_TRIS = 262_143`, `MAX_ACTIVE_VOXELS = 262_144`, `CULL_UNIFORM_STRIDE = 512`, `MAX_HIZ_MIPS = 16`), identical GPU structs (`GpuCluster`, `GpuVoxelBrick`, `GpuInstance`, `GpuDagClusterMeta`, `DagCutUniforms`, `CullUniforms`), identical `build_cpu_compatible_frustum_planes` (`adaptive-render/src/lib.rs:3407` vs `platform/gpu/src/visbuffer.rs:3173`), and separate copies of `VisDebugMode` and `GpuDagCutStats`. They have already drifted in behavior, as explicitly documented in `domains/render/adaptive-render/tests/renderer_parity.rs:10-20`: B supports a configurable sun direction, albedo textures, incremental partial cluster updates, and retains the GI grid across edits, whereas A hardcodes sun `[0.55, 0.78, 0.30]`, drops the GI grid on re-upload, and returns an error on unknown `mesh_id` instead of skipping it. Their WGSL shaders (`cull_hiz.wgsl`, `dag_compact.wgsl`, `visbuffer.wgsl`) have diverged in byte size and content. Crucially, `AdaptiveVisRenderer` has **zero production callers** in the entire workspace — every production caller (`host/desktop-studio/src/lib.rs:380`, `host/desktop-studio/src/sculpt.rs:385`) uses `gpu::visbuffer::GpuVisBufferRenderer`.
- **Pros/cons:** A: exposes standalone Hi-Z/cull/cut entry points used only by its own tests/bench (`examples/visbuffer_bench.rs`), lacks incremental updates and albedo support; B: actively maintained production renderer used by `desktop-studio`, supports partial cluster updates, albedo textures, and scene-revision tracking.
- **Recommended winner and why:** `platform/gpu/src/visbuffer.rs` (`GpuVisBufferRenderer`). It is the sole production renderer and strictly more capable; maintaining two ~3.5k-LOC WGSL/Rust visibility-buffer pipelines plus two parity suites (`renderer_parity.rs`, `presentation_parity.rs`) doubles maintenance cost and causes silent drift. Expose any needed standalone cull/cut hooks on `GpuVisBufferRenderer` and delete the duplicate renderer and shaders from `adaptive-render`.
- **Migration effort:** M — migrate `adaptive-render/tests/{visbuffer,instanced_scene}.rs` and `examples/visbuffer_bench.rs` to `GpuVisBufferRenderer`, remove duplicate shaders and `AdaptiveVisRenderer`, and either thin `adaptive-render` into a re-export or dissolve it once D02 moves to `core/adaptive-geom`.
- **Risk:** medium — GPU shader parity and Hi-Z regression tests must stay green across Vulkan/DX12/software adapters during consolidation.
- **Crosses slice boundaries:** yes (`platform/gpu`, `host/desktop-studio`).
- **Replacement-plan overlap:** none (`wgpu` R58 is `keep-for-now`).

### D02: Adaptive meshlet geometry utilities (oct normals, bounding spheres, normal cones, LOD error)
- **Job:** Octahedral unit-normal compression, bounding-sphere construction/merging, meshlet normal-cone backface culling, and screen-space geometric error projection.
- **Implementations:**
  - A: `domains/render/adaptive-render/src/oct_normal.rs:1-185` (`encode`/`decode`/`encode_snorm16`/`decode_snorm16`), `bounding_sphere.rs:1-744` (`minimal` Welzl + `ritter`), `meshlet_cone.rs:1-397` (`build_cone`/`is_backfacing`), `lod_select.rs:1-366` (`projected_error_px`, `LodChain`, `select`, `plan_budget`).
  - B: `core/adaptive-geom/src/quant.rs:155-350` (`encode_oct_normal`, `decode_oct_normal`, `compute_bounding_sphere`, `merge_bounding_spheres`, `compute_normal_cone`, `is_cone_backfacing`) and `core/adaptive-geom/src/dag.rs:582` (`project_error_px`).
- **How they differ:** A's four modules run intermediate math in `f64`, validate inputs fail-closed with typed error enums (`OctError`, `SphereError`, `ConeError`, `LodError`), and offer exact Welzl spheres, conservative apex-backed normal cones, symmetric `snorm16` normals, hysteresis LOD selection, and triangle-budget planning — yet `adaptive-render/src/lib.rs` does not call any of them! Instead, `host/desktop-studio/src/adaptive_render_bridge.rs:33-42` calls A while `core/adaptive-geom/src/{cluster,dag,scene}.rs` and `adaptive-render/tests/presentation_parity.rs:8` call B (which uses `f32`, `[u16; 2]` unsigned octahedral normals, Ritter-only spheres, and simpler normal cones).
- **Pros/cons:** A: mathematically stronger (`f64` intermediate precision, exact Welzl, conservative apex cone culling, budget planner), fail-closed APIs, isolated in a render crate; B: lower-layer (`core`), zero-overhead `f32` representation wired directly into `ClusterDag` quantization and GPU layouts.
- **Recommended winner and why:** Consolidate into `core/adaptive-geom` so there is a single geometry/LOD source of truth in the Core layer: promote A's `f64`-validated Welzl sphere, conservative `NormalCone`, `snorm16` octahedral codec, and `lod_select` policy/budget planner into `core/adaptive-geom` alongside (or backing) B's `f32` cluster builders, and update `host/desktop-studio/src/adaptive_render_bridge.rs` to import them from `adaptive-geom`.
- **Migration effort:** M — move modules and unit tests from `domains/render/adaptive-render` to `core/adaptive-geom`, reconcile octahedral bit packing (`[u16; 2]` vs `OctSnorm16`) where appropriate, and update `desktop-studio`.
- **Risk:** low — pure CPU math modules with comprehensive test suites in both crates.
- **Crosses slice boundaries:** yes (`core/adaptive-geom`, `host/desktop-studio`).
- **Replacement-plan overlap:** RW1 / R21 (`meshopt` replacement relies on `adaptive-geom` LOD pipeline).

### D03: CPU path-tracing engines & BVH/accel layers in `path-tracer`
- **Job:** CPU Monte Carlo path tracing, scene representation, and ray-triangle/hair BVH traversal.
- **Implementations:**
  - A: `domains/render/path-tracer/src/{integrator.rs:307, scene.rs:29, bvh.rs:174, material.rs:9}` — standalone `f64` path tracer with its own binary SAH `Bvh` (`bvh.rs:174`), `Triangle`, `Hit`, `Scene`, `Camera`, `PbrMaterial`, and brute-force reference oracle.
  - B: `domains/render/path-tracer/src/{studio.rs:366,1953, studio_bvh.rs:1-553, camera.rs:12}` — `f64` tiled studio path tracer with `CompactTriangle`, `RichHit`, `RichMaterial`, `StudioScene`, `ThinLensCamera`, hair + SSS, and `StudioBvh` wrapping `crate::tree::Tree`.
  - C: `domains/render/path-tracer/src/{cpu_rt.rs:1200, tree_accel.rs:11, accel.rs:35, usd_rt.rs:87}` — `f32` film/USD CPU path tracer operating on `gpu::compute_rt::RtScene`, `CpuRtAccel`/`TreeAccel` wrapping `crate::tree::Tree`, matching `platform/gpu/shaders/compute_rt.wgsl`.
- **How they differ:** Three separate scene structs (`Scene`, `StudioScene`, `PreparedRtScene`/`RtScene`), three camera structs (`scene::Camera`, `ThinLensCamera`, `gpu::compute_rt::RtCamera`), three hit structs (`bvh::Hit`, `studio_bvh::RichHit`, `accel::CpuRtHit`), three material models, and **two separate BVH builders/traversers** (`bvh.rs` 2-wide `f64` SAH BVH vs `tree.rs`/`tree_build.rs` 8-wide SIMD-oriented BVH with spatial splits, instancing, hair, and refit). Note: `tests/film/embree.rs` is an explicit dev-only benchmark oracle, not a production implementation.
- **Pros/cons:** A: simple self-contained `f64` Cornell/swatch verifier, but its custom binary `Bvh` duplicates `Tree` and adds maintenance surface; B: supports `f64` precision, hair, random-walk SSS, and tiled 32K turnaround rendering (`studio-render`) on top of `Tree`; C: matches GPU `compute_rt` (`RtScene`), supports OpenUSD/GLB instancing and fast `f32` tracing via `TreeAccel`.
- **Recommended winner and why:** Standardize all acceleration on `tree.rs` (`Tree` / `TreeAccel`) and retire `bvh.rs`'s duplicate binary BVH (route `Scene` / `integrator.rs` through `Tree` or fold Cornell/swatch acceptance tests onto `studio.rs` / `cpu_rt.rs`). Keep B (`studio.rs` `f64` hair/SSS tiled tracer) and C (`cpu_rt.rs` `f32` GPU-parity USD tracer) distinct only for as long as `cpu_rt`/GPU lacks hair/SSS, sharing material/camera conversions.
- **Migration effort:** L — replacing `bvh.rs` is M, unifying `integrator.rs` with `studio.rs`/`cpu_rt.rs` touches acceptance tests (`tests/path_tracer.rs`, `examples/acceptance.rs`, `parity.rs`).
- **Risk:** medium — acceptance parity tests check strict RMSE budgets and bit-exact determinism against `integrator.rs`.
- **Crosses slice boundaries:** yes (`platform/gpu` `compute_rt::RtScene`, `domains/render/studio-render`).
- **Replacement-plan overlap:** RW1 / B01 (`embree` removal relies on `TreeAccel`).

### D04: Joint à-trous image denoisers
- **Job:** Edge-aware multi-pass joint cross-bilateral à-trous filtering of noisy radiance guided by normal and albedo AOVs.
- **Implementations:**
  - A: `domains/render/path-tracer/src/denoise.rs:12` (`denoise_atrous` operating on `RenderOutput` in `f64` `Vec3`, 3 passes `step = 1, 2, 4`).
  - B: `domains/render/path-tracer/src/studio.rs:1654` (`denoise_atrous_f32` operating on `&[[f32; 3]]` padded tiles — a near-verbatim copy-paste of A in `f32`).
  - C: `domains/render/path-tracer/src/studio.rs:1977` (`denoise_hdr_joint_atrous`, thin adapter over `platform/mediaio/src/denoise.rs` `JointATrousDenoiser`).
- **How they differ:** A and B hardcode 3 passes (`step = 1, 2, 4`) and a 5-tap B3-spline kernel with squared-Euclidean color/normal/albedo weights; C delegates to `mediaio::denoise::JointATrousDenoiser`, which supports configurable pass counts, variance/temporal hooks, and RGBA32F AOV buffers. Separately, `path-tracer/src/cleaning.rs` (`mediaio::clean_net::Net` / `gpu::clean_net::CleanNet`) and `mediaio::denoise::OidnDenoiser` coexist intentionally during the OIDN replacement transition.
- **Pros/cons:** A & B: avoid `RGBA32F` packing overhead on `[f32; 3]`/`Vec3` buffers but duplicate the entire filter loop and threading logic; C: single shared implementation in `platform/mediaio` tested across crates.
- **Recommended winner and why:** `platform/mediaio/src/denoise.rs` (`JointATrousDenoiser`). Add a zero-copy/3-channel or generic slice entry point in `mediaio::denoise` if tile halo memory matters, and delete `denoise_atrous` and `denoise_atrous_f32` (keeping `denoise.rs::limit_hdr_denoise_residual*` or moving it into `mediaio::denoise` too). Keep `OidnDenoiser` + `clean_net` coexisting on purpose per `REPLACEMENT-PLAN.md` N09.
- **Migration effort:** S — replace the two call sites (`path-tracer/src/studio.rs`, `examples/acceptance.rs`, `tests/path_tracer.rs`) with `JointATrousDenoiser`.
- **Risk:** low — verify `denoise-edge` acceptance RMSE budget in `tests/path_tracer.rs` and `tests/studio_features.rs`.
- **Crosses slice boundaries:** yes (`platform/mediaio`).
- **Replacement-plan overlap:** RW1 / N09 (`oidn` -> `clean_net` coexistence is intentional; the 3 à-trous copies are not).

### D05: sRGB transfer functions (`srgb_to_linear` / `linear_to_srgb`)
- **Job:** IEC 61966-2-1 sRGB EOTF / OETF conversion between linear light and sRGB float / 8-bit display bytes.
- **Implementations:**
  - A: `platform/color/src/linear.rs:10-115` (`srgb_to_linear_f64/f32`, `linear_to_srgb_f64/f32`, LUT-backed `srgb_u8_to_linear_f32`, `linear_to_srgb_u8`) — already delegated to by `domains/render/path-tracer/src/texture.rs:38-46` and `domains/render/path-tracer/src/color_pipeline.rs:180,256,302`.
  - B: `domains/render/render/src/color.rs:7-32` (`srgb_to_linear`, `linear_to_srgb`, `linear_to_srgb_u8`, `srgb_u8_to_linear`) + WGSL mirror at `domains/render/render/shaders/pbr.wgsl:362`.
  - C: `domains/render/path-tracer/src/math.rs:273` (`linear_to_srgb_u8(v: f64)`).
  - D: `domains/render/path-tracer/src/cpu_rt.rs:1156-1172` (`linear_to_srgb_ch`, `linear_to_srgb`).
  - E: `domains/render/path-tracer/examples/cleaning.rs:430,642` calling `platform/mediaio/src/visual_eval.rs:60,70`.
- **How they differ:** Subtle rounding and clamping drift! B rounds with `(s * 255.0 + 0.5).floor()` (half-up), C uses `(enc * 255.0).round()` (ties away from zero, on `f64`), D clamps `x.max(1e-6)` before `powf`, and A uses a verified LUT matching reference across the entire `f32` domain (`platform/color/src/linear.rs:215`). `domains/render/render/Cargo.toml` does not yet depend on `platform/color`.
- **Pros/cons:** A: authoritative, LUT-accelerated, exhaustively tested across `f32` and all 256 `u8` codes; B/C/D/E: fragmented duplicates with inconsistent rounding at 0.5-LSB boundaries.
- **Recommended winner and why:** `platform/color/src/linear.rs` for all CPU Rust code (plus keep the WGSL copy in `pbr.wgsl` aligned by parity test). Add `color` as a dependency of `domains/render/render`, and delegate `path-tracer/src/{math.rs, cpu_rt.rs}` and `examples/cleaning.rs` directly to `color::linear`.
- **Migration effort:** S — swap ~10 call sites and delete duplicate functions.
- **Risk:** low — check whether any `render` golden PPM shifts by 1 LSB at exact 0.5 tie points.
- **Crosses slice boundaries:** yes (`platform/color`, `platform/mediaio`).
- **Replacement-plan overlap:** RW2 (`platform/color` owns verified color conversions).

### D06: Display tone mapping (Khronos PBR Neutral & conflicting ACES fits)
- **Job:** Mapping scene-referred linear HDR RGB radiance into display-referred `[0, 1]` sRGB.
- **Implementations:**
  - A: `domains/render/render/src/color.rs:38-156` (`ToneMap::{KhronosNeutral, Reinhard, AcesFitted}`, `tonemap_khronos`, `tonemap_reinhard`, `tonemap_aces_fitted` — **Narkowicz 2016** scalar polynomial) + `domains/render/render/shaders/pbr.wgsl:343` (`tonemap_khronos`).
  - B: `domains/render/path-tracer/src/studio.rs:267-360` (`ToneMapOp::{Linear, KhronosPbrNeutral, AcesFitted, AgxPunchy}`, `khronos_pbr_neutral_tonemap`, `aces_fitted_tonemap` — **Stephen Hill** sRGB↔AP1 matrix + RRT/ODT curve, `agx_punchy_tonemap`).
  - C: `domains/render/path-tracer/src/cpu_rt.rs:1175` (`aces_filmic` — **Narkowicz 2016** scalar polynomial).
  - D: `domains/render/path-tracer/src/color_pipeline.rs:20-210` (`ColorPipeline::{OcioAces2, Khronos}` — OCIO 2.6.0 ACES 2.0 baked `65^3` Log2Shaper 3D LUT via `platform/color/src/ocio_lut.rs`).
- **How they differ:** Not only is Khronos PBR Neutral implemented 3 times (f32 CPU, f32 WGSL, f64 CPU), **`AcesFitted` implements two completely different curves under the same name**: Narkowicz 2016 per-channel fit in `render/src/color.rs:145` (and `cpu_rt.rs:1175`) vs Stephen Hill's AP1-matrix fit in `path-tracer/src/studio.rs:305` — and neither matches OCIO ACES 2.0 in `color_pipeline.rs`! Also `render/src/color.rs:68` sanitizes `NaN`/`Inf` via `finite_nonneg` while `studio.rs:278` uses `.max(0.0)` (which maps `NaN` to `0.0` in Rust `f64::max` but leaves `+Inf` producing `NaN` in `new_peak / peak`).
- **Pros/cons:** A: NaN/Inf-safe `f32`, matches `pbr.wgsl`; B: richer enum (`AgxPunchy`, `Linear`) and Hill ACES matrix fit; D: true OCIO ACES 2.0 display transform shared with GPU 3D LUTs (`platform/gpu/shaders/compute_tonemap.wgsl`).
- **Recommended winner and why:** Centralize analytical tone mappers (`KhronosPbrNeutral`, `Reinhard`, explicitly named `AcesNarkowicz` vs `AcesHill`, `AgxPunchy`) in `platform/color` alongside `ocio_lut` (OCIO ACES 2.0), with `finite_nonneg` guards everywhere, and have `render`, `path-tracer`, and `studio-render` import from `platform/color`.
- **Migration effort:** M — add tone-map module to `platform/color`, update `render/src/color.rs`, `path-tracer/src/{studio.rs, cpu_rt.rs, color_pipeline.rs}`, and `studio-render/src/lib.rs`.
- **Risk:** medium — visual/golden tests in `render/tests/post.rs`, `path-tracer/tests/ocio_reference.rs`, and `studio-render/tests/studio_render.rs` depend on exact curve formulas, so keep Narkowicz vs Hill distinctly named until callers standardize on OCIO ACES 2.0 or Khronos PBR Neutral.
- **Crosses slice boundaries:** yes (`platform/color`, `platform/gpu`).
- **Replacement-plan overlap:** N04 (`opencolorio` replace-in-house, P2).

### D07: Metallic-roughness GGX / Cook-Torrance PBR BRDF
- **Job:** Evaluating Cook-Torrance GGX specular + Lambert diffuse metallic-roughness BSDF (`D`, height-correlated Smith `V`, Schlick Fresnel `F`).
- **Implementations:**
  - A: `domains/render/render/src/brdf.rs:12-89` (`f32`, `MIN_ALPHA = 1e-4`, CPU).
  - B: `domains/render/render/shaders/pbr.wgsl:93-130` (`f32`, WGSL GPU mirror of A).
  - C: `domains/render/path-tracer/src/material.rs:94-149` (`f64`, `roughness.clamp(0.02, 1.0)^2` -> `min_alpha = 4e-4`, CPU).
  - D: `domains/render/path-tracer/src/studio.rs:727-790` (`f64`, `eval_rich_brdf` adding sheen, clearcoat, anisotropy, transmission).
  - E: `domains/render/path-tracer/src/cpu_rt.rs:232,713` (`f32`, `ggx_d` + `eval_brdf_pdf`, CPU mirror of `platform/gpu/shaders/compute_rt.wgsl`).
- **How they differ:** Five separate implementations of GGX `D` / Smith `V` / Schlick `F`, with subtle parameterization drift (`MIN_ALPHA = 1e-4` in `render` vs `0.02^2 = 4e-4` in `path-tracer/src/material.rs`, different `specular_weight` handling, `f32` vs `f64`).
- **Pros/cons:** Keeping a WGSL copy matched to its CPU counterpart (`brdf.rs`↔`pbr.wgsl`, `cpu_rt.rs`↔`compute_rt.wgsl`) is unavoidable across Rust/WGSL; however, having **three** separate CPU Rust GGX implementations inside `path-tracer` (`material.rs`, `studio.rs`, `cpu_rt.rs`) plus a fourth in `render/src/brdf.rs` invites real-time vs path-tracer material parity drift.
- **Recommended winner and why:** Keep the WGSL shaders paired with their CPU reference engines on purpose, and align the shared core GGX/Smith/Schlick math (`MIN_ALPHA`, `f0`, `c_diff`) into a single parameterized helper (or `platform/materials`), collapsing `path-tracer/src/material.rs` into `studio.rs` / shared BRDF primitives.
- **Migration effort:** M — extract shared `f32`/`f64` GGX primitives and verify swatch parity (`path-tracer/src/parity.rs`, `render/tests/pbr.rs`).
- **Risk:** medium — changing `MIN_ALPHA` or clamping affects glossy specular highlights in parity and furnace tests.
- **Crosses slice boundaries:** yes (`platform/gpu`, `platform/materials`).
- **Replacement-plan overlap:** none.

### D08: Halton / Van der Corput radical inverse & TAA sub-pixel jitter
- **Job:** Base-`b` radical-inverse computation, Halton quasi-Monte Carlo point generation, and centered Halton `(2, 3)` TAA sub-pixel jitter.
- **Implementations:**
  - A: `domains/render/render/src/halton_sequence.rs:94-198` (`radical_inverse(index: u64, base: u32)` via exact `u128` digit extraction + `reverse_bits`, `halton(index, bases)`, `halton_2d`, `jitter_sequence`, `star_discrepancy_1d`).
  - B: `domains/render/render/src/taa.rs:19-40` (`jitter_halton(frame: u32)` and `halton(index: u32, base: u32) -> f32` using iterative floating-point division `f /= b; r += f * ...` — inside the **same crate** as A!).
  - C: `domains/render/render/src/brdf.rs:94-105` (`radical_inverse_vdc(u32) -> f32`, `hammersley` — third copy in the **same crate** as A and B!).
  - D: `domains/render/path-tracer/src/low_discrepancy.rs:126-163` (`radical_inverse(base: u32, index: u64)` — **reversed parameter order compared to A!** — `halton(index, dim)`, plus 2D Sobol, Owen scrambling, `R2`, Cranley-Patterson, 2D star discrepancy).
- **How they differ:** A and D both implement exact `u128` radical inverse + `u64::reverse_bits` for base 2, but swap argument order (`(index, base)` in A vs `(base, index)` in D), disagree on composite bases (A allows composite bases in `radical_inverse`, D rejects composite bases and caps base at `1009`), and duplicate `is_prime` + `ONE_MINUS_EPS` + `INV_TWO_POW_64`. Meanwhile B in `render/src/taa.rs` doesn't even use `render/src/halton_sequence.rs` in the same crate, and C in `render/src/brdf.rs` hand-rolls bit-reversal instead of `u32::reverse_bits()`.
- **Pros/cons:** D is the most complete QMC module (Halton + Sobol + Owen + R2 + Cranley-Patterson); A adds arbitrary prime-base slices, TAA `Jitter` structs, and exact 1D star discrepancy; B and C are strictly inferior legacy helpers.
- **Recommended winner and why:** Unify A and D into one shared QMC/low-discrepancy module (e.g. in `core/foundation` or `path-tracer::low_discrepancy` promoted lower) with one canonical argument order `(index, base)`, and immediately rewrite `render/src/taa.rs` and `render/src/brdf.rs` to call it.
- **Migration effort:** S — unify two ~300-LOC pure-`std` modules and update `taa.rs`, `brdf.rs`, and their tests.
- **Risk:** low — exact mathematical definitions; `taa.rs` precision improves negligibly in `f32`.
- **Crosses slice boundaries:** no today (candidate to live in `core/foundation` so both `render` and `path-tracer` depend on it cleanly).
- **Replacement-plan overlap:** none.

### D09: 3D vector, AABB, and ray-AABB intersection types
- **Job:** 3D `f64` vector math, axis-aligned bounding boxes, rays, and slab ray-AABB intersection.
- **Implementations:**
  - A: `core/foundation/src/{vec.rs, aabb.rs, intersect.rs}` (`Vec3`/`DVec3`, `Aabb3`/`DAabb3`, `Ray`/`DRay`, `ray_aabb`/`dray_aabb`).
  - B: `domains/render/render/src/ray_aabb.rs:21-200` (local `V3`, `Aabb`, `Ray`, `RayError`, closed-box slab intersection returning entry/exit `t` and face normals).
  - C: `domains/render/render/src/frustum.rs:181-235` (local `[f64; 3]` `Aabb`, `Sphere`, `Plane`, `Frustum`, `dot3`/`norm3`).
  - D: `domains/render/path-tracer/src/math.rs:74-230` (`Ray`, `Aabb` wrapping `foundation::aabb::DAabb3` with custom `hit`/`hit_finite`).
  - E: `domains/render/path-tracer/src/light_tree.rs:97-155` (local `[f64; 3]` `Aabb` + local `V3` helpers `dot`/`cross`/`normalize`).
  - F: `domains/render/adaptive-render/src/bounding_sphere.rs:36` (local `V3` struct) + `domains/sim/fem/src/{principal_stress.rs:212-232, stress_analysis.rs:96-118}` (local `[f64; 3]` `dot`/`cross`/`normalize`).
- **How they differ:** Five separate `Aabb` structs in `domains/render/` + `core/foundation`, three custom `V3` structs (`render::ray_aabb::V3`, `adaptive_render::bounding_sphere::V3`, `path_tracer::light_tree::V3`), and multiple slab-intersection implementations with slightly different NaN/grazing/normal semantics (B returns entry/exit `t` and face normal with strict validation; D returns only `Option<f64>` and has a fast `hit_finite` branch). Note also `domains/physics/rigid-body/src/query.rs:228` and `domains/physics/fluids/src/volume.rs:406` outside this slice implement yet more ray-AABB functions.
- **Pros/cons:** A (`foundation`) is already a workspace-wide zero-dependency core crate used by `render/src/math.rs`, `path-tracer/src/math.rs`, and `fem/src/mesh.rs`; B's closed-box slab intersection with entry/exit normals and strict `RayError` validation is cleaner and richer than `foundation::intersect::dray_aabb`.
- **Recommended winner and why:** Standardize on `foundation::vec::DVec3` and `foundation::aabb::DAabb3` everywhere; promote B's validated closed-box slab-with-normal query and D's `hit_finite` fast path onto `foundation::intersect` / `DAabb3`, then delete the local `V3`/`Aabb`/`Ray` redefinitions.
- **Migration effort:** M — type-level refactor across 5 modules and their tests (`render/tests/{ray_aabb,frustum}.rs`, `adaptive-render/tests/bounding_sphere.rs`, `path-tracer/tests/light_tree.rs`).
- **Risk:** low — mostly mechanical type substitution; preserve exact grazing/edge-case tests from `ray_aabb.rs`.
- **Crosses slice boundaries:** yes (`core/foundation`, `domains/physics/rigid-body`, `domains/physics/fluids`, `host/desktop-studio`).
- **Replacement-plan overlap:** none.

### D10: 3D Morton Z-order codes
- **Job:** Bit-interleaving 3D integer coordinates into Morton (Z-order) spatial keys for triangle/cluster sorting and tile binning.
- **Implementations:**
  - A: `domains/render/render/src/morton_tile.rs:82-125` (`morton2_encode/decode`, `morton3_encode/decode` with 21-bit coordinates into `u64`, `MortonError`, plus `TileGrid`).
  - B: `core/adaptive-geom/src/cluster.rs:1488` (`morton_code_3d` quantizing normalized `[f32; 3]` to 10-bit coordinates into `u32`).
- **How they differ:** A operates on exact integers (`u32` -> 63-bit `u64` with full encode/decode and bounds checks); B quantizes floating-point world centroids into 10-bit axes packed into `u32` (encode-only). Both duplicate bit-spreading magic masks.
- **Pros/cons:** A: complete, reversible, validated 2D/3D codec; B: compact 30-bit `u32` key tailored to `ClusterDag` sorting.
- **Recommended winner and why:** Move A's general bit-interleaving primitives (`morton2_*`, `morton3_*`, plus a 10-bit `morton3_u32` fast path) into `core/foundation` (alongside `hilbert_curve.rs` from `adaptive-render`), and have `adaptive-geom::cluster::morton_code_3d` delegate bit spreading to it.
- **Migration effort:** S — move pure functions to `core/foundation` and re-export.
- **Risk:** low — pure bit-manipulation functions with exhaustive round-trip tests.
- **Crosses slice boundaries:** yes (`core/adaptive-geom`, `core/foundation`).
- **Replacement-plan overlap:** none.

### D11: glTF 2.0 loading (`gltf` external crate vs in-house `core/scene::gltf`)
- **Job:** Parsing glTF 2.0 JSON and GLB containers, node transforms, triangle primitives, and metallic-roughness PBR materials/textures.
- **Implementations:**
  - A: `domains/render/render/src/gltf_load.rs:50-253` (`load_gltf`, `load_gltf_with_blending`) using the external `gltf` 1.4.1 + `image` 0.25.2 crates (`domains/render/render/Cargo.toml:16-17`).
  - B: `domains/render/path-tracer/src/usd_rt.rs:35,1394` & `domains/render/path-tracer/tests/film/{mod.rs:11, stages.rs:15}` using Forge's own `core/scene/src/gltf.rs` (`import_glb`, `import_gltf_file`), also used by `platform/model-import/src/gltf.rs:8`.
- **How they differ:** `domains/render/render` is the **sole remaining crate in the entire Forge workspace** depending on the external `gltf` crate. B (`core/scene::gltf`) parses glTF/GLB in-house without external `gltf`/`image` dependencies and handles external buffer/image URI callbacks safely via `mediaio`.
- **Pros/cons:** A: relies on external `gltf` + `image` crates slated for removal; B: first-party, workspace-standard, already used by `path-tracer` and `model-import`.
- **Recommended winner and why:** `core/scene/src/gltf.rs` (`import_glb` / `import_gltf_file`) paired with `platform/mediaio` for PNG/JPEG texture decode. This eliminates the last direct consumer of the `gltf` crate.
- **Migration effort:** M — rewrite `domains/render/render/src/gltf_load.rs` adapter on top of `scene::gltf` + `mediaio`, preserving `GltfError` and Khronos fixture tests (`tests/gltf_load.rs`, `tests/khronos.rs`, `tests/blend.rs`).
- **Risk:** medium — `render/tests/gltf_load.rs` and `render/tests/khronos.rs` test strict error handling on malformed JSON/GLB and exact Khronos `Box.glb`/`MetalRoughSpheres.glb` rendering.
- **Crosses slice boundaries:** yes (`core/scene`, `platform/model-import`, `platform/mediaio`).
- **Replacement-plan overlap:** Direct hit on `REPLACEMENT-PLAN.md` **R14** (`gltf`: `remove`, P1) and **R15** (`image`: `replace-in-house`, P1).

### D12: PNG/JPEG image I/O and hand-written PPM P6 encoders
- **Job:** Encoding/decoding PNG and JPEG images, and encoding/decoding binary PPM (P6) images for inspection and golden tests.
- **Implementations:**
  - PNG/JPEG A: `domains/render/path-tracer/src/{color_pipeline.rs:13, usd_rt.rs:30-33}` and `domains/render/studio-render/src/{lib.rs:20,1914,1944,1962, bin/studio_render.rs:617}` + `tests/dcc_cli_usd.rs:7` — `platform/mediaio::{png, jpeg, exr}` with `DecodeLimits`.
  - PNG/JPEG B: `domains/render/studio-render/src/lib.rs:1267` (`png::Encoder::stream_writer`) and `domains/render/studio-render/tests/studio_render.rs:7,46` (`png::Decoder`) — direct `png` crate dependency (`studio-render/Cargo.toml:14`).
  - PNG/JPEG C: `domains/render/render/Cargo.toml:17` & `domains/render/render/tests/khronos.rs:26` (`image::load_from_memory`) — direct `image` crate dependency.
  - PPM P6: Three separate hand-written encoders inside `domains/render/` (`render/src/framebuffer.rs:194` `to_ppm`/`from_ppm`, `path-tracer/src/math.rs:284` `encode_linear_as_srgb_ppm`, `path-tracer/examples/tracing.rs:541`) plus 6+ more across `platform/*` (`gpu/src/reference.rs:224`, `color/src/service.rs:1117`, `timeline/src/export.rs:153`, `text/src/image.rs:167`, `mediaio/examples/mediacheck.rs:83`, `vector2d/examples/svgcheck.rs:108`).
- **How they differ:** `studio-render` uses `mediaio::png` for small images/tests AND direct `png::Encoder::stream_writer` to keep 32K turnaround PNG assembly under 64 MB RAM (since `mediaio::png` currently only offers whole-buffer `encode_png`), AND `studio-render/tests/studio_render.rs` decodes with raw `png::Decoder` while `tests/dcc_cli_usd.rs` decodes with `mediaio::png::decode_png`. Meanwhile, `render` still pulls in the `image` crate for PNG/JPEG.
- **Pros/cons:** `mediaio` enforces `DecodeLimits`, centralizes format codecs, and provides the single swap boundary for replacing `png`/`image`/`zune-jpeg` in-house; direct `png` and `image` edges leak external crates into domain crates.
- **Recommended winner and why:** `platform/mediaio`. Add a streaming scanline PNG writer (`mediaio::png::StreamEncoder`) and a tiny shared `mediaio::ppm` module so `studio-render` drops its direct `png` dependency, `render` drops `image`, and all PPM P6 encoders/decoders share one implementation.
- **Migration effort:** M — add streaming PNG writer + `ppm` helper to `platform/mediaio`, migrate `studio-render`, `render`, and `path-tracer`.
- **Risk:** low — memory cap (`< 64 MB` for 32K turnaround in `studio-render`) is preserved by wrapping `png::Encoder::stream_writer` inside `mediaio::png`.
- **Crosses slice boundaries:** yes (`platform/mediaio`, `platform/gpu`, `platform/color`, `platform/timeline`, `platform/text`, `platform/vector2d`).
- **Replacement-plan overlap:** Direct hit on `REPLACEMENT-PLAN.md` **R15** (`image`: `replace-in-house`, P1) and **R27** (`png`: `replace-in-house`, P2).

### D13: IEEE-754 `f16` (binary16) conversion
- **Job:** Pure-`std` bit-exact conversion between IEEE-754 binary16 (`u16`) and binary32 (`f32`).
- **Implementations:**
  - A: `domains/render/studio-render/src/aov_layout.rs:372-430` (`f32_to_f16_bits`, `f16_bits_to_f32`).
  - B: `core/foundation/src/f16.rs:6-69` (`f16_to_f32`, `f32_to_f16`), already used by `domains/render/path-tracer/src/env.rs:444` and `domains/render/render/src/gpu_pbr.rs:1630`.
- **How they differ:** A implements true IEEE-754 round-to-nearest-even for **both** normal and subnormal `f16` outputs (including carry from subnormal to smallest normal `0x0400`, verified exhaustively in `studio-render/tests/aov_layout.rs:388-420`), whereas B (`core/foundation/src/f16.rs:53`) truncates subnormal outputs (`(frac | 0x0080_0000) >> (1 - new_exp + 13)`) instead of rounding ties-to-even!
- **Pros/cons:** A: mathematically more accurate; B: lives in the right Core layer (`foundation`) and is already imported by `path-tracer` and `render`.
- **Recommended winner and why:** Upgrade `core/foundation/src/f16.rs` with A's exact round-to-nearest-even subnormal logic (and move the boundary tests from `aov_layout.rs`), then have `studio-render/src/aov_layout.rs` call `foundation::f16::{f32_to_f16, f16_to_f32}`.
- **Migration effort:** S — ~30-line update in `core/foundation/src/f16.rs` plus dependency edge in `studio-render/Cargo.toml`.
- **Risk:** low — strictly improves subnormal accuracy while keeping normal/Inf/NaN behavior identical.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D14: Golden-image comparison & visual diff harnesses
- **Job:** Byte-for-byte golden PPM checking in tests, and numerical/perceptual image difference metrics (MAE/p99, RMSE/PSNR, FLIP, SSIM).
- **Implementations:**
  - A (3 copies of golden PPM `check`): `domains/render/render/tests/common/mod.rs:15`, `domains/render/render/tests/golden.rs:38`, and `domains/render/render/tests/replay.rs:402` — three copy-pasted `golden_dir()` + `check(name, fb)` functions in the same crate!
  - B: `domains/render/render/src/post.rs:329-374` (`diff_srgb` -> `ImageDiff { mean, p99, max, channel_mean }` on packed `0x00RRGGBB` `u32`).
  - C: `domains/render/path-tracer/src/integrator.rs:525` (`image_error_metrics` -> `(abs_rmse, rel_rmse, ref_rms, max_abs)` on linear `f64` `Vec3`) + `path-tracer/src/color_pipeline.rs:409` (`mediaio::image::mse_and_psnr_u8` + `gpu::compute_rt::compute_rmse_*`).
  - D: `domains/render/path-tracer/src/studio.rs:2029` & `domains/render/studio-render/src/lib.rs:1673` (`mediaio::visual_eval::evaluate`), alongside a separate standalone FLIP implementation in `domains/render/path-tracer/tests/film/judge.rs:1-200`.
- **How they differ:** `golden.rs` and `replay.rs` don't even import `tests/common/mod.rs::check` (which already sits next to them; `golden.rs` adds a bounding box to the diff message while `common` and `replay` print differing pixel count). For perceptual/quantitative image evaluation, `mediaio::visual_eval` is used by `studio.rs` and `studio-render`, while `tests/film/judge.rs` maintains its own FLIP evaluator and `render/src/post.rs` / `path-tracer/src/integrator.rs` compute bespoke metrics.
- **Pros/cons:** Keeping `common/mod.rs` as the single golden PPM checker in `render` removes 2 duplicate test harnesses immediately. Keeping `mediaio::visual_eval` as the canonical image-quality library (potentially absorbing `judge.rs`'s FLIP metric) avoids divergent color-difference math.
- **Recommended winner and why:** Standardize `render/tests/{golden,replay}.rs` on `common::check` (keeping `golden.rs`'s bounding-box diagnostic); standardize image-quality metrics on `mediaio::visual_eval` (promoting `judge.rs`'s FLIP there if shared with `cleaning`/OIDN parity gates).
- **Migration effort:** S — delete 2 duplicate `check` functions in `render/tests/`; optionally move `judge.rs` FLIP to `mediaio::visual_eval`.
- **Risk:** low — test-only harnesses and diagnostic metrics.
- **Crosses slice boundaries:** yes (`platform/mediaio`, `platform/gpu`).
- **Replacement-plan overlap:** RW1 / N09 (OIDN parity gate explicitly uses per-scene FLIP).

### D15: `broadsword.toml` inventory config parsers
- **Job:** Reading and validating per-crate `broadsword.toml` key-value configuration files with byte caps and path-traversal guards.
- **Implementations:**
  - A (5 nearly byte-for-byte copies): `domains/sim/block-sim/src/config.rs:1-111`, `domains/sim/cfd/src/config.rs:1-132`, `domains/sim/fem/src/config.rs:1-113`, `domains/sim/matrix-lang/src/config.rs:1-111`, `domains/sim/multiphysics/src/config.rs:1-111`.
  - B: `domains/render/path-tracer/src/config.rs:41-250` (`parse_narrow_toml`, `ConfigError`, `validate_rel_path`, `split_lines_strict`).
  - C: `core/foundation/src/flat_toml.rs:1-672` (`FlatTomlOptions`, `FlatTomlError`, strict flat TOML parser with `DEFAULT_MAX_BYTES = 65_536`).
- **How they differ:** All 5 sim copies (`A`) share an identical ~80-line `ConfigError` + `BTreeMap` line-splitter with `HARD_CAP = 1_048_576` that silently **overwrites duplicate keys**, **ignores unknown keys**, **fails on inline `#` comments**, and accepts quoted floats via `.trim_matches('"')`. `B` (`path-tracer`) uses `HARD_CONFIG_CAP = 256 * 1024`, rejects duplicate keys, unknown keys, bare CR, and backslash escapes, and strips inline `#` comments. `C` (`foundation::flat_toml`) is already the strict shared flat-TOML parser in Core supporting `SectionPolicy::Only(&[])`, `reject_unknown_keys`, typed scalars/arrays, and 1-based line diagnostics. Outside this slice, ~15 other domain crates (`texture-author`, `eda-pcb`, `sculpting`, `destruction`, `fluids`, `daw`, `nle`, `compositor`, `cam`, etc.) duplicate the same `src/config.rs` pattern.
- **Pros/cons:** A: easy to copy-paste originally, now 5x duplicated with weaker validation than B and C; B: strict and safe, but duplicates C; C: single well-tested Core parser with consistent error diagnostics and strict TOML subset rules.
- **Recommended winner and why:** `core/foundation/src/flat_toml.rs`. Replace the low-level parser in all 5 sim crates and `path-tracer/src/config.rs` with `foundation::flat_toml` (plus a tiny shared `safe_rel_subdir` helper in `foundation::path`), keeping only each crate's typed schema struct and domain bounds checks.
- **Migration effort:** M — add `foundation` dep to `block-sim`, `cfd`, `multiphysics` (already on `fem`, `matrix-lang`, `path-tracer`), migrate 6 `config.rs` files (~15 more in other slices).
- **Risk:** low — verify existing negative-control config tests (`MalformedLine`, `ExceedsMaxBytes`, `DuplicateKey`, `UnknownKey`) map cleanly to `FlatTomlError`.
- **Crosses slice boundaries:** yes (`core/foundation` and ~15 other domain crates).
- **Replacement-plan overlap:** none.

### D16: LTI transfer function, Bode sweep & stability margins in `block-sim`
- **Job:** Representing continuous rational transfer functions `H(s) = num(s)/den(s)`, evaluating `H(jω)`, computing Bode magnitude/unwrapped-phase sweeps, and locating gain/phase crossover margins.
- **Implementations:**
  - A: `domains/sim/block-sim/src/lti.rs:287-1250` (`TransferFunction`, `bode`, `BodePoint`, `Margins`, `stability_margins`, `LtiError`, plus `StateSpace`, `c2d_zoh`, `step_response`) — re-exported at `block_sim::*`.
  - B: `domains/sim/block-sim/src/freq_response.rs:63-564` (`TransferFn`, `eval`, `bode`, `FreqPoint`, `logspace`, `Margins`, `margins`, `FreqError`).
  - C: `domains/sim/block-sim/src/tustin_discretize.rs:55-235` (`ContinuousTf2`, `Biquad`, `freq_response`, `dc_gain`, `is_stable`, `DiscretizeError`).
- **How they differ:** A and B both live in `domains/sim/block-sim` and both define `bode` and `pub struct Margins` with different field names/types and different error enums (`LtiError` vs `FreqError`). A supports full LTI algebra (`series`, `parallel`, `feedback`, `to_state_space`, `c2d_zoh`, `step_response`), while B focuses solely on frequency response and uses careful root-isolation + bisection (`ROOT_BISECT_MAX_ITERS = 4096`) to refine gain/phase crossovers without heuristic step-size guesses. C hardcodes 2nd-order transfer functions (`[f64; 3]`) for Tustin bilinear discretization with frequency prewarping.
- **Pros/cons:** A: comprehensive LTI modeling suite and already the crate-root API; B: cleaner crossover bisection and unwrapped phase handling, but duplicates `TransferFunction`, `bode`, and `Margins`; C: specialized biquad Tustin transform (fine as a discretization algorithm, but duplicates `freq_response`/`dc_gain`/complex eval).
- **Recommended winner and why:** Standardize on `block-sim/src/lti.rs` (`TransferFunction`, `bode`, `stability_margins`), porting B's bisection crossover refinement and `logspace` into `lti.rs`, deprecating/removing `freq_response.rs`'s duplicate `TransferFn`/`Margins`, and having `tustin_discretize.rs` convert to/from `TransferFunction` (or reuse `lti::C64`).
- **Migration effort:** M — merge `freq_response.rs` into `lti.rs` and update `tests/freq_response.rs`.
- **Risk:** low — both modules have extensive analytical unit tests to cross-check parity.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D17: Routh-Hurwitz stability analysis in `block-sim`
- **Job:** Constructing the Routh array of a characteristic polynomial and classifying Hurwitz stability / right-half-plane root counts.
- **Implementations:**
  - A: `domains/sim/block-sim/src/lti.rs:1311-1511` (`RouthReport`, `routh_hurwitz(den: &[f64]) -> Result<RouthReport, LtiError>`, re-exported at `block_sim::routh_hurwitz`).
  - B: `domains/sim/block-sim/src/routh_hurwitz.rs:41-1312` (`RouthTable`, `Stability`, `RouthReport`, `routh_table`, `is_hurwitz_stable`, `critical_gain`, `RouthError`).
- **How they differ:** Both live in the same crate and both export `pub struct RouthReport`! A is a ~200-line implementation inside `lti.rs`; B is a dedicated 1,312-line module handling exact auxiliary-polynomial differentiation for premature all-zero rows, separating `jω`-axis root pairs from RHP roots (`Stability`), and computing closed-loop `critical_gain(den, num)` (`K_u`, `ω_u`).
- **Pros/cons:** A: already re-exported at crate root, simpler; B: dramatically more thorough on singular/marginal cases (pure imaginary pairs, repeated jω roots, critical gain).
- **Recommended winner and why:** `domains/sim/block-sim/src/routh_hurwitz.rs`. Delete the duplicate Routh-Hurwitz implementation in `lti.rs` and delegate `lti::routh_hurwitz` (or re-export `routh_hurwitz::*` directly) at the crate root.
- **Migration effort:** S — replace `lti.rs:1311-1511` with a thin wrapper/re-export over `routh_hurwitz.rs` and align `tests/lti.rs`.
- **Risk:** low — B is strictly more accurate on all Routh edge cases.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D18: PID controllers (3) & Ziegler-Nichols / Cohen-Coon tuners (2) in `block-sim`
- **Job:** (1) Executing a PID feedback control law with anti-windup and saturation; (2) computing classical Ziegler-Nichols and Cohen-Coon PID gains from plant parameters.
- **Implementations:**
  - Controllers:
    - A1: `domains/sim/block-sim/src/pid_controller.rs:306-535` (`Pid` — 2-DOF discrete PID with setpoint weights `b`/`c`, filtered derivative on measurement `N`, `AntiWindup::{None, Clamp, BackCalculation}`, bumpless parameter changes via `set_gains`/`track`).
    - A2: `domains/sim/block-sim/src/sim.rs:94-101,321-375` (`BlockKind::Pid` — unfiltered backward-difference derivative inside RK4 with conditional clamp anti-windup).
    - A3: `domains/sim/block-sim/src/motor.rs:155-167` (`"motor.pid.v1"` nodegraph node — unfiltered backward-difference derivative, hold anti-windup, hardcoded `LIMIT_V = 48.0`, `PERIOD_S = 0.001`).
  - Tuners:
    - B1: `domains/sim/block-sim/src/pid_controller.rs:541-745` (`FopdtModel::{ziegler_nichols_p/pi/pid, cohen_coon_p/pi/pid, simc_pi/pid}` returning `pid_controller::PidGains { kp, ki, kd }`).
    - B2: `domains/sim/block-sim/src/ziegler_nichols.rs:30-232` (`zn_ultimate`, `zn_step`, `cohen_coon` returning `ziegler_nichols::PidGains { kp, ti, td }` with `.ki()` / `.kd()`).
- **How they differ:** `block-sim` exports **two incompatible `pub struct PidGains` types** (`{ kp, ki, kd }` in `pid_controller` vs `{ kp, ti, td }` in `ziegler_nichols`), duplicates all 6 FOPDT formulas (`zn_step` P/PI/PID and `cohen_coon` P/PI/PID), and implements three different PID update equations (only A1 has derivative filtering and bumpless transfer; A2 and A3 hardcode unfiltered `(e - prev_e) / dt` and different anti-windup behaviors). Note: `motor.rs` also duplicates the DC motor ODE parameters (`R=1, L=0.01, kt=0.1, ke=0.1, J=0.002, b=0.004`) separately from `BlockKind::DcMotor` in `sim.rs`.
- **Pros/cons:** A1 (`pid_controller::Pid`) is production-grade control engineering; B2 (`ziegler_nichols.rs`) adds closed-loop ultimate-gain tuning (`zn_ultimate`) missing from B1, while B1 adds SIMC tuning missing from B2.
- **Recommended winner and why:** Standardize on `pid_controller.rs`: unify `PidGains` (with `from_standard(kp, ti, td)` / `ti()` / `td()` helpers), move `zn_ultimate` into `pid_controller.rs` (deleting `ziegler_nichols.rs`'s duplicate `zn_step`/`cohen_coon`/`PidGains`), and drive `motor.rs`'s discrete PID node from `pid_controller::Pid`. Keep `BlockKind::Pid` in `sim.rs` only as a continuous-time block diagram wrapper aligned with the same gain/anti-windup semantics.
- **Migration effort:** M — merge `ziegler_nichols.rs` into `pid_controller.rs`, update `motor.rs` and tests (`tests/ziegler_nichols.rs`, `tests/pid_controller.rs`, `tests/motor.rs`).
- **Risk:** medium — `sim-studio` and `tests/motor.rs` check specific overshoot/settling tolerances on the DC motor benchmark; keep exact legacy defaults when refactoring `motor.rs`.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D19: Adaptive Dormand-Prince RK45 & fixed-step RK4 ODE integrators
- **Job:** Explicit Runge-Kutta ODE integration (fixed-step RK4 and adaptive 5(4) Dormand-Prince RK45).
- **Implementations:**
  - A: `domains/sim/block-sim/src/rk45.rs:1-852` (full Hairer DOPRI5 Dormand-Prince RK45 with FSAL, PI step controller, automatic initial step selection, forward & backward integration, 4th-order dense output interpolation, `OdeError`).
  - B: `core/numerics/src/ode.rs:13-300` (`numerics::ode::rk4` and `numerics::ode::rk45` — basic Dormand-Prince RK45 without FSAL, dense output, PI controller, or backward integration; `rk4` is called by `domains/sim/block-sim/src/motor.rs:175`).
  - C: `domains/sim/block-sim/src/sim.rs:274-445` (`BlockDiagram::stream_rk4` — bespoke streaming zero-alloc RK4 loop over `[[f64; 2]]` block state arrays).
- **How they differ:** A and B both hardcode the exact same Dormand-Prince 5(4) Butcher tableau (`C2..C5`, `A21..A65`, `B1..B6`, `E1..E7`), but A is far more capable (FSAL saves 1 RHS eval/step, Hairer PI control avoids step oscillation, supports `t1 < t0`, and provides dense output `integrate_at`), while B lives in `core/numerics` and handles overflow scaling in `rk45_stage`. Meanwhile `block-sim` uses `numerics::ode::rk4` in `motor.rs` while hand-rolling RK4 in `sim.rs` (justifiable for zero-allocation streaming and `prev_err` latching, though `numerics::ode::rk4` allocates a `Vec<f64>` per stage).
- **Pros/cons:** A: textbook-grade DOPRI5 solver stuck in a domain crate; B: right architectural home (`core/numerics`), but inferior RK45 algorithm and allocating RK4 API.
- **Recommended winner and why:** Promote `block-sim/src/rk45.rs` (combined with `ode.rs`'s overflow-safe `rk45_stage`) into `core/numerics/src/ode.rs` as the single canonical RK45 solver, and re-export it from `block-sim::rk45`. Keep `sim.rs::stream_rk4` specialized for zero-allocation streaming block-diagram evaluation (or expose a non-allocating `rk4_step_in_place` in `core/numerics/src/ode.rs`).
- **Migration effort:** M — move `rk45.rs` to `core/numerics/src/ode.rs`, preserve `numerics::ode::rk45` signature as a wrapper, and keep `block_sim::rk45` as a thin re-export.
- **Risk:** medium — check bitwise determinism and overflow-guard tests in both `core/numerics` and `block-sim/tests/rk45.rs`.
- **Crosses slice boundaries:** yes (`core/numerics`).
- **Replacement-plan overlap:** none.

### D20: Complex number & univariate polynomial representations
- **Job:** Double-precision complex arithmetic (`re + i*im`) and univariate real polynomial algebra (leading-zero trimming, Horner evaluation, multiplication, root finding).
- **Implementations:**
  - Complex:
    - A: `core/numerics/src/fft.rs:12` (`pub struct Complex { pub re: f64, pub im: f64 }`, used by `matrix-lang/src/dsp.rs:2`).
    - B: `domains/sim/block-sim/src/lti.rs:121` (`pub struct C64`, re-exported at `block_sim::C64`).
    - C: `domains/sim/block-sim/src/freq_response.rs:128` (private `struct C64`).
    - D: `domains/sim/block-sim/src/tustin_discretize.rs:72` (private `struct Cx`).
    - E: `domains/sim/matrix-lang/src/poly.rs:697` (`ComplexRoot`) and `domains/sim/matrix-lang/src/matrix.rs:19` (`ComplexMatrix`, SoA layout).
  - Polynomials:
    - P1: `domains/sim/matrix-lang/src/poly.rs:12-1096` (`Poly` — highest-degree-first, Horner, diff, integ, conv/deconv, Householder QR polyfit, companion-matrix QR roots).
    - P2: Ad-hoc `Vec<f64>` polynomial helpers (trim leading zeros, Horner at complex/real points, polynomial add/mul) duplicated inside `domains/sim/block-sim/src/{lti.rs, freq_response.rs, routh_hurwitz.rs, tustin_discretize.rs}`.
- **How they differ:** Three separate complex types exist inside `block-sim` alone (one public, two private), none of which reuse `numerics::fft::Complex` even though `block-sim` already depends on `numerics` (`block-sim/Cargo.toml:10`). Polynomial normalization and Horner evaluation are repeated across `matrix-lang` and four modules in `block-sim`.
- **Pros/cons:** Centralizing `Complex` in `core/numerics` (e.g. `numerics::complex::Complex`, re-exported in `fft`) with overflow-safe `abs`/`div` (from `lti::C64`) removes 4 redundant structs; promoting `Poly` to `core/numerics::poly` gives `block-sim` and `matrix-lang` one shared polynomial engine.
- **Recommended winner and why:** `core/numerics` as the shared home for `Complex` (keeping `ComplexMatrix`'s SoA layout in `matrix-lang` on purpose for SIMD/cache locality) and `Poly` (promoted from `matrix-lang/src/poly.rs`).
- **Migration effort:** M — extract `Complex` (merging `lti::C64`'s overflow-safe division/hypot) and `Poly` into `core/numerics`, then delegate from `block-sim` and `matrix-lang`.
- **Risk:** low — pure value types with full operator and edge-case test suites.
- **Crosses slice boundaries:** yes (`core/numerics`).
- **Replacement-plan overlap:** none.

### D21: 3D principal stress, invariants, von Mises, Tresca & triaxiality in `fem`
- **Job:** Computing 3D Cauchy stress eigenvalues/eigenvectors, invariants (`I1`, `I2`, `I3`, `J2`, `J3`), von Mises, Tresca, max shear, and stress triaxiality from symmetric 3D stress tensors.
- **Implementations:**
  - A: `domains/sim/fem/src/stress_analysis.rs:18-423` (`PrincipalStresses`, `principal_stresses(&[f64; 6])` via cyclic Jacobi, `hydrostatic_stress`, `tresca_stress`, `stress_triaxiality`, `equivalent_stress`, `evaluate_field_safety`, re-exported at `fem::*`).
  - B: `domains/sim/fem/src/principal_stress.rs:28-547` (`StressTensor3`, `Principal3`, `principal_3d` via power-of-2 scaled deviatoric eigensolver, `invariants`, `von_mises`, `tresca`, `max_shear`, `lode_angle`, `triaxiality`, `principal_2d` Mohr circle).
  - C: `domains/sim/fem/src/elasticity.rs:450` (`von_mises(&[f64; 6])`) and `domains/sim/fem/src/quadratic.rs:287` (`von_mises_sq`).
- **How they differ:** Both A and B live inside `domains/sim/fem/src/` and solve the exact same 3D symmetric stress tensor eigenproblem with two different types (`&[f64; 6]` Voigt slice vs `StressTensor3`), two different eigensolvers (cyclic Jacobi in A vs deviatoric trig/Jacobi with exact power-of-2 exponent scaling in B), two different error enums (`StressAnalysisError` vs `PrincipalError`), and **divergent edge-case semantics**: `stress_analysis::stress_triaxiality` returns `Ok(None)` for pure hydrostatic/zero stress (`vm == 0`), whereas `principal_stress::triaxiality` returns `Result<f64, PrincipalError>`. Furthermore, `elasticity::von_mises` computes `sqrt(0.5 * ((sx-sy)^2 + ...))` without overflow scaling (can overflow to `Inf` near `1e155`), whereas `principal_stress::von_mises` uses scale normalization.
- **Pros/cons:** B has superior numerical hygiene (power-of-2 scale normalization prevents overflow/underflow across `1e±300`, adds invariants, Lode angle, and 2D Mohr circle); A adds yield safety-factor field evaluation (`FailureCriterion`, `SafetyFactorReport`) and is already re-exported at `fem::*`.
- **Recommended winner and why:** Merge into one canonical stress module in `fem`: use B's overflow-safe `StressTensor3` + scaled eigensolver/invariants/von Mises/Tresca engine underneath, and keep A's Voigt convenience wrappers and `evaluate_field_safety` / `SafetyFactorReport` layered directly on top of it (eliminating the second eigensolver and unscaled `von_mises`).
- **Migration effort:** M — refactor `stress_analysis.rs` to call `principal_stress.rs`, unify `elasticity::von_mises`, and reconcile triaxiality return semantics.
- **Risk:** medium — check `tests/stress_analysis.rs` and `tests/principal_stress.rs` for canonical eigenvector sign/tie-breaking conventions.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D22: Sparse CSR, dense linear solvers & Tet/Tet10 FEM assembly
- **Job:** (1) Sparse CSR matrix assembly/storage and CG/Cholesky solves; (2) dense linear system solves (`Ax = b`, Cholesky/LDLT); (3) P1 tetrahedral scalar Laplacian assembly, Tet10 midpoint enrichment, and 5-tet hex splitting.
- **Implementations:**
  - Sparse CSR:
    - S1: `domains/sim/fem/src/solver.rs:31,483,513` (`CsrBuilder`, `CsrMatrix`, hand-written Jacobi-preconditioned `solve_cg`), which copies/converts into `numerics::sparse::CsrMatrix` on every `factorize_direct()` (`solver.rs:616`) and in `solid_modal/sparse.rs:128` (`to_numerics_csr`).
    - S2: `core/numerics/src/sparse.rs` (`CsrMatrix`, `cg_solve`, `SparseCholeskyFactor`), used directly by `domains/sim/cfd/src/turbulent.rs:45`.
  - Dense linear solvers:
    - L1: `domains/sim/fem/src/solver.rs:674` (`solve_dense` -> `numerics::dense::DMatrix::solve_lu_faer`) and `domains/sim/matrix-lang/src/matrix.rs:251,504` (`numerics::dense`).
    - L2: `domains/sim/multiphysics/src/solver.rs:284` (handwritten dense Gaussian elimination `solve_dense`).
    - L3: `domains/sim/multiphysics/src/thermal_network.rs:650-690` (handwritten dense `cholesky` and `ldlt`).
  - FEM tet assembly / meshing:
    - F1: P1 tet scalar Laplacian (`det6`, shape gradients `grads[0..4]`, `k * vol * grads[i].dot(grads[j])`) copy-pasted in `fem/src/thermal.rs:36-68`, `multiphysics/src/coupled.rs:708-845`, and `multiphysics/src/joule.rs:393-425`.
    - F2: Tet10 midpoint enrichment (`EDGES = [(0,1),(0,2),(0,3),(1,2),(1,3),(2,3)]`) duplicated in `fem/src/solid_modal.rs:142` (`enrich_tet10`, `HashMap`) and `fem/src/quadratic.rs:31` (`Tet10Mesh::from_linear`, `BTreeMap`).
    - F3: Conformal 5-tet hex decomposition duplicated in `fem/src/mesh.rs:226-252` and `fem/src/voxel_mesh.rs:583-618`.
- **How they differ:** `multiphysics` already depends on `fem` (which exports `fem::solve_dense`), yet `multiphysics/src/solver.rs:284` re-implements dense Gaussian elimination without `numerics` (`faer`) and `thermal_network.rs:650` re-implements dense Cholesky/LDLT. Inside `fem`, `fem::CsrMatrix` mirrors `numerics::sparse::CsrMatrix` field-for-field (`row_ptr`, `col_idx`, `values`) just to carry `solve_cg`, forcing conversions everywhere `faer` or `sparse_eigen` is invoked.
- **Pros/cons:** `core/numerics` (`faer`-backed) is faster, SIMD-optimized, and tested across the workspace; shared tet gradient/enrichment/hex-split helpers in `fem` eliminate three subtle geometry/orientation copy-pastes.
- **Recommended winner and why:** Standardize sparse/dense linear algebra on `core/numerics/src/{sparse.rs, dense.rs}` (keeping `CsrBuilder`/`DirichletFactor` in `fem` producing `numerics::sparse::CsrMatrix` directly; routing `multiphysics`'s `solve_dense`/`cholesky` through `fem::solve_dense` or `numerics`), and extract shared `tet_p1_gradients`, `Tet10Mesh::from_linear` (used by `solid_modal.rs`), and `split_hex_5_tets` helpers inside `fem`.
- **Migration effort:** L — touches `fem/src/{solver,thermal,mesh,voxel_mesh,quadratic,solid_modal}.rs` and `multiphysics/src/{solver,thermal_network,coupled,joule}.rs`.
- **Risk:** medium — `thermal_network.rs` uses custom pivot-tolerance LDLT fallback for indefinite/near-singular networks, and `solid_modal.rs` vs `quadratic.rs` differ in `HashMap` vs `BTreeMap` midpoint ordering (must preserve deterministic node numbering).
- **Crosses slice boundaries:** yes (`core/numerics`).
- **Replacement-plan overlap:** R13 (`faer` is `keep-for-now`, P2).

### D23: 2D staggered MAC Navier-Stokes solvers & Ghia cavity benchmark in `cfd`
- **Job:** Solving 2D incompressible Navier-Stokes on a staggered MAC grid with Chorin projection, and benchmarking lid-driven cavity centerlines against Ghia, Ghia & Shin (1982).
- **Implementations:**
  - A: `domains/sim/cfd/src/solver.rs:33` (`MacCavity` — staggered MAC grid with SOR and Red-Black SOR pressure projection + 0D `KEpsilonState`) paired with `domains/sim/cfd/src/cavity.rs:11-140` (hardcoded 13/10-point `GHIA_U`/`GHIA_V` Re=100 subset).
  - B: `domains/sim/cfd/src/turbulent.rs:578` (`TurbulentFlow` — staggered MAC grid with `numerics::sparse::SparseCholeskyFactor` direct pressure projection, obstacle masks, `FlowBoundary::cavity`, laminar and 2D `k-epsilon` turbulence) paired with `domains/sim/cfd/src/ghia.rs:10-167` (full 17-point `GHIA_Y`/`GHIA_X`/`GHIA_CASES` for Re=100/400/1000).
- **How they differ:** Both implement full staggered-grid advection-diffusion-projection on `u`/`v`/`p` arrays. Tellingly, `cfd/src/ghia.rs:145-149` runs `TurbulentFlow` to steady state and then allocates a throwaway `MacCavity` and copies `flow.u()`/`flow.v()` into it just to call `sample_u_vertical_centerline` and `sample_v_horizontal_centerline`! Meanwhile `cavity.rs` duplicates a truncated Re=100 subset of the Ghia tables already stored in full in `ghia.rs`.
- **Pros/cons:** A: simpler iterative SOR (supports multi-threaded Red-Black SOR without factorization memory, used by `sim-studio`); B: far more general (arbitrary solid masks, multiple BCs, 2D `k-epsilon`, coupled with `cfd::thermal` and `cfd::buoyancy`, exact direct pressure projection via `SparseCholeskyFactor`).
- **Recommended winner and why:** Standardize on `TurbulentFlow` (`turbulent.rs`) and `ghia.rs`'s full 17-point reference tables. Move `sample_u_vertical_centerline` / `sample_v_horizontal_centerline` onto `TurbulentFlow` (or a shared staggered-grid sampler), have `cavity.rs` source its Re=100 points from `ghia::GHIA_CASES[0]`, and either retire `MacCavity` or keep its Red-Black SOR as an optional pressure-solver backend inside `TurbulentFlow`.
- **Migration effort:** M — extract shared MAC sampling helpers, deduplicate `GHIA_U`/`GHIA_V`, and migrate `sim-studio/src/lib.rs:328` (`solve_cfd_field`) if retiring `MacCavity`.
- **Risk:** medium — `cfd/docs/CONTRACT.md` and `sim-studio` assert exact divergence/rate tolerances on `measure_cavity`.
- **Crosses slice boundaries:** no (affects `sim-studio` inside this slice).
- **Replacement-plan overlap:** none.

### D24: Pipe flow regime classification & Darcy friction correlations in `cfd`
- **Job:** Classifying circular pipe flow regime (`Laminar`/`Transitional`/`Turbulent`) by Reynolds number and evaluating laminar (`64/Re`) and turbulent (Haaland) Darcy friction factors, plus Poiseuille channel flow.
- **Implementations:**
  - A: `domains/sim/cfd/src/pipe_friction.rs:30-150` (`FlowRegime`, `regime(re)`: `Laminar` `Re < 2300`, `Transitional` `2300 <= Re <= 4000`, `Turbulent` `Re > 4000`; `laminar(re) = 64/Re` for any `Re > 0`; `haaland`, `swamee_jain`, `colebrook`, `darcy`, `head_loss`).
  - B: `domains/sim/cfd/src/dimensionless.rs:57-333` (`Regime`, `flow_regime(re)`: `Laminar` `Re < 2300`, `Transitional` `2300 <= Re < 4000`, `Turbulent` `Re >= 4000`; `darcy_laminar(re)` rejects `Re >= 2300`; `haaland_friction`).
  - C: `domains/sim/cfd/src/laminar_profiles.rs:142-370` (`ChannelFlow`, `PipeFlow::reynolds`, `PipeFlow::darcy_friction` = `64/Re`) and `domains/sim/cfd/src/solver.rs:717` (`solve_poiseuille_channel`).
- **How they differ:** **Direct behavioral bug/conflict inside the same crate:** at `Re = 4000.0`, `pipe_friction::regime(4000.0)` returns `FlowRegime::Transitional` (`pipe_friction.rs:124`) while `dimensionless::flow_regime(4000.0)` returns `Regime::Turbulent` (`dimensionless.rs:285`). Likewise, `pipe_friction::laminar(3000.0)` returns `Ok(64/3000)` while `dimensionless::darcy_laminar(3000.0)` returns `Err(OutOfValidity)`. Both also duplicate the Haaland explicit correlation formula and `MAX_REL_ROUGHNESS = 0.05`.
- **Pros/cons:** A (`pipe_friction.rs`) is the dedicated friction module with full Colebrook-White reference, Swamee-Jain, Haaland, and Darcy-Weisbach head loss; B (`dimensionless.rs`) covers broader dimensionless groups (`Re`, `Pr`, `Nu`, Dittus-Boelter, Churchill-Bernstein) and should not re-implement friction/regime logic.
- **Recommended winner and why:** `domains/sim/cfd/src/pipe_friction.rs` for flow regime and Darcy friction correlations (resolve the `Re == 4000` boundary once in `pipe_friction`, then have `dimensionless.rs` and `laminar_profiles.rs` delegate to `pipe_friction`).
- **Migration effort:** S — unify `FlowRegime`/`Regime` boundary, delegate `dimensionless::{flow_regime, darcy_laminar, haaland_friction}` to `pipe_friction`, and update `tests/dimensionless.rs` / `tests/pipe_friction.rs`.
- **Risk:** low — bounded to two adjacent modules in `cfd`; explicitly align boundary tests at `Re = 2300` and `Re = 4000`.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D25: SVG line-plot generators in `matrix-lang`
- **Job:** Rendering 1D/2D numerical arrays to 400×180 dark-theme (`#111822`) SVG line plots for rasterization by `platform/vector2d`.
- **Implementations:**
  - A: `domains/sim/matrix-lang/src/eval.rs:1331-1350` (`render_svg_line_plot(values: &[f64], width, height) -> String`, called by `document.rs:38` for single-argument `plot(y)`).
  - B: `domains/sim/matrix-lang/src/plot.rs:14-327` (`Figure::to_svg(&self) -> Result<String, String>`, full labelled plot with nice-number tick selection, gridlines, stroke-font axis labels, and `nearest_sample`, used for `plot(x, y)`).
- **How they differ:** Both emit `<svg xmlns="http://www.w3.org/2000/svg" ...><rect width="100%" height="100%" fill="#111822"/>` plots inside the same crate, but A omits axes, ticks, labels, and `nearest_sample` hit-testing, while B implements full scientific plotting.
- **Pros/cons:** A: tiny 20-line helper, customizable dimensions, zero labels; B: readable, labelled scientific plots with consistent axis scaling and interactive cursor readout.
- **Recommended winner and why:** `domains/sim/matrix-lang/src/plot.rs` (`Figure::to_svg`). Route 1-arg `plot(y)` in `document.rs` through `Figure` with `x = 0..y.len()` (parameterizing width/height if `render_svg_line_plot` callers need non-default sizes), and either deprecate `eval::render_svg_line_plot` or delegate it to `plot.rs`.
- **Migration effort:** S — small refactor inside `matrix-lang/src/{plot.rs, eval.rs, document.rs}`.
- **Risk:** low — check tests in `matrix-lang/tests/{notebook,spectral_tutorial}.rs` that inspect raw SVG strings.
- **Crosses slice boundaries:** no (rasterized downstream by `platform/vector2d`).
- **Replacement-plan overlap:** none.

### D26: Multithreading & parallelism patterns
- **Job:** Fork-join CPU data parallelism across image rows, tiles, BVH builds, FEM assembly, and CFD relaxation.
- **Implementations:**
  - A: `core/threads::Pool::shared()` (`parallel_for`, `each`, `.run(|| ... par_chunks_mut)`) — `fem/src/{elasticity.rs:62, solid_modal.rs:332}`, `path-tracer/src/{cpu_rt.rs:1308, tree.rs:20, tree_build.rs:22, tree_accel.rs:55, integrator.rs:330, denoise.rs:26, studio.rs:1673,1847, cleaning.rs:93}`.
  - B: `threads::scope` with manual `std::thread::available_parallelism()` thread-count calculation and manual slice chunking — `path-tracer/src/color_pipeline.rs:150-158,278-286` and `path-tracer/src/studio.rs:1871`.
  - C: Raw `std::thread::scope` + `std::sync::Barrier` + `Vec<AtomicU64>` spawning fresh OS threads per solve — `domains/sim/cfd/src/solver.rs:7,274-350` (Red-Black SOR).
- **How they differ:** A respects `FORGE_THREADS` and physical-core sizing managed by `core/threads::Pool::shared()`, avoiding thread oversubscription and per-call OS thread creation overhead. B queries `std::thread::available_parallelism()` directly (ignoring `FORGE_THREADS` / `Pool::shared().size()`), and C bypasses `core/threads` completely by spawning OS threads with `std::thread::scope` on every parallel SOR call (`cfd` does not depend on `threads`).
- **Pros/cons:** A: unified pool, deterministic worker budget, zero thread-spawn churn; B & C: inconsistent worker counts, thread-creation overhead, bypasses `FORGE_THREADS` control.
- **Recommended winner and why:** `core/threads::Pool::shared()` everywhere (`parallel_for` / `each` / `scope`). Update `color_pipeline.rs` and `studio.rs:1871` to query `Pool::shared()`, and add `threads` to `cfd/Cargo.toml` for `solver.rs` Red-Black SOR.
- **Migration effort:** S — localized changes in 3 files (`color_pipeline.rs`, `studio.rs`, `cfd/src/solver.rs`).
- **Risk:** low — Red-Black SOR's `Barrier` works identically on pooled threads provided worker count does not exceed `Pool::shared().size()` (deadlock-safe if capped to `pool.size()`).
- **Crosses slice boundaries:** yes (`core/threads`).
- **Replacement-plan overlap:** RW2 / R23 (`num_cpus`) & R31 (`rayon` -> `core/threads`).

### D27: Hand-written JSON telemetry builders & string escaping
- **Job:** Producing deterministic JSON telemetry/scene reports without external `serde_json`.
- **Implementations:**
  - A: `domains/render/path-tracer/src/usd_rt.rs:13,273-330` (`RtJobOutput::to_json_report`, using `foundation::json::escape_json_string` + manual `writeln!` formatting).
  - B: `domains/sim/sim-studio/src/lib.rs:192-288` (`BenchmarkSuiteReport::to_json`, with its own hand-written `escape_json_str` at line 274 duplicating `foundation::json::escape_json_string`).
  - C: `domains/render/studio-render/src/lib.rs:1848-1864` (ad-hoc `format!` JSON scene manifest without escaping).
- **How they differ:** `usd_rt.rs` imports `foundation::json::escape_json_string`, `sim-studio` re-implements `escape_json_str` from scratch, and `studio-render/src/lib.rs:1848` interpolates strings raw into a JSON template. None use a structured JSON builder (`foundation::json::JsonValue` / formatter) to guarantee valid commas and escaping.
- **Pros/cons:** Using `core/foundation/src/json.rs` eliminates duplicate escapers and comma/escaping bugs while staying zero-external-dep.
- **Recommended winner and why:** `core/foundation/src/json.rs`. Replace `sim-studio`'s `escape_json_str` and raw `format!` JSON templates with `foundation::json`'s serializer/escaper.
- **Migration effort:** S — add `foundation` to `sim-studio` and `studio-render`, replace ~30 lines per site.
- **Risk:** low — verify exact key order/formatting in `sim-studio/tests/suite.rs:125` and `studio-render/tests/dcc_cli_usd.rs:201`.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** RW2 / R43 (`serde_json` replace-in-house -> `foundation::json`).

### D28: Atomic file staging / write-and-rename helpers
- **Job:** Writing output files atomically via a temporary sibling file followed by `fs::rename` so interrupted writes never leave corrupt targets.
- **Implementations:**
  - A: `domains/render/path-tracer/src/config.rs:407-446` (`write_scratch_artifact`: creates `{safe_name}.tmp.{pid}` with `create_new(true)`, refuses symlinks and scratch-root escapes, renames, cleans up on error).
  - B: `domains/render/path-tracer/src/color_pipeline.rs:113-130` (`try_store_cached_aces2_lut65`: writes `...tmp.{pid}` in `temp_dir()`, ignores rename/cleanup errors).
  - C: `domains/render/render/examples/capture_swatch.rs:195-218` (`write_atomic`: writes `{name}.tmp.{pid}` via `fs::write`, renames).
  - D: `domains/sim/matrix-lang/src/document.rs:175-190` (`NotebookDocument::save`: creates `{path}.partial` with `create_new(true)` — blocks save if stale `.partial` exists — then renames).
  - E: `domains/render/path-tracer/examples/cleaning.rs:354` (inline `.part` rename).
  - F: `core/foundation/src/free_file.rs:8` (`write_beside`, cross-slice).
- **How they differ:** Five ad-hoc write-and-rename implementations inside this slice with different temp-file naming (`.tmp.{pid}` vs `.partial`), different collision handling (`create_new(true)` vs overwriting `fs::write` — note `.tmp.{pid}` can collide across threads in the same process!), different symlink checks, and inconsistent `sync_all()` / cleanup behavior.
- **Pros/cons:** Centralizing one atomic-write helper (with `(pid, atomic_seq)` temp naming, symlink rejection, and clean rollback on failure) in `core/foundation` removes subtle race conditions and platform quirks (especially Windows `rename` over existing file).
- **Recommended winner and why:** Standardize on a single `foundation` atomic-file-write utility (extending `core/foundation/src/free_file.rs`) and replace A–E with it.
- **Migration effort:** S — add/extend one helper in `core/foundation` and swap 5 call sites.
- **Risk:** low — preserve `matrix-lang/docs/CONTRACT.md`'s `.partial` blocking semantics only if tests explicitly assert it, or update the contract alongside the migration.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D29: Error-handling styles (`enum *Error` vs `Result<_, String>`) & crate lint config
- **Job:** Surfacing fallible library errors across public APIs and enforcing workspace lint rules.
- **Implementations:**
  - Error style A (~55 modules across all 10 crates): typed domain error enums (`VisError`, `BvhError`, `RenderError`, `SolverError`, `CfdError`, `MultiPhysicsError`, `SimError`, `StudioError`, etc.) implementing `Display + std::error::Error`.
  - Error style B (raw `Result<_, String>` on public library APIs): `domains/render/path-tracer/src/usd_rt.rs:76,164,442,459,467,495,1013,1878,2271`, `domains/render/path-tracer/src/color_pipeline.rs:34,132`, `domains/render/path-tracer/src/cleaning.rs:78`, `domains/render/path-tracer/src/studio.rs:1985,2034`, `domains/render/render/src/mesh.rs:43` (`Mesh::validate`), `domains/sim/matrix-lang/src/plot.rs:28,121` and `document.rs`.
  - Lint config: 9 of 10 crates use `[lints] workspace = true`; `domains/render/render/Cargo.toml:22-38` defines its own `[lints.clippy]` with 14 `= "allow"` overrides instead of inheriting workspace lints.
- **How they differ:** Callers of `path_tracer::usd_rt` (such as `studio-render` and `desktop-studio`) cannot match on failure variants (missing adapter vs bad USD vs I/O vs OOM) because everything is stringified into `Result<_, String>` — in `path-tracer/tests/cleaning.rs:235`, this even forced catching *all* `Err(e)` when trying to detect a missing GPU! Meanwhile `render/Cargo.toml` diverges from workspace lint policy.
- **Pros/cons:** Typed error enums allow programmatic handling, clean `From` composition, and preserve `std::error::Error::source()`; `Result<_, String>` loses structure and encourages brittle substring matching.
- **Recommended winner and why:** Standardize all public library APIs on typed error enums (`Display + std::error::Error`) — especially `path_tracer::usd_rt` (`RtError`) and `color_pipeline` (`ColorPipelineError`) — and switch `domains/render/render/Cargo.toml` to `[lints] workspace = true`.
- **Migration effort:** M — introduce `RtError` in `path-tracer`, update callers in `studio-render` and `desktop-studio`, and fix or locally `#[allow]` the clippy lints in `render`.
- **Risk:** low — compiler-checked API migration.
- **Crosses slice boundaries:** yes (`host/desktop-studio` calls `path_tracer::usd_rt` and `studio-render`).
- **Replacement-plan overlap:** none.

---

## Comments
Counts: C1 hack-normalizing: 2; C2 ignored/skipped tests without issue link: 5; C3 stale/misleading: 10.
Approximate TODO/FIXME/HACK/XXX markers in the slice: **0** in comments (**0** carry an issue link). *(Note: `domains/sim/fem/src/voxel_mesh.rs:528` has a local variable named `let mut todo = filled.to_vec();`, which is code, not a comment marker.)*

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C1 | `domains/sim/multiphysics/src/solver.rs:280` | `// Note sign convention: alpha2 > alpha1 curves bottom (layer 2) longer -> concave UP (+tip deflection when z is up -> Wait: m_th = E1 A1 (a1 dT - eps0) d1 > 0 -> check sign consistently in test!)` | Unresolved scratch-note ("Wait: ... check sign consistently in test!") creates doubt about sign conventions and encourages matching a test to the formula rather than deriving/fixing the physics sign. | rewrite |
| 2 | C1 | `domains/render/path-tracer/Cargo.toml:15` | `# libtest counts a runtime SKIP as a pass and captures its diagnostic.` | Normalizes runtime-skipping a test with exit 0 (via `harness = false`) without linking an issue or CI requirement for when the skipped path actually executes. | add issue link |
| 3 | C2 | `domains/render/render/tests/blend.rs:471-472` (callers `:484`, `:537`) | `// Only a machine with no adapter at all (not even a software one) gets here.` + `eprintln!("skipping GPU blend parity: no wgpu adapter ({e})");` | `gpu_blended_planes_match_cpu` and `gpu_blend_edge_alphas_and_conservation` silently return early and pass when `GpuPbrRenderer::new()` fails, with no issue link (and catches any init error, not just missing adapter). | add issue link (or fail closed like `tests/gpu_pbr.rs`) |
| 4 | C2 | `domains/render/path-tracer/tests/render_session_backend_switch.rs:31-35` | `eprintln!("SKIP render_session_backend_switch: {} has no hardware ray query", initial.adapter_name); return;` | Silently passes with exit 0 on adapters without hardware ray query, with no issue link or CI tracking reference. | add issue link |
| 5 | C2 | `domains/render/path-tracer/tests/cleaning.rs:99-105` | `eprintln!("without Open Image Denoise: {e}"); return;` | `a_lens_makes_the_helpers_noisy_and_the_cleaner_hears_so` silently returns and passes when `FORGE_NATIVE_ROOT` is unset and OIDN is missing, with no issue link. | add issue link |
| 6 | C2 | `domains/render/path-tracer/tests/cleaning.rs:235-238` | `Err(e) if backend == RenderBackend::Gpu => { eprintln!("without a graphics card: {e}"); return; }` | Silently skips and passes the GPU branch on **any** `Err(e)` (not just missing adapter) with no issue link; a real GPU shader/pipeline regression would silently report PASS. | add issue link (and narrow error match) |
| 7 | C2 | `domains/render/path-tracer/tests/tracing.rs:16,22` | `/// Ours, made with care and made quickly, and Embree if FORGE_FILM_EMBREE names its folder.` | Env-gated Embree oracle cross-check silently skips when `FORGE_FILM_EMBREE` is unset, without linking `REPLACEMENT-PLAN.md` B01/X4 or an issue tracking oracle CI coverage. | add issue link |
| 8 | C3 | `domains/render/render/Cargo.toml:6` | `description = "... a software rasterizer (Lambert and metallic-roughness PBR), glTF 2.0 loading, golden-image tests, and a Win32 window"` | Stale: omits `GpuPbrRenderer` (`wgpu`) and says "Win32 window" although `src/window.rs` now uses `window-input` for Win32 + Linux SDL3. | rewrite |
| 9 | C3 | `domains/render/render/Cargo.toml:14-15` | `# image is pinned below 0.25.6: later 0.25 releases need Rust 1.85+ (edition 2024) and this toolchain is 1.83.` | Stale toolchain/edition claim: Forge workspace is `rust-version = "1.89"` and edition 2024 (`Cargo.toml:14`, `render/ROADMAP.md:5`). Could mislead agents into avoiding edition-2024 features or keeping an obsolete pin. | rewrite |
| 10 | C3 | `domains/render/render/src/lib.rs:1-3` | `//! Broadsword's renderer (Stage 4). Drawing is software, into a Framebuffer. The Lambert path (Renderer::render) uses only the standard library.` | Stale: omits `GpuPbrRenderer` (`src/gpu_pbr.rs`, 1,630 LOC), and `src/math.rs` now delegates to `foundation` (not std-only). | rewrite |
| 11 | C3 | `domains/render/render/README.md:229` | `- The viewer is Win32 only and its window cannot be resized.` | Contradicts line 7 of the same file (`an SDL3 window on Linux`) and `src/window.rs:1-2` (cross-platform Win32 + SDL3). | rewrite |
| 12 | C3 | `domains/render/render/examples/car.rs:207` (also `replay.rs:155`, `spin.rs:129`) | `fail("the window viewer is Windows-only; use --frames N", 1);` (under `#[cfg(not(windows))]`) | Stale platform restriction: `render::window` is gated `#[cfg(any(windows, target_os = "linux"))]` and works on Linux via SDL3. | rewrite |
| 13 | C3 | `domains/sim/sim-studio/src/lib.rs:3` | `//! Orchestrates the five groups/sim/* solvers (fem, cfd, multiphysics, block-sim, matrix-lang)...` | Stale repo path: crates moved from `groups/sim/*` to `domains/sim/*` (`sim-studio/tests/suite.rs:89` even asserts `!spec.contains("groups/")`). | rewrite |
| 14 | C3 | `domains/sim/block-sim/docs/CONTRACT.md:3` | `1. Strict std-only crate under projects/forge/groups/sim/block-sim (ADR 0004 compliant).` | Stale path (`domains/sim/block-sim`) and false `std`-only claim (`Cargo.toml` depends on `nodegraph` -> `wasmi` and `numerics` -> `faer`). | rewrite |
| 15 | C3 | `domains/sim/fem/docs/CONTRACT.md:3` | `1. Strict std-only crate under projects/forge/groups/sim/fem (ADR 0004 compliant).` | Stale path (`domains/sim/fem`) and false `std`-only claim (`Cargo.toml` depends on `foundation`, `numerics` -> `faer`, and `threads`). | rewrite |
| 16 | C3 | `domains/render/path-tracer/src/usd_rt.rs:2789` | `// Old denoise_hdr_with_mode replaced by RenderSession::denoise_cached.` | Tombstone comment referring to a deleted function; adds noise with no behavioral information. | delete |
| 17 | C3 | `domains/render/path-tracer/src/usd_rt.rs:890,2804` | `// If the USD stage authored zero lights (e.g. Pixar Kitchen_set.usd layout stage)...` / `// Interior architectural stage (e.g. Pixar Kitchen_set.usd): place physical camera...` | References restricted `Kitchen_set` fixture slated for P0 removal (`REPLACEMENT-PLAN.md` N07 / RW0) and documents asset-specific framing heuristics (`0.56, 0.42, 0.76`). | rewrite |

### Suspicious-looking comments that should be KEPT
1. **`domains/render/path-tracer/src/tree_build.rs:61-62`** — `/// So many are asked first whether a cut is worth it, and this much worse may it look for them. With more than [TRUST] what they say is good enough for the cut itself.`
   - *Why keep:* Contains the phrase "good enough", which looks hack-normalizing on a keyword scan, but actually documents the deliberate SAH sampling threshold (`TRUST = 4096`) where statistical sampling is mathematically sound for BVH spatial-split selection.
2. **`domains/sim/cfd/src/solver.rs:274-275`** — `// Relaxed atomics let the bands share one field in safe code. The barrier after each colour orders every cross-band read.`
   - *Why keep:* "Relaxed atomics" often raises red flags, but this comment documents the exact concurrency invariant justifying `Ordering::Relaxed` (disjoint red/black writes paired with a `Barrier` between colors establishing happens-before).
3. **`domains/sim/cfd/src/riemann_exact.rs:370`** (and **`domains/render/adaptive-render/src/bounding_sphere.rs:76`**) — `// Bisection fallback. The residual is monotone increasing in p and is...` / `// Overflow- and underflow-safe fallback for extreme coordinates.`
   - *Why keep:* Uses "fallback", which can look like a hacky workaround, but documents a proven mathematical guarantee (monotone bracket convergence for exact Riemann pressure / overflow-safe Euclidean distance scaling).

---

## Notes
- **Scope verified:** All 10 crates in `domains/render/` and `domains/sim/` were scanned across `src/`, `shaders/`, `tests/`, `examples/`, `docs/`, and `Cargo.toml`, plus targeted cross-slice reads in `core/{foundation,adaptive-geom,numerics,scene}`, `platform/{gpu,color,mediaio,model-import}`, and `host/desktop-studio` to confirm boundaries.
- **Areas for other slices to check:**
  - **Core/Platform (`core/foundation`, `platform/gpu`, `platform/color`, `platform/mediaio`, `core/numerics`):** Many high-value consolidations in this slice (`D01`, `D02`, `D04`, `D05`, `D06`, `D09`, `D12`, `D13`, `D15`, `D19`, `D20`, `D22`, `D27`, `D28`) converge on `core/*` and `platform/*` already having canonical homes (`flat_toml`, `f16`, `json`, `free_file`, `visbuffer`, `color::linear`, `mediaio::denoise`, `numerics::{ode,sparse,dense}`), and ~15 other domain crates outside `render`/`sim` duplicate the same `src/config.rs` (`broadsword.toml`) parser.
  - **Desktop Studio (`host/desktop-studio`):** `src/adaptive_render_bridge.rs` is the sole external consumer of `adaptive-render`'s 5 standalone geometry modules (`D02`), while `src/lib.rs` and `src/sculpt.rs` use `gpu::visbuffer::GpuVisBufferRenderer` (`D01`).
  - **Physics (`domains/physics/rigid-body`, `domains/physics/fluids`):** Both also carry local ray-AABB helpers (`D09`).
- **Build/test execution:** Per read-only audit rules, no files in the Forge or Broadsword worktrees were modified and no `cargo` or state-changing `git` commands were executed.
