use std::fs;
use std::process::Command;

use nodegraph::{Evaluator, KindRegistry, Value};
use procedural::{
    build_graph, each_edge_twice, eval_material, evaluate_building, load_asset, save_asset,
    set_exposed, Asset, Building, Exposed, ScriptError, MAX_FLOORS,
};

const SCRIPT: &str = "material = if floor == 0 then stone else plaster";

fn spec(width: i64, floors: i64) -> Building {
    Building {
        width,
        depth: 8,
        floor_height: 3,
        floors,
        script: SCRIPT.into(),
    }
}

#[test]
fn graph_building_matches_oracle_and_skips_clean_branch() {
    let mesh = evaluate_building(&spec(10, 3)).unwrap();
    assert_eq!(mesh.verts.len(), 3 * 8);
    assert_eq!(mesh.tris.len(), 3 * 12);
    assert!(each_edge_twice(&mesh));
    assert_eq!(mesh.floor.iter().filter(|f| **f == 0).count(), 12);
    assert_eq!(mesh.floor.iter().filter(|f| **f == 2).count(), 12);
    assert!(mesh.material.iter().take(12).all(|m| m == "stone"));
    assert!(mesh.material.iter().skip(12).all(|m| m == "plaster"));
    assert!(mesh.verts.iter().any(|v| *v == [0, 0, 0]));
    assert!(mesh.verts.iter().any(|v| *v == [10, 9, 8]));

    let mut reg = KindRegistry::new();
    procedural::register(&mut reg);
    let (mut g, _) = build_graph(&reg, &spec(10, 1)).unwrap();
    let other = g.add_node(&reg, "box", 0.0, 4.0).unwrap();
    g.set_param(&reg, other, "w", Value::Int(4)).unwrap();
    g.set_param(&reg, other, "d", Value::Int(4)).unwrap();
    g.set_param(&reg, other, "h", Value::Int(4)).unwrap();
    let mut ev = Evaluator::new();
    ev.evaluate(&mut g, &reg, 3, "out").unwrap();
    ev.evaluate(&mut g, &reg, other, "out").unwrap();
    let before = ev.calls;
    g.set_param(&reg, 1, "w", Value::Int(12)).unwrap();
    ev.evaluate(&mut g, &reg, 3, "out").unwrap();
    ev.evaluate(&mut g, &reg, other, "out").unwrap();
    assert_eq!(ev.calls - before, 3, "box, repeat, and tag; the other box stays cached");
    match ev.cached(other).unwrap()[0].clone() {
        Value::Blob { bytes, .. } => {
            let m = procedural::decode(&bytes).unwrap();
            assert!(m.verts.iter().any(|v| v[0] == 4));
        }
        _ => panic!(),
    }
}

#[test]
fn move_shifts_integer_coordinates() {
    let mut reg = KindRegistry::new();
    procedural::register(&mut reg);
    let mut g = nodegraph::Graph::new("graph");
    let b = g.add_node(&reg, "box", 0.0, 0.0).unwrap();
    let m = g.add_node(&reg, "move", 1.0, 0.0).unwrap();
    g.set_param(&reg, m, "dx", Value::Int(5)).unwrap();
    g.connect(&reg, b, "out", m, "mesh").unwrap();
    let mut ev = Evaluator::new();
    match ev.evaluate(&mut g, &reg, m, "out").unwrap() {
        Value::Blob { bytes, .. } => {
            let mesh = procedural::decode(&bytes).unwrap();
            assert!(mesh.verts.iter().any(|v| *v == [5, 0, 0]));
            assert!(!mesh.verts.iter().any(|v| *v == [0, 0, 0]));
        }
        _ => panic!(),
    }
}

#[test]
fn asset_round_trip_in_a_fresh_process() {
    let dir = std::env::temp_dir().join(format!("proc-asset-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    let mut reg = KindRegistry::new();
    procedural::register(&mut reg);
    let (g, out) = build_graph(&reg, &spec(10, 2)).unwrap();
    let box_id = g.nodes().find(|n| n.type_name == "box").unwrap().id;
    let rep_id = g.nodes().find(|n| n.type_name == "repeat").unwrap().id;
    let asset = Asset {
        graph: g,
        output: out,
        exposed: vec![
            Exposed {
                name: "width".into(),
                node: box_id,
                param: "w".into(),
            },
            Exposed {
                name: "floors".into(),
                node: rep_id,
                param: "count".into(),
            },
        ],
    };
    let path = dir.join("building.bsa");
    save_asset(&path, &asset).unwrap();
    let loaded = load_asset(&path).unwrap();
    assert_eq!(loaded.output, out);
    assert_eq!(loaded.exposed.len(), 2);
    let exe = env!("CARGO_BIN_EXE_node36_check");
    let outp = Command::new(exe)
        .args(["--case", "asset", "--dir", dir.to_str().unwrap(), "--width", "20"])
        .output()
        .unwrap();
    let text = String::from_utf8(outp.stdout).unwrap();
    assert!(outp.status.success(), "{text} {}", String::from_utf8_lossy(&outp.stderr));
    assert!(text.contains("NODE36 asset PASS width=20 verts=16 tris=24"), "{text}");
    let mut again = load_asset(&path).unwrap();
    set_exposed(&mut again, &reg, "width", 6).unwrap();
    let mut ev = Evaluator::new();
    match ev.evaluate(&mut again.graph, &reg, again.output, "out").unwrap() {
        Value::Blob { bytes, .. } => {
            let mesh = procedural::decode(&bytes).unwrap();
            assert!(mesh.verts.iter().any(|v| v[0] == 6));
            assert!(!mesh.verts.iter().any(|v| v[0] == 20));
        }
        _ => panic!(),
    }
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn a_double_dot_without_a_slash_is_forbidden() {
    // `../secret` is rejected by the `/` check before the `..` check. This string has no slash.
    assert_eq!(eval_material("material = a..b", 0), Err(ScriptError::Forbidden));
}

#[test]
fn script_and_bad_inputs_are_named() {
    assert_eq!(eval_material(SCRIPT, 0).unwrap(), "stone");
    assert_eq!(eval_material(SCRIPT, 2).unwrap(), "plaster");
    assert_eq!(eval_material("material = ../secret", 0), Err(ScriptError::Forbidden));
    assert!(evaluate_building(&spec(0, 1)).is_err());
    assert!(evaluate_building(&spec(10, MAX_FLOORS + 1)).is_err());
    let dir = std::env::temp_dir().join(format!("proc-bad-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    fs::write(dir.join("building.bsa"), "nope\n").unwrap();
    assert!(load_asset(&dir.join("building.bsa")).is_err());
    let _ = fs::remove_dir_all(&dir);
}
