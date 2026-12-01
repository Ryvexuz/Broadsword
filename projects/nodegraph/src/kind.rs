//! A kind is a named computation. The evaluator never inspects it.

use crate::value::{Value, ValueType};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PortDesc {
    pub name: String,
    pub ty: ValueType,
}

#[derive(Clone, Debug, PartialEq)]
pub struct ParamDesc {
    pub name: String,
    pub ty: ValueType,
    pub default: Value,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum NodeError {
    DivideByZero,
    SizeMismatch { expected: (u32, u32), got: (u32, u32) },
    NonFinite,
    MissingInput(String),
    BadParam(String),
    UnknownType(String),
    Asset(String),
    Depth,
    Recursion,
    Panic(String),
    Fault,
}

impl std::fmt::Display for NodeError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            NodeError::DivideByZero => write!(f, "divide by zero"),
            NodeError::SizeMismatch { expected, got } => {
                write!(f, "size mismatch {expected:?} vs {got:?}")
            }
            NodeError::NonFinite => write!(f, "non-finite"),
            NodeError::MissingInput(n) => write!(f, "missing input {n}"),
            NodeError::BadParam(n) => write!(f, "bad param {n}"),
            NodeError::UnknownType(n) => write!(f, "unknown type {n}"),
            NodeError::Asset(n) => write!(f, "asset {n}"),
            NodeError::Depth => write!(f, "asset depth"),
            NodeError::Recursion => write!(f, "asset recursion"),
            NodeError::Panic(n) => write!(f, "panic {n}"),
            NodeError::Fault => write!(f, "fault"),
        }
    }
}

pub struct NodeMem {
    pub inner_source: String,
    pub inner_graph: Option<Box<crate::graph::Graph>>,
    pub inner_eval: Option<Box<crate::eval::Evaluator>>,
    pub injected: Option<Value>,
}

impl Default for NodeMem {
    fn default() -> Self {
        Self {
            inner_source: String::new(),
            inner_graph: None,
            inner_eval: None,
            injected: None,
        }
    }
}

impl std::fmt::Debug for NodeMem {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("NodeMem")
    }
}

pub trait NodeKind: Send + Sync {
    fn type_name(&self) -> &str;
    fn inputs(&self, reg: &KindRegistry, params: &[Value]) -> Vec<PortDesc>;
    fn outputs(&self, reg: &KindRegistry, params: &[Value]) -> Vec<PortDesc>;
    fn param_defs(&self) -> Vec<ParamDesc>;
    fn eval(
        &self,
        reg: &KindRegistry,
        mem: &mut NodeMem,
        node: u32,
        params: &[Value],
        inputs: &[Value],
        depth: u32,
    ) -> Result<Vec<Value>, NodeError>;
}

#[derive(Default)]
pub struct KindRegistry {
    kinds: Vec<Box<dyn NodeKind>>,
    names: Vec<String>,
    pub asset_base: std::path::PathBuf,
}

impl KindRegistry {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn register(&mut self, kind: Box<dyn NodeKind>) -> Result<(), NodeError> {
        let name = kind.type_name().to_string();
        if self.names.iter().any(|n| n == &name) {
            return Err(NodeError::UnknownType(format!("duplicate {name}")));
        }
        self.names.push(name);
        self.kinds.push(kind);
        Ok(())
    }

    pub fn get(&self, name: &str) -> Option<&dyn NodeKind> {
        self.names
            .iter()
            .position(|n| n == name)
            .map(|i| self.kinds[i].as_ref())
    }

    pub fn require(&self, name: &str) -> Result<&dyn NodeKind, NodeError> {
        self.get(name)
            .ok_or_else(|| NodeError::UnknownType(name.to_string()))
    }
}

/// Fault injection for the boundary test. Not a user-facing kind.
pub struct FaultKind;

impl NodeKind for FaultKind {
    fn type_name(&self) -> &str {
        "fault"
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        Vec::new()
    }
    fn outputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        vec![PortDesc {
            name: "out".into(),
            ty: ValueType::F64,
        }]
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        vec![ParamDesc {
            name: "value".into(),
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
        _: &[Value],
        _: u32,
    ) -> Result<Vec<Value>, NodeError> {
        match params.first().and_then(Value::as_f64).unwrap_or(0.0) as i64 {
            1 => panic!("fault node"),
            2 => Err(NodeError::Fault),
            _ => Ok(vec![Value::F64(0.0)]),
        }
    }
}

pub struct LabelKind;

impl NodeKind for LabelKind {
    fn type_name(&self) -> &str {
        "label"
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        Vec::new()
    }
    fn outputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        Vec::new()
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        vec![
            ParamDesc {
                name: "title".into(),
                ty: ValueType::Text,
                default: Value::Text("note".into()),
            },
            ParamDesc {
                name: "flag".into(),
                ty: ValueType::Bool,
                default: Value::Bool(false),
            },
            ParamDesc {
                name: "n".into(),
                ty: ValueType::Int,
                default: Value::Int(0),
            },
        ]
    }
    fn eval(
        &self,
        _: &KindRegistry,
        _: &mut NodeMem,
        _: u32,
        _: &[Value],
        _: &[Value],
        _: u32,
    ) -> Result<Vec<Value>, NodeError> {
        Ok(Vec::new())
    }
}

pub struct InputKind;

impl NodeKind for InputKind {
    fn type_name(&self) -> &str {
        "input"
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        Vec::new()
    }
    fn outputs(&self, _: &KindRegistry, params: &[Value]) -> Vec<PortDesc> {
        let ty = match params.get(1).and_then(Value::as_text).unwrap_or("f64") {
            "bool" => ValueType::Bool,
            "int" => ValueType::Int,
            "text" => ValueType::Text,
            "image" => ValueType::Image,
            _ => ValueType::F64,
        };
        vec![PortDesc {
            name: "out".into(),
            ty,
        }]
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        vec![
            ParamDesc {
                name: "name".into(),
                ty: ValueType::Text,
                default: Value::Text("in".into()),
            },
            ParamDesc {
                name: "ty".into(),
                ty: ValueType::Text,
                default: Value::Text("f64".into()),
            },
        ]
    }
    fn eval(
        &self,
        _: &KindRegistry,
        mem: &mut NodeMem,
        _: u32,
        _: &[Value],
        _: &[Value],
        _: u32,
    ) -> Result<Vec<Value>, NodeError> {
        mem.injected
            .clone()
            .map(|v| vec![v])
            .ok_or_else(|| NodeError::MissingInput("injected".into()))
    }
}
