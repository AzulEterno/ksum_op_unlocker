#!/system/bin/sh
# Read-only device diagnostics. Scratch files are the only writes.
MODDIR="$(CDPATH= cd -- "${0%/*}/.." && pwd)" || exit 1
. "${MODDIR}/scripts/device-profile.sh" || exit 1
. "${MODDIR}/scripts/dtbo.sh" || exit 1
TOOLS="${OP_UNLOCKER_TOOLS_DIR:-${MODDIR}/bin}"
FDTGET="${TOOLS}/fdtget"
MKDTIMG="${TOOLS}/mkdtimg"
BLOCK_ROOT="${OP_UNLOCKER_BLOCK_ROOT:-/dev/block}"

prop() { getprop "$1" 2>/dev/null; }
first_prop() {
  local key value
  for key in "$@"; do
    value="$(prop "$key")" || continue
    [ -z "$value" ] || { printf '%s' "$value"; return; }
  done
}
# Serialize data as JSON, including quotes, backslashes and control characters.
json_string() {
  printf '%s' "$1" | LC_ALL=C awk '
    BEGIN { printf "\""; for (i=1;i<32;i++) controls[sprintf("%c",i)]=sprintf("\\u%04x",i) }
    { if (NR>1) printf "\\n"; for (i=1;i<=length($0);i++) {
      c=substr($0,i,1)
      if (c=="\\") printf "\\\\"; else if (c=="\"") printf "\\\""
      else if (c in controls) printf "%s",controls[c]; else printf "%s",c
    } }
    END { printf "\"" }
  '
}
field() { json_string "$1"; printf ':'; json_string "$2"; printf '%s' "$3"; }
find_part() {
  local name="$1" suffix="$2" base
  case "$name" in abl|recovery|dtbo|vbmeta|xbl_config) ;; *) return 1 ;; esac
  if [ -n "$DEVICE_CONFIG" ]; then name="$(profile_get --arg key "$name" '.partitions[$key]')" || return 1; fi
  for base in "$BLOCK_ROOT/bootdevice/by-name" "$BLOCK_ROOT/by-name" "$BLOCK_ROOT"/platform/*/by-name; do
    if [ -e "${base}/${name}${suffix}" ]; then printf '%s' "${base}/${name}${suffix}"; return 0; fi
  done
  return 1
}
partition_slots() {
  if find_part "$1" _a >/dev/null || find_part "$1" _b >/dev/null; then
    printf '_a _b'
  elif find_part "$1" '' >/dev/null; then
    printf 'shared'
  else
    case "$SLOT" in _a|_b) printf '_a _b' ;; *) printf 'shared' ;; esac
  fi
}

# Parse only known keys; never evaluate boot data as shell code.
boot_value() {
  local key="$1" source="$2" file="$3"
  [ -r "$file" ] || return
  LC_ALL=C awk -v key="$key" -v source="$source" '
    function accept(k,v) {
      if(k!=key) return
      gsub(/^"|"$/, "", v)
      if(seen && value!=v) conflict=1
      value=v; seen=1
    }
    source=="bootconfig" {
      line=$0; sub(/^[ \t]+/, "",line)
      at=index(line,"="); if(!at) next
      k=substr(line,1,at-1); v=substr(line,at+1)
      gsub(/[ \t]+$/, "",k); gsub(/^[ \t]+|[ \t]+$/, "",v)
      accept(k,v)
    }
    source=="cmdline" { for(i=1;i<=NF;i++) {at=index($i,"="); if(at) accept(substr($i,1,at-1),substr($i,at+1))} }
    END { if(conflict) printf "CONFLICT"; else if(seen) printf "%s",value }
  ' "$file"
}
boot_observation() {
  local key="$1" fallback="$2" value
  value="$(boot_value "androidboot.$key" bootconfig "${OP_UNLOCKER_BOOTCONFIG:-/proc/bootconfig}")"
  if [ -n "$value" ]; then OBS_SOURCE=bootconfig; OBS_VALUE="$value"; return; fi
  value="$(boot_value "androidboot.$key" cmdline "${OP_UNLOCKER_CMDLINE:-/proc/cmdline}")"
  if [ -z "$value" ] && [ "$key" = verifiedbootstate ]; then
    value="$(boot_value oplusboot.verifiedbootstate cmdline "${OP_UNLOCKER_CMDLINE:-/proc/cmdline}")"
  fi
  if [ -n "$value" ]; then OBS_SOURCE=cmdline; OBS_VALUE="$value"
  else OBS_SOURCE=properties; OBS_VALUE="$fallback"; fi
}
read_boot_state() {
boot_observation prjname "$(prop ro.boot.prjname)"; BOOT_PROJECT="$OBS_VALUE"
boot_observation veritymode "$(prop ro.boot.veritymode)"; VERITY_MODE="$OBS_VALUE"
PROP_BOOT="$(prop ro.boot.verifiedbootstate)"
PROP_FLASH_LOCKED="$(prop ro.boot.flash.locked)"
PROP_DEVICE_STATE="$(prop ro.boot.vbmeta.device_state)"
boot_observation verifiedbootstate "$PROP_BOOT"; BOOT="$OBS_VALUE"; BOOT_SOURCE="$OBS_SOURCE"
# Do not mix hidden lock properties with a kernel lock observation.
boot_observation vbmeta.device_state ''; DEVICE_STATE="$OBS_VALUE"; LOCK_SOURCE="$OBS_SOURCE"
boot_observation flash.locked ''; FLASH_LOCKED="$OBS_VALUE"
if [ "$LOCK_SOURCE" = properties ]; then LOCK_SOURCE="$OBS_SOURCE"; fi
if [ "$LOCK_SOURCE" = properties ]; then
  DEVICE_STATE="$PROP_DEVICE_STATE"; FLASH_LOCKED="$PROP_FLASH_LOCKED"
fi
BOOT_CONFLICT=0
[ -z "$PROP_BOOT" ] || [ "$BOOT" = "$PROP_BOOT" ] || BOOT_CONFLICT=1
[ -z "$PROP_DEVICE_STATE" ] || [ -z "$DEVICE_STATE" ] || [ "$DEVICE_STATE" = "$PROP_DEVICE_STATE" ] || BOOT_CONFLICT=1
[ -z "$PROP_FLASH_LOCKED" ] || [ -z "$FLASH_LOCKED" ] || [ "$FLASH_LOCKED" = "$PROP_FLASH_LOCKED" ] || BOOT_CONFLICT=1
BOOTLOADER=UNKNOWN
BOOTLOADER_REASON="Bootloader lock observations are missing, invalid or conflicting"
case "${FLASH_LOCKED}:${DEVICE_STATE}" in
  0:unlocked|0:|:unlocked) BOOTLOADER=UNLOCKED; BOOTLOADER_REASON="Boot observations report unlocked" ;;
  1:locked|1:|:locked) BOOTLOADER=LOCKED; BOOTLOADER_REASON="Boot observations report locked" ;;
esac
SLOT_PROP="$(prop ro.boot.slot_suffix)"
if [ -z "$SLOT_PROP" ]; then
  case "$(prop ro.boot.slot)" in a) SLOT_PROP=_a ;; b) SLOT_PROP=_b ;; esac
fi
boot_observation slot_suffix "$SLOT_PROP"; SLOT="$OBS_VALUE"; SLOT_SOURCE="$OBS_SOURCE"
if [ "$SLOT_SOURCE" = properties ]; then
  boot_observation slot ''; case "$OBS_VALUE" in a|b) SLOT="_$OBS_VALUE"; SLOT_SOURCE="$OBS_SOURCE" ;; '') ;; *) SLOT=INVALID ;; esac
fi
case "$SLOT" in _a|_b|'') ;; *) SLOT=INVALID ;; esac
ROOT=0
[ "$(id -u)" != 0 ] || ROOT=1
}

read_boot_state
load_device_profile

inspect_avb() {
  AVB=UNKNOWN
  AVB_REASON="Root access is required to read vbmeta"
  AVB_PART=""
  FLAGS=""
  [ "$ROOT" = 1 ] || return
  AVB_REASON="Vbmeta partition is missing or unreadable for this slot"
  AVB_PART="$(find_part vbmeta "$1")" || return
  AVB_PART="$(readlink -f "$AVB_PART")" || return
  [ -r "$AVB_PART" ] || return
  # Read the resolved partition directly; hidden boot properties are not AVB flags.
  # AVB's fixed 256-byte header is big-endian; flags are at byte 120.
  local header
  header="$(od -An -v -tu1 -N256 "$AVB_PART" 2>/dev/null)" || return
  AVB_REASON="Invalid or truncated AVB header"
  set -- $header
  [ "$#" = 256 ] || return
  [ "$1 $2 $3 $4" = '65 86 66 48' ] || return
  shift 4
  [ "$1 $2 $3 $4" = '0 0 0 1' ] || { AVB_REASON="Unsupported AVB header version"; return; }
  shift 116
  [ "$1 $2 $3" = '0 0 0' ] || { AVB_REASON="Unsupported AVB flags"; return; }
  FLAGS="$4"
  case "$FLAGS" in
    0|1) AVB=ENABLED; AVB_REASON="Vbmeta verification is enabled" ;;
    2|3) AVB=DISABLED; AVB_REASON="Vbmeta VERIFICATION_DISABLED bit is already set" ;;
    *) AVB_REASON="Unsupported AVB flags" ;;
  esac
}

inspect_pps() {
  local project dtb live=0 cpa protocol allows work_root slot_dir device_result
  PPS=UNKNOWN
  PPS_REASON="PPS55 has not been inspected"
  PPS_PART=""
  PPS_SIZE=""; PPS_HASH=""
  TOTAL=0
  ENABLED=0
  if check_device; then :; else
    device_result=$?
    if [ -n "$DEVICE_PROFILE_ERROR" ]; then PPS_REASON="$DEVICE_PROFILE_ERROR"
    elif [ "$device_result" = 2 ]; then PPS=UNSUPPORTED; PPS_REASON="DTBO charge check is unavailable in the selected device profile"
    else PPS_REASON="Cannot identify running project (ro.boot.prjname)"; fi
    return
  fi
  PPS_REASON="Root access is required to read DTBO"
  [ "$ROOT" = 1 ] || return
  PPS_REASON="DTBO partition is missing or unreadable for this slot"
  PPS_PART="$(find_part dtbo "$1")" || return
  [ -r "$PPS_PART" ] || return
  PPS_REASON="DTBO inspection tools are unavailable"
  [ -x "$FDTGET" ] && [ -x "$MKDTIMG" ] || return
  work_root="${OP_UNLOCKER_WORK_ROOT:-/data/adb/op_unlocker}"
  PPS_REASON="Cannot create private inspection directory"
  (umask 077; mkdir -p "$work_root") || return
  if [ -z "$WORK" ]; then
    WORK="$(mktemp -d "${work_root}/status.XXXXXX")" || return
  fi
  slot_dir="${WORK}/${1:-unslotted}"
  mkdir -p "$slot_dir" || return
  PPS_REASON="Cannot read DTBO"
  dd if="$PPS_PART" of="${slot_dir}/dtbo.img" bs=4096 >/dev/null 2>&1 || return
  PPS_SIZE="$(stat -Lc %s "${slot_dir}/dtbo.img" 2>/dev/null)"
  PPS_HASH="$(sha256sum "${slot_dir}/dtbo.img" | cut -d ' ' -f1)"
  case "$PPS_SIZE" in ''|0|*[!0-9]*) PPS_SIZE=''; PPS_HASH='' ;; esac
  PPS_REASON="Cannot unpack DTBO"
  "$MKDTIMG" dump "${slot_dir}/dtbo.img" -b "${slot_dir}/dtb" >/dev/null 2>&1 || return
  for dtb in "${slot_dir}"/dtb.*; do
    [ -f "$dtb" ] || continue
    PPS_REASON="Cannot classify a DTBO overlay"
    if project="$(overlay_project "$dtb")"; then :; else
      [ "$?" = 3 ] && continue
      return
    fi
    dtbo_reference "$project" >/dev/null || continue
    TOTAL=$((TOTAL + 1))
    [ "$project" != "$DEVICE_PROJECT" ] || live=$((live + 1))
    PPS_REASON="Cannot read a supported CN charging protocol"
    cpa="$("$FDTGET" "$dtb" /__symbols__ "$DTBO_PROTOCOL_SYMBOL" 2>/dev/null)" || return
    protocol="$("$FDTGET" -t i "$dtb" "$cpa" "$DTBO_PROTOCOL_PROPERTY" 2>/dev/null)" || return
    PPS_REASON="Malformed CN charging protocol"
    allows="$(pps55_enabled "$protocol")" || return
    ENABLED=$((ENABLED + allows))
  done
  PPS_REASON="No overlay matches the running project"
  [ "$live" -gt 0 ] || return
  if [ "$ENABLED" = "$TOTAL" ]; then PPS=ENABLED
  elif [ "$ENABLED" = 0 ]; then PPS=DISABLED
  else PPS=PARTIAL; fi
  PPS_REASON="${ENABLED}/${TOTAL} supported CN overlays contain PPS protocol ${DTBO_PROTOCOL_ID} at ${DTBO_POWER_W}W"
}
WORK=""
trap '[ -z "$WORK" ] || rm -rf "$WORK"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# A UI hint and a mandatory writer guard; never change AVB/lock settings.
patch_gate() {
  local target="$1" avb_target
  PATCH_AVAILABLE=0
  PATCH_REASON="Unsupported or unidentified device"
  read_boot_state
  load_device_profile
  PATCH_REASON="${DEVICE_PROFILE_ERROR:-DTBO action is disabled in the selected device profile}"
  check_device || return 1
  PATCH_REASON="Root access is required"
  [ "$ROOT" = 1 ] || return 1
  PATCH_REASON="Invalid target slot"
  case "$target" in _a|_b|'') ;; *) return 1 ;; esac
  PATCH_REASON="Target does not match the DTBO partition layout"
  case "$(partition_slots dtbo):$target" in '_a _b:_a'|'_a _b:_b'|'shared:') ;; *) return 1 ;; esac
  PATCH_REASON="Cannot determine the current boot slot"
  case "$SLOT" in _a|_b) ;; '')
    [ "$(partition_slots dtbo)" = shared ] && [ "$(partition_slots vbmeta)" = shared ] || return 1 ;;
    *) return 1 ;;
  esac
  PATCH_REASON="Bootloader must report consistent orange/unlocked state"
  [ "$BOOTLOADER" = UNLOCKED ] && [ "$BOOT" = orange ] || return 1
  avb_target="$target"
  [ "$(partition_slots vbmeta)" != shared ] || avb_target=""
  inspect_avb "$avb_target"
  PATCH_REASON="Target AVB ${AVB}: ${AVB_REASON}"
  [ "$AVB" = DISABLED ] || return 1
  if [ -n "$SLOT" ] && [ "$(partition_slots vbmeta)" != shared ] && [ "$SLOT" != "$avb_target" ]; then
    inspect_avb "$SLOT"
    PATCH_REASON="Current boot slot AVB ${AVB}: ${AVB_REASON}"
    [ "$AVB" = DISABLED ] || return 1
  fi
  PATCH_REASON="Target DTBO is missing or not readable/writable"
  PATCH_PART="$(find_part dtbo "$target")" || return 1
  [ -r "$PATCH_PART" ] && [ -w "$PATCH_PART" ] || return 1
  PATCH_REASON="Patch/signing tools are unavailable"
  [ -x "${TOOLS}/fdtput" ] && [ -x "${MODDIR}/prebuilt_tools/bin/avbtool" ] &&
    [ -r "${MODDIR}/prebuilt_tools/testkey_rsa4096.pem" ] || return 1
  PATCH_AVAILABLE=1
  PATCH_REASON="Ready to back up and patch this slot"
  return 0
}
