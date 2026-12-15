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

## OpenColorIO apps

The [OpenColorIO build](build-opencolorio.sh) keeps the command-line tools
and uses OpenEXR for image I/O. It disables discovery of OpenGL, GLEW and
GLUT even on hosts with their development headers. This omits the optional
`ociodisplay` preview and the GL modes of `ocioconvert` and `ociochecklut`.
Those modes would add display libraries outside OpenColorIO's ELF allow-list.
Forge's color bridge loads `libOpenColorIO` directly.

The `apps` array in `build-receipt.json` lists the executables installed in
`bin/`. The three `CMAKE_DISABLE_FIND_PACKAGE_*` entries in `configure_flags`
record how the build disabled GL support.

## Checking an installed SDK

From the repository root, run the read-only audit on one package directory.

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
