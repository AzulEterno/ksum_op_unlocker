#!/system/bin/sh
# Shared I/O and reference handling; profile policy is supplied separately.
. "${0%/*}/lib.sh" || exit 1
DATA_DIR="${OP_UNLOCKER_DATA_DIR:-/data/adb/op_unlocker}"
umask 077
fail() { printf '%s\n' "$*" >&2; [ ! -d "$PROFILE_DIR" ] || printf 'FAILED: %s\n' "$*" >> "$PROFILE_DIR/check.log"; exit 1; }
digest() { sha256sum "$1" | cut -d ' ' -f1; }
number_less() { LC_ALL=C awk -v a="$1" -v b="$2" 'BEGIN { exit !(a+0 < b+0) }'; }
valid_size() { case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac; [ "${#1}" -le 16 ] && ! number_less 9007199254740991 "$1"; }
valid_hash() { case "$1" in ''|*[!a-f0-9]*) return 1 ;; esac; [ "${#1}" = 64 ]; }
file_size() { stat -Lc %s "$1" 2>/dev/null; }
# File paths cross the shell bridge as canonical base64, never shell expressions.
decode_path() {
  local value="$1" path
  case "$value" in ''|*[!A-Za-z0-9+/=]*) return 1 ;; esac
  [ "${#value}" -le 8192 ] || return 1
  path="$(printf '%s' "$value" | base64 -d 2>/dev/null)" || return 1
  [ "$(printf '%s' "$path" | base64 | tr -d '\n')" = "$value" ] || return 1
  case "$path" in /*) ;; *) return 1 ;; esac
  case "$path" in *'
'*|*'
'*) return 1 ;; esac
  printf '%s' "$path"
}
storage_path() {
  local path base allowed
  path="$(readlink -f "$1")" || return 1
  case "$path/" in "$DATA_DIR/"*) return 1 ;; esac
  for base in "${OP_UNLOCKER_STORAGE_ROOT:-/sdcard}" /storage /mnt/media_rw; do
    [ -d "$base" ] || continue
    allowed="$(readlink -f "$base")" || continue
    case "$path/" in "$allowed/"*) printf '%s' "$path"; return 0 ;; esac
  done
  return 1
}
validate_source() {
  [ -f "$PIN_PATH" ] && [ -r "$PIN_PATH" ] &&
    [ "$(storage_path "$PIN_PATH")" = "$PIN_PATH" ] &&
    [ "$(file_size "$PIN_PATH")" = "$PIN_SIZE" ] && [ "$(digest "$PIN_PATH")" = "$PIN_HASH" ] &&
    [ "$(file_size "$PIN_SOURCE")" = "$PIN_SIZE" ] && [ "$(digest "$PIN_SOURCE")" = "$PIN_HASH" ] || return 1
}
check_pin() {
  PIN_VALID=0; PIN_PATH=''; PIN_SIZE=''; PIN_HASH=''; PIN_SOURCE=''
  : > "$WORK/pin-warnings"
  [ -d "$PROFILE_DIR/pinned" ] && [ ! -L "$PROFILE_DIR/pinned" ] || { printf 'No pinned file reference\n' >&2; return 1; }
  local name
  for name in path size sha256; do
    [ -f "$PROFILE_DIR/pinned/$name" ] && [ ! -L "$PROFILE_DIR/pinned/$name" ] || { printf 'Select an existing device file again; legacy image copies are unsupported\n' >&2; return 1; }
  done
  PIN_PATH="$(cat "$PROFILE_DIR/pinned/path")"; PIN_SIZE="$(cat "$PROFILE_DIR/pinned/size")"; PIN_HASH="$(cat "$PROFILE_DIR/pinned/sha256")"
  valid_size "$PIN_SIZE" && valid_hash "$PIN_HASH" || { printf 'Invalid pinned reference metadata; select the source again\n' >&2; return 1; }
  [ -f "$PIN_PATH" ] && [ -r "$PIN_PATH" ] && exec 3< "$PIN_PATH" || { printf 'Referenced source is missing or unreadable; select it again\n' >&2; return 1; }
  PIN_SOURCE="/proc/$$/fd/3"
  validate_source || { printf 'Referenced source changed; select it again\n' >&2; return 1; }
  PIN_VALID=1
  profile_candidate
  validate_source || { PIN_VALID=0; rm -rf "$WORK/candidate"; printf 'Referenced source changed; select it again\n' >&2; return 1; }
}
warning() { printf '%s\n' "$1" >> "$WORK/warnings"; }
# Compare the complete block device with the same padded bytes the writer emits.
slot_comparison() {
  local out="$1" size hash expected='' comparison=UNKNOWN cache
  size="$(cat "$out/size" 2>/dev/null)"; hash="$(cat "$out/hash" 2>/dev/null)"
  valid_hash "$hash" || hash=''
  if [ "$PIN_VALID" != 1 ]; then comparison=NO_PIN
  elif [ "${REPORT_COMPARISONS:-0}" = 1 ] && [ -n "$hash" ] && valid_size "$size" && validate_source; then
    if number_less "$size" "$PIN_SIZE"; then comparison=MISMATCH
    else
      cache="$WORK/padded-$size.sha256"
      if [ ! -f "$cache" ]; then
        rm -f "$WORK/stream.failed"
        emit_image "$size" | sha256sum > "$cache"
        if [ -e "$WORK/stream.failed" ] || ! valid_hash "$(cut -d ' ' -f1 "$cache")"; then rm -f "$cache"; fi
      fi
      expected="$(cut -d ' ' -f1 "$cache" 2>/dev/null)"
      if valid_hash "$expected" && validate_source; then
        if [ "$expected" = "$hash" ]; then comparison=MATCH; else comparison=MISMATCH; fi
      else expected=''; fi
    fi
  fi
  field partition_sha256 "$hash" ','; field expected_sha256 "$expected" ','; field image_match "$comparison" ','
}
select_targets() {
  case "$(partition_slots "$PROFILE"):$1" in '_a _b:_a'|'_a _b:_b'|'_a _b:both'|'shared:shared') ;; *) fail 'Target does not match partition layout' ;; esac
  TARGETS="$1"
  if [ "$TARGETS" = both ]; then
    case "$SLOT" in _a) TARGETS='_b _a' ;; *) TARGETS='_a _b' ;; esac
  fi
}
flash_preflight() {
  local selected target part out size resolved seen=''
  select_targets "$1"
  cat "$WORK/pin-warnings" > "$WORK/warnings"; : > "$WORK/snapshot"
  printf '%s\n' "$PROFILE" "$1" "$PIN_PATH" "$PIN_SIZE" "$PIN_HASH" "$SLOT" >> "$WORK/snapshot"
  printf '%s\n' "$DEVICE_CONFIG" >> "$WORK/snapshot"
  cat /proc/sys/kernel/random/boot_id >> "$WORK/snapshot" || fail 'Cannot identify current boot'
  profile_global_checks
  for selected in $TARGETS; do
    target="$selected"; [ "$target" != shared ] || target=''
    out="$WORK/slot${target:-shared}"; part="$(find_part "$PROFILE" "$target")" || fail 'Target partition missing'
    [ -r "$part" ] && [ -w "$part" ] || fail 'Target must be readable and writable'
    size="$(cat "$out/size")"; valid_size "$size" || fail 'Cannot determine partition size'
    number_less "$size" "$PIN_SIZE" && fail 'Image is larger than selected partition'
    resolved="$(readlink -f "$part")" || fail 'Cannot resolve target'
    case "|$seen|" in *"|$resolved|"*) fail 'Selected slots resolve to the same partition' ;; esac
    seen="${seen:+$seen|}$resolved"
    [ "${#resolved}" -gt 0 ] && valid_hash "$(cat "$out/hash")" || fail 'Cannot read target partition'
    printf '%s\n' "$selected" "$resolved" "$size" "$(cat "$out/hash")" >> "$WORK/snapshot"
    profile_target_checks "$target"
  done
  validate_source || fail 'Referenced source changed; select it again'
  cat "$WORK/warnings" >> "$WORK/snapshot"
}
preflight_reply() {
  local item sep=''
  printf '{'; field token "$1" ','; printf '"warnings":['
  while IFS= read -r item; do printf '%s' "$sep"; json_string "$item"; sep=,; done < "$WORK/warnings"
  printf ']}\n'
}
original_target() {
  local target="$1" out part
  out="$WORK/slot${target:-shared}"; part="$(find_part "$PROFILE" "$target")" || return 1
  [ "$(readlink -f "$part")" = "$(cat "$out/path")" ] &&
    [ "$(blockdev --getsize64 "$part")" = "$(cat "$out/size")" ] &&
    [ "$(digest "$part")" = "$(cat "$out/hash")" ]
}
# Stream existing bytes and zero padding; no candidate image is stored by the module.
emit_image() {
  local padding
  padding="$(LC_ALL=C awk -v a="$1" -v b="$PIN_SIZE" 'BEGIN { printf "%.0f",a-b }')"
  head -c "$PIN_SIZE" "$PIN_SOURCE" && head -c "$padding" /dev/zero || { : > "$WORK/stream.failed"; return 1; }
}
write_partitions() {
  local selected target out part expected
  rm -f "$PROFILE_DIR/confirmation"
  validate_source || fail 'Referenced source changed; select it again'
  for selected in $TARGETS; do
    target="$selected"; [ "$target" != shared ] || target=''
    original_target "$target" || fail 'Partition mapping/content changed; review again'
    out="$WORK/slot${target:-shared}"
    rm -f "$WORK/stream.failed"
    emit_image "$(cat "$out/size")" | sha256sum > "$out/expected"
    [ ! -e "$WORK/stream.failed" ] && valid_hash "$(cut -d ' ' -f1 "$out/expected")" || fail 'Cannot hash source stream'
  done
  validate_source || fail 'Referenced source changed; select it again'
  for selected in $TARGETS; do
    target="$selected"; [ "$target" != shared ] || target=''
    out="$WORK/slot${target:-shared}"; part="$(find_part "$PROFILE" "$target")"
    original_target "$target" || fail 'Partition changed; earlier selected slots may be written. Use your external backup for recovery.'
    validate_source || fail 'Source changed; earlier selected slots may be written. Use your external backup for recovery.'
    printf 'Writing %s %s; user confirmed external backup\n' "$PROFILE" "$selected" >> "$PROFILE_DIR/check.log"
    WRITES_STARTED=1; rm -f "$WORK/stream.failed"
    if ! emit_image "$(cat "$out/size")" | dd of="$part" bs=4096 conv=fsync,notrunc >/dev/null 2>&1 ||
       [ -e "$WORK/stream.failed" ] ||
       [ "$(digest "$part")" != "$(cut -d ' ' -f1 "$out/expected")" ] ||
       [ "$(head -c "$PIN_SIZE" "$part" | sha256sum | cut -d ' ' -f1)" != "$PIN_HASH" ] || ! validate_source; then
      fail 'Write/readback failed or source changed; partition may be partially written. Do not reboot. Use your external backup for recovery.'
    fi
    printf '%s %s full readback verified\n' "$PROFILE" "$selected" >> "$PROFILE_DIR/check.log"
  done
  printf 'Completed selected writes. No automatic backup, restore or reboot.\n' >> "$PROFILE_DIR/check.log"
}
