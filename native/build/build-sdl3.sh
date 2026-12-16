#!/usr/bin/env bash
# Direct runtime imports on Linux are libc and libm. SDL loads X11, Xext,
# Xcursor, Xi, Xfixes, Xrandr, Wayland client/cursor/EGL and xkbcommon via
# dlopen, along with PipeWire, PulseAudio, ALSA and the selected graphics driver.
# Headers, link names and the Wayland protocol generator are private build inputs.
set -euo pipefail
source "$(dirname "$0")/common.sh"
source "$BS_SCRIPT_DIR/build-expat.sh"

PKG_ID=sdl3
PKG_VERSION=3.4.22
PKG_LICENSE=Zlib
PKG_LINKAGE=dynamic
bs_parse_args "$@"

SDL_FLAGS=(-G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$INSTALL_PREFIX"
    -DCMAKE_INSTALL_LIBDIR=lib '-DCMAKE_INSTALL_RPATH=$ORIGIN'
    -DSDL_RELOCATABLE=ON -DSDL_RPATH=OFF
    -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST_LIBRARY=OFF
    -DSDL_X11=ON -DSDL_X11_SHARED=ON -DSDL_X11_XTEST=OFF -DSDL_X11_XSCRNSAVER=OFF
    -DSDL_WAYLAND=ON -DSDL_WAYLAND_SHARED=ON -DSDL_WAYLAND_LIBDECOR=OFF
    -DSDL_KMSDRM=OFF -DSDL_ALSA=ON -DSDL_ALSA_SHARED=ON
    -DSDL_PIPEWIRE=ON -DSDL_PIPEWIRE_SHARED=ON
    -DSDL_PULSEAUDIO=ON -DSDL_PULSEAUDIO_SHARED=ON
    -DSDL_JACK=OFF -DSDL_SNDIO=OFF -DSDL_LIBUDEV=OFF -DSDL_DBUS=OFF -DSDL_IBUS=OFF)
CONFIGURE_FLAGS=("${SDL_FLAGS[@]}" "--- scanner expat ---" "${EXPAT_FLAGS[@]}")
bs_require_bootstrap
for tool in cmake gcc g++ pkg-config tar xz bzip2 python3; do bs_require_cmd "$tool" "$tool"; done
bs_require_cmd ninja ninja-build
bs_check_preflight_deps
bs_fetch_source SDL3-3.4.22.tar.gz \
    https://github.com/libsdl-org/SDL/releases/download/release-3.4.22/SDL3-3.4.22.tar.gz \
    60311d7eb782ba4db8dcf29c01c25e04071973a464a31dd96016dcdbe3ec9427
bs_fetch_expat
# Private ABI headers only. No audio libraries or plugins are built or bundled.
bs_fetch_source pipewire-1.4.9.tar.gz https://gitlab.freedesktop.org/pipewire/pipewire/-/archive/1.4.9/pipewire-1.4.9.tar.gz \
    8066a7b220069e4c6e3b02bd2b6ea303bba66df255023c07c99323449ba8fe3c
bs_fetch_source pulseaudio-17.0.tar.xz https://freedesktop.org/software/pulseaudio/releases/pulseaudio-17.0.tar.xz \
    053794d6671a3e397d849e478a80b82a63cb9d8ca296bd35b73317bb5ceb87b5
bs_fetch_source alsa-lib-1.2.14.tar.bz2 https://www.alsa-project.org/files/pub/lib/alsa-lib-1.2.14.tar.bz2 \
    be9c88a0b3604367dd74167a2b754a35e142f670292ae47a2fdef27a2ee97a32
bs_fetch_source wayland-1.23.1.tar.xz \
    https://gitlab.freedesktop.org/wayland/wayland/-/releases/1.23.1/downloads/wayland-1.23.1.tar.xz \
    864fb2a8399e2d0ec39d56e9d9b753c093775beadc6022ce81f441929a81e5ed
bs_fetch_source libxcb-1.17.0.tar.xz https://xorg.freedesktop.org/archive/individual/xcb/libxcb-1.17.0.tar.xz \
    599ebf9996710fea71622e6e184f3a8ad5b43d0e5fa8c4e407123c88a59a6d55
bs_fetch_source xcb-proto-1.17.0.tar.xz https://xorg.freedesktop.org/archive/individual/xcb/xcb-proto-1.17.0.tar.xz \
    2c1bacd2110f4799f74de6ebb714b94cf6f80fb112316b1219480fd22562148c
headers=()
fetch_headers() {
    bs_fetch_source "$@"
    headers+=("$1")
}
fetch_headers libxkbcommon-1.8.1.tar.gz https://github.com/xkbcommon/libxkbcommon/archive/refs/tags/xkbcommon-1.8.1.tar.gz \
    c65c668810db305c4454ba26a10b6d84a96b5469719fe3c729e1c6542b8d0d87
fetch_headers xorgproto-2024.1.tar.xz https://www.x.org/releases/individual/proto/xorgproto-2024.1.tar.xz \
    372225fd40815b8423547f5d890c5debc72e88b91088fbfb13158c20495ccb59
fetch_headers libX11-1.8.13.tar.xz https://www.x.org/releases/individual/lib/libX11-1.8.13.tar.xz \
    69606f485c2c07c14ef64f75b7bb326d48587af33795d9ab3e607c0b5f94f11c
fetch_headers libglvnd-1.7.0.tar.gz https://github.com/NVIDIA/libglvnd/archive/refs/tags/v1.7.0.tar.gz \
    073e7292788d4d3eeb45ea6c7bdcce9bfdb3b3eef8d7dbd47f2f30dce046ef98
fetch_headers libXcursor-1.2.3.tar.xz https://www.x.org/releases/individual/lib/libXcursor-1.2.3.tar.xz \
    fde9402dd4cfe79da71e2d96bb980afc5e6ff4f8a7d74c159e1966afb2b2c2c0
fetch_headers libXext-1.3.6.tar.xz https://www.x.org/releases/individual/lib/libXext-1.3.6.tar.xz \
    edb59fa23994e405fdc5b400afdf5820ae6160b94f35e3dc3da4457a16e89753
fetch_headers libXfixes-6.0.1.tar.xz https://www.x.org/releases/individual/lib/libXfixes-6.0.1.tar.xz \
    b695f93cd2499421ab02d22744458e650ccc88c1d4c8130d60200213abc02d58
fetch_headers libXi-1.8.2.tar.xz https://www.x.org/releases/individual/lib/libXi-1.8.2.tar.xz \
    d0e0555e53d6e2114eabfa44226ba162d2708501a25e18d99cfb35c094c6c104
fetch_headers libXrandr-1.5.4.tar.xz https://www.x.org/releases/individual/lib/libXrandr-1.5.4.tar.xz \
    1ad5b065375f4a85915aa60611cc6407c060492a214d7f9daf214be752c3b4d3
fetch_headers libXrender-0.9.12.tar.xz https://www.x.org/releases/individual/lib/libXrender-0.9.12.tar.xz \
    b832128da48b39c8d608224481743403ad1691bf4e554e4be9c174df171d1b97

bs_print_plan
runtime_libs=(X11.so.6 Xext.so.6 Xcursor.so.1 Xfixes.so.3 Xi.so.6 Xrandr.so.2 Xrender.so.1
    GL.so.1 EGL.so.1 wayland-client.so.0 wayland-cursor.so.0 wayland-egl.so.1 xkbcommon.so.0
    pipewire-0.3.so.0 pulse.so.0 asound.so.2)
for lib in "${runtime_libs[@]}"; do
    [[ -f "$(gcc -print-file-name="lib$lib")" ]] || bs_die "Missing build-host runtime lib$lib"
done
if (( BS_CHECK_ONLY )); then exit 0; fi
bs_acquire_build_lock
if bs_should_skip_existing; then exit 0; fi
started="$(bs_utc_now)"
bs_clean_package
cd "$BUILD_ROOT"
host="$BUILD_ROOT/host"
bs_build_expat "$host"
mkdir -p "$host/bin" "$host/lib/pkgconfig"
for file in "${headers[@]}"; do
    tar -xf "$BROADSWORD_SDK_CACHE/$file" -C "$host" --strip-components=1 --wildcards '*/include/*'
done
# Configure libX11's exported header for Linux's threaded Xlib ABI.
sed -e 's/^#undef XTHREADS$/#define XTHREADS 1/' \
    -e 's/^#undef XUSE_MTSAFE_API$/#define XUSE_MTSAFE_API 1/' \
    "$host/include/X11/XlibConf.h.in" > "$host/include/X11/XlibConf.h"
for lib in "${runtime_libs[@]}"; do
    ln -s "$(gcc -print-file-name="lib$lib")" "$host/lib/lib${lib%.*}"
done

# Extract only the client headers. Generate version.h from the same settings
# as upstream Meson (PipeWire API 0.3, PulseAudio API 12, protocol 35).
tar -xf "$BROADSWORD_SDK_CACHE/pipewire-1.4.9.tar.gz" -C "$host/include" --strip-components=2 \
    --wildcards 'pipewire-1.4.9/src/pipewire/*.h' pipewire-1.4.9/src/pipewire/version.h.in
tar -xf "$BROADSWORD_SDK_CACHE/pipewire-1.4.9.tar.gz" -C "$host/include" --strip-components=3 \
    --wildcards 'pipewire-1.4.9/spa/include/spa/*.h'
sed -e 's/@PIPEWIRE_VERSION_MAJOR@/1/g;s/@PIPEWIRE_VERSION_MINOR@/4/g;s/@PIPEWIRE_VERSION_MICRO@/9/g' \
    -e 's/@PIPEWIRE_API_VERSION@/"0.3"/' "$host/include/pipewire/version.h.in" > "$host/include/pipewire/version.h"
tar -xf "$BROADSWORD_SDK_CACHE/pulseaudio-17.0.tar.xz" -C "$host/include" --strip-components=2 \
    --wildcards 'pulseaudio-17.0/src/pulse/*.h' pulseaudio-17.0/src/pulse/version.h.in
sed -e 's/@PA_MAJOR@/17/g;s/@PA_MINOR@/0/g;s/@PA_API_VERSION@/12/;s/@PA_PROTOCOL_VERSION@/35/' \
    "$host/include/pulse/version.h.in" > "$host/include/pulse/version.h"
mkdir "$host/include/alsa"
tar -xf "$BROADSWORD_SDK_CACHE/alsa-lib-1.2.14.tar.bz2" -C "$host/include/alsa" --strip-components=2 \
    --wildcards 'alsa-lib-1.2.14/include/*.h'

# Vulkan's XCB surface declarations include the generated X protocol types.
tar -xf "$BROADSWORD_SDK_CACHE/libxcb-1.17.0.tar.xz"
tar -xf "$BROADSWORD_SDK_CACHE/xcb-proto-1.17.0.tar.xz"
(
    cd libxcb-1.17.0/src
    python3 -I -B c_client.py -c libxcb -l X11 -s 3 -p "$BUILD_ROOT/xcb-proto-1.17.0" \
        "$BUILD_ROOT/xcb-proto-1.17.0/src/xproto.xml"
    mkdir -p "$host/include/xcb"
    cp xcb.h xcbext.h xproto.h "$host/include/xcb/"
)
tar -xf "$BROADSWORD_SDK_CACHE/wayland-1.23.1.tar.xz"
(
    cd wayland-1.23.1
    cp src/wayland-{client,client-core,util}.h cursor/wayland-cursor.h egl/wayland-egl*.h "$host/include/"
    sed -e 's/@WAYLAND_VERSION_MAJOR@/1/' -e 's/@WAYLAND_VERSION_MINOR@/23/' \
        -e 's/@WAYLAND_VERSION_MICRO@/1/' -e 's/@WAYLAND_VERSION@/1.23.1/' \
        src/wayland-version.h.in > "$host/include/wayland-version.h"
    gcc -O2 -DHAVE_STRNDUP -I"$host/include" src/scanner.c src/wayland-util.c \
        -L"$host/lib" '-Wl,-rpath,$ORIGIN/../lib' -lexpat -o "$host/bin/wayland-scanner"
    "$host/bin/wayland-scanner" client-header protocol/wayland.xml "$host/include/wayland-client-protocol.h"
)
# Describe the upstream headers paired with the actual system ABI
# for SDL's pkg_check_modules probe, without installing development packages.
for spec in wayland-client:1.23.1 wayland-cursor:1.23.1 wayland-egl:18.1.0 xkbcommon:1.8.1 egl:1.5 \
    libpipewire-0.3:1.4.9 libpulse:17.0; do
    name="${spec%:*}"
    link="${name#lib}"
    cat > "$host/lib/pkgconfig/$name.pc" <<PC
Name: $name
Description: $name headers
Version: ${spec#*:}
Libs: -L$host/lib -l${link/#egl/EGL}
Cflags: -I$host/include
PC
done
export PATH="$host/bin:$PATH" CMAKE_PREFIX_PATH="$host:$CMAKE_PREFIX_PATH"
export PKG_CONFIG_PATH="$host/lib/pkgconfig:$PKG_CONFIG_PATH" CPATH="$host/include${CPATH:+:$CPATH}"
tar -xf "$BROADSWORD_SDK_CACHE/SDL3-$PKG_VERSION.tar.gz"
cmake -S "SDL3-$PKG_VERSION" -B build "${SDL_FLAGS[@]}"
cmake --build build --parallel "$JOBS"
cmake --install build
bs_fix_rpaths "$INSTALL_PREFIX"
bs_write_receipt "$started" "$(bs_utc_now)" "${CONFIGURE_FLAGS[@]}"
