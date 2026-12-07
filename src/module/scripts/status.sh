#!/system/bin/sh
. "${0%/*}/lib.sh" || exit 1
printf '{'
field schema '6' ','
printf '"device_profile":'; device_profile_info; printf ','
field coloros "$(first_prop ro.build.version.oplusrom ro.build.version.opporom ro.rom.version)" ','
field device_name "$(first_prop ro.oplus.market.name ro.vendor.oplus.market.name ro.product.marketname ro.product.model)" ','
field model "$(prop ro.product.model)" ','
field codename "$(first_prop ro.product.device ro.product.vendor.device)" ','
field project "$BOOT_PROJECT" ','
field android "$(prop ro.build.version.release)" ','
field sdk "$(prop ro.build.version.sdk)" ','
field slot "$SLOT" ','
field bootloader "$BOOTLOADER" ','
field bootloader_reason "$BOOTLOADER_REASON" ','
field boot_source "$BOOT_SOURCE" ','
field lock_source "$LOCK_SOURCE" ','
field slot_source "$SLOT_SOURCE" ','
field boot_conflict "$BOOT_CONFLICT" ','
field property_verified_boot "$PROP_BOOT" ','
field property_flash_locked "$PROP_FLASH_LOCKED" ','
field property_device_state "$PROP_DEVICE_STATE" ','
field verified_boot "$BOOT" ','
field flash_locked "$FLASH_LOCKED" ','
field vbmeta_device_state "$DEVICE_STATE" ','
field verity_mode "$VERITY_MODE" ','
printf '"avb_slots":['
separator=""
for partition_slot in $(partition_slots vbmeta); do
  suffix="$partition_slot"
  [ "$suffix" != shared ] || suffix=""
  inspect_avb "$suffix"
  printf '%s{' "$separator"
  field slot "$suffix" ','
  field state "$AVB" ','
  field reason "$AVB_REASON" ','
  field partition "$AVB_PART" ','
  field flags "$FLAGS" ''
  printf '}'
  separator=,
done
printf '],"dtbo_slots":['
separator=""
for partition_slot in $(partition_slots dtbo); do
  suffix="$partition_slot"
  [ "$suffix" != shared ] || suffix=""
  inspect_pps "$suffix"
  [ -n "$PPS_PART" ] || PPS_PART="$(find_part dtbo "$suffix")"
  if [ "$PPS" = DISABLED ] || [ "$PPS" = PARTIAL ]; then
    patch_gate "$suffix" || true
  else
    PATCH_AVAILABLE=0
    PATCH_REASON="$PPS_REASON"
    [ "$PPS" != ENABLED ] || PATCH_REASON="PPS55 is already enabled; no patch needed"
  fi
  printf '%s{' "$separator"
  field slot "$suffix" ','
  field state "$PPS" ','
  field reason "$PPS_REASON" ','
  field partition "$PPS_PART" ','
  field size "$PPS_SIZE" ','
  field partition_sha256 "$PPS_HASH" ','
  field enabled "$ENABLED" ','
  field total "$TOTAL" ','
  field patch_available "$PATCH_AVAILABLE" ','
  field patch_reason "$PATCH_REASON" ''
  printf '}'
  separator=,
done
printf ']}\n'
