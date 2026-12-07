# OP Unlocker

OP Unlocker is a KernelSU module by Azuroso for inspecting OPPO and OnePlus
devices, comparing firmware images and applying supported partition changes.

- **Dashboard** shows device information, the active slot, Android Verified Boot
  (AVB) settings and bootloader lock status.
- **Patches** checks PPS55 charging configuration on supported OPPO Pad 3
  projects, compares pinned firmware images, and offers explicit ABL and Recovery
  flash actions. The OnePlus 13 profile supports partition tools without PPS55.
- **Settings** controls language, interface scale, themes and colors.

## Install

On ARM64 Android 12 or later, install the module ZIP from **Modules** in KernelSU
Manager and open its **WebUI**. Opening the dashboard reads device status.
Firmware changes require a separate action and confirmation.
[Installation guide](wiki/Getting-Started.md)

## Documentation

- [Wiki index](wiki/README.md)
- [Supported devices](wiki/Supported-Devices.md)
- [Add a device profile](wiki/Add-a-Device-Profile.md)
- [Partition hashes, pinned images and Recovery](wiki/Partition-Images.md)
- [ABL, rollback and signing checks](wiki/ABL-Swap.md)
- [Build and verification](wiki/Build-and-Verification.md)

Appearance settings derive from OhMyKeymint. The attribution and component
licenses are documented in [THIRD_PARTY.md](THIRD_PARTY.md).
