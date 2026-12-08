package kr.hitel.isolation;

import android.app.Service;
import android.content.Intent;
import android.os.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;

/** Fixture adapter hosted by an owner-specific process, never the hub process. */
public abstract class ModuleService extends Service {
    static final int INIT=1, STOP=2, KILL_FIXTURE=3, READY=101, ERROR=102, STOPPED=103;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private OwnedDexClassLoader loader;
    private String active="";
    private long generation;
    private Future<?> task;
    abstract String owner();
    public static final class Store extends ModuleService { String owner(){return "store";} }
    public static final class Ebook extends ModuleService { String owner(){return "ebook";} }
    private final Messenger endpoint=new Messenger(new Handler(Looper.getMainLooper()) {
        @Override public void handleMessage(Message m) {
            if(m.sendingUid!=android.os.Process.myUid() || m.replyTo==null) return;
            Bundle b=m.getData(); String token=b.getString("token","");
            if(!owner().equals(b.getString("owner")) || token.isEmpty()) return;
            Messenger reply=m.replyTo;
            if(m.what==INIT) {
                if(!active.isEmpty()) { respond(reply,ERROR,token,"busy",null); return; }
                active=token; long epoch=++generation; String mode=b.getString("mode","normal");
                if(mode.equals("timeout")) return; // Explicit no-response fixture, tests hub deadline.
                task=worker.submit(()->{
                    try {
                        Bundle result=new Bundle();
                        OwnedDexClassLoader prepared=mode.equals("original")?new OriginalOwnerProbe(ModuleService.this).probe(owner(),result):prepare(mode);
                        result.putString("value",owner());
                        result.putString("process",android.app.Application.getProcessName());
                        main.post(()->{
                            if(epoch!=generation || !token.equals(active)) return;
                            loader=prepared;
                            if(mode.equals("stale")) respond(reply,READY,"old-request",null,result);
                            respond(reply,READY,token,null,result);
                        });
                    } catch(Exception | LinkageError e) {
                        android.util.Log.e("ORIGINAL_OWNER","OWNER_FAIL "+owner()+" mode="+mode,e);
                        main.post(()->{ if(epoch==generation && token.equals(active)) respond(reply,ERROR,token,e.toString(),null); });
                    }
                });
            } else if(token.equals(active) && m.what==STOP) {
                release(); respond(reply,STOPPED,token,null,null);
            } else if(token.equals(active) && m.what==KILL_FIXTURE) {
                android.os.Process.killProcess(android.os.Process.myPid());
            }
        }
    });
    @Override public IBinder onBind(Intent i) { return endpoint.getBinder(); }
    @Override public boolean onUnbind(Intent i) { release(); return false; }
    @Override public void onDestroy() { release(); worker.shutdownNow(); super.onDestroy(); }
    private void release() {
        ++generation; active=""; loader=null; if(task!=null) task.cancel(true); task=null;
        // Drops references only: does not guarantee immediate class unloading/heap reclamation.
    }
    private void respond(Messenger reply,int what,String token,String error,Bundle result) {
        Bundle b=result==null?new Bundle():new Bundle(result);
        b.putString("owner",owner()); b.putString("token",token); b.putInt("pid",android.os.Process.myPid());
        if(error!=null)b.putString("error",error);
        Message m=Message.obtain(null,what); m.setData(b);
        try { reply.send(m); } catch(RemoteException e) { release(); }
    }
    private OwnedDexClassLoader prepare(String mode) throws Exception {
        File dir=new File(getFilesDir(),"capsules/"+owner());
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("capsule directory");
        String expected;
        try(InputStream in=getAssets().open(owner()+".sha256")) {
            ByteArrayOutputStream out=new ByteArrayOutputStream(); byte[] b=new byte[256]; int n;
            while((n=in.read(b))!=-1)out.write(b,0,n); expected=out.toString("UTF-8").trim();
        }
        File apk=new File(dir,"base.apk");
        if(!apk.exists()) {
            try(InputStream in=getAssets().open(owner()+".apk"); FileOutputStream out=new FileOutputStream(apk)) {
                byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);
            }
        }
        if(!hash(apk).equals(expected))throw new IOException("fixture hash mismatch");
        String pin=mode.equals("bad_hash")?String.join("",Collections.nCopies(64,"0")):expected;
        Set<String> names=new HashSet<>(Arrays.asList("fixture.Shared","fixture.Dependency","fixture."+(owner().equals("store")?"StoreOnly":"EbookOnly")));
        OwnedDexClassLoader l=CapsuleRuntime.open(this,owner(),Collections.singletonList(new CapsuleRuntime.Part("base.apk",pin)),names);
        Class<?> cls=Class.forName("fixture.Shared",true,l);
        String result=(String)cls.getMethod("value").invoke(null);
        if(!owner().equals(result)||cls.getClassLoader()!=l)throw new IllegalStateException("owner mismatch");
        boolean blocked=false;
        try { Class.forName("fixture."+(owner().equals("store")?"EbookOnly":"StoreOnly"),false,l); }
        catch(ClassNotFoundException expectedMissing){blocked=true;}
        if(!blocked)throw new IllegalStateException("sibling leakage");
        if(Class.forName("java.lang.String",false,l)!=String.class)throw new IllegalStateException("boot mismatch");
        if(!hash(apk).equals(expected))throw new IOException("fixture bytes changed");
        return l;
    }
    private static String hash(File f)throws Exception {
        MessageDigest d=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(f)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}
        StringBuilder s=new StringBuilder();for(byte b:d.digest())s.append(String.format("%02x",b&255));return s.toString();
    }
}
