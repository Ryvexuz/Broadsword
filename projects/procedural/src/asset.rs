//! The asset is the graph file plus one line per exposed parameter.
//! A second process needs only this text.

use std::fs;
use std::path::Path;

use nodegraph::{parse_graph, write_graph, Graph, KindRegistry, Value};

use crate::ops::register;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Exposed {
    pub name: String,
    pub node: u32,
    pub param: String,
}

#[derive(Clone, Debug)]
pub struct Asset {
    pub graph: Graph,
    pub exposed: Vec<Exposed>,
    pub output: u32,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum AssetError {
    Bad,
    Io,
}

pub fn save_asset(path: &Path, asset: &Asset) -> Result<(), AssetError> {
    let mut text = String::from("procedural-asset 1\n");
    text.push_str(&format!("output {}\n", asset.output));
    for e in &asset.exposed {
        text.push_str(&format!("param {} {} {}\n", e.name, e.node, e.param));
    }
    text.push_str("---\n");
    text.push_str(&write_graph(&asset.graph).map_err(|_| AssetError::Bad)?);
    let tmp = path.with_extension("tmp");
    fs::write(&tmp, text).map_err(|_| AssetError::Io)?;
    fs::rename(&tmp, path).map_err(|_| {
        let _ = fs::remove_file(&tmp);
        AssetError::Io
    })?;
    Ok(())
}

pub fn load_asset(path: &Path) -> Result<Asset, AssetError> {
    let text = fs::read_to_string(path).map_err(|_| AssetError::Io)?;
    if text.chars().any(|c| c == '\r') {
        return Err(AssetError::Bad);
    }
    let (head, body) = text.split_once("---\n").ok_or(AssetError::Bad)?;
    let mut lines = head.lines();
    if lines.next() != Some("procedural-asset 1") {
        return Err(AssetError::Bad);
    }
    let mut exposed = Vec::new();
    let mut output = None;
    for line in lines {
        let mut p = line.split(' ');
        match p.next() {
            Some("output") => {
                output = Some(p.next().ok_or(AssetError::Bad)?.parse().map_err(|_| AssetError::Bad)?);
                if p.next().is_some() {
                    return Err(AssetError::Bad);
                }
                continue;
            }
            Some("param") => {}
            _ => return Err(AssetError::Bad),
        }
        let name = p.next().ok_or(AssetError::Bad)?.to_string();
        let node: u32 = p.next().ok_or(AssetError::Bad)?.parse().map_err(|_| AssetError::Bad)?;
        let param = p.next().ok_or(AssetError::Bad)?.to_string();
        if p.next().is_some() || name.is_empty() {
            return Err(AssetError::Bad);
        }
        exposed.push(Exposed { name, node, param });
    }
    let mut reg = KindRegistry::new();
    register(&mut reg);
    let graph = parse_graph(body, &reg).map_err(|_| AssetError::Bad)?;
    let output = output.ok_or(AssetError::Bad)?;
    Ok(Asset {
        graph,
        exposed,
        output,
    })
}

pub fn set_exposed(asset: &mut Asset, reg: &KindRegistry, name: &str, value: i64) -> Result<(), AssetError> {
    let exp = asset
        .exposed
        .iter()
        .find(|e| e.name == name)
        .ok_or(AssetError::Bad)?;
    asset
        .graph
        .set_param(reg, exp.node, &exp.param, Value::Int(value))
        .map_err(|_| AssetError::Bad)?;
    Ok(())
}
