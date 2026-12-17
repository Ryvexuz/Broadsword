"""swarm_breakdown on real recorded runs (fixtures described in test_transcript.py):
- GAP-10.json and agy-brain/569c0052-...: agy swarm lead (17 planner steps) that added the
  eda-fab member, agy-brain/7e7dd056-... (its first two planner steps).
- W5O.json and agy-brain/96ea9c89-...: single agy writer with seven empty wait yields.
- OP-G10.json: a Claude review, which is not an agy job.
- ledger-backlog-wave.jsonl: three live ledger rows of 2026-12-17: legacy logger rows
  backlog-OP-G12b (Opus) and backlog-GAP-12b (Neon, log_path under review/backlog-wave), and
  log_job row backlog-GAP-07w, whose swarm transcripts are not among the fixtures.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from .swarms import swarm_breakdown
from .usage import log_job

FIXTURES = Path(__file__).with_name("fixtures")
AGY = FIXTURES / "agy-brain"
LEAD, MEMBER, SINGLE = ("569c0052-f3cd-419d-824c-1d49bc33b1b7", "7e7dd056-6f87-4107-b17f-090ee2c8f836",
                        "96ea9c89-e5bb-469d-82b4-0a5a1b4558b5")


class SwarmBreakdownTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.root / "usage-log.jsonl"
        for name, agent, chore in (("GAP-10.json", "Neon", "implementation"), ("W5O.json", "Neon", "implementation"),
                                   ("OP-G10.json", "Opus", "review")):
            result = log_job(job_id=name.removesuffix(".json"), agent=agent, model="model", chore_type=chore,
                             files=[FIXTURES / name], target=self.target, log_dir=self.root,
                             claude_dir=FIXTURES / "claude-projects", agy_dir=AGY, codex_dir=self.root / "none")
            self.assertTrue(result["ok"], result)
        # The live rows' log_path names a file on the machine that logged them; point it at the same
        # backlog-wave layout under the test directory, where it does not exist, so the test is hermetic.
        with self.target.open("a", encoding="utf-8") as out:
            for line in (FIXTURES / "ledger-backlog-wave.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                row["log_path"] = str(self.root / "review" / "backlog-wave" / Path(row["log_path"]).name)
                out.write(json.dumps(row) + "\n")
        self.out = self.root / "swarms.md"

    def report(self, **options):
        before = self.target.read_bytes()
        result = swarm_breakdown(target=self.target, output=self.out, agy_dir=AGY, log_dir=self.root, **options)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.target.read_bytes(), before)  # the ledger is only read
        text = self.out.read_text(encoding="utf-8")
        jobs, members = text.split("## Members")
        return (result, {line.split(" | ")[0][2:]: line.split(" | ") for line in jobs.splitlines()
                         if line.startswith("| ") and not line.startswith("| Job")},
                [line.split(" | ") for line in members.splitlines() if line.startswith("| ") and not line.startswith("| Job")])

    def test_swarm_and_single_members(self):
        result, jobs, members = self.report()
        # Agy jobs: GAP-10, W5O, legacy GAP-12b and GAP-07w; OP-G10 and OP-G12b are Claude jobs.
        self.assertEqual(result["counts"], dict(agy_jobs=4, swarm_jobs=1, single_jobs=1, members=3, missing=2,
                                                legacy_logger=1))
        # GAP-10: lead 134,604 uncached + 752,978 cached + 19,831 output in 17 steps (agy's own usage);
        # eda-fab 42,640 + 34,609 uncached, 13,428 + 56,066 cached, 404 + 399 output in 2 steps.
        swarm = jobs["GAP-10"]
        self.assertEqual(swarm[3:13], ["swarm", "2", f"{LEAD} (session_id)", "211,853", "822,472", "20,634", "19",
                                       "0", "86.0%", "yes |"])  # 907,413 of 1,054,959 tokens in the lead
        rows = [m for m in members if m[0] == "| GAP-10"]
        self.assertEqual([m[1:] for m in rows], [
            ["swarm", "2", "lead", LEAD, "134,604", "752,978", "19,831", "17", "0 |"],
            ["swarm", "2", "eda-fab", MEMBER, "77,249", "69,494", "803", "2", "0 |"],
            ["swarm", "2", "**job total**", "—", "211,853", "822,472", "20,634", "19", "0 |"]])
        # W5O: one conversation, 54 planner steps and the seven empty wait yields named in stage-specs.md.
        self.assertEqual(jobs["W5O"][3:13], ["single", "1", f"{SINGLE} (session_id)", "708,081", "9,127,685",
                                             "73,917", "54", "7", "100.0%", "yes |"])
        self.assertEqual([m[1:] for m in members if m[0] == "| W5O"],
                         [["single", "1", "lead", SINGLE, "708,081", "9,127,685", "73,917", "54", "7 |"]])
        # GAP-07w's transcripts are not here; legacy GAP-12b has no session_id and its log_path is gone.
        self.assertEqual(jobs["backlog-GAP-07w"][3:6],
                         ["unknown (no transcript)", "—", "72c2b454-2bc3-4571-adf1-67facd4e081b (session_id)"])
        self.assertEqual(jobs["backlog-GAP-12b (legacy logger)"][3:6], ["unknown (no transcript)", "—", "not found"])
        self.assertNotIn("OP-G10", jobs)
        self.assertNotIn("backlog-OP-G12b", jobs)

    def test_legacy_row_maps_through_log_path(self):
        # The legacy logger wrote no session_id or transcript_tokens; its log_path is agy's JSON output,
        # which names the conversation. Copy GAP-10's output to a backlog-wave path, as that logger used.
        wave = self.root / "review" / "backlog-wave"
        wave.mkdir(parents=True)
        shutil.copy(FIXTURES / "GAP-10.json", wave / "GAP-10.json")
        row = json.loads(self.target.read_text(encoding="utf-8").splitlines()[0])
        legacy = {k: v for k, v in row.items() if k not in ("session_id", "transcript_tokens", "scripts_called")}
        legacy.update(job_id="backlog-GAP-10", log_path=str(wave / "GAP-10.json"))
        self.target.write_text(json.dumps(legacy) + "\n", encoding="utf-8")
        result, jobs, _ = self.report()
        self.assertEqual(result["counts"]["legacy_logger"], 1)
        self.assertEqual(jobs["backlog-GAP-10 (legacy logger)"][3:13],
                         ["swarm", "2", f"{LEAD} (log_path)", "211,853", "822,472", "20,634", "19", "0", "86.0%",
                          "— (no transcript_tokens) |"])

    def test_jobs_sort_by_parsed_timestamp(self):
        # A row stamped in UTC at 08:55:00Z (00:55 PST) finished between GAP-12b (00:49:51 PST) and GAP-07w
        # (01:00:40 PST), though as a string it sorts after both.
        rows = self.target.read_text(encoding="utf-8").splitlines()
        row = next(json.loads(line) for line in rows if '"backlog-GAP-12b"' in line)
        row.update(job_id="backlog-UTC", ts="2026-12-17T08:55:00Z")
        with self.target.open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")
        _, jobs, _ = self.report(since="2026-12-17T00:45:22-08:00", until="2026-12-17T09:00:41Z")
        self.assertEqual(list(jobs), ["backlog-GAP-12b (legacy logger)", "backlog-UTC (legacy logger)",
                                      "backlog-GAP-07w"])

    def test_window_and_cli(self):
        # The live rows finished at 00:49:51 (GAP-12b), 00:52:00 (OP-G12b) and 01:00:40 PST (GAP-07w). The
        # log_job rows take their finish from the fixture files, so the windows below stay on the live rows.
        result, jobs, _ = self.report(since="2026-12-17T00:45:22-08:00", until="2026-12-17T01:00:00-08:00")
        self.assertEqual(list(jobs), ["backlog-GAP-12b (legacy logger)"])
        self.assertEqual(result["counts"]["agy_jobs"], 1)
        self.assertIn("from 2026-12-17T00:45:22-08:00 to 2026-12-17T01:00:00-08:00", self.out.read_text(encoding="utf-8"))
        result, jobs, _ = self.report(since="2026-12-17T01:00:00-08:00", until="2026-12-17T09:00:41Z")
        self.assertEqual(list(jobs), ["backlog-GAP-07w"])
        _, jobs, _ = self.report(since="2026-12-17T01:00:00-08:00", until="2026-12-17T09:00:40.139Z")  # end exclusive
        self.assertEqual(list(jobs), ["—"])
        # The executable wrapper takes --since, --until and --output.
        out = self.root / "cli.md"
        done = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("bin") / "swarm-breakdown"),
                               "--target", str(self.target), "--agy-dir", str(AGY), "--since",
                               "2026-12-17T00:45:22-08:00", "--until", "2026-12-17T01:00:00-08:00",
                               "--output", str(out), "--log-dir", str(self.root)],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["counts"]["missing"], 1)
        self.assertNotEqual(out.read_text(encoding="utf-8"), self.out.read_text(encoding="utf-8"))
        self.report(since="2026-12-17T00:45:22-08:00", until="2026-12-17T01:00:00-08:00")
        self.assertEqual(out.read_text(encoding="utf-8"), self.out.read_text(encoding="utf-8"))
        bad = swarm_breakdown(target=self.target, output=self.out, agy_dir=AGY, log_dir=self.root, since="yesterday")
        self.assertFalse(bad["ok"])


if __name__ == "__main__":
    unittest.main()
