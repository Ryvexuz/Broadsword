#!/usr/bin/env python3
# usage: logjob.py <id> <result> [chore_type] [agent] [model] [effort]
#        optional: --effort <level> anywhere after <result>; BS_EFFORT is used when no effort is given.
#        Without either, usage log_job infers effort from the model suffix or the job transcript.
# Delegates to `python3 -m scripts.chores.usage log_job` so Stage 0 / V1b fields populate.
import json, os, subprocess, sys

W = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(W))
jid = sys.argv[1]
res = sys.argv[2]
args = sys.argv[1:]
effort_override = None
if "--effort" in args:
    i = args.index("--effort")
    effort_override = args[i + 1] if i + 1 < len(args) else None
    del args[i:i + 2]
args = [a for a in args if a != ""]
ct_override = args[2] if len(args) > 2 else None
agent_override = args[3] if len(args) > 3 else None
model_override = args[4] if len(args) > 4 else None
if effort_override is None and len(args) > 5:
    effort_override = args[5]

json_path = f"{W}/{jid}.json"
start_path = f"{W}/{jid}.start"
exit_path = f"{W}/{jid}.exit"

# Read first JSON object safely (handles multi-line / trailing output)
first_obj = {}
try:
    with open(json_path) as f:
        for line in f:
            line = line.strip()
            if line.startswith("{"):
                first_obj = json.loads(line)
                break
except Exception:
    pass

if "total_cost_usd" in first_obj or jid.startswith("OP-"):
    default_agent, default_model, default_ct = "claude", "claude-opus", "review"
elif "HR-" in jid or "helium" in str(first_obj).lower():
    default_agent, default_model, default_ct = "helium", "gemini-helium-high", "implementation"
else:
    default_agent, default_model, default_ct = "neon", "gemini-4-neon-high", "implementation"

# agy: record the model the CLI actually ran (the "Print mode: starting" line of the
# CLI log for this job's conversation) instead of a passed or default *-high label.
def agy_ran_model(cid):
    if not isinstance(cid, str) or not cid:
        return None
    import glob, re
    logdir = os.path.expanduser("~/.gemini/antigravity-cli/log")
    start = re.compile(r'Print mode: starting \(.*model="([^"]+)"')
    conv = "conversation=" + cid
    found = set()
    try:
        start_epoch = float(open(start_path).read().strip())
    except Exception:
        start_epoch = None
    for path in glob.glob(os.path.join(logdir, "cli-*.log")):
        if start_epoch is not None:
            try:
                m = os.path.getmtime(path)
                if m < start_epoch - 60 or m > start_epoch + 6 * 3600:
                    continue
            except OSError:
                continue
        try:
            text = open(path, errors="replace").read()
        except OSError:
            continue
        if conv not in text:
            continue
        m = start.search(text)
        if m:
            found.add(m.group(1))
    return found.pop() if len(found) == 1 else None

AGY_LEVELS = ("none", "low", "medium", "high", "xhigh", "max")
AGY_PREFIX = {"neon": "gemini-4-neon", "helium": "gemini-helium"}

def agy_transcript_model(cid):
    """Model of the job's agy transcript (PLANNER_RESPONSE entries), or None."""
    if not isinstance(cid, str) or not cid or "/" in cid:
        return None
    path = os.path.expanduser(f"~/.gemini/antigravity-cli/brain/{cid}/.system_generated/logs/transcript_full.jsonl")
    models = set()
    try:
        with open(path, errors="replace") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("type") == "PLANNER_RESPONSE" and isinstance(e.get("model"), str):
                    models.add(e["model"])
    except OSError:
        return None
    return models.pop() if len(models) == 1 else None

def agy_fallback_model(agent, model, effort, cid):
    level = (effort or "").strip().lower()
    if level in AGY_LEVELS and agent in AGY_PREFIX:
        return f"{AGY_PREFIX[agent]}-{level}"
    tm = agy_transcript_model(cid)
    if tm and tm.startswith(AGY_PREFIX.get(agent, "\0")):
        return tm
    return model

agent = agent_override or default_agent
if agent == "opus":
    agent = "claude"
model = model_override or default_model
if agent in ("neon", "helium"):
    ran = agy_ran_model(first_obj.get("conversation_id"))
    if ran:
        model = ran
    else:
        # Fallback when no single CLI log with the "Print mode: starting" line matches
        # (Jan 1, 2027: 11 of the 12 M12-E2 low re-reviews were logged *-high this way).
        # Use the effort passed explicitly (--effort or the 6th argument), else the model
        # recorded in the job's agy transcript. Otherwise keep the old label.
        model = agy_fallback_model(agent, model, effort_override, first_obj.get("conversation_id"))
ct = ct_override or default_ct
if ct == "writer":
    ct = "implementation"

cmd = [
    sys.executable, "-m", "scripts.chores.usage", "log_job",
    "--job-id", f"backlog-{jid}",
    "--agent", agent,
    "--model", model,
    "--chore-type", ct,
    "--files", json_path,
    "--start-file", start_path,
    "--result", res,
]
if os.path.exists(exit_path):
    cmd.extend(["--exit-file", exit_path])
if effort_override:
    cmd.extend(["--effort", effort_override])

subprocess.run(cmd, cwd=REPO, check=True)
with open(f"{W}/.logged", "a") as f:
    f.write(f"logged {jid}\n")
print("logged", jid, res, agent, model, ct)
