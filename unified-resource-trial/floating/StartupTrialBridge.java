package kr.reader.unified;

import android.app.*;
import android.content.*;
import android.content.res.Resources;
import android.os.Bundle;
import android.util.Log;

/** Keeps the installed eBook environment intact and hosts only the relocated store. */
public final class StartupTrialBridge {
    private static final String TAG="EBOOK_HOST_TRIAL";
    private static ModuleFiles files;
    private static ModuleResources resources;
    private static Application store;
    private static boolean complete;
    private static int hostTheme;
    private static String hostPackage;
    private StartupTrialBridge() {}

    static Application attachModule(ClassLoader loader,String name,ModuleContext context)
            throws InstantiationException,IllegalAccessException,ClassNotFoundException {
        ModuleContext.Observer observer=context.observer();
        Instrumentation inst=observer==null?new Instrumentation():
            observer.call("Instrumentation.new","args=()",Instrumentation::new);
        String fn="Instrumentation.newApplication";
        long id=observer==null?0:observer.begin(fn,"loader="+loader.getClass().getName()
            +" class="+name+" context="+context.getClass().getName());
        final Application application;
        try{
            application=inst.newApplication(loader,name,context);
        }catch(InstantiationException|IllegalAccessException|ClassNotFoundException|RuntimeException|Error e){
            if(observer!=null)observer.fail(id,fn,e);
            throw e;
        }
        if(observer!=null)observer.end(id,fn,application);
        if(observer==null)context.bindApplication(application);
        else observer.call("ModuleContext.bindApplication","app="+application.getClass().getName(),()->{
            context.bindApplication(application);return null;
        });
        return application;
    }
    static void createModule(Application application){
        new Instrumentation().callApplicationOnCreate(application);
    }

    public static synchronized void beforeEbookAttach(Application ebook,Context base) {
        if(files!=null)return;
        String stage="stage";
        try {
            hostTheme=base.getApplicationInfo().theme;
            hostPackage=base.getPackageName();
            files=ModuleFiles.stage(base,"store");
            resources=new ModuleResources(base,files);
            int resourceProbe=storeResourceIdentifier(resources.resources,"callgate_usim_not_exist","string",hostPackage);
            if(resourceProbe!=StorePoolMetadata.PROBE)throw new IllegalStateException("Store string namespace probe failed: "+Integer.toHexString(resourceProbe));
            resources.resources.getString(resourceProbe);
            Log.i(TAG,"STORE_RESOURCE_NAMESPACE_PROBE_PASS id="+Integer.toHexString(resourceProbe));
            ModuleContext context=new ModuleContext(base,files,resources,resources.defaultThemeId);
            stage="store-attachBaseContext";
            Log.i(TAG,"STORE_ATTACH_BEGIN");
            store=attachModule(files.loader,"testmungo.mok.android.common.MainApplication",context);
            Log.i(TAG,"STORE_ATTACH_RETURN");
            Log.i(TAG,"EBOOK_ATTACH_BEGIN");
        } catch(Exception|LinkageError e) {
            Log.e(TAG,"INIT_FAILED stage="+stage,e);
            throw new IllegalStateException("Store preparation failed at "+stage,e);
        }
    }

    public static synchronized void beforeEbookOnCreate(Application ebook) {
        if(complete)return;
        requireStoreProviderLoader();
        try {
            Log.i(TAG,"EBOOK_ATTACH_RETURN");
            Log.i(TAG,"STORE_ONCREATE_BEGIN");
            createModule(store);
            Log.i(TAG,"STORE_ONCREATE_RETURN");
            Log.i(TAG,"EBOOK_ONCREATE_BEGIN");
        } catch(Exception|LinkageError e) {
            Log.e(TAG,"INIT_FAILED stage=store-onCreate",e);
            throw new IllegalStateException("Store onCreate failed",e);
        }
    }

    public static synchronized void afterEbookOnCreate(final Application ebook) {
        if(complete)return;
        complete=true;
        Log.i(TAG,"EBOOK_ONCREATE_RETURN");
        FourStartupGate.begin(ebook);
        ebook.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
            public void onActivityCreated(Activity a,Bundle b){Log.i(TAG,"ACTIVITY_CREATED "+a.getClass().getName());}
            public void onActivityStarted(Activity a){}
            public void onActivityResumed(final Activity a){
                Log.i(TAG,"ACTIVITY_RESUMED "+a.getClass().getName());
                // The sole launcher already opens Store. Never redirect an explicit eBook switch.
                a.getWindow().getDecorView().post(new Runnable(){public void run(){
                    if(!a.isFinishing() && !a.isDestroyed()) FloatingSwitchMenu.attach(a);
                }});
            }
            public void onActivityPaused(Activity a){}
            public void onActivityStopped(Activity a){}
            public void onActivitySaveInstanceState(Activity a,Bundle b){}
            public void onActivityDestroyed(Activity a){}
        });
        Log.i(TAG,"FLOAT_SWITCH_ARMED");
    }

    static ClassLoader requireStoreActivityLoader() {
        if(!complete||files==null||store==null)throw new IllegalStateException("Store initialization not complete");
        return files.loader;
    }
    static ClassLoader requireStoreProviderLoader() {
        if(files==null||resources==null||store==null)throw new IllegalStateException("Store provider environment not ready");
        return files.loader;
    }
    private static ModuleContext context(Context base,int theme) {
        ModuleContext result=new ModuleContext(base,files,resources,theme);
        result.bindApplication(store);
        return result;
    }
    public static Context wrapStoreActivityContext(Context base,int defaultTheme) {
        requireStoreActivityLoader();
        int theme=defaultTheme==0?resources.defaultThemeId:defaultTheme;
        return base instanceof ModuleContext?base:context(base,theme);
    }
    public static Context wrapStoreComponentContext(Context base) {
        requireStoreActivityLoader();
        return base instanceof ModuleContext?base:context(base,0);
    }
    public static Context wrapStoreProviderContext(Context base) {
        requireStoreProviderLoader();
        return base instanceof ModuleContext?base:context(base,0);
    }
    public static int mapStoreActivityTheme(int requested,int defaultTheme) {
        requireStoreActivityLoader();
        return requested==0||requested==hostTheme?defaultTheme:requested;
    }
    /** Store call sites only: use the single host resource table and store-prefixed names.
     * Framework and explicit external package lookups keep Android behavior. */
    public static int storeResourceIdentifier(Resources target,String name,String type,String requestedPackage) {
        if(name==null || target==Resources.getSystem())return target.getIdentifier(name,type,requestedPackage);
        String pkg=requestedPackage;
        String local=name;
        int c=local.indexOf(':');
        if(c>=0){pkg=local.substring(0,c);local=local.substring(c+1);}
        if(pkg==null || (!pkg.equals(hostPackage) && !pkg.equals("testmungo.store")))
            return target.getIdentifier(name,type,requestedPackage);
        // A qualified resource name can override the default type.
        int slash=local.indexOf('/');
        if(slash>=0){type=local.substring(0,slash);local=local.substring(slash+1);}
        if(!local.startsWith("ks_store_"))local="ks_store_"+local;
        int id=resources.resources.getIdentifier(local,type,hostPackage);
        Log.i(TAG,"STORE_RESOURCE_LOOKUP name="+name+" type="+type+" package="+hostPackage+" id="+Integer.toHexString(id));
        return id;
    }
    public static String storeResourceEntryName(Resources target,int id) {
        String n=target.getResourceEntryName(id);
        return n.startsWith("ks_store_")?n.substring(9):n;
    }
    public static String storeResourceName(Resources target,int id) {
        String n=target.getResourceName(id);
        return n.replace("/ks_store_","/");
    }
    public static Application storeActivityApplication(Activity ignored) {
        requireStoreActivityLoader();
        return store;
    }
}
