//! Nodes, typed ports and edges. A refused edit leaves the graph as it was.

use std::collections::{BTreeMap, BTreeSet, VecDeque};

use crate::kind::{KindRegistry, NodeError, ParamDesc};
use crate::value::{same_value, Value, ValueType};

pub type NodeId = u32;

#[derive(Clone, Debug, PartialEq)]
pub struct Node {
    pub id: NodeId,
    pub type_name: String,
    pub x: f32,
    pub y: f32,
    pub params: Vec<(String, Value)>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Edge {
    pub from_node: NodeId,
    pub from_port: String,
    pub to_node: NodeId,
    pub to_port: String,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Export {
    pub name: String,
    pub node: NodeId,
    pub port: String,
    pub input: bool,
    pub ty: ValueType,
}

#[derive(Clone, Debug)]
pub struct Graph {
    pub schema_kind: String,
    nodes: BTreeMap<NodeId, Node>,
    edges: Vec<Edge>,
    pub exports: Vec<Export>,
    next_id: NodeId,
    dirty_roots: Vec<NodeId>,
}

impl PartialEq for Graph {
    fn eq(&self, other: &Self) -> bool {
        self.schema_kind == other.schema_kind
            && self.nodes == other.nodes
            && self.edges == other.edges
            && self.exports == other.exports
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum GraphError {
    UnknownType(String),
    MissingNode(NodeId),
    MissingPort { node: NodeId, port: String },
    TypeMismatch { from: String, to: String },
    Cycle,
    SecondSource { node: NodeId, port: String },
    NodeInUse(NodeId),
    BadParam(String),
    BadName(String),
    Kind(NodeError),
}

impl std::fmt::Display for GraphError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{self:?}")
    }
}

impl Graph {
    pub fn new(schema_kind: &str) -> Self {
        Self {
            schema_kind: schema_kind.to_string(),
            nodes: BTreeMap::new(),
            edges: Vec::new(),
            exports: Vec::new(),
            next_id: 1,
            dirty_roots: Vec::new(),
        }
    }

    pub fn nodes(&self) -> impl Iterator<Item = &Node> {
        self.nodes.values()
    }

    pub fn node(&self, id: NodeId) -> Option<&Node> {
        self.nodes.get(&id)
    }

    pub fn edges(&self) -> &[Edge] {
        &self.edges
    }

    pub fn node_ids(&self) -> Vec<NodeId> {
        self.nodes.keys().copied().collect()
    }

    pub fn take_dirty_roots(&mut self) -> Vec<NodeId> {
        std::mem::take(&mut self.dirty_roots)
    }

    pub fn peek_dirty_roots(&self) -> &[NodeId] {
        &self.dirty_roots
    }

    pub fn mark_root(&mut self, id: NodeId) {
        self.dirty_roots.push(id);
    }

    pub fn add_node(
        &mut self,
        reg: &KindRegistry,
        type_name: &str,
        x: f32,
        y: f32,
    ) -> Result<NodeId, GraphError> {
        check_name(type_name)?;
        let kind = reg
            .get(type_name)
            .ok_or_else(|| GraphError::UnknownType(type_name.to_string()))?;
        let params = defaults(kind.param_defs());
        let id = self.next_id;
        self.next_id += 1;
        self.nodes.insert(
            id,
            Node {
                id,
                type_name: type_name.to_string(),
                x,
                y,
                params,
            },
        );
        self.dirty_roots.push(id);
        Ok(id)
    }

    /// Puts a node back at its old id. Used by undo.
    pub fn restore_node(&mut self, node: Node) -> Result<(), GraphError> {
        if self.nodes.contains_key(&node.id) {
            return Err(GraphError::BadName(format!("id {}", node.id)));
        }
        let id = node.id;
        if id >= self.next_id {
            self.next_id = id + 1;
        }
        self.nodes.insert(id, node);
        self.dirty_roots.push(id);
        Ok(())
    }

    pub fn remove_node(&mut self, id: NodeId) -> Result<Node, GraphError> {
        if !self.nodes.contains_key(&id) {
            return Err(GraphError::MissingNode(id));
        }
        if self.edges.iter().any(|e| e.from_node == id) {
            return Err(GraphError::NodeInUse(id));
        }
        self.edges.retain(|e| e.to_node != id);
        self.exports.retain(|e| e.node != id);
        let node = self.nodes.remove(&id).unwrap();
        self.dirty_roots.push(id);
        Ok(node)
    }

    pub fn connect(
        &mut self,
        reg: &KindRegistry,
        from_node: NodeId,
        from_port: &str,
        to_node: NodeId,
        to_port: &str,
    ) -> Result<(), GraphError> {
        if from_node == to_node {
            return Err(GraphError::Cycle);
        }
        let from_ty = self.port_type(reg, from_node, from_port, false)?;
        let to_ty = self.port_type(reg, to_node, to_port, true)?;
        if from_ty != to_ty {
            return Err(GraphError::TypeMismatch {
                from: format!("{from_ty:?}"),
                to: format!("{to_ty:?}"),
            });
        }
        if self
            .edges
            .iter()
            .any(|e| e.to_node == to_node && e.to_port == to_port)
        {
            return Err(GraphError::SecondSource {
                node: to_node,
                port: to_port.to_string(),
            });
        }
        if self.reaches(to_node, from_node) {
            return Err(GraphError::Cycle);
        }
        self.edges.push(Edge {
            from_node,
            from_port: from_port.to_string(),
            to_node,
            to_port: to_port.to_string(),
        });
        self.dirty_roots.push(to_node);
        Ok(())
    }

    pub fn disconnect(&mut self, to_node: NodeId, to_port: &str) -> Result<Edge, GraphError> {
        let idx = self
            .edges
            .iter()
            .position(|e| e.to_node == to_node && e.to_port == to_port)
            .ok_or(GraphError::MissingPort {
                node: to_node,
                port: to_port.to_string(),
            })?;
        let edge = self.edges.remove(idx);
        self.dirty_roots.push(to_node);
        Ok(edge)
    }

    pub fn set_param(
        &mut self,
        reg: &KindRegistry,
        id: NodeId,
        name: &str,
        value: Value,
    ) -> Result<Value, GraphError> {
        let kind_name = self
            .nodes
            .get(&id)
            .ok_or(GraphError::MissingNode(id))?
            .type_name
            .clone();
        let kind = reg
            .get(&kind_name)
            .ok_or_else(|| GraphError::UnknownType(kind_name))?;
        let defs = kind.param_defs();
        let def = defs
            .iter()
            .find(|d| d.name == name)
            .ok_or_else(|| GraphError::BadParam(name.to_string()))?;
        if value.type_of() != def.ty {
            return Err(GraphError::TypeMismatch {
                from: format!("{:?}", value.type_of()),
                to: format!("{:?}", def.ty),
            });
        }
        if let Value::F64(v) = value {
            if !v.is_finite() {
                return Err(GraphError::BadParam(name.to_string()));
            }
        }
        if let Value::Text(ref t) = value {
            check_name(t)?;
        }
        let node = self.nodes.get_mut(&id).unwrap();
        let slot = node
            .params
            .iter_mut()
            .find(|(n, _)| n == name)
            .ok_or_else(|| GraphError::BadParam(name.to_string()))?;
        if same_value(&slot.1, &value) {
            return Ok(value);
        }
        let old = std::mem::replace(&mut slot.1, value);
        self.dirty_roots.push(id);
        Ok(old)
    }

    pub fn move_node(&mut self, id: NodeId, x: f32, y: f32) -> Result<(f32, f32), GraphError> {
        let node = self.nodes.get_mut(&id).ok_or(GraphError::MissingNode(id))?;
        if !x.is_finite() || !y.is_finite() {
            return Err(GraphError::BadParam("pos".into()));
        }
        let old = (node.x, node.y);
        node.x = x;
        node.y = y;
        Ok(old)
    }

    pub fn add_export(&mut self, export: Export) -> Result<(), GraphError> {
        check_name(&export.name)?;
        if !self.nodes.contains_key(&export.node) {
            return Err(GraphError::MissingNode(export.node));
        }
        if self.exports.iter().any(|e| e.name == export.name) {
            return Err(GraphError::BadName(export.name));
        }
        self.exports.push(export);
        Ok(())
    }

    pub fn incoming(&self, id: NodeId, port: &str) -> Option<&Edge> {
        self.edges
            .iter()
            .find(|e| e.to_node == id && e.to_port == port)
    }

    pub fn descendants(&self, id: NodeId) -> Vec<NodeId> {
        let mut out = Vec::new();
        let mut seen = BTreeSet::from([id]);
        let mut q = VecDeque::from([id]);
        while let Some(n) = q.pop_front() {
            for e in &self.edges {
                if e.from_node == n && seen.insert(e.to_node) {
                    out.push(e.to_node);
                    q.push_back(e.to_node);
                }
            }
        }
        out
    }

    pub fn ancestors(&self, id: NodeId) -> Vec<NodeId> {
        let mut out = Vec::new();
        let mut seen = BTreeSet::from([id]);
        let mut q = VecDeque::from([id]);
        while let Some(n) = q.pop_front() {
            for e in &self.edges {
                if e.to_node == n && seen.insert(e.from_node) {
                    out.push(e.from_node);
                    q.push_back(e.from_node);
                }
            }
        }
        out
    }

    fn reaches(&self, start: NodeId, target: NodeId) -> bool {
        let mut seen = BTreeSet::new();
        let mut q = VecDeque::from([start]);
        while let Some(n) = q.pop_front() {
            if n == target {
                return true;
            }
            if !seen.insert(n) {
                continue;
            }
            for e in &self.edges {
                if e.from_node == n {
                    q.push_back(e.to_node);
                }
            }
        }
        false
    }

    pub fn port_type(
        &self,
        reg: &KindRegistry,
        id: NodeId,
        port: &str,
        input: bool,
    ) -> Result<ValueType, GraphError> {
        let node = self.nodes.get(&id).ok_or(GraphError::MissingNode(id))?;
        let kind = reg
            .get(&node.type_name)
            .ok_or_else(|| GraphError::UnknownType(node.type_name.clone()))?;
        let params: Vec<Value> = node.params.iter().map(|(_, v)| v.clone()).collect();
        let ports = if input {
            kind.inputs(reg, &params)
        } else {
            kind.outputs(reg, &params)
        };
        ports
            .into_iter()
            .find(|p| p.name == port)
            .map(|p| p.ty)
            .ok_or_else(|| GraphError::MissingPort {
                node: id,
                port: port.to_string(),
            })
    }

    pub fn param(&self, id: NodeId, name: &str) -> Option<&Value> {
        self.nodes
            .get(&id)?
            .params
            .iter()
            .find(|(n, _)| n == name)
            .map(|(_, v)| v)
    }
}

fn defaults(defs: Vec<ParamDesc>) -> Vec<(String, Value)> {
    defs.into_iter().map(|d| (d.name, d.default)).collect()
}

pub fn check_name(name: &str) -> Result<(), GraphError> {
    if name.is_empty() {
        return Err(GraphError::BadName(name.to_string()));
    }
    if name.contains('\\') || name.contains(',') || name.contains(';') || name.contains('\n') {
        return Err(GraphError::BadName(name.to_string()));
    }
    if name.len() >= 2 && name.as_bytes()[1] == b':' {
        return Err(GraphError::BadName(name.to_string()));
    }
    if name.chars().any(|c| c.is_control()) {
        return Err(GraphError::BadName(name.to_string()));
    }
    Ok(())
}
