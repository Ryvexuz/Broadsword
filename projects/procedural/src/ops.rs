//! Box, move, repeat, and tag, registered as graph kinds.

use nodegraph::{
    Evaluator, Graph, KindRegistry, NodeError, NodeKind, NodeMem, ParamDesc, PortDesc, Value,
    ValueType,
};

use crate::mesh::{decode, encode, Mesh};
use crate::script::eval_material;
use crate::{MAX_DIM, MAX_FLOORS};

pub struct Building {
    pub width: i64,
    pub depth: i64,
    pub floor_height: i64,
    pub floors: i64,
    pub script: String,
}

pub fn register(reg: &mut KindRegistry) {
    reg.register(Box::new(Op { name: "box", kind: Kind::Box })).unwrap();
    reg.register(Box::new(Op { name: "move", kind: Kind::Move })).unwrap();
    reg.register(Box::new(Op { name: "repeat", kind: Kind::Repeat })).unwrap();
    reg.register(Box::new(Op { name: "tag", kind: Kind::Tag })).unwrap();
}

pub fn build_graph(reg: &KindRegistry, spec: &Building) -> Result<(Graph, u32), nodegraph::GraphError> {
    let mut g = Graph::new("graph");
    let box_id = g.add_node(reg, "box", 0.0, 0.0)?;
    g.set_param(reg, box_id, "w", Value::Int(spec.width))?;
    g.set_param(reg, box_id, "d", Value::Int(spec.depth))?;
    g.set_param(reg, box_id, "h", Value::Int(spec.floor_height))?;
    let rep = g.add_node(reg, "repeat", 20.0, 0.0)?;
    g.set_param(reg, rep, "count", Value::Int(spec.floors))?;
    g.set_param(reg, rep, "step", Value::Int(spec.floor_height))?;
    g.connect(reg, box_id, "out", rep, "mesh")?;
    let tag = g.add_node(reg, "tag", 40.0, 0.0)?;
    g.set_param(reg, tag, "script", Value::Text(spec.script.clone()))?;
    g.connect(reg, rep, "out", tag, "mesh")?;
    Ok((g, tag))
}

pub fn evaluate_building(spec: &Building) -> Result<Mesh, NodeError> {
    let mut reg = KindRegistry::new();
    register(&mut reg);
    let (mut g, out) = build_graph(&reg, spec).map_err(|e| NodeError::Asset(e.to_string()))?;
    let mut ev = Evaluator::new();
    match ev
        .evaluate(&mut g, &reg, out, "out")
        .map_err(|e| NodeError::Asset(e.to_string()))?
    {
        Value::Blob { type_name, bytes } if type_name == "mesh" => decode(&bytes).map_err(|_| NodeError::Asset("mesh".into())),
        _ => Err(NodeError::Asset("mesh".into())),
    }
}

struct Op {
    name: &'static str,
    kind: Kind,
}

#[derive(Clone, Copy)]
enum Kind {
    Box,
    Move,
    Repeat,
    Tag,
}

fn mesh_port(name: &str) -> PortDesc {
    PortDesc {
        name: name.into(),
        ty: ValueType::Blob("mesh".into()),
    }
}

fn int_param(name: &str, default: i64) -> ParamDesc {
    ParamDesc {
        name: name.into(),
        ty: ValueType::Int,
        default: Value::Int(default),
    }
}

impl NodeKind for Op {
    fn type_name(&self) -> &str {
        self.name
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        match self.kind {
            Kind::Box => Vec::new(),
            _ => vec![mesh_port("mesh")],
        }
    }
    fn outputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        vec![mesh_port("out")]
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        match self.kind {
            Kind::Box => vec![int_param("w", 10), int_param("d", 8), int_param("h", 3)],
            Kind::Move => vec![int_param("dx", 0), int_param("dy", 0), int_param("dz", 0)],
            Kind::Repeat => vec![int_param("count", 1), int_param("step", 3)],
            Kind::Tag => vec![ParamDesc {
                name: "script".into(),
                ty: ValueType::Text,
                default: Value::Text("material = plaster".into()),
            }],
        }
    }
    fn eval(
        &self,
        _: &KindRegistry,
        _: &mut NodeMem,
        _: u32,
        params: &[Value],
        inputs: &[Value],
        _: u32,
    ) -> Result<Vec<Value>, NodeError> {
        let mesh = match self.kind {
            Kind::Box => {
                let w = dim(params, 0)?;
                let d = dim(params, 1)?;
                let h = dim(params, 2)?;
                box_mesh(w, d, h)
            }
            Kind::Move => {
                let mut mesh = input_mesh(inputs)?;
                let dx = params.get(0).and_then(Value::as_int).unwrap_or(0);
                let dy = params.get(1).and_then(Value::as_int).unwrap_or(0);
                let dz = params.get(2).and_then(Value::as_int).unwrap_or(0);
                for v in &mut mesh.verts {
                    v[0] += dx;
                    v[1] += dy;
                    v[2] += dz;
                }
                mesh
            }
            Kind::Repeat => {
                let src = input_mesh(inputs)?;
                let count = params.get(0).and_then(Value::as_int).unwrap_or(1);
                let step = params.get(1).and_then(Value::as_int).unwrap_or(0);
                if !(1..=MAX_FLOORS).contains(&count) || !(1..=MAX_DIM).contains(&step) {
                    return Err(NodeError::BadParam("count".into()));
                }
                repeat(&src, count, step)
            }
            Kind::Tag => {
                let mut mesh = input_mesh(inputs)?;
                let script = params
                    .first()
                    .and_then(Value::as_text)
                    .ok_or_else(|| NodeError::BadParam("script".into()))?;
                for (i, floor) in mesh.floor.iter().enumerate() {
                    mesh.material[i] = eval_material(script, *floor).map_err(|_| NodeError::BadParam("script".into()))?;
                }
                mesh
            }
        };
        Ok(vec![Value::Blob {
            type_name: "mesh".into(),
            bytes: encode(&mesh),
        }])
    }
}

fn dim(params: &[Value], i: usize) -> Result<i64, NodeError> {
    let v = params.get(i).and_then(Value::as_int).ok_or_else(|| NodeError::BadParam("dim".into()))?;
    if (1..=MAX_DIM).contains(&v) {
        Ok(v)
    } else {
        Err(NodeError::BadParam("dim".into()))
    }
}

fn input_mesh(inputs: &[Value]) -> Result<Mesh, NodeError> {
    match inputs.first() {
        Some(Value::Blob { type_name, bytes }) if type_name == "mesh" => {
            decode(bytes).map_err(|_| NodeError::Asset("mesh".into()))
        }
        _ => Err(NodeError::MissingInput("mesh".into())),
    }
}

fn box_mesh(w: i64, d: i64, h: i64) -> Mesh {
    let verts = vec![
        [0, 0, 0],
        [w, 0, 0],
        [w, 0, d],
        [0, 0, d],
        [0, h, 0],
        [w, h, 0],
        [w, h, d],
        [0, h, d],
    ];
    let tris = vec![
        [0, 2, 1],
        [0, 3, 2],
        [4, 5, 6],
        [4, 6, 7],
        [0, 1, 5],
        [0, 5, 4],
        [3, 6, 2],
        [3, 7, 6],
        [0, 4, 7],
        [0, 7, 3],
        [1, 2, 6],
        [1, 6, 5],
    ];
    Mesh {
        verts,
        tris,
        floor: vec![0; 12],
        material: vec!["unset".into(); 12],
    }
}

fn repeat(src: &Mesh, count: i64, step: i64) -> Mesh {
    let mut mesh = Mesh {
        verts: Vec::new(),
        tris: Vec::new(),
        floor: Vec::new(),
        material: Vec::new(),
    };
    for i in 0..count {
        let base = mesh.verts.len() as u32;
        for v in &src.verts {
            mesh.verts.push([v[0], v[1] + i * step, v[2]]);
        }
        for t in &src.tris {
            mesh.tris.push([t[0] + base, t[1] + base, t[2] + base]);
        }
        for _ in &src.floor {
            mesh.floor.push(i);
            mesh.material.push("unset".into());
        }
    }
    mesh
}
