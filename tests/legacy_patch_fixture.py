"""Host checks with fake tools and a regular file standing in for DTBO.

Adapted from charge_modules/tests/test_erhai_action.py for slot-specific jobs.
All temporary artifacts require the user's TMP directory.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest



# This replaces every device/tool operation; no Android binaries are executed.
TOOL = r'''import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
name = Path(sys.argv[0]).name
a = sys.argv[1:]
with open(os.environ['TEST_LOG'], 'a') as f:
    f.write(name + ' ' + ' '.join(a) + '\n')

PROTOCOL = json.loads(os.environ.get('TEST_PROTOCOL', '[4, 44, 3, 80, 2, 55, 1, 18, 5, 18]'))
GROUPS = {
    'oplus_pps_charge': ['oplus,curr_max_ma', 'oplus,pps_strategy_normal_current', 'oplus,pps_strategy_high_current', 'oplus,pps_ibat_over_third', 'oplus,pps_ibat_over_oplus'],
    'oplus_vooc': ['oplus,vooc_power_max_w', 'oplus,vooc_curr_max', 'oplus,vooc_project', 'oplus,general_strategy_data', 'oplus,abnormal_adapter_current', 'oplus,abnormal_over_80w_adapter_current'],
    'oplus_monitor': ['track,wired_max_power', 'track,wired_fast_chg_scheme'],
    'oplus_sc8547a': ['oplus_spec,voocphy_current_default', 'oplus_spec,voocphy_ibat_over_current'],
}
STRATEGIES = {
    '/oplus_pps_charge': ['pps_charge_third_strategy', 'pps_charge_oplus_strategy'],
    '/oplus_sc8547a': ['svooc_charge_strategy'],
}
def desired():
    props = {'/oplus_cpa/oplus,protocol_list': PROTOCOL,
             '/oplus_chg_core/oplus,common-charge-icl-support': []}
    for label, names in GROUPS.items():
        for i, prop in enumerate(names):
            props['/' + label + '/' + prop] = [i + 1]
    for base, children in STRATEGIES.items():
        for i, child in enumerate(children):
            props[base + '/' + child + '/strategy_temp_0'] = [20 + i, 30 + i]
    props.update(json.loads(os.environ.get('TEST_EXTRA_PROPERTIES', '{}')))
    return props

if name == 'id':
    print(os.environ.get('TEST_UID', '0'))
elif name == 'getprop':
    props = {
        'ro.boot.prjname': os.environ.get('LIVE_PROJECT', '24924'),
        'ro.boot.slot_suffix': os.environ.get('BOOT_SLOT', '_a'),
        'ro.boot.verifiedbootstate': os.environ.get('AVB_BOOT', 'orange'),
        'ro.boot.flash.locked': os.environ.get('AVB_FLASH_LOCKED', '0'),
        'ro.boot.vbmeta.device_state': os.environ.get('AVB_DEVICE_STATE', 'unlocked'),
        'ro.boot.veritymode': os.environ.get('AVB_VERITY', 'enforcing'),
    }
    if os.environ.get('AVB_LOCK_ON_RECHECK'):
        counter = Path(os.environ['TEST_LOG']).parent / 'avb-check-count'
        checks = int(counter.read_text()) if counter.exists() else 0
        if a[0] == 'ro.boot.verifiedbootstate':
            checks += 1
            counter.write_text(str(checks))
        if checks >= 3:
            props.update({'ro.boot.verifiedbootstate': 'green', 'ro.boot.flash.locked': '1', 'ro.boot.vbmeta.device_state': 'locked'})
    print(props.get(a[0], ''))
elif name == 'dd':
    args = dict(x.split('=', 1) for x in a)
    if os.environ.get('FAIL_FLASH_SLOT') and Path(args['of']).name == 'dtbo' + os.environ['FAIL_FLASH_SLOT']:
        Path(args['of']).write_bytes(b'partial')
        sys.exit(1)
    if os.environ.get('FAIL_READBACK') and args['of'].endswith('/dtbo_readback.img'):
        sys.exit(1)
    if os.environ.get('FAIL_BACKUP') and '/backups/' in args['of']:
        sys.exit(1)
    if args['of'] == os.environ['ERHAI_DTBO_PART'] and os.environ.get('FAIL_FLASH'):
        Path(args['of']).write_bytes(b'partial')
        sys.exit(1)
    if args['of'] == os.environ['ERHAI_DTBO_PART'] and os.environ.get('CORRUPT_FLASH'):
        Path(args['of']).write_bytes(b'corrupt written image')
    else:
        shutil.copyfile(args['if'], args['of'])
    if os.environ.get('CHANGE_AFTER_BACKUP') and '/backups/' in args['of']:
        Path(os.environ['ERHAI_DTBO_PART']).write_bytes(b'externally changed')
    if os.environ.get('CHANGE_PROFILE_AFTER_BACKUP') and '/backups/' in args['of']:
        profile = Path(os.environ['CHANGE_PROFILE_AFTER_BACKUP'])
        config = json.loads(profile.read_text()); config['name'] += ' changed'
        profile.write_text(json.dumps(config))
elif name == 'busybox':
    sys.exit(subprocess.call(a))
elif name == 'fdtget':
    typed = a[0] == '-t'
    path = Path(a[2] if typed else a[1] if a[0] in ('-p', '-l') else a[0])
    obj = json.loads(path.read_text())
    node = a[3] if typed else a[2] if a[0] in ('-p', '-l') else a[1]
    is_cn = obj['project'] in (24924, 24926)
    is_ref = obj['project'] in (24974, 24976)
    if typed and a[-1] == 'oplus,project-id':
        if os.environ.get('FAIL_PROJECT') and path.name == 'dtb.3':
            sys.exit(1)
        if os.environ.get('MISSING_PROJECT') and path.name == 'dtb.3':
            sys.exit(1)
        print(obj['project'])
    elif node == '/__symbols__':
        if os.environ.get('FAIL_SYMBOL') and is_cn:
            sys.exit(1)
        print('/' + a[-1])
    elif a[0] == '-l':
        if os.environ.get('FAIL_REF_CHILDREN') and is_ref and node not in STRATEGIES:
            sys.exit(1)
        print('\n'.join(STRATEGIES.get(node, [])))
    elif a[0] == '-p':
        if node == '/':
            print('model' if os.environ.get('MISSING_PROJECT') and path.name == 'dtb.3' else 'oplus,project-id')
        else:
            if os.environ.get('FAIL_REF_ENUM') and is_ref and node not in STRATEGIES:
                sys.exit(1)
            print('\n'.join(key[len(node) + 1:] for key in obj['props'] if key.startswith(node + '/') and '/' not in key[len(node) + 1:]))
    elif a[-1] == 'model':
        print('test overlay')
    else:
        key = node + '/' + a[-1]
        if key not in obj['props']:
            sys.exit(1)
        values = obj['props'][key]
        if a[-1] == 'oplus,protocol_list' and is_cn:
            case = os.environ.get('STATUS_CASE')
            if case == 'missing':
                sys.exit(1)
            if case == 'locked':
                values = [4, 44, 2, 33]
            elif case == 'partial':
                values = PROTOCOL if path.name == 'dtb.2' else [2, 33]
            elif case == 'cross-pair':
                values = [4, 2, 55, 18]
            elif case == 'malformed':
                values = [2, 55, 1]
            elif case == 'unlocked':
                values = PROTOCOL
        print(' '.join(format(v, 'x') if a[1] == 'x' else str(v) for v in values))
elif name == 'fdtput':
    path = Path(a[2])
    obj = json.loads(path.read_text())
    obj['props'][a[3] + '/' + a[4]] = [int(v, 16 if a[1] == 'x' else 10) for v in a[5:]]
    path.write_text(json.dumps(obj))
elif name == 'mkdtimg':
    if a[0] == 'dump':
        if os.environ.get('FAIL_DUMP'):
            sys.exit(1)
        image = Path(a[1]).read_bytes()
        if image in (b'partial', b'corrupt written image'):
            sys.exit(1)
        projects = [24974, 24924] if os.environ.get('ONE_FAMILY') else [24974, 24976, 24924, 24926]
        print('dt_table_header:')
        print('magic = d7b7ab1e\nheader_size = 32\ndt_entry_size = 32\ndt_entries_offset = 32\npage_size = 4096\nversion = 0')
        print('dt_entry_count = ' + str(len(projects)))
        for i in range(len(projects)):
            print(f'dt_table_entry[{i}]:')
            for key in ['id','rev','custom[0]','custom[1]','custom[2]','custom[3]']: print(key + ' = 12345678')
        if '-b' not in a: sys.exit(0)
        prefix = a[a.index('-b') + 1]
        projects = [24974, 24924] if os.environ.get('ONE_FAMILY') else [24974, 24976, 24924, 24926]
        for i, project in enumerate(projects):
            props = desired()
            full_match = image == b'patched dtbo' or (image == b'mixed dtbo' and project == 24924)
            if project in (24924, 24926) and not full_match:
                props = {key: [v + 100 for v in values] for key, values in props.items()}
                props.pop('/oplus_chg_core/oplus,common-charge-icl-support')
                props['/oplus_cpa/oplus,protocol_list'] = PROTOCOL if image == b'pps-only dtbo' else [2, 33]
            if os.environ.get('NO_CN') and project in (24924, 24926):
                project = 0
            if os.environ.get('NO_REFERENCE') and project in (24974, 24976):
                project = 0
            Path(prefix + '.' + str(i)).write_text(json.dumps({'project': project, 'props': props}))
    else:
        for filename in (sorted(str(p) for p in Path('.').glob('dtb.*')) if a[0] == 'cfg_create' else a[2:]):
            if filename.startswith('dtb.'):
                obj = json.loads(Path(filename).read_text())
                if obj['project'] in (24924, 24926):
                    assert obj['props'] == desired(), 'Candidate did not receive every expected property'
        Path(a[1]).write_bytes(b'patched dtbo')
elif name == 'avbtool':
    if a[0] == 'info_image' and Path(a[a.index('--image') + 1]).name == 'vbmeta.img':
        data = Path(a[a.index('--image') + 1]).read_text()
        if not data.startswith('vbmeta:') or os.environ.get('FAIL_VBMETA_INFO'):
            sys.exit(1)
        print('Flags: ' + data.split(':', 1)[1])
    elif a[0] == 'info_image':
        flags = os.environ.get('AVB_FOOTER_FLAGS', '0')
        location = os.environ.get('AVB_ROLLBACK_LOCATION', '0')
        print("Image size: 4096\nHash Algorithm: sha256\nPartition Name: dtbo\nSalt: abcd\nAlgorithm: SHA256_RSA4096\nRollback Index: 0\nFlags: " + flags + "\nRollback Index Location: " + location + "\nRelease String: 'test'")
        if not os.environ.get('AVB_NO_PROP'):
            print("  Prop: test -> 'value'")
    elif a[0] == 'verify_image':
        image = Path(a[a.index('--image') + 1])
        assert image.exists()
        assert image.name == 'dtbo.img', 'Descriptor must resolve in the correct image directory'
        if image.parent.name == 'original':
            assert '--key' not in a
            if os.environ.get('FAIL_ORIGINAL_AVB'):
                sys.exit(1)
        else:
            assert Path(a[a.index('--key') + 1]).name == 'testkey_rsa4096.pem'
            if os.environ.get('FAIL_VERIFY'):
                sys.exit(1)
    elif a[0] == 'add_hash_footer':
        assert a[a.index('--flags') + 1] == os.environ.get('AVB_FOOTER_FLAGS', '0')
        assert a[a.index('--rollback_index_location') + 1] == os.environ.get('AVB_ROLLBACK_LOCATION', '0')

else:
    sys.exit('Unexpected fake tool: ' + name)
'''
