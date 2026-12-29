use super::*;

use super::child::{native_command, shell_command};
use super::projects::low_disk_cleanup;
use super::python::python_record;
use super::teststep::refresh_main_bins;
use crate::git;
use std::io::IsTerminal;

/// The text of a panic payload.
fn panic_text(p: &(dyn std::any::Any + Send)) -> String {
    p.downcast_ref::<&str>()
        .map(|s| s.to_string())
        .or_else(|| p.downcast_ref::<String>().cloned())
        .unwrap_or_else(|| "(no message)".into())
}

fn prepare_run(
    cfg: &Config,
    dir: &Path,
    source: &str,
    line: Option<&str>,
    argv: Option<&[&str]>,
) -> Result<(Vec<String>, Option<buildsrc::JobMetadata>), String> {
    // The existing manifest guard consumes shell text. Quote each literal
    // token for its scanner only, refusing values it cannot represent.
    let projected;
    let input = match argv {
        Some(args) if args.iter().any(|arg| arg.contains("--manifest-path")) => {
            // Cargo forwards the tail after -- verbatim. Keep that data out
            // of the scanner, but never hide another manifest flag from it.
            let end = args
                .iter()
                .position(|arg| *arg == "--")
                .unwrap_or(args.len());
            let (args, tail) = args.split_at(end);
            if tail.iter().any(|arg| arg.contains("--manifest-path"))
                || args.iter().any(|arg| arg.is_empty() || arg.contains('"'))
            {
                return Err("refusing run: ambiguous --manifest-path arguments".into());
            }
            projected = format!("\"{}\"", args.join("\" \""));
            &projected
        }
        Some(_) => "",
        None => line.ok_or("missing run command")?,
    };
    buildsrc::prepare_for_run_with_meta(cfg, dir, source, input)
}

pub(super) fn run_job_recorded(
    cfg: &Config,
    spec: JobSpec,
    info: &mut JobInfo,
    direct: bool,
    argv: Option<&[&str]>,
) -> u8 {
    let kind = spec.kind.as_str();
    let project_dir = match job_folder(cfg, &spec.name, spec.task.as_deref()) {
        Ok(d) => d,
        Err((code, msg)) => {
            eprintln!("broadsword: {msg}");
            return code;
        }
    };
    let source = match buildsrc::rel_source(cfg, &project_dir) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("broadsword: {e}");
            return EXIT_FAILED;
        }
    };
    let name =
        canonical_project(&cfg.projects_dir, &spec.name).unwrap_or_else(|_| spec.name.clone()); // records store the canonical name
    let name = name.as_str();
    let job_cfg = match cfg.for_job(&project_dir, spec.task.is_some(), argv) {
        Ok(c) => c,
        Err(e) => {
            eprintln!("broadsword: {e}");
            return EXIT_FAILED;
        }
    };
    let cfg = &job_cfg;
    let steps = steps_for(kind);
    let mut free_src = hooked_free_source(cfg);
    let poll = Duration::from_secs(cfg.job_disk_poll_seconds);

    let secs = now_secs();
    let log_dir = cfg.scratch_dir.join("logs").join("jobs");
    let log_opened = std::fs::create_dir_all(&log_dir)
        .and_then(|_| create_log(&log_dir, &format!("{}-{name}-{kind}", file_stamp(secs))));
    let (log_path, log): (PathBuf, Log) = match log_opened {
        Ok((p, f)) => (p, Arc::new(Mutex::new(f))),
        Err(e) => {
            eprintln!(
                "broadsword: cannot create job log in {}: {e}",
                log_dir.display()
            );
            return EXIT_FAILED;
        }
    };

    let secrets = Arc::new(scrub::secrets(cfg));
    // The record comes first: from here on a kill at any moment leaves something to recover from.
    let command_text = match (argv, &spec.command) {
        (Some(args), _) => {
            // Redact whole arguments before formatting. This is display data
            // only and never used to construct the child or the manifest check.
            let parts: Vec<_> = args.iter().map(|s| (*s).to_string()).collect();
            use crate::json::J;
            J::Arr(
                secrets
                    .redact_args(&parts)
                    .into_iter()
                    .map(J::Str)
                    .collect(),
            )
            .to_json()
        }
        (None, Some(c)) => {
            let parts: Vec<String> = c.split_whitespace().map(str::to_string).collect();
            let red = secrets.redact_args(&parts);
            if red != parts {
                red.join(" ")
            } else {
                secrets.redact(c)
            }
        }
        (None, None) => {
            let mut parts: Vec<String> = steps
                .iter()
                .map(|s| format!("cargo {s} --offline"))
                .collect();
            if steps.contains(&"test") {
                parts.extend(
                    python_scripts(cfg, name)
                        .iter()
                        .map(|s| format!("{PYTHON} -I -B {s}")),
                );
            }
            parts.join("; ")
        }
    };
    let mut rec = match record::create(
        &record::jobs_dir(cfg),
        &format!("{}-{name}-{kind}", file_stamp(secs)),
    ) {
        Ok(r) => r,
        Err(e) => {
            eprintln!(
                "broadsword: cannot create job record in {}: {e}",
                record::jobs_dir(cfg).display()
            );
            return EXIT_FAILED;
        }
    };
    let me = std::process::id();
    let prov = crate::build_provenance();
    rec.set("broadsword_sha", prov.git_sha);
    rec.set("broadsword_dirty", prov.git_dirty);
    rec.set("broadsword_built", prov.built_at_utc);
    if let Some(stamp) = prov.bootstrap_stamp() {
        rec.set("broadsword_bootstrap", stamp);
    }
    rec.set("project", name);
    rec.set("kind", kind);
    rec.set("source", source.as_str());
    let target = secrets.redact(&cfg.cargo_target().to_string_lossy());
    rec.set("cargo_target_dir", target.clone());
    if let Ok(mut f) = log.lock() {
        let _ = writeln!(f, "cargo target: {target}");
    }
    rec.set("task", spec.task.as_deref().unwrap_or(""));
    rec.set(
        "started_from_terminal",
        std::io::stdin().is_terminal().to_string(),
    );
    rec.set(
        "internal_job",
        (!direct && spec.resumed_from.is_none()).to_string(),
    );
    rec.set("command", command_text);
    if kind == "run" {
        rec.set(
            "command_mode",
            if argv.is_some() { "argv" } else { "shell" },
        );
    }
    rec.set("status", record::RUNNING);
    rec.set("pid", me.to_string());
    rec.set(
        "pid_start",
        sys::start_time(me)
            .map(|t| t.to_string())
            .unwrap_or_default(),
    );
    rec.set("child_pid", "");
    rec.set("child_start", "");
    rec.set("child_pids", "");
    rec.set("started", secs.to_string());
    rec.set(
        "step",
        steps.get(spec.first_step).copied().unwrap_or(steps[0]),
    );
    rec.set("checkpoint", "pending");
    rec.set("log", log_path.display().to_string());
    rec.set("resume_count", spec.resume_count.to_string());
    if let Some(old) = &spec.resumed_from {
        rec.set("resumed_from", old.as_str());
    }
    if let Err(e) = save_record(&rec) {
        eprintln!("broadsword: {e}");
        return EXIT_FAILED;
    }
    let job_id = rec.id().to_string();
    let priority = build_priority(&rec);
    info.id = Some(job_id.clone());
    info.log = Some(log_path.clone());
    let panic_hook = panic_hook_active(cfg);
    let job_groups: super::child::GroupKeepAlive = Arc::new(Mutex::new(Vec::new()));
    // From here the record exists: a panic must leave a truthful record (see the handling after this block).
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        if let Some(old) = &spec.resumed_from {
            // Hand over before running: the old record now points at this job.
            let path = record::jobs_dir(cfg).join(format!("{old}.rec"));
            let handed = record::load(&path).and_then(|mut o| {
                o.set("status", record::RESUMED);
                o.set("resumed_as", job_id.as_str());
                save_record(&o)
            });
            if let Err(e) = handed {
                eprintln!("broadsword: ERROR: cannot mark {old} as resumed: {e}");
                return end(&mut rec, record::FAILED, EXIT_FAILED);
            }
        }
        println!(
            "job: {kind} {name} (id {job_id}, log: {})",
            log_path.display()
        );
        println!(
            "source: {source}{}",
            spec.task
                .as_deref()
                .map(|t| format!(" (task {t})"))
                .unwrap_or_default()
        );

        if kind == "run" && !git::is_repo(&project_dir) {
            eprintln!("broadsword: refusing to run: project `{name}` is not a Git repository, so there is no checkpoint to roll back to (run `git init` in {} first)", project_dir.display());
            return end(&mut rec, record::REFUSED, EXIT_REFUSED);
        }

        let mut summary: Vec<String> = Vec::new();
        let mut all_ok = true;
        // the first failure to refresh main.bins (`refresh_main_bins`), reported once, after the summary block
        let mut main_bins_failed: Option<String> = None;
        let mut exit_code: Option<i32> = None;
        let mut build_hold: Option<BuildHold> = None; // held (when taken) until this function returns
        let mut job_meta: Option<buildsrc::JobMetadata> = None;
        for (i, step) in steps.iter().enumerate().skip(spec.first_step) {
            let mut free = free_src();
            if let Err(why) = guard_decision(
                pause::is_paused(&cfg.root),
                free,
                cfg.reserve_bytes(),
                cfg.floor_bytes(),
            ) {
                // Low free space (not an existing pause) gets the same cleanup `cleanup` runs, once, before the job is refused;
                // if that frees enough, the job goes on. The cleanup pauses by itself only if space is still below the floor.
                let low = !pause::is_paused(&cfg.root);
                let retry = low && {
                    println!("broadsword: {why}; running one cleanup pass before refusing");
                    let r = low_disk_cleanup(
                        cfg,
                        &mut *free_src,
                        &format!("(when starting `{kind} {name}`; job refused)"),
                    );
                    free = r.free_after;
                    guard_decision(
                        pause::is_paused(&cfg.root),
                        free,
                        cfg.reserve_bytes(),
                        cfg.floor_bytes(),
                    )
                    .is_ok()
                };
                if !retry {
                    eprintln!("broadsword: refusing to start {step}: {why}");
                    return end(&mut rec, record::REFUSED, EXIT_REFUSED);
                }
                println!(
                    "broadsword: cleanup freed enough space (free {}): the job goes on",
                    pause::gb(free)
                );
            }
            if i == spec.first_step {
                if kind != "run" {
                    // Only `run` can change files, so only `run` is ever rolled back. build, test and check are resumed or re-run
                    // (recover.rs), never rolled back: a checkpoint for them would be used by nothing.
                    rec.set("checkpoint", "none");
                    rec.set("checkpoint_reason", format!("{kind} jobs are resumed or re-run, never rolled back: only `run` takes a checkpoint"));
                }
                if kind == "check" {
                    let mut cached_meta: Option<String> = None;
                    let need_deprule = crate::deprule::is_four_layer_workspace(&project_dir);
                    let need_affected = spec.task.is_some() && git::is_repo(&project_dir);
                    if need_deprule || need_affected {
                        let out = buildsrc::cargo(cfg)
                            .args(["metadata", "--format-version", "1", "--offline"])
                            .current_dir(&project_dir)
                            .stdin(Stdio::null())
                            .output();
                        if let Ok(o) = out {
                            if o.status.success() {
                                cached_meta = Some(String::from_utf8_lossy(&o.stdout).into_owned());
                            } else if need_deprule {
                                let err = String::from_utf8_lossy(&o.stderr).trim().to_string();
                                eprintln!("broadsword: cargo metadata failed for 4-layer DAG check: {err}");
                                return end(&mut rec, record::FAILED, EXIT_FAILED);
                            }
                        }
                    }
                    if need_deprule {
                        if let Some(meta) = &cached_meta {
                            match crate::deprule::check_four_layer_metadata(meta) {
                                Ok(n) => {
                                    let msg =
                                        format!("deprule: 4-layer DAG ok ({n} workspace crate(s))");
                                    println!("{msg}");
                                    if let Ok(mut f) = log.lock() {
                                        let _ = writeln!(f, "{msg}");
                                    }
                                }
                                Err(e) => {
                                    eprintln!("broadsword: deprule 4-layer DAG violation: {e}");
                                    if let Ok(mut f) = log.lock() {
                                        let _ = writeln!(f, "deprule: FAILED: {e}");
                                    }
                                    return end(&mut rec, record::FAILED, EXIT_FAILED);
                                }
                            }
                        }
                    }
                    if let (true, Some(meta)) = (need_affected, &cached_meta) {
                        if let Ok((_, tip)) = crate::wtgit::trunk_commit(&project_dir) {
                            if let Ok(out) = git::GitCmd::new(cfg, &project_dir).run(&[
                                "diff",
                                "--name-only",
                                "--no-renames",
                                "-z",
                                &format!("{tip}...HEAD"),
                            ]) {
                                let changed: Vec<String> = String::from_utf8_lossy(&out)
                                    .split('\0')
                                    .filter(|s| !s.is_empty())
                                    .map(str::to_string)
                                    .collect();
                                let changed_refs: Vec<&str> =
                                    changed.iter().map(String::as_str).collect();
                                if let Ok(sel) = crate::affected::for_check(meta, &changed_refs) {
                                    let summary = match sel {
                                        crate::affected::Selection::Full(reasons) => {
                                            format!(
                                                "affected: full workspace ({})",
                                                reasons.join("; ")
                                            )
                                        }
                                        crate::affected::Selection::Packages {
                                            direct,
                                            affected,
                                        } => {
                                            let names: Vec<&str> =
                                                affected.iter().map(|p| p.name.as_str()).collect();
                                            format!(
                                                "affected: {} direct, {} total [{}] (graph only)",
                                                direct.len(),
                                                affected.len(),
                                                names.join(", ")
                                            )
                                        }
                                    };
                                    println!("{summary}");
                                    if let Ok(mut f) = log.lock() {
                                        let _ = writeln!(f, "{summary}");
                                    }
                                }
                            }
                        }
                    }
                }
            }
            if build_hold.is_none() {
                // The first step this job EXECUTES (whatever step a resumed job starts at: `skip(first_step)` above), so the
                // lock and the prepare below are never skipped. Clean, record and build are one step across processes: take
                // the build lock now and keep it while cargo compiles: until this job ends, except that the test step releases it
                // once it has copied its test executables out of the shared folder (`TestStep`). `run` may call cargo itself, so it takes the
                // lock too and prepares the same way (a `cargo test` inside it must test THIS folder's code, not the binary
                // another checkout left), then marks the notes of the folder's packages as `run:<folder>` (before the command, so a
                // crash cannot leave a note that vouches for what the command builds).
                let asked = Instant::now();
                let lock = match buildsrc::lock(cfg, priority) {
                    Ok(l) => l,
                    Err((code, msg)) => {
                        eprintln!("broadsword: {msg}");
                        // the wait a refused (or failed) job really had, so audits see lock waits of refused jobs too
                        rec.set(
                            "build_lock_wait_secs",
                            format!("{:.1}", asked.elapsed().as_secs_f64()),
                        );
                        return end(
                            &mut rec,
                            if code == buildsrc::EXIT_BUSY {
                                record::REFUSED
                            } else {
                                record::FAILED
                            },
                            code,
                        );
                    }
                };
                let waited = asked.elapsed().as_secs_f64();
                println!("build lock: taken after waiting {waited:.1} s");
                rec.set("build_lock_wait_secs", format!("{waited:.1}"));
                build_hold = Some(BuildHold {
                    proof: None,
                    _lock: lock,
                    taken: Instant::now(),
                });
                if kind == "run" {
                    // The previous holder may have changed the checkout or died while
                    // we waited. Recheck before capturing anything or preparing Cargo.
                    if let Some((id, folder)) =
                        crate::recover::blocked_by_interrupted_run(cfg, name, spec.task.as_deref())
                    {
                        eprintln!("broadsword: interrupted run {id} in {folder} needs recovery before this command can start. Use broadsword recover {id}");
                        return end(&mut rec, record::REFUSED, EXIT_REFUSED);
                    }
                    match git::checkpoint(
                        &project_dir,
                        &cfg.state_dir,
                        &job_id,
                        &git::Opts::for_project(cfg, &project_dir),
                    ) {
                        Ok(c) => {
                            println!(
                                "checkpoint: {} ({})",
                                c.ref_name,
                                &c.commit[..c.commit.len().min(10)]
                            );
                            rec.set("checkpoint", c.ref_name);
                            rec.set("checkpoint_commit", c.commit);
                            rec.set("checkpoint_ignored", c.ignored_ref.unwrap_or_default());
                            println!(
                                "checkpoint: {}",
                                git::ignored_coverage(rec.get("checkpoint_ignored"))
                            );
                            rec.set("index_tree", c.index_tree.unwrap_or_default());
                            // Names are shown with control characters escaped (a name can hold a line break); the record keeps
                            // them whole through `record::encode_list`, which `recover` reads back with `decode_list`.
                            let shown = |names: Vec<&String>| {
                                names
                                    .iter()
                                    .map(|n| n.escape_debug().to_string())
                                    .collect::<Vec<_>>()
                                    .join(", ")
                            };
                            if !c.secret_skipped.is_empty() {
                                // names only, never content
                                println!(
                                    "checkpoint: secret file(s) not saved (by design): {}",
                                    shown(c.secret_skipped.iter().collect())
                                );
                                rec.set("secret_skipped", record::encode_list(&c.secret_skipped));
                            }
                            if !c.refused.is_empty() {
                                eprintln!(
                                    "broadsword: warning: {} hard-linked file(s) were NOT saved in the checkpoint (refused): {}",
                                    c.refused.len(),
                                    shown(c.refused.iter().collect())
                                );
                                rec.set("checkpoint_refused", record::encode_list(&c.refused));
                            }
                            if !c.skipped.is_empty() {
                                eprintln!(
                                "broadsword: warning: {} ignored file(s) were NOT saved in the checkpoint (over the {} MB checkpoint_ignored_max_mb limit): {}",
                                c.skipped.len(),
                                cfg.checkpoint_ignored_max_mb,
                                shown(c.skipped.iter().map(|(p, _)| p).collect())
                            );
                                rec.set(
                                    "ignored_skipped",
                                    record::encode_list(
                                        &c.skipped
                                            .iter()
                                            .map(|(p, _)| p.as_str())
                                            .collect::<Vec<_>>(),
                                    ),
                                );
                                rec.set(
                                    "ignored_skipped_len",
                                    record::encode_list(
                                        &c.skipped
                                            .iter()
                                            .map(|(_, n)| n.to_string())
                                            .collect::<Vec<_>>(),
                                    ),
                                );
                            }
                        }
                        Err(e) => {
                            eprintln!("broadsword: refusing to run: cannot take a checkpoint: {e}");
                            return end(&mut rec, record::REFUSED, EXIT_REFUSED);
                        }
                    }
                }
                let outcome = if kind == "run" {
                    prepare_run(cfg, &project_dir, &source, spec.command.as_deref(), argv)
                } else {
                    buildsrc::prepare(cfg, &project_dir, &source)
                        .map(|p| (p.lines, p.metadata))
                };
                match outcome {
                    Ok((lines, meta)) => {
                        job_meta = meta;
                        for l in &lines {
                            println!("{l}");
                            if let Ok(mut f) = log.lock() {
                                let _ = writeln!(f, "{l}");
                            }
                        }
                    }
                    Err(e) => {
                        eprintln!("broadsword: {e}");
                        return end(&mut rec, record::FAILED, EXIT_FAILED);
                    }
                }
            }
            rec.set("step", *step);
            // This save puts a `run`'s checkpoint ref into the record on disk, and it comes BEFORE the command starts: a record
            // still saying `checkpoint = pending` therefore proves the command never ran (recover::settle_never_started relies on it).
            if let Err(e) = save_record(&rec) {
                eprintln!("broadsword: {e}");
                return end(&mut rec, record::FAILED, EXIT_FAILED);
            }
            if let Ok(mut f) = log.lock() {
                let _ = writeln!(f, "=== {step} {name} ({}) ===", pause::now_string());
            }
            // THE one record both refreshes of main.bins use (after this step, or after the test step's compile): cargo's bin exes
            // before the step, so only the ones it produces are kept (buildsrc::StepBins). Taken under the build lock.
            let step_bins = build_hold.is_some().then(|| {
                buildsrc::snapshot_main_bins_with_targets(
                    cfg,
                    &project_dir,
                    &source,
                    job_meta.as_ref().map(|m| &m.targets),
                )
            });
            let mut cmd = match (argv, &spec.command, *step) {
                (Some(args), _, "run") => native_command(cfg, &project_dir, args),
                (None, Some(line), "run") => shell_command(&project_dir, line),
                _ => cargo_command(cfg, &project_dir, step),
            };
            // The job target covers cargo steps and any `cargo ...` inside `run`
            // (a worktree's .cargo/config.toml with a relative target-dir would otherwise build inside the worktree).
            // The same place gives the child the scrubbed environment (`scrub.rs`): no secret-named variable, nothing holding a `.env` value.
            scrub::apply(&mut cmd, cfg);
            if scrub::is_forge_project(name, &project_dir) {
                scrub::apply_forge_env(&mut cmd, cfg);
            }
            cmd.env("CARGO_TARGET_DIR", cfg.cargo_target());
            if let (true, Some(hold)) = (kind == "run", build_hold.as_mut()) {
                // this process holds the build lock for the whole command: once it has proved that (buildsrc::run_proof, kept in
                // the hold and let go just before the build lock), a Broadsword call inside it refuses at once (buildsrc::lock)
                // instead of waiting out a lock that frees only when the command ends. Set after the scrub, so it replaces any
                // marker this process inherited. With no proof the command never starts (review q-20261121-222529): every run
                // command that holds the build lock carries a proven marker, so there is no silent fallback to the deadlock.
                let marker = scrub::run_lock_marker(&job_id);
                match buildsrc::run_proof(cfg, &marker) {
                    Ok(proof) => {
                        hold.proof = Some(proof);
                        cmd.env(scrub::RUN_LOCK_MARKER, marker);
                    }
                    Err(e) => {
                        eprintln!("broadsword: cannot prove this run holds the build lock ({e}), so a Broadsword call inside its command could not refuse at once and would wait out the lock this run holds; the command was not started");
                        return end(&mut rec, record::FAILED, EXIT_FAILED);
                    }
                }
            }
            let mut spawn_err: Option<String> = None;
            // The children this job has running right now (one, or the test step's side-by-side pool), recorded so recovery can find
            // each orphan: `child_pid`/`child_start` name the first, `child_pids` all of them as `pid:start|pid:start...`.
            let mut on_live = |pids: &[u32]| {
                let starts: Vec<String> = pids
                    .iter()
                    .map(|p| {
                        sys::start_time(*p)
                            .map(|t| t.to_string())
                            .unwrap_or_default()
                    })
                    .collect();
                rec.set(
                    "child_pid",
                    pids.first().map(|p| p.to_string()).unwrap_or_default(),
                );
                rec.set("child_start", starts.first().cloned().unwrap_or_default());
                rec.set(
                    "child_pids",
                    pids.iter()
                        .zip(&starts)
                        .map(|(p, s)| format!("{p}:{s}"))
                        .collect::<Vec<_>>()
                        .join("|"),
                );
                if let Err(e) = save_record(&rec) {
                    spawn_err = Some(e);
                }
                if !pids.is_empty() {
                    match &panic_hook {
                        PanicHook::Off => {}
                        PanicHook::Immediate => {
                            panic!("test hook: panic in job after its child started");
                        }
                        PanicHook::WaitFile(ready) => {
                            let deadline = Instant::now() + Duration::from_secs(30);
                            while !ready.is_file() && Instant::now() < deadline {
                                if pids
                                    .iter()
                                    .all(|&p| matches!(sys::process_state(p), sys::ProcState::Gone))
                                {
                                    break;
                                }
                                std::thread::sleep(Duration::from_millis(5));
                            }
                            panic!("test hook: panic in job after its child started");
                        }
                    }
                }
            };
            let mut py: Option<PyTests> = None;
            let mut flaky = None;
            let ran = if *step == "test" && kind != "run" {
                let parallel = cfg.test_parallel_binaries as usize;
                let mut t = TestStep {
                    cfg,
                    project: name,
                    priority,
                    job_id: &job_id,
                    project_dir: &project_dir,
                    source: &source,
                    log: &log,
                    free: &mut *free_src,
                    poll,
                    on_live: &mut on_live,
                    secrets: &secrets,
                    parallel,
                    flaky: &mut flaky,
                    main_bins_failed: &mut main_bins_failed,
                    step_bins: step_bins.as_ref(),
                    cached_meta: job_meta.as_ref(),
                    job_groups: &job_groups,
                };
                // the project's Python tests (SCALING F9) run once cargo's tests pass (side by side: in the same pool, after the
                // copies), always after the build lock is released
                match t.run(cmd, &mut build_hold, python_scripts(cfg, name)) {
                    Ok((r, Some(PyTests::Killed(f)))) => Ok(StepRun {
                        outcome: Outcome::DiskDropped(f),
                        ..r
                    }),
                    Ok((r, p)) => {
                        py = p;
                        Ok(r)
                    }
                    Err(e) => Err(e),
                }
            } else {
                run_child_opts(
                    cfg,
                    cmd,
                    &log,
                    &mut *free_src,
                    poll,
                    &mut |pid| on_live(&[pid]),
                    &secrets,
                    true,
                    Some(&job_groups),
                )
            };
            if let Some(u) = &flaky {
                rec.set("flaky_rerun", teststep::flakerun::record(u));
            }
            let run = match ran {
                Ok(r) => r,
                Err(e) => {
                    eprintln!("broadsword: {e}");
                    return end(&mut rec, record::FAILED, EXIT_FAILED);
                }
            };
            if let Some(e) = spawn_err {
                eprintln!("broadsword: ERROR: {e}");
                return end(&mut rec, record::FAILED, EXIT_FAILED);
            }
            if let Outcome::DiskDropped(f) = run.outcome {
                eprintln!("broadsword: free space {} fell below the {} GB floor during `{kind} {name}`; job killed; running one cleanup pass before pausing", pause::gb(f), cfg.disk_floor_gb);
                let was_paused = pause::is_paused(&cfg.root);
                let r = low_disk_cleanup(
                    cfg,
                    &mut *free_src,
                    &format!("(during `{kind} {name}`; job killed)"),
                );
                if was_paused {
                    // the cleanup writes no pause (and sends no alert) over an existing one: do not blame the disk for it
                    eprintln!("broadsword: Broadsword was already paused before this job was killed ({}); free space after cleanup is {}", pause::read_pause(&cfg.root).unwrap_or_default().trim(), pause::gb(r.free_after));
                } else if pause::is_paused(&cfg.root) {
                    eprintln!("broadsword: still below the floor after cleanup (free {}): Broadsword is paused", pause::gb(r.free_after));
                } else {
                    eprintln!("broadsword: cleanup freed enough space (free {} is above the {} GB floor): Broadsword is NOT paused; the killed job can be started again", pause::gb(r.free_after), cfg.disk_floor_gb);
                }
                return end(&mut rec, record::KILLED_LOW_DISK, EXIT_DISK_DROPPED);
            }
            if let Outcome::Exited(c) = run.outcome {
                exit_code = c;
            }
            let (line, ok) = match *step {
                "build" => step_line_build(&run),
                "run" => step_line_run(&run),
                _ => step_line_test(&run),
            };
            let (line, ok) = match &py {
                Some(p) => {
                    rec.set("python_tests", python_record(p));
                    step_line_python(line, ok, p)
                }
                None => (line, ok),
            };
            let (line, ok) =
                teststep::flakerun::step_line((line, ok), flaky.as_ref(), &run, py.as_ref());
            summary.push(line);
            if !ok {
                all_ok = false;
                break; // check never tests a failed build
            }
            // a successful step of the main checkout refreshes `build/main.bins`, the stable place of main's binaries (buildsrc.rs),
            // while the build lock still holds (the test step does it itself, before it releases the lock)
            if let (Some(_), Some(before)) = (build_hold.as_ref(), step_bins.as_ref()) {
                // `run` can modify Cargo.toml, so always re-query metadata after a `run` step.
                let cached_targets = (kind != "run")
                    .then(|| job_meta.as_ref().map(|m| &m.targets))
                    .flatten();
                if !refresh_main_bins(
                    cfg,
                    &project_dir,
                    &source,
                    &log,
                    before,
                    cached_targets,
                    &mut main_bins_failed,
                ) {
                    break; // no further step; the failure is reported after the summary below
                }
            }
        }
        let redacted_summary =
            secrets.redact_chunks(summary.iter().flat_map(|l| [l.as_str(), "\n"]));
        let summary: Vec<String> = redacted_summary.lines().map(str::to_string).collect();
        info.summary = summary.clone();
        println!("--- summary ---");
        for l in &summary {
            println!("{l}");
        }
        // THE one place a main.bins refresh failure is reported: after the summary block, then the job fails
        if let Some(e) = &main_bins_failed {
            eprintln!("broadsword: {e}");
            return end(&mut rec, record::FAILED, EXIT_FAILED);
        }
        let code = if kind == "run" {
            // the command's own exit code becomes the job's (never 0 for a failure)
            match exit_code {
                Some(0) => 0,
                Some(c) if (c & 0xFF) != 0 => (c & 0xFF) as u8,
                _ => EXIT_FAILED,
            }
        } else if all_ok {
            0
        } else {
            EXIT_FAILED
        };
        end(
            &mut rec,
            if all_ok { record::DONE } else { record::FAILED },
            code,
        )
    }));
    match result {
        Ok(code) => code,
        Err(payload) => {
            let why = panic_text(&*payload);
            eprintln!("broadsword: PANIC in job {job_id} ({kind} {name}): {why}");
            // A panic in the guard itself must not hide the original panic (already printed above).
            let guarded = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                recover_after_panic(&mut rec, kind, &why);
            }));
            if guarded.is_err() {
                eprintln!("broadsword: the panic guard itself panicked while handling the job's panic ({why}); job {job_id}'s record may be left `running`: see `broadsword jobs` and `broadsword recover`");
            }
            EXIT_FAILED
        }
    }
}

/// After a panic in a job: kill its child tree (only if it is verifiably the recorded process, the same check as `recover`),
/// then a build, test or check is marked `failed` with a note; a `run` stays `running` with no live Broadsword pid, so the
/// normal interrupted-run path offers rollback (it may have half-changed files).
fn recover_after_panic(rec: &mut Record, kind: &str, why: &str) {
    crate::recover::kill_orphan(rec);
    if kind == "run" {
        rec.set("pid", ""); // this process lives on only to report; the record must read as interrupted, not as a live job
        rec.set("child_pid", "");
        rec.set("child_start", "");
        rec.set("child_pids", "");
        rec.set("panic", why);
        if let Err(e) = save_record(rec) {
            eprintln!("broadsword: ERROR: {e}");
        }
        eprintln!("broadsword: this run job may have changed files: run `broadsword recover {id}` to roll it back (plain `broadsword recover` only lists interrupted runs), or `broadsword recover --abandon {id}`", id = rec.id());
    } else {
        rec.set(
            "failure_reason",
            format!("Broadsword panicked while running this job: {why}"),
        );
        end(rec, record::FAILED, EXIT_FAILED);
    }
}
