"""Handle one headless CLI call and its saved JSON receipt without loading credentials."""
import json
import re
import subprocess
import sys


def diagnostic(text):
    """Redact before truncation so a clipped credential cannot escape its prefix."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", str(text))
    text = re.sub(r"(?i)\b(?:bearer|basic)\s+\S+|\bsk-[\w.-]+", "[redacted]", text)
    text = re.sub(
        r"""(?i)(?:[\w.-]*(?:api[_-]?key|token|password|secret|authorization|cookie)|x-api-key)["']?\s*[:=]\s*[^\r\n]+""",
        "[redacted]", text)
    return " ".join(text.split())[-500:]


def valid_cost(cost):
    return type(cost) in (int, float) and 0 <= cost <= sys.float_info.max


def failure(reply, code):
    if not isinstance(reply, dict):
        return "expected a JSON object"
    failed = reply.get("is_error") or str(reply.get("subtype", "")).startswith("error")
    detail = diagnostic(reply.get("error") or (reply.get("result") if failed else "") or "")
    if type(code) is not int:
        return detail or "invalid or missing CLI exit code"
    if code != 0:
        return f"CLI exit code {code}" + (f" | {detail}" if detail else "")
    if failed or reply.get("error"):
        return detail or "CLI reported an error"
    result = reply.get("result")
    if not isinstance(result, str) or not result.strip():
        return "missing or empty text result"
    for name in ("modelUsage", "usage"):
        if reply.get(name) is not None and not isinstance(reply[name], dict):
            return f"invalid {name}"
    for name, count in (reply.get("usage") or {}).items():
        if name.endswith("_tokens") and (type(count) is not int or not 0 <= count <= sys.maxsize):
            return "invalid token count"
    if any(not isinstance(info, dict) for info in (reply.get("modelUsage") or {}).values()):
        return "invalid model usage"
    cost = reply.get("total_cost_usd")
    if cost is not None and not valid_cost(cost):
        return "invalid total_cost_usd"
    return None


def call(args, *, timeout, **kwargs):
    """Return a valid response or a bounded failure record. Never grade a partial reply."""
    code, reply, stderr = None, {}, b""
    try:
        proc = subprocess.run(args, capture_output=True, timeout=timeout, **kwargs)
    except subprocess.TimeoutExpired as exc:
        problem = f"model call timed out after {timeout}s"
        stderr = exc.stderr or b""
    except OSError as exc:
        problem = f"CLI launch failed ({type(exc).__name__})"
    else:
        code, stderr = proc.returncode, proc.stderr
        try:
            reply = json.loads(proc.stdout)
        except (ValueError, UnicodeError):
            problem = f"invalid CLI JSON (exit {code})"
        else:
            problem = failure(reply, code)
    if problem is None:
        return reply, code
    detail = diagnostic(stderr)
    error = problem + (f" | {detail}" if detail else "")
    # Preserve billable work, without persisting arbitrary failed stdout or a partial answer.
    rec = {"result": "", "is_error": True, "error": error, "exit": code}
    if isinstance(reply, dict):
        cost = reply.get("total_cost_usd")
        if valid_cost(cost):
            rec["total_cost_usd"] = cost
        usage = reply.get("usage")
        if isinstance(usage, dict):
            rec["usage"] = {k: v for k, v in usage.items() if k.endswith("_tokens") and type(v) is int and 0 <= v <= sys.maxsize}
    return rec, code
