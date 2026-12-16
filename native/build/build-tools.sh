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
NEUTRAL_INSTALL_PREFIX="$BS_NEUTRAL_TOOLS"
if (( ! BS_VERIFY_IDENTITY )); then
    bs_init_prefix_maps
fi

nasm_flags=("--prefix=$INSTALL_PREFIX")
cmake_flags=(-DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$INSTALL_PREFIX" -DCMAKE_INSTALL_LIBDIR=lib)
ninja_flags=(-G "Unix Makefiles" '-DCMAKE_INSTALL_RPATH=$ORIGIN/../lib' "${cmake_flags[@]}" -DBUILD_TESTING=OFF)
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
bs_require_cmd bzip2 bzip2
bs_require_cmd curl curl
bs_check_preflight_deps
bs_check_memory
bs_fetch_source nasm-2.16.03.tar.xz https://www.nasm.us/pub/nasm/releasebuilds/2.16.03/nasm-2.16.03.tar.xz \
    1412a1c760bbd05db026b6c0d1657affd6631cd0a63cddb6f73cc6d4aa616148
bs_fetch_source ninja-1.13.1.tar.gz https://github.com/ninja-build/ninja/archive/refs/tags/v1.13.1.tar.gz \
    f0055ad0369bf2e372955ba55128d000cfcc21777057806015b45e4accbebf23
bs_fetch_tbb
bs_fetch_patchelf
bs_print_plan
if (( BS_CHECK_ONLY )); then
    bs_log "Preflight check PASSED."
    exit 0
fi
bs_acquire_build_lock
if [[ -x "$BS_PATCHELF" ]] && bs_should_skip_existing; then
    exit 0
fi

STARTED_AT="$(bs_utc_now)"
rm -rf -- "$BUILD_ROOT"
mkdir -p "$BUILD_ROOT" "$BS_TOOLS"
# DESTDIR keeps the final prefix in pkg-config metadata. Only publish files
# owned by these three packages, leaving unrelated tool installations alone.
stage="$(mktemp -d "$BS_TOOLS.staging.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
INSTALL_PREFIX="$stage$BS_TOOLS"
mkdir -p "$INSTALL_PREFIX/share/licenses"
cd "$BUILD_ROOT"
bs_build_patchelf
tar -xf "$BROADSWORD_SDK_CACHE/nasm-2.16.03.tar.xz"
tar -xf "$BROADSWORD_SDK_CACHE/ninja-1.13.1.tar.gz"
tar -xf "$BROADSWORD_SDK_CACHE/oneTBB-2022.3.0.tar.gz"
(
    cd nasm-2.16.03
    CFLAGS="$BS_AUTOCONF_CFLAGS" ./configure "${nasm_flags[@]}"
    bs_check_memory
    LD_RUN_PATH='$ORIGIN/../lib' make -j"$JOBS"
    make install DESTDIR="$stage"
)
bs_check_memory
cmake -S ninja-1.13.1 -B ninja-build "${ninja_flags[@]}"
cmake --build ninja-build --parallel "$JOBS"
DESTDIR="$stage" cmake --install ninja-build
export PATH="$INSTALL_PREFIX/bin:$PATH"
bs_check_memory
cmake -S oneTBB-2022.3.0 -B tbb-build "${tbb_flags[@]}"
cmake --build tbb-build --parallel "$JOBS"
DESTDIR="$stage" cmake --install tbb-build
bs_relocate_pkgconfig "$BS_TOOLS" tbb
cp nasm-2.16.03/LICENSE "$INSTALL_PREFIX/share/licenses/nasm.txt"
cp ninja-1.13.1/COPYING "$INSTALL_PREFIX/share/licenses/ninja.txt"
cp oneTBB-2022.3.0/LICENSE.txt "$INSTALL_PREFIX/share/licenses/oneTBB.txt"
"$INSTALL_PREFIX/bin/nasm" -v
"$INSTALL_PREFIX/bin/ninja" --version
test -f "$INSTALL_PREFIX/lib/libtbb.so"
bs_write_receipt "$STARTED_AT" "$(bs_utc_now)" "${CONFIGURE_FLAGS[@]}"

# Restrict replacement to named bootstrap components even if an older
# receipt includes files owned by other tools.
rm -f -- "$BS_TOOLS/build-receipt.json"
rm -rf -- "$BS_TOOLS"/include/{tbb,oneapi/tbb} "$BS_TOOLS"/{lib/cmake,share/doc}/TBB
rm -f -- "$BS_TOOLS"/lib/libtbb{,malloc,malloc_proxy}.so*
for dir in bin include lib share; do
    cp -a "$INSTALL_PREFIX/$dir" "$BS_TOOLS/"
done
mv "$INSTALL_PREFIX/build-receipt.json" "$BS_TOOLS/"
