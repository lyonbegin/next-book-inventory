#!/usr/bin/env bash
set -euo pipefail
mkdir -p evidence
pkg=com.kyobo.ebook.common.b2c
apk=input/Kyobo_Integrated_Floating_Switch.apk
adb devices -l | tee evidence/devices.txt
adb shell getprop ro.product.cpu.abilist | tee evidence/abi.txt
adb shell df -h /data | tee evidence/data-space.txt
adb shell pm list packages >/dev/null
adb logcat -c
adb logcat -b all -v threadtime > evidence/install-logcat.txt &
logger=$!
trap 'kill "$logger" 2>/dev/null || true' EXIT
start=$(date +%s)
timeout 100 adb install --no-incremental "$apk" | tee evidence/install.txt
grep -qx Success evidence/install.txt
echo "Install seconds: $(($(date +%s)-start))" | tee evidence/install-duration.txt
path=$(adb shell pm path "$pkg" | tr -d '\r' | sed -n 's/^package://p')
test -n "$path"
adb shell sha256sum "$path" | tee evidence/installed-sha256.txt
test "$(awk '{print $1}' evidence/installed-sha256.txt)" = "$(sha256sum "$apk" | awk '{print $1}')"
echo CONTROL_INSTALL_PASS | tee evidence/result.txt
