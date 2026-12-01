use std::env;
use std::path::PathBuf;

use nodegraph::{Evaluator, KindRegistry, Value};
use procedural::{decode, load_asset, register, set_exposed};

fn main() {
    let mut case = String::new();
    let mut dir = PathBuf::new();
    let mut width: Option<i64> = None;
    let mut args = env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--case" => case = args.next().unwrap_or_default(),
            "--dir" => dir = PathBuf::from(args.next().unwrap_or_default()),
            "--width" => width = args.next().unwrap().parse().ok(),
            _ => {
                eprintln!("bad arg");
                std::process::exit(2);
            }
        }
    }
    if case != "asset" {
        eprintln!("NODE36 FAIL case");
        std::process::exit(2);
    }
    let mut asset = match load_asset(&dir.join("building.bsa")) {
        Ok(a) => a,
        Err(_) => {
            println!("NODE36 asset FAIL load");
            std::process::exit(1);
        }
    };
    let mut reg = KindRegistry::new();
    register(&mut reg);
    if let Some(w) = width {
        if set_exposed(&mut asset, &reg, "width", w).is_err() {
            println!("NODE36 asset FAIL param");
            std::process::exit(1);
        }
    }
    let mut ev = Evaluator::new();
    let value = match ev.evaluate(&mut asset.graph, &reg, asset.output, "out") {
        Ok(v) => v,
        Err(_) => {
            println!("NODE36 asset FAIL eval");
            std::process::exit(1);
        }
    };
    let Value::Blob { bytes, .. } = value else {
        println!("NODE36 asset FAIL type");
        std::process::exit(1);
    };
    let mesh = match decode(&bytes) {
        Ok(m) => m,
        Err(_) => {
            println!("NODE36 asset FAIL mesh");
            std::process::exit(1);
        }
    };
    let width = width.unwrap_or(0);
    println!(
        "NODE36 asset PASS width={width} verts={} tris={}",
        mesh.verts.len(),
        mesh.tris.len()
    );
}
