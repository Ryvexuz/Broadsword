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

/// Bounded concurrency permit held while an isolated sandbox root runs Cargo workloads.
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
pub const MCP_TOOL_COUNT: usize = 28;
const _: () = assert!(MCP_TOOL_COUNT > 0);

/// The path of a bin under test. A Broadsword job runs the tests from COPIED executables and points `CARGO_BIN_EXE_<bin>` at
/// a copied bin at run time, so another job's build into the shared build folder cannot swap the binary mid-run. The
/// compile-time `env!` path (the shared folder itself) is only the fallback, for a plain `cargo test`.
fn runtime_or(var: &str, compiled: &'static str, cell: &'static OnceLock<String>) -> &'static str {
    cell.get_or_init(|| {
        std::env::var(var)
            .ok()
            .filter(|v| !v.is_empty())
            .unwrap_or_else(|| compiled.to_string())
    })
}

/// The `broadsword` binary under test.
#[allow(dead_code)]
pub fn bin() -> &'static str {
    static B: OnceLock<String> = OnceLock::new();
    runtime_or(
        "CARGO_BIN_EXE_broadsword",
        env!("CARGO_BIN_EXE_broadsword"),
        &B,
    )
}

/// Keep automatic worktree targets inside the sandbox, using the actual toolchain.
#[allow(dead_code)]
pub fn worktree_cache(cmd: &mut std::process::Command, home: &std::path::Path) {
    cmd.env_remove("CARGO_TARGET_DIR")
        .env("HOME", home)
        .env("USERPROFILE", home);
    for (key, folder) in [("CARGO_HOME", ".cargo"), ("RUSTUP_HOME", ".rustup")] {
        if std::env::var_os(key).is_none() {
            cmd.env(key, std::env::home_dir().unwrap().join(folder));
        }
    }
}

/// Exercise real shared-output cleaning, locking and recovery through a filesystem
/// alias of the sandbox's managed build. No environment override or test hook.
#[allow(dead_code)]
pub fn share_worktree_target(root: &std::path::Path, worktree: &std::path::Path) {
    let build = root.join("build");
    let cache = root.join(".cache");
    std::fs::create_dir_all(&cache).unwrap();
    let alias = cache.join(broadsword::worktree::cargo_cache_name(worktree).unwrap());
    #[cfg(unix)]
    std::os::unix::fs::symlink(build, alias).unwrap();
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let output = std::process::Command::new("cmd")
            .arg("/C")
            .raw_arg(format!(
                r#"mklink /J "{}" "{}""#,
                alias.display(),
                build.display()
            ))
            .output()
            .unwrap();
        assert!(output.status.success(), "{output:?}");
    }
}

/// `config` without the key `missing`, for the "a required key is missing" tests. Panics if `Config::TEST_DEFAULTS` lacks it.
#[allow(dead_code)]
pub fn config_without(missing: &str) -> String {
    broadsword::config::Config::test_toml_without(missing)
}

/// The text of a test root's `broadsword.toml`: `Config::TEST_DEFAULTS` with `overrides` replacing the keys they name.
#[allow(dead_code)]
pub fn config(overrides: &[(&str, &str)]) -> String {
    broadsword::config::Config::test_toml_with(overrides)
}

/// Configurable ceiling multiplier for integration tests (`BROADSWORD_TEST_WAIT_CEILING_FACTOR`, default 5).
#[allow(dead_code)]
pub fn wait_ceiling_factor() -> u64 {
    std::env::var("BROADSWORD_TEST_WAIT_CEILING_FACTOR")
        .ok()
        .and_then(|v| v.parse::<u64>().ok())
        .filter(|&n| n >= 1)
        .unwrap_or(5)
}

/// Hard-kill only `pid` (leaving any orphaned child processes for recovery) and wait with a bounded
/// timeout until the killed process has actually exited (reaping `child` when provided) and is no
/// longer reported alive by `broadsword::sys::is_alive`.
#[allow(dead_code)]
pub fn kill_hard(pid: u32, mut child: Option<&mut std::process::Child>) {
    let start = broadsword::sys::start_time(pid);
    // Kill only the job controller to leave a real orphan for recovery.
    let status = if cfg!(windows) {
        std::process::Command::new("taskkill")
            .args(["/PID", &pid.to_string(), "/F"])
            .status()
    } else {
        std::process::Command::new("kill")
            .args(["-KILL", &pid.to_string()])
            .status()
    }
    .unwrap();
    assert!(status.success(), "failed to kill {pid}: {status}");

    let deadline = std::time::Instant::now() + std::time::Duration::from_secs(10);
    let has_child = child.is_some();
    let mut reaped = !has_child;
    loop {
        if !reaped {
            if let Some(c) = child.as_deref_mut() {
                if c.try_wait()
                    .unwrap_or_else(|e| panic!("failed to wait on killed pid {pid}: {e}"))
                    .is_some()
                {
                    reaped = true;
                }
            }
        }
        let gone = if start.is_some() {
            reaped && !broadsword::sys::is_alive(pid, start)
        } else if has_child {
            reaped
        } else {
            !broadsword::sys::is_alive(pid, None)
        };
        if gone {
            return;
        }
        assert!(
            std::time::Instant::now() < deadline,
            "timed out waiting for killed pid {pid} to exit (reaped={reaped}, state={:?}, start={start:?})",
            broadsword::sys::process_state(pid)
        );
        std::thread::sleep(std::time::Duration::from_millis(20));
    }
}
