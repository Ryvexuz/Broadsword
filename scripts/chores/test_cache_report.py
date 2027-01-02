"""Tests for the Stage 9 read-only cache-miss diagnosis (scripts/chores/cache_report.py)."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

if not __package__:
    __import__("_discover").adopt(globals())

from . import cache_report as cr


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def at(sec):
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    return f"2026-12-21T{h:02d}:{m:02d}:{s:02d}Z"


def agy_req(sec, inp, cr_, tools=("run_command",), model="gemini-helium-high"):
    e = {"type": "PLANNER_RESPONSE", "created_at": at(sec), "model": model, "input_tokens": inp,
         "cache_read_tokens": cr_}
    if tools:
        e["tool_calls"] = [{"name": t, "args": {}} for t in tools]
    return e


def agy_tool(sec, text="ok"):
    return {"type": "GENERIC", "created_at": at(sec), "content": text}


def agy_sys(sec, text):
    return {"type": "SYSTEM_MESSAGE", "created_at": at(sec), "content": text}


def claude_req(mid, sec, inp, cw, cread, shape="shape-a", tools=True):
    rows = [{"type": "api-request", "shapeHash": shape, "params": {"model": "claude-opus-5-6"}, "timestamp": at(sec)},
            {"type": "assistant", "timestamp": at(sec), "message": {
                "id": mid, "model": "claude-opus-5-6", "role": "assistant",
                "content": [{"type": "tool_use", "id": "t" + mid, "name": "Bash", "input": {}}] if tools else
                           [{"type": "text", "text": "done"}],
                "usage": {"input_tokens": inp, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cread}}}]
    return rows


def claude_result(sec, text="ok"):
    return {"type": "user", "timestamp": at(sec), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "x", "content": text}]}}


def codex_req(rid, sec, inp, cached):
    return {"type": "token_usage_record", "timestamp": at(sec), "payload": {"response_id": rid, "usage": {
        "input_tokens": inp, "cached_input_tokens": cached, "output_tokens": 10}}}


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
        return cr.Resolver(self.wave, self.claude, self.agy, self.codex, self.ledger)

    def agy_job(self, job, rows):
        cid = f"aaaa1111-0000-0000-0000-{sum(map(ord, job)):012x}"
        write_jsonl(self.agy / cid / ".system_generated" / "logs" / "transcript_full.jsonl", rows)
        (self.wave / f"{job}.json").write_text(json.dumps({"conversation_id": cid}))

    def claude_job(self, job, rows):
        sid = f"{sum(map(ord, job)):08x}-0000-0000-0000-000000000000"
        write_jsonl(self.claude / "-w" / f"{sid}.jsonl", rows)
        (self.wave / f"{job}.json").write_text(json.dumps({"session_id": sid}))

    def codex_job(self, job, rows):
        tid = f"01a27db3-0000-0000-0000-{sum(map(ord, job)):012x}"
        write_jsonl(self.codex / "2026" / "12" / "15" / f"rollout-2026-12-15T23-14-19-{tid}.jsonl", rows)
        (self.wave / f"{job}.json").write_text(json.dumps({"thread_id": tid}))

    def report(self, job, **kw):
        return cr.cache_report(job, resolver=self.resolver(), **kw)

    def wreport(self, job, **kw):
        return cr.cache_report(job, resolver=self.resolver(), writes=True, **kw)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        argv = ["--wave-dir", str(self.wave), "--claude-dir", str(self.claude), "--agy-dir", str(self.agy),
                "--codex-dir", str(self.codex), "--ledger", str(self.ledger), *args]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cr.main(argv)
        return code, out.getvalue(), err.getvalue()


def misses(r):
    return [q for q in r["requests_detail"] if q["full_miss"]]


class AgyTests(Fixture):
    def test_idle_gap_after_background_notification(self):
        self.agy_job("IW5-H", [
            agy_req(0, 10000, 0), agy_tool(5),
            agy_req(10, 2000, 10000), agy_tool(12, "Tool is running as a background task with task id: x/task-3"),
            agy_req(20, 3000, 12000, tools=()),
            agy_sys(320, 'Background command is still running after 300s: cargo test'),
            agy_req(320, 81000, 0, tools=("manage_task",)), agy_tool(325),
            agy_req(330, 2000, 80000)])
        r = self.report("IW5-H")
        self.assertTrue(r["ok"])
        self.assertEqual((r["family"], r["requests"], r["full_misses"]), ("helium", 5, 1))
        m = misses(r)[0]
        self.assertEqual((m["index"], m["gap_s"], m["preceding_event"], m["event_detail"]),
                         (4, 300.0, "bg_notification", "still running"))
        self.assertEqual(m["classification"], "idle-gap")
        self.assertEqual(m["uncached_tokens"], 81000)
        self.assertEqual(r["by_class"], {"idle-gap": 1, "prefix-change": 0, "unknown": 0})

    def test_lock_wait_and_zero_lock_wait_is_background(self):
        self.agy_job("NEON-1", [
            agy_req(0, 10000, 0, model="gemini-4-neon-high"), agy_tool(5),
            agy_req(10, 2000, 10000, model="gemini-4-neon-high"), agy_tool(12),
            agy_sys(900, 'Task id "x/task-9" finished: waited 800s | lock wait 790s hold 10s'),
            agy_req(900, 170000, 0, model="gemini-4-neon-high"), agy_tool(905),
            agy_sys(1200, 'Task id "x/task-10" finished: waited 160s | lock wait 0s hold 277s'),
            agy_req(1200, 5000, 170000, model="gemini-4-neon-high")])
        r = self.report("NEON-1")
        self.assertEqual(r["family"], "neon")
        m = misses(r)
        self.assertEqual(len(m), 1)
        self.assertEqual((m[0]["preceding_event"], m[0]["classification"], m[0]["gap_s"]), ("lock_wait", "idle-gap", 890.0))
        last = r["requests_detail"][-1]
        self.assertEqual(last["preceding_event"], "bg_notification")  # "lock wait 0s" is not a lock wait

    def test_unknown_short_gap_normal_call(self):
        self.agy_job("IW6-H", [
            agy_req(0, 10000, 0), agy_tool(5),
            agy_req(10, 2000, 10000), agy_tool(15),
            agy_req(17, 104000, 0), agy_tool(20),
            agy_req(25, 2000, 103000)])
        m = misses(self.report("IW6-H"))
        self.assertEqual(len(m), 1)
        self.assertEqual((m[0]["gap_s"], m[0]["preceding_event"], m[0]["classification"]), (7.0, "normal_call", "unknown"))

    def test_prefix_change_on_model_switch(self):
        self.agy_job("SW1", [
            agy_req(0, 10000, 0), agy_tool(5),
            agy_req(10, 2000, 10000), agy_tool(15),
            agy_req(20, 50000, 0, model="gemini-4-neon-high")])
        m = misses(self.report("SW1"))
        self.assertEqual((m[0]["prefix_changed"], m[0]["classification"]), (True, "prefix-change"))

    def test_wait_yield_and_first_request_not_miss(self):
        self.agy_job("WY1", [
            agy_req(0, 20000, 0),               # cold first request: not a miss
            agy_req(5, 1000, 20000, tools=()),  # ends turn with no tool call
            agy_req(400, 30000, 0)])
        r = self.report("WY1")
        m = misses(r)
        self.assertEqual(len(m), 1)
        self.assertEqual((m[0]["index"], m[0]["preceding_event"], m[0]["classification"]), (3, "wait_yield", "idle-gap"))

    def test_near_miss_reported_separately(self):
        self.agy_job("NM1", [
            agy_req(0, 10000, 0), agy_tool(5),
            agy_req(10, 2000, 10000), agy_tool(15),
            agy_req(20, 48000, 2000)])
        r = self.report("NM1")
        self.assertEqual((r["full_misses"], r["near_misses"]), (0, 1))


class ClaudeTests(Fixture):
    def test_shape_change_is_prefix_change(self):
        rows = claude_req("m1", 0, 2, 10000, 0) + [claude_result(3)]
        rows += claude_req("m2", 5, 2, 500, 10000) + [claude_result(8)]
        rows += claude_req("m2", 6, 2, 500, 10000)  # same message id: one request
        rows += claude_req("m3", 12, 2, 60000, 0, shape="shape-b")
        self.claude_job("CL1", rows)
        r = self.report("CL1")
        self.assertEqual((r["provider"], r["requests"]), ("claude", 3))
        m = misses(r)
        self.assertEqual(len(m), 1)
        self.assertEqual((m[0]["index"], m[0]["prefix_changed"], m[0]["classification"]), (3, True, "prefix-change"))

    def test_idle_gap_same_shape_and_task_notification(self):
        rows = claude_req("m1", 0, 2, 10000, 0) + [claude_result(3)]
        rows += claude_req("m2", 5, 2, 500, 10000)
        rows += [{"type": "user", "timestamp": at(400), "message": {"role": "user", "content":
                  "<task-notification><status>completed</status></task-notification>"}}]
        rows += claude_req("m3", 401, 2, 60000, 0)
        self.claude_job("CL2", rows)
        m = misses(self.report("CL2"))
        self.assertEqual((m[0]["prefix_changed"], m[0]["preceding_event"], m[0]["classification"]),
                         (False, "bg_notification", "idle-gap"))

    def test_compaction_starts_new_epoch(self):
        rows = claude_req("m1", 0, 2, 10000, 0) + [claude_result(3)]
        rows += claude_req("m2", 5, 2, 500, 300000)
        rows += [{"type": "system", "subtype": "compact_boundary", "compactMetadata": {"preTokens": 300000}}]
        rows += claude_req("m3", 70, 2, 17000, 0)  # cold after compaction: not a miss
        rows += [claude_result(75)] + claude_req("m4", 80, 2, 500, 17000)
        self.claude_job("CL3", rows)
        r = self.report("CL3")
        self.assertEqual(r["full_misses"], 0)


class CodexTests(Fixture):
    def test_codex_requests_and_compaction_call_skipped(self):
        rows = [{"type": "session_meta", "payload": {}},
                {"type": "turn_context", "payload": {"model": "gpt-6.3-astra", "comp_hash": 3000}},
                codex_req("r1", 0, 20000, 0),
                {"type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "ok"}},
                codex_req("r2", 10, 22000, 20000),
                codex_req("c1", 20, 245000, 244000),
                {"type": "compacted", "payload": {"compaction_response_id": "c1"}},
                codex_req("r3", 30, 19000, 0),   # cold after compaction: not a miss
                {"type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "ok"}},
                codex_req("r4", 40, 20000, 18000),
                {"type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "ok"}},
                codex_req("r5", 500, 30000, 0)]
        self.codex_job("CX1", rows)
        r = self.report("CX1")
        self.assertEqual((r["provider"], r["requests"]), ("codex", 5))
        m = misses(r)
        self.assertEqual(len(m), 1)
        self.assertEqual((m[0]["index"], m[0]["gap_s"], m[0]["classification"]), (5, 460.0, "idle-gap"))


class BatchTests(Fixture):
    def test_batch_aggregation_cli_and_markdown(self):
        self.agy_job("IW5-A", [agy_req(0, 10000, 0), agy_tool(5), agy_req(10, 2000, 10000, tools=()),
                               agy_sys(200, 'Task id "x/task-1" finished'), agy_req(200, 50000, 0)])
        self.agy_job("IW5-B", [agy_req(0, 10000, 0), agy_tool(5), agy_req(10, 2000, 10000), agy_tool(12),
                               agy_req(15, 40000, 0)])
        self.claude_job("IW5-C", claude_req("m1", 0, 2, 9000, 0) + [claude_result(2)] + claude_req("m2", 4, 2, 100, 9000))
        code, out, _ = self.run_cli("--stage5-6", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["summary"]["parsed"], 3)
        fam = data["summary"]["by_family"]
        self.assertEqual(fam["helium"]["full_misses"], 2)
        self.assertEqual(fam["helium"]["by_class"], {"idle-gap": 1, "prefix-change": 0, "unknown": 1})
        self.assertEqual(fam["helium"]["full_miss_uncached_tokens"], 90000)
        self.assertEqual(fam["claude"]["full_misses"], 0)
        code, out, _ = self.run_cli("--stage5-6", "--markdown")
        self.assertIn("| helium | 2 | 2 |", out)
        self.assertIn("| IW5-A | helium | 3 | 190.0 |", out)
        code, out, _ = self.run_cli("IW5-A", "--requests")
        self.assertIn("#1", out)
        code, _, _ = self.run_cli()
        self.assertEqual(code, 2)
        code, _, _ = self.run_cli("NOPE")
        self.assertEqual(code, 1)

    def test_recent_and_since_selection(self):
        self.agy_job("IW5-A", [agy_req(0, 10000, 0)])
        self.agy_job("IW5-B", [agy_req(0, 10000, 0)])
        code, out, _ = self.run_cli("--recent", "1", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["jobs"]), 1)
        code, out, _ = self.run_cli("--since", "2099-01-01", "--json")
        self.assertEqual(code, 2)  # nothing selected


class WritesTests(Fixture):
    """Opt-in --writes: cache reads vs writes, prefix-change and marker-dropped flags."""

    def helium_miss(self):
        self.agy_job("IW5-H", [
            agy_req(0, 10000, 0), agy_tool(5),
            agy_req(10, 2000, 10000), agy_tool(12),
            agy_req(20, 3000, 12000, tools=()),
            agy_sys(320, 'Background command is still running after 300s: cargo test'),
            agy_req(320, 81000, 0, tools=("manage_task",)), agy_tool(325),
            agy_req(330, 2000, 80000)])

    def test_agy_full_miss_after_idle_is_marker_dropped_and_write_estimated(self):
        self.helium_miss()
        r = self.wreport("IW5-H")
        q = r["requests_detail"]
        self.assertEqual(q[3]["cache_flag"], "marker-dropped")
        self.assertEqual(q[3]["cache_flag_detail"], "after-idle-gap")
        self.assertEqual(q[3]["cache_read_tokens"], 0)
        # next request reads 80,000, this one read 0, uncached 81,000 -> estimated write 80,000
        self.assertEqual(q[3]["cache_write_tokens"], 80000)
        self.assertIn("estimated", q[3]["cache_write_source"])
        self.assertIsNone(q[1]["cache_flag"])
        self.assertEqual(r["writes"]["flags"]["marker-dropped"], 1)
        self.assertFalse(r["writes"]["cache_write_logged"])

    def test_short_gap_miss_is_marker_dropped_short_gap(self):
        self.agy_job("IW6-H", [agy_req(0, 10000, 0), agy_tool(5), agy_req(10, 2000, 100000),
                               agy_tool(12), agy_req(19, 104677, 0), agy_tool(21), agy_req(25, 1000, 104000)])
        q = self.wreport("IW6-H")["requests_detail"]
        self.assertEqual((q[2]["cache_flag"], q[2]["cache_flag_detail"]), ("marker-dropped", "short-gap"))

    def test_model_switch_is_prefix_change_not_marker_dropped(self):
        self.agy_job("IW6-M", [agy_req(0, 10000, 0), agy_tool(5), agy_req(10, 2000, 100000),
                               agy_tool(12), agy_req(19, 104677, 0, model="gemini-helium-low"),
                               agy_tool(21), agy_req(25, 1000, 104000, model="gemini-helium-low")])
        q = self.wreport("IW6-M")["requests_detail"]
        self.assertEqual(q[2]["cache_flag"], "prefix-change")

    def test_claude_writes_logged_and_split_by_ttl(self):
        rows = claude_req("m1", 0, 2, 9000, 0) + [claude_result(2)] + claude_req("m2", 4, 2, 100, 9000)
        for e in rows:
            if e.get("type") == "assistant":
                w = e["message"]["usage"]["cache_creation_input_tokens"]
                e["message"]["usage"]["cache_creation"] = {"ephemeral_5m_input_tokens": 0,
                                                          "ephemeral_1h_input_tokens": w}
        self.claude_job("IW5-C", rows)
        r = self.wreport("IW5-C")
        q = r["requests_detail"]
        self.assertEqual([x["cache_write_tokens"] for x in q], [9000, 100])
        self.assertEqual([x["cache_read_tokens"] for x in q], [0, 9000])
        self.assertTrue(r["writes"]["cache_write_logged"])
        self.assertEqual(r["writes"]["cache_write_1h_tokens"], 9100)
        self.assertEqual(r["writes"]["cache_write_5m_tokens"], 0)
        self.assertEqual(r["writes"]["flags"]["marker-dropped"], 0)

    def test_claude_shape_change_flagged_prefix_change(self):
        rows = (claude_req("m1", 0, 2, 9000, 0) + [claude_result(2)] + claude_req("m2", 4, 2, 100, 9000)
                + [claude_result(6)] + claude_req("m3", 8, 9000, 100, 0, shape="shape-b"))
        self.claude_job("IW5-S", rows)
        q = self.wreport("IW5-S")["requests_detail"]
        self.assertEqual(q[2]["cache_flag"], "prefix-change")

    def test_partial_reread(self):
        self.agy_job("IW6-P", [agy_req(0, 10000, 0), agy_tool(5), agy_req(10, 40000, 60000),
                               agy_tool(12), agy_req(17, 45000, 55000), agy_tool(19), agy_req(22, 1000, 99000)])
        q = self.wreport("IW6-P")["requests_detail"]
        self.assertEqual(q[2]["cache_flag"], "partial-reread")

    def test_default_output_unchanged_and_writes_opt_in(self):
        self.helium_miss()
        code, out, _ = self.run_cli("IW5-H", "--json")
        self.assertEqual(code, 0)
        job = json.loads(out)["jobs"][0]
        self.assertNotIn("writes", job)
        self.assertNotIn("cache_flag", job["requests_detail"][0])
        self.assertNotIn("cache_write_tokens", job["requests_detail"][0])
        code, out, _ = self.run_cli("IW5-H", "--markdown")
        self.assertNotIn("Cache reads and writes", out)
        code, out, _ = self.run_cli("IW5-H", "--json", "--writes")
        job = json.loads(out)["jobs"][0]
        self.assertEqual(job["writes"]["flags"]["marker-dropped"], 1)
        self.assertEqual(json.loads(out)["summary"]["by_family"]["helium"]["writes"]["marker-dropped"], 1)
        code, out, _ = self.run_cli("IW5-H", "--markdown", "--writes")
        self.assertIn("## Cache reads and writes", out)
        self.assertIn("marker-dropped", out)
        code, out, _ = self.run_cli("IW5-H", "--writes")
        self.assertIn("reads", out)

    def test_writes_is_read_only(self):
        self.helium_miss()
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.run_cli("--stage5-6", "--markdown", "--writes")
        after = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_back_to_back_full_misses_both_flagged(self):
        self.agy_job("IW6-BB", [agy_req(0, 10000, 0), agy_tool(5), agy_req(10, 2000, 50000), agy_tool(12),
                                agy_req(200, 52000, 0), agy_tool(202), agy_req(400, 53000, 0), agy_tool(402),
                                agy_req(410, 1000, 52000)])
        q = self.wreport("IW6-BB")["requests_detail"]
        self.assertEqual([x["full_miss"] for x in q], [False, False, True, True, False])
        self.assertEqual(q[2]["cache_flag"], "marker-dropped")
        self.assertEqual(q[3]["cache_flag"], "marker-dropped")

    def test_cold_start_without_any_cached_request_not_flagged(self):
        self.agy_job("IW6-COLD", [agy_req(0, 10000, 0), agy_tool(5), agy_req(200, 12000, 0), agy_tool(202),
                                  agy_req(210, 1000, 12000)])
        q = self.wreport("IW6-COLD")["requests_detail"]
        self.assertIsNone(q[1]["cache_flag"])

    def test_null_write_counter_is_not_logged(self):
        rows = [agy_req(0, 10000, 0), agy_tool(5), agy_req(10, 2000, 10000), agy_tool(12), agy_req(15, 1000, 12000)]
        for e in rows:
            if e["type"] == "PLANNER_RESPONSE":
                e["cache_write_tokens"] = None
        self.agy_job("IW6-NULL", rows)
        q = self.wreport("IW6-NULL")["requests_detail"]
        self.assertNotEqual(q[0]["cache_write_source"], "logged")
        self.assertEqual(q[0]["cache_write_tokens"], 10000)
        crows = claude_req("m1", 0, 2, 9000, 0) + [claude_result(2)] + claude_req("m2", 4, 2, 100, 9000)
        for e in crows:
            if e.get("type") == "assistant":
                e["message"]["usage"]["cache_creation_input_tokens"] = None
        self.claude_job("IW6-CNULL", crows)
        r = self.wreport("IW6-CNULL")
        self.assertFalse(r["writes"]["cache_write_logged"])

    def test_codex_logged_writes_and_compaction_epoch(self):
        def cx(rid, sec, inp, cached, write):
            e = codex_req(rid, sec, inp, cached)
            e["payload"]["usage"]["cache_write_input_tokens"] = write
            return e
        rows = [{"type": "turn_context", "payload": {"model": "gpt-6.3-astra", "comp_hash": 3000}},
                cx("r1", 0, 20000, 0, 19000),
                {"type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "ok"}},
                cx("r2", 10, 22000, 20000, 2000),
                cx("c1", 20, 245000, 244000, 0),
                {"type": "compacted", "payload": {"compaction_response_id": "c1"}},
                cx("r3", 30, 19000, 0, 18000),
                {"type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "ok"}},
                cx("r4", 40, 20000, 18000, 2000),
                {"type": "response_item", "payload": {"type": "custom_tool_call_output", "output": "ok"}},
                cx("r5", 500, 30000, 0, 29000)]
        self.codex_job("CX-W", rows)
        r = self.wreport("CX-W")
        q = r["requests_detail"]
        self.assertEqual([x["cache_write_tokens"] for x in q], [19000, 2000, 18000, 2000, 29000])
        self.assertTrue(r["writes"]["cache_write_logged"])
        self.assertIsNone(q[2]["cache_flag"])  # first request of the new epoch after compaction
        self.assertEqual(q[4]["cache_flag"], "marker-dropped")

    def test_duplicate_claude_message_id_counts_write_once(self):
        rows = claude_req("m1", 0, 2, 9000, 0)
        dup = claude_req("m1", 1, 2, 9000, 0)[1]
        rows = rows + [dup] + [claude_result(2)] + claude_req("m2", 4, 2, 100, 9000)
        for e in rows:
            if e.get("type") == "assistant":
                w = e["message"]["usage"]["cache_creation_input_tokens"]
                e["message"]["usage"]["cache_creation"] = {"ephemeral_5m_input_tokens": 0,
                                                          "ephemeral_1h_input_tokens": w}
        self.claude_job("IW6-DUP", rows)
        r = self.wreport("IW6-DUP")
        self.assertEqual(r["requests"], 2)
        self.assertEqual(r["writes"]["cache_write_tokens"], 9100)
        self.assertEqual(r["writes"]["cache_write_1h_tokens"], 9100)

    def test_python_api_opt_in(self):
        self.helium_miss()
        r = self.report("IW5-H")
        self.assertNotIn("writes", r)
        self.assertNotIn("cache_flag", r["requests_detail"][0])
        self.assertNotIn("cache_write_tokens", r["requests_detail"][0])
        code, out, _ = self.run_cli("NOPE", "--writes")
        self.assertEqual(code, 1)
        self.assertNotIn("reads", out)


if __name__ == "__main__":
    unittest.main()
