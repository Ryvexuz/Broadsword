//! A browser selects a catalog entry. It never supplies a path, program, flags or script.
use super::*;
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
fn executable(path: &Path) -> bool {
    use std::os::unix::fs::MetadataExt;
    let Ok(meta) = path.symlink_metadata() else {
        return false;
    };
    if !meta.is_file()
        || meta.mode() & 0o111 == 0
        || meta.mode() & 0o6002 != 0
        || !home().metadata().is_ok_and(|m| m.uid() == meta.uid())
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

// Inventory only. Deliberately separate from the runnable command allow-list.
pub fn other_targets(root: &Path) -> J {
    let dirs = search(root);
    let targets = [
        (
            "broadsword-game",
            "The campaign and frame smoke path require Win32 windowing.",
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
                object! {
                    "id":s(id), "reason":s(problem.unwrap_or(reason)),
                    "path":path.as_ref().map(|p|s(p.display())).unwrap_or(J::Null),
                    "time":path.as_deref().map(mtime).unwrap_or(J::Null)
                }
            })
            .collect(),
    )
}

pub fn catalog(root: &Path) -> J {
    let dirs = search(root);
    J::Arr(
        IDS.iter()
            .filter_map(|id| {
                let a = detect(root, &dirs, id)?;
                Some(object! {
                    "id":s(id), "args":s(a.demo.args.join(" ")), "cwd":s(a.demo.dir.display()),
                    "input":a.demo.input.map(s).unwrap_or(J::Null),
                    "path":a.path.as_ref().map(|p| s(p.display())).unwrap_or(J::Null),
                    "time":a.path.as_ref().map(|p|mtime(p)).unwrap_or(J::Null),
                    "stamp":s(a.stamp), "problem":a.problem.map(s).unwrap_or(J::Null)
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
        "ms":n(start.elapsed().as_millis() as u64),"time":n(now())},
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
}
