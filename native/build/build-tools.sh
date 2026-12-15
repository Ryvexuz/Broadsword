#!/usr/bin/env bash
# Bootstrap the Linux SDK toolchain using only Make, CMake and host compilers.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

PKG_ID=tools
PKG_VERSION=1
PKG_LICENSE="BSD-2-Clause AND Apache-2.0"
PKG_LINKAGE="executables and shared oneTBB"
DEFAULT_JOBS=4
bs_parse_args "$@"
INSTALL_PREFIX="$BS_TOOLS"

nasm_flags=("--prefix=$INSTALL_PREFIX")
cmake_flags=(-DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$INSTALL_PREFIX" -DCMAKE_INSTALL_LIBDIR=lib)
ninja_flags=(-G "Unix Makefiles" "${cmake_flags[@]}" -DBUILD_TESTING=OFF)
tbb_flags=(-G Ninja "${cmake_flags[@]}" -DTBB_TEST=OFF -DTBB_STRICT=OFF '-DCMAKE_INSTALL_RPATH=$ORIGIN')
CONFIGURE_FLAGS=(nasm "${nasm_flags[@]}" ninja "${ninja_flags[@]}" oneTBB "${tbb_flags[@]}")

bs_require_cmd cmake cmake
bs_require_cmd gcc build-essential
bs_require_cmd g++ build-essential
bs_require_cmd make build-essential
bs_require_cmd perl perl
bs_require_cmd python3 python3
bs_require_cmd tar tar
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_check_preflight_deps
bs_check_memory
bs_fetch_source nasm-2.16.03.tar.xz https://www.nasm.us/pub/nasm/releasebuilds/2.16.03/nasm-2.16.03.tar.xz \
    1412a1c760bbd05db026b6c0d1657affd6631cd0a63cddb6f73cc6d4aa616148
bs_fetch_source ninja-1.13.1.tar.gz https://github.com/ninja-build/ninja/archive/refs/tags/v1.13.1.tar.gz \
    f0055ad0369bf2e372955ba55128d000cfcc21777057806015b45e4accbebf23
bs_fetch_source oneTBB-2022.3.0.tar.gz https://github.com/uxlfoundation/oneTBB/archive/refs/tags/v2022.3.0.tar.gz \
    01598a46c1162c27253a0de0236f520fd8ee8166e9ebb84a4243574f88e6e50a
bs_print_plan
if (( BS_CHECK_ONLY )); then
    bs_log "Preflight check PASSED."
    exit 0
fi
bs_acquire_build_lock
if bs_should_skip_existing; then
    exit 0
fi

STARTED_AT="$(bs_utc_now)"
mkdir -p "$BUILD_ROOT" "$INSTALL_PREFIX/share/licenses"
cd "$BUILD_ROOT"
tar -xf "$BROADSWORD_SDK_CACHE/nasm-2.16.03.tar.xz"
tar -xf "$BROADSWORD_SDK_CACHE/ninja-1.13.1.tar.gz"
tar -xf "$BROADSWORD_SDK_CACHE/oneTBB-2022.3.0.tar.gz"
(
    cd nasm-2.16.03
    ./configure "${nasm_flags[@]}"
    bs_check_memory
    make -j"$JOBS"
    make install
)
bs_check_memory
cmake -S ninja-1.13.1 -B ninja-build "${ninja_flags[@]}"
cmake --build ninja-build --parallel "$JOBS"
cmake --install ninja-build
bs_check_memory
cmake -S oneTBB-2022.3.0 -B tbb-build "${tbb_flags[@]}"
cmake --build tbb-build --parallel "$JOBS"
cmake --install tbb-build
cp nasm-2.16.03/LICENSE "$INSTALL_PREFIX/share/licenses/nasm.txt"
cp ninja-1.13.1/COPYING "$INSTALL_PREFIX/share/licenses/ninja.txt"
cp oneTBB-2022.3.0/LICENSE.txt "$INSTALL_PREFIX/share/licenses/oneTBB.txt"
"$INSTALL_PREFIX/bin/nasm" -v
"$INSTALL_PREFIX/bin/ninja" --version
test -f "$INSTALL_PREFIX/lib/libtbb.so"
bs_write_receipt "$STARTED_AT" "$(bs_utc_now)" "${CONFIGURE_FLAGS[@]}"
