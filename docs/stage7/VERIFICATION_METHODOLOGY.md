# BROADSWORD Permanent Verification Methodology & Scientific Integrity Standard

**Status:** Permanent Engineering Standard (Stage 7 Wave 7B / M2c)  
**Scope:** Root `Broadsword` harness (`crates/broadsword`, `scripts/`, `clients/`), `projects/forge` workspace (`core/*`, `platform/*`, `domains/*/*`, `host/*`), native FFI bridges (`shared/native/`), benchmarks, and all roadmap/node promotions.

Every verification claim, benchmark, bug fix, security remediation, and roadmap/status promotion MUST comply with this methodology. Unverified, tautological, noisy, or cherry-picked claims fail closed.

---

## 1. The 4-Part Verification Policy

No task, roadmap node, performance claim, or review finding may be marked verified or `resolved` unless **all four parts** are satisfied and recorded:

### Part 1 — Implementation Verification
- Execute the **exact** verification command (`argv` list, working directory, Cargo profile) against the exact workspace revision(s).
- Record exact exit code (`0` required for `PASS`), exact `passed` / `failed` / `ignored` / `skipped` counts, and wall-clock runtime.
- **Zero-Skip Enforcement:** Zero-skip suites (e.g., Forge's 9 native integration suites and `scripts/verify_swarm.py`'s 8/8 lanes) MUST report `ignored == 0` and `skipped == 0`. Missing hardware or unprovisioned external targets (e.g., Linux `rustc`/`cargo` in WSL, physical stylus/audio loopback, `\\EVO-X3` Camry archive) MUST be reported explicitly as `BLOCKED` / `UNSUPPORTED`, never faked or silently skipped.
- **Exact Provenance:** Record 40-hex commit SHAs for both `broadsword_root` and `forge`, `dirty_files`, toolchain versions (`rustc`, `python`), hardware specs, and 64-hex SHA-256 digests of produced output artifacts.

### Part 2 — Test Qualification
- **Zero Tautological Tests:** Tests that verify mock/stub outputs against themselves, assert trivial invariants (`assert!(true)`, `x == x`), swallow errors with `.unwrap_or_default()`, or check finiteness without checking mathematical/physical correctness are strictly banned (see §3).
- **Negative Controls & Adversarial Probes:** Every security boundary, parser, validator, native loader, and numerical solver MUST include negative tests proving malformed, non-finite (`NaN`/`±Inf`), oversized, relative-path, or unauthorized inputs fail closed with explicit typed errors.
- **Selective Mutation & Fault-Injection Testing:** Critical verification suites MUST be challenged with deliberate code mutations or fault injections (e.g., flipping boundary signs, disabling a guard, corrupting a hash/step, swapping a sign or solver tolerance) to verify that the tests actually fail when behavior is broken. Record mutation kill counts in `docs/stage7/VERIFICATION_QUALIFICATION_REPORT.md`.

### Part 3 — Comparative Qualification
- Any claim of speedup, convergence improvement, numerical accuracy, rendering fidelity, memory savings, or build-time improvement MUST compare against **strong, properly configured conventional comparators** on **matched work, matched precision (`f32`/`f64`), and matched physical/mathematical models**:
  - **Linear / Nonlinear / PDE / Fairing / Mesh Solvers:** Compare against strong baselines such as L-BFGS, Polak-Ribiere NCG, Jacobi-PCG, IC(0)-PCG, AMG, Chebyshev-GS, or `faer` direct/iterative solvers.
  - **Rigid-Body Physics:** Compare against `rapier3d` on identical timesteps, contact tolerances, and scenes.
  - **Rendering / Denoising:** Compare against offline reference renderers (e.g., Mitsuba, Blender Cycles) at matched sample counts, tone-mapping, and AOV inputs.
  - **Build / Harness Tooling:** Compare against clean measured baselines (e.g., shared `build/` vs per-worktree `target/` + `sccache` where available) on identical commits.
- **Mandatory Losing & Failing Case Reporting:** Complete experimental reporting is non-negotiable. Every workload, mesh, conditioning regime, sample count, or parameter set where the candidate method loses, diverges, violates tolerance, or falls back to a baseline MUST be reported explicitly alongside wall-clock time, iteration counts, and FLOP/memory accounting.

### Part 4 — Independent Reproduction
- A distinct reviewer role (or cross-family reviewer model / independent verifier) MUST inspect the raw `broadsword-evidence-v1` JSON records, raw command logs, and artifact SHA-256 hashes, and independently re-execute representative verification commands on the exact target commit SHAs before final acceptance.

---

## 2. Mandatory Raw-Evidence Schema (`broadsword-evidence-v1`)

All structured verification outputs, `STAGE7_BENCHMARK_RESULTS.json` entries, `verify_swarm.py` evidence records, and node/finding verification attachments MUST conform to `broadsword-evidence-v1` (`docs/templates/verification_evidence.json`):

```json
{
  "schema_version": "broadsword-evidence-v1",
  "claim_or_gate_id": "string (non-empty, no placeholders)",
  "timestamp_utc": "ISO-8601 UTC timestamp (e.g. 2026-12-11T18:50:00Z)",
  "revisions": {
    "broadsword_root": "40-hex lowercase SHA-1",
    "forge": "40-hex lowercase SHA-1",
    "dirty_files": ["relative/path"]
  },
  "environment": {
    "os": "string (e.g. Windows 11 Home 10.0.26300)",
    "cpu": "string (e.g. AMD Ryzen 7 7445HS 6C/12T)",
    "gpu": "string | null (explicit adapter name, or null if CPU-only)",
    "is_software_fallback": false,
    "ram_gb": 15.27,
    "rustc_version": "string (exact `rustc --version`)",
    "python_version": "string (exact `python --version`)",
    "cargo_profile": "dev | release"
  },
  "command": ["argv0", "arg1"],
  "repetitions": 1,
  "counts": { "passed": 0, "failed": 0, "ignored": 0, "skipped": 0 },
  "metrics": { "wall_s": 0.0 },
  "artifact_hashes_sha256": { "relative/path": "64-hex SHA-256" },
  "comparator_results": [
    {
      "comparator": "string (distinct strong baseline name)",
      "matched_work": "string (exact problem size, DOF, SPP, or tolerance)",
      "matched_precision": "string (e.g. f64 / f32)",
      "baseline_metrics": { "wall_s": 0.0 },
      "candidate_metrics": { "wall_s": 0.0 },
      "verdict": "PASS | FAIL | MIXED | LOSS | EQUAL",
      "losing_cases": ["string (explicit losing/failing cases, or [] if none)"]
    }
  ],
  "verdict": "PASS | PASS_WITH_CAVEATS | FAIL"
}
```

### Schema Validation Rules (Fail-Closed)
1. **No Placeholders or Missing Revisions:** Both `revisions.broadsword_root` and `revisions.forge` MUST be valid 40-hex commit SHAs. Placeholder strings (`<...>`, `TBD`, `REPLACE_...`) are rejected.
2. **Exact Counts, Non-Empty Hashes & Verdict Consistency:**
   - If `counts.failed > 0`, `verdict` MUST be `"FAIL"`.
   - If `counts.ignored > 0` or `counts.skipped > 0`, `verdict` CANNOT be `"PASS"` (must be `"PASS_WITH_CAVEATS"` or `"FAIL"`, and zero-skip suites fail outright).
   - `counts.passed == 0` CANNOT pass unless `benchmark_only: true` AND non-empty `comparator_results` are present.
   - `artifact_hashes_sha256` must contain at least one 64-hex SHA-256 digest. Both Swarm and the Forge merge gate check the exact artifact bytes. By default they also check both live Git revisions. `--allow-historical-sha` relaxes only the revision comparison. Use `--artifact-root DIR` with that option for an archived tree that preserves the recorded relative paths and line endings. Missing or changed bytes fail verification.
   - Swarm's `--verify-evidence --schema-only` checks structure without verifying Git revisions or artifact bytes. It cannot satisfy the merge gate.
   - With `--evidence-out run.json`, Swarm hashes `run.report.json` beside the evidence file unless `--json-out` specifies another location under the repository root. Keep both files. The report includes the invocation, each attempt's output and exit status, and any requested and observed render adapters. A device request alone does not identify the device used.
   - For host `cargo test` commands, Swarm uses Cargo's target runner to check the selected executable and any companion `.d` file for foreign worktree paths before launch. This includes Cargo's `<profile>/build/<package>/<hash>/out/` layout. The command report lists `checked_executables`. A rejected target fails the lane and remains on disk for diagnosis. A successful command with no runner confirmation fails verification. This path check does not attest build scripts, doctests or arbitrary subprocesses.
   - Totals count the final attempt of each command. Python failures and errors count as failed, skipped tests as skipped, and expected failures as ignored. Rust ignores count as ignored. Lane failures and blocked lanes appear in metrics separately. A launch failure can fail the run with zero failed tests.
   - `repetitions` MUST be an integer `>= 1` (`>= 3` for suite timings, `>= 5` for micro-benchmarks).
3. **Finite Raw Metrics & Path-Safe Hashes:** Every numeric value in `metrics` MUST be finite (`NaN` and `±Inf` rejected), with `wall_s >= 0.0`. Every key in `artifact_hashes_sha256` MUST be a relative path without `..` traversal and map to a 64-hex SHA-256 digest.
4. **Hardware vs Software Explicitness:** If `environment.gpu` or any renderer/hardware/metrics field names a software rasterizer (`Microsoft Basic Render Driver`, `llvmpipe`, `swiftshader`, `WARP`, `software-emulation`), `environment.is_software_fallback` MUST be explicitly `true` (never `false` or omitted), and hardware GPU acceleration metrics (`hardware_gpu_*`, `gpu_hardware_*`, `gpu_speedup`) MUST NOT be claimed.
5. **Mandatory Comparators on Performance/Optimization/Quality Claims:** Any evidence record whose `claim_or_gate_id` or metrics represent performance, speedup, optimization, solver, rendering, or accuracy claims MUST provide a non-empty `comparator_results` list with distinct comparator names, matched work/precision metadata (`equivalence_basis` or `matched_work` + `matched_precision`), `baseline_metrics`, `candidate_metrics`, `verdict` (`PASS`/`FAIL`/`MIXED`/`LOSS`/`EQUAL`), and an explicit `losing_cases` array.

---

## 3. Tautological-Test Replacement Rules

Tests exhibiting any of the following defects are invalid and MUST be replaced rather than patched around:

| Defect Class | Anti-Pattern | Required Replacement |
|---|---|---|
| **Mock-Echo / Self-Oracle** | Asserting a mock returns the exact canned value injected two lines earlier, or comparing `f(x)` to `f(x)`. | Test real implementation against an independent analytical oracle, golden reference data, or cross-check implementation (`PureRust` vs `PixarNative`, CPU oracle vs GPU). |
| **Error-Swallowing Fallback** | `.unwrap_or_default()`, `.ok()`, or `if err { return Ok(()) }` masking invalid inputs, missing native DLLs, or `NaN`/`Inf`. | Assert explicit typed error (`Err(...)`) on malformed/missing/`NaN`/`Inf` inputs; verify fail-closed exit codes. |
| **Trivial / Vacuous Assertion** | `assert!(true)`, checking only `.is_ok()` without validating output structure/conservation/accuracy, or `assert!(val.is_finite())` on a solver test. | Assert quantitative accuracy tolerances, physical conservation laws (energy/momentum/hash determinism), and post-conditions. |
| **Silent Skip / Unexecuted Path** | `#[ignore]` on broken tests, early `return` when an artifact is missing in a zero-skip suite, or `unittest.skip` without an explicit hardware/platform guard. | Fix the root cause so zero-skip suites run with `0` skips; gate genuinely platform-specific code with explicit `cfg(windows)` or `@unittest.skipUnless(sys.platform == "win32", ...)` and report honestly. |
| **No-Op Negative Probe** | Testing only happy-path inputs on parsers, security filters, or capability bounds. | Add adversarial negative controls (planted secrets, `..` traversal, unknown keys, `NaN`, oversized WASM fuel/payload, missing pinned DLLs). |

---

## 4. Workload-Specific Headroom Gates

Performance baselines (`state/perf/<project>-baseline.json`, `crates/broadsword/src/perfgate.rs`, `scripts/verify_swarm.py`, and Stage 7 benchmark gates) MUST declare workload-specific headroom parameters rather than arbitrary machine-wide thresholds:

| Parameter | Requirement | Fail-Closed Rule |
|---|---|---|
| `min_repetitions` | `>= 3` for suite-level timings; `>= 5` for micro-benchmarks and `perfgate.rs` A/B rounds. | Reject single-shot timings on performance claims. |
| `max_cv_pct` | Explicit coefficient-of-variation ceiling per workload (`CV = 100 * std / mean`, e.g. `<= 10%` for micro-benchmarks, `<= 15%` for multi-process suites). | Fail closed or mark `NO_VERDICT` / `FAIL` if measured CV exceeds `max_cv_pct` (never average noisy runs into a pass). |
| `max_regression_pct` | Per-case allowed regression ratio (A/B median on the same host window) plus optional `budget_ms` absolute ceiling against creep. | Fail `perf_failed` if `entry_median > main_median * (1 + max_regression_pct / 100)` or `entry_median > budget_ms`. |
| `required_headroom_pct` | Resource headroom against hard ceilings (`peak_rss_mib` <= ceiling with margin; disk free >= `disk_floor_gb = 20 GB`). | Abort and fail closed if `disk_floor_gb` or memory ceiling headroom is violated. |
| **Hardware / SW Explicitness** | Record exact CPU, GPU adapter, `is_software_fallback`, RAM, OS, and `cargo_profile` (`dev` vs `release`). | Never compare a `dev` run against `release`, or WARP software rendering against discrete GPU timings. |

---

## 5. Deterministic Gate Enforcement

This methodology is enforced mechanically at four layers:
1. **Task Briefs (`docs/templates/task_brief.md` & `scripts/brief_lint.py`):**
   - `--strict-verification` checks that briefs define verification commands + raw-evidence expectations (`V1`), negative/adversarial probes without tautological/stubbed tests (`V2`), comparator + losing-case reporting on perf/opt/accuracy briefs (`V3`), and independent verification / exact quoting on high-risk or records briefs (`V4`).
   - `--verify-evidence <json>` validates `broadsword-evidence-v1` artifacts fail-closed.
2. **Swarm & Merge Gates (`scripts/verify_swarm.py`, `scripts/forge_merge.py`):**
   - Rejects status promotions or benchmark records missing valid `broadsword-evidence-v1` payloads, mismatched SHAs/hashes, or non-zero skips in zero-skip lanes.
3. **Performance Gate (`crates/broadsword/src/perfgate.rs`):**
   - Enforces alternating A/B runs under the build lock, per-case `max_regression_pct` / `budget_ms`, `min_repetitions`, and CV bounds.
4. **Agent Instructions (`AGENTS.md`):**
   - Binds every human/AI contributor to the 4-part verification policy, raw-evidence requirement, tautological-test ban, losing-case reporting rule, and Stage 7 safety guardrails.
