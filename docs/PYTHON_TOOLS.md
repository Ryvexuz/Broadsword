# Python maintenance tools

Use Python 3.11 or newer at the
Broadsword root. Prefix each invocation below with `python -I -B scripts/`
(for example, `python -I -B scripts/move_check.py --help`).
The examples describe the interface. Use temporary fixtures for tests.

| Script and arguments | Current caller or use | Test under scripts/ |
| --- | --- | --- |
| `move_check.py --repo . --trunk main --max-other 0` | Manual review of a committed move against the merge base. Uses Git's NUL-delimited paths. A diff with no changes fails. This does not move files. | test_move_check.py |
| `review_costs.py --since 20261118` | `baseline.py` imports the header parser. The CLI summarizes main checkout review records and reports unpriced attempts separately. | test_review_costs.py |
| `shadow_canary.py --offline-only` | `clients/openai_review.py` launches the offline leg. `bench/reviewer/replay.py` imports its prompt parser. The full canary can call a model. | test_shadow_canary.py |

## Staging Linux native SDKs for Forge

`stage_linux_native.py` puts the Linux SDKs where Forge's `NativeLocator`
looks for them: `<forge>/shared/native/<pkg>`. Forge rejects symlinks that
leave its root, so the tool hardlinks each file (or copies it across
filesystems) instead of linking the directory.

```sh
python3 -I -B scripts/stage_linux_native.py --dry-run          # verify only
python3 -I -B scripts/stage_linux_native.py                    # stage into projects/forge
python3 -I -B scripts/stage_linux_native.py --forge <checkout> --package ffmpeg-lgpl
python3 -I -B scripts/stage_linux_native.py --forge <checkout> --package opencolorio
python3 -I -B scripts/stage_linux_native.py --native-root <FORGE_NATIVE_ROOT>/shared/native
```

Staging OpenColorIO into a Forge checkout also builds and seals the Linux
C-ABI bridge. This uses Forge's `platform/color/native/build_bridge.py` under
`bs-lock` with `$CXX` or `c++`. The loader finds
`shared/native/bridges/opencolorio/libocio_c_bridge.so` beside the SDK.
No environment setting is needed. For a custom build, `FORGE_OCIO_BRIDGE_DIR`
selects a Forge-relative directory at build time and runtime. Staging always
targets the canonical directory.

The staged OCIO package has a separate `.broadsword-native.json` covering the
SDK files, original build receipt and staging marker. Rerunning staging checks
the bridge seal and rebuilds on SDK or bridge source changes. From Forge,
`python3 -I -B scripts/native_deps.py status` reports `bridge=staged` for OCIO.
Use `--forge` for Studio. The standalone `--native-root` mode stages SDKs
only because it has no Forge source checkout.

- The name mapping comes from `native/manifest.toml`: `rel_dir` names the
  Forge directory and the `linux-x86_64` target's `install_prefix` (or
  `<id>-<version>-linux-x86_64`) names the install under
  `$BROADSWORD_SDK_PREFIX` (default `~/.local/share/broadsword-sdk`). With
  `--forge`, only the directories listed in that checkout's `forge.toml` are
  staged.
- Each SDK must have a Linux `build-receipt.json` that matches the installed
  files exactly. Windows PE binaries are refused. If a check fails, the
  error names the fix, usually `native/build/build-all.sh` or the package's
  build script.
- The platform-neutral `clap` and `openusd-fixtures` packages are copied from
  the main checkout's `shared/native` (or `--neutral-source`). The tool only
  reads that directory and refuses to stage when source and destination resolve
  to the same directory.
- Reruns skip up-to-date packages. A package directory the tool did not stage
  (such as a Windows build), or a staged directory with extra non-SDK files
  (such as a bridge `.so` written into `shared/native/<pkg>/lib` by
  `build_bridge.py`), is not deleted silently: the tool refuses and lists the
  extra files unless `--replace` is passed.
- The staged files are hardlinks to the SDK install, so don't edit them in
  place.
- Tests: `test_stage_linux_native.py`.

## Local package

`pyproject.toml` exposes `move_check.py` as `broadsword-move-check`. The scripts also run directly from this checkout.
