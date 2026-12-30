use super::*;
use broadsword::json::parse;
use std::collections::HashMap;
use std::fs;
use std::sync::OnceLock;

pub fn entries(dir: &Path) -> Vec<PathBuf> {
    let mut entries: Vec<_> = fs::read_dir(dir)
        .into_iter()
        .flatten()
        .flatten()
        .filter(|e| e.file_type().is_ok_and(|t| !t.is_symlink()))
        .map(|e| e.path())
        .collect();
    entries.sort();
    entries
}
pub fn relative(root: &Path, path: &Path) -> String {
    path.strip_prefix(root)
        .unwrap_or(path)
        .to_string_lossy()
        .replace('\\', "/")
}
type SourceCache = Mutex<HashMap<(PathBuf, &'static str), (FileStamp, J)>>;
type RawSourceCache = Mutex<HashMap<(PathBuf, &'static str), (FileStamp, Arc<str>)>>;

fn source_cache() -> &'static SourceCache {
    static CACHE: OnceLock<SourceCache> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

fn raw_source_cache() -> &'static RawSourceCache {
    static CACHE: OnceLock<RawSourceCache> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

/// Cache parsed-and-serialised compact JSON text for sources whose `"value"` is only emitted
/// in `/api/snapshot` (e.g. `usage-log.jsonl`). Keeps cache RSS ~20x smaller than a `J` AST
/// and makes warm hits an O(1) `Arc::clone` with zero re-serialisation.
fn source_cached_raw(
    root: &Path,
    path: &Path,
    kind: &'static str,
    read: impl FnOnce(&str) -> J,
) -> J {
    let key = (path.to_path_buf(), kind);
    let Some(stamp) = file_stamp(path) else {
        raw_source_cache()
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .remove(&key);
        return object! {"source":s(relative(root,path)), "time":J::Null,"value":J::Null};
    };
    let time_val = stamp.modified_secs.map(n).unwrap_or(J::Null);
    if stamp.is_settled() {
        let cache = raw_source_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some((cached_stamp, cached_json)) = cache.get(&key) {
            if *cached_stamp == stamp {
                return object! {"source":s(relative(root,path)), "time":time_val,"value":J::Raw(Arc::clone(cached_json))};
            }
        }
    }
    let value = fs::read_to_string(path)
        .map(|v| read(&v))
        .unwrap_or(J::Null);
    let raw: Arc<str> = Arc::from(value.to_json());
    if stamp.is_settled() {
        let mut cache = raw_source_cache().lock().unwrap_or_else(|e| e.into_inner());
        if cache.len() >= 1024 {
            cache.clear();
        }
        cache.insert(key, (stamp, Arc::clone(&raw)));
    }
    object! {"source":s(relative(root,path)), "time":time_val,"value":J::Raw(raw)}
}

fn source_cached(root: &Path, path: &Path, kind: &'static str, read: impl FnOnce(&str) -> J) -> J {
    let key = (path.to_path_buf(), kind);
    let Some(stamp) = file_stamp(path) else {
        source_cache()
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .remove(&key);
        return object! {"source":s(relative(root,path)), "time":J::Null,"value":J::Null};
    };
    let time_val = stamp.modified_secs.map(n).unwrap_or(J::Null);
    if stamp.is_settled() {
        let cache = source_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some((cached_stamp, cached_val)) = cache.get(&key) {
            if *cached_stamp == stamp {
                return object! {"source":s(relative(root,path)), "time":time_val,"value":cached_val.clone()};
            }
        }
    }
    let value = fs::read_to_string(path)
        .map(|v| read(&v))
        .unwrap_or(J::Null);
    if stamp.is_settled() {
        let mut cache = source_cache().lock().unwrap_or_else(|e| e.into_inner());
        if cache.len() >= 1024 {
            cache.clear();
        }
        cache.insert(key, (stamp, value.clone()));
    }
    object! {"source":s(relative(root,path)), "time":time_val,"value":value}
}

fn usage(raw: &str) -> J {
    let mut invalid = 0;
    let mut rows = Vec::new();
    for line in raw.lines().filter(|l| !l.trim().is_empty()) {
        match parse(line) {
            Ok(v)
                if ["ts", "job_id", "model", "result"]
                    .iter()
                    .all(|k| !field(&v, k).is_empty()) =>
            {
                rows.push(pick(
                    &v,
                    &[
                        "ts",
                        "job_id",
                        "model",
                        "agent",
                        "result",
                        "tokens",
                        "wall_s",
                        "chore_type",
                        "exit_code",
                        "git_sha",
                    ],
                ));
            }
            _ => invalid += 1,
        }
    }
    object! {"rows":J::Arr(rows),"invalid":n(invalid)}
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct WaveDate {
    year: Option<u32>,
    month: u8,
    day: u8,
    tz: Option<String>,
}

const MONTHS: [&str; 12] = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];
const FULL_MONTHS: [&str; 12] = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
];
const TIMEZONES: [&str; 14] = [
    "UTC", "GMT", "PST", "PDT", "MST", "MDT", "CST", "CDT", "EST", "EDT", "PT", "MT", "CT", "ET",
];
// Heuristic limit for HH:MM-only STATE.md entries: backward clock steps smaller than 6 hours
// are treated as out-of-order entries on the same day rather than midnight rollovers. Because
// bare HH:MM timestamps carry no calendar date, this cannot distinguish a same-day late entry
// from a >18-hour gap crossing midnight (e.g. 23:00 followed by 18:00 the next day); such gaps
// stay on the previous day unless a `# ... started <date>` header or an inline ISO date
// (`YYYY-MM-DD`) on the survey line supplies the calendar date. All header/clock-derived dates
// are emitted with `date_inferred: true` so the UI marks them as inferred.
const MIDNIGHT_ROLLOVER_MIN_BACKWARD_MINS: u32 = 6 * 60;

fn parse_month(token: &str) -> Option<u8> {
    let clean = token.trim_end_matches([',', '.']);
    MONTHS
        .iter()
        .position(|&m| m == clean)
        .or_else(|| FULL_MONTHS.iter().position(|&m| m == clean))
        .map(|i| (i + 1) as u8)
}

fn parse_tz(token: &str) -> Option<&'static str> {
    let clean = token.trim_matches([',', ')', ':', ';']);
    TIMEZONES.iter().copied().find(|&tz| tz == clean)
}

fn days_in_month(year: Option<u32>, month: u8) -> u8 {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            let leap = year.is_some_and(|y| (y % 4 == 0 && y % 100 != 0) || y % 400 == 0);
            if leap {
                29
            } else {
                28
            }
        }
        _ => 30,
    }
}

impl WaveDate {
    fn advance_days(&mut self, days: u32) {
        for _ in 0..days {
            self.day += 1;
            if self.day > days_in_month(self.year, self.month) {
                self.day = 1;
                self.month += 1;
                if self.month > 12 {
                    self.month = 1;
                    if let Some(y) = &mut self.year {
                        *y += 1;
                    }
                }
            }
        }
    }

    fn format(&self, hhmm: Option<&str>) -> String {
        let mon = MONTHS[(self.month.saturating_sub(1) as usize).min(11)];
        let day = match self.year {
            Some(y) => format!("{mon} {}, {y}", self.day),
            None => format!("{mon} {}", self.day),
        };
        match (hhmm, self.tz.as_deref()) {
            (Some(t), Some(tz)) => format!("{day}, {t} {tz}"),
            (Some(t), None) => format!("{day}, {t}"),
            (None, _) => day,
        }
    }
}

fn parse_hhmm(token: &str) -> Option<(u32, String)> {
    let clean = token.trim_end_matches([',', ';', ')', ':']);
    let (h, m) = clean.split_once(':')?;
    if h.len() != 2 || m.len() != 2 {
        return None;
    }
    let h = h.parse::<u32>().ok()?;
    let m = m.parse::<u32>().ok()?;
    if h >= 24 || m >= 60 {
        return None;
    }
    Some((h * 60 + m, format!("{h:02}:{m:02}")))
}

fn parse_iso_date(token: &str) -> Option<(WaveDate, Option<u32>)> {
    let bytes = token.as_bytes();
    if bytes.len() < 10 || bytes[4] != b'-' || bytes[7] != b'-' {
        return None;
    }
    let year = token[0..4].parse::<u32>().ok()?;
    let month = token[5..7].parse::<u8>().ok()?;
    let day = token[8..10].parse::<u8>().ok()?;
    if !(1..=12).contains(&month) || day == 0 || day > days_in_month(Some(year), month) {
        return None;
    }
    let (mins, tz) = if bytes.len() >= 16 && bytes[10] == b'T' {
        let m = parse_hhmm(&token[11..16]).map(|(mins, _)| mins);
        let tz = token
            .trim_end_matches([')', ';', ','])
            .ends_with('Z')
            .then(|| "UTC".to_owned());
        (m, tz)
    } else {
        (None, None)
    };
    Some((
        WaveDate {
            year: Some(year),
            month,
            day,
            tz,
        },
        mins,
    ))
}

fn parse_started_header(line: &str) -> Option<(WaveDate, Option<u32>)> {
    let rest = line.split_once("started ")?.1;
    let clause = rest.split([';', ')']).next().unwrap_or(rest).trim();
    let tokens: Vec<&str> = clause.split_whitespace().collect();
    for &tok in &tokens {
        if let Some(parsed) = parse_iso_date(tok) {
            return Some(parsed);
        }
    }
    let mut start_mins = None;
    let mut tz = None;
    for (idx, &tok) in tokens.iter().enumerate() {
        if let Some((mins, _)) = parse_hhmm(tok) {
            start_mins = Some(mins);
            if let Some(next_tz) = tokens.get(idx + 1).and_then(|&next| parse_tz(next)) {
                tz = Some(next_tz.to_owned());
            }
            break;
        }
    }
    for (idx, &tok) in tokens.iter().enumerate() {
        let Some(month) = parse_month(tok) else {
            continue;
        };
        let Some(day_tok) = tokens.get(idx + 1).map(|t| t.trim_end_matches([',', ')'])) else {
            continue;
        };
        if day_tok.is_empty() || !day_tok.bytes().all(|b| b.is_ascii_digit()) {
            continue;
        }
        let Ok(day) = day_tok.parse::<u8>() else {
            continue;
        };
        let year = tokens
            .get(idx + 2)
            .and_then(|y| y.trim_end_matches([',', ')']).parse::<u32>().ok())
            .filter(|&y| (2000..=2100).contains(&y));
        if day == 0 || day > days_in_month(year, month) {
            continue;
        }
        return Some((
            WaveDate {
                year,
                month,
                day,
                tz,
            },
            start_mins,
        ));
    }
    None
}

fn line_clock(line: &str) -> Option<(u32, String, Option<&'static str>)> {
    let trimmed = line
        .trim_start()
        .trim_start_matches(['-', '*'])
        .trim_start();
    let mut words = trimmed.split_whitespace();
    let first = words.next()?;
    let (mins, hhmm) = parse_hhmm(first)?;
    let tz = words.next().and_then(parse_tz);
    Some((mins, hhmm, tz))
}

fn inline_survey_date(line: &str) -> Option<String> {
    let clock = line_clock(line).map(|(_, s, _)| s);
    for tok in line.split_whitespace() {
        let clean = tok.trim_matches(|c: char| !c.is_ascii_alphanumeric() && c != '-' && c != ':');
        if let Some((date, _)) = parse_iso_date(clean) {
            return Some(date.format(clock.as_deref()));
        }
    }
    None
}

fn survey(line: &str, date: Option<&str>, date_inferred: bool) -> Option<J> {
    let (scope, tail) = line.rsplit_once("desktop-studio ")?;
    if !scope.contains("Survey") {
        return None;
    }
    let (ok, tail) = tail.split_once(" ok / ")?;
    let (failed, tail) = tail.split_once(" failed on Linux")?;
    let ok = ok.parse::<u64>().ok()?;
    let failed = failed.parse::<u64>().ok()?;
    let mut classes = Vec::new();
    let mut total = 0u64;
    let mut rest = tail.split_once("classes = ")?.1;
    loop {
        let (count, label) = rest.trim().split_once(' ')?;
        let count = count.parse::<u64>().ok()?;
        total = total.checked_add(count)?;
        // A dot inside ".exe" is part of the class name.
        let (label, next) = label
            .split_once(", ")
            .map_or((label, None), |(a, b)| (a, Some(b)));
        let label = label
            .split_once(". ")
            .map_or(label, |(a, _)| a)
            .trim_end_matches('.');
        if label.is_empty() {
            return None;
        }
        classes.push(object! {"count":n(count),"label":s(label)});
        if total >= failed {
            break;
        }
        rest = next?;
    }
    if total != failed {
        return None;
    }
    Some(object! {
        "passed": n(ok),
        "failed": n(failed),
        "classes": J::Arr(classes),
        "scope": s(scope.rsplit_once("Survey").map_or("", |(_, b)| b).trim_matches([' ', ':'])),
        "date": date.map(s).unwrap_or(J::Null),
        "date_inferred": J::Bool(date_inferred),
    })
}

fn state(raw: &str) -> J {
    let mut lines = Vec::new();
    let mut measured = J::Null;
    let mut wave_date: Option<WaveDate> = None;
    let mut clock_tz: Option<String> = None;
    let mut last_mins: Option<u32> = None;
    let mut day_offset = 0u32;
    for line in raw.lines().map(str::trim).filter(|l| !l.is_empty()) {
        if line.starts_with('#') {
            if let Some((parsed_date, start_mins)) = parse_started_header(line) {
                clock_tz = parsed_date.tz.clone();
                wave_date = Some(parsed_date);
                last_mins = start_mins;
                day_offset = 0;
            }
        } else if let Some((mins, _, line_tz)) = line_clock(line) {
            let tz_switched =
                line_tz.is_some_and(|tz| clock_tz.as_deref().is_some_and(|cur| cur != tz));
            if let Some(tz) = line_tz {
                clock_tz = Some(tz.to_owned());
            }
            if tz_switched {
                last_mins = Some(mins);
            } else {
                // See MIDNIGHT_ROLLOVER_MIN_BACKWARD_MINS: bare HH:MM lines only roll the day
                // forward on >= 6h backward jumps, so < 6h dips keep the high-water `last_mins`
                // and cannot detect > 18h multi-hour overnight gaps without a new date header.
                match last_mins {
                    Some(prev) if mins < prev => {
                        if prev - mins >= MIDNIGHT_ROLLOVER_MIN_BACKWARD_MINS {
                            day_offset += 1;
                            last_mins = Some(mins);
                        }
                    }
                    _ => last_mins = Some(mins),
                }
            }
        }
        let (resolved_date, date_inferred) = match inline_survey_date(line) {
            Some(d) => (Some(d), false),
            None => {
                let inferred = wave_date.clone().map(|mut d| {
                    d.advance_days(day_offset);
                    d.tz = clock_tz.clone();
                    let hhmm = line_clock(line).map(|(_, t, _)| t);
                    d.format(hhmm.as_deref())
                });
                let is_inferred = inferred.is_some();
                (inferred, is_inferred)
            }
        };
        if let Some(v) = survey(line, resolved_date.as_deref(), date_inferred) {
            measured = v;
        }
        lines.push(s(broadsword::scrub::redact_patterns(line)));
    }
    lines.reverse();
    object! {"survey":measured,"lines":J::Arr(lines)}
}

fn mtime_ns(path: &Path) -> u128 {
    path.metadata()
        .and_then(|m| m.modified())
        .ok()
        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
        .map_or(0, |d| d.as_nanos())
}
fn u64_field(v: &J, key: &str) -> Option<u64> {
    match v.get(key) {
        Some(J::Num(num)) => num.parse().ok(),
        _ => None,
    }
}

#[derive(Default)]
struct TargetSection {
    name: Option<String>,
    expected_tests: Option<u64>,
    has_result: bool,
    has_failed_result: bool,
    has_rerun: bool,
    rerun_target: Option<String>,
    proc_target: Option<String>,
    proc_crash: Option<String>,
}

fn parse_target_banner(line: &str) -> Option<String> {
    let trimmed_end = line.trim_end();
    let stripped = trimmed_end.trim_start();
    if stripped.len() == trimmed_end.len() {
        return None;
    }
    if let Some(rest) = stripped.strip_prefix("Running ") {
        if rest.contains(" (") && rest.ends_with(')') {
            return Some(rest.split(" (").next().unwrap_or(rest).trim().to_owned());
        }
    }
    if stripped.starts_with("Doc-tests ") {
        return Some(stripped.to_owned());
    }
    None
}

fn parse_running_header(trimmed: &str) -> Option<u64> {
    let rest = trimmed.strip_prefix("running ")?;
    let count = rest
        .strip_suffix(" tests")
        .or_else(|| rest.strip_suffix(" test"))?;
    count.parse::<u64>().ok()
}

fn parse_rerun_target(trimmed: &str) -> Option<String> {
    let rest = trimmed.strip_prefix("error: test failed, to rerun pass ")?;
    let target = rest.trim().trim_matches('`');
    (!target.is_empty()).then(|| target.to_owned())
}

fn parse_process_crash(trimmed: &str) -> Option<(Option<String>, String)> {
    let rest = trimmed
        .trim_start()
        .strip_prefix("process didn't exit successfully: ")?;
    if let Some(after_open) = rest.strip_prefix('`') {
        if let Some((cmd, tail)) = after_open.split_once('`') {
            let bin = cmd
                .split_whitespace()
                .next()
                .and_then(|p| Path::new(p).file_name())
                .map(|n| n.to_string_lossy().into_owned());
            let detail = tail
                .trim()
                .trim_start_matches('(')
                .trim_end_matches(')')
                .trim();
            let detail = if detail.is_empty() {
                "process didn't exit successfully".to_owned()
            } else {
                detail.to_owned()
            };
            return Some((bin, detail));
        }
    }
    Some((None, rest.trim().to_owned()))
}

fn is_signal_detail(detail: &str) -> bool {
    detail.to_ascii_lowercase().contains("signal:")
}

fn parse_targets_failed(trimmed: &str) -> Option<u64> {
    let rest = trimmed.strip_prefix("error: ")?;
    let count = rest
        .strip_suffix(" targets failed:")
        .or_else(|| rest.strip_suffix(" target failed:"))
        .or_else(|| rest.strip_suffix(" targets failed"))
        .or_else(|| rest.strip_suffix(" target failed"))?;
    count.parse::<u64>().ok()
}

fn test_log(raw: &str) -> J {
    let mut passed = 0u64;
    let mut failed = 0u64;
    let mut ignored = 0u64;
    let mut cases = Vec::new();
    let mut summaries = 0u64;
    let mut seen_banner = false;
    let mut current: Option<TargetSection> = None;
    let mut accounted_failed_targets = 0u64;
    let mut crashed_targets = 0u64;
    let mut unaccounted = 0u64;
    let mut crashed = Vec::new();
    let mut targets_failed: Option<u64> = None;

    let mut finish = |sec: TargetSection| {
        let proc_is_crash = sec
            .proc_crash
            .as_deref()
            .is_some_and(|detail| !sec.has_result || is_signal_detail(detail));
        let is_crashed = proc_is_crash
            || (sec.expected_tests.is_some() && !sec.has_result)
            || (sec.has_rerun && !sec.has_failed_result);
        if sec.has_failed_result || is_crashed {
            accounted_failed_targets += 1;
        }
        if is_crashed {
            crashed_targets += 1;
            let missing_tests = if sec.has_result {
                None
            } else {
                sec.expected_tests
            };
            if let Some(count) = missing_tests {
                unaccounted += count;
            }
            let target = sec
                .name
                .or(sec.rerun_target)
                .or(sec.proc_target)
                .unwrap_or_else(|| "unknown target".to_owned());
            let detail = sec.proc_crash.unwrap_or_else(|| {
                if !sec.has_result {
                    "no test result summary".to_owned()
                } else {
                    "target failed without failing test summary".to_owned()
                }
            });
            crashed.push(object! {
                "target": s(target),
                "tests": missing_tests.map(n).unwrap_or(J::Null),
                "detail": s(detail),
            });
        }
    };

    for line in raw.lines() {
        let trimmed = line.trim_end();
        if let Some(name) = parse_target_banner(line) {
            if let Some(prev) = current.take() {
                finish(prev);
            }
            seen_banner = true;
            current = Some(TargetSection {
                name: Some(name),
                ..TargetSection::default()
            });
            continue;
        }
        if let Some(count) = parse_targets_failed(trimmed) {
            if let Some(prev) = current.take() {
                finish(prev);
            }
            targets_failed = Some(count);
            continue;
        }
        if let Some(case) = trimmed
            .strip_prefix("test ")
            .and_then(|v| v.strip_suffix(" ... FAILED"))
        {
            cases.push(s(case));
        }
        if let Some(count) = parse_running_header(trimmed) {
            if seen_banner {
                let sec = current.get_or_insert_with(TargetSection::default);
                if sec.expected_tests.is_none() {
                    sec.expected_tests = Some(count);
                }
            } else {
                if let Some(prev) = current.take() {
                    finish(prev);
                }
                current = Some(TargetSection {
                    expected_tests: Some(count),
                    ..TargetSection::default()
                });
            }
            continue;
        }
        if let Some(result) = trimmed.strip_prefix("test result: ") {
            let mut fields = result.split_whitespace();
            let Some(outcome @ ("ok." | "FAILED.")) = fields.next() else {
                return J::Null;
            };
            for (label, total) in [
                ("passed;", &mut passed),
                ("failed;", &mut failed),
                ("ignored;", &mut ignored),
            ] {
                let Some(value) = fields.next().and_then(|v| v.parse::<u32>().ok()) else {
                    return J::Null;
                };
                if fields.next() != Some(label) {
                    return J::Null;
                }
                *total += u64::from(value);
            }
            summaries += 1;
            if !seen_banner && current.as_ref().is_some_and(|c| c.has_result) {
                if let Some(prev) = current.take() {
                    finish(prev);
                }
            }
            let sec = current.get_or_insert_with(TargetSection::default);
            sec.has_result = true;
            if outcome == "FAILED." {
                sec.has_failed_result = true;
            }
            continue;
        }
        if let Some(target) = parse_rerun_target(trimmed) {
            if !seen_banner
                && current
                    .as_ref()
                    .is_some_and(|c| c.has_result && !c.has_failed_result)
            {
                if let Some(prev) = current.take() {
                    finish(prev);
                }
            }
            let sec = current.get_or_insert_with(TargetSection::default);
            sec.has_rerun = true;
            if sec.rerun_target.is_none() {
                sec.rerun_target = Some(target);
            }
            continue;
        }
        if let Some((proc_target, detail)) = parse_process_crash(trimmed) {
            let sec = current.get_or_insert_with(TargetSection::default);
            if sec
                .proc_crash
                .as_deref()
                .is_none_or(|prev| !is_signal_detail(prev))
                || is_signal_detail(&detail)
            {
                sec.proc_crash = Some(detail);
            }
            if sec.proc_target.is_none() {
                sec.proc_target = proc_target;
            }
        }
    }
    if let Some(prev) = current.take() {
        finish(prev);
    }
    if let Some(reported) = targets_failed {
        if reported > accounted_failed_targets {
            let extra = reported - accounted_failed_targets;
            crashed_targets += extra;
            crashed.push(object! {
                "target": s(if extra == 1 {
                    "1 unreported failed target"
                } else {
                    "unreported failed targets"
                }),
                "tests": J::Null,
                "detail": s(format!(
                    "Cargo reported {reported} failed target(s); {accounted_failed_targets} accounted in log"
                )),
            });
        }
    }
    let last = raw
        .trim_end()
        .lines()
        .next_back()
        .unwrap_or_default()
        .trim();
    let exit = last
        .strip_prefix("exit=")
        .or_else(|| last.strip_prefix("EXIT="))
        .and_then(|v| v.parse::<i32>().ok());
    object! {
        "passed": n(passed),
        "failed": n(failed),
        "ignored": n(ignored),
        "summaries": n(summaries),
        "crashed_targets": n(crashed_targets),
        "unaccounted": n(unaccounted),
        "targets_failed": targets_failed.map(n).unwrap_or(J::Null),
        "crashed": J::Arr(crashed),
        "cases": J::Arr(cases),
        "exit": exit.map(|v| J::Num(v.to_string())).unwrap_or(J::Null),
    }
}

/// Pick the newest usable desktop-studio Linux test log from evidence entries.
///
/// Selection rule:
/// 1. Eligible logs have a parsed `value` with either (`summaries > 0` and `passed + failed > 0`)
///    or `crashed_targets > 0` (skipping empty, compile-failed, zero-test, or unparseable logs).
/// 2. Confirmed runs (carrying an explicit `exit=`/`EXIT=` marker) take precedence over
///    unconfirmed/in-progress logs without an exit marker; if none are confirmed, fall
///    back to the newest eligible unconfirmed log.
/// 3. Within the winning tier, choose the newest file mtime (nanosecond precision),
///    breaking exact mtime ties deterministically by lexicographically last relative source path.
fn pick_newest_test(candidates: &[(u128, J)]) -> Option<&J> {
    candidates
        .iter()
        .filter_map(|(ns, record)| {
            let value = record.get("value")?;
            if matches!(value, J::Null) {
                return None;
            }
            let summaries = u64_field(value, "summaries")?;
            let passed = u64_field(value, "passed")?;
            let failed = u64_field(value, "failed")?;
            let crashed_targets = u64_field(value, "crashed_targets").unwrap_or(0);
            if (summaries == 0 || passed.saturating_add(failed) == 0) && crashed_targets == 0 {
                return None;
            }
            let confirmed = matches!(value.get("exit"), Some(J::Num(_)));
            Some(((confirmed, *ns, field(record, "source")), record))
        })
        .max_by(|(a, _), (b, _)| a.cmp(b))
        .map(|(_, record)| record)
}

fn python_log(raw: &str) -> J {
    let Some((count, result)) = raw.lines().rev().find_map(|line| {
        let (count, _) = line.strip_prefix("Ran ")?.split_once(" tests in ")?;
        let (_, rest) = raw.rsplit_once(line)?;
        Some((
            count.parse::<u64>().ok()?,
            rest.trim_start().lines().next()?,
        ))
    }) else {
        return J::Null;
    };
    let verdict = match result.split_whitespace().next() {
        Some("OK") => "Passed",
        Some("FAILED") => "Failed",
        _ => return J::Null,
    };
    object! {"ran":n(count), "verdict":s(verdict),"result":s(result)}
}

fn review(root: &Path, repos: &mut [artifacts::RepoIndex]) -> J {
    let mut waves = Vec::new();
    let mut test_entries = Vec::new();
    let mut history = Vec::new();
    let mut python = Vec::new();
    for dir in entries(&root.join("review")) {
        let state_file = dir.join("STATE.md");
        if state_file.is_file() {
            waves.push(source_cached(root, &state_file, "state", state));
        }
        if dir.is_dir() {
            for job in entries(&dir)
                .into_iter()
                .filter(|p| p.to_string_lossy().ends_with("-evidence"))
            {
                let job_tag = job
                    .file_name()
                    .and_then(|n| n.to_str())
                    .and_then(|n| n.strip_suffix("-evidence"))
                    .filter(|t| !t.is_empty());
                let job_origin = job_tag
                    .and_then(|tag| artifacts::resolve_tag_origin("evidence", tag, "Forge", repos))
                    .map(|o| o.to_json())
                    .unwrap_or(J::Null);
                for path in entries(&job) {
                    let name = path.file_name().unwrap().to_string_lossy();
                    if name.contains("desktop-studio") && name.ends_with(".log") {
                        let mut record = source_cached(root, &path, "test_log", test_log);
                        if let J::Obj(fields) = &mut record {
                            fields.push(("origin".into(), job_origin.clone()));
                        }
                        test_entries.push((mtime_ns(&path), record));
                    }
                    if matches!(
                        name.as_ref(),
                        "clients-suite.txt"
                            | "scripts-suite.txt"
                            | "root-clients-suite.log"
                            | "root-scripts-suite.log"
                    ) {
                        python.push(source_cached(root, &path, "python_log", python_log));
                    }
                }
            }
            if state_file.is_file() {
                for suite in ["scripts-suite.log", "clients-suite.log"] {
                    let path = dir.join(suite);
                    if path.is_file() {
                        python.push(source_cached(root, &path, "python_log", python_log));
                    }
                }
            }
        }
        if dir
            .file_name()
            .unwrap()
            .to_string_lossy()
            .starts_with("linux-")
        {
            for path in entries(&dir.join("evidence")) {
                let name = path.file_name().unwrap().to_string_lossy();
                if name.ends_with("tests.json") || name.ends_with("test.json") {
                    history.push(source_cached(root, &path, "evidence", |text| {
                        match parse(text) {
                            Ok(v) if field(&v, "schema_version") == "broadsword-evidence-v1" => {
                                let mut record = pick(
                                    &v,
                                    &[
                                        "timestamp_utc",
                                        "exit_code",
                                        "verdict",
                                        "counts",
                                        "claim_or_gate_id",
                                    ],
                                );
                                if let J::Obj(fields) = &mut record {
                                    if let Some(revs) = v.get("revisions") {
                                        fields.push((
                                            "revisions".into(),
                                            pick(revs, &["forge", "broadsword_root"]),
                                        ));
                                    }
                                }
                                record
                            }
                            _ => J::Null,
                        }
                    }));
                }
            }
        }
    }
    let latest_test = pick_newest_test(&test_entries).cloned().unwrap_or(J::Null);
    let tests = test_entries.into_iter().map(|(_, record)| record).collect();
    object! {
        "waves":J::Arr(waves),
        "tests":J::Arr(tests),
        "latest_test":latest_test,
        "history":J::Arr(history),
        "python":J::Arr(python)
    }
}

fn ci_runs(text: &str) -> Option<J> {
    let J::Arr(rows) = parse(text).ok()? else {
        return None;
    };
    if !rows.iter().all(|r| {
        matches!(r.get("databaseId"),Some(J::Num(id)) if id.parse::<u64>().is_ok())
            && ["headBranch", "status", "updatedAt", "headSha"]
                .iter()
                .all(|k| !field(r, k).is_empty())
            && matches!(r.get("conclusion"), Some(J::Null | J::Str(_)))
    }) {
        return None;
    }
    Some(J::Arr(rows))
}

pub fn ci() -> J {
    let fields =
        "databaseId,headBranch,headSha,displayTitle,conclusion,status,updatedAt,workflowName";
    let args = [
        "run",
        "list",
        "-R",
        "Ryvexuz/Broadsword",
        "--limit",
        "20",
        "--json",
        fields,
    ];
    let result = run(
        Command::new("gh")
            .args(args)
            .env("GH_PROMPT_DISABLED", "1")
            .env("GH_NO_UPDATE_NOTIFIER", "1"),
        15,
        262144,
        None,
    );
    let (value, error) = match result {
        Ok(o) if o.code == Some(0) => match ci_runs(&o.stdout) {
            Some(rows) => (rows, J::Null),
            None => (J::Null, s("Unrecognized GitHub Actions response")),
        },
        Ok(_) => (
            J::Null,
            s("gh run list failed. Check connectivity and existing gh access."),
        ),
        Err(e) => (J::Null, s(format!("gh unavailable · {e}"))),
    };
    object! {"source":s(format!("gh {}",args.join(" "))),"time":n(now()),"value":value,"error":error}
}

fn git(root: &Path, args: &[&str]) -> J {
    if !root.join(".git").exists() {
        return J::Null;
    }
    let result = run(
        Command::new("git")
            .current_dir(root)
            .env("GIT_OPTIONAL_LOCKS", "0")
            .args(args),
        6,
        1_048_576,
        None,
    );
    match result {
        Ok(o) if o.code == Some(0) => s(o.stdout),
        _ => J::Null,
    }
}
fn repo_with_index(root: &Path, idx: Option<&artifacts::RepoIndex>) -> J {
    if !root.join(".git").exists() {
        return object! {
            "upstream": J::Null,
            "distance": J::Null,
            "commits": J::Null,
            "branches": J::Null,
            "trees": J::Null,
            "time": n(now())
        };
    }
    let cached_branches = idx.and_then(|r| (r.dir() == root).then(|| r.raw_branches()).flatten());
    let cached_trees = idx.and_then(|r| (r.dir() == root).then(|| r.raw_trees()).flatten());
    let (upstream, distance, commits, branches, trees) = thread::scope(|sp| {
        let t1 = sp.spawn(|| {
            git(
                root,
                &[
                    "rev-parse",
                    "--abbrev-ref",
                    "--symbolic-full-name",
                    "@{upstream}",
                ],
            )
        });
        let t2 = sp.spawn(|| {
            git(
                root,
                &["rev-list", "--left-right", "--count", "HEAD...@{upstream}"],
            )
        });
        let t3 = sp.spawn(|| git(root, &["log", "-24", "--pretty=%h%x09%ct%x09%p%x09%s"]));
        let t4 = cached_branches.is_none().then(|| {
            sp.spawn(|| {
                git(
                    root,
                    &[
                        "for-each-ref",
                        "--sort=-committerdate",
                        "--format=%(refname:short)%09%(objectname:short)%09%(committerdate:unix)",
                        "refs/heads",
                    ],
                )
            })
        });
        let t5 = cached_trees
            .is_none()
            .then(|| sp.spawn(|| git(root, &["worktree", "list", "--porcelain", "-z"])));
        (
            t1.join().unwrap_or(J::Null),
            t2.join().unwrap_or(J::Null),
            t3.join().unwrap_or(J::Null),
            match cached_branches {
                Some(v) => s(v),
                None => t4.and_then(|h| h.join().ok()).unwrap_or(J::Null),
            },
            match cached_trees {
                Some(v) => s(v),
                None => t5.and_then(|h| h.join().ok()).unwrap_or(J::Null),
            },
        )
    });
    object! {
        "upstream": upstream,
        "distance": distance,
        "commits": commits,
        "branches": branches,
        "trees": trees,
        "time": n(now())
    }
}

fn table(raw: &str) -> J {
    J::Arr(
        raw.lines()
            .filter_map(|line| {
                let cells: Vec<_> = line
                    .trim()
                    .strip_prefix('|')?
                    .strip_suffix('|')?
                    .split('|')
                    .map(str::trim)
                    .collect();
                let first = cells.first()?.trim_start_matches('[');
                if !first.starts_with(|c: char| c.is_ascii_digit()) || !first.contains('.') {
                    return None;
                }
                Some(J::Arr(cells.into_iter().map(s).collect()))
            })
            .collect(),
    )
}

pub fn snapshot(root: &Path) -> J {
    let forge_dir = root.join("projects/forge");
    let (docs, usage_j, chores_j, native_j, mut repo_index) = thread::scope(|sp| {
        let t_repos = sp.spawn(|| artifacts::load_repos(root));
        let docs = object! {
            "nodes":source_cached_raw(root,&root.join("STATUS.md"),"table",table),
            "plan":source_cached_raw(root,&root.join("DEVELOPMENT_PLAN.md"),"plan",|raw|object!{
                "checks":table(raw),
                "priorities":J::Arr(raw.lines().filter(|l|l.starts_with("- **")).map(s).collect())
            }),
            "decisions":source_cached_raw(root,&root.join("ROADMAP.md"),"decisions",|raw|J::Arr(raw.split_once("## Open decisions").map_or("",|(_,t)|t).lines().skip(1).filter(|l|!l.is_empty()).map(s).collect())),
            "progress":source_cached_raw(root,&root.join("PROGRESS.md"),"progress",|raw|J::Arr(raw.split("\n## ").skip(1).take(8).map(|v|s(v.trim())).collect()))
        };
        let usage_j = source_cached_raw(root, &root.join("review/usage-log.jsonl"), "usage", usage);
        let chores_j =
            source_cached_raw(root, &root.join("review/chore-log.md"), "chores", |raw| {
                J::Arr(
                    raw.rsplit("\n### ")
                        .take(8)
                        .map(|v| s(broadsword::scrub::redact_patterns(v.trim())))
                        .collect(),
                )
            });
        let native_j = sdk::inventory(root);
        (
            docs,
            usage_j,
            chores_j,
            native_j,
            t_repos.join().unwrap_or_default(),
        )
    });
    let rev = review(root, &mut repo_index);
    let apps = artifacts::catalog_with_repos(root, &mut repo_index);
    let other = artifacts::other_targets_with_repos(root, &mut repo_index);
    let bs_idx = repo_index.iter().find(|r| r.dir() == root);
    let forge_idx = repo_index.iter().find(|r| r.dir() == forge_dir.as_path());
    let (bs_repo, forge_repo) = thread::scope(|sp| {
        let t_forge = sp.spawn(|| repo_with_index(&forge_dir, forge_idx));
        let bs_repo = repo_with_index(root, bs_idx);
        (bs_repo, t_forge.join().unwrap_or(J::Null))
    });
    object! {
        "time":n(now()),"root":s(root.display()),"home":s(home().display()),
        "docs":docs,"review":rev,
        "usage":usage_j,
        "chores":chores_j,
        "repos":object!{"Broadsword":bs_repo,"Forge":forge_repo},
        "apps":apps,"other":other,"native":native_j
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn wave_classes_are_measured_and_balanced() {
        let line="22:45 W5N desktop-studio tests. Survey (measured, W5K tree, forge 8108fb8e): desktop-studio 342 ok / 28 failed on Linux; classes = 21 unstaged native SDK (ffmpeg/OCIO/lldb), 4 OffScreen/Win32, 3 package-game .exe name. W5M done.";
        let wave = state(&format!(
            "# Wave 5 state (started 12:55 PST Dec 15)\n{line}\nLater entry"
        ));
        let v = wave.get("survey").unwrap();
        assert_eq!(v.get("passed"), Some(&n(342)));
        assert_eq!(v.get("failed"), Some(&n(28)));
        assert_eq!(field(v, "date"), "Dec 15, 22:45 PST");
        assert_eq!(v.get("date_inferred"), Some(&J::Bool(true)));
        assert!(
            matches!(v.get("classes"),Some(J::Arr(a)) if a.len()==3 && field(&a[2],"label")=="package-game .exe name")
        );
        assert!(survey(&line.replace("28 failed", "29 failed"), None, false).is_none());
        assert!(survey("desktop-studio planned", None, false).is_none());

        // Midnight rollover advances the date rather than reusing the header day or STATE.md mtime.
        let rolled = state(&format!(
            "# Wave 5 state (started 23:20 PST Dec 15)\n- 23:50 prep\n- 00:15 {}",
            line.trim_start_matches("22:45 ")
        ));
        assert_eq!(
            field(rolled.get("survey").unwrap(), "date"),
            "Dec 16, 00:15 PST"
        );
        assert_eq!(
            rolled.get("survey").unwrap().get("date_inferred"),
            Some(&J::Bool(true))
        );

        // Small backward clock dips from out-of-order entries must NOT shift later dates.
        let out_of_order = state(&format!(
            "# Wave 5 state (started 12:55 PST Dec 15)\n- 16:25 OP-51 PASS\n- 16:23 FF1 done\n- 16:24 RC1 done\n{line}"
        ));
        assert_eq!(
            field(out_of_order.get("survey").unwrap(), "date"),
            "Dec 15, 22:45 PST"
        );

        // Post-midnight out-of-order dip (as in team-wave5/STATE.md 02:18 -> 02:16 -> 02:17)
        // must keep the rolled day at Dec 16 instead of shifting to Dec 17.
        let post_midnight_dip = state(&format!(
            "# Wave 5 state (started 23:20 PST Dec 15)\n- 23:59 done\n- 00:08 OP-63\n- 02:18 PST AU1\n- 02:16 PST CI1\n- 02:17 PST {}",
            line.trim_start_matches("22:45 ")
        ));
        assert_eq!(
            field(post_midnight_dip.get("survey").unwrap(), "date"),
            "Dec 16, 02:17 PST"
        );

        // ISO UTC started header: unlabelled HH:MM line clocks inherit UTC (rolling over
        // across midnight when the jump backwards is >= 6h), while explicit line timezones
        // (as in real review/followups-wave1/STATE.md) override UTC without a false rollover.
        let iso_utc = state(&format!(
            "# followups state (started 2026-12-15T23:29:06Z)\n- 00:15 {}",
            line.trim_start_matches("22:45 ")
        ));
        assert_eq!(
            field(iso_utc.get("survey").unwrap(), "date"),
            "Dec 16, 2026, 00:15 UTC"
        );

        let iso_pst_lines = state(&format!(
            "# followups-wave1 state (started 2026-12-15T23:29:06.437Z ; box clock is PST = CT-2h)\n- 15:30 PST worktrees created\n- 16:25 PST OP-51\n- 16:23 PST FF1\n- 16:30 PST {}",
            line.trim_start_matches("22:45 ")
        ));
        assert_eq!(
            field(iso_pst_lines.get("survey").unwrap(), "date"),
            "Dec 15, 2026, 16:30 PST"
        );

        // Inline ISO date on the survey line itself takes precedence and is not inferred.
        let inline = state(
            "# Wave\n2026-12-14 22:45 Survey (measured): desktop-studio 342 ok / 28 failed on Linux; classes = 21 unstaged native SDK (ffmpeg/OCIO/lldb), 4 OffScreen/Win32, 3 package-game .exe name.",
        );
        assert_eq!(field(inline.get("survey").unwrap(), "date"), "Dec 14, 2026");
        assert_eq!(
            inline.get("survey").unwrap().get("date_inferred"),
            Some(&J::Bool(false))
        );

        let nodate = state(&format!("# Wave\n{line}"));
        assert_eq!(nodate.get("survey").unwrap().get("date"), Some(&J::Null));
        assert_eq!(
            nodate.get("survey").unwrap().get("date_inferred"),
            Some(&J::Bool(false))
        );

        // Known limit of the 6-hour rollover heuristic: a <6h backward jump across a real day
        // boundary (e.g. 23:00 -> 18:00 the next day) without a new `# ... started` header or
        // inline ISO date stays on the prior day and remains flagged `date_inferred: true`.
        let ambiguous_gap = state(&format!(
            "# Wave 5 state (started 22:00 PST Dec 15)\n- 23:00 prep\n- 18:00 {}",
            line.trim_start_matches("22:45 ")
        ));
        assert_eq!(
            field(ambiguous_gap.get("survey").unwrap(), "date"),
            "Dec 15, 18:00 PST"
        );
        assert_eq!(
            ambiguous_gap.get("survey").unwrap().get("date_inferred"),
            Some(&J::Bool(true))
        );

        // Lowercase prose words like "may" / "mar" in a `#` header must not be read as months,
        // and a capitalized "May" not followed by a day must not block parsing a real date later.
        assert_eq!(
            parse_started_header("# Wave 5 started (may 2 jobs run)"),
            None
        );
        assert_eq!(parse_started_header("# Wave 5 started, mar 3 checks"), None);
        let prose_then_date = state(&format!(
            "# Wave 5 started (May need 2 retries, 12:55 PST Dec 15)\n{line}"
        ));
        assert_eq!(
            field(prose_then_date.get("survey").unwrap(), "date"),
            "Dec 15, 22:45 PST"
        );
    }

    #[test]
    fn ui_marks_inferred_survey_dates() {
        let ui_js = include_str!("../assets/ui.js");
        let helper = ui_js
            .split_once("const surveyDateInfo = (wave) => {")
            .expect("ui.js defines surveyDateInfo")
            .1
            .split_once("const sdkOk =")
            .expect("surveyDateInfo ends before sdkOk")
            .0;
        assert!(
            helper.contains("date_inferred"),
            "surveyDateInfo must read survey.date_inferred from the API: {helper}"
        );
        assert!(
            helper.contains("(inferred)") && helper.contains(", inferred"),
            "surveyDateInfo must visibly mark inferred dates: {helper}"
        );
        assert!(
            ui_js.contains("surveyDateInfo(wave)"),
            "UI survey views must format dates via surveyDateInfo"
        );
        // Verify all three survey rendering sites (hero, priorities, tests) use surveyDateInfo.
        assert_eq!(
            ui_js.matches("surveyDateInfo(wave)").count(),
            3,
            "expected hero(), priorities(), and tests() to format survey dates via surveyDateInfo"
        );
    }
    #[test]
    fn usage_keeps_missing_tokens_and_counts_damaged_lines() {
        let v=usage("{\"ts\":\"now\",\"job_id\":\"w\",\"model\":\"m\",\"result\":\"CHANGES\",\"tokens\":{\"input\":null,\"output\":12}}\n{}\n{");
        assert_eq!(v.get("invalid"), Some(&n(2)));
        let Some(J::Arr(rows)) = v.get("rows") else {
            panic!()
        };
        assert_eq!(rows.len(), 1);
        let tok = rows[0].get("tokens").unwrap();
        assert_eq!(tok.get("input"), Some(&J::Null));
        assert_eq!(tok.get("output"), Some(&n(12)));
        assert_eq!(field(&rows[0], "result"), "CHANGES");
    }
    #[test]
    fn ci_keeps_pending_distinct_from_failed() {
        let v = r#"[{"databaseId":42,"headBranch":"main","status":"in_progress","headSha":"abcd123","updatedAt":"2026-12-15T03:00:00Z","conclusion":null}]"#;
        let Some(J::Arr(rows)) = ci_runs(v) else {
            panic!()
        };
        assert_eq!(rows[0].get("conclusion"), Some(&J::Null));
        assert!(ci_runs(&v.replace("null", "\"failure\"")).is_some());
        for bad in ["{}", "[{}]", "[1]", "["] {
            assert!(ci_runs(bad).is_none());
        }
    }
    #[test]
    fn test_output_accumulates_per_target_without_assuming_completion() {
        let text="test result: ok. 2 passed; 0 failed; 1 ignored; 0 measured;\ntest paint ... FAILED\ntest result: FAILED. 3 passed; 1 failed; 0 ignored; 0 measured;";
        let r = test_log(text);
        assert_eq!(r.get("passed"), Some(&n(5)));
        assert_eq!(r.get("failed"), Some(&n(1)));
        assert_eq!(r.get("cases"), Some(&J::Arr(vec![s("paint")])));
        assert_eq!(r.get("exit"), Some(&J::Null));
        assert_eq!(
            test_log(&format!("{text}\nexit=101")).get("exit"),
            Some(&n(101))
        );
        assert_eq!(test_log("EXIT=0").get("exit"), Some(&n(0)));
    }

    #[test]
    fn python_results_preserve_skips_and_incomplete_reports() {
        let partial = "Ran 11 tests in 2.1s\n\n";
        assert_eq!(python_log(partial), J::Null);
        let r = python_log(&format!("{partial}OK (skipped=3)\nmore stdout\n"));
        assert_eq!(r.get("ran"), Some(&n(11)));
        assert_eq!(field(&r, "result"), "OK (skipped=3)");
        assert_eq!(
            field(
                &python_log(&format!("{partial}FAILED (errors=1)")),
                "verdict"
            ),
            "Failed"
        );
    }

    #[test]
    fn cargo_test_log_counts_crashed_targets_from_verbatim_after2_excerpt() {
        // Verbatim excerpt from review/team-wave5/W5N-evidence/after2-desktop-studio-test.log
        // (lines 428-473): passing hero_workflow, SIGSEGV-crashed live_material with no
        // `test result:` summary, and failing live_viewport.
        let verbatim_excerpt = concat!(
            "     Running tests/hero_workflow.rs (/home/theobeast/.cache/bs-target-W5N/debug/build/desktop-studio/bdba1dee08ca78b0/out/hero_workflow-bdba1dee08ca78b0)\n",
            "\n",
            "running 5 tests\n",
            "test invalid_drafts_and_stale_sources_do_not_change_the_live_material ... ok\n",
            "test saved_roles_and_shape_are_validated_before_loading ... ok\n",
            "test node_budget_and_recreated_asset_are_enforced_before_an_edit ... ok\n",
            "test equal_color_paint_is_an_override_after_reload_and_parameter_edits ... ok\n",
            "test rewire_paint_reopen_edit_and_undo_reach_both_views_and_glb ... ok\n",
            "\n",
            "test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 11.42s\n",
            "\n",
            "     Running tests/live_material.rs (/home/theobeast/.cache/bs-target-W5N/debug/build/desktop-studio/4672d1885d88c577/out/live_material-4672d1885d88c577)\n",
            "\n",
            "running 4 tests\n",
            "error: test failed, to rerun pass `-p desktop-studio --test live_material`\n",
            "\n",
            "Caused by:\n",
            "  process didn't exit successfully: `/home/theobeast/.cache/bs-target-W5N/debug/build/desktop-studio/4672d1885d88c577/out/live_material-4672d1885d88c577` (signal: 11, SIGSEGV: invalid memory reference)\n",
            "     Running tests/live_viewport.rs (/home/theobeast/.cache/bs-target-W5N/debug/build/desktop-studio/aeca7ac51fc4ab96/out/live_viewport-aeca7ac51fc4ab96)\n",
            "\n",
            "running 6 tests\n",
            "test watched_cache::watched_cache_lock_failure_does_not_consume_an_edit ... ok\n",
            "test watched_cache::watched_cache_preserves_a_shared_digest_until_the_last_file_is_gone ... ok\n",
            "test watched_cache::watched_cache_retires_only_the_outgoing_revision ... ok\n",
            "test section17_decoupled_background_jobs_survive_window_minimize_and_close ... FAILED\n",
            "test section17_asset_watcher_live_reload_derived_cache_and_persistence has been running for over 60 seconds\n",
            "test section17_camera_nav_ray_pick_gizmo_material_and_aovs has been running for over 60 seconds\n",
            "test section17_asset_watcher_live_reload_derived_cache_and_persistence ... ok\n",
            "test section17_camera_nav_ray_pick_gizmo_material_and_aovs ... ok\n",
            "\n",
            "failures:\n",
            "\n",
            "---- section17_decoupled_background_jobs_survive_window_minimize_and_close stdout ----\n",
            "FORGE_ADAPTER\tvulkan\tfalse\tNVIDIA GeForce RTX 4050 Laptop GPU\n",
            "\n",
            "thread 'section17_decoupled_background_jobs_survive_window_minimize_and_close' (3782868) panicked at host/desktop-studio/tests/live_viewport.rs:226:6:\n",
            "open offscreen window: \"OffScreen is unsupported on Linux; use a headless host\"\n",
            "note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace\n",
            "\n",
            "\n",
            "failures:\n",
            "    section17_decoupled_background_jobs_survive_window_minimize_and_close\n",
            "\n",
            "test result: FAILED. 5 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 95.43s\n",
            "\n",
            "error: test failed, to rerun pass `-p desktop-studio --test live_viewport`\n",
        );
        let parsed = test_log(verbatim_excerpt);
        assert_eq!(parsed.get("passed"), Some(&n(10)));
        assert_eq!(parsed.get("failed"), Some(&n(1)));
        assert_eq!(parsed.get("ignored"), Some(&n(0)));
        assert_eq!(parsed.get("summaries"), Some(&n(2)));
        assert_eq!(parsed.get("crashed_targets"), Some(&n(1)));
        assert_eq!(parsed.get("unaccounted"), Some(&n(4)));
        assert_eq!(
            parsed.get("cases"),
            Some(&J::Arr(vec![s(
                "section17_decoupled_background_jobs_survive_window_minimize_and_close"
            )]))
        );
        let Some(J::Arr(crashed)) = parsed.get("crashed") else {
            panic!("expected crashed target list");
        };
        assert_eq!(crashed.len(), 1);
        assert_eq!(field(&crashed[0], "target"), "tests/live_material.rs");
        assert_eq!(crashed[0].get("tests"), Some(&n(4)));
        assert!(field(&crashed[0], "detail").contains("SIGSEGV"));

        assert_eq!(test_log("test result: bogus"), J::Null);
        assert_eq!(test_log("test result: ok. nope passed;"), J::Null);
        let empty = test_log("error: could not compile `desktop-studio`\nexit=101");
        assert_eq!(empty.get("summaries"), Some(&n(0)));
        assert_eq!(empty.get("crashed_targets"), Some(&n(0)));
        assert_eq!(empty.get("unaccounted"), Some(&n(0)));
        assert_eq!(empty.get("exit"), Some(&n(101)));
    }

    #[test]
    fn cargo_test_log_crosschecks_targets_failed_and_handles_nested_children() {
        // 1. Unmatched `running N tests` header with no `test result:` and no signal line.
        let truncated = concat!(
            "     Running tests/live_material.rs (/tmp/out/live_material)\n",
            "\n",
            "running 4 tests\n",
            "     Running tests/wear_material.rs (/tmp/out/wear_material)\n",
            "\n",
            "running 2 tests\n",
            "test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.03s\n",
            "exit=101\n",
        );
        let r = test_log(truncated);
        assert_eq!(r.get("passed"), Some(&n(2)));
        assert_eq!(r.get("crashed_targets"), Some(&n(1)));
        assert_eq!(r.get("unaccounted"), Some(&n(4)));

        // 2. Cross-check against `error: N targets failed:` catches unreported failed targets.
        let mismatch = concat!(
            "     Running tests/live_viewport.rs (/tmp/out/live_viewport)\n",
            "running 6 tests\n",
            "test result: FAILED. 5 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.00s\n",
            "error: test failed, to rerun pass `-p desktop-studio --test live_viewport`\n",
            "error: 3 targets failed:\n",
            "    `-p desktop-studio --test desktop_studio`\n",
            "    `-p desktop-studio --test live_material`\n",
            "    `-p desktop-studio --test live_viewport`\n",
            "exit=101\n",
        );
        let m = test_log(mismatch);
        assert_eq!(m.get("targets_failed"), Some(&n(3)));
        assert_eq!(m.get("crashed_targets"), Some(&n(2)));

        // 3. Verbatim excerpt of nested child `running 1 test` inside passing project_recovery.rs
        // (after2-desktop-studio-test.log lines 633-645): must NOT be flagged as crashed.
        let nested_ok = concat!(
            "     Running tests/project_recovery.rs (/home/theobeast/.cache/bs-target-W5N/debug/build/desktop-studio/64677ba2459bc073/out/project_recovery-64677ba2459bc073)\n",
            "\n",
            "running 5 tests\n",
            "\n",
            "running 1 test\n",
            "test a_file_created_since_start_is_never_clobbered_by_an_initial_save ... ok\n",
            "test an_older_editor_cannot_overwrite_a_newer_model_even_with_the_same_size ... ok\n",
            "test a_close_conflict_keeps_both_revisions_and_protects_other_recovery_slots ... ok\n",
            "test script_checkpoint_reopens_an_incomplete_draft_without_publishing_it ... ok\n",
            "test reopen_after_interruption_with_paint_model_redo_and_an_unassigned_graph ... ok\n",
            "\n",
            "test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 9.62s\n",
            "exit=0\n",
        );
        let ok = test_log(nested_ok);
        assert_eq!(ok.get("passed"), Some(&n(5)));
        assert_eq!(ok.get("crashed_targets"), Some(&n(0)));
        assert_eq!(ok.get("unaccounted"), Some(&n(0)));

        // 4. Unsectioned snippet (no `Running ...` banner): `running 4 tests` + SIGSEGV still counted.
        let no_banner = concat!(
            "running 4 tests\n",
            "error: test failed, to rerun pass `-p desktop-studio --test live_material`\n",
            "  process didn't exit successfully: `/tmp/live_material` (signal: 11, SIGSEGV)\n",
            "exit=101\n",
        );
        let nb = test_log(no_banner);
        assert_eq!(nb.get("summaries"), Some(&n(0)));
        assert_eq!(nb.get("crashed_targets"), Some(&n(1)));
        assert_eq!(nb.get("unaccounted"), Some(&n(4)));
        assert_eq!(nb.get("exit"), Some(&n(101)));
    }

    #[test]
    fn cargo_test_log_distinguishes_normal_exit_status_from_crashes() {
        // 1. Ordinary test failure: `test result: FAILED.` followed by `(exit status: 101)`
        // must NOT be mislabelled as a crashed target.
        let normal_fail = concat!(
            "     Running tests/live_viewport.rs (/tmp/out/live_viewport)\n",
            "running 6 tests\n",
            "test viewport_case ... FAILED\n",
            "test result: FAILED. 5 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.20s\n",
            "error: test failed, to rerun pass `-p desktop-studio --test live_viewport`\n",
            "Caused by:\n",
            "  process didn't exit successfully: `/tmp/out/live_viewport` (exit status: 101)\n",
            "error: 1 target failed:\n",
            "    `-p desktop-studio --test live_viewport`\n",
            "exit=101\n",
        );
        let nf = test_log(normal_fail);
        assert_eq!(nf.get("passed"), Some(&n(5)));
        assert_eq!(nf.get("failed"), Some(&n(1)));
        assert_eq!(nf.get("crashed_targets"), Some(&n(0)));
        assert_eq!(nf.get("unaccounted"), Some(&n(0)));
        assert_eq!(nf.get("crashed"), Some(&J::Arr(vec![])));

        // 2. `test result: FAILED.` followed by a signal crash (e.g. teardown SIGSEGV) IS a crash.
        let fail_then_signal = concat!(
            "     Running tests/live_viewport.rs (/tmp/out/live_viewport)\n",
            "running 6 tests\n",
            "test viewport_case ... FAILED\n",
            "test result: FAILED. 5 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.20s\n",
            "error: test failed, to rerun pass `-p desktop-studio --test live_viewport`\n",
            "Caused by:\n",
            "  process didn't exit successfully: `/tmp/out/live_viewport` (signal: 11, SIGSEGV: invalid memory reference)\n",
            "exit=101\n",
        );
        let fs = test_log(fail_then_signal);
        assert_eq!(fs.get("crashed_targets"), Some(&n(1)));
        assert_eq!(fs.get("unaccounted"), Some(&n(0)));
        let Some(J::Arr(fs_crashed)) = fs.get("crashed") else {
            panic!("expected crashed list");
        };
        assert_eq!(fs_crashed.len(), 1);
        assert!(field(&fs_crashed[0], "detail").contains("SIGSEGV"));

        // 3. No `test result:` summary + signal IS a crash with unaccounted tests.
        let no_result_signal = concat!(
            "     Running tests/live_material.rs (/tmp/out/live_material)\n",
            "running 4 tests\n",
            "Caused by:\n",
            "  process didn't exit successfully: `/tmp/out/live_material` (signal: 6, SIGABRT: process abort signal)\n",
            "exit=101\n",
        );
        let nrs = test_log(no_result_signal);
        assert_eq!(nrs.get("crashed_targets"), Some(&n(1)));
        assert_eq!(nrs.get("unaccounted"), Some(&n(4)));
        let Some(J::Arr(nrs_crashed)) = nrs.get("crashed") else {
            panic!("expected crashed list");
        };
        assert!(field(&nrs_crashed[0], "detail").contains("SIGABRT"));

        // 4. No `test result:` summary + exit status IS a crash (binary exited before summary).
        let no_result_exit = concat!(
            "     Running tests/live_material.rs (/tmp/out/live_material)\n",
            "running 3 tests\n",
            "Caused by:\n",
            "  process didn't exit successfully: `/tmp/out/live_material` (exit status: 101)\n",
            "exit=101\n",
        );
        let nre = test_log(no_result_exit);
        assert_eq!(nre.get("crashed_targets"), Some(&n(1)));
        assert_eq!(nre.get("unaccounted"), Some(&n(3)));
        let Some(J::Arr(nre_crashed)) = nre.get("crashed") else {
            panic!("expected crashed list");
        };
        assert_eq!(field(&nre_crashed[0], "detail"), "exit status: 101");

        // 5. No `running N tests` and no `test result:` + exit status IS still a crash.
        let early_exit = "  process didn't exit successfully: `/tmp/out/early_abort` (exit status: 101)\nexit=101\n";
        let ee = test_log(early_exit);
        assert_eq!(ee.get("crashed_targets"), Some(&n(1)));
        assert_eq!(ee.get("unaccounted"), Some(&n(0)));
        let Some(J::Arr(ee_crashed)) = ee.get("crashed") else {
            panic!("expected crashed list");
        };
        assert_eq!(field(&ee_crashed[0], "target"), "early_abort");
        assert_eq!(field(&ee_crashed[0], "detail"), "exit status: 101");
    }

    #[test]
    fn newest_test_pick_rule_prefers_confirmed_then_newest_mtime_then_path() {
        let mk = |path: &str, mtime: u128, raw: &str| {
            (
                mtime,
                object! {
                    "source": s(path),
                    "time": n((mtime / 1_000_000_000) as u64),
                    "value": test_log(raw),
                },
            )
        };
        let older_w5n = mk(
            "review/team-wave5/W5N-evidence/after2-desktop-studio-test.log",
            1_700_000_100_000_000_000,
            "test result: FAILED. 359 passed; 7 failed; 2 ignored; 0 measured;\nexit=101",
        );
        let newer_w5o = mk(
            "review/team-wave5/W5O-evidence/after-desktop-studio.log",
            1_700_000_200_000_000_000,
            "test result: FAILED. 354 passed; 16 failed; 2 ignored; 0 measured;\nEXIT=101",
        );
        let newer_empty = mk(
            "review/team-wave5/W5R-evidence/after-desktop-studio.log",
            1_700_000_900_000_000_000,
            "error: could not compile\nexit=101",
        );
        let newer_in_progress = mk(
            "review/team-wave5/W5R-evidence/live-desktop-studio.log",
            1_700_000_950_000_000_000,
            "test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured;",
        );
        let newer_zero_tests = mk(
            "review/team-wave5/W5R-evidence/doctest-only-desktop-studio.log",
            1_700_000_960_000_000_000,
            "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured;\nexit=0",
        );

        // Among confirmed logs, newer mtime wins; empty/zero-test/unconfirmed newer logs are ignored.
        let all = [
            older_w5n.clone(),
            newer_w5o.clone(),
            newer_empty.clone(),
            newer_in_progress.clone(),
            newer_zero_tests.clone(),
        ];
        let picked = pick_newest_test(&all).unwrap();
        assert_eq!(
            field(picked, "source"),
            "review/team-wave5/W5O-evidence/after-desktop-studio.log"
        );
        assert_eq!(picked.get("value").unwrap().get("passed"), Some(&n(354)));

        // When no confirmed log exists, fall back to the newest eligible unconfirmed log.
        let unconfirmed_only = [newer_empty.clone(), newer_in_progress.clone()];
        let fallback = pick_newest_test(&unconfirmed_only).unwrap();
        assert_eq!(
            field(fallback, "source"),
            "review/team-wave5/W5R-evidence/live-desktop-studio.log"
        );

        // Exact mtime tie breaks deterministically by lexicographically last source path.
        let tie_a = mk(
            "review/team-wave5/W5N-evidence/after-desktop-studio-test.log",
            1_700_000_300_000_000_000,
            "test result: FAILED. 355 passed; 12 failed; 2 ignored; 0 measured;\nexit=101",
        );
        let tie_b = mk(
            "review/team-wave5/W5N-evidence/after2-desktop-studio-test.log",
            1_700_000_300_000_000_000,
            "test result: FAILED. 359 passed; 7 failed; 2 ignored; 0 measured;\nexit=101",
        );
        let tied = [tie_b, tie_a];
        let tie_winner = pick_newest_test(&tied).unwrap();
        assert_eq!(
            field(tie_winner, "source"),
            "review/team-wave5/W5N-evidence/after2-desktop-studio-test.log"
        );

        // Crashed-only confirmed log (0 summaries, 1 crashed target) is still eligible.
        let crashed_only = mk(
            "review/team-wave5/W5R-evidence/crashed-desktop-studio.log",
            1_700_000_970_000_000_000,
            "running 4 tests\n  process didn't exit successfully: `live_material` (signal: 11, SIGSEGV)\nexit=101",
        );
        let crash_candidates = [newer_empty.clone(), crashed_only];
        let picked_crash = pick_newest_test(&crash_candidates).unwrap();
        assert_eq!(
            field(picked_crash, "source"),
            "review/team-wave5/W5R-evidence/crashed-desktop-studio.log"
        );
        assert_eq!(
            picked_crash.get("value").unwrap().get("crashed_targets"),
            Some(&n(1))
        );

        // Empty or unparseable candidates yield None.
        assert!(pick_newest_test(&[newer_empty, newer_zero_tests]).is_none());
    }

    #[test]
    fn review_selects_latest_desktop_studio_log_from_disk() {
        let dir = std::env::temp_dir().join(format!("bs-ui-review-{}", token().unwrap()));
        let w5n = dir.join("review/team-wave5/W5N-evidence");
        let w5o = dir.join("review/team-wave5/W5O-evidence");
        fs::create_dir_all(&w5n).unwrap();
        fs::create_dir_all(&w5o).unwrap();
        fs::write(dir.join("review/team-wave5/STATE.md"), "# Wave 5\n").unwrap();

        fs::write(
            w5n.join("before-desktop-studio-test.log"),
            "test result: FAILED. 337 passed; 28 failed; 2 ignored; 0 measured;\nexit=101\n",
        )
        .unwrap();
        // Ensure a strictly newer mtime on the second file across filesystems.
        thread::sleep(Duration::from_millis(30));
        fs::write(
            w5n.join("after2-desktop-studio-test.log"),
            "test result: FAILED. 359 passed; 7 failed; 2 ignored; 0 measured;\nexit=101\n",
        )
        .unwrap();
        fs::write(
            w5o.join("broken-desktop-studio.log"),
            "error: compilation failed\nexit=101\n",
        )
        .unwrap();

        let rev = review(&dir, &mut []);
        let latest = rev.get("latest_test").unwrap();
        assert_eq!(
            field(latest, "source"),
            "review/team-wave5/W5N-evidence/after2-desktop-studio-test.log"
        );
        assert!(matches!(latest.get("time"), Some(J::Num(_))));
        let val = latest.get("value").unwrap();
        assert_eq!(val.get("passed"), Some(&n(359)));
        assert_eq!(val.get("failed"), Some(&n(7)));
        assert_eq!(val.get("exit"), Some(&n(101)));

        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn source_cached_raw_invalidates_immediately_on_edit() {
        let dir = std::env::temp_dir().join(format!("bs-ui-cache-{}", token().unwrap()));
        fs::create_dir_all(&dir).unwrap();
        let path = dir.join("sample.txt");
        fs::write(&path, "first").unwrap();
        let a = source_cached_raw(&dir, &path, "test_cache", |raw| s(raw)).to_json();
        assert!(a.contains("\"value\":\"first\""), "{a}");
        fs::write(&path, "second_longer").unwrap();
        let b = source_cached_raw(&dir, &path, "test_cache", |raw| s(raw)).to_json();
        assert!(b.contains("\"value\":\"second_longer\""), "{b}");
        fs::remove_dir_all(&dir).unwrap();
    }
}
