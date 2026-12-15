#!/usr/bin/env bash
# Fetch and stage official upstream LLVM 23.1.7 Linux x86_64 release tarball (Apache-2.0-with-LLVM-exception)
# verified by pinned SHA-256. Exception to build-from-source per Lazlo's Linux SDK plan.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

PKG_ID="lldb-dap"
PKG_VERSION="23.1.7"
PKG_LICENSE="Apache-2.0-with-LLVM-exception"
PKG_LINKAGE="tool-process"
DEFAULT_JOBS=1

LLVM_ARCHIVE="LLVM-23.1.7-Linux-X64.tar.xz"
LLVM_URL="https://github.com/llvm/llvm-project/releases/download/llvmorg-23.1.7/LLVM-23.1.7-Linux-X64.tar.xz"
LLVM_SHA256="18d3b71c62d87d2593e10fb8043b2c7484f3467fd2628c0055ff4629bfe48d78"

bs_parse_args "$@"

CONFIGURE_FLAGS=(
    "prebuilt=official-llvm-release"
    "archive=${LLVM_ARCHIVE}"
    "extract=tar -xJf --strip-components=1"
)

bs_require_cmd tar tar
bs_require_cmd xz xz-utils
bs_require_cmd curl curl
bs_require_cmd sha256sum coreutils
bs_require_cmd python3 python3

preflight_ok=1
bs_check_preflight_deps || preflight_ok=0
bs_check_memory

# Note: LLVM-23.1.7-Linux-X64.tar.xz is ~2.01 GB. In --check --no-download mode,
# verify if cached or report uncached without downloading 2 GB automatically.
if [[ "$BS_CHECK_ONLY" -eq 1 && "$BS_NO_DOWNLOAD" -eq 1 && ! -f "${BROADSWORD_SDK_CACHE}/${LLVM_ARCHIVE}" ]]; then
    bs_log "Source not yet cached (--no-download): ${LLVM_ARCHIVE}"
    bs_log "  pinned URL:    ${LLVM_URL}"
    bs_log "  pinned SHA256: ${LLVM_SHA256}"
else
    bs_fetch_source "$LLVM_ARCHIVE" "$LLVM_URL" "$LLVM_SHA256"
fi
bs_print_plan

if [[ "$BS_CHECK_ONLY" -eq 1 ]]; then
    if [[ "$preflight_ok" -ne 1 ]]; then
        bs_die "Preflight check failed due to missing system packages."
    fi
    bs_log "Preflight check PASSED."
    exit 0
fi

[[ "$preflight_ok" -eq 1 ]] || bs_die "Install missing system packages before fetching."
bs_acquire_build_lock
if bs_should_skip_existing; then
    exit 0
fi

STARTED_AT="$(bs_utc_now)"
STAGE_TMP="${INSTALL_PREFIX}.staging.$$"
rm -rf "$STAGE_TMP"
mkdir -p "$STAGE_TMP" "$(dirname "$INSTALL_PREFIX")"

bs_log "Extracting ${LLVM_ARCHIVE} into ${STAGE_TMP}..."
bs_check_memory
tar -xJf "${BROADSWORD_SDK_CACHE}/${LLVM_ARCHIVE}" -C "$STAGE_TMP" --strip-components=1

for req_bin in bin/lldb-dap bin/lldb bin/lldb-server bin/clang++ bin/ld.lld; do
    if [[ ! -x "${STAGE_TMP}/${req_bin}" ]]; then
        rm -rf "$STAGE_TMP"
        bs_die "Expected executable missing from extracted LLVM release: ${req_bin}"
    fi
done

if command -v ldd >/dev/null 2>&1; then
    missing_libs="$(ldd "${STAGE_TMP}/bin/lldb-dap" "${STAGE_TMP}/bin/lldb-server" 2>/dev/null | grep 'not found' || true)"
    if [[ -n "$missing_libs" ]]; then
        bs_warn "Missing runtime shared libraries detected by ldd:"
        printf '%s\n' "$missing_libs" >&2
    fi
fi

rm -rf "$INSTALL_PREFIX"
mv "$STAGE_TMP" "$INSTALL_PREFIX"

FINISHED_AT="$(bs_utc_now)"
bs_write_receipt "$STARTED_AT" "$FINISHED_AT" "${CONFIGURE_FLAGS[@]}"
bs_log "LLVM 23.1.7 (lldb-dap) staging complete: ${INSTALL_PREFIX}"
