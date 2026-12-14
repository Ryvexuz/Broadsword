use super::*;
use crate::queue::{MERGED, MERGED_CHECK_FAILED, entries_lock, load_entry};
use crate::record::Record;

/// No serialized prompt and no background writer holding an obsolete entry.
/// Only the original driver can issue this call. A retry never reconstructs it.
pub(in crate::queue) struct DeferredShadow {
    id: String,
    task: String,
    attempt: String,
    tip: String,
    base: String,
    coder: String,
    diff_hash: String,
    verdict: String,
    prompt: String,
}

impl DeferredShadow {
    pub(super) fn new(run: &Run<'_>, prompt: String) -> Self {
        Self {
            id: run.e.id().to_string(),
            task: run.e.get("task").to_string(),
            attempt: run.e.get("attempt").to_string(),
            tip: run.e.get("reviewed_tip").to_string(),
            base: run.e.get("base_head").to_string(),
            coder: run.e.get("coder").to_string(),
            diff_hash: run.e.get("diff_sha256").to_string(),
            verdict: run.e.get("verdict").to_string(),
            prompt,
        }
    }

    fn current(&self, cfg: &Config) -> Option<Record> {
        let entry = load_entry(cfg, &self.id).ok()?;
        // A train can rebase identical patches. Its original reviewed tip
        // identifies the prompt, not the rebased tip installed on main.
        let original = match entry.get("reviewed_orig_tip") {
            "" => entry.get("reviewed_tip"),
            other => other,
        };
        (matches!(entry.status(), MERGED | MERGED_CHECK_FAILED | REJECTED)
            && entry.get("risk") == "low"
            && entry.get("task") == self.task
            && entry.get("attempt") == self.attempt
            && !self.tip.is_empty()
            && original == self.tip
            && entry.get("base_head") == self.base
            && entry.get("coder") == self.coder
            && entry.get("diff_sha256") == self.diff_hash
            && entry.get("prompt_sha256") == sha256_hex(self.prompt.as_bytes())
            && entry.get("verdict") == self.verdict
            && entry.get("shadow_model") == cfg.shadow_reviewer_model
            && entry.get("shadow_verdict") == "DEFERRED")
            .then_some(entry)
    }

    pub(in crate::queue) fn finish(self, cfg: &Config) {
        let Some(entry) = self.current(cfg) else {
            return;
        };
        let mut run = Run::new(cfg, entry, std::path::PathBuf::new());
        let result = request(cfg, &self.task, &self.prompt);
        // Never hold either queue lock across a model call. Re-read under
        // the short lock so a superseded or removed entry stays untouched.
        let Ok(_lock) = entries_lock(cfg) else { return };
        let Some(entry) = self.current(cfg) else {
            return;
        };
        run.e = entry;
        if run.record_shadow(result).is_err() {
            eprintln!(
                "queue entry {}: could not record deferred shadow result",
                self.id
            );
        }
    }
}

pub(super) struct Response {
    secs: f64,
    answer: Result<reviewer::Review, CallError>,
}

pub(super) fn request(cfg: &Config, task: &str, prompt: &str) -> Response {
    let start = std::time::Instant::now();
    let answer = reviewer::resolve_shadow(cfg)
        .map_err(CallError::Start)
        .and_then(|(python, script)| {
            reviewer::call_shadow(
                cfg,
                &python,
                &script,
                &cfg.shadow_reviewer_model,
                prompt,
                task,
            )
        });
    Response {
        secs: start.elapsed().as_secs_f64(),
        answer,
    }
}

impl Run<'_> {
    pub(super) fn reserve_shadow(&mut self) -> bool {
        if self.cfg.shadow_reviewer == "off" {
            return false;
        }
        let model = &self.cfg.shadow_reviewer_model;
        self.e.set("shadow_model", model.clone());
        let coder = self.e.get("coder");
        let (state, reason) = if self.e.get("gate") == "gpt" {
            (
                "SKIPPED",
                "the gating review itself was GPT (no second GPT call for the same entry)".into(),
            )
        } else if reviewer::shadow_family(coder) == reviewer::shadow_family(model) {
            (
                "SKIPPED",
                format!(
                    "the coder `{coder}` and the shadow model `{model}` are the same family (a model never reviews its own code)"
                ),
            )
        } else if self.e.get("risk") == "low" {
            (
                "DEFERRED",
                "awaiting a finished attempt and lane release; if interrupted, no replay".into(),
            )
        } else {
            ("PENDING", "awaiting high-risk comparison".into())
        };
        self.e.set("shadow_verdict", state);
        self.e.set("shadow_reason", reason);
        state != "SKIPPED"
    }

    pub(super) fn record_shadow(&mut self, response: Response) -> R<()> {
        let model = self.cfg.shadow_reviewer_model.clone();
        self.e.set("shadow_secs", format!("{:.1}", response.secs));
        let review = match response.answer {
            Ok(r) => r,
            Err(CallError::Timeout(s)) => {
                return self.shadow_end(
                    "ERROR",
                    &format!(
                        "no answer within {s} s (shadow_reviewer_timeout_seconds); it was killed"
                    ),
                );
            }
            Err(CallError::Start(m) | CallError::Failed(m)) => return self.shadow_end("ERROR", &m),
        };
        let v = reviewer::judge(&review);
        let file = self.write_shadow_file(&model, &review, &v)?;
        self.e.set("shadow_file", file);
        self.e.set(
            "shadow_model_used",
            self.secrets.redact(&review.answering_models()),
        );
        self.e.set(
            "shadow_cost_usd",
            self.secrets
                .redact(review.cost_usd.as_deref().unwrap_or("")),
        );
        self.e.set(
            "shadow_tokens",
            match (review.input_tokens, review.output_tokens) {
                (Some(i), Some(o)) => (i + o).to_string(),
                _ => String::new(),
            },
        );
        if review.invalid.is_some() || !v.parsed {
            return self.shadow_end("ERROR", &v.note);
        }
        self.e.set(
            "shadow_blocking",
            v.blocking.join(
                "
",
            ),
        );
        self.shadow_end(if v.pass { "PASS" } else { "FAIL" }, "")
    }

    fn shadow_end(&mut self, verdict: &str, reason: &str) -> R<()> {
        let reason = self.secrets.redact(reason);
        self.e.set("shadow_verdict", verdict);
        self.e.set("shadow_reason", &reason);
        if self.e.get("risk") == "high" {
            self.bind_review();
        }
        self.save()?;
        let policy = if self.e.get("risk") == "high" {
            "disagreement blocks the merge"
        } else {
            "recorded only; the gating review decides"
        };
        println!(
            "queue entry {}: shadow review {verdict}{} ({policy})",
            self.e.id(),
            if reason.is_empty() {
                String::new()
            } else {
                format!(": {reason}")
            }
        );
        self.log(
            "shadow",
            &format!(
                "{verdict}{}",
                if reason.is_empty() {
                    String::new()
                } else {
                    format!(": {reason}")
                }
            ),
        )
    }

    fn write_shadow_file(
        &mut self,
        model: &str,
        r: &reviewer::Review,
        v: &reviewer::Verdict,
    ) -> R<String> {
        let attempt = self.e.get_num("attempt").unwrap_or(1);
        let name = if attempt <= 1 {
            format!("{}.shadow.review", self.e.id())
        } else {
            format!("{}.{attempt}.shadow.review", self.e.id())
        };
        let path = queue_dir(self.cfg).join(&name);
        let policy = if self.e.get("risk") == "high" {
            "disagreement blocks the merge"
        } else {
            "recorded only, never gating"
        };
        let text = format!(
            "entry: {}
attempt: {attempt}
shadow review: {policy}
reviewed commit: {}
diff base: {}
diff sha256: {}
prompt sha256: {}
model: {model}
models reported: {}
verdict: {} (answer followed the format: {})
{}blocking:
{}
--- raw shadow output (exactly as printed) ---
{}
",
            self.e.id(),
            match self.e.get("reviewed_orig_tip") {
                "" => self.e.get("reviewed_tip"),
                original => original,
            },
            self.e.get("base_head"),
            self.e.get("diff_sha256"),
            self.e.get("prompt_sha256"),
            r.answering_models(),
            if v.pass { "PASS" } else { "FAIL" },
            if v.parsed && r.invalid.is_none() {
                "yes"
            } else {
                "NO"
            },
            if v.note.is_empty() {
                String::new()
            } else {
                format!(
                    "note: {}
",
                    v.note
                )
            },
            v.blocking
                .iter()
                .map(|b| format!("  {b}"))
                .collect::<Vec<_>>()
                .join(
                    "
"
                ),
            r.raw
        );
        let text = self.secrets.redact(&text);
        self.e.set("shadow_sha256", sha256_hex(text.as_bytes()));
        let tmp = path.with_extension("review.tmp");
        if let Err(e) =
            std::fs::write(&tmp, text.as_bytes()).and_then(|_| std::fs::rename(&tmp, &path))
        {
            if self.e.get("risk") == "low" {
                return Err(crate::task::fail(
                    crate::queue::EXIT_ERROR,
                    format!(
                        "cannot write the shadow review file {}: {e}",
                        path.display()
                    ),
                ));
            }
            return Err(self.internal(&format!(
                "cannot write the shadow review file {}: {e}",
                path.display()
            )));
        }
        Ok(path
            .strip_prefix(&self.cfg.root)
            .unwrap_or(&path)
            .to_string_lossy()
            .replace('\\', "/"))
    }
}
