//! A browser selects a catalog entry. It never supplies a path, program, flags or script.
use super::*;
use std::collections::{HashMap, HashSet};
use std::fs;

const IDS: [&str; 7] = [
    "broadsword-studio",
    "broadsword",
    "derby",
    "heat",
    "pass",
    "sprint",
    "crash-race-cli",
];
const STUDIO: &str = include_str!("../assets/studio.bs");

struct Demo {
    dir: PathBuf,
    args: Vec<String>,
    input: Option<&'static str>,
}

fn demo(root: &Path, id: &str) -> Option<Demo> {
    let mut dir = root.to_owned();
    let mut input = None;
    let args = match id {
        "broadsword" => vec!["status".into()],
        "broadsword-studio" => {
            input = Some(STUDIO);
            vec!["--script".into(), "/dev/stdin".into()]
        }
        "derby" | "heat" | "pass" | "sprint" | "crash-race-cli" => {
            dir.push("projects/forge/domains/game/crash-race");
            let driver = match id {
                "derby" => "derby/player",
                "heat" => "heat/straight",
                "pass" => "pass/throttle",
                "sprint" => "sprint/throttle",
                _ => "tracks/oval_lap",
            };
            let mut args = vec![
                "--body".into(),
                "scenarios/car_basic.bsn".into(),
                "--input".into(),
                format!("scenarios/{driver}.input"),
                "--duration".into(),
                "1".into(),
            ];
            if id == "derby" {
                args.extend(["--arena".into(), "scenarios/derby/arena.bsn".into()]);
            } else {
                args.extend(["--track".into(), "scenarios/tracks/oval.track".into()]);
                if id != "crash-race-cli" {
                    args.extend(["--grid-gap".into(), "8".into()]);
                }
            }
            if id != "crash-race-cli" {
                args.extend([
                    "--ai".into(),
                    "1".into(),
                    "--ai-params".into(),
                    format!("scenarios/{id}/ai.params"),
                ]);
            }
            if id == "heat" {
                args.extend(["--laps".into(), "1".into()]);
            }
            args
        }
        _ => return None,
    };
    Some(Demo { dir, args, input })
}

fn search(root: &Path) -> Vec<PathBuf> {
    let mut dirs = vec![root.join("build/bin")];
    for base in [
        "build",
        "build/main.bins/forge",
        "build/main.bins/broadsword",
        "build/main.bins/crash-sim",
        "projects/forge/build",
        "projects/forge/target",
    ] {
        for profile in ["release", "debug"] {
            dirs.push(root.join(base).join(profile));
        }
    }
    // Other Linux agents build into isolated Cargo target directories.
    let cache = home().join(".cache");
    let mut extra = Vec::new();
    for entry in fs::read_dir(cache).into_iter().flatten().flatten() {
        if entry.file_type().is_ok_and(|t| t.is_dir())
            && entry
                .file_name()
                .to_string_lossy()
                .starts_with("bs-target-")
        {
            for profile in ["release", "debug"] {
                extra.push(entry.path().join(profile));
            }
        }
    }
    extra.sort();
    dirs.extend(extra);
    dirs
}

#[cfg(target_os = "linux")]
fn process_uid() -> Option<u32> {
    use std::os::unix::fs::MetadataExt;
    static UID: std::sync::OnceLock<Option<u32>> = std::sync::OnceLock::new();
    *UID.get_or_init(|| fs::metadata("/proc/self").ok().map(|m| m.uid()))
}

#[cfg(target_os = "linux")]
fn executable(path: &Path) -> bool {
    use std::os::unix::fs::MetadataExt;
    let Ok(meta) = path.symlink_metadata() else {
        return false;
    };
    if !meta.is_file()
        || meta.mode() & 0o111 == 0
        || meta.mode() & 0o6002 != 0
        || process_uid() != Some(meta.uid())
        || !path.canonicalize().is_ok_and(|p| p == path)
    {
        return false;
    }
    let mut header = [0u8; 20];
    if fs::File::open(path)
        .and_then(|mut f| f.read_exact(&mut header))
        .is_err()
    {
        return false;
    }
    let machine = match std::env::consts::ARCH {
        "x86_64" => 62,
        "aarch64" => 183,
        _ => return false,
    };
    &header[..7] == b"\x7fELF\x02\x01\x01"
        && matches!(header[7], 0 | 3)
        && matches!(&header[16..18], [2 | 3, 0])
        && header[18..] == [machine, 0]
}
#[cfg(not(target_os = "linux"))]
fn executable(_: &Path) -> bool {
    false
}

struct Artifact {
    path: Option<PathBuf>,
    problem: Option<String>,
    demo: Demo,
    stamp: String,
}

fn locate(dirs: &[PathBuf], id: &str) -> (Option<PathBuf>, Option<&'static str>) {
    let mut found = None;
    let mut invalid = None;
    let mut windows = None;
    for dir in dirs {
        let path = dir.join(id);
        if executable(&path) {
            let Ok(modified) = path.metadata().and_then(|m| m.modified()) else {
                continue;
            };
            // Prefer installed and shared builds. Within isolated caches use the newest.
            if !dir.starts_with(home().join(".cache")) {
                found = Some((modified, path));
                break;
            }
            if found.as_ref().is_none_or(|(t, _)| modified > *t) {
                found = Some((modified, path));
            }
        } else {
            if invalid.is_none() && path.is_file() {
                invalid = Some(path);
            }
            let exe = dir.join(format!("{id}.exe"));
            if windows.is_none() && exe.is_file() {
                windows = Some(exe);
            }
        }
    }
    if !cfg!(target_os = "linux") {
        (windows.or(invalid), Some("Demos require a Linux host"))
    } else if let Some((_, path)) = found {
        (Some(path), None)
    } else if invalid.is_some() {
        (
            invalid,
            Some("Check file owner, permissions, symlinks and ELF architecture"),
        )
    } else if windows.is_some() {
        (windows, Some("Only a Windows .exe was found"))
    } else {
        (None, Some("No Linux build found"))
    }
}

fn detect(root: &Path, dirs: &[PathBuf], id: &str) -> Option<Artifact> {
    let demo = demo(root, id)?;
    let (path, unavailable) = locate(dirs, id);
    let problem = unavailable.map(String::from).or_else(|| {
        demo.args
            .iter()
            .find(|a| a.starts_with("scenarios/") && !demo.dir.join(a).is_file())
            .map(|a| format!("Missing Forge input {a}"))
    });
    let stamp = path
        .as_ref()
        .and_then(|p| {
            let meta = p.metadata().ok()?;
            let ns = meta
                .modified()
                .ok()?
                .duration_since(UNIX_EPOCH)
                .ok()?
                .as_nanos();
            use std::hash::{DefaultHasher, Hash, Hasher};
            let mut hasher = DefaultHasher::new();
            p.hash(&mut hasher);
            Some(format!("{:x}-{}-{ns}", hasher.finish(), meta.len()))
        })
        .unwrap_or_default();
    Some(Artifact {
        path,
        problem,
        demo,
        stamp,
    })
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct WorktreeInfo {
    path: PathBuf,
    name: String,
    head: Option<String>,
    branch: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct BranchInfo {
    name: String,
    head: String,
}

pub(crate) struct RepoIndex {
    name: &'static str,
    dir: PathBuf,
    worktrees: Vec<WorktreeInfo>,
    branches: Vec<BranchInfo>,
    raw_trees: Option<String>,
    raw_branches: Option<String>,
    all_branch_tips: HashSet<String>,
    merged_branch_tips: Option<HashSet<String>>,
    ancestor_cache: HashMap<String, Option<bool>>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Origin {
    kind: &'static str,
    tag: Option<String>,
    worktree: Option<String>,
    branch: Option<String>,
    repo: Option<&'static str>,
    unmerged: Option<bool>,
}

impl Origin {
    pub(crate) fn to_json(&self) -> J {
        object! {
            "kind": s(self.kind),
            "tag": self.tag.as_ref().map(s).unwrap_or(J::Null),
            "worktree": self.worktree.as_ref().map(s).unwrap_or(J::Null),
            "branch": self.branch.as_ref().map(s).unwrap_or(J::Null),
            "repo": self.repo.map(s).unwrap_or(J::Null),
            "unmerged": self.unmerged.map(J::Bool).unwrap_or(J::Null),
        }
    }
}

fn git_stdout(dir: &Path, args: &[&str]) -> Option<String> {
    if !dir.join(".git").exists() {
        return None;
    }
    let out = run(
        Command::new("git")
            .current_dir(dir)
            .env("GIT_OPTIONAL_LOCKS", "0")
            .args(args),
        6,
        1_048_576,
        None,
    )
    .ok()?;
    (out.code == Some(0)).then_some(out.stdout)
}

fn parse_worktrees(raw: &str) -> Vec<WorktreeInfo> {
    let mut out = Vec::new();
    for block in raw.split("\0\0").filter(|b| !b.is_empty()) {
        let mut path = None;
        let mut head = None;
        let mut branch = None;
        for line in block.split('\0').filter(|l| !l.is_empty()) {
            if let Some(p) = line.strip_prefix("worktree ") {
                path = Some(PathBuf::from(p));
            } else if let Some(h) = line.strip_prefix("HEAD ") {
                head = Some(h.to_owned());
            } else if let Some(b) = line.strip_prefix("branch ") {
                branch = Some(b.strip_prefix("refs/heads/").unwrap_or(b).to_owned());
            }
        }
        if let Some(path) = path {
            let name = path
                .file_name()
                .map(|n| n.to_string_lossy().into_owned())
                .unwrap_or_default();
            out.push(WorktreeInfo {
                path,
                name,
                head,
                branch,
            });
        }
    }
    out
}

fn parse_branches_rich(raw: &str) -> (Vec<BranchInfo>, HashSet<String>, String) {
    let mut branches = Vec::new();
    let mut tips = HashSet::new();
    let mut compat = String::with_capacity(raw.len());
    for line in raw.lines() {
        let mut parts = line.splitn(4, '\t');
        let (Some(name), Some(full_head), Some(short_head), Some(ts)) =
            (parts.next(), parts.next(), parts.next(), parts.next())
        else {
            continue;
        };
        if !name.is_empty() && !full_head.is_empty() {
            branches.push(BranchInfo {
                name: name.to_owned(),
                head: full_head.to_owned(),
            });
            tips.insert(full_head.to_owned());
        }
        compat.push_str(name);
        compat.push('\t');
        compat.push_str(short_head);
        compat.push('\t');
        compat.push_str(ts);
        compat.push('\n');
    }
    (branches, tips, compat)
}

impl RepoIndex {
    pub(crate) fn dir(&self) -> &Path {
        &self.dir
    }

    pub(crate) fn raw_trees(&self) -> Option<&str> {
        self.raw_trees.as_deref()
    }

    pub(crate) fn raw_branches(&self) -> Option<&str> {
        self.raw_branches.as_deref()
    }

    fn load(name: &'static str, dir: PathBuf) -> Option<Self> {
        if !dir.join(".git").exists() {
            return None;
        }
        let (raw_trees, raw_refs_rich, merged_raw) = thread::scope(|s| {
            let t1 = s.spawn(|| git_stdout(&dir, &["worktree", "list", "--porcelain", "-z"]));
            let t2 = s.spawn(|| {
                git_stdout(
                    &dir,
                    &[
                        "for-each-ref",
                        "--sort=-committerdate",
                        "--format=%(refname:short)%09%(objectname)%09%(objectname:short)%09%(committerdate:unix)",
                        "refs/heads",
                    ],
                )
            });
            let t3 = s.spawn(|| {
                git_stdout(
                    &dir,
                    &[
                        "for-each-ref",
                        "--merged=origin/main",
                        "--format=%(objectname)",
                        "refs/heads",
                    ],
                )
            });
            (
                t1.join().ok().flatten(),
                t2.join().ok().flatten(),
                t3.join().ok().flatten(),
            )
        });
        let worktrees = raw_trees
            .as_deref()
            .map(parse_worktrees)
            .unwrap_or_default();
        let (branches, all_branch_tips, raw_branches) = match raw_refs_rich {
            Some(raw) => {
                let (b, tips, compat) = parse_branches_rich(&raw);
                (b, tips, Some(compat))
            }
            None => (Vec::new(), HashSet::new(), None),
        };
        let merged_branch_tips = merged_raw.map(|raw| {
            raw.lines()
                .map(str::trim)
                .filter(|l| !l.is_empty())
                .map(str::to_owned)
                .collect()
        });
        Some(Self {
            name,
            dir,
            worktrees,
            branches,
            raw_trees,
            raw_branches,
            all_branch_tips,
            merged_branch_tips,
            ancestor_cache: HashMap::new(),
        })
    }

    fn is_unmerged(&mut self, commit: &str) -> Option<bool> {
        if let Some(&cached) = self.ancestor_cache.get(commit) {
            return cached;
        }
        let Some(merged) = &self.merged_branch_tips else {
            self.ancestor_cache.insert(commit.to_owned(), None);
            return None;
        };
        if merged.contains(commit) {
            self.ancestor_cache.insert(commit.to_owned(), Some(false));
            return Some(false);
        }
        if self.all_branch_tips.contains(commit) {
            self.ancestor_cache.insert(commit.to_owned(), Some(true));
            return Some(true);
        }
        let result = run(
            Command::new("git")
                .current_dir(&self.dir)
                .env("GIT_OPTIONAL_LOCKS", "0")
                .args(["merge-base", "--is-ancestor", commit, "origin/main"]),
            6,
            4096,
            None,
        )
        .ok()
        .and_then(|out| match out.code {
            Some(0) => Some(false),
            Some(1) => Some(true),
            _ => None,
        });
        self.ancestor_cache.insert(commit.to_owned(), result);
        result
    }
}

pub(crate) fn load_repos(root: &Path) -> Vec<RepoIndex> {
    let forge_dir = root.join("projects/forge");
    if forge_dir.join(".git").exists() {
        let (bs, forge) = thread::scope(|s| {
            let t1 = s.spawn(|| RepoIndex::load("Broadsword", root.to_owned()));
            let t2 = s.spawn(|| RepoIndex::load("Forge", forge_dir.clone()));
            (t1.join().ok().flatten(), t2.join().ok().flatten())
        });
        let mut repos = Vec::new();
        if let Some(b) = bs {
            repos.push(b);
        }
        if let Some(f) = forge {
            repos.push(f);
        }
        return repos;
    }
    let mut repos = Vec::new();
    let mut forge_fallback = None;
    if let Some(bs) = RepoIndex::load("Broadsword", root.to_owned()) {
        if let Some(primary) = bs.worktrees.first() {
            let candidate = primary.path.join("projects/forge");
            if candidate.join(".git").exists() {
                forge_fallback = Some(candidate);
            }
        }
        repos.push(bs);
    }
    if let Some(path) = forge_fallback {
        if let Some(forge) = RepoIndex::load("Forge", path) {
            repos.push(forge);
        }
    }
    repos
}

fn cache_tag(path: &Path) -> Option<String> {
    path.components().find_map(|c| {
        let name = c.as_os_str().to_string_lossy();
        name.strip_prefix("bs-target-")
            .filter(|tag| !tag.is_empty())
            .map(str::to_owned)
    })
}

fn branch_matches_tag(branch: &str, tag: &str) -> bool {
    let last = branch.rsplit('/').next().unwrap_or(branch);
    let mut tags = vec![tag];
    if let Some(base) = tag.strip_suffix("-root") {
        if !base.is_empty() {
            tags.push(base);
        }
    }
    tags.into_iter()
        .any(|t| branch == t || last == t || last == format!("{t}-r") || last == format!("{t}-f"))
}

fn worktree_matches_tag(wt_name: &str, tag: &str) -> bool {
    wt_name == tag
        || tag
            .strip_suffix("-root")
            .is_some_and(|base| wt_name == base)
}

pub(crate) fn resolve_tag_origin(
    kind: &'static str,
    tag: &str,
    preferred: &str,
    repos: &mut [RepoIndex],
) -> Option<Origin> {
    let mut order: Vec<usize> = (0..repos.len()).collect();
    order.sort_by_key(|&i| usize::from(repos[i].name != preferred));

    for &idx in &order {
        if let Some(wt) = repos[idx]
            .worktrees
            .iter()
            .find(|w| worktree_matches_tag(&w.name, tag))
            .cloned()
        {
            let unmerged = wt
                .head
                .as_deref()
                .and_then(|sha| repos[idx].is_unmerged(sha));
            return Some(Origin {
                kind,
                tag: Some(tag.to_owned()),
                worktree: Some(wt.name),
                branch: wt.branch,
                repo: Some(repos[idx].name),
                unmerged,
            });
        }
    }
    for &idx in &order {
        if let Some(br) = repos[idx]
            .branches
            .iter()
            .find(|b| branch_matches_tag(&b.name, tag))
            .cloned()
        {
            let unmerged = repos[idx].is_unmerged(&br.head);
            return Some(Origin {
                kind,
                tag: Some(tag.to_owned()),
                worktree: None,
                branch: Some(br.name),
                repo: Some(repos[idx].name),
                unmerged,
            });
        }
    }
    None
}

fn resolve_origin(root: &Path, id: &str, path: &Path, repos: &mut [RepoIndex]) -> Origin {
    if path.starts_with(root.join("build")) {
        return Origin {
            kind: "build",
            tag: None,
            worktree: None,
            branch: None,
            repo: None,
            unmerged: None,
        };
    }

    if let Some(tag) = cache_tag(path) {
        let preferred = if id == "broadsword" {
            "Broadsword"
        } else {
            "Forge"
        };
        if let Some(origin) = resolve_tag_origin("cache", &tag, preferred, repos) {
            return origin;
        }
        return Origin {
            kind: "cache",
            tag: Some(tag),
            worktree: None,
            branch: None,
            repo: None,
            unmerged: None,
        };
    }

    let mut best: Option<(usize, usize, WorktreeInfo)> = None;
    for (idx, repo) in repos.iter().enumerate() {
        for wt in &repo.worktrees {
            if path.starts_with(&wt.path) {
                let depth = wt.path.components().count();
                if best.as_ref().is_none_or(|(_, d, _)| depth > *d) {
                    best = Some((idx, depth, wt.clone()));
                }
            }
        }
    }
    if let Some((idx, _, wt)) = best {
        let unmerged = wt
            .head
            .as_deref()
            .and_then(|sha| repos[idx].is_unmerged(sha));
        return Origin {
            kind: "worktree",
            tag: None,
            worktree: Some(wt.name),
            branch: wt.branch,
            repo: Some(repos[idx].name),
            unmerged,
        };
    }

    Origin {
        kind: "worktree",
        tag: None,
        worktree: None,
        branch: None,
        repo: None,
        unmerged: None,
    }
}

// Inventory only. Deliberately separate from the runnable command allow-list.
pub(crate) fn other_targets_with_repos(root: &Path, repos: &mut [RepoIndex]) -> J {
    let dirs = search(root);
    let targets = [
        (
            "broadsword-game",
            "Not wired yet · targets Linux SDL3 windowing (FORGE_SDL3_DIR) and headless --smoke-frames (Linux launch unverified).",
        ),
        (
            "habit-player",
            "Not wired yet · needs a verified portable Habit package.",
        ),
        (
            "studio_render",
            "Not wired yet · needs a reference scene and a render destination.",
        ),
        (
            "plugin_host",
            "Not wired yet · needs a trusted compatible plugin.",
        ),
        (
            "replay_probe",
            "Not wired yet · needs a physics scene and binary frame decoder.",
        ),
        (
            "crash-shell",
            "Not wired yet · needs an interactive shell session.",
        ),
        ("crash-sim", "Not wired yet · needs a simulation scenario."),
        ("sim-studio", "Not wired yet · needs a Studio scenario."),
        ("soft_body_sim", "Not wired yet · needs simulation inputs."),
        (
            "character_assets",
            "Not wired yet · needs character source and output paths.",
        ),
        (
            "author_character_textures",
            "Not wired yet · needs character assets and texture output paths.",
        ),
    ];
    J::Arr(
        targets
            .into_iter()
            .map(|(id, reason)| {
                let (path, problem) = locate(&dirs, id);
                let origin = path
                    .as_deref()
                    .map(|p| resolve_origin(root, id, p, repos).to_json())
                    .unwrap_or(J::Null);
                object! {
                    "id":s(id), "reason":s(problem.unwrap_or(reason)),
                    "path":path.as_ref().map(|p|s(p.display())).unwrap_or(J::Null),
                    "time":path.as_deref().map(mtime).unwrap_or(J::Null),
                    "origin":origin
                }
            })
            .collect(),
    )
}

pub(crate) fn catalog_with_repos(root: &Path, repos: &mut [RepoIndex]) -> J {
    let dirs = search(root);
    J::Arr(
        IDS.iter()
            .filter_map(|id| {
                let a = detect(root, &dirs, id)?;
                let origin = a
                    .path
                    .as_deref()
                    .map(|p| resolve_origin(root, id, p, repos).to_json())
                    .unwrap_or(J::Null);
                Some(object! {
                    "id":s(id), "args":s(a.demo.args.join(" ")), "cwd":s(a.demo.dir.display()),
                    "input":a.demo.input.map(s).unwrap_or(J::Null),
                    "path":a.path.as_ref().map(|p| s(p.display())).unwrap_or(J::Null),
                    "time":a.path.as_ref().map(|p|mtime(p)).unwrap_or(J::Null),
                    "stamp":s(a.stamp), "problem":a.problem.map(s).unwrap_or(J::Null),
                    "origin":origin
                })
            })
            .collect(),
    )
}

pub fn launch(root: &Path, id: &str, stamp: &str) -> Result<J, &'static str> {
    let a = detect(root, &search(root), id).ok_or("Unknown demo")?;
    if a.problem.is_some() || a.stamp.is_empty() || a.stamp != stamp {
        return Err("Build unavailable or changed. Refresh and check the selected path.");
    }
    let path = a.path.ok_or("Missing binary")?;
    let mut repos = load_repos(root);
    let origin = resolve_origin(root, id, &path, &mut repos);
    let mut command = Command::new(path);
    command.current_dir(a.demo.dir).args(a.demo.args);
    let start = Instant::now();
    let output = run(&mut command, 60, 32768, a.demo.input);
    let (code, text) = match output {
        Ok(o) => (
            o.code
                .map(|code| J::Num(code.to_string()))
                .unwrap_or(J::Null),
            format!("{}\n{}", o.stdout, o.stderr),
        ),
        Err(e) => (J::Null, e.to_string()),
    };
    Ok(
        object! {"exit":code,"output":s(broadsword::scrub::redact_patterns(text.trim())),
        "ms":n(start.elapsed().as_millis() as u64),"time":n(now()),"origin":origin.to_json()},
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn allow_list_is_exact() {
        let root = Path::new(".");
        for id in [
            "../broadsword",
            "sprint; echo",
            "pass --help",
            "/bin/sh",
            "",
            "build",
            "broadsword-ui",
        ] {
            assert!(demo(root, id).is_none());
        }
        for id in IDS {
            assert!(demo(root, id).is_some());
        }
        for id in [
            "broadsword-game",
            "plugin_host",
            "studio_render",
            "habit-player",
        ] {
            assert!(demo(root, id).is_none());
        }
        assert_eq!(demo(root, "broadsword").unwrap().args, ["status"]);
        assert_eq!(demo(root, "broadsword-studio").unwrap().input, Some(STUDIO));
    }

    #[test]
    fn rejects_missing_windows_and_non_executables() {
        let dir = std::env::temp_dir().join(token().unwrap());
        fs::create_dir(&dir).unwrap();
        let check = || detect(&dir, std::slice::from_ref(&dir), "broadsword").unwrap();
        assert!(check().path.is_none());
        fs::write(dir.join("broadsword.exe"), b"MZ").unwrap();
        assert!(check().problem.is_some());
        assert!(check().path.unwrap().ends_with("broadsword.exe"));
        fs::write(dir.join("broadsword"), b"invalid").unwrap();
        assert!(check().problem.is_some());
        #[cfg(target_os = "linux")]
        {
            use std::os::unix::fs::{symlink, PermissionsExt};
            let path = dir.join("broadsword");
            fs::set_permissions(&path, fs::Permissions::from_mode(0o755)).unwrap();
            assert!(!executable(&path));
            fs::copy(std::env::current_exe().unwrap(), &path).unwrap();
            assert!(check().problem.is_none());
            symlink(&path, dir.join("heat")).unwrap();
            assert!(!executable(&dir.join("heat")));
            assert!(launch(&dir, "broadsword", "stale").is_err());
        }
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn parse_worktrees_and_cache_tag_extraction() {
        let raw = "worktree /repo\0HEAD aaaaaaa\0branch refs/heads/main\0\0\
                   worktree /repo/worktrees/W5O\0HEAD bbbbbbb\0branch refs/heads/linux/neon/W5O-f\0\0\
                   worktree /repo/worktrees/INT3\0HEAD ccccccc\0detached\0\0";
        let wts = parse_worktrees(raw);
        assert_eq!(wts.len(), 3);
        assert_eq!(wts[1].name, "W5O");
        assert_eq!(wts[1].branch.as_deref(), Some("linux/neon/W5O-f"));
        assert_eq!(wts[2].name, "INT3");
        assert_eq!(wts[2].branch, None);

        assert_eq!(
            cache_tag(Path::new(
                "/home/u/.cache/bs-target-W5O/debug/broadsword-studio"
            ))
            .as_deref(),
            Some("W5O")
        );
        assert_eq!(cache_tag(Path::new("/repo/build/release/broadsword")), None);
        assert!(branch_matches_tag("linux/neon/W5O-f", "W5O"));
        assert!(branch_matches_tag("linux/astra/W5L2-r", "W5L2"));
        assert!(branch_matches_tag("linux/astra/AS-M-r", "AS-M-root"));
        assert!(!branch_matches_tag("linux/neon/W5O-f", "W5"));
    }

    #[test]
    fn origin_resolves_build_cache_worktree_and_unmerged_status() {
        let base = std::env::temp_dir().join(format!("bs-ui-origin-{}", token().unwrap()));
        let repo_dir = base.join("repo");
        let wt_merged = base.join("worktrees/W5L2");
        let wt_unmerged = base.join("worktrees/W5S");
        fs::create_dir_all(&repo_dir).unwrap();
        fs::create_dir_all(base.join("worktrees")).unwrap();

        let git_ok = |dir: &Path, args: &[&str]| {
            let status = Command::new("git")
                .current_dir(dir)
                .args([
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.com",
                    "-c",
                    "commit.gpgsign=false",
                ])
                .args(args)
                .status()
                .unwrap();
            assert!(
                status.success(),
                "git {:?} failed in {}",
                args,
                dir.display()
            );
        };

        git_ok(&repo_dir, &["init", "-b", "main"]);
        fs::write(repo_dir.join("README.md"), "base\n").unwrap();
        git_ok(&repo_dir, &["add", "README.md"]);
        git_ok(&repo_dir, &["commit", "-m", "initial"]);

        // Simulate origin/main at the initial commit.
        let main_sha = git_stdout(&repo_dir, &["rev-parse", "HEAD"])
            .unwrap()
            .trim()
            .to_owned();
        git_ok(
            &repo_dir,
            &["update-ref", "refs/remotes/origin/main", &main_sha],
        );

        // Merged worktree at origin/main.
        git_ok(
            &repo_dir,
            &[
                "worktree",
                "add",
                "-b",
                "linux/astra/W5L2-r",
                wt_merged.to_str().unwrap(),
                "main",
            ],
        );
        // Unmerged worktree with an extra commit ahead of origin/main.
        git_ok(
            &repo_dir,
            &[
                "worktree",
                "add",
                "-b",
                "linux/neon/W5S-r",
                wt_unmerged.to_str().unwrap(),
                "main",
            ],
        );
        fs::write(wt_unmerged.join("change.txt"), "unmerged\n").unwrap();
        git_ok(&wt_unmerged, &["add", "change.txt"]);
        git_ok(&wt_unmerged, &["commit", "-m", "unmerged work"]);

        let mut repos = vec![RepoIndex::load("Broadsword", repo_dir.clone()).unwrap()];

        // 1. Binary in root/build/ -> kind "build", unmerged is None (unchecked).
        let from_build = resolve_origin(
            &repo_dir,
            "broadsword",
            &repo_dir.join("build/release/broadsword"),
            &mut repos,
        );
        assert_eq!(from_build.kind, "build");
        assert_eq!(from_build.unmerged, None);

        // 2. Agent cache matching unmerged worktree -> shows branch + worktree + unmerged=true.
        let from_unmerged_cache = resolve_origin(
            &repo_dir,
            "broadsword",
            &base.join(".cache/bs-target-W5S/debug/broadsword"),
            &mut repos,
        );
        assert_eq!(from_unmerged_cache.kind, "cache");
        assert_eq!(from_unmerged_cache.worktree.as_deref(), Some("W5S"));
        assert_eq!(
            from_unmerged_cache.branch.as_deref(),
            Some("linux/neon/W5S-r")
        );
        assert_eq!(from_unmerged_cache.unmerged, Some(true));

        // 3. Agent cache matching merged worktree -> unmerged=false.
        let from_merged_cache = resolve_origin(
            &repo_dir,
            "broadsword",
            &base.join(".cache/bs-target-W5L2/debug/broadsword"),
            &mut repos,
        );
        assert_eq!(from_merged_cache.kind, "cache");
        assert_eq!(from_merged_cache.worktree.as_deref(), Some("W5L2"));
        assert_eq!(
            from_merged_cache.branch.as_deref(),
            Some("linux/astra/W5L2-r")
        );
        assert_eq!(from_merged_cache.unmerged, Some(false));

        // 4. Binary directly inside unmerged worktree -> kind "worktree", unmerged=true.
        let wt_unmerged_canon = repos[0]
            .worktrees
            .iter()
            .find(|w| w.name == "W5S")
            .unwrap()
            .path
            .clone();
        let from_wt = resolve_origin(
            &repo_dir,
            "broadsword",
            &wt_unmerged_canon.join("target/debug/broadsword"),
            &mut repos,
        );
        assert_eq!(from_wt.kind, "worktree");
        assert_eq!(from_wt.worktree.as_deref(), Some("W5S"));
        assert_eq!(from_wt.branch.as_deref(), Some("linux/neon/W5S-r"));
        assert_eq!(from_wt.unmerged, Some(true));

        // 5. Unknown agent cache -> tag preserved, unmerged=None.
        let from_unknown = resolve_origin(
            &repo_dir,
            "broadsword",
            &base.join(".cache/bs-target-ORPHAN/debug/broadsword"),
            &mut repos,
        );
        assert_eq!(from_unknown.kind, "cache");
        assert_eq!(from_unknown.tag.as_deref(), Some("ORPHAN"));
        assert_eq!(from_unknown.branch, None);
        assert_eq!(from_unknown.unmerged, None);

        // 6. Without origin/main ref, unmerged status is unknown (None).
        git_ok(&repo_dir, &["update-ref", "-d", "refs/remotes/origin/main"]);
        let mut repos_no_origin = vec![RepoIndex::load("Broadsword", repo_dir.clone()).unwrap()];
        let no_origin = resolve_origin(
            &repo_dir,
            "broadsword",
            &base.join(".cache/bs-target-W5S/debug/broadsword"),
            &mut repos_no_origin,
        );
        assert_eq!(no_origin.branch.as_deref(), Some("linux/neon/W5S-r"));
        assert_eq!(no_origin.unmerged, None);

        // 7. Evidence job tag origin resolves unmerged vs merged worktree status.
        let ev_unmerged = resolve_tag_origin("evidence", "W5S", "Broadsword", &mut repos).unwrap();
        assert_eq!(ev_unmerged.kind, "evidence");
        assert_eq!(ev_unmerged.branch.as_deref(), Some("linux/neon/W5S-r"));
        assert_eq!(ev_unmerged.unmerged, Some(true));
        let ev_merged = resolve_tag_origin("evidence", "W5L2", "Broadsword", &mut repos).unwrap();
        assert_eq!(ev_merged.unmerged, Some(false));

        fs::remove_dir_all(&base).unwrap();
    }

    #[test]
    fn linux_studio_and_game_wording_is_not_win32_only() {
        let dir = std::env::temp_dir().join(format!("bs-ui-labels-{}", token().unwrap()));
        fs::create_dir_all(dir.join("build/bin")).unwrap();
        let dir = dir.canonicalize().unwrap_or(dir);
        #[cfg(target_os = "linux")]
        {
            use std::os::unix::fs::PermissionsExt;
            let bin_dir = dir.join("build/bin");
            let machine: u8 = match std::env::consts::ARCH {
                "x86_64" => 62,
                "aarch64" => 183,
                other => panic!("unsupported Linux test arch: {other}"),
            };
            let mut elf_stub = [0u8; 20];
            elf_stub[..7].copy_from_slice(b"\x7fELF\x02\x01\x01");
            elf_stub[16] = 3; // ET_DYN
            elf_stub[18] = machine;
            let game_bin = bin_dir.join("broadsword-game");
            fs::write(&game_bin, elf_stub).unwrap();
            fs::set_permissions(&game_bin, fs::Permissions::from_mode(0o755)).unwrap();

            let mut repos = Vec::new();
            let other = other_targets_with_repos(&dir, &mut repos);
            let J::Arr(items) = other else {
                panic!("expected JSON array from other_targets_with_repos");
            };
            let game = items
                .iter()
                .find(|item| field(item, "id") == "broadsword-game")
                .expect("broadsword-game entry present");
            assert!(
                field(game, "path").ends_with("broadsword-game"),
                "expected locate() to accept minimal ELF placeholder"
            );
            let reason = field(game, "reason");
            assert!(
                !reason.contains("No Linux build found") && !reason.contains("Check file owner"),
                "placeholder failed locate() validation: {reason}"
            );
            assert!(
                !reason.to_ascii_lowercase().contains("win32"),
                "broadsword-game reason still claims Win32-only: {reason}"
            );
            assert!(
                reason.contains("SDL3")
                    && reason.contains("FORGE_SDL3_DIR")
                    && reason.contains("--smoke-frames")
                    && reason.contains("unverified"),
                "broadsword-game reason should describe Linux SDL3/headless flags honestly: {reason}"
            );
        }
        let ui_js = include_str!("../assets/ui.js");
        let demos_section = ui_js
            .split_once("const demos = {")
            .expect("ui.js contains demos table")
            .1;
        let studio_entry = demos_section
            .split_once("\"broadsword-studio\": [")
            .expect("demos contains broadsword-studio")
            .1
            .split_once("],")
            .expect("broadsword-studio entry terminates")
            .0;
        let studio_lower = studio_entry.to_ascii_lowercase();
        assert!(
            !studio_lower.contains("win32"),
            "ui.js Studio description still mentions Win32: {studio_entry}"
        );
        assert!(
            !studio_lower.contains("launch directly"),
            "ui.js Studio description still implies Try-it launches a window directly: {studio_entry}"
        );
        assert!(
            !studio_lower.contains("vulkan gpu viewport"),
            "ui.js Studio description still assumes Vulkan GPU hardware: {studio_entry}"
        );
        assert!(
            studio_lower.contains("headless")
                && studio_lower.contains("command line")
                && studio_entry.contains("SDL3")
                && studio_entry.contains("FORGE_SDL3_DIR"),
            "ui.js Studio description should state headless Try-it and CLI SDL3 launch: {studio_entry}"
        );
        fs::remove_dir_all(&dir).unwrap();
    }
}
