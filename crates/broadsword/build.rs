use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH};

fn resolve_git_root(manifest_dir: &Path) -> PathBuf {
    if let Some(found) = manifest_dir
        .ancestors()
        .find(|dir| dir.join("broadsword.toml").is_file() && dir.join(".git").exists())
    {
        return found.to_path_buf();
    }
    manifest_dir.to_path_buf()
}

fn run_git(dir: &Path, args: &[&str]) -> Option<String> {
    let out = Command::new("git")
        .arg("-C")
        .arg(dir)
        .args(args)
        .output()
        .ok()?;
    if !out.status.success() {
        return None;
    }
    Some(String::from_utf8_lossy(&out.stdout).trim().to_string())
}

fn utc_iso_now() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    let hh = rem / 3600;
    let mm = (rem % 3600) / 60;
    let ss = rem % 60;

    // Howard Hinnant civil_from_days (days since 1970-01-01)
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = (yoe as i64) + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = y + if m <= 2 { 1 } else { 0 };
    format!("{year:04}-{m:02}-{d:02}T{hh:02}:{mm:02}:{ss:02}Z")
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-env-changed=BROADSWORD_BUILD_STAMP");

    let manifest_dir = std::env::var_os("CARGO_MANIFEST_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."));
    let repo_root = resolve_git_root(&manifest_dir);

    // An unstaged edit changes neither HEAD nor the index. Listing build.rs
    // alone disables Cargo's default package scan and can keep an old clean flag.
    for input in ["src", "tests", "Cargo.toml"] {
        println!("cargo:rerun-if-changed={input}");
    }
    for input in [
        "Cargo.toml",
        "Cargo.lock",
        ".cargo/config.toml",
        "broadsword.toml",
        "native/manifest.toml",
    ] {
        let path = repo_root.join(input);
        if path.is_file() {
            println!("cargo:rerun-if-changed={}", path.display());
        }
    }

    if let Some(git_dir_raw) = run_git(&repo_root, &["rev-parse", "--git-dir"]) {
        let git_dir = {
            let p = PathBuf::from(&git_dir_raw);
            if p.is_absolute() {
                p
            } else {
                repo_root.join(p)
            }
        };
        let head_file = git_dir.join("HEAD");
        if head_file.exists() {
            println!("cargo:rerun-if-changed={}", head_file.display());
            if let Ok(head_text) = std::fs::read_to_string(&head_file) {
                if let Some(rel_ref) = head_text.trim().strip_prefix("ref: ") {
                    // A linked worktree's branch ref lives in the common Git dir.
                    if let Some(path) = run_git(&repo_root, &["rev-parse", "--git-path", rel_ref]) {
                        let ref_path = repo_root.join(path);
                        if ref_path.is_file() {
                            println!("cargo:rerun-if-changed={}", ref_path.display());
                        } else if let Some(parent) = ref_path.parent() {
                            println!("cargo:rerun-if-changed={}", parent.display());
                        }
                    }
                    if let Some(path) =
                        run_git(&repo_root, &["rev-parse", "--git-path", "packed-refs"])
                    {
                        let packed = repo_root.join(path);
                        if packed.is_file() {
                            println!("cargo:rerun-if-changed={}", packed.display());
                        }
                    }
                }
            }
        }
        let index_file = git_dir.join("index");
        if index_file.exists() {
            println!("cargo:rerun-if-changed={}", index_file.display());
        }
    }

    let sha = run_git(&repo_root, &["rev-parse", "HEAD"])
        .filter(|s| s.len() == 40 && s.bytes().all(|b| b.is_ascii_hexdigit()))
        .unwrap_or_else(|| "unknown".to_string());

    let dirty = match Command::new("git")
        .arg("-C")
        .arg(&repo_root)
        .args(["status", "--porcelain", "--untracked-files=normal"])
        .output()
    {
        Ok(o) if o.status.success() => {
            if o.stdout.iter().any(|b| !b.is_ascii_whitespace()) {
                "dirty"
            } else {
                "clean"
            }
        }
        _ => "unknown",
    };

    let ts = utc_iso_now();
    println!("cargo:rustc-env=BROADSWORD_GIT_SHA={sha}");
    println!("cargo:rustc-env=BROADSWORD_GIT_DIRTY={dirty}");
    println!("cargo:rustc-env=BROADSWORD_BUILD_TIMESTAMP={ts}");
}
