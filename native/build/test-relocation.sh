#!/usr/bin/env bash
# Smoke-test a copy of one installed SDK. Usage: test-relocation.sh <prefix>
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
original="$(realpath "${1:?Expected installed SDK prefix}")"
# The full LLVM distribution can exceed the size of a tmpfs /tmp.
if [[ "${original##*/}" == lldb-dap-* && -z "${TMPDIR:-}" ]]; then
    cache="${XDG_CACHE_HOME:-$HOME/.cache}"
    mkdir -p "$cache"
    tmp="$(mktemp -d "$cache/lldb-relocation.XXXXXXXX")"
else
    tmp="$(mktemp -d)"
fi
trap 'rm -rf -- "$tmp"' EXIT
# Canonicalize so symlinked TMPDIR paths match realpath-resolved outputs.
tmp="$(realpath -e -- "$tmp")"
unset LD_LIBRARY_PATH LD_PRELOAD PROJ_LIB PROJ_DATA GDAL_DATA
if [[ "${original##*/}" == tools ]]; then
    mkdir "$tmp/sdk"
    cp -a "$original"/{bin,include,lib,share,build-receipt.json} "$tmp/sdk/"
else
    cp -a "$original" "$tmp/sdk"
fi
cd "$tmp"
export BROADSWORD_SDK_PREFIX="${original%/*}"
python3 -I -B "$script_dir/sdk_elf.py" "$tmp/sdk" > audit.json
pkg="$(python3 -I -B - <<'PY'
import json
from pathlib import Path

receipt = json.loads(Path("sdk/build-receipt.json").read_text())
for key, actual in json.loads(Path("audit.json").read_text()).items():
    if receipt[key] != actual:
        raise SystemExit(f"Relocated {key} differs from receipt")
print(receipt["package"])
PY
)"
bin="$tmp/sdk/bin"

check_pkg_config() (
    # Exclude host SDK modules and pkg-config's automatic prefix guessing.
    unset PKG_CONFIG_PATH PKG_CONFIG_LIBDIR PKG_CONFIG_SYSROOT_DIR
    unset PKG_CONFIG_ALLOW_SYSTEM_CFLAGS PKG_CONFIG_ALLOW_SYSTEM_LIBS
    local pcdir="$tmp/sdk/lib/pkgconfig" dep
    if [[ "$pkg" == proj-gdal ]]; then
        # pkgconf traverses curl's Requires.private even for shared Cflags.
        # Supply only the real system OpenSSL metadata in this disposable copy.
        for dep in openssl libssl libcrypto; do
            cp -- "$(pkg-config --path "$dep")" "$pcdir/$dep.pc"
        done
    fi
    export PKG_CONFIG_LIBDIR="$pcdir"
    python3 -I -B - "$@" <<'PY'
from pathlib import Path
import shlex
import subprocess
import sys

sdk = Path("sdk").resolve()

def query(module, *options):
    return subprocess.check_output(
        ["pkg-config", "--dont-define-prefix", *options, module], text=True
    ).strip()

for module in sys.argv[1:]:
    expected = {"prefix": sdk, "libdir": sdk / "lib"}
    if module in ("proj", "gdal"):
        expected["datadir"] = sdk / "share" / module
    for key, path in expected.items():
        # pkgconf escapes spaces in pcfiledir even for --variable.
        actual = query(module, f"--variable={key}").replace("\\ ", " ")
        if not Path(actual).is_dir() or Path(actual).resolve(strict=True) != path:
            raise SystemExit(f"Expected {module} {key}={path}, got {actual!r}")

    # Include system directories to catch accidental host paths, except for
    # the two modules that legitimately inherit system OpenSSL flags.
    keep = [] if module in ("proj", "libcurl") else ["--keep-system-cflags", "--keep-system-libs"]
    for extra in ([], ["--static"]):
        flags = query(module, "--cflags", "--libs", *keep, *extra)
        for option in ("-I", "-L"):
            paths = [Path(f[2:]) for f in shlex.split(flags) if f.startswith(option)]
            if not paths or any(not p.is_dir() or not p.resolve(strict=True).is_relative_to(sdk) for p in paths):
                raise SystemExit(f"Unexpected {module} {option} paths for {sdk}: {flags}")
PY
)

check_cmake() (
    unset CMAKE_PREFIX_PATH TBB_DIR ZLIB_ROOT CURL_ROOT
    unset PKG_CONFIG_PATH PKG_CONFIG_LIBDIR PKG_CONFIG_SYSROOT_DIR
    cat > CMakeLists.txt <<'CMAKE'
cmake_minimum_required(VERSION 3.19)
project(relocation LANGUAGES CXX)
set(sdk "${CMAKE_CURRENT_SOURCE_DIR}/sdk")
set(tools "${CMAKE_CURRENT_SOURCE_DIR}/tools")

function(expect_path actual expected)
    file(REAL_PATH "${actual}" resolved)
    file(REAL_PATH "${expected}" wanted)
    if(NOT EXISTS "${actual}" OR NOT resolved STREQUAL wanted)
        message(FATAL_ERROR "Expected ${expected}, got ${actual}")
    endif()
endfunction()

file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/main.cpp" "int main() {}\n")
add_executable(consumer "${CMAKE_CURRENT_BINARY_DIR}/main.cpp")
if(package STREQUAL "openusd-native")
    find_package(pxr CONFIG REQUIRED PATHS "${sdk}" NO_DEFAULT_PATH)
    target_link_libraries(consumer PRIVATE usd TBB::tbb)
    expect_path("${PXR_INCLUDE_DIRS}" "${sdk}/include")
    expect_path("${PXR_usd_LIBRARY}" "${sdk}/lib/libusd_usd.so")
    get_target_property(headers TBB::tbb INTERFACE_INCLUDE_DIRECTORIES)
    get_target_property(runtime TBB::tbb LOCATION)
    expect_path("${headers}" "${tools}/include")
    if(PXR_FIND_TBB_IN_CONFIG)
        expect_path("${runtime}" "${tools}/lib/libtbb.so.12")
    else()
        expect_path("${runtime}" "${sdk}/lib/libtbb.so.12")
    endif()
else()
    find_package(CURL CONFIG REQUIRED PATHS "${sdk}" NO_DEFAULT_PATH)
    target_link_libraries(consumer PRIVATE CURL::libcurl)
    expect_path("${CURL_INCLUDE_DIRS}" "${sdk}/include")
    get_target_property(runtime CURL::libcurl LOCATION)
    expect_path("${runtime}" "${sdk}/lib/libcurl.so")
    get_target_property(zlib ZLIB::ZLIB LOCATION)
    expect_path("${zlib}" "${sdk}/lib/libz.so")
    # OpenSSL is a host dependency. Both zlib entries must be local.
    list(FILTER CURL_LIBRARIES_PRIVATE INCLUDE REGEX "/libz[.]so$")
    list(LENGTH CURL_LIBRARIES_PRIVATE count)
    if(NOT count EQUAL 2)
        message(FATAL_ERROR "Expected two private zlib paths, got ${CURL_LIBRARIES_PRIVATE}")
    endif()
    foreach(lib IN LISTS CURL_LIBRARIES_PRIVATE)
        expect_path("${lib}" "${sdk}/lib/libz.so")
    endforeach()
endif()
CMAKE
    cmake -S . -B "$1" -Dpackage="$pkg" -DCMAKE_PREFIX_PATH="$tmp/sdk" "${@:2}"
)

check_gis_scripts() {
    local name bad
    mkdir -p "$tmp/gis-links" "$tmp/gis-outside" "$tmp/gis-renamed/bin"
    for name in gdal curl geos; do
        "$bin/$name-config" --prefix | diff -u <(echo "$tmp/sdk") -
        "$bin/$name-config" --cflags | sed 's/^ *//' | diff -u <(echo "-I$tmp/sdk/include") -
        "$bin/$name-config" --libs | diff -u <(echo "-L$tmp/sdk/lib -l$name") -
        # Symlink outside bin/ with another name must still resolve to the SDK.
        ln -s "$bin/$name-config" "$tmp/gis-links/linked-$name"
        "$tmp/gis-links/linked-$name" --prefix | diff -u <(echo "$tmp/sdk") -
        # Copies outside bin/ or renamed copies must fail loudly.
        cp "$bin/$name-config" "$tmp/gis-outside/$name-config"
        cp "$bin/$name-config" "$tmp/gis-renamed/bin/$name-config.renamed"
        for bad in "$tmp/gis-outside/$name-config" "$tmp/gis-renamed/bin/$name-config.renamed"; do
            if "$bad" --prefix >"$tmp/bad.out" 2>"$tmp/bad.err"; then
                echo "Expected $bad to fail, got: $(cat "$tmp/bad.out")" >&2
                exit 1
            fi
            if [[ -s "$tmp/bad.out" ]]; then
                echo "Expected empty stdout from failed $bad, got: $(cat "$tmp/bad.out")" >&2
                exit 1
            fi
            if ! grep -Fq "expected resolved path to end with /bin/$name-config" "$tmp/bad.err"; then
                echo "Expected clear suffix error from $bad, got: $(cat "$tmp/bad.err")" >&2
                exit 1
            fi
        done
    done
    "$bin/gdal-config" --dep-libs | grep -F -- "-L$tmp/sdk/lib "
    "$bin/gdal-config" --datadir | grep -Fx "$tmp/sdk/share/gdal"
    "$bin/gdal-config" --plugindir | grep -Fx "$tmp/sdk/lib/gdalplugins"
    "$bin/geos-config" --includes | grep -Fx "$tmp/sdk/include"
    "$bin/geos-config" --ldflags | grep -Fx -- "-L$tmp/sdk/lib"
}

check_gdal_prefix() {
    python3 -I -B - "$original" <<'PY'
import json
import os
from pathlib import Path
import pwd
import re
import sys

original = sys.argv[1].rstrip("/")
sdk = Path("sdk").resolve()
receipt = json.loads((sdk / "build-receipt.json").read_text(encoding="utf-8"))
expected_neutral = f"/opt/broadsword-sdk/{receipt['package']}-{receipt['version']}-linux-x86_64"
remediation = (
    "Rebuild proj-gdal using NEUTRAL_INSTALL_PREFIX and DESTDIR staging in "
    "native/build/build-proj-gdal.sh (native/build/build-proj-gdal.sh --force)."
)

try:
    user = pwd.getpwuid(os.getuid()).pw_name
except KeyError:
    user = os.environ.get("USER", "")
home = str(Path.home()).rstrip("/")
sdk_parent = os.environ.get("BROADSWORD_SDK_PREFIX", "").rstrip("/")
standard_dirs = {
    "bin", "dev", "etc", "include", "lib", "local", "opt", "proc",
    "run", "sbin", "share", "sys", "tmp", "usr", "var",
}

def host_markers(*, binary=False):
    markers = ["/home/", "/Users/", "bs-sdk-build", "bs-target", "/worktrees/", "/.cache/"]
    if home and home != "/":
        markers.append(home)
    if original and original != "/" and original != expected_neutral:
        markers.append(original)
    if (
        sdk_parent
        and sdk_parent != "/"
        and sdk_parent.strip("/") not in standard_dirs
        and not expected_neutral.startswith(sdk_parent + "/")
    ):
        markers.append(sdk_parent)
    if user and (not binary or user not in standard_dirs):
        markers.append(f"/{user}/")
    deduped = []
    for marker in markers:
        if marker not in deduped:
            deduped.append(marker)
    return deduped

# 1. Check compiled GDAL_PREFIX in include/cpl_config.h.
cpl_path = sdk / "include/cpl_config.h"
cpl_text = cpl_path.read_text(encoding="utf-8")
matches = re.findall(r'(?m)^#define\s+GDAL_PREFIX\s+"([^"]*)"\s*$', cpl_text)
if len(matches) != 1:
    raise SystemExit(
        f"Expected exactly one #define GDAL_PREFIX in {cpl_path}, found {matches!r}. {remediation}"
    )
gdal_prefix = matches[0]
bad_header = [m for m in host_markers() if m in gdal_prefix]
if user and user in Path(gdal_prefix).parts and user not in bad_header:
    bad_header.append(user)
if bad_header:
    raise SystemExit(
        f"GDAL_PREFIX in {cpl_path} contains host path marker(s) {bad_header!r}: {gdal_prefix!r}. {remediation}"
    )
if gdal_prefix != expected_neutral:
    raise SystemExit(
        f"GDAL_PREFIX in {cpl_path} is {gdal_prefix!r}, expected neutral prefix {expected_neutral!r}. {remediation}"
    )

# 2. Check compiled-in fallback data path and absence of host paths in libgdal.so.
libgdal_path = (sdk / "lib/libgdal.so").resolve(strict=True)
libgdal_bytes = libgdal_path.read_bytes()
expected_data = f"{expected_neutral}/share/gdal"
# Requiring exactly one */share/gdal string matches current GDAL 3.13.3; if a
# future GDAL upgrade embeds a second harmless match, revisit this exact check.
data_paths = [
    m.decode("utf-8", errors="replace")
    for m in re.findall(rb"[^\x00\r\n\"'<> ]+/share/gdal(?:/[^\x00\r\n\"'<> ]*)?", libgdal_bytes)
]
if data_paths != [expected_data]:
    raise SystemExit(
        f"Compiled GDAL data paths in {libgdal_path.name} are {data_paths!r}, "
        f"expected {[expected_data]!r}. {remediation}"
    )
bad_lib = [m for m in host_markers(binary=True) if m.encode("utf-8") in libgdal_bytes]
if bad_lib:
    raise SystemExit(
        f"{libgdal_path.name} contains host path marker(s) {bad_lib!r}. {remediation}"
    )

# 3. Check bin/gdal-config contains no embedded host paths.
gdal_config_path = sdk / "bin/gdal-config"
gdal_config_text = gdal_config_path.read_text(encoding="utf-8")
bad_cfg = [m for m in host_markers() if m in gdal_config_text]
if bad_cfg:
    raise SystemExit(
        f"{gdal_config_path} contains host path marker(s) {bad_cfg!r}. {remediation}"
    )
if 'CONFIG_PREFIX="${prefix}"' not in gdal_config_text:
    raise SystemExit(
        f'{gdal_config_path} is missing dynamic CONFIG_PREFIX="${{prefix}}". {remediation}'
    )
PY
}

case "$pkg" in
    tools)
        check_pkg_config tbb
        "$bin/nasm" -v
        "$bin/ninja" --version
        ;;
    zlib|xz|expat)
        check_pkg_config "${pkg/xz/liblzma}"
        python3 -I -B - "$pkg" <<'PYRUNTIME'
import ctypes as c
import json
from pathlib import Path
import sys

library, symbol = {
    "zlib": ("libz.so", "zlibVersion"),
    "xz": ("liblzma.so", "lzma_version_string"),
    "expat": ("libexpat.so", "XML_ExpatVersion"),
}[sys.argv[1]]
version = getattr(c.CDLL("./sdk/lib/" + library), symbol)
version.restype = c.c_char_p
actual = version().decode().removeprefix("expat_")
if actual != json.loads(Path("sdk/build-receipt.json").read_text())["version"]:
    raise SystemExit(f"Unexpected {library} version {actual!r}")
PYRUNTIME
        ;;
    sdl3)
        libdir="$(PKG_CONFIG_PATH="$tmp/sdk/lib/pkgconfig" pkg-config --variable=libdir sdl3)"
        [[ "$(realpath "$libdir")" == "$tmp/sdk/lib" ]]
        SDL_VIDEO_DRIVER=dummy python3 -I -B - <<'PYSDL'
import ctypes as c
import json
from pathlib import Path

sdl = c.CDLL("./sdk/lib/libSDL3.so")
version = json.loads(Path("sdk/build-receipt.json").read_text())["version"]
major, minor, patch = map(int, version.split("."))
if sdl.SDL_GetVersion() != major * 1000000 + minor * 1000 + patch:
    raise SystemExit("SDL version differs from receipt")
sdl.SDL_GetVideoDriver.restype = c.c_char_p
drivers = [sdl.SDL_GetVideoDriver(i) for i in range(sdl.SDL_GetNumVideoDrivers())]
print("SDL", version, drivers)
if not {b"x11", b"wayland"}.issubset(drivers):
    raise SystemExit("Missing SDL desktop video backend")
sdl.SDL_GetAudioDriver.restype = c.c_char_p
audio = [sdl.SDL_GetAudioDriver(i) for i in range(sdl.SDL_GetNumAudioDrivers())]
print("SDL_GetAudioDriver", audio)
if not {b"pipewire", b"pulseaudio", b"alsa", b"dummy", b"disk"}.issubset(audio):
    raise SystemExit("Missing SDL audio backend")
sdl.SDL_Init.restype = c.c_bool
sdl.SDL_CreateWindow.restype = c.c_void_p
sdl.SDL_CreateWindow.argtypes = [c.c_char_p, c.c_int, c.c_int, c.c_uint64]
sdl.SDL_DestroyWindow.argtypes = [c.c_void_p]
if not sdl.SDL_Init(0x20):  # SDL_INIT_VIDEO
    raise SystemExit("SDL video init failed")
window = sdl.SDL_CreateWindow(b"relocation", 64, 64, 0)
if not window:
    raise SystemExit("SDL window creation failed")
sdl.SDL_DestroyWindow(window)
sdl.SDL_Quit()
PYSDL
        ;;
    ffmpeg-lgpl)
        check_pkg_config zlib liblzma openh264 libavcodec libavdevice libavfilter libavformat libavutil libswresample libswscale
        "$bin/ffmpeg" -v error -f lavfi -i testsrc2=size=128x96:rate=5 -frames:v 5 \
            -c:v libopenh264 -b:v 100k test.h264
        "$bin/ffmpeg" -v error -xerror -c:v libopenh264 -i test.h264 -f rawvideo -pix_fmt yuv420p test.yuv
        [[ "$(stat -c %s test.yuv)" -eq $((128*96*3/2*5)) ]]
        ;;
    opencolorio)
        check_pkg_config OpenColorIO zlib expat
        (
            export LD_LIBRARY_PATH="$tmp/previous" DYLD_LIBRARY_PATH="$tmp/previous" PYTHONPATH="$tmp/previous"
            old_path="$PATH"
            source "$tmp/sdk/share/ocio/setup_ocio.sh"
            python3 -I -B - "$tmp" "$old_path" <<'PY'
import os
import sys

tmp, old_path = sys.argv[1:]
for name, expected in {
    "PATH": f"{tmp}/sdk/bin:{old_path}",
    "LD_LIBRARY_PATH": f"{tmp}/sdk/lib:{tmp}/previous",
    "DYLD_LIBRARY_PATH": f"{tmp}/sdk/lib:{tmp}/previous",
    "PYTHONPATH": f"{tmp}/sdk/:{tmp}/previous",
}.items():
    actual = os.environ.get(name)
    if actual != expected:
        raise SystemExit(f"Expected OCIO {name}={expected!r}, got {actual!r}")
PY
        )
        (
            unset DYLD_LIBRARY_PATH PYTHONPATH
            source "$tmp/sdk/share/ocio/setup_ocio.sh"
            [[ "$LD_LIBRARY_PATH" == "$tmp/sdk/lib" && "$DYLD_LIBRARY_PATH" == "$tmp/sdk/lib" ]]
            [[ "$PYTHONPATH" == "$tmp/sdk/" && "$(command -v ociocpuinfo)" == "$bin/ociocpuinfo" ]]
            [[ -z "${_ocio_script+x}" && -z "${_ocio_root+x}" ]]
        )
        # Sourcing through a symlink outside share/ocio/ must still find the SDK.
        ln -s "$tmp/sdk/share/ocio/setup_ocio.sh" "$tmp/linked-ocio.sh"
        (
            unset DYLD_LIBRARY_PATH PYTHONPATH
            source "$tmp/linked-ocio.sh"
            [[ "$LD_LIBRARY_PATH" == "$tmp/sdk/lib" && "$DYLD_LIBRARY_PATH" == "$tmp/sdk/lib" ]]
            [[ "$PYTHONPATH" == "$tmp/sdk/" && "$(command -v ociocpuinfo)" == "$bin/ociocpuinfo" ]]
            [[ -z "${_ocio_script+x}" && -z "${_ocio_root+x}" ]]
        )
        # Copies outside share/ocio/ or renamed copies must fail loudly without modifying env.
        mkdir -p "$tmp/ocio-renamed/share/ocio"
        cp "$tmp/sdk/share/ocio/setup_ocio.sh" "$tmp/setup_ocio.sh"
        cp "$tmp/sdk/share/ocio/setup_ocio.sh" "$tmp/ocio-renamed/share/ocio/setup_ocio_copy.sh"
        for bad in "$tmp/setup_ocio.sh" "$tmp/ocio-renamed/share/ocio/setup_ocio_copy.sh"; do
            (
                unset DYLD_LIBRARY_PATH PYTHONPATH
                old_path="$PATH"
                if source "$bad" 2>"$tmp/ocio-bad.err"; then
                    echo "Expected sourcing $bad to fail" >&2
                    exit 1
                fi
                changed_env=()
                if [[ "$PATH" != "$old_path" ]]; then changed_env+=("PATH"); fi
                if [[ -n "${LD_LIBRARY_PATH:-}" ]]; then changed_env+=("LD_LIBRARY_PATH"); fi
                if [[ -n "${DYLD_LIBRARY_PATH:-}" ]]; then changed_env+=("DYLD_LIBRARY_PATH"); fi
                if [[ -n "${PYTHONPATH:-}" ]]; then changed_env+=("PYTHONPATH"); fi
                if (( ${#changed_env[@]} > 0 )); then
                    echo "Failed source of $bad modified environment: ${changed_env[*]}" >&2
                    exit 1
                fi
                if [[ -n "${_ocio_script+x}" || -n "${_ocio_root+x}" ]]; then
                    echo "Failed source of $bad leaked helper variables" >&2
                    exit 1
                fi
                if ! grep -Fq "expected resolved path to end with /share/ocio/setup_ocio.sh" "$tmp/ocio-bad.err"; then
                    echo "Expected clear suffix error from $bad, got: $(cat "$tmp/ocio-bad.err")" >&2
                    exit 1
                fi
            )
        done
        "$bin/ociocpuinfo"
        ;;
    embree|oidn)
        python3 -I -B - "$pkg" <<'PY'
import sys
from ctypes import CDLL, c_char_p, c_int, c_void_p

def bind(name, result, *args):
    func = getattr(lib, name)
    func.restype = result
    func.argtypes = args
    return func

if sys.argv[1] == "embree":
    lib = CDLL("./sdk/lib/libembree4.so")
    device = bind("rtcNewDevice", c_void_p, c_char_p)(None)
    if not device:
        raise SystemExit("Embree device creation failed")
    scene = bind("rtcNewScene", c_void_p, c_void_p)(device)
    if not scene:
        raise SystemExit("Embree scene creation failed")
    bind("rtcCommitScene", None, c_void_p)(scene)
    if bind("rtcGetDeviceError", c_int, c_void_p)(device):
        raise SystemExit("Embree scene commit failed")
    bind("rtcReleaseScene", None, c_void_p)(scene)
    bind("rtcReleaseDevice", None, c_void_p)(device)
else:
    lib = CDLL("./sdk/lib/libOpenImageDenoise.so")
    device = bind("oidnNewDevice", c_void_p, c_int)(1)  # OIDN_DEVICE_TYPE_CPU
    if not device:
        raise SystemExit("OIDN CPU device creation failed")
    bind("oidnCommitDevice", None, c_void_p)(device)
    rt = bind("oidnNewFilter", c_void_p, c_void_p, c_char_p)(device, b"RT")
    if not rt or bind("oidnGetDeviceError", c_int, c_void_p, c_void_p)(device, None):
        raise SystemExit("OIDN RT filter creation failed")
    bind("oidnReleaseFilter", None, c_void_p)(rt)
    bind("oidnReleaseDevice", None, c_void_p)(device)
PY
        ;;
    occt)
        moved="$tmp/OCCT SDK [1]"
        caller="$tmp/caller [2]"
        mv sdk "$moved"
        mkdir "$caller"
        assert_occt_env() {
            # Check what a child process actually inherits.
            python3 -I -B - "$@" <<'PY'
import os
import sys

caller, root, third_party, *rest = sys.argv[1:]
context = f" {rest[0]}" if rest and rest[0] else ""
if os.getcwd() != caller:
    raise SystemExit(f"OCCT changed directory{context} from {caller} to {os.getcwd()}")
for name, expected in {
    "CASROOT": root,
    "THIRDPARTY_DIR": third_party,
    "FREETYPE_DIR": third_party + "/lib",
    "CSF_OCCTBinPath": root + "/bin",
    "CSF_OCCTLibPath": root + "/lib",
    "CSF_OCCTIncludePath": root + "/include/opencascade",
    "CSF_OCCTResourcePath": root + "/share/opencascade/resources",
    "PATH": root + "/bin",
    "LD_LIBRARY_PATH": root + "/lib",
}.items():
    actual = os.environ.get(name)
    if actual and name in ("PATH", "LD_LIBRARY_PATH"):
        actual = actual.split(os.pathsep, 1)[0]
    if actual != expected:
        raise SystemExit(f"Expected OCCT {name}={expected!r}{context}, got {actual!r}")
PY
        }
        check_occt_env() (
            cd "$caller"
            # OCCT reads unset variables and changes the loader path.
            unset CASROOT THIRDPARTY_DIR FREETYPE_DIR
            if [[ $# == 2 ]]; then
                export CASROOT="$1" THIRDPARTY_DIR="$2"
            fi
            set +u
            source "$moved/bin/env.sh" ""
            set -u
            assert_occt_env "$caller" "${1:-$moved}" "${2:-$moved}"
        )
        check_occt_env
        ln -s "$moved" "$tmp/root override"
        check_occt_env "$tmp/root override" "$tmp/third party"
        # Sourcing env.sh by relative path must ignore CDPATH and preserve caller CDPATH.
        mkdir -p "$tmp/cdpath-decoy/OCCT SDK [1]/bin"
        (
            cd "$tmp"
            export CDPATH="$tmp/cdpath-decoy"
            unset CASROOT THIRDPARTY_DIR FREETYPE_DIR
            set +u
            source "OCCT SDK [1]/bin/env.sh" "" > "$tmp/occt-cdpath.out"
            set -u
            if [[ -s "$tmp/occt-cdpath.out" ]]; then
                echo "OCCT env.sh printed to stdout under CDPATH: $(cat "$tmp/occt-cdpath.out")" >&2
                exit 1
            fi
            if [[ "$CDPATH" != "$tmp/cdpath-decoy" ]]; then
                echo "OCCT env.sh altered CDPATH to '$CDPATH'" >&2
                exit 1
            fi
            assert_occt_env "$tmp" "$moved" "$moved" "under CDPATH"
        )
        mv "$moved" sdk
        unset FC_DEBUG "${!FONTCONFIG_@}"
        # Each probe starts a fresh process so Fontconfig cannot reuse a
        # previous configuration. Only the bare SONAME probe needs a loader path.
        cc -Isdk/include "$script_dir/test-occt-fontconfig.c" -ldl -o occt-font-configs
        expect_font_config() {
            local expected="$1"
            shift
            if [[ "${1:-}" == libfontconfig.so.1 ]]; then
                LD_LIBRARY_PATH=./sdk/lib ./occt-font-configs "$@" > occt-configs.txt
            else
                ./occt-font-configs "$@" > occt-configs.txt
            fi
            # Fontconfig can join the sysroot and /etc/fonts with a double slash.
            if [[ -v FONTCONFIG_SYSROOT || $# == 2 ]]; then
                sed -Ei 's|/+|/|g' occt-configs.txt
            fi
            if ! grep -Fx "$expected" occt-configs.txt; then
                echo "${1:-TKService} did not load $expected" >&2
                cat occt-configs.txt >&2
                exit 1
            fi
        }
        fonts="$tmp/sdk/etc/fonts/fonts.conf"
        lib=./sdk/lib/libfontconfig.so.1
        expect_font_config "$fonts"
        expect_font_config "$fonts" "$(realpath "$lib")"
        expect_font_config "$fonts" "$lib"
        expect_font_config "$fonts" libfontconfig.so.1
        ln -s sdk/lib linked-lib
        expect_font_config "$fonts" ./linked-lib/libfontconfig.so.1
        mkdir sibling
        ln -s "$(realpath "$lib")" sibling/libfontconfig.so.1
        expect_font_config "$fonts" ./sibling/libfontconfig.so.1
        if [[ -n "${OCCT_FONTCONFIG_CONTROL:-}" ]]; then
            # W5C2 resolved dladdr's relative filename too late, after chdir.
            # Check the control works by absolute path before testing the link.
            cp -- "$OCCT_FONTCONFIG_CONTROL" sdk/lib/control.so
            expect_font_config "$fonts" "$tmp/sdk/lib/control.so"
            ln -s "$tmp/sdk/lib/control.so" sibling/control.so
            ./occt-font-configs ./sibling/control.so > control-configs.txt
            if grep -Fx "$fonts" control-configs.txt || ! grep -Fx /etc/fonts/fonts.conf control-configs.txt; then
                echo "Expected the W5C2 file symlink to fall back to the host" >&2
                cat control-configs.txt >&2
                exit 1
            fi
        fi

        root="$tmp/sysroot"
        mkdir -p "$root"/{etc,opt}/fonts
        printf '%s\n' '<fontconfig><cachedir prefix="xdg">fontconfig</cachedir></fontconfig>' \
            > "$root/etc/fonts/fonts.conf"
        cp "$root/etc/fonts/fonts.conf" "$root/etc/fonts/custom.conf"
        cp "$root/etc/fonts/fonts.conf" "$root/opt/fonts/fonts.conf"
        cp "$root/etc/fonts/fonts.conf" "$root/opt/fonts/custom.conf"
        # An API sysroot must work with no environment override.
        expect_font_config "$root/etc/fonts/fonts.conf" "$lib" "$root"
        FONTCONFIG_SYSROOT="$tmp/sdk" expect_font_config "$root/etc/fonts/fonts.conf" "$lib" "$root"

        # Both configs are live during both rounds. Clearing the first root
        # must restore normal lookup without changing the second config.
        other="$tmp/other-root"
        mkdir -p "$other/etc/fonts" "$other/probe-fonts"
        printf '%s\n' '<fontconfig><dir>/probe-fonts</dir><cachedir>/cache</cachedir></fontconfig>' \
            > "$other/etc/fonts/fonts.conf"
        expect_config_roots() {
            ./occt-font-configs "$lib" "$root" "$other" > roots.txt
            sed -Ei 's|/+|/|g' roots.txt
            printf '%s\n' "$root/etc/fonts/fonts.conf" "$other/etc/fonts/fonts.conf" \
                "$1" "$other/etc/fonts/fonts.conf" | diff -u - roots.txt
        }
        expect_config_roots "$fonts"
        # The search directory exists only when no sysroot is prepended.
        FONTCONFIG_PATH="$root/opt/fonts" expect_config_roots "$root/opt/fonts/fonts.conf"

        # fc-cache can exit successfully after falling back. FC_DBG_CONFIG
        # reports the exact file whose parse completed, even for an empty cache.
        FC_DEBUG=1024 "$bin/fc-cache" --sysroot "$other" > fc-cache.log
        sed -nE 's|/+|/|g; s|^\tLoading config file from (.*) done$|\1|p' fc-cache.log > fc-cache-configs.txt
        printf '%s\n' "$other/etc/fonts/fonts.conf" | diff -u - fc-cache-configs.txt

        (
            export FONTCONFIG_SYSROOT="$root"
            expect_font_config "$root/etc/fonts/fonts.conf"
            FONTCONFIG_FILE=custom.conf expect_font_config "$root/etc/fonts/custom.conf"
            FONTCONFIG_PATH=/opt/fonts expect_font_config "$root/opt/fonts/fonts.conf"
            FONTCONFIG_PATH=/opt/fonts FONTCONFIG_FILE=custom.conf \
                expect_font_config "$root/opt/fonts/custom.conf"
            # An absolute filename bypasses the competing copy on the search path.
            FONTCONFIG_PATH=/opt/fonts FONTCONFIG_FILE=/etc/fonts/custom.conf \
                expect_font_config "$root/etc/fonts/custom.conf"
            FONTCONFIG_FILE="$root/etc/fonts/custom.conf" expect_font_config "$root/etc/fonts/custom.conf"
        )
        # Removing only the file must not switch OCCT to the host config.
        mv "$fonts" "$fonts.aside"
        if ! ./occt-font-configs > missing-configs.txt 2> missing-configs.err; then
            cat missing-configs.err >&2
            exit 1
        fi
        if grep -Fx "$fonts" missing-configs.txt || grep '^/etc/fonts/' missing-configs.txt; then
            echo "OCCT loaded the missing file or switched to host configuration" >&2
            exit 1
        fi
        if ! grep -Fx "$tmp/sdk/etc/fonts/conf.d" missing-configs.txt; then
            echo "Fontconfig recovery did not use the SDK's conf.d" >&2
            exit 1
        fi
        mv "$fonts.aside" "$fonts"
        # fc-match can succeed using fallback fonts even when fonts.conf is missing.
        "$bin/fc-conflist" > configs.txt
        if ! grep -F "+ $tmp/sdk/etc/fonts/fonts.conf:" configs.txt; then
            echo "Fontconfig did not load $tmp/sdk/etc/fonts/fonts.conf" >&2
            exit 1
        fi
        "$bin/fc-match" sans
        check_pkg_config expat fontconfig freetype2 zlib
        python3 -I -B -c 'import ctypes; ctypes.CDLL("./sdk/lib/libTKOpenGl.so")'
        ;;
    proj-gdal)
        check_pkg_config zlib liblzma expat libtiff-4 libzstd sqlite3 geos libcurl proj gdal
        check_gis_scripts
        check_gdal_prefix
        check_cmake curl
        GDAL_DATA="$("$bin/gdal-config" --datadir)"
        export GDAL_DATA
        python3 -I -B - <<'PY'
import ctypes as c
from pathlib import Path

sdk = Path("sdk").resolve()
find = c.CDLL(str(sdk / "lib/libgdal.so")).CPLFindFile
find.argtypes = [c.c_char_p, c.c_char_p]
find.restype = c.c_char_p
actual = find(b"gdal", b"header.dxf")
if not actual or Path(actual.decode()).resolve(strict=True) != sdk / "share/gdal/header.dxf":
    raise SystemExit(f"GDAL_DATA did not select the moved header.dxf: {actual!r}")
PY
        # Verify PROJ finds its sibling data directory automatically (without PROJ_DATA/PROJ_LIB).
        XDG_DATA_HOME="$tmp/empty-xdg" "$bin/projinfo" --searchpaths > proj-searchpaths.txt
        grep -Fx "$tmp/sdk/share/proj" proj-searchpaths.txt
        if grep -Fx "$original/share/proj" proj-searchpaths.txt; then
            echo "PROJ search paths unexpectedly included original SDK $original/share/proj" >&2
            exit 1
        fi
        XDG_DATA_HOME="$tmp/empty-xdg" python3 -I -B - <<'PY'
import ctypes as c
from pathlib import Path

sdk = Path("sdk").resolve()
lib = c.CDLL(str(sdk / "lib/libproj.so"))
lib.proj_context_create.restype = c.c_void_p
lib.proj_context_destroy.argtypes = [c.c_void_p]
lib.proj_context_get_database_path.argtypes = [c.c_void_p]
lib.proj_context_get_database_path.restype = c.c_char_p
ctx = lib.proj_context_create()
try:
    actual = lib.proj_context_get_database_path(ctx)
finally:
    lib.proj_context_destroy(ctx)
expected = sdk / "share/proj/proj.db"
if not actual or Path(actual.decode()).resolve(strict=True) != expected:
    raise SystemExit(f"PROJ did not resolve sibling proj.db: got {actual!r}, expected {expected}")
PY
        XDG_DATA_HOME="$tmp/empty-xdg" "$bin/projinfo" EPSG:3857 >/dev/null
        printf '2 1\n' | XDG_DATA_HOME="$tmp/empty-xdg" "$bin/cs2cs" EPSG:4326 EPSG:3857 \
            | diff -u <(printf '111319.49\t222684.21 0.00\n') -
        # Negative control: moving the sibling proj.db aside must break CRS lookup
        # and transformation rather than falling back to the original install or host.
        mv "$tmp/sdk/share/proj/proj.db" "$tmp/sdk/share/proj/proj.db.aside"
        if XDG_DATA_HOME="$tmp/empty-xdg" "$bin/projinfo" EPSG:3857 >/dev/null 2>proj-missing.err; then
            echo "projinfo unexpectedly succeeded without sibling proj.db" >&2
            exit 1
        fi
        grep -Fq "Cannot find proj.db" proj-missing.err
        if printf '2 1\n' | XDG_DATA_HOME="$tmp/empty-xdg" "$bin/cs2cs" EPSG:4326 EPSG:3857 >/dev/null 2>cs2cs-missing.err; then
            echo "cs2cs unexpectedly succeeded without sibling proj.db" >&2
            exit 1
        fi
        grep -Fq "Cannot find proj.db" cs2cs-missing.err
        mv "$tmp/sdk/share/proj/proj.db.aside" "$tmp/sdk/share/proj/proj.db"
        echo '{"type":"Feature","geometry":{"type":"Point","coordinates":[1,2]},"properties":{}}' > point.geojson
        "$bin/ogr2ogr" -f GPKG -t_srs EPSG:3857 -lco SPATIAL_INDEX=YES point.gpkg point.geojson
        [[ "$("$bin/sqlite3" point.gpkg 'SELECT count(*) FROM rtree_point_geom WHERE minx BETWEEN 111319 AND 111320 AND miny BETWEEN 222684 AND 222685')" == 1 ]]
        ;;
    openusd-native)
        mkdir tools
        cp -a "${original%/*}/tools/"{include,lib} tools/
        check_cmake fallback -DPXR_FIND_TBB_IN_CONFIG=OFF
        check_cmake discovery
        printf '#usda 1.0\ndef Xform "World" {}\n' > test.usda
        "$bin/usdcat" test.usda -o test.usdc
        "$bin/usdcat" test.usdc -o roundtrip.usda
        grep -F 'def Xform "World"' roundtrip.usda
        ;;
    lldb-dap)
        unset PYTHONHOME PYTHONPATH
        export PYTHONDONTWRITEBYTECODE=1
        "$bin/lldb" --version
        "$bin/lldb-dap" --version
        # Check actual script execution. LLDB can exit successfully after a
        # Python exception, so require an exact result from the copied SDK.
        "$bin/lldb" -b -o 'script import os, sys, lzma, zlib, pyexpat, lldb' \
            -o 'script print(os.path.realpath(sys.prefix), lzma.decompress(lzma.compress(b"ok")), zlib.ZLIB_RUNTIME_VERSION, pyexpat.EXPAT_VERSION)' \
            -o quit > lldb.out
        grep -Fx "$tmp/sdk b'ok' 1.4 expat_2.11.0" lldb.out
        ;;
    vkval)
        python3 -I -B - "$original" <<'PYVKVAL'
import ctypes as c
import json
import os
from pathlib import Path
import pwd
import sys

original = sys.argv[1].rstrip("/")
sdk = Path("sdk").resolve()
receipt = json.loads((sdk / "build-receipt.json").read_text(encoding="utf-8"))
manifest_path = sdk / "usr/share/vulkan/explicit_layer.d/VkLayer_khronos_validation.json"
so_path = sdk / "usr/lib/x86_64-linux-gnu/libVkLayer_khronos_validation.so"
if not manifest_path.is_file():
    raise SystemExit(f"Missing layer manifest: {manifest_path}")
if not so_path.is_file():
    raise SystemExit(f"Missing layer shared library: {so_path}")

manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
layer = manifest.get("layer", {})
if layer.get("name") != "VK_LAYER_KHRONOS_validation":
    raise SystemExit(f"Unexpected layer name: {layer.get('name')!r}")
expected_rel = "../../../lib/x86_64-linux-gnu/libVkLayer_khronos_validation.so"
if layer.get("library_path") != expected_rel:
    raise SystemExit(f"Expected relative library_path {expected_rel!r}, got {layer.get('library_path')!r}")
resolved_lib = (manifest_path.parent / layer["library_path"]).resolve(strict=True)
if resolved_lib != so_path.resolve(strict=True):
    raise SystemExit(f"Relative library_path resolved to {resolved_lib}, expected {so_path}")
expected_api = ".".join(receipt["version"].split(".")[:3])
if layer.get("api_version") != expected_api:
    raise SystemExit(f"Manifest api_version {layer.get('api_version')!r} != {expected_api!r}")

try:
    user = pwd.getpwuid(os.getuid()).pw_name
except KeyError:
    user = os.environ.get("USER", "")
home = str(Path.home()).rstrip("/")
markers = ["/home/", "/Users/", "bs-sdk-build", "bs-target", "/worktrees/", "/.cache/"]
if home and home != "/":
    markers.append(home)
if original and original != "/" and original != "/opt/broadsword-sdk/tools/vkval/root":
    markers.append(original)
if user and user not in {"bin", "dev", "etc", "include", "lib", "local", "opt", "proc", "run", "sbin", "share", "sys", "tmp", "usr", "var"}:
    markers.append(f"/{user}/")

manifest_text = manifest_path.read_text(encoding="utf-8")
leaked_json = [m for m in markers if m in manifest_text]
if leaked_json:
    raise SystemExit(f"Layer manifest leaked host path marker(s): {leaked_json!r}")
so_bytes = so_path.read_bytes()
leaked_so = [m for m in markers if m.encode("utf-8") in so_bytes]
if leaked_so:
    raise SystemExit(f"Layer binary leaked host path marker(s): {leaked_so!r}")

lib = c.CDLL(str(so_path))
for symbol in ("vkNegotiateLoaderLayerInterfaceVersion", "vkGetInstanceProcAddr", "vkGetDeviceProcAddr"):
    if not hasattr(lib, symbol):
        raise SystemExit(f"Missing required Vulkan layer entry point: {symbol}")
PYVKVAL
        if command -v vulkaninfo >/dev/null 2>&1; then
            # Load strictly from the relocated copy without LD_LIBRARY_PATH to prove
            # relative library_path resolution works anywhere on disk, and verify
            # validation + sync-validation actually activate.
            VK_ADD_LAYER_PATH="$tmp/sdk/usr/share/vulkan/explicit_layer.d" \
            VK_INSTANCE_LAYERS="VK_LAYER_KHRONOS_validation" \
            VK_KHRONOS_VALIDATION_VALIDATE_SYNC="1" \
            VK_KHRONOS_VALIDATION_DEBUG_ACTION="VK_DBG_LAYER_ACTION_LOG_MSG" \
            VK_KHRONOS_VALIDATION_LOG_FILENAME="stdout" \
            VK_KHRONOS_VALIDATION_REPORT_FLAGS="info,warn,error" \
            VK_LOADER_DEBUG=layer \
                vulkaninfo --summary >"$tmp/vkval.out" 2>"$tmp/vkval.err"
            grep -Fq "$tmp/sdk/usr/lib/x86_64-linux-gnu/libVkLayer_khronos_validation.so" "$tmp/vkval.err"
            grep -Fq "VK_LAYER_KHRONOS_validation" "$tmp/vkval.out"
            grep -Fq "Khronos Validation Layer Active" "$tmp/vkval.out"
            grep -Fq "VK_VALIDATION_FEATURE_ENABLE_SYNCHRONIZATION_VALIDATION_EXT" "$tmp/vkval.out"
            if grep -Fq "$original" "$tmp/vkval.err"; then
                echo "Relocated vkval unexpectedly loaded original path $original" >&2
                exit 1
            fi
        else
            echo "vkval: vulkaninfo not found on PATH; skipping live Vulkan loader and validation checks (static checks passed)" >&2
        fi
        ;;
    *) echo "Unknown SDK $pkg" >&2; exit 1 ;;
esac
echo "$pkg relocation passed"
