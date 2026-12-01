use nodegraph::{register_image, register_math, Evaluator, Graph, KindRegistry, NodeError, Value};

fn math() -> KindRegistry {
    let mut r = KindRegistry::new();
    register_math(&mut r);
    r
}

fn grid() -> KindRegistry {
    let mut r = KindRegistry::new();
    register_image(&mut r);
    r
}

fn eval_f64(reg: &KindRegistry, g: &mut Graph, node: u32) -> f64 {
    let mut ev = Evaluator::new();
    match ev.evaluate(g, reg, node, "out").unwrap() {
        Value::F64(v) => v,
        other => panic!("{other:?}"),
    }
}

#[test]
fn math_nodes_reference_values() {
    let reg = math();
    let mut g = Graph::new("graph");
    let a = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    let b = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    g.set_param(&reg, a, "value", Value::F64(3.0)).unwrap();
    g.set_param(&reg, b, "value", Value::F64(4.0)).unwrap();
    let add = g.add_node(&reg, "add", 0.0, 0.0).unwrap();
    let sub = g.add_node(&reg, "sub", 0.0, 0.0).unwrap();
    let mul = g.add_node(&reg, "mul", 0.0, 0.0).unwrap();
    let div = g.add_node(&reg, "div", 0.0, 0.0).unwrap();
    let neg = g.add_node(&reg, "neg", 0.0, 0.0).unwrap();
    let min = g.add_node(&reg, "min", 0.0, 0.0).unwrap();
    let max = g.add_node(&reg, "max", 0.0, 0.0).unwrap();
    let lo = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    let hi = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    g.set_param(&reg, lo, "value", Value::F64(0.0)).unwrap();
    g.set_param(&reg, hi, "value", Value::F64(2.0)).unwrap();
    let clamp = g.add_node(&reg, "clamp", 0.0, 0.0).unwrap();
    g.connect(&reg, a, "out", add, "a").unwrap();
    g.connect(&reg, b, "out", add, "b").unwrap();
    g.connect(&reg, b, "out", sub, "a").unwrap();
    g.connect(&reg, a, "out", sub, "b").unwrap();
    g.connect(&reg, a, "out", mul, "a").unwrap();
    g.connect(&reg, b, "out", mul, "b").unwrap();
    g.connect(&reg, b, "out", div, "a").unwrap();
    g.connect(&reg, a, "out", div, "b").unwrap();
    g.connect(&reg, a, "out", neg, "a").unwrap();
    g.connect(&reg, a, "out", min, "a").unwrap();
    g.connect(&reg, b, "out", min, "b").unwrap();
    g.connect(&reg, a, "out", max, "a").unwrap();
    g.connect(&reg, b, "out", max, "b").unwrap();
    g.connect(&reg, b, "out", clamp, "x").unwrap();
    g.connect(&reg, lo, "out", clamp, "lo").unwrap();
    g.connect(&reg, hi, "out", clamp, "hi").unwrap();
    assert_eq!(eval_f64(&reg, &mut g, add), 7.0);
    assert_eq!(eval_f64(&reg, &mut g, sub), 1.0);
    assert_eq!(eval_f64(&reg, &mut g, mul), 12.0);
    assert_eq!(eval_f64(&reg, &mut g, div), 4.0 / 3.0);
    assert_eq!(eval_f64(&reg, &mut g, neg), -3.0);
    assert_eq!(eval_f64(&reg, &mut g, min), 3.0);
    assert_eq!(eval_f64(&reg, &mut g, max), 4.0);
    assert_eq!(eval_f64(&reg, &mut g, clamp), 2.0);
}

#[test]
fn math_divide_by_zero_is_named_error() {
    let reg = math();
    let mut g = Graph::new("graph");
    let a = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    let z = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    g.set_param(&reg, a, "value", Value::F64(1.0)).unwrap();
    g.set_param(&reg, z, "value", Value::F64(0.0)).unwrap();
    let div = g.add_node(&reg, "div", 0.0, 0.0).unwrap();
    g.connect(&reg, a, "out", div, "a").unwrap();
    g.connect(&reg, z, "out", div, "b").unwrap();
    let mut ev = Evaluator::new();
    let err = ev.evaluate(&mut g, &reg, div, "out").unwrap_err();
    assert!(matches!(
        err,
        nodegraph::EvalError::Node {
            error: NodeError::DivideByZero,
            ..
        }
    ));
}

#[test]
fn image_nodes_reference_values() {
    let reg = grid();
    let mut g = Graph::new("graph");
    let solid = g.add_node(&reg, "solid", 0.0, 0.0).unwrap();
    g.set_param(&reg, solid, "value", Value::F64(0.25)).unwrap();
    let inv = g.add_node(&reg, "invert", 0.0, 0.0).unwrap();
    g.connect(&reg, solid, "out", inv, "a").unwrap();
    let grad = g.add_node(&reg, "gradient", 0.0, 0.0).unwrap();
    g.set_param(&reg, grad, "w", Value::Int(3)).unwrap();
    g.set_param(&reg, grad, "h", Value::Int(3)).unwrap();
    g.set_param(&reg, grad, "left", Value::F64(0.0)).unwrap();
    g.set_param(&reg, grad, "right", Value::F64(2.0)).unwrap();
    let blur = g.add_node(&reg, "blur", 0.0, 0.0).unwrap();
    g.connect(&reg, grad, "out", blur, "a").unwrap();
    let mut ev = Evaluator::new();
    match ev.evaluate(&mut g, &reg, inv, "out").unwrap() {
        Value::Image(img) => {
            assert_eq!(img.width, 8);
            assert_eq!(img.height, 8);
            assert!(img.pixels.iter().all(|p| *p == 0.75));
        }
        other => panic!("{other:?}"),
    }
    match ev.evaluate(&mut g, &reg, blur, "out").unwrap() {
        Value::Image(img) => {
            // Centre of a 3 by 3 ramp 0,1,2. Nine samples sum to 9, divided by 9.
            assert_eq!(img.pixels[(1 * 3 + 1) as usize], 1.0);
        }
        other => panic!("{other:?}"),
    }
}

#[test]
fn image_size_mismatch_is_named_error() {
    let reg = grid();
    let mut g = Graph::new("graph");
    let a = g.add_node(&reg, "solid", 0.0, 0.0).unwrap();
    let b = g.add_node(&reg, "solid", 0.0, 0.0).unwrap();
    g.set_param(&reg, b, "w", Value::Int(4)).unwrap();
    g.set_param(&reg, b, "h", Value::Int(4)).unwrap();
    let add = g.add_node(&reg, "add", 0.0, 0.0).unwrap();
    g.connect(&reg, a, "out", add, "a").unwrap();
    g.connect(&reg, b, "out", add, "b").unwrap();
    let mut ev = Evaluator::new();
    let err = ev.evaluate(&mut g, &reg, add, "out").unwrap_err();
    assert!(matches!(
        err,
        nodegraph::EvalError::Node {
            error: NodeError::SizeMismatch { .. },
            ..
        }
    ));
}
