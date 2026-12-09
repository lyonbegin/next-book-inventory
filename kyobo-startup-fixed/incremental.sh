#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/kyobo-startup-fixed"
if [ -f kyobo-startup-fixed/milestones.sh ]; then source kyobo-startup-fixed/milestones.sh; else milestone() { echo "MILESTONE $*"; }; fi
stage=manifest_compare
trap 'rc=$?; milestone "$stage" failure "exit $rc"' ERR
milestone "$stage" pending
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
original="$RUNNER_TEMP/kyobo-originals/ebook/base.apk"
"$bt/aapt2" dump xmltree --file AndroidManifest.xml "$original" > "$root/original-manifest.txt"
"$bt/aapt2" dump xmltree --file AndroidManifest.xml "$root/candidate.apk" > "$root/candidate-manifest.txt"
grep -A 12 -B 4 'FirebaseInitProvider' "$root/original-manifest.txt"
if grep -q FirebaseInitProvider "$root/candidate-manifest.txt"; then echo PROVIDER_ALREADY_DECLARED; exit 1; fi
milestone "$stage" success
stage=java_compile
milestone "$stage" pending
export ROOT="$root"
python3 - <<'PY'
import os,pathlib
p=pathlib.Path(os.environ['ROOT'])/'src/LifecycleApplication.java'
s=p.read_text()
old='            stage="application_onCreate";'
new='''            // Restore original Firebase initialization before original Application.onCreate.
            if (owner.equals("ebook")) {
                stage="firebase_provider_initialization";
                Class<?> providerClass=files.loader.loadClass("com.google.firebase.provider.FirebaseInitProvider");
                ContentProvider provider=(ContentProvider)providerClass.getDeclaredConstructor().newInstance();
                android.content.pm.ProviderInfo info=new android.content.pm.ProviderInfo();
                info.authority=getPackageName()+".firebaseinitprovider";
                info.exported=false;
                info.grantUriPermissions=false;
                provider.attachInfo(context,info);
                Log.i(TAG,"FIREBASE_PROVIDER_ATTACH_PASS "+owner);
            }
            stage="application_onCreate";'''
if new not in s:
    assert s.count(old)==1
    p.write_text(s.replace(old,new))
PY
mkdir -p "$root/incremental-classes" "$root/incremental-dex"
javac --release 8 -proc:none -cp "$sdk:$root/classes" -d "$root/incremental-classes" "$root/src/LifecycleApplication.java"
milestone "$stage" success
stage=dex_compile
milestone "$stage" pending
cp -r "$root/incremental-classes/." "$root/classes/"
jar cf "$root/host.jar" -C "$root/classes" .
"$bt/d8" --lib "$sdk" --min-api 30 --output "$root/incremental-dex" "$root/host.jar"
milestone "$stage" success
stage=package_sign
milestone "$stage" pending
python3 - <<'PY'
import os,pathlib,zipfile
r=pathlib.Path(os.environ['ROOT'])
with zipfile.ZipFile(r/'candidate.apk') as src, zipfile.ZipFile(r/'incremental-unsigned.apk','w') as dst:
    for i in src.infolist():
        if i.filename.startswith('META-INF/') or (i.filename.startswith('classes') and i.filename.endswith('.dex')): continue
        dst.writestr(i,src.read(i))
    for p in sorted((r/'incremental-dex').glob('*.dex')):
        dst.write(p,p.name,compress_type=zipfile.ZIP_DEFLATED)
PY
"$bt/zipalign" -f 4 "$root/incremental-unsigned.apk" "$root/incremental-aligned.apk"
"$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/incremental.apk" "$root/incremental-aligned.apk"
"$bt/apksigner" verify "$root/incremental.apk"
milestone "$stage" success
stage=install
milestone "$stage" pending
adb install -r --abi arm64-v8a --no-incremental "$root/incremental.apk"
echo INCREMENTAL_INSTALL_PASS
milestone "$stage" success
stage=runtime
milestone "$stage" pending
python3 kyobo-startup-fixed/compare_startup.py --serial "$ANDROID_SERIAL" --disposable-emulator --original-component com.kyobo.ebook.common.b2c/com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias --candidate-component kr.reader.lifecycle.audit/com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity --candidate-process kr.reader.lifecycle.audit:ebook --output "$root/compare-incremental" || { cat "$root/compare-incremental/candidate/crash.log" || true; milestone "$stage" failure "startup comparison failed"; exit 1; }
milestone "$stage" success
