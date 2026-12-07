"""Real native parsing and OpenSSL verification, with Android interfaces mocked.

Synthetic signed firmware avoids distributing device images in the source bundle.
No hardware rollback values are mocked as trusted or eligible for writing.
"""
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / 'src/module'


def fixture(payload_byte=1, metadata_byte=0, keys=None):
    keys = keys or [ec.generate_private_key(ec.SECP384R1()) for _ in range(3)]
    root, intermediate, leaf = keys
    names = [x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]) for name in ['root', 'intermediate', 'leaf']]
    certs = []
    now = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    for i, key in enumerate(keys):
        cert = (x509.CertificateBuilder().subject_name(names[i]).issuer_name(names[max(0, i-1)])
                .public_key(key.public_key()).serial_number(i+1)
                .not_valid_before(now).not_valid_after(now + datetime.timedelta(days=730))
                .add_extension(x509.BasicConstraints(ca=i < 2, path_length=None), critical=True)
                .sign(keys[max(0, i-1)], hashes.SHA384()))
        certs.append(cert.public_bytes(serialization.Encoding.DER))
    image = bytearray(16384)
    image[:8] = b'\x7fELF\x01\x01\x01\x00'
    struct.pack_into('<HHIIIIIHHHHHH', image, 16, 2, 40, 1, 0, 52, 0, 0, 52, 32, 3, 0, 0, 0)
    for i, segment in enumerate([(0, 0, 0, 0, 148, 0, 0, 0), (1, 4096, 0, 0, 4096, 4096, 0, 4096), (0, 8192, 0, 0, 3896, 3896, 0, 0)]):
        struct.pack_into('<8I', image, 52+32*i, *segment)
    image[4096:8192] = bytes([payload_byte]) * 4096
    image[4136:4140] = b'_FVH'
    struct.pack_into('<12I', image, 8192, 0, 7, 24, 0, 224, 144, 0, 0, 104, 3360, 0, 0)
    struct.pack_into('<4I', image, 8192+48, 28+metadata_byte, 0, 3, 0)
    struct.pack_into('<3I', image, 8192+64, 3, 0, 0)
    table = 8192+288
    image[table:table+48] = hashlib.sha384(image[:148]).digest()
    image[table+48:table+96] = hashlib.sha384(image[4096:8192]).digest()
    sig = leaf.sign(bytes(image[8192:8192+432]), ec.ECDSA(hashes.SHA384()))
    image[8192+432:8192+432+len(sig)] = sig
    chain = b''.join(reversed(certs))
    image[8192+536:8192+536+3360] = chain + b'\xff'*(3360-len(chain))
    return bytes(image), keys


class AblTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='op-unlocker-abl-tests-', dir=os.environ['TMP'])
        cls.root = Path(cls.temp.name)
        cls.tools = cls.root/'tools'
        cls.tools.mkdir()
        subprocess.run(['cc', '-O2', '-Wall', '-Wextra', '-Werror', str(ROOT/'src/native/abl/inspect.c'), '-o', str(cls.tools/'abl-inspect')], check=True)
        for name, script in {
            'getprop': "import os,json,sys; print(json.load(open(os.environ['TEST_PROPS'])).get(sys.argv[1],''))",
            'id': "print('0')",
            'blockdev': "import os,sys; print(os.path.getsize(sys.argv[-1]))",
        }.items():
            path = cls.tools/name
            path.write_text('#!/usr/bin/env python3\n'+script+'\n')
            path.chmod(0o755)
        cls.image_a, cls.keys = fixture()
        # Reuse the same certificates (their generated ECDSA signatures vary).
        second = bytearray(cls.image_a)
        second[4200] ^= 5
        second[8192+288+48:8192+288+96] = hashlib.sha384(second[4096:8192]).digest()
        sig = cls.keys[-1].sign(bytes(second[8192:8192+432]), ec.ECDSA(hashes.SHA384()))
        second[8192+432:8192+536] = sig + bytes(104-len(sig))
        cls.image_b = bytes(second)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='case-', dir=self.root)
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.blocks = self.work/'blocks/by-name'
        self.blocks.mkdir(parents=True)
        for slot, image in [('a', self.image_a), ('b', self.image_b)]:
            (self.blocks/f'abl_{slot}').write_bytes(image + bytes(1048576-len(image)))
            vbmeta = bytearray(256); vbmeta[:4] = b'AVB0'; struct.pack_into('>I', vbmeta, 4, 1); struct.pack_into('>I', vbmeta, 120, 2)
            (self.blocks/f'vbmeta_{slot}').write_bytes(vbmeta)
        self.props = {'ro.boot.slot_suffix':'_b', 'ro.boot.prjname':'24926', 'ro.product.model':'OPD2415',
                      'ro.product.device':'OP6190L1', 'ro.soc.model':'SM8750P',
                      'ro.boot.verifiedbootstate':'orange', 'ro.boot.flash.locked':'0', 'ro.boot.vbmeta.device_state':'unlocked'}
        self.props_path = self.work/'props.json'
        self.data = self.work/'data'
        self.env = dict(os.environ, OP_UNLOCKER_JQ='/usr/bin/jq', OP_UNLOCKER_BOOTCONFIG='/dev/null', OP_UNLOCKER_CMDLINE='/dev/null', PATH=str(self.tools)+':/usr/bin:/bin', TEST_PROPS=str(self.props_path),
                        OP_UNLOCKER_DOWNLOAD_DIR=str(self.work/'downloads'), OP_UNLOCKER_DATA_DIR=str(self.data), OP_UNLOCKER_BLOCK_ROOT=str(self.work/'blocks'),
                        OP_UNLOCKER_TOOLS_DIR=str(self.tools), OP_UNLOCKER_OPENSSL='/usr/bin/openssl')
        self.storage=self.work/'storage'; self.storage.mkdir()
        self.env['OP_UNLOCKER_STORAGE_ROOT']=str(self.storage)
        self.source=self.storage/'candidate.img'
        self.token = 'ab'*16

    def call(self, *args, ok=True, writes=False):
        self.props_path.write_text(json.dumps(self.props))
        before = {p: p.read_bytes() for p in self.blocks.iterdir()}
        result = subprocess.run(['sh', str(MODULE/'scripts/abl.sh'), *args], env=self.env, capture_output=True, text=True, timeout=30)
        if not writes: self.assertEqual({p: p.read_bytes() for p in self.blocks.iterdir()}, before, 'Partition data changed')
        self.assertFalse((self.data/'job.lock').exists(), result.stderr)
        self.assertFalse((self.data/'action.lock').exists(), result.stderr)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return json.loads(result.stdout) if ok else result.stderr

    def reference(self, image=None):
        image=self.image_a if image is None else image
        self.source.write_bytes(image)
        return [base64.b64encode(str(self.source).encode()).decode()]

    def version_image(self, version, minor=0):
        image = bytearray(self.image_a)
        struct.pack_into('<3I', image, 8192+64, 3, minor, version)
        return self.resign(image, 8192, 144)

    def resign(self, image, offset, table):
        at=offset+288+table
        sig=self.keys[-1].sign(bytes(image[offset:at]), ec.ECDSA(hashes.SHA384()))
        image[at:at+104]=sig+bytes(104-len(sig))
        return bytes(image)

    def install_fixture(self, slot, image):
        (self.blocks/f'abl_{slot}').write_bytes(image+bytes(1048576-len(image)))

    def xbl_image(self, version):
        image=bytearray(self.image_a)
        image[:4096]=bytes(4096)
        image[:8]=b'\x7fELF\x02\x01\x01\x00'
        struct.pack_into('<HHIQQQIHHHHHH', image, 16, 2, 1, 1, 0, 64, 0, 5, 64, 56, 3, 0, 0, 0)
        for i,segment in enumerate([(0,0x07000000,0,0,0,232,0,0),(1,7,4096,0,0,4096,4096,4096),(0,0x02200000,8192,0,0,3896,3896,4096)]):
            struct.pack_into('<II6Q', image, 64+56*i, *segment)
        struct.pack_into('<I',image,8192+48,37)
        struct.pack_into('<I',image,8192+72,version)
        image[8192+288:8192+336]=hashlib.sha384(image[:232]).digest()
        return self.resign(image,8192,144)

    def test_status_both_slots_and_certificate_baseline(self):
        value = self.call('status')
        self.assertEqual(value['active_slot'], '_b')
        self.assertEqual(value['schema'], '6')
        self.assertIsNone(value['pinned_info'])
        self.assertEqual(value['pin_error'], '')
        info=value['slots'][0]['info']
        self.assertEqual(info['layout']['format'], 'Qualcomm MBN v7 / ELF32 ARM')
        self.assertEqual(info['layout']['image_bytes'], '1048576')
        self.assertEqual(info['layout']['payload_bytes'], '4096')
        self.assertEqual(info['layout']['declared_bytes'], str(8192+3896))
        self.assertEqual(info['integrity'], 'VERIFIED')
        self.assertEqual(info['canonical_sha256'],value['slots'][0]['sha256'])
        self.assertIn('CN=leaf',info['certificate_subject'])
        self.assertIn('CN=intermediate',info['certificate_issuer'])
        self.assertEqual(info['build_version'], '')
        self.assertEqual(info['software_rollback'], '0')
        self.assertEqual(value['baseline_version'], '0')
        self.assertEqual([s['version_check'] for s in value['slots']], ['NO_PIN','NO_PIN'])
        self.assertEqual([(item['slot'], item['state']) for item in value['slots']], [('_a','INSPECTED'),('_b','INSPECTED')])
        self.assertNotIn('rollback', value)
        self.assertNotIn('rollback_reason', value)
        self.assertNotIn('device_match', value)
        self.assertNotIn('device_reason', value)
        self.assertEqual(value['certificate_check'], 'NO_PIN')
        self.assertEqual(value['current_certificate_sha256'], info['certificate_sha256'])
        self.assertTrue(all(item['flash_available'] == '0' for item in value['slots']))

    def test_pin_compare_checked_single_slot_and_replay(self):
        bootconfig=self.work/'bootconfig'
        bootconfig.write_text('androidboot.verifiedbootstate = "orange"\nandroidboot.vbmeta.device_state = "unlocked"\nandroidboot.slot_suffix = "_b"\n')
        self.env['OP_UNLOCKER_BOOTCONFIG']=str(bootconfig)
        value = self.call('pin', *self.reference())
        self.assertEqual(value['pinned_info']['sha256'], hashlib.sha256(self.image_a).hexdigest())
        self.assertEqual([item['state'] for item in value['slots']], ['IDENTICAL','DIFFERENT'])
        self.assertEqual([item['image_match'] for item in value['slots']], ['MATCH','MISMATCH'])
        expected=hashlib.sha256(self.image_a+bytes(1048576-len(self.image_a))).hexdigest()
        self.assertTrue(all(item['expected_sha256']==expected for item in value['slots']))
        for item in value['slots']:
            self.assertEqual(item['partition_sha256'],hashlib.sha256((self.blocks/f"abl{item['slot']}").read_bytes()).hexdigest())
        self.assertTrue(all(item['force_available'] == '1' for item in value['slots']))
        self.call('flash', '_b', ok=False)
        review = self.call('preflight', '_b')
        self.assertFalse(any('No qualified hardware' in item for item in review['warnings']))
        self.assertEqual(review['warnings'], [])
        self.call('flash', '_b', review['token'], 'force', 'not-backed-up', ok=False)
        a = (self.blocks/'abl_a').read_bytes()
        value=self.call('flash', '_b', review['token'], 'checked', 'backed-up', writes=True)
        self.assertEqual([item['image_match'] for item in value['slots']], ['MATCH','MATCH'])
        self.assertEqual((self.blocks/'abl_b').read_bytes(), self.image_a+bytes(1048576-len(self.image_a)))
        self.assertEqual((self.blocks/'abl_a').read_bytes(), a)
        self.assertEqual(list(self.data.rglob('backups*')), [])
        self.assertEqual([path for path in (self.data/'abl').glob('check.*') if path.is_dir()], [])
        self.assertIn('full readback verified', (self.data/'abl/check.log').read_text())
        self.call('flash', '_b', review['token'], 'force', 'backed-up', ok=False)

    def test_certificate_match_uses_current_slot_despite_different_metadata_or_inactive_certificate(self):
        image=bytearray(self.image_a)
        struct.pack_into('<I',image,8192+80,1234)
        image=self.resign(image,8192,144)
        other,_=fixture()
        self.install_fixture('a',other)
        value=self.call('pin',*self.reference(image))
        self.assertEqual(value['certificate_check'],'MATCH')
        self.assertEqual(value['current_certificate_sha256'],value['pinned_info']['certificate_sha256'])
        self.assertNotEqual(value['slots'][0]['info']['certificate_sha256'],value['current_certificate_sha256'])
        self.assertFalse(any('certificate' in w or 'identity' in w or 'compatibility' in w for w in self.call('preflight','both')['warnings']))

    def test_certificate_mismatch_unknown_and_slot_change_require_review(self):
        other,_=fixture()
        value=self.call('pin',*self.reference(other))
        self.assertEqual(value['certificate_check'],'MISMATCH')
        self.assertNotEqual(value['current_certificate_sha256'],value['pinned_info']['certificate_sha256'])
        review=self.call('preflight','_a')
        self.assertIn('Pinned ABL signing certificate differs from current slot ABL',review['warnings'])
        self.call('flash','_a',review['token'],'checked','backed-up',ok=False)
        self.install_fixture('b',other)
        self.assertIn('Preflight changed',self.call('flash','_a',review['token'],'force','backed-up',ok=False))
        self.install_fixture('b',self.image_b)
        review=self.call('preflight','_a')
        self.call('flash','_a',review['token'],'force','backed-up',writes=True)
        self.props['ro.boot.slot_suffix']='_a'
        value=self.call('status')
        self.assertEqual(value['certificate_check'],'MATCH')
        self.props['ro.boot.slot_suffix']=''
        value=self.call('status')
        self.assertEqual((value['certificate_check'],value['current_certificate_sha256']),('UNKNOWN',''))
        self.assertIn('ABL signing certificate comparison unavailable for current slot',self.call('preflight','both')['warnings'])
        self.props['ro.boot.slot_suffix']='_b'
        (self.blocks/'abl_b').write_bytes(bytes(1048576))
        value=self.call('status')
        self.assertEqual((value['certificate_check'],value['current_certificate_sha256']),('UNKNOWN',''))

    def test_reference_drift_rejects_and_device_properties_are_not_eligibility_checks(self):
        self.call('pin',*self.reference())
        self.assertEqual({p.name for p in (self.data/'abl/pinned').iterdir()},{'path','size','sha256'})
        self.assertEqual((self.data/'abl/pinned/path').read_text().strip(),str(self.source.resolve()))
        self.props['ro.product.model']='Other'
        review=self.call('preflight','_b')
        self.assertFalse(any('outside' in w or 'compatibility' in w or 'fused' in w for w in review['warnings']))
        self.source.write_bytes(b'tampered')
        value=self.call('status')
        self.assertIn('source changed',value['pin_error'])
        self.assertIsNone(value['pinned_info'])
        self.assertIn('source changed',self.call('flash','_b',review['token'],'force','backed-up',ok=False))
        self.call('pin',*self.reference(b'tampered'))
        review=self.call('preflight','_b')
        self.call('flash','_b',review['token'],'force','backed-up',writes=True)
        self.assertEqual((self.blocks/'abl_b').read_bytes(),b'tampered'+bytes(1048576-8))
        self.source.unlink()
        self.assertIn('missing',self.call('status')['pin_error'])

    def test_corrupt_and_mismatched_images_can_be_pinned_with_warnings(self):
        images = [b'x'*4096, self.image_a[:9000], self.image_a+b'x', fixture()[0]]
        bad=bytearray(self.image_a);bad[4200]^=1;images.append(bytes(bad))
        for image in images:
            value=self.call('pin',*self.reference(image))
            review=self.call('preflight','_b')
            self.assertTrue(any('verification failed' in item or 'signing certificate' in item for item in review['warnings']))
        # Oversized raw images still cannot fit in the target partition.
        image_path=self.work/'too-large'; image_path.write_bytes(bytes(1048577)); out=self.work/'extract';out.mkdir()
        self.assertNotEqual(subprocess.run([str(self.tools/'abl-inspect'),str(image_path),str(out)],capture_output=True).returncode,0)

    def test_missing_target_is_operational_failure_corrupt_target_is_warning(self):
        self.call('pin',*self.reference())
        (self.blocks/'abl_b').unlink()
        self.call('preflight','_b',ok=False)
        (self.blocks/'abl_b').write_bytes(bytes(1048576))
        review=self.call('preflight','_b')
        self.assertTrue(any('signing certificate' in item for item in review['warnings']))
        self.call('flash','_b',review['token'],'force','backed-up',writes=True)

    def test_download_selected_partition_without_automatic_backup(self):
        for slot in ['_a','_b']:
            result=self.call('download',slot)
            raw=(self.blocks/f'abl{slot}').read_bytes()
            self.assertEqual(Path(result['path']).read_bytes(),raw)
            self.assertEqual(result['sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(result['size'],'1048576')
        self.call('download','both',ok=False)
        self.call('download','../../x',ok=False)
        self.assertEqual(list(self.data.rglob('backups*')),[])

    def test_unknown_slot_keeps_other_slot_and_valid_pin_details(self):
        self.call('pin', *self.reference())
        (self.blocks/'abl_b').write_bytes(b'broken'+bytes(1048570))
        value=self.call('status')
        self.assertIsNotNone(value['slots'][0]['info'])
        self.assertIsNone(value['slots'][1]['info'])
        self.assertIsNotNone(value['pinned_info'])

    def test_confirmations_bind_slot_candidate_content_boot_and_avb(self):
        self.call('pin',*self.reference())
        for change in ['slot','partition','boot','avb']:
            with self.subTest(change=change):
                review=self.call('preflight','_b')
                if change=='slot':
                    self.call('flash','_a',review['token'],'force','backed-up',ok=False);continue
                if change=='partition': self.install_fixture('b',self.image_a)
                elif change=='boot': self.props['ro.boot.verifiedbootstate']='green'
                else:
                    data=bytearray((self.blocks/'vbmeta_b').read_bytes()); data[123]=0;(self.blocks/'vbmeta_b').write_bytes(data)
                self.assertIn('Preflight changed',self.call('flash','_b',review['token'],'force','backed-up',ok=False))
        review=self.call('preflight','_b')
        self.call('pin',*self.reference(self.image_b))
        self.assertIn('Stale',self.call('flash','_b',review['token'],'force','backed-up',ok=False))
        review=self.call('preflight','_b')
        confirmation=self.data/'abl/confirmation'
        lines=confirmation.read_text().splitlines();lines[1]='0';confirmation.write_text('\n'.join(lines)+'\n')
        self.assertIn('expired',self.call('flash','_b',review['token'],'force','backed-up',ok=False))

    def test_reference_protocol_rejects_untrusted_paths_and_handles_shell_characters(self):
        self.call('begin',self.token,ok=False)
        self.call('chunk',self.token,'0','1','eA==',ok=False)
        for path in ['/etc/passwd',str(self.storage/'missing.img'),str(self.storage/'image\n.img')]:
            self.call('pin',base64.b64encode(path.encode()).decode(),ok=False)
        self.call('pin',"x';touch bad",ok=False)
        self.source=self.storage/"image'; $(touch injected) 中文.img"
        value=self.call('pin',*self.reference())
        self.assertEqual(value['path'],str(self.source.resolve()))
        self.assertFalse((self.work/'injected').exists())
        listing=self.call('files',base64.b64encode(str(self.storage).encode()).decode())
        self.assertEqual(listing['entries'][0]['path'],str(self.source.resolve()))
        self.assertEqual({p.name for p in (self.data/'abl/pinned').iterdir()},{'path','size','sha256'})

    def test_shared_lock_and_private_storage(self):
        self.call('status')
        (self.data/'job.lock').mkdir()
        self.props_path.write_text(json.dumps(self.props))
        result=subprocess.run(['sh',str(MODULE/'scripts/abl.sh'),'begin',self.token],env=self.env,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        (self.data/'job.lock').rmdir()
        self.call('pin',*self.reference())
        self.assertEqual((self.data/'abl').stat().st_mode & 0o777,0o700)
        self.assertEqual((self.data/'abl/pinned/path').stat().st_mode & 0o777,0o600)

    def test_version_equal_upgrade_and_unsigned_bounds(self):
        for version in [0,2,10,4294967295]:
            with self.subTest(version=version):
                value=self.call('pin',*self.reference(self.version_image(version)))
                self.assertEqual(value['pinned_info']['software_rollback'],str(version))
                self.assertEqual([s['version_check'] for s in value['slots']],['PASS','PASS'])
                # Image version comparisons do not add a hardware fuse prerequisite.
                self.assertFalse(any('No qualified hardware' in item for item in self.call('preflight','both')['warnings']))

    def test_active_baseline_warns_downgrade_via_older_inactive_slot(self):
        self.install_fixture('b',self.version_image(2))
        value=self.call('pin',*self.reference(self.version_image(1)))
        self.assertEqual(value['baseline_version'],'2')
        self.assertEqual([s['minimum_version'] for s in value['slots']],['2','2'])
        self.assertEqual([s['version_check'] for s in value['slots']],['DOWNGRADE','DOWNGRADE'])
        for target in ['_a','_b','both']:
            self.assertTrue(any('ABL downgrade' in item for item in self.call('preflight',target)['warnings']))

    def test_only_current_slot_sets_floor_for_both_targets(self):
        self.install_fixture('a',self.version_image(10))
        value=self.call('pin',*self.reference(self.version_image(2)))
        self.assertEqual([s['version_check'] for s in value['slots']],['PASS','PASS'])
        self.assertEqual([s['minimum_version'] for s in value['slots']],['0','0'])
        self.assertFalse(any('ABL downgrade' in item for item in self.call('preflight','both')['warnings']))
        self.assertFalse(any('No qualified hardware' in item for item in self.call('preflight','_b')['warnings']))
        (self.blocks/'abl_a').write_bytes(bytes(1048576))
        value=self.call('status')
        self.assertIsNone(value['slots'][0]['info'])
        self.assertEqual([s['version_check'] for s in value['slots']],['PASS','PASS'])
        self.assertFalse(any('certificate' in w for w in self.call('preflight','_a')['warnings']))

    def test_flash_rechecks_versions_after_pin(self):
        self.call('pin',*self.reference())
        self.install_fixture('b',self.version_image(1))
        self.assertTrue(any('ABL downgrade' in item for item in self.call('preflight','_a')['warnings']))

    def test_unknown_metadata_versions_and_active_slot_warn(self):
        unknown=self.version_image(0,minor=1)
        self.install_fixture('a',unknown);self.install_fixture('b',unknown)
        value=self.call('pin',*self.reference(unknown))
        self.assertEqual(value['pinned_info']['software_rollback'],'')
        self.assertEqual(value['baseline_version'],'')
        self.assertEqual([s['version_check'] for s in value['slots']],['UNKNOWN','UNKNOWN'])
        self.assertTrue(any('version check unavailable' in item for item in self.call('preflight','both')['warnings']))
        self.install_fixture('a',self.image_a);self.install_fixture('b',self.image_b)
        self.call('pin',*self.reference())
        self.props['ro.boot.slot_suffix']=''
        value=self.call('status')
        self.assertEqual(value['baseline_version'],'')
        self.assertEqual([s['version_check'] for s in value['slots']],['UNKNOWN','UNKNOWN'])
        self.assertTrue(any('version check unavailable' in item for item in self.call('preflight','_a')['warnings']))

    def test_missing_active_slot_warns_while_other_slot_still_parsed(self):
        self.call('pin',*self.reference())
        (self.blocks/'abl_b').unlink()
        value=self.call('status')
        self.assertEqual(value['baseline_version'],'')
        self.assertEqual(value['slots'][0]['info']['software_rollback'],'0')
        self.assertEqual(value['slots'][0]['version_check'],'UNKNOWN')
        self.assertTrue(any('version check unavailable' in item for item in self.call('preflight','_a')['warnings']))

    def test_shared_partition_uses_shared_baseline(self):
        (self.blocks/'abl_a').rename(self.blocks/'abl');(self.blocks/'abl_b').unlink()
        self.props['ro.boot.slot_suffix']=''
        value=self.call('pin',*self.reference())
        self.assertEqual(value['baseline_version'],'0')
        self.assertEqual([(s['slot'],s['version_check']) for s in value['slots']],[('','PASS')])
        self.assertEqual(value['certificate_check'],'MATCH')
        self.assertEqual(value['current_certificate_sha256'],value['pinned_info']['certificate_sha256'])
        self.assertFalse(any('No qualified hardware' in item for item in self.call('preflight','shared')['warnings']))

    def test_xbl_versions_are_verified_but_never_gate_abl(self):
        for slot in ['a','b']: (self.blocks/f'xbl_config_{slot}').write_bytes(self.xbl_image(4294967295))
        value=self.call('pin',*self.reference())
        self.assertEqual([s['version'] for s in value['xbl_config_slots']],['4294967295','4294967295'])
        self.assertEqual([s['state'] for s in value['xbl_config_slots']],['VERIFIED','VERIFIED'])
        self.assertEqual([s['version_check'] for s in value['slots']],['PASS','PASS'])
        self.assertFalse(any('No qualified hardware' in item for item in self.call('preflight','both')['warnings']))
        # Independent corruption and missing XBL information do not change ABL eligibility.
        bad_images=[]
        bad=bytearray(self.xbl_image(1));bad[4200]^=1;bad_images.append(bad)
        bad=bytearray(self.xbl_image(1));bad[8192+72]=9;bad_images.append(bad)
        bad=bytearray(self.xbl_image(1));bad[56]=255;bad_images.append(bad)
        bad=bytearray(self.xbl_image(1));struct.pack_into('<Q',bad,64+2*56+8,0xffffffffffffffff);bad_images.append(bad)
        for bad in bad_images:
            (self.blocks/'xbl_config_b').write_bytes(bad)
            value=self.call('status')
            self.assertEqual([s['state'] for s in value['xbl_config_slots']],['VERIFIED','UNKNOWN'])
            self.assertEqual(value['xbl_config_slots'][1]['version'],'')
        (self.blocks/'xbl_config_a').unlink();(self.blocks/'xbl_config_b').unlink()
        value=self.call('status')
        self.assertEqual([s['version_check'] for s in value['slots']],['PASS','PASS'])
        self.assertFalse(any('No qualified hardware' in item for item in self.call('preflight','both')['warnings']))
        (self.blocks/'xbl_config').write_bytes(self.xbl_image(1))
        value=self.call('status')
        self.assertEqual([(s['slot'],s['version']) for s in value['xbl_config_slots']],[('','1')])

    def test_acknowledged_downgrade_both_slots_inactive_first(self):
        self.install_fixture('b',self.version_image(2))
        self.call('pin',*self.reference())
        review=self.call('preflight','both')
        self.assertTrue(any('ABL downgrade' in item for item in review['warnings']))
        self.assertEqual(len(review['warnings']),len(set(review['warnings'])))
        self.call('flash','both',review['token'],'force','backed-up',writes=True)
        for slot in ['a','b']:
            self.assertEqual((self.blocks/f'abl_{slot}').read_bytes(),self.image_a+bytes(1048576-len(self.image_a)))
        log=(self.data/'abl/check.log').read_text()
        self.assertLess(log.index('Writing abl _a'),log.index('Writing abl _b'))
        self.assertFalse(list(self.data.rglob('backups*')))

    def test_write_and_readback_failures_retain_log_and_consume_confirmation(self):
        self.call('pin',*self.reference())
        for mode in ['write','readback']:
            review=self.call('preflight','_b')
            dd=self.work/'dd'
            target=str(self.blocks/'abl_b')
            if mode=='write': script=f'case "$*" in *of="{target}"*) exit 1 ;; esac\nexec /bin/dd "$@"\n'
            else: script=f'/bin/dd "$@" || exit 1\ncase "$*" in *of="{target}"*) printf BAD | /bin/dd of="{target}" bs=1 conv=notrunc 2>/dev/null ;; esac\n'
            dd.write_text('#!/bin/sh\n'+script);dd.chmod(0o755)
            original=self.env['PATH'];self.env['PATH']=str(self.work)+':'+original
            try:
                error=self.call('flash','_b',review['token'],'force','backed-up',ok=False,writes=True)
                self.assertIn('Do not reboot',error)
                self.assertIn('FAILED:',(self.data/'abl/check.log').read_text())
                self.assertFalse((self.data/'abl/confirmation').exists())
            finally: self.env['PATH']=original



class TranslationTests(unittest.TestCase):
    def test_separate_json_bundles_match_language_index(self):
        import re
        locales = ROOT/'src/webui/public/locales'
        languages = json.loads((locales/'languages.json').read_text())
        self.assertIn('en', languages)
        self.assertEqual({path.stem for path in (locales/'strings').glob('*.json')}, set(languages))
        self.assertFalse(list((locales/'strings').glob('*.xml')))
        for code, name in languages.items():
            self.assertRegex(code, r'^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$')
            self.assertIsInstance(name, str)
            bundle = json.loads((locales/'strings'/f'{code}.json').read_text())
            self.assertIsInstance(bundle, dict)
            self.assertTrue(bundle)
            self.assertTrue(all(isinstance(value, str) for value in bundle.values()))
            english = json.loads((locales/'strings/en.json').read_text())
            for key, value in bundle.items():
                self.assertIn(key, english, (code, key))
                self.assertEqual(sorted(re.findall(r'%(?:\d+\$)?[sdfx]', value)),
                                 sorted(re.findall(r'%(?:\d+\$)?[sdfx]', english[key])), (code, key))

    def test_chinese_catalogs_cover_op_unlocker_and_placeholders(self):
        files=ROOT/'src/webui/public/locales/strings'
        catalogs={lang:json.loads((files/f'{lang}.json').read_text()) for lang in ['en','zh-CN','zh-TW']}
        for lang in ['zh-CN','zh-TW']:
            for key,value in catalogs['en'].items():
                if key.startswith('opu_'):
                    self.assertIn(key,catalogs[lang])
                    self.assertEqual(value.count('%s'),catalogs[lang][key].count('%s'),(lang,key))
        self.assertIn('author=Azuroso', (MODULE/'module.prop').read_text())


if __name__ == '__main__':
    unittest.main()
