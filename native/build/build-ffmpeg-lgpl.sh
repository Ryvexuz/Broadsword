#!/usr/bin/env bash
# Build LGPL-only FFmpeg 9.1 (+ pinned BSD-2-Clause OpenH264 2.6.0) from upstream source.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"
source "$BS_SCRIPT_DIR/build-zlib.sh"
source "$BS_SCRIPT_DIR/build-xz.sh"

PKG_ID="ffmpeg-lgpl"
PKG_VERSION="9.1"
PKG_LICENSE="LGPL-3.0-or-later AND BSD-2-Clause AND Zlib AND 0BSD"
PKG_LINKAGE="dynamic-lgpl"
DEFAULT_JOBS=4

FFMPEG_ARCHIVE="ffmpeg-9.1.tar.xz"
FFMPEG_URL="https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz"
FFMPEG_SHA256="1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433"
FFMPEG_MIRROR_REL="ffmpeg/ffmpeg-9.1.tar.xz"

OPENH264_ARCHIVE="openh264-2.6.0.tar.gz"
OPENH264_URL="https://github.com/cisco/openh264/archive/refs/tags/v2.6.0.tar.gz"
OPENH264_SHA256="558544ad358283a7ab2930d69a9ceddf913f4a51ee9bf1bfb9e377322af81a69"

bs_parse_args "$@"

FFMPEG_FLAGS=(
    "--prefix=${INSTALL_PREFIX}"
    "--enable-shared"
    "--disable-static"
    "--disable-autodetect"
    "--enable-zlib"
    "--enable-lzma"
    "--disable-gpl"
    "--disable-nonfree"
    "--enable-version3"
    # In 9.1 these pull in GPL-marked perlin.c and qp_table.c even with --disable-gpl.
    "--disable-filter=perlin,codecview"
    "--disable-libx264"
    "--disable-libx265"
    "--disable-libxvid"
    "--enable-libopenh264"
    "--enable-pic"
    "--disable-doc"
    "--disable-debug"
    "--extra-cflags=-I${INSTALL_PREFIX}/include"
    "--extra-ldflags=-L${INSTALL_PREFIX}/lib"
)

CONFIGURE_FLAGS=("${FFMPEG_FLAGS[@]}")
bs_require_cmd cmake cmake
bs_require_cmd ninja ninja-build
bs_require_cmd gcc build-essential
bs_require_cmd g++ build-essential
bs_require_cmd make build-essential
bs_require_cmd nasm nasm
bs_require_cmd pkg-config pkg-config
bs_require_cmd tar tar
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_require_cmd python3 python3

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory
bs_fetch_source "$FFMPEG_ARCHIVE" "$FFMPEG_URL" "$FFMPEG_SHA256" "$FFMPEG_MIRROR_REL"
bs_fetch_source "$OPENH264_ARCHIVE" "$OPENH264_URL" "$OPENH264_SHA256"
bs_fetch_zlib
CONFIGURE_FLAGS+=("--- zlib ---" "${ZLIB_FLAGS[@]}")
bs_fetch_xz
CONFIGURE_FLAGS+=("--- xz ---" "${XZ_FLAGS[@]}")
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

bs_log "Extracting ${OPENH264_ARCHIVE}..."
tar -xzf "${BROADSWORD_SDK_CACHE}/${OPENH264_ARCHIVE}" -C "$BUILD_ROOT"
OPENH264_SRC="${BUILD_ROOT}/openh264-2.6.0"

bs_log "Building pinned OpenH264 2.6.0 (BSD-2-Clause)..."
bs_check_memory
LD_RUN_PATH='$ORIGIN' make -C "$OPENH264_SRC" -j"$JOBS" PREFIX="$INSTALL_PREFIX" LIBDIR_NAME=lib libraries
make -C "$OPENH264_SRC" PREFIX="$INSTALL_PREFIX" LIBDIR_NAME=lib install-shared
mkdir -p "${INSTALL_PREFIX}/share/licenses/openh264"
cp "${OPENH264_SRC}/LICENSE" "${INSTALL_PREFIX}/share/licenses/openh264/LICENSE"

bs_log "Extracting ${FFMPEG_ARCHIVE}..."
tar -xJf "${BROADSWORD_SDK_CACHE}/${FFMPEG_ARCHIVE}" -C "$BUILD_ROOT"
FFMPEG_SRC="${BUILD_ROOT}/ffmpeg-9.1"
FFMPEG_BUILD="${BUILD_ROOT}/ffmpeg-build"
mkdir -p "$FFMPEG_BUILD"

bs_log "Configuring FFmpeg 9.1 (LGPL-only)..."
(
    cd "$FFMPEG_BUILD"
    PKG_CONFIG_PATH="${INSTALL_PREFIX}/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}" \
        "${FFMPEG_SRC}/configure" "${FFMPEG_FLAGS[@]}"
)

bs_log "Compiling FFmpeg 9.1 with -j${JOBS}..."
bs_check_memory
# The linker reads LD_RUN_PATH directly.
export LD_RUN_PATH='$ORIGIN:$ORIGIN/../lib'
make -C "$FFMPEG_BUILD" -j"$JOBS"
make -C "$FFMPEG_BUILD" install
unset LD_RUN_PATH

mkdir -p "$INSTALL_PREFIX/share/licenses/ffmpeg"
cp "$FFMPEG_SRC"/{COPYING.LGPLv3,COPYING.GPLv3,LICENSE.md} "$INSTALL_PREFIX/share/licenses/ffmpeg/"
cp "$FFMPEG_SRC/COPYING.LGPLv3" "$INSTALL_PREFIX/LICENSE.txt"

# Verify zero-GPL configuration on the built ffmpeg binary.
VERSION_OUT="$("${INSTALL_PREFIX}/bin/ffmpeg" -version)"
if printf '%s\n' "$VERSION_OUT" | grep -qE -- '--enable-gpl|--enable-nonfree'; then
    bs_die "Built ffmpeg unexpectedly contains --enable-gpl or --enable-nonfree!"
fi
if ! printf '%s\n' "$VERSION_OUT" | grep -q -- '--enable-libopenh264'; then
    bs_die "Built ffmpeg missing expected --enable-libopenh264!"
fi

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "FFmpeg 9.1 LGPL build complete: ${INSTALL_PREFIX}"
