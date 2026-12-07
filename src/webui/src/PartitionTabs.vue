<script setup lang="ts" generic="T extends { slot: string }">
import { computed, nextTick, ref } from 'vue'
import { MiuixTabRow } from 'miuix-vue'
import { t, slotLabel } from './text'
const props = defineProps<{ slots: T[]; active: string; name: string; pending?: boolean; disabled?: boolean; referenceOnly?: boolean }>()
const tab = defineModel<number>({ default: 0 })
const root = ref<HTMLElement | null>(null)
const shared = computed(() => props.slots.length === 1 && props.slots[0]?.slot === '')
const tabs = computed(() => [slotLabel(shared.value ? '' : '_a', props.active), slotLabel('_b', props.active), props.referenceOnly ? t('opu_reference_tab', 'Reference') : `${props.pending ? '*' : ''}${t('opu_flash_tab', 'Flash')}`])
const item = computed(() => props.slots.find(item => item.slot === (tab.value === 0 ? shared.value ? '' : '_a' : '_b')))
function moveTab(event: KeyboardEvent) {
  if (props.disabled || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  tab.value = event.key === 'Home' ? 0 : event.key === 'End' ? 2 : (tab.value + (event.key === 'ArrowRight' ? 1 : 2)) % 3
  void nextTick(() => root.value?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[tab.value]?.focus())
}
</script>
<template>
  <div ref="root">
    <MiuixTabRow v-model="tab" :tabs="tabs" class="image-tabs abl-tabs" role="tablist" :aria-label="t('opu_partition_images', '%s images', name)" :inert="disabled || undefined" :aria-disabled="disabled || undefined" @keydown="moveTab" />
    <section role="tabpanel" :aria-label="tabs[tab]">
      <slot name="actions" />
      <slot v-if="tab === 2" name="flash" />
      <slot v-else name="slot" :item="item" :label="tabs[tab]" />
    </section>
  </div>
</template>
