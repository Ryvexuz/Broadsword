# Slice s06-physics: Forge domains: physics
Audited commit: forge b72d6b27 / broadsword main. Scope: all 7 crates under `domains/physics/` (`crash-sim`, `crash-sim-core`, `crash-sim-io`, `destruction`, `fluids`, `rigid-body`, `soft-body`), including `src/`, `tests/`, `examples/`, `shaders/`, `broadsword.toml`, and `validation/*.py`, cross-checked against lower-layer crates (`core/foundation`, `core/numerics`, `core/threads`, `platform/bodies`, `platform/destruction-kit`, `platform/mediaio`). Number of duplications found: 21.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | Flat/strict TOML config parsing (`broadsword.toml`) | 4 | `core/foundation/src/flat_toml.rs` | M | low | yes | high |
| D02 | Scratch-dir discovery, safe paths & bounded file reads | 4 | `core/foundation` (`native.rs` + shared path/read helper) | M | med | yes | high |
| D03 | 3D math types (`Vec3`/`Mat3`/`Quat`/`Aabb`/`Plane`) & tangent basis | 6+ | `core/foundation` (`DVec3`/`DMat3`/`DQuat`/`DAabb3`) | L | med | yes | high |
| D04 | Exact polyhedral mass & inertia integration (`MassProps`) | 4 | Single shared `MassProps` in lower layer | M | med | yes | high |
| D05 | 3x3 symmetric Jacobi eigenvalue solver | 5 | Shared 3x3 Jacobi in `core/numerics` or `core/foundation` | S | low | yes | med |
| D06 | 3D convex half-space clipping & Voronoi cells | 4 | Shared convex slicer in `core/mesh-kernel` or `platform/destruction-kit` | L | med | yes | high |
| D07 | Rigid-body engines & `platform/bodies` adapters | 4 | `platform/bodies` (+ shared adapter helper; keep `BuiltinPgs` as test oracle only) | L | high | yes | high |
| D08 | Sparse CSR matrix & PCG linear solver | 2 | `core/numerics/src/sparse.rs` (after porting unscaled recheck) | S | low | yes | high |
| D09 | Spatial hashing & broadphase structures | 4 | `core/foundation/src/spatial_hash.rs` (keep SPH 2D grid specialized) | M | low | yes | med |
| D10 | Duplicate `LsDynaDeck` struct & `World`/`Backend` facade in `crash-sim` | 2 (×2) | `crash-sim-core` canonical types (`ls_deck::LsDynaDeck`, parameterized `world::World`) | S | low | no | high |
| D11 | Base64 codec & JSON string escaping | 3 | `core/foundation/src/{base64_codec.rs, json.rs}` | S | low | yes | med |
| D12 | Deterministic PRNGs (`SplitMix64` / `xorshift64*` / `Lcg`) | 8+ | `core/foundation/src/rng.rs` | S | low | yes | med |
| D13 | Canonical float bit normalization & deterministic state hashing | 4 | Shared canonical float helpers in `core/foundation/src/hash.rs` | S | low | yes | med |
| D14 | Parallel execution & worker count sizing | 3 | `core/threads` (`Pool::shared()`, `threads::each`, `threads::scope`) | M | med | yes | high |
| D15 | Temporary file / directory creation & cleanup | 4 | Shared `PrivateTempDir` in `core/foundation` | S | low | yes | high |
| D16 | Error handling conventions (`String` vs crate vs module enums) | 3 | Unified crate-level typed `enum <Crate>Error` | L | med | yes | med |
| D17 | Cross-platform deterministic transcendental math | 3 | `libm` where cross-OS bit determinism is required | M | med | yes | med |
| D18 | Ray-AABB intersection queries | 3 | `core/foundation/src/intersect.rs` (with slab interval helper) | S | low | yes | low |
| D19 | Perf benchmark harnesses & test infrastructure helpers | 7+ | Expanded `core/foundation/src/bench.rs` + shared test helpers | M | low | yes | med |
| D20 | Soft-body deformable solvers (CPU XPBD vs CPU/GPU NeDO) | 2 | Keep both, on purpose (governed by REPLACEMENT-PLAN A01) | L | high | yes | med |
| D21 | Explicit node-beam force accumulation in `crash-sim` solvers | 3 | Shared beam-force kernel in `crash-sim-core/src/solver.rs` | S | med | no | med |

## Findings

### D01: Flat/strict TOML configuration parsing (`broadsword.toml` and orchestration root)
- **Job:** Parsing strict flat `key = value` TOML configuration files (`broadsword.toml` / `forge.toml`) with byte limits, line-ending validation, duplicate/unknown key rejection, and strict numeric literal parsing.
- **Implementations:**
  - A: `core/foundation/src/flat_toml.rs:1-672` — shared workspace flat TOML parser (`parse_flat_toml`, `FlatTomlOptions`, `FlatTomlError`) with line-numbered errors, section policy, size cap, and float/int/bool/array support.
  - B: `domains/physics/fluids/src/config.rs:111-180, 443-515, 668-770` — custom `FluidsConfig::parse_strict_toml`, `parse_strict_f64`, and `parse_orchestration_root_toml`.
  - C: `domains/physics/rigid-body/src/settings.rs:188-498, 1025` — near-verbatim clone of B (`parse_flat_toml_internal`, `parse_strict_toml`, `parse_strict_f64`, `parse_orchestration_root_toml`).
  - D: `domains/physics/destruction/src/config.rs:78-140, 155-252` — third custom parser (`parse_narrow_toml`, `parse_scalar`, `req_usize`, `req_f64`). Additionally, `domains/physics/soft-body/broadsword.toml:1-40` is a dead copy of `rigid-body/broadsword.toml` that nothing loads (instead `domains/physics/soft-body/src/multibody.rs:15-57` hardcodes `default_rigid_settings()` with mismatched `rigid31_max_steps: 2_000_000` vs `200000` in the TOML file).
- **How they differ:** B and C reject CRLF on crate configs (`reject_non_lf_line_breaks`), allow CRLF on orchestration configs, reject subnormal floats and nonzero-to-zero underflows, and require string-quoted floats (`"0.01"`). D accepts CRLF (rejects only bare CR), rejects backslash escapes inside strings, and takes unquoted floats. A (`foundation::flat_toml`) supports standard TOML typed values with `SectionPolicy::Only(&[])`, `max_bytes`, and strict `NonFiniteNumber`/`NumberOutOfRange` errors, and is not used by any of B, C, or D.
- **Pros/cons:** A: one audited parser for the entire workspace, typed values, clear line-numbered errors; lacks a strict-LF-only option flag today. B/C: battle-tested negative tests, but ~400 lines of duplicated parser code per crate (`fluids` doesn't even depend on `foundation`). D: simpler, but subtly divergent escape/line-ending rules.
- **Recommended winner and why:** `core/foundation/src/flat_toml.rs`. Add any missing strictness knobs (optional LF-only mode, subnormal rejection helper `parse_strict_f64`) to `foundation::flat_toml` and migrate `fluids`, `rigid-body`, and `destruction` onto it. Delete the unread `soft-body/broadsword.toml` or load it cleanly instead of duplicating `Rigid31Settings`.
- **Migration effort:** M — add `foundation` dep to `fluids`, port ~3 config modules and their negative-syntax error mappings.
- **Risk:** low — all three crates have exhaustive unit/acceptance tests for malformed TOML inputs.
- **Crosses slice boundaries:** yes (`core/foundation`; likely also duplicated in other Node 3.x / platform crates).
- **Replacement-plan overlap:** none.

### D02: Scratch directory discovery, symlink-safe relative path validation, and bounded file reading
- **Job:** Resolving the workspace/scratch root (`forge.toml` / `broadsword.toml` / env vars), validating relative paths against traversal/symlinks/reparse points, reading size-bounded files safely, and writing scratch artifacts.
- **Implementations:**
  - A: `core/foundation/src/native.rs:1148-1180` (`resolve_scratch_dir`) + `core/foundation/src/path.rs:10-40` (`canonicalize`, `plain`) — used by `domains/physics/destruction/src/config.rs:255-259`.
  - B: `domains/physics/fluids/src/config.rs:619-665, 775-965` (`check_no_reparse_point`, `validate_relative_path`, `resolve_fluids_scratch_fallback`, `discover_broadsword_root`, `read_bounded_utf8`, `open_safe_under_root`) + `domains/physics/fluids/src/harness.rs:351-570` (`RunArtifactWriter::write_exclusive_file`, `create_exclusive_run_dir`, `read_bounded_file` — a second bounded reader in the same crate!).
  - C: `domains/physics/rigid-body/src/settings.rs:500-900` (`validate_relative_path`, `ensure_not_symlink`, `read_bounded_no_symlink`, `open_safe_under_root`, `resolve_rigid_scratch_fallback`, `discover_broadsword_root`) — near-verbatim duplicate of B.
  - D: `domains/physics/destruction/src/config.rs:65-76, 245-294` (`validate_rel_path`, `load_from_crate_dir`, `write_scratch_artifact`) and `domains/physics/crash-sim-io/src/lsdyna.rs:31` (`validate_include_path`).
- **How they differ:** B and C check `symlink_metadata` and reject Windows reparse points + Unix symlinks on every path component, and fall back to `FORGE_SCRATCH_DIR` / `BROADSWORD_SCRATCH_DIR` / `CARGO_TARGET_TMPDIR` / `<temp>/forge-scratch`. D (`destruction`) delegates scratch resolution to `foundation::native::resolve_scratch_dir`, but its `load_from_crate_dir` uses `fs::metadata` (following symlinks!) and its `write_scratch_artifact` writes to `{name}.tmp.<pid>` + `fs::rename` instead of `create_new(true)`. B even duplicates `read_bounded_utf8` (`config.rs:941`) and `read_bounded_file` (`harness.rs:547`) inside `fluids`.
- **Pros/cons:** A: centralized in `core/foundation`, handles Windows `\\?\` prefix stripping via `foundation::path::canonicalize`. B/C: stronger symlink/reparse/containment defense, but ~350 lines duplicated between `fluids` and `rigid-body` and both use raw `std::fs::canonicalize` instead of `foundation::path::canonicalize`. D: misses symlink checks on config load.
- **Recommended winner and why:** Promote B/C's symlink-safe relative path validation, `open_safe_under_root`, and `read_bounded_no_symlink` into `core/foundation/src/path.rs` (using `foundation::path::canonicalize`), and standardize scratch discovery on `foundation::native::resolve_scratch_dir`.
- **Migration effort:** M — extract ~200 lines into `core/foundation` and wire `fluids`, `rigid-body`, `destruction`, and `crash-sim-io/src/lsdyna.rs` to call it.
- **Risk:** medium — security-sensitive path containment and Windows reparse-point semantics require keeping existing negative tests passing on both Linux and Windows.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D03: 3D math types (`Vec3`, `Mat3`, `Quat`, `Aabb`, `Transform`, `Plane`) and ad-hoc array algebra
- **Job:** Representing 3D vectors, 3x3 matrices, quaternions, AABBs, rigid transforms, planes, and orthonormal tangent bases in `f64`/`f32`.
- **Implementations:**
  - A: `core/foundation/src/{vec.rs, mat.rs, quat.rs, aabb.rs, transform.rs, intersect.rs}` — canonical `DVec3`, `DMat3`, `DQuat`, `DAabb3`, `Vec3`, `DVec3::orthonormal_perp_pair` (`vec.rs:290`). Aliased cleanly by `domains/physics/crash-sim-core/src/vec3.rs:3` (`pub use foundation::vec::DVec3 as Vec3;`) and `domains/physics/destruction/src/voronoi.rs:8`.
  - B: `domains/physics/rigid-body/src/lib.rs:144-777` — ~630 lines of custom newtype structs (`Vec3`, `Quat`, `Mat3`, `Aabb`, `Transform`) forwarding every method one-by-one to `foundation::{DVec3, DQuat, DMat3, DAabb3}`. This forces `domains/physics/soft-body/src/math.rs:11-31` and `domains/physics/soft-body/src/spatial_hash.rs:5-31` to write conversion shims AND allocate/copy whole `Vec<(DVec3, DVec3)>` (`aabbs_scratch`) and `Vec<DVec3>` (`points_scratch`) on every spatial-hash rebuild.
  - C: `domains/physics/destruction/src/convex_plane_slice.rs:35-112, 147, 413` — bespoke `pub struct Vec3`, `pub struct Plane`, and `plane_basis` inside the SAME crate where `destruction/src/voronoi.rs:8` aliases `foundation::vec::DVec3 as Vec3`.
  - D: Duplicate `Plane` structs inside `crash-sim-core`: `domains/physics/crash-sim-core/src/collide.rs:21` AND `domains/physics/crash-sim-core/src/model.rs:206` (two distinct `pub struct Plane { pub point: Vec3, pub normal: Vec3 }` definitions in the same crate).
  - E: Per-module raw `[f64; 3]` / `[[f64; 3]; 3]` / `[f32; 3]` algebra helpers (`add`, `sub`, `dot`, `cross`, `scale`, `norm`, `mat_mul`, `det`, `transpose`): `domains/physics/rigid-body/src/mass_props.rs:15-150`, `domains/physics/destruction/src/impact_impulse.rs:325-395`, `domains/physics/soft-body/src/shape_matching.rs:107-225`, `domains/physics/soft-body/src/nedo_backend.rs:1600-1635`, `domains/physics/crash-sim-core/src/ls_deck.rs:644-660`, `domains/physics/crash-sim-core/src/solver_m5.rs:26-140`, and `domains/physics/fluids/src/{levelset.rs, volume.rs, diagnostics.rs, smoke.rs}` (which does not depend on `foundation`).
  - F: Five separate orthonormal tangent-basis implementations: `domains/physics/rigid-body/src/contact.rs:123` (`compute_tangent_basis`), `domains/physics/rigid-body/src/joints.rs:96` (`orthonormal_perp_pair`), `domains/physics/destruction/src/convex_plane_slice.rs:413` (`plane_basis`), `domains/physics/crash-sim-core/src/sim/voronoi_solid.rs:291` (`plane_axes`), vs `core/foundation/src/vec.rs:290` (`orthonormal_perp_pair`, wrapped by `domains/physics/soft-body/src/math.rs:200`).
- **How they differ:** `rigid-body`'s `Mat3` is column-major (wrapping `DMat3`), while `mass_props.rs`, `solver_m5.rs`, and `shape_matching.rs` use row-major `[[f64; 3]; 3]`. `rigid-body/src/contact.rs:123` picks `Z` as fallback axis while `joints.rs:96` picks `Y`, and `plane_basis`/`plane_axes` pick the smallest-magnitude component. `rigid-body::Vec3` breaks zero-cost interop with `foundation::spatial_hash` in `soft-body`.
- **Pros/cons:** A: zero-copy interop across the entire workspace, single tested implementation. B: adds 630 lines of boilerplate and forces per-frame `Vec` copies in `soft-body`. C/D/E/F: fragmented conventions (row vs col major, `Vec3` vs `[f64; 3]`), duplicate bug surface.
- **Recommended winner and why:** `core/foundation` math types (`DVec3`, `DMat3`, `DQuat`, `DAabb3`, `Vec3`, `orthonormal_perp_pair`), using `pub use foundation::vec::DVec3 as Vec3;` where `Vec3` naming is needed (as `crash-sim-core/src/vec3.rs` already does). Unify `crash-sim-core`'s two `Plane` structs into one.
- **Migration effort:** L — touches `rigid-body` public API (and downstream `soft-body`), `destruction/src/{convex_plane_slice.rs, impact_impulse.rs}`, `crash-sim-core`, and adds `foundation` to `fluids`.
- **Risk:** medium — row-major vs column-major matrix indexing mistakes (`solver_m5.rs`, `mass_props.rs`, `shape_matching.rs`) must be guarded by existing numerical tests.
- **Crosses slice boundaries:** yes (`core/foundation`, `platform/bodies/src/math.rs`, `platform/destruction-kit`).
- **Replacement-plan overlap:** none.

### D04: Exact polyhedral mass & inertia integration (`MassProps`)
- **Job:** Computing exact mass, volume, center of mass, centroidal 3x3 inertia tensor, principal moments/axes, and parallel-axis combinations for closed triangle meshes and solid primitives.
- **Implementations:**
  - A: `platform/destruction-kit/src/mass_props.rs:42-568` — Mirtich/Eberly polyhedral integration, `MassProps`, `MassError`, `compute`, `merge`, `merge_all`, `jacobi_eigen_symmetric`, SPD + triangle-inequality validation. Re-exported directly by `domains/physics/destruction/src/lib.rs:17` (`pub use destruction_kit::{mass_props, quickhull, support_graph};`) and tested in `domains/physics/destruction/tests/mass_props.rs`.
  - B: `domains/physics/rigid-body/src/mass_props.rs:23-650` — full independent Mirtich/Eberly implementation (`MassProps`, `Principal`, `MassError`, `from_triangle_mesh`, `solid_box`, `solid_sphere`, `solid_cylinder`, `solid_capsule`, `combine`, `translated`, `rotated`, `inertia_about`, `jacobi_eigen`, compensated summation), tested in `domains/physics/rigid-body/tests/mass_props.rs`.
  - C: `domains/physics/destruction/src/voronoi.rs:94-160` — inline tetrahedral divergence-theorem volume/CoM/inertia loop inside a crate that already re-exports A (`destruction_kit::mass_props`)!
  - D: `domains/physics/crash-sim-core/src/sim/voronoi_solid.rs:645-700` — fourth inline divergence-theorem volume/CoM/inertia loop for Voronoi debris cells.
  - (Also note `domains/physics/rigid-body/src/body.rs:201` `compute_default_inertia` for box/sphere/capsule/tet/hull and `platform/bodies/src/shape.rs` `Mass` in `f32`.)
- **How they differ:** A stores `volume`, `principal_moments`, and `principal_axes` eagerly and checks `I0 + I1 >= I2`; B computes `principal()` lazily, uses ordered compensated summation for far-from-origin precision, verifies watertight manifold topology (`is_closed`), and includes analytic primitives + `translated`/`rotated`/`inertia_about`. C and D compute `[ixx, iyy, izz, ixy, ixz, iyz]` inline without reusing A or B (and D shifts to the centroid via parallel-axis subtraction after integrating about the origin, risking cancellation for far-from-origin meshes!).
- **Pros/cons:** A: already in `platform/`, has `merge_all` for thousands of fragments and SPD checks. B: richer API (analytic primitives, transforms, compensated summation, strict closure check). C/D: unnecessary inline copies; D has worse far-from-origin numerical conditioning.
- **Recommended winner and why:** Merge A and B into a single authoritative `f64` `mass_props` module in a lower layer (`core/mesh-kernel` or `core/numerics` so `platform/destruction-kit`, `rigid-body`, `destruction`, and `crash-sim-core` can all depend on it within the 4-layer DAG), keeping B's analytic primitives, transforms, closure check, and compensated summation plus A's `merge_all` and SPD checks. Retire B, C's inline loop, and D's inline loop.
- **Migration effort:** M — unify struct fields/error variants, update `destruction/src/voronoi.rs`, `crash-sim-core/src/sim/voronoi_solid.rs`, `rigid-body`, and `platform/destruction-kit`.
- **Risk:** medium — bit-exact checksum tests in `crash-sim` and `destruction` may see 1-ULP inertia differences if integration order changes.
- **Crosses slice boundaries:** yes (`platform/destruction-kit`, `platform/bodies`, `core/mesh-kernel`).
- **Replacement-plan overlap:** none.

### D05: 3x3 symmetric eigenvalue solver (Cyclic Jacobi)
- **Job:** Computing eigenvalues and orthonormal eigenvectors of a 3x3 real symmetric matrix deterministically without external LAPACK dependencies.
- **Implementations:**
  - A: `core/numerics/src/dense.rs:794` (`DMatrix::symmetric_eigen_jacobi`) — general heap-allocated `NxN` cyclic Jacobi.
  - B: `domains/physics/rigid-body/src/mass_props.rs:651-710` (`jacobi_eigen`) — stack 3x3 cyclic Jacobi, max-entry normalization to avoid overflow/underflow, 50 sweeps, `1e-14` tol.
  - C: `platform/destruction-kit/src/mass_props.rs:574-650` (`jacobi_eigen_symmetric`, re-exported via `destruction`) — stack 3x3 cyclic Jacobi, Frobenius convergence check, ascending `total_cmp` sort, right-handed `det = +1`.
  - D: `domains/physics/crash-sim-core/src/solver_m5.rs:242-310` (`sym_eigen`) — stack 3x3 cyclic Jacobi for Neo-Hookean tet stretch tensor using `libm::sqrt`.
  - E: `domains/physics/soft-body/src/shape_matching.rs:233-282` (`smallest_eigenvector`) — stack 3x3 cyclic Jacobi (64 sweeps, `1e-32` tol) to flip reflections during polar decomposition.
- **How they differ:** B normalizes the input by `max_abs` (safe near `1e300` or `1e-300`), while C/E do not normalize first and can overflow/underflow on squared entries. D uses `libm::sqrt` for cross-OS determinism and fixed sweep counts. B returns unsorted pairs (sorted by caller with deterministic sign convention); C sorts ascending and enforces `det = +1`; E only returns the smallest eigenvector.
- **Pros/cons:** A allocates `Vec`s so it is unsuitable for inner physics loops (e.g., per-tet in `solver_m5.rs`). B's overflow-safe scaling + C's deterministic ascending/right-handed output is strictly better than any individual copy.
- **Recommended winner and why:** Add a stack-allocated, overflow-safe, deterministic `sym_eigen_3x3` (returning ascending eigenvalues and right-handed eigenvectors) to `core/foundation/src/mat.rs` (`DMat3`) or `core/numerics/src/dense.rs`, and replace B, C, D, and E.
- **Migration effort:** S — add one ~70-line function and swap 4 internal call sites.
- **Risk:** low — all 4 call sites have thorough unit tests (including repeated eigenvalues and extreme scales).
- **Crosses slice boundaries:** yes (`core/numerics`, `core/foundation`, `platform/destruction-kit`).
- **Replacement-plan overlap:** none.

### D06: 3D convex half-space plane clipping and Voronoi cell partitioning
- **Job:** Clipping a closed 3D convex polyhedron against a half-space plane, capping the cut face with outward winding, and intersecting half-spaces to form 3D Voronoi cells.
- **Implementations:**
  - A: `platform/destruction-kit/src/convex.rs` (`PolygonSoup`, `clip_soup_halfspace`, `make_box_soup`) — used by `domains/physics/destruction/src/voronoi.rs:6, 191`.
  - B: `domains/physics/destruction/src/convex_plane_slice.rs:224, 462` (`ConvexPoly`, `slice`) — second complete Sutherland-Hodgman + cap-face convex half-space slicer in the **same crate** (`destruction`), with its own `Vec3`/`Plane`, returning both halves (`above`, `below`), canonical edge splitting, and rational pseudo-angle cap sorting (zero transcendentals).
  - C: `domains/physics/crash-sim-core/src/sim/voronoi_solid.rs:43, 343-560` (`Solid`, `clip_halfspace`, `clip_triangle`, `cap_hole`, `hull_2d`, `partition`) — third triangle-mesh half-space clipper + R3-seeded Voronoi cell partitioner.
  - D: `platform/destruction-kit/src/clip.rs:56` (`Solid::clip`) — fourth polygon-with-holes half-space clipper used by `destruction-kit/src/fracture.rs`.
- **How they differ:** A stores polygon soup (duplicated vertices per face, deduplicated only later in `destruction/src/voronoi.rs:53` with `O(V^2)` scan). B keeps indexed vertices, merges edges canonically, drops slivers (`SLIVER_VOLUME_FRACTION`), and produces both sides in one pass without transcendentals. C clips triangulated convex hulls one triangle at a time and caps holes via 2D convex hull (`hull_2d`). D preserves non-convex faces with holes via directed edge loops.
- **Pros/cons:** B is the cleanest, most numerically robust convex half-space clipper (fail-closed, indexed vertices, canonical edge cuts, no `O(V^2)` dedup). D is legitimately needed for general non-convex meshes with holes. A and C duplicate convex half-space clipping with weaker data structures (`PolygonSoup` vertex duplication in A; retriangulation + 2D hull per clip in C).
- **Recommended winner and why:** Standardize 3D convex half-space clipping on B's algorithm (rebased onto `foundation::vec::DVec3`), housed in `core/mesh-kernel` (so both L1 `platform/destruction-kit` and L2 `crash-sim-core` / `destruction` can share it without violating the DAG). Keep D (`destruction-kit/src/clip.rs`) solely for non-convex/holed meshes.
- **Migration effort:** L — move `convex_plane_slice` to `core/mesh-kernel` on `DVec3`, then adapt `destruction/src/voronoi.rs`, `destruction-kit/src/convex.rs`, and `crash-sim-core/src/sim/voronoi_solid.rs`.
- **Risk:** medium — Voronoi cell vertex ordering / golden tests in `crash-sim/tests/voronoi*.rs` and `destruction/tests/` will need careful equivalence verification.
- **Crosses slice boundaries:** yes (`platform/destruction-kit`, `core/mesh-kernel`).
- **Replacement-plan overlap:** none.

### D07: Rigid-body simulation backends and `platform/bodies` adapters
- **Job:** Stepping rigid bodies with collision detection, contacts, joints, and infinite ground/wall planes.
- **Implementations:**
  - A: `domains/physics/rigid-body/src/own_backend.rs:39-446` (`OwnBackend`, `RigidBackend::Bodies`) — default production backend wrapping `platform/bodies` (`f32`), including an infinite-plane workaround (`const ENDLESS: f32 = 4_194_304.0`, 8-corner `Hull::of`, `quat_between(Small::Y, normal)` at lines 23, 130-145).
  - B: `domains/physics/rigid-body/src/{step.rs:13, broadphase.rs, gjk.rs, epa.rs, contact.rs, joints.rs, query.rs}` (`RigidBackend::BuiltinPgs`) — a complete second `f64` rigid-body engine (SAP broadphase, GJK/EPA, sequential-impulse PGS solver, joints, ray/shape queries) compiled into the same crate and kept as a determinism oracle.
  - C: `domains/physics/crash-sim/src/debris.rs:19-70` — second independent `platform/bodies` adapter duplicating A's exact `ENDLESS = 4_194_304.0` 8-corner plane-block construction (`block()` at line 51) and `f64`↔`f32` conversion shims (`small`/`large`).
  - D: `domains/physics/destruction/src/{settle.rs:36, impact_impulse.rs, joints.rs, handoff.rs}` — standalone symplectic-Euler AABB contact settler + closed-form impulse solver + weld-joint world (`RigidWorldState`), duplicating rigid-body dynamics independently of `rigid-body` and `platform/bodies`.
  - (Also note dev-only `domains/physics/rigid-body/tests/rapier/mod.rs` wrapping `rapier3d` for comparison benchmarks.)
- **How they differ:** A and C both use `platform/bodies` (`f32`, CCD, sleep, trimeshes), differing only in how they adapt shapes/planes/errors. B is pure `f64` without trimesh/CCD/sleep, used for `R31T` golden replay verification. D is an `O(N^2)` AABB-only settler in `f64` using Euler-vector orientation (`b.euler`) instead of quaternions.
- **Pros/cons:** `platform/bodies` is the fast, full-featured production engine. Duplicating the `ENDLESS` plane-block hack across A and C means any `platform/bodies` plane/scale fix must be applied in two places. Shipping B (`BuiltinPgs`, ~4,000+ lines) unconditionally in the production `rigid-body` crate bloats compile time and API surface. D's `O(N^2)` AABB settler cannot handle non-box collisions accurately.
- **Recommended winner and why:** Standardize production rigid-body simulation on `platform/bodies` (adding a native half-space/plane collider or a shared `bodies` plane helper to eliminate the duplicated `ENDLESS` block in A and C). Gate `BuiltinPgs` behind a `determinism-oracle` feature or dev-only crate once `rapier3d` (R30) retires, and evaluate migrating `destruction/src/settle.rs` onto `rigid-body`/`platform/bodies`.
- **Migration effort:** L — native plane support in `platform/bodies` (S), gating `BuiltinPgs` (M), migrating `destruction` settling (L).
- **Risk:** high — `rigid-body` acceptance tests and `destruction` settling thresholds are sensitive to solver contact/sleep behavior.
- **Crosses slice boundaries:** yes (`platform/bodies`, `platform/game-physics`).
- **Replacement-plan overlap:** R30 (`rapier3d`, Wave RW1 / Phase 2 B5 — keep dev oracle until parity gate closes).

### D08: Sparse CSR matrix and Jacobi-PCG linear solver
- **Job:** Building a Compressed Sparse Row (CSR) matrix from `(row, col, val)` triplets, performing SpMV, and solving SPD sparse linear systems via Jacobi-preconditioned Conjugate Gradient (PCG).
- **Implementations:**
  - A: `core/numerics/src/sparse.rs:11-560` (`CsrMatrix`, `from_triplets`, `pcg`, `cholesky_solve_faer`) — already a direct dependency in `domains/physics/crash-sim-core/Cargo.toml:10` and already called by `domains/physics/crash-sim-core/src/solver_implicit.rs:78` (`LinearSolver::FaerCholesky`).
  - B: `domains/physics/crash-sim-core/src/sparse.rs:44-500` (`Csr`, `pcg`, `SparseError`) — an explicit historical copy of pre-monorepo `projects/numerics/src/sparse.rs` (`8132cfa`) made when `../numerics` could not be depended on in isolated worktrees. It has one behavioral improvement over A: an unscaled residual recheck (`accept` → `SparseError::Unrepresentable`) catching underflow when rescaling back from power-of-two scaling.
  - (Note: `domains/physics/fluids/src/pressure.rs:182` implements matrix-free SSOR-PCG on a structured 3D MAC grid; that is domain-specialized and not a CSR duplicate.)
- **How they differ:** A takes `(usize, usize, f64)` triplets into `CsrMatrix` and exposes both iterative (`pcg`, `bicgstab`) and direct (`cholesky_solve_faer`) solvers; B has private `Csr` fields, its own `SparseError`, and the `Unrepresentable` post-rescale residual check. Currently `solver_implicit.rs` maintains two separate matrix assembly/solve paths (B for `Pcg`, A for `FaerCholesky`) in the same crate!
- **Pros/cons:** A is the shared workspace numerics implementation; B is a forked copy that drifts from A, though B's `Unrepresentable` check is a genuine bugfix that A should adopt.
- **Recommended winner and why:** `core/numerics/src/sparse.rs`. Port B's unscaled residual recheck (`accept`) into `core/numerics/src/sparse.rs`, then remove `crash-sim-core/src/sparse.rs` and route `solver_implicit.rs`'s `LinearSolver::Pcg` through `numerics::sparse`.
- **Migration effort:** S — port ~30 lines of residual recheck to `core/numerics/src/sparse.rs`, update `solver_implicit.rs` and `crash-sim/tests/sparse.rs`.
- **Risk:** low — `crash-sim/tests/sparse.rs` and `crash-sim-core/tests/parallel_solver_parity.rs` directly verify bit-exact PCG and Cholesky parity.
- **Crosses slice boundaries:** yes (`core/numerics`).
- **Replacement-plan overlap:** R13 (`faer` kept in `core/numerics` for sparse direct solves).

### D09: Spatial hashing and broadphase acceleration structures
- **Job:** Partitioning 3D points or AABBs into spatial cells for O(1)/O(N) neighbor and collision-pair queries.
- **Implementations:**
  - A: `core/foundation/src/spatial_hash.rs` (`FlatAabbSpatialHash`, `FlatPointSpatialHash`, `point_candidate_pairs`) — used directly by `domains/physics/crash-sim-core/src/broadphase.rs:4` and wrapped by `domains/physics/soft-body/src/spatial_hash.rs:11, 86` (`AabbSpatialHash`, `PointSpatialHash`).
  - B: `domains/physics/crash-sim-core/src/thin_shell.rs:416-445, 670-810` — hand-rolled 21-bit packed integer cell key (`hash_cell`, `hash_cell_opt`, `sc_cells` sort+scan) for thin-shell self-contact inside the **same crate** that delegates `broadphase.rs` to `foundation::spatial_hash`.
  - C: `domains/physics/rigid-body/src/broadphase.rs:63` (`SapBroadphase`) — sweep-and-prune broadphase for `BuiltinPgs`, duplicating `platform/bodies/src/{broad.rs, tree.rs}`.
  - D: `domains/physics/fluids/src/sph.rs:772-855` — 2D bounded counting-sort grid + per-worker Verlet neighbor lists (`prepare_step`, `build_verlet_chunk`).
- **How they differ:** A uses flat CSR-style cell buckets with optional parallel cell extraction. B packs `(gx, gy, gz)` into 21-bit biased fields (`clamp(0, (1<<21)-1)`), silently clamping coordinates past `±2^20` cells into the same boundary bucket! `soft-body/src/spatial_hash.rs` adds an extra full-array copy on every `rebuild` solely because `rigid_body::Vec3 != foundation::vec::DVec3`. D is specialized for dense 2D bounded-tank SPH particles with Verlet skin reuse.
- **Pros/cons:** A is fast, tested, and unbounded (no 21-bit coordinate clamping bug). B risks silent bucket aliasing on large coordinates. D is heavily tuned for 2D SPH cache locality and should stay specialized.
- **Recommended winner and why:** Standardize 3D point/AABB spatial hashing on `core/foundation/src/spatial_hash.rs` (replace B in `thin_shell.rs`, eliminate `soft-body/src/spatial_hash.rs`'s copy buffers once D03 lands). Keep D (`sph.rs` 2D counting-sort Verlet grid) on purpose for SPH performance.
- **Migration effort:** M — swap `thin_shell.rs`'s self-contact broadphase to `FlatPointSpatialHash` and clean up `soft-body/src/spatial_hash.rs`.
- **Risk:** low — self-contact tests in `crash-sim/tests/thin_shell*.rs` cover behavior and checksums.
- **Crosses slice boundaries:** yes (`core/foundation`, `platform/bodies`).
- **Replacement-plan overlap:** none.

### D10: Duplicate `LsDynaDeck` struct and shadowed `World`/`Backend` facade in the `crash-sim` stack
- **Job:** Holding parsed LS-DYNA `.k` decks and exposing the agent-facing `World` (`step` / `observe` / `Backend`) API across `crash-sim-core`, `crash-sim-io`, and `crash-sim`.
- **Implementations:**
  - A1: `domains/physics/crash-sim-core/src/ls_deck.rs:277-293` (`pub struct LsDynaDeck`, 14 fields).
  - B1: `domains/physics/crash-sim-io/src/lsdyna.rs:1060-1075` (`pub struct LsDynaDeck`, the **exact same 14 fields**, shadowing the `pub use crash_sim_core::ls_deck::*;` at line 1 of the same file!).
  - A2: `domains/physics/crash-sim-core/src/world.rs:15-170` (`pub enum Backend { Legacy }`, `pub struct World`, `cube`, `load`, `load_car`, `step`, `observe`).
  - B2: `domains/physics/crash-sim/src/sim_compat.rs:28-145` (`pub mod world` re-implementing `Backend { Legacy, Plateau }`, `World`, `cube`, `load`, `load_car`, `step`, `observe`, `observe_with_reward` verbatim, then re-exported at `domains/physics/crash-sim/src/lib.rs:34` to shadow `crash_sim_core::world`).
  - (Also note `domains/physics/crash-sim/examples/crash_energy_a.rs:244` duplicating `profile_weights` from `domains/physics/crash-sim/src/cli/pulse_run.rs:174`.)
- **How they differ:** B1 is field-for-field identical to A1; it only exists so `lsdyna.rs` can attach an inherent `impl LsDynaDeck` in `crash-sim-io`. B2 copies `World`'s entire `step`/`observe` logic verbatim from A2 solely to pass `PlateauSolver` and `Some(debris_factory)` into `Sim::from_*_with_solver_and_debris`.
- **Pros/cons:** Having two identically named `LsDynaDeck` structs and two `World`/`Backend` types in the same crate family is a maintenance trap: a bug fix in `crash_sim_core::world::World::step` or `observe` silently misses `crash_sim::World`, and callers importing from `crash_sim_core::ls_deck` vs `crash_sim_io::lsdyna` get incompatible nominal types.
- **Recommended winner and why:** Keep `crash_sim_core::ls_deck::LsDynaDeck` (move inherent methods to free functions or an extension trait in `crash-sim-io`) and keep `crash_sim_core::world::World` (construct it via `World::from_sim` in `crash-sim/src/sim_compat.rs` instead of re-implementing `World`, `step`, and `observe`).
- **Migration effort:** S — delete ~130 lines across `crash-sim-io/src/lsdyna.rs` and `crash-sim/src/sim_compat.rs`.
- **Risk:** low — straightforward refactor with full compiler type-checking and existing integration tests.
- **Crosses slice boundaries:** no (internal to `domains/physics/crash-sim*`).
- **Replacement-plan overlap:** none.

### D11: Base64 codec and JSON string escaping
- **Job:** Encoding/decoding RFC 4648 Base64 buffers (glTF data URIs) and escaping JSON strings safely.
- **Implementations:**
  - A: `core/foundation/src/base64_codec.rs:1-40` (strict RFC 4648 encode/decode) and `core/foundation/src/json.rs` (`escape_json_string`, `parse_json`) — used by `domains/physics/soft-body/src/config.rs:3, 323` and `domains/physics/crash-sim/tests/gltf_export.rs:152`.
  - B: `domains/physics/crash-sim-io/src/gltf_export.rs:992-1015` — hand-rolled `fn base64(data: &[u8]) -> String`, plus a second hand-rolled base64 decoder in `domains/physics/crash-sim/tests/gltf_export.rs:155-175`, even though both crates already depend on `foundation`.
  - C: `domains/physics/crash-sim-io/src/gltf_export.rs:976-990` — hand-rolled `fn push_json_str(out: &mut String, s: &str)` duplicating `foundation::json::escape_json_string`.
- **How they differ:** `gltf_export.rs`'s `push_json_str` omits `\b` and `\f` short escapes (emits `\u0008`/`\u000c`, valid JSON but inconsistent with `foundation::json`), and `tests/gltf_export.rs`'s decoder panics on invalid input without checking canonical RFC 4648 trailing bits.
- **Pros/cons:** A is strictly validated, well-tested, and already a direct dependency of both `crash-sim-io` and `crash-sim`. B/C are redundant hand-rolled codecs.
- **Recommended winner and why:** `core/foundation/src/{base64_codec.rs, json.rs}`. Replace B and C with direct calls to `foundation::base64_codec` and `foundation::json::escape_json_string`.
- **Migration effort:** S — replace 3 small functions in `gltf_export.rs` and `tests/gltf_export.rs`.
- **Risk:** low — byte-exact unit tests (`base64_known_vectors`, `gltf_export` tests) immediately verify equivalence.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D12: Deterministic seeded PRNGs (`SplitMix64` / `xorshift64*` / `Lcg`)
- **Job:** Generating cross-platform deterministic pseudo-random numbers from a 64-bit seed for fracture sampling and property/stress tests.
- **Implementations:**
  - A: `core/foundation/src/rng.rs:4-60` (`SplitMix64` and `Rng` = Xoshiro256++).
  - B: `domains/physics/destruction/src/fragment_distribution.rs:279-310` — public `pub struct SplitMix64` duplicating `foundation::rng::SplitMix64` verbatim (with an extra open-interval `(0, 1)` draw helper) in a crate that already depends on `foundation`.
  - C: Seven separate ad-hoc PRNG structs across physics tests: `domains/physics/crash-sim/tests/properties.rs:22` (`SplitMix64`), `domains/physics/crash-sim/tests/format.rs:134` (LCG), `domains/physics/crash-sim/tests/mesh.rs:86` (inline LCG), `domains/physics/crash-sim/tests/broadphase.rs:23`, `domains/physics/crash-sim/tests/m5_support/mod.rs:206` (`xorshift64*`), `domains/physics/rigid-body/tests/mass_props.rs:183` (`Lcg`), `domains/physics/destruction/tests/impact_impulse.rs:121` (`xorshift64*`).
- **How they differ:** A and B use the exact same SplitMix64 Weyl constant (`0x9e37_79b9_7f4a_7c15`) and Stafford mix constants; B adds `(0, 1)` open-interval sampling (`((next_u64() >> 11) as f64 + 0.5) / 2^53`). C mixes three different PRNG algorithms (`SplitMix64`, `xorshift64*`, and 64-bit LCG with poor low-bit quality).
- **Pros/cons:** A provides one audited implementation across Forge. B duplicates it publicly under the exact same name (`destruction::fragment_distribution::SplitMix64`). C scatters low-quality LCGs across tests.
- **Recommended winner and why:** `core/foundation/src/rng.rs`. Add `next_f64_open01()` to `foundation::rng::SplitMix64`, re-export or use it in `destruction/src/fragment_distribution.rs`, and migrate test PRNGs incrementally (leaving golden-seeded tests untouched only if bit-exact sequence pins exist).
- **Migration effort:** S — add one method to `foundation::rng::SplitMix64` and swap `destruction` + test helpers.
- **Risk:** low — SplitMix64 bit sequences match identically between A and B.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D13: Canonical float bit normalization and deterministic state hashing
- **Job:** Normalizing floating-point values for bit-exact serialization/hashing (rejecting non-finite values, handling `-0.0` vs `+0.0`) and computing FNV-1a 64 simulation state hashes.
- **Implementations:**
  - A: `core/foundation/src/hash.rs:28-60` (`Fnv1a64Hasher`, `fnv1a64`, `FNV1A64_OFFSET`, `FNV1A64_PRIME`) — used by `domains/physics/crash-sim-core/src/statehash.rs:8` and `domains/physics/soft-body/src/solver.rs:4`.
  - B: `domains/physics/rigid-body/src/lib.rs:105-115` (`canonical_f64_bits`: rejects `!v.is_finite()`, maps `-0.0` → `+0.0`) and `domains/physics/fluids/src/harness.rs:118-135` (`canonical_f64_bits`: exact same logic with a `context` parameter).
  - C: `domains/physics/soft-body/src/solver.rs:1046-1056` (`fnv1a_f32`, `fnv1a_f64`: collapses `-0.0` → `+0.0` before hashing, does NOT reject NaN/Inf) vs `domains/physics/crash-sim-core/src/statehash.rs:57-65` (`Hasher::write_f64`: rejects NaN only, allows `±Inf`, and preserves `-0.0` distinction by design).
  - D: `domains/physics/crash-sim-core/src/solver.rs:295-327` — inline 4-lane hand-rolled FNV-1a/SplitMix topology hash using raw hex constants (`0xcbf29ce484222325`, `0x100000001b3`, `0x9e3779b97f4a7c15`).
- **How they differ:** B rejects both `NaN` and `±Inf` and canonicalizes `-0.0` to `+0.0`; C (`soft-body`) canonicalizes `-0.0` without finiteness checks; `statehash.rs` rejects `NaN` only and intentionally keeps `-0.0` distinct for lockstep bit-identity. D inlines FNV-1a constants directly into `prepare_accel` for ILP speed.
- **Pros/cons:** Centralizing `canonical_f64_bits` / `canonical_f32_bits` (and `Fnv1a64Hasher::update_canonical_f64`) in `foundation::hash` eliminates subtle policy drift (like `soft-body` hashing `NaN` silently or `statehash` accepting `±Inf`). Keeping `statehash`'s exact-bits mode explicit preserves existing lockstep contracts.
- **Recommended winner and why:** Add `canonical_f64_bits` / `canonical_f32_bits` and typed float update methods to `core/foundation/src/hash.rs`; migrate `rigid-body`, `fluids`, and `soft-body` onto them. Keep `crash-sim-core/src/solver.rs:295`'s 4-lane unrolled cache hash (referencing `FNV1A64_OFFSET`/`FNV1A64_PRIME`) for hot-path throughput.
- **Migration effort:** S — add ~25 lines to `foundation/src/hash.rs` and deduplicate 3 callers.
- **Risk:** low — unit tests verify `-0.0` and `NaN`/`Inf` handling in all three crates.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D14: Parallel execution and worker-count sizing
- **Job:** Running deterministic data-parallel physics loops across CPU cores while respecting Forge's shared frame pool (`core/threads`, `for_frames`, `FORGE_THREADS`).
- **Implementations:**
  - A: `core/threads` (`Pool::shared()`, `threads::each`, `threads::scope`) — used cleanly in `domains/physics/fluids/src/smoke.rs:457, 502, 658`, `domains/physics/fluids/src/harness.rs:268, 318`, and `domains/physics/crash-sim-core/src/solver.rs:202`.
  - B: Raw `std::thread::scope` / `std::thread::Builder::new` bypassing `core/threads` entirely: `domains/physics/fluids/src/sph.rs:608` (spawns OS threads with `Barrier` + `RwLock` + `Mutex` inside the **same crate** where `smoke.rs` and `harness.rs` use `threads::Pool::shared()`!), `domains/physics/crash-sim/src/cli/tune.rs:293-300`, and `domains/physics/crash-sim/tests/skidpad.rs:389`.
  - C: Mixed pool + raw core-count probing: `domains/physics/soft-body/src/{hair.rs:213, 1413, 1650; collision.rs:775; solver.rs:154, 1123}` queries `std::thread::available_parallelism()` directly (clamped to `1..=8`) to partition work, then submits chunks to `threads::scope` / `threads::each` — ignoring `FORGE_THREADS` and `threads::for_frames()` pool sizing. Also `domains/physics/crash-sim-core/src/solver.rs:255` constructs a private `Pool::new(threads)` when `with_mode_and_threads` is used.
- **How they differ:** A obeys `core/threads`'s global thread budget (`for_frames`, `FORGE_THREADS`, avoiding oversubscription when Studio/game runs multiple domains concurrently). B spawns fresh OS threads per `sph.rs` step (high spawn overhead + oversubscription risk). C partitions work for up to 8 OS cores even when `Pool::shared()` was capped lower. (By contrast, `domains/physics/rigid-body/src/replay.rs:907, 1021` uses `std::thread::spawn` for blocking child-process stderr drains, which matches `core/threads`'s documented rule that blocking I/O threads stay outside the compute pool.)
- **Pros/cons:** A avoids thread oversubscription and per-call OS thread creation cost. B (`sph.rs`) uses a persistent-barrier model over `substeps` to amortize dispatch, which is fast in isolation but violates `core/threads` pooling when embedded in a frame. C silently over-shards when `FORGE_THREADS` is set low.
- **Recommended winner and why:** Standardize all compute parallelism on `core/threads` (`Pool::shared()`, `threads::each`, `threads::scope`) and expose/query the shared pool's worker count instead of calling `std::thread::available_parallelism()` in `soft-body`. Convert `fluids/src/sph.rs` to run its substep worker loop on `threads::Pool::shared()` (or `threads::scope`). Keep `std::thread::spawn` strictly for blocking I/O / subprocess pipes.
- **Migration effort:** M — refactor `fluids/src/sph.rs:580-660`, replace 6 `available_parallelism()` calls in `soft-body` with pool worker count, and optionally convert `cli/tune.rs`.
- **Risk:** medium — `sph.rs` uses a `Barrier` across workers; running a `Barrier` on a shared Rayon pool can deadlock if fewer workers are free than the barrier count unless replaced with `threads::each` / `scope` per substep.
- **Crosses slice boundaries:** yes (`core/threads`).
- **Replacement-plan overlap:** R23 (`num_cpus`), R31 (`rayon`), Wave RW2 (H2 frame scheduling and pool ownership).

### D15: Temporary file / directory creation and cleanup (with an in-file security inconsistency)
- **Job:** Creating isolated, collision-free temporary files/directories for media transcoding, scratch artifacts, and integration tests, and cleaning them up reliably.
- **Implementations:**
  - A: `domains/physics/crash-sim-io/src/replay.rs:486-525` (`PrivateTempDir`: creates a fresh `0700` owner-only directory under `std::env::temp_dir()` using an atomic `SEQ` + timestamp + `AlreadyExists` retry loop, cleaned up via `Drop`) — used by `encode_ffv1_mkv` (`line 286`) and `with_temp_media` (`line 471`).
  - B: `domains/physics/crash-sim-io/src/replay.rs:577-583` (`fn temp_file(ext)`) — builds a predictable path `std::env::temp_dir().join(format!("crash-sim-{pid}-{nanos}.{ext}"))` directly inside world-writable `/tmp` with manual `remove_file` cleanup — STILL called by `encode_mp4` (`line 189`) and `decode_mp4` (`line 214`) in the **exact same file** as `PrivateTempDir`!
  - C: `domains/physics/destruction/src/config.rs:278-292` (atomic write via `{name}.tmp.{pid}` + `fs::rename`, which collides if two threads in the same process write concurrently) vs `domains/physics/fluids/src/harness.rs:351-430` (`create_new(true)` exclusive write inside a freshly created run dir).
  - D: Test temp directories: `domains/physics/crash-sim/tests/run_tmp/mod.rs:4` (`CARGO_TARGET_TMPDIR/run-{pid}`, enforced by `tests/tmp_guard.rs`) vs raw `std::env::temp_dir().join(format!("crash-sim-...-{}", pid))` in 8 test files (`crash-sim/tests/{replay.rs:70, pipeline.rs:108, gltf_export.rs:39, halve.rs:551, stage12.rs:20, lsdyna_pipeline.rs:11}`, `crash-sim-io/tests/codec_replay.rs:122`, `soft-body/tests/character_physics.rs:1205`).
- **How they differ:** A protects against symlink redirection and concurrent collisions and guarantees cleanup on unwind/panic; B is vulnerable to symlink/TOCTOU races in shared `/tmp` and leaks on panic (though `with_temp_media` was explicitly written in the same file to fix this!). C's PID-only `.tmp.{pid}` lacks a per-call sequence counter.
- **Pros/cons:** A is secure, RAII-safe, and std-only. B is an unfinished migration left behind in `replay.rs`.
- **Recommended winner and why:** Promote `PrivateTempDir` to `core/foundation` (with a unique atomic-suffix temp-file helper for atomic renames), immediately migrate `encode_mp4`/`decode_mp4` in `crash-sim-io/src/replay.rs` off `temp_file` onto `PrivateTempDir`, and adopt it in `destruction/src/config.rs` and test files.
- **Migration effort:** S — ~60 lines moved to `core/foundation`, ~10 lines changed in `replay.rs` and `destruction/src/config.rs`.
- **Risk:** low — `replay.rs` already has a unit test `private_temp_dir_is_owner_only_fresh_and_removed`.
- **Crosses slice boundaries:** yes (`core/foundation`).
- **Replacement-plan overlap:** none.

### D16: Error handling conventions (`Result<_, String>` vs unified crate enums vs per-module enums)
- **Job:** Returning and propagating structured, matchable errors from physics library APIs.
- **Implementations:**
  - A: Stringly-typed `Result<T, String>` — **197** occurrences in `src/` across the `crash-sim` family (`91` in `crash-sim-core/src`, `73` in `crash-sim-io/src`, `33` in `crash-sim/src`), coexisting with 14 typed `*Error` types in the very same crates (`LsDynaError`, `PulseError`, `ContactError`, `RaceHashError`, `RefError`, `MetricError`, `InjuryError`, `SparseError`, `TuneError`, `MultiError`, `HashError`, `ParseError`, `LiveError`).
  - B: Unified crate-level typed `enum` implementing `Display + std::error::Error`: `domains/physics/rigid-body/src/lib.rs:28` (`PhysicsError`, plus standalone `MassError` at `mass_props.rs:41`), `domains/physics/fluids/src/harness.rs:14` (`FluidsError`, plus standalone `DiagnosticsError` at `diagnostics.rs:24` and `LevelSetError` at `levelset.rs:19`), `domains/physics/soft-body/src/config.rs:9` (`SoftBodyError`, wrapping `CharacterError` and `PhysicsError`, plus standalone `ShapeMatchError` at `shape_matching.rs:35`).
  - C: Fragmented per-module error enums with no top-level crate error or `From` conversions: `domains/physics/destruction/src/` defines 8 independent error enums (`ConfigError`, `SliceError`, `DistError`, `FractureError`, `HandoffError`, `ImpactError`, `JointError`, `VoronoiError`).
- **How they differ:** A loses error structure, prevents callers from matching failure classes without substring matching (and many `crash-sim` tests literally assert `err.contains(...)`!), and cannot expose `Error::source()`. B allows idiomatic `?` across a crate. C is well-typed locally but forces callers composing Voronoi + handoff + settle + config to manually map 8 disjoint error types.
- **Pros/cons:** B gives clean programmatic matching and ergonomic `?` propagation. A is brittle and inconsistent even within `crash-sim-core` (where newer modules use typed errors and older ones return `String`).
- **Recommended winner and why:** Standardize on B (unified crate-level `enum <Crate>Error` implementing `Display + std::error::Error`, wrapping focused module sub-errors via `From`). Add a top-level `DestructionError` in `destruction`, fold stray sub-errors (`MassError`, `DiagnosticsError`, `LevelSetError`, `ShapeMatchError`) into their crate errors via `From`, and gradually replace `Result<_, String>` in `crash-sim-core` and `crash-sim-io`.
- **Migration effort:** L — especially for `crash-sim*` where tests match error substrings (keep `Display` text compatible during migration).
- **Risk:** medium — breaking public `Result` types in `crash-sim-core`/`crash-sim-io` affects CLI, examples, and tests.
- **Crosses slice boundaries:** yes (workspace-wide convention; compare `core/numerics/src/lib.rs:14` `NumericsError`).
- **Replacement-plan overlap:** none.

### D17: Cross-platform deterministic transcendental math (`libm` vs hand-rolled polynomial vs `std` `f64`)
- **Job:** Evaluating transcendental functions (`sin`, `cos`, `exp`, `pow`, `atan2`, `sqrt`) identically across Linux/Windows/glibc/msvcrt for bit-exact deterministic replays.
- **Implementations:**
  - A: `libm` crate (`libm::sin`, `libm::cos`, `libm::exp`, `libm::pow`, `libm::atan2`, `libm::sqrt`) — used at 28 call sites across 6 files in `domains/physics/crash-sim-core/src/{cad/rail.rs, solver_m5.rs, structural.rs, structural_shell.rs, thin_shell.rs, vehicle.rs}` (and declared as a normal dep in `crash-sim/Cargo.toml:9` even though only `crash-sim/tests/numerical_failure.rs` uses it!). Yet other files in `crash-sim-core` (`pulse.rs`, `sim.rs`, `cad/fold.rs`, `settle.rs`) still call `std` `f64::sin`/`cos`/`powf`/`exp`.
  - B: Hand-rolled Horner Taylor polynomial in `domains/physics/fluids/src/levelset.rs:109-129` (`fn det_sin(x: f64) -> f64` up to `y^19`) because `fluids` does not depend on `libm`.
  - C: Plain `std` `f64::sin_cos`/`atan2`/`powf`/`exp` in `rigid-body`, `soft-body`, `destruction`, and the rest of `fluids` (note: `soft-body/src/solver.rs` and `destruction/src/settle.rs` compute bit-exact deterministic state hashes using `std` `sin_cos`/`powf`/`atan2`, which can diverge by 1 ULP across OS math libraries!).
- **How they differ:** A (`libm`) provides portable pure-Rust IEEE-754 implementations across all functions; B only covers `sin` on `[-pi, pi]`; C delegates to the host C math library (`libm.so` / `ucrtbase.dll`), which is not bit-identical across OSes.
- **Pros/cons:** A is already pinned in workspace dependencies (`Cargo.toml:22`) and covers all transcendentals cleanly. B is bespoke math maintenance for one function. C breaks cross-OS bit-exact state hashing.
- **Recommended winner and why:** Standardize deterministic physics transcendentals on `libm` (or thin `core/numerics` deterministic math wrappers backed by `libm`), retire `fluids/src/levelset.rs::det_sin`, audit `crash-sim-core`/`soft-body`/`rigid-body`/`destruction` hashed paths for `std` transcendentals, and move `crash-sim/Cargo.toml`'s `libm` entry to `[dev-dependencies]`.
- **Migration effort:** M — replace `det_sin` and swap `std` transcendentals in hashed simulation paths.
- **Risk:** medium — switching from host `libm`/msvcrt to `libm` crate can shift existing golden FNV-1a hashes (e.g., `soft-body` `294f4a06338953a4`) by 1 ULP, requiring coordinated golden re-baselining.
- **Crosses slice boundaries:** yes (`platform/navigation` also uses `libm`; `core/numerics` could host a deterministic wrapper).
- **Replacement-plan overlap:** R18 (`libm`, classified `keep-for-now` for replay determinism).

### D18: Ray-AABB intersection queries
- **Job:** Testing a 3D ray against an axis-aligned bounding box (slab method) with safe handling of zero-direction axes and non-finite inputs.
- **Implementations:**
  - A: `core/foundation/src/intersect.rs:108` (`dray_aabb` / `ray_aabb`) — shared workspace slab intersection returning `Option<f64>` (`t_enter`).
  - B: `domains/physics/rigid-body/src/query.rs:228-252` (`ray_aabb_checked`, `ray_aabb`, plus `ray_sphere` at line 254) — custom slab test returning `Option<RayHit>` (with hit point and face normal), reimplementing the slab loop instead of building on `foundation::intersect`.
  - C: `domains/physics/fluids/src/volume.rs:406-435` (`intersect_ray_aabb`) — custom slab test on `[f64; 3]` returning `Option<(f64, f64)>` (`t_min, t_max`) for ray marching.
  - (Cross-slice: `platform/bodies/src/cast.rs` + `query.rs` also implement ray casts in `f32`.)
- **How they differ:** A returns only `t_enter`; B returns hit point + axis normal + non-finite validation; C returns the full `(t_min, t_max)` interval required for volume ray marching and treats `|dir| < 1e-15` specially.
- **Pros/cons:** Centralizing the slab interval kernel (`dray_aabb_interval -> Option<(f64, f64)>`) in `foundation::intersect` prevents subtle IEEE-754 `0 * inf = NaN` bugs (which `rigid-body/src/query.rs:194` specifically had to guard against!).
- **Recommended winner and why:** Add `dray_aabb_interval` (returning `(t_enter, t_exit)` + hit axis) to `core/foundation/src/intersect.rs`, and delegate both `rigid-body/src/query.rs` and `fluids/src/volume.rs` to it.
- **Migration effort:** S — add one ~25-line function in `foundation::intersect` and update 2 call sites.
- **Risk:** low — both modules have dedicated unit tests for axis-parallel and grazing rays.
- **Crosses slice boundaries:** yes (`core/foundation`, `platform/bodies`).
- **Replacement-plan overlap:** none.

### D19: Performance benchmark harnesses and duplicated test infrastructure helpers
- **Job:** Timing physics hot paths with `black_box`, reporting structured benchmark metrics, counting allocations in zero-alloc tests, and parsing CSV vector/quaternion fixtures.
- **Implementations:**
  - A: `core/foundation/src/bench.rs:1-19` (`measure`, `speedup_ratio`) — shared micro-benchmark helper, currently unused by any physics crate.
  - B: Seven separate custom `Instant::now()` / `black_box` benchmark runners across `domains/physics/*/examples/`: `crash-sim-core/examples/{bench_parallel_solver.rs, crash_sim_perf_bench.rs}`, `crash-sim/examples/{bench.rs, pipeline_bench.rs, profile_step.rs}`, `fluids/examples/fluids_perf_bench.rs`, `soft-body/examples/{soft_body_perf_bench.rs, nedo_sb_bench.rs}`. Notably, `crash-sim-core/examples/bench_parallel_solver.rs:13-45` (`lattice`) and `crash_sim_perf_bench.rs:19-52` (`build_lattice`) are copy-pasted 3D beam lattice generators.
  - C: Identical `struct Counting; unsafe impl GlobalAlloc for Counting` copied verbatim into `domains/physics/crash-sim/tests/vehicle_alloc.rs:12-40` and `domains/physics/crash-sim/tests/integrate_alloc.rs:14-42`.
  - D: Duplicate `parse_csv3`/`parse_csv4_quat` (`domains/physics/rigid-body/src/replay.rs:1163-1190`) vs `parse_vec3_csv`/`parse_quat_csv` (`domains/physics/rigid-body/tests/support/mod.rs:303-330`).
- **How they differ:** Each benchmark example emits a different output format (JSON lines with median/MAD in `crash-sim/examples/bench.rs`, markdown tables in `nedo_sb_bench.rs`, ad-hoc `key=value` lines in `*_perf_bench.rs`, some with warmup and some single-run).
- **Pros/cons:** Expanding `foundation::bench` with warmup + multi-run median/min/max/MAD + consistent output formatting makes cross-domain regression tracking scriptable without maintaining 7 bespoke harnesses.
- **Recommended winner and why:** Expand `core/foundation/src/bench.rs` for multi-run statistics and structured output; share `build_lattice` and `Counting` allocator in test/example helper modules; make `rigid-body/src/replay.rs`'s `parse_csv3`/`parse_csv4_quat` `pub(crate)` or `pub` so `tests/support/mod.rs` reuses them.
- **Migration effort:** M — add stats helpers to `foundation::bench` and refactor 7 example files + 3 test files.
- **Risk:** low — benchmarks and test helpers do not alter production simulation logic.
- **Crosses slice boundaries:** yes (`core/foundation`, and likely perf benches in other domains).
- **Replacement-plan overlap:** none.

### D20: Soft-body deformable solvers (CPU XPBD vs opt-in CPU/GPU NeDO backend)
- **Job:** Simulating deformable cloth membranes, dihedral bending hinges, and 3D tetrahedral soft-tissue elasticity with collision handling.
- **Implementations:**
  - A: `domains/physics/soft-body/src/{cloth.rs, tissue.rs, hair.rs, solver.rs}` — production `f64` CPU XPBD solver with coupled `ArticulatedSkeleton` (`rigid-body`), `TriColliderMesh`, and multi-layer garment collision.
  - B: `domains/physics/soft-body/src/nedo_backend.rs:1-1650` + `domains/physics/soft-body/shaders/nedo_soft_body.wgsl:1-360` — opt-in `f32` CPU (`numerics::nedo::NedoCpuOptimizer`) and GPU (`gpu::GpuNedoKernel` + colored WGSL kernels) solver implementing orthotropic cloth membrane, dihedral hinges, Stable Neo-Hookean tets, and sphere/ground collisions.
- **How they differ:** A is full character-pipeline `f64` XPBD (handles hair strands, bone skinning, layered cloth-on-cloth & skin triangle-mesh collision). B is an experimental `f32` neural-preconditioned optimizer (NeDO) supporting standalone cloth/tet meshes with sphere/ground colliders and CPU/GPU parity benchmarking (`examples/nedo_sb_bench.rs`).
- **Pros/cons:** A is complete and production-tested on full characters; B is a research candidate exploring GPU speedup and stiff-regime convergence using borrowed NeDO checkpoint weights.
- **Recommended winner and why:** **Keep both, on purpose (for now).** This coexistence is explicitly managed by `REPLACEMENT-PLAN.md` Row A01 (`NeDO checkpoint and packed weights`, P2 `replace-in-house`), which requires differential benchmarking of XPBD vs CPU/GPU NeDO before any integration or retirement decision. Once A01 closes, either promote NeDO behind a unified deformable trait or retire it cleanly.
- **Migration effort:** L — governed by Roadmap Track S2 / A01 parity gate.
- **Risk:** high — premature consolidation would either regress full-character XPBD fidelity or abandon GPU evaluation before parity evidence exists.
- **Crosses slice boundaries:** yes (`core/numerics/src/nedo`, `platform/gpu`).
- **Replacement-plan overlap:** A01 (`NeDO checkpoint and packed weights`, Wave RW2 / Track S2).

### D21: Explicit node-beam force accumulation across `crash-sim` solvers
- **Job:** Iterating over structural `Beam`s to compute axial spring + viscous damper forces `k * (len - rest) + c * rel_v` and skipping degenerate near-zero-length beams.
- **Implementations:**
  - A: `domains/physics/crash-sim-core/src/solver.rs:444-760` (`SymplecticEuler::step_inner`: Serial, SoA, RcmSoA, ParallelColored paths, accumulating into `force` array).
  - B: `domains/physics/crash-sim-core/src/solver_m5.rs:1206-1225` (`SolverM5::step_inner`: inline beam force loop accumulating into `force` array with `if len < 1e-12 { continue; }`).
  - C: `domains/physics/crash-sim/src/solver_plateau.rs:290-335` (`apply_beam_forces`: third copy of the beam loop with `if len <= 1.0e-12`, applying impulses directly to `vel` per beam instead of accumulating into `force`).
- **How they differ:** Subtle behavioral drift has already occurred: B uses strict `< 1e-12` while C uses `<= 1.0e-12`; A and B accumulate forces before velocity update (order-independent per node within floating-point addition) while C mutates `vel[bm.a]` and `vel[bm.b]` in-place during the loop (`vel` changes mid-loop, affecting subsequent beams' `rel_v` damping calculation if a node has degree > 1!).
- **Pros/cons:** Sharing a single validated explicit beam-force accumulation helper in `crash-sim-core/src/solver.rs` eliminates threshold drift (`<` vs `<=`) and prevents accidental Gauss-Seidel vs Jacobi damping divergence across solvers.
- **Recommended winner and why:** Extract a shared `accumulate_beam_forces_serial` helper in `domains/physics/crash-sim-core/src/solver.rs` and call it from `SolverM5` (and from `PlateauSolver` if Jacobi force accumulation matches its spec; otherwise document the intentional Gauss-Seidel velocity update explicitly).
- **Migration effort:** S — extract one ~35-line helper in `crash-sim-core/src/solver.rs` and reuse in `solver_m5.rs` and `solver_plateau.rs`.
- **Risk:** medium — changing `solver_plateau.rs` from in-place `vel` update to accumulated `force` could alter plateau regression metrics; verify against plateau tests first.
- **Crosses slice boundaries:** no (internal to `crash-sim-core` and `crash-sim`).
- **Replacement-plan overlap:** none.

## Comments
Counts: C1 hack-normalizing: 4; C2 ignored/skipped tests without issue link: 1; C3 stale/misleading: 17.
Approximate number of `TODO`/`FIXME`/`HACK`/`XXX` markers in source files (`*.rs`, `*.wgsl`, `*.py`) across `domains/physics/`: **0** (0 with issue links; the only substring match is the plural noun `"post-solve hacks"` in `soft-body/src/config.rs:146`, flagged under C1 below). Note: there are **0** Rust `#[ignore]` test attributes in this slice.

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C1 | `domains/physics/soft-body/src/config.rs:145-152` | `"artificial clamps/ramps/post-projection OFF) for physics-first simulation without post-solve hacks. ... Keep Self::default() for fast debug CI and use this profile for production solves or constitutive fidelity gates."` | Explicitly normalizes keeping three artificial "post-solve hacks" enabled in `SoftBodyConfig::default()` for CI speed, inviting future agents to leave non-physical overrides as the default instead of fixing solver convergence/speed. | rewrite + add issue link |
| 2 | C1 | `domains/physics/soft-body/src/config.rs:67` | `"Default corrected mode with all three artificial stabilization passes enabled."` | Presents end-of-run damping ramp (`0.0001`), 4.5 cm post-sim projection, and hard joint clamp as the normal "Default corrected mode". | rewrite + add issue link |
| 3 | C1 | `domains/physics/soft-body/examples/nedo_sb_bench.rs:204-205` | `"// Skip slow 45K CPU-NeDO multi-frame loop? No, run 1-2 frames honestly if fast enough, or 2 frames at 45K so every cell has a measured number!"` | Normalizes shrinking benchmark sample count when slow, and is also stale against line 206 (`if prob.n_verts() > 20_000 { 1 } else { frames }` runs 1 frame, not 2). | rewrite |
| 4 | C1 | `domains/physics/soft-body/src/hair.rs:590` | `"// Smooth lateral clamp on side-braid/tendril substep pushouts prevents spiky horizontal ear tufts"` | Normalizes an unparameterized cosmetic magic-number clamp (`0.004` m) for one hair archetype rather than fixing the underlying contact stiffness or exposing a physical parameter. | rewrite + add issue link |
| 5 | C2 | `domains/physics/crash-sim/validation/test_v6_scatter.py:8-9, 152` | `"The last test reads the real NHTSA files, and is skipped when the reference folder is not there (the raw files are deleted later)."` / `@unittest.skipIf(find_reference_root() is None, "reference/nhtsa-pairs is not present")` | Silently skips the entire `ReferenceData` test class when the folder is missing, with no issue/ticket link or CI-strict failure guard. | add issue link |
| 6 | C3 | `domains/physics/crash-sim-core/src/sparse.rs:4-7` | `"This is projects/numerics/src/sparse.rs ... copied into crash-sim, because a path dependency on ../numerics does not resolve inside a task worktree"` | Stale: `crash-sim-core/Cargo.toml` directly depends on `numerics = { path = "../../../core/numerics" }` and `solver_implicit.rs` already uses `numerics::sparse`. | rewrite (or delete file per D08) |
| 7 | C3 | `domains/physics/crash-sim-core/src/world.rs:4-6` | `"The backend is swappable: Legacy is the original symplectic Euler integrator (the default CSV), Plateau has beams that keep their force while they are crushed."` | Stale: `crash_sim_core::world::Backend` only defines `Legacy`; `Plateau` lives in `crash-sim/src/sim_compat.rs`. | rewrite |
| 8 | C3 | `domains/physics/crash-sim/src/cli/pulse_run.rs:52` | `"// The complete rule, exact and case-sensitive: absent or node-beam, or m5."` | Contradicts lines 53–58 immediately below, which also accept `Some("plateau")`. | rewrite |
| 9 | C3 | `domains/physics/crash-sim-io/src/replay.rs:4` | `"Frames are RGB and FFmpeg (libx264) encodes them."` | Stale and license-misleading: `libx264` is GPL; `replay.rs` actually encodes via `mediaio::ffmpeg_native` (`libopenh264` / `ffv1`). | rewrite |
| 10 | C3 | `domains/physics/crash-sim-io/src/replay.rs:162` | `"/// libx264 MP4 of RGB frames. frames are tightly packed RGB, width * height * 3 bytes each."` | Leftover stale GPL `libx264` doc line directly above the updated `libopenh264` doc comment on lines 163–164. | delete |
| 11 | C3 | `domains/physics/crash-sim/src/cli/pipeline.rs:4` | `"The picture is the viewport (replay::Camera), because the stage 4 rasterizer is not in this repo."` | Stale pre-monorepo claim: Forge includes `domains/render/raster` in the same workspace. | rewrite |
| 12 | C3 | `domains/physics/crash-sim-io/src/pipeline.rs:7` | `"The stage 4 rasterizer is not in this repo, so the picture is the viewport."` | Same stale pre-monorepo claim. | rewrite |
| 13 | C3 | `domains/physics/crash-sim-io/src/trajectory.rs:3` | `"The renderer (projects/render/src/replay.rs) is a separate project that meets crash-sim only through this text."` | Stale archive path: `projects/render` is archived; the renderer is now under `domains/render/`. | rewrite |
| 14 | C3 | `domains/physics/crash-sim-io/src/gltf_export.rs:4-9` | `"load_gltf on Broadsword render-master (merge 78fd6a3) ... The directory player on that branch (src/dir_play.rs ...)"` | Stale reference to the archived `render-master` repository/branch. | rewrite |
| 15 | C3 | `domains/physics/crash-sim/tests/gltf_export.rs:498` | `"/// The five records parse_gltf_manifest accepts on Broadsword render-master"` | Same stale archived `render-master` reference. | rewrite |
| 16 | C3 | `domains/physics/crash-sim/tests/properties.rs:1, 8` | `"Property tests for vec3 and the solver, std only (no proptest: ADR 0003 is still Proposed) ... Vec3 has no cross product or normalise"` | Stale: `Vec3` is now `foundation::vec::DVec3`, which implements `cross`, `normalize`, and `try_normalize`. | rewrite |
| 17 | C3 | `domains/physics/crash-sim/tests/integrate_alloc.rs:5` | `"(the real SymplecticEuler allocates its own force Vec in src/solver.rs, which is outside this task)"` | Stale: `SymplecticEuler` moved to `crash-sim-core/src/solver.rs:186` and reuses `self.force` ("allocates nothing once warm"). | rewrite |
| 18 | C3 | `domains/physics/crash-sim-core/src/statehash.rs:3` | `"//! Self-contained, std only."` | Stale: line 8 depends on `foundation::hash::Fnv1a64Hasher`. | rewrite |
| 19 | C3 | `domains/physics/destruction/src/lib.rs:3` | `"//! Strict Rust std-only 3D convex Voronoi fracture..."` | Stale: `destruction` depends on `foundation` and `destruction-kit` and re-exports `destruction_kit::{mass_props, quickhull, support_graph}`. | rewrite |
| 20 | C3 | `domains/physics/crash-sim/examples/crash_energy_a.rs:242` | `"/// main.rs::profile_weights: six equally spaced lateral points..."` | Stale symbol path: `profile_weights` moved from `main.rs` to `crash-sim/src/cli/pulse_run.rs:174`. | rewrite |
| 21 | C3 | `domains/physics/rigid-body/src/settings.rs:469` | `"/// Parses the Broadsword root orchestration broadsword.toml..."` | Partially stale: `discover_broadsword_root` (line 839) now defaults to `forge.toml` and only checks `broadsword.toml` when `FORGE_ALLOW_HARNESS_CONFIG=1`. | rewrite |
| 22 | C3 | `domains/physics/fluids/src/config.rs:672, 769` | `"empty broadsword.toml"` / `"incomplete orchestration broadsword.toml"` | Partially stale error text/comments: `discover_broadsword_root` (line 807) defaults to `forge.toml` unless `FORGE_ALLOW_HARNESS_CONFIG=1`. | rewrite |

#### Suspicious-looking comments that should be KEPT
1. `domains/physics/crash-sim-core/src/sim/voronoi_solid.rs:6-7` — `"`meshless_voronoi`'s `rug` and `malachite` backends are LGPL, and `voronoid` is not used."` — Looks like a stale external-dependency note, but it records an active licensing constraint (`AGENTS.md`: never link GPL; LGPL only unmodified and dynamic) explaining why the Voronoi clipper is in-house. **Keep.**
2. `domains/physics/fluids/src/flip.rs:645` (and `fluids/tests/flip_smoke_fire.rs:513`) — `"// Transfer disabled negative control: pure gravity free-fall with no grid pressure/velocity transfer"` — Contains `"disabled"`, which looks like a shortcut/disabled feature, but it is a deliberate negative-control branch proving that the Ritter dam-break test fails when P2G/G2P transfer is turned off. **Keep.**
3. `domains/physics/rigid-body/src/query.rs:194` — `"// skip this axis and can report a bogus inside hit."` — Contains `"skip"`, but it explains a critical IEEE-754 guard preventing `0.0 * inf = NaN` from silently skipping a slab axis during ray-AABB intersection. **Keep.**

## Notes
- **RW0 `ffprobe` status:** `REPLACEMENT-PLAN.md` RW0 mentions migrating `crash-sim/tests/pipeline.rs` and `replay.rs` off bare `PATH` `ffprobe`. At audited commit `b72d6b27`, both tests already use `domains/physics/crash-sim/tests/staged_ffprobe/mod.rs` (resolving pinned LGPL FFmpeg 9.1 via `foundation::native::resolve_from_manifest_or_cwd` and validating with `validate_ffmpeg_version_output`). Calling external `staged_ffprobe` in tests alongside in-process `mediaio::container::Demuxer` (`crash-sim-io/src/replay.rs:306`) is deliberate independent oracle verification, not unwanted duplication.
- **Cross-slice areas for other slices to inspect:**
  - `platform/bodies` and `platform/game-physics` (e.g., `platform/game-physics/src/vehicle/` vs `domains/physics/crash-sim-core/src/vehicle.rs`, and `platform/bodies/src/math.rs` vs `core/foundation`).
  - `platform/destruction-kit` (`mass_props.rs`, `convex.rs`, `clip.rs`) overlaps heavily with `domains/physics/destruction` and `domains/physics/rigid-body/src/mass_props.rs` (D04, D06).
  - `core/foundation` already has canonical modules (`flat_toml`, `spatial_hash`, `rng`, `hash`, `base64_codec`, `json`, `intersect`, `bench`, `native`) that several physics crates reimplement locally; other L2 domain slices should check for the same copy-pasted Node 3.x config/scratch/math boilerplate.
  - `domains/physics/fluids/src/volume.rs:266, 352` implements a custom `P6` PPM encoder/decoder; the `media`/`render` slices should check whether other crates also duplicate PPM I/O.
  - `domains/physics/crash-sim/src/lib.rs`, `crash-sim-core/src/lib.rs`, `crash-sim-io/src/lib.rs`, and `destruction/src/lib.rs` omit `#![forbid(unsafe_code)]`, whereas `fluids`, `rigid-body`, and `soft-body` enforce it (even though none of the 7 crates' `src/` uses `unsafe`).
