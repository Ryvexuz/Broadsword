use std::fs;
use std::path::Path;

#[test]
fn cargo_toml_has_no_dependencies() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let toml = fs::read_to_string(root.join("Cargo.toml")).unwrap();
    assert!(section_body(&toml, "dependencies").trim().is_empty());
    let dev = section_body(&toml, "dev-dependencies");
    for name in ["petgraph", "indexmap", "hashbrown"] {
        assert!(dev.contains(name), "{name}");
    }
    assert!(dev.contains("0.6.5"));
    assert!(dev.contains("2.2.6"));
    assert!(dev.contains("0.14.5"));
    assert!(!dev.contains("path ="));
    assert!(!dev.contains("git ="));
    assert!(!toml.contains("panic = \"abort\""));
    let mut hits = Vec::new();
    walk(root, &mut hits);
    assert!(hits.is_empty(), "{hits:?}");
}

#[test]
fn cargo_toml_does_not_abort_on_panic() {
    let toml = fs::read_to_string(Path::new(env!("CARGO_MANIFEST_DIR")).join("Cargo.toml")).unwrap();
    assert!(!toml.contains("abort"));
}

#[test]
fn editor_source_names_no_kind() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    for name in ["src/editor.rs", "src/history.rs", "src/view.rs"] {
        let text = fs::read_to_string(root.join(name)).unwrap();
        for word in ["math", "image", "Image"] {
            assert!(!text.contains(word), "{name} contains {word}");
        }
    }
}

fn section_body(text: &str, name: &str) -> String {
    let header = format!("[{name}]");
    let Some(i) = text.find(&header) else {
        return String::new();
    };
    text[i + header.len()..]
        .split('\n')
        .skip(1)
        .take_while(|line| !line.starts_with('['))
        .collect::<Vec<_>>()
        .join("\n")
}

fn walk(dir: &Path, hits: &mut Vec<String>) {
    for ent in fs::read_dir(dir).unwrap() {
        let path = ent.unwrap().path();
        let name = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
        if name == "target" {
            continue;
        }
        if path.is_dir() {
            walk(&path, hits);
            continue;
        }
        let ext = path.extension().and_then(|s| s.to_str()).unwrap_or("");
        if !matches!(ext, "rs" | "md" | "toml" | "h") {
            continue;
        }
        if name == "structure.rs" {
            continue;
        }
        let text = fs::read_to_string(&path).unwrap_or_default();
        if text.contains("projects/foundation") || drive_letter(&text) {
            hits.push(path.display().to_string());
        }
    }
}

fn drive_letter(text: &str) -> bool {
    let b = text.as_bytes();
    b.windows(3)
        .any(|w| w[0] == b'C' && w[1] == b':' && (w[2] == b'/' || w[2] == b'\\'))
}
