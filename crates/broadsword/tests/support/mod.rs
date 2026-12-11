//! Shared by the integration tests (`mod support;`). Not a test target itself: cargo only runs `tests/*.rs`.

use std::sync::{Condvar, Mutex, OnceLock};

/// Maximum concurrent Cargo/Git sandbox roots per test binary so parallel test threads
/// do not exhaust Windows virtual commit when spawning nested `cargo` / `rustc` builds.
#[allow(dead_code)]
pub const MAX_CONCURRENT_SANDBOX_ROOTS: usize = 2;

struct SandboxGate {
    active: Mutex<usize>,
    cv: Condvar,
}

fn sandbox_gate() -> &'static SandboxGate {
    static GATE: OnceLock<SandboxGate> = OnceLock::new();
    GATE.get_or_init(|| SandboxGate {
        active: Mutex::new(0),
        cv: Condvar::new(),
    })
}

/// Bounded concurrency permit held while an isolated sandbox root runs Cargo/queue workloads.
#[allow(dead_code)]
pub struct SandboxPermit;

impl SandboxPermit {
    #[allow(dead_code)]
    pub fn acquire() -> Self {
        let gate = sandbox_gate();
        let mut active = gate.active.lock().unwrap_or_else(|e| e.into_inner());
        while *active >= MAX_CONCURRENT_SANDBOX_ROOTS {
            active = gate.cv.wait(active).unwrap_or_else(|e| e.into_inner());
        }
        *active += 1;
        Self
    }
}

impl Drop for SandboxPermit {
    fn drop(&mut self) {
        let gate = sandbox_gate();
        let mut active = gate.active.lock().unwrap_or_else(|e| e.into_inner());
        *active = active.saturating_sub(1);
        gate.cv.notify_one();
    }
}

/// The number of tools in `tools::TOOLS`; change it here when a tool is added or removed.
pub const MCP_TOOL_COUNT: usize = 33;
const _: () = assert!(MCP_TOOL_COUNT > 0);

/// The path of a bin under test. A Broadsword job runs the tests from COPIED executables and points `CARGO_BIN_EXE_<bin>` at
/// a copied bin at run time, so another job's build into the shared build folder cannot swap the binary mid-run. The
/// compile-time `env!` path (the shared folder itself) is only the fallback, for a plain `cargo test`.
fn runtime_or(var: &str, compiled: &'static str, cell: &'static OnceLock<String>) -> &'static str {
    cell.get_or_init(|| std::env::var(var).ok().filter(|v| !v.is_empty()).unwrap_or_else(|| compiled.to_string()))
}

/// The `broadsword` binary under test.
#[allow(dead_code)]
pub fn bin() -> &'static str {
    static B: OnceLock<String> = OnceLock::new();
    runtime_or("CARGO_BIN_EXE_broadsword", env!("CARGO_BIN_EXE_broadsword"), &B)
}

/// Every key of `broadsword.toml` with the value the tests use, as raw TOML (strings keep their quotes). A new required setting
/// is added HERE, once, and every test root gets it.
const BASE: &[(&str, &str)] = &[
    ("root", "\".\""),
    ("disk_floor_gb", "1"),
    ("cleanup_every_hours", "1"),
    ("scratch_max_age_hours", "24"),
    ("disk_check_every_seconds", "60"),
    ("log_max_mb", "50"),
    ("ram_warn_percent", "100"),
    ("cpu_warn_percent", "90"),
    ("alert_command", "\"\""),
    ("scratch_dir", "\"scratch\""),
    ("build_dir", "\"build\""),
    ("projects_dir", "\"projects\""),
    ("state_dir", "\"state\""),
    ("install_dir", "\"build/bin\""),
    ("mcp_call_timeout_seconds", "1800"),
    ("mcp_output_max_kb", "1024"),
    ("codex_coder_timeout_seconds", "1800"),
    ("checkpoint_ignored_max_mb", "50"),
    ("checkpoint_keep_last", "20"),
    ("max_resumes", "3"),
    ("job_disk_reserve_gb", "0"),
    ("job_disk_poll_seconds", "1"),
    ("task_lock_wait_seconds", "10"),
    ("task_archive_days", "30"),
    ("worktrees_dir", "\"worktrees\""),
    ("build_lock_wait_seconds", "10"),
    ("recover_lock_wait_seconds", "5"),
    ("sweep_older_than_days", "7"),
    ("redact_min_chars", "6"),
    ("reviewer_backend", "\"claude\""),
    ("reviewer_cli", "\"claude\""),
    ("reviewer_model_low", "\"haiku\""),
    ("reviewer_model_low_advisory", "\"off\""),
    ("reviewer_model_high", "\"opus\""),
    ("reviewer_model_high_fallback", "\"sonnet\""),
    // "off" so no test can reach a real GPT call by accident; a GPT-gate test sets it and points BROADSWORD_SHADOW_REVIEWER_SCRIPT at a fake
    ("reviewer_model_high_gpt", "\"off\""),
    ("reviewer_effort_high", "\"high\""),
    ("reviewer_timeout_seconds", "5"),
    ("reviewer_diff_max_kb", "200"),
    ("reviewer_brief_max_kb", "32"),
    ("reviewer_check_tail_kb", "8"),
    ("queue_lock_wait_seconds", "2"),
    ("reviewer_max_calls_per_entry", "3"),
    ("merge_train_max", "1"),
    ("merge_train_lanes", "1"),
    ("merge_train_wait_minutes", "20"),
    // one entry at a time unless a test sets it: the serial drain, exactly as before PARALLEL REVIEW
    ("review_parallel", "1"),
    ("perf_gate", "\"on\""),
    ("perf_runs", "2"),
    ("queue_per_project", "\"off\""),
    // off unless a test sets it: a failed main check is reported, nothing reverted, exactly as before queue_auto_revert
    ("queue_auto_revert", "\"off\""),
    ("queue_main_check_async", "\"off\""),
    ("main_full_check_every_minutes", "60"),
    // every project runs the full check before a merge unless a test sets it (needs queue_auto_revert on)
    ("merge_fast_tests", "\"\""),
    // no test project runs Python tests unless its test sets this (SCALING F9)
    ("python_tests", "\"\""),
    ("flaky_tests_file", "\"\""),
    ("bash_projects", "\"\""),
    ("python_parallel", "1"),
    ("done_check_timeout_seconds", "600"),
    ("done_check_tail_lines", "40"),
    // one after another unless a test sets it: the serial path keeps its streamed output and first-failure-stops order
    ("test_parallel_binaries", "1"),
    ("test_output_wait_seconds", "2"),
    ("hotspot_lines", "1500"),
    ("hotspot_window_hours", "48"),
    ("hotspot_wait_hours", "1"),
    ("hotspot_claims", "5"),
    ("hotspot_commits", "5"),
    ("stall_restart_lines", "3"),
    ("stall_restart_timeout_seconds", "60"),
    ("stale_claim_hours", "4"),
    ("auto_agent_timeout_minutes", "90"),
    ("auto_agent_min_gap_minutes", "150"),
    ("auto_agent_max_starts_per_day", "6"),
    ("ready_lint_args", "\"--max-lines 30 --max-bullets 8 --max-files 2 --max-done-lines 10 --min-hard-cases 2 --big-file-lines 1000\""),
    ("native_dir", "\"shared/native\""),
    ("native_manifest", "\"native/manifest.toml\""),
    ("native_ffmpeg_dir", "\"shared/native/ffmpeg-lgpl-9.1\""),
    ("native_ocio_dir", "\"shared/native/opencolorio-2.6.0\""),
    ("native_clap_dir", "\"shared/native/clap-1.2.11\""),
    ("native_lldb_dap_dir", "\"shared/native/lldb-dap-23.1.7\""),
    ("native_occt_dir", "\"shared/native/occt-8.0.2\""),
    ("native_proj_gdal_dir", "\"shared/native/proj-gdal-3.13.3\""),
    ("native_usd_fixtures_dir", "\"shared/native/openusd-fixtures\""),
    ("native_openusd_dir", "\"shared/native/openusd-26.08\""),
    ("native_oidn_dir", "\"shared/native/oidn-2.5.1\""),
    ("native_embree_dir", "\"shared/native/embree-4.5.0\""),
    ("shadow_reviewer", "\"off\""),
    ("shadow_reviewer_model", "\"gpt-5.6-sol\""),
    ("shadow_reviewer_timeout_seconds", "5"),
    ("max_agents", "50"),
    ("max_queued", "50"),
    ("queue_entry_read_wait_ms", "2000"),
];

/// `config` without the key `missing`, for the "a required key is missing" tests. Panics if `BASE` lacks it.
#[allow(dead_code)]
pub fn config_without(missing: &str) -> String {
    assert!(BASE.iter().any(|(b, _)| *b == missing), "unknown key `{missing}`");
    config(&[]).lines().filter(|l| l.split_once(" = ").is_none_or(|(k, _)| k != missing)).map(|l| format!("{l}\n")).collect()
}

/// The text of a test root's `broadsword.toml`: `BASE` with `overrides` (raw TOML values) replacing the keys they name. An
/// override naming a key `BASE` lacks panics, so a typo cannot silently add a setting nothing reads.
#[allow(dead_code)]
pub fn config(overrides: &[(&str, &str)]) -> String {
    for (k, _) in overrides {
        assert!(BASE.iter().any(|(b, _)| b == k), "test config override for unknown key `{k}`");
    }
    let mut s = String::new();
    for (k, v) in BASE {
        let v = overrides.iter().find(|(o, _)| o == k).map(|(_, v)| *v).unwrap_or(v);
        s.push_str(&format!("{k} = {v}\n"));
    }
    s
}

/// The `fake_claude` stand-in reviewer.
#[allow(dead_code)]
pub fn fake_claude() -> &'static str {
    static F: OnceLock<String> = OnceLock::new();
    runtime_or("CARGO_BIN_EXE_fake_claude", env!("CARGO_BIN_EXE_fake_claude"), &F)
}
