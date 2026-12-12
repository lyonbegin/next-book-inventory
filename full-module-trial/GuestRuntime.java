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
    static final String MILLIE="kr.co.millie.millieshelf.kotlin.ui.intro.IntroActivity";
    static final String WILLA="kr.co.influential.youngkangapp.scene.activity.splash.SplashActivity";
    static final String MAIN_M="kr.co.millie.millieshelf.kotlin.ui.MainTabActivity";
    static final String MAIN_W="kr.co.influential.youngkangapp.scene.activity.MainActivity";
    private static String owner;
    private static Application app;
    private static ClassLoader loader;
    static boolean frameworkApplication(){return "millie".equals(owner);}
    private static ModuleFiles files;
    private static final List<File> apks=new ArrayList<>();
    static boolean active(){return owner!=null;}
    static boolean guestEntry(String n){return MILLIE.equals(n)||WILLA.equals(n);}
    static boolean current(String n){return MILLIE.equals(n)&&"millie".equals(owner)||WILLA.equals(n)&&"willa".equals(owner);}
    static String destination(Activity a,String n){
        if(!guestEntry(n))return n;
        String main=MILLIE.equals(n)?MAIN_M:MAIN_W;
        ActivityManager am=(ActivityManager)a.getSystemService(Context.ACTIVITY_SERVICE);
        // A stale recent task is not evidence that the guest Application exists.
        // Only use warm navigation when its own process is actually running.
        String process=a.getPackageName()+(MILLIE.equals(n)?":millie":":willa");
        boolean running=false;
        List<ActivityManager.RunningAppProcessInfo> processes=am.getRunningAppProcesses();
        if(processes!=null)for(ActivityManager.RunningAppProcessInfo p:processes){
            if(process.equals(p.processName)&&p.pid>0){running=true;break;}
        }
        if(!running){
            Log.i("ReaderGuest","COLD_ENTRY "+process+" "+n);
            return n;
        }
        for(ActivityManager.AppTask task:am.getAppTasks()){
            ActivityManager.RecentTaskInfo info=task.getTaskInfo();
            if((info.topActivity!=null&&main.equals(info.topActivity.getClassName()))
                ||(info.baseActivity!=null&&main.equals(info.baseActivity.getClassName()))){
                Log.i("ReaderGuest","WARM_ENTRY "+process+" "+main);
                return main;
            }
        }
        return n;
    }
    static String applicationName(){return "millie".equals(owner)?"android.support.v4.soft.ApplicationMain":"kr.co.influential.youngkangapp.WelaaaApplication";}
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
        boolean phoenix=(info.packageName+":phoenix").equals(name);
        if(!phoenix&&!(info.packageName+":millie").equals(name)&&!(info.packageName+":willa").equals(name))return null;
        if(loader!=null)return loader;
        owner=phoenix?"millie":name.substring(name.lastIndexOf(':')+1);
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
                    if("millie".equals(owner))continue;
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
            if("millie".equals(owner)){
                if(paths.isEmpty())throw new IOException("Missing Millie code");
                long id=GuestTrace.begin("ModuleFiles.loadInstalled","owner="+owner+" parts="+apks.size()+" "+GuestTrace.applicationInfo(info));
                try{
                    files=ModuleFiles.loadInstalled(info,owner,apks,new File(info.dataDir,"code_cache"));
                    GuestTrace.end(id,"ModuleFiles.loadInstalled",files);
                }catch(Exception|Error e){GuestTrace.fail(id,"ModuleFiles.loadInstalled",e);throw e;}
                loader=files.loader;
                Log.i("ReaderGuest","MILLIE_PLATFORM_LOADER_READY parts="+apks.size());
                return loader;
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
        if(frameworkApplication())throw new IllegalStateException("No nested Millie context");
        if(moduleContext==null){
            ModuleResources resources=GuestTrace.call("GuestPool.create","owner="+owner+" base="+GuestTrace.type(base),()->GuestPool.create(base,files));
            moduleContext=GuestTrace.call("ModuleContext.new","owner="+owner+" theme=0x"+Integer.toHexString(resources.defaultThemeId),
                ()->new ModuleContext(base,files,resources,resources.defaultThemeId));
            Log.i("ReaderGuest","STORE_MODULE_CONTEXT "+owner+" "+moduleContext.getClass().getName());
        }
        return moduleContext;
    }
    static void prepareResources(){
        if(frameworkApplication()){
            if(app==null||app.getBaseContext()==null)throw new IllegalStateException("Missing Android application context");
            attachFrameworkCallbacks();
            Log.i("ReaderGuest","MILLIE_ANDROID_ATTACHED base="+app.getBaseContext().getClass().getName());
            return;
        }
        if(app==null||moduleContext==null||app.getResources()!=moduleContext.getResources())
            throw new IllegalStateException("Guest application resource context not ready");
        Log.i("ReaderGuest","GUEST_PROVIDER_CONTEXT_READY "+owner);
    }
    private static void checkActivityContext(Activity activity){
        // Android attaches Activity contexts itself. Do not silently let a
        // mismatched host resource namespace masquerade as the guest UI.
        Context context=frameworkApplication()?app:moduleContext;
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
    static void registerFrameworkApplication(Application application){
        app=application;
    }
    static synchronized void attachFrameworkCallbacks(){
        if(!frameworkApplication()||callbacksInstalled||app==null||app.getBaseContext()==null)return;
        Log.i("ReaderGuest","MILLIE_FRAMEWORK_CONTEXT "+app.getBaseContext().getClass().getName());
        bind(app);
    }
    private static boolean callbacksInstalled;
    static void bind(Application a){
        if(callbacksInstalled)return;
        callbacksInstalled=true;
        app=a;
        WebViewDir.set(Application.getProcessName().endsWith(":phoenix")?"millie_phoenix":owner);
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

