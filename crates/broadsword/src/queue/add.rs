use super::entry::{is_open, load_entries, process_secrets, queue_dir, EXT};
use super::locks::entries_lock;
use super::merge::trunk_name;
use super::rebase::{chained_base, left_train_text};
use super::review::gating_model;
use super::view::{short, some};
use super::{EXIT_BAD_INPUT, EXIT_ERROR, EXIT_RETRY, QUEUED, REJECTED};
use crate::config::Config;
use crate::job;
use crate::record;
use crate::reviewer;
use crate::task::{self, fail, now_secs};
use crate::worktree::{self, JobDirError};
use crate::wtgit;
use std::process::ExitCode;

// ---- add --------------------------------------------------------------------------------

/// A brief file must live strictly inside an orchestrator-owned directory on `main`
/// (`state/briefs/` or `docs/briefs/`), verified via `task::read_main_brief` (Finding S2).
fn read_brief(cfg: &Config, path: &str) -> Result<task::MainBrief, String> {
    task::read_main_brief(cfg, path)
}

pub fn cmd_add(
    cfg: &Config,
    task_id: &str,
    risk: &str,
    coder: &str,
    brief_file: Option<&str>,
) -> ExitCode {
    if risk != "low" && risk != "high" {
        return fail(
            EXIT_BAD_INPUT,
            format!("--risk must be `low` or `high`, not `{risk}`"),
        );
    }
    let coder = coder.trim();
    if coder.is_empty() || coder.chars().any(char::is_control) {
        return fail(
            EXIT_BAD_INPUT,
            "--coder must be the coder's model name on one line, e.g. sonnet",
        );
    }
    // A coder whose family is the low-risk reviewer's has no allowed reviewer at low risk. Derived from `gating_model`, the one place
    // that picks reviewers, and checked before any lock is taken or any entry is written.
    if risk == "low" && gating_model(cfg, risk, coder).is_err() {
        return fail(
            EXIT_BAD_INPUT,
            format!(
                "a {} coder has no allowed reviewer at --risk low; queue it with --risk high",
                reviewer::model_family(coder)
            ),
        );
    }
    let supplied_brief = match brief_file.map(|f| read_brief(cfg, f)) {
        None => None,
        Some(Ok(mb)) => Some(mb),
        Some(Err(e)) => return fail(EXIT_BAD_INPUT, e),
    };
    let t = match task::load_task(cfg, task_id) {
        Ok(t) => t,
        Err(e) => return fail(EXIT_BAD_INPUT, e),
    };
    let resolved_brief: Option<task::MainBrief> = match supplied_brief {
        Some(mb) => {
            let expected_sha = t.get("brief_sha256");
            let expected_path = t.get("brief_path");
            if !expected_sha.is_empty() && mb.sha256 != expected_sha {
                return fail(
                    EXIT_BAD_INPUT,
                    format!(
                        "brief provenance check failed for task {}: brief SHA-256 mismatch (task recorded `{expected_sha}`, got `{}`)",
                        t.id(),
                        mb.sha256
                    ),
                );
            }
            if !expected_path.is_empty() && mb.rel_path != expected_path {
                return fail(
                    EXIT_BAD_INPUT,
                    format!(
                        "brief provenance check failed for task {}: brief path mismatch (task recorded `{expected_path}`, got `{}`)",
                        t.id(),
                        mb.rel_path
                    ),
                );
            }
            Some(mb)
        }
        None => {
            let recorded_path = t.get("brief_path");
            let recorded_sha = t.get("brief_sha256");
            if !recorded_path.is_empty() || !recorded_sha.is_empty() {
                if recorded_path.is_empty() || recorded_sha.is_empty() {
                    return fail(
                        EXIT_BAD_INPUT,
                        format!(
                            "task {} has incomplete brief provenance (brief_path/brief_sha256)",
                            t.id()
                        ),
                    );
                }
                let mb = match read_brief(cfg, recorded_path) {
                    Ok(mb) => mb,
                    Err(e) => return fail(
                        EXIT_BAD_INPUT,
                        format!(
                            "task {} recorded brief `{recorded_path}` could not be verified: {e}",
                            t.id()
                        ),
                    ),
                };
                if mb.sha256 != recorded_sha {
                    return fail(
                        EXIT_BAD_INPUT,
                        format!(
                            "brief provenance check failed for task {}: `{recorded_path}` SHA-256 changed (recorded `{recorded_sha}`, current `{}`)",
                            t.id(),
                            mb.sha256
                        ),
                    );
                }
                Some(mb)
            } else {
                None
            }
        }
    };
    let refuse = |why: String| {
        fail(
            EXIT_RETRY,
            format!("cannot queue task {task_id}: {why}; nothing was queued"),
        )
    };
    let wt = match worktree::job_dir(cfg, task_id, t.get("project")) {
        Ok(p) => p,
        Err(JobDirError::Unknown(m) | JobDirError::Refused(m)) => return refuse(m),
    };
    let dir = match worktree::project_dir(cfg, &t) {
        Ok(d) => d,
        Err(e) => return refuse(e.to_string()),
    };
    let branch = worktree::branch_of(&t);
    match wtgit::current_branch(&wt) {
        Ok(Some(b)) if b == branch => {}
        Ok(other) => {
            return refuse(format!(
                "its worktree is on {} instead of `{branch}`",
                other
                    .map(|b| format!("`{b}`"))
                    .unwrap_or_else(|| "a detached HEAD".into())
            ))
        }
        Err(e) => return refuse(e.to_string()),
    }
    // Tracked and untracked changes only: a rebase leaves ignored files (an ignored .env, target/) alone. The strict rule, ignored
    // files included, guards worktree REMOVAL at `task done`, which keeps the worktree instead of failing.
    match wtgit::status_porcelain_plain(&wt) {
        Ok(s) if s.is_empty() => {}
        Ok(s) => return refuse(format!("its worktree is not clean (uncommitted or untracked changes; ignored files do not count here): {}", some(&s))),
        Err(e) => return refuse(e.to_string()),
    }
    let base = t.get("base").to_string();
    if base.is_empty() {
        return refuse("the task record has no base commit".into());
    }
    match wtgit::rev_count(&dir, &format!("{base}..{branch}")) {
        Ok(0) => {
            return refuse(format!(
                "`{branch}` has no commit beyond its base {}; commit the work first",
                short(&base)
            ))
        }
        Ok(_) => {}
        Err(e) => return refuse(e.to_string()),
    }
    let (brief, brief_source, brief_path, brief_sha256) = match resolved_brief {
        Some(mb) => (process_secrets(cfg).redact(&mb.text), "file", mb.rel_path, mb.sha256),
        None => (
            process_secrets(cfg).redact(&format!(
                "Task {}: {}\nProject: {}. The task claims these files and folders: {}.\nNo separate done check was given: judge whether the diff does what the task title says, and flag changes outside the claims.",
                t.id(),
                t.get("title"),
                t.get("project"),
                task::claims_of(&t).join(", ")
            )),
            "task title and claims",
            String::new(),
            String::new(),
        ),
    };
    let _lock = match entries_lock(cfg) {
        Ok(l) => l,
        Err(c) => return c,
    };
    let all = match load_entries(cfg) {
        Ok(a) => a,
        Err(e) => {
            return fail(
                EXIT_ERROR,
                format!("cannot read the queue, so nothing was queued: {e}"),
            )
        }
    };
    if let Some(x) = all
        .iter()
        .find(|x| x.get("task") == task_id && is_open(x.status()))
    {
        return fail(EXIT_RETRY, format!("task {task_id} is already in the queue as {} ({}); a task has one open entry at a time (queued, running, blocked, stale and approved entries are open). Run it with `queue run --entry {}`, or cancel it with `queue cancel {}`, then add again", x.id(), x.status(), x.id(), x.id()));
    }
    // LEFT-TRAIN RULE (see `Run::leave_train`): an earlier entry of this task left a merge train with its branch chained on other
    // entries' commits; while the branch still carries them and main does not, a new entry would review their code as this task's
    for x in all.iter().filter(|x| x.get("task") == task_id) {
        match chained_base(&dir, &branch, x) {
            Ok(None) => {}
            Ok(Some(chained_on)) => {
                let main = trunk_name(&dir);
                return refuse(format!(
                    "its earlier queue entry {} {}",
                    x.id(),
                    left_train_text(&main, &branch, &chained_on)
                ));
            }
            Err(e) => return refuse(e.to_string()),
        }
    }
    let prev_blocking = all
        .iter()
        .rev()
        .find(|x| x.get("task") == task_id && x.status() == REJECTED && !x.get("blocking").is_empty())
        .map(|x| x.get("blocking").to_string())
        .unwrap_or_default();
    let mut e = match record::create_ext(
        &queue_dir(cfg),
        &format!("q-{}", job::file_stamp(now_secs())),
        EXT,
    ) {
        Ok(r) => r,
        Err(err) => return fail(EXIT_ERROR, format!("cannot create a queue entry: {err}")),
    };
    e.set("task", task_id);
    e.set("project", t.get("project"));
    e.set("branch", branch);
    e.set("risk", risk);
    e.set("coder", coder);
    e.set("brief", brief);
    e.set("brief_source", brief_source);
    if !brief_path.is_empty() {
        e.set("brief_path", brief_path);
        e.set("brief_sha256", brief_sha256);
    }
    if !prev_blocking.is_empty() {
        e.set("prev_blocking", prev_blocking);
    }
    e.set("status", QUEUED);
    e.set("attempt", "0");
    e.set("created", now_secs().to_string());
    if let Err(err) = e.save() {
        return fail(
            EXIT_ERROR,
            format!("cannot write the queue entry {}: {err}", e.path.display()),
        );
    }
    println!("{}", e.id());
    println!("queued task {task_id} ({risk} risk, coder {coder}); `broadsword queue run` will review it with `{}` and merge it if it passes", gating_model(cfg, risk, coder).map_or_else(|_| "no allowed model (the entry will be blocked)".to_string(), |g| if g.why.is_empty() { g.model } else { format!("{} ({})", g.model, g.why) }));
    ExitCode::SUCCESS
}
