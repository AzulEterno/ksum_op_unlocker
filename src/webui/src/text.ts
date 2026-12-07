import { i18n } from './i18n'
export function t(key: string, fallback: string, ...args: unknown[]): string {
  const value = i18n.t(key, ...args)
  if (value !== key) return value
  let index = 0
  return fallback.replace(/%s/g, () => String(args[index++] ?? '%s'))
}
export function stateText(state: string): string { return t(`opu_state_${state.toLowerCase()}`, state) }
export function imageMatchText(state: string, pinError = ''): string {
  if (pinError) return t('opu_abl_pin_invalid', 'Pinned image needs attention')
  switch (state) {
    case 'MATCH': return t('opu_image_match', 'Matches pinned image')
    case 'MISMATCH': return t('opu_image_mismatch', 'Different from pinned image')
    case 'NO_PIN': return t('opu_no_pin', 'No pinned image')
    default: return t('opu_unknown', 'Unknown')
  }
}
export function slotLabel(slot: string, active = ''): string {
  if (!slot || slot === 'shared') return t('opu_shared', 'Shared / unslotted')
  if (slot === 'both') return t('opu_slots_both', 'Slots A + B')
  const label = slot === '_a' ? t('opu_slot_a', 'Slot A') : t('opu_slot_b', 'Slot B')
  return slot === active ? `${label} · ${t('opu_active', 'Active')}` : label
}
// Saved diagnostic logs retain their original text; translate common status reasons.
const reasons: Record<string, string> = {
  'Pinned ABL signing certificate differs from current slot ABL': 'cert_mismatch',
  'ABL signing certificate comparison unavailable for current slot': 'cert_unknown',
  'Recovery eligibility checks image size only': 'recovery_size',
  'Image is larger than this partition': 'image_too_large',
  'Partition missing or unreadable': 'partition_missing',
  "Kernel boot state unavailable; property fallback may be hidden or modified": 'kernel_missing',
  "Pinned image digest changed since import": 'pin_changed',
  "Device identity changed since pinning": 'context_changed',
  "Pinned ABL integrity/signature/layout verification failed": 'pin_invalid',
  "Active ABL baseline unavailable": 'baseline_unknown',

  'Signed image version only; informational, not an ABL flash requirement': 'xbl_info',
  'XBL configuration image is missing, unreadable or unsupported': 'xbl_unknown',
  'Root access is required to read vbmeta': 'diagnostic_0',
  'Vbmeta partition is missing or unreadable for this slot': 'diagnostic_1',
  'Invalid or truncated AVB header': 'diagnostic_2',
  'Unsupported AVB header version': 'diagnostic_3',
  'Unsupported AVB flags': 'diagnostic_4',
  'PPS55 has not been inspected': 'diagnostic_5',
  'DTBO charge check is unavailable in the selected device profile': 'diagnostic_6',
  'DTBO action is disabled in the selected device profile': 'diagnostic_6',
  'Bundled jq is unavailable; actions disabled': 'profile_jq',
  'Missing or oversized device profiles; actions disabled': 'profile_missing',
  'Invalid or ambiguous device profiles; actions disabled': 'profile_invalid',
  'Cannot select device profile; actions disabled': 'profile_select',
  'Cannot identify running project (ro.boot.prjname)': 'diagnostic_7',
  'Root access is required to read DTBO': 'diagnostic_8',
  'DTBO partition is missing or unreadable for this slot': 'diagnostic_9',
  'DTBO inspection tools are unavailable': 'diagnostic_10',
  'Cannot create private inspection directory': 'diagnostic_11',
  'Cannot read DTBO': 'diagnostic_12',
  'Cannot unpack DTBO': 'diagnostic_13',
  'Cannot classify a DTBO overlay': 'diagnostic_14',
  'Cannot read a supported CN charging protocol': 'diagnostic_15',
  'Malformed CN charging protocol': 'diagnostic_16',
  'No overlay matches the running project': 'diagnostic_17',
  'Invalid target slot': 'diagnostic_18',
  'Target does not match the DTBO partition layout': 'diagnostic_19',
  'Cannot determine the current boot slot': 'diagnostic_20',
  'Target DTBO is missing or not readable/writable': 'diagnostic_21',
  'Patch/signing tools are unavailable': 'diagnostic_22',

  'Boot observations report unlocked': 'unlocked',
  'Boot observations report locked': 'locked',
  'Bootloader lock observations are missing, invalid or conflicting': 'lock_unknown',
  'Boot properties report unlocked': 'unlocked',
  'Boot properties report locked': 'locked',
  'Bootloader lock properties conflict': 'lock_conflict',
  'Bootloader lock properties are missing or invalid': 'lock_unknown',
  'Vbmeta verification is enabled': 'avb_enabled',
  'Vbmeta VERIFICATION_DISABLED bit is already set': 'avb_disabled',
  'PPS55 is already enabled; no patch needed': 'already_enabled',
  'Ready to back up and patch this slot': 'ready',
  'Unsupported or unidentified device': 'unsupported_device',
  'Bootloader must report consistent orange/unlocked state': 'need_unlocked',
  'Root access is required': 'root_required',
  'ABL partition missing or unreadable': 'abl_missing',
  'Embedded signature and payload hashes verified; hardware trust and version policy unknown': 'abl_inspected',
  'Installed ABL layout or signature verification failed': 'abl_invalid',
  'Unsupported ABL partition size': 'abl_size',
  'Cannot determine ABL partition size': 'abl_size_unknown',
}
export function reasonText(reason: string): string {
  if (reasons[reason]) return t(`opu_reason_${reasons[reason]}`, reason)
  const pps = reason.match(/^(\d+)\/(\d+) supported CN overlays contain PPS protocol (\d+) at (\d+)W$/)
  if (pps) return t('opu_reason_profile_pps', '%s/%s supported CN overlays contain PPS protocol %s at %sW', pps[1], pps[2], pps[3], pps[4])
  const avb = reason.match(/^(Target|Current boot slot) AVB (ENABLED|DISABLED|UNKNOWN)(?:: (.*))?$/)
  if (avb) return t(avb[1] === 'Target' ? 'opu_reason_target_avb' : 'opu_reason_current_avb', avb[1] + ' AVB %s%s', stateText(avb[2]), avb[3] ? `: ${reasonText(avb[3])}` : '')
  const downgrade = reason.match(/^ABL downgrade: candidate (\d+) is lower than required version (\d+) for (.+)$/)
  if (downgrade) return t('opu_warn_downgrade', reason, downgrade[1], downgrade[2], slotLabel(downgrade[3]))
  const version = reason.match(/^ABL version check unavailable for (.+)$/)
  if (version) return t('opu_warn_version', reason, slotLabel(version[1]))
  const boot = reason.match(/^Bootloader\/verified boot prerequisite failed: (.*) \/ (.*)$/)
  if (boot) return t('opu_warn_boot', reason, stateText(boot[1]), boot[2])
  const observedAvb = reason.match(/^AVB (.*): (ENABLED|DISABLED|UNKNOWN) \((.*)\)$/)
  if (observedAvb) return t('opu_warn_avb', reason, slotLabel(observedAvb[1]), stateText(observedAvb[2]), reasonText(observedAvb[3]))
  return reason
}
