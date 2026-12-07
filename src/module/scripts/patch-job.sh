#!/system/bin/sh
# The start command is the only WebUI entry point that launches a writer.
. "${0%/*}/lib.sh" || exit 1
DATA_DIR="${OP_UNLOCKER_DATA_DIR:-/data/adb/op_unlocker}"
LOCK="${DATA_DIR}/job.lock"
LOG="${DATA_DIR}/patch.log"
STATE="${DATA_DIR}/job.state"
umask 077
write_state() { printf '%s' "$1" > "${STATE}.new" && mv -f "${STATE}.new" "$STATE"; }
set_targets() {
  case "$1" in
    _a|_b|shared) TARGETS="$1" ;;
    both)
      case "$SLOT" in _a) TARGETS="_b _a" ;; *) TARGETS="_a _b" ;; esac
      ;;
    *) return 1 ;;
  esac
}
job_status() {
  local state slot code pid log boot_id
  state="$(cat "$STATE" 2>/dev/null)"; state="${state:-IDLE}"
  slot="$(cat "${DATA_DIR}/job.slot" 2>/dev/null)"
  code="$(cat "${DATA_DIR}/job.exit" 2>/dev/null)"
  pid="$(cat "${DATA_DIR}/job.pid" 2>/dev/null)"
  boot_id="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
  if [ "$state" = RUNNING ]; then
    if [ "$(cat "${DATA_DIR}/job.boot" 2>/dev/null)" != "$boot_id" ]; then state=INTERRUPTED; fi
    case "$pid" in ''|*[!0-9]*) state=INTERRUPTED ;; *)
      kill -0 "$pid" 2>/dev/null || state=INTERRUPTED ;;
    esac
  fi
  log="$(tail -c 32768 "$LOG" 2>/dev/null)"
  [ "$state" != INTERRUPTED ] || log="${log}
Job interrupted. Inspect the saved backup before rebooting. Do not restart blindly."
  printf '{'
  field state "$state" ','; field slot "$slot" ','; field exit_code "$code" ','; field log "$log" ''
  printf '}\n'
}
case "$1" in
  status) job_status ;;
  start)
    [ "$ROOT" = 1 ] || { printf 'Root required\n' >&2; exit 1; }
    [ "$#" = 2 ] || exit 1
    set_targets "$2" || exit 1
    start_config="$DEVICE_CONFIG"
    previous_part=""
    # Check every selected slot before either writer can start.
    for selected in $TARGETS; do
      target="$selected"
      [ "$target" != shared ] || target=""
      patch_gate "$target" || { printf '%s\n' "$PATCH_REASON" >&2; exit 1; }
      resolved_part="$(readlink -f "$PATCH_PART")" || exit 1
      [ "$resolved_part" != "$previous_part" ] || { printf 'Slot partitions resolve to the same device\n' >&2; exit 1; }
      previous_part="$resolved_part"
      inspect_pps "$target"
      case "$PPS" in DISABLED|PARTIAL) ;; *) printf '%s\n' "$PPS_REASON" >&2; exit 1 ;; esac
    done
    [ "$DEVICE_CONFIG" = "$start_config" ] || { printf 'Device profile changed; review again\n' >&2; exit 1; }
    mkdir -p "$DATA_DIR" || exit 1
    mkdir "$LOCK" 2>/dev/null || { printf 'A patch job is running or needs recovery\n' >&2; exit 1; }
    : > "$LOG"
    rm -f "${DATA_DIR}/job.pid" "${DATA_DIR}/job.exit"
    printf '%s' "$2" > "${DATA_DIR}/job.slot" || exit 1
    printf '%s' "$start_config" > "${DATA_DIR}/job.profile" || exit 1
    cat /proc/sys/kernel/random/boot_id > "${DATA_DIR}/job.boot" || exit 1
    write_state RUNNING || exit 1
    nohup sh "$0" run "$2" >/dev/null 2>&1 </dev/null &
    printf '%s' "$!" > "${DATA_DIR}/job.pid"
    job_status
    ;;
  run)
    [ "$ROOT" = 1 ] && [ -d "$LOCK" ] || exit 1
    [ "$(cat "${DATA_DIR}/job.slot")" = "$2" ] && [ "$(cat "$STATE")" = RUNNING ] || exit 1
    set_targets "$2" || exit 1
    finish() {
      code=$?
      trap - EXIT
      printf '%s' "$code" > "${DATA_DIR}/job.exit"
      if [ "$code" = 0 ]; then write_state SUCCEEDED; else write_state FAILED; fi
      rmdir "$LOCK" 2>/dev/null || true
      exit "$code"
    }
    trap finish EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    start_config="$(cat "${DATA_DIR}/job.profile")"
    [ "$DEVICE_CONFIG" = "$start_config" ] || { printf 'Device profile changed before job execution; no write started\n' >> "$LOG"; exit 1; }
    completed=""
    for selected in $TARGETS; do
      printf '\n=== Starting DTBO %s ===\n' "$selected" >> "$LOG"
      OP_UNLOCKER_EXPECTED_PROFILE="$start_config" sh "${MODDIR}/scripts/dtbo-patch.sh" "$selected" >> "$LOG" 2>&1
      code=$?
      if [ "$code" != 0 ]; then
        printf '\nSlot %s failed (exit %s). Completed slots: %s.\nNo further slots will be patched. Completed writes remain applied; review backups before rebooting.\n' "$selected" "$code" "${completed:-none}" >> "$LOG"
        exit "$code"
      fi
      completed="${completed}${completed:+ }${selected}"
      printf '\nCompleted slot: %s\n' "$selected" >> "$LOG"
    done
    printf '\nCompleted slots: %s\n' "$completed" >> "$LOG"
    printf 'All selected slots completed. Reboot with charger unplugged.\n' >> "$LOG"
    exit 0
    ;;
  *) exit 1 ;;
esac
