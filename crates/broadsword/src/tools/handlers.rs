use super::*;

// ---- handlers ---------------------------------------------------------------------------

fn build_disk(cfg: &Config) -> Result<sys::Disk, String> {
    // Outside a job only the managed build is in scope. Jobs probe their
    // actual target volume, including an override outside the cache.
    crate::cargo_target::disk(&cfg.root, &cfg.build_dir)
}

fn free_now(cfg: &Config) -> u64 {
    build_disk(cfg).map(|d| d.free).unwrap_or_else(|e| {
        eprintln!("disk check failed: {e}");
        0
    })
}

fn flag(ok: bool) -> &'static str {
    if ok {
        "ok"
    } else {
        "WARN"
    }
}

pub(super) fn cmd_status(cfg: &Config) -> crate::error::Result<()> {
    let d = build_disk(cfg).map_err(Error::Sys)?;
    let memory = sys::ram_status().map_err(Error::Sys)?;
    let cpu = sys::cpu_percent(Duration::from_secs(1)).map_err(Error::Sys)?;
    println!(
        "disk: {} free of {} (floor {} GB) [{}]",
        pause::gb(d.free),
        pause::gb(d.total),
        cfg.disk_floor_gb,
        flag(!pause::below_floor(d.free, cfg.floor_bytes()))
    );
    let r = memory.effective;
    let used = memory.max_used_percent;
    println!(
        "ram:  {} available of {} (up to {:.0}% used, warn at {}%) [{}]",
        pause::gb(r.avail),
        pause::gb(r.total),
        used,
        cfg.ram_warn_percent,
        flag(used < cfg.ram_warn_percent as f64)
    );
    println!(
        "cpu:  {:.0}% over 1s (warn at {}%) [{}]",
        cpu,
        cfg.cpu_warn_percent,
        flag(cpu < cfg.cpu_warn_percent as f64)
    );
    let p = crate::build_provenance();
    println!("build: {}", p.summary());
    match pause::read_pause(&cfg.root) {
        Some(body) => println!("paused: YES\n{}", body.trim_end()),
        None => println!("paused: no"),
    }
    Ok(())
}

pub(super) fn run_cleanup(cfg: &Config, sizes: bool) {
    let r = cleanup::cleanup_pass(cfg, SystemTime::now(), &mut || free_now(cfg), true);
    cleanup::print_report_with_sizes(&r, sizes);
}

pub(super) fn cmd_watch(cfg: &Config) -> crate::error::Result<()> {
    println!(
        "watching: disk every {}s, cleanup every {}h, floor {} GB (Ctrl+C to stop)",
        cfg.disk_check_every_seconds, cfg.cleanup_every_hours, cfg.disk_floor_gb
    );
    let every = Duration::from_secs(cfg.cleanup_every_hours * 3600);
    let mut last = Instant::now();
    run_cleanup(cfg, false);
    loop {
        std::thread::sleep(Duration::from_secs(cfg.disk_check_every_seconds));
        let free = free_now(cfg);
        if pause::below_floor(free, cfg.floor_bytes()) {
            println!(
                "[{}] free space {} below floor, running cleanup",
                pause::now_string(),
                pause::gb(free)
            );
            run_cleanup(cfg, false);
            last = Instant::now();
        } else if last.elapsed() >= every {
            println!("[{}] scheduled cleanup", pause::now_string());
            run_cleanup(cfg, false);
            last = Instant::now();
        }
    }
}

pub(super) fn cmd_resume(cfg: &Config, force: bool) -> crate::error::Result<ExitCode> {
    if !pause::is_paused(&cfg.root) {
        println!("not paused");
        return Ok(ExitCode::SUCCESS);
    }
    let free = free_now(cfg);
    match pause::resume_decision(free, cfg.floor_bytes(), force) {
        Ok(()) => {
            std::fs::remove_file(pause::pause_path(&cfg.root)).map_err(Error::io_cwd)?;
            println!("resumed (free space {})", pause::gb(free));
            Ok(ExitCode::SUCCESS)
        }
        Err(need) => {
            eprintln!(
                "refusing to resume: free space {} is not above the {} GB floor; free at least {} more (or use --force)",
                pause::gb(free),
                cfg.disk_floor_gb,
                pause::gb(need)
            );
            Ok(ExitCode::from(1))
        }
    }
}

/// Run a job after the automatic recovery step. A job is refused (exit 3) while an interrupted `run` job
/// in the same source folder still waits for `broadsword recover`, because it may have left files half changed.
pub(super) fn guarded(
    cfg: &Config,
    project: &str,
    task: Option<&str>,
    job: impl FnOnce() -> ExitCode,
) -> ExitCode {
    match guard_refusal(cfg, project, task) {
        Some(code) => ExitCode::from(code),
        None => job(),
    }
}

/// The recovery step every job starts with: `Some(exit code)` when the
/// job must be refused, with the reason already printed. `task` is the job's `--task` (`None` = the project's main checkout):
/// the automatic recovery touches only interrupted jobs of exactly this project and task (others are reported, one line
/// each, and left alone), and an interrupted run blocks only jobs in its own source folder (see `recover::blocked_by_interrupted_run`).
pub fn guard_refusal(cfg: &Config, project: &str, task: Option<&str>) -> Option<u8> {
    let _ = recover::recover(cfg, recover::Mode::Auto { project, task }); // this call's own jobs only: kills their orphans, resumes read-only ones; never rolls back
    if let Some((id, source)) = recover::blocked_by_interrupted_run(cfg, project, task) {
        eprintln!("broadsword: refusing to start: job {id} (run {project}, source folder {source}) was interrupted and may have changed files in that folder; run `broadsword recover {id}` first to roll it back (only if nobody is still working in that folder), or `broadsword recover --abandon {id}` to give up on it");
        return Some(job::EXIT_REFUSED);
    }
    None
}

pub(super) fn job_tool(cfg: &Config, kind: &str, i: &Inputs) -> crate::error::Result<ExitCode> {
    let project = i.require(Text::Project)?;
    Ok(guarded(cfg, project, i.text(Text::Task), || {
        job::cmd_job(cfg, kind, project, i.text(Text::Task))
    }))
}

pub(super) fn cmd_tools(name: Option<&str>, as_json: bool) -> ExitCode {
    match name {
        Some(n) => match find(n) {
            Some(t) => {
                if as_json {
                    println!("{}", tool_json(t, ""));
                } else {
                    print!("{}", tool_full(t));
                }
                ExitCode::SUCCESS
            }
            None => {
                eprintln!(
                    "broadsword: unknown tool `{n}`; known tools: {}",
                    TOOLS.iter().map(|t| t.name).collect::<Vec<_>>().join(", ")
                );
                ExitCode::from(job::EXIT_UNKNOWN_PROJECT) // exit 2 is "unknown name" everywhere
            }
        },
        None => {
            if as_json {
                println!("{}", registry_json());
            } else {
                print!("{}", tool_list());
            }
            ExitCode::SUCCESS
        }
    }
}
