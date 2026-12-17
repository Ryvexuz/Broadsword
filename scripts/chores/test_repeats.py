import json
from pathlib import Path
import tempfile
import unittest

if not __package__:  # `discover -s scripts/chores` without `-t scripts`; see _discover.py
    __import__("_discover").adopt(globals())

from . import find_repeats
from .repeats import _normalize, _split, _windows


class RepeatTests(unittest.TestCase):
    def test_three_sources_and_distinct_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "team-wave5"
            archive.mkdir()
            claude = root / "projects"
            claude.mkdir()
            # Recorded field layout of W5C.log with small, local commands and output.
            cmd = "/bin/bash -lc 'set -o pipefail\ncat /home/a/file && git show abc1234 && git status'"
            event = dict(type="item.completed", item=dict(id="item_1", type="command_execution",
                         command=cmd, aggregated_output="sample", exit_code=0, status="completed"))
            (archive / "W5C.log").write_text(json.dumps(dict(event, type="item.started")) + "\n" +
                                             json.dumps(event) + "\n{")
            lines = []
            for i, command in enumerate(["cat /home/b/file", "git show 12caa39", "git status"]):
                use = dict(type="tool_use", id=str(i), name="Bash", input=dict(command=command))
                result = dict(type="tool_result", tool_use_id=str(i), content="text")
                for block in [use, result]:
                    lines.append(json.dumps(dict(sessionId="OP-1", message=dict(content=[block]),
                                                 toolUseResult=dict(durationMs=1000))))
            (claude / "session.jsonl").write_text("\n".join(lines))
            log = root / "chore-log.md"
            log.write_text("## AS-B\n- Commands: cat /home/c/file; git show aac313b; git status\n")
            report = root / "feed/repeats.md"
            index = root / "INDEX.md"
            index.write_text("Commands covered `git status`\n")
            opts = dict(review_dir=root, claude_dir=claude, index=index, log_dir=root)
            result = find_repeats(**opts)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["counts"], dict(codex=1, claude=3, markdown=3, qualifying=1, reported=1))
            text = report.read_text(encoding="utf-8")
            self.assertIn("cat <path>\ngit show <sha>", text)
            self.assertNotIn("git status", text)
            self.assertIn("AS-B, OP-1, W5C", text)
            log.write_text(log.read_text().replace("AS-B", "W5C") * 3)
            self.assertEqual(find_repeats(**opts)["counts"]["reported"], 0)

    def test_job_ids_differing_in_case_are_one_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Recorded field layout of W5C.log, as above.
            cmd = "/bin/bash -lc 'cat /home/a/file && git show abc1234'"
            event = dict(type="item.completed", item=dict(id="item_1", type="command_execution",
                         command=cmd, aggregated_output="sample", exit_code=0, status="completed"))
            index = root / "INDEX.md"
            index.write_text("")
            opts = dict(review_dir=root, claude_dir=root / "none", index=index, log_dir=root)
            # Separate folders: Windows and macOS folders do not distinguish case.
            for folder, job in [("a", "W5C"), ("b", "w5c"), ("c", "AS-B")]:
                (root / folder).mkdir()
                (root / folder / f"{job}.log").write_text(json.dumps(event) + "\n")
            self.assertEqual(find_repeats(**opts)["counts"]["qualifying"], 0)
            (root / "d").mkdir()
            (root / "d/OP-1.log").write_text(json.dumps(event) + "\n")
            result = find_repeats(**opts)
            self.assertEqual(result["counts"]["reported"], 1)
            text = (root / "feed/repeats.md").read_text(encoding="utf-8")
            self.assertIn("4 occurrences in 3 jobs", text)
            self.assertIn("Jobs AS-B, OP-1, W5C", text)

    def test_weights_and_boundaries(self):
        calls = [("echo one", 2, 7), ("ls; pwd", 4, 14), ("cargo check", None, None), ("date", None, None)]
        self.assertEqual(list(_windows(calls, {"cargo check"})), [
            (("echo one", "ls"), 4, 14), (("ls", "pwd"), 4, 14), (("echo one", "ls", "pwd"), 6, 21)])
        self.assertEqual(max(len(seq) for seq, _, _ in _windows([("pwd", None, None)] * 8, set())), 6)
        self.assertEqual(_normalize("cd worktrees/forge/AS-B5; CH4 1234"),
                         _normalize("cd worktrees/forge/W5C; W5L2 2"))
        self.assertEqual(_split("python() { /usr/bin/python3 \"$@\"; }\npwd && date"), ["pwd", "date"])

    def test_pipeline_is_one_command(self):
        self.assertEqual(_split("git status | grep src | head && date"), ["git status | grep src | head", "date"])
        self.assertEqual(list(_windows([("cat file | head", 1, 5)], set())), [])
        self.assertEqual(_split("pwd |& head || date"), ["pwd |& head", "date"])
