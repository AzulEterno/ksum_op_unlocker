"""Validate the actual release archive, including the skip-web-build path."""
import hashlib
import io
import json
from pathlib import Path
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        metadata = dict(line.split('=', 1) for line in (ROOT/'src/module/module.prop').read_text().splitlines() if '=' in line)
        cls.archive = zipfile.ZipFile(ROOT/'dist'/f'op-unlocker-v{metadata["version"]}.zip')
        cls.sources = zipfile.ZipFile(io.BytesIO(cls.archive.read('webroot/corresponding-source.zip')))

    @classmethod
    def tearDownClass(cls):
        cls.sources.close()
        cls.archive.close()

    def test_runtime_json_is_compact_and_preserves_source_values(self):
        for name in self.archive.namelist():
            if not name.endswith('.json') or name == 'SHA256SUMS.json':
                continue
            source = ROOT/('src/webui/dist/'+name.removeprefix('webroot/') if name.startswith('webroot/') else 'src/module/'+name)
            with self.subTest(name=name):
                data = self.archive.read(name)
                self.assertEqual(json.loads(data), json.loads(source.read_bytes()))
                self.assertEqual(data, json.dumps(json.loads(data), ensure_ascii=False, separators=(',', ':')).encode()+b'\n')

    def test_runtime_binaries_and_scripts_are_unchanged(self):
        for source in (ROOT/'src/module').rglob('*'):
            if not source.is_file():
                continue
            name = source.relative_to(ROOT/'src/module').as_posix()
            if source.suffix in {'.a', '.pc', '.json'} or '__pycache__' in source.parts:
                continue
            with self.subTest(name=name):
                self.assertEqual(self.archive.read(name), source.read_bytes())

    def test_source_retains_original_code_without_compiled_binaries(self):
        for name in self.sources.namelist():
            with self.subTest(name=name):
                data = self.sources.read(name)
                self.assertEqual(data, (ROOT/name).read_bytes())
                self.assertFalse(data.startswith(b'\x7fELF'))
                self.assertNotIn(Path(name).suffix, {'.a', '.pc'})
        for directory in ['src/webui/src', 'src/webui/public', 'src/native', 'src/module/scripts', 'src/module/device_profiles', 'licenses']:
            for source in (ROOT/directory).rglob('*'):
                if source.is_file():
                    self.assertIn(source.relative_to(ROOT).as_posix(), self.sources.namelist())
        for name in ['src/webui/package.json', 'src/webui/package-lock.json', 'src/webui/vite.config.ts',
                     'src/module/prebuilt_tools/bin/avbtool.py', 'build.py', 'build_native.py', 'build_jq.py', 'THIRD_PARTY.md']:
            self.assertIn(name, self.sources.namelist())

    def test_archive_integrity_manifest_and_development_exclusions(self):
        self.assertIsNone(self.archive.testzip())
        self.assertIsNone(self.sources.testzip())
        manifest = json.loads(self.archive.read('SHA256SUMS.json'))
        self.assertEqual(set(manifest), set(self.archive.namelist())-{'SHA256SUMS.json'})
        for name, digest in manifest.items():
            self.assertEqual(hashlib.sha256(self.archive.read(name)).hexdigest(), digest, name)
        for archive in [self.archive, self.sources]:
            for name in archive.namelist():
                self.assertFalse({'tests', 'test', '__tests__', 'node_modules', '__pycache__'} & set(Path(name).parts), name)
                self.assertNotIn(Path(name).suffix, {'.map', '.a', '.pc'}, name)
        self.assertFalse(any(name.startswith('webroot/') and Path(name).suffix in {'.ts', '.vue'} for name in self.archive.namelist()))

    def test_documentation_is_available_in_both_archives(self):
        documents = [ROOT / 'README.md', ROOT / 'THIRD_PARTY.md', *sorted((ROOT / 'wiki').rglob('*.md'))]
        self.assertIn(ROOT / 'wiki/README.md', documents)
        for path in documents:
            name = path.relative_to(ROOT).as_posix()
            with self.subTest(name=name):
                data = path.read_bytes()
                self.assertEqual(self.archive.read(name), data)
                self.assertEqual(self.sources.read(name), data)

    def test_compiled_webui_uses_production_assets(self):
        scripts = [name for name in self.archive.namelist() if name.startswith('webroot/assets/') and name.endswith('.js')]
        self.assertTrue(scripts)
        for name in scripts:
            data = self.archive.read(name)
            self.assertNotIn(b'/@vite/client', data)
            self.assertNotIn(b'sourceMappingURL=', data)
            self.assertNotIn(b'You are running a development build of Vue', data)
            # Score's side-effectful static fields appear in the intermediate graph,
            # but the existing minifier removes this unused color-ranking feature.
            self.assertNotIn(b'WEIGHT_CHROMA_ABOVE', data)


if __name__ == '__main__':
    unittest.main()
