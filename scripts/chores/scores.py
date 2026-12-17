"""Compare observed job outcomes around each tool's first commit."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shlex
from statistics import median
import subprocess
from typing import Any, NamedTuple

from ._common import ChoreResult, LOG_HELP, Location, Run, cli, header
from ._ledger import source_hash
from ._ranges import RESAMPLES, SMALL, Range, bootstrap, median_range, rate_difference, wilson
from .usage import LIVE_TARGET
from ._reports import REVIEW, Folded, fold, ledger, report


def _stamp(text: str) -> datetime:
    stamp = datetime.fromisoformat(text)
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _module(kind: str) -> str:
    from . import api

    name = kind.replace("-", "_")
    if name in {"cargo_test", "cargo_clippy", "cargo_build", "cargo_check"}:
        return "cargo"
    fn = getattr(api, name, None)
    return fn.__module__.split(".")[-1] if callable(fn) else name


def _landing(run: Run, repo: Location, kind: str, overrides: dict[str, str]) -> str | None:
    if kind in overrides:
        return overrides[kind]
    path = "scripts/chores/" + _module(kind) + ".py"
    result = run.command("landing", ["git", "--literal-pathspecs", "log", "--diff-filter=A",
                                     "--format=%aI", "--", path], repo, separate=True)
    dates = result.stdout.splitlines()
    return dates[-1] if dates else None


def _deduplicate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Live jobs may share a log. Prefer them over archived copies, then
    # prefer launch evidence and shallower paths over embedded receipts.
    paths, digests = set(), set()
    unique = []
    def priority(row):
        return (bool(row.get("backfilled")), row.get("exit_code") is None,
                len(Path(row.get("log_path") or "").parts))

    for row in sorted(rows, key=priority):
        path = Path(row["log_path"]).absolute() if row.get("log_path") else None
        digest = row.get("log_sha256")
        if path and not digest:
            try:
                digest = source_hash(path)
            except OSError:
                pass  # old receipts may no longer exist
        if row.get("backfilled") and (path in paths or digest in digests):
            continue
        if path:
            paths.add(path)
        if digest:
            digests.add(digest)
        unique.append(row)
    return unique


def _runs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each bs-cargo invocation creates one unique log shared by both phases."""
    runs = []
    phases = defaultdict(dict)
    for row in rows:
        if (row.get("chore_type") == "cargo-test" and row.get("log_path")
                and row.get("phase") in {"compile", "run"}):
            phases[row["log_path"]][row["phase"]] = row
        else:
            runs.append(row)
    for pair in phases.values():
        if len(pair) == 1:  # failed compilation or a partial ledger
            runs.extend(pair.values())
            continue
        build, test = pair["compile"], pair["run"]
        seconds = [build.get("wall_s"), test.get("wall_s")]
        runs.append(dict(test, wall_s=sum(seconds) if None not in seconds else None))
    return runs


def _outcome(row: dict[str, Any]) -> bool | None:
    verdict = (row.get("result") or "").lower()
    if row.get("exit_code"):
        return False
    if verdict in {"pass", "success", "ok", "fail", "failed", "error", "changes", "blocked"}:
        return verdict in {"pass", "success", "ok"}
    if not verdict and row.get("exit_code") == 0:
        return True
    return None


def _tokens(row: dict[str, Any]) -> int | None:
    usage = row.get("tokens") or {}
    if usage.get("input") is not None and usage.get("output") is not None:
        return usage["input"] + usage["output"]
    return None


def _uncached(row: dict[str, Any]) -> int | None:
    usage = row.get("tokens") or {}
    if usage.get("input") is not None and usage.get("cached") is not None:
        return usage["input"] - usage["cached"]
    return None


def _stats(kind: str, landed: str | None, period: str, rows: list[dict[str, Any]]) -> str:
    wall = [r["wall_s"] for r in rows if r.get("wall_s") is not None]
    tokens = [t for t in map(_tokens, rows) if t is not None]
    outcomes = [o for o in map(_outcome, rows) if o is not None]
    seconds = f"{median(wall):,.3f}" if wall else "—"
    total = f"{median(tokens):,}" if tokens else "—"
    rate = f"{sum(outcomes)/len(outcomes):.1%}" if outcomes else "—"
    return f"| {kind} | {landed or '—'} | {period} | {len(rows)} | {seconds} | {total} | {rate} |"


# Agent job medians: name, value of one row, format. Success is a rate, not a median.
_MEASURES: list[tuple[str, Callable[[dict[str, Any]], Any], str]] = [
    ("tokens", _tokens, ",.0f"), ("uncached", _uncached, ",.0f"),
    ("cached", lambda r: (r.get("tokens") or {}).get("cached"), ",.0f"),
    ("output", lambda r: (r.get("tokens") or {}).get("output"), ",.0f"),
    ("turns", lambda r: r.get("turns"), ",.1f"), ("wall_s", lambda r: r.get("wall_s"), ",.1f")]
_FORMATS = {name: fmt for name, _, fmt in _MEASURES} | {"success": ".1%", "per_success": ",.0f"}
_COLUMNS = [name for name, _, _ in _MEASURES] + ["success", "per_success"]
_DELTAS = ["tokens", "uncached", "turns", "wall_s", "success", "per_success"]
_RANGES = (f"Brackets give 95% ranges. Medians use the distribution-free order-statistic range, success "
           f"uses the Wilson interval, and tokens per success and every delta (except success, which uses "
           f"Newcombe's interval) use a bootstrap of {RESAMPLES} resamples from a fixed seed, so a ledger "
           f"always gives the same report. Fewer than {SMALL} values give no 95% range and show "
           f"[n<{SMALL}]: such a figure is inconclusive, not a result.")


class _Measure(NamedTuple):
    value: float | None
    range: Range | None
    sample: list[Any]


def _numbers(rows: list[dict[str, Any]], value: Callable[[dict[str, Any]], Any]) -> list[float]:
    return [v for v in map(value, rows) if isinstance(v, (int, float)) and not isinstance(v, bool)]


def _pairs(rows: list[dict[str, Any]]) -> list[tuple[int, bool]]:
    """(tokens, succeeded) of rows with both known: tokens per success uses one set of rows."""
    return [(t, o) for t, o in ((_tokens(r), _outcome(r)) for r in rows) if t is not None and o is not None]


def _per_success(pairs: list[tuple[int, bool]]) -> float | None:
    wins = sum(o for _, o in pairs)
    return sum(t for t, _ in pairs) / wins if wins else None


def _per_success_gap(used: list[tuple[int, bool]], other: list[tuple[int, bool]]) -> float | None:
    a, b = _per_success(used), _per_success(other)
    return None if a is None or b is None else a - b


def _median_gap(used: list[float], other: list[float]) -> float:
    return median(used) - median(other)


def _summary(rows: list[dict[str, Any]]) -> dict[str, _Measure]:
    result = {}
    for name, value, _ in _MEASURES:
        values = _numbers(rows, value)
        result[name] = _Measure(median(values) if values else None, median_range(values), values)
    outcomes = [o for o in map(_outcome, rows) if o is not None]
    result["success"] = _Measure(sum(outcomes) / len(outcomes) if outcomes else None,
                                 wilson(sum(outcomes), len(outcomes)), outcomes)
    pairs = _pairs(rows)
    result["per_success"] = _Measure(_per_success(pairs), bootstrap(_per_success, pairs), pairs)
    return result


def _span(span: Range | None, n: int, fmt: str) -> str:
    if span:
        return f" [{format(span[0], fmt)} to {format(span[1], fmt)}]"
    return f" [n<{SMALL}]" if n < SMALL else " [no range]"


def _cells(stats: dict[str, _Measure]) -> list[str]:
    return ["—" if m.value is None else format(m.value, _FORMATS[name]) + _span(m.range, len(m.sample), _FORMATS[name])
            for name, m in ((name, stats[name]) for name in _COLUMNS)]


def _difference(name: str, used: dict[str, _Measure], other: dict[str, _Measure]) -> tuple[str, Range | None]:
    """Used minus not used, with its 95% range."""
    a, b = used[name], other[name]
    if a.value is None or b.value is None:
        return "—", None
    gap = a.value - b.value
    if name == "success":
        span = rate_difference(sum(a.sample), len(a.sample), sum(b.sample), len(b.sample))
        if span is None:
            return "—", None
        return f"{gap * 100:+.1f} pp [{span[0] * 100:+.1f} to {span[1] * 100:+.1f}]", span
    if name == "per_success":
        span = bootstrap(_per_success_gap, a.sample, b.sample)
    else:
        span = bootstrap(_median_gap, a.sample, b.sample)
    fmt = "+" + _FORMATS[name]
    text = format(gap, fmt) + (f" ({gap / b.value:+.1%})" if b.value else "")
    return text + _span(span, min(len(a.sample), len(b.sample)), fmt), span


def _read(used: dict[str, _Measure], other: dict[str, _Measure], spans: dict[str, Range | None]) -> str:
    """Plain reading of tokens per success (the ledger's headline measure) and success."""
    if min(len(used["per_success"].sample), len(other["per_success"].sample)) < SMALL:
        return f"inconclusive: under {SMALL} jobs with tokens and outcome in an arm"
    span = spans["per_success"]
    if span is None:
        return "inconclusive: no range for tokens per success"
    text = ("fewer tokens per success when used" if span[1] < 0 else
            "more tokens per success when used" if span[0] > 0 else
            "inconclusive: tokens per success range includes 0")
    rate = spans["success"]
    if rate and (rate[0] > 0 or rate[1] < 0):
        text += "; success " + ("higher" if rate[0] > 0 else "lower") + " when used"
    return text


def _agent_job(row: dict[str, Any]) -> bool:
    """A model run, as opposed to a bs-cargo or bs-lock command row."""
    return "scripts_called" in row or _tokens(row) is not None


def _duration(text: str) -> timedelta:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smhd])\s*", str(text))
    if not match:
        raise ValueError(f"window {text!r}: expected a number and s, m, h or d, such as 4h")
    return timedelta(**{dict(s="seconds", m="minutes", h="hours", d="days")[match[2]]: float(match[1])})


def _bounds(since: str | None, until: str | None, window: str | None) -> tuple[datetime | None, datetime | None]:
    start = _stamp(since) if since else None
    end = _stamp(until) if until else None
    if window:
        if start and end:
            raise ValueError("give at most two of since, until and window")
        if start:
            end = start + _duration(window)
        else:
            end = end or datetime.now(timezone.utc)
            start = end - _duration(window)
    return start, end


def _within(row: dict[str, Any], start: datetime | None, end: datetime | None) -> bool:
    try:
        stamp = _stamp(row["ts"])
    except (KeyError, TypeError, ValueError):
        return False
    return (start is None or stamp >= start) and (end is None or stamp < end)


def _stratum(row: dict[str, Any]) -> tuple[str, str]:
    return fold(row.get("chore_type")) or "unknown", fold(row.get("agent")) or "—"


_MEDIAN_HEADS = ("Median tokens | Median uncached | Median cached | Median output | Median turns "
                 "| Median wall (s) | Success | Tokens per success")


def _window(rows: list[dict[str, Any]], start: datetime | None, end: datetime | None) -> list[str]:
    jobs = [r for r in rows if _agent_job(r) and _within(r, start, end)]
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    names: dict[str, str] = {}
    for row in jobs:
        kind, agent = _stratum(row)
        names.setdefault(kind, row.get("chore_type") or "unknown")
        groups[(kind, agent)].append(row)
        groups[(kind, "all")].append(row)
        if kind.startswith("writer"):
            groups[("writer-*", agent)].append(row)
            groups[("writer-*", "all")].append(row)
        groups[("all", "all")].append(row)
    names.update({"writer-*": "writer-* (all writer types)", "all": "all agent jobs"})
    span = f"{start.isoformat() if start else 'start of ledger'} to {end.isoformat() if end else 'now'}"
    lines = ["", "## Window", "",
             f"Agent jobs (rows with token counts or scripts_called) from {span}, end exclusive. "
             "Chore types and agents group without regard to case. Tokens are input plus output; uncached "
             "is input minus cached; output already includes reasoning. Tokens per success is the sum of "
             "tokens over jobs with both tokens and a known outcome, divided by those jobs' successes. "
             "Rows that pool agents or chore types mix CLIs whose turns differ in meaning.", "",
             _RANGES, "",
             f"| Chore | Agent | Jobs | {_MEDIAN_HEADS} |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    def order(key: tuple[str, str]) -> tuple[int, str, int, str]:
        kind, agent = key
        return (kind == "all", "~" if kind == "writer-*" else kind, agent == "all", agent)
    for (kind, agent), members in sorted(groups.items(), key=lambda item: order(item[0])):
        if agent == "all" and kind != "all" and len({fold(r.get("agent")) for r in members}) < 2:
            continue  # the single agent row already shows it
        if kind == "writer-*" and len({fold(r.get("chore_type")) for r in members}) < 2:
            continue  # the single writer type row already shows it
        lines.append(f"| {names[kind]} | {agent} | {len(members)} | " + " | ".join(_cells(_summary(members))) + " |")
    return lines


def _load(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    text = str(value)
    if not text.lstrip().startswith(("{", "[")):
        text = Path(value).expanduser().read_text(encoding="utf-8")
    return json.loads(text)


def _commit_date(run: Run, repo: Location, commit: str) -> str | None:
    """Committer date of commit in repo. None when repo lacks it (not fetched, or another
    repository's commit): the stage then shows as pending and the run still succeeds."""
    argv = ["git", "show", "-s", "--format=%cI", "--end-of-options", commit, "--"]
    run.write(f"\n[stage landing] $ {shlex.join(argv)}")
    try:
        out = subprocess.run(argv, cwd=repo, capture_output=True, text=True, timeout=60,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as exc:
        run.write(str(exc))
        return None
    run.write((out.stdout + out.stderr).rstrip() + f"\n[stage landing] exit {out.returncode}")
    return (out.stdout.strip() or None) if out.returncode == 0 else None


def _stage_list(run: Run, repo: Location, stages: Any) -> list[dict[str, Any]]:
    data = _load(stages)
    if isinstance(data, dict):
        data = data.get("stages")
    if not isinstance(data, list) or not all(isinstance(s, dict) and s.get("stage") is not None for s in data):
        raise ValueError("stages: expected a list of objects with stage, commit, landed_at and marks")
    result = []
    for position, spec in enumerate(data):
        marks = spec.get("marks") or []
        if isinstance(marks, str):
            marks = [marks]
        landed = spec.get("landed_at")
        commit = spec.get("commit")
        unresolved = False
        if not landed and commit:
            landed = _commit_date(run, repo, str(commit))
            unresolved = landed is None
        result.append(dict(spec, marks=[str(m) for m in marks], landed_at=landed, unresolved=unresolved,
                           position=position, start=_stamp(landed) if landed else None))
    result.sort(key=lambda s: (s["start"] is None, s["start"] or datetime.min.replace(tzinfo=timezone.utc)))
    return result


def _uses(row: dict[str, Any], marks: list[str]) -> bool | None:
    called = row.get("scripts_called")
    if not isinstance(called, list):
        return None
    names = {fold(c) for c in called}
    return any(fold(m) in names or any(n.startswith(fold(m) + " ") for n in names) for m in marks)


def _staged(run: Run, repo: Location, stages: Any, rows: list[dict[str, Any]],
            start: datetime | None, end: datetime | None) -> list[str]:
    plan = _stage_list(run, repo, stages)
    jobs = [r for r in rows if _agent_job(r) and _within(r, start, end)]
    names: dict[str, str] = {}
    for row in jobs:
        names.setdefault(_stratum(row)[0], row.get("chore_type") or "unknown")
    order = "; ".join(f"{s['stage']}" + (f" {s['name']}" if s.get("name") else "")
                      for s in sorted(plan, key=lambda s: s["position"]))
    lines = ["", "## Staged rollout", "",
             "Ideas, variations and the revised stage order with its reasons: [ideas-ledger.md](ideas-ledger.md) "
             f"(Revised stage order). Stage order in this plan file: {order}.", "",
             "Each stage covers agent jobs from its landing until the next stage lands, inside any window. "
             "Rows are per chore type and agent, because CLIs count turns differently and job types differ "
             "by an order of magnitude. Used means scripts_called names one of the stage's marks; unknown "
             "means the row has no scripts_called (older rows, or no transcript). A stage without marks, "
             "such as Stage 0 (measurement), is the baseline and has no used split. Deltas are used minus "
             "not used within one chore type and agent; there is no pooled delta. Tokens per success is "
             "the sum of tokens over jobs with both tokens and a known outcome, divided by their successes. "
             "Pending means the stage has no landing yet; pending (commit not found) means its commit is "
             "not in this repository.", "",
             _RANGES, "",
             f"| Stage | Commit | Landed | Chore | Agent | Group | Jobs | {_MEDIAN_HEADS} | Δ tokens "
             "| Δ uncached | Δ turns | Δ wall (s) | Δ success | Δ tokens per success | Read |",
             "|---|---|---|---|---|---|---:|" + "---:|" * 8 + "---:|" * 6 + "---|"]
    none = ["—"] * len(_COLUMNS)
    blank = ["—"] * (len(_DELTAS) + 1)
    def line(head: str, kind: str, agent: str, label: str, group: list[Any], cells: list[str], tail: list[str]) -> str:
        return " | ".join([head, kind, agent, label, str(len(group))] + cells + tail) + " |"
    for i, stage in enumerate(plan):
        landed = stage["landed_at"] or ("pending (commit not found)" if stage["unresolved"] else "pending")
        head = f"| {stage['stage']} | {str(stage.get('commit') or '—')[:12]} | {landed}"
        if stage["start"] is None:
            lines.append(line(head, "—", "—", "—", [], none, blank))
            continue
        later = next((s["start"] for s in plan[i + 1:] if s["start"] and s["start"] > stage["start"]), None)
        members = [r for r in jobs if _within(r, stage["start"], later)]
        run.counts["staged_jobs"] = run.counts.get("staged_jobs", 0) + len(members)
        strata: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for row in members:
            strata[_stratum(row)].append(row)
        if not strata:
            lines.append(line(head, "—", "—", "baseline" if not stage["marks"] else "—", [], none, blank))
        for (kind, agent), group in sorted(strata.items()):
            if not stage["marks"]:
                lines.append(line(head, names[kind], agent, "baseline", group, _cells(_summary(group)), blank))
                continue
            split: dict[bool | None, list[dict[str, Any]]] = {True: [], False: [], None: []}
            for row in group:
                split[_uses(row, stage["marks"])].append(row)
            used, other = _summary(split[True]), _summary(split[False])
            tail = blank[:-1] + ["inconclusive: an arm has no jobs"]
            if split[True] and split[False]:
                spans: dict[str, Range | None] = {}
                texts = []
                for name in _DELTAS:
                    text, spans[name] = _difference(name, used, other)
                    texts.append(text)
                tail = texts + [_read(used, other, spans)]
            lines.append(line(head, names[kind], agent, "used", split[True], _cells(used), tail))
            lines.append(line(head, names[kind], agent, "not used", split[False], _cells(other), blank))
            if split[None]:
                lines.append(line(head, names[kind], agent, "unknown", split[None], _cells(_summary(split[None])), blank))
        if not stage["marks"] and len(strata) > 1:
            lines.append(line(head, "all agent jobs", "all", "baseline", members, _cells(_summary(members)), blank))
    return lines


@header("Counts included runs, chore types, known landing dates and archived duplicates, plus window_jobs "
        "and staged_jobs when those sections are requested. Key lines give the report.",
        target="Read " + LIVE_TARGET, repo="Broadsword checkout for git log.",
        landed="Override chore types with ISO dates or timestamps in a JSON object or JSON file.",
        output="Markdown destination.",
        since="Window start (ISO date or timestamp, naive means UTC). Adds a Window section with medians "
        "by chore type and agent with 95% ranges, and limits the Staged rollout section.",
        until="Window end, exclusive. Same format as since.",
        window="Window length such as 4h, 90m or 1d. Counts back from until (default now), or forward from since.",
        stages="Staged rollout plan: a JSON list, or an object with a stages list, inline or in a file. "
        "Each stage has stage, commit, landed_at (defaults to the commit date in repo) and marks: "
        "scripts_called names (such as find-repeats or python -m scripts.chores.ci) that show a job used it. "
        "No marks makes a baseline row. Rows are per chore type and agent, with 95% ranges, "
        "tokens per success and a plain reading; an unresolvable commit shows as pending.",
        log_dir=LOG_HELP)
def scoreboard(*, target: Location | None = None, repo: Location = ".",
               landed: dict[str, str] | Location | None = None, output: Location = REVIEW + "/feed/scoreboard.md",
               since: str | None = None, until: str | None = None, window: str | None = None,
               stages: list[Any] | dict[str, Any] | Location | None = None,
               log_dir: Location | None = None) -> ChoreResult:
    """Report runs, median seconds and tokens, and success rates before and after each module landed.
    Optional sections summarize agent jobs over a time window and per rollout stage."""
    run = Run("scoreboard", log_dir)
    try:
        if landed is not None and not isinstance(landed, dict):
            text = str(landed)
            if not text.lstrip().startswith("{"):
                text = Path(landed).expanduser().read_text(encoding="utf-8")
            landed = json.loads(text)
            if not isinstance(landed, dict):
                raise ValueError("expected a chore-to-date map")
        raw = ledger(run, target)
        receipts = _deduplicate(raw)
        rows = _runs(receipts)
        folded = Folded()
        for row in rows:
            folded.add(row.get("chore_type") or "unknown", row)
        groups = folded.shown()
        duplicates = len(raw) - len(receipts)
        run.counts.update(runs=len(rows), types=len(groups), landed=0, duplicates=duplicates)
        lines = ["# Chore scoreboard", "",
                 "After includes the first module commit’s author date or supplied landing timestamp. Naive dates use UTC. "
                 "Unsplit means no known landing date. Cargo test phases sharing a log count once with combined wall time.",
                 "Tokens are input plus output. Medians omit missing measurements. Success counts pass, success or ok "
                 "with no failing exit. CHANGES and BLOCKED count as unsuccessful. Unknown outcomes are omitted.",
                 f"Excluded {duplicates} backfill copies by path or SHA-256. The ledger is unchanged.", "",
                 "| Chore | Landed | Period | Runs | Median wall (s) | Median tokens | Success |",
                 "|---|---|---|---:|---:|---:|---:|"]
        overrides = {fold(k): v for k, v in (landed or {}).items()}
        for kind, jobs in sorted(groups.items()):
            date = _landing(run, repo, fold(kind), overrides)
            if not date:
                lines.append(_stats(kind, None, "Unsplit", jobs))
                continue
            run.counts["landed"] += 1
            cutoff = _stamp(date)
            before, after = [], []
            for row in jobs:
                (before if _stamp(row["ts"]) < cutoff else after).append(row)
            lines.append(_stats(kind, date, "Before", before))
            lines.append(_stats(kind, date, "After", after))
        start, end = _bounds(since, until, window)
        if since or until or window:
            lines += _window(rows, start, end)
            run.counts["window_jobs"] = sum(1 for r in rows if _agent_job(r) and _within(r, start, end))
        if stages is not None:
            lines += _staged(run, repo, stages, rows, start, end)
        report(run, output, lines)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        run.fail("scoreboard", str(exc))
    return run.finish(f"{run.counts.get('runs', 0)} runs | {run.counts.get('types', 0)} chore types")


if __name__ == "__main__":
    cli(scoreboard)
