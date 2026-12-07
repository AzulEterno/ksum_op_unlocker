#!/system/bin/sh
# Profiles contain data only; no config value is evaluated as shell code.
JQ="${OP_UNLOCKER_JQ:-${MODDIR}/bin/jq}"
DEVICE_PROFILES="${OP_UNLOCKER_DEVICE_PROFILES:-${MODDIR}/device_profiles}"
profile_get() { [ -n "$DEVICE_CONFIG" ] && printf '%s' "$DEVICE_CONFIG" | "$JQ" -er "$@"; }
profile_action() { profile_get --arg action "$1" '.actions[$action] == true' >/dev/null 2>&1; }
load_device_profile() {
  local profiles file count=0
  DEVICE_CONFIG=''; DEVICE_PROFILE_ERROR=''; DEVICE_PROFILE_ID=''; DEVICE_PROFILE_NAME=''; DEVICE_PROFILE_MATCHED=0
  if [ ! -x "$JQ" ]; then DEVICE_PROFILE_ERROR='Bundled jq is unavailable; actions disabled'; return; fi
  for file in "$DEVICE_PROFILES"/*.json; do
    count=$((count+1))
    if [ ! -f "$file" ] || [ "$(wc -c < "$file")" -gt 65536 ] || [ "$count" -gt 32 ]; then
      DEVICE_PROFILE_ERROR='Missing or oversized device profiles; actions disabled'; return
    fi
  done
  if ! profiles="$("$JQ" -ces -f "$MODDIR/scripts/validate-profiles.jq" "$DEVICE_PROFILES"/*.json 2>/dev/null)"; then
    DEVICE_PROFILE_ERROR='Invalid or ambiguous device profiles; actions disabled'; return
  fi
  DEVICE_CONFIG="$(printf '%s' "$profiles" | "$JQ" -ce --arg project "$BOOT_PROJECT" '
    (map(select(.match_projects | index($project))) | .[0]) // (.[] | select(.id == "generic"))')" || {
    DEVICE_PROFILE_ERROR='Cannot select device profile; actions disabled'; DEVICE_CONFIG=''; return
  }
  DEVICE_PROFILE_ID="$(profile_get '.id')"; DEVICE_PROFILE_NAME="$(profile_get '.name')"
  profile_get '.match_projects | length > 0' >/dev/null && DEVICE_PROFILE_MATCHED=1
  DTBO_PROJECT_PROPERTY="$(profile_get '.dtbo.project_property // empty')"
  DTBO_PROTOCOL_SYMBOL="$(profile_get '.dtbo.protocol.symbol // empty')"
  DTBO_PROTOCOL_PROPERTY="$(profile_get '.dtbo.protocol.property // empty')"
  DTBO_PROTOCOL_ID="$(profile_get '.dtbo.protocol.id // empty')"
  DTBO_POWER_W="$(profile_get '.dtbo.protocol.power_w // empty')"
  return 0
}
device_profile_info() {
  local action sep=''
  printf '{'; field id "$DEVICE_PROFILE_ID" ','; field name "$DEVICE_PROFILE_NAME" ','
  field matched "$DEVICE_PROFILE_MATCHED" ','; field error "$DEVICE_PROFILE_ERROR" ','
  printf '"actions":{'
  for action in dtbo_pps55 abl recovery; do
    printf '%s' "$sep"; json_string "$action"; printf ':'
    if profile_action "$action"; then printf true; else printf false; fi
    sep=,
  done
  printf '}}'
}
dtbo_reference() { profile_get --arg project "$1" '.dtbo.projects[] | select(.id == $project) | .reference'; }
