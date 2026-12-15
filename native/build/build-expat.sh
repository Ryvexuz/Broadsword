#!/usr/bin/env bash
# Shared recipe sourced by the SDK builds and the private Wayland scanner.
EXPAT_FLAGS=(-DEXPAT_SHARED_LIBS=ON -DEXPAT_BUILD_TOOLS=OFF -DEXPAT_BUILD_DOCS=OFF
    -DEXPAT_BUILD_EXAMPLES=OFF)

bs_fetch_expat() {
    bs_fetch_source expat-2.11.0.tar.xz \
        https://github.com/libexpat/libexpat/releases/download/R_2_11_0/expat-2.11.0.tar.xz \
        61e7614b602201c28a189dafee78f5bceaee192bbde46a930752ff09cf5542fa
}

bs_build_expat() {
    bs_build_runtime expat-2.11.0 COPYING expat "$1" "${EXPAT_FLAGS[@]}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    source "$(dirname "$0")/common.sh"
    bs_runtime_main expat 2.11.0 MIT "$@"
fi
