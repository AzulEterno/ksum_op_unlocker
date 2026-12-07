<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { MiuixButton, MiuixCard, MiuixIcon, MiuixNavigationBar } from 'miuix-vue'
import { All, Tune, Settings } from 'miuix-vue/icons'
import SettingsView from './SettingsView.vue'
import PatchDialog from './PatchDialog.vue'
import PartitionProfile from './PartitionProfile.vue'
import { readDeviceStatus, type DeviceStatus } from './device'
import { t, reasonText } from './text'

const pages = ['dashboard', 'patches', 'settings']
const patchOpen = ref(false)
const patchExpanded = ref(false)
const page = ref(Math.max(0, pages.indexOf(location.hash.slice(1))))
const titles = [t('opu_dashboard', 'Dashboard'), t('opu_patches', 'Patches'), t('settings_title', 'Settings')]
const navigation = titles.map(label => ({ label }))
const status = ref<DeviceStatus | null>(null)
const error = ref('')
const busy = ref(false)
const lastCheck = ref('')
const checked = computed(() => lastCheck.value ? new Date(lastCheck.value).toLocaleTimeString() : '')
function selectPage(value: number) {
  if (!pages[value]) return
  page.value = value
  history.replaceState(null, '', `${location.pathname}${location.search}#${pages[value]}`)
  window.scrollTo({ top: 0 })
}
function hashChanged() { page.value = Math.max(0, pages.indexOf(location.hash.slice(1))) }
async function refresh() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  status.value = null
  try { status.value = await readDeviceStatus(); lastCheck.value = new Date().toISOString() }
  catch (cause) { error.value = cause instanceof Error ? cause.message : String(cause); lastCheck.value = '' }
  finally { busy.value = false }
}
const unknown = () => busy.value ? t('opu_checking', 'Checking…') : t('opu_unknown', 'Unknown')
const value = (text?: string) => text || unknown()
const stateText = (state?: string) => state ? t(`opu_state_${state.toLowerCase()}`, state) : unknown()
const tone = (state?: string) => ['ENABLED', 'UNLOCKED'].includes(state ?? '') ? 'active' : state === 'UNKNOWN' || !state ? 'unknown' : 'neutral'
function slotLabel(slot: string): string {
  if (!slot) return t('opu_shared', 'Shared / unslotted')
  const label = slot === '_a' ? t('opu_slot_a', 'Slot A') : t('opu_slot_b', 'Slot B')
  return slot === status.value?.slot ? `${label} · ${t('opu_active', 'Active')}` : label
}
const activeSlot = computed(() => ['_a', '_b'].includes(status.value?.slot ?? '')
  ? slotLabel(status.value!.slot) : t('opu_slot_unknown', 'Active slot unknown'))
onMounted(() => { window.addEventListener('hashchange', hashChanged); void refresh() })
onBeforeUnmount(() => window.removeEventListener('hashchange', hashChanged))
</script>

<template>
  <div class="app-shell">
    <header class="page-header">
      <div class="brand-row"><span class="brand-mark" aria-hidden="true">OP</span><span>OP UNLOCKER</span><span class="version">0.2.0</span></div>
      <div class="title-row"><h1>{{ titles[page] }}</h1><MiuixButton v-if="page !== 2" :disabled="busy" @click="refresh">{{ busy ? t('opu_checking', 'Checking…') : t('opu_refresh', 'Refresh') }}</MiuixButton></div>
      <p v-if="page === 0">{{ t('opu_dashboard_intro', 'Your device, at a glance.') }}</p>
      <p v-else-if="page === 1">{{ t('opu_patches_intro', 'Check which features your device is configured to use.') }}</p>
    </header>
    <main :aria-busy="busy">
      <div v-if="page !== 2 && error" class="notice" role="alert">{{ error }}</div>
      <p v-if="page !== 2 && status?.device_profile.error" class="notice" role="alert">{{ reasonText(status.device_profile.error) }}</p>
      <p v-if="page !== 2 && checked" class="last-check" role="status">{{ t('opu_checked', 'Last checked') }} {{ checked }}</p>
      <template v-if="page === 0">
        <MiuixCard class="device-card" press-feedback="none">
          <div class="device-heading"><span class="eyebrow">{{ t('opu_device', 'DEVICE') }}</span><span class="chip">{{ activeSlot }}</span></div>
          <h2>{{ value(status?.device_name) }}</h2>
          <p>{{ value(status?.model) }}</p>
          <dl class="device-details">
            <div><dt>{{ t('opu_coloros', 'ColorOS version') }}</dt><dd>{{ value(status?.coloros) }}</dd></div>
            <div><dt>{{ t('opu_codename', 'Device code') }}</dt><dd>{{ value(status?.codename) }}</dd></div>
            <div><dt>{{ t('opu_project', 'Project code') }}</dt><dd>{{ value(status?.project) }}</dd></div>
            <div><dt>{{ t('opu_device_profile', 'Device profile') }}</dt><dd>{{ value(status?.device_profile.name) }}<span v-if="status?.device_profile.id" class="muted"> / {{ status.device_profile.id }}</span></dd></div>
            <div><dt>{{ t('opu_android', 'Android version') }}</dt><dd>{{ value(status?.android) }} <span v-if="status?.sdk" class="muted">/ API {{ status.sdk }}</span></dd></div>
          </dl>
        </MiuixCard>
        <div class="status-grid">
          <MiuixCard class="status-card" press-feedback="none">
            <span class="eyebrow">{{ t('opu_avb', 'AVB verification') }}</span>
            <p class="patch-note">{{ t('opu_avb_raw_note', 'Read directly from each vbmeta partition header, without boot properties. Header flags describe stored settings; they do not prove what the bootloader enforced.') }}</p>
            <p v-if="!status" class="state" data-tone="unknown">{{ unknown() }}</p>
            <section v-for="item in status?.avb_slots" :key="item.slot" class="slot-result" :aria-label="`AVB ${slotLabel(item.slot)}`">
              <h3>{{ slotLabel(item.slot) }}</h3>
              <p class="state" :data-tone="tone(item.state)"><span class="status-dot" />{{ stateText(item.state) }}</p>
              <p>{{ reasonText(item.reason) }}</p>
              <dl class="compact"><div><dt>{{ t('opu_flags', 'Vbmeta flags') }}</dt><dd>{{ item.flags || unknown() }}</dd></div><div><dt>{{ t('opu_partition', 'Partition') }}</dt><dd>{{ item.partition || unknown() }}</dd></div></dl>
            </section>
          </MiuixCard>
          <MiuixCard class="status-card" press-feedback="none">
            <span class="eyebrow">{{ t('opu_bootloader', 'Bootloader') }}</span>
            <p class="state" :data-tone="tone(status?.bootloader)"><span class="status-dot" />{{ stateText(status?.bootloader) }}</p>
            <p>{{ status?.bootloader_reason ? reasonText(status.bootloader_reason) : t('opu_bootloader_pending', 'Bootloader lock properties have not been read.') }}</p>
            <p class="patch-note">{{ t('opu_kernel_note', 'Kernel boot observations are preferred over properties. They are not hardware attestation.') }}</p>
            <dl v-if="status" class="compact"><div><dt>{{ t('opu_boot_source', 'Boot / lock / slot source') }}</dt><dd>{{ status.boot_source }} / {{ status.lock_source }} / {{ status.slot_source }}</dd></div></dl>
            <p v-if="status?.boot_conflict === '1'" class="notice">{{ t('opu_boot_conflict', 'Boot observations differ from properties; hiding or overrides may be active.') }}</p>
            <details v-if="status" class="patch-note"><summary>{{ t('opu_property_values', 'Secondary property observations') }}</summary><p>verifiedbootstate={{ status.property_verified_boot || '—' }} · flash.locked={{ status.property_flash_locked || '—' }} · device_state={{ status.property_device_state || '—' }}</p></details>
            <dl class="compact"><div><dt>{{ t('opu_boot', 'Verified boot (current boot)') }}</dt><dd>{{ value(status?.verified_boot) }}</dd></div><div><dt>flash.locked</dt><dd>{{ status?.flash_locked || unknown() }}</dd></div><div><dt>device_state</dt><dd>{{ value(status?.vbmeta_device_state) }}</dd></div></dl>
          </MiuixCard>
        </div>
        <p class="footnote">{{ t('opu_checkonly', 'Status checks leave AVB settings and partitions unchanged.') }}</p>
      </template>
      <template v-else-if="page === 1">
        <MiuixCard v-if="!status || status.device_profile.actions.dtbo_pps55" class="patch-card" press-feedback="none">
          <div class="patch-header">
            <button class="patch-title patch-profile" aria-haspopup="dialog" @click="patchOpen = true"><span class="patch-symbol" aria-hidden="true">ϟ</span><div><h2>{{ t('opu_dtbo', 'DTBO Charge Patch') }}</h2><p>{{ t('opu_profile_log', 'Status & log') }}</p></div></button>
            <button class="patch-fold" :aria-expanded="patchExpanded" aria-controls="dtbo-details" :aria-label="patchExpanded ? t('opu_hide_dtbo', 'Hide DTBO details') : t('opu_show_dtbo', 'Show DTBO details')" @click="patchExpanded = !patchExpanded">{{ patchExpanded ? t('opu_less', 'Less') : t('opu_details', 'Details') }}<span aria-hidden="true">{{ patchExpanded ? '⌃' : '⌄' }}</span></button>
          </div>
          <div v-if="!patchExpanded" class="patch-summary" :aria-label="t('opu_pps_summary', 'PPS55 slot summary')">
            <span v-if="!status" class="slot-chip" data-tone="unknown">{{ unknown() }}</span>
            <span v-for="item in status?.dtbo_slots" :key="item.slot" class="slot-chip" :data-tone="tone(item.state)">{{ slotLabel(item.slot) }} · {{ stateText(item.state) }}</span>
          </div>
          <div id="dtbo-details" v-show="patchExpanded">
            <p v-if="!status" class="state" data-tone="unknown">{{ unknown() }}</p>
            <section v-for="item in status?.dtbo_slots" :key="item.slot" class="slot-result" :aria-label="`DTBO ${slotLabel(item.slot)}`">
              <h3>{{ slotLabel(item.slot) }}</h3>
              <p class="state" :data-tone="tone(item.state)"><span class="status-dot" />{{ stateText(item.state) }}</p>
              <p>{{ reasonText(item.reason) }}</p>
              <dl class="device-details"><div><dt>{{ t('opu_overlays', 'Enabled CN overlays') }}</dt><dd>{{ `${item.enabled} / ${item.total}` }}</dd></div><div><dt>{{ t('opu_partition', 'Partition') }}</dt><dd>{{ item.partition || unknown() }}</dd></div></dl>
            </section>
            <p class="patch-note">{{ t('opu_patch_limit', 'Checks the protocol/power pair configured in the selected device profile. This indicates DTBO configuration, not actual charging power. Changes to DTBO take effect after reboot.') }}</p>
          </div>
        </MiuixCard>
        <PartitionProfile profile="abl" />
        <PartitionProfile profile="recovery" />
        <PartitionProfile profile="vbmeta" />
        <PartitionProfile profile="xbl_config" />
      </template>
      <SettingsView v-else />
    </main>
    <PatchDialog v-if="patchOpen && (!status || status.device_profile.actions.dtbo_pps55)" :status="status" :refresh="refresh" @close="patchOpen = false" />
    <div class="bottom-navigation">
      <MiuixNavigationBar role="tablist" :aria-label="t('opu_navigation', 'Main navigation')" :model-value="page" :items="navigation" @update:model-value="selectPage">
        <template #icon="{ index }"><MiuixIcon :icon="index === 0 ? All : index === 1 ? Tune : Settings" :size="23" /></template>
      </MiuixNavigationBar>
    </div>
  </div>
</template>
