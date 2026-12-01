use std::fs;
use std::path::PathBuf;

use nodegraph::{
    check_rel_path, load_asset, register_image, register_math, save_asset, Evaluator, Export,
    Graph, KindRegistry, NodeError, Value, ValueType, MAX_ASSET_DEPTH,
};

fn reg_at(dir: &std::path::Path, math: bool) -> KindRegistry {
    let mut reg = KindRegistry::new();
    if math {
        register_math(&mut reg);
    } else {
        register_image(&mut reg);
    }
    reg.asset_base = dir.to_path_buf();
    reg
}

fn scratch(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("nodegraph-{name}-{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    dir
}

fn const_asset(dir: &std::path::Path, file: &str, value: f64) {
    let reg = reg_at(dir, true);
    let mut g = Graph::new("subgraph");
    let id = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    g.set_param(&reg, id, "value", Value::F64(value)).unwrap();
    g.add_export(Export {
        name: "out".into(),
        node: id,
        port: "out".into(),
        input: false,
        ty: ValueType::F64,
    })
    .unwrap();
    let _ = g.take_dirty_roots();
    save_asset(&dir.join(file), &g).unwrap();
}

fn inc_asset(dir: &std::path::Path, file: &str) {
    let reg = reg_at(dir, true);
    let mut g = Graph::new("subgraph");
    let input = g.add_node(&reg, "input", 0.0, 0.0).unwrap();
    let inc = g.add_node(&reg, "inc", 1.0, 0.0).unwrap();
    g.connect(&reg, input, "out", inc, "a").unwrap();
    g.add_export(Export {
        name: "v".into(),
        node: input,
        port: "out".into(),
        input: true,
        ty: ValueType::F64,
    })
    .unwrap();
    g.add_export(Export {
        name: "out".into(),
        node: inc,
        port: "out".into(),
        input: false,
        ty: ValueType::F64,
    })
    .unwrap();
    let _ = g.take_dirty_roots();
    save_asset(&dir.join(file), &g).unwrap();
}

#[test]
fn subgraph_asset_round_trip_byte_identical() {
    let dir = scratch("round");
    inc_asset(&dir, "inc.bsg");
    let golden = include_str!("fixtures/asset_inc_v1.bsg");
    let text = fs::read_to_string(dir.join("inc.bsg")).unwrap();
    assert_eq!(text, golden);
    let reg = reg_at(&dir, true);
    let loaded = load_asset(&reg, "inc.bsg").unwrap();
    assert_eq!(nodegraph::write_graph(&loaded).unwrap(), golden);
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn subgraph_asset_rejects_unknown_version() {
    let dir = scratch("ver");
    fs::write(dir.join("bad.bsg"), "schema=2\nkind=subgraph\nnodes\nedges\nexports\n").unwrap();
    let reg = reg_at(&dir, true);
    let err = load_asset(&reg, "bad.bsg").unwrap_err();
    assert!(matches!(err, NodeError::Asset(ref s) if s.contains("version")));
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn subgraph_instance_equals_inlined() {
    let dir = scratch("inline");
    inc_asset(&dir, "inc.bsg");
    let reg = reg_at(&dir, true);
    let mut inst = Graph::new("graph");
    let c = inst.add_node(&reg, "const", 0.0, 0.0).unwrap();
    inst.set_param(&reg, c, "value", Value::F64(3.0)).unwrap();
    let node = inst.add_node(&reg, "instance", 1.0, 0.0).unwrap();
    inst.set_param(&reg, node, "asset", Value::Text("inc.bsg".into()))
        .unwrap();
    inst.connect(&reg, c, "out", node, "v").unwrap();
    let mut ev = Evaluator::new();
    let via = ev.evaluate(&mut inst, &reg, node, "out").unwrap();

    let mut plain = Graph::new("graph");
    let c = plain.add_node(&reg, "const", 0.0, 0.0).unwrap();
    plain.set_param(&reg, c, "value", Value::F64(3.0)).unwrap();
    let inc = plain.add_node(&reg, "inc", 1.0, 0.0).unwrap();
    plain.connect(&reg, c, "out", inc, "a").unwrap();
    let mut ev = Evaluator::new();
    let direct = ev.evaluate(&mut plain, &reg, inc, "out").unwrap();
    assert_eq!(via, direct);

    let mut reg = reg_at(&dir, false);
    let mut g = Graph::new("subgraph");
    let input = g.add_node(&reg, "input", 0.0, 0.0).unwrap();
    g.set_param(&reg, input, "ty", Value::Text("image".into()))
        .unwrap();
    let inv = g.add_node(&reg, "invert", 1.0, 0.0).unwrap();
    g.connect(&reg, input, "out", inv, "a").unwrap();
    g.add_export(Export {
        name: "v".into(),
        node: input,
        port: "out".into(),
        input: true,
        ty: ValueType::Image,
    })
    .unwrap();
    g.add_export(Export {
        name: "out".into(),
        node: inv,
        port: "out".into(),
        input: false,
        ty: ValueType::Image,
    })
    .unwrap();
    let _ = g.take_dirty_roots();
    save_asset(&dir.join("inv.bsg"), &g).unwrap();
    reg.asset_base = dir.clone();
    let mut inst = Graph::new("graph");
    let solid = inst.add_node(&reg, "solid", 0.0, 0.0).unwrap();
    inst.set_param(&reg, solid, "value", Value::F64(0.25)).unwrap();
    let node = inst.add_node(&reg, "instance", 1.0, 0.0).unwrap();
    inst.set_param(&reg, node, "asset", Value::Text("inv.bsg".into()))
        .unwrap();
    inst.connect(&reg, solid, "out", node, "v").unwrap();
    let mut ev = Evaluator::new();
    let via = ev.evaluate(&mut inst, &reg, node, "out").unwrap();
    let mut plain = Graph::new("graph");
    let solid = plain.add_node(&reg, "solid", 0.0, 0.0).unwrap();
    plain.set_param(&reg, solid, "value", Value::F64(0.25)).unwrap();
    let inv = plain.add_node(&reg, "invert", 1.0, 0.0).unwrap();
    plain.connect(&reg, solid, "out", inv, "a").unwrap();
    let mut ev = Evaluator::new();
    let direct = ev.evaluate(&mut plain, &reg, inv, "out").unwrap();
    assert_eq!(via, direct);
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn subgraph_instances_have_independent_caches() {
    let dir = scratch("cache");
    inc_asset(&dir, "inc.bsg");
    let reg = reg_at(&dir, true);
    let mut g = Graph::new("graph");
    let a = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    let b = g.add_node(&reg, "const", 0.0, 1.0).unwrap();
    g.set_param(&reg, a, "value", Value::F64(3.0)).unwrap();
    g.set_param(&reg, b, "value", Value::F64(7.0)).unwrap();
    let i1 = g.add_node(&reg, "instance", 2.0, 0.0).unwrap();
    let i2 = g.add_node(&reg, "instance", 2.0, 1.0).unwrap();
    g.set_param(&reg, i1, "asset", Value::Text("inc.bsg".into()))
        .unwrap();
    g.set_param(&reg, i2, "asset", Value::Text("inc.bsg".into()))
        .unwrap();
    g.connect(&reg, a, "out", i1, "v").unwrap();
    g.connect(&reg, b, "out", i2, "v").unwrap();
    let mut ev = Evaluator::new();
    ev.evaluate(&mut g, &reg, i1, "out").unwrap();
    ev.evaluate(&mut g, &reg, i2, "out").unwrap();
    let c1 = ev.inner_calls(i1);
    let c2 = ev.inner_calls(i2);
    assert!(c1 >= 2, "{c1}");
    assert!(c2 >= 2, "{c2}");
    g.set_param(&reg, a, "value", Value::F64(5.0)).unwrap();
    ev.evaluate(&mut g, &reg, i1, "out").unwrap();
    ev.evaluate(&mut g, &reg, i2, "out").unwrap();
    assert!(ev.inner_calls(i1) > c1);
    assert_eq!(ev.inner_calls(i2), c2);
    match ev.evaluate(&mut g, &reg, i1, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 6.0),
        other => panic!("{other:?}"),
    }
    match ev.evaluate(&mut g, &reg, i2, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 8.0),
        other => panic!("{other:?}"),
    }
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn subgraph_asset_change_dirties_all_instances() {
    let dir = scratch("reload");
    const_asset(&dir, "box.bsg", 1.0);
    let reg = reg_at(&dir, true);
    let mut g = Graph::new("graph");
    let side = g.add_node(&reg, "const", 0.0, 2.0).unwrap();
    g.set_param(&reg, side, "value", Value::F64(9.0)).unwrap();
    let i1 = g.add_node(&reg, "instance", 0.0, 0.0).unwrap();
    let i2 = g.add_node(&reg, "instance", 1.0, 0.0).unwrap();
    g.set_param(&reg, i1, "asset", Value::Text("box.bsg".into()))
        .unwrap();
    g.set_param(&reg, i2, "asset", Value::Text("box.bsg".into()))
        .unwrap();
    let mut ev = Evaluator::new();
    ev.evaluate(&mut g, &reg, i1, "out").unwrap();
    ev.evaluate(&mut g, &reg, i2, "out").unwrap();
    ev.evaluate(&mut g, &reg, side, "out").unwrap();
    const_asset(&dir, "box.bsg", 5.0);
    nodegraph::invalidate_asset(&mut ev, &g, "box.bsg");
    let before = ev.calls;
    match ev.evaluate(&mut g, &reg, i1, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 5.0),
        other => panic!("{other:?}"),
    }
    match ev.evaluate(&mut g, &reg, i2, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 5.0),
        other => panic!("{other:?}"),
    }
    let ran = ev.calls - before;
    let side_before = ev.calls;
    ev.evaluate(&mut g, &reg, side, "out").unwrap();
    assert_eq!(ev.calls, side_before);
    assert_eq!(ran, 2, "only the two instances");
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn subgraph_recursion_and_bad_paths_rejected() {
    let dir = scratch("bad");
    let reg = reg_at(&dir, true);
    fs::write(
        dir.join("a.bsg"),
        "schema=1\nkind=subgraph\nnodes\n1,instance,0,0,asset=b.bsg\nedges\nexports\n",
    )
    .unwrap();
    fs::write(
        dir.join("b.bsg"),
        "schema=1\nkind=subgraph\nnodes\n1,instance,0,0,asset=a.bsg\nedges\nexports\n",
    )
    .unwrap();
    assert!(matches!(load_asset(&reg, "a.bsg"), Err(NodeError::Recursion)));
    assert!(matches!(check_rel_path(""), Err(NodeError::Asset(_))));
    assert!(matches!(check_rel_path("/tmp/x"), Err(NodeError::Asset(_))));
    assert!(matches!(check_rel_path("a/../b"), Err(NodeError::Asset(_))));
    let mut drive = String::from("C");
    drive.push(':');
    drive.push_str("/x");
    assert!(matches!(check_rel_path(&drive), Err(NodeError::Asset(_))));
    let mut slash = String::from("a");
    slash.push('\\');
    slash.push('b');
    assert!(matches!(check_rel_path(&slash), Err(NodeError::Asset(_))));
    let missing = reg_at(&dir, true);
    let mut g = Graph::new("graph");
    let side = g.add_node(&missing, "const", 0.0, 0.0).unwrap();
    let inst = g.add_node(&missing, "instance", 1.0, 0.0).unwrap();
    g.set_param(&missing, inst, "asset", Value::Text("nope.bsg".into()))
        .unwrap();
    let mut ev = Evaluator::new();
    ev.evaluate(&mut g, &missing, side, "out").unwrap();
    assert!(ev.evaluate(&mut g, &missing, inst, "out").is_err());
    let calls = ev.calls;
    ev.evaluate(&mut g, &missing, side, "out").unwrap();
    assert_eq!(ev.calls, calls);
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn subgraph_nesting_depth_8_evaluates() {
    let dir = scratch("depth");
    const_asset(&dir, "a8.bsg", 4.0);
    for n in (1..8).rev() {
        let reg = reg_at(&dir, true);
        let mut g = Graph::new("subgraph");
        let id = g.add_node(&reg, "instance", 0.0, 0.0).unwrap();
        g.set_param(
            &reg,
            id,
            "asset",
            Value::Text(format!("a{}.bsg", n + 1)),
        )
        .unwrap();
        g.add_export(Export {
            name: "out".into(),
            node: id,
            port: "out".into(),
            input: false,
            ty: ValueType::F64,
        })
        .unwrap();
        let _ = g.take_dirty_roots();
        save_asset(&dir.join(format!("a{n}.bsg")), &g).unwrap();
    }
    let reg = reg_at(&dir, true);
    let mut g = Graph::new("graph");
    let id = g.add_node(&reg, "instance", 0.0, 0.0).unwrap();
    g.set_param(&reg, id, "asset", Value::Text("a1.bsg".into()))
        .unwrap();
    let mut ev = Evaluator::new();
    match ev.evaluate(&mut g, &reg, id, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 4.0),
        other => panic!("{other:?}"),
    }
    assert_eq!(MAX_ASSET_DEPTH, 8);
    let reg = reg_at(&dir, true);
    let mut g = Graph::new("subgraph");
    let id = g.add_node(&reg, "instance", 0.0, 0.0).unwrap();
    g.set_param(&reg, id, "asset", Value::Text("a1.bsg".into()))
        .unwrap();
    let _ = g.take_dirty_roots();
    save_asset(&dir.join("a0.bsg"), &g).unwrap();
    let reg = reg_at(&dir, true);
    let mut top = Graph::new("graph");
    let id = top.add_node(&reg, "instance", 0.0, 0.0).unwrap();
    top.set_param(&reg, id, "asset", Value::Text("a0.bsg".into()))
        .unwrap();
    let mut ev = Evaluator::new();
    let err = ev.evaluate(&mut top, &reg, id, "out").unwrap_err();
    assert!(
        matches!(
            err,
            nodegraph::EvalError::Node {
                error: NodeError::Depth,
                ..
            }
        ),
        "{err:?}"
    );
    let _ = fs::remove_dir_all(&dir);
}
