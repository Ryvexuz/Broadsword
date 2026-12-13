"""A one-shot OpenAI reviewer that speaks the Claude CLI's headless contract, for the merge queue's SHADOW review.

The queue runs it as:  python -I -B clients/openai_review.py -p --system-prompt <s> --model <m> --tools "" --strict-mcp-config
--max-turns 1 --output-format json   with the review prompt on stdin. It prints ONE JSON object like `claude --output-format json`:
`result` (the answer text), `is_error`, `total_cost_usd` (null unless prices are configured), `usage` and `modelUsage` (keyed by
the model the API says answered). Exit code 0 or 1. The key is never printed.

Codex is offered NO tool at all (codex_command: CODEX_NO_TOOLS_ARGS plus a no-tools model catalog; docs/SHADOW_SANDBOX.md,
proven by scripts/shadow_canary.py); an answer whose event stream shows any tool item, unknown event or unparseable line is
discarded ("codex_items" lists what was seen).

Path order: the Codex CLI first (ChatGPT plan, `codex exec ... --json -o <file> -`, prompt on stdin, fresh temp folder); if it is missing
or fails, the API below answers and the output records "backend": "api" plus "codex_error". A codex answer has "backend": "codex",
"model_reported" (true only when a codex event names the answering model, see codex_model_used; on codex-cli 0.170.0 none does,
so it is false) and "model_used" (the names reported, [] when none) and a null cost. It needs USERPROFILE/HOME/APPDATA/PATH for its sign-in;
the queue's scrub drops only secret-named variables, so they survive.

The key comes from the OPENAI_API_KEY environment variable, else the main root's `.env` (the loader in openai_mcp.py).
Optional environment: OPENAI_BASE_URL (tests point it at a local fake server), OPENAI_PRICE_INPUT_PER_MTOK and
OPENAI_PRICE_OUTPUT_PER_MTOK (USD per million tokens; both needed for a cost), OPENAI_REVIEW_TIMEOUT (seconds, ONE deadline for the whole call,
inside the queue's shadow limit) and OPENAI_REVIEW_CODEX_SHARE (0 < share <= 1, the part of it codex may use; the API fallback gets the
rest). Invalid values are an error naming the variable. Until the queue passes them, absent ones use 240 and 0.6 and the result's "notes"
(and "codex_error" on a fallback) say so.

Two gates sit at the lowest level every GPT call passes through: the cap and ledger wrap review_codex() and review_api() themselves
(see `metered`), so review() and direct callers such as bench/reviewer/run_codex.py are both covered, and one call is counted once:

1. Daily credit cap (Lazlo 2026-11-19, raised to $60 on 2026-11-20: GPT reviews may draw on the OpenAI overflow credits, at most $60 a day;
   the cap is on CREDIT spend only, because calls the ChatGPT plan answers (codex) cost nothing extra). Every call that gets
   past the gates is appended as one row to <state_dir>/gpt-spend/<UTC date>.tsv (utc, caller, model, input_tokens, output_tokens,
   est_usd, plan_or_credits, call_type) under an OS lock. Older files have 7 columns (no call_type); they are never rewritten and
   still sum correctly, and scripts/usage_sum.py reads their rows as call_type "unknown". `call_type` comes from OPENAI_REVIEW_CALL_TYPE
   (gate, shadow, full or bench; "unknown" if unset or blank). Only the est_usd of rows labelled api-credits or api-credits-failed is summed against the cap; codex-plan and codex-plan-failed rows
   are still written and counted (as a number of calls) but add nothing to the sum. Any other label, a missing label or an unreadable
   row counts in full (an unreadable row refuses the call, never skipped). Before an API call (the fallback after a codex failure or a
   direct review_api call), if the credit sum is >= the cap, no model is called: the result is is_error with codex_error
   "daily_cap_reached: <credit sum> of <cap>" (callers record SKIPPED), and CAP-REACHED-<date>.txt is written once. A codex attempt is
   never refused because of the cap. Every call that runs prints one stderr line saying how many plan calls and how much credit spend the day held before it.
   THE ESTIMATE IS CONSERVATIVE: tokens x list price from bench/models.json, so the credit sum can only over-state what the credits were charged. A model with no listed price counts at the
   highest listed price (never 0). Calls running at the same moment can overshoot the cap by what they cost: the check is made
   before a call, not held across it. Cap 0 means no API call at all (codex plan calls still run). `caller` comes from OPENAI_REVIEW_CALLER ("unlabelled" if absent).
2. Codex canary (Lazlo 2026-11-19: re-run the shadow canary after any Codex update). Before any codex process other than
   `codex --version` is started, the current version is compared with <root>/<state_dir>/canary/last-pass.json (<root> is the main
   Broadsword root, also from a worktree: there is one record; written by scripts/shadow_canary.py on a full PASS). Missing, unreadable or different: scripts/shadow_canary.py --offline-only runs as a child
   (no model call) with the codex child environment. It must exit 0 AND leave a last-pass.json naming this version, else no codex is
   started and the result is is_error with codex_error "canary_failed: <reason>". `codex --version` failing, or no codex found, is "codex_unavailable".
   Neither falls back to the API: the queue records the shadow as ERROR and goes on.
"""

import sys

sys.dont_write_bytecode = True  # never write .pyc files into the repo

import argparse
import datetime
import hashlib
import importlib.util
import json
import math
import os
import subprocess
import tempfile
import time
import tomllib
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
_existing_oc = sys.modules.get("openai_mcp")
if _existing_oc is not None and hasattr(_existing_oc, "load_api_key"):
    oc = _existing_oc
else:
    _spec = importlib.util.spec_from_file_location("openai_mcp", HERE / "openai_mcp.py")
    oc = importlib.util.module_from_spec(_spec)
    sys.modules["openai_mcp"] = oc
    _spec.loader.exec_module(oc)


class _PreCallFail(oc.Fail):
    """Error raised before contacting a model endpoint (no tokens/credits spent)."""


class _Cancelled(oc.Fail):
    """A started turn was cancelled. Record the attempt without retrying on another backend."""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Shadow reviewer: same flags as the Claude CLI, answered by an OpenAI model.")
    p.add_argument("-p", "--print", dest="print_mode", action="store_true")
    p.add_argument("--system-prompt", default="")
    p.add_argument("--model", required=True)
    p.add_argument("--tools", default="")
    p.add_argument("--strict-mcp-config", action="store_true")
    p.add_argument("--max-turns", default="1")
    p.add_argument("--output-format", default="json")
    return p


def price(environ, name):
    raw = environ.get(name, "")
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if not isinstance(raw, bool) and math.isfinite(value) and value >= 0 else None


def error_result(message: str) -> dict:
    return {"type": "result", "is_error": True, "result": oc.redact(message), "total_cost_usd": None, "usage": {}, "modelUsage": {}}


def find_codex(environ):
    """The codex executable: found by walking the PATH entries of the environment given (absolute entries only; "." , empty and
    relative entries are skipped, so the current folder is never searched, which shutil.which may do on Windows), then the npm
    global folder under APPDATA (absolute only). None if absent."""
    names = ("codex.cmd", "codex.exe", "codex.bat", "codex") if os.name == "nt" else ("codex",)
    folders = []
    for raw in (environ.get("PATH") or "").split(os.pathsep):
        entry = raw.strip().strip('"')
        if entry and Path(entry).is_absolute():
            folders.append(Path(entry))
    appdata = environ.get("APPDATA")
    if appdata and Path(appdata).is_absolute():
        folders.append(Path(appdata) / "npm")
    for folder in folders:
        for name in names:
            cand = folder / name
            if cand.is_file():
                return str(cand)
    return None


def codex_env(environ, root: Path) -> dict:
    """The ONE place the codex child's environment is built. Codex signs in with ChatGPT, so it never needs the API key: drop
    OPENAI_API_KEY by name, and every variable whose VALUE equals a value in `<root>/.env` or the API key's own value (the same
    secret under another name). Empty values are not secrets and are kept. The API fallback uses the key in this process only.
    Raises oc.Fail if the .env cannot be read, so the child is never started with an unchecked environment."""
    secrets = set()
    env_file = root / ".env"
    if env_file.is_file():
        try:
            secrets.update(v for v in oc.parse_env_text(env_file.read_text(encoding="utf-8", errors="replace")).values() if v)
        except OSError as e:
            raise oc.Fail(f"cannot read the .env to scrub the codex environment: {type(e).__name__}")
    key = (environ.get("OPENAI_API_KEY") or "").strip()
    if key:
        secrets.add(key)
    return {k: v for k, v in environ.items() if k.upper() != "OPENAI_API_KEY" and v.strip() not in secrets}


# TEMPORARY (task t-20261119-175203): until the queue passes OPENAI_REVIEW_TIMEOUT and OPENAI_REVIEW_CODEX_SHARE, an ABSENT variable
# falls back to these and the result says so. A PRESENT but invalid value is always an error. Remove once the queue passes both.
LEGACY_TIMEOUT = 240.0
LEGACY_CODEX_SHARE = 0.6


def settings_of(environ):
    """(overall deadline seconds, codex share of it, notes). OPENAI_REVIEW_TIMEOUT is the ONE deadline for the whole call (codex plus
    the API fallback); the queue only kills this wrapper at shadow_reviewer_timeout_seconds, so the value it passes must leave room to
    print the JSON. OPENAI_REVIEW_CODEX_SHARE (0 < share <= 1) is the part of it codex may use. A present but invalid value raises
    oc.Fail naming the variable; an absent one uses the legacy value and adds a note naming the variable."""
    notes = []

    def number(name, legacy, ok, rule):
        raw = environ.get(name)
        if raw is None:
            notes.append(f"{name} not set: using the legacy {legacy:g}")
            return legacy
        try:
            v = float(raw)
        except ValueError:
            raise oc.Fail(f"{name} is invalid ({raw!r}): {rule}")
        if not (v == v and ok(v)):
            raise oc.Fail(f"{name} is invalid ({raw!r}): {rule}")
        return v

    timeout = number("OPENAI_REVIEW_TIMEOUT", LEGACY_TIMEOUT, lambda v: 0 < v < float("inf"), "must be a number of seconds > 0")
    share = number("OPENAI_REVIEW_CODEX_SHARE", LEGACY_CODEX_SHARE, lambda v: 0 < v <= 1, "must be a number with 0 < share <= 1")
    return timeout, share, notes


# The API fallback needs at least this many seconds; with less it fails with a clear error instead of starting a doomed call.
MIN_API_SECONDS = 5.0

# THE ONE PLACE codex's tool access is set (audit A6, docs/SHADOW_SANDBOX.md). The reviewed diff is untrusted text, so the model
# must be offered NO tool at all. `--sandbox read-only` alone lets its shell read any file by absolute path, and even with every
# tool feature disabled codex 0.170.0 still offers the code-mode `exec` tool, whose nested `apply_patch` is a file-content oracle
# (it checks a patch against any file before the sandbox refuses the write), and the multi-agent tools. Those come from the
# MODEL'S CATALOG ENTRY (tool_mode "code_mode_only", apply_patch_tool_type, multi_agent_version), not from features, so
# codex_command() also hands codex a catalog entry of our own for the requested model (no_tools_catalog), and
# `tools.experimental_request_user_input.enabled=false` removes the last one. Result, captured from the request codex sends
# (local fake Responses server, scripts/shadow_canary.py leg A): `"tools": []` and no `additional_tools` item.
# `--strict-config` makes codex refuse to start if a later version does not know any key or feature named here, so none of them
# can silently stop applying. The feature switches below are kept as a second layer.
CODEX_NO_TOOLS_ARGS = (
    "--sandbox", "read-only",
    "--ephemeral",
    "--skip-git-repo-check",
    "--ignore-user-config",  # no user MCP servers (the Node REPL), plugins, notify hooks or project trust; sign-in still works
    "--ignore-rules",  # no execpolicy .rules files
    "--strict-config",
    "-c", "tools.experimental_request_user_input.enabled=false",
    "--disable", "shell_tool",
    "--disable", "unified_exec",
    "--disable", "view_image",
    "--disable", "apps",
    "--disable", "plugins",
    "--disable", "remote_plugin",
    "--disable", "browser_use",
    "--disable", "browser_use_external",
    "--disable", "in_app_browser",
    "--disable", "computer_use",
    "--disable", "image_generation",
    "--disable", "multi_agent",
    "--disable", "multi_agent_v2",
    "--disable", "sleep_tool",
    "--disable", "goals",
    "--disable", "tool_suggest",
    "--disable", "skill_search",
    "--disable", "skill_mcp_dependency_install",
    "--disable", "hooks",
    "--disable", "memories",
    "--disable", "workspace_dependencies",
    "-c", 'web_search="disabled"',
    "-c", "project_doc_max_bytes=0",  # no AGENTS.md from the working folder or its parents
    "-c", 'approval_policy="never"',  # nothing is ever approved
)

# The instructions codex puts first in the request in place of its own agent prompt (which describes a shell and a workspace).
NO_TOOLS_INSTRUCTIONS = (
    "You answer one request with text only. You have no tools: you cannot read files, run commands, browse, or start other "
    "agents. Answer only from the text you are given."
)


def no_tools_catalog(model: str) -> dict:
    """The model catalog codex is given (model_catalog_json): ONE entry, for exactly the requested model, with no tools:
    tool_mode "direct" (no code-mode `exec`), shell_type "disabled", and no apply_patch_tool_type, multi_agent_version, web
    search or experimental tools. The other fields are the ones codex 0.170.0 needs to parse an entry."""
    return {"models": [{
        "slug": model,
        "display_name": model,
        "tool_mode": "direct",
        "shell_type": "disabled",
        "experimental_supported_tools": [],
        "supports_search_tool": False,
        "include_skills_usage_instructions": False,
        "include_plugin_usage_instructions": False,
        "include_apps_usage_instructions": False,
        "supported_reasoning_levels": [],
        "visibility": "list",
        "supported_in_api": True,
        "priority": 0,
        "support_verbosity": False,
        "truncation_policy": {"mode": "tokens", "limit": 10000},
        "base_instructions": NO_TOOLS_INSTRUCTIONS,
    }]}


def codex_command(exe: str, model: str, work: Path, answer: Path) -> list:
    """The full codex command line, used by the wrapper and the canary alike. Writes the no-tools catalog into `work`."""
    catalog = Path(work) / "no-tools-catalog.json"
    catalog.write_text(json.dumps(no_tools_catalog(model)), encoding="utf-8")
    path = str(catalog)
    if any(c in path for c in ("'", "\n", "\r")):  # it goes into a TOML literal string
        raise oc.Fail("the temp folder path cannot be passed to codex (it holds a quote or a line break)")
    return [exe, "exec", "-m", model, *CODEX_NO_TOOLS_ARGS, "-c", f"model_catalog_json='{path}'", "--json", "-o", str(answer), "-"]


# The --json stream of a tool-free answer holds only these event types and these item types. Anything else (a command, a file
# change, an MCP or sub-agent call, a web search, an unknown event or item, a line that is not one JSON object) trips the call:
# the answer is discarded and the wrapper falls back. With no tool offered this should never fire; it is there for a codex update
# that brings a tool back. It cannot be the protection on its own: calls made inside a code-mode `exec` never show up as items.
CODEX_EVENTS = frozenset({"thread.started", "turn.started", "turn.completed", "turn.failed", "error", "item.started", "item.updated", "item.completed"})
TOOL_FREE_ITEMS = frozenset({
    "agent_message",
    "reasoning",
    "error",  # codex's own notices, such as "Falling back from WebSockets to HTTPS transport"
})


def codex_events(stdout: str) -> list:
    """The parsed events, one per line. Lines are split on "\\n" ONLY: codex does not escape U+2028, U+2029 or U+0085 inside
    its JSON, and str.splitlines() would cut a line there. A non-empty line that is not one JSON object becomes
    {"type": "unparseable"}."""
    events = []
    for line in (stdout or "").split("\n"):
        line = line.rstrip("\r")
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            ev = None
        events.append(ev if isinstance(ev, dict) else {"type": "unparseable"})
    return events


def codex_item_types(stdout: str) -> list:
    """Sorted labels for the event stream: each item's type (an MCP call as `mcp_tool_call:<server>/<tool>`), `event:<type>`
    for an unknown event, `unparseable` for a bad line, `item:invalid` for an item event without an item object."""
    seen = set()
    for ev in codex_events(stdout):
        kind = str(ev.get("type"))
        if kind == "unparseable":
            seen.add("unparseable")
        elif kind not in CODEX_EVENTS:
            seen.add(f"event:{kind}")
        elif kind.startswith("item."):
            item = ev.get("item")
            if not isinstance(item, dict):
                seen.add("item:invalid")
                continue
            label = str(item.get("type"))
            if label == "mcp_tool_call":
                label = f"{label}:{item.get('server')}/{item.get('tool')}"
            seen.add(label)
    return sorted(seen)


def codex_usage(stdout: str) -> dict:
    """A single exec must end with a completed turn after a nonempty agent message."""
    events = codex_events(stdout)
    if any(ev.get("type") == "turn.failed" for ev in events):
        raise oc.Fail("codex reported turn.failed")
    if (not events or events[-1].get("type") != "turn.completed"
            or sum(ev.get("type") == "turn.completed" for ev in events) != 1):
        raise oc.Fail("codex output must end in one turn.completed event with usage")
    usage = events[-1].get("usage")
    if not isinstance(usage, dict) or any(type(usage.get(k)) is not int or usage[k] < 0
                                          for k in ("input_tokens", "output_tokens")):
        raise oc.Fail("codex turn.completed has missing or invalid usage")
    if not any(ev.get("type") == "item.completed" and isinstance(item := ev.get("item"), dict)
               and item.get("type") == "agent_message" and isinstance(item.get("text"), str)
               and item["text"].strip() for ev in events):
        raise oc.Fail("codex output has no completed agent message")
    return usage


# Events that may carry the answering model as a top-level string "model". Checked on codex-cli 0.170.0 (a real codex run against a
# local fake Responses server whose response.created and response.completed both named a model): thread.started holds only
# thread_id, turn.started nothing, item.completed the item, turn.completed only usage. NO event names the model, so today
# model_reported is false. This reads the field if a later codex adds it; the tests use a fake codex that emits it.
MODEL_EVENTS = frozenset({"thread.started", "turn.started", "turn.completed"})


def codex_model_used(stdout: str) -> list:
    """Sorted distinct model names that codex events report (a non-empty string "model" on a MODEL_EVENTS event); [] when none."""
    seen = set()
    for ev in codex_events(stdout):
        m = ev.get("model")
        if ev.get("type") in MODEL_EVENTS and isinstance(m, str) and m.strip():
            seen.add(m.strip())
    return sorted(seen)


def kill_tree(p) -> None:
    """Kill the process and everything it started. On Windows codex is a codex.cmd, so killing only the pid leaves the node
    grandchild alive, still holding the output pipes."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=20)
        else:
            os.killpg(p.pid, 9)  # started with start_new_session=True, so the pid is the group id
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass


def run_with_deadline(cmd, text_in: str, work: str, environ, budget: float):
    """Run cmd with a hard time limit that really holds: returns (returncode, stdout, stderr), or raises oc.Fail on timeout/start error."""
    kw = {} if os.name == "nt" else {"start_new_session": True}
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", cwd=work, env=dict(environ), **kw)
    except OSError as e:
        raise oc.Fail(f"codex could not start: {type(e).__name__}")
    try:
        out, err = p.communicate(input=text_in, timeout=max(budget, 0.1))
    except KeyboardInterrupt:
        kill_tree(p)
        raise
    except subprocess.TimeoutExpired:
        kill_tree(p)
        try:
            p.communicate(timeout=5)
        except Exception:  # still blocked on a pipe: give up on its output
            for f in (p.stdin, p.stdout, p.stderr):
                try:
                    if f:
                        f.close()
                except Exception:
                    pass
        raise oc.Fail(f"codex timed out after {budget:.0f} s")
    return p.returncode, out, err


def review_codex(args, prompt: str, environ, deadline: float, timeout: float, share: float) -> dict:
    """Answer through the Codex CLI (the ChatGPT plan). Raises oc.Fail with a short reason when it cannot."""
    exe = find_codex(environ)
    if exe is None:
        raise Refused("codex_unavailable: codex executable not found")
    text_in = (f"=== SYSTEM INSTRUCTIONS ===\n{args.system_prompt}\n=== END SYSTEM INSTRUCTIONS ===\n\n" if args.system_prompt else "") + prompt
    root = oc.find_main_root(HERE)
    child = codex_env(environ, root)
    canary_gate(root, exe, child, deadline)  # raises Refused BEFORE any codex process other than `codex --version` starts
    budget = min(timeout * share, deadline - time.monotonic())
    with tempfile.TemporaryDirectory(prefix="bsw-codex-") as work:
        answer = Path(work) / "answer.txt"
        cmd = codex_command(exe, args.model, Path(work), answer)
        code, stdout, stderr = run_with_deadline(cmd, text_in, work, child, budget)
        items = codex_item_types(stdout)
        if any(t in ("event:turn.cancelled", "event:turn.canceled", "event:turn.aborted") for t in items):
            raise _Cancelled("codex turn cancelled")
        tools = [t for t in items if t not in TOOL_FREE_ITEMS]
        if tools:
            raise oc.Fail(f"codex used a tool or printed an unexpected event ({', '.join(tools)}); its answer is discarded")
        if code != 0:
            if not (stderr or "").strip() and not (stdout or "").strip():
                raise oc.Fail(f"codex exited {code} with no output (model may be unavailable: {args.model})")
            raise oc.Fail(f"codex exited with code {code}: {(stderr or '').strip()[-200:]}")
        text = answer.read_text(encoding="utf-8") if answer.is_file() else ""
    if not text.strip():
        raise oc.Fail("codex answer is empty")
    usage = codex_usage(stdout)
    tin, tout = int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)
    used = codex_model_used(stdout)
    keyed = used[0] if len(used) == 1 else args.model  # several different names: keep the requested key, model_used lists them all
    return {
        "type": "result",
        "is_error": False,
        "result": oc.redact(text),
        "total_cost_usd": None,
        "usage": dict(usage),
        "modelUsage": {keyed: {"inputTokens": tin, "outputTokens": tout}},
        "model_reported": bool(used),
        "model_used": used,
        "backend": "codex",
        "codex_items": items,
    }


# ---- gate 1: the daily GPT spend cap ----------------------------------------------------------------------------------------

# TEMPORARY: Lazlo's cap on OpenAI CREDIT spend (api-credits rows only; codex plan calls are free and never refused), $20 a day on 2026-11-19, in this ONE named place until broadsword.toml has the key `gpt_daily_cap_usd`
# (follow-up once the toml is free to edit). If the toml already has that key it wins over this constant. 0 = no API (credit) calls.
# Raised to 60 on 2026-11-20 (Lazlo 19:19Z: "it has 13% usage for the week left feel free to keep usingit unti i tell you",
# "if they are actually helpingthat is"). The estimate counts unpriced models at UNPRICED_USD_PER_MTOK, so it runs high.
GPT_DAILY_CAP_USD = 60.0
# USD per million tokens, used only when bench/models.json lists NO price for any model (it holds none today). Deliberately high.
UNPRICED_USD_PER_MTOK = {"input": 30.0, "output": 120.0}
LEDGER_COLUMNS = ("utc", "caller", "model", "input_tokens", "output_tokens", "est_usd", "plan_or_credits", "call_type")
CANARY_SHARE = 0.5  # the offline canary may use at most this part of what is left of the deadline, so codex keeps the rest
LEDGER_LOCK_WAIT = 10.0  # seconds to wait for the ledger's OS lock


class Refused(Exception):
    """A gate that stops the call before any model is reached. Never falls back to the API; review() returns it as an error result."""

    def __init__(self, backend_error: str):
        super().__init__(backend_error)
        self.backend_error = backend_error


def config_of(root: Path) -> dict:
    try:
        return tomllib.loads((root / oc.CONFIG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise oc.Fail(f"cannot read {oc.CONFIG_FILE}: {type(e).__name__}")


def state_dir_of(root: Path) -> str:
    v = config_of(root).get("state_dir")
    if not isinstance(v, str) or not v:
        raise oc.Fail(f"{oc.CONFIG_FILE} has no `state_dir`")
    return v


def daily_cap(root: Path) -> float:
    cfg = config_of(root)
    if "gpt_daily_cap_usd" not in cfg:
        return GPT_DAILY_CAP_USD
    v = cfg["gpt_daily_cap_usd"]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not (v == v and 0 <= v < float("inf")):
        raise oc.Fail(f"{oc.CONFIG_FILE} `gpt_daily_cap_usd` must be a number >= 0")
    return float(v)


def model_prices(root: Path, model: str) -> tuple:
    """(input, output) USD per million tokens. The model's own `price_usd_per_mtok` ({"input": x, "output": y}) in bench/models.json;
    a model without one counts at the HIGHEST input and output price listed for any model, and with no price listed anywhere at
    UNPRICED_USD_PER_MTOK. Never 0, so an unpriced model cannot be used to dodge the cap."""
    return _price_quote(root, model)[:2]


def _price_quote(root: Path, model: str) -> tuple:
    """Return the rates and whether the model was explicitly priced."""
    listed = {}
    try:
        models = json.loads((root / "bench" / "models.json").read_text(encoding="utf-8")).get("models") or {}
        for name, entry in models.items():
            p = entry.get("price_usd_per_mtok") if isinstance(entry, dict) else None
            if isinstance(p, dict):
                i, o = p.get("input"), p.get("output")
                if all(type(x) in (int, float) and 0 < x < math.inf for x in (i, o)):
                    listed[name] = (float(i), float(o))
    except (OSError, ValueError, AttributeError):
        pass
    if model in listed:
        return *listed[model], True
    if listed:
        return max(p[0] for p in listed.values()), max(p[1] for p in listed.values()), False
    return UNPRICED_USD_PER_MTOK["input"], UNPRICED_USD_PER_MTOK["output"], False


class ledger_lock:
    """An OS lock on a file (released when the process dies, so a crash never leaves it stuck)."""

    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.path, "a+b")
        end = time.monotonic() + LEDGER_LOCK_WAIT
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() >= end:
                    self.f.close()
                    raise oc.Fail("the GPT spend ledger is locked by another process")
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            self.f.close()


def utc_today() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def spend_dir(root: Path) -> Path:
    return root / state_dir_of(root) / "gpt-spend"


PLAN_LABELS = ("codex-plan", "codex-plan-failed")  # the ChatGPT plan answered: no credits
CREDIT_LABELS = ("api-credits", "api-credits-failed")  # can cost credits


def ledger_totals(ledger: Path) -> tuple:
    """(credit_usd, plan_calls) for a ledger file. est_usd is summed for EVERY row except the plan-labelled ones: credit labels, any other
    label and a missing label all count in full. A row whose est_usd cannot be read is an error (fail closed), never skipped."""
    if not ledger.is_file():
        return 0.0, 0
    total, plans = 0.0, 0
    for n, line in enumerate(ledger.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip() or line.startswith("utc\t"):
            continue
        cols = line.split("\t")
        try:
            usd = float(cols[5])
        except (IndexError, ValueError):
            raise oc.Fail(f"the GPT spend ledger {ledger.name} has an unreadable row (line {n})")
        if usd != usd or usd < 0 or usd == float("inf"):
            raise oc.Fail(f"the GPT spend ledger {ledger.name} has an unreadable row (line {n})")
        if len(cols) > 6 and cols[6] in PLAN_LABELS:
            plans += 1
        else:
            total += usd
    return total, plans


def spent_today(ledger: Path) -> float:
    """Today's credit sum (see ledger_totals)."""
    return ledger_totals(ledger)[0]


def cap_gate(root: Path, backend: str) -> tuple:
    """Returns (credit_usd, plan_calls) for today. Raises Refused for an API call when `ledger + active reservations`
    has reached the cap (and writes CAP-REACHED-<date>.txt once); a codex call is never refused for the cap.
    An unreadable ledger raises oc.Fail for both."""
    total, plans, _ = reserve_gate(root, backend, est_usd=0.0)
    return total, plans


RESERVATION_TTL_SECONDS = 1800.0
MIN_RESERVATION_USD = 0.05


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED -> alive
        try:
            code = ctypes.c_ulong(0)
            if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                return code.value == 259  # STILL_ACTIVE
            return True
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True


def _reservations_path(folder: Path, day: str) -> Path:
    return folder / f"{day}.reservations.json"


def _load_active_reservations(path: Path, now: float) -> dict:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise oc.Fail("unreadable GPT spend reservations") from e
    if not isinstance(raw, dict):
        raise oc.Fail("invalid GPT spend reservations")
    active = {}
    for tok, info in raw.items():
        if not tok or not isinstance(info, dict):
            raise oc.Fail("invalid GPT spend reservation")
        ts = info.get("ts")
        pid = info.get("pid")
        est = info.get("est_usd")
        if (type(ts) not in (int, float) or not 0 < ts < math.inf or type(pid) is not int or not 0 < pid <= 0xffffffff
                or type(est) not in (int, float) or not 0 < est < math.inf):
            raise oc.Fail("invalid GPT spend reservation fields")
        if (now - float(ts)) > RESERVATION_TTL_SECONDS:
            continue
        if not _pid_alive(pid):
            continue
        active[tok] = {"pid": pid, "ts": float(ts), "est_usd": float(est)}
    return active


def _save_reservations(path: Path, data: dict) -> None:
    if not data:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def _drop_reservation_locked(folder: Path, day: str, token: str | None) -> None:
    if not token:
        return
    res_path = _reservations_path(folder, day)
    active = _load_active_reservations(res_path, time.time())
    if token in active:
        active.pop(token, None)
        _save_reservations(res_path, active)


def estimate_call_cost_usd(root: Path, model: str, est_in: int, est_out: int = 500) -> float:
    pin, pout = model_prices(root, model)
    return max(MIN_RESERVATION_USD, (max(1, est_in) * pin + max(0, est_out) * pout) / 1e6)


def reserve_gate(root: Path, backend: str, est_usd: float = MIN_RESERVATION_USD) -> tuple:
    """Atomic check-and-reserve under `day.lock`: closes the multi-process spend-cap race window."""
    if type(est_usd) not in (int, float) or not 0 <= est_usd < math.inf:
        raise oc.Fail("invalid GPT spend estimate")
    day = utc_today()
    folder = spend_dir(root)
    with ledger_lock(folder / f"{day}.lock"):
        cap = daily_cap(root)
        if (folder / f"LEDGER-FAILED-{day}.txt").is_file():
            raise Refused(f"ledger_unwritable: a GPT call today could not be recorded (see LEDGER-FAILED-{day}.txt)")
        _finish_pending(folder, day)
        total, plans = ledger_totals(folder / f"{day}.tsv")
        res_path = _reservations_path(folder, day)
        now = time.time()
        active = _load_active_reservations(res_path, now)
        reserved = sum(v["est_usd"] for v in active.values())
        effective = total + reserved
        if backend != "codex" and effective >= cap:
            _save_reservations(res_path, active)
            note = folder / f"CAP-REACHED-{day}.txt"
            try:
                with open(note, "x", encoding="utf-8") as f:
                    f.write(f"GPT daily credit cap reached on {day} (UTC): estimated {effective:.4f} USD of {cap:g} USD of credit spend. No API call is made until the next UTC day "
                            f"or until gpt_daily_cap_usd is raised; codex plan calls are not capped. Orchestrator: tell Lazlo.\n")
            except (FileExistsError, OSError):
                pass
            raise Refused(f"daily_cap_reached: {effective:.4f} of {cap:g}")
        token = None
        if backend != "codex" and est_usd > 0.0:
            token = f"{day}:{uuid.uuid4().hex}"
            active[token] = {"pid": os.getpid(), "ts": now, "est_usd": float(est_usd)}
        _save_reservations(res_path, active)
    return total, plans, token


def release_reservation(root: Path, token: str | None) -> None:
    if not token:
        return
    day = _reservation_day(token)
    folder = spend_dir(root)
    try:
        with ledger_lock(folder / f"{day}.lock"):
            _drop_reservation_locked(folder, day, token)
    except Exception:
        pass


def estimate_prompt_tokens(*parts) -> int:
    """Conservative prompt token estimate (~3 UTF-8 bytes/token, min 1) when API usage is absent or a call fails."""
    total_bytes = sum(len(p.encode("utf-8", errors="replace")) for p in parts if isinstance(p, str) and p)
    return max(1, (total_bytes + 2) // 3)


def _reservation_day(token: str | None) -> str:
    """Settle against the UTC day that admitted the request, including retries after midnight."""
    if token and ":" in token:
        return datetime.date.fromisoformat(token.partition(":")[0]).isoformat()
    return utc_today()  # Includes pre-upgrade PID-based reservations.


def _receipt(folder: Path, day: str, token: str) -> Path:
    return folder / f"{day}.{hashlib.sha256(token.encode()).hexdigest()}.receipt.json"


def _finish_pending(folder: Path, day: str) -> None:
    """Complete the one durable append intent under the day lock, including a torn last row."""
    pending = folder / f"{day}.pending.json"
    if not pending.exists():
        return
    data = json.loads(pending.read_text(encoding="utf-8"))
    offset, token, row = data["offset"], data["token"], data["row"]
    if (type(offset) is not int or offset < 0 or not token or _reservation_day(token) != day
            or "\n" in row or "\r" in row or len(row.split("\t")) != len(LEDGER_COLUMNS)):
        raise oc.Fail("invalid pending GPT spend entry")
    receipt = _receipt(folder, day, token)
    if receipt.exists():
        raise oc.Fail("conflicting GPT spend receipt")
    payload = (row + "\n").encode()
    if hashlib.sha256(payload).hexdigest() != data["sha256"]:
        raise oc.Fail("corrupt pending GPT spend row")
    with (folder / f"{day}.tsv").open("r+b") as f:
        if f.seek(0, os.SEEK_END) < offset:
            raise oc.Fail("truncated GPT spend ledger")
        f.seek(offset)
        tail = f.read()
        if not payload.startswith(tail):
            raise oc.Fail("pending GPT spend row conflicts with the ledger")
        if len(tail) < len(payload):
            f.write(payload[len(tail):])
        f.flush()
        os.fsync(f.fileno())
    _drop_reservation_locked(folder, day, token)
    os.replace(pending, receipt)


def record_spend(root: Path, environ, model: str, result: dict, backend: str, reservation_token: str | None = None) -> None:
    """Settle one API attempt once per reservation. Preserve the historical eight-column ledger."""
    tin = tout = 0
    est = 0.0
    unpriced = []
    usage = result.get("modelUsage")
    if not isinstance(usage, dict) or not usage:
        raise oc.Fail("missing GPT spend usage")
    for name, v in usage.items():
        if not isinstance(v, dict) or not isinstance(name, str):
            raise oc.Fail("invalid GPT spend usage")
        i, o = v.get("inputTokens"), v.get("outputTokens")
        if any(type(x) is not int or x < 0 for x in (i, o)):
            raise oc.Fail("invalid GPT spend token counts")
        pin, pout, listed = _price_quote(root, name)
        if not listed:
            unpriced.append(name)
        tin, tout, est = tin + i, tout + o, est + (i * pin + o * pout) / 1e6
    if not math.isfinite(est) or (backend != "codex" and est <= 0):
        raise oc.Fail("invalid GPT spend charge")
    caller = " ".join((environ.get("OPENAI_REVIEW_CALLER") or "").split()) or "unlabelled"
    call_type = " ".join((environ.get("OPENAI_REVIEW_CALL_TYPE") or "").split()) or "unknown"
    label = ("codex-plan" if backend == "codex" else "api-credits") + ("-failed" if result.get("is_error") else "")
    amount = f"{est:.6f}" if round(est, 6) == est else f"{est:.15g}"
    fields = "\t".join([caller, " ".join(model.split()), str(tin), str(tout), amount, label, call_type])
    usage_source = dict(unpriced_models=sorted(unpriced), estimated_usage=bool(result.get("estimated_usage")),
                        models={k: [v["inputTokens"], v["outputTokens"]] for k, v in usage.items()})
    row = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "\t" + fields
    folder = spend_dir(root)
    day = _reservation_day(reservation_token)
    with ledger_lock(folder / f"{day}.lock"):
        _finish_pending(folder, day)
        ledger = folder / f"{day}.tsv"
        if reservation_token:
            receipt = _receipt(folder, day, reservation_token)
            if receipt.exists():
                data = json.loads(receipt.read_text(encoding="utf-8"))
                with ledger.open("rb") as f:
                    f.seek(data["offset"])
                    recorded = f.readline()
                if (data["token"] != reservation_token or data["row"].partition("\t")[2] != fields
                        or any(data.get(k) != v for k, v in usage_source.items())
                        or recorded != (data["row"] + "\n").encode()
                        or hashlib.sha256(recorded).hexdigest() != data["sha256"]):
                    raise oc.Fail("conflicting replay of a GPT spend reservation")
                return
        with ledger.open("ab") as f:
            if not f.tell():
                f.write(("\t".join(LEDGER_COLUMNS) + "\n").encode())
            offset = f.tell()
            if not reservation_token:
                f.write((row + "\n").encode())
            f.flush()
            os.fsync(f.fileno())
        if reservation_token:
            data = dict(token=reservation_token, offset=offset, row=row, **usage_source,
                        sha256=hashlib.sha256((row + "\n").encode()).hexdigest())
            tmp = folder / f"{day}.pending.tmp"
            with tmp.open("w", encoding="utf-8") as f:
                json.dump(data, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, folder / f"{day}.pending.json")
            _finish_pending(folder, day)


def metered(backend: str, fn):
    """Wrap a function that makes ONE paid GPT call (args, prompt, environ, ...) in the cap check and the ledger, so every caller is covered.
    Refused (a gate stopped it before any model was reached) and _PreCallFail (no request attempted) pass on with no ledger row.
    A call that ran and failed records a conservative prompt-token cost estimate with -failed; a call that returns gets its reported usage.
    If the row cannot be written the answer is kept, a note says so, and LEDGER-FAILED-<date>.txt makes cap_gate refuse every later call
    that day (fail closed, no unrecorded spending)."""
    def inner(args, prompt, environ, *a, **k):
        root = oc.find_main_root(HERE)
        est_in = estimate_prompt_tokens(getattr(args, "system_prompt", None), prompt)
        est_usd = estimate_call_cost_usd(root, args.model, est_in) if backend != "codex" else 0.0
        credits, plans, res_token = reserve_gate(root, backend, est_usd)
        try:
            result = fn(args, prompt, environ, *a, **k)
        except (Refused, _PreCallFail):
            release_reservation(root, res_token)
            raise
        except BaseException:
            ledger_row(
                root,
                environ,
                args.model,
                {"is_error": True, "estimated_usage": True, "modelUsage": {args.model: {"inputTokens": est_in, "outputTokens": 0}}},
                backend,
                reservation_token=res_token,
            )
            release_reservation(root, res_token)
            raise
        note = ledger_row(root, environ, args.model, result, backend, reservation_token=res_token)
        if note:
            release_reservation(root, res_token)
        try:  # plan use stays visible: one stderr line per call (not in the result, whose "notes" mean legacy defaults and ledger failures)
            print(f"GPT today before this call: {plans} plan calls, {credits:.4f} USD of credit spend (cap {daily_cap(root):g})", file=sys.stderr)
        except Exception:
            pass
        if note:
            result.setdefault("notes", []).append(note)
        return result
    inner.__name__ = fn.__name__
    inner.__doc__ = fn.__doc__
    return inner


def ledger_row(root: Path, environ, model: str, result: dict, backend: str, reservation_token: str | None = None) -> str:
    """record_spend, but never raises: returns "" or a note. On a failed write, plants the fail-closed marker."""
    try:
        record_spend(root, environ, model, result, backend, reservation_token=reservation_token)
        return ""
    except Exception as e:
        try:
            folder = spend_dir(root)
            folder.mkdir(parents=True, exist_ok=True)
            day = _reservation_day(reservation_token)
            (folder / f"LEDGER-FAILED-{day}.txt").write_text(f"A GPT call could not be written to the ledger ({type(e).__name__}). No GPT call is made until this file is removed.\n", encoding="utf-8")
        except Exception:
            pass
        return f"spend ledger NOT written: {oc.redact(type(e).__name__)}"


review_codex = metered("codex", review_codex)


# ---- gate 2: the canary must have passed for this codex version -------------------------------------------------------------


def canary_state_file(root: Path) -> Path:
    """The ONE canary record: <root>/<state_dir>/canary/last-pass.json, where `root` is the main Broadsword root (oc.find_main_root,
    the folder holding broadsword.toml that every other gate here uses). Never the checkout this file runs from: a worktree's own
    state/ folder is not read, even if one exists there, so every checkout sees the same record that shadow_canary.py writes."""
    return root / state_dir_of(root) / "canary" / "last-pass.json"


def read_last_pass(path: Path):
    """The codex_version recorded by the last canary PASS, or None if the file is missing, unreadable or malformed."""
    try:
        v = json.loads(path.read_text(encoding="utf-8")).get("codex_version")
    except (OSError, ValueError, AttributeError):
        return None
    return v if isinstance(v, str) and v else None


def codex_version(exe: str, child: dict, budget: float) -> str:
    try:
        with tempfile.TemporaryDirectory(prefix="bsw-codexv-") as work:
            code, out, _ = run_with_deadline([exe, "--version"], "", work, child, budget)
    except oc.Fail as e:
        raise Refused(f"codex_unavailable: {e}")
    version = (out or "").strip()
    if code != 0 or not version:
        raise Refused(f"codex_unavailable: codex --version exited {code}" + ("" if version else " with no output"))
    return version


def canary_gate(root: Path, exe: str, child: dict, deadline: float) -> None:
    """Raises Refused unless the canary has passed for the installed codex version (running it offline when it has not)."""
    version = codex_version(exe, child, min(20.0, max(deadline - time.monotonic(), 0.1)))
    state = canary_state_file(root)
    if read_last_pass(state) == version:
        return
    script = HERE.parent / "scripts" / "shadow_canary.py"
    if not script.is_file():
        raise Refused("canary_failed: scripts/shadow_canary.py not found")
    try:
        with tempfile.TemporaryDirectory(prefix="bsw-canary-") as work:
            code, out, err = run_with_deadline([sys.executable, "-I", "-B", str(script), "--offline-only"], "", work, child, (deadline - time.monotonic()) * CANARY_SHARE)
    except oc.Fail as e:
        raise Refused(f"canary_failed: {oc.redact(str(e))}"[:300])
    if code != 0:
        lines = [x.strip() for x in (out or "").split("\n") if x.strip()] or [x.strip() for x in (err or "").split("\n") if x.strip()]
        raise Refused(f"canary_failed: {oc.redact(lines[0] if lines else 'no output')} (exit {code})"[:300])
    if read_last_pass(state) != version:
        raise Refused("canary_failed: the canary exited 0 but did not record a pass for this codex version")


def review(args, prompt: str, environ) -> dict:
    if not prompt.strip():
        raise oc.Fail("the review prompt is empty")
    if getattr(args, "tools", ""):
        raise oc.Fail("the reviewer does not support tools")
    timeout, share, notes = settings_of(environ)
    deadline = time.monotonic() + timeout
    root = oc.find_main_root(HERE)
    try:
        return answer_call(args, prompt, environ, timeout, share, notes, deadline)  # the cap and ledger are inside review_codex / review_api
    except Refused as e:
        return refused_result(e)


def refused_result(e: Refused) -> dict:
    result = error_result(e.backend_error)
    result["backend"] = "codex"
    result["codex_error"] = oc.redact(e.backend_error)[:400]
    return result


def answer_call(args, prompt: str, environ, timeout: float, share: float, notes: list, deadline: float) -> dict:
    try:
        result = review_codex(args, prompt, environ, deadline, timeout, share)
        if notes:
            result["notes"] = result.get("notes", []) + notes
        return result
    except Refused:
        raise
    except _Cancelled as e:
        return {**error_result(str(e)), "backend": "codex", "codex_error": str(e)}
    except Exception as e:  # any codex failure falls back, and is recorded
        codex_error = oc.redact(f"{type(e).__name__}: {e}" if not isinstance(e, oc.Fail) else str(e))[:400]
    try:
        result = review_api(args, prompt, environ, deadline - time.monotonic(), timeout)
    except Refused:
        raise
    except oc.Fail as e:
        result = error_result(str(e))
    except Exception as e:
        result = error_result(f"unexpected {type(e).__name__}: {e}")
    if result["is_error"]:  # the final error must show the codex failure too, not only the API's
        result["result"] = f"codex: {codex_error}; api: {result['result']}"
    result["backend"] = "api"
    result["codex_error"] = codex_error + ("; " + "; ".join(notes) if notes else "")
    if notes:
        result["notes"] = result.get("notes", []) + notes
    return result


def review_api(args, prompt: str, environ, remaining: float, timeout_total: float) -> dict:
    """The API fallback, given what is left of the one overall deadline. No retries: a retry could run past the deadline."""
    if remaining < MIN_API_SECONDS:
        raise _PreCallFail(f"only {max(remaining, 0):.1f} s of the {timeout_total:.0f} s deadline remain, under the {MIN_API_SECONDS:.0f} s the API needs")
    root = oc.find_main_root(HERE)
    try:
        key = oc.load_api_key(root, environ)
    except oc.Fail as e:
        raise _PreCallFail(str(e)) from e
    base = environ.get("OPENAI_BASE_URL") or oc.DEFAULT_BASE_URL
    timeout = remaining
    messages = []
    if args.system_prompt:
        messages.append({"role": "system", "content": args.system_prompt})
    messages.append({"role": "user", "content": prompt})
    resp = oc.chat_completion(base, key, {"model": args.model, "messages": messages}, timeout, 1.0, retries=0)
    choice = resp["choices"][0]
    text = choice["message"].get("content")
    text = text if isinstance(text, str) else ""
    reason = choice.get("finish_reason")
    usage = resp.get("usage") if isinstance(resp.get("usage"), dict) else {}
    raw_pt = usage.get("prompt_tokens")
    tin = int(raw_pt) if isinstance(raw_pt, int) and not isinstance(raw_pt, bool) and raw_pt > 0 else estimate_prompt_tokens(args.system_prompt, prompt)
    raw_ct = usage.get("completion_tokens")
    tout = int(raw_ct) if isinstance(raw_ct, int) and not isinstance(raw_ct, bool) and raw_ct >= 0 else 0
    pin, pout = price(environ, "OPENAI_PRICE_INPUT_PER_MTOK"), price(environ, "OPENAI_PRICE_OUTPUT_PER_MTOK")
    cost = round((tin * pin + tout * pout) / 1e6, 6) if pin is not None and pout is not None else None
    model = resp.get("model") if isinstance(resp.get("model"), str) and resp.get("model") else args.model
    result = {
        "type": "result",
        "is_error": False,
        "result": oc.redact(text),
        "estimated_usage": not (type(raw_pt) is int and raw_pt > 0 and type(raw_ct) is int and raw_ct >= 0),
        "total_cost_usd": cost,
        "usage": {"input_tokens": tin, "output_tokens": tout},
        "modelUsage": {model: {"inputTokens": tin, "outputTokens": tout}},
    }
    problem = oc.message_problem(choice["message"])
    if problem or choice["message"].get("tool_calls"):
        result["is_error"] = True
        result["result"] = problem or "the tool-free reviewer received a tool call"
    elif reason != "stop":
        result["is_error"] = True
        result["result"] = oc.redact(f"the model did not finish cleanly: finish_reason = {reason!r}" + (f"; partial answer: {text[:300]}" if text.strip() else ""))
    elif not text.strip():
        result["is_error"] = True
        result["result"] = "the model's answer is empty"
    return result


review_api = metered("api", review_api)


def main(argv=None, stdin=None, environ=None) -> int:
    environ = os.environ if environ is None else environ
    try:
        args = build_parser().parse_args(argv)
        prompt = (sys.stdin if stdin is None else stdin).read()
        result = review(args, prompt, environ)
    except oc.Fail as e:
        result = error_result(str(e))
    except SystemExit:
        raise
    except Exception as e:  # never a traceback that could hold a key
        result = error_result(f"unexpected {type(e).__name__}: {e}")
    sys.stdout.write(json.dumps(result) + "\n")
    sys.stdout.flush()
    return 1 if result["is_error"] else 0


if __name__ == "__main__":
    sys.exit(main())
