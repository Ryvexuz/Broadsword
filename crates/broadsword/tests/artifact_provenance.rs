//! End-to-end regression tests for Section 3: artifact provenance inspection,
//! contamination detection when raw `cargo` bypasses `broadsword.exe`, selective
//! `cargo clean -p` recovery without wiping unrelated cached crates, fail-loudly
//! on persistent contamination, and worktree remove/prune build-state cleanup.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, SystemTime};

mod support;
use support::{bin, SandboxPermit};

static COUNTER: AtomicUsize = AtomicUsize::new(0);

struct Out {
    code: i32,
    stdout: String,
    stderr: String,
}

fn git(dir: &Path, args: &[&str]) -> String {
    let o = Command::new("git")
        .args(args)
        .current_dir(dir)
        .env("GIT_AUTHOR_NAME", "t")
        .env("GIT_AUTHOR_EMAIL", "t@localhost")
        .env("GIT_COMMITTER_NAME", "t")
        .env("GIT_COMMITTER_EMAIL", "t@localhost")
        .stdin(Stdio::null())
        .output()
        .unwrap();
    assert!(
        o.status.success(),
        "git {args:?} in {} failed:\n{}",
        dir.display(),
        String::from_utf8_lossy(&o.stderr)
    );
    String::from_utf8_lossy(&o.stdout).trim().to_string()
}

struct SandboxRoot {
    _permit: SandboxPermit,
    dir: PathBuf,
}

impl SandboxRoot {
    fn new(name: &str) -> Self {
        let permit = SandboxPermit::acquire();
        let n = COUNTER.fetch_add(1, Ordering::SeqCst);
        let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../scratch")
            .join(format!("prov-{name}-{}-{n}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("scratch")).unwrap();
        let dir = fs::canonicalize(&dir).unwrap();
        let dir = PathBuf::from(dir.to_string_lossy().trim_start_matches(r"\\?\"));

        // Primary project `proj` (package `provprobe`) with a test asserting env!("CARGO_MANIFEST_DIR")
        let proj = dir.join("projects/proj");
        fs::create_dir_all(proj.join("src")).unwrap();
        fs::create_dir_all(proj.join("tests")).unwrap();
        fs::write(
            proj.join("Cargo.toml"),
            "[package]\nname = \"provprobe\"\nversion = \"0.1.0\"\nedition = \"2021\"\n\n[workspace]\n",
        )
        .unwrap();
        fs::write(proj.join(".gitignore"), "target\n").unwrap();
        fs::write(
            proj.join("src/lib.rs"),
            "pub fn manifest_dir() -> &'static str {\n    env!(\"CARGO_MANIFEST_DIR\")\n}\n",
        )
        .unwrap();
        fs::write(
            proj.join("src/main.rs"),
            "fn main() {\n    println!(\"{}\", provprobe::manifest_dir());\n}\n",
        )
        .unwrap();
        fs::write(
            proj.join("tests/manifest_dir.rs"),
            "#[test]\nfn compiled_manifest_dir_matches_runtime_checkout() {\n    let compiled = std::path::Path::new(env!(\"CARGO_MANIFEST_DIR\"))\n        .canonicalize()\n        .expect(\"compiled CARGO_MANIFEST_DIR must exist\");\n    let runtime = std::env::current_dir()\n        .unwrap()\n        .canonicalize()\n        .unwrap();\n    assert_eq!(\n        compiled, runtime,\n        \"contaminated artifact: compiled in {} but tested in {}\",\n        compiled.display(),\n        runtime.display()\n    );\n}\n",
        )
        .unwrap();
        let lock_gen = Command::new(std::env::var("CARGO").unwrap_or_else(|_| "cargo".into()))
            .args(["generate-lockfile", "--offline"])
            .current_dir(&proj)
            .stdin(Stdio::null())
            .output()
            .unwrap();
        assert!(
            lock_gen.status.success(),
            "cargo generate-lockfile failed: {}",
            String::from_utf8_lossy(&lock_gen.stderr)
        );
        git(&proj, &["init", "-q", "-b", "main"]);
        git(&proj, &["config", "core.autocrlf", "false"]);
        git(&proj, &["add", "."]);
        git(&proj, &["commit", "-q", "-m", "init provprobe"]);

        // Second independent crate `cached_dep` acting as cached-dependency preservation check
        let cached = dir.join("projects/cached_dep");
        fs::create_dir_all(cached.join("src")).unwrap();
        fs::write(
            cached.join("Cargo.toml"),
            "[package]\nname = \"cached_dep\"\nversion = \"0.1.0\"\nedition = \"2021\"\n\n[workspace]\n",
        )
        .unwrap();
        fs::write(cached.join("src/lib.rs"), "pub fn value() -> u32 { 42 }\n").unwrap();
        fs::write(
            cached.join("src/main.rs"),
            "fn main() { println!(\"{}\", cached_dep::value()); }\n",
        )
        .unwrap();

        let toml = support::config(&[("build_lock_wait_seconds", "60")]);
        fs::write(dir.join("broadsword.toml"), toml).unwrap();
        Self {
            _permit: permit,
            dir,
        }
    }

    fn cmd(&self, args: &[&str]) -> Command {
        // These regressions deliberately exercise two checkouts sharing a target.
        let mut c = Command::new(bin());
        c.env("CARGO_TARGET_DIR", self.dir.join("build"))
            .args(args)
            .current_dir(&self.dir)
            .env_remove("BROADSWORD_INTERNAL_TEST_BUILD_SYNC_GATE_FILE")
            .env_remove("BROADSWORD_RUN_HOLDS_BUILD_LOCK")
            .stdin(Stdio::null());
        c
    }

    fn run(&self, args: &[&str]) -> Out {
        let o = self.cmd(args).output().unwrap();
        Out {
            code: o.status.code().unwrap(),
            stdout: String::from_utf8_lossy(&o.stdout).into_owned(),
            stderr: String::from_utf8_lossy(&o.stderr).into_owned(),
        }
    }

    fn ok(&self, args: &[&str]) -> Out {
        let o = self.run(args);
        assert_eq!(
            o.code, 0,
            "{args:?} failed:\nstdout:\n{}\nstderr:\n{}",
            o.stdout, o.stderr
        );
        o
    }

    fn build_dir(&self) -> PathBuf {
        self.dir.join("build")
    }

    fn proj_dir(&self) -> PathBuf {
        self.dir.join("projects/proj")
    }
}

impl Drop for SandboxRoot {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

fn snapshot_pkg_files(build_dir: &Path, pkg: &str) -> Vec<(PathBuf, u64, SystemTime)> {
    let mut out = Vec::new();
    let debug = build_dir.join("debug");
    let exe = debug.join(format!("{pkg}{}", std::env::consts::EXE_SUFFIX));
    if exe.is_file() {
        let md = fs::metadata(&exe).unwrap();
        out.push((exe, md.len(), md.modified().unwrap()));
    }
    let pkg_build = debug.join("build").join(pkg);
    if let Ok(rd) = fs::read_dir(&pkg_build) {
        for unit in rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()) {
            if let Ok(out_rd) = fs::read_dir(unit.join("out")) {
                for entry in out_rd.flatten() {
                    let p = entry.path();
                    if p.is_file() {
                        let md = fs::metadata(&p).unwrap();
                        out.push((p, md.len(), md.modified().unwrap()));
                    }
                }
            }
        }
    }
    out.sort_by(|a, b| a.0.cmp(&b.0));
    out
}

fn run_raw_cargo_test_no_run(worktree: &Path, build_dir: &Path) {
    let o = Command::new(std::env::var("CARGO").unwrap_or_else(|_| "cargo".into()))
        .args(["test", "--no-run", "--offline"])
        .current_dir(worktree)
        .env("CARGO_TARGET_DIR", build_dir)
        .env("CARGO_BUILD_JOBS", "4")
        .stdin(Stdio::null())
        .output()
        .unwrap();
    assert!(
        o.status.success(),
        "raw cargo test --no-run in {} failed:\nstdout:\n{}\nstderr:\n{}",
        worktree.display(),
        String::from_utf8_lossy(&o.stdout),
        String::from_utf8_lossy(&o.stderr)
    );
}

fn bump_mtime(path: &Path) {
    let text = fs::read_to_string(path).unwrap();
    std::thread::sleep(Duration::from_millis(50));
    fs::write(path, format!("{text}// touched\n")).unwrap();
}

#[test]
fn raw_cargo_worktree_contamination_is_detected_selectively_cleaned_and_rebuilt() {
    let r = SandboxRoot::new("raw-wt");

    // 1. Prime the sandbox shared build_dir with both `cached_dep` and primary `proj`.
    r.ok(&["build", "cached_dep"]);
    r.ok(&["build", "proj"]);
    let cached_before = snapshot_pkg_files(&r.build_dir(), "cached_dep");
    assert!(
        !cached_before.is_empty(),
        "cached_dep must have compiled artifacts in sandbox build_dir"
    );
    assert_eq!(
        fs::read_to_string(r.dir.join("state/build-sources/provprobe"))
            .unwrap()
            .trim(),
        "projects/proj"
    );

    // 2. Create a temporary git worktree, compile RAW `cargo test --no-run` directly inside it
    //    into the sandbox's shared build_dir (bypassing broadsword.exe so notes stay stale!),
    //    then delete the worktree completely.
    let wt = r.dir.join("worktrees/proj/wt-raw");
    fs::create_dir_all(wt.parent().unwrap()).unwrap();
    git(
        &r.proj_dir(),
        &[
            "worktree",
            "add",
            "-q",
            "-b",
            "wt-raw",
            &wt.to_string_lossy(),
        ],
    );
    bump_mtime(&wt.join("src/lib.rs"));
    run_raw_cargo_test_no_run(&wt, &r.build_dir());

    // Notes were bypassed by raw cargo and still claim projects/proj!
    assert_eq!(
        fs::read_to_string(r.dir.join("state/build-sources/provprobe"))
            .unwrap()
            .trim(),
        "projects/proj"
    );

    git(
        &r.proj_dir(),
        &["worktree", "remove", "--force", &wt.to_string_lossy()],
    );
    git(&r.proj_dir(), &["worktree", "prune"]);
    assert!(
        !wt.exists(),
        "temporary worktree must be deleted before broadsword test"
    );

    // 3. Run `broadsword test proj` from primary checkout:
    //    must detect the foreign path baked into the artifact, selectively clean `-p provprobe`
    //    without wiping `cached_dep`, rebuild cleanly, and pass!
    let o = r.ok(&["test", "proj"]);
    let combined = format!("{}\n{}", o.stdout, o.stderr);
    assert!(
        combined.contains("cleaned `provprobe`") && combined.contains("artifact provenance"),
        "expected automatic contamination detection & selective clean in output:\n{combined}"
    );
    assert!(
        o.stdout.contains("test: ok") && o.stdout.contains("1 passed, 0 failed"),
        "expected green test pass:\n{}",
        o.stdout
    );

    let cached_after = snapshot_pkg_files(&r.build_dir(), "cached_dep");
    assert_eq!(
        cached_after, cached_before,
        "selective cleanup must preserve all unrelated cached crates in build_dir"
    );
}

#[test]
fn raw_cargo_arbitrary_deleted_worktree_contamination_is_detected_and_cleaned() {
    let r = SandboxRoot::new("raw-arb");
    r.ok(&["build", "cached_dep"]);
    r.ok(&["build", "proj"]);
    let cached_before = snapshot_pkg_files(&r.build_dir(), "cached_dep");

    // Temporary git worktree outside `worktrees_dir` (inside sandbox root)
    let wt = r.dir.join("temp-git-wt");
    git(
        &r.proj_dir(),
        &[
            "worktree",
            "add",
            "-q",
            "-b",
            "wt-arb",
            &wt.to_string_lossy(),
        ],
    );
    bump_mtime(&wt.join("src/lib.rs"));
    run_raw_cargo_test_no_run(&wt, &r.build_dir());
    git(
        &r.proj_dir(),
        &["worktree", "remove", "--force", &wt.to_string_lossy()],
    );
    assert!(!wt.exists());

    let o = r.ok(&["test", "proj"]);
    assert!(o.stdout.contains("cleaned `provprobe`"), "{}", o.stdout);
    assert!(o.stdout.contains("test: ok"), "{}", o.stdout);
    assert_eq!(
        snapshot_pkg_files(&r.build_dir(), "cached_dep"),
        cached_before
    );
}

#[cfg(windows)]
#[test]
fn teststep_recovers_once_and_fails_loudly_if_contamination_persists() {
    let r = SandboxRoot::new("teststep-gate");
    // Pre-build a contaminated copy of `proj` in a worktree, save its test exe, then clean it.
    let wt = r.dir.join("worktrees/proj/wt-plant");
    fs::create_dir_all(wt.parent().unwrap()).unwrap();
    git(
        &r.proj_dir(),
        &[
            "worktree",
            "add",
            "-q",
            "-b",
            "wt-plant",
            &wt.to_string_lossy(),
        ],
    );
    run_raw_cargo_test_no_run(&wt, &r.build_dir());
    let mut contaminated_exe = None;
    if let Ok(rd) = fs::read_dir(r.build_dir().join("debug/build/provprobe")) {
        for unit in rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()) {
            if let Ok(out_rd) = fs::read_dir(unit.join("out")) {
                for f in out_rd.flatten().map(|e| e.path()) {
                    if f.extension().and_then(|e| e.to_str()) == Some("exe")
                        && f.file_name()
                            .and_then(|n| n.to_str())
                            .is_some_and(|n| n.starts_with("manifest_dir-"))
                    {
                        contaminated_exe = Some(f);
                    }
                }
            }
        }
    }
    let src_bad = contaminated_exe.expect("expected manifest_dir test exe");
    let saved_bad = r.dir.join("scratch").join("bad_manifest_dir.exe");
    fs::copy(&src_bad, &saved_bad).unwrap();
    git(
        &r.proj_dir(),
        &["worktree", "remove", "--force", &wt.to_string_lossy()],
    );
    // Clean `provprobe` so `prepare` sees no contamination before `teststep` runs.
    let _ = Command::new("cargo")
        .args(["clean", "-p", "provprobe", "--offline"])
        .current_dir(r.proj_dir())
        .env("CARGO_TARGET_DIR", r.build_dir())
        .output()
        .unwrap();

    // Fake cargo wrapper: on `test --no-run`, always builds, then if marker does not exist yet
    // creates the marker and overwrites the compiled manifest_dir test exe with `saved_bad`
    // (simulating stale/race contamination seen only in `teststep.rs`), allowing the second
    // `--no-run` (rebuild) to succeed cleanly!
    let prov_build = r.build_dir().join("debug").join("build").join("provprobe");
    let marker = r.dir.join("scratch").join("poisoned-once.flag");
    let wrapper = r.dir.join("scratch").join("cargo_poison_once.cmd");
    let script = format!(
        "@echo off\r\ncargo %*\r\nif errorlevel 1 exit /b 1\r\nif not \"%1\"==\"test\" exit /b 0\r\nif not exist \"{prov_build}\" exit /b 0\r\nif not exist \"{marker}\" (\r\n  echo poisoned>\"{marker}\"\r\n  for /r \"{prov_build}\" %%F in (manifest_dir-*.exe) do copy /Y \"{bad}\" \"%%F\" >nul\r\n)\r\nexit /b 0\r\n",
        marker = marker.display(),
        prov_build = prov_build.display(),
        bad = saved_bad.display(),
    );
    fs::write(&wrapper, script).unwrap();

    let o = r
        .cmd(&["test", "proj"])
        .env("CARGO", &wrapper)
        .output()
        .unwrap();
    let stdout = String::from_utf8_lossy(&o.stdout);
    let stderr = String::from_utf8_lossy(&o.stderr);
    assert_eq!(
        o.status.code(),
        Some(0),
        "teststep should recover via selective clean + rebuild:\nstdout:\n{stdout}\nstderr:\n{stderr}"
    );
    assert!(
        stderr.contains("artifact provenance mismatch for `provprobe`")
            && stderr.contains("running selective `cargo clean -p provprobe`"),
        "expected teststep provenance diagnostic:\n{stderr}"
    );
    assert!(stdout.contains("test: ok"), "{stdout}");

    // Now test persistent contamination: wrapper ALWAYS overwrites with `saved_bad`, so rebuild still fails provenance check!
    let always_wrapper = r.dir.join("scratch").join("cargo_poison_always.cmd");
    let always_script = format!(
        "@echo off\r\ncargo %*\r\nif errorlevel 1 exit /b 1\r\nif not \"%1\"==\"test\" exit /b 0\r\nif not exist \"{prov_build}\" exit /b 0\r\nfor /r \"{prov_build}\" %%F in (manifest_dir-*.exe) do copy /Y \"{bad}\" \"%%F\" >nul\r\nexit /b 0\r\n",
        prov_build = prov_build.display(),
        bad = saved_bad.display(),
    );
    fs::write(&always_wrapper, always_script).unwrap();

    let o = r
        .cmd(&["test", "proj"])
        .env("CARGO", &always_wrapper)
        .output()
        .unwrap();
    let stderr = String::from_utf8_lossy(&o.stderr);
    assert_ne!(
        o.status.code(),
        Some(0),
        "persistent contamination must fail loudly"
    );
    assert!(
        stderr.contains("contamination persisted after selective `cargo clean -p` and rebuild"),
        "expected loud fail message:\n{stderr}"
    );
}

/// The extension-less ELF test executables `manifest_dir-<hash>` under `<build>/debug/build/provprobe/<unit>/out/`
/// (Cargo's unit output layout; the `.d` dep-info files beside them are skipped).
#[cfg(unix)]
fn unix_manifest_dir_test_exes(build_dir: &Path) -> Vec<PathBuf> {
    let mut out = Vec::new();
    if let Ok(rd) = fs::read_dir(build_dir.join("debug/build/provprobe")) {
        for unit in rd.flatten().map(|e| e.path()).filter(|p| p.is_dir()) {
            if let Ok(out_rd) = fs::read_dir(unit.join("out")) {
                for f in out_rd.flatten().map(|e| e.path()) {
                    if f.is_file()
                        && f.extension().is_none()
                        && f.file_name()
                            .and_then(|n| n.to_str())
                            .is_some_and(|n| n.starts_with("manifest_dir-"))
                    {
                        out.push(f);
                    }
                }
            }
        }
    }
    out.sort();
    out
}

/// An executable `/bin/sh` stand-in for `$CARGO`: runs the real cargo with all arguments, and after a successful
/// `cargo test ...` overwrites every compiled `manifest_dir-<hash>` test executable with `bad` (a copy built in a
/// foreign worktree). With `once_marker`, it poisons only the first `test` invocation (creating the marker), so the
/// teststep's rebuild after its selective clean comes out clean; without it, every `test` invocation is poisoned.
#[cfg(unix)]
fn write_unix_poisoning_cargo(
    wrapper: &Path,
    prov_build: &Path,
    bad: &Path,
    once_marker: Option<&Path>,
) {
    use std::os::unix::fs::PermissionsExt;
    fn q(p: &Path) -> String {
        format!("'{}'", p.to_string_lossy().replace('\'', r"'\''"))
    }
    let real_cargo = std::env::var("CARGO").unwrap_or_else(|_| "cargo".into());
    let poison = format!(
        "find {prov} -path '*/out/manifest_dir-*' -type f ! -name '*.*' -exec cp -f {bad} {{}} \\;\n",
        prov = q(prov_build),
        bad = q(bad),
    );
    let poison = match once_marker {
        Some(m) => format!(
            "if [ ! -e {m} ]; then\n  echo poisoned > {m}\n  {poison}fi\n",
            m = q(m)
        ),
        None => poison,
    };
    let script = format!(
        "#!/bin/sh\nPATH=\"$PATH:/usr/bin:/bin\"\n{real} \"$@\" || exit $?\n[ \"$1\" = test ] || exit 0\n[ -d {prov} ] || exit 0\n{poison}exit 0\n",
        real = q(Path::new(&real_cargo)),
        prov = q(prov_build),
    );
    fs::write(wrapper, script).unwrap();
    fs::set_permissions(wrapper, fs::Permissions::from_mode(0o755)).unwrap();
}

/// Linux counterpart of the Windows-only `teststep_recovers_once_and_fails_loudly_if_contamination_persists`: the
/// teststep's own provenance gate (`inspect_compiled_artifacts` on the ELF test executables cargo reports) must
/// detect a foreign-worktree artifact that appears only after `prepare`, selectively `cargo clean -p` and rebuild
/// once, pass when the rebuild is clean, and fail loudly when the rebuild is contaminated again.
#[cfg(unix)]
#[test]
fn teststep_recovers_once_and_fails_loudly_if_contamination_persists_unix() {
    let r = SandboxRoot::new("teststep-gate-unix");
    let real_cargo = std::env::var("CARGO").unwrap_or_else(|_| "cargo".into());

    // 1. Build `proj` raw from a worktree into the shared build folder, keep its manifest_dir test ELF, drop the worktree.
    let wt = r.dir.join("worktrees/proj/wt-plant");
    fs::create_dir_all(wt.parent().unwrap()).unwrap();
    git(
        &r.proj_dir(),
        &[
            "worktree",
            "add",
            "-q",
            "-b",
            "wt-plant",
            &wt.to_string_lossy(),
        ],
    );
    run_raw_cargo_test_no_run(&wt, &r.build_dir());
    let planted = unix_manifest_dir_test_exes(&r.build_dir());
    assert_eq!(
        planted.len(),
        1,
        "expected exactly one manifest_dir test ELF from the worktree build: {planted:?}"
    );
    let bad_bytes = fs::read(&planted[0]).unwrap();
    let wt_str = wt.to_string_lossy().into_owned();
    assert!(
        bad_bytes
            .windows(wt_str.len())
            .any(|w| w == wt_str.as_bytes()),
        "the planted ELF must embed the foreign worktree path {wt_str}"
    );
    let saved_bad = r.dir.join("scratch").join("bad_manifest_dir");
    fs::copy(&planted[0], &saved_bad).unwrap();
    git(
        &r.proj_dir(),
        &["worktree", "remove", "--force", &wt.to_string_lossy()],
    );
    assert!(!wt.exists());

    // 2. Clean `provprobe` so `prepare` sees no contamination before the teststep runs.
    let clean = Command::new(&real_cargo)
        .args(["clean", "-p", "provprobe", "--offline"])
        .current_dir(r.proj_dir())
        .env("CARGO_TARGET_DIR", r.build_dir())
        .stdin(Stdio::null())
        .output()
        .unwrap();
    assert!(
        clean.status.success(),
        "cargo clean -p provprobe failed: {}",
        String::from_utf8_lossy(&clean.stderr)
    );
    assert!(
        unix_manifest_dir_test_exes(&r.build_dir()).is_empty(),
        "cargo clean -p provprobe must remove the planted test ELF"
    );

    // 3. Contamination appears once, after the teststep's compile: one selective clean + rebuild recovers and the test passes.
    let prov_build = r.build_dir().join("debug").join("build").join("provprobe");
    let marker = r.dir.join("scratch").join("poisoned-once.flag");
    let once = r.dir.join("scratch").join("cargo_poison_once.sh");
    write_unix_poisoning_cargo(&once, &prov_build, &saved_bad, Some(&marker));
    let o = r
        .cmd(&["test", "proj"])
        .env("CARGO", &once)
        .output()
        .unwrap();
    let stdout = String::from_utf8_lossy(&o.stdout);
    let stderr = String::from_utf8_lossy(&o.stderr);
    assert!(
        marker.is_file(),
        "the wrapper must have poisoned the first compile:\nstdout:\n{stdout}\nstderr:\n{stderr}"
    );
    assert_eq!(
        o.status.code(),
        Some(0),
        "teststep should recover via selective clean + rebuild:\nstdout:\n{stdout}\nstderr:\n{stderr}"
    );
    assert!(
        stderr.contains("artifact provenance mismatch for `provprobe`")
            && stderr.contains("running selective `cargo clean -p provprobe`")
            && stderr.contains(&wt_str),
        "expected teststep provenance diagnostic naming the foreign worktree:\n{stderr}"
    );
    assert_eq!(
        stderr
            .matches("artifact provenance mismatch for `provprobe`")
            .count(),
        1,
        "the teststep must recover exactly once:\n{stderr}"
    );
    assert!(
        !stderr.contains("contamination persisted"),
        "a clean rebuild must not be reported as persistent:\n{stderr}"
    );
    assert!(
        stdout.contains("test: ok") && stdout.contains("1 passed, 0 failed"),
        "{stdout}"
    );
    let rebuilt = unix_manifest_dir_test_exes(&r.build_dir());
    assert!(
        !rebuilt.is_empty() && rebuilt.iter().all(|f| fs::read(f).unwrap() != bad_bytes),
        "the recovered build must not keep the planted ELF: {rebuilt:?}"
    );

    // 4. Contamination persists: every compile is poisoned, so the rebuild is still foreign and the step fails loudly.
    let always = r.dir.join("scratch").join("cargo_poison_always.sh");
    write_unix_poisoning_cargo(&always, &prov_build, &saved_bad, None);
    let o = r
        .cmd(&["test", "proj"])
        .env("CARGO", &always)
        .output()
        .unwrap();
    let stdout = String::from_utf8_lossy(&o.stdout);
    let stderr = String::from_utf8_lossy(&o.stderr);
    assert_ne!(
        o.status.code(),
        Some(0),
        "persistent contamination must fail loudly:\nstdout:\n{stdout}\nstderr:\n{stderr}"
    );
    assert!(
        stderr.contains("artifact provenance mismatch for `provprobe`")
            && stderr.contains("running selective `cargo clean -p provprobe`"),
        "the teststep must still attempt one selective recovery:\n{stderr}"
    );
    assert!(
        stderr.contains("contamination persisted after selective `cargo clean -p` and rebuild")
            && stderr.contains(&wt_str),
        "expected loud fail message naming the foreign worktree:\n{stderr}"
    );
    assert!(!stdout.contains("test: ok"), "{stdout}");
}

#[test]
fn worktree_remove_and_prune_invalidate_build_sources_and_clean_artifacts() {
    let r = SandboxRoot::new("wt-cleanup");
    r.ok(&["build", "cached_dep"]);
    let cached_before = snapshot_pkg_files(&r.build_dir(), "cached_dep");

    // 1. Worktree remove path: task runs `broadsword test`, fails/completes, then `worktree remove`
    let id1 = r
        .ok(&["task", "add", "proj", "--title", "wt1", "--claim", "src"])
        .stdout
        .trim()
        .to_string();
    r.ok(&["task", "start", &id1, "--owner", "coder", "--worktree"]);
    r.ok(&["test", "proj", "--task", &id1]);
    assert_eq!(
        fs::read_to_string(r.dir.join("state/build-sources/provprobe"))
            .unwrap()
            .trim(),
        format!("worktrees/proj/{id1}")
    );
    assert!(r.dir.join("state/build-sources/bin.provprobe").is_file());
    assert!(!snapshot_pkg_files(&r.build_dir(), "provprobe").is_empty());

    r.ok(&["task", "done", &id1]);
    assert!(
        !r.dir.join("state/build-sources/provprobe").exists(),
        "package note for removed worktree must be invalidated"
    );
    assert!(
        !r.dir.join("state/build-sources/bin.provprobe").exists(),
        "bin note for removed worktree must be invalidated"
    );
    assert!(
        snapshot_pkg_files(&r.build_dir(), "provprobe").is_empty(),
        "worktree build artifacts must be selectively cleaned"
    );
    assert_eq!(
        snapshot_pkg_files(&r.build_dir(), "cached_dep"),
        cached_before,
        "unrelated cached crate must remain intact"
    );

    // 2. Worktree prune path (even when worktree was deleted by hand and raw cargo bypassed notes!)
    let id2 = r
        .ok(&["task", "add", "proj", "--title", "wt2", "--claim", "tests"])
        .stdout
        .trim()
        .to_string();
    r.ok(&["task", "start", &id2, "--owner", "coder", "--worktree"]);
    r.ok(&["build", "proj"]); // notes say projects/proj
    let wt2 = r.dir.join("worktrees/proj").join(&id2);
    bump_mtime(&wt2.join("src/lib.rs"));
    run_raw_cargo_test_no_run(&wt2, &r.build_dir());
    r.ok(&["task", "fail", &id2]);
    fs::remove_dir_all(&wt2).unwrap();

    let o = r.ok(&["worktree", "prune"]);
    assert!(o.stdout.contains(&format!("removed {id2}")), "{}", o.stdout);
    assert!(
        snapshot_pkg_files(&r.build_dir(), "provprobe").is_empty(),
        "worktree prune must clean artifacts referencing the pruned worktree"
    );
    assert_eq!(
        snapshot_pkg_files(&r.build_dir(), "cached_dep"),
        cached_before
    );
}
