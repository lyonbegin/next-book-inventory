package kr.reader.unified;

import android.app.Application;
import android.app.Instrumentation;
import android.content.Context;
import android.content.res.Resources;
import android.content.res.AssetManager;
import android.util.Log;

/** Android-managed process entry. Original initialization is called with isolated resources.
 * No package identity, entitlement, or application self-check is overridden. */
public final class GuestBootstrapApplication extends Application {
    private GuestResourceContext module;
    private Application original;
    @Override protected void attachBaseContext(Context base){
        super.attachBaseContext(base);
        try {
            module=GuestRuntime.newContext(base);
            GuestRuntime.bind(this);
            Log.i("ReaderGuest","GUEST_ORIGINAL_ATTACH_BEGIN "+GuestRuntime.applicationName());
            original=new Instrumentation().newApplication(GuestRuntime.guestLoader(),GuestRuntime.applicationName(),module);
            module.bind(original);
            Log.i("ReaderGuest","GUEST_ORIGINAL_ATTACH_RETURN "+GuestRuntime.applicationName());
        }catch(Exception|LinkageError e){
            Log.e("ReaderGuest","GUEST_ORIGINAL_ATTACH_FAILED",e);
            throw new IllegalStateException("Guest initialization failed",e);
        }
    }
    @Override public void onCreate(){
        super.onCreate();
        if(original==null)throw new IllegalStateException("Guest original not attached");
        Log.i("ReaderGuest","GUEST_ORIGINAL_ONCREATE_BEGIN "+GuestRuntime.applicationName());
        new Instrumentation().callApplicationOnCreate(original);
        Log.i("ReaderGuest","GUEST_ORIGINAL_ONCREATE_RETURN "+GuestRuntime.applicationName());
    }
    @Override public Resources getResources(){return module==null?super.getResources():module.getResources();}
    @Override public AssetManager getAssets(){return module==null?super.getAssets():module.getAssets();}
    @Override public ClassLoader getClassLoader(){return module==null?super.getClassLoader():module.getClassLoader();}
}
