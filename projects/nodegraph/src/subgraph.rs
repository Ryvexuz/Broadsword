//! A subgraph asset is a graph file with exposed ports. An `instance` node
//! runs that file in its own evaluator, so two instances do not share a cache.

use std::fs;
use std::path::{Component, Path};

use crate::eval::Evaluator;
use crate::format::{self, FormatError};
use crate::graph::{Graph, NodeId};
use crate::kind::{KindRegistry, NodeKind, NodeMem, ParamDesc, PortDesc};
use crate::kind::NodeError;
use crate::value::{same_value, Value, ValueType};

pub const MAX_ASSET_DEPTH: u32 = 8;

pub use crate::kind::NodeError as SubgraphError;

pub struct InstanceKind;

impl NodeKind for InstanceKind {
    fn type_name(&self) -> &str {
        "instance"
    }
    fn inputs(&self, reg: &KindRegistry, params: &[Value]) -> Vec<PortDesc> {
        ports_of(reg, params).map(|p| p.0).unwrap_or_default()
    }
    fn outputs(&self, reg: &KindRegistry, params: &[Value]) -> Vec<PortDesc> {
        ports_of(reg, params).map(|p| p.1).unwrap_or_default()
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        vec![ParamDesc {
            name: "asset".into(),
            ty: ValueType::Text,
            default: Value::Text(String::new()),
        }]
    }
    fn eval(
        &self,
        reg: &KindRegistry,
        mem: &mut NodeMem,
        _: NodeId,
        params: &[Value],
        inputs: &[Value],
        depth: u32,
    ) -> Result<Vec<Value>, NodeError> {
        if depth >= MAX_ASSET_DEPTH {
            return Err(NodeError::Depth);
        }
        let rel = asset_param(params)?;
        check_rel_path(rel)?;
        let text = read_asset(reg, rel)?;
        if mem.inner_source != text {
            let mut stack = Vec::new();
            let graph = load_text(reg, rel, &text, &mut stack, depth + 1)?;
            let mut eval = Evaluator::new();
            eval.depth = depth + 1;
            mem.inner_graph = Some(Box::new(graph));
            mem.inner_eval = Some(Box::new(eval));
            mem.inner_source = text;
        }
        let exports = mem.inner_graph.as_ref().unwrap().exports.clone();
        let mut graph = mem.inner_graph.take().unwrap();
        let mut eval = mem.inner_eval.take().unwrap();
        let result = run_inner(reg, &mut graph, &mut eval, &exports, inputs);
        mem.inner_graph = Some(graph);
        mem.inner_eval = Some(eval);
        result
    }
}

fn run_inner(
    reg: &KindRegistry,
    graph: &mut Graph,
    eval: &mut Evaluator,
    exports: &[crate::graph::Export],
    inputs: &[Value],
) -> Result<Vec<Value>, NodeError> {
    let incoming: Vec<_> = exports.iter().filter(|e| e.input).collect();
    if incoming.len() != inputs.len() {
        return Err(NodeError::Asset("input count".into()));
    }
    for (exp, value) in incoming.iter().zip(inputs.iter()) {
        let slot = eval.mem_mut(exp.node);
        let changed = match &slot.injected {
            Some(old) => !same_value(old, value),
            None => true,
        };
        slot.injected = Some(value.clone());
        if changed {
            eval.taint(graph, exp.node);
        }
    }
    let mut outs = Vec::new();
    for exp in exports.iter().filter(|e| !e.input) {
        let value = eval
            .evaluate(graph, reg, exp.node, &exp.port)
            .map_err(|e| NodeError::Asset(e.to_string()))?;
        outs.push(value);
    }
    Ok(outs)
}

pub fn save_asset(path: &Path, graph: &Graph) -> Result<(), NodeError> {
    if graph.schema_kind != "subgraph" {
        return Err(NodeError::Asset("kind".into()));
    }
    let text = format::write_graph(graph).map_err(format_to_node)?;
    let tmp = path.with_extension("tmp");
    if let Err(err) = fs::write(&tmp, &text) {
        let _ = fs::remove_file(&tmp);
        return Err(NodeError::Asset(err.to_string()));
    }
    if let Err(err) = fs::rename(&tmp, path) {
        let _ = fs::remove_file(&tmp);
        return Err(NodeError::Asset(err.to_string()));
    }
    Ok(())
}

pub fn load_asset(reg: &KindRegistry, rel: &str) -> Result<Graph, NodeError> {
    check_rel_path(rel)?;
    let text = read_asset(reg, rel)?;
    let mut stack = Vec::new();
    load_text(reg, rel, &text, &mut stack, 1)
}

pub fn invalidate_asset(eval: &mut Evaluator, graph: &Graph, rel: &str) {
    let ids: Vec<NodeId> = graph
        .nodes()
        .filter(|n| n.type_name == "instance" && graph.param(n.id, "asset").and_then(Value::as_text) == Some(rel))
        .map(|n| n.id)
        .collect();
    for id in ids {
        eval.taint(graph, id);
        let mem = eval.mem_mut(id);
        mem.inner_source.clear();
        mem.inner_graph = None;
        mem.inner_eval = None;
    }
}

pub struct Reload;

fn load_text(
    reg: &KindRegistry,
    rel: &str,
    text: &str,
    stack: &mut Vec<String>,
    depth: u32,
) -> Result<Graph, NodeError> {
    if depth > MAX_ASSET_DEPTH {
        return Err(NodeError::Depth);
    }
    if stack.iter().any(|s| s == rel) {
        return Err(NodeError::Recursion);
    }
    stack.push(rel.to_string());
    let graph = format::parse_graph(text, reg).map_err(format_to_node)?;
    let children: Vec<String> = graph
        .nodes()
        .filter(|n| n.type_name == "instance")
        .filter_map(|n| graph.param(n.id, "asset").and_then(Value::as_text).map(|s| s.to_string()))
        .collect();
    for child in children {
        check_rel_path(&child)?;
        let child_text = read_asset(reg, &child)?;
        let _ = load_text(reg, &child, &child_text, stack, depth + 1)?;
    }
    stack.pop();
    Ok(graph)
}

fn ports_of(
    reg: &KindRegistry,
    params: &[Value],
) -> Result<(Vec<PortDesc>, Vec<PortDesc>), NodeError> {
    let rel = match asset_param(params) {
        Ok(r) if !r.is_empty() => r,
        _ => return Ok((Vec::new(), Vec::new())),
    };
    check_rel_path(rel)?;
    let text = match read_asset(reg, rel) {
        Ok(t) => t,
        Err(_) => return Ok((Vec::new(), Vec::new())),
    };
    let mut stack = Vec::new();
    let graph = load_text(reg, rel, &text, &mut stack, 1)?;
    let mut inputs = Vec::new();
    let mut outputs = Vec::new();
    for exp in &graph.exports {
        let port = PortDesc {
            name: exp.name.clone(),
            ty: exp.ty.clone(),
        };
        if exp.input {
            inputs.push(port);
        } else {
            outputs.push(port);
        }
    }
    Ok((inputs, outputs))
}

fn asset_param(params: &[Value]) -> Result<&str, NodeError> {
    params
        .first()
        .and_then(Value::as_text)
        .ok_or_else(|| NodeError::BadParam("asset".into()))
}

pub fn check_rel_path(path: &str) -> Result<(), NodeError> {
    if path.is_empty()
        || path.starts_with('/')
        || path.starts_with('\\')
        || path.contains('\\')
        || (path.len() >= 2 && path.as_bytes()[1] == b':')
    {
        return Err(NodeError::Asset("bad path".into()));
    }
    let parts: Vec<&str> = path.split('/').collect();
    if parts.iter().any(|p| p.is_empty() || *p == "." || *p == "..") {
        return Err(NodeError::Asset("bad path".into()));
    }
    for part in Path::new(path).components() {
        if !matches!(part, Component::Normal(_)) {
            return Err(NodeError::Asset("bad path".into()));
        }
    }
    Ok(())
}

fn read_asset(reg: &KindRegistry, rel: &str) -> Result<String, NodeError> {
    check_rel_path(rel)?;
    let path = reg.asset_base.join(rel);
    fs::read_to_string(&path).map_err(|_| NodeError::Asset("missing".into()))
}

fn format_to_node(err: FormatError) -> NodeError {
    match err {
        FormatError::UnknownVersion => NodeError::Asset("unknown version".into()),
        other => NodeError::Asset(other.to_string()),
    }
}
