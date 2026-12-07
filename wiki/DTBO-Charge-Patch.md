# DTBO PPS55 charge patch

The DTBO card checks whether the PPS protocol/power pair `2 55` is present in
each slot, or in the shared partition on unslotted devices. It supports OPPO Pad 3
projects `24924`/`0x615c` and `24926`/`0x615e`. Each slot reports Enabled,
Disabled, Partial, Unsupported or Unknown. The result counts supported CN
overlays from both families and requires an overlay for the live project.
Overseas reference overlays are used by the patch, while status counts only
supported CN overlays. A malformed or unreadable overlay produces Unknown.

The compact card shows each slot’s state. **Details** expands overlay counts,
reasons and partition paths. Open the card title for **Slot A**, **Slot B** and
**Flash**. The slot tabs show the full partition size and SHA-256, patch
eligibility and a verified download. **Flash** shows the action, status and log.
**Recheck** refreshes detection and job status.

PPS55 describes DTBO configuration. Actual power depends on the device and
charger. A DTBO change takes effect after reboot.

## Start a patch

Open **Patches → DTBO Charge Patch**. The dialog shows both slots independently,
why each can/cannot be patched, job status and the latest saved log. Opening the
profile, refreshing, installation and boot only inspect status. **Patch** opens
a selection step with checkboxes for Slot A/B and a current-boot-slot marker.
Already-enabled, unsupported or blocked slots remain visible and disabled.
Select one slot or both eligible slots, acknowledge the partition write, then
tap **Continue** to start a single background job. Back/Close never start a job.
Closing the dialog does not cancel an existing job; reopen it to follow its log.

## Slot selection and write order

For both slots, the backend preflights both before launch and patches the inactive
slot first, then the current slot. Each slot gets its own verified backup and
readback. This sequence is not atomic: if a slot fails, no further slot is tried;
completed writes remain applied. The saved log identifies completed and failed
slots and their backup paths. No automatic rollback or slot switch is performed.
Missing or aliased slot partitions are rejected; shared layouts offer one target.

## Eligibility

Patch availability requires a supported project, readable DTBO with PPS55 Disabled
or Partial, a known slot/layout, orange verified boot and consistent unlocked
bootloader reports. Top-level vbmeta verification must already be disabled for
both the target and current boot slot (or the shared vbmeta). Enabled or unknown
AVB rejects patching. These guards run in the backend and again just before the
write; they never disable AVB or change vbmeta, bootloader or active slot settings.

## Candidate image and verification

The writer adapts the existing charging module's full-property patch to the
selected partition. It uses overseas PPS55 reference overlays already present
inside that DTBO to set the supported CN charging properties and strategies.
Missing references, malformed overlays, unsupported DTBO table layouts, invalid
original AVB integrity or signing failures abort before flashing. Supported v0
DTBO tables retain page size, entry IDs, revisions and all custom words. The
candidate preserves footer flags/rollback metadata, uses the bundled **test key**,
and is signature checked. That key does not establish OEM trust or boot safety.
PPS55 already Enabled skips the write; it does not certify other charging tables.

A private backup of the original partition is compared byte-for-byte before
flashing. The writer rechecks AVB and partition mapping, rejects a changed source
snapshot, writes only the selected DTBO and verifies exact readback. Failed or
corrupt writes retain the backup path in the log; restore the matching backup
before rebooting. No automatic rollback or reboot is performed. Do not run an
OTA or another partition writer during a patch, or reboot while it is running.

## Logs and interrupted jobs

Only one job runs at a time. The latest log is kept at
`/data/adb/op_unlocker/patch.log` (the dialog displays its last 32 KiB), with state
files beside it and timestamped images under `backups/`. Older backups are retained;
a new job replaces the previous log. Missing/dead job processes and a changed boot
ID report Interrupted and keep the job lock; inspect the saved partition/backup
and resolve recovery before manually removing stale `job.lock`/`action.lock`.
The WebUI does not clear recovery locks or restart an interrupted patch.

Android execution, physical flashing, boot and charging safety still require
device qualification. The module bundles the inherited AVB signer and OpenSSL
runtime as prebuilts. [Signer and test key provenance](../THIRD_PARTY.md#inherited-avb-signing-runtime)
