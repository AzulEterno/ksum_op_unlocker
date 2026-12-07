import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / 'src/module'

# Only the Android property/tool interfaces are mocked. Shell classification,
# raw big-endian AVB parsing, JSON output and temporary-file handling run unchanged.
MOCK = '''#!/usr/bin/env python3
import json, os, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
a = sys.argv[1:]
if name == 'getprop':
    print(json.loads(pathlib.Path(os.environ['TEST_PROPS']).read_text()).get(a[0], ''))
elif name == 'id':
    print(os.environ.get('TEST_UID', '0'))
elif name == 'dd':
    with open(os.environ['TEST_WRITES'], 'a') as log: log.write(' '.join(a) + '\\n')
    os.execv('/usr/bin/dd', ['dd'] + a)
elif name == 'mkdtimg':
    if os.environ.get('FAIL_UNPACK'): sys.exit(1)
    data = json.loads(pathlib.Path(a[1]).read_text())
    base = a[a.index('-b') + 1]
    for i, overlay in enumerate(data): pathlib.Path(base + '.' + str(i)).write_text(json.dumps(overlay))
elif name == 'fdtget':
    mode = ''
    if a[0] == '-p': mode = 'props'; a = a[1:]
    elif a[0] == '-t': a = a[2:]
    data = json.loads(pathlib.Path(a[0]).read_text())
    if mode == 'props':
        if data.get('enumeration_error'): sys.exit(1)
        print('oplus,project-id' if 'project' in data else 'model')
    elif a[-1] == 'oplus,project-id':
        if data.get('project_error'): sys.exit(1)
        print(data['project'])
    elif a[-1] == 'oplus_cpa':
        if data.get('symbol_error'): sys.exit(1)
        print('/charge')
    elif a[-1] == 'oplus,protocol_list':
        if 'protocol' not in data: sys.exit(1)
        print(data['protocol'])
    else: sys.exit(1)
'''


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='op-unlocker-test-', dir=os.environ['TMP'])
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tools = self.root / 'tools'
        self.tools.mkdir()
        for name in ['getprop', 'id', 'dd', 'fdtget', 'fdtput', 'mkdtimg']:
            path = self.tools / name
            path.write_text(MOCK)
            path.chmod(0o755)
        self.blocks = self.root / 'blocks/by-name'
        self.blocks.mkdir(parents=True)
        self.vbmeta = self.blocks / 'vbmeta_a'
        self.dtbo = self.blocks / 'dtbo_a'
        self.avb(2)
        self.image([{'project': 24924, 'protocol': '4 44 2 55'}])
        self.props = {
            'ro.boot.slot_suffix': '_a', 'ro.boot.prjname': '24924',
            'ro.boot.verifiedbootstate': 'orange', 'ro.boot.flash.locked': '0',
            'ro.boot.vbmeta.device_state': 'unlocked', 'ro.boot.veritymode': 'enforcing',
            'ro.build.version.oplusrom': 'V15.0', 'ro.oplus.market.name': 'OPPO Pad 3',
            'ro.product.model': 'OPD2404', 'ro.product.device': 'erhai',
            'ro.build.version.release': '15', 'ro.build.version.sdk': '35',
        }
        self.props_file = self.root / 'props.json'
        self.writes = self.root / 'writes'
        self.env = dict(os.environ, OP_UNLOCKER_JQ='/usr/bin/jq', OP_UNLOCKER_BOOTCONFIG='/dev/null', OP_UNLOCKER_CMDLINE='/dev/null', PATH=str(self.tools) + ':/usr/bin:/bin',
                        OP_UNLOCKER_BLOCK_ROOT=str(self.root / 'blocks'),
                        OP_UNLOCKER_TOOLS_DIR=str(self.tools),
                        OP_UNLOCKER_WORK_ROOT=str(self.root / 'work'),
                        TEST_PROPS=str(self.props_file), TEST_WRITES=str(self.writes))

    def avb(self, flags):
        data = bytearray(256)
        data[:4] = b'AVB0'
        struct.pack_into('>I', data, 4, 1)
        struct.pack_into('>I', data, 120, flags)
        self.vbmeta.write_bytes(data)

    def image(self, overlays):
        self.dtbo.write_text(json.dumps(overlays))

    def run_status(self, **env):
        self.props_file.write_text(json.dumps(self.props))
        before = {p: hashlib.sha256(p.read_bytes()).digest() for p in self.blocks.iterdir()}
        result = subprocess.run(['sh', str(MODULE / 'scripts/status.sh')],
                                env=dict(self.env, **env), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        for path, digest in before.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), digest)
        if self.writes.exists():
            for line in self.writes.read_text().splitlines():
                output = next(arg[3:] for arg in line.split() if arg.startswith('of='))
                self.assertTrue(output.startswith(str(self.root / 'work') + '/'), line)
        if (self.root / 'work').exists():
            self.assertEqual(list((self.root / 'work').iterdir()), [])
        return json.loads(result.stdout)

    def test_dashboard_and_enabled_pps(self):
        data = self.run_status()
        for key, value in {'coloros': 'V15.0', 'device_name': 'OPPO Pad 3', 'model': 'OPD2404',
                           'codename': 'erhai', 'project': '24924', 'android': '15', 'sdk': '35',
                           'bootloader': 'UNLOCKED'}.items():
            self.assertEqual(data[key], value)
        self.assertEqual(data['avb_slots'][0]['state'], 'DISABLED')
        self.assertEqual(data['dtbo_slots'][0]['state'], 'ENABLED')
        self.assertEqual(data['dtbo_slots'][0]['size'], str(self.dtbo.stat().st_size))
        self.assertEqual(data['dtbo_slots'][0]['partition_sha256'], hashlib.sha256(self.dtbo.read_bytes()).hexdigest())

    def test_avb_header_flags_matrix(self):
        for flags, state in [(0, 'ENABLED'), (1, 'ENABLED'), (2, 'DISABLED'), (3, 'DISABLED'), (4, 'UNKNOWN'), (256, 'UNKNOWN')]:
            with self.subTest(flags=flags):
                self.avb(flags)
                self.assertEqual(self.run_status()['avb_slots'][0]['state'], state)

    def test_malformed_and_truncated_vbmeta(self):
        for data in [b'', b'AVB0', b'NOPE' + bytes(252)]:
            self.vbmeta.write_bytes(data)
            self.assertEqual(self.run_status()['avb_slots'][0]['state'], 'UNKNOWN')

    def test_unsupported_avb_version(self):
        raw = bytearray(self.vbmeta.read_bytes())
        struct.pack_into('>I', raw, 4, 2)
        self.vbmeta.write_bytes(raw)
        self.assertEqual(self.run_status()['avb_slots'][0]['state'], 'UNKNOWN')

    def test_missing_partitions(self):
        self.dtbo.unlink()
        self.vbmeta.unlink()
        data = self.run_status()
        self.assertEqual(data['avb_slots'][0]['state'], 'UNKNOWN')
        self.assertEqual(data['dtbo_slots'][0]['state'], 'UNKNOWN')

    def test_shared_avb_with_slotted_dtbo_and_active_b(self):
        self.props['ro.boot.slot_suffix'] = '_b'
        self.vbmeta.rename(self.blocks / 'vbmeta')
        self.dtbo.rename(self.blocks / 'dtbo_b')
        data = self.run_status()
        self.assertEqual(data['slot'], '_b')
        self.assertEqual([x['slot'] for x in data['avb_slots']], [''])
        self.assertTrue(data['avb_slots'][0]['partition'].endswith('/vbmeta'))
        self.assertEqual(data['dtbo_slots'][0]['state'], 'UNKNOWN')
        self.assertEqual(data['dtbo_slots'][1]['state'], 'ENABLED')
        self.assertTrue(data['dtbo_slots'][1]['partition'].endswith('/dtbo_b'))

    def test_unknown_active_slot_still_checks_named_partitions(self):
        self.props['ro.boot.slot_suffix'] = '_c'
        data = self.run_status()
        self.assertEqual(data['slot'], 'INVALID')
        self.assertEqual(data['avb_slots'][0]['state'], 'DISABLED')
        self.assertEqual(data['dtbo_slots'][0]['state'], 'ENABLED')
        self.assertEqual(data['dtbo_slots'][1]['state'], 'UNKNOWN')

    def test_both_slots_keep_opposite_avb_and_pps_states(self):
        self.props['ro.boot.slot_suffix'] = '_b'
        self.avb(0)
        other = bytearray(self.vbmeta.read_bytes())
        struct.pack_into('>I', other, 120, 2)
        (self.blocks / 'vbmeta_b').write_bytes(other)
        (self.blocks / 'dtbo_b').write_text(json.dumps([{'project': 24924, 'protocol': '2 33'}]))
        data = self.run_status()
        self.assertEqual(data['schema'], '6')
        self.assertEqual(data['slot'], '_b')
        self.assertEqual([(x['slot'], x['state']) for x in data['avb_slots']], [('_a', 'ENABLED'), ('_b', 'DISABLED')])
        self.assertEqual([(x['slot'], x['state']) for x in data['dtbo_slots']], [('_a', 'ENABLED'), ('_b', 'DISABLED')])
        calls = self.writes.read_text()
        self.assertIn('/_a/dtbo.img', calls)
        self.assertIn('/_b/dtbo.img', calls)

    def test_missing_slot_never_uses_unslotted_fallback(self):
        (self.blocks / 'vbmeta').write_bytes(self.vbmeta.read_bytes())
        (self.blocks / 'dtbo').write_bytes(self.dtbo.read_bytes())
        data = self.run_status()
        for family in ['avb_slots', 'dtbo_slots']:
            self.assertEqual([x['slot'] for x in data[family]], ['_a', '_b'])
            self.assertEqual(data[family][1]['state'], 'UNKNOWN')
            self.assertEqual(data[family][1]['partition'], '')

    def test_unslotted_only_layout_is_reported_once(self):
        self.props['ro.boot.slot_suffix'] = ''
        self.vbmeta.rename(self.blocks / 'vbmeta')
        self.dtbo.rename(self.blocks / 'dtbo')
        data = self.run_status()
        for family in ['avb_slots', 'dtbo_slots']:
            self.assertEqual([x['slot'] for x in data[family]], [''])
        self.assertEqual(data['avb_slots'][0]['state'], 'DISABLED')
        self.assertEqual(data['dtbo_slots'][0]['state'], 'ENABLED')

    def test_slot_discovery_without_boot_suffix_and_slot_fallback(self):
        self.props['ro.boot.slot_suffix'] = ''
        data = self.run_status()
        self.assertEqual(data['slot'], '')
        self.assertEqual([x['slot'] for x in data['avb_slots']], ['_a', '_b'])
        self.props['ro.boot.slot'] = 'b'
        self.assertEqual(self.run_status()['slot'], '_b')

    def test_corrupt_inactive_slot_does_not_hide_healthy_active_slot(self):
        (self.blocks / 'vbmeta_b').write_bytes(b'broken')
        (self.blocks / 'dtbo_b').write_bytes(b'broken')
        data = self.run_status()
        self.assertEqual(data['avb_slots'][0]['state'], 'DISABLED')
        self.assertEqual(data['dtbo_slots'][0]['state'], 'ENABLED')
        self.assertEqual(data['avb_slots'][1]['state'], 'UNKNOWN')
        self.assertEqual(data['dtbo_slots'][1]['state'], 'UNKNOWN')

    def test_slot_b_overlays_never_reuse_slot_a_extraction(self):
        self.image([{'project': 24924, 'protocol': '2 55'}, {'project': 24926, 'protocol': '2 33'}])
        (self.blocks / 'dtbo_b').write_text(json.dumps([{'project': 24924, 'protocol': '2 55'}]))
        data = self.run_status()
        self.assertEqual(data['dtbo_slots'][0]['state'], 'PARTIAL')
        self.assertEqual(data['dtbo_slots'][0]['total'], '2')
        self.assertEqual(data['dtbo_slots'][1]['state'], 'ENABLED')
        self.assertEqual(data['dtbo_slots'][1]['total'], '1')

    def test_kernel_boot_data_preferred_over_hidden_properties(self):
        bootconfig=self.root/'bootconfig';cmdline=self.root/'cmdline'
        bootconfig.write_text('androidboot.verifiedbootstate = "orange"\nandroidboot.vbmeta.device_state = "unlocked"\nandroidboot.slot_suffix = "_b"\n')
        cmdline.write_text('oplusboot.verifiedbootstate=orange androidboot.slot_suffix=_a')
        self.props.update({'ro.boot.verifiedbootstate':'green','ro.boot.flash.locked':'1','ro.boot.vbmeta.device_state':'locked'})
        data=self.run_status(OP_UNLOCKER_BOOTCONFIG=str(bootconfig),OP_UNLOCKER_CMDLINE=str(cmdline))
        self.assertEqual((data['verified_boot'],data['bootloader'],data['slot']),('orange','UNLOCKED','_b'))
        self.assertEqual((data['boot_source'],data['lock_source'],data['slot_source']),('bootconfig',)*3)
        self.assertEqual(data['boot_conflict'],'1')
        self.assertEqual(data['property_verified_boot'],'green')
        bootconfig.write_text('')
        cmdline.write_text('oplusboot.verifiedbootstate=orange androidboot.vbmeta.device_state=unlocked androidboot.slot=b')
        data=self.run_status(OP_UNLOCKER_BOOTCONFIG=str(bootconfig),OP_UNLOCKER_CMDLINE=str(cmdline))
        self.assertEqual((data['verified_boot'],data['bootloader'],data['slot']),('orange','UNLOCKED','_b'))
        self.assertEqual(data['boot_source'],'cmdline')
        bootconfig.write_text('androidboot.vbmeta.device_state = "unlocked"\nandroidboot.vbmeta.device_state = "locked"\nandroidboot.verifiedbootstate = "bad"\n')
        data=self.run_status(OP_UNLOCKER_BOOTCONFIG=str(bootconfig),OP_UNLOCKER_CMDLINE=str(cmdline))
        self.assertEqual(data['bootloader'],'UNKNOWN')
        self.assertTrue(all(item['patch_available']=='0' for item in data['dtbo_slots']))

    def test_avb_reads_resolved_partition_bytes_despite_hidden_properties(self):
        backing=self.root/'vbmeta-device'
        self.vbmeta.rename(backing)
        self.vbmeta.symlink_to(backing)
        for flags,state in [(0,'ENABLED'),(2,'DISABLED')]:
            self.avb(flags)
            for boot,lock,mode in [('green','1','enforcing'),('orange','0','disabled')]:
                self.props.update({'ro.boot.verifiedbootstate':boot,
                                   'ro.boot.flash.locked':lock,
                                   'ro.boot.veritymode':mode,
                                   'ro.boot.avb_version':'hidden'})
                slot=self.run_status()['avb_slots'][0]
                self.assertEqual((slot['state'],slot['flags']),(state,str(flags)))
                self.assertEqual(slot['partition'],str(backing.resolve()))

    def test_bootloader_matrix(self):
        for flash, device, state in [('1', 'locked', 'LOCKED'), ('0', '', 'UNLOCKED'), ('', 'unlocked', 'UNLOCKED'),
                                     ('1', 'unlocked', 'UNKNOWN'), ('0', 'locked', 'UNKNOWN'), ('', '', 'UNKNOWN'),
                                     ('bad', 'locked', 'UNKNOWN')]:
            self.props.update({'ro.boot.flash.locked': flash, 'ro.boot.vbmeta.device_state': device})
            self.assertEqual(self.run_status()['bootloader'], state)

    def test_nonroot_properties_available_partitions_unknown(self):
        data = self.run_status(TEST_UID='2000')
        self.assertEqual(data['device_name'], 'OPPO Pad 3')
        self.assertEqual(data['avb_slots'][0]['state'], 'UNKNOWN')
        self.assertEqual(data['dtbo_slots'][0]['state'], 'UNKNOWN')
        self.assertEqual(data['dtbo_slots'][0]['size'], '')
        self.assertEqual(data['dtbo_slots'][0]['partition_sha256'], '')
        self.assertFalse(self.writes.exists())

    def test_unsupported_and_unknown_device_no_dtbo_read(self):
        for project, expected in [('12345', 'UNSUPPORTED'), ('', 'UNKNOWN')]:
            self.props['ro.boot.prjname'] = project
            self.assertEqual(self.run_status()['dtbo_slots'][0]['state'], expected)
            self.assertFalse(self.writes.exists())

    def test_pps_states_and_alignment(self):
        cases = [
            ([{'project': 24924, 'protocol': '2 55'}], 'ENABLED'),
            ([{'project': 24924, 'protocol': '2 33'}, {'project': 24974, 'protocol': '2 55'}], 'DISABLED'),
            ([{'project': 24924, 'protocol': '2 55'}, {'project': 24926, 'protocol': '2 33'}], 'PARTIAL'),
            ([{'project': 24924, 'protocol': '4 2 55 18'}], 'DISABLED'),
            ([{'project': 24924, 'protocol': '2 55 1'}], 'UNKNOWN'),
            ([{'project': 24924, 'protocol': 'oops'}], 'UNKNOWN'),
            ([{'project': 24924}], 'UNKNOWN'),
            ([{'project': 24926, 'protocol': '2 55'}], 'UNKNOWN'),
            ([{'project': 24924, 'protocol': '2 55', 'project_error': True}], 'UNKNOWN'),
            ([{'project': 24924, 'protocol': '2 55', 'enumeration_error': True}], 'UNKNOWN'),
            ([{'project': 24924, 'protocol': '2 55', 'symbol_error': True}], 'UNKNOWN'),
            ([{'protocol': '2 55'}, {'project': 24924, 'protocol': '2 55'}], 'ENABLED'),
            ([], 'UNKNOWN'),
        ]
        for overlays, expected in cases:
            with self.subTest(overlays=overlays):
                self.image(overlays)
                self.assertEqual(self.run_status()['dtbo_slots'][0]['state'], expected)

    def test_unpack_failure(self):
        item=self.run_status(FAIL_UNPACK='1')['dtbo_slots'][0]
        self.assertEqual(item['state'], 'UNKNOWN')
        self.assertEqual(item['size'], str(self.dtbo.stat().st_size))
        self.assertEqual(item['partition_sha256'], hashlib.sha256(self.dtbo.read_bytes()).hexdigest())

    def test_missing_tools(self):
        self.assertEqual(self.run_status(OP_UNLOCKER_TOOLS_DIR=str(self.root / 'missing'))['dtbo_slots'][0]['state'], 'UNKNOWN')

    def test_property_fallback_and_json_escaping(self):
        self.props.pop('ro.oplus.market.name')
        self.props.pop('ro.build.version.oplusrom')
        self.props['ro.product.model'] = 'Device "quoted"\\\n\t\x01 中文'
        self.props['ro.build.version.opporom'] = 'V14'
        data = self.run_status()
        self.assertEqual(data['device_name'], self.props['ro.product.model'])
        self.assertEqual(data['coloros'], 'V14')

    @unittest.skipUnless(os.environ.get('OP_UNLOCKER_HOST_TOOLS'), 'Build host tools with build_native.py --host to enable real-format checks')
    def test_real_dtbo_formats(self):
        tools = Path(os.environ['OP_UNLOCKER_HOST_TOOLS'])
        def dtb(project, protocol):
            strings = b'oplus,project-id\0oplus_cpa\0oplus,protocol_list\0'
            def word(n): return struct.pack('>I', n)
            def padded(data): return data + bytes((-len(data)) % 4)
            def node(name): return word(1) + padded(name.encode() + b'\0')
            def prop(name, data): return word(3) + word(len(data)) + word(strings.index(name.encode() + b'\0')) + padded(data)
            tree = node('') + prop('oplus,project-id', word(project))
            tree += node('__symbols__') + prop('oplus_cpa', b'/charge\0') + word(2)
            tree += node('charge')
            if protocol is not None:
                tree += prop('oplus,protocol_list', b''.join(word(n) for n in protocol))
            tree += word(2) + word(2) + word(9)
            return struct.pack('>10I', 0xd00dfeed, 56+len(tree)+len(strings), 56, 56+len(tree), 40, 17, 16, 0, len(strings), len(tree)) + bytes(16) + tree + strings
        for protocols, expected in [([(24924, [2, 55])], 'ENABLED'),
                                    ([(24924, [2, 33]), (24974, [2, 55])], 'DISABLED'),
                                    ([(24924, [2, 55]), (24926, [2, 33])], 'PARTIAL'),
                                    ([(24924, [2, 55, 1])], 'UNKNOWN'),
                                    ([(24924, None)], 'UNKNOWN')]:
            paths = []
            for i, (project, protocol) in enumerate(protocols):
                path = self.root / f'real-{i}.dtb'
                path.write_bytes(dtb(project, protocol))
                paths.append(str(path))
            result = subprocess.run([str(tools/'mkdtimg'), 'create', str(self.dtbo), '--page_size=4096', *paths], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            if not (self.blocks / 'dtbo_b').exists():
                (self.blocks / 'dtbo_b').write_bytes(self.dtbo.read_bytes())
            data = self.run_status(OP_UNLOCKER_TOOLS_DIR=str(tools))
            self.assertEqual(data['dtbo_slots'][0]['state'], expected)
            self.assertEqual(data['dtbo_slots'][1]['state'], 'ENABLED')
        self.dtbo.write_bytes(b'corrupt DTBO')
        self.assertEqual(self.run_status(OP_UNLOCKER_TOOLS_DIR=str(tools))['dtbo_slots'][0]['state'], 'UNKNOWN')

    def test_patch_availability_rechecks_target_and_current_avb(self):
        self.image([{'project': 24924, 'protocol': '2 33'}])
        self.assertEqual(self.run_status()['dtbo_slots'][0]['patch_available'], '1')
        (self.blocks/'dtbo_b').write_bytes(self.dtbo.read_bytes())
        (self.blocks/'vbmeta_b').write_bytes(self.vbmeta.read_bytes())
        self.avb(0)
        data = self.run_status()
        self.assertEqual(data['dtbo_slots'][0]['patch_available'], '0')
        self.assertEqual(data['dtbo_slots'][1]['patch_available'], '0')
        self.assertIn('Current boot slot AVB ENABLED', data['dtbo_slots'][1]['patch_reason'])
        self.avb(2)
        self.props['ro.boot.flash.locked'] = '1'
        self.assertEqual(self.run_status()['dtbo_slots'][1]['patch_available'], '0')
        self.props['ro.boot.flash.locked'] = '0'
        self.props['ro.boot.slot_suffix'] = '_c'
        self.assertEqual(self.run_status()['dtbo_slots'][1]['patch_available'], '0')

    def test_module_has_no_boot_or_action_flash_entrypoint(self):
        for name in ['action.sh', 'service.sh', 'post-fs-data.sh']:
            self.assertFalse((MODULE / name).exists())
        self.assertEqual({p.name for p in (MODULE / 'bin').iterdir()}, {'fdtget', 'fdtput', 'mkdtimg', 'abl-inspect', 'jq'})
        for path in MODULE.rglob('*.sh'):
            result = subprocess.run(['sh', '-n', str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
