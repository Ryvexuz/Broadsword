use std::fs;
use std::path::Path;

use nodegraph::{capi, ABI_VERSION};

#[test]
fn capi_round_trip_through_extern_c() {
    let g = capi::ng_graph_new();
    assert_ne!(g, 0);
    let name = b"const";
    let a = capi::ng_add_node(g, name.as_ptr(), name.len(), 0.0, 0.0);
    assert!(a > 0, "{a}");
    assert_eq!(capi::ng_set_param_f64(g, a as u32, 3.0), 0);
    let name = b"neg";
    let n = capi::ng_add_node(g, name.as_ptr(), name.len(), 1.0, 0.0);
    assert!(n > 0, "{n}");
    assert_eq!(capi::ng_connect(g, a as u32, n as u32), 0);
    let mut out = 0.0;
    assert_eq!(capi::ng_eval_f64(g, n as u32, &mut out), 0);
    assert_eq!(out, -3.0);
    assert_eq!(capi::ng_graph_free(g), 0);
}

#[test]
fn capi_rejects_null_and_bad_utf8() {
    assert_eq!(capi::ng_add_node(0, std::ptr::null(), 0, 0.0, 0.0), -1);
    let g = capi::ng_graph_new();
    assert_eq!(capi::ng_add_node(g, std::ptr::null(), 1, 0.0, 0.0), -1);
    let bad = [0xffu8, 0xfe];
    assert_eq!(capi::ng_add_node(g, bad.as_ptr(), bad.len(), 0.0, 0.0), -3);
    assert_eq!(capi::ng_graph_free(g), 0);
    assert_eq!(capi::ng_add_node(g, b"const".as_ptr(), 5, 0.0, 0.0), -4);
}

#[test]
fn capi_error_does_not_unwind() {
    let g = capi::ng_graph_new();
    let name = b"fault";
    let id = capi::ng_add_node(g, name.as_ptr(), name.len(), 0.0, 0.0);
    assert!(id > 0, "{id}");
    assert_eq!(capi::ng_set_param_f64(g, id as u32, 1.0), 0);
    let mut out = 0.0;
    let code = capi::ng_eval_f64(g, id as u32, &mut out);
    assert_eq!(code, -2, "a node panic must come back as an error code");
    let mut buf = [0u8; 128];
    let n = capi::ng_last_error(buf.as_mut_ptr(), buf.len());
    assert!(n > 0);
    let text = std::str::from_utf8(&buf[..n as usize]).unwrap();
    assert!(text.contains("fault node"), "{text}");
    assert_eq!(capi::ng_graph_free(g), 0);
}

#[test]
fn header_matches_capi_exports() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let rust = fs::read_to_string(root.join("src/capi.rs")).unwrap();
    let header = fs::read_to_string(root.join("include/nodegraph.h")).unwrap();
    let mut rust_names = Vec::new();
    for line in rust.lines() {
        let line = line.trim();
        if let Some(rest) = line.strip_prefix("pub extern \"C\" fn ") {
            let name = rest.split('(').next().unwrap();
            rust_names.push(name.to_string());
        }
    }
    let mut header_names = Vec::new();
    for line in header.lines() {
        let line = line.trim();
        if line.starts_with("uint") || line.starts_with("int") {
            if let Some(start) = line.find("ng_") {
                let name = line[start..].split('(').next().unwrap();
                header_names.push(name.to_string());
            }
        }
    }
    rust_names.sort();
    header_names.sort();
    assert_eq!(rust_names, header_names);
}

#[test]
fn abi_version_matches_header() {
    let header = fs::read_to_string(
        Path::new(env!("CARGO_MANIFEST_DIR")).join("include/nodegraph.h"),
    )
    .unwrap();
    let line = header
        .lines()
        .find(|l| l.contains("NODEGRAPH_ABI_VERSION"))
        .unwrap();
    assert!(line.contains(&ABI_VERSION.to_string()));
    assert_eq!(capi::ng_abi_version(), ABI_VERSION);
}
