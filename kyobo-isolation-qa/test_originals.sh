#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/kyobo-originals"
mkdir -p evidence/original-baseline
bt="$ANDROID_HOME/build-tools/35.0.0"
adb shell svc wifi disable
adb shell svc data disable
adb shell getprop ro.product.cpu.abilist
adb shell getprop ro.dalvik.vm.native.bridge
# Baseline uses the original signed packages without changing manifests or code.
for f in "$root/store.apk" "$root/ebook/base.apk" "$root/ebook"/split_*.apk; do
  "$bt/apksigner" verify --print-certs "$f" > "evidence/original-baseline/$(basename "$f").cert.txt"
done
fail=0
for owner in store ebook; do
  echo "ORIGINAL_BASELINE_BEGIN $owner"
  if [ "$owner" = store ]; then
    base="$root/store.apk"
    args=(install --no-incremental "$base")
  else
    base="$root/ebook/base.apk"
    args=(install-multiple "$base" "$root/ebook"/split_*.apk)
  fi
  pkg=$("$bt/aapt2" dump packagename "$base" | tr -d '\r\n')
  test -n "$pkg"
  printf '%s\n' "$pkg" > "evidence/original-baseline/$owner.package.txt"
  echo "ORIGINAL_PACKAGE $owner $pkg"
  if ! adb "${args[@]}" > "evidence/original-baseline/$owner.install.txt" 2>&1; then
    cat "evidence/original-baseline/$owner.install.txt"
    echo "ORIGINAL_INSTALL_FAIL $owner"
    fail=1
    continue
  fi
  cat "evidence/original-baseline/$owner.install.txt"
  adb shell dumpsys package "$pkg" > "evidence/original-baseline/$owner.package-state.txt"
  adb logcat -b all -c
  adb shell am force-stop "$pkg"
  launcher=$(adb shell cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER "$pkg" | tail -1 | tr -d '\r')
  if [[ "$launcher" != "$pkg/"* ]]; then
    echo "ORIGINAL_LAUNCHER_AMBIGUOUS $owner $launcher"
    adb shell cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER "$pkg"
    fail=1
    continue
  fi
  echo "ORIGINAL_LAUNCHER $owner $launcher"
  if ! adb shell am start -W -n "$launcher" | tee "evidence/original-baseline/$owner.start.txt"; then
    fail=1
  fi
  for i in $(seq 1 12); do
    sleep 5
    echo "ORIGINAL_SAMPLE $owner $i"
    adb shell pidof "$pkg" || true
    adb shell dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity' | tail -4 || true
    adb shell dumpsys meminfo "$pkg" > "evidence/original-baseline/$owner.mem-$i.txt"
  done
  adb logcat -b crash -d -v threadtime > "evidence/original-baseline/$owner.crash.txt"
  adb logcat -b events -d -v threadtime | grep -F "$pkg" > "evidence/original-baseline/$owner.events.txt" || true
  cat "evidence/original-baseline/$owner.events.txt"
  if grep -Fq "$pkg" "evidence/original-baseline/$owner.crash.txt"; then
    echo "ORIGINAL_CRASH $owner"
    cat "evidence/original-baseline/$owner.crash.txt"
    fail=1
  elif adb shell dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity' | grep -Fq "$pkg/"; then
    echo "ORIGINAL_FOREGROUND_PASS $owner"
  else
    echo "ORIGINAL_FOREGROUND_NOT_REACHED $owner"
    fail=1
  fi
  adb shell am force-stop "$pkg"
done
echo "ORIGINAL_BASELINE_RESULT $fail"
exit "$fail"
