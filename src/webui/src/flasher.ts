import { exec, isKsuWebui } from 'kernelsu-alt'
import { validateAbl, type AblInfo } from './abl'
import { t } from './text'
export const partitionProfiles = {
  abl: { name: 'ABL', nameKey: 'opu_abl_name', title: 'ABL Swap', titleKey: 'opu_abl', introKey: 'opu_abl_reference_intro', intro: 'Reference an ABL file on this device, compare both slots, and review prechecks before flashing. A pin does not establish boot compatibility.' },
  recovery: { name: 'Recovery', nameKey: 'opu_recovery_name', title: 'Recovery Flash', titleKey: 'opu_recovery', introKey: 'opu_recovery_intro', intro: 'Reference an existing Recovery image. Only image size is checked against each selected partition; format, signature and boot compatibility are not validated.' },
  vbmeta: { name: 'vbmeta', nameKey: 'opu_vbmeta', title: 'vbmeta Comparison', titleKey: 'opu_vbmeta_compare', introKey: 'opu_reference_compare_intro', intro: 'Pin a local image to compare it with the installed partition in each slot.' },
  xbl_config: { name: 'XBL Configuration', nameKey: 'opu_xbl_config', title: 'XBL Configuration Comparison', titleKey: 'opu_xbl_compare', introKey: 'opu_reference_compare_intro', intro: 'Pin a local image to compare it with the installed partition in each slot.' },
} as const
export type ReferenceProfile = keyof typeof partitionProfiles
export type FlashProfile = 'abl' | 'recovery'
export type PartitionKind = FlashProfile | 'dtbo'
export function isFlashProfile(profile: ReferenceProfile): profile is FlashProfile { return profile === 'abl' || profile === 'recovery' }
export interface FlashSlot {
  slot: string; partition: string; state: string; reason: string; sha256: string; size: string;
  partition_sha256: string; expected_sha256: string; image_match: 'MATCH' | 'MISMATCH' | 'UNKNOWN' | 'NO_PIN';
  flash_available: string; force_available: string; info: AblInfo | null; version_check?: string; minimum_version?: string;
}
export interface FlashStatus {
  action_enabled: string; profile_error: string;
  schema: string; profile: string; active_slot: string; pinned: string; path: string; size: string; sha256: string;
  pin_error: string; pin_warnings: string; log: string; slots: FlashSlot[];
}
export function currentFlashSlot(value: FlashStatus | null): FlashSlot | undefined {
  return value?.slots.length === 1 ? value.slots[0] : value?.slots.find(item => item.slot === value.active_slot)
}
export function hasPendingFlash(value: FlashStatus | null): boolean {
  return value?.pinned === '1' && !value.pin_error && currentFlashSlot(value)?.image_match === 'MISMATCH'
}
export interface Preflight { token: string; warnings: string[] }
export interface StorageEntry { name: string; path: string; kind: 'file' | 'directory'; size: string }
export interface StorageDirectory { path: string; parent: string; entries: StorageEntry[]; truncated: string }
const validSize = (value: string) => /^[1-9][0-9]{0,15}$/.test(value) && Number.isSafeInteger(Number(value))
const validHash = (value: string) => /^[a-f0-9]{64}$/.test(value)
function invalid(): never { throw new Error(t('opu_invalid_flash', 'Invalid partition flasher response.')) }
async function execute(profile: ReferenceProfile | 'dtbo', args: string): Promise<unknown> {
  if (profile === 'dtbo') {
    if (!/^download (_a|_b|shared)$/.test(args)) invalid()
  } else if (!Object.hasOwn(partitionProfiles, profile) || (!isFlashProfile(profile) && !/^(status$|(pin|files) )/.test(args))) invalid()
  if (!isKsuWebui()) throw new Error(t('opu_need_ksu', 'Open this module’s WebUI from KernelSU to read device status.'))
  let timer: ReturnType<typeof setTimeout> | undefined
  const result = await Promise.race([
    exec(`sh /data/adb/modules/op_unlocker/scripts/partition-flash.sh ${profile} ${args}`),
    new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error(t('opu_flash_timeout', 'Partition operation timed out. Recheck the log before trying again.'))), 60000) }),
  ]).finally(() => clearTimeout(timer))
  if (result.errno !== 0) throw new Error(result.stderr.trim().slice(-2000) || t('opu_flash_error', 'Partition operation failed.'))
  return JSON.parse(result.stdout)
}
let operations: Promise<unknown> = Promise.resolve()
function command(profile: ReferenceProfile | 'dtbo', args: string): Promise<unknown> {
  const next = operations.catch(() => undefined).then(() => execute(profile, args))
  operations = next
  return next
}
function status(data: unknown, profile: ReferenceProfile): FlashStatus {
  const fields = ['schema', 'profile', 'active_slot', 'pinned', 'path', 'size', 'sha256', 'pin_error', 'pin_warnings', 'log', 'action_enabled', 'profile_error']
  if (!data || typeof data !== 'object' || fields.some(key => typeof (data as Record<string, unknown>)[key] !== 'string')) invalid()
  const value = data as FlashStatus
  if (value.schema !== '6' || value.profile !== profile || !['0', '1'].includes(value.pinned)
    || !['0', '1'].includes(value.action_enabled) || ((!!value.profile_error || !isFlashProfile(profile)) && value.action_enabled !== '0')
    || !['', '_a', '_b', 'INVALID'].includes(value.active_slot)
    || (value.pinned === '1' && !value.pin_error && (!value.path.startsWith('/') || !validSize(value.size) || !validHash(value.sha256)))
    || (value.pinned === '0' && [value.path, value.size, value.sha256, value.pin_error].some(Boolean))
    || !Array.isArray(value.slots) || value.slots.length < 1 || value.slots.length > 2
    || value.slots.some(item => !item || ['slot', 'partition', 'state', 'reason', 'sha256', 'size', 'partition_sha256', 'expected_sha256', 'image_match', 'flash_available', 'force_available'].some(key => typeof (item as unknown as Record<string, unknown>)[key] !== 'string')
      || !['0', '1'].includes(item.flash_available) || !['0', '1'].includes(item.force_available)
      || (value.action_enabled === '0' && (item.flash_available !== '0' || item.force_available !== '0'))
      || (item.size !== '' && !validSize(item.size)) || (item.sha256 !== '' && !validHash(item.sha256))
      || (item.partition_sha256 !== '' && !validHash(item.partition_sha256)) || (item.expected_sha256 !== '' && !validHash(item.expected_sha256))
      || !['MATCH', 'MISMATCH', 'UNKNOWN', 'NO_PIN'].includes(item.image_match)
      || ((value.pinned === '0' || !!value.pin_error) ? item.image_match !== 'NO_PIN' || item.expected_sha256 !== '' : item.image_match === 'NO_PIN')
      || (item.image_match === 'UNKNOWN' && item.expected_sha256 !== '')
      || (['MATCH', 'MISMATCH'].includes(item.image_match) && (!validHash(item.partition_sha256) || !validSize(item.size)
        || (Number(value.size) > Number(item.size) ? item.image_match !== 'MISMATCH' || item.expected_sha256 !== ''
          : !validHash(item.expected_sha256) || (item.image_match === 'MATCH') !== (item.partition_sha256 === item.expected_sha256))))
      || (item.force_available === '1' && (value.pinned !== '1' || !!value.pin_error || !validSize(item.size) || Number(value.size) > Number(item.size))))
    || (value.slots.length === 1 ? value.slots[0].slot !== '' : value.slots[0].slot !== '_a' || value.slots[1].slot !== '_b')) invalid()
  if (profile === 'abl') validateAbl(value)
  else if (value.slots.some(item => !['UNKNOWN', 'INSPECTED', 'FITS', 'TOO_LARGE'].includes(item.state) || item.info !== null)) invalid()
  return value
}
function encodePath(path: string): string {
  const bytes = new TextEncoder().encode(path)
  if (!path.startsWith('/') || bytes.length > 4096 || /[\u0000-\u001f\u007f]/.test(path)) throw new Error(t('opu_path_invalid', 'Enter an absolute path to a file in device storage.'))
  return btoa(String.fromCharCode(...bytes))
}
export async function readPartition(profile: ReferenceProfile): Promise<FlashStatus> { return status(await command(profile, 'status'), profile) }
export async function pinFile(profile: ReferenceProfile, path: string): Promise<FlashStatus> { return status(await command(profile, `pin ${encodePath(path)}`), profile) }
export async function browseFiles(profile: ReferenceProfile, path: string): Promise<StorageDirectory> {
  const value = await command(profile, `files ${encodePath(path)}`) as StorageDirectory
  if (!value || ![value.path, value.parent].every(item => typeof item === 'string' && item.startsWith('/'))
    || !['0', '1'].includes(value.truncated) || !Array.isArray(value.entries) || value.entries.length > 200
    || value.entries.some(item => !item || typeof item.name !== 'string' || typeof item.path !== 'string' || !item.path.startsWith('/') || typeof item.size !== 'string' || !['file', 'directory'].includes(item.kind) || (item.kind === 'file' && !validSize(item.size)))) invalid()
  value.entries.sort((a, b) => a.kind === b.kind ? a.name.localeCompare(b.name) : a.kind === 'directory' ? -1 : 1)
  return value
}
function validTarget(target: string) { if (!['_a', '_b', 'both', 'shared'].includes(target)) invalid() }
export async function preflightFlash(profile: FlashProfile, target: string): Promise<Preflight> {
  validTarget(target)
  const value = await command(profile, `preflight ${target}`) as Preflight
  if (!value || !validHash(value.token) || !Array.isArray(value.warnings) || value.warnings.length > 40 || value.warnings.some(item => typeof item !== 'string' || item.length > 2000)) invalid()
  return value
}
export async function flashPartition(profile: FlashProfile, target: string, review: Preflight, backedUp: boolean): Promise<FlashStatus> {
  validTarget(target)
  if (!validHash(review.token) || !backedUp) invalid()
  return status(await command(profile, `flash ${target} ${review.token} ${review.warnings.length ? 'force' : 'checked'} backed-up`), profile)
}
export async function downloadPartition(profile: PartitionKind, slot: string): Promise<string> {
  validTarget(slot)
  if (slot === 'both') invalid()
  const value = await command(profile, `download ${slot || 'shared'}`) as { slot: string; path: string; size: string; sha256: string }
  if (!value || value.slot !== (slot === 'shared' ? '' : slot) || typeof value.path !== 'string'
    || !new RegExp(`^/sdcard/Download/${profile}${slot === 'shared' ? '' : slot}-[A-Za-z0-9-]+\\.img$`).test(value.path)
    || !validSize(value.size) || !validHash(value.sha256)) invalid()
  return `${value.path}\nSHA256: ${value.sha256}`
}
