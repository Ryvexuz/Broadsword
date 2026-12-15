use super::*;

/// Test-only hook, like `job::TEST_FREE_HOOK_ENV`: when set to a file path inside this root's scratch folder, `start`
/// waits until that file exists before it touches the board, so a race test can start many processes and release them
/// together. The wait is capped at 600 seconds, independently of the board lock wait. The hook is ignored for any
/// path outside scratch, and announces itself on stderr. The long name is deliberate: it cannot be
/// set by accident.
pub const TEST_GATE_ENV: &str = "BROADSWORD_INTERNAL_TEST_TASK_START_GATE_FILE";

fn wait_for_test_gate(cfg: &Config) {
    wait_for_gate(cfg, TEST_GATE_ENV, "task start");
}

/// The shared test-hook body: wait for the file named by the env var `env` (scratch only, bounded, announced).
pub fn wait_for_gate(cfg: &Config, env: &str, what: &str) {
    let Ok(gate) = std::env::var(env) else { return };
    let gate = PathBuf::from(gate);
    let inside = match (
        gate.parent().and_then(|p| p.canonicalize().ok()),
        cfg.scratch_dir.canonicalize(),
    ) {
        (Some(p), Ok(s)) => p.starts_with(s),
        _ => false,
    };
    if !inside {
        return;
    }
    eprintln!(
        "broadsword: TEST HOOK ACTIVE: {what} waits for {} to exist",
        gate.display()
    );
    let end = std::time::Instant::now() + Duration::from_secs(600);
    while !gate.exists() && std::time::Instant::now() < end {
        std::thread::sleep(Duration::from_millis(1));
    }
}

pub fn cmd_start(cfg: &Config, id: &str, owner: &str, worktree: bool) -> ExitCode {
    let owner = owner.trim();
    if owner.is_empty() || owner.contains(['\n', '\r']) {
        return fail(
            EXIT_BAD_INPUT,
            "the owner must be a non-empty single line, e.g. coder-1",
        );
    }
    wait_for_test_gate(cfg);
    let plan = {
        let _lock = match board_lock(cfg) {
            Ok(l) => l,
            Err(c) => return c,
        };
        let mut t = match load_task(cfg, id) {
            Ok(t) => t,
            Err(e) => return fail(EXIT_ERROR, e),
        };
        if let Err(e) = transition(t.status(), Action::Start) {
            return fail(EXIT_ERROR, format!("cannot start {id}: {e}"));
        }
        let all = match load_tasks(cfg) {
            Ok(a) => a,
            Err(e) => {
                return fail(
                    EXIT_ERROR,
                    format!("cannot read the board, so nothing was started: {e}"),
                )
            }
        };
        let conflicts = find_conflicts(t.get("project"), &claims_of(&t), &all, Some(id));
        if !conflicts.is_empty() {
            let lines: Vec<String> = conflicts
                .iter()
                .map(|c| format!("  {}", describe(c)))
                .collect();
            return fail(EXIT_CONFLICT, format!("cannot start {id}: its claims overlap a running task:\n{}\nstart it after that task is done, failed or abandoned", lines.join("\n")));
        }
        // Every refusal a worktree can have is checked BEFORE the task is marked running (nothing to roll back then).
        let plan = if worktree {
            match worktree::plan(cfg, &t) {
                Ok(p) => Some(p),
                Err(e) => return fail(EXIT_ERROR, format!("cannot start {id} with a worktree: {e}\ntask {id} is still `open`; nothing was changed")),
            }
        } else {
            None
        };
        t.set("status", RUNNING);
        t.set("owner", owner);
        t.set("started", now_secs().to_string());
        if let Some(p) = &plan {
            worktree::mark_creating(&mut t, p); // claims are held from now on; the slow git step runs OUTSIDE the lock
        }
        if let Err(e) = save(&t) {
            return fail(EXIT_ERROR, e);
        }
        if plan.is_none() {
            println!("task {id} is running (owner {owner}); its claims are held until it is done, failed or abandoned");
        }
        plan
    };
    match plan {
        Some(p) => worktree::finish(cfg, id, p, worktree::Mode::Start { owner }),
        None => ExitCode::SUCCESS,
    }
}
