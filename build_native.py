#!/usr/bin/env python3
"""Build the DTBO inspection and patch tools from pinned source subsets."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ndk', type=Path, help='Android NDK root (r29 used for the supplied build)')
    parser.add_argument('--host', action='store_true', help='Compile host tools for fixture checks')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not os.environ.get('TMP') or Path(os.environ['TMP']).resolve() == Path('/tmp'):
        parser.error('Set TMP to a user-owned temporary root outside /tmp')
    if args.host and not args.output:
        parser.error('--host requires an explicit --output directory')
    if not args.host and not args.ndk:
        parser.error('Supply --ndk for an ARM64 Android build')
    cc = os.environ.get('CC', 'cc') if args.host else str(args.ndk.resolve() / 'toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android31-clang')
    output = (args.output or ROOT / 'src/module/bin').resolve()
    output.mkdir(parents=True, exist_ok=True)
    dtc = ROOT / 'src/native/dtc'
    ufdt = ROOT / 'src/native/libufdt'
    with tempfile.TemporaryDirectory(prefix='op-unlocker-native-', dir=os.environ['TMP']) as tmp:
        work = Path(tmp)
        (work / 'version_gen.h').write_text('#define DTC_VERSION "DTC 1.7.0 (Android f3cb9f00)"\n')
        build_env = dict(os.environ, TMPDIR=tmp)
        flags = ['-O2', '-fno-ident', '-Wl,--build-id=none']
        if not args.host:
            flags += ['-static']
        includes = ['-I'+str(p) for p in [dtc, dtc/'libfdt', work, ufdt/'utils/src', ufdt/'sysdeps/include']]
        lib = [str(p) for p in sorted((dtc/'libfdt').glob('*.c'))]
        common = [cc, *flags, *includes]
        subprocess.run([*common, str(dtc/'fdtget.c'), str(dtc/'util.c'), *lib, '-o', str(output/'fdtget')], check=True, env=build_env)
        subprocess.run([*common, str(dtc/'fdtput.c'), str(dtc/'util.c'), *lib, '-o', str(output/'fdtput')], check=True, env=build_env)
        sources = [str(ufdt/'utils/src'/name) for name in ['mkdtimg.c', 'mkdtimg_cfg_create.c', 'mkdtimg_core.c', 'mkdtimg_create.c', 'mkdtimg_dump.c', 'dt_table.c']]
        subprocess.run([*common, *sources, str(ufdt/'sysdeps/libufdt_sysdeps_posix.c'), *lib, '-o', str(output/'mkdtimg')], check=True, env=build_env)
        subprocess.run([cc, *flags, '-Wall', '-Wextra', '-Werror', str(ROOT/'src/native/abl/inspect.c'), '-o', str(output/'abl-inspect')], check=True, env=build_env)
        if not args.host:
            strip = args.ndk.resolve() / 'toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip'
            subprocess.run([str(strip), str(output/'fdtget'), str(output/'fdtput'), str(output/'mkdtimg'), str(output/'abl-inspect')], check=True, env=build_env)
    print(f'Built {"host" if args.host else "ARM64 Android API 31"} tools in {output}')


if __name__ == '__main__':
    main()
