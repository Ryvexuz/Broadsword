#!/usr/bin/env bash
# Build PROJ 9.9.0 (MIT) + GDAL 3.13.3 (MIT, zero GPL drivers) from pinned upstream OSGeo sources.
# Links GEOS dynamically as unmodified LGPL-2.1; GDAL starts from GDAL_USE_EXTERNAL_LIBS=OFF
# and explicitly allow-lists only audited permissive/LGPL libraries (zero Poppler/MySQL/GSL/SFCGAL).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

PKG_ID="proj-gdal"
PKG_VERSION="9.9.0-3.13.3"
PKG_LICENSE="MIT AND LGPL-2.1-only"
PKG_LINKAGE="dynamic-lgpl"
DEFAULT_JOBS=2

PROJ_ARCHIVE="proj-9.9.0.tar.gz"
PROJ_URL="https://download.osgeo.org/proj/proj-9.9.0.tar.gz"
PROJ_SHA256="791a0610547eeabb17006cfd49cdbd2034f3240f47ed5e88a1031811f4e2bcf3"

GDAL_ARCHIVE="gdal-3.13.3.tar.xz"
GDAL_URL="https://download.osgeo.org/gdal/3.13.3/gdal-3.13.3.tar.xz"
GDAL_SHA256="a3348c2102dd91962290007d7c293b467bb1b0cd89f086f24bb97b9b653a9804"

bs_parse_args "$@"

PROJ_CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DBUILD_SHARED_LIBS=ON"
    "-DENABLE_CURL=ON"
    "-DENABLE_TIFF=ON"
    "-DBUILD_TESTING=OFF"
    "-DCMAKE_INSTALL_RPATH=\$ORIGIN:\$ORIGIN/../lib"
)

GDAL_CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_PREFIX_PATH=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DBUILD_SHARED_LIBS=ON"
    "-DGDAL_USE_EXTERNAL_LIBS=OFF"
    "-DGDAL_USE_SQLITE3=ON"
    "-DGDAL_USE_GEOS=ON"
    "-DGDAL_USE_CURL=ON"
    "-DGDAL_USE_ZLIB=ON"
    "-DGDAL_USE_EXPAT=ON"
    "-DGDAL_USE_TIFF_INTERNAL=ON"
    "-DGDAL_USE_GEOTIFF_INTERNAL=ON"
    "-DGDAL_USE_PNG_INTERNAL=ON"
    "-DGDAL_USE_JPEG_INTERNAL=ON"
    "-DGDAL_USE_POPPLER=OFF"
    "-DGDAL_USE_MYSQL=OFF"
    "-DGDAL_USE_GSL=OFF"
    "-DGDAL_USE_SFCGAL=OFF"
    "-DBUILD_PYTHON_BINDINGS=OFF"
    "-DBUILD_JAVA_BINDINGS=OFF"
    "-DBUILD_CSHARP_BINDINGS=OFF"
    "-DBUILD_TESTING=OFF"
    "-DCMAKE_INSTALL_RPATH=\$ORIGIN:\$ORIGIN/../lib"
)

CONFIGURE_FLAGS=(
    "--- PROJ 9.9.0 ---"
    "${PROJ_CONFIGURE_FLAGS[@]}"
    "--- GDAL 3.13.3 ---"
    "${GDAL_CONFIGURE_FLAGS[@]}"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd pkg-config pkg-config
bs_require_cmd sqlite3 sqlite3
bs_require_cmd tar tar
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_header sqlite3.h libsqlite3-dev
bs_require_header tiff.h libtiff-dev
bs_require_header curl/curl.h libcurl4-openssl-dev
bs_require_header geos_c.h libgeos-dev
bs_require_pkg_config expat libexpat1-dev
bs_require_pkg_config zlib zlib1g-dev
bs_require_pkg_config openssl libssl-dev

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$PROJ_ARCHIVE" "$PROJ_URL" "$PROJ_SHA256"
bs_fetch_source "$GDAL_ARCHIVE" "$GDAL_URL" "$GDAL_SHA256"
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

bs_log "Extracting ${PROJ_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${PROJ_ARCHIVE}" -C "$BUILD_ROOT"
PROJ_SRC="${BUILD_ROOT}/proj-9.9.0"
PROJ_BUILD="${BUILD_ROOT}/build-proj"

bs_log "Configuring PROJ 9.9.0..."
cmake -S "$PROJ_SRC" -B "$PROJ_BUILD" "${PROJ_CONFIGURE_FLAGS[@]}"

bs_log "Building PROJ 9.9.0 with -j${JOBS}..."
bs_check_memory
cmake --build "$PROJ_BUILD" --parallel "$JOBS"
cmake --install "$PROJ_BUILD"

mkdir -p "${INSTALL_PREFIX}/share/doc/proj"
cp "${PROJ_SRC}/COPYING" "${INSTALL_PREFIX}/share/doc/proj/COPYING"

bs_log "Extracting ${GDAL_ARCHIVE}..."
tar -xJf "${BROADSWORD_SDK_CACHE}/${GDAL_ARCHIVE}" -C "$BUILD_ROOT"
GDAL_SRC="${BUILD_ROOT}/gdal-3.13.3"
GDAL_BUILD="${BUILD_ROOT}/build-gdal"

bs_log "Configuring GDAL 3.13.3 (zero GPL drivers)..."
cmake -S "$GDAL_SRC" -B "$GDAL_BUILD" "${GDAL_CONFIGURE_FLAGS[@]}"

bs_log "Building GDAL 3.13.3 with -j${JOBS}..."
bs_check_memory
cmake --build "$GDAL_BUILD" --parallel "$JOBS"
cmake --install "$GDAL_BUILD"

mkdir -p "${INSTALL_PREFIX}/share/gdal"
if [[ -f "${GDAL_SRC}/LICENSE.TXT" ]]; then
    cp "${GDAL_SRC}/LICENSE.TXT" "${INSTALL_PREFIX}/share/gdal/LICENSE.TXT"
fi

# Verify libgdal.so.39 and libproj.so.25 exist and do not link GPL libraries.
if [[ ! -e "${INSTALL_PREFIX}/lib/libproj.so.25" ]]; then
    bs_die "Expected ${INSTALL_PREFIX}/lib/libproj.so.25 after PROJ 9.9.0 install"
fi
if [[ ! -e "${INSTALL_PREFIX}/lib/libgdal.so.39" ]]; then
    bs_die "Expected ${INSTALL_PREFIX}/lib/libgdal.so.39 after GDAL 3.13.3 install"
fi
if command -v ldd >/dev/null 2>&1; then
    if ldd "${INSTALL_PREFIX}/lib/libgdal.so.39" | grep -qiE 'libpoppler|libmysqlclient|libgsl|libSFCGAL'; then
        bs_die "Built libgdal.so.39 unexpectedly links a GPL library!"
    fi
fi

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "PROJ 9.9.0 + GDAL 3.13.3 build complete: ${INSTALL_PREFIX}"
