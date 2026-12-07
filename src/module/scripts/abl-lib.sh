#!/system/bin/sh
# Signed image verification and current-slot comparisons.
INSPECT="${TOOLS}/abl-inspect"
OPENSSL="${OP_UNLOCKER_OPENSSL:-${MODDIR}/prebuilt_tools/bin/openssl}"
export LD_LIBRARY_PATH="${MODDIR}/prebuilt_tools/lib:${MODDIR}/prebuilt_tools/bin:${LD_LIBRARY_PATH}"
verify_image() {
  local image="$1" out="$2" kind="${3:-abl}" cert segment
  mkdir "$out" || return 1
  if [ "$kind" = xbl-config ]; then
    "$INSPECT" "$image" "$out" xbl-config > "$out/layout.txt" || return 1
    for segment in "$out"/segment-*.bin; do
      [ -f "$segment" ] || return 1
      "$OPENSSL" dgst -sha384 -binary "$segment" > "$out/segment.actual" || return 1
      cmp -s "$out/segment.actual" "${segment%.bin}.sha384" || return 1
    done
  else
    "$INSPECT" "$image" "$out" > "$out/layout.txt" || return 1
    "$OPENSSL" dgst -sha384 -binary "$out/elf.bin" > "$out/elf.actual" || return 1
    "$OPENSSL" dgst -sha384 -binary "$out/payload.bin" > "$out/payload.actual" || return 1
    cmp -s "$out/elf.actual" "$out/elf.sha384" && cmp -s "$out/payload.actual" "$out/payload.sha384" || return 1
  fi
  for cert in leaf intermediate root; do
    "$OPENSSL" x509 -inform DER -in "$out/$cert.der" -out "$out/$cert.pem" || return 1
  done
  # Internal chain only. This deliberately makes no claim about the fused root.
  "$OPENSSL" verify -no_check_time -check_ss_sig -auth_level 2 -CAfile "$out/root.pem" -untrusted "$out/intermediate.pem" "$out/leaf.pem" > "$out/chain.txt" 2>&1 || return 1
  "$OPENSSL" x509 -in "$out/leaf.pem" -pubkey -noout > "$out/leaf.pub" || return 1
  "$OPENSSL" dgst -sha384 -verify "$out/leaf.pub" -signature "$out/signature.der" "$out/signed.bin" > "$out/signature.txt" 2>&1 || return 1
  : > "$out/verified.ok"
}
version_less() {
  # Android mksh's test integer comparisons can wrap at signed 32-bit limits.
  LC_ALL=C awk -v left="$1" -v right="$2" 'BEGIN { exit !(left+0 < right+0) }'
}
image_version() {
  local value
  [ -f "$1/verified.ok" ] || return 1
  value="$(cat "$1/version.txt" 2>/dev/null)" || return 1
  case "$value" in ''|*[!0-9]*) return 1 ;; 0) ;; 0*) return 1 ;; esac
  [ "${#value}" -le 10 ] && ! version_less 4294967295 "$value" || return 1
  printf '%s' "$value"
}
certificate_check() {
  CURRENT_CERT_HASH=''; CERTIFICATE_CHECK=UNKNOWN
  if [ -f "$1/verified.ok" ]; then
    CURRENT_CERT_HASH="$(digest "$1/leaf.der")"
    valid_hash "$CURRENT_CERT_HASH" || CURRENT_CERT_HASH=''
  fi
  [ "$PIN_VALID" = 1 ] || { CERTIFICATE_CHECK=NO_PIN; return; }
  [ -f "$WORK/candidate/verified.ok" ] && [ -n "$CURRENT_CERT_HASH" ] || return
  local candidate_hash
  candidate_hash="$(digest "$WORK/candidate/leaf.der")"
  valid_hash "$candidate_hash" || return
  if [ "$candidate_hash" = "$CURRENT_CERT_HASH" ]; then CERTIFICATE_CHECK=MATCH
  else CERTIFICATE_CHECK=MISMATCH; fi
}
version_gate() {
  VERSION_CHECK=UNKNOWN; MINIMUM_VERSION=""
  [ -f "$WORK/candidate/verified.ok" ] || { [ "$PIN_VALID" = 1 ] || VERSION_CHECK=NO_PIN; return; }
  [ -n "$BASELINE_VERSION" ] || return
  MINIMUM_VERSION="$BASELINE_VERSION"
  [ -n "$CANDIDATE_VERSION" ] || return
  if version_less "$CANDIDATE_VERSION" "$MINIMUM_VERSION"; then VERSION_CHECK=DOWNGRADE
  else VERSION_CHECK=PASS; fi
}
image_info() {
  local image="$1" out="$2" subject issuer
  [ -f "$out/verified.ok" ] || { printf 'null'; return; }
  subject="$("$OPENSSL" x509 -in "$out/leaf.pem" -noout -subject -nameopt RFC2253)" || return 1
  issuer="$("$OPENSSL" x509 -in "$out/leaf.pem" -noout -issuer -nameopt RFC2253)" || return 1
  # Layout JSON contains only validated numeric values and a fixed format label.
  printf '{"layout":'; cat "$out/layout.json"; printf ','
  field sha256 "$(digest "$image")" ','
  field canonical_sha256 "$(digest "$out/canonical.img")" ','
  field metadata_sha256 "$(digest "$out/metadata.bin")" ','
  field certificate_subject "${subject#subject=}" ','
  field certificate_issuer "${issuer#issuer=}" ','
  field certificate_sha256 "$(digest "$out/leaf.der")" ','
  field integrity VERIFIED ','; field build_version '' ','; field software_rollback "$(image_version "$out")" ''
  printf '}'
}
inspect_xbl_config() {
  local target part size out version state reason sep=""
  printf '['
  for target in $(partition_slots xbl_config); do
    [ "$target" != shared ] || target=""
    part="$(find_part xbl_config "$target")"; version=""; state=UNKNOWN
    reason="XBL configuration image is missing, unreadable or unsupported"
    if [ -n "$part" ] && [ -r "$part" ]; then
      size="$(blockdev --getsize64 "$part" 2>/dev/null)"
      case "$size" in ''|*[!0-9]*) ;; *)
        if [ "$size" -ge 4096 ] && [ "$size" -le 1048576 ]; then
          out="$WORK/xbl${target:-shared}"
          if mkdir "$out" && dd if="$part" of="$out/raw.img" bs=4096 count="$(( (size+4095)/4096 ))" >/dev/null 2>&1 &&
             [ "$(wc -c < "$out/raw.img" | tr -d ' ')" = "$size" ] &&
             verify_image "$out/raw.img" "$out/verified" xbl-config &&
             version="$(image_version "$out/verified")"; then
            state=VERIFIED; reason="Signed image version only; informational, not an ABL flash requirement"
          fi
        fi ;;
      esac
    fi
    printf '%s{' "$sep"; sep=,
    field slot "$target" ','; field partition "$part" ','; field state "$state" ','
    field version "$version" ','; field reason "$reason" ''; printf '}'
  done
  printf ']'
}
