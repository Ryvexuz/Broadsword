"""Studio inventory regressions using the checked-in contract and live Forge sources."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_studio_command_matrix as matrix


class StudioMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = matrix.sources()
        cls.spec = matrix.load(matrix.SPEC.read_text(encoding="utf-8"))
        cls.rows = matrix.load(matrix.OUTPUT.read_text(encoding="utf-8"))

    def test_multiline_events_include_every_argument(self):
        events = matrix.variants(self.src[matrix.HOST + "win32_host.rs"], "HostEvent")
        self.assertIn("x: i32", events["ViewportPointerDown"])
        self.assertIn("y: i32", events["ViewportPointerDown"])
        self.assertEqual(self.rows["actions"]["HostEvent"]["ViewportPointerDown"]["arguments"],
                         events["ViewportPointerDown"])

    def test_shared_controls_and_missing_paint_binding(self):
        scripts = matrix.inventory_scripts(self.src)
        self.assertEqual(self.rows["scripts"], scripts)
        self.assertTrue(scripts["model_set"]["host_only"])
        self.assertFalse(scripts["attach_fem"]["host_only"])
        self.assertEqual(scripts["graph_add"]["result"], "node_id_as_query_text")
        actions = matrix.inventory_ui(self.src, scripts)
        self.assertEqual(self.rows["actions"], actions)
        lines = actions["ModeUiAction"]["ModelCommand"]["shared_script_lines"]
        self.assertIn("model_subdivide 1", lines)
        self.assertNotIn("model_set", lines)
        self.assertIsNone(actions["ModeUiAction"]["ImagePaintDrag"]["direct_typed_operation"])

    def test_checkpoint_reports_a_sibling_path_and_is_host_only(self):
        key = matrix.HOST + "lib.rs"
        scripts = matrix.inventory_scripts(self.src)
        row = scripts["checkpoint_session"]
        self.assertEqual(row["arguments"], "path")
        self.assertTrue(row["host_only"])
        self.assertEqual(row["result"], "checkpoint_path_as_query_text")
        self.assertIsNone(row["direct_typed_operation"])
        renamed = self.src[key].replace('"checkpoint_session" if', '"checkpoint_old" if')
        with self.assertRaisesRegex(ValueError, "host commands changed"):
            matrix.inventory_scripts({**self.src, key: renamed})

    def test_study_and_board_use_host_scripts_and_their_actual_button_lines(self):
        scripts = matrix.inventory_scripts(self.src)
        for prefix, count in (("study", 20), ("eda", 9)):
            commands = [v for k, v in scripts.items() if k.startswith(prefix + "_")]
            self.assertEqual(len(commands), count)
            self.assertTrue(all(c["host_only"] for c in commands))
            query = scripts["query " + prefix]
            self.assertTrue(query["host_only"])
            self.assertEqual(query["result"], "query_text")
        self.assertEqual(scripts["study_cam"]["arguments"], "[x_mm y_mm]")
        self.assertEqual(scripts["study_cam_verify"]["arguments"], "directory")
        self.assertEqual(scripts["eda_route"]["arguments"], "vcc|gnd top|bottom")
        actions = matrix.inventory_ui(self.src, scripts)["ModeUiAction"]
        self.assertIn("study_walk 15", actions["StudyCommand"]["shared_script_lines"])
        self.assertIn("study_cam_hide", actions["StudyCommand"]["shared_script_lines"])
        self.assertIn("eda_route gnd bottom", actions["EdaProject"]["shared_script_lines"])
        self.assertEqual(actions["EdaExportGerber"]["related_script"], "eda_export")
        self.assertIsNone(actions["StudyCommand"]["direct_typed_operation"])

    def test_stale_button_cannot_mask_missing_or_renamed_handler(self):
        for module, command in (("study_panel", "study_cam_hide"), ("eda_project", "eda_route")):
            key = matrix.HOST + module + ".rs"
            altered = self.src.copy()
            needle = '["eda_route", net, side]' if module == "eda_project" else 'line == "study_cam_hide"'
            self.assertIn(needle, altered[key])
            altered[key] = altered[key].replace(needle, needle.replace(command, command + "_v2"))
            with self.assertRaisesRegex(ValueError, "host commands changed"):
                matrix.inventory_scripts(altered)

    def test_missing_dispatch_and_unbound_control_are_rejected(self):
        altered = self.src.copy()
        key = matrix.HOST + "lib.rs"
        altered[key] = altered[key].replace('starts_with("study_")', 'starts_with("old_")')
        with self.assertRaisesRegex(ValueError, "host script prefixes"):
            matrix.inventory_scripts(altered)
        altered = self.src.copy()
        key = matrix.HOST + "modes_ui.rs"
        altered[key] = altered[key].replace('"eda_route vcc top"', '"eda_unknown vcc top"')
        with self.assertRaisesRegex(ValueError, "EdaProject control without a script"):
            matrix.inventory_ui(altered, matrix.inventory_scripts(altered))

    def test_inner_filename_branch_cannot_replace_an_outer_route(self):
        for module, branch in (("study_panel", 'name == "study_open" || '),
                               ("eda_project", '"eda_open" | ')):
            key = matrix.HOST + module + ".rs"
            altered = self.src.copy()
            self.assertIn(branch, altered[key])
            altered[key] = altered[key].replace(branch, "", 1)
            with self.assertRaisesRegex(ValueError, "host commands changed"):
                matrix.inventory_scripts(altered)

    def test_host_route_and_button_have_to_reach_the_intended_delegate(self):
        key = matrix.HOST + "lib.rs"
        source = self.src[key]
        wrong = source.replace("self.study_command(line)", "self.eda_command(line)")
        with self.assertRaisesRegex(ValueError, "missing study dispatch"):
            matrix.inventory_scripts({**self.src, key: wrong})
        wrong = source.replace("self.study_command(command)", "self.eda_command(command)")
        with self.assertRaisesRegex(ValueError, "missing StudyCommand delegate"):
            matrix.inventory_ui({**self.src, key: wrong}, matrix.inventory_scripts(self.src))

    def test_local_model_commands_and_v1_stay_distinct(self):
        local = matrix.inventory_model(self.src)
        self.assertEqual(self.rows["local_model"], local)
        self.assertEqual(self.rows["counts"]["local_model_actions"], 7)
        self.assertEqual((local["max_request_bytes"], local["max_commands"]), (1024, 128))
        self.assertEqual(local["actions"]["query"]["scope"], "read_only")
        self.assertEqual(local["actions"]["set_floors"]["required_fields"],
                         ["version", "request_id", "action", "expected_sha256", "floors"])
        self.assertEqual(self.rows["scripts"]["model_set"]["direct_typed_operation"],
                         ["model_agent.set_width", "model_agent.set_floors"])
        self.assertIsNone(self.rows["scripts"]["model_save"]["direct_typed_operation"])
        panel = self.rows["actions"]["ModeUiAction"]["ModelCommand"]
        self.assertEqual(panel["direct_typed_operation"], [
            "model_agent.create", "model_agent.subdivide", "model_agent.undo", "model_agent.redo"])
        self.assertFalse(set(local["actions"]) & set(self.rows["operations"]))

    def test_model_inventory_rejects_misdirected_commands(self):
        key = matrix.HOST + "model_agent.rs"
        for old, new in [('Ok("model_undo"', 'Ok("model_redo"'),
                         ('"undo" => (ModelAction::Undo', '"undo" => (ModelAction::Redo'),
                         ('Self::Undo => "undo"', 'Self::Undo => "redo"')]:
            altered = self.src[key].replace(old, new)
            self.assertNotEqual(altered, self.src[key])
            with self.assertRaisesRegex(ValueError, "model binding undo"):
                matrix.inventory_model({**self.src, key: altered})

    def test_new_script_command_requires_classification(self):
        key = matrix.HOST + "studio_shell/script.rs"
        source = self.src[key].replace('"publish_cad" =>', '"new_cad" =>')
        with self.assertRaisesRegex(ValueError, "new_cad"):
            matrix.inventory_scripts({**self.src, key: source})

    def test_preset_work_is_distinct_from_solver_and_editor(self):
        presets, modes = matrix.inventory_presets(self.src)
        self.assertEqual(self.rows["presets"], presets)
        self.assertEqual(modes["sim"], "Sim")
        self.assertEqual(presets["SimAnalysis"]["workload"], "analytic_preview")
        self.assertEqual(presets["DevSelfHost"]["workload"], "summary")
        self.assertEqual(presets["ImageTexture"]["workload"], "preset_write")

    def test_asset_query_wire_scope_and_identity(self):
        rows = matrix.inventory_operations(self.src[matrix.CORE + "protocol.rs"], self.rows["capabilities"])
        self.assertEqual(rows, self.rows["operations"])
        query = rows["query_asset_db"]
        self.assertEqual(query["scope"], "read_only")
        self.assertIn("kind", query["descriptor_only"])
        self.assertIn("asset_kind", query["wire_only"])
        self.assertIn("report.assets[].uri", query["payload_identity"])
        self.assertEqual(self.rows["capabilities"]["asset_db.query"]["declared_scope"], "scene_mutate")
        self.assertIn("pass_thresholds", rows["run_controlled_comparison"]["spec_fields"])

    def test_missing_provider_result_is_fatal(self):
        with self.assertRaisesRegex(ValueError, "missing execution result"):
            matrix.inventory_providers(self.spec, {})

    def test_partial_capture_cannot_claim_the_full_live_contract(self):
        with self.assertRaisesRegex(ValueError, "full command_matrix suite"):
            matrix.check_runtime_tests(
                "running 1 test\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out")

    def test_reject_numeric_fallback_and_nonnumeric_or_overflowing_metrics(self):
        with self.assertRaisesRegex(ValueError, "boolean software fallback"):
            matrix.check_runtime_report({"is_software_fallback": 0})
        for bad in ("12", True, float("inf"), float("nan")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "finite numeric metrics"):
                matrix.check_runtime_report({"is_software_fallback": False, "metrics": {"time": bad}})

    def test_schema_cannot_disappear(self):
        with self.assertRaisesRegex(ValueError, "UI schema keys"):
            matrix.inventory_fields(self.src[matrix.HOST + "studio_shell/schema.rs"], [], {})

    def test_wire_key_collision_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            matrix.load('{"request_id":"first","request_id":"last"}')

    def test_numeric_zero_cannot_replace_a_boolean_contract_flag(self):
        contract = json.dumps(self.spec)
        altered = contract.replace('"required": false', '"required": 0', 1)
        self.assertNotEqual(altered, contract)
        with self.assertRaisesRegex(ValueError, "live contract differs"):
            matrix.check_contract(matrix.load(altered), self.spec)


if __name__ == "__main__":
    unittest.main()
