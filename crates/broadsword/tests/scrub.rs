//! Every child process Broadsword starts gets the scrubbed environment (`src/scrub.rs`), from ONE spawn helper
//! (`scrub::command` / `scrub::command_in`). This test reads every `.rs` file under `src/` and fails on any `Command::new` that is
//! not on the allow-list below, and on an allow-list entry that no longer matches (so the list cannot silently go stale).
//! Comment lines are skipped. The behavioural tests (a planted secret the child must not see) sit next to each spawn site:
//! `scrub.rs`, `git.rs`, `wtgit.rs`, `pause.rs`.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

mod support;

/// (file under src/, text the line contains, how many such lines, why it may start a child without the helper).
const ALLOWED: &[(&str, &str, usize, &str)] = &[
    (
        "scrub.rs",
        "Command::new(program)",
        2,
        "the spawn helper itself: scrub::command and scrub::command_in apply the scrubbed environment",
    ),
    (
        "buildsrc/packages.rs",
        "Command::new(std::env::var(\"CARGO\")",
        1,
        "already scrubbed via scrub::apply (buildsrc::cargo, the cargo factory)",
    ),
    (
        "buildsrc.rs",
        "Command::new(\"cmd\")",
        1,
        "test-only (#[cfg(test)]): makes a junction, no secret reaches it",
    ),
    (
        "job/child.rs",
        "Command::new(\"cmd\")",
        1,
        "already scrubbed via scrub::apply (shell_command's caller, the job step)",
    ),
    (
        "job/child.rs",
        "Command::new(\"sh\")",
        1,
        "already scrubbed via scrub::apply (shell_command's caller, the job step)",
    ),
    (
        "job/teststep.rs",
        "Command::new(&c.copy)",
        1,
        "already scrubbed via scrub::apply (command_for, the copied test executables)",
    ),
    (
        "mcp.rs",
        "Command::new(exe)",
        1,
        "already scrubbed via scrub::apply (run_child, the MCP tool child)",
    ),
    (
        "reviewer.rs",
        "Command::new(program)",
        1,
        "run_cli: scrubbed by its callers' remove list (Secrets::scrub_names, the same rule)",
    ),
    (
        "sys.rs",
        "Command::new(\"taskkill\")",
        1,
        "system binary given only a PID (kill_tree); it reads nothing secret from its environment",
    ),
    (
        "sys.rs",
        "Command::new(\"kill\")",
        1,
        "system binary given only a PID (kill_tree); it reads nothing secret from its environment",
    ),
    (
        "sys.rs",
        "Command::new(\"df\")",
        1,
        "system binary querying POSIX filesystem capacity with cleared env",
    ),
    (
        "sys.rs",
        "Command::new(\"cmd\")",
        1,
        "test-only (#[cfg(test)]): a child that exits at once",
    ),
];

/// Every problem with `sources` ((path relative to src/ with `/`, text) pairs) against `allowed`; empty means all spawns are covered.
fn problems(sources: &[(String, String)], allowed: &[(&str, &str, usize, &str)]) -> Vec<String> {
    let mut out = Vec::new();
    let mut used = vec![0usize; allowed.len()];
    for (file, text) in sources {
        for (n, line) in text.lines().enumerate() {
            let t = line.trim_start();
            if t.starts_with("//") || !line.contains("Command::new") {
                continue;
            }
            match allowed.iter().position(|(f, snippet, _, _)| f == file && line.contains(snippet)) {
                Some(i) => used[i] += 1,
                None => out.push(format!("src/{file}:{}: `Command::new` outside the spawn helper; use scrub::command or scrub::command_in (or allow-list it here with a reason): {}", n + 1, t)),
            }
        }
    }
    for (i, (f, snippet, want, _)) in allowed.iter().enumerate() {
        if used[i] != *want {
            out.push(format!(
                "allow-list entry src/{f} `{snippet}`: expected {want} line(s), found {}",
                used[i]
            ));
        }
    }
    out
}

fn rs_files(dir: &Path, base: &Path, out: &mut Vec<(String, String)>) {
    for e in fs::read_dir(dir).unwrap_or_else(|e| panic!("cannot read {}: {e}", dir.display())) {
        let p: PathBuf = e.unwrap().path();
        if p.is_dir() {
            rs_files(&p, base, out);
        } else if p.extension().is_some_and(|x| x == "rs") {
            let rel = p
                .strip_prefix(base)
                .unwrap()
                .to_string_lossy()
                .replace('\\', "/");
            out.push((rel, fs::read_to_string(&p).unwrap()));
        }
    }
}

#[test]
fn every_command_new_under_src_is_the_helper_or_allow_listed() {
    let src = Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
    let mut sources = Vec::new();
    rs_files(&src, &src, &mut sources);
    let spawns: usize = sources
        .iter()
        .map(|(_, t)| {
            t.lines()
                .filter(|l| !l.trim_start().starts_with("//") && l.contains("Command::new"))
                .count()
        })
        .sum();
    eprintln!(
        "scanned {} files under src/, {} Command::new lines",
        sources.len(),
        spawns
    );
    assert!(
        sources.iter().any(|(f, _)| f == "scrub.rs") && sources.len() > 10,
        "the scan found too few files to mean anything: {}",
        sources.len()
    );
    assert!(
        spawns >= ALLOWED.len(),
        "the scan found only {spawns} Command::new lines"
    );
    let p = problems(&sources, ALLOWED);
    assert!(p.is_empty(), "{}", p.join("\n"));
}

#[test]
fn the_check_fails_on_a_new_spawn_site_and_on_a_stale_entry() {
    let ok = vec![(
        "a.rs".to_string(),
        "let c = Command::new(program);\n// Command::new(\"in a comment\")\n".to_string(),
    )];
    let allowed: &[(&str, &str, usize, &str)] = &[("a.rs", "Command::new(program)", 1, "helper")];
    assert!(
        problems(&ok, allowed).is_empty(),
        "{:?}",
        problems(&ok, allowed)
    );

    let added = vec![(
        "a.rs".to_string(),
        "let c = Command::new(program);\nlet d = std::process::Command::new(\"git\");\n"
            .to_string(),
    )];
    let p = problems(&added, allowed);
    assert_eq!(p.len(), 1, "{p:?}");
    assert!(
        p[0].starts_with("src/a.rs:2: `Command::new` outside the spawn helper"),
        "{p:?}"
    );

    let gone = vec![("a.rs".to_string(), "nothing here\n".to_string())];
    let p = problems(&gone, allowed);
    assert_eq!(
        p,
        ["allow-list entry src/a.rs `Command::new(program)`: expected 1 line(s), found 0"],
        "{p:?}"
    );
}

/// A `run` command sees `BROADSWORD_RUN_HOLDS_BUILD_LOCK=<its job id>:<the run's pid>` (set fresh, replacing an inherited
/// one), and still none of the planted secrets: neither a secret-named variable nor a copy of a `.env` value.
#[test]
fn run_child_sees_lock_marker_but_no_secret() {
    const MARKER: &str = "BROADSWORD_RUN_HOLDS_BUILD_LOCK";
    const API_NAME: &str = "PLANTED_RUNMARK_API_KEY";
    const API_VALUE: &str = "planted-runmark-key-61d0e3";
    const COPY_NAME: &str = "BS_PLANTED_RUNMARK_COPY";
    const DOTENV_VALUE: &str = "planted-runmark-dotenv-9ac4";
    let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../scratch")
        .join(format!("scrub-runmark-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    let p = dir.join("projects/p");
    fs::create_dir_all(p.join("src")).unwrap();
    fs::create_dir_all(dir.join("scratch")).unwrap();
    fs::write(dir.join("broadsword.toml"), support::config(&[])).unwrap();
    fs::write(dir.join(".env"), format!("SOME_SETTING={DOTENV_VALUE}\n")).unwrap();
    fs::write(
        p.join("Cargo.toml"),
        "[package]\nname = \"p\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[workspace]\n",
    )
    .unwrap();
    fs::write(p.join("src/lib.rs"), "").unwrap();
    fs::write(p.join(".gitignore"), "target\n").unwrap();
    for a in [
        &["init", "-q"][..],
        &["config", "user.email", "t@t"],
        &["config", "user.name", "t"],
        &["config", "core.autocrlf", "false"],
        &["add", "-A"],
        &["commit", "-q", "-m", "init"],
    ] {
        let o = Command::new("git")
            .args(a)
            .current_dir(&p)
            .output()
            .unwrap();
        assert!(
            o.status.success(),
            "git {a:?}: {}",
            String::from_utf8_lossy(&o.stderr)
        );
    }
    // the run's command already goes through the system shell (cmd /C on Windows, sh -c elsewhere)
    let dump: &[&str] = if cfg!(windows) { &["set"] } else { &["env"] };
    let o = Command::new(support::bin())
        .args(["run", "p", "--"])
        .args(dump)
        .current_dir(&dir)
        .env(API_NAME, API_VALUE)
        .env(COPY_NAME, DOTENV_VALUE)
        .env(MARKER, "inherited-run:1")
        .stdin(Stdio::null())
        .output()
        .unwrap();
    let out = String::from_utf8_lossy(&o.stdout).into_owned();
    let _ = fs::remove_dir_all(&dir);
    assert_eq!(
        o.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&o.stderr)
    );
    let names: Vec<&str> = out
        .lines()
        .filter_map(|l| l.split_once('=').map(|(k, _)| k.trim()))
        .collect();
    assert!(
        names.iter().any(|k| k.eq_ignore_ascii_case("PATH")),
        "the dump lists no PATH, so it proves nothing"
    );
    for bad in [API_NAME, COPY_NAME, API_VALUE, DOTENV_VALUE, "[REDACTED]"] {
        assert!(
            !out.contains(bad),
            "the run's child saw `{bad}`; its variables: {names:?}"
        );
    }
    let marks: Vec<&str> = out
        .lines()
        .filter_map(|l| l.strip_prefix(&format!("{MARKER}=")))
        .map(str::trim)
        .collect();
    assert_eq!(marks.len(), 1, "exactly one marker line: {marks:?}");
    let (id, pid) = marks[0]
        .rsplit_once(':')
        .unwrap_or_else(|| panic!("marker {:?}", marks[0]));
    assert!(
        id.ends_with("-p-run") && id != "inherited-run",
        "the run's own job id, not the inherited one: {id}"
    );
    assert!(
        pid.parse::<u32>().is_ok_and(|n| n > 1),
        "the run's pid: {pid}"
    );
}

#[test]
fn ssh_auth_sock_and_git_author_committer_are_preserved_in_child_env() {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../scratch")
        .join(format!("scrub-allow-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    let p = dir.join("projects/p");
    fs::create_dir_all(p.join("src")).unwrap();
    fs::create_dir_all(dir.join("scratch")).unwrap();
    fs::write(dir.join("broadsword.toml"), support::config(&[])).unwrap();
    fs::write(
        p.join("Cargo.toml"),
        "[package]\nname = \"p\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[workspace]\n",
    )
    .unwrap();
    fs::write(p.join("src/lib.rs"), "").unwrap();
    for a in [
        &["init", "-q"][..],
        &["config", "user.email", "t@t"],
        &["config", "user.name", "t"],
        &["config", "core.autocrlf", "false"],
        &["add", "-A"],
        &["commit", "-q", "-m", "init"],
    ] {
        let o = Command::new("git")
            .args(a)
            .current_dir(&p)
            .output()
            .unwrap();
        assert!(
            o.status.success(),
            "git {a:?}: {}",
            String::from_utf8_lossy(&o.stderr)
        );
    }

    let dump: &[&str] = if cfg!(windows) { &["set"] } else { &["env"] };
    let o = Command::new(support::bin())
        .args(["run", "p", "--"])
        .args(dump)
        .current_dir(&dir)
        .env("SSH_AUTH_SOCK", "/tmp/ssh-agent.sock")
        .env("GIT_AUTHOR_NAME", "Alice")
        .env("GIT_COMMITTER_EMAIL", "alice@example.com")
        .env("MY_AUTH_SECRET", "should-be-dropped-value")
        .stdin(Stdio::null())
        .output()
        .unwrap();
    let out = String::from_utf8_lossy(&o.stdout).into_owned();
    let _ = fs::remove_dir_all(&dir);
    assert_eq!(
        o.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&o.stderr)
    );
    assert!(out.contains("SSH_AUTH_SOCK=/tmp/ssh-agent.sock"), "{out}");
    assert!(out.contains("GIT_AUTHOR_NAME=Alice"), "{out}");
    assert!(
        out.contains("GIT_COMMITTER_EMAIL=alice@example.com"),
        "{out}"
    );
    assert!(
        !out.contains("MY_AUTH_SECRET"),
        "other *_AUTH* vars still dropped: {out}"
    );
    assert!(!out.contains("should-be-dropped-value"), "{out}");
}
