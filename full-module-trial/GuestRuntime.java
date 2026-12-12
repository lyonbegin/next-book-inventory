package kr.reader.unified;
import android.app.*;
import android.content.*;
import android.content.pm.ApplicationInfo;
import android.content.res.*;
import android.os.*;
import android.util.Log;
import dalvik.system.DelegateLastClassLoader;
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
        if(!(info.packageName+":millie").equals(name)&&!(info.packageName+":willa").equals(name))return null;
        if(loader!=null)return loader;
        owner=name.substring(name.lastIndexOf(':')+1);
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
                    if(z.getEntry("resources.arsc")!=null)apks.add(part);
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
            // Use the Android standard delegate-last loader rather than an anonymous
            // PathClassLoader subclass. Guest classes retain priority; our bridge
            // remains available from the parent if a component needs it.
            loader=new DelegateLastClassLoader(String.join(":",paths),String.join(":",libs),
                    GuestRuntime.class.getClassLoader());
            Log.i("ReaderGuest",owner+" classloader "+loader.getClass().getName());
            Log.i("ReaderGuest",owner+" staged "+apks.size()+" tables");
            return loader;
        }catch(Exception e){throw new IllegalStateException("Cannot stage "+owner,e);}
    }
    static void prepareResources(){if(app!=null)Overlay.apply(app.getResources());}
    static synchronized void initializeWillaFirebase(ClassLoader cl){
        if(!"willa".equals(owner)||app==null)return;
        try {
            Resources resources=app.getResources();
            // Confirm SDK options are the existing guest configuration, not an
            // identically named host resource. Do not print configuration values.
            int id=resources.getIdentifier("google_app_id","string","kr.co.influential.youngkangapp");
            if(id==0){
                Log.e("ReaderGuest","WILLA_FIREBASE_CONFIG_MISSING_GUEST_RESOURCE");
                return;
            }
            String guestId=resources.getString(id);
            Class<?> options=Class.forName("com.google.firebase.FirebaseOptions",true,cl);
            Object defaultOptions=options.getMethod("fromResource",Context.class).invoke(null,app);
            if(defaultOptions==null){
                Log.e("ReaderGuest","WILLA_FIREBASE_CONFIG_MISSING_DEFAULT_OPTIONS");
                return;
            }
            Object defaultId=options.getMethod("getApplicationId").invoke(defaultOptions);
            if(guestId.isEmpty()||!guestId.equals(defaultId)){
                Log.e("ReaderGuest","WILLA_FIREBASE_CONFIG_MISMATCH");
                return;
            }
            Class<?> firebase=Class.forName("com.google.firebase.FirebaseApp",true,cl);
            Object result=firebase.getMethod("initializeApp",Context.class).invoke(null,app);
            Log.i("ReaderGuest",result==null?"WILLA_FIREBASE_INIT_NULL":"WILLA_FIREBASE_INIT_OK");
        }catch(ReflectiveOperationException|RuntimeException e){
            Log.e("ReaderGuest","WILLA_FIREBASE_INIT_FAILED "+e.getClass().getSimpleName());
        }
    }
    /** Public Android 11 resource extension, accessed only on supported versions.
     * Keep the common bridge compilable using API 29; never substitute host
     * resources for original guest IDs on Android 10. */
    private static final class Overlay {
        static Object overlay;
        static Class<?> loaderType,providerType;
        static final Set<Resources> seen=Collections.newSetFromMap(new WeakHashMap<Resources,Boolean>());
        static synchronized void apply(Resources resources){
            if(seen.contains(resources))return;
            if(Build.VERSION.SDK_INT<30){
                Log.e("ReaderGuest","ANDROID29_GUEST_RESOURCE_CONTEXT_UNAVAILABLE owner="+owner);
                throw new IllegalStateException("API 29 guest resource context is not implemented; refusing mismatched host resource IDs");
            }
            try {
                if(overlay==null){
                    loaderType=Class.forName("android.content.res.loader.ResourcesLoader");
                    providerType=Class.forName("android.content.res.loader.ResourcesProvider");
                    Object candidate=loaderType.getConstructor().newInstance();
                    java.lang.reflect.Method load=providerType.getMethod("loadFromApk",ParcelFileDescriptor.class);
                    java.lang.reflect.Method add=loaderType.getMethod("addProvider",providerType);
                    for(File f:apks)try(ParcelFileDescriptor fd=ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_READ_ONLY)){
                        Object provider=load.invoke(null,fd);
                        add.invoke(candidate,provider);
                    }
                    overlay=candidate;
                }
                Object array=java.lang.reflect.Array.newInstance(loaderType,1);
                java.lang.reflect.Array.set(array,0,overlay);
                Resources.class.getMethod("addLoaders",array.getClass()).invoke(resources,array);
                seen.add(resources);
                Log.i("ReaderGuest","PUBLIC_API30_RESOURCE_LOADER_ATTACHED owner="+owner);
            }catch(ReflectiveOperationException|IOException e){
                throw new IllegalStateException("Supported public resource loader failed for "+owner,e);
            }
        }
    }
    static void bind(Application a){
        app=a;
        WebViewDir.set(owner);
        a.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks(){
            public void onActivityPreCreated(Activity a,Bundle b){Overlay.apply(a.getResources());}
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

