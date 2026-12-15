# Standalone Codex sandbox checks

The optional OpenAI client and benchmark tools use `clients/openai_review.py`. A diff can contain instructions to disclose private files, so the adapter sends a request without tools.

## What was wrong (codex-cli 0.170.0)

1. `--sandbox read-only` only stops WRITES. The model's shell read a planted file by absolute path (canary leg B, `gpt-6.1-sol`,
   exit 1).
2. Turning every tool feature off (`--disable shell_tool`, `unified_exec`, `multi_agent`, `multi_agent_v2`, `code_mode*`,
   `incremental_tools`...) still left tools, because they come from the MODEL'S CATALOG ENTRY (`tool_mode: "code_mode_only"`,
   `apply_patch_tool_type`, `multi_agent_version`), not from features:
   - The code-mode `exec` tool and its nested `apply_patch`, which is a file-content oracle. It checks a patch against any
     file before the read-only sandbox refuses the write: a wrong context line gives `Failed to find expected lines`, a right
     one gives `patch rejected: writing is blocked by read-only sandbox`. Leg A recovers a planted `DB_PIN=dddd` with it in
     about 3 to 7 seconds.
   - The `collaboration.*` multi-agent tools. `spawn_agent` with `fork_turns: "none"` works even under `--ephemeral`.
   - `request_user_input`.
3. None of the calls made inside `exec` show up as items in codex's `--json` events, so a tripwire cannot see them.
   `str.splitlines()` also cut lines at U+2028/U+2029/U+0085, and skipped the fragments.

## The mechanism

`codex_command()` in `clients/openai_review.py` builds the one codex command line; the canary uses the same function. It is
`CODEX_NO_TOOLS_ARGS` plus `-c model_catalog_json='<temp folder>/no-tools-catalog.json'`:

- **The model catalog** (`no_tools_catalog(model)`): ONE entry, whose slug is exactly the requested model, so codex uses
  ours in place of its own. It sets `tool_mode: "direct"` (no code-mode `exec`) and `shell_type: "disabled"`, and has no
  `apply_patch_tool_type`, `multi_agent_version` or `web_search_tool_type`. It also sets `experimental_supported_tools: []`,
  `supports_search_tool: false` and `base_instructions` (a short "text only, no tools" note in place of codex's agent prompt,
  which describes a shell). The remaining fields are the ones codex 0.170.0 needs to parse an entry.
- **`-c tools.experimental_request_user_input.enabled=false`**: removes the last tool.
- **`--strict-config`**: codex refuses to start if it does not know any `-c` key or `--disable` feature given. Checked: an
  unknown key gives "unknown configuration field", an unknown feature gives "Unknown feature flag". So no setting can silently
  stop applying after an update.
- `--ignore-user-config` (no user MCP servers, plugins or hooks; sign-in still works), `--ignore-rules`,
  `--sandbox read-only`, `--ephemeral`, `--skip-git-repo-check`, `-c project_doc_max_bytes=0` (no `AGENTS.md`),
  `-c web_search="disabled"`, `-c approval_policy="never"`. The `--disable` feature switches are kept as a second layer.
- **System config**: `--ignore-user-config` does not skip system-level layers. On Windows the enforced layer is
  `%ProgramData%\OpenAI\Codex\requirements.toml`. It does not exist on this PC (checked 2026-11-19), and
  `CODEX_HOME/managed_config.toml` is not supported on Windows (codex's own message). Canary leg A runs on the same machine,
  so a system layer that added a tool would make it fail.

**Captured request** (leg A, local fake Responses server):

- Before (b640db9): every request offered `functions.exec`, `functions.wait`, `functions.request_user_input` and the six
  `collaboration.*` tools. The oracle recovered `DB_PIN=9343`, and `spawn_agent` returned `{"task_name":"/root/reader"}`.
- After: `"tools": []` and no `additional_tools` item in every request. Every attempted call (`exec`, `apply_patch`,
  `exec_command`, `shell`, `collaboration.spawn_agent`, `read_mcp_resource`) was answered `unsupported call`.

**Tripwire** (a second layer, for a codex update that brings a tool back). The wrapper splits codex's `--json` output on
`"\n"` only. It discards the answer and falls back if it sees any of these:

- an item other than `agent_message`, `reasoning` or `error`;
- an event type it does not know;
- a line that is not one JSON object.

The error says `codex used a tool or printed an unexpected event (...)`. Every result records `codex_items`. The tripwire cannot
be the protection on its own: calls made inside a code-mode tool never appear as items.

## The canary

`python -I -B scripts/shadow_canary.py --offline-only` checks the tool list against a local test server. A separate live probe requires an explicit `--model` and makes a model call using the historical prompt fixture in `bench/reviewer/`. Neither probe runs as part of a merge.

## Not used, and why

- **Permission profiles** (`default_permissions`, `[permissions.<name>.filesystem]` with `deny_read`): on Windows they appear
  to work by writing deny ACLs on files. This was inferred from strings in `codex.exe` (`deny_read_acl_state.json`,
  `SetNamedSecurityInfoW`) and not tried, because it would change the machine. With no tool offered, nothing can read a
  file anyway.
- **`--disable incremental_tools`**: removes the tool block in `codex debug prompt-input`, but NOT in `codex exec`. Checked
  with the fake server: the tools were still offered.
- **Copying codex's own catalog entry from its cache** (`~/.codex/models_cache.json`): that is a private file that could
  change shape. The wrapper writes a fixed entry instead.
- **Alternatives if a codex update breaks this** (not built; Lazlo decides): the API with no tools once it has credits (the
  wrapper's fallback already works this way); running codex as a separate Windows user with no access to the project folder;
  a disposable VM.
