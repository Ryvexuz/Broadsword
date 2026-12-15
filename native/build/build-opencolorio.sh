#!/usr/bin/env bash
# Build OpenColorIO 2.6.0 (BSD-3-Clause) from pinned upstream release source.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

PKG_ID="opencolorio"
PKG_VERSION="2.6.0"
PKG_LICENSE="BSD-3-Clause"
PKG_LINKAGE="dynamic-permissive"
DEFAULT_JOBS=4

OCIO_ARCHIVE="OpenColorIO-2.6.0.tar.gz"
OCIO_URL="https://github.com/AcademySoftwareFoundation/OpenColorIO/releases/download/v2.6.0/OpenColorIO-2.6.0.tar.gz"
OCIO_SHA256="9271f4cb7751b465daf0e178323aef3f3fdf7595908ee4bb6442cceb73a24296"

bs_parse_args "$@"

CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DBUILD_SHARED_LIBS=ON"
    "-DOCIO_BUILD_APPS=ON"
    "-DOCIO_USE_OIIO_FOR_APPS=OFF"
    "-DOCIO_BUILD_PYTHON=OFF"
    "-DOCIO_BUILD_JAVA=OFF"
    "-DOCIO_BUILD_OPENFX=OFF"
    "-DOCIO_BUILD_NUKE=OFF"
    "-DOCIO_BUILD_DOCS=OFF"
    "-DOCIO_BUILD_TESTS=OFF"
    "-DOCIO_BUILD_GPU_TESTS=OFF"
    "-DOCIO_INSTALL_EXT_PACKAGES=NONE"
    "-DCMAKE_INSTALL_RPATH=\$ORIGIN:\$ORIGIN/../lib"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd pkg-config pkg-config
bs_require_cmd tar tar
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_pkg_config expat libexpat1-dev 2.6.0
bs_require_cmake_or_header yaml-cpp yaml-cpp/yaml.h libyaml-cpp-dev
bs_require_cmake_or_header Imath Imath/ImathConfig.h libimath-dev
bs_require_pkg_config zlib zlib1g-dev 1.2.13
bs_require_cmake_or_header minizip-ng minizip-ng/mz.h libminizip-ng-dev
bs_require_header pystring/pystring.h libpystring-dev
bs_require_header lcms2.h liblcms2-dev
bs_require_cmake_or_header OpenEXR OpenEXR/OpenEXRConfig.h libopenexr-dev

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$OCIO_ARCHIVE" "$OCIO_URL" "$OCIO_SHA256"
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

bs_log "Extracting ${OCIO_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${OCIO_ARCHIVE}" -C "$BUILD_ROOT"
SRC_DIR="${BUILD_ROOT}/OpenColorIO-2.6.0"
BUILD_DIR="${BUILD_ROOT}/build"

bs_log "Configuring OpenColorIO 2.6.0..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${CONFIGURE_FLAGS[@]}"

bs_log "Building OpenColorIO 2.6.0 with -j${JOBS}..."
bs_check_memory
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

mkdir -p "${INSTALL_PREFIX}/share/licenses/opencolorio"
cp "${SRC_DIR}/LICENSE" "${INSTALL_PREFIX}/share/licenses/opencolorio/LICENSE"

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OpenColorIO 2.6.0 build complete: ${INSTALL_PREFIX}"
