#!/system/bin/sh
[ "$KSU" = true ] || abort "Install OP Unlocker with KernelSU."
[ "$API" -ge 31 ] || abort "OP Unlocker requires Android 12 or newer."
[ "$ARCH" = arm64 ] || abort "This build contains ARM64 DTBO inspection tools."
ui_print "- Installing OP Unlocker"
set_perm_recursive "$MODPATH" 0 0 0755 0644
set_perm_recursive "$MODPATH/bin" 0 0 0755 0755
set_perm_recursive "$MODPATH/prebuilt_tools/bin" 0 0 0755 0755
set_perm_recursive "$MODPATH/scripts" 0 0 0755 0755
ui_print "- Open WebUI from KernelSU to inspect your device and PPS55 status."
