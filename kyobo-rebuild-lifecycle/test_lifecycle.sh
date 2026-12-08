#!/usr/bin/env bash
set -euo pipefail
repo=kyobo-rebuild-lifecycle
root="$RUNNER_TEMP/kyobo-rebuild-lifecycle"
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
  cat > "$root/src/LifecycleFactory.java" <<'JAVA'
package kr.reader.unified;
import android.app.*;
import android.content.Intent;
import android.util.Log;

/** Framework-declared Activity: actual Android attach/onCreate, not manual lifecycle callbacks. */
public final class LifecycleFactory extends AppComponentFactory {
    @Override public Activity instantiateActivity(ClassLoader cl,String name,Intent intent)
      throws InstantiationException,IllegalAccessException,ClassNotFoundException {
        String owner=LifecycleApplication.owner;
        if(owner==null||LifecycleApplication.original==null||LifecycleApplication.files==null)
            throw new InstantiationException("Owner Application unavailable");
        String expected=owner.equals("store")?"mok.android.ui.activity.intro.IntroActivity":"com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity";
        if(!expected.equals(name))throw new InstantiationException("Unexpected component "+name);
        Log.i("REBUILD_LIFECYCLE","ACTIVITY_FACTORY_BEGIN "+owner+" "+name);
        Activity result=super.instantiateActivity(LifecycleApplication.files.loader,name,intent);
        Log.i("REBUILD_LIFECYCLE","ACTIVITY_FACTORY_PASS "+owner+" "+result.getClass().getName());
        return result;
    }
}
JAVA
  cat > "$root/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="kr.reader.lifecycle.audit">
 <uses-sdk android:minSdkVersion="30" android:targetSdkVersion="34"/>
 <application android:name="kr.reader.unified.LifecycleApplication" android:appComponentFactory="kr.reader.unified.LifecycleFactory" android:label="Private lifecycle audit" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false" android:debuggable="false">
  <activity android:name="mok.android.ui.activity.intro.IntroActivity" android:process=":store" android:exported="true"/>
  <activity android:name="com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity" android:process=":ebook" android:exported="true"/>
 </application>
</manifest>
XML
  javac --release 8 -cp "$sdk" -d "$root/classes" "$root/src/"*.java
  jar cf "$root/host.jar" -C "$root/classes" .
  "$bt/d8" --lib "$sdk" --min-api 30 --output "$root/dex" "$root/host.jar"
  "$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -o "$root/unsigned.apk"
  ROOT="$root" python3 - <<'PY'
import os,pathlib,zipfile
r=pathlib.Path(os.environ['ROOT'])
with zipfile.ZipFile(r/'unsigned.apk','a') as z:
    for p in (r/'dex').glob('*.dex'):z.write(p,p.name,compress_type=zipfile.ZIP_DEFLATED)
    for p in (r/'assets').rglob('*'):
        if p.is_file():z.write(p,'assets/'+p.relative_to(r/'assets').as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix=='.apk' else zipfile.ZIP_DEFLATED)
PY
  "$bt/zipalign" -f 4 "$root/unsigned.apk" "$root/aligned.apk"
  keytool -genkeypair -noprompt -keystore "$root/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Private Lifecycle Audit' -keyalg RSA -keysize 2048 -validity 1
  "$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/candidate.apk" "$root/aligned.apk"
  "$bt/apksigner" verify "$root/candidate.apk"
  echo REBUILD_COMPILE_PASS "$(stat -c %s "$root/candidate.apk")"
  exit 0
fi
test -s "$root/candidate.apk"
adb shell svc wifi disable
adb shell svc data disable
adb install --no-incremental "$root/candidate.apk"
echo REBUILD_INSTALL_PASS
adb shell getprop ro.product.cpu.abilist
failed=0
for owner in store ebook; do
  case "$owner" in
    store) entry=mok.android.ui.activity.intro.IntroActivity;;
    ebook) entry=com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity;;
  esac
  adb shell am force-stop "$pkg"
  adb logcat -b all -c
  echo LIFECYCLE_TEST_BEGIN "$owner"
  timeout 60 adb shell am start -W -n "$pkg/$entry" > "$root/$owner-start.log" 2>&1 || true
  cat "$root/$owner-start.log"
  for i in $(seq 1 15); do
    adb logcat -d -b all -s REBUILD_LIFECYCLE:I AndroidRuntime:E libc:F DEBUG:F > "$root/$owner.log"
    if grep -Eq "FAIL $owner stage=|ACTIVITY_RESUMED $owner|FATAL EXCEPTION|Fatal signal" "$root/$owner.log"; then break; fi
    sleep 2
  done
  cat "$root/$owner.log"
  adb shell dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' || true
  if grep -q "ACTIVITY_RESUMED $owner" "$root/$owner.log" && ! grep -Eq "FAIL $owner stage=|FATAL EXCEPTION|Fatal signal" "$root/$owner.log"; then
    echo LIFECYCLE_RESUMED "$owner"
  else
    echo LIFECYCLE_NOT_RESUMED "$owner"
    failed=1
  fi
done
echo REBUILD_LIFECYCLE_RESULT "$failed"
exit "$failed"
