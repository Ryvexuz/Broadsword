#!/usr/bin/env bash
# Build PROJ 9.9.0 (MIT) + GDAL 3.13.3 (MIT, zero GPL drivers) from pinned upstream OSGeo sources.
# Links GEOS dynamically as unmodified LGPL-2.1; GDAL starts from GDAL_USE_EXTERNAL_LIBS=OFF
# and explicitly allow-lists only audited permissive/LGPL libraries (zero Poppler/MySQL/GSL/SFCGAL).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"
source "$BS_SCRIPT_DIR/build-zlib.sh"
source "$BS_SCRIPT_DIR/build-xz.sh"
source "$BS_SCRIPT_DIR/build-expat.sh"

PKG_ID="proj-gdal"
PKG_VERSION="9.9.0-3.13.3"
PKG_LICENSE="MIT AND LGPL-2.1-only AND curl AND libtiff AND LicenseRef-SQLite-Public-Domain AND Zlib AND 0BSD AND BSD-3-Clause"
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
    "-DEMBED_PROJ_DATA_PATH=OFF"
    "-DBUILD_TESTING=OFF"
    "-DCMAKE_INSTALL_RPATH=\$ORIGIN:\$ORIGIN/../lib"
)

GDAL_CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${NEUTRAL_INSTALL_PREFIX}"
    "-DCMAKE_PREFIX_PATH=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DBUILD_SHARED_LIBS=ON"
    # Only use compiled-in drivers. Do not scan the original SDK for
    # plugins or a gdalrc when a copied binary starts.
    "-DGDAL_AUTOLOAD_PLUGINS=OFF"
    "-DCMAKE_INSTALL_SYSCONFDIR=/etc"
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

SQLITE_FLAGS=("--prefix=$INSTALL_PREFIX" --disable-static --enable-shared --disable-readline --enable-rtree --soname=legacy)
DEP_FLAGS=(-G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$INSTALL_PREFIX"
    -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=ON -DBUILD_TESTING=OFF
    '-DCMAKE_INSTALL_RPATH=$ORIGIN:$ORIGIN/../lib')
TIFF_FLAGS=(-Dtiff-static=OFF -Dtiff-tools=OFF -Dtiff-tests=OFF -Dtiff-contrib=OFF -Dtiff-docs=OFF
    -Djbig=OFF -Dwebp=OFF -Dzstd=OFF -Dlerc=OFF -Djpeg=OFF -Dlibdeflate=OFF -Dzlib=ON -Dlzma=ON)
# The system libcrypto also needs zstd. Link curl to our copy directly
# so it is loaded via curl's RUNPATH before libcrypto resolves its imports.
ZSTD_FLAGS=(-DZSTD_BUILD_PROGRAMS=OFF -DZSTD_BUILD_STATIC=OFF -DZSTD_BUILD_SHARED=ON)
CURL_FLAGS=(-DCURL_USE_OPENSSL=ON -DCURL_USE_LIBPSL=OFF -DBUILD_CURL_EXE=OFF -DBUILD_STATIC_LIBS=OFF
    -DCURL_USE_LIBSSH2=OFF -DCURL_USE_LIBSSH=OFF -DUSE_NGHTTP2=OFF -DUSE_LIBIDN2=OFF
    -DCURL_BROTLI=OFF -DCURL_ZSTD=ON -DCURL_ZLIB=ON -DCURL_DISABLE_LDAP=ON -DCURL_DISABLE_LDAPS=ON)
CONFIGURE_FLAGS=(
    "--- SQLite ---" "${SQLITE_FLAGS[@]}"
    "--- TIFF, curl and GEOS ---" "${DEP_FLAGS[@]}"
    "--- TIFF ---" "${TIFF_FLAGS[@]}"
    "--- zstd ---" "${ZSTD_FLAGS[@]}"
    "--- curl ---" "${CURL_FLAGS[@]}"
    "--- PROJ 9.9.0 ---"
    "${PROJ_CONFIGURE_FLAGS[@]}"
    "--- GDAL 3.13.3 ---"
    "${GDAL_CONFIGURE_FLAGS[@]}"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd pkg-config pkg-config
bs_require_cmd make build-essential
bs_require_cmd bzip2 bzip2
bs_require_cmd tar tar
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_pkg_config openssl libssl-dev

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$PROJ_ARCHIVE" "$PROJ_URL" "$PROJ_SHA256"
bs_fetch_source "$GDAL_ARCHIVE" "$GDAL_URL" "$GDAL_SHA256"
bs_fetch_source sqlite-autoconf-3500400.tar.gz https://www.sqlite.org/2025/sqlite-autoconf-3500400.tar.gz \
    a3db587a1b92ee5ddac2f66b3edb41b26f9c867275782d46c3a088977d6a5b18
bs_fetch_source tiff-4.7.1.tar.xz https://download.osgeo.org/libtiff/tiff-4.7.1.tar.xz \
    b92017489bdc1db3a4c97191aa4b75366673cb746de0dce5d7a749d5954681ba
bs_fetch_source curl-8.18.0.tar.xz https://curl.se/download/curl-8.18.0.tar.xz \
    40df79166e74aa20149365e11ee4c798a46ad57c34e4f68fd13100e2c9a91946
bs_fetch_source geos-3.14.1.tar.bz2 https://download.osgeo.org/geos/geos-3.14.1.tar.bz2 \
    3c20919cda9a505db07b5216baa980bacdaa0702da715b43f176fb07eff7e716
bs_fetch_source zstd-1.5.7.tar.gz https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz \
    eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3
bs_fetch_zlib
CONFIGURE_FLAGS+=("--- zlib ---" "${ZLIB_FLAGS[@]}")
bs_fetch_xz
CONFIGURE_FLAGS+=("--- xz ---" "${XZ_FLAGS[@]}")
bs_fetch_expat
CONFIGURE_FLAGS+=("--- expat ---" "${EXPAT_FLAGS[@]}")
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
bs_build_zlib "$INSTALL_PREFIX"
bs_build_xz "$INSTALL_PREFIX"
bs_build_expat "$INSTALL_PREFIX"

# Build the GIS dependencies into this SDK only. The SQLite shell must not
# link GNU readline. Keep GEOS unmodified and dynamically linked.
export PATH="$INSTALL_PREFIX/bin:$PATH"
export CMAKE_PREFIX_PATH="$INSTALL_PREFIX:$CMAKE_PREFIX_PATH"
export PKG_CONFIG_PATH="$INSTALL_PREFIX/lib/pkgconfig:$PKG_CONFIG_PATH"
mkdir -p "$INSTALL_PREFIX/share/licenses"
(
    cd "$BUILD_ROOT"
    tar -xf "$BROADSWORD_SDK_CACHE/sqlite-autoconf-3500400.tar.gz"
    cd sqlite-autoconf-3500400
    bs_check_memory
    CFLAGS="$BS_AUTOCONF_CFLAGS" CPPFLAGS="-I$INSTALL_PREFIX/include" LDFLAGS="-L$INSTALL_PREFIX/lib" ./configure "${SQLITE_FLAGS[@]}"
    # Override autosetup's absolute libdir. A real SONAME also prevents
    # CMake consumers from embedding the full path to libsqlite3.so.
    export LD_RUN_PATH='$ORIGIN:$ORIGIN/../lib'
    make -j"$JOBS" LDFLAGS.rpath=
    make install LDFLAGS.rpath=
)
build_gis_dep() {
    local archive=$1 license=$2 subdir=$3
    shift 3
    local name="${archive%.tar.*}"
    bs_check_memory
    tar -xf "$BROADSWORD_SDK_CACHE/$archive" -C "$BUILD_ROOT"
    cmake -S "$BUILD_ROOT/$name/$subdir" -B "$BUILD_ROOT/$name-build" "${DEP_FLAGS[@]}" "$@"
    cmake --build "$BUILD_ROOT/$name-build" --parallel "$JOBS"
    cmake --install "$BUILD_ROOT/$name-build"
    cp "$BUILD_ROOT/$name/$license" "$INSTALL_PREFIX/share/licenses/$name.txt"
}
build_gis_dep tiff-4.7.1.tar.xz LICENSE.md . "${TIFF_FLAGS[@]}"
build_gis_dep zstd-1.5.7.tar.gz LICENSE build/cmake "${ZSTD_FLAGS[@]}"
build_gis_dep curl-8.18.0.tar.xz COPYING . "${CURL_FLAGS[@]}"
build_gis_dep geos-3.14.1.tar.bz2 COPYING .
bs_check_memory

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
GDAL_STAGE="${BUILD_ROOT}/gdal-stage"
rm -rf -- "$GDAL_STAGE"
DESTDIR="$GDAL_STAGE" cmake --install "$GDAL_BUILD"
cp -a "${GDAL_STAGE}${NEUTRAL_INSTALL_PREFIX}/." "${INSTALL_PREFIX}/"
bs_relocate_pkgconfig "$INSTALL_PREFIX" proj geos libcurl libtiff-4 libzstd sqlite3 zlib liblzma expat
BS_GDAL_DEP_PREFIX="$INSTALL_PREFIX" bs_relocate_pkgconfig "$NEUTRAL_INSTALL_PREFIX" gdal

# Only adjust installed consumer metadata. In particular, keep libgeos
# unmodified and leave GDAL_PREFIX consistent with libgdal's compiled fallback.
python3 -I -B - "$INSTALL_PREFIX" "$NEUTRAL_INSTALL_PREFIX" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
prefix = str(root)
neutral_prefix = sys.argv[2]
# Resolve the script itself first, including a symlink in a different bin/.
# Fail loudly if the resolved file was copied outside bin/ or renamed.
def locate(relative):
    suffix = "/" + relative
    return (
        '_script=$(realpath -e -- "$0") || exit 1\n'
        f'prefix=${{_script%{suffix}}}\n'
        'if [ "$prefix" = "$_script" ] || [ -z "$prefix" ]; then\n'
        f'  printf \'%s\\n\' "$0: expected resolved path to end with {suffix}, got $_script" >&2\n'
        '  exit 1\n'
        'fi\n'
        'unset _script'
    )

def edit(relative, replacements):
    path = root / relative
    text = path.read_text()
    for old, new, expected in replacements:
        if text.count(old) != expected:
            sys.exit(f"Expected {expected} occurrences of {old!r} in {path}")
        text = text.replace(old, new)
    if prefix in text or neutral_prefix in text:
        sys.exit(f"Unexpected remaining install path in {path}")
    # GEOS installs its config script read-only. Preserve the installed mode.
    updated = path.with_name(path.name + ".new")
    updated.write_text(text)
    updated.chmod(path.stat().st_mode)
    updated.replace(path)

edit("bin/curl-config", [(f"prefix='{prefix}'\n", locate("bin/curl-config") + "\n", 1)])
edit("bin/geos-config", [
    (f"prefix={prefix}\n", locate("bin/geos-config") + "\n", 1),
    ("echo ${prefix}", 'echo "${prefix}"', 1),
    ("echo ${includedir}", 'echo "${includedir}"', 1),
    ("echo -I${includedir}", 'echo "-I${includedir}"', 1),
    ("echo -L${libdir}", 'echo "-L${libdir}"', 6),
])
gdal = [("#!/bin/sh\n", "#!/bin/sh\n" + locate("bin/gdal-config") + "\n", 1)]
for key, value, source_prefix in (
    ("LIBS", "-L${prefix}/lib -lgdal", neutral_prefix),
    ("DEP_LIBS", "-ldl -L${prefix}/lib -lsqlite3 -lexpat -lgeos_c -lcurl -lproj -lz -lstdc++ -lm", prefix),
    ("PREFIX", "${prefix}", neutral_prefix),
    ("CFLAGS", "-I${prefix}/include", neutral_prefix),
    ("DATA", "${prefix}/share/gdal", neutral_prefix),
    ("PLUGINDIR", "${prefix}/lib/gdalplugins", neutral_prefix),
):
    assignment = f'CONFIG_{key}="{value}"'
    gdal.append((assignment.replace("${prefix}", source_prefix), assignment, 1))
    gdal.append((f"echo $CONFIG_{key}\n", f'echo "$CONFIG_{key}"\n', 1))
edit("bin/gdal-config", gdal)

edit("lib/cmake/CURL/CURLConfig.cmake", [
    (f"{prefix}/lib/libz.so", "${CMAKE_CURRENT_LIST_DIR}/../../../lib/libz.so", 2),
])
PY

mkdir -p "${INSTALL_PREFIX}/share/gdal"
cp "$GDAL_SRC/LICENSE.TXT" "$INSTALL_PREFIX/share/gdal/LICENSE.TXT"

# The shared receipt audit checks the full dependency graph for GPL libraries.
if [[ ! -e "${INSTALL_PREFIX}/lib/libproj.so.25" ]]; then
    bs_die "Expected ${INSTALL_PREFIX}/lib/libproj.so.25 after PROJ 9.9.0 install"
fi
if [[ ! -e "${INSTALL_PREFIX}/lib/libgdal.so.39" ]]; then
    bs_die "Expected ${INSTALL_PREFIX}/lib/libgdal.so.39 after GDAL 3.13.3 install"
fi
FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "PROJ 9.9.0 + GDAL 3.13.3 build complete: ${INSTALL_PREFIX}"
