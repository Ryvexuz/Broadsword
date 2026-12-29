use super::*;

// ---- running cargo ----------------------------------------------------------------------

pub enum Outcome {
    Exited(Option<i32>),
    DiskDropped(u64),
}

pub struct StepRun {
    pub outcome: Outcome,
    pub stdout: String,
    pub secs: f64,
}

pub(super) type Log = Arc<Mutex<std::fs::File>>;

const CUT: &str = "\nbroadsword: TRUNCATED: child output exceeded the capture limit\n";

pub(super) fn capture_limit(cfg: &Config) -> usize {
    usize::try_from(cfg.log_max_mb.saturating_mul(1024 * 1024)).unwrap_or(usize::MAX)
}

/// Read complete lines so a pipe split cannot expose a partial credential pattern.
/// Limit both input and redacted output. On overflow, withhold the redactor's
/// unfinished suffix and drain the pipe so the child can exit with its real status.
pub(super) fn stream(
    src: impl Read,
    secrets: &Secrets,
    remaining: &Mutex<usize>,
    mut emit: impl FnMut(&str),
) -> Result<(), &'static str> {
    let mut reader = std::io::BufReader::new(src);
    let mut redactor = secrets.rolling_redactor();
    let mut raw_left = *remaining.lock().expect("capture budget");
    let pending_limit = secrets
        .max_secret_len()
        .saturating_mul(3)
        .saturating_add(16384);
    let mut line = Vec::new();
    let mut send = |text: &str| {
        let n = {
            let mut left = remaining.lock().expect("capture budget");
            let mut n = text.len().min(*left);
            while !text.is_char_boundary(n) {
                n -= 1;
            }
            *left -= n;
            n
        };
        if n > 0 {
            emit(&text[..n]);
        }
        n == text.len()
    };
    loop {
        line.clear();
        // One lookahead byte distinguishes a stream exactly at the limit from a cut.
        let n = reader
            .by_ref()
            .take((raw_left as u64).saturating_add(1))
            .read_until(b'\n', &mut line)
            .map_err(|_| "child pipe read failed")?;
        if n == 0 {
            if send(&redactor.finish()) {
                return Ok(());
            }
            break;
        }
        line.truncate(raw_left);
        let text = redactor.push(&String::from_utf8_lossy(&line));
        if !send(&text) || n > raw_left || redactor.pending_bytes() > pending_limit {
            break;
        }
        raw_left -= n;
    }
    emit(CUT);
    std::io::copy(&mut reader, &mut std::io::sink()).map_err(|_| "child pipe drain failed")?;
    Err("TRUNCATED: child output exceeded the capture limit")
}

fn tee(
    src: impl Read,
    to_stderr: bool,
    echo: bool,
    log: Log,
    keep: Option<Arc<Mutex<Vec<u8>>>>,
    secrets: Arc<Secrets>,
    budget: Arc<Mutex<usize>>,
) -> Result<(), &'static str> {
    let mut write_failed = false;
    let result = stream(src, &secrets, &budget, |text| {
        let bytes = text.as_bytes();
        if echo {
            if to_stderr {
                let _ = std::io::stderr().write_all(bytes);
            } else {
                let _ = std::io::stdout().write_all(bytes);
                let _ = std::io::stdout().flush();
            }
            if !write_failed {
                write_failed = !log.lock().is_ok_and(|mut f| f.write_all(bytes).is_ok());
            }
        }
        if let Some(k) = &keep {
            k.lock()
                .expect("child output lock")
                .extend_from_slice(bytes);
        }
    });
    if write_failed {
        return Err("log write failed");
    }
    result
}

pub(super) fn kill_tree(child: &mut std::process::Child) {
    // cargo starts rustc and build scripts, a shell starts its commands: take the whole tree down.
    sys::kill_tree(child.id());
    let _ = child.kill();
    let _ = child.wait();
}

pub(super) type GroupKeepAlive = Arc<Mutex<Vec<Arc<sys::group::Group>>>>;

/// Run a prepared command, polling `free` every `poll`; below the floor the job is killed.
/// `on_spawn` gets the child's pid as soon as it exists (recorded so recovery can find an orphan).
pub fn run_child(
    cfg: &Config,
    cmd: Command,
    log: &Log,
    free: &mut dyn FnMut() -> u64,
    poll: Duration,
    on_spawn: &mut dyn FnMut(u32),
    secrets: &Arc<Secrets>,
) -> Result<StepRun, String> {
    run_child_opts(cfg, cmd, log, free, poll, on_spawn, secrets, true, None)
}

/// `run_child`, with `echo_stdout` false for machine output (cargo's JSON): stdout is then only kept (redacted), never printed
/// or logged; stderr is printed and logged as always.
#[allow(clippy::too_many_arguments)]
pub(super) fn run_child_opts(
    cfg: &Config,
    mut cmd: Command,
    log: &Log,
    free: &mut dyn FnMut() -> u64,
    poll: Duration,
    on_spawn: &mut dyn FnMut(u32),
    secrets: &Arc<Secrets>,
    echo_stdout: bool,
    keep_alive: Option<&GroupKeepAlive>,
) -> Result<StepRun, String> {
    let start = Instant::now();
    let prog = cmd.get_program().to_string_lossy().into_owned();
    cmd.stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    let (mut child, group) =
        sys::group::spawn_contained(&mut cmd, 0, &format!("cannot start `{prog}`"))?;
    if let (Some(ka), Some(g)) = (keep_alive, &group) {
        if let Ok(mut guard) = ka.lock() {
            guard.push(Arc::clone(g));
        }
    }
    on_spawn(child.id());
    let kept = Arc::new(Mutex::new(Vec::new()));
    let (out, err) = (child.stdout.take().unwrap(), child.stderr.take().unwrap());
    let limit = capture_limit(cfg);
    let budget = Arc::new(Mutex::new(limit));
    let wake = Arc::new((Mutex::new((2usize, 0u64)), std::sync::Condvar::new()));
    fn notify_eof(w: &Arc<(Mutex<(usize, u64)>, std::sync::Condvar)>) {
        {
            let mut st = w.0.lock().unwrap_or_else(|e| e.into_inner());
            st.0 = st.0.saturating_sub(1);
            st.1 = st.1.wrapping_add(1);
        }
        w.1.notify_one();
    }
    let t_out = {
        let budget = Arc::clone(&budget);
        let (l, k, sc, w) = (
            Arc::clone(log),
            Arc::clone(&kept),
            Arc::clone(secrets),
            Arc::clone(&wake),
        );
        std::thread::spawn(move || {
            let res = tee(out, false, echo_stdout, l, Some(k), sc, budget);
            notify_eof(&w);
            res
        })
    };
    let t_err = {
        let budget = if echo_stdout {
            budget
        } else {
            Arc::new(Mutex::new(limit))
        };
        let (l, sc, w) = (Arc::clone(log), Arc::clone(secrets), Arc::clone(&wake));
        std::thread::spawn(move || {
            let res = tee(err, true, true, l, None, sc, budget);
            notify_eof(&w);
            res
        })
    };
    let mut next_poll = Instant::now() + poll;
    let mut seen_gen = 0u64;
    let mut eof_short_polls: u8 = 0;
    let outcome = loop {
        match child.try_wait() {
            Ok(Some(status)) => break Outcome::Exited(status.code()),
            Ok(None) => {}
            Err(e) => {
                if let Some(g) = &group {
                    g.kill();
                }
                if let (Some(ka), Some(g)) = (keep_alive, &group) {
                    if let Ok(mut guard) = ka.lock() {
                        guard.retain(|item| !Arc::ptr_eq(item, g));
                    }
                }
                return Err(format!("waiting for the job failed: {e}"));
            }
        }
        let now = Instant::now();
        if now >= next_poll {
            let f = free();
            if pause::below_floor(f, cfg.floor_bytes()) {
                if let Some(g) = &group {
                    g.kill();
                }
                kill_tree(&mut child);
                break Outcome::DiskDropped(f);
            }
            next_poll = Instant::now() + poll;
        }
        let to_poll = next_poll
            .saturating_duration_since(Instant::now())
            .max(Duration::from_millis(1));
        let st = wake.0.lock().unwrap_or_else(|e| e.into_inner());
        if st.1 != seen_gen {
            seen_gen = st.1;
            continue;
        }
        let step = if st.0 == 0 && eof_short_polls < 4 {
            eof_short_polls += 1;
            Duration::from_millis(1)
        } else if st.0 == 0 {
            Duration::from_millis(50)
        } else {
            Duration::from_millis(100)
        };
        let (guard, _) = wake
            .1
            .wait_timeout(st, step.min(to_poll))
            .unwrap_or_else(|e| e.into_inner());
        seen_gen = guard.1;
    };
    let mut issues = Vec::new();
    if matches!(outcome, Outcome::Exited(_)) {
        let start_drain = Instant::now();
        let wait = Duration::from_secs(cfg.test_output_wait_seconds);
        loop {
            if t_out.is_finished() && t_err.is_finished() {
                for reader in [t_out, t_err] {
                    if let Err(issue) = reader.join().unwrap_or(Err("child pipe reader panicked")) {
                        issues.push(issue);
                    }
                }
                break;
            }
            let remaining = wait.saturating_sub(start_drain.elapsed());
            if remaining.is_zero() {
                let note = format!(
                    "broadsword: TRUNCATED: this command exited, but a process it started still held its output open {} s later (test_output_wait_seconds); its output above is as far as it got",
                    wait.as_secs()
                );
                if let Ok(mut f) = log.lock() {
                    // A trailing partial line must not hide the verdict marker.
                    let _ = writeln!(f, "\n{note}");
                }
                eprintln!("\n{note}");
                break;
            }
            let st = wake.0.lock().unwrap_or_else(|e| e.into_inner());
            if st.0 == 0 {
                drop(st);
                std::thread::yield_now();
                continue;
            }
            if st.1 != seen_gen {
                seen_gen = st.1;
                continue;
            }
            let (guard, _) = wake
                .1
                .wait_timeout(st, remaining.min(Duration::from_millis(50)))
                .unwrap_or_else(|e| e.into_inner());
            seen_gen = guard.1;
        }
    } // on timeout or kill the readers are left to finish on their own
    if let (Some(ka), Some(g)) = (keep_alive, &group) {
        if let Ok(mut guard) = ka.lock() {
            guard.retain(|item| !Arc::ptr_eq(item, g));
        }
    }
    drop(group);
    let bytes = std::mem::take(&mut *kept.lock().map_err(|_| "child output lock failed")?);
    let mut stdout = String::from_utf8(bytes).map_err(|_| "invalid redacted child output")?;
    if !issues.is_empty() {
        let note = format!("broadsword: {}", issues.join(", "));
        eprintln!("{note}");
        if matches!(outcome, Outcome::Exited(Some(0))) {
            return Err(format!("{note} (child exit 0)"));
        }
        if !stdout.contains(&note) {
            stdout.push_str(&format!("\n{note}\n"));
        }
    }
    Ok(StepRun {
        outcome,
        stdout,
        secs: start.elapsed().as_secs_f64(),
    })
}

/// `cargo <sub> --offline` in `project_dir` (the caller sets the job target).
pub(super) fn cargo_command(cfg: &Config, project_dir: &Path, sub: &str) -> Command {
    let mut c = buildsrc::cargo(cfg); // the one cargo factory: scrubbed environment
    c.arg(sub).arg("--offline").current_dir(project_dir);
    c
}

/// Bind relative executable paths to the same project directory as the child.
/// Bare program names use normal executable lookup. No quoting or shell here.
pub(super) fn native_command(cfg: &Config, project_dir: &Path, argv: &[&str]) -> Command {
    let program = Path::new(argv[0]);
    let mut c = if program.is_relative() && program.components().count() > 1 {
        scrub::command(cfg, project_dir.join(program))
    } else {
        scrub::command(cfg, program)
    };
    c.args(&argv[1..]).current_dir(project_dir);
    c
}

/// An arbitrary command line run through the system shell in `project_dir` (the caller sets the job target).
pub(super) fn shell_command(project_dir: &Path, line: &str) -> Command {
    #[cfg(windows)]
    let mut c = {
        use std::os::windows::process::CommandExt;
        let mut c = Command::new("cmd");
        c.arg("/C").raw_arg(format!("\"{line}\"")); // cmd strips one outer pair of quotes
        c
    };
    #[cfg(not(windows))]
    let mut c = {
        let mut c = Command::new("sh");
        c.arg("-c").arg(line);
        c
    };
    c.current_dir(project_dir);
    c
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn native_command_starts_with_the_filtered_environment_on_both_paths() {
        let root = crate::scrub::planted::root("native-command");
        let cfg = Config::load_from(&root).unwrap();
        for name in ["tool", "tools/runner"] {
            let cmd = native_command(&cfg, &root, &[name, "two words", ""]);
            let keys: Vec<_> = cmd
                .get_envs()
                .filter_map(|(k, v)| v.map(|_| k.to_string_lossy()))
                .collect();
            assert!(keys.iter().any(|k| k.eq_ignore_ascii_case("PATH")));
            for denied in [scrub::planted::API_NAME, scrub::planted::COPY_NAME] {
                assert!(!keys.iter().any(|k| k.eq_ignore_ascii_case(denied)));
            }
            assert!(cmd
                .get_args()
                .eq(["two words", ""].map(std::ffi::OsStr::new)));
        }
    }

    fn run_shell(tag: &str, line: &str, wait_s: u64) -> (StepRun, String) {
        let root = crate::scrub::planted::config_root(tag);
        let mut cfg =
            Config::from_text(include_str!("../../../../broadsword.toml"), &root).unwrap();
        cfg.test_output_wait_seconds = wait_s;
        let path = root.join("child.log");
        let log = Arc::new(Mutex::new(std::fs::File::create(&path).unwrap()));
        let run = run_child(
            &cfg,
            shell_command(&root, line),
            &log,
            &mut || u64::MAX,
            Duration::from_secs(cfg.job_disk_poll_seconds),
            &mut |_| {},
            &Arc::new(Secrets::collect(
                &root,
                &[],
                usize::try_from(cfg.redact_min_chars).unwrap(),
            )),
        );
        let text = std::fs::read_to_string(&path).unwrap();
        drop(log);
        // A detached reader can still own the log handle on Windows. Files in the
        // scratch fixture can then be removed by the normal scratch cleanup.
        let _ = std::fs::remove_dir_all(&root);
        (run.unwrap(), text)
    }

    #[test]
    fn a_grandchild_holding_the_pipe_cannot_stall_run_child() {
        let line = if cfg!(windows) {
            r#"start /b "" ping -n 31 127.0.0.1 & echo hi"#
        } else {
            "sleep 30 & echo hi"
        };
        let (run, log) = run_shell("child-orphan-pipe", line, 1);
        println!("grandchild pipe: elapsed={} s; log={log:?}", run.secs);
        assert!(matches!(run.outcome, Outcome::Exited(Some(0))));
        assert!(run.stdout.lines().any(|l| l == "hi"), "{:?}", run.stdout);
        assert!(
            log.lines().any(|l| {
                l.starts_with("broadsword: TRUNCATED:")
                    && l.contains("open 1 s later (test_output_wait_seconds)")
            }),
            "{log}"
        );
        // The grandchild holds the pipe ~30 s: a sub-30 s bound rules out run_child waiting for it; 10 s failed under suite load (20261127-202709, 20261128-023251).
        assert!(run.secs < 25.0, "pipe held the job for {} s", run.secs);
    }

    #[test]
    fn a_child_without_grandchildren_is_joined_whole() {
        let (run, log) = run_shell("child-closed-pipe", "echo hi", 10);
        assert!(matches!(run.outcome, Outcome::Exited(Some(0))));
        assert_eq!(run.stdout.trim_end(), "hi");
        assert_eq!(log.trim_end(), "hi");
    }

    #[test]
    fn tee_redacts_split_secret_across_crlf_line_boundary() {
        let root = crate::scrub::planted::config_root("child-tee-split");
        let log_path = root.join("tee.log");
        let log = Arc::new(Mutex::new(std::fs::File::create(&log_path).unwrap()));
        let keep = Arc::new(Mutex::new(Vec::new()));
        let secrets = Arc::new(Secrets::collect(
            Path::new("no-such-root"),
            &[("TEE_SPLIT_TOKEN".to_string(), "ABCDEFGH".to_string())],
            6,
        ));
        tee(
            std::io::Cursor::new(b"leak=ABCDEFG\r\nH done\n"),
            false,
            true,
            Arc::clone(&log),
            Some(Arc::clone(&keep)),
            secrets,
            Arc::new(Mutex::new(1024)),
        )
        .unwrap();
        drop(log);
        let kept = String::from_utf8(keep.lock().unwrap().clone()).unwrap();
        let logged = std::fs::read_to_string(&log_path).unwrap();
        let _ = std::fs::remove_dir_all(&root);
        assert!(
            !kept.contains("ABCDEFG") && kept.contains("leak=[REDACTED]"),
            "{kept:?}"
        );
        assert!(
            !logged.contains("ABCDEFG") && logged.contains("leak=[REDACTED]"),
            "{logged:?}"
        );
    }

    #[test]
    fn stream_masks_a_recognized_pattern_across_every_pipe_split() {
        let secrets = Secrets::collect(Path::new("no-such-root"), &[], 6);
        let fixture = format!("before Bearer {} after\n", "q".repeat(32));
        for i in 1..fixture.len() {
            let mut output = String::new();
            let (a, b) = fixture.as_bytes().split_at(i);
            stream(a.chain(b), &secrets, &Mutex::new(4096), |text| {
                output.push_str(text)
            })
            .unwrap();
            assert!(
                output == "before Bearer [REDACTED] after\n",
                "unmasked or lost text at split {i}"
            );
        }
    }

    #[test]
    fn both_pipes_share_a_budget_and_discard_a_partial_literal_at_the_cut() {
        let secrets = Secrets::collect(
            Path::new("no-such-root"),
            &[("TEE_SPLIT_TOKEN".to_string(), "ABCDEFGH".to_string())],
            6,
        );
        let remaining = Mutex::new(8200);
        let mut result = String::new();
        stream(&b"prefix: "[..], &secrets, &remaining, |v| {
            result.push_str(v)
        })
        .unwrap();
        let mut input = vec![b'x'; 8185];
        input.extend_from_slice(b"ABCDEFGH tail");
        let mut reader = std::io::Cursor::new(input);
        let issue = stream(&mut reader, &secrets, &remaining, |v| result.push_str(v)).unwrap_err();
        assert!(issue.contains("TRUNCATED"));
        assert_eq!(reader.position(), reader.get_ref().len() as u64);
        assert_eq!(result, format!("prefix: {}{CUT}", "x".repeat(8185)));
    }

    #[test]
    fn interrupted_pipe_retries_and_other_read_errors_are_reported() {
        struct Events(u8);
        impl Read for Events {
            fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
                self.0 += 1;
                match self.0 {
                    1 => Err(std::io::ErrorKind::Interrupted.into()),
                    2 => (&b"ready\n"[..]).read(buf),
                    _ => Err(std::io::ErrorKind::BrokenPipe.into()),
                }
            }
        }
        let secrets = Secrets::collect(Path::new("no-such-root"), &[], 6);
        let mut output = String::new();
        let issue = stream(Events(0), &secrets, &Mutex::new(4096), |v| {
            output.push_str(v)
        })
        .unwrap_err();
        assert_eq!(output, "ready\n");
        assert_eq!(issue, "child pipe read failed");
    }

    #[test]
    fn rolling_unicode_before_the_pattern_window_preserves_the_full_text() {
        let secrets = Secrets::collect(Path::new("no-such-root"), &[], 6);
        let text = format!("é{}", "z".repeat(255));
        let mut redactor = secrets.rolling_redactor();
        let mut output = redactor.push(&text);
        output.push_str(&redactor.finish());
        assert_eq!(output, text);
    }

    fn diagnostic_child(tag: &str, code: &str, writable: bool) -> Result<StepRun, String> {
        let root = crate::scrub::planted::config_root(tag);
        let mut cfg =
            Config::from_text(include_str!("../../../../broadsword.toml"), &root).unwrap();
        cfg.log_max_mb = 1;
        let path = root.join("diagnostic.log");
        let mut file = std::fs::File::create(&path).unwrap();
        if !writable {
            file = std::fs::File::open(&path).unwrap();
        }
        let mut cmd = scrub::command(&cfg, PYTHON);
        cmd.args(["-I", "-B", "-c", code]).current_dir(&root);
        let run = run_child_opts(
            &cfg,
            cmd,
            &Arc::new(Mutex::new(file)),
            &mut || u64::MAX,
            Duration::from_secs(1),
            &mut |_| {},
            &Arc::new(Secrets::collect(
                &root,
                &[("TEE_SPLIT_TOKEN".to_string(), "ABCDEFGH".to_string())],
                6,
            )),
            false,
            None,
        );
        std::fs::remove_dir_all(&root).unwrap();
        run
    }

    #[test]
    fn bounded_capture_preserves_exit_and_redacts_before_truncating() {
        let run = diagnostic_child("long-pipe", "import sys; sys.stdout.buffer.write(b'a'*8191 + 'é'.encode() + b'ABCDEFG\\r\\nH ' + b'z'*3000000);sys.exit(37)", true).unwrap();
        assert!(matches!(run.outcome, Outcome::Exited(Some(37))));
        assert!(run
            .stdout
            .starts_with(&format!("{}é[REDACTED]\n z", "a".repeat(8191))));
        assert!(!run.stdout.contains("ABCDEFG"));
        assert!(
            run.stdout.len() <= 1024 * 1024 + 256,
            "{}",
            run.stdout.len()
        );
        assert!(run.stdout.contains("broadsword: TRUNCATED:"));
    }

    #[test]
    fn partial_machine_output_is_never_accepted_as_a_successful_build() {
        let run = diagnostic_child("machine-overflow", "print('a'*2000000)", true);
        assert!(matches!(run, Err(reason) if reason.contains("TRUNCATED")));
    }

    #[test]
    fn log_failure_is_visible_and_does_not_replace_a_child_exit() {
        let run = diagnostic_child(
            "failed-log",
            "import sys;print('detail',file=sys.stderr);sys.exit(37)",
            false,
        )
        .unwrap();
        assert!(matches!(run.outcome, Outcome::Exited(Some(37))));
        assert!(run.stdout.contains("log write failed"), "{}", run.stdout);
        let run = diagnostic_child(
            "failed-log-success",
            "import sys;print('detail',file=sys.stderr)",
            false,
        );
        assert!(matches!(run, Err(reason) if reason.contains("log write failed")));
    }
}
