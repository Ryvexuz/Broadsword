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
