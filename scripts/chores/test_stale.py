"""Tests for the Stage 7 read-only stale-observation report (scripts/chores/stale.py)."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

if not __package__:
    __import__("_discover").adopt(globals())

from . import stale


def claude_assistant(mid, blocks, inp=2, cw=10, cr=100, model="claude-opus-5-6"):
    return {"type": "assistant", "message": {"id": mid, "model": model, "role": "assistant", "content": blocks,
            "usage": {"input_tokens": inp, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr}}}


def claude_use(tid, name, inp):
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


def claude_result(tid, text):
    return {"type": "user", "cwd": "/w", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tid, "content": text}]}}


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def agy_planner(calls, inp=100, cr=50, model="gemini-helium-high"):
    return {"step_index": 0, "source": "MODEL", "type": "PLANNER_RESPONSE", "model": model,
            "input_tokens": inp, "cache_read_tokens": cr,
            "tool_calls": [{"name": n, "args": a} for n, a in calls]}


def agy_generic(text):
    return {"step_index": 1, "source": "MODEL", "type": "GENERIC", "content": text}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.wave = self.root / "wave"
        self.wave.mkdir()
        self.claude = self.root / "claude"
        self.agy = self.root / "agy"
        self.codex = self.root / "codex"
        self.ledger = self.root / "usage-log.jsonl"
        self.ledger.write_text("")

    def tearDown(self):
        self.tmp.cleanup()

    def resolver(self):
        return stale.Resolver(self.wave, self.claude, self.agy, self.codex, self.ledger)

    def claude_job(self, job, steps, sid=None):
        """steps: list of (assistant_id, tool_id, tool_name, input, result_text). One request per step,
        plus a final request after the last result."""
        sid = sid or f"{sum(map(ord, job)):08x}-0000-0000-0000-000000000000"
        rows = []
        for mid, tid, name, inp, text in steps:
            rows.append(claude_assistant(mid, [claude_use(tid, name, inp)]))
            rows.append(claude_assistant(mid, [{"type": "text", "text": "same message id"}]))  # duplicate id
            rows.append(claude_result(tid, text))
        rows.append(claude_assistant("final", [{"type": "text", "text": "done"}]))
        write_jsonl(self.claude / "-w" / f"{sid}.jsonl", rows)
        (self.wave / f"{job}.json").write_text(json.dumps({"session_id": sid, "usage": {}}))
        return sid

    def agy_job(self, job, rows, cid=None):
        cid = cid or "aaaa1111-0000-0000-0000-000000000000"
        write_jsonl(self.agy / cid / ".system_generated" / "logs" / "transcript_full.jsonl", rows)
        (self.wave / f"{job}.json").write_text(json.dumps({"conversation_id": cid, "status": "SUCCESS"}))
        return cid

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        argv = ["--wave-dir", str(self.wave), "--claude-dir", str(self.claude), "--agy-dir", str(self.agy),
                "--codex-dir", str(self.codex), "--ledger", str(self.ledger), *args]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = stale.main(argv)
        return code, out.getvalue(), err.getvalue()


class ShellParsingTests(unittest.TestCase):
    def test_reads_and_ranges(self):
        i = stale.analyze_shell("cd /w && sed -n 10,40p src/a.rs; cat src/b.rs | head -5")
        self.assertIn(("/w/src/a.rs", (10, 40)), i.reads)
        self.assertIn(("/w/src/b.rs", stale.WHOLE), i.reads)
        self.assertTrue(i.only_reads)

    def test_build_keys_ignore_wrappers_env_and_redirects(self):
        keys = [stale.analyze_shell(c).build_key for c in (
            "CARGO_TARGET_DIR=/t /r/cargo-slot.sh cargo test -p a --test x 2>&1 | grep -E y | head -60",
            "S=/r/cargo-slot.sh; $S cargo test -p a --test x -- --nocapture",
            "/b/bs-cargo --detach-after 8s -C /w test -p a --test x",
            "timeout 600 cargo test -p a --test x",
        )]
        self.assertEqual(len(set(keys)), 1, keys)
        self.assertEqual(keys[0], "cargo test p=a test=x")
        self.assertNotEqual(stale.analyze_shell("cargo test -p a --test y").build_key, keys[0])
        self.assertEqual(stale.analyze_shell("bs-verify /w").build_key, "verify")
        self.assertIsNone(stale.analyze_shell("bs-verify --help").build_key)

    def test_writes(self):
        i = stale.analyze_shell("sed -i 's/a/b/' src/a.rs")
        self.assertEqual(i.writes, ["src/a.rs"])
        i = stale.analyze_shell("python3 - <<'EOF'\np='src/c.rs'\ns=open(p).read()\nopen(p,'w').write(s)\nEOF")
        self.assertIn("src/c.rs", i.writes)

    def test_norm_path_is_posix_under_windows_path_semantics(self):
        import ntpath
        from unittest.mock import patch

        with patch.object(stale.os, "path", ntpath):
            i = stale.analyze_shell("cd /w && sed -n 10,40p src/a.rs; cat src/b.rs | head -5")
            self.assertIn(("/w/src/a.rs", (10, 40)), i.reads)
            self.assertIn(("/w/src/b.rs", stale.WHOLE), i.reads)
            w = stale.analyze_shell("sed -i 's/a/b/' src/a.rs")
            self.assertEqual(w.writes, ["src/a.rs"])
            self.assertEqual(stale._norm_path(r"src\a.rs", r"C:\repo"), "C:/repo/src/a.rs")
            self.assertEqual(stale._norm_path(r"C:\repo\src\a.rs", "/w"), "C:/repo/src/a.rs")
            # Background task/tool-result detection keeps matching with forward slashes.
            bg = stale.analyze_shell("cat /tmp/tasks/abc.output")
            self.assertEqual(bg.log_reads, ["/tmp/tasks/abc.output"])


class ClaudeTests(Fixture):
    def test_reread_overlapping_and_disjoint(self):
        self.claude_job("J1", [
            ("m1", "t1", "Read", {"file_path": "/w/a.rs", "offset": 1, "limit": 100}, "x" * 400),
            ("m2", "t2", "Read", {"file_path": "/w/a.rs", "offset": 300, "limit": 50}, "y" * 200),
            ("m3", "t3", "Read", {"file_path": "/w/a.rs", "offset": 50, "limit": 100}, "z" * 100),
            ("m4", "t4", "Bash", {"command": "sed -n 320,330p /w/a.rs"}, "w" * 40),
        ])
        r = stale.stale_report("J1", resolver=self.resolver())
        self.assertTrue(r["ok"])
        self.assertEqual(r["requests"], 5)  # duplicate assistant ids counted once
        items = r["items"]
        # t1 (1-100) overlaps t3 (50-149); t2 (300-349) overlaps the sed read (320-330); t3 and sed are latest
        self.assertEqual(sorted(i["tokens"] for i in items), [50, 100])
        first = next(i for i in items if i["tokens"] == 100)
        self.assertEqual(first["carried_requests"], 4)      # requests m2, m3, m4, final
        self.assertEqual(first["lifetime_tokens"], 400)
        self.assertEqual(first["stale_requests"], 2)        # superseded by t3 (after m3): m4, final
        self.assertEqual(first["stale_lifetime_tokens"], 200)
        self.assertEqual(r["input_tokens"], 5 * 112)
        self.assertEqual(r["cached_tokens"], 500)

    def test_build_outputs_superseded_by_same_kind_only(self):
        self.claude_job("J2", [
            ("m1", "t1", "Bash", {"command": "cargo test -p a --test x"}, "a" * 80),
            ("m2", "t2", "Bash", {"command": "cargo clippy -p a"}, "b" * 40),
            ("m3", "t3", "Bash", {"command": "cargo test -p a --test y"}, "c" * 40),
            ("m4", "t4", "Bash", {"command": "S=/s/cargo-slot.sh; $S cargo test -p a --test x 2>&1 | tail -5"}, "d" * 20),
        ])
        r = stale.stale_report("J2", resolver=self.resolver())
        self.assertEqual(r["by_category"]["build"]["count"], 1)
        self.assertEqual(r["items"][0]["build_key"], "cargo test p=a test=x")
        self.assertEqual(r["items"][0]["tokens"], 20)

    def test_edit_confirmations(self):
        self.claude_job("J3", [
            ("m1", "t1", "Edit", {"file_path": "/w/a.rs"}, "updated a"),
            ("m2", "t2", "Write", {"file_path": "/w/b.rs"}, "created b"),
            ("m3", "t3", "Edit", {"file_path": "/w/a.rs"}, "updated a again"),
            ("m4", "t4", "Write", {"file_path": "/w/c.rs"}, "created c"),
        ])
        r = stale.stale_report("J3", resolver=self.resolver())
        self.assertEqual(r["by_category"]["edit"]["count"], 1)
        self.assertEqual(r["items"][0]["reason"], "later edit of the same file")
        self.assertEqual(r["edit_carried_forward"]["count"], 3)  # b, second a, c

    def test_no_superseded_results(self):
        self.claude_job("J4", [
            ("m1", "t1", "Read", {"file_path": "/w/a.rs"}, "a" * 40),
            ("m2", "t2", "Read", {"file_path": "/w/b.rs"}, "b" * 40),
        ])
        r = stale.stale_report("J4", resolver=self.resolver())
        self.assertTrue(r["ok"])
        self.assertEqual(r["totals"], {"count": 0, "tokens": 0, "lifetime_tokens": 0, "stale_lifetime_tokens": 0})


class AgyTests(Fixture):
    def test_agy_reads_edits_and_background_builds(self):
        rows = [
            agy_planner([("read_file", {"Path": "/w/g.rs"})]),
            agy_generic("Showing lines 1-800 of 1116\n" + "a" * 800),
            agy_planner([("edit_file", {"Path": "/w/g.rs"})]),
            agy_generic("Applied 1 edit in /w/g.rs"),
            agy_planner([("run_command", {"CommandLine": "bs-cargo --detach test -p c"})]),
            agy_generic("Tool is running as a background task with task id: aaaa/task-7"),
            {"step_index": 6, "source": "SYSTEM", "type": "SYSTEM_MESSAGE",
             "content": 'Task id "aaaa/task-7" finished with result:\nDONE fail | ' + "e" * 100},
            agy_planner([("read_file", {"Path": "/w/g.rs", "StartLine": 700})]),
            agy_generic("Showing lines 700-1116 of 1116\n" + "b" * 400),
            agy_planner([("run_command", {"CommandLine": "bs-cargo test -p c"})]),
            agy_generic("Command exited with code 0.\nDONE pass"),
            agy_planner([]),
        ]
        self.agy_job("A1", rows)
        self.ledger.write_text(json.dumps({"job_id": "backlog-A1", "agent": "neon"}) + "\n")
        r = stale.stale_report("A1", resolver=self.resolver())
        self.assertTrue(r["ok"])
        self.assertEqual(r["provider"], "agy")
        self.assertEqual(r["family"], "neon")
        self.assertEqual(r["requests"], 6)
        cats = {c: r["by_category"][c]["count"] for c in stale.CATEGORIES}
        self.assertEqual(cats, {"reread": 1, "build": 1, "edit": 1})
        build = next(i for i in r["items"] if i["category"] == "build")
        self.assertEqual(build["tool"], "background_result")
        self.assertEqual(r["input_tokens"], 6 * 150)

    def test_family_from_model_when_ledger_missing(self):
        self.agy_job("A2", [agy_planner([], model="gemini-4-neon-high")])
        r = stale.stale_report("A2", resolver=self.resolver())
        self.assertEqual(r["family"], "neon")


class CodexTests(Fixture):
    def test_codex_rollout(self):
        bt = chr(96)
        rows = [
            {"type": "session_meta", "payload": {"cwd": "/w"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "c1", "name": "exec",
                                                "input": "await tools.exec_command({cmd:" + bt + "sed -n 1,50p src/a.rs" + bt + "})"}},
            {"type": "token_usage_record", "payload": {"model": "gpt-6.3-astra", "usage": {"input_tokens": 1000, "cached_input_tokens": 500}}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "c1",
                                                 "output": [{"type": "input_text", "text": "x" * 400}]}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "c2", "name": "exec",
                                                "input": 'await tools.exec_command({cmd:"cat src/a.rs"})'}},
            {"type": "token_usage_record", "payload": {"model": "gpt-6.3-astra", "usage": {"input_tokens": 2000, "cached_input_tokens": 900}}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "c2", "output": "y" * 800}},
            {"type": "token_usage_record", "payload": {"model": "gpt-6.3-astra", "usage": {"input_tokens": 3000, "cached_input_tokens": 1900}}},
        ]
        p = self.codex / "2026" / "12" / "17" / "rollout-2026-12-17T18-00-00-01a286ee-0b4d-7f00-bc14-179d85f09a5b.jsonl"
        write_jsonl(p, rows)
        r = stale.stale_report(str(p), resolver=self.resolver())
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["provider"], "codex")
        self.assertEqual(r["family"], "astra")
        self.assertEqual(r["requests"], 3)
        self.assertEqual(r["by_category"]["reread"]["count"], 1)
        it = r["items"][0]
        self.assertEqual((it["tokens"], it["carried_requests"], it["lifetime_tokens"]), (100, 2, 200))
        self.assertEqual(r["input_tokens"], 6000)


class MissingAndCliTests(Fixture):
    def test_missing_logs(self):
        r = stale.stale_report("NOPE", resolver=self.resolver())
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "job not found")
        (self.wave / "GONE.json").write_text(json.dumps({"session_id": "12345678-0000-0000-0000-000000000000"}))
        r = stale.stale_report("GONE", resolver=self.resolver())
        self.assertFalse(r["ok"])
        self.assertIn("missing", r["reason"])
        code, out, _ = self.run_cli("NOPE")
        self.assertEqual(code, 1)
        self.assertIn("no report", out)

    def test_cli_exit_codes_and_json(self):
        self.claude_job("IW5-A", [("m1", "t1", "Read", {"file_path": "/w/a.rs"}, "a" * 40),
                                  ("m2", "t2", "Read", {"file_path": "/w/a.rs"}, "a" * 44)])
        self.claude_job("OTHER", [])
        code, out, _ = self.run_cli("IW5-A", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["by_category"]["reread"]["count"], 1)
        code, out, _ = self.run_cli("IW5-A")
        self.assertEqual(code, 0)
        self.assertIn("superseded 1 results", out)
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        code, _, _ = self.run_cli("--bogus")
        self.assertEqual(code, 2)
        code, _, _ = self.run_cli("--recent", "0")
        self.assertEqual(code, 2)
        code, _, _ = self.run_cli("--since", "not-a-date")
        self.assertEqual(code, 2)
        code, out, _ = self.run_cli("--stage5-6", "--json")
        self.assertEqual(code, 0)
        rep = json.loads(out)
        self.assertEqual([j["job"] for j in rep["jobs"]], ["IW5-A"])
        code, out, _ = self.run_cli("--recent", "5", "--markdown")
        self.assertEqual(code, 0)
        self.assertIn("| Job | Family |", out)
        code, _, _ = self.run_cli("NOPE", "GONE")
        self.assertEqual(code, 1)

    def test_batch_summary_math(self):
        self.claude_job("IW6-A", [("m1", "t1", "Read", {"file_path": "/w/a.rs"}, "a" * 40),
                                  ("m2", "t2", "Read", {"file_path": "/w/a.rs"}, "a" * 44)])
        self.claude_job("IW6-B", [("m1", "t1", "Read", {"file_path": "/w/a.rs"}, "a" * 80),
                                  ("m2", "t2", "Read", {"file_path": "/w/a.rs"}, "a" * 44)])
        rep = stale.batch_report(["IW6-A", "IW6-B", "MISSING"], resolver=self.resolver())
        s = rep["summary"]
        self.assertEqual((s["jobs_selected"], s["jobs_parsed"], s["jobs_missing"]), (3, 2, 1))
        self.assertEqual(s["superseded_tokens"], 10 + 20)
        self.assertEqual(s["superseded_tokens_median_per_job"], 15)
        self.assertEqual(s["lifetime_tokens"], 10 * 2 + 20 * 2)


if __name__ == "__main__":
    unittest.main()
