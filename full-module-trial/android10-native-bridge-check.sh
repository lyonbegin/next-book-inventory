#!/usr/bin/env bash
set -eu
echo NATIVE_BRIDGE_BEFORE
adb shell getprop ro.dalvik.vm.native.bridge
adb shell getprop ro.product.cpu.abilist
echo NATIVE_BRIDGE_FILES
adb shell 'for p in /system /vendor /product /system_ext; do if test -d "$p"; then find "$p" -iname "*houdini*" -o -iname "*ndk_translation*" -o -iname "*nativebridge*" 2>/dev/null; fi; done' || true
echo ENABLE_COMMAND
helper="$(adb shell 'command -v enable_nativebridge' | tr -d '\r' || true)"
if [[ -n "$helper" ]]; then
  echo "IMAGE_PROVIDED_ENABLE_HELPER $helper"
  adb shell enable_nativebridge || echo IMAGE_ENABLE_HELPER_FAILED
  adb reboot
  adb wait-for-device
  for i in $(seq 1 90); do if [[ "$(adb shell getprop sys.boot_completed | tr -d '\r')" == 1 ]]; then break; fi; sleep 2; done
else
  echo NO_IMAGE_PROVIDED_ENABLE_HELPER
fi
echo NATIVE_BRIDGE_AFTER
adb shell getprop ro.dalvik.vm.native.bridge
adb shell getprop ro.product.cpu.abilist
if adb shell getprop ro.product.cpu.abilist | grep -q arm64-v8a; then echo ARM64_ABI_PRESENT; else echo ARM64_ABI_ABSENT; fi
