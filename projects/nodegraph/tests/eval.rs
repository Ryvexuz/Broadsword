//! Dirty evaluation. The kind below counts calls itself, so a wrong
//! `EvalStats` cannot hide a second run.

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

use nodegraph::{
    Evaluator, Graph, KindRegistry, NodeError, NodeKind, NodeMem, ParamDesc, PortDesc, Value,
    ValueType,
};

struct Stats(AtomicU64);

struct Probe {
    name: &'static str,
    mode: u8,
    stats: Arc<Stats>,
}

fn port(name: &str) -> PortDesc {
    PortDesc {
        name: name.into(),
        ty: ValueType::F64,
    }
}

impl NodeKind for Probe {
    fn type_name(&self) -> &str {
        self.name
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        match self.mode {
            0 | 3 | 4 => Vec::new(),
            2 => vec![port("a"), port("b")],
            _ => vec![port("a")],
        }
    }
    fn outputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        vec![port("out")]
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        vec![ParamDesc {
            name: "v".into(),
            ty: ValueType::F64,
            default: Value::F64(0.0),
        }]
    }
    fn eval(
        &self,
        _: &KindRegistry,
        _: &mut NodeMem,
        _: u32,
        params: &[Value],
        inputs: &[Value],
        _: u32,
    ) -> Result<Vec<Value>, NodeError> {
        self.stats.0.fetch_add(1, Ordering::SeqCst);
        let v = params.first().and_then(Value::as_f64).unwrap_or(0.0);
        match self.mode {
            3 if v == 1.0 => panic!("probe"),
            4 if v == 1.0 => Err(NodeError::Fault),
            3 | 4 => Ok(vec![Value::F64(v)]),
            0 => Ok(vec![Value::F64(v)]),
            1 => Ok(vec![Value::F64(inputs[0].as_f64().unwrap() + 1.0)]),
            2 => Ok(vec![Value::F64(
                inputs[0].as_f64().unwrap() + inputs[1].as_f64().unwrap(),
            )]),
            _ => unreachable!(),
        }
    }
}

fn reg(stats: &Arc<Stats>) -> KindRegistry {
    let mut r = KindRegistry::new();
    for (name, mode) in [("c", 0), ("i", 1), ("add", 2), ("boom", 3), ("bad", 4)] {
        r.register(Box::new(Probe {
            name,
            mode,
            stats: Arc::clone(stats),
        }))
        .unwrap();
    }
    r
}

fn chain(reg: &KindRegistry, n: u32, head: f64) -> (Graph, u32, u32) {
    let mut g = Graph::new("graph");
    let h = g.add_node(reg, "c", 0.0, 0.0).unwrap();
    g.set_param(reg, h, "v", Value::F64(head)).unwrap();
    let mut prev = h;
    for _ in 1..n {
        let id = g.add_node(reg, "i", 0.0, 0.0).unwrap();
        g.connect(reg, prev, "out", id, "a").unwrap();
        prev = id;
    }
    let _ = g.take_dirty_roots();
    (g, h, prev)
}

#[test]
fn reeval_only_dirty_nodes_500() {
    let stats = Arc::new(Stats(AtomicU64::new(0)));
    let reg = reg(&stats);
    let mut g = Graph::new("graph");
    let mut heads = Vec::new();
    let mut tails = Vec::new();
    for c in 0..50 {
        let h = g.add_node(&reg, "c", 0.0, 0.0).unwrap();
        g.set_param(&reg, h, "v", Value::F64(c as f64)).unwrap();
        let mut prev = h;
        for _ in 0..9 {
            let id = g.add_node(&reg, "i", 0.0, 0.0).unwrap();
            g.connect(&reg, prev, "out", id, "a").unwrap();
            prev = id;
        }
        heads.push(h);
        tails.push(prev);
    }
    let _ = g.take_dirty_roots();
    let mut ev = Evaluator::new();
    for t in &tails {
        ev.evaluate(&mut g, &reg, *t, "out").unwrap();
    }
    assert_eq!(ev.calls, 500);
    assert_eq!(stats.0.load(Ordering::SeqCst), 500);
    let other: f64 = match ev.evaluate(&mut g, &reg, tails[0], "out").unwrap() {
        Value::F64(v) => v,
        _ => panic!(),
    };
    assert_eq!(other, 9.0);
    stats.0.store(0, Ordering::SeqCst);
    let calls_before = ev.calls;
    g.set_param(&reg, heads[7], "v", Value::F64(100.0)).unwrap();
    for t in &tails {
        ev.evaluate(&mut g, &reg, *t, "out").unwrap();
    }
    assert_eq!(ev.calls - calls_before, 10);
    assert_eq!(stats.0.load(Ordering::SeqCst), 10);
    match ev.evaluate(&mut g, &reg, tails[7], "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 109.0),
        _ => panic!(),
    }
    match ev.evaluate(&mut g, &reg, tails[0], "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 9.0),
        _ => panic!(),
    }
    let before = ev.calls;
    stats.0.store(0, Ordering::SeqCst);
    for t in &tails {
        ev.evaluate(&mut g, &reg, *t, "out").unwrap();
    }
    assert_eq!(ev.calls - before, 0);
    assert_eq!(stats.0.load(Ordering::SeqCst), 0);
}

#[test]
fn dirty_marks_exactly_downstream() {
    let stats = Arc::new(Stats(AtomicU64::new(0)));
    let reg = reg(&stats);
    let (mut g, head, tail) = chain(&reg, 4, 1.0);
    let mut ev = Evaluator::new();
    ev.evaluate(&mut g, &reg, tail, "out").unwrap();
    let mid = g.edges()[1].to_node;
    stats.0.store(0, Ordering::SeqCst);
    let before = ev.calls;
    g.set_param(&reg, mid, "v", Value::F64(1.0)).unwrap();
    ev.evaluate(&mut g, &reg, tail, "out").unwrap();
    let ran = ev.calls - before;
    assert_eq!(ran, 1 + g.descendants(mid).len() as u64);
    assert_eq!(stats.0.load(Ordering::SeqCst), ran);
    assert!(!g.descendants(mid).contains(&head));
    assert!(ran < 4);
}

#[test]
fn demand_one_output_evaluates_only_its_upstream() {
    let stats = Arc::new(Stats(AtomicU64::new(0)));
    let reg = reg(&stats);
    let mut g = Graph::new("graph");
    let c = g.add_node(&reg, "c", 0.0, 0.0).unwrap();
    g.set_param(&reg, c, "v", Value::F64(2.0)).unwrap();
    let a = g.add_node(&reg, "i", 0.0, 0.0).unwrap();
    let b = g.add_node(&reg, "i", 0.0, 0.0).unwrap();
    g.connect(&reg, c, "out", a, "a").unwrap();
    g.connect(&reg, c, "out", b, "a").unwrap();
    let _ = g.take_dirty_roots();
    let mut ev = Evaluator::new();
    ev.evaluate(&mut g, &reg, a, "out").unwrap();
    assert!(ev.is_dirty(b));
    assert!(!ev.is_dirty(a));
    assert!(!ev.is_dirty(c));
    let before = ev.calls;
    ev.evaluate(&mut g, &reg, b, "out").unwrap();
    assert_eq!(ev.calls - before, 1);
}

#[test]
fn diamond_node_evaluated_once() {
    let stats = Arc::new(Stats(AtomicU64::new(0)));
    let reg = reg(&stats);
    let mut g = Graph::new("graph");
    let c = g.add_node(&reg, "c", 0.0, 0.0).unwrap();
    g.set_param(&reg, c, "v", Value::F64(3.0)).unwrap();
    let l = g.add_node(&reg, "i", 0.0, 0.0).unwrap();
    let r = g.add_node(&reg, "i", 0.0, 0.0).unwrap();
    let d = g.add_node(&reg, "add", 0.0, 0.0).unwrap();
    g.connect(&reg, c, "out", l, "a").unwrap();
    g.connect(&reg, c, "out", r, "a").unwrap();
    g.connect(&reg, l, "out", d, "a").unwrap();
    g.connect(&reg, r, "out", d, "b").unwrap();
    let _ = g.take_dirty_roots();
    let mut ev = Evaluator::new();
    match ev.evaluate(&mut g, &reg, d, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 8.0),
        _ => panic!(),
    }
    assert_eq!(ev.calls, 4);
    assert_eq!(stats.0.load(Ordering::SeqCst), 4);
}

#[test]
fn unchanged_graph_second_eval_zero_calls() {
    let stats = Arc::new(Stats(AtomicU64::new(0)));
    let reg = reg(&stats);
    let (mut g, _, tail) = chain(&reg, 5, 2.0);
    let mut ev = Evaluator::new();
    ev.evaluate(&mut g, &reg, tail, "out").unwrap();
    let before = ev.calls;
    stats.0.store(0, Ordering::SeqCst);
    ev.evaluate(&mut g, &reg, tail, "out").unwrap();
    assert_eq!(ev.calls - before, 0);
    assert_eq!(stats.0.load(Ordering::SeqCst), 0);
}

#[test]
fn eval_chain_20000_no_stack_overflow() {
    let stats = Arc::new(Stats(AtomicU64::new(0)));
    let reg = reg(&stats);
    let (mut g, head, tail) = chain(&reg, 20_000, 0.0);
    let mut ev = Evaluator::new();
    match ev.evaluate(&mut g, &reg, tail, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 19_999.0),
        _ => panic!(),
    }
    assert_eq!(ev.calls, 20_000);
    g.set_param(&reg, head, "v", Value::F64(1.0)).unwrap();
    let before = ev.calls;
    match ev.evaluate(&mut g, &reg, tail, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 20_000.0),
        _ => panic!(),
    }
    assert_eq!(ev.calls - before, 20_000);
}

#[test]
fn eval_error_and_panic_do_not_poison_cache() {
    let stats = Arc::new(Stats(AtomicU64::new(0)));
    let reg = reg(&stats);
    for mode in ["bad", "boom"] {
        let mut g = Graph::new("graph");
        let src = g.add_node(&reg, mode, 0.0, 0.0).unwrap();
        let down = g.add_node(&reg, "i", 0.0, 0.0).unwrap();
        let side = g.add_node(&reg, "c", 0.0, 0.0).unwrap();
        g.set_param(&reg, side, "v", Value::F64(4.0)).unwrap();
        g.set_param(&reg, src, "v", Value::F64(1.0)).unwrap();
        g.connect(&reg, src, "out", down, "a").unwrap();
        let _ = g.take_dirty_roots();
        let mut ev = Evaluator::new();
        assert!(ev.evaluate(&mut g, &reg, down, "out").is_err());
        assert!(ev.is_dirty(src));
        assert!(ev.is_dirty(down));
        let side_before = ev.calls;
        ev.evaluate(&mut g, &reg, side, "out").unwrap();
        let side_calls = ev.calls - side_before;
        assert_eq!(side_calls, 1);
        g.set_param(&reg, src, "v", Value::F64(0.0)).unwrap();
        let before = ev.calls;
        match ev.evaluate(&mut g, &reg, down, "out").unwrap() {
            Value::F64(v) => assert_eq!(v, 1.0),
            _ => panic!(),
        }
        assert_eq!(ev.calls - before, 2);
        let again = ev.calls;
        ev.evaluate(&mut g, &reg, side, "out").unwrap();
        assert_eq!(ev.calls, again);
    }
}
