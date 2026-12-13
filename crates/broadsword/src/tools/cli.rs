//! Command grammar for the tool registry. Only the spelling and placement of CLI
//! arguments live here. Types, requiredness and parameter order come from Tool.params.
use super::*;

impl Tool {
    pub(crate) fn missing(&self, p: &Param) -> InputError {
        InputError::Missing {
            tool: self.name,
            field: p.name,
            kind: p.ty.name(),
        }
    }

    pub(crate) fn unknown(&self, key: &str) -> InputError {
        InputError::Unknown {
            tool: self.name,
            field: key.into(),
            accepted: self.params.iter().map(|p| p.name).collect(),
        }
    }

    fn positional(&self) -> Option<&'static str> {
        match self.name {
            "build" | "test" | "check" | "run" | "task_add" | "task_check" => Some("project"),
            "task_done" | "task_fail" | "task_abandon" | "task_show" | "task_start"
            | "worktree_create" | "worktree_remove" | "recover" | "abandon" => Some("id"),
            "queue_add" => Some("task"),
            "queue_show" | "queue_cancel" => Some("entry"),
            "tools" => Some("name"),
            _ => None,
        }
    }

    /// The inverse of parsing. Do not synthesize an empty argv element for a missing key.
    pub fn checked_args(&self, i: &Inputs) -> Result<Vec<String>, InputError> {
        for (n, (key, _)) in i.0.iter().enumerate() {
            if !self.params.iter().any(|p| p.name == *key) {
                return Err(self.unknown(key));
            }
            if i.0[..n].iter().any(|(k, _)| k == key) {
                return Err(InputError::Duplicate((*key).into()));
            }
        }
        let mut args: Vec<String> = match self.name {
            "abandon" => vec!["recover".into(), "--abandon".into()],
            name => name.split('_').map(String::from).collect(),
        };
        // The CLI recognizes the conflict in this order and reports exit 2 in the handler.
        if self.name == "recover" && i.bool("all") {
            args.push("--all".into());
        }
        for p in self.params {
            let Some(v) = i.get(p.name) else {
                if p.required {
                    return Err(self.missing(p));
                }
                continue;
            };
            match (p.ty, v) {
                (Ty::String, Val::Str(s)) => {
                    if self.positional() != Some(p.name) {
                        args.push(flag(p));
                    }
                    args.push(s.clone());
                }
                (Ty::Boolean, Val::Bool(on)) => {
                    if *on && self.name != "recover" {
                        args.push(flag(p));
                    }
                }
                (Ty::StringArray, Val::List(values)) => {
                    if p.required && values.is_empty() {
                        return Err(InputError::Invalid {
                            field: p.name,
                            reason: "must not be an empty array".into(),
                        });
                    }
                    if p.name == "command" {
                        args.push("--".into());
                        args.extend(values.iter().cloned());
                    } else {
                        for s in values {
                            args.extend([flag(p), s.clone()]);
                        }
                    }
                }
                _ => {
                    return Err(InputError::Invalid {
                        field: p.name,
                        reason: format!("must be {}", p.ty.name()),
                    })
                }
            }
        }
        Ok(args)
    }

    fn parse_fields(&self, words: &[&str]) -> Result<Inputs, InputError> {
        let mut rest = words;
        let mut inputs = Inputs::default();
        if matches!(self.name, "build" | "check" | "test" | "run") {
            if let Some((project, tail)) = rest.split_first() {
                inputs = inputs.with("project", Val::Str((*project).into()));
                rest = tail;
            }
        }
        // task start historically takes --worktree anywhere, including before --owner.
        let filtered;
        if self.name == "task_start" && rest.contains(&"--worktree") {
            filtered = rest
                .iter()
                .copied()
                .filter(|s| *s != "--worktree")
                .collect::<Vec<_>>();
            if filtered.len() + 1 != rest.len() {
                return Err(InputError::Duplicate("worktree".into()));
            }
            inputs = inputs.with("worktree", Val::Bool(true));
            rest = &filtered;
        }
        let mut it = rest.iter().copied();
        while let Some(word) = it.next() {
            if self.name == "run" && word == "--" {
                inputs = inputs.with("command", Val::List(it.map(String::from).collect()));
                break;
            }
            if self.name == "recover" && word == "--all" && inputs.get("id").is_some() {
                return Err(InputError::Syntax("give either a job id or --all"));
            }
            if let Some(key) = word.strip_prefix("--").filter(|_| self.name != "abandon") {
                let p = self
                    .params
                    .iter()
                    .find(|p| {
                        self.positional() != Some(p.name) && p.name != "command" && flag(p) == word
                    })
                    .ok_or_else(|| self.unknown(key.split('=').next().unwrap_or(key)))?;
                if inputs.get(p.name).is_some() {
                    if self.name == "tools" && p.name == "json" {
                        continue;
                    }
                    if p.ty != Ty::StringArray {
                        return Err(InputError::Duplicate(p.name.into()));
                    }
                }
                if p.ty == Ty::Boolean {
                    inputs = inputs.with(p.name, Val::Bool(true));
                    continue;
                }
                // Values such as a title beginning with "--" are data, including
                // when they look exactly like another supported option.
                let value = it.next().ok_or_else(|| InputError::Invalid {
                    field: p.name,
                    reason: format!("needs a value after {word}"),
                })?;
                if p.ty == Ty::StringArray {
                    if let Some((_, Val::List(list))) =
                        inputs.0.iter_mut().find(|(k, _)| *k == p.name)
                    {
                        list.push(value.into());
                    } else {
                        inputs = inputs.with(p.name, Val::List(vec![value.into()]));
                    }
                } else {
                    inputs = inputs.with(p.name, Val::Str(value.into()));
                }
            } else {
                if self.name == "run" {
                    return Err(InputError::Syntax("argument `command` must follow `--`"));
                }
                if self.name == "recover" && word.starts_with('-') {
                    return Err(InputError::Syntax("job id must not start with '-'"));
                }
                let key = self
                    .positional()
                    .ok_or(InputError::Syntax("unexpected positional argument"))?;
                if inputs.get(key).is_some() {
                    return Err(InputError::Duplicate(key.into()));
                }
                inputs = inputs.with(key, Val::Str(word.into()));
            }
        }
        // Reuse the schema order even when flags precede a positional argument.
        let mut canonical = Inputs::default();
        for p in self.params {
            if let Some(n) = inputs.0.iter().position(|(k, _)| *k == p.name) {
                let item = inputs.0.swap_remove(n);
                if p.required && matches!(&item.1, Val::List(v) if v.is_empty()) {
                    return Err(InputError::Invalid {
                        field: p.name,
                        reason: "must not be an empty array".into(),
                    });
                }
                canonical.0.push(item);
            } else if p.required {
                return Err(self.missing(p));
            }
        }
        Ok(canonical)
    }
}

fn flag(p: &Param) -> String {
    match p.name {
        "claims" => "--claim".into(),
        name => format!("--{}", name.replace('_', "-")),
    }
}

/// Select exactly one registry tool before validating the fields, so errors for
/// one command cannot disappear as the next parser in the table is tried.
pub fn resolve_checked(args: &[&str]) -> Result<(&'static Tool, Inputs), InputError> {
    // The old task-start parser stripped --worktree before matching the command
    // words. Keep that spelling valid without treating it as a global option.
    if let ["--worktree", "task", "start", rest @ ..] | ["task", "--worktree", "start", rest @ ..] =
        args
    {
        let mut reordered = vec!["task", "start", "--worktree"];
        reordered.extend_from_slice(rest);
        return resolve_checked(&reordered);
    }
    let (name, rest) = match args {
        ["recover", "--abandon", rest @ ..] => ("abandon".to_string(), rest),
        ["recover", "--list", rest @ ..] => ("jobs".to_string(), rest),
        [family @ ("task" | "queue" | "worktree"), sub, rest @ ..] => {
            (format!("{family}_{sub}"), rest)
        }
        [word, rest @ ..] if *word != "abandon" && !word.contains('_') => {
            ((*word).to_string(), rest)
        }
        _ => return Err(InputError::Syntax("expected a command")),
    };
    let t = find(&name).ok_or(InputError::Syntax("unknown command or subcommand"))?;
    Ok((t, t.parse_fields(rest)?))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checked_projection_requires_real_keys_and_types() {
        let t = find("build").unwrap();
        let empty = Inputs::default();
        assert!(matches!(
            t.checked_args(&empty),
            Err(InputError::Missing {
                tool: "build",
                field: "project",
                kind: "string"
            })
        ));
        assert!((t.to_args)(&empty).is_empty());
        let wrong = empty.with("project", Val::Bool(true));
        assert!(matches!(
            t.checked_args(&wrong),
            Err(InputError::Invalid {
                field: "project",
                ..
            })
        ));
        let valid = Inputs::default().with("project", Val::Str("p".into()));
        assert!(matches!(
            t.checked_args(&valid.clone().with("extra",Val::Bool(true))),
            Err(InputError::Unknown { field, .. }) if field=="extra"
        ));
        assert!(matches!(
            t.checked_args(&valid.with("project",Val::Str("other".into()))),
            Err(InputError::Duplicate(field)) if field=="project"
        ));
    }

    #[test]
    fn aliases_and_argument_order_preserve_legacy_inputs() {
        for a in [
            ["--worktree", "task", "start", "t", "--owner", "coder"],
            ["task", "--worktree", "start", "t", "--owner", "coder"],
            ["task", "start", "--owner", "coder", "t", "--worktree"],
        ] {
            let (tool, i) = resolve_checked(&a).unwrap();
            assert_eq!(tool.name, "task_start");
            assert_eq!(
                tool.checked_args(&i).unwrap(),
                ["task", "start", "t", "--owner", "coder", "--worktree"]
            );
        }
        let jobs = find("jobs").unwrap();
        assert_eq!(
            (jobs.parse)(&["recover", "--list"]),
            Some(Inputs::default())
        );
        assert!((jobs.parse)(&["recover", "--all"]).is_none());
        let (recover, i) = resolve_checked(&["recover", "--all", "j"]).unwrap();
        assert_eq!(recover.checked_args(&i).unwrap(), ["recover", "--all", "j"]);
        assert!(resolve(&["recover", "j", "--all"]).is_none());
        assert!(resolve(&["task_start", "t", "--owner", "coder"]).is_none());
        assert!(resolve(&["abandon", "j"]).is_none());
    }

    #[test]
    fn flags_can_surround_the_positional_but_run_tail_is_literal() {
        for (given, expected) in [
            (
                &["queue", "add", "--risk", "low", "t", "--coder", "local"][..],
                &["queue", "add", "t", "--risk", "low", "--coder", "local"][..],
            ),
            (
                &[
                    "task", "add", "--claim", "one", "p", "--claim", "two", "--title", "--claim",
                ],
                &[
                    "task", "add", "p", "--title", "--claim", "--claim", "one", "--claim", "two",
                ],
            ),
            (
                &["run", "p", "--task", "t", "--", "a", "", "--task", "--"],
                &["run", "p", "--task", "t", "--", "a", "", "--task", "--"],
            ),
            (&["recover", "--all"], &["recover", "--all"]),
            (&["recover", "--list"], &["jobs"]),
        ] {
            let (tool, inputs) = resolve_checked(given).unwrap();
            assert_eq!(tool.checked_args(&inputs).unwrap(), expected, "{given:?}");
        }
    }

    #[test]
    fn malformed_shapes_never_resolve_as_another_command() {
        for malformed in [
            &["queue", "run", "--entry", "q", "--entry", "other"][..],
            &["queue", "run", "--project"],
            &["task", "start", "t", "--owner", "--worktree"],
            &[
                "task",
                "start",
                "t",
                "--owner",
                "a",
                "--worktree",
                "--worktree",
            ],
            &["worktree", "remove", "t", "--keep-branch", "--keep-branch"],
            &["run", "p", "program"],
            &["recover", "--list", "j"],
            &["test", "p", "--task", "t", "--task", "u"],
        ] {
            assert!(resolve(malformed).is_none(), "{malformed:?}");
        }
        let msg = resolve_checked(&["task", "list", "--extra=omit-value"])
            .err()
            .unwrap()
            .to_string();
        assert!(msg.contains("unknown argument `extra`") && !msg.contains("omit-value"));
    }
}
