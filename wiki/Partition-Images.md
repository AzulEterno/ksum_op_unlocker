# Partition images and Recovery Flash

The partition tools show **Slot A** and **Slot B** and mark the current boot slot.
A shared layout shows one target. Use **Flash** for ABL and Recovery or
**Reference** for vbmeta and XBL configuration. DTBO has a separate patch
workflow. [DTBO PPS55 charge patch](DTBO-Charge-Patch.md)

## Compare installed and pinned images

ABL, Recovery, vbmeta and XBL configuration show the full partition SHA-256, raw
pinned file SHA-256 and match result together on each slot tab. If padding changes
the pinned file hash, the tab also shows the padded SHA-256 used for the match.
The comparison covers the full partition, padding shorter pinned files with zeros
to the partition size. The Flash or Reference tab summarizes both slots.
For vbmeta and XBL configuration, open **Patches → vbmeta Comparison** or **XBL
Configuration Comparison**, then use **Reference** to pin a file. These profiles
provide inspection and comparison only. Each profile keeps its own file reference.
When the current boot slot differs from a valid pin, its tab reads **\*Flash** and
the profile icon on Patches has a red dot. An inactive-slot difference alone does
not trigger either marker. Missing/changed pins, unreadable partitions and unknown
boot slots do not show a mismatch marker; shared layouts use their sole target.
These observations do not add Recovery eligibility checks.

## Pin a local image

On the **Flash** or **Reference** tab, browse device storage or enter an absolute
path, then tap **Pin file reference**. The source must be an existing, readable, nonempty file
under shared or external device storage. The WebUI does not upload its contents.
Paths cross the root shell bridge as generated base64 arguments, never shell code.
Each profile's private `pinned/` directory stores only `path`, `size` and `sha256`.
There is no managed image copy or saved device context. Missing or changed source
files require pinning again. Keep the original accessible until flashing finishes.
Replacing a pin invalidates its previous confirmation.

## Download and back up ABL or Recovery

Each ABL and Recovery slot can save a verified partition image with a unique name
in `/sdcard/Download` and display its SHA-256. Copy the downloaded image to an
external device so it remains available if Android fails to start. The backup acknowledgement is
initially unchecked for every flash selection.

## Flash confirmation and verification

The five-minute, single-use confirmation binds the profile, source path/size/hash,
selected targets, partition mappings/content and boot ID, plus profile observations.
Changed state requires a fresh review. Both targets are checked before any write;
the inactive slot is written first when known. Existing source bytes and zero
padding stream directly to each selected partition without a full image copy.
The writer compares full readback with the expected padded hash and verifies the
image prefix against the pinned hash. No automatic backup, restore, slot switch or
reboot occurs. Partial failure stops further writes and leaves recovery advice in
the log. Root access, valid readable/writable targets, size fit, unchanged source,
valid confirmation and successful I/O remain execution requirements.

## Recovery Flash

Open **Patches → Recovery Flash**. Pin an existing Recovery image and select one
slot or both. Image eligibility checks only whether its size fits each partition.
No format, signature, device, AVB or rollback check is applied; size fit does not
establish boot compatibility. After the unchecked backup/write acknowledgements,
a normal confirmation dialog requires explicit responsibility before flashing.
Oversized images are unavailable for that slot. Common reference and I/O checks
described above still apply. Status shows partition sizes, full partition hashes and source reference
details; it does not claim to parse a Recovery boot image.

For the ABL-specific signature, certificate and rollback comparisons, see
[ABL Swap](ABL-Swap.md).

## Shared implementation

The shared backend entry is `scripts/partition-flash.sh PROFILE ACTION`. Common
reference validation, locks, browsing, downloads, slot mapping, confirmation and
streaming writes live in `flash-lib.sh` and that entry. Policy callbacks live in
`scripts/profiles/`: candidate inspection, slot inspection, extra status fields,
global checks and selected-target checks. `PartitionProfile.vue` owns the shared
UI; `flasher.ts` supplies its bridge and profile labels. Adding a profile requires
its policy callbacks, backend allowlist, response validation, labels/catalogs and
card. ABL's parsed details remain specific to ABL. The `vbmeta` and `xbl_config`
comparison profiles accept `status`, `files` and `pin`.

`scripts/partition-flash.sh dtbo download _a|_b|shared` exposes only the same
verified read-only download, honoring JSON partition names and shared job/action
locks. DTBO pin, preflight and raw flash requests are rejected. Use its guarded
patch job from the Flash tab. Status size/SHA-256 comes from the existing DTBO
inspection snapshot; it does not cause an extra full partition read. Unavailable
detection leaves those fields unknown while an explicit partition download can
still be offered. Downloads create user files in `/sdcard/Download`; copy backups
to an external device as prompted.

`PartitionTabs.vue` and `PartitionSlotInfo.vue` provide shared three-tab
navigation, keyboard navigation and slot details.
