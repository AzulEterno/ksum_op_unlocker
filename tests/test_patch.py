import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from legacy_patch_fixture import TOOL

MODULE = Path(__file__).resolve().parents[1] / 'src/module'


class PatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='op-unlocker-patch-test-', dir=os.environ['TMP'])
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.module = self.root / 'module'
        shutil.copytree(MODULE/'scripts', self.module/'scripts')
        shutil.copytree(MODULE/'device_profiles', self.module/'device_profiles')
        (self.module/'bin').mkdir()
        (self.module/'prebuilt_tools/bin').mkdir(parents=True)
        for name in ['id','getprop','dd','fdtget','fdtput','mkdtimg']:
            self.tool(self.module/'bin'/name)
        self.tool(self.module/'prebuilt_tools/bin/avbtool')
        (self.module/'prebuilt_tools/testkey_rsa4096.pem').write_text('test only')
        self.blocks = self.root/'blocks/by-name'; self.blocks.mkdir(parents=True)
        self.part = self.blocks/'dtbo_b'; self.part.write_bytes(b'original dtbo')
        (self.blocks/'dtbo_a').write_bytes(b'original dtbo')
        for slot in ['a','b']:
            data=bytearray(256); data[:4]=b'AVB0'; struct.pack_into('>I',data,4,1); struct.pack_into('>I',data,120,2)
            (self.blocks/f'vbmeta_{slot}').write_bytes(data)
        self.data=self.root/'data'; self.log=self.root/'tools.log'
        self.env=dict(os.environ, OP_UNLOCKER_JQ='/usr/bin/jq', OP_UNLOCKER_BOOTCONFIG='/dev/null', OP_UNLOCKER_CMDLINE='/dev/null', OP_UNLOCKER_DATA_DIR=str(self.data), OP_UNLOCKER_WORK_ROOT=str(self.root/'work'),
                      OP_UNLOCKER_BLOCK_ROOT=str(self.root/'blocks'), ERHAI_DTBO_PART=str(self.part),
                      TEST_LOG=str(self.log), PATH=str(self.module/'bin')+':/usr/bin:/bin')

    def tool(self,path):
        path.write_text('#!'+sys.executable+' -E\n'+TOOL); path.chmod(0o755)

    def run_patch(self, slot='_b', **extra):
        before={p:p.read_bytes() for p in self.blocks.glob('vbmeta*')}
        result=subprocess.run(['sh',str(self.module/'scripts/dtbo-patch.sh'),slot],env=dict(self.env,**extra),capture_output=True,text=True,timeout=25)
        for path,data in before.items(): self.assertEqual(path.read_bytes(),data)
        if slot in ['_a', '_b']:
            inactive=self.blocks/('dtbo_b' if slot == '_a' else 'dtbo_a')
            self.assertEqual(inactive.read_bytes(),b'original dtbo')
        self.assertFalse((self.data/'action.lock').exists())
        self.assertEqual(list(self.data.glob('action.*')),[])
        self.assertEqual(list((self.root/'work').glob('status.*')),[])
        return result

    def calls(self): return self.log.read_text().splitlines() if self.log.exists() else []

    def test_selected_b_patch_backup_and_exact_readback(self):
        result=self.run_patch()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(self.part.read_bytes(),b'patched dtbo')
        backups=list((self.data/'backups').glob('*.img')); self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_bytes(),b'original dtbo')
        self.assertIn('Done.',result.stdout)

    def test_selected_a_leaves_b_unchanged(self):
        active=self.blocks/'dtbo_a'
        result=self.run_patch(slot='_a',ERHAI_DTBO_PART=str(active))
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(active.read_bytes(),b'patched dtbo')
        self.assertTrue(list((self.data/'backups').glob('dtbo_a_*.img')))

    def test_dtbo_writer_consumes_profile_values_and_reference_mapping(self):
        profile_file = self.module/'device_profiles/oppo-pad-3.json'
        profile = json.loads(profile_file.read_text())
        profile['dtbo']['protocol']['values'][1] = 45
        profile['dtbo']['projects'][0]['reference'] = '24976'
        profile['dtbo']['set_properties'].append({'symbol':'oplus_chg_core','property':'test,integer-cells','type':'x','values':[16,255]})
        profile_file.write_text(json.dumps(profile))
        result = self.run_patch(TEST_PROTOCOL=json.dumps(profile['dtbo']['protocol']['values']),
                                TEST_EXTRA_PROPERTIES=json.dumps({'/oplus_chg_core/test,integer-cells':[16,255]}))
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        calls='\n'.join(self.calls())
        self.assertRegex(calls,r'fdtput -t i dtb\.\d+ /oplus_cpa oplus,protocol_list 4 45 3 80 2 55')
        self.assertRegex(calls,r'fdtput -t x dtb\.\d+ /oplus_chg_core test,integer-cells 10 ff')

    def test_dtbo_profile_change_before_write_is_rejected(self):
        result=self.run_patch(CHANGE_PROFILE_AFTER_BACKUP=str(self.module/'device_profiles/oppo-pad-3.json'))
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Device profile changed',result.stdout)
        self.assertEqual(self.part.read_bytes(),b'original dtbo')

    def test_background_job_rejects_profile_change_before_writer_starts(self):
        self.data.mkdir()
        (self.data/'job.lock').mkdir()
        (self.data/'job.slot').write_text('_b')
        (self.data/'job.state').write_text('RUNNING')
        (self.data/'job.profile').write_text('{}')
        result=self.job('run','_b')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((self.data/'job.state').read_text(),'FAILED')
        self.assertIn('Device profile changed before job execution',(self.data/'patch.log').read_text())
        self.assertEqual(self.part.read_bytes(),b'original dtbo')
        self.assertFalse((self.data/'job.lock').exists())

    def test_shared_layout_patch(self):
        shared=self.blocks/'dtbo'
        (self.blocks/'dtbo_a').rename(shared)
        self.part.unlink()
        (self.blocks/'vbmeta_a').rename(self.blocks/'vbmeta')
        (self.blocks/'vbmeta_b').unlink()
        result=self.run_patch(slot='shared',BOOT_SLOT='',ERHAI_DTBO_PART=str(shared))
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(shared.read_bytes(),b'patched dtbo')

    def test_enabled_target_or_active_avb_never_flashes(self):
        for target in ['a','b']:
            path=self.blocks/f'vbmeta_{target}'; original=path.read_bytes(); data=bytearray(original);struct.pack_into('>I',data,120,0);path.write_bytes(data)
            result=self.run_patch()
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(self.part.read_bytes(),b'original dtbo')
            self.assertIn('AVB ENABLED',result.stdout)
            path.write_bytes(original)

    def test_device_lock_and_unknown_slot_fail_closed(self):
        for env in [{'LIVE_PROJECT':'99999'},{'AVB_FLASH_LOCKED':'1'},{'AVB_BOOT':'green'},{'BOOT_SLOT':'_c'}]:
            result=self.run_patch(**env)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(self.part.read_bytes(),b'original dtbo')

    def test_backup_sign_original_and_readback_failure_paths(self):
        for key in ['FAIL_BACKUP','FAIL_VERIFY','FAIL_ORIGINAL_AVB','FAIL_READBACK','CORRUPT_FLASH','FAIL_FLASH']:
            with self.subTest(key=key):
                self.part.write_bytes(b'original dtbo')
                result=self.run_patch(**{key:'1'})
                self.assertNotEqual(result.returncode,0)
                self.assertNotIn('- Done.',result.stdout)
                if key in ['FAIL_BACKUP','FAIL_VERIFY','FAIL_ORIGINAL_AVB']:
                    self.assertEqual(self.part.read_bytes(),b'original dtbo')
                else:
                    self.assertIn('Backup:',result.stdout)

    def test_already_enabled_is_noop(self):
        self.part.write_bytes(b'patched dtbo')
        result=self.run_patch()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('already enabled',result.stdout)
        self.assertFalse((self.data/'backups').exists())

    def test_snapshot_change_or_avb_recheck_aborts_write(self):
        result=self.run_patch(CHANGE_AFTER_BACKUP='1')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('DTBO changed since backup',result.stdout)
        self.part.write_bytes(b'original dtbo')
        result=self.run_patch(AVB_LOCK_ON_RECHECK='1')
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(self.part.read_bytes(),b'original dtbo')

    def job(self,*args,**extra):
        return subprocess.run(['sh',str(self.module/'scripts/patch-job.sh'),*args],env=dict(self.env,**extra),capture_output=True,text=True,timeout=15)

    def wait_job(self, **extra):
        deadline=time.monotonic()+45
        while time.monotonic()<deadline:
            result=self.job('status',**extra)
            self.assertEqual(result.returncode,0,result.stderr)
            state=json.loads(result.stdout)
            if state['state']!='RUNNING': return state
            time.sleep(.2)
        self.fail('Patch job did not finish within 45 seconds')

    def test_both_job_backups_and_inactive_slot_first(self):
        before={p:p.read_bytes() for p in self.blocks.glob('vbmeta*')}
        result=self.job('start','both',BOOT_SLOT='_b')
        self.assertEqual(result.returncode,0,result.stderr)
        state=self.wait_job(BOOT_SLOT='_b')
        self.assertEqual(state['state'],'SUCCEEDED',state)
        self.assertEqual(state['slot'],'both')
        for suffix in ['_a','_b']:
            self.assertEqual((self.blocks/('dtbo'+suffix)).read_bytes(),b'patched dtbo')
            backups=list((self.data/'backups').glob('dtbo'+suffix+'_*.img'))
            self.assertEqual(len(backups),1)
            self.assertEqual(backups[0].read_bytes(),b'original dtbo')
        self.assertLess(state['log'].index('Starting DTBO _a'),state['log'].index('Starting DTBO _b'))
        self.assertIn('Completed slots: _a _b',state['log'])
        self.assertEqual(state['log'].count('Reboot with charger unplugged.'),1)
        for path,data in before.items(): self.assertEqual(path.read_bytes(),data)

    def test_both_preflight_rejects_unavailable_or_aliased_slot_before_writes(self):
        self.blocks.joinpath('dtbo_a').write_bytes(b'partial')
        self.assertNotEqual(self.job('start','both').returncode,0)
        self.assertEqual(self.part.read_bytes(),b'original dtbo')
        self.assertFalse((self.data/'backups').exists())
        self.blocks.joinpath('dtbo_a').write_bytes(b'original dtbo')
        data=bytearray((self.blocks/'vbmeta_b').read_bytes())
        struct.pack_into('>I',data,120,0)
        (self.blocks/'vbmeta_b').write_bytes(data)
        self.assertNotEqual(self.job('start','both').returncode,0)
        self.assertEqual(self.part.read_bytes(),b'original dtbo')
        struct.pack_into('>I',data,120,2)
        (self.blocks/'vbmeta_b').write_bytes(data)
        (self.blocks/'dtbo_a').unlink()
        (self.blocks/'dtbo_a').symlink_to(self.part)
        rejected=self.job('start','both')
        self.assertNotEqual(rejected.returncode,0)
        self.assertIn('same device',rejected.stderr)
        self.assertEqual(self.part.read_bytes(),b'original dtbo')

    def test_both_failure_stops_and_reports_completed_slots(self):
        for failing_slot,completed in [('_b','none'),('_a','_b')]:
            with self.subTest(failing_slot=failing_slot):
                for suffix in ['_a','_b']: (self.blocks/('dtbo'+suffix)).write_bytes(b'original dtbo')
                data_dir=self.root/('failure'+failing_slot)
                extra={'OP_UNLOCKER_DATA_DIR':str(data_dir),'FAIL_FLASH_SLOT':failing_slot}
                started=self.job('start','both',**extra)
                self.assertEqual(started.returncode,0,started.stderr)
                state=self.wait_job(**extra)
                self.assertEqual(state['state'],'FAILED',state)
                self.assertIn('Completed slots: '+completed+'.',state['log'])
                self.assertIn('No further slots will be patched',state['log'])
                self.assertNotIn('Reboot with charger unplugged.',state['log'])
                self.assertEqual((self.blocks/('dtbo'+failing_slot)).read_bytes(),b'partial')
                if failing_slot=='_b':
                    self.assertEqual((self.blocks/'dtbo_a').read_bytes(),b'original dtbo')
                    self.assertNotIn('Starting DTBO _a',state['log'])
                else:
                    self.assertEqual(self.part.read_bytes(),b'patched dtbo')
                    self.assertLess(state['log'].index('Starting DTBO _b'),state['log'].index('Starting DTBO _a'))
                backups=list((data_dir/'backups').glob('*.img'))
                self.assertEqual(len(backups),1 if failing_slot=='_b' else 2)
                for path in backups: self.assertEqual(path.read_bytes(),b'original dtbo')

    def test_job_log_reopen_and_serialization(self):
        self.assertEqual(json.loads(self.job('status').stdout)['state'],'IDLE')
        result=self.job('start','_b');self.assertEqual(result.returncode,0,result.stderr)
        second=self.job('start','_b');self.assertNotEqual(second.returncode,0)
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            state=json.loads(self.job('status').stdout)
            if state['state']!='RUNNING': break
            time.sleep(.1)
        self.assertEqual(state['state'],'SUCCEEDED',state)
        self.assertIn('Backup saved:',state['log'])
        self.assertEqual(json.loads(self.job('status').stdout)['log'],state['log'])

    def test_job_rejects_invalid_slot_and_reports_interruption(self):
        self.assertNotEqual(self.job('start','_b;reboot').returncode,0)
        self.data.mkdir();(self.data/'job.state').write_text('RUNNING');(self.data/'job.pid').write_text('999999999')
        (self.data/'job.slot').write_text('_b');(self.data/'job.lock').mkdir()
        self.assertEqual(json.loads(self.job('status').stdout)['state'],'INTERRUPTED')
        self.assertNotEqual(self.job('start','_b').returncode,0)

    def test_job_detects_missing_pid_and_previous_boot(self):
        self.data.mkdir()
        (self.data/'job.state').write_text('RUNNING')
        (self.data/'job.lock').mkdir()
        self.assertEqual(json.loads(self.job('status').stdout)['state'], 'INTERRUPTED')
        (self.data/'job.pid').write_text(str(os.getpid()))
        (self.data/'job.boot').write_text('previous-boot')
        self.assertEqual(json.loads(self.job('status').stdout)['state'], 'INTERRUPTED')

    @unittest.skipUnless(os.environ.get('OP_UNLOCKER_HOST_TOOLS'), 'Build host native tools to enable real-format checks')
    def test_native_fdtput_and_table_metadata_roundtrip(self):
        tools=Path(os.environ['OP_UNLOCKER_HOST_TOOLS'])
        work=self.root/'native';work.mkdir()
        # An empty, valid FDT v17 root, expanded by the real fdtput tool.
        tree=struct.pack('>4I',1,0,2,9)
        header=struct.pack('>10I',0xd00dfeed,72,56,72,40,17,16,0,0,16)
        (work/'dtb.0').write_bytes(header+bytes(16)+tree)
        def run(*args):
            result=subprocess.run(args,cwd=work,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            return result.stdout
        run(str(tools/'fdtput'),'-c','dtb.0','/charge')
        run(str(tools/'fdtput'),'-t','i','dtb.0','/charge','oplus,protocol_list','2','33')
        (work/'input.cfg').write_text('  page_size=4096\n  version=0\ndtb.0\n  id=0x12345678\n  rev=0x87654321\n  custom0=0x01020304\n  custom1=0xfedcba98\n  custom2=0x00000002\n  custom3=0x00000003\n')
        run(str(tools/'mkdtimg'),'cfg_create','original.img','input.cfg')
        info=run(str(tools/'mkdtimg'),'dump','original.img','-b','dtb')
        def config(info):
            return subprocess.run(['awk','-f',str(MODULE/'scripts/table-config.awk')],input=info,capture_output=True,text=True)
        parsed=config(info);self.assertEqual(parsed.returncode,0,parsed.stderr)
        (work/'table.cfg').write_text(parsed.stdout)
        run(str(tools/'fdtput'),'-t','i','dtb.0','/charge','oplus,protocol_list','2','55')
        run(str(tools/'mkdtimg'),'cfg_create','candidate.img','table.cfg')
        candidate=run(str(tools/'mkdtimg'),'dump','candidate.img','-b','out')
        self.assertEqual(config(candidate).stdout,parsed.stdout)
        self.assertEqual(run(str(tools/'fdtget'),'-t','i','out.0','/charge','oplus,protocol_list').strip(),'2 55')
        # Every custom word and entry ID must survive; unsupported layouts fail.
        self.assertIn('custom1=0xfedcba98',parsed.stdout)
        import re
        unsupported=re.sub(r'(version\s*=\s*)0',r'\g<1>1',info)
        self.assertNotEqual(config(unsupported).returncode,0)
        self.assertNotEqual(config(info.replace('custom[3]', 'custom[4]')).returncode,0)


if __name__=='__main__': unittest.main()
