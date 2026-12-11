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
    private static boolean storeLaunchRequested;
    private static int hostTheme;
    private static String hostPackage;
    private StartupTrialBridge() {}

    public static synchronized void beforeEbookAttach(Application ebook,Context base) {
        if(files!=null)return;
        String stage="stage";
        try {
            hostTheme=base.getApplicationInfo().theme;
            hostPackage=base.getPackageName();
            files=ModuleFiles.stage(base,"store");
            resources=new ModuleResources(base,files);
            int resourceProbe=storeResourceIdentifier(resources.resources,"callgate_usim_not_exist","string",hostPackage);
            if(resourceProbe!=0x7f11407f)throw new IllegalStateException("Store string namespace probe failed: "+Integer.toHexString(resourceProbe));
            resources.resources.getString(resourceProbe);
            Log.i(TAG,"STORE_RESOURCE_NAMESPACE_PROBE_PASS id="+Integer.toHexString(resourceProbe));
            ModuleContext context=new ModuleContext(base,files,resources,resources.defaultThemeId);
            stage="store-attachBaseContext";
            Log.i(TAG,"STORE_ATTACH_BEGIN");
            store=new Instrumentation().newApplication(files.loader,"testmungo.mok.android.common.MainApplication",context);
            context.bindApplication(store);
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
            new Instrumentation().callApplicationOnCreate(store);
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
        ebook.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
            public void onActivityCreated(Activity a,Bundle b){Log.i(TAG,"ACTIVITY_CREATED "+a.getClass().getName());}
            public void onActivityStarted(Activity a){}
            public void onActivityResumed(final Activity a){
                Log.i(TAG,"ACTIVITY_RESUMED "+a.getClass().getName());
                final String name=a.getClass().getName();
                if(!name.startsWith("com.kyobo.ebook.") || storeLaunchRequested)return;
                storeLaunchRequested=true;
                // Starting from a resumed foreground Activity avoids Android 14+ BAL blocking.
                a.getWindow().getDecorView().post(new Runnable(){public void run(){
                    try {
                        Intent launch=new Intent();
                        launch.setClassName(a.getPackageName(),"testmungo.mok.android.ui.activity.intro.IntroActivity");
                        a.startActivity(launch);
                        Log.i(TAG,"STORE_INTRO_REQUESTED_FOREGROUND from="+name);
                    } catch(RuntimeException e) {
                        storeLaunchRequested=false;
                        Log.e(TAG,"STORE_INTRO_REQUEST_FAILED",e);
                    }
                }});
            }
            public void onActivityPaused(Activity a){}
            public void onActivityStopped(Activity a){}
            public void onActivitySaveInstanceState(Activity a,Bundle b){}
            public void onActivityDestroyed(Activity a){}
        });
        Log.i(TAG,"STORE_LAUNCH_ARMED");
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
    /**
     * Only calls from audited store-owned resource lookup sites enter here.
     * Preserve real installed package identity and framework/external lookup behavior.
     */
    public static int storeResourceIdentifier(Resources target,String name,String type,String requestedPackage) {
        ModuleResources module=resources;
        String effectivePackage=requestedPackage;
        if(module!=null && target==module.resources && hostPackage!=null
                && hostPackage.equals(requestedPackage)) {
            effectivePackage=module.packageName;
        }
        int id=target.getIdentifier(name,type,effectivePackage);
        if(!java.util.Objects.equals(requestedPackage,effectivePackage)) {
            Log.i(TAG,"STORE_RESOURCE_LOOKUP name="+name+" type="+type
                    +" package="+effectivePackage+" id="+Integer.toHexString(id));
        }
        return id;
    }
    public static Application storeActivityApplication(Activity ignored) {
        requireStoreActivityLoader();
        return store;
    }
}
