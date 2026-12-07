import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import { createRequire } from 'node:module'
const require = createRequire(new URL('../src/webui/package.json', import.meta.url))
const { chromium } = require('playwright-core')
const root = process.env.WEBUI_ROOT ? path.resolve(process.env.WEBUI_ROOT) + path.sep : fileURLToPath(new URL('../src/webui/dist/', import.meta.url))
assert(process.env.TMPDIR && !process.env.TMPDIR.startsWith('/tmp'), 'Set TMPDIR under $TMP before running browser checks')
const server = createServer(async (req, res) => {
  try {
    const pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname)
    const file = path.resolve(root, '.' + (pathname === '/' ? '/index.html' : pathname))
    if (!file.startsWith(root)) throw Error('Outside root')
    const data = await readFile(file)
    const type = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' }[path.extname(file)] || 'application/octet-stream'
    res.writeHead(200, { 'Content-Type': type }); res.end(data)
  } catch { res.writeHead(404); res.end() }
})
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
const url = `http://127.0.0.1:${server.address().port}`
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, headless: true, args: ['--no-sandbox'] })
const errors = []
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.on('pageerror', e => errors.push(String(e)))
  await page.goto(url)
  await page.getByRole('heading', { name: 'Dashboard', exact: true }).waitFor()
  await page.getByRole('alert').filter({ hasText: 'Open this module' }).waitFor()
  assert.equal(await page.getByText('OPPO Pad 3', { exact: true }).count(), 0)
  await page.getByRole('tab', { name: 'Patches', exact: true }).click()
  await page.getByRole('heading', { name: 'DTBO Charge Patch', exact: true }).waitFor()
  await page.getByRole('tab', { name: 'Settings', exact: true }).click()
  await page.locator('#interface-scale').waitFor()
  console.log('PASS: unsupported browser shows unavailable states; all three tabs open')
  await page.getByText('Mode', { exact: true }).click()
  await page.getByText('Pure black', { exact: true }).click()
  await page.waitForFunction(() => document.documentElement.dataset.themeMode === 'amoled')
  await page.reload()
  await page.waitForFunction(() => document.documentElement.dataset.themeMode === 'amoled')
  await page.locator('#interface-scale').waitFor()
  const slider = page.locator('#interface-scale')
  await slider.fill('110'); await slider.dispatchEvent('change')
  await page.waitForFunction(() => getComputedStyle(document.documentElement).getPropertyValue('--op-unlocker-ui-scale') === '1.1')
  await page.reload()
  await page.waitForFunction(() => getComputedStyle(document.documentElement).getPropertyValue('--op-unlocker-ui-scale') === '1.1')
  await page.getByText('Accent color', { exact: true }).click()
  await page.getByText('Blue', { exact: true }).click()
  await page.waitForFunction(() => document.documentElement.dataset.monetSource === 'custom')
  await page.getByText('Color Style', { exact: true }).click()
  await page.getByText('Vibrant', { exact: true }).click()
  await page.getByText('Color Spec', { exact: true }).click()
  await page.getByText('SPEC_2021', { exact: true }).click()
  await page.reload()
  await page.waitForFunction(() => document.documentElement.dataset.paletteStyle === 'Vibrant' && document.documentElement.dataset.colorSpec === 'SPEC_2021')
  await page.getByRole('switch').click()
  await page.waitForFunction(() => document.documentElement.dataset.monet === 'false')
  assert.equal(await page.getByText('Accent color', { exact: true }).count(), 0)
  await page.reload()
  await page.waitForFunction(() => document.documentElement.dataset.monet === 'false')
  console.log('PASS: theme, scale, Monet toggle, accent, palette style and specification apply and persist')
  await page.getByText('Language', { exact: true }).click()
  await page.getByText('简体中文', { exact: true }).click()
  await page.waitForFunction(() => document.documentElement.lang === 'zh-CN')
  console.log('PASS: reference language setting reloads and translates settings')

  const fixture = {
    schema: '6', device_profile: { id: 'oppo-pad-3', name: 'OPPO Pad 3', matched: '1', error: '', actions: { dtbo_pps55: true, abl: true, recovery: true } }, coloros: 'V15.0', device_name: 'OPPO Pad 3', model: 'OPD2404', codename: 'erhai', project: '24924',
    android: '15', sdk: '35', slot: '_a', bootloader: 'UNLOCKED', bootloader_reason: 'Boot properties report unlocked',
    boot_source: 'bootconfig', lock_source: 'bootconfig', slot_source: 'bootconfig', boot_conflict: '1', property_verified_boot: 'green', property_flash_locked: '1', property_device_state: 'locked', verified_boot: 'orange', flash_locked: '0', vbmeta_device_state: 'unlocked', verity_mode: 'enforcing',
    avb_slots: [
      { slot: '_a', state: 'ENABLED', reason: 'Vbmeta verification is enabled', partition: '/dev/block/by-name/vbmeta_a', flags: '0' },
      { slot: '_b', state: 'DISABLED', reason: 'Vbmeta VERIFICATION_DISABLED bit is already set', partition: '/dev/block/by-name/vbmeta_b', flags: '2' },
    ],
    dtbo_slots: [
      { slot: '_a', state: 'ENABLED', reason: '1/1 supported CN overlays contain PPS protocol 2 at 55W', partition: '/dev/block/by-name/dtbo_a', size: '8388608', partition_sha256: 'd'.repeat(64), enabled: '1', total: '1', patch_available: '0', patch_reason: 'PPS55 is already enabled; no patch needed' },
      { slot: '_b', state: 'DISABLED', reason: '0/1 supported CN overlays contain PPS protocol 2 at 55W', partition: '/dev/block/by-name/dtbo_b', size: '8388608', partition_sha256: 'e'.repeat(64), enabled: '0', total: '1', patch_available: '0', patch_reason: 'Current boot slot AVB ENABLED' },
    ],
  }
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } })
  await context.addInitScript(fixture => {
    window.testFixture = fixture
    window.testCommands = []
    window.testFailure = false
    window.testJob = { state: 'IDLE', slot: '', exit_code: '', log: '' }
    window.testJobError = false
    window.testAblInfo = {
      layout: { format: 'Qualcomm MBN v7 / ELF32 ARM', image_bytes: '1048576', declared_bytes: '12088', payload_bytes: '4096', load_address: '0x9fa00000', entry_address: '0x00000000' },
      sha256: 'a'.repeat(64), canonical_sha256: 'a'.repeat(64), metadata_sha256: 'b'.repeat(64),
      certificate_subject: 'CN=OPLUS SM8750 Attestation', certificate_issuer: 'CN=OPLUS Intermediate', certificate_sha256: 'c'.repeat(64), integrity: 'VERIFIED', build_version: '', software_rollback: '0',
    }
    window.testAbl = {
      schema: '6', action_enabled: '1', profile_error: '', profile: 'abl', path: '', size: '', baseline_version: '0', xbl_config_slots: ['_a', '_b'].map(slot => ({ slot, partition: `/dev/block/by-name/xbl_config${slot}`, state: 'VERIFIED', version: '1', reason: 'Signed image version only; informational, not an ABL flash requirement' })), active_slot: '_b', pinned: '0', sha256: '', pin_error: '', pin_warnings: '', pinned_info: null,
      certificate_check: 'NO_PIN', current_certificate_sha256: 'c'.repeat(64), log: '',
      slots: ['_a', '_b'].map(slot => ({ slot, partition: `/dev/block/by-name/abl${slot}`, state: 'INSPECTED', reason: 'Embedded signature and payload hashes verified; hardware trust and version policy unknown', sha256: 'a'.repeat(64), partition_sha256: (slot === '_a' ? 'a' : 'b').repeat(64), expected_sha256: '', image_match: 'NO_PIN', size: '1048576', flash_available: '0', force_available: '0', version_check: 'NO_PIN', minimum_version: '', info: structuredClone(window.testAblInfo) })),
    }
    window.testRecovery = {
      schema: '6', action_enabled: '1', profile_error: '', profile: 'recovery', active_slot: '_b', pinned: '0', path: '', size: '', sha256: '', pin_error: '', pin_warnings: '', log: '',
      slots: ['_a','_b'].map((slot,index) => ({ slot, partition: `/dev/block/by-name/recovery${slot}`, size: String(index ? 134217728 : 104857600), sha256: 'b'.repeat(64), partition_sha256: 'b'.repeat(64), expected_sha256: '', image_match: 'NO_PIN', state: 'INSPECTED', reason: 'Recovery eligibility checks image size only', flash_available: '0', force_available: '0', info: null })),
    }
    window.testDiagnostics = Object.fromEntries(['vbmeta', 'xbl_config'].map(profile => [profile, {
      ...structuredClone(window.testRecovery), profile, action_enabled: '0',
      slots: window.testRecovery.slots.map(item => ({ ...item, reason: '', partition: `/dev/block/by-name/${profile}${item.slot}`, partition_sha256: (item.slot === '_a' ? 'e' : 'b').repeat(64) })),
    }]))
    window.ksu = { exec(command, _options, callback) {
      window.testCommands.push(command)
      if (command.includes('/op_unlocker/scripts/patch-job.sh')) {
        if (command.includes(' start ')) {
          if (window.testJobError) { queueMicrotask(() => window[callback](1, '', 'AVB enabled; action rejected')); return }
          window.testJob = { state: 'RUNNING', slot: command.split(' ').at(-1), exit_code: '', log: 'Starting DTBO patch\nBackup saved: /data/adb/op_unlocker/backups/test.img' }
        }
        queueMicrotask(() => window[callback](0, JSON.stringify(window.testJob), ''))
        return
      }
      if (command.includes('/op_unlocker/scripts/partition-flash.sh')) {
        const profile = command.match(/partition-flash\.sh (abl|recovery|dtbo|vbmeta|xbl_config)/)[1]
        if (command.includes(' download ')) {
          const target = command.split(' ').at(-1), slot = target === 'shared' ? '' : target
          if (window.testDownloadFailure) { queueMicrotask(() => window[callback](1, '', 'Partition download read/verification failed')); return }
          const path = `/sdcard/Download/${profile}${slot}-20261127-123456-test.img`
          queueMicrotask(() => window[callback](0, JSON.stringify({ slot, path, size: profile === 'dtbo' ? '8388608' : profile === 'abl' ? '1048576' : '104857600', sha256: 'e'.repeat(64) }), '')); return
        }
        const value = profile === 'abl' ? window.testAbl : profile === 'recovery' ? window.testRecovery : window.testDiagnostics[profile]
        if (command.includes(' files ')) {
          const path = atob(command.split(' ').at(-1))
          queueMicrotask(() => window[callback](0, JSON.stringify({ path, parent: '/sdcard', truncated: '0', entries: [{ name: 'images', path: '/sdcard/Documents/images', kind: 'directory', size: '' }, { name: 'abl.img', path: '/sdcard/Documents/images/abl.img', kind: 'file', size: '20000' }] }), '')); return
        }
        if (command.includes(' pin ')) {
          value.pinned = '1'; value.sha256 = 'a'.repeat(64); value.pin_error = ''; value.pin_warnings = ''
          value.path = new TextDecoder().decode(Uint8Array.from(atob(command.split(' ').at(-1)), c => c.charCodeAt(0)))
          value.size = value.path.includes('oversize') ? '120000000' : profile === 'abl' ? '20000' : '4096'
          if (profile === 'abl') {
            value.pinned_info = structuredClone(window.testAblInfo); value.pinned_info.layout.image_bytes = value.size; value.certificate_check = 'MATCH'; value.current_certificate_sha256 = value.slots[1].info.certificate_sha256
            value.slots[0].state = 'IDENTICAL'; value.slots[1].state = 'DIFFERENT'
            value.slots.forEach(item => { item.version_check = 'PASS'; item.minimum_version = '0'; item.force_available = '1' })
          } else if (profile === 'recovery') {
            value.slots.forEach(item => { const fits = Number(value.size) <= Number(item.size); item.state = fits ? 'FITS' : 'TOO_LARGE'; item.reason = fits ? 'Recovery eligibility checks image size only' : 'Image is larger than this partition'; item.force_available = item.flash_available = fits ? '1' : '0' })
          }
          value.log = 'Pinned file reference only: ' + value.path
          value.slots.forEach(item => { item.expected_sha256 = Number(value.size) > Number(item.size) ? '' : (value.action_enabled === '0' ? 'e' : 'a').repeat(64); item.image_match = item.expected_sha256 === item.partition_sha256 ? 'MATCH' : 'MISMATCH' })
        }
        if (command.includes(' preflight ')) { queueMicrotask(() => window[callback](0, JSON.stringify({ token: (profile === 'abl' ? 'd' : 'f').repeat(64), warnings: profile === 'abl' ? [...(value.certificate_check === 'MISMATCH' ? ['Pinned ABL signing certificate differs from current slot ABL'] : value.certificate_check === 'UNKNOWN' ? ['ABL signing certificate comparison unavailable for current slot'] : []), 'AVB _b: ENABLED (Vbmeta verification is enabled)'] : [] }), '')); return }
        if (command.includes(' flash ')) {
          const target = command.split(' flash ')[1].split(' ')[0]
          value.log = `${profile} ${target} full readback verified`
          value.slots.filter(item => target === 'both' || item.slot === target).forEach(item => { item.partition_sha256 = item.expected_sha256; item.image_match = 'MATCH' })
        }
        queueMicrotask(() => window[callback](0, JSON.stringify(value), '')); return
      }
      const status = command.includes('/op_unlocker/scripts/status.sh')
      if (status && window.testHang) return
      queueMicrotask(() => window[callback](status && window.testFailure ? 1 : 0,
        status ? JSON.stringify(window.testFixture) : 'light=#ff427b67\ndark=#ff96d5bc\n', ''))
    } }
  }, fixture)
  const native = await context.newPage()
  native.on('pageerror', e => errors.push(String(e)))
  await native.route('**/internal/colors.css', route => route.fulfill({ body: ':root { --surface: #ffffff; }', contentType: 'text/css' }))
  await native.goto(url)
  await native.getByRole('heading', { name: 'OPPO Pad 3', exact: true }).waitFor()
  await native.getByText('V15.0', { exact: true }).waitFor()
  await native.getByText('Device profile', { exact: true }).waitFor()
  await native.locator('dd').filter({ hasText: '/ oppo-pad-3' }).waitFor()
  await native.getByText('ENABLED', { exact: true }).waitFor()
  await native.waitForFunction(() => document.documentElement.dataset.monetSource === 'system')
  assert.equal(await native.getByRole('alert').count(), 0)
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'dashboard-phone.png'), fullPage: true })
  await native.getByRole('tab', { name: 'Patches', exact: true }).click()
  const card = native.locator('.patch-card').first()
  const showDetails = native.getByRole('button', { name: 'Show DTBO details', exact: true })
  assert.equal(await showDetails.getAttribute('aria-expanded'), 'false')
  await native.getByLabel('PPS55 slot summary', { exact: true }).getByText('Slot A · Active · ENABLED', { exact: true }).waitFor()
  await native.getByLabel('PPS55 slot summary', { exact: true }).getByText('Slot B · DISABLED', { exact: true }).waitFor()
  assert.equal(await native.getByRole('region', { name: 'DTBO Slot A · Active', exact: true }).count(), 0)
  const compactHeight = (await card.boundingBox()).height
  assert(compactHeight < 200, `compact card too tall: ${compactHeight}`)
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'patches-compact-phone.png'), fullPage: true })
  const openProfile = async () => {
    await native.getByRole('button', { name: /DTBO Charge Patch/ }).click()
    await profile.getByRole('tab', { name: 'Flash', exact: true }).click()
  }
  const profile = native.locator('dialog.patch-dialog')
  await openProfile()
  await profile.getByRole('heading', { name: 'Patch status: IDLE', exact: true }).waitFor()
  const dtboTabs = profile.getByRole('tablist', { name: 'DTBO images', exact: true })
  assert.equal(await dtboTabs.getByRole('tab').count(), 3)
  await dtboTabs.getByRole('tab', { name: 'Slot A · Active', exact: true }).click()
  await profile.getByRole('tabpanel').getByText('d'.repeat(64), { exact: true }).waitFor()
  await profile.getByRole('button', { name: 'Download this slot’s DTBO image', exact: true }).click()
  await profile.getByRole('status').filter({ hasText: '/sdcard/Download/dtbo_a-' }).waitFor()
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'dtbo-slot-a.png'), fullPage: true })
  await dtboTabs.getByRole('tab', { name: 'Slot B', exact: true }).click()
  await profile.getByRole('tabpanel').getByText('e'.repeat(64), { exact: true }).waitFor()
  assert.equal(await profile.getByRole('status').filter({ hasText: '/sdcard/Download/dtbo_a-' }).count(), 0)
  await native.evaluate(() => { window.testDownloadFailure = true })
  await profile.getByRole('button', { name: 'Download this slot’s DTBO image', exact: true }).click()
  await profile.getByRole('alert').filter({ hasText: 'Partition download read/verification failed' }).waitFor()
  await native.evaluate(() => { window.testDownloadFailure = false })
  await profile.getByRole('button', { name: 'Download this slot’s DTBO image', exact: true }).click()
  await profile.getByRole('status').filter({ hasText: '/sdcard/Download/dtbo_b-' }).waitFor()
  await dtboTabs.getByRole('tab', { name: 'Slot B', exact: true }).focus(); await native.keyboard.press('End')
  await dtboTabs.getByRole('tab', { name: 'Flash', exact: true }).waitFor()
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'dtbo-flash.png'), fullPage: true })
  await profile.getByText('PPS55 is already enabled; no patch needed', { exact: true }).waitFor()
  await profile.getByText('Current boot slot AVB ENABLED', { exact: true }).waitFor()
  assert.equal(await profile.getByRole('button', { name: 'Patch', exact: true }).count(), 0)
  await profile.getByRole('button', { name: 'Close', exact: true }).click()
  await native.evaluate(() => {
    window.testFixture.avb_slots[0].state = 'DISABLED'
    window.testFixture.dtbo_slots[1].patch_available = '1'
    window.testFixture.dtbo_slots[1].patch_reason = 'Ready to back up and patch this slot'
  })
  await openProfile()
  const patch = profile.getByRole('button', { name: 'Patch', exact: true })
  await patch.waitFor()
  assert.equal(await patch.isEnabled(), true)
  await patch.click()
  await profile.getByRole('heading', { name: 'Select DTBO slots', exact: true }).waitFor()
  const picker = profile.getByRole('group', { name: 'DTBO target slots', exact: true })
  const acknowledge = () => profile.getByRole('checkbox', { name: /^I understand/ }).check()
  assert.equal(await picker.getByRole('checkbox', { name: 'Slot A · Active', exact: true }).isDisabled(), true)
  await picker.getByText('Current boot slot', { exact: true }).waitFor()
  assert.equal(await profile.getByRole('button', { name: 'Continue', exact: true }).isDisabled(), true)
  assert.equal(await native.evaluate(() => window.testCommands.filter(command => command.includes('patch-job.sh start')).length), 0)
  await picker.getByRole('checkbox', { name: 'Slot B', exact: true }).check()
  const continueB = profile.getByRole('button', { name: 'Continue with Slot B', exact: true })
  assert.equal(await continueB.isDisabled(), true)
  await acknowledge()
  assert.equal(await continueB.isEnabled(), true)
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'slot-picker-one-phone.png'), fullPage: true })
  await continueB.click()
  await profile.getByRole('heading', { name: 'Patch status: RUNNING', exact: true }).waitFor()
  await profile.getByLabel('Patch log', { exact: true }).getByText(/Backup saved:/).waitFor()
  assert.equal(await patch.isDisabled(), true)
  await profile.getByRole('button', { name: 'Close', exact: true }).click()
  await openProfile()
  await profile.getByRole('heading', { name: 'Patch status: RUNNING', exact: true }).waitFor()
  await profile.getByLabel('Patch log', { exact: true }).getByText(/Backup saved:/).waitFor()
  await native.evaluate(() => {
    window.testJob = { state: 'SUCCEEDED', slot: '_b', exit_code: '0', log: 'Backup saved: test.img\nDone. Reboot with charger unplugged.' }
    Object.assign(window.testFixture.dtbo_slots[1], { state: 'ENABLED', enabled: '1', reason: '1/1 supported CN overlays contain PPS protocol 2 at 55W', patch_available: '0', patch_reason: 'PPS55 is already enabled; no patch needed' })
  })
  await profile.getByRole('heading', { name: 'Patch status: SUCCEEDED', exact: true }).waitFor()
  await profile.getByRole('heading', { name: 'Slot B · ENABLED', exact: true }).waitFor()
  assert.equal(await profile.getByRole('button', { name: 'Patch', exact: true }).count(), 0)
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'patch-dialog-success-phone.png'), fullPage: true })
  await profile.getByRole('button', { name: 'Close', exact: true }).click()
  await native.evaluate(() => {
    window.testFixture.slot = '_b'
    window.testJob = { state: 'IDLE', slot: '', exit_code: '', log: '' }
    for (const item of window.testFixture.dtbo_slots) Object.assign(item, { state: 'DISABLED', enabled: '0', patch_available: '1', patch_reason: 'Ready to back up and patch this slot' })
  })
  await openProfile()
  await patch.click()
  const currentB = picker.getByRole('checkbox', { name: 'Slot B · Active', exact: true })
  const choiceA = picker.getByRole('checkbox', { name: 'Slot A', exact: true })
  await currentB.waitFor()
  assert.equal(await currentB.isChecked(), false)
  await currentB.check()
  await choiceA.check()
  const continueBoth = profile.getByRole('button', { name: 'Continue with both slots', exact: true })
  assert.equal(await continueBoth.isDisabled(), true)
  await choiceA.uncheck()
  await continueB.waitFor()
  await choiceA.check()
  await profile.getByRole('button', { name: 'Back', exact: true }).click()
  await patch.click()
  assert.equal(await currentB.isChecked(), false)
  assert.equal(await choiceA.isChecked(), false)
  await currentB.check()
  await choiceA.check()
  await acknowledge()
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'slot-picker-both-phone.png'), fullPage: true })
  assert.equal(await native.evaluate(() => window.testCommands.filter(command => command.includes('patch-job.sh start')).length), 1)
  await continueBoth.click()
  await profile.getByRole('heading', { name: 'Patch status: RUNNING', exact: true }).waitFor()
  await profile.getByText('Target: Slots A + B', { exact: true }).waitFor()
  await profile.getByRole('button', { name: 'Close', exact: true }).click()
  await openProfile()
  await profile.getByText('Target: Slots A + B', { exact: true }).waitFor()
  await native.evaluate(() => {
    window.testJob = { state: 'FAILED', slot: 'both', exit_code: '1', log: 'Completed slot: _a\nSlot _b failed. Backup: test.img. No further slots will be patched.' }
    Object.assign(window.testFixture.dtbo_slots[0], { state: 'ENABLED', enabled: '1', patch_available: '0', patch_reason: 'PPS55 is already enabled; no patch needed' })
    window.testJobError = true
  })
  await profile.getByRole('heading', { name: 'Patch status: FAILED', exact: true }).waitFor()
  await profile.getByLabel('Patch log', { exact: true }).getByText(/Completed slot: _a/).waitFor()
  await patch.click()
  await picker.getByRole('checkbox', { name: 'Slot B · Active', exact: true }).check()
  await acknowledge()
  await continueB.click()
  await profile.getByRole('alert').getByText('AVB enabled; action rejected', { exact: true }).waitFor()
  await profile.getByLabel('Patch log', { exact: true }).getByText(/Backup: test.img/).waitFor()
  await native.evaluate(() => { window.testJob.state = 'INTERRUPTED'; window.testJob.log = 'Job interrupted. Inspect backup before rebooting.' })
  await profile.getByRole('heading', { name: 'Patch status: INTERRUPTED', exact: true }).waitFor()
  assert.equal(await patch.isDisabled(), true)
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'patch-dialog-interrupted-phone.png'), fullPage: true })
  await profile.getByRole('button', { name: 'Close', exact: true }).click()
  await native.evaluate(fixture => { window.testFixture = fixture; window.testJobError = false }, fixture)
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  console.log('PASS: Patch opens selection; current A/B marker, unavailable-slot disabling, one/both selection, Back, explicit acknowledgement/Continue, retained combined-job log and failure/rejection/interruption')
  await showDetails.click()
  const hideDetails = native.getByRole('button', { name: 'Hide DTBO details', exact: true })
  assert.equal(await hideDetails.getAttribute('aria-expanded'), 'true')
  await native.getByText('1 / 1', { exact: true }).waitFor()
  assert((await card.boundingBox()).height > compactHeight * 2)
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'patches-expanded-phone.png'), fullPage: true })
  await hideDetails.focus()
  await native.keyboard.press('Enter')
  assert.equal(await showDetails.getAttribute('aria-expanded'), 'false')
  assert.equal(await native.getByRole('region', { name: 'DTBO Slot A · Active', exact: true }).count(), 0)
  await native.keyboard.press('Space')
  assert.equal(await hideDetails.getAttribute('aria-expanded'), 'true')
  console.log('PASS: compact default retains both slot states; details expand/fold with keyboard and profile dialog works while folded')
  for (const state of ['DISABLED', 'PARTIAL', 'UNSUPPORTED', 'UNKNOWN']) {
    await native.evaluate(state => { window.testFixture.dtbo_slots[0].state = state }, state)
    await native.getByRole('button', { name: 'Refresh', exact: true }).click()
    await native.getByRole('region', { name: 'DTBO Slot A · Active', exact: true }).getByText(state, { exact: true }).waitFor()
  }
  const slotA = native.getByRole('region', { name: 'DTBO Slot A · Active', exact: true })
  const slotB = native.getByRole('region', { name: 'DTBO Slot B', exact: true })
  await slotA.getByText('UNKNOWN', { exact: true }).waitFor()
  await slotB.getByText('DISABLED', { exact: true }).waitFor()
  await native.evaluate(() => { window.testFixture.slot = '_b' })
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  await native.getByRole('region', { name: 'DTBO Slot B · Active', exact: true }).waitFor()
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'patches-ab-phone.png'), fullPage: true })
  await native.evaluate(() => { window.testFixture.slot = '_c' })
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  assert.equal(await native.getByRole('heading', { name: /Slot .*Active/ }).count(), 0)
  console.log('PASS: DTBO slots retain independent states; active slot B and unknown boot slot labelled correctly')
  await native.getByRole('tab', { name: 'Dashboard', exact: true }).click()
  await native.getByRole('region', { name: 'AVB Slot A', exact: true }).getByText('ENABLED', { exact: true }).waitFor()
  await native.getByText(/Read directly from each vbmeta partition header, without boot properties/).waitFor()
  await native.getByRole('region', { name: 'AVB Slot B', exact: true }).getByText('DISABLED', { exact: true }).waitFor()
  for (const invalid of ['state', 'duplicate', 'missing']) {
    await native.evaluate(kind => {
      window.testFixture.avb_slots = [
        { slot: '_a', state: 'ENABLED', reason: 'Slot A', partition: '/dev/block/by-name/vbmeta_a', flags: '0' },
        { slot: '_b', state: 'DISABLED', reason: 'Slot B', partition: '/dev/block/by-name/vbmeta_b', flags: '2' },
      ]
      if (kind === 'state') window.testFixture.avb_slots[1].state = 'BOGUS'
      if (kind === 'duplicate') window.testFixture.avb_slots[1].slot = '_a'
      if (kind === 'missing') window.testFixture.avb_slots.pop()
    }, invalid)
    await native.getByRole('button', { name: 'Refresh', exact: true }).click()
    await native.getByRole('alert').filter({ hasText: 'invalid state' }).waitFor()
  }
  console.log('PASS: invalid inactive-slot states, duplicate slots and incomplete A/B responses are rejected')
  await native.evaluate(() => {
    window.testFixture.avb_slots = [{ slot: '', state: 'DISABLED', reason: 'Shared vbmeta', partition: '/dev/block/by-name/vbmeta', flags: '2' }]
    window.testFixture.dtbo_slots = [{ slot: '', state: 'ENABLED', reason: 'Shared DTBO', partition: '/dev/block/by-name/dtbo', size: '8388608', partition_sha256: 'f'.repeat(64), enabled: '1', total: '1', patch_available: '0', patch_reason: 'PPS55 is already enabled; no patch needed' }]
    window.testFixture.slot = ''
  })
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  await native.getByRole('region', { name: 'AVB Shared / unslotted', exact: true }).waitFor()
  await native.getByRole('tab', { name: 'Patches', exact: true }).click()
  await native.getByRole('region', { name: 'DTBO Shared / unslotted', exact: true }).waitFor()
  await native.evaluate(() => { window.testJob = { state: 'IDLE', slot: '', exit_code: '', log: '' }; Object.assign(window.testFixture.dtbo_slots[0], {state:'DISABLED', enabled:'0', patch_available:'1', patch_reason:'Ready to back up and patch this slot'}) })
  await openProfile()
  await dtboTabs.getByRole('tab', { name: 'Shared / unslotted', exact: true }).click()
  await profile.getByRole('button', { name: 'Download this slot’s DTBO image', exact: true }).click()
  await profile.getByRole('status').filter({ hasText: '/sdcard/Download/dtbo-' }).waitFor()
  await dtboTabs.getByRole('tab', { name: 'Slot B', exact: true }).click()
  await profile.getByText('This slot is unavailable.', { exact: true }).waitFor()
  assert.equal(await profile.getByRole('button', { name: 'Download this slot’s DTBO image', exact: true }).count(), 0)
  await dtboTabs.getByRole('tab', { name: 'Flash', exact: true }).click()
  await patch.click()
  await picker.getByRole('checkbox', { name: 'Shared / unslotted', exact: true }).check()
  await acknowledge()
  await profile.getByRole('button', { name: 'Continue with Shared / unslotted', exact: true }).click()
  await profile.getByRole('heading', { name: 'Patch status: RUNNING', exact: true }).waitFor()
  await native.evaluate(() => { window.testJob = { state:'SUCCEEDED', slot:'shared', exit_code:'0', log:'Shared slot readback verified' }; Object.assign(window.testFixture.dtbo_slots[0], {state:'ENABLED', enabled:'1', patch_available:'0'}) })
  await profile.getByRole('heading', { name: 'Patch status: SUCCEEDED', exact: true }).waitFor()
  await profile.getByRole('button', { name: 'Close', exact: true }).click()
  console.log('PASS: shared DTBO tabs/download, unavailable Slot B and shared-target patch flow')
  console.log('PASS: AVB slot states remain independent; shared partitions render once without a false active label')
  await native.evaluate(() => { window.testFixture.device_name = '<img src=x onerror="window.injected=true">' })
  await native.getByRole('tab', { name: 'Dashboard', exact: true }).click()
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  await native.getByRole('heading', { name: '<img src=x onerror="window.injected=true">', exact: true }).waitFor()
  assert.equal(await native.evaluate(() => window.injected), undefined)
  assert.equal(await native.locator('img').count(), 0)
  console.log('PASS: KernelSU bridge, live dashboard, all PPS states, Monet resource read and escaped property text')
  await native.evaluate(() => { window.testFailure = true })
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  await native.getByRole('alert').filter({ hasText: 'failed or timed out' }).waitFor()
  assert.equal(await native.getByText('OPPO Pad 3', { exact: true }).count(), 0)
  await native.evaluate(() => { window.testFailure = false; window.testFixture.avb_slots[0].state = 'BOGUS' })
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  await native.getByRole('alert').filter({ hasText: 'invalid state' }).waitFor()
  await native.evaluate(() => { window.testHang = true })
  await native.clock.install()
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  await native.clock.fastForward(35001)
  await native.getByRole('alert').filter({ hasText: 'KernelSU did not respond' }).waitFor()
  await native.evaluate(() => { window.testHang = false })
  console.log('PASS: failed refresh clears stale values, invalid state is rejected and stalled bridge times out')
  await native.evaluate(fixture => { window.testFixture = fixture }, fixture)
  await native.getByRole('button', { name: 'Refresh', exact: true }).click()
  await native.getByRole('heading', { name: 'OPPO Pad 3', exact: true }).waitFor()
  for (const [width, height] of [[390, 844], [820, 1180], [1080, 800]]) {
    await native.setViewportSize({ width, height })
    for (const tab of ['Dashboard', 'Patches', 'Settings']) {
      await native.getByRole('tab', { name: tab, exact: true }).click()
      assert(await native.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `overflow on ${tab} at ${width}`)
    }
  }
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'settings-desktop.png'), fullPage: true })
  await native.getByRole('tab', { name: 'Patches', exact: true }).click()
  await hideDetails.click()
  for (const [width, height] of [[320, 720], [390, 844], [1292, 840]]) {
    await native.setViewportSize({ width, height })
    assert((await card.boundingBox()).height < 220, `compact card too tall at ${width}`)
    assert(await native.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `compact overflow at ${width}`)
  }
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'patches-compact-tablet.png'), fullPage: true })
  const commands = await native.evaluate(() => window.testCommands)
  assert(commands.every(command => command === 'timeout 30 sh /data/adb/modules/op_unlocker/scripts/status.sh' || command.includes('opu_color_user=') || command === 'sh /data/adb/modules/op_unlocker/scripts/patch-job.sh status' || command === 'sh /data/adb/modules/op_unlocker/scripts/patch-job.sh start _b' || command === 'sh /data/adb/modules/op_unlocker/scripts/patch-job.sh start both' || command === 'sh /data/adb/modules/op_unlocker/scripts/patch-job.sh start shared' || /^sh \/data\/adb\/modules\/op_unlocker\/scripts\/partition-flash\.sh dtbo download (_a|_b|shared)$/.test(command) || /^sh \/data\/adb\/modules\/op_unlocker\/scripts\/partition-flash\.sh (abl|recovery) status$/.test(command)))
  assert.equal(commands.filter(command => command.includes('patch-job.sh start')).length, 4)
  // Both profiles use the same reference picker, slot selection and confirmation.
  await native.getByRole('button', { name: /ABL Swap Status/ }).click()
  const abl = native.locator('dialog[aria-labelledby="abl-title"]')
  const ablTabs = abl.getByRole('tablist', { name: 'ABL images', exact: true })
  await abl.getByRole('tabpanel').getByText('Qualcomm MBN v7 / ELF32 ARM', { exact: true }).waitFor()
  await abl.getByRole('tabpanel').locator('dl').filter({ hasText: 'Partition SHA-256' }).getByText('a'.repeat(64), { exact: true }).waitFor()
  await abl.getByRole('button', { name: 'Download this slot’s ABL image', exact: true }).click()
  await abl.getByRole('status').filter({ hasText: '/sdcard/Download/abl_a-' }).waitFor()
  await ablTabs.getByRole('tab', { name: 'Slot A', exact: true }).focus(); await native.keyboard.press('End')
  assert.equal(await abl.locator('input[type=file]').count(), 0)
  await abl.getByRole('button', { name: 'Browse device files', exact: true }).click()
  await abl.getByRole('button', { name: /abl.img 20000 B/ }).click()
  await abl.getByLabel('Pinned image comparisons').getByText('Slot B · Active · DIFFERENT', { exact: true }).waitFor()
  await ablTabs.getByRole('tab', { name: '*Flash', exact: true }).waitFor()
  assert.equal(await native.locator('.abl-card .patch-update-dot').count(), 1)
  await abl.getByLabel('Pinned partition comparisons').getByText('Slot A · Matches pinned image', { exact: true }).waitFor()
  await abl.getByLabel('Pinned partition comparisons').getByText('Slot B · Active · Different from pinned image', { exact: true }).waitFor()
  const readRow = (dialog, label) => dialog.getByRole('tabpanel').locator('dt').filter({ hasText: new RegExp(`^${label}$`) }).locator('..').locator('dd').textContent()
  await ablTabs.getByRole('tab', { name: 'Slot B · Active', exact: true }).click()
  assert.equal(await readRow(abl, 'Partition SHA-256'), 'b'.repeat(64))
  assert.equal(await readRow(abl, 'Pinned file SHA-256'), 'a'.repeat(64))
  assert.equal(await readRow(abl, 'Pinned image comparison'), 'Different from pinned image')
  await ablTabs.getByRole('tab', { name: '*Flash', exact: true }).click()
  assert.equal(await abl.getByText('Anti-rollback fuse', { exact: true }).count(), 0)
  assert.equal(await abl.getByText('Device compatibility', { exact: true }).count(), 0)
  const certs = abl.getByRole('region', { name: 'Signing certificate comparison', exact: true })
  await certs.getByText('Slot B · Active · Matches current slot', { exact: true }).waitFor()
  assert.equal(await certs.getByText('c'.repeat(64), { exact: true }).count(), 2)
  await native.evaluate(() => { window.testAbl.slots[0].info.certificate_sha256 = 'd'.repeat(64) })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await certs.getByText('Slot B · Active · Matches current slot', { exact: true }).waitFor()
  await native.evaluate(() => { window.testAbl.slots[1].info.certificate_sha256 = 'e'.repeat(64); window.testAbl.current_certificate_sha256 = 'e'.repeat(64); window.testAbl.certificate_check = 'MISMATCH' })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await certs.getByText('Slot B · Active · Different from current slot', { exact: true }).waitFor()
  await native.evaluate(() => { window.testAbl.current_certificate_sha256 = 'f'.repeat(64) })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await abl.getByRole('alert').filter({ hasText: 'Invalid ABL response.' }).waitFor()
  await native.evaluate(() => { window.testAbl.slots[1].info.certificate_sha256 = 'c'.repeat(64); window.testAbl.current_certificate_sha256 = 'c'.repeat(64); window.testAbl.certificate_check = 'MATCH' })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await certs.getByText('Slot B · Active · Matches current slot', { exact: true }).waitFor()

  await native.evaluate(() => { window.testAbl.slots[0].info.software_rollback = '10' })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await abl.getByLabel('ABL version checks').getByText('Slot A · Meets ABL version requirement · Required ABL image ARV: 0', { exact: true }).waitFor()
  const imagePath = abl.getByRole('textbox', { name: 'Image path on this device', exact: true })
  await imagePath.fill('../not-absolute'); await abl.getByRole('button', { name: 'Pin file reference', exact: true }).click()
  await abl.getByRole('alert').filter({ hasText: 'absolute path' }).waitFor()
  const oddPath = "/sdcard/Documents/images/abl';$(touch injected) 中文.img"
  await imagePath.fill(oddPath); await abl.getByRole('button', { name: 'Pin file reference', exact: true }).click()
  await abl.locator('dd').getByText(oddPath, { exact: true }).waitFor()
  await native.evaluate(() => { window.testAbl.baseline_version = '2'; window.testAbl.slots[1].info.software_rollback = '2'; window.testAbl.slots.forEach(item => { item.version_check = 'DOWNGRADE'; item.minimum_version = '2' }) })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await abl.getByLabel('ABL version checks').getByText(/Slot A · Warning: ABL version downgrade/).waitFor()
  await native.evaluate(() => { window.testAbl.baseline_version = '0'; window.testAbl.slots[1].info.software_rollback = '0'; window.testAbl.slots.forEach(item => { item.version_check = 'PASS'; item.minimum_version = '0' }) })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await abl.getByRole('button', { name: 'Flash pinned image', exact: true }).click()
  const ablPicker = abl.getByRole('group', { name: 'ABL target slots', exact: true })
  await ablPicker.getByRole('checkbox', { name: 'Slot B · Active', exact: true }).check()
  const backupAck = abl.getByRole('checkbox', { name: 'I have already backed up existing ABL image.', exact: true })
  assert.equal(await backupAck.isChecked(), false)
  await abl.getByRole('checkbox', { name: 'I understand this replaces the selected partition and requires an external recovery plan.', exact: true }).check()
  assert.equal(await abl.getByRole('button', { name: 'Continue', exact: true }).isDisabled(), true)
  await backupAck.check(); await abl.getByRole('button', { name: 'Continue', exact: true }).click()
  const force = native.getByRole('dialog', { name: 'ONE GIANT WARNING: BYPASS FLASH PRECHECK', exact: true })
  await force.getByText(/Copy the existing partition image to an external device/).waitFor()
  const forceButton = force.getByRole('button', { name: 'Confirm and force flash', exact: true })
  assert.equal(await forceButton.isDisabled(), true)
  const failures = force.getByRole('group', { name: 'Acknowledge each failed precheck', exact: true }).getByRole('checkbox')
  assert.equal(await failures.count(),1)
  for (const box of await failures.all()) { assert.equal(await box.isChecked(), false); await box.check() }
  const forceAck = force.getByRole('checkbox', { name: 'I acknowledge every listed failure and accept responsibility. Enable force flash.', exact: true })
  await forceAck.check()
  await native.screenshot({ path: path.join(process.env.TMPDIR, 'abl-reference-force.png'), fullPage: true })
  await force.getByRole('button', { name: 'Back', exact: true }).click()
  assert.equal(await native.evaluate(() => window.testCommands.some(c => c.includes('partition-flash.sh abl flash'))),false)
  await abl.getByRole('button', { name: 'Continue', exact: true }).click()
  assert.equal(await failures.first().isChecked(),false)
  for (const box of await failures.all()) await box.check()
  await forceAck.check(); await forceButton.click()
  await abl.getByText('abl _b full readback verified', { exact: true }).waitFor()
  await ablTabs.getByRole('tab', { name: 'Flash', exact: true }).waitFor()
  assert.equal(await native.locator('.abl-card .patch-update-dot').count(), 0)
  // Current slot only: inactive differences, unknown slot and failed reads do not signal an update.
  for (const [active, currentMatch, inactiveMatch, marked] of [['_b','MATCH','MISMATCH',false], ['_b','MISMATCH','MATCH',true], ['','MISMATCH','MISMATCH',false], ['_b','UNKNOWN','MISMATCH',false]]) {
    await native.evaluate(({ active, currentMatch, inactiveMatch }) => {
      const value = window.testAbl
      value.active_slot = active; value.baseline_version = active ? '0' : ''; value.certificate_check = active ? 'MATCH' : 'UNKNOWN'; value.current_certificate_sha256 = active ? 'c'.repeat(64) : ''
      value.slots.forEach((item, index) => { item.image_match = index ? currentMatch : inactiveMatch; item.expected_sha256 = item.image_match === 'UNKNOWN' ? '' : 'a'.repeat(64); item.partition_sha256 = item.image_match === 'UNKNOWN' ? '' : (item.image_match === 'MATCH' ? 'a' : 'b').repeat(64); item.version_check = active ? 'PASS' : 'UNKNOWN'; item.minimum_version = active ? '0' : '' })
    }, { active, currentMatch, inactiveMatch })
    await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
    await ablTabs.getByRole('tab', { name: marked ? '*Flash' : 'Flash', exact: true }).waitFor()
    assert.equal(await native.locator('.abl-card .patch-update-dot').count(), marked ? 1 : 0)
  }
  await native.evaluate(() => { window.testAbl.active_slot = '_b'; window.testAbl.current_certificate_sha256 = 'c'.repeat(64); window.testAbl.pin_error = 'Referenced source changed; select it again'; window.testAbl.pinned_info = null; window.testAbl.certificate_check = 'NO_PIN'; window.testAbl.slots.forEach(item => { item.version_check = 'NO_PIN'; item.minimum_version = ''; item.force_available = '0'; item.image_match = 'NO_PIN'; item.expected_sha256 = '' }) })
  await abl.getByRole('button', { name: 'Recheck', exact: true }).click()
  await abl.getByRole('alert').filter({ hasText: 'source changed' }).waitFor()
  assert.equal(await abl.getByRole('button', { name: 'Flash pinned image', exact: true }).count(),0)
  assert.equal(await native.locator('.abl-card .patch-update-dot').count(),0)
  await abl.getByRole('button', { name: 'Close', exact: true }).click()
  const commandsAfterAbl=await native.evaluate(() => window.testCommands.filter(c => c.includes('partition-flash.sh')))
  assert.equal(commandsAfterAbl.some(c => / (begin|chunk) /.test(c)),false)
  assert.equal(commandsAfterAbl.some(c => c.includes('injected')),false)
  assert(commandsAfterAbl.some(c => c.endsWith('pin '+Buffer.from(oddPath).toString('base64'))))
  console.log('PASS: ABL uses encoded file references only; source drift blocks reuse; existing version warnings, backup and per-failure acknowledgements retained')
  await native.getByRole('button', { name: /Recovery Flash Status/ }).click()
  const recovery=native.locator('dialog[aria-labelledby="recovery-title"]')
  assert.equal(await recovery.getByText('Current ABL image ARV',{exact:true}).count(),0)
  await recovery.getByText(/Only image size is checked/).waitFor()
  await recovery.getByRole('tabpanel').getByText('b'.repeat(64), { exact: true }).waitFor()
  await recovery.getByRole('button',{name:'Download this slot’s Recovery image',exact:true}).click()
  await recovery.getByRole('status').filter({hasText:'/sdcard/Download/recovery_a-'}).waitFor()
  await recovery.getByRole('tab',{name:'Flash',exact:true}).click()
  const recoveryPath=recovery.getByRole('textbox',{name:'Image path on this device',exact:true})
  await recoveryPath.fill('/sdcard/Documents/images/oversize.img')
  await recovery.getByRole('button',{name:'Pin file reference',exact:true}).click()
  await recovery.getByRole('tab',{name:'*Flash',exact:true}).waitFor()
  assert.equal(await native.locator('.recovery-card .patch-update-dot').count(),1)
  await recovery.getByRole('button',{name:'Flash pinned image',exact:true}).click()
  const recoveryPicker=recovery.getByRole('group',{name:'Recovery target slots',exact:true})
  assert.equal(await recoveryPicker.getByRole('checkbox',{name:'Slot A',exact:true}).isDisabled(),true)
  await recoveryPicker.getByRole('checkbox',{name:'Slot B · Active',exact:true}).check()
  for (const box of await recovery.locator(':scope > label input[type=checkbox]').all()) { assert.equal(await box.isChecked(),false); await box.check() }
  await recovery.getByRole('button',{name:'Continue',exact:true}).click()
  const normal=native.getByRole('dialog',{name:'Confirm partition flash',exact:true})
  assert.equal(await normal.getByRole('group').count(),0)
  const normalButton=normal.getByRole('button',{name:'Confirm and flash',exact:true})
  assert.equal(await normalButton.isDisabled(),true)
  await normal.getByRole('checkbox',{name:'I accept responsibility for the selected image and partitions.',exact:true}).check()
  await normalButton.click()
  await recovery.getByText('recovery _b full readback verified',{exact:true}).waitFor()
  await recovery.getByRole('tab',{name:'Flash',exact:true}).waitFor()
  await recovery.getByRole('tab', { name: 'Slot B · Active', exact: true }).click()
  assert.equal(await readRow(recovery, 'Partition SHA-256'), 'a'.repeat(64))
  assert.equal(await readRow(recovery, 'Pinned file SHA-256'), 'a'.repeat(64))
  assert.equal(await readRow(recovery, 'Pinned image comparison'), 'Matches pinned image')
  await recovery.getByRole('tab', { name: 'Flash', exact: true }).click()
  assert.equal(await native.locator('.recovery-card .patch-update-dot').count(),0)
  await recoveryPath.fill('/sdcard/Documents/images/recovery.img');await recovery.getByRole('button',{name:'Pin file reference',exact:true}).click()
  await recovery.getByRole('button',{name:'Flash pinned image',exact:true}).click()
  for (const box of await recoveryPicker.getByRole('checkbox').all()) await box.check()
  for (const box of await recovery.locator(':scope > label input[type=checkbox]').all()) await box.check()
  await recovery.getByRole('button',{name:'Continue',exact:true}).click()
  await normal.getByRole('checkbox',{name:'I accept responsibility for the selected image and partitions.',exact:true}).check()
  await native.screenshot({path:path.join(process.env.TMPDIR,'recovery-confirm.png'),fullPage:true})
  await normalButton.click();await recovery.getByText('recovery both full readback verified',{exact:true}).waitFor()
  assert.equal(await native.locator('.recovery-card .patch-update-dot').count(),0)
  // Shared layouts compare their only target even without an A/B boot slot.
  await native.evaluate(() => { window.testRecoveryBeforeShared = structuredClone(window.testRecovery); const value = window.testRecovery; value.active_slot = ''; value.slots = [value.slots[0]]; Object.assign(value.slots[0], { slot: '', partition: '/dev/block/by-name/recovery', image_match: 'MISMATCH', partition_sha256: 'b'.repeat(64) }) })
  await recovery.getByRole('button',{name:'Recheck',exact:true}).click()
  await recovery.getByRole('tab',{name:'*Flash',exact:true}).waitFor()
  assert.equal(await native.locator('.recovery-card .patch-update-dot').count(),1)
  // Invalid hash responses clear both stale status and its red dot.
  await native.evaluate(() => { window.testRecovery.slots[0].partition_sha256 = 'invalid' })
  await recovery.getByRole('button',{name:'Recheck',exact:true}).click()
  await recovery.getByRole('alert').filter({hasText:'Invalid partition flasher response.'}).waitFor()
  assert.equal(await native.locator('.recovery-card .patch-update-dot').count(),0)
  await recovery.getByRole('tab',{name:'Flash',exact:true}).waitFor()
  await native.evaluate(() => { window.testRecovery = window.testRecoveryBeforeShared; window.testRecovery.action_enabled = '0'; window.testRecovery.slots.forEach(item => { item.flash_available = item.force_available = '0' }) })
  await recovery.getByRole('button',{name:'Recheck',exact:true}).click()
  await recovery.getByRole('alert').filter({hasText:'This action is disabled in the selected device profile.'}).waitFor()
  assert.equal(await recovery.getByRole('button',{name:'Flash pinned image',exact:true}).count(),0)
  assert.equal(await recovery.getByRole('button',{name:'Pin file reference',exact:true}).count(),0)
  await recovery.getByRole('tab',{name:'Slot A',exact:true}).click()
  await recovery.getByRole('button',{name:'Download this slot’s Recovery image',exact:true}).click()
  await recovery.getByRole('status').filter({hasText:'/sdcard/Download/recovery_a-'}).waitFor()
  await recovery.getByRole('button',{name:'Close',exact:true}).click()
  for (const [profile, title] of [['vbmeta', 'vbmeta Comparison'], ['xbl_config', 'XBL Configuration Comparison']]) {
    await native.getByRole('button', {name: title, exact: true}).click()
    const viewer = native.locator(`dialog[aria-labelledby="${profile}-title"]`)
    await viewer.getByRole('tabpanel').getByText('No pinned image', {exact: true}).waitFor()
    await viewer.getByRole('tab', {name: 'Reference', exact: true}).click()
    await viewer.getByRole('textbox', {name: 'Image path on this device', exact: true}).fill(`/sdcard/${profile}.img`)
    await viewer.getByRole('button', {name: 'Pin file reference', exact: true}).click()
    await viewer.getByText('Slot A · Matches pinned image', {exact: true}).waitFor()
    assert.equal(await viewer.getByRole('button', {name: 'Flash pinned image', exact: true}).count(), 0)
    await viewer.getByRole('tab', {name: 'Slot A', exact: true}).click()
    assert.equal(await readRow(viewer, 'Partition SHA-256'), 'e'.repeat(64))
    assert.equal(await readRow(viewer, 'Pinned file SHA-256'), 'a'.repeat(64))
    assert.equal(await readRow(viewer, 'Padded pinned image SHA-256'), 'e'.repeat(64))
    assert.equal(await readRow(viewer, 'Pinned image comparison'), 'Matches pinned image')
    await viewer.getByRole('tab', {name: 'Slot B · Active', exact: true}).click()
    assert.equal(await readRow(viewer, 'Pinned image comparison'), 'Different from pinned image')
    await viewer.getByRole('button', {name: 'Close', exact: true}).click()
  }
  console.log('PASS: all reference profiles show per-slot partition and pinned hashes, padding, and match results')
  await native.evaluate(() => {
    window.testFixture.device_profile = { id:'oneplus-13', name:'OnePlus 13 (CPH2653)', matched:'1', error:'', actions:{dtbo_pps55:false, abl:true, recovery:true} }
    window.testFixture.project = '23821'
    window.testFixture.dtbo_slots.forEach(item => Object.assign(item, { state:'UNSUPPORTED', enabled:'0', total:'0', patch_available:'0', reason:'DTBO charge check is unavailable in the selected device profile' }))
    window.testRecovery.action_enabled = '1'
  })
  await native.getByRole('button',{name:'Refresh',exact:true}).click()
  await native.getByRole('button',{name:'Refresh',exact:true}).waitFor({state:'visible'})
  assert.equal(await native.getByRole('button',{name:/DTBO Charge Patch Status/}).count(),0)
  assert.equal(await native.getByRole('button',{name:/Show DTBO details/}).count(),0)
  for (const profile of ['abl','recovery']) {
    await native.getByRole('button',{name:profile==='abl'?/ABL Swap Status/:/Recovery Flash Status/}).click()
    const current=native.getByRole('dialog')
    await current.getByRole('tab',{name:'Slot A',exact:true}).click()
    await current.getByRole('button',{name:`Download this slot’s ${profile==='abl'?'ABL':'Recovery'} image`,exact:true}).waitFor()
    await current.getByRole('tab',{name:'Slot B · Active',exact:true}).click()
    await current.getByRole('tab',{name:/Flash/,exact:true}).click()
    await current.getByRole('textbox',{name:'Image path on this device',exact:true}).waitFor()
    await current.getByRole('button',{name:'Close',exact:true}).click()
  }
  await native.getByRole('tab',{name:'Dashboard',exact:true}).click()
  await native.getByText('OnePlus 13 (CPH2653) / oneplus-13',{exact:true}).waitFor()
  await native.getByRole('tab',{name:'Patches',exact:true}).click()
  await native.screenshot({path:path.join(process.env.TMPDIR,'oneplus-13-patches.png'),fullPage:true})
  console.log('PASS: OnePlus 13 hides DTBO and retains A/B/Flash panels and downloads for ABL/Recovery')
  await native.evaluate(() => { window.testFixture.device_profile = { id:'', name:'', matched:'0', error:'Invalid or ambiguous device profiles; actions disabled', actions:{dtbo_pps55:false, abl:false, recovery:false} } })
  await native.getByRole('button',{name:'Refresh',exact:true}).click()
  await native.getByRole('alert').filter({hasText:'Invalid or ambiguous device profiles; actions disabled'}).waitFor()
  console.log('PASS: selected JSON device profile is displayed; disabled actions hide pin/flash but retain downloads; invalid profile errors remain visible')
  console.log('PASS: Recovery uses the shared UI; independent size limits, no ABL policy gate, explicit downloads, unchecked backup and normal checked confirmation for one/both slots')
  // Exercise the same reference/confirmation controls in both Chinese catalogs.
  for (const language of ['zh-CN','zh-TW']) {
    await native.goto(`${url}/?lang=${language}#patches`)
    const traditional=language==='zh-TW'
    await native.getByRole('heading',{name:traditional?'補丁':'补丁',exact:true}).waitFor()
    await native.getByRole('button',{name:traditional?/DTBO 充電補丁/:/DTBO 充电补丁/}).click()
    const translatedDtbo=native.locator('dialog[aria-labelledby="patch-dialog-title"]')
    await translatedDtbo.getByRole('tab',{name:traditional?'槽位 A · 當前':'槽位 A · 当前',exact:true}).waitFor()
    await translatedDtbo.getByRole('button',{name:traditional?'下載此槽位的 DTBO 映像':'下载此槽位的 DTBO 映像',exact:true}).click()
    await translatedDtbo.getByRole('status').filter({hasText:'/sdcard/Download/dtbo_a-'}).waitFor()
    await translatedDtbo.getByRole('tab',{name:traditional?'刷寫':'刷写',exact:true}).click()
    await translatedDtbo.getByRole('heading',{name:traditional?'補丁狀態：空閒':'补丁状态：空闲',exact:true}).waitFor()
    await translatedDtbo.getByRole('button',{name:traditional?'關閉':'关闭',exact:true}).click()
    for (const profile of ['abl','recovery']) {
      await native.getByRole('button',{name: profile==='abl' ? traditional?/ABL 替換 狀態與日誌/:/ABL 替换 状态与日志/ : traditional?/Recovery 刷寫 狀態與日誌/:/Recovery 刷写 状态与日志/}).click()
      const current=native.getByRole('dialog')
      await current.getByRole('tab',{name:traditional?'刷寫':'刷写',exact:true}).click()
      await current.getByRole('textbox',{name:traditional?'此裝置上的映像路徑':'此设备上的映像路径',exact:true}).fill('/sdcard/Documents/images/image.img')
      await current.getByRole('button',{name:traditional?'固定檔案引用':'固定文件引用',exact:true}).click()
      await current.getByRole('tab',{name:traditional?'*刷寫':'*刷写',exact:true}).waitFor()
      await current.getByLabel(traditional?'固定映像分區比較':'固定映像分区比较').getByText(traditional?/與固定映像不同/:/与固定映像不同/).first().waitFor()
      await current.getByRole('button',{name:traditional?'刷寫固定映像':'刷写固定映像',exact:true}).click()
      await current.getByRole('group').getByRole('checkbox').first().check()
      for (const box of await current.locator(':scope > label input[type=checkbox]').all()) await box.check()
      await current.getByRole('button',{name:traditional?'繼續':'继续',exact:true}).click()
      const warning=native.getByRole('dialog',{name:profile==='abl' ? traditional?'重大警告：繞過刷寫預檢查':'重大警告：绕过刷写预检查' : traditional?'確認刷寫分區':'确认刷写分区',exact:true})
      await warning.getByText(traditional?/刷寫前請將現有分區映像複製到外部裝置/:/刷写前请将现有分区映像复制到外部设备/).waitFor()
      await warning.getByRole('button',{name:'返回',exact:true}).click()
      await current.getByRole('button',{name:'返回',exact:true}).click()
      await current.getByRole('button',{name:traditional?'關閉':'关闭',exact:true}).click()
    }
  }
  console.log('PASS: Simplified/Traditional Chinese shared reference picker and ABL/Recovery confirmation flows')
  for (const [locale, title] of [['zh-Hans-CN', '概览'], ['zh-Hant-HK', '概覽']]) {
    const autoContext = await browser.newContext({ locale })
    const autoPage = await autoContext.newPage()
    await autoPage.goto(url)
    await autoPage.getByRole('heading', { name: title, exact: true }).waitFor()
    await autoContext.close()
  }
  console.log('PASS: Simplified/Traditional Chinese dashboard, patch profiles, local image controls, ABL version diagnostics and automatic script/region locale selection')
  // Serve changed translation assets against the same compiled JavaScript.
  const translationsContext = await browser.newContext({ locale: 'en-US' })
  const translationsPage = await translationsContext.newPage()
  translationsPage.on('pageerror', error => errors.push(String(error)))
  const languages = JSON.parse(await readFile(path.join(root, 'locales/languages.json'), 'utf8'))
  let bundle = { opu_dashboard: '独立 JSON 翻译', opu_dashboard_intro: '替换\n后生效' }
  const requests = []
  translationsPage.on('request', request => requests.push(new URL(request.url()).pathname))
  await translationsPage.route('**/locales/strings/zh-CN.json', route => route.fulfill({ json: bundle }))
  await translationsPage.goto(`${url}/?lang=zh-CN`)
  await translationsPage.getByRole('heading', { name: '独立 JSON 翻译', exact: true }).waitFor()
  await translationsPage.getByRole('tab', { name: 'Patches', exact: true }).waitFor()
  assert.equal(await translationsPage.locator('.page-header > p').textContent(), '替换\n后生效')
  bundle = { opu_dashboard: '无需重建即可替换' }
  await translationsPage.reload()
  await translationsPage.getByRole('heading', { name: '无需重建即可替换', exact: true }).waitFor()
  await translationsPage.getByText('Your device, at a glance.', { exact: true }).waitFor()
  // Register a new language using only its index entry and JSON data file.
  await translationsPage.route('**/locales/languages.json', route => route.fulfill({ json: { ...languages, 'eo': 'Esperanto' } }))
  await translationsPage.route('**/locales/strings/eo.json', route => route.fulfill({ json: { opu_dashboard: 'Superrigardo', opu_target: 'Celo: %s' } }))
  await translationsPage.goto(`${url}/?lang=eo`)
  await translationsPage.getByRole('heading', { name: 'Superrigardo', exact: true }).waitFor()
  assert.equal(await translationsPage.locator('html').getAttribute('lang'), 'eo')
  await translationsPage.getByRole('tab', { name: 'Settings', exact: true }).click()
  await translationsPage.getByText('Language', { exact: true }).click()
  await translationsPage.getByText('Esperanto', { exact: true }).first().waitFor()
  // Invalid, missing or non-string selected data must still open in English.
  for (const response of [{ body: '{invalid' }, { json: { opu_dashboard: 42 } }, { json: [] }, { json: null }, { status: 404, body: '' }]) {
    await translationsPage.unroute('**/locales/strings/zh-CN.json')
    await translationsPage.route('**/locales/strings/zh-CN.json', route => route.fulfill(response))
    await translationsPage.goto(`${url}/?lang=zh-CN`)
    await translationsPage.getByRole('heading', { name: 'Dashboard', exact: true }).waitFor()
    assert.equal(await translationsPage.locator('html').getAttribute('lang'), 'en')
  }
  // Reject path-like language codes in the independently replaceable index.
  await translationsPage.unroute('**/locales/languages.json')
  await translationsPage.route('**/locales/languages.json', route => route.fulfill({ json: { en: 'English', '../bad': 'Invalid' } }))
  await translationsPage.goto(`${url}/?lang=../bad`)
  await translationsPage.getByRole('heading', { name: 'Dashboard', exact: true }).waitFor()
  assert(!requests.some(request => request.endsWith('.xml') || request.includes('/bad.json')))
  await translationsContext.close()
  console.log('PASS: JSON bundle replacement and new language registration without rebuilding; English missing-key/malformed/missing-bundle fallback, newlines and index validation')
  assert.deepEqual(errors, [])
  console.log('PASS: responsive layout, explicit patch command boundary and no runtime errors')
} finally {
  await browser.close()
  await new Promise(resolve => server.close(resolve))
}
