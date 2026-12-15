#!/usr/bin/env bash
# Smoke-test a copy of one installed SDK. Usage: test-relocation.sh <prefix>
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
original="$(realpath "${1:?Expected installed SDK prefix}")"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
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
case "$pkg" in
    tools)
        "$bin/nasm" -v
        "$bin/ninja" --version
        ;;
    ffmpeg-lgpl)
        "$bin/ffmpeg" -v error -f lavfi -i testsrc2=size=128x96:rate=5 -frames:v 5 \
            -c:v libopenh264 -b:v 100k test.h264
        "$bin/ffmpeg" -v error -xerror -c:v libopenh264 -i test.h264 -f rawvideo -pix_fmt yuv420p test.yuv
        [[ "$(stat -c %s test.yuv)" -eq $((128*96*3/2*5)) ]]
        ;;
    opencolorio)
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
        export FONTCONFIG_FILE="$tmp/sdk/etc/fonts/fonts.conf" FONTCONFIG_PATH="$tmp/sdk/etc/fonts"
        "$bin/fc-match" sans
        python3 -I -B -c 'import ctypes; ctypes.CDLL("./sdk/lib/libTKOpenGl.so")'
        ;;
    proj-gdal)
        export GDAL_DATA="$tmp/sdk/share/gdal"
        "$bin/projinfo" --searchpaths
        "$bin/projinfo" EPSG:3857 >/dev/null
        echo '{"type":"Feature","geometry":{"type":"Point","coordinates":[1,2]},"properties":{}}' > point.geojson
        "$bin/ogr2ogr" -f GPKG -t_srs EPSG:3857 -lco SPATIAL_INDEX=YES point.gpkg point.geojson
        [[ "$("$bin/sqlite3" point.gpkg 'SELECT count(*) FROM rtree_point_geom WHERE minx BETWEEN 111319 AND 111320 AND miny BETWEEN 222684 AND 222685')" == 1 ]]
        ;;
    openusd-native)
        printf '#usda 1.0\ndef Xform "World" {}\n' > test.usda
        "$bin/usdcat" test.usda -o test.usdc
        "$bin/usdcat" test.usdc -o roundtrip.usda
        grep -F 'def Xform "World"' roundtrip.usda
        ;;
    lldb-dap)
        "$bin/lldb" --version
        "$bin/lldb-dap" --version
        ;;
    *) echo "Unknown SDK $pkg" >&2; exit 1 ;;
esac
echo "$pkg relocation passed"
