#!/usr/bin/env bash
# Generate absolute desktop paths at install time. Never run a shell via Exec.
set -euo pipefail
root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd -P)
runner="$root/scripts/broadsword-ui.sh"
src="$root/crates/broadsword-ui/assets/icon/broadsword-512.png"
data="${XDG_DATA_HOME:-$HOME/.local/share}"

case "${1:-}" in
    --build-output)
        dest="$root/build/release"
        icon="$dest/broadsword.png"
        ;;
    "")
        dest="$root"
        icon="$data/icons/hicolor/512x512/apps/broadsword.png"
        ;;
    *) echo "Usage: scripts/install-ui-launcher.sh [--build-output]" >&2; exit 2 ;;
esac

entry="$dest/Broadsword.desktop"
# Desktop Entry strings have two escaping layers for Exec arguments.
python3 -I -B - "$runner" "$src" "$icon" "$entry" "${1:-}" "$data" <<'PY'
from pathlib import Path
import sys

runner, src, icon, entry, mode, data = sys.argv[1:]
def string(value):
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")

arg = "".join("\\" + c if c in '\\`"$' else c for c in runner).replace("%", "%%")
body = f"""[Desktop Entry]
Type=Application
Name=Broadsword
Comment=Inspect Linux builds, tests, SDKs and engineering progress
Exec="{string(arg)}"
Icon={string(icon)}
Terminal=false
Categories=Development;
X-Broadsword-UI=true
"""
targets = [Path(entry)]
if not mode:
    targets.append(Path(data) / "applications/Broadsword.desktop")
for path in targets:
    if path.is_symlink() or (path.exists() and "X-Broadsword-UI=true" not in path.read_text().splitlines()):
        sys.exit(f"Refusing to overwrite unrelated launcher {path}")
if Path(icon).is_symlink():
    sys.exit(f"Refusing to overwrite icon link {icon}")
Path(icon).parent.mkdir(parents=True, exist_ok=True)
Path(icon).write_bytes(Path(src).read_bytes())
for path in targets:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    if not mode:
        print(path)
if not mode:
    print(icon)
PY
if ! gio set "$entry" metadata::trusted true 2>/dev/null; then
    printf 'GNOME trust metadata unavailable for %s. Use gio launch or the script.\n' "$entry" >&2
fi
