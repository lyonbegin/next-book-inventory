package kr.reader.unified;
import android.app.*;
import android.content.*;
import android.content.pm.ApplicationInfo;
import android.content.res.*;
import android.os.*;
import android.util.Log;

import java.io.*;
import java.util.*;
import java.util.zip.*;
import java.security.MessageDigest;

/** The module's Application and native linker run only in its own private process. */
public final class GuestRuntime {
    static final String WILLA="kr.co.influential.youngkangapp.scene.activity.splash.SplashActivity";
    static final String MAIN_W="kr.co.influential.youngkangapp.scene.activity.MainActivity";
    private static String owner;
    private static Application app;
    private static ClassLoader loader;
    private static ModuleFiles files;
    private static final List<File> apks=new ArrayList<>();
    static boolean active(){return owner!=null;}
    static String applicationName(){return "kr.co.influential.youngkangapp.WelaaaApplication";}
    static String resolve(String n){
        String prefix="kr.reader.unified.alias."+owner+".";
        return n.startsWith(prefix)?n.substring(prefix.length()):n;
    }
    private static File stage(ZipFile archive,ZipEntry entry,File dir,String leaf,String hash)throws Exception{
        if(entry==null)throw new IOException("Missing part "+leaf);
        byte[] buf=new byte[131072];
        if(hash==null){
            MessageDigest md=MessageDigest.getInstance("SHA-256");
            try(InputStream in=archive.getInputStream(entry)){
                int n;while((n=in.read(buf))!=-1)md.update(buf,0,n);
            }
            hash=String.format(Locale.ROOT,"%064x",new java.math.BigInteger(1,md.digest()));
        }
        return SharedParts.stageVerified(dir,leaf,entry.getSize(),hash,stream->{
            try(InputStream in=archive.getInputStream(entry)){
                int n;while((n=in.read(buf))!=-1)stream.write(buf,0,n);
            }
        });
    }
    static synchronized ClassLoader open(ApplicationInfo info){
        String name=Application.getProcessName();
        if(!(info.packageName+":willa").equals(name))return null;
        if(loader!=null)return loader;
        owner="willa";
        apks.clear();
        String root="assets/modules/"+owner+"/";
        try(ZipFile host=new ZipFile(info.sourceDir);
            BufferedReader reader=new BufferedReader(new InputStreamReader(host.getInputStream(host.getEntry(root+"parts.tsv")),"UTF-8"))){
            List<String> paths=new ArrayList<>(),libs=new ArrayList<>();
            String line;
            while((line=reader.readLine())!=null){
                String[] r=line.split("\t");
                if(r.length!=2||!r[0].matches("[A-Za-z0-9_.-]+\\.apk")||!r[1].matches("[a-f0-9]{64}"))throw new IOException("Invalid part");
                File dir=new File(info.dataDir,"no_backup/reader/"+owner+"/"+r[1]);
                File part=host.getEntry(root+r[0]+".idx")==null
                        ?stage(host,host.getEntry(root+r[0]),dir,r[0],r[1])
                        :SharedParts.stage(host,root+r[0],dir,r[0],r[1]);
                try(ZipFile z=new ZipFile(part)){
                    if(z.getEntry("classes.dex")!=null)paths.add(part.getAbsolutePath());
                    apks.add(part);
                    File lib=new File(dir,"lib");
                    Enumeration<? extends ZipEntry> entries=z.entries();
                    while(entries.hasMoreElements()){
                        ZipEntry e=entries.nextElement();
                        if(e.getName().matches("lib/arm64-v8a/[A-Za-z0-9_.+-]+\\.so")){
                            stage(z,e,lib,new File(e.getName()).getName(),null);
                        }
                    }
                    if(lib.isDirectory())libs.add(lib.getAbsolutePath());
                }
            }
            if(paths.isEmpty()||libs.isEmpty())throw new IOException("Missing module code or libraries");
            File cache=new File(info.dataDir,"code_cache/modules/"+owner);
            if(!cache.mkdirs()&&!cache.isDirectory())throw new IOException("Missing module cache");
            loader=new ModuleLoader(String.join(":",paths),cache.getAbsolutePath(),String.join(":",libs));
            files=ModuleFiles.stagedGuest(owner,apks,new File(libs.get(0)),loader);
            Log.i("ReaderGuest",owner+" classloader "+loader.getClass().getName());
            Log.i("ReaderGuest",owner+" staged "+apks.size()+" parts");
            return loader;
        }catch(Exception e){throw new IllegalStateException("Cannot stage "+owner,e);}
    }
    private static ModuleContext moduleContext;
    static ClassLoader guestLoader(){if(loader==null)throw new IllegalStateException("Guest classloader not ready");return loader;}
    static synchronized ModuleContext newContext(Context base){
        if(moduleContext==null){
            ModuleResources resources=GuestTrace.call("GuestPool.create","owner="+owner+" base="+GuestTrace.type(base),()->GuestPool.create(base,files));
            moduleContext=GuestTrace.call("ModuleContext.new","owner="+owner+" theme=0x"+Integer.toHexString(resources.defaultThemeId),
                ()->new ModuleContext(base,files,resources,resources.defaultThemeId));
            Log.i("ReaderGuest","STORE_MODULE_CONTEXT "+owner+" "+moduleContext.getClass().getName());
        }
        return moduleContext;
    }
    static void prepareResources(){
        if(app==null||moduleContext==null||app.getResources()!=moduleContext.getResources())
            throw new IllegalStateException("Guest application resource context not ready");
        Log.i("ReaderGuest","GUEST_PROVIDER_CONTEXT_READY "+owner);
    }
    private static void checkActivityContext(Activity activity){
        // Android attaches Activity contexts itself. Do not silently let a
        // mismatched host resource namespace masquerade as the guest UI.
        Context context=moduleContext;
        if(context==null)throw new IllegalStateException("Missing application context");
        Resources expected=context.getResources(), actual=activity.getResources();
        String resourcePackage=activity.getPackageName();
        String probe=GuestPool.probe(owner);
        int expectedId=GuestPool.id(owner);
        if(expected.getIdentifier(probe,"string",resourcePackage)!=expectedId)
            throw new IllegalStateException("Invalid unified module probe");
        int actualId=actual.getIdentifier(probe,"string",resourcePackage);
        if(expectedId==0||actualId!=expectedId){
            Log.e("ReaderGuest","GUEST_ACTIVITY_RESOURCE_MISMATCH "+owner+" expected="+Integer.toHexString(expectedId)+" actual="+Integer.toHexString(actualId));
            throw new IllegalStateException("Guest activity resource namespace does not match its unified table");
        }
        Log.i("ReaderGuest","GUEST_ACTIVITY_RESOURCE_CONTEXT_VERIFIED "+owner);
    }
    private static boolean callbacksInstalled;
    static void bind(Application a){
        if(callbacksInstalled)return;
        callbacksInstalled=true;
        app=a;
        WebViewDir.set(owner);
        a.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks(){
            public void onActivityPreCreated(Activity a,Bundle b){checkActivityContext(a);}
            public void onActivityCreated(Activity a,Bundle b){}
            public void onActivityStarted(Activity a){}
            public void onActivityPaused(Activity a){}
            public void onActivityStopped(Activity a){}
            public void onActivitySaveInstanceState(Activity a,Bundle b){}
            public void onActivityDestroyed(Activity a){}
            public void onActivityResumed(Activity a){
                Log.i("ReaderGuest",owner+" resumed "+a.getClass().getName());
                a.getWindow().getDecorView().post(()->{if(!a.isFinishing()&&!a.isDestroyed())FloatingSwitchMenu.attach(a);});
            }
        });
    }
    static final class WebViewDir {
        static void set(String name){android.webkit.WebView.setDataDirectorySuffix("reader_"+name);}
    }
}

