<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { MiuixButton } from 'miuix-vue'
import SlotPicker from './SlotPicker.vue'
import PartitionTabs from './PartitionTabs.vue'
import PartitionSlotInfo from './PartitionSlotInfo.vue'
import { t, stateText, reasonText, slotLabel as labelSlot } from './text'
import { patchJob, type DeviceStatus, type PatchJob } from './device'
const props = defineProps<{ status: DeviceStatus | null; refresh: () => Promise<void> }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement | null>(null)
const job = ref<PatchJob | null>(null)
const error = ref('')
const pollError = ref('')
const acknowledged = ref(false)
const starting = ref(false)
const selecting = ref(false)
const tab = ref(0)
const downloading = ref(false)
const refreshing = ref(false)
const selectedSlots = ref<string[]>([])
let reading = false
let timer: ReturnType<typeof setInterval>
let disposed = false
const slotLabel = (slot: string) => labelSlot(slot, props.status?.slot)
const targetLabel = slotLabel
const blocked = computed(() => starting.value || downloading.value || refreshing.value || !job.value || !!pollError.value || ['RUNNING', 'INTERRUPTED'].includes(job.value.state))
const validSelection = computed(() => selectedSlots.value.length > 0 && selectedSlots.value.every(slot => props.status?.dtbo_slots.some(item => item.slot === slot && item.patch_available === '1')))
const canStart = computed(() => acknowledged.value && validSelection.value && !blocked.value)
const continueLabel = computed(() => selectedSlots.value.length === 2 ? t('opu_continue_both', 'Continue with both slots') : selectedSlots.value.length === 1 ? t('opu_continue_slot', 'Continue with %s', labelSlot(selectedSlots.value[0])) : t('opu_continue', 'Continue'))
function chooseSlots() {
  if (blocked.value) return
  selectedSlots.value = []
  acknowledged.value = false
  error.value = ''
  selecting.value = true
}
async function loadJob() {
  if (reading || starting.value || downloading.value) return
  reading = true
  try {
    const next = await patchJob('status')
    if (disposed || starting.value) return
    pollError.value = ''
    const finished = job.value?.state === 'RUNNING' && next.state !== 'RUNNING'
    job.value = next
    if (finished) { acknowledged.value = false; await props.refresh() }
  } catch (cause) { if (!disposed) pollError.value = String(cause instanceof Error ? cause.message : cause) }
  finally { reading = false }
}
async function start() {
  if (!canStart.value) return
  const target = selectedSlots.value.length === 2 ? 'both' : selectedSlots.value[0] || 'shared'
  starting.value = true
  selecting.value = false
  error.value = ''
  try { job.value = await patchJob('start', target); acknowledged.value = false; if (job.value.state !== 'RUNNING') await props.refresh() }
  catch (cause) { error.value = cause instanceof Error ? cause.message : String(cause) }
  finally { starting.value = false; await loadJob() }
}
async function recheck() {
  if (starting.value || downloading.value || refreshing.value) return
  refreshing.value = true; error.value = ''
  try { await Promise.all([props.refresh(), loadJob()]) }
  finally { refreshing.value = false }
}
onMounted(() => {
  dialog.value?.showModal()
  void recheck()
  timer = setInterval(() => { void loadJob() }, 1500)
})
onBeforeUnmount(() => { disposed = true; clearInterval(timer); dialog.value?.close() })
</script>

<template>
  <dialog ref="dialog" class="patch-dialog" aria-labelledby="patch-dialog-title" @close="emit('close')" @cancel="downloading && $event.preventDefault()">
    <div class="dialog-header"><h2 id="patch-dialog-title">{{ selecting ? t('opu_select_dtbo', 'Select DTBO slots') : t('opu_dtbo_profile', 'DTBO PPS55 patch profile') }}</h2><MiuixButton :disabled="downloading" @click="dialog?.close()">{{ t('opu_close', 'Close') }}</MiuixButton></div>
    <p class="dialog-intro">{{ selecting ? t('opu_select_intro', 'Select one slot or both. Both slots are patched one at a time, with the inactive slot first. If a slot fails, further writes stop; completed writes remain applied.') : t('opu_dtbo_intro', 'Inspect either DTBO slot and download its image. Open Flash to patch selected slots and read saved logs. AVB settings stay unchanged; DTBO changes take effect after reboot.') }}</p>
    <div v-if="error || pollError" role="alert" class="notice">{{ error || pollError }}</div>
    <p v-if="!status">{{ t('opu_status_unavailable', 'Device status is unavailable. Reopen this profile after refreshing.') }}</p>
    <template v-if="selecting">
      <SlotPicker v-model="selectedSlots" :items="status?.dtbo_slots.map(item => ({ slot: item.slot, state: item.state, reason: reasonText(item.patch_reason), available: item.patch_available === '1' })) ?? []" :active="status?.slot ?? ''" :disabled="blocked" :label="t('opu_dtbo_targets', 'DTBO target slots')" />
      <label class="patch-ack"><input v-model="acknowledged" type="checkbox" :disabled="blocked">{{ t('opu_dtbo_ack', 'I understand this writes the selected DTBO partitions. I will keep each backup for recovery.') }}</label>
      <div class="patch-actions"><MiuixButton @click="selecting = false">{{ t('opu_back', 'Back') }}</MiuixButton><MiuixButton :disabled="!canStart" @click="start">{{ continueLabel }}</MiuixButton></div>
    </template>
    <PartitionTabs v-else v-model="tab" :slots="status?.dtbo_slots ?? []" :active="status?.slot ?? ''" name="DTBO" :disabled="downloading || refreshing || starting">
      <template #actions><div class="patch-actions"><MiuixButton :disabled="downloading || refreshing || starting" @click="recheck">{{ t('opu_recheck', 'Recheck') }}</MiuixButton></div></template>
      <template #slot="{ item, label }">
        <h3>{{ label }}<span v-if="item"> · {{ stateText(item.state) }}</span></h3>
        <template v-if="item"><p>{{ reasonText(item.reason) }}</p><p>{{ reasonText(item.patch_reason) }}</p><dl class="compact"><div><dt>{{ t('opu_overlays', 'Enabled CN overlays') }}</dt><dd>{{ item.enabled }} / {{ item.total }}</dd></div></dl></template>
        <PartitionSlotInfo v-model:busy="downloading" profile="dtbo" name="DTBO" :item="item" :disabled="blocked" @error="error = $event" />
      </template>
      <template #flash>
        <section v-for="item in status?.dtbo_slots" :key="item.slot" class="slot-result" :aria-label="`Patch ${slotLabel(item.slot)}`">
          <h3>{{ slotLabel(item.slot) }} · {{ stateText(item.state) }}</h3>
          <p>{{ reasonText(item.reason) }}</p><p>{{ reasonText(item.patch_reason) }}</p>
        </section>
        <MiuixButton v-if="status?.dtbo_slots.some(item => item.patch_available === '1')" :disabled="blocked" @click="chooseSlots">{{ t('opu_patch', 'Patch') }}</MiuixButton>
        <section aria-label="Patch job status" class="job-status">
          <h3>{{ t('opu_patch_status', 'Patch status: %s', starting ? stateText('STARTING') : job ? stateText(job.state) : t('opu_loading', 'Loading…')) }}</h3>
          <p v-if="job?.slot">{{ t('opu_target', 'Target: %s', targetLabel(job.slot)) }} <span v-if="job.exit_code">· {{ t('opu_exit', 'Exit %s', job.exit_code) }}</span></p>
          <pre :aria-label="t('opu_patch_log', 'Patch log')" tabindex="0">{{ job?.log || t('opu_no_log', 'No patch has run yet.') }}</pre>
          <p>{{ t('opu_log_note', 'Closing this dialog does not stop a running patch. Reopen it to read the saved log. Do not reboot during a patch.') }}</p>
        </section>
      </template>
    </PartitionTabs>
  </dialog>
</template>
