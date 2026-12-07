inspect_slots() {
  local target part size out canonical candidate_hash state reason available baseline
  SLOT_JSON="$WORK/slots.json"
  candidate_hash=""; CANDIDATE_VERSION="$(image_version "$WORK/candidate")"
  [ ! -f "$WORK/candidate/verified.ok" ] || candidate_hash="$(digest "$WORK/candidate/canonical.img")"
  # Read both slots before computing the active baseline, including when A is visited first.
  for target in $(partition_slots "$PROFILE"); do
    [ "$target" != shared ] || target=""
    out="$WORK/slot${target:-shared}"; mkdir "$out" || exit 1
    part="$(find_part "$PROFILE" "$target")"; size=""; reason="ABL partition missing or unreadable"
    if [ -n "$part" ] && [ -r "$part" ]; then
      size="$(blockdev --getsize64 "$part" 2>/dev/null)"
      case "$size" in ''|*[!0-9]*) reason="Cannot determine ABL partition size" ;;
        *) if [ "$size" = 1048576 ]; then
          if dd if="$part" of="$out/raw.img" bs=4096 count=256 >/dev/null 2>&1 &&
             [ "$(wc -c < "$out/raw.img" | tr -d ' ')" = "$size" ] &&
             verify_image "$out/raw.img" "$out/verified"; then reason=""
          else reason="Installed ABL layout or signature verification failed"; fi
        else reason="Unsupported ABL partition size"; fi ;;
      esac
    fi
    if [ -n "$part" ] && [ -r "$part" ]; then digest "$part" > "$out/hash"; readlink -f "$part" > "$out/path"; fi
    printf '%s' "$reason" > "$out/error"; printf '%s' "$size" > "$out/size"
  done
  BASELINE_VERSION=""
  baseline="$SLOT"
  if [ "$(partition_slots "$PROFILE")" = shared ]; then baseline=shared
  else case "$baseline" in _a|_b) ;; *) baseline=unknown ;; esac; fi
  BASELINE_VERSION="$(image_version "$WORK/slot${baseline}/verified")"
  certificate_check "$WORK/slot${baseline}/verified"
  printf '[' > "$SLOT_JSON"; sep=""
  for target in $(partition_slots "$PROFILE"); do
    [ "$target" != shared ] || target=""
    out="$WORK/slot${target:-shared}"; part="$(find_part "$PROFILE" "$target")"
    size="$(cat "$out/size")"; reason="$(cat "$out/error")"
    state=UNKNOWN; canonical=""; available=0
    if [ -f "$out/verified/verified.ok" ]; then
      canonical="$(digest "$out/verified/canonical.img")"
      state=INSPECTED; reason="Embedded signature and payload hashes verified; hardware trust and version policy unknown"
      if [ -n "$candidate_hash" ]; then
        if [ "$candidate_hash" = "$canonical" ]; then state=IDENTICAL; else state=DIFFERENT; fi
      fi
    fi
    version_gate "$target"
    force_available=0
    if profile_action "$PROFILE" && [ "$PIN_VALID" = 1 ] && [ -r "$part" ] && [ -w "$part" ] && valid_size "$size" && ! number_less "$size" "$PIN_SIZE"; then force_available=1; fi
    printf '%s{' "$sep" >> "$SLOT_JSON"; sep=,
    { field slot "$target" ','; field partition "$part" ','; field state "$state" ','; field reason "$reason" ','; field sha256 "$canonical" ','; field size "$size" ','; field flash_available "$available" ','; field force_available "$force_available" ',' 
      field version_check "$VERSION_CHECK" ','; field minimum_version "$MINIMUM_VERSION" ','; slot_comparison "$out"
      printf '"info":'; image_info "$out/raw.img" "$out/verified"; printf '}'; } >> "$SLOT_JSON"
  done
  printf ']' >> "$SLOT_JSON"
}
profile_candidate() {
  if ! verify_image "$PIN_SOURCE" "$WORK/candidate"; then
    printf 'Pinned ABL integrity/signature/layout verification failed\n' >> "$WORK/pin-warnings"
    rm -rf "$WORK/candidate"
  fi
}
profile_fields() {
  field baseline_version "$BASELINE_VERSION" ','
  field certificate_check "$CERTIFICATE_CHECK" ','; field current_certificate_sha256 "$CURRENT_CERT_HASH" ','
  printf '"pinned_info":'; image_info "$PIN_SOURCE" "$WORK/candidate"; printf ','
  printf '"xbl_config_slots":'; inspect_xbl_config; printf ','
}
profile_global_checks() {
  local selected target checked_avb='' baseline
  printf '%s\n' "$BOOT" "$BOOTLOADER" "$FLASH_LOCKED" "$DEVICE_STATE" "$BOOT_SOURCE" "$LOCK_SOURCE" >> "$WORK/snapshot"
  printf '%s\n' "$CERTIFICATE_CHECK" "$CURRENT_CERT_HASH" >> "$WORK/snapshot"
  case "$CERTIFICATE_CHECK" in
    MATCH) ;;
    MISMATCH) warning 'Pinned ABL signing certificate differs from current slot ABL' ;;
    *) warning 'ABL signing certificate comparison unavailable for current slot' ;;
  esac
  if [ "$BOOTLOADER" != UNLOCKED ] || [ "$BOOT" != orange ]; then warning "Bootloader/verified boot prerequisite failed: $BOOTLOADER / $BOOT"; fi
  if [ "$BOOT_SOURCE" = properties ] || [ "$LOCK_SOURCE" = properties ]; then warning 'Kernel boot state unavailable; property fallback may be hidden or modified'; fi
  baseline="$SLOT"; case "$baseline" in _a|_b) ;; *) baseline=unknown ;; esac
  [ "$(partition_slots "$PROFILE")" != shared ] || baseline=shared
  if [ -f "$WORK/slot${baseline}/hash" ]; then cat "$WORK/slot${baseline}/hash" >> "$WORK/snapshot"
  else warning 'Active ABL baseline unavailable'; fi
  for selected in $TARGETS "$SLOT"; do
    target="$selected"; [ "$target" != shared ] || target=''
    [ "$(partition_slots vbmeta)" != shared ] || target=''
    case " $checked_avb " in *" ${target:-shared} "*) continue ;; esac
    checked_avb="$checked_avb ${target:-shared}"
    inspect_avb "$target"
    printf '%s\n' "$target" "$AVB" "$FLAGS" "$AVB_PART" >> "$WORK/snapshot"
    [ "$AVB" = DISABLED ] || warning "AVB ${selected:-shared}: $AVB ($AVB_REASON)"
  done
}
profile_target_checks() {
  version_gate "$1"
  case "$VERSION_CHECK" in
    DOWNGRADE) warning "ABL downgrade: candidate $CANDIDATE_VERSION is lower than required version $MINIMUM_VERSION for ${1:-shared}" ;;
    PASS) ;;
    *) warning "ABL version check unavailable for ${1:-shared}" ;;
  esac
}
