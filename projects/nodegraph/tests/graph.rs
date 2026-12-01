use nodegraph::{
    register_math, Graph, GraphError, KindRegistry, NodeError, NodeKind, NodeMem, ParamDesc,
    PortDesc, Value, ValueType,
};

struct TextIn;

impl NodeKind for TextIn {
    fn type_name(&self) -> &str {
        "text_in"
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        vec![PortDesc {
            name: "a".into(),
            ty: ValueType::Text,
        }]
    }
    fn outputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        vec![PortDesc {
            name: "out".into(),
            ty: ValueType::Text,
        }]
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        Vec::new()
    }
    fn eval(
        &self,
        _: &KindRegistry,
        _: &mut NodeMem,
        _: u32,
        _: &[Value],
        inputs: &[Value],
        _: u32,
    ) -> Result<Vec<Value>, NodeError> {
        Ok(vec![inputs[0].clone()])
    }
}

fn reg() -> KindRegistry {
    let mut r = KindRegistry::new();
    register_math(&mut r);
    r.register(Box::new(TextIn)).unwrap();
    r
}

#[test]
fn connect_rejects_type_mismatch() {
    let reg = reg();
    let mut g = Graph::new("graph");
    let before = g.clone();
    let c = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    let t = g.add_node(&reg, "text_in", 1.0, 0.0).unwrap();
    let err = g.connect(&reg, c, "out", t, "a").unwrap_err();
    assert!(matches!(err, GraphError::TypeMismatch { .. }));
    let mut after = g.clone();
    let _ = after.take_dirty_roots();
    let mut expect = before.clone();
    expect.add_node(&reg, "const", 0.0, 0.0).unwrap();
    expect.add_node(&reg, "text_in", 1.0, 0.0).unwrap();
    let _ = expect.take_dirty_roots();
    assert_eq!(after, expect);
}

#[test]
fn connect_rejects_cycle() {
    let reg = reg();
    let mut g = Graph::new("graph");
    let a = g.add_node(&reg, "inc", 0.0, 0.0).unwrap();
    let b = g.add_node(&reg, "inc", 1.0, 0.0).unwrap();
    g.connect(&reg, a, "out", b, "a").unwrap();
    let snap = g.clone();
    assert!(matches!(
        g.connect(&reg, b, "out", a, "a").unwrap_err(),
        GraphError::Cycle
    ));
    assert!(matches!(
        g.connect(&reg, a, "out", a, "a").unwrap_err(),
        GraphError::Cycle
    ));
    assert_eq!(g, snap);
}

#[test]
fn connect_rejects_second_source_on_one_input() {
    let reg = reg();
    let mut g = Graph::new("graph");
    let a = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    let b = g.add_node(&reg, "const", 1.0, 0.0).unwrap();
    let add = g.add_node(&reg, "add", 2.0, 0.0).unwrap();
    g.connect(&reg, a, "out", add, "a").unwrap();
    let snap = g.clone();
    let err = g.connect(&reg, b, "out", add, "a").unwrap_err();
    assert!(matches!(err, GraphError::SecondSource { .. }));
    assert_eq!(g, snap);
}

#[test]
fn graph_rejects_invalid_edits_and_stays_unchanged() {
    let reg = reg();
    let mut g = Graph::new("graph");
    let a = g.add_node(&reg, "const", 0.0, 0.0).unwrap();
    let b = g.add_node(&reg, "inc", 1.0, 0.0).unwrap();
    g.connect(&reg, a, "out", b, "a").unwrap();
    let snap = g.clone();
    assert!(matches!(
        g.connect(&reg, a, "out", b, "missing").unwrap_err(),
        GraphError::MissingPort { .. }
    ));
    assert_eq!(g, snap);
    assert!(matches!(
        g.remove_node(a).unwrap_err(),
        GraphError::NodeInUse(_)
    ));
    assert_eq!(g, snap);
    assert!(matches!(
        g.connect(&reg, a, "out", 99, "a").unwrap_err(),
        GraphError::MissingNode(99)
    ));
    assert_eq!(g, snap);
    g.disconnect(b, "a").unwrap();
    assert!(g.edges().is_empty());
    g.remove_node(b).unwrap();
    g.remove_node(a).unwrap();
    assert_eq!(g.node_ids(), Vec::<u32>::new());
    let _ = snap;
}
