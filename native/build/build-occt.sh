#!/usr/bin/env bash
# Build Open CASCADE Technology (OCCT) 8.0.2 (LGPL-2.1-only with OCCT exception, no VTK)
# from pinned upstream source. Dynamic shared libraries only per ADR 0003/0005.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"
source "$BS_SCRIPT_DIR/build-zlib.sh"
source "$BS_SCRIPT_DIR/build-expat.sh"

PKG_ID="occt"
PKG_VERSION="8.0.2"
PKG_LICENSE="LGPL-2.1-only WITH OCCT-exception-1.0 AND FTL AND LicenseRef-fontconfig AND Zlib AND MIT"
PKG_LINKAGE="dynamic-lgpl"
DEFAULT_JOBS=2

OCCT_ARCHIVE="OCCT-8.0.2.tar.gz"
OCCT_URL="https://github.com/Open-Cascade-SAS/OCCT/archive/refs/tags/V8_0_2.tar.gz"
OCCT_SHA256="4b3ecaa559cd4f772a8a763668ca692bf79a36b05c41e8871139eb8d4625de9c"
FONTCONFIG_ARCHIVE="fontconfig-2.16.0.tar.xz"
FONTCONFIG_PATCH="fontconfig-2.16.0-sdk.patch"
FONTCONFIG_PATCH_SHA256="3b286b25afd97bfd558f5f30f5fb95ea18dfa3dc80830671c0db95343860a708"
BS_PATCHES+=("$FONTCONFIG_PATCH|$FONTCONFIG_PATCH_SHA256|$FONTCONFIG_ARCHIVE")

bs_parse_args "$@"

# Map both __FILE__ and debug paths in every bundled build. Keep Autoconf's
# usual optimization and debug defaults when supplying flags ourselves.
prefix_maps="-ffile-prefix-map=$BUILD_ROOT=. -ffile-prefix-map=$INSTALL_PREFIX=."
autoconf_cflags="${CFLAGS:--g -O2} $prefix_maps"
autoconf_cxxflags="${CXXFLAGS:--g -O2} $prefix_maps"
export CFLAGS="${CFLAGS:+$CFLAGS }$prefix_maps"
export CXXFLAGS="${CXXFLAGS:+$CXXFLAGS }$prefix_maps"

FT_FLAGS=(-G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$INSTALL_PREFIX"
    -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=ON -DFT_REQUIRE_ZLIB=ON "-DZLIB_ROOT=$INSTALL_PREFIX"
    -DFT_DISABLE_BZIP2=ON -DFT_DISABLE_PNG=ON -DFT_DISABLE_HARFBUZZ=ON -DFT_DISABLE_BROTLI=ON)
FONTCONFIG_FLAGS=("--prefix=$INSTALL_PREFIX" --disable-static --enable-shared
    "--with-expat=$INSTALL_PREFIX" --disable-docs --disable-cache-build --with-default-fonts=/usr/share/fonts)
OCCT_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DBUILD_LIBRARY_TYPE=Shared"
    "-D3RDPARTY_DIR=$INSTALL_PREFIX"
    "-D3RDPARTY_FREETYPE_DIR=$INSTALL_PREFIX"
    "-DBUILD_USE_PCH=ON"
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

FONTCONFIG_DEFAULTS=(sysconfdir=/etc localstatedir=/var datadir=/usr/share)
CONFIGURE_FLAGS=("CFLAGS=$CFLAGS" "CXXFLAGS=$CXXFLAGS" "${OCCT_FLAGS[@]}"
    "--- FreeType ---" "${FT_FLAGS[@]}" "--- fontconfig ---" "${FONTCONFIG_FLAGS[@]}"
    "CFLAGS=$autoconf_cflags" "CXXFLAGS=$autoconf_cxxflags" "${FONTCONFIG_DEFAULTS[@]}")

bs_require_bootstrap
bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd g++ build-essential
bs_require_cmd pkg-config pkg-config
bs_require_cmd tar tar
bs_require_cmd curl curl
bs_require_cmd python3 python3
bs_require_cmd gcc build-essential
bs_require_cmd make build-essential
bs_require_cmd patch patch
bs_require_cmd xz xz-utils
for pair in libX11.so.6:libx11-6 libGL.so.1:libgl1 libEGL.so.1:libegl1; do
    soname="${pair%:*}"
    if [[ ! -f "$(gcc -print-file-name="$soname")" ]]; then
        bs_add_missing "$soname runtime" "${pair#*:}"
    fi
done

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$OCCT_ARCHIVE" "$OCCT_URL" "$OCCT_SHA256"
bs_fetch_source freetype-2.14.2.tar.xz https://download.savannah.gnu.org/releases/freetype/freetype-2.14.2.tar.xz \
    4b62dcab4c920a1a860369933221814362e699e26f55792516d671e6ff55b5e1
bs_fetch_source gperf-3.1.tar.gz https://mirrors.kernel.org/gnu/gperf/gperf-3.1.tar.gz \
    588546b945bba4b70b6a3a616e80b4ab466e3f33024a352fc2198112cdbb3ae2
bs_fetch_source "$FONTCONFIG_ARCHIVE" https://www.freedesktop.org/software/fontconfig/release/fontconfig-2.16.0.tar.xz \
    6a33dc555cc9ba8b10caf7695878ef134eeb36d0af366041f639b1da9b6ed220
bs_verify_sha256 "$BS_SCRIPT_DIR/$FONTCONFIG_PATCH" "$FONTCONFIG_PATCH_SHA256" ||
    bs_die "Unexpected Fontconfig SDK patch"
bs_fetch_source xorgproto-2024.1.tar.xz https://www.x.org/releases/individual/proto/xorgproto-2024.1.tar.xz \
    372225fd40815b8423547f5d890c5debc72e88b91088fbfb13158c20495ccb59
bs_fetch_source libX11-1.8.13.tar.xz https://www.x.org/releases/individual/lib/libX11-1.8.13.tar.xz \
    69606f485c2c07c14ef64f75b7bb326d48587af33795d9ab3e607c0b5f94f11c
bs_fetch_source libglvnd-1.7.0.tar.gz https://github.com/NVIDIA/libglvnd/archive/refs/tags/v1.7.0.tar.gz \
    073e7292788d4d3eeb45ea6c7bdcce9bfdb3b3eef8d7dbd47f2f30dce046ef98
bs_fetch_zlib
CONFIGURE_FLAGS+=("--- zlib ---" "${ZLIB_FLAGS[@]}")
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
bs_build_expat "$INSTALL_PREFIX"

bs_log "Extracting ${OCCT_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${OCCT_ARCHIVE}" -C "$BUILD_ROOT"
SRC_DIR="${BUILD_ROOT}/OCCT-8_0_2"
BUILD_DIR="${BUILD_ROOT}/build"

# Pair upstream public headers with the host's actual X11 and GL dispatch
# libraries. Keep linker names private to the build, outside the SDK.
graphics="$BUILD_ROOT/graphics"
mkdir -p "$graphics/include" "$graphics/lib"
for archive in xorgproto-2024.1.tar.xz libX11-1.8.13.tar.xz libglvnd-1.7.0.tar.gz; do
    tar -xf "$BROADSWORD_SDK_CACHE/$archive" -C "$graphics" --strip-components=1 \
        --wildcards '*/include/*'
done
for soname in libX11.so.6 libGL.so.1 libEGL.so.1; do
    ln -sfn "$(gcc -print-file-name="$soname")" "$graphics/lib/${soname%.*}"
done
export CMAKE_PREFIX_PATH="$graphics:$INSTALL_PREFIX:$CMAKE_PREFIX_PATH"
export CPATH="$graphics/include:$INSTALL_PREFIX/include${CPATH:+:$CPATH}"
export LIBRARY_PATH="$graphics/lib:$INSTALL_PREFIX/lib${LIBRARY_PATH:+:$LIBRARY_PATH}"
export PKG_CONFIG_PATH="$INSTALL_PREFIX/lib/pkgconfig:$PKG_CONFIG_PATH"
(
    cd "$BUILD_ROOT"
    tar -xf "$BROADSWORD_SDK_CACHE/freetype-2.14.2.tar.xz"
    tar -xf "$BROADSWORD_SDK_CACHE/gperf-3.1.tar.gz"
    tar -xf "$BROADSWORD_SDK_CACHE/$FONTCONFIG_ARCHIVE"
    bs_check_memory
    cmake -S freetype-2.14.2 -B ft-build "${FT_FLAGS[@]}"
    cmake --build ft-build --parallel "$JOBS"
    cmake --install ft-build
    export CFLAGS="$autoconf_cflags" CXXFLAGS="$autoconf_cxxflags"
    bs_check_memory
    (
        cd gperf-3.1
        ./configure --prefix="$BUILD_ROOT/host"
        make -j"$JOBS"
        make install
    )
    bs_check_memory
    (
        cd fontconfig-2.16.0
        # Resolve etc/fonts from libfontconfig itself, including for OCCT.
        # Pin the pristine source and require exact context for every hunk.
        bs_verify_sha256 src/fccfg.c ed00d6c1ef8f67e190650bb09047b18b7e7e27f842d9ace6c616dc4ef74bf082 ||
            bs_die "Unexpected Fontconfig 2.16.0 config lookup source"
        # The in-memory recovery config also needs a relative conf.d include.
        bs_verify_sha256 src/fcinit.c 85099057a5b72a3b8dbcb8420954f74b8d9cebb347a8d255e2504e9b0b948e11 ||
            bs_die "Unexpected Fontconfig 2.16.0 fallback configuration source"
        patch --batch --forward --fuzz=0 -p1 < "$BS_SCRIPT_DIR/$FONTCONFIG_PATCH" ||
            bs_die "Fontconfig SDK config lookup patch did not apply"
        export PATH="$BUILD_ROOT/host/bin:$PATH"
        export LD_RUN_PATH='$ORIGIN:$ORIGIN/../lib'
        ./configure "${FONTCONFIG_FLAGS[@]}"
        # Use conventional Linux paths for libfontconfig's compiled fallback.
        # Install with the configured SDK directories, including conf.d links.
        make -j"$JOBS" "${FONTCONFIG_DEFAULTS[@]}"
        make install
    )
    bs_fix_rpaths "$INSTALL_PREFIX"
    mkdir -p "$INSTALL_PREFIX/share/licenses"
    cp freetype-2.14.2/docs/FTL.TXT "$INSTALL_PREFIX/share/licenses/"
    cp fontconfig-2.16.0/COPYING "$INSTALL_PREFIX/share/licenses/fontconfig.txt"
)
bs_check_memory
bs_log "Configuring OCCT 8.0.2 (no VTK, shared LGPL-2.1)..."
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${OCCT_FLAGS[@]}"

bs_log "Building OCCT 8.0.2 with -j${JOBS}..."
bs_check_memory
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

# The shared library and .pc file are sufficient for consumers. The libtool
# archive hardcodes both libdir and Expat's link directory.
rm -- "$INSTALL_PREFIX/lib/libfontconfig.la"

python3 -I -B - "$INSTALL_PREFIX" "$BUILD_ROOT" "$prefix_maps" <<'PY'
from pathlib import Path
import sys

prefix, build, maps = sys.argv[1:]
root = Path(prefix)

for name in ("expat", "fontconfig", "freetype2", "zlib"):
    pc = root / f"lib/pkgconfig/{name}.pc"
    text = pc.read_text()
    if not text.startswith(f"prefix={prefix}\n") or text.count("\nprefix="):
        sys.exit(f"Unexpected prefix in {pc}")
    text = text.replace(f"prefix={prefix}\n", "prefix=${pcfiledir}/../..\n", 1)
    if name == "fontconfig":
        # The SDK config uses per-user caches, with no fixed cache directory.
        for assignment in ("cachedir=${localstatedir}/cache/${PACKAGE}\n", "localstatedir=${prefix}/var\n"):
            if text.count(assignment) != 1:
                sys.exit(f"Unexpected {assignment.split('=')[0]} in {pc}")
            text = text.replace(assignment, "")
    # fontconfig also records absolute -I and -L flags for Expat.
    pc.write_text(text.replace(prefix, "${prefix}"))

fonts = root / "etc/fonts/fonts.conf"
text = fonts.read_text()
cache = f"\t<cachedir>{prefix}/var/cache/fontconfig</cachedir>\n"
if text.count(cache) != 1 or '<cachedir prefix="xdg">fontconfig</cachedir>' not in text:
    sys.exit(f"Unexpected cache directories in {fonts}")
fonts.write_text(text.replace(cache, ""))
readme = fonts.parent / "conf.d/README"
readme.write_text(readme.read_text().replace("/usr/share/fontconfig", "../../../share/fontconfig"))

# OCCT ships both branches of an if(TRUE) in its installed CMake package.
# Keep the installed paths and omit the unreachable build-tree paths and
# private compiler maps from the flags exported to downstream projects.
config = root / "lib/cmake/opencascade/OpenCASCADEConfig.cmake"
text = config.read_text()
start = text.index(f'\nelse()\n  set (OpenCASCADE_INSTALL_PREFIX "{build}/build")')
end = text.index("\nendif()", start)
text = (text[:start] + text[end:]).replace(maps, "")
if prefix in text or build in text:
    sys.exit(f"Unexpected absolute SDK path in {config}")
config.write_text(text)

# OCCT enters its script directory and restores the caller's directory twice.
# Guard the first cd against CDPATH when sourced by relative path, and quote
# both restores to prevent word splitting and glob expansion.
env = root / "bin/env.sh"
text = env.read_text()
enter = 'if [ -d "${aScriptPath}" ]; then cd "$aScriptPath"; fi;'
if text.count(enter) != 1:
    sys.exit(f"Expected one unguarded script-directory cd in {env}")
text = text.replace(enter, 'if [ -d "${aScriptPath}" ]; then CDPATH="" cd -- "$aScriptPath"; fi;')
restore = 'cd ${aCurrentPath}'
if sum(line.strip() == restore for line in text.splitlines()) != 2:
    sys.exit(f"Expected two unquoted directory restores in {env}")
text = text.replace(restore, 'cd "${aCurrentPath}"')

# FreeType is relative to THIRDPARTY_DIR. Change only the default so
# callers can still override either root.
default = f'  export THIRDPARTY_DIR="{prefix}"\n'
if text.count(default) != 1:
    sys.exit(f"Expected OCCT THIRDPARTY_DIR default not found in {env}")
env.write_text(text.replace(default, '  export THIRDPARTY_DIR="${CASROOT}"\n'))
PY

if grep -Fn -- "$INSTALL_PREFIX" "$INSTALL_PREFIX"/bin/*.sh; then
    bs_die "OCCT shell scripts still contain the install prefix"
else
    [[ $? -eq 1 ]] || bs_die "Could not check OCCT shell scripts for the install prefix"
fi

mkdir -p "${INSTALL_PREFIX}/share/doc/opencascade"
cp "${SRC_DIR}/LICENSE_LGPL_21.txt" "${INSTALL_PREFIX}/share/doc/opencascade/LICENSE_LGPL_21.txt"
cp "${SRC_DIR}/OCCT_LGPL_EXCEPTION.txt" "${INSTALL_PREFIX}/share/doc/opencascade/OCCT_LGPL_EXCEPTION.txt"

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OCCT 8.0.2 build complete: ${INSTALL_PREFIX}"
