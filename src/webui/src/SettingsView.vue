<script setup lang="ts">
// UI-only adaptation of OhMyKeymint SettingsView.vue, 2026-11-27. See THIRD_PARTY.md.
import { computed, onBeforeUnmount, ref } from 'vue'
import { MiuixCard, MiuixDropdownPreference, MiuixSwitchPreference } from 'miuix-vue'
import { ACCENT_COLORS, APPEARANCE_MODES, COLOR_SPECS, PALETTE_STYLES, appearance } from './appearance'
import { i18n } from './i18n'
import { t } from './text'

const revision = ref(0)
const scale = ref(appearance.interfaceScale)
const unsubscribe = appearance.onChange(() => { revision.value++; scale.value = appearance.interfaceScale })
onBeforeUnmount(unsubscribe)
const state = computed(() => {
  void revision.value
  return {
    mode: APPEARANCE_MODES.indexOf(appearance.mode),
    accent: ACCENT_COLORS.indexOf(appearance.accent),
    monet: appearance.getOption('monet'),
    palette: PALETTE_STYLES.indexOf(appearance.paletteStyle),
    spec: COLOR_SPECS.indexOf(appearance.colorSpec),
  }
})
const languageCodes = ['default', ...Object.keys(i18n.languages)]
const languageItems = [t('settings_language_auto', 'Follow system language'), ...Object.values(i18n.languages)]
const languageIndex = languageCodes.indexOf(i18n.preference)
const modes = [t('theme_mode_auto', 'Follow system'), t('theme_mode_light', 'Light'), t('theme_mode_dark', 'Dark'), t('theme_mode_amoled', 'Pure black')]
const accentKeys = ['default','red','pink','purple','deep_purple','indigo','blue','cyan','teal','green','yellow','amber','orange','brown','blue_grey','sakura']
const accents = ACCENT_COLORS.map((name, i) => t(`theme_color_${accentKeys[i]}`, name === 'default' ? 'Default' : name))
function commitScale(event: Event) { appearance.setInterfaceScale(Number((event.target as HTMLInputElement).value)) }
</script>

<template>
  <div class="settings-page">
    <p class="attribution">{{ t('opu_author', 'Author') }}: Azuroso</p>
    <h2>{{ t('settings_general', 'General') }}</h2>
    <MiuixCard press-feedback="none">
      <MiuixDropdownPreference :title="t('settings_language', 'Language')" :items="languageItems" :model-value="languageIndex" @update:model-value="i18n.setLanguage(languageCodes[$event] ?? 'default')" />
      <div class="scale-row">
        <label for="interface-scale">{{ t('settings_interface_scale', 'Interface scale') }} <output>{{ scale }}%</output></label>
        <p>{{ t('settings_interface_scale_desc', 'Adjust the overall display size') }}</p>
        <input id="interface-scale" v-model="scale" type="range" min="80" max="110" step="5" @change="commitScale" @pointercancel="scale = appearance.interfaceScale">
      </div>
    </MiuixCard>
    <h2>{{ t('settings_appearance', 'Appearance') }}</h2>
    <MiuixCard press-feedback="none">
      <MiuixDropdownPreference :title="t('settings_mode', 'Mode')" :items="modes" :model-value="state.mode" @update:model-value="appearance.setMode(APPEARANCE_MODES[$event] ?? 'auto')" />
      <MiuixSwitchPreference :title="t('settings_monet', 'Enable Monet colors')" :summary="t('settings_monet_desc', 'Generate dynamic colors from the system wallpaper')" :model-value="state.monet" @update:model-value="appearance.setOption('monet', $event)" />
      <template v-if="state.monet">
        <MiuixDropdownPreference :title="t('settings_color', 'Accent color')" :items="accents" :model-value="state.accent" @update:model-value="appearance.setAccent(ACCENT_COLORS[$event] ?? 'default')" />
        <MiuixDropdownPreference :title="t('settings_color_style', 'Color style')" :items="[...PALETTE_STYLES]" :model-value="state.palette" @update:model-value="appearance.setPaletteStyle(PALETTE_STYLES[$event] ?? 'TonalSpot')" />
        <MiuixDropdownPreference :title="t('settings_color_spec', 'Color standard')" :items="[...COLOR_SPECS]" :model-value="state.spec" @update:model-value="appearance.setColorSpec(COLOR_SPECS[$event] ?? 'SPEC_2025')" />
      </template>
    </MiuixCard>
    <p class="attribution">{{ t('opu_reference', 'Appearance settings adapted from') }} <a href="https://github.com/ITxiao6666/OhMyKeymint" target="_blank" rel="noopener noreferrer">OhMyKeymint</a>.</p>
    <p class="attribution">{{ t('opu_derivative', 'This UI derives from OhMyKeymint. Independent project; no upstream endorsement. Copyright © 2025–2026 James Clef and contributors.') }}</p>
    <p class="attribution"><a href="./licenses/OhMyKeymint-GLA.md">General License Agreement</a> · <a href="./licenses/OhMyKeymint-License.txt">Oh My Keymint License</a> · <a href="./corresponding-source.zip">{{ t('opu_source', 'Corresponding source') }}</a></p>
  </div>
</template>
