# Slice s04-cad-eda-geo: Forge domains: CAD, EDA, GIS
Audited commit: forge b72d6b27 / broadsword main.
Scope: all 7 crates (221 Rust/Cargo files plus native C++/Python bridges, configs, fixtures, and contract docs) under `domains/cad/` (`brep-kernel`, `constraint-sketch`, `parametric-cad`, `assemblies-drawings`, `cam`), `domains/eda/` (`eda-pcb`), and `domains/geo/` (`gis-core`). Cross-slice overlap was checked against `core/`, `platform/`, `domains/`, `host/`, and `broadsword:review/parity-roadmap/REPLACEMENT-PLAN.md`.
Number of duplications found: 21.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | Strict flat-TOML config parsing & decimal validators | 7 (5 in slice + 2 in foundation) | `core/foundation::flat_toml` (extended) | M | low | yes | high |
| D02 | Root/scratch discovery, safe path containment & reparse checks | 6 (5 in slice + 1 in foundation) | `core/foundation::native` + shared safe-write helper | M | med | yes | high |
| D03 | 2D/3D vector, point, matrix & SE(3) math types | 12+ across all 7 crates | `core/foundation::{DVec2,DVec3,DRowMat3,DSe3}` (unify `constraint-sketch` internally) | L | med | yes | high |
| D04 | Dense Householder QR, pivoted rank QR & Jacobi eigen/SVD | 9 (8 in slice + `core/numerics`) | `core/numerics` (add pivoted QR) + deduplicate `constraint-sketch` internally | M | med | yes | high |
| D05 | 2D planar polygon & segment geometry primitives | 6+ across 5 slice crates | Shared lower-layer 2D geometry module (overflow-safe `gis-core` algorithms) | M | med | yes | high |
| D06 | Dual 2D constraint-sketch specs & solvers in `parametric-cad` | 2 | `ConstrainedSketchSpec` backed by `constraint-sketch` | M | med | no | high |
| D07 | Dual transactional CAD sessions (`PartSession` vs `OcctPartSession`) & B-rep engines | 2 | Keep both B-rep evaluators (N05), unify session shell generically | M | med | no | high |
| D08 | Custom undo/history stack in `parametric-cad` vs `foundation::undo` | 2 | Parameterize `foundation::undo::History` or keep enum with shared stack core | M | low | yes | med |
| D09 | Triangle mesh volume & mass properties (`tessellated_props` vs `bom`) | 2 | `brep_kernel::tessellated_props::MeshProps::compute` | S | low | no | med |
| D10 | Dual regenerated drawing wrappers (`RegeneratedDrawing` vs `RegeneratedBrepDrawing`) | 2 | `BrepPart` + `RegeneratedBrepDrawing` | S | low | no | med |
| D11 | Overlapping CAM machining formulas & three cutter/tool types | 3 | Single `ToolSpec`/`ToolProfile` + deduplicated `chip_thinning`/`feeds_speeds`/`scallop_height` | S | low | no | high |
| D12 | Duplicate annular-ring DRC & BOM grouping/refdes sorting in `eda-pcb` | 2 pairs (4) | Wire `annular_ring` into `drc.rs` and `refdes_ranges` sorting into `fab.rs` | S | low | no | med |
| D13 | Dual Gerber RS-274X & Excellon parsers in `eda-pcb` | 2 | Keep both, on purpose (independent verifier oracle) | S | low | no | low |
| D14 | RFC 4180 CSV escaping & parsing | 3 | Single strict RFC 4180 helper (`assemblies-drawings::bom` / `eda-pcb::assembly_check` style) | S | low | no | med |
| D15 | Geographic Lat/Lon types, Haversine distance & angle normalization in `gis-core` | 4+ | Single canonical `LatLon`/`GeoCoord`, one `MEAN_EARTH_RADIUS_M`, one normalization policy | M | med | no | high |
| D16 | UTM zone lookup, 2D bounds (`Aabb` vs `GeoBounds`), & raster sampling/slope in `gis-core` | 2 each | `utm_zone::zone_for`, single 2D bounds type, shared bilinear/slope kernel (keep native/pure-Rust split) | M | med | no | high |
| D17 | Competing error-handling styles across all 7 crates | 3 styles (39 enums + `String`) | Typed `Display + std::error::Error` enums everywhere; retire `Result<_, String>` | M | low | yes | med |
| D18 | Parallel execution patterns (`threads::scope`, `Pool::parallel_reduce`, `std::thread::scope`) | 3 | `core/threads` (`Pool::shared()` / `threads::scope`) with consistent worker-count contract | S | low | yes | med |
| D19 | Deterministic PRNG implementations | 15+ in slice (+ `foundation::rng`) | `core/foundation::rng::{SplitMix64, Rng}` (with unbiased range helper) | S | low | yes | med |
| D20 | Native C++ bridge build scripts (`build_bridge.py`) | 3 (1 in slice + 2 other slices) | Shared Python helper module in repo scripts | S | low | yes | med |
| D21 | Test `TempDir` RAII wrappers & `provenance.txt`/`expected.tsv` oracle parsers | 7 `TempDir` + 3 oracle parsers | Shared test-support helpers (atomic-counter `TempDir`; `brep-kernel::fixtures` base parser) | S | low | yes | med |

## Findings

### D01: Strict flat-TOML config parsing & decimal validators
- **Job:** Parsing strict LF-only flat `key = value` `broadsword.toml` configuration files (plus orchestration root `forge.toml` / `broadsword.toml`) and validating decimal/integer/quoted-string grammars.
- **Implementations:**
  - A: `domains/cad/brep-kernel/src/config.rs:579-742,885-960,1376-1470` — hand-rolled strict flat-TOML & decimal-grammar parser for `BrepConfig`, while calling `foundation::native::parse_flat_toml` only inside `parse_orchestration_root_toml`.
  - B: `domains/cad/parametric-cad/src/settings.rs:442-500,688-899` — delegates `reject_non_lf_line_breaks`, `split_comment_outside_quotes`, and `parse_strict_f64/u64/usize` to `brep_kernel::config`, but re-implements `parse_strict_toml` loop, `trim_ascii_ws`, `validate_toml_key`, `get_unquoted`, `parse_positive_usize/u64`, `parse_quoted_str`, `parse_quoted_pos_f64`, and `parse_quoted_tol`.
  - C: `domains/cad/assemblies-drawings/src/config.rs:67-140,764-1135` — full copy-paste of `parse_orchestration_root_toml`, `reject_non_lf_line_breaks`, `split_comment_outside_quotes`, `validate_toml_key`, `parse_quoted_str`, `parse_strict_f64`, and `validate_decimal_grammar`, despite already depending on both `brep-kernel` and `foundation`.
  - D: `domains/cad/cam/src/config.rs:59-145,606-970` — full copy-paste of the same ~400-line parser stack, despite already depending on `brep-kernel`.
  - E: `domains/eda/eda-pcb/src/config.rs:67-155,656-1035` — full copy-paste of the same parser stack (`eda-pcb` currently has no `[dependencies]`).
  - F (cross-slice): `core/foundation/src/flat_toml.rs:254` (`foundation::flat_toml::parse`) and `core/foundation/src/native.rs:544` (`foundation::native::parse_flat_toml`).
  - Note: `domains/geo/gis-core/broadsword.toml:1-4` uses `[crate]` table syntax (`name = "gis-core"`, `group = "geo"`, `node = "3.24"`) and has no config loader at all.
- **How they differ:** The five slice `config.rs`/`settings.rs` files total 5,739 lines, mostly duplicated parsing/validation boilerplate. Each copy maps errors to its crate-local enum (`CadError`, `ParametricError`, `AsmError`, `CamError`, `EdaError`). Subtle grammar/limit drift has crept in (e.g., `brep-kernel` parses orchestration TOML through `foundation::native::parse_flat_toml`, whereas `assemblies-drawings`, `cam`, and `eda-pcb` run their own line loops).
- **Pros/cons:**
  - A–E: zero cross-crate error conversion needed; massive copy-paste burden (~3,000+ duplicated lines) and silent drift across crates.
  - F (`foundation::flat_toml`): centralized, tested once, already in the lowest layer (`core/foundation`), but needs an option for strict LF-only / quoted-decimal grammar if exact existing strictness is required.
- **Recommended winner and why:** Standardize on `core/foundation::flat_toml` (extending `FlatTomlOptions` with strict LF-only and decimal-grammar helpers) and `foundation::native::parse_flat_toml` for orchestration files. Every CAD/EDA/GIS crate is allowed by ADR/project-map rules to depend on `core/foundation` (three of the five already do).
- **Migration effort:** M — add strict decimal/LF helpers to `core/foundation::flat_toml`, add `foundation` dep to `cam`, `parametric-cad`, and `eda-pcb`, and replace the ~400-line parser blocks in all 5 config modules.
- **Risk:** low — each crate already has unit/integration tests for CRLF, malformed decimal, duplicate key, and unknown key rejection.
- **Crosses slice boundaries:** yes — `core/foundation` (`flat_toml.rs`, `native.rs`) and `domains/physics/{fluids/src/config.rs, rigid-body/src/settings.rs}` have additional copies of the exact same `parse_orchestration_root_toml` / `validate_decimal_grammar` code.
- **Replacement-plan overlap:** none.

### D02: Root/scratch discovery, safe path containment & reparse checks
- **Job:** Walking ancestor directories to locate `forge.toml` / `broadsword.toml`, resolving scratch/artifact directories, rejecting symlinks/Windows reparse points, validating relative paths, and writing scratch/export artifacts safely.
- **Implementations:**
  - A: `domains/cad/brep-kernel/src/config.rs:743-884,977-1375` (`discover_broadsword_root`, `create_exclusive_run_dir`, `validate_relative_path`, `is_reparse_point`, `check_no_reparse_point`, `open_safe_under_root`, `is_strictly_contained_dir`), re-exported/wrapped by `domains/cad/parametric-cad/src/settings.rs:651-687`. Uses `foundation::native::NativeLocator` and `resolve_scratch_dir`.
  - B: `domains/cad/assemblies-drawings/src/config.rs:229-755` (`discover_broadsword_scratch_dir`, `write_scratch_artifact`, `read_scratch_artifact`, `ensure_safe_existing_or_creatable_dir`, `is_reparse_point`, `check_no_reparse_point`, `validate_relative_path`). Checks `FORGE_SCRATCH_DIR`/`BROADSWORD_SCRATCH_DIR` directly, falls back to `foundation::native::resolve_scratch_dir`, and checks `foundation::native::FORGE_ALLOW_HARNESS_CONFIG_ENV`.
  - C: `domains/cad/cam/src/config.rs:200-605` (`discover_broadsword_scratch_dir`, `write_scratch_artifact`, `read_scratch_artifact`, `ensure_safe_dir`, `validate_relative_path`, `is_reparse_point`, `check_no_reparse_point`). Rejects NUL bytes in env var, hardcodes `"FORGE_ALLOW_HARNESS_CONFIG"`, and falls back to `CARGO_TARGET_TMPDIR` or `std::env::temp_dir().join("forge-scratch")` instead of `foundation::native::resolve_scratch_dir`.
  - D: `domains/eda/eda-pcb/src/config.rs:219-655` (`discover_broadsword_scratch_dir`, `write_scratch_artifact`, `read_scratch_artifact`, `ensure_safe_dir_component`, `is_reparse_point`, `check_no_reparse_point`). Does not check NUL bytes in env var, does not create missing `scratch_path` under orchestration root (unlike B and C), and skips `ensure_safe_dir` on the `fallback` path.
  - E: `domains/geo/gis-core/src/facade/vector_export.rs:574-760` (`validate_output_path` + `StagingDir` sibling-dir atomic rename). Checks `meta.file_type().is_symlink()` on every ancestor and destination, but omits the Windows `FILE_ATTRIBUTE_REPARSE_POINT` junction check used in A–D.
  - F (cross-slice): `core/foundation/src/native.rs:423-704,1148-1226` (`find_config`, `validate_relative_path`, `resolve_under_root`, `resolve_scratch_dir`) and `core/foundation/src/path.rs`.
- **How they differ:** Real security and behavioral drift already exists across the copies: NUL-byte validation differs between B, C, and D; fallback scratch resolution differs between A/B (`foundation::native::resolve_scratch_dir`) and C/D (`CARGO_TARGET_TMPDIR` / `temp_dir`); Windows junction (`FILE_ATTRIBUTE_REPARSE_POINT`) detection is present in A–D but absent in E (`gis-core/src/facade/vector_export.rs`) and `proj_native.rs::ensure_confined` (`domains/geo/gis-core/src/proj_native.rs:934`).
- **Pros/cons:**
  - A–D: duplicated security-critical filesystem code across 4 crates (~1,800 lines) with subtle Windows/env-var inconsistencies.
  - E (`StagingDir`): clean atomic-commit-or-cleanup RAII pattern for multi-file/external-writer outputs, missing Windows reparse-point check.
  - F (`core/foundation::native`): single authoritative place for `forge.toml`/`broadsword.toml` precedence and `resolve_scratch_dir`, currently missing the `check_no_reparse_point` and `write_scratch_artifact`/`StagingDir` helpers.
- **Recommended winner and why:** Move `check_no_reparse_point`, safe bounded reads, `discover_broadsword_root`/`scratch_dir`, `write_scratch_artifact`, and RAII `StagingDir` into `core/foundation::native` (or `core/foundation::path`), and delete the 4+ local copies. Security-critical symlink/reparse logic should never be copy-pasted.
- **Migration effort:** M — extract ~300 lines of canonical path-safety + scratch-I/O helpers into `core/foundation`, then replace callers in all 5 slice crates.
- **Risk:** med — touches symlink/reparse security checks and scratch-dir env precedence tested across both Linux and Windows; keep existing negative symlink/traversal tests passing.
- **Crosses slice boundaries:** yes — `core/foundation/src/native.rs` plus `domains/physics/fluids/src/{config,harness}.rs` and `domains/physics/rigid-body/src/settings.rs`.
- **Replacement-plan overlap:** none.

### D03: 2D/3D vector, point, matrix & SE(3) math types
- **Job:** Representing 2D/3D points, vectors, 3×3 matrices, and rigid SE(3) transforms with dot/cross/norm/normalize/orthonormal-basis operations.
- **Implementations:**
  - A (cross-slice): `core/foundation/src/{vec,mat,quat,transform}.rs` (`DVec2`, `DVec3`, `DRowMat3`, `DQuat`, `DSe3`, `orthonormal_perp_pair`, `rodrigues_rotate`, `DSe3::exp`).
  - B: `domains/cad/assemblies-drawings/src/math.rs:7-221` — defines `type Vec2 = [f64; 2]`, `type Vec3 = [f64; 3]`, `type Mat3 = [[f64; 3]; 3]`, `pub struct Se3` and converts to/from `foundation::{DVec3, DRowMat3, DSe3}` on every call; additionally `domains/cad/assemblies-drawings/src/mobility.rs:701,925-933` defines private `normalize`/`dot`/`cross`, and `domains/cad/assemblies-drawings/src/interference.rs:62` writes its own `axis_angle(&Mat3)`.
  - C: `domains/cad/brep-kernel/src/math.rs:3-252` — despite depending on `foundation`, re-implements `Vec3 = [f64; 3]`, `add3`, `sub3`, `scale3`, `dot3`, `cross3`, `norm_sq3`, `norm3`, `dist3`, `normalize3`, `orthonormal_frame`, and `default_ortho_ref` from scratch; additionally `domains/cad/brep-kernel/src/tessellated_props.rs:526-539` defines private `cross`/`normalize`.
  - D: `domains/cad/parametric-cad/src/occt.rs:1918-1934` — re-implements `dot3`, `cross3`, `dist3` on `[f64; 3]` despite depending on `brep-kernel`.
  - E: `domains/cad/constraint-sketch/` — **four** distinct 2D point types inside a single crate: `src/geom.rs:4` (`pub struct Point { x, y }`), `src/fillet.rs:33` (`pub struct P2 { x, y }`), `src/region_props.rs:53` (`pub struct P2 { x, y }` — duplicate public name!), and `src/circle_tangents.rs:682-692` (raw `[f64; 2]` with private `dot`/`cross`/`norm`).
  - F: `domains/cad/cam/` — **four** representations in one crate: `src/geometry.rs:8,228-247` (`pub type Vec2 = [f64; 2]` + `dist2`/`dot2`/`cross2`/`normalize2`), `src/arc_fit.rs:56-96` (`pub struct Pt { x, y }`), `src/trochoidal.rs:956-966` (private `[f64; 2]` `dot`/`cross`/`dist2`), and `src/surfacing.rs:984-1002` (private `[f64; 3]` `dot`/`cross`/`norm2`/`norm`).
  - G: `domains/geo/gis-core/` — uses `foundation::vec::{DVec2, DVec3}` in `facade.rs`, `proj_native.rs`, `gdal_native.rs`, yet defines a private `struct Vec3` with `dot`/`cross`/`norm` in `src/great_circle.rs:266-318`, `[f64; 2]` in `planar_polygon.rs`/`simplify.rs`, and `(f64, f64)` tuples in `spatial.rs`/`facade.rs`.
- **How they differ:** Incompatible public structs (`Point` vs `fillet::P2` vs `region_props::P2` vs `arc_fit::Pt` vs `DVec2`), inconsistent normalization zero-thresholds (`1e-12` in `assemblies-drawings/src/math.rs:66` vs `1e-15` in `brep-kernel/src/math.rs:164` and `cam/src/geometry.rs:242` vs `hypot` in `constraint-sketch`), and redundant wrapper boilerplate converting `[f64; 3]` <-> `DVec3`.
- **Pros/cons:**
  - `foundation::{DVec2, DVec3, DRowMat3, DSe3}`: single well-tested operator-overloaded API already used across Forge; slight friction if `constraint-sketch` must stay zero-dependency (`tests/structure.rs:87`).
  - Crate-local `[f64; 2]`/`[f64; 3]`/`P2`/`Pt`: zero deps, but causes friction whenever modules interact (even inside the same crate, e.g. `constraint-sketch::fillet::P2` cannot be passed to `constraint-sketch::region_props::polygon_props` or `constraint-sketch::solve` without manual field conversion).
- **Recommended winner and why:** Standardize on `foundation::vec::{DVec2, DVec3}`, `foundation::mat::DRowMat3`, and `foundation::transform::DSe3` across `brep-kernel`, `parametric-cad`, `assemblies-drawings`, `cam`, `eda-pcb`, and `gis-core`. Inside `constraint-sketch` (if its zero-dependency contract is kept), collapse `fillet::P2`, `region_props::P2`, and `circle_tangents` `[f64; 2]` onto the crate's single `geom::Point`.
- **Migration effort:** L — touches public signatures in `constraint-sketch`, `cam`, `brep-kernel`, `assemblies-drawings`, and `gis-core`; internal helpers (`parametric-cad/src/occt.rs`, `mobility.rs`, `surfacing.rs`, `great_circle.rs`) are S/M.
- **Risk:** med — changing `normalize` thresholds (`1e-12` vs `1e-15`) or public struct types requires careful checking of boundary/adversarial tests.
- **Crosses slice boundaries:** yes — `core/foundation/src/{vec,mat,quat,transform}.rs` and `core/mesh-kernel/src/vec3.rs`.
- **Replacement-plan overlap:** none.

### D04: Dense Householder QR, pivoted rank QR & Jacobi eigen/SVD
- **Job:** Dense least-squares solving (`min ||Ax - b||`), numerical Jacobian rank / redundant-row detection, and symmetric 3×3 / general Jacobi SVD/eigendecomposition.
- **Implementations:**
  - A: `domains/cad/constraint-sketch/src/solve.rs:48-140` (`householder_qr` — globally scaled, column-major full-column-rank Householder QR with overflow-safe `col_norm`).
  - B: `domains/cad/constraint-sketch/src/dof.rs:130-175` (`rank_rows` — globally scaled unpivoted Householder QR on $J^T$ with `vec_norm` cloned from `solve.rs:30`).
  - C: `domains/cad/constraint-sketch/src/diagnose.rs:281-335` (`rank_redundant_rows` — near line-for-line copy-paste of `dof.rs:130-175` inside the *same crate*, down to identical comments at `diagnose.rs:279-280` vs `dof.rs:125-126`).
  - D: `domains/cad/parametric-cad/src/features.rs:377-458` (`householder_qr_solve` — unscaled row-major Householder QR for its legacy sketch solver).
  - E: `domains/cad/assemblies-drawings/src/solver.rs:463-559` (`solve_augmented_qr` — row-major augmented Levenberg-Marquardt Householder QR) and `domains/cad/assemblies-drawings/src/solver.rs:561-666` (`compute_row_rank_qr` — column-pivoted Householder QR on $J^T$, unscaled).
  - F: `domains/cad/assemblies-drawings/src/mobility.rs:1091-1150` (`pivoted_qr` — LAPACK `dlarfg`-style column-pivoted Householder QR with `scaled_norm`, plus one-sided Jacobi SVD in the same file).
  - G: `domains/cad/brep-kernel/src/tessellated_props.rs:479-524` (`jacobi_eigen` — 3×3 cyclic Jacobi symmetric eigensolver).
  - H (cross-slice): `core/numerics/src/dense.rs:642-1150` (`solve_qr_least_squares`, `symmetric_eigen_jacobi`, `svd`, `lstsq`) and `core/numerics/src/optimize.rs:204` (`levenberg_marquardt`).
- **How they differ:** Numerical robustness varies wildly across the 7 Householder QR copies: `mobility.rs::pivoted_qr` and `constraint-sketch/src/solve.rs` carefully avoid `x*x` overflow/underflow via scaling/`hypot` and `dlarfg`, whereas `parametric-cad/src/features.rs:377` and `assemblies-drawings/src/solver.rs:463,561` use unscaled `norm_sq += v * v` that overflows past `1e154`. Inside `constraint-sketch`, `dof.rs` and `diagnose.rs` even duplicate the identical `rank_rows` function with minor loop-range differences (`columns[j..]` vs `columns[j+1..]`).
- **Pros/cons:**
  - Local copies (A–G): avoid a `numerics` dependency, but multiply subtle numerical edge cases and maintenance across 4 crates.
  - `core/numerics` (H): centralized dense linear algebra with both `faer` and pure-Rust `_std` backends, though it currently lacks a rank-revealing column-pivoted QR (`pivoted_qr`) and non-pivoted equation-order redundancy scan.
- **Recommended winner and why:**
  1. Immediately deduplicate `dof.rs::rank_rows` and `diagnose.rs::rank_redundant_rows` (and `col_norm`/`vec_norm`) into one internal `qr` helper inside `constraint-sketch`.
  2. Promote `mobility.rs::pivoted_qr`'s overflow-safe `dlarfg` pivoted QR into `core/numerics/src/dense.rs`, and migrate `assemblies-drawings/{solver,mobility}.rs`, `brep-kernel/src/tessellated_props.rs`, and `parametric-cad/src/features.rs` (if not retired by D06) onto `core/numerics`.
- **Migration effort:** M — S for deduplicating within `constraint-sketch`; M for extending `core/numerics` with pivoted QR and migrating `assemblies-drawings`/`brep-kernel`.
- **Risk:** med — rank cutoffs and overflow behavior are tested adversarially (`mobility.rs` huge-entry tests, `tessellated_props.rs` Jacobi tests); must preserve exact tolerances.
- **Crosses slice boundaries:** yes — `core/numerics/src/{dense,optimize}.rs`.
- **Replacement-plan overlap:** `R13` (`faer`, `keep-for-now`, P2, N1/N2) in `broadsword:review/parity-roadmap/REPLACEMENT-PLAN.md` — `core/numerics` is the sanctioned dense linear-algebra layer.

### D05: 2D planar polygon & segment geometry primitives
- **Job:** Computing 2D polygon signed area, point-in-polygon / winding number, point-to-segment distance, and segment-segment intersection.
- **Implementations:**
  - Signed area (6 copies): `domains/geo/gis-core/src/planar_polygon.rs:228` (`signed_area`, origin-shifted & overflow-scaled); `domains/cad/constraint-sketch/src/region_props.rs:236` (Green's theorem for polygons + arcs); `domains/cad/brep-kernel/src/brep.rs:2454` (`signed_area_2d`, naive shoelace); `domains/cad/assemblies-drawings/src/brep_convert.rs:119` (`signed_area_2d`, naive shoelace); `domains/cad/cam/src/geometry.rs:214` (`signed_area_pts`, naive shoelace); `domains/eda/eda-pcb/src/copper_zone.rs:343` (`polygon_signed_area`, naive shoelace).
  - Point-in-polygon / winding number (5 copies): `domains/geo/gis-core/src/planar_polygon.rs:401` (`winding_number`, overflow-safe Dan Sunday + boundary classification); `domains/cad/brep-kernel/src/brep.rs:2560` (`point_in_polygon_2d`, naive even-odd ray-cast); `domains/cad/cam/src/geometry.rs:261` (`point_in_polygon_ray`, naive ray-cast) **and** `:719` (`winding_number`, unscaled Dan Sunday — two copies in one file); `domains/eda/eda-pcb/src/copper_zone.rs:355` (`point_in_polygon`, ray-cast with `1e-9` boundary inclusion).
  - Point-to-segment distance (6 copies): `domains/geo/gis-core/src/planar_polygon.rs:413` (`point_to_segment_within`, overflow-safe); `domains/geo/gis-core/src/simplify.rs:63,115,143` (`point_to_segment_dist_scaled`/`_sq`/`point_to_segment_dist`); `domains/cad/brep-kernel/src/brep.rs:2576` (`point_to_segment_dist_2d`); `domains/cad/cam/src/geometry.rs:249` (`point_segment_distance`); `domains/cad/cam/src/arc_fit.rs:414` (`dist_to_segment`); `domains/eda/eda-pcb/src/board.rs:588` (`dist_point_segment`).
  - Segment-segment intersection (4 copies): `domains/cad/brep-kernel/src/brep.rs:2516` (`segments_intersect_2d`); `domains/cad/cam/src/geometry.rs:618` (`segments_intersect_or_touch`); `domains/eda/eda-pcb/src/board.rs:605` (`segments_intersect`); `domains/cad/constraint-sketch/src/region_props.rs:635,647` (`segments_properly_intersect`, `segments_intersect`).
- **How they differ:** Boundary and extreme-scale behavior diverge sharply: `gis-core/src/planar_polygon.rs` and `gis-core/src/simplify.rs` are origin-shifted and scale-safe across the full `f64` range and classify boundary points explicitly; the CAD and EDA copies use unshifted shoelace sums (prone to catastrophic cancellation far from origin), inconsistent boundary semantics (excluded in `brep.rs`/`cam`, included at `1e-9` in `copper_zone.rs`), and different epsilon policies (`1e-24` fixed vs coordinate-scaled).
- **Pros/cons:**
  - `gis-core/src/planar_polygon.rs` + `simplify.rs`: highest numerical quality, thoroughly tested for `1e154` / subnormal / vertex-ray degeneracies.
  - Scattered copies: fast to write locally, but create subtle geometric disagreement across CAD/CAM/EDA/GIS.
- **Recommended winner and why:** Promote the overflow-safe 2D polygon and segment primitives from `gis-core/src/{planar_polygon,simplify}.rs` (plus segment intersection with configurable tolerance) into a shared lower-layer module (e.g., `core/foundation` or a dedicated `core` 2D geometry crate) and call it from `gis-core`, `brep-kernel`, `assemblies-drawings`, `cam`, and `eda-pcb`.
- **Migration effort:** M — extract ~350 lines of tested 2D geometry into `core/`, then replace local helpers in 5 crates (preserving each caller's boundary-inclusion flag).
- **Risk:** med — polygon offset/booleans in `cam` and copper pours in `eda-pcb` are sensitive to collinear/boundary tolerances; test suites in all 5 crates catch regressions immediately.
- **Crosses slice boundaries:** yes — `core/foundation/src/intersect.rs`, `platform/vector2d`, and the RW2 roadmap track explicitly calls for sharing lower-layer topology across GIS, CAM, and EDA.
- **Replacement-plan overlap:** `RW2` ("Scene, geography and engineering: Z2 shares lower-layer topology with CAM/EDA") in `broadsword:review/parity-roadmap/REPLACEMENT-PLAN.md`.

### D06: Dual 2D constraint-sketch specs & solvers in `parametric-cad`
- **Job:** Defining, validating, and solving constrained 2D sketches on a `SketchPlane` to produce a `SolvedSketch` for downstream `Extrude`/`Revolve`/`ExtrudeCut` features.
- **Implementations:**
  - A: `domains/cad/parametric-cad/src/features.rs:28-54,85-200,377-458` — legacy `SketchSpec` + `SketchConstraint` solved by a hand-rolled Gauss-Newton + backtracking line search + unscaled `householder_qr_solve` inside `parametric-cad`.
  - B: `domains/cad/parametric-cad/src/constrained_sketch.rs:38-590` and `domains/cad/parametric-cad/src/features.rs:58-83` — newer `ConstrainedSketchSpec` + `GeometricConstraint` that lowers onto the dedicated `constraint-sketch` crate (`analyse_at` for DOF diagnostics + `constraint_sketch::solve::solve`). Note also that `solve_sketch` (`features.rs:28-52`) and `solve_constrained_sketch` (`features.rs:58-82`) copy-paste the exact same 20-line `SketchPlane` resolution block.
- **How they differ:** A only supports a legacy constraint subset with an unscaled QR solver and no DOF/redundancy diagnosis; B delegates to `constraint-sketch`, giving scaled QR, explicit under/over-constrained DOF diagnostics, and broader geometric constraints (`Coincident`, `Parallel`, `Perpendicular`, `Horizontal`, `Vertical`, `Distance`, `Fix`). Both emit identical `SolvedSketch` outputs and must be maintained separately in `codec.rs`, `history.rs`, `occt.rs`, and `features.rs`.
- **Pros/cons:**
  - A: keeps existing `PCAD_V1` fixture files working without translation; duplicates the entire sketch solver stack with inferior numerical scaling.
  - B: uses the dedicated, rigorously tested `constraint-sketch` crate.
- **Recommended winner and why:** Standardize on `ConstrainedSketchSpec` + `constraint-sketch`. Keep `SketchSpec` deserialization in `codec.rs` for backward compatibility, but lower `SketchSpec` onto `constraint-sketch` (or `ConstrainedSketchSpec`) so the hand-rolled solver in `features.rs:85-465` can be deleted, and factor out the shared `resolve_sketch_plane_frame` helper.
- **Migration effort:** M — write a `SketchSpec -> ConstrainedSketchSpec` lowering pass, verify all `parametric-cad` fixture/oracle tests pass, and delete ~380 lines of legacy solver code in `features.rs`.
- **Risk:** med — `parametric-cad` oracle tests check exact `PCAD_V1` round-trips and tight tolerances; lowering must preserve identical `SolvedSketch` outputs and error categories.
- **Crosses slice boundaries:** no (confined to `domains/cad/`).
- **Replacement-plan overlap:** none.

### D07: Dual transactional CAD sessions (`PartSession` vs `OcctPartSession`) & B-rep engines
- **Job:** Managing a transactional parametric CAD editing session (command execution, undo/redo, revision tracking, DAG dirty scheduling, suppression, failed-proposal recording, `PCAD_V1` save/reopen) and evaluating B-rep solids + STEP exchange.
- **Implementations:**
  - A: `domains/cad/parametric-cad/src/transaction.rs:24-450` (`PartSession` backed by pure-Rust `brep_kernel::brep::Solid` + `brep_kernel::step` + `brep_kernel::fillet`).
  - B: `domains/cad/parametric-cad/src/occt.rs:395-955` (`OcctPartSession` backed by `brep_kernel::occt_native::OcctShape`).
  - Underlying B-rep/STEP duality: `domains/cad/brep-kernel/src/{brep,step,fillet}.rs` (pure Rust) vs `domains/cad/brep-kernel/src/occt_native.rs` + `native/occt_c_bridge.cpp` (dynamic OCCT 8.0.2 bridge).
- **How they differ:** The *session shell* in `transaction.rs` and `occt.rs` duplicates ~20 nearly identical public methods (`new`, `from_document`, `load_from_str`, `set_suppressed`, `apply_command`, `edit_dimension`, `edit_feature_param`, `undo`, `redo`, `regenerate_all`, `save_to_string`, `save_and_reopen`, `stage_and_commit`, `record_failure`). Meanwhile, `OcctPartSession` has `edit_dimension_checked` and `OcctRegenStats` while `PartSession` does not, causing API drift between the two session types.
- **Pros/cons:**
  - Separate structs: easy initial prototyping for OCCT; every new command or transaction invariant must be patched twice and already diverges (`edit_dimension_checked`, `last_regen_stats`).
  - Unified `PartSession<E: SolidEvaluator>` (with type aliases `NativePartSession` / `OcctPartSession`): single transaction/rollback state machine, zero API drift, while cleanly isolating the pure-Rust vs OCCT evaluators.
- **Recommended winner and why:** **Keep both B-rep evaluators on purpose** during the long-term OCCT replacement transition (`REPLACEMENT-PLAN.md` N05), but **unify the session orchestration** in `parametric-cad` behind a generic `PartSession<E>` trait/backend so command history, revisioning, dirty scheduling, and atomic rollback exist in one place.
- **Migration effort:** M — extract a `FeatureEvaluator` trait for staging/committing feature outputs, unify `transaction.rs` and `occt.rs` session wrappers, keep `PartSession` and `OcctPartSession` as type aliases for API compatibility.
- **Risk:** med — rollback atomicity and incremental-regeneration tests (`tests/occt_incremental.rs`, `tests/failure.rs`) must remain untouched in behavior.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** `N05` (`occt` 8.0.2-novtk, `replace-in-house`, P3/XL, RW3, tracks C1–C5) in `broadsword:review/parity-roadmap/REPLACEMENT-PLAN.md`.

### D08: Custom undo/history stack in `parametric-cad` vs `foundation::undo`
- **Job:** Maintaining bounded undo/redo command stacks with atomic command groups (`Group`), eviction caps, and rollback on failure.
- **Implementations:**
  - A: `domains/cad/parametric-cad/src/history.rs:9-817` (`Command` enum, `CommandHistory` with `max_history_entries` cap, `Group` variant, `push_committed`, `step_undo`, `step_redo`).
  - B (cross-slice): `core/foundation/src/undo.rs:34-269` (`trait Command<D>`, `History<D>` with capacity cap, `GroupCommand`, merge support, `VecDeque` undo stack + redo stack).
- **How they differ:** A uses a concrete serializable `Command` enum (encoded into `PCAD_V1` files by `domains/cad/parametric-cad/src/codec.rs:1978`) and returns typed `ParametricError`, with undo/redo applied transactionally on cloned candidate documents inside `PartSession`. B uses `Box<dyn Command<D>>` (non-serializable), mutates `doc` in place, and returns `Result<(), String>` wrapped in `UndoError`.
- **Pros/cons:**
  - A: deterministic serialization and clone-then-commit transactional safety; duplicates bounded undo/redo cursor/eviction bookkeeping.
  - B: reusable across Studio/editors; `Box<dyn Command<D>>` cannot be serialized to `PCAD_V1` without extra plumbing.
- **Recommended winner and why:** Keep `parametric-cad::Command` as a concrete enum (required for `PCAD_V1` persistence), and either parameterize `foundation::undo::History<D, C = Box<dyn Command<D>>>` over concrete command types + error type, or extract a small generic `BoundedHistory<C>` cursor/eviction buffer in `foundation::undo` so stack invariants are shared.
- **Migration effort:** M — generalize `foundation::undo` without breaking existing `Box<dyn Command<D>>` callers, then back `CommandHistory` with it.
- **Risk:** low — eviction-cap persistence is well covered by `parametric-cad/tests/history.rs` and `adversarial_regression.rs`.
- **Crosses slice boundaries:** yes — `core/foundation/src/undo.rs` (and `core/mesh-kernel/src/undo.rs` has a third undo implementation).
- **Replacement-plan overlap:** none.

### D09: Triangle mesh volume & mass properties (`tessellated_props` vs `bom`)
- **Job:** Computing enclosed solid volume from a closed triangle mesh (`vertices: &[[f64; 3]]`, `triangles: &[[u32; 3]]`).
- **Implementations:**
  - A: `domains/cad/brep-kernel/src/tessellated_props.rs:106-310` (`MeshProps::compute` — validates manifold closure, consistent winding, finiteness, and non-zero volume; shifts vertices to the bounding-box center; integrates volume, area, centroid, and inertia with Neumaier compensated summation).
  - B: `domains/cad/assemblies-drawings/src/bom.rs:208-216` (`part_shape_geometry_metrics` for `PartShape::BrepMesh` — inline uncompensated `signed_vol_6 += dot3(v0, cross3(v1, v2))` shifted only to `mesh.vertices[0]`, without checking mesh closure or consistent orientation, even though `assemblies-drawings` already depends on `brep-kernel`).
- **How they differ:** A fails closed on open/non-manifold/inconsistent meshes and stays accurate to a few ULPs regardless of triangle order or distance from origin; B silently returns a garbage volume if a mesh has flipped or missing triangles and suffers order-dependent summation error.
- **Pros/cons:**
  - A: mathematically rigorous, order-independent, fail-closed; slightly more work per call (computes inertia too unless a volume-only entry point is exposed).
  - B: 8 lines inline; no manifold validation and no compensated summation.
- **Recommended winner and why:** Standardize on `brep_kernel::tessellated_props` (exposing a lightweight `MeshProps::compute_volume` or calling `MeshProps::compute` directly from `assemblies-drawings/src/bom.rs`).
- **Migration effort:** S — replace lines 208–216 in `assemblies-drawings/src/bom.rs` with a call to `brep_kernel::tessellated_props`.
- **Risk:** low — verify whether any `BrepMesh` BOM test passes an open mesh intentionally (if so, document or fix the fixture).
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D10: Dual regenerated drawing wrappers (`RegeneratedDrawing` vs `RegeneratedBrepDrawing`)
- **Job:** Binding parametric `PartSession`s into an `Assembly`, solving mates, generating orthographic `DrawingSheet`s, checking staleness against current source sessions, and exporting DXF R12.
- **Implementations:**
  - A: `domains/cad/assemblies-drawings/src/regenerated.rs:24-224` (`ExtrusionPart` + `CapMate` + `Source` + `RegeneratedDrawing`) — restricted to 8-vertex, 6-face, 12-edge axis-aligned rectangular extrusions mated exclusively via `CapMate` (converted to Z-axis `MateKind::Slider`).
  - B: `domains/cad/assemblies-drawings/src/regenerated.rs:228-403` (`BrepPart` + `BrepPartSource` + `BrepSourceSnapshot` + `RegeneratedBrepDrawing`) — general superset supporting arbitrary `PartSession`, `PartShape`, or `BrepMeshData`, arbitrary `Mate`s, and pluggable `DrawingProjector`s.
- **How they differ:** Both maintain identical `{ source, solved, sheet }` structs with `build`, `solved`, `sheet`, and `export_current` staleness-checking methods in the same file. A hardcodes box-extrusion validation and `CapMate -> Slider` conversion; B generalizes all of it.
- **Pros/cons:**
  - A: legacy convenience for simple stacked rectangular plates; duplicates snapshot/staleness/export logic.
  - B: strictly more general and supports exact analytic B-rep projection (`ARC`/`CIRCLE`) and custom projectors.
- **Recommended winner and why:** Standardize on `BrepPart` + `RegeneratedBrepDrawing`. If `CapMate` convenience is still desired, implement `RegeneratedDrawing` as a thin wrapper delegating to `RegeneratedBrepDrawing` (or a `CapMate::to_mate` helper) instead of duplicating the snapshot and export lifecycle.
- **Migration effort:** S — keep `ExtrusionPart`/`CapMate` as a tiny adapter over `RegeneratedBrepDrawing`, or migrate `tests/regenerated.rs` directly.
- **Risk:** low — self-contained inside `domains/cad/assemblies-drawings`.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D11: Overlapping CAM machining formulas & three cutter/tool types
- **Job:** Representing CNC milling cutters and computing radial chip thinning factor (RCTF/CTF), spindle RPM from surface speed, and ball-nose scallop (cusp) height.
- **Implementations:**
  - Radial chip thinning (2 copies): `domains/cad/cam/src/feeds_speeds.rs:143-185` (`chip_thinning_factor`, returning `FeedError`) vs `domains/cad/cam/src/chip_thinning.rs:155-165` (`radial_chip_thinning_factor`, returning `ChipThinningError`).
  - Spindle RPM `1000 * Vc / (pi * D)` (2 copies): `domains/cad/cam/src/feeds_speeds.rs:94-116` (`rpm`) vs `domains/cad/cam/src/chip_thinning.rs:226-251` (`ball_nose_effective_rpm`, with a subtly better overflow guard when `PI * d_eff` overflows to `inf` while `1000 * vc` stays finite!).
  - Ball-nose scallop/cusp height `R - sqrt(R^2 - (s/2)^2)` (2 copies): `domains/cad/cam/src/chip_thinning.rs:256-274` (`scallop_height`, flat surface only) vs `domains/cad/cam/src/scallop_height.rs:307-365` (`scallop_from_stepover` / `stepover_from_scallop`, supporting flat/convex/concave surfaces and Ball/BullNose/Flat cutters).
  - Cutter types (3 distinct public types in one crate): `domains/cad/cam/src/toolpath.rs:12-40` (`ToolSpec` + `ToolProfile::{FlatEndMill, BallNose}`), `domains/cad/cam/src/feeds_speeds.rs:24-29` (`pub struct Cutter { diameter_mm, flutes }`), and `domains/cad/cam/src/scallop_height.rs:64-82` (`pub enum Cutter { Ball { radius }, BullNose { radius, corner_radius }, Flat { radius } }`).
- **How they differ:** Not only are the same formulas implemented twice in adjacent files with different error enums (`FeedError` vs `ChipThinningError` vs `ScallopError`), their edge-case arithmetic already diverged: `chip_thinning::ball_nose_effective_rpm` explicitly checks `num.is_finite() && den.is_finite()` to avoid returning `0.0` when `PI * d_eff` overflows, whereas `feeds_speeds::rpm` only checks `!result.is_finite()` (so `finite / inf = 0.0` would slip through!). Also `toolpath::ToolSpec` uses diameter while `scallop_height::Cutter` uses radius, and `feeds_speeds::Cutter` omits end profile altogether.
- **Pros/cons:**
  - Current 3-module split: each module was written standalone with its own types/errors; causes duplicated math, divergent overflow bugs, and caller confusion over two `Cutter` types and two `scallop_height` APIs.
  - Unified formulas + canonical `ToolProfile`/`ToolSpec`: single source of truth for each machining equation and one cutter model across toolpathing and feeds/speeds.
- **Recommended winner and why:**
  - Keep `scallop_height::scallop_from_stepover` as the canonical scallop calculation (have `chip_thinning::scallop_height` delegate or deprecate it).
  - Keep `chip_thinning::radial_chip_thinning_factor` as the canonical RCTF (call from `feeds_speeds::chip_thinning_factor`).
  - Keep `chip_thinning::ball_nose_effective_rpm`'s overflow-safe RPM kernel and share it with `feeds_speeds::rpm`.
  - Unify cutter geometry around `ToolProfile` (adding `BullNose { corner_radius_mm }`) and `ToolSpec` (with optional flute count).
- **Migration effort:** S — internal refactoring inside `domains/cad/cam` (can keep thin delegating re-exports if preserving public API).
- **Risk:** low — all three modules have thorough unit/boundary test suites (`tests/feeds_speeds.rs`, `tests/chip_thinning.rs`, `tests/scallop_height.rs`).
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D12: Duplicate annular-ring DRC & BOM grouping/refdes sorting in `eda-pcb`
- **Job:** (1) Checking PCB pad/via annular ring and minimum drill rules; (2) grouping PCB components into Bill of Materials rows and ordering reference designators.
- **Implementations:**
  - Annular ring & drill DRC:
    - A: `domains/eda/eda-pcb/src/drc.rs:212-255,335-365` — inline nominal ring calculation `(min_pad_dim - drill) * 0.5 < rules.min_annular_ring_mm - DRC_EPS` (`DRC_EPS = 1e-6`), reporting `DrcViolation` / `EdaError`.
    - B: `domains/eda/eda-pcb/src/annular_ring.rs:129-219` — standalone `nominal_ring`, `worst_case_ring`, `aspect_ratio`, `check` (supports `drill_position_tolerance_mm`, drill breakout, plated aspect ratio, `COMPARISON_TOL_MM = 1e-9`, reporting `RingViolation` / `RingError`), completely unwired from `drc.rs`.
  - BOM grouping & refdes ordering:
    - C: `domains/eda/eda-pcb/src/fab.rs:3388-3414` (`generate_bom_csv`) — groups by `(footprint, value, side)`, sorts refdes **lexicographically** (`refdes_list.sort()` -> `"R1 R10 R2"`), and joins with spaces.
    - D: `domains/eda/eda-pcb/src/refdes_ranges.rs:196-237` (`group_bom`) — parses structured `RefDes`, sorts **naturally** (`R1, R2, ..., R10`), formats compact ranges (`"R1-R4, R9, R10"`), and groups by `(value, footprint)` (omitting board side), completely unwired from `fab.rs`.
- **How they differ:** Both `annular_ring.rs` and `refdes_ranges.rs` are clean standalone engineering modules that duplicate responsibilities already handled by `drc.rs` and `fab.rs`, with divergent tolerances (`1e-6` vs `1e-9`), divergent capabilities (breakout/aspect-ratio vs nominal-only; natural vs ASCII sort; side-aware vs side-agnostic BOM grouping), and disconnected error types.
- **Pros/cons:**
  - `drc.rs` / `fab.rs`: integrated into the full PCB fabrication pipeline and golden tests, but miss worst-case registration tolerance, aspect ratio, and natural refdes sorting.
  - `annular_ring.rs` / `refdes_ranges.rs`: richer domain math/formatting, but orphaned from actual board DRC and fab export.
- **Recommended winner and why:** Wire `annular_ring::check` into `drc.rs` (defaulting `drill_position_tolerance_mm = 0.0` so existing nominal checks stay unchanged while enabling opt-in worst-case/aspect-ratio checks), and use `refdes_ranges::RefDes` natural sorting inside `fab.rs::generate_bom_csv` (keeping space-separated expansion as default so `fab/assembly_check.rs` remains compatible, with compact range formatting opt-in).
- **Migration effort:** S — small wiring changes inside `domains/eda/eda-pcb/src/{drc,fab}.rs`.
- **Risk:** low — check whether any golden BOM CSV test asserts lexicographical ordering (`R10` before `R2`).
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D13: Dual Gerber RS-274X & Excellon parsers in `eda-pcb`
- **Job:** Parsing RS-274X/X2 Gerber photoplotter files (`FSLA`, `AD` apertures, coordinates, `D01`/`D02`/`D03`, `G36`/`G37`) and Excellon drill files (`M48`, tool definitions, hits).
- **Implementations:**
  - A: `domains/eda/eda-pcb/src/fab.rs:558-1150` (`parse_gerber_rs274x`, `parse_gerber_fs`, `parse_gerber_add`, `parse_gerber_coord_op`, `parse_excellon`) — structural round-trip parser used by `verify_fab_round_trip`.
  - B: `domains/eda/eda-pcb/src/gerber_verifier.rs:820-1350` (`parse_gerber_independent`, `parse_fsla`, `parse_add_independent`, `parse_coord_stmt`, `parse_excellon_independent`) — independent from-scratch parser feeding the DPI rasterizing visual verifier.
- **How they differ:** A parses directly into `ParsedGerber`/`ParsedExcellon` matching `fab.rs`'s export representation for geometric round-trip checks; B intentionally shares no parser code or `PcbBoard` structs with `fab.rs` so that an exporter/parser bug cannot mask itself during verification, and feeds a bitmap rasterizer.
- **Pros/cons:**
  - Keeping both: eliminates circular self-testing of Gerber/Excellon output (which would otherwise violate independent verification); doubles parser maintenance when adding new Gerber commands.
  - Merging: reduces LOC, but breaks verification independence.
- **Recommended winner and why:** **Keep both, on purpose.** As `gerber_verifier.rs:3-5` explicitly states, keeping the rasterizing verifier's parser independent of `fab.rs` prevents circular bugs in fabrication export. Document this cross-reference in `fab.rs` so future contributors don't accidentally merge them.
- **Migration effort:** S (documentation comment only, if desired).
- **Risk:** low.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D14: RFC 4180 CSV escaping & parsing
- **Job:** Escaping CSV fields and parsing RFC 4180 CSV records for Bill of Materials and pick-and-place centroid tables.
- **Implementations:**
  - A: `domains/cad/assemblies-drawings/src/bom.rs:640-795` (`write_csv_field`, `parse_rfc4180_records`) — full state-machine RFC 4180 parser handling CRLF/LF, embedded newlines inside quotes, doubled quotes, and rejecting stray quotes in unquoted fields or trailing junk after closing quotes.
  - B: `domains/eda/eda-pcb/src/fab.rs:3371-3379,3454-3485` (`csv_escape`, `parse_csv_line`) — splits input by `.lines()` first (breaking on quoted embedded newlines) and toggles `in_quotes` on any `"` anywhere in an unquoted field (accepting malformed CSV silently).
  - C: `domains/eda/eda-pcb/src/fab/assembly_check.rs:138-206` (`rows::<N>`) — a *second* full RFC 4180 character-by-character parser inside `eda-pcb` itself, strictly handling CRLF, quoted newlines, and stray-quote errors.
- **How they differ:** `eda-pcb` alone has two CSV parsers with contradictory strictness: `fab.rs::parse_csv_line` accepts malformed mid-field quotes and breaks on quoted newlines, whereas `fab/assembly_check.rs::rows` and `assemblies-drawings/src/bom.rs::parse_rfc4180_records` enforce RFC 4180 properly.
- **Pros/cons:**
  - A / C: strict RFC 4180 compliance, clean diagnostics with row/column numbers.
  - B: buggy on quoted newlines and stray mid-field quotes.
- **Recommended winner and why:** Immediately replace `fab.rs::parse_csv_line` with `assembly_check.rs::rows` inside `eda-pcb` (unless `verify_bom_and_centroid` is intentionally redundant with `verify_assembly_csvs`), and consider promoting a tiny shared RFC 4180 reader/writer into `core/foundation` (or `core/foundation::serial`) so `assemblies-drawings` and `eda-pcb` share one parser.
- **Migration effort:** S — ~80 lines to unify inside `eda-pcb` (or promote to `core/foundation`).
- **Risk:** low — both crates already have malformed-CSV rejection tests (`bom.rs:1084`, `tests/independent_fab.rs`).
- **Crosses slice boundaries:** no currently (would become `yes` if promoted to `core/foundation`).
- **Replacement-plan overlap:** none.

### D15: Geographic Lat/Lon types, Haversine distance & angle normalization in `gis-core`
- **Job:** Representing WGS84 geographic coordinates, computing spherical Haversine distance, defining the mean Earth radius constant, and normalizing longitudes/bearings.
- **Implementations:**
  - Geographic coordinate structs (4 distinct structs + tuples in one crate):
    - A: `domains/geo/gis-core/src/proj.rs:12-21` (`pub struct LonLat { pub lon_deg: f64, pub lat_deg: f64 }` — **lon-first**, unvalidated).
    - B: `domains/geo/gis-core/src/great_circle.rs:46-71` (`pub struct LatLon { pub lat_deg: f64, pub lon_deg: f64 }` — **lat-first**, normalizes `lon_deg` into `(-180.0, 180.0]`).
    - C: `domains/geo/gis-core/src/rhumb_line.rs:33-57` (`pub struct LatLon { pub lat_deg: f64, pub lon_deg: f64 }` — **lat-first**, rejects `lon` outside `[-180, 180]` instead of normalizing!).
    - D: `domains/geo/gis-core/src/polyline_codec.rs:78-90` (`pub struct LatLon { pub lat: f64, pub lon: f64 }` — **lat-first**, different field names `lat`/`lon`, unvalidated `const fn new`).
    - Plus `geohash.rs` uses raw `(lat, lon)` + `GeoCell { lat, lon, ... }`, and `facade.rs`/`proj_native.rs` use `foundation::vec::DVec2` (`x = lon, y = lat`).
  - Mean Earth radius constant (3 copies): `proj.rs:270` (`MEAN_EARTH_RADIUS_M = 6_371_008.8`), `great_circle.rs:21` (`pub const MEAN_EARTH_RADIUS_M = 6_371_008.8`), `rhumb_line.rs:21` (`pub const EARTH_RADIUS_M = 6_371_008.8`).
  - Haversine distance (2 copies): `domains/geo/gis-core/src/proj.rs:269-280` (`haversine_distance_m`, unvalidated, takes `LonLat`) vs `domains/geo/gis-core/src/great_circle.rs:461` (`haversine_distance`, validated, configurable `Sphere`, takes `great_circle::LatLon`).
  - Longitude & bearing normalization (2 copies with **conflicting conventions**): `domains/geo/gis-core/src/great_circle.rs:214-239` (`normalize_lon_deg` -> `(-180.0, 180.0]`, returns `Result`) vs `domains/geo/gis-core/src/rhumb_line.rs:300-314` (`normalize_lon_deg` -> `[-180.0, 180.0)`, returns `f64`).
- **How they differ:** Three different public structs in the same crate are all named `LatLon` (`great_circle::LatLon`, `rhumb_line::LatLon`, `polyline_codec::LatLon`), alongside `proj::LonLat` with swapped argument order (`(lon, lat)` vs `(lat, lon)` — a notorious GIS bug magnet!). Furthermore, `great_circle` maps `-180.0` to `+180.0` while `rhumb_line` maps `+180.0` to `-180.0`.
- **Pros/cons:**
  - Status quo: impossible to compose `great_circle`, `rhumb_line`, `polyline_codec`, and `proj` without manual struct-to-struct copying and axis-order mental overhead.
  - Unified `GeoCoord` / `LatLon` + shared constants/normalization: zero conversion glue, eliminates axis-order confusion, one consistent antimeridian convention.
- **Recommended winner and why:** Define a single crate-level geographic coordinate type in `gis-core` (e.g., `GeoCoord` with explicit named constructors `from_lat_lon` / `from_lon_lat` and `From`/`TryFrom` conversions for `DVec2`), export one `MEAN_EARTH_RADIUS_M`, unify `normalize_lon_deg` / `normalize_bearing_deg` / `canonical_zero`, and have `proj::haversine_distance_m` delegate to `great_circle::haversine_distance`.
- **Migration effort:** M — update signatures across 4 modules and their test suites in `domains/geo/gis-core` (or re-export type aliases during transition).
- **Risk:** med — antimeridian boundary tests in `tests/great_circle.rs` and `tests/rhumb_line.rs` assert opposite endpoints (`+180` vs `-180`); pick one convention and update tests explicitly.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D16: UTM zone lookup, 2D bounds (`Aabb` vs `GeoBounds`), & raster sampling/slope in `gis-core`
- **Job:** (1) Computing the UTM zone for a WGS84 coordinate; (2) representing a 2D axis-aligned bounding box; (3) performing bilinear elevation sampling and finite-difference slope/aspect over a north-up grid; (4) parsing OSM/rasters and computing geodesics via pure-Rust vs native GDAL/PROJ.
- **Implementations:**
  - UTM zone lookup (2 copies):
    - A: `domains/geo/gis-core/src/proj.rs:64-73` (`utm_zone_for_lon`, naive `((wrapped + 180.0) / 6.0).floor() + 1` — ignores Norway `32V`, Svalbard `31X/33X/35X/37X`, and `[-80, 84]` latitude bounds).
    - B: `domains/geo/gis-core/src/utm_zone.rs:124-162` (`zone_for(lat_deg, lon_deg)` — full standard UTM zone + band lookup with Norway/Svalbard overrides and range validation).
  - 2D bounding box (2 identical structs in the same crate):
    - C: `domains/geo/gis-core/src/spatial.rs:11-56` (`pub struct Aabb { min_x, min_y, max_x, max_y }`).
    - D: `domains/geo/gis-core/src/facade.rs:82-155` (`pub struct GeoBounds { min_x, min_y, max_x, max_y }`).
  - Bilinear DEM sampling & finite-difference slope/aspect (2 copies):
    - E: `domains/geo/gis-core/src/raster.rs:151-220` (`DemGrid::sample_bilinear`, `slope_aspect_rad` — exact world-space center snapping; strict `[origin, origin + count * cellsize]` bounds).
    - F: `domains/geo/gis-core/src/facade.rs:738-840` (`GeoRaster::sample_bilinear`, `slope_aspect_rad` — `1e-12` pixel-space center snapping and `1e-9` outer bounds tolerance).
  - Dual pure-Rust vs native GDAL/PROJ stacks: `proj.rs` / `osm.rs` / `raster.rs` (pure Rust, zero SDK required) vs `proj_native.rs` / `gdal_native.rs` / `facade.rs` (dynamic PROJ 9 + GDAL 3.13).
- **How they differ:** `proj::wgs84_to_utm` produces the wrong UTM zone for western Norway and Svalbard because it calls `utm_zone_for_lon` instead of `utm_zone::zone_for`. `GeoRaster::sample_bilinear` and `DemGrid::sample_bilinear` duplicate the same bilinear and 4-point gradient formulas yet disagree near cell centers adjacent to NODATA (`1e-12` snap vs exact world-space equality). Meanwhile, `Aabb` and `GeoBounds` are structurally identical 4-`f64` boxes with non-interoperable methods.
- **Pros/cons:**
  - Pure-Rust vs native GDAL/PROJ (`proj`/`osm`/`raster` vs `facade`): keeping both is justified when callers need zero-SDK lightweight math/ASCII-DEM/XML parsing alongside full GDAL/PROJ drivers (`REPLACEMENT-PLAN.md` N06).
  - Duplicate `utm_zone_for_lon`, `Aabb`/`GeoBounds`, and bilinear/slope kernels: purely accidental divergence with real correctness bugs (Norway/Svalbard UTM zone, NODATA center-snap discrepancy).
- **Recommended winner and why:** Keep the pure-Rust vs native GDAL/PROJ boundary on purpose (per N06), but (a) route `proj::wgs84_to_utm` through `utm_zone::zone_for` (or keep `utm_zone_for_lon` documented as raw longitudinal-band-only), (b) merge `Aabb` and `GeoBounds` into one shared 2D bounds struct (or `From` bridge), and (c) share one exact-center-snapping bilinear & slope/aspect kernel between `DemGrid` and `GeoRaster`.
- **Migration effort:** M — all inside `domains/geo/gis-core`.
- **Risk:** med — verify `tests/gis_core.rs` and `tests/facade_real.rs` on NODATA boundary and Norway/Svalbard cases.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** `N06` (`proj-gdal` 9.9.0-3.13.3, `keep-for-now`, P0, tracks Z1–Z4) in `broadsword:review/parity-roadmap/REPLACEMENT-PLAN.md`.

### D17: Competing error-handling styles across all 7 crates
- **Job:** Reporting typed, composable errors from public APIs across CAD, EDA, and GIS crates.
- **Implementations:**
  - A (Raw `String` errors): `domains/geo/gis-core/src/osm.rs:30`, `domains/geo/gis-core/src/raster.rs:37`, `domains/geo/gis-core/src/terrain.rs:38,97,113,218` return `Result<_, String>`.
  - B (Monolithic crate error + unbridged standalone module errors): `brep-kernel` (`CadError` + `PropsError`), `assemblies-drawings` (`AsmError` + `MobilityError`, `FitError`, `PreloadError`, `SpringError`, `GearError`, `ToleranceStackError`), `cam` (`CamError` + `ScallopError`, `ChipThinningError`, `ArcFitError`, `FeedError`, `TrochoidError`), `eda-pcb` (`EdaError` + `RingError`, `PlacementError`, `DrillPathError`, `AmpacityError`, `RefDesError`, `PartitionError`, `AwgError`, `ESeriesError`), `gis-core` (`GisError` + `SimplifyError`, `PolygonError`, `GreatCircleError`, `UtmZoneError`, `TileCacheError`, `PolylineError`, `RhumbError`, `GeohashError`). Across all 28 standalone module errors, **none** implement `From<ModuleError> for CrateError` (only `GdalNativeError`/`ProjNativeError -> GisError` and `CadError -> ParametricError` exist).
  - C (Incomplete error trait impls in `constraint-sketch`): `domains/cad/constraint-sketch/src/solve.rs:12` (`SolveError`), `src/dof.rs:56` (`DofError`), and `src/format.rs:17` (`FormatError`) do **not** implement `fmt::Display` or `std::error::Error`, whereas the other 4 errors in the same crate (`DiagnoseError`, `FilletError`, `TangentError`, `RegionError`) implement both.
- **How they differ:** Callers cannot use `?` uniformly even within a single crate: `gis-core` mixes `Result<_, String>`, `Result<_, GisError>`, and 8 module enums; `constraint-sketch` breaks `Box<dyn std::error::Error>` on its three core modules (`solve`, `dof`, `format`); `cam`/`eda-pcb`/`assemblies-drawings` force manual `.map_err` whenever combining their calculation modules with their main pipeline error enum.
- **Pros/cons:**
  - `Result<_, String>` / missing `Display + Error`: unmatchable, unergonomic with `?` and error chains.
  - Typed enums implementing `Display + std::error::Error` (with `From` conversions into crate-level errors where modules compose): idiomatic, zero-dependency, matches Rust and workspace standards.
- **Recommended winner and why:** Standardize on typed error enums implementing `fmt::Display + std::error::Error` everywhere: (1) add `Display + std::error::Error` to `SolveError`, `DofError`, and `FormatError`; (2) replace `Result<_, String>` in `gis-core/{osm,raster,terrain}.rs` with typed error enums (or `GisError`); (3) add `From` conversions into crate errors for module errors that compose with crate pipelines (e.g., `PropsError -> CadError`, `RingError -> EdaError`, `FeedError`/`ChipThinningError`/`ScallopError -> CamError`).
- **Migration effort:** M — straightforward mechanical additions in `constraint-sketch` (S) and `gis-core` (M, updating callers of `Result<_, String>`).
- **Risk:** low — additive for `Display`/`Error`/`From`; changing `Result<_, String>` in `gis-core` is a signature change for internal callers (`tests/gis_core.rs`, `tests/hillshade_parallel.rs`, `tests/tiled_raster_and_terrain.rs`, `examples/gis_check.rs`).
- **Crosses slice boundaries:** yes — `host/desktop-studio` and other domains also consume `gis-core` / CAD / EDA errors.
- **Replacement-plan overlap:** none.

### D18: Parallel execution patterns (`threads::scope`, `Pool::parallel_reduce`, `std::thread::scope`)
- **Job:** Parallelizing row-wise CPU grids and multi-case batches deterministically across worker threads.
- **Implementations:**
  - A: `domains/cad/cam/src/surfacing.rs:1010-1075,1327,1389` (`sample_grid_by_rows`) — calls `threads::scope` (which runs on `Pool::shared()`), manually splits rows into `effective_surfacing_workers(workers, ny)` chunks capped at `MAX_SURFACING_WORKERS = 16`, and runs chunk 0 on the calling thread.
  - B: `domains/geo/gis-core/src/terrain.rs:97-186` (`compute_hillshade_with_workers`) — calls `threads::Pool::shared().parallel_reduce(...)`, allocating a `Vec<Option<f64>>` per row and ignoring the caller's exact `workers` count whenever `workers > 1`.
  - C: `domains/eda/eda-pcb/tests/router_parallel.rs:400-416` (`route_batch`) — uses raw `std::thread::scope` + `AtomicUsize` work-stealing loop (`eda-pcb` does not depend on `core/threads`); similarly `domains/geo/gis-core/tests/proj_gdal_native.rs:588` uses `std::thread::scope` directly.
- **How they differ:** A honors an explicit worker count (capped at 16) via manual chunking over `threads::scope`; B accepts a `workers: usize` parameter that is actually a boolean switch (`<= 1` serial vs `> 1` full shared pool) and does per-row heap allocations; C bypasses `core/threads` completely, spawning fresh OS threads per batch without respecting `FORGE_THREADS` or `threads::for_frames()`.
- **Pros/cons:**
  - `core/threads` (`Pool::shared()`): respects `FORGE_THREADS`, `for_frames()`, and prevents thread oversubscription across domains; avoids OS thread spawn overhead.
  - Raw `std::thread::scope`: zero crate dep, but bypasses Forge's thread-pool governance.
- **Recommended winner and why:** Standardize all CPU-bound parallel loops on `core/threads` (`Pool::shared().change` / `each` / `scope`). Keep `std::thread::scope` only where testing thread-local FFI safety (like `proj_gdal_native.rs:588`, where distinct OS threads test `!Send` `ProjContext` creation). In `gis-core/src/terrain.rs`, either use `Pool::shared().change` on row slices (eliminating per-row `Vec` allocations) or align the `workers` parameter semantics with `cam/src/surfacing.rs`.
- **Migration effort:** S — small targeted cleanups in `gis-core/src/terrain.rs` and `eda-pcb` (if adding `threads` dep).
- **Risk:** low — both `cam/tests/surfacing_parallel.rs` and `gis-core/tests/hillshade_parallel.rs` enforce bit-identical output across worker counts.
- **Crosses slice boundaries:** yes — `core/threads/src/pool.rs`.
- **Replacement-plan overlap:** `R23` (`num_cpus`, replace-in-house, P2) and `R31` (`rayon`, replace-in-house, P2, RW2/H2) in `broadsword:review/parity-roadmap/REPLACEMENT-PLAN.md` — routing all parallelism through `core/threads` is essential so replacing `rayon` later only touches `core/threads`.

### D19: Deterministic PRNG implementations
- **Job:** Generating deterministic cross-platform pseudo-random sequences (`u64`, `[0, 1)` `f64`, bounded ranges) in algorithms and tests.
- **Implementations:**
  - A (cross-slice): `core/foundation/src/rng.rs:4-90` (`SplitMix64` and `Rng` / Xoshiro256++).
  - B (Production code in slice):
    - `domains/cad/brep-kernel/src/brep.rs:734-749` — inline SplitMix64 closure (even though `brep-kernel` already depends on `foundation`!).
    - `domains/eda/eda-pcb/src/placement_anneal.rs:348-383` — `pub struct XorShift64Star` seeded via inline SplitMix64, with Lemire multiply-high `next_usize`.
    - `domains/eda/eda-pcb/src/netlist_partition.rs:337-355` — private `struct Lcg(u64)` (Knuth MMIX constants).
  - C (Tests in crates that ALREADY depend on `foundation`):
    - `domains/cad/assemblies-drawings/tests/limit_fit.rs:14-36` (`struct SplitMix64`)
    - `domains/geo/gis-core/tests/geohash.rs:9-30` (`struct XorShift64`)
    - `domains/geo/gis-core/tests/rhumb_line.rs:34-52` (`struct Rng(u64)` SplitMix64)
    - `domains/geo/gis-core/tests/polyline_codec.rs:328-337` (inline SplitMix64)
    - `domains/geo/gis-core/tests/gis_core.rs:153` (inline Knuth LCG)
    - `domains/cad/brep-kernel/tests/tessellated_props.rs:253` (inline Knuth LCG)
  - D (Tests in crates without `foundation` dep):
    - `domains/cad/constraint-sketch/tests/robust.rs:20-35` (`struct SplitMix64`), `tests/circle_tangents.rs:25-39` (`struct Lcg`), `tests/fillet.rs:602-616` (`struct Lcg`), `tests/residuals.rs:92` (inline 32-bit LCG), `domains/cad/cam/tests/arc_fit.rs:137` (inline Knuth LCG), `domains/eda/eda-pcb/tests/netlist_partition.rs:51` (inline mix).
- **How they differ:** Four different PRNG algorithms (32-bit LCG, 64-bit Knuth LCG, XorShift64/XorShift64*, SplitMix64) and inconsistent range-mapping (biased `%` in `foundation::rng::Rng::gen_range_usize` and `brep.rs:742` vs unbiased Lemire multiply-high in `placement_anneal.rs:380`).
- **Pros/cons:**
  - `foundation::rng`: already exists, zero external crates, provides both `SplitMix64` and `Xoshiro256++`; just needs unbiased `gen_range_usize`.
  - 15 local copies: pointless boilerplate and inconsistent statistical quality (low bits of LCGs have short periods).
- **Recommended winner and why:** Standardize on `foundation::rng::{SplitMix64, Rng}` (upgrading `gen_range_usize` to unbiased Lemire reduction as in `placement_anneal.rs:380`). Replace the 7 copies in crates that already depend on `foundation` immediately, and migrate `eda-pcb`/`cam` once they depend on `foundation` (per D01/D02). Keep `constraint-sketch`'s test helper internal only if its zero-dep contract stays.
- **Migration effort:** S — mechanical swap in `brep-kernel`, `assemblies-drawings`, `gis-core`, `cam`, and `eda-pcb`.
- **Risk:** low — seeded deterministic tests (`robust.rs`, `placement_anneal.rs`) may need golden-seed sanity checks only if assertions pin exact RNG stream outputs (e.g., `robust.rs:115` explicitly tests `SplitMix64(0)` output, which matches `foundation::rng::SplitMix64::new(0)`!).
- **Crosses slice boundaries:** yes — `core/foundation/src/rng.rs`.
- **Replacement-plan overlap:** none.

### D20: Native C++ bridge build scripts (`build_bridge.py`)
- **Job:** Discovering Forge's `forge.toml`/`broadsword.toml`, parsing flat TOML, validating relative paths, resolving Linux/Windows native SDK roots via `FORGE_*_DIR`/`FORGE_NATIVE_ROOT`, and compiling C++ C-ABI bridge shared libraries into `bridges/<name>`.
- **Implementations:**
  - A (in slice): `domains/cad/brep-kernel/native/build_bridge.py:42-155` (`_strip_comment`, `_parse_flat_toml`, `_validate_relative`, `find_config`, `resolve_under_root`, `linux_occt_dir`, `discover_occt_root`).
  - B (cross-slice): `core/scene/native/build_bridge.py:100-180` — copy-pasted `_strip_comment`, `_parse_flat_toml`, `_validate_relative`, `find_config`, plus `_validate_absolute_prefix` for `BROADSWORD_SDK_PREFIX`.
  - C (cross-slice): `platform/color/native/build_bridge.py:17-95` — copy-pasted `strip_comment`, `parse_flat_toml`, `find_config`, `resolve_under_root`, `linux_ocio_dir`.
- **How they differ:** The three scripts have already drifted on identical config-resolution rules:
  - `core/scene` supports `BROADSWORD_SDK_PREFIX` read-only fallback; `brep-kernel` and `platform/color` do not.
  - `brep-kernel` and `core/scene` skip `[crate]` TOML files in `find_config`; `platform/color/native/build_bridge.py:42` does not.
  - `platform/color` raises on lines without `=` in `parse_flat_toml`; `brep-kernel` and `core/scene` silently ignore them.
  - `brep-kernel` also contains a leftover `discover_occt_root` (line 133, Windows `broadsword.toml` path) alongside `linux_occt_dir` (line 103, `forge.toml` + `FORGE_NATIVE_ROOT` path).
- **Pros/cons:**
  - Three standalone scripts: no `sys.path` import setup; guaranteed config-precedence drift whenever SDK layout rules change.
  - Shared tiny Python helper module (e.g., `scripts/native_bridge_common.py` imported via relative `Path(__file__)`): single source of truth matching `core/foundation/src/native.rs`.
- **Recommended winner and why:** Extract the common TOML/config/path/SDK-precedence functions into one shared Python module (adopting `core/scene`'s `[crate]`-skipping and `BROADSWORD_SDK_PREFIX` support, plus `platform/color`'s strict syntax checking), and have all three `build_bridge.py` scripts import it.
- **Migration effort:** S — extract ~120 lines of shared Python and update 3 scripts.
- **Risk:** low — verify `--check-only` / dry-run on Linux and Windows.
- **Crosses slice boundaries:** yes — `core/scene/native/build_bridge.py` and `platform/color/native/build_bridge.py`.
- **Replacement-plan overlap:** `RW0` ("SDKs · I3 -> V1/C1/Z2") and `N04`/`N05`/`N08` in `broadsword:review/parity-roadmap/REPLACEMENT-PLAN.md`.

### D21: Test `TempDir` RAII wrappers & `provenance.txt`/`expected.tsv` oracle parsers
- **Job:** (1) Creating unique auto-cleaned temporary directories in tests; (2) parsing and FNV-1a-verifying `provenance.txt` and `expected.tsv` fixture inventories.
- **Implementations:**
  - `TempDir` RAII structs (7 copies in slice + ad-hoc `std::env::temp_dir().join(...)`):
    - `domains/geo/gis-core/tests/contours_and_vector_export.rs:18` (`AtomicU64` + pid)
    - `domains/geo/gis-core/tests/facade_real.rs:11` (`AtomicU64` + pid)
    - `domains/geo/gis-core/tests/proj_gdal_native.rs:19` (`AtomicU64` + pid)
    - `domains/geo/gis-core/tests/scaled_elevation.rs:12` (`AtomicU64` + pid)
    - `domains/geo/gis-core/tests/tiled_raster_and_terrain.rs:15` (`AtomicU64` + pid)
    - `domains/geo/gis-core/src/proj_native.rs:1012` (`SystemTime::now()` nanos + pid — no atomic counter!)
    - `domains/cad/brep-kernel/tests/occt_native.rs:484` (`struct TempTestDir`, `SystemTime::now()` nanos + pid — no atomic counter!)
    - Ad-hoc manual cleanup in `domains/cad/brep-kernel/tests/provenance.rs:229`, `domains/eda/eda-pcb/tests/gerber_verifier.rs:689`, `domains/cad/cam/tests/toolpath_and_backplot.rs:351`.
  - Fixture `provenance.txt` + `expected.tsv` + FNV-1a inventory verification (2 copies in slice + 1 cross-slice):
    - `domains/cad/brep-kernel/src/fixtures.rs:157-390` (`parse_provenance_txt`, `parse_expected_tsv`, `verify_fixture_inventory`, `fnv1a_64`).
    - `domains/cad/parametric-cad/tests/support/oracle.rs:113-330` (`parse_provenance`, `parse_expected`, `load_and_verify_oracle_inventory` — re-implements the exact same `case.<id>.<field> = "..."` parser and FNV-1a file-size/hash loop, even though it already imports `brep_kernel::fixtures::fnv1a_64`!).
    - Cross-slice: `domains/physics/rigid-body/tests/support/mod.rs:332` (`parse_provenance_table`).
- **How they differ:** Five `gis-core` test files copy-paste the exact same `TempDir` with `AtomicU64`, while `proj_native.rs` and `brep-kernel/tests/occt_native.rs` use `SystemTime::now()` nanos (which can collide across parallel tests on coarse Windows timers). Meanwhile `parametric-cad/tests/support/oracle.rs` duplicates `brep-kernel/src/fixtures.rs`'s `provenance.txt` key-value parser and byte-count/FNV-1a verifier with `Result<_, String>` instead of reusing a generic `case.<id>.<field>` provenance parser.
- **Pros/cons:**
  - Copy-pasted `TempDir` and oracle parsers: trivial per file, but leaves subtle bugs (timer collision on Windows, forgotten cleanup on panic in ad-hoc tests) and duplicated parsing logic.
  - Shared `TempDir` helper (e.g., in `gis-core/tests/common/mod.rs` or `foundation` test utility) and generic `parse_provenance_kv` in `brep-kernel/src/fixtures.rs`: one collision-free RAII `TempDir` and one provenance parser.
- **Recommended winner and why:** Unify the 5+ `gis-core` `TempDir` definitions into `domains/geo/gis-core/tests/common/mod.rs` (or a small `foundation` test/scratch `TempDir` using `pid + AtomicU64` + `create_dir` collision retry), upgrade `proj_native.rs` and `occt_native.rs` off bare `SystemTime`, and factor out the generic `case.<id>.<field>` provenance-file parser in `brep-kernel::fixtures` so `parametric-cad/tests/support/oracle.rs` reuses it.
- **Migration effort:** S — test-only refactor plus one helper extraction in `brep-kernel/src/fixtures.rs`.
- **Risk:** low.
- **Crosses slice boundaries:** yes — `domains/physics/rigid-body/tests/support/mod.rs` (and other crates' integration tests also define local `TempDir` helpers).
- **Replacement-plan overlap:** none.

## Comments
Counts: C1 hack-normalizing: 0; C2 ignored/skipped tests without issue link: 0; C3 stale/misleading: 12.
Approximate number of TODO/FIXME/HACK/XXX markers in the slice: 0 (0 with an issue link). Number of `#[ignore]` tests in the slice: 0.

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C3 | `domains/cad/brep-kernel/broadsword.toml:2` | `# Strict LF-only narrow TOML: all 27 keys are required; no silent defaults.` | Stale count: the file actually defines 32 required keys, not 27. | rewrite (update to 32 or omit hardcoded count) |
| 2 | C3 | `domains/cad/constraint-sketch/src/lib.rs:1` | `//! Standard-library-only constraint-sketch skeleton.` | Stale: crate is no longer a skeleton; it contains a full Gauss-Newton solver, DOF analyzer, diagnostics, fillet, circle tangents, and region properties. | rewrite |
| 3 | C3 | `domains/cad/constraint-sketch/README.md:3-4` | `A Rust 2021, standard-library-only constraint-sketch library in forge's groups/cad/constraint-sketch workspace member.` | Stale edition and path: `Cargo.toml` inherits workspace edition 2024 (`edition.workspace = true`), and the path is `domains/cad/constraint-sketch`. | rewrite |
| 4 | C3 | `domains/cad/constraint-sketch/README.md:18-20` | `This skeleton provides only geom::Point and documented module stubs for constraints, solving, degrees-of-freedom analysis, and the file format. The remaining data types, algorithms, file contract, and UI are future work.` | Severely stale: all data types, solver/DOF/diagnostics algorithms, and the file format are already implemented; could mislead an agent into thinking modules are stubs. | rewrite |
| 5 | C3 | `domains/cad/constraint-sketch/tests/structure.rs:3` | `// This is a conservative checker for the skeleton's manifest subset, not a` | Stale: refers to the finished crate as "the skeleton". | rewrite |
| 6 | C3 | `domains/cad/assemblies-drawings/docs/CONTRACT.md:1,4-5` | `# Node 3.12 Assemblies & Drawings Contract (groups/cad/assemblies-drawings)` / `strict Rust std only; ... empty [dependencies]` / `groups/* -> groups/* forbidden` | Stale path and dependency rules: crate now lives in `domains/cad/assemblies-drawings` and depends on `brep-kernel`, `parametric-cad`, and `foundation`; misleads agents into copy-pasting utilities instead of reusing dependencies (contributing to D01/D02/D09). | rewrite |
| 7 | C3 | `domains/cad/cam/docs/CONTRACT.md:1,4` | `# Node 3.13 2.5D CAM & G-Code Backplot Contract (groups/cad/cam)` / `strict Rust std only; ... empty [dependencies]` | Stale path and dependency rules: crate now lives in `domains/cad/cam` and depends on `brep-kernel` and `threads`; misleads agents into copy-pasting config/math helpers instead of reusing workspace crates (contributing to D01/D02/D03). | rewrite |
| 8 | C3 | `domains/geo/gis-core/docs/CONTRACT.md:1,3` | `# Node 3.24 — GIS Core (groups/geo/gis-core)` / `std-only geospatial core` | Stale path and dependency description: crate now lives in `domains/geo/gis-core`, depends on `foundation` and `threads`, and dynamically links native PROJ 9 and GDAL 3.13. | rewrite |
| 9 | C3 | `domains/geo/gis-core/src/lib.rs:1` | `//! Broadsword GIS core (groups/geo/gis-core, Node 3.24).` | Stale crate path `groups/geo/gis-core` (moved to `domains/geo/gis-core`). | rewrite |
| 10 | C3 | `domains/geo/gis-core/Cargo.toml:7` | `description = "Projections (WGS84, WebMercator, UTM), Vincenty geodesics, ASCII DEM sampling, OSM parsing, slippy tiles, and 2D quadtree (Node 3.24)."` | Stale/incomplete description: predates the GDAL/PROJ native facade, tiled rasters, terrain analysis, geohash, polyline codec, planar polygons, great-circle/rhumb-line navigation, simplification, and LRU tile cache. | rewrite |
| 11 | C3 | `domains/cad/assemblies-drawings/tests/acceptance_e2e.rs:1105` | `// Unused BTreeMap sanity check for config strict TOML rejection` | Misleading/stale comment: sits above the CRLF strict-TOML rejection test (followed by a dead `let _empty_poses: BTreeMap<PartId, Se3> = BTreeMap::new();` on line 1113). | rewrite (and remove dead `_empty_poses` binding) |
| 12 | C3 | `domains/eda/eda-pcb/tests/challenger_regression.rs:633-638` | `// Pre-route net A along y=7.65 ... = -0.047? Wait: / Put pre-routed net A at y=7.10 ... Actually ... Put net A at y=7.35!` | Stale author scratchpad notes left in test comments; lines 633–636 contradict the actual geometry placed at `y = 7.35`. | rewrite (keep only the final `y = 7.35` geometry rationale) |

### Examples of suspicious-looking comments that should be KEPT
1. `domains/eda/eda-pcb/src/copper_zone.rs:586-588` — `// Note: clipping assumes PcbBoard's current rectangular [0, width_mm] x [0, height_mm] board outline model. If non-rectangular board outlines are added later, replace this axis-aligned inset with polygon-inset clipping against the board outline.`
   - **Why keep:** Looks at first glance like a "for now" shortcut, but actually documents a real coupling to `PcbBoard`'s current rectangular data model and specifies the exact replacement algorithm required if board outlines generalize.
2. `domains/cad/brep-kernel/tests/occt_native.rs:483,524,577` — `#[cfg(target_os = "linux")]` with `// The relocation test requires this pass signal because --exact can succeed with zero tests.`
   - **Why keep:** Looks like a platform-gated test without an issue link, but it specifically inspects Linux `/proc/self/maps` and `libocct_c_bridge.so` / `libTK*.so.8.0` ELF shared-library mappings, which are Linux-only by nature; the comment explains a subtle harness invariant.
3. `domains/geo/gis-core/src/planar_polygon.rs:487-488` — `// Overflow-safe fallback: scale by 0.25 so every difference and segment length stays finite...`
   - **Why keep:** Contains the word "fallback", which can look like a hacky workaround, but actually explains an exact power-of-two IEEE 754 rescaling branch that preserves full precision for coordinates near `±f64::MAX`.

## Notes
- **Clean hygiene on C1/C2:** Across all 221 Rust/Cargo files and native scripts in `s04-cad-eda-geo`, there are zero `TODO`/`FIXME`/`HACK`/`XXX` comments and zero `#[ignore]` tests. The primary comment debt is C3 stale documentation left over from the `groups/` -> `domains/` move and from crates outgrowing their initial zero-dependency prototypes.
- **Root cause of many slice duplications:** Several crates (`assemblies-drawings`, `cam`, `eda-pcb`, `gis-core`, `constraint-sketch`) originally started as strict `std`-only crates with empty `[dependencies]` (still stated in their stale `CONTRACT.md` / `README.md` files). Even after `assemblies-drawings`, `cam`, `brep-kernel`, and `gis-core` added workspace dependencies on `foundation`, `brep-kernel`, and `threads`, their earlier standalone `config.rs`, `math.rs`, PRNG, QR, and 2D-geometry code was never consolidated.
- **Areas for other slices to check:**
  - **Physics slice (`domains/physics/{fluids,rigid-body}`):** Both crates contain additional copies of the same `config.rs`/`settings.rs` flat-TOML parser, `parse_orchestration_root_toml`, `check_no_reparse_point`, `discover_broadsword_root`, and `provenance.txt` parser found in D01, D02, and D21.
  - **Core/Platform slices (`core/scene`, `platform/color`):** Their `native/build_bridge.py` scripts duplicate and diverge from `domains/cad/brep-kernel/native/build_bridge.py` (D20).
  - **Core slice (`core/foundation`, `core/numerics`, `core/mesh-kernel`):** `core/foundation` itself has two flat-TOML parsers (`flat_toml.rs` and `native.rs::parse_flat_toml`), `core/mesh-kernel` has its own `vec3.rs` and `undo.rs`, and `core/foundation::rng::Rng::gen_range_usize` uses biased `%` modulo reduction unlike `eda-pcb::placement_anneal::XorShift64Star::next_usize`.
