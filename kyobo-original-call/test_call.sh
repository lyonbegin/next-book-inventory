#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/kyobo-original-call"
orig="$RUNNER_TEMP/kyobo-originals"
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
hub=kr.reader.originalcall
mkdir -p "$root/classes" "$root/dex"
cat > "$root/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kr.reader.originalcall">
  <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="34"/>
  <queries>
    <package android:name="mok.android"/>
    <package android:name="com.kyobo.ebook.common.b2c"/>
  </queries>
  <application android:label="Original call internal check" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false">
    <activity android:name="kr.reader.unified.OriginalLaunchHub" android:exported="true">
      <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
    </activity>
  </application>
</manifest>
XML
javac --release 8 -cp "$sdk" -d "$root/classes" kyobo-original-call/OriginalLaunchHub.java
jar cf "$root/hub.jar" -C "$root/classes" .
"$bt/d8" --lib "$sdk" --min-api 26 --output "$root/dex" "$root/hub.jar"
"$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -o "$root/unsigned.apk"
(cd "$root/dex"; zip -q "$root/unsigned.apk" classes.dex)
"$bt/zipalign" -f 4 "$root/unsigned.apk" "$root/aligned.apk"
keytool -genkeypair -noprompt -keystore "$root/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Private Call Test' -keyalg RSA -keysize 2048 -validity 1
"$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/hub.apk" "$root/aligned.apk"
"$bt/apksigner" verify "$root/hub.apk"
echo CALLER_ONLY_COMPILE_PASS
# Original packages are installed by Android, with all original signed splits.
adb shell svc wifi disable
adb shell svc data disable
adb install --no-incremental "$orig/store.apk"
adb install-multiple --no-incremental "$orig/ebook/base.apk" "$orig/ebook/"split*.apk
adb install --no-incremental "$root/hub.apk"
echo ALL_THREE_INSTALL_PASS
adb shell getprop ro.product.cpu.abilist
adb shell dumpsys package mok.android | grep -E 'primaryCpuAbi=|secondaryCpuAbi=' || true
adb shell dumpsys package com.kyobo.ebook.common.b2c | grep -E 'primaryCpuAbi=|secondaryCpuAbi=' || true
# Compare direct original launch and hub launch on the SAME booted emulator.
# Only clear data of disposable test packages in this CI emulator.
echo COMPARE_ENV_BEGIN
adb shell getprop ro.build.version.sdk
adb shell getprop ro.dalvik.vm.native.bridge
adb shell getprop ro.product.cpu.abilist
failed=0
for owner in store ebook; do
    case "$owner" in
      store) pkg=mok.android; entry=mok.android.ui.activity.intro.IntroActivity;;
      ebook) pkg=com.kyobo.ebook.common.b2c; entry=com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias;;
    esac
    for mode in direct hub; do
        adb shell am force-stop "$hub"
        adb shell am force-stop "$pkg"
        adb shell pm clear "$pkg"
        adb shell pm clear "$hub"
        adb shell input keyevent KEYCODE_HOME
        adb logcat -b all -c
        echo COMPARISON_BEGIN "$owner" "$mode"
        if [[ "$mode" == direct ]]; then
            timeout 10 adb shell am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n "$pkg/$entry" || true
        else
            timeout 10 adb shell am start -n "$hub/kr.reader.unified.OriginalLaunchHub" --es owner "$owner" || true
        fi
        # Fixed observation window for both paths; no early pass.
        for i in $(seq 1 10); do
            sleep 3
            echo SAMPLE "$owner" "$mode" "$i"
            adb shell pidof "$pkg" || true
            adb shell dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity' > "$root/$owner-$mode.top" || true
            cat "$root/$owner-$mode.top"
        done
        adb logcat -d -b all -s ORIGINAL_LAUNCH:I AndroidRuntime:E libc:F DEBUG:F > "$root/$owner-$mode.log"
        cat "$root/$owner-$mode.log"
        adb logcat -d -b events | grep -E 'wm_on_create_called|wm_on_resume_called|am_crash|am_proc_died|am_anr|am_proc_start' | grep -F "$pkg" | tail -100 || true
        adb shell dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity|GrantPermissionsActivity' | tail -15 || true
        echo "NATIVE_FATAL_COUNT $owner $mode $(grep -c 'Fatal signal' "$root/$owner-$mode.log" || true)"
        if grep -q "$pkg/" "$root/$owner-$mode.top" && ! grep -Eq 'Fatal signal|FATAL EXCEPTION' "$root/$owner-$mode.log"; then
            echo COMPARISON_FOREGROUND_PASS "$owner" "$mode"
        else
            echo COMPARISON_FOREGROUND_FAIL "$owner" "$mode"
            failed=1
        fi
    done
done
echo COMPARISON_RESULT "$failed"
exit "$failed"
