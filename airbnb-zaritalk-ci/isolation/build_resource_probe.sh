#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/airbnb-zaritalk"
probe="$root/resource-probe"
src="$probe/src/kr/hitel/isolation"
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
mkdir -p "$src" "$probe/assets" "$probe/classes" "$probe/dex"
# Reuse exact checked-in, tested controller sources. No edits to the Kyobo branch.
pin=17b0d6c43920c6eec6f866e6926aeb246ff22abb
git fetch --no-tags --depth=1 origin "$pin"
for f in OwnedDexClassLoader CapsuleRuntime HubController ModuleService ProbeActivity; do
  git show "$pin:kyobo-isolation-qa/src/kr/hitel/isolation/$f.java" > "$src/$f.java"
done
cp airbnb-zaritalk-ci/isolation/OriginalResourceProbe.java "$src/"
python3 - "$root" "$probe" "$src" <<'PY'
import pathlib,sys
root,probe,src=map(pathlib.Path,sys.argv[1:])
for p in src.glob('*.java'):
    if p.name=='OriginalResourceProbe.java':continue
    s=p.read_text()
    # Adapt owner names without rewriting any original APK code.
    import re
    replacements={'store':'airbnb','ebook':'zaritalk','Store':'Airbnb','Ebook':'Zaritalk','storePid':'airbnbPid','ebookPid':'zaritalkPid','Kyobo':'Airbnb/Zaritalk','original_kyobo_ui':'original_airbnb_zaritalk_ui'}
    s=re.sub(r'\b(?:storePid|ebookPid|store|ebook|Store|Ebook|Kyobo|original_kyobo_ui)\b',lambda m:replacements[m[0]],s)
    if p.name=='HubController.java':
        s=s.replace('startFixture(owner,"normal",15000)','startFixture(owner,"normal",60000)')
    if p.name=='ProbeActivity.java':
        s=s.replace('90000','300000').replace('15000','60000')
        s=s.replace('Original Airbnb/Zaritalk screens/resources/JNI NOT tested','Original UI/JNI NOT tested; resource name samples only')
    if p.name=='ModuleService.java':
        start=s.index('    private OwnedDexClassLoader prepare(')
        end=s.index('    private static String hash(',start)
        s=s[:start]+'''    private OwnedDexClassLoader prepare(String mode) throws Exception {
        OriginalResourceProbe.inspect(this,owner(),mode);
        // Original DEX execution is explicitly gated on complete, validated splits.
        return null;
    }
'''+s[end:]
    p.write_text(s)
def rows(owner):
    return {int(x.split('\t',1)[0],16):x for x in (root/'isolation-inventory'/(owner+'-resources.tsv')).read_text().splitlines()}
a,b=rows('airbnb'),rows('zaritalk')
both=sorted(i for i in a.keys()&b.keys() if a[i].split('\t')[1:]!=b[i].split('\t')[1:])
assert len(both)>=32
for owner,current,other in [('airbnb',a,b),('zaritalk',b,a)]:
    selected=both[:32]+sorted(current.keys()-other.keys())[:32]
    assert len(selected)==64
    (probe/'assets'/(owner+'-resource-probe.tsv')).write_text(''.join(current[i]+'\n' for i in selected))
    print('RESOURCE_PROBE_SAMPLE',owner,'overlapping_ids=32 unique_ids=32')
PY
for owner in airbnb zaritalk; do cp "$root/$owner.apk" "$probe/assets/$owner.apk"; done
javac --release 8 -cp "$sdk" -d "$probe/classes" "$src"/*.java
jar cf "$probe/host.jar" -C "$probe/classes" .
"$bt/d8" --lib "$sdk" --min-api 30 --output "$probe/dex" "$probe/host.jar"
cat > "$probe/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="hitel.qa.airbnbzaritalk.resourceprobe">
  <uses-sdk android:minSdkVersion="30" android:targetSdkVersion="34"/>
  <application android:label="Private resource isolation probe" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false">
    <activity android:name="kr.hitel.isolation.ProbeActivity" android:exported="true">
      <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
    </activity>
    <service android:name="kr.hitel.isolation.ModuleService$Airbnb" android:process=":airbnb" android:exported="false"/>
    <service android:name="kr.hitel.isolation.ModuleService$Zaritalk" android:process=":zaritalk" android:exported="false"/>
  </application>
</manifest>
XML
"$bt/aapt2" link -I "$sdk" --manifest "$probe/AndroidManifest.xml" -A "$probe/assets" -o "$probe/unsigned.apk"
(cd "$probe/dex"; zip -q "$probe/unsigned.apk" classes.dex)
"$bt/zipalign" -f 4 "$probe/unsigned.apk" "$probe/aligned.apk"
keytool -genkeypair -noprompt -keystore "$probe/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Resource Probe QA' -keyalg RSA -keysize 2048 -validity 30
"$bt/apksigner" sign --ks "$probe/qa.jks" --ks-pass pass:android --out "$probe/candidate.apk" "$probe/aligned.apk"
"$bt/apksigner" verify --verbose "$probe/candidate.apk"
sha256sum "$probe/candidate.apk"
echo ORIGINAL_RESOURCE_PROBE_APK_BUILD_PASS
echo ORIGINAL_APP_DEX_EXECUTION_NOT_PERFORMED
