# Install and open OP Unlocker

OP Unlocker requires KernelSU on ARM64 Android 12 or later. Install the module ZIP
from **Modules** in KernelSU Manager, then tap the module’s **WebUI** button.
If you need a local ZIP, follow the [build guide](Build-and-Verification.md).

The installer sets module permissions. KernelSU executes
`scripts/status.sh` on demand when the WebUI opens or Refresh is tapped, with a
30-second shell timeout covering both slots. It creates private scratch under
`/data/adb/op_unlocker` with separate extraction directories for each slot and
cleans that scratch on exit.

## WebUI tabs

- **Dashboard** shows the ColorOS version, market name, model, codename, project
  code, Android version and API level, active slot, per-slot AVB settings and
  device-wide bootloader lock status. Missing properties appear as Unknown. The
  ColorOS lookup checks `ro.build.version.oplusrom`, `ro.build.version.opporom`
  and `ro.rom.version` in order. [AVB and bootloader diagnostics](AVB-and-Bootloader.md)
- **Patches** contains the partition tools available for the selected profile.
  [Supported devices](Supported-Devices.md)
- **Settings** stores appearance and language preferences for this WebView.
  [Appearance and translations](Translations.md)

## Uninstall

Remove the module through KernelSU Manager. The host WebView stores appearance
preferences. Saved logs and backups remain in `/data/adb/op_unlocker` for
recovery.
