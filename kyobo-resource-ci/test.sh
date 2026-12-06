#!/usr/bin/env bash
set -euo pipefail
mkdir -p evidence
adb wait-for-device
adb shell getprop sys.boot_completed | tee evidence/boot.txt
adb shell getprop ro.product.cpu.abilist | tee evidence/abi.txt
adb install -r "$RUNNER_TEMP/kyobo-resource/probe.apk" | tee evidence/install.txt
grep -q Success evidence/install.txt
adb logcat -c
adb shell am start -W -n kr.hitel.kyoboresourceprobe/.Probe | tee evidence/launch.txt
for i in $(seq 1 30); do
  adb logcat -d -s KY_RES_PROBE:I AndroidRuntime:E > evidence/runtime.txt
  if grep -Eq 'RESULT=|FAILED' evidence/runtime.txt; then break; fi
  sleep 1
done
cat evidence/runtime.txt
grep -q RESULT=PASS evidence/runtime.txt
