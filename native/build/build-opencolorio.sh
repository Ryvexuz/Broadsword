#!/usr/bin/env bash
# Build OpenColorIO 2.6.0 (BSD-3-Clause) from pinned upstream release source.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"
source "$BS_SCRIPT_DIR/build-zlib.sh"
source "$BS_SCRIPT_DIR/build-expat.sh"

PKG_ID="opencolorio"
PKG_VERSION="2.6.0"
PKG_LICENSE="BSD-3-Clause AND MIT AND Zlib"
PKG_LINKAGE="dynamic-permissive"
BS_RECEIPT_APPS=1
DEFAULT_JOBS=4

OCIO_ARCHIVE="OpenColorIO-2.6.0.tar.gz"
OCIO_URL="https://github.com/AcademySoftwareFoundation/OpenColorIO/releases/download/v2.6.0/OpenColorIO-2.6.0.tar.gz"
OCIO_SHA256="9271f4cb7751b465daf0e178323aef3f3fdf7595908ee4bb6442cceb73a24296"

bs_parse_args "$@"

DEPS_PREFIX="$BUILD_ROOT/deps"
OCIO_FLAGS=(
    "-DCMAKE_PREFIX_PATH=$DEPS_PREFIX;$INSTALL_PREFIX"
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DBUILD_SHARED_LIBS=ON"
    "-DOCIO_BUILD_APPS=ON"
    "-DOCIO_USE_OIIO_FOR_APPS=OFF"
    # CheckSupportGL.cmake auto-enables GL for apps when host headers are present.
    "-DCMAKE_DISABLE_FIND_PACKAGE_OpenGL=ON"
    "-DCMAKE_DISABLE_FIND_PACKAGE_GLEW=ON"
    "-DCMAKE_DISABLE_FIND_PACKAGE_GLUT=ON"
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
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_require_cmd python3 python3

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$OCIO_ARCHIVE" "$OCIO_URL" "$OCIO_SHA256"
# Use explicit archives instead of network clones in CMake ExternalProject.
# Keep the permissive dependencies private and include their pins in the receipt.
deps_flags=(-G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$DEPS_PREFIX"
    "-DCMAKE_PREFIX_PATH=$DEPS_PREFIX;$INSTALL_PREFIX" -DCMAKE_INSTALL_LIBDIR=lib
    -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_TESTING=OFF)
CONFIGURE_FLAGS=("${OCIO_FLAGS[@]}" "--- dependencies ---" "${deps_flags[@]}")
ocio_dep() {
    local name=$1 repo=$2 tag=$3 sha=$4 license=$5
    shift 5
    local archive="$name-$tag.tar.gz" src="$BUILD_ROOT/$name-src" build="$BUILD_ROOT/$name-build"
    if [[ "$dep_phase" == fetch ]]; then
        bs_fetch_source "$archive" "https://github.com/$repo/archive/refs/tags/$tag.tar.gz" "$sha"
        CONFIGURE_FLAGS+=("$name" "$@")
        return
    fi
    bs_check_memory
    mkdir -p "$src" "$INSTALL_PREFIX/share/licenses/$name"
    tar -xzf "$BROADSWORD_SDK_CACHE/$archive" -C "$src" --strip-components=1
    cp "$src/$license" "$INSTALL_PREFIX/share/licenses/$name/"
    # Use OCIO's own build descriptions for projects without native CMake support.
    case "$name" in
        pystring) cp "$SRC_DIR/share/cmake/projects/Buildpystring.cmake" "$src/CMakeLists.txt" ;;
        Little-CMS) cp "$SRC_DIR/share/cmake/projects/Buildlcms2.cmake" "$src/CMakeLists.txt" ;;
    esac
    cmake -S "$src" -B "$build" "${deps_flags[@]}" "$@"
    cmake --build "$build" --parallel "$JOBS"
    cmake --install "$build"
}
ocio_dependencies() {
    local dep_phase=$1
    ocio_dep yaml-cpp jbeder/yaml-cpp yaml-cpp-0.9.0 \
        25cb043240f828a8c51beb830569634bc7ac603978e0f69d6b63558dadefd49a LICENSE \
        -DYAML_CPP_BUILD_TESTS=OFF -DYAML_CPP_BUILD_TOOLS=OFF
    ocio_dep pystring imageworks/pystring v1.1.4 \
        49da0fe2a049340d3c45cce530df63a2278af936003642330287b68cefd788fb LICENSE
    ocio_dep Imath AcademySoftwareFoundation/Imath v3.2.3 \
        e10c12b3f21f45bf08e09d4215d9c7691368d747beebd840de0b6fefed2df9f8 LICENSE.md
    ocio_dep minizip-ng zlib-ng/minizip-ng 4.2.2 \
        71af7b9799856d8b03619df3949e9c1be9703f8de0795af71399ba283cb27aac LICENSE \
        -DMZ_COMPAT=OFF -DMZ_ZLIB=ON -DMZ_ZLIB_FLAVOR=zlib -DMZ_FETCH_LIBS=OFF -DMZ_BZIP2=OFF -DMZ_LZMA=OFF \
        -DMZ_PPMD=OFF -DMZ_PKCRYPT=OFF -DMZ_WZAES=OFF \
        -DMZ_ZSTD=OFF -DMZ_OPENSSL=OFF -DMZ_LIBBSD=OFF -DMZ_ICONV=OFF
    ocio_dep Little-CMS mm2/Little-CMS lcms2.17 \
        6e6f6411db50e85ae8ff7777f01b2da0614aac13b7b9fcbea66dc56a1bc71418 LICENSE
    ocio_dep libdeflate ebiggers/libdeflate v1.25 \
        d11473c1ad4c57d874695e8026865e38b47116bbcb872bfc622ec8f37a86017d COPYING \
        -DLIBDEFLATE_BUILD_SHARED_LIB=OFF -DLIBDEFLATE_BUILD_GZIP=OFF
    ocio_dep openexr AcademySoftwareFoundation/openexr v3.3.5 \
        cb0c88710c906c9bfc59027eb147e780d508c7be1a90b43af3ec9e3c2987b70d LICENSE.md \
        -DOPENEXR_BUILD_TOOLS=OFF -DOPENEXR_BUILD_EXAMPLES=OFF -DFETCHCONTENT_FULLY_DISCONNECTED=ON
}
ocio_dependencies fetch
bs_fetch_zlib
CONFIGURE_FLAGS+=("--- zlib ---" "${ZLIB_FLAGS[@]}")
bs_fetch_expat
CONFIGURE_FLAGS+=("--- expat ---" "${EXPAT_FLAGS[@]}")
bs_log "GL preview (ociodisplay) disabled intentionally. Building CLI apps without OpenGL, GLEW or GLUT."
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
bs_build_expat "$INSTALL_PREFIX"
export PKG_CONFIG_PATH="$INSTALL_PREFIX/lib/pkgconfig:$PKG_CONFIG_PATH"

bs_log "Extracting ${OCIO_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${OCIO_ARCHIVE}" -C "$BUILD_ROOT"
SRC_DIR="${BUILD_ROOT}/OpenColorIO-2.6.0"
BUILD_DIR="${BUILD_ROOT}/build"

ocio_dependencies build
bs_check_memory
bs_log "Configuring OpenColorIO 2.6.0..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${OCIO_FLAGS[@]}"

bs_log "Building OpenColorIO 2.6.0 with -j${JOBS}..."
bs_check_memory
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"
bs_relocate_pkgconfig "$INSTALL_PREFIX" OpenColorIO zlib expat

# The setup script is sourced, so $0 would identify the caller. Bash
# supplies the file being sourced even when the caller is in another tree.
python3 -I -B - "$INSTALL_PREFIX" <<'PY'
from pathlib import Path
import sys

prefix = sys.argv[1]
path = Path(prefix) / "share/ocio/setup_ocio.sh"
text = path.read_text()
header = """#!/usr/bin/env bash
if [ -z "${BASH_VERSION:-}" ]; then
    echo "Source setup_ocio.sh from Bash" >&2
    return 1
fi
if ! _ocio_script=$(realpath -e -- "${BASH_SOURCE[0]}"); then
    unset _ocio_script
    return 1
fi
_ocio_root=${_ocio_script%/share/ocio/setup_ocio.sh}
if [ "$_ocio_root" = "$_ocio_script" ] || [ -z "$_ocio_root" ]; then
    printf '%s\\n' "${BASH_SOURCE[0]}: expected resolved path to end with /share/ocio/setup_ocio.sh, got $_ocio_script" >&2
    unset _ocio_script _ocio_root
    return 1
fi
unset _ocio_script
"""
if not text.startswith("#!/bin/sh\n") or text.count("#!/bin/sh\n") != 1:
    sys.exit(f"Unexpected shebang in {path}")
text = text.replace("#!/bin/sh\n", header)
for name, subdir in (("DYLD_LIBRARY_PATH", "lib"), ("LD_LIBRARY_PATH", "lib"),
                     ("PATH", "bin"), ("PYTHONPATH", "")):
    old = f'export {name}="{prefix}/{subdir}:${{{name}}}"'
    if text.count(old) != 1:
        sys.exit(f"Expected exactly one {old!r} in {path}")
    # Do not add an empty element (current directory) for an unset variable.
    new = f'export {name}="${{_ocio_root}}/{subdir}${{{name}:+:${name}}}"'
    text = text.replace(old, new)
if prefix in text:
    sys.exit(f"Unexpected remaining install path in {path}")
path.write_text(text + "unset _ocio_root\n")
PY

mkdir -p "${INSTALL_PREFIX}/share/licenses/opencolorio"
cp "${SRC_DIR}/LICENSE" "${INSTALL_PREFIX}/share/licenses/opencolorio/LICENSE"

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OpenColorIO 2.6.0 build complete: ${INSTALL_PREFIX}"
