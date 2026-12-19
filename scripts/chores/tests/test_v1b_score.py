"""V1b close-out: Helium rates, opus/writer strata labels and --detach-after adoption from transcripts.

Runs under `python3 -m pytest -q scripts/chores/tests` and under unittest discovery from scripts
(`-s scripts`, or `-s scripts/chores -t scripts`), where this file is chores.tests.test_v1b_score.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__ and __package__.endswith("tests") and "." in __package__:
    from .. import _adoption, _rates, scores, scoreboard
    from ..test_transcript import AGY, CLAUDE
    from ..test_usage import FIXTURES
    from ..test_publish import init
else:  # imported as a top-level module (discover -s scripts/chores without -t)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from chores import _adoption, _rates, scores, scoreboard
    from chores.test_transcript import AGY, CLAUDE
    from chores.test_usage import FIXTURES
    from chores.test_publish import init


def _claude_events(*commands, prompt=None):
    """A Claude stream-event list: an optional user prompt, then one Bash tool_use per command,
    plus a Read tool_use and a closing result event."""
    events = [dict(type="system", subtype="init", session_id="s")]
    if prompt is not None:
        events.append(dict(type="user", message=dict(role="user", content=[dict(type="text", text=prompt)])))
    for i, command in enumerate(commands):
        events.append(dict(type="assistant", message=dict(id=f"m{i}", role="assistant", content=[
            dict(type="text", text="running " + command),
            dict(type="tool_use", id=f"t{i}", name="Bash", input=dict(command=command, description="x"))])))
    events.append(dict(type="assistant", message=dict(id="read", role="assistant", content=[
        dict(type="tool_use", id="r", name="Read", input=dict(file_path="/x/--detach-after.md"))])))
    events.append(dict(type="result", session_id="s", result="done --detach-after"))
    return events


def _step(index, status, command=None, tool="run_command"):
    info = dict(name=tool, parameters={"CommandLine": command} if command is not None else {})
    return dict(event="step_update", step_update=dict(step_index=index, status=status, tool_info=info))


def _repo(root):
    """An empty git repository for the scoreboard's landing lookups."""
    repo = root / "repo"
    if not repo.exists():
        init(repo)
    return repo


def _jsonl(path, events):
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    return path


class HeliumRateTests(unittest.TestCase):
    def test_helium_model_and_agent_match_unpriced_entries(self):
        table = _rates.rate_table()
        for row in (dict(agent="helium", model="gemini-helium-high"), dict(agent="Helium", model="gemini-helium-high"),
                    dict(agent="helium", model=None), dict(agent="other", model="Gemini-Helium-High")):
            entry = _rates.match(row, table)
            self.assertIsNotNone(entry, row)
            self.assertIn("No documented per-token rate", entry["source"])
            self.assertFalse(_rates.priced(entry))
            self.assertIsNone(entry.get("cached"))
            self.assertIsNone(entry.get("output"))
            self.assertFalse(_rates.resensitive(entry))
            self.assertIn("no per-token price", _rates.label(entry))

    def test_helium_rows_get_no_cost_weighted_value(self):
        table = _rates.rate_table()
        row = dict(agent="helium", model="gemini-helium-high",
                   tokens=dict(input=1_000_000, cached=900_000, output=10_000))
        entry = _rates.match(row, table)
        self.assertIsNone(_rates.weighted(row, entry))
        self.assertIsNone(_rates.weighted(row, entry, output=True))
        # Through the scoreboard's own weighting, including the sensitivity re-rating: nothing is fabricated.
        [weighted] = scores._with_weights([dict(row, scripts_called=[])], table)
        self.assertIsNone(weighted[scores._WEIGHTED])
        self.assertIsNone(weighted[scores._WEIGHTED_OUT])
        self.assertEqual(set(weighted[scores._SENSITIVE].values()), {None})
        self.assertIn("no per-token price", scores._weight_note([weighted]))

    def test_neon_and_override_unchanged(self):
        table = _rates.rate_table()
        neon = _rates.match(dict(agent="neon", model="gemini-4-neon-high"), table)
        self.assertEqual((neon["cached"], neon["output"]), (0.05, 5.0))
        row = dict(agent="neon", model="gemini-4-neon-high", tokens=dict(input=100, cached=80, output=10))
        self.assertEqual(_rates.weighted(row, neon), 24.0)
        # A rates override with cached prices Helium; overrides still need cached.
        priced = _rates.rate_table([dict(agent="helium", cached=0.1, source="test")])
        self.assertEqual(_rates.weighted(dict(row, agent="helium", model="gemini-helium-high"),
                                         _rates.match(dict(agent="helium", model="gemini-helium-high"), priced)), 28.0)
        with self.assertRaises(ValueError):
            _rates.rate_table([dict(agent="helium")])


class StrataTests(unittest.TestCase):
    def test_opus_is_claude_and_writer_is_implementation(self):
        self.assertEqual(scores._stratum(dict(agent="opus", chore_type="writer")), ("implementation", "claude"))
        self.assertEqual(scores._stratum(dict(agent="OPUS", chore_type="Writer")), ("implementation", "claude"))
        self.assertEqual(scores._stratum(dict(agent="claude", chore_type="implementation")),
                         ("implementation", "claude"))
        self.assertEqual(scores._stratum(dict(agent="helium", chore_type="writer-claude")),
                         ("writer-claude", "helium"))
        self.assertEqual(scores._chore_name(dict(chore_type="writer")), "implementation")
        self.assertEqual(scores._chore_name(dict(chore_type="Review")), "Review")

    def test_rendered_tables_group_opus_under_claude(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BS_USAGE_LOG=str(Path(tmp) / "own.jsonl")):
            root = Path(tmp)
            target = root / "usage.jsonl"
            rows = [dict(ts=f"2026-12-18T0{i}:00:00Z", job_id=f"J{i}", agent=agent, model="claude-opus",
                         chore_type=kind, scripts_called=[], result="pass", exit_code=0, wall_s=10.0,
                         tokens=dict(input=100, cached=50, output=10))
                    for i, (agent, kind) in enumerate([("opus", "writer"), ("claude", "implementation"),
                                                       ("opus", "implementation")])]
            _jsonl(target, rows)
            out = root / "scoreboard.md"
            result = scoreboard(target=target, repo=_repo(root), output=out, log_dir=root, since="2026-12-18T00:00:00Z")
            self.assertTrue(result["ok"], result)
            text = out.read_text(encoding="utf-8")
            self.assertIn("| implementation | claude | 3 |", text)
            self.assertIn("| implementation | — | Unsplit | 3 |", text)  # the chore-type rows
            self.assertNotIn("| opus |", text)
            self.assertNotIn("| writer |", text)
            self.assertIn("agent opus counts as claude", text)
            # The usage log itself is not rewritten.
            self.assertEqual([json.loads(line)["agent"] for line in target.read_text().splitlines()],
                             ["opus", "claude", "opus"])


class TranscriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_claude_event_list_commands(self):
        path = self.root / "agent-output.json"
        path.write_text(json.dumps(_claude_events(
            "cd /w && bs-cargo --detach-after 15s test -p core", "git status",
            "PATH=/x/bin:$PATH bs-cargo check -p core")), encoding="utf-8")
        commands = _adoption.file_commands(path)
        self.assertEqual(commands, ["cd /w && bs-cargo --detach-after 15s test -p core", "git status",
                                    "PATH=/x/bin:$PATH bs-cargo check -p core"])
        self.assertEqual(_adoption.count(commands), (2, 1))
        # The same events as JSONL (stream-json) read the same.
        self.assertEqual(_adoption.file_commands(_jsonl(self.root / "s.jsonl", json.loads(path.read_text()))),
                         commands)

    def test_helium_steps_dedupe_active_and_done(self):
        path = _jsonl(self.root / "helium.jsonl", [
            dict(event="session_start"),
            _step(3, "ACTIVE", "/repo/scripts/chores/bin/bs-cargo --detach-after 8s test -p a"),
            _step(3, "DONE", "/repo/scripts/chores/bin/bs-cargo --detach-after 8s test -p a"),
            _step(4, "ACTIVE"),  # no parameters yet
            _step(4, "DONE", "bs-cargo clippy -p a"),
            _step(5, "DONE", "/repo/bs-cargo --detach-after=8s check", tool="view_file"),  # not a shell command
            _step(6, "ACTIVE", "git diff"), _step(6, "DONE", "git diff"),
        ])
        commands = _adoption.file_commands(path)
        self.assertEqual(commands, ["/repo/scripts/chores/bin/bs-cargo --detach-after 8s test -p a",
                                    "bs-cargo clippy -p a", "git diff"])
        self.assertEqual(_adoption.count(commands), (2, 1))
        self.assertEqual(_adoption.count(["bs-cargo --detach-after=8s test"]), (1, 1))
        self.assertEqual(_adoption.count(["python3 -m scripts.chores.cargo --detach-after 8s test"]), (1, 1))

    def test_prompt_only_mention_is_not_counted(self):
        prompt = "V1b tool: bs-cargo --detach-after <dur> (e.g. --detach-after 8s), placed before the action."
        path = self.root / "J.json"
        path.write_text(json.dumps(_claude_events(
            'echo "try bs-cargo --detach-after 8s"', "grep -rn -- --detach-after scripts/chores",
            "python3 - <<'EOF'\nprint('bs-cargo --detach-after 8s test')\nEOF",
            "bs-cargo test -p core", prompt=prompt)), encoding="utf-8")
        found = _adoption.job(dict(job_id="J", log_path=str(path)))
        self.assertEqual((found["adopted"], found["bs_cargo_calls"], found["detach_after_calls"]), ("no", 1, 0))
        # A prompt that mentions it and no command at all: read, not used.
        path.write_text(json.dumps(_claude_events(prompt=prompt)), encoding="utf-8")
        self.assertEqual(_adoption.job(dict(job_id="J", log_path=str(path)))["adopted"], "no")

    def test_source_files_resolution(self):
        wave = self.root / "wave"
        (wave / "runs" / "R1").mkdir(parents=True)
        (wave / "runs" / "D1").mkdir(parents=True)
        events = json.dumps(_claude_events("bs-cargo --detach-after 15s test"))
        relative = wave / "runs" / "R1" / "agent-output.json"
        bare_root = wave / "B1.json"
        bare_runs = wave / "runs" / "B2-claude-writer.json"
        directory = wave / "runs" / "D1" / "agent-output.json"
        for path in (relative, bare_root, bare_runs, directory):
            path.write_text(events, encoding="utf-8")
        cases = {"runs/R1/agent-output.json": relative, "B1.json": bare_root, "B2-claude-writer.json": bare_runs,
                 str(wave / "runs" / "D1"): directory, str(relative): relative}
        for source, expected in cases.items():
            self.assertEqual(_adoption.candidates(dict(source_files=[source]), wave), [expected.resolve()], source)
            found = _adoption.job(dict(source_files=source), wave_logs=wave)
            self.assertEqual((found["adopted"], found["transcripts"]), ("yes", [str(expected.resolve())]), source)
        # BS_WAVE_LOGS sets the default root; several names for one file count it once.
        with patch.dict(os.environ, BS_WAVE_LOGS=str(wave)):
            found = _adoption.job(dict(source_files=["B1.json", str(bare_root), "missing.json"]))
        self.assertEqual((found["bs_cargo_calls"], found["detach_after_calls"]), (1, 1))

    def test_missing_transcript_is_unknown(self):
        prompt = self.root / "prompt.md"
        prompt.write_text("Use bs-cargo --detach-after 8s", encoding="utf-8")
        empty = self.root / "empty.json"
        empty.write_text("", encoding="utf-8")
        for row in (dict(job_id="X"), dict(source_files=["nope.json", "/no/such/dir"], log_path="/no/such.json"),
                    dict(source_files=[str(prompt), str(empty)]), dict(source_files=None, log_path=None),
                    dict(source_files=7), dict(log_path=str(self.root))):
            found = _adoption.job(row, wave_logs=self.root / "absent")
            self.assertEqual(found["adopted"], "unknown", row)
            self.assertIsNone(found["bs_cargo_calls"])
        # A CLI result file whose session transcript is gone is unknown too.
        result = self.root / "R.json"
        result.write_text(json.dumps(dict(session_id="0bad0bad-0000-0000-0000-000000000000", type="result")))
        self.assertEqual(_adoption.job(dict(log_path=str(result)), claude_dir=self.root)["adopted"], "unknown")

    def test_cli_result_files_lead_to_session_transcripts(self):
        claude = _adoption.job(dict(log_path=str(FIXTURES / "GAP-11.json")), claude_dir=CLAUDE, agy_dir=AGY)
        self.assertIn(claude["adopted"], {"yes", "no"})
        self.assertTrue(all(path.startswith(str(CLAUDE)) for path in claude["transcripts"]), claude)
        agy = _adoption.job(dict(log_path=str(FIXTURES / "GAP-10.json")), claude_dir=CLAUDE, agy_dir=AGY)
        self.assertIn(agy["adopted"], {"yes", "no"})
        self.assertTrue(all(path.startswith(str(AGY)) for path in agy["transcripts"]), agy)
        self.assertGreaterEqual(len(agy["transcripts"]), 2)  # the lead and the swarm member it added
        # Several appended result objects: the row's own session_id picks one.
        both = self.root / "both.json"
        both.write_text((FIXTURES / "GAP-10.json").read_text().strip() + "\n"
                        + json.dumps(dict(session_id="11111111-2222-3333-4444-555555555555")) + "\n")
        lead = json.loads((FIXTURES / "GAP-10.json").read_text())["conversation_id"]
        found = _adoption.job(dict(log_path=str(both), session_id=lead), claude_dir=CLAUDE, agy_dir=AGY)
        self.assertEqual(found["transcripts"], agy["transcripts"])


    def test_non_cargo_invocations_are_not_runs(self):
        commands = ["bs-cargo --help", "bs-cargo -h", "/r/scripts/chores/bin/bs-cargo wait-for --job cargo-1a2b",
                    "bs-cargo --detach-after 8s wait-for --job x", "bs-cargo", "bs-cargo clippy -p a",
                    "bs-cargo --lock-wait-s 30 --detach-after=8s test -p a", "bs-cargo --target t build",
                    "bs-cargo --detach-after 8s --help", "bs-cargo test -- --detach-after"]
        self.assertEqual(_adoption.tally(commands), dict(runs=4, detach=1, other=6))
        self.assertEqual(_adoption.count(commands), (4, 1))
        # An action from a variable is a cargo run (bs-cargo accepts no other); fmt is rejected, so not a run.
        loop = ['for a in test clippy; do bs-cargo --detach-after 15s $a -p x; done', 'bs-cargo "$@"',
                "bs-cargo --detach-after 15s fmt --check"]
        self.assertEqual(_adoption.tally(loop), dict(runs=2, detach=1, other=1))
        path = self.root / "J.json"
        path.write_text(json.dumps(_claude_events("bs-cargo --help", "bs-cargo wait-for --job cargo-1")))
        found = _adoption.job(dict(log_path=str(path)))
        self.assertEqual((found["adopted"], found["bs_cargo_calls"], found["detach_after_calls"],
                          found["bs_cargo_other_calls"]), ("no", 0, 0, 2))

    def test_bs_cargo_through_shell_variables(self):
        commands = [
            'BS=$(command -v bs-cargo || echo /r/scripts/chores/bin/bs-cargo); "$BS" --detach-after 8s test -p a',
            'BS_CARGO=/r/scripts/chores/bin/bs-cargo\ncd /w && "$BS_CARGO" --detach-after 8s clippy && ${BS_CARGO} check',
            "B=/r/scripts/chores/bin/bs-cargo; $B --detach-after 8s check; $B --help",
            'export C="$(which bs-cargo)"; $C build',
            "B=/r/scripts/chores/bin; $B/bs-cargo test",
        ]
        self.assertEqual([_adoption.count([c]) for c in commands], [(1, 1), (2, 1), (1, 1), (1, 0), (1, 0)])
        self.assertEqual(_adoption.tally(commands), dict(runs=6, detach=3, other=1))
        # Variables that do not name bs-cargo, a reassignment, and mentions stay uncounted.
        quiet = ["LOG=/tmp/bs-cargo.log; $LOG test", "X=cargo; $X test", "B=bs-cargo; B=cargo; $B test",
                 'B=bs-cargo; echo "$B --detach-after 8s test"', "B=bs-cargo; grep -n -- --detach-after $B",
                 "cat <<'EOF'\nB=bs-cargo\nEOF\n$B test", "$B test"]
        self.assertEqual(_adoption.tally(quiet), dict(runs=0, detach=0, other=0))
        self.assertEqual(_adoption.bs_cargo_variables(commands[0]), {"BS"})
        # Variables do not carry over from one command string to the next.
        self.assertEqual(_adoption.tally(["B=/x/bs-cargo", "$B test"])["runs"], 0)

    def test_session_named_twice_counts_once(self):
        lead = json.loads((FIXTURES / "GAP-10.json").read_text())["conversation_id"]
        once = _adoption.job(dict(log_path=str(FIXTURES / "GAP-10.json")), claude_dir=CLAUDE, agy_dir=AGY)
        twice = self.root / "twice.json"
        twice.write_text(json.dumps(dict(conversation_id=lead)) + "\n" + json.dumps(dict(conversation_id=lead)))
        found = _adoption.job(dict(log_path=str(twice)), claude_dir=CLAUDE, agy_dir=AGY)
        self.assertEqual(found["transcripts"], once["transcripts"])
        self.assertEqual(_adoption.file_commands(twice, claude_dir=CLAUDE, agy_dir=AGY),
                         _adoption.file_commands(FIXTURES / "GAP-10.json", claude_dir=CLAUDE, agy_dir=AGY))
        # A fake session dir: one claude session named twice reads its transcript once.
        projects = self.root / "projects" / "p"
        projects.mkdir(parents=True)
        sid = "aaaaaaaa-0000-0000-0000-000000000001"
        _jsonl(projects / f"{sid}.jsonl", _claude_events("bs-cargo --detach-after 8s test"))
        result = self.root / "r.json"
        result.write_text(json.dumps(dict(session_id=sid)) + "\n" + json.dumps(dict(session_id=sid)))
        found = _adoption.job(dict(log_path=str(result)), claude_dir=self.root / "projects")
        self.assertEqual((found["bs_cargo_calls"], found["detach_after_calls"]), (1, 1))

    def test_overlapping_sources_read_each_transcript_once(self):
        projects = self.root / "projects" / "p"
        projects.mkdir(parents=True)
        first, second = "aaaaaaaa-0000-0000-0000-000000000001", "aaaaaaaa-0000-0000-0000-000000000002"
        _jsonl(projects / f"{first}.jsonl", _claude_events("bs-cargo --detach-after 8s test"))
        _jsonl(projects / f"{second}.jsonl", _claude_events("bs-cargo clippy"))
        one = self.root / "one.json"
        one.write_text(json.dumps(dict(session_id=first)))
        both = self.root / "both.json"
        both.write_text(json.dumps(dict(session_id=first)) + "\n" + json.dumps(dict(session_id=second)))
        found = _adoption.job(dict(source_files=[str(one), str(both)]), claude_dir=self.root / "projects")
        self.assertEqual((found["bs_cargo_calls"], found["detach_after_calls"]), (2, 1))
        self.assertEqual(found["transcripts"], [str(projects / f"{first}.jsonl"), str(projects / f"{second}.jsonl")])
        self.assertEqual(found["sources"], [str(one.resolve()), str(both.resolve())])


class AdoptionSectionTests(unittest.TestCase):
    def test_rendered_section_and_json(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BS_USAGE_LOG=str(Path(tmp) / "own.jsonl")):
            root = Path(tmp)
            used = root / "used.json"
            used.write_text(json.dumps(_claude_events("bs-cargo --detach-after 15s test", "bs-cargo test")))
            plain = _jsonl(root / "plain.jsonl", [_step(1, "ACTIVE", "bs-cargo test"), _step(1, "DONE", "bs-cargo test")])
            quiet = root / "quiet.json"
            quiet.write_text(json.dumps(_claude_events("git log", prompt="bs-cargo --detach-after 8s")))

            def job(name, ts, agent, kind, **extra):
                return dict(ts=ts, job_id=name, agent=agent, model="m", chore_type=kind, scripts_called=["bs-cargo"],
                            result="pass", exit_code=0, tokens=dict(input=10, cached=5, output=1), **extra)
            target = _jsonl(root / "usage.jsonl", [
                job("BEFORE", "2026-12-17T20:00:00Z", "opus", "implementation", source_files=[str(used)]),
                job("A", "2026-12-18T09:00:00Z", "opus", "writer", source_files=[str(used)]),
                job("B", "2026-12-18T09:10:00Z", "helium", "implementation", source_files=[str(plain)]),
                job("C", "2026-12-18T09:20:00Z", "claude", "review", log_path=str(quiet)),
                job("D", "2026-12-18T09:30:00Z", "helium", "review", source_files=["gone.json"]),
                dict(ts="2026-12-18T09:40:00Z", job_id="cargo", chore_type="cargo-test", agent="claude",
                     exit_code=0, wall_s=1.0),  # a bs-cargo row, not an agent job
                job("AFTER", "2026-12-19T09:00:00Z", "claude", "implementation", source_files=[str(used)]),
            ])
            stages = [dict(stage="2", landed_at="2026-12-17T12:00:00Z", marks=["bs"]),
                      dict(stage="V1b", landed_at="2026-12-18T07:20:38Z", marks=["--detach-after"]),
                      dict(stage="3", landed_at="2026-12-19T00:00:00Z", marks=[])]
            out, sidecar = root / "scoreboard.md", root / "v1b" / "adoption.json"
            with patch.dict(os.environ, BS_WAVE_LOGS=str(root / "no-wave")):
                result = scoreboard(target=target, repo=_repo(root), output=out, log_dir=root, stages=stages,
                                    detach_adoption_json=sidecar)
            self.assertTrue(result["ok"], result)
            self.assertEqual({k: result["counts"][k] for k in ("v1b_jobs", "v1b_detach_used", "v1b_detach_not_used",
                                                               "v1b_detach_unknown")},
                             dict(v1b_jobs=4, v1b_detach_used=1, v1b_detach_not_used=2, v1b_detach_unknown=1))
            text = out.read_text(encoding="utf-8")
            section = text.split("## V1b --detach-after adoption (from transcripts)")[1]
            self.assertIn("2026-12-18T07:20:38Z to 2026-12-19T00:00:00+00:00", section)
            self.assertIn("Jobs: 4; used: 1; not used: 2; unknown (no transcript): 1. bs-cargo calls: 3, "
                          "of which with --detach-after: 1. Other bs-cargo invocations (--help, wait-for; not cargo runs): 0.",
                          section)
            self.assertIn("| claude | 2 | 1 | 0 | 1 | 0 | 1/2 = 50.0% [9.5% to 90.5%] | 2 | 1 | 1 |", section)
            self.assertIn("| helium | 2 | 0 | 1 | 0 | 1 | 0/1 = 0.0% [0.0% to 79.3%] | 1 | 0 | 1 |", section)
            self.assertIn("| implementation | 2 | 1 | 1 | 0 | 0 |", section)
            self.assertIn("| review | 2 | 0 | 0 | 1 | 1 | 0/1 = 0.0%", section)
            self.assertIn("| claude / implementation | 1 | 1 |", section)
            self.assertIn("| all | 4 | 1 | 1 | 1 | 1 |", section)
            self.assertNotIn("| opus", section)
            data = json.loads(sidecar.read_text(encoding="utf-8"))
            self.assertEqual(data["stage"], "V1b")
            self.assertEqual(data["totals"], dict(jobs=4, used=1, not_used=2, unknown=1, bs_cargo_calls=3,
                                                  detach_after_calls=1, bs_cargo_other_calls=0))
            self.assertEqual([(j["job"], j["agent"], j["chore_type"], j["bs_cargo_calls"], j["detach_after_calls"],
                               j["adopted"]) for j in data["jobs"]],
                             [("A", "claude", "implementation", 2, 1, "yes"), ("B", "helium", "implementation", 1, 0, "no"),
                              ("C", "claude", "review", 0, 0, "no"), ("D", "helium", "review", None, None, "unknown")])
            self.assertEqual(data["jobs"][0]["transcript"], str(used.resolve()))
            self.assertIsNone(data["jobs"][3]["transcript"])
            self.assertEqual((data["jobs"][0]["raw_agent"], data["jobs"][0]["raw_chore_type"]), ("opus", "writer"))

    def test_without_v1b_stage(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BS_USAGE_LOG=str(Path(tmp) / "own.jsonl")):
            root = Path(tmp)
            target = _jsonl(root / "usage.jsonl", [dict(ts="2026-12-18T09:00:00Z", job_id="A", agent="claude",
                                                        chore_type="review", scripts_called=[])])
            out = root / "s.md"
            stages = [dict(stage="2", landed_at="2026-12-17T12:00:00Z", marks=["bs"])]
            result = scoreboard(target=target, repo=_repo(root), output=out, log_dir=root, stages=stages)
            self.assertTrue(result["ok"], result)
            self.assertNotIn("V1b --detach-after", out.read_text(encoding="utf-8"))
            self.assertNotIn("v1b_jobs", result["counts"])
            result = scoreboard(target=target, repo=_repo(root), output=out, log_dir=root, stages=stages,
                                detach_adoption_json=root / "a.json")
            self.assertFalse(result["ok"])
            self.assertFalse((root / "a.json").exists())
            # A pending V1b stage renders the section with no jobs.
            result = scoreboard(target=target, repo=_repo(root), output=out, log_dir=root,
                                stages=stages + [dict(stage="V1b", landed_at=None, marks=["--detach-after"])],
                                detach_adoption_json=root / "a.json")
            self.assertTrue(result["ok"], result)
            self.assertIn("no landing yet (pending)", out.read_text(encoding="utf-8"))
            self.assertEqual(json.loads((root / "a.json").read_text())["jobs"], [])


if __name__ == "__main__":
    unittest.main()
