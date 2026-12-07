# Add a device profile

A new JSON profile can match a project code, map partition names and select
which existing actions appear in the WebUI. Start with read-only inspection and
enable actions once you have verified the device and its partition layout.
[Supported devices](Supported-Devices.md)

## Identify the project and partition layout

1. Record **Project code**, **Model** and **Device code** from the Dashboard
   on the exact device variant. The loader checks `androidboot.prjname` in
   `/proc/bootconfig` first, then the same key in `/proc/cmdline`, then
   `ro.boot.prjname`. A market name alone can cover several variants.
2. Record the actual partition names from the device’s `by-name` directory.
   Use the name as it appears for a shared partition. For A/B partitions, check
   both slots and strip the `_a` and `_b` suffixes for the JSON mappings. For
   example, confirmed Recovery partitions `rescue_a` and `rescue_b` would use
   `"recovery": "rescue"`.
3. Use observed project strings in `match_projects`. The loader matches the
   exact string. Include both decimal and lowercase hexadecimal forms when the
   device variants you verified report both. Profile IDs and matching strings
   must be unique across the installed profile set.

## Create the JSON file

Put a file named after the new profile ID in `src/module/device_profiles/`.
Use the example below as a template, replacing the sample ID, name, project
codes and partition mappings with the values verified for your device. Use a
lowercase ID with digits or hyphens after the initial letter. Keep the shipped
`generic.json` as the fallback.

```json
{
  "schema": 1,
  "id": "example-device",
  "name": "Example device",
  "match_projects": ["30000", "0x7530"],
  "partitions": {
    "abl": "abl",
    "recovery": "recovery",
    "dtbo": "dtbo",
    "vbmeta": "vbmeta",
    "xbl_config": "xbl_config"
  },
  "actions": {
    "dtbo_pps55": false,
    "abl": false,
    "recovery": false
  },
  "dtbo": null
}
```

Supply all five mapping keys with distinct base names. If a partition is
absent, retain its standard base name and keep its corresponding write action
disabled. With the example's action settings, ABL and Recovery inspection and
downloads remain available where readable partitions exist.

For ABL or Recovery support, change only the action flag for the feature you have
verified. Keep `dtbo_pps55` set to `false` and `dtbo` set to `null` until you have
verified the expected DTBO layout, project and reference overlays, and charging
properties for that device. The Pad 3 profile shows how those fields fit
together. [Device profile configuration reference](Device-Profiles.md)

## Validate and verify

Set `TMP` to a user-owned temporary directory for the test fixtures. From the
repository root, validate the complete set and run the profile fixtures.
The validator checks the schema and exact strings across the profiles, including
duplicate IDs, duplicate project codes and partition naming rules.

```sh
jq -e -s -f src/module/scripts/validate-profiles.jq src/module/device_profiles/*.json
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_profiles.py -v
```

Build and install a local test ZIP on the intended device. Open the WebUI and
refresh the Dashboard. Confirm the expected profile ID and project code, then
check the detected paths, active slot, and slot layout in the partition views.
Confirm that the enabled actions match the profile and that a missing partition
appears unavailable. The host fixtures verify mapping and action behavior on
test files. Device testing verifies the actual partition layout and hardware
behavior. [Build and verification](Build-and-Verification.md)
