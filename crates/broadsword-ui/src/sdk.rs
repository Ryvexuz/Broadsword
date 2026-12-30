//! Inspect recipes, receipts and disk layout. Do not run build scripts on refresh.
use super::*;
use crate::data::{entries, relative};
use std::collections::HashMap;
use std::fs;
use std::path::Component;
use std::sync::OnceLock;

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

type ReceiptCache = Mutex<HashMap<PathBuf, (FileStamp, Option<J>)>>;
type Sha256Cache = Mutex<HashMap<PathBuf, (FileStamp, String)>>;

fn receipt_cache() -> &'static ReceiptCache {
    static CACHE: OnceLock<ReceiptCache> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

fn sha256_cache() -> &'static Sha256Cache {
    static CACHE: OnceLock<Sha256Cache> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

fn receipt(path: &Path) -> Option<J> {
    let stamp = file_stamp(path)?;
    let key = path.to_path_buf();
    if stamp.is_settled() {
        let cache = receipt_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some((cached_stamp, cached_val)) = cache.get(&key) {
            if *cached_stamp == stamp {
                return cached_val.clone();
            }
        }
    }
    let parsed = fs::read_to_string(path)
        .ok()
        .and_then(|text| broadsword::json::parse(&text).ok());
    if stamp.is_settled() {
        let mut cache = receipt_cache().lock().unwrap_or_else(|e| e.into_inner());
        if cache.len() >= 512 {
            cache.clear();
        }
        cache.insert(key, (stamp, parsed.clone()));
    }
    parsed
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

/// Seal file written next to each sealed C-ABI bridge (`shared/native/bridges/<sdk>/`).
const BRIDGE_SEAL: &str = ".broadsword-bridge.json";

/// Verify one sealed bridge directory against its seal. Read-only: never rebuilds or repairs.
/// Returns the number of sealed files on success.
fn check_bridge(dir: &Path, seal: &J) -> Result<u64, &'static str> {
    if field(seal, "sdk_id").is_empty() || field(seal, "sdk_version").is_empty() {
        return Err("Seal identity missing");
    }
    let Some(J::Obj(files)) = seal.get("files_sha256") else {
        return Err("Missing sealed file list");
    };
    if files.is_empty() {
        return Err("Empty sealed file list");
    }
    for (name, digest) in files {
        let rel = Path::new(name);
        if name.is_empty() || !rel.components().all(|c| matches!(c, Component::Normal(_))) {
            return Err("Invalid sealed path");
        }
        let abs = dir.join(rel);
        // Every parent directory below `dir` must be a real directory, not a symlink out of it.
        let mut parent = dir.to_path_buf();
        for c in rel.parent().into_iter().flat_map(Path::components) {
            parent.push(c);
            if !parent.symlink_metadata().is_ok_and(|m| m.is_dir()) {
                return Err("Sealed path has a symlinked or missing parent");
            }
        }
        let meta = abs.symlink_metadata().map_err(|_| "Missing sealed file")?;
        if !meta.is_file() {
            return Err("Sealed path is not a regular file");
        }
        let stamp = file_stamp_meta(&meta);
        let cached_hex = if stamp.is_settled() {
            let cache = sha256_cache().lock().unwrap_or_else(|e| e.into_inner());
            cache
                .get(&abs)
                .and_then(|(s, h)| (*s == stamp).then(|| h.clone()))
        } else {
            None
        };
        let actual = match cached_hex {
            Some(hex) => hex,
            None => {
                let bytes = fs::read(&abs).map_err(|_| "Unreadable sealed file")?;
                let hex = broadsword::task::sha256_hex(&bytes);
                if stamp.is_settled() {
                    let mut cache = sha256_cache().lock().unwrap_or_else(|e| e.into_inner());
                    if cache.len() >= 512 {
                        cache.clear();
                    }
                    cache.insert(abs, (stamp, hex.clone()));
                }
                hex
            }
        };
        if Some(actual.as_str()) != digest.str() {
            return Err("Sealed file digest differs");
        }
    }
    Ok(files.len() as u64)
}

/// Inventory sealed C-ABI bridges under `<base>/bridges/*/` (read-only).
fn bridges(root: &Path) -> J {
    let mut out = vec![];
    for base in ["shared/native", "projects/forge/shared/native"] {
        for dir in entries(&root.join(base).join("bridges"))
            .into_iter()
            .filter(|p| p.is_dir() && !p.is_symlink())
        {
            let seal_path = dir.join(BRIDGE_SEAL);
            // Do not follow a symlinked seal: it must be a regular file inside the bridge dir.
            let seal = seal_path
                .symlink_metadata()
                .is_ok_and(|m| m.is_file())
                .then(|| receipt(&seal_path))
                .flatten();
            let status = match &seal {
                Some(v) => check_bridge(&dir, v),
                None => Err("Missing or invalid seal"),
            };
            let libs: Vec<J> = entries(&dir)
                .into_iter()
                .filter(|p| p.extension().is_some_and(|e| e == "so" || e == "dll"))
                .filter_map(|p| p.file_name().map(|f| s(f.to_string_lossy())))
                .collect();
            out.push(object! {
                "name":s(dir.file_name().unwrap_or_default().to_string_lossy()),
                "base":s(base),"source":s(relative(root,&seal_path)),"time":mtime(&seal_path),
                "libraries":J::Arr(libs),
                "identity":seal.as_ref().map(|v|pick(v,&["sdk_id","sdk_version","sdk_platform","sdk_sha256","sdk_rel_dir"])).unwrap_or(J::Null),
                "sealed":status.ok().map(n).unwrap_or(J::Null),
                "problem":status.err().map(s).unwrap_or(J::Null)
            });
        }
    }
    J::Arr(out)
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
    "mirror":s(relative(root,&mirror)),"archives":J::Arr(archives),"bundles":J::Arr(bundles),
    "bridges":bridges(root)}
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
    #[test]
    fn bridge_seal_inventory_verifies_digests_read_only() {
        let root = std::env::temp_dir().join(token().unwrap());
        let ok_dir = root.join("shared/native/bridges/occt");
        let bad_dir = root.join("projects/forge/shared/native/bridges/openusd-native");
        let unsealed = root.join("shared/native/bridges/opencolorio");
        for d in [&ok_dir, &bad_dir, &unsealed] {
            fs::create_dir_all(d).unwrap();
        }
        let lib = b"\x7fELF fake bridge bytes";
        fs::write(ok_dir.join("libocct_c_bridge.so"), lib).unwrap();
        let digest = broadsword::task::sha256_hex(lib);
        let seal = format!(
            r#"{{"sdk_id":"occt","sdk_version":"8.0.2","sdk_platform":"linux-x86_64","files_sha256":{{"libocct_c_bridge.so":"{digest}"}}}}"#
        );
        fs::write(ok_dir.join(BRIDGE_SEAL), &seal).unwrap();
        fs::write(bad_dir.join("libpxr_usd_c_bridge.so"), b"tampered").unwrap();
        fs::write(
            bad_dir.join(BRIDGE_SEAL),
            format!(
                r#"{{"sdk_id":"openusd-native","sdk_version":"26.08","files_sha256":{{"libpxr_usd_c_bridge.so":"{digest}"}}}}"#
            ),
        )
        .unwrap();
        fs::write(unsealed.join("libocio_c_bridge.so"), lib).unwrap();

        let J::Arr(items) = bridges(&root) else {
            panic!("bridges must be an array")
        };
        assert_eq!(items.len(), 3);
        let by = |name: &str| items.iter().find(|v| field(v, "name") == name).unwrap();
        let occt = by("occt");
        assert_eq!(occt.get("sealed"), Some(&n(1)));
        assert_eq!(occt.get("problem"), Some(&J::Null));
        assert_eq!(field(occt.get("identity").unwrap(), "sdk_version"), "8.0.2");
        assert_eq!(field(occt, "base"), "shared/native");
        let usd = by("openusd-native");
        assert_eq!(field(usd, "problem"), "Sealed file digest differs");
        assert_eq!(usd.get("sealed"), Some(&J::Null));
        assert_eq!(
            field(by("opencolorio"), "problem"),
            "Missing or invalid seal"
        );

        // A sealed file that disappears fails closed; the inventory never recreates it.
        fs::remove_file(ok_dir.join("libocct_c_bridge.so")).unwrap();
        let J::Arr(items) = bridges(&root) else {
            panic!("bridges must be an array")
        };
        let occt = items.iter().find(|v| field(v, "name") == "occt").unwrap();
        assert_eq!(field(occt, "problem"), "Missing sealed file");
        assert!(!ok_dir.join("libocct_c_bridge.so").exists());

        // Path traversal in a seal is refused.
        fs::write(
            ok_dir.join(BRIDGE_SEAL),
            format!(
                r#"{{"sdk_id":"occt","sdk_version":"8.0.2","files_sha256":{{"../x":"{digest}"}}}}"#
            ),
        )
        .unwrap();
        let J::Arr(items) = bridges(&root) else {
            panic!("bridges must be an array")
        };
        let occt = items.iter().find(|v| field(v, "name") == "occt").unwrap();
        assert_eq!(field(occt, "problem"), "Invalid sealed path");
        fs::remove_dir_all(root).unwrap();
    }
    #[cfg(unix)]
    #[test]
    fn bridge_seal_and_sealed_parents_must_not_be_symlinks() {
        use std::os::unix::fs::symlink;
        let root = std::env::temp_dir().join(token().unwrap());
        let dir = root.join("shared/native/bridges/occt");
        let outside = root.join("outside");
        fs::create_dir_all(&dir).unwrap();
        fs::create_dir_all(outside.join("lib")).unwrap();
        let lib = b"\x7fELF fake bridge bytes";
        let digest = broadsword::task::sha256_hex(lib);
        let problem = |root: &Path| {
            let J::Arr(items) = bridges(root) else {
                panic!("bridges must be an array")
            };
            assert_eq!(items.len(), 1);
            field(&items[0], "problem").to_string()
        };

        // A valid seal reached through a symlink is not followed.
        fs::write(dir.join("libocct_c_bridge.so"), lib).unwrap();
        fs::write(
            outside.join("seal.json"),
            format!(r#"{{"sdk_id":"occt","sdk_version":"8.0.2","files_sha256":{{"libocct_c_bridge.so":"{digest}"}}}}"#),
        )
        .unwrap();
        symlink(outside.join("seal.json"), dir.join(BRIDGE_SEAL)).unwrap();
        assert_eq!(problem(&root), "Missing or invalid seal");

        // A sealed file under a symlinked parent directory (pointing outside the bridge) fails closed,
        // even though the file itself is regular and its digest matches.
        fs::remove_file(dir.join(BRIDGE_SEAL)).unwrap();
        fs::write(outside.join("lib/libocct_c_bridge.so"), lib).unwrap();
        symlink(outside.join("lib"), dir.join("lib")).unwrap();
        fs::write(
            dir.join(BRIDGE_SEAL),
            format!(r#"{{"sdk_id":"occt","sdk_version":"8.0.2","files_sha256":{{"lib/libocct_c_bridge.so":"{digest}"}}}}"#),
        )
        .unwrap();
        assert_eq!(
            problem(&root),
            "Sealed path has a symlinked or missing parent"
        );

        // The same layout with a real directory is accepted.
        fs::remove_file(dir.join("lib")).unwrap();
        fs::create_dir(dir.join("lib")).unwrap();
        fs::write(dir.join("lib/libocct_c_bridge.so"), lib).unwrap();
        assert_eq!(problem(&root), "");
        fs::remove_dir_all(root).unwrap();
    }
}
