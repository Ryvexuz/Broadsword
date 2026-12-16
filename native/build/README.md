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

## pkg-config after relocation

Point `PKG_CONFIG_PATH` at the moved SDK's `lib/pkgconfig` directory.
The zlib, XZ, Expat, tools, PROJ/GDAL, OpenColorIO, SDL3 and OCCT modules
derive their prefix from `${pcfiledir}`. Rebuild with `--force` if a matching
receipt would otherwise reuse an older install with absolute prefixes.

For `proj` and `libcurl`, pkgconf also reads the system OpenSSL development
metadata through curl's `Requires.private`, even for shared compiler flags.
When isolating the search with `PKG_CONFIG_LIBDIR`, keep `openssl.pc`,
`libssl.pc` and `libcrypto.pc` available. The [relocation test](test-relocation.sh)
copies just those three files from the host into its temporary PROJ/GDAL
copy so the host cannot supply a missing SDK module.

## CMake and shell consumers after relocation

Move OpenUSD and `tools` together as siblings. Point `pxr_DIR` at the
directory containing `pxrConfig.cmake`. The config hints at the sibling
TBB package during normal discovery. With `PXR_FIND_TBB_IN_CONFIG=OFF`,
it uses `../tools/include` and OpenUSD's bundled `lib/libtbb.so.12`.
For curl, use `find_package(CURL CONFIG REQUIRED)` with the moved GIS
prefix on `CMAKE_PREFIX_PATH`. Both private zlib paths follow the config.
Avoid literal square brackets in CMake installation paths. The generated
target files use globs to locate their release imports.

Run `bin/gdal-config`, `bin/curl-config` and `bin/geos-config` from the
moved GIS install. For GDAL, set the data path before starting the consumer.

```bash
export GDAL_DATA="$("$gis/bin/gdal-config" --datadir)"
```

Here `gis` is the moved PROJ/GDAL prefix. [GDAL_DATA](https://gdal.org/en/stable/user/configoptions.html#general-options)
takes precedence over the fallback compiled into libgdal. The installed
`include/cpl_config.h` retains that same `GDAL_PREFIX` string literal.
Editing the header alone would leave the binary pointing to the old tree.
PROJ finds its sibling data directory automatically in this build.
[PROJ_DATA](https://proj.org/en/stable/usage/environmentvars.html#proj-data)
can select a different resource directory.

In Bash, run `source "$ocio/share/ocio/setup_ocio.sh"` with `ocio` set to
the moved OpenColorIO prefix. Bash's `BASH_SOURCE` identifies the sourced
file independently of the working directory. Rebuild these packages with
`--force` to replace old generated files.

## OCCT fonts after relocation

OCCT, direct users of the SDK's `libfontconfig` and the plain `bin/fc-*`
executables use the moved SDK's `etc/fonts/fonts.conf` by default. The
[Linux patch for Fontconfig 2.16.0](fontconfig-2.16.0-sdk.patch) uses
`dladdr` and `realpath` at library load time to locate `../etc/fonts`.
This resolves symlinks and keeps a relative `dlopen` or `LD_LIBRARY_PATH`
working even if the process changes directory before initializing Fontconfig.
The cached path stays valid for late lookups during exit. If the directory
is missing at lookup time, the compiled default is `/etc/fonts`. If only
`fonts.conf` is missing, Fontconfig reports the missing file and its
recovery configuration still reads the SDK's `conf.d`.

If any of `FONTCONFIG_FILE`, `FONTCONFIG_PATH` or `FONTCONFIG_SYSROOT` is
set, even to empty, Fontconfig bypasses the SDK directory and uses upstream
lookup. Set these variables before initialization. In Fontconfig 2.16.0
on Linux, an empty `FONTCONFIG_SYSROOT` resolves to the working directory.

`FONTCONFIG_FILE` names the main file (default `fonts.conf`). Relative names
and includes are searched in `FONTCONFIG_PATH` first, then in `/etc/fonts`.
Absolute filenames bypass the search path.

`FONTCONFIG_SYSROOT` supplies the initial root for a configuration.
`FcConfigSetSysRoot` replaces that root, as used by `fc-cache --sysroot`.
An active root bypasses the SDK directory. Fontconfig prepends the root to
search directories and absolute filenames, except when an absolute filename
already starts with the sysroot string. With no file or path override, it
loads `<sysroot>/etc/fonts/fonts.conf`. Clearing the root with
`FcConfigSetSysRoot(config, NULL)` restores the SDK default for subsequent
lookups unless one of the environment variables above is set.

The SDK configuration reads system fonts from `/usr/share/fonts` and uses
the user's XDG cache followed by `~/.fontconfig`. Its `fontconfig.pc`
exports SDK-relative `sysconfdir` and `confdir` and omits `cachedir` and
`localstatedir` because the SDK has no shared cache or `var` directory.

The OCCT build receipt lists the patch name, SHA-256 and target archive
under `patches`. The `sources` list identifies the pristine archives.
The OCCT relocation test uses `cc` to build a temporary
[Fontconfig probe](test-occt-fontconfig.c) against the moved SDK headers.
For an optional negative control on a host with `/etc/fonts/fonts.conf`,
set `OCCT_FONTCONFIG_CONTROL` to the absolute path of the saved W5C2
`libfontconfig.so.1.15.0` (commit `0ec3fca`). The test copies it into the
temporary SDK. That version finds the SDK config by absolute library path
but falls back to the host when loaded through a relative file symlink
before a directory change. The installed library must pass both lookups.

## OpenColorIO apps

The [OpenColorIO build](build-opencolorio.sh) keeps the command-line tools
and uses OpenEXR for image I/O. It disables discovery of OpenGL, GLEW and
GLUT even on hosts with their development headers. This omits the optional
`ociodisplay` preview and the GL modes of `ocioconvert` and `ociochecklut`.
Those modes would add display libraries outside OpenColorIO's ELF allow-list.
Forge's color bridge loads `libOpenColorIO` directly.

Only OpenColorIO records an `apps` array in `build-receipt.json`. It lists
regular executable files in `bin/` and excludes symlinks. The three
`CMAKE_DISABLE_FIND_PACKAGE_*` entries in `configure_flags` record how the
build disabled GL support.

## Checking an installed SDK

From the repository root, check the original install against its recipe.

```sh
native/build/build-all.sh --verify-identity --only proj-gdal
native/build/build-all.sh --verify-identity
```

The second command checks every recipe and returns nonzero if any check
fails. Use `--only` and `--skip` with comma-separated package IDs to select
recipes. Verification rejects unknown IDs and the build options `--force`,
`--no-download` and `-j`/`--jobs`.

Both commands read `BROADSWORD_SDK_PREFIX` (default
`~/.local/share/broadsword-sdk`) without downloading, building or running
installed binaries. The check compares the directory name, package, version,
platform, primary archive and full source list with the recipe. It compares
patch names, SHA-256 values and target archives in declaration order and
hashes each patch file beside the build script. It checks Linux manifest
pins where present and compares installed file hashes, modes
and symlink targets with the receipt. The shared `tools` receipt covers only
`bin`, `include`, `lib` and `share`.

The identity check leaves `license`, `linkage`, `configure_flags`, `apps` and
`elf` to the build reuse check. Before reusing an install, `bs_receipt verify`
compares the first three fields and any opted-in app list. It requires a
nonempty ELF result without rerunning the audit.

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
