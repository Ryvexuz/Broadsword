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
PKG_LICENSE="TOST-1.0 AND Apache-2.0"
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
    "-DTBB_DIR=$BS_TOOLS/lib/cmake/TBB"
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
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd tar tar
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_header tbb/tbb.h libtbb-dev
bs_require_bootstrap

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$USD_ARCHIVE" "$USD_URL" "$USD_SHA256"
bs_fetch_tbb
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
bs_clean_package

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
bs_bundle_tbb
bs_fix_rpaths "$INSTALL_PREFIX"

# Prefer the sibling tools package. With discovery disabled, pxr exports
# the SDK tools install's TBB headers and an empty location for the imported library.
python3 -I -B - "$INSTALL_PREFIX/pxrConfig.cmake" "$BS_TOOLS" <<'PY'
from pathlib import Path
import sys

config = Path(sys.argv[1])
tools = sys.argv[2]
text = config.read_text()
for old, new in (
    ('find_dependency(TBB 2022.3.0 CONFIG)',
     'find_dependency(TBB 2022.3.0 CONFIG HINTS "${CMAKE_CURRENT_LIST_DIR}/../tools")'),
    (f'_add_property(INTERFACE_INCLUDE_DIRECTORIES "{tools}/include")',
     '_add_property(INTERFACE_INCLUDE_DIRECTORIES "${CMAKE_CURRENT_LIST_DIR}/../tools/include")'),
    ('_add_property(IMPORTED_LOCATION "")',
     '_add_property(IMPORTED_LOCATION "${CMAKE_CURRENT_LIST_DIR}/lib/libtbb.so.12")'),
):
    if text.count(old) != 1:
        sys.exit(f"Expected exactly one {old!r} in {config}")
    text = text.replace(old, new)
if tools in text:
    sys.exit(f"Unexpected remaining tools path in {config}")
config.write_text(text)
PY

mkdir -p "${INSTALL_PREFIX}/share/licenses/openusd"
cp "${SRC_DIR}/LICENSE.txt" "${SRC_DIR}/NOTICE.txt" "${INSTALL_PREFIX}/share/licenses/openusd/"

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OpenUSD 26.08 build complete: ${INSTALL_PREFIX}"
