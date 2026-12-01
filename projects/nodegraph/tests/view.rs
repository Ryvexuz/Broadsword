use nodegraph::{register_image, register_math, render_grid, Editor, KindRegistry, Value};

fn math_view() -> String {
    let mut reg = KindRegistry::new();
    register_math(&mut reg);
    let mut ed = Editor::new(reg);
    let a = ed.add_node("const", 0.0, 0.0).unwrap();
    let b = ed.add_node("const", 0.0, 5.0).unwrap();
    let add = ed.add_node("add", 20.0, 0.0).unwrap();
    let neg = ed.add_node("neg", 40.0, 0.0).unwrap();
    ed.set_param(a, "value", Value::F64(1.0)).unwrap();
    ed.set_param(b, "value", Value::F64(2.0)).unwrap();
    ed.connect(a, "out", add, "a").unwrap();
    ed.connect(b, "out", add, "b").unwrap();
    ed.connect(add, "out", neg, "a").unwrap();
    ed.evaluate(neg, "out").unwrap();
    ed.set_param(a, "value", Value::F64(4.0)).unwrap();
    render_grid(&ed)
}

fn grid_view() -> String {
    let mut reg = KindRegistry::new();
    register_image(&mut reg);
    let mut ed = Editor::new(reg);
    let solid = ed.add_node("solid", 0.0, 0.0).unwrap();
    let inv = ed.add_node("invert", 20.0, 0.0).unwrap();
    let blur = ed.add_node("blur", 40.0, 0.0).unwrap();
    let thr = ed.add_node("threshold", 60.0, 0.0).unwrap();
    ed.set_param(solid, "value", Value::F64(0.25)).unwrap();
    ed.connect(solid, "out", inv, "a").unwrap();
    ed.connect(inv, "out", blur, "a").unwrap();
    ed.connect(blur, "out", thr, "a").unwrap();
    ed.evaluate(thr, "out").unwrap();
    ed.set_param(solid, "value", Value::F64(0.75)).unwrap();
    render_grid(&ed)
}

#[test]
fn view_matches_golden_math_and_image() {
    let math = math_view();
    let grid = grid_view();
    assert_eq!(math, include_str!("fixtures/view_math.txt"));
    assert_eq!(grid, include_str!("fixtures/view_grid.txt"));
    assert!(math.contains("|const         |"));
    assert!(grid.contains("invert"));
}

#[test]
fn view_marks_dirty_nodes() {
    let math = math_view();
    assert_eq!(math.matches('*').count(), 3);
    let grid = grid_view();
    assert_eq!(grid.matches('*').count(), 4);
    assert!(math.contains("|const*"));
    assert!(math.contains("|add*"));
    assert!(math.contains("|neg*"));
}
