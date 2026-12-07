# ABL Swap and rollback diagnostics

Open **Patches → ABL Swap**. The image page has **Slot A**, **Slot B**, and
**Flash** tabs. The current boot slot is marked; shared-only layouts show a
shared tab in place of Slot A, with Slot B unavailable. Each slot independently
shows parsed information or its inspection failure. **Flash** contains file selection,
comparison chips, current-slot version and signing-certificate checks, the flash
slot picker and saved log.
A missing pin shows an empty state; an invalid pin shows its error while keeping
readable slot information visible. Select the existing file from **Flash**
using the shared device file browser or path field.
[Pin a local image](Partition-Images.md#pin-a-local-image)

Parsed information includes container format (Qualcomm MBN v7 / ELF32 ARM), image,
declared image extent and UEFI payload byte sizes, ELF load/entry addresses, full
and canonical image hashes, signed metadata hash, embedded certificate subject,
issuer/fingerprint and the signature/chain/payload verification result. These are
container and embedded-chain facts. Signed ABL image ARV is decoded for OEM metadata
3.0; explicit zero is a valid value. Unsupported metadata shows **Not decoded**.
The inner executable architecture and authenticated build version are not decoded.
Image ARV does not substitute for hardware anti-rollback or exact device qualification.

The source-built `abl-inspect` checks the observed Qualcomm MBN v7 ELF shape,
segment bounds, DER extents and padding. The existing OpenSSL runtime verifies
SHA-384 of the ELF header and payload, the signed metadata/hash table, and the
embedded certificate chain. The chain is self-contained integrity evidence;
it does not establish the device's fused trust anchor. Certificate expiry is
not enforced for firmware certificates (`-no_check_time`). No image re-signing or private key is used. Precheck bypass requires explicit acknowledgement.

The module reads exact A/B ABL partitions (or one shared partition), checks each
independently, and compares canonical image SHA-256 values ignoring only validated
zero partition padding. It reports Identical/Different/Unknown. Hashes identify
images; no authenticated build label is claimed. Images may be pinned even when
signature/layout verification or the current-slot certificate/version comparison
fails. Those failures appear as acknowledgeable warnings before flashing.

## Signing-certificate comparison

the pinned ABL's verified leaf certificate DER
SHA-256 is compared with the current boot slot's installed ABL certificate, not
with xbl_config or an assumed fused root. The Flash tab shows both fingerprints,
the baseline slot and Match/Different/Unavailable/No pin. Shared layouts use the
shared ABL. Unknown active slots never fall back to an inactive ABL. Rechecking
and flash preflight repeat the comparison; confirmation binds its result and the
current installed image. Mismatch/unavailable results can be explicitly acknowledged.
Different signed metadata or an inactive target's different certificate does not
create a compatibility failure when the current-slot certificate matches.

There is no target-model/project allowlist, guessed project compatibility or fused
signing-root prerequisite in the ABL profile. Certificate equality is an observed
image comparison, not proof of hardware trust or boot compatibility. Signature,
internal chain and payload integrity verification remain. DTBO policy is separate.

Only the candidate's path, size and SHA-256 stay under
`/data/adb/op_unlocker/abl/pinned/`. Pin records move as one directory under shared
action/job locks; invalid requests preserve the previous pin. Pinning never writes
a partition. A missing/unreadable/changed or oversized source cannot be written.

## ABL version check

the candidate image ARV is compared only with the current
slot's installed ABL ARV (or the shared ABL on an unslotted device). Inactive-slot
versions remain visible but do not raise this baseline. There is no hardware ABL
rollback-value check, status row or warning. Unknown current versions and
downgrades are overridable warnings. Signatures, certificates, versions and AVB/boot
observations are read again before every flash confirmation.

## XBL configuration version

the profile separately reads and shows
`xbl_config_a` and `xbl_config_b` (or a shared partition), checking bounded MBN v7
ELF64 segments, OEM signatures and embedded chain before reporting the signed ARV.
Higher, missing, corrupt or unsupported XBL configuration versions never enter the
ABL flash guard. The reported ARV belongs to the signed XBL configuration image.

## Flashing and responsibility

select Slot A, Slot B or both from the pinned
image page. All failed prechecks can be bypassed: image integrity/signature/layout,
current-slot signing-certificate mismatch/unavailable, ARV downgrade or unknown
version, bootloader lock, verified boot and AVB enabled/unknown.
These observations do not establish that an image will boot. XBL remains informational.

The **ONE GIANT WARNING: BYPASS FLASH PRECHECK** dialog lists each failed item and
requires its checkbox, then a final responsibility acknowledgement. The separate
**I have already backed up existing ABL image** checkbox starts unchecked. **Copy the
image to an external device first:** bootloader failure can prevent Android/recovery
from starting and make the tablet's internal files inaccessible.

Each Slot A/B page offers **Download this slot’s ABL image**. This explicit action
saves the full partition to a unique `abl_a-…img` or `abl_b-…img` in `/sdcard/Download`,
checks its bytes and displays its SHA-256. It does not download the pinned image.
ABL flashing performs **no automatic backup**. Inspection uses temporary scratch
images that are deleted on exit; prior user files/backups are never deleted.

The backend issues a five-minute single-use confirmation token bound to candidate
bytes, selected slots, installed images and observed boot/AVB state. State changes
require a fresh review. Confirmation also requires `backed-up` in the request. Both
slots are validated before writing; the inactive slot is written first when known.
Raw candidate bytes are zero-padded to each selected partition's size; signed
bytes are not changed. Root, addressable readable/writable targets, fitting images,
valid request/confirmation data and successful I/O remain execution requirements.
The writer checks mappings/content again and verifies full readback. Failure logs
warn that earlier slots or a partial image may have been written. No automatic
restore or reboot occurs. AVB settings, slot activation and fuses are never changed.

The version comparison does not measure hardware fuse minimums. An override
acknowledges failed observations; it does not remove hardware enforcement.
