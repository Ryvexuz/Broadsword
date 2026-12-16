use super::*;
use broadsword::json::parse;
use std::fs;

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
fn source(root: &Path, path: &Path, read: impl FnOnce(&str) -> J) -> J {
    let value = fs::read_to_string(path)
        .map(|v| read(&v))
        .unwrap_or(J::Null);
    object! {"source":s(relative(root,path)), "time":mtime(path),"value":value}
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

fn survey(line: &str) -> Option<J> {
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
    Some(
        object! {"passed":n(ok),"failed":n(failed),"classes":J::Arr(classes),
        "scope":s(scope.rsplit_once("Survey").map_or("",|(_,b)|b).trim_matches([' ',':']))},
    )
}
fn state(raw: &str) -> J {
    let mut lines = Vec::new();
    let mut measured = J::Null;
    for line in raw.lines().map(str::trim).filter(|l| !l.is_empty()) {
        if let Some(v) = survey(line) {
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

fn test_log(raw: &str) -> J {
    let mut passed = 0u64;
    let mut failed = 0u64;
    let mut ignored = 0u64;
    let mut cases = Vec::new();
    let mut summaries = 0u64;
    for line in raw.lines() {
        let trimmed = line.trim_end();
        if let Some(case) = trimmed
            .strip_prefix("test ")
            .and_then(|v| v.strip_suffix(" ... FAILED"))
        {
            cases.push(s(case));
        }
        if let Some(result) = trimmed.strip_prefix("test result: ") {
            let mut fields = result.split_whitespace();
            let Some("ok." | "FAILED.") = fields.next() else {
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
    object! {"passed":n(passed),"failed":n(failed),"ignored":n(ignored),"summaries":n(summaries),
    "cases":J::Arr(cases),"exit":exit.map(|v|J::Num(v.to_string())).unwrap_or(J::Null)}
}

/// Pick the newest usable desktop-studio Linux test log from evidence entries.
///
/// Selection rule:
/// 1. Eligible logs have a parsed `value` with `summaries > 0` and `passed + failed > 0`
///    (skipping empty, compile-failed, or unparseable logs).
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
            if summaries == 0 || passed.saturating_add(failed) == 0 {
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

fn review(root: &Path) -> J {
    let mut waves = Vec::new();
    let mut test_entries = Vec::new();
    let mut history = Vec::new();
    let mut python = Vec::new();
    for dir in entries(&root.join("review")) {
        let state_file = dir.join("STATE.md");
        if state_file.is_file() {
            waves.push(source(root, &state_file, state));
        }
        if dir.is_dir() {
            for job in entries(&dir)
                .into_iter()
                .filter(|p| p.to_string_lossy().ends_with("-evidence"))
            {
                for path in entries(&job) {
                    let name = path.file_name().unwrap().to_string_lossy();
                    if name.contains("desktop-studio") && name.ends_with(".log") {
                        test_entries.push((mtime_ns(&path), source(root, &path, test_log)));
                    }
                    if matches!(
                        name.as_ref(),
                        "clients-suite.txt"
                            | "scripts-suite.txt"
                            | "root-clients-suite.log"
                            | "root-scripts-suite.log"
                    ) {
                        python.push(source(root, &path, python_log));
                    }
                }
            }
            if state_file.is_file() {
                for suite in ["scripts-suite.log", "clients-suite.log"] {
                    let path = dir.join(suite);
                    if path.is_file() {
                        python.push(source(root, &path, python_log));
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
                    history.push(source(root, &path, |text| match parse(text) {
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
fn repo(root: &Path) -> J {
    object! {
        "upstream":git(root,&["rev-parse","--abbrev-ref","--symbolic-full-name","@{upstream}"]),
        "distance":git(root,&["rev-list","--left-right","--count","HEAD...@{upstream}"]),
        "commits":git(root,&["log","-24","--pretty=%h%x09%ct%x09%p%x09%s"]),
        "branches":git(root,&["for-each-ref","--sort=-committerdate","--format=%(refname:short)%09%(objectname:short)%09%(committerdate:unix)","refs/heads"]),
        "trees":git(root,&["worktree","list","--porcelain","-z"]),
        "time":n(now())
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
    let docs = object! {
        "nodes":source(root,&root.join("STATUS.md"),table),
        "plan":source(root,&root.join("DEVELOPMENT_PLAN.md"),|raw|object!{
            "checks":table(raw),
            "priorities":J::Arr(raw.lines().filter(|l|l.starts_with("- **")).map(s).collect())
        }),
        "decisions":source(root,&root.join("ROADMAP.md"),|raw|J::Arr(raw.split_once("## Open decisions").map_or("",|(_,t)|t).lines().skip(1).filter(|l|!l.is_empty()).map(s).collect())),
        "progress":source(root,&root.join("PROGRESS.md"),|raw|J::Arr(raw.split("\n## ").skip(1).take(8).map(|v|s(v.trim())).collect()))
    };
    object! {
        "time":n(now()),"root":s(root.display()),"home":s(home().display()),
        "docs":docs,"review":review(root),
        "usage":source(root,&root.join("review/usage-log.jsonl"),usage),
        "chores":source(root,&root.join("review/chore-log.md"),|raw|J::Arr(raw.rsplit("\n### ").take(8).map(|v|s(broadsword::scrub::redact_patterns(v.trim()))).collect())),
        "repos":object!{"Broadsword":repo(root),"Forge":repo(&root.join("projects/forge"))},
        "apps":artifacts::catalog(root),"other":artifacts::other_targets(root),"native":sdk::inventory(root)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn wave_classes_are_measured_and_balanced() {
        let line="22:45 W5N desktop-studio tests. Survey (measured, W5K tree, forge 8108fb8e): desktop-studio 342 ok / 28 failed on Linux; classes = 21 unstaged native SDK (ffmpeg/OCIO/lldb), 4 OffScreen/Win32, 3 package-game .exe name. W5M done.";
        let wave = state(&format!("# Wave\n{line}\nLater entry"));
        let v = wave.get("survey").unwrap();
        assert_eq!(v.get("passed"), Some(&n(342)));
        assert_eq!(v.get("failed"), Some(&n(28)));
        assert!(
            matches!(v.get("classes"),Some(J::Arr(a)) if a.len()==3 && field(&a[2],"label")=="package-game .exe name")
        );
        assert!(survey(&line.replace("28 failed", "29 failed")).is_none());
        assert!(survey("desktop-studio planned").is_none());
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
    fn cargo_test_log_parses_real_multi_target_and_rejects_malformed() {
        let real = concat!(
            "running 31 tests\r\n",
            "test smoke_session_covers_all_9_studios_zero_copy_win32 ... FAILED\r\n",
            "test win32_window_records_explicit_presenter_mode ... FAILED\r\n",
            "test result: FAILED. 29 passed; 2 failed; 1 ignored; 0 measured; 0 filtered out; finished in 30.28s\r\n",
            "error: test failed, to rerun pass `-p desktop-studio --test live_material`\r\n",
            "  process didn't exit successfully: `live_material` (signal: 11, SIGSEGV)\r\n",
            "test result: ok. 330 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 12.10s\r\n",
            "   Doc-tests desktop_studio\r\n",
            "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\r\n",
            "error: 2 targets failed:\r\n",
            "exit=101  \r\n"
        );
        let parsed = test_log(real);
        assert_eq!(parsed.get("passed"), Some(&n(359)));
        assert_eq!(parsed.get("failed"), Some(&n(2)));
        assert_eq!(parsed.get("ignored"), Some(&n(2)));
        assert_eq!(parsed.get("summaries"), Some(&n(3)));
        assert_eq!(parsed.get("exit"), Some(&n(101)));
        assert_eq!(
            parsed.get("cases"),
            Some(&J::Arr(vec![
                s("smoke_session_covers_all_9_studios_zero_copy_win32"),
                s("win32_window_records_explicit_presenter_mode"),
            ]))
        );

        assert_eq!(test_log("test result: bogus"), J::Null);
        assert_eq!(test_log("test result: ok. nope passed;"), J::Null);
        let empty = test_log("error: could not compile `desktop-studio`\nexit=101");
        assert_eq!(empty.get("summaries"), Some(&n(0)));
        assert_eq!(empty.get("exit"), Some(&n(101)));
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

        let rev = review(&dir);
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
}
