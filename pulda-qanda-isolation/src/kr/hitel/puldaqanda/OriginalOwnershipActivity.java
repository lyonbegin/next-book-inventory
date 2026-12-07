package kr.hitel.puldaqanda;

import android.app.Activity;
import android.app.Application;
import android.app.Service;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.os.Process;
import android.os.RemoteException;
import android.util.Log;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Real original-byte loading QA, not a replacement UI or original Activity virtualization. */
public final class OriginalOwnershipActivity extends Activity {
    private static final String TAG="PQ_ORIGINAL_QA";
    private static final String SHARED="androidx.appcompat.widget.ContentFrameLayout";
    private static final String PULDA_ONLY="io.flutter.BuildConfig";
    private static final String QANDA_ONLY="com.mathpresso.ads.BuildConfig";
    private final Handler main=new Handler(Looper.getMainLooper());
    private int generation=0, puldaPid=0;
    private ServiceConnection connection;
    private boolean bound=false, finished=false;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        Log.i(TAG,"ORIGINAL_OWNER_HUB_START pid="+Process.myPid());
        begin("pulda",Pulda.class);
    }
    private void fail(String reason){
        if(finished)return;
        finished=true;
        Log.e(TAG,"ORIGINAL_OWNER_SUITE_FAIL "+reason);
        detach();
    }
    private void detach(){
        if(bound){try{unbindService(connection);}catch(Exception ignored){} bound=false;}
        connection=null;
    }
    private void begin(final String owner,Class<? extends Service> target){
        if(finished)return;
        final int token=++generation;
        final Messenger reply=new Messenger(new Handler(Looper.getMainLooper(),m->{
            if(finished||token!=generation)return true;
            Bundle b=m.getData();
            if(b.getInt("token")!=token||!owner.equals(b.getString("owner"))){fail("wrong owner or token");return true;}
            if(!b.getBoolean("ok")){fail(owner+" "+b.getString("error"));return true;}
            int pid=b.getInt("pid");
            if(pid<=0||pid==Process.myPid()){fail("process isolation");return true;}
            Log.i(TAG,"ORIGINAL_OWNER_PASS "+owner+" pid="+pid+" classes="+b.getInt("classes"));
            detach();
            if(owner.equals("pulda")){
                puldaPid=pid;
                begin("qanda",Qanda.class);
            }else{
                if(pid==puldaPid){fail("same module PID");return true;}
                finished=true;
                Log.i(TAG,"ORIGINAL_CLASS_ISOLATION_PASS original_ui=false original_initializers=false");
            }
            return true;
        }));
        connection=new ServiceConnection(){
            @Override public void onServiceConnected(ComponentName c,IBinder binder){
                if(finished||token!=generation)return;
                Message m=Message.obtain(null,1);m.arg1=token;m.replyTo=reply;
                try{new Messenger(binder).send(m);}catch(RemoteException e){fail("IPC "+e);}
            }
            @Override public void onServiceDisconnected(ComponentName c){if(token==generation)fail("module disconnected");}
        };
        bound=bindService(new Intent(this,target),connection,Context.BIND_AUTO_CREATE);
        if(!bound){fail("bind failure "+owner);return;}
        main.postDelayed(()->{if(!finished&&token==generation)fail("timeout "+owner);},180000);
    }
    @Override protected void onDestroy(){finished=true;detach();super.onDestroy();}

    public abstract static class OwnerService extends Service {
        private HandlerThread worker;
        private Messenger messenger;
        private final AtomicBoolean started=new AtomicBoolean();
        abstract String owner();
        @Override public void onCreate(){
            super.onCreate();
            worker=new HandlerThread("original-owner-probe");worker.start();
            messenger=new Messenger(new Handler(worker.getLooper(),m->{
                if(m.what!=1||m.replyTo==null)return true;
                final Bundle result=new Bundle();result.putString("owner",owner());result.putInt("token",m.arg1);result.putInt("pid",Process.myPid());
                try{
                    if(!started.compareAndSet(false,true))throw new IllegalStateException("duplicate request");
                    result.putInt("classes",probe());
                    result.putBoolean("ok",true);
                }catch(Throwable t){
                    Log.e(TAG,"ORIGINAL_OWNER_LOAD_ERROR "+owner(),t);
                    result.putBoolean("ok",false);result.putString("error",t.getClass().getName()+": "+t.getMessage());
                }
                try{Message reply=Message.obtain(null,2);reply.setData(result);m.replyTo.send(reply);}catch(RemoteException e){Log.e(TAG,"reply failed",e);}
                return true;
            }));
        }
        @Override public IBinder onBind(Intent i){return messenger.getBinder();}
        @Override public void onDestroy(){worker.quitSafely();super.onDestroy();}
        private List<String> lines(String path)throws IOException{
            ArrayList<String> result=new ArrayList<>();
            try(BufferedReader in=new BufferedReader(new InputStreamReader(getAssets().open(path),"UTF-8"))){
                String s;while((s=in.readLine())!=null)if(!s.isEmpty())result.add(s);
            }return result;
        }
        private String sha(File f)throws Exception{
            MessageDigest d=MessageDigest.getInstance("SHA-256");
            try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}
            StringBuilder s=new StringBuilder();for(byte v:d.digest())s.append(String.format(Locale.ROOT,"%02x",v&255));return s.toString();
        }
        private int probe()throws Exception{
            String owner=owner();
            if(!(getPackageName()+":"+owner).equals(Application.getProcessName()))throw new IllegalStateException("wrong process");
            Set<String> classes=new HashSet<>(lines(owner+"/classes.txt"));
            int expected=owner.equals("pulda")?8386:59242;
            if(classes.size()!=expected)throw new IllegalStateException("ownership count mismatch");
            File root=new File(getFilesDir(),"original-qa/"+owner).getCanonicalFile();
            if(!root.isDirectory()&&!root.mkdirs())throw new IOException("owner directory");
            ArrayList<String> paths=new ArrayList<>();
            for(String row:lines(owner+"/parts.txt")){
                String[] p=row.split(" ",2);
                if(p.length!=2||!p[0].matches("[A-Za-z0-9_.-]+\\.apk")||!p[1].matches("[0-9a-f]{64}"))throw new IOException("bad part record");
                File part=new File(root,p[0]).getCanonicalFile();
                if(!root.equals(part.getParentFile()))throw new IOException("invalid part");
                if(!part.isFile()||!sha(part).equals(p[1])){
                    if(part.exists()&&!part.delete())throw new IOException("cannot replace invalid part");
                    try(InputStream in=getAssets().open(owner+"/"+p[0]);FileOutputStream out=new FileOutputStream(part)){
                        // Android 14 requires dynamically loaded code files to be read-only.
                        if(!part.setReadOnly())throw new IOException("cannot mark read only");
                        byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)out.write(b,0,n);
                    }
                }
                if(!part.setReadOnly()||!sha(part).equals(p[1]))throw new IOException("part hash mismatch");
                paths.add(part.getAbsolutePath());
            }
            File cache=new File(getCodeCacheDir(),"original-qa/"+owner);
            if(!cache.isDirectory()&&!cache.mkdirs())throw new IOException("code cache");
            OwnedDexClassLoader loader=new OwnedDexClassLoader(String.join(File.pathSeparator,paths),cache.getAbsolutePath(),null,classes);
            String own=owner.equals("pulda")?PULDA_ONLY:QANDA_ONLY;
            String other=owner.equals("pulda")?QANDA_ONLY:PULDA_ONLY;
            for(String name:new String[]{SHARED,own}){
                Class<?> c=Class.forName(name,false,loader);
                if(c.getClassLoader()!=loader)throw new IllegalStateException("not loaded by owner: "+name);
                Log.i(TAG,"ORIGINAL_CLASS_LOADED owner="+owner+" name="+name+" initialized=false");
            }
            try{Class.forName(other,false,loader);throw new IllegalStateException("sibling accepted");}
            catch(ClassNotFoundException correct){Log.i(TAG,"SIBLING_REJECTED owner="+owner);}
            return classes.size();
        }
    }
    public static final class Pulda extends OwnerService{String owner(){return "pulda";}}
    public static final class Qanda extends OwnerService{String owner(){return "qanda";}}
}
