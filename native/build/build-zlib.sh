#!/usr/bin/env bash
# Source after common.sh. Build directly into the consuming package.
ZLIB_FLAGS=(-DZLIB_BUILD_STATIC=OFF -DZLIB_BUILD_SHARED=ON)

bs_fetch_zlib() {
    bs_fetch_source zlib-1.4.tar.xz \
        https://github.com/madler/zlib/releases/download/v1.4/zlib-1.4.tar.xz \
        4f11c512053d7bab8d9e9b89bde3575add3e4c50a383b42ef6cb837035fc5a7c
}

bs_build_zlib() {
    bs_build_runtime zlib-1.4 LICENSE zlib "$1" "${ZLIB_FLAGS[@]}"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    source "$(dirname "$0")/common.sh"
    bs_runtime_main zlib 1.4 Zlib "$@"
fi
