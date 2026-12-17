#!/usr/bin/env bash
# Build Khronos Vulkan Validation Layers (VkLayer_khronos_validation) 1.4.341.0
# and all Khronos / WSI-header build dependencies from pinned upstream source.
# Installs into $BROADSWORD_SDK_PREFIX/tools/vkval/root with the usr/ layout
# expected by scripts/chores/nvidia.py and a relocation-safe relative library_path.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"
source "$BS_SCRIPT_DIR/build-expat.sh"

PKG_ID="vkval"
PKG_VERSION="1.4.341.0"
PKG_LICENSE="Apache-2.0 AND MIT"
PKG_LINKAGE="dynamic-permissive"
DEFAULT_JOBS=4

VVL_TAG="vulkan-sdk-1.4.341.0"
VVL_ARCHIVE="Vulkan-ValidationLayers-${PKG_VERSION}.tar.gz"
VVL_URL="https://github.com/KhronosGroup/Vulkan-ValidationLayers/archive/refs/tags/${VVL_TAG}.tar.gz"
VVL_SHA256="7f521490495e43561f70fe8b6317fd5cc13d4083413f1abf891f50cbabe12238"

VH_ARCHIVE="Vulkan-Headers-${PKG_VERSION}.tar.gz"
VH_URL="https://github.com/KhronosGroup/Vulkan-Headers/archive/refs/tags/${VVL_TAG}.tar.gz"
VH_SHA256="d73bc5036b6556b741f6985ff600ca720308c5f2850e4a43ceb498bd3de069e7"

VUL_ARCHIVE="Vulkan-Utility-Libraries-${PKG_VERSION}.tar.gz"
VUL_URL="https://github.com/KhronosGroup/Vulkan-Utility-Libraries/archive/refs/tags/${VVL_TAG}.tar.gz"
VUL_SHA256="4438cd451b51b5cd13de924bd9d5015c35a06a69e4423452edf79bad646f0469"

SH_ARCHIVE="SPIRV-Headers-${PKG_VERSION}.tar.gz"
SH_URL="https://github.com/KhronosGroup/SPIRV-Headers/archive/refs/tags/${VVL_TAG}.tar.gz"
SH_SHA256="cab0a654c4917e16367483296b44cdb1d614e3120c721beafcd37e3a8580486c"

ST_ARCHIVE="SPIRV-Tools-${PKG_VERSION}.tar.gz"
ST_URL="https://github.com/KhronosGroup/SPIRV-Tools/archive/refs/tags/${VVL_TAG}.tar.gz"
ST_SHA256="15bfb678138cdf9cd1480dfb952547bbb66b763a735b6d5582578572f5c2e6f9"

bs_parse_args "$@"
INSTALL_PREFIX="${BS_TOOLS}/vkval/root"
NEUTRAL_INSTALL_PREFIX="${BS_NEUTRAL_TOOLS}/vkval/root"
bs_init_prefix_maps

DEPS_PREFIX="${BUILD_ROOT}/deps"

VH_FLAGS=(
    -G Ninja
    -DCMAKE_BUILD_TYPE=Release
    "-DCMAKE_INSTALL_PREFIX=${DEPS_PREFIX}"
    -DVULKAN_HEADERS_ENABLE_TESTS=OFF
    -DVULKAN_HEADERS_ENABLE_INSTALL=ON
)
VUL_FLAGS=(
    -G Ninja
    -DCMAKE_BUILD_TYPE=Release
    "-DCMAKE_INSTALL_PREFIX=${DEPS_PREFIX}"
    -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON
    -DBUILD_TESTS=OFF
    "-DVULKAN_HEADERS_INSTALL_DIR=${DEPS_PREFIX}"
)
SH_FLAGS=(
    -G Ninja
    -DCMAKE_BUILD_TYPE=Release
    "-DCMAKE_INSTALL_PREFIX=${DEPS_PREFIX}"
    -DSPIRV_HEADERS_ENABLE_TESTS=OFF
    -DSPIRV_HEADERS_ENABLE_INSTALL=ON
)
ST_FLAGS=(
    -G Ninja
    -DCMAKE_BUILD_TYPE=Release
    "-DCMAKE_INSTALL_PREFIX=${DEPS_PREFIX}"
    -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON
    -DBUILD_SHARED_LIBS=OFF
    -DSPIRV_WERROR=OFF
    -DSPIRV_SKIP_TESTS=ON
    -DSPIRV_SKIP_EXECUTABLES=ON
    "-DSPIRV-Headers_SOURCE_DIR=${BUILD_ROOT}/SPIRV-Headers-${VVL_TAG}"
)
VVL_FLAGS=(
    -G Ninja
    -DCMAKE_BUILD_TYPE=Release
    "-DCMAKE_INSTALL_PREFIX=${INSTALL_PREFIX}/usr"
    -DCMAKE_INSTALL_LIBDIR=lib/x86_64-linux-gnu
    -DCMAKE_INSTALL_DATAROOTDIR=share
    '-DCMAKE_INSTALL_RPATH=$ORIGIN'
    -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON
    -DBUILD_TESTS=OFF
    -DBUILD_WERROR=OFF
    -DVVL_CODEGEN=OFF
    -DUSE_CUSTOM_HASH_MAP=ON
    -DBUILD_WSI_XCB_SUPPORT=ON
    -DBUILD_WSI_XLIB_SUPPORT=ON
    -DBUILD_WSI_XLIB_XRANDR_SUPPORT=ON
    -DBUILD_WSI_WAYLAND_SUPPORT=ON
    "-DVULKAN_HEADERS_INSTALL_DIR=${DEPS_PREFIX}"
    "-DVULKAN_UTILITY_LIBRARIES_INSTALL_DIR=${DEPS_PREFIX}"
    "-DSPIRV_HEADERS_INSTALL_DIR=${DEPS_PREFIX}"
    "-DSPIRV_TOOLS_INSTALL_DIR=${DEPS_PREFIX}"
)

CONFIGURE_FLAGS=(
    "CFLAGS=$CFLAGS"
    "CXXFLAGS=$CXXFLAGS"
    "${VVL_FLAGS[@]}"
    "--- Vulkan-Headers ---" "${VH_FLAGS[@]}"
    "--- Vulkan-Utility-Libraries ---" "${VUL_FLAGS[@]}"
    "--- SPIRV-Headers ---" "${SH_FLAGS[@]}"
    "--- SPIRV-Tools ---" "${ST_FLAGS[@]}"
    "--- scanner expat ---" "${EXPAT_FLAGS[@]}"
)

bs_require_bootstrap
for tool in cmake gcc g++ pkg-config tar xz python3 curl; do
    bs_require_cmd "$tool" "$tool"
done
bs_require_cmd ninja ninja-build

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory

bs_fetch_source "$VVL_ARCHIVE" "$VVL_URL" "$VVL_SHA256"
bs_fetch_source "$VH_ARCHIVE" "$VH_URL" "$VH_SHA256"
bs_fetch_source "$VUL_ARCHIVE" "$VUL_URL" "$VUL_SHA256"
bs_fetch_source "$SH_ARCHIVE" "$SH_URL" "$SH_SHA256"
bs_fetch_source "$ST_ARCHIVE" "$ST_URL" "$ST_SHA256"

# Compile-time WSI ABI headers only (matches build-sdl3.sh). None of these
# libraries are linked into libVkLayer_khronos_validation.so.
bs_fetch_expat
bs_fetch_source wayland-1.23.1.tar.xz \
    https://gitlab.freedesktop.org/wayland/wayland/-/releases/1.23.1/downloads/wayland-1.23.1.tar.xz \
    864fb2a8399e2d0ec39d56e9d9b753c093775beadc6022ce81f441929a81e5ed
bs_fetch_source libxcb-1.17.0.tar.xz \
    https://xorg.freedesktop.org/archive/individual/xcb/libxcb-1.17.0.tar.xz \
    599ebf9996710fea71622e6e184f3a8ad5b43d0e5fa8c4e407123c88a59a6d55
bs_fetch_source xcb-proto-1.17.0.tar.xz \
    https://xorg.freedesktop.org/archive/individual/xcb/xcb-proto-1.17.0.tar.xz \
    2c1bacd2110f4799f74de6ebb714b94cf6f80fb112316b1219480fd22562148c
wsi_headers=()
fetch_wsi_headers() {
    bs_fetch_source "$@"
    wsi_headers+=("$1")
}
fetch_wsi_headers xorgproto-2024.1.tar.xz \
    https://www.x.org/releases/individual/proto/xorgproto-2024.1.tar.xz \
    372225fd40815b8423547f5d890c5debc72e88b91088fbfb13158c20495ccb59
fetch_wsi_headers libX11-1.8.13.tar.xz \
    https://www.x.org/releases/individual/lib/libX11-1.8.13.tar.xz \
    69606f485c2c07c14ef64f75b7bb326d48587af33795d9ab3e607c0b5f94f11c
fetch_wsi_headers libXrandr-1.5.4.tar.xz \
    https://www.x.org/releases/individual/lib/libXrandr-1.5.4.tar.xz \
    1ad5b065375f4a85915aa60611cc6407c060492a214d7f9daf214be752c3b4d3
fetch_wsi_headers libXrender-0.9.12.tar.xz \
    https://www.x.org/releases/individual/lib/libXrender-0.9.12.tar.xz \
    b832128da48b39c8d608224481743403ad1691bf4e554e4be9c174df171d1b97

bs_print_plan
if (( BS_CHECK_ONLY )); then
    [[ "$preflight_ok" -eq 1 ]] || bs_die "Preflight check failed due to missing system packages."
    bs_log "Preflight check PASSED."
    exit 0
fi

[[ "$preflight_ok" -eq 1 ]] || bs_die "Install missing system packages before building."
bs_acquire_build_lock
if bs_should_skip_existing; then
    exit 0
fi

STARTED_AT="$(bs_utc_now)"
rm -rf -- "$BUILD_ROOT"
mkdir -p "$BUILD_ROOT" "$DEPS_PREFIX/bin" "$DEPS_PREFIX/include" "$DEPS_PREFIX/lib/pkgconfig"

FINAL_INSTALL_PREFIX="$INSTALL_PREFIX"
mkdir -p "$(dirname "$FINAL_INSTALL_PREFIX")"
STAGE_DIR="$(mktemp -d "$(dirname "$FINAL_INSTALL_PREFIX")/root.staging.XXXXXXXX")"
trap 'rm -rf -- "$STAGE_DIR"' EXIT
STAGED_ROOT="${STAGE_DIR}${FINAL_INSTALL_PREFIX}"

cd "$BUILD_ROOT"

bs_log "Preparing pinned WSI compile-time headers (Xlib, Xrandr, XCB, Wayland)..."
bs_build_expat "$DEPS_PREFIX"
for file in "${wsi_headers[@]}"; do
    tar -xf "$BROADSWORD_SDK_CACHE/$file" -C "$DEPS_PREFIX" --strip-components=1 --wildcards '*/include/*'
done
sed -e 's/^#undef XTHREADS$/#define XTHREADS 1/' \
    -e 's/^#undef XUSE_MTSAFE_API$/#define XUSE_MTSAFE_API 1/' \
    "$DEPS_PREFIX/include/X11/XlibConf.h.in" > "$DEPS_PREFIX/include/X11/XlibConf.h"

tar -xf "$BROADSWORD_SDK_CACHE/libxcb-1.17.0.tar.xz"
tar -xf "$BROADSWORD_SDK_CACHE/xcb-proto-1.17.0.tar.xz"
(
    cd libxcb-1.17.0/src
    python3 -I -B c_client.py -c libxcb -l X11 -s 3 -p "$BUILD_ROOT/xcb-proto-1.17.0" \
        "$BUILD_ROOT/xcb-proto-1.17.0/src/xproto.xml"
    mkdir -p "$DEPS_PREFIX/include/xcb"
    cp xcb.h xcbext.h xproto.h "$DEPS_PREFIX/include/xcb/"
)

tar -xf "$BROADSWORD_SDK_CACHE/wayland-1.23.1.tar.xz"
(
    cd wayland-1.23.1
    cp src/wayland-{client,client-core,util}.h "$DEPS_PREFIX/include/"
    sed -e 's/@WAYLAND_VERSION_MAJOR@/1/' -e 's/@WAYLAND_VERSION_MINOR@/23/' \
        -e 's/@WAYLAND_VERSION_MICRO@/1/' -e 's/@WAYLAND_VERSION@/1.23.1/' \
        src/wayland-version.h.in > "$DEPS_PREFIX/include/wayland-version.h"
    gcc -O2 -DHAVE_STRNDUP -I"$DEPS_PREFIX/include" src/scanner.c src/wayland-util.c \
        -L"$DEPS_PREFIX/lib" '-Wl,-rpath,$ORIGIN/../lib' -lexpat -o "$DEPS_PREFIX/bin/wayland-scanner"
    "$DEPS_PREFIX/bin/wayland-scanner" client-header protocol/wayland.xml \
        "$DEPS_PREFIX/include/wayland-client-protocol.h"
)

for spec in xcb:1.17.0 x11:1.8.13 xrandr:1.5.4 wayland-client:1.23.1; do
    name="${spec%:*}"
    cat > "$DEPS_PREFIX/lib/pkgconfig/${name}.pc" <<PC
Name: ${name}
Description: ${name} compile-time ABI headers
Version: ${spec#*:}
Cflags: -I${DEPS_PREFIX}/include
PC
done

bs_log "Building Vulkan-Headers ${PKG_VERSION}..."
bs_check_memory
tar -xzf "${BROADSWORD_SDK_CACHE}/${VH_ARCHIVE}"
cmake -S "Vulkan-Headers-${VVL_TAG}" -B vh-build "${VH_FLAGS[@]}"
cmake --build vh-build --parallel "$JOBS"
cmake --install vh-build

bs_log "Building Vulkan-Utility-Libraries ${PKG_VERSION}..."
bs_check_memory
tar -xzf "${BROADSWORD_SDK_CACHE}/${VUL_ARCHIVE}"
cmake -S "Vulkan-Utility-Libraries-${VVL_TAG}" -B vul-build "${VUL_FLAGS[@]}"
cmake --build vul-build --parallel "$JOBS"
cmake --install vul-build

bs_log "Building SPIRV-Headers ${PKG_VERSION}..."
bs_check_memory
tar -xzf "${BROADSWORD_SDK_CACHE}/${SH_ARCHIVE}"
cmake -S "SPIRV-Headers-${VVL_TAG}" -B sh-build "${SH_FLAGS[@]}"
cmake --build sh-build --parallel "$JOBS"
cmake --install sh-build

bs_log "Building SPIRV-Tools ${PKG_VERSION}..."
bs_check_memory
tar -xzf "${BROADSWORD_SDK_CACHE}/${ST_ARCHIVE}"
cmake -S "SPIRV-Tools-${VVL_TAG}" -B st-build "${ST_FLAGS[@]}"
cmake --build st-build --parallel "$JOBS"
cmake --install st-build

bs_log "Building Vulkan-ValidationLayers ${PKG_VERSION} with -j${JOBS}..."
bs_check_memory
tar -xzf "${BROADSWORD_SDK_CACHE}/${VVL_ARCHIVE}"
# Restrict pkg-config strictly to our pinned WSI headers so host -dev packages
# cannot leak into the build.
PKG_CONFIG_LIBDIR="${DEPS_PREFIX}/lib/pkgconfig" \
PKG_CONFIG_PATH="" \
CPATH="${DEPS_PREFIX}/include${CPATH:+:$CPATH}" \
    cmake -S "Vulkan-ValidationLayers-${VVL_TAG}" -B vvl-build "${VVL_FLAGS[@]}"

bs_check_memory
CPATH="${DEPS_PREFIX}/include${CPATH:+:$CPATH}" \
    cmake --build vvl-build --parallel "$JOBS"

DESTDIR="$STAGE_DIR" cmake --install vvl-build

# Rewrite library_path to be relative to explicit_layer.d/ so the layer loads
# cleanly after relocation even without LD_LIBRARY_PATH, while remaining
# compatible with scripts/chores/nvidia.py.
python3 -I -B - "${STAGED_ROOT}/usr/share/vulkan/explicit_layer.d/VkLayer_khronos_validation.json" <<'PY'
import json
from pathlib import Path
import sys

manifest_path = Path(sys.argv[1])
data = json.loads(manifest_path.read_text(encoding="utf-8"))
expected_rel = "../../../lib/x86_64-linux-gnu/libVkLayer_khronos_validation.so"
if data.get("layer", {}).get("name") != "VK_LAYER_KHRONOS_validation":
    raise SystemExit(f"Unexpected layer manifest name: {data.get('layer', {}).get('name')!r}")
data["layer"]["library_path"] = expected_rel
manifest_path.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
PY

mkdir -p "${STAGED_ROOT}/share/licenses"
cp "Vulkan-ValidationLayers-${VVL_TAG}/LICENSE.txt" "${STAGED_ROOT}/share/licenses/Vulkan-ValidationLayers.txt"
cp "Vulkan-Headers-${VVL_TAG}/LICENSE.md" "${STAGED_ROOT}/share/licenses/Vulkan-Headers.md"
cp "Vulkan-Utility-Libraries-${VVL_TAG}/LICENSE.md" "${STAGED_ROOT}/share/licenses/Vulkan-Utility-Libraries.md"
cp "SPIRV-Headers-${VVL_TAG}/LICENSE" "${STAGED_ROOT}/share/licenses/SPIRV-Headers.txt"
cp "SPIRV-Tools-${VVL_TAG}/LICENSE" "${STAGED_ROOT}/share/licenses/SPIRV-Tools.txt"

INSTALL_PREFIX="$STAGED_ROOT"
bs_fix_rpaths "$INSTALL_PREFIX"
bs_write_receipt "$STARTED_AT" "$(bs_utc_now)" "${CONFIGURE_FLAGS[@]}"

rm -rf -- "$FINAL_INSTALL_PREFIX"
mv -- "$STAGED_ROOT" "$FINAL_INSTALL_PREFIX"
bs_log "Installed ${PKG_ID} ${PKG_VERSION} to ${FINAL_INSTALL_PREFIX}"
