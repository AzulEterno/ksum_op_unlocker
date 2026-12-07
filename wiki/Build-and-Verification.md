# Build and verify OP Unlocker

Main source lives in `src/`. The `module/` directory contains metadata,
the installer, shell diagnostics and bundled tools. The `webui/` directory
contains the Vue and MIUIX application. The `native/` directory contains sources
for the native tools. Tests live in `tests/` and are excluded from the module ZIP
and its nested corresponding-source archive.

## Requirements

Use Python 3, Node.js **24+**, npm and host `jq`. ABL backend tests also require
the host Python `cryptography` package and OpenSSL.

## Generate the Android tools

Git ignores `src/module/bin/`. From a fresh clone, generate the five static
ARM64 Android API 31 tools before packaging. Set `TMP` to a user-owned temporary
directory and `ANDROID_SDK_ROOT` to the SDK containing both NDK versions.
The scripts use the Linux x86-64 NDK toolchains.

```sh
python3 build_native.py --ndk "$ANDROID_SDK_ROOT/ndk/29.0.14206865"
python3 build_jq.py --ndk "$ANDROID_SDK_ROOT/ndk/30.0.16248370"
```

`build_native.py` compiles `abl-inspect`, `fdtget`, `fdtput` and `mkdtimg` from
the sources in the repository. `build_jq.py` verifies the pinned jq 1.8.1
tarball's SHA-256, builds jq with its built-in Oniguruma and refreshes the
upstream license notices. To reuse a downloaded tarball, pass `--source`.

## Build from the repository root

```sh
npm --prefix src/webui ci
python3 build.py
```

The ZIP is written to `dist/op-unlocker-v<version>.zip`. Vite minifies JavaScript
and CSS, omits source maps and removes unused dependency exports.
The packager compacts runtime JSON, uses maximum ZIP compression and excludes
unused OpenSSL static archives/pkg-config metadata. These steps also apply with
`python3 build.py --skip-web-build` when reusing an already verified WebUI build.
The builder checks ZIP integrity, executable permissions and exact source/payload
identity. `SHA256SUMS.json` lists payload hashes. The module contains its
corresponding source archive, accessible from Settings, plus notices, licenses
and the wiki pages. Dependency versions are pinned in the lockfile.
The source ZIP retains readable original code, catalogs and build recipes without
duplicating compiled executables/shared libraries from the module. Run
`python3 -m unittest discover -s tests -p test_build.py` after packaging to verify
JSON semantics, unchanged runtime binaries/scripts and source completeness.
For local browser development, run `npm --prefix src/webui run dev`.
Device cards report unavailable outside KernelSU. Settings remains usable.

## Verification

```sh
# Set TMP to a user-owned temporary directory for fixture and build files.
# Build the current archive before running package identity checks.
python3 build.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
# Set CHROMIUM_PATH to a local Playwright-compatible Chromium executable.
verify_dir="$(mktemp -d "${TMP:?Set TMP}/op-unlocker-verify.XXXXXX")"
TMPDIR="$verify_dir" node tests/webui.mjs

# Optional native format checks.
python3 build_native.py --host --output "$verify_dir/host-tools"
OP_UNLOCKER_HOST_TOOLS="$verify_dir/host-tools" PYTHONDONTWRITEBYTECODE=1 \
  python3 -m unittest discover -s tests -v
```

Browser tests serve the built local WebUI (or an extracted package's `webroot/`
when `WEBUI_ROOT` points to it), test no-host and mocked KernelSU
states, navigation, settings persistence, responsive layouts, escaped property
text, profile eligibility, explicit patch starts, retained job logs and failure
handling. Backend tests cover AVB guards, backups, snapshot changes, readback
failures, job serialization/interruption and real native metadata roundtrips.
Shared flasher tests cover metadata-only pins, source deletion/modification,
Recovery size limits, A/B/shared targets and streamed write failures using only
task-owned fixture files. Test artifacts belong under `$TMP`, never `/tmp`.

Host fixtures exercise the module’s logic and WebUI. Android execution, boot and
charging behavior require device testing.
