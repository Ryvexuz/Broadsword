//! Editor model. It owns a graph, a registry and the undo stack.
//! It does not know what a node computes.

use std::collections::BTreeSet;

use crate::eval::{EvalError, Evaluator};
use crate::graph::{Graph, GraphError, NodeId};
use crate::history::{Command, History, HISTORY_CAP};
use crate::kind::KindRegistry;
use crate::value::Value;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Pointer {
    pub x: f32,
    pub y: f32,
    pub down: bool,
}

pub struct Editor {
    pub graph: Graph,
    registry: KindRegistry,
    history: History,
    selection: BTreeSet<NodeId>,
    eval: Evaluator,
}

impl Editor {
    pub fn new(registry: KindRegistry) -> Self {
        Self {
            graph: Graph::new("graph"),
            registry,
            history: History::new(HISTORY_CAP),
            selection: BTreeSet::new(),
            eval: Evaluator::new(),
        }
    }

    pub fn registry(&self) -> &KindRegistry {
        &self.registry
    }

    pub fn registry_mut(&mut self) -> &mut KindRegistry {
        &mut self.registry
    }

    pub fn selection(&self) -> &BTreeSet<NodeId> {
        &self.selection
    }

    pub fn select(&mut self, id: NodeId) {
        self.selection.insert(id);
    }

    pub fn clear_selection(&mut self) {
        self.selection.clear();
    }

    pub fn eval_mut(&mut self) -> &mut Evaluator {
        &mut self.eval
    }

    pub fn dirty_ids(&self) -> BTreeSet<NodeId> {
        let mut out = BTreeSet::new();
        for id in self.graph.peek_dirty_roots() {
            out.insert(*id);
            for d in self.graph.descendants(*id) {
                out.insert(d);
            }
        }
        for id in self.graph.node_ids() {
            if self.eval.is_dirty(id) {
                out.insert(id);
            }
        }
        out
    }

    pub fn do_cmd(&mut self, cmd: Command) -> Result<(), GraphError> {
        let inverse = cmd.apply(&mut self.graph, &self.registry)?;
        self.history.push(inverse);
        Ok(())
    }

    pub fn add_node(&mut self, type_name: &str, x: f32, y: f32) -> Result<NodeId, GraphError> {
        let before = self.graph.node_ids();
        self.do_cmd(Command::AddNode {
            type_name: type_name.to_string(),
            x,
            y,
        })?;
        let after = self.graph.node_ids();
        after
            .into_iter()
            .find(|id| !before.contains(id))
            .ok_or(GraphError::BadParam("add".into()))
    }

    pub fn remove_node(&mut self, id: NodeId) -> Result<(), GraphError> {
        self.do_cmd(Command::RemoveNode { id })?;
        self.selection.remove(&id);
        self.eval.drop_node(id);
        Ok(())
    }

    pub fn connect(
        &mut self,
        from: NodeId,
        from_port: &str,
        to: NodeId,
        to_port: &str,
    ) -> Result<(), GraphError> {
        self.do_cmd(Command::Connect {
            edge: crate::graph::Edge {
                from_node: from,
                from_port: from_port.to_string(),
                to_node: to,
                to_port: to_port.to_string(),
            },
        })
    }

    pub fn disconnect(&mut self, to: NodeId, to_port: &str) -> Result<(), GraphError> {
        self.do_cmd(Command::Disconnect {
            to_node: to,
            to_port: to_port.to_string(),
        })
    }

    pub fn set_param(&mut self, id: NodeId, name: &str, value: Value) -> Result<(), GraphError> {
        self.do_cmd(Command::SetParam {
            id,
            name: name.to_string(),
            value,
        })
    }

    pub fn move_node(&mut self, id: NodeId, x: f32, y: f32) -> Result<(), GraphError> {
        self.do_cmd(Command::Move { id, x, y })
    }

    pub fn undo(&mut self) -> Result<(), GraphError> {
        self.history.undo(&mut self.graph, &self.registry)
    }

    pub fn redo(&mut self) -> Result<(), GraphError> {
        self.history.redo(&mut self.graph, &self.registry)
    }

    pub fn evaluate(&mut self, node: NodeId, port: &str) -> Result<Value, EvalError> {
        self.eval.evaluate(&mut self.graph, &self.registry, node, port)
    }

    pub fn pointer(&mut self, input: Pointer) {
        if !input.down {
            return;
        }
        let mut hit = None;
        for node in self.graph.nodes() {
            if (node.x - input.x).abs() <= 8.0 && (node.y - input.y).abs() <= 4.0 {
                hit = Some(node.id);
            }
        }
        self.selection.clear();
        if let Some(id) = hit {
            self.selection.insert(id);
        }
    }
}
