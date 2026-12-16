#!/usr/bin/env bash
# Launch from any directory, including a GNOME application entry.
set -euo pipefail
root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$root"
export PATH="${CARGO_HOME:-$HOME/.cargo}/bin:$PATH"
out="$root/build/release"
binary="$out/broadsword-ui"

# A linked worktree owns its build. Live logs, installs and Forge live at main.
workspace="$root"
if [[ -f .git ]] && common=$(git rev-parse --path-format=absolute --git-common-dir); then
    parent=$(dirname -- "$common")
    if [[ -f "$parent/broadsword.toml" ]]; then workspace="$parent"; fi
fi

if [[ ! -x "$binary" ]] || [[ -n $(find Cargo.toml Cargo.lock rust-toolchain.toml .cargo crates/broadsword{,-ui} \
    -type f -newer "$binary" -print -quit) ]]; then
    mkdir -p "$HOME/.cache/bs-locks"
    printf 'Building Broadsword UI under the shared build lock…\n'
    if ! flock "$HOME/.cache/bs-locks/heavy-build.lock" cargo build --release --locked -p broadsword-ui -j4 --target-dir "$root/build"; then
        notify-send "Broadsword" "Build failed. Run scripts/broadsword-ui.sh in a terminal for details." 2>/dev/null || true
        exit 1
    fi
fi

scripts/install-ui-launcher.sh --build-output
exec "$binary" --root "$workspace" "$@"
