//! Local, read-only workspace monitor with opt-in fixed Linux demos.
use broadsword::json::J;
use std::io::{self, Read, Write};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex};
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
) -> thread::JoinHandle<io::Result<String>> {
    thread::spawn(move || {
        let mut bytes = Vec::new();
        reader.by_ref().take(limit as u64).read_to_end(&mut bytes)?;
        if io::copy(&mut reader, &mut io::sink())? > 0 {
            bytes.extend_from_slice(b"\n[output truncated]");
        }
        Ok(String::from_utf8_lossy(&bytes).into_owned())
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
    let out = capture(child.stdout.take().unwrap(), limit);
    let err = capture(child.stderr.take().unwrap(), limit);
    let start = Instant::now();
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
        if start.elapsed() > Duration::from_secs(seconds) {
            let _ = child.kill();
            let _ = child.wait();
            return Err(io::Error::new(io::ErrorKind::TimedOut, "command timed out"));
        }
        thread::sleep(Duration::from_millis(15));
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

fn open_window(url: &str) -> io::Result<()> {
    let mut firefox = Command::new("firefox").args(["--new-window", url]).spawn();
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
    let status = Command::new(if cfg!(windows) {
        "explorer.exe"
    } else {
        "xdg-open"
    })
    .arg(url)
    .status()?;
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
    let url = format!("http://{}/#{}", listener.local_addr()?, key);
    let ci = Arc::new(Mutex::new(J::Null));
    let cache = Arc::clone(&ci);
    thread::spawn(move || loop {
        let result = data::ci();
        *cache.lock().unwrap() = result;
        thread::sleep(Duration::from_secs(120));
    });
    if open {
        if let Err(e) = open_window(&url) {
            eprintln!("{e}. Open this local session manually:\n{url}");
        }
    } else {
        println!("{url}");
    }
    http::serve(listener, root, key, ci, open)
}
