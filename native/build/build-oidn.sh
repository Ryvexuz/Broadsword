#!/usr/bin/env bash
# Build Intel Open Image Denoise (OIDN) 2.5.1 (Apache-2.0) from pinned upstream source.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"
source "$BS_SCRIPT_DIR/build-zlib.sh"

PKG_ID="oidn"
PKG_VERSION="2.5.1"
PKG_LICENSE="Apache-2.0"
PKG_LINKAGE="dynamic-permissive"
DEFAULT_JOBS=4

OIDN_ARCHIVE="oidn-2.5.1.src.tar.gz"
OIDN_URL="https://github.com/RenderKit/oidn/releases/download/v2.5.1/oidn-2.5.1.src.tar.gz"
OIDN_SHA256="e71fd043a70f1cc80e301d1b90df6c1f536098c4dd94baa612742f6db3369c36"

LLVM_ARCHIVE="LLVM-21.1.8-Linux-X64.tar.xz"
LLVM_URL="https://github.com/llvm/llvm-project/releases/download/llvmorg-21.1.8/$LLVM_ARCHIVE"
LLVM_SHA256="b3b7f2801d15d50736acea3c73982994d025b01c2f035b91ae3b49d1b575732b"

bs_parse_args "$@"
ISPC_ROOT="$BUILD_ROOT/ispc-1.30.0"
LLVM_ROOT="$ISPC_ROOT/llvm"

CONFIGURE_FLAGS=(
    "-G" "Ninja"
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}"
    "-DCMAKE_INSTALL_LIBDIR=lib"
    "-DTBB_DIR=$BS_TOOLS/lib/cmake/TBB"
    "-DOIDN_DEVICE_CPU=ON"
    "-DOIDN_DEVICE_SYCL=OFF"
    "-DOIDN_DEVICE_CUDA=OFF"
    "-DOIDN_DEVICE_HIP=OFF"
    "-DOIDN_DEVICE_METAL=OFF"
    "-DOIDN_APPS=OFF"
    "-DOIDN_ZIP_MODE=ON"
    "-DISPC_EXECUTABLE=$ISPC_ROOT/ispc-build/bin/ispc"
)

bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd make build-essential
bs_require_cmd gcc build-essential
bs_require_cmd g++ build-essential
bs_require_cmd python3 python3
bs_require_cmd tar tar
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_require_header tbb/tbb.h libtbb-dev
bs_require_bootstrap

# Build the pinned generator privately even when ispc is on the host PATH.
fetch_ispc_sources() {
    bs_fetch_source m4-1.4.20.tar.xz https://mirrors.kernel.org/gnu/m4/m4-1.4.20.tar.xz \
        e236ea3a1ccf5f6c270b1c4bb60726f371fa49459a8eaaebc90b216b328daf2b
    bs_fetch_source bison-3.8.2.tar.xz https://mirrors.kernel.org/gnu/bison/bison-3.8.2.tar.xz \
        9bba0214ccf7f1079c5d59210045227bcf619519840ebfa80cd3849cff5a5bf2
    bs_fetch_source flex-2.6.4.tar.gz https://github.com/westes/flex/releases/download/v2.6.4/flex-2.6.4.tar.gz \
        e87aae032bf07c26f85ac0ed3250998c37621d95f8bd748b31f15b33c45ee995
    bs_fetch_source zstd-1.5.7.tar.gz https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz \
        eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3
    bs_fetch_zlib
    bs_fetch_source libxml2-2.13.9.tar.xz https://download.gnome.org/sources/libxml2/2.13/libxml2-2.13.9.tar.xz \
        a2c9ae7b770da34860050c309f903221c67830c86e4a7e760692b803df95143a
    bs_fetch_source "$LLVM_ARCHIVE" "$LLVM_URL" "$LLVM_SHA256"
    bs_fetch_source ispc-1.30.0.tar.gz https://github.com/ispc/ispc/archive/refs/tags/v1.30.0.tar.gz \
        73b30c74fdfc56c3097015476df14d0a4bcb6705d9e286c6d51c1ed578d49e22
}

bootstrap_ispc() (
    mkdir -p "$LLVM_ROOT"
    cd "$ISPC_ROOT"
    local prefix="$ISPC_ROOT/host" llvm_bin="$LLVM_ROOT/bin" archive dir
    # The release includes generated Clang headers and ThinLTO archives.
    # Extract only the development files and tools needed by ISPC.
    local dist="${LLVM_ARCHIVE%.tar.xz}"
    tar -xf "$BROADSWORD_SDK_CACHE/$LLVM_ARCHIVE" -C "$LLVM_ROOT" --strip-components=1 \
        "$dist"/bin/{clang,clang++,clang-21,clang-scan-deps,llvm-config,llvm-as,llvm-ar,llvm-ranlib,ld.lld,lld} \
        "$dist/include" "$dist/lib/clang" --wildcards "$dist/lib/libLLVM*.a" "$dist/lib/libclang*.a"

    # LLD needs libxml2.so.2. Keep its loader path local to the bootstrap.
    bs_build_zlib "$prefix"
    bs_build_runtime libxml2-2.13.9 Copyright libxml2 "$prefix" -DLIBXML2_WITH_PYTHON=OFF \
        -DLIBXML2_WITH_LZMA=OFF -DLIBXML2_WITH_ZLIB=OFF -DLIBXML2_WITH_ICU=OFF
    export LD_LIBRARY_PATH="$prefix/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export PATH="$prefix/bin:$llvm_bin:$PATH"
    for archive in m4-1.4.20.tar.xz bison-3.8.2.tar.xz flex-2.6.4.tar.gz; do
        dir="${archive%.tar.*}"
        bs_check_memory
        tar -xf "$BROADSWORD_SDK_CACHE/$archive"
        # Avoid GCC 15-only gnulib declarations conflicting with glibc macros.
        (cd "$dir" && CC="$llvm_bin/clang" CFLAGS="-O2 -std=gnu17" ./configure --prefix="$prefix")
        (
            cd "$dir"
            make -j"$JOBS"
            make install
        )
    done

    # The release's static LLVMSupport uses zlib and zstd.
    bs_check_memory
    tar -xf "$BROADSWORD_SDK_CACHE/zstd-1.5.7.tar.gz"
    cmake -G Ninja -S zstd-1.5.7/build/cmake -B zstd-build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib -DZSTD_BUILD_PROGRAMS=OFF -DZSTD_BUILD_STATIC=OFF
    cmake --build zstd-build --parallel "$JOBS"
    cmake --install zstd-build

    bs_check_memory
    tar -xf "$BROADSWORD_SDK_CACHE/ispc-1.30.0.tar.gz"
    # The ISPC dispatcher uses a bare x86_64-unknown-unknown triple, so Clang
    # does not discover the Debian multiarch include directory automatically.
    export C_INCLUDE_PATH="/usr/include/$(gcc -print-multiarch)${C_INCLUDE_PATH:+:$C_INCLUDE_PATH}"
    # ISPC unconditionally requests an i686 sysroot too. OIDN is x86_64-only.
    grep -Fq 'builtin_to_cpp(32 linux x86)' ispc-1.30.0/cmake/GenerateBuiltins.cmake ||
        bs_die "ISPC x86 dispatcher rule not found"
    grep -Fq '"x86,32"' ispc-1.30.0/cmake/GenericTargets.cmake ||
        bs_die "ISPC x86 generic target not found"
    local loops
    loops="$(sed -n '/if (X86_ENABLED)/,/# XE targets/p' ispc-1.30.0/cmake/CommonStdlibBuiltins.cmake)"
    [[ "$loops" == *'foreach (bit 32 64)'* ]] || bs_die "ISPC x86 builtins loop not found"
    sed -i '/builtin_to_cpp(32 linux x86)/d' ispc-1.30.0/cmake/GenerateBuiltins.cmake
    sed -i '/"x86,32"/d' ispc-1.30.0/cmake/GenericTargets.cmake
    sed -i '/if (X86_ENABLED)/,/# XE targets/s/foreach (bit 32 64)/foreach (bit 64)/' \
        ispc-1.30.0/cmake/CommonStdlibBuiltins.cmake

    # Use the matching LLD for LLVM bitcode. Avoid reoptimizing the release
    # archives and share ThinLTO objects between ISPC's two links.
    local ldflags="--ld-path=$llvm_bin/ld.lld -Wl,--threads=$JOBS,--thinlto-jobs=$JOBS"
    ldflags+=" -Wl,--lto-O0,--lto-CGO0,--thinlto-cache-dir=$ISPC_ROOT/lto-cache"
    cmake -G Ninja -S ispc-1.30.0 -B ispc-build -DCMAKE_BUILD_TYPE=Release \
        -DLLVM_CONFIG_EXECUTABLE="$llvm_bin/llvm-config" \
        -DCMAKE_C_COMPILER="$llvm_bin/clang" -DCMAKE_CXX_COMPILER="$llvm_bin/clang++" \
        -DCMAKE_AR="$llvm_bin/llvm-ar" -DCMAKE_RANLIB="$llvm_bin/llvm-ranlib" \
        -DCMAKE_C_COMPILER_AR="$llvm_bin/llvm-ar" -DCMAKE_CXX_COMPILER_AR="$llvm_bin/llvm-ar" \
        -DCMAKE_C_COMPILER_RANLIB="$llvm_bin/llvm-ranlib" -DCMAKE_CXX_COMPILER_RANLIB="$llvm_bin/llvm-ranlib" \
        -DCMAKE_C_COMPILER_CLANG_SCAN_DEPS="$llvm_bin/clang-scan-deps" \
        -DCMAKE_CXX_COMPILER_CLANG_SCAN_DEPS="$llvm_bin/clang-scan-deps" \
        -DCMAKE_EXE_LINKER_FLAGS="$ldflags" -DCMAKE_BUILD_RPATH="$prefix/lib" \
        "-DCMAKE_CXX_STANDARD_LIBRARIES=-L$prefix/lib -lzstd -lz" \
        -DISPC_INCLUDE_EXAMPLES=OFF -DISPC_INCLUDE_TESTS=OFF -DISPC_INCLUDE_RT=OFF \
        -DISPC_LIBRARY=OFF -DISPC_LIBRARY_JIT=OFF -DARM_ENABLED=OFF \
        -DISPC_FREEBSD_TARGET=OFF -DISPC_ANDROID_TARGET=OFF
    cmake --build ispc-build --target ispc --parallel "$JOBS"
    "$ISPC_ROOT/ispc-build/bin/ispc" --version
)

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$OIDN_ARCHIVE" "$OIDN_URL" "$OIDN_SHA256"
fetch_ispc_sources
bs_fetch_tbb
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

bootstrap_ispc
export PATH="$ISPC_ROOT/ispc-build/bin:$LLVM_ROOT/bin:$PATH"
bs_check_memory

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
bs_bundle_tbb
bs_fix_rpaths "$INSTALL_PREFIX"

mkdir -p "${INSTALL_PREFIX}/doc"
cp "${SRC_DIR}/LICENSE.txt" "${INSTALL_PREFIX}/doc/LICENSE.txt"
if [[ -f "${SRC_DIR}/third-party-programs.txt" ]]; then
    cp "${SRC_DIR}/third-party-programs.txt" "${INSTALL_PREFIX}/doc/third-party-programs.txt"
fi

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "OIDN 2.5.1 build complete: ${INSTALL_PREFIX}"
