#!/usr/bin/env bash
set -euo pipefail
root="$RUNNER_TEMP/tv-isolation-build"
src="$root/java/kr/hitel/isolation"
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
bt="$ANDROID_HOME/build-tools/35.0.0"
test -f "$sdk"
test -x "$bt/d8"
mkdir -p "$src" "$root/classes" "$root/dex"
base="$GITHUB_WORKSPACE/kyobo-reference/kyobo-isolation-qa/src/kr/hitel/isolation"
cp "$base/OwnedDexClassLoader.java" "$base/CapsuleRuntime.java" "$base/HubController.java" "$src/"
python3 - "$src" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1])
f=p/'CapsuleRuntime.java'
s=f.read_text()
old='if (!owner.equals("store") && !owner.equals("ebook"))'
assert old in s
f.write_text(s.replace(old,'if (!java.util.Arrays.asList("tradingview","kiwoom_s","kiwoom_global").contains(owner))'))
f=p/'HubController.java'
s=f.read_text()
a='        slots.put("store",new Slot("store", ModuleService.Store.class));\n        slots.put("ebook",new Slot("ebook", ModuleService.Ebook.class));'
assert a in s
s=s.replace(a,'        slots.put("tradingview",new Slot("tradingview", ModuleService.TradingView.class));\n        slots.put("kiwoom_s",new Slot("kiwoom_s", ModuleService.KiwoomS.class));\n        slots.put("kiwoom_global",new Slot("kiwoom_global", ModuleService.KiwoomGlobal.class));')
s=s.replace('startFixture(owner,"normal",15000)','startFixture(owner,"normal",180000)')
f.write_text(s)
PY
cat > "$src/ModuleService.java" <<'JAVA'
package kr.hitel.isolation;
import android.app.Service;
import android.content.Intent;
import android.os.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

public abstract class ModuleService extends Service {
    static final int INIT=1,STOP=2,KILL_FIXTURE=3,READY=101,ERROR=102,STOPPED=103;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private OwnedDexClassLoader loader;
    private String active="";
    private Future<?> task;
    private long epoch=0;
    abstract String owner();
    public static final class TradingView extends ModuleService {String owner(){return "tradingview";}}
    public static final class KiwoomS extends ModuleService {String owner(){return "kiwoom_s";}}
    public static final class KiwoomGlobal extends ModuleService {String owner(){return "kiwoom_global";}}
    private final Messenger endpoint=new Messenger(new Handler(Looper.getMainLooper()){
        @Override public void handleMessage(Message m){
            if(m.sendingUid!=android.os.Process.myUid()||m.replyTo==null)return;
            Bundle b=m.getData();String token=b.getString("token","");
            if(!owner().equals(b.getString("owner"))||token.isEmpty())return;
            Messenger reply=m.replyTo;
            if(m.what==INIT){
                if(!active.isEmpty()){respond(reply,ERROR,token,"busy",null);return;}
                active=token;long gen=++epoch;
                task=worker.submit(()->{
                    try{
                        Bundle result=new Bundle();
                        OwnedDexClassLoader prepared=prepare(result);
                        main.post(()->{if(gen==epoch&&token.equals(active)){loader=prepared;respond(reply,READY,token,null,result);}});
                    }catch(Exception|LinkageError e){
                        main.post(()->{if(gen==epoch&&token.equals(active))respond(reply,ERROR,token,e.toString(),null);});
                    }
                });
            }else if(m.what==STOP&&token.equals(active)){
                release();respond(reply,STOPPED,token,null,null);
            }
        }
    });
    @Override public IBinder onBind(Intent i){return endpoint.getBinder();}
    @Override public boolean onUnbind(Intent i){release();return false;}
    @Override public void onDestroy(){release();worker.shutdownNow();super.onDestroy();}
    private void release(){++epoch;active="";loader=null;if(task!=null)task.cancel(true);task=null;}
    private void respond(Messenger r,int what,String token,String err,Bundle data){
        Bundle b=data==null?new Bundle():new Bundle(data);
        b.putString("owner",owner());b.putString("token",token);b.putInt("pid",android.os.Process.myPid());
        if(err!=null)b.putString("error",err);
        Message m=Message.obtain(null,what);m.setData(b);
        try{r.send(m);}catch(RemoteException e){release();}
    }
    private List<String> lines(String name)throws IOException{
        List<String> a=new ArrayList<>();
        try(BufferedReader r=new BufferedReader(new InputStreamReader(getAssets().open(owner()+"/"+name),"UTF-8"))){
            String s;while((s=r.readLine())!=null)if(!s.isEmpty())a.add(s);
        }return a;
    }
    private OwnedDexClassLoader prepare(Bundle evidence)throws Exception{
        File dir=new File(getFilesDir(),"capsules/"+owner());
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("owner directory unavailable");
        File apk=new File(dir,"base.apk");
        if(!apk.exists()){
            File temp=new File(dir,"base.tmp");
            try(InputStream in=getAssets().open(owner()+"/base.apk");FileOutputStream out=new FileOutputStream(temp)){
                byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)out.write(b,0,n);
            }
            if(!temp.setReadOnly()||!temp.renameTo(apk))throw new IOException("read-only copy failed");
        }
        String hash=lines("base.sha256").get(0);
        Set<String> owned=new HashSet<>(lines("classes.txt"));
        List<String> probes=lines("probe.txt");
        OwnedDexClassLoader l=CapsuleRuntime.open(this,owner(),Collections.singletonList(new CapsuleRuntime.Part("base.apk",hash)),owned);
        // Never initialize, instantiate or invoke an original class in this base-only test.
        Class<?> c=Class.forName(probes.get(0),false,l);
        if(c.getClassLoader()!=l)throw new IllegalStateException("unexpected class loader");
        boolean denied=false;
        try{Class.forName(probes.get(1),false,l);}catch(ClassNotFoundException expected){denied=true;}
        if(!denied)throw new IllegalStateException("foreign class resolved");
        if(Class.forName("java.lang.String",false,l)!=String.class)throw new IllegalStateException("platform class mismatch");
        evidence.putString("value",owner());evidence.putString("probe",c.getName());
        evidence.putInt("classes",owned.size());evidence.putBoolean("original_initialized",false);
        return l;
    }
}
JAVA
cat > "$src/ProbeActivity.java" <<'JAVA'
package kr.hitel.isolation;
import android.app.Activity;
import android.os.*;
import android.util.Log;
import android.widget.TextView;
import java.util.*;

public final class ProbeActivity extends Activity {
    private final String[] owners={"tradingview","kiwoom_s","kiwoom_global"};
    private final Set<Integer> pids=new HashSet<>();
    private final Handler main=new Handler(Looper.getMainLooper());
    private HubController hub;private int index=0,passed=0,failed=0;
    private boolean done=false,stopping=false;
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        TextView t=new TextView(this);t.setText("Original APK class-loading QA only. No original application initialization.");setContentView(t);
        hub=new HubController(this,this::event);
        main.postDelayed(()->{if(!done){Log.e("TV_CAPSULE","BASE_PROBE_TIMEOUT");hub.close();done=true;}},720000);
        hub.start(owners[0]);
    }
    private void event(String owner,HubController.State state,Bundle evidence){
        if(done||stopping||index>=owners.length||!owners[index].equals(owner))return;
        if(state==HubController.State.READY){
            int pid=hub.pid(owner);
            if(pid<=0||pid==android.os.Process.myPid()||!pids.add(pid)){
                failed++;Log.e("TV_CAPSULE","OWNER_FAIL "+owner+" PID collision");
            }else{
                passed++;Log.i("TV_CAPSULE","OWNER_BASE_LOAD_PASS "+owner+" pid="+pid+" classes="+evidence.getInt("classes")+" probe="+evidence.getString("probe")+" original_initialized=false");
            }
            next();
        }else if(state==HubController.State.FAILED){
            failed++;Log.e("TV_CAPSULE","OWNER_FAIL "+owner+" "+evidence.getString("error","unknown"));next();
        }
    }
    private void next(){
        index++;
        if(index<owners.length){hub.start(owners[index]);return;}
        stopping=true;
        for(String owner:owners)hub.stop(owner);
        Log.i("TV_CAPSULE","BASE_PROBE_END passed="+passed+" failed="+failed+" original_ui=false original_initialized=false");
        done=true;
        main.postDelayed(()->hub.close(),5000);
    }
    @Override public void onDestroy(){main.removeCallbacksAndMessages(null);if(hub!=null)hub.close();super.onDestroy();}
}
JAVA
javac --release 8 -cp "$sdk" -d "$root/classes" "$src"/*.java
jar cf "$root/host.jar" -C "$root/classes" .
"$bt/d8" --lib "$sdk" --min-api 28 --output "$root/dex" "$root/host.jar"
cat > "$root/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.hitel.tradingviewkiwoom.isolationqa">
 <uses-sdk android:minSdkVersion="28" android:targetSdkVersion="34"/>
 <application android:label="Original capsule QA" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false">
  <activity android:name="kr.hitel.isolation.ProbeActivity" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity>
  <service android:name="kr.hitel.isolation.ModuleService$TradingView" android:process=":tradingview" android:exported="false"/>
  <service android:name="kr.hitel.isolation.ModuleService$KiwoomS" android:process=":kiwoom_s" android:exported="false"/>
  <service android:name="kr.hitel.isolation.ModuleService$KiwoomGlobal" android:process=":kiwoom_global" android:exported="false"/>
 </application>
</manifest>
XML
"$bt/aapt2" link -I "$sdk" --manifest "$root/AndroidManifest.xml" -A "$root/assets" -0 apk -o "$root/unsigned.apk"
(cd "$root/dex"; zip -q "$root/unsigned.apk" classes.dex)
"$bt/zipalign" -f 4 "$root/unsigned.apk" "$root/aligned.apk"
keytool -genkeypair -noprompt -keystore "$root/qa.jks" -storepass android -keypass android -alias qa -dname 'CN=Private Capsule QA' -keyalg RSA -keysize 2048 -validity 3650
"$bt/apksigner" sign --ks "$root/qa.jks" --ks-pass pass:android --out "$root/capsule-qa.apk" "$root/aligned.apk"
"$bt/apksigner" verify --verbose "$root/capsule-qa.apk"
python3 - "$root" <<'PY'
import hashlib,json,pathlib,sys,zipfile
r=pathlib.Path(sys.argv[1]);p=r/'capsule-qa.apk'
with zipfile.ZipFile(p) as z:
    for row in json.loads((r/'inventory.json').read_text())['modules']:
        with z.open('assets/'+row['owner']+'/base.apk') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']
with p.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
print('SIGNED_ORIGINAL_CAPSULE_QA_APK',json.dumps({'size_bytes':p.stat().st_size,'sha256':sha,'original_ui':False,'scope':'class load without initialization'}))
PY
