//! Detect missing or mismatched local review records. These hashes protect
//! against stale or partial state, not a writer who can replace both files.
use super::{gate, has_mechanical_donecheck, queue_dir, sha256_hex, Run};

impl Run<'_> {
    fn review_binding(&self) -> String {
        let mut bytes = Vec::new();
        let mut include = |s: &str| {
            bytes.extend_from_slice(&(s.len() as u64).to_le_bytes());
            bytes.extend_from_slice(s.as_bytes());
        };
        include(self.e.id());
        for key in [
            "attempt",
            "project",
            "main_branch",
            "task",
            "branch",
            "base_head",
            "reviewed_orig_tip",
            "reviewed_tip",
            "risk",
            "coder",
            "reviewer_model",
            "reviewer_cli",
            "gate",
            "gate_model_used",
            "test_hook",
            "verdict",
            "review_file",
            "review_sha256",
            "diff_sha256",
            "prompt_sha256",
        ] {
            include(self.e.get(key));
        }
        // Low-risk observations can finish after the gate has been consumed.
        if self.e.get("risk") == "high" {
            for key in [
                "done_check",
                "shadow_model",
                "shadow_verdict",
                "shadow_file",
                "shadow_sha256",
                "shadow_model_used",
                "shadow_reason",
                "advisory_verdict",
            ] {
                include(self.e.get(key));
            }
        }
        sha256_hex(&bytes)
    }

    pub(in crate::queue) fn bind_review(&mut self) {
        self.e.set("review_binding", self.review_binding());
    }

    fn matches_review_file(&self, suffix: &str, digest: &str) -> bool {
        let Some(attempt) = self.e.get_num("attempt").filter(|&n| n > 0) else {
            return false;
        };
        let id = self.e.id();
        if self.e.path.file_stem().and_then(|s| s.to_str()) != Some(id) {
            return false;
        }
        // Derive the path. Never open a path supplied by a record field.
        let name = if attempt == 1 {
            format!("{id}.{suffix}")
        } else {
            format!("{id}.{attempt}.{suffix}")
        };
        let path = queue_dir(self.cfg).join(name);
        path.symlink_metadata().is_ok_and(|m| m.is_file())
            && std::fs::read(path).is_ok_and(|bytes| sha256_hex(&bytes) == digest)
    }

    pub(in crate::queue) fn review_problem(&self) -> Option<String> {
        let high = self.e.get("risk") == "high";
        if high && !has_mechanical_donecheck(self.e.get("done_check")) {
            return Some(
                "high-risk entry requires at least one mechanically executed donecheck command"
                    .into(),
            );
        }
        if high && self.e.get("shadow_verdict") == "PENDING" {
            return Some("high-risk comparison interrupted before recording its result; blocked for human review".into());
        }
        let verdict = self.e.get("verdict");
        if let Some(reason) = self.high_risk_disagreement(verdict) {
            return Some(reason);
        }
        if verdict != "PASS" {
            return None; // The caller reports the original rejection.
        }
        let coder = self.e.get("coder");
        let model = self.e.get("reviewer_model");
        if coder.trim().is_empty() || model.trim().is_empty() || gate::same_model(coder, model) {
            return Some(
                "missing or non-independent reviewer identity; a fresh review is required".into(),
            );
        }
        if self.e.get("review_binding") != self.review_binding()
            || !self.matches_review_file("review", self.e.get("review_sha256"))
            || (high
                && !self.e.get("shadow_file").is_empty()
                && !self.matches_review_file("shadow.review", self.e.get("shadow_sha256")))
        {
            return Some(
                "missing or changed review evidence for this attempt; a fresh review is required"
                    .into(),
            );
        }
        None
    }
}
