<script setup lang="ts">
import { computed } from 'vue'
import type { AblInfo } from './abl'
import { t, stateText } from './text'
const props = defineProps<{ info: AblInfo }>()
const rows = computed(() => [
  [t('opu_abl_format_label', 'Container format'), props.info.layout.format],
  [t('opu_abl_integrity', 'Signature / embedded chain / payload'), stateText(props.info.integrity)],
  [t('opu_abl_image_bytes', 'Image size (bytes)'), props.info.layout.image_bytes],
  [t('opu_abl_auth_bytes', 'Declared image extent (bytes)'), props.info.layout.declared_bytes],
  [t('opu_abl_payload_bytes', 'UEFI payload size (bytes)'), props.info.layout.payload_bytes],
  [t('opu_abl_load_address', 'ELF load address'), props.info.layout.load_address],
  [t('opu_abl_entry_address', 'ELF entry address'), props.info.layout.entry_address],
  [t('opu_abl_raw_sha', 'Full image SHA-256'), props.info.sha256],
  [t('opu_abl_canonical_sha', 'Canonical image SHA-256'), props.info.canonical_sha256],
  [t('opu_abl_metadata_sha', 'Signed metadata SHA-256'), props.info.metadata_sha256],
  [t('opu_abl_cert_subject', 'Certificate subject'), props.info.certificate_subject],
  [t('opu_abl_cert_issuer', 'Certificate issuer'), props.info.certificate_issuer],
  [t('opu_abl_cert_sha', 'Certificate SHA-256'), props.info.certificate_sha256],
  [t('opu_abl_build', 'Authenticated build version'), props.info.build_version || t('opu_abl_not_decoded', 'Not decoded')],
  [t('opu_abl_sw_rollback', 'Signed software rollback version'), props.info.software_rollback || t('opu_abl_not_decoded', 'Not decoded')],
])
</script>
<template>
  <dl class="device-details abl-details"><div v-for="[label, value] in rows" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div></dl>
  <p class="patch-note">{{ t('opu_abl_info_note', 'Canonical hashes exclude validated zero partition padding. The signed image rollback version is separate from the hardware minimum. Embedded certificates establish internal integrity, not the fused trust root or boot compatibility. The build version is not decoded.') }}</p>
</template>
