#!/usr/bin/env bash
# Orchestrate all Broadsword Linux x86_64 native SDK builds sequentially.
# Runs one heavy build at a time (each script also acquires heavy-build.lock).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

ALL_TARGETS=(
    "tools:build-tools.sh"
    "sdl3:build-sdl3.sh"
    "zlib:build-zlib.sh"
    "xz:build-xz.sh"
    "expat:build-expat.sh"
    "ffmpeg-lgpl:build-ffmpeg-lgpl.sh"
    "opencolorio:build-opencolorio.sh"
    "embree:build-embree.sh"
    "oidn:build-oidn.sh"
    "occt:build-occt.sh"
    "proj-gdal:build-proj-gdal.sh"
    "openusd-native:build-openusd-native.sh"
    "lldb-dap:fetch-lldb-dap.sh"
    "vkval:build-vkval.sh"
)

VERIFY_IDENTITY=0
CHECK_ONLY=0
NO_DOWNLOAD=0
FORCE_BUILD=0
JOBS_ARG=()
ONLY_LIST=""
SKIP_LIST=""

usage() {
    cat <<'EOF'
Usage: build-all.sh [OPTIONS]

Build or preflight-check all Linux x86_64 native SDKs sequentially.

Options:
  --verify-identity   Verify installed receipts and files offline, continuing after failures.
  --check             Run preflight checks on every selected SDK (no compilation).
  --no-download       Pass --no-download to each SDK script.
  --force             Pass --force to each SDK script.
  -j, --jobs N        Override parallel jobs for each SDK script.
  --only a,b,c        Comma-separated subset of package IDs to run.
  --skip a,b,c        Comma-separated package IDs to skip.
  -h, --help          Show this help message.

Package IDs:
  tools, sdl3, zlib, xz, expat, ffmpeg-lgpl, opencolorio, embree, oidn, occt, proj-gdal, openusd-native, lldb-dap, vkval
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --verify-identity)
            VERIFY_IDENTITY=1
            CHECK_ONLY=1
            shift
            ;;
        --check)
            CHECK_ONLY=1
            shift
            ;;
        --no-download)
            NO_DOWNLOAD=1
            shift
            ;;
        --force)
            FORCE_BUILD=1
            shift
            ;;
        -j|--jobs)
            [[ $# -ge 2 ]] || { echo "Missing value for $1" >&2; exit 1; }
            JOBS_ARG=("--jobs" "$2")
            shift 2
            ;;
        --only)
            [[ $# -ge 2 ]] || { echo "Missing value for $1" >&2; exit 1; }
            ONLY_LIST="$2"
            shift 2
            ;;
        --skip)
            [[ $# -ge 2 ]] || { echo "Missing value for $1" >&2; exit 1; }
            SKIP_LIST="$2"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown argument: $1 (try --help)" >&2
            exit 1
            ;;
    esac
done

list_contains() {
    local csv="$1"
    local needle="$2"
    [[ ",${csv}," == *",${needle},"* ]]
}

PASS_ARGS=()
if [[ "$CHECK_ONLY" -eq 1 ]]; then
    PASS_ARGS+=("--check")
fi
if [[ "$NO_DOWNLOAD" -eq 1 ]]; then
    PASS_ARGS+=("--no-download")
fi
if [[ "$FORCE_BUILD" -eq 1 ]]; then
    PASS_ARGS+=("--force")
fi
if [[ ${#JOBS_ARG[@]} -gt 0 ]]; then
    PASS_ARGS+=("${JOBS_ARG[@]}")
fi

if (( VERIFY_IDENTITY )); then
    if (( FORCE_BUILD || NO_DOWNLOAD || ${#JOBS_ARG[@]} )); then
        echo "[build-all] --verify-identity cannot be combined with --force, --no-download or -j/--jobs." >&2
        exit 1
    fi
    PASS_ARGS=(--verify-identity)
    for list in "$ONLY_LIST" "$SKIP_LIST"; do
        IFS=, read -ra requested <<< "$list"
        for pkg in "${requested[@]}"; do
            if [[ " ${ALL_TARGETS[*]} " != *" $pkg:"* ]]; then
                echo "[build-all] No matching SDKs for '$pkg'." >&2
                exit 1
            fi
        done
    done
fi

PASSED=()
FAILED=()

for entry in "${ALL_TARGETS[@]}"; do
    pkg="${entry%%:*}"
    script="${entry#*:}"
    if [[ -n "$ONLY_LIST" ]] && ! list_contains "$ONLY_LIST" "$pkg"; then
        continue
    fi
    if [[ -n "$SKIP_LIST" ]] && list_contains "$SKIP_LIST" "$pkg"; then
        continue
    fi

    printf '\n==================== %s (%s) ====================\n' "$pkg" "$script"
    if "${SCRIPT_DIR}/${script}" "${PASS_ARGS[@]}"; then
        PASSED+=("$pkg")
    else
        FAILED+=("$pkg")
        if [[ "$CHECK_ONLY" -eq 0 ]]; then
            echo "[build-all] Stopping on build failure in ${pkg}." >&2
            exit 1
        fi
    fi
done

printf '\n==================== SUMMARY ====================\n'
printf 'Passed (%d): %s\n' "${#PASSED[@]}" "${PASSED[*]:-none}"
printf 'Failed (%d): %s\n' "${#FAILED[@]}" "${FAILED[*]:-none}"

if (( VERIFY_IDENTITY && ${#PASSED[@]} + ${#FAILED[@]} == 0 )); then
    echo "[build-all] No matching SDKs to verify." >&2
    exit 1
fi
if [[ ${#FAILED[@]} -gt 0 ]]; then
    exit 1
fi
