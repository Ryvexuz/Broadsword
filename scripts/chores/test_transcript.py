"""Stage 0 measurement fields from real recorded runs.

Fixtures are excerpts of real runs from 2026-12-16, projected to the fields the
parsers read (tool names, commands, message and step ids, usage):
- GAP-11.json and claude-projects/-forge-GAP11: Claude writer, result_index 2 after
  two background subagents. First four assistant messages and two of one subagent.
- OP-G10.json and claude-projects/-review-OP-G10: read-only Claude review, no shell.
- GAP-10.json and agy-brain: agy swarm lead (all 17 planner steps and the result
  adding the eda-fab member) and that member's first two planner steps that ran commands.
- OCIO2-codex.jsonl: codex exec --json, first four commands, one MCP call, the turn.
- shell-commands.json: four complete Codex commands from OCIO.log and OCIO2.log.
- agy-env.txt: ANTIGRAVITY_SOURCE_METADATA as printed by `env` inside an agy run.
Those excerpts drop tool arguments other than commands, and timestamps, so they only
check tool_calls. The MS0c fixtures below are whole jobs (2026-12-15/16), projected
to the fields _behavior reads (tool names, commands, read ranges, usage, timestamps,
the start of each wake-up message):
- W5N.json and claude-projects/-wave5-W5N: Claude writer with background builds,
  four task notifications and two scheduled wake-ups.
- W5O.json and agy-brain/96ea9c89-...: agy writer with the two full cache misses
  (requests 22 and 43) and seven empty wait yields named in review/stage-specs.md.
- UI1-codex.jsonl and codex-sessions/2026/12/15/rollout-...-01a27db3-...: codex exec
  --json job and its session rollout, with one compaction.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import log_job, usage_log
from ._behavior import classify
from ._transcript import tools
from .usage import caller
from .test_publish import git, init
from .test_usage import FIXTURES

CLAUDE = FIXTURES / "claude-projects"
AGY = FIXTURES / "agy-brain"
CODEX = FIXTURES / "codex-sessions"
AGENT_ENV = ("BS_JOB_ID", "BS_JOB_AGENT", "BS_JOB_MODEL", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID",
             "CODEX_SESSION_ID", "ANTIGRAVITY_SOURCE_METADATA")


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "usage-log.jsonl"

    def log(self, name, **options):
        params = dict(job_id=name, agent="Opus", model="model", chore_type="writer-claude",
                      files=[FIXTURES / name], target=self.target, log_dir=self.root,
                      claude_dir=CLAUDE, agy_dir=AGY, codex_dir=CODEX)
        params.update(options)
        result = log_job(**params)
        self.assertTrue(result["ok"], result)
        return json.loads(self.target.read_text().splitlines()[-1])

    def test_claude_resumed_session_tokens_and_scripts(self):
        row = self.log("GAP-11.json")
        self.assertEqual(row["agent"], "opus")
        # usage covers only the last result (6 + 1,860 + 512,192 in, 471 out). modelUsage
        # covers the session and matches total_cost_usd.
        self.assertEqual(row["tokens"], dict(input=322 + 505545 + 21081722, cached=21081722,
                                             output=223215, reasoning=84608))
        self.assertEqual(row["tok_cache_write"], 505545)
        self.assertEqual(row["cost_usd"], 11.945566399999997)
        self.assertEqual(row["turns"], 2)  # the CLI's own count for the last result
        self.assertEqual(row["scripts_called"], ["ls", "awk", "head", "grep", "git", "wc", "cat"])
        self.assertEqual(row["model_calls"], 4 + 2)  # main session plus one subagent
        self.assertEqual(row["tool_calls"], 6)  # 3 Bash in the main session, 3 in the subagent
        counts = usage_log(FIXTURES / "GAP-11.json", log_dir=self.root)["counts"]
        self.assertEqual(counts["total_tokens"], 322 + 505545 + 21081722 + 223215)

    def test_first_result_keeps_usage_and_no_shell_is_empty(self):
        row = self.log("OP-G10.json", chore_type="review")
        # The same split the live ledger recorded for backlog-OP-G10.
        self.assertEqual(row["tokens"], dict(input=768069, cached=699008, output=6882, reasoning=2410))
        self.assertEqual(row["tok_cache_write"], 69031)
        self.assertEqual(row["turns"], 20)
        self.assertEqual(row["scripts_called"], [])
        self.assertEqual(row["model_calls"], 3)
        self.assertEqual(row["tool_calls"], 4)  # Read, Grep and Glob only

    def test_missing_transcript_is_unknown(self):
        row = self.log("GAP-11.json", claude_dir=self.root / "none")
        self.assertIsNone(row["scripts_called"])
        self.assertIsNone(row["model_calls"])
        for key in ("tool_calls", "behavior", "cache_miss_full", "gap_before_s", "compaction_calls",
                    "compaction_tokens"):
            self.assertIsNone(row[key], key)
        self.assertEqual(row["tokens"]["output"], 223215)

    def test_agy_swarm_member_commands_and_tokens(self):
        row = self.log("GAP-10.json", agent="Neon", chore_type="implementation")
        self.assertEqual(row["agent"], "neon")
        self.assertEqual(row["tokens"], dict(input=887582, cached=752978, output=19831, reasoning=7738))
        self.assertIsNone(row["tok_cache_write"])  # agy reports no cache writes
        self.assertEqual(row["turns"], 1)
        self.assertEqual(row["scripts_called"], ["git", "head", "ls", "df", "rg"])  # rg ran in the member
        self.assertEqual(row["model_calls"], 17 + 2)
        # The member's two steps: 42,640 + 34,609 input, 13,428 + 56,066 cache reads, 404 + 399 output.
        self.assertEqual(row["transcript_tokens"], dict(input=887582 + 42640 + 13428 + 34609 + 56066,
                                                        cached=752978 + 13428 + 56066, output=19831 + 404 + 399))
        lead = self.root / "brain"
        name = "569c0052-f3cd-419d-824c-1d49bc33b1b7"
        shutil.copytree(AGY / name, lead / name)
        alone = self.log("GAP-10.json", agy_dir=lead)
        self.assertEqual((alone["scripts_called"], alone["model_calls"]), (["git", "head", "ls", "df"], 17))
        # All 17 lead steps sum to the usage agy reported: its JSON covers the lead only.
        self.assertEqual(alone["transcript_tokens"], dict(input=887582, cached=752978, output=19831))

    def test_codex_json_and_plain_text(self):
        row = self.log("OCIO2-codex.jsonl", agent="Astra", chore_type="implementation")
        self.assertEqual(row["agent"], "astra")
        self.assertEqual(row["tokens"], dict(input=4561056, cached=4475065, output=14358, reasoning=1477))
        self.assertEqual(row["tok_cache_write"], 0)
        self.assertEqual(row["turns"], 1)
        self.assertEqual(row["scripts_called"], ["cat", "git", "grep", "df", "head", "tail", "ls", "rg",
                                                 "mcp__codex_apps__github.get_pr_info"])
        self.assertEqual(row["tool_calls"], 4 + 1)  # four commands and one MCP call
        # Codex --json has no per-request record; the fixtures hold no rollout for this thread.
        self.assertIsNone(row["model_calls"])
        self.assertIsNone(row["cache_miss_full"])
        self.assertIsNone(row["compaction_calls"])
        self.assertNotIn("transcript_tokens", row)
        plain = self.root / "plain.log"
        plain.write_bytes(b"tokens used\n1\n" + (FIXTURES / "AS-01.txt").read_bytes())
        row = self.log("plain.log", files=[plain])
        self.assertIsNone(row["scripts_called"])
        self.assertIsNone(row["tool_calls"])
        self.assertIsNone(row["turns"])

    def test_real_shell_commands(self):
        commands = json.loads((FIXTURES / "shell-commands.json").read_text(encoding="utf-8"))
        expected = dict(
            heredoc=["cat", "tail", "ls", "head", "rg", "sed", "python"],
            redirect=["mkdir", "scripts/test_check_native_suites.py", "bs-cargo", "python"],
            case=["mkdir", "awk", "sleep", "grep", "bs-cargo", "tee"],
            substitution=["git", "ls", "findmnt", "tail", "grep"])
        for name, tools_used in expected.items():
            with self.subTest(name):
                self.assertEqual(tools([commands[name]["command"]]), tools_used)

    def test_wrapped_command_with_a_chained_command(self):
        self.assertEqual(tools(["/bin/bash -lc 'rg x | head'"]), ["rg", "head"])
        # Not a single wrapped string: the chained command must not be dropped.
        self.assertIn("bs-cargo", tools(["bash -lc 'rg x' && scripts/chores/bin/bs-cargo test"]))


class BehaviorTests(unittest.TestCase):
    """tool_calls, Codex model_calls and the per-job behaviour counts (MS0c)."""

    setUp = MeasurementTests.setUp
    log = MeasurementTests.log

    def test_agy_empty_wait_yields_and_full_cache_misses(self):
        row = self.log("W5O.json", agent="Neon", chore_type="implementation")
        self.assertEqual(row["model_calls"], 54)
        self.assertEqual(row["tool_calls"], 97)
        # review/stage-specs.md: W5O had 7 zero-tool wait yields, and full misses at
        # requests 22 (after a wait yield and about half an hour idle) and 43.
        self.assertEqual(row["behavior"], dict(wait_calls=1, empty_wait_yields=7, reads_whole=22,
                                               reads_targeted=26, build_test_calls=1, orientation_calls=9))
        self.assertEqual(row["cache_miss_full"], 2)
        # Request 21 at 06:59:07Z; the bg_task_done wake-up before request 22 at 07:26:14Z.
        self.assertEqual(row["gap_before_s"], [1627.0, 901.0])
        self.assertIsNone(row["compaction_calls"])  # agy logs no compaction marker
        self.assertIsNone(row["compaction_tokens"])

    def test_claude_wake_ups_and_ranged_reads(self):
        row = self.log("W5N.json", chore_type="writer-claude")
        self.assertEqual(row["model_calls"], 62)
        self.assertEqual(row["tool_calls"], 57)  # 48 Bash, 4 ScheduleWakeup, 3 Write, 2 Edit
        # Four task-notifications and two scheduled wake-ups each follow a message with
        # no tool call. The four ScheduleWakeup calls and one `sleep 20; gh run list` are waits.
        self.assertEqual(row["behavior"], dict(wait_calls=5, empty_wait_yields=6, reads_whole=7,
                                               reads_targeted=20, build_test_calls=6, orientation_calls=7))
        self.assertEqual((row["cache_miss_full"], row["gap_before_s"]), (0, []))
        self.assertEqual(row["compaction_calls"], 0)
        self.assertIsNone(row["compaction_tokens"])

    def test_codex_rollout_requests_and_compaction(self):
        row = self.log("UI1-codex.jsonl", agent="Astra", chore_type="implementation")
        self.assertEqual(row["tool_calls"], 196 + 7)  # command_execution and file_change items
        self.assertEqual(row["model_calls"], 203)  # distinct response ids in the rollout
        self.assertEqual(row["behavior"]["empty_wait_yields"], 0)  # codex exec does not yield
        self.assertEqual(row["compaction_calls"], 1)
        # The request just before the compacted event: 245,203 in, 5,110 out.
        self.assertEqual(row["compaction_tokens"], 245203 + 5110)
        self.assertEqual((row["cache_miss_full"], row["gap_before_s"]), (0, []))
        without = self.log("UI1-codex.jsonl", codex_dir=self.root / "none")
        self.assertEqual(without["tool_calls"], 203)
        self.assertEqual(without["behavior"], row["behavior"] | dict(wait_calls=without["behavior"]["wait_calls"]))
        self.assertLess(without["behavior"]["wait_calls"], row["behavior"]["wait_calls"])  # write_stdin polls
        for key in ("model_calls", "cache_miss_full", "gap_before_s", "compaction_calls", "compaction_tokens"):
            self.assertIsNone(without[key], key)

    def test_session_ids(self):
        # bs-cargo rows without BS_JOB_ID use these ids as job_id; the scoreboard joins on them.
        self.assertEqual(self.log("GAP-11.json")["session_id"], "70087fcb-5f18-4d93-aa67-cfe4c983d8f9")
        self.assertEqual(self.log("GAP-10.json")["session_id"], "569c0052-f3cd-419d-824c-1d49bc33b1b7")
        self.assertEqual(self.log("OCIO2-codex.jsonl")["session_id"], "01a2823f-d65a-7152-a35e-b07f1eb213ac")
        # Still known when the transcript is not.
        self.assertEqual(self.log("GAP-11.json", claude_dir=self.root / "none")["session_id"],
                         "70087fcb-5f18-4d93-aa67-cfe4c983d8f9")

    def test_real_shell_command_kinds(self):
        commands = json.loads((FIXTURES / "shell-commands.json").read_text(encoding="utf-8"))
        flags = {name: classify(entry["command"]) for name, entry in commands.items()}
        # cat ... | tail -20, three sed -n ranges; ls -lt | head; rg is a search, not a read.
        self.assertEqual(flags["heredoc"], dict(wait=0, build=0, orient=1, edit=0, whole=0, targeted=4))
        self.assertEqual(flags["redirect"], dict(wait=0, build=1, orient=0, edit=0, whole=0, targeted=0))
        # A MemAvailable sleep loop around bs-cargo.
        self.assertEqual(flags["case"], dict(wait=1, build=1, orient=0, edit=0, whole=0, targeted=0))
        # git status in a subshell; tail -c 600 of a log.
        self.assertEqual(flags["substitution"], dict(wait=0, build=0, orient=1, edit=0, whole=0, targeted=1))

    def test_shell_reads(self):
        self.assertEqual(classify("cat a.md b.md")["whole"], 1)
        self.assertEqual(classify("nl -ba src/lib.rs | sed -n '10,40p'")["targeted"], 1)
        self.assertEqual(classify("cat Cargo.toml | grep version"), classify("true"))  # a search
        self.assertEqual(classify('v="$(cat VERSION)"; echo "$v"')["whole"], 0)  # feeds the shell
        self.assertEqual(classify("tail -f build.log")["wait"], 1)
        self.assertEqual(classify("tail -f build.log")["targeted"], 0)
        self.assertEqual(classify("head -n 50")["targeted"], 0)  # stdin, not a file
        self.assertEqual(classify("python -m unittest discover -s scripts/chores")["build"], 1)
        self.assertEqual(classify("git -C repo log --oneline -3")["orient"], 1)
        # Wrapped wait builtins and PowerShell's case-insensitive cmdlet names.
        self.assertEqual(classify("time wait $pid")["wait"], 1)
        self.assertEqual(classify("wait")["wait"], 1)
        self.assertEqual(classify("get-content src/lib.rs")["whole"], 1)
        self.assertEqual(classify("GET-CONTENT src/lib.rs -TotalCount 40")["targeted"], 1)
        self.assertEqual(classify("get-childitem src")["orient"], 1)

    def _write(self, path: Path, events: list) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        return path

    def test_claude_full_miss_without_cache_read_field(self):
        # The API may omit cache_read_input_tokens, or send null, on a request with no cache hit.
        def assistant(n, usage):
            return dict(type="assistant", timestamp=f"2026-12-17T06:0{n}:00Z",
                        message=dict(id=f"msg_{n}", role="assistant", content=[], usage=usage))
        events = [assistant(0, dict(input_tokens=10, cache_creation_input_tokens=20000, cache_read_input_tokens=0)),
                  assistant(1, dict(input_tokens=10, cache_creation_input_tokens=20000)),
                  assistant(2, dict(input_tokens=10, cache_creation_input_tokens=20000, cache_read_input_tokens=None)),
                  assistant(3, dict(input_tokens=10, cache_creation_input_tokens=100, cache_read_input_tokens=20000)),
                  assistant(4, {})]  # no usage: not counted as a miss
        session = "0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b"
        self._write(self.root / "claude" / "proj" / f"{session}.jsonl", events)
        from ._transcript import claude_trace
        trace = claude_trace(session, self.root / "claude")
        self.assertEqual(trace["model_calls"], 5)
        self.assertEqual(trace["cache_miss_full"], 2)  # requests 2 and 3; the first request never counts
        self.assertEqual(trace["gap_before_s"], [60.0, 60.0])

    def test_agy_zero_argument_tool_calls(self):
        cid = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
        steps = [dict(type="PLANNER_RESPONSE", created_at="2026-12-17T06:00:00Z", input_tokens=5, cache_read_tokens=0,
                      tool_calls=[dict(name="list_tasks", args=None), dict(name="swarm_status"),
                                  dict(name="view_file", args=dict(AbsolutePath="/a", StartLine=1)),
                                  dict(name="bad", args="text")])]
        self._write(self.root / "agy" / cid / ".system_generated" / "logs" / "transcript_full.jsonl", steps)
        from ._transcript import agy_trace
        self.assertEqual(agy_trace(cid, self.root / "agy")["tool_calls"], 3)

    def test_codex_patch_quoting_write_stdin_is_not_a_poll(self):
        from ._behavior import Conversation
        from ._transcript import _codex_rollout
        def item(name, text):
            return dict(type="response_item", payload=dict(type="custom_tool_call", name=name, input=text))
        path = self._write(self.root / "rollout.jsonl", [
            item("apply_patch", '*** Begin Patch\n+    elif name == "write_stdin(":\n*** End Patch'),
            item("exec", 'write_stdin(session_id=3, chars="")\nwrite_stdin(session_id=3, chars="")')])
        conv = Conversation()
        _codex_rollout(path, conv, set())
        self.assertEqual(conv.counts["wait_calls"], 2)


class CallerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def repo(self, branch):
        path = self.root / branch.replace("/", "_")
        init(path)
        git(path, "checkout", "-qb", branch)
        return str(path)

    def test_precedence(self):
        astra = self.repo("linux/astra/AS-99-f")
        thread = "01a2823f-d65a-7152-a35e-b07f1eb213ac"  # OCIO2's codex thread
        self.assertEqual(caller({}, astra), dict(job_id="linux/astra/AS-99-f", job_source="branch",
                                                 agent="astra", branch="linux/astra/AS-99-f"))
        self.assertEqual(caller({"CODEX_THREAD_ID": thread}, astra),
                         dict(job_id=thread, job_source="CODEX_THREAD_ID", agent="astra",
                              branch="linux/astra/AS-99-f"))
        # An orchestrating Claude session leaks into a Codex job's environment.
        leaked = caller({"CLAUDE_CODE_SESSION_ID": "70087fcb-5f18-4d93-aa67-cfe4c983d8f9"}, astra)
        self.assertEqual((leaked["job_id"], leaked["agent"]), ("linux/astra/AS-99-f", "astra"))
        self.assertEqual(caller({"BS_JOB_ID": "OCIO", "BS_JOB_AGENT": "Astra"}, astra),
                         dict(job_id="OCIO", job_source="BS_JOB_ID", agent="astra"))

    def test_agy_root_conversation_and_claude_branch(self):
        neon = self.repo("linux/neon/NX-1-f")
        name, _, value = (FIXTURES / "agy-env.txt").read_text(encoding="utf-8").strip().partition("=")
        found = caller({name: value}, neon)
        self.assertEqual((found["job_id"], found["job_source"], found["agent"]),
                         ("6799fc9e-2c19-472b-a382-6fb1e4f72ce6", "ANTIGRAVITY_SOURCE_METADATA", "neon"))
        claude = self.repo("linux/claude/MS0-r")
        found = caller({"CLAUDE_CODE_SESSION_ID": "70087fcb-5f18-4d93-aa67-cfe4c983d8f9"}, claude)
        self.assertEqual((found["job_id"], found["agent"]), ("70087fcb-5f18-4d93-aa67-cfe4c983d8f9", "opus"))

    def test_inner_session_under_an_outer_orchestrator(self):
        name, _, meta = (FIXTURES / "agy-env.txt").read_text(encoding="utf-8").strip().partition("=")
        session = "70087fcb-5f18-4d93-aa67-cfe4c983d8f9"
        thread = "01a2823f-d65a-7152-a35e-b07f1eb213ac"
        # An agy lead launched a Claude job: both sessions are in the environment.
        claude = self.repo("linux/claude/MS0-r")
        found = caller({name: meta, "CLAUDE_CODE_SESSION_ID": session}, claude)
        self.assertEqual((found["job_id"], found["job_source"], found["agent"]),
                         (session, "CLAUDE_CODE_SESSION_ID", "opus"))
        # A Codex session launched a Claude job.
        found = caller({"CODEX_THREAD_ID": thread, "CLAUDE_CODE_SESSION_ID": session}, claude)
        self.assertEqual((found["job_id"], found["agent"]), (session, "opus"))
        # agy launched a Codex job on an astra branch.
        astra = self.repo("linux/astra/AS-99-f")
        found = caller({name: meta, "CODEX_THREAD_ID": thread}, astra)
        self.assertEqual((found["job_id"], found["job_source"], found["agent"]), (thread, "CODEX_THREAD_ID", "astra"))

    def test_branch_middle_segment_must_name_an_agent(self):
        other = self.repo("fix/render/clippy")
        session = "70087fcb-5f18-4d93-aa67-cfe4c983d8f9"
        self.assertEqual(caller({"CLAUDE_CODE_SESSION_ID": session}, other),
                         dict(job_id=session, job_source="CLAUDE_CODE_SESSION_ID", agent="opus",
                              branch="fix/render/clippy"))
        self.assertEqual(caller({}, other), dict(job_id="fix/render/clippy", job_source="branch",
                                                 branch="fix/render/clippy"))
        # CLI names map to ledger names.
        found = caller({}, self.repo("linux/codex/CX-1-f"))
        self.assertEqual(found["agent"], "astra")

    def test_job_agent_picks_the_session_without_an_agent_branch(self):
        other = self.repo("fix/render/clippy")
        session = "70087fcb-5f18-4d93-aa67-cfe4c983d8f9"  # GAP-11's Claude session
        # A Codex orchestrator's thread leaks into a Claude job; Codex comes first otherwise.
        env = {"BS_JOB_AGENT": "Opus", "CODEX_THREAD_ID": "01a2823f-d65a-7152-a35e-b07f1eb213ac",
               "CLAUDE_CODE_SESSION_ID": session}
        self.assertEqual(caller(env, other), dict(job_id=session, job_source="CLAUDE_CODE_SESSION_ID",
                                                  agent="opus", branch="fix/render/clippy"))

    def test_branch_is_read_each_call(self):
        work = self.repo("linux/astra/AS-99-f")
        self.assertEqual(caller({}, work)["agent"], "astra")
        git(Path(work), "checkout", "-qb", "linux/neon/NX-1-f")
        self.assertEqual(caller({}, work)["agent"], "neon")

    def test_nothing_known(self):
        plain = self.root / "plain"
        plain.mkdir()
        self.assertEqual(caller({}, str(plain)), {})

    @unittest.skipUnless(os.name == "posix", "bs-cargo needs POSIX flock")
    def test_bs_cargo_rows(self):
        work = self.repo("linux/astra/AS-99-f")
        cargo = self.root / "bin" / "cargo"
        cargo.parent.mkdir()
        cargo.write_text(f"#!{sys.executable}\nimport sys\nprint(sys.argv)\n")
        cargo.chmod(0o755)
        target = self.root / "usage.jsonl"
        env = {k: v for k, v in os.environ.items() if k not in AGENT_ENV}
        env.update(PATH=str(cargo.parent) + os.pathsep + env["PATH"], BS_USAGE_LOG=str(target),
                   BS_CHORES_LOG_DIR=str(self.root / "logs"))
        wrapper = [sys.executable, "-B", str(Path(__file__).parent / "bin" / "bs-cargo"),
                   "--lock-path", str(self.root / "lock")]
        runs = [(work, {}), (work, {"CODEX_THREAD_ID": "01a2823f-d65a-7152-a35e-b07f1eb213ac"}),
                (str(self.root), {})]
        for cwd, extra in runs:
            p = subprocess.run([*wrapper, "check", "--offline"], cwd=cwd, env=dict(env, **extra),
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertEqual(json.loads(p.stdout)["counts"], dict(phases=1, exit_code=0))
        branch, thread, unknown = [json.loads(line) for line in target.read_text().splitlines()]
        self.assertEqual((branch["job_id"], branch["agent"], branch["job_source"], branch["branch"]),
                         ("linux/astra/AS-99-f", "astra", "branch", "linux/astra/AS-99-f"))
        self.assertEqual((thread["job_id"], thread["agent"], thread["job_source"]),
                         ("01a2823f-d65a-7152-a35e-b07f1eb213ac", "astra", "CODEX_THREAD_ID"))
        # Outside a repository with no agent environment the row is unchanged.
        self.assertTrue(unknown["job_id"].startswith("bs-cargo-"), unknown)
        self.assertEqual(unknown["agent"], "")
        self.assertNotIn("job_source", unknown)
        self.assertEqual(unknown["chore_type"], "cargo-check")


if __name__ == "__main__":
    unittest.main()
