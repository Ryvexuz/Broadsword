#!/usr/bin/env python3
"""Run every session-end gate with one command (read-only; it never fixes anything).

Gates, in order, one line each: `<name>: ok | FAIL | SKIPPED  <reason>`
  1. shadow_report      scripts/shadow_report.py --open      open shadow-only findings fail
  2. shadow_spotcheck   scripts/shadow_spotcheck.py --check  open spot checks (exit 1) or a malformed tsv (exit 2) fail; rows are listed
  3. ledger_check       scripts/ledger_check.py              the improvement ledger (nb-07)
  4. main_provenance    scripts/main_provenance.py           commits on main that skipped the queue (nb-10)
  5. sync_playbook      scripts/sync_playbook.py --check     the playbook copy is current
  6. records_updated    PROGRESS.md and LAB_LOG.md changed since --since (committed: commit time; uncommitted: file mtime)
  7. stale_tasks       running tasks fail on interrupted jobs or no commit or job for longer than --stale-hours
A child script that is missing is SKIPPED (not installed). shadow_report.py without an `--open` flag counts as not installed
too. A child that crashes, times out or cannot be started is FAIL. Last line: `session-end: ok`, `session-end: ok (N skipped: names)` or `session-end: N failing[, M skipped]`.
Exit 0 when nothing fails (SKIPPED does not fail), 1 otherwise, 2 for bad arguments.

Needs from the caller: --since (session start, UTC: YYYY-MM-DD or YYYY-MM-DDTHH:MM[:SS][Z]), --timeout-seconds (per child),
--stale-hours, and --max-pending-days (ledger_check requires it). main_provenance's `--since` is the last commit on main
before --since. Children run with the Broadsword root as working directory. The root is --root (default: this
script's project); the folders are fixed (state/tasks, state/jobs), not read from broadsword.toml. The local gates read
PROGRESS.md, LAB_LOG.md, state/tasks/*.task, state/jobs/*.rec, Git history and running jobs' process identities.
"""
import argparse
import datetime as dt
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OK, FAIL, SKIPPED = "ok", "FAIL", "SKIPPED"


def parse_since(text):
    """UTC epoch seconds for a date or datetime string."""
    s = text.strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date or datetime: {text!r}") from None
    if d.tzinfo is None:  # no offset given: UTC; an explicit offset such as +02:00 is honoured
        d = d.replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp())


def positive(kind):
    def conv(text):
        try:
            v = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
        if v <= 0:
            raise argparse.ArgumentTypeError("must be above 0")
        return v
    return conv


def tail(text, n=6):
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    return lines[-n:]


def run_child(cmd, cwd, timeout):
    """(exit code | None on timeout/start failure, output text, note). Output goes to a temp file so a stuck grandchild
    holding a pipe cannot block us after the kill."""
    with tempfile.TemporaryFile() as out:
        try:
            p = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except OSError as e:
            return None, "", f"could not start: {e}"
        try:
            code = p.wait(timeout=timeout)
            note = ""
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            p.kill()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            code, note = None, f"timed out after {timeout:g}s"
        out.seek(0)
        return code, out.read().decode("utf-8", "replace"), note


SPOTCHECK_DETAIL_LINES = 200  # shadow_spotcheck lists every open row; show them all (up to this many), not just the tail


def gate_script(root, name, extra, timeout, need_flag=None, detail_lines=6):
    path = os.path.join(root, "scripts", name)
    if not os.path.isfile(path):
        return SKIPPED, "not installed (scripts/%s missing)" % name, []
    if need_flag:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                if need_flag not in f.read():
                    return SKIPPED, f"not installed (scripts/{name} has no {need_flag})", []
        except OSError as e:
            return FAIL, f"cannot read scripts/{name}: {e}", []
    code, out, note = run_child([sys.executable, "-I", "-B", path, *extra], root, timeout)
    if code == 0:
        return OK, "", []
    if code is None:
        return FAIL, note, tail(out, detail_lines)
    return FAIL, f"exit {code}", tail(out, detail_lines)


GIT_TIMEOUT = [None]  # set from --timeout-seconds in main; every git call is bounded by it


def git(root, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        p = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=GIT_TIMEOUT[0])
    except subprocess.TimeoutExpired:
        return 124, "", f"git {args[0]} timed out after {GIT_TIMEOUT[0]:g}s"
    except OSError as e:
        return 127, "", f"cannot run git: {e}"
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def record_changed_at(root, name):
    """(epoch seconds of the file's latest change, error). One rule for both cases: the newest of its last
    commit time and, when it has uncommitted changes, its modification time."""
    code, status, err = git(root, "status", "--porcelain", "--", name)
    if code != 0:
        return None, f"git status failed: {err[:200]}"
    code, ct, err = git(root, "log", "-1", "--format=%ct", "--", name)
    if code != 0:
        return None, f"git log failed: {err[:200]}"
    latest = int(ct) if ct.isdigit() else 0
    if status:
        try:
            latest = max(latest, int(os.path.getmtime(os.path.join(root, name))))
        except OSError as e:
            return None, f"cannot stat {name}: {e}"
    return latest, None


def gate_records(root, since):
    missing, stale = [], []
    for name in ("PROGRESS.md", "LAB_LOG.md"):
        if not os.path.isfile(os.path.join(root, name)):
            missing.append(name)
            continue
        latest, err = record_changed_at(root, name)
        if err:
            return FAIL, err, []
        if latest < since:
            stale.append(name)
    if missing:
        return FAIL, "missing: " + ", ".join(missing), []
    if stale:
        return FAIL, "not changed since the session start: " + ", ".join(stale), []
    return OK, "", []


def read_kv(path):
    rec = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                k, sep, v = line.rstrip("\n").partition(" = ")
                if sep:
                    rec[k.strip()] = v
                elif line.rstrip("\n").endswith(" =") :
                    rec[line.rstrip("\n")[:-2].strip()] = ""
    except OSError:
        return None
    return rec


def as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def owner_gone(job):
    """Mirror the read-only recovery check. Never infer death from denied process access."""
    pid = as_int(job.get("pid"))
    start = as_int(job.get("pid_start"))
    if not 0 < pid <= 0xffffffff:
        return True
    if os.name == "nt":
        import ctypes as c
        kernel = c.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = c.c_void_p
        handle = c.c_void_p(kernel.OpenProcess(0x1000, False, pid))  # QUERY_LIMITED_INFORMATION
        if not handle:
            return c.get_last_error() == 87  # ERROR_INVALID_PARAMETER for a nonexistent PID
        try:
            code = c.c_uint32()
            if kernel.GetExitCodeProcess(handle, c.byref(code)) and code.value != 259:  # STILL_ACTIVE
                return True
            if start:
                times = [c.c_uint64() for _ in range(4)]
                if kernel.GetProcessTimes(handle, *map(c.byref, times)):
                    return times[0].value != start  # Windows creation FILETIME, as recorded by sys.rs
        finally:
            kernel.CloseHandle(handle)
    elif os.name == "posix":
        try:
            with open(f"/proc/{pid}/stat", "rb") as f:
                fields = f.read().rsplit(b") ", 1)[-1].split()  # after comm, fields 3 onward
            if len(fields) >= 20:
                return fields[0] in (b"Z", b"X", b"x") or (start > 0 and int(fields[19]) != start)
        except FileNotFoundError:
            if os.path.exists("/proc/self/stat"):
                return True
        except (OSError, ValueError):
            pass
        try:
            os.kill(pid, 0)  # POSIX existence check, no signal delivered
        except ProcessLookupError:
            return True
        except (OSError, OverflowError):
            pass
    return False


def gate_stale(root, stale_hours, now):
    tdir = os.path.join(root, "state", "tasks")
    jdir = os.path.join(root, "state", "jobs")
    if not os.path.isdir(tdir):
        return SKIPPED, "no state/tasks folder", []
    last_job, running_jobs = {}, {}
    if os.path.isdir(jdir):
        for n in os.listdir(jdir):
            if not n.endswith(".rec"):
                continue
            r = read_kv(os.path.join(jdir, n))
            if r and r.get("task"):
                t = max(as_int(r.get("started")), as_int(r.get("ended")))
                last_job[r["task"]] = max(last_job.get(r["task"], 0), t)
                if r.get("status") == "running":
                    running_jobs.setdefault(r["task"], []).append((n, r))
    stale, errors = [], []
    for n in sorted(os.listdir(tdir)):
        if not n.endswith(".task"):
            continue
        r = read_kv(os.path.join(tdir, n))
        if r is None:
            errors.append(f"{n}: unreadable")
            continue
        if r.get("status") != "running":
            continue
        tid = r.get("id") or n[:-5]
        for name, job in running_jobs.get(tid, ()):
            # A job can publish its result and exit between directory scan and liveness check.
            if owner_gone(job) and read_kv(os.path.join(jdir, name)) == job:
                errors.append(f"{tid}: interrupted job {name[:-4]} still marked running")
        last = max(as_int(r.get("started")), as_int(r.get("created")), last_job.get(tid, 0))
        wt = r.get("worktree", "")
        if wt and r.get("base") and not r.get("worktree_removed"):
            wpath = os.path.join(root, wt)
            if os.path.isdir(wpath):
                # newest commit beyond the base (base may be a commit id or a branch name; if it does not
                # resolve, git fails and no commit time is counted)
                code, ct, _ = git(wpath, "log", "-1", "--format=%ct", f"{r.get('base', '')}..HEAD")
                if code == 0:
                    last = max(last, as_int(ct))
        age_h = (now - last) / 3600.0
        if last == 0 or age_h > stale_hours:
            stale.append(f"{tid} ({r.get('title', '')[:60]}): no commit or job for {age_h:.1f}h")
    if errors:
        return FAIL, "; ".join(errors), stale
    if stale:
        return FAIL, f"{len(stale)} running task(s) idle over {stale_hours:g}h", stale
    return OK, "", []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", required=True, type=parse_since, help="session start, UTC (YYYY-MM-DD or YYYY-MM-DDTHH:MM[:SS]Z)")
    ap.add_argument("--timeout-seconds", required=True, type=positive(float), help="each child script gets at most this long")
    ap.add_argument("--stale-hours", required=True, type=positive(float), help="a running task idle longer than this fails")
    ap.add_argument("--max-pending-days", required=True, type=positive(int), help="passed to ledger_check.py")
    ap.add_argument("--root", default=os.path.dirname(HERE), help="the Broadsword root; default: this script's project")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    since_date = dt.datetime.fromtimestamp(args.since, dt.timezone.utc).date().isoformat()
    t = args.timeout_seconds
    GIT_TIMEOUT[0] = t

    results = [("shadow_report", *gate_script(root, "shadow_report.py", ["--root", root, "--open"], t, "--open"))]
    results.append(("shadow_spotcheck", *gate_script(root, "shadow_spotcheck.py", ["--check", "--root", root], t,
                    "--check", SPOTCHECK_DETAIL_LINES)))
    results.append(("ledger_check", *gate_script(root, "ledger_check.py",
                    ["--since", since_date, "--max-pending-days", str(args.max_pending_days)], t)))
    code, base, err = git(root, "rev-list", "-1", f"--before={args.since}", "main")
    if code == 0 and base:
        results.append(("main_provenance", *gate_script(root, "main_provenance.py",
                        ["--since", base, "--root", root], t)))
    else:
        results.append(("main_provenance", FAIL, "no commit on main before --since" if code == 0 else f"git failed: {err[:200]}", []))
    results.append(("sync_playbook", *gate_script(root, "sync_playbook.py", ["--check"], t)))
    results.append(("records_updated", *gate_records(root, args.since)))
    results.append(("stale_tasks", *gate_stale(root, args.stale_hours, time.time())))

    for name, status, reason, detail in results:
        print(f"{name}: {status}" + (f"  {reason}" if reason else ""))
        for d in detail:
            print(f"    {d}")
    failing = sum(1 for r in results if r[1] == FAIL)
    skipped = [r[0] for r in results if r[1] == SKIPPED]
    if failing:
        print(f"session-end: {failing} failing" + (f", {len(skipped)} skipped" if skipped else ""))
    elif skipped:
        print(f"session-end: ok ({len(skipped)} skipped: {', '.join(skipped)})")
    else:
        print("session-end: ok")
    return 1 if failing else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:  # never a traceback-only exit: report it as a failure
        print(f"session-end: 1 failing  (internal error: {e})")
        sys.exit(1)
