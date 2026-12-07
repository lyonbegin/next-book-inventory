#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/isolation-qa"
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
mkdir -p evidence
trap 'cp "$root/qa.log" evidence/hub.logcat.txt 2>/dev/null || true; cp "$root/crash.log" evidence/hub-crash.logcat.txt 2>/dev/null || true' EXIT
mkdir -p "$root/assets" "$root/host-classes" "$root/host-dex"
for owner in store ebook; do
  dir="$root/$owner"
  mkdir -p "$dir/src/fixture" "$dir/classes" "$dir/dex"
  printf 'package fixture; public class Shared { public static String value(){return Dependency.value();} }\n' > "$dir/src/fixture/Shared.java"
  printf 'package fixture; public class Dependency { public static String value(){return "%s";} }\n' "$owner" > "$dir/src/fixture/Dependency.java"
  if [ "$owner" = store ]; then cls=StoreOnly; else cls=EbookOnly; fi
  printf 'package fixture; public class %s {}\n' "$cls" > "$dir/src/fixture/$cls.java"
  javac --release 8 -d "$dir/classes" "$dir"/src/fixture/*.java
  jar cf "$dir/classes.jar" -C "$dir/classes" .
  "$bt/d8" --lib "$sdk" --min-api 28 --output "$dir/dex" "$dir/classes.jar"
  printf '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kr.hitel.fixture.%s"><uses-sdk android:minSdkVersion="28" android:targetSdkVersion="34"/><application android:hasCode="true"/></manifest>' "$owner" > "$dir/AndroidManifest.xml"
  "$bt/aapt2" link -I "$sdk" --manifest "$dir/AndroidManifest.xml" -o "$dir/base.apk"
  (cd "$dir/dex"; zip -q "$dir/base.apk" classes.dex)
  cp "$dir/base.apk" "$root/assets/$owner.apk"
  sha256sum "$root/assets/$owner.apk" | cut -d' ' -f1 > "$root/assets/$owner.sha256"
done
javac --release 8 -cp "$sdk" -d "$root/host-classes" kyobo-isolation-qa/src/kr/hitel/isolation/*.java
jar cf "$root/host.jar" -C "$root/host-classes" .
"$bt/d8" --lib "$sdk" --min-api 28 --output "$root/host-dex" "$root/host.jar"
cat > "$root/AndroidManifest.xml" <<'EOF'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kr.hitel.isolation.qa">
 <uses-sdk android:minSdkVersion="28" android:targetSdkVersion="34"/>
 <application android:label="Isolation QA" android:theme="@android:style/Theme.Material.Light.NoActionBar">
  <activity android:name="kr.hitel.isolation.ProbeActivity" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/><category android:name="android.intent.category.DEFAULT"/></intent-filter></activity>
  <service android:name="kr.hitel.isolation.ModuleService$Store" android:process=":store" android:exported="false"/>
  <service android:name="kr.hitel.isolation.ModuleService$Ebook" android:process=":ebook" android:exported="false"/>
 </application>
</manifest>
EOF
"$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -A "$root/assets" -o "$root/unsigned.apk"
(cd "$root/host-dex"; zip -q "$root/unsigned.apk" classes.dex)
"$bt/zipalign" -f 4 "$root/unsigned.apk" "$root/aligned.apk"
keytool -genkeypair -noprompt -keystore "$root/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Isolation Fixture QA' -keyalg RSA -keysize 2048 -validity 3650
"$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/candidate.apk" "$root/aligned.apk"
"$bt/apksigner" verify --verbose "$root/candidate.apk"
sha256sum "$root/candidate.apk" | tee evidence/candidate.sha256
cp "$root/candidate.apk" evidence/kyobo-hub-fixture.apk
echo FIXTURE_APK_COMPILE_PASS
adb shell svc wifi disable
adb shell svc data disable
adb install --no-incremental "$root/candidate.apk" | tee evidence/install.txt
adb logcat -b all -c
adb shell am start -W -n kr.hitel.isolation.qa/kr.hitel.isolation.ProbeActivity
for i in $(seq 1 40); do
  sleep 3
  adb logcat -d -s HUB_QA:I CAPSULE_QA:I AndroidRuntime:E > "$root/qa.log"
  if grep -q HUB_SUITE_FAIL "$root/qa.log"; then cat "$root/qa.log"; exit 1; fi
  if grep -q 'HUB_SUITE_PASS' "$root/qa.log"; then break; fi
done
cat "$root/qa.log"
for marker in ISOLATION_PASS STALE_REPLY_IGNORED STOP_ACK_PASS RESTART_PASS PROCESS_DEATH_PASS RECOVERY_PASS BAD_HASH_PASS TIMEOUT_PASS HUB_SUITE_PASS; do
  grep -q "$marker" "$root/qa.log"
done
sleep 15
adb logcat -b crash -d -v threadtime > "$root/crash.log"
if grep -q kr.hitel.isolation.qa "$root/crash.log"; then cat "$root/crash.log"; exit 1; fi
echo HUB_FIXTURE_IPC_RUNTIME_PASS
echo ORIGINAL_KYOBO_EXECUTION_NOT_TESTED

