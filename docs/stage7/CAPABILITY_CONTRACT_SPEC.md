# Broadsword Capability Contract Specification (`v1`)

**Spec ID:** `broadsword-capability-contract-v1`  
**Schema Version:** `v1` (`CAPABILITY_SCHEMA_VERSION`)  
**Machine-Readable Companion:** `docs/stage7/CAPABILITY_CONTRACT_SPEC.json`  
**Core Schema & Trait Crate:** `projects/forge/core/agent-api` (Layer 0)  
**Layer-3 Provider Registry & Pipeline:** `projects/forge/host/desktop-studio/src/{capability_pipeline.rs,providers/*}` (Layer 3)

---

## 1. Architecture: `CapabilityProvider` Trait & `ProviderRegistry`

Stage 7 Milestone M5a replaces the monolithic `match (capability_id, backend_id)` dispatcher in `projects/forge/host/desktop-studio/src/capability_pipeline.rs` (previously `3,577` lines) with a trait-based, `BTreeMap`-ordered registry mirroring the `TOOLS` table discipline in `crates/broadsword/src/tools.rs`.

### 1.1 Layer-0 Contract & Trait (`core/agent-api/src/capabilities.rs`)

```rust
pub trait CapabilityProvider: Send + Sync {
    fn capability_id(&self) -> &'static str;
    fn backend_id(&self) -> &'static str;
    fn contract(&self) -> &CapabilityContract;
    fn execute(&self, params: &ValidatedParams) -> Result<CapabilityOutcome, AgentError>;

    fn execute_in_session(
        &self,
        _session: &mut AgentSession,
        _dry_run: bool,
        params: &ValidatedParams,
    ) -> Result<CapabilityOutcome, AgentError> {
        self.execute(params)
    }
}
```

- **`CapabilityContract`**: Declares `capability_id`, `backend_id`, `CapabilityDomain`, `BackendDescriptor`, supported `actions`, typed `Vec<ContractParameter>`, `OutputShapeSpec` (metrics + details + `produces_output_uri`), `error_codes`, `CapabilityBudget`, `PermissionBoundary`, and `security_policies`.
- **`ValidatedParams`**: Immutable typed parameter bundle produced exclusively by `CapabilityContract::validate(&raw_json_map)`. Providers never parse raw `JsonValue` maps directly or apply silent `.ok().unwrap_or(default)` fallbacks.
- **`ProviderRegistry`**: Stores `BTreeMap<String, BTreeMap<String, Box<dyn CapabilityProvider>>>`, guaranteeing deterministic iteration order, duplicate-registration rejection, and strict contract-identity verification.

### 1.2 Layer-3 Modular Providers (`host/desktop-studio/src/providers/`)

| Module | Capability ID(s) | Registered Providers |
|---|---|---|
| `providers/numerics.rs` | `numerics.compute` | `faer`, `rustfft`, `nedo_fairing` |
| `providers/asset_db.rs` | `asset_db.query` | `bsdb_v1`, `rkyv_lz4` |
| `providers/geometry.rs` | `geometry.mesh_ops` | `meshopt`, `parry3d`, `robust` |
| `providers/rendering.rs` | `rendering.invoke_headless` | `bvh_reference`, `embree4`, `studio_bvh` |
| `providers/code_intel.rs` | `code_intel.analyze` | `tree_sitter_cst`, `tree_sitter_index` |
| `providers/nodegraph.rs` | `nodegraph.execute_wasm` | `wasmi_sandbox` |
| `providers/physics.rs` | `physics.rigid_body`, `physics.soft_body` | `builtin_pgs`, `rapier3d`, `pure_xpbd`, `nedo_soft_body` |
| `providers/simulation.rs` | `simulation.fem` | `fem_direct_factor`, `fem_nonlinear_nedo` |
| `providers/studio_workflows.rs` | Studio UI & multi-stage helpers | CAD/CAM (`brep-kernel` + `cam`), EDA (`eda-pcb`), GIS (`gis-core`), Audio (`audio-dsp`) |

Layer-0 operations (`scenes.configure`, `materials.configure`, `lighting.configure`, `asset_db.query` query mode) execute in `core/agent-api/src/headless.rs`, while dedicated typed compute operations (`InvokeRender`, `InvokeEnhancement`, `RunControlledComparison`) execute in `CapabilityPipeline` (`host/desktop-studio`). All `19` registered capabilities (`30` backend descriptors across `14` domains) and all `24` Layer-3 `CapabilityProvider` contracts are exported deterministically to `CAPABILITY_CONTRACT_SPEC.json`.

---

## 2. Deterministic Provider Selection Policy

`ProviderRegistry::select(capability_id, requested_backend)` and `CapabilityRegistry::default_backend(capability_id)` enforce identical deterministic selection rules:

1. **Unknown Capability**: Returns `Err(AgentError::UnsupportedCapability(...))`.
2. **Explicit `requested_backend = Some(backend_id)`**:
   - Exact key lookup in `BTreeMap<backend_id, CapabilityProvider>`.
   - If absent, fails closed with `Err(AgentError::UnsupportedCapability(...))` — **never** falls back to another backend.
3. **Default Selection (`requested_backend = None`)**:
   - Selects the provider with the **highest `BackendMaturity`**:
     `ProductionQualified` > `Integrated` > `Evaluated`.
   - Ties in `BackendMaturity` are broken **lexicographically by `backend_id`** (`BTreeMap` key order).

### 2.1 Honest `BackendMaturity` Inventory

- **`ProductionQualified` count:** **`0`** across all `30` backend descriptors (no backend may claim `ProductionQualified` prior to Stage 7 qualification).
- **`Integrated` (`25` descriptors):** Core, platform, and classical/first-party engines wired into `AgentSession` / `CapabilityPipeline` (`live_document`, `live_document_pbr`, `live_document_lighting`, `bvh_reference`, `embree4`, `studio_bvh`, `joint_atrous`, `edge_directed`, `lanczos3`, `mitchell_netravali`, `mediaio_visual_eval`, `bsdb_v1`, `rkyv_lz4`, `faer`, `rustfft`, `meshopt`, `parry3d`, `robust`, `builtin_pgs`, `rapier3d`, `pure_xpbd`, `fem_direct_factor`, `tree_sitter_cst`, `tree_sitter_index`, `wasmi_sandbox`).
- **`Evaluated` (`5` descriptors):** Narrow-domain opt-in NeDO pilots (`nedo_fairing`, `nedo_soft_body`, `fem_nonlinear_nedo` per Stage 7 Wave 7C `NEDO_CORRECTED_ASSESSMENT.md`) plus gated optional/experimental slots (`oidn_dynlib`, `neural_gated`). Because `Integrated > Evaluated`, default selection (`backend_id = None`) deterministically selects `faer`, `pure_xpbd`, and `fem_direct_factor` over opt-in NeDO pilots unless explicitly requested.

| Capability ID | Default (`backend_id = None`) | Reason |
|---|---|---|
| `asset_db.query` | `bsdb_v1` | Both `Integrated`; `"bsdb_v1" < "rkyv_lz4"` |
| `code_intel.analyze` | `tree_sitter_cst` | Both `Integrated`; `"tree_sitter_cst" < "tree_sitter_index"` |
| `denoising.denoise_aovs` | `joint_atrous` | `Integrated` > `Evaluated` (`oidn_dynlib`) |
| `enhancement.upscale_or_enhance` | `edge_directed` | `Integrated` > `Evaluated` (`neural_gated`); `"edge_directed" < "lanczos3" < "mitchell_netravali"` |
| `geometry.mesh_ops` | `meshopt` | All `Integrated`; `"meshopt" < "parry3d" < "robust"` |
| `lighting.configure` | `live_document_lighting` | Single `Integrated` backend |
| `materials.configure` | `live_document_pbr` | Single `Integrated` backend |
| `nodegraph.execute_wasm` | `wasmi_sandbox` | Single `Integrated` backend |
| `numerics.compute` | `faer` | `Integrated` (`faer`, `rustfft`) > `Evaluated` (`nedo_fairing`); `"faer" < "rustfft"` |
| `physics.rigid_body` | `builtin_pgs` | Both `Integrated`; `"builtin_pgs" < "rapier3d"` |
| `physics.soft_body` | `pure_xpbd` | `Integrated` (`pure_xpbd`) > `Evaluated` (`nedo_soft_body`) |
| `rendering.invoke_headless` | `bvh_reference` | All `Integrated`; `"bvh_reference" < "embree4" < "studio_bvh"` |
| `scenes.configure` | `live_document` | Single `Integrated` backend |
| `simulation.fem` | `fem_direct_factor` | `Integrated` (`fem_direct_factor`) > `Evaluated` (`fem_nonlinear_nedo`) |
| `visual_eval.compare` | `mediaio_visual_eval` | Single `Integrated` backend |

---

## 3. Input Validation, Bounds Policies & WASM Security Ceilings

Every `CapabilityContract::validate` invocation enforces the Wave 7A security contracts in one canonical code path:

1. **Unknown Parameter Rejection:** Any key in `params` not declared in `contract.parameters` fails immediately with `Err(AgentError::ValidationFailed("unknown parameter '<key>'"))`.
2. **Strict Type Validation:** Parameter values are parsed strictly against their declared `param_type` (`integer`, `number`, `boolean`, `string`, `hex_bytes`, `string[]`). Wrong-type values (e.g., string for integer, float for integer, boolean for number) return `Err(AgentError::ValidationFailed(...))` naming the parameter key. Silent `.ok().unwrap_or(default)` coercion is prohibited.
3. **Finite-Float Enforcement:** Every `number` (`f64`), `vec3`, `vec4`, and `ControlledComparisonSpec.pass_thresholds` entry rejects `NaN`, `+Inf`, and `-Inf` (`!v.is_finite()`) with `AgentError::ValidationFailed` naming the key/field.
4. **Explicit `BoundsPolicy`:**
   - `strict_reject`: Out-of-range values return `Err(AgentError::ValidationFailed(...))` naming the key (used for security ceilings and seeds).
   - `clamp_finite`: Finite, correctly typed values are clamped to `[clamp_min, clamp_max]` after passing any `exclusive_min` check (e.g., `dt_s <= 0.0` is strictly rejected; finite `dt_s > 0.0` is clamped to `[1e-5, 0.1]`).
   - `unbounded`: Type and finiteness checked without range clamping.
5. **`nodegraph.execute_wasm` (`wasmi_sandbox`) Security Ceilings:**
   - `MAX_WASM_PAYLOAD_BYTES = 262_144` (`256 KiB` decoded `wasm_hex`; checked before and after hex decoding).
   - `MAX_WASM_FUEL_CEILING = 1_000_000` (`max_fuel` strictly validated in `1..=1_000_000`; `0` or `> 1_000_000` rejected with `ValidationFailed`).
   - `MAX_WASM_MEMORY_BYTES = 16_777_216` (`16 MiB`; `max_memory_bytes` strictly validated in `1..=16_777_216`, enforced inside `wasmi::StoreLimits`).

---

## 4. Structured `AgentError` Codes

All errors serialize deterministically to `AgentErrorPayload { code, message, retryable }`:

| `AgentError` Variant | Wire `code` | `retryable` | Semantics |
|---|---|---|---|
| `BudgetExceeded(String)` | `budget_exceeded` | `false` | Exceeds session command/entity limit or capability resolution/SPP/scale budget. |
| `PolicyDenied(String)` | `policy_denied` | `false` | Capability or `FidelityMode::GenerativeEnhancement` denied by `CapabilityPolicy` / `PolicyBudget`. |
| `UnknownEntity(String)` | `unknown_entity` | `false` | Referenced `entity_id` or AssetDb URI does not exist. |
| `ValidationFailed(String)` | `validation_failed` | `false` | Unknown parameter key, wrong type, non-finite float, strict bound violation, or domain execution failure. |
| `UnsupportedSchemaVersion(String)` | `unsupported_schema_version` | `false` | `schema_version` != `"v1"`. |
| `UnsupportedCapability(String)` | `unsupported_capability` | `false` | Unknown `capability_id`, unknown `backend_id`, or Layer-3 provider invoked in Layer-0-only session. |
| `SerializationError(String)` | `serialization_error` | `false` | Malformed RFC-8259 JSON or wire-schema field decode error. |

---

## 5. Registered Capabilities & Provider Contracts (`19` Capabilities, `24` Layer-3 Providers)

### 5.1 Layer-3 `ProviderRegistry` Capabilities (`InvokeBackend`)

1. **`asset_db.query`** (`domain: asset_db_queries`, aggregate `scope: scene_mutate`, `max_memory_mb: 128`, `max_timeout_ms: 5000`)
   - Typed `query_asset_db` and `bsdb_v1.count_assets` are read-only. The aggregate includes `rkyv_lz4.snapshot_roundtrip`, which builds a sample dependency graph and writes the snapshot to the session asset database unless `dry_run` is true.
   - `bsdb_v1` (`Integrated`): no parameters (`[]`); outputs `asset_count` (`f64`), `store` (`string`).
   - `rkyv_lz4` (`Integrated`): `nodes` (`integer`, default `16`, clamp `3..=1024`), `output_uri` (`string`, default `"assetdb://snapshots/graph.bsdc"`); outputs `node_count`, `edge_count`, `archived_nodes`, `compressed_bytes`, `uncompressed_bytes`, `snapshot_node_match`, `sha256`, `codec`, `output_uri`.
2. **`code_intel.analyze`** (`domain: code_intelligence`, `scope: read_only`, `max_memory_mb: 256`, `max_timeout_ms: 10000`)
   - `tree_sitter_cst` (`Integrated`): `language` (`string` enum `rust|rs|python|py|json`, default `"rust"`), `source` (`string`), `apply_incremental_edit` (`boolean`, default `false`); outputs `fold_count`, `error_count`, `has_errors`, `language`, `root_kind`.
   - `tree_sitter_index` (`Integrated`): `source` (`string`); outputs `definition_count`, `reference_count`, `call_edge_sources`, `dead_fn_count`, `indexer`.
3. **`geometry.mesh_ops`** (`domain: geometry`, `scope: compute`, `max_memory_mb: 512`, `max_timeout_ms: 30000`)
   - `meshopt` (`Integrated`): `[]`; outputs `source_tris`, `acmr_before`, `acmr_after`, `simplified_tris`, `simplify_rel_err`, `meshlet_count`, `engine`.
   - `parry3d` (`Integrated`): `[]`; outputs `triangle_count`, `proj_distance`, `ray_hit`, `ray_toi`, `contact_found`, `engine`.
   - `robust` (`Integrated`): `[]`; outputs `orient2d`, `orient3d`, `incircle`, `insphere`, `point_in_tet`, `engine`.
4. **`nodegraph.execute_wasm`** (`domain: nodegraph`, `scope: compute`, `max_memory_mb: 128`, `max_timeout_ms: 5000`)
   - `wasmi_sandbox` (`Integrated`): `a` (`number`, finite, default `3.5`), `b` (`number`, finite, default `1.25`), `export_name` (`string`, default `"eval"`), `max_fuel` (`integer`, strict `1..=1_000_000`, default `100_000`), `max_memory_bytes` (`integer`, strict `1..=16_777_216`, default `16_777_216`), `wasm_hex` (`hex_bytes`, max `262_144` decoded bytes); outputs `result_f64`, `fuel_limit`, `sandbox`, `export`.
5. **`numerics.compute`** (`domain: numerics`, `scope: compute`, `max_memory_mb: 512`, `max_timeout_ms: 30000`)
   - `faer` (`Integrated`): `size` (`integer`, default `6`, clamp `2..=64`); outputs `dim`, `sparse_residual_l2`, `dense_sparse_max_diff`, `solvers`.
   - `rustfft` (`Integrated`): `size` (`integer`, default `96`, clamp `2..=16384`); outputs `fft_len`, `roundtrip_max_err`, `peak_bin`, `plan`.
   - `nedo_fairing` (`Evaluated`): `size` (`integer`, default `8`, clamp `4..=24`), `iters` (`integer`, default `60`, clamp `5..=300`), `stiff_ratio` (`number`, finite, default `10.0`, clamp `1.0..=1000.0`); outputs `initial_energy`, `nedo_energy`, `cg_energy`, `gd_energy`, `nedo_grad_rms`, `cg_grad_rms`, `pilot`.
6. **`physics.rigid_body`** (`domain: physics`, `scope: compute`, `max_memory_mb: 1024`, `max_timeout_ms: 60000`)
   - `builtin_pgs` (`Integrated`) & `rapier3d` (`Integrated`): `steps` (`integer`, default `20`, clamp `1..=5000`), `dt_s` (`number`, finite `> 0.0` strict, default `1/60`, clamp `1e-5..=0.1`), `drop_height_m` (`number`, finite, default `1.5`); outputs `steps`, `initial_y_m`, `final_y_m`, `final_vy_m_s`, `mass_kg`, `solver`.
7. **`physics.soft_body`** (`domain: physics`, `scope: compute`, `max_memory_mb: 1024`, `max_timeout_ms: 60000`)
   - `pure_xpbd` (`Integrated`): `[]`; outputs `default_steps`, `default_substeps`, `pure_xpbd_ablation_disabled`, `profile`.
   - `nedo_soft_body` (`Evaluated`): `nx` (`integer`, default `6`, clamp `2..=24`), `ny` (`integer`, default `6`, clamp `2..=24`); outputs `substeps_run`, `initial_energy`, `final_energy`, `initial_grad_rms`, `final_grad_rms`, `tier_label`.
8. **`rendering.invoke_headless`** (`domain: rendering`, `scope: compute`, `max_resolution: [8192, 8192]`, `max_samples_per_pixel: 4096`, `max_memory_mb: 2048`, `max_timeout_ms: 120000`)
   - Typed `invoke_render` accepts distinct AOV names `albedo`, `normal`, `beauty` and `radiance`. The last two select the same radiance plane. Unsupported or duplicate names fail before publication.
   - `bvh_reference` (`Integrated`), `embree4` (`Integrated`), `studio_bvh` (`Integrated`): `width` (`integer`, default `24`, clamp `4..=512`), `height` (`integer`, default `24`, clamp `4..=512`), `samples_per_pixel` (`integer`, default `2`, clamp `1..=64`), `seed` (`integer`, strict `0..=4294967295`, default `42`), `output_uri` (`string`, default `"renders/stage6_cpu_rt.hdr"`); outputs `width`, `height`, (`total_rays`, `build_ms`, `wall_ms`, `triangle_count` for `embree4`/`studio_bvh`), `active_backend`, `sha256`, `output_uri`.
9. **`simulation.fem`** (`domain: simulation`, `scope: compute`, `max_memory_mb: 1024`, `max_timeout_ms: 60000`)
   - `fem_direct_factor` (`Integrated`): `[]`; outputs `dof_count`, `tet_max_disp_m`, `multi_loadcase_ratio`, `factorizer`.
   - `fem_nonlinear_nedo` (`Evaluated`): `model` (`string` enum `stable_neohookean|st_venant_kirchhoff`, default `"stable_neohookean"`); outputs `min_tet_jacobian`, `max_disp_m`, `initial_energy`, `final_energy`, `initial_grad_rms`, `final_grad_rms`, `iterations`, `model`, `solver`.

### 5.1b Studio UI Pipeline Providers (GAP-08)

These four providers take exactly the Studio inspector field names from `host/desktop-studio/src/studio_shell/schema.rs`, reject out-of-range values (`strict_reject`), run the same workflow as the Studio panel, publish one output whose `sha256` detail matches the stored payload, and use a scratch document when `dry_run` is true. Each descriptor uses `max_memory_mb: 1024`, `max_timeout_ms: 120000` and denies `host_fs_access` and `network_access`.

- **`cad.brep_solid_and_export`** (`domain: geometry`, `scope: scene_mutate`) — `brep_kernel` (`integrated`), action `build_and_export_step`: `solid_kind` (`string` enum `filleted_bracket|flanged_plate|chamfered_block`, required), `length_mm` (`number`, strict `1..=10000`, required), `fillet_r_mm` (`number`, strict `0..=500`, optional); outputs `face_count`, `edge_count`, `vertex_count`, `volume_m3`, `mass_kg`, `step_bytes`, `sha256`, `part_id`, `format`.
- **`dcc.physics_pathtrace_export`** (`domain: physics`, `scope: scene_mutate`) — `path_tracer_cpu` (`integrated`), action `drop_render_png`: `samples_per_pixel` (`integer`, strict `1..=1024`, required), `denoise` (`boolean`, optional); outputs `final_y_m`, `steps`, `png_bytes`, `width`, `height`, `sha256`, `denoise`.
- **`eda.pcb_drc_and_fab`** (`domain: geometry`, `scope: compute`) — `eda_pcb` (`integrated`), action `drc_and_gerber`: `min_clearance_mm` (`number`, strict `0.05..=5`, required), `min_edge_clearance_mm` (`number`, strict `0.05..=5`, required), `active_layer` (`string` enum `top|bottom`, required); outputs `drc_violations`, `gerber_bytes`, `drill_bytes`, `sha256`, `layer`.
- **`sim.fem_elasticity_solve`** (`domain: simulation`, `scope: compute`) — `fem_tet_linear` (`integrated`), action `solve_static`: `load_kn` (`number`, strict `0.1..=500`, required), `stiffness_gpa` (`number`, strict `1..=1000`, required), `length_m` (`number`, strict `0.05..=20`, required); outputs `max_deflection_m`, `max_von_mises_pa`, `tet_count`, `dof_count`, `sha256`, `solver`.

### 5.2 Layer-0 & Typed `AgentOperation` Capabilities

10. **`scenes.configure`** (`domain: scenes`, `scope: scene_mutate`) — `live_document` (`Integrated`); dispatched via `AgentOperation::ConfigureScene`.
11. **`materials.configure`** (`domain: materials`, `scope: scene_mutate`) — `live_document_pbr` (`Integrated`); dispatched via `AgentOperation::ConfigureMaterial`.
12. **`lighting.configure`** (`domain: lighting`, `scope: scene_mutate`) — `live_document_lighting` (`Integrated`); dispatched via `AgentOperation::ConfigureLighting`.
13. **`denoising.denoise_aovs`** (`domain: denoising`, `scope: compute`) — `AgentOperation::InvokeEnhancement { denoise: true }` and `ScenePhysicsRenderSpec { denoise: true }` use `joint_atrous`. The evaluated `oidn_dynlib` descriptor has no registered generic provider.
14. **`enhancement.upscale_or_enhance`** (`domain: upscaling_enhancement`, `scope: compute`, `requires_explicit_approval: true`, `allow_generative_hallucination: false`) — Typed `invoke_enhancement` accepts `edge_directed`, `lanczos3` and `mitchell_netravali` case-insensitively, including aliases `edge` and `mitchell`. The evaluated `neural_gated` algorithm remains unavailable even with a permissive session policy.
15. **`visual_eval.compare`** (`domain: visual_evaluation`, `scope: read_only`) — `mediaio_visual_eval` (`Integrated`); dispatched via `AgentOperation::RunControlledComparison`.

## Studio command inventory

[STUDIO_COMMAND_MATRIX.json](STUDIO_COMMAND_MATRIX.json) records the Studio host, its script interpreters and local `AgentSession`. Broadsword's runner MCP has a separate tool surface. The matrix compares exact field names, including differences between a typed operation and an aggregate descriptor. A missing direct binding is recorded as `null`. Related commands may use different documents, arguments and history.

* `HostEvent` and `ModeUiAction` enumerate input and mode dispatch variants. `StudioAction` lists Rust helpers. Eight model controls send literal commands to the same model editor as the host script. Source enumeration does not prove that every gesture is reachable or that a script reproduces the same edit.
* `DesktopStudioApp::run_script_text` extends `studio_shell::exec_script` with graph, model, session and game commands. Scripts execute sequentially and can retain earlier changes on failure. `attach_fem` stores caller-supplied values. The simulation preset produces a beam preview. `build_level` publishes a summary. None of these demonstrates an editable level or full simulation through the wire API.
* `AgentRequest` rejects blank IDs, duplicate JSON keys and undeclared request or operation fields. `invoke_backend` requires an action in the selected provider's contract. Only the direct Rust helper accepts `default_dispatch` with no specified backend and one unambiguous action. Descriptor scope describes potential access. Check the specific operation, provider and session policy before assuming authorization.
* `broadsword-studio --agent [--mcp]` is a separate local stdio JSON-RPC surface (no network listener). Its tools (`studio.capabilities`, `habit.build_level`, `habit.playtest_level`, `capability.invoke`) check the `--deny` list, the granted `PermissionScope` (default `read_only`) and the `PolicyBudget` command budget before any work, and refused calls have no side effects.
* The matrix keeps registered providers separate from descriptor-only backends. Each observed action used its own fresh session with default inputs. Output URI, metric keys, detail keys, backend labels and fallback flags describe this local run. A missing Embree runtime is recorded as unavailable and causes drift from a capture with Embree installed.

From the Broadsword root with the shared Cargo target and native SDKs configured, capture a single complete test binary. Use a raw UTF-8 or BOM-marked UTF-16 transcript.

```text
cargo test --offline --locked -j1 --manifest-path projects/forge/Cargo.toml -p desktop-studio --test command_matrix -- --nocapture --test-threads=1 > scratch/command_matrix.log
python -I -B scripts/generate_studio_command_matrix.py --runtime scratch/command_matrix.log
python -I -B scripts/test_generate_studio_command_matrix.py -v
```

The default check leaves files unchanged. Inspect differences before repeating with `--write`. The generator requires the live export to match the companion contract and checks command names against current Forge sources. It reads Rust declarations by their current layout, so review the extractor when those declarations change. The transcript itself carries no source attestation. Preserve its revisions and raw output separately for verification.

## Local Model commands

`desktop_studio::model_agent::ModelAgent` edits the model displayed by an existing `DesktopStudioApp`. Its scope and command budget come from the trusted host. Keep the agent handle in the host and pass only the request to the caller interface. A trusted Rust caller with direct application access already has unrestricted editor access. This adapter adds no transport, authentication or file commands.

Call `ModelAgent::new(scope, max_commands)` with `agent_api::PermissionScope::ReadOnly` for queries or `SceneMutate` for all seven actions. Other scopes are denied. Pass `&mut app`, a request and a host-owned `&AtomicBool` to `execute` for a typed `ModelRequest` or `execute_json` for UTF-8 JSON. Each returns a `ModelReceipt` or `ModelAgentError`. The session accepts at most 128 dispatched commands. Queries, stale revisions and editor errors count. Parse failures, denied operations and cancellation before dispatch spend no command. The host checks cancellation again before installing a geometry or history change. An individual mesh calculation can finish before cancellation takes effect.

| Action | Extra fields | Editor effect |
|---|---|---|
| `create` | None | Create a default building in an empty Model slot |
| `query` | None | Read the visible model and history counts |
| `set_width` | `width` as a number | Set the generator width |
| `set_floors` | `floors` as a positive integer | Set the floor count |
| `subdivide` | `levels` as a positive integer | Subdivide within Model limits |
| `undo`, `redo` | None | Move the editable history cursor |

All JSON requests require integer `version` 1, a nonblank `request_id` up to 64 UTF-8 bytes without control characters, and an `action`. The last four rows also require `expected_sha256` from the latest receipt. Create and query reject that field. A request is limited to 1,024 bytes. IDs correlate replies and do not deduplicate commands. The receipt includes the prior and resulting SHA-256 of the canonical editable model file, including its undo and redo branches, plus the triangle and history counts. Query returns the same hash in both fields. Undo can restore prior geometry while retaining a new redo branch.

```json
{"version":1,"request_id":"building-1","action":"create"}
```

Keep the Model panel active, outside playtest. Set generator parameters before subdividing. A host can save the model through the panel or existing script command and compare its bytes with the receipt. Read-only queries do not publish assets. The local bindings in the matrix have the `model_agent.` prefix and remain separate from `AgentRequest` v1 and the Broadsword runner MCP. Four panel controls share these typed actions. File operations, brush dabs, visibility controls, other studios and level authoring remain outside this adapter.
