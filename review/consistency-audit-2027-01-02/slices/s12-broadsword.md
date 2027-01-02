# Slice s12-broadsword: Broadsword root repo: crates, scripts, chores, native builds, clients, bench, CI
Audited commit: forge b72d6b27 / broadsword main (bbfa0e4). Scope covers `broadsword:crates/` (`broadsword`, `broadsword-ui`), `broadsword:scripts/` (including `scripts/chores/`), `broadsword:native/`, `broadsword:clients/`, `broadsword:bench/`, `broadsword:shared/` (top-level layout), `broadsword:templates/`, `broadsword:.github/workflows/ci.yml`, and root manifests (`Cargo.toml`, `broadsword.toml`, `pyproject.toml`), with cross-slice checks against Forge mirrors. Number of duplications found: 21.

## Summary table
| # | Name | Implementations (count) | Recommended winner | Effort S/M/L | Risk low/med/high | Crosses slices? | Value high/med/low |
|---|---|---:|---|---|---|---|---|
| D01 | Heavy build locks & cross-process file locks | 6 | Unify build serialization on `state/build.lock` (`crates/broadsword/src/lock.rs`) + one Python lock helper | L | high | yes (Forge builds) | high |
| D02 | Per-worktree Cargo target isolation (`bs-target-*`) | 3 | Single naming/ownership contract (keep Rust + Python thin parity, add `.worktree` or CLI query) | M | med | yes (Forge worktrees) | high |
| D03 | ADR 0005 4-layer DAG dependency & cycle checker | 2 | Standardize on `crates/broadsword/src/deprule.rs` (extended with path-based layer classification + L0 foundation check) | M | med | yes (Forge DAG gate) | high |
| D04 | Affected-package / scoped-test selection | 4 | Standardize on `crates/broadsword/src/affected.rs` (`for_check`) via CLI/JSON | M | med | yes (Forge scoped tests) | high |
| D05 | Rust `cargo test` & Python `unittest` log parsing | 8 | Standardize on `scripts/chores/failure_summary.py` (Python) and `crates/broadsword-ui/src/data.rs::test_log` (Rust) | M | med | yes (`scripts/check_native_suites.py`) | high |
| D06 | Agent session transcript discovery, JSONL parsing & shell splitting | 8 | Consolidate into `scripts/chores/_transcript.py` + shared `Resolver` | M | med | no | high |
| D07 | Native SDK receipt verification & `native/manifest.toml` parsing | 6 | Standardize on `scripts/native_deps.py` + `native/build/sdk_identity.py`; eliminate Forge mirror drift | L | high | yes (`scripts/native_deps.py`, `native/manifest.toml`) | high |
| D08 | SPDX / Zero-GPL license policy & allow-list validation | 4 | Single shared SPDX policy module imported by `check_licenses.py`, `native_deps.py`, `linux_notices.py`, `tech_acq.py` | M | high | yes (`scripts/native_deps.py`) | high |
| D09 | Storage audit & scratch/build cleanup | 4 | Keep `crates/broadsword/src/cleanup.rs` for runtime sweeps; merge `housekeeping.py` + `chores/scratch.py` rules | M | med | no | med |
| D10 | Rust error handling (`Error` enum vs `Result<_, String>` / `&'static str`) | 3 | Standardize on `crates/broadsword/src/error.rs::Error` across `crates/broadsword` | L | low | no | med |
| D11 | `broadsword.toml` parsing & settings validation | 8 | One shared Python loader module matching `crates/broadsword/src/config.rs` | S | low | no | med |
| D12 | `.task`/`.rec`/`.entry` record parsing & board claim rules | 5 | One shared Python record/claim parser matching `record.rs` + `task/claims.rs` | S | med | no | high |
| D13 | Secret-name scrubbing, `.env` parsing & text redaction | 5 | Keep Rust `scrub.rs` canonical; sync one Python helper matching `scrub.rs` | M | high | no | high |
| D14 | Main-checkout root discovery (linked Git worktrees) | 10 | Single shared Python helper (`find_main_root`) + Rust `config::main_checkout_root` | S | low | no | med |
| D15 | Forge CI pin reading & root-to-Forge mirror verification | 2 | Standardize on `scripts/forge_pin_sync.py` with unified mirror list | S | med | yes (Forge mirrors) | high |
| D16 | Python test-suite runner lists & CI discovery | 4 | Derive from `unittest discover` (scripts, clients, bench) + remove hardcoded list in `broadsword.toml` | S | med | no | high |
| D17 | OpenAI HTTP client, payload builder & reviewer prompt fencing | 4 | Unify HTTP/payload in `clients/openai_mcp.py` and import `bench/reviewer/run.py::build_prompt` everywhere | S | high | no | high |
| D18 | GPT spend ledger parsing & model pricing tables | 3 | Share one spend-ledger parser and unify pricing data under `bench/models.json` + `_rates.py` | S | med | no | med |
| D19 | Safe relative-path / symlink-ancestor checks & atomic writes | 10+ | Extract one Python `fs_safety` helper (`mkstemp` + `fsync` + `os.replace`, symlink-ancestor check) and unify Rust `config.rs` checks | M | med | yes (`scripts/native_deps.py`) | med |
| D20 | Native integration suite floor inventory (`_NATIVE_FLOORS` vs `MINIMUM`) | 2 | Single source of truth in Forge `native/integration_suites.json` + one floor table | S | med | yes (`scripts/check_native_suites.py`) | med |
| D21 | Process liveness, process-tree kill & Linux memory probes | 4 | Standardize on `scripts/chores/wait.py::_alive`, `bench/coder/harness.py::kill_tree`, and `crates/broadsword/src/sys/linux_memory.rs` | S | med | no | med |

## Findings

### D01: Heavy build locks & cross-process file locks
- **Job:** Serialize heavy Cargo/native builds and state mutations across concurrent processes without leaving stale locks after crashes.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/lock.rs:42-240` — OS file locks (`File::try_lock`) on `state/build.lock`, `state/recover.lock`, `state/tasks/board.lock`, plus `acquire_priority` with human/agent FIFO waiter markers.
  - B: `broadsword:scripts/chores/_common.py:23, 129-480`, `broadsword:scripts/chores/locking.py:45-122`, `broadsword:native/build/common.sh:13`, `broadsword:scripts/broadsword-ui.sh:21` — POSIX `flock` on `~/.cache/bs-locks/heavy-build.lock` with `BS_HEAVY_LOCK_FD` / `BS_HEAVY_LOCK_ID` re-entrancy and `/proc/locks` holder diagnostics.
  - C: `broadsword:scripts/housekeeping.py:1206-1225` — ad-hoc `msvcrt.locking` / `fcntl.flock` directly on `state/build.lock`.
  - D: `broadsword:clients/openai_review.py:501-539` — `ledger_lock` using `msvcrt.locking` / `fcntl.flock` on `<state_dir>/gpt-spend/<day>.lock`.
  - E: `broadsword:bench/coder/harness.py:78-97` — `Lock` using `os.open(..., O_CREAT | O_EXCL)` lockfile removed in `__exit__`.
  - F: `broadsword:scripts/cold_move.py:1462-1487` — `acquire_lock` on `state_dir`.
- **How they differ:** A (`state/build.lock`) and B (`~/.cache/bs-locks/heavy-build.lock`) lock completely different files and do not mutually exclude each other (`broadsword:scripts/chores/INDEX.md:88-90` explicitly notes they are independent). A works cross-platform with human-over-agent priority; B is Linux/POSIX-only (`fcntl`/`flock`/`/proc`) with rich holder diagnostics and wait-time accounting; E uses `O_EXCL` file creation which leaves a stuck lockfile if the process is SIGKILLed.
- **Pros/cons:** A: cross-platform, crash-safe, priority FIFO, already used by `broadsword` CLI/MCP, but lacks holder command-line diagnostics; B: great Linux diagnostics and nested-lock fd inheritance, but completely bypasses `state/build.lock` and is POSIX-only; C/D/F: duplicated boilerplate; E: leaks stale lockfile on crash.
- **Recommended winner and why:** Standardize heavy-build serialization on a single lock path (`state/build.lock` via A, or have chores lock the same path resolved from `broadsword.toml`) so `broadsword` jobs, `bs-cargo`, `broadsword-ui.sh`, and `native/build/*.sh` actually serialize against each other; consolidate C/D/E/F onto one crash-safe cross-platform Python OS-lock helper (`fcntl.flock` / `msvcrt.locking`) and remove E's `O_EXCL` lockfile.
- **Migration effort:** L — touches `crates/broadsword/src/lock.rs`, `scripts/chores/_common.py`, `scripts/chores/locking.py`, `native/build/common.sh`, `scripts/broadsword-ui.sh`, `scripts/housekeeping.py`, `clients/openai_review.py`, `bench/coder/harness.py`, and lock tests.
- **Risk:** high — subtle deadlock/re-entrancy hazards when chores invoke `broadsword` or `native/build/*.sh` while holding the lock.
- **Crosses slice boundaries:** yes — Forge builds launched via `bs-cargo` or `broadsword` contend on these locks.
- **Replacement-plan overlap:** none.

### D02: Per-worktree Cargo target isolation (`bs-target-*`)
- **Job:** Map a Git worktree root to an isolated Cargo target directory under `~/.cache/bs-target-<label>-<hash>` and detect/prevent cross-worktree artifact contamination.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/cargo_target.rs:14-137` — `cache_name`, `cargo_cache_name`, `flag`, `Config::for_job`.
  - B: `broadsword:scripts/chores/_cargo_target.py:16-119` — `cache_name`, `cargo_target`, `_option`, `claim_target` (writes `.worktree` owner marker via hardlink).
  - C: `broadsword:crates/broadsword-ui/src/artifacts.rs:88-105, 415-430` — scans `~/.cache/bs-target-*` and strips `bs-target-` in `cache_tag` to match worktree/branch names.
- **How they differ:** A ignores inherited `CARGO_TARGET_DIR`, matches any repo root (`.git.exists()`), and writes no `.worktree` owner file (relying on `state/build-sources/` only for main `build_dir`); B honors `CARGO_TARGET_DIR`, isolates only linked worktrees (`.git.is_file()`), and refuses to share a folder whose `.worktree` belongs to another checkout; C's `cache_tag` assumes bare `<tag>` names (e.g., `bs-target-W5O`) rather than `<label>-<16hex>`, so K05 hashed directories like `bs-target-W5O-a1b2c3d4e5f60718` fail exact worktree/branch matching in `artifacts.rs:433-444`.
- **Pros/cons:** A: compiled zero-dep Rust, enforces main-vs-task separation; B: adds `.worktree` ownership guard that prevents silent wrong-binary execution; C: read-only UI scanner whose tag parser drifted behind K05's `<label>-<16hex>` scheme.
- **Recommended winner and why:** Keep A (Rust) and B (Python) aligned on one shared naming + `.worktree` ownership contract (ideally verified by a cross-language golden vector test and exposing the target calculation from `broadsword`), and update C (`artifacts.rs`) to read `.worktree` first before falling back to prefix stripping.
- **Migration effort:** M — add `.worktree` claim check in `cargo_target.rs`, update `artifacts.rs` to read `.worktree`, and add cross-language contract test.
- **Risk:** medium — changing `CARGO_TARGET_DIR` precedence or `.worktree` enforcement affects live agent worktrees.
- **Crosses slice boundaries:** yes — Forge worktrees use both `bs-cargo` and `broadsword` jobs.
- **Replacement-plan overlap:** none.

### D03: ADR 0005 4-layer DAG dependency & cycle checker
- **Job:** Parse `cargo metadata` JSON, verify that workspace crates obey the 4-layer DAG (`core/*`, `platform/*`, `domains/<domain>/*`, `host/*`), and detect directed dependency cycles.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/deprule.rs:108-250` — `Rules::four_layer_dag`, `workspace_edges`, `find_cycles`, `check`.
  - B: `broadsword:scripts/forge_merge.py:106-350` — `classify_member`, `_workspace_member_map`, `_find_member_cycles`, `check_workspace_deps`.
- **How they differ:** A requires a caller-supplied static `(crate, group)` table, identifies workspace members by `source == null`, checks only declared `dependencies`, and does not enforce `core/foundation` zero-dependency bedrock or path-escape validation. B infers groups directly from `manifest_path` relative to `workspace_root`, enforces `core/foundation` zero-deps, validates relative path containment, checks both declared and `resolve` edges, and explicitly exempts self `dev`-dependencies.
- **Pros/cons:** A: reusable library with typed `DepRuleError`, zero external deps, fast, tested in `crates/broadsword/tests/deprule.rs`, but currently unexercised against Forge's real directory layout; B: actually enforces Forge's real ADR 0005 rules in `verify_swarm.py` and `forge_pin_sync.py`, but duplicates metadata parsing and DFS cycle detection in Python.
- **Recommended winner and why:** Standardize on `crates/broadsword/src/deprule.rs` (add path-based layer inference, `core/foundation` bedrock rule, and path-escape checks, and expose a `broadsword check-deps` CLI subcommand) so `forge_merge.py` delegates to it instead of maintaining a parallel graph validator.
- **Migration effort:** M — port `classify_member` + bedrock/path checks into `deprule.rs`, expose CLI, switch `forge_merge.py` / `verify_swarm.py` callers.
- **Risk:** medium — any mismatch in edge classification (especially dev/build deps and `resolve` nodes) could falsely fail or pass Forge PRs.
- **Crosses slice boundaries:** yes — validates the Forge workspace DAG (`projects/forge`).
- **Replacement-plan overlap:** none.

### D04: Affected-package / scoped-test selection
- **Job:** Given changed file paths and workspace metadata, compute directly changed crates `D` and reverse-transitive dependent crates `R(D)` (failing closed to full workspace on global files).
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/affected.rs:51-250` — `GLOBAL_NAMES`, `for_check`, `select`, `graph` over full `cargo metadata` JSON.
  - B: `broadsword:scripts/forge_merge.py:21-26, 353-482` — `GLOBAL_NAMES`, `_is_global_path`, `_reverse_member_graph`, `select_affected` over full `cargo metadata` JSON (explicitly comments "matches broadsword affected.rs").
  - C: `broadsword:scripts/chores/suite.py:143-195` — `_crate_manifests` + `_changed_crates` parses `crates/*/Cargo.toml` directly via `tomllib` and follows only `path` tables in manifests (ignoring workspace inheritance, `resolve`, and non-`crates/*` layouts).
  - D: `broadsword:scripts/chores/merge.py:114-125` — `_crates` walks parent directories for `Cargo.toml` and returns ONLY directly touched packages with **zero** reverse-dependent closure.
- **How they differ:** A and B share identical `GLOBAL_NAMES` and even the same `host/desktop-studio/src/lib.rs` CST-fixture special case (`affected.rs:82`, `forge_merge.py:356`), yet duplicate 250+ lines of graph/path code. C parses raw TOML instead of `cargo metadata` and only works for `crates/*`. D skips reverse dependents altogether, meaning `merge_main --prepush` on Forge (`merge.py:141-143`) runs `cargo test -p <changed>` without testing downstream crates that depend on the changed crate!
- **Pros/cons:** A: canonical, fail-closed, handles `resolve` + non-member transitive edges, well tested; B: redundant Python reimplementation; C: simpler for 2-crate Broadsword but fragile if workspace grows; D: misses reverse dependents in pre-push checks.
- **Recommended winner and why:** Standardize on `crates/broadsword/src/affected.rs::for_check` (invoked via a JSON-printing `broadsword affected` subcommand or shared wrapper) and retire B/C/D's ad-hoc implementations.
- **Migration effort:** M — add/wire JSON CLI output for `affected::for_check`, replace `forge_merge.py::select_affected`, `suite.py::_changed_crates`, and `merge.py::_crates`.
- **Risk:** medium — widening `merge.py::_crates` to include reverse dependents will increase pre-push test time on core Forge changes (which is safer, but noticeable).
- **Crosses slice boundaries:** yes — used for Forge PR scoping and merge-main pre-push checks.
- **Replacement-plan overlap:** none.

### D05: Rust `cargo test` & Python `unittest` log parsing
- **Job:** Parse `cargo test` / `libtest` and Python `unittest` stdout/stderr logs to extract pass/fail/ignore counts, failing test names, compiler errors, and crashed/unaccounted targets.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/job/steps.rs:13-37` — `parse_test_results` sums `test result:` counts only.
  - B: `broadsword:crates/broadsword-ui/src/data.rs:480-750` — `test_log` (full target-banner, `running N tests`, `test result:`, SIGSEGV/signal crash, unaccounted test, and `targets failed` cross-checker) + `python_log`.
  - C: `broadsword:scripts/verify_swarm.py:55-68` — `_RUST_SUMMARY_RE`, `_PY_SUMMARY_RE`, `parse_test_counts`.
  - D: `broadsword:scripts/chores/suite.py:225-287, 330-346` — `error_lines` + `_counts` regexes for Rust and Python output.
  - E: `broadsword:scripts/chores/nvidia.py:72` — inline `re.findall(rf"test result: .*?\b(\d+) {field}", output)`.
  - F: `broadsword:scripts/chores/failure_summary.py:24-250+` — imports `_RUST_SUMMARY_RE` / `_PY_SUMMARY_RE` from `verify_swarm.py`, then adds a 1,200-line Rust+Python parser with ANSI/Actions stripping and crash/truncation detection.
  - G: `broadsword:clients/openai_mcp.py:446-475` — copy-pasted `_ANSI_RE`, `_ACTIONS_TS_RE`, `_PY_FAIL_HEAD_RE`, `_RUST_FAIL_LINE_RE`, `_RUST_COMPILE_ERR_RE` from `failure_summary.py` for truncation heading capture.
  - H: `broadsword:bench/coder/harness.py:173` — per-test regex `^test result: ok\. 1 passed; 0 failed;` (plus cross-slice Forge `scripts/check_native_suites.py:26-31`).
- **How they differ:** A, D, and E silently miss crashed test binaries (SIGSEGV/SIGABRT before printing `test result:`); B and F catch crashes and unaccounted tests, but independently reimplement the entire Cargo/libtest state machine in Rust and Python; G duplicates F's exact regexes instead of importing or sharing them.
- **Pros/cons:** F is the most thorough Python parser (handles ANSI, GitHub Actions timestamps, truncation, crashes, Python tracebacks); B is the most thorough Rust parser (handles crashes and nested child `running 1 test` lines); C/D/E/G are partial duplicates that drift on crash and format edge cases.
- **Recommended winner and why:** Standardize Python callers (C, D, E, G) on `scripts/chores/failure_summary.py` (extracting its lightweight regex/line-normalizer submodule so `clients/openai_mcp.py` can import it with zero heavy deps); in Rust, share B's crash-aware `test_log` logic via `crates/broadsword` so `broadsword test` (`steps.rs`) and `broadsword-ui` (`data.rs`) use one parser. Keep H's single-test exact assertion in `harness.py` (tiny, specialized anti-spoofing check).
- **Migration effort:** M — extract shared parser module in `broadsword` (Rust) and `failure_summary.py` (Python) and switch C/D/E/G callers.
- **Risk:** medium — output-format regressions in `suite.py` or `verify_swarm.py` affect CI/chore JSON schemas; well-covered by existing unit tests.
- **Crosses slice boundaries:** yes — Forge's `scripts/check_native_suites.py:26-31` has a 9th copy of the `libtest` summary/outcome regexes.
- **Replacement-plan overlap:** none.

### D06: Agent session transcript discovery, JSONL parsing & shell-command splitting
- **Job:** Locate Claude Code (`~/.claude/projects`), agy (`~/.gemini/antigravity-cli/brain`), and Codex (`~/.codex/sessions`) transcripts, parse their JSONL events/usage, and split shell commands into simple commands.
- **Implementations:**
  - A: `broadsword:scripts/chores/_transcript.py:29-400` — `simple_commands`, `strip`, `program`, `claude_trace`, `agy_members`, `codex_trace`.
  - B: `broadsword:scripts/chores/stale.py:61-650` — reimplements `_split_commands`, `_strip`, `analyze_shell`, `parse_claude`, `parse_agy`, `parse_codex`, `detect_provider`, `Resolver`.
  - C: `broadsword:scripts/chores/compaction.py:45-180` — reimplements `_rows`, `_claude_context`, `scan_codex`, `scan_claude`, `scan_agy` (imports `Resolver` from `stale.py`).
  - D: `broadsword:scripts/chores/cache_report.py:70-250+` — reimplements `_rows`, `_text`, `scan_agy`, `scan_claude`, `scan_codex` (imports `Resolver` from `stale.py`).
  - E: `broadsword:scripts/chores/repeats.py:27-160` — reimplements `_events`, `_codex`, `_claude`, `_split`, `_normalize`.
  - F: `broadsword:scripts/chores/_effort.py:65-120` — reimplements `_jsonl`, `_claude_effort`, `_agy_model`, `_codex_effort` and path globs (`BS_CLAUDE_PROJECTS`, `BS_AGY_BRAIN`, `BS_CODEX_SESSIONS`).
  - G: `broadsword:scripts/chores/_overhead.py:66-319` — reimplements `_events` (adds `.jsonl.zst` support!), `_claude`, `_codex`, `_agy`.
  - H: `broadsword:scripts/chores/_adoption.py:92-190` — reimplements `claude_event_commands`, `helium_step_commands` (plus `broadsword:bench/drift/clients.py:114-180` `parse_claude_stream` / `parse_codex_stream`).
- **How they differ:** Only G supports `.jsonl.zst` compressed Codex rollouts; A handles Claude subagents and agy swarm members, whereas B, C, D, F, G ignore subagents/swarm members; shell splitting in A handles heredocs, `case`, `$(...)`, and `bash -lc`, whereas B (`stale.py:66`) uses a simplified `shlex` fallback and E (`repeats.py:106`) keeps pipelines together with its own regexes. Every provider schema change (e.g., new Claude `api-request` or Codex `token_usage_record` fields) must be patched in 5-8 files.
- **Pros/cons:** A already has the strongest shell parser and swarm/subagent traversal; B has the cleanest `Resolver`; G has `.zst` decompression; having 8 parsers causes drift in token accounting and tool-call extraction.
- **Recommended winner and why:** Consolidate transcript discovery (`Resolver`), `.jsonl`/`.jsonl.zst` event streaming, normalized per-provider event iterators, and shell splitting into `scripts/chores/_transcript.py`, having B-H consume normalized event streams instead of re-parsing raw JSONL and globs.
- **Migration effort:** M — refactor `_transcript.py` to expose shared `Resolver`, `iter_events` (with `.zst`), and `simple_commands`, then migrate the 7 consumer modules.
- **Risk:** medium — transcript analytics tests (`test_transcript.py`, `test_stale.py`, `test_compaction.py`, `test_cache_report.py`, `test_overhead.py`, `test_repeats.py`, `test_stage12.py`) give strong regression protection.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D07: Native SDK receipt verification & `native/manifest.toml` parsing (plus drifted Forge mirrors)
- **Job:** Parse `native/manifest.toml`, locate `BROADSWORD_SDK_PREFIX`, and verify installed/staged Linux native SDK directories and their receipts (`build-receipt.json`, `.broadsword-native.json`, `.broadsword-linux-stage.json`) and C-ABI bridge seals (`.broadsword-bridge.json`).
- **Implementations:**
  - A: `broadsword:scripts/native_deps.py:1-2843` (`verify_manifest`, `_verify_source_build_receipt`, `_receipt_matches`, `sdk_prefix_root`) — mirrored in Forge at `scripts/native_deps.py` (2,869 lines — **drifted**) along with `broadsword:native/manifest.toml` (651 lines) vs Forge `native/manifest.toml` (616 lines — **drifted**, Embree removed in Forge).
  - B: `broadsword:native/build/sdk_identity.py:15-165` (`installed_files`, `verify`, `check_manifest`) — verifies `mode`, `size`, `sha256`, `sources`, `patches`.
  - C: `broadsword:scripts/stage_linux_native.py:137-300+` (`default_sdk_root`, `load_packages`, `plan_linux`) — writes `.broadsword-linux-stage.json` + hardlinks `build-receipt.json` rather than writing `.broadsword-native.json`.
  - D: `broadsword:scripts/bootstrap.py:100-198` (`_linux_receipt_issue`) — 100-line compatibility verifier bridging `.broadsword-native.json`, `.broadsword-linux-stage.json`, and `build-receipt.json`.
  - E: `broadsword:scripts/linux_notices.py:106-245` (`load_manifest_targets`, `_receipt_files`) and `broadsword:scripts/linux_smoke.py:153-200` (`default_sdk_root`, `LinuxPackageSpec`) — both independently re-parse `native/manifest.toml` and `BROADSWORD_SDK_PREFIX`.
  - F: `broadsword:crates/broadsword-ui/src/sdk.rs:29-70, 171-220` (`check`, `inventory`) + `broadsword:crates/broadsword/src/config.rs:146-175` (`native_defaults_from_manifest` — hand-rolled line parser for `native/manifest.toml`).
- **How they differ:** Two competing staging receipt formats coexist (`.broadsword-native.json` vs `.broadsword-linux-stage.json`), forcing `bootstrap.py` and `broadsword-ui/src/sdk.rs` to check both. `sdk.rs:29-70` validates only file `size` (not `sha256` or `mode`), whereas `sdk_identity.py` checks full `sha256` + `mode` + `sources`. `stage_linux_native.py:137-148` rejects relative paths and `..` in `BROADSWORD_SDK_PREFIX`, whereas `native_deps.py:203-208` and `linux_smoke.py:153-161` accept any string. Meanwhile the Broadsword and Forge copies of `scripts/native_deps.py` and `native/manifest.toml` have already diverged (26 lines and 35 lines respectively).
- **Pros/cons:** `native_deps.py` is the canonical manifest schema validator; `sdk_identity.py` is the canonical offline build-receipt verifier; maintaining 6 manifest/receipt readers plus a drifted Forge mirror causes brittle compatibility bridges like `bootstrap.py:100-198`.
- **Recommended winner and why:** Standardize manifest reading and `BROADSWORD_SDK_PREFIX` validation in `scripts/native_deps.py` (with `stage_linux_native.py`, `linux_notices.py`, `linux_smoke.py`, and `bootstrap.py` importing it), have `stage_linux_native.py` emit `.broadsword-native.json` (retiring `.broadsword-linux-stage.json`), keep `sdk_identity.py` for build-time receipt verification, and keep `broadsword` Rust's lightweight `config.rs`/`sdk.rs` readers explicitly scoped (adding SHA-256 check or delegating if needed). Resync or eliminate the Forge mirror of `native_deps.py`/`manifest.toml`.
- **Migration effort:** L — touches staging format, `bootstrap.py`, `broadsword-ui`, `linux_notices.py`, `linux_smoke.py`, and Forge mirror sync.
- **Risk:** high — breaking SDK staging or receipt validation halts native tests across both repos.
- **Crosses slice boundaries:** yes — `scripts/native_deps.py` and `native/manifest.toml` are mirrored in Forge and consumed by Forge build scripts.
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` lines 28 & 204 (explicitly documents Embree 4.5.0 removed from Forge's `native/manifest.toml` in `3ea413e6` while retained in Broadsword root's `native/manifest.toml`, `native_embree_dir`, and `build-embree.sh`).

### D08: SPDX / Zero-GPL license policy & allow-list validation
- **Job:** Parse SPDX license expressions and enforce the project's Zero-GPL / dynamic-only LGPL supply-chain rule.
- **Implementations:**
  - A: `broadsword:scripts/native_deps.py:45-95, 250-305` — `PERMISSIVE_LICENSES`, `LGPL_LICENSES`, `_is_permissive_license_expr`, `validate_license_and_linkage`.
  - B: `broadsword:scripts/check_licenses.py:41-170` — `PERMISSIVE_SPDX`, `FORBIDDEN_LICENSE_TOKENS`, `_split_top_level`, `is_spdx_zero_gpl`.
  - C: `broadsword:scripts/linux_notices.py:67, 144-205` — `KNOWN_EXCEPTIONS`, `license_terms`, `classify_license` (strips parens, adds `WITH` exceptions, delegates single terms to `native_deps`).
  - D: `broadsword:scripts/tech_acq.py:144-205` — `find_forbidden_license_tokens`, `classify_license_bucket`, `_extract_clean_spdx` (denylist-only token matcher).
- **How they differ:** The allow-lists disagree (`check_licenses.py` allows `CC0-1.0`, `CDLA-Permissive-2.0`, `MIT-0`, `NCSA`, `Unicode-3.0`, `Unlicense`, `Apache-2.0 WITH LLVM-exception`; `native_deps.py` uses `Apache-2.0-with-LLVM-exception` and allows `curl`, `FTL`, `FIPL-1.0`, `HPND`, `TOST-1.0`, `MPL-1.1`, `Python-2.0`, `blessing`). Critically, `native_deps.py:258-265` splits on `AND`/`OR` flatly without parentheses and checks `all(tok in PERMISSIVE_LICENSES)`, which **rejects** valid dual-licensed expressions like `MIT OR GPL-2.0`, whereas `check_licenses.py:120-165` properly parses parentheses and accepts any permissive `OR` branch; D (`tech_acq.py`) uses a denylist rather than an allow-list.
- **Pros/cons:** B has the only proper parenthesized SPDX boolean evaluator; A handles dynamic-LGPL linkage constraints; C adds `WITH` exception validation; keeping four copies risks a license gate hole or inconsistent accept/reject verdicts.
- **Recommended winner and why:** Combine B's parenthesized SPDX evaluator with A's linkage rules and C's `WITH` exception allow-list into one shared Python SPDX policy module imported by all four scripts (and mirrored/shared with Forge).
- **Migration effort:** M — extract shared SPDX evaluator + unified allow-list, update `native_deps.py`, `check_licenses.py`, `linux_notices.py`, `tech_acq.py`, and their test suites.
- **Risk:** high — licensing/Zero-GPL compliance is a hard project invariant (AGENTS.md).
- **Crosses slice boundaries:** yes — `scripts/native_deps.py` is mirrored in Forge.
- **Replacement-plan overlap:** none.

### D09: Storage audit & scratch/build cleanup
- **Job:** Audit disk usage, enforce the 20 GB disk floor, classify disposable vs protected `scratch/` and `build/` paths, and clean stale artifacts safely.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/cleanup.rs` — `broadsword cleanup` / `watch`: age-based scratch sweep, 50 MB log cap, `cargo sweep --time N`, lists `~/.cache/bs-target-*`.
  - B: `broadsword:scripts/housekeeping.py:1-1742` — `audit` (logical + allocated disk bytes) and `clean` (`--dry-run`/`--apply`) with its own `PROTECTED_ROOT_NAMES`, `PROTECTED_SCRATCH_NAMES`, `DISPOSABLE_SCRATCH_DIR_PREFIXES`, `CLEANABLE_BUILD_SUBDIRS`, and `MIN_DISK_FLOOR_GB = 20.0`.
  - C: `broadsword:scripts/chores/scratch.py:16-267` — `scratch_clean` read-only inventory with hardcoded wave-3 `_GROUPS` (`S1`-`S9`, `L1`-`L5`, `A1`-`A11`), its own `_protected()` list, and its own `state/build.lock` PID check.
  - D: `broadsword:scripts/cold_move.py` — cold build-cache / evidence archival & external-drive mover with its own disk-free check and classification rules.
- **How they differ:** Protected-path lists diverge across B and C (for example, `housekeeping.py:88-99` protects `stage4_*.md`, `broadsword_workloads_for_ll*`, `3d image test`, whereas `chores/scratch.py:169-175` protects `scratch/render_evidence_v4`, `scratch/render_evidence_v5`, `projects/foundation`, `projects/render`, `projects/crash-sim`, and `scratch/dispatch-(39|40|41|42|h05|l04)`). A knows nothing of B/C's protected scratch names except age.
- **Pros/cons:** A is fast, compiled, and integrated with Broadsword's disk guard; B has thorough NTFS/POSIX allocated-byte accounting and fail-closed dry-run cleanup; C is a hardcoded historical wave-3 snapshot inventory (`a02check`, `dispatch-39..42`, `qadd.ps1`) that goes stale quickly.
- **Recommended winner and why:** Keep A for automated runtime disk-floor sweeps and D for external-drive cold moves, consolidate B and C into one policy-driven inventory/cleanup tool with a single shared protected-path list (retiring C's hardcoded wave-3 directory names).
- **Migration effort:** M — extract shared protected/disposable rules, migrate `chores/scratch.py` to delegate to `housekeeping.py audit`.
- **Risk:** medium — cleanup scripts delete files; any protected-path mistake risks losing evidence or venvs.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D10: Rust error handling (`Error` enum vs `Result<_, String>` / `&'static str`)
- **Job:** Propagate typed errors cleanly across `crates/broadsword` and `crates/broadsword-ui`.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/error.rs:58-174` — typed `Error` enum (`Io`, `Git`, `Config`, `LockBusy`, `Refused`, `Sys`, `Protocol`, `Input`) and `Result<T>`, used in only 6 modules (`config.rs`, `tools.rs`, `scrub.rs`, `wtgit.rs`, `tools/handlers.rs`, `git.rs`).
  - B: 29 modules across `broadsword:crates/broadsword/src/` (100+ functions: `sys.rs` [20], `sys/linux_memory.rs` [8], `job/teststep.rs` [8], `buildsrc.rs` [7], `json.rs` [7], `lock.rs` [6], `affected.rs` [5], `recover.rs` [5], `buildsrc/prepare_step.rs` [5], `task.rs` [4], `mcp.rs` [4], `worktree.rs` [4], `cargo_target.rs` [3], etc.) return raw `Result<T, String>`, bridged via `impl From<Error> for String` (`error.rs:170`).
  - C: `broadsword:crates/broadsword/src/deprule.rs:30-79` defines a standalone `DepRuleError`, and `broadsword:crates/broadsword-ui/src/` mixes `io::Result<T>` (`main.rs`, `http.rs`) with `Result<T, &'static str>` (`sdk.rs:29, 105`, `artifacts.rs:645`).
- **How they differ:** Half-completed migration: `error.rs` already defines variants (`LockBusy`, `Sys`, `Protocol`, `Io`) specifically intended for `lock.rs`, `sys.rs`, `json.rs`, and `mcp.rs`, yet those modules still return `Result<_, String>`, erasing structured error kinds and `std::error::Error::source()`.
- **Pros/cons:** A: structured, preserves `io::Error` source, consistent formatting, zero external deps; B: stringly-typed, forces `map_err(|e| format!(...))` everywhere and prevents callers from matching on `LockBusy` vs `Io` without substring matching; C: `DepRuleError` is fine as a domain sub-error if wrapped by `Error`.
- **Recommended winner and why:** Standardize on `crates/broadsword/src/error.rs::Error` across `crates/broadsword` (wrapping `DepRuleError` if exposed via CLI) and remove `impl From<Error> for String` once migration completes.
- **Migration effort:** L — mechanical signature updates across 29 modules in `crates/broadsword/src/` and their callers/tests.
- **Risk:** low — compiler-checked refactor; keep `Display` output unchanged where tests assert exact error text.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D11: `broadsword.toml` parsing & settings validation
- **Job:** Read and validate workspace settings from `broadsword.toml`.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/config.rs:106-530` — custom std-only `parse_flat` + `Config::from_text` validating every key, positive integer, relative path, and folder overlap.
  - B: `broadsword:clients/openai_mcp.py:161-168` — `toml_string` regex `^\s*name\s*=\s*"([^"]*)"`, silently returns default on `OSError` and mishandles escaped quotes.
  - C: `broadsword:clients/codex_coder.py:111-125` (`load_settings`), `broadsword:clients/openai_review.py:451-474` (`config_of`, `state_dir_of`, `daily_cap`), `broadsword:scripts/stale_claims.py:59-69` (`settings`), `broadsword:scripts/hotspots.py:53-65` (`load_settings`), `broadsword:scripts/housekeeping.py:406-440`, `broadsword:scripts/shadow_canary.py:209-215, 552`, `broadsword:scripts/native_deps.py` — seven separate `tomllib.loads` loaders with inconsistent type checks, error types, and missing-key behavior.
- **How they differ:** B silently falls back to defaults on unreadable `broadsword.toml` and cannot parse TOML escapes; `openai_review.py:458` accepts any non-empty string for `state_dir` without path-traversal validation, whereas `stale_claims.py:66` and `codex_coder.py:165` enforce relative containment.
- **Pros/cons:** A is canonical for Rust (zero deps); `tomllib` is stdlib in Python 3.11+ and strictly compliant, while B's regex is fragile and C repeats the same loader 7 times with inconsistent validation.
- **Recommended winner and why:** Keep A for Rust, and create one tiny shared Python config loader module (using `tomllib` + shared relative-path validation) imported by `scripts/` and `clients/`, replacing B's regex and C's 7 copies.
- **Migration effort:** S — extract ~50-line helper module and replace 8 call sites.
- **Risk:** low — stdlib `tomllib` is already used by 7 of the 8 Python callers.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D12: `.task`/`.rec`/`.entry` record parsing & board claim rules
- **Job:** Parse Broadsword's `key = value` state records (`state/tasks/*.task`, `state/jobs/*.rec`, `state/queue/*.entry`) and normalize/compare file & `#key` board claims.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/record.rs:66-135` (`esc`, `unesc`, `Record::parse`, `decode_list`) + `broadsword:crates/broadsword/src/task/claims.rs:10-115` (`KEY_CLAIM_FILES`, `normalize_claim`, `overlaps_with`).
  - B: `broadsword:clients/codex_coder.py:148-174, 243-290` (`unescape_record`, `read_task`, `KEY_CLAIM_FILES`, `normalize_claim` — duplicates Rust logic).
  - C: `broadsword:scripts/stale_claims.py:72-84` (`read_task` — partitions on `"="`, does not unescape `\n`/`\r`/`\\`, splits claims on literal `\\n`).
  - D: `broadsword:scripts/hotspots.py:114-169` (`read_task`, `claim_on`, `collide` — splits on `" = "`/`" ="`, does not unescape, implements its own claim-collision logic).
  - E: `broadsword:scripts/dev_metrics.py:61-67` (`fields` — splits on `" = "`, drops empty `" ="` lines, does not unescape).
- **How they differ:** A and B properly unescape `\\`, `\n`, `\r` and validate `KEY_CLAIM_FILES`; C, D, and E skip unescaping (breaking any field containing `\\` or escaped newlines); E drops empty values (`key =`); D's `claim_on` does not handle `*` whole-project claims or Windows case-folding the way `task/claims.rs::overlaps_with` does.
- **Pros/cons:** A is canonical for Rust; B is the only Python parser faithful to `record.rs` and `task/claims.rs`; C/D/E have subtle parsing bugs on escaped values and empty fields.
- **Recommended winner and why:** Keep A for Rust, and promote B's faithful `record.rs`/`claims.rs` Python implementation into one shared helper imported by `codex_coder.py`, `stale_claims.py`, `hotspots.py`, and `dev_metrics.py` (with cross-language parity tests).
- **Migration effort:** S — extract ~120 lines from `codex_coder.py` into a shared helper and switch 3 scripts.
- **Risk:** medium — `codex_coder.py` enforces security claim boundaries, so tests must keep exact refusal semantics.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D13: Secret-name scrubbing, `.env` parsing & text redaction
- **Job:** Identify secret environment variable names, parse `<root>/.env`, strip secrets from child process environments, and redact credentials/tokens from logs and diagnostics.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/scrub.rs:34-240` (`allowed_env_name`, `secret_name`, `find_pattern_spans`, `redact_patterns`, `RollingRedactor`) — covers 14 suffixes, 13 bare names, 3 allow-listed names (`SSH_AUTH_SOCK`, `GIT_AUTHOR_*`, `GIT_COMMITTER_*`), DB URL userinfo, Bearer, `sk-`, `ghp_`/`github_pat_`, `AKIA`/`ASIA`, `AIza`, `xox*`.
  - B: `broadsword:clients/openai_mcp.py:51-118, 287-305` (`KEY_PATTERN`, `redact`, `parse_env_text`, `secret_name`, `child_env`) — comments `# Same secret names as crates/broadsword/src/scrub.rs.` but only has 6 suffixes, 6 bare names, NO allow-list, and only redacts `sk-...` patterns.
  - C: `broadsword:clients/openai_review.py:130-146` (`codex_env`) — drops only `OPENAI_API_KEY` and exact `.env` values (does NOT drop other secret-named env vars like `GITHUB_TOKEN` or `AWS_SECRET_ACCESS_KEY`).
  - D: `broadsword:bench/cli_result.py:9-18` (`diagnostic`) — separate regex redactor for `bearer|basic`, `sk-`, and `api_key|token|password|secret|authorization|cookie|x-api-key` headers, replacing with lowercase `[redacted]`.
  - E: `broadsword:bench/drift/clients.py:37-45` (`child_env`) — wraps C and adds `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN`.
- **How they differ:** B has already drifted out of sync with A: it misses `_PRIVATE_KEY`, `_DATABASE_URL`, `_CONNECTION_STRING`, `_ACCESS_KEY_ID`, `_SECRET_ACCESS_KEY`, `AUTHORIZATION`, `AWS_*`, `GOOGLE_APPLICATION_CREDENTIALS`, and simultaneously over-drops `SSH_AUTH_SOCK` and `GIT_AUTHOR_*` because it lacks A's allow-list. B's text redactor misses GitHub/AWS/Slack/Bearer/DB-URL tokens, while D misses `.env` values and AWS/GitHub tokens.
- **Pros/cons:** A is comprehensive and battle-tested (`tests/scrub.rs`, `tests/secrets.rs`); B/C/D/E are fragmented and already show security drift.
- **Recommended winner and why:** Keep A as the canonical specification, and consolidate B, C, D, E onto one Python scrubbing/redaction module synced with `scrub.rs` (backed by a shared test vector table asserting parity with `scrub.rs`).
- **Migration effort:** M — extract shared Python `scrub` module, sync patterns/names/allow-list with `scrub.rs`, update `clients/` and `bench/`.
- **Risk:** high — security boundary; subtle mistakes can either leak credentials or break Codex/Claude sign-in env vars.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D14: Main-checkout root discovery (linked Git worktrees)
- **Job:** Resolve the main Broadsword checkout directory (which holds `state/`, `broadsword.toml`, and `projects/`) even when invoked from inside a linked Git worktree.
- **Implementations:**
  - A: `broadsword:crates/broadsword/src/config.rs:640-670` — `find_config_dir` + `main_checkout_root` (reads `.git` file `gitdir:` directly, walks 3 parents up; zero subprocesses).
  - B: `broadsword:clients/openai_mcp.py:141-158` — `find_main_root` (reimplements `.git` file `gitdir:` 3-parents-up in Python).
  - C: Nine independent `git rev-parse --path-format=absolute --git-common-dir` wrappers: `broadsword:scripts/review_costs.py:18-29`, `broadsword:scripts/dev_metrics.py:47-57`, `broadsword:scripts/baseline.py:107-116`, `broadsword:scripts/stale_claims.py:175-179`, `broadsword:scripts/hotspots.py:68-72`, `broadsword:scripts/stage_linux_native.py:150-163`, `broadsword:scripts/linux_smoke.py:164-179`, `broadsword:scripts/broadsword-ui.sh:11-15`, `broadsword:native/build/common.sh:292-300`.
  - D: `broadsword:crates/broadsword-ui/src/artifacts.rs:394-414` — `load_repos` via `git worktree list --porcelain -z`.
- **How they differ:** Failure behavior varies wildly: `review_costs.py`, `dev_metrics.py`, and `baseline.py` fail closed on git error; `hotspots.py:72` silently falls back to `Path.cwd()`; `linux_smoke.py:179` checks `common.name == ".git"` (failing on bare/custom gitdirs); A and B avoid spawning `git` entirely.
- **Pros/cons:** `git rev-parse --path-format=absolute --git-common-dir` handles arbitrary gitdir layouts cleanly; `.git` file parsing avoids spawning `git` (faster, works without git on PATH). Repeating the same 15-line function in 9 scripts causes inconsistent error handling.
- **Recommended winner and why:** Keep A in Rust and standardize Python scripts on one shared `find_main_root` helper (trying `.git` file resolution with `git rev-parse --git-common-dir` fallback and explicit fail-closed option).
- **Migration effort:** S — put `find_main_root` in one shared Python helper and replace 8 Python copies.
- **Risk:** low — trivial refactor, easily covered by existing worktree tests.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D15: Forge CI pin reading & root-to-Forge mirror verification
- **Job:** Read the pinned `Ryvexuz/forge` commit SHA from `.github/workflows/ci.yml` and verify that mirrored files match between Broadsword root and Forge.
- **Implementations:**
  - A: `broadsword:scripts/forge_pin_sync.py:51, 102-151` — `MIRRORS = ("native/manifest.toml", "docs/stage7/CAPABILITY_CONTRACT_SPEC.json")`, parses **every** `repository: Ryvexuz/forge` block in `ci.yml` and fails if Windows and Linux pins disagree.
  - B: `broadsword:scripts/chores/merge.py:61-106` — `_mirrors` uses a single `re.search(r"repository:\s*\S+/forge\s+ref:\s*['\"]?([0-9a-f]{40})", ...)` (only sees the **first** pin in `ci.yml`) and compares `("scripts/native_deps.py", "native/manifest.toml")`.
- **How they differ:** The two scripts actively disagree on which files are mirrored: A checks `CAPABILITY_CONTRACT_SPEC.json` but ignores `scripts/native_deps.py`; B checks `scripts/native_deps.py` but ignores `CAPABILITY_CONTRACT_SPEC.json`! Moreover, B misses pin skew between `python-scripts` (line 36) and `linux` (line 67) jobs in `.github/workflows/ci.yml`.
- **Pros/cons:** A has strict multi-pin parsing and safe atomic rewriting; B catches `scripts/native_deps.py` drift that A misses.
- **Recommended winner and why:** Standardize on `scripts/forge_pin_sync.py` with the complete mirror list (`native/manifest.toml`, `scripts/native_deps.py`, `docs/stage7/CAPABILITY_CONTRACT_SPEC.json`), and have `scripts/chores/merge.py::_mirrors` call it.
- **Migration effort:** S — add `scripts/native_deps.py` to `forge_pin_sync.MIRRORS` (or make it configurable) and import `read_pins` + mirror check in `merge.py`.
- **Risk:** medium — adding `scripts/native_deps.py` to `forge_pin_sync` will surface the existing 26-line drift until synced.
- **Crosses slice boundaries:** yes — validates mirrors against Forge (`projects/forge`).
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` lines 28 & 204 (Embree divergence in `native/manifest.toml`).

### D16: Python test-suite runner lists & CI discovery
- **Job:** Define and execute Broadsword's Python test suites across `broadsword test`, GitHub Actions CI, `check_suite`, and `verify_swarm`.
- **Implementations:**
  - A: `broadsword:broadsword.toml:51` (`python_tests = "broadsword: ..."`) — manually maintained list of 33 Python test scripts run by `crates/broadsword/src/job/python.rs`.
  - B: `broadsword:.github/workflows/ci.yml:45, 53, 103, 106` — runs `python -I -B -m unittest discover -s scripts` and `-s clients`.
  - C: `broadsword:scripts/chores/suite.py:39-44` — `_steps` runs `unittest discover -s scripts` and `-s clients`.
  - D: `broadsword:scripts/verify_swarm.py:330-460` — `default_lanes` runs a separate curated subset (`test_native_deps.py`, `test_forge_merge.py`, `test_housekeeping.py`, `test_dinnerbell.py`, `test_tech_acq.py`, `test_fresh_clone_check.py`, `clients/test_openai*.py`).
- **How they differ:** A has gone severely stale — it omits all ~28 `scripts/chores/test_*.py` tests, 11 newer `scripts/test_*.py` files (`test_bootstrap.py`, `test_capability_contract_spec.py`, `test_forge_pin_sync.py`, `test_generate_studio_command_matrix.py`, `test_linux_notices.py`, `test_linux_smoke.py`, `test_python_tools.py`, `test_review_costs.py`, `test_sdk_elf.py`, `test_sdk_identity.py`, `test_stage_linux_native.py`), `clients/test_codex_coder.py`, `clients/test_client_contract.py`, and 4 newer `bench/` tests. Meanwhile B and C run `scripts/` (including `scripts/chores/`) and `clients/`, but **skip `bench/` entirely** — AND B never runs `broadsword install`, causing `clients/test_openai_mcp.py::RootCase` to skip on every CI run.
- **Pros/cons:** `unittest discover` never drifts when new `test_*.py` files are added; hardcoded lists in `broadsword.toml` and `verify_swarm.py` silently drop new tests.
- **Recommended winner and why:** Standardize on `unittest discover` across `scripts`, `clients`, and `bench` (or a single small discovery driver invoked by `broadsword test`, `ci.yml`, `suite.py`, and `verify_swarm.py`), replacing the stale 33-file hardcoded list in `broadsword.toml`.
- **Migration effort:** S — add discovery support (or a `scripts/run_python_tests.py` entrypoint), update `broadsword.toml`, `ci.yml`, `suite.py`, and `verify_swarm.py`.
- **Risk:** medium — newly discovered `bench/` tests in CI may reveal environment assumptions (e.g., `BENCH_CWD` or `build/bin/broadsword`) that need fixing.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D17: OpenAI HTTP client, payload builder & reviewer prompt fencing
- **Job:** Build OpenAI Chat Completions / Responses API payloads, execute no-redirect HTTPS requests with bounded 429/5xx retries, and construct fenced diff-review prompts.
- **Implementations:**
  - A: `broadsword:clients/openai_mcp.py:623-696` — `_NoRedirect`, `_OPENER`, `chat_completion` (POST `/chat/completions`, retries 429/5xx, refuses redirects, redacts errors).
  - B: `broadsword:bench/reviewer/run_openai.py:89-135` — `responses_call` (copy-pasted HTTP/retry/redirect/401/timeout loop for `/responses`, calling `oc._OPENER`, `oc.retry_delay`, `oc.api_message`).
  - C: `broadsword:bench/reviewer/run_openai.py:72-86` (`build_payload`) vs `broadsword:bench/coder/openai_provider.py:112-124` (`build_payload`) — near-identical payload builders for `chat` and `responses`.
  - D: `broadsword:bench/reviewer/run.py:33-44` (`build_prompt` — cryptographic nonce fence `<<<BEGIN_UNTRUSTED_DIFF_{nonce}>>>` matching `SYSTEM` at line 21) vs `broadsword:bench/reviewer/run_openai.py:67-69` (`user_prompt`, also called by `broadsword:bench/reviewer/run_codex.py:88` — plain triple-backtick ```` ```diff ```` fence despite claiming `# Identical to run.py's prompt.`!).
- **How they differ:** A redacts the outgoing request payload via `redact_obj(payload)` (`openai_mcp.py:636`) and supports `before_retry`, whereas B (`run_openai.py:93`) sends `json.dumps(payload)` **without** `redact_obj`! Even worse, D is a live security/benchmark-comparability bug: `run_openai.py` and `run_codex.py` send `run.py`'s `SYSTEM` prompt (which instructs the model to treat text inside `<<<BEGIN_UNTRUSTED_DIFF_<id>>>>` as untrusted data) paired with `user_prompt()` which omits those boundaries entirely!
- **Pros/cons:** `clients/openai_mcp.py` already has the hardened HTTP loop (`redact_obj`, `before_retry`, richer 403/400/404 diagnostics); `bench/reviewer/run.py::build_prompt` has the hardened nonce fence.
- **Recommended winner and why:** Parameterize a single `_post_json` / `api_call` helper in `clients/openai_mcp.py` for both `/chat/completions` and `/responses` (and one shared `build_payload`), and delete `run_openai.py::user_prompt` in favor of `run_mod.build_prompt(case["brief"], diff)`.
- **Migration effort:** S — ~60 lines refactored across 3 files.
- **Risk:** high (if left unfixed: prompt-injection fence missing on OpenAI/Codex reviewer runs and unredacted payload on Responses API); low risk to migrate.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D18: GPT spend ledger parsing & model pricing tables
- **Job:** Parse daily GPT spend TSV ledgers (`<state_dir>/gpt-spend/<date>.tsv`), read `review/usage-log.jsonl`, and maintain per-model token pricing / cache-weight tables.
- **Implementations:**
  - A: `broadsword:clients/openai_review.py:552-571` (`ledger_totals`) vs `broadsword:scripts/usage_sum.py:29-48` (`sum_ledger`) — both parse `<state_dir>/gpt-spend/<date>.tsv`.
  - B: `broadsword:bench/models.json:1-19` (read by `clients/openai_review.py:482-498` and `bench/reviewer/run_openai.py:32-57`) vs `broadsword:scripts/chores/_rates.py:92-155` (`DEFAULT_RATES`) — two separate model pricing tables.
  - C: `broadsword:crates/broadsword-ui/src/data.rs:30-55` (`usage`), `broadsword:scripts/chores/_reports.py` (`ledger`), and `broadsword:scripts/chores/stale.py:534-547` (`_ledger_families`) — three independent readers of `review/usage-log.jsonl`.
- **How they differ:** In A, `openai_review.py:565` rejects negative `est_usd`, exact-matches `PLAN_LABELS`, and counts unknown/missing labels against the credit cap, whereas `usage_sum.py:21-43` prefix-matches `codex-plan`/`api-credits`, rejects unknown labels with `ValueError`, and does not reject negative `est_usd`. In B, `bench/models.json` lists GPT-6.2-sol ($2/$10), GPT-6.1-terra ($1/$5), GPT-5.6-sol ($4/$20), whereas `_rates.py:101-106` marks `gpt-6.2-sol`, `gpt-6.1-terra`, and `gpt-5.6-sol` as `verified=False` ("No confirmed per-token rate ... none in this repository")!
- **Pros/cons:** `openai_review.py` has fail-closed cap semantics; `usage_sum.py` has per-`call_type` breakdown; `_rates.py` tracks cache-read/write weights that `models.json` only mentions in `price_source` prose.
- **Recommended winner and why:** Share one spend-TSV row parser between `openai_review.py` and `usage_sum.py` (rejecting negative/NaN USD in both), and unify model pricing metadata so `_rates.py` reads verified GPT prices from `bench/models.json` instead of claiming they are absent from the repository.
- **Migration effort:** S — extract shared TSV parser, wire `_rates.py` to reconcile with `bench/models.json`.
- **Risk:** medium — changing pricing/rates affects historical scoreboard outputs and daily spend cap sums.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

### D19: Safe relative-path / symlink-ancestor checks & atomic file writes
- **Job:** Validate root-relative paths (rejecting `..`, absolute paths, drive prefixes, control chars, and symlink/junction ancestors) and write files atomically without partial reads or temp-file collisions.
- **Implementations:**
  - A (Rust path checks): `broadsword:crates/broadsword/src/config.rs:344-365` (`inside_root`) AND `broadsword:crates/broadsword/src/config.rs:514-530` (`check_relative_path`) — two distinct relative-path validators inside the same file.
  - B (Python path/symlink checks): `broadsword:scripts/native_deps.py:211-230` (`validate_relative_path` + `_assert_no_symlink_ancestors`), re-implemented in `broadsword:scripts/linux_notices.py:133-138, 195-245`, `broadsword:scripts/forge_pin_sync.py:194-248`, `broadsword:scripts/stage_linux_native.py:166-171`, `broadsword:scripts/linux_smoke.py:182-190`, `broadsword:scripts/stale_claims.py:44-56` (`inside`), `broadsword:clients/codex_coder.py:128-146` (`rel_parts`, `is_link`).
  - C (Atomic writes): Rust has `broadsword:crates/broadsword/src/record.rs:133-147` (`sync_all` + `rename` with fixed `.tmp` suffix), `broadsword:crates/broadsword/src/buildsrc/mainbins.rs:316` (`write_atomic`), and `broadsword:crates/broadsword/src/install.rs:85-97` (rename-aside fallback). Python has 3 styles: `mkstemp` + `os.replace` (`scripts/forge_pin_sync.py:249-260`, `scripts/linux_notices.py:477-490`, `scripts/dinnerbell.py:126-135`), PID-only `.tmp` + `os.replace` (`clients/openai_review.py:657, 829`, `clients/codex_coder.py:823`, `scripts/hotspots.py:297`, `scripts/shadow_canary.py:504`), and `os.link` never-overwrite (`scripts/baseline.py:591`, `scripts/baseline_extras.py:236`, `scripts/chores/_cargo_target.py:85-96`).
- **How they differ:** `stage_linux_native.py:_safe_rel` and `linux_smoke.py:_validate_rel_path` do not reject Windows drive prefixes (`C:foo`) or Unicode line separators (`\u2028`/`\u2029`) that `native_deps.py` rejects; `linux_notices.py` and `forge_pin_sync.py` explicitly comment that they "mirror `native_deps._assert_no_symlink_ancestors`" rather than importing it. For atomic writes, only `openai_review.py:833` and `record.rs:144` call `fsync`/`sync_all` before rename, and PID-only temp names can collide if two threads write the same target concurrently.
- **Pros/cons:** `mkstemp` + `fsync` + `os.replace` (with cleanup on error) is thread-safe and crash-safe; `native_deps.py`'s path validator is the strictest and most tested.
- **Recommended winner and why:** Extract one small Python `fs_safety.py` helper (`validate_relative_path`, `assert_no_link_ancestors`, `atomic_write`, `atomic_create_exclusive`) for `scripts/` and `clients/`, and unify `config.rs`'s two path checks (`inside_root` and `check_relative_path`) into one helper.
- **Migration effort:** M — extract shared helper and replace 10+ local copies.
- **Risk:** medium — security-critical path/symlink checks; preserve every existing refusal test.
- **Crosses slice boundaries:** yes — `scripts/native_deps.py` is mirrored in Forge.
- **Replacement-plan overlap:** none.

### D20: Native integration suite floor inventory (`_NATIVE_FLOORS` vs `MINIMUM`)
- **Job:** Guard `projects/forge/native/integration_suites.json` against deleted, renamed, or weakened native test suites by checking minimum passed test floors.
- **Implementations:**
  - A: `broadsword:scripts/verify_swarm.py:254-296` — `_NATIVE_FLOORS` (11 suites, including `("path-tracer", "embree_adversarial"): 3`) + `_native_targets` validator.
  - B: `scripts/check_native_suites.py:12-46` (Forge repo) — `MINIMUM` (10 suites, Embree removed) + `inventory` validator.
- **How they differ:** Both parse the exact same `native/integration_suites.json` file with nearly identical validation logic, but A still requires `("path-tracer", "embree_adversarial"): 3` while Forge's `native/integration_suites.json` and `scripts/check_native_suites.py` removed Embree — causing `verify_swarm.py`'s `native-zero-skip` lane to fail against current Forge (`missing required native suites: [('path-tracer', 'embree_adversarial')]`)!
- **Pros/cons:** Keeping an independent floor table in Broadsword was meant to prevent silent weakening inside Forge, but duplicating it across two repos without sync immediately broke when Embree was retired in Forge.
- **Recommended winner and why:** Standardize on one floor-validation script (Forge's `scripts/check_native_suites.py` or a single synced policy table updated alongside `forge_pin_sync.py`), and remove the stale Embree requirement from `verify_swarm.py` once aligned with the Embree decision.
- **Migration effort:** S — align `_NATIVE_FLOORS` / delegate to `check_native_suites.py`.
- **Risk:** medium — ensure floor checks still fail closed if a suite is accidentally dropped.
- **Crosses slice boundaries:** yes — directly duplicates Forge's `scripts/check_native_suites.py`.
- **Replacement-plan overlap:** `REPLACEMENT-PLAN.md` lines 28 & 204 (Embree 4.5.0 removal in Forge `3ea413e6` vs retention in Broadsword root).

### D21: Process liveness, process-tree killing & Linux memory probes
- **Job:** Check whether a PID is still running, terminate a subprocess tree on timeout, and measure available Linux memory.
- **Implementations:**
  - A (PID liveness): `broadsword:scripts/chores/wait.py:92-138` (`_alive` + `_kernel32` — sets proper Win64 `HANDLE` `restype`/`argtypes` and detects Linux `Z`/`X` zombies via `/proc/<pid>/stat`) vs `broadsword:clients/openai_review.py:591-614` (`_pid_alive` — omits Win64 `OpenProcess.restype = HANDLE`, risking 64-bit handle truncation on Windows, and ignores Linux zombies!) vs `broadsword:scripts/chores/scratch.py:86-94` (POSIX-only `os.kill(pid, 0)`).
  - B (Process-tree kill): `broadsword:bench/coder/harness.py:67-75` (`kill_tree` — `taskkill /T /F` on Windows, `os.killpg(p.pid, signal.SIGKILL)` on POSIX) vs `broadsword:clients/openai_mcp.py:280-288` (`kill_tree` — `taskkill /T /F` on Windows, bare `proc.kill()` on POSIX, leaving grandchild processes alive!) vs `broadsword:crates/broadsword/src/job/child.rs` (Rust process-group / Windows Job Object).
  - C (Linux memory probes): `broadsword:crates/broadsword/src/sys/linux_memory.rs:1-170` + `sys.rs:492` (cgroup-aware `/proc/meminfo` reader) vs `broadsword:scripts/chores/locking.py:36-43` (`_available`), `broadsword:scripts/chores/_nvidia_watch.py:25` (regex on `/proc/meminfo`), and `broadsword:native/build/common.sh:260` (`free -m | awk`).
- **How they differ:** `openai_review.py::_pid_alive` has a latent Win64 ctypes handle-truncation bug that `wait.py::_kernel32` explicitly fixed (see `wait.py:127-128` comment!), and `openai_mcp.py::kill_tree` fails to kill child process trees on Linux/POSIX. Memory probes in Python/Bash ignore cgroup limits that `linux_memory.rs` handles.
- **Pros/cons:** `wait.py::_alive` and `harness.py::kill_tree` are the most correct Python implementations; `linux_memory.rs` is the most accurate Rust implementation.
- **Recommended winner and why:** Standardize Python PID liveness on `scripts/chores/wait.py::_alive`, process-tree termination on `os.killpg`/`taskkill /T /F` (`harness.py::kill_tree`, paired with `start_new_session=True`), and Linux memory reading in Python on one helper in `scripts/chores/_common.py` (keeping `linux_memory.rs` for Rust and `free -m` for Bash).
- **Migration effort:** S — extract shared process/memory helpers in Python and fix `openai_review.py::_pid_alive` and `openai_mcp.py::kill_tree`.
- **Risk:** medium — `killpg` requires `start_new_session=True` on spawn so the caller does not kill its own process group.
- **Crosses slice boundaries:** no.
- **Replacement-plan overlap:** none.

## Comments
Counts: C1 hack-normalizing: 4; C2 ignored/skipped tests without issue link: 10; C3 stale/misleading: 8.
Approximate number of TODO/FIXME/XXX/HACK markers in code comments in the slice: 0 (0 with issue links; the only substring matches are variable names like `todo` and a regex literal in `bench/reviewer/test_score_hard.py:247`).

### Comment findings
| # | Category C1/C2/C3 | file:line | Comment text (quoted, trimmed) | Why it could cause a shortcut / why stale | Recommendation: delete / rewrite / keep / add issue link |
|---|---|---|---|---|---|
| 1 | C1 | `broadsword:clients/openai_review.py:432-433` | `# TEMPORARY: Lazlo's cap on OpenAI CREDIT spend ... $20 a day on 2026-11-19, in this ONE named place until broadsword.toml has the key gpt_daily_cap_usd (follow-up once the toml is free to edit).` | Normalizes leaving a hardcoded spend limit in Python instead of wiring it into `broadsword.toml`, encouraging future hardcoded overrides. | rewrite (and add issue link or move key to `broadsword.toml`) |
| 2 | C1 | `broadsword:scripts/cold_move.py:10-11` | `These become required settings in broadsword.toml in a later task (which claims that file); until then they are flags.` | Defers config integration to an unlinked "later task", normalizing ad-hoc CLI flags instead of `broadsword.toml` settings. | add issue link |
| 3 | C1 | `broadsword:bench/drift/clients.py:3-6` | `PROVISIONAL: none of this has been run against a real CLI yet ... the board task nb-21 (agentic coders through codex and the Claude CLI) should replace these two classes once it merges.` | Normalizes unverified provisional client code; `clients/codex_coder.py` already landed without replacing it. | rewrite / add issue link |
| 4 | C1 | `broadsword:bench/drift/run.py:10` | `Both are PROVISIONAL (clients.py) and use plan quota, so --confirm-plan-run is required.` | Repeats the unlinked provisional status without tracking when/how it gets verified or replaced. | rewrite / add issue link |
| 5 | C2 | `broadsword:crates/broadsword/src/tools.rs:1259-1275` | `/// Round-trip through Python's own parser when python is installed (skipped silently otherwise).` | Runs `"python"` (not `"python3"`), so on Linux/Ubuntu CI without a `python` shim this test silently passes without asserting anything, with no issue link. | rewrite (try `python3` or fail when missing) / add issue link |
| 6 | C2 | `broadsword:crates/broadsword/tests/mcp.rs:343-351` | `eprintln!("SKIPPED: python not available; responses were validated with the crate's own parser only"); return;` | Same silent early-return pass when `"python"` is absent on Linux/CI; no issue link. | rewrite (try `python3` / fail closed) / add issue link |
| 7 | C2 | `broadsword:crates/broadsword/tests/jobs.rs:502-505` | `eprintln!("SKIPPED disk_guard_counts_the_job_reserve_exactly: it needs at least 4 GB free on the real disk and it has {real_free_gb} GB"); return;` | Silent early-return green pass when host disk < 4 GB; no issue link or test-harness ignore. | add issue link / rewrite (use test hook without real-disk gate) |
| 8 | C2 | `broadsword:crates/broadsword/tests/secrets.rs:377,465,543,547,626,709` | `say_skipped(..., "the volume holding ... gives files no 8.3 short names ..."); return;` / ``"`fsutil file setshortname` is not permitted here..."`` | 5 Windows NTFS 8.3 security tests silently return green on volumes without 8.3 names or admin rights, with no issue link. | add issue link |
| 9 | C2 | `broadsword:clients/test_openai_mcp.py:123-124` | `if not MAIN_EXE.is_file(): raise unittest.SkipTest(f"{MAIN_EXE} not installed: run \`broadsword install\` first")` | Skips the entire `RootCase` live-MCP integration suite on every CI run because `.github/workflows/ci.yml` never runs `broadsword install`; no issue link. | rewrite (run `broadsword install` in CI or locate built binary) / add issue link |
| 10 | C2 | `broadsword:clients/test_codex_coder.py:853-855` | `@unittest.skipUnless(os.environ.get("BSW_TEST_REAL_CODEX_CANARY") == "1", "opt-in (BSW_TEST_REAL_CODEX_CANARY=1): runs the REAL codex binary...")` | Real Codex sandbox boundary proof is permanently opt-in via env var with no issue link or scheduled verification. | add issue link |
| 11 | C2 | `broadsword:scripts/chores/test_stage12.py:196-197` | `if row is None: self.skipTest("no claude-sonnet ledger row available")` | Depends on local machine `review/feed/usage-log.jsonl` data and silently skips on CI/clean clones with no issue link. | rewrite (use committed fixture row) / add issue link |
| 12 | C2 | `broadsword:scripts/test_linux_notices.py:537-538` | `@unittest.skipUnless(any(SDK.glob(f"*/{ln.RECEIPT}")) if SDK.is_dir() else False, f"no staged Linux SDK receipts under {SDK}...")` | Real staged-SDK Zero-GPL check silently skips whenever SDKs aren't built (including CI), with no issue link. | add issue link |
| 13 | C2 | `broadsword:scripts/test_native_deps.py:629,667,702` | `@unittest.skipUnless(_HAS_ZSTD_SUPPORT, "requires Python 3.14+ compression.zstd, zstd CLI, or Windows bsdtar")` | 3 zstd/conda extraction & path-slip security tests silently skip on Python <3.14 without `zstd` CLI; no issue link. | add issue link |
| 14 | C2 | `broadsword:scripts/test_check_licenses.py:153`, `broadsword:scripts/test_forge_merge.py:263,601`, `broadsword:scripts/test_forge_pin_sync.py:113` | `@unittest.skipUnless(shutil.which("cargo") is not None, ...)` / `@unittest.skipUnless(HAS_GIT and HAS_CARGO, ...)` | Core supply-chain Zero-GPL, DAG, and pin-sync tests silently skip if `cargo` is missing from PATH, with no issue link. | add issue link |
| 15 | C3 | `broadsword:clients/openai_mcp.py:287` | `# Same secret names as crates/broadsword/src/scrub.rs.` | Stale & misleading: `scrub.rs:34-68` now has 8 extra suffixes, 7 extra bare names, and an explicit allow-list (`SSH_AUTH_SOCK`, `GIT_AUTHOR_*`, `GIT_COMMITTER_*`) missing here. | rewrite (after syncing code with `scrub.rs`) |
| 16 | C3 | `broadsword:bench/reviewer/run_openai.py:69` | `# Identical to run.py's prompt.` | Stale & misleading: `bench/reviewer/run.py:33-44` uses nonce-fenced `<<<BEGIN_UNTRUSTED_DIFF_{nonce}>>>` delimiters, whereas `run_openai.py:67-69` still uses ```` ```diff ```` fences. | delete (and call `run_mod.build_prompt`) |
| 17 | C3 | `broadsword:clients/openai_review.py:432` | `# TEMPORARY: Lazlo's cap on OpenAI CREDIT spend ... $20 a day on 2026-11-19...` | Contradicts line 436 (`GPT_DAILY_CAP_USD = 60.0`) until the reader parses line 434; misleading on a quick scan. | rewrite |
| 18 | C3 | `broadsword:clients/openai_review.py:437` | `# USD per million tokens, used only when bench/models.json lists NO price for any model (it holds none today). Deliberately high.` | Stale: `bench/models.json` now contains `price_usd_per_mtok` for all 14 models. | rewrite (remove "(it holds none today)") |
| 19 | C3 | `broadsword:crates/broadsword/src/git.rs:372` | `/// Unified git command builder (replaces both git.rs::git and wtgit.rs::run_with).` | Stale: `wtgit.rs::run_with` no longer exists, and `git.rs::git` still exists at line 567 as a private wrapper. | rewrite |
| 20 | C3 | `broadsword:scripts/forge_merge.py:4-5` | `When running cargo checks via affected --run or merge-batch --verify, invokes build/bin/broadsword.exe so builds share build/ and honor disk_floor_gb.` | Stale Windows-only path (`broadsword.exe`); code at line 545 uses `broadsword` on POSIX and `broadsword.exe` on Windows. | rewrite |
| 21 | C3 | `broadsword:scripts/housekeeping.py:18-19` & `broadsword:clients/openai_mcp.py:4` | `...without requiring recompilation of build/bin/broadsword.exe.` / `Spawns <main root>/build/bin/broadsword.exe mcp...` | Stale Windows-only executable name in dual-platform tools (code handles both `broadsword` and `broadsword.exe`). | rewrite |
| 22 | C3 | `broadsword:bench/coder/config.toml:2,4` | `# Paths are relative to the Broadsword root (the folder holding build/bin/broadsword.exe).` | Stale Windows-only assumption (`harness.py:32-33` strips `.exe` on Linux). | rewrite |

#### Suspicious-looking comments that should be KEPT
1. `broadsword:crates/broadsword-ui/src/data.rs:86-92` (`// Heuristic limit for HH:MM-only STATE.md entries: backward clock steps smaller than 6 hours are treated as out-of-order entries on the same day...`): Looks like a heuristic workaround, but explicitly documents an irreducible ambiguity in bare `HH:MM` log lines and explains why `date_inferred: true` is emitted so the UI never misleads the user.
2. `broadsword:crates/broadsword/src/wtgit.rs:355` (`/// NOT disabled, on purpose: the built-in drivers text, binary and union ... because they are code inside Git and run no program.`): Contains "disabled", but records a deliberate security-boundary design invariant explaining why configured external merge drivers are emptied while built-ins stay active.
3. `broadsword:crates/broadsword/src/lock.rs:28-31` (`// Unlock explicitly: closing only drops this handle, and a child being spawned by another thread holds a copy (sharing the lock) until it execs.`): Looks like an unnecessary workaround around `Drop`, but explains a real POSIX `fork`/`exec` FD-inheritance race verified by a dedicated regression test (`lock.rs:480`).

## Notes
- **Skipped trivial helpers:** Minor small helpers such as nearest-rank P90/percentile calculations (`scripts/chores/locks.py:17`, `scripts/chores/scores.py:959`, `scripts/chores/ppm_benchmark.py:109`), small duration string parsers (`scripts/chores/wait.py:66` vs `scripts/chores/scores.py:536`), and standalone `gh run list` calls (`broadsword-ui/src/data.rs:845` vs `scripts/chores/ci.py`) were noted during the audit but excluded from the numbered findings as low-impact or intentionally decoupled (zero-dep Rust UI vs Python chores).
- **Legitimate platform-gated skips not flagged as C2:** `scripts/` and `clients/` contain ~70 `@unittest.skipUnless`/`skipIf` decorators strictly guarding OS-specific kernel/filesystem features (Windows NTFS junctions, NTFS Alternate Data Streams, POSIX `flock`, Linux `/proc` fdinfo, unprivileged symlink permissions). Those are appropriate platform gates and were excluded from C2.
- **Cross-slice areas for other slices to inspect:**
  - Forge's `scripts/native_deps.py`, `native/manifest.toml`, and `scripts/check_native_suites.py` (all drifted relative to Broadsword root — see D07, D15, D20).
  - Forge's `core/foundation` (`sha256`, `json`) vs `broadsword:crates/broadsword/src/task.rs::sha256_hex` and `broadsword:crates/broadsword/src/json.rs` — these are intentionally separate because `crates/broadsword` is a standalone zero-external-dependency crate outside the Forge workspace (`AGENTS.md` / `REPLACEMENT-PLAN.md:28`), so they were not flagged as an actionable duplication.
  - Note also that `broadsword:scripts/test_python_tools.py` only exercises `pyproject.toml`'s single console script (`broadsword-move-check`); other `scripts/` and `scripts/chores/bin/*` entrypoints are not declared in `pyproject.toml`.
