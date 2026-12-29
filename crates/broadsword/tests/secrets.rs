//! Secret files through the real binary: which names are secrets (`git::is_secret_path`: `.env`, `.envrc`, `.env.<name>`,
//! `.env-<name>`, `.env_<name>`),
//! and that a secret someone staged never becomes reachable from a `refs/broadsword/*` index ref. Each test makes a
//! throwaway Broadsword root under the repo's `scratch/` folder with a throwaway Git repo as its project; the secret files
//! are fake. Everything is deleted afterwards. Never touches the real repo, its `.env` or the crash sim.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Output, Stdio};
use std::time::{Duration, Instant};

mod support;
use support::bin;

use broadsword::sys;

fn text(b: &[u8]) -> String {
    String::from_utf8_lossy(b).into_owned()
}

fn git_out(dir: &Path, args: &[&str]) -> Output {
    Command::new("git")
        .args(args)
        .current_dir(dir)
        .env_remove("GIT_DIR")
        .env_remove("GIT_INDEX_FILE")
        .output()
        .expect("git must be installed")
}

fn git(dir: &Path, args: &[&str]) -> String {
    let out = git_out(dir, args);
    assert!(out.status.success(), "git {args:?}: {}", text(&out.stderr));
    text(&out.stdout).trim().to_string()
}

fn wait_until(what: &str, secs: u64, mut f: impl FnMut() -> bool) {
    let end = Instant::now() + Duration::from_secs(secs);
    while Instant::now() < end {
        if f() {
            return;
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    panic!("timed out waiting for {what}");
}

fn kill_hard(pid: u32) {
    // Kill only the job controller to leave a real orphan for recovery.
    let status = if cfg!(windows) {
        Command::new("taskkill")
            .args(["/PID", &pid.to_string(), "/F"])
            .status()
    } else {
        Command::new("kill")
            .args(["-KILL", &pid.to_string()])
            .status()
    }
    .unwrap();
    assert!(status.success(), "failed to kill {pid}: {status}");
    // SIGKILL is asynchronous on Unix: wait until the process transitions to Gone/Zombie
    // so a fast `broadsword recover` call right after never observes it mid-teardown.
    let end = Instant::now() + Duration::from_secs(10);
    while !matches!(sys::process_state(pid), sys::ProcState::Gone) && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(5));
    }
}

struct Root {
    dir: PathBuf,
    children: Vec<Child>,
}

impl Root {
    fn new(name: &str) -> Root {
        let scratch = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../scratch");
        let dir = scratch.join(format!("sec-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("scratch")).unwrap();
        fs::create_dir_all(dir.join("projects")).unwrap();
        let toml = support::config(&[]);
        fs::write(dir.join("broadsword.toml"), toml).unwrap();
        Root {
            dir,
            children: Vec::new(),
        }
    }

    fn project_dir(&self) -> PathBuf {
        self.dir.join("projects/p")
    }

    /// Project `p`: a tiny lib, `tracked.txt` = original, one commit. The secret names are ignored, the look-alikes are not.
    fn project(&self) -> PathBuf {
        let p = self.project_dir();
        fs::create_dir_all(p.join("src")).unwrap();
        fs::write(
            p.join("Cargo.toml"),
            "[package]\nname = \"p\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[workspace]\n",
        )
        .unwrap();
        fs::write(p.join("src/lib.rs"), "").unwrap();
        fs::write(p.join("tracked.txt"), "original\n").unwrap();
        fs::write(
            p.join(".gitignore"),
            ".env\n.envrc\n.env.*\n.env-*\n.env_*\n*.log\n",
        )
        .unwrap();
        for a in [
            &["init", "-q"][..],
            &["config", "user.email", "t@t"],
            &["config", "user.name", "t"],
            &["config", "core.autocrlf", "false"],
            &["add", "-A"],
            &["commit", "-q", "-m", "init"],
        ] {
            git(&p, a);
        }
        p
    }

    fn cmd(&self, args: &[&str]) -> Command {
        let mut c = Command::new(bin());
        c.args(args).current_dir(&self.dir).stdin(Stdio::null());
        c
    }

    fn run(&self, args: &[&str]) -> Output {
        self.cmd(args).output().expect("failed to start broadsword")
    }

    /// Start broadsword in the background (stdout/stderr discarded).
    fn spawn(&mut self, args: &[&str]) -> u32 {
        let child = self
            .cmd(args)
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .unwrap();
        let pid = child.id();
        self.children.push(child);
        pid
    }

    fn records(&self) -> Vec<String> {
        let mut v: Vec<(String, String)> = fs::read_dir(self.dir.join("state/jobs"))
            .map(|rd| {
                rd.flatten()
                    .filter(|e| e.path().extension().is_some_and(|x| x == "rec"))
                    .map(|e| {
                        (
                            e.file_name().to_string_lossy().into_owned(),
                            fs::read_to_string(e.path()).unwrap(),
                        )
                    })
                    .collect()
            })
            .unwrap_or_default();
        v.sort();
        v.into_iter().map(|(_, r)| r).collect()
    }

    fn field(rec: &str, key: &str) -> String {
        rec.lines()
            .find_map(|l| l.strip_prefix(&format!("{key} = ")))
            .unwrap_or("")
            .to_string()
    }

    fn only_record(&self) -> String {
        let r = self.records();
        assert_eq!(r.len(), 1, "{r:?}");
        r[0].clone()
    }
}

impl Drop for Root {
    fn drop(&mut self) {
        for c in &mut self.children {
            #[cfg(windows)]
            let _ = Command::new("taskkill")
                .args(["/T", "/F", "/PID", &c.id().to_string()])
                .output();
            let _ = c.kill();
            let _ = c.wait();
        }
        // an orphan recorded by a crashed job, killed only if it is verifiably the recorded process
        #[cfg(windows)]
        for rec in self.records() {
            let (pid, start) = (
                Root::field(&rec, "child_pid"),
                Root::field(&rec, "child_start"),
            );
            if let Ok(pid) = pid.parse::<u32>() {
                if sys::exact_match(start.parse::<u64>().ok(), sys::process_state(pid)) {
                    let _ = Command::new("taskkill")
                        .args(["/T", "/F", "/PID", &pid.to_string()])
                        .output();
                }
            }
        }
        #[cfg(windows)]
        std::thread::sleep(Duration::from_millis(300));
        let _ = fs::remove_dir_all(&self.dir);
    }
}

/// Paths in a tree-ish, recursively.
fn tree_paths(p: &Path, r: &str) -> Vec<String> {
    git(p, &["ls-tree", "-r", "--name-only", "--full-tree", r])
        .lines()
        .map(str::to_string)
        .collect()
}

/// No object reachable from any `refs/broadsword/*` ref has this id. (A blob someone `git add`ed exists in the object store
/// by then; what matters is that no Broadsword ref keeps it.)
fn assert_unreachable_from_broadsword_refs(p: &Path, hash: &str) {
    let refs = git(
        p,
        &["for-each-ref", "--format=%(refname)", "refs/broadsword/"],
    );
    let mut args = vec!["rev-list", "--objects"];
    args.extend(refs.lines());
    assert!(args.len() > 2, "there are broadsword refs to check");
    let objs = git(p, &args);
    assert!(
        !objs.lines().any(|l| l.starts_with(hash)),
        "blob {hash} of a secret file is reachable from a broadsword ref"
    );
}

/// The done check: a staged `.env` and `.envrc` are absent from `refs/broadsword/index/<id>`, a secret the killed job staged
/// (`.env-prod`) is absent from the saved interrupted index, a secret the job changed (`.envrc`) keeps the job's bytes, and
/// `.envoy.yaml` / `.environment` (ordinary files) are checkpointed and restored.
#[test]
fn staged_env_is_never_in_an_index_ref_and_lookalike_names_roll_back() {
    let mut r = Root::new("idx");
    let p = r.project();
    fs::write(p.join(".env"), "API_KEY=sk-fake-staged-before-the-job\n").unwrap();
    git(&p, &["add", "-f", ".env"]);
    let env_blob = git(&p, &["rev-parse", ":.env"]);
    fs::write(
        p.join(".envrc"),
        "export API_KEY=sk-fake-direnv-before-the-job\n",
    )
    .unwrap();
    git(&p, &["add", "-f", ".envrc"]);
    let envrc_blob = git(&p, &["rev-parse", ":.envrc"]);
    fs::write(p.join(".envoy.yaml"), "envoy: original\n").unwrap();
    fs::write(p.join(".environment"), "ENVIRONMENT=original\n").unwrap();
    let line = if cfg!(windows) {
        "echo envoy: job> .envoy.yaml & del .environment & echo DIRENV=job> .envrc & echo API_KEY=sk-fake-staged-by-the-job> .env-prod & git add -f .env-prod & ping -n 30 127.0.0.1 >nul"
    } else {
        "echo 'envoy: job' > .envoy.yaml; rm .environment; echo DIRENV=job > .envrc; echo API_KEY=sk-fake-staged-by-the-job > .env-prod; git add -f .env-prod; sleep 30"
    };
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until(
        "the job to have changed the look-alikes and .envrc and staged .env-prod",
        90,
        || {
            let recs = r.records();
            recs.len() == 1
                && !Root::field(&recs[0], "child_pid").is_empty()
                && !p.join(".environment").exists()
                && fs::read_to_string(p.join(".envoy.yaml")).is_ok_and(|s| s.contains("job"))
                && fs::read_to_string(p.join(".envrc")).is_ok_and(|s| s.contains("DIRENV=job"))
                && git_out(&p, &["ls-files", "--", ".env-prod"])
                    .stdout
                    .starts_with(b".env-prod")
        },
    );
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    assert_eq!(Root::field(&rec, "secret_skipped"), ".env|.envrc", "{rec}");
    let index_ref = format!("refs/broadsword/index/{id}");
    let in_index = tree_paths(&p, &index_ref);
    assert!(
        !in_index.iter().any(|f| f == ".env" || f == ".envrc"),
        "the staged .env and .envrc are not in {index_ref}: {in_index:?}"
    );
    assert!(in_index.iter().any(|f| f == "tracked.txt"), "{in_index:?}");
    let ckpt = format!("refs/broadsword/checkpoints/{id}");
    assert_eq!(
        git(&p, &["show", &format!("{ckpt}:.envoy.yaml")]),
        "envoy: original",
        ".envoy.yaml is checkpointed"
    );
    assert_eq!(
        git(&p, &["show", &format!("{ckpt}:.environment")]),
        "ENVIRONMENT=original",
        ".environment is checkpointed"
    );
    let prod_blob = git(&p, &["rev-parse", ":.env-prod"]);

    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    assert_eq!(
        fs::read(p.join(".envoy.yaml")).unwrap(),
        b"envoy: original\n",
        ".envoy.yaml is restored byte for byte"
    );
    assert_eq!(
        fs::read(p.join(".environment")).unwrap(),
        b"ENVIRONMENT=original\n",
        ".environment is restored"
    );
    assert!(
        fs::read_to_string(p.join(".env-prod"))
            .unwrap()
            .contains("staged-by-the-job"),
        "secret files are never touched"
    );
    assert!(
        fs::read_to_string(p.join(".envrc"))
            .unwrap()
            .contains("DIRENV=job"),
        ".envrc is a secret: never restored"
    );
    let int_index = format!("refs/broadsword/interrupted-index/{id}/1");
    let in_int = tree_paths(&p, &int_index);
    assert!(
        !in_int
            .iter()
            .any(|f| f == ".env" || f == ".envrc" || f == ".env-prod"),
        "no secret in {int_index}: {in_int:?}"
    );
    for h in [&env_blob, &envrc_blob, &prod_blob] {
        assert_unreachable_from_broadsword_refs(&p, h);
    }
    assert_eq!(Root::field(&r.only_record(), "status"), "rolled_back");
    // (the job's own command line is in the record, so only the content of the file staged before the job is checked)
    for s in ["staged-before-the-job", "direnv-before-the-job"] {
        assert!(
            !so.contains(s) && !rec.contains(s),
            "no secret content in output or record"
        );
    }
    r.children.clear();
}

/// The 8.3 short name the file system gave the existing file `p`, or None when it has none (8.3 names are disabled on the
/// volume, or the long name already is 8.3).
#[cfg(windows)]
fn short_name(p: &Path) -> Option<String> {
    use std::ffi::OsString;
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    #[link(name = "kernel32")]
    extern "system" {
        fn GetShortPathNameW(long: *const u16, short: *mut u16, len: u32) -> u32;
    }
    let wide: Vec<u16> = p.as_os_str().encode_wide().chain(Some(0)).collect();
    let mut buf = vec![0u16; 1024];
    // SAFETY: `wide` is NUL-terminated and `buf` holds 1024 u16s; the call writes at most that many.
    let n =
        unsafe { GetShortPathNameW(wide.as_ptr(), buf.as_mut_ptr(), buf.len() as u32) } as usize;
    assert!(
        n > 0 && n < buf.len(),
        "GetShortPathNameW failed for {}",
        p.display()
    );
    buf.truncate(n);
    let short = OsString::from_wide(&buf).to_string_lossy().into_owned();
    let name = short.rsplit(['/', '\\']).next().unwrap().to_string();
    let long = p.file_name().unwrap().to_string_lossy().into_owned();
    (!name.eq_ignore_ascii_case(&long)).then_some(name)
}

/// Say loudly that a test did not run its checks. Written straight to stderr, which the test harness does not capture, so
/// the line shows in the job log of every run.
#[cfg(windows)]
fn say_skipped(test: &str, why: &str) {
    use std::io::Write;
    let _ = writeln!(std::io::stderr(), "SKIPPED {test}: {why}");
}

/// Review finding (NTFS 8.3 aliases): `ENV~1` is another name for `.env` and `ENV~1.LOC` for `.env.local`. Staged under
/// those names, the secret bytes must still never reach a `refs/broadsword/*` ref, and rollback must not write through the
/// alias into `.env`. `ENVOY~1.YAM`, the alias of the ordinary `.envoy.yaml`, stays an ordinary file.
#[cfg(windows)]
#[test]
fn an_8dot3_alias_of_a_secret_file_is_a_secret() {
    let mut r = Root::new("alias");
    let p = r.project();
    fs::write(p.join(".env"), "API_KEY=sk-fake-alias-env-original\n").unwrap();
    fs::write(p.join(".env.local"), "API_KEY=sk-fake-alias-local\n").unwrap();
    fs::write(p.join(".envoy.yaml"), "envoy: original\n").unwrap();
    let (Some(s_env), Some(s_local), Some(s_envoy)) = (
        short_name(&p.join(".env")),
        short_name(&p.join(".env.local")),
        short_name(&p.join(".envoy.yaml")),
    ) else {
        say_skipped("an_8dot3_alias_of_a_secret_file_is_a_secret", &format!("the volume holding {} gives files no 8.3 short names (fsutil 8dot3name), so there is no alias to test", p.display()));
        return;
    };
    println!("aliases: .env = {s_env}, .env.local = {s_local}, .envoy.yaml = {s_envoy}");
    git(&p, &["update-index", "--add", &s_env, &s_local, &s_envoy]);
    let blobs: Vec<String> = [".env", ".env.local"]
        .iter()
        .map(|f| git(&p, &["hash-object", "--no-filters", f]))
        .collect();
    let line = "echo API_KEY=sk-fake-alias-env-job> .env & echo changed> tracked.txt & ping -n 30 127.0.0.1 >nul";
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until("the job to have changed .env", 90, || {
        let recs = r.records();
        recs.len() == 1
            && !Root::field(&recs[0], "child_pid").is_empty()
            && fs::read_to_string(p.join(".env")).is_ok_and(|s| s.contains("env-job"))
    });
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    for s in [&s_env, &s_local] {
        assert!(
            Root::field(&rec, "secret_skipped")
                .split('|')
                .any(|f| f == s.as_str()),
            "{s} is listed as a secret: {rec}"
        );
    }
    let (ckpt, index_ref) = (
        format!("refs/broadsword/checkpoints/{id}"),
        format!("refs/broadsword/index/{id}"),
    );
    for rf in [&ckpt, &index_ref] {
        let paths = tree_paths(&p, rf);
        assert!(
            !paths.iter().any(|f| f == &s_env || f == &s_local),
            "no alias of a secret in {rf}: {paths:?}"
        );
        assert!(
            paths.iter().any(|f| f == &s_envoy),
            "the alias of an ordinary file is kept in {rf}: {paths:?}"
        );
    }
    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n",
        "ordinary files roll back"
    );
    let env_now = fs::read_to_string(p.join(".env")).unwrap();
    assert!(
        env_now.starts_with("API_KEY=sk-fake-alias-env-job"),
        "rollback never writes into .env through its alias: {env_now:?}"
    );
    assert_eq!(
        fs::read_to_string(p.join(".env.local")).unwrap(),
        "API_KEY=sk-fake-alias-local\n"
    );
    for rf in [
        format!("refs/broadsword/interrupted/{id}/1"),
        format!("refs/broadsword/interrupted-index/{id}/1"),
    ] {
        let paths = tree_paths(&p, &rf);
        assert!(
            !paths.iter().any(|f| f == &s_env || f == &s_local),
            "no alias of a secret in {rf}: {paths:?}"
        );
    }
    let job_blob = git(&p, &["hash-object", "--no-filters", ".env"]);
    for h in blobs.iter().chain([&job_blob]) {
        assert_unreachable_from_broadsword_refs(&p, h);
    }
    r.children.clear();
}

/// Review finding (NTFS streams): `.env:s` is a stream of `.env`. Staged under that name (Git allows it with
/// core.protectNTFS off), its bytes must never reach a `refs/broadsword/*` ref.
#[cfg(windows)]
#[test]
fn a_stream_of_a_secret_file_is_a_secret() {
    let r = Root::new("stream");
    let p = r.project();
    git(&p, &["config", "core.protectNTFS", "false"]);
    fs::write(p.join(".env"), "API_KEY=sk-fake-plain\n").unwrap();
    if fs::write(p.join(".env:s"), "API_KEY=sk-fake-in-a-stream\n").is_err() {
        say_skipped(
            "a_stream_of_a_secret_file_is_a_secret",
            &format!("the volume holding {} has no NTFS streams", p.display()),
        );
        return;
    }
    assert_eq!(
        fs::read_to_string(p.join(".env:s")).unwrap(),
        "API_KEY=sk-fake-in-a-stream\n",
        "a real stream, not a file"
    );
    let blob = git(&p, &["hash-object", "--no-filters", ".env:s"]);
    let staged = git(&p, &["hash-object", "-w", "--no-filters", ".env:s"]);
    assert_eq!(staged, blob);
    git(
        &p,
        &[
            "update-index",
            "--add",
            "--cacheinfo",
            &format!("100644,{blob},.env:s"),
        ],
    );
    let out = r.run(&["run", "p", "--", "echo hi"]);
    let so = text(&out.stdout);
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    assert!(
        Root::field(&rec, "secret_skipped")
            .split('|')
            .any(|f| f == ".env:s"),
        "{rec}"
    );
    for rf in [
        format!("refs/broadsword/checkpoints/{id}"),
        format!("refs/broadsword/index/{id}"),
    ] {
        let paths = tree_paths(&p, &rf);
        assert!(
            !paths.iter().any(|f| f.contains(':')),
            "no stream in {rf}: {paths:?}"
        );
    }
    assert_unreachable_from_broadsword_refs(&p, &blob);
}

/// Re-review finding (fail-open past MAX_PATH): in a folder deeper than 260 characters the long name of `KEYS.TXT` (a
/// short name an admin gave `.env` with `fsutil file setshortname`) and of `ENV~1` must still be found, and a file whose
/// long name cannot be found is a secret. Staged under those names, the secret bytes must never reach a
/// `refs/broadsword/*` ref.
#[cfg(windows)]
#[test]
fn a_short_name_of_a_secret_in_a_folder_past_max_path_is_a_secret() {
    const TEST: &str = "a_short_name_of_a_secret_in_a_folder_past_max_path_is_a_secret";
    let r = Root::new("deep");
    let p = r.project();
    git(&p, &["config", "core.longpaths", "true"]);
    // Made in a short folder (fsutil cannot name a `\\?\` path), then the folder is moved deep: short names move with it.
    fs::create_dir_all(p.join("z")).unwrap();
    fs::create_dir_all(p.join("y")).unwrap();
    fs::write(
        p.join("z").join(".env"),
        "API_KEY=sk-fake-deep-custom-short-name\n",
    )
    .unwrap();
    fs::write(
        p.join("y").join(".env"),
        "API_KEY=sk-fake-deep-env-tilde-alias\n",
    )
    .unwrap();
    let custom = Command::new("fsutil")
        .args(["file", "setshortname"])
        .arg(p.join("z").join(".env"))
        .arg("KEYS.TXT")
        .output()
        .expect("fsutil");
    if !custom.status.success() {
        say_skipped(TEST, &format!("`fsutil file setshortname` is not permitted here (it needs admin rights and 8.3 names on the volume): {}", text(&custom.stdout).trim()));
        return;
    }
    let Some(tilde) = short_name(&p.join("y").join(".env")) else {
        say_skipped(
            TEST,
            &format!(
                "the volume holding {} gives files no 8.3 short names",
                p.display()
            ),
        );
        return;
    };
    let deep_rel = vec!["d".repeat(60); 5].join("/");
    let deep = p.join(&deep_rel);
    fs::create_dir_all(&deep).unwrap();
    fs::rename(p.join("z"), deep.join("z")).unwrap();
    fs::rename(p.join("y"), deep.join("y")).unwrap();
    let (keys, alias) = (
        format!("{deep_rel}/z/KEYS.TXT"),
        format!("{deep_rel}/y/{tilde}"),
    );
    assert!(
        p.join(&keys).display().to_string().len() > 300,
        "the path really is past MAX_PATH"
    );
    assert_eq!(
        fs::read_to_string(p.join(&keys)).unwrap(),
        "API_KEY=sk-fake-deep-custom-short-name\n",
        "KEYS.TXT is .env"
    );
    git(&p, &["update-index", "--add", &keys, &alias]);
    let blobs: Vec<String> = [&keys, &alias]
        .iter()
        .map(|f| git(&p, &["hash-object", "--no-filters", f]))
        .collect();
    let out = r.run(&["run", "p", "--", "echo hi"]);
    let so = text(&out.stdout);
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    for s in [&keys, &alias] {
        assert!(
            Root::field(&rec, "secret_skipped")
                .split('|')
                .any(|f| f == s.as_str()),
            "{s} is listed as a secret: {rec}"
        );
    }
    for rf in [
        format!("refs/broadsword/checkpoints/{id}"),
        format!("refs/broadsword/index/{id}"),
    ] {
        let paths = tree_paths(&p, &rf);
        assert!(
            !paths.iter().any(|f| f == &keys || f == &alias),
            "no short name of a secret in {rf}: {paths:?}"
        );
        assert!(paths.iter().any(|f| f == "tracked.txt"), "{paths:?}");
    }
    for h in &blobs {
        assert_unreachable_from_broadsword_refs(&p, h);
    }
}

/// Re-review finding (regression): ORDINARY committed files whose names only look like 8.3 aliases (`report~1.txt`,
/// `draft~2.doc`) and that a killed job deleted must come back with `recover`. They passed the rule when the checkpoint
/// captured them, so a missing one is restored. A real alias of a secret (`ENV~1` for `.env`) is still never restored.
#[cfg(windows)]
#[test]
fn ordinary_files_with_alias_shaped_names_are_restored_by_recover() {
    let mut r = Root::new("tilde");
    let p = r.project();
    fs::write(p.join("report~1.txt"), "report bytes\r\nline 2\n").unwrap();
    fs::write(p.join("draft~2.doc"), b"\x00draft\xff bytes").unwrap();
    git(&p, &["add", "report~1.txt", "draft~2.doc"]);
    git(&p, &["commit", "-q", "-m", "files with tilde names"]);
    fs::write(p.join(".env"), "API_KEY=sk-fake-tilde-original\n").unwrap();
    let env_blob = git(&p, &["hash-object", "--no-filters", ".env"]);
    let alias = short_name(&p.join(".env"));
    match &alias {
        Some(a) => git(&p, &["update-index", "--add", a]),
        None => {
            say_skipped("ordinary_files_with_alias_shaped_names_are_restored_by_recover (secret-alias part)", "the volume gives no 8.3 short names");
            String::new()
        }
    };
    let line = "del report~1.txt & del draft~2.doc & echo API_KEY=sk-fake-tilde-job> .env & ping -n 30 127.0.0.1 >nul";
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until(
        "the job to have deleted both files and changed .env",
        90,
        || {
            let recs = r.records();
            recs.len() == 1
                && !Root::field(&recs[0], "child_pid").is_empty()
                && !p.join("report~1.txt").exists()
                && !p.join("draft~2.doc").exists()
                && fs::read_to_string(p.join(".env")).is_ok_and(|s| s.contains("tilde-job"))
        },
    );
    let id = Root::field(&r.only_record(), "id");
    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    assert!(so.contains("restored 2 file(s)"), "{so}");
    assert_eq!(
        fs::read(p.join("report~1.txt")).unwrap(),
        b"report bytes\r\nline 2\n",
        "restored byte for byte"
    );
    assert_eq!(
        fs::read(p.join("draft~2.doc")).unwrap(),
        b"\x00draft\xff bytes",
        "restored byte for byte"
    );
    let env_now = fs::read_to_string(p.join(".env")).unwrap();
    assert!(
        env_now.starts_with("API_KEY=sk-fake-tilde-job"),
        "the secret is never restored, through its alias or otherwise: {env_now:?}"
    );
    let job_blob = git(&p, &["hash-object", "--no-filters", ".env"]);
    for h in [&env_blob, &job_blob] {
        assert_unreachable_from_broadsword_refs(&p, h);
    }
    if let Some(a) = &alias {
        for rf in [
            format!("refs/broadsword/checkpoints/{id}"),
            format!("refs/broadsword/interrupted/{id}/1"),
        ] {
            assert!(!tree_paths(&p, &rf).contains(a), "{a} is not in {rf}");
        }
    }
    r.children.clear();
}

/// No silent skip: a checkpointed file that, at rollback time, names a secret (here `notes.txt` became the short name of a
/// new `.env.swap` the job made) is left alone AND listed in the `recover` output.
#[cfg(windows)]
#[test]
fn a_path_rollback_skips_as_secret_is_listed_in_the_recover_output() {
    const TEST: &str = "a_path_rollback_skips_as_secret_is_listed_in_the_recover_output";
    let mut r = Root::new("listed");
    let p = r.project();
    fs::write(p.join("notes.txt"), "ordinary notes\n").unwrap();
    git(&p, &["add", "notes.txt"]);
    git(&p, &["commit", "-q", "-m", "notes"]);
    let line = "del notes.txt & echo API_KEY=sk-fake-swap> .env.swap & fsutil file setshortname .env.swap NOTES.TXT & ping -n 30 127.0.0.1 >nul";
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until("the job to have made .env.swap", 90, || {
        let recs = r.records();
        recs.len() == 1
            && !Root::field(&recs[0], "child_pid").is_empty()
            && p.join(".env.swap").exists()
    });
    // fsutil runs right after: wait (bounded) until it has really named the secret NOTES.TXT, or say why not
    let renamed =
        || short_name(&p.join(".env.swap")).is_some_and(|s| s.eq_ignore_ascii_case("NOTES.TXT"));
    let end = Instant::now() + Duration::from_secs(20);
    while !renamed() && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(200));
    }
    if !renamed() {
        kill_hard(bs_pid);
        say_skipped(TEST, "`fsutil file setshortname` is not permitted here (it needs admin rights and 8.3 names on the volume)");
        return;
    }
    let id = Root::field(&r.only_record(), "id");
    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    assert!(
        fs::read_to_string(p.join(".env.swap"))
            .unwrap()
            .starts_with("API_KEY=sk-fake-swap"),
        "never written through notes.txt"
    );
    assert!(
        so.lines()
            .any(|l| l.contains("secret file left exactly as it is") && l.contains("notes.txt")),
        "the skip is listed: {so}"
    );
    r.children.clear();
}

/// Brief requirement (records): a list in a job record survives names holding `|` and a newline. Two secret paths that
/// exist only in the index (`.env.a|b` and `.env.c<newline>d`; Git allows them with core.protectNTFS off) are left out of the
/// checkpoint, written to the record's `secret_skipped`, read back by `recover` and named there one per line (control
/// characters shown escaped); their index entries are left as they are, and `recover` says so.
#[test]
fn secret_names_with_a_pipe_and_a_newline_round_trip_through_the_record_and_recover() {
    let mut r = Root::new("pipe");
    let p = r.project();
    git(&p, &["config", "core.protectNTFS", "false"]);
    let blob = git(&p, &["hash-object", "-w", "tracked.txt"]);
    let mut info = Vec::new();
    for name in [".env.a|b", ".env.c\nd"] {
        info.extend_from_slice(format!("100644 {blob}\t{name}").as_bytes());
        info.push(0);
    }
    let mut c = Command::new("git")
        .args(["update-index", "-z", "--add", "--index-info"])
        .current_dir(&p)
        .stdin(Stdio::piped())
        .spawn()
        .unwrap();
    std::io::Write::write_all(c.stdin.as_mut().unwrap(), &info).unwrap();
    drop(c.stdin.take());
    assert!(c.wait().unwrap().success());
    let staged = text(&git_out(&p, &["ls-files", "-z"]).stdout);
    assert!(
        staged.split('\0').any(|f| f == ".env.a|b") && staged.split('\0').any(|f| f == ".env.c\nd"),
        "{staged:?}"
    );
    let line = if cfg!(windows) {
        "echo changed> tracked.txt & ping -n 30 127.0.0.1 >nul"
    } else {
        "echo changed > tracked.txt; sleep 30"
    };
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until("the job to have changed tracked.txt", 90, || {
        let recs = r.records();
        recs.len() == 1
            && !Root::field(&recs[0], "child_pid").is_empty()
            && fs::read_to_string(p.join("tracked.txt")).is_ok_and(|s| s.contains("changed"))
    });
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    // the record file: `|` inside a name escaped as `\|`, the list split only on a bare `|`, the newline escaped by the record
    assert_eq!(
        Root::field(&rec, "secret_skipped"),
        r".env.a\\|b|.env.c\nd",
        "{rec}"
    );
    for rf in [
        format!("refs/broadsword/checkpoints/{id}"),
        format!("refs/broadsword/index/{id}"),
    ] {
        let paths = tree_paths(&p, &rf);
        assert!(
            !paths.iter().any(|f| f.starts_with(".env.")),
            "{rf}: {paths:?}"
        );
    }
    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n"
    );
    let names = |what: &str| -> Vec<String> {
        so.lines()
            .filter_map(|l| l.split_once(what).map(|(_, n)| n.to_string()))
            .collect()
    };
    assert_eq!(
        names("secret file the checkpoint did not save, left as it is: "),
        [".env.a|b", r".env.c\nd"],
        "read back whole from the record: {so}"
    );
    assert_eq!(
        names("secret index entry left as it is: "),
        [".env.a|b", r".env.c\nd"],
        "{so}"
    );
    let staged = text(&git_out(&p, &["ls-files", "-z"]).stdout);
    assert!(
        staged.split('\0').any(|f| f == ".env.a|b") && staged.split('\0').any(|f| f == ".env.c\nd"),
        "index entries kept: {staged:?}"
    );
    r.children.clear();
}

/// Shadow finding on q-20261119-211149: secret files the interrupted job CREATED (one ignored by a `.env.*` rule, one not
/// ignored) are left exactly as they are by rollback, and `recover` names both, not only the ones the checkpoint saw.
#[test]
fn recover_names_secret_files_the_job_created() {
    let mut r = Root::new("jobmade");
    let p = r.project();
    fs::write(p.join(".gitignore"), ".env.*\n!.env.new\n").unwrap();
    git(&p, &["add", ".gitignore"]);
    git(&p, &["commit", "-q", "-m", "ignore .env.* except .env.new"]);
    let line = if cfg!(windows) {
        "echo changed> tracked.txt & echo API_KEY=sk-fake-job-made-1> .env.job & echo API_KEY=sk-fake-job-made-2> .env.new & ping -n 30 127.0.0.1 >nul"
    } else {
        "echo changed > tracked.txt; echo API_KEY=sk-fake-job-made-1 > .env.job; echo API_KEY=sk-fake-job-made-2 > .env.new; sleep 30"
    };
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until("the job to have made both secret files", 90, || {
        let recs = r.records();
        recs.len() == 1
            && !Root::field(&recs[0], "child_pid").is_empty()
            && p.join(".env.job").exists()
            && fs::read_to_string(p.join(".env.new")).is_ok_and(|s| s.contains("made-2"))
    });
    assert_eq!(
        text(&git_out(&p, &["check-ignore", ".env.job"]).stdout).trim(),
        ".env.job",
        ".env.job is ignored"
    );
    assert!(
        !git_out(&p, &["check-ignore", ".env.new"]).status.success(),
        ".env.new is not ignored"
    );
    let before: Vec<Vec<u8>> = [".env.job", ".env.new"]
        .iter()
        .map(|f| fs::read(p.join(f)).unwrap())
        .collect();
    let id = Root::field(&r.only_record(), "id");
    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n",
        "tracked files are restored"
    );
    let after: Vec<Vec<u8>> = [".env.job", ".env.new"]
        .iter()
        .map(|f| fs::read(p.join(f)).unwrap())
        .collect();
    assert_eq!(after, before, "both secrets are left exactly as they are");
    let named: Vec<&str> = so.lines().filter_map(|l| l.split_once("secret file left exactly as it is (a rollback never restores, overwrites or deletes one): ").map(|(_, n)| n)).collect();
    for f in [".env.job", ".env.new"] {
        assert!(named.contains(&f), "{f} is named: {so}");
    }
    assert!(
        !so.contains("sk-fake-job-made"),
        "names only, never content: {so}"
    );
    r.children.clear();
}

/// The one job record file in `state/jobs`, parsed by Broadsword's own record reader.
#[cfg(unix)]
fn only_record_parsed(r: &Root) -> broadsword::record::Record {
    let recs: Vec<PathBuf> = fs::read_dir(r.dir.join("state/jobs"))
        .unwrap()
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.extension().is_some_and(|x| x == "rec"))
        .collect();
    assert_eq!(recs.len(), 1, "{recs:?}");
    broadsword::record::load(&recs[0]).unwrap()
}

/// DEVELOPMENT_PLAN "Checkpoint exclusions": the synthetic delimiter check above
/// (`secret_names_with_a_pipe_and_a_newline_round_trip_through_the_record_and_recover`, index-only entries) repeated with
/// REAL Unix files on disk named `.env.a|b`, `.env.c<LF>d` and `.env.e<CR>f`, once ignored by `.env.*` and once untracked
/// and not ignored. The job appends to each and makes a fourth, `.env.g|h<LF>i<CR>j`. Asserted: the checkpoint and index
/// trees hold no `.env.` path and no secret blob is reachable from a `refs/broadsword/*` ref; the record's `secret_skipped`
/// is the escaped list (`\|` inside a name, the record's `\n` / `\r`) and reads back, through `record::load` and
/// `record::decode_list`, as the exact names; `recover` restores `tracked.txt`, leaves all four secrets with the job's
/// bytes, names each one (escaped) and never prints content; `secret_left` in the record reads back to the same names.
#[cfg(unix)]
#[test]
fn real_unix_secret_files_named_with_a_pipe_a_newline_and_a_cr_round_trip_through_run_and_recover()
{
    const NAMES: [&str; 3] = [".env.a|b", ".env.c\nd", ".env.e\rf"];
    const JOB_MADE: &str = ".env.g|h\ni\rj";
    for ignored in [true, false] {
        let mut r = Root::new(if ignored {
            "unix-delim-ign"
        } else {
            "unix-delim-unign"
        });
        let p = r.project();
        if !ignored {
            fs::write(p.join(".gitignore"), "*.log\n").unwrap();
            git(&p, &["add", ".gitignore"]);
            git(&p, &["commit", "-q", "-m", "secrets not ignored"]);
        }
        let mut blobs = Vec::new();
        for (i, n) in NAMES.iter().enumerate() {
            fs::write(p.join(n), format!("API_KEY=sk-fake-unix-delim-{i}\n")).unwrap();
            assert!(p.join(n).is_file(), "a real file named {n:?}");
            blobs.push(git(&p, &["hash-object", "--no-filters", "--", n]));
        }
        for n in NAMES {
            let ign = git_out(&p, &["check-ignore", "-q", "--", n])
                .status
                .success();
            assert_eq!(ign, ignored, "{n:?} ignored = {ignored}");
        }
        let mut line = String::from("echo changed > tracked.txt; ");
        for n in NAMES {
            line.push_str(&format!("echo JOB >> '{n}'; "));
        }
        line.push_str(&format!(
            "echo API_KEY=sk-fake-unix-delim-job > '{JOB_MADE}'; sleep 30"
        ));
        let bs_pid = r.spawn(&["run", "p", "--", &line]);
        wait_until(
            "the job to have changed tracked.txt and made its secret",
            90,
            || {
                let recs = r.records();
                recs.len() == 1
                    && !Root::field(&recs[0], "child_pid").is_empty()
                    && fs::read_to_string(p.join("tracked.txt"))
                        .is_ok_and(|s| s.contains("changed"))
                    && fs::read_to_string(p.join(JOB_MADE)).is_ok_and(|s| s.contains("delim-job"))
            },
        );
        let rec = r.only_record();
        let id = Root::field(&rec, "id");
        // the record file: `|` in a name escaped `\|` by the list, then `\` doubled and LF / CR escaped by the record
        assert_eq!(
            Root::field(&rec, "secret_skipped"),
            r".env.a\\|b|.env.c\nd|.env.e\rf",
            "{rec}"
        );
        let parsed = only_record_parsed(&r);
        assert_eq!(
            broadsword::record::decode_list(parsed.get("secret_skipped")),
            NAMES,
            "the escaped list reads back as the exact file names"
        );
        for rf in [
            format!("refs/broadsword/checkpoints/{id}"),
            format!("refs/broadsword/index/{id}"),
        ] {
            let paths = tree_paths(&p, &rf);
            assert!(paths.iter().any(|f| f == "tracked.txt"), "{rf}: {paths:?}");
            assert!(
                !paths.iter().any(|f| f.contains(".env.")),
                "{rf}: {paths:?}"
            );
        }
        for h in &blobs {
            assert_unreachable_from_broadsword_refs(&p, h);
        }

        kill_hard(bs_pid);
        let out = r.run(&["recover", &id]);
        let so = text(&out.stdout);
        println!("{so}{}", text(&out.stderr));
        assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
        assert_eq!(
            fs::read_to_string(p.join("tracked.txt")).unwrap(),
            "original\n"
        );
        for (i, n) in NAMES.iter().enumerate() {
            assert_eq!(
                fs::read_to_string(p.join(n)).unwrap(),
                format!("API_KEY=sk-fake-unix-delim-{i}\nJOB\n"),
                "{n:?} keeps the job's bytes"
            );
        }
        assert_eq!(
            fs::read_to_string(p.join(JOB_MADE)).unwrap(),
            "API_KEY=sk-fake-unix-delim-job\n",
            "the job-made secret is never deleted"
        );
        let names = |what: &str| -> Vec<String> {
            so.lines()
                .filter_map(|l| l.split_once(what).map(|(_, n)| n.to_string()))
                .collect()
        };
        assert_eq!(
            names("secret file the checkpoint did not save, left as it is: "),
            [".env.a|b", r".env.c\nd", r".env.e\rf"],
            "read back whole from the record, control characters escaped: {so}"
        );
        let left = names("secret file left exactly as it is (a rollback never restores, overwrites or deletes one): ");
        for n in NAMES.iter().chain([&JOB_MADE]) {
            let shown = n.escape_debug().to_string();
            assert!(left.contains(&shown), "{shown} is named: {so}");
        }
        assert!(
            !so.contains("sk-fake-unix-delim"),
            "names only, never content: {so}"
        );
        let se = text(&out.stderr);
        assert!(
            !se.contains("sk-fake-unix-delim"),
            "names only on stderr too: {se}"
        );
        let after = only_record_parsed(&r);
        assert_eq!(after.status(), "rolled_back");
        let mut secret_left = broadsword::record::decode_list(after.get("secret_left"));
        secret_left.sort();
        let mut want: Vec<String> = NAMES
            .iter()
            .chain([&JOB_MADE])
            .map(|s| s.to_string())
            .collect();
        want.sort();
        assert_eq!(
            secret_left, want,
            "secret_left round-trips through the record"
        );
        let rf = format!("refs/broadsword/interrupted/{id}/1");
        let paths = tree_paths(&p, &rf);
        assert!(
            !paths.iter().any(|f| f.contains(".env.")),
            "{rf}: {paths:?}"
        );
        for n in NAMES.iter().chain([&JOB_MADE]) {
            let h = git(&p, &["hash-object", "--no-filters", "--", n]);
            assert_unreachable_from_broadsword_refs(&p, &h);
        }
        r.children.clear();
    }
}

/// Mid-run symlink swap: the job deletes the committed `notes.txt` and puts a symlink `notes.txt -> .env.swap` (a real
/// secret that existed before the job) in its place. Rollback must not write the checkpoint's `notes.txt` through the link
/// into `.env.swap`: the link is left as it is, `recover` reports a PARTIAL rollback naming `notes.txt`, the record stays
/// `running`, and the secret's bytes never reach a `refs/broadsword/*` ref. Once the link is removed by hand, a second
/// `recover` restores `notes.txt` as a regular file and still leaves `.env.swap` byte for byte.
#[cfg(unix)]
#[test]
fn a_tracked_file_swapped_mid_run_for_a_symlink_to_env_swap_is_never_written_through() {
    let mut r = Root::new("unix-swaplink");
    let p = r.project();
    fs::write(p.join("notes.txt"), "ordinary notes\n").unwrap();
    git(&p, &["add", "notes.txt"]);
    git(&p, &["commit", "-q", "-m", "notes"]);
    let secret = b"API_KEY=sk-fake-swaplink-original\n";
    fs::write(p.join(".env.swap"), secret).unwrap();
    let secret_blob = git(&p, &["hash-object", "--no-filters", ".env.swap"]);
    let line = "echo changed > tracked.txt; rm notes.txt; ln -s .env.swap notes.txt; sleep 30";
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until(
        "the job to have swapped notes.txt for a symlink",
        90,
        || {
            let recs = r.records();
            recs.len() == 1
                && !Root::field(&recs[0], "child_pid").is_empty()
                && fs::symlink_metadata(p.join("notes.txt"))
                    .is_ok_and(|m| m.file_type().is_symlink())
                && fs::read_to_string(p.join("tracked.txt")).is_ok_and(|s| s.contains("changed"))
        },
    );
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    assert_eq!(Root::field(&rec, "secret_skipped"), ".env.swap", "{rec}");
    let ckpt = format!("refs/broadsword/checkpoints/{id}");
    assert_eq!(
        git(&p, &["show", &format!("{ckpt}:notes.txt")]),
        "ordinary notes"
    );
    assert!(!tree_paths(&p, &ckpt).iter().any(|f| f == ".env.swap"));

    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_ne!(
        out.status.code(),
        Some(0),
        "a partial rollback is an error: {so}"
    );
    assert!(so.contains("PARTIAL rollback"), "{so}");
    assert!(
        so.lines().any(|l| l.ends_with(
            "not restored (current copy not captured, left exactly as it is): notes.txt"
        )),
        "the link is named: {so}"
    );
    assert_eq!(
        fs::read(p.join(".env.swap")).unwrap(),
        secret,
        "never written through the link"
    );
    assert_eq!(
        fs::read_link(p.join("notes.txt")).unwrap(),
        Path::new(".env.swap"),
        "the link is left as it is"
    );
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n",
        "ordinary files roll back"
    );
    assert!(!so.contains("sk-fake-swaplink"), "names only: {so}");
    let se = text(&out.stderr);
    assert!(
        !se.contains("sk-fake-swaplink"),
        "names only on stderr too: {se}"
    );
    assert_eq!(Root::field(&r.only_record(), "status"), "running");
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);

    // the operator removes the link; the next attempt restores notes.txt as a regular file
    fs::remove_file(p.join("notes.txt")).unwrap();
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    let m = fs::symlink_metadata(p.join("notes.txt")).unwrap();
    assert!(m.is_file(), "a regular file, not a link");
    assert_eq!(
        fs::read_to_string(p.join("notes.txt")).unwrap(),
        "ordinary notes\n"
    );
    assert_eq!(fs::read(p.join(".env.swap")).unwrap(), secret);
    assert_eq!(Root::field(&r.only_record(), "status"), "rolled_back");
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
    r.children.clear();
}

/// Mid-run symlink swap the other way: the job replaces the real secret `.env.swap` with a symlink `.env.swap -> notes.txt`
/// and writes through it (so the committed `notes.txt` changes). Rollback restores `notes.txt` (a regular file, written in
/// place, so the link now reads the original notes), never deletes or replaces the link, and the original secret bytes
/// (captured by nothing) are not reachable from any `refs/broadsword/*` ref.
#[cfg(unix)]
#[test]
fn a_secret_swapped_mid_run_for_a_symlink_to_a_tracked_file_is_left_and_the_target_rolls_back() {
    let mut r = Root::new("unix-linkswap");
    let p = r.project();
    fs::write(p.join("notes.txt"), "ordinary notes\n").unwrap();
    git(&p, &["add", "notes.txt"]);
    git(&p, &["commit", "-q", "-m", "notes"]);
    fs::write(p.join(".env.swap"), "API_KEY=sk-fake-linkswap-original\n").unwrap();
    let secret_blob = git(&p, &["hash-object", "--no-filters", ".env.swap"]);
    let line = "rm .env.swap; ln -s notes.txt .env.swap; echo via-link > .env.swap; sleep 30";
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until(
        "the job to have written through the .env.swap link",
        90,
        || {
            let recs = r.records();
            recs.len() == 1
                && !Root::field(&recs[0], "child_pid").is_empty()
                && fs::symlink_metadata(p.join(".env.swap"))
                    .is_ok_and(|m| m.file_type().is_symlink())
                && fs::read_to_string(p.join("notes.txt")).is_ok_and(|s| s.contains("via-link"))
        },
    );
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    assert_eq!(Root::field(&rec, "secret_skipped"), ".env.swap", "{rec}");
    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    println!("{so}{}", text(&out.stderr));
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    let m = fs::symlink_metadata(p.join("notes.txt")).unwrap();
    assert!(m.is_file(), "notes.txt stays a regular file");
    assert_eq!(
        fs::read_to_string(p.join("notes.txt")).unwrap(),
        "ordinary notes\n"
    );
    assert_eq!(
        fs::read_link(p.join(".env.swap")).unwrap(),
        Path::new("notes.txt"),
        "the secret-named link is never deleted or replaced"
    );
    for rf in [
        format!("refs/broadsword/checkpoints/{id}"),
        format!("refs/broadsword/interrupted/{id}/1"),
    ] {
        assert!(
            !tree_paths(&p, &rf).iter().any(|f| f == ".env.swap"),
            "{rf}"
        );
    }
    assert!(!so.contains("sk-fake-linkswap"), "names only: {so}");
    let se = text(&out.stderr);
    assert!(
        !se.contains("sk-fake-linkswap"),
        "names only on stderr too: {se}"
    );
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
    r.children.clear();
}

/// Mid-run hard-link swap (GAP2-02 decision 3): the job deletes the committed `notes.txt` and puts a hard link
/// `ln .env.swap notes.txt` in its place. Rollback must refuse the hard-linked file the same way symlinks are refused:
/// never read or save `.env.swap`'s bytes into any git object or ref, never write through the shared inode into
/// `.env.swap`, roll back ordinary files (`tracked.txt`), report a PARTIAL rollback naming `notes.txt`, leave the
/// record `running`, and exit non-zero. Once the hard link is removed, a second `recover` restores `notes.txt` as an
/// ordinary single-link file and leaves `.env.swap` byte-identical.
#[cfg(unix)]
#[test]
fn a_tracked_file_swapped_mid_run_for_a_hard_link_to_env_swap_is_never_saved_or_written_through() {
    use std::os::unix::fs::MetadataExt;
    let mut r = Root::new("unix-hardlink");
    let p = r.project();
    fs::write(p.join("notes.txt"), "ordinary notes\n").unwrap();
    git(&p, &["add", "notes.txt"]);
    git(&p, &["commit", "-q", "-m", "notes"]);
    let secret = b"API_KEY=sk-fake-hardlink-original\n";
    fs::write(p.join(".env.swap"), secret).unwrap();
    let secret_blob = git(&p, &["hash-object", "--no-filters", ".env.swap"]);
    let env_meta_before = fs::symlink_metadata(p.join(".env.swap")).unwrap();
    let line = "echo changed > tracked.txt; rm notes.txt; ln .env.swap notes.txt; sleep 30";
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until(
        "the job to have swapped notes.txt for a hard link to .env.swap",
        90,
        || {
            let recs = r.records();
            recs.len() == 1
                && !Root::field(&recs[0], "child_pid").is_empty()
                && fs::symlink_metadata(p.join("notes.txt")).is_ok_and(|m| {
                    m.is_file()
                        && m.nlink() == 2
                        && m.dev() == env_meta_before.dev()
                        && m.ino() == env_meta_before.ino()
                })
                && fs::read_to_string(p.join("tracked.txt")).is_ok_and(|s| s.contains("changed"))
        },
    );
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    assert_eq!(Root::field(&rec, "secret_skipped"), ".env.swap", "{rec}");
    let ckpt = format!("refs/broadsword/checkpoints/{id}");
    assert_eq!(
        git(&p, &["show", &format!("{ckpt}:notes.txt")]),
        "ordinary notes"
    );
    assert!(!tree_paths(&p, &ckpt).iter().any(|f| f == ".env.swap"));

    kill_hard(bs_pid);
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    let se = text(&out.stderr);
    println!("{so}{se}");
    assert_ne!(
        out.status.code(),
        Some(0),
        "a partial rollback must fail closed: {so}{se}"
    );
    assert!(so.contains("PARTIAL rollback"), "{so}");
    assert!(
        so.lines().any(|l| l.ends_with(
            "not restored (current copy not captured, left exactly as it is): notes.txt"
        )),
        "the hard-linked path is named clearly: {so}"
    );
    assert_eq!(
        fs::read(p.join(".env.swap")).unwrap(),
        secret,
        "never written through the shared inode"
    );
    let notes_meta = fs::symlink_metadata(p.join("notes.txt")).unwrap();
    let env_meta_after = fs::symlink_metadata(p.join(".env.swap")).unwrap();
    assert_eq!(notes_meta.nlink(), 2, "hard link left untouched");
    assert_eq!(
        (notes_meta.dev(), notes_meta.ino()),
        (env_meta_after.dev(), env_meta_after.ino()),
        "notes.txt still points to the same inode as .env.swap"
    );
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n",
        "ordinary files roll back"
    );
    assert!(!so.contains("sk-fake-hardlink"), "names only: {so}");
    assert!(
        !se.contains("sk-fake-hardlink"),
        "names only on stderr too: {se}"
    );
    assert_eq!(Root::field(&r.only_record(), "status"), "running");
    for rf in [
        format!("refs/broadsword/interrupted/{id}/1"),
        format!("refs/broadsword/interrupted-raw/{id}/1"),
    ] {
        let paths = tree_paths(&p, &rf);
        assert!(
            !paths.iter().any(|f| f == "notes.txt" || f == ".env.swap"),
            "hard-linked file must not be captured in {rf}: {paths:?}"
        );
    }
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
    assert!(
        !git_out(&p, &["cat-file", "-e", &secret_blob])
            .status
            .success(),
        "no loose secret blob may even be written to the object store"
    );

    // Once the operator removes the hard link, a second recover restores notes.txt as a fresh
    // regular file (nlink == 1, distinct inode) and still leaves .env.swap byte-identical.
    fs::remove_file(p.join("notes.txt")).unwrap();
    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    let se = text(&out.stderr);
    println!("{so}{se}");
    assert_eq!(out.status.code(), Some(0), "{so}{se}");
    let m = fs::symlink_metadata(p.join("notes.txt")).unwrap();
    assert!(m.is_file(), "a regular file, not a link");
    assert_eq!(m.nlink(), 1, "restored as a single-link regular file");
    let env_meta_final = fs::symlink_metadata(p.join(".env.swap")).unwrap();
    assert_eq!(env_meta_final.nlink(), 1);
    assert_ne!(
        (m.dev(), m.ino()),
        (env_meta_final.dev(), env_meta_final.ino()),
        "restored notes.txt must have its own inode"
    );
    assert_eq!(
        fs::read_to_string(p.join("notes.txt")).unwrap(),
        "ordinary notes\n"
    );
    assert_eq!(fs::read(p.join(".env.swap")).unwrap(), secret);
    assert_eq!(Root::field(&r.only_record(), "status"), "rolled_back");
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
    assert!(
        !git_out(&p, &["cat-file", "-e", &secret_blob])
            .status
            .success(),
        "secret blob stays absent from the object store after second recover"
    );
    r.children.clear();
}

/// Mid-run untracked hard link (OP-K06b BLOCKING 2): the job creates a brand-new hard link
/// `ln .env.swap leak.txt` alongside ordinary edits and a new ordinary file. Rollback must never
/// save `leak.txt` or `.env.swap` into any ref or git object, must leave `.env.swap` and `leak.txt`
/// untouched, must roll back ordinary files normally, and must fail closed (`PARTIAL rollback`,
/// non-zero exit, naming `leak.txt` in `not restored` and rollback-refused output) rather than
/// silently reporting success while leaving `leak.txt` behind. Once `leak.txt` is removed, a
/// second `recover` succeeds and marks the record `rolled_back`.
#[cfg(unix)]
#[test]
fn a_new_hard_link_to_env_swap_created_mid_run_is_never_saved_and_ordinary_files_roll_back() {
    use std::os::unix::fs::MetadataExt;
    let mut r = Root::new("unix-newhardlink");
    let p = r.project();
    let secret = b"API_KEY=sk-fake-newhardlink-secret\n";
    fs::write(p.join(".env.swap"), secret).unwrap();
    let secret_blob = git(&p, &["hash-object", "--no-filters", ".env.swap"]);
    let env_meta_before = fs::symlink_metadata(p.join(".env.swap")).unwrap();
    let line =
        "echo changed > tracked.txt; echo made > ordinary.txt; ln .env.swap leak.txt; sleep 30";
    let bs_pid = r.spawn(&["run", "p", "--", line]);
    wait_until(
        "the job to have created leak.txt hard link and ordinary edits",
        90,
        || {
            let recs = r.records();
            recs.len() == 1
                && !Root::field(&recs[0], "child_pid").is_empty()
                && fs::symlink_metadata(p.join("leak.txt")).is_ok_and(|m| {
                    m.is_file()
                        && m.nlink() == 2
                        && m.dev() == env_meta_before.dev()
                        && m.ino() == env_meta_before.ino()
                })
                && fs::read_to_string(p.join("ordinary.txt")).is_ok_and(|s| s.contains("made"))
                && fs::read_to_string(p.join("tracked.txt")).is_ok_and(|s| s.contains("changed"))
        },
    );
    let rec = r.only_record();
    let id = Root::field(&rec, "id");
    kill_hard(bs_pid);

    let out = r.run(&["recover", &id]);
    let so = text(&out.stdout);
    let se = text(&out.stderr);
    println!("{so}{se}");
    assert_ne!(
        out.status.code(),
        Some(0),
        "leaving a mid-run hard link behind must fail closed as PARTIAL rollback: {so}{se}"
    );
    assert!(so.contains("PARTIAL rollback"), "{so}");
    assert!(
        so.lines().any(|l| l.ends_with(
            "not restored (current copy not captured, left exactly as it is): leak.txt"
        )),
        "leak.txt must be named in not restored: {so}"
    );
    assert!(
        so.lines().any(|l| l
            .contains("hard-linked file rollback refused to save or change, left as it is:")
            && l.contains("leak.txt")),
        "leak.txt must be named as rollback-refused: {so}"
    );
    let after_first = r.only_record();
    assert_eq!(Root::field(&after_first, "status"), "running");
    assert_eq!(Root::field(&after_first, "refused_left"), "leak.txt");
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n",
        "ordinary tracked file restored"
    );
    assert!(
        !p.join("ordinary.txt").exists(),
        "ordinary new file removed on rollback"
    );
    assert_eq!(
        git(
            &p,
            &[
                "show",
                &format!("refs/broadsword/interrupted/{id}/1:ordinary.txt")
            ]
        ),
        "made",
        "ordinary new file was preserved in interrupted ref"
    );
    assert_eq!(fs::read(p.join(".env.swap")).unwrap(), secret);
    let leak_meta = fs::symlink_metadata(p.join("leak.txt")).unwrap();
    assert_eq!(leak_meta.nlink(), 2);
    assert!(!so.contains("sk-fake-newhardlink"), "names only: {so}");
    assert!(
        !se.contains("sk-fake-newhardlink"),
        "names only on stderr too: {se}"
    );
    for rf in [
        format!("refs/broadsword/interrupted/{id}/1"),
        format!("refs/broadsword/interrupted-raw/{id}/1"),
    ] {
        let paths = tree_paths(&p, &rf);
        assert!(
            !paths.iter().any(|f| f == "leak.txt" || f == ".env.swap"),
            "hard-linked file must not be captured in {rf}: {paths:?}"
        );
    }
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
    assert!(
        !git_out(&p, &["cat-file", "-e", &secret_blob])
            .status
            .success(),
        "no loose secret blob written to the object store"
    );

    // Once the operator removes `leak.txt`, a second recover finishes cleanly.
    fs::remove_file(p.join("leak.txt")).unwrap();
    let out2 = r.run(&["recover", &id]);
    let so2 = text(&out2.stdout);
    let se2 = text(&out2.stderr);
    println!("{so2}{se2}");
    assert_eq!(out2.status.code(), Some(0), "{so2}{se2}");
    assert_eq!(Root::field(&r.only_record(), "status"), "rolled_back");
    assert_eq!(fs::read(p.join(".env.swap")).unwrap(), secret);
    assert_eq!(
        fs::symlink_metadata(p.join(".env.swap")).unwrap().nlink(),
        1
    );
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
    assert!(
        !git_out(&p, &["cat-file", "-e", &secret_blob])
            .status
            .success(),
        "secret blob stays absent from the object store after second recover"
    );
    r.children.clear();
}

/// Deterministic zero-sleep helper for Unix end-to-end tests: spawns `broadsword` via
/// `broadsword::scrub::command_in`, uses a FIFO so the child parks deterministically after
/// printing `READY`, kills `broadsword`, waits for its exit, and cleans up without sleeps.
#[cfg(unix)]
struct DeterministicRun {
    dir: PathBuf,
    _fifo_hold: Option<fs::File>,
    child: Option<Child>,
}

#[cfg(unix)]
impl DeterministicRun {
    fn new(name: &str) -> (Self, PathBuf, PathBuf) {
        let scratch = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../scratch");
        let dir = scratch.join(format!("sec-det-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("scratch")).unwrap();
        fs::create_dir_all(dir.join("projects")).unwrap();
        fs::write(dir.join("broadsword.toml"), support::config(&[])).unwrap();

        let p = dir.join("projects/p");
        fs::create_dir_all(p.join("src")).unwrap();
        fs::write(
            p.join("Cargo.toml"),
            "[package]\nname = \"p\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[workspace]\n",
        )
        .unwrap();
        fs::write(p.join("src/lib.rs"), "").unwrap();
        fs::write(p.join("tracked.txt"), "original\n").unwrap();
        fs::write(
            p.join(".gitignore"),
            ".env\n.envrc\n.env.*\n.env-*\n.env_*\n*.log\n",
        )
        .unwrap();
        for a in [
            &["init", "-q"][..],
            &["config", "user.email", "t@t"],
            &["config", "user.name", "t"],
            &["config", "core.autocrlf", "false"],
            &["add", "-A"],
            &["commit", "-q", "-m", "init"],
        ] {
            let out = broadsword::scrub::command_in(&dir, "git")
                .unwrap()
                .args(a)
                .current_dir(&p)
                .env_remove("GIT_DIR")
                .env_remove("GIT_INDEX_FILE")
                .output()
                .unwrap();
            assert!(out.status.success(), "git {a:?}: {}", text(&out.stderr));
        }

        let fifo = dir.join("scratch/hold.fifo");
        let mk = broadsword::scrub::command_in(&dir, "mkfifo")
            .unwrap()
            .arg(&fifo)
            .output()
            .unwrap();
        assert!(mk.status.success(), "mkfifo: {}", text(&mk.stderr));
        // Open O_RDWR so opening never blocks and keeps the writer side open until dropped.
        let hold = fs::OpenOptions::new()
            .read(true)
            .write(true)
            .open(&fifo)
            .unwrap();
        (
            Self {
                dir,
                _fifo_hold: Some(hold),
                child: None,
            },
            p,
            fifo,
        )
    }

    fn git_out(&self, p: &Path, args: &[&str]) -> Output {
        broadsword::scrub::command_in(&self.dir, "git")
            .unwrap()
            .args(args)
            .current_dir(p)
            .env_remove("GIT_DIR")
            .env_remove("GIT_INDEX_FILE")
            .output()
            .unwrap()
    }

    fn git(&self, p: &Path, args: &[&str]) -> String {
        let out = self.git_out(p, args);
        assert!(out.status.success(), "git {args:?}: {}", text(&out.stderr));
        text(&out.stdout).trim().to_string()
    }

    fn run_bs(&self, args: &[&str]) -> Output {
        broadsword::scrub::command_in(&self.dir, bin())
            .unwrap()
            .args(args)
            .current_dir(&self.dir)
            .stdin(Stdio::null())
            .output()
            .unwrap()
    }

    /// Spawn `broadsword run p -- <line>`, wait deterministically for the child to echo `READY`
    /// (zero sleeps), then SIGKILL `broadsword` and wait for its exit. Returns the job id.
    fn run_until_ready_then_kill(&mut self, line: &str) -> String {
        use std::io::{BufRead, BufReader};
        let mut child = broadsword::scrub::command_in(&self.dir, bin())
            .unwrap()
            .args(["run", "p", "--", line])
            .current_dir(&self.dir)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap();
        let pid = child.id();
        let stdout = child.stdout.take().unwrap();
        let mut reader = BufReader::new(stdout);
        let mut saw_ready = false;
        let mut buf = String::new();
        while reader.read_line(&mut buf).unwrap() > 0 {
            if buf.trim() == "READY" {
                saw_ready = true;
                break;
            }
            buf.clear();
        }
        assert!(saw_ready, "child never printed READY before exiting");
        let kill_out = broadsword::scrub::command_in(&self.dir, "kill")
            .unwrap()
            .args(["-KILL", &pid.to_string()])
            .output()
            .unwrap();
        assert!(
            kill_out.status.success(),
            "kill -KILL {pid}: {}",
            text(&kill_out.stderr)
        );
        let _ = child.wait();
        let rec = self.only_record();
        Root::field(&rec, "id")
    }

    fn only_record(&self) -> String {
        let mut v: Vec<(String, String)> = fs::read_dir(self.dir.join("state/jobs"))
            .unwrap()
            .flatten()
            .filter(|e| e.path().extension().is_some_and(|x| x == "rec"))
            .map(|e| {
                (
                    e.file_name().to_string_lossy().into_owned(),
                    fs::read_to_string(e.path()).unwrap(),
                )
            })
            .collect();
        v.sort();
        assert_eq!(v.len(), 1, "{v:?}");
        v.pop().unwrap().1
    }
}

#[cfg(unix)]
impl Drop for DeterministicRun {
    fn drop(&mut self) {
        if let Some(mut c) = self.child.take() {
            let _ = c.kill();
            let _ = c.wait();
        }
        drop(self._fifo_hold.take());
        let _ = fs::remove_dir_all(&self.dir);
    }
}

/// End-to-end regression (AR-K06 blocker 4 — silent checkpoint omission): pre-existing hard links
/// (tracked and untracked) are recorded in `checkpoint_refused`; when replaced mid-run with
/// ordinary files, `broadsword recover` must NOT delete the replacement files as newly created
/// and must exit non-zero with `PARTIAL rollback` instead of false success. Zero sleeps.
#[cfg(unix)]
#[test]
fn pre_existing_hard_link_replaced_mid_run_is_not_deleted_and_recover_fails_closed() {
    let (mut r, p, fifo) = DeterministicRun::new("pre-hl-e2e");
    fs::write(p.join("notes.txt"), "committed notes\n").unwrap();
    r.git(&p, &["add", "notes.txt"]);
    r.git(&p, &["commit", "-q", "-m", "notes"]);

    let secret = b"API_KEY=sk-fake-e2e-pre-hl-secret\n";
    fs::write(p.join(".env.swap"), secret).unwrap();
    let secret_blob = r.git(&p, &["hash-object", "--no-filters", ".env.swap"]);
    fs::remove_file(p.join("notes.txt")).unwrap();
    fs::hard_link(p.join(".env.swap"), p.join("notes.txt")).unwrap();
    fs::hard_link(p.join(".env.swap"), p.join("pre_link.txt")).unwrap();

    let line = format!(
        "echo changed > tracked.txt; echo newfile > ordinary_new.txt; \
         rm pre_link.txt; echo replacement-pre > pre_link.txt; \
         rm notes.txt; echo replacement-notes > notes.txt; \
         echo READY; read _ < '{}'",
        fifo.display()
    );
    let id = r.run_until_ready_then_kill(&line);
    let rec = r.only_record();
    let refused = Root::field(&rec, "checkpoint_refused");
    assert!(
        refused.split('|').any(|f| f == "notes.txt")
            && refused.split('|').any(|f| f == "pre_link.txt"),
        "checkpoint_refused must record pre-existing hard links: {rec}"
    );

    let out = r.run_bs(&["recover", &id]);
    let so = text(&out.stdout);
    let se = text(&out.stderr);
    println!("{so}{se}");
    assert_ne!(
        out.status.code(),
        Some(0),
        "recover must fail closed on checkpoint-refused paths, never false success: {so}{se}"
    );
    assert!(so.contains("PARTIAL rollback"), "{so}");
    assert!(
        se.contains(&format!("broadsword recover --abandon {id}"))
            && !se.contains(&format!("then run `broadsword recover {id}` again")),
        "checkpoint-refused partial rollback should direct to --abandon instead of futile retry: {se}"
    );
    for name in ["notes.txt", "pre_link.txt"] {
        assert!(
            so.lines().any(
                |l| l.contains("hard-linked file the checkpoint refused to save")
                    && l.contains(name)
            ),
            "recover output must name refused path {name}: {so}"
        );
        assert!(
            so.lines().any(|l| l.ends_with(&format!(
                "not restored (current copy not captured, left exactly as it is): {name}"
            ))),
            "recover output must list {name} in not restored: {so}"
        );
    }
    // Replacement ordinary files must NEVER be deleted as newly created!
    assert_eq!(
        fs::read_to_string(p.join("pre_link.txt")).unwrap(),
        "replacement-pre\n"
    );
    assert_eq!(
        fs::read_to_string(p.join("notes.txt")).unwrap(),
        "replacement-notes\n"
    );
    // Ordinary files still roll back cleanly.
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n"
    );
    assert!(!p.join("ordinary_new.txt").exists());
    assert_eq!(Root::field(&r.only_record(), "status"), "running");
    assert_eq!(fs::read(p.join(".env.swap")).unwrap(), secret);
    assert!(!so.contains("sk-fake-e2e-pre-hl") && !se.contains("sk-fake-e2e-pre-hl"));
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
    assert!(
        !r.git_out(&p, &["cat-file", "-e", &secret_blob])
            .status
            .success(),
        "no loose secret blob written to the object store"
    );
}

/// End-to-end regression (AR-K06 blocker 2 — index refs leak staged hard links): staged
/// hard-linked files (both pre-checkpoint and mid-run) must never become reachable from
/// `refs/broadsword/index/*` or `refs/broadsword/interrupted-index/*`, must be safely preserved in
/// the real index during rollback, and must fail closed instead of false success. Zero sleeps.
#[cfg(unix)]
#[test]
fn staged_hard_linked_file_never_reaches_index_or_interrupted_index_refs() {
    let (mut r, p, fifo) = DeterministicRun::new("idx-hl-e2e");
    let secret = b"API_KEY=sk-fake-e2e-staged-hl-secret\n";
    fs::write(p.join(".env.swap"), secret).unwrap();
    fs::hard_link(p.join(".env.swap"), p.join("pre_staged.txt")).unwrap();
    r.git(&p, &["add", "pre_staged.txt"]);
    let secret_blob = r.git(&p, &["rev-parse", ":pre_staged.txt"]);
    let pre_entry = r.git(&p, &["ls-files", "--stage", "pre_staged.txt"]);

    let line = format!(
        "echo changed > tracked.txt; ln .env.swap mid_staged.txt; git add mid_staged.txt; \
         echo ordinary > ok_staged.txt; git add ok_staged.txt; \
         echo READY; read _ < '{}'",
        fifo.display()
    );
    let id = r.run_until_ready_then_kill(&line);
    let mid_entry = r.git(&p, &["ls-files", "--stage", "mid_staged.txt"]);

    let ckpt_idx = format!("refs/broadsword/index/{id}");
    let ckpt_idx_paths = tree_paths(&p, &ckpt_idx);
    assert!(
        !ckpt_idx_paths.iter().any(|f| f == "pre_staged.txt"),
        "pre_staged.txt must not be in {ckpt_idx}: {ckpt_idx_paths:?}"
    );

    let out = r.run_bs(&["recover", &id]);
    let so = text(&out.stdout);
    let se = text(&out.stderr);
    println!("{so}{se}");
    assert_ne!(
        out.status.code(),
        Some(0),
        "recover must fail closed when staged hard links are preserved: {so}{se}"
    );
    assert!(so.contains("PARTIAL rollback"), "{so}");

    let int_idx = format!("refs/broadsword/interrupted-index/{id}/1");
    let int_idx_paths = tree_paths(&p, &int_idx);
    assert!(
        !int_idx_paths
            .iter()
            .any(|f| f == "pre_staged.txt" || f == "mid_staged.txt"),
        "staged hard links must not be in {int_idx}: {int_idx_paths:?}"
    );
    assert!(
        int_idx_paths.iter().any(|f| f == "ok_staged.txt"),
        "ordinary staged file must still be saved in {int_idx}: {int_idx_paths:?}"
    );

    // Real index preserves both staged hard-linked entries safely while rolling back ok_staged.txt.
    assert_eq!(
        r.git(&p, &["ls-files", "--stage", "pre_staged.txt"]),
        pre_entry
    );
    assert_eq!(
        r.git(&p, &["ls-files", "--stage", "mid_staged.txt"]),
        mid_entry
    );
    assert!(
        !r.git(&p, &["ls-files"])
            .lines()
            .any(|f| f == "ok_staged.txt"),
        "ordinary staged file must be unstaged by rollback"
    );
    assert!(!p.join("ok_staged.txt").exists());
    assert_eq!(
        fs::read_to_string(p.join("tracked.txt")).unwrap(),
        "original\n"
    );
    assert_eq!(fs::read(p.join(".env.swap")).unwrap(), secret);
    assert_eq!(Root::field(&r.only_record(), "status"), "running");
    assert!(!so.contains("sk-fake-e2e-staged-hl") && !se.contains("sk-fake-e2e-staged-hl"));
    assert_unreachable_from_broadsword_refs(&p, &secret_blob);
}
