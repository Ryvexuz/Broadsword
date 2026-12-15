#!/usr/bin/env bash
# Build the command-line tools for upstream tests. Only ship liblzma.
XZ_FLAGS=(-DBUILD_SHARED_LIBS=ON -DXZ_NLS=OFF -DXZ_DOC=OFF
    -DXZ_TOOL_SCRIPTS=OFF)

bs_fetch_xz() {
    bs_fetch_source xz-5.8.5.tar.xz \
        https://github.com/tukaani-project/xz/releases/download/v5.8.5/xz-5.8.5.tar.xz \
        753b33d20371fc0765e202763ef7771000b255fcb0b73951cf8c2baa86be47d2
}

bs_build_xz() {
    bs_build_runtime xz-5.8.5 COPYING.0BSD liblzma "$1" "${XZ_FLAGS[@]}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    source "$(dirname "$0")/common.sh"
    bs_runtime_main xz 5.8.5 0BSD "$@"
fi
