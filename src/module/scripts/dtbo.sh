#!/system/bin/sh

# Return 0 for supported live hardware, 1 for unknown identity, 2 for a mismatch.
check_device() {
  if command -v boot_observation >/dev/null 2>&1; then
    boot_observation prjname "$(getprop ro.boot.prjname 2>/dev/null)"; DEVICE_PROJECT="$OBS_VALUE"
  else DEVICE_PROJECT="$(getprop ro.boot.prjname 2>/dev/null)" || DEVICE_PROJECT=""; fi
  [ -z "$DEVICE_PROFILE_ERROR" ] || return 1
  local canonical
  if profile_action dtbo_pps55; then
    canonical="$(profile_get --arg project "$DEVICE_PROJECT" '.dtbo.projects[] | select(.id == $project or (.aliases | index($project))) | .id')"
    if [ -n "$canonical" ]; then DEVICE_PROJECT="$canonical"; return 0; fi
  fi
  case "$DEVICE_PROJECT" in ''|*[!0-9a-fx]*) return 1 ;; *) return 2 ;; esac
}

# A missing project property is an unrelated overlay (3); read errors are not.
overlay_project() {
  local props values
  props="$("$FDTGET" -p "$1" / 2>/dev/null)" || return 1
  printf '%s\n' "$props" | grep -Fxq "$DTBO_PROJECT_PROPERTY" || return 3
  values="$("$FDTGET" -t i "$1" / "$DTBO_PROJECT_PROPERTY" 2>/dev/null)" || return 1
  printf '%s\n' "$values" | awk '
    { for (i = 1; i <= NF; i++) { if ($i !~ /^[0-9]+$/) exit 1; if (!n++) first = $i } }
    END { if (!n) exit 1; print first }
  '
}

# Print 0/1 for a valid protocol list; reject malformed or unaligned pairs.
pps55_enabled() {
  printf '%s\n' "$1" | awk -v protocol="$DTBO_PROTOCOL_ID" -v power="$DTBO_POWER_W" '
    { for (i = 1; i <= NF; i++) values[++n] = $i }
    END {
      if (!n || n % 2) exit 1
      for (i = 1; i <= n; i++) if (values[i] !~ /^[0-9]+$/) exit 1
      found = 0
      for (i = 1; i <= n; i += 2)
        if (values[i] == protocol && values[i + 1] == power) found = 1
      print found
    }
  '
}
