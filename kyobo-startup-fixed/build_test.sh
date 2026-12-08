#!/usr/bin/env bash
set -euo pipefail
repo=kyobo-rebuild-lifecycle
root="$RUNNER_TEMP/kyobo-startup-fixed"
original="$RUNNER_TEMP/kyobo-originals"
bt="$ANDROID_HOME/build-tools/35.0.0"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
pkg=kr.reader.lifecycle.audit
if [ "${1:-}" = "--build-only" ]; then
  mkdir -p "$root/src" "$root/classes" "$root/dex" "$root/assets/modules/store" "$root/assets/modules/ebook"
  base64 -d "$repo/checkpoint-src.zip.b64" > "$root/checkpoint-src.zip"
  echo "fb4c3642b4214947b6798dbcea36028acca944db2ad7e6caa8e96547adec5fee  $root/checkpoint-src.zip" | sha256sum -c -
  unzip -oq "$root/checkpoint-src.zip" -d "$root/src"
  echo CHECKPOINT_SOURCE_VERIFIED
  cp "$original/store.apk" "$root/assets/modules/store/base.apk"
  cp "$original/ebook/"*.apk "$root/assets/modules/ebook/"
  for owner in store ebook; do
    (cd "$root/assets/modules/$owner"; for p in *.apk; do printf '%s\t%s\n' "$p" "$(sha256sum "$p" | cut -d' ' -f1)"; done) > "$root/assets/modules/$owner/parts.tsv"
  done
  cat > "$root/src/LifecycleApplication.java" <<'JAVA'
package kr.reader.unified;
import android.app.*;
import android.content.*;
import android.os.Bundle;
import android.util.Log;

/** Offline compatibility experiment: uses the REAL host package/UID, never substitutes original identity. */
public final class LifecycleApplication extends Application {
    static ModuleFiles files;
    static ModuleResources resources;
    static Application original;
    static String owner;
    static final String TAG="REBUILD_LIFECYCLE";
    @Override public void onCreate() {
        super.onCreate();
        String process=Application.getProcessName();
        if(!process.endsWith(":store")&&!process.endsWith(":ebook"))return;
        owner=process.substring(process.lastIndexOf(':')+1);
        String stage="stage_files";
        try {
            Log.i(TAG,"BEGIN "+owner+" host="+getPackageName()+" uid="+android.os.Process.myUid());
            files=ModuleFiles.stage(this,owner);
            Log.i(TAG,"FILES_PASS "+owner+" parts="+files.apks.size()+" native="+files.nativeDirectory);
            stage="resources";
            resources=new ModuleResources(this,files);
            String expected=owner.equals("store")?"mok.android":"com.kyobo.ebook.common.b2c";
            String appName=owner.equals("store")?"mok.android.common.MainApplication":"com.kyobo.ebook.common.b2c.B2CApplication";
            int theme=owner.equals("store")?0x7f1200e8:0x7f14000d;
            ModuleContext context=new ModuleContext(this,files,resources,theme);
            if(!getPackageName().equals(context.getPackageName()))throw new IllegalStateException("Host identity changed");
            Log.i(TAG,"CONTEXT_PASS "+owner+" actual="+context.getPackageName()+" original_declared="+expected);
            stage="application_attach";
            Instrumentation inst=new Instrumentation();
            original=inst.newApplication(files.loader,appName,context);
            context.bindApplication(original);
            Log.i(TAG,"APPLICATION_ATTACH_PASS "+owner+" "+original.getClass().getName());
            stage="application_onCreate";
            inst.callApplicationOnCreate(original);
            Log.i(TAG,"APPLICATION_ONCREATE_PASS "+owner);
            registerActivityLifecycleCallbacks(new ActivityLifecycleCallbacks(){
              public void onActivityCreated(Activity a,Bundle b){Log.i(TAG,"ACTIVITY_CREATED "+owner+" "+a.getClass().getName());}
              public void onActivityStarted(Activity a){}
              public void onActivityResumed(Activity a){Log.i(TAG,"ACTIVITY_RESUMED "+owner+" "+a.getClass().getName());}
              public void onActivityPaused(Activity a){}
              public void onActivityStopped(Activity a){}
              public void onActivitySaveInstanceState(Activity a,Bundle b){}
              public void onActivityDestroyed(Activity a){}
            });
        } catch(Exception | LinkageError e) {
            Log.e(TAG,"FAIL "+owner+" stage="+stage,e);
            throw new IllegalStateException("Original initialization failed at "+stage,e);
        }
    }
}
JAVA
  echo '1611a408f08c5340028b18160d60452859c6e9a4b812562df8630ccb71e92af5  kyobo-startup-fixed/LifecycleFactory.java' | sha256sum -c -
  cp kyobo-startup-fixed/LifecycleFactory.java "$root/src/LifecycleFactory.java"
  base64 -d kyobo-startup-fixed/checkpoint.dex.gz.b64 | gzip -d > "$root/checkpoint.dex"
  echo "8253a717ca6ba6f96232ff7c5c4a17601fcdf1b3cfe40c5d615633fb8d52a36a  $root/checkpoint.dex" | sha256sum -c -
  echo ORIGINAL_COMPILED_DEX_VERIFIED
  cat > "$root/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kr.reader.lifecycle.audit">
 <uses-sdk android:minSdkVersion="30" android:targetSdkVersion="34"/>
 <application android:name="kr.reader.unified.LifecycleApplication" android:appComponentFactory="kr.reader.unified.LifecycleFactory" android:label="Private lifecycle audit" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false" android:debuggable="false" android:extractNativeLibs="true">
  <activity android:name="mok.android.ui.activity.intro.IntroActivity" android:process=":store" android:exported="true"/>
  <activity android:name="com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity" android:process=":ebook" android:exported="true"/>
 </application>
</manifest>
XML
  mkdir -p "$root/types/kr/reader/unified"
  for type in ModuleLoader ModuleFiles ModuleResources ModuleContext; do
    mv "$root/src/$type.java" "$root/types/kr/reader/unified/"
  done
  # Read existing type declarations only; do not emit or replace their compiled classes.
  javac --release 8 -proc:none -implicit:none -sourcepath "$root/types" -cp "$sdk" -d "$root/classes" "$root/src/LifecycleApplication.java" "$root/src/LifecycleFactory.java"
  test "$(find "$root/classes" -type f -name 'Module*.class' | wc -l)" = 0
  echo ADDITIONAL_JAVA_COMPILE_PASS

  jar cf "$root/host.jar" -C "$root/classes" .
  "$bt/d8" --lib "$sdk" --min-api 30 --output "$root/dex" "$root/host.jar"
  echo ADDITIONAL_DEX_COMPILE_PASS
  "$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -o "$root/unsigned.apk"
  ROOT="$root" python3 - <<'PY'
import os,pathlib,zipfile,hashlib
r=pathlib.Path(os.environ['ROOT'])
# Standard Android ABI packaging: copy the original ARM64 native entries unchanged.
# Identical cross-module files are deduplicated; different bytes fail the build.
native={}
for apk in sorted((r/'assets/modules').rglob('*.apk')):
    with zipfile.ZipFile(apk) as original:
        for name in original.namelist():
            if not name.startswith('lib/arm64-v8a/') or not name.endswith('.so'):
                continue
            data=original.read(name)
            if name in native and native[name]!=data:
                raise RuntimeError('Conflicting native file '+name)
            native[name]=data
assert len(native)==14, f'Unexpected ARM64 inventory: {len(native)}'
with zipfile.ZipFile(r/'unsigned.apk','a') as z:
    z.write(r/'checkpoint.dex','classes.dex',compress_type=zipfile.ZIP_DEFLATED)
    for name,data in sorted(native.items()):
        z.writestr(name,data,compress_type=zipfile.ZIP_DEFLATED)
        print('ORIGINAL_NATIVE_ENTRY',name,len(data),hashlib.sha256(data).hexdigest())
    for i,p in enumerate(sorted((r/'dex').glob('*.dex')),2):
        z.write(p,f'classes{i}.dex',compress_type=zipfile.ZIP_DEFLATED)
    for p in (r/'assets').rglob('*'):
        if p.is_file():z.write(p,'assets/'+p.relative_to(r/'assets').as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix=='.apk' else zipfile.ZIP_DEFLATED)
PY
  "$bt/zipalign" -f 4 "$root/unsigned.apk" "$root/aligned.apk"
  keytool -genkeypair -noprompt -keystore "$root/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Private Lifecycle Audit' -keyalg RSA -keysize 2048 -validity 1
  "$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/candidate.apk" "$root/aligned.apk"
  "$bt/apksigner" verify "$root/candidate.apk"
  unzip -p "$root/candidate.apk" classes.dex | sha256sum | grep '^8253a717ca6ba6f96232ff7c5c4a17601fcdf1b3cfe40c5d615633fb8d52a36a '
  ROOT="$root" python3 - <<'PY'
import os,pathlib,zipfile
r=pathlib.Path(os.environ['ROOT'])
with zipfile.ZipFile(r/'candidate.apk') as candidate:
    entries=set()
    for apk in (r/'assets/modules').rglob('*.apk'):
        with zipfile.ZipFile(apk) as original:
            for name in original.namelist():
                if name.startswith('lib/arm64-v8a/') and name.endswith('.so'):
                    assert candidate.read(name)==original.read(name), name
                    entries.add(name)
    assert len(entries)==14
    print('APK_ORIGINAL_NATIVE_UNCHANGED',len(entries))
PY
  echo APK_ORIGINAL_DEX_UNCHANGED
  echo REBUILD_COMPILE_PASS "$(stat -c %s "$root/candidate.apk")"
  exit 0
fi
# This is the prior limited two-Activity candidate, not a completed integrated app.
# No original app code or security components are modified.
test -s "$root/candidate.apk"
adb shell svc wifi disable
adb shell svc data disable
adb install --no-incremental "$original/store.apk"
adb install-multiple --no-incremental "$original/ebook/base.apk" "$original/ebook/"split*.apk
adb install --no-incremental "$root/candidate.apk"
echo STARTUP_FIXED_INSTALL_PASS
for installed in com.kyobo.ebook.common.b2c "$pkg"; do
  echo "INSTALLED_ABI_BEGIN $installed"
  adb shell dumpsys package "$installed" | grep -E 'primaryCpuAbi=|secondaryCpuAbi=|nativeLibraryDir=|nativeLibraryRootDir='
done
adb shell getprop ro.dalvik.vm.native.bridge
python3 kyobo-startup-fixed/compare_startup.py --serial "$ANDROID_SERIAL" --disposable-emulator \
  --original-component com.kyobo.ebook.common.b2c/com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias \
  --candidate-component kr.reader.lifecycle.audit/com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity \
  --candidate-process kr.reader.lifecycle.audit:ebook --output "$root/compare"
