# Linux x86-64 SDKs

The Linux SDKs support Debian and Ubuntu with system OpenSSL 3. The
[PROJ/GDAL build](build-proj-gdal.sh) uses the distribution's development
package (`libssl-dev`) for curl. The OS supplies and updates `libssl.so.3`
and `libcrypto.so.3`. The SDK builds and ships no private OpenSSL copy.
Stock RHEL 8 provides OpenSSL 1.1.1 and lacks the required OpenSSL 3 libraries.

PROJ uses curl for remote transformation grids and GDAL uses it for HTTPS
datasets and range reads. The loader can require both OpenSSL libraries even
for offline commands. For HTTPS, curl looks for the system CA bundle at
`/etc/ssl/certs/ca-certificates.crt` and certificates in `/etc/ssl/certs`.
If the trust store is elsewhere, point the client at the maintained bundle
(for example, use `CURLOPT_CAINFO` with libcurl) and keep peer and hostname
verification enabled.

## Checking an installed SDK

From the repository root, check the original install against its recipe.

```sh
native/build/build-all.sh --verify-identity --only proj-gdal
native/build/build-all.sh --verify-identity
```

The second command checks every recipe and returns nonzero if any check
fails. Both commands read `BROADSWORD_SDK_PREFIX` (default
`~/.local/share/broadsword-sdk`) without downloading, building or running
installed binaries. The check compares the directory name, package, version,
platform, primary archive and full source list with the recipe. It checks
Linux manifest pins where present and compares installed file hashes, modes
and symlink targets with the receipt. The shared `tools` receipt covers only
`bin`, `include`, `lib` and `share`.

This detects stale installs and accidental substitutions. The receipt is
unsigned, so someone who can replace both the files and the receipt can
rewrite the file hashes.

For the separate read-only ELF audit, supply one package directory.

```sh
python3 -I -B native/build/sdk_elf.py ~/.local/share/broadsword-sdk/proj-gdal-9.9.0-3.13.3-linux-x86_64
```

[The audit](sdk_elf.py) checks each ELF's `DT_NEEDED` entries against `ldd`
with `LD_LIBRARY_PATH` and `LD_PRELOAD` unset. It checks direct and indirect
host libraries, including the loader, by SONAME and resolved directory.
The system directories are `/lib/x86_64-linux-gnu` and
`/usr/lib/x86_64-linux-gnu`. Libraries opened later with `dlopen` are
outside this check.

The common list covers glibc, the loader and the GNU C++ and GCC runtimes.
Only PROJ/GDAL adds OpenSSL 3, OCCT adds OpenGL and X11, and the LLDB
distribution adds GCC atomic and quad-precision support.

The allow-list was verified only on Ubuntu 26.04. Other Debian and Ubuntu
releases may need list updates because system libraries can have different
dependencies. The audit fails closed if `ldd` reports an unlisted host
library, even indirectly.

Builds supply the package ID and record `allowed_system_libraries` in new receipts.
`system_libraries` records the named host mappings seen by `ldd`. The audit
also checks the loader when printed as a bare path.

For a relocated copy, the audit trusts the package ID in `build-receipt.json`
and looks up its exceptions in the audit code. The directory can have any
name, so the audit cannot verify the ID from the path. A copied or edited
receipt can grant another SDK's exceptions by claiming its package ID.
