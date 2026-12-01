use std::fs;
use std::path::Path;

#[test]
fn cargo_toml_has_no_dependencies() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let toml = fs::read_to_string(root.join("Cargo.toml")).unwrap();
    assert!(section_empty(&toml, "dependencies"));
    assert!(!toml.contains("dev-dependencies"));
    assert!(!toml.contains("foundation"));
}

fn section_empty(text: &str, name: &str) -> bool {
    let header = format!("[{name}]");
    let Some(i) = text.find(&header) else {
        return false;
    };
    text[i + header.len()..]
        .split('\n')
        .skip(1)
        .take_while(|line| !line.starts_with('['))
        .all(|line| line.trim().is_empty())
}
