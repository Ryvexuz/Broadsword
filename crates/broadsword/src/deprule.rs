//! Mode dependency rule check (scaling step S3): which workspace crates may depend on which.
//!
//! Input: the text of `cargo metadata --format-version 1` (the workspace's own packages are the ones whose `source` is
//! `null`; registry crates are ignored), a group map (crate name -> group name) and an allow table (group -> the other
//! groups its crates may depend on). A dependency between two crates of the SAME group is always allowed. Every other
//! edge must be listed in the allow table, so a mode-to-mode edge (render -> physics) is forbidden in the shipped table
//! simply by not being listed.
//!
//! Failure rules (fail closed): a workspace crate missing from the group map is an error, whatever its edges; a group
//! named in the map but absent from the allow table is an error; unreadable metadata is an error. All problems of one
//! kind are listed together, sorted, so the output is stable.
//!
//! Limits: both normal, dev and build dependencies count (cargo metadata does not separate them in `dependencies`
//! here, and a dev-dependency edge still couples the crates at test time). Only edges between workspace crates are
//! checked; an external crate is never in the map.

use crate::json::{self, J};
use std::collections::{BTreeMap, BTreeSet};
use std::fmt;

/// One forbidden dependency: `from` depends on `to`, and `from_group` may not depend on `to_group`.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Violation {
    pub from: String,
    pub from_group: String,
    pub to: String,
    pub to_group: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DepRuleError {
    /// The metadata text could not be read.
    Metadata(String),
    /// Workspace crates with no entry in the group map.
    Unmapped(Vec<String>),
    /// (crate, group) pairs whose group has no row in the allow table.
    UnknownGroup(Vec<(String, String)>),
    /// Every forbidden edge.
    Forbidden(Vec<Violation>),
    /// Directed dependency cycles among workspace crates.
    Cycle(Vec<Vec<String>>),
}

impl fmt::Display for DepRuleError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            DepRuleError::Metadata(m) => write!(f, "cannot read cargo metadata: {m}"),
            DepRuleError::Unmapped(v) => {
                write!(f, "crate(s) missing from the group map: {}", v.join(", "))
            }
            DepRuleError::UnknownGroup(v) => {
                let items: Vec<String> = v
                    .iter()
                    .map(|(c, g)| format!("{c} (group `{g}`)"))
                    .collect();
                write!(
                    f,
                    "group missing from the allow table: {}",
                    items.join(", ")
                )
            }
            DepRuleError::Forbidden(v) => {
                let items: Vec<String> = v
                    .iter()
                    .map(|x| {
                        format!(
                            "{} (group `{}`) depends on {} (group `{}`)",
                            x.from, x.from_group, x.to, x.to_group
                        )
                    })
                    .collect();
                write!(f, "forbidden dependency: {}", items.join("; "))
            }
            DepRuleError::Cycle(cycles) => {
                let items: Vec<String> = cycles.iter().map(|c| c.join(" -> ")).collect();
                write!(f, "dependency cycle: {}", items.join("; "))
            }
        }
    }
}

impl std::error::Error for DepRuleError {}

/// The group map and the allow table.
#[derive(Debug, Clone, Default)]
pub struct Rules {
    /// crate name -> group name.
    pub groups: BTreeMap<String, String>,
    /// group name -> the other groups its crates may depend on. A group with an empty set may depend on nothing else.
    pub allow: BTreeMap<String, BTreeSet<String>>,
}

impl Rules {
    pub fn new(groups: &[(&str, &str)], allow: &[(&str, &[&str])]) -> Rules {
        Rules {
            groups: groups
                .iter()
                .map(|(c, g)| (c.to_string(), g.to_string()))
                .collect(),
            allow: allow
                .iter()
                .map(|(g, to)| (g.to_string(), to.iter().map(|t| t.to_string()).collect()))
                .collect(),
        }
    }

    /// The shipped table. `core` depends on nothing else; each mode (`render`, `physics`, `game`) may depend on `core`
    /// only, so no mode depends on another mode; `app` (the binaries) may depend on everything.
    pub fn shipped() -> Rules {
        Rules::new(
            &[("broadsword", "app")],
            &[
                ("core", &[]),
                ("render", &["core"]),
                ("physics", &["core"]),
                ("game", &["core"]),
                ("app", &["core", "render", "physics", "game"]),
            ],
        )
    }

    /// ADR 0005 4-layer DAG table for `core`, `platform`, `domains/<domain>`, and `host`.
    /// - `core`: may depend only on `core`
    /// - `platform`: may depend on `core` and `platform`
    /// - `domains/<domain>`: may depend on `core`, `platform`, and the same `domains/<domain>`
    /// - `host`: may depend on `core`, `platform`, all `domains/<domain>`, and `host`
    pub fn four_layer_dag(groups: &[(&str, &str)]) -> Rules {
        const CANONICAL_DOMAINS: [&str; 12] = [
            "domains/audio",
            "domains/cad",
            "domains/dev",
            "domains/eda",
            "domains/game",
            "domains/geo",
            "domains/image",
            "domains/media",
            "domains/model",
            "domains/physics",
            "domains/render",
            "domains/sim",
        ];

        let mut domain_groups: BTreeSet<String> =
            CANONICAL_DOMAINS.iter().map(|d| (*d).to_string()).collect();
        for &(_, g) in groups {
            if let Some(rest) = g.strip_prefix("domains/") {
                if !rest.is_empty() && !rest.contains('/') {
                    domain_groups.insert(g.to_string());
                }
            }
        }

        let mut allow: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
        allow.insert("core".to_string(), BTreeSet::new());
        allow.insert(
            "platform".to_string(),
            ["core".to_string()].into_iter().collect(),
        );
        let dom_allow: BTreeSet<String> = ["core".to_string(), "platform".to_string()]
            .into_iter()
            .collect();
        for dom in &domain_groups {
            allow.insert(dom.clone(), dom_allow.clone());
        }
        let mut host_allow = dom_allow;
        host_allow.extend(domain_groups);
        allow.insert("host".to_string(), host_allow);

        Rules {
            groups: groups
                .iter()
                .map(|(c, g)| (c.to_string(), g.to_string()))
                .collect(),
            allow,
        }
    }
}

/// Workspace crate names and the (from, to) edges between them.
pub type WorkspaceGraph = (BTreeSet<String>, BTreeSet<(String, String)>);

fn workspace_edges_from_json(j: &J) -> Result<WorkspaceGraph, DepRuleError> {
    let bad = |m: &str| DepRuleError::Metadata(m.to_string());
    let J::Arr(pkgs) = j.get("packages").ok_or_else(|| bad("no `packages`"))? else {
        return Err(bad("`packages` is not an array"));
    };
    let mut local: BTreeSet<String> = BTreeSet::new();
    let mut deps_of: Vec<(String, Vec<String>)> = Vec::new();
    for p in pkgs {
        let name = p
            .get("name")
            .and_then(J::str)
            .ok_or_else(|| bad("a package has no string `name`"))?;
        let source = p
            .get("source")
            .ok_or_else(|| bad(&format!("package {name} has no `source`")))?;
        match source {
            J::Null => {}
            J::Str(_) => continue,
            _ => {
                return Err(bad(&format!(
                    "package {name}: `source` is neither null nor a string"
                )))
            }
        }
        let J::Arr(deps) = p
            .get("dependencies")
            .ok_or_else(|| bad(&format!("package {name} has no `dependencies`")))?
        else {
            return Err(bad(&format!(
                "package {name}: `dependencies` is not an array"
            )));
        };
        let mut names = Vec::new();
        for d in deps {
            let dn = d.get("name").and_then(J::str).ok_or_else(|| {
                bad(&format!(
                    "package {name}: a dependency has no string `name`"
                ))
            })?;
            names.push(dn.to_string());
        }
        local.insert(name.to_string());
        deps_of.push((name.to_string(), names));
    }
    if local.is_empty() {
        return Err(bad("no workspace packages (source null) found"));
    }
    let mut edges = BTreeSet::new();
    for (from, names) in deps_of {
        for to in names {
            if local.contains(&to) {
                edges.insert((from.clone(), to));
            }
        }
    }
    Ok((local, edges))
}

/// The workspace crates of `cargo metadata` output and their dependency edges (target names that are also workspace
/// crates), both sorted and de-duplicated.
pub fn workspace_edges(metadata: &str) -> Result<WorkspaceGraph, DepRuleError> {
    let j = json::parse(metadata).map_err(DepRuleError::Metadata)?;
    workspace_edges_from_json(&j)
}

/// Detect directed dependency cycles among workspace crates via deterministic DFS.
pub fn find_cycles(
    crates: &BTreeSet<String>,
    edges: &BTreeSet<(String, String)>,
) -> Vec<Vec<String>> {
    let mut adj: BTreeMap<&str, Vec<&str>> = BTreeMap::new();
    for (from, to) in edges {
        if crates.contains(from) && crates.contains(to) {
            adj.entry(from.as_str()).or_default().push(to.as_str());
        }
    }

    let mut state: BTreeMap<&str, u8> = BTreeMap::new();
    let mut seen_canon: BTreeSet<Vec<String>> = BTreeSet::new();
    let mut cycles: Vec<Vec<String>> = Vec::new();

    #[allow(clippy::too_many_arguments)]
    fn dfs<'a>(
        node: &'a str,
        adj: &BTreeMap<&'a str, Vec<&'a str>>,
        state: &mut BTreeMap<&'a str, u8>,
        stack: &mut Vec<&'a str>,
        on_stack: &mut BTreeMap<&'a str, usize>,
        seen_canon: &mut BTreeSet<Vec<String>>,
        cycles: &mut Vec<Vec<String>>,
    ) {
        state.insert(node, 1);
        on_stack.insert(node, stack.len());
        stack.push(node);
        if let Some(neighbors) = adj.get(node) {
            for &nxt in neighbors {
                match state.get(nxt).copied().unwrap_or(0) {
                    1 => {
                        let start_idx = on_stack[nxt];
                        let body: Vec<String> = stack[start_idx..]
                            .iter()
                            .map(|s| (*s).to_string())
                            .collect();
                        let min_idx = (0..body.len())
                            .min_by(|&i, &j| body[i].cmp(&body[j]))
                            .unwrap_or(0);
                        let mut canon = body[min_idx..].to_vec();
                        canon.extend_from_slice(&body[..min_idx]);
                        if seen_canon.insert(canon) {
                            let mut cyc = body;
                            cyc.push(nxt.to_string());
                            cycles.push(cyc);
                        }
                    }
                    0 => dfs(nxt, adj, state, stack, on_stack, seen_canon, cycles),
                    _ => {}
                }
            }
        }
        stack.pop();
        on_stack.remove(node);
        state.insert(node, 2);
    }

    let mut stack = Vec::new();
    let mut on_stack = BTreeMap::new();
    for c in crates {
        let s = c.as_str();
        if state.get(s).copied().unwrap_or(0) == 0 {
            dfs(
                s,
                &adj,
                &mut state,
                &mut stack,
                &mut on_stack,
                &mut seen_canon,
                &mut cycles,
            );
        }
    }
    cycles.sort();
    cycles
}

/// Check workspace crates and edges against the rules. Order of errors: unmapped crates, then unknown groups, then
/// forbidden edges, then dependency cycles.
pub fn check_edges(
    crates: &BTreeSet<String>,
    edges: &BTreeSet<(String, String)>,
    rules: &Rules,
) -> Result<(), DepRuleError> {
    let unmapped: Vec<String> = crates
        .iter()
        .filter(|c| !rules.groups.contains_key(*c))
        .cloned()
        .collect();
    if !unmapped.is_empty() {
        return Err(DepRuleError::Unmapped(unmapped));
    }
    let unknown: Vec<(String, String)> = crates
        .iter()
        .map(|c| (c.clone(), rules.groups[c].clone()))
        .filter(|(_, g)| !rules.allow.contains_key(g))
        .collect();
    if !unknown.is_empty() {
        return Err(DepRuleError::UnknownGroup(unknown));
    }
    let mut bad = Vec::new();
    for (from, to) in edges {
        let (fg, tg) = (&rules.groups[from], &rules.groups[to]);
        if fg != tg && !rules.allow[fg].contains(tg) {
            bad.push(Violation {
                from: from.clone(),
                from_group: fg.clone(),
                to: to.clone(),
                to_group: tg.clone(),
            });
        }
    }
    if !bad.is_empty() {
        bad.sort();
        return Err(DepRuleError::Forbidden(bad));
    }
    let cycles = find_cycles(crates, edges);
    if cycles.is_empty() {
        Ok(())
    } else {
        Err(DepRuleError::Cycle(cycles))
    }
}

/// `cargo metadata` text -> checked against `rules`.
pub fn check(metadata: &str, rules: &Rules) -> Result<(), DepRuleError> {
    let (crates, edges) = workspace_edges(metadata)?;
    check_edges(&crates, &edges, rules)
}

/// True when `dir` looks like a 4-layer ADR 0005 Rust workspace (`Cargo.toml` plus >= 2 of `core/`, `platform/`, `domains/`, `host/`).
pub fn is_four_layer_workspace(dir: &std::path::Path) -> bool {
    if !dir.join("Cargo.toml").is_file() {
        return false;
    }
    let layer_dirs = ["core", "platform", "domains", "host"]
        .iter()
        .filter(|d| dir.join(d).is_dir())
        .count();
    layer_dirs >= 2
}

fn layer_group_from_manifest(workspace_root: &str, manifest_path: &str) -> Option<(String, bool)> {
    let norm_root = workspace_root.replace('\\', "/");
    let norm_root = norm_root.trim_end_matches('/');
    let norm_manifest = manifest_path.replace('\\', "/");
    let rel = norm_manifest
        .strip_prefix(norm_root)
        .map(|s| s.trim_start_matches('/'))
        .unwrap_or(&norm_manifest);
    let mut parts = rel.split('/').filter(|s| !s.is_empty());
    let first = parts.next()?;
    match first {
        "core" => {
            let is_foundation = parts.next() == Some("foundation");
            Some(("core".to_string(), is_foundation))
        }
        "platform" => Some(("platform".to_string(), false)),
        "host" => Some(("host".to_string(), false)),
        "domains" => {
            let domain = parts.next()?;
            Some((format!("domains/{domain}"), false))
        }
        _ => None,
    }
}

/// Validate an ADR 0005 4-layer workspace (`core/*`, `platform/*`, `domains/<d>/*`, `host/*`),
/// including `core/foundation` having zero workspace dependencies and zero dependency cycles.
pub fn check_four_layer_metadata(metadata: &str) -> Result<usize, DepRuleError> {
    let bad = |m: &str| DepRuleError::Metadata(m.to_string());
    let j = json::parse(metadata).map_err(DepRuleError::Metadata)?;
    let root = j
        .get("workspace_root")
        .and_then(J::str)
        .ok_or_else(|| bad("no `workspace_root`"))?;
    let J::Arr(pkgs) = j.get("packages").ok_or_else(|| bad("no `packages`"))? else {
        return Err(bad("`packages` is not an array"));
    };
    let mut group_pairs: Vec<(String, String)> = Vec::new();
    let mut foundation_crates: BTreeSet<String> = BTreeSet::new();
    let mut foundation_deps: Vec<(String, String)> = Vec::new();
    for p in pkgs {
        if !matches!(p.get("source"), Some(J::Null)) {
            continue;
        }
        let name = p
            .get("name")
            .and_then(J::str)
            .ok_or_else(|| bad("workspace package has no string `name`"))?;
        let manifest = p
            .get("manifest_path")
            .and_then(J::str)
            .ok_or_else(|| bad(&format!("package {name} has no `manifest_path`")))?;
        if let Some((group, is_foundation)) = layer_group_from_manifest(root, manifest) {
            if is_foundation {
                foundation_crates.insert(name.to_string());
                let J::Arr(deps) = p
                    .get("dependencies")
                    .ok_or_else(|| bad(&format!("package {name} has no `dependencies`")))?
                else {
                    return Err(bad(&format!(
                        "package {name}: `dependencies` is not an array"
                    )));
                };
                for d in deps {
                    let dn = d.get("name").and_then(J::str).ok_or_else(|| {
                        bad(&format!(
                            "package {name}: a dependency has no string `name`"
                        ))
                    })?;
                    foundation_deps.push((name.to_string(), dn.to_string()));
                }
            }
            group_pairs.push((name.to_string(), group));
        }
    }
    let borrowed: Vec<(&str, &str)> = group_pairs
        .iter()
        .map(|(c, g)| (c.as_str(), g.as_str()))
        .collect();
    let rules = Rules::four_layer_dag(&borrowed);
    let (crates, edges) = workspace_edges_from_json(&j)?;
    check_edges(&crates, &edges, &rules)?;
    if !foundation_crates.is_empty() {
        let mut violations = Vec::new();
        for (from, to) in foundation_deps {
            if foundation_crates.contains(&from) {
                let to_group = if crates.contains(&to) {
                    rules
                        .groups
                        .get(&to)
                        .cloned()
                        .unwrap_or_else(|| "unknown".to_string())
                } else {
                    "external".to_string()
                };
                violations.push(Violation {
                    from,
                    from_group: "core/foundation".to_string(),
                    to,
                    to_group,
                });
            }
        }
        if !violations.is_empty() {
            return Err(DepRuleError::Forbidden(violations));
        }
    }
    Ok(crates.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn check_four_layer_metadata_validates_dag_and_foundation_zero_deps() {
        let good = r#"{
            "workspace_root": "/ws",
            "packages": [
                {"name": "foundation", "source": null, "manifest_path": "/ws/core/foundation/Cargo.toml", "dependencies": []},
                {"name": "timeline", "source": null, "manifest_path": "/ws/platform/timeline/Cargo.toml", "dependencies": [{"name": "foundation"}]},
                {"name": "render", "source": null, "manifest_path": "/ws/domains/render/render/Cargo.toml", "dependencies": [{"name": "foundation"}, {"name": "timeline"}]},
                {"name": "app", "source": null, "manifest_path": "/ws/host/app/Cargo.toml", "dependencies": [{"name": "render"}]}
            ]
        }"#;
        assert_eq!(check_four_layer_metadata(good), Ok(4));

        let bad_foundation = r#"{
            "workspace_root": "/ws",
            "packages": [
                {"name": "foundation", "source": null, "manifest_path": "/ws/core/foundation/Cargo.toml", "dependencies": [{"name": "timeline"}]},
                {"name": "timeline", "source": null, "manifest_path": "/ws/platform/timeline/Cargo.toml", "dependencies": []}
            ]
        }"#;
        assert!(matches!(
            check_four_layer_metadata(bad_foundation),
            Err(DepRuleError::Forbidden(_))
        ));

        let bad_foundation_ext = r#"{
            "workspace_root": "/ws",
            "packages": [
                {"name": "foundation", "source": null, "manifest_path": "/ws/core/foundation/Cargo.toml", "dependencies": [{"name": "serde"}]},
                {"name": "timeline", "source": null, "manifest_path": "/ws/platform/timeline/Cargo.toml", "dependencies": []}
            ]
        }"#;
        match check_four_layer_metadata(bad_foundation_ext) {
            Err(DepRuleError::Forbidden(v)) => {
                assert_eq!(v.len(), 1);
                assert_eq!(
                    (v[0].from.as_str(), v[0].to.as_str(), v[0].to_group.as_str()),
                    ("foundation", "serde", "external")
                );
            }
            other => panic!("expected Forbidden external dep for foundation, got {other:?}"),
        }
    }
}
