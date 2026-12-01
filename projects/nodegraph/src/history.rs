//! Undo stack. A command applies and returns the command that undoes it.
//! This is a local copy of the command pattern. It does not link another crate.

use crate::graph::{Edge, Graph, GraphError, Node};
use crate::kind::KindRegistry;
use crate::value::Value;

pub const HISTORY_CAP: usize = 10_000;

#[derive(Clone, Debug)]
pub enum Command {
    AddNode { type_name: String, x: f32, y: f32 },
    RemoveNode { id: u32 },
    RestoreNode { node: Node },
    Connect { edge: Edge },
    Disconnect { to_node: u32, to_port: String },
    SetParam { id: u32, name: String, value: Value },
    Move { id: u32, x: f32, y: f32 },
}

impl Command {
    pub fn apply(self, graph: &mut Graph, reg: &KindRegistry) -> Result<Command, GraphError> {
        match self {
            Command::AddNode { type_name, x, y } => {
                let id = graph.add_node(reg, &type_name, x, y)?;
                Ok(Command::RemoveNode { id })
            }
            Command::RemoveNode { id } => {
                let node = graph.remove_node(id)?;
                Ok(Command::RestoreNode { node })
            }
            Command::RestoreNode { node } => {
                let id = node.id;
                let type_name = node.type_name.clone();
                let x = node.x;
                let y = node.y;
                graph.restore_node(node)?;
                let _ = (type_name, x, y, id);
                Ok(Command::RemoveNode { id })
            }
            Command::Connect { edge } => {
                graph.connect(
                    reg,
                    edge.from_node,
                    &edge.from_port,
                    edge.to_node,
                    &edge.to_port,
                )?;
                Ok(Command::Disconnect {
                    to_node: edge.to_node,
                    to_port: edge.to_port,
                })
            }
            Command::Disconnect { to_node, to_port } => {
                let edge = graph.disconnect(to_node, &to_port)?;
                Ok(Command::Connect { edge })
            }
            Command::SetParam { id, name, value } => {
                let old = graph.set_param(reg, id, &name, value.clone())?;
                Ok(Command::SetParam {
                    id,
                    name,
                    value: old,
                })
            }
            Command::Move { id, x, y } => {
                let (ox, oy) = graph.move_node(id, x, y)?;
                Ok(Command::Move {
                    id,
                    x: ox,
                    y: oy,
                })
            }
        }
    }
}

#[derive(Clone, Debug)]
pub struct History {
    undo: Vec<Command>,
    redo: Vec<Command>,
    cap: usize,
}

impl History {
    pub fn new(cap: usize) -> Self {
        Self {
            undo: Vec::new(),
            redo: Vec::new(),
            cap,
        }
    }

    pub fn push(&mut self, inverse: Command) {
        self.redo.clear();
        self.undo.push(inverse);
        if self.undo.len() > self.cap {
            self.undo.remove(0);
        }
    }

    pub fn undo(&mut self, graph: &mut Graph, reg: &KindRegistry) -> Result<(), GraphError> {
        let cmd = self.undo.pop().ok_or(GraphError::BadParam("undo".into()))?;
        let inverse = cmd.apply(graph, reg)?;
        self.redo.push(inverse);
        Ok(())
    }

    pub fn redo(&mut self, graph: &mut Graph, reg: &KindRegistry) -> Result<(), GraphError> {
        let cmd = self.redo.pop().ok_or(GraphError::BadParam("redo".into()))?;
        let inverse = cmd.apply(graph, reg)?;
        self.undo.push(inverse);
        Ok(())
    }

    pub fn can_undo(&self) -> bool {
        !self.undo.is_empty()
    }

    pub fn len(&self) -> usize {
        self.undo.len()
    }
}

impl Default for History {
    fn default() -> Self {
        Self::new(HISTORY_CAP)
    }
}
