"""Common flasher tests run only against task-owned regular files, never block devices."""
import base64
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest

MODULE=Path(__file__).resolve().parents[1]/'src/module'

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='op-flasher-',dir=os.environ['TMP'])
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.storage=self.root/'storage'; self.storage.mkdir()
        self.blocks=self.root/'blocks/by-name'; self.blocks.mkdir(parents=True)
        self.data=self.root/'data';self.tools=self.root/'tools';self.tools.mkdir()
        scripts={'id':'echo 0', 'blockdev':'stat -Lc %s "$2"',
                 'getprop':'case "$1" in ro.boot.slot_suffix) echo "${TEST_SLOT-_b}" ;; ro.boot.verifiedbootstate) echo green ;; ro.boot.flash.locked) echo 1 ;; ro.boot.vbmeta.device_state) echo locked ;; ro.product.model) echo OTHER ;; esac'}
        for name,body in scripts.items():
            p=self.tools/name;p.write_text('#!/bin/sh\n'+body+'\n');p.chmod(0o755)
        self.env=dict(os.environ, OP_UNLOCKER_JQ='/usr/bin/jq',PATH=str(self.tools)+':/usr/bin:/bin', OP_UNLOCKER_DATA_DIR=str(self.data),
                      OP_UNLOCKER_BLOCK_ROOT=str(self.root/'blocks'),OP_UNLOCKER_STORAGE_ROOT=str(self.storage),
                      OP_UNLOCKER_DOWNLOAD_DIR=str(self.storage/'Download'), OP_UNLOCKER_TOOLS_DIR=str(self.tools),
                      OP_UNLOCKER_BOOTCONFIG='/dev/null',OP_UNLOCKER_CMDLINE='/dev/null')
        for slot,size in [('a',65536),('b',131072)]:
            (self.blocks/f'recovery_{slot}').write_bytes(bytes([ord(slot)])*size)
            (self.blocks/f'vbmeta_{slot}').write_bytes(b'AVB enabled; never change')
        self.source=self.storage/'raw image.img'

    def call(self,*args,profile='recovery',ok=True,writes=False):
        before={p:p.read_bytes() for p in self.blocks.iterdir()}
        r=subprocess.run(['sh',str(MODULE/'scripts/partition-flash.sh'),profile,*args],env=self.env,capture_output=True,text=True,timeout=30)
        self.assertEqual(r.returncode==0,ok,r.stderr)
        after={p:p.read_bytes() for p in self.blocks.iterdir()}
        if not writes:self.assertEqual(before,after)
        else:
            for p,content in before.items():
                if p.name.startswith('vbmeta'):self.assertEqual(content,after[p])
        self.assertFalse((self.data/'job.lock').exists(),r.stderr)
        self.assertFalse((self.data/'action.lock').exists(),r.stderr)
        self.assertEqual(list(self.data.rglob('*.img')),[],'A managed image copy was retained')
        return json.loads(r.stdout) if ok else r.stderr

    def pin(self,content=b'not a firmware image'):
        self.source.write_bytes(content)
        return self.call('pin',base64.b64encode(str(self.source).encode()).decode())

    def test_recovery_size_only_even_when_locked_wrong_device_and_no_native_tools(self):
        value=self.pin()
        self.assertEqual(value['profile'],'recovery')
        self.assertEqual([s['state'] for s in value['slots']],['FITS','FITS'])
        self.assertNotIn('rollback',value)
        review=self.call('preflight','_a')
        self.assertEqual(review['warnings'],[])
        self.call('flash','_a',review['token'],'checked','backed-up',writes=True)
        self.assertEqual((self.blocks/'recovery_a').read_bytes(),self.source.read_bytes()+bytes(65536-self.source.stat().st_size))
        self.assertEqual((self.blocks/'recovery_b').read_bytes(),b'b'*131072)
        self.assertEqual({p.name for p in (self.data/'recovery/pinned').iterdir()},{'path','size','sha256'})

    def test_full_partition_hash_and_padded_comparison_follow_selected_writes(self):
        value=self.call('status')
        self.assertEqual([s['image_match'] for s in value['slots']],['NO_PIN','NO_PIN'])
        for item in value['slots']:
            self.assertEqual(item['partition_sha256'],hashlib.sha256((self.blocks/f"recovery{item['slot']}").read_bytes()).hexdigest())
            self.assertEqual(item['expected_sha256'],'')
        value=self.pin(b'image')
        self.assertEqual([s['image_match'] for s in value['slots']],['MISMATCH','MISMATCH'])
        for item in value['slots']:
            self.assertEqual(item['expected_sha256'],hashlib.sha256(b'image'+bytes(int(item['size'])-5)).hexdigest())
        review=self.call('preflight','_a')
        value=self.call('flash','_a',review['token'],'checked','backed-up',writes=True)
        self.assertEqual(value['active_slot'],'_b')
        self.assertEqual([s['image_match'] for s in value['slots']],['MATCH','MISMATCH'])
        review=self.call('preflight','_b')
        value=self.call('flash','_b',review['token'],'checked','backed-up',writes=True)
        self.assertEqual([s['image_match'] for s in value['slots']],['MATCH','MATCH'])
        raw=bytearray((self.blocks/'recovery_b').read_bytes());raw[-1]=1
        (self.blocks/'recovery_b').write_bytes(raw)
        self.assertEqual([s['image_match'] for s in self.call('status')['slots']],['MATCH','MISMATCH'])

    def test_diagnostic_partitions_compare_references_without_flash_actions(self):
        self.source.write_bytes(b'local image')
        encoded = base64.b64encode(str(self.source).encode()).decode()
        padded = b'local image' + bytes(5)
        (self.blocks/'vbmeta_a').write_bytes(padded)
        (self.blocks/'xbl_config').write_bytes(padded)
        for profile, states in [('vbmeta', ['MATCH', 'MISMATCH']), ('xbl_config', ['MATCH'])]:
            with self.subTest(profile=profile):
                self.assertTrue(all(s['image_match']=='NO_PIN' for s in self.call('status', profile=profile)['slots']))
                value = self.call('pin', encoded, profile=profile)
                self.assertEqual(value['action_enabled'], '0')
                self.assertEqual(value['sha256'], hashlib.sha256(b'local image').hexdigest())
                self.assertEqual([s['image_match'] for s in value['slots']], states)
                self.assertEqual(value['slots'][0]['partition_sha256'], hashlib.sha256(padded).hexdigest())
                self.assertEqual(value['slots'][0]['partition_sha256'], value['slots'][0]['expected_sha256'])
                self.assertTrue(all(s['force_available']=='0' and s['flash_available']=='0' for s in value['slots']))
                self.call('preflight', '_a', profile=profile, ok=False)
                self.call('flash', '_a', 'a'*64, 'force', 'backed-up', profile=profile, ok=False)
        self.source.write_bytes(b'changed')
        for profile in ['vbmeta', 'xbl_config']:
            value = self.call('status', profile=profile)
            self.assertTrue(value['pin_error'])
            self.assertTrue(all(s['image_match']=='NO_PIN' for s in value['slots']))

    def test_comparison_invalid_pin_failed_reads_oversize_and_unknown_slot(self):
        value=self.pin(bytes(65537))
        self.assertEqual(value['slots'][0]['image_match'],'MISMATCH')
        self.assertEqual(value['slots'][0]['expected_sha256'],'')
        self.env['TEST_SLOT']=''
        self.assertEqual(self.call('status')['active_slot'],'')
        sha=self.tools/'sha256sum'
        sha.write_text('#!/bin/sh\ncase "$1" in */recovery_b) exit 1 ;; esac\nexec /usr/bin/sha256sum "$@"\n');sha.chmod(0o755)
        value=self.call('status')
        self.assertEqual(value['slots'][1]['image_match'],'UNKNOWN')
        self.assertEqual(value['slots'][1]['partition_sha256'],'')
        self.assertEqual(value['slots'][1]['expected_sha256'],'')
        self.source.write_bytes(b'changed')
        value=self.call('status')
        self.assertTrue(value['pin_error'])
        self.assertEqual([s['image_match'] for s in value['slots']],['NO_PIN','NO_PIN'])
        self.source.unlink()
        self.assertEqual([s['image_match'] for s in self.call('status')['slots']],['NO_PIN','NO_PIN'])

    def test_failed_source_stream_is_unknown_without_blocking_size_eligibility(self):
        self.pin()
        head=self.tools/'head'
        head.write_text('#!/bin/sh\ncase "$3" in /proc/*/fd/3) printf partial; exit 1 ;; esac\nexec /usr/bin/head "$@"\n');head.chmod(0o755)
        value=self.call('status')
        self.assertEqual([s['image_match'] for s in value['slots']],['UNKNOWN','UNKNOWN'])
        self.assertTrue(all(s['expected_sha256']=='' and s['force_available']=='1' for s in value['slots']))

    def test_size_fit_is_slot_specific_and_both_preflight_is_atomic(self):
        value=self.pin(bytes(65537))
        self.assertEqual([s['state'] for s in value['slots']],['TOO_LARGE','FITS'])
        for target in ['_a','both']:self.assertIn('larger',self.call('preflight',target,ok=False))
        review=self.call('preflight','_b')
        self.call('flash','_b',review['token'],'checked','backed-up',writes=True)
        self.assertEqual((self.blocks/'recovery_b').read_bytes(),bytes(131072))

    def test_exact_fit_and_both_slots_inactive_first(self):
        self.pin(b'X'*65536)
        review=self.call('preflight','both')
        self.call('flash','both',review['token'],'checked','backed-up',writes=True)
        self.assertEqual((self.blocks/'recovery_a').read_bytes(),b'X'*65536)
        self.assertEqual((self.blocks/'recovery_b').read_bytes(),b'X'*65536+bytes(65536))
        log=(self.data/'recovery/check.log').read_text()
        self.assertLess(log.index('Writing recovery _a'),log.index('Writing recovery _b'))
        self.call('flash','both',review['token'],'checked','backed-up',ok=False)

    def test_source_missing_modified_replaced_and_repin_invalidates_confirmation(self):
        self.pin(b'original')
        review=self.call('preflight','_b')
        self.source.write_bytes(b'modified')
        self.assertIn('source changed',self.call('status')['pin_error'])
        self.call('flash','_b',review['token'],'force','backed-up',ok=False)
        self.pin(b'modified')
        self.call('flash','_b',review['token'],'force','backed-up',ok=False)
        review=self.call('preflight','_b')
        replacement=self.storage/'replacement';replacement.write_bytes(b'changed!');replacement.replace(self.source)
        self.call('flash','_b',review['token'],'force','backed-up',ok=False)
        self.source.unlink()
        self.assertIn('missing',self.call('status')['pin_error'])

    def test_confirmation_binds_profile_slot_partition_and_mapping(self):
        self.pin()
        review=self.call('preflight','_b')
        self.call('flash','_a',review['token'],'checked','backed-up',ok=False)
        (self.blocks/'recovery_b').write_bytes(b'changed'+bytes(131072-7))
        self.assertIn('Preflight changed',self.call('flash','_b',review['token'],'checked','backed-up',ok=False))
        # Even copying the token file cannot move confirmation between profiles.
        for slot in ['a','b']:(self.blocks/f'abl_{slot}').write_bytes(bytes(65536))
        self.call('pin',base64.b64encode(str(self.source).encode()).decode(),profile='abl')
        abl=self.call('preflight','_b',profile='abl')
        (self.data/'recovery/confirmation').write_bytes((self.data/'abl/confirmation').read_bytes())
        self.assertIn('Preflight changed',self.call('flash','_b',abl['token'],'force','backed-up',ok=False))

    def test_alias_slots_and_invalid_requests_are_rejected(self):
        self.pin()
        (self.blocks/'recovery_b').unlink();(self.blocks/'recovery_b').symlink_to(self.blocks/'recovery_a')
        self.call('preflight','both',ok=False)
        for arg in ['../abl','_a;reboot','shared']:self.call('preflight',arg,ok=False)
        self.call('status',profile='../abl',ok=False)
        self.call('pin',base64.b64encode(b'/etc/passwd').decode(),ok=False)
        self.call('pin','L3NkY2FyZA==;',ok=False)

    def test_downloads_and_shared_layout(self):
        for slot,size in [('_a',65536),('_b',131072)]:
            value=self.call('download',slot)
            self.assertEqual(value['size'],str(size))
            self.assertEqual(Path(value['path']).read_bytes(),(self.blocks/f'recovery{slot}').read_bytes())
            self.assertEqual(value['sha256'],hashlib.sha256(Path(value['path']).read_bytes()).hexdigest())
        (self.blocks/'recovery_b').unlink();(self.blocks/'recovery_a').rename(self.blocks/'recovery');self.env['TEST_SLOT']=''
        value=self.pin()
        self.assertEqual([s['slot'] for s in value['slots']],[''])
        review=self.call('preflight','shared')
        self.call('flash','shared',review['token'],'checked','backed-up',writes=True)
        self.assertEqual(self.call('status')['slots'][0]['image_match'],'MATCH')
        self.assertEqual(self.call('download','shared')['slot'],'')

    def test_dtbo_readonly_downloads_a_b_shared_and_configured_partition(self):
        for slot in ['a','b']:
            (self.blocks/f'dtbo_{slot}').write_bytes(bytes([ord(slot)])*65536)
        for slot in ['_a','_b']:
            value=self.call('download',slot,profile='dtbo')
            raw=(self.blocks/f'dtbo{slot}').read_bytes()
            self.assertEqual(Path(value['path']).read_bytes(),raw)
            self.assertEqual(value['sha256'],hashlib.sha256(raw).hexdigest())
        for args in [('status',),('pin','L3NkY2FyZC9pbWFnZS5pbWc='),('files','L3NkY2FyZA=='),('preflight','_a'),('flash','_a','f'*64,'force','backed-up'),('download','both')]:
            self.call(*args,profile='dtbo',ok=False)
        (self.blocks/'dtbo_b').unlink()
        (self.blocks/'dtbo_a').rename(self.blocks/'dtbo')
        self.assertEqual(self.call('download','shared',profile='dtbo')['slot'],'')
        self.call('download','_a',profile='dtbo',ok=False)
        profiles=self.root/'device_profiles';shutil.copytree(MODULE/'device_profiles',profiles)
        generic=json.loads((profiles/'generic.json').read_text());generic['partitions']['dtbo']='overlay'
        (profiles/'generic.json').write_text(json.dumps(generic))
        self.env['OP_UNLOCKER_DEVICE_PROFILES']=str(profiles)
        (self.blocks/'dtbo').rename(self.blocks/'overlay')
        value=self.call('download','shared',profile='dtbo')
        self.assertEqual(Path(value['path']).read_bytes(),(self.blocks/'overlay').read_bytes())

    def test_dtbo_failed_download_removes_partial_user_file(self):
        (self.blocks/'dtbo_a').write_bytes(bytes(65536))
        dd=self.tools/'dd'
        dd.write_text('#!/usr/bin/python3\nimport pathlib,sys\np=next(a[3:] for a in sys.argv[1:] if a.startswith("of="));pathlib.Path(p).write_bytes(b"partial")\n');dd.chmod(0o755)
        self.assertIn('read/verification failed',self.call('download','_a',profile='dtbo',ok=False))
        self.assertEqual(list((self.storage/'Download').iterdir()),[])

    def test_backup_ack_and_final_confirmation_required(self):
        self.pin()
        self.call('flash','_a',ok=False)
        review=self.call('preflight','_a')
        self.call('flash','_a',review['token'],'checked','not-backed-up',ok=False)
        self.call('flash','_a','f'*64,'checked','backed-up',ok=False)

    def test_source_stream_failure_stops_and_logs_partial_write(self):
        self.pin(b'new image')
        review=self.call('preflight','_a')
        head=self.tools/'head'
        head.write_text('#!/bin/sh\ncase "$3" in /proc/*/fd/3) n=0; [ ! -f "'+str(self.root/'reads')+'" ] || n=$(cat "'+str(self.root/'reads')+'"); n=$((n+1)); echo "$n" > "'+str(self.root/'reads')+'"; if [ "$n" = 2 ]; then printf N; exit 1; fi ;; esac\nexec /usr/bin/head "$@"\n');head.chmod(0o755)
        self.assertIn('Do not reboot',self.call('flash','_a',review['token'],'checked','backed-up',ok=False,writes=True))
        self.assertFalse((self.data/'recovery/confirmation').exists())
        self.assertIn('FAILED:',(self.data/'recovery/check.log').read_text())

if __name__=='__main__':unittest.main()
