#!/usr/bin/env bash
# Build Open CASCADE Technology (OCCT) 8.0.2 (LGPL-2.1-only with OCCT exception, no VTK)
# from pinned upstream source. Dynamic shared libraries only per ADR 0003/0005.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

PKG_ID="occt"
PKG_VERSION="8.0.2"
PKG_LICENSE="LGPL-2.1-only"
PKG_LINKAGE="dynamic-lgpl"
DEFAULT_JOBS=2

OCCT_ARCHIVE="OCCT-8.0.2.tar.gz"
OCCT_URL="https://github.com/Open-Cascade-SAS/OCCT/archive/refs/tags/V8_0_2.tar.gz"
OCCT_SHA256="4b3ecaa559cd4f772a8a763668ca692bf79a36b05c41e8871139eb8d4625de9c"

bs_parse_args "$@"

CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DBUILD_LIBRARY_TYPE=Shared"
    "-DINSTALL_DIR_LIB=lib"
    "-DINSTALL_DIR_BIN=bin"
    "-DINSTALL_DIR_INCLUDE=include/opencascade"
    "-DINSTALL_DIR_RESOURCE=share/opencascade/resources"
    "-DUSE_VTK=OFF"
    "-DUSE_FFMPEG=OFF"
    "-DUSE_TBB=OFF"
    "-DUSE_RAPIDJSON=OFF"
    "-DUSE_FREEIMAGE=OFF"
    "-DUSE_FREETYPE=ON"
    "-DBUILD_MODULE_Draw=OFF"
    "-DCMAKE_INSTALL_RPATH=\$ORIGIN"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd pkg-config pkg-config
bs_require_cmd tar tar
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_pkg_config freetype2 libfreetype-dev
bs_require_pkg_config fontconfig libfontconfig-dev
bs_require_header X11/Xlib.h libx11-dev
bs_require_header GL/gl.h libgl-dev
bs_require_header EGL/egl.h libegl-dev

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$OCCT_ARCHIVE" "$OCCT_URL" "$OCCT_SHA256"
bs_print_plan

if [[ "$BS_CHECK_ONLY" -eq 1 ]]; then
    if [[ "$preflight_ok" -ne 1 ]]; then
        bs_die "Preflight check failed due to missing system packages."
    fi
    bs_log "Preflight check PASSED."
    exit 0
fi

[[ "$preflight_ok" -eq 1 ]] || bs_die "Install missing system packages before building."
bs_acquire_build_lock
if bs_should_skip_existing; then
    exit 0
fi

STARTED_AT="$(bs_utc_now)"
rm -rf "$BUILD_ROOT"
mkdir -p "$BUILD_ROOT" "$INSTALL_PREFIX"

bs_log "Extracting ${OCCT_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${OCCT_ARCHIVE}" -C "$BUILD_ROOT"
SRC_DIR="${BUILD_ROOT}/OCCT-8_0_2"
BUILD_DIR="${BUILD_ROOT}/build"

bs_log "Configuring OCCT 8.0.2 (no VTK, shared LGPL-2.1)..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${CONFIGURE_FLAGS[@]}"

bs_log "Building OCCT 8.0.2 with -j${JOBS}..."
bs_check_memory
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

mkdir -p "${INSTALL_PREFIX}/share/doc/opencascade"
cp "${SRC_DIR}/LICENSE_LGPL_21.txt" "${INSTALL_PREFIX}/share/doc/opencascade/LICENSE_LGPL_21.txt"
cp "${SRC_DIR}/OCCT_LGPL_EXCEPTION.txt" "${INSTALL_PREFIX}/share/doc/opencascade/OCCT_LGPL_EXCEPTION.txt"

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OCCT 8.0.2 build complete: ${INSTALL_PREFIX}"
