#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/pq-original-isolation"
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
test -x "$bt/aapt2"
test -x "$bt/d8"
test -s "$sdk"
mkdir -p evidence "$root/host-classes" "$root/host-dex" "$root/assets"
# The inventory step has extracted byte-exact original APK parts and ownership records.
for owner in pulda qanda; do
  test -s "$root/input/$owner/base.apk"
  mkdir -p "$root/assets/$owner"
  for p in "$root/input/$owner/"*.apk; do
    "$bt/apksigner" verify "$p"
    ln "$p" "$root/assets/$owner/$(basename "$p")"
  done
  cp "$root/input/$owner/classes.txt" "$root/input/$owner/parts.txt" "$root/assets/$owner/"
done
javac --release 8 -cp "$sdk" -d "$root/host-classes" pulda-qanda-isolation/src/kr/hitel/puldaqanda/*.java
jar cf "$root/host.jar" -C "$root/host-classes" .
"$bt/d8" --lib "$sdk" --min-api 28 --output "$root/host-dex" "$root/host.jar"
cat > "$root/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kr.hitel.puldaqanda.originalqa">
  <uses-sdk android:minSdkVersion="28" android:targetSdkVersion="34"/>
  <application android:label="Pulda Qanda original-byte QA" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false">
    <activity android:name="kr.hitel.puldaqanda.OriginalOwnershipActivity" android:exported="true">
      <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
    </activity>
    <service android:name="kr.hitel.puldaqanda.OriginalOwnershipActivity$Pulda" android:process=":pulda" android:exported="false"/>
    <service android:name="kr.hitel.puldaqanda.OriginalOwnershipActivity$Qanda" android:process=":qanda" android:exported="false"/>
  </application>
</manifest>
XML
"$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -A "$root/assets" -0 apk -o "$root/unsigned.apk"
(cd "$root/host-dex"; zip -q "$root/unsigned.apk" classes*.dex)
"$bt/zipalign" -f 4 "$root/unsigned.apk" "$root/aligned.apk"
keytool -genkeypair -noprompt -keystore "$root/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Private Original Ownership QA' -keyalg RSA -keysize 2048 -validity 3650
"$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/candidate.apk" "$root/aligned.apk"
"$bt/apksigner" verify --verbose "$root/candidate.apk"
"$bt/zipalign" -c 4 "$root/candidate.apk"
sha256sum "$root/candidate.apk" | tee evidence/original-ownership-qa.sha256
echo ORIGINAL_OWNERSHIP_QA_APK_BUILT
# A separate original-app baseline, never confused with the combined host.
adb shell svc wifi disable
adb shell svc data disable
adb shell getprop ro.product.cpu.abilist | tee evidence/emulator-abi.txt
baseline_failed=0
for owner in pulda qanda; do
  base="$root/input/$owner/base.apk"
  pkg="$("$bt/aapt2" dump badging "$base" | sed -n "s/^package: name='\([^']*\)'.*/\1/p" | head -1)"
  case "$owner:$pkg" in pulda:com.filledu.pulda2|qanda:com.mathpresso.qanda) ;; *) echo "ORIGINAL_PACKAGE_MISMATCH $owner $pkg"; exit 1;; esac
  if timeout 180 adb install-multiple --no-incremental "$root/input/$owner/"*.apk | tee "evidence/$owner-install.txt" && grep -q '^Success' "evidence/$owner-install.txt"; then
    echo ORIGINAL_INSTALL_PASS "$owner"
    adb logcat -b all -c
    activity="$(adb shell cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER "$pkg" | tr -d '\r' | tail -1)"
    if [[ "$activity" == "$pkg/"* ]]; then
      if timeout 45 adb shell am start -W -n "$activity" | tee "evidence/$owner-start.txt"; then
        sleep 8
        adb logcat -b crash -d > "evidence/$owner-crash.txt"
        if grep -Fq "$pkg" "evidence/$owner-crash.txt"; then
          echo ORIGINAL_START_CRASH "$owner"; baseline_failed=1
        else
          echo ORIGINAL_START_ATTEMPT_NO_CRASH_IN_WINDOW "$owner"
        fi
      else
        echo ORIGINAL_START_FAILED "$owner"; baseline_failed=1
      fi
    else
      echo ORIGINAL_LAUNCHER_UNRESOLVED "$owner"; baseline_failed=1
    fi
    adb shell am force-stop "$pkg"
  else
    echo ORIGINAL_INSTALL_FAILED "$owner"; baseline_failed=1
  fi
done
# The two source APK sets are embedded unchanged in the private QA host.
adb install --no-incremental "$root/candidate.apk" | tee evidence/ownership-host-install.txt
grep -q '^Success' evidence/ownership-host-install.txt
echo ORIGINAL_OWNERSHIP_HOST_INSTALL_PASS
adb logcat -b all -c
adb shell am start -W -n kr.hitel.puldaqanda.originalqa/kr.hitel.puldaqanda.OriginalOwnershipActivity
for i in $(seq 1 100); do
  adb logcat -d -s PQ_ORIGINAL_QA:I AndroidRuntime:E > evidence/ownership-runtime.txt
  if grep -q ORIGINAL_OWNER_SUITE_FAIL evidence/ownership-runtime.txt; then cat evidence/ownership-runtime.txt; exit 1; fi
  if grep -q ORIGINAL_CLASS_ISOLATION_PASS evidence/ownership-runtime.txt; then break; fi
  sleep 3
done
cat evidence/ownership-runtime.txt
grep -q 'ORIGINAL_OWNER_PASS pulda' evidence/ownership-runtime.txt
grep -q 'ORIGINAL_OWNER_PASS qanda' evidence/ownership-runtime.txt
grep -q 'SIBLING_REJECTED owner=pulda' evidence/ownership-runtime.txt
grep -q 'SIBLING_REJECTED owner=qanda' evidence/ownership-runtime.txt
grep -q ORIGINAL_CLASS_ISOLATION_PASS evidence/ownership-runtime.txt
echo ORIGINAL_CLASS_ISOLATION_TEST_PASS
echo ORIGINAL_UI_RESOURCE_CONTEXT_JNI_AND_INITIALIZATION_NOT_IMPLEMENTED
if (( baseline_failed )); then echo ORIGINAL_BASELINE_NOT_FULLY_PASSED; exit 2; fi
