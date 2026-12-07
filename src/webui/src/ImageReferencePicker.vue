<script setup lang="ts">
import { ref } from 'vue'
import { MiuixButton } from 'miuix-vue'
import { browseFiles, type ReferenceProfile, type StorageDirectory } from './flasher'
import { t } from './text'
const props = defineProps<{ profile: ReferenceProfile; disabled: boolean }>()
const emit = defineEmits<{ select: [path: string] }>()
const path = ref('')
const directoryPath = ref('/sdcard')
const directory = ref<StorageDirectory | null>(null)
const browsing = ref(false)
const loading = ref(false)
const error = ref('')
async function browse(target = directoryPath.value) {
  if (props.disabled || loading.value) return
  loading.value = true; error.value = ''; browsing.value = true
  try { directory.value = await browseFiles(props.profile, target); directoryPath.value = directory.value.path }
  catch (cause) { directory.value = null; error.value = cause instanceof Error ? cause.message : String(cause) }
  finally { loading.value = false }
}
function select(target: string) { if (props.disabled || loading.value) return; path.value = target; browsing.value = false; emit('select', target) }
</script>
<template>
  <section class="reference-picker" :aria-label="t('opu_reference_picker', 'Device image file')">
    <label>{{ t('opu_image_path', 'Image path on this device') }}<input v-model="path" type="text" :placeholder="'/sdcard/Documents/images/image.img'" :disabled="disabled || loading" spellcheck="false" autocapitalize="off"></label>
    <div class="patch-actions"><MiuixButton :disabled="disabled || loading || !path" @click="select(path)">{{ t('opu_pin_reference', 'Pin file reference') }}</MiuixButton><MiuixButton :disabled="disabled || loading" @click="browse()">{{ t('opu_browse_device', 'Browse device files') }}</MiuixButton></div>
    <p class="patch-note">{{ t('opu_reference_note', 'Only the file path, size and SHA-256 are stored. Keep the original file accessible; it is not uploaded or copied into the module.') }}</p>
    <p v-if="loading" role="status">{{ t('opu_checking', 'Checking…') }}</p>
    <p v-if="error" role="alert" class="notice">{{ error }}</p>
    <section v-if="browsing" class="device-browser" :aria-label="t('opu_device_files', 'Files on this device')">
      <label>{{ t('opu_device_folder', 'Device folder') }}<input v-model="directoryPath" type="text" :disabled="disabled || loading" spellcheck="false"></label>
      <div class="patch-actions"><MiuixButton :disabled="disabled || loading" @click="browse()">{{ t('opu_open_folder', 'Open folder') }}</MiuixButton><MiuixButton v-if="directory && directory.parent !== directory.path" :disabled="disabled || loading" @click="browse(directory.parent)">{{ t('opu_parent_folder', 'Parent folder') }}</MiuixButton><MiuixButton @click="browsing = false">{{ t('opu_close', 'Close') }}</MiuixButton></div>
      <ul v-if="directory"><li v-for="item in directory.entries" :key="item.path"><button :disabled="disabled || loading" @click="item.kind === 'directory' ? browse(item.path) : select(item.path)"><span aria-hidden="true">{{ item.kind === 'directory' ? '▸' : '▧' }}</span> {{ item.name }} <small v-if="item.kind === 'file'">{{ item.size }} B</small></button></li></ul>
      <p v-if="directory?.truncated === '1'" class="notice">{{ t('opu_folder_truncated', 'Only the first 200 entries are shown. Enter the exact file path if needed.') }}</p>
    </section>
  </section>
</template>
