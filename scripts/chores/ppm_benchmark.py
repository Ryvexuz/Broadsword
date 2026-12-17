"""Read-only three-path PPM pilot benchmark (piece 3) over unseen CI runs."""
from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import gzip
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

try:
    from ..verify_swarm import parse_test_counts
except ImportError:
    _scripts_dir = str(Path(__file__).resolve().parents[1])
    if _scripts_dir not in sys.path:
        sys.path.insert(0, _scripts_dir)
    from verify_swarm import parse_test_counts

from ._common import ChoreResult, Location, LOG_HELP, Run, cli, header
from .ci import _error as ci_first_error
from .failure_summary import (
    PROCEDURE_NAME as FAILURE_SUMMARY_NAME,
    PROCEDURE_VERSION as FAILURE_SUMMARY_VERSION,
    input_digest,
    normalize_lines,
    summarize_test_output,
)
from .pilot_accounting import make_pilot_record, summarize_pilot_records

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = Path(__file__).resolve().parent / "fixtures" / "ppm" / "benchmark_ci" / "manifest.json"
BENCHMARK_VERSION = "1.0.0"

PATH_ORDER: tuple[str, ...] = (
    "current_agent",
    "one_off_parser",
    "test_failure_summary",
)

CURRENT_AGENT_PROCEDURE = {"name": "benchmark.current_agent_payload", "version": "1.0.0"}
ONE_OFF_PROCEDURE = {"name": "benchmark.one_off_line_filter", "version": "1.0.0"}
BRIDGE_TAIL_CHARS = 20_000

# Exact simple line-filter prefixes specified in docs/PPM_PILOT.md ("Replay notes").
ONE_OFF_PREFIXES: tuple[str, ...] = (
    "test result:",
    "ERROR:",
    "FAIL:",
    "Ran ",
    "OK (",
    "FAILED (",
    "SKIPPED ",
)

_PY_FAIL_HEAD_RE = re.compile(r"^(FAIL|ERROR):\s+(\S+)\s+\(([^)]+)\)\s*$")
_RUST_FAIL_LINE_RE = re.compile(r"^test (.+?) \.\.\. FAILED$")
_RUST_COMPILE_ERR_RE = re.compile(r"^error\[(E\d+)\]:")
_RUST_PANIC_THREAD_RE = re.compile(r"^thread '([^']+)' (?:\(\d+\) )?panicked at\b")
_ACTIONS_NONZERO_EXIT_RE = re.compile(r"^##\[error\]Process completed with exit code ([1-9]\d*)\.?$")


def _load_truncate_tail():
    """Import clients.openai_mcp.truncate_tail without mutating defaults."""
    repo_str = str(REPO_ROOT)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    from clients.openai_mcp import truncate_tail
    return truncate_tail


class TokenCounter:
    """Payload token counter: uses local tiktoken o200k_base when available, else chars/4 ceiling."""

    def __init__(self, mode: str = "auto") -> None:
        self._enc = None
        if mode == "auto":
            try:
                import tiktoken  # type: ignore[import-not-found]
                self._enc = tiktoken.get_encoding("o200k_base")
                self.measure = "tiktoken:o200k_base"
                self.exact_o200k = True
            except Exception:
                self.measure = "chars_div_4_ceil"
                self.exact_o200k = False
        elif mode == "o200k_base":
            import tiktoken  # type: ignore[import-not-found]
            self._enc = tiktoken.get_encoding("o200k_base")
            self.measure = "tiktoken:o200k_base"
            self.exact_o200k = True
        elif mode == "chars_div_4_ceil":
            self.measure = "chars_div_4_ceil"
            self.exact_o200k = False
        else:
            raise ValueError(f"unsupported tokenizer mode {mode!r}; expected 'auto', 'o200k_base', or 'chars_div_4_ceil'")

    def count(self, text: str) -> int:
        if not text:
            return 0
        if self._enc is not None:
            return len(self._enc.encode(text, disallowed_special=()))
        return (len(text) + 3) // 4


def percentile(values: Sequence[float], q: float) -> float | None:
    """Linear-interpolation percentile (q in [0, 100]); returns None for empty input."""
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return round(ordered[0], 4)
    pos = (len(ordered) - 1) * (q / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return round(ordered[lo], 4)
    frac = pos - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 4)


def read_fixture_text(path: Path) -> str:
    raw = path.read_bytes()
    if path.suffix.lower() == ".gz" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="replace")


def _extract_visible_failure_ids(text: str) -> list[str]:
    """Extract failing test/compiler-error IDs visible in a text payload (ordered, deduplicated)."""
    found: list[str] = []
    seen: set[str] = set()

    def add(tid: str) -> None:
        if tid not in seen:
            seen.add(tid)
            found.append(tid)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = _PY_FAIL_HEAD_RE.match(line)
        if m:
            add(f"{m.group(2)} ({m.group(3)})")
            continue
        m = _RUST_FAIL_LINE_RE.match(line)
        if m:
            add(m.group(1).strip())
            continue
        m = _RUST_COMPILE_ERR_RE.match(line)
        if m:
            add(f"error[{m.group(1)}]")
            continue
        m = _RUST_PANIC_THREAD_RE.match(line)
        if m:
            add(m.group(1).strip())
    return found


def evaluate_diagnosis(
    *,
    expected_conclusion: str,
    expected_exit_code: int,
    expected_failure_ids: Sequence[str],
    reported_outcome: str,
    reported_failure_ids: Sequence[str],
) -> dict[str, Any]:
    """Identical diagnosis-correctness rule applied to all three benchmark paths.

    A diagnosis is correct iff:
      1. reported_outcome matches the GitHub job conclusion / exit status
         ('failure' when conclusion != 'success' or exit_code != 0, else 'pass'), AND
      2. for failed jobs, every ground-truth failing test/compiler-error ID in
         expected_failure_ids is reported.
    """
    expected_outcome = "failure" if (expected_conclusion != "success" or expected_exit_code != 0) else "pass"
    exp_set = set(expected_failure_ids)
    rep_set = set(reported_failure_ids)
    missing_ids = sorted(exp_set - rep_set)
    outcome_matches = reported_outcome == expected_outcome
    all_failures_reported = len(missing_ids) == 0
    diagnosis_correct = outcome_matches and all_failures_reported
    missed_failure = (expected_outcome == "failure") and (not diagnosis_correct)
    false_pass = (expected_outcome == "failure") and (reported_outcome == "pass")
    false_failure = (expected_outcome == "pass") and (reported_outcome == "failure")
    return {
        "expected_outcome": expected_outcome,
        "reported_outcome": reported_outcome,
        "outcome_matches": outcome_matches,
        "expected_failure_count": len(exp_set),
        "reported_failure_count": len(rep_set),
        "matched_failure_count": len(exp_set & rep_set),
        "missing_failure_ids": missing_ids,
        "all_failures_reported": all_failures_reported,
        "diagnosis_correct": diagnosis_correct,
        "missed_failure": missed_failure,
        "missed_failure_outcome": (expected_outcome == "failure") and (not outcome_matches),
        "missed_failure_ids": (expected_outcome == "failure") and outcome_matches and (not all_failures_reported),
        "false_pass": false_pass,
        "false_failure": false_failure,
    }


def run_current_agent_path(raw_text: str, entry: Mapping[str, Any]) -> dict[str, Any]:
    """Path (a): existing compact counts/CI receipt + bridge's last-20,000-char tail."""
    truncate_tail = _load_truncate_tail()
    lines = normalize_lines(raw_text)
    norm_text = "\n".join(lines)
    digest = input_digest(lines)

    counts, parse_error = parse_test_counts(
        norm_text,
        "",
        expect_tests=True,
        allow_known_ignored=True,
    )
    first_error = ci_first_error(norm_text) if (entry["exit_code"] != 0 or counts["failed"] > 0) else ""
    compact_receipt = {
        "job": str(entry["job_id"]),
        "lane": entry["lane"],
        "exit_code": int(entry["exit_code"]),
        "counts": counts,
        "error": first_error,
    }
    compact_json = json.dumps(compact_receipt, separators=(",", ":"), ensure_ascii=True)
    tail_text = truncate_tail(norm_text, BRIDGE_TAIL_CHARS)
    truncated = len(norm_text) > BRIDGE_TAIL_CHARS
    payload = compact_json + "\n" + tail_text

    # Determine what outcome and failing IDs are visible in the payload handed to the agent.
    visible_ids = _extract_visible_failure_ids(first_error + "\n" + tail_text)
    has_tail_fail = bool(
        counts["failed"] > 0
        or entry["exit_code"] != 0
        or any(
            l.startswith(("ERROR:", "FAIL:", "FAILED (", "test result: FAILED"))
            or _RUST_COMPILE_ERR_RE.match(l)
            or _ACTIONS_NONZERO_EXIT_RE.match(l)
            for l in tail_text.splitlines()
        )
    )
    if has_tail_fail:
        reported_outcome = "failure"
    elif (
        entry["exit_code"] == 0
        and parse_error is None
        and counts["passed"] > 0
        and counts["failed"] == 0
    ):
        reported_outcome = "pass"
    else:
        reported_outcome = "unknown"

    tail_start = max(0, len(norm_text) - BRIDGE_TAIL_CHARS)
    return {
        "path": "current_agent",
        "procedure": dict(CURRENT_AGENT_PROCEDURE),
        "input_sha256": digest,
        "reported_outcome": reported_outcome,
        "reported_failure_ids": visible_ids,
        "payload": payload,
        "sub_payloads": {
            "compact_receipt": compact_json,
            "bridge_tail": tail_text,
            "full_normalized": norm_text,
        },
        "evidence_offsets": {
            "normalized_lines": len(lines),
            "normalized_chars": len(norm_text),
            "tail_char_start": tail_start,
            "tail_char_end": len(norm_text),
            "truncated": truncated,
        },
    }


def run_one_off_parser_path(raw_text: str, entry: Mapping[str, Any]) -> dict[str, Any]:
    """Path (b): docs/PPM_PILOT.md simple line filter."""
    lines = normalize_lines(raw_text)
    digest = input_digest(lines)

    kept_lines: list[str] = []
    kept_offsets: list[int] = []
    for lineno, line in enumerate(lines, 1):
        if line.startswith(ONE_OFF_PREFIXES):
            kept_lines.append(line)
            kept_offsets.append(lineno)

    payload = "\n".join(kept_lines)
    reported_ids = _extract_visible_failure_ids(payload)

    has_failure_marker = any(
        line.startswith(("ERROR:", "FAIL:", "FAILED (", "test result: FAILED"))
        for line in kept_lines
    )
    has_pass_marker = any(
        line.startswith(("OK (", "test result: ok."))
        for line in kept_lines
    )
    if has_failure_marker:
        reported_outcome = "failure"
    elif has_pass_marker:
        reported_outcome = "pass"
    else:
        reported_outcome = "unknown"

    return {
        "path": "one_off_parser",
        "procedure": dict(ONE_OFF_PROCEDURE),
        "input_sha256": digest,
        "reported_outcome": reported_outcome,
        "reported_failure_ids": reported_ids,
        "payload": payload,
        "sub_payloads": {},
        "evidence_offsets": {
            "normalized_lines": len(lines),
            "kept_line_numbers": kept_offsets,
        },
    }


def _compact_failure_summary_receipt(record: Mapping[str, Any]) -> dict[str, Any]:
    """Compact agent-facing test.failure_summary payload retaining provenance, IDs, and line offsets."""
    ctx = record["context"]
    return {
        "procedure": record["procedure"],
        "input_sha256": record["input_sha256"],
        "outcome": record["outcome"],
        "coverage": record["coverage"],
        "counts": record["counts"],
        "job": ctx["job"],
        "lane": ctx["lane"],
        "run_id": ctx["run_id"],
        "attempt": ctx["attempt"],
        "failures": [
            {
                "id": f["id"],
                "kind": f["kind"],
                "suite": f["suite"],
                "line": f["line"],
            }
            for f in record["failures"]
        ],
        "skip_notices": len(record["skip_notices"]),
        "anomalies": record["anomalies"],
        "evidence": record["evidence"],
    }


def run_failure_summary_path(raw_text: str, entry: Mapping[str, Any]) -> dict[str, Any]:
    """Path (c): shared read-only test.failure_summary procedure."""
    record = summarize_test_output(
        raw_text,
        exit_status=int(entry["exit_code"]),
        expected_suites=entry.get("expected_suites"),
        job=str(entry["job_id"]),
        lane=entry["lane"],
        project="Broadsword",
        revision=entry.get("head_sha"),
        run_id=str(entry["run_id"]),
        attempt=entry.get("run_attempt"),
    )
    compact = _compact_failure_summary_receipt(record)
    compact_json = json.dumps(compact, separators=(",", ":"), ensure_ascii=True)
    full_json = json.dumps(record, separators=(",", ":"), ensure_ascii=True)
    reported_ids = list(dict.fromkeys(f["id"] for f in record["failures"]))
    return {
        "path": "test_failure_summary",
        "procedure": dict(record["procedure"]),
        "input_sha256": record["input_sha256"],
        "reported_outcome": record["outcome"],
        "reported_failure_ids": reported_ids,
        "payload": compact_json,
        "sub_payloads": {
            "full_record_json": full_json,
        },
        "evidence_offsets": {
            "normalized_lines": record["evidence"]["normalized_lines"],
            "first_failure_line": record["evidence"]["first_failure_line"],
            "summary_lines": record["evidence"]["summary_lines"],
            "failure_lines": [
                {"id": f["id"], "line": f["line"], "evidence_lines": f["evidence_lines"]}
                for f in record["failures"]
            ],
        },
        "coverage": record["coverage"],
        "anomalies": record["anomalies"],
    }


_PATH_RUNNERS = {
    "current_agent": run_current_agent_path,
    "one_off_parser": run_one_off_parser_path,
    "test_failure_summary": run_failure_summary_path,
}


def _cold_worker_main(argv: Sequence[str]) -> int:
    """Internal single-job cold-run worker invoked in a fresh Python process."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--cold-worker", action="store_true")
    parser.add_argument("--path", choices=PATH_ORDER, required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--index", type=int, required=True)
    args = parser.parse_args(argv)

    manifest_path = Path(args.manifest).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = manifest[args.index]
    raw_text = read_fixture_text(manifest_path.parent / entry["file"])
    res = _PATH_RUNNERS[args.path](raw_text, entry)
    # Force JSON serialization in the cold measurement just like real CLI usage.
    out = json.dumps(
        {
            "path": res["path"],
            "input_sha256": res["input_sha256"],
            "reported_outcome": res["reported_outcome"],
            "payload_chars": len(res["payload"]),
        },
        separators=(",", ":"),
        ensure_ascii=True,
    )
    sys.stdout.write(out + "\n")
    return 0


def _measure_cold_job_ms(manifest_path: Path, path_name: str, index: int) -> float:
    """Spawn a fresh Python process (imports + gzip read + parse + JSON serialize) and time wall ms."""
    t0 = time.perf_counter()
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "scripts.chores.ppm_benchmark",
            "--cold-worker",
            "--path",
            path_name,
            "--manifest",
            str(manifest_path),
            "--index",
            str(index),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if not proc.stdout.strip():
        raise RuntimeError(f"cold worker produced empty output for {path_name}[{index}]")
    return dt_ms


def _render_markdown_report(report: Mapping[str, Any]) -> str:
    meta = report["metadata"]
    lines = [
        "# PPM Pilot Piece 3 Benchmark Results",
        "",
        f"- **Benchmark version:** `{meta['benchmark_version']}` (`{FAILURE_SUMMARY_NAME}` v`{FAILURE_SUMMARY_VERSION}`)",
        f"- **Corpus:** {meta['runs']} unseen `Ryvexuz/Broadsword` CI runs ({meta['jobs']} jobs: {meta['failed_jobs']} failed, {meta['passing_jobs']} passing), strictly disjoint from the 11 runs in `scripts/chores/fixtures/ppm/ci/`.",
        f"- **Tokenizer:** `{meta['tokenizer']}` (`o200k_base_exact={meta['exact_o200k']}`).",
        f"- **Cost unit:** `{meta['cost_unit']}` (no paid model calls executed; model input/cached/output tokens are recorded as `null`/unknown in pilot accounting records, never `0`).",
        f"- **Latency sampling:** cold = fresh Python process including imports, gzip read, normalization, parsing, and JSON serialization ({meta['cold_passes']} pass(es) x {meta['jobs']} jobs per path); warm = repeated in-process over preloaded logs ({meta['warm_passes']} passes x {meta['jobs']} jobs per path).",
        "",
        "## Identical Diagnosis-Correctness Rule",
        "",
        "Applied identically to all three paths: a job diagnosis is `correct` iff (1) `reported_outcome` matches the GitHub job conclusion / exit status (`failure` when `conclusion != 'success'` or `exit_code != 0`, else `pass`) **and** (2) for failed jobs, every ground-truth failing test ID or Rust compiler error code in `expected_failure_ids` is present in `reported_failure_ids`.",
        "",
        "## Per-Path Summary",
        "",
        "| Path | Correct | Missed failures | False passes | Payload tokens (total) | Cost / correct diag (payload tok) | Cold p50 (ms) | Cold p95 (ms) | Warm p50 (ms) | Warm p95 (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for pname in PATH_ORDER:
        p = report["paths"][pname]
        c_p50 = f"{p['latency_ms']['cold']['p50']:.2f}" if p["latency_ms"]["cold"]["p50"] is not None else "n/a"
        c_p95 = f"{p['latency_ms']['cold']['p95']:.2f}" if p["latency_ms"]["cold"]["p95"] is not None else "n/a"
        w_p50 = f"{p['latency_ms']['warm']['p50']:.3f}" if p["latency_ms"]["warm"]["p50"] is not None else "n/a"
        w_p95 = f"{p['latency_ms']['warm']['p95']:.3f}" if p["latency_ms"]["warm"]["p95"] is not None else "n/a"
        cpd = f"{p['cost_per_correct_diagnosis']:.1f}" if p["cost_per_correct_diagnosis"] is not None else "n/a"
        lines.append(
            f"| `{pname}` | {p['correct_diagnoses']}/{meta['jobs']} | {p['missed_failures']} "
            f"| {p['false_passes']} | {p['payload_tokens_total']:,} | {cpd} "
            f"| {c_p50} | {c_p95} | {w_p50} | {w_p95} |"
        )

    ref = report["reference_payload_tokens"]
    ca_path = report["paths"]["current_agent"]
    fs_path = report["paths"]["test_failure_summary"]
    smart_tokens = ref["current_agent_failed_only_tail_total"]
    ca_correct = ca_path["correct_diagnoses"]
    ca_cpd = ca_path["cost_per_correct_diagnosis"]
    fs_cpd = fs_path["cost_per_correct_diagnosis"]
    smart_cpd = (smart_tokens / ca_correct) if ca_correct > 0 else None
    raw_vs_fs_ratio = (ca_cpd / fs_cpd) if (ca_cpd is not None and fs_cpd) else None
    smart_vs_fs_ratio = (smart_cpd / fs_cpd) if (smart_cpd is not None and fs_cpd) else None

    ca_failed_misses = [
        j for j in ca_path["jobs"]
        if j["diagnosis"]["expected_outcome"] == "failure" and j["diagnosis"]["missed_failure"]
    ]
    if ca_failed_misses:
        miss_parts = [
            (
                f"{len(j['diagnosis']['missing_failure_ids'])}/{j['diagnosis']['expected_failure_count']} "
                f"failure IDs on `{j['run_id']}`"
                if j["diagnosis"]["missing_failure_ids"]
                else f"failure outcome on `{j['run_id']}`"
            )
            for j in ca_failed_misses
        ]
        smart_miss_note = "still misses " + ", ".join(miss_parts)
    else:
        smart_miss_note = "0 missed failure diagnoses on this manifest"

    if smart_cpd is not None and smart_vs_fs_ratio is not None:
        raw_cmp = f" vs **{raw_vs_fs_ratio:.1f}x** for full Path (a)" if raw_vs_fs_ratio is not None else ""
        smart_line = (
            f"- Path (a) smart follow-up (compact receipt on passing jobs + tail only on failed jobs): "
            f"**{smart_tokens:,}** tokens ({smart_cpd:.1f} payload tok / correct diag, "
            f"**{smart_vs_fs_ratio:.1f}x** Path (c){raw_cmp}; {smart_miss_note})."
        )
    elif smart_cpd is not None:
        smart_line = (
            f"- Path (a) smart follow-up (compact receipt on passing jobs + tail only on failed jobs): "
            f"**{smart_tokens:,}** tokens ({smart_cpd:.1f} payload tok / correct diag; {smart_miss_note})."
        )
    else:
        smart_line = (
            f"- Path (a) smart follow-up (compact receipt on passing jobs + tail only on failed jobs): "
            f"**{smart_tokens:,}** tokens ({smart_miss_note})."
        )

    failed_jobs = [
        j for j in fs_path["jobs"]
        if j["diagnosis"]["expected_outcome"] == "failure"
    ]
    failed_job_count = len(failed_jobs)
    failed_run_count = len({j["run_id"] for j in failed_jobs})
    failed_job_word = "Job" if failed_job_count == 1 else "Jobs"
    failed_run_word = "Run" if failed_run_count == 1 else "Runs"

    lines.extend([
        "",
        "## Secondary Payload Size Breakdown",
        "",
        f"- Full normalized test-step logs (all {meta['jobs']} jobs): **{ref['full_normalized_total']:,}** `{meta['tokenizer']}` tokens.",
        f"- Path (a) compact counts receipt only (status check; 0 multi-failure ID sets): **{ref['current_agent_compact_receipt_total']:,}** tokens.",
        f"- Path (a) bridge 20,000-char tail only: **{ref['current_agent_bridge_tail_total']:,}** tokens.",
        smart_line,
        f"- Path (c) compact `test.failure_summary` receipt (primary): **{fs_path['payload_tokens_total']:,}** tokens (**{fs_path['reduction_vs_full_pct']:.2f}%** less than full logs, **{fs_path['reduction_vs_current_agent_pct']:.2f}%** less than Path (a)).",
        f"- Path (c) full `summarize_test_output()` JSON (written to local `log_path`, including all per-suite details): **{ref['failure_summary_full_record_total']:,}** tokens.",
        "",
        f"## Failed Jobs Breakdown ({failed_job_count} Failed {failed_job_word} Across {failed_run_count} Unseen {failed_run_word})",
        "",
        "| Run | Lane | Exit | Ground-truth IDs | `current_agent` | `one_off_parser` | `test_failure_summary` |",
        "|---|---|---:|---:|---|---|---|",
    ])

    by_path_job = {
        pname: {j["job_id"]: j for j in report["paths"][pname]["jobs"]}
        for pname in PATH_ORDER
    }
    for j in failed_jobs:
        jid = j["job_id"]
        cells = []
        for pname in PATH_ORDER:
            d = by_path_job[pname][jid]["diagnosis"]
            tag = "PASS" if d["diagnosis_correct"] else "MISS"
            cells.append(f"{tag} ({d['reported_outcome']}, {d['matched_failure_count']}/{d['expected_failure_count']} IDs)")
        lines.append(
            f"| `{j['run_id']}` | `{j['lane']}` | {j['exit_code']} | {j['diagnosis']['expected_failure_count']} "
            f"| {cells[0]} | {cells[1]} | {cells[2]} |"
        )

    lines.extend([
        "",
        "## Limitations",
        "",
        *[f"- {lim}" for lim in report["limitations"]],
        "",
    ])
    return "\n".join(lines)


def run_benchmark(
    manifest_path: Location | None = None,
    *,
    warm_passes: int = 20,
    cold_passes: int = 1,
    tokenizer: str = "auto",
) -> dict[str, Any]:
    """Replay all manifest jobs through paths (a), (b), (c) and return the full structured report."""
    if warm_passes < 1:
        raise ValueError(f"warm_passes must be >= 1, got {warm_passes!r}")
    if cold_passes < 0:
        raise ValueError(f"cold_passes must be >= 0, got {cold_passes!r}")

    mpath = Path(manifest_path).resolve() if manifest_path is not None else DEFAULT_MANIFEST.resolve()
    manifest: list[dict[str, Any]] = json.loads(mpath.read_text(encoding="utf-8"))
    if not manifest:
        raise ValueError(f"empty benchmark manifest: {mpath}")

    counter = TokenCounter(tokenizer)
    preloaded: list[tuple[dict[str, Any], str, str]] = []
    for entry in manifest:
        fpath = mpath.parent / entry["file"]
        raw_text = read_fixture_text(fpath)
        try:
            rel = fpath.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            rel = str(fpath)
        preloaded.append((entry, raw_text, rel))

    # Reference totals across all jobs
    full_norm_tokens = 0
    compact_receipt_tokens = 0
    bridge_tail_tokens = 0
    failed_only_tail_tokens = 0
    full_summary_record_tokens = 0

    paths_out: dict[str, Any] = {}
    all_accounting_records: list[dict[str, Any]] = []

    for pname in PATH_ORDER:
        runner = _PATH_RUNNERS[pname]
        # Warm-up one untimed call to stabilize caches/imports before timing warm passes.
        _ = runner(preloaded[0][1], preloaded[0][0])

        warm_samples_all: list[float] = []
        warm_per_job: list[list[float]] = [[] for _ in preloaded]
        first_results: list[dict[str, Any]] = []

        for pass_idx in range(warm_passes):
            for idx, (entry, raw_text, _rel) in enumerate(preloaded):
                t0 = time.perf_counter()
                res = runner(raw_text, entry)
                dt_ms = (time.perf_counter() - t0) * 1000.0
                warm_samples_all.append(dt_ms)
                warm_per_job[idx].append(dt_ms)
                if pass_idx == 0:
                    first_results.append(res)

        cold_samples_all: list[float] = []
        cold_per_job: list[list[float]] = [[] for _ in preloaded]
        for _ in range(cold_passes):
            for idx in range(len(preloaded)):
                dt_ms = _measure_cold_job_ms(mpath, pname, idx)
                cold_samples_all.append(dt_ms)
                cold_per_job[idx].append(dt_ms)

        path_jobs: list[dict[str, Any]] = []
        path_accounting: list[dict[str, Any]] = []
        payload_tokens_total = 0
        payload_chars_total = 0
        payload_bytes_total = 0
        failed_payload_tokens = 0
        correct_count = 0
        correct_failed_count = 0
        missed_failures = 0
        missed_failure_outcome = 0
        missed_failure_ids = 0
        false_passes = 0
        false_failures = 0

        for idx, ((entry, _raw_text, rel_path), res) in enumerate(zip(preloaded, first_results, strict=True)):
            payload = res["payload"]
            p_tok = counter.count(payload)
            p_chars = len(payload)
            p_bytes = len(payload.encode("utf-8"))
            payload_tokens_total += p_tok
            payload_chars_total += p_chars
            payload_bytes_total += p_bytes

            if pname == "current_agent":
                full_t = counter.count(res["sub_payloads"]["full_normalized"])
                rcpt_t = counter.count(res["sub_payloads"]["compact_receipt"])
                tail_t = counter.count(res["sub_payloads"]["bridge_tail"])
                full_norm_tokens += full_t
                compact_receipt_tokens += rcpt_t
                bridge_tail_tokens += tail_t
                failed_only_tail_tokens += (rcpt_t + tail_t) if entry["conclusion"] != "success" else rcpt_t
            elif pname == "test_failure_summary":
                full_summary_record_tokens += counter.count(res["sub_payloads"]["full_record_json"])

            diag = evaluate_diagnosis(
                expected_conclusion=entry["conclusion"],
                expected_exit_code=int(entry["exit_code"]),
                expected_failure_ids=entry.get("expected_failure_ids", ()),
                reported_outcome=res["reported_outcome"],
                reported_failure_ids=res["reported_failure_ids"],
            )
            if diag["expected_outcome"] == "failure":
                failed_payload_tokens += p_tok
            if diag["diagnosis_correct"]:
                correct_count += 1
                if diag["expected_outcome"] == "failure":
                    correct_failed_count += 1
            if diag["missed_failure"]:
                missed_failures += 1
            if diag["missed_failure_outcome"]:
                missed_failure_outcome += 1
            if diag["missed_failure_ids"]:
                missed_failure_ids += 1
            if diag["false_pass"]:
                false_passes += 1
            if diag["false_failure"]:
                false_failures += 1

            warm_med_ms = percentile(warm_per_job[idx], 50.0)
            cold_med_ms = percentile(cold_per_job[idx], 50.0)
            wall_s = round((cold_med_ms if cold_med_ms is not None else (warm_med_ms or 0.0)) / 1000.0, 6)

            # Pilot accounting record: model and model-token counters stay None (never 0)
            # because no paid model calls were executed.
            acct = make_pilot_record(
                task=f"{pname}:{entry['lane']}:{entry['job_id']}",
                run=str(entry["run_id"]),
                attempt=int(entry.get("run_attempt", 1)),
                model=None,
                uncached_input_tokens=None,
                cached_input_tokens=None,
                output_tokens=None,
                retries=0,
                wall_s=wall_s,
                diagnosis_correct=diag["diagnosis_correct"],
                provider=pname,
                source_path=rel_path,
            )
            path_accounting.append(acct)
            all_accounting_records.append(acct)

            path_jobs.append({
                "run_id": entry["run_id"],
                "run_attempt": entry.get("run_attempt", 1),
                "head_sha": entry.get("head_sha"),
                "job_id": entry["job_id"],
                "lane": entry["lane"],
                "conclusion": entry["conclusion"],
                "exit_code": int(entry["exit_code"]),
                "file": entry["file"],
                "procedure": res["procedure"],
                "input_sha256": res["input_sha256"],
                "evidence_offsets": res["evidence_offsets"],
                "payload_tokens": p_tok,
                "payload_chars": p_chars,
                "payload_bytes": p_bytes,
                "warm_median_ms": warm_med_ms,
                "cold_median_ms": cold_med_ms,
                "diagnosis": diag,
                "accounting_record": acct,
            })

        acct_summary = summarize_pilot_records(path_accounting)
        cost_per_correct = round(payload_tokens_total / correct_count, 2) if correct_count > 0 else None
        cost_per_correct_failed = (
            round(failed_payload_tokens / correct_failed_count, 2) if correct_failed_count > 0 else None
        )
        paths_out[pname] = {
            "procedure": (
                dict(CURRENT_AGENT_PROCEDURE)
                if pname == "current_agent"
                else dict(ONE_OFF_PROCEDURE)
                if pname == "one_off_parser"
                else {"name": FAILURE_SUMMARY_NAME, "version": FAILURE_SUMMARY_VERSION}
            ),
            "model_calls_executed": False,
            "correct_diagnoses": correct_count,
            "total_jobs": len(preloaded),
            "correct_failed_diagnoses": correct_failed_count,
            "missed_failures": missed_failures,
            "missed_failure_outcome": missed_failure_outcome,
            "missed_failure_ids": missed_failure_ids,
            "false_passes": false_passes,
            "false_failures": false_failures,
            "payload_tokens_total": payload_tokens_total,
            "payload_chars_total": payload_chars_total,
            "payload_bytes_total": payload_bytes_total,
            "failed_jobs_payload_tokens": failed_payload_tokens,
            "cost_unit": f"payload_tokens ({counter.measure})",
            "cost_per_correct_diagnosis": cost_per_correct,
            "cost_per_correct_failed_diagnosis": cost_per_correct_failed,
            "latency_ms": {
                "cold": {
                    "samples": len(cold_samples_all),
                    "p50": percentile(cold_samples_all, 50.0),
                    "p95": percentile(cold_samples_all, 95.0),
                    "max": round(max(cold_samples_all), 4) if cold_samples_all else None,
                },
                "warm": {
                    "samples": len(warm_samples_all),
                    "p50": percentile(warm_samples_all, 50.0),
                    "p95": percentile(warm_samples_all, 95.0),
                    "max": round(max(warm_samples_all), 4) if warm_samples_all else None,
                },
            },
            "accounting_summary": {
                k: v for k, v in acct_summary.items() if k != "jobs"
            },
            "jobs": path_jobs,
        }

    # Add relative token-reduction ratios for readability.
    ca_tokens = paths_out["current_agent"]["payload_tokens_total"]
    for pname in PATH_ORDER:
        pt = paths_out[pname]["payload_tokens_total"]
        paths_out[pname]["reduction_vs_full_pct"] = (
            round((1.0 - pt / full_norm_tokens) * 100.0, 2) if full_norm_tokens else None
        )
        paths_out[pname]["reduction_vs_current_agent_pct"] = (
            round((1.0 - pt / ca_tokens) * 100.0, 2) if ca_tokens else None
        )

    distinct_runs = sorted({int(e["run_id"]) for e in manifest})
    failed_entries = [e for e in manifest if e["conclusion"] != "success" or int(e["exit_code"]) != 0]
    failed_jobs_total = len(failed_entries)
    failed_runs_total = len({int(e["run_id"]) for e in failed_entries})
    passing_jobs_total = len(manifest) - failed_jobs_total

    ca_cpd = paths_out["current_agent"]["cost_per_correct_diagnosis"]
    fs_cpd = paths_out["test_failure_summary"]["cost_per_correct_diagnosis"]
    ca_correct = paths_out["current_agent"]["correct_diagnoses"]
    smart_cpd = (failed_only_tail_tokens / ca_correct) if ca_correct > 0 else None
    raw_vs_fs_ratio = (ca_cpd / fs_cpd) if (ca_cpd is not None and fs_cpd) else None
    smart_vs_fs_ratio = (smart_cpd / fs_cpd) if (smart_cpd is not None and fs_cpd) else None

    job_attempt_word = "job attempt" if len(manifest) == 1 else "job attempts"
    cost_limitation = (
        f"Cost per correct diagnosis uses payload tokens as the cost unit "
        f"(total payload tokens across all {len(manifest)} {job_attempt_word} divided by correct diagnoses). "
        f"It excludes model turns, prompt caching, reasoning tokens, human review, and follow-up excerpt fetches."
    )
    if raw_vs_fs_ratio is not None and smart_vs_fs_ratio is not None and smart_cpd is not None:
        passing_word = "passing job" if passing_jobs_total == 1 else "passing jobs"
        cost_limitation += (
            f" Path (a)'s raw baseline charges the {BRIDGE_TAIL_CHARS:,}-character tail on all "
            f"{passing_jobs_total} {passing_word}, giving a {raw_vs_fs_ratio:.1f}x cost-per-correct-diagnosis "
            f"ratio vs Path (c) ({ca_cpd:.1f} vs {fs_cpd:.1f}); with Path (a)'s smart follow-up "
            f"(compact receipt on passing jobs, tail only on failed jobs: {failed_only_tail_tokens:,} total "
            f"tokens, {smart_cpd:.1f} per correct diagnosis), the ratio vs Path (c) is {smart_vs_fs_ratio:.1f}x."
        )

    suite_counts = sorted({len(e["expected_suites"]) for e in manifest if e.get("expected_suites")})
    if len(suite_counts) == 1:
        inventory_desc = f"the repository's {suite_counts[0]}-suite expected inventory"
    elif suite_counts:
        inventory_desc = "the manifest's expected Rust suite inventory"
    else:
        inventory_desc = "an expected Rust suite inventory when configured"

    failure_sig_groups: dict[tuple[str, ...], list[int]] = {}
    for e in failed_entries:
        sig = tuple(sorted(str(fid) for fid in e.get("expected_failure_ids", ())))
        failure_sig_groups.setdefault(sig, []).append(int(e["run_id"]))
    repeated_groups = [grp for grp in failure_sig_groups.values() if len(grp) > 1]
    separating_failed_jobs = sum(
        1
        for idx, e in enumerate(manifest)
        if (e["conclusion"] != "success" or int(e["exit_code"]) != 0)
        and len({paths_out[p]["jobs"][idx]["diagnosis"]["diagnosis_correct"] for p in PATH_ORDER}) > 1
    )
    self_history_runs = sorted({
        int(e["run_id"])
        for e in failed_entries
        if "ppm1" in str(e.get("head_branch") or "").lower()
        or any("test_failure_summary" in str(fid) for fid in e.get("expected_failure_ids", ()))
    })
    sample_parts = [
        f"Effective sample size is small: {failed_jobs_total} failed "
        f"{'job' if failed_jobs_total == 1 else 'jobs'} across {failed_runs_total} "
        f"{'run' if failed_runs_total == 1 else 'runs'}, with {separating_failed_jobs} failed "
        f"{'job' if separating_failed_jobs == 1 else 'jobs'} separating the three paths"
    ]
    if repeated_groups:
        sample_parts.append(
            f"{len(repeated_groups)} repeated failure-ID "
            f"{'group' if len(repeated_groups) == 1 else 'groups'} "
            f"({len(failure_sig_groups)} distinct failure-ID "
            f"{'set' if len(failure_sig_groups) == 1 else 'sets'} across {failed_jobs_total} failed jobs)"
        )
    if self_history_runs:
        runs_str = ", ".join(f"`{rid}`" for rid in self_history_runs)
        if len(self_history_runs) == 1:
            sample_parts.append(
                f"run {runs_str} is disjoint by run ID from PPM1 but comes from PPM1 branch history "
                f"and exercises the summarizer's own test suite"
            )
        else:
            sample_parts.append(
                f"runs {runs_str} are disjoint by run ID from PPM1 but come from PPM1 branch history "
                f"and exercise the summarizer's own test suite"
            )
    sample_limitation = "; ".join(sample_parts) + "."

    limitations = [
        "No paid model calls were executed (no claude -p / agy -p / OpenAI API calls). For Path (a) (current_agent), we measured the exact payload handed to the agent (compact counts/error receipt + 20,000-character bridge tail) and whether that payload contains the evidence required for a correct diagnosis (outcome and all failing IDs visible). Model input/cached/output tokens and USD spend are recorded as null (unknown), never 0.",
        f"Payload token counts use `{counter.measure}`" + (
            " (exact OpenAI o200k_base BPE)."
            if counter.exact_o200k
            else " because neither Python `tiktoken` nor Node `js-tiktoken` is installed locally (on the 33 PPM1 CI logs, `chars_div_4_ceil` tracked `o200k_base` within 3.5% on full logs and 4.5% on 20k tails). That calibration covers log text only; Path (c)'s payload is compact JSON, which likely tokenizes denser than 4 chars/token (raising Path (c)'s true token count relative to this estimate, though even near ~3 chars/token it remains below Path (b))."
        ),
        cost_limitation,
        "Cold latency measures end-to-end fresh Python process execution (`python -B -m scripts.chores.ppm_benchmark --cold-worker ...`), including interpreter startup, chore module imports, gzip decompression, normalization, parsing, and JSON serialization (`one_off_parser` shares the worker's chore imports with `test_failure_summary`, while `current_agent` additionally imports `clients.openai_mcp`). Warm latency measures repeated in-process normalization, parsing, and serialization over preloaded text.",
        f"Input asymmetry (suite inventory): only Path (c) (`test.failure_summary`) receives {inventory_desc}; passing Rust `cargo test` jobs depend on that extra input to return `pass` instead of `unknown` (`rust_inventory_unchecked`), while failed Rust jobs still return `failure` even when stopped early before all suites run.",
        f"Input asymmetry & filter scope for Path (b) (`one_off_parser`): unlike Paths (a) and (c), Path (b) does not receive job exit codes and relies solely on the approved {len(ONE_OFF_PREFIXES)}-prefix line filter from `docs/PPM_PILOT.md` (which omits `test ... FAILED` and `error[` lines). Consequently, Path (b) reports `unknown` on failed jobs whose filtered output lacks a failure marker and misses Rust failing IDs; a slightly extended filter (plus exit-code visibility) would likely close much of this gap.",
        sample_limitation,
    ]

    report = {
        "metadata": {
            "benchmark_version": BENCHMARK_VERSION,
            "manifest": str(mpath.relative_to(REPO_ROOT).as_posix()) if mpath.is_relative_to(REPO_ROOT) else str(mpath),
            "runs": len(distinct_runs),
            "run_ids": distinct_runs,
            "jobs": len(manifest),
            "failed_jobs": failed_jobs_total,
            "passing_jobs": passing_jobs_total,
            "tokenizer": counter.measure,
            "exact_o200k": counter.exact_o200k,
            "cost_unit": f"payload_tokens ({counter.measure})",
            "warm_passes": warm_passes,
            "cold_passes": cold_passes,
            "bridge_tail_chars": BRIDGE_TAIL_CHARS,
            "one_off_prefixes": list(ONE_OFF_PREFIXES),
        },
        "reference_payload_tokens": {
            "full_normalized_total": full_norm_tokens,
            "current_agent_compact_receipt_total": compact_receipt_tokens,
            "current_agent_bridge_tail_total": bridge_tail_tokens,
            "current_agent_failed_only_tail_total": failed_only_tail_tokens,
            "failure_summary_full_record_total": full_summary_record_tokens,
        },
        "paths": paths_out,
        "accounting_combined": {
            k: v for k, v in summarize_pilot_records(all_accounting_records).items() if k != "jobs"
        },
        "accounting_records": all_accounting_records,
        "limitations": limitations,
    }
    report["markdown"] = _render_markdown_report(report)
    return report


def write_benchmark_outputs(report: Mapping[str, Any], output_dir: Location) -> dict[str, Path]:
    """Write results.json, results.md, and accounting.jsonl into output_dir."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "results.json"
    md_path = out / "results.md"
    acct_path = out / "accounting.jsonl"

    json_body = {k: v for k, v in report.items() if k != "markdown"}
    json_path.write_text(json.dumps(json_body, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n")
    md_path.write_text(str(report["markdown"]), encoding="utf-8", newline="\n")
    acct_lines = [json.dumps(rec, allow_nan=False, ensure_ascii=True) for rec in report["accounting_records"]]
    acct_path.write_text("\n".join(acct_lines) + "\n", encoding="utf-8", newline="\n")
    return {"json": json_path, "markdown": md_path, "accounting": acct_path}


@header(
    "Three-path read-only PPM pilot benchmark (current_agent vs one_off_parser vs test_failure_summary) "
    "over unseen CI logs; writes full JSON report to log_path and optionally exports JSON/Markdown/JSONL to output_dir.",
    manifest="Path to unseen CI fixture manifest.json (defaults to scripts/chores/fixtures/ppm/benchmark_ci/manifest.json).",
    warm_passes="In-process warm timing passes per job for p50/p95 warm latency.",
    cold_passes="Fresh-process cold timing passes per job for p50/p95 cold latency (0 skips cold subprocess timing).",
    tokenizer="Payload token estimator: 'auto' (tiktoken o200k_base if installed else chars_div_4_ceil), 'o200k_base', or 'chars_div_4_ceil'.",
    output_dir="Optional directory to write results.json, results.md, and accounting.jsonl (omitted = strictly read-only).",
    log_dir=LOG_HELP,
)
def run_ppm_benchmark(
    manifest: Location | None = None,
    *,
    warm_passes: int = 20,
    cold_passes: int = 1,
    tokenizer: str = "auto",
    output_dir: Location | None = None,
    log_dir: Location | None = None,
) -> ChoreResult:
    """Replay unseen CI runs through current_agent, one_off_parser, and test_failure_summary."""
    run = Run("ppm-benchmark", log_dir)
    try:
        report = run_benchmark(
            manifest,
            warm_passes=warm_passes,
            cold_passes=cold_passes,
            tokenizer=tokenizer,
        )
        if output_dir is not None:
            written = write_benchmark_outputs(report, output_dir)
            run.lines.append(f"exported={written['json']} {written['markdown']} {written['accounting']}")

        json_body = {k: v for k, v in report.items() if k != "markdown"}
        run.write(json.dumps(json_body, ensure_ascii=True))

        meta = report["metadata"]
        p_ca = report["paths"]["current_agent"]
        p_oo = report["paths"]["one_off_parser"]
        p_fs = report["paths"]["test_failure_summary"]

        run.counts = {
            "runs": meta["runs"],
            "jobs": meta["jobs"],
            "failed_jobs": meta["failed_jobs"],
            "current_agent_correct": p_ca["correct_diagnoses"],
            "current_agent_missed": p_ca["missed_failures"],
            "current_agent_false_passes": p_ca["false_passes"],
            "current_agent_payload_tokens": p_ca["payload_tokens_total"],
            "one_off_correct": p_oo["correct_diagnoses"],
            "one_off_missed": p_oo["missed_failures"],
            "one_off_false_passes": p_oo["false_passes"],
            "one_off_payload_tokens": p_oo["payload_tokens_total"],
            "failure_summary_correct": p_fs["correct_diagnoses"],
            "failure_summary_missed": p_fs["missed_failures"],
            "failure_summary_false_passes": p_fs["false_passes"],
            "failure_summary_payload_tokens": p_fs["payload_tokens_total"],
        }
        for pname in PATH_ORDER:
            p = report["paths"][pname]
            run.lines.append(
                f"{pname}: correct={p['correct_diagnoses']}/{meta['jobs']} "
                f"missed={p['missed_failures']} false_pass={p['false_passes']} "
                f"tokens={p['payload_tokens_total']} cost/correct={p['cost_per_correct_diagnosis']} "
                f"cold_p50={p['latency_ms']['cold']['p50']}ms warm_p50={p['latency_ms']['warm']['p50']}ms"
            )
        return run.finish(
            f"{meta['runs']} unseen runs ({meta['jobs']} jobs, {meta['failed_jobs']} failed) | "
            f"correct: ca={p_ca['correct_diagnoses']} one_off={p_oo['correct_diagnoses']} "
            f"summary={p_fs['correct_diagnoses']}/{meta['jobs']} | "
            f"tokens: {p_ca['payload_tokens_total']} -> {p_fs['payload_tokens_total']}"
        )
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        run.fail("run_ppm_benchmark", str(exc))
        return run.finish(str(manifest or DEFAULT_MANIFEST))


if __name__ == "__main__":
    if "--cold-worker" in sys.argv[1:]:
        sys.exit(_cold_worker_main(sys.argv[1:]))
    cli(run_ppm_benchmark)
