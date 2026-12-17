//! End-to-end tests for `broadsword install`: the real binary installing itself into throwaway roots under scratch/.

use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Output, Stdio};
use std::time::{Duration, Instant};

mod support;
use support::bin;

struct Root {
    dir: PathBuf,
}

impl Root {
    fn new(name: &str, install_dir: &str) -> Root {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../scratch")
            .join(format!("install-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("scratch")).unwrap();
        let toml = support::config(&[("install_dir", &format!("\"{install_dir}\""))]);
        fs::write(dir.join("broadsword.toml"), toml).unwrap();
        let r = Root { dir };
        r.set_note(".");
        r
    }

    /// The note `build`, `test` and `check` keep: which source folder last built the broadsword package.
    fn set_note(&self, source: &str) {
        fs::create_dir_all(self.dir.join("state/build-sources")).unwrap();
        fs::write(
            self.dir.join("state/build-sources/broadsword"),
            format!("{source}\n"),
        )
        .unwrap();
    }

    /// A copy of the test binary at the one place `install` accepts it from: the main root's `<build_dir>/debug/`.
    fn exe(&self) -> String {
        let p = self
            .dir
            .join("build/debug")
            .join(format!("broadsword{}", std::env::consts::EXE_SUFFIX));
        if !p.exists() {
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            // Avoid opening the executable for writing while another test forks.
            // An inherited writer can otherwise make exec fail with ETXTBSY on Linux.
            #[cfg(unix)]
            if fs::hard_link(bin(), &p).is_err() {
                // A private Cargo cache can be on another mount. Open the
                // destination in a separate process so a concurrent fork of
                // the test harness cannot inherit the copy's writable fd.
                let copy = Command::new("cp").arg(bin()).arg(&p).output().unwrap();
                assert!(copy.status.success(), "{copy:?}");
            }
            #[cfg(not(unix))]
            fs::copy(bin(), &p).unwrap();
        }
        p.to_string_lossy().into_owned()
    }

    fn bin_dir(&self) -> PathBuf {
        self.dir.join("build/bin")
    }

    fn target(&self) -> PathBuf {
        self.bin_dir()
            .join(format!("broadsword{}", std::env::consts::EXE_SUFFIX))
    }

    fn run(&self, exe: &str, args: &[&str]) -> Output {
        Command::new(exe)
            .args(args)
            .current_dir(&self.dir)
            // The repair fixture builds its own "broadsword" and must never replace the test driver.
            .env_remove("CARGO_TARGET_DIR")
            .stdin(Stdio::null())
            .output()
            .unwrap()
    }

    /// Names of the leftover copies in the install folder.
    fn old_copies(&self) -> Vec<String> {
        let mut v: Vec<String> = fs::read_dir(self.bin_dir())
            .map(|rd| {
                rd.flatten()
                    .filter_map(|e| e.file_name().into_string().ok())
                    .filter(|n| {
                        n.starts_with("broadsword.old-") || n.starts_with("broadsword.new-")
                    })
                    .collect()
            })
            .unwrap_or_default();
        v.sort();
        v
    }
}

impl Drop for Root {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

fn stdout(o: &Output) -> String {
    String::from_utf8_lossy(&o.stdout).into_owned()
}

#[test]
fn install_copies_the_running_binary_into_install_dir() {
    let r = Root::new("copy", "build/bin");
    assert!(!r.bin_dir().exists());
    let o = r.run(&r.exe(), &["install"]);
    assert_eq!(
        o.status.code(),
        Some(0),
        "{}{}",
        stdout(&o),
        String::from_utf8_lossy(&o.stderr)
    );
    assert!(stdout(&o).starts_with("installed: "), "{}", stdout(&o));
    assert_eq!(
        fs::read(r.target()).unwrap(),
        fs::read(bin()).unwrap(),
        "the installed file is a byte-for-byte copy"
    );
    assert!(
        r.old_copies().is_empty(),
        "no temp file left behind: {:?}",
        r.old_copies()
    );
    // the installed copy works, and installing from it is a no-op
    let o = r.run(r.target().to_str().unwrap(), &["projects"]);
    assert_eq!(o.status.code(), Some(0));
    let o = r.run(r.target().to_str().unwrap(), &["install"]);
    assert_eq!(o.status.code(), Some(0));
    assert!(
        stdout(&o).starts_with("already installed"),
        "{}",
        stdout(&o)
    );
    // installing again over an idle copy replaces it in place
    let o = r.run(&r.exe(), &["install"]);
    assert_eq!(o.status.code(), Some(0));
    assert!(!stdout(&o).contains("renamed"), "{}", stdout(&o));
    assert!(r.old_copies().is_empty());
}

#[test]
fn a_running_copy_is_renamed_aside_and_cleaned_up_by_a_later_install() {
    let r = Root::new("aside", "build/bin");
    assert_eq!(r.run(&r.exe(), &["install"]).status.code(), Some(0));
    // Run the installed copy as an MCP server: wait for `initialize` readiness so we know it holds its exe open.
    let mut holder: Child = Command::new(r.target())
        .arg("mcp")
        .current_dir(&r.dir)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .unwrap();
    {
        let stdin = holder.stdin.as_mut().unwrap();
        writeln!(
            stdin,
            r#"{{"jsonrpc":"2.0","id":1,"method":"initialize","params":{{"protocolVersion":"2025-06-18","capabilities":{{}},"clientInfo":{{"name":"t","version":"0"}}}}}}"#
        )
        .unwrap();
        stdin.flush().unwrap();
    }
    let mut ready_line = String::new();
    BufReader::new(holder.stdout.take().unwrap())
        .read_line(&mut ready_line)
        .unwrap();
    assert!(
        ready_line.contains("protocolVersion"),
        "holder failed to start: {ready_line}"
    );
    assert!(holder.try_wait().unwrap().is_none());

    let o = r.run(&r.exe(), &["install"]);
    assert_eq!(
        o.status.code(),
        Some(0),
        "{}{}",
        stdout(&o),
        String::from_utf8_lossy(&o.stderr)
    );
    assert_eq!(
        fs::read(r.target()).unwrap(),
        fs::read(bin()).unwrap(),
        "the new copy is in place"
    );
    if cfg!(windows) {
        let old = r.old_copies();
        assert_eq!(old.len(), 1, "{old:?}");
        assert!(
            old[0].starts_with("broadsword.old-") && old[0].ends_with(".exe"),
            "{old:?}"
        );
        assert!(
            stdout(&o).contains("renamed to broadsword.old-"),
            "{}",
            stdout(&o)
        );
    }
    assert!(
        holder.try_wait().unwrap().is_none(),
        "the running copy was not disturbed"
    );

    // While the old copy still runs, another install must leave it alone and say so.
    if cfg!(windows) {
        let o = r.run(&r.exe(), &["install"]);
        assert_eq!(o.status.code(), Some(0));
        assert!(stdout(&o).contains("still in use"), "{}", stdout(&o));
        assert_eq!(r.old_copies().len(), 1);
    }

    // Stop the old copy; the next install deletes it.
    holder.kill().unwrap();
    holder.wait().unwrap();
    let deadline = Instant::now() + Duration::from_secs(10);
    let mut last = String::new();
    while Instant::now() < deadline {
        let o = r.run(&r.exe(), &["install"]);
        assert_eq!(o.status.code(), Some(0));
        last = stdout(&o);
        if r.old_copies().is_empty() {
            break;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    assert!(
        r.old_copies().is_empty(),
        "old copy not cleaned up: {:?}\n{last}",
        r.old_copies()
    );
    assert_eq!(fs::read(r.target()).unwrap(), fs::read(bin()).unwrap());
}

#[test]
fn install_refuses_a_binary_last_built_from_a_worktree_and_a_missing_record() {
    let r = Root::new("worktree-built", "build/bin");
    r.set_note("worktrees/broadsword/t-20261117-000000");
    let o = r.run(&r.exe(), &["install"]);
    let err = String::from_utf8_lossy(&o.stderr).into_owned();
    assert_eq!(o.status.code(), Some(1), "{err}");
    assert!(
        err.contains("refusing to install")
            && err.contains("worktrees/broadsword/t-20261117-000000")
            && err.contains("main checkout"),
        "{err}"
    );
    assert!(
        err.contains("build broadsword"),
        "it says what to do instead: {err}"
    );
    assert!(!r.target().exists(), "nothing was copied");
    assert!(
        !r.bin_dir().exists() || fs::read_dir(r.bin_dir()).unwrap().count() == 0,
        "no temp file either"
    );
    // another folder is no better than a worktree
    r.set_note("projects/broadsword");
    assert_eq!(r.run(&r.exe(), &["install"]).status.code(), Some(1));
    // a `run` in the main checkout (which may have built anything) is never installable, even though it names main
    r.set_note("run:.");
    let o = r.run(&r.exe(), &["install"]);
    let err = String::from_utf8_lossy(&o.stderr).into_owned();
    assert_eq!(o.status.code(), Some(1), "{err}");
    assert!(
        err.contains("refusing to install") && err.contains("a `run`"),
        "{err}"
    );
    assert!(!r.target().exists());
    // no note at all: nothing proves it was main's
    fs::remove_file(r.dir.join("state/build-sources/broadsword")).unwrap();
    let o = r.run(&r.exe(), &["install"]);
    assert_eq!(o.status.code(), Some(1));
    assert!(
        String::from_utf8_lossy(&o.stderr).contains("no record"),
        "{}",
        String::from_utf8_lossy(&o.stderr)
    );
    assert!(!r.target().exists());
    // main's note: installs
    r.set_note(".");
    assert_eq!(r.run(&r.exe(), &["install"]).status.code(), Some(0));
    assert!(r.target().is_file());
    // the installed copy itself is exempt from the check (it is a no-op)
    r.set_note("worktrees/broadsword/t-1");
    let o = r.run(r.target().to_str().unwrap(), &["install"]);
    assert_eq!(
        o.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&o.stderr)
    );
    assert!(stdout(&o).starts_with("already installed"));
}

#[test]
fn install_dir_outside_root_is_rejected() {
    let r = Root::new("outside", "../escape");
    let o = r.run(&r.exe(), &["install"]);
    assert_eq!(o.status.code(), Some(1));
    assert!(
        String::from_utf8_lossy(&o.stderr).contains("install_dir"),
        "{}",
        String::from_utf8_lossy(&o.stderr)
    );
    assert!(!r.dir.join("../escape").exists());
}

#[test]
fn install_through_mcp_runs_as_a_child_and_installs_the_server_binary() {
    use std::io::{BufRead, BufReader, Write};
    let r = Root::new("mcp", "build/bin");
    let mut child = Command::new(r.exe())
        .arg("mcp")
        .current_dir(&r.dir)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .unwrap();
    let mut stdin = child.stdin.take().unwrap();
    let mut out = BufReader::new(child.stdout.take().unwrap());
    writeln!(stdin, r#"{{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{{"name":"install","arguments":{{}}}}}}"#).unwrap();
    let mut line = String::new();
    out.read_line(&mut line).unwrap();
    assert!(
        line.contains(r#""isError":false"#) && line.contains("installed: "),
        "{line}"
    );
    assert!(r.target().is_file());
    drop(stdin);
    child.wait().unwrap();
}

/// The note vouches for the binary the main checkout builds into build_dir, not for whatever binary is running `install`.
#[test]
fn install_refuses_a_running_binary_that_is_not_the_main_roots_build_output() {
    let r = Root::new("elsewhere", "build/bin"); // note is `.`
    let o = r.run(bin(), &["install"]); // bin() is not this root's build output (the real build folder, or a job's copy in the real scratch folder)
    assert_eq!(o.status.code(), Some(1));
    let err = String::from_utf8_lossy(&o.stderr);
    assert!(
        err.contains("running binary is") && err.contains("vouches only for"),
        "{err}"
    );
    assert!(!r.target().exists());
}

/// A `run` whose packages cannot be listed (a broken Cargo.toml it repairs) must still leave a mark that `install` refuses,
/// both when a package name can be read (a `run:` note) and when none can (a folder marker).
#[test]
fn install_is_refused_after_a_run_whose_packages_could_not_be_listed() {
    for (broken, want) in [
        (
            "[package]
name = \"broadsword\"
version = 
",
            "a `run`",
        ),
        (
            "not toml
",
            "marker",
        ),
    ] {
        let r = Root::new("runbroken", "build/bin");
        let p = r.dir.clone(); // the project `broadsword` is the root itself
        fs::create_dir_all(p.join("src")).unwrap();
        fs::write(
            p.join(".gitignore"),
            "scratch
build
state
target
",
        )
        .unwrap();
        let good = "[package]
name = \"broadsword\"
version = \"0.0.0\"
edition = \"2021\"

[workspace]
";
        fs::write(r.dir.join("scratch/Cargo.good"), good).unwrap();
        fs::write(
            p.join("src/main.rs"),
            "fn main() {}
",
        )
        .unwrap();
        fs::write(p.join("Cargo.toml"), broken).unwrap();
        for args in [
            &["init", "-q"][..],
            &["config", "user.email", "t@t"],
            &["config", "user.name", "t"],
            &["config", "core.autocrlf", "false"],
            &["add", "-A"],
            &["commit", "-q", "-m", "init"],
        ] {
            assert!(
                Command::new("git")
                    .args(args)
                    .current_dir(&p)
                    .output()
                    .unwrap()
                    .status
                    .success(),
                "git {args:?}"
            );
        }
        // the repair command builds the package `broadsword` into the build folder, so the test must not run from a copy of the
        // binary in that very folder (a running exe cannot be replaced on Windows)
        let exe = bin().to_string(); // note is "." (vouched) before the run
        let good_path = PathBuf::from(
            fs::canonicalize(r.dir.join("scratch/Cargo.good"))
                .unwrap()
                .to_string_lossy()
                .trim_start_matches(r"\\?\"),
        );
        let fix = if cfg!(windows) {
            format!(
                "copy /Y \"{}\" Cargo.toml && cargo build --offline",
                good_path.display()
            )
        } else {
            format!(
                "cp '{}' Cargo.toml && cargo build --offline",
                good_path.display()
            )
        };
        let o = r.run(&exe, &["run", "broadsword", "--", &fix]);
        assert_eq!(
            o.status.code(),
            Some(0),
            "{}{}",
            stdout(&o),
            String::from_utf8_lossy(&o.stderr)
        );
        let o = r.run(&exe, &["install"]);
        assert_eq!(
            o.status.code(),
            Some(1),
            "{}{}",
            stdout(&o),
            String::from_utf8_lossy(&o.stderr)
        );
        let err = String::from_utf8_lossy(&o.stderr).into_owned();
        assert!(
            err.contains("refusing to install") && err.contains(want),
            "{err}"
        );
        assert!(!r.target().exists(), "nothing was copied");
    }
}

#[test]
fn install_outside_build_dir_survives_build_cleanup() {
    let r = Root::new("toolsbin", "tools/bin");
    let exe = r.exe();
    let o = r.run(&exe, &["install"]);
    assert_eq!(
        o.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&o.stderr)
    );
    let installed = r
        .dir
        .join("tools/bin")
        .join(format!("broadsword{}", std::env::consts::EXE_SUFFIX));
    assert!(
        installed.is_file(),
        "installed binary must live under tools/bin"
    );
    // Deleting build/ (simulating `cargo clean`) must leave tools/bin untouched.
    fs::remove_dir_all(r.dir.join("build")).unwrap();
    assert!(
        installed.is_file(),
        "tools/bin binary must survive build/ cleanup"
    );
}
