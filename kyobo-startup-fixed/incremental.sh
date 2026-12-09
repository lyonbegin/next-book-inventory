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
python3 - <<'META'
import os,pathlib,re,xml.etree.ElementTree as E
r=pathlib.Path(os.environ['ROOT'])
ns='http://schemas.android.com/apk/res/android'
E.register_namespace('android',ns)
tree=E.parse(r/'AndroidManifest.xml')
app=tree.getroot().find('application')
name='com.google.firebase.components.ComponentDiscoveryService'
key='{'+ns+'}'
for old in list(app):
    if old.tag=='service' and old.get(key+'name')==name: app.remove(old)
service=E.SubElement(app,'service',{key+'name':name,key+'exported':'false',key+'directBootAware':'true',key+'process':':ebook'})
lines=(r/'original-manifest.txt').read_text().splitlines()
found=False
for i,line in enumerate(lines):
    if 'E: meta-data' not in line: continue
    attrs=' '.join(lines[i+1:i+4])
    m=re.search(r'android:name[^=]*="(com\.google\.firebase\.components:[^"]+)"',attrs)
    v=re.search(r'android:value[^=]*="(com\.google\.firebase\.components\.ComponentRegistrar)"',attrs)
    if m and v:
        E.SubElement(service,'meta-data',{key+'name':m.group(1),key+'value':v.group(1)})
        found=True
assert found,'No original Firebase registrar metadata found'
tree.write(r/'AndroidManifest.xml',encoding='unicode')
META
"$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -o "$root/manifest-patch.apk"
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
        if i.filename=='AndroidManifest.xml' or i.filename.startswith('META-INF/') or (i.filename.startswith('classes') and i.filename.endswith('.dex')): continue
        dst.writestr(i,src.read(i))
    with zipfile.ZipFile(r/'manifest-patch.apk') as manifest: dst.writestr('AndroidManifest.xml',manifest.read('AndroidManifest.xml'))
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
output=$(mktemp -d "$root/compare-incremental.XXXXXXXX")/evidence
echo "FRESH_RUNTIME_EVIDENCE=$output"
python3 kyobo-startup-fixed/compare_startup.py --serial "$ANDROID_SERIAL" --disposable-emulator --original-component com.kyobo.ebook.common.b2c/com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias --candidate-component kr.reader.lifecycle.audit/com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity --candidate-process kr.reader.lifecycle.audit:ebook --output "$output" || { cat "$output/candidate/crash.log" || true; milestone "$stage" failure "startup comparison failed"; exit 1; }
milestone "$stage" success
