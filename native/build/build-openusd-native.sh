#!/usr/bin/env bash
# Build Pixar OpenUSD 26.08 (TOST-1.0) from pinned upstream source with --no-python.
# Builds core USD C++ libraries (tf, gf, vt, plug, ar, sdf, usd, usdGeom, usdLux, usdShade, usdSkel)
# via CMake directly so zero unpinned third-party downloads occur during configure/build.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

PKG_ID="openusd-native"
PKG_VERSION="26.08"
PKG_LICENSE="TOST-1.0"
PKG_LINKAGE="dynamic-permissive"
DEFAULT_JOBS=2

USD_ARCHIVE="OpenUSD-26.08.tar.gz"
USD_URL="https://github.com/PixarAnimationStudios/OpenUSD/archive/refs/tags/v26.08.tar.gz"
USD_SHA256="4bccbb95cddda1dbeef2f74a08b9456352f2aa91bfd4578c0c613009c7950149"

bs_parse_args "$@"

CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DBUILD_SHARED_LIBS=ON"
    "-DPXR_ENABLE_PYTHON_SUPPORT=OFF"
    "-DPXR_BUILD_IMAGING=OFF"
    "-DPXR_BUILD_USD_IMAGING=OFF"
    "-DPXR_BUILD_USDVIEW=OFF"
    "-DPXR_BUILD_TESTS=OFF"
    "-DPXR_BUILD_EXAMPLES=OFF"
    "-DPXR_BUILD_TUTORIALS=OFF"
    "-DPXR_BUILD_DOCUMENTATION=OFF"
    "-DPXR_BUILD_USD_TOOLS=ON"
    "-DPXR_ENABLE_MATERIALX_SUPPORT=OFF"
    "-DPXR_ENABLE_OPENVDB_SUPPORT=OFF"
    "-DPXR_ENABLE_PTEX_SUPPORT=OFF"
    "-DPXR_ENABLE_PRECOMPILED_HEADERS=OFF"
    "-DCMAKE_INSTALL_RPATH=\$ORIGIN:\$ORIGIN/../lib:\$ORIGIN/../../tools/lib"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd tar tar
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_header tbb/tbb.h libtbb-dev
bs_require_pkg_config zlib zlib1g-dev

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$USD_ARCHIVE" "$USD_URL" "$USD_SHA256"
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
# Keep Ninja's completed objects across interrupted builds of this version.
# An explicit --force still requests a clean rebuild.
if (( BS_FORCE_BUILD )); then
    rm -rf "$BUILD_ROOT"
    rm -f "$INSTALL_PREFIX/build-receipt.json"
fi
mkdir -p "$BUILD_ROOT" "$INSTALL_PREFIX"

bs_log "Extracting ${USD_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${USD_ARCHIVE}" -C "$BUILD_ROOT"
SRC_DIR="${BUILD_ROOT}/OpenUSD-26.08"
BUILD_DIR="${BUILD_ROOT}/build"

bs_log "Configuring OpenUSD 26.08 (--no-python, core USD libraries)..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${CONFIGURE_FLAGS[@]}"

bs_log "Building OpenUSD 26.08 with -j${JOBS}..."
bs_check_memory
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

mkdir -p "${INSTALL_PREFIX}/share/licenses/openusd"
cp "${SRC_DIR}/LICENSE.txt" "${SRC_DIR}/NOTICE.txt" "${INSTALL_PREFIX}/share/licenses/openusd/"

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OpenUSD 26.08 build complete: ${INSTALL_PREFIX}"
