# Stage 7 Verification Qualification Report (M7 Prep)

- **Date (UTC):** 2026-12-12
- **Target Revisions:**
  - Root `Broadsword`: `2e3be5bd4327c1591630685f43db6c25907b757c` (`2e3be5b`, `build/bin/broadsword.exe` installed at `2e3be5b`)
  - `projects/forge`: `9dbfbd599a901c1f8692b9ac6b86cd2c12a05b8e` (`9dbfbd5`)
  - External research repo `C:\Users\setup\Desktop\LL`: `93aa30c3ca1bd18bc70b66520897517d745bcaa8` (strictly read-only, untouched)
- **Policy Basis:** `AGENTS.md` Zero-Tautological-Test Rule & 4-Part Verification Policy (`docs/stage7/VERIFICATION_METHODOLOGY.md`)
- **Host Environment:** Windows 11 Home `10.0.26300` 64-bit, AMD Ryzen 7 7445HS (6C/12T), 15.27 GB RAM, `rustc 1.100.0`, `cargo 1.100.0`, `Python 3.13.15`, Disk `C:` `28.70 GB` free (`>= 20.0 GB` floor), `0` stray `target/` directories.

---

## 1. Executive Summary

1. **Tautological-Test & Weak-Assertion Audit:**
   - Audited `review/05_TESTING_CI_BUILD.md`, `review/02_CODE_QUALITY.md`, `review/per_crate/*`, `473` Rust test files (`crates/broadsword/tests/`, `projects/forge/**/tests/`), and `41` Python test suites (`scripts/test_*.py`, `clients/test_*.py`).
   - Found **zero** active `assert!(true)` / `assertTrue(True)` / `x == x` tautological tests in product-test logic (the 2 `assert!(true)` hits in `crates/broadsword/tests/jobs.rs:758,812` and 2 `assert_eq!(1, 1)` hits in `crates/broadsword/tests/queue_postcheck.rs:441,446` are synthetic fixture strings compiled inside temp test projects to test doctest execution and postcheck delta detection).
   - Found and fixed **4 concrete test-suite defects / weak assertions** (zero edits to product `src/`):
     1. **`clients/test_openai_mcp.py:184`** (`test_status_then_check_are_forwarded_and_final_answer_printed`): failed (`AssertionError`) at `2e3be5b` because M6a's concurrent read-only MCP worker (`crates/broadsword/src/mcp.rs:970`) logs `"tools/call status (read-only) -> exit 0"` rather than `"tools/call status -> exit 0"`. Updated the test expectation to `"tools/call status (read-only) -> exit 0"`, bringing `python -I -m unittest discover -s clients` from `FAILED (failures=1, skipped=1)` to **`OK (skipped=1)` (`217` tests: `216` passed, `0` failed, `0` errors, `1` env-gated canary skip)**.
     2. **`projects/forge/domains/game/crash-race/tests/ai.rs:312-320`** (`extreme_finite_inputs_never_give_nan`): previously asserted only `.is_finite()` on `throttle`, `brake`, and `steer`. Strengthened to also enforce physical control bounds (`throttle in 0.0..=1.0`, `brake in 0.0..=1.0`, `steer in -1.0..=1.0`).
     3. **`scripts/test_forge_merge.py:263-270`** (`test_live_forge_passes_check_deps`): contained a stale pre-M3 `if (forge_dir / "groups").is_dir() and not (forge_dir / "domains").is_dir(): self.skipTest(...)` branch. Replaced with an explicit assertion `self.assertTrue((forge_dir / "domains").is_dir(), ...)` so the live ADR 0005 check can never silently skip.
     4. **`projects/forge/platform/nodegraph/tests/wasm_sandbox.rs:367-425`** (`adversarial_wasm_rejects_nonfinite_inputs_and_outputs`, added via mutation-kill feedback): `M-FORGE-WASM-01` initially **survived** because `wasm_sandbox.rs` lacked any test passing `NaN`/`±Inf` into or out of the WASM scalar ABI (`value_to_wasm` / `wasm_to_value`). Added a 6-case negative control testing `f64::NAN`, `f64::INFINITY`, and `f64::NEG_INFINITY` inputs plus `0.0/0.0`, `1.0/0.0`, and `-1.0/0.0` WASM division outputs; `M-FORGE-WASM-01` is now **KILLED** (`exit 101`).
   - Audited the `3` remaining `#[ignore]` attributes in Forge (`domains/image/brush-engine/tests/replay.rs:344` golden writer helper, `host/desktop-studio/tests/derby.rs:80` 15s release benchmark, `host/desktop-studio/tests/pre_follow_capture.rs:206`) and `1` in harness fixture string (`crates/broadsword/tests/flake_rerun.rs:79`). Zero-skip lanes (`verify_swarm.py`, `native_deps.py`, `nedo`, `gpu`, `timeline`, `foundation`, `nodegraph`, `crash-sim-core`) execute with `0` ignores/skips.
2. **Selective Mutation & Fault-Injection Probes:**
   - Executed **12 surgical, reversible mutation probes** across harness security/provenance, Forge native/GPU/WASM sandboxing, zero-GPL supply-chain & ADR 0005 / evidence gates, and numerical/physics/export correctness.
   - Initial mutation score: **`11 / 12` killed (`91.7%`)**, surfacing **`1` genuine surviving-mutant gap** (`M-FORGE-WASM-01`).
   - Final mutation score after test hardening: **`12 / 12` killed (`100.0%`)**, with all 12 mutants cleanly reverted via `git checkout -- <file>` and all post-restore target test suites verified green (`exit 0`).

---

## 2. Tautological-Test & Weak-Assertion Audit

### 2.1 Automated Static Scan Summary

| Scope | Files Scanned | Pattern Checked | Hits | Disposition |
|---|---:|---|---|---|
| Rust test files (`crates/broadsword/tests`, `projects/forge/**/tests`) | 473 | `assert!(true)` | 2 | Intentional inline fixture doctest strings (`crates/broadsword/tests/jobs.rs:758,812`), not test assertions. |
| Rust test files | 473 | `assert_eq!(x, x)` | 2 | Intentional inline fixture string in `crates/broadsword/tests/queue_postcheck.rs:441,446`. |
| Rust test files | 473 | `.is_finite()`-only test functions | 2 | `crash-race/tests/ai.rs:312` (**upgraded** with `[0,1]`/`[-1,1]` bounds); `brep-kernel/tests/adversarial_regression.rs:451` (evaluates boundary unclamped NURBS knot & derivative; kept as boundary non-NaN regression guard). |
| Rust test files | 473 | `.is_ok()`-only test functions | 10 | Validated as intentional boundary/syntax acceptance checks paired with negative-control suites (`crash-race/tests/settings.rs:190`, `crash-sim/tests/format*.rs`, `render/tests/replay.rs:152`). |
| Rust test files | 473 | `#[ignore]` | 4 | 1 inline fixture string (`flake_rerun.rs:79`), 1 golden-writer helper (`brush-engine/tests/replay.rs:344`), 2 release/capture helpers (`derby.rs:80`, `pre_follow_capture.rs:206`). Zero in zero-skip suites. |
| Python test files (`scripts/test_*.py`, `clients/test_*.py`) | 41 | `assertTrue(True)`, `assertEqual(x, x)`, `except: pass` | 0 | Clean. |
| Python test files | 41 | `@unittest.skip*` / `skipTest` | 39 | 38 legitimate OS/privilege/canary guards (`win32`, NTFS junction/symlink capability, `BSW_TEST_REAL_CODEX_CANARY`); 1 stale pre-M3 `groups/` branch in `scripts/test_forge_merge.py:267` (**replaced** with explicit `domains/` assertion). |

### 2.2 Negative & Adversarial Control Suites Verified Clean

All adversarial/negative control suites ran cleanly on `2e3be5b` / `9dbfbd5` (after the 4 test upgrades above):

| Suite / Command | Exit | Counts & Duration | Key Adversarial Coverage Verified |
|---|---:|---|---|
| `python -I -B scripts/test_brief_lint.py` | `0` | `116` passed (`15.260s`) | Rejects `V1`–`V4` missing comparators/evidence, invalid `broadsword-evidence-v1` payloads, `..` traversal, non-finite metrics. |
| `python -I -B scripts/test_verify_swarm.py` | `0` | `15` passed (`1.259s`) | Rejects missing/mismatched SHAs, non-finite metrics, missing comparators, invalid verdicts, zero-skip violations (`ignored > 0`), foreign worktree bins. |
| `python -I -B scripts/test_check_licenses.py` | `0` | `5` passed (`1.262s`) | Rejects `GPL-3.0-only`, `AGPL-3.0-only`, `LGPL-2.1-only`, `CC-BY-NC-4.0`, `SSPL-1.0`, planted `LICENSE` files, `Cargo.toml` `license =`, and live workspace (`>= 300` Forge crates, `0` root external crates, `10` native bundles). |
| `python -I -B scripts/test_forge_merge.py` | `0` | `20` passed (`8.684s`) | Validates `63` live Forge crates (`0` violations, `0` unallowlisted duplicates), planted `Vec3`/`crc32`/`CreateWindowExW`/`LoadLibraryW` rejections, cycle & L0 bedrock enforcement. |
| `python -I scripts/native_deps.py status --strict` | `0` | `10` bundles staged | Strict manifest/hash/license check across all 10 `shared/native/` bundles (`LGPL` dynamic / permissive / `0` GPL). |
| `python -I -m unittest discover -s clients` | `0` | `217` (`216` passed, `0` failed, `0` errors, `1` skipped `BSW_TEST_REAL_CODEX_CANARY`, `263.697s`) | End-to-end `openai_mcp` read-only worker log parity, `codex_coder` template/secret filter, `openai_review` spend caps. |
| `cargo test --offline --locked ... -p crash-race --test ai` | `0` | `14` passed, `0` failed (`2.17s`) | Upgraded `extreme_finite_inputs_never_give_nan` enforces finite + `[0,1]`/`[-1,1]` bounds alongside Ackermann & PI error bounds. |
| `cargo test --offline --locked ... -p nodegraph --test wasm_sandbox` | `0` | `4` passed, `0` failed (`2.843s`) | Fuel exhaustion, OOB memory load/store, memory growth limits, malformed WASM magic, fresh per-call isolation, and added `NaN`/`±Inf` input & output rejection. |

---

## 3. Selective Mutation & Fault-Injection Matrix

Every mutant was applied as a minimal single-site semantic fault to product code (`crates/broadsword/src/`, `projects/forge/**/src/`, or `scripts/*.py`), executed serially against its targeted test suite, verified **KILLED** (`exit != 0`), and **immediately reverted** via `git checkout -- <file>`.

*(Note: Initially `M-HARNESS-02` was probed against `--test secrets` which tests `.git` rollback rather than env scrubbing, and `M-HARNESS-03` was probed against `--bin broadsword` which contains 0 unit tests after M2a's `lib.rs` extraction; both were immediately killed when aimed at `--lib scrub::tests` and `--lib reviewer::tests`. `M-FORGE-WASM-01` survived on initial probe against `nodegraph --test wasm_sandbox`, exposing the missing `NaN`/`±Inf` negative test that was then added and re-run to kill the mutant.)*

| Mutant ID | Subsystem & Target File | Exact Minimal Semantic Mutation | Test Command (`CARGO_TARGET_DIR=build`) | Expected vs Observed | Failing Test / Assertion |
|---|---|---|---|---|---|
| **`M-HARNESS-01`** | Queue brief provenance (`crates/broadsword/src/queue/add.rs:69`) | Bypass `mb.sha256 != expected_sha` check (`if false && !expected_sha.is_empty() ...`) | `cargo test --offline --locked -p broadsword --test queue brief` | **KILLED** (`EXIT=101`, `13.42s`) | `entry::queue_add_rejects_worktree_scratch_and_tampered_brief_sha256_with_exit_2` (panicked: expected exit `2`, got `0`) |
| **`M-HARNESS-02`** | Child env secret filter (`crates/broadsword/src/scrub.rs:38`) | Force `secret_name()` to immediately `return false;` | `cargo test --offline --locked -p broadsword --lib scrub::tests` | **KILLED** (`EXIT=101`, `6.644s`) | `9/15` failed incl. `allowlists_ssh_auth_sock_and_git_author_committer_while_dropping_other_auth`, `command_child_sees_no_planted_secret`, `drops_secret_names_and_values_containing_a_dotenv_value_and_keeps_the_rest` |
| **`M-HARNESS-03`** | Reviewer risk-gated prompt (`crates/broadsword/src/reviewer.rs:94`) | Force `gate_system_prompt(risk)` to ignore `risk` and return `SYSTEM_PROMPT` | `cargo test --offline --locked -p broadsword --lib reviewer::tests` | **KILLED** (`EXIT=101`, `5.917s`) | `reviewer::tests::gate_prompt_is_chosen_by_risk` (`reviewer.rs:1136:9`) |
| **`M-FORGE-WASM-01`** | WASM ABI non-finite guard (`projects/forge/platform/nodegraph/src/wasm_sandbox.rs:351`) | Remove `!f.is_finite()` rejection in `value_to_wasm` | `cargo test --offline --locked --manifest-path projects/forge/Cargo.toml -p nodegraph --test wasm_sandbox` | Initial: **SURVIVED** (`EXIT=0`) -> Added `NaN`/`±Inf` test -> **KILLED** (`EXIT=101`, `2.780s`) | `adversarial_wasm_rejects_nonfinite_inputs_and_outputs` (`wasm_sandbox.rs:383:9`) |
| **`M-FORGE-NATIVE-01`** | Forge native path validation (`projects/forge/core/foundation/src/native.rs:563`) | Remove `..` traversal and prefix/root component checks in `validate_relative_path` | `cargo test --offline --locked --manifest-path projects/forge/Cargo.toml -p foundation --test native` | **KILLED** (`EXIT=101`, `4.627s`) | `native_rejects_traversal_drive_prefixes_duplicates_and_supports_escapes` (`native.rs:242:9`) |
| **`M-FORGE-GPU-01`** | GPU hardware-adapter guard (`projects/forge/platform/gpu/src/lib.rs:633`) | Disable `require_hardware` check when matching `WGPU_ADAPTER_NAME` software adapter (`if false && require_hardware ...`) | `cargo test --offline --locked --manifest-path projects/forge/Cargo.toml -p gpu --test gpu software_fallback_detection_labels_and_hardware_guard_fail_closed` | **KILLED** (`EXIT=101`, `27.640s`) | `software_fallback_detection_labels_and_hardware_guard_fail_closed` (`gpu.rs:881:24` & child WARP probe `gpu.rs:940:5`) |
| **`M-SUPPLY-01`** | Zero-GPL license gate (`scripts/check_licenses.py:170`) | Return `True` on `FORBIDDEN_LICENSE_TOKENS` match instead of `False` | `python -I -B scripts/test_check_licenses.py` | **KILLED** (`EXIT=1`, `5.570s`) | `test_spdx_zero_gpl_rejects_gpl_agpl_lgpl_only_and_nc` & `test_missing_crate_or_gpl_crate_in_metadata_rejected` (`2` failures) |
| **`M-NUM-01`** | NeDO verify-then-fallback (`projects/forge/core/numerics/src/nedo/cpu.rs:767`) | Force Armijo sufficient-decrease check `let sufficient = true;` | `cargo test --offline --locked --manifest-path projects/forge/Cargo.toml -p numerics --features nedo --test nedo nedo_verify_then_fallback` | **KILLED** (`EXIT=101`, `13.229s`) | `nedo_verify_then_fallback_catches_offdomain_divergence_and_strong_comparators` (`nedo.rs:313:5`) |
| **`M-PHYS-01`** | Crash-sim beam force sign (`projects/forge/domains/physics/crash-sim-core/src/solver.rs:561`) | Invert beam force signs in `SymplecticEuler` (`force[bm.a] += -f; force[bm.b] += f;`) | `cargo test --offline --locked --manifest-path projects/forge/Cargo.toml -p crash-sim-core --test parallel_solver_parity` | **KILLED** (`EXIT=101`, `17.777s`) | `auto_mode_keeps_small_cube_byte_identical_to_serial` (`parallel_solver_parity.rs:81:28`) & `explicit_modes_match_physics_on_cube_and_large_lattice` (`:97:25`) |
| **`M-EXPORT-01`** | Timeline WAV PCM scaling (`projects/forge/platform/timeline/src/export.rs:124`) | Change `32767.0` scale factor to `32768.0` in `f64_to_s16` | `cargo test --offline --locked --manifest-path projects/forge/Cargo.toml -p timeline --test export` | **KILLED** (`EXIT=101`, `15.237s`) | `wav_s16_matches_python_wave_golden` (`export.rs:56:5`) |
| **`M-LINT-01`** | ADR 0005 L0 bedrock rule (`scripts/forge_merge.py:233`) | Disable `is_foundation` zero-dependency check (`if False and is_foundation:`) | `python -I -B scripts/test_forge_merge.py` | **KILLED** (`EXIT=1`, `20.284s`) | `test_foundation_l0_bedrock_forbids_internal_and_external_deps` |
| **`M-EVIDENCE-01`** | Swarm zero-skip gate (`scripts/verify_swarm.py:457`) | Disable Rust `ignored > 0` rejection in `check_zero_skip` (`if False and ig > 0 ...`) | `python -I -B scripts/test_verify_swarm.py` | **KILLED** (`EXIT=1`, `1.959s`) | `test_zero_skip_enforcement` |

**Post-Restore Clean Verification:** After all 12 `git checkout -- <file>` restorations, all 10 corresponding target suites (`queue brief`, `scrub::tests`, `reviewer::tests`, `nodegraph::wasm_sandbox`, `foundation::native`, `numerics::nedo`, `crash-sim-core::parallel_solver_parity`, `timeline::export`, `crash-race::ai`, and `gpu::software_fallback_detection_labels_and_hardware_guard_fail_closed`) were re-executed on clean product code and passed `100%` (`0` failed, `0` ignored).

---

## 4. Before / After Verification Effectiveness Comparison (Stage 6 vs Stage 7)

| Dimension | Stage 6 Baseline (`8371ca1` / `3f4086e`) | Stage 7 Qualified State (`2e3be5b` / `9dbfbd5` + M7 Prep) |
|---|---|---|
| **Selective Mutation Testing** | `0` mutation or fault-injection probes executed across harness, Forge, or Python gates. | **`12 / 12` mutants killed (`100%`)** across security, provenance, WASM ABI, native paths, GPU hardware guard, Zero-GPL, NeDO verify-fallback, physics force sign, WAV export, ADR 0005 DAG, and zero-skip gates (`1` test gap discovered and closed). |
| **Codex Template & `clients/` Suite** | `78` errors in `clients/` unittest on Windows (`63` on Linux per `review/05`) from missing `templates/coder-prompt-codex.md`; `1` assertion drift after M6a read-only MCP worker. | **`0` errors, `0` failures (`216` passed, `1` env-gated canary skip)** in `python -I -m unittest discover -s clients`. |
| **Forge Suite Execution & GPU Teardown** | `broadsword test forge` halted at `nedo_soft_body.rs` (`exit -1073740791` / `0xC0000409` + Vulkan `VUID-StandaloneSpirv-MemorySemantics-10871` / `10684`), leaving `22` crates unrun; silent `WARP` fallback unguarded. | `nedo_soft_body.rs` passes `4/4` with `exit 0`; `require_hardware = true` fails closed (`HardwareAdapterRequired`) verified under real `WGPU_ADAPTER_NAME="Microsoft Basic Render Driver"` probe; software fallback explicitly labeled. |
| **CI & Toolchain Blind Spots** | Unpinned Rust/choco toolchains, `0` `fmt --check` / `clippy` / Python CI gates (`127` unique Forge clippy warnings), `0` Linux CI `cargo check`, `0` raw-evidence schema checks, `0` Zero-GPL crate checks. | Pinned `rust-toolchain.toml` + `rust-version = "1.89"`, `check_ci_workflow.py`, `broadsword-evidence-v1` fail-closed validation (`verify_swarm.py`, `brief_lint.py`), `check_licenses.py` (`>= 300` Forge crates + `10` native bundles, `0` GPL), and ADR 0005 `forge_merge.py` duplicate-concept lint. |
| **Numerical & Solver Rigor** | Unverified NeDO claims without strong comparators (L-BFGS / PR-NCG / `faer` LLT) or divergence rejection; `crash-race` extreme-input test checked `is_finite()` only; `wasm_sandbox` had no `NaN`/`±Inf` check. | `minimize_energy_verified` rejects divergent proposals (verified by `M-NUM-01`), `nedo` weights feature-gated behind `default = []`, `crash-race` asserts `[0,1]`/`[-1,1]` physical bounds, and `wasm_sandbox` rejects `NaN`/`±Inf` inputs and division outputs. |
| **Working-Tree Cleanliness** | `8371ca1` + `3f4086e`; pre-existing untracked `3d image test/` and `review/`. | Clean `src/` and `scripts/` implementation code; only the 4 upgraded test files (`clients/test_openai_mcp.py`, `scripts/test_forge_merge.py`, `projects/forge/domains/game/crash-race/tests/ai.rs`, `projects/forge/platform/nodegraph/tests/wasm_sandbox.rs`) and `docs/stage7/VERIFICATION_QUALIFICATION_REPORT.md` modified ahead of M7 commit + Gate 1/Gate 2. |
