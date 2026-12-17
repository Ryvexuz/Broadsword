//! Per-job Cargo output. The configured build directory remains the only
//! destination of install, selective cleans, and cargo-sweep.
use crate::{config::Config, sys, task};
use std::path::{Path, PathBuf};

pub(crate) fn cache_root() -> Option<PathBuf> {
    std::env::home_dir().map(|home| home.join(".cache"))
}

/// Cache directory name for a canonical Git worktree root, as in
/// scripts/chores/_cargo_target.py. Strip Windows extended-length prefixes
/// only for hashing, never for I/O.
fn cache_name(root: &Path) -> String {
    #[cfg(windows)]
    let normalized = {
        let s = root.to_string_lossy().to_lowercase();
        PathBuf::from(if let Some(unc) = s.strip_prefix(r"\\?\unc\") {
            format!(r"\\{unc}")
        } else {
            s.trim_start_matches(r"\\?\").to_owned()
        })
    };
    #[cfg(windows)]
    let root = normalized.as_path();
    let hash = task::sha256_hex(root.as_os_str().as_encoded_bytes());
    let label: String = root
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .chars()
        .take(24)
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '-' {
                c
            } else {
                '_'
            }
        })
        .collect();
    format!("bs-target-{label}-{}", &hash[..16])
}

/// The same key from the task root or a project nested in it. Stop at the
/// nearest repository boundary, just like bs-cargo's manifest lookup.
pub fn cargo_cache_name(project: &Path) -> Result<String, String> {
    let path = project
        .canonicalize()
        .map_err(|e| format!("cannot resolve worktree: {e}"))?;
    let root = path
        .ancestors()
        .find(|dir| dir.join(".git").exists())
        .unwrap_or(&path);
    Ok(cache_name(root))
}

// Before the first build the last component may not exist, including when a
// cache link points at build_dir. Resolve the parent in that case so the
// first build already uses main's notes and Cargo creates its own cache.
fn resolved_output(path: &Path) -> Option<PathBuf> {
    if let Ok(real) = path.canonicalize() {
        return Some(real);
    }
    let target = match path.read_link() {
        Ok(link) => path.parent()?.join(link),
        Err(_) => path.to_path_buf(),
    };
    Some(
        target
            .parent()?
            .canonicalize()
            .ok()?
            .join(target.file_name()?),
    )
}

/// Only inspect direct Cargo argv. A shell command may change directories
/// or expand variables, so leave its arguments and precedence to Cargo.
fn flag<'a>(argv: &'a [&str]) -> Option<&'a str> {
    let name = Path::new(argv.first()?).file_name()?.to_str()?;
    if !name.eq_ignore_ascii_case("cargo") && !name.eq_ignore_ascii_case("cargo.exe") {
        return None;
    }
    let mut args = argv.iter().copied().take_while(|arg| *arg != "--");
    while let Some(arg) = args.next() {
        if arg == "--target-dir" {
            return args.next();
        }
        if let Some(value) = arg.strip_prefix("--target-dir=") {
            return Some(value);
        }
    }
    None
}

impl Config {
    /// Only a direct Cargo invocation can supply a per-call override. The
    /// server's CARGO_TARGET_DIR belongs to its launcher, never to a job.
    /// Keep state/build.lock, logs, checkpoints and cleanup at the main root.
    pub(crate) fn for_job(
        &self,
        project: &Path,
        task: bool,
        argv: Option<&[&str]>,
    ) -> Result<Self, String> {
        let mut cfg = self.clone();
        cfg.private_target = None;
        let target = if let Some(value) = argv.and_then(flag) {
            project.join(value)
        } else if task {
            cache_root()
                .ok_or("cannot locate Cargo cache, check the user's home directory")?
                .join(cargo_cache_name(project)?)
        } else {
            return Ok(cfg);
        };
        // A relative spelling of the managed output must still use its
        // existing notes and clean guards. Never clean through the alias.
        let managed = target == self.build_dir
            || matches!((resolved_output(&target), resolved_output(&self.build_dir)), (Some(a), Some(b)) if a == b);
        if !managed {
            // Cargo gives its flag priority over the child's environment.
            // Do not record main provenance for a build sent elsewhere.
            if !task {
                return Err(format!(
                    "main jobs use build_dir ({}). Omit --target-dir or select that folder",
                    self.build_dir.display()
                ));
            }
            cfg.private_target = Some(target);
        }
        Ok(cfg)
    }

    pub(crate) fn cargo_target(&self) -> &Path {
        self.private_target.as_deref().unwrap_or(&self.build_dir)
    }
}

/// A new target may not exist until compilation. Probe its closest existing
/// ancestor and the root so a separate cache volume cannot hide low space.
pub(crate) fn disk(root: &Path, target: &Path) -> Result<sys::Disk, String> {
    let base = sys::disk(root)?;
    let existing = target
        .ancestors()
        .find(|p| p.is_dir())
        .ok_or_else(|| format!("cannot locate target volume for {}", target.display()))?;
    if existing == root {
        return Ok(base);
    }
    let cache = sys::disk(existing)?;
    Ok(if cache.free < base.free { cache } else { base })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn key_matches_the_wrapper_and_disambiguates_same_names() {
        // The Windows vectors cover ASCII case folding. Unicode lowercase
        // mappings may vary between Rust and Python Unicode versions.
        #[cfg(windows)]
        let (path, expected) = (
            r"\\?\C:\Repo Trees\One A",
            "bs-target-one_a-1dc52ec0594a4096",
        );
        #[cfg(not(windows))]
        let (path, expected) = ("/repo trees/One A", "bs-target-One_A-bdde41c5df8e5323");
        assert_eq!(cache_name(Path::new(path)), expected);
        assert_ne!(
            cache_name(Path::new("a/one")),
            cache_name(Path::new("b/one"))
        );
    }

    #[test]
    fn only_cargo_options_choose_the_target() {
        assert_eq!(
            flag(&["cargo", "build", "--target-dir", "one two"]),
            Some("one two")
        );
        assert_eq!(
            flag(&["cargo.exe", "test", "--target-dir=D:\\a b"]),
            Some(r"D:\a b")
        );
        assert_eq!(flag(&["cargo", "test", "--", "--target-dir=tail"]), None);
        assert_eq!(flag(&["tool", "--target-dir", "another"]), None);
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn disk_probe_covers_a_new_target_on_a_separate_volume() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"));
        let cache = Path::new("/dev/shm");
        let base = sys::disk(root).unwrap();
        let other = sys::disk(cache).unwrap();
        let target = cache.join(format!("bs-target-absent-{}/debug", std::process::id()));
        let result = disk(root, &target).unwrap();
        assert_eq!(
            result.total,
            if base.free <= other.free {
                base.total
            } else {
                other.total
            }
        );
        assert!(!target.exists());
    }
}
