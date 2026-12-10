package kr.reader.unified;

import android.app.Application;
import android.app.Activity;
import android.os.Bundle;
import android.app.Instrumentation;
import android.content.ContentProvider;
import android.content.Context;
import android.content.pm.ProviderInfo;
import android.util.Log;

/** Initializer trial with an explicit Activity launch attempt. */
public final class StartupTrialBridge {
    private static final String TAG = "DUAL_INIT_TRIAL";
    private static boolean complete;
    private static int hostTheme;
    private static ModuleFiles files;
    private static ModuleResources resources;
    private static Application ebook;
    private StartupTrialBridge() {}
    public static Context wrapEbookActivityContext(Context base,int defaultTheme) {
        requireEbookActivityLoader();
        if(base instanceof ModuleContext)return base;
        ModuleContext context=new ModuleContext(base,files,resources,defaultTheme);
        context.bindApplication(ebook);
        Log.i(TAG,"EBOOK_ACTIVITY_CONTEXT_READY loader="+context.getClassLoader().getClass().getName()+" app="+context.getApplicationContext().getClass().getName());
        return context;
    }
    public static int mapEbookActivityTheme(int requested,int defaultTheme) {
        requireEbookActivityLoader();
        int result=(requested==0||requested==hostTheme)?defaultTheme:requested;
        Log.i(TAG,"EBOOK_ACTIVITY_THEME requested=0x"+Integer.toHexString(requested)+" effective=0x"+Integer.toHexString(result));
        return result;
    }
    public static Application ebookActivityApplication(Activity activity) {
        ClassLoader loader=requireEbookActivityLoader();
        if(activity.getClass().getClassLoader()!=loader)
            throw new IllegalArgumentException("Not an ebook module activity");
        Log.i(TAG,"EBOOK_HILT_APPLICATION_CONNECTED "+ebook.getClass().getName());
        return ebook;
    }
    static ClassLoader requireEbookActivityLoader() {
        if (!complete||files==null||ebook==null) throw new IllegalStateException("eBook initialization not complete");
        return files.loader;
    }
    public static synchronized void afterStoreOnCreate(Application host) {
        if (complete) return;
        String stage = "stage";
        Log.i(TAG, "STORE_ONCREATE_RETURN");
        hostTheme=host.getApplicationInfo().theme;
        try {
            if (!host.getPackageName().equals(Application.getProcessName()))
                throw new IllegalStateException("Unexpected host process");
            files = ModuleFiles.stage(host,"ebook");
            Log.i(TAG,"EBOOK_FILES_READY");
            stage="resources";
            resources = new ModuleResources(host,files);
            ModuleContext context = new ModuleContext(host,files,resources,0);
            if (!host.getPackageName().equals(context.getPackageName()))
                throw new IllegalStateException("Unexpected package identity");
            Instrumentation inst = new Instrumentation();
            stage="attachBaseContext";
            Log.i(TAG,"EBOOK_ATTACH_BEGIN");
            ebook = inst.newApplication(files.loader,"com.kyobo.ebook.common.b2c.B2CApplication",context);
            context.bindApplication(ebook);
            Log.i(TAG,"EBOOK_ATTACH_RETURN");
            stage="firebaseProvider";
            Log.i(TAG,"EBOOK_FIREBASE_PROVIDER_BEGIN");
            Class<?> p = Class.forName("com.google.firebase.provider.FirebaseInitProvider", true, files.loader);
            ContentProvider provider = p.asSubclass(ContentProvider.class).getDeclaredConstructor().newInstance();
            ProviderInfo info = new ProviderInfo();
            info.name = p.getName();
            info.packageName = host.getPackageName();
            info.applicationInfo = context.getApplicationInfo();
            int moduleIcon=info.applicationInfo.icon;
            String owner=context.getResources().getResourcePackageName(moduleIcon);
            int buildId=context.getResources().getIdentifier("com.google.firebase.crashlytics.mapping_file_id","string",owner);
            int legacyId=context.getResources().getIdentifier("com.crashlytics.android.build_id","string",owner);
            Log.i(TAG,"EBOOK_APPLICATION_RESOURCE_METADATA icon=0x"+Integer.toHexString(moduleIcon)+" owner="+owner+" crashlytics_build_id_present="+(buildId!=0||legacyId!=0));
            info.authority = host.getPackageName()+".ebook.inittrial.firebase";
            info.exported = false;
            info.grantUriPermissions = false;
            provider.attachInfo(context, info);
            Log.i(TAG,"EBOOK_FIREBASE_PROVIDER_RETURN");
            stage="onCreate";
            Log.i(TAG,"EBOOK_ONCREATE_BEGIN");
            inst.callApplicationOnCreate(ebook);
            Log.i(TAG,"EBOOK_ONCREATE_RETURN");
            host.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
                public void onActivityCreated(Activity a, Bundle b) {
                    boolean module=EbookActivityRegistry.contains(a.getClass().getName());
                    Log.i(TAG,(module?"EBOOK_ACTIVITY_CREATED ":"STORE_ACTIVITY_CREATED ")+a.getClass().getName());
                    if(module) Log.i(TAG,"EBOOK_ACTIVITY_CONTEXT_OBSERVED loader="+a.getClassLoader().getClass().getName()+" app="+a.getApplication().getClass().getName());
                }
                public void onActivityStarted(Activity a) {}
                public void onActivityResumed(Activity a) {
                    Log.i(TAG,(EbookActivityRegistry.contains(a.getClass().getName())?"EBOOK_ACTIVITY_RESUMED ":"STORE_ACTIVITY_RESUMED ")+a.getClass().getName());
                    if(FloatingSwitchMenu.STORE.equals(a.getClass().getName())||FloatingSwitchMenu.EBOOK.equals(a.getClass().getName())) {
                        a.getWindow().getDecorView().post(()->{if(!a.isFinishing())FloatingSwitchMenu.attach(a);});
                    }
                }
                public void onActivityPaused(Activity a) {}
                public void onActivityStopped(Activity a) {}
                public void onActivitySaveInstanceState(Activity a, Bundle b) {}
                public void onActivityDestroyed(Activity a) {}
            });
            complete=true;
            Log.i(TAG,"DUAL_APPLICATION_CALLBACKS_RETURNED");
        } catch (Exception | LinkageError e) {
            Log.e(TAG,"INIT_FAILED stage="+stage,e);
            throw new IllegalStateException("eBook initialization failed at "+stage,e);
        }
    }
}


