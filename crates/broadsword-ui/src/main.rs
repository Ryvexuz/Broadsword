//! Local, read-only workspace monitor with opt-in fixed Linux demos.
use broadsword::json::J;
use std::io::{self, Read, Write};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

macro_rules! object {
    ($($key:literal: $value:expr),* $(,)?) => {
        J::Obj(vec![$(($key.to_owned(), $value)),*])
    };
}

mod artifacts;
mod data;
mod http;
mod sdk;

fn s(value: impl ToString) -> J {
    J::Str(value.to_string())
}
fn n(value: u64) -> J {
    J::Num(value.to_string())
}
fn epoch(time: SystemTime) -> u64 {
    time.duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}
fn now() -> u64 {
    epoch(SystemTime::now())
}
fn mtime(path: &Path) -> J {
    path.metadata()
        .and_then(|m| m.modified())
        .map(|t| n(epoch(t)))
        .unwrap_or(J::Null)
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct FileStamp {
    len: u64,
    modified_ns: Option<u128>,
    modified_secs: Option<u64>,
    #[cfg(unix)]
    ctime: (i64, i64),
    #[cfg(unix)]
    ino: u64,
    #[cfg(unix)]
    dev: u64,
}

impl FileStamp {
    /// True once the file's mtime is safely past the filesystem timestamp granularity (racy-git guard),
    /// so a same-length edit within the same coarse kernel tick can never hit a stale cache entry.
    pub(crate) fn is_settled(&self) -> bool {
        let Some(mtime_ns) = self.modified_ns else {
            return false;
        };
        let now_ns = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        now_ns.saturating_sub(mtime_ns) >= 1_000_000_000
    }
}

pub(crate) fn file_stamp_meta(meta: &std::fs::Metadata) -> FileStamp {
    let modified = meta.modified().ok();
    let modified_ns = modified
        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
        .map(|d| d.as_nanos());
    let modified_secs = modified.map(epoch);
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        FileStamp {
            len: meta.len(),
            modified_ns,
            modified_secs,
            ctime: (meta.ctime(), meta.ctime_nsec()),
            ino: meta.ino(),
            dev: meta.dev(),
        }
    }
    #[cfg(not(unix))]
    {
        FileStamp {
            len: meta.len(),
            modified_ns,
            modified_secs,
        }
    }
}

pub(crate) fn file_stamp(path: &Path) -> Option<FileStamp> {
    std::fs::metadata(path).ok().map(|m| file_stamp_meta(&m))
}
fn field<'a>(v: &'a J, key: &str) -> &'a str {
    v.get(key).and_then(J::str).unwrap_or_default()
}
fn pick(v: &J, keys: &[&str]) -> J {
    J::Obj(
        keys.iter()
            .map(|&k| (k.to_owned(), v.get(k).cloned().unwrap_or(J::Null)))
            .collect(),
    )
}
fn home() -> PathBuf {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" })
        .map(PathBuf::from)
        .unwrap_or_default()
}

struct Output {
    code: Option<i32>,
    stdout: String,
    stderr: String,
}

fn capture(
    mut reader: impl Read + Send + 'static,
    limit: usize,
    wake: Arc<(Mutex<(usize, u64)>, Condvar)>,
) -> thread::JoinHandle<io::Result<String>> {
    thread::spawn(move || {
        let mut bytes = Vec::new();
        let res = (|| -> io::Result<String> {
            reader.by_ref().take(limit as u64).read_to_end(&mut bytes)?;
            if io::copy(&mut reader, &mut io::sink())? > 0 {
                bytes.extend_from_slice(b"\n[output truncated]");
            }
            Ok(String::from_utf8_lossy(&bytes).into_owned())
        })();
        {
            let mut st = wake.0.lock().unwrap_or_else(|e| e.into_inner());
            st.0 = st.0.saturating_sub(1);
            st.1 = st.1.wrapping_add(1);
        }
        wake.1.notify_one();
        res
    })
}

fn run(cmd: &mut Command, seconds: u64, limit: usize, input: Option<&str>) -> io::Result<Output> {
    let mut child = cmd
        .stdin(if input.is_some() {
            Stdio::piped()
        } else {
            Stdio::null()
        })
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    if let Some(script) = input {
        if let Err(e) = child.stdin.take().unwrap().write_all(script.as_bytes()) {
            let _ = child.kill();
            let _ = child.wait();
            return Err(e);
        }
    }
    let wake = Arc::new((Mutex::new((2usize, 0u64)), Condvar::new()));
    let out = capture(child.stdout.take().unwrap(), limit, Arc::clone(&wake));
    let err = capture(child.stderr.take().unwrap(), limit, Arc::clone(&wake));
    let start = Instant::now();
    let timeout = Duration::from_secs(seconds);
    let mut seen_gen = 0u64;
    let mut eof_short_polls: u8 = 0;
    loop {
        if let Some(exit) = child.try_wait()? {
            return Ok(Output {
                code: exit.code(),
                stdout: out
                    .join()
                    .map_err(|_| io::Error::other("stdout reader"))??,
                stderr: err
                    .join()
                    .map_err(|_| io::Error::other("stderr reader"))??,
            });
        }
        let elapsed = start.elapsed();
        if elapsed > timeout {
            let _ = child.kill();
            let _ = child.wait();
            return Err(io::Error::new(io::ErrorKind::TimedOut, "command timed out"));
        }
        let remaining = timeout
            .saturating_sub(elapsed)
            .max(Duration::from_millis(1));
        let st = wake.0.lock().unwrap_or_else(|e| e.into_inner());
        if st.1 != seen_gen {
            seen_gen = st.1;
            continue;
        }
        let step = if st.0 == 0 && eof_short_polls < 4 {
            eof_short_polls += 1;
            Duration::from_millis(1)
        } else if st.0 == 0 {
            Duration::from_millis(15)
        } else {
            Duration::from_millis(50)
        };
        let (guard, _) = wake
            .1
            .wait_timeout(st, step.min(remaining))
            .unwrap_or_else(|e| e.into_inner());
        seen_gen = guard.1;
    }
}

fn token() -> io::Result<String> {
    let mut bytes = [0; 32];
    #[cfg(unix)]
    std::fs::File::open("/dev/urandom")?.read_exact(&mut bytes)?;
    #[cfg(windows)]
    {
        #[link(name = "bcrypt")]
        extern "system" {
            fn BCryptGenRandom(
                handle: *mut std::ffi::c_void,
                buffer: *mut u8,
                len: u32,
                flags: u32,
            ) -> i32;
        }
        // SAFETY: system-preferred RNG (flag 2), no provider handle, writable buffer of len bytes.
        let status = unsafe {
            BCryptGenRandom(
                std::ptr::null_mut(),
                bytes.as_mut_ptr(),
                bytes.len() as u32,
                2,
            )
        };
        if status < 0 {
            return Err(io::Error::other("system RNG unavailable"));
        }
    }
    #[cfg(not(any(unix, windows)))]
    compile_error!("No OS randomness implementation for this host");
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

/// Compares secrets without an early exit on the first differing byte.
fn same_secret(given: &[u8], expected: &[u8]) -> bool {
    if given.len() != expected.len() {
        return false;
    }
    let diff = given
        .iter()
        .zip(expected)
        .fold(0u8, |acc, (a, b)| std::hint::black_box(acc) | (a ^ b));
    std::hint::black_box(diff) == 0
}

/// Browser commands for the one-time launch URL. Only this URL reaches a
/// process command line; the session token never does.
fn browser_commands(launch_url: &str) -> [Command; 2] {
    let mut firefox = Command::new("firefox");
    firefox.args(["--new-window", launch_url]);
    let mut fallback = Command::new(if cfg!(windows) {
        "explorer.exe"
    } else {
        "xdg-open"
    });
    fallback.arg(launch_url);
    [firefox, fallback]
}

fn open_window(launch_url: &str) -> io::Result<()> {
    let [mut firefox, mut fallback] = browser_commands(launch_url);
    let mut firefox = firefox.spawn();
    if let Ok(child) = &mut firefox {
        // A running Firefox instance accepts the request and exits immediately.
        thread::sleep(Duration::from_millis(600));
        match child.try_wait()? {
            None => {
                thread::spawn(move || {
                    let _ = firefox.unwrap().wait();
                });
                return Ok(());
            }
            Some(status) if status.success() => return Ok(()),
            _ => {}
        }
    }
    let status = fallback.status()?;
    if status.success() {
        Ok(())
    } else {
        Err(io::Error::other("browser failed to open"))
    }
}

fn main() -> io::Result<()> {
    let mut root = std::env::current_dir()?;
    let mut open = true;
    let mut args = std::env::args_os().skip(1);
    while let Some(arg) = args.next() {
        if arg == "--root" {
            root = PathBuf::from(
                args.next()
                    .ok_or_else(|| io::Error::other("missing root directory"))?,
            );
        } else if arg == "--no-open" {
            open = false;
        } else {
            return Err(io::Error::other(
                "usage: broadsword-ui [--root DIR] [--no-open]",
            ));
        }
    }
    let root = root.canonicalize()?;
    if !root.join("broadsword.toml").is_file() {
        return Err(io::Error::other(
            "run from the Broadsword checkout or use --root DIR",
        ));
    }
    let listener = TcpListener::bind(("127.0.0.1", 0))?;
    let key = token()?;
    let code = token()?;
    let url = format!("http://{}/launch/{}", listener.local_addr()?, code);
    let ci = Arc::new(Mutex::new(J::Null));
    let cache = Arc::clone(&ci);
    thread::spawn(move || loop {
        let result = data::ci();
        *cache.lock().unwrap() = result;
        thread::sleep(Duration::from_secs(120));
    });
    if open {
        if let Err(e) = open_window(&url) {
            eprintln!("{e}. Open this one-time launch link manually:\n{url}");
        }
    } else {
        println!("{url}");
    }
    http::serve(listener, root, key, code, ci, open)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn browser_argv_carries_only_the_launch_code() {
        let (key, code) = (token().unwrap(), token().unwrap());
        let url = format!("http://127.0.0.1:1/launch/{code}");
        for cmd in browser_commands(&url) {
            let argv: Vec<String> = std::iter::once(cmd.get_program())
                .chain(cmd.get_args())
                .map(|a| a.to_string_lossy().into_owned())
                .collect();
            assert!(argv.iter().all(|a| !a.contains(&key)), "{argv:?}");
            assert_eq!(argv.last().unwrap(), &url);
        }
    }

    #[test]
    fn secret_compare_is_exact() {
        let key = token().unwrap();
        assert!(same_secret(key.as_bytes(), key.clone().as_bytes()));
        assert!(!same_secret(b"", key.as_bytes()));
        assert!(!same_secret(&key.as_bytes()[..63], key.as_bytes()));
        assert!(!same_secret(format!("{key}0").as_bytes(), key.as_bytes()));
        for i in [0, 31, 63] {
            let mut wrong = key.clone().into_bytes();
            wrong[i] = if wrong[i] == b'0' { b'1' } else { b'0' };
            assert!(!same_secret(&wrong, key.as_bytes()));
        }
        let inverted: Vec<u8> = key.bytes().map(|b| !b).collect();
        assert!(!same_secret(&inverted, key.as_bytes()));
        assert!(!same_secret(&[0xFF, 0x12, 0x34], &[0x00, 0x12, 0x34]));
        assert!(!same_secret(&[0x12, 0x34, 0xFF], &[0x12, 0x34, 0x00]));
        assert!(same_secret(&[0xFF; 32], &[0xFF; 32]));
        assert!(same_secret(&[0x00; 32], &[0x00; 32]));
        assert!(same_secret(b"", b""));
    }
}
