use super::*;
use std::borrow::Cow;
use std::collections::{HashMap, HashSet};
use std::io::Read;

/// Maximum `.pdb` size (in bytes) scanned automatically during artifact provenance checks.
/// Larger `.pdb`s still have their companion `.exe` and `.d` files inspected.
const MAX_PDB_SCAN_BYTES: u64 = 64 * 1024 * 1024;

/// A compiled build artifact whose embedded paths or dep-info reference a checkout other than the active one.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Contamination {
    pub artifact: PathBuf,
    pub foreign_path: String,
    pub kind: &'static str,
}

/// Pre-normalized directory roots used to judge whether an absolute path embedded in an artifact belongs
/// to the active checkout `dir` or to a foreign checkout / deleted worktree.
#[derive(Debug, Clone)]
pub struct Context {
    active_dirs: Vec<String>,
    roots: Vec<String>,
    build_dirs: Vec<String>,
    worktrees_dirs: Vec<String>,
    projects_dirs: Vec<String>,
    state_dirs: Vec<String>,
    scratch_dirs: Vec<String>,
    allowed_shared_dirs: Vec<String>,
    temp_dirs: Vec<String>,
    active_is_root: bool,
    /// True if any root, worktrees_dir, or temp_dir has only one path segment (e.g. `/tmp`).
    has_single_seg_target: bool,
}

fn normalize_slashes_only(raw: &str) -> String {
    let mut s = raw.trim().replace('\\', "/");
    if let Some(rest) = s.strip_prefix("//?/") {
        s = rest.to_string();
    }
    if cfg!(windows) {
        s.to_ascii_lowercase()
    } else {
        s
    }
}

pub fn normalize_str(raw: &str) -> String {
    let mut s = raw.trim().replace('\\', "/");
    if let Some(rest) = s.strip_prefix("//?/") {
        s = rest.to_string();
    }
    // Resolve `.` and `..` segments lexically so paths like `crates/broadsword/../../scratch`
    // normalize cleanly to `scratch` before prefix comparisons.
    let prefix = if s.as_bytes().get(1) == Some(&b':')
        && s.as_bytes().first().is_some_and(u8::is_ascii_alphabetic)
    {
        let p = s[..2].to_string();
        s = s[2..].to_string();
        p
    } else {
        String::new()
    };
    let is_abs = s.starts_with('/');
    let mut stack: Vec<&str> = Vec::new();
    for seg in s.split('/') {
        match seg {
            "" | "." => {}
            ".." => {
                if let Some(top) = stack.last().copied() {
                    if top != ".." {
                        stack.pop();
                        continue;
                    }
                }
                if !is_abs {
                    stack.push("..");
                }
            }
            other => stack.push(other),
        }
    }
    let joined = stack.join("/");
    let mut out = if !prefix.is_empty() && is_abs {
        format!("{prefix}/{joined}")
    } else if !prefix.is_empty() {
        format!("{prefix}{joined}")
    } else if is_abs {
        format!("/{joined}")
    } else {
        joined
    };
    if out.len() > 3 && out.ends_with('/') {
        out.pop();
    }
    if cfg!(windows) {
        out.to_ascii_lowercase()
    } else {
        out
    }
}

fn path_variants(p: &Path) -> Vec<String> {
    let mut out = Vec::new();
    let lex = normalize_str(&crate::config::normalize(p).to_string_lossy());
    if !lex.is_empty() {
        out.push(lex);
    }
    if let Ok(canon) = p.canonicalize() {
        let c = normalize_str(&canon.to_string_lossy());
        if !c.is_empty() && !out.contains(&c) {
            out.push(c);
        }
    }
    out
}

fn is_under(path_norm: &str, parent_norm: &str) -> bool {
    let parent = parent_norm.trim_end_matches('/');
    if parent.is_empty() {
        return false;
    }
    path_norm == parent
        || path_norm
            .strip_prefix(parent)
            .is_some_and(|rest| rest.starts_with('/'))
}

fn is_under_any(path_norm: &str, parents: &[String]) -> bool {
    parents.iter().any(|p| is_under(path_norm, p))
}

/// Matches `parent` or `parent` immediately followed by non-path text packed in `.rdata` (Rust string
/// literals like `env!("CARGO_MANIFEST_DIR")` are not null-terminated, so `.rdata` may pack `"assert..."`
/// or `"unit_tsrc/lib.rs"` immediately after the manifest directory without a `/`). A real sibling
/// directory like `proj-wt/src/lib.rs` is still rejected when `rest` starts with `-`/`_`/`.` before `/`
/// or contains `/src/`, `/tests/`, `/benches/`, `/examples/`, or `/cargo.toml`.
fn matches_active_dir(path_norm: &str, active_norm: &str) -> bool {
    if is_under(path_norm, active_norm) {
        return true;
    }
    if let Some(rest) = path_norm.strip_prefix(active_norm) {
        if rest.contains("/src/")
            || rest.contains("/tests/")
            || rest.contains("/benches/")
            || rest.contains("/examples/")
            || rest.contains("/cargo.toml")
        {
            return false;
        }
        if let Some((seg, _)) = rest.split_once('/') {
            if seg.starts_with('-')
                || seg.starts_with('_')
                || (seg.starts_with('.') && seg != "." && seg != "..")
            {
                return false;
            }
        }
        return true;
    }
    false
}

impl Context {
    pub fn new(cfg: &Config, dir: &Path) -> Self {
        let active_dirs = path_variants(dir);
        let roots = path_variants(&cfg.root);
        let active_is_root = active_dirs.iter().any(|a| roots.iter().any(|r| a == r));
        let allowed_shared_dirs = path_variants(&cfg.root.join("shared"));
        let worktrees_dirs = path_variants(&cfg.worktrees_dir);
        let temp_dirs = path_variants(&std::env::temp_dir());
        let is_single_seg = |s: &str| {
            s.strip_prefix('/')
                .is_some_and(|rest| !rest.is_empty() && !rest.contains('/'))
        };
        let has_single_seg_target = roots.iter().any(|s| is_single_seg(s))
            || worktrees_dirs.iter().any(|s| is_single_seg(s))
            || temp_dirs.iter().any(|s| is_single_seg(s));
        Self {
            active_dirs,
            roots,
            build_dirs: path_variants(cfg.cargo_target()),
            worktrees_dirs,
            projects_dirs: path_variants(&cfg.projects_dir),
            state_dirs: path_variants(&cfg.state_dir),
            scratch_dirs: path_variants(&cfg.scratch_dir),
            allowed_shared_dirs,
            temp_dirs,
            active_is_root,
            has_single_seg_target,
        }
    }

    fn is_toolchain_or_allowed(&self, pn: &str) -> bool {
        pn.contains("/.rustup/")
            || pn.contains("/.cargo/registry/")
            || pn.contains("/.cargo/git/")
            || pn.contains("/rustc/")
            || is_under_any(pn, &self.build_dirs)
            || is_under_any(pn, &self.allowed_shared_dirs)
    }

    fn is_in_active(&self, raw_slash: &str, pn: &str) -> bool {
        // Non-null-terminated `.rdata` often packs `env!("CARGO_MANIFEST_DIR")` immediately against
        // a relative literal like `"src/a.txt../../../flag"` (no `/`, so lexical `..` normalization
        // would otherwise pop `<dir>src` into a parent `worktrees/` or root directory).
        if self.active_dirs.iter().any(|a| {
            raw_slash
                .strip_prefix(a.as_str())
                .is_some_and(|rest| !rest.is_empty() && !rest.starts_with('/'))
                && matches_active_dir(raw_slash, a)
        }) {
            return true;
        }
        let matched = self.active_dirs.iter().any(|a| matches_active_dir(pn, a));
        if !matched {
            return false;
        }
        // When the active checkout is the repository root itself, subdirectories for worktrees,
        // sibling projects, and scratch sandboxes are NOT part of the root crate's own sources.
        if self.active_is_root
            && (is_under_any(pn, &self.worktrees_dirs)
                || is_under_any(pn, &self.projects_dirs)
                || is_under_any(pn, &self.scratch_dirs))
        {
            return false;
        }
        true
    }

    /// Judge an absolute path string found inside an `.exe` / `.pdb` binary.
    pub fn classify_binary_path(&self, raw: &str) -> Option<&'static str> {
        let needs_norm = cfg!(windows)
            || raw.as_bytes().contains(&b'\\')
            || raw.contains("/.")
            || raw.contains("//")
            || raw.starts_with(' ')
            || raw.ends_with([' ', '/']);
        let (raw_slash, pn): (Cow<'_, str>, Cow<'_, str>) = if needs_norm {
            (
                Cow::Owned(normalize_slashes_only(raw)),
                Cow::Owned(normalize_str(raw)),
            )
        } else {
            (Cow::Borrowed(raw), Cow::Borrowed(raw))
        };
        let raw_slash = raw_slash.as_ref();
        let pn = pn.as_ref();
        if self.is_toolchain_or_allowed(pn) || self.is_in_active(raw_slash, pn) {
            return None;
        }
        if is_under_any(pn, &self.worktrees_dirs) {
            return Some("foreign worktree path");
        }
        if is_under_any(raw_slash, &self.worktrees_dirs)
            && !raw_slash.starts_with(self.build_dirs.first().map(String::as_str).unwrap_or("\0"))
        {
            return Some("foreign worktree path");
        }
        if is_under_any(pn, &self.state_dirs) || is_under_any(pn, &self.scratch_dirs) {
            return None;
        }
        if is_under_any(pn, &self.roots) {
            return Some("foreign checkout path inside root");
        }
        if pn.contains("/worktrees/") {
            return Some("foreign worktree path");
        }
        if !self
            .active_dirs
            .iter()
            .any(|a| is_under_any(a, &self.temp_dirs))
            && is_under_any(pn, &self.temp_dirs)
        {
            return Some("foreign temporary checkout path");
        }
        None
    }

    /// Judge an absolute path string found inside a `.d` dep-info file.
    pub fn classify_dep_path(&self, raw: &str) -> Option<&'static str> {
        let raw_slash = normalize_slashes_only(raw);
        let pn = normalize_str(raw);
        if self.is_toolchain_or_allowed(&pn) || self.is_in_active(&raw_slash, &pn) {
            return None;
        }
        if is_under_any(&pn, &self.worktrees_dirs) || pn.contains("/worktrees/") {
            return Some("dep-info references foreign worktree");
        }
        if is_under_any(&pn, &self.roots) {
            return Some("dep-info references foreign checkout");
        }
        if is_under_any(&pn, &self.temp_dirs) || pn.ends_with(".rs") || pn.ends_with("cargo.toml") {
            return Some("dep-info references external source path");
        }
        None
    }
}

fn is_path_char(b: u8) -> bool {
    b.is_ascii_alphanumeric()
        || matches!(
            b,
            b'_' | b'.' | b'-' | b'/' | b'\\' | b' ' | b'(' | b')' | b':' | b'+' | b'@'
        )
}

fn is_win_drive_at(bytes: &[u8], i: usize) -> bool {
    i + 2 < bytes.len()
        && bytes[i].is_ascii_alphabetic()
        && bytes[i + 1] == b':'
        && (bytes[i + 2] == b'\\' || bytes[i + 2] == b'/')
}

/// Fast pure-`std` scan of binary bytes for embedded Windows (or Unix) absolute path strings.
/// Stops a candidate immediately before any subsequent `<drive>:\` so packed `.rdata` strings
/// never merge two back-to-back paths into one token. Invokes `on_path`; returns early if `on_path` returns `Some`.
fn find_in_binary_bytes<T>(
    bytes: &[u8],
    mut on_path: impl FnMut(&str, bool) -> Option<T>,
) -> Option<T> {
    let n = bytes.len();
    let mut i = 0;
    while i + 2 < n {
        if bytes[i] == b':'
            && (bytes[i + 1] == b'\\' || bytes[i + 1] == b'/')
            && i >= 1
            && bytes[i - 1].is_ascii_alphabetic()
        {
            let mut start = i - 1;
            // Avoid matching a URL scheme like `http://` or `a://` (double slash) or middle of an identifier.
            if start > 0 && (bytes[start - 1].is_ascii_alphanumeric() || bytes[start - 1] == b'_') {
                i += 1;
                continue;
            }
            if i + 2 < n && bytes[i + 1] == b'/' && bytes[i + 2] == b'/' {
                i += 1;
                continue;
            }
            if start >= 4 && &bytes[start - 4..start] == br"\\?\" {
                start -= 4;
            }
            let mut end = i + 2;
            while end < n && is_path_char(bytes[end]) {
                // Split packed `.rdata` paths at any subsequent `<drive>:\` or `\\?\`
                if is_win_drive_at(bytes, end) || (end + 4 <= n && &bytes[end..end + 4] == br"\\?\")
                {
                    break;
                }
                end += 1;
            }
            if end > i + 2 {
                if let Ok(s) = std::str::from_utf8(&bytes[start..end]) {
                    if let Some(hit) = on_path(s, true) {
                        return Some(hit);
                    }
                }
            }
            i = end;
            continue;
        }
        #[cfg(unix)]
        if bytes[i] == b'/' && (i == 0 || !is_path_char(bytes[i - 1])) {
            let mut end = i + 1;
            let mut has_sep = false;
            while end < n && is_path_char(bytes[end]) {
                let c = bytes[end];
                if c == b'/' || c == b'\\' {
                    has_sep = true;
                }
                end += 1;
            }
            if end > i + 2 {
                // `is_path_char` only accepts ASCII bytes, so `bytes[i..end]` is always valid UTF-8.
                if let Ok(s) = std::str::from_utf8(&bytes[i..end]) {
                    if let Some(hit) = on_path(s, has_sep) {
                        return Some(hit);
                    }
                }
            }
            i = end;
            continue;
        }
        i += 1;
    }
    None
}

fn scan_binary_for_contamination(
    ctx: &Context,
    path: &Path,
    bytes: &[u8],
) -> Option<Contamination> {
    find_in_binary_bytes(bytes, |s, has_sep| {
        #[cfg(unix)]
        if !has_sep && !ctx.has_single_seg_target && s.starts_with('/') {
            return None;
        }
        let _ = has_sep;
        ctx.classify_binary_path(s).map(|kind| Contamination {
            artifact: path.to_path_buf(),
            foreign_path: s.to_string(),
            kind,
        })
    })
}

fn scan_binary_file(ctx: &Context, path: &Path) -> Option<Contamination> {
    let Ok(mut f) = std::fs::File::open(path) else {
        return None;
    };
    let Ok(meta) = f.metadata() else { return None };
    let len = meta.len();
    if len == 0 {
        return None;
    }
    // Stream binaries in 2 MiB windows with 4 KiB overlap so large binaries never spike RAM
    // while no embedded path straddling a window boundary is split.
    const CHUNK: usize = 2 * 1024 * 1024;
    const OVERLAP: usize = 4096;
    if len <= CHUNK as u64 {
        let mut buf = Vec::with_capacity(len as usize);
        if f.read_to_end(&mut buf).is_ok() {
            return scan_binary_for_contamination(ctx, path, &buf);
        }
        return None;
    }
    let mut buf = vec![0u8; CHUNK + OVERLAP];
    let mut carry = 0usize;
    while let Ok(n) = f.read(&mut buf[carry..carry + CHUNK]) {
        if n == 0 {
            break;
        }
        let total = carry + n;
        if let Some(hit) = scan_binary_for_contamination(ctx, path, &buf[..total]) {
            return Some(hit);
        }
        if total <= OVERLAP {
            break;
        }
        buf.copy_within(total - OVERLAP..total, 0);
        carry = OVERLAP;
    }
    None
}

fn is_abs_dep_token(tok: &str) -> bool {
    let b = tok.as_bytes();
    (b.len() >= 3 && b[0].is_ascii_alphabetic() && b[1] == b':' && (b[2] == b'\\' || b[2] == b'/'))
        || tok.starts_with(r"\\?\")
        || (cfg!(unix) && tok.starts_with('/'))
}

/// Inspect a Cargo/rustc `.d` dep-info file for dependency paths outside the active checkout.
fn scan_dep_file(ctx: &Context, path: &Path) -> Option<Contamination> {
    let Ok(text) = std::fs::read_to_string(path) else {
        return None;
    };
    let joined = text.replace("\\\r\n", " ").replace("\\\n", " ");
    for line in joined.lines() {
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        // `target: dep1 dep2 ...`: find `: ` (or `:` at end) while respecting Windows `C:\`
        let mut deps_part = None;
        let bytes = line.as_bytes();
        for idx in 0..bytes.len() {
            if bytes[idx] == b':' {
                let after = bytes.get(idx + 1).copied();
                if after.is_none() || after == Some(b' ') || after == Some(b'\t') {
                    deps_part = Some(&line[idx + 1..]);
                    break;
                }
            }
        }
        let Some(deps) = deps_part else { continue };
        // Parse whitespace-separated paths, honoring `\ ` escaped spaces.
        let mut tokens = Vec::new();
        let mut cur = String::new();
        let mut chars = deps.chars().peekable();
        while let Some(c) = chars.next() {
            if c == '\\' && chars.peek() == Some(&' ') {
                cur.push(' ');
                chars.next();
            } else if c.is_whitespace() {
                if !cur.is_empty() {
                    tokens.push(std::mem::take(&mut cur));
                }
            } else {
                cur.push(c);
            }
        }
        if !cur.is_empty() {
            tokens.push(cur);
        }
        for tok in tokens {
            if !is_abs_dep_token(&tok) {
                continue;
            }
            if let Some(kind) = ctx.classify_dep_path(&tok) {
                return Some(Contamination {
                    artifact: path.to_path_buf(),
                    foreign_path: tok,
                    kind,
                });
            }
        }
    }
    None
}

fn is_compiled_exe_in_out(path: &Path) -> bool {
    if !path.is_file() {
        return false;
    }
    let ext = path.extension().and_then(|e| e.to_str()).unwrap_or("");
    if !std::env::consts::EXE_SUFFIX.is_empty() {
        return path.file_name().and_then(|n| n.to_str()).is_some_and(|n| {
            n.to_ascii_lowercase()
                .ends_with(&std::env::consts::EXE_SUFFIX.to_ascii_lowercase())
        });
    }
    ext.is_empty()
}

/// Pre-indexed legacy `<profile>/deps/` entries grouped by crate ident prefix (`<ident>-*`),
/// built once per `prepare_packages` pass instead of re-reading `deps/` for every workspace package.
pub struct TargetScanCache {
    ctx: Context,
    target_exists: bool,
    /// One map per profile in `CLEAN_PROFILES` order: `ident -> sorted paths in <profile>/deps/`.
    deps_by_profile: Vec<HashMap<String, Vec<PathBuf>>>,
}

impl TargetScanCache {
    pub fn new(cfg: &Config, dir: &Path) -> Self {
        let target_exists = cfg.cargo_target().is_dir();
        let ctx = Context::new(cfg, dir);
        let mut deps_by_profile = Vec::with_capacity(CLEAN_PROFILES.len());
        if target_exists {
            for profile in CLEAN_PROFILES {
                let mut by_ident: HashMap<String, Vec<PathBuf>> = HashMap::new();
                let deps_dir = cfg.cargo_target().join(profile.dir()).join("deps");
                if let Ok(rd) = std::fs::read_dir(&deps_dir) {
                    for entry in rd.flatten() {
                        let name = entry.file_name();
                        let Some(name_str) = name.to_str() else {
                            continue;
                        };
                        let Some((ident, _)) = name_str.split_once('-') else {
                            continue;
                        };
                        let path = entry.path();
                        if path.extension().and_then(|e| e.to_str()) == Some("d")
                            || is_compiled_exe_in_out(&path)
                        {
                            by_ident.entry(ident.to_string()).or_default().push(path);
                        }
                    }
                    for paths in by_ident.values_mut() {
                        paths.sort();
                    }
                }
                deps_by_profile.push(by_ident);
            }
        }
        Self {
            ctx,
            target_exists,
            deps_by_profile,
        }
    }

    pub fn inspect_package(
        &self,
        cfg: &Config,
        pkg: &str,
        bins: &[String],
    ) -> Option<Contamination> {
        if !self.target_exists {
            return None;
        }
        let ident = pkg.replace('-', "_");
        for (p_idx, profile) in CLEAN_PROFILES.iter().enumerate() {
            let pdir = cfg.cargo_target().join(profile.dir());
            if !pdir.is_dir() {
                continue;
            }
            // 1. Top-level bin targets and their `.d` files
            for bin in bins {
                let dep = pdir.join(format!("{bin}.d"));
                if let Some(hit) = scan_dep_file(&self.ctx, &dep) {
                    return Some(hit);
                }
                let exe = built_exe(cfg, *profile, bin);
                if exe.is_file() {
                    if let Some(hit) = scan_binary_file(&self.ctx, &exe) {
                        return Some(hit);
                    }
                }
            }
            // 2. Cargo 1.100 4-level unit output layout: `<profile>/build/<pkg>/<hash>/out/*.{d,exe}`
            let pkg_build = pdir.join("build").join(pkg);
            if let Ok(rd) = std::fs::read_dir(&pkg_build) {
                let mut unit_dirs: Vec<PathBuf> = rd
                    .flatten()
                    .map(|e| e.path())
                    .filter(|p| p.is_dir())
                    .collect();
                unit_dirs.sort();
                for unit in unit_dirs {
                    let out_dir = unit.join("out");
                    let Ok(out_rd) = std::fs::read_dir(&out_dir) else {
                        continue;
                    };
                    let mut files: Vec<PathBuf> = out_rd.flatten().map(|e| e.path()).collect();
                    files.sort();
                    for f in &files {
                        if f.extension().and_then(|e| e.to_str()) == Some("d") {
                            if let Some(hit) = scan_dep_file(&self.ctx, f) {
                                return Some(hit);
                            }
                        }
                    }
                    for f in &files {
                        if is_compiled_exe_in_out(f) {
                            if let Some(hit) = scan_binary_file(&self.ctx, f) {
                                return Some(hit);
                            }
                        }
                    }
                }
            }
            // 3. Legacy `deps/` layout fallback (pre-indexed once per profile)
            if let Some(files) = self
                .deps_by_profile
                .get(p_idx)
                .and_then(|m| m.get(&ident))
            {
                for f in files {
                    if f.extension().and_then(|e| e.to_str()) == Some("d") {
                        if let Some(hit) = scan_dep_file(&self.ctx, f) {
                            return Some(hit);
                        }
                    } else if is_compiled_exe_in_out(f) {
                        if let Some(hit) = scan_binary_file(&self.ctx, f) {
                            return Some(hit);
                        }
                    }
                }
            }
        }
        None
    }
}

/// Inspect existing build artifacts for one package `pkg` (and its `bins`) in the active Cargo target
/// across `CLEAN_PROFILES` (`debug`, `release`). Returns the first contamination found, if any.
pub fn inspect_package_artifacts(
    cfg: &Config,
    dir: &Path,
    pkg: &str,
    bins: &[String],
) -> Option<Contamination> {
    if !cfg.cargo_target().is_dir() {
        return None;
    }
    let ctx = Context::new(cfg, dir);
    let ident = pkg.replace('-', "_");
    for profile in CLEAN_PROFILES {
        let pdir = cfg.cargo_target().join(profile.dir());
        if !pdir.is_dir() {
            continue;
        }
        // 1. Top-level bin targets and their `.d` files
        for bin in bins {
            let dep = pdir.join(format!("{bin}.d"));
            if let Some(hit) = scan_dep_file(&ctx, &dep) {
                return Some(hit);
            }
            let exe = built_exe(cfg, profile, bin);
            if exe.is_file() {
                if let Some(hit) = scan_binary_file(&ctx, &exe) {
                    return Some(hit);
                }
            }
        }
        // 2. Cargo 1.100 4-level unit output layout: `<profile>/build/<pkg>/<hash>/out/*.{d,exe}`
        let pkg_build = pdir.join("build").join(pkg);
        if let Ok(rd) = std::fs::read_dir(&pkg_build) {
            let mut unit_dirs: Vec<PathBuf> = rd
                .flatten()
                .map(|e| e.path())
                .filter(|p| p.is_dir())
                .collect();
            unit_dirs.sort();
            for unit in unit_dirs {
                let out_dir = unit.join("out");
                let Ok(out_rd) = std::fs::read_dir(&out_dir) else {
                    continue;
                };
                let mut files: Vec<PathBuf> = out_rd.flatten().map(|e| e.path()).collect();
                files.sort();
                for f in &files {
                    if f.extension().and_then(|e| e.to_str()) == Some("d") {
                        if let Some(hit) = scan_dep_file(&ctx, f) {
                            return Some(hit);
                        }
                    }
                }
                for f in &files {
                    if is_compiled_exe_in_out(f) {
                        if let Some(hit) = scan_binary_file(&ctx, f) {
                            return Some(hit);
                        }
                    }
                }
            }
        }
        // 3. Legacy `deps/` layout fallback
        let deps_dir = pdir.join("deps");
        if let Ok(rd) = std::fs::read_dir(&deps_dir) {
            let prefix = format!("{ident}-");
            let mut files: Vec<PathBuf> = rd
                .flatten()
                .map(|e| e.path())
                .filter(|p| {
                    p.file_name()
                        .and_then(|n| n.to_str())
                        .is_some_and(|n| n.starts_with(&prefix))
                })
                .collect();
            files.sort();
            for f in files {
                if f.extension().and_then(|e| e.to_str()) == Some("d") {
                    if let Some(hit) = scan_dep_file(&ctx, &f) {
                        return Some(hit);
                    }
                } else if is_compiled_exe_in_out(&f) {
                    if let Some(hit) = scan_binary_file(&ctx, &f) {
                        return Some(hit);
                    }
                }
            }
        }
    }
    None
}

/// Inspect a specific executable artifact and its companion `.d` dep-info file.
/// (Raw `.pdb` MSF files split strings across 4 KiB pages, so provenance checks inspect `.exe` and `.d`.)
pub fn inspect_executable(ctx: &Context, exe: &Path) -> Option<Contamination> {
    let dep = exe.with_extension("d");
    if dep.is_file() {
        if let Some(hit) = scan_dep_file(ctx, &dep) {
            return Some(hit);
        }
    }
    if exe.is_file() {
        if let Some(hit) = scan_binary_file(ctx, exe) {
            return Some(hit);
        }
    }
    None
}

/// Verify whether any artifact of `pkg` (`bins` or unit `out/` files) explicitly references `needle_dir`
/// (used when deleting or pruning a specific worktree path).
pub fn package_references_dir(cfg: &Config, pkg: &str, bins: &[String], needle_dir: &Path) -> bool {
    if !cfg.cargo_target().is_dir() {
        return false;
    }
    let needles = path_variants(needle_dir);
    let matches_needle = |raw: &str| -> bool {
        let pn = normalize_str(raw);
        needles
            .iter()
            .any(|n| is_under(&pn, n) || pn.strip_prefix(n).is_some_and(|r| !r.contains('/')))
    };
    let scan_bin_for_needle = |file: &Path| -> bool {
        let Ok(bytes) = std::fs::read(file) else {
            return false;
        };
        find_in_binary_bytes(&bytes, |s, _| matches_needle(s).then_some(())).is_some()
    };
    let scan_dep_for_needle = |file: &Path| -> bool {
        let Ok(text) = std::fs::read_to_string(file) else {
            return false;
        };
        let norm = normalize_str(&text);
        needles.iter().any(|n| norm.contains(n.as_str()))
    };

    for profile in CLEAN_PROFILES {
        let pdir = cfg.cargo_target().join(profile.dir());
        if !pdir.is_dir() {
            continue;
        }
        for bin in bins {
            if scan_dep_for_needle(&pdir.join(format!("{bin}.d"))) {
                return true;
            }
            let exe = built_exe(cfg, profile, bin);
            if exe.is_file() && scan_bin_for_needle(&exe) {
                return true;
            }
            let pdb = exe.with_extension("pdb");
            if pdb.is_file()
                && std::fs::metadata(&pdb).is_ok_and(|m| m.len() <= MAX_PDB_SCAN_BYTES)
                && scan_bin_for_needle(&pdb)
            {
                return true;
            }
        }
        let pkg_build = pdir.join("build").join(pkg);
        if let Ok(rd) = std::fs::read_dir(&pkg_build) {
            for unit in rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()) {
                let Ok(out_rd) = std::fs::read_dir(unit.join("out")) else {
                    continue;
                };
                for f in out_rd.flatten().map(|e| e.path()) {
                    if f.extension().and_then(|e| e.to_str()) == Some("d")
                        && scan_dep_for_needle(&f)
                    {
                        return true;
                    }
                    if is_compiled_exe_in_out(&f) && scan_bin_for_needle(&f) {
                        return true;
                    }
                    if f.extension().and_then(|e| e.to_str()) == Some("pdb")
                        && std::fs::metadata(&f).is_ok_and(|m| m.len() <= MAX_PDB_SCAN_BYTES)
                        && scan_bin_for_needle(&f)
                    {
                        return true;
                    }
                }
            }
        }
    }
    false
}

/// Deduplicate and return package names affected by any `Contamination` findings, mapped via `manifest` paths.
pub fn collect_contaminated_packages(
    findings: &[(PathBuf, Contamination)],
    manifest_to_pkg: &[(PathBuf, String)],
) -> Vec<(String, Contamination)> {
    let mut seen = HashSet::new();
    let mut out = Vec::new();
    for (manifest, c) in findings {
        let m_norm = normalize_str(&manifest.to_string_lossy());
        let pkg = manifest_to_pkg
            .iter()
            .find(|(m, _)| normalize_str(&m.to_string_lossy()) == m_norm)
            .map(|(_, p)| p.clone());
        if let Some(pkg) = pkg {
            if seen.insert(pkg.clone()) {
                out.push((pkg, c.clone()));
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cfg_at(root: &Path) -> Config {
        let text = include_str!("../../../../broadsword.toml");
        Config::from_text(text, root).unwrap()
    }

    fn win_test_path(parts: &[&str]) -> String {
        let drive = std::hint::black_box('C');
        let sep = std::hint::black_box('\\');
        let mut out = format!("{drive}:{sep}");
        for (i, part) in parts.iter().enumerate() {
            if i > 0 {
                out.push(sep);
            }
            out.push_str(part);
        }
        out
    }

    #[test]
    fn binary_scanner_splits_packed_rdata_paths_and_ignores_urls_and_toolchain() {
        let root_str = win_test_path(&["sandbox", "root"]);
        let root = Path::new(&root_str);
        let proj = root.join("projects").join("proj");
        let cfg = cfg_at(root);
        let ctx = Context::new(&cfg, &proj);

        // Packed `.rdata` strings: active manifest dir immediately followed by test/string text, then another path
        let packed = format!(
            "{}{}{}{}{}",
            win_test_path(&["sandbox", "root", "projects", "projunit_tsrc", "lib.rs"]),
            win_test_path(&["sandbox", "root", "build", "debug", "proj.exe"]),
            "http://example.com/worktrees/x",
            win_test_path(&[
                "Users",
                "dev",
                ".rustup",
                "toolchains",
                "stable",
                "lib",
                "rustlib",
                "src",
                "rust",
                "library",
                "core",
                "src",
                "lib.rs"
            ]),
            win_test_path(&[
                "Users",
                "dev",
                ".cargo",
                "registry",
                "src",
                "index.crates.io-123",
                "foo",
                "src",
                "lib.rs"
            ]),
        );
        assert!(
            scan_binary_for_contamination(&ctx, Path::new("ok.exe"), packed.as_bytes()).is_none()
        );

        // Contaminated by a deleted worktree path packed against assertion text
        let bad_wt = format!(
            "{}{}",
            win_test_path(&[
                "sandbox",
                "root",
                "worktrees",
                "proj",
                "wt-1primaryassertion failed"
            ]),
            win_test_path(&["sandbox", "root", "projects", "proj"]),
        );
        let hit =
            scan_binary_for_contamination(&ctx, Path::new("bad.exe"), bad_wt.as_bytes()).unwrap();
        assert_eq!(hit.kind, "foreign worktree path");
        assert!(hit.foreign_path.contains("wt-1"), "{hit:?}");

        // Sibling project `-wt` checkout packed with `/src/` must still be caught
        let bad_sib = win_test_path(&["sandbox", "root", "projects", "proj-wt", "src", "lib.rs"]);
        let hit =
            scan_binary_for_contamination(&ctx, Path::new("sib.exe"), bad_sib.as_bytes()).unwrap();
        assert_eq!(hit.kind, "foreign checkout path inside root");

        // Packed `.rdata` `env!("CARGO_MANIFEST_DIR")` + `"../../../flag"` in active worktree is allowed,
        // while the exact same pattern from another worktree is still flagged.
        let wt_active_str = win_test_path(&["sandbox", "root", "worktrees", "proj", "wt-active"]);
        let wt_active = Path::new(&wt_active_str);
        let wt_ctx = Context::new(&cfg, wt_active);
        let packed_rel_ok = format!(
            "{}../../../train-hang.flagunsafe precondition",
            win_test_path(&["sandbox", "root", "worktrees", "proj", "wt-active"]),
        );
        assert!(scan_binary_for_contamination(
            &wt_ctx,
            Path::new("wt_ok.exe"),
            packed_rel_ok.as_bytes()
        )
        .is_none());
        let packed_multi_ok = format!(
            "{}/a.txt../../../alone-hang.flagfails combined",
            win_test_path(&["sandbox", "root", "worktrees", "proj", "wt-activesrc"]),
        );
        assert!(scan_binary_for_contamination(
            &wt_ctx,
            Path::new("wt_multi_ok.exe"),
            packed_multi_ok.as_bytes()
        )
        .is_none());

        let packed_rel_bad = format!(
            "{}../../../train-hang.flag",
            win_test_path(&["sandbox", "root", "worktrees", "proj", "wt-other"]),
        );
        let hit = scan_binary_for_contamination(
            &wt_ctx,
            Path::new("wt_bad.exe"),
            packed_rel_bad.as_bytes(),
        )
        .unwrap();
        assert_eq!(hit.kind, "foreign worktree path");
    }

    #[test]
    fn root_checkout_allows_own_sources_and_rejects_worktrees_dir() {
        let root_str = win_test_path(&[
            "Users",
            "dev",
            ".gemini",
            "antigravity",
            "worktrees",
            "uuid-1",
            "swarm-a",
        ]);
        let root = Path::new(&root_str);
        let cfg = cfg_at(root);
        let ctx = Context::new(&cfg, root);

        // Active root itself sits under `.gemini/.../worktrees/...`, so its own crates are allowed
        let own = win_test_path(&[
            "Users",
            "dev",
            ".gemini",
            "antigravity",
            "worktrees",
            "uuid-1",
            "swarm-a",
            "crates",
            "broadsword",
            "src",
            "lib.rs",
        ]);
        assert!(
            scan_binary_for_contamination(&ctx, Path::new("own.exe"), own.as_bytes()).is_none()
        );

        // Foreign worktree inside root/worktrees OR another swarm worktree is rejected
        let inner_wt = win_test_path(&[
            "Users",
            "dev",
            ".gemini",
            "antigravity",
            "worktrees",
            "uuid-1",
            "swarm-a",
            "worktrees",
            "broadsword",
            "t-1",
            "src",
            "main.rs",
        ]);
        assert!(
            scan_binary_for_contamination(&ctx, Path::new("inner.exe"), inner_wt.as_bytes())
                .is_some()
        );

        let other_swarm = win_test_path(&[
            "Users",
            "dev",
            ".gemini",
            "antigravity",
            "worktrees",
            "uuid-1",
            "swarm-other",
            "crates",
            "broadsword",
            "src",
            "lib.rs",
        ]);
        assert!(scan_binary_for_contamination(
            &ctx,
            Path::new("other.exe"),
            other_swarm.as_bytes()
        )
        .is_some());
    }

    #[test]
    fn dep_info_scanner_flags_foreign_sources_and_allows_active() {
        let d = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../scratch")
            .join(format!("prov-dep-unit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("projects/proj/src")).unwrap();
        std::fs::create_dir_all(d.join("build/debug")).unwrap();
        let cfg = cfg_at(&d);
        let proj = d.join("projects/proj");
        let ctx = Context::new(&cfg, &proj);

        let dep_ok = d.join("build/debug/ok.d");
        std::fs::write(
            &dep_ok,
            format!(
                "{}: {}\n",
                d.join("build/debug/proj.exe").display(),
                proj.join("src/main.rs").display()
            ),
        )
        .unwrap();
        assert!(scan_dep_file(&ctx, &dep_ok).is_none());

        let dep_bad = d.join("build/debug/bad.d");
        std::fs::write(
            &dep_bad,
            format!(
                "{}: {}\n",
                d.join("build/debug/proj.exe").display(),
                d.join("worktrees/proj/wt-1/src/main.rs").display()
            ),
        )
        .unwrap();
        let hit = scan_dep_file(&ctx, &dep_bad).unwrap();
        assert_eq!(hit.kind, "dep-info references foreign worktree");

        let _ = std::fs::remove_dir_all(&d);
    }
}
