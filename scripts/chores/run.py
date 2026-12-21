"""Stage 5: multi-step runner. One call runs a short Python script with the scripts.chores API pre-imported."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import traceback
import types
from typing import Any, Mapping

from ._common import ChoreResult, Location, header

SPILL_CHARS = 6000  # ~1500 tokens; override with --spill-chars or BS_RUN_SPILL_CHARS
HEAD_CHARS = 1500
TAIL_CHARS = 1500
TIMEOUT_EXIT = 124
_CHILD_ENV = "BS_RUN_CHILD"
_CHILD_GRACE_S = 5.0

_OUTPUT = ("Only what the script prints (stdout) is returned; chore results are ChoreResult dicts and print "
           "nothing unless the script prints them. On a script error the captured stdout is followed by "
           "\"RUN ERROR | <type>: <message>\" and the last traceback frames inside the script, and the exit "
           "code is the script's SystemExit code (1 for an uncaught exception, 128+signal when killed). "
           "Output longer than the spill threshold (default 6000 characters) is written to log_path and only "
           "its first ~1500 and last ~1500 characters are printed, with "
           "\"... [spilled N chars; full output: <path>]\" between them. A timeout kills the script's process "
           "group and prints \"RUN TIMEOUT | <S>s\" (exit 124). CLI exit 2 for invalid options or an "
           "unreadable script. Executables scripts/chores/bin/bs-run and 'scripts/chores/bin/bs run'.")

_STUB = """Helpers pre-imported in the script:
  every scripts.chores API callable: wait_for, verify, bs_code, bs_cargo, bs_lock, check_suite,
    test_failure_summary, ci_status, ... (see scripts/chores/api.pyi)
  code.outline(file), code.read(file, symbol=NAME | lines='A:B'), code.find(query, kind='any'|'def', limit=N),
    code.callers(name), code.sig(name), code.root='.'   # Stage 2 bs code, returns ChoreResult
  compact(result) -> str   # a ChoreResult as its CLI would print it (key_lines, else summary); other values str()
  show(result)             # print(compact(result))
  chores                   # the scripts.chores.api module
Scripts run with cwd unchanged, __name__ == '__main__' and sys.argv == [script, *extra args]."""


class _Code:
    """code.outline/read/find/callers/sig: thin wrappers over bs_code."""

    def __init__(self) -> None:
        self.root: Location = "."

    def _call(self, action: str, target: Location, **kw: Any) -> ChoreResult:
        from .code import bs_code
        kw.setdefault("root", self.root)
        return bs_code(action, target, **kw)

    def outline(self, file: Location, *, root: Location | None = None) -> ChoreResult:
        return self._call("outline", file, **({} if root is None else {"root": root}))

    def read(self, file: Location, *, symbol: str | None = None, lines: str | None = None,
             root: Location | None = None) -> ChoreResult:
        return self._call("read", file, symbol=symbol, lines=lines, **({} if root is None else {"root": root}))

    def find(self, query: str, *, kind: str = "any", limit: int | None = None,
             root: Location | None = None) -> ChoreResult:
        return self._call("find", query, kind=kind, limit=limit, **({} if root is None else {"root": root}))

    def callers(self, name: str, *, limit: int | None = None, root: Location | None = None) -> ChoreResult:
        return self._call("callers", name, limit=limit, **({} if root is None else {"root": root}))

    def sig(self, name: str, *, limit: int | None = None, root: Location | None = None) -> ChoreResult:
        return self._call("sig", name, limit=limit, **({} if root is None else {"root": root}))


def compact(result: Any) -> str:
    """A ChoreResult as compact text (its key_lines, or its summary), anything else as str()."""
    if isinstance(result, Mapping) and "summary" in result and "key_lines" in result:
        lines = [str(line) for line in (result.get("key_lines") or [])]
        summary = str(result.get("summary") or "")
        if summary and not lines:
            lines = [summary]
        return "\n".join(lines) if lines else summary
    if isinstance(result, (dict, list)):
        return json.dumps(result, ensure_ascii=True, default=str)
    return str(result)


def show(result: Any) -> None:
    print(compact(result))


def helpers() -> dict[str, Any]:
    from . import api
    names = dict(vars(api))
    env: dict[str, Any] = {k: v for k, v in names.items() if not k.startswith("_")}
    env.update(chores=api, code=_Code(), compact=compact, show=show)
    return env


def _script_traceback(exc: BaseException, filename: str) -> list[str]:
    frames = [f for f in traceback.extract_tb(exc.__traceback__) if f.filename == filename]
    lines = ["Traceback (script frames):"] if frames else []
    for f in frames[-6:]:
        lines.append(f"  line {f.lineno}, in {f.name}")
        if f.line:
            lines.append(f"    {f.line}")
    lines.append(f"{type(exc).__name__}: {exc}")
    return lines


class _Tee(io.TextIOBase):
    """Script stdout: passed straight through to the real stdout (so a killed script's output survives)
    while counting characters."""

    def __init__(self, target: Any) -> None:
        self.target = target
        self.chars = 0
        self.last = "\n"

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        if text:
            self.chars += len(text)
            self.last = text[-1]
        self.target.write(text)
        return len(text)

    def flush(self) -> None:
        self.target.flush()


def execute(source: str, filename: str, argv: list[str]) -> int:
    """Run source in this process with the helpers pre-imported; script stdout passes through. Exit code."""
    out = _Tee(sys.stdout)
    env = helpers()
    env.update(__name__="__main__", __file__=filename, __builtins__=__builtins__)
    old_argv, old_path = sys.argv, list(sys.path)
    sys.argv = [filename, *argv]
    if filename != "<stdin>":
        sys.path.insert(0, str(Path(filename).resolve().parent))
    status = 0

    def report(lines: list[str]) -> None:
        out.write(("" if out.last == "\n" else "\n") + "\n".join(lines) + "\n")

    try:
        try:
            compiled = compile(source, filename, "exec")
        except SyntaxError as exc:
            report([f"RUN ERROR | SyntaxError: {exc.msg} (line {exc.lineno})"])
            return 1
        with contextlib.redirect_stdout(out):
            try:
                exec(compiled, env)
            except SystemExit as exc:
                code = exc.code
                status = 0 if code is None else (code if isinstance(code, int) else 1)
                if code is not None and not isinstance(code, int):
                    report([f"RUN ERROR | SystemExit: {code}"])
            except BaseException as exc:  # noqa: BLE001 - report any script failure compactly
                status = 1
                report([f"RUN ERROR | {type(exc).__name__}: {exc}", *_script_traceback(exc, filename)[:-1]])
    finally:
        sys.argv = old_argv
        sys.path[:] = old_path
        with contextlib.suppress(Exception):
            sys.stdout.flush()
    return status


def _child(argv: list[str]) -> int:
    script = argv[0]
    rest = argv[1:]
    try:
        source = sys.stdin.read() if script == "-" else Path(script).read_text(encoding="utf-8")
    except OSError as exc:
        sys.stdout.write(f"RUN ERROR | cannot read script {script}: {exc}\n")
        return 2
    status = execute(source, "<stdin>" if script == "-" else script, rest)
    sys.stdout.flush()
    return status if 0 <= status < 256 else 1


def _log_dir(log_dir: Location | None) -> Path:
    base = log_dir or os.environ.get("BS_CHORES_LOG_DIR") or "~/.cache/bs-chores/logs"
    path = Path(base).expanduser() / "run"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _spill(text: str, limit: int, log_dir: Location | None) -> tuple[str, str]:
    if len(text) <= limit:
        return text, ""
    folder = _log_dir(log_dir)
    path = folder / f"run-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.log"
    path.write_text(text, encoding="utf-8")
    head, tail = text[:HEAD_CHARS], text[-TAIL_CHARS:]
    shown = (head + ("" if head.endswith("\n") else "\n")
             + f"... [spilled {len(text)} chars; full output: {path}]\n"
             + ("" if tail.startswith("\n") else "") + tail)
    return shown, str(path)


def _drain(stream: Any, into: list[str]) -> None:
    try:
        for chunk in iter(lambda: stream.read(65536), ""):
            into.append(chunk)
    except (OSError, ValueError):
        pass
    finally:
        with contextlib.suppress(OSError, ValueError):
            stream.close()


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGTERM)
        else:
            proc.terminate()
        proc.wait(timeout=_CHILD_GRACE_S)
    except (subprocess.TimeoutExpired, ProcessLookupError, PermissionError, OSError):
        try:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except OSError:
            pass
        try:
            proc.wait(timeout=_CHILD_GRACE_S)
        except subprocess.TimeoutExpired:
            pass


@header(_OUTPUT,
        script="Python script to run, or '-' to read the script from stdin.",
        timeout_s="Kill the script (and its child processes) after this many seconds; exit 124. Default: no limit.",
        spill_chars=(f"Spill output longer than this many characters to a log file (default {SPILL_CHARS}, "
                     "or BS_RUN_SPILL_CHARS). 0 disables spilling."),
        log_dir="Directory for spilled output (a 'run' subfolder); defaults to BS_CHORES_LOG_DIR or ~/.cache/bs-chores/logs.",
        args="Arguments passed to the script as sys.argv[1:].",
        stdin_text="Script source when script is stdin and the caller already read it (CLI use).")
def run(script: Location, *, timeout_s: float | None = None, spill_chars: int | None = None,
        log_dir: Location | None = None, args: list[str] | None = None,
        stdin_text: str | None = None) -> ChoreResult:
    """Run a short Python script with the scripts.chores API pre-imported and return only what it prints.
    CLI bs-run or 'bs run'."""
    start = time.monotonic()
    script = str(script)
    if spill_chars is None:
        try:
            spill_chars = int(os.environ.get("BS_RUN_SPILL_CHARS", SPILL_CHARS))
        except ValueError:
            spill_chars = SPILL_CHARS
    root = Path(__file__).resolve().parents[2]
    if script != "-":
        script = str(Path(script).resolve())
    cmd = [sys.executable, "-B", "-m", "scripts.chores.run", "--_child", script, *(args or [])]
    stdin_data = stdin_text if script == "-" else None
    child_env = {**os.environ, _CHILD_ENV: "1"}
    child_env["PYTHONPATH"] = os.pathsep.join([str(root), *([child_env["PYTHONPATH"]] if child_env.get("PYTHONPATH") else [])])
    proc = subprocess.Popen(cmd,
                            stdin=subprocess.PIPE if script == "-" else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", start_new_session=(os.name == "posix"),
                            env=child_env)
    timed_out = False
    chunks: dict[str, list[str]] = {"out": [], "err": []}
    readers = [threading.Thread(target=_drain, args=(proc.stdout, chunks["out"]), daemon=True),
               threading.Thread(target=_drain, args=(proc.stderr, chunks["err"]), daemon=True)]
    for t in readers:
        t.start()
    if script == "-":
        try:
            proc.stdin.write(stdin_data or "")
            proc.stdin.close()
        except (OSError, ValueError):
            pass
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(proc)
    for t in readers:
        t.join(timeout=_CHILD_GRACE_S)
    out, err = "".join(chunks["out"]), "".join(chunks["err"])
    status = proc.returncode
    text = out or ""
    if timed_out:
        status = TIMEOUT_EXIT
        text += ("" if not text or text.endswith("\n") else "\n") + f"RUN TIMEOUT | {timeout_s:g}s\n"
    elif status is not None and status < 0:
        text += ("" if not text or text.endswith("\n") else "\n") + f"RUN KILLED | signal {-status}\n"
        status = 128 - status
    if status not in (0, None) and err and err.strip() and "RUN ERROR" not in text:
        text += ("" if not text or text.endswith("\n") else "\n") + "\n".join(err.strip().splitlines()[-8:]) + "\n"
    shown, log_path = _spill(text, spill_chars, log_dir) if spill_chars and spill_chars > 0 else (text, "")
    lines = shown.rstrip("\n").split("\n") if shown.strip() else []
    ok = status == 0
    summary = (f"RUN {'OK' if ok else 'FAIL'} | exit {status} | {len(text)} chars"
               + (f" | spilled to {log_path}" if log_path else ""))
    return ChoreResult(ok=ok, summary=summary, counts={"exit_code": int(status or 0), "chars": len(text),
                                                      "spilled": int(bool(log_path)), "timeout": int(timed_out)},
                       key_lines=lines, wall_s=round(time.monotonic() - start, 4), log_path=log_path)


class _Parser(argparse.ArgumentParser):
    def format_help(self) -> str:
        return super().format_help() + "\n" + _STUB + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--_child"]:
        return _child(argv[1:])
    parser = _Parser(prog="bs-run", description=run.__doc__)
    parser.add_argument("script", nargs="?", help="Python script to run, or '-' to read the script from stdin")
    parser.add_argument("--timeout", type=float, metavar="S", help="kill the script after S seconds (exit 124)")
    parser.add_argument("--spill-chars", type=int, help=f"spill output longer than this (default {SPILL_CHARS}; 0 off)")
    parser.add_argument("--log-dir", help="directory for spilled output")
    parser.add_argument("args", nargs="*", help="arguments for the script (words after the script)")
    head, tail = (argv[:argv.index("--")], argv[argv.index("--") + 1:]) if "--" in argv else (argv, None)
    try:
        parsed, extra_known = parser.parse_known_args(head)
        # Options may follow the script unless '--' ends them; unknown words are script arguments.
        script_args = list(parsed.args)
        parsed.args = script_args + extra_known
        if tail is not None:
            if parsed.script is None and tail:
                parsed.script, tail = tail[0], tail[1:]
            parsed.args = [*parsed.args, *tail]
    except SystemExit as exc:
        return 2 if exc.code else 0
    if parsed.script is None:
        parser.print_usage(sys.stderr)
        return 2
    if parsed.timeout is not None and parsed.timeout <= 0:
        print("ERROR | --timeout must be positive", file=sys.stderr)
        return 2
    if parsed.spill_chars is not None and parsed.spill_chars < 0:
        print("ERROR | --spill-chars must be >= 0", file=sys.stderr)
        return 2
    extra = list(parsed.args)
    stdin_text = sys.stdin.read() if parsed.script == "-" else None
    if parsed.script != "-" and not Path(parsed.script).is_file():
        print(f"ERROR | script not found: {parsed.script}", file=sys.stderr)
        return 2
    result = run(parsed.script, timeout_s=parsed.timeout, spill_chars=parsed.spill_chars,
                 log_dir=parsed.log_dir, args=extra, stdin_text=stdin_text)
    if result["key_lines"]:
        text = "\n".join(result["key_lines"])
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
    return result["counts"]["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
