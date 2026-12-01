//! Versioned text form. A change to the fields is a schema bump.
//! See `docs/FORMAT.md`.

use crate::graph::{check_name, Export, Graph, GraphError};
use crate::kind::KindRegistry;
use crate::value::{Value, ValueType};

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum FormatError {
    UnknownVersion,
    Control,
    Truncated,
    BadRecord,
    BadNumber,
    NonFinite,
    DuplicateId,
    MissingNode,
    Graph(String),
}

impl std::fmt::Display for FormatError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{self:?}")
    }
}

pub fn write_graph(graph: &Graph) -> Result<String, FormatError> {
    let mut s = String::new();
    s.push_str("schema=1\n");
    s.push_str(&format!("kind={}\n", graph.schema_kind));
    s.push_str("nodes\n");
    for node in graph.nodes() {
        s.push_str(&format!(
            "{},{},{},{},{}\n",
            node.id,
            node.type_name,
            format_f64(node.x as f64)?,
            format_f64(node.y as f64)?,
            encode_params(&node.params)?
        ));
    }
    s.push_str("edges\n");
    let mut edges: Vec<_> = graph.edges().to_vec();
    edges.sort_by(|a, b| {
        (a.from_node, &a.from_port, a.to_node, &a.to_port).cmp(&(
            b.from_node,
            &b.from_port,
            b.to_node,
            &b.to_port,
        ))
    });
    for e in edges {
        s.push_str(&format!(
            "{}.{},{}.{}\n",
            e.from_node, e.from_port, e.to_node, e.to_port
        ));
    }
    s.push_str("exports\n");
    for ex in &graph.exports {
        s.push_str(&format!(
            "{},{},{},{},{}\n",
            ex.name,
            ex.node,
            ex.port,
            if ex.input { "in" } else { "out" },
            type_token(&ex.ty)
        ));
    }
    Ok(s)
}

pub fn parse_graph(text: &str, reg: &KindRegistry) -> Result<Graph, FormatError> {
    if text.chars().any(|c| c == '\r' || (c.is_control() && c != '\n')) {
        return Err(FormatError::Control);
    }
    if text.is_empty() {
        return Err(FormatError::Truncated);
    }
    if !text.ends_with('\n') {
        return Err(FormatError::Truncated);
    }
    let lines: Vec<&str> = text.lines().collect();
    if lines.len() < 2 {
        return Err(FormatError::Truncated);
    }
    let schema = lines[0]
        .strip_prefix("schema=")
        .ok_or(FormatError::BadRecord)?;
    if schema != "1" {
        return Err(FormatError::UnknownVersion);
    }
    let kind = lines[1]
        .strip_prefix("kind=")
        .ok_or(FormatError::BadRecord)?;
    if kind != "graph" && kind != "subgraph" {
        return Err(FormatError::BadRecord);
    }
    let mut graph = Graph::new(kind);
    let mut section = "";
    for line in &lines[2..] {
        if line.is_empty() {
            return Err(FormatError::BadRecord);
        }
        if *line == "nodes" || *line == "edges" || *line == "exports" {
            section = line;
            continue;
        }
        match section {
            "nodes" => parse_node(&mut graph, reg, line)?,
            "edges" => parse_edge(&mut graph, reg, line)?,
            "exports" => parse_export(&mut graph, line)?,
            _ => return Err(FormatError::BadRecord),
        }
    }
    let _ = graph.take_dirty_roots();
    Ok(graph)
}

fn parse_node(graph: &mut Graph, reg: &KindRegistry, line: &str) -> Result<(), FormatError> {
    let parts: Vec<&str> = split_commas(line, 5)?;
    let id: u32 = parts[0].parse().map_err(|_| FormatError::BadRecord)?;
    let type_name = parts[1];
    if reg.get(type_name).is_none() {
        return Err(FormatError::BadRecord);
    }
    check_token(type_name)?;
    let x = parse_f64(parts[2])? as f32;
    let y = parse_f64(parts[3])? as f32;
    let id_assigned = graph
        .add_node(reg, type_name, x, y)
        .map_err(|e| FormatError::Graph(e.to_string()))?;
    if id_assigned != id {
        return Err(FormatError::DuplicateId);
    }
    if graph.node(id).is_none() {
        return Err(FormatError::DuplicateId);
    }
    if !parts[4].is_empty() {
        let kind = reg.get(type_name).ok_or(FormatError::BadRecord)?;
        let defs = kind.param_defs();
        for pair in parts[4].split(';') {
            let (name, raw) = pair.split_once('=').ok_or(FormatError::BadRecord)?;
            check_token(name)?;
            let def = defs.iter().find(|d| d.name == name).ok_or(FormatError::BadRecord)?;
            let value = decode_typed(raw, &def.ty)?;
            graph
                .set_param(reg, id, name, value)
                .map_err(|_| FormatError::BadRecord)?;
        }
    }
    Ok(())
}

fn parse_edge(graph: &mut Graph, reg: &KindRegistry, line: &str) -> Result<(), FormatError> {
    let (left, right) = line.split_once(',').ok_or(FormatError::BadRecord)?;
    let (from_id, from_port) = split_port(left)?;
    let (to_id, to_port) = split_port(right)?;
    graph
        .connect(reg, from_id, from_port, to_id, to_port)
        .map_err(|e| match e {
            GraphError::MissingNode(_) => FormatError::MissingNode,
            _ => FormatError::BadRecord,
        })?;
    Ok(())
}

fn parse_export(graph: &mut Graph, line: &str) -> Result<(), FormatError> {
    let parts = split_commas(line, 5)?;
    check_token(parts[0])?;
    check_token(parts[2])?;
    let node: u32 = parts[1].parse().map_err(|_| FormatError::BadRecord)?;
    let input = match parts[3] {
        "in" => true,
        "out" => false,
        _ => return Err(FormatError::BadRecord),
    };
    let ty = parse_type(parts[4])?;
    graph
        .add_export(Export {
            name: parts[0].to_string(),
            node,
            port: parts[2].to_string(),
            input,
            ty,
        })
        .map_err(|_| FormatError::BadRecord)?;
    Ok(())
}

fn split_port(text: &str) -> Result<(u32, &str), FormatError> {
    let (id, port) = text.split_once('.').ok_or(FormatError::BadRecord)?;
    check_token(port)?;
    let id = id.parse().map_err(|_| FormatError::BadRecord)?;
    Ok((id, port))
}

fn split_commas(line: &str, n: usize) -> Result<Vec<&str>, FormatError> {
    let parts: Vec<&str> = line.split(',').collect();
    if parts.len() != n {
        return Err(FormatError::BadRecord);
    }
    Ok(parts)
}

fn encode_params(params: &[(String, Value)]) -> Result<String, FormatError> {
    let mut parts = Vec::new();
    for (name, value) in params {
        parts.push(format!("{name}={}", encode_value(value)?));
    }
    Ok(parts.join(";"))
}

fn encode_value(value: &Value) -> Result<String, FormatError> {
    match value {
        Value::Bool(true) => Ok("true".into()),
        Value::Bool(false) => Ok("false".into()),
        Value::Int(v) => Ok(v.to_string()),
        Value::F64(v) => format_f64(*v),
        Value::Text(v) => {
            check_token(v)?;
            Ok(v.clone())
        }
        Value::Image(_) | Value::Blob { .. } => Err(FormatError::BadRecord),
    }
}

fn decode_typed(raw: &str, ty: &ValueType) -> Result<Value, FormatError> {
    match ty {
        ValueType::Bool => match raw {
            "true" => Ok(Value::Bool(true)),
            "false" => Ok(Value::Bool(false)),
            _ => Err(FormatError::BadRecord),
        },
        ValueType::Int => {
            if raw.contains('.') {
                return Err(FormatError::BadRecord);
            }
            let v: i64 = raw.parse().map_err(|_| FormatError::BadNumber)?;
            Ok(Value::Int(v))
        }
        ValueType::F64 => Ok(Value::F64(parse_f64(raw)?)),
        ValueType::Text => {
            check_token(raw)?;
            Ok(Value::Text(raw.to_string()))
        }
        ValueType::Image | ValueType::Blob(_) => Err(FormatError::BadRecord),
    }
}

fn type_token(ty: &ValueType) -> &'static str {
    match ty {
        ValueType::Bool => "bool",
        ValueType::Int => "int",
        ValueType::F64 => "f64",
        ValueType::Text => "text",
        ValueType::Image => "image",
        ValueType::Blob(_) => "blob",
    }
}

fn parse_type(raw: &str) -> Result<ValueType, FormatError> {
    Ok(match raw {
        "bool" => ValueType::Bool,
        "int" => ValueType::Int,
        "f64" => ValueType::F64,
        "text" => ValueType::Text,
        "image" => ValueType::Image,
        _ => return Err(FormatError::BadRecord),
    })
}

pub fn format_f64(v: f64) -> Result<String, FormatError> {
    if !v.is_finite() {
        return Err(FormatError::NonFinite);
    }
    if v == 0.0 {
        return Ok("0".into());
    }
    for prec in 0..=16 {
        let s = format!("{v:.prec$}");
        let trimmed = trim_zeros(&s);
        if trimmed.parse::<f64>().ok() == Some(v) {
            return Ok(trimmed);
        }
    }
    Err(FormatError::BadNumber)
}

fn trim_zeros(s: &str) -> String {
    if !s.contains('.') {
        return s.to_string();
    }
    let t = s.trim_end_matches('0').trim_end_matches('.');
    if t.is_empty() || t == "-" {
        "0".into()
    } else {
        t.to_string()
    }
}

fn parse_f64(raw: &str) -> Result<f64, FormatError> {
    if raw.chars().any(|c| c == 'N' || c == 'n' || c == 'i' || c == 'I') {
        return Err(FormatError::NonFinite);
    }
    let v: f64 = raw.parse().map_err(|_| FormatError::BadNumber)?;
    if !v.is_finite() {
        return Err(FormatError::NonFinite);
    }
    Ok(v)
}

fn check_token(name: &str) -> Result<(), FormatError> {
    check_name(name).map_err(|_| FormatError::BadRecord)
}
