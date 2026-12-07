# Pinned native sources

Unmodified required source subsets:

- Android external/dtc, android-15.0.0_r1, commit
  f3cb9f00adad24f00217cdede8c752cd15d53e9c.
  https://android.googlesource.com/platform/external/dtc/+/f3cb9f00adad24f00217cdede8c752cd15d53e9c/
  fdtget/fdtput/util and libfdt (including ACPI helpers), plus upstream licenses.
- Android system/libufdt, android-15.0.0_r1, commit
  c087beb1b6273591dd32db1fcef8b52b3f855cb1.
  https://android.googlesource.com/platform/system/libufdt/+/c087beb1b6273591dd32db1fcef8b52b3f855cb1/
  utils/src and sysdeps source, plus NOTICE.

build_native.py builds ARM64 Android API 31 tools with NDK r29. It can also
build equivalent host tools for real-format fixture tests. No upstream source
file is modified. fdtget, fdtput and mkdtimg are packaged; no native tool runs
automatically at install or boot.


jq 1.8.1 and its bundled Oniguruma are built separately by `build_jq.py` from
https://github.com/jqlang/jq/releases/download/jq-1.8.1/jq-1.8.1.tar.gz
(SHA-256 `2be64e7129cecb11d5906290eba10af694fb9e3e7f9fc208a311dc33ca837eb0`).
Release source is downloaded/verified/extracted under user `$TMP`, not vendored
into this tree. No source modifications. Static ARM64 Android API 31, NDK
30.0.16248370; configure includes `--enable-all-static --with-oniguruma=builtin`.
Original notices are copied into licenses/jq-COPYING.txt and
licenses/oniguruma-COPYING.txt. Full build recipe is included in corresponding
source; package manifest records binary identity.
