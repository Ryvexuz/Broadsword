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
    "--prefix=${NEUTRAL_INSTALL_PREFIX}"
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
    CPATH="${INSTALL_PREFIX}/include${CPATH:+:$CPATH}" \
    LIBRARY_PATH="${INSTALL_PREFIX}/lib${LIBRARY_PATH:+:$LIBRARY_PATH}" \
    PKG_CONFIG_PATH="${INSTALL_PREFIX}/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}" \
        "${FFMPEG_SRC}/configure" "${FFMPEG_FLAGS[@]}"
)

bs_log "Compiling FFmpeg 9.1 with -j${JOBS}..."
bs_check_memory
# The linker reads LD_RUN_PATH directly. Stage via DESTDIR so FFmpeg compiles
# with the neutral prefix while installing into this SDK's local directory.
export LD_RUN_PATH='$ORIGIN:$ORIGIN/../lib'
CPATH="${INSTALL_PREFIX}/include${CPATH:+:$CPATH}" \
LIBRARY_PATH="${INSTALL_PREFIX}/lib${LIBRARY_PATH:+:$LIBRARY_PATH}" \
    make -C "$FFMPEG_BUILD" -j"$JOBS"
ffmpeg_stage="${BUILD_ROOT}/ffmpeg-stage"
rm -rf -- "$ffmpeg_stage"
make -C "$FFMPEG_BUILD" install DESTDIR="$ffmpeg_stage"
cp -a "${ffmpeg_stage}${NEUTRAL_INSTALL_PREFIX}/." "${INSTALL_PREFIX}/"
unset LD_RUN_PATH

# Make all installed pkg-config metadata relative to ${pcfiledir}.
bs_relocate_pkgconfig "$INSTALL_PREFIX" zlib liblzma
python3 -I -B - "$INSTALL_PREFIX" "$NEUTRAL_INSTALL_PREFIX" <<'PY'
from pathlib import Path
import sys

install_prefix, neutral_prefix = sys.argv[1:]
pcdir = Path(install_prefix) / "lib/pkgconfig"

def rewrite_pc(name, replacements):
    pc = pcdir / f"{name}.pc"
    text = pc.read_text(encoding="utf-8")
    for old, new, expected in replacements:
        if expected is not None and text.count(old) != expected:
            sys.exit(f"Expected {expected} occurrences of {old!r} in {pc}")
        text = text.replace(old, new)
    if install_prefix in text or neutral_prefix in text:
        sys.exit(f"Unexpected remaining prefix path in {pc}")
    pc.write_text(text, encoding="utf-8")

rewrite_pc("openh264", [
    (f"prefix={install_prefix}\n", "prefix=${pcfiledir}/../..\n", 1),
    (f"libdir={install_prefix}/lib\n", "libdir=${prefix}/lib\n", 1),
])

for mod in ("libavcodec", "libavdevice", "libavfilter", "libavformat", "libavutil", "libswresample", "libswscale"):
    rewrite_pc(mod, [
        (f"prefix={neutral_prefix}\n", "prefix=${pcfiledir}/../..\n", 1),
        (f"libdir={neutral_prefix}/lib\n", "libdir=${prefix}/lib\n", 1),
        (f"includedir={neutral_prefix}/include\n", "includedir=${prefix}/include\n", 1),
        (f"-L{install_prefix}/lib", "-L${libdir}", None),
        (f"-L{neutral_prefix}/lib", "-L${libdir}", None),
    ])
PY

mkdir -p "$INSTALL_PREFIX/share/licenses/ffmpeg"
cp "$FFMPEG_SRC"/{COPYING.LGPLv3,COPYING.GPLv3,LICENSE.md} "$INSTALL_PREFIX/share/licenses/ffmpeg/"
cp "$FFMPEG_SRC/COPYING.LGPLv3" "$INSTALL_PREFIX/LICENSE.txt"

licenses="$INSTALL_PREFIX/share/licenses"
{
    cat <<EOF
FFmpeg $PKG_VERSION for Linux x86_64
Copyright (c) 2000-2026 the FFmpeg developers

This SDK uses unmodified FFmpeg source. The ffmpeg and ffprobe programs
dynamically link the FFmpeg libraries libavcodec, libavdevice, libavfilter,
libavformat, libavutil, libswresample and libswscale.

FFmpeg is licensed under LGPL-3.0-or-later. See COPYING.LGPLv3 (also
installed as LICENSE.txt at the SDK root). LGPLv3 incorporates the terms
of GPLv3, so COPYING.GPLv3 accompanies it. This build excludes GPL code.
LICENSE.md describes the whole upstream tree, including optional components.
The --enable-version3 option selects version 3 for LGPL-2.1-or-later files.
The perlin and codecview filters are disabled because FFmpeg 9.1 otherwise
links GPL-marked helpers even with --disable-gpl.

This software is based in part on the work of the Independent JPEG Group.
The SDK makes no changes to FFmpeg's jfdctfst.c, jfdctint_template.c or
jrevdct.c. See THIRD_PARTY.txt for additional notices from compiled sources.

SDK component licenses (SPDX)
$PKG_LICENSE

FFmpeg configure arguments (one per line)
EOF
    notice_prefix='${PREFIX}'
    printf '%s\n' "${FFMPEG_FLAGS[@]//"$NEUTRAL_INSTALL_PREFIX"/$notice_prefix}"
    printf '\nVerified source archives\n'
    for entry in "${BS_SOURCES_JSON_ITEMS[@]}"; do
        IFS='|' read -r archive url sha256 <<< "$entry"
        printf '\n%s\n%s\nSHA-256 %s\n' "$archive" "$url" "$sha256"
    done

    cat <<'EOF'

OpenH264 (libopenh264, BSD-2-Clause)
AVC/H.264 patent notice
This SDK builds OpenH264 from source. Cisco's AVC/H.264 Patent Portfolio
License for its separately distributed binary does not cover this build.
Users and distributors may need separate patent licenses.
See https://www.openh264.org/faq.html and, for Cisco's binary only,
https://www.openh264.org/BINARY_LICENSE.txt

EOF
    cat "$licenses/openh264/LICENSE"
    printf '\n\nzlib (libz, Zlib)\n'
    cat "$licenses/zlib.txt"
    printf '\nXZ Utils (liblzma only, 0BSD)\nCopyright (C) The XZ Utils authors and contributors\n\n'
    cat "$licenses/liblzma.txt"
} > "$licenses/ffmpeg/NOTICE"

# Use compiler dependencies to include embedded notices from the selected
# FFmpeg sources and headers, without shipping notices for disabled codecs.
(
    cd "$FFMPEG_BUILD"
    python3 -I -B - <<'PY'
from pathlib import Path
import re

sources = {Path(name) for dep in Path().glob("lib*/**/*.d")
           for name in dep.read_text(encoding="utf-8").split() if name.startswith("src/")}
notice = re.compile(r"redistributions in binary|permission is hereby granted|"
                    r"permission to use, copy|copyright notice must be maintained|"
                    r"based on BSD licensed|distributed under the \(new\) BSD", re.I)
for source in sorted(sources):
    text = source.read_text(encoding="utf-8")
    if not notice.search(text):
        continue
    for block in re.findall(r"/\*.*?\*/|(?:^;[^\n]*\n)+", text, re.S | re.M):
        if notice.search(block):
            print(source.relative_to("src"), block, "", sep="\n")
PY
) > "$licenses/ffmpeg/THIRD_PARTY.txt"

# Verify the configuration reported by the installed executable.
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
