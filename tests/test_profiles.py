"""Device-profile tests use host jq and regular-file partition fixtures only."""
import base64
import json
from pathlib import Path
import shutil
import subprocess
import unittest
import test_flasher as flasher_fixtures
import test_status as status_fixtures

MODULE = flasher_fixtures.MODULE


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.fx = flasher_fixtures.RecoveryTests()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        self.directory = self.fx.root/'device_profiles'
        shutil.copytree(MODULE/'device_profiles', self.directory)
        self.fx.env['OP_UNLOCKER_DEVICE_PROFILES'] = str(self.directory)
        getprop = self.fx.tools/'getprop'
        getprop.write_text('#!/bin/sh\ncase "$1" in ro.boot.prjname) echo "${TEST_PROJECT-24924}" ;; ro.boot.slot_suffix) echo "${TEST_SLOT-_b}" ;; esac\n')
        self.pad = json.loads((self.directory/'oppo-pad-3.json').read_text())

    def write(self, value, filename='oppo-pad-3.json'):
        (self.directory/filename).write_text(json.dumps(value))

    def status(self):
        result = subprocess.run(['sh', str(MODULE/'scripts/status.sh')], env=self.fx.env,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_kernel_identity_aliases_and_generic_fallback(self):
        for project in ['24924', '0x615c', '24926', '0x615e']:
            self.fx.env['TEST_PROJECT'] = project
            self.assertEqual(self.status()['device_profile']['id'], 'oppo-pad-3')
        bootconfig = self.fx.root/'bootconfig'
        bootconfig.write_text('androidboot.prjname = "24924"\n')
        self.fx.env.update(TEST_PROJECT='99999', OP_UNLOCKER_BOOTCONFIG=str(bootconfig))
        self.assertEqual(self.status()['device_profile']['id'], 'oppo-pad-3')
        self.fx.env['OP_UNLOCKER_BOOTCONFIG'] = '/dev/null'
        for project in ['99999', '', 'unidentified']:
            self.fx.env['TEST_PROJECT'] = project
            profile = self.status()['device_profile']
            self.assertEqual(profile['id'], 'generic')
            self.assertEqual(profile['actions'], {'dtbo_pps55': False, 'abl': True, 'recovery': True})
        self.fx.pin()  # Unmatched devices keep size-only Recovery access.

    def test_new_json_profile_and_partition_alias_need_no_code_change(self):
        other = dict(self.pad, id='test-device', name='Local test device', match_projects=['30000'], dtbo=None)
        other['actions'] = dict(self.pad['actions'], dtbo_pps55=False)
        other['partitions'] = dict(self.pad['partitions'], recovery='rescue', vbmeta='avbmeta')
        self.write(other, 'test-device.json')
        self.fx.env['TEST_PROJECT'] = '30000'
        for path in list(self.fx.blocks.iterdir()):
            path.rename(path.with_name(path.name.replace('recovery', 'rescue').replace('vbmeta', 'avbmeta')))
        status = self.status()
        self.assertEqual(status['device_profile']['id'], 'test-device')
        self.assertTrue(status['avb_slots'][0]['partition'].endswith('/avbmeta_a'))
        value = self.fx.pin()
        self.assertTrue(value['slots'][1]['partition'].endswith('/rescue_b'))
        review = self.fx.call('preflight', '_b')
        # Prove the configured mapping reaches the common writer on fixture files.
        self.fx.call('flash', '_b', review['token'], 'checked', 'backed-up', writes=True)
        self.assertEqual((self.fx.blocks/'rescue_b').read_bytes(), self.fx.source.read_bytes()+bytes(131072-self.fx.source.stat().st_size))

    def test_oneplus_13_selects_only_abl_recovery_and_rejects_dtbo_writers(self):
        expected = {'dtbo_pps55': False, 'abl': True, 'recovery': True}
        for project in ['23821', '0x5d0d']:
            self.fx.env['TEST_PROJECT'] = project
            profile = self.status()['device_profile']
            self.assertEqual(profile['id'], 'oneplus-13')
            self.assertEqual(profile['matched'], '1')
            self.assertEqual(profile['actions'], expected)
        bootconfig = self.fx.root/'bootconfig'
        bootconfig.write_text('androidboot.prjname = "23821"\n')
        self.fx.env.update(TEST_PROJECT='24924', OP_UNLOCKER_BOOTCONFIG=str(bootconfig))
        for slot in ['a', 'b']:
            (self.fx.blocks/f'dtbo_{slot}').write_bytes(b'not a DTBO image; must not be inspected')
            (self.fx.blocks/f'abl_{slot}').write_bytes(b'unknown ABL format')
        status = self.status()
        self.assertEqual(status['device_profile']['id'], 'oneplus-13')
        self.assertEqual([item['state'] for item in status['dtbo_slots']], ['UNSUPPORTED']*2)
        self.assertTrue(all(item['size'] == item['partition_sha256'] == '' and item['patch_available'] == '0'
                            for item in status['dtbo_slots']))
        recovery = self.fx.pin()
        abl = self.fx.call('status', profile='abl')
        for profile, value in [('recovery', recovery), ('abl', abl)]:
            self.assertEqual(value['action_enabled'], '1')
            self.assertEqual([item['partition'] for item in value['slots']],
                             [str(self.fx.blocks/f'{profile}_{slot}') for slot in ['a', 'b']])
        self.assertEqual(len(self.fx.call('preflight', '_a')['token']), 64)
        self.assertEqual(len(self.fx.call('preflight', 'both')['token']), 64)
        before = {path: path.read_bytes() for path in self.fx.blocks.iterdir()}
        for script, args in [('dtbo-patch.sh', ['_a']), ('patch-job.sh', ['start', '_a'])]:
            result = subprocess.run(['sh', str(MODULE/'scripts'/script), *args], env=self.fx.env,
                                    capture_output=True, text=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((self.fx.data/'job.lock').exists())
            self.assertEqual(before, {path: path.read_bytes() for path in self.fx.blocks.iterdir()})

    def test_action_flags_block_backend_pin_preflight_flash_but_keep_reads(self):
        self.fx.pin()
        review = self.fx.call('preflight', '_b')
        self.pad['actions']['recovery'] = False
        self.write(self.pad)
        value = self.fx.call('status')
        self.assertEqual(value['action_enabled'], '0')
        self.assertTrue(all(s['force_available'] == '0' for s in value['slots']))
        self.fx.call('preflight', '_b', ok=False)
        self.fx.call('flash', '_b', review['token'], 'force', 'backed-up', ok=False)
        encoded = base64.b64encode(str(self.fx.source).encode()).decode()
        self.assertIn('disabled', self.fx.call('pin', encoded, ok=False))
        self.fx.call('download', '_a')
        self.pad['actions'].update(abl=False, dtbo_pps55=False)
        self.write(self.pad)
        self.assertIn('disabled', self.fx.call('pin', encoded, profile='abl', ok=False))
        self.assertEqual(self.fx.call('status', profile='abl')['action_enabled'], '0')
        before={p:p.read_bytes() for p in self.fx.blocks.iterdir()}
        result=subprocess.run(['sh',str(MODULE/'scripts/dtbo-patch.sh'),'_b'],env=self.fx.env,capture_output=True,text=True,timeout=15)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(before,{p:p.read_bytes() for p in self.fx.blocks.iterdir()})

    def test_changed_config_invalidates_existing_confirmation(self):
        self.fx.pin()
        review = self.fx.call('preflight', '_b')
        self.pad['name'] = 'Updated settings'
        self.write(self.pad)
        self.assertIn('Preflight changed', self.fx.call('flash', '_b', review['token'], 'checked', 'backed-up', ok=False))

    def test_missing_invalid_ambiguous_and_executable_values_disable_actions(self):
        cases = []
        for mutate in [lambda p: p.update(schema=2),
                       lambda p: p['partitions'].update(recovery='../boot'),
                       lambda p: p['actions'].update(recovery='true'),
                       lambda p: p['dtbo']['protocol'].update(symbol='$(touch injected)'),
                       lambda p: p['dtbo']['protocol'].update(values=[2,55,1]),
                       lambda p: p['partitions'].update(recovery='abl')]:
            value = json.loads(json.dumps(self.pad)); mutate(value); cases.append(value)
        for value in cases:
            self.write(value)
            profile = self.status()['device_profile']
            self.assertIn('Invalid', profile['error'])
            self.assertFalse(any(profile['actions'].values()))
            self.assertEqual(self.fx.call('status')['action_enabled'], '0')
        self.write(self.pad)
        self.write(dict(self.pad, id='duplicate'), 'duplicate.json')
        self.assertIn('ambiguous', self.status()['device_profile']['error'])
        (self.directory/'duplicate.json').unlink()
        self.fx.env['OP_UNLOCKER_JQ'] = str(self.fx.root/'missing-jq')
        self.assertIn('jq', self.status()['device_profile']['error'])
        self.fx.env['OP_UNLOCKER_JQ'] = '/usr/bin/jq'
        (self.directory/'oppo-pad-3.json').write_text('{broken')
        self.assertIn('Invalid', self.status()['device_profile']['error'])
        shutil.rmtree(self.directory)
        self.assertIn('Missing', self.status()['device_profile']['error'])

    def test_dtbo_project_and_protocol_values_are_configured(self):
        fixture = status_fixtures.StatusTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.env['OP_UNLOCKER_DEVICE_PROFILES'] = str(self.directory)
        self.pad['match_projects'] = ['30000']
        self.pad['dtbo']['projects'] = [{'id': '30000', 'aliases': [], 'reference': '30001'}]
        self.pad['dtbo']['protocol'].update(id=7, power_w=45, values=[7,45])
        self.write(self.pad)
        fixture.props['ro.boot.prjname'] = '30000'
        fixture.image([{'project': 30000, 'protocol': '7 45'}])
        value = fixture.run_status()
        self.assertEqual(value['dtbo_slots'][0]['state'], 'ENABLED')
        self.assertIn('protocol 7 at 45W', value['dtbo_slots'][0]['reason'])
        fixture.image([{'project': 30000, 'protocol': '2 55'}])
        self.assertEqual(fixture.run_status()['dtbo_slots'][0]['state'], 'DISABLED')


if __name__ == '__main__':
    unittest.main()
