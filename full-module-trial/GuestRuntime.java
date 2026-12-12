package kr.reader.unified;
import android.app.*;
import android.content.*;
import android.content.pm.ApplicationInfo;
import android.content.res.*;
import android.content.res.loader.*;
import android.os.*;
import android.util.Log;
import dalvik.system.PathClassLoader;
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
        for(ActivityManager.AppTask task:am.getAppTasks()){
            ActivityManager.RecentTaskInfo info=task.getTaskInfo();
            if(info.topActivity!=null&&main.equals(info.topActivity.getClassName()))return main;
        }
        return n;
    }
    static String applicationName(){return "millie".equals(owner)?"kr.reader.adapter.MillieApplication":"kr.co.influential.youngkangapp.WelaaaApplication";}
    static String resolve(String n){
        String prefix="kr.reader.unified.alias."+owner+".";
        return n.startsWith(prefix)?n.substring(prefix.length()):n;
    }
    private static File stage(ZipFile archive,ZipEntry entry,File dir,String leaf,String hash)throws Exception{
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Module directory");
        File out=new File(dir,leaf);
        MessageDigest md=MessageDigest.getInstance("SHA-256");
        byte[] buf=new byte[131072];
        if(!out.exists()){
            File tmp=File.createTempFile("part-",".tmp",dir);
            try {
                try(InputStream in=archive.getInputStream(entry); FileOutputStream stream=new FileOutputStream(tmp)){
                    if(!tmp.setReadOnly())throw new IOException("Read-only code required");
                    int n;while((n=in.read(buf))!=-1)stream.write(buf,0,n);
                    stream.getFD().sync();
                }
                if(!tmp.renameTo(out))throw new IOException("Staging failed");
            }finally{tmp.delete();}
        }
        if(out.length()!=entry.getSize())throw new IOException("Part length "+leaf);
        if(hash==null){
            try(InputStream in=archive.getInputStream(entry)){int n;while((n=in.read(buf))!=-1)md.update(buf,0,n);}
            hash=String.format(Locale.ROOT,"%064x",new java.math.BigInteger(1,md.digest()));
        }
        {
            try(InputStream in=new FileInputStream(out)){int n;while((n=in.read(buf))!=-1)md.update(buf,0,n);}
            if(!String.format(Locale.ROOT,"%064x",new java.math.BigInteger(1,md.digest())).equals(hash))
                throw new IOException("Part digest "+leaf);
        }
        return out;
    }
    static synchronized ClassLoader open(ApplicationInfo info){
        String name=Application.getProcessName();
        if(!(info.packageName+":millie").equals(name)&&!(info.packageName+":willa").equals(name))return null;
        if(loader!=null)return loader;
        owner=name.substring(name.lastIndexOf(':')+1);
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
            // The adapter shares the guest class loader. Never load a guest superclass
            // through the host loader. Use the content hash for safe in-place upgrades.
            ZipEntry entry=host.getEntry("assets/reader-bootstrap/"+owner+".dex");
            if(entry==null||entry.getSize()<=0||entry.getSize()>1048576)
                throw new IOException("Missing or invalid reader adapter");
            MessageDigest md=MessageDigest.getInstance("SHA-256");
            try(InputStream stream=host.getInputStream(entry)){
                byte[] bytes=new byte[8192];
                int n;while((n=stream.read(bytes))!=-1)md.update(bytes,0,n);
            }
            String hash=String.format(Locale.ROOT,"%064x",new java.math.BigInteger(1,md.digest()));
            File dir=new File(info.dataDir,"no_backup/reader/"+owner+"/"+hash);
            paths.add(stage(host,entry,dir,"bootstrap.dex",hash).getAbsolutePath());
            loader=new PathClassLoader(String.join(":",paths),String.join(":",libs),Object.class.getClassLoader()){
                protected Class<?> loadClass(String n,boolean resolve)throws ClassNotFoundException{
                    if(n.startsWith("kr.reader.unified."))return GuestRuntime.class.getClassLoader().loadClass(n);
                    return super.loadClass(n,resolve);
                }
            };
            Log.i("ReaderGuest",owner+" staged "+apks.size()+" tables");
            return loader;
        }catch(Exception e){throw new IllegalStateException("Cannot stage "+owner,e);}
    }
    public static void beforeMillieAttach(Context base){
        if(!"millie".equals(owner))throw new IllegalStateException("Wrong reader process");
        Overlay.apply(base.getResources());
        // Read an ordinary stylesheet through the actual base Context, before
        // the original application begins its own initialization.
        try(InputStream in=base.getAssets().open("blitz.css")){
            Log.i("ReaderGuest","MILLIE_BASE_ASSETS readable="+(in.read()!=-1));
        }catch(IOException ex){
            Log.e("ReaderGuest","MILLIE_BASE_ASSETS unreadable",ex);
        }
    }
    static String providerName(String n){
        if("willa".equals(owner) &&
           "kr.reader.unified.alias.willa.androidx.startup.InitializationProvider".equals(n))
            return "kr.reader.adapter.WillaStartupProvider";
        return resolve(n);
    }
    static void prepareResources(){if(app!=null)Overlay.apply(app.getResources());}
    private static final class Overlay {
        static ResourcesLoader overlay;
        static final Set<Resources> seen=Collections.newSetFromMap(new WeakHashMap<Resources,Boolean>());
        static synchronized void apply(Resources resources){
            if(seen.contains(resources))return;
            if(overlay==null){
                overlay=new ResourcesLoader();
                for(File f:apks)try(ParcelFileDescriptor fd=ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_READ_ONLY)){
                    overlay.addProvider(ResourcesProvider.loadFromApk(fd));
                }catch(IOException e){throw new IllegalStateException(e);}
            }
            resources.addLoaders(overlay);
            Log.i("ReaderGuest",owner+" resources attached "+apks.size());
            seen.add(resources);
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
                Log.i("ReaderGuest",owner+" resumed "+a.getClass().getName()+" task="+a.getTaskId());
                a.getWindow().getDecorView().post(()->{if(!a.isFinishing()&&!a.isDestroyed())FloatingSwitchMenu.attach(a);});
            }
        });
    }
    static final class WebViewDir {
        static void set(String name){android.webkit.WebView.setDataDirectorySuffix("reader_"+name);}
    }
}
