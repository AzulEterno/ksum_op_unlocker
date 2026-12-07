#!/system/bin/sh

# Module actions run outside the Magisk installer and need their own helpers.
MODPATH="$(CDPATH= cd -- "${0%/*}/.." && pwd)" || exit 1
ui_print() { printf '%s\n' "$*"; }
abort() { ui_print "! $*"; exit 1; }

ui_print "***************************************"
ui_print " OP Unlocker DTBO PPS55 Patch "
ui_print "***************************************"

MODID="op_unlocker"
DATA_DIR="${OP_UNLOCKER_DATA_DIR:-/data/adb/${MODID}}"
BACKUP_DIR="${DATA_DIR}/backups"
backup_img=""

[ "$(id -u)" = 0 ] || abort "Run this action as root"
. "${MODPATH}/scripts/lib.sh" || abort "Cannot load common.sh"
PATCH_CONFIG="$DEVICE_CONFIG"
[ -z "$DEVICE_PROFILE_ERROR" ] || abort "$DEVICE_PROFILE_ERROR"
[ -z "$OP_UNLOCKER_EXPECTED_PROFILE" ] || [ "$DEVICE_CONFIG" = "$OP_UNLOCKER_EXPECTED_PROFILE" ] || abort "Device profile changed before writer startup; no write started"
if check_device; then
  ui_print "- Running project: ${DEVICE_PROJECT}"
else
  device_result=$?
  # Update the description even when no partition access is permitted.
  [ "$device_result" -eq 2 ] && abort "Unsupported running project: ${DEVICE_PROJECT}; refusing to flash"
  abort "Cannot identify running project (ro.boot.prjname); refusing to flash"
fi
case "$1" in _a|_b) target_suffix="$1" ;; shared) target_suffix="" ;; *) abort "Choose _a, _b or shared" ;; esac
require_avb_state() {
  if patch_gate "$target_suffix"; then
    [ "$DEVICE_CONFIG" = "$PATCH_CONFIG" ] || abort "Device profile changed; review and try again"
    ui_print "- AVB guard: ${PATCH_REASON}"
    return 0
  fi
  [ -z "$backup_img" ] || ui_print "- Backup saved: ${backup_img}"
  abort "Patch rejected: ${PATCH_REASON}; no AVB setting is changed"
}

umask 077
mkdir -p "$DATA_DIR" || abort "Cannot create data directory"
# A second Action tap must not race a partition backup or write.
LOCK_DIR="${DATA_DIR}/action.lock"
mkdir "$LOCK_DIR" 2>/dev/null || abort "Another action is running (lock: ${LOCK_DIR})"
TMPDIR=""
cleanup() {
  cd / || return
  [ -z "$TMPDIR" ] || rm -rf "$TMPDIR"
  [ -z "$WORK" ] || rm -rf "$WORK"
  rmdir "$LOCK_DIR"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
TMPDIR="$(mktemp -d "${DATA_DIR}/action.XXXXXX")" || abort "Cannot create action temporary directory"
export TMPDIR
WORK_DIR="${TMPDIR}/${MODID}"

FDTGET="${TOOLS}/fdtget"
FDTPUT="${TOOLS}/fdtput"
MKDTIMG="${TOOLS}/mkdtimg"
AVBTOOL="${MODPATH}/prebuilt_tools/bin/avbtool"
TESTKEY="${MODPATH}/prebuilt_tools/testkey_rsa4096.pem"

export PATH="${MODPATH}/bin:${MODPATH}/prebuilt_tools/bin:${PATH}"
export PYTHONHOME="${MODPATH}/prebuilt_tools"
export LD_LIBRARY_PATH="${MODPATH}/prebuilt_tools/lib:${MODPATH}/prebuilt_tools/bin:${LD_LIBRARY_PATH}"

fail() {
  abort "$*"
}

need_file() {
  [ -f "$1" ] || fail "Missing required file: $1"
}

need_file "${FDTGET}"
need_file "${FDTPUT}"
need_file "${MKDTIMG}"
need_file "${AVBTOOL}"
need_file "${TESTKEY}"
require_avb_state


sym_path() {
  "${FDTGET}" "$1" /__symbols__ "$2" 2>/dev/null
}

has_pps_55() {
  local dtb="$1"
  local cpa
  local protocol
  cpa="$(sym_path "$dtb" "$DTBO_PROTOCOL_SYMBOL")" || return 1
  protocol="$("${FDTGET}" -t i "$dtb" "$cpa" "$DTBO_PROTOCOL_PROPERTY" 2>/dev/null)" || return 1
  [ "$(pps55_enabled "$protocol")" = 1 ]
}

# Compare every intended setting, including empty boolean properties. This is
# stronger than treating the PPS55 protocol bit as proof of a complete patch.
set_prop() {
  local dtb="$1" path="$2" prop="$3" type="$4" current props
  shift 4
  if current="$("$FDTGET" -t "$type" "$dtb" "$path" "$prop" 2>/dev/null)"; then
    [ "$current" = "$*" ] && return 0
  else
    props="$("$FDTGET" -p "$dtb" "$path" 2>/dev/null)" || fail "Cannot list target properties: ${dtb}:${path}"
    if printf '%s\n' "$props" | grep -qx "$prop"; then
      fail "Cannot read target property: ${dtb}:${path}/${prop}"
    fi
  fi
  "$FDTPUT" -t "$type" "$dtb" "$path" "$prop" "$@" >/dev/null 2>&1 || fail "Write prop failed: ${dtb}:${path}/${prop}"
  CONFIG_CHANGED=1
}

copy_prop() {
  local dst="$1"
  local src="$2"
  local dst_path="$3"
  local src_path="$4"
  local prop="$5"
  local vals

  vals="$("${FDTGET}" -t x "$src" "$src_path" "$prop" 2>/dev/null)" || fail "Read prop failed: ${src}:${src_path}/${prop}"
  set_prop "$dst" "$dst_path" "$prop" x $vals
}

copy_props_by_symbol() {
  local dst="$1"
  local src="$2"
  local label="$3"
  shift 3
  local dst_base
  local src_base
  local prop

  dst_base="$(sym_path "$dst" "$label")" || fail "Missing target symbol: $label"
  src_base="$(sym_path "$src" "$label")" || fail "Missing reference symbol: $label"

  for prop in "$@"; do
    copy_prop "$dst" "$src" "$dst_base" "$src_base" "$prop"
  done
}

find_child_path() {
  local file="$1"
  local base="$2"
  local child="$3"
  local name
  local children

  children="$("${FDTGET}" -l "$file" "$base" 2>/dev/null)" || return 1

  for name in "$child" "oplus,${child}"; do
    printf '%s\n' "$children" | grep -qx "$name" && {
      echo "${base}/${name}"
      return 0
    }
  done
  return 1
}

copy_strategy_recursive() {
  local src="$1"
  local dst="$2"
  local src_path="$3"
  local dst_path="$4"
  local prefix="$5"
  local prop
  local child
  local props
  local children

  "${FDTGET}" -p "$dst" "$dst_path" >/dev/null 2>&1 || fail "Missing target node: ${dst_path}"

  props="$("${FDTGET}" -p "$src" "$src_path" 2>/dev/null)" || fail "Cannot list reference properties: ${src}:${src_path}"
  children="$("${FDTGET}" -l "$src" "$src_path" 2>/dev/null)" || fail "Cannot list reference children: ${src}:${src_path}"
  for prop in $props; do
    case "$prop" in
      "$prefix"*) copy_prop "$dst" "$src" "$dst_path" "$src_path" "$prop" ;;
    esac
  done

  for child in $children; do
    copy_strategy_recursive "$src" "$dst" "${src_path}/${child}" "${dst_path}/${child}" "$prefix"
  done
}

copy_strategy_group() {
  local dst="$1"
  local src="$2"
  local label="$3"
  local prefix="$4"
  shift 4
  local dst_base
  local src_base
  local subtree
  local dst_sub
  local src_sub

  dst_base="$(sym_path "$dst" "$label")" || fail "Missing target symbol: $label"
  src_base="$(sym_path "$src" "$label")" || fail "Missing reference symbol: $label"

  for subtree in "$@"; do
    dst_sub="$(find_child_path "$dst" "$dst_base" "$subtree")" || fail "Missing target subtree: ${label}/${subtree}"
    src_sub="$(find_child_path "$src" "$src_base" "$subtree")" || fail "Missing reference subtree: ${label}/${subtree}"
    copy_strategy_recursive "$src" "$dst" "$src_sub" "$dst_sub" "$prefix"
  done
}

patch_one_dtb() {
  local dtb="$1" project="$2" ref="$3" index symbol property type values prefix path value
  ui_print "- Patch ${dtb}: project=${project}"
  symbol="$DTBO_PROTOCOL_SYMBOL"; property="$DTBO_PROTOCOL_PROPERTY"
  values="$(profile_get '.dtbo.protocol.values | join(" ")')"
  path="$(sym_path "$dtb" "$symbol")" || fail "Missing target symbol: $symbol"
  set_prop "$dtb" "$path" "$property" i $values
  for index in $(profile_get '.dtbo.set_properties | keys[]'); do
    symbol="$(profile_get --argjson i "$index" '.dtbo.set_properties[$i].symbol')"
    property="$(profile_get --argjson i "$index" '.dtbo.set_properties[$i].property')"
    type="$(profile_get --argjson i "$index" '.dtbo.set_properties[$i].type')"
    values="$(profile_get --argjson i "$index" '.dtbo.set_properties[$i].values | join(" ")')"
    # JSON stores unsigned decimal cells; fdtput's x input needs hexadecimal text.
    if [ "$type" = x ]; then
      values="$(for value in $values; do printf '%x ' "$value"; done)"
    fi
    path="$(sym_path "$dtb" "$symbol")" || fail "Missing target symbol: $symbol"
    set_prop "$dtb" "$path" "$property" "$type" $values
  done
  for symbol in $(profile_get '.dtbo.copy_properties[].symbol'); do
    values="$(profile_get --arg symbol "$symbol" '.dtbo.copy_properties[] | select(.symbol == $symbol) | .properties[]')"
    copy_props_by_symbol "$dtb" "$ref" "$symbol" $values
  done
  for symbol in $(profile_get '.dtbo.strategies[].symbol'); do
    values="$(profile_get --arg symbol "$symbol" '.dtbo.strategies[] | select(.symbol == $symbol) | .subtrees[]')"
    prefix="$(profile_get --arg symbol "$symbol" '.dtbo.strategies[] | select(.symbol == $symbol) | .property_prefix')"
    copy_strategy_group "$dtb" "$ref" "$symbol" "$prefix" $values
  done
}

read_avb_info() {
  local image="$1"
  local output

  ui_print "- Read AVB footer from current DTBO"
  output="$("${AVBTOOL}" info_image --image "$image" 2>/dev/null)" || fail "Cannot read DTBO AVB footer; refusing to flash without AVB hash footer"

  PARTITION_SIZE="$(echo "$output" | grep "^Image size:" | head -n1 | awk '{print $3}')"
  HASH_ALG="$(echo "$output" | grep "Hash Algorithm:" | head -n1 | awk '{print $3}')"
  PARTITION_NAME="$(echo "$output" | grep "Partition Name:" | head -n1 | awk '{print $3}')"
  SALT="$(echo "$output" | grep "Salt:" | head -n1 | awk '{print $2}')"
  ALGORITHM="$(echo "$output" | grep "^Algorithm:" | head -n1 | awk '{print $2}')"
  ROLLBACK_INDEX="$(echo "$output" | grep "Rollback Index:" | head -n1 | awk '{print $3}')"
  ROLLBACK_INDEX_LOCATION="$(echo "$output" | grep '^Rollback Index Location:' | head -n1 | awk '{print $4}')"
  AVB_FLAGS="$(echo "$output" | grep '^Flags:' | head -n1 | awk '{print $2}')"
  RELEASE="$(echo "$output" | grep "Release String:" | head -n1 | cut -d"'" -f2)"
  PROP="$(echo "$output" | grep "^[[:space:]]*Prop:" | head -n1 | sed -E "s/^[[:space:]]*Prop:[[:space:]]*([^ ]+) -> '(.*)'/\1:\2/")"

  [ -n "$PARTITION_SIZE" ] || fail "Missing partition_size in AVB footer"
  [ -n "$HASH_ALG" ] || fail "Missing hash_algorithm in AVB footer"
  [ -n "$PARTITION_NAME" ] || fail "Missing partition_name in AVB footer"
  [ -n "$SALT" ] || fail "Missing salt in AVB footer"
  [ -n "$ALGORITHM" ] || fail "Missing algorithm in AVB footer"
  [ -n "$ROLLBACK_INDEX" ] || fail "Missing rollback_index in AVB footer"
  [ -n "$ROLLBACK_INDEX_LOCATION" ] || fail "Missing rollback_index_location in AVB footer"
  case "$AVB_FLAGS" in 0|1|2|3) ;; *) fail "Missing or unsupported flags in DTBO AVB footer" ;; esac
  [ "$PARTITION_NAME" = dtbo ] || fail "Unexpected AVB partition name: ${PARTITION_NAME}"
  for number in "$PARTITION_SIZE" "$ROLLBACK_INDEX" "$ROLLBACK_INDEX_LOCATION"; do
    case "$number" in ''|*[!0-9]*) fail "Invalid numeric metadata in DTBO AVB footer" ;; esac
  done
  [ -n "$RELEASE" ] || fail "Missing release string in AVB footer"

  ui_print "- DTBO AVB footer: ${ALGORITHM}, ${HASH_ALG}, flags=${AVB_FLAGS}, rollback_location=${ROLLBACK_INDEX_LOCATION}, partition=${PARTITION_NAME}, size=${PARTITION_SIZE}"
}

sign_dtbo() {
  local image="$1"

  ui_print "- Add AVB hash footer"
  if [ -n "$PROP" ]; then
    "${AVBTOOL}" add_hash_footer \
      --image "$image" \
      --partition_size "$PARTITION_SIZE" \
      --salt "$SALT" \
      --partition_name "$PARTITION_NAME" \
      --hash_algorithm "$HASH_ALG" \
      --algorithm "$ALGORITHM" \
      --rollback_index "$ROLLBACK_INDEX" \
      --rollback_index_location "$ROLLBACK_INDEX_LOCATION" \
      --flags "$AVB_FLAGS" \
      --key "$TESTKEY" \
      --prop "$PROP" \
      --internal_release_string "$RELEASE" || fail "AVB signing failed"
  else
    "${AVBTOOL}" add_hash_footer \
      --image "$image" \
      --partition_size "$PARTITION_SIZE" \
      --salt "$SALT" \
      --partition_name "$PARTITION_NAME" \
      --hash_algorithm "$HASH_ALG" \
      --algorithm "$ALGORITHM" \
      --rollback_index "$ROLLBACK_INDEX" \
      --rollback_index_location "$ROLLBACK_INDEX_LOCATION" \
      --flags "$AVB_FLAGS" \
      --key "$TESTKEY" \
      --internal_release_string "$RELEASE" || fail "AVB signing failed"
  fi
}

verify_signed_dtbo() {
  local image="$1"

  ui_print "- Verify signed DTBO"
  "${AVBTOOL}" verify_image --image "$image" --key "$TESTKEY" >/dev/null 2>&1 || fail "Signed DTBO verification failed"
}

repack_dtbo() {
  local image="$1"
  local ref reference_project reference_dtb reference_id
  local project
  local dtb
  local dtb_list=""
  local dtb_index=0
  local patched_count=0
  local live_count=0
  CONFIG_CHANGED=0

  rm -rf "$WORK_DIR"
  mkdir -p "$WORK_DIR" || fail "Cannot create work dir"
  cp "$image" "${WORK_DIR}/dtbo.img" || fail "Cannot copy DTBO to work dir"
  cd "$WORK_DIR" || fail "Cannot enter work dir"

  ui_print "- Unpack DTBO"
  "${MKDTIMG}" dump dtbo.img -b dtb > table.info 2>/dev/null || fail "mkdtimg dump failed"
  awk -f "${MODPATH}/scripts/table-config.awk" table.info > table.cfg || fail "Unsupported DTBO table metadata; no flash performed"

  : > overlays
  for dtb in dtb.*; do
    [ -f "$dtb" ] || continue
    if project="$(overlay_project "$dtb")"; then :
    else
      [ "$?" -eq 3 ] && continue
      fail "Cannot classify overlay: ${dtb}"
    fi
    printf '%s %s\n' "$project" "$dtb" >> overlays
    [ "$project" != "$DEVICE_PROJECT" ] || live_count=$((live_count + 1))
  done
  [ "$live_count" -gt 0 ] || fail "DTBO has no overlay matching running project ${DEVICE_PROJECT}; refusing to flash"
  while read -r project dtb; do
    reference_project="$(dtbo_reference "$project")" || continue
    ref=''
    while read -r reference_id reference_dtb; do
      if [ "$reference_id" = "$reference_project" ] && has_pps_55 "$reference_dtb"; then ref="$reference_dtb"; break; fi
    done < overlays
    [ -n "$ref" ] || fail "Missing $(printf '0x%x' "$reference_project") PPS55 reference overlay; cannot verify full configuration, even if PPS55 is already enabled; no flash performed"
    patch_one_dtb "$dtb" "$project" "$ref"
    patched_count=$((patched_count + 1))
  done < overlays

  [ "$patched_count" -gt 0 ] || fail "No configured charging overlays were patched"
  ui_print "- Patched DTB entries: ${patched_count}"
  if [ "$CONFIG_CHANGED" -eq 0 ]; then
    cd / || fail "Cannot leave work dir"
    return 0
  fi

  ui_print "- Repack DTBO"
  while [ -f "dtb.${dtb_index}" ]; do
    dtb_list="${dtb_list} dtb.${dtb_index}"
    dtb_index=$((dtb_index + 1))
  done
  [ -n "$dtb_list" ] || fail "No DTB entries found after dump"
  "${MKDTIMG}" cfg_create dtbo_patched.img table.cfg >/dev/null 2>&1 || fail "mkdtimg cfg_create failed"
  "${MKDTIMG}" dump dtbo_patched.img > candidate.info 2>/dev/null || fail "Cannot inspect candidate table"
  awk -f "${MODPATH}/scripts/table-config.awk" candidate.info > candidate.cfg || fail "Invalid candidate metadata"
  cmp -s table.cfg candidate.cfg || fail "DTBO table metadata changed; no flash performed"
  cp dtbo_patched.img "$image" || fail "Cannot write patched DTBO image"
  cd / || true
}

slot_suffix="$target_suffix"
dtbo_part="$(find_part dtbo "$slot_suffix")" || fail "Target DTBO is missing"
canonical_part="$(readlink -f "$dtbo_part")" || fail "Cannot resolve DTBO"
inspect_pps "$slot_suffix"
[ "$PPS" != ENABLED ] || { ui_print "- PPS55 already enabled; no flash needed"; exit 0; }
case "$PPS" in DISABLED|PARTIAL) ;; *) fail "PPS55 check ${PPS}: ${PPS_REASON}; refusing to patch" ;; esac
dtbo_tmp="${TMPDIR}/dtbo.img"
# avbtool resolves hash descriptors as <partition_name>.img in this directory.
mkdir -p "${TMPDIR}/original" || fail "Cannot create original image directory"
snapshot_img="${TMPDIR}/original/dtbo.img"

[ -n "$dtbo_part" ] || fail "Cannot find dtbo partition for slot '${slot_suffix}'"

ui_print "- Selected slot: ${slot_suffix:-shared}"
ui_print "- DTBO partition: ${dtbo_part}"

ui_print "- Read current DTBO"
dd if="$dtbo_part" of="$snapshot_img" bs=4096 >/dev/null 2>&1 || fail "Cannot read current DTBO"
cp "$snapshot_img" "$dtbo_tmp" || fail "Cannot create temp DTBO"

repack_dtbo "$dtbo_tmp"
if [ "$CONFIG_CHANGED" -eq 0 ]; then
  ui_print "- All charging settings already match; no backup, signing or flash needed."
  exit 0
fi
read_avb_info "$snapshot_img"
ui_print "- Verify original DTBO AVB integrity (embedded key)"
"${AVBTOOL}" verify_image --image "$snapshot_img" >/dev/null 2>&1 || fail "Original DTBO AVB integrity verification failed; no flash performed"
sign_dtbo "$dtbo_tmp"
verify_signed_dtbo "$dtbo_tmp"

mkdir -p "$BACKUP_DIR" || fail "Cannot create backup dir"
timestamp="$(date +%Y%m%d-%H%M%S 2>/dev/null || date +%s)"
backup_img="${BACKUP_DIR}/dtbo${slot_suffix}_${timestamp}_$$.img"
ui_print "- Backup current DTBO: ${backup_img}"
dd if="$snapshot_img" of="$backup_img" bs=4096 conv=fsync >/dev/null 2>&1 || fail "Backup failed; no flash performed"
cmp -s "$snapshot_img" "$backup_img" || fail "Backup mismatch; no flash performed"

flash_fail() {
  fail "$*; DTBO may be partially written. Backup: ${backup_img}. Restore the matching backup before rebooting."
}

require_avb_state
[ "$(readlink -f "$PATCH_PART")" = "$canonical_part" ] || fail "Partition mapping changed; refusing to flash"
cmp -s "$snapshot_img" "$dtbo_part" || fail "DTBO changed since backup; refusing to flash"
ui_print "- Flash patched DTBO"
dd if="$dtbo_tmp" of="$dtbo_part" bs=4096 conv=fsync >/dev/null 2>&1 || flash_fail "Flashing DTBO failed"
readback_img="${TMPDIR}/dtbo_readback.img"
dd if="$dtbo_part" of="$readback_img" bs=4096 >/dev/null 2>&1 || flash_fail "Cannot read back flashed DTBO"
cmp -s "$dtbo_tmp" "$readback_img" || flash_fail "Flashed DTBO does not match verified image"



ui_print "- Backup saved: ${backup_img}"
ui_print "- Done. Partition readback verified."
