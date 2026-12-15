#!/usr/bin/env bash
# Build Intel Embree 4.5.0 (Apache-2.0) from pinned upstream source.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

PKG_ID="embree"
PKG_VERSION="4.5.0"
PKG_LICENSE="Apache-2.0"
PKG_LINKAGE="dynamic-permissive"
DEFAULT_JOBS=4

EMBREE_ARCHIVE="embree-4.5.0.tar.gz"
EMBREE_URL="https://github.com/RenderKit/embree/archive/refs/tags/v4.5.0.tar.gz"
EMBREE_SHA256="6692fdf2b55831ac58732459443336d709974051d7ec642b3e1fcf06271b5eea"

bs_parse_args "$@"

CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DEMBREE_STATIC_LIB=OFF"
    "-DEMBREE_TUTORIALS=OFF"
    "-DEMBREE_ISPC_SUPPORT=OFF"
    "-DEMBREE_SYCL_SUPPORT=OFF"
    "-DEMBREE_TASKING_SYSTEM=TBB"
    "-DEMBREE_MAX_ISA=AVX2"
    "-DEMBREE_ZIP_MODE=OFF"
    # The embree target overrides INSTALL_RPATH with $ORIGIN. Append the
    # external link directory so the loader can also find the shared TBB.
    "-DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd tar tar
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_header tbb/tbb.h libtbb-dev

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$EMBREE_ARCHIVE" "$EMBREE_URL" "$EMBREE_SHA256"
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
# Reconfigure the versioned Ninja tree so install-only changes reuse objects.
rm -f "$INSTALL_PREFIX/build-receipt.json"
mkdir -p "$BUILD_ROOT" "$INSTALL_PREFIX"

bs_log "Extracting ${EMBREE_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${EMBREE_ARCHIVE}" -C "$BUILD_ROOT"
SRC_DIR="${BUILD_ROOT}/embree-4.5.0"
BUILD_DIR="${BUILD_ROOT}/build"

bs_log "Configuring Embree 4.5.0..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${CONFIGURE_FLAGS[@]}"

bs_log "Building Embree 4.5.0 with -j${JOBS}..."
bs_check_memory
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

mkdir -p "${INSTALL_PREFIX}/share/doc/embree"
cp "${SRC_DIR}/LICENSE.txt" "${INSTALL_PREFIX}/share/doc/embree/LICENSE.txt"
if [[ -f "${SRC_DIR}/third-party-programs.txt" ]]; then
    cp "${SRC_DIR}/third-party-programs.txt" "${INSTALL_PREFIX}/share/doc/embree/third-party-programs.txt"
fi

deps="$(LD_LIBRARY_PATH= ldd "$INSTALL_PREFIX/lib/libembree4.so")"
if [[ "$deps" == *"not found"* ]]; then
    bs_die "Unresolved Embree runtime dependencies: $deps"
fi

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "Embree 4.5.0 build complete: ${INSTALL_PREFIX}"
