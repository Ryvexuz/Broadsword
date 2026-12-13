use super::entry::queue_dir;
use super::view::short;
use super::{Run, EXIT_REJECTED, EXIT_RETRY, R, REJECTED, STALE};
use crate::config::Config;
use crate::reviewer::{self, CallError};
use crate::wtgit;

mod gate;
mod shadow;

#[cfg(test)]
use gate::same_model;
use gate::GateBackend;
pub(super) use gate::{effort_for, gating_model, routing_tier};
pub(super) use shadow::DeferredShadow;

/// What a shadow review records in the entry (cleared on a fresh attempt).
/// How the GPT client is named in a review file and the entry.
const SHADOW_CLIENT_LABEL: &str = "clients/openai_review.py";

pub(super) use super::advisory::REVIEW_KEYS as SHADOW_KEYS;

impl<'a> Run<'a> {
    // -- step 4: review ---------------------------------------------------------------------

    pub(super) fn s_review(&mut self) -> R<()> {
        self.set_step("review")?;
        if !self.e.get("verdict").is_empty() {
            self.log("review", "the verdict is already recorded (this run resumed): the reviewer is not asked again")?;
            return self.recorded_verdict_ok();
        }
        let (dir, branch) = (self.dir.clone(), self.branch());
        let gate = match gating_model(self.cfg, self.e.get("risk"), self.e.get("coder")) {
            Ok(g) => g,
            Err(msg) => return Err(self.blocked(&msg)),
        };
        // Check, review and merge are bound to ONE commit: the one the check passed on. A branch that moved since (a commit added
        // after the check, live or before a resume) was never checked, so it is never reviewed and never merged.
        let checked = self.e.get("checked_tip").to_string();
        let tip = self.g(wtgit::branch_tip(&dir, &branch))?;
        if checked.is_empty() {
            return Err(self.end(STALE, &format!("no checked commit is recorded for this entry, so nothing was reviewed or merged. Run `queue run --entry {}` to check it", self.e.id()), EXIT_RETRY));
        }
        if tip != checked {
            return Err(self.end(STALE, &format!("branch changed after check: `{branch}` was checked at {} but is at {} now; the new commit(s) were never checked, so nothing was reviewed or merged. Run `queue run --entry {}` to rebase and check it again", short(&checked), short(&tip), self.e.id()), EXIT_RETRY));
        }
        let base = self.e.get("base_head").to_string();
        let diff = self.g(wtgit::diff_since(&dir, &base, &checked))?;
        if diff.trim().is_empty() {
            return Err(self.blocked("the diff against main is empty: nothing to review or merge"));
        }
        let max = self.cfg.reviewer_diff_max_kb * 1024;
        if diff.len() as u64 > max {
            return Err(self.blocked(&format!("the diff is {} KB, over reviewer_diff_max_kb = {}: it is never cut, so it is never sent. Split the task into smaller ones", diff.len() / 1024, self.cfg.reviewer_diff_max_kb)));
        }
        let backend = match reviewer::backend(self.cfg) {
            Ok(b) => b,
            Err(m) => return Err(self.blocked(&m)),
        };
        let cli = match backend.prepare(self.cfg) {
            Ok(c) => c,
            Err(m) => {
                return Err(self.blocked(&format!(
                    "the reviewer CLI was refused: {m}. No model was called, nothing merged"
                )))
            }
        };
        let calls = self.e.get_num("review_calls").unwrap_or(0);
        if calls >= self.cfg.reviewer_max_calls_per_entry {
            return Err(self.blocked(&format!("review call cap reached: this entry already made {calls} reviewer call(s) (reviewer_max_calls_per_entry = {}); no model was called, nothing merged. Cancel it and queue the task again if more reviews are wanted", self.cfg.reviewer_max_calls_per_entry)));
        }
        if self.e.get("risk") == "high" && !has_mechanical_donecheck(self.e.get("done_check")) {
            return Err(self.blocked("high-risk entry requires at least one mechanically executed donecheck command (`broadsword build|run ...`); none was run (`NOT RUN (manual)` alone or missing Done check cannot pass `--risk high`)"));
        }
        let directives = reviewer::scan_diff_directives(&diff);
        if !directives.is_empty() {
            self.e.set("injection_warnings", directives.join("\n"));
            self.log(
                "review",
                &format!(
                    "warning: detected {} reviewer-addressed directive(s) in diff: {}",
                    directives.len(),
                    directives.join("; ")
                ),
            )?;
        } else {
            self.e.set("injection_warnings", "");
        }
        self.e.set("reviewed_tip", checked.clone());
        self.e.set("reviewer_cli", cli.path.clone());
        self.e
            .set("test_hook", if cli.test_hook { "true" } else { "false" });
        self.save()?;
        if cli.test_hook {
            println!("TEST HOOK ACTIVE: reviewer CLI is {}", cli.path);
        } else {
            println!("queue entry {}: reviewer CLI is {}", self.e.id(), cli.path);
        }
        let tier = routing_tier(self.e.get("risk"), diff.len());
        self.e.set("routing_tier", tier);
        let prev_blocking = if !self.e.get("prev_blocking").is_empty() {
            self.e.get("prev_blocking").to_string()
        } else {
            self.e.get("blocking").to_string()
        };
        let brief = with_done_check(self.e.get("brief"), self.e.get("done_check"));
        let tail_budget = (self.cfg.reviewer_check_tail_kb as usize)
            .saturating_mul(1024)
            .max(512);
        let trimmed_tail = trim_check_tail(self.e.get("check_tail"), tail_budget);
        let prompt = self.secrets.redact(&reviewer::build_prompt(
            &brief,
            self.e.get("check_summary"),
            &trimmed_tail,
            &diff,
        ));
        let short_note = if self.secrets.short_count() > 0 {
            format!("; {} value(s) of .env are shorter than {} characters: not redacted from text (too common) but kept out of the reviewer's environment", self.secrets.short_count(), self.cfg.redact_min_chars)
        } else {
            String::new()
        };
        // Which gate runs: a GPT gate first when the rule picked one; a SKIPPED GPT call falls back to Claude in this same run.
        let mut model = gate.model.clone();
        let mut gpt_answer = None;
        self.e.set("gate", "claude");
        if gate.backend == GateBackend::Gpt {
            self.e.set("reviewer_model", model.clone());
            self.e.set("reviewer_effort", "");
            match self.gpt_gate(&model, &prompt)? {
                Ok(answer) => {
                    self.e.set("gate", "gpt");
                    gpt_answer = Some(answer);
                }
                Err(reason) => {
                    model = gate.fallback.clone().unwrap_or_default();
                    self.e.set(
                        "gate",
                        format!("fallback: GPT gate `{}` SKIPPED ({reason})", gate.model),
                    );
                    self.log("review", &format!("the GPT gate `{}` was SKIPPED: {reason}; the Claude reviewer `{model}` gates this entry in the same run", gate.model))?;
                }
            }
        }
        let answered = if let Some((review, script, hook)) = gpt_answer {
            self.e
                .set("reviewer_cli", format!("{script} ({SHADOW_CLIENT_LABEL})"));
            self.e.set("test_hook", if hook { "true" } else { "false" });
            (
                review,
                format!("openai ({SHADOW_CLIENT_LABEL})"),
                script,
                hook,
            )
        } else {
            let effort = effort_for(self.cfg, self.e.get("risk")).to_string();
            self.e.set("reviewer_model", model.clone());
            self.e.set("reviewer_effort", effort.clone());
            let n = self.take_review_call()?;
            self.log("review", &format!("calling the {} reviewer `{model}` through {}{} on {} (diff {} bytes, commit {}, call {n} of at most {}); this spends money and uses the network{short_note}", backend.name(), cli.path, if cli.test_hook { " [TEST HOOK]" } else { "" }, if self.e.get("risk") == "high" { "a high-risk change" } else { "a low-risk change" }, diff.len(), short(&checked), self.cfg.reviewer_max_calls_per_entry))?;
            let r = match backend.call(self.cfg, &cli, &model, &effort, crate::reviewer::gate_system_prompt(self.e.get("risk")), &prompt) {
                Ok(r) => r,
                Err(CallError::Timeout(s)) => return Err(self.blocked(&format!("the reviewer `{model}` gave no answer within {s} s (reviewer_timeout_seconds) and was killed: no verdict, nothing merged. Run `queue run --entry {}` to ask again", self.e.id()))),
                Err(CallError::Start(m) | CallError::Failed(m)) => return Err(self.blocked(&format!("the reviewer `{model}` could not be used: {m}. No verdict, nothing merged. Fix it, then `queue run --entry {}`", self.e.id()))),
            };
            (
                r,
                backend.name().to_string(),
                cli.path.clone(),
                cli.test_hook,
            )
        };
        let (review, backend_name, cli_path, test_hook) = answered;
        let used = if self.e.get("gate") == "gpt" && review.model_reported != Some(true) {
            "model not reported".to_string()
        } else {
            review.models_used.join(", ")
        };
        self.e.set("gate_model_used", used);
        let verdict = reviewer::judge(&review);
        let file = self.write_review(
            &model,
            &checked,
            &base,
            prompt.len(),
            (&backend_name, &cli_path, test_hook),
            &review,
            &verdict,
        )?;
        self.e
            .set("verdict", if verdict.pass { "PASS" } else { "FAIL" });
        let repeated = if verdict.pass {
            Vec::new()
        } else {
            repeated_blocking_findings(&prev_blocking, &verdict.blocking)
        };
        if !repeated.is_empty() {
            self.e.set("loop_breaker", repeated.join("\n"));
            self.log(
                "review",
                &format!(
                    "loop_breaker: {} blocking finding(s) recurred verbatim/normalized from prior rejection; escalating note",
                    repeated.len()
                ),
            )?;
        } else {
            self.e.set("loop_breaker", "");
        }
        self.e.set("blocking", verdict.blocking.join("\n"));
        self.e.set("minor", verdict.minor.join("\n"));
        self.e
            .set("cost_usd", review.cost_usd.clone().unwrap_or_default());
        self.e.set(
            "tokens_in",
            review
                .input_tokens
                .map(|n| n.to_string())
                .unwrap_or_default(),
        );
        self.e.set(
            "tokens_out",
            review
                .output_tokens
                .map(|n| n.to_string())
                .unwrap_or_default(),
        );
        self.e.set("review_file", file.clone());
        let advisory = self.prepare_advisory(&prompt);
        // Persist the reservation together with the gate. A crash between these
        // two reviews must never look like a completed high-risk comparison.
        let shadow = self.reserve_shadow();
        self.save()?;
        self.log("review", &format!("{} by `{model}` (gate: {}); {} blocking, {} minor; cost {} USD; full output in {file}", self.e.get("verdict"), self.e.get("gate"), verdict.blocking.len(), verdict.minor.len(), review.cost_usd.as_deref().unwrap_or("unknown")))?;
        if let Some(advisory) = advisory {
            advisory.start();
        }
        if shadow {
            self.log("shadow", &format!("reserved shadow reviewer `{}` (at most {} s); a live call spends money and uses the network", self.cfg.shadow_reviewer_model, self.cfg.shadow_reviewer_timeout_seconds))?;
            if self.e.get("risk") == "low" {
                self.deferred_shadow = Some(DeferredShadow::new(self, prompt));
            } else {
                let result = shadow::request(self.cfg, self.e.get("task"), &prompt);
                self.record_shadow(result)?;
            }
        }
        let gate_v = if verdict.pass { "PASS" } else { "FAIL" };
        if let Some(msg) = self.high_risk_disagreement(gate_v) {
            return Err(self.blocked(&msg));
        }
        if verdict.pass {
            return Ok(());
        }
        let mut why = if verdict.note.is_empty() {
            verdict.blocking.join("; ")
        } else {
            format!("{} ({})", verdict.note, verdict.blocking.join("; "))
        };
        if !repeated.is_empty() {
            why.push_str(&format!(
                " [loop_breaker: repeated blocking finding(s): {}]",
                repeated.join("; ")
            ));
        }
        Err(self.end(REJECTED, &format!("the `{model}` reviewer FAILED it: {why}. The task is still running and its worktree is kept: fix, commit, and queue it again with `queue add`. Full review: {file}"), EXIT_REJECTED))
    }

    /// Count one reviewer call (checked against `reviewer_max_calls_per_entry`, saved BEFORE the call, so a run that dies in the middle
    /// of it still paid for one). Returns the number of this call.
    fn take_review_call(&mut self) -> R<u64> {
        let calls = self.e.get_num("review_calls").unwrap_or(0);
        if calls >= self.cfg.reviewer_max_calls_per_entry {
            return Err(self.blocked(&format!("review call cap reached: this entry already made {calls} reviewer call(s) (reviewer_max_calls_per_entry = {}); no model was called, nothing merged. Cancel it and queue the task again if more reviews are wanted", self.cfg.reviewer_max_calls_per_entry)));
        }
        self.e.set("review_calls", (calls + 1).to_string());
        self.save()?;
        Ok(calls + 1)
    }

    /// The GPT gate: the gating prompt to `model` through clients/openai_review.py, the same program (so the same daily cap and ledger,
    /// call type `gate`) the shadow review uses. Ok(Err(reason)) means the call was SKIPPED (no python or script, cap reached, GPT
    /// unavailable, error, timeout, output that is not the wrapper's JSON, or another model answering): the caller falls back to
    /// Claude in the same run. Ok(Ok(..)) is an answer to judge like a Claude one: (review, script, test hook).
    fn gpt_gate(
        &mut self,
        model: &str,
        prompt: &str,
    ) -> R<Result<(reviewer::Review, String, bool), String>> {
        let (python, script) = match reviewer::resolve_shadow(self.cfg) {
            Ok(p) => p,
            Err(m) => return Ok(Err(m)),
        };
        let hook = std::env::var(reviewer::SHADOW_SCRIPT_ENV).is_ok_and(|v| !v.trim().is_empty());
        let n = self.take_review_call()?;
        self.log("review", &format!("calling the GPT gate `{model}` through {script}{} (call {n} of at most {}, at most {} s); this spends money (plan, then credits under the daily cap) and uses the network", if hook { " [TEST HOOK]" } else { "" }, self.cfg.reviewer_max_calls_per_entry, self.cfg.reviewer_timeout_seconds))?;
        let one_line = |m: &str| {
            m.lines()
                .next()
                .unwrap_or("")
                .chars()
                .take(300)
                .collect::<String>()
        };
        let gpt = shadow::gpt_call_lock(); // PARALLEL REVIEW: one GPT call at a time (see `GPT_CALL`)
        let answer = reviewer::call_gpt(
            self.cfg,
            &python,
            &script,
            model,
            reviewer::gate_system_prompt(self.e.get("risk")),
            prompt,
            "gate",
            self.e.get("task"),
            self.cfg.reviewer_timeout_seconds,
        );
        drop(gpt);
        Ok(match answer {
            Err(CallError::Timeout(s)) => {
                Err(format!("no answer within {s} s (reviewer_timeout_seconds)"))
            }
            Err(CallError::Start(m) | CallError::Failed(m)) => Err(one_line(&m)),
            Ok(r) => match &r.invalid {
                Some(why) => Err(one_line(why)),
                None => Ok((r, script, hook)),
            },
        })
    }

    /// A verdict is already recorded (a resumed run). Returns Ok only for a PASS on exactly the checked commit; anything else ends
    /// the entry the way a fresh run would, so no resumed entry can be stuck `running` (which would block `queue run` for all):
    /// not PASS -> `rejected` exactly as a fresh FAIL (task running, worktree kept, `queue add` works again);
    /// a PASS without a recorded reviewed or checked commit, or for another commit -> `stale` (`queue run --entry` starts a fresh attempt).
    pub(super) fn recorded_verdict_ok(&mut self) -> R<()> {
        let id = self.e.id().to_string();
        if self.e.get("risk") == "high" && !has_mechanical_donecheck(self.e.get("done_check")) {
            return Err(self.blocked("high-risk entry requires at least one mechanically executed donecheck command (`broadsword build|run ...`); none was run (`NOT RUN (manual)` alone or missing Done check cannot pass `--risk high`)"));
        }
        if self.e.get("risk") == "high" && self.e.get("shadow_verdict") == "PENDING" {
            return Err(self.blocked("high-risk comparison interrupted before recording its result; blocked for human review"));
        }
        let recorded_v = self.e.get("verdict").to_string();
        if let Some(msg) = self.high_risk_disagreement(&recorded_v) {
            return Err(self.blocked(&msg));
        }
        if recorded_v != "PASS" {
            let model = self.e.get("reviewer_model").to_string();
            let file = self.e.get("review_file").to_string();
            let blocking = self.e.get("blocking").replace('\n', "; ");
            let why = if blocking.is_empty() {
                format!("verdict `{}`", self.e.get("verdict"))
            } else {
                blocking
            };
            return Err(self.end(REJECTED, &format!("the `{model}` reviewer FAILED it: {why}. The task is still running and its worktree is kept: fix, commit, and queue it again with `queue add`. Full review: {file}"), EXIT_REJECTED));
        }
        let (checked, reviewed) = (
            self.e.get("checked_tip").to_string(),
            self.e.get("reviewed_tip").to_string(),
        );
        if checked.is_empty() || reviewed.is_empty() || checked != reviewed {
            return Err(self.end(STALE, &format!("the recorded PASS does not name the checked commit (checked `{}`, reviewed `{}`), so it cannot be trusted; nothing was merged. Run `queue run --entry {id}` to check and review it again", short(&checked), short(&reviewed)), EXIT_RETRY));
        }
        Ok(())
    }

    /// The review file: header lines, then the reviewer's raw output. Returns its path relative to root. Written atomically.
    #[allow(clippy::too_many_arguments)]
    fn write_review(
        &mut self,
        model: &str,
        tip: &str,
        base: &str,
        prompt_bytes: usize,
        via: (&str, &str, bool),
        r: &reviewer::Review,
        v: &reviewer::Verdict,
    ) -> R<String> {
        let attempt = self.e.get_num("attempt").unwrap_or(1);
        let name = if attempt <= 1 {
            format!("{}.review", self.e.id())
        } else {
            format!("{}.{attempt}.review", self.e.id())
        };
        let path = queue_dir(self.cfg).join(&name);
        let or_unknown = |o: Option<String>| o.unwrap_or_else(|| "unknown".into());
        let text = format!(
            "entry: {}\nattempt: {attempt}\ntask: {}\nbackend: {}\nreviewer cli: {}\ntest_hook: {}\ngate: {}\nmodel: {model}\nmodels reported by the backend: {}\nrisk: {}\ncoder: {}\nreviewed commit: {tip}\ndiff base: {base}\nprompt bytes: {prompt_bytes}\ncost_usd: {}\ninput tokens: {}\noutput tokens: {}\nverdict: {} (answer followed the format: {})\n{}blocking:\n{}\nminor:\n{}\n--- raw reviewer output (exactly as printed) ---\n{}\n",
            self.e.id(),
            self.e.get("task"),
            via.0,
            via.1,
            via.2,
            self.e.get("gate"),
            if r.models_used.is_empty() { "-".to_string() } else { r.models_used.join(", ") },
            self.e.get("risk"),
            self.e.get("coder"),
            or_unknown(r.cost_usd.clone()),
            or_unknown(r.input_tokens.map(|n| n.to_string())),
            or_unknown(r.output_tokens.map(|n| n.to_string())),
            if v.pass { "PASS" } else { "FAIL" },
            if v.parsed { "yes" } else { "NO" },
            if v.note.is_empty() { String::new() } else { format!("note: {}\n", v.note) },
            v.blocking.iter().map(|b| format!("  {b}")).collect::<Vec<_>>().join("\n"),
            v.minor.iter().map(|b| format!("  {b}")).collect::<Vec<_>>().join("\n"),
            r.raw
        );
        let text = self.secrets.redact(&text);
        let tmp = path.with_extension("review.tmp");
        let written =
            std::fs::write(&tmp, text.as_bytes()).and_then(|_| std::fs::rename(&tmp, &path));
        if let Err(e) = written {
            return Err(self.internal(&format!(
                "cannot write the review file {}: {e}",
                path.display()
            )));
        }
        Ok(path
            .strip_prefix(&self.cfg.root)
            .unwrap_or(&path)
            .to_string_lossy()
            .replace('\\', "/"))
    }

    fn high_risk_disagreement(&self, gate_verdict: &str) -> Option<String> {
        if self.e.get("risk") != "high" || !matches!(gate_verdict, "PASS" | "FAIL") {
            return None;
        }
        for (which, field) in [
            ("shadow", "shadow_verdict"),
            ("advisory", "advisory_verdict"),
        ] {
            let other = self.e.get(field);
            if matches!(other, "PASS" | "FAIL") && other != gate_verdict {
                return Some(format!(
                    "gating reviewer ({gate_verdict}) and {which} reviewer ({other}) disagreed on high-risk entry; blocked for human review"
                ));
            }
        }
        None
    }
}

/// True only if the queue mechanically executed at least one `donecheck` command (`Item::Run`)
/// and recorded a `PASS` result for it. `NOT RUN (manual)` items alone or missing Done checks return false.
pub(super) fn has_mechanical_donecheck(done_check: &str) -> bool {
    let mut ran_count_ok = false;
    let mut saw_run_header = false;
    let mut saw_run_pass = false;
    for line in done_check.lines() {
        if let Some((_, rest)) = line.split_once("runnable, ") {
            if let Some((num, _)) = rest.split_once(" run by the queue") {
                if num.trim().parse::<usize>().is_ok_and(|n| n >= 1) {
                    ran_count_ok = true;
                }
            }
        }
        if line.starts_with('[') && line.contains("] RUN:") {
            saw_run_header = true;
        } else if saw_run_header && line.trim_start().starts_with("result: PASS;") {
            saw_run_pass = true;
        }
    }
    ran_count_ok && saw_run_pass
}

fn trim_check_tail(tail: &str, max_bytes: usize) -> String {
    if tail.len() <= max_bytes || max_bytes < 64 {
        return tail.to_string();
    }
    let head_budget = (max_bytes / 6).max(32);
    let tail_budget = max_bytes.saturating_sub(head_budget + 48);
    let mut head_end = head_budget.min(tail.len());
    while head_end > 0 && !tail.is_char_boundary(head_end) {
        head_end -= 1;
    }
    if let Some(nl) = tail[..head_end].rfind('\n') {
        head_end = nl;
    }
    let mut tail_start = tail.len().saturating_sub(tail_budget);
    while tail_start < tail.len() && !tail.is_char_boundary(tail_start) {
        tail_start += 1;
    }
    if tail_start <= head_end {
        return tail.to_string();
    }
    if let Some(nl) = tail[tail_start..].find('\n') {
        if tail_start + nl + 1 < tail.len() {
            tail_start += nl + 1;
        }
    }
    let omitted = tail_start.saturating_sub(head_end);
    format!(
        "{}\n... [{omitted} bytes trimmed for prompt token budget] ...\n{}",
        tail[..head_end].trim_end(),
        tail[tail_start..].trim_start()
    )
}

fn normalize_finding(s: &str) -> String {
    s.split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_ascii_lowercase()
}

fn repeated_blocking_findings(prev_blocking: &str, new_blocking: &[String]) -> Vec<String> {
    let prev: Vec<String> = prev_blocking
        .lines()
        .map(normalize_finding)
        .filter(|l| !l.is_empty())
        .collect();
    if prev.is_empty() {
        return Vec::new();
    }
    new_blocking
        .iter()
        .filter(|b| {
            let norm = normalize_finding(b);
            !norm.is_empty() && prev.iter().any(|p| p == &norm)
        })
        .cloned()
        .collect()
}

/// The last `max` bytes of a file as text (empty if it cannot be read). Cut at a line start when it cut anything.
/// The brief as the reviewer gets it: the brief, then the done check the queue ran (`s_done_check`).
fn with_done_check(brief: &str, done_check: &str) -> String {
    let body = if done_check.is_empty() {
        "not recorded for this entry (its check step ran before the queue ran done checks); nothing was run by the queue"
    } else {
        done_check
    };
    format!("{brief}\n\nDONE CHECK, RUN BY THE QUEUE (the brief's done-check commands that the queue may run were run by it on the reviewed commit, and this is their real output; a line marked NOT RUN was not run by anyone here, so do not take it as passed):\n{body}")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn same_model_ignores_case_and_space() {
        assert!(same_model("Opus", " opus "));
        assert!(!same_model("haiku", "opus"));
    }

    #[test]
    fn mechanical_donecheck_requires_at_least_one_executed_pass() {
        assert!(!has_mechanical_donecheck(""));
        assert!(!has_mechanical_donecheck(
            "commit: abc\nThe brief has no \"Done check\" section: nothing was run by the queue.\n"
        ));
        assert!(!has_mechanical_donecheck("1 item(s) in the brief's Done check: 0 runnable, 0 run by the queue, 0 COVERED by the queue's check, 1 NOT RUN.\n\n[1] NOT RUN (manual): python check.py\n"));
        assert!(!has_mechanical_donecheck("1 item(s) in the brief's Done check: 0 runnable, 0 run by the queue, 1 COVERED by the queue's check, 0 NOT RUN.\n\n[1] COVERED by the queue's check\n"));
        assert!(has_mechanical_donecheck("2 item(s) in the brief's Done check: 1 runnable, 1 run by the queue, 0 COVERED by the queue's check, 1 NOT RUN.\n\n[1] RUN: broadsword build p --task t-1\n  argv: [\"build\"]\n  result: PASS; exit 0; 0.5 s\n"));
    }

    #[test]
    fn check_tail_trimmer_preserves_head_and_tail_within_budget() {
        let short = "ok\n";
        assert_eq!(trim_check_tail(short, 1024), short);

        let lines: String = (0..100).map(|i| format!("line {i:03}: compiler output detail\n")).collect();
        let trimmed = trim_check_tail(&lines, 400);
        assert!(trimmed.len() <= 450, "len={}", trimmed.len());
        assert!(trimmed.contains("line 000:"), "{trimmed}");
        assert!(trimmed.contains("line 099:"), "{trimmed}");
        assert!(trimmed.contains("bytes trimmed for prompt token budget"), "{trimmed}");
    }

    #[test]
    fn loop_breaker_detects_recurring_normalized_blocking_findings() {
        let prev = "Missing error check in parse()\nunused import foo";
        let repeated = repeated_blocking_findings(
            prev,
            &[
                "  missing  error check   in parse() ".to_string(),
                "new issue".to_string(),
            ],
        );
        assert_eq!(repeated, vec!["  missing  error check   in parse() "]);
        assert!(repeated_blocking_findings("", &["anything".to_string()]).is_empty());
    }
}
