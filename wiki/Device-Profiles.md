# Device profiles

Device-specific data lives in `src/module/device_profiles/*.json`, installed as
`/data/adb/modules/op_unlocker/device_profiles/*.json`. Changes are read on every
new status/action command; no WebUI rebuild is needed. Module upgrades replace
these files, so keep custom copies outside the module directory.

- `oppo-pad-3.json`: projects 24924/24926 (including 0x615c/0x615e aliases), DTBO
  reference overlay mappings 24974/24976, protocol/power pair, property settings,
  copied charging property groups and strategy subtrees.
- `oneplus-13.json`: OnePlus 13 CPH2653 / OP5D55L1, project 23821 (0x5d0d).
  ABL and Recovery use their standard A/B partition names. DTBO is disabled and
  its card is hidden; this profile makes no charging-status claim.
- `generic.json`: fallback for unmatched or unidentified projects. DTBO patching
  is disabled. ABL and Recovery are available where their partitions exist.
  Confirm that an image is compatible with your device before using it.

Each file uses schema 1 with `id`, `name`, `match_projects`, `partitions`, `actions`
and `dtbo`. `match_projects` contains observed project strings; kernel boot data
is preferred over properties. Project matches and profile IDs must be unique.
Exactly one profile named `generic` has an empty match list. Add another JSON
file to configure a different device using the existing actions; no shell code
or dynamic executable paths are accepted. For a device without the DTBO action,
set `dtbo` to null and `actions.dtbo_pps55` to false; the DTBO card/dialog is hidden
once the device profile is read. Profiles configure existing
algorithms; they cannot add a different firmware parser or new action type.

`partitions` maps logical `abl`, `recovery`, `dtbo`, `vbmeta` and `xbl_config` to
base partition names. Omit slot suffixes: existing discovery still checks both
A/B slots or the shared layout. Names must be distinct safe basenames. `actions`
has boolean `dtbo_pps55`, `abl` and `recovery` flags. Disabled ABL/Recovery actions
reject pin/preflight/flash in the backend and hide those controls; partition
inspection and explicit downloads stay available. The dashboard names the selected
profile. Configuration errors are visible and disable all write actions.

DTBO `projects` map canonical decimal project IDs and aliases to reference project
IDs. `protocol` defines a symbol, property, protocol ID, power and complete cell
list. `set_properties` defines symbol/property/type/unsigned decimal cells (`i` or
`x`; cells are converted to hexadecimal for `x`). `copy_properties` groups property
names by symbol; `strategies` defines symbol/subtrees/property prefix. The shipped
JSON is the complete working example. Changing device values does not qualify
those values for hardware. Existing DTBO AVB checks and ABL/Recovery policies stay
in the implementation; parser format/size bounds are not configuration settings.

The shared loader validates all files with bundled static jq. Malformed JSON,
unknown keys, invalid data, overlapping matches, a missing fallback or unavailable
jq disable actions. Flash confirmation includes the effective profile; edits after
review require a fresh confirmation. DTBO rechecks the profile before writing.
Validate edited profiles on the host with:

```sh
jq -e -s -f src/module/scripts/validate-profiles.jq src/module/device_profiles/*.json
```
