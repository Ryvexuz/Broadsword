//! Incremental results against a fresh evaluator. Descendant sets used as
//! the expected dirty count come from petgraph, not from `Graph::descendants`.

use std::collections::BTreeSet;

use nodegraph::{register_math, Evaluator, Graph, KindRegistry, Value};
use petgraph::graphmap::DiGraphMap;
use petgraph::visit::Bfs;

struct Lcg(u64);

impl Lcg {
    fn next(&mut self) -> u64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        self.0
    }
    fn below(&mut self, n: usize) -> usize {
        if n == 0 {
            0
        } else {
            (self.next() as usize) % n
        }
    }
}

fn dirty_via_petgraph(graph: &Graph, roots: &[u32], already: &BTreeSet<u32>) -> BTreeSet<u32> {
    let mut g = DiGraphMap::<u32, ()>::new();
    for id in graph.node_ids() {
        g.add_node(id);
    }
    for e in graph.edges() {
        g.add_edge(e.from_node, e.to_node, ());
    }
    let mut expect = already.clone();
    for root in roots {
        if !graph.node_ids().contains(root) {
            continue;
        }
        let mut bfs = Bfs::new(&g, *root);
        while let Some(n) = bfs.next(&g) {
            expect.insert(n);
        }
    }
    expect
}

#[test]
fn incremental_equals_full_recompute() {
    let mut reg = KindRegistry::new();
    register_math(&mut reg);
    let mut rng = Lcg(0x17);
    for case in 0..2000 {
        let mut graph = Graph::new("graph");
        let head = graph.add_node(&reg, "const", 0.0, 0.0).unwrap();
        graph
            .set_param(&reg, head, "value", Value::F64(1.0))
            .unwrap();
        let mut ev = Evaluator::new();
        for _ in 0..20 {
            let ids = graph.node_ids();
            match rng.below(4) {
                0 if ids.len() < 40 => {
                    let _ = graph.add_node(&reg, "inc", 0.0, 0.0);
                }
                1 if ids.len() >= 2 => {
                    let a = ids[rng.below(ids.len())];
                    let b = ids[rng.below(ids.len())];
                    let _ = graph.connect(&reg, a, "out", b, "a");
                }
                2 => {
                    let id = ids[rng.below(ids.len())];
                    if graph.node(id).unwrap().type_name == "const" {
                        let _ = graph.set_param(
                            &reg,
                            id,
                            "value",
                            Value::F64(rng.below(20) as f64),
                        );
                    }
                }
                _ => {
                    let id = ids[rng.below(ids.len())];
                    if graph.remove_node(id).is_ok() {
                        ev.drop_node(id);
                    }
                }
            }
            if graph.node_ids().is_empty() {
                let id = graph.add_node(&reg, "const", 0.0, 0.0).unwrap();
                graph
                    .set_param(&reg, id, "value", Value::F64(1.0))
                    .unwrap();
            }
            let roots = graph.peek_dirty_roots().to_vec();
            let mut already = BTreeSet::new();
            for id in graph.node_ids() {
                if ev.is_dirty(id) {
                    already.insert(id);
                }
            }
            let expect = dirty_via_petgraph(&graph, &roots, &already);
            let sinks: Vec<u32> = graph
                .node_ids()
                .into_iter()
                .filter(|id| {
                    let node = graph.node(*id).unwrap();
                    if node.type_name == "const" {
                        return true;
                    }
                    node.type_name == "inc" && graph.incoming(*id, "a").is_some()
                })
                .collect();
            let before = ev.calls;
            for id in &sinks {
                let port = "out";
                match ev.evaluate(&mut graph, &reg, *id, port) {
                    Ok(_) => {}
                    Err(err) => panic!("seed case {case}: {err}"),
                }
            }
            let ran = ev.calls - before;
            let mut fresh_g = graph.clone();
            let _ = fresh_g.take_dirty_roots();
            let mut fresh = Evaluator::new();
            for id in &sinks {
                let left = ev.cached(*id).and_then(|v| v.first().cloned());
                let right = fresh
                    .evaluate(&mut fresh_g, &reg, *id, "out")
                    .unwrap_or_else(|e| panic!("fresh {case}: {e}"));
                assert_eq!(left.unwrap(), right, "case {case} node {id}");
            }
            let need: BTreeSet<u32> = sinks
                .iter()
                .flat_map(|id| std::iter::once(*id).chain(graph.ancestors(*id)))
                .filter(|id| expect.contains(id))
                .collect();
            if ran != need.len() as u64 {
                panic!("case {case} calls {ran} expected {} seed-step", need.len());
            }
        }
    }
}
