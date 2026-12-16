//! Inspect recipes, receipts and disk layout. Do not run build scripts on refresh.
use super::*;
use crate::data::{entries, relative};
use std::fs;
use std::path::Component;

fn version<'a>(raw: &'a str, id: &str) -> Option<&'a str> {
    raw.lines()
        .map(str::trim)
        .find_map(|line| {
            if let Some(v) = line.strip_prefix("PKG_VERSION=") {
                return Some(v.trim_matches('"'));
            }
            let mut words = line.strip_prefix("bs_runtime_main ")?.split_whitespace();
            (words.next()? == id).then(|| words.next()).flatten()
        })
        .filter(|v| {
            !v.is_empty()
                && v.bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b".-_".contains(&b))
        })
}

fn receipt(path: &Path) -> Option<J> {
    let text = fs::read_to_string(path).ok()?;
    broadsword::json::parse(&text).ok()
}

fn check(dir: &Path, id: &str, version: &str, receipt: &J) -> Result<u64, &'static str> {
    if receipt.get("schema_version") != Some(&n(1))
        || field(receipt, "package") != id
        || field(receipt, "version") != version
        || field(receipt, "platform") != "linux-x86_64"
    {
        return Err("Receipt identity mismatch");
    }
    let Some(J::Arr(files)) = receipt.get("files") else {
        return Err("Missing inventory");
    };
    if files.is_empty() || receipt.get("file_count") != Some(&n(files.len() as u64)) {
        return Err("Invalid file count");
    }
    for file in files {
        let name = Path::new(field(file, "path"));
        if name.as_os_str().is_empty()
            || !name.components().all(|c| matches!(c, Component::Normal(_)))
        {
            return Err("Invalid inventory path");
        }
        let abs = dir.join(name);
        let meta = abs
            .symlink_metadata()
            .map_err(|_| "Missing installed file")?;
        let valid = match field(file, "kind") {
            "file" => meta.is_file() && file.get("size") == Some(&n(meta.len())),
            "symlink" => {
                fs::read_link(&abs).is_ok_and(|v| v == Path::new(field(file, "target")))
                    && abs.exists()
            }
            _ => false,
        };
        if !valid {
            return Err("Installed file or link differs");
        }
    }
    let Some(J::Obj(elf)) = receipt.get("elf") else {
        return Err("Missing ELF inventory");
    };
    Ok(elf.len() as u64)
}

fn package(root: &Path, prefix: &Path, id: &str, script: &str) -> J {
    let recipe = root.join("native/build").join(script);
    let text = fs::read_to_string(&recipe).unwrap_or_default();
    let v = version(&text, id).unwrap_or_default();
    let dir = prefix.join(if id == "tools" {
        id.to_string()
    } else {
        format!("{id}-{v}-linux-x86_64")
    });
    let path = dir.join("build-receipt.json");
    let record = receipt(&path);
    let status = if v.is_empty() {
        Err("Recipe or version unavailable")
    } else if !dir.is_dir() {
        Err("Not installed")
    } else if let Some(r) = &record {
        check(&dir, id, v, r)
    } else {
        Err("Missing or invalid receipt")
    };
    object! {
        "id":s(id),"version":s(v),"script":s(relative(root,&recipe)),"path":s(path.display()),
        "time":mtime(&path),"problem":status.err().map(s).unwrap_or(J::Null),
        "elf":status.ok().map(n).unwrap_or(J::Null),
        "receipt":record.map(|r|pick(&r,&["license","linkage","file_count","finished_at","sha256"])).unwrap_or(J::Null)
    }
}

pub fn inventory(root: &Path) -> J {
    let prefix = std::env::var_os("BROADSWORD_SDK_PREFIX")
        .filter(|p| !p.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| home().join(".local/share/broadsword-sdk"));
    let manifest = root.join("native/build/build-all.sh");
    let contents = fs::read_to_string(&manifest).unwrap_or_default();
    let targets = contents
        .split_once("ALL_TARGETS=(")
        .and_then(|(_, v)| v.split_once(')'))
        .map_or("", |(v, _)| v);
    let recipes = targets
        .lines()
        .filter_map(|line| {
            let (id, script) = line.trim().trim_matches('"').split_once(':')?;
            if !id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
                || !script.ends_with(".sh")
                || script.contains(['/', '\\', ':'])
            {
                return None;
            }
            Some(package(root, &prefix, id, script))
        })
        .collect();
    let mut bundles = vec![];
    for base in ["shared/native", "projects/forge/shared/native"] {
        for dir in entries(&root.join(base)).into_iter().filter(|p| p.is_dir()) {
            let marker = [
                ".broadsword-linux-stage.json",
                ".broadsword-native.json",
                "build-receipt.json",
            ]
            .iter()
            .map(|name| dir.join(name))
            .find(|p| p.is_file());
            let info = marker.as_deref().and_then(receipt);
            let path = marker.as_deref().unwrap_or(&dir);
            bundles.push(object!{"source":s(relative(root,path)), "time":mtime(path),
                "name":s(dir.file_name().unwrap().to_string_lossy()),"base":s(base),
                "identity":info.map(|v|pick(&v,&["id","package","platform","version","receipt_sha256","license"])).unwrap_or(J::Null),
                "dll":J::Bool(entries(&dir.join("bin")).iter().any(|p|p.extension().is_some_and(|e|e=="dll")))});
        }
    }
    let mirror = std::env::var_os("BROADSWORD_SDK_MIRROR")
        .filter(|p| !p.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| root.join("sdk-mirror"));
    let mut archives = vec![];
    for entry in entries(&mirror) {
        let paths = if entry.is_dir() {
            entries(&entry)
        } else {
            vec![entry]
        };
        for path in paths {
            if [".zip", ".tar.xz", ".tar.gz", ".tar.bz2", ".tgz", ".tar.zst"]
                .iter()
                .any(|ext| path.to_string_lossy().ends_with(ext))
            {
                archives.push(object!{"source":s(relative(root,&path)),"time":mtime(&path),"bytes":path.metadata().map(|m|n(m.len())).unwrap_or(J::Null)});
            }
        }
    }
    object! {"packages":J::Arr(recipes),"prefix":s(prefix.display()),"manifest":mtime(&manifest),
    "mirror":s(relative(root,&mirror)),"archives":J::Arr(archives),"bundles":J::Arr(bundles)}
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn accepts_both_recipe_styles() {
        assert_eq!(
            version("PKG_VERSION=\"9.9.0-3.13.3\"", "proj-gdal"),
            Some("9.9.0-3.13.3")
        );
        assert_eq!(
            version("  bs_runtime_main xz 5.8.5 0BSD \"$@\"", "xz"),
            Some("5.8.5")
        );
        assert_eq!(version("PKG_VERSION=../../tmp", "xz"), None);
    }
    #[test]
    fn receipt_alone_is_insufficient() {
        let dir = std::env::temp_dir().join(token().unwrap());
        fs::create_dir(&dir).unwrap();
        let record=broadsword::json::parse(r#"{"schema_version":1,"package":"lib","version":"1","platform":"linux-x86_64","file_count":1,"files":[{"path":"file","kind":"file","size":3}],"elf":{}}"#).unwrap();
        assert!(check(&dir, "lib", "1", &record).is_err());
        fs::write(dir.join("file"), b"abc").unwrap();
        assert_eq!(check(&dir, "lib", "1", &record), Ok(0));
        assert!(check(&dir, "lib", "2", &record).is_err());
        fs::write(dir.join("file"), b"a").unwrap();
        assert!(check(&dir, "lib", "1", &record).is_err());
        fs::remove_dir_all(dir).unwrap();
    }
}
