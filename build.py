#!/usr/bin/env python3
"""Build the WebUI and package a standard KernelSU module. Run with Node 24+."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parent


def build_only(name):
    return name.startswith('prebuilt_tools/lib/') and Path(name).suffix in {'.a', '.pc'}


def source_files():
    for base in ['src', 'licenses']:
        for path in sorted((ROOT / base).rglob('*')):
            rel = path.relative_to(ROOT)
            if not path.is_file() or {'node_modules', 'dist', '__pycache__', 'test', 'tests', '__tests__'} & set(rel.parts):
                continue
            name = rel.as_posix()
            if name.startswith('src/module/'):
                module_name = name.removeprefix('src/module/')
                if build_only(module_name) or module_name.startswith('bin/'):
                    continue
                # These inherited runtime executables/libraries are already in the module.
                if module_name.startswith('prebuilt_tools/bin/') and path.suffix != '.py':
                    continue
            yield path


def resource_bytes(path):
    data = path.read_bytes()
    if path.suffix == '.json':
        return json.dumps(json.loads(data), ensure_ascii=False, separators=(',', ':')).encode() + b'\n'
    return data


def write_file(archive, name, data, executable=False):
    info = zipfile.ZipInfo(name, (2026, 11, 27, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(info, data, compresslevel=9)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skip-web-build', action='store_true', help='Package an already verified WebUI build')
    args = parser.parse_args()
    bin_dir = ROOT / 'src/module/bin'
    required_tools = ('abl-inspect', 'fdtget', 'fdtput', 'jq', 'mkdtimg')
    missing_tools = [name for name in required_tools if not (bin_dir / name).is_file()]
    if missing_tools:
        raise SystemExit(
            f'Missing module tools: {", ".join(missing_tools)}. '
            'Run build_native.py and build_jq.py as described in wiki/Build-and-Verification.md.'
        )
    profiles = sorted((ROOT/'src/module/device_profiles').glob('*.json'))
    if not profiles:
        raise SystemExit('Device profiles are missing')
    subprocess.run(['jq', '-e', '-s', '-f', str(ROOT/'src/module/scripts/validate-profiles.jq'),
                    *map(str, profiles)],
                   check=True, stdout=subprocess.DEVNULL)
    webui = ROOT / 'src/webui'
    if not args.skip_web_build:
        subprocess.run(['npm', 'run', 'build'], cwd=webui, check=True)
    if not (webui / 'dist/index.html').is_file():
        raise SystemExit('WebUI output missing; run npm ci in src/webui, then build.py')
    metadata = dict(line.split('=', 1) for line in (ROOT / 'src/module/module.prop').read_text().splitlines() if '=' in line)
    payload = {}
    for source, prefix in [(ROOT / 'src/module', ''), (webui / 'dist', 'webroot/'), (ROOT / 'licenses', 'webroot/licenses/')]:
        for path in sorted(source.rglob('*')):
            if path.is_file() and '__pycache__' not in path.relative_to(source).parts:
                name = prefix + path.relative_to(source).as_posix()
                if build_only(name) or path.suffix == '.map':
                    continue
                payload[name] = (resource_bytes(path), path.suffix == '.sh' or name.startswith(('bin/', 'prebuilt_tools/bin/')))
    documents = [ROOT / 'README.md', ROOT / 'THIRD_PARTY.md', *sorted((ROOT / 'wiki').rglob('*.md'))]
    documentation = {path.relative_to(ROOT).as_posix(): path.read_bytes() for path in documents}
    for name, data in documentation.items():
        payload[name] = (data, False)
    # Keep the exact modified UI's corresponding source with the compiled module.
    source_data = io.BytesIO()
    with zipfile.ZipFile(source_data, 'w') as source_zip:
        for path in source_files():
            write_file(source_zip, path.relative_to(ROOT).as_posix(), path.read_bytes(), path.suffix == '.sh')
        for name in ['build.py', 'build_native.py', 'build_jq.py', '.gitignore']:
            write_file(source_zip, name, (ROOT / name).read_bytes())
        for name, data in documentation.items():
            write_file(source_zip, name, data)
    payload['webroot/corresponding-source.zip'] = (source_data.getvalue(), False)
    manifest = {name: hashlib.sha256(data).hexdigest() for name, (data, _) in sorted(payload.items())}
    payload['SHA256SUMS.json'] = ((json.dumps(manifest, separators=(',', ':')) + '\n').encode(), False)
    output = ROOT / 'dist' / f'op-unlocker-v{metadata["version"]}.zip'
    output.parent.mkdir(exist_ok=True)
    candidate = output.with_suffix('.zip.new')
    with zipfile.ZipFile(candidate, 'w') as archive:
        for name, (data, executable) in sorted(payload.items()):
            write_file(archive, name, data, executable)
    with zipfile.ZipFile(candidate) as archive:
        assert archive.testzip() is None
        assert all(not {'test', 'tests', '__tests__'} & set(Path(name).parts) for name in archive.namelist()), 'Tests must stay outside the module ZIP'
        assert not any(build_only(name) or name.endswith('.map') for name in archive.namelist())
        for name, (data, executable) in payload.items():
            assert archive.read(name) == data, name
            assert bool(archive.getinfo(name).external_attr >> 16 & 0o111) == executable, name
        assert {'module.prop', 'customize.sh', 'webroot/index.html', 'scripts/status.sh'} <= set(archive.namelist())
        assert not {'service.sh', 'action.sh', 'post-fs-data.sh'} & set(archive.namelist())
        with zipfile.ZipFile(io.BytesIO(archive.read('webroot/corresponding-source.zip'))) as source_zip:
            assert source_zip.testzip() is None
            assert all(not {'test', 'tests', '__tests__'} & set(Path(name).parts) for name in source_zip.namelist()), 'Tests must stay outside the corresponding-source ZIP'
            for path in source_files():
                assert source_zip.read(path.relative_to(ROOT).as_posix()) == path.read_bytes()
            for name, data in documentation.items():
                assert source_zip.read(name) == data, name
    candidate.replace(output)
    print(f'Verified {len(payload)} payloads and corresponding source: {output}')
    print(f'SHA256 {hashlib.sha256(output.read_bytes()).hexdigest()}')


if __name__ == '__main__':
    main()
