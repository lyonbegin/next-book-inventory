package kr.reader.unified;

import android.app.Application;
import android.app.Activity;
import android.os.Bundle;
import android.app.Instrumentation;
import android.content.ContentProvider;
import android.content.pm.ProviderInfo;
import android.util.Log;

/** Initializer trial with an explicit Activity launch attempt. */
public final class StartupTrialBridge {
    private static final String TAG = "DUAL_INIT_TRIAL";
    private static boolean complete;
    private static ModuleFiles files;
    private static ModuleResources resources;
    private static Application ebook;
    private StartupTrialBridge() {}
    public static synchronized void afterStoreOnCreate(Application host) {
        if (complete) return;
        String stage = "stage";
        Log.i(TAG, "STORE_ONCREATE_RETURN");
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
            info.applicationInfo = host.getApplicationInfo();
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
                public void onActivityCreated(Activity a, Bundle b) { Log.i(TAG,"STORE_ACTIVITY_CREATED "+a.getClass().getName()); }
                public void onActivityStarted(Activity a) {}
                public void onActivityResumed(Activity a) {
                    Log.i(TAG,"STORE_ACTIVITY_RESUMED "+a.getClass().getName());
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

