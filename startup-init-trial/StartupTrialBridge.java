package kr.reader.unified;

import android.app.Application;
import android.app.Activity;
import android.os.Bundle;
import android.app.Instrumentation;
import android.util.Log;

/** Initializer-only trial. No eBook UI, component routing, or package identity substitution. */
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
            stage="onCreate";
            Log.i(TAG,"EBOOK_ONCREATE_BEGIN");
            inst.callApplicationOnCreate(ebook);
            Log.i(TAG,"EBOOK_ONCREATE_RETURN");
            host.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
                public void onActivityCreated(Activity a, Bundle b) { Log.i(TAG,"STORE_ACTIVITY_CREATED "+a.getClass().getName()); }
                public void onActivityStarted(Activity a) {}
                public void onActivityResumed(Activity a) { Log.i(TAG,"STORE_ACTIVITY_RESUMED "+a.getClass().getName()); }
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
