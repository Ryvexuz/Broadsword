//! End-to-end tests for `tools/call` over `broadsword mcp`: the real binary, talked to over pipes, inside throwaway
//! Broadsword roots under the repo's `scratch/` folder (never the real root, never the real crash sim).

use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use broadsword::json::{parse, J};

mod support;
use support::bin;
static COUNTER: AtomicUsize = AtomicUsize::new(0);

struct Root {
    dir: PathBuf,
}

impl Root {
    fn new(name: &str, out_kb: u64) -> Root {
        let n = COUNTER.fetch_add(1, Ordering::SeqCst);
        let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../scratch")
            .join(format!("mcpcall-{name}-{}-{n}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("scratch")).unwrap();
        fs::create_dir_all(dir.join("projects")).unwrap();
        let toml = support::config(&[("mcp_output_max_kb", &out_kb.to_string())]);
        fs::write(dir.join("broadsword.toml"), toml).unwrap();
        Root { dir }
    }

    /// A tiny library crate `name`; `git` makes it a repository with one commit (`run` needs that).
    fn project(&self, name: &str, lib_rs: &str, git: bool) {
        let p = self.dir.join("projects").join(name);
        fs::create_dir_all(p.join("src")).unwrap();
        fs::write(p.join("Cargo.toml"), format!("[package]\nname = \"{name}\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[workspace]\n")).unwrap();
        fs::write(p.join("src/lib.rs"), lib_rs).unwrap();
        if git {
            fs::write(p.join(".gitignore"), "target\n").unwrap();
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
        }
    }
}

impl Drop for Root {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

const PASSING: &str = "#[cfg(test)] mod t { #[test] fn a() {} #[test] fn b() {} }\n";
const FAILING: &str =
    "#[cfg(test)] mod t { #[test] fn good() {} #[test] fn bad() { panic!(\"no\"); } }\n";

/// A live `broadsword mcp` process. Every stdout line is kept so purity can be checked at the end.
struct Server {
    child: Child,
    stdin: Option<ChildStdin>,
    rx: Receiver<String>,
    all: Arc<Mutex<Vec<String>>>,
    reader: Option<std::thread::JoinHandle<()>>,
    _root: Root,
}

impl Server {
    fn start(root: Root) -> Server {
        Server::start_env(root, &[])
    }

    /// `envs` are added to the server's environment (the test process's own stays).
    fn start_env(root: Root, envs: &[(&str, &str)]) -> Server {
        let mut child = Command::new(bin())
            .env_remove("CARGO_TARGET_DIR")
            .arg("mcp")
            .envs(envs.iter().copied())
            .env_remove("OPENAI_API_KEY")
            .current_dir(&root.dir)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .unwrap();
        let stdin = child.stdin.take();
        let out = child.stdout.take().unwrap();
        let (tx, rx) = mpsc::channel();
        let all = Arc::new(Mutex::new(Vec::new()));
        let all2 = Arc::clone(&all);
        let reader = std::thread::spawn(move || {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                all2.lock().unwrap().push(line.clone());
                if tx.send(line).is_err() {
                    break;
                }
            }
        });
        Server {
            child,
            stdin,
            rx,
            all,
            reader: Some(reader),
            _root: root,
        }
    }

    fn send(&mut self, line: &str) {
        let s = self.stdin.as_mut().expect("stdin already closed");
        writeln!(s, "{line}").unwrap();
        s.flush().unwrap();
    }

    fn recv(&self, secs: u64) -> Option<J> {
        match self.rx.recv_timeout(Duration::from_secs(secs)) {
            Ok(l) => {
                Some(parse(&l).unwrap_or_else(|e| panic!("stdout line is not JSON ({e}): {l}")))
            }
            Err(RecvTimeoutError::Timeout) => None,
            Err(RecvTimeoutError::Disconnected) => panic!("server closed stdout"),
        }
    }

    /// Send a request and wait for the response with the same id.
    fn rpc(&mut self, id: i64, method: &str, params: &str) -> J {
        self.send(&format!(
            r#"{{"jsonrpc":"2.0","id":{id},"method":"{method}","params":{params}}}"#
        ));
        let deadline = Instant::now() + Duration::from_secs(240);
        loop {
            let left = deadline
                .saturating_duration_since(Instant::now())
                .as_secs()
                .max(1);
            let r = self
                .recv(left)
                .unwrap_or_else(|| panic!("no response to {method} {id}"));
            if r.get("id") == Some(&J::Num(id.to_string())) {
                return r;
            }
        }
    }

    fn init(&mut self, version: &str) -> J {
        let r = self.rpc(1, "initialize", &format!(r#"{{"protocolVersion":"{version}","capabilities":{{}},"clientInfo":{{"name":"t","version":"0"}}}}"#));
        self.send(r#"{"jsonrpc":"2.0","method":"notifications/initialized"}"#);
        r
    }

    /// `tools/call`; the whole response (result or error).
    fn tool(&mut self, id: i64, name: &str, args: &str) -> J {
        self.rpc(
            id,
            "tools/call",
            &format!(r#"{{"name":"{name}","arguments":{args}}}"#),
        )
    }

    /// Close stdin, wait for exit, and check that every stdout line was a JSON-RPC message. Returns the exit code.
    fn finish(&mut self) -> i32 {
        self.stdin = None;
        let code = self.child.wait().unwrap().code().unwrap();
        if let Some(r) = self.reader.take() {
            r.join().unwrap();
        }
        for l in self.all.lock().unwrap().iter() {
            let v = parse(l).unwrap_or_else(|e| panic!("stdout line is not JSON ({e}): {l}"));
            assert_eq!(v.get("jsonrpc").and_then(J::str), Some("2.0"), "{l}");
        }
        code
    }
}

impl Drop for Server {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

fn result(r: &J) -> &J {
    r.get("result")
        .unwrap_or_else(|| panic!("expected a result, got {}", r.to_json()))
}

fn is_error(r: &J) -> bool {
    matches!(result(r).get("isError"), Some(J::Bool(true)))
}

fn text(r: &J) -> String {
    let Some(J::Arr(c)) = result(r).get("content") else {
        panic!("no content in {}", r.to_json())
    };
    assert_eq!(c.len(), 1);
    assert_eq!(c[0].get("type").and_then(J::str), Some("text"));
    c[0].get("text").and_then(J::str).unwrap().to_string()
}

fn structured(r: &J) -> &J {
    result(r)
        .get("structuredContent")
        .unwrap_or_else(|| panic!("no structuredContent in {}", r.to_json()))
}

fn exit_code(r: &J) -> String {
    match structured(r).get("exit_code") {
        Some(J::Num(n)) => n.clone(),
        other => panic!("exit_code: {other:?}"),
    }
}

fn err_code(r: &J) -> String {
    match r.get("error").and_then(|e| e.get("code")) {
        Some(J::Num(n)) => n.clone(),
        other => panic!(
            "expected a JSON-RPC error, got {other:?} in {}",
            r.to_json()
        ),
    }
}

/// A slow command for `run`: it outlives any test timeout unless it is killed.
fn slow_command() -> &'static str {
    if cfg!(windows) {
        r#"["ping","-n","40","127.0.0.1"]"#
    } else {
        r#"["sleep","40"]"#
    }
}

#[test]
fn status_runs_through_mcp() {
    let mut s = Server::start(Root::new("status", 1024));
    s.init("2025-06-18");
    let r = s.tool(2, "status", "{}");
    assert!(!is_error(&r), "{}", r.to_json());
    let t = text(&r);
    assert!(
        t.contains("disk:")
            && t.contains("build:")
            && t.contains("paused: no")
            && t.ends_with("exit code: 0"),
        "{t}"
    );
    assert_eq!(exit_code(&r), "0");
    assert_eq!(structured(&r).get("truncated"), Some(&J::Bool(false)));
    assert!(structured(&r)
        .get("stdout")
        .and_then(J::str)
        .unwrap()
        .contains("ram:"));
    assert_eq!(structured(&r).get("stderr").and_then(J::str), Some(""));
    assert_eq!(s.finish(), 0);
}

/// A real child launch for free-text values: a title that starts with `-` and spans two lines goes through the MCP server,
/// the real command line (Windows quoting included) and the child `broadsword task add`, and lands in the board record with
/// whitespace collapsed the way the board does it.
#[test]
fn task_add_through_a_real_server_keeps_a_dash_and_two_line_title_intact() {
    let root = Root::new("freetext", 1024);
    root.project("alpha", PASSING, false);
    let tasks = root.dir.join("state/tasks");
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let r = s.tool(
        2,
        "task_add",
        r#"{"project":"alpha","title":"- fix \"x\"\n  - and   y","claims":["src"]}"#,
    );
    assert!(!is_error(&r), "{}", r.to_json());
    assert_eq!(exit_code(&r), "0", "{}", r.to_json());
    let id = structured(&r)
        .get("stdout")
        .and_then(J::str)
        .unwrap()
        .trim()
        .to_string();
    assert!(id.starts_with("t-"), "{id}");
    let rec = fs::read_to_string(tasks.join(format!("{id}.task"))).unwrap();
    assert!(
        rec.lines().any(|l| l == "title = - fix \"x\" - and y"),
        "title arrived intact, whitespace collapsed:\n{rec}"
    );
    assert_eq!(s.finish(), 0);
}

#[test]
fn projects_runs_in_the_main_root() {
    let root = Root::new("projects", 1024);
    root.project("alpha", PASSING, false);
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let r = s.tool(2, "projects", "{}");
    assert!(!is_error(&r));
    let t = text(&r);
    assert!(t.contains("broadsword\t") && t.contains("alpha\t"), "{t}");
    assert_eq!(s.finish(), 0);
}

#[test]
fn check_passes_and_fails_with_the_job_exit_codes() {
    let root = Root::new("check", 1024);
    root.project("good", PASSING, false);
    root.project("bad", FAILING, false);
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let ok = s.tool(2, "check", r#"{"project":"good"}"#);
    assert!(!is_error(&ok), "{}", ok.to_json());
    assert_eq!(exit_code(&ok), "0");
    assert!(
        text(&ok).contains("test: ok") && text(&ok).ends_with("exit code: 0"),
        "{}",
        text(&ok)
    );
    let bad = s.tool(3, "check", r#"{"project":"bad"}"#);
    assert!(is_error(&bad), "a failing check is isError");
    assert_eq!(exit_code(&bad), "1");
    let t = text(&bad);
    assert!(
        t.contains("test: FAILED") && t.contains("stderr:") && t.ends_with("exit code: 1"),
        "{t}"
    );
    let unknown = s.tool(4, "check", r#"{"project":"nope"}"#);
    assert!(is_error(&unknown));
    assert_eq!(
        exit_code(&unknown),
        "2",
        "an unknown project is exit 2, as documented"
    );
    assert_eq!(s.finish(), 0);
}

#[test]
fn unknown_tool_is_a_protocol_error_and_bad_arguments_are_tool_errors() {
    let mut s = Server::start(Root::new("badargs", 1024));
    s.init("2025-06-18");
    let r = s.tool(2, "nope", "{}");
    assert_eq!(err_code(&r), "-32602");
    assert!(r
        .get("error")
        .and_then(|e| e.get("message"))
        .and_then(J::str)
        .unwrap()
        .contains("Unknown tool: nope"));
    assert_eq!(
        err_code(&s.rpc(3, "tools/call", r#"{"arguments":{}}"#)),
        "-32602"
    );
    for (id, name, args, needle) in [
        (4, "build", "{}", "missing required argument `project`"),
        (
            5,
            "build",
            r#"{"project":7}"#,
            "`project` must be a string, got a number",
        ),
        (
            6,
            "build",
            r#"{"project":"p","bogus":true}"#,
            "unknown argument `bogus`",
        ),
        (7, "status", r#"{"x":1}"#, "takes no arguments"),
        (
            8,
            "run",
            r#"{"project":"p","command":[]}"#,
            "must not be an empty array",
        ),
        (
            9,
            "resume",
            r#"{"force":"yes"}"#,
            "`force` must be a boolean",
        ),
    ] {
        let r = s.tool(id, name, args);
        assert!(is_error(&r), "{name} {args}: {}", r.to_json());
        assert!(text(&r).contains(needle), "{name} {args}: {}", text(&r));
        assert!(
            result(&r).get("structuredContent").is_none(),
            "nothing ran, so there is no exit code to report"
        );
    }
    assert_eq!(s.finish(), 0);
}

#[test]
fn watch_is_refused_and_nothing_runs() {
    let root = Root::new("watch", 1024);
    let dir = root.dir.clone();
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let r = s.tool(2, "watch", "{}");
    assert!(is_error(&r));
    let t = text(&r);
    assert!(
        t.contains("not available over MCP")
            && t.contains("background")
            && t.contains("mcp_callable"),
        "{t}"
    );
    // tools/list lets a caller tell in advance
    let list = s.rpc(3, "tools/list", "{}");
    let Some(J::Arr(tools)) = result(&list).get("tools") else {
        panic!()
    };
    for t in tools {
        let name = t.get("name").and_then(J::str).unwrap();
        let flag = t
            .get("_meta")
            .and_then(|m| m.get("broadsword"))
            .and_then(|b| b.get("mcp_callable"));
        assert_eq!(flag, Some(&J::Bool(name != "watch")), "{name}");
        if name == "watch" {
            assert!(t
                .get("description")
                .and_then(J::str)
                .unwrap()
                .contains("NOT AVAILABLE OVER MCP"));
        }
    }
    assert!(
        !dir.join("scratch/logs/monitor.log").exists(),
        "watch must not have started"
    );
    assert_eq!(s.finish(), 0);
}

#[test]
fn long_output_is_cut_to_its_tail_and_says_so() {
    let mut s = Server::start(Root::new("trunc", 1));
    s.init("2025-06-18");
    let r = s.tool(2, "tools", "{}");
    assert!(!is_error(&r));
    assert_eq!(structured(&r).get("truncated"), Some(&J::Bool(true)));
    let out = structured(&r).get("stdout").and_then(J::str).unwrap();
    assert!(
        out.len() <= 1024 && out.len() > 100,
        "kept {} bytes",
        out.len()
    );
    assert!(
        out.ends_with("prints the registry as JSON.\n"),
        "the END of the output is kept: {out:?}"
    );
    let t = text(&r);
    assert!(
        t.starts_with("[stdout truncated: only its last 1 KB are shown]\n")
            && t.ends_with("exit code: 0"),
        "{t}"
    );
    // and it is complete when it fits
    let mut s2 = Server::start(Root::new("trunc2", 1024));
    s2.init("2025-06-18");
    let full = s2.tool(2, "tools", "{}");
    assert_eq!(structured(&full).get("truncated"), Some(&J::Bool(false)));
    assert!(structured(&full)
        .get("stdout")
        .and_then(J::str)
        .unwrap()
        .starts_with("status "));
    assert_eq!(s.finish() + s2.finish(), 0);
}

#[test]
fn a_paused_root_refuses_check_with_exit_3_through_mcp() {
    let root = Root::new("paused", 1024);
    root.project("good", PASSING, false);
    fs::write(
        root.dir.join("broadsword.paused"),
        "time: now\nfree: 0.5 GB\nreason: test\n",
    )
    .unwrap();
    let dir = root.dir.clone();
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let r = s.tool(2, "check", r#"{"project":"good"}"#);
    assert!(is_error(&r));
    assert_eq!(exit_code(&r), "3");
    let t = text(&r);
    assert!(t.contains("paused") && t.ends_with("exit code: 3"), "{t}");
    assert!(
        !dir.join("build").join("debug").exists(),
        "cargo must not have started"
    );
    // the read-only tools and resume are still available while paused (the job guard only stops jobs)
    let st = s.tool(3, "status", "{}");
    assert!(text(&st).contains("paused: YES"), "{}", text(&st));
    assert_eq!(s.finish(), 0);
}

#[test]
fn structured_content_and_output_schema_follow_the_protocol_version() {
    for v in ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"] {
        let mut s = Server::start(Root::new("ver", 1024));
        let init = s.init(v);
        assert_eq!(
            result(&init).get("protocolVersion").and_then(J::str),
            Some(v)
        );
        let newer = v >= "2025-06-18";
        let r = s.tool(2, "projects", "{}");
        assert!(!is_error(&r));
        assert_eq!(
            result(&r).get("structuredContent").is_some(),
            newer,
            "{v}: structuredContent"
        );
        assert!(
            text(&r).ends_with("exit code: 0"),
            "{v}: the text form is always there"
        );
        let list = s.rpc(3, "tools/list", "{}");
        let Some(J::Arr(tools)) = result(&list).get("tools") else {
            panic!()
        };
        assert_eq!(tools.len(), support::MCP_TOOL_COUNT);
        assert!(
            tools
                .iter()
                .all(|t| t.get("outputSchema").is_some() == newer),
            "{v}: outputSchema"
        );
        assert_eq!(s.finish(), 0, "{v}");
    }
}

#[test]
fn ping_is_answered_and_a_cancel_kills_the_running_call() {
    let root = Root::new("cancel", 1024);
    root.project("p", PASSING, true);
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let t0 = Instant::now();
    s.send(&format!(r#"{{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{{"name":"run","arguments":{{"project":"p","command":{}}}}}}}"#, slow_command()));
    // other requests wait their turn; ping does not
    s.send(r#"{"jsonrpc":"2.0","id":8,"method":"tools/list"}"#);
    s.send(r#"{"jsonrpc":"2.0","id":9,"method":"ping"}"#);
    let first = s
        .recv(20)
        .expect("ping must be answered while the call runs");
    assert_eq!(
        first.get("id"),
        Some(&J::Num("9".into())),
        "the first thing back is the ping, not the call or the list: {}",
        first.to_json()
    );
    assert_eq!(first.get("result"), Some(&J::Obj(vec![])));
    assert!(
        s.recv(1).is_none(),
        "tools/list waits for the call to end, and the call is still running"
    );
    // cancel the call: it is killed and, as the spec says, gets no response; the queued list is then served
    s.send(r#"{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":7,"reason":"test"}}"#);
    let next = s
        .recv(30)
        .expect("the queued tools/list is answered after the cancel");
    assert_eq!(
        next.get("id"),
        Some(&J::Num("8".into())),
        "{}",
        next.to_json()
    );
    assert!(result(&next).get("tools").is_some());
    assert!(
        t0.elapsed() < Duration::from_secs(35),
        "the 40 s command must have been killed"
    );
    assert_eq!(s.rpc(10, "ping", "{}").get("result"), Some(&J::Obj(vec![])));
    // nobody ever answered request 7
    assert!(
        s.all
            .lock()
            .unwrap()
            .iter()
            .all(|l| parse(l).unwrap().get("id") != Some(&J::Num("7".into()))),
        "a cancelled call gets no response"
    );
    assert_eq!(s.finish(), 0);
}

#[test]
fn closing_stdin_during_a_call_still_delivers_its_response() {
    let mut s = Server::start(Root::new("eof", 1024));
    s.send(r#"{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}"#);
    s.send(r#"{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"status","arguments":{}}}"#);
    s.send(r#"{"jsonrpc":"2.0","id":3,"method":"ping"}"#);
    s.stdin = None; // the client hangs up right after asking
    let ids: Vec<String> = (0..3)
        .map(|_| {
            s.recv(30)
                .expect("a response")
                .get("id")
                .map(J::to_json)
                .unwrap()
        })
        .collect();
    // ping is answered during the call, so it may come first; the call response must come, and the queue is drained
    assert!(
        ids.contains(&"2".to_string())
            && ids.contains(&"3".to_string())
            && ids.contains(&"1".to_string()),
        "{ids:?}"
    );
    assert_eq!(s.finish(), 0);
}

#[test]
fn the_pause_hook_lets_read_only_mcp_tools_through() {
    let root = Root::new("hook", 1024);
    fs::write(
        root.dir.join("broadsword.paused"),
        "time: now\nfree: 0.5 GB\nreason: test\n",
    )
    .unwrap();
    let hook = |tool: &str| {
        let mut c = Command::new(bin())
            .env_remove("CARGO_TARGET_DIR")
            .args(["hook", "pre-tool"])
            .current_dir(&root.dir)
            .stdin(Stdio::piped())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .unwrap();
        c.stdin
            .take()
            .unwrap()
            .write_all(format!(r#"{{"tool_name":"{tool}","tool_input":{{}}}}"#).as_bytes())
            .unwrap();
        c.wait().unwrap().code().unwrap()
    };
    for ok in ["status", "tools", "projects", "jobs", "resume", "cleanup"] {
        assert_eq!(
            hook(&format!("mcp__broadsword__{ok}")),
            0,
            "{ok} is allowed while paused"
        );
    }
    for blocked in [
        "build", "test", "check", "run", "recover", "abandon", "watch", "install",
    ] {
        assert_eq!(
            hook(&format!("mcp__broadsword__{blocked}")),
            2,
            "{blocked} is blocked while paused"
        );
    }
    assert_eq!(hook("mcp__other__status"), 2);
}

fn print_env_args() -> &'static str {
    if cfg!(windows) {
        r#"["set"]"#
    } else {
        r#"["env"]"#
    }
}

#[test]
fn the_tool_child_gets_a_scrubbed_environment_and_its_output_is_redacted() {
    let root = Root::new("scrub", 1024);
    root.project("p", PASSING, true);
    fs::write(root.dir.join(".env"), "FAKE_TOKEN=zzsecretvalue123\n").unwrap(); // a fake .env in the throwaway root
    let dir = root.dir.clone();
    let mut s = Server::start_env(
        root,
        &[
            ("SOME_API_KEY", "zzsecretvalue123"),
            ("CONTAINS_IT", "prefix-zzsecretvalue123-suffix"),
            ("HARMLESS", "ok"),
        ],
    );
    s.init("2025-06-18");
    // the job's own environment: the harmless variable arrives, the secrets do not
    let r = s.tool(
        2,
        "run",
        &format!(r#"{{"project":"p","command":{}}}"#, print_env_args()),
    );
    let t = text(&r);
    assert_eq!(exit_code(&r), "0", "{t}");
    assert!(t.lines().any(|l| l.trim_end() == "HARMLESS=ok"), "{t}");
    assert!(
        !t.contains("SOME_API_KEY")
            && !t.contains("CONTAINS_IT")
            && !t.contains("zzsecretvalue123"),
        "{t}"
    );
    // a command that prints the .env file: the value comes back redacted
    let show = if cfg!(windows) {
        r#"["type","..\\..\\.env"]"#
    } else {
        r#"["cat","../../.env"]"#
    };
    let r = s.tool(3, "run", &format!(r#"{{"project":"p","command":{show}}}"#));
    let t = text(&r);
    assert_eq!(exit_code(&r), "0", "{t}");
    assert!(t.contains("[REDACTED]"), "{t}");
    assert!(!t.contains("zzsecretvalue123"), "{t}");
    assert!(
        !structured(&r).to_json().contains("zzsecretvalue123"),
        "structuredContent must be redacted too"
    );
    assert_eq!(s.finish(), 0);
    // nothing written under this root's scratch holds the value: not the MCP log, not a job log
    fn scan(d: &Path, hits: &mut Vec<PathBuf>) {
        for e in fs::read_dir(d).into_iter().flatten().flatten() {
            let p = e.path();
            if p.is_dir() {
                scan(&p, hits);
            } else if fs::read(&p)
                .is_ok_and(|b| String::from_utf8_lossy(&b).contains("zzsecretvalue123"))
            {
                hits.push(p);
            }
        }
    }
    let mut hits = Vec::new();
    scan(&dir.join("scratch"), &mut hits);
    assert!(
        hits.is_empty(),
        "files under scratch hold the secret: {hits:?}"
    );
}

#[test]
fn a_cancel_removes_a_queued_call_and_an_unknown_id_is_ignored() {
    let root = Root::new("qcancel", 1024);
    root.project("p", PASSING, true);
    let dir = root.dir.clone();
    let mut s = Server::start(root);
    s.init("2025-06-18");
    s.send(&format!(r#"{{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{{"name":"run","arguments":{{"project":"p","command":{}}}}}}}"#, slow_command()));
    // queued behind the running call, then cancelled before it could start
    s.send(r#"{"jsonrpc":"2.0","id":8,"method":"tools/call","params":{"name":"check","arguments":{"project":"p"}}}"#);
    s.send(r#"{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":8,"reason":"test"}}"#);
    s.send(r#"{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":4242,"reason":"never seen"}}"#);
    let log_path = dir.join("scratch/logs/mcp.log");
    let wait_start = Instant::now();
    while wait_start.elapsed() < Duration::from_secs(5) {
        let log_now = fs::read_to_string(&log_path).unwrap_or_default();
        if log_now.contains("queued request: removed from the queue")
            && log_now.contains("unknown id): ignored")
        {
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    s.send(r#"{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":7}}"#);
    assert_eq!(s.rpc(10, "ping", "{}").get("result"), Some(&J::Obj(vec![])));
    assert_eq!(s.finish(), 0);
    let ids: Vec<String> = s
        .all
        .lock()
        .unwrap()
        .iter()
        .filter_map(|l| parse(l).unwrap().get("id").map(J::to_json))
        .collect();
    assert!(
        !ids.contains(&"7".to_string()) && !ids.contains(&"8".to_string()),
        "a cancelled request gets no response: {ids:?}"
    );
    let log = fs::read_to_string(dir.join("scratch/logs/mcp.log")).unwrap();
    assert!(
        log.contains("queued request: removed from the queue"),
        "{log}"
    );
    assert!(log.contains("unknown id): ignored"), "{log}");
    // the check never ran: no job log for it (the cancelled `run` may have left its own)
    let jobs: Vec<String> = fs::read_dir(dir.join("scratch/logs/jobs"))
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .collect();
    assert!(jobs.iter().all(|n| !n.contains("-check")), "{jobs:?}");
    let recs: Vec<String> = fs::read_dir(dir.join("state/jobs"))
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| fs::read_to_string(e.path()).unwrap_or_default())
        .collect();
    assert!(
        recs.iter()
            .all(|r| !r.lines().any(|l| l.trim() == "kind = check")),
        "no job record for a check: {recs:?}"
    );
}

#[test]
fn read_only_tool_responds_while_mutating_call_runs() {
    let root = Root::new("concurrent-ro", 1024);
    root.project("p", PASSING, true);
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let t0 = Instant::now();
    s.send(&format!(
        r#"{{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{{"name":"run","arguments":{{"project":"p","command":{}}}}}}}"#,
        slow_command()
    ));
    s.send(r#"{"jsonrpc":"2.0","id":8,"method":"tools/call","params":{"name":"status","arguments":{}}}"#);
    let first = s
        .recv(15)
        .expect("read-only `status` must answer while mutating `run` is still running");
    assert_eq!(
        first.get("id"),
        Some(&J::Num("8".into())),
        "{}",
        first.to_json()
    );
    assert!(!is_error(&first), "{}", first.to_json());
    let t = text(&first);
    assert!(t.contains("disk:") && t.contains("build:"), "{t}");
    assert!(
        t0.elapsed() < Duration::from_secs(15),
        "`status` must not wait for the 40 s `run` command, took {:?}",
        t0.elapsed()
    );
    // Cancel the long mutating call so the test completes quickly and cleanly.
    s.send(r#"{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":7,"reason":"test"}}"#);
    assert_eq!(s.rpc(9, "ping", "{}").get("result"), Some(&J::Obj(vec![])));
    assert_eq!(s.finish(), 0);
}

// A native child captures argv as NUL-delimited UTF-8. No shell, console or
// command display formatting participates in the measurement.
fn argv_probe(mcp: bool) {
    let root = Root::new("argv", 1024);
    root.project("p", PASSING, true);
    let dir = root.dir.clone();
    let project = dir.join("projects/p");
    fs::write(
        project.join("src/main.rs"),
        r#"
fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    std::fs::write("actual.argv", args.join("\0")).unwrap();
    std::fs::write("actual.argc", args.len().to_string()).unwrap();
}
"#,
    )
    .unwrap();
    let build = Command::new(bin())
        .env_remove("CARGO_TARGET_DIR")
        .args(["build", "p"])
        .current_dir(&dir)
        .output()
        .unwrap();
    assert!(build.status.success(), "{build:?}");
    let mut server = if mcp { Some(Server::start(root)) } else { None };
    if let Some(s) = server.as_mut() {
        s.init("2025-06-18");
    }
    let expected = [
        "two words",
        "",
        "  padded  ",
        "🧪 café 漢字",
        "left\"right",
        r#"a path with space\"#,
        r#"slash\\\"quoted"#,
        "--",
        "%CD%",
        ">redirected.txt",
        "--token",
        "synthetic display control",
        "",
    ];
    let suffix = std::env::consts::EXE_SUFFIX;
    for (index, name) in ["recorder", "argument recorder"].iter().enumerate() {
        let exe = format!("{name}{suffix}");
        fs::copy(
            dir.join(format!("build/debug/p{suffix}")),
            project.join(&exe),
        )
        .unwrap();
        let program = format!(".{}{exe}", std::path::MAIN_SEPARATOR);
        let mut args = vec![program.as_str()];
        args.extend(expected);
        if let Some(s) = server.as_mut() {
            let json = J::Arr(args.iter().map(|v| J::Str((*v).to_string())).collect())
                .to_json()
                .replace('🧪', r"\ud83e\uddea");
            let reply = s.tool(
                index as i64 + 2,
                "run",
                &format!(r#"{{"project":"p","command":{json}}}"#),
            );
            assert_eq!(exit_code(&reply), "0", "{}", text(&reply));
        } else {
            let output = Command::new(bin())
                .env_remove("CARGO_TARGET_DIR")
                .args(["run", "p", "--"])
                .args(&args)
                .current_dir(&dir)
                .output()
                .unwrap();
            assert!(output.status.success(), "{output:?}");
        }
        let actual = fs::read_to_string(project.join("actual.argv")).unwrap();
        let captured: Vec<_> = actual.split('\0').collect();
        eprintln!("mcp={mcp} program={program:?} intended={expected:?} received={captured:?}");
        assert_eq!(captured, expected);
        assert!(!project.join("redirected.txt").exists());
        fs::remove_file(project.join("actual.argv")).unwrap();

        // The display is a redacted JSON array. It must not become argv.
        let mut display = args.clone();
        let sensitive = display.len() - 2;
        display[sensitive] = "[REDACTED]";
        let records: Vec<_> = fs::read_dir(dir.join("state/jobs"))
            .unwrap()
            .map(|r| broadsword::record::load(&r.unwrap().path()).unwrap())
            .filter(|r| r.get("kind") == "run")
            .collect();
        assert_eq!(records.len(), index + 1);
        let shown = J::Arr(display.iter().map(|v| J::Str((*v).to_string())).collect());
        assert!(records
            .iter()
            .any(|r| r.get("command_mode") == "argv" && parse(r.get("command")).unwrap() == shown));
        assert!(records
            .iter()
            .all(|r| !r.get("command").contains("synthetic display control")));
    }
    if let Some(s) = server.as_mut() {
        assert_eq!(s.finish(), 0);
    } else {
        let invoke = |args: &[&str]| {
            let output = Command::new(bin())
                .env_remove("CARGO_TARGET_DIR")
                .args(["run", "p", "--"])
                .args(args)
                .current_dir(&dir)
                .output()
                .unwrap();
            assert!(output.status.success(), "{output:?}");
        };
        // A single argument remains a trusted shell line. It needs shell
        // quotes around an executable path with spaces even without args.
        invoke(&[&format!(
            r#"".{}argument recorder{suffix}""#,
            std::path::MAIN_SEPARATOR
        )]);
        assert_eq!(
            fs::read_to_string(project.join("actual.argc")).unwrap(),
            "0"
        );
        assert_eq!(fs::read(project.join("actual.argv")).unwrap().len(), 0);
        // Cargo owns the manifest flag. Its child receives the literal tail.
        invoke(&[
            "cargo",
            "run",
            "--offline",
            "--manifest-path",
            "Cargo.toml",
            "--",
            "",
            "a\"b",
        ]);
        assert_eq!(
            fs::read_to_string(project.join("actual.argc")).unwrap(),
            "2"
        );
        assert_eq!(
            fs::read_to_string(project.join("actual.argv")).unwrap(),
            "\0a\"b"
        );
    }
}

#[test]
fn run_argv_through_real_cli() {
    argv_probe(false);
}

#[test]
fn run_argv_through_real_mcp() {
    argv_probe(true);
}

#[test]
fn run_argv_invalid_calls_create_no_job() {
    let root = Root::new("argv-invalid", 1024);
    root.project("p", PASSING, true);
    let dir = root.dir.clone();
    let mut s = Server::start(root);
    s.init("2025-06-18");
    for (n, bad) in [
        r#"[""]"#,
        r#"["   ","x"]"#,
        r#"["echo","a\u0000b"]"#,
        r#"["echo",null]"#,
        r#"["echo",9]"#,
        "[]",
        r#""echo""#,
    ]
    .iter()
    .enumerate()
    {
        let reply = s.tool(
            2 + n as i64,
            "run",
            &format!(r#"{{"project":"p","command":{bad}}}"#),
        );
        assert!(is_error(&reply), "{bad}: {}", text(&reply));
        assert!(
            result(&reply).get("structuredContent").is_none(),
            "{bad}: {}",
            text(&reply)
        );
        for path in ["state/jobs", "scratch/logs/jobs"] {
            let folder = dir.join(path);
            assert!(
                !folder.exists() || fs::read_dir(folder).unwrap().next().is_none(),
                "{bad}"
            );
        }
    }
    assert_eq!(s.finish(), 0);
}

#[test]
fn run_argv_preserves_shell_lines_and_the_manifest_guard() {
    let root = Root::new("argv-shell", 1024);
    root.project("p", PASSING, true);
    let dir = root.dir.join("projects/p");
    let mut s = Server::start(root);
    s.init("2025-06-18");
    let explicit = if cfg!(windows) {
        r#"["cmd.exe","/C","echo explicit>explicit.txt"]"#
    } else {
        r#"["sh","-c","echo explicit>explicit.txt"]"#
    };
    for (id, command, name) in [
        (2, r#"["echo single>single.txt"]"#, "single"),
        (3, explicit, "explicit"),
    ] {
        let reply = s.tool(
            id,
            "run",
            &format!(r#"{{"project":"p","command":{command}}}"#),
        );
        assert_eq!(exit_code(&reply), "0", "{}", text(&reply));
        assert_eq!(
            fs::read_to_string(dir.join(format!("{name}.txt")))
                .unwrap()
                .trim(),
            name
        );
    }
    if cfg!(windows) {
        let reply = s.tool(
            4,
            "run",
            r#"{"project":"p","command":["echo","%CARGO_TARGET_DIR%"]}"#,
        );
        assert_eq!(exit_code(&reply), "0", "{}", text(&reply));
        assert!(
            text(&reply)
                .lines()
                .any(|line| line.trim_end().ends_with(r"\build")
                    && !line.starts_with("build manifest:")),
            "{}",
            text(&reply)
        );
    }
    let allowed=s.tool(5,"run",r#"{"project":"p","command":["cargo","metadata","--format-version","1","--offline","--manifest-path","Cargo.toml"]}"#);
    assert_eq!(exit_code(&allowed), "0", "{}", text(&allowed));
    let refused = s.tool(
        6,
        "run",
        r#"{"project":"p","command":["cargo","metadata","--manifest-path","Cargo.toml extra"]}"#,
    );
    assert_eq!(exit_code(&refused), "1", "{}", text(&refused));
    assert!(
        text(&refused).contains("refusing run: cannot resolve --manifest-path"),
        "{}",
        text(&refused)
    );
    assert_eq!(s.finish(), 0);
}

mod cancellation {
    use super::*;
    use broadsword::sys;

    fn add(id: &str, title: &str) -> String {
        format!(
            r#"{{"jsonrpc":"2.0","id":{id},"method":"tools/call","params":{{"name":"task_add","arguments":{{"project":"p","title":"{title}","claims":["{title}.txt"]}}}}}}"#
        )
    }

    fn cancel(id: u32) -> String {
        format!(
            r#"{{"jsonrpc":"2.0","method":"notifications/cancelled","params":{{"requestId":{id}}}}}"#
        )
    }

    fn titles(s: &Server) -> Vec<String> {
        let dir = s._root.dir.join("state/tasks");
        if !dir.exists() {
            return vec![];
        }
        let mut found: Vec<_> = fs::read_dir(dir)
            .unwrap()
            .map(|e| e.unwrap().path())
            .filter(|p| p.extension().is_some_and(|e| e == "task"))
            .map(|p| {
                fs::read_to_string(p)
                    .unwrap()
                    .lines()
                    .find_map(|l| l.strip_prefix("title = "))
                    .expect("task title")
                    .to_owned()
            })
            .collect();
        found.sort();
        found
    }

    fn replies(s: &Server) -> Vec<J> {
        s.all
            .lock()
            .unwrap()
            .iter()
            .map(|line| parse(line).unwrap())
            .collect()
    }

    // Use recorded process identities, not a guessed delay or a check for missing output alone.
    fn running() -> (Server, [(u32, u64); 2]) {
        let root = Root::new("id-owner", 1024);
        let p = root.dir.join("projects/p");
        fs::create_dir_all(&p).unwrap();
        fs::write(
            p.join("tree.py"),
            r#"import os, pathlib, subprocess, sys, time
if sys.argv[1] == 'parent':
    subprocess.Popen([sys.executable, '-I', '-B', __file__, 'leaf'])
pathlib.Path(sys.argv[1]).write_text(str(os.getpid()))
time.sleep(12)
pathlib.Path(sys.argv[1] + '-survived').write_text('finished')
"#,
        )
        .unwrap();
        root.project("p", PASSING, true);
        let mut s = Server::start(root);
        s.init("2025-06-18");
        let python = if cfg!(windows) { "python" } else { "python3" };
        s.send(&format!(r#"{{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{{"name":"run","arguments":{{"project":"p","command":["{python}","-I","-B","tree.py","parent"]}}}}}}"#));
        let deadline = Instant::now() + Duration::from_secs(15);
        let identities = ["parent", "leaf"].map(|name| loop {
            if let Some(identity) = fs::read_to_string(p.join(name))
                .ok()
                .and_then(|raw| raw.parse::<u32>().ok())
                .and_then(|pid| sys::start_time(pid).map(|start| (pid, start)))
            {
                break identity;
            }
            assert!(Instant::now() < deadline, "{name} did not start");
            std::thread::sleep(Duration::from_millis(10));
        });
        (s, identities)
    }

    fn assert_stopped(s: &Server, ids: [(u32, u64); 2]) {
        for (pid, start) in ids {
            assert!(!sys::is_alive(pid, Some(start)), "child {pid} still alive");
        }
        for file in ["parent-survived", "leaf-survived"] {
            assert!(
                !s._root.dir.join("projects/p").join(file).exists(),
                "{file}"
            );
        }
        assert!(replies(s)
            .iter()
            .all(|v| v.get("id") != Some(&J::Num("7".into()))));
    }

    #[test]
    fn k02_active_and_queued_ids_do_not_admit_duplicates() {
        let (mut s, ids) = running();
        s.send(&add("8", "queued"));
        s.send(&add("7", "duplicate-active"));
        s.send(&add("8", "duplicate-pending"));
        s.send(r#"{"jsonrpc":"2.0","method":"tools/call","id":7,"params":{"name":"status"}}"#);
        s.send(r#"{"jsonrpc":"2.0","method":"ping","id":8}"#);
        s.send(r#"{"jsonrpc":"1.0","method":"ping","id":7}"#);
        s.send(r#"{"jsonrpc":"2.0","id":8}"#);
        s.send(r#"{"jsonrpc":"2.0","id":7,"result":{}}"#); // an actual response is ignored
        s.send(&add(r#""7""#, "string-id"));
        s.send(&add("9", "wanted"));
        s.send(&cancel(8));
        assert_eq!(result(&s.rpc(10, "ping", "{}")), &J::Obj(vec![]));
        s.send(&cancel(7));
        let reply = loop {
            let r = s.recv(20).expect("unrelated task must complete");
            if r.get("id") == Some(&J::Num("9".into())) {
                break r;
            }
        };
        assert!(!is_error(&reply));
        s.send(&cancel(9)); // late, after the result
        assert_eq!(result(&s.rpc(9, "ping", "{}")), &J::Obj(vec![]));
        assert_eq!(s.finish(), 0);
        assert_eq!(titles(&s), ["string-id", "wanted"]);
        assert_stopped(&s, ids);
        let all = replies(&s);
        assert_eq!(
            all.iter()
                .filter(|v| v.get("id") == Some(&J::Null) && err_code(v) == "-32600")
                .count(),
            6
        );
        let answered: Vec<_> = all
            .iter()
            .filter_map(|v| v.get("id"))
            .filter(|id| **id != J::Null)
            .map(J::to_json)
            .collect();
        assert_eq!(answered, ["1", "10", r#""7""#, "9", "9"]);
    }

    #[test]
    fn k02_buffered_cancel_beats_handoff_after_active_cancellation() {
        let (mut s, ids) = running();
        s.send(&add("8", "pending"));
        s.send(r#"{"jsonrpc":"1.0","method":"notifications/cancelled","params":{"requestId":7}}"#);
        assert_eq!(
            err_code(&s.recv(10).expect("invalid notification")),
            "-32600"
        );
        for (pid, start) in ids {
            assert!(
                sys::is_alive(pid, Some(start)),
                "malformed cancellation killed {pid}"
            );
        }
        s.send(&[cancel(7), cancel(8)].join("\n"));
        assert_eq!(result(&s.rpc(9, "ping", "{}")), &J::Obj(vec![]));
        assert_eq!(s.finish(), 0);
        assert_stopped(&s, ids);
        assert!(titles(&s).is_empty());
        assert_eq!(replies(&s).len(), 3); // initialize, invalid notification, ping
    }

    #[test]
    fn k02_read_only_active_and_queued_ids_block_mutating_collisions() {
        let root = Root::new("ro-id", 1024);
        root.project("p", PASSING, false);
        let mut s = Server::start(root);
        s.init("2025-06-18");
        let read = |id, name| {
            format!(
                r#"{{"jsonrpc":"2.0","id":{id},"method":"tools/call","params":{{"name":"{name}","arguments":{{}}}}}}"#
            )
        };
        s.send(
            &[
                read(21, "status"),
                read(22, "projects"),
                read(23, "task_list"),
                add("21", "bad-active"),
                add("22", "bad-pending"),
                read(22, "projects"),
                cancel(22),
                cancel(21),
            ]
            .join("\n"),
        );
        assert_eq!(result(&s.rpc(24, "ping", "{}")), &J::Obj(vec![]));
        assert_eq!(s.finish(), 0);
        assert!(titles(&s).is_empty());
        let all = replies(&s);
        assert_eq!(
            all.iter()
                .filter(|v| v.get("id") == Some(&J::Null) && err_code(v) == "-32600")
                .count(),
            3
        );
        assert_eq!(
            all.iter()
                .filter(|v| v.get("id") == Some(&J::Num("23".into())) && !is_error(v))
                .count(),
            1
        );
        assert_eq!(all.len(), 6);
        let log = fs::read_to_string(s._root.dir.join("scratch/logs/mcp.log")).unwrap();
        assert!(log.contains("projects queued for"), "{log}");
        assert!(!log.contains("projects dispatched"), "{log}");
    }

    #[test]
    fn k02_full_queue_keeps_control_traffic_and_admitted_order() {
        let (mut s, ids) = running();
        for id in 3000..3256 {
            s.send(&format!(r#"{{"jsonrpc":"2.0","id":{id},"method":"tools/call","params":{{"name":"unavailable"}}}}"#));
        }
        s.send(r#"{"jsonrpc":"2.0","method":"ping","id":90}"#);
        s.send(&add("91", "overflow"));
        s.send(&cancel(3050));
        s.send(&cancel(7));
        assert_eq!(result(&s.rpc(92, "ping", "{}")), &J::Obj(vec![]));
        assert_eq!(s.finish(), 0);
        let all = replies(&s);
        assert_eq!(all[1].get("id"), Some(&J::Num("90".into())));
        assert_eq!(result(&all[1]), &J::Obj(vec![]));
        assert_eq!(all[2].get("id"), Some(&J::Num("91".into())));
        assert_eq!(err_code(&all[2]), "-32000");
        assert!(titles(&s).is_empty());
        assert_stopped(&s, ids);
        let queued: Vec<_> = all
            .iter()
            .skip(3)
            .filter(|v| v.get("id") != Some(&J::Num("92".into())))
            .map(|v| {
                assert_eq!(err_code(v), "-32602");
                v.get("id").unwrap().to_json().parse::<i32>().unwrap()
            })
            .collect();
        assert_eq!(
            queued,
            (3000..3256).filter(|&id| id != 3050).collect::<Vec<_>>()
        );
    }
}

mod input_parity {
    use super::*;

    fn pair(cli: &[&str], tool: &str, arguments: &str, field: &str, code: i32) {
        let root = Root::new("input-parity", 128);
        root.project("p", PASSING, false);
        let out = Command::new(bin())
            .env_remove("CARGO_TARGET_DIR")
            .args(cli)
            .current_dir(&root.dir)
            .output()
            .unwrap();
        let mut s = Server::start(root);
        s.init("2025-06-18");
        let reply = s.tool(2, tool, arguments);
        assert_eq!(s.finish(), 0);
        assert_eq!(out.status.code(), Some(code));
        let stderr = String::from_utf8(out.stderr).unwrap();
        let first = stderr.lines().next().expect("field diagnostic");
        let msg = text(&reply);
        assert!(is_error(&reply), "{msg}");
        assert!(msg.contains(field), "{msg}");
        assert!(
            first.contains(field) && !first.starts_with("usage:"),
            "{first}"
        );
        if code == 64 {
            assert!(out.stdout.is_empty());
            assert!(stderr.contains("usage: broadsword <command>"));
            assert!(reply
                .get("result")
                .unwrap()
                .get("structuredContent")
                .is_none());
        } else {
            assert_eq!(exit_code(&reply), code.to_string());
        }
        for dir in ["state/tasks", "state/jobs"] {
            let path = s._root.dir.join(dir);
            assert!(
                !path.exists() || fs::read_dir(&path).unwrap().next().is_none(),
                "{dir}"
            );
        }
    }

    macro_rules! invalid {
        ($test:ident, $args:expr, $name:literal, $json:literal, $field:literal) => {
            #[test]
            fn $test() {
                pair($args, $name, $json, $field, 64);
            }
        };
    }

    invalid!(
        k03_title,
        &["task", "add", "p", "--claim", "x"],
        "task_add",
        r#"{"project":"p","claims":["x"]}"#,
        "title"
    );
    invalid!(
        k03_claims,
        &["task", "add", "p", "--title", "x"],
        "task_add",
        r#"{"project":"p","title":"x"}"#,
        "claims"
    );
    invalid!(
        k03_project,
        &["task", "add", "--title", "x", "--claim", "f"],
        "task_add",
        r#"{"title":"x","claims":["f"]}"#,
        "project"
    );
    invalid!(
        k03_check,
        &["task", "check", "p"],
        "task_check",
        r#"{"project":"p"}"#,
        "claims"
    );
    invalid!(
        k03_owner,
        &["task", "start", "t"],
        "task_start",
        r#"{"id":"t"}"#,
        "owner"
    );
    invalid!(
        k03_command,
        &["run", "p", "--"],
        "run",
        r#"{"project":"p","command":[]}"#,
        "command"
    );
    invalid!(k03_build, &["build"], "build", "{}", "project");
    invalid!(
        k03_unknown,
        &["task", "list", "--unknown", "x"],
        "task_list",
        r#"{"unknown":"x"}"#,
        "unknown"
    );
    invalid!(
        k03_worktree,
        &["worktree", "remove", "--keep-branch"],
        "worktree_remove",
        r#"{"keep_branch":true}"#,
        "id"
    );
    invalid!(
        k03_abandon,
        &["recover", "--abandon"],
        "abandon",
        "{}",
        "id"
    );
    invalid!(
        k03_missing_value,
        &["test", "p", "--task"],
        "test",
        r#"{"project":"p","task":false}"#,
        "task"
    );
    invalid!(
        k03_duplicate,
        &["task", "list", "--status", "open", "--status", "open"],
        "task_list",
        r#"{"status":"open","status":"open"}"#,
        "status"
    );

    #[test]
    fn k03_invalid_state_preserves_exit_code() {
        pair(
            &["task", "list", "--status", "bad"],
            "task_list",
            r#"{"status":"bad"}"#,
            "status",
            2,
        );
    }
}
