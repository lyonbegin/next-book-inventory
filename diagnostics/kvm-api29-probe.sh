#!/usr/bin/env bash
set -euo pipefail
mkdir -p evidence
adb devices -l | tee evidence/devices.txt
adb shell getprop ro.build.version.sdk | tee evidence/api.txt
adb shell getprop ro.product.cpu.abilist | tee evidence/abi.txt
adb shell getprop ro.dalvik.vm.native.bridge | tee evidence/native-bridge.txt
grep -qx 30 evidence/api.txt
grep -q arm64-v8a evidence/abi.txt
grep -q libndk_translation.so evidence/native-bridge.txt
adb logcat -c
adb install --abi arm64-v8a --no-incremental probe.apk | tee evidence/probe-install.txt
grep -q Success evidence/probe-install.txt
adb shell am start -W -n org.example.armprobe/.Main | tee evidence/probe-launch.txt
for i in $(seq 1 20); do
 adb logcat -d -s ARM64_PROBE:I > evidence/probe-log.txt
 if grep -q 'ARM64_JNI_PASS value=29' evidence/probe-log.txt; then break; fi
 sleep 2
done
grep -q 'ARM64_JNI_PASS value=29' evidence/probe-log.txt
adb shell dumpsys package org.example.armprobe | grep primaryCpuAbi | tee evidence/probe-package.txt
grep -q 'primaryCpuAbi=arm64-v8a' evidence/probe-package.txt
adb exec-out screencap -p > evidence/probe.png
adb uninstall org.example.armprobe
echo KVM_ARM64_JNI_ENVIRONMENT_PASS | tee evidence/environment-result.txt
