//! Audit SERIOUS #7 (r1:s3c-1, r2:s3c-1): the tree a checkpoint stores for the REAL index must not hold a secret file,
//! however the secret was staged. A throwaway Broadsword root under `scratch/` holds a throwaway Git repo; `.env`,
//! `.env.local`, their 8.3 short names (Windows) and an NTFS stream name (Windows) are force-staged with planted FAKE
//! values, `broadsword run` takes a checkpoint, and the test reads `refs/broadsword/index/<id>` and the checkpoint ref.
//! Never touches the real repo or its `.env`. Everything is deleted afterwards.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

mod support;
use support::bin;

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

struct Root {
    dir: PathBuf,
}

impl Root {
    fn new(name: &str) -> Root {
        let scratch = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../scratch");
        let dir = scratch.join(format!("ckpt-sec-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("scratch")).unwrap();
        fs::create_dir_all(dir.join("projects")).unwrap();
        fs::write(dir.join("broadsword.toml"), support::config(&[])).unwrap();
        Root { dir }
    }

    fn project(&self) -> PathBuf {
        let p = self.dir.join("projects/p");
        fs::create_dir_all(p.join("src")).unwrap();
        fs::write(
            p.join("Cargo.toml"),
            "[package]\nname = \"p\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[workspace]\n",
        )
        .unwrap();
        fs::write(p.join("src/lib.rs"), "").unwrap();
        fs::write(p.join("tracked.txt"), "original\n").unwrap();
        fs::write(p.join(".gitignore"), ".env\n.env.*\n*.log\n").unwrap();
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

    fn run(&self, args: &[&str]) -> Output {
        Command::new(bin())
            .args(args)
            .current_dir(&self.dir)
            .stdin(Stdio::null())
            .output()
            .expect("failed to start broadsword")
    }
}

impl Drop for Root {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

/// The 8.3 short name the file system gave the existing file `p`, or None when it has none.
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

fn say_skipped(what: &str) {
    use std::io::Write;
    let _ = writeln!(
        std::io::stderr(),
        "SKIPPED part of force_staged_secrets_never_reach_the_index_tree: {what}"
    );
}

/// Force-stage `.env`, `.env.local`, and (Windows) their 8.3 aliases and an NTFS stream name; take a checkpoint with
/// `run`; none of those paths, and none of their blobs, may be in the checkpoint's index tree or checkpoint tree.
#[test]
fn force_staged_secrets_never_reach_the_index_tree() {
    let r = Root::new("idx");
    let p = r.project();
    fs::write(p.join(".env"), "API_KEY=sk-fake-ckpt-env\n").unwrap();
    fs::write(p.join(".env.local"), "API_KEY=sk-fake-ckpt-local\n").unwrap();
    git(&p, &["add", "-f", ".env", ".env.local"]);
    let secret_paths: Vec<String> = vec![".env".into(), ".env.local".into()];
    let blobs: Vec<String> = vec![
        git(&p, &["rev-parse", ":.env"]),
        git(&p, &["rev-parse", ":.env.local"]),
    ];

    #[cfg(windows)]
    let (mut secret_paths, mut blobs) = (secret_paths, blobs);
    #[cfg(windows)]
    {
        match (
            short_name(&p.join(".env")),
            short_name(&p.join(".env.local")),
        ) {
            (Some(a), Some(b)) => {
                println!("aliases: .env = {a}, .env.local = {b}");
                git(&p, &["update-index", "--add", &a, &b]);
                secret_paths.extend([a, b]);
            }
            _ => say_skipped("the volume gives files no 8.3 short names"),
        }
        git(&p, &["config", "core.protectNTFS", "false"]);
        if fs::write(p.join(".env:s"), "API_KEY=sk-fake-ckpt-stream\n").is_ok() {
            let blob = git(&p, &["hash-object", "-w", "--no-filters", ".env:s"]);
            git(
                &p,
                &[
                    "update-index",
                    "--add",
                    "--cacheinfo",
                    &format!("100644,{blob},.env:s"),
                ],
            );
            secret_paths.push(".env:s".into());
            blobs.push(blob);
        } else {
            say_skipped("the volume has no NTFS streams");
        }
    }
    #[cfg(not(windows))]
    say_skipped("8.3 short names and NTFS streams exist only on Windows");

    // every secret really is in the real index before the checkpoint (the test is not vacuous)
    let staged = git(&p, &["ls-files", "-s"]);
    for s in &secret_paths {
        assert!(
            staged.lines().any(|l| l.ends_with(&format!("\t{s}"))),
            "{s} is staged before the checkpoint: {staged}"
        );
    }

    let out = r.run(&["run", "p", "--", "echo hi"]);
    let so = text(&out.stdout);
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    let recs: Vec<String> = fs::read_dir(r.dir.join("state/jobs"))
        .unwrap()
        .flatten()
        .filter(|e| e.path().extension().is_some_and(|x| x == "rec"))
        .map(|e| fs::read_to_string(e.path()).unwrap())
        .collect();
    assert_eq!(recs.len(), 1, "{recs:?}");
    let id = recs[0]
        .lines()
        .find_map(|l| l.strip_prefix("id = "))
        .expect("record has an id")
        .to_string();

    for rf in [
        format!("refs/broadsword/index/{id}"),
        format!("refs/broadsword/checkpoints/{id}"),
    ] {
        let paths: Vec<String> = git(&p, &["ls-tree", "-r", "--name-only", "--full-tree", &rf])
            .lines()
            .map(str::to_string)
            .collect();
        assert!(
            paths.iter().any(|f| f == "tracked.txt"),
            "{rf} holds the ordinary files: {paths:?}"
        );
        for s in &secret_paths {
            assert!(
                !paths.iter().any(|f| f == s),
                "secret path {s} is in {rf}: {paths:?}"
            );
        }
    }
    let refs = git(
        &p,
        &["for-each-ref", "--format=%(refname)", "refs/broadsword/"],
    );
    let mut args = vec!["rev-list", "--objects"];
    args.extend(refs.lines());
    let objs = git(&p, &args);
    for b in &blobs {
        assert!(
            !objs.lines().any(|l| l.starts_with(b.as_str())),
            "blob {b} of a secret is reachable from a broadsword ref"
        );
    }
}

/// Finding S1 adversarial test:
/// Plants `id_rsa`, `service-account.json`, `.npmrc`, `.env.local` (plus `.aws/credentials`, `cert.pem`, `secrets.toml`)
/// in a repository, runs checkpoint capture + rollback (both default-off and explicit allow-list opt-in), and proves
/// zero git objects in `git rev-list --objects --all` contain any planted secret path or secret bytes.
#[test]
fn checkpoint_capture_and_rollback_never_store_ssh_keys_credentials_or_npmrc_objects() {
    let planted: &[(&str, &str)] = &[
        ("id_rsa", "SECRET_MARKER_SSH_PRIVATE_KEY_ID_RSA_001\n"),
        (
            "service-account.json",
            "{\"private_key\":\"SECRET_MARKER_GCP_SA_002\"}\n",
        ),
        (
            ".npmrc",
            "//registry.npmjs.org/:_authToken=SECRET_MARKER_NPMRC_003\n",
        ),
        (".env.local", "API_KEY=SECRET_MARKER_DOTENV_LOCAL_004\n"),
        (
            ".aws/credentials",
            "[default]\naws_secret_access_key=SECRET_MARKER_AWS_005\n",
        ),
        ("cert.pem", "SECRET_MARKER_PEM_006\n"),
        ("secrets.toml", "token = \"SECRET_MARKER_TOML_007\"\n"),
    ];

    for opt_in in [false, true] {
        let r = Root::new(if opt_in { "s1-optin" } else { "s1-default" });
        let p = r.project();
        fs::write(
            p.join(".gitignore"),
            "id_rsa\nservice-account.json\n.npmrc\n.env.local\n.aws/\ncert.pem\nsecrets.toml\nkeep.log\n",
        )
        .unwrap();
        git(&p, &["add", ".gitignore"]);
        git(&p, &["commit", "-q", "-m", "ignore secrets"]);

        fs::create_dir_all(p.join(".aws")).unwrap();
        fs::write(p.join("keep.log"), "ordinary ignored content\n").unwrap();
        for (rel, body) in planted {
            fs::write(p.join(rel), body).unwrap();
        }
        if opt_in {
            fs::create_dir_all(r.dir.join("state/checkpoint-ignored")).unwrap();
            fs::write(r.dir.join("state/checkpoint-ignored/p.allow"), "*\n").unwrap();
        }

        // Start a job that edits tracked.txt, then crash-kill it and run recover (checkpoint capture + rollback).
        let line = if cfg!(windows) {
            "echo mutated> tracked.txt & ping -n 30 127.0.0.1 >nul"
        } else {
            "echo mutated > tracked.txt; sleep 30"
        };
        let mut child = Command::new(bin())
            .args(["run", "p", "--", line])
            .current_dir(&r.dir)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .unwrap();
        let read_recs = || -> Vec<String> {
            fs::read_dir(r.dir.join("state/jobs"))
                .ok()
                .into_iter()
                .flatten()
                .flatten()
                .filter(|e| e.path().extension().is_some_and(|x| x == "rec"))
                .filter_map(|e| fs::read_to_string(e.path()).ok())
                .collect()
        };
        let rec_field = |rec: &str, key: &str| -> String {
            rec.lines()
                .find_map(|l| l.strip_prefix(&format!("{key} = ")))
                .unwrap_or("")
                .to_string()
        };
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(60);
        while std::time::Instant::now() < deadline {
            let recs = read_recs();
            if fs::read_to_string(p.join("tracked.txt")).is_ok_and(|s| s.contains("mutated"))
                && recs.len() == 1
                && !rec_field(&recs[0], "child_pid").is_empty()
            {
                break;
            }
            std::thread::sleep(std::time::Duration::from_millis(100));
        }
        let recs = read_recs();
        assert_eq!(recs.len(), 1, "{recs:?}");
        let rec = &recs[0];
        let id = rec_field(rec, "id");
        let ign_ref = rec_field(rec, "checkpoint_ignored");
        if opt_in {
            assert!(
                ign_ref.starts_with("refs/broadsword/checkpoints-ignored/"),
                "opt-in must capture keep.log: {rec}"
            );
            assert_eq!(
                git(&p, &["show", &format!("{ign_ref}:keep.log")]).trim(),
                "ordinary ignored content"
            );
        } else {
            assert!(
                ign_ref.is_empty(),
                "default-off ignored capture must not create checkpoints-ignored: {rec}"
            );
        }

        child.kill().unwrap();
        let _ = child.wait();
        let rec_out = r.run(&["recover", &id]);
        assert_eq!(
            rec_out.status.code(),
            Some(0),
            "{}{}",
            text(&rec_out.stdout),
            text(&rec_out.stderr)
        );
        assert_eq!(
            fs::read_to_string(p.join("tracked.txt")).unwrap(),
            "original\n"
        );

        // Inspect EVERY reachable object in the entire repository (`git rev-list --objects --all`).
        let objs = git(&p, &["rev-list", "--objects", "--all"]);
        for line in objs.lines() {
            let mut parts = line.splitn(2, ' ');
            let sha = parts.next().unwrap();
            let obj_path = parts.next().unwrap_or("");
            for (rel, _) in planted {
                assert!(
                    !obj_path.eq_ignore_ascii_case(rel),
                    "secret path `{rel}` leaked into git object `{line}` (opt_in={opt_in})"
                );
            }
            if git(&p, &["cat-file", "-t", sha]) == "blob" {
                let raw = git_out(&p, &["cat-file", "-p", sha]).stdout;
                let content = String::from_utf8_lossy(&raw);
                for (rel, _) in planted {
                    assert!(
                        !content.contains("SECRET_MARKER_"),
                        "secret bytes for `{rel}` leaked into git blob {sha} (opt_in={opt_in}): {content}"
                    );
                }
            }
        }
    }
}

/// DEVELOPMENT_PLAN "Checkpoint exclusions", with REAL Unix files: `.env.a|b`, `.env.c<LF>d` and `.env.e<CR>f` exist on disk
/// and are force-staged with `git add -f`. A `run` checkpoint must leave every one of them (path and blob) out of the
/// index tree and the checkpoint tree, list them in the record's `secret_skipped` in the escaped list format (`\|` inside
/// a name, then the record's `\\`, `\n` and `\r`), which reads back through `record::decode_list` as the exact names, and
/// leave the real index holding them as it was.
#[cfg(unix)]
#[test]
fn force_staged_real_unix_files_with_delimiter_names_never_reach_the_index_tree() {
    const NAMES: [&str; 3] = [".env.a|b", ".env.c\nd", ".env.e\rf"];
    let r = Root::new("unix-delim");
    let p = r.project();
    let mut blobs = Vec::new();
    for (i, n) in NAMES.iter().enumerate() {
        fs::write(p.join(n), format!("API_KEY=sk-fake-ckpt-unix-{i}\n")).unwrap();
        assert!(p.join(n).is_file(), "a real file named {n:?}");
    }
    let mut add = vec!["add", "-f", "--"];
    add.extend(NAMES);
    git(&p, &add);
    for n in NAMES {
        blobs.push(git(&p, &["rev-parse", &format!(":{n}")]));
    }
    let staged_before = git_out(&p, &["ls-files", "-s", "-z"]).stdout;
    for n in NAMES {
        assert!(
            staged_before
                .split(|b| *b == 0)
                .any(|e| e.ends_with(format!("\t{n}").as_bytes())),
            "{n:?} is staged before the checkpoint"
        );
    }

    let out = r.run(&["run", "p", "--", "echo hi"]);
    let so = text(&out.stdout);
    assert_eq!(out.status.code(), Some(0), "{so}{}", text(&out.stderr));
    let recs: Vec<PathBuf> = fs::read_dir(r.dir.join("state/jobs"))
        .unwrap()
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.extension().is_some_and(|x| x == "rec"))
        .collect();
    assert_eq!(recs.len(), 1, "{recs:?}");
    let raw = fs::read_to_string(&recs[0]).unwrap();
    assert!(
        raw.lines()
            .any(|l| l == r"secret_skipped = .env.a\\|b|.env.c\nd|.env.e\rf"),
        "{raw}"
    );
    let rec = broadsword::record::load(&recs[0]).unwrap();
    assert_eq!(
        broadsword::record::decode_list(rec.get("secret_skipped")),
        NAMES,
        "the escaped list reads back as the exact names"
    );
    let id = rec.id().to_string();
    for rf in [
        format!("refs/broadsword/index/{id}"),
        format!("refs/broadsword/checkpoints/{id}"),
    ] {
        let listed = git_out(
            &p,
            &["ls-tree", "-r", "-z", "--name-only", "--full-tree", &rf],
        );
        assert!(listed.status.success(), "{}", text(&listed.stderr));
        let paths: Vec<String> = text(&listed.stdout)
            .split('\0')
            .filter(|s| !s.is_empty())
            .map(str::to_string)
            .collect();
        assert!(paths.iter().any(|f| f == "tracked.txt"), "{rf}: {paths:?}");
        assert!(
            !paths.iter().any(|f| f.starts_with(".env.")),
            "no secret path in {rf}: {paths:?}"
        );
    }
    let refs = git(
        &p,
        &["for-each-ref", "--format=%(refname)", "refs/broadsword/"],
    );
    let mut args = vec!["rev-list", "--objects"];
    args.extend(refs.lines());
    let objs = git(&p, &args);
    for b in &blobs {
        assert!(
            !objs.lines().any(|l| l.starts_with(b.as_str())),
            "blob {b} of a secret is reachable from a broadsword ref"
        );
    }
    assert_eq!(
        git_out(&p, &["ls-files", "-s", "-z"]).stdout,
        staged_before,
        "the real index is left as it was"
    );
    assert!(!so.contains("sk-fake-ckpt-unix"), "names only: {so}");
    let se = text(&out.stderr);
    assert!(
        !se.contains("sk-fake-ckpt-unix"),
        "names only on stderr too: {se}"
    );
}
