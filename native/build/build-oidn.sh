#!/usr/bin/env bash
# Build Intel Open Image Denoise (OIDN) 2.5.1 (Apache-2.0) from pinned upstream source.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

PKG_ID="oidn"
PKG_VERSION="2.5.1"
PKG_LICENSE="Apache-2.0"
PKG_LINKAGE="dynamic-permissive"
DEFAULT_JOBS=4

OIDN_ARCHIVE="oidn-2.5.1.src.tar.gz"
OIDN_URL="https://github.com/RenderKit/oidn/releases/download/v2.5.1/oidn-2.5.1.src.tar.gz"
OIDN_SHA256="e71fd043a70f1cc80e301d1b90df6c1f536098c4dd94baa612742f6db3369c36"

bs_parse_args "$@"

CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DOIDN_DEVICE_CPU=ON"
    "-DOIDN_DEVICE_SYCL=OFF"
    "-DOIDN_DEVICE_CUDA=OFF"
    "-DOIDN_DEVICE_HIP=OFF"
    "-DOIDN_DEVICE_METAL=OFF"
    "-DOIDN_APPS=OFF"
    "-DCMAKE_INSTALL_RPATH=\$ORIGIN:\$ORIGIN/../../tools/lib"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd ispc ispc
bs_require_cmd python3 python3
bs_require_cmd tar tar
bs_require_cmd curl curl
bs_require_header tbb/tbb.h libtbb-dev

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$OIDN_ARCHIVE" "$OIDN_URL" "$OIDN_SHA256"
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

bs_log "Extracting ${OIDN_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${OIDN_ARCHIVE}" -C "$BUILD_ROOT"
SRC_DIR="${BUILD_ROOT}/oidn-2.5.1"
BUILD_DIR="${BUILD_ROOT}/build"

bs_log "Configuring OIDN 2.5.1 (CPU device)..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${CONFIGURE_FLAGS[@]}"

bs_log "Building OIDN 2.5.1 with -j${JOBS}..."
bs_check_memory
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

mkdir -p "${INSTALL_PREFIX}/doc"
cp "${SRC_DIR}/LICENSE.txt" "${INSTALL_PREFIX}/doc/LICENSE.txt"
if [[ -f "${SRC_DIR}/third-party-programs.txt" ]]; then
    cp "${SRC_DIR}/third-party-programs.txt" "${INSTALL_PREFIX}/doc/third-party-programs.txt"
fi

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OIDN 2.5.1 build complete: ${INSTALL_PREFIX}"
