# Supported devices

In the WebUI, check **Project code** and **Device profile** on the **Dashboard**.
OP Unlocker selects a profile using the project code. The market name and model
help identify the variant.

| Device | Project codes | Profile file | Tools in Patches |
| --- | --- | --- | --- |
| [OPPO Pad 3](#oppo-pad-3) | `24924` (`0x615c`), `24926` (`0x615e`) | `oppo-pad-3.json` | DTBO Charge Patch, ABL Swap, Recovery Flash |
| [OnePlus 13 CPH2653](#oneplus-13-cph2653) | `23821` (`0x5d0d`) | `oneplus-13.json` | ABL Swap, Recovery Flash |
| [Other projects](#generic-fallback) | Unmatched or unavailable project code | `generic.json` | ABL Swap and Recovery Flash where the partitions are available |

All profiles offer read-only `vbmeta` and `xbl_config` comparisons where the
partitions are present. A profile defines the available tools and partition names.
Confirm image compatibility for the exact hardware and firmware build before
flashing. [Partition image comparisons](Partition-Images.md)

## OPPO Pad 3

1. On the Dashboard, confirm **OPPO Pad 3 / oppo-pad-3** and project `24924` or
   `24926` in decimal or hexadecimal form.
2. Open **Patches → DTBO Charge Patch** to see the PPS55 configuration and
   eligibility for each slot. The profile uses reference overlay `24974` for
   project `24924` and `24976` for project `24926`.
3. For ABL or Recovery work, open the corresponding card and select a slot. The
   slot page shows the partition hash and its comparison with your pinned file.

The DTBO patch requires an already unlocked bootloader and disabled AVB
verification on the affected and current boot slots. The card reports the stored
PPS55 configuration. Actual charging power depends on hardware and the charger.
[DTBO patch workflow and eligibility](DTBO-Charge-Patch.md)

## OnePlus 13 CPH2653

1. On the Dashboard, confirm **OnePlus 13 (CPH2653) / oneplus-13** and project
   `23821` or `0x5d0d`. The observed codename is `OP5D55L1`.
2. Open **Patches → ABL Swap** or **Recovery Flash** to inspect the standard
   A/B partitions. Use the slot tabs to check hashes or download an image.
3. For `vbmeta` or XBL configuration, open the corresponding comparison card and
   use **Reference** to select a local image.

This profile hides the DTBO charge card. Its ABL and Recovery flags enable the
tools for this layout. [ABL image checks](ABL-Swap.md)

## Generic fallback

**Generic partition flasher / generic** means the module could not select a
named profile. The module looks for the standard partition names and leaves the
DTBO charge action disabled. Compare the discovered paths with the device layout
before using ABL or Recovery. For devices that use different names or need
different action settings, [add a device profile](Add-a-Device-Profile.md).
