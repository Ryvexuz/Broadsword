//! Typed, std-only error type for Broadsword harness operations.

use std::fmt;
use std::path::PathBuf;

pub type Result<T> = std::result::Result<T, Error>;

/// Input failures before dispatch. The CLI and MCP render the same field names.
#[derive(Debug, PartialEq)]
pub enum InputError {
    Missing {
        tool: &'static str,
        field: &'static str,
        kind: &'static str,
    },
    Unknown {
        tool: &'static str,
        field: String,
        accepted: Vec<&'static str>,
    },
    Duplicate(String),
    Invalid {
        field: &'static str,
        reason: String,
    },
    Syntax(&'static str),
}

impl fmt::Display for InputError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Missing { tool, field, kind } => {
                write!(
                    f,
                    "missing required argument `{field}` ({kind}) for tool `{tool}`"
                )
            }
            Self::Unknown {
                tool,
                field,
                accepted,
            } => {
                write!(f, "unknown argument `{field}` for tool `{tool}`; ")?;
                if accepted.is_empty() {
                    write!(f, "it takes no arguments")
                } else {
                    write!(f, "it accepts: {}", accepted.join(", "))
                }
            }
            Self::Duplicate(field) => write!(f, "argument `{field}` is given more than once"),
            Self::Invalid { field, reason } => write!(f, "argument `{field}` {reason}"),
            Self::Syntax(message) => f.write_str(message),
        }
    }
}

impl std::error::Error for InputError {}

#[derive(Debug)]
pub enum Error {
    Io {
        path: Option<PathBuf>,
        source: std::io::Error,
    },
    Git {
        args: Vec<String>,
        code: i32,
        stderr: String,
    },
    Config {
        key: Option<String>,
        detail: String,
    },
    LockBusy {
        lock: String,
        waited_s: u64,
    },
    Refused(String),
    Sys(String),
    Protocol(String),
    Input(InputError),
}

impl Error {
    pub fn io(path: impl Into<PathBuf>, source: std::io::Error) -> Self {
        Self::Io {
            path: Some(path.into()),
            source,
        }
    }

    pub fn io_cwd(source: std::io::Error) -> Self {
        Self::Io { path: None, source }
    }

    pub fn config(key: impl Into<String>, detail: impl Into<String>) -> Self {
        Self::Config {
            key: Some(key.into()),
            detail: detail.into(),
        }
    }

    pub fn config_msg(detail: impl Into<String>) -> Self {
        Self::Config {
            key: None,
            detail: detail.into(),
        }
    }

    pub fn git(args: &[&str], code: i32, stderr: impl Into<String>) -> Self {
        Self::Git {
            args: args.iter().map(|s| (*s).to_string()).collect(),
            code,
            stderr: stderr.into(),
        }
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Io {
                path: Some(path),
                source,
            } => write!(f, "{}: {source}", path.display()),
            Self::Io { path: None, source } => write!(f, "{source}"),
            Self::Git { args, code, stderr } => {
                if stderr.is_empty() {
                    write!(f, "git {} failed (exit {code})", args.join(" "))
                } else {
                    write!(f, "git {} failed (exit {code}): {stderr}", args.join(" "))
                }
            }
            Self::Config {
                key: Some(key),
                detail,
            } => {
                let starts_with_key = detail
                    .strip_prefix(key.as_str())
                    .is_some_and(|rest| rest.starts_with([':', '=', ' ']));
                if starts_with_key {
                    write!(f, "{detail}")
                } else {
                    write!(f, "{key}: {detail}")
                }
            }
            Self::Config { key: None, detail } => write!(f, "{detail}"),
            Self::LockBusy { lock, waited_s } => {
                write!(f, "{lock} busy (waited {waited_s}s)")
            }
            Self::Refused(msg) | Self::Sys(msg) | Self::Protocol(msg) => write!(f, "{msg}"),
            Self::Input(err) => err.fmt(f),
        }
    }
}

impl std::error::Error for Error {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Io { source, .. } => Some(source),
            Self::Input(err) => Some(err),
            _ => None,
        }
    }
}

impl From<std::io::Error> for Error {
    fn from(source: std::io::Error) -> Self {
        Self::Io { path: None, source }
    }
}

impl From<Error> for String {
    fn from(err: Error) -> Self {
        err.to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::error::Error as StdError;

    #[test]
    fn display_and_source_behave_cleanly() {
        let io_err = Error::io(
            "foo/bar",
            std::io::Error::new(std::io::ErrorKind::NotFound, "missing"),
        );
        assert!(io_err.to_string().contains("foo/bar"));
        assert!(io_err.source().is_some());

        let git_err = Error::git(&["status", "--porcelain"], 128, "not a git repository");
        let s = git_err.to_string();
        assert!(s.contains("git status --porcelain failed") && s.contains("not a git repository"));

        let cfg_k = Error::config("log_max_mb", "must be at least 1");
        assert_eq!(cfg_k.to_string(), "log_max_mb: must be at least 1");
        let cfg_eq = Error::config("flaky_tests_file", "flaky_tests_file = \"..\": bad");
        assert_eq!(cfg_eq.to_string(), "flaky_tests_file = \"..\": bad");

        let lock = Error::LockBusy {
            lock: "board.lock".into(),
            waited_s: 10,
        };
        assert_eq!(lock.to_string(), "board.lock busy (waited 10s)");
        assert_eq!(Error::Refused("no".into()).to_string(), "no");
        assert_eq!(Error::Sys("disk".into()).to_string(), "disk");
        assert_eq!(Error::Protocol("bad json".into()).to_string(), "bad json");
    }
}
