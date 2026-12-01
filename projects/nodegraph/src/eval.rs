//! Lazy evaluation. A node function runs only when it is dirty and something
//! asked for a value that depends on it. The walk is a queue, not recursion.

use std::collections::{BTreeMap, BTreeSet, HashMap, VecDeque};
use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::graph::{Graph, NodeId};
use crate::kind::{KindRegistry, NodeError, NodeMem};
use crate::value::Value;

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct EvalStats {
    pub calls: u64,
}

#[derive(Clone, Debug, PartialEq)]
pub enum EvalError {
    MissingNode(NodeId),
    MissingPort { node: NodeId, port: String },
    Node { node: NodeId, error: NodeError },
    Cycle,
    NotReady(NodeId),
}

impl std::fmt::Display for EvalError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            EvalError::MissingNode(id) => write!(f, "missing node {id}"),
            EvalError::MissingPort { node, port } => write!(f, "missing port {node}.{port}"),
            EvalError::Node { node, error } => write!(f, "node {node}: {error}"),
            EvalError::Cycle => write!(f, "cycle"),
            EvalError::NotReady(id) => write!(f, "not ready {id}"),
        }
    }
}

#[derive(Default)]
pub struct Evaluator {
    cache: HashMap<NodeId, Vec<Value>>,
    dirty: BTreeSet<NodeId>,
    mem: HashMap<NodeId, NodeMem>,
    pub calls: u64,
    pub force_full: bool,
    pub depth: u32,
}

impl Evaluator {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn stats(&self) -> EvalStats {
        EvalStats { calls: self.calls }
    }

    pub fn is_dirty(&self, id: NodeId) -> bool {
        self.dirty.contains(&id) || !self.cache.contains_key(&id)
    }

    pub fn cached(&self, id: NodeId) -> Option<&[Value]> {
        self.cache.get(&id).map(Vec::as_slice)
    }

    pub fn inner_calls(&self, id: NodeId) -> u64 {
        self.mem
            .get(&id)
            .and_then(|m| m.inner_eval.as_ref())
            .map(|e| e.calls)
            .unwrap_or(0)
    }

    pub fn mem_mut(&mut self, id: NodeId) -> &mut NodeMem {
        self.mem.entry(id).or_default()
    }

    pub fn sync(&mut self, graph: &mut Graph) {
        let roots = graph.take_dirty_roots();
        if self.force_full {
            self.cache.clear();
            self.dirty.clear();
            for id in graph.node_ids() {
                self.dirty.insert(id);
            }
            return;
        }
        for id in roots {
            self.taint(graph, id);
        }
    }

    pub fn taint(&mut self, graph: &Graph, id: NodeId) {
        self.dirty.insert(id);
        self.cache.remove(&id);
        for d in graph.descendants(id) {
            self.dirty.insert(d);
            self.cache.remove(&d);
        }
    }

    pub fn drop_node(&mut self, id: NodeId) {
        self.cache.remove(&id);
        self.dirty.remove(&id);
        self.mem.remove(&id);
    }

    pub fn evaluate(
        &mut self,
        graph: &mut Graph,
        reg: &KindRegistry,
        node: NodeId,
        port: &str,
    ) -> Result<Value, EvalError> {
        self.sync(graph);
        if graph.node(node).is_none() {
            return Err(EvalError::MissingNode(node));
        }
        let mut need = graph.ancestors(node);
        need.push(node);
        let dirty: Vec<NodeId> = need.into_iter().filter(|id| self.is_dirty(*id)).collect();
        let order = topo(graph, &dirty)?;
        for id in order {
            self.run_one(graph, reg, id)?;
        }
        let outputs = self.cache.get(&node).ok_or(EvalError::NotReady(node))?;
        let kind_name = &graph.node(node).unwrap().type_name;
        let kind = reg
            .get(kind_name)
            .ok_or_else(|| EvalError::Node {
                node,
                error: NodeError::UnknownType(kind_name.clone()),
            })?;
        let params = param_values(graph, node);
        let ports = kind.outputs(reg, &params);
        let idx = ports
            .iter()
            .position(|p| p.name == port)
            .ok_or_else(|| EvalError::MissingPort {
                node,
                port: port.to_string(),
            })?;
        outputs.get(idx).cloned().ok_or(EvalError::NotReady(node))
    }

    fn run_one(
        &mut self,
        graph: &Graph,
        reg: &KindRegistry,
        id: NodeId,
    ) -> Result<(), EvalError> {
        let node = graph.node(id).ok_or(EvalError::MissingNode(id))?;
        let type_name = node.type_name.clone();
        let params = param_values(graph, id);
        let kind = reg
            .get(&type_name)
            .ok_or_else(|| EvalError::Node {
                node: id,
                error: NodeError::UnknownType(type_name.clone()),
            })?;
        let inputs_desc = kind.inputs(reg, &params);
        let mut inputs = Vec::with_capacity(inputs_desc.len());
        for port in &inputs_desc {
            let edge = graph.incoming(id, &port.name).ok_or_else(|| EvalError::Node {
                node: id,
                error: NodeError::MissingInput(port.name.clone()),
            })?;
            let upstream = self.cache.get(&edge.from_node).ok_or(EvalError::NotReady(edge.from_node))?;
            let ukind = graph
                .node(edge.from_node)
                .ok_or(EvalError::MissingNode(edge.from_node))?
                .type_name
                .clone();
            let uparams = param_values(graph, edge.from_node);
            let uk = reg.get(&ukind).ok_or_else(|| EvalError::Node {
                node: edge.from_node,
                error: NodeError::UnknownType(ukind),
            })?;
            let uports = uk.outputs(reg, &uparams);
            let idx = uports
                .iter()
                .position(|p| p.name == edge.from_port)
                .ok_or_else(|| EvalError::MissingPort {
                    node: edge.from_node,
                    port: edge.from_port.clone(),
                })?;
            inputs.push(upstream.get(idx).cloned().ok_or(EvalError::NotReady(edge.from_node))?);
        }
        let depth = self.depth;
        self.calls += 1;
        let result = {
            let mem = self.mem.entry(id).or_default();
            catch_unwind(AssertUnwindSafe(|| {
                kind.eval(reg, mem, id, &params, &inputs, depth)
            }))
        };
        let values = match result {
            Ok(Ok(v)) => v,
            Ok(Err(error)) => {
                self.dirty.insert(id);
                self.cache.remove(&id);
                return Err(EvalError::Node { node: id, error });
            }
            Err(payload) => {
                self.dirty.insert(id);
                self.cache.remove(&id);
                let text = panic_text(payload);
                return Err(EvalError::Node {
                    node: id,
                    error: NodeError::Panic(text),
                });
            }
        };
        self.cache.insert(id, values);
        self.dirty.remove(&id);
        Ok(())
    }
}

fn param_values(graph: &Graph, id: NodeId) -> Vec<Value> {
    graph
        .node(id)
        .map(|n| n.params.iter().map(|(_, v)| v.clone()).collect())
        .unwrap_or_default()
}

fn topo(graph: &Graph, dirty: &[NodeId]) -> Result<Vec<NodeId>, EvalError> {
    let set: BTreeSet<NodeId> = dirty.iter().copied().collect();
    let mut indeg: BTreeMap<NodeId, usize> = set.iter().map(|id| (*id, 0)).collect();
    let mut succ: BTreeMap<NodeId, Vec<NodeId>> = BTreeMap::new();
    for e in graph.edges() {
        if set.contains(&e.from_node) && set.contains(&e.to_node) {
            *indeg.get_mut(&e.to_node).unwrap() += 1;
            succ.entry(e.from_node).or_default().push(e.to_node);
        }
    }
    let mut q: VecDeque<NodeId> = indeg
        .iter()
        .filter(|(_, d)| **d == 0)
        .map(|(id, _)| *id)
        .collect();
    let mut order = Vec::with_capacity(set.len());
    while let Some(n) = q.pop_front() {
        order.push(n);
        if let Some(children) = succ.get(&n) {
            for c in children {
                let d = indeg.get_mut(c).unwrap();
                *d -= 1;
                if *d == 0 {
                    q.push_back(*c);
                }
            }
        }
    }
    if order.len() != set.len() {
        return Err(EvalError::Cycle);
    }
    Ok(order)
}

fn panic_text(payload: Box<dyn std::any::Any + Send>) -> String {
    if let Some(s) = payload.downcast_ref::<&str>() {
        return (*s).to_string();
    }
    if let Some(s) = payload.downcast_ref::<String>() {
        return s.clone();
    }
    "panic".into()
}
