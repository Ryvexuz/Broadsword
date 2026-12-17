"""Read-only test failure indexer (test.failure_summary) for the PPM pilot."""
from __future__ import annotations

from collections import deque
from collections.abc import Mapping, Sequence
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys
from typing import Any

try:
    from ..verify_swarm import _PY_SUMMARY_RE, _RUST_SUMMARY_RE, parse_test_counts
except ImportError:
    _scripts_dir = str(Path(__file__).resolve().parents[1])
    if _scripts_dir not in sys.path:
        sys.path.insert(0, _scripts_dir)
    from verify_swarm import _PY_SUMMARY_RE, _RUST_SUMMARY_RE, parse_test_counts
from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header

PROCEDURE_NAME = "test.failure_summary"
PROCEDURE_VERSION = "1.0.0"

_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_ACTIONS_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ?")
_TRUNCATION_BANNER_RE = re.compile(
    r"^\[tool result truncated: only the last \d+ of \d+ characters are shown\]$"
)
_ACTIONS_EXIT_RE = re.compile(r"^##\[error\]Process completed with exit code (\d+)\.?$")

_CARGO_COMPILING_RE = re.compile(r"^\s*Compiling\s+([A-Za-z0-9_-]+)\s+v")
_CARGO_HEADING_RE = re.compile(
    r"^\s*(?:Running\s+(?:(unittests|bin)\s+)?(\S+)(?:\s+\(([^)]+)\))?|Doc-tests\s+(\S+))\s*$"
)
_RUST_RUNNING_RE = re.compile(r"^running (\d+) tests?$")
_RUST_OUTCOME_RE = re.compile(r"^test (.+?) \.\.\. (ok|FAILED|ignored(?:, .*)?|bench:.*)$")
_RUST_STDOUT_HEAD_RE = re.compile(r"^---- (.+?) stdout ----$")
_RUST_COMPILE_ERR_RE = re.compile(
    r"^(?:error\[(?P<code>E\d+)\]:\s*(?P<msg>.*)|error:\s+(?P<cargo>could not compile `[^`]+`.*|aborting due to \d+ previous error.*))$"
)
_CARGO_COULD_NOT_COMPILE_RE = re.compile(r"^error:\s+could not compile `([^`]+)`")
_RUST_CRASH_RE = re.compile(
    r"^\s*process didn't exit successfully:\s*`?([^`(]+?)`?\s*\(([^)]*(?:signal[: ]+\d+|SIG[A-Z0-9]+|STATUS_[A-Z0-9_]+|0xc000[0-9a-f]+)[^)]*)\)",
    re.IGNORECASE,
)
_RUST_EXPLICIT_SKIP_RE = re.compile(r"^SKIPPED\s+(.+)$")

_PY_RAN_LINE_RE = re.compile(r"^Ran (\d+) tests?(?:\s+in\s+(.*))?$")
_PY_STATUS_LINE_RE = re.compile(r"^(OK|FAILED)(?:\s*\(([^)\n]*)\))?\s*$")
_PY_MALFORMED_STATUS_RE = re.compile(r"^(OK|FAILED)\s*\([^)]*$")
_PY_FAILURE_HEAD_RE = re.compile(r"^(FAIL|ERROR):\s+(\S+)\s+\(([^)]+)\)\s*$")
_PY_SEP_LINE = "=" * 70
_PY_DASH_LINE = "-" * 70

_ATTEMPT_MARKER_RE = re.compile(
    r"^(?:##\[group\]Run\s+|===\s*attempt\s+|run_attempt\s*[:=]\s*)(.+)$",
    re.IGNORECASE,
)

_BS_CARGO_PHASE_CMD_RE = re.compile(r"^\[(compile|run|locked)\]\s+\$\s+(.+)$")
_BS_CARGO_PHASE_EXIT_RE = re.compile(
    r"^(compile|run|locked)\s+exit\s+(\d+)\s+in\s+([0-9.]+)s"
    r"(?:\s+\|\s+wait\s+([0-9.]+)s\s+hold\s+([0-9.]+)s)?$"
)
_BS_CARGO_PHASE_FAIL_RE = re.compile(r"^(compile|run|locked):\s+(.+)$")
_BS_CARGO_SUMMARY_FAIL_RE = re.compile(r"^(compile|run|locked)\s+failed\s+\|")


def normalize_lines(text: str) -> list[str]:
    """Strip BOM, CR, ANSI escapes, and GitHub Actions line timestamps."""
    cleaned = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "")
    return [_ACTIONS_TS_RE.sub("", _ANSI_RE.sub("", line)) for line in cleaned.splitlines()]


def input_digest(lines: Sequence[str]) -> str:
    """Deterministic SHA-256 digest of normalized UTF-8 log content."""
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _normalize_suite_name(name: str) -> str:
    return name.strip().replace("\\", "/")


def _crate_from_artifact(artifact: str | None, fallback_crates: list[str]) -> str | None:
    if artifact:
        norm = artifact.replace("\\", "/")
        match = re.search(r"/build/([^/]+)/[0-9a-f]{8,}/out/", norm)
        if match:
            return match.group(1)
        stem = Path(norm).name
        if stem.endswith(".exe"):
            stem = stem[:-4]
        stem = re.sub(r"-[0-9a-f]{8,}$", "", stem)
        if stem in fallback_crates:
            return stem
    if len(fallback_crates) == 1:
        return fallback_crates[0]
    return None


def _parse_rust(
    lines: list[str],
    lane: str | None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[str],
    dict[str, set[str]],
]:
    """Parse Rust Cargo/libtest suites, failures, skip notices, and anomalies."""
    anomalies: list[str] = []
    suites: list[dict[str, Any]] = []
    skip_notices: list[dict[str, Any]] = []
    failures_by_key: dict[tuple[str | None, str], dict[str, Any]] = {}
    compile_errors: list[dict[str, Any]] = []
    outcome_states_by_test: dict[str, set[str]] = {}

    compiled_crates: list[str] = []
    pending_headings: deque[dict[str, Any]] = deque()
    active: dict[str, Any] | None = None
    in_failures_list = False
    failures_section_seen = 0

    def record_failure(
        test_id: str,
        *,
        kind: str,
        crate: str | None,
        suite: str | None,
        line_no: int,
        heading: str,
    ) -> None:
        key = (suite, test_id)
        item = failures_by_key.get(key)
        if item is None:
            item = {
                "id": test_id,
                "kind": kind,
                "crate": crate,
                "suite": suite,
                "lane": lane,
                "line": line_no,
                "evidence_lines": [line_no],
                "heading": heading,
            }
            failures_by_key[key] = item
        else:
            if line_no not in item["evidence_lines"]:
                item["evidence_lines"].append(line_no)
                item["evidence_lines"].sort()
            if line_no < item["line"]:
                item["line"] = line_no

    for lineno, line in enumerate(lines, 1):
        comp_m = _CARGO_COMPILING_RE.match(line)
        if comp_m:
            cname = comp_m.group(1)
            if cname not in compiled_crates:
                compiled_crates.append(cname)

        head_m = _CARGO_HEADING_RE.match(line)
        if head_m:
            if head_m.group(4):
                crate = head_m.group(4)
                suite_name = f"Doc-tests {crate}"
            else:
                prefix = f"{head_m.group(1)} " if head_m.group(1) else ""
                suite_name = _normalize_suite_name(prefix + head_m.group(2))
                crate = _crate_from_artifact(head_m.group(3), compiled_crates)
            # Queue the heading without closing an active suite: Cargo can flush
            # the next Running heading on stderr before libtest flushes test result:.
            pending_headings.append({"line": lineno, "suite": suite_name, "crate": crate})
            continue

        run_m = _RUST_RUNNING_RE.match(line)
        if run_m:
            if active is not None:
                active["complete"] = False
                active["status"] = "incomplete"
                suites.append(active)
                anomalies.append(f"unclosed_rust_suite:{active['suite']}")
            heading = pending_headings.popleft() if pending_headings else None
            suite_name = heading["suite"] if heading else f"rust-suite#{len(suites) + 1}"
            crate = heading["crate"] if heading else (compiled_crates[0] if len(compiled_crates) == 1 else None)
            active = {
                "runner": "rust",
                "crate": crate,
                "suite": suite_name,
                "declared": int(run_m.group(1)),
                "passed": None,
                "failed": None,
                "ignored": None,
                "measured": None,
                "filtered": None,
                "status": "incomplete",
                "complete": False,
                "heading_line": heading["line"] if heading else None,
                "running_line": lineno,
                "result_line": None,
                "observed_ok": 0,
                "observed_failed": 0,
                "observed_ignored": 0,
                "observed_bench": 0,
                "skip_notices": [],
            }
            in_failures_list = False
            failures_section_seen = 0
            continue

        skip_m = _RUST_EXPLICIT_SKIP_RE.match(line)
        if skip_m:
            notice = {"line": lineno, "suite": active["suite"] if active else None, "text": line.strip()}
            skip_notices.append(notice)
            if active is not None:
                active["skip_notices"].append({"line": lineno, "text": line.strip()})
            continue

        if active is not None:
            if line == "failures:":
                failures_section_seen += 1
                in_failures_list = failures_section_seen >= 2
                continue

            stdout_m = _RUST_STDOUT_HEAD_RE.match(line)
            if stdout_m:
                in_failures_list = False
                tid = stdout_m.group(1).strip()
                record_failure(
                    tid,
                    kind="rust_test",
                    crate=active["crate"],
                    suite=active["suite"],
                    line_no=lineno,
                    heading=line.strip(),
                )
                continue

            if in_failures_list and line.startswith("    ") and line.strip():
                tid = line.strip()
                record_failure(
                    tid,
                    kind="rust_test",
                    crate=active["crate"],
                    suite=active["suite"],
                    line_no=lineno,
                    heading=f"failures: {tid}",
                )
                continue

            if in_failures_list and not line.strip():
                in_failures_list = False

            out_m = _RUST_OUTCOME_RE.match(line)
            if out_m:
                tid, status_tok = out_m.group(1).strip(), out_m.group(2)
                if status_tok == "ok":
                    active["observed_ok"] += 1
                    outcome_states_by_test.setdefault(f"{active['suite']}::{tid}", set()).add("ok")
                elif status_tok == "FAILED":
                    active["observed_failed"] += 1
                    outcome_states_by_test.setdefault(f"{active['suite']}::{tid}", set()).add("FAILED")
                    record_failure(
                        tid,
                        kind="rust_test",
                        crate=active["crate"],
                        suite=active["suite"],
                        line_no=lineno,
                        heading=line.strip(),
                    )
                elif status_tok.startswith("ignored"):
                    active["observed_ignored"] += 1
                elif status_tok.startswith("bench:"):
                    active["observed_bench"] += 1
                continue

        if line.startswith("test result:"):
            res_m = _RUST_SUMMARY_RE.match(line)
            if not res_m:
                anomalies.append(f"malformed_rust_summary:L{lineno}")
                continue
            if active is None:
                anomalies.append(f"orphan_rust_summary:L{lineno}")
                continue
            passed = int(res_m["passed"])
            failed = int(res_m["failed"])
            ignored = int(res_m["ignored"])
            measured = int(res_m["measured"])
            filtered = int(res_m["filtered"])
            status = res_m["status"]
            active.update(
                passed=passed,
                failed=failed,
                ignored=ignored,
                measured=measured,
                filtered=filtered,
                status=status,
                complete=True,
                result_line=lineno,
            )
            if active["declared"] != passed + failed + ignored + measured:
                anomalies.append(f"rust_declared_mismatch:{active['suite']}")
            observed_total = (
                active["observed_ok"]
                + active["observed_failed"]
                + active["observed_ignored"]
                + active["observed_bench"]
            )
            if observed_total > 0 or active["declared"] > 0:
                if (
                    active["observed_ok"] != passed
                    or active["observed_failed"] != failed
                    or active["observed_ignored"] != ignored
                    or active["observed_bench"] != measured
                ):
                    anomalies.append(f"rust_outcome_summary_mismatch:{active['suite']}")
            if (status == "FAILED" and failed == 0) or (status == "ok" and failed > 0):
                anomalies.append(f"rust_status_count_mismatch:{active['suite']}")
            suites.append(active)
            active = None
            in_failures_list = False
            failures_section_seen = 0
            continue

        crash_m = _RUST_CRASH_RE.match(line)
        if crash_m:
            binary_path = crash_m.group(1).strip()
            crash_reason = crash_m.group(2).strip()
            crash_suite = active["suite"] if active is not None else None
            crash_crate = (
                active["crate"]
                if active is not None
                else _crate_from_artifact(binary_path, compiled_crates)
            )
            record_failure(
                f"process_crash({crash_reason})",
                kind="crash",
                crate=crash_crate,
                suite=crash_suite,
                line_no=lineno,
                heading=line.strip(),
            )
            if active is not None:
                active["complete"] = False
                active["status"] = "crashed"
                suites.append(active)
                anomalies.append(f"crashed_rust_suite:{active['suite']}")
                active = None
                in_failures_list = False
                failures_section_seen = 0
            continue

        # Compiler errors only outside an active libtest execution block, so
        # error lines printed by unit tests exercising error paths are ignored.
        if active is None:
            ce_m = _RUST_COMPILE_ERR_RE.match(line)
            if ce_m:
                code = ce_m.group("code")
                single_crate = compiled_crates[0] if len(compiled_crates) == 1 else None
                could_not_m = _CARGO_COULD_NOT_COMPILE_RE.match(line)
                failed_crate = could_not_m.group(1) if could_not_m else single_crate
                if code:
                    compile_errors.append({
                        "id": f"error[{code}]",
                        "kind": "compile_error",
                        "crate": single_crate,
                        "suite": None,
                        "lane": lane,
                        "line": lineno,
                        "evidence_lines": [lineno],
                        "heading": line.strip(),
                    })
                elif compile_errors:
                    if failed_crate:
                        for ce in compile_errors:
                            if ce["crate"] is None:
                                ce["crate"] = failed_crate
                    if lineno not in compile_errors[-1]["evidence_lines"]:
                        compile_errors[-1]["evidence_lines"].append(lineno)
                else:
                    compile_errors.append({
                        "id": "compile_error",
                        "kind": "compile_error",
                        "crate": failed_crate,
                        "suite": None,
                        "lane": lane,
                        "line": lineno,
                        "evidence_lines": [lineno],
                        "heading": line.strip(),
                    })

    if active is not None:
        active["complete"] = False
        active["status"] = "incomplete"
        suites.append(active)
        anomalies.append(f"unclosed_rust_suite:{active['suite']}")

    for leftover in pending_headings:
        anomalies.append(f"unmatched_cargo_heading:{leftover['suite']}")

    # Detect duplicate Rust suite names within a single-attempt log.
    seen_suites: set[str] = set()
    for s in suites:
        if s["suite"] in seen_suites:
            anomalies.append(f"duplicate_rust_suite:{s['suite']}")
        seen_suites.add(s["suite"])

    # Clean internal counters before returning public suite records.
    public_suites = []
    for s in suites:
        public_suites.append({
            k: v for k, v in s.items()
            if not k.startswith("observed_")
        })

    failures = sorted(
        [*failures_by_key.values(), *compile_errors],
        key=lambda f: (f["line"], f["id"]),
    )
    return public_suites, failures, skip_notices, anomalies, outcome_states_by_test


def _parse_python(
    lines: list[str],
    normalized_text: str,
    lane: str | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Parse Python unittest headings, summaries, and damaged-report anomalies."""
    anomalies: list[str] = []
    failures: list[dict[str, Any]] = []
    suites: list[dict[str, Any]] = []

    for lineno, line in enumerate(lines, 1):
        fm = _PY_FAILURE_HEAD_RE.match(line)
        if fm:
            # Verify standard unittest block framing (`=`*70 above or `-`*70 below)
            # so stray `ERROR: ... (...)` text inside test stdout is not misindexed.
            prev_is_sep = lineno >= 2 and lines[lineno - 2] == _PY_SEP_LINE
            next_is_dash = lineno < len(lines) and lines[lineno] == _PY_DASH_LINE
            if prev_is_sep or next_is_dash:
                kind = "error" if fm.group(1) == "ERROR" else "fail"
                test_id = f"{fm.group(2)} ({fm.group(3)})"
                suite_name = fm.group(3).split(".", 1)[0]
                failures.append({
                    "id": test_id,
                    "kind": kind,
                    "crate": None,
                    "suite": suite_name,
                    "lane": lane,
                    "line": lineno,
                    "evidence_lines": [lineno],
                    "heading": line.strip(),
                })

    # Match complete Python summaries via verify_swarm._PY_SUMMARY_RE and map line numbers.
    matched_ran_lines: set[int] = set()
    matched_status_lines: set[int] = set()
    for match in _PY_SUMMARY_RE.finditer(normalized_text):
        ran_line = normalized_text[:match.start()].count("\n") + 1
        res_line = normalized_text[:match.end()].count("\n") + 1
        matched_ran_lines.add(ran_line)
        matched_status_lines.add(res_line)
        ran_count = int(match["count"])
        status = match["status"]
        details_raw = match["details"] or ""
        outcomes = {k.strip(): int(n) for k, n in re.findall(r"([\w ]+)=(\d+)", details_raw)}
        failed_parts = sum(outcomes.get(k, 0) for k in ("failures", "errors", "unexpected successes"))
        diag_expected = outcomes.get("failures", 0) + outcomes.get("errors", 0)
        skipped = outcomes.get("skipped", 0)
        ignored = outcomes.get("expected failures", 0)
        passed = max(0, ran_count - failed_parts - skipped - ignored)

        # Validate details syntax and math consistency.
        if details_raw:
            tokens = [tok.strip() for tok in details_raw.split(",") if tok.strip()]
            if any(not re.fullmatch(r"[\w ]+=\d+", tok) for tok in tokens):
                anomalies.append(f"malformed_python_details:L{res_line}")
        if skipped + ignored > ran_count:
            anomalies.append(f"python_counts_exceed_ran:L{res_line}")
        if status == "OK" and failed_parts > 0:
            anomalies.append(f"python_ok_with_failures:L{res_line}")
        if status == "FAILED" and failed_parts == 0:
            anomalies.append(f"python_failed_with_zero_counts:L{res_line}")
        if ran_count == 0:
            anomalies.append(f"python_zero_tests:L{ran_line}")

        suites.append({
            "runner": "python",
            "crate": None,
            "suite": lane or "python-unittest",
            "declared": ran_count,
            "passed": passed,
            "failed": failed_parts,
            "ignored": ignored,
            "skipped": skipped,
            "status": status,
            "complete": True,
            "ran_line": ran_line,
            "result_line": res_line,
            "_diag_expected": diag_expected,
        })

    # Detect orphaned/damaged Ran or OK/FAILED lines that did not form a complete summary.
    for lineno, line in enumerate(lines, 1):
        if _PY_RAN_LINE_RE.match(line) and lineno not in matched_ran_lines:
            anomalies.append(f"python_incomplete_summary:L{lineno}")
        elif _PY_MALFORMED_STATUS_RE.match(line):
            anomalies.append(f"malformed_python_status:L{lineno}")
        elif _PY_STATUS_LINE_RE.match(line) and lineno not in matched_status_lines:
            anomalies.append(f"python_orphan_status:L{lineno}")

    if len(suites) > 1:
        anomalies.append(f"duplicate_python_summary:{len(suites)}")

    total_diag_expected = sum(s.pop("_diag_expected") for s in suites)
    if suites:
        if len(failures) != total_diag_expected:
            anomalies.append(f"python_headings_vs_summary_mismatch:{len(failures)}!={total_diag_expected}")
    elif failures:
        anomalies.append("python_failures_without_summary")

    return suites, failures, anomalies


def _detect_duplicate_or_mixed_attempts(
    lines: list[str],
    rust_suites: list[dict[str, Any]],
    py_suites: list[dict[str, Any]],
    outcome_states: dict[str, set[str]],
    anomalies: list[str],
    lane: str | None,
) -> list[str]:
    found: list[str] = []
    if any(a.startswith("duplicate_rust_suite:") or a.startswith("duplicate_python_summary:") for a in anomalies):
        found.append("duplicate_suite_or_summary")
    for test_key, states in outcome_states.items():
        if "ok" in states and "FAILED" in states:
            found.append(f"conflicting_test_outcomes:{test_key}")
    if rust_suites and py_suites and lane is not None:
        found.append(f"mixed_runners_in_single_lane:{lane}")
    attempt_values: set[str] = set()
    run_group_counts: dict[str, int] = {}
    test_run_groups: set[str] = set()
    test_lines: set[int] = set()
    for s in rust_suites:
        for key in ("running_line", "result_line"):
            if s.get(key) is not None:
                test_lines.add(int(s[key]))
    for s in py_suites:
        for key in ("ran_line", "result_line"):
            if s.get(key) is not None:
                test_lines.add(int(s[key]))

    current_run_group: str | None = None
    for lineno, line in enumerate(lines, 1):
        m = _ATTEMPT_MARKER_RE.match(line)
        if m:
            if line.startswith("##[group]Run "):
                cmd = m.group(1).strip()
                current_run_group = cmd
                run_group_counts[cmd] = run_group_counts.get(cmd, 0) + 1
            else:
                attempt_values.add(m.group(1).strip())
        if lineno in test_lines and current_run_group is not None:
            test_run_groups.add(current_run_group)

    repeated_test_run_group = any(run_group_counts.get(g, 0) > 1 for g in test_run_groups)
    if repeated_test_run_group or len(attempt_values) > 1:
        found.append("mixed_attempt_markers")
    return found


def _is_bs_cargo_receipt_dict(obj: Any) -> bool:
    if not isinstance(obj, Mapping):
        return False
    counts = obj.get("counts")
    if not isinstance(obj.get("ok"), bool) or not isinstance(counts, Mapping):
        return False
    ec = counts.get("exit_code")
    if isinstance(ec, bool) or not isinstance(ec, int):
        return False
    log_path = obj.get("log_path")
    return isinstance(log_path, str) and bool(log_path.strip())


def _load_bs_cargo_receipt(receipt: Mapping[str, Any] | Location) -> dict[str, Any]:
    """Load and validate a bs_cargo ChoreResult dict, JSON string, or JSON file path."""
    obj: Any
    if isinstance(receipt, Mapping):
        obj = dict(receipt)
    elif isinstance(receipt, (str, Path)):
        if isinstance(receipt, str) and receipt.lstrip().startswith("{"):
            obj = json.loads(receipt)
        else:
            raw = _read_text(receipt)
            obj = json.loads(raw)
    else:
        raise TypeError(f"unsupported bs_cargo receipt type: {type(receipt).__name__}")
    if not _is_bs_cargo_receipt_dict(obj):
        raise ValueError("invalid bs_cargo receipt: expected JSON object with ok, counts.exit_code, and log_path")
    return dict(obj)


def _maybe_parse_receipt_text(raw_text: str) -> dict[str, Any] | None:
    stripped = raw_text.lstrip()
    if not stripped.startswith("{"):
        return None
    try:
        obj = json.loads(stripped)
    except ValueError:
        return None
    return dict(obj) if _is_bs_cargo_receipt_dict(obj) else None


def _command_is_no_run(command: str | None) -> bool:
    if not command:
        return False
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()
    if not tokens:
        return False
    if "--" in tokens:
        tokens = tokens[: tokens.index("--")]
    if "--no-run" in tokens:
        return True
    if len(tokens) >= 2 and Path(tokens[0].replace("\\", "/")).name.lower() in ("cargo", "cargo.exe"):
        if tokens[1] in ("build", "check", "clippy"):
            return True
    return False


def _receipt_source_path(receipt: Mapping[str, Any] | Location) -> Location | None:
    if isinstance(receipt, Path):
        return receipt
    if isinstance(receipt, str) and not receipt.lstrip().startswith("{"):
        return receipt
    return None


def _resolve_receipt_log_path(log_path: str, receipt_source: Location | None = None) -> Path:
    p = Path(log_path)
    if (
        not p.is_absolute()
        and receipt_source is not None
        and str(receipt_source) != "-"
    ):
        candidate = Path(receipt_source).parent / p
        if candidate.exists():
            return candidate
    return p


def _paths_match(actual: Location, expected: Path) -> bool:
    if str(actual) == "-":
        return False
    a = Path(actual).expanduser()
    e = expected.expanduser()
    try:
        if a.exists() and e.exists():
            return os.path.samefile(a, e)
    except OSError:
        pass
    return os.path.normcase(str(a.resolve(strict=False))) == os.path.normcase(str(e.resolve(strict=False)))


def _parse_bs_cargo_phases(
    lines: list[str],
    receipt: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], str | None, bool, list[str], int | None, int | None]:
    """Extract bs_cargo compile (--no-run) vs run/locked phase evidence from log + receipt key_lines."""
    phases: list[dict[str, Any]] = []
    by_name: dict[str, dict[str, Any]] = {}
    phase_anomalies: list[str] = []
    log_phase_exits: list[tuple[str, int]] = []
    log_exit_by_phase: dict[str, int] = {}
    kl_phase_exits: list[tuple[str, int]] = []
    kl_exit_by_phase: dict[str, int] = {}
    log_has_phase_lines = False
    kl_has_phase_lines = False

    def ensure_phase(name: str) -> dict[str, Any]:
        entry = by_name.get(name)
        if entry is None:
            entry = {
                "name": name,
                "command": None,
                "no_run": name == "compile",
                "exit_code": None,
                "wall_s": None,
                "wait_s": None,
                "hold_s": None,
                "diagnostic": None,
                "start_line": None,
                "end_line": None,
            }
            phases.append(entry)
            by_name[name] = entry
        return entry

    for lineno, line in enumerate(lines, 1):
        cmd_m = _BS_CARGO_PHASE_CMD_RE.match(line)
        if cmd_m:
            log_has_phase_lines = True
            name, cmd = cmd_m.group(1), cmd_m.group(2).strip()
            entry = ensure_phase(name)
            entry["command"] = cmd
            entry["no_run"] = name == "compile" or _command_is_no_run(cmd)
            if entry["start_line"] is None:
                entry["start_line"] = lineno
            continue
        exit_m = _BS_CARGO_PHASE_EXIT_RE.match(line)
        if exit_m:
            log_has_phase_lines = True
            name = exit_m.group(1)
            code = int(exit_m.group(2))
            if name in log_exit_by_phase and log_exit_by_phase[name] != code:
                phase_anomalies.append(
                    f"receipt_log_phase_exit_conflict:{name}:{log_exit_by_phase[name]}!={code}"
                )
            log_exit_by_phase[name] = code
            log_phase_exits.append((name, code))
            entry = ensure_phase(name)
            entry["exit_code"] = code
            entry["wall_s"] = float(exit_m.group(3))
            if exit_m.group(4) is not None:
                entry["wait_s"] = float(exit_m.group(4))
            if exit_m.group(5) is not None:
                entry["hold_s"] = float(exit_m.group(5))
            entry["end_line"] = lineno
            continue
        fail_m = _BS_CARGO_PHASE_FAIL_RE.match(line)
        if fail_m:
            name = fail_m.group(1)
            entry = by_name.get(name)
            if entry is not None and entry["diagnostic"] is None:
                entry["diagnostic"] = fail_m.group(2).strip()

    key_lines = receipt.get("key_lines")
    if isinstance(key_lines, Sequence) and not isinstance(key_lines, (str, bytes)):
        for kl in key_lines:
            if not isinstance(kl, str):
                continue
            exit_m = _BS_CARGO_PHASE_EXIT_RE.match(kl)
            if exit_m:
                kl_has_phase_lines = True
                name = exit_m.group(1)
                kl_code = int(exit_m.group(2))
                if name in kl_exit_by_phase and kl_exit_by_phase[name] != kl_code:
                    phase_anomalies.append(
                        f"receipt_key_lines_exit_conflict:{name}:{kl_exit_by_phase[name]}!={kl_code}"
                    )
                kl_exit_by_phase[name] = kl_code
                kl_phase_exits.append((name, kl_code))
                if name in log_exit_by_phase and log_exit_by_phase[name] != kl_code:
                    phase_anomalies.append(
                        f"receipt_key_lines_exit_mismatch:{name}:{log_exit_by_phase[name]}!={kl_code}"
                    )
                entry = ensure_phase(name)
                if entry["exit_code"] is None:
                    entry["exit_code"] = kl_code
                if entry["wall_s"] is None:
                    entry["wall_s"] = float(exit_m.group(3))
                if entry["wait_s"] is None and exit_m.group(4) is not None:
                    entry["wait_s"] = float(exit_m.group(4))
                if entry["hold_s"] is None and exit_m.group(5) is not None:
                    entry["hold_s"] = float(exit_m.group(5))
                continue
            fail_m = _BS_CARGO_PHASE_FAIL_RE.match(kl)
            if fail_m:
                kl_has_phase_lines = True
                name = fail_m.group(1)
                entry = ensure_phase(name)
                if entry["diagnostic"] is None:
                    entry["diagnostic"] = fail_m.group(2).strip()

    if (kl_has_phase_lines and not log_has_phase_lines) or (kl_phase_exits and not log_phase_exits):
        phase_anomalies.append("receipt_log_missing_phase_lines")

    failed_phase: str | None = None
    for p in phases:
        if p["exit_code"] is not None and p["exit_code"] != 0:
            failed_phase = p["name"]
            break
    if failed_phase is None:
        for name, kl_code in kl_phase_exits:
            if kl_code != 0:
                failed_phase = name
                break
    summary_str = receipt.get("summary")
    if failed_phase is None and isinstance(summary_str, str):
        sm = _BS_CARGO_SUMMARY_FAIL_RE.match(summary_str)
        if sm:
            failed_phase = sm.group(1)

    ran_tests = any(p["name"] == "run" for p in phases) or any(
        p["name"] == "locked" and not p["no_run"] for p in phases
    )
    summary_non_test = isinstance(summary_str, str) and any(
        tag in summary_str for tag in ("cargo-build", "cargo-check", "cargo-clippy")
    )
    compile_only = failed_phase is None and (
        summary_non_test
        or (bool(phases) and not ran_tests and all(p["no_run"] for p in phases))
    )
    last_log_phase_exit = log_phase_exits[-1][1] if log_phase_exits else None
    last_kl_phase_exit = kl_phase_exits[-1][1] if kl_phase_exits else None
    return phases, failed_phase, compile_only, phase_anomalies, last_log_phase_exit, last_kl_phase_exit


def summarize_test_output(
    text: str,
    *,
    exit_status: int | None = None,
    expected_suites: Sequence[str] | None = None,
    truncated: bool = False,
    cargo_receipt: Mapping[str, Any] | Location | None = None,
    log_path: Location | None = None,
    job: str | None = None,
    lane: str | None = None,
    project: str | None = None,
    revision: str | None = None,
    run_id: str | None = None,
    attempt: int | None = None,
    previous_failures: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Analyze CI/test output text and return a structured test.failure_summary record."""
    lines = normalize_lines(text)
    normalized_text = "\n".join(lines)
    digest = input_digest(lines)

    receipt_data: dict[str, Any] | None = None
    receipt_anomalies: list[str] = []
    receipt_contradictions: list[str] = []
    resolved_exit_status = exit_status
    if cargo_receipt is not None:
        receipt_source = _receipt_source_path(cargo_receipt)
        raw_receipt = _load_bs_cargo_receipt(cargo_receipt)
        receipt_counts = raw_receipt["counts"]
        receipt_exit = int(receipt_counts["exit_code"])
        receipt_ok = bool(raw_receipt["ok"])
        receipt_phases_count = receipt_counts.get("phases")
        if isinstance(receipt_phases_count, bool) or not isinstance(receipt_phases_count, int):
            receipt_phases_count = None
        if resolved_exit_status is None:
            resolved_exit_status = receipt_exit
        elif resolved_exit_status != receipt_exit:
            receipt_contradictions.append(f"receipt_exit_status_mismatch:{resolved_exit_status}!={receipt_exit}")
        if (receipt_ok and receipt_exit != 0) or (not receipt_ok and receipt_exit == 0):
            receipt_contradictions.append("receipt_ok_exit_mismatch")
        (
            phases,
            failed_phase,
            compile_only,
            phase_anomalies,
            last_log_phase_exit,
            last_kl_phase_exit,
        ) = _parse_bs_cargo_phases(lines, raw_receipt)
        receipt_contradictions.extend(phase_anomalies)
        if receipt_phases_count is not None and len(phases) != receipt_phases_count:
            receipt_contradictions.append(f"receipt_phase_count_mismatch:{len(phases)}!={receipt_phases_count}")
        if failed_phase is not None and (receipt_ok or receipt_exit == 0):
            receipt_contradictions.append(f"receipt_failed_phase_contradiction:{failed_phase}")
        if last_log_phase_exit is not None and last_log_phase_exit != receipt_exit:
            receipt_contradictions.append(
                f"receipt_last_phase_exit_mismatch:{last_log_phase_exit}!={receipt_exit}"
            )
        elif (
            last_log_phase_exit is None
            and last_kl_phase_exit is not None
            and last_kl_phase_exit != receipt_exit
        ):
            receipt_contradictions.append(
                f"receipt_last_phase_exit_mismatch:{last_kl_phase_exit}!={receipt_exit}"
            )
        if log_path is not None:
            expected_log_path = _resolve_receipt_log_path(raw_receipt["log_path"], receipt_source)
            if not _paths_match(log_path, expected_log_path):
                receipt_contradictions.append("receipt_log_path_mismatch")
        receipt_anomalies.extend(receipt_contradictions)
        if compile_only:
            receipt_anomalies.append("compile_only_no_run")
        receipt_data = {
            "ok": receipt_ok,
            "summary": raw_receipt.get("summary"),
            "exit_code": receipt_exit,
            "phases_count": receipt_phases_count,
            "wall_s": raw_receipt.get("wall_s"),
            "log_path": raw_receipt.get("log_path"),
            "failed_phase": failed_phase,
            "compile_only": compile_only,
            "phases": phases,
        }

    banner_truncated = any(_TRUNCATION_BANNER_RE.match(line) for line in lines)
    is_truncated = bool(truncated or banner_truncated)

    embedded_exits = [
        int(m.group(1))
        for line in lines
        if (m := _ACTIONS_EXIT_RE.match(line))
    ]
    embedded_nonzero = any(code != 0 for code in embedded_exits)

    counts, parse_error = parse_test_counts(
        normalized_text,
        "",
        expect_tests=True,
        allow_known_ignored=True,
    )

    rust_suites, rust_failures, skip_notices, rust_anomalies, outcome_states = _parse_rust(lines, lane)
    py_suites, py_failures, py_anomalies = _parse_python(lines, normalized_text, lane)

    suites = rust_suites + py_suites
    failures = sorted([*rust_failures, *py_failures], key=lambda f: (f["line"], f["id"]))
    anomalies = [*receipt_anomalies, *rust_anomalies, *py_anomalies]

    # Check expected suite inventory when supplied.
    inventory_info: dict[str, Any] | None = None
    inventory_complete = False
    if expected_suites is not None:
        exp_norm = [_normalize_suite_name(s) for s in expected_suites]
        obs_names = [s["suite"] for s in suites]
        complete_names = {s["suite"] for s in suites if s.get("complete")}
        missing = [s for s in exp_norm if s not in complete_names]
        unexpected = [s for s in obs_names if s not in set(exp_norm)]
        inventory_complete = bool(exp_norm) and not missing
        inventory_info = {
            "expected": exp_norm,
            "observed": obs_names,
            "missing": missing,
            "unexpected": unexpected,
            "complete": inventory_complete,
        }
        if missing:
            anomalies.append(f"missing_expected_suites:{len(missing)}")
        if rust_suites and not exp_norm:
            anomalies.append("empty_expected_suites")
    elif rust_suites:
        # Rust/Cargo runs multiple test binaries sequentially; without checking an
        # expected suite inventory, a log cut cleanly after `test result: ok.` is
        # indistinguishable from a full run and must never return `pass`.
        anomalies.append("rust_inventory_unchecked")

    if is_truncated and not inventory_complete:
        anomalies.append("truncated_without_complete_inventory")

    mixed_reasons = _detect_duplicate_or_mixed_attempts(
        lines, rust_suites, py_suites, outcome_states, anomalies, lane
    )
    anomalies.extend(mixed_reasons)

    # Concrete failure evidence: failing counts, FAILED summary status, failing test/compile IDs.
    has_summary = any(s.get("complete") for s in suites)
    has_summary_failure = any(s.get("status") == "FAILED" for s in suites)
    has_failure_evidence = bool(
        counts["failed"] > 0
        or has_summary_failure
        or failures
    )

    # Reconcile exit_status (including receipt exit_code) and embedded runner exit codes.
    exit_zero_contradiction = False
    if resolved_exit_status == 0 and (has_failure_evidence or embedded_nonzero):
        exit_zero_contradiction = True
        anomalies.append("exit_zero_with_failures")
    elif receipt_contradictions:
        exit_zero_contradiction = True
    elif resolved_exit_status is not None and resolved_exit_status != 0 and not has_failure_evidence:
        anomalies.append(f"nonzero_exit_without_failure:{resolved_exit_status}")
    elif resolved_exit_status is None and embedded_nonzero and not has_failure_evidence:
        anomalies.append("embedded_nonzero_exit_without_failure")

    if not has_summary and not has_failure_evidence:
        anomalies.append("no_test_summary")
    elif has_summary and not has_failure_evidence and counts["passed"] == 0:
        anomalies.append("zero_tests_executed")

    # Deduplicate anomalies preserving order.
    anomalies = list(dict.fromkeys(anomalies))

    # Determine process/test outcome:
    # 1. Hard contradictions (exit 0 with failures, receipt contradictions, duplicate/mixed attempts) -> unknown.
    # 2. Known failures take precedence -> failure.
    # 3. Positive complete evidence with zero anomalies -> pass.
    # 4. Otherwise -> unknown. Never pass without complete positive evidence.
    if exit_zero_contradiction or mixed_reasons:
        outcome = "unknown"
    elif has_failure_evidence:
        outcome = "failure"
    elif (
        has_summary
        and parse_error is None
        and counts["passed"] > 0
        and not anomalies
        and (not rust_suites or inventory_complete)
        and (resolved_exit_status is None or resolved_exit_status == 0)
    ):
        outcome = "pass"
    else:
        outcome = "unknown"

    # Determine coverage separately from outcome.
    has_filtered = any((s.get("filtered") or 0) > 0 for s in rust_suites)
    has_partial_markers = bool(
        counts["ignored"] > 0
        or counts["skipped"] > 0
        or has_filtered
        or skip_notices
    )
    if outcome == "unknown" or anomalies or not has_summary:
        coverage = "unknown"
    elif has_partial_markers:
        coverage = "partial"
    else:
        coverage = "complete"

    summary_lines = sorted({
        s["result_line"] for s in suites if s.get("result_line") is not None
    })
    record: dict[str, Any] = {
        "procedure": {
            "name": PROCEDURE_NAME,
            "version": PROCEDURE_VERSION,
        },
        "input_sha256": digest,
        "outcome": outcome,
        "coverage": coverage,
        "counts": counts,
        "failures": failures,
        "suites": suites,
        "skip_notices": skip_notices,
        "anomalies": anomalies,
        "context": {
            "project": project,
            "revision": revision,
            "run_id": run_id,
            "attempt": attempt,
            "job": job,
            "lane": lane,
            "exit_status": resolved_exit_status,
            "truncated": is_truncated,
        },
        "evidence": {
            "normalized_lines": len(lines),
            "truncated": is_truncated,
            "first_failure_line": failures[0]["line"] if failures else None,
            "summary_lines": summary_lines,
            **({"log_path": receipt_data["log_path"]} if receipt_data is not None else {}),
        },
    }
    if inventory_info is not None:
        record["expected_suites"] = inventory_info
    if receipt_data is not None:
        record["cargo_receipt"] = receipt_data
    if previous_failures is not None:
        record["previous_failures"] = list(previous_failures)
    return record


def summarize_bs_cargo_receipt(
    receipt: Mapping[str, Any] | Location,
    *,
    text: str | None = None,
    exit_status: int | None = None,
    expected_suites: Sequence[str] | None = None,
    truncated: bool = False,
    job: str | None = None,
    lane: str | None = None,
    project: str | None = None,
    revision: str | None = None,
    run_id: str | None = None,
    attempt: int | None = None,
    previous_failures: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Summarize a bs_cargo ChoreResult (dict, JSON string, or receipt JSON file), reading its log_path if needed."""
    loaded = _load_bs_cargo_receipt(receipt)
    receipt_source = _receipt_source_path(receipt)
    actual_log_path: Location | None = None
    if text is None:
        actual_log_path = _resolve_receipt_log_path(loaded["log_path"], receipt_source)
        log_text = _read_text(actual_log_path)
    else:
        log_text = text
    return summarize_test_output(
        log_text,
        exit_status=exit_status,
        expected_suites=expected_suites,
        truncated=truncated,
        cargo_receipt=receipt if receipt_source is not None else loaded,
        log_path=actual_log_path,
        job=job,
        lane=lane,
        project=project,
        revision=revision,
        run_id=run_id,
        attempt=attempt,
        previous_failures=previous_failures,
    )


def _read_text(path: Location) -> str:
    if str(path) == "-":
        return sys.stdin.read()
    p = Path(path)
    raw = p.read_bytes()
    if p.suffix.lower() == ".gz" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="replace")


@header(
    "Outcome/coverage counts, failing test IDs with normalized 1-based line references, and full "
    "test.failure_summary JSON written to log_path. Accepts raw logs or bs_cargo receipts. Read-only and opt-in.",
    path="CI/test log file (.log, .txt, .gz), a bs_cargo receipt JSON file/dict, or '-' for stdin.",
    exit_status="Optional process exit status to cross-check against parsed evidence (defaults to receipt exit_code when a bs_cargo receipt is supplied).",
    expected_suites="Optional expected suite names (e.g. 'unittests src/lib.rs'). Required for Rust logs to return pass.",
    truncated="Whether transport truncation occurred before parsing.",
    cargo_receipt=(
        "Optional bs_cargo ChoreResult dict or receipt JSON file to use as phase/exit evidence "
        "alongside a raw log. Pairing stdin ('-') with --cargo-receipt always yields unknown "
        "(fail-safe, since log_path pairing cannot be verified)."
    ),
    job="Optional CI job identifier or name.",
    lane="Optional lane identifier (e.g. build-test, python-scripts).",
    project="Optional project name for provenance metadata.",
    revision="Optional Git SHA or revision.",
    run_id="Optional CI/local run identifier.",
    attempt="Optional attempt number.",
    log_dir=LOG_HELP,
)
def test_failure_summary(
    path: Location | ChoreResult,
    *,
    exit_status: int | None = None,
    expected_suites: Sequence[str] = (),
    truncated: bool = False,
    cargo_receipt: Location | ChoreResult | None = None,
    job: str | None = None,
    lane: str | None = None,
    project: str | None = None,
    revision: str | None = None,
    run_id: str | None = None,
    attempt: int | None = None,
    log_dir: Location | None = None,
) -> ChoreResult:
    """Index test outcomes, coverage, suites, and failure line references from CI logs or bs_cargo receipts."""
    run = Run("failure-summary", log_dir)
    try:
        receipt_arg: Mapping[str, Any] | Location | None = None
        actual_log_path: Location | None = None
        if isinstance(path, Mapping):
            path_receipt = _load_bs_cargo_receipt(path)
            actual_log_path = _resolve_receipt_log_path(path_receipt["log_path"])
            text = _read_text(actual_log_path)
            receipt_arg = cargo_receipt if cargo_receipt is not None else path_receipt
        else:
            raw_text = _read_text(path)
            if cargo_receipt is not None:
                receipt_arg = cargo_receipt
                actual_log_path = path
                text = raw_text
            else:
                detected = _maybe_parse_receipt_text(raw_text)
                if detected is not None:
                    actual_log_path = _resolve_receipt_log_path(detected["log_path"], path)
                    text = _read_text(actual_log_path)
                    receipt_arg = path if str(path) != "-" else detected
                else:
                    text = raw_text
        record = summarize_test_output(
            text,
            exit_status=exit_status,
            expected_suites=list(expected_suites) if expected_suites else None,
            truncated=truncated,
            cargo_receipt=receipt_arg,
            log_path=actual_log_path,
            job=job,
            lane=lane,
            project=project,
            revision=revision,
            run_id=run_id,
            attempt=attempt,
        )
        run.write(json.dumps(record, ensure_ascii=True))
        c = record["counts"]
        run.counts = {
            "passed": c["passed"],
            "failed": c["failed"],
            "ignored": c["ignored"],
            "skipped": c["skipped"],
            "suites": len(record["suites"]),
            "failures_indexed": len(record["failures"]),
            "skip_notices": len(record["skip_notices"]),
            "anomalies": len(record["anomalies"]),
        }
        run.lines.append(
            f"outcome={record['outcome']} coverage={record['coverage']} "
            f"sha256={record['input_sha256'][:12]}"
        )
        for item in record["failures"][:25]:
            loc = f"L{item['line']}"
            suite_tag = f" [{item['suite']}]" if item.get("suite") else ""
            run.lines.append(f"{loc}{suite_tag}: {item['id']}")
        if len(record["failures"]) > 25:
            run.lines.append(f"... and {len(record['failures']) - 25} more failures (see log_path)")
        if record.get("cargo_receipt"):
            cr = record["cargo_receipt"]
            phase_tag = f" failed_phase={cr['failed_phase']}" if cr.get("failed_phase") else ""
            compile_tag = " compile_only=true" if cr.get("compile_only") else ""
            run.lines.append(
                f"bs_cargo exit_code={cr['exit_code']} phases={cr['phases_count']}{phase_tag}{compile_tag}"
            )
        if record["anomalies"]:
            run.lines.append("anomalies=" + ", ".join(record["anomalies"][:8]))
        return run.finish(
            f"{record['outcome']} ({record['coverage']}) | "
            f"{c['passed']} passed, {c['failed']} failed, "
            f"{c['ignored']} ignored, {c['skipped']} skipped | "
            f"{len(record['failures'])} failure refs"
        )
    except (OSError, ValueError, TypeError) as exc:
        run.fail("test_failure_summary", str(exc))
        label = str(path.get("log_path", "bs_cargo_receipt")) if isinstance(path, Mapping) else str(path)
        return run.finish(label)


if __name__ == "__main__":
    cli(test_failure_summary)
