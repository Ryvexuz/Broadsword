use std::fs;
use std::path::Path;

#[test]
fn structure_no_dependencies_and_no_absolute_paths() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let toml = fs::read_to_string(root.join("Cargo.toml")).unwrap();
    assert!(
        section_empty(&toml, "dependencies"),
        "[dependencies] is not empty"
    );
    assert!(
        section_empty(&toml, "dev-dependencies"),
        "[dev-dependencies] is not empty"
    );
    let mut hits = Vec::new();
    walk(root, &mut hits);
    assert!(hits.is_empty(), "forbidden path text in {hits:?}");
}

fn section_empty(text: &str, name: &str) -> bool {
    let header = format!("[{name}]");
    let Some(i) = text.find(&header) else {
        return false;
    };
    let after = &text[i + header.len()..];
    let body: String = after
        .split('\n')
        .skip(1)
        .take_while(|line| !line.starts_with('['))
        .collect::<Vec<_>>()
        .join("\n");
    body.trim().is_empty()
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
        if !matches!(ext, "rs" | "py" | "h" | "md" | "toml") {
            continue;
        }
        if name == "structure.rs" {
            continue;
        }
        let text = fs::read_to_string(&path).unwrap();
        if text.contains("projects/foundation") || drive_path(&text) {
            hits.push(path.display().to_string());
        }
    }
}

fn drive_path(text: &str) -> bool {
    let b = text.as_bytes();
    b.windows(3)
        .any(|w| w[0] == b'C' && w[1] == b':' && (w[2] == b'/' || w[2] == b'\\'))
}
