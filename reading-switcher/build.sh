#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:?Android SDK missing}}"
BT="$(find "$SDK/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)"
PLATFORM="$(find "$SDK/platforms" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)"
mkdir -p build/classes build/dex
javac -source 8 -target 8 -classpath "$PLATFORM/android.jar" -d build/classes $(find src -name '*.java')
"$BT/d8" --min-api 26 --lib "$PLATFORM/android.jar" --output build/dex $(find build/classes -name '*.class')
"$BT/aapt2" link -I "$PLATFORM/android.jar" --manifest AndroidManifest.xml -o build/unsigned.apk
(cd build/dex && zip -q ../unsigned.apk classes.dex)
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk
keytool -genkeypair -keystore build/debug.keystore -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=Android Debug,O=Android,C=US' -noprompt
"$BT/apksigner" sign --ks build/debug.keystore --ks-pass pass:android --key-pass pass:android --out build/ReadingSwitcher.apk build/aligned.apk
"$BT/apksigner" verify --verbose build/ReadingSwitcher.apk
sha256sum build/ReadingSwitcher.apk
