use nodegraph::{parse_graph, register_math, write_graph, FormatError, Graph, KindRegistry, Value};

fn reg() -> KindRegistry {
    let mut r = KindRegistry::new();
    register_math(&mut r);
    r
}

#[test]
fn graph_file_round_trip_byte_identical() {
    let reg = reg();
    let golden = include_str!("fixtures/graph_v1.bsg");
    let graph = parse_graph(golden, &reg).unwrap();
    let again = write_graph(&graph).unwrap();
    assert_eq!(again, golden);
    let mut built = Graph::new("graph");
    let c = built.add_node(&reg, "const", 0.0, 0.0).unwrap();
    built.set_param(&reg, c, "value", Value::F64(3.0)).unwrap();
    let label = built.add_node(&reg, "label", 4.0, 1.0).unwrap();
    built.set_param(&reg, label, "flag", Value::Bool(true)).unwrap();
    built.set_param(&reg, label, "n", Value::Int(2)).unwrap();
    let _ = built.take_dirty_roots();
    assert_eq!(write_graph(&built).unwrap(), golden);
}

#[test]
fn graph_file_rejects_unknown_version() {
    let reg = reg();
    let err = parse_graph("schema=2\nkind=graph\nnodes\nedges\nexports\n", &reg).unwrap_err();
    assert_eq!(err, FormatError::UnknownVersion);
}

#[test]
fn graph_file_rejects_bad_input() {
    let reg = reg();
    let cases = [
        "",
        "schema=1\n",
        "schema=1\nkind=graph\nnodes\n1,const,0\nedges\nexports\n",
        "schema=1\nkind=graph\nnodes\n1,const,0,0,value=NaN\nedges\nexports\n",
        "schema=1\nkind=graph\nnodes\n1,const,0,0,value=inf\nedges\nexports\n",
        "schema=1\r\nkind=graph\nnodes\nedges\nexports\n",
        "schema=1\nkind=graph\nnodes\n1,const,0,0,value=1\n1,const,0,0,value=1\nedges\nexports\n",
        "schema=1\nkind=graph\nnodes\n1,const,0,0,value=1\nedges\n1.out,9.a\nexports\n",
    ];
    for case in cases {
        assert!(parse_graph(case, &reg).is_err(), "{case:?}");
    }
}
