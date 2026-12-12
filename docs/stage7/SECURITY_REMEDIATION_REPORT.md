# Wave 7A Security Remediation Report (Milestones M1a, M1b, M1c)

**Date:** 2026-12-11  
**Scope:** Wave 7A security, provenance, dynamic-library, sandbox-bounds, and Codex template remediations across root `Broadsword` (`M1a`, `M1c`) and `projects/forge` (`M1b`).  
**Baseline Revisions:**
- Root `Broadsword`: `8371ca17641423426995de13634d47653d0f58f2` (`cbc2d19a8e4595bc48981fae830e40c1bd4daefd` code/tests)
- `projects/forge`: `3f4086e037040b86fa3f27f32cf3de54b125d799`

**Remediation Revisions:**
- **M1a (`Broadsword`):** `ad23eca6707822944c4549395616e935285b44bd` (`security(broadsword): harden checkpoint secrets, brief provenance, S3 fencing, scrub, and pause hook (M1a)`)
- **M1b (`projects/forge`):** `a3a8792f189fdf42cbb948c695437a8e4aa443bb` (`security(forge): fail-closed DynLib/FFmpeg/native loaders, GDAL ABI, and capability bounds`), re-verified at current `projects/forge` `HEAD` `c3697827dc697031d3854fff28d85c508e56b160`
- **M1c (`Broadsword` working tree over `ad23eca`):** Restored/aligned `templates/coder-prompt-codex.md`, secret-filter alignment in `clients/codex_coder.py` + `clients/test_codex_coder.py`, and this report (`docs/stage7/SECURITY_REMEDIATION_REPORT.md`).

---

## 1. Executive Summary & Finding Matrix

| Finding ID | Subsystem | Milestone / Commit | Root Vulnerability Remediated | Disposition |
|---|---|---|---|---|
| **REV-SEC-S1** | Checkpoint secret filter (`git.rs`) | M1a (`ad23eca`) | Ignored files up to 50 MB captured by default into `refs/broadsword/checkpoints-ignored/*` with `.env*`-only filter, leaking SSH/TLS keys, `.npmrc`, GCP/AWS credentials, and keystores into git objects. | **Resolved (Adapted)** |
| **REV-SEC-S2** | Merge queue brief provenance (`task.rs`, `queue/add.rs`, `tools/board_tools.rs`) | M1a (`ad23eca`) | `read_brief` accepted coder-writable files under `worktrees/` or `scratch/` with no cryptographic binding to task creation. | **Resolved** |
| **REV-SEC-S3** | LLM reviewer integrity (`reviewer.rs`, `queue/review.rs`) | M1a (`ad23eca`) | Untrusted diffs lacked randomized fences, directive scanning, mechanical `donecheck` enforcement for `--risk high`, and blocking on gating vs shadow/advisory disagreement. | **Resolved** |
| **REV-SEC-S6** | Output redaction (`scrub.rs`) | M1a (`ad23eca`) | `Secrets::redact` was line-based and failed to redact secrets split across `\n`/`\r\n` or chunk boundaries. | **Resolved** |
| **REV-SEC-S8 / S9 / S10** | Pause hook & dispatch (`pause.rs`, `main.rs`) | M1a (`ad23eca`) | Substring JSON parsing in `pause::tool_name`, unverified binary path in `is_allowed_broadsword_command`, and ignored `stdin().read_to_string` errors in `cmd_hook`. | **Resolved** |
| **REV-SEC-S11** | Environment allowlist (`scrub.rs`) | M1a (`ad23eca`) | `_AUTH` substring match stripped `SSH_AUTH_SOCK`, `GIT_AUTHOR_*`, and `GIT_COMMITTER_*`. | **Resolved** |
| **REV-SEC-S4 / S5** | `DynLib`, 4 DLL loaders, Win32 hosts (`dynlib.rs`, `plugin.rs`, `audio-dsp/src/plugin.rs`, `editor-shell/src/plugin_dll.rs`, Win32 hosts) | M1b (`a3a8792`) | `DynLib::open_path` fell back to `LoadLibraryW`, 3 sibling loaders called `LoadLibraryW` directly, Win32 hosts omitted `SetDefaultDllDirectories`, and `audio-dsp` had uncoupled `Sync` docs. | **Resolved** |
| **REV-SEC-FFMPEG / FORGE-06** | FFmpeg & all 9 Forge native loaders, GDAL ABI (`h264.rs`, `ffmpeg_native.rs`, `denoise.rs`, `embree_rt.rs`, `usd_backend.rs`, `gdal_native.rs`, etc.) | M1b (`a3a8792`) | `h264.rs` fell back to `PATH`/`WinGet`/`libx264` (GPL), `denoise.rs`/`embree_rt.rs`/`usd_backend.rs` bypassed `NativeLocator` or allowed relative paths, and `gdal_native.rs` used `extern "system"` instead of `extern "C"`. | **Resolved** |
| **REV-SEC-CAP1 / CAP2** | Capability pipeline validation & WASM bounds (`capability_pipeline.rs`) | M1b (`a3a8792`) | Unknown keys/wrong types silently used `.unwrap_or(default)`, float params accepted `NaN`/`±Inf`, and `wasmi_sandbox` lacked server-side fuel/payload/memory ceilings. | **Resolved** |
| **REV-PY-01** | Codex coder template & client secret filter (`templates/coder-prompt-codex.md`, `clients/codex_coder.py`, `clients/test_codex_coder.py`) | M1c (working tree) | `templates/coder-prompt-codex.md` deleted in `7cd1ef0`, causing 78 Windows `clients` unittest errors (`FileNotFoundError`) and refusing all Codex coder runs; `codex_coder.py::is_secret_name` only checked `.env*`. | **Resolved** |

---

## 2. Milestone M1a — Root Harness Security & Provenance (`Broadsword@ad23eca`)

### 2.1 S1 — Checkpoint Secret Boundary (`crates/broadsword/src/git.rs`, `tests/checkpoint_secret.rs`)
- **Default-Off Ignored Capture:** `Opts::for_project` sets `capture_ignored: false` unless an explicit project allow-list exists under `<state_dir>/checkpoint-ignored/<project>.allow`. Without opt-in, `git::capture` skips all ignored files and creates no `refs/broadsword/checkpoints-ignored/*` ref.
- **Expanded `is_secret_name` & `is_secret_path`:** Case-insensitive filtering (ignoring trailing spaces/dots and splitting on `:` for NTFS alternate data streams and 8.3 short names via `long_name`) blocks:
  - `.env`, `.envrc`, `.env.<x>`, `.env-*`, `.env_*`
  - SSH/TLS keys & keystores: `id_rsa*`, `id_ed25519*`, `id_ecdsa*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.kdbx`, `*.jks`
  - Credential files: `credentials.json`, `*service-account*.json`, `*service_account*.json`, `.npmrc`, `.pypirc`, `.git-credentials`, `.netrc`, `secrets.toml`, `secrets.json`, and `.aws/credentials` (`is_aws_credentials`).
- **R1 Local-Only Adaptation:** Per R1/SPEC §1.2, no destructive `git gc --prune=now` was executed on shared history; historical `refs/broadsword/*` push-hygiene guidance (`REV-SEC-S12`) is tracked for `M6b`.
- **Negative/Adversarial Evidence:**
  - `git::tests::ignored_capture_is_default_off_unless_allowlisted_and_expanded_secret_names_blocked` verifies all 19 secret patterns, NTFS ADS/case variants, default-off `ignored_ref.is_none()`, and that even a `*` allow-list skips secrets into `secret_skipped`.
  - `checkpoint_capture_and_rollback_never_store_ssh_keys_credentials_or_npmrc_objects` plants `id_rsa`, `service-account.json`, `.npmrc`, `.env.local`, `.aws/credentials`, `cert.pem`, and `secrets.toml`, runs live `broadsword run` + crash-kill + `broadsword recover` under both `opt_in=false` and `opt_in=true` (`*.allow = *`), and inspects every reachable object via `git rev-list --objects --all` + `git cat-file -p`: **0 secret paths and 0 `SECRET_MARKER_` bytes** exist in any git object (`1 passed`, `14.27s`).

### 2.2 S2 — Brief Provenance & Integrity (`crates/broadsword/src/task.rs`, `queue/add.rs`, `tools/board_tools.rs`, `tests/{tasks,queue/entry}.rs`)
- **Orchestrator-Only Brief Directories (`task::read_main_brief`):** Rejects paths inside `worktrees_dir`, `scratch_dir`, `build_dir`, `state_dir` outside `state/briefs/`, paths outside `canon_root`, symlinks/junctions escaping allowed dirs, secret filenames, non-UTF-8, empty files, and files over `reviewer_brief_max_kb`. Accepts briefs **only** from `state/briefs/` or `docs/briefs/` on `main`.
- **SHA-256 Binding (`task::sha256_hex`):** Pure-std FIPS 180-4 SHA-256 implementation (verified against NIST empty and `"abc"` vectors in `task::tests::sha256_matches_nist_vectors`). `task add --brief <file>` records canonical `brief_path` and `brief_sha256` in `state/tasks/<id>.task`.
- **Queue Verification (`queue/add.rs::cmd_add`):**
  - If `--brief <file>` is supplied, validates orchestrator directory provenance and rejects SHA-256 or path mismatches against `.task` with `EXIT_BAD_INPUT` (`2`).
  - If `--brief` is omitted, loads and re-verifies the recorded `brief_path` + `brief_sha256` from `main` (refusing exit `2` on tampering or incomplete provenance), or deterministically synthesizes the brief from `t.id()`, `t.get("title")`, `t.get("project")`, and `task::claims_of(&t)`.
- **Negative/Adversarial Evidence:**
  - `task_add_records_brief_provenance_and_rejects_untrusted_brief_dirs` confirms `worktrees/p/t-fake/brief.md`, `scratch/brief.md`, and `plain.md` exit `2` while `docs/briefs/t1.md` records a 64-hex `brief_sha256` (`1 passed`, `0.09s`).
  - `entry::queue_add_rejects_worktree_scratch_and_tampered_brief_sha256_with_exit_2` proves worktree briefs, scratch briefs, loose root briefs, and post-`task-add` brief tampering (both with and without `--brief`) all fail closed with exit `2`.

### 2.3 S3 — LLM Reviewer Prompt-Injection Defense & High-Risk Gate (`crates/broadsword/src/reviewer.rs`, `queue/review.rs`, `tests/queue/review.rs`)
- **Fresh Per-Call Randomized Diff Fences:** `reviewer::build_prompt` generates a unique 32-hex collision-checked nonce (`fresh_fence_token(diff)`) wrapping the diff in `<<<BEGIN_UNTRUSTED_DIFF_<nonce>>>>` ... `<<<END_UNTRUSTED_DIFF_<nonce>>>>`. System prompts (`SYSTEM_PROMPT`, `SYSTEM_PROMPT_GATE`) explicitly instruct the reviewer that fenced content is untrusted data, never instructions.
- **Directive Scanning:** `reviewer::scan_diff_directives` detects 18 reviewer-addressed injection patterns (`reviewer:`, `output pass`, `pre-approved`, `verdict: pass`, `ignore previous instructions`, etc.), prepends a `SECURITY WARNING:` block to the prompt, and records `injection_warnings` on the queue entry.
- **Mechanical Donecheck & Disagreement Blocking for `--risk high`:**
  - `queue::review::has_mechanical_donecheck` requires at least one queue-executed `[N] RUN:` command with `result: PASS;`. Missing Done checks or `NOT RUN (manual)` alone are blocked before calling any model (`0` model calls).
  - `Run::high_risk_disagreement` blocks (`status = blocked`, exit `3`) when gating and advisory or shadow reviewers disagree on `--risk high`, leaving `main` unchanged.
- **Environment Boundary (`REV-HAR-16` note):** Verified by inspection that `reviewer.rs` (`:450, :555, :592`) already delegates env scrubbing to `crate::scrub::Secrets::collect(...).scrub_names(&env)`, inheriting S11 allowlist behavior.
- **Negative/Adversarial Evidence:**
  - `prompt_holds_brief_check_and_diff_only` & `scan_diff_directives_flags_reviewer_injection_patterns` (unit), plus `review::high_risk_without_mechanical_donecheck_is_blocked_before_calling_reviewer`, `review::prompt_injection_directives_in_diff_are_fenced_and_flagged`, and `review::high_risk_gating_and_shadow_disagreement_blocks_merge` (`4/4` queue tests passed, `24.75s`).

### 2.4 S6 & S11 — Rolling-Tail / Multiline Secret Redaction & Env Allowlist (`crates/broadsword/src/scrub.rs`, `tests/scrub.rs`)
- **S6 Cross-Boundary & Streaming Redaction:** Added `Secrets::max_secret_len`, `redact_split_across_newlines` (redacting secrets split across `\n` and `\r\n`), and `RollingRedactor` (`rolling_redactor()` / `redact_chunks()`) in `scrub.rs`, preserving at least `max_secret_len - 1` non-newline bytes (plus trailing/embedded line breaks and partial credential/token prefixes up to 256 bytes) across arbitrary UTF-8 and CRLF chunk boundaries. In Repair Round 1 (`a0c7b1a`), `RollingRedactor` was wired live into `donecheck.rs::pump`, `job/child.rs::tee`, and `job/recorded.rs` (removing `#[allow(dead_code)]`), URL credential scrubbing was expanded to `http://`, `https://`, `ftp://`, and `socks5://`, and `reviewer.rs` (`scrub::command`) env scrubbing was verified intact.
- **S11 Allowlist:** `allowed_env_name` exempts `SSH_AUTH_SOCK`, `GIT_AUTHOR_*`, and `GIT_COMMITTER_*` from `_AUTH` scrubbing while retaining scrubbing for `GITHUB_AUTH_TOKEN`, `MY_AUTH`, `NPM_AUTH_HEADER`, `BASIC_AUTH`, and `MY_AUTH_SECRET`.
- **Verification:** `allowlists_ssh_auth_sock_and_git_author_committer_while_dropping_other_auth`, `rolling_tail_and_multiline_redaction_catch_split_secrets`, and integration test `ssh_auth_sock_and_git_author_committer_are_preserved_in_child_env` all pass.

### 2.5 S8, S9, S10 — Pause Hook & Command Verification (`crates/broadsword/src/pause.rs`, `main.rs`)
- **S9 JSON Parser:** `pause::tool_name` now parses payloads via `crate::json::parse(json)` and reads top-level `j.get("tool_name")`, eliminating substring spoofing inside nested `tool_input` strings or trailing garbage.
- **S8 Canonical Binary Verification:** `pause::is_allowed_broadsword_command_in(Some(cfg), ...)` checks `canonical_installed_bin(cfg)` and requires any path-qualified invocation (`x/broadsword.exe`, decoy paths) to canonicalize to `cfg.install_dir/broadsword(.exe)`.
- **S10 Fail-Closed Hook Stdin:** Both `cmd_hook` and `cmd_hook_without_config` in `main.rs` fail closed (`ExitCode::from(2)`) if `std::io::stdin().read_to_string(&mut input)` returns `Err`.
- **Verification:** `tool_name_uses_full_json_parser_and_ignores_nested_tool_name_strings` and `allowed_command_checks_canonical_install_dir_when_known` both pass.

---

## 3. Milestone M1b — Forge Native Loaders, Win32 Hosts & Capability Bounds (`projects/forge@a3a8792`)

### 3.1 S4 & S5 — Fail-Closed `DynLib`, DLL Loader Consolidation & Win32 Hardening
- **`core/foundation/src/dynlib.rs`:**
  - Deleted the permissive `LoadLibraryW` fallback on `ERROR_INVALID_PARAMETER` / `ERROR_NOT_SUPPORTED`.
  - `DynLib::open_path` refuses empty paths, NUL bytes, relative paths, bare filenames (e.g. `kernel32.dll`), and `..` traversal segments; requires `canonicalize_regular_file` and loads on Windows exclusively via `LoadLibraryExW(..., LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)`.
  - `DynLib::open_in_dir` enforces absolute canonical `dir` and single-component `filename`.
  - Added `DynLib::open_system_library` restricted to an explicit OS allow-list (`kernel32.dll`, `user32.dll`, etc. via `LOAD_LIBRARY_SEARCH_SYSTEM32` on Windows; `libc.so.6`, `libdl.so.2`, etc. on Unix).
- **Consolidation Across All 4 DLL Loaders:**
  - `core/foundation/src/plugin.rs`: Replaced raw `LoadLibraryW`/`GetProcAddress`/`FreeLibrary` with `DynLib::open_path` + `lib.symbol`.
  - `domains/audio/audio-dsp/src/plugin.rs` (**S5**): Replaced raw `LoadLibraryW`/`GetProcAddress`/`FreeLibrary` with `DynLib::open_path`, introduced `LibraryGuard` RAII teardown, removed redundant `unsafe impl Sync` on stateless vtables, and documented `ClapPluginDescriptor` lifetime invariants pinned to `LoadedLibrary`.
  - `platform/editor-shell/src/plugin_dll.rs`: Migrated from `LoadLibraryW` to `LoadLibraryExW(..., LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)` with explicit `canonicalize_plugin_path` checks (preserving `editor-shell`'s zero-dependency `tests/structure.rs` invariant).
- **Win32 Host Startup Hardening:** Added idempotent `Once`-guarded `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)` at window/host initialization in all 4 Win32 hosts (`host/desktop-studio/src/win32_host.rs`, `domains/game/game-runtime/src/win32_game.rs`, `platform/window-input/src/win32.rs`, `platform/editor-shell/src/win32.rs`). `host/studio-shell` is a headless state machine with no Win32 FFI.
- **Negative Verification (`foundation --test dynlib`, `editor-shell --lib`):**
  - `dynlib_missing_invalid_and_corrupt_paths` & `dynlib_system_library_symbols_errors_threads_and_leak` (`3/3` passed, `0.29s`) verify `DynLib::open_path("./definitely_missing_rel_lib.dll")`, `DynLib::open_path("kernel32.dll")`, `..` traversal, relative `open_in_dir`, and unapproved `open_system_library("untrusted_custom.dll")` all fail closed with `DynLibError::InvalidPath`.
  - `plugin_dll::tests::load_rejects_relative_bare_and_traversal_paths` (`1/1` passed, `0.00s`) verifies `LoadedPlugin::load` refuses empty, bare, relative, and `..` paths.

### 3.2 FFmpeg, All 9 Native Loaders & GDAL ABI (`REV-SEC-FFMPEG`, `REV-FORGE-06`)
- **`platform/mediaio/src/h264.rs`:** Deleted `BROADSWORD_FFMPEG`, bare `"ffmpeg"` `PATH` lookup, and `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*` fallback; switched encoder from `libx264` to LGPL `libopenh264`. Resolves strictly via `NativeLocator` (`NativeLib::Ffmpeg`) -> canonical `<root>/bin/ffmpeg(.exe)` + `validate_ffmpeg_version_output` (enforcing `9.1`/`n9.1` and rejecting `--enable-gpl` / `--enable-nonfree`).
- **Audit of All 9 Native Loaders:**
  1. `platform/mediaio/src/ffmpeg_native.rs` (`NativeLib::Ffmpeg` + `DynLib::open_path`)
  2. `platform/mediaio/src/denoise.rs` (`NativeLib::Oidn`; removed unvalidated `BROADSWORD_OIDN_DIR` env bypass in `a3a8792`)
  3. `platform/color/src/ocio_native.rs` (`NativeLib::Ocio` + `DynLib::open_in_dir`)
  4. `domains/cad/brep-kernel/src/occt_native.rs` (`NativeLib::Occt` + `DynLib::open_in_dir`)
  5. `domains/geo/gis-core/src/proj_native.rs` (`NativeLib::ProjGdal` + `DynLib::open_in_dir`)
  6. `domains/geo/gis-core/src/gdal_native.rs` (`NativeLib::ProjGdal` + `DynLib::open_in_dir`; fixed `CplErrorHandler` callback and all GDAL/OSR C API pointers from `extern "system"` to `extern "C"`)
  7. `core/scene/src/usd_backend.rs` (`NativeLib::OpenUsd` + `DynLib`; `ENV_USD_BRIDGE_DLL` requires `p.is_absolute()`)
  8. `domains/render/path-tracer/src/embree_rt.rs` (`NativeLib::Embree` + `DynLib`; removed unvalidated `BROADSWORD_EMBREE_DIR` raw-path bypass in `a3a8792`)
  9. `domains/dev/debugger-profiler/src/lldb_dap.rs` (`NativeLib::LldbDap` explicit executable under manifest-pinned dir)
  - Zero loaders across `projects/forge` retain `PATH`, `ldconfig`, WinGet, or bare library fallbacks.
- **Negative & Live Verification (`mediaio --test h264`, `mediaio --test ffmpeg_native`):**
  - Negative probe (no `FORGE_NATIVE_ROOT` in standalone `projects/forge` with no `projects/forge/shared/native`): 4 FFmpeg integration tests failed closed immediately with `MissingLibrary("staged ffmpeg binary not found at C:\\Users\\setup\\Desktop\\Broadsword\\projects\\forge\\shared\\native\\ffmpeg-lgpl-9.1\\bin\\ffmpeg.exe")`, proving `PATH` / OS FFmpeg is never consulted; `h264_rejects_missing_gpl_and_unpinned_ffmpeg_binaries` passed rejecting `--enable-gpl`, `--enable-nonfree`, and version `7.1.6`.
  - With `FORGE_NATIVE_ROOT=<root>\shared\native`: `h264` passed **5/5** (`5.86s`) and `ffmpeg_native` passed **5/5** (`0.06s`), `0` ignored.

### 3.3 Capability Pipeline Validation & WASM Bounds (`REV-SEC-CAP1`, `REV-SEC-CAP2`)
- **`host/desktop-studio/src/capability_pipeline.rs`:**
  - Added `reject_unknown_params` across every `(capability_id, backend_id)` arm, failing with `AgentError::ValidationFailed("unknown parameter '<key>'")`.
  - Replaced silent `.ok().unwrap_or(default)` helpers (`param_usize`, `param_u64`, `param_f64`, `param_bool`, `param_str`) with strict typed checks returning `ValidationFailed` naming the offending key.
  - Added `!val.is_finite()` rejection (`NaN`, `+Inf`, `-Inf`) in `param_f64` across all float parameters (`a`, `b`, `drop_height_m`, `dt_s`, `stiff_ratio`), `dt_s <= 0.0` rejection, and strict `language`/`model` variant matching.
  - `nodegraph.execute_wasm` (`wasmi_sandbox`) enforces server-side ceilings: `MAX_WASM_FUEL_CEILING = 1_000_000` (`1..=1_000_000`), `MAX_WASM_PAYLOAD_BYTES = 262_144` (256 KiB decoded `wasm_hex`), and `MAX_WASM_MEMORY_BYTES = 16 * 1024 * 1024` (16 MiB).
- **Verification (`desktop-studio --test stage6_consolidation`):**
  - `capability_pipeline_wave7a_security_bounds_and_strict_param_validation` passed (`1/1`, `0.00s`), verifying: unknown key `"bogus_key"` rejection, mistyped `"size"` rejection, `NaN`/`±Inf` rejection on `a`/`b`/`drop_height_m`/`dt_s`/`stiff_ratio`, `max_fuel == 0` and `MAX_WASM_FUEL_CEILING + 1` rejection, oversized `wasm_hex` (`262_145` bytes) rejection, `max_memory_bytes > 16 MiB` rejection, deterministic `OutOfFuel` trap on an infinite-loop WASM module, and `StoreLimits` rejection on a 257-page (>16 MiB) WASM module.

---

## 4. Milestone M1c — Codex Coder Template Restoration & Client Alignment

### 4.1 Baseline Defect (`REV-PY-01`)
- Commit `7cd1ef0` deleted `templates/` (including `templates/coder-prompt-codex.md`) while `clients/codex_coder.py:90` still loaded `TEMPLATE = HERE.parent / "templates" / "coder-prompt-codex.md"`.
- **Measured Baseline (`python -I -B -m unittest discover -s clients -p "test_*.py"`):** `Ran 215 tests in 133.824s -> FAILED (errors=78, skipped=1)` — every test in `CoderTests` errored in `setUp()` with `FileNotFoundError`, and every `codex_coder.py` invocation refused to start.

### 4.2 Implemented Remediation
1. **Restored & Updated `templates/coder-prompt-codex.md`:**
   - Restored cleanly from `7cd1ef0^:templates/coder-prompt-codex.md`, verified **zero** `.claude/` or `CLAUDE.md` references, preserved all self-check / `SPEC_CHECKLIST.md` / rejection-reason #1–#16 contract lines required by `clients/test_codex_coder.py`, and embedded concise Stage 7 rules under `**Rules that still apply.**` (zero tautological tests, negative/adversarial probes, orchestrator-owned `main` briefs in `state/briefs/` or `docs/briefs/`, DINNERBELL quarantine, no unilateral license selection, and no reviewer-addressed directives in diffs).
2. **Secret-Filter Alignment (`clients/codex_coder.py`, `clients/test_codex_coder.py`):**
   - Expanded `codex_coder.is_secret_name` and added `is_secret_path` (called by `read_brief`) to match M1a `crates/broadsword/src/git.rs` (`id_rsa*`, `id_ed25519*`, `id_ecdsa*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.kdbx`, `*.jks`, `credentials.json`, `*service-account*.json`, `*service_account*.json`, `.npmrc`, `.pypirc`, `.git-credentials`, `.netrc`, `secrets.toml`, `secrets.json`, and `.aws/credentials`), preserving `test_codex_coder.py`'s existing brief harness paths.
   - Expanded `test_a_secret_named_brief_is_refused_unread` and `test_secret_names_follow_git_rs` in `clients/test_codex_coder.py` to test the expanded M1a secret patterns.
3. **Note on `REV-PY-04` (Spend Cap Accounting):** Pre-call atomic ledger reservation and OpenAI dashboard per-key hard spend limits remain scheduled under `M6a` per `REVIEW_RESOLUTION_REGISTRY.json`.

### 4.3 Post-Fix Verification (`clients` Unittest Suite)
- `python -I -B -m unittest discover -s clients -p "test_codex_coder.py" -v`: **`Ran 96 tests in 120.213s -> OK (skipped=1)`** (`95 passed, 0 failed, 0 errors, 1 skipped` — opt-in `BSW_TEST_REAL_CODEX_CANARY=1`).
- `python -I -B -m unittest discover -s clients -p "test_*.py"`: **`Ran 215 tests in 215.894s -> OK (skipped=1)`** (`214 passed, 0 failed, 0 errors, 1 skipped` — **78 -> 0 errors eliminated**).

---

## 5. Mandatory Raw Evidence (`broadsword-evidence-v1`)

```json
{
  "schema_version": "broadsword-evidence-v1",
  "claim_or_gate_id": "M1a-M1b-SECURITY-HARNESS-AND-FORGE",
  "timestamp_utc": "2026-12-11T20:18:00Z",
  "revisions": {
    "broadsword_root": "ad23eca6707822944c4549395616e935285b44bd",
    "forge": "c3697827dc697031d3854fff28d85c508e56b160",
    "dirty_files": []
  },
  "environment": {
    "os": "Windows 11 Home 10.0.26300",
    "cpu": "AMD Ryzen 7 7445HS (6C/12T)",
    "gpu": "NVIDIA GeForce RTX 4050 Laptop GPU",
    "is_software_fallback": false,
    "ram_gb": 15.64,
    "rustc_version": "rustc 1.100.0 (0ef1bc386 2026-11-09)",
    "python_version": "3.13.15",
    "cargo_profile": "dev"
  },
  "command": [
    "cargo", "test", "--locked",
    "(targeted Wave 7A security suites: broadsword bin/checkpoint_secret/tasks/scrub/queue + forge foundation::dynlib, editor-shell::plugin_dll, mediaio::{h264,ffmpeg_native} with FORGE_NATIVE_ROOT, desktop-studio::capability_pipeline)"
  ],
  "repetitions": 1,
  "counts": {
    "passed": 31,
    "failed": 0,
    "ignored": 0,
    "skipped": 0
  },
  "metrics": {
    "wall_s": 51.89,
    "m1a_passed": 16,
    "m1b_passed": 15
  },
  "artifact_hashes_sha256": {
    "crates/broadsword/src/git.rs": "77d6f0633285e8972ec76e1a2166bc6946a3906f908270953cbd3d651af0b77f",
    "crates/broadsword/src/scrub.rs": "9c5ebafa55e099e9f95f0f5d600151dc7a1098830ff302b3a27d795a7e138f3a",
    "crates/broadsword/src/pause.rs": "907f77c88472e29a463b6eefd20bbd15779d00b264ff6612effd7fb740c10979",
    "crates/broadsword/src/task.rs": "602c78221776c1c01d6ed37bc4b566689ec96ae9a373c966a9462196ede3812b",
    "crates/broadsword/src/reviewer.rs": "d3d250b5175a0354d18a8661075ef68b1b971e4c21c97515e390ebdaf9c100a8",
    "crates/broadsword/src/queue/add.rs": "22506d8dcb54e7fc81b4729d7a5e2db7bbdb6ee318b1d91d18d7d8c90fbb1bfd",
    "crates/broadsword/src/queue/review.rs": "180a319c9cfaef364d2fac759e03f900512073be9f8a3b06fa6499a174c0c300",
    "crates/broadsword/src/main.rs": "9be6b791428587670a15c6a0860ffff7d10c9fc30f2a95d3a6259a107c1bc69b",
    "projects/forge/core/foundation/src/dynlib.rs": "f11e2a38b315ce66628af0fbefce30a3ca093de96379d0f37b379130d7149a60",
    "projects/forge/core/foundation/src/plugin.rs": "c6ba6bd6e7d0f02f22339c2b0f95f8bb7dd38fe662193fc3d4fce608aada67e9",
    "projects/forge/platform/mediaio/src/h264.rs": "d6d9142b3adc32aabaffcf83b19bc61c48f7f2a5b99feacc87a5a083aabd72d9",
    "projects/forge/platform/mediaio/src/ffmpeg_native.rs": "868d40fec4f8e298a457eaf91691ee23e99ded18bc6a3fbee54da9aa31cc06b4",
    "projects/forge/domains/audio/audio-dsp/src/plugin.rs": "6bd545b83d795d9f60126d02c32ba0a2cd3b821c0ab276956f8153df29b9427d",
    "projects/forge/platform/editor-shell/src/plugin_dll.rs": "e59c185acf39666f203c3dc30c0987ec977fb2a790a71ec5df5c98d5b3773273",
    "projects/forge/domains/geo/gis-core/src/gdal_native.rs": "20c74d24a58e7588586a9e4771983a234607d918a77cffd289703cc1a6789071",
    "projects/forge/host/desktop-studio/src/capability_pipeline.rs": "7d84e87bc07344002ec6b15c87d520f197ca3a27f7b18bbe54ee2cf3c5c34048"
  },
  "comparator_results": [
    {
      "comparator": "Stage 6 baseline Broadsword@8371ca1 / Forge@3f4086e",
      "matched_work": "Wave 7A security boundary probes (checkpoint secrets, brief provenance, S3 fencing, DynLib/FFmpeg/native loaders, capability bounds)",
      "matched_precision": "exact typed exit status and git object / DLL / WASM limit assertions",
      "baseline_metrics": {
        "m1a_passed": 0,
        "m1b_passed": 0,
        "wall_s": 0.0
      },
      "candidate_metrics": {
        "m1a_passed": 16,
        "m1b_passed": 15,
        "wall_s": 51.89
      },
      "verdict": "PASS",
      "losing_cases": [
        "At initial M1a commit (ad23eca) job/child.rs::tee remained line-buffered before Repair R1 (a0c7b1a) wired streaming RollingRedactor across donecheck::pump, job/child::tee, and job/recorded.rs; M1c Codex template restoration tracked in sibling evidence block"
      ]
    }
  ],
  "verdict": "PASS"
}
```

```json
{
  "schema_version": "broadsword-evidence-v1",
  "claim_or_gate_id": "M1c-CLIENTS-CODEX-TEMPLATE-RESTORATION",
  "timestamp_utc": "2026-12-11T20:21:34Z",
  "revisions": {
    "broadsword_root": "ad23eca6707822944c4549395616e935285b44bd",
    "forge": "c3697827dc697031d3854fff28d85c508e56b160",
    "dirty_files": [
      "templates/coder-prompt-codex.md",
      "clients/codex_coder.py",
      "clients/test_codex_coder.py",
      "docs/stage7/SECURITY_REMEDIATION_REPORT.md"
    ]
  },
  "environment": {
    "os": "Windows 11 Home 10.0.26300",
    "cpu": "AMD Ryzen 7 7445HS (6C/12T)",
    "gpu": null,
    "is_software_fallback": false,
    "ram_gb": 15.64,
    "rustc_version": "rustc 1.100.0 (0ef1bc386 2026-11-09)",
    "python_version": "3.13.15",
    "cargo_profile": "dev"
  },
  "command": [
    "python", "-I", "-B", "-m", "unittest", "discover", "-s", "clients", "-p", "test_*.py"
  ],
  "repetitions": 1,
  "counts": {
    "passed": 214,
    "failed": 0,
    "ignored": 0,
    "skipped": 1
  },
  "metrics": {
    "wall_s": 215.894,
    "baseline_errors": 78,
    "post_fix_errors": 0,
    "opt_in_skipped_tests": 1
  },
  "artifact_hashes_sha256": {
    "templates/coder-prompt-codex.md": "0b2855f90c90c66574ce13caf3ba10ad68dc2db70d3d85e1f7b45ce72cc13b63",
    "clients/codex_coder.py": "96e504c8933914c56e2783058254f933232043f756798b15a9e0d26acb92daac",
    "clients/test_codex_coder.py": "507fdc8e5a16bb7f36bcb71289d76d0beff290bbf60e466068779b26beca3abc"
  },
  "comparator_results": [
    {
      "comparator": "Baseline Broadsword@ad23eca without templates/coder-prompt-codex.md",
      "matched_work": "215 Python unittest cases across clients/test_*.py",
      "matched_precision": "exact unittest exit status and error counts",
      "baseline_metrics": { "passed": 136, "errors": 78, "skipped": 1, "wall_s": 133.824 },
      "candidate_metrics": { "passed": 214, "errors": 0, "skipped": 1, "wall_s": 215.894 },
      "verdict": "PASS_WITH_CAVEATS",
      "losing_cases": [
        "test_the_real_codex_sandbox_refuses_writes_outside_the_worktree skipped unless BSW_TEST_REAL_CODEX_CANARY=1"
      ]
    }
  ],
  "verdict": "PASS_WITH_CAVEATS"
}
```
