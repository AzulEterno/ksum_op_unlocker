<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { MiuixButton, MiuixCard } from 'miuix-vue'
import SlotPicker from './SlotPicker.vue'
import PartitionTabs from './PartitionTabs.vue'
import PartitionSlotInfo from './PartitionSlotInfo.vue'
import AblImageInfo from './AblImageInfo.vue'
import ImageReferencePicker from './ImageReferencePicker.vue'
import type { AblStatus } from './abl'
import { partitionProfiles, isFlashProfile, currentFlashSlot, hasPendingFlash, readPartition, pinFile, preflightFlash, flashPartition, type ReferenceProfile, type FlashStatus, type Preflight } from './flasher'
import { t, stateText, reasonText, slotLabel, imageMatchText } from './text'
const props = defineProps<{ profile: ReferenceProfile }>()
const definition = computed(() => partitionProfiles[props.profile])
const flashProfile = computed(() => isFlashProfile(props.profile) ? props.profile : undefined)
const name = computed(() => t(definition.value.nameKey, definition.value.name))
const certificateSlot = computed(() => { const slot = currentFlashSlot(data.value); return slot ? slotLabel(slot.slot, data.value?.active_slot) : t('opu_unknown', 'Unknown') })
const title = computed(() => t(definition.value.titleKey, definition.value.title))
const intro = computed(() => t(definition.value.introKey, definition.value.intro))
const data = ref<FlashStatus | null>(null)
const abl = computed(() => props.profile === 'abl' ? data.value as AblStatus | null : null)
const error = ref('')
const busy = ref(false)
const expanded = ref(false)
const open = ref(false)
const selecting = ref(false)
const tab = ref(0)
const selected = ref<string[]>([])
const acknowledged = ref(false)
const backedUp = ref(false)
const review = ref<Preflight | null>(null)
const warningChecks = ref<boolean[]>([])
const confirm = ref(false)
const dialog = ref<HTMLDialogElement | null>(null)
const confirmDialog = ref<HTMLDialogElement | null>(null)
let disposed = false
const pendingFlash = computed(() => !!flashProfile.value && hasPendingFlash(data.value))
const referenceHash = computed(() => data.value?.pinned === '1' && !data.value.pin_error ? data.value.sha256 : '')
const target = computed(() => selected.value.length === 2 ? 'both' : selected.value[0] || 'shared')
const items = computed(() => data.value?.slots.map(item => ({ ...item, available: item.force_available === '1', reason: reasonText(item.reason) })) ?? [])
const canFlash = computed(() => !!data.value && data.value.action_enabled === '1' && data.value.pinned === '1' && !data.value.pin_error && !busy.value && acknowledged.value && backedUp.value && selected.value.length > 0 && selected.value.every(slot => items.value.some(item => item.slot === slot && item.available)))
const allChecked = computed(() => review.value !== null && warningChecks.value.length === review.value.warnings.length && warningChecks.value.every(Boolean))
const hasWarnings = computed(() => !!review.value?.warnings.length)
const backupNote = () => t('opu_partition_external_backup', 'Copy the existing partition image to an external device before flashing. Startup failure may make files on this tablet inaccessible.')
watch(warningChecks, () => { confirm.value = false }, { deep: true })
function certificateText(check = '') { return check === 'MATCH' ? t('opu_cert_match', 'Matches current slot') : check === 'MISMATCH' ? t('opu_cert_mismatch', 'Different from current slot') : check === 'NO_PIN' ? t('opu_no_pin', 'No pinned image') : t('opu_cert_unknown', 'Unavailable') }
function versionText(check = '') { return check === 'PASS' ? t('opu_abl_version_pass', 'Meets ABL version requirement') : check === 'DOWNGRADE' ? t('opu_abl_version_downgrade', 'Warning: ABL version downgrade') : check === 'NO_PIN' ? t('opu_no_pin', 'No pinned image') : t('opu_abl_version_unknown', 'Warning: ABL version unavailable') }
async function run(action: () => Promise<FlashStatus>) {
  if (busy.value) return
  busy.value = true; error.value = ''
  try { const next = await action(); if (!disposed) data.value = next }
  catch (cause) { if (!disposed) { data.value = null; error.value = cause instanceof Error ? cause.message : String(cause) } }
  finally { busy.value = false }
}
async function show() {
  open.value = true; selecting.value = false; tab.value = 0; backedUp.value = false; acknowledged.value = false
  await nextTick(); dialog.value?.showModal(); await run(() => readPartition(props.profile))
}
async function choose(path: string) { selected.value = []; acknowledged.value = false; backedUp.value = false; await run(() => pinFile(props.profile, path)) }
async function preflight() {
  const profile = flashProfile.value
  if (!profile || !canFlash.value) return
  busy.value = true; error.value = ''; confirm.value = false
  try { review.value = await preflightFlash(profile, target.value); warningChecks.value = review.value.warnings.map(() => false); await nextTick(); confirmDialog.value?.showModal() }
  catch (cause) { error.value = cause instanceof Error ? cause.message : String(cause) }
  finally { busy.value = false }
}
async function flash() {
  const profile = flashProfile.value
  if (!profile || !canFlash.value || !review.value || !allChecked.value || !confirm.value) return
  const checked = review.value
  confirmDialog.value?.close(); review.value = null
  await run(() => flashPartition(profile, target.value, checked, backedUp.value))
  selecting.value = false; acknowledged.value = false; backedUp.value = false
}
function cancelReview() { confirmDialog.value?.close(); review.value = null; confirm.value = false; warningChecks.value = [] }
onMounted(() => { if (flashProfile.value) void run(() => readPartition(props.profile)) })
onBeforeUnmount(() => { disposed = true; dialog.value?.close(); confirmDialog.value?.close() })
</script>
<template>
  <MiuixCard :class="['patch-card', 'partition-card', `${profile}-card`]" press-feedback="none">
    <div class="patch-header"><button class="patch-title patch-profile" aria-haspopup="dialog" @click="show"><span class="patch-symbol" aria-hidden="true">⇄<span v-if="pendingFlash" class="patch-update-dot" /></span><div><h2>{{ title }}</h2><p v-if="flashProfile">{{ t('opu_profile_log', 'Status & log') }}</p></div></button><button class="patch-fold" :aria-expanded="expanded" :aria-controls="`${profile}-details`" :aria-label="t('opu_partition_details', '%s details', name)" @click="expanded = !expanded">{{ expanded ? t('opu_less', 'Less') : t('opu_details', 'Details') }}<span aria-hidden="true">{{ expanded ? '⌃' : '⌄' }}</span></button></div>
    <div v-if="flashProfile || data" class="patch-summary"><span class="slot-chip">{{ !data ? t('opu_unknown', 'Unknown') : data.pin_error ? t('opu_abl_pin_invalid', 'Pinned image needs attention') : pendingFlash ? t('opu_current_differs', 'Current slot differs from pinned image') : data.pinned === '1' ? t('opu_reference_pinned', 'File reference pinned') : t('opu_no_pin', 'No pinned image') }}</span><span v-if="flashProfile" class="slot-chip" data-tone="unknown">{{ profile === 'abl' ? t('opu_abl_override_status', 'Prechecks can be overridden · user accepts risk') : t('opu_size_only', 'Image size check only') }}</span></div>
    <div :id="`${profile}-details`" v-show="expanded"><p class="patch-note">{{ intro }}</p></div>
  </MiuixCard>
  <dialog v-if="open" ref="dialog" class="patch-dialog" :aria-labelledby="`${profile}-title`" @close="open = false" @cancel="busy && $event.preventDefault()">
    <div class="dialog-header"><h2 :id="`${profile}-title`">{{ selecting ? t('opu_select_partition_slots', 'Select %s slots', name) : title }}</h2><MiuixButton :disabled="busy" @click="dialog?.close()">{{ t('opu_close', 'Close') }}</MiuixButton></div>
    <p class="dialog-intro">{{ intro }}</p>
    <p v-if="busy" role="status">{{ t('opu_checking', 'Checking…') }}</p><p v-if="error" class="notice" role="alert">{{ error }}</p>
    <p v-if="data?.profile_error || (flashProfile && data?.action_enabled === '0')" class="notice" role="alert">{{ data.profile_error ? reasonText(data.profile_error) : t('opu_action_disabled', 'This action is disabled in the selected device profile. Partition inspection and downloads remain available.') }}</p>
    <p v-if="data?.pin_error" class="notice" role="alert">{{ data.pin_error }}</p>
    <template v-if="!selecting">
      <section v-if="abl" :aria-label="t('opu_abl_versions', 'Image rollback versions')"><dl class="compact"><div><dt>{{ t('opu_abl_current_version', 'Current ABL image ARV') }}</dt><dd>{{ abl.baseline_version || t('opu_unknown', 'Unknown') }}</dd></div></dl><details class="patch-note"><summary>{{ t('opu_xbl_versions', 'XBL configuration image ARV (information only)') }}</summary><dl class="compact"><div v-for="item in abl.xbl_config_slots" :key="item.slot"><dt>{{ slotLabel(item.slot, data?.active_slot) }}</dt><dd>{{ item.version || t('opu_unknown', 'Unknown') }} · {{ reasonText(item.reason) }}</dd></div></dl><p>{{ t('opu_xbl_note', 'XBL configuration versions do not participate in the ABL flash check. These are signed image versions, not measured hardware fuse minimums.') }}</p></details></section>
      <PartitionTabs v-model="tab" :slots="data?.slots ?? []" :active="data?.active_slot ?? ''" :name="name" :pending="pendingFlash" :disabled="busy" :reference-only="!flashProfile">
        <template #actions><div class="patch-actions"><MiuixButton :disabled="busy" @click="run(() => readPartition(profile))">{{ t('opu_recheck', 'Recheck') }}</MiuixButton></div></template>
        <template #slot="{ item: currentSlot, label }">
          <h3>{{ label }}<span v-if="currentSlot"> · {{ stateText(currentSlot.state) }}</span></h3><p v-if="currentSlot?.reason">{{ reasonText(currentSlot.reason) }}</p>
          <PartitionSlotInfo v-model:busy="busy" :profile="flashProfile" :name="name" :item="currentSlot" :comparison="currentSlot" :reference-hash="referenceHash" :pin-error="data?.pin_error" @error="error = $event" />
          <template v-if="profile === 'abl'"><AblImageInfo v-if="currentSlot?.info" :info="currentSlot.info" /><p v-else-if="!busy" class="notice">{{ t('opu_abl_no_details', 'Parsed information is unavailable for this image. Recheck the partition and inspection result.') }}</p><p v-if="currentSlot" class="notice">{{ versionText(currentSlot.version_check) }}<span v-if="currentSlot.minimum_version"> · {{ t('opu_abl_minimum', 'Required ABL image ARV: %s', currentSlot.minimum_version) }}</span></p></template>
        </template>
        <template #flash>
          <ImageReferencePicker v-if="!data?.profile_error && (!flashProfile || data?.action_enabled !== '0')" :profile="profile" :disabled="busy" @select="choose" />
          <p v-if="data?.pinned === '0'" class="notice">{{ t('opu_no_pin', 'No pinned image') }}</p><p v-if="data?.pin_warnings" class="notice">{{ data.pin_warnings.split('\n').map(reasonText).join('\n') }}</p>
          <dl v-if="data?.pinned === '1'" class="device-details abl-details"><div><dt>{{ t('opu_image_path', 'Image path on this device') }}</dt><dd>{{ data.path || t('opu_unknown', 'Unknown') }}</dd></div><div><dt>{{ t('opu_abl_image_bytes', 'Image size (bytes)') }}</dt><dd>{{ data.size || t('opu_unknown', 'Unknown') }}</dd></div><div><dt>{{ t('opu_pinned_sha', 'Pinned file SHA-256') }}</dt><dd>{{ referenceHash || t('opu_unknown', 'Unknown') }}</dd></div></dl>
          <div v-if="data" class="patch-summary" :aria-label="t('opu_image_comparisons', 'Pinned partition comparisons')"><span v-for="item in data.slots" :key="item.slot" class="slot-chip">{{ slotLabel(item.slot, data.active_slot) }} · {{ imageMatchText(item.image_match, data.pin_error) }}</span></div>
          <p class="patch-note">{{ t('opu_image_match_note', 'Compares the full partition with the pinned file padded with zeros to the partition size.') }}</p>
          <template v-if="abl"><AblImageInfo v-if="abl.pinned_info" :info="abl.pinned_info" /><div class="patch-summary" :aria-label="t('opu_abl_comparisons', 'Pinned image comparisons')"><span v-for="item in abl.slots" :key="item.slot" class="slot-chip">{{ slotLabel(item.slot, abl.active_slot) }} · {{ stateText(item.state) }}</span></div><div class="patch-note" :aria-label="t('opu_abl_version_checks', 'ABL version checks')"><p v-for="item in abl.slots" :key="item.slot">{{ slotLabel(item.slot, abl.active_slot) }} · {{ versionText(item.version_check) }}<span v-if="item.minimum_version !== ''"> · {{ t('opu_abl_minimum', 'Required ABL image ARV: %s', item.minimum_version) }}</span></p></div><p class="patch-note">{{ t('opu_abl_version_rule', 'The pinned ABL version is compared with the current slot’s installed ABL version. Unknown versions and downgrades are warnings that you may explicitly override.') }}</p><section :aria-label="t('opu_cert_comparison', 'Signing certificate comparison')"><h3>{{ t('opu_cert_comparison', 'Signing certificate comparison') }}</h3><p>{{ certificateSlot }} · {{ certificateText(abl.certificate_check) }}</p><dl class="compact"><div><dt>{{ t('opu_cert_current', 'Current ABL certificate SHA-256') }}</dt><dd>{{ abl.current_certificate_sha256 || t('opu_unknown', 'Unknown') }}</dd></div><div><dt>{{ t('opu_cert_pinned', 'Pinned ABL certificate SHA-256') }}</dt><dd>{{ abl.pinned_info?.certificate_sha256 || t('opu_unknown', 'Unknown') }}</dd></div></dl><p class="patch-note">{{ t('opu_cert_note', 'Compares the verified signing certificates in the pinned and current-slot ABL images. A match does not establish device compatibility or hardware trust.') }}</p></section></template>
          <MiuixButton v-if="flashProfile && data?.action_enabled === '1' && data.pinned === '1' && !data.pin_error" :disabled="busy" @click="selecting = true; selected = []; acknowledged = false; backedUp = false">{{ t('opu_flash', 'Flash pinned image') }}</MiuixButton>
          <section v-if="flashProfile" class="job-status"><h3>{{ t('opu_patch_log', 'Patch log') }}</h3><pre tabindex="0">{{ data?.log || t('opu_no_log', 'No patch has run yet.') }}</pre></section>
        </template>
      </PartitionTabs>
    </template>
    <template v-else>
      <SlotPicker v-model="selected" :items="items" :active="data?.active_slot ?? ''" :disabled="busy" :label="t('opu_partition_targets', '%s target slots', name)" />
      <p class="notice">{{ backupNote() }}</p>
      <label class="patch-ack"><input v-model="backedUp" type="checkbox" :disabled="busy">{{ profile === 'abl' ? t('opu_abl_backup_ack', 'I have already backed up existing ABL image.') : t('opu_partition_backup_ack', 'I have already backed up the existing %s image.', name) }}</label>
      <label class="patch-ack"><input v-model="acknowledged" type="checkbox" :disabled="busy">{{ t('opu_partition_write_ack', 'I understand this replaces the selected partition and requires an external recovery plan.') }}</label>
      <div class="patch-actions"><MiuixButton :disabled="busy" @click="selecting = false">{{ t('opu_back', 'Back') }}</MiuixButton><MiuixButton :disabled="!canFlash" @click="preflight">{{ t('opu_continue', 'Continue') }}</MiuixButton></div>
    </template>
  </dialog>
  <dialog v-if="review" ref="confirmDialog" :class="['patch-dialog', { 'force-warning': hasWarnings }]" :aria-labelledby="`${profile}-confirm-title`" @cancel.prevent="cancelReview">
    <h2 :id="`${profile}-confirm-title`">{{ hasWarnings ? t('opu_force_title', 'ONE GIANT WARNING: BYPASS FLASH PRECHECK') : t('opu_confirm_flash', 'Confirm partition flash') }}</h2>
    <p role="alert">{{ t('opu_partition_risk', 'Flashing %s can prevent the device from starting. You accept responsibility for the image, selected slots and recovery.', name) }}</p><p class="notice">{{ backupNote() }}</p>
    <p>{{ t('opu_force_targets', 'Selected slots: %s', selected.map(slot => slotLabel(slot, data?.active_slot)).join(', ')) }}</p>
    <fieldset v-if="hasWarnings"><legend>{{ t('opu_failed_prechecks', 'Acknowledge each failed precheck') }}</legend><label v-for="(item, index) in review.warnings" :key="index" class="patch-ack"><input v-model="warningChecks[index]" type="checkbox">{{ reasonText(item) }}</label></fieldset>
    <label class="patch-ack"><input v-model="confirm" type="checkbox" :disabled="!allChecked">{{ hasWarnings ? t('opu_force_ack', 'I acknowledge every listed failure and accept responsibility. Enable force flash.') : t('opu_confirm_responsibility', 'I accept responsibility for the selected image and partitions.') }}</label>
    <div class="patch-actions"><MiuixButton @click="cancelReview">{{ t('opu_back', 'Back') }}</MiuixButton><MiuixButton :disabled="!canFlash || !allChecked || !confirm" @click="flash">{{ hasWarnings ? t('opu_force_flash', 'Confirm and force flash') : t('opu_confirm_and_flash', 'Confirm and flash') }}</MiuixButton></div>
  </dialog>
</template>
