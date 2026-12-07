<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { MiuixButton } from 'miuix-vue'
import { downloadPartition, type FlashSlot, type PartitionKind } from './flasher'
import { imageMatchText, t } from './text'
const props = defineProps<{
  profile?: PartitionKind
  name: string
  item?: Pick<FlashSlot, 'slot' | 'partition' | 'size' | 'partition_sha256'>
  comparison?: Pick<FlashSlot, 'expected_sha256' | 'image_match'>
  referenceHash?: string
  pinError?: string
  disabled?: boolean
}>()
const busy = defineModel<boolean>('busy', { default: false })
const emit = defineEmits<{ error: [message: string] }>()
const result = ref('')
let disposed = false
watch(() => props.item?.slot, () => { result.value = '' })
async function download() {
  if (busy.value || props.disabled || !props.profile || !props.item?.partition) return
  busy.value = true; emit('error', ''); result.value = ''
  try { const value = await downloadPartition(props.profile, props.item.slot || 'shared'); if (!disposed) result.value = value }
  catch (cause) { if (!disposed) emit('error', cause instanceof Error ? cause.message : String(cause)) }
  finally { busy.value = false }
}
onBeforeUnmount(() => { disposed = true; busy.value = false })
</script>
<template>
  <dl v-if="item" class="compact abl-details">
    <div><dt>{{ t('opu_partition', 'Partition') }}</dt><dd>{{ item.partition || t('opu_unknown', 'Unknown') }}</dd></div>
    <div><dt>{{ t('opu_partition_size', 'Partition size (bytes)') }}</dt><dd>{{ item.size || t('opu_unknown', 'Unknown') }}</dd></div>
    <div><dt>{{ t('opu_partition_sha', 'Partition SHA-256') }}</dt><dd>{{ item.partition_sha256 || t('opu_unknown', 'Unknown') }}</dd></div>
    <template v-if="comparison">
      <div><dt>{{ t('opu_pinned_sha', 'Pinned file SHA-256') }}</dt><dd>{{ referenceHash || t('opu_unknown', 'Unknown') }}</dd></div>
      <div v-if="comparison.expected_sha256 && comparison.expected_sha256 !== referenceHash"><dt>{{ t('opu_padded_sha', 'Padded pinned image SHA-256') }}</dt><dd>{{ comparison.expected_sha256 }}</dd></div>
      <div><dt>{{ t('opu_image_match_result', 'Pinned image comparison') }}</dt><dd>{{ imageMatchText(comparison.image_match, pinError) }}</dd></div>
    </template>
  </dl>
  <p v-else class="notice">{{ t('opu_slot_unavailable', 'This slot is unavailable.') }}</p>
  <MiuixButton v-if="profile && item?.partition" :disabled="busy || disabled" @click="download">{{ t('opu_download_partition', 'Download this slot’s %s image', name) }}</MiuixButton>
  <pre v-if="result" class="download-result" role="status">{{ result }}</pre>
  <p v-if="profile" class="notice">{{ t('opu_partition_external_backup', 'Copy the existing partition image to an external device before flashing. Startup failure may make files on this tablet inaccessible.') }}</p>
</template>
