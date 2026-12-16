#!/usr/bin/env bash
# Fetch and stage official upstream LLVM 23.1.7 Linux x86_64 release tarball (Apache-2.0-with-LLVM-exception)
# verified by pinned SHA-256. Exception to build-from-source per Lazlo's Linux SDK plan.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"
source "$BS_SCRIPT_DIR/build-zlib.sh"
source "$BS_SCRIPT_DIR/build-xz.sh"
source "$BS_SCRIPT_DIR/build-expat.sh"

PKG_ID="lldb-dap"
PKG_VERSION="23.1.7"
PKG_LICENSE="Apache-2.0 WITH LLVM-exception AND Zlib AND MIT AND 0BSD AND Python-2.0 AND LicenseRef-ncurses"
PKG_LINKAGE="tool-process"
DEFAULT_JOBS=1

LLVM_ARCHIVE="LLVM-23.1.7-Linux-X64.tar.xz"
LLVM_URL="https://github.com/llvm/llvm-project/releases/download/llvmorg-23.1.7/LLVM-23.1.7-Linux-X64.tar.xz"
LLVM_SHA256="18d3b71c62d87d2593e10fb8043b2c7484f3467fd2628c0055ff4629bfe48d78"

bs_parse_args "$@"

TERMINAL_FLAGS=(--with-shared --without-normal --without-debug --disable-widec
    --with-termlib --with-versioned-syms --without-cxx-binding --without-ada
    --without-progs --without-manpages --with-default-terminfo-dir=/usr/share/terminfo
    --with-terminfo-dirs=/etc/terminfo:/lib/terminfo:/usr/share/terminfo)
PYTHON_FLAGS=(--enable-shared --without-static-libpython --without-ensurepip
    --with-system-expat --without-readline)
PYTHON_EXTERNALS=(_bz2 _zstd _dbm _gdbm _ctypes _curses _curses_panel _sqlite3
    _ssl _hashlib _uuid _tkinter)
CONFIGURE_FLAGS=(
    "prebuilt=official-llvm-release"
    "archive=${LLVM_ARCHIVE}"
    "extract=tar -xJf --strip-components=1"
    "--- zlib ---" "${ZLIB_FLAGS[@]}"
    "--- xz ---" "${XZ_FLAGS[@]}"
    "--- expat ---" "${EXPAT_FLAGS[@]}"
    "--- ncurses ---" "${TERMINAL_FLAGS[@]}"
    "--- Python ---" MODULE_BUILDTYPE=static "${PYTHON_FLAGS[@]}" "exclude=${PYTHON_EXTERNALS[*]}"
)

bs_require_bootstrap
bs_require_cmd gcc build-essential
bs_require_cmd g++ build-essential
bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd make build-essential
bs_require_cmd pkg-config pkg-config
bs_require_cmd tar tar
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_require_cmd sha256sum coreutils
bs_require_cmd python3 python3

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory

# Note: LLVM-23.1.7-Linux-X64.tar.xz is ~2.01 GB. In --check --no-download mode,
# verify if cached or report uncached without downloading 2 GB automatically.
if [[ "$BS_CHECK_ONLY" -eq 1 && "$BS_NO_DOWNLOAD" -eq 1 && ! -f "${BROADSWORD_SDK_CACHE}/${LLVM_ARCHIVE}" ]]; then
    bs_log "Source not yet cached (--no-download): ${LLVM_ARCHIVE}"
    bs_log "  pinned URL:    ${LLVM_URL}"
    bs_log "  pinned SHA256: ${LLVM_SHA256}"
else
    bs_fetch_source "$LLVM_ARCHIVE" "$LLVM_URL" "$LLVM_SHA256"
fi
bs_fetch_zlib
bs_fetch_xz
bs_fetch_expat
# Upstream release tags v6_6 (ncurses) and v3.14.11 (CPython).
bs_fetch_source ncurses-6.6.tar.gz https://invisible-mirror.net/archives/ncurses/ncurses-6.6.tar.gz \
    355b4cbbed880b0381a04c46617b7656e362585d52e9cf84a67e2009b749ff11
bs_fetch_source Python-3.14.11.tar.xz https://www.python.org/ftp/python/3.14.11/Python-3.14.11.tar.xz \
    700b6544c39dab58dcde2d9358e77a3408995aa1bf9fa6eb51105432fe4e6335
bs_print_plan

if [[ "$BS_CHECK_ONLY" -eq 1 ]]; then
    if [[ "$preflight_ok" -ne 1 ]]; then
        bs_die "Preflight check failed due to missing system packages."
    fi
    bs_log "Preflight check PASSED."
    exit 0
fi

[[ "$preflight_ok" -eq 1 ]] || bs_die "Install missing system packages before fetching."
# LLVM needs the narrow ncurses ABI with separate tinfo and NCURSES6 symbols.
# Use the host's terminal database, never install over it.
bs_build_terminal() (
    cd "$BUILD_ROOT"
    tar -xf "$BROADSWORD_SDK_CACHE/ncurses-6.6.tar.gz"
    cd ncurses-6.6
    bs_check_memory
    CFLAGS="$BS_AUTOCONF_CFLAGS" ./configure "${TERMINAL_FLAGS[@]}"
    LD_RUN_PATH='$ORIGIN' make -j"$JOBS" libs
    for lib in ncurses tinfo form panel; do
        cp -L "lib/lib$lib.so.6" "$STAGE_TMP/lib/"
    done
    install -Dm644 COPYING "$STAGE_TMP/share/licenses/ncurses.txt"
)

# The host's libpython has its own system zlib and expat dependencies.
# Give LLDB an embedded interpreter with matching 3.14 ABI. Keep the
# standard library beside it so discovery also works after moving LLVM.
bs_build_lldb_python() (
    cd "$BUILD_ROOT"
    tar -xf "$BROADSWORD_SDK_CACHE/Python-3.14.11.tar.xz"
    cd Python-3.14.11
    bs_check_memory
    export CPPFLAGS="-I$deps/include" LDFLAGS="-L$deps/lib"
    export PKG_CONFIG_PATH="$deps/lib/pkgconfig:$PKG_CONFIG_PATH"
    # Omit optional extensions that would introduce other host libraries.
    printf '*disabled*\n%s\n' "${PYTHON_EXTERNALS[*]}" > Modules/Setup.local
    MODULE_BUILDTYPE=static ./configure "${PYTHON_FLAGS[@]}"
    # Static here refers to Python modules within the shared interpreter.
    # Their external dependencies remain shared, including all three pins.
    LD_RUN_PATH='$ORIGIN' LD_LIBRARY_PATH="$deps/lib" make -j"$JOBS" pybuilddir.txt
    cp libpython3.14.so.1.0 "$STAGE_TMP/lib/"
    # A stdlib zip keeps Python bytecode caches out of the SDK inventory.
    mkdir -p "$STAGE_TMP/lib/python3.14/lib-dynload"
    python3 -I -B - "$STAGE_TMP/lib/python314.zip" \
        "$BUILD_ROOT" "$NEUTRAL_BUILD_ROOT" \
        "$BROADSWORD_SDK_BUILD" "$BS_NEUTRAL_BUILD_ROOT" \
        "$BS_TOOLS" "$BS_NEUTRAL_TOOLS" \
        "$BROADSWORD_SDK_PREFIX" "$BS_NEUTRAL_SDK_PREFIX" <<'PYZIP'
import os
from pathlib import Path
import sys
from zipfile import ZipFile

zip_path = sys.argv[1]
raw_pairs = list(zip(sys.argv[2::2], sys.argv[3::2]))
maps = []
for src, dst in raw_pairs:
    src = src.rstrip("/")
    dst = dst.rstrip("/")
    if src and dst and src != dst:
        maps.append((src, dst))
        real_src = os.path.realpath(src).rstrip("/")
        if real_src and real_src != src and real_src != dst:
            maps.append((real_src, dst))
maps.sort(key=lambda pair: len(pair[0]), reverse=True)

with ZipFile(zip_path, "w") as archive:
    for path in sorted(Path("Lib").rglob("*.py")):
        rel = path.relative_to("Lib")
        if rel.parts[0] not in ("test", "site-packages", "ensurepip"):
            archive.write(path, rel)
    for path in Path(Path("pybuilddir.txt").read_text().strip()).glob("_sysconfigdata_*.py"):
        text = path.read_text(encoding="utf-8")
        for src, dst in maps:
            text = text.replace(src, dst)
        for src, _ in maps:
            if src in text:
                sys.exit(f"Unexpected host path {src!r} remaining in {path.name}")
        archive.writestr(path.name, text)
PYZIP
    install -Dm644 LICENSE "$STAGE_TMP/share/licenses/Python.txt"
    install -Dm644 Doc/license.rst "$STAGE_TMP/share/licenses/Python-components.rst"
)

bs_acquire_build_lock
if bs_should_skip_existing; then
    exit 0
fi

STARTED_AT="$(bs_utc_now)"
mkdir -p "$(dirname "$INSTALL_PREFIX")" "$BUILD_ROOT"
BUILD_ROOT="$(mktemp -d "$BUILD_ROOT/build.XXXXXXXX")"
bs_init_prefix_maps
STAGE_TMP="$(mktemp -d "${INSTALL_PREFIX}.staging.XXXXXXXX")"
trap 'rm -rf -- "$STAGE_TMP" "$BUILD_ROOT"' EXIT

bs_log "Extracting ${LLVM_ARCHIVE} into ${STAGE_TMP}..."
bs_check_memory
tar -xJf "${BROADSWORD_SDK_CACHE}/${LLVM_ARCHIVE}" -C "$STAGE_TMP" --strip-components=1

for req_bin in bin/lldb-dap bin/lldb bin/lldb-server bin/clang++ bin/ld.lld; do
    if [[ ! -x "${STAGE_TMP}/${req_bin}" ]]; then
        bs_die "Expected executable missing from extracted LLVM release: ${req_bin}"
    fi
done

# Stage only SONAMEs and notices. LLVM's development headers stay pristine.
deps="$BUILD_ROOT/deps"
bs_build_zlib "$deps"
bs_build_xz "$deps"
bs_build_expat "$deps"
cp -L "$deps"/lib/{libz.so.1,liblzma.so.5,libexpat.so.1} "$STAGE_TMP/lib/"
cp -a "$deps/share/licenses" "$STAGE_TMP/share/"
bs_build_terminal
bs_build_lldb_python

# The LLVM release includes a Python module with an upstream build path
# and a libc++ runtime without a search path for its bundled ABI library.
# bs_fix_rpaths runs ldd on all dynamic dependencies and dies on any miss.
bs_fix_rpaths "$STAGE_TMP"
INSTALL_PREFIX="$STAGE_TMP" bs_write_receipt "$STARTED_AT" "$(bs_utc_now)" "${CONFIGURE_FLAGS[@]}"

rm -rf -- "$INSTALL_PREFIX"
mv "$STAGE_TMP" "$INSTALL_PREFIX"
rm -rf -- "$BUILD_ROOT"
trap - EXIT
bs_log "LLVM 23.1.7 (lldb-dap) staging complete: ${INSTALL_PREFIX}"
