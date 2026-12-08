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
  <uses-sdk android:minSdkVersion="30" android:targetSdkVersion="34"/>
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
"$bt/d8" --lib "$sdk" --min-api 30 --output "$root/dex" "$root/hub.jar"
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
failed=0
for owner in store ebook; do
    if [[ "$owner" == store ]]; then pkg=mok.android; else pkg=com.kyobo.ebook.common.b2c; fi
    adb shell am force-stop "$hub"
    adb shell am force-stop "$pkg"
    adb logcat -b all -c
    adb shell am start -W -n "$hub/kr.reader.unified.OriginalLaunchHub" --es owner "$owner"
    reached=0
    for i in $(seq 1 20); do
        adb shell dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity' > "$root/$owner.top" || true
        if grep -q "$pkg/" "$root/$owner.top"; then
            sleep 3
            adb shell dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity' > "$root/$owner.top" || true
            if grep -q "$pkg/" "$root/$owner.top"; then reached=1; break; fi
        fi
        sleep 2
    done
    adb logcat -d -b all -s ORIGINAL_LAUNCH:I AndroidRuntime:E libc:F DEBUG:F > "$root/$owner.log"
    cat "$root/$owner.top" "$root/$owner.log"
    if grep -q "INTENT_SENT $pkg" "$root/$owner.log" && [[ "$reached" == 1 ]]; then
        echo ORIGINAL_FOREGROUND_PASS "$owner"
    else
        echo ORIGINAL_FOREGROUND_FAIL "$owner"
        failed=1
    fi
done
echo CALL_ONLY_RESULT "$failed"
exit "$failed"
