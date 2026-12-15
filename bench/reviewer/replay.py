"""Gate-prompt replay: the queue's low-risk gating call, re-run on saved queue prompts, for two system-prompt arms.

Usage (from anywhere; paths are resolved from this file):
  BENCH_CWD=<folder outside the project> [BENCH_CLAUDE=<path to claude cli>] \
    python -I -B replay.py <arm> <run> <prompt-dir> <out-dir> <entry-id> [<entry-id> ...]
  python -I -B replay.py --show        print length and sha256 of each arm's system prompt, then exit (no model call)

Arms:
  A  the gate prompt the old queue sent for `--risk low` (SYSTEM_PROMPT_GATE in replay-prompt.txt): prompt_head!, gate_block!,
     prompt_tail!, joined by blank lines as `concat!` does there. Read from replay-prompt.txt with the canary's allow-listed parser
     (scripts/shadow_canary.py prompt_macro), never with a regex of our own.
  B  arm A with the lines of replay-rules-2026-11-20.txt appended to the end of the gate block (one newline between).

The call is the queue's ClaudeCli call: `<cli> -p --system-prompt <arm> --model haiku --tools "" --strict-mcp-config
--max-turns 1 --output-format json`, prompt on stdin, cwd BENCH_CWD (outside the project, so no CLAUDE.md loads), and an
environment without any variable whose name looks like a secret. Every reply's modelUsage must name a haiku model or the
run stops. Receipts go to <out-dir>/<entry>.<arm>.r<run>.json. New receipts bind the model and both prompts.
Stale, unreadable and failed receipts stop replay without a retry. Legacy receipts lack input proof and are labeled.
Every prompt file (<prompt-dir>/<entry>.prompt.txt) is checked to exist and be non-empty before the first paid call.
"""
import hashlib, importlib.util, json, os, pathlib, re, sys, time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
_spec = importlib.util.spec_from_file_location("bench_cli_result", HERE.parent / "cli_result.py")
cli_result = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli_result)
REPLAY_FIXTURE = ROOT / "bench" / "reviewer" / "replay-prompt.txt"
RULES = HERE / "replay-rules-2026-11-20.txt"
MODEL = "haiku"
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASS|PAT|CREDENTIAL|AUTH", re.I)

sys.path.insert(0, str(ROOT / "scripts"))
import shadow_canary as canary  # noqa: E402  (the allow-listed replay-prompt.txt parser)


def macro(name: str) -> str:
    text = REPLAY_FIXTURE.read_bytes().decode("utf-8").replace("\r\n", "\n")
    return canary.prompt_macro(text, canary.code_states(text, REPLAY_FIXTURE), name, REPLAY_FIXTURE)


def arms() -> dict:
    head, block, tail = macro("prompt_head"), macro("gate_block"), macro("prompt_tail")
    # The shadow prompt must be head + tail, as the canary reads it; if not, the layout below is not replay-prompt.txt's.
    if canary.replay_system_prompt(REPLAY_FIXTURE) != head + "\n\n" + tail:
        sys.exit("replay-prompt.txt SYSTEM_PROMPT is not prompt_head!() + blank line + prompt_tail!(): update replay.py first")
    rules = RULES.read_text(encoding="utf-8").rstrip("\n")
    if not rules.strip():
        sys.exit(f"{RULES} is empty")
    a = head + "\n\n" + block + "\n\n" + tail
    b = head + "\n\n" + block + "\n" + rules + "\n\n" + tail
    if rules in block:
        print("note: the rules are already in gate_block!, so arm A already holds them and arm B holds them twice")
    return {"A": a, "B": b}


def scrubbed_env() -> dict:
    return {k: v for k, v in os.environ.items() if not SECRET_NAME.search(k)}


def main() -> int:
    if sys.argv[1:] == ["--show"]:
        for k, v in arms().items():
            print(f"arm {k}: {len(v)} characters, sha256 {hashlib.sha256(v.encode('utf-8')).hexdigest()}")
        return 0
    if len(sys.argv) < 6:
        sys.exit(__doc__)
    arm, run, pdir, odir, ids = sys.argv[1], int(sys.argv[2]), pathlib.Path(sys.argv[3]), pathlib.Path(sys.argv[4]), sys.argv[5:]
    workdir = os.environ.get("BENCH_CWD")
    if not workdir:
        sys.exit("set BENCH_CWD to a folder outside the project")
    wd = pathlib.Path(workdir).resolve()
    if wd == ROOT or ROOT in wd.parents:
        sys.exit("BENCH_CWD must be outside the project")
    system = arms().get(arm)
    if system is None:
        sys.exit(f"unknown arm {arm!r}: A or B")
    prompts = {}
    for i in ids:
        p = pdir / f"{i}.prompt.txt"
        if not p.is_file() or p.stat().st_size == 0:
            sys.exit(f"missing or empty prompt file {p}: nothing was called")
        prompts[i] = p.read_bytes()
    cli = os.environ.get("BENCH_CLAUDE", "claude")
    odir.mkdir(parents=True, exist_ok=True)
    wd.mkdir(parents=True, exist_ok=True)
    total = 0.0
    for i in ids:
        f = odir / f"{i}.{arm}.r{run}.json"
        identity = json.dumps([MODEL, system, hashlib.sha256(prompts[i]).hexdigest()], separators=(",", ":"))
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        fresh = not f.exists()
        if fresh:
            t0 = time.time()
            # Reserve this run before launching. An interrupted receipt must never cause an automatic repeat.
            with f.open("x", encoding="utf-8") as fp:
                j, code = cli_result.call([cli, "-p", "--system-prompt", system, "--model", MODEL, "--tools", "", "--strict-mcp-config",
                                           "--max-turns", "1", "--output-format", "json"],
                                          input=prompts[i], cwd=wd, env=scrubbed_env(), timeout=900)
                j["input_sha256"] = digest
                j["exit"] = code
                json.dump(j, fp)
            print(f"{i}: exit {code}, {time.time() - t0:.0f} s", flush=True)
        else:
            try:
                j = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                sys.exit(f"{f}: unreadable cached response")
            if isinstance(j, dict) and "input_sha256" in j:
                if j["input_sha256"] != digest:
                    sys.exit(f"{f}: cached response belongs to different inputs")
            else:
                print(f"{f}: legacy receipt, original inputs unverified", file=sys.stderr)
            code = j.get("exit", 0) if isinstance(j, dict) else None
        problem = cli_result.failure(j, code)
        if problem is not None:
            sys.exit(f"{f}: {problem}")
        used = list((j.get("modelUsage") or {}).keys())
        if not used or any(not re.fullmatch(r"(?:claude-(?:\d+-)*)?haiku(?:-\d+)*(?:-latest)?", m) for m in used):
            sys.exit(f"{f}: missing or unexpected {MODEL} model identity, stopping")
        c = float(j.get("total_cost_usd") or 0.0)
        total += c if fresh else 0.0
        print(f"{i} arm {arm} run {run}: {used} ${c:.4f}{'' if fresh else ' (reused, not re-bought)'}", flush=True)
    print(f"TOTAL new spend arm {arm} run {run}: ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
