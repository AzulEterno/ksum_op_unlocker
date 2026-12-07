#!/usr/bin/env python3
"""Build pinned jq/oniguruma as a static ARM64 Android binary with the NDK."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
VERSION = '1.8.1'
SOURCE_URL = f'https://github.com/jqlang/jq/releases/download/jq-{VERSION}/jq-{VERSION}.tar.gz'
SOURCE_SHA256 = '2be64e7129cecb11d5906290eba10af694fb9e3e7f9fc208a311dc33ca837eb0'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ndk', required=True, type=Path)
    parser.add_argument('--source', type=Path, help='Use an already downloaded pinned source archive')
    parser.add_argument('--output', type=Path, default=ROOT/'src/module/bin/jq')
    args = parser.parse_args()
    if not os.environ.get('TMP') or Path(os.environ['TMP']).resolve() == Path('/tmp'):
        parser.error('Set TMP to a user-owned temporary root outside /tmp')
    toolchain = args.ndk.resolve()/'toolchains/llvm/prebuilt/linux-x86_64/bin'
    with tempfile.TemporaryDirectory(prefix='op-unlocker-jq-', dir=os.environ['TMP']) as tmp:
        work = Path(tmp)
        archive = args.source
        if archive is None:
            archive = work/'jq.tar.gz'
            with urllib.request.urlopen(SOURCE_URL, timeout=60) as response:
                archive.write_bytes(response.read())
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SOURCE_SHA256:
            raise SystemExit('jq source SHA-256 mismatch')
        with tarfile.open(archive) as source:
            source.extractall(work, filter='data')
        tree = work/f'jq-{VERSION}'
        env = dict(os.environ, TMPDIR=tmp, CC=str(toolchain/'aarch64-linux-android31-clang'),
                   AR=str(toolchain/'llvm-ar'), RANLIB=str(toolchain/'llvm-ranlib'),
                   CFLAGS='-O2 -fno-ident', LDFLAGS='-static -Wl,--build-id=none',
                   SOURCE_DATE_EPOCH='1749945600')
        subprocess.run(['./configure', '--host=aarch64-linux-android', '--build=x86_64-pc-linux-gnu',
                        '--disable-docs', '--disable-maintainer-mode', '--disable-dependency-tracking',
                        '--disable-shared', '--enable-all-static', '--with-oniguruma=builtin'], cwd=tree, env=env, check=True)
        subprocess.run(['make', '-j4'], cwd=tree, env=env, check=True)
        subprocess.run([str(toolchain/'llvm-strip'), str(tree/'jq')], check=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tree/'jq', args.output)
        args.output.chmod(0o755)
        for source, target in [(tree/'COPYING', 'jq-COPYING.txt'),
                               (tree/'vendor/oniguruma/COPYING', 'oniguruma-COPYING.txt')]:
            shutil.copyfile(source, ROOT/'licenses'/target)
    print(f'SHA256 {hashlib.sha256(args.output.read_bytes()).hexdigest()} {args.output}')


if __name__ == '__main__':
    main()
