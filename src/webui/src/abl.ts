import { t } from './text'
export interface AblInfo {
  layout: { format: string; image_bytes: string; declared_bytes: string; payload_bytes: string; load_address: string; entry_address: string };
  sha256: string; canonical_sha256: string; metadata_sha256: string; certificate_subject: string;
  certificate_issuer: string; certificate_sha256: string; integrity: string; build_version: string; software_rollback: string;
}
export interface AblSlot { slot: string; partition: string; state: string; reason: string; sha256: string; size: string; flash_available: string; force_available: string; info: AblInfo | null; version_check: string; minimum_version: string }
export interface XblConfigSlot { slot: string; partition: string; state: string; version: string; reason: string }
export interface AblStatus {
  schema: string; profile: string; path: string; size: string; active_slot: string; pinned: string; sha256: string; pin_error: string; pin_warnings: string; pinned_info: AblInfo | null;
  certificate_check: string; current_certificate_sha256: string; log: string; slots: AblSlot[];
  baseline_version: string; xbl_config_slots: XblConfigSlot[];
}
function validVersion(value: string): boolean { return /^(0|[1-9][0-9]{0,9})$/.test(value) && Number(value) <= 4294967295 }
function validInfo(data: unknown): boolean {
  if (data === null) return true
  if (!data || typeof data !== 'object') return false
  const info = data as AblInfo
  if (['sha256', 'canonical_sha256', 'metadata_sha256', 'certificate_subject', 'certificate_issuer', 'certificate_sha256', 'integrity', 'build_version', 'software_rollback'].some(key => typeof (data as Record<string, unknown>)[key] !== 'string')
    || !info.layout || typeof info.layout !== 'object' || ['format', 'image_bytes', 'declared_bytes', 'payload_bytes', 'load_address', 'entry_address'].some(key => typeof (info.layout as Record<string, unknown>)[key] !== 'string')) return false
  return info.integrity === 'VERIFIED' && info.layout.format === 'Qualcomm MBN v7 / ELF32 ARM'
    && (info.software_rollback === '' || validVersion(info.software_rollback))
    && [info.sha256, info.canonical_sha256, info.metadata_sha256, info.certificate_sha256].every(value => /^[a-f0-9]{64}$/.test(value))
    && [info.layout.image_bytes, info.layout.declared_bytes, info.layout.payload_bytes].every(value => /^[1-9][0-9]{0,6}$/.test(value) && Number(value) <= 1048576)
    && Number(info.layout.declared_bytes) <= Number(info.layout.image_bytes)
    && Number(info.layout.payload_bytes) < Number(info.layout.declared_bytes)
    && [info.layout.load_address, info.layout.entry_address].every(value => /^0x[a-f0-9]{8}$/.test(value))
}
export function validateAbl(data: unknown): AblStatus {
  const fields = ['schema', 'active_slot', 'pinned', 'sha256', 'certificate_check', 'current_certificate_sha256', 'log', 'pin_error', 'pin_warnings', 'baseline_version']
  if (!data || typeof data !== 'object' || fields.some(key => typeof (data as Record<string, unknown>)[key] !== 'string')) throw new Error(t('opu_invalid_abl', 'Invalid ABL response.'))
  const value = data as AblStatus
  if (value.schema !== '6' || !['0', '1'].includes(value.pinned)
    || (value.baseline_version !== '' && !validVersion(value.baseline_version))
    || typeof value.active_slot !== 'string' || !/^(|[a-f0-9]{64})$/.test(value.sha256)
    || !validInfo(value.pinned_info) || (value.pinned === '0' && (value.pinned_info !== null || value.pin_error !== ''))
    || (value.pinned === '1' && (value.pin_error ? value.pinned_info !== null : !/^[a-f0-9]{64}$/.test(value.sha256) || (value.pinned_info !== null && value.pinned_info.sha256 !== value.sha256)))
    || !Array.isArray(value.slots) || value.slots.length < 1 || value.slots.length > 2
    || value.slots.some(item => !item || ['slot', 'partition', 'state', 'reason', 'sha256', 'size', 'flash_available', 'force_available', 'version_check', 'minimum_version'].some(key => typeof (item as unknown as Record<string, unknown>)[key] !== 'string')
      || !['UNKNOWN', 'INSPECTED', 'IDENTICAL', 'DIFFERENT'].includes(item.state)
      || !validInfo(item.info) || (item.state === 'UNKNOWN' ? item.info !== null : item.info === null || item.info.canonical_sha256 !== item.sha256)
      || !['NO_PIN', 'UNKNOWN', 'PASS', 'DOWNGRADE'].includes(item.version_check)
      || (item.minimum_version !== '' && !validVersion(item.minimum_version))
      || (['PASS', 'DOWNGRADE'].includes(item.version_check) && (!validVersion(item.minimum_version) || !validVersion(value.baseline_version)
        || !value.pinned_info || !validVersion(value.pinned_info.software_rollback)
        || Number(item.minimum_version) !== Number(value.baseline_version)
        || (item.version_check === 'PASS') !== (Number(value.pinned_info.software_rollback) >= Number(item.minimum_version))))
      || !['0', '1'].includes(item.flash_available) || !['0', '1'].includes(item.force_available) || !/^(|[a-f0-9]{64})$/.test(item.sha256))
    || (value.slots.length === 1 ? value.slots[0].slot !== '' : value.slots[0].slot !== '_a' || value.slots[1].slot !== '_b')
    || !Array.isArray(value.xbl_config_slots) || value.xbl_config_slots.length < 1 || value.xbl_config_slots.length > 2
    || value.xbl_config_slots.some(item => !item || ['slot', 'partition', 'state', 'version', 'reason'].some(key => typeof (item as unknown as Record<string, unknown>)[key] !== 'string')
      || !['VERIFIED', 'UNKNOWN'].includes(item.state) || (item.state === 'VERIFIED' ? !validVersion(item.version) : item.version !== ''))
    || (value.xbl_config_slots.length === 1 ? value.xbl_config_slots[0].slot !== '' : value.xbl_config_slots[0].slot !== '_a' || value.xbl_config_slots[1].slot !== '_b')) throw new Error(t('opu_invalid_abl', 'Invalid ABL response.'))
  const baseline = value.slots.length === 1 ? value.slots[0] : value.slots.find(item => item.slot === value.active_slot)
  const expectedHash = baseline?.info?.certificate_sha256 ?? ''
  const expectedCheck = value.pinned === '0' || value.pin_error ? 'NO_PIN'
    : !value.pinned_info || !expectedHash ? 'UNKNOWN'
    : value.pinned_info.certificate_sha256 === expectedHash ? 'MATCH' : 'MISMATCH'
  if (value.current_certificate_sha256 !== expectedHash || value.certificate_check !== expectedCheck) throw new Error(t('opu_invalid_abl', 'Invalid ABL response.'))
  return value
}
