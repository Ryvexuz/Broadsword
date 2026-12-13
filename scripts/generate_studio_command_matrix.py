"""Build or compare the Studio inventory against a fresh command_matrix test transcript.

Run from the Broadsword root. See docs/stage7/CAPABILITY_CONTRACT_SPEC.md for capture.
This inventory covers the Studio host, not the separate Broadsword runner MCP.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
FORGE = ROOT / "projects/forge"
DOCS = ROOT / "docs/stage7"
SPEC = DOCS / "CAPABILITY_CONTRACT_SPEC.json"
OUTPUT = DOCS / "STUDIO_COMMAND_MATRIX.json"
HOST = "host/desktop-studio/src/"
CORE = "core/agent-api/src/"

# The script has two interpreters. Host-only commands do not run on a bare StudioWorkspace.
WORKSPACE = {
    "switch_mode": "mode", "set_theme": "theme", "rebind_key": "key action",
    "focus_asset": "uri x y z", "create_asset": "uri kind payload...",
    "publish_cad": "part_id lx ly lz material",
    "attach_fem": "part_id von_mises_pa sf disp_m freq_hz",
    "run_studio": "studio", "set_audio_fx": "effect", "build_level": "brief...",
}
APP = {
    "load_session": "path", "save_session": "path", "package_game": "directory",
    "set_nodegraph": "blend solid", "set_biome": "biome",
    "model_new": "", "model_set": "width|floors value", "model_subdivide": "count",
    "model_dab": "x y z radius strength pressure", "model_save": "[path]",
    "model_open": "[path]", "model_show": "", "model_hide": "",
    "model_undo": "", "model_redo": "",
    "graph_new": "", "graph_abort": "", "graph_assign": "out solid",
    "graph_add": "name x y parameters...", "graph_disconnect": "to port",
    "graph_connect": "from to port", "graph_rewire": "from to port",
    "graph_set": "node value|factor number", "graph_undo": "", "graph_redo": "",
}
QUERIES = {
    "mode": "", "theme": "", "audio_fx": "", "core_copies": "", "asset_count": "",
    "camera": "", "selected": "", "key": "binding", "asset_version": "uri",
    "part_mass": "part_id", "part_sf": "part_id",
}
APP_QUERIES = {"biome", "nodegraph", "graph", "model"}

# Related behavior does not establish identical edits or shared state.
RELATED = {
    "SelectStudio": "switch_mode", "FunctionKey": "switch_mode", "RunPreset": "run_studio",
    "CycleBiome": "set_biome", "GeoCycleBiome": "set_biome",
    "QuickSaveSession": "save_session", "QuickLoadSession": "load_session",
    "PackagePortableGame": "package_game", "GeoPackageGame": "package_game",
    "AudioCycleMasterFx": "set_audio_fx", "ImageCycleProcSolid": "set_nodegraph",
    "ImageProcUndo": "graph_undo", "ImageProcRedo": "graph_redo",
    "Undo": "model_undo", "Redo": "model_redo",
}
PRESETS = {
    "Dcc": ("preview", "Bind a DCC material preview"),
    "ImageTexture": ("preset_write", "Commit paint, adding a center dab to an empty canvas"),
    "Cad": ("preset_write", "Publish STEP, fixed motor mount metadata and G-code"),
    "Media": ("preset_write", "Export the edit decision list"),
    "Audio": ("preset_write", "Synthesize a master WAV"),
    "SimAnalysis": ("analytic_preview", "Euler-Bernoulli beam summary without 3D FEM or CFD"),
    "DevSelfHost": ("summary", "Record workspace counters and edit state"),
    "Eda": ("preset_write", "Export Gerber and drill data"),
    "Geo": ("preset_write", "Generate a terrain level and contour SVG"),
}
# Wire operation -> capability (None means discovery or a parameterized provider),
# result payload and useful identity fields in that payload.
OPERATIONS = {
    "inspect_capabilities": (None, "capabilities", "registry.capabilities"),
    "configure_scene": ("scenes.configure", "scene_configured", "entity_id asset_id version"),
    "configure_material": ("materials.configure", "material_configured", "entity_id material_name asset_id"),
    "configure_lighting": ("lighting.configure", "lighting_configured", "light_id asset_id"),
    "invoke_render": ("rendering.invoke_headless", "render_completed", "metrics.output_uri metrics.output_sha256"),
    "invoke_enhancement": ("enhancement.upscale_or_enhance", "enhancement_completed", "metrics.output_uri metrics.output_sha256"),
    "run_controlled_comparison": ("visual_eval.compare", "comparison_completed", "report.comparison_id"),
    "query_asset_db": ("asset_db.query", "asset_query_completed", "report.assets[].id report.assets[].uri"),
    "invoke_backend": (None, "backend_completed", "report.capability_id report.backend_id report.action report.output_uri"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(actual, expected, what):
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    require(not missing and not extra, f"{what} changed, missing {missing}, unexpected {extra}")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"non-JSON numeric value {value}")


def load(text):
    return json.loads(text, object_pairs_hook=unique, parse_constant=reject_constant)


def between(text, start, end):
    require(start in text and end in text.split(start, 1)[1], f"missing source block {start}")
    return text.split(start, 1)[1].split(end, 1)[0]


def variants(source, name):
    block = between(source, f"pub enum {name} {{", "\n}")
    entries = re.split(r"^    ([A-Z]\w*)", re.sub(r"//[^\n]*", "", block), flags=re.M)
    rows = {key: " ".join(fields.split()).rstrip(",")
            for key, fields in zip(entries[1::2], entries[2::2])}
    require(rows and len(entries) == len(rows) * 2 + 1 and not entries[0].strip(),
            f"cannot enumerate {name}")
    return rows


def check_contract(live, spec):
    # Python equality treats zero and false as equal. Preserve JSON types.
    require(json.dumps(live, sort_keys=True, allow_nan=False)
            == json.dumps(spec, sort_keys=True, allow_nan=False),
            "live contract differs from CAPABILITY_CONTRACT_SPEC.json")


def parse_runtime(text, spec):
    require(text.count("API01_CONTRACT_BEGIN") == text.count("API01_CONTRACT_END") == 1,
            "expected one live provider export")
    summary = re.findall(r"^test result: (.*)$", text, re.M)
    require(len(summary) == 1 and re.match(
        r"ok\. [1-9]\d* passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\b", summary[0]),
        "need a full passing command_matrix transcript")
    live = load(between(text, "API01_CONTRACT_BEGIN", "API01_CONTRACT_END"))
    check_contract(live, spec)
    ui = [load(s) for s in re.findall(r"^API01_UI=(.+)$", text, re.M)]
    observed = {}
    for backend, body in re.findall(r"^API01_RESULT=(\S+) (.+)$", text, re.M):
        response = load(body)
        require(response["request_id"] == "api01" and response["schema_version"] == spec["schema_version"],
                "unmatched request ID or schema version")
        if response["status"] == "error":
            require(backend == "embree4" and response["error"]["code"] == "unsupported_capability",
                    "unexpected execution failure")
            key = ("rendering.invoke_headless", backend, "trace_rt_scene")
            result = {"status": "unavailable"}
        else:
            require(response["status"] == "ok" and response["error"] is None and
                    response["payload"]["kind"] == "backend_completed",
                    "missing execution report")
            report = response["payload"]["report"]
            key = (report["capability_id"], backend, report["action"])
            require(report["backend_id"] == backend, "mismatched backend identity")
            result = {
                "status": "executed", "label": report["backend_label"],
                "software_fallback": report["is_software_fallback"],
                "output_uri": report["output_uri"], "metrics": sorted(report["metrics"]),
                "details": sorted(report["details"]),
            }
        require(key not in observed, f"duplicate provider result {key}")
        observed[key] = result
    require(len(observed) == text.count("API01_RESULT=") and len(ui) == text.count("API01_UI="),
            "malformed runtime line")
    return ui, observed


def inventory_providers(spec, observed):
    providers, capabilities = [], {}
    expected = set()
    for cap, entry in spec["capabilities"].items():
        desc = entry["descriptor"]
        installed = entry["provider_contracts"]
        declared = {b["id"] for b in desc["backends"]}
        require(set(installed) <= declared, f"undeclared provider in {cap}")
        capabilities[cap] = {
            "declared_scope": desc["permission"]["scope"],
            "descriptor_fields": [p["name"] for p in desc["parameters"]],
            "registered": sorted(installed),
            "without_generic_provider": sorted(declared - set(installed)),
        }
        for backend, contract in installed.items():
            require((contract["capability_id"], contract["backend_id"]) == (cap, backend),
                    f"provider identity mismatch for {backend}")
            for action in contract["actions"]:
                key = (cap, backend, action)
                expected.add(key)
                require(key in observed, f"missing execution result for {key}")
                result = observed[key]
                shape = contract["output_shape"]
                differences = {}
                if result["status"] == "executed":
                    require(bool(result["output_uri"]) == shape["produces_output_uri"],
                            f"reported output disagrees with contract for {key}")
                    require(not result["output_uri"] or contract["permission"]["scope"] != "read_only",
                            f"read-only provider published an asset for {key}")
                    for name in ("metrics", "details"):
                        advertised = {p["name"] for p in shape[name]}
                        actual = set(result[name])
                        if actual != advertised:
                            differences[name] = {"missing": sorted(advertised-actual), "extra": sorted(actual-advertised)}
                providers.append({
                    "capability": cap, "backend": backend, "action": action,
                    "scope": contract["permission"]["scope"],
                    "required": [p["spec"]["name"] for p in contract["parameters"] if p["spec"]["required"]],
                    "inputs": {p["spec"]["name"]: p["spec"]["param_type"] for p in contract["parameters"]},
                    "observed_default_call": result, "shape_gaps": differences,
                })
    same(observed, expected, "provider results")
    require(len(capabilities) == spec["capability_count"] and
            sum(len(c["registered"]) for c in capabilities.values()) == spec["provider_count"],
            "contract totals disagree with provider rows")
    return providers, capabilities


# This adapter operates on the live Model panel. It does not extend AgentRequest.
MODEL_ACTIONS = {
    "Create": ("create", "", "model_new"),
    "Query": ("query", "", "query model"),
    "SetWidth": ("set_width", "(f64)", "model_set width {width}"),
    "SetFloors": ("set_floors", "(u32)", "model_set floors {floors}"),
    "Subdivide": ("subdivide", "(u32)", "model_subdivide {levels}"),
    "Undo": ("undo", "", "model_undo"),
    "Redo": ("redo", "", "model_redo"),
}


def inventory_model(src):
    source = src[HOST + "model_agent.rs"]
    typed = variants(source, "ModelAction")
    names = between(source, "pub fn name(self)", "fn command(self)")
    mapping = between(source, "fn command(self)", "pub struct ModelRequest")
    parser = between(source, 'match text("action")?', "for k in fields.keys()")
    same(typed, MODEL_ACTIONS, "model action variants")
    same(re.findall(r'^            "(\w+)" =>', parser, re.M),
         [v[0] for v in MODEL_ACTIONS.values()], "model JSON actions")
    rows = {}
    for variant, (name, fields, command) in MODEL_ACTIONS.items():
        branch = rf'Self::{variant}\b[^=]*=>\s*'
        require(typed[variant] == fields and re.search(branch + f'"{name}"', names)
                and re.search(rf'"{name}" => \(\s*ModelAction::{variant}\b', parser)
                and re.search(branch + r'(?:\{\s*)?Ok\((?:format!\()?"' + re.escape(command) + '"', mapping),
                f"review model binding {name}")
        args = ["version", "request_id", "action"]
        if name not in ("create", "query"):
            args.append("expected_sha256")
        args.extend(re.findall(r"\{(\w+)\}", command))
        rows[name] = {"variant": variant, "typed_fields": fields, "editor_command": command,
                      "scope": "read_only" if name == "query" else "scene_mutate",
                      "required_fields": args}
    receipt = between(source, "pub struct ModelReceipt {", "\n}")
    return {"actions": rows, "receipt_fields": re.findall(r"pub (\w+):", receipt),
            "max_commands": int(between(source, "const MAX_COMMANDS: usize = ", ";")),
            "max_request_bytes": int(between(source, "const MAX_REQUEST_BYTES: usize = ", ";"))}


def local_model_ids(cmd):
    ids = ["model_agent." + name for name, _, command in MODEL_ACTIONS.values()
           if command == cmd or command.startswith(cmd + " ")]
    return ids or None


def inventory_scripts(src):
    script = src[HOST + "studio_shell/script.rs"]
    wrapper = between(src[HOST + "lib.rs"], "pub fn run_script_text(", "Ok(out)")
    shell = between(script, "match op {", "output.executed_commands")
    same(re.findall(r'^            "(\w+)" =>', shell, re.M), {*WORKSPACE, "query"}, "workspace commands")
    same(re.findall(r'^        "(\w+)" =>', script.split("fn eval_query(", 1)[1], re.M),
         QUERIES, "workspace queries")
    host = set(re.findall(r'^                "(\w+)"(?: if[^\n]+)? =>', wrapper, re.M))
    for prefix, name in [("model", "model_editor"), ("graph", "material_graph")]:
        host.update(re.findall(fr'"({prefix}_[a-z]+)"', src[HOST + name + ".rs"]))
    same(host, {*APP, "query"}, "host commands")
    subjects = re.findall(r'\["query", "(\w+)"\]|"query" if .*tokens\[1\] == "(\w+)"', wrapper)
    same([a or b for a, b in subjects], APP_QUERIES, "host queries")

    rows = {}
    for table, app_only, query in [(WORKSPACE, False, False), (APP, True, False),
                                   (QUERIES, False, True), (dict.fromkeys(APP_QUERIES, ""), True, True)]:
        for name, args in table.items():
            cmd = "query " + name if query else name
            rows[cmd] = {"arguments": args, "host_only": app_only,
                         "result": "query_text" if query else "command_count",
                         "direct_typed_operation": local_model_ids(cmd)}
    rows["attach_fem"]["limitation"] = "Attaches supplied values without solving"
    rows["graph_add"]["result"] = "node_id_as_query_text"
    rows["build_level"]["limitation"] = "Publishes a summary at level://scripted/latest without editable entities"
    rows["run_studio"]["limitation"] = "Publishes an artifact, see presets for actual workload"
    return rows


def inventory_presets(src):
    studios = src[HOST + "studio_shell/studios.rs"]
    script = src[HOST + "studio_shell/script.rs"]
    same(variants(studios, "StudioId"), PRESETS, "preset names")
    modes = re.findall(r'"(\w+)" => Ok\(StudioMode::(\w+)\)', script)
    same(dict(modes).values(), variants(src[HOST + "studio_shell/shell.rs"], "StudioMode"), "mode names")
    aliases = {studio: re.findall(r'"(\w+)"', args)
               for args, studio in re.findall(r'^        (.+?) => Ok\(StudioId::(\w+)\)', script, re.M)}
    same(aliases, PRESETS, "run_studio aliases")
    rows = {}
    for studio, node, mode in re.findall(
            r'id: StudioId::(\w+),\s+roadmap_node: "([^"]+)",\s+title: "[^"]+",\s+default_mode: StudioMode::(\w+)',
            studios):
        category, description = PRESETS[studio]
        rows[studio] = {"roadmap_node": node, "default_mode": mode, "arguments": aliases[studio],
                        "workload": category, "effect": description, "rust_result": "artifact_uri"}
    same(rows, PRESETS, "presets")
    return rows, dict(modes)


def inventory_ui(src, scripts):
    actions = {}
    modes = src[HOST + "modes_ui.rs"]
    controls = between(modes, "const MODEL_CONTROLS:", "\n];")
    commands = re.findall(r'"(model_[^"]+)"', controls)
    require(commands and all(c.split()[0] in scripts for c in commands), "model control without a script")
    require(set(RELATED.values()) <= scripts.keys(), "unknown script in related action")
    dispatch = src[HOST + "lib.rs"]
    for enum, source in [("HostEvent", "win32_host.rs"), ("ModeUiAction", "modes_ui.rs"),
                         ("StudioAction", "studio_shell/studios.rs")]:
        actions[enum] = {}
        for key, fields in variants(src[HOST + source], enum).items():
            actions[enum][key] = {
                "arguments": fields, "named_in_host_lib": f"{enum}::{key}" in dispatch,
                "related_script": RELATED.get(key),
                "shared_script_lines": commands if key == "ModelCommand" else [],
                "direct_typed_operation": [
                    op for command in commands
                    for op in (local_model_ids(command.split()[0]) or [])
                ] if key == "ModelCommand" else None,
            }
    same(set(RELATED) & set().union(*actions.values()), RELATED, "related actions")
    return actions


def inventory_operations(protocol, capabilities):
    allowed = between(protocol, "let fields: &[&str] = match kind {", "check_keys(map, fields)?;")
    inputs = {op: re.findall(r'"(\w+)"', args)
              for op, args in re.findall(r'"(\w+)" => &\[(.*?)\]', allowed, re.S)}
    same(inputs, OPERATIONS, "wire operations")
    response = between(protocol, "impl ResponsePayload {", "pub fn from_json_value(")
    kinds = re.findall(r'"kind"\.into\(\),\s*JsonValue::String\("(\w+)"', response)
    same(kinds, [item[1] for item in OPERATIONS.values()], "wire payloads")
    typed = variants(protocol, "AgentOperation")
    require(len(typed) == len(inputs), "new typed agent operation")
    rows = {}
    for op, (cap, result, identifiers) in OPERATIONS.items():
        require(inputs[op][0] == "kind", f"missing discriminator for {op}")
        fields = inputs[op][1:]
        rust_name = "".join(w.capitalize() for w in op.split("_"))
        scope = capabilities[cap]["declared_scope"] if cap else "read_only"
        if op == "query_asset_db":
            scope = "read_only"
        if op == "invoke_backend":
            scope = "per_provider"
        row = {"capability": cap, "scope": scope, "wire_fields": fields,
               "typed_fields": typed[rust_name],
               "payload_kind": result, "payload_identity": identifiers.split()}
        if cap:
            descriptor = set(capabilities[cap]["descriptor_fields"])
            row["descriptor_only"] = sorted(descriptor - set(fields))
            row["wire_only"] = sorted(set(fields) - descriptor)
        if op == "run_controlled_comparison":
            spec = between(protocol, "impl ControlledComparisonSpec {", "let roi_crop = match")
            row["spec_fields"] = re.findall(r'"(\w+)"', between(spec, "check_keys(map, &[", "])?;"))
        rows[op] = row
    return rows


def inventory_fields(source, ui, capabilities):
    expected = []
    for group in source.split("studio: StudioId::")[1:]:
        studio = group.split(",")[0]
        pipeline = between(group, 'pipeline_id: "', '"')
        for key in re.findall(r'name: "(\w+)"', group):
            expected.append((studio, pipeline, key))
    actual = [(field["studio"], field["pipeline_id"], field["field"]["name"]) for field in ui]
    require(actual == expected and len(set(actual)) == len(actual), "UI schema keys disagree with source")
    rows = {}
    for entry in ui:
        pipeline = entry["pipeline_id"]
        row = rows.setdefault(pipeline, {"studio": entry["studio"], "fields": {},
                                        "registered_capability": pipeline in capabilities})
        field = entry["field"]
        declared = capabilities.get(pipeline, {}).get("descriptor_fields", [])
        row["fields"][field["name"]] = {
            "type": field["param_type"], "widget": entry["widget"], "required": field["required"],
            "default": entry["default"], "same_pipeline_and_field": field["name"] in declared,
        }
    return rows


def sources():
    paths = [CORE + "protocol.rs", CORE + "lib.rs"]
    paths.extend(HOST + name + ".rs" for name in (
        "lib", "modes_ui", "win32_host", "studio_shell/schema", "studio_shell/studios",
        "studio_shell/shell", "studio_shell/script", "material_graph", "model_editor", "model_agent"))
    return {path: (FORGE / path).read_text(encoding="utf-8") for path in paths}


def build(text, spec, src):
    ui, observed = parse_runtime(text, spec)
    providers, caps = inventory_providers(spec, observed)
    scripts = inventory_scripts(src)
    actions = inventory_ui(src, scripts)
    local_model = inventory_model(src)
    presets, modes = inventory_presets(src)
    operations = inventory_operations(src[CORE + "protocol.rs"], caps)
    fields = inventory_fields(src[HOST + "studio_shell/schema.rs"], ui, caps)
    # The local adapter does not add any generic AgentRequest operations.
    for path, source in src.items():
        if path.startswith(HOST):
            require(not re.search(r"\b(?:AgentOperation::|AgentRequest::|execute_agent_request\(|dispatch_backend\()",
                                  source), f"review new direct agent binding in {path}")
    return {
        "schema": "studio-command-matrix-v1",
        "contract_sorted_json_sha256": hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(),
        "interpretation": {
            "host": "Desktop Studio with its local AgentSession and CapabilityPipeline",
            "scripts": "DesktopStudioApp.run_script_text includes studio_shell.exec_script. Sequential, no transaction or AgentSession permissions.",
            "actions": "UI event variants and Rust StudioAction helpers. Related scripts can have different targets, arguments and effects.",
            "local_model": "model_agent actions target the live Model panel through ModelAgent. See required fields and host scope. No file commands.",
            "null": "No direct binding identified. Similar workflows may exist through other commands.",
            "provider_calls": "One explicit invoke_backend call per action with default inputs in a fresh session. Availability is local.",
            "scopes": "Declared permission metadata or operation-specific access. Policy enforcement requires separate tests.",
            "fields": "Differences compare exact names at the same level. Typed nesting and aggregate descriptors can differ by design.",
            "response": "AgentResponse.request_id correlates replies. Payload fields identify returned objects, not necessarily durable assets.",
        },
        "counts": {
            **{enum: len(rows) for enum, rows in actions.items()},
            "script_commands": sum(not name.startswith("query ") for name in scripts),
            "script_queries": sum(name.startswith("query ") for name in scripts),
            "local_model_actions": len(local_model["actions"]),
            "ui_fields": len(ui), "ui_pipelines": len(fields), "wire_operations": len(operations),
            "capabilities": len(caps), "registered_provider_actions": len(providers),
            "executed_provider_actions": sum(row["observed_default_call"]["status"] == "executed" for row in providers),
            "presets": len(presets), "modes": len(modes),
        },
        "local_model": local_model,
        "actions": actions, "scripts": scripts, "presets": presets, "mode_arguments": modes,
        "ui_pipelines": fields, "operations": operations, "capabilities": caps, "providers": providers,
        "request_fields": re.findall(r'pub (\w+):', between(src[CORE + "protocol.rs"],
                                                             "pub struct AgentRequest {", "\n}")),
        "rust_only_agent_commands": sorted(variants(src[CORE + "lib.rs"], "CommandKind")),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True, help="Full command_matrix test transcript")
    parser.add_argument("--write", action="store_true", help="Replace the checked-in matrix after validation")
    args = parser.parse_args()
    raw = args.runtime.read_bytes()
    text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    matrix = build(text, load(SPEC.read_text(encoding="utf-8")), sources())
    output = json.dumps(matrix, indent=2, sort_keys=True) + "\n"
    if args.write:
        OUTPUT.write_bytes(output.encode())
    elif OUTPUT.read_text(encoding="utf-8") != output:
        raise ValueError("Studio matrix differs. Inspect source, contract and installed provider differences before --write")
    print(json.dumps(matrix["counts"], sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, IndexError, TypeError) as exc:
        sys.exit(f"Studio inventory failed: {exc}")
