#!/usr/bin/env bash
set -euo pipefail
pkg=kr.hitel.kyobopair.qa
adb shell getprop ro.product.cpu.abilist | tee evidence/abi.txt
adb shell svc wifi disable
adb shell svc data disable
adb logcat -c
adb install "$RUNNER_TEMP/kyobo-pair/candidate.apk" | tee evidence/install.txt
grep -q Success evidence/install.txt
failed=0
for activity in mok.android.ui.activity.intro.IntroActivity com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias; do
  adb shell am force-stop "$pkg"
  adb logcat -c
  name="$(basename "$activity")"
  adb shell am start -W -n "$pkg/$activity" | tee "evidence/$name.start.txt" || failed=1
  sleep 5
  adb shell dumpsys activity activities > "evidence/$name.activities.txt"
  adb logcat -d -s AndroidRuntime:E KY_PAIR_QA:I > "evidence/$name.logcat.txt"
  cat "evidence/$name.logcat.txt"
  grep -q 'Status: ok' "evidence/$name.start.txt" || failed=1
  if grep -q 'FATAL EXCEPTION' "evidence/$name.logcat.txt"; then failed=1; fi
  grep -E 'mResumedActivity|topResumedActivity' "evidence/$name.activities.txt" || true
  grep -E 'mResumedActivity|topResumedActivity' "evidence/$name.activities.txt" | grep -q "$pkg/" || failed=1
done
echo "ORIGINAL_LAUNCH_SMOKE_RESULT=$failed"
test "$failed" -eq 0
