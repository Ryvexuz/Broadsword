//! The ONE secret boundary for child processes. Every child Broadsword starts gets the environment this module returns, never
//! the parent's raw one. New spawn sites start their child with `command` (a `Config` in hand) or `command_in` (only a folder in
//! hand: git in `git.rs` and `wtgit.rs`); `tests/scrub.rs` fails on any `Command::new` under `src/` outside this file that is
//! not on its allow-list (each entry says why it is safe).
//!
//! Secret handling for child processes:
//! - a variable whose NAME looks like a secret (`secret_name`) is dropped;
//! - a variable whose VALUE equals or contains a value of `<root>/.env` is dropped;
//! - a `.env` value shorter than the `redact_min_chars` setting is not redacted from text (it would blank ordinary words), but a
//!   variable that EQUALS one is still dropped.
//!
//! Text redaction (`Secrets::redact`) bridges secrets split across `\n` / `\r\n` line breaks, and `RollingRedactor`
//! preserves at least `max_secret_len - 1` non-newline bytes (plus trailing/embedded line breaks and partial credential
//! tokens) across streaming chunk/line boundaries in child logs and done-check output.

use crate::config::{find_config_dir, main_checkout_root, normalize, Config, CONFIG_FILE};
use crate::error::{Error, Result};
use std::collections::{HashSet, VecDeque};
use std::ffi::{OsStr, OsString};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Mutex, OnceLock};
use std::time::SystemTime;

// ---- the rule ---------------------------------------------------------------------------------

fn allowed_env_name(name: &str) -> bool {
    let n = name.to_ascii_uppercase();
    n == "SSH_AUTH_SOCK" || n.starts_with("GIT_AUTHOR_") || n.starts_with("GIT_COMMITTER_")
}

/// Names that carry a secret (case-insensitive, as Windows treats them): `*_API_KEY`, `*_KEY`, `*_TOKEN`, `*_SECRET`, `*_PAT`,
/// `*_PASSWORD`, `*_PASS`, `*_CREDENTIAL*`, `*_AUTH*`, `*_ACCESS_KEY_ID`, `*_SECRET_ACCESS_KEY`, `*_CONNECTION_STRING`,
/// `*_CONN_STR`, `*_PRIVATE_KEY`, `*_DSN`, `*_DATABASE_URL`, `*_DB_URL`, and bare names like `API_KEY`, `TOKEN`, `SECRET`,
/// `PAT`, `PASSWORD`, `PASS`, `AUTHORIZATION`, `DATABASE_URL`, `CONNECTION_STRING`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`.
/// `SSH_AUTH_SOCK`, `GIT_AUTHOR_*`, and `GIT_COMMITTER_*` are explicitly allow-listed against `_AUTH` over-matching.
pub fn secret_name(name: &str) -> bool {
    if allowed_env_name(name) {
        return false;
    }
    let n = name.to_uppercase();
    [
        "_KEY",
        "_TOKEN",
        "_SECRET",
        "_PAT",
        "_PASSWORD",
        "_PASS",
        "_ACCESS_KEY_ID",
        "_SECRET_ACCESS_KEY",
        "_CONNECTION_STRING",
        "_CONN_STR",
        "_PRIVATE_KEY",
        "_DSN",
        "_DATABASE_URL",
        "_DB_URL",
    ]
    .iter()
    .any(|suffix| n.ends_with(suffix))
        || n.contains("_CREDENTIAL")
        || n.contains("_AUTH")
        || [
            "API_KEY",
            "TOKEN",
            "SECRET",
            "PAT",
            "PASSWORD",
            "PASS",
            "AUTHORIZATION",
            "DATABASE_URL",
            "CONNECTION_STRING",
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_SESSION_TOKEN",
            "GOOGLE_APPLICATION_CREDENTIALS",
        ]
        .contains(&n.as_str())
}

const DB_SCHEMES: &[&str] = &[
    "postgres://",
    "postgresql://",
    "mysql://",
    "mongodb+srv://",
    "mongodb://",
    "redis://",
    "rediss://",
    "amqp://",
    "amqps://",
    "mssql://",
    "sqlserver://",
    "http://",
    "https://",
    "ftp://",
    "socks5://",
];

fn starts_with_ascii_ci(haystack: &[u8], lower_needle: &[u8]) -> bool {
    haystack.len() >= lower_needle.len()
        && haystack[..lower_needle.len()]
            .iter()
            .zip(lower_needle)
            .all(|(&h, &n)| h.to_ascii_lowercase() == n)
}

fn db_schemes_for_first_byte(first_lower: u8) -> &'static [&'static [u8]] {
    match first_lower {
        b'p' => &[b"postgres://", b"postgresql://"],
        b'm' => &[b"mysql://", b"mongodb+srv://", b"mongodb://", b"mssql://"],
        b'r' => &[b"redis://", b"rediss://"],
        b'a' => &[b"amqp://", b"amqps://"],
        b's' => &[b"sqlserver://", b"socks5://"],
        b'h' => &[b"http://", b"https://"],
        b'f' => &[b"ftp://"],
        _ => &[],
    }
}

fn is_token_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.' | b'+' | b'/' | b'=')
}

fn is_word_boundary_before(bytes: &[u8], idx: usize) -> bool {
    idx == 0 || !bytes[idx - 1].is_ascii_alphanumeric()
}

/// Scan `text` for high-confidence credential patterns (DB connection URLs with userinfo,
/// HTTP `Bearer` tokens, OpenAI/GitHub/AWS/GCP/Slack API keys) without external regex crates.
/// Calls `on_span(start, end)` for every byte span that should be replaced with `[REDACTED]`.
fn find_pattern_spans(text: &str, mut on_span: impl FnMut(usize, usize)) {
    let bytes = text.as_bytes();
    let mut i = 0usize;
    while i < bytes.len() {
        let b = bytes[i];
        let bl = b.to_ascii_lowercase();
        if !matches!(
            bl,
            b'a' | b'b' | b'f' | b'g' | b'h' | b'm' | b'p' | b'r' | b's' | b'x'
        ) {
            i += 1;
            continue;
        }

        // 1. DB connection string userinfo: `<scheme>://<user[:pass]>@host`
        let schemes = db_schemes_for_first_byte(bl);
        if !schemes.is_empty() {
            if let Some(scheme) = schemes
                .iter()
                .find(|s| starts_with_ascii_ci(&bytes[i..], s))
            {
                let auth_start = i + scheme.len();
                let mut j = auth_start;
                let mut at_pos = None;
                while j < bytes.len() {
                    let c = bytes[j];
                    if c.is_ascii_whitespace()
                        || matches!(c, b'"' | b'\'' | b'<' | b'>' | b'/' | b'?' | b'#')
                    {
                        break;
                    }
                    if c == b'@' {
                        at_pos = Some(j);
                        break;
                    }
                    j += 1;
                }
                if let Some(at) = at_pos {
                    if at > auth_start {
                        on_span(auth_start, at);
                    }
                    i = at + 1;
                    continue;
                }
            }
        }

        // 2. HTTP `Bearer <token>` (case-insensitive keyword, boundary before `Bearer`)
        if bl == b'b'
            && is_word_boundary_before(bytes, i)
            && starts_with_ascii_ci(&bytes[i..], b"bearer ")
        {
            let mut tok_start = i + 7;
            while tok_start < bytes.len() && bytes[tok_start] == b' ' {
                tok_start += 1;
            }
            let mut tok_end = tok_start;
            while tok_end < bytes.len() && is_token_byte(bytes[tok_end]) {
                tok_end += 1;
            }
            if tok_end - tok_start >= 8 && &text[tok_start..tok_end] != "[REDACTED]" {
                on_span(tok_start, tok_end);
                i = tok_end;
                continue;
            }
        }

        // 3. Vendor tokens (`sk-...`, `ghp_...`, `github_pat_...`, `AKIA...`, `ASIA...`, `AIza...`, `xox[baprs]-...`)
        if matches!(b, b'g' | b's' | b'A' | b'x') && is_word_boundary_before(bytes, i) {
            let token_prefix_len = match b {
                b'g' => ["github_pat_", "ghp_", "gho_", "ghu_", "ghs_", "ghr_"]
                    .iter()
                    .find(|p| bytes[i..].starts_with(p.as_bytes()))
                    .map(|p| (p.len(), 12usize)),
                b's' => bytes[i..].starts_with(b"sk-").then_some((3, 12usize)),
                b'A' => bytes[i..].starts_with(b"AIza").then_some((4, 20usize)),
                b'x' => (bytes.len() >= i + 5
                    && bytes[i..].starts_with(b"xox")
                    && matches!(bytes[i + 3], b'b' | b'a' | b'p' | b'r' | b's')
                    && bytes[i + 4] == b'-')
                    .then_some((5, 10usize)),
                _ => None,
            };
            if let Some((plen, min_rest)) = token_prefix_len {
                let mut end = i + plen;
                while end < bytes.len()
                    && (bytes[end].is_ascii_alphanumeric() || matches!(bytes[end], b'_' | b'-'))
                {
                    end += 1;
                }
                if end - (i + plen) >= min_rest {
                    on_span(i, end);
                    i = end;
                    continue;
                }
            }
            if b == b'A'
                && (bytes[i..].starts_with(b"AKIA") || bytes[i..].starts_with(b"ASIA"))
                && bytes.len() >= i + 20
                && bytes[i + 4..i + 20]
                    .iter()
                    .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit())
            {
                let mut end = i + 20;
                while end < bytes.len()
                    && (bytes[end].is_ascii_alphanumeric() || matches!(bytes[end], b'_' | b'-'))
                {
                    end += 1;
                }
                if end == i + 20 {
                    on_span(i, end);
                    i = end;
                    continue;
                }
            }
        }
        i += 1;
    }
}

/// True if `val` contains any embedded connection credential or high-confidence secret token pattern.
pub fn contains_secret_pattern(val: &str) -> bool {
    let mut found = false;
    find_pattern_spans(val, |_, _| found = true);
    found
}

/// Replace embedded secret patterns inside `text` with `[REDACTED]`.
pub fn redact_patterns(text: &str) -> String {
    let mut spans: Vec<(usize, usize)> = Vec::new();
    find_pattern_spans(text, |s, e| spans.push((s, e)));
    if spans.is_empty() {
        return text.to_string();
    }
    spans.sort_unstable();
    let mut merged: Vec<(usize, usize)> = Vec::new();
    for (s, e) in spans {
        match merged.last_mut() {
            Some(last) if s <= last.1 => last.1 = last.1.max(e),
            _ => merged.push((s, e)),
        }
    }
    let mut out = String::with_capacity(text.len());
    let mut at = 0usize;
    for (s, e) in merged {
        out.push_str(&text[at..s]);
        out.push_str("[REDACTED]");
        at = e;
    }
    out.push_str(&text[at..]);
    out
}

/// Every secret value this process knows of:
/// - EVERY value in `<root>/.env` is a secret, whatever its name (`GITHUB_PAT`, `DB_PASSWORD`, `REGION`...);
/// - so is the value of every secret-named variable of the process environment;
/// - if `.env` exists and is unreadable or malformed (e.g. JSON/YAML/broken quotes), `env_error` records the failure so
///   fail-closed spawn helpers refuse or restrict environment inheritance to minimal OS keys.
#[derive(Debug, Default, Clone)]
pub struct Secrets {
    redact: Vec<String>,
    short_env: Vec<String>,
    env_error: Option<String>,
}

fn parse_env_file_strict(path: &Path) -> std::result::Result<Vec<String>, String> {
    let raw = match std::fs::read_to_string(path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(e) => return Err(format!("cannot read {}: {e}", path.display())),
    };
    let trimmed_doc = raw.trim_start();
    if trimmed_doc.starts_with('{') || trimmed_doc.starts_with('[') {
        return Err(format!(
            "{} looks like JSON rather than dotenv KEY=VALUE",
            path.display()
        ));
    }
    let mut v = Vec::new();
    for (idx, raw_line) in raw.lines().enumerate() {
        let line = raw_line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let line = line.strip_prefix("export ").unwrap_or(line).trim_start();
        let Some((key, val)) = line.split_once('=') else {
            return Err(format!(
                "{}:{}: invalid dotenv entry (expected KEY=VALUE, got non-dotenv/YAML syntax)",
                path.display(),
                idx + 1
            ));
        };
        let key = key.trim();
        if key.is_empty() || !key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') {
            return Err(format!(
                "{}:{}: invalid variable name `{key}`",
                path.display(),
                idx + 1
            ));
        }
        let val_trimmed = val.trim();
        let unquoted = if let Some(inner) = val_trimmed.strip_prefix('"') {
            let Some(u) = inner.strip_suffix('"') else {
                return Err(format!(
                    "{}:{}: unterminated double quote",
                    path.display(),
                    idx + 1
                ));
            };
            u
        } else if let Some(inner) = val_trimmed.strip_prefix('\'') {
            let Some(u) = inner.strip_suffix('\'') else {
                return Err(format!(
                    "{}:{}: unterminated single quote",
                    path.display(),
                    idx + 1
                ));
            };
            u
        } else {
            val_trimmed
        };
        if !unquoted.is_empty() {
            v.push(unquoted.to_string());
        }
    }
    Ok(v)
}

/// Best-effort extraction fallback only for recovering arbitrary KEY=VALUE pairs after a strict parse check failed.
fn env_file_values_lenient(path: &Path) -> Vec<String> {
    let mut v = Vec::new();
    if let Ok(text) = std::fs::read_to_string(path) {
        for line in text.lines() {
            let line = line.trim();
            if line.is_empty() || line.starts_with('#') {
                continue;
            }
            let line = line.strip_prefix("export ").unwrap_or(line);
            if let Some((_, val)) = line.split_once('=') {
                let val = val.trim().trim_matches(['"', '\'']);
                if !val.is_empty() {
                    v.push(val.to_string());
                }
            }
        }
    }
    v
}

impl Secrets {
    /// `min_len` is the `redact_min_chars` setting: values shorter than this are not redacted from text (they would blank out
    /// ordinary words); they are still kept out of the child's environment (see `scrub_names`).
    pub fn collect(root: &Path, env: &[(String, String)], min_len: usize) -> Secrets {
        let mut redact: Vec<String> = Vec::new();
        let mut short_env: Vec<String> = Vec::new();
        let dotenv_path = root.join(".env");
        let (vals, env_error) = match parse_env_file_strict(&dotenv_path) {
            Ok(v) => (v, None),
            Err(e) => (env_file_values_lenient(&dotenv_path), Some(e)),
        };
        for val in vals {
            if val.chars().count() >= min_len {
                redact.push(val);
            } else {
                short_env.push(val);
            }
        }
        for (k, val) in env {
            if secret_name(k) && val.chars().count() >= min_len {
                redact.push(val.clone());
            }
        }
        // longest first, so a secret that contains another is replaced whole
        redact.sort_by(|a, b| b.len().cmp(&a.len()).then(a.cmp(b)));
        redact.dedup();
        short_env.sort();
        short_env.dedup();
        Secrets {
            redact,
            short_env,
            env_error,
        }
    }

    /// Non-None when `<root>/.env` existed and could not be read or parsed strictly as dotenv `KEY=VALUE`.
    pub fn env_error(&self) -> Option<&str> {
        self.env_error.as_deref()
    }

    /// How many `.env` values are too short to redact from text.
    pub fn short_count(&self) -> usize {
        self.short_env.len()
    }

    /// Maximum length in bytes of any known literal secret tracked for text redaction.
    pub fn max_secret_len(&self) -> usize {
        self.redact.iter().map(String::len).max().unwrap_or(0)
    }

    /// `text` with every known secret value (including values split across `\n` / `\r\n` line breaks)
    /// and embedded credential pattern replaced by `[REDACTED]`.
    pub fn redact(&self, text: &str) -> String {
        if self.redact.is_empty() {
            return redact_patterns(text);
        }
        let mut out = text.to_string();
        for s in &self.redact {
            out = out.replace(s.as_str(), "[REDACTED]");
            if !s.is_empty()
                && (out.contains('\n') || out.contains('\r'))
                && !s.contains(['\n', '\r'])
            {
                out = redact_split_across_newlines(&out, s);
            }
        }
        redact_patterns(&out)
    }

    /// Create a streaming redactor that preserves at least `max_secret_len - 1` non-newline bytes
    /// across chunk/line boundaries so split secrets cannot slip past boundary reads.
    pub fn rolling_redactor(&self) -> RollingRedactor<'_> {
        RollingRedactor {
            secrets: self,
            buf: String::new(),
            tail_bytes: self.max_secret_len().saturating_sub(1),
        }
    }

    /// Redact a sequence of chunks/lines using a `max_secret_len - 1` non-newline rolling tail across boundaries.
    pub fn redact_chunks<'a, I>(&self, chunks: I) -> String
    where
        I: IntoIterator<Item = &'a str>,
    {
        let mut r = self.rolling_redactor();
        let mut out = String::new();
        for chunk in chunks {
            out.push_str(&r.push(chunk));
        }
        out.push_str(&r.finish());
        out
    }

    /// `kept`, a piece of a longer RAW (not yet redacted) text that was cut at its start, its end or both, made safe to show:
    /// THE one rule for text that is cut or tailed. Besides every whole secret (as `redact`), it masks the longest PREFIX of
    /// `kept` that equals the end of a secret value and the longest SUFFIX that equals the start of one, of 1 byte or more, so
    /// a secret split by the cut never shows in part; and if any secret value is longer than `kept`, all of `kept` is masked
    /// (it could lie wholly inside one). The masked spans are found on the raw text and merged, each run becoming one
    /// `[REDACTED]`, so a secret that overlaps a masked end is covered too. Fail-closed by design: it masks more than needed
    /// (an end that merely looks like the start or end of a secret, even an end that was not cut), never less.
    pub fn redact_cut(&self, kept: &str) -> String {
        if self.redact.iter().any(|s| s.len() > kept.len()) {
            return if kept.is_empty() {
                String::new()
            } else {
                "[REDACTED]".to_string()
            };
        }
        let b = kept.as_bytes();
        let n = b.len();
        let mut spans: Vec<(usize, usize)> = Vec::new();
        for s in self.redact.iter().filter(|s| !s.is_empty()) {
            let sb = s.as_bytes();
            spans.extend(
                kept.match_indices(s.as_str())
                    .map(|(i, m)| (i, i + m.len())),
            );
            // the longest suffix of `kept` that is a prefix of `s` (the cut fell inside `s`, after its start)
            if let Some(p) = (n + 1 - sb.len().min(n)..n).find(|&p| sb.starts_with(&b[p..])) {
                spans.push((p, n));
            }
            // the longest prefix of `kept` that is a suffix of `s` (the cut fell inside `s`, before its end)
            if let Some(q) = (1..sb.len().min(n + 1))
                .rev()
                .find(|&q| sb.ends_with(&b[..q]))
            {
                spans.push((0, q));
            }
        }
        // widen each span to char boundaries (they already are when a secret's bytes match whole characters), then merge
        for sp in spans.iter_mut() {
            while !kept.is_char_boundary(sp.0) {
                sp.0 -= 1;
            }
            while !kept.is_char_boundary(sp.1) {
                sp.1 += 1;
            }
        }
        spans.sort_unstable();
        let mut runs: Vec<(usize, usize)> = Vec::new();
        for (st, en) in spans {
            match runs.last_mut() {
                Some(last) if st <= last.1 => last.1 = last.1.max(en),
                _ => runs.push((st, en)),
            }
        }
        let mut out = String::new();
        let mut at = 0usize;
        for (st, en) in runs {
            out.push_str(&kept[at..st]);
            out.push_str("[REDACTED]");
            at = en;
        }
        out.push_str(&kept[at..]);
        redact_patterns(&out)
    }

    /// Scrub a CLI argument slice before logging or passing to diagnostic output.
    pub fn redact_args(&self, args: &[String]) -> Vec<String> {
        let mut out = Vec::with_capacity(args.len());
        let mut mask_next = false;
        for arg in args {
            if mask_next {
                out.push("[REDACTED]".to_string());
                mask_next = false;
                continue;
            }
            let lower = arg.to_ascii_lowercase();
            if [
                "--api-key",
                "--token",
                "--password",
                "--secret",
                "--bearer",
                "--auth",
            ]
            .contains(&lower.as_str())
            {
                out.push(arg.clone());
                mask_next = true;
                continue;
            }
            if let Some((flag, val)) = arg.split_once('=') {
                let fl = flag.to_ascii_lowercase();
                if !val.is_empty()
                    && (fl.contains("key")
                        || fl.contains("token")
                        || fl.contains("secret")
                        || fl.contains("pass")
                        || fl.contains("auth"))
                {
                    out.push(format!("{flag}=[REDACTED]"));
                    continue;
                }
            }
            out.push(self.redact(arg));
        }
        out
    }

    /// Which variables of `env` the child process must NOT inherit: secret-named ones; any whose value equals or contains a
    /// secret value or embedded secret pattern; any whose value equals a short `.env` value.
    pub fn scrub_names(&self, env: &[(String, String)]) -> Vec<String> {
        env.iter()
            .filter(|(k, v)| {
                secret_name(k)
                    || self.redact.iter().any(|s| v.contains(s.as_str()))
                    || self.short_env.iter().any(|s| v == s)
                    || contains_secret_pattern(v)
            })
            .map(|(k, _)| k.clone())
            .collect()
    }
}

// ---- the boundary -----------------------------------------------------------------------------

const FAIL_CLOSED_SAFE_VARS: &[&str] = &[
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "TMP",
    "TEMP",
    "CARGO_TARGET_DIR",
];

#[derive(Clone, Debug, PartialEq, Eq)]
struct FileStamp {
    exists: bool,
    len: u64,
    modified: Option<SystemTime>,
}

fn file_stamp(path: &Path) -> FileStamp {
    match std::fs::metadata(path) {
        Ok(m) => FileStamp {
            exists: true,
            len: m.len(),
            modified: m.modified().ok(),
        },
        Err(_) => FileStamp {
            exists: false,
            len: 0,
            modified: None,
        },
    }
}

fn canon_key(path: &Path) -> PathBuf {
    std::fs::canonicalize(path).unwrap_or_else(|_| normalize(path))
}

const MAX_CACHE_ENTRIES: usize = 32;

#[derive(Clone)]
struct CachedConfig {
    root: PathBuf,
    stamp: FileStamp,
    cfg: Config,
}

fn config_cache() -> &'static Mutex<VecDeque<CachedConfig>> {
    static CACHE: OnceLock<Mutex<VecDeque<CachedConfig>>> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(VecDeque::new()))
}

#[derive(Clone)]
struct CachedEnv {
    root: PathBuf,
    env_stamp: FileStamp,
    toml_stamp: FileStamp,
    redact_min_chars: u64,
    parent_env: Vec<(OsString, OsString)>,
    secrets: Secrets,
    scrubbed: Vec<(OsString, OsString)>,
}

fn env_cache() -> &'static Mutex<VecDeque<CachedEnv>> {
    static CACHE: OnceLock<Mutex<VecDeque<CachedEnv>>> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(VecDeque::new()))
}

/// Every secret this process knows of: the root's `.env` values and the secret-named variables of the current environment.
pub fn secrets(cfg: &Config) -> Secrets {
    let canon_root = canon_key(&cfg.root);
    let env_stamp = file_stamp(&cfg.root.join(".env"));
    let toml_stamp = file_stamp(&cfg.root.join(CONFIG_FILE));
    let parent_env = sorted_parent_env();
    {
        let cache = env_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some(hit) = cache.iter().find(|e| {
            e.root == canon_root
                && e.env_stamp == env_stamp
                && e.toml_stamp == toml_stamp
                && e.redact_min_chars == cfg.redact_min_chars
                && e.parent_env == parent_env
        }) {
            return hit.secrets.clone();
        }
    }
    let env: Vec<(String, String)> = parent_env
        .iter()
        .map(|(k, v)| {
            (
                k.to_string_lossy().into_owned(),
                v.to_string_lossy().into_owned(),
            )
        })
        .collect();
    Secrets::collect(&cfg.root, &env, cfg.redact_min_chars as usize)
}

/// Fail-closed variant: returns Err when `<root>/.env` exists and cannot be read or parsed strictly.
pub fn try_secrets(cfg: &Config) -> Result<Secrets> {
    let s = secrets(cfg);
    if let Some(err) = s.env_error() {
        return Err(Error::Refused(err.to_string()));
    }
    Ok(s)
}

fn sorted_parent_env() -> Vec<(OsString, OsString)> {
    let mut all: Vec<(OsString, OsString)> = std::env::vars_os().collect();
    all.sort();
    all
}

fn child_env_checked(cfg: &Config) -> Result<Vec<(OsString, OsString)>> {
    let canon_root = canon_key(&cfg.root);
    let env_stamp = file_stamp(&cfg.root.join(".env"));
    let toml_stamp = file_stamp(&cfg.root.join(CONFIG_FILE));
    let parent_env = sorted_parent_env();
    {
        let cache = env_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some(hit) = cache.iter().find(|e| {
            e.root == canon_root
                && e.env_stamp == env_stamp
                && e.toml_stamp == toml_stamp
                && e.redact_min_chars == cfg.redact_min_chars
                && e.parent_env == parent_env
        }) {
            return Ok(hit.scrubbed.clone());
        }
    }

    let text_env: Vec<(String, String)> = parent_env
        .iter()
        .map(|(k, v)| {
            (
                k.to_string_lossy().into_owned(),
                v.to_string_lossy().into_owned(),
            )
        })
        .collect();
    let s = Secrets::collect(&cfg.root, &text_env, cfg.redact_min_chars as usize);
    if let Some(err) = s.env_error() {
        return Err(Error::Refused(err.to_string()));
    }
    let scrubbed = filter_env(&s, parent_env.clone());
    let mut cache = env_cache().lock().unwrap_or_else(|e| e.into_inner());
    if cache.len() >= MAX_CACHE_ENTRIES {
        cache.pop_front();
    }
    cache.push_back(CachedEnv {
        root: canon_root,
        env_stamp,
        toml_stamp,
        redact_min_chars: cfg.redact_min_chars,
        parent_env,
        secrets: s,
        scrubbed: scrubbed.clone(),
    });
    Ok(scrubbed)
}

/// The parent's environment minus every secret-named variable and every variable holding a `.env` or secret-pattern value.
/// Fail closed on malformed/unreadable `.env`: keep ONLY minimal OS path/temp/target execution variables.
pub fn child_env(cfg: &Config) -> Vec<(OsString, OsString)> {
    match child_env_checked(cfg) {
        Ok(env) => env,
        Err(err) => {
            eprintln!(
                "broadsword: fail-closed env scrub ({err}); keeping minimal OS variables only"
            );
            std::env::vars_os()
                .filter(|(k, v)| {
                    let ks = k.to_string_lossy();
                    let vs = v.to_string_lossy();
                    FAIL_CLOSED_SAFE_VARS
                        .iter()
                        .any(|allowed| ks.eq_ignore_ascii_case(allowed))
                        && !contains_secret_pattern(&vs)
                })
                .collect()
        }
    }
}

fn filter_env(secrets: &Secrets, all: Vec<(OsString, OsString)>) -> Vec<(OsString, OsString)> {
    let text: Vec<(String, String)> = all
        .iter()
        .map(|(k, v)| {
            (
                k.to_string_lossy().into_owned(),
                v.to_string_lossy().into_owned(),
            )
        })
        .collect();
    let mut drop: HashSet<String> = secrets
        .scrub_names(&text)
        .into_iter()
        .map(|n| n.to_uppercase())
        .collect(); // Windows names are case-insensitive
                    // the Broadsword markers (`MARKERS`) pass only in their exact shape; the secret rule above still applies to them first
    for (k, v) in &text {
        if let Some((_, _, shape_ok)) = MARKERS
            .iter()
            .find(|(name, _, _)| name.eq_ignore_ascii_case(k))
        {
            if !shape_ok(v) {
                drop.insert(k.to_uppercase());
            }
        }
    }
    all.into_iter()
        .filter(|(k, _)| !drop.contains(&k.to_string_lossy().to_uppercase()))
        .collect()
}

// ---- Broadsword's own markers -----------------------------------------------------------------

/// Set by job.rs on the command of a `run` that holds the build lock, as `<job id>:<pid>` (`run_lock_marker`). A Broadsword
/// call inside that command reads it in `buildsrc::lock` and refuses at once instead of waiting out a lock its parent holds.
pub const RUN_LOCK_MARKER: &str = "BROADSWORD_RUN_HOLDS_BUILD_LOCK";

/// (name, why it is safe, the only value shape that passes).
type Marker = (&'static str, &'static str, fn(&str) -> bool);

/// The allow-list of Broadsword's own variables that cross `child_env`: (name, why it is safe, the only value shape that
/// passes). An entry never overrides the secret rule (a marker holding a secret value is dropped like any variable); it only
/// adds that a malformed value is dropped too.
const MARKERS: &[Marker] = &[(
    RUN_LOCK_MARKER,
    "holds only a job id and a pid (no secret); a nested Broadsword call needs it to refuse at once instead of deadlocking on the build lock its parent run holds (buildsrc::lock)",
    |v| parse_run_lock_marker(v).is_some(),
)];

/// The marker value for job `job_id` of this process.
pub fn run_lock_marker(job_id: &str) -> String {
    format!("{job_id}:{}", std::process::id())
}

/// `<job id>:<pid>` -> (job id, pid). The job id is 1 to 200 ASCII letters, digits, `-`, `_` or `.`; the pid is decimal digits
/// only (no sign, no space), not 0. Anything else is None (no marker).
pub fn parse_run_lock_marker(v: &str) -> Option<(&str, u32)> {
    let (id, pid) = v.rsplit_once(':')?;
    let id_ok = !id.is_empty()
        && id.len() <= 200
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_' || b == b'.');
    let pid_ok = !pid.is_empty() && pid.len() <= 10 && pid.bytes().all(|b| b.is_ascii_digit());
    if !id_ok || !pid_ok {
        return None;
    }
    let pid: u32 = pid.parse().ok()?;
    (pid != 0).then_some((id, pid))
}

/// Give `cmd` exactly the scrubbed environment: everything is cleared first, so nothing the parent holds leaks through.
pub fn apply(cmd: &mut Command, cfg: &Config) {
    cmd.env_clear().envs(child_env(cfg));
}

/// Absolute path string suitable for child environment variables (strips Windows `\\?\` verbatim prefix).
pub fn abs_env_path(p: &Path) -> String {
    let abs = std::path::absolute(p).unwrap_or_else(|_| p.to_path_buf());
    let clean = normalize(&abs);
    let s = clean.to_string_lossy();
    #[cfg(windows)]
    if let Some(stripped) = s.strip_prefix(r"\\?\") {
        return stripped.to_string();
    }
    s.into_owned()
}

/// Inject Forge transition env vars (`FORGE_NATIVE_ROOT`, `FORGE_ALLOW_HARNESS_CONFIG=1`)
/// for Forge builds, tests, and perf gate benchmarks.
pub fn apply_forge_env(cmd: &mut Command, cfg: &Config) {
    cmd.env("FORGE_NATIVE_ROOT", abs_env_path(&cfg.native_dir));
    cmd.env("FORGE_ALLOW_HARNESS_CONFIG", "1");
}

/// True when `project` or `project_dir` represents the Forge workspace (`forge.toml` present or project/dir == "forge").
pub fn is_forge_project(project: &str, project_dir: &Path) -> bool {
    project.eq_ignore_ascii_case("forge")
        || project_dir.join("forge.toml").is_file()
        || project_dir
            .file_name()
            .and_then(|n| n.to_str())
            .is_some_and(|n| n.eq_ignore_ascii_case("forge"))
}

/// THE spawn helper: `program`, with the scrubbed environment already in place. The caller adds its own variables after.
pub fn command(cfg: &Config, program: impl AsRef<OsStr>) -> Command {
    let mut c = Command::new(program);
    apply(&mut c, cfg);
    c
}

/// Memoised config discovery + load for callers that only hold a working directory `dir`.
pub fn resolve_config_in(dir: &Path) -> Result<Config> {
    let start = if dir.is_absolute() {
        dir.to_path_buf()
    } else {
        std::env::current_dir().map_err(Error::io_cwd)?.join(dir)
    };
    let found = find_config_dir(&start).ok_or_else(|| {
        Error::Refused(format!(
            "no {CONFIG_FILE} in {} or any parent, so the secrets to keep are unknown",
            start.display()
        ))
    })?;
    let main_root = main_checkout_root(&found);
    let canon_root = canon_key(&main_root);
    let toml_stamp = file_stamp(&main_root.join(CONFIG_FILE));
    {
        let cache = config_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some(hit) = cache
            .iter()
            .find(|e| e.root == canon_root && e.stamp == toml_stamp)
        {
            return Ok(hit.cfg.clone());
        }
    }
    let cfg = Config::load_from(&main_root)?;
    let mut cache = config_cache().lock().unwrap_or_else(|e| e.into_inner());
    if cache.len() >= MAX_CACHE_ENTRIES {
        cache.pop_front();
    }
    cache.push_back(CachedConfig {
        root: canon_root,
        stamp: toml_stamp,
        cfg: cfg.clone(),
    });
    Ok(cfg)
}

/// `command` for a caller that has only the folder the child runs in (git in `git.rs` and `wtgit.rs`): the root, and so its
/// `.env` and `redact_min_chars`, are found from `dir` exactly as `config::load` finds them from the current folder. Fails closed:
/// with no `broadsword.toml` above `dir`, one that does not load, or an unreadable/malformed `.env`, no child is started.
pub fn command_in(dir: &Path, program: impl AsRef<OsStr>) -> Result<Command> {
    let prog = program.as_ref().to_string_lossy().into_owned();
    let cfg = resolve_config_in(dir).map_err(|e| {
        Error::Refused(format!(
            "refusing to start `{prog}`: the settings that say which secrets to keep from it do not load: {e}"
        ))
    })?;
    let env = child_env_checked(&cfg)
        .map_err(|e| Error::Refused(format!("refusing to start `{prog}`: {e}")))?;
    let mut c = Command::new(program);
    c.env_clear().envs(env);
    Ok(c)
}

#[cfg(test)]
pub mod planted {
    //! A throwaway Broadsword root with a planted secret, for the spawn tests of every module that starts a child.
    use std::path::{Path, PathBuf};

    /// A secret-named variable planted in this test process's environment.
    pub const API_NAME: &str = "PLANTED_API_KEY";
    pub const API_VALUE: &str = "planted-api-key-7f3a91c2";
    /// A `.env` value of the planted root, also held by this process under a harmless name.
    pub const DOTENV_VALUE: &str = "planted-dotenv-value-5be84d";
    pub const COPY_NAME: &str = "BS_PLANTED_DOTENV_COPY";

    /// `<repo>/scratch/<tag>-<pid>`, emptied, holding this build's own shipped `broadsword.toml` and nothing else: the root
    /// for a unit test that starts a child (git, python) through `command_in`. Why: a test folder with no `broadsword.toml`
    /// of its own would find the checkout's, and in a linked worktree `command_in` then loads the MAIN checkout's file,
    /// which lacks any required key this branch adds, so every git call in the test would be refused. No `.env`, and no
    /// variable is set.
    pub fn config_root(tag: &str) -> PathBuf {
        let d = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../scratch")
            .join(format!("{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(
            d.join("broadsword.toml"),
            include_str!("../../../broadsword.toml"),
        )
        .unwrap();
        d
    }

    /// `config_root("scrub-<tag>")` plus a `.env` holding `DOTENV_VALUE`; the two
    /// planted variables are set in this process.
    pub fn root(tag: &str) -> PathBuf {
        let d = config_root(&format!("scrub-{tag}"));
        std::fs::write(d.join(".env"), format!("SOME_SETTING={DOTENV_VALUE}\n")).unwrap();
        std::env::set_var(API_NAME, API_VALUE);
        std::env::set_var(COPY_NAME, DOTENV_VALUE);
        d
    }

    /// `out` is a child's environment dump: it must list PATH (so the dump is real) and nothing planted. A failure names only
    /// variables, never the dump's values, so a broken scrub cannot write this machine's real secrets into a test log.
    pub fn assert_clean(what: &str, out: &str) {
        let names: Vec<&str> = out
            .lines()
            .filter_map(|l| l.split_once('=').map(|(k, _)| k.trim()))
            .collect();
        assert!(
            names.iter().any(|k| k.eq_ignore_ascii_case("PATH")),
            "{what}: the child's environment dump lists no PATH, so it proves nothing ({} lines)",
            out.lines().count()
        );
        for bad in [API_NAME, API_VALUE, COPY_NAME, DOTENV_VALUE] {
            let holders: Vec<&str> = out
                .lines()
                .filter(|l| l.contains(bad))
                .filter_map(|l| l.split_once('=').map(|(k, _)| k.trim()))
                .collect();
            assert!(!out.contains(bad), "{what}: the child saw `{bad}` (in the variable(s) {holders:?}); its variables: {names:?}");
        }
    }

    /// The program and arguments that print the environment.
    pub fn env_dump() -> (&'static str, &'static [&'static str]) {
        if cfg!(windows) {
            ("cmd", &["/C", "set"])
        } else {
            ("env", &[])
        }
    }
}

/// Streaming redactor maintaining at least `max_secret_len - 1` non-newline bytes across chunk/line boundaries.
pub struct RollingRedactor<'a> {
    secrets: &'a Secrets,
    buf: String,
    tail_bytes: usize,
}

fn rolling_cut_index(buf: &str, tail_non_nl: usize) -> usize {
    let bytes = buf.as_bytes();
    let mut cut = if tail_non_nl == 0 {
        bytes.len()
    } else {
        let mut non_nl = 0usize;
        let mut found = None;
        for (i, &b) in bytes.iter().enumerate().rev() {
            if b != b'\r' && b != b'\n' {
                non_nl += 1;
                if non_nl == tail_non_nl {
                    found = Some(i);
                    break;
                }
            }
        }
        match found {
            Some(i) => i,
            None => return 0,
        }
    };
    // Also protect any incomplete URL credential or token pattern at the trailing boundary (bounded <= 256 bytes).
    let mut scan_from = bytes.len().saturating_sub(256);
    while !buf.is_char_boundary(scan_from) {
        scan_from += 1;
    }
    let mut token_start = bytes.len();
    for (i, &b) in bytes[scan_from..].iter().enumerate().rev() {
        if b.is_ascii_whitespace() || matches!(b, b'"' | b'\'' | b'<' | b'>' | b'=') {
            token_start = scan_from + i + 1;
            break;
        }
        if scan_from + i == scan_from {
            token_start = scan_from;
        }
    }
    if token_start < bytes.len() {
        let tail_tok = buf[token_start..].to_ascii_lowercase();
        let looks_pattern = DB_SCHEMES
            .iter()
            .any(|s| tail_tok.starts_with(s) || s.starts_with(tail_tok.as_str()))
            || tail_tok.starts_with("sk-")
            || tail_tok.starts_with("ghp_")
            || tail_tok.starts_with("gho_")
            || tail_tok.starts_with("ghu_")
            || tail_tok.starts_with("ghs_")
            || tail_tok.starts_with("ghr_")
            || tail_tok.starts_with("github_pat_")
            || tail_tok.starts_with("akia")
            || tail_tok.starts_with("aiza")
            || tail_tok.starts_with("xox");
        if looks_pattern {
            cut = cut.min(token_start);
        }
    }
    while cut > 0 && !buf.is_char_boundary(cut) {
        cut -= 1;
    }
    cut
}

impl<'a> RollingRedactor<'a> {
    /// A long run of line breaks can keep the cross-line matching window open.
    pub(crate) fn pending_bytes(&self) -> usize {
        self.buf.len()
    }

    pub fn push(&mut self, chunk: &str) -> String {
        self.buf.push_str(chunk);
        self.buf = self.secrets.redact(&self.buf);
        let cut = rolling_cut_index(&self.buf, self.tail_bytes);
        if cut == 0 {
            return String::new();
        }
        let emit = self.buf[..cut].to_string();
        self.buf.drain(..cut);
        emit
    }

    pub fn finish(self) -> String {
        self.secrets.redact(&self.buf)
    }
}

fn redact_split_across_newlines(text: &str, secret: &str) -> String {
    let tb = text.as_bytes();
    let sb = secret.as_bytes();
    if sb.is_empty() || tb.len() <= sb.len() {
        return text.to_string();
    }
    let mut out = String::with_capacity(text.len());
    let mut i = 0usize;
    let mut last_copied = 0usize;
    while i < tb.len() {
        if tb[i] == sb[0] && text.is_char_boundary(i) {
            let mut ti = i;
            let mut si = 0usize;
            let mut saw_newline = false;
            let mut matched = true;
            while si < sb.len() {
                while ti < tb.len() && (tb[ti] == b'\n' || tb[ti] == b'\r') {
                    if tb[ti] == b'\n' {
                        saw_newline = true;
                    }
                    ti += 1;
                }
                if ti >= tb.len() || tb[ti] != sb[si] {
                    matched = false;
                    break;
                }
                ti += 1;
                si += 1;
            }
            if matched && saw_newline && text.is_char_boundary(ti) {
                out.push_str(&text[last_copied..i]);
                out.push_str("[REDACTED]\n");
                last_copied = ti;
                i = ti;
                continue;
            }
        }
        i += 1;
    }
    if last_copied == 0 {
        return text.to_string();
    }
    out.push_str(&text[last_copied..]);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn os(k: &str, v: &str) -> (OsString, OsString) {
        (k.into(), v.into())
    }

    fn one(secret: &str) -> Secrets {
        Secrets::collect(
            Path::new("no-such-root-for-scrub-test"),
            &[("CUT_TEST_TOKEN".into(), secret.into())],
            6,
        )
    }

    #[test]
    fn redact_cut_masks_a_secret_whose_first_half_ends_the_kept_text() {
        let secret = "QZXJVKWBGHMF";
        let s = one(secret);
        assert_eq!(
            s.redact_cut(&format!("log: value {}", &secret[..6])),
            "log: value [REDACTED]"
        );
        assert_eq!(
            s.redact_cut(&format!("log: value {}", &secret[..1])),
            "log: value [REDACTED]",
            "even one byte"
        );
        assert_eq!(
            s.redact_cut(&format!("{} and more", &secret[6..])),
            "[REDACTED] and more",
            "a cut at the start too"
        );
    }

    #[test]
    fn redact_cut_redacts_a_short_secret_fully_inside_as_before() {
        let secret = "QZXJVKWBGHMF";
        let s = one(secret);
        let text = format!("a {secret} b {secret} c");
        assert_eq!(s.redact_cut(&text), "a [REDACTED] b [REDACTED] c");
        assert_eq!(
            s.redact_cut(&text),
            s.redact(&text),
            "the same as redact when no end looks like part of a secret"
        );
        assert_eq!(s.redact_cut("nothing secret here"), "nothing secret here");
    }

    #[test]
    fn redact_cut_masks_everything_when_a_secret_is_longer_and_merges_overlaps() {
        let secret = "QZXJVKWBGHMF";
        let s = one(secret);
        assert_eq!(
            s.redact_cut(&secret[3..9]),
            "[REDACTED]",
            "it could lie inside the secret"
        );
        assert_eq!(s.redact_cut(""), "");
        // a whole secret overlapping a masked end, and both ends masked at once: one marker per merged run, no byte of it left
        let text = format!("{}{secret}xy{}", &secret[4..], &secret[..3]);
        let out = s.redact_cut(&text);
        assert_eq!(out, "[REDACTED]xy[REDACTED]", "{out}");
        // multi-byte characters around the cut stay whole
        let u = one("éQZXJVKWBé");
        assert_eq!(u.redact_cut("ü-ü-ü-ü éQZ"), "ü-ü-ü-ü [REDACTED]");
    }

    #[test]
    fn drops_secret_names_and_values_containing_a_dotenv_value_and_keeps_the_rest() {
        let s = Secrets::collect(
            Path::new("no-such-root-for-scrub-test"),
            &[("MY_API_KEY".into(), "longsecretvalue".into())],
            6,
        );
        let kept = filter_env(
            &s,
            vec![
                os("PATH", "/bin"),
                os("my_api_key", "x"),
                os("OTHER", "prefix-longsecretvalue-suffix"),
                os("HARMLESS", "ok"),
            ],
        );
        let names: Vec<String> = kept
            .iter()
            .map(|(k, _)| k.to_string_lossy().into_owned())
            .collect();
        assert_eq!(names, ["PATH", "HARMLESS"]);
    }

    #[test]
    fn the_run_lock_marker_passes_only_in_its_shape_and_never_with_a_secret() {
        assert_eq!(
            parse_run_lock_marker("20261121-211202-broadsword-run:4242"),
            Some(("20261121-211202-broadsword-run", 4242))
        );
        for bad in [
            "",
            ":1",
            "job:",
            "job:0",
            "job:-1",
            "job:+1",
            "job: 1",
            "job:1 ",
            "a b:1",
            "job:99999999999",
            "j\\x:1",
            "j:1\n",
        ] {
            assert_eq!(parse_run_lock_marker(bad), None, "{bad:?}");
        }
        let s = Secrets::collect(
            Path::new("no-such-root-for-scrub-test"),
            &[("X_TOKEN".into(), "markersecret77".into())],
            6,
        );
        let names = |kept: Vec<(OsString, OsString)>| {
            kept.iter()
                .map(|(k, _)| k.to_string_lossy().into_owned())
                .collect::<Vec<_>>()
        };
        assert_eq!(
            names(filter_env(
                &s,
                vec![os("PATH", "/bin"), os(RUN_LOCK_MARKER, "job-1:77")]
            )),
            ["PATH", RUN_LOCK_MARKER]
        );
        assert_eq!(
            names(filter_env(
                &s,
                vec![
                    os("PATH", "/bin"),
                    os("broadsword_run_holds_build_lock", "not a marker")
                ]
            )),
            ["PATH"],
            "malformed: dropped, any case"
        );
        assert_eq!(
            names(filter_env(
                &s,
                vec![os("PATH", "/bin"), os(RUN_LOCK_MARKER, "markersecret77:77")]
            )),
            ["PATH"],
            "a secret value is dropped even in the marker's shape"
        );
    }

    fn dump(mut c: Command) -> String {
        let (_, args) = planted::env_dump();
        let o = c.args(args).output().unwrap();
        assert!(
            o.status.success(),
            "env dump failed: {}",
            String::from_utf8_lossy(&o.stderr)
        );
        String::from_utf8_lossy(&o.stdout).into_owned()
    }

    #[test]
    fn command_child_sees_no_planted_secret() {
        let root = planted::root("command");
        let cfg = Config::load_from(&root).unwrap();
        let out = dump(command(&cfg, planted::env_dump().0));
        planted::assert_clean("scrub::command", &out);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn command_in_child_sees_no_planted_secret() {
        let root = planted::root("command-in");
        let sub = root.join("deeper").join("dir");
        std::fs::create_dir_all(&sub).unwrap();
        let out = dump(command_in(&sub, planted::env_dump().0).unwrap());
        planted::assert_clean("scrub::command_in", &out);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn command_in_fails_closed_without_a_config() {
        let nowhere = std::env::temp_dir()
            .join(format!("bs-scrub-no-config-{}", std::process::id()))
            .join("x");
        assert!(
            find_config_dir(&nowhere).is_none(),
            "test premise: no {CONFIG_FILE} above {}",
            nowhere.display()
        );
        let e = command_in(&nowhere, "git")
            .expect_err("must refuse")
            .to_string();
        assert!(
            e.contains("refusing to start `git`") && e.contains(CONFIG_FILE),
            "{e}"
        );
    }

    #[test]
    fn command_in_fails_closed_on_a_config_that_does_not_load() {
        let d = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../scratch")
            .join(format!("scrub-badcfg-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join(CONFIG_FILE), "root = \".\"\n").unwrap();
        let e = command_in(&d, "git").expect_err("must refuse").to_string();
        assert!(e.contains("refusing to start `git`"), "{e}");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn redacts_db_urls_bearer_and_vendor_tokens_and_cli_args() {
        let s = Secrets::collect(Path::new("no-such-root-for-scrub-test"), &[], 6);
        let msg = "db=postgres://alice:s3cr3tPass@db.internal:5432/app auth=Bearer tok_abc123456 key=sk-live012345678901 gh=ghp_AbCdEf0123456789 aws=AKIAIOSFODNN7EXAMPLE gcp=AIzaSyA1234567890abcdefghij";
        let red = s.redact(msg);
        assert!(
            !red.contains("s3cr3tPass")
                && red.contains("postgres://[REDACTED]@db.internal:5432/app"),
            "{red}"
        );
        assert!(
            !red.contains("tok_abc123456") && red.contains("Bearer [REDACTED]"),
            "{red}"
        );
        assert!(!red.contains("sk-live012345678901"), "{red}");
        assert!(!red.contains("ghp_AbCdEf0123456789"), "{red}");
        assert!(!red.contains("AKIAIOSFODNN7EXAMPLE"), "{red}");
        assert!(!red.contains("AIzaSyA1234567890abcdefghij"), "{red}");

        let scrubbed_env = s.scrub_names(&[
            ("DATABASE_URL".into(), "postgres://u:p@h/db".into()),
            ("MY_CUSTOM_DSN".into(), "mysql://admin:pw99@host/app".into()),
            ("SAFE_URL".into(), "https://example.com/api".into()),
        ]);
        assert_eq!(scrubbed_env, ["DATABASE_URL", "MY_CUSTOM_DSN"]);

        let args: Vec<String> = vec![
            "--api-key=secret-value-123".into(),
            "--token".into(),
            "my-secret-tok".into(),
            "postgres://u:pw@db/prod".into(),
            "normal-arg".into(),
        ];
        assert_eq!(
            s.redact_args(&args),
            vec![
                "--api-key=[REDACTED]",
                "--token",
                "[REDACTED]",
                "postgres://[REDACTED]@db/prod",
                "normal-arg"
            ]
        );
    }

    // The entire process environment is part of the memo key. Give each test its own
    // process so its probes cannot change another test's input between two reads.
    fn with_isolated_env(probes: &[(&str, &str)], check: fn()) {
        const CHILD: &str = "BS_SCRUB_TEST_CHILD";
        let thread = std::thread::current();
        let name = thread.name().unwrap();
        if std::env::var(CHILD).as_deref() == Ok(name) {
            for &(key, value) in probes {
                assert_eq!(std::env::var(key).as_deref(), Ok(value));
            }
            check();
            println!("scrub checks completed");
            return;
        }

        let cfg = Config::from_text(&Config::default_test_toml(), Path::new("p")).unwrap();
        let out = command(&cfg, std::env::current_exe().unwrap())
            .args(["--exact", name, "--nocapture"])
            .env(CHILD, name)
            .envs(probes.iter().copied())
            .output()
            .unwrap();
        // A filter matching zero tests also exits successfully.
        assert!(
            out.status.success()
                && String::from_utf8_lossy(&out.stdout).contains("scrub checks completed"),
            "{name} did not complete: {}\n{}",
            out.status,
            String::from_utf8_lossy(&out.stderr)
        );
    }

    #[test]
    fn malformed_or_json_dotenv_fails_closed() {
        with_isolated_env(
            &[("BS_CUSTOM_LEAK_PROBE", "plain-custom-value")],
            check_bad_dotenv,
        );
    }

    fn check_bad_dotenv() {
        for (tag, bad_content) in [
            ("json", "{\"API_KEY\": \"abc\"}\n"),
            ("yaml", "api_key: secret_value\n"),
            ("quote", "API_KEY=\"unterminated\n"),
        ] {
            let d = planted::config_root(&format!("scrub-badenv-{tag}"));
            let sub = d.join("sub");
            std::fs::create_dir_all(&sub).unwrap();
            std::fs::write(d.join(".env"), bad_content).unwrap();
            let s = Secrets::collect(&d, &[], 6);
            assert!(s.env_error().is_some(), "{tag} must flag env_error");
            let err = command_in(&sub, "git")
                .expect_err("command_in must fail closed on unparseable .env")
                .to_string();
            assert!(err.contains("refusing to start `git`"), "{tag}: {err}");
            let cfg = Config::load_from(&d).unwrap();
            let env = child_env(&cfg);
            assert!(
                !env.iter().any(|(k, _)| k == "BS_CUSTOM_LEAK_PROBE"),
                "{tag}: fail-closed env must drop non-OS vars"
            );
            let _ = std::fs::remove_dir_all(&d);
        }
    }

    #[test]
    fn allowlists_ssh_auth_sock_and_git_author_committer_while_dropping_other_auth() {
        for ok in [
            "SSH_AUTH_SOCK",
            "ssh_auth_sock",
            "GIT_AUTHOR_NAME",
            "GIT_AUTHOR_EMAIL",
            "GIT_AUTHOR_DATE",
            "GIT_COMMITTER_NAME",
            "GIT_COMMITTER_EMAIL",
            "GIT_COMMITTER_DATE",
        ] {
            assert!(
                !secret_name(ok),
                "{ok} must be allow-listed against _AUTH over-matching"
            );
        }
        for drop in [
            "GITHUB_AUTH_TOKEN",
            "MY_AUTH",
            "NPM_AUTH_HEADER",
            "BASIC_AUTH",
        ] {
            assert!(secret_name(drop), "{drop} must still be scrubbed");
        }
    }

    #[test]
    fn rolling_tail_and_multiline_redaction_catch_split_secrets() {
        let d = planted::config_root("scrub-rolling");
        std::fs::write(d.join(".env"), "API_KEY=sk-split-secret-9876543210\n").unwrap();
        let s = Secrets::collect(&d, &[], 6);
        assert_eq!(s.max_secret_len(), "sk-split-secret-9876543210".len());

        // Split across a line break (\n and \r\n)
        assert_eq!(
            s.redact("before sk-split-\nsecret-9876543210 after"),
            "before [REDACTED]\n after"
        );
        assert_eq!(
            s.redact("before sk-split\r\n-secret-\r\n9876543210 after"),
            "before [REDACTED]\n after"
        );

        // Split across arbitrary chunk boundaries with rolling tail (max_secret_len - 1)
        let mut r = s.rolling_redactor();
        let prefix = "a".repeat(64);
        let chunk1 = format!("{prefix}sk-split-sec");
        let first = r.push(&chunk1);
        let expected_first_len = chunk1.len() - (s.max_secret_len() - 1);
        assert_eq!(first, prefix[..expected_first_len]);
        assert!(!first.contains("sk-split"));
        let second = r.push("ret-9876543210");
        assert!(!second.contains("sk-split") && !second.contains("9876543210"));
        let tail = r.finish();
        let combined = format!("{first}{second}{tail}");
        assert_eq!(combined, format!("{prefix}[REDACTED]"));

        // Across both chunk and newline boundary
        let chunked = s.redact_chunks(["x sk-split-", "\nsecret-9876543210 y"]);
        assert_eq!(chunked, "x [REDACTED]\n y");

        // Regression: exact length-L secret split across `\r\n` at chunk boundary (`"ABCDEFG\r\n"` + `"H"` for 8-byte `"ABCDEFGH"`)
        let s8 = one("ABCDEFGH");
        assert_eq!(s8.max_secret_len(), 8);
        assert_eq!(s8.redact_chunks(["ABCDEFG\r\n", "H"]), "[REDACTED]\n");
        assert_eq!(
            s8.redact_chunks(["pre-ABCDEFG\r\n", "H-post"]),
            "pre-[REDACTED]\n-post"
        );

        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn redacts_http_https_ftp_socks5_credentials_and_preserves_clean_urls() {
        let s = Secrets::default();
        let msg = concat!(
            "HTTP_PROXY=http://alice:s3cr3t@proxy.local:8080 ",
            "HTTPS_PROXY=https://bob:pw99@secure-proxy.local:8443/v1 ",
            "FTP=ftp://user:ftppass@files.example.com:21/dir ",
            "SOCKS=socks5://u:p@127.0.0.1:1080 ",
            "CLEAN=https://example.com/path?x=1&y=2 ",
            "CLEAN_AT=https://example.com/@handle"
        );
        let red = s.redact(msg);
        assert!(!red.contains("alice") && !red.contains("s3cr3t"), "{red}");
        assert!(red.contains("http://[REDACTED]@proxy.local:8080"), "{red}");
        assert!(!red.contains("bob") && !red.contains("pw99"), "{red}");
        assert!(
            red.contains("https://[REDACTED]@secure-proxy.local:8443/v1"),
            "{red}"
        );
        assert!(
            !red.contains("ftppass") && red.contains("ftp://[REDACTED]@files.example.com:21/dir"),
            "{red}"
        );
        assert!(
            !red.contains("u:p") && red.contains("socks5://[REDACTED]@127.0.0.1:1080"),
            "{red}"
        );
        assert!(
            red.contains("CLEAN=https://example.com/path?x=1&y=2"),
            "{red}"
        );
        assert!(
            red.contains("CLEAN_AT=https://example.com/@handle"),
            "{red}"
        );

        // Also across chunk boundary
        let chunked = s.redact_chunks(["HTTPS_PROXY=https://user:pass", "@proxy.local:8080/ok"]);
        assert_eq!(
            chunked,
            "HTTPS_PROXY=https://[REDACTED]@proxy.local:8080/ok"
        );
    }

    #[test]
    fn child_env_memoises_and_invalidates_on_dotenv_change() {
        with_isolated_env(
            &[
                ("BS_MEMO_PROBE_A", "alpha-memo-secret-111111"),
                ("BS_MEMO_PROBE_B", "beta-memo-secret-222222"),
            ],
            check_memo,
        );
    }

    fn check_memo() {
        let root = planted::config_root("scrub-memo");
        std::fs::write(
            root.join(".env"),
            "FIRST_MEMO_TOKEN=alpha-memo-secret-111111\n",
        )
        .unwrap();
        let cfg = Config::load_from(&root).unwrap();
        let e1 = child_env(&cfg);
        assert!(!e1.iter().any(|(k, _)| k == "BS_MEMO_PROBE_A"));
        assert!(e1.iter().any(|(k, _)| k == "BS_MEMO_PROBE_B"));
        let e2 = child_env(&cfg);
        assert_eq!(e1, e2);
        assert_eq!(env_cache().lock().unwrap().len(), 1);

        // Changing .env (different len/mtime) invalidates the cache immediately.
        std::fs::write(
            root.join(".env"),
            "SECOND_MEMO_TOKEN=beta-memo-secret-222222-extra\n",
        )
        .unwrap();
        let e3 = child_env(&cfg);
        assert!(e3.iter().any(|(k, _)| k == "BS_MEMO_PROBE_A"));
        // Note: beta-memo-secret-222222 is shorter than beta-memo-secret-222222-extra; update probe to match new .env secret.
        std::fs::write(
            root.join(".env"),
            "SECOND_MEMO_TOKEN_V2=beta-memo-secret-222222\n",
        )
        .unwrap();
        let e4 = child_env(&cfg);
        assert!(!e4.iter().any(|(k, _)| k == "BS_MEMO_PROBE_B"));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn apply_forge_env_injects_absolute_native_root_and_flag() {
        let root = planted::config_root("scrub-forge-env");
        let cfg = Config::load_from(&root).unwrap();
        let mut cmd = command(&cfg, planted::env_dump().0);
        apply_forge_env(&mut cmd, &cfg);
        let out = dump(cmd);
        let native_line = out
            .lines()
            .find_map(|l| {
                let (k, v) = l.split_once('=')?;
                k.eq_ignore_ascii_case("FORGE_NATIVE_ROOT")
                    .then_some(v.trim().to_string())
            })
            .expect("FORGE_NATIVE_ROOT missing from env");
        assert!(Path::new(&native_line).is_absolute(), "{native_line}");
        assert!(!native_line.starts_with(r"\\?\"), "{native_line}");
        assert!(native_line.ends_with("native"), "{native_line}");
        let flag = out
            .lines()
            .find_map(|l| {
                let (k, v) = l.split_once('=')?;
                k.eq_ignore_ascii_case("FORGE_ALLOW_HARNESS_CONFIG")
                    .then_some(v.trim().to_string())
            })
            .expect("FORGE_ALLOW_HARNESS_CONFIG missing from env");
        assert_eq!(flag, "1");
        let _ = std::fs::remove_dir_all(&root);
    }
}
