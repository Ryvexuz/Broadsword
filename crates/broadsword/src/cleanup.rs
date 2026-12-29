//! One cleanup pass: cargo-sweep (if installed), old scratch files, log caps, re-check.

use crate::config::{Config, MB};
use crate::{git, pause, record};
use std::collections::HashSet;
use std::fs;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::time::{Duration, SystemTime};

#[derive(Debug, Default)]
pub struct Report {
    pub sweep_note: String,
    /// List only. These are outside cargo-sweep's remit, even when idle.
    pub private_targets: Vec<PathBuf>,
    /// True only if `cargo sweep` really ran on the build folder; false when it was skipped, missing or failed (the note says which).
    pub swept: bool,
    pub deleted: Vec<(PathBuf, u64)>,
    pub truncated: Vec<(PathBuf, u64)>,
    pub pruned_checkpoint_families: usize,
    pub pruned_checkpoint_refs: usize,
    pub checkpoint_notes: Vec<String>,
    pub free_before: u64,
    pub free_after: u64,
    pub paused_now: bool,
}

impl Report {
    pub fn freed_files(&self) -> u64 {
        self.deleted.iter().map(|d| d.1).sum::<u64>()
            + self.truncated.iter().map(|d| d.1).sum::<u64>()
    }
}

/// All regular files under `dir` (symlinks are never followed or returned).
pub fn walk_files(dir: &Path, out: &mut Vec<(PathBuf, fs::Metadata)>) {
    walk_files_filtered(dir, out, false);
}

fn walk_files_filtered(dir: &Path, out: &mut Vec<(PathBuf, fs::Metadata)>, skip_protected: bool) {
    let Ok(rd) = fs::read_dir(dir) else { return };
    for entry in rd.flatten() {
        if skip_protected && is_protected_scratch_component(&entry.file_name().to_string_lossy()) {
            continue;
        }
        #[cfg(not(windows))]
        {
            let Ok(ft) = entry.file_type() else {
                continue;
            };
            if ft.is_symlink() {
                continue;
            }
            if ft.is_dir() {
                walk_files_filtered(&entry.path(), out, skip_protected);
                continue;
            }
            if ft.is_file() {
                if let Ok(md) = entry.metadata() {
                    out.push((entry.path(), md));
                }
            }
        }
        #[cfg(windows)]
        {
            let path = entry.path();
            let Ok(md) = fs::symlink_metadata(&path) else {
                continue;
            };
            if reject_link(&md).is_err() {
                continue;
            }
            if md.is_dir() {
                walk_files_filtered(&path, out, skip_protected);
            } else if md.is_file() {
                out.push((path, md));
            }
        }
    }
}

const PROTECTED_SCRATCH_NAMES: &[&str] = &[
    ".gitkeep",
    "usd-oracle-venv",
    "usd_oracle_eval.py",
    "mitsuba-venv",
    "tools",
    "broadsword_workloads_for_ll",
    "broadsword_workloads_for_ll.md",
    "references",
    "evidence",
    "3d image test",
];

fn is_protected_scratch_component(name: &str) -> bool {
    if PROTECTED_SCRATCH_NAMES
        .iter()
        .any(|p| name.eq_ignore_ascii_case(p))
    {
        return true;
    }
    let lower = name.to_ascii_lowercase();
    lower.starts_with("stage4_") && lower.ends_with(".md")
}

/// True when `path` sits inside a protected scratch directory/file or matches `stage4_*.md`.
pub fn is_protected_scratch_path(scratch: &Path, path: &Path) -> bool {
    let Ok(rel) = path.strip_prefix(scratch) else {
        return false;
    };
    rel.components()
        .any(|c| is_protected_scratch_component(&c.as_os_str().to_string_lossy()))
}

/// Files in `scratch` older than `max_age`; `.gitkeep` and protected reference/evidence/tooling/stage4 entries are never selected.
pub fn select_expired(scratch: &Path, now: SystemTime, max_age: Duration) -> Vec<(PathBuf, u64)> {
    let mut files = Vec::new();
    walk_files_filtered(scratch, &mut files, true);
    files
        .into_iter()
        .filter(|(_, md)| match md.modified() {
            Ok(m) => now.duration_since(m).is_ok_and(|age| age > max_age),
            Err(_) => false,
        })
        .map(|(p, md)| (p, md.len()))
        .collect()
}

/// Cut `path` down to its last `max_bytes`. Returns bytes removed.
pub fn cap_log(path: &Path, max_bytes: u64) -> std::io::Result<u64> {
    let len = fs::metadata(path)?.len();
    if len <= max_bytes {
        return Ok(0);
    }
    let mut f = fs::File::open(path)?;
    f.seek(SeekFrom::Start(len - max_bytes))?;
    let mut tail = Vec::with_capacity(max_bytes as usize);
    f.read_to_end(&mut tail)?;
    drop(f);
    fs::File::create(path)?.write_all(&tail)?;
    Ok(len - max_bytes)
}

/// What `cleanup` says when cargo-sweep is missing: loud, because the build folder was NOT swept.
pub const SWEEP_MISSING_NOTE: &str = "WARNING: cargo-sweep is NOT installed, so the build folder was NOT swept (install it with `cargo install cargo-sweep`; Broadsword never installs it itself). Scratch files and logs were still cleaned";

fn check_sweep_path(root: &Path, path: &Path) -> std::io::Result<()> {
    let relative = path.strip_prefix(root).map_err(std::io::Error::other)?;
    if relative.as_os_str().is_empty()
        || !relative
            .components()
            .all(|part| matches!(part, std::path::Component::Normal(_)))
    {
        return Err(std::io::Error::other("invalid cleanup path"));
    }
    let mut current = root.to_path_buf();
    for part in relative {
        current.push(part);
        match fs::symlink_metadata(&current) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => break,
            Err(e) => return Err(e),
            Ok(md) => reject_link(&md)?,
        }
    }
    Ok(())
}

fn reject_link(md: &fs::Metadata) -> std::io::Result<()> {
    #[cfg(windows)]
    let linked = std::os::windows::fs::MetadataExt::file_attributes(md) & 0x400 != 0;
    #[cfg(not(windows))]
    let linked = md.is_symlink();
    if linked {
        return Err(std::io::Error::other("linked cleanup path"));
    }
    Ok(())
}

fn real_dir(path: &Path) -> bool {
    fs::symlink_metadata(path).is_ok_and(|m| m.is_dir() && reject_link(&m).is_ok())
}

fn subdirs(dir: &Path) -> impl Iterator<Item = PathBuf> {
    fs::read_dir(dir)
        .into_iter()
        .flatten()
        .flatten()
        .map(|entry| entry.path())
        .filter(|path| real_dir(path))
}

/// Include Cargo's previous worktree-local build/ folders alongside the
/// automatic and hand-selected caches. Never feed these paths to a clean.
fn private_targets(cfg: &Config) -> Vec<PathBuf> {
    let mut targets = Vec::new();
    if let Some(cache) = crate::cargo_target::cache_root() {
        targets.extend(subdirs(&cache).filter(|path| {
            path.file_name()
                .is_some_and(|name| name.to_string_lossy().starts_with("bs-target-"))
        }));
    }
    if real_dir(&cfg.worktrees_dir) {
        for project in subdirs(&cfg.worktrees_dir) {
            for tree in subdirs(&project) {
                let build = tree.join("build");
                if tree.join(".git").is_file() && real_dir(&build) {
                    targets.push(build);
                }
            }
        }
    }
    targets.sort();
    targets
}

/// Logical file bytes, including each hard link. Never follow symlinks or
/// junctions. Report an unavailable size if the tree changes or is unreadable.
fn target_bytes(root: &Path) -> std::io::Result<u64> {
    let mut pending = vec![root.to_path_buf()];
    let mut bytes = 0u64;
    while let Some(dir) = pending.pop() {
        reject_link(&fs::symlink_metadata(&dir)?)?;
        for entry in fs::read_dir(dir)? {
            let entry = entry?;
            #[cfg(not(windows))]
            {
                let ft = entry.file_type()?;
                if ft.is_symlink() {
                    continue;
                }
                if ft.is_dir() {
                    pending.push(entry.path());
                } else if ft.is_file() {
                    bytes = bytes.saturating_add(entry.metadata()?.len());
                }
            }
            #[cfg(windows)]
            {
                let md = entry.metadata()?;
                if reject_link(&md).is_err() {
                    continue;
                }
                if md.is_dir() {
                    pending.push(entry.path());
                } else if md.is_file() {
                    bytes = bytes.saturating_add(md.len());
                }
            }
        }
    }
    Ok(bytes)
}

// Direct Cargo invocations lock the profile directory, including custom profiles
// and <target>/<profile>. Keep the locks through the sweep and unlock on every return.
fn lock_cargo_outputs(
    dir: &Path,
    depth: u8,
    held: &mut Vec<crate::lock::Lock>,
) -> std::io::Result<()> {
    let entries = match fs::read_dir(dir) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(()),
        other => other?,
    };
    for entry in entries {
        let entry = entry?;
        let kind = entry.metadata()?;
        reject_link(&kind)?;
        if matches!(
            entry.file_name().to_str(),
            Some(".cargo-lock" | ".cargo-build-lock" | ".cargo-artifact-lock")
        ) {
            if !kind.is_file() {
                return Err(std::io::Error::other("invalid Cargo lock file"));
            }
            let file = fs::File::options()
                .read(true)
                .write(true)
                .open(entry.path())?;
            held.push(crate::lock::Lock::try_lock(file)?);
        } else if depth > 0 && kind.is_dir() {
            lock_cargo_outputs(&entry.path(), depth - 1, held)?;
        }
    }
    Ok(())
}

/// Sweep the shared build folder. Returns the note and whether the sweep really ran.
fn sweep(cfg: &Config) -> (String, bool) {
    for path in [
        &cfg.build_dir,
        &cfg.state_dir,
        &cfg.state_dir.join("build.lock"),
        &cfg.state_dir.join("build.lock.queue"),
        &cfg.state_dir.join("build.lock.waiters"),
    ] {
        if let Err(e) = check_sweep_path(&cfg.root, path) {
            return (
                format!("cargo-sweep skipped ({}: {e})", path.display()),
                false,
            );
        }
    }
    // The caller may itself hold the build lock during disk recovery. Never wait.
    let _build = match crate::lock::acquire_priority(
        &cfg.state_dir.join("build.lock"),
        Duration::ZERO,
        crate::lock::Priority::Agent,
        &|_| "build lock busy".into(),
    ) {
        Ok(guard) => guard,
        Err(e) => return (format!("cargo-sweep skipped (build lock: {e})"), false),
    };
    let mut held = Vec::new();
    if let Err(e) = lock_cargo_outputs(&cfg.build_dir, 2, &mut held) {
        return (format!("cargo-sweep skipped (Cargo lock: {e})"), false);
    }
    let installed = crate::scrub::command(cfg, "cargo")
        .args(["sweep", "--version"])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .is_ok_and(|s| s.success());
    if !installed {
        return (SWEEP_MISSING_NOTE.to_string(), false);
    }
    let days = cfg.sweep_older_than_days.to_string();
    match crate::scrub::command(cfg, "cargo")
        .args(["sweep", "--time", days.as_str()])
        .env("CARGO_TARGET_DIR", &cfg.build_dir)
        .current_dir(&cfg.root)
        .output()
    {
        Ok(o) if o.status.success() => (
            format!(
                "cargo sweep ran (files unused for {days} days): {}",
                String::from_utf8_lossy(&o.stdout).trim()
            ),
            true,
        ),
        Ok(o) => (
            format!(
                "WARNING: cargo sweep failed, so the build folder was NOT swept: {}",
                String::from_utf8_lossy(&o.stderr).trim()
            ),
            false,
        ),
        Err(e) => (
            format!("WARNING: cargo sweep could not start, so the build folder was NOT swept: {e}"),
            false,
        ),
    }
}

/// Run one pass. `free` reports current free bytes (injected so tests can fake it).
pub fn cleanup_pass(
    cfg: &Config,
    now: SystemTime,
    free: &mut dyn FnMut() -> u64,
    run_sweep: bool,
) -> Report {
    cleanup_pass_in(cfg, now, free, run_sweep, "")
}

fn collect_active_checkpoint_ids(cfg: &Config) -> HashSet<String> {
    let mut active = HashSet::new();
    for rec in record::load_all(&record::jobs_dir(cfg)) {
        if rec.get("status") != record::RUNNING {
            continue;
        }
        let id = rec.get("id");
        if !id.is_empty() {
            active.insert(id.to_string());
        }
        if let Some(id) = rec
            .get("checkpoint")
            .strip_prefix(&format!("{}/", git::CHECKPOINT_REFS))
        {
            if !id.is_empty() {
                active.insert(id.to_string());
            }
        }
        if let Some(id) = rec
            .get("checkpoint_ignored")
            .strip_prefix(&format!("{}/", git::CHECKPOINT_IGNORED_REFS))
        {
            if !id.is_empty() {
                active.insert(id.to_string());
            }
        }
    }
    if let Ok(rd) = fs::read_dir(cfg.state_dir.join("recover-locks")) {
        for entry in rd.flatten() {
            let p = entry.path();
            if p.extension().is_some_and(|e| e == "lock") {
                if let Some(stem) = p.file_stem().and_then(|s| s.to_str()) {
                    if !stem.is_empty() {
                        active.insert(stem.to_string());
                    }
                }
            }
        }
    }
    active
}

fn candidate_checkpoint_repos(cfg: &Config) -> Vec<PathBuf> {
    let mut repos = Vec::new();
    if git::is_repo(&cfg.root) {
        repos.push(cfg.root.clone());
    }
    if let Ok(rd) = fs::read_dir(&cfg.projects_dir) {
        let mut children: Vec<PathBuf> = rd
            .flatten()
            .map(|e| e.path())
            .filter(|p| p.is_dir() && git::is_repo(p))
            .collect();
        children.sort();
        for p in children {
            if !repos.contains(&p) {
                repos.push(p);
            }
        }
    }
    repos
}

/// Like `cleanup_pass`; `context` (for example "during `build x`; job killed") is added to the pause reason if the pass still ends below the floor.
pub fn cleanup_pass_in(
    cfg: &Config,
    now: SystemTime,
    free: &mut dyn FnMut() -> u64,
    run_sweep: bool,
    context: &str,
) -> Report {
    let mut r = Report {
        free_before: free(),
        private_targets: private_targets(cfg),
        ..Default::default()
    };
    (r.sweep_note, r.swept) = if run_sweep {
        sweep(cfg)
    } else {
        ("cargo-sweep skipped (disabled)".into(), false)
    };

    let max_age = Duration::from_secs(cfg.scratch_max_age_hours * 3600);
    let max_log_bytes = cfg.log_max_mb * MB;
    let mut scratch_files = Vec::new();
    walk_files_filtered(&cfg.scratch_dir, &mut scratch_files, true);
    for (path, md) in scratch_files {
        let expired = md
            .modified()
            .ok()
            .is_some_and(|m| now.duration_since(m).is_ok_and(|age| age > max_age));
        if expired {
            match fs::remove_file(&path) {
                Ok(()) => {
                    r.deleted.push((path, md.len()));
                    continue;
                }
                Err(e) => eprintln!("could not delete {}: {e}", path.display()),
            }
        }
        if md.len() > max_log_bytes && path.extension().is_some_and(|e| e == "log") {
            match cap_log(&path, max_log_bytes) {
                Ok(0) => {}
                Ok(n) => r.truncated.push((path, n)),
                Err(e) => eprintln!("could not cap {}: {e}", path.display()),
            }
        }
    }

    let active_ids = collect_active_checkpoint_ids(cfg);
    for repo in candidate_checkpoint_repos(cfg) {
        match git::prune_checkpoints(&repo, &active_ids, cfg.checkpoint_keep_last) {
            Ok(pr) => {
                r.pruned_checkpoint_families += pr.pruned_families;
                r.pruned_checkpoint_refs += pr.deleted_refs;
            }
            Err(e) => {
                let msg = format!("could not prune checkpoints in {}: {e}", repo.display());
                eprintln!("{msg}");
                r.checkpoint_notes.push(msg);
            }
        }
    }

    r.free_after = free();
    if pause::below_floor(r.free_after, cfg.floor_bytes()) && !pause::is_paused(&cfg.root) {
        let reason = format!(
            "free space {} is below the {} GB floor after cleanup{}{context}",
            pause::gb(r.free_after),
            cfg.disk_floor_gb,
            if context.is_empty() { "" } else { " " }
        );
        if pause::write_pause(&cfg.root, r.free_after, &reason).is_ok() {
            r.paused_now = true;
            pause::alert(cfg, &format!("Broadsword PAUSED: {reason}"));
        }
    }
    r
}

pub fn print_report(r: &Report) {
    print_report_with_sizes(r, false);
}

// Only an explicit cleanup requests the walk. A monitor or low-space job
// must not wait for every file in every private Cargo cache to be counted.
pub(crate) fn print_report_with_sizes(r: &Report, sizes: bool) {
    println!("{}", r.sweep_note);
    if sizes && r.private_targets.len() > 1 {
        let workers = std::thread::available_parallelism()
            .map(|n| n.get())
            .unwrap_or(4)
            .min(8)
            .min(r.private_targets.len());
        let next = std::sync::atomic::AtomicUsize::new(0);
        let results: Vec<std::sync::Mutex<Option<std::io::Result<u64>>>> =
            (0..r.private_targets.len())
                .map(|_| std::sync::Mutex::new(None))
                .collect();
        std::thread::scope(|s| {
            for _ in 0..workers {
                s.spawn(|| loop {
                    let i = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    if i >= r.private_targets.len() {
                        break;
                    }
                    let res = target_bytes(&r.private_targets[i]);
                    *results[i].lock().unwrap() = Some(res);
                });
            }
        });
        for (path, slot) in r.private_targets.iter().zip(results) {
            let size = match slot.into_inner().unwrap() {
                Some(Ok(bytes)) => format!(" ({bytes} bytes)"),
                _ => " (size unavailable)".to_string(),
            };
            println!("private Cargo target (list only): {}{size}", path.display());
        }
    } else {
        for path in &r.private_targets {
            let size = if sizes {
                match target_bytes(path) {
                    Ok(bytes) => format!(" ({bytes} bytes)"),
                    Err(_) => " (size unavailable)".to_string(),
                }
            } else {
                String::new()
            };
            println!("private Cargo target (list only): {}{size}", path.display());
        }
    }
    for (p, s) in &r.deleted {
        println!("deleted {} ({} bytes)", p.display(), s);
    }
    for (p, s) in &r.truncated {
        println!("capped log {} (cut {} bytes)", p.display(), s);
    }
    println!(
        "freed {} bytes in {} deleted + {} capped files",
        r.freed_files(),
        r.deleted.len(),
        r.truncated.len()
    );
    if r.pruned_checkpoint_refs > 0 {
        println!(
            "pruned {} stale checkpoint ref(s) across {} completed job family(ies)",
            r.pruned_checkpoint_refs, r.pruned_checkpoint_families
        );
    }
    for note in &r.checkpoint_notes {
        println!("checkpoint prune warning: {note}");
    }
    println!(
        "free space: {} before, {} now",
        pause::gb(r.free_before),
        pause::gb(r.free_after)
    );
    if r.paused_now {
        println!("PAUSED: still below the floor");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs::File;

    fn tmp(name: &str) -> PathBuf {
        let p = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../scratch")
            .join(format!("test-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(&p).unwrap();
        p
    }

    fn age(path: &Path, hours: u64) {
        let f = File::options().write(true).open(path).unwrap();
        f.set_modified(SystemTime::now() - Duration::from_secs(hours * 3600))
            .unwrap();
    }

    /// The real settings with no fast subset: a temp root has a stand-in Cargo.toml but none of the repo's test binaries.
    fn cfg(root: &Path) -> Config {
        let text = include_str!("../../../broadsword.toml");
        let text: String = text
            .lines()
            .map(|l| {
                if l.split_once('=')
                    .is_some_and(|(k, _)| k.trim() == "merge_fast_tests")
                {
                    "merge_fast_tests = \"\""
                } else {
                    l
                }
            })
            .collect::<Vec<_>>()
            .join("\n");
        Config::from_text(&text, root).unwrap()
    }

    #[test]
    fn selects_only_old_files_and_skips_gitkeep() {
        let root = tmp("select");
        let scratch = root.join("scratch");
        fs::create_dir_all(scratch.join("sub")).unwrap();
        fs::write(scratch.join("old.txt"), "x").unwrap();
        fs::write(scratch.join("new.txt"), "x").unwrap();
        fs::write(scratch.join(".gitkeep"), "").unwrap();
        fs::write(scratch.join("sub/old2.txt"), "xx").unwrap();
        age(&scratch.join("old.txt"), 48);
        age(&scratch.join("sub/old2.txt"), 25);
        age(&scratch.join(".gitkeep"), 500);
        let sel = select_expired(&scratch, SystemTime::now(), Duration::from_secs(24 * 3600));
        let mut names: Vec<_> = sel
            .iter()
            .map(|(p, _)| p.file_name().unwrap().to_string_lossy().to_string())
            .collect();
        names.sort();
        assert_eq!(names, vec!["old.txt", "old2.txt"]);
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn select_expired_protects_references_evidence_and_oracle_dirs() {
        let root = tmp("protected");
        let scratch = root.join("scratch");
        for protected in ["references", "evidence", "3d image test", "usd-oracle-venv"] {
            let dir = scratch.join(protected);
            fs::create_dir_all(&dir).unwrap();
            let f = dir.join("keep.bin");
            fs::write(&f, "keep").unwrap();
            age(&f, 500);
        }
        let oracle = scratch.join("usd_oracle_eval.py");
        fs::write(&oracle, "# keep").unwrap();
        age(&oracle, 500);
        let old = scratch.join("disposable.tmp");
        fs::write(&old, "drop").unwrap();
        age(&old, 500);

        let sel = select_expired(&scratch, SystemTime::now(), Duration::from_secs(24 * 3600));
        assert_eq!(sel.len(), 1, "{sel:?}");
        assert_eq!(
            sel[0].0.file_name().unwrap().to_string_lossy(),
            "disposable.tmp"
        );
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn cleanup_never_touches_outside_scratch() {
        let root = tmp("outside");
        fs::create_dir_all(root.join("scratch")).unwrap();
        fs::write(root.join("outside.txt"), "keep").unwrap();
        fs::write(root.join("scratch/old.txt"), "gone").unwrap();
        fs::write(root.join("scratch/.gitkeep"), "").unwrap();
        age(&root.join("outside.txt"), 1000);
        age(&root.join("scratch/old.txt"), 1000);
        age(&root.join("scratch/.gitkeep"), 1000);
        let c = cfg(&root);
        let r = cleanup_pass(
            &c,
            SystemTime::now(),
            &mut || 100 * crate::config::GB,
            false,
        );
        assert_eq!(r.deleted.len(), 1);
        assert!(root.join("outside.txt").exists());
        assert!(root.join("scratch/.gitkeep").exists());
        assert!(!root.join("scratch/old.txt").exists());
        assert!(!r.paused_now && !pause::is_paused(&root));
        fs::remove_dir_all(&root).unwrap();
    }

    /// `build/main.bins` is THE stable place of main's binaries (buildsrc.rs): no cleanup may touch it, cargo-sweep included.
    /// cargo-sweep only deletes hash-named files in folders that hold a `.fingerprint`, so an aged decoy artifact in
    /// `build/debug` (an old fingerprint, an rlib with the same hash) IS swept in the same pass, which proves the sweep ran over
    /// the build folder, while the aged kept copies survive. Without cargo-sweep the pass says so and still leaves them.
    #[test]
    fn cleanup_and_cargo_sweep_never_touch_mains_kept_binaries() {
        let root = tmp("keptbins");
        fs::create_dir_all(root.join("scratch")).unwrap();
        fs::create_dir_all(root.join("src")).unwrap();
        // cargo-sweep finds the target folder through `cargo metadata` in root
        fs::write(root.join("Cargo.toml"), "[package]\nname = \"sweepfix\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[workspace]\n").unwrap();
        fs::write(root.join("src/lib.rs"), "").unwrap();
        let c = cfg(&root);
        let old =
            SystemTime::now() - Duration::from_secs((c.sweep_older_than_days + 30) * 24 * 3600);
        let set_old = |p: &Path| {
            let f = File::options().write(true).open(p).unwrap();
            f.set_times(fs::FileTimes::new().set_accessed(old).set_modified(old))
                .unwrap();
        };
        // a decoy cargo artifact that a sweep removes
        let fp = c
            .build_dir
            .join("debug/.fingerprint/decoy-0123456789abcdef");
        fs::create_dir_all(&fp).unwrap();
        fs::write(fp.join("lib-decoy"), "x").unwrap();
        set_old(&fp.join("lib-decoy"));
        // cargo's own profile layout (cargo-sweep 0.8 fails a profile that lacks `build` or `deps`)
        fs::create_dir_all(c.build_dir.join("debug/deps")).unwrap();
        fs::create_dir_all(c.build_dir.join("debug/build")).unwrap();
        fs::write(c.build_dir.join("debug/.cargo-build-lock"), "").unwrap();
        let decoy = c
            .build_dir
            .join("debug/deps/libdecoy-0123456789abcdef.rlib");
        fs::write(&decoy, "x").unwrap();
        set_old(&decoy);
        // main's kept copies, aged too
        let mut kept = Vec::new();
        for profile in [
            crate::buildsrc::Profile::Dev,
            crate::buildsrc::Profile::Release,
        ] {
            let exe = crate::buildsrc::kept_exe(&c, "proj", profile, "markprobe");
            fs::create_dir_all(exe.parent().unwrap()).unwrap();
            fs::write(&exe, "main's exe").unwrap();
            let note = PathBuf::from(format!("{}.source", exe.display()));
            fs::write(&note, "projects/proj\n").unwrap();
            set_old(&exe);
            set_old(&note);
            kept.push(exe);
            kept.push(note);
        }
        let r = cleanup_pass(&c, SystemTime::now(), &mut || 100 * crate::config::GB, true);
        let installed = crate::scrub::command(&c, "cargo")
            .args(["sweep", "--version"])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .is_ok_and(|s| s.success());
        if installed {
            assert!(r.swept, "{}", r.sweep_note);
            assert!(
                !decoy.exists(),
                "the sweep ran over the build folder and removed the aged decoy: {}",
                r.sweep_note
            );
        } else {
            assert!(
                !r.swept && r.sweep_note.contains("NOT installed"),
                "{}",
                r.sweep_note
            );
        }
        for k in &kept {
            assert!(
                k.is_file(),
                "{} must survive every cleanup: {}",
                k.display(),
                r.sweep_note
            );
        }
        assert!(r
            .deleted
            .iter()
            .all(|(p, _)| !p.starts_with(c.build_dir.join(crate::buildsrc::KEEP_DIR))));
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn log_cap_keeps_tail() {
        let root = tmp("log");
        let p = root.join("a.log");
        fs::write(&p, b"0123456789").unwrap();
        assert_eq!(cap_log(&p, 4).unwrap(), 6);
        assert_eq!(fs::read(&p).unwrap(), b"6789");
        assert_eq!(cap_log(&p, 4).unwrap(), 0);
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn sweep_rejects_malformed_and_linked_lock_paths_before_creation() {
        let root = tmp("sweep-lock-link");
        let mut c = cfg(&root);
        c.state_dir = root.join("other/../locks");
        assert!(sweep(&c).0.contains("invalid cleanup path"));
        let target = root.join("retained");
        fs::create_dir(&target).unwrap();
        let link = root.join("linked");
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            let result = crate::scrub::command(&c, "cmd")
                .args(["/d", "/c"])
                .raw_arg(format!(
                    "mklink /J \"{}\" \"{}\"",
                    link.display(),
                    target.display()
                ))
                .output()
                .unwrap();
            assert!(result.status.success(), "{result:?}");
        }
        #[cfg(unix)]
        std::os::unix::fs::symlink(&target, &link).unwrap();
        c.state_dir = link.join("locks");
        assert!(sweep(&c).0.contains("linked cleanup path"));
        assert!(!target.join("locks").exists());
        fs::remove_dir_all(root).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn a_forked_child_does_not_keep_cargo_outputs_locked() {
        let root = tmp("sweep-fork");
        let probes = [
            "debug/.cargo-build-lock",
            "release/.cargo-artifact-lock",
            "target-triplet/custom/.cargo-lock",
        ]
        .map(|name| {
            let path = root.join(name);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            File::create(path).unwrap()
        });
        let mut held = Vec::new();
        lock_cargo_outputs(&root, 2, &mut held).unwrap();
        for file in &probes {
            assert!(matches!(file.try_lock(), Err(fs::TryLockError::WouldBlock)));
        }

        let result = crate::lock::with_forked_child(|| {
            drop(held);
            for file in &probes {
                file.try_lock()?;
                file.unlock().unwrap();
            }
            Ok::<_, fs::TryLockError>(())
        });
        fs::remove_dir_all(root).unwrap();
        result.expect("Cargo must be able to lock before exec");
    }

    #[test]
    fn sweep_defers_to_broadsword_and_cargo_without_skipping_the_disk_guard() {
        let root = tmp("sweep-busy");
        fs::create_dir(root.join("src")).unwrap();
        fs::write(
            root.join("Cargo.toml"),
            "[package]\nname='sweepfixture'\nversion='0.0.0'\n[workspace]\n",
        )
        .unwrap();
        fs::write(root.join("src/lib.rs"), "").unwrap();
        let c = cfg(&root);
        let scratch = &c.scratch_dir;
        fs::create_dir_all(scratch.join("evidence")).unwrap();
        let evidence = scratch.join("evidence/run.log");
        fs::write(&evidence, "trace").unwrap();
        age(&evidence, c.scratch_max_age_hours + 1);
        let floor = c.floor_bytes();
        for path in [
            c.state_dir.join("build.lock"),
            c.build_dir.join("debug/.cargo-build-lock"),
            c.build_dir.join("release/.cargo-artifact-lock"),
            c.build_dir.join("target-triplet/custom/.cargo-lock"),
        ] {
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            let file = File::create(&path).unwrap();
            file.try_lock().unwrap();
            let r = cleanup_pass(&c, SystemTime::now(), &mut || floor, true);
            assert!(
                !r.swept && r.sweep_note.contains("lock"),
                "{}",
                r.sweep_note
            );
            assert!(!r.paused_now);
            assert_eq!(fs::read(&evidence).unwrap(), b"trace");
            // Release explicitly, as `lock::Lock` does: a child that another test thread is spawning shares this
            // handle until it execs, so closing alone can leave the lock held into the next step.
            file.unlock().unwrap();
        }
        let active = crate::lock::acquire_priority(
            &c.state_dir.join("build.lock"),
            Duration::ZERO,
            crate::lock::Priority::Agent,
            &|_| "busy".into(),
        )
        .unwrap();
        let r = cleanup_pass(&c, SystemTime::now(), &mut || floor - 1, true);
        assert!(!r.swept && r.paused_now && pause::is_paused(&root));
        drop(active);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn below_floor_with_nothing_to_delete_pauses_and_alerts() {
        let root = tmp("pause");
        fs::create_dir_all(root.join("scratch")).unwrap();
        let c = cfg(&root);
        let r = cleanup_pass(&c, SystemTime::now(), &mut || crate::config::GB, false);
        assert!(r.paused_now);
        let body = pause::read_pause(&root).unwrap();
        assert!(body.contains("reason:") && body.contains("free:"));
        let log = fs::read_to_string(root.join("scratch/logs/monitor.log")).unwrap();
        assert!(log.contains("PAUSED"));
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn cleanup_protects_mitsuba_tools_workloads_and_stage4_reports() {
        let root = tmp("prot-new");
        let scratch = root.join("scratch");
        for rel in [
            "mitsuba-venv/Scripts/python.exe",
            "mitsuba-venv/install.log",
            "tools/blender/blender.exe",
            "tools/build.log",
            "broadsword_workloads_for_ll/notes.txt",
            "broadsword_workloads_for_ll.md",
            "stage4_ll_reconcile.md",
            "Stage4_Audit_Ledger.md",
            "disposable.tmp",
        ] {
            let p = scratch.join(rel);
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            let data = if rel.ends_with(".log") {
                vec![b'x'; (2 * MB) as usize]
            } else {
                b"keep".to_vec()
            };
            fs::write(&p, data).unwrap();
            age(&p, 1000);
        }
        let mut c = cfg(&root);
        c.log_max_mb = 1;
        let r = cleanup_pass(
            &c,
            SystemTime::now(),
            &mut || 100 * crate::config::GB,
            false,
        );
        assert_eq!(r.deleted.len(), 1, "{:?}", r.deleted);
        assert!(r.deleted[0].0.ends_with("disposable.tmp"));
        assert!(
            r.truncated.is_empty(),
            "protected .log files must not be truncated: {:?}",
            r.truncated
        );
        for keep in [
            "mitsuba-venv/Scripts/python.exe",
            "mitsuba-venv/install.log",
            "tools/blender/blender.exe",
            "tools/build.log",
            "broadsword_workloads_for_ll/notes.txt",
            "broadsword_workloads_for_ll.md",
            "stage4_ll_reconcile.md",
            "Stage4_Audit_Ledger.md",
        ] {
            assert!(
                scratch.join(keep).is_file(),
                "expected {keep} to survive cleanup"
            );
        }
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn cleanup_prunes_stale_checkpoints_across_projects_while_keeping_active_interrupted_and_recent(
    ) {
        let root = tmp("ckpt-prune");
        let proj = root.join("projects/alpha");
        fs::create_dir_all(&proj).unwrap();
        fs::create_dir_all(root.join("scratch")).unwrap();
        let git_ok = |args: &[&str]| {
            let out = crate::scrub::command_in(&proj, "git")
                .unwrap()
                .current_dir(&proj)
                .args(args)
                .output()
                .unwrap();
            assert!(
                out.status.success(),
                "git {}: {}",
                args.join(" "),
                String::from_utf8_lossy(&out.stderr)
            );
            String::from_utf8_lossy(&out.stdout).trim().to_string()
        };
        git_ok(&["init", "-q"]);
        git_ok(&["config", "user.email", "t@t"]);
        git_ok(&["config", "user.name", "t"]);
        fs::write(proj.join("a.txt"), "one").unwrap();
        git_ok(&["add", "-A"]);
        git_ok(&["commit", "-q", "-m", "init"]);

        let mut c = cfg(&root);
        c.checkpoint_keep_last = 1;
        let opts = git::Opts::for_project(&c, &proj);
        for (id, status, ts) in [
            ("job-done-old", record::DONE, "@1700000100 +0000"),
            ("job-active-old", record::RUNNING, "@1700000050 +0000"),
            ("job-done-new", record::DONE, "@1700000300 +0000"),
        ] {
            fs::write(proj.join("a.txt"), id).unwrap();
            let ck = git::checkpoint(&proj, &c.state_dir, id, &opts).unwrap();
            // Pruning uses the newest timestamp in each family. Give every
            // snapshot its fixture date, including raw and staged versions.
            for prefix in [
                git::CHECKPOINT_REFS,
                git::CHECKPOINT_RAW_REFS,
                git::INDEX_REFS,
            ] {
                let reference = format!("{prefix}/{id}");
                if !git::ref_exists(&proj, &reference) {
                    continue;
                }
                let tree = git_ok(&["rev-parse", &format!("{reference}^{{tree}}")]);
                let commit_out = crate::scrub::command_in(&proj, "git")
                    .unwrap()
                    .current_dir(&proj)
                    .args(["commit-tree", &tree, "-m", id])
                    .env("GIT_COMMITTER_DATE", ts)
                    .env("GIT_AUTHOR_DATE", ts)
                    .output()
                    .unwrap();
                assert!(
                    commit_out.status.success(),
                    "commit-tree: {}",
                    String::from_utf8_lossy(&commit_out.stderr)
                );
                let sha = String::from_utf8(commit_out.stdout)
                    .unwrap()
                    .trim()
                    .to_string();
                git_ok(&["update-ref", &reference, &sha]);
            }

            let mut rec = record::create(&record::jobs_dir(&c), id).unwrap();
            rec.set("status", status);
            rec.set("checkpoint", &ck.ref_name);
            rec.save().unwrap();
        }
        // Interrupted ref for the stale done job must survive
        let head = git_ok(&["rev-parse", "HEAD"]);
        git_ok(&[
            "update-ref",
            "refs/broadsword/interrupted/job-done-old/1",
            &head,
        ]);

        let r = cleanup_pass(
            &c,
            SystemTime::now(),
            &mut || 100 * crate::config::GB,
            false,
        );
        assert_eq!(r.pruned_checkpoint_families, 1, "{r:?}");
        assert!(r.pruned_checkpoint_refs >= 2, "{r:?}");
        assert!(!git::ref_exists(
            &proj,
            "refs/broadsword/checkpoints/job-done-old"
        ));
        assert!(git::ref_exists(
            &proj,
            "refs/broadsword/checkpoints/job-active-old"
        ));
        assert!(git::ref_exists(
            &proj,
            "refs/broadsword/checkpoints/job-done-new"
        ));
        assert!(git::ref_exists(
            &proj,
            "refs/broadsword/interrupted/job-done-old/1"
        ));
        fs::remove_dir_all(&root).unwrap();
    }
}
