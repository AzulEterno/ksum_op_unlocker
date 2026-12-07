#!/system/bin/sh
# Compare installed bytes for diagnostic partitions without exposing a writer.
profile_candidate() { :; }
profile_fields() { :; }
inspect_slots() {
  local target part out size hash state reason sep=''
  SLOT_JSON="$WORK/slots.json"
  printf '[' > "$SLOT_JSON"
  for target in $(partition_slots "$PROFILE"); do
    [ "$target" != shared ] || target=''
    out="$WORK/slot${target:-shared}"
    mkdir "$out" || exit 1
    part="$(find_part "$PROFILE" "$target")"; size=''; hash=''; state=UNKNOWN
    reason='Partition missing or unreadable'
    if [ -n "$part" ] && [ -r "$part" ]; then
      size="$(blockdev --getsize64 "$part" 2>/dev/null)"
      if valid_size "$size"; then
        hash="$(digest "$part")"
        if valid_hash "$hash"; then state=INSPECTED; reason=''; fi
      else size=''; fi
    fi
    printf '%s' "$size" > "$out/size"; printf '%s' "$hash" > "$out/hash"
    {
      printf '%s{' "$sep"; field slot "$target" ','; field partition "$part" ','
      field state "$state" ','; field reason "$reason" ','; field size "$size" ','
      field sha256 '' ','; slot_comparison "$out"
      field flash_available 0 ','; field force_available 0 ','; printf '"info":null}'
    } >> "$SLOT_JSON"
    sep=,
  done
  printf ']' >> "$SLOT_JSON"
}
