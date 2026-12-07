#!/system/bin/sh
PROFILE="$1"; shift
COMPARE_ONLY=0
case "$PROFILE" in
  abl|recovery) ;;
  vbmeta|xbl_config)
    case "$1" in status|files|pin) COMPARE_ONLY=1 ;; *) printf 'This partition supports reference comparison only\n' >&2; exit 1 ;; esac ;;
  dtbo) [ "$#" = 2 ] && [ "$1" = download ] || { printf 'DTBO supports explicit downloads only; use its guarded patch action\n' >&2; exit 1; } ;;
  *) printf 'Unknown partition profile\n' >&2; exit 1 ;;
esac
. "${0%/*}/flash-lib.sh" || exit 1
PROFILE_DIR="$DATA_DIR/$PROFILE"
[ "$PROFILE" != abl ] || . "${0%/*}/abl-lib.sh" || exit 1
if [ "$COMPARE_ONLY" = 1 ]; then
  . "${0%/*}/profiles/compare.sh" || exit 1
elif [ "$PROFILE" != dtbo ]; then
  . "${0%/*}/profiles/$PROFILE.sh" || exit 1
fi
[ "$ROOT" = 1 ] || fail 'Root access is required'
[ ! -L "$DATA_DIR" ] && [ ! -L "$PROFILE_DIR" ] || fail 'Private storage must not be a symlink'
mkdir -p "$PROFILE_DIR" || fail 'Cannot create private metadata directory'
chmod 700 "$DATA_DIR" "$PROFILE_DIR" || exit 1
mkdir "$DATA_DIR/job.lock" 2>/dev/null || fail 'A patch job is running or needs recovery'
if ! mkdir "$DATA_DIR/action.lock" 2>/dev/null; then rmdir "$DATA_DIR/job.lock"; fail 'Another module action is running'; fi
WORK=''; WRITES_STARTED=0
cleanup() { [ -z "$WORK" ] || rm -rf "$WORK"; rmdir "$DATA_DIR/action.lock" "$DATA_DIR/job.lock" 2>/dev/null; }
interrupted() { [ "$WRITES_STARTED" = 0 ] || printf 'INTERRUPTED during writes; do not reboot; use external backup for recovery\n' >> "$PROFILE_DIR/check.log"; exit "$1"; }
trap cleanup EXIT
trap 'interrupted 130' INT
trap 'interrupted 143' TERM
WORK="$(mktemp -d "$PROFILE_DIR/check.XXXXXX")" || exit 1
PIN_VALID=0; PIN_PATH=''; PIN_SIZE=''; PIN_HASH=''; PIN_SOURCE=''; REPORT_COMPARISONS=0
report() {
  local pinned=0 pin_error=''
  if [ -e "$PROFILE_DIR/pinned" ] || [ -L "$PROFILE_DIR/pinned" ]; then
    pinned=1
    if [ "$PIN_VALID" != 1 ]; then check_pin 2> "$WORK/pin.error" || pin_error="$(tail -c 2000 "$WORK/pin.error")"; fi
  fi
  REPORT_COMPARISONS=1
  inspect_slots
  printf '{'; field schema 6 ','; field profile "$PROFILE" ','; field active_slot "$SLOT" ','
  if profile_action "$PROFILE"; then field action_enabled 1 ','; else field action_enabled 0 ','; fi
  field profile_error "$DEVICE_PROFILE_ERROR" ','
  field pinned "$pinned" ','; field path "$PIN_PATH" ','; field size "$PIN_SIZE" ','; field sha256 "$PIN_HASH" ','
  field pin_error "$pin_error" ','; field pin_warnings "$(cat "$WORK/pin-warnings" 2>/dev/null)" ','
  field log "$(tail -c 16000 "$PROFILE_DIR/check.log" 2>/dev/null)" ','
  profile_fields
  printf '"slots":'; cat "$SLOT_JSON"; printf '}\n'
}
case "$1" in
  status) [ "$#" = 1 ] || fail 'Invalid status request'; report ;;
  files)
    [ "$#" = 2 ] || fail 'Invalid directory request'
    path="$(decode_path "$2")" && path="$(storage_path "$path")" && [ -d "$path" ] || fail 'Select a readable directory in device storage'
    parent="$(storage_path "${path%/*}")" || parent="$path"
    printf '{'; field path "$path" ','; field parent "$parent" ','; printf '"entries":['
    sep=''; count=0; truncated=0
    for item in "$path"/*; do
      [ -e "$item" ] || continue
      [ "$count" -lt 200 ] || { truncated=1; break; }
      canonical="$(storage_path "$item")" || continue
      case "$canonical" in *'
'*|*''*) continue ;; esac
      size=''; kind=file
      if [ -d "$item" ]; then kind=directory
      elif [ -f "$item" ] && [ -r "$item" ]; then size="$(file_size "$item")"; valid_size "$size" || continue
      else continue; fi
      printf '%s{' "$sep"; field name "${item##*/}" ','; field path "$canonical" ','; field kind "$kind" ','; field size "$size" ''; printf '}'
      sep=,; count=$((count+1))
    done
    printf '],'; field truncated "$truncated" ''; printf '}\n'
    ;;
  pin)
    if [ "$COMPARE_ONLY" = 1 ]; then
      [ -z "$DEVICE_PROFILE_ERROR" ] || fail "$DEVICE_PROFILE_ERROR"
    else
      profile_action "$PROFILE" || fail "${DEVICE_PROFILE_ERROR:-Action disabled in the selected device profile}"
    fi
    [ "$#" = 2 ] || fail 'Invalid pin request'
    path="$(decode_path "$2")" && path="$(storage_path "$path")" && [ -f "$path" ] && [ -r "$path" ] || fail 'Select an existing readable file in device storage'
    size="$(file_size "$path")"; valid_size "$size" || fail 'Image must not be empty'
    hash="$(digest "$path")"; valid_hash "$hash" && [ "$(file_size "$path")" = "$size" ] && [ "$(digest "$path")" = "$hash" ] || fail 'Source changed while selecting; try again'
    mkdir "$WORK/pinned" || exit 1
    printf '%s\n' "$path" > "$WORK/pinned/path"; printf '%s\n' "$size" > "$WORK/pinned/size"; printf '%s\n' "$hash" > "$WORK/pinned/sha256"
    [ ! -L "$PROFILE_DIR/pinned" ] || fail 'Pinned metadata must not be a symlink'
    rm -rf "$PROFILE_DIR/previous"
    [ ! -e "$PROFILE_DIR/pinned" ] || mv "$PROFILE_DIR/pinned" "$PROFILE_DIR/previous" || exit 1
    if ! mv "$WORK/pinned" "$PROFILE_DIR/pinned"; then
      [ ! -d "$PROFILE_DIR/previous" ] || mv "$PROFILE_DIR/previous" "$PROFILE_DIR/pinned"
      fail 'Cannot replace pinned reference'
    fi
    rm -rf "$PROFILE_DIR/previous" "$PROFILE_DIR/upload"
    rm -f "$PROFILE_DIR/confirmation"
    printf 'Pinned file reference only: %s\n' "$path" >> "$PROFILE_DIR/check.log"
    report
    ;;
  download)
    [ "$#" = 2 ] || fail 'Invalid download request'
    case "$2" in _a|_b|shared) ;; *) fail 'Invalid download slot' ;; esac
    select_targets "$2"; target="$2"; [ "$target" != shared ] || target=''
    part="$(find_part "$PROFILE" "$target")" || fail 'Partition missing'
    size="$(blockdev --getsize64 "$part")"; valid_size "$size" || fail 'Cannot determine partition size'
    download_dir="${OP_UNLOCKER_DOWNLOAD_DIR:-/sdcard/Download}"
    mkdir -p "$download_dir" || fail 'Cannot open Downloads directory'
    download_tmp="$(mktemp "$download_dir/.op-unlocker-$PROFILE.XXXXXX")" || fail 'Cannot create download'
    if ! dd if="$part" of="$download_tmp" bs=1048576 conv=fsync >/dev/null 2>&1 ||
       [ "$(file_size "$download_tmp")" != "$size" ] || ! cmp -s "$part" "$download_tmp"; then
      rm -f "$download_tmp"; fail 'Partition download read/verification failed'
    fi
    download_path="$download_dir/$PROFILE${target}-$(date +%Y%m%d-%H%M%S)-${download_tmp##*.}.img"
    chmod 644 "$download_tmp" && mv "$download_tmp" "$download_path" || { rm -f "$download_tmp"; fail 'Cannot save download'; }
    printf '{'; field slot "$target" ','; field path "$download_path" ','; field size "$size" ','; field sha256 "$(digest "$download_path")" ''; printf '}\n'
    ;;
  preflight|flash)
    profile_action "$PROFILE" || fail "${DEVICE_PROFILE_ERROR:-Action disabled in the selected device profile}"
    action="$1"; selection="$2"
    if [ "$action" = preflight ]; then [ "$#" = 2 ] || fail 'Invalid preflight request'
    else [ "$#" = 5 ] && [ "$5" = backed-up ] || fail 'Preflight and external backup acknowledgement required'; fi
    check_pin || exit 1
    inspect_slots
    flash_preflight "$selection"
    if [ "$action" = preflight ]; then
      token="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"; valid_hash "$token" || fail 'Cannot create confirmation token'
      printf '%s\n%s\n%s\n' "$token" "$(date +%s)" "$(digest "$WORK/snapshot")" > "$PROFILE_DIR/confirmation" || fail 'Cannot save confirmation'
      preflight_reply "$token"
    else
      valid_hash "$3" && [ "$3" = "$(sed -n '1p' "$PROFILE_DIR/confirmation" 2>/dev/null)" ] || fail 'Stale or consumed confirmation; run preflight again'
      issued="$(sed -n '2p' "$PROFILE_DIR/confirmation")"; now="$(date +%s)"
      case "$issued:$now" in *[!0-9:]*|:*) fail 'Invalid confirmation time' ;; esac
      [ "$now" -ge "$issued" ] && [ "$((now-issued))" -le 300 ] || fail 'Confirmation expired; run preflight again'
      [ "$(digest "$WORK/snapshot")" = "$(sed -n '3p' "$PROFILE_DIR/confirmation")" ] || fail 'Preflight changed; review again'
      case "$4" in checked) [ ! -s "$WORK/warnings" ] || fail 'Failed prerequisites require explicit force acknowledgement' ;; force) ;; *) fail 'Invalid acknowledgement' ;; esac
      printf '\nConfirmed %s for %s\n' "$4" "$selection" >> "$PROFILE_DIR/check.log"; cat "$WORK/warnings" >> "$PROFILE_DIR/check.log"
      write_partitions
      rm -rf "$WORK"; WORK="$(mktemp -d "$PROFILE_DIR/check.XXXXXX")" || exit 1
      PIN_VALID=0; report
    fi
    ;;
  *) fail 'Unknown partition action' ;;
esac
