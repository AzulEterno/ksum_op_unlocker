<script setup lang="ts">
import { t, stateText, reasonText, slotLabel } from './text'
defineProps<{ items: { slot: string; state: string; reason: string; available: boolean }[]; active: string; disabled: boolean; label: string }>()
const selected = defineModel<string[]>({ required: true })
</script>
<template>
  <fieldset class="slot-picker" :aria-label="label">
    <legend>{{ t('opu_slots_to_patch', 'Slots to patch') }}</legend>
    <label v-for="item in items" :key="item.slot" class="slot-choice">
      <input v-model="selected" type="checkbox" :value="item.slot" :aria-label="slotLabel(item.slot, active)" :disabled="!item.available || disabled">
      <span><strong>{{ slotLabel(item.slot, active) }}</strong><span v-if="item.slot && item.slot === active" class="current-slot">{{ t('opu_current_slot', 'Current boot slot') }}</span><span>{{ stateText(item.state) }} · {{ reasonText(item.reason) }}</span></span>
    </label>
  </fieldset>
</template>
