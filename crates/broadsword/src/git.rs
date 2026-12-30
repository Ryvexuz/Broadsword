//! Git checkpoints and rollback. Everything runs the `git` program as a child process.
//!
//! A snapshot of a project's working tree (tracked and untracked non-ignored files) is kept TWICE, built in one place
//! (`capture`):
//! - the snapshot COMMIT holds what `git add` of those files would store under the repo's own filters (core.autocrlf,
//!   `.gitattributes`): `update-index --add` on a copy of the real index, so its tree is the tree a normal commit of the
//!   same files would have, and `git diff <base> <checkpoint>` shows only real changes;
//! - a sibling `-raw` commit holds the exact bytes (`hash-object -w --no-filters`, trees built with
//!   `update-index --index-info` in a temporary index), so no line-ending or other filter ever touches them. Restoring
//!   writes these raw blobs back, never the filtered ones (a clean filter is not always undone by its smudge: CRLF and LF
//!   mixed in one file come back all CRLF).
//!
//! Only opted-in, allowlisted ignored files within the cap and outside excluded folders get a separate parentless
//! raw commit. The working tree, HEAD, the branch and the real index are never changed by
//! taking a snapshot.
//!
//! Refs (a ref cannot be both a file and a folder, so the ignored and raw snapshots live in sibling folders):
//! - `refs/broadsword/checkpoints/<id>`, `refs/broadsword/checkpoints-raw/<id>` and `refs/broadsword/checkpoints-ignored/<id>`
//! - `refs/broadsword/interrupted/<id>/<attempt>`, `refs/broadsword/interrupted-raw/<id>/<attempt>` and
//!   `refs/broadsword/interrupted-ignored/<id>/<attempt>`
//! - a checkpoint commit made before the raw refs existed holds the raw bytes itself; one made since names its raw ref in
//!   its message (`RAW_MARK`), and rollback refuses when that ref is missing
//! - `refs/broadsword/index/<id>`: the real index at checkpoint time, minus secret paths
//! - `refs/broadsword/interrupted-index/<id>/<attempt>`: the real index just before a rollback replaced it, minus secret paths
//!
//! Secret files (see `is_secret_path`) do not exist for any of this: they are never read, stored, restored,
//! overwritten or deleted, by a snapshot or by a rollback. That includes the index: a secret file someone staged is left
//! out of every stored index tree, and a rollback leaves the index entries of secret paths exactly as they are.
//!
//! Refs are only ever created (never overwritten or deleted), so no snapshot is ever lost.

use crate::config::{Config, MB};
use crate::error::{Error, Result};
use std::cmp::Ordering as CmpOrdering;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::io::Write;
use std::path::{Component, Path, PathBuf};
use std::process::Stdio;
use std::sync::atomic::{AtomicU64, Ordering};

pub const CHECKPOINT_REFS: &str = "refs/broadsword/checkpoints";
pub const CHECKPOINT_IGNORED_REFS: &str = "refs/broadsword/checkpoints-ignored";
pub const CHECKPOINT_RAW_REFS: &str = "refs/broadsword/checkpoints-raw";
pub const INTERRUPTED_RAW_REFS: &str = "refs/broadsword/interrupted-raw";
/// The line of a snapshot commit's message that names the ref holding its exact bytes.
const RAW_MARK: &str = "exact bytes: ";
const TREE_MARK: &str = "checkpoint trees: ";
const REFUSED_MARK: &str = "refused path: ";
pub const INTERRUPTED_REFS: &str = "refs/broadsword/interrupted";
pub const INTERRUPTED_IGNORED_REFS: &str = "refs/broadsword/interrupted-ignored";
pub const INDEX_REFS: &str = "refs/broadsword/index";
pub const INTERRUPTED_INDEX_REFS: &str = "refs/broadsword/interrupted-index";

/// What a snapshot leaves out of the ignored set, and how much of it it keeps.
pub struct Opts {
    /// Folders (relative to the project) never captured among ignored files: build, scratch, state.
    pub excludes: Vec<PathBuf>,
    pub ignored_max_bytes: u64,
    /// Whether ignored files are captured in `refs/broadsword/checkpoints-ignored/*`. Default-off (S1):
    /// only enabled when a project explicitly opts in via an orchestrator allow-list.
    pub capture_ignored: bool,
    /// Optional relative-path / glob allow-list when `capture_ignored` is true.
    /// Empty means capture any non-excluded, non-secret ignored file up to `ignored_max_bytes`.
    pub ignored_allowlist: Vec<String>,
}

fn load_ignored_allowlist(cfg: &Config, dir: &Path) -> Vec<String> {
    let allow_dir = cfg.state_dir.join("checkpoint-ignored");
    let mut candidates = Vec::new();
    let canon_dir = std::fs::canonicalize(dir).ok();
    let canon_root = std::fs::canonicalize(&cfg.root).ok();
    if canon_dir.is_some() && canon_dir == canon_root {
        candidates.push("broadsword".to_string());
    }
    if let Some(name) = dir.file_name().and_then(|s| s.to_str()) {
        candidates.push(name.to_string());
    }
    for name in candidates {
        let path = allow_dir.join(format!("{name}.allow"));
        if let Ok(text) = std::fs::read_to_string(&path) {
            let entries: Vec<String> = text
                .lines()
                .map(str::trim)
                .filter(|l| !l.is_empty() && !l.starts_with('#'))
                .map(str::to_string)
                .collect();
            if !entries.is_empty() {
                return entries;
            }
        }
    }
    Vec::new()
}

impl Opts {
    pub fn for_project(cfg: &Config, dir: &Path) -> Opts {
        let allowlist = load_ignored_allowlist(cfg, dir);
        Opts {
            excludes: [&cfg.build_dir, &cfg.scratch_dir, &cfg.state_dir]
                .iter()
                .filter_map(|p| p.strip_prefix(dir).ok().map(Path::to_path_buf))
                .collect(),
            ignored_max_bytes: cfg.checkpoint_ignored_max_mb * MB,
            capture_ignored: !allowlist.is_empty(),
            ignored_allowlist: allowlist,
        }
    }
}

fn allowlist_matches(rel: &str, allowlist: &[String]) -> bool {
    if allowlist.is_empty() {
        return true;
    }
    let norm = rel.replace('\\', "/").to_ascii_lowercase();
    allowlist.iter().any(|pat| {
        let p = pat.trim().replace('\\', "/").to_ascii_lowercase();
        if p.is_empty() {
            return false;
        }
        if p == "*" {
            return true;
        }
        if let Some(dir) = p.strip_suffix('/') {
            norm == dir || norm.starts_with(&format!("{dir}/"))
        } else if let Some(ext) = p.strip_prefix("*.") {
            norm.ends_with(&format!(".{ext}"))
        } else if let Some(prefix) = p.strip_suffix('*') {
            norm.starts_with(prefix)
        } else {
            norm == p
        }
    })
}

/// Secret filenames (`is_secret_name`): `.env*` family PLUS SSH/TLS keys (`id_rsa*`, `id_ed25519*`,
/// `id_ecdsa*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.kdbx`, `*.jks`) and credential files
/// (`credentials.json`, `*service-account*.json`, `*service_account*.json`, `.npmrc`, `.pypirc`,
/// `.git-credentials`, `.netrc`, `secrets.toml`, `secrets.json`), in any letter case, ignoring
/// trailing spaces and dots and splitting on `:` for NTFS alternate data streams.
fn is_secret_name(name: &str) -> bool {
    name.split(':').any(|piece| {
        let n = piece.trim_end_matches([' ', '.']).to_ascii_lowercase();
        if n.is_empty() {
            return false;
        }
        // `.env*` family (a bare `.env.` is already `.env` here: the trailing dot was dropped)
        n == ".env"
            || n == ".envrc"
            || (n.len() > ".env.".len() && n.starts_with(".env."))
            || n.starts_with(".env-")
            || n.starts_with(".env_")
            // SSH / TLS keys & keystores
            || n.starts_with("id_rsa")
            || n.starts_with("id_ed25519")
            || n.starts_with("id_ecdsa")
            || n.ends_with(".pem")
            || n.ends_with(".key")
            || n.ends_with(".pfx")
            || n.ends_with(".p12")
            || n.ends_with(".kdbx")
            || n.ends_with(".jks")
            // Credential & secret config files
            || n == "credentials.json"
            || ((n.contains("service-account") || n.contains("service_account")) && n.ends_with(".json"))
            || n == ".npmrc"
            || n == ".pypirc"
            || n == ".git-credentials"
            || n == ".netrc"
            || n == "secrets.toml"
            || n == "secrets.json"
    })
}

/// Shaped like an NTFS 8.3 short name: `<1-6 chars>~<digits>[.<1-3 chars>]` (`ENV~1`, `ENV~1.LOC`, `ENVOY~1.YAM`),
/// after trailing dots and spaces are dropped.
fn looks_like_short_name(name: &str) -> bool {
    let name = name.trim_end_matches([' ', '.']); // Windows drops these: `ENV~1.` is `ENV~1`
    let (stem, ext) = match name.rsplit_once('.') {
        Some((s, e)) => (s, Some(e)),
        None => (name, None),
    };
    if ext.is_some_and(|e| e.is_empty() || e.chars().count() > 3) {
        return false;
    }
    match stem.rsplit_once('~') {
        Some((pre, num)) => {
            (1..=6).contains(&pre.chars().count())
                && !num.is_empty()
                && num.chars().all(|c| c.is_ascii_digit())
        }
        None => false,
    }
}

/// `p` as an absolute `\\?\` path (`\\?\UNC\` for a share), NUL-terminated, so a Win32 call is not cut at MAX_PATH.
/// `std::path::absolute` (GetFullPathNameW) first resolves `.`/`..`, turns `/` into `\` and drops trailing dots and spaces,
/// which a `\\?\` path would otherwise keep literally.
#[cfg(windows)]
fn verbatim_wide(p: &Path) -> Option<Vec<u16>> {
    use std::os::windows::ffi::OsStrExt;
    let abs: Vec<u16> = std::path::absolute(p)
        .ok()?
        .as_os_str()
        .encode_wide()
        .collect();
    let w = |s: &str| s.encode_utf16().collect::<Vec<u16>>();
    let mut out = if abs.starts_with(&w(r"\\?\")) || abs.starts_with(&w(r"\\.\")) {
        abs
    } else if abs.starts_with(&w(r"\\")) {
        [w(r"\\?\UNC\"), abs[2..].to_vec()].concat()
    } else {
        [w(r"\\?\"), abs].concat()
    };
    out.push(0);
    Some(out)
}

/// The long (real) name of the last part of `p` as the file system has it, if `p` exists and it can be resolved. On
/// Windows this is `GetLongPathNameW` on the `\\?\` form of the path (any length), which turns an 8.3 alias (`ENV~1`, or a
/// short name an admin set, like `KEYS.TXT`) into the name it stands for (`.env`) and does not follow links.
#[cfg(windows)]
fn long_name(p: &Path) -> Option<String> {
    use std::ffi::OsString;
    use std::os::windows::ffi::OsStringExt;
    #[link(name = "kernel32")]
    extern "system" {
        fn GetLongPathNameW(short: *const u16, long: *mut u16, len: u32) -> u32;
    }
    let wide = verbatim_wide(p)?;
    let mut buf = vec![0u16; 512];
    loop {
        // SAFETY: `wide` is NUL-terminated and `buf` holds `buf.len()` u16s; the call writes at most that many.
        let n =
            unsafe { GetLongPathNameW(wide.as_ptr(), buf.as_mut_ptr(), buf.len() as u32) } as usize;
        if n == 0 {
            return None; // missing, or cannot be resolved
        }
        if n < buf.len() {
            buf.truncate(n);
            break;
        }
        if n > 32_768 + 8 {
            return None; // more than any Windows path can hold: never trusted
        }
        buf.resize(n + 1, 0); // too small: `n` is the size needed (with its NUL); retry with that size
    }
    let long = OsString::from_wide(&buf).to_string_lossy().into_owned();
    long.rsplit(['/', '\\']).next().map(str::to_string)
}

#[cfg(not(windows))]
#[allow(dead_code)]
fn long_name(p: &Path) -> Option<String> {
    std::fs::symlink_metadata(p)
        .ok()
        .and(p.file_name())
        .map(|n| n.to_string_lossy().into_owned())
}

/// THE one rule for what a secret file is: `path` (relative to `base`; `/` and a backslash separate folders) is a secret
/// when the last part's name is a secret name (`is_secret_name`), OR, when it exists on disk, the long name the file system
/// has for it is one (so `ENV~1`, the 8.3 alias of `.env`, is a secret), OR it exists but its long name cannot be resolved
/// (fail closed), OR it is shaped like an 8.3 alias (`looks_like_short_name`) and does not exist (strict: a missing alias
/// may stand for a secret). A FOLDER named `.env` (a Python venv) does not make its files secret.
///
/// Every place that captures, deletes or lists files calls this function: checkpoint capture (`capture`), the stored index
/// trees (`secret_free_tree`, and the index entries rollback keeps), rollback's deletes (`changes`, `Guard::remove`) and,
/// through `is_secret_path`, the optional task brief reader. Rollback's RESTORES use
/// `is_secret_to_restore`: the same rule except the missing-alias clause.
pub fn is_secret_in(base: &Path, path: &str) -> bool {
    secret_check(base, path, Missing::Strict)
}

/// The rule for a path rollback would WRITE from a checkpoint tree: exactly `is_secret_in`, except that a path that does
/// not exist now is not a secret just because its name is shaped like an 8.3 alias. Such a path passed `is_secret_in` when
/// the checkpoint captured it (it existed then and resolved to an ordinary long name), so an ordinary `report~1.txt` the
/// job deleted is restored. The name rule and the long-name rule for a file that exists now still apply in full: rollback
/// never writes through a name that resolves to a secret, and never writes a secret name.
fn is_secret_to_restore(base: &Path, path: &str) -> bool {
    secret_check(base, path, Missing::Captured)
}

/// How `secret_check` judges a path that is missing and cannot be resolved.
#[derive(Clone, Copy, PartialEq)]
enum Missing {
    /// Secret if shaped like an 8.3 alias (it may stand for a secret).
    Strict,
    /// Not a secret: the path comes from a checkpoint tree, which only holds paths that passed `Strict` when captured.
    Captured,
}

fn norm_piece_eq(seg: &str, expected: &str) -> bool {
    seg.split(':').any(|piece| {
        piece
            .trim_end_matches([' ', '.'])
            .eq_ignore_ascii_case(expected)
    })
}

fn is_aws_credentials(base: &Path, path: &str) -> bool {
    let parts: Vec<&str> = path.split(['/', '\\']).filter(|s| !s.is_empty()).collect();
    if parts
        .windows(2)
        .any(|w| norm_piece_eq(w[0], ".aws") && norm_piece_eq(w[1], "credentials"))
    {
        return true;
    }
    #[cfg(windows)]
    if parts.len() >= 2 && !base.as_os_str().is_empty() {
        let file = parts[parts.len() - 1].split(':').next().unwrap_or("");
        if !file.is_empty() {
            let parent_rel: PathBuf = parts[..parts.len() - 1].iter().collect();
            let parent_disk = base.join(&parent_rel);
            let file_disk = parent_disk.join(file);
            let parent_is_aws = norm_piece_eq(parts[parts.len() - 2], ".aws")
                || long_name(&parent_disk).is_some_and(|l| norm_piece_eq(&l, ".aws"));
            let file_is_creds = norm_piece_eq(parts[parts.len() - 1], "credentials")
                || long_name(&file_disk).is_some_and(|l| norm_piece_eq(&l, "credentials"));
            if parent_is_aws && file_is_creds {
                return true;
            }
        }
    }
    #[cfg(not(windows))]
    let _ = base;
    false
}

fn secret_check(base: &Path, path: &str, missing: Missing) -> bool {
    if is_aws_credentials(base, path) {
        return true;
    }
    let (parent, name) = match path.rfind(['/', '\\']) {
        Some(i) => (&path[..i], &path[i + 1..]),
        None => ("", path),
    };
    if is_secret_name(name) {
        return true;
    }
    let file = name.split(':').next().unwrap_or("");
    if file.is_empty() {
        return false;
    }
    #[cfg(not(windows))]
    {
        // On non-Windows filesystems there are no NTFS 8.3 aliases: `long_name(&on_disk)` would
        // return `Some(file)` (already checked by `is_secret_name(name)` above) whenever `file` is
        // an ordinary component and exists on disk. Only `.`/`..` or missing 8.3-shaped names under
        // `Missing::Strict` need a `symlink_metadata` check.
        if file != "." && file != ".." {
            if missing == Missing::Strict && name.split(':').any(looks_like_short_name) {
                let on_disk = if parent.is_empty() {
                    base.join(file)
                } else {
                    base.join(parent).join(file)
                };
                return std::fs::symlink_metadata(&on_disk).is_err();
            }
            return false;
        }
    }
    let on_disk = if parent.is_empty() {
        base.join(file)
    } else {
        base.join(parent).join(file)
    };
    match long_name(&on_disk) {
        Some(long) => is_secret_name(&long),
        // Cannot resolve: a file that exists is a secret (its real name is unknown); a missing one only if alias-shaped
        // and judged strictly.
        None => {
            std::fs::symlink_metadata(&on_disk).is_ok()
                || (missing == Missing::Strict && name.split(':').any(looks_like_short_name))
        }
    }
}

/// `is_secret_in` for a path relative to the current folder (or absolute).
pub fn is_secret_path(path: &str) -> bool {
    is_secret_in(Path::new(""), path)
}

/// A project is a Git repo of its own when it has its own `.git` (folder, or file for a linked worktree).
pub fn is_repo(dir: &Path) -> bool {
    dir.join(".git").exists()
}

pub struct GitOut {
    pub code: i32,
    pub stdout: Vec<u8>,
    pub stderr: String,
}

/// Unified git command builder (replaces both `git.rs::git` and `wtgit.rs::run_with`).
pub struct GitCmd<'a> {
    dir: &'a Path,
    cfg: Option<&'a Config>,
    index: Option<&'a Path>,
    git_dir: Option<&'a Path>,
    work_tree: Option<&'a Path>,
    input: Option<&'a [u8]>,
    author_identity: bool,
}

impl<'a> GitCmd<'a> {
    pub fn new(cfg: &'a Config, dir: &'a Path) -> Self {
        Self {
            dir,
            cfg: Some(cfg),
            index: None,
            git_dir: None,
            work_tree: None,
            input: None,
            author_identity: false,
        }
    }

    pub fn in_dir(dir: &'a Path) -> Self {
        Self {
            dir,
            cfg: None,
            index: None,
            git_dir: None,
            work_tree: None,
            input: None,
            author_identity: false,
        }
    }

    pub fn index(mut self, index: Option<&'a Path>) -> Self {
        self.index = index;
        self
    }

    fn git_dir(mut self, git_dir: &'a Path) -> Self {
        self.git_dir = Some(git_dir);
        self
    }

    fn work_tree(mut self, work_tree: &'a Path) -> Self {
        self.work_tree = Some(work_tree);
        self
    }

    pub fn input(mut self, input: Option<&'a [u8]>) -> Self {
        self.input = input;
        self
    }

    pub fn with_author_identity(mut self) -> Self {
        self.author_identity = true;
        self
    }

    pub fn run_status(self, args: &[&str]) -> Result<GitOut> {
        let mut c = match self.cfg {
            Some(cfg) => crate::scrub::command(cfg, "git"),
            None => crate::scrub::command_in(self.dir, "git")?,
        };
        let cwd = self.work_tree.unwrap_or(self.dir);
        c.args(args)
            .current_dir(cwd)
            .env_remove("GIT_DIR")
            .env_remove("GIT_WORK_TREE")
            .env_remove("GIT_INDEX_FILE")
            .stdin(if self.input.is_some() {
                Stdio::piped()
            } else {
                Stdio::null()
            })
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        if self.author_identity {
            c.env("GIT_AUTHOR_NAME", "Broadsword")
                .env("GIT_AUTHOR_EMAIL", "broadsword@localhost")
                .env("GIT_COMMITTER_NAME", "Broadsword")
                .env("GIT_COMMITTER_EMAIL", "broadsword@localhost");
        }
        if let Some(gd) = self.git_dir {
            c.env("GIT_DIR", gd);
        }
        if let Some(wt) = self.work_tree {
            c.env("GIT_WORK_TREE", wt);
        }
        if let Some(i) = self.index {
            c.env("GIT_INDEX_FILE", i);
        }
        let mut child = c.spawn().map_err(|e| {
            if e.kind() == std::io::ErrorKind::NotFound {
                Error::Sys(
                    "git is not installed or not on PATH (Broadsword needs it for checkpoints and recovery)".to_string(),
                )
            } else {
                Error::io(self.dir.to_path_buf(), e)
            }
        })?;
        let out = if let Some(data) = self.input {
            let stdin = child.stdin.take();
            std::thread::scope(|s| {
                let writer = s.spawn(move || {
                    if let Some(mut pipe) = stdin {
                        let _ = pipe.write_all(data);
                    }
                });
                let out = child.wait_with_output();
                let _ = writer.join();
                out
            })
        } else {
            child.wait_with_output()
        }
        .map_err(|e| Error::io(self.dir.to_path_buf(), e))?;

        Ok(GitOut {
            code: out.status.code().unwrap_or(-1),
            stdout: out.stdout,
            stderr: String::from_utf8_lossy(&out.stderr).trim().to_string(),
        })
    }

    pub fn run(self, args: &[&str]) -> Result<Vec<u8>> {
        let out = self.run_status(args)?;
        if out.code == 0 {
            Ok(out.stdout)
        } else {
            Err(Error::git(args, out.code, out.stderr))
        }
    }

    pub fn run_text(self, args: &[&str]) -> Result<String> {
        self.run(args)
            .map(|b| String::from_utf8_lossy(&b).trim().to_string())
    }
}

/// Read multiple git objects in a single `git cat-file --batch` invocation.
pub fn cat_file_batch(dir: &Path, specs: &[&str]) -> Result<Vec<Vec<u8>>> {
    if specs.is_empty() {
        return Ok(Vec::new());
    }
    let mut stdin = String::new();
    for s in specs {
        if s.contains(['\n', '\r']) {
            return Err(Error::Refused(format!(
                "cat-file batch spec contains newline: {s:?}"
            )));
        }
        stdin.push_str(s);
        stdin.push('\n');
    }
    let raw = GitCmd::in_dir(dir)
        .input(Some(stdin.as_bytes()))
        .run(&["cat-file", "--batch"])?;
    let mut out = Vec::with_capacity(specs.len());
    let mut pos = 0usize;
    for spec in specs {
        let nl = raw[pos..].iter().position(|&b| b == b'\n').ok_or_else(|| {
            Error::Protocol(format!("truncated cat-file --batch header for `{spec}`"))
        })?;
        let header = String::from_utf8_lossy(&raw[pos..pos + nl]);
        pos += nl + 1;
        if header.ends_with(" missing") {
            return Err(Error::git(
                &["cat-file", "--batch"],
                1,
                format!("object `{spec}` missing"),
            ));
        }
        let (_, size_s) = header.rsplit_once(' ').ok_or_else(|| {
            Error::Protocol(format!("malformed cat-file --batch header `{header}`"))
        })?;
        let size: usize = size_s
            .trim()
            .parse()
            .map_err(|_| Error::Protocol(format!("invalid cat-file --batch size `{size_s}`")))?;
        if pos + size > raw.len() {
            return Err(Error::Protocol(format!(
                "truncated cat-file --batch body for `{spec}`"
            )));
        }
        out.push(raw[pos..pos + size].to_vec());
        pos += size;
        if raw.get(pos) == Some(&b'\n') {
            pos += 1;
        }
    }
    Ok(out)
}

/// Query multiple object sizes in a single `git cat-file --batch-check` invocation (`None` = missing).
pub fn cat_file_sizes(dir: &Path, specs: &[&str]) -> Result<Vec<Option<u64>>> {
    if specs.is_empty() {
        return Ok(Vec::new());
    }
    let mut stdin = String::new();
    for s in specs {
        if s.contains(['\n', '\r']) {
            return Err(Error::Refused(format!(
                "cat-file batch-check spec contains newline: {s:?}"
            )));
        }
        stdin.push_str(s);
        stdin.push('\n');
    }
    let raw = GitCmd::in_dir(dir)
        .input(Some(stdin.as_bytes()))
        .run(&["cat-file", "--batch-check=%(objecttype) %(objectsize)"])?;
    let text = String::from_utf8_lossy(&raw);
    let mut out = Vec::with_capacity(specs.len());
    for (spec, line) in specs.iter().zip(text.lines()) {
        let line = line.trim();
        if line.ends_with(" missing") || line == "missing" {
            out.push(None);
            continue;
        }
        let Some((_, size_s)) = line.rsplit_once(' ') else {
            return Err(Error::Protocol(format!(
                "malformed cat-file --batch-check line `{line}` for `{spec}`"
            )));
        };
        let size = size_s.parse::<u64>().map_err(|_| {
            Error::Protocol(format!(
                "invalid cat-file --batch-check size `{size_s}` for `{spec}`"
            ))
        })?;
        out.push(Some(size));
    }
    if out.len() != specs.len() {
        return Err(Error::Protocol(format!(
            "cat-file --batch-check returned {} lines for {} specs",
            out.len(),
            specs.len()
        )));
    }
    Ok(out)
}

fn git(dir: &Path, args: &[&str], index: Option<&Path>, input: Option<&[u8]>) -> Result<Vec<u8>> {
    GitCmd::in_dir(dir)
        .index(index)
        .input(input)
        .with_author_identity()
        .run(args)
}

fn git_text(dir: &Path, args: &[&str], index: Option<&Path>) -> Result<String> {
    GitCmd::in_dir(dir)
        .index(index)
        .with_author_identity()
        .run_text(args)
}

pub fn ref_exists(dir: &Path, name: &str) -> bool {
    git_text(dir, &["rev-parse", "--verify", "-q", name], None).is_ok()
}

fn head(dir: &Path) -> Option<String> {
    git_text(dir, &["rev-parse", "--verify", "-q", "HEAD"], None).ok()
}

fn commit_tree(dir: &Path, tree: &str, parent: Option<&str>, msg: &str) -> Result<String> {
    let mut args = vec!["commit-tree", tree];
    if let Some(p) = parent {
        args.extend(["-p", p]);
    }
    args.extend(["-m", msg]);
    git_text(dir, &args, None)
}

/// Create a ref that must not exist yet, then check it reads back as `commit`.
fn create_ref(dir: &Path, name: &str, commit: &str) -> Result<()> {
    git_text(dir, &["update-ref", name, commit, ""], None)?;
    match git_text(dir, &["rev-parse", "--verify", name], None) {
        Ok(c) if c == commit => Ok(()),
        other => Err(Error::Protocol(format!(
            "ref {name} did not read back as {commit}: {other:?}"
        ))),
    }
}

/// Publish a snapshot: the exact bytes (`raw_tree`, a parentless commit) at `raw_ref` FIRST, then the `git add` tree at
/// `snapshot_ref`, whose message names `raw_ref` (`RAW_MARK`). Every checkpoint and interrupted snapshot goes through here,
/// so a snapshot ref only ever exists once its raw ref was created by this same call: if creating the raw ref fails (or
/// the process dies there), no snapshot ref is made. Returns the snapshot commit.
fn publish_snapshot(
    dir: &Path,
    snapshot_ref: &str,
    raw_ref: &str,
    tree: &str,
    raw_tree: &str,
    parent: Option<&str>,
    title: &str,
) -> Result<String> {
    let subject = title.lines().next().unwrap_or(title);
    let raw_commit = commit_tree(dir, raw_tree, None, &format!("{subject}, exact bytes"))?;
    create_ref(dir, raw_ref, &raw_commit)?;
    let commit = commit_tree(
        dir,
        tree,
        parent,
        &format!("{title}\n\n{RAW_MARK}{raw_ref}"),
    )?;
    create_ref(dir, snapshot_ref, &commit)?;
    Ok(commit)
}

fn escape_mark(v: &str) -> String {
    v.replace('\\', "\\\\")
        .replace('\r', "\\r")
        .replace('\n', "\\n")
}

fn unescape_mark(v: &str) -> String {
    let mut out = String::new();
    let mut it = v.chars();
    while let Some(c) = it.next() {
        if c == '\\' {
            match it.next() {
                Some('n') => out.push('\n'),
                Some('r') => out.push('\r'),
                Some(o) => out.push(o),
                None => out.push('\\'),
            }
        } else {
            out.push(c);
        }
    }
    out
}

fn refused_in_message(message: &str) -> Vec<String> {
    let mut refused: Vec<String> = message
        .lines()
        .filter_map(|l| l.strip_prefix(REFUSED_MARK))
        .map(unescape_mark)
        .collect();
    refused.sort();
    refused.dedup();
    refused
}

fn refused_of(dir: &Path, commit_ref: &str) -> Result<Vec<String>> {
    let msg = git_text(dir, &["log", "-1", "--format=%B", commit_ref, "--"], None)?;
    Ok(refused_in_message(&msg))
}

/// Tree IDs resolved before recovery. Restoring these immutable objects avoids
/// looking up potentially moved references again during the rollback.
pub(crate) struct RestoreTrees {
    files: String,
    ignored: Option<String>,
    /// Non-secret paths refused at checkpoint time (pre-existing hard links).
    refused: Vec<String>,
}

fn owned_tree(dir: &Path, name: &str, subject: &str) -> Result<String> {
    let data = git_text(dir, &["log", "-1", "--format=%s%n%T", name, "--"], None)?;
    match data.split_once('\n') {
        Some((owner, tree)) if owner == subject => Ok(tree.to_string()),
        _ => Err(Error::Protocol(format!(
            "unexpected checkpoint owner for {name}"
        ))),
    }
}

/// Cross-check the record against the per-job refs before rollback captures or writes files.
pub(crate) fn verify_checkpoint(
    dir: &Path,
    id: &str,
    checkpoint: &str,
    commit: &str,
    ignored: Option<&str>,
    index: Option<&str>,
    checkpoint_refused: &[String],
) -> Result<RestoreTrees> {
    let expected = format!("{CHECKPOINT_REFS}/{id}");
    if checkpoint != expected {
        return Err(Error::Protocol(format!("checkpoint must be {expected}")));
    }
    let actual = git_text(dir, &["rev-parse", "--verify", &expected], None)?;
    if actual != commit {
        return Err(Error::Protocol(format!(
            "checkpoint_commit does not match {expected}"
        )));
    }
    let ignored_ref = format!("{CHECKPOINT_IGNORED_REFS}/{id}");
    if ignored != ref_exists(dir, &ignored_ref).then_some(ignored_ref.as_str()) {
        return Err(Error::Protocol(format!(
            "checkpoint_ignored disagrees with {ignored_ref}"
        )));
    }
    let index_ref = format!("{INDEX_REFS}/{id}");
    let stored = if ref_exists(dir, &index_ref) {
        Some(git_text(
            dir,
            &["rev-parse", "--verify", &format!("{index_ref}^{{tree}}")],
            None,
        )?)
    } else {
        None
    };
    if index != stored.as_deref() {
        return Err(Error::Protocol(format!(
            "index_tree disagrees with {index_ref}"
        )));
    }
    let message = git_text(dir, &["log", "-1", "--format=%B", &actual, "--"], None)?;
    let title = format!("broadsword checkpoint {id}");
    if message.lines().next() != Some(title.as_str()) {
        return Err(Error::Protocol(format!(
            "unexpected checkpoint owner for {expected}"
        )));
    }
    let raw_ref = format!("{CHECKPOINT_RAW_REFS}/{id}");
    let files = match message.lines().find_map(|l| l.strip_prefix(RAW_MARK)) {
        Some(raw) if raw == raw_ref => owned_tree(dir, raw, &format!("{title}, exact bytes"))?,
        Some(_) => {
            return Err(Error::Protocol(format!(
                "expected raw checkpoint {raw_ref}"
            )))
        }
        // Older checkpoints predate the separate raw snapshot.
        None => raw_tree_of(dir, &actual)?,
    };
    let ignored = ignored
        .map(|name| {
            owned_tree(
                dir,
                name,
                &format!("broadsword checkpoint of ignored files {id}"),
            )
        })
        .transpose()?;
    if let Some(pins) = message.lines().find_map(|l| l.strip_prefix(TREE_MARK)) {
        if pins != format!("{} {}", files, ignored.as_deref().unwrap_or("-")) {
            return Err(Error::Protocol(format!(
                "checkpoint trees disagree with {expected}"
            )));
        }
    }
    let refused = refused_in_message(&message);
    let mut expected_refused = checkpoint_refused.to_vec();
    expected_refused.sort();
    expected_refused.dedup();
    if refused != expected_refused {
        return Err(Error::Protocol(format!(
            "checkpoint_refused disagrees with {expected}"
        )));
    }
    Ok(RestoreTrees {
        files,
        ignored,
        refused,
    })
}

/// Match the full tag and both numeric suffixes. Job IDs may themselves
/// have a numeric suffix when several jobs start in the same second.
pub(crate) fn owns_temp_index(name: &str, id: &str) -> bool {
    let name = name.strip_suffix(".lock").unwrap_or(name);
    let Some(stem) = name
        .strip_prefix("tmp-index-")
        .or_else(|| name.strip_prefix("tmp-stage-"))
        .and_then(|s| s.strip_prefix(id))
    else {
        return false;
    };
    let mut parts = stem.rsplitn(3, '-');
    let numeric = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
    parts.next().is_some_and(numeric)
        && parts.next().is_some_and(numeric)
        && matches!(
            parts.next(),
            Some(
                "" | "-add"
                    | "-ign"
                    | "-idx"
                    | "-int"
                    | "-int-add"
                    | "-int-ign"
                    | "-int-idx"
                    | "-rst-idx"
            )
        )
}

fn unique_index(state: &Path, tag: &str) -> PathBuf {
    static N: AtomicU64 = AtomicU64::new(0);
    state.join(format!(
        "tmp-index-{tag}-{}-{}",
        std::process::id(),
        N.fetch_add(1, Ordering::Relaxed)
    ))
}

fn unique_stage_dir(state: &Path, tag: &str) -> PathBuf {
    static N: AtomicU64 = AtomicU64::new(0);
    state.join(format!(
        "tmp-stage-{tag}-{}-{}",
        std::process::id(),
        N.fetch_add(1, Ordering::Relaxed)
    ))
}

fn list_files(dir: &Path, args: &[&str]) -> Result<Vec<String>> {
    let out = git(dir, args, None, None)?;
    Ok(String::from_utf8_lossy(&out)
        .split('\0')
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .collect())
}

fn regular_meta(path: &Path) -> Option<std::fs::Metadata> {
    std::fs::symlink_metadata(path).ok().filter(|m| m.is_file())
}

/// True only for an ordinary regular file with a single directory link (never a symlink,
/// directory, reparse point, or hard-linked file). Fails closed if the link count cannot be read.
#[cfg(unix)]
fn is_plain_file_at(_path: &Path, meta: &std::fs::Metadata) -> bool {
    use std::os::unix::fs::MetadataExt;
    meta.is_file() && meta.nlink() == 1
}

/// Same single-link regular-file check on an already-open handle.
#[cfg(unix)]
fn is_plain_file_handle(_file: &std::fs::File, meta: &std::fs::Metadata) -> bool {
    use std::os::unix::fs::MetadataExt;
    meta.is_file() && meta.nlink() == 1
}

#[cfg(windows)]
#[repr(C)]
struct ByHandleFileInformation {
    file_attributes: u32,
    _creation_time: [u32; 2],
    _last_access_time: [u32; 2],
    _last_write_time: [u32; 2],
    _volume_serial_number: u32,
    _file_size_high: u32,
    _file_size_low: u32,
    number_of_links: u32,
    _file_index_high: u32,
    _file_index_low: u32,
}

/// Same single-link regular-file check on an already-open handle via `GetFileInformationByHandle`.
#[cfg(windows)]
fn is_plain_file_handle(file: &std::fs::File, meta: &std::fs::Metadata) -> bool {
    use std::os::windows::io::{AsRawHandle, RawHandle};
    const FILE_ATTRIBUTE_DIRECTORY: u32 = 0x10;
    const FILE_ATTRIBUTE_REPARSE_POINT: u32 = 0x400;
    #[link(name = "kernel32")]
    extern "system" {
        fn GetFileInformationByHandle(file: RawHandle, info: *mut ByHandleFileInformation) -> i32;
    }
    if !meta.is_file() {
        return false;
    }
    let mut info = std::mem::MaybeUninit::<ByHandleFileInformation>::zeroed();
    // SAFETY: `file` is an open handle and `info` points to valid writable storage for
    // `ByHandleFileInformation` for the duration of the call.
    if unsafe { GetFileInformationByHandle(file.as_raw_handle(), info.as_mut_ptr()) } == 0 {
        return false;
    }
    // SAFETY: `GetFileInformationByHandle` returned nonzero and initialized `info`.
    let info = unsafe { info.assume_init() };
    info.file_attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT) == 0
        && info.number_of_links == 1
}

/// True only for an ordinary regular file with a single directory link (never a symlink,
/// directory, reparse point, or hard-linked file). Opens a metadata-only handle (`access_mode(0)`,
/// `FILE_FLAG_OPEN_REPARSE_POINT`) so file contents are never read and competing locks are not blocked.
/// Fails closed if metadata or link count cannot be read.
#[cfg(windows)]
fn is_plain_file_at(path: &Path, meta: &std::fs::Metadata) -> bool {
    use std::os::windows::fs::{MetadataExt, OpenOptionsExt};
    const FILE_ATTRIBUTE_REPARSE_POINT: u32 = 0x400;
    const FILE_FLAG_OPEN_REPARSE_POINT: u32 = 0x0020_0000;
    const FILE_SHARE_ALL: u32 = 1 | 2 | 4;
    if !meta.is_file() || meta.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0 {
        return false;
    }
    let Ok(file) = std::fs::OpenOptions::new()
        .access_mode(0)
        .share_mode(FILE_SHARE_ALL)
        .custom_flags(FILE_FLAG_OPEN_REPARSE_POINT)
        .open(path)
    else {
        return false;
    };
    is_plain_file_handle(&file, meta)
}

#[cfg(not(any(unix, windows)))]
fn is_plain_file_at(_path: &Path, _meta: &std::fs::Metadata) -> bool {
    false
}

#[cfg(not(any(unix, windows)))]
fn is_plain_file_handle(_file: &std::fs::File, _meta: &std::fs::Metadata) -> bool {
    false
}

// Explicit per-target `O_NOFOLLOW` and `ELOOP` values (broadsword has no `libc` dependency).
// Unverified Unix targets fail to compile rather than silently using the wrong constant.
#[cfg(all(
    unix,
    target_os = "linux",
    any(
        target_arch = "x86_64",
        target_arch = "x86",
        target_arch = "riscv64",
        target_arch = "s390x"
    )
))]
const O_NOFOLLOW: i32 = 0o400000;
#[cfg(all(
    unix,
    target_os = "linux",
    any(
        target_arch = "aarch64",
        target_arch = "arm",
        target_arch = "powerpc",
        target_arch = "powerpc64"
    )
))]
const O_NOFOLLOW: i32 = 0o100000;
#[cfg(all(unix, target_os = "macos"))]
const O_NOFOLLOW: i32 = 0x0100;
#[cfg(all(
    unix,
    not(any(
        all(
            target_os = "linux",
            any(
                target_arch = "x86_64",
                target_arch = "x86",
                target_arch = "riscv64",
                target_arch = "s390x",
                target_arch = "aarch64",
                target_arch = "arm",
                target_arch = "powerpc",
                target_arch = "powerpc64"
            )
        ),
        target_os = "macos"
    ))
))]
compile_error!("verify O_NOFOLLOW constant for this Unix target");

#[cfg(all(unix, target_os = "linux"))]
const ELOOP: i32 = 40;
#[cfg(all(unix, target_os = "macos"))]
const ELOOP: i32 = 62;
#[cfg(all(unix, not(any(target_os = "linux", target_os = "macos"))))]
compile_error!("verify ELOOP constant for this Unix target");

#[cfg(unix)]
fn is_eloop(err: &std::io::Error) -> bool {
    err.raw_os_error() == Some(ELOOP)
}

#[cfg(not(unix))]
fn is_eloop(_err: &std::io::Error) -> bool {
    false
}

#[cfg(windows)]
fn is_reparse_point(meta: &std::fs::Metadata) -> bool {
    use std::os::windows::fs::MetadataExt;
    meta.file_attributes() & 0x400 != 0
}

#[cfg(not(windows))]
fn is_reparse_point(_meta: &std::fs::Metadata) -> bool {
    false
}

/// True if any existing parent directory component of `rel` inside `root` is a symlink,
/// junction/reparse point, non-directory, or cannot be inspected (fail closed).
fn has_symlink_ancestor(root: &Path, rel: &Path) -> bool {
    let Some(parent) = rel.parent() else {
        return false;
    };
    let mut cur = root.to_path_buf();
    for comp in parent.components() {
        cur.push(comp);
        match std::fs::symlink_metadata(&cur) {
            Ok(m) if !m.is_dir() || m.file_type().is_symlink() || is_reparse_point(&m) => {
                return true;
            }
            Ok(_) => {}
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return false,
            Err(_) => return true,
        }
    }
    false
}

#[cfg(unix)]
fn same_file_identity(a: &std::fs::Metadata, b: &std::fs::Metadata) -> bool {
    use std::os::unix::fs::MetadataExt;
    a.dev() == b.dev() && a.ino() == b.ino()
}

#[cfg(not(unix))]
fn same_file_identity(_a: &std::fs::Metadata, _b: &std::fs::Metadata) -> bool {
    true
}

#[cfg(unix)]
fn meta_mode(meta: &std::fs::Metadata) -> &'static str {
    use std::os::unix::fs::PermissionsExt;
    if meta.permissions().mode() & 0o111 != 0 {
        "100755"
    } else {
        "100644"
    }
}

#[cfg(not(unix))]
fn meta_mode(_meta: &std::fs::Metadata) -> &'static str {
    "100644" // Windows has no executable bit; tracked files keep the mode Git recorded
}

#[cfg(unix)]
fn set_file_mode(file: &std::fs::File, mode: &str) {
    use std::os::unix::fs::PermissionsExt;
    let perm = if mode == "100755" { 0o755 } else { 0o644 };
    let _ = file.set_permissions(std::fs::Permissions::from_mode(perm));
}

#[cfg(not(unix))]
fn set_file_mode(_file: &std::fs::File, _mode: &str) {}

/// True when `rel` currently resolves on disk inside `dir` to a regular file with `nlink > 1`
/// (or a regular file that fails single-link validation, or sits under a symlinked parent dir).
fn is_hard_linked_on_disk(dir: &Path, rel: &str) -> bool {
    let Ok(safe) = safe_rel(rel) else {
        return false;
    };
    if has_symlink_ancestor(dir, &safe) {
        return true;
    }
    let full = dir.join(safe);
    match regular_meta(&full) {
        Some(meta) => !is_plain_file_at(&full, &meta),
        None => false,
    }
}

struct TempDirGuard(PathBuf);

impl TempDirGuard {
    fn create(path: PathBuf) -> Result<Self> {
        std::fs::create_dir_all(&path).map_err(|e| Error::io(path.clone(), e))?;
        Ok(Self(path))
    }
}

impl Drop for TempDirGuard {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

struct TempFileGuard {
    path: PathBuf,
    armed: bool,
}

impl TempFileGuard {
    fn new(path: PathBuf) -> Self {
        Self { path, armed: true }
    }

    fn disarm(&mut self) {
        self.armed = false;
    }
}

impl Drop for TempFileGuard {
    fn drop(&mut self) {
        if self.armed {
            let _ = std::fs::remove_file(&self.path);
        }
    }
}

enum StageOutcome {
    /// Validated single-link regular file copied into `stage_dir` from its validated handle.
    Staged { mode: &'static str, len: u64 },
    /// Missing, directory, symlink, or unsafe relative path (not a regular file).
    NotRegular,
    /// Non-secret regular file refused because it is hard-linked (`nlink > 1`) or failed
    /// handle revalidation; never staged or hashed.
    Refused,
    /// Ignored file exceeded the remaining byte budget; nothing left in `stage_dir`.
    OverCap { len: u64 },
}

#[cfg(test)]
#[derive(Default)]
struct CaptureHooks<'a> {
    on_during_read: Option<&'a mut dyn FnMut(&str)>,
    on_after_stage: Option<&'a mut dyn FnMut()>,
    on_after_stage_ignored: Option<&'a mut dyn FnMut()>,
}

/// Open `rel` inside `dir` without following symlinks, verify single-link ownership on the open
/// handle before AND after streaming its bytes into `stage_dir`, and record the validated Unix
/// executable bit. Git then hashes and stages ONLY from `stage_dir`, never reopening `dir`.
fn stage_validated_file(
    dir: &Path,
    stage_dir: &Path,
    rel: &str,
    max_bytes: Option<u64>,
    #[cfg(test)] hooks: &mut CaptureHooks<'_>,
) -> Result<StageOutcome> {
    use std::io::{ErrorKind, Read};
    let Ok(safe) = safe_rel(rel) else {
        return Ok(StageOutcome::NotRegular);
    };
    if has_symlink_ancestor(dir, &safe) {
        return Ok(StageOutcome::Refused);
    }
    let full = dir.join(&safe);
    let Some(lmeta) = regular_meta(&full) else {
        return Ok(StageOutcome::NotRegular);
    };
    if !is_plain_file_at(&full, &lmeta) {
        return Ok(StageOutcome::Refused);
    }
    if let Some(limit) = max_bytes {
        if lmeta.len() > limit {
            return Ok(StageOutcome::OverCap { len: lmeta.len() });
        }
    }
    let mut open_opts = std::fs::OpenOptions::new();
    open_opts.read(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        open_opts.custom_flags(O_NOFOLLOW);
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        // FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, FILE_FLAG_OPEN_REPARSE_POINT
        open_opts.share_mode(1 | 2 | 4).custom_flags(0x0020_0000);
    }
    let mut src = match open_opts.open(&full) {
        Ok(f) => f,
        Err(e) if e.kind() == ErrorKind::NotFound => return Ok(StageOutcome::NotRegular),
        Err(e) if is_eloop(&e) => return Ok(StageOutcome::Refused),
        Err(e) => return Err(Error::io(full, e)),
    };
    let pre = src.metadata().map_err(|e| Error::io(full.clone(), e))?;
    if !is_plain_file_handle(&src, &pre) || !same_file_identity(&lmeta, &pre) {
        return Ok(StageOutcome::Refused);
    }
    if let Some(limit) = max_bytes {
        if pre.len() > limit {
            return Ok(StageOutcome::OverCap { len: pre.len() });
        }
    }
    let mode = meta_mode(&pre);
    let dst_path = stage_dir.join(&safe);
    if let Some(parent) = dst_path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| Error::io(parent.to_path_buf(), e))?;
    }
    let mut dst_guard = TempFileGuard::new(dst_path.clone());
    let mut dst = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&dst_path)
        .map_err(|e| Error::io(dst_path.clone(), e))?;
    let mut buf = [0u8; 16 * 1024];
    let mut copied = 0u64;
    loop {
        let n = src.read(&mut buf).map_err(|e| Error::io(full.clone(), e))?;
        if n == 0 {
            break;
        }
        copied = copied.saturating_add(n as u64);
        if let Some(limit) = max_bytes {
            if copied > limit {
                drop(dst);
                let actual = src
                    .metadata()
                    .map(|m| m.len())
                    .unwrap_or(0)
                    .max(pre.len())
                    .max(copied);
                return Ok(StageOutcome::OverCap { len: actual });
            }
        }
        dst.write_all(&buf[..n])
            .map_err(|e| Error::io(dst_path.clone(), e))?;
    }
    #[cfg(test)]
    if let Some(hook) = hooks.on_during_read.as_mut() {
        hook(rel);
    }
    let post = src.metadata().map_err(|e| Error::io(full.clone(), e))?;
    if !is_plain_file_handle(&src, &post) {
        drop(dst);
        return Ok(StageOutcome::Refused);
    }
    set_file_mode(&dst, mode);
    dst.flush().map_err(|e| Error::io(dst_path.clone(), e))?;
    drop(dst);
    dst_guard.disarm();
    Ok(StageOutcome::Staged { mode, len: copied })
}

/// Store validated files from `stage_dir` raw and build a tree out of them in a temporary index.
/// Git reads ONLY from `stage_dir`, never reopening paths in the working tree `dir`.
fn tree_of(
    dir: &Path,
    git_dir: &Path,
    stage_dir: &Path,
    state: &Path,
    tag: &str,
    files: &[(String, &'static str)],
    tracked_modes: &HashMap<String, String>,
) -> Result<String> {
    let idx = unique_index(state, tag);
    let result = (|| {
        if !files.is_empty() {
            if let Some((bad, _)) = files.iter().find(|(f, _)| f.contains('\n')) {
                return Err(Error::Refused(format!(
                    "cannot snapshot a file name containing a newline: {bad:?}"
                )));
            }
            let names: Vec<&str> = files.iter().map(|(f, _)| f.as_str()).collect();
            let shas = GitCmd::in_dir(dir)
                .git_dir(git_dir)
                .work_tree(stage_dir)
                .input(Some(names.join("\n").as_bytes()))
                .with_author_identity()
                .run(&["hash-object", "-w", "--no-filters", "--stdin-paths"])?;
            let shas: Vec<String> = String::from_utf8_lossy(&shas)
                .lines()
                .map(str::to_string)
                .collect();
            if shas.len() != files.len() {
                return Err(Error::Protocol(format!(
                    "hash-object returned {} hashes for {} files",
                    shas.len(),
                    files.len()
                )));
            }
            let mut input = Vec::new();
            for ((f, staged_mode), sha) in files.iter().zip(&shas) {
                let mode = match tracked_modes.get(f).map(String::as_str) {
                    Some(m @ ("100644" | "100755")) => m,
                    _ => *staged_mode,
                };
                input.extend_from_slice(format!("{mode} {sha}\t{f}").as_bytes());
                input.push(0);
            }
            git(
                dir,
                &["update-index", "-z", "--index-info"],
                Some(&idx),
                Some(&input),
            )?;
        }
        git_text(dir, &["write-tree"], Some(&idx))
    })();
    let _ = std::fs::remove_file(&idx);
    result
}

/// NUL-terminated paths, the `-z --stdin` input of `update-index`.
fn nul_list<'a>(paths: impl Iterator<Item = &'a str>) -> Vec<u8> {
    let mut v = Vec::new();
    for p in paths {
        v.extend_from_slice(p.as_bytes());
        v.push(0);
    }
    v
}

/// Stage exactly these validated files from `stage_dir` through the repo's filters, leaving the
/// real index alone and never reopening paths in the working tree `dir`.
/// Seed the temporary index with the tracked modes and blobs (e.g. autocrlf needs
/// to know which blobs already contain CRs). Copying the index file would give
/// its cached stats a newer timestamp, hiding same-size edits in the same tick.
/// `core.safecrlf=false` only silences git's line-ending warning or error; it changes no content.
fn staged_tree_of(
    dir: &Path,
    git_dir: &Path,
    stage_dir: &Path,
    state: &Path,
    tag: &str,
    files: &[String],
    tracked: &[String],
) -> Result<String> {
    let idx = unique_index(state, tag);
    let result = (|| {
        let keep: HashSet<&str> = files.iter().map(String::as_str).collect();
        let seed = nul_list(tracked.iter().filter_map(|entry| {
            let (_, path) = entry.split_once('\t')?;
            keep.contains(path).then_some(entry.as_str())
        }));
        if !seed.is_empty() {
            git(
                dir,
                &["update-index", "-z", "--index-info"],
                Some(&idx),
                Some(&seed),
            )?;
        }
        if !files.is_empty() {
            let input = nul_list(files.iter().map(String::as_str));
            GitCmd::in_dir(dir)
                .git_dir(git_dir)
                .work_tree(stage_dir)
                .index(Some(&idx))
                .input(Some(&input))
                .with_author_identity()
                .run(&[
                    "-c",
                    "core.safecrlf=false",
                    "update-index",
                    "--add",
                    "-z",
                    "--stdin",
                ])?;
        }
        git_text(dir, &["write-tree"], Some(&idx))
    })();
    let _ = std::fs::remove_file(&idx);
    result
}

/// The tree that holds a snapshot commit's exact bytes: the tree of the raw ref its message names (`RAW_MARK`), which must
/// exist then, or (a commit made before raw refs existed, which stored raw bytes itself) the commit's own tree.
fn raw_tree_of(dir: &Path, commit_ref: &str) -> Result<String> {
    let msg = git_text(dir, &["log", "-1", "--format=%B", commit_ref, "--"], None)?;
    match msg.lines().find_map(|l| l.strip_prefix(RAW_MARK)) {
        Some(raw) => git_text(
            dir,
            &["rev-parse", "--verify", &format!("{}^{{tree}}", raw.trim())],
            None,
        )
        .map_err(|e| {
            Error::Protocol(format!(
                "{commit_ref} names its exact bytes in {}, which cannot be read: {e}",
                raw.trim()
            ))
        }),
        None => git_text(
            dir,
            &["rev-parse", "--verify", &format!("{commit_ref}^{{tree}}")],
            None,
        ),
    }
}

/// NUL-separated `<meta>\t<path>` records of `ls-tree -z` / `ls-files -s -z`, raw (a path is never re-encoded), with the
/// path decoded only to test it.
fn entries(out: &[u8]) -> Vec<(&[u8], String)> {
    out.split(|b| *b == 0)
        .filter(|e| !e.is_empty())
        .map(|e| {
            let path = e
                .iter()
                .position(|b| *b == b'\t')
                .map(|t| &e[t + 1..])
                .unwrap_or(b"");
            (e, String::from_utf8_lossy(path).into_owned())
        })
        .collect()
}

/// The ONE place an index tree is made fit to store or to restore: `tree` with every secret path
/// (`is_secret_in`) and every hard-linked/refused path (`refused` or `is_hard_linked_on_disk`)
/// left out, plus `extra` (raw `--index-info` records, kept as given).
/// Returns `(filtered_tree, dropped_secrets, dropped_refused)`.
/// When nothing is left out and nothing added, `tree` itself comes back and nothing is written.
fn filter_index_tree(
    dir: &Path,
    state: &Path,
    tag: &str,
    tree: &str,
    refused: &HashSet<String>,
    extra: &[Vec<u8>],
) -> Result<(String, Vec<String>, Vec<String>)> {
    let out = git(
        dir,
        &["ls-tree", "-r", "-z", "--full-tree", tree],
        None,
        None,
    )?;
    let all = entries(&out);
    let mut dropped_secrets = Vec::new();
    let mut dropped_refused = Vec::new();
    let mut drop_flags = Vec::with_capacity(all.len());
    for (_, p) in &all {
        if is_secret_in(dir, p) {
            dropped_secrets.push(p.clone());
            drop_flags.push(true);
        } else if refused.contains(p.as_str()) || is_hard_linked_on_disk(dir, p) {
            dropped_refused.push(p.clone());
            drop_flags.push(true);
        } else {
            drop_flags.push(false);
        }
    }
    if dropped_secrets.is_empty() && dropped_refused.is_empty() && extra.is_empty() {
        return Ok((tree.to_string(), dropped_secrets, dropped_refused));
    }
    let mut input = Vec::new();
    for raw in all
        .iter()
        .zip(&drop_flags)
        .filter(|(_, d)| !**d)
        .map(|((r, _), _)| *r)
        .chain(extra.iter().map(Vec::as_slice))
    {
        input.extend_from_slice(raw); // `ls-tree` lines are a format `--index-info` reads as they are
        input.push(0);
    }
    std::fs::create_dir_all(state).map_err(|e| Error::io(state.to_path_buf(), e))?;
    let idx = unique_index(state, tag);
    let result = (|| {
        if !input.is_empty() {
            git(
                dir,
                &["update-index", "-z", "--index-info"],
                Some(&idx),
                Some(&input),
            )?;
        }
        git_text(dir, &["write-tree"], Some(&idx))
    })();
    let _ = std::fs::remove_file(&idx);
    Ok((result?, dropped_secrets, dropped_refused))
}

pub struct Captured {
    /// What `git add` of the files would store (`staged_tree_of`): the snapshot commit's tree.
    pub tree: String,
    /// The same files' exact bytes (`tree_of`): what rollback compares and restores.
    pub raw_tree: String,
    pub ignored_tree: Option<String>,
    /// Ignored files left out because the size cap was reached.
    pub skipped: Vec<(String, u64)>,
    /// Secret files left out (names only, never content); no object was ever made from them.
    pub secret_skipped: Vec<String>,
    /// Non-secret regular files refused because they are hard-linked (or failed single-link handle
    /// validation); never read, hashed, or stored in any ref.
    pub refused: Vec<String>,
}

fn excluded(rel: &str, opts: &Opts) -> bool {
    let p = Path::new(rel);
    p.components().any(|c| c.as_os_str() == "target")
        || opts.excludes.iter().any(|e| p.starts_with(e))
}

/// Read the working tree's raw bytes into Git objects. Touches nothing but the object store.
pub fn capture(dir: &Path, state: &Path, tag: &str, opts: &Opts) -> Result<Captured> {
    capture_inner(
        dir,
        state,
        tag,
        opts,
        #[cfg(test)]
        &mut CaptureHooks::default(),
    )
}

fn capture_inner(
    dir: &Path,
    state: &Path,
    tag: &str,
    opts: &Opts,
    #[cfg(test)] hooks: &mut CaptureHooks<'_>,
) -> Result<Captured> {
    std::fs::create_dir_all(state).map_err(|e| Error::io(state.to_path_buf(), e))?;
    let raw_git_dir = git_text(dir, &["rev-parse", "--git-dir"], None)?;
    let git_dir = {
        let p = PathBuf::from(&raw_git_dir);
        if p.is_absolute() {
            p
        } else {
            dir.join(p)
        }
    };
    let mut modes = HashMap::new();
    let tracked = list_files(dir, &["ls-files", "-s", "-z"])?;
    for entry in &tracked {
        if let Some((meta, path)) = entry.split_once('\t') {
            modes.insert(
                path.to_string(),
                meta.split(' ').next().unwrap_or("").to_string(),
            );
        }
    }
    let mut files = list_files(dir, &["ls-files", "-z", "-c", "-o", "--exclude-standard"])?;
    files.sort();
    files.dedup();

    let stage_root = TempDirGuard::create(unique_stage_dir(state, tag))?;
    let stage_main = stage_root.0.join("main");
    let stage_ign = stage_root.0.join("ign");

    // Tracked files deleted from disk, symlinks, hard-linked files (nlink > 1, which may alias a
    // secret inode), and secret files are dropped here before any blob is written. Validated files
    // are copied from their verified single-link handle into `stage_main` so git never reopens
    // paths in `dir`.
    let mut secret_skipped: Vec<String> = Vec::new();
    let mut secret_seen: HashSet<String> = HashSet::new();
    let mut refused: Vec<String> = Vec::new();
    let mut staged_main: Vec<(String, &'static str)> = Vec::new();
    for p in files {
        let full = dir.join(&p);
        if regular_meta(&full).is_none() {
            continue;
        }
        if is_secret_in(dir, &p) {
            if secret_seen.insert(p.clone()) {
                secret_skipped.push(p);
            }
            continue;
        }
        match stage_validated_file(
            dir,
            &stage_main,
            &p,
            None,
            #[cfg(test)]
            hooks,
        )? {
            StageOutcome::Staged { mode, .. } => staged_main.push((p, mode)),
            StageOutcome::Refused => refused.push(p),
            StageOutcome::NotRegular | StageOutcome::OverCap { .. } => {}
        }
    }
    #[cfg(test)]
    if let Some(hook) = hooks.on_after_stage.as_deref_mut() {
        hook();
    }
    let staged_main_paths: Vec<String> = staged_main.iter().map(|(p, _)| p.clone()).collect();
    let add_tag = format!("{tag}-add");
    let (raw_tree, tree) = std::thread::scope(|s| {
        let t_raw =
            s.spawn(|| tree_of(dir, &git_dir, &stage_main, state, tag, &staged_main, &modes));
        let t_staged = s.spawn(|| {
            staged_tree_of(
                dir,
                &git_dir,
                &stage_main,
                state,
                &add_tag,
                &staged_main_paths,
                &tracked,
            )
        });
        (
            t_raw
                .join()
                .unwrap_or_else(|_| Err(Error::Protocol("raw tree thread panicked".into()))),
            t_staged
                .join()
                .unwrap_or_else(|_| Err(Error::Protocol("staged tree thread panicked".into()))),
        )
    });
    let raw_tree = raw_tree?;
    let tree = tree?;

    let mut staged_ign: Vec<(String, &'static str)> = Vec::new();
    let mut skipped = Vec::new();
    let mut used = 0u64;
    // Prune `target/` and `opts.excludes` (build/, scratch/, state/) inside git ls-files itself
    // so checkpointing never enumerates thousands of build/scratch artifacts.
    let mut ign_specs: Vec<String> = vec![
        ":(literal,exclude)target".to_string(),
        ":(glob,exclude)**/target".to_string(),
        ":(glob,exclude)**/target/**".to_string(),
    ];
    for ex in &opts.excludes {
        let rel = ex.to_string_lossy().replace('\\', "/");
        let rel = rel.trim_matches('/');
        if !rel.is_empty() {
            ign_specs.push(format!(":(literal,exclude){rel}"));
        }
    }
    let mut ign_args: Vec<&str> = vec![
        "ls-files",
        "-z",
        "-o",
        "-i",
        "--exclude-standard",
        "--",
        ".",
    ];
    ign_args.extend(ign_specs.iter().map(String::as_str));
    for p in list_files(dir, &ign_args)? {
        if excluded(&p, opts) {
            continue;
        }
        let is_secret = is_secret_in(dir, &p);
        if !is_secret && (!opts.capture_ignored || !allowlist_matches(&p, &opts.ignored_allowlist))
        {
            continue;
        }
        let full = dir.join(&p);
        if regular_meta(&full).is_none() {
            continue;
        }
        if is_secret {
            if secret_seen.insert(p.clone()) {
                secret_skipped.push(p);
            }
            continue;
        }
        let remaining = opts.ignored_max_bytes.saturating_sub(used);
        match stage_validated_file(
            dir,
            &stage_ign,
            &p,
            Some(remaining),
            #[cfg(test)]
            hooks,
        )? {
            StageOutcome::Staged { mode, len } => {
                used = used.saturating_add(len);
                staged_ign.push((p, mode));
            }
            StageOutcome::OverCap { len } => skipped.push((p, len)),
            StageOutcome::Refused => refused.push(p),
            StageOutcome::NotRegular => {}
        }
    }
    #[cfg(test)]
    if let Some(hook) = hooks.on_after_stage_ignored.as_deref_mut() {
        hook();
    }
    let ignored_tree = if staged_ign.is_empty() {
        None
    } else {
        Some(tree_of(
            dir,
            &git_dir,
            &stage_ign,
            state,
            &format!("{tag}-ign"),
            &staged_ign,
            &HashMap::new(),
        )?)
    };
    drop(stage_root);
    secret_skipped.sort();
    secret_skipped.dedup();
    refused.sort();
    refused.dedup();
    Ok(Captured {
        tree,
        raw_tree,
        ignored_tree,
        skipped,
        secret_skipped,
        refused,
    })
}

/// Describe the original checkpoint, even if the allowlist changed before recovery.
pub(crate) fn ignored_coverage(ignored_ref: &str) -> String {
    if ignored_ref.is_empty() {
        "ignored files: none saved in this checkpoint. Rollback cannot restore their previous contents.".into()
    } else {
        format!("ignored files: only paths in {ignored_ref} were saved for rollback.")
    }
}

pub struct Checkpoint {
    pub ref_name: String,
    pub commit: String,
    pub ignored_ref: Option<String>,
    pub skipped: Vec<(String, u64)>,
    /// Secret files not captured, by name.
    pub secret_skipped: Vec<String>,
    /// Non-secret files refused at checkpoint time (pre-existing hard links in working tree or index).
    pub refused: Vec<String>,
    /// Tree of the real index at the time, kept reachable under `refs/broadsword/index/<id>`.
    pub index_tree: Option<String>,
}

pub fn checkpoint(dir: &Path, state: &Path, id: &str, opts: &Opts) -> Result<Checkpoint> {
    let cap = capture(dir, state, id, opts)?;
    let parent = head(dir);
    // Prepare the filtered index tree BEFORE publishing the checkpoint commit so any staged
    // hard-linked entries excluded from `index_tree` are also pinned in `REFUSED_MARK`.
    // `write-tree` only writes tree objects; it does not modify the index. It fails on unmerged
    // entries: then none is kept.
    let mut secret_skipped = cap.secret_skipped;
    let mut refused = cap.refused;
    let refused_set: HashSet<String> = refused.iter().cloned().collect();
    let prepared_index = match git_text(dir, &["write-tree"], None)
        .ok()
        .filter(|t| !t.is_empty())
    {
        Some(t) => {
            let (t, dropped_secrets, dropped_refused) =
                filter_index_tree(dir, state, &format!("{id}-idx"), &t, &refused_set, &[])?;
            secret_skipped.extend(dropped_secrets);
            refused.extend(dropped_refused);
            Some(t)
        }
        None => None,
    };
    secret_skipped.sort();
    secret_skipped.dedup();
    refused.sort();
    refused.dedup();

    let ignored_ref = match &cap.ignored_tree {
        Some(t) => {
            let c = commit_tree(
                dir,
                t,
                None,
                &format!("broadsword checkpoint of ignored files {id}"),
            )?;
            let r = format!("{CHECKPOINT_IGNORED_REFS}/{id}");
            create_ref(dir, &r, &c)?;
            Some(r)
        }
        None => None,
    };
    // The exact bytes first (publish_snapshot): a checkpoint ref that exists always has its raw ref (rollback refuses without it).
    let raw_ref = format!("{CHECKPOINT_RAW_REFS}/{id}");
    let ref_name = format!("{CHECKPOINT_REFS}/{id}");
    // The record pins this commit. Bind the separate raw, ignored, and refused data
    // to it as well, so retargeted refs or edited records cannot change restore coverage.
    let mut title = format!(
        "broadsword checkpoint {id}\n\n{TREE_MARK}{} {}",
        cap.raw_tree,
        cap.ignored_tree.as_deref().unwrap_or("-")
    );
    for p in &refused {
        title.push('\n');
        title.push_str(REFUSED_MARK);
        title.push_str(&escape_mark(p));
    }
    let commit = publish_snapshot(
        dir,
        &ref_name,
        &raw_ref,
        &cap.tree,
        &cap.raw_tree,
        parent.as_deref(),
        &title,
    )?;
    let index_tree = match prepared_index {
        Some(t) => {
            let c = commit_tree(
                dir,
                &t,
                parent.as_deref(),
                &format!("broadsword index at checkpoint {id}"),
            )?;
            create_ref(dir, &format!("{INDEX_REFS}/{id}"), &c)?;
            Some(t)
        }
        None => None,
    };
    Ok(Checkpoint {
        ref_name,
        commit,
        ignored_ref,
        skipped: cap.skipped,
        secret_skipped,
        refused,
        index_tree,
    })
}

pub struct Rollback {
    pub interrupted_ref: String,
    pub interrupted_ignored_ref: Option<String>,
    /// The real index as it was just before rollback replaced it.
    pub interrupted_index_ref: Option<String>,
    pub restored: usize,
    pub removed: usize,
    pub ignored_restored: usize,
    /// Paths rollback did not restore or remove safely: restoring/removing them would overwrite or
    /// delete bytes this attempt did not capture, or a refused hard-linked path was left untouched.
    pub not_restored: Vec<String>,
    /// Ignored files the checkpoint itself skipped (over the cap) that are missing or changed now.
    pub not_protected: Vec<String>,
    /// Paths rollback would have restored or deleted but left exactly as they are because they are (or now name) a
    /// secret file. Never silent: `recover` prints each one.
    pub secret_skipped: Vec<String>,
    /// Secret paths whose index entries rollback left exactly as they are (staged now, or in the checkpoint's index tree
    /// and so never restored from it). Never silent: `recover` prints each one.
    pub index_secrets: Vec<String>,
    /// Non-secret hard-linked paths refused during rollback-time capture (`cap.refused`).
    /// Never silent: every one is also added to `not_restored` and printed by `recover`.
    pub refused: Vec<String>,
}

fn safe_rel(p: &str) -> Result<PathBuf> {
    let path = Path::new(p);
    // A `:` would name an NTFS stream or a drive (`.env:s`, `C:x`): never a plain file inside the project.
    if path
        .components()
        .all(|c| matches!(c, Component::Normal(n) if !n.to_string_lossy().contains(':')))
    {
        Ok(path.to_path_buf())
    } else {
        Err(Error::Refused(format!(
            "refusing unsafe path from git: {p}"
        )))
    }
}

/// One line of `diff-tree --raw -z`: what it takes to go from the first tree to the second.
struct Change {
    status: char,
    #[cfg_attr(not(unix), allow(dead_code))] // only unix sets the executable bit
    mode: String,
    sha: String,
    path: String,
}

/// A path that is (or now names) a secret is left out and added to `secret_skipped`: a delete (`D`: the path exists now)
/// is judged by `is_secret_in`, a restore from the checkpoint tree by `is_secret_to_restore`.
fn changes(
    dir: &Path,
    from: &str,
    to: &str,
    secret_skipped: &mut Vec<String>,
) -> Result<Vec<Change>> {
    let out = git(
        dir,
        &["diff-tree", "-r", "--no-renames", "--raw", "-z", from, to],
        None,
        None,
    )?;
    let out = String::from_utf8_lossy(&out).into_owned();
    let mut toks = out.split('\0').filter(|t| !t.is_empty());
    let mut v = Vec::new();
    while let (Some(meta), Some(path)) = (toks.next(), toks.next()) {
        let f: Vec<&str> = meta.trim_start_matches(':').split(' ').collect();
        if f.len() < 5 {
            return Err(Error::Protocol(format!(
                "unexpected diff-tree line: {meta}"
            )));
        }
        let status = f[4].chars().next().unwrap_or('M');
        let secret = if status == 'D' {
            is_secret_in(dir, path)
        } else {
            is_secret_to_restore(dir, path)
        };
        if secret {
            // never restored or deleted (a checkpoint made before this rule may hold one, or the name now resolves to one)
            if !secret_skipped.iter().any(|s| s == path) {
                secret_skipped.push(path.to_string());
            }
            continue;
        }
        v.push(Change {
            status,
            mode: f[1].to_string(),
            sha: f[3].to_string(),
            path: path.to_string(),
        });
    }
    Ok(v)
}

/// path -> blob id of every file in a tree.
fn tree_blobs(dir: &Path, tree: &str) -> Result<HashMap<String, String>> {
    let out = git(dir, &["ls-tree", "-r", "-z", tree], None, None)?;
    let mut m = HashMap::new();
    for entry in String::from_utf8_lossy(&out)
        .split('\0')
        .filter(|e| !e.is_empty())
    {
        if let Some((meta, path)) = entry.split_once('\t') {
            if let Some(sha) = meta.split(' ').nth(2) {
                m.insert(path.to_string(), sha.to_string());
            }
        }
    }
    Ok(m)
}

fn unique_restore_temp(parent: &Path) -> PathBuf {
    static N: AtomicU64 = AtomicU64::new(0);
    parent.join(format!(
        ".broadsword-restore-{}-{}.tmp",
        std::process::id(),
        N.fetch_add(1, Ordering::Relaxed)
    ))
}

#[cfg(any(target_os = "linux", target_os = "macos"))]
fn path_cstr(p: &Path) -> std::io::Result<std::ffi::CString> {
    use std::os::unix::ffi::OsStrExt;
    std::ffi::CString::new(p.as_os_str().as_bytes()).map_err(|_| {
        std::io::Error::new(std::io::ErrorKind::InvalidInput, "path contains NUL byte")
    })
}

/// Atomically exchange two directory entries on Linux (`renameat2(RENAME_EXCHANGE)`),
/// preserving any concurrently replaced entry at `b` under `a` instead of destroying it.
#[cfg(target_os = "linux")]
fn exchange_paths(a: &Path, b: &Path) -> std::io::Result<()> {
    use core::ffi::{c_char, c_int, c_uint};
    const AT_FDCWD: c_int = -100;
    const RENAME_EXCHANGE: c_uint = 1 << 1;
    extern "C" {
        fn renameat2(
            olddirfd: c_int,
            oldpath: *const c_char,
            newdirfd: c_int,
            newpath: *const c_char,
            flags: c_uint,
        ) -> c_int;
    }
    let a_c = path_cstr(a)?;
    let b_c = path_cstr(b)?;
    // SAFETY: `a_c` and `b_c` are valid NUL-terminated C strings for the duration of the call.
    let rc = unsafe {
        renameat2(
            AT_FDCWD,
            a_c.as_ptr(),
            AT_FDCWD,
            b_c.as_ptr(),
            RENAME_EXCHANGE,
        )
    };
    if rc == 0 {
        Ok(())
    } else {
        Err(std::io::Error::last_os_error())
    }
}

/// Move `from` to `to` only if `to` does not exist (`renameat2(RENAME_NOREPLACE)`).
#[cfg(target_os = "linux")]
fn rename_noreplace(from: &Path, to: &Path) -> std::io::Result<()> {
    use core::ffi::{c_char, c_int, c_uint};
    const AT_FDCWD: c_int = -100;
    const RENAME_NOREPLACE: c_uint = 1 << 0;
    extern "C" {
        fn renameat2(
            olddirfd: c_int,
            oldpath: *const c_char,
            newdirfd: c_int,
            newpath: *const c_char,
            flags: c_uint,
        ) -> c_int;
    }
    let from_c = path_cstr(from)?;
    let to_c = path_cstr(to)?;
    // SAFETY: `from_c` and `to_c` are valid NUL-terminated C strings for the duration of the call.
    let rc = unsafe {
        renameat2(
            AT_FDCWD,
            from_c.as_ptr(),
            AT_FDCWD,
            to_c.as_ptr(),
            RENAME_NOREPLACE,
        )
    };
    if rc == 0 {
        Ok(())
    } else {
        Err(std::io::Error::last_os_error())
    }
}

/// Atomically exchange two directory entries on macOS (`renamex_np(RENAME_SWAP)`).
#[cfg(target_os = "macos")]
fn exchange_paths(a: &Path, b: &Path) -> std::io::Result<()> {
    use core::ffi::{c_char, c_int, c_uint};
    const RENAME_SWAP: c_uint = 0x0000_0002;
    extern "C" {
        fn renamex_np(from: *const c_char, to: *const c_char, flags: c_uint) -> c_int;
    }
    let a_c = path_cstr(a)?;
    let b_c = path_cstr(b)?;
    // SAFETY: `a_c` and `b_c` are valid NUL-terminated C strings for the duration of the call.
    let rc = unsafe { renamex_np(a_c.as_ptr(), b_c.as_ptr(), RENAME_SWAP) };
    if rc == 0 {
        Ok(())
    } else {
        Err(std::io::Error::last_os_error())
    }
}

/// Move `from` to `to` only if `to` does not exist (`renamex_np(RENAME_EXCL)`).
#[cfg(target_os = "macos")]
fn rename_noreplace(from: &Path, to: &Path) -> std::io::Result<()> {
    use core::ffi::{c_char, c_int, c_uint};
    const RENAME_EXCL: c_uint = 0x0000_0004;
    extern "C" {
        fn renamex_np(from: *const c_char, to: *const c_char, flags: c_uint) -> c_int;
    }
    let from_c = path_cstr(from)?;
    let to_c = path_cstr(to)?;
    // SAFETY: `from_c` and `to_c` are valid NUL-terminated C strings for the duration of the call.
    let rc = unsafe { renamex_np(from_c.as_ptr(), to_c.as_ptr(), RENAME_EXCL) };
    if rc == 0 {
        Ok(())
    } else {
        Err(std::io::Error::last_os_error())
    }
}

/// Other Unix targets without a verified atomic exchange fail closed rather than destroying
/// a concurrently replaced file with path-based `rename`.
#[cfg(all(unix, not(any(target_os = "linux", target_os = "macos"))))]
fn exchange_paths(_a: &Path, _b: &Path) -> std::io::Result<()> {
    Err(std::io::Error::from(std::io::ErrorKind::Unsupported))
}

#[cfg(all(unix, not(any(target_os = "linux", target_os = "macos"))))]
fn rename_noreplace(_from: &Path, _to: &Path) -> std::io::Result<()> {
    Err(std::io::Error::from(std::io::ErrorKind::Unsupported))
}

#[cfg(windows)]
fn mark_delete_on_close(file: &std::fs::File, full: &Path) -> Result<()> {
    use std::os::windows::io::AsRawHandle;
    #[link(name = "kernel32")]
    extern "system" {
        fn SetFileInformationByHandle(
            file: std::os::windows::io::RawHandle,
            class: i32,
            info: *mut u8,
            len: u32,
        ) -> i32;
    }
    // SAFETY: a live DELETE handle and a one-byte FILE_DISPOSITION_INFO
    // for FileDispositionInfo (4). Delete on close, without reopening the path.
    let mut delete = 1u8;
    if unsafe { SetFileInformationByHandle(file.as_raw_handle(), 4, &mut delete, 1) } == 0 {
        return Err(Error::io(
            full.to_path_buf(),
            std::io::Error::last_os_error(),
        ));
    }
    Ok(())
}

#[cfg(windows)]
fn move_file_no_replace(from: &Path, to: &Path) -> Result<()> {
    #[link(name = "kernel32")]
    extern "system" {
        fn MoveFileW(existing: *const u16, new: *const u16) -> i32;
    }
    let from_w = verbatim_wide(from).ok_or_else(|| {
        Error::io(
            from.to_path_buf(),
            std::io::Error::new(std::io::ErrorKind::InvalidInput, "invalid temp path"),
        )
    })?;
    let to_w = verbatim_wide(to).ok_or_else(|| {
        Error::io(
            to.to_path_buf(),
            std::io::Error::new(std::io::ErrorKind::InvalidInput, "invalid target path"),
        )
    })?;
    // SAFETY: both `from_w` and `to_w` are NUL-terminated UTF-16 paths.
    if unsafe { MoveFileW(from_w.as_ptr(), to_w.as_ptr()) } == 0 {
        return Err(Error::io(to.to_path_buf(), std::io::Error::last_os_error()));
    }
    Ok(())
}

enum CheckedTarget {
    /// Target did not exist on disk and was not in `snapshot`; newly created single-link handle.
    Created(std::fs::File),
    /// Target existed on disk, matched `snapshot` bytes, and passed single-link revalidation.
    /// Held open without write access (Unix read-only, Windows GENERIC_READ|DELETE with
    /// FILE_SHARE_READ) until replaced with a brand-new inode or unlinked — never written through.
    Existing {
        file: std::fs::File,
        #[cfg(unix)]
        meta: std::fs::Metadata,
    },
}

/// The ONE place where rollback changes the working tree. Every file write, file delete and folder
/// delete goes through it. Before acting on a path it checks this attempt's snapshots (tracked,
/// untracked and ignored together): the action is allowed only if the path does not exist on disk, or
/// the file's bytes right now (compared raw) equal the snapshot's blob for that path, so nothing whose
/// bytes are in no ref is ever overwritten or deleted. Existing files are always replaced with a
/// fresh inode (atomic exchange on Unix verifying the swapped-out inode, delete-on-close +
/// MoveFileW on Windows) after revalidating single-link ownership, so rollback never writes through
/// a shared inode and never destroys a concurrently replaced file. Folders are only removed
/// when empty. Anything else is skipped and listed in `skipped`.
#[cfg(test)]
type GuardHook<'a> = Box<dyn FnMut(&str) + 'a>;

struct Guard<'a> {
    dir: &'a Path,
    snapshot: HashMap<String, String>,
    prefetched_blobs: HashMap<String, Vec<u8>>,
    skipped: Vec<String>,
    /// Paths left alone because they are (or now name) a secret file.
    secret_skipped: Vec<String>,
    #[cfg(test)]
    on_during_compare: Option<GuardHook<'a>>,
    #[cfg(test)]
    on_before_replace: Option<GuardHook<'a>>,
}

impl<'a> Guard<'a> {
    fn new(dir: &'a Path, snapshot: HashMap<String, String>, secret_skipped: Vec<String>) -> Self {
        Self {
            dir,
            snapshot,
            prefetched_blobs: HashMap::new(),
            skipped: Vec::new(),
            secret_skipped,
            #[cfg(test)]
            on_during_compare: None,
            #[cfg(test)]
            on_before_replace: None,
        }
    }

    fn prefetch(&mut self, paths: &[&str], blob_shas: &[&str]) -> Result<()> {
        // Cache only immutable Git blobs. A hash of a working file at this
        // point says nothing about its contents when its turn comes.
        let mut unique_shas: Vec<&str> = blob_shas
            .iter()
            .copied()
            .filter(|s| !s.is_empty() && !self.prefetched_blobs.contains_key(*s))
            .collect();
        // Bound the additional cache for the interrupted side of the diff.
        // Larger blobs are fetched individually when checking the open file.
        let mut current: Vec<_> = paths
            .iter()
            .filter_map(|path| self.snapshot.get(*path).map(String::as_str))
            .collect();
        current.sort_unstable();
        current.dedup();
        let mut remaining = 16 * MB;
        for (&sha, size) in current.iter().zip(cat_file_sizes(self.dir, &current)?) {
            if let Some(size) = size.filter(|&size| size <= remaining) {
                remaining -= size;
                unique_shas.push(sha);
            }
        }
        unique_shas.sort_unstable();
        unique_shas.dedup();
        if !unique_shas.is_empty() {
            let blobs = cat_file_batch(self.dir, &unique_shas)?;
            for (sha, bytes) in unique_shas.into_iter().zip(blobs) {
                self.prefetched_blobs.insert(sha.to_string(), bytes);
            }
        }
        Ok(())
    }

    fn blob(&self, sha: &str) -> Result<std::borrow::Cow<'_, [u8]>> {
        match self.prefetched_blobs.get(sha) {
            Some(bytes) => Ok(std::borrow::Cow::Borrowed(bytes)),
            None => Ok(std::borrow::Cow::Owned(git(
                self.dir,
                &["cat-file", "blob", sha],
                None,
                None,
            )?)),
        }
    }

    /// Validate a target path on an open non-writing handle, comparing raw bytes against the
    /// snapshot and revalidating single-link ownership AFTER comparison. Never opens an existing
    /// file for writing and never truncates on open.
    fn checked_target(
        &mut self,
        rel: &str,
        rel_path: &Path,
        remove: bool,
    ) -> Result<Option<CheckedTarget>> {
        use std::io::{ErrorKind, Read};
        if has_symlink_ancestor(self.dir, rel_path) {
            return Ok(None);
        }
        let full = self.dir.join(rel_path);
        let io = |e| Error::io(full.clone(), e);
        let lmeta = match full.symlink_metadata() {
            Err(e) if e.kind() == ErrorKind::NotFound => {
                if remove || self.snapshot.contains_key(rel) {
                    return Ok(None);
                }
                if let Some(parent) = full.parent() {
                    std::fs::create_dir_all(parent).map_err(io)?;
                }
                let mut create = std::fs::OpenOptions::new();
                create.write(true).create_new(true);
                #[cfg(unix)]
                {
                    use std::os::unix::fs::OpenOptionsExt;
                    create.custom_flags(O_NOFOLLOW);
                }
                #[cfg(windows)]
                std::os::windows::fs::OpenOptionsExt::share_mode(&mut create, 1);
                return match create.open(&full) {
                    Ok(file) => {
                        let meta = file.metadata().map_err(io)?;
                        if !is_plain_file_handle(&file, &meta) {
                            return Ok(None);
                        }
                        Ok(Some(CheckedTarget::Created(file)))
                    }
                    Err(e) if e.kind() == ErrorKind::AlreadyExists || is_eloop(&e) => Ok(None),
                    Err(e) => Err(io(e)),
                };
            }
            Err(e) => return Err(io(e)),
            Ok(m) if !is_plain_file_at(&full, &m) => return Ok(None),
            Ok(m) => m,
        };
        let Some(sha) = self.snapshot.get(rel).cloned() else {
            return Ok(None);
        };
        let original = self.blob(&sha)?.into_owned();
        let mut opts = std::fs::OpenOptions::new();
        opts.read(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.custom_flags(O_NOFOLLOW);
        }
        #[cfg(windows)]
        {
            use std::os::windows::fs::OpenOptionsExt;
            // FILE_SHARE_READ, FILE_FLAG_OPEN_REPARSE_POINT, GENERIC_READ | DELETE
            // Excludes competing writes and renames until closed; never opens for write.
            opts.share_mode(1)
                .custom_flags(0x0020_0000)
                .access_mode(0x8000_0000 | 0x0001_0000);
        }
        let mut file = match opts.open(&full) {
            Ok(f) => f,
            Err(e) if is_eloop(&e) => return Ok(None),
            Err(e) => return Err(io(e)),
        };
        let pre = file.metadata().map_err(io)?;
        if !is_plain_file_handle(&file, &pre)
            || !same_file_identity(&lmeta, &pre)
            || pre.len() != original.len() as u64
        {
            return Ok(None);
        }
        let mut buffer = [0u8; 8192];
        #[cfg(test)]
        let mut fired_compare = false;
        for chunk in original.chunks(buffer.len()) {
            let buf = &mut buffer[..chunk.len()];
            match file.read_exact(buf) {
                Ok(()) => {}
                Err(e) if e.kind() == ErrorKind::UnexpectedEof => return Ok(None),
                Err(e) => return Err(io(e)),
            }
            if buf != chunk {
                return Ok(None);
            }
            #[cfg(test)]
            if !fired_compare {
                fired_compare = true;
                if let Some(hook) = self.on_during_compare.as_deref_mut() {
                    hook(rel);
                }
            }
        }
        #[cfg(test)]
        if !fired_compare {
            if let Some(hook) = self.on_during_compare.as_deref_mut() {
                hook(rel);
            }
        }
        let mut extra = [0u8; 1];
        if file.read(&mut extra).map_err(io)? != 0 {
            return Ok(None);
        }
        // Revalidate single-link ownership and path identity AFTER byte comparison.
        let post = file.metadata().map_err(io)?;
        if !is_plain_file_handle(&file, &post) || post.len() != original.len() as u64 {
            return Ok(None);
        }
        #[cfg(unix)]
        {
            let Ok(now_lmeta) = full.symlink_metadata() else {
                return Ok(None);
            };
            if !is_plain_file_at(&full, &now_lmeta) || !same_file_identity(&pre, &now_lmeta) {
                return Ok(None);
            }
        }
        Ok(Some(CheckedTarget::Existing {
            file,
            #[cfg(unix)]
            meta: pre,
        }))
    }

    fn secret_skip(&mut self, rel: &str) {
        if !self.secret_skipped.iter().any(|s| s == rel) {
            self.secret_skipped.push(rel.to_string());
        }
    }

    fn skip(&mut self, rel: &str) {
        if !self.skipped.iter().any(|s| s == rel) {
            self.skipped.push(rel.to_string());
        }
    }

    /// Write the blob of `c` to its path. Ok(true) = written, Ok(false) = skipped.
    fn write(&mut self, c: &Change) -> Result<bool> {
        if is_secret_to_restore(self.dir, &c.path) {
            self.secret_skip(&c.path); // never written
            return Ok(false);
        }
        let rel_path = safe_rel(&c.path)?;
        let full = self.dir.join(&rel_path);
        let Some(target) = self.checked_target(&c.path, &rel_path, false)? else {
            self.skip(&c.path);
            return Ok(false);
        };
        let bytes = self.blob(&c.sha)?.into_owned();
        match target {
            CheckedTarget::Created(mut file) => {
                file.write_all(&bytes)
                    .and_then(|()| file.set_len(bytes.len() as u64))
                    .map_err(|e| Error::io(full.clone(), e))?;
                set_file_mode(&file, &c.mode);
                Ok(true)
            }
            CheckedTarget::Existing {
                file,
                #[cfg(unix)]
                meta,
            } => {
                let parent = full.parent().unwrap_or(self.dir);
                let tmp_path = unique_restore_temp(parent);
                let mut tmp_guard = TempFileGuard::new(tmp_path.clone());
                let mut tmp_file = std::fs::OpenOptions::new()
                    .write(true)
                    .create_new(true)
                    .open(&tmp_path)
                    .map_err(|e| Error::io(tmp_path.clone(), e))?;
                tmp_file
                    .write_all(&bytes)
                    .map_err(|e| Error::io(tmp_path.clone(), e))?;
                set_file_mode(&tmp_file, &c.mode);
                tmp_file
                    .flush()
                    .map_err(|e| Error::io(tmp_path.clone(), e))?;
                drop(tmp_file);

                // Final revalidation on the still-open target handle right before replacement.
                let final_meta = file.metadata().map_err(|e| Error::io(full.clone(), e))?;
                if !is_plain_file_handle(&file, &final_meta) {
                    self.skip(&c.path);
                    return Ok(false);
                }
                #[cfg(unix)]
                {
                    let Ok(now_lmeta) = full.symlink_metadata() else {
                        self.skip(&c.path);
                        return Ok(false);
                    };
                    if !is_plain_file_at(&full, &now_lmeta)
                        || !same_file_identity(&meta, &now_lmeta)
                    {
                        self.skip(&c.path);
                        return Ok(false);
                    }
                }
                #[cfg(test)]
                if let Some(hook) = self.on_before_replace.as_deref_mut() {
                    hook(&c.path);
                }
                // Replace the directory entry with `tmp_path`'s fresh inode: never write a byte
                // through `file`'s existing inode, and never destroy a concurrently replaced entry.
                #[cfg(windows)]
                {
                    mark_delete_on_close(&file, &full)?;
                    drop(file);
                    move_file_no_replace(&tmp_path, &full)?;
                    tmp_guard.disarm();
                }
                #[cfg(unix)]
                {
                    match exchange_paths(&tmp_path, &full) {
                        Ok(()) => {}
                        Err(e)
                            if matches!(
                                e.kind(),
                                std::io::ErrorKind::NotFound
                                    | std::io::ErrorKind::Unsupported
                                    | std::io::ErrorKind::InvalidInput
                            ) =>
                        {
                            self.skip(&c.path);
                            return Ok(false);
                        }
                        Err(e) => return Err(Error::io(full.clone(), e)),
                    }
                    // Verify the entry atomically swapped out of `full` (now at `tmp_path`) is
                    // still the exact checked single-link inode (`same_file_identity`, `nlink == 1`,
                    // matching length). If anything replaced or hard-linked `full` in the race
                    // window, swap it back untouched and skip the path.
                    let swapped_matches = tmp_path.symlink_metadata().ok().is_some_and(|swapped| {
                        is_plain_file_at(&tmp_path, &swapped)
                            && same_file_identity(&meta, &swapped)
                            && swapped.len() == meta.len()
                    });
                    if !swapped_matches {
                        if let Err(back_err) = exchange_paths(&tmp_path, &full) {
                            if rename_noreplace(&tmp_path, &full).is_ok() {
                                tmp_guard.disarm();
                                self.skip(&c.path);
                                return Ok(false);
                            }
                            // Keep `tmp_path` intact: it still holds the concurrently replaced entry.
                            tmp_guard.disarm();
                            return Err(Error::Protocol(format!(
                                "could not restore concurrently replaced `{}` from `{}`: {back_err}",
                                full.display(),
                                tmp_path.display()
                            )));
                        }
                        self.skip(&c.path);
                        return Ok(false);
                    }
                    // `tmp_path` now holds the verified, already-saved old single-link inode.
                    let _ = std::fs::remove_file(&tmp_path);
                    tmp_guard.disarm();
                    drop(file);
                }
                #[cfg(not(any(unix, windows)))]
                {
                    let _ = (&file, &mut tmp_guard);
                    self.skip(&c.path);
                    return Ok(false);
                }
                Ok(true)
            }
        }
    }

    /// Delete a file the job added (its bytes are in the snapshot), then the folders that leaves empty.
    fn remove(&mut self, rel: &str) -> Result<bool> {
        if is_secret_in(self.dir, rel) {
            self.secret_skip(rel); // never deleted
            return Ok(false);
        }
        let rel_path = safe_rel(rel)?;
        let full = self.dir.join(&rel_path);
        let Some(CheckedTarget::Existing {
            file,
            #[cfg(unix)]
            meta,
        }) = self.checked_target(rel, &rel_path, true)?
        else {
            // A dangling link is still a replacement at this path.
            match full.symlink_metadata() {
                Ok(_) => self.skip(rel),
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                Err(e) => return Err(Error::io(full, e)),
            }
            return Ok(false);
        };
        // Final revalidation right before unlink.
        let final_meta = file.metadata().map_err(|e| Error::io(full.clone(), e))?;
        if !is_plain_file_handle(&file, &final_meta) {
            self.skip(rel);
            return Ok(false);
        }
        #[cfg(windows)]
        mark_delete_on_close(&file, &full)?;
        #[cfg(not(windows))]
        {
            #[cfg(unix)]
            {
                let Ok(now_lmeta) = full.symlink_metadata() else {
                    self.skip(rel);
                    return Ok(false);
                };
                if !is_plain_file_at(&full, &now_lmeta) || !same_file_identity(&meta, &now_lmeta) {
                    self.skip(rel);
                    return Ok(false);
                }
            }
            std::fs::remove_file(&full).map_err(|e| Error::io(full.clone(), e))?;
        }
        drop(file);
        let mut parent = full.parent();
        while let Some(d) = parent {
            if d == self.dir || !self.remove_empty_dir(d) {
                break;
            }
            parent = d.parent();
        }
        Ok(true)
    }

    /// Remove a folder only if it is empty (never recursive).
    fn remove_empty_dir(&self, d: &Path) -> bool {
        std::fs::read_dir(d)
            .map(|mut e| e.next().is_none())
            .unwrap_or(false)
            && std::fs::remove_dir(d).is_ok()
    }
}

/// Roll a project's working tree back to its checkpoint.
/// 1. Snapshot the CURRENT state (including eligible opted-in ignored files) into brand-new refs `interrupted/<id>/<attempt>` (what `git add`
///    would store) and `interrupted-raw/<id>/<attempt>` (the exact bytes); every attempt gets new refs, created only if
///    absent and read back before any file is touched. Every comparison and restore below uses the exact bytes: this
///    attempt's raw tree and the checkpoint's (`raw_tree_of`). What to delete and restore is computed from this attempt's snapshot,
///    so edits made after an earlier failed attempt are kept too.
/// 2. Files that exist now but not in the checkpoint (new non-ignored files) are deleted; they are
///    saved. Files that differ from, or are missing since, the checkpoint are restored byte for byte.
/// 3. Ignored files in the checkpoint that changed or were deleted are restored; ignored files the job
///    created are left in place. Only eligible files make it into the interrupted ignored snapshot.
/// 4. The real index goes back to what it was at the checkpoint (or to HEAD if none was recorded), except that the
///    entries of secret paths stay as they are now (see `is_secret_path`).
///
/// HEAD and the branch are never touched. Empty folders are neither restored nor removed.
#[allow(clippy::too_many_arguments)] // each argument is one recorded fact about the job; a struct would only rename them
pub fn rollback(
    dir: &Path,
    state: &Path,
    id: &str,
    checkpoint_ref: &str,
    checkpoint_ignored_ref: Option<&str>,
    checkpoint_skipped: &[(String, u64)],
    index_tree: Option<&str>,
    opts: &Opts,
) -> Result<Rollback> {
    let trees = RestoreTrees {
        files: raw_tree_of(dir, checkpoint_ref)?,
        ignored: checkpoint_ignored_ref
            .map(|name| {
                git_text(
                    dir,
                    &["rev-parse", "--verify", &format!("{name}^{{tree}}")],
                    None,
                )
            })
            .transpose()?,
        refused: refused_of(dir, checkpoint_ref)?,
    };
    rollback_trees(dir, state, id, trees, checkpoint_skipped, index_tree, opts)
}

pub(crate) fn rollback_trees(
    dir: &Path,
    state: &Path,
    id: &str,
    trees: RestoreTrees,
    checkpoint_skipped: &[(String, u64)],
    index_tree: Option<&str>,
    opts: &Opts,
) -> Result<Rollback> {
    let cap = capture(dir, state, &format!("{id}-int"), opts)?;
    let parent = head(dir);
    let ignored_commit = match &cap.ignored_tree {
        Some(t) => Some(commit_tree(
            dir,
            t,
            None,
            &format!("broadsword interrupted ignored files of {id}"),
        )?),
        None => None,
    };
    let title = format!("broadsword interrupted work of {id}");
    let mut attempt = 0u32;
    let (interrupted_ref, interrupted_ignored_ref) = loop {
        attempt += 1;
        let r = format!("{INTERRUPTED_REFS}/{id}/{attempt}");
        let raw_ref = format!("{INTERRUPTED_RAW_REFS}/{id}/{attempt}");
        // raw ref first, then the snapshot ref (publish_snapshot), both before any file is touched
        match publish_snapshot(
            dir,
            &r,
            &raw_ref,
            &cap.tree,
            &cap.raw_tree,
            parent.as_deref(),
            &title,
        ) {
            Ok(_) => {
                let ri = match &ignored_commit {
                    Some(c) => {
                        let ri = format!("{INTERRUPTED_IGNORED_REFS}/{id}/{attempt}");
                        create_ref(dir, &ri, c)?;
                        Some(ri)
                    }
                    None => None,
                };
                break (r, ri);
            }
            Err(e) if (ref_exists(dir, &raw_ref) || ref_exists(dir, &r)) && attempt < 10_000 => {
                let _ = e; // an earlier attempt owns this number (its raw ref or its snapshot ref): try the next one
            }
            Err(e) => return Err(e),
        }
    };

    let apply = || -> Result<Rollback> {
        // Rollback compares and restores EXACT bytes only: the checkpoint's raw tree against this attempt's raw tree.
        let ckpt_tree = &trees.files;
        let ckpt_refused_set: HashSet<&str> = trees.refused.iter().map(String::as_str).collect();
        // Every secret file in the folder right now (this attempt's capture lists them by name only, before any blob is made:
        // tracked, untracked or ignored, the job's new ones included) is left exactly as it is, and named.
        let mut secret_skipped = cap.secret_skipped.clone();
        let mut main = changes(dir, &cap.raw_tree, ckpt_tree, &mut secret_skipped)?;
        let mut ignored = match (&trees.ignored, &cap.ignored_tree) {
            (Some(ckpt_ign), now) => {
                let now = match now {
                    Some(t) => t.clone(),
                    None => git_text(dir, &["mktree"], None)?, // empty tree: everything in the checkpoint is "missing"
                };
                changes(dir, &now, ckpt_ign, &mut secret_skipped)?
            }
            (None, _) => Vec::new(),
        };
        // Paths refused at checkpoint time (pre-existing hard links) were omitted from the
        // checkpoint trees: never treat a replacement ordinary file at such a path as newly
        // created, and never silently claim full rollback succeeded.
        main.retain(|c| !ckpt_refused_set.contains(c.path.as_str()));
        ignored.retain(|c| !ckpt_refused_set.contains(c.path.as_str()));
        // A job can unignore a checkpointed file. Its move across trees
        // is a single guarded replacement, never a delete followed by a create.
        let restoring_ignored: HashSet<_> = ignored
            .iter()
            .filter(|c| c.status != 'D')
            .map(|c| c.path.as_str())
            .collect();
        main.retain(|c| c.status != 'D' || !restoring_ignored.contains(c.path.as_str()));
        for c in main.iter().chain(&ignored) {
            safe_rel(&c.path)?; // validate everything before touching a single file
        }

        // Every change goes through the Guard; see its documentation.
        let mut snapshot = tree_blobs(dir, &cap.raw_tree)?;
        if let Some(t) = &cap.ignored_tree {
            snapshot.extend(tree_blobs(dir, t)?);
        }
        let mut guard = Guard::new(dir, snapshot, secret_skipped);
        let check_paths: Vec<&str> = main
            .iter()
            .chain(&ignored)
            .map(|c| c.path.as_str())
            .collect();
        let fetch_shas: Vec<&str> = main
            .iter()
            .chain(&ignored)
            .filter(|c| c.status != 'D' && !is_secret_to_restore(dir, &c.path))
            .map(|c| c.sha.as_str())
            .collect();
        guard.prefetch(&check_paths, &fetch_shas)?;
        let (mut removed, mut restored, mut ignored_restored) = (0, 0, 0);
        for c in main.iter().filter(|c| c.status == 'D') {
            removed += usize::from(guard.remove(&c.path)?);
        }
        for c in main.iter().filter(|c| c.status != 'D') {
            restored += usize::from(guard.write(c)?);
        }
        for c in ignored.iter().filter(|c| c.status != 'D') {
            ignored_restored += usize::from(guard.write(c)?);
        }
        for p in &trees.refused {
            guard.skip(p);
        }
        for p in &cap.refused {
            guard.skip(p);
        }
        let mut not_restored = std::mem::take(&mut guard.skipped);
        let push_not_restored = |list: &mut Vec<String>, path: &str| {
            if !list.iter().any(|s| s == path) {
                list.push(path.to_string());
            }
        };
        let mut not_protected = Vec::new();
        for (p, len) in checkpoint_skipped {
            match std::fs::metadata(dir.join(p)) {
                Err(_) => not_protected.push(format!("{p} (missing now)")),
                Ok(m) if m.len() != *len => not_protected.push(format!(
                    "{p} (size changed from {len} to {} bytes)",
                    m.len()
                )),
                Ok(_) => {}
            }
        }
        // The real index follows the same rule as the Guard: it is only replaced after its current content
        // is saved. Staged content from after the kill goes to `interrupted-index/<id>/<attempt>` first; an
        // index with unmerged entries cannot be saved, so it is left completely alone and reported.
        // Staged hard-linked (or checkpoint/capture-refused) entries are excluded from `interrupted-index`,
        // preserved untouched in the real index, and reported in `not_restored` so rollback fails closed.
        let mut refused_index: HashSet<String> =
            trees.refused.iter().chain(&cap.refused).cloned().collect();
        let mut interrupted_index_ref = None;
        let mut index_secrets: Vec<String> = Vec::new();
        match git_text(dir, &["write-tree"], None) {
            Ok(tree) => {
                let (tree, _, dropped_refused_int) = filter_index_tree(
                    dir,
                    state,
                    &format!("{id}-int-idx"),
                    &tree,
                    &refused_index,
                    &[],
                )?;
                for p in dropped_refused_int {
                    refused_index.insert(p);
                }
                let c = commit_tree(
                    dir,
                    &tree,
                    parent.as_deref(),
                    &format!("broadsword interrupted index of {id}"),
                )?;
                let r = format!("{INTERRUPTED_INDEX_REFS}/{id}/{attempt}");
                create_ref(dir, &r, &c)?;
                interrupted_index_ref = Some(r);
                // The index goes back to the checkpoint's (or to HEAD's when none was recorded), except for
                // secret paths and hard-linked/refused paths: their entries are left exactly as they are now
                // (kept if staged, absent if not), never taken from the checkpoint. A checkpoint index tree
                // made before this rule may hold one: it is dropped here.
                let base = match (index_tree, &parent) {
                    (Some(t), _) => t.to_string(),
                    (None, Some(h)) => {
                        git_text(dir, &["rev-parse", "--verify", &format!("{h}^{{tree}}")], None)?
                    }
                    (None, None) => git_text(dir, &["mktree"], None)?, // no commit yet: the empty tree
                };
                let now = git(dir, &["ls-files", "-s", "-z"], None, None)?;
                let mut keep: Vec<Vec<u8>> = Vec::new();
                for (raw, p) in entries(&now) {
                    if is_secret_in(dir, &p) {
                        keep.push(raw.to_vec());
                        index_secrets.push(p);
                    } else if refused_index.contains(&p) || is_hard_linked_on_disk(dir, &p) {
                        keep.push(raw.to_vec());
                        push_not_restored(&mut not_restored, &p);
                        refused_index.insert(p);
                    }
                }
                let (restore, dropped_secrets, dropped_refused_base) = filter_index_tree(
                    dir,
                    state,
                    &format!("{id}-rst-idx"),
                    &base,
                    &refused_index,
                    &keep,
                )?;
                for p in dropped_refused_base {
                    push_not_restored(&mut not_restored, &p);
                }
                git_text(dir, &["read-tree", &restore], None)?;
                index_secrets.extend(dropped_secrets);
                index_secrets.sort();
                index_secrets.dedup();
            }
            Err(e) => not_restored.push(format!("(the git index: it has unmerged entries and cannot be saved, so it was left untouched: {e})")),
        }
        Ok(Rollback {
            interrupted_ref: interrupted_ref.clone(),
            interrupted_ignored_ref: interrupted_ignored_ref.clone(),
            interrupted_index_ref,
            restored,
            removed,
            ignored_restored,
            not_restored,
            not_protected,
            secret_skipped: std::mem::take(&mut guard.secret_skipped),
            index_secrets,
            refused: cap.refused,
        })
    };
    apply().map_err(|e| {
        Error::Protocol(format!("{e}. The work as it was before this attempt is saved in {interrupted_ref}; steps before the failure may already have been applied"))
    })
}

/// Summary of one `prune_checkpoints` pass on a repository.
#[derive(Debug, Default, PartialEq, Eq)]
pub struct PruneReport {
    pub kept_active: usize,
    pub kept_completed: usize,
    pub pruned_families: usize,
    pub deleted_refs: usize,
}

const COMPLETED_CHECKPOINT_PREFIXES: [&str; 4] = [
    CHECKPOINT_REFS,
    CHECKPOINT_RAW_REFS,
    CHECKPOINT_IGNORED_REFS,
    INDEX_REFS,
];

fn completed_family_id(refname: &str) -> Option<&str> {
    for prefix in COMPLETED_CHECKPOINT_PREFIXES {
        if let Some(rest) = refname
            .strip_prefix(prefix)
            .and_then(|s| s.strip_prefix('/'))
        {
            if !rest.is_empty() {
                return Some(rest);
            }
        }
    }
    None
}

/// Natural numeric-aware comparator so `job-10` sorts newer than `job-2` on same-second timestamps.
fn cmp_natural(a: &str, b: &str) -> CmpOrdering {
    let (ab, bb) = (a.as_bytes(), b.as_bytes());
    let (mut i, mut j) = (0, 0);
    while i < ab.len() && j < bb.len() {
        if ab[i].is_ascii_digit() && bb[j].is_ascii_digit() {
            let (si, sj) = (i, j);
            while i < ab.len() && ab[i].is_ascii_digit() {
                i += 1;
            }
            while j < bb.len() && bb[j].is_ascii_digit() {
                j += 1;
            }
            let az = ab[si..i].iter().position(|&c| c != b'0').unwrap_or(i - si);
            let bz = bb[sj..j].iter().position(|&c| c != b'0').unwrap_or(j - sj);
            let ord = (i - si - az)
                .cmp(&(j - sj - bz))
                .then_with(|| ab[si + az..i].cmp(&bb[sj + bz..j]));
            if ord != CmpOrdering::Equal {
                return ord;
            }
            // Equal numeric values: shorter leading-zero run sorts smaller, or tie-break after loop
        } else {
            let ord = ab[i].cmp(&bb[j]);
            if ord != CmpOrdering::Equal {
                return ord;
            }
            i += 1;
            j += 1;
        }
    }
    ab.len().cmp(&bb.len()).then_with(|| a.cmp(b))
}

/// Prune completed `refs/broadsword/{checkpoints,checkpoints-raw,checkpoints-ignored,index}/<id>` families beyond `keep_last`.
/// NEVER touches `interrupted*`, `kept`, `queue`, or any family whose `<id>` is in `active_ids`.
pub fn prune_checkpoints(
    dir: &Path,
    active_ids: &HashSet<String>,
    keep_last: usize,
) -> Result<PruneReport> {
    if !is_repo(dir) {
        return Ok(PruneReport::default());
    }
    let raw = git(
        dir,
        &[
            "for-each-ref",
            "--format=%(creatordate:unix)\t%(refname)",
            CHECKPOINT_REFS,
            CHECKPOINT_RAW_REFS,
            CHECKPOINT_IGNORED_REFS,
            INDEX_REFS,
        ],
        None,
        None,
    )?;
    struct Family {
        id: String,
        max_ts: i64,
        refs: Vec<String>,
    }
    let mut families: BTreeMap<String, Family> = BTreeMap::new();
    for line in String::from_utf8_lossy(&raw).lines() {
        let line = line.trim_end_matches('\r');
        if line.is_empty() {
            continue;
        }
        let Some((ts_s, refname)) = line.split_once('\t') else {
            continue;
        };
        let Some(id) = completed_family_id(refname) else {
            continue;
        };
        let ts = ts_s.trim().parse::<i64>().unwrap_or(0);
        let entry = families.entry(id.to_string()).or_insert_with(|| Family {
            id: id.to_string(),
            max_ts: i64::MIN,
            refs: Vec::new(),
        });
        if ts > entry.max_ts {
            entry.max_ts = ts;
        }
        entry.refs.push(refname.to_string());
    }

    let mut kept_active = 0usize;
    let mut completed: Vec<Family> = Vec::new();
    for (_, fam) in families {
        if active_ids.contains(&fam.id) {
            kept_active += 1;
        } else {
            completed.push(fam);
        }
    }

    completed.sort_by(|a, b| {
        b.max_ts
            .cmp(&a.max_ts)
            .then_with(|| cmp_natural(&b.id, &a.id))
    });
    let kept_completed = completed.len().min(keep_last);
    let stale = if completed.len() > keep_last {
        &completed[keep_last..]
    } else {
        &[][..]
    };
    let pruned_families = stale.len();
    let mut to_delete: Vec<&str> = stale
        .iter()
        .flat_map(|f| f.refs.iter().map(String::as_str))
        .collect();
    to_delete.sort_unstable();
    let deleted_refs = to_delete.len();

    if !to_delete.is_empty() {
        let mut stdin = Vec::new();
        for r in &to_delete {
            stdin.extend_from_slice(b"delete ");
            stdin.extend_from_slice(r.as_bytes());
            stdin.extend_from_slice(b"\0\0");
        }
        git(dir, &["update-ref", "--stdin", "-z"], None, Some(&stdin))?;
    }

    Ok(PruneReport {
        kept_active,
        kept_completed,
        pruned_families,
        deleted_refs,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    pub fn opts() -> Opts {
        Opts {
            excludes: vec![PathBuf::from("state")],
            ignored_max_bytes: 50 * MB,
            capture_ignored: true,
            ignored_allowlist: Vec::new(),
        }
    }

    /// A throwaway repo under the repo's scratch folder with one commit: tracked.txt = "one". It is `repo/` inside a
    /// `scrub::planted::config_root`, so git (started through `scrub::command_in`) loads this build's own settings, never
    /// a main checkout's that may lack a key this branch adds.
    pub fn temp_repo(tag: &str) -> PathBuf {
        let d = crate::scrub::planted::config_root(&format!("git-{tag}")).join("repo");
        fs::create_dir_all(&d).unwrap();
        for a in [
            &["init", "-q"][..],
            &["config", "user.email", "t@t"],
            &["config", "user.name", "t"],
            &["config", "core.autocrlf", "false"],
        ] {
            git_text(&d, a, None).unwrap();
        }
        fs::write(d.join("tracked.txt"), "one").unwrap();
        fs::write(d.join(".gitignore"), "ignored.txt\n.env*\n*.log\ntarget/\n").unwrap();
        git_text(&d, &["add", "-A"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "init"], None).unwrap();
        d
    }

    fn state_for(tag: &str) -> PathBuf {
        let scratch = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../scratch");
        scratch.join(format!("state-{tag}-{}", std::process::id()))
    }

    fn status(d: &Path) -> String {
        git_text(d, &["status", "--porcelain"], None).unwrap()
    }

    fn show(d: &Path, r: &str, p: &str) -> String {
        git_text(d, &["show", &format!("{r}:{p}")], None).unwrap_or_else(|e| format!("<{e}>"))
    }

    /// The git child (`git()`, every git.rs call) sees no planted secret: an alias that runs `env` dumps git's own environment.
    #[test]
    fn git_child_sees_no_planted_secret() {
        let root = crate::scrub::planted::root("gitrs");
        let repo = root.join("repo");
        fs::create_dir_all(&repo).unwrap();
        git_text(&repo, &["init", "-q"], None).unwrap();
        let out = git_text(&repo, &["-c", "alias.envdump=!env", "envdump"], None).unwrap();
        crate::scrub::planted::assert_clean("git.rs git()", &out);
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn snapshot_rechecks_same_size_edits_in_the_index_timestamp_tick() {
        let d = temp_repo("racy");
        let state = state_for("racy");
        // Model a coarse clock without depending on the wall clock or a sleep.
        // Only mtime is settable, so tell Git not to distinguish writes by ctime.
        git_text(&d, &["config", "core.trustctime", "false"], None).unwrap();
        let tick = std::time::UNIX_EPOCH + std::time::Duration::from_secs(1_700_000_000);
        let stamp = |p| {
            fs::File::options()
                .write(true)
                .open(p)
                .unwrap()
                .set_modified(tick)
                .unwrap()
        };
        let file = d.join("tracked.txt");
        let index = d.join(".git/index");
        stamp(&file);
        git_text(&d, &["add", "tracked.txt"], None).unwrap();
        stamp(&index);
        let before = fs::read(&index).unwrap();
        fs::write(&file, "two").unwrap();
        stamp(&file);

        let tree = capture(&d, &state, "racy", &opts()).unwrap().tree;
        let staged = show(&d, &tree, "tracked.txt");
        assert_eq!(fs::read(&index).unwrap(), before);
        assert_eq!(show(&d, "", "tracked.txt"), "one");
        fs::remove_dir_all(&state).unwrap();
        fs::remove_dir_all(&d).unwrap();
        assert_eq!(staged, "two");
    }

    #[test]
    fn checkpoint_captures_changes_without_touching_anything() {
        let d = temp_repo("ckpt");
        fs::write(d.join("tracked.txt"), "modified").unwrap();
        fs::write(d.join("new.txt"), "untracked").unwrap();
        fs::write(d.join("ignored.txt"), "ignored").unwrap();
        fs::create_dir_all(d.join("target")).unwrap();
        fs::write(d.join("target").join("big.o"), "build output").unwrap();
        let (head_before, status_before) = (head(&d), status(&d));
        let state = state_for("ckpt");
        let c = checkpoint(&d, &state, "job1", &opts()).unwrap();
        assert_eq!(c.ref_name, "refs/broadsword/checkpoints/job1");
        assert_eq!(head(&d), head_before);
        assert_eq!(status(&d), status_before);
        assert_eq!(
            fs::read_to_string(d.join("tracked.txt")).unwrap(),
            "modified"
        );
        assert!(
            fs::read_dir(&state).unwrap().next().is_none(),
            "temp indexes removed"
        );
        assert_eq!(show(&d, &c.ref_name, "tracked.txt"), "modified");
        assert_eq!(show(&d, &c.ref_name, "new.txt"), "untracked");
        assert!(
            show(&d, &c.ref_name, "ignored.txt").starts_with('<'),
            "ignored files are not in the main snapshot"
        );
        let ir = c.ignored_ref.unwrap();
        assert_eq!(show(&d, &ir, "ignored.txt"), "ignored");
        assert!(
            show(&d, &ir, "target/big.o").starts_with('<'),
            "target folders are never captured"
        );
        assert_eq!(
            git_text(&d, &["rev-parse", &format!("{}^", c.ref_name)], None).ok(),
            head_before
        );
        // a ref that exists is never overwritten
        assert!(checkpoint(&d, &state, "job1", &opts()).is_err());
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn ignored_size_cap_skips_and_lists() {
        let d = temp_repo("cap");
        fs::write(d.join("a.log"), vec![b'a'; 600]).unwrap();
        fs::write(d.join("b.log"), vec![b'b'; 600]).unwrap();
        let state = state_for("cap");
        let o = Opts {
            excludes: vec![],
            ignored_max_bytes: 1000,
            capture_ignored: true,
            ignored_allowlist: Vec::new(),
        };
        let c = checkpoint(&d, &state, "j", &o).unwrap();
        assert_eq!(c.skipped, [("b.log".to_string(), 600)]);
        assert_eq!(show(&d, &c.ignored_ref.unwrap(), "a.log").len(), 600);
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn checkpoint_works_in_a_repo_without_commits() {
        let d = temp_repo("empty");
        fs::remove_dir_all(d.join(".git")).unwrap();
        git_text(&d, &["init", "-q"], None).unwrap();
        let state = state_for("empty");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        assert_eq!(show(&d, &c.ref_name, "tracked.txt"), "one");
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn rollback_restores_a_file_that_changed_ignore_status_once() {
        let d = temp_repo("ignore-change");
        let state = state_for("ignore-change");
        let mut options = opts();
        options.ignored_allowlist = vec!["keep.log".into()];
        fs::write(d.join("keep.log"), "checkpoint").unwrap();
        fs::write(d.join("excluded.log"), "other").unwrap();
        let c = checkpoint(&d, &state, "j", &options).unwrap();
        let saved = c.ignored_ref.as_deref().unwrap();
        assert_eq!(show(&d, saved, "keep.log"), "checkpoint");
        fs::write(d.join(".gitignore"), "excluded.log\n").unwrap();
        fs::write(d.join("keep.log"), "during job").unwrap();
        fs::write(d.join("excluded.log"), "leave alone").unwrap();
        let result = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            Some(saved),
            &c.skipped,
            c.index_tree.as_deref(),
            &options,
        )
        .unwrap();
        assert!(result.not_restored.is_empty(), "{:?}", result.not_restored);
        assert_eq!(result.removed, 0);
        assert_eq!(result.ignored_restored, 1);
        assert_eq!(show(&d, &result.interrupted_ref, "keep.log"), "during job");
        assert_eq!(fs::read(d.join("keep.log")).unwrap(), b"checkpoint");
        assert_eq!(fs::read(d.join("excluded.log")).unwrap(), b"leave alone");
        assert!(status(&d).is_empty());
        fs::remove_dir_all(&state).unwrap();
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn rollback_restores_and_keeps_partial_work() {
        let d = temp_repo("rb");
        fs::write(d.join("tracked.txt"), "before-job").unwrap(); // uncommitted state at checkpoint
        let state = state_for("rb");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        fs::write(d.join("tracked.txt"), "during-job").unwrap();
        fs::create_dir_all(d.join("sub")).unwrap();
        fs::write(d.join("sub").join("made.txt"), "made").unwrap();
        fs::write(d.join("ignored.txt"), "created by job").unwrap();
        let head_before = head(&d);
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(
            fs::read_to_string(d.join("tracked.txt")).unwrap(),
            "before-job"
        );
        assert!(!d.join("sub").join("made.txt").exists());
        assert_eq!(
            fs::read_to_string(d.join("ignored.txt")).unwrap(),
            "created by job",
            "ignored files the job created stay"
        );
        assert_eq!(head(&d), head_before);
        assert_eq!((r.restored, r.removed), (1, 1));
        assert_eq!(r.interrupted_ref, "refs/broadsword/interrupted/j/1");
        assert_eq!(show(&d, &r.interrupted_ref, "tracked.txt"), "during-job");
        assert_eq!(show(&d, &r.interrupted_ref, "sub/made.txt"), "made");
        assert_eq!(
            show(&d, &r.interrupted_ignored_ref.unwrap(), "ignored.txt"),
            "created by job"
        );
        assert_eq!(status(&d), "M tracked.txt"); // index matches HEAD again: only the unstaged change shows
                                                 // a second rollback is a new attempt with its own ref
        let r2 = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(r2.interrupted_ref, "refs/broadsword/interrupted/j/2");
        assert_eq!(
            show(&d, "refs/broadsword/interrupted/j/1", "sub/made.txt"),
            "made"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Regression (blocker 1): a retried rollback must not overwrite edits made after a failed attempt.
    #[cfg(windows)]
    #[test]
    fn retry_after_failed_rollback_keeps_later_edits() {
        use std::os::windows::fs::OpenOptionsExt;
        let d = temp_repo("retry");
        let state = state_for("retry");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        fs::write(d.join("tracked.txt"), "during-job").unwrap();
        fs::write(d.join("made.txt"), "made").unwrap();
        // lock the file the job added: it can be read but not deleted
        let lock = fs::OpenOptions::new()
            .read(true)
            .share_mode(1)
            .open(d.join("made.txt"))
            .unwrap();
        let first = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        );
        assert!(
            first.is_err(),
            "rollback must fail while the file is locked"
        );
        // the user edits a file after the failed attempt, then the lock goes away
        fs::write(d.join("tracked.txt"), "user edit after failure").unwrap();
        drop(lock);
        let second = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(fs::read_to_string(d.join("tracked.txt")).unwrap(), "one");
        assert_eq!(
            show(&d, &second.interrupted_ref, "tracked.txt"),
            "user edit after failure",
            "the edit is saved in this attempt's snapshot"
        );
        assert_ne!(second.interrupted_ref, "refs/broadsword/interrupted/j/1");
        assert_eq!(
            show(&d, "refs/broadsword/interrupted/j/1", "tracked.txt"),
            "during-job"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Regression (blocker 2): bytes come back exactly, even with core.autocrlf=true and text=auto.
    #[test]
    fn rollback_is_byte_exact_under_autocrlf() {
        let d = temp_repo("crlf");
        git_text(&d, &["config", "core.autocrlf", "true"], None).unwrap();
        fs::write(d.join(".gitattributes"), "* text=auto\n").unwrap();
        let originals: [(&str, &[u8]); 4] = [
            ("lf.txt", b"a\nb\nc\n"),
            ("crlf.txt", b"a\r\nb\r\nc\r\n"),
            ("mixed.txt", b"a\nb\r\nc\n\r\nd"),
            ("bin.dat", b"\x00\r\n\x01\n\xff"),
        ];
        for (n, b) in originals {
            fs::write(d.join(n), b).unwrap();
        }
        git_text(&d, &["add", "-A"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "files"], None).unwrap();
        // the state at checkpoint time: raw bytes written straight to disk (differs from what Git would check out)
        for (n, b) in originals {
            fs::write(d.join(n), b).unwrap();
        }
        fs::write(d.join("untracked-lf.txt"), b"x\ny\n").unwrap();
        let state = state_for("crlf");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        for (n, _) in originals {
            fs::write(d.join(n), b"job changed this\n").unwrap();
        }
        fs::write(d.join("untracked-lf.txt"), b"changed\r\n").unwrap();
        rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        for (n, b) in originals {
            assert_eq!(fs::read(d.join(n)).unwrap(), b, "{n}");
        }
        assert_eq!(fs::read(d.join("untracked-lf.txt")).unwrap(), b"x\ny\n");
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// An autocrlf=true repo whose working files are CRLF (as a checkout leaves them), with `lf.txt` committed as an LF blob
    /// (`git add` converts it), `crlfblob.txt` committed as a CRLF blob (`git add` keeps its CRs: git's safe-autocrlf rule,
    /// which only an index-aware capture gets right) and two untracked files, one with mixed endings.
    fn crlf_working_tree(tag: &str) -> PathBuf {
        let d = temp_repo(tag);
        fs::write(d.join("lf.txt"), b"x\ny\n").unwrap();
        fs::write(d.join("crlfblob.txt"), b"a\r\nb\r\n").unwrap();
        git_text(&d, &["add", "-A"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "files"], None).unwrap();
        git_text(&d, &["config", "core.autocrlf", "true"], None).unwrap();
        fs::write(d.join("lf.txt"), b"x\r\ny\r\nz\r\n").unwrap();
        fs::write(d.join("crlfblob.txt"), b"a\r\nb\r\nc\r\n").unwrap();
        fs::write(d.join("new.txt"), b"n\r\n").unwrap();
        fs::write(d.join("mixed.txt"), b"m\r\nn\no\r\n").unwrap();
        d
    }

    /// The tree `git add -A` + commit would give right now, made in a copy of the index (the real one is not changed).
    fn add_all_tree(d: &Path, state: &Path) -> String {
        fs::create_dir_all(state).unwrap();
        let idx = state.join("expected-index");
        fs::copy(d.join(".git").join("index"), &idx).unwrap();
        git(d, &["add", "-A"], Some(&idx), None).unwrap();
        let t = git_text(d, &["write-tree"], Some(&idx)).unwrap();
        fs::remove_file(&idx).unwrap();
        t
    }

    fn tree(d: &Path, r: &str) -> String {
        git_text(d, &["rev-parse", &format!("{r}^{{tree}}")], None).unwrap()
    }

    fn blob(d: &Path, r: &str, p: &str) -> Vec<u8> {
        git(d, &["cat-file", "blob", &format!("{r}:{p}")], None, None).unwrap()
    }

    /// A checkpoint of a CRLF working tree under core.autocrlf=true has the tree a normal commit of it would have (crash-sim
    /// 4.6b: the raw checkpoint a819254 differed from its parent in every CRLF file).
    #[test]
    fn checkpoint_tree_equals_a_commit_under_autocrlf() {
        let d = crlf_working_tree("ckadd");
        let state = state_for("ckadd");
        let status_before = status(&d);
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        assert_eq!(status(&d), status_before, "the real index is not changed");
        let expected = add_all_tree(&d, &state);
        assert_eq!(
            tree(&d, &c.ref_name),
            expected,
            "checkpoint tree == tree of git add -A"
        );
        assert_eq!(
            blob(&d, &c.ref_name, "lf.txt"),
            b"x\ny\nz\n",
            "converted like git add"
        );
        assert_eq!(
            blob(&d, &c.ref_name, "crlfblob.txt"),
            b"a\r\nb\r\nc\r\n",
            "a CRLF index blob keeps its CRs, like git add"
        );
        // the exact bytes are kept beside it
        let raw = format!("{CHECKPOINT_RAW_REFS}/j");
        assert_eq!(blob(&d, &raw, "lf.txt"), b"x\r\ny\r\nz\r\n");
        assert_eq!(blob(&d, &raw, "mixed.txt"), b"m\r\nn\no\r\n");
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Rollback from such a checkpoint writes back the exact bytes (not the converted blobs), and the interrupted snapshot is
    /// likewise a git-add tree with the job's exact bytes in its raw ref.
    #[test]
    fn rollback_restores_exact_bytes_from_a_filtered_checkpoint() {
        let d = crlf_working_tree("rbadd");
        let state = state_for("rbadd");
        let files = [
            "tracked.txt",
            "lf.txt",
            "crlfblob.txt",
            "new.txt",
            "mixed.txt",
        ];
        let before: Vec<Vec<u8>> = files.iter().map(|f| fs::read(d.join(f)).unwrap()).collect();
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        for f in files {
            fs::write(d.join(f), b"job\r\nchanged\n").unwrap();
        }
        fs::write(d.join("made.txt"), b"made\r\n").unwrap();
        let expected_int = add_all_tree(&d, &state);
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        for (f, b) in files.iter().zip(&before) {
            assert_eq!(
                &fs::read(d.join(f)).unwrap(),
                b,
                "{f} restored byte for byte"
            );
        }
        assert!(!d.join("made.txt").exists());
        assert_eq!(
            tree(&d, &r.interrupted_ref),
            expected_int,
            "interrupted tree == tree of git add -A"
        );
        let raw = format!("{INTERRUPTED_RAW_REFS}/j/1");
        assert_eq!(blob(&d, &raw, "lf.txt"), b"job\r\nchanged\n");
        assert_eq!(blob(&d, &raw, "made.txt"), b"made\r\n");
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Raw before snapshot (review q-20261123-184131): when the interrupted raw ref cannot be created, rollback stops with no
    /// interrupted snapshot ref and no file touched. A ref `interrupted-raw/j` (a file where the folder must be) makes
    /// `interrupted-raw/j/<n>` impossible to create for every attempt.
    #[test]
    fn rollback_never_publishes_a_snapshot_without_its_raw_ref() {
        let d = crlf_working_tree("rbrawfirst");
        let state = state_for("rbrawfirst");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        assert!(
            ref_exists(&d, &format!("{CHECKPOINT_RAW_REFS}/j")),
            "the checkpoint has its raw ref"
        );
        fs::write(d.join("lf.txt"), b"job\r\n").unwrap();
        let blocker = format!("{INTERRUPTED_RAW_REFS}/j");
        create_ref(&d, &blocker, &c.commit).unwrap();
        let e = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .err()
        .expect("refused");
        assert!(
            !ref_exists(&d, &format!("{INTERRUPTED_REFS}/j/1")),
            "no interrupted snapshot without its raw ref: {e}"
        );
        assert_eq!(
            fs::read(d.join("lf.txt")).unwrap(),
            b"job\r\n",
            "nothing restored"
        );
        // and a stale raw ref left by an earlier attempt only moves this attempt to the next number
        git_text(&d, &["update-ref", "-d", &blocker], None).unwrap();
        create_ref(&d, &format!("{INTERRUPTED_RAW_REFS}/j/1"), &c.commit).unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(r.interrupted_ref, format!("{INTERRUPTED_REFS}/j/2"));
        assert_eq!(
            blob(&d, &format!("{INTERRUPTED_RAW_REFS}/j/2"), "lf.txt"),
            b"job\r\n"
        );
        assert_eq!(
            raw_tree_of(&d, &r.interrupted_ref).unwrap(),
            tree(&d, &format!("{INTERRUPTED_RAW_REFS}/j/2"))
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// A checkpoint whose message names a raw ref that is missing is never restored from its filtered tree.
    #[test]
    fn rollback_refuses_when_the_named_raw_ref_is_missing() {
        let d = crlf_working_tree("rbnoraw");
        let state = state_for("rbnoraw");
        let cap = capture(&d, &state, "x", &opts()).unwrap();
        let msg = format!("broadsword checkpoint x\n\n{RAW_MARK}{CHECKPOINT_RAW_REFS}/x");
        let commit = commit_tree(&d, &cap.tree, head(&d).as_deref(), &msg).unwrap();
        create_ref(&d, &format!("{CHECKPOINT_REFS}/x"), &commit).unwrap();
        fs::write(d.join("lf.txt"), b"job\n").unwrap();
        let e = rollback(
            &d,
            &state,
            "x",
            &format!("{CHECKPOINT_REFS}/x"),
            None,
            &[],
            None,
            &opts(),
        )
        .err()
        .expect("refused")
        .to_string();
        assert!(e.contains("cannot be read"), "{e}");
        assert_eq!(
            fs::read(d.join("lf.txt")).unwrap(),
            b"job\n",
            "nothing restored"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Regression (cap): rollback must never write over an ignored file whose current bytes were not captured.
    #[test]
    fn cap_never_lets_rollback_overwrite_an_uncaptured_file() {
        let d = temp_repo("capover");
        fs::write(d.join("keep.log"), "original").unwrap();
        fs::write(d.join("big.log"), vec![b'x'; 500]).unwrap(); // 508 bytes in total: fits the checkpoint's cap
        let o = Opts {
            excludes: vec![],
            ignored_max_bytes: 1000,
            capture_ignored: true,
            ignored_allowlist: Vec::new(),
        };
        let state = state_for("capover");
        let c = checkpoint(&d, &state, "j", &o).unwrap();
        assert!(c.skipped.is_empty());
        // the job adds an ignored file that sorts first and nearly fills the cap
        fs::write(d.join(".aaa.log"), vec![b'y'; 990]).unwrap();
        fs::write(d.join("keep.log"), "changed by job").unwrap();
        // the interrupted snapshot now cannot hold keep.log; the user edits it after the kill
        fs::write(d.join("keep.log"), "USER EDIT, in no snapshot").unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &o,
        )
        .unwrap();
        assert_eq!(
            fs::read_to_string(d.join("keep.log")).unwrap(),
            "USER EDIT, in no snapshot",
            "uncaptured bytes must never be overwritten"
        );
        assert!(
            r.not_restored.contains(&"keep.log".to_string()),
            "{:?}",
            r.not_restored
        );
        assert_eq!(
            fs::read(d.join(".aaa.log")).unwrap().len(),
            990,
            "ignored files the job created stay"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// The checkpoint's own skipped files are reported when they are missing or changed at rollback time.
    #[test]
    fn rollback_reports_files_the_checkpoint_could_not_protect() {
        let d = temp_repo("unprot");
        fs::write(d.join("a.log"), vec![b'a'; 600]).unwrap();
        fs::write(d.join("b.log"), vec![b'b'; 600]).unwrap();
        fs::write(d.join("c.log"), vec![b'c'; 10]).unwrap();
        let o = Opts {
            excludes: vec![],
            ignored_max_bytes: 1000,
            capture_ignored: true,
            ignored_allowlist: Vec::new(),
        };
        let state = state_for("unprot");
        let c = checkpoint(&d, &state, "j", &o).unwrap();
        assert_eq!(c.skipped.len(), 1); // b.log
        fs::remove_file(d.join("b.log")).unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &o,
        )
        .unwrap();
        assert_eq!(r.not_protected, ["b.log (missing now)"]);
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Regression: a file replaced by a folder (and other emptied folders) must not wedge the rollback.
    #[test]
    fn file_replaced_by_directory_can_be_rolled_back() {
        let d = temp_repo("filedir");
        fs::write(d.join("st.txt"), "file").unwrap();
        let state = state_for("filedir");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        fs::remove_file(d.join("st.txt")).unwrap();
        fs::create_dir_all(d.join("st.txt")).unwrap();
        fs::write(d.join("st.txt").join("inner.txt"), "inner").unwrap();
        fs::create_dir_all(d.join("deep").join("er")).unwrap();
        fs::write(d.join("deep").join("er").join("x.txt"), "x").unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(fs::read_to_string(d.join("st.txt")).unwrap(), "file");
        assert!(
            !d.join("deep").exists(),
            "folders emptied by the rollback are removed"
        );
        assert_eq!(show(&d, &r.interrupted_ref, "st.txt/inner.txt"), "inner");
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Regression (reviewer's repro): a tracked/untracked file that the job turned into an ignored one,
    /// pushed over the cap by a big ignored file, must not be overwritten by the restore.
    #[test]
    fn untracked_file_made_ignored_by_the_job_is_not_overwritten() {
        let d = temp_repo("notes");
        fs::write(d.join("notes.txt"), "orig notes").unwrap(); // untracked, in the checkpoint's main tree
        let o = Opts {
            excludes: vec![],
            ignored_max_bytes: MB,
            capture_ignored: true,
            ignored_allowlist: Vec::new(),
        };
        let state = state_for("notes");
        let c = checkpoint(&d, &state, "j", &o).unwrap();
        // the job ignores notes.txt and writes a ~1 MB ignored file that sorts before it
        let gi = fs::read_to_string(d.join(".gitignore")).unwrap();
        fs::write(d.join(".gitignore"), format!("{gi}notes.txt\n")).unwrap();
        fs::write(d.join("-dump.log"), vec![b'd'; 1_048_570]).unwrap();
        fs::write(d.join("notes.txt"), "USER EDIT after the kill").unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &o,
        )
        .unwrap();
        assert_eq!(
            fs::read_to_string(d.join("notes.txt")).unwrap(),
            "USER EDIT after the kill",
            "bytes in no ref are never overwritten"
        );
        assert_eq!(r.not_restored, ["notes.txt"]);
        assert_eq!(
            fs::read_to_string(d.join(".gitignore")).unwrap(),
            gi,
            "captured files are still restored"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// The chokepoint itself: every write and delete is checked against this attempt's snapshot.
    #[test]
    fn guard_allows_only_missing_or_snapshotted_paths() {
        let d = temp_repo("guard");
        let blob = |bytes: &[u8]| {
            String::from_utf8_lossy(
                &git(
                    &d,
                    &["hash-object", "-w", "--no-filters", "--stdin"],
                    None,
                    Some(bytes),
                )
                .unwrap(),
            )
            .trim()
            .to_string()
        };
        let change = |p: &str, sha: &str| Change {
            status: 'M',
            mode: "100644".into(),
            sha: sha.into(),
            path: p.into(),
        };
        let target = blob(b"checkpoint bytes");
        fs::write(d.join("uncaptured.txt"), "in no snapshot").unwrap();
        fs::write(d.join("captured.txt"), "as snapshotted").unwrap();
        fs::write(d.join("changed.txt"), "edited after the snapshot").unwrap();
        fs::create_dir_all(d.join("dir")).unwrap();
        fs::write(d.join("dir").join("f.txt"), "x").unwrap();
        let mut snapshot = HashMap::new();
        snapshot.insert("captured.txt".to_string(), blob(b"as snapshotted"));
        snapshot.insert(
            "changed.txt".to_string(),
            blob(b"as it was at snapshot time"),
        );
        let mut g = Guard::new(&d, snapshot, Vec::new());
        // refuses an existing path that is not in the snapshot
        assert!(!g.write(&change("uncaptured.txt", &target)).unwrap());
        assert!(!g.remove("uncaptured.txt").unwrap());
        assert_eq!(
            fs::read_to_string(d.join("uncaptured.txt")).unwrap(),
            "in no snapshot"
        );
        // allows a path that does not exist
        assert!(g.write(&change("missing/new.txt", &target)).unwrap());
        assert_eq!(
            fs::read_to_string(d.join("missing").join("new.txt")).unwrap(),
            "checkpoint bytes"
        );
        // allows a snapshotted path whose bytes still match
        assert!(g.write(&change("captured.txt", &target)).unwrap());
        assert_eq!(
            fs::read_to_string(d.join("captured.txt")).unwrap(),
            "checkpoint bytes"
        );
        // refuses a snapshotted path whose bytes changed since the snapshot (edit between snapshot and restore)
        assert!(!g.write(&change("changed.txt", &target)).unwrap());
        assert!(!g.remove("changed.txt").unwrap());
        assert_eq!(
            fs::read_to_string(d.join("changed.txt")).unwrap(),
            "edited after the snapshot"
        );
        // never writes onto a folder, and only removes empty folders
        assert!(!g.write(&change("dir", &target)).unwrap());
        assert!(!g.remove_empty_dir(&d.join("dir")), "non-empty folder");
        fs::remove_file(d.join("dir").join("f.txt")).unwrap();
        assert!(g.remove_empty_dir(&d.join("dir")));
        assert_eq!(g.skipped, ["uncaptured.txt", "changed.txt", "dir"]);

        // Rollback prefetches the entire diff before touching the first path.
        // A later editor save may have the same length and a different body.
        let paths = ["tracked.txt", "new.txt", "keep.log"];
        for path in paths {
            fs::write(d.join(path), "job data").unwrap();
            g.snapshot.insert(path.to_string(), blob(b"job data"));
        }
        g.prefetch(&paths, &[&target]).unwrap();
        for path in paths {
            fs::write(d.join(path), "new data").unwrap();
        }
        let writes = [
            g.write(&change("tracked.txt", &target)).unwrap(),
            g.remove("new.txt").unwrap(),
            g.write(&change("keep.log", &target)).unwrap(),
        ];
        assert_eq!(writes, [false; 3]);
        assert_eq!(g.skipped[3..], paths);
        for path in paths {
            assert_eq!(fs::read(d.join(path)).unwrap(), b"new data");
        }
        fs::remove_dir_all(&d).unwrap();
    }

    /// Regression: content staged after the kill is saved before the real index is restored.
    #[test]
    fn staged_content_after_the_kill_is_saved_before_the_index_is_restored() {
        let d = temp_repo("idx");
        let state = state_for("idx");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        fs::write(d.join("m.rs"), "fn staged_after_the_kill() {}").unwrap();
        git_text(&d, &["add", "m.rs"], None).unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        let ir = r.interrupted_index_ref.expect("index ref");
        assert_eq!(ir, "refs/broadsword/interrupted-index/j/1");
        assert_eq!(
            show(&d, &ir, "m.rs"),
            "fn staged_after_the_kill() {}",
            "the staged blob is reachable"
        );
        assert!(
            !git_text(&d, &["ls-files", "--stage"], None)
                .unwrap()
                .contains("m.rs"),
            "index restored to the checkpoint state"
        );
        assert!(r.not_restored.is_empty());
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// An index with unmerged entries cannot be saved: it is left untouched and reported.
    #[test]
    fn unmerged_index_is_left_untouched_and_reported() {
        let d = temp_repo("unmerged");
        let state = state_for("unmerged");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        let blob = |b: &[u8]| {
            String::from_utf8_lossy(
                &git(&d, &["hash-object", "-w", "--stdin"], None, Some(b)).unwrap(),
            )
            .trim()
            .to_string()
        };
        let (a, b) = (blob(b"ours"), blob(b"theirs"));
        let entries = format!(
            "0 {z}\ttracked.txt\n100644 {a} 2\ttracked.txt\n100644 {b} 3\ttracked.txt\n",
            z = "0".repeat(40)
        );
        git(
            &d,
            &["update-index", "--index-info"],
            None,
            Some(entries.as_bytes()),
        )
        .unwrap();
        assert!(
            git_text(&d, &["write-tree"], None).is_err(),
            "the index really is unmerged"
        );
        let before = git_text(&d, &["ls-files", "--stage"], None).unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(
            git_text(&d, &["ls-files", "--stage"], None).unwrap(),
            before,
            "index untouched"
        );
        assert!(r.interrupted_index_ref.is_none());
        assert!(
            r.not_restored.iter().any(|p| p.contains("git index")),
            "{:?}",
            r.not_restored
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Regression (blocker 3): ignored files the job deleted or changed come back.
    #[test]
    fn ignored_files_deleted_or_changed_by_the_job_are_restored() {
        let d = temp_repo("ign");
        fs::write(d.join("a.log"), "A=1\r\nB=2\n").unwrap();
        fs::write(d.join("ignored.txt"), "OTHER=1").unwrap();
        let state = state_for("ign");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        fs::write(d.join("a.log"), "changed").unwrap();
        fs::remove_file(d.join("ignored.txt")).unwrap();
        fs::write(d.join("made.log"), "log made by job").unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(fs::read(d.join("a.log")).unwrap(), b"A=1\r\nB=2\n");
        assert_eq!(fs::read(d.join("ignored.txt")).unwrap(), b"OTHER=1");
        assert_eq!(
            fs::read_to_string(d.join("made.log")).unwrap(),
            "log made by job",
            "ignored files the job created are never deleted"
        );
        assert_eq!(r.ignored_restored, 2);
        assert_eq!(
            show(&d, &r.interrupted_ignored_ref.unwrap(), "a.log"),
            "changed"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn the_secret_file_rule() {
        for yes in [
            ".env",
            ".env.local",
            "sub/.env",
            "a\\b\\.ENV",
            ".Env.production",
            "x/y/.env.example",
            ".ENV.Local",
            ".env.",
            ".env ",
            "a/.env.x.y",
            ".envrc",
            "sub/.ENVRC",
            ".envrc. ",
            ".env-prod",
            ".ENV-Staging",
            "a\\.env_local",
            ".env_x",
            ".env-",
            ".env_",
            ".ENV-",
            "x/.env_. ",
        ] {
            assert!(is_secret_path(yes), "{yes}");
        }
        for no in [
            "env.txt",
            "my.env",
            "a.env/file.txt",
            "environment",
            "src/env.rs",
            "",
            ".envoy.yaml",
            ".environment",
            ".ENVIRONMENT",
            ".env/key.txt",
            ".env.d/x",
            "x.env.local",
            ".envrc2",
            "envrc",
            ".env-/x",
        ] {
            assert!(!is_secret_path(no), "{no}");
        }
        // NTFS streams and drive-relative names: every `:` piece is judged
        for yes in [
            ".env:s",
            ".env::$DATA",
            ".ENV.local:x:$DATA",
            "C:.env",
            "sub/.envrc:s",
            "a.txt:.env",
        ] {
            assert!(is_secret_path(yes), "{yes}");
        }
        assert!(!is_secret_path("tracked-nowhere.txt:s"));
        // 8.3-alias shapes that do not exist here: strict, they may stand for a secret
        let missing =
            Path::new(env!("CARGO_MANIFEST_DIR")).join("no-such-folder-for-the-rule-test");
        for yes in [
            "ENV~1",
            "ENV~1.LOC",
            "ENVOY~1.YAM",
            "sub/ABCDEF~12",
            "env~1:s",
            "ENV~1. ",
        ] {
            assert!(is_secret_in(&missing, yes), "{yes}");
        }
        for no in [
            "ENV~",
            "~1",
            "ABCDEFG~1",
            "ENV~1.LOCA",
            "ENV~X",
            "notes~old.txt",
        ] {
            assert!(!looks_like_short_name(no), "{no}");
            assert!(!is_secret_in(&missing, no), "{no}");
        }
        // a path with a `:` is never written or deleted by rollback
        for bad in [".env:s", "sub/a:b", "C:x"] {
            assert!(safe_rel(bad).is_err(), "{bad}");
        }
        assert!(safe_rel("sub/ok.txt").is_ok());
        // restoring from a checkpoint: a missing alias-shaped name was captured as ordinary, so it is restored; the name
        // rule still holds
        for p in ["report~1.txt", "sub/draft~2.doc", "ENV~1"] {
            assert!(
                is_secret_in(&missing, p) && !is_secret_to_restore(&missing, p),
                "{p}"
            );
        }
        for p in [".env", "sub/.env.local", ".envrc:s"] {
            assert!(is_secret_to_restore(&missing, p), "{p}");
        }
    }

    /// Past MAX_PATH the long name is still resolved (the `\\?\` form), so an ordinary deep file is NOT made a secret by the
    /// fail-closed branch, and a deep `.env` is found under its 8.3 alias.
    #[cfg(windows)]
    #[test]
    fn long_names_resolve_past_max_path() {
        let scratch = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../scratch");
        let base = scratch.join(format!("git-deep-{}", std::process::id()));
        let _ = fs::remove_dir_all(&base);
        let deep_rel = vec!["e".repeat(60); 5].join("/");
        let deep = base.join(&deep_rel);
        fs::create_dir_all(&deep).unwrap();
        fs::write(deep.join("ordinary.txt"), "x").unwrap();
        fs::write(deep.join(".env"), "SECRET=deep").unwrap();
        assert!(deep.join("ordinary.txt").display().to_string().len() > 300);
        assert_eq!(
            long_name(&deep.join("ordinary.txt")).as_deref(),
            Some("ordinary.txt"),
            "resolved, not given up on"
        );
        assert!(!is_secret_in(&base, &format!("{deep_rel}/ordinary.txt")));
        match long_name(&deep.join("ENV~1")) {
            Some(long) => assert_eq!(long, ".env"),
            None => {
                use std::io::Write;
                let _ = writeln!(std::io::stderr(), "SKIPPED long_names_resolve_past_max_path (alias part): the volume gives no 8.3 names");
            }
        }
        assert!(
            is_secret_in(&base, &format!("{deep_rel}/ENV~1")),
            "an alias is a secret whether or not it resolves"
        );
        fs::remove_dir_all(&base).unwrap();
    }

    /// Paths in a tree, recursively.
    fn tree_paths(d: &Path, r: &str) -> Vec<String> {
        git_text(d, &["ls-tree", "-r", "--name-only", "--full-tree", r], None)
            .unwrap()
            .lines()
            .map(str::to_string)
            .collect()
    }

    /// A secret file someone staged is never stored in `refs/broadsword/index/<id>`; the real index is not changed.
    #[test]
    fn a_staged_secret_file_is_left_out_of_the_stored_index_tree() {
        let d = temp_repo("secret-idx");
        fs::write(d.join(".env"), "SECRET=staged-aaa").unwrap();
        fs::create_dir_all(d.join("sub")).unwrap();
        fs::write(d.join("sub").join(".env.local"), "SECRET=staged-bbb").unwrap();
        fs::write(d.join(".envoy.yaml"), "envoy: staged").unwrap();
        fs::write(d.join("staged.txt"), "ordinary staged").unwrap();
        git_text(
            &d,
            &[
                "add",
                "-f",
                ".env",
                "sub/.env.local",
                ".envoy.yaml",
                "staged.txt",
            ],
            None,
        )
        .unwrap();
        let index_before = git_text(&d, &["ls-files", "--stage"], None).unwrap();
        let state = state_for("secret-idx");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        let paths = tree_paths(&d, "refs/broadsword/index/j");
        assert!(!paths.iter().any(|p| is_secret_path(p)), "{paths:?}");
        for p in [".envoy.yaml", "staged.txt", "tracked.txt"] {
            assert!(paths.contains(&p.to_string()), "{p} is kept: {paths:?}");
        }
        assert_eq!(
            c.index_tree.as_deref(),
            Some(
                git_text(&d, &["rev-parse", "refs/broadsword/index/j^{tree}"], None)
                    .unwrap()
                    .as_str()
            )
        );
        assert_eq!(
            c.secret_skipped,
            [".env", "sub/.env.local"],
            "listed by name once each"
        );
        assert_eq!(
            git_text(&d, &["ls-files", "--stage"], None).unwrap(),
            index_before,
            "the real index is not changed"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Rollback: the saved interrupted index holds no secret path; the restored index takes everything from the checkpoint
    /// except secret entries, which stay as they are now; look-alike names (`.envoy.yaml`, `.environment`) roll back.
    #[test]
    fn rollback_keeps_secret_index_entries_out_of_refs_and_as_they_are() {
        let d = temp_repo("secret-rbidx");
        fs::write(d.join(".envoy.yaml"), "envoy: original").unwrap();
        fs::write(d.join(".environment"), "ENVIRONMENT=original").unwrap();
        fs::write(d.join(".env"), "SECRET=at-checkpoint").unwrap();
        git_text(&d, &["add", "-f", ".env"], None).unwrap();
        let state = state_for("secret-rbidx");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        // the job changes the look-alikes, unstages .env, and stages a new secret and an ordinary file
        fs::write(d.join(".envoy.yaml"), "envoy: job").unwrap();
        fs::remove_file(d.join(".environment")).unwrap();
        git_text(&d, &["rm", "-q", "--cached", ".env"], None).unwrap();
        fs::write(d.join(".env.prod"), "SECRET=staged-by-job").unwrap();
        fs::write(d.join("job.txt"), "job").unwrap();
        git_text(&d, &["add", "-f", ".env.prod", "job.txt"], None).unwrap();
        let staged_by_job = git_text(&d, &["ls-files", "--stage", ".env.prod"], None).unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(fs::read(d.join(".envoy.yaml")).unwrap(), b"envoy: original");
        assert_eq!(
            fs::read(d.join(".environment")).unwrap(),
            b"ENVIRONMENT=original"
        );
        assert_eq!(
            fs::read(d.join(".env.prod")).unwrap(),
            b"SECRET=staged-by-job",
            "secret files are never touched"
        );
        let int = tree_paths(&d, &r.interrupted_index_ref.expect("index saved"));
        assert!(int.contains(&"job.txt".to_string()), "{int:?}");
        assert!(
            !int.iter().any(|p| is_secret_path(p)),
            "the saved index holds no secret path: {int:?}"
        );
        let staged: Vec<String> = git_text(&d, &["ls-files"], None)
            .unwrap()
            .lines()
            .map(str::to_string)
            .collect();
        assert!(
            !staged.contains(&"job.txt".to_string()),
            "ordinary entries go back to the checkpoint: {staged:?}"
        );
        assert!(
            !staged.contains(&".env".to_string()),
            "a secret entry is not taken from the checkpoint: {staged:?}"
        );
        assert_eq!(
            git_text(&d, &["ls-files", "--stage", ".env.prod"], None).unwrap(),
            staged_by_job,
            "a staged secret entry stays as it is"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// An index tree stored before this rule may hold a secret entry: a rollback never restores it into the index.
    #[test]
    fn rollback_drops_a_secret_entry_from_an_old_index_tree() {
        let d = temp_repo("secret-oldidx");
        let state = state_for("secret-oldidx");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        let blob = String::from_utf8_lossy(
            &git(
                &d,
                &["hash-object", "-w", "--no-filters", "--stdin"],
                None,
                Some(b"SECRET=old-index"),
            )
            .unwrap(),
        )
        .trim()
        .to_string();
        let mut input = git(
            &d,
            &["ls-tree", "-z", c.index_tree.as_deref().unwrap()],
            None,
            None,
        )
        .unwrap();
        input.extend_from_slice(format!("100644 blob {blob}\t.env.local").as_bytes());
        input.push(0);
        let old = String::from_utf8_lossy(&git(&d, &["mktree", "-z"], None, Some(&input)).unwrap())
            .trim()
            .to_string();
        assert!(tree_paths(&d, &old).contains(&".env.local".to_string()));
        rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            Some(&old),
            &opts(),
        )
        .unwrap();
        let staged = git_text(&d, &["ls-files"], None).unwrap();
        assert!(!staged.lines().any(|p| p == ".env.local"), "{staged}");
        assert!(staged.lines().any(|p| p == "tracked.txt"), "{staged}");
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// Does the object database hold a blob with exactly these bytes?
    fn has_object(d: &Path, bytes: &[u8]) -> bool {
        let sha = String::from_utf8_lossy(
            &git(
                d,
                &["hash-object", "--no-filters", "--stdin"],
                None,
                Some(bytes),
            )
            .unwrap(),
        )
        .trim()
        .to_string();
        git_text(d, &["cat-file", "-e", &sha], None).is_ok()
    }

    /// Secret files are never captured: no blob is made from them, and capture records only their names.
    #[test]
    fn secret_files_are_never_captured() {
        let d = temp_repo("secret-cap");
        fs::write(d.join(".env"), "SECRET=never-in-git-aaa").unwrap();
        fs::write(d.join(".env.local"), "SECRET=never-in-git-bbb").unwrap();
        fs::create_dir_all(d.join("sub")).unwrap();
        fs::write(d.join("sub").join(".env"), "SECRET=never-in-git-ccc").unwrap();
        fs::write(d.join("env.txt"), "not a secret name").unwrap(); // untracked, not ignored: in the main tree
        fs::write(d.join("other.log"), "other ignored file").unwrap();
        let state = state_for("secret-cap");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        for b in [
            &b"SECRET=never-in-git-aaa"[..],
            b"SECRET=never-in-git-bbb",
            b"SECRET=never-in-git-ccc",
        ] {
            assert!(!has_object(&d, b), "a blob was made from a secret file");
        }
        assert_eq!(c.secret_skipped, [".env", ".env.local", "sub/.env"]);
        assert_eq!(show(&d, &c.ref_name, "env.txt"), "not a secret name");
        assert_eq!(
            show(&d, &c.ignored_ref.unwrap(), "other.log"),
            "other ignored file",
            "other ignored files are still captured"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// The hard case: rollback leaves secret files byte-identical (changed, deleted or created by the job); none is "new".
    #[test]
    fn rollback_never_touches_secret_files() {
        let d = temp_repo("secret-rb");
        fs::write(d.join(".env"), "SECRET=original").unwrap();
        fs::write(d.join(".env.local"), "LOCAL=original").unwrap();
        fs::write(d.join("other.log"), "other original").unwrap();
        let state = state_for("secret-rb");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        fs::write(d.join(".env"), "SECRET=written by the job").unwrap();
        fs::remove_file(d.join(".env.local")).unwrap();
        fs::write(d.join(".env.new"), "NEW=made by the job").unwrap();
        fs::write(d.join("other.log"), "other changed").unwrap();
        fs::write(d.join("tracked.txt"), "job edit").unwrap();
        let r = rollback(
            &d,
            &state,
            "j",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(
            fs::read(d.join(".env")).unwrap(),
            b"SECRET=written by the job",
            "never overwritten"
        );
        assert!(
            !d.join(".env.local").exists(),
            "a deleted secret file is not recreated"
        );
        assert_eq!(
            fs::read(d.join(".env.new")).unwrap(),
            b"NEW=made by the job",
            "never deleted as new"
        );
        assert_eq!(fs::read(d.join("other.log")).unwrap(), b"other original");
        assert_eq!(fs::read(d.join("tracked.txt")).unwrap(), b"one");
        assert!(
            r.not_restored.is_empty(),
            "secrets are not even reported: {:?}",
            r.not_restored
        );
        for b in [
            &b"SECRET=original"[..],
            b"SECRET=written by the job",
            b"LOCAL=original",
            b"NEW=made by the job",
        ] {
            assert!(!has_object(&d, b), "a blob was made from a secret file");
        }
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    /// A checkpoint made before this rule may hold a secret file: rollback must not restore it either.
    #[test]
    fn rollback_ignores_a_secret_file_inside_an_old_checkpoint() {
        let d = temp_repo("secret-old");
        fs::write(d.join("a.log"), "a").unwrap();
        let state = state_for("secret-old");
        let c = checkpoint(&d, &state, "j", &opts()).unwrap();
        let blob = String::from_utf8_lossy(
            &git(
                &d,
                &["hash-object", "-w", "--no-filters", "--stdin"],
                None,
                Some(b"SECRET=old"),
            )
            .unwrap(),
        )
        .trim()
        .to_string();
        let old_tree = git_text(
            &d,
            &[
                "rev-parse",
                &format!("{}^{{tree}}", c.ignored_ref.as_ref().unwrap()),
            ],
            None,
        )
        .unwrap();
        let mut input = git(&d, &["ls-tree", "-z", &old_tree], None, None).unwrap();
        input.extend_from_slice(format!("100644 blob {blob}\t.env").as_bytes());
        input.push(0);
        let tree =
            String::from_utf8_lossy(&git(&d, &["mktree", "-z"], None, Some(&input)).unwrap())
                .trim()
                .to_string();
        let commit = commit_tree(&d, &tree, None, "old style").unwrap();
        create_ref(&d, "refs/broadsword/checkpoints-ignored/old", &commit).unwrap();
        let main_commit = git_text(&d, &["rev-parse", &c.ref_name], None).unwrap();
        create_ref(&d, "refs/broadsword/checkpoints/old", &main_commit).unwrap();
        // .env is not on disk: the old checkpoint must not bring it back
        let r = rollback(
            &d,
            &state,
            "old",
            "refs/broadsword/checkpoints/old",
            Some("refs/broadsword/checkpoints-ignored/old"),
            &[],
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert!(!d.join(".env").exists());
        assert!(r.not_restored.is_empty());
        assert_eq!(
            r.secret_skipped,
            [".env"],
            "the skip is reported, never silent"
        );
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn prune_checkpoints_preserves_active_interrupted_kept_queue_and_recent_while_pruning_stale() {
        let d = temp_repo("prune-ckpts");
        let state = state_for("prune-ckpts");
        fs::create_dir_all(d.join("sub")).unwrap();
        let make_ckpt = |id: &str, commit_time: &str| {
            fs::write(d.join("tracked.txt"), format!("tracked-{id}")).unwrap();
            fs::write(d.join("other.log"), format!("ignored-{id}")).unwrap();
            let c = checkpoint(&d, &state, id, &opts()).unwrap();
            // Rewrite checkpoint & raw commits with explicit GIT_COMMITTER_DATE so age ordering is deterministic
            let main_tree = git_text(
                &d,
                &["rev-parse", &format!("{}^{{tree}}", c.ref_name)],
                None,
            )
            .unwrap();
            let raw_ref = format!("{CHECKPOINT_RAW_REFS}/{id}");
            let raw_tree =
                git_text(&d, &["rev-parse", &format!("{raw_ref}^{{tree}}")], None).unwrap();
            let mut raw_cmd = crate::scrub::command_in(&d, "git").unwrap();
            raw_cmd
                .current_dir(&d)
                .args(["commit-tree", &raw_tree, "-m", &format!("raw {id}")])
                .env("GIT_COMMITTER_DATE", commit_time)
                .env("GIT_AUTHOR_DATE", commit_time);
            let raw_out = raw_cmd.output().unwrap();
            assert!(
                raw_out.status.success(),
                "commit-tree raw: {}",
                String::from_utf8_lossy(&raw_out.stderr)
            );
            let new_raw = String::from_utf8(raw_out.stdout)
                .unwrap()
                .trim()
                .to_string();
            git_text(&d, &["update-ref", &raw_ref, &new_raw], None).unwrap();
            let mut main_cmd = crate::scrub::command_in(&d, "git").unwrap();
            main_cmd
                .current_dir(&d)
                .args([
                    "commit-tree",
                    &main_tree,
                    "-m",
                    &format!("ckpt {id}\n\n{RAW_MARK}{raw_ref}"),
                ])
                .env("GIT_COMMITTER_DATE", commit_time)
                .env("GIT_AUTHOR_DATE", commit_time);
            let main_out = main_cmd.output().unwrap();
            assert!(
                main_out.status.success(),
                "commit-tree main: {}",
                String::from_utf8_lossy(&main_out.stderr)
            );
            let new_main = String::from_utf8(main_out.stdout)
                .unwrap()
                .trim()
                .to_string();
            git_text(&d, &["update-ref", &c.ref_name, &new_main], None).unwrap();
            c
        };

        let c_stale_1 = make_ckpt("job-1", "@1700000100 +0000");
        let c_stale_2 = make_ckpt("job-2", "@1700000200 +0000");
        let c_active_old = make_ckpt("job-active-old", "@1700000050 +0000");
        let _c_recent_9 = make_ckpt("job-9", "@1700000300 +0000");
        let _c_recent_10 = make_ckpt("job-10", "@1700000300 +0000"); // same timestamp, higher natural order than job-9

        // Create interrupted*, kept, and queue refs — none may ever be pruned
        let rb = rollback(
            &d,
            &state,
            "job-1",
            &c_stale_1.ref_name,
            c_stale_1.ignored_ref.as_deref(),
            &c_stale_1.skipped,
            c_stale_1.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        let head_sha = head(&d).unwrap();
        create_ref(&d, "refs/broadsword/kept/t1/abc", &head_sha).unwrap();
        create_ref(&d, "refs/broadsword/queue/e1/pre-rebase", &head_sha).unwrap();

        let active: HashSet<String> = ["job-active-old".to_string()].into_iter().collect();
        let rep = prune_checkpoints(&d, &active, 2).unwrap();
        assert_eq!(rep.kept_active, 1, "{rep:?}");
        assert_eq!(rep.kept_completed, 2, "{rep:?}");
        assert_eq!(rep.pruned_families, 2, "{rep:?}");
        assert_eq!(
            rep.deleted_refs, 8,
            "each stale family has 4 refs (checkpoints, -raw, -ignored, index): {rep:?}"
        );

        // Active (even though oldest) and newest 2 completed (job-10, job-9) survive across all 4 ref families
        for keep_id in ["job-active-old", "job-9", "job-10"] {
            for prefix in COMPLETED_CHECKPOINT_PREFIXES {
                assert!(
                    ref_exists(&d, &format!("{prefix}/{keep_id}")),
                    "expected {prefix}/{keep_id} to remain"
                );
            }
        }
        // Stale completed families (job-1, job-2) are deleted across all 4 ref families
        for stale_id in [&c_stale_1, &c_stale_2] {
            assert!(!ref_exists(&d, &stale_id.ref_name), "{}", stale_id.ref_name);
            let id = stale_id
                .ref_name
                .strip_prefix("refs/broadsword/checkpoints/")
                .unwrap();
            for prefix in COMPLETED_CHECKPOINT_PREFIXES {
                assert!(
                    !ref_exists(&d, &format!("{prefix}/{id}")),
                    "{prefix}/{id} must be pruned"
                );
            }
        }
        // ALL interrupted*, kept, and queue refs remain intact
        assert!(ref_exists(&d, &rb.interrupted_ref));
        assert!(ref_exists(&d, "refs/broadsword/interrupted-raw/job-1/1"));
        assert!(ref_exists(
            &d,
            rb.interrupted_ignored_ref.as_deref().unwrap()
        ));
        assert!(ref_exists(&d, rb.interrupted_index_ref.as_deref().unwrap()));
        assert!(ref_exists(&d, "refs/broadsword/kept/t1/abc"));
        assert!(ref_exists(&d, "refs/broadsword/queue/e1/pre-rebase"));
        let _ = c_active_old;
        let _ = fs::remove_dir_all(&state);
        fs::remove_dir_all(&d).unwrap();
    }

    #[test]
    fn ignored_capture_is_default_off_unless_allowlisted_and_expanded_secret_names_blocked() {
        let root = crate::scrub::planted::config_root("git-s1");
        let cfg = Config::load_from(&root).unwrap();
        let d = root.join("projects/demo");
        fs::create_dir_all(d.join(".aws")).unwrap();
        for a in [
            &["init", "-q"][..],
            &["config", "user.email", "t@t"],
            &["config", "user.name", "t"],
            &["config", "core.autocrlf", "false"],
        ] {
            git_text(&d, a, None).unwrap();
        }
        fs::write(d.join("tracked.txt"), "one").unwrap();
        fs::write(d.join(".gitignore"), "*\n!.gitignore\n!tracked.txt\n").unwrap();
        git_text(&d, &["add", "-A"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "init"], None).unwrap();

        fs::write(d.join("keep.log"), "keep-me").unwrap();
        for (rel, body) in [
            ("id_rsa", "SSH_KEY"),
            ("id_ed25519_work", "ED_KEY"),
            ("id_ecdsa.pub", "EC_KEY"),
            ("cert.pem", "PEM_CERT"),
            ("server.key", "TLS_KEY"),
            ("bundle.pfx", "PFX_BYTES"),
            ("store.p12", "P12_BYTES"),
            ("vault.kdbx", "KDBX_BYTES"),
            ("trust.jks", "JKS_BYTES"),
            ("credentials.json", "CRED_JSON"),
            ("prod-service-account-1.json", "SA_HYPHEN"),
            ("dev_service_account.json", "SA_UNDERSCORE"),
            (".npmrc", "NPM_TOKEN"),
            (".pypirc", "PYPI_TOKEN"),
            (".git-credentials", "GIT_CREDS"),
            (".netrc", "NETRC_PASS"),
            ("secrets.toml", "SECRETS_TOML"),
            ("secrets.json", "SECRETS_JSON"),
            (".aws/credentials", "AWS_CREDS"),
        ] {
            assert!(is_secret_in(&d, rel), "expected secret path: {rel}");
            assert!(is_secret_path(rel), "expected secret_path: {rel}");
            assert!(
                is_secret_path(&rel.to_uppercase()),
                "case-insensitive: {rel}"
            );
            fs::write(d.join(rel), body).unwrap();
        }
        // NTFS ADS & trailing dot/space
        assert!(is_secret_path("ID_RSA. :stream"));
        assert!(is_secret_path("sub\\.AWS\\CREDENTIALS."));
        assert!(is_secret_path("my.PEM:ads"));

        let default_opts = Opts::for_project(&cfg, &d);
        assert!(!default_opts.capture_ignored, "default-off ignored capture");
        let ck_off = checkpoint(&d, &cfg.state_dir, "off", &default_opts).unwrap();
        assert!(
            ck_off.ignored_ref.is_none(),
            "no ignored snapshot by default"
        );

        // Opt-in allow-list captures keep.log but NEVER secrets even with `*`
        fs::create_dir_all(cfg.state_dir.join("checkpoint-ignored")).unwrap();
        fs::write(
            cfg.state_dir.join("checkpoint-ignored/demo.allow"),
            "*.log\nid_rsa\n.npmrc\n",
        )
        .unwrap();
        let on_opts = Opts::for_project(&cfg, &d);
        assert!(on_opts.capture_ignored);
        let ck_on = checkpoint(&d, &cfg.state_dir, "on", &on_opts).unwrap();
        let iref = ck_on
            .ignored_ref
            .expect("allow-listed ignored file captured");
        assert_eq!(show(&d, &iref, "keep.log"), "keep-me");
        for rel in [
            "id_rsa",
            "credentials.json",
            ".npmrc",
            ".aws/credentials",
            "secrets.toml",
        ] {
            assert!(
                ck_on.secret_skipped.iter().any(|s| s == rel),
                "missing from secret_skipped: {rel}"
            );
            assert!(
                show(&d, &iref, rel).starts_with('<'),
                "{rel} must not be in ignored ref"
            );
        }
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn batched_cat_file_and_sizes_match_individual_objects() {
        let d = temp_repo("batch");
        let s1 = String::from_utf8_lossy(
            &git(
                &d,
                &["hash-object", "-w", "--no-filters", "--stdin"],
                None,
                Some(b"alpha\nbeta"),
            )
            .unwrap(),
        )
        .trim()
        .to_string();
        let s2 = String::from_utf8_lossy(
            &git(
                &d,
                &["hash-object", "-w", "--no-filters", "--stdin"],
                None,
                Some(b"gamma"),
            )
            .unwrap(),
        )
        .trim()
        .to_string();
        let blobs = cat_file_batch(&d, &[&s1, &s2]).unwrap();
        assert_eq!(blobs, vec![b"alpha\nbeta".to_vec(), b"gamma".to_vec()]);
        let sizes =
            cat_file_sizes(&d, &[&s1, "0000000000000000000000000000000000000000", &s2]).unwrap();
        assert_eq!(sizes, vec![Some(10), None, Some(5)]);
        assert!(cat_file_batch(&d, &["0000000000000000000000000000000000000000"]).is_err());
        let _ = fs::remove_dir_all(d.parent().unwrap());
    }

    /// Hard-linked files (nlink > 1) are never captured by `checkpoint` (tracked, untracked, or
    /// allowlisted ignored) and are refused by `Guard::write` and `Guard::remove` even if hard-linked
    /// after capture, while ordinary single-link files are unchanged.
    #[cfg(unix)]
    #[test]
    fn checkpoint_and_guard_refuse_hard_linked_files_while_keeping_ordinary_files() {
        let d = temp_repo("hardlink-unit");
        fs::write(d.join("tracked_link.txt"), "before link").unwrap();
        git_text(&d, &["add", "tracked_link.txt"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "tracked_link"], None).unwrap();

        let secret = b"API_KEY=sk-fake-unit-hardlink\n";
        fs::write(d.join(".env.swap"), secret).unwrap();
        fs::remove_file(d.join("tracked_link.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("tracked_link.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("untracked_link.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("ignored_link.log")).unwrap();
        fs::write(d.join("ordinary.txt"), "ordinary body").unwrap();
        fs::write(d.join("ordinary.log"), "ordinary ignored").unwrap();

        let state = state_for("hardlink-unit");
        let c = checkpoint(&d, &state, "hl", &opts()).unwrap();
        for rf in [
            c.ref_name.as_str(),
            &format!("{CHECKPOINT_RAW_REFS}/hl"),
            c.ignored_ref.as_deref().unwrap(),
        ] {
            let paths = tree_paths(&d, rf);
            for forbidden in [
                ".env.swap",
                "tracked_link.txt",
                "untracked_link.txt",
                "ignored_link.log",
            ] {
                assert!(
                    !paths.iter().any(|p| p == forbidden),
                    "{forbidden} must not be in {rf}: {paths:?}"
                );
            }
        }
        assert!(
            !has_object(&d, secret),
            "hard-linked secret bytes must never enter the object store"
        );
        assert_eq!(show(&d, &c.ref_name, "tracked.txt"), "one");
        assert_eq!(show(&d, &c.ref_name, "ordinary.txt"), "ordinary body");
        assert_eq!(
            show(&d, c.ignored_ref.as_deref().unwrap(), "ordinary.log"),
            "ordinary ignored"
        );
        assert_eq!(c.secret_skipped, [".env.swap"]);
        assert_eq!(
            c.refused,
            ["ignored_link.log", "tracked_link.txt", "untracked_link.txt"]
        );

        // Guard TOCTOU defense: even when a path IS in `snapshot` with matching bytes, creating a
        // hard link before `Guard::write` or `Guard::remove` must cause both to refuse and skip.
        let blob = |bytes: &[u8]| {
            String::from_utf8_lossy(
                &git(
                    &d,
                    &["hash-object", "-w", "--no-filters", "--stdin"],
                    None,
                    Some(bytes),
                )
                .unwrap(),
            )
            .trim()
            .to_string()
        };
        let change = |p: &str, sha: &str| Change {
            status: 'M',
            mode: "100644".into(),
            sha: sha.into(),
            path: p.into(),
        };
        let target = blob(b"checkpoint replacement");
        fs::write(d.join("snap_write.txt"), "shared write").unwrap();
        fs::write(d.join("snap_remove.txt"), "shared remove").unwrap();
        fs::write(d.join("plain_write.txt"), "plain write").unwrap();
        fs::write(d.join("plain_remove.txt"), "plain remove").unwrap();
        let mut snapshot = HashMap::new();
        snapshot.insert("snap_write.txt".to_string(), blob(b"shared write"));
        snapshot.insert("snap_remove.txt".to_string(), blob(b"shared remove"));
        snapshot.insert("plain_write.txt".to_string(), blob(b"plain write"));
        snapshot.insert("plain_remove.txt".to_string(), blob(b"plain remove"));

        fs::hard_link(d.join("snap_write.txt"), d.join("alias_write.txt")).unwrap();
        fs::hard_link(d.join("snap_remove.txt"), d.join("alias_remove.txt")).unwrap();

        let mut g = Guard::new(&d, snapshot, Vec::new());
        assert!(!g.write(&change("snap_write.txt", &target)).unwrap());
        assert!(!g.remove("snap_remove.txt").unwrap());
        assert_eq!(
            fs::read_to_string(d.join("snap_write.txt")).unwrap(),
            "shared write"
        );
        assert_eq!(
            fs::read_to_string(d.join("alias_write.txt")).unwrap(),
            "shared write"
        );
        assert_eq!(
            fs::read_to_string(d.join("snap_remove.txt")).unwrap(),
            "shared remove"
        );
        assert_eq!(
            fs::read_to_string(d.join("alias_remove.txt")).unwrap(),
            "shared remove"
        );
        assert_eq!(g.skipped, ["snap_write.txt", "snap_remove.txt"]);

        // Ordinary single-link files still restore and remove cleanly.
        assert!(g.write(&change("plain_write.txt", &target)).unwrap());
        assert_eq!(
            fs::read_to_string(d.join("plain_write.txt")).unwrap(),
            "checkpoint replacement"
        );
        assert!(g.remove("plain_remove.txt").unwrap());
        assert!(!d.join("plain_remove.txt").exists());

        let _ = fs::remove_dir_all(&state);
        let _ = fs::remove_dir_all(d.parent().unwrap());
    }

    /// Regression (AR-K06 blocker 1 — capture TOCTOU): swapping a validated working-tree file
    /// (including an allowlisted ignored file) for a hard link to a secret AFTER handle staging
    /// and BEFORE git hashes/stages it must NEVER save secret bytes into raw, staged, or ignored
    /// trees; adding a hard link DURING handle read must fail post-read revalidation and refuse
    /// the file before any object is written.
    #[cfg(unix)]
    #[test]
    fn capture_toctou_hard_link_swap_never_saves_secret_into_raw_staged_or_ignored_trees() {
        let d = temp_repo("toctou-cap");
        let state = state_for("toctou-cap");
        fs::write(d.join("notes.txt"), "ordinary notes\n").unwrap();
        git_text(&d, &["add", "notes.txt"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "notes"], None).unwrap();
        fs::write(d.join("keep.log"), "ordinary log\n").unwrap();
        let secret = b"API_KEY=sk-fake-capture-toctou-secret\n";
        fs::write(d.join(".env.swap"), secret).unwrap();

        // Part A: swap both `notes.txt` and ignored `keep.log` for hard links to `.env.swap`
        // right after validation/staging and before git hashes or stages them.
        let d_main = d.clone();
        let d_ign = d.clone();
        let mut after_main = move || {
            fs::remove_file(d_main.join("notes.txt")).unwrap();
            fs::hard_link(d_main.join(".env.swap"), d_main.join("notes.txt")).unwrap();
        };
        let mut after_ign = move || {
            fs::remove_file(d_ign.join("keep.log")).unwrap();
            fs::hard_link(d_ign.join(".env.swap"), d_ign.join("keep.log")).unwrap();
        };
        let mut hooks = CaptureHooks {
            on_during_read: None,
            on_after_stage: Some(&mut after_main),
            on_after_stage_ignored: Some(&mut after_ign),
        };
        let cap = capture_inner(&d, &state, "toctou-a", &opts(), &mut hooks).unwrap();
        assert_eq!(show(&d, &cap.raw_tree, "notes.txt"), "ordinary notes");
        assert_eq!(show(&d, &cap.tree, "notes.txt"), "ordinary notes");
        assert_eq!(
            show(&d, cap.ignored_tree.as_deref().unwrap(), "keep.log"),
            "ordinary log"
        );
        assert!(
            !has_object(&d, secret),
            "secret bytes must never enter the object store via capture TOCTOU"
        );

        // Part B: add a hard link while the file handle is being read, before post-read check.
        let during_main_body = b"during-read-main-secret-body\n";
        let during_ign_body = b"during-read-ign-secret-body\n";
        fs::write(d.join("during.txt"), during_main_body).unwrap();
        fs::write(d.join("during.log"), during_ign_body).unwrap();
        let d_read = d.clone();
        let mut during_read = move |rel: &str| {
            if rel == "during.txt" {
                fs::hard_link(d_read.join("during.txt"), d_read.join("alias_during.txt")).unwrap();
            } else if rel == "during.log" {
                fs::hard_link(d_read.join("during.log"), d_read.join("alias_during.log")).unwrap();
            }
        };
        let mut hooks_b = CaptureHooks {
            on_during_read: Some(&mut during_read),
            on_after_stage: None,
            on_after_stage_ignored: None,
        };
        let cap_b = capture_inner(&d, &state, "toctou-b", &opts(), &mut hooks_b).unwrap();
        assert!(
            cap_b.refused.iter().any(|p| p == "during.txt")
                && cap_b.refused.iter().any(|p| p == "during.log"),
            "files hard-linked during read must be refused: {:?}",
            cap_b.refused
        );
        for t in [&cap_b.raw_tree, &cap_b.tree] {
            let paths = tree_paths(&d, t);
            assert!(!paths.iter().any(|p| p == "during.txt"), "{paths:?}");
        }
        if let Some(ign_t) = cap_b.ignored_tree.as_deref() {
            let paths = tree_paths(&d, ign_t);
            assert!(!paths.iter().any(|p| p == "during.log"), "{paths:?}");
        }
        assert!(!has_object(&d, during_main_body));
        assert!(!has_object(&d, during_ign_body));

        let _ = fs::remove_dir_all(&state);
        let _ = fs::remove_dir_all(d.parent().unwrap());
    }

    /// Regression (AR-K06 blocker 2 — index refs leak staged hard links): staged hard-linked files
    /// must be excluded from both `refs/broadsword/index/<id>` and
    /// `refs/broadsword/interrupted-index/<id>/<attempt>`, their blobs must never become reachable
    /// from any `refs/broadsword/*` ref, and rollback must preserve their real index entries
    /// safely while failing closed (`not_restored`) until they are unstaged and removed.
    #[cfg(unix)]
    #[test]
    fn staged_hard_linked_files_are_excluded_from_index_refs_and_preserved_on_rollback() {
        let assert_blob_unreachable = |d: &Path, sha: &str| {
            let refs = git_text(
                d,
                &["for-each-ref", "--format=%(refname)", "refs/broadsword/"],
                None,
            )
            .unwrap();
            let mut args = vec!["rev-list", "--objects"];
            args.extend(refs.lines());
            assert!(args.len() > 2, "expected broadsword refs");
            let objs = git_text(d, &args, None).unwrap();
            assert!(
                !objs.lines().any(|l| l.starts_with(sha)),
                "staged hard-link secret blob {sha} is reachable from refs/broadsword/*"
            );
        };

        // Part A: pre-checkpoint staged hard link excluded from `refs/broadsword/index/<id>`.
        let d_pre = temp_repo("idx-hl-pre");
        let state_pre = state_for("idx-hl-pre");
        let pre_secret = b"API_KEY=sk-fake-staged-pre-hl\n";
        fs::write(d_pre.join(".env.swap"), pre_secret).unwrap();
        fs::hard_link(d_pre.join(".env.swap"), d_pre.join("pre_link.txt")).unwrap();
        git_text(&d_pre, &["add", "pre_link.txt"], None).unwrap();
        let pre_blob = git_text(&d_pre, &["rev-parse", ":pre_link.txt"], None).unwrap();
        let idx_before = git_text(&d_pre, &["ls-files", "--stage"], None).unwrap();

        let c_pre = checkpoint(&d_pre, &state_pre, "idxpre", &opts()).unwrap();
        assert!(
            c_pre.refused.iter().any(|p| p == "pre_link.txt"),
            "{:?}",
            c_pre.refused
        );
        let idx_paths = tree_paths(&d_pre, "refs/broadsword/index/idxpre");
        assert!(
            !idx_paths.iter().any(|p| p == "pre_link.txt"),
            "pre_link.txt must be excluded from index ref: {idx_paths:?}"
        );
        assert!(idx_paths.iter().any(|p| p == "tracked.txt"));
        assert_blob_unreachable(&d_pre, &pre_blob);
        assert_eq!(
            git_text(&d_pre, &["ls-files", "--stage"], None).unwrap(),
            idx_before,
            "checkpoint must not mutate the real index"
        );
        let _ = fs::remove_dir_all(&state_pre);
        let _ = fs::remove_dir_all(d_pre.parent().unwrap());

        // Part B: mid-run staged hard links excluded from `interrupted-index` and safely preserved
        // in the real index during rollback, while ordinary staged files roll back normally.
        let d = temp_repo("idx-hl-mid");
        let state = state_for("idx-hl-mid");
        fs::write(d.join("notes.txt"), "ordinary notes\n").unwrap();
        git_text(&d, &["add", "notes.txt"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "notes"], None).unwrap();

        let c = checkpoint(&d, &state, "idxmid", &opts()).unwrap();
        assert!(c.refused.is_empty());

        let mid_secret = b"API_KEY=sk-fake-staged-mid-hl\n";
        fs::write(d.join(".env.swap"), mid_secret).unwrap();
        fs::remove_file(d.join("notes.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("notes.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("mid_link.txt")).unwrap();
        fs::write(d.join("ordinary_staged.txt"), "ordinary staged\n").unwrap();
        git_text(
            &d,
            &["add", "notes.txt", "mid_link.txt", "ordinary_staged.txt"],
            None,
        )
        .unwrap();
        let mid_blob = git_text(&d, &["rev-parse", ":mid_link.txt"], None).unwrap();
        let staged_notes = git_text(&d, &["ls-files", "--stage", "notes.txt"], None).unwrap();
        let staged_mid = git_text(&d, &["ls-files", "--stage", "mid_link.txt"], None).unwrap();

        let rb = rollback(
            &d,
            &state,
            "idxmid",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        let int_idx = rb.interrupted_index_ref.as_deref().unwrap();
        let int_paths = tree_paths(&d, int_idx);
        assert!(
            !int_paths
                .iter()
                .any(|p| p == "notes.txt" || p == "mid_link.txt"),
            "staged hard links must be excluded from {int_idx}: {int_paths:?}"
        );
        assert!(
            int_paths.iter().any(|p| p == "ordinary_staged.txt"),
            "ordinary staged files remain saved in {int_idx}: {int_paths:?}"
        );
        assert_blob_unreachable(&d, &mid_blob);
        assert_eq!(
            git_text(&d, &["ls-files", "--stage", "notes.txt"], None).unwrap(),
            staged_notes,
            "staged hard-linked tracked entry must be preserved untouched in real index"
        );
        assert_eq!(
            git_text(&d, &["ls-files", "--stage", "mid_link.txt"], None).unwrap(),
            staged_mid,
            "staged hard-linked untracked entry must be preserved untouched in real index"
        );
        assert!(
            !git_text(&d, &["ls-files"], None)
                .unwrap()
                .lines()
                .any(|p| p == "ordinary_staged.txt"),
            "ordinary staged file must roll back out of the real index"
        );
        assert!(!d.join("ordinary_staged.txt").exists());
        assert!(
            rb.not_restored.iter().any(|p| p == "notes.txt")
                && rb.not_restored.iter().any(|p| p == "mid_link.txt"),
            "preserved hard-linked index entries must fail closed in not_restored: {:?}",
            rb.not_restored
        );
        assert_eq!(fs::read(d.join(".env.swap")).unwrap(), mid_secret);

        // Once the user unstages and removes the hard links, retry succeeds cleanly.
        git_text(
            &d,
            &["rm", "-q", "--cached", "notes.txt", "mid_link.txt"],
            None,
        )
        .unwrap();
        fs::remove_file(d.join("notes.txt")).unwrap();
        fs::remove_file(d.join("mid_link.txt")).unwrap();
        let rb2 = rollback(
            &d,
            &state,
            "idxmid",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert!(rb2.not_restored.is_empty(), "{:?}", rb2.not_restored);
        assert_eq!(fs::read(d.join("notes.txt")).unwrap(), b"ordinary notes\n");
        assert!(!d.join("mid_link.txt").exists());
        assert_eq!(fs::read(d.join(".env.swap")).unwrap(), mid_secret);
        assert_blob_unreachable(&d, &mid_blob);

        let _ = fs::remove_dir_all(&state);
        let _ = fs::remove_dir_all(d.parent().unwrap());
    }

    /// Regression (AR-K06 blocker 3 — rollback TOCTOU): adding a hard link during `Guard`'s byte
    /// comparison must be caught by post-comparison revalidation and skipped for both write and
    /// remove; even a hard link added right before atomic replacement must NEVER write through the
    /// shared inode (the alias keeps its original bytes untouched).
    #[cfg(unix)]
    #[test]
    fn rollback_toctou_hard_link_during_compare_and_before_replace_never_writes_shared_inode() {
        use std::os::unix::fs::MetadataExt;
        let d = temp_repo("toctou-rb");
        let blob = |bytes: &[u8]| {
            String::from_utf8_lossy(
                &git(
                    &d,
                    &["hash-object", "-w", "--no-filters", "--stdin"],
                    None,
                    Some(bytes),
                )
                .unwrap(),
            )
            .trim()
            .to_string()
        };
        let change = |p: &str, sha: &str| Change {
            status: 'M',
            mode: "100644".into(),
            sha: sha.into(),
            path: p.into(),
        };
        let target = blob(b"checkpoint restored bytes\n");

        fs::write(d.join("write_race.txt"), "during-compare write bytes\n").unwrap();
        fs::write(d.join("remove_race.txt"), "during-compare remove bytes\n").unwrap();
        fs::write(d.join("replace_race.txt"), "before-replace bytes\n").unwrap();
        let mut snapshot = HashMap::new();
        snapshot.insert(
            "write_race.txt".to_string(),
            blob(b"during-compare write bytes\n"),
        );
        snapshot.insert(
            "remove_race.txt".to_string(),
            blob(b"during-compare remove bytes\n"),
        );
        snapshot.insert(
            "replace_race.txt".to_string(),
            blob(b"before-replace bytes\n"),
        );

        let mut g = Guard::new(&d, snapshot, Vec::new());
        let d_cmp = d.clone();
        g.on_during_compare = Some(Box::new(move |rel: &str| {
            if rel == "write_race.txt" {
                fs::hard_link(
                    d_cmp.join("write_race.txt"),
                    d_cmp.join("alias_write_race.txt"),
                )
                .unwrap();
            } else if rel == "remove_race.txt" {
                fs::hard_link(
                    d_cmp.join("remove_race.txt"),
                    d_cmp.join("alias_remove_race.txt"),
                )
                .unwrap();
            }
        }));
        let d_rep = d.clone();
        g.on_before_replace = Some(Box::new(move |rel: &str| {
            if rel == "replace_race.txt" {
                fs::hard_link(
                    d_rep.join("replace_race.txt"),
                    d_rep.join("alias_replace_race.txt"),
                )
                .unwrap();
            }
        }));

        // Sub-case A: hard link added during byte comparison -> Guard::write refuses & skips.
        assert!(!g.write(&change("write_race.txt", &target)).unwrap());
        assert_eq!(
            fs::read_to_string(d.join("write_race.txt")).unwrap(),
            "during-compare write bytes\n"
        );
        assert_eq!(
            fs::read_to_string(d.join("alias_write_race.txt")).unwrap(),
            "during-compare write bytes\n"
        );
        assert_eq!(
            fs::symlink_metadata(d.join("alias_write_race.txt"))
                .unwrap()
                .nlink(),
            2
        );

        // Sub-case B: hard link added during byte comparison -> Guard::remove refuses & skips.
        assert!(!g.remove("remove_race.txt").unwrap());
        assert_eq!(
            fs::read_to_string(d.join("remove_race.txt")).unwrap(),
            "during-compare remove bytes\n"
        );
        assert_eq!(
            fs::read_to_string(d.join("alias_remove_race.txt")).unwrap(),
            "during-compare remove bytes\n"
        );
        assert_eq!(g.skipped, ["write_race.txt", "remove_race.txt"]);

        // Sub-case C: hard link added after final revalidation, right before atomic replace ->
        // atomic exchange detects `nlink != 1`, swaps back untouched, skips the path, and NEVER
        // writes through the shared inode.
        assert!(!g.write(&change("replace_race.txt", &target)).unwrap());
        assert_eq!(
            fs::read_to_string(d.join("replace_race.txt")).unwrap(),
            "before-replace bytes\n",
            "hard-linked target must be swapped back untouched"
        );
        assert_eq!(
            fs::read_to_string(d.join("alias_replace_race.txt")).unwrap(),
            "before-replace bytes\n",
            "alias must never be overwritten through the shared inode"
        );
        let m_target = fs::symlink_metadata(d.join("replace_race.txt")).unwrap();
        let m_alias = fs::symlink_metadata(d.join("alias_replace_race.txt")).unwrap();
        assert_eq!(m_target.nlink(), 2);
        assert_eq!(m_alias.nlink(), 2);
        assert_eq!(
            (m_target.dev(), m_target.ino()),
            (m_alias.dev(), m_alias.ino())
        );
        assert_eq!(
            g.skipped,
            ["write_race.txt", "remove_race.txt", "replace_race.txt"]
        );
        assert!(
            !fs::read_dir(&d).unwrap().flatten().any(|e| e
                .file_name()
                .to_string_lossy()
                .starts_with(".broadsword-restore-")),
            "no restore temp files left behind"
        );

        let _ = fs::remove_dir_all(d.parent().unwrap());
    }

    /// Regression (OP-K06b BLOCKING 1): replacing, deleting, hard-linking, or turning the target
    /// into a directory right before `Guard::write`'s atomic exchange must NEVER destroy the
    /// concurrent replacement. `renameat2(RENAME_EXCHANGE)` detects the mismatch, swaps the
    /// replacement back intact, cleans up the restore temp file, and lists the path in `skipped`.
    #[cfg(unix)]
    #[test]
    fn guard_write_before_replace_never_destroys_concurrent_replacement() {
        use std::os::unix::fs::MetadataExt;
        let d = temp_repo("toctou-swap");
        let blob = |bytes: &[u8]| {
            String::from_utf8_lossy(
                &git(
                    &d,
                    &["hash-object", "-w", "--no-filters", "--stdin"],
                    None,
                    Some(bytes),
                )
                .unwrap(),
            )
            .trim()
            .to_string()
        };
        let change = |p: &str, sha: &str| Change {
            status: 'M',
            mode: "100644".into(),
            sha: sha.into(),
            path: p.into(),
        };
        let target = blob(b"checkpoint restored bytes\n");
        let secret = b"API_KEY=sk-fake-swap-secret\n";
        fs::write(d.join(".env.swap"), secret).unwrap();

        let mut snapshot = HashMap::new();
        for (name, body) in [
            ("replaced.txt", b"old replaced\n".as_slice()),
            ("replaced_hl.txt", b"old replaced hl\n".as_slice()),
            ("vanished.txt", b"old vanished\n".as_slice()),
            ("swapped_dir.txt", b"old dir target\n".as_slice()),
            ("plain.txt", b"old plain\n".as_slice()),
        ] {
            fs::write(d.join(name), body).unwrap();
            snapshot.insert(name.to_string(), blob(body));
        }
        let plain_meta_before = fs::symlink_metadata(d.join("plain.txt")).unwrap();

        let mut g = Guard::new(&d, snapshot, Vec::new());
        let d_hook = d.clone();
        g.on_before_replace = Some(Box::new(move |rel: &str| match rel {
            "replaced.txt" => {
                fs::remove_file(d_hook.join("replaced.txt")).unwrap();
                fs::write(d_hook.join("replaced.txt"), "brand-new unsaved bytes\n").unwrap();
            }
            "replaced_hl.txt" => {
                fs::remove_file(d_hook.join("replaced_hl.txt")).unwrap();
                fs::hard_link(d_hook.join(".env.swap"), d_hook.join("replaced_hl.txt")).unwrap();
            }
            "vanished.txt" => {
                fs::remove_file(d_hook.join("vanished.txt")).unwrap();
            }
            "swapped_dir.txt" => {
                fs::remove_file(d_hook.join("swapped_dir.txt")).unwrap();
                fs::create_dir(d_hook.join("swapped_dir.txt")).unwrap();
                fs::write(d_hook.join("swapped_dir.txt/child.txt"), "inside dir\n").unwrap();
            }
            _ => {}
        }));

        // 1. Concurrent `rm` + new file: new bytes MUST survive intact and path MUST be skipped.
        assert!(!g.write(&change("replaced.txt", &target)).unwrap());
        assert_eq!(
            fs::read_to_string(d.join("replaced.txt")).unwrap(),
            "brand-new unsaved bytes\n"
        );
        assert_eq!(
            fs::symlink_metadata(d.join("replaced.txt"))
                .unwrap()
                .nlink(),
            1
        );

        // 2. Concurrent `rm` + hard link to `.env.swap`: secret and hard link survive untouched.
        assert!(!g.write(&change("replaced_hl.txt", &target)).unwrap());
        assert_eq!(fs::read(d.join(".env.swap")).unwrap(), secret);
        assert_eq!(fs::read(d.join("replaced_hl.txt")).unwrap(), secret);
        assert_eq!(
            fs::symlink_metadata(d.join("replaced_hl.txt"))
                .unwrap()
                .nlink(),
            2
        );

        // 3. Concurrent `rm`: deleted target stays absent and path is skipped.
        assert!(!g.write(&change("vanished.txt", &target)).unwrap());
        assert!(fs::symlink_metadata(d.join("vanished.txt")).is_err());

        // 4. Concurrent `rm` + directory: directory and its children survive intact and path is skipped.
        assert!(!g.write(&change("swapped_dir.txt", &target)).unwrap());
        assert!(fs::symlink_metadata(d.join("swapped_dir.txt"))
            .unwrap()
            .is_dir());
        assert_eq!(
            fs::read_to_string(d.join("swapped_dir.txt/child.txt")).unwrap(),
            "inside dir\n"
        );

        assert_eq!(
            g.skipped,
            [
                "replaced.txt",
                "replaced_hl.txt",
                "vanished.txt",
                "swapped_dir.txt"
            ]
        );

        // 5. Ordinary unraced file still restores cleanly to a fresh single-link inode.
        assert!(g.write(&change("plain.txt", &target)).unwrap());
        assert_eq!(
            fs::read_to_string(d.join("plain.txt")).unwrap(),
            "checkpoint restored bytes\n"
        );
        let plain_meta_after = fs::symlink_metadata(d.join("plain.txt")).unwrap();
        assert_eq!(plain_meta_after.nlink(), 1);
        assert_ne!(
            (plain_meta_before.dev(), plain_meta_before.ino()),
            (plain_meta_after.dev(), plain_meta_after.ino())
        );

        assert!(
            !fs::read_dir(&d).unwrap().flatten().any(|e| e
                .file_name()
                .to_string_lossy()
                .starts_with(".broadsword-restore-")),
            "no restore temp files left behind"
        );

        let _ = fs::remove_dir_all(d.parent().unwrap());
    }

    /// Regression (OP-K06b BLOCKING 2): a hard link created mid-run and never staged (`cap.refused`
    /// at rollback time) must be reported in `Rollback.refused` AND `Rollback.not_restored` so
    /// rollback fails closed instead of silently reporting success while leaving the hard link behind.
    #[cfg(unix)]
    #[test]
    fn rollback_reports_mid_run_unstaged_hard_link_in_refused_and_not_restored() {
        let d = temp_repo("mid-hl-refused");
        let state = state_for("mid-hl-refused");
        let secret = b"API_KEY=sk-fake-mid-unstaged-hl\n";
        fs::write(d.join(".env.swap"), secret).unwrap();

        let c = checkpoint(&d, &state, "midhl", &opts()).unwrap();
        assert!(c.refused.is_empty());

        fs::write(d.join("tracked.txt"), "job edit").unwrap();
        fs::write(d.join("ordinary_new.txt"), "genuinely new").unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("leak.txt")).unwrap();

        let rb = rollback(
            &d,
            &state,
            "midhl",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert_eq!(rb.refused, ["leak.txt"]);
        assert_eq!(rb.not_restored, ["leak.txt"]);
        assert_eq!(fs::read_to_string(d.join("tracked.txt")).unwrap(), "one");
        assert!(!d.join("ordinary_new.txt").exists());
        assert_eq!(fs::read(d.join(".env.swap")).unwrap(), secret);
        assert_eq!(fs::read(d.join("leak.txt")).unwrap(), secret);
        assert!(!has_object(&d, secret));

        // Once the operator removes `leak.txt`, retry finishes cleanly.
        fs::remove_file(d.join("leak.txt")).unwrap();
        let rb2 = rollback(
            &d,
            &state,
            "midhl",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();
        assert!(rb2.refused.is_empty(), "{:?}", rb2.refused);
        assert!(rb2.not_restored.is_empty(), "{:?}", rb2.not_restored);
        assert_eq!(fs::read(d.join(".env.swap")).unwrap(), secret);
        assert!(!has_object(&d, secret));

        let _ = fs::remove_dir_all(&state);
        let _ = fs::remove_dir_all(d.parent().unwrap());
    }

    /// Regression (AR-K06 blocker 4 — silent checkpoint omission): pre-existing hard links are
    /// recorded in `Checkpoint.refused` and pinned in the checkpoint commit; if replaced with an
    /// ordinary file before rollback, rollback must NOT delete the replacement file as newly
    /// created and must report the refused paths in `not_restored` instead of false success.
    #[cfg(unix)]
    #[test]
    fn pre_existing_hard_link_is_recorded_and_rollback_never_deletes_replacement_or_reports_success(
    ) {
        let d = temp_repo("pre-hl-rb");
        let state = state_for("pre-hl-rb");
        fs::write(d.join("tracked_hl.txt"), "committed original").unwrap();
        git_text(&d, &["add", "tracked_hl.txt"], None).unwrap();
        git_text(&d, &["commit", "-q", "-m", "tracked_hl"], None).unwrap();

        let secret = b"API_KEY=sk-fake-preexisting-hl\n";
        fs::write(d.join(".env.swap"), secret).unwrap();
        fs::remove_file(d.join("tracked_hl.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("tracked_hl.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("untracked_hl.txt")).unwrap();
        fs::hard_link(d.join(".env.swap"), d.join("ignored_hl.log")).unwrap();

        let c = checkpoint(&d, &state, "prehl", &opts()).unwrap();
        assert_eq!(
            c.refused,
            ["ignored_hl.log", "tracked_hl.txt", "untracked_hl.txt"]
        );
        assert!(!has_object(&d, secret));

        // Replace all three pre-existing hard links with ordinary single-link files, edit a normal
        // tracked file, and create one genuinely new ordinary file.
        for (name, body) in [
            ("tracked_hl.txt", "precious tracked replacement"),
            ("untracked_hl.txt", "precious untracked replacement"),
            ("ignored_hl.log", "precious ignored replacement"),
        ] {
            fs::remove_file(d.join(name)).unwrap();
            fs::write(d.join(name), body).unwrap();
        }
        fs::write(d.join("tracked.txt"), "job edit").unwrap();
        fs::write(d.join("ordinary_new.txt"), "genuinely new").unwrap();

        let rb = rollback(
            &d,
            &state,
            "prehl",
            &c.ref_name,
            c.ignored_ref.as_deref(),
            &c.skipped,
            c.index_tree.as_deref(),
            &opts(),
        )
        .unwrap();

        // Replacement files at checkpoint-refused paths must survive untouched!
        assert_eq!(
            fs::read_to_string(d.join("tracked_hl.txt")).unwrap(),
            "precious tracked replacement"
        );
        assert_eq!(
            fs::read_to_string(d.join("untracked_hl.txt")).unwrap(),
            "precious untracked replacement"
        );
        assert_eq!(
            fs::read_to_string(d.join("ignored_hl.log")).unwrap(),
            "precious ignored replacement"
        );
        for p in ["ignored_hl.log", "tracked_hl.txt", "untracked_hl.txt"] {
            assert!(
                rb.not_restored.iter().any(|x| x == p),
                "{p} must be reported in not_restored: {:?}",
                rb.not_restored
            );
        }
        // Ordinary files still roll back normally.
        assert_eq!(fs::read_to_string(d.join("tracked.txt")).unwrap(), "one");
        assert!(!d.join("ordinary_new.txt").exists());
        assert_eq!(rb.removed, 1);
        assert_eq!(rb.restored, 1);
        assert_eq!(fs::read(d.join(".env.swap")).unwrap(), secret);
        assert!(!has_object(&d, secret));

        let _ = fs::remove_dir_all(&state);
        let _ = fs::remove_dir_all(d.parent().unwrap());
    }
}
