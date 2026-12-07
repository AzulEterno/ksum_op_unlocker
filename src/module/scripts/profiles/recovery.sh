#!/system/bin/sh
# Recovery deliberately has no format, AVB, signer, device or rollback policy.
profile_candidate() { :; }
profile_fields() { :; }
profile_global_checks() { :; }
profile_target_checks() { :; }
inspect_slots() {
  local target part out size hash state reason available sep=''
  SLOT_JSON="$WORK/slots.json"
  printf '[' > "$SLOT_JSON"
  for target in $(partition_slots "$PROFILE"); do
    [ "$target" != shared ] || target=''
    out="$WORK/slot${target:-shared}"; mkdir "$out" || exit 1
    part="$(find_part "$PROFILE" "$target")"; size=''; hash=''; state=UNKNOWN; available=0
    reason='Partition missing or unreadable'
    if [ -n "$part" ] && [ -r "$part" ]; then
      size="$(blockdev --getsize64 "$part" 2>/dev/null)"
      if valid_size "$size"; then
        hash="$(digest "$part")"; readlink -f "$part" > "$out/path"
        if [ "${#hash}" = 64 ]; then
          state=INSPECTED; reason='Recovery eligibility checks image size only'
          if [ "$PIN_VALID" = 1 ]; then
            if number_less "$size" "$PIN_SIZE"; then state=TOO_LARGE; reason='Image is larger than this partition'
            elif [ -w "$part" ]; then state=FITS; profile_action "$PROFILE" && available=1; fi
          fi
        fi
      fi
    fi
    printf '%s' "$size" > "$out/size"; printf '%s' "$hash" > "$out/hash"
    { printf '%s{' "$sep"; field slot "$target" ','; field partition "$part" ','
      field state "$state" ','; field reason "$reason" ','; field size "$size" ','
      field sha256 "$hash" ','; slot_comparison "$out"
      field flash_available "$available" ','; field force_available "$available" ','; printf '"info":null}'; } >> "$SLOT_JSON"
    sep=,
  done
  printf ']' >> "$SLOT_JSON"
}
