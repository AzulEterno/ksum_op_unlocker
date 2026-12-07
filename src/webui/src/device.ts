import { exec, isKsuWebui } from 'kernelsu-alt'
import { t } from './text'

export interface PartitionStatus {
  slot: string; state: string; reason: string; partition: string;
}
export interface AvbStatus extends PartitionStatus { flags: string }
export interface DtboStatus extends PartitionStatus { enabled: string; total: string; patch_available: string; patch_reason: string; size: string; partition_sha256: string }
export interface DeviceProfile { id: string; name: string; matched: string; error: string; actions: { dtbo_pps55: boolean; abl: boolean; recovery: boolean } }
export interface DeviceStatus {
  device_profile: DeviceProfile;
  schema: string; coloros: string; device_name: string; model: string; codename: string;
  project: string; android: string; sdk: string; slot: string; bootloader: string;
  bootloader_reason: string; verified_boot: string; flash_locked: string;
  vbmeta_device_state: string; verity_mode: string; boot_source: string; lock_source: string; slot_source: string; boot_conflict: string; property_verified_boot: string; property_flash_locked: string; property_device_state: string;
  avb_slots: AvbStatus[]; dtbo_slots: DtboStatus[];
}

function validSlots(value: unknown, fields: string[], states: string[]): boolean {
  if (!Array.isArray(value) || value.length < 1 || value.length > 2) return false
  if (value.some(item => !item || typeof item !== 'object'
    || ['slot', 'state', 'reason', 'partition', ...fields].some(key => typeof item[key] !== 'string')
    || !states.includes(item.state))) return false
  const slots = value.map(item => item.slot)
  return slots.length === 1 ? slots[0] === '' : slots.includes('_a') && slots.includes('_b')
}

export async function readDeviceStatus(): Promise<DeviceStatus> {
  if (!isKsuWebui()) throw new Error(t('opu_need_ksu', 'Open this module’s WebUI from KernelSU to read device status.'))
  let timer: ReturnType<typeof setTimeout> | undefined
  const result = await Promise.race([
    exec('timeout 30 sh /data/adb/modules/op_unlocker/scripts/status.sh'),
    new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error(t('opu_no_response', 'KernelSU did not respond. Reopen the WebUI and try again.'))), 35000)
    }),
  ]).finally(() => clearTimeout(timer))
  if (result.errno !== 0) throw new Error(t('opu_device_failed', 'Device inspection failed or timed out. Refresh to try again.'))
  const data: unknown = JSON.parse(result.stdout)
  const keys = ['schema', 'coloros', 'device_name', 'model', 'codename', 'project',
    'android', 'sdk', 'slot', 'bootloader', 'bootloader_reason', 'verified_boot', 'flash_locked',
    'vbmeta_device_state', 'verity_mode', 'boot_source', 'lock_source', 'slot_source', 'boot_conflict', 'property_verified_boot', 'property_flash_locked', 'property_device_state']
  if (!data || typeof data !== 'object' || keys.some(key => typeof (data as Record<string, unknown>)[key] !== 'string')
    || (data as DeviceStatus).schema !== '6') throw new Error(t('opu_device_response', 'Device inspection returned an unsupported response.'))
  const status = data as DeviceStatus
  const profile = status.device_profile
  if (!profile || ['id', 'name', 'matched', 'error'].some(key => typeof (profile as unknown as Record<string, unknown>)[key] !== 'string')
    || !['0', '1'].includes(profile.matched) || !profile.actions || ['dtbo_pps55', 'abl', 'recovery'].some(key => typeof (profile.actions as unknown as Record<string, unknown>)[key] !== 'boolean')
    || (profile.error ? Object.values(profile.actions).some(Boolean) || profile.matched !== '0' || !!profile.id || !!profile.name : !/^[a-z][a-z0-9-]{0,47}$/.test(profile.id) || !profile.name)
    || ![status.boot_source, status.lock_source, status.slot_source].every(source => ['bootconfig', 'cmdline', 'properties'].includes(source)) || !['0', '1'].includes(status.boot_conflict)
    || !['LOCKED', 'UNLOCKED', 'UNKNOWN'].includes(status.bootloader)
    || !validSlots(status.avb_slots, ['flags'], ['ENABLED', 'DISABLED', 'UNKNOWN'])
    || !validSlots(status.dtbo_slots, ['enabled', 'total', 'patch_available', 'patch_reason', 'size', 'partition_sha256'], ['ENABLED', 'DISABLED', 'PARTIAL', 'UNSUPPORTED', 'UNKNOWN'])
    || status.dtbo_slots.some(item => !['0', '1'].includes(item.patch_available) || !/^\d+$/.test(item.enabled) || !/^\d+$/.test(item.total)
      || (item.size !== '' && (!/^[1-9][0-9]{0,15}$/.test(item.size) || !Number.isSafeInteger(Number(item.size))))
      || (item.partition_sha256 !== '' && !/^[a-f0-9]{64}$/.test(item.partition_sha256))
      || !Number.isSafeInteger(Number(item.total)) || Number(item.enabled) > Number(item.total))) {
    throw new Error(t('opu_device_invalid', 'Device inspection returned an invalid state.'))
  }
  return status
}

export interface PatchJob { state: string; slot: string; exit_code: string; log: string }
export async function patchJob(action: 'status' | 'start', slot = ''): Promise<PatchJob> {
  if (!isKsuWebui()) throw new Error(t('opu_log_ksu', 'Open this module’s WebUI from KernelSU to read patch logs.'))
  if (action === 'start' && !['_a', '_b', 'shared', 'both'].includes(slot)) throw new Error(t('opu_invalid_slot', 'Invalid patch slot.'))
  const command = `sh /data/adb/modules/op_unlocker/scripts/patch-job.sh ${action}${action === 'start' ? ' ' + slot : ''}`
  let timer: ReturnType<typeof setTimeout> | undefined
  const result = await Promise.race([
    exec(command), new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error(t('opu_job_timeout', 'Cannot confirm patch job state. Reopen the log before trying again.'))), 35000)
    }),
  ]).finally(() => clearTimeout(timer))
  if (result.errno !== 0) throw new Error(result.stderr.trim().slice(-2000) || t('opu_job_access', 'Unable to access patch job.'))
  const data: unknown = JSON.parse(result.stdout)
  if (!data || typeof data !== 'object') throw new Error(t('opu_job_invalid', 'Invalid patch job response.'))
  const job = data as PatchJob
  if (['state', 'slot', 'exit_code', 'log'].some(key => typeof (data as Record<string, unknown>)[key] !== 'string')
    || !['IDLE', 'RUNNING', 'SUCCEEDED', 'FAILED', 'INTERRUPTED'].includes(job.state)
    || !['', '_a', '_b', 'shared', 'both'].includes(job.slot)) throw new Error(t('opu_job_invalid', 'Invalid patch job response.'))
  return job
}
