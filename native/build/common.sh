#!/usr/bin/env bash
# Shared helper library for Broadsword Linux x86_64 native SDK source builds.
# Sourced by native/build/build-*.sh and native/build/fetch-*.sh.

set -euo pipefail

BS_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BS_REPO_ROOT="$(cd "$BS_SCRIPT_DIR/../.." && pwd)"

BROADSWORD_SDK_CACHE="${BROADSWORD_SDK_CACHE:-$HOME/.cache/bs-sdk-src}"
BROADSWORD_SDK_BUILD="${BROADSWORD_SDK_BUILD:-$HOME/.cache/bs-sdk-build}"
BROADSWORD_SDK_PREFIX="${BROADSWORD_SDK_PREFIX:-$HOME/.local/share/broadsword-sdk}"
BROADSWORD_HEAVY_LOCK="${BROADSWORD_HEAVY_LOCK:-$HOME/.cache/bs-locks/heavy-build.lock}"
BROADSWORD_MIN_MEM_MB="${BROADSWORD_MIN_MEM_MB:-3000}"

BS_NEUTRAL_BUILD_ROOT="/opt/broadsword-build"
BS_NEUTRAL_SDK_PREFIX="/opt/broadsword-sdk"
BS_NEUTRAL_TOOLS="${BS_NEUTRAL_SDK_PREFIX}/tools"

BS_TOOLS="${BROADSWORD_SDK_PREFIX%/}/tools"
BS_BASE_CFLAGS="${CFLAGS:-}"
BS_BASE_CXXFLAGS="${CXXFLAGS:-}"
BS_PREFIX_MAPS=""
BS_AUTOCONF_CFLAGS=""
BS_AUTOCONF_CXXFLAGS=""

BS_VERIFY_IDENTITY=0
BS_CHECK_ONLY=0
BS_NO_DOWNLOAD=0
BS_FORCE_BUILD=0
BS_RECEIPT_APPS=0
BS_JOBS_OVERRIDE=""

BS_MISSING_ITEMS=()
BS_MISSING_APT=()
BS_SOURCES_JSON_ITEMS=()
BS_PATCHES=()

bs_log() {
    printf '[%s] %s\n' "${PKG_ID:-broadsword-sdk}" "$*"
}

bs_warn() {
    printf '[%s] WARNING: %s\n' "${PKG_ID:-broadsword-sdk}" "$*" >&2
}

bs_die() {
    printf '[%s] ERROR: %s\n' "${PKG_ID:-broadsword-sdk}" "$*" >&2
    exit 1
}

bs_usage() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Build or preflight-check ${PKG_ID:-sdk} ${PKG_VERSION:-} for Linux x86_64.

Options:
  --verify-identity  Check the installed receipt and files offline (use alone).
  --check         Preflight only: verify tools/libs, verify pinned source SHA-256,
                  print configure flags, and exit without compiling.
  --no-download   Do not download missing sources (fail if not already in cache).
  -j, --jobs N    Override parallel build jobs (default: ${DEFAULT_JOBS:-4}).
  --force         Rebuild even if install prefix and build-receipt.json exist.
  -h, --help      Show this help message.

Environment overrides:
  BROADSWORD_SDK_CACHE   Source archive cache   (default: \$HOME/.cache/bs-sdk-src)
  BROADSWORD_SDK_BUILD   Out-of-tree build dir  (default: \$HOME/.cache/bs-sdk-build)
  BROADSWORD_SDK_PREFIX  SDK install root       (default: \$HOME/.local/share/broadsword-sdk)
  BROADSWORD_HEAVY_LOCK  Heavy-compile flock    (default: \$HOME/.cache/bs-locks/heavy-build.lock)
  BROADSWORD_SDK_MIRROR  Optional local mirror directory for pinned archives
  BROADSWORD_BUILD_JOBS  Override default parallel jobs
  BROADSWORD_MIN_MEM_MB  Minimum available RAM in MB before compile (default: 3000)
EOF
}

bs_parse_args() {
    if [[ $# -eq 1 && $1 == --verify-identity ]]; then
        # Read pins from this recipe without putting the SDK under test on PATH.
        BS_VERIFY_IDENTITY=1
        BS_CHECK_ONLY=1
        shift
    else
        export PATH="$BS_TOOLS/bin:$PATH"
        export CMAKE_PREFIX_PATH="$BS_TOOLS${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"
        export PKG_CONFIG_PATH="$BS_TOOLS/lib/pkgconfig:$BS_TOOLS/share/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
    fi
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --check)
                BS_CHECK_ONLY=1
                shift
                ;;
            --no-download)
                BS_NO_DOWNLOAD=1
                shift
                ;;
            --force)
                BS_FORCE_BUILD=1
                shift
                ;;
            -j|--jobs)
                [[ $# -ge 2 ]] || bs_die "Missing value for $1"
                BS_JOBS_OVERRIDE="$2"
                shift 2
                ;;
            -h|--help)
                bs_usage
                exit 0
                ;;
            *)
                bs_die "Unknown argument: $1 (try --help)"
                ;;
        esac
    done

    if [[ -n "$BS_JOBS_OVERRIDE" ]]; then
        JOBS="$BS_JOBS_OVERRIDE"
    elif [[ -n "${BROADSWORD_BUILD_JOBS:-}" ]]; then
        JOBS="$BROADSWORD_BUILD_JOBS"
    else
        JOBS="${DEFAULT_JOBS:-4}"
    fi
    if ! [[ "$JOBS" =~ ^[1-9][0-9]*$ ]]; then
        bs_die "Invalid job count: $JOBS"
    fi

    BROADSWORD_SDK_BUILD="${BROADSWORD_SDK_BUILD%/}"
    BROADSWORD_SDK_PREFIX="${BROADSWORD_SDK_PREFIX%/}"
    BS_TOOLS="${BROADSWORD_SDK_PREFIX}/tools"

    INSTALL_PREFIX="${BROADSWORD_SDK_PREFIX}/${PKG_ID}-${PKG_VERSION}-linux-x86_64"
    BUILD_ROOT="${BROADSWORD_SDK_BUILD}/${PKG_ID}-${PKG_VERSION}"
    NEUTRAL_INSTALL_PREFIX="${BS_NEUTRAL_SDK_PREFIX}/${PKG_ID}-${PKG_VERSION}-linux-x86_64"
    NEUTRAL_BUILD_ROOT="${BS_NEUTRAL_BUILD_ROOT}/${PKG_ID}-${PKG_VERSION}"

    bs_init_prefix_maps
}

# Map machine-specific build and install paths to neutral canonical prefixes in
# compiled __FILE__ strings and DWARF metadata. GCC/Clang apply the last
# matching -ffile-prefix-map, so general parent roots come before specific ones.
bs_init_prefix_maps() {
    local maps=()
    if [[ -n "$BROADSWORD_SDK_BUILD" && "$BROADSWORD_SDK_BUILD" != "$BUILD_ROOT" ]]; then
        maps+=("-ffile-prefix-map=${BROADSWORD_SDK_BUILD}=${BS_NEUTRAL_BUILD_ROOT}")
    fi
    if [[ -n "$BROADSWORD_SDK_PREFIX" && "$BROADSWORD_SDK_PREFIX" != "$INSTALL_PREFIX" ]]; then
        maps+=("-ffile-prefix-map=${BROADSWORD_SDK_PREFIX}=${BS_NEUTRAL_SDK_PREFIX}")
    fi
    if [[ -n "$BS_TOOLS" && "$BS_TOOLS" != "$INSTALL_PREFIX" ]]; then
        maps+=("-ffile-prefix-map=${BS_TOOLS}=${BS_NEUTRAL_TOOLS}")
    fi
    maps+=(
        "-ffile-prefix-map=${INSTALL_PREFIX}=${NEUTRAL_INSTALL_PREFIX}"
        "-ffile-prefix-map=${BUILD_ROOT}=${NEUTRAL_BUILD_ROOT}"
    )
    BS_PREFIX_MAPS="${maps[*]}"
    BS_AUTOCONF_CFLAGS="${BS_BASE_CFLAGS:--g -O2} ${BS_PREFIX_MAPS}"
    BS_AUTOCONF_CXXFLAGS="${BS_BASE_CXXFLAGS:--g -O2} ${BS_PREFIX_MAPS}"
    export CFLAGS="${BS_BASE_CFLAGS:+${BS_BASE_CFLAGS} }${BS_PREFIX_MAPS}"
    export CXXFLAGS="${BS_BASE_CXXFLAGS:+${BS_BASE_CXXFLAGS} }${BS_PREFIX_MAPS}"
}

bs_add_missing() {
    local desc="$1"
    local apt_pkg="$2"
    BS_MISSING_ITEMS+=("$desc")
    local existing
    for existing in "${BS_MISSING_APT[@]:-}"; do
        if [[ "$existing" == "$apt_pkg" ]]; then
            return 0
        fi
    done
    BS_MISSING_APT+=("$apt_pkg")
}

bs_require_cmd() {
    local cmd="$1"
    local apt_pkg="$2"
    if ! command -v "$cmd" >/dev/null 2>&1; then
        bs_add_missing "command '$cmd'" "$apt_pkg"
    fi
}

bs_require_pkg_config() {
    if (( BS_VERIFY_IDENTITY )); then return 0; fi
    local pc_name="$1"
    local apt_pkg="$2"
    local min_ver="${3:-}"
    if ! command -v pkg-config >/dev/null 2>&1; then
        bs_add_missing "pkg-config module '$pc_name' (pkg-config missing)" "$apt_pkg"
        return 0
    fi
    if ! pkg-config --exists "$pc_name" 2>/dev/null; then
        bs_add_missing "pkg-config '$pc_name'" "$apt_pkg"
        return 0
    fi
    if [[ -n "$min_ver" ]] && ! pkg-config --atleast-version="$min_ver" "$pc_name" 2>/dev/null; then
        local found
        found="$(pkg-config --modversion "$pc_name" 2>/dev/null || echo unknown)"
        bs_add_missing "pkg-config '$pc_name' >= $min_ver (found $found)" "$apt_pkg"
    fi
}

bs_require_header() {
    local rel_header="$1"
    local apt_pkg="$2"
    local candidate
    for candidate in \
        "$BS_TOOLS/include/${rel_header}" \
        "/usr/include/${rel_header}" \
        "/usr/include/x86_64-linux-gnu/${rel_header}" \
        "/usr/local/include/${rel_header}"; do
        if [[ -f "$candidate" ]]; then
            return 0
        fi
    done
    bs_add_missing "header <${rel_header}>" "$apt_pkg"
}

bs_require_cmake_or_header() {
    local cmake_name="$1"
    local rel_header="$2"
    local apt_pkg="$3"
    local dir
    for dir in \
        "$BS_TOOLS/lib/cmake/${cmake_name}" \
        "/usr/lib/x86_64-linux-gnu/cmake/${cmake_name}" \
        "/usr/lib/cmake/${cmake_name}" \
        "/usr/share/cmake/${cmake_name}" \
        "/usr/local/lib/cmake/${cmake_name}"; do
        if [[ -d "$dir" ]]; then
            return 0
        fi
    done
    bs_require_header "$rel_header" "$apt_pkg"
}

bs_check_preflight_deps() {
    if (( BS_VERIFY_IDENTITY )); then return 0; fi
    bs_require_cmd readelf binutils
    bs_require_cmd ldd libc-bin
    if [[ ${#BS_MISSING_ITEMS[@]} -eq 0 ]]; then
        bs_log "Preflight tools/libs: OK"
        return 0
    fi
    bs_warn "Missing required system tools/libraries:"
    local item
    for item in "${BS_MISSING_ITEMS[@]}"; do
        printf '  - %s\n' "$item" >&2
    done
    printf '\nInstall required Ubuntu packages (script never installs automatically):\n' >&2
    printf '  sudo apt-get update && sudo apt-get install -y %s\n\n' "${BS_MISSING_APT[*]}" >&2
    return 1
}

bs_available_mem_mb() {
    free -m | awk '/^Mem:/ {print $7}'
}

bs_check_memory() {
    if (( BS_VERIFY_IDENTITY )); then return 0; fi
    local avail
    while :; do
        avail="$(bs_available_mem_mb)"
        [[ "$avail" =~ ^[0-9]+$ ]] || bs_die "Could not determine available memory from free -m"
        bs_log "Available memory: ${avail} MB (minimum for build: ${BROADSWORD_MIN_MEM_MB} MB)"
        if (( avail >= BROADSWORD_MIN_MEM_MB )); then
            return 0
        fi
        bs_warn "Below memory threshold for building"
        if (( BS_CHECK_ONLY )); then
            return 0
        fi
        sleep 15
    done
}

bs_find_mirror_file() {
    local rel_path="$1"
    if [[ -n "${BROADSWORD_SDK_MIRROR:-}" && -f "${BROADSWORD_SDK_MIRROR}/${rel_path}" ]]; then
        printf '%s\n' "${BROADSWORD_SDK_MIRROR}/${rel_path}"
        return 0
    fi
    if [[ -f "${BS_REPO_ROOT}/sdk-mirror/${rel_path}" ]]; then
        printf '%s\n' "${BS_REPO_ROOT}/sdk-mirror/${rel_path}"
        return 0
    fi
    if command -v git >/dev/null 2>&1; then
        local common_git_dir
        common_git_dir="$(git -C "$BS_REPO_ROOT" rev-parse --git-common-dir 2>/dev/null || true)"
        if [[ -n "$common_git_dir" ]]; then
            local main_root
            main_root="$(cd "$BS_REPO_ROOT" && cd "$common_git_dir/.." && pwd)"
            if [[ -f "${main_root}/sdk-mirror/${rel_path}" ]]; then
                printf '%s\n' "${main_root}/sdk-mirror/${rel_path}"
                return 0
            fi
        fi
    fi
    return 1
}

bs_verify_sha256() {
    local file="$1"
    local expected="$2"
    local actual
    actual="$(sha256sum "$file" | awk '{print $1}')"
    if [[ "$actual" != "$expected" ]]; then
        bs_warn "SHA-256 mismatch for $file"
        bs_warn "  expected: $expected"
        bs_warn "  actual:   $actual"
        return 1
    fi
    return 0
}

bs_fetch_source() {
    local filename="$1"
    local url="$2"
    local expected_sha="$3"
    local mirror_rel="${4:-}"

    if (( BS_VERIFY_IDENTITY )); then
        BS_SOURCES_JSON_ITEMS+=("${filename}|${url}|${expected_sha}")
        return 0
    fi

    mkdir -p "$BROADSWORD_SDK_CACHE"
    local dest="${BROADSWORD_SDK_CACHE}/${filename}"

    if [[ -f "$dest" ]]; then
        if bs_verify_sha256 "$dest" "$expected_sha"; then
            bs_log "Source verified (cached): ${filename} (${expected_sha})"
            BS_SOURCES_JSON_ITEMS+=("${filename}|${url}|${expected_sha}")
            return 0
        fi
        bs_warn "Removing corrupted cached archive: $dest"
        rm -f "$dest"
    fi

    if [[ -n "$mirror_rel" ]]; then
        local mirror_path
        if mirror_path="$(bs_find_mirror_file "$mirror_rel")"; then
            if bs_verify_sha256 "$mirror_path" "$expected_sha"; then
                local tmp_copy="${dest}.part.$$"
                cp "$mirror_path" "$tmp_copy"
                mv -f "$tmp_copy" "$dest"
                bs_log "Source verified (local mirror): ${filename} (${expected_sha})"
                BS_SOURCES_JSON_ITEMS+=("${filename}|${url}|${expected_sha}")
                return 0
            fi
            bs_warn "Local mirror file failed SHA-256 check, ignoring: $mirror_path"
        fi
    fi

    if [[ "$BS_NO_DOWNLOAD" -eq 1 ]]; then
        bs_die "Source not cached and --no-download set: ${filename} (expected ${expected_sha} from ${url})"
    fi

    command -v curl >/dev/null 2>&1 || bs_die "curl is required to download ${url}"
    bs_log "Downloading ${filename} from ${url} ..."
    local tmp_dl="${dest}.part.$$"
    rm -f "$tmp_dl"
    curl -fL --retry 3 --retry-delay 2 "$url" -o "$tmp_dl"
    if ! bs_verify_sha256 "$tmp_dl" "$expected_sha"; then
        rm -f "$tmp_dl"
        bs_die "Downloaded file failed SHA-256 verification: ${url}"
    fi
    mv -f "$tmp_dl" "$dest"
    bs_log "Source verified (downloaded): ${filename} (${expected_sha})"
    BS_SOURCES_JSON_ITEMS+=("${filename}|${url}|${expected_sha}")
}

# Private build tool only. Never install or link patchelf into an SDK.
BS_PATCHELF="$BROADSWORD_SDK_BUILD/tools-1/patchelf-0.18.0/src/patchelf"
bs_require_bootstrap() {
    if (( BS_VERIFY_IDENTITY )); then return 0; fi
    [[ -x "$BS_PATCHELF" ]] || bs_die "Run build-tools.sh first to build private patchelf"
}

bs_fetch_patchelf() {
    bs_fetch_source patchelf-0.18.0.tar.bz2 \
        https://github.com/NixOS/patchelf/releases/download/0.18.0/patchelf-0.18.0.tar.bz2 \
        1952b2a782ba576279c211ee942e341748fdb44997f704dd53def46cd055470b
}

bs_build_patchelf() (
    bs_check_memory
    cd "$BUILD_ROOT"
    tar -xf "$BROADSWORD_SDK_CACHE/patchelf-0.18.0.tar.bz2"
    cd patchelf-0.18.0
    CFLAGS="$BS_AUTOCONF_CFLAGS" CXXFLAGS="$BS_AUTOCONF_CXXFLAGS" ./configure
    make -C src -j"$JOBS"
    src/patchelf --version
)

bs_print_plan() {
    # All recipes reach this point after declaring their sources and patches.
    if (( BS_VERIFY_IDENTITY )); then
        BS_RCPT_PATCHES="$(printf '%s\n' "${BS_PATCHES[@]}")" \
        exec python3 -I -B "$BS_SCRIPT_DIR/sdk_identity.py" "$0" "$PKG_ID" "$PKG_VERSION" \
            "$INSTALL_PREFIX" "${BS_SOURCES_JSON_ITEMS[@]}"
    fi
    bs_log "Package:        ${PKG_ID} ${PKG_VERSION} (${PKG_LICENSE}, ${PKG_LINKAGE})"
    bs_log "Install prefix: ${INSTALL_PREFIX}"
    bs_log "Build root:     ${BUILD_ROOT}"
    bs_log "Parallel jobs:  ${JOBS}"
    bs_log "Heavy lock:     ${BROADSWORD_HEAVY_LOCK}"
    if [[ ${#CONFIGURE_FLAGS[@]} -gt 0 ]]; then
        bs_log "Configure flags:"
        local flag
        for flag in "${CONFIGURE_FLAGS[@]}"; do
            printf '  %s\n' "$flag"
        done
    fi
}

# Hold the descriptor through configure, compile, install and receipt generation.
bs_acquire_build_lock() {
    mkdir -p "$(dirname "$BROADSWORD_HEAVY_LOCK")"
    bs_log "Acquiring heavy build lock: $BROADSWORD_HEAVY_LOCK"
    exec {BS_LOCK_FD}>"$BROADSWORD_HEAVY_LOCK"
    flock "$BS_LOCK_FD"
    bs_check_memory
}

# Only private versioned SDKs use this. The shared tools prefix is staged.
bs_clean_package() {
    [[ "$INSTALL_PREFIX" == "$BROADSWORD_SDK_PREFIX/$PKG_ID-$PKG_VERSION-linux-x86_64" &&
       "$BUILD_ROOT" == "$BROADSWORD_SDK_BUILD/$PKG_ID-$PKG_VERSION" ]] ||
        bs_die "Unexpected package directories"
    rm -rf -- "$BUILD_ROOT" "$INSTALL_PREFIX"
    mkdir -p "$BUILD_ROOT" "$INSTALL_PREFIX"
}

bs_utc_now() {
    date -u +"%Y-%m-%dT%H:%M:%SZ"
}

# Record the same pinned source in bootstrap and consumer receipts.
bs_fetch_tbb() {
    bs_fetch_source oneTBB-2022.3.0.tar.gz https://github.com/uxlfoundation/oneTBB/archive/refs/tags/v2022.3.0.tar.gz \
        01598a46c1162c27253a0de0236f520fd8ee8166e9ebb84a4243574f88e6e50a
}

# Carry the runtime and its optional allocator with each consumer. Dereference
# the SONAME symlinks so a copy works without the build-time tools directory.
bs_bundle_tbb() {
    mkdir -p "$INSTALL_PREFIX/share/licenses"
    cp -L "$BS_TOOLS/lib/libtbb.so.12" "$BS_TOOLS/lib/libtbbmalloc.so.2" "$INSTALL_PREFIX/lib/"
    cp "$BS_TOOLS/share/licenses/oneTBB.txt" "$INSTALL_PREFIX/share/licenses/"
}

bs_fix_rpaths() {
    python3 -I -B "$BS_SCRIPT_DIR/sdk_elf.py" "$1" --package "$PKG_ID" --patchelf "$BS_PATCHELF" >/dev/null ||
        bs_die "ELF relocation failed for $1"
}

bs_write_receipt() {
    bs_receipt write "$@"
    bs_log "Wrote receipt: ${INSTALL_PREFIX}/build-receipt.json"
}

bs_receipt() {
    local action="$1"
    shift
    local started_at="$1"
    local finished_at="$2"
    shift 2
    local flags=("$@")

    local sources_serialized=""
    local entry
    for entry in "${BS_SOURCES_JSON_ITEMS[@]}"; do
        sources_serialized+="${entry}"$'\n'
    done

    local flags_serialized=""
    local flag
    for flag in "${flags[@]}"; do
        flags_serialized+="${flag}"$'\n'
    done

    BS_RCPT_ACTION="$action" \
    BS_RCPT_ELF_SCRIPT="$BS_SCRIPT_DIR/sdk_elf.py" \
    BS_RCPT_PKG_ID="$PKG_ID" \
    BS_RCPT_PKG_VERSION="$PKG_VERSION" \
    BS_RCPT_PKG_LICENSE="$PKG_LICENSE" \
    BS_RCPT_PKG_LINKAGE="$PKG_LINKAGE" \
    BS_RCPT_INSTALL_PREFIX="$INSTALL_PREFIX" \
    BS_RCPT_BUILD_ROOT="$BUILD_ROOT" \
    BS_RCPT_SDK_BUILD="$BROADSWORD_SDK_BUILD" \
    BS_RCPT_SDK_PREFIX="$BROADSWORD_SDK_PREFIX" \
    BS_RCPT_TOOLS="$BS_TOOLS" \
    BS_RCPT_APPS="$BS_RECEIPT_APPS" \
    BS_RCPT_STARTED_AT="$started_at" \
    BS_RCPT_FINISHED_AT="$finished_at" \
    BS_RCPT_SOURCES="$sources_serialized" \
    BS_RCPT_PATCHES="$(printf '%s\n' "${BS_PATCHES[@]}")" \
    BS_RCPT_FLAGS="$flags_serialized" \
    python3 -I -B - <<'PY'
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

prefix = Path(os.environ["BS_RCPT_INSTALL_PREFIX"])
receipt_path = prefix / "build-receipt.json"

def tool_version(cmd):
    exe = shutil.which(cmd[0])
    if not exe:
        return None
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=10)
        return out.splitlines()[0].strip() if out.splitlines() else ""
    except Exception:
        return None

sources = []
for line in os.environ.get("BS_RCPT_SOURCES", "").splitlines():
    if not line.strip():
        continue
    name, url, sha256 = line.split("|", 2)
    sources.append({"name": name, "url": url, "sha256": sha256})

patches = []
for line in os.environ["BS_RCPT_PATCHES"].splitlines():
    name, sha256, archive = line.split("|", 2)
    patches.append({"name": name, "sha256": sha256, "applies_to": archive})
patch_info = {"patches": patches} if patches else {}

pkg_id = os.environ["BS_RCPT_PKG_ID"]
pkg_version = os.environ["BS_RCPT_PKG_VERSION"]
neutral_sdk_build = "/opt/broadsword-build"
neutral_sdk_prefix = "/opt/broadsword-sdk"
neutral_tools = f"{neutral_sdk_prefix}/tools"
neutral_build_root = f"{neutral_sdk_build}/{pkg_id}-{pkg_version}"
neutral_install_prefix = (
    neutral_tools if pkg_id == "tools"
    else f"{neutral_tools}/vkval/root" if pkg_id == "vkval"
    else f"{neutral_sdk_prefix}/{pkg_id}-{pkg_version}-linux-x86_64"
)

path_map_pairs = []
for src_key, dst in (
    ("BS_RCPT_BUILD_ROOT", neutral_build_root),
    ("BS_RCPT_INSTALL_PREFIX", neutral_install_prefix),
    ("BS_RCPT_TOOLS", neutral_tools),
    ("BS_RCPT_SDK_BUILD", neutral_sdk_build),
    ("BS_RCPT_SDK_PREFIX", neutral_sdk_prefix),
):
    src = os.environ.get(src_key, "").rstrip("/")
    if not src or src == dst:
        continue
    path_map_pairs.append((src, dst))
    real_src = os.path.realpath(src).rstrip("/")
    if real_src and real_src != src and real_src != dst:
        path_map_pairs.append((real_src, dst))
# Replace longest prefixes first so specific package/random dirs map cleanly.
seen_src = set()
ordered_maps = []
for src, dst in sorted(path_map_pairs, key=lambda pair: len(pair[0]), reverse=True):
    if src not in seen_src:
        seen_src.add(src)
        ordered_maps.append((src, dst))

def neutralize_flag(flag: str) -> str:
    for src, dst in ordered_maps:
        flag = flag.replace(src, dst)
    return flag

configure_flags = [
    neutralize_flag(line) for line in os.environ.get("BS_RCPT_FLAGS", "").splitlines() if line != ""
]

sys.path.insert(0, str(Path(os.environ["BS_RCPT_ELF_SCRIPT"]).parent))
from sdk_identity import installed_files

files = installed_files(prefix, os.environ["BS_RCPT_PKG_ID"])

app_inventory = {}
if os.environ["BS_RCPT_APPS"] == "1":
    app_inventory["apps"] = sorted(
        path.name for path in (prefix / "bin").glob("*")
        if not path.is_symlink() and path.is_file() and path.stat().st_mode & 0o111
    )

if os.environ["BS_RCPT_ACTION"] == "verify":
    try:
        previous = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"Receipt verify failed: {exc}", file=sys.stderr)
        sys.exit(1)
    expected = {
        "package": os.environ["BS_RCPT_PKG_ID"],
        "version": os.environ["BS_RCPT_PKG_VERSION"],
        "license": os.environ["BS_RCPT_PKG_LICENSE"],
        "linkage": os.environ["BS_RCPT_PKG_LINKAGE"],
        "configure_flags": configure_flags,
        "sources": sources,
        **patch_info,
        "files": files,
        "file_count": len(files),
        **app_inventory,
    }
    if not isinstance(previous, dict) or not previous.get("elf"):
        print("Receipt verify mismatch: missing or invalid elf section", file=sys.stderr)
        sys.exit(1)
    mismatches = [k for k, v in expected.items() if previous.get(k) != v]
    if mismatches:
        print(f"Receipt verify mismatch: {', '.join(mismatches)}", file=sys.stderr)
        sys.exit(1)
    sys.exit(0)

# Read back the installed dynamic tables independently of any repair step.
audit = json.loads(subprocess.check_output([
    sys.executable, "-I", "-B", os.environ["BS_RCPT_ELF_SCRIPT"], prefix,
    "--package", os.environ["BS_RCPT_PKG_ID"],
]))

primary = sources[0] if sources else {"url": "", "sha256": ""}
receipt = {
    "schema_version": 1,
    "package": os.environ["BS_RCPT_PKG_ID"],
    "version": os.environ["BS_RCPT_PKG_VERSION"],
    "platform": "linux-x86_64",
    "license": os.environ["BS_RCPT_PKG_LICENSE"],
    "linkage": os.environ["BS_RCPT_PKG_LINKAGE"],
    "source_url": primary["url"],
    "sha256": primary["sha256"],
    "sources": sources,
    **patch_info,
    "configure_flags": configure_flags,
    "toolchain": {
        "cc": tool_version(["gcc", "--version"]),
        "cxx": tool_version(["g++", "--version"]),
        "clang": tool_version(["clang", "--version"]),
        "cmake": tool_version(["cmake", "--version"]),
        "ninja": tool_version(["ninja", "--version"]),
        "make": tool_version(["make", "--version"]),
        "nasm": tool_version(["nasm", "--version"]),
        "ispc": tool_version(["ispc", "--version"]),
        "python3": tool_version(["python3", "--version"]),
        "kernel": platform.release(),
        "machine": platform.machine(),
    },
    "started_at": os.environ["BS_RCPT_STARTED_AT"],
    "finished_at": os.environ["BS_RCPT_FINISHED_AT"],
    "file_count": len(files),
    "files": files,
    **app_inventory,
    **audit,
}

tmp_receipt = prefix / "build-receipt.json.tmp"
tmp_receipt.write_text(json.dumps(receipt, indent=2, sort_keys=False) + "\n", encoding="utf-8")
tmp_receipt.replace(receipt_path)
PY
}

bs_should_skip_existing() {
    if [[ "$BS_FORCE_BUILD" -eq 0 && -f "$INSTALL_PREFIX/build-receipt.json" ]]; then
        if bs_receipt verify "" "" "${CONFIGURE_FLAGS[@]}"; then
            bs_log "Verified existing install against receipt. Pass --force to rebuild."
            return 0
        fi
        bs_warn "Installation or build inputs differ from receipt. Rebuilding."
    fi
    return 1
}

# These recipes run under the consumer's lock, in its clean build tree.
# Keep even transitive dependencies private to that SDK, including notices.
bs_build_runtime() (
    local source=$1 license=$2 name=$3 prefix=$4
    shift 4
    bs_check_memory
    cd "$BUILD_ROOT"
    tar -xf "$BROADSWORD_SDK_CACHE/$source.tar.xz"
    cmake -G Ninja -S "$source" -B "$name-build" -DCMAKE_BUILD_TYPE=Release \
        "-DCMAKE_INSTALL_PREFIX=$prefix" -DCMAKE_INSTALL_LIBDIR=lib '-DCMAKE_INSTALL_RPATH=$ORIGIN' "$@"
    cmake --build "$name-build" --parallel "$JOBS"
    CMAKE_BUILD_PARALLEL_LEVEL="$JOBS" ctest --test-dir "$name-build" --output-on-failure
    if [[ $name == liblzma ]]; then
        cmake --install "$name-build" --component liblzma_Runtime
        cmake --install "$name-build" --component liblzma_Development
    else
        cmake --install "$name-build"
    fi
    install -Dm644 "$source/$license" "$prefix/share/licenses/$name.txt"
)

# Run after the last install so builds that consume their own dependencies
# still see upstream metadata. DESTDIR can differ from the configured prefix.
bs_relocate_pkgconfig() {
    python3 -I -B - "$INSTALL_PREFIX/lib/pkgconfig" "$@" <<'PY'
import os
from pathlib import Path
import sys

directory, prefix, *modules = sys.argv[1:]
for module in modules:
    pc = Path(directory) / f"{module}.pc"
    lines = pc.read_text().split("\n")

    def assignment(key, value):
        matches = [i for i, line in enumerate(lines) if line.startswith(key)]
        if len(matches) != 1 or lines[matches[0]] != key + value:
            sys.exit(f"Expected exactly one {key + value!r} in {pc}")
        return matches[0]

    relative = "prefix=${pcfiledir}/../.."
    if module == "gdal":
        # GDAL defines flags before prefix. Move prefix ahead of them so
        # pkg-config can expand the references in declaration order.
        dep_prefix = os.environ.get("BS_GDAL_DEP_PREFIX", prefix)
        del lines[assignment("prefix=", "${CONFIG_INST_PREFIX}")]
        i = assignment("CONFIG_INST_PREFIX=", prefix)
        lines[i:i + 1] = [relative, "CONFIG_INST_PREFIX=${prefix}"]
        for key, value, replace_target in (
            ("CONFIG_INST_LIBS=", f"-L{prefix}/lib -lgdal", prefix),
            ("CONFIG_INST_CFLAGS=", f"-I{prefix}/include", prefix),
            ("CONFIG_INST_DATA=", f"{prefix}/share/gdal", prefix),
            ("Libs.private:", f" -ldl -L{dep_prefix}/lib -lsqlite3 -lexpat -lgeos_c -lcurl -lproj -lz -lstdc++ -lm", dep_prefix),
        ):
            i = assignment(key, value)
            lines[i] = lines[i].replace(replace_target, "${prefix}")
    else:
        lines[assignment("prefix=", prefix)] = relative
    text = "\n".join(lines)
    if prefix in text or (module == "gdal" and dep_prefix in text):
        sys.exit(f"Unexpected remaining install path in {pc}")
    pc.write_text(text)
PY
}

# Standalone entry point. SDKs also source the same recipes to build into
# their own clean prefixes without relying on a previous package install.
bs_runtime_main() {
    PKG_ID=$1 PKG_VERSION=$2 PKG_LICENSE=$3 PKG_LINKAGE=dynamic-permissive
    shift 3
    bs_parse_args "$@"
    local -n flags="${PKG_ID^^}_FLAGS"
    CONFIGURE_FLAGS=("${flags[@]}")
    bs_require_cmd gcc build-essential
    bs_require_cmd cmake cmake
    bs_require_cmd ninja ninja-build
    bs_require_cmd tar tar
    bs_require_cmd xz xz-utils
    bs_require_cmd python3 python3
    bs_check_preflight_deps
    "bs_fetch_$PKG_ID"
    bs_print_plan
    if (( BS_CHECK_ONLY )); then return 0; fi
    bs_acquire_build_lock
    if bs_should_skip_existing; then return 0; fi
    local started
    started="$(bs_utc_now)"
    bs_clean_package
    "bs_build_$PKG_ID" "$INSTALL_PREFIX"
    bs_relocate_pkgconfig "$INSTALL_PREFIX" "${PKG_ID/xz/liblzma}"
    bs_write_receipt "$started" "$(bs_utc_now)" "${CONFIGURE_FLAGS[@]}"
}
