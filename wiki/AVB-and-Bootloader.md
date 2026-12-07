# AVB and bootloader status

AVB reads the **top-level vbmeta header for both slots**, without changing it.
Each discovered path is resolved to its actual partition node and read directly;
AVB status never falls back to `getprop`, verified-boot color or verity properties.
The UI identifies the partition header as the source of the stored flags.

## Partition layouts

Each partition family discovers its own layout. Slotted families inspect exact
`vbmeta_a`/`vbmeta_b` and `dtbo_a`/`dtbo_b` paths and display separate Slot A / Slot B
results, marking the active slot. A missing/corrupt/unreadable slot is Unknown;
its result never inherits another slot or an unslotted fallback. Unslotted-only
families appear once as **Shared / unslotted**. Mixed layouts such as shared
vbmeta plus A/B DTBO are handled independently. When both slotted and unslotted
names exist for one family, the two slotted names take precedence.

## Boot and lock observations

Boot state, slot, project and verity mode prefer `/proc/bootconfig` Android boot keys,
then `/proc/cmdline` (`androidboot.*`, plus `oplusboot.verifiedbootstate`), then
properties when kernel values are absent. `slot=a/b` is a fallback for missing
`slot_suffix`. Duplicate conflicting kernel values remain unknown. Kernel lock
observations are not mixed with hidden property lock values. The dashboard labels
boot/lock/slot sources, keeps secondary property observations and reports disagreement.
Unknown slots still permit independent A/B inspection without a false active marker.

## AVB flag interpretation

AVB v1 header flags 0/1 report Enabled; flags 2/3 report Disabled because the
`VERIFICATION_DISABLED` bit is already set. Missing/unreadable/truncated headers,
unsupported versions/flags report Unknown for that partition. This is a header
setting check, not cryptographic verification of the OEM trust chain or proof
of what the current bootloader enforced. `veritymode` is separate diagnostic data.

Bootloader and verified-boot observations describe the current boot, not the
inactive slot. Lock status uses `flash.locked` and `vbmeta.device_state`; inconsistent,
missing or malformed observations show Unknown. Unlock does not imply AVB is disabled.
Kernel data is steadier under property hiding, but is not hardware attestation.
See the eligibility rules for [DTBO](DTBO-Charge-Patch.md#eligibility) and
the separate [ABL checks](ABL-Swap.md).
