//! Broadsword engineering, build/test orchestration, and verification harness.

use std::io::{ErrorKind, Read as _};
use std::process::ExitCode;

/// Build provenance stamped at compile time by `build.rs`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct BuildProvenance {
    pub version: &'static str,
    pub git_sha: &'static str,
    pub git_dirty: &'static str,
    pub built_at_utc: &'static str,
}

impl BuildProvenance {
    pub const CURRENT: Self = Self {
        version: env!("CARGO_PKG_VERSION"),
        git_sha: env!("BROADSWORD_GIT_SHA"),
        git_dirty: env!("BROADSWORD_GIT_DIRTY"),
        built_at_utc: env!("BROADSWORD_BUILD_TIMESTAMP"),
    };

    /// Present for bootstrap builds. Never print unchecked environment values.
    pub fn bootstrap_stamp(&self) -> Option<&'static str> {
        option_env!("BROADSWORD_BUILD_STAMP")
            .filter(|id| id.len() == 64 && id.bytes().all(|c| c.is_ascii_hexdigit()))
    }

    pub fn summary(&self) -> String {
        let mut summary = format!(
            "{} ({}, {}, built {})",
            self.version, self.git_sha, self.git_dirty, self.built_at_utc
        );
        if let Some(stamp) = self.bootstrap_stamp() {
            summary.push_str(" bootstrap=");
            summary.push_str(stamp);
        }
        summary
    }
}

pub fn build_provenance() -> BuildProvenance {
    BuildProvenance::CURRENT
}

/// Write formatted text, ignoring ONLY `ErrorKind::BrokenPipe` (closed reader such as `| head`).
/// Real output failures (disk full, permission errors, etc.) fail loudly instead of masking loss.
pub fn write_to<W: std::io::Write>(w: &mut W, label: &str, args: std::fmt::Arguments<'_>) {
    if let Err(e) = w.write_fmt(args) {
        if e.kind() != ErrorKind::BrokenPipe {
            panic!("failed writing to {label}: {e}");
        }
    }
}

/// Write formatted line, ignoring ONLY `ErrorKind::BrokenPipe`.
pub fn writeln_to<W: std::io::Write>(w: &mut W, label: &str, args: std::fmt::Arguments<'_>) {
    if let Err(e) = w.write_fmt(args).and_then(|_| w.write_all(b"\n")) {
        if e.kind() != ErrorKind::BrokenPipe {
            panic!("failed writing to {label}: {e}");
        }
    }
}

#[macro_export]
macro_rules! bs_println {
    () => {{ $crate::writeln_to(&mut std::io::stdout(), "stdout", format_args!("")) }};
    ($($a:tt)*) => {{ $crate::writeln_to(&mut std::io::stdout(), "stdout", format_args!($($a)*)) }};
}

#[macro_export]
macro_rules! bs_print {
    ($($a:tt)*) => {{ $crate::write_to(&mut std::io::stdout(), "stdout", format_args!($($a)*)) }};
}

#[macro_export]
macro_rules! bs_eprintln {
    () => {{ $crate::writeln_to(&mut std::io::stderr(), "stderr", format_args!("")) }};
    ($($a:tt)*) => {{ $crate::writeln_to(&mut std::io::stderr(), "stderr", format_args!($($a)*)) }};
}

#[macro_export]
macro_rules! bs_eprint {
    ($($a:tt)*) => {{ $crate::write_to(&mut std::io::stderr(), "stderr", format_args!($($a)*)) }};
}

macro_rules! println {
    ($($a:tt)*) => {{ $crate::bs_println!($($a)*) }};
}
macro_rules! print {
    ($($a:tt)*) => {{ $crate::bs_print!($($a)*) }};
}
macro_rules! eprintln {
    ($($a:tt)*) => {{ $crate::bs_eprintln!($($a)*) }};
}
macro_rules! eprint {
    ($($a:tt)*) => {{ $crate::bs_eprint!($($a)*) }};
}

pub mod affected;
pub mod buildsrc;
pub mod cleanup;
pub mod config;
pub mod deprule;
pub mod donecheck;
pub mod error;
pub mod flake;
pub mod git;
pub mod install;
pub mod job;
pub mod json;
pub mod lock;
pub mod mcp;
pub mod pause;
pub mod perfgate;
pub mod queue;
pub mod record;
pub mod recover;
pub mod reviewer;
pub mod scrub;
pub mod slot_gate;
pub mod sys;
pub mod task;
pub mod tools;
pub mod worktree;
pub mod wtgit;

/// `broadsword hook pre-tool`: Claude Code's PreToolUse hook.
fn cmd_hook(cfg: &config::Config) -> ExitCode {
    let mut input = String::new();
    if let Err(e) = std::io::stdin().read_to_string(&mut input) {
        eprintln!(
            "Broadsword hook DENIED this tool call: failed to read hook input from stdin ({e})."
        );
        return ExitCode::from(2);
    }
    if !pause::is_paused(&cfg.root) || pause::allowed_while_paused_with_config(cfg, &input) {
        return ExitCode::SUCCESS;
    }
    let reason = pause::read_pause(&cfg.root).unwrap_or_default();
    eprintln!(
        "Broadsword is PAUSED (low disk). Only read-only tools and `broadsword status|resume|cleanup` are allowed.\n{}",
        reason.trim_end()
    );
    ExitCode::from(2)
}

/// Fail-closed hook fallback when `broadsword.toml` cannot be loaded.
fn cmd_hook_without_config(error: &str) -> ExitCode {
    let mut input = String::new();
    if let Err(e) = std::io::stdin().read_to_string(&mut input) {
        eprintln!(
            "Broadsword hook DENIED this tool call: failed to read hook input from stdin ({e})."
        );
        return ExitCode::from(2);
    }
    if pause::read_only_call(&input) {
        return ExitCode::SUCCESS;
    }
    eprintln!(
        "Broadsword hook DENIED this tool call: broadsword.toml could not be loaded, so the pause state is unknown and only read-only tools are allowed.\nWhy: {error}\nFix broadsword.toml by hand (Write and Edit are denied until it loads) or run `broadsword status` to see the error."
    );
    ExitCode::from(2)
}

fn usage() -> ExitCode {
    eprint!("{}", tools::usage_text());
    ExitCode::from(64)
}

/// Thin CLI entrypoint invoked by `src/main.rs`.
pub fn run_cli() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.len() == 1 && args[0] == "mcp" {
        return mcp::run(config::load().ok().as_ref());
    }
    let cfg = match config::load() {
        Ok(c) => c,
        Err(e) => {
            let msg = e.to_string();
            eprintln!("broadsword: {msg}");
            if args == ["hook", "pre-tool"] {
                return cmd_hook_without_config(&msg);
            }
            return ExitCode::from(1);
        }
    };
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    if args == ["hook", "pre-tool"] {
        return cmd_hook(&cfg);
    }
    let (tool, inputs) = match tools::resolve_checked(&args) {
        Ok(call) => call,
        Err(e) => {
            if !args.is_empty() {
                eprintln!("broadsword: {e}");
            }
            return usage();
        }
    };
    (tool.handler)(&cfg, &inputs).unwrap_or_else(|e| {
        eprintln!("broadsword: {e}");
        ExitCode::from(1)
    })
}

#[cfg(test)]
mod lib_tests {
    use super::*;
    use std::io;

    struct FailWriter(io::ErrorKind);

    impl io::Write for FailWriter {
        fn write(&mut self, _buf: &[u8]) -> io::Result<usize> {
            Err(io::Error::new(self.0, "simulated error"))
        }
        fn flush(&mut self) -> io::Result<()> {
            Ok(())
        }
    }

    #[test]
    fn broken_pipe_is_suppressed_while_other_io_errors_fail_loudly() {
        let mut pipe = FailWriter(ErrorKind::BrokenPipe);
        writeln_to(&mut pipe, "stdout", format_args!("hello"));
        write_to(&mut pipe, "stderr", format_args!("world"));

        let res = std::panic::catch_unwind(|| {
            let mut full = FailWriter(ErrorKind::Other);
            writeln_to(&mut full, "stdout", format_args!("hello"));
        });
        assert!(res.is_err(), "non-BrokenPipe write error must fail loudly");
    }

    #[test]
    fn build_provenance_stamps_sha_dirty_flag_and_utc_timestamp() {
        let p = build_provenance();
        assert_eq!(p.version, env!("CARGO_PKG_VERSION"));
        assert!(
            p.git_sha == "unknown"
                || (p.git_sha.len() == 40 && p.git_sha.bytes().all(|b| b.is_ascii_hexdigit())),
            "unexpected git_sha: {}",
            p.git_sha
        );
        assert!(
            matches!(p.git_dirty, "clean" | "dirty" | "unknown"),
            "unexpected git_dirty: {}",
            p.git_dirty
        );
        assert!(
            p.built_at_utc.len() == 20 && p.built_at_utc.ends_with('Z'),
            "unexpected built_at_utc: {}",
            p.built_at_utc
        );
        assert!(p.summary().contains(p.git_sha));
    }
}
