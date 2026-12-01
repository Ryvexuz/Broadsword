//! Integer mesh. A building is a stack of separate closed boxes, not a boolean.

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Mesh {
    pub verts: Vec<[i64; 3]>,
    pub tris: Vec<[u32; 3]>,
    pub floor: Vec<i64>,
    pub material: Vec<String>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum MeshError {
    Bad,
}

pub fn encode(mesh: &Mesh) -> Vec<u8> {
    let mut s = String::new();
    s.push_str("mesh1\n");
    s.push_str(&format!("verts {}\n", mesh.verts.len()));
    for v in &mesh.verts {
        s.push_str(&format!("{} {} {}\n", v[0], v[1], v[2]));
    }
    s.push_str(&format!("tris {}\n", mesh.tris.len()));
    for t in &mesh.tris {
        s.push_str(&format!("{} {} {}\n", t[0], t[1], t[2]));
    }
    s.push_str(&format!("tags {}\n", mesh.floor.len()));
    for (f, m) in mesh.floor.iter().zip(mesh.material.iter()) {
        s.push_str(&format!("{f} {m}\n"));
    }
    s.into_bytes()
}

pub fn decode(bytes: &[u8]) -> Result<Mesh, MeshError> {
    let text = std::str::from_utf8(bytes).map_err(|_| MeshError::Bad)?;
    if text.chars().any(|c| c == '\r') {
        return Err(MeshError::Bad);
    }
    let mut lines = text.lines();
    if lines.next() != Some("mesh1") {
        return Err(MeshError::Bad);
    }
    let nv = header(&mut lines, "verts")?;
    let mut verts = Vec::with_capacity(nv);
    for _ in 0..nv {
        let mut p = lines.next().ok_or(MeshError::Bad)?.split(' ');
        let x = num(&mut p)?;
        let y = num(&mut p)?;
        let z = num(&mut p)?;
        if p.next().is_some() {
            return Err(MeshError::Bad);
        }
        verts.push([x, y, z]);
    }
    let nt = header(&mut lines, "tris")?;
    let mut tris = Vec::with_capacity(nt);
    for _ in 0..nt {
        let mut p = lines.next().ok_or(MeshError::Bad)?.split(' ');
        let a = num(&mut p)? as u32;
        let b = num(&mut p)? as u32;
        let c = num(&mut p)? as u32;
        if p.next().is_some() || a as usize >= nv || b as usize >= nv || c as usize >= nv {
            return Err(MeshError::Bad);
        }
        tris.push([a, b, c]);
    }
    let na = header(&mut lines, "tags")?;
    if na != nt {
        return Err(MeshError::Bad);
    }
    let mut floor = Vec::with_capacity(na);
    let mut material = Vec::with_capacity(na);
    for _ in 0..na {
        let line = lines.next().ok_or(MeshError::Bad)?;
        let (f, m) = line.split_once(' ').ok_or(MeshError::Bad)?;
        if m.chars().any(|c| !c.is_ascii_alphanumeric() && c != '_') {
            return Err(MeshError::Bad);
        }
        floor.push(f.parse().map_err(|_| MeshError::Bad)?);
        material.push(m.to_string());
    }
    if lines.next().is_some() {
        return Err(MeshError::Bad);
    }
    Ok(Mesh {
        verts,
        tris,
        floor,
        material,
    })
}

fn header<'a>(lines: &mut impl Iterator<Item = &'a str>, key: &str) -> Result<usize, MeshError> {
    let line = lines.next().ok_or(MeshError::Bad)?;
    let (k, n) = line.split_once(' ').ok_or(MeshError::Bad)?;
    if k != key {
        return Err(MeshError::Bad);
    }
    let n: usize = n.parse().map_err(|_| MeshError::Bad)?;
    if n > 10_000 {
        return Err(MeshError::Bad);
    }
    Ok(n)
}

fn num<'a>(p: &mut impl Iterator<Item = &'a str>) -> Result<i64, MeshError> {
    p.next()
        .ok_or(MeshError::Bad)?
        .parse()
        .map_err(|_| MeshError::Bad)
}

pub fn each_edge_twice(mesh: &Mesh) -> bool {
    use std::collections::BTreeMap;
    let mut n = BTreeMap::<(u32, u32), u32>::new();
    for t in &mesh.tris {
        for (a, b) in [(t[0], t[1]), (t[1], t[2]), (t[2], t[0])] {
            let key = if a < b { (a, b) } else { (b, a) };
            *n.entry(key).or_insert(0) += 1;
        }
    }
    n.values().all(|c| *c == 2)
}
