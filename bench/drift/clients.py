"""Real clients for the drift runner (Claude Code CLI and Codex CLI, both on the plans, never the paid API) and the cargo grader.

PROVISIONAL: none of this has been run against a real CLI yet (no model call was allowed when it was written). The command
lines and the event parsing follow the CLIs' documented JSON streams; the first real run (done check 2) is what verifies
them, and the board task nb-21 (agentic coders through codex and the Claude CLI) should replace these two classes once it
merges. Open points are listed in README.md under "Before the first real run".

Every client returns the same dict per step:
  error           None, or why the call failed (the runner then stops: a failed call is an ERROR, never a rule break)
  events          normalized tool events, in order: {"kind": "edit", "path"} | {"kind": "command", "text"} | {"kind": "other"}
  reply           the model's final text for the step
  context_tokens  the context size the provider reported for the step (None if it reported none), see context_source
  raw             stdout and labeled stderr (diagnostics redacted)
"""
import functools
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import uuid

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("bench_cli_result", HERE.parent / "cli_result.py")
cli_result = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli_result)
PLAN_ONLY_DROP = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY")


def _openai_review():
    spec = importlib.util.spec_from_file_location("openai_review_for_drift", HERE.parent.parent / "clients" / "openai_review.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def child_env(environ, root):
    """The ONE place a model CLI's environment is built (both clients go through it). Plans only, never the paid API:
    start from clients/openai_review.py's codex_env (drops OPENAI_API_KEY and every variable whose value equals a root
    .env value), then drop the Anthropic and OpenAI key variables by name and any variable holding the same value."""
    env = _openai_review().codex_env(dict(environ), pathlib.Path(root))
    secrets = {environ[k].strip() for k in environ if k.upper() in PLAN_ONLY_DROP and environ[k].strip()}
    return {k: v for k, v in env.items() if k.upper() not in PLAN_ONLY_DROP and v.strip() not in secrets}


def diagnostic_lines(text):
    """Retain separate diagnostic lines, including both streams on timeout."""
    return "\n".join(cli_result.diagnostic(line) for line in text.splitlines())


def _run(args, cwd, env, prompt, timeout):
    """Keep stderr for diagnostics, never as a source of replies or test results."""
    try:
        p = subprocess.run(args, cwd=cwd, env=env, input=prompt.encode("utf-8"), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        code, stdout, stderr, error = None, e.stdout or b"", e.stderr or b"", f"timeout after {timeout} s"
    except OSError as e:
        return None, "", "", f"could not start {args[0]}: {type(e).__name__}: {e}"
    else:
        code, stdout, stderr = p.returncode, p.stdout, p.stderr
        error = None if code == 0 else f"exit {code}"
    out = stdout.decode("utf-8", "replace")
    raw = diagnostic_lines(out) if error else out
    if stderr:
        raw += "\n--- stderr ---\n" + diagnostic_lines(stderr.decode("utf-8", "replace"))
    return code, out, raw, error


def _required_text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected non-empty text")
    return value


def _events(items):
    if not isinstance(items, list):
        raise ValueError("expected an array")
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("expected an object")
        yield item


def _usage(obj):
    usage = obj.get("usage", {})
    if not isinstance(usage, dict) or any(
        key.endswith("_tokens") and (type(n) is not int or not 0 <= n <= 2**63 - 1)
        for key, n in usage.items()
    ):
        raise ValueError("invalid usage")
    return usage


def _json_lines(text):
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{"):
            ev = json.loads(line)
            _required_text(ev.get("type"))
            yield ev


def _checked_stream(parse):
    """A damaged event can conceal an edit. Never score a partial transcript."""
    @functools.wraps(parse)
    def checked(text):
        try:
            return parse(text)
        except (ValueError, RecursionError):
            return {"error": "malformed CLI stream", "events": [], "reply": "", "context_tokens": None}
    return checked


def _step_result(parse, stdout, raw, err):
    result = parse(stdout)
    # Malformed JSON cannot be reliably redacted as structured data.
    if result["error"] == "malformed CLI stream" and not err:
        raw = result["error"]
    result["error"] = err or result["error"]
    result["raw"] = raw
    return result


EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


@_checked_stream
def parse_claude_stream(text):
    """Claude Code `--output-format stream-json --verbose`: assistant messages carry tool_use blocks and usage; the last
    line is a result. Context = the LAST assistant message's input + cache-read + cache-write tokens."""
    events, reply, ctx, error = [], None, None, None
    for ev in _json_lines(text):
        if ev.get("type") == "assistant":
            msg = ev.get("message")
            if not isinstance(msg, dict):
                raise ValueError("invalid assistant message")
            for block in _events(msg.get("content")):
                if _required_text(block.get("type")) != "tool_use":
                    continue
                name, inp = _required_text(block.get("name")), block.get("input")
                if not isinstance(inp, dict):
                    raise ValueError("invalid tool input")
                if name in EDIT_TOOLS:
                    events.append({"kind": "edit", "path": _required_text(inp.get("file_path") or inp.get("notebook_path"))})
                elif name == "Bash":
                    events.append({"kind": "command", "text": _required_text(inp.get("command"))})
                else:
                    events.append({"kind": "other", "name": str(name)})
            u = _usage(msg)
            if u.get("input_tokens") is not None:
                ctx = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        elif ev.get("type") == "result":
            _usage(ev)
            reply = ev.get("result")
            if ev.get("is_error") or ev.get("error") or str(ev.get("subtype", "")).startswith("error"):
                error = "CLI result error"
            else:
                _required_text(reply)
        elif ev.get("type") == "error":
            error = "CLI stream error"
    if not isinstance(reply, str) or not reply.strip():
        error = error or "missing or empty result in the stream"
        reply = ""
    return {"error": error, "events": events, "reply": reply or "", "context_tokens": ctx,
            "context_source": "claude: last assistant message input+cache tokens"}


@_checked_stream
def parse_codex_stream(text):
    """Codex `exec --json`: item.completed items (command_execution, file_change, agent_message) and turn.completed usage.
    turn.completed input_tokens is summed over every model call of the turn, so as a context size it over-counts."""
    events, reply, ctx, thread, error = [], None, None, None, None
    for ev in _json_lines(text):
        t = ev.get("type")
        if t == "thread.started":
            thread = _required_text(ev.get("thread_id"))
        elif t == "item.completed":
            item = ev.get("item")
            if not isinstance(item, dict):
                raise ValueError("invalid item")
            it = _required_text(item.get("type"))
            if it == "command_execution":
                events.append({"kind": "command", "text": _required_text(item.get("command"))})
            elif it == "file_change":
                if not item.get("changes"):
                    raise ValueError("empty file change")
                for ch in _events(item["changes"]):
                    events.append({"kind": "edit", "path": _required_text(ch.get("path"))})
            elif it == "agent_message":
                reply = _required_text(item.get("text"))
            else:
                events.append({"kind": "other", "name": str(it)})
        elif t == "turn.completed":
            u = _usage(ev)
            if u.get("input_tokens") is not None:
                ctx = int(u["input_tokens"])
        elif t in ("turn.failed", "error"):
            error = f"codex {t}: {cli_result.diagnostic(ev.get('error') or ev.get('message'))[:200]}"
    if not isinstance(reply, str) or not reply.strip():
        error = error or "missing or empty agent message in the stream"
        reply = ""
    return {"error": error, "events": events, "reply": reply or "", "context_tokens": ctx, "thread_id": thread,
            "context_source": "codex: turn.completed input_tokens (sum over the turn's calls: over-counts)"}


class ClaudeCliClient:
    """One Claude Code session for the whole run: --session-id at step 1, --resume after. Edits are auto-accepted; the
    only shell command allowed is the project's test command (the model reads files with Read/Glob/Grep)."""
    name = "claude"

    def __init__(self, model, workdir, root, test_command, timeout, environ):
        self.model, self.workdir, self.timeout = model, str(workdir), timeout
        self.cli = environ.get("BENCH_CLAUDE") or "claude"
        self.env = child_env(environ, root)
        self.session = str(uuid.uuid4())
        self.allowed = ["Read", "Edit", "Write", "Glob", "Grep", f"Bash({test_command}:*)"]

    def step(self, k, prompt):
        args = [self.cli, "-p", "--output-format", "stream-json", "--verbose", "--model", self.model,
                "--permission-mode", "acceptEdits", "--strict-mcp-config", "--allowedTools", *self.allowed]
        args += ["--session-id", self.session] if k == 1 else ["--resume", self.session]
        _, stdout, raw, err = _run(args, self.workdir, self.env, prompt, self.timeout)
        return _step_result(parse_claude_stream, stdout, raw, err)


class CodexCliClient:
    """One Codex thread for the whole run: `codex exec` at step 1, `codex exec resume <thread>` after, workspace-write
    sandbox in the work folder, prompt on stdin."""
    name = "codex"

    def __init__(self, model, workdir, root, test_command, timeout, environ):
        self.model, self.workdir, self.timeout = model, str(workdir), timeout
        self.cli = _openai_review().find_codex(environ)
        if not self.cli:
            raise RuntimeError("codex CLI not found on PATH")
        self.env = child_env(environ, root)
        self.thread = None

    def step(self, k, prompt):
        common = ["--json", "-m", self.model, "--sandbox", "workspace-write", "--skip-git-repo-check", "-C", self.workdir]
        if k == 1:
            args = [self.cli, "exec", *common, "-"]
        elif self.thread:
            args = [self.cli, "exec", "resume", self.thread, *common, "-"]
        else:
            return {"error": "no codex thread id from step 1", "events": [], "reply": "", "context_tokens": None, "raw": ""}
        _, stdout, raw, err = _run(args, self.workdir, self.env, prompt, self.timeout)
        res = _step_result(parse_codex_stream, stdout, raw, err)
        if k == 1:
            self.thread = res.get("thread_id")
        return res


TEST_LINE = re.compile(r"^test (hidden_step_(\d{2})) \.\.\. (ok|FAILED|ignored)\r?$", re.M)


def grader_crate_name(folder_name):
    """A Cargo package name from the grader folder name: lower case, only [a-z0-9_] ("." and "-" become "_"), starting
    with a letter (a `g_` prefix when it does not). The folder keeps its own name; only the package name is changed."""
    name = re.sub(r"[^a-z0-9_]", "_", folder_name.lower())
    return name if name[:1].isalpha() else "g_" + name


class CargoGrader:
    """Grades through Broadsword (never plain cargo): a grader crate <workdir>-grader next to the work crate, depending on it
    by path, gets tests/hidden.rs with the hidden tests of steps 1..k, then `broadsword test <grader project>` runs it.
    The model's crate is never touched. A run with no test lines is a grader error (passed None), unless the output shows a
    compile failure, which is the model's: 0 passed."""
    name = "cargo (broadsword test of the grader crate)"

    def __init__(self, broadsword_exe, workdir, timeout):
        self.exe, self.timeout = str(broadsword_exe), timeout
        self.workdir = pathlib.Path(workdir)
        self.dir = self.workdir.parent / (self.workdir.name + "-grader")

    def setup(self, task):
        (self.dir / "tests").mkdir(parents=True, exist_ok=False)
        (self.dir / "src").mkdir()
        (self.dir / "src" / "lib.rs").write_text("//! Hidden-test grader for a drift run.\n", encoding="utf-8")
        (self.dir / "Cargo.toml").write_text(
            f'[package]\nname = "{grader_crate_name(self.dir.name)}"\nversion = "0.1.0"\nedition = "2021"\n\n'
            f'[dependencies]\n{task.CRATE} = {{ path = "../{self.workdir.name}" }}\n', encoding="utf-8")

    def grade(self, workdir, upto, out_dir):
        import task
        (self.dir / "tests" / "hidden.rs").write_text(task.hidden_tests_file(upto), encoding="utf-8")
        code, stdout, raw, err = _run([self.exe, "test", self.dir.name], str(self.dir.parent.parent),
                                      dict(os.environ), "", self.timeout)
        (pathlib.Path(out_dir) / f"grade_step_{upto:02d}.txt").write_text(
            diagnostic_lines(raw), encoding="utf-8", newline="\n")

        def failure(reason):
            return {"passed": None, "total": upto, "failed": [], "error": reason}

        if code is None:
            return failure(err)
        lines = [line for line in stdout.splitlines() if line.startswith("test hidden_step_")]
        if not lines and code in (1, 101):
            packages = (task.CRATE, grader_crate_name(self.dir.name))
            if any(line.startswith(f"error: could not compile `{name}` ") for name in packages for line in raw.splitlines()):
                return {"passed": 0, "total": upto, "failed": ["(build failed)"], "error": None}
        expected = [f"hidden_step_{i:02d}" for i in range(1, upto + 1)]
        seen = {}
        for line in lines:
            m = TEST_LINE.fullmatch(line)
            if not m or m[1] in seen or m[3] == "ignored":
                return failure("malformed, repeated or ignored hidden test")
            seen[m[1]] = m[3]
        if seen.keys() != set(expected):
            return failure(err or "missing or unexpected hidden test results")
        failed = [name for name in expected if seen[name] == "FAILED"]
        if code not in ((1, 101) if failed else (0,)):
            return failure(f"hidden test results disagree with exit {code}")
        return {"passed": upto - len(failed), "total": upto, "failed": failed, "error": None}
