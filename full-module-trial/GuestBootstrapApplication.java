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
        long outer=GuestTrace.begin("GuestBootstrap.attachBaseContext","base="+GuestTrace.type(base));
        super.attachBaseContext(base);
        try {
            long contextCall=GuestTrace.begin("GuestRuntime.newContext","base="+GuestTrace.type(base));
            module=GuestRuntime.newContext(base);
            GuestTrace.end(contextCall,"GuestRuntime.newContext",module);
            long bindCall=GuestTrace.begin("GuestRuntime.bind","app="+GuestTrace.type(this));
            GuestRuntime.bind(this);
            GuestTrace.end(bindCall,"GuestRuntime.bind",this);
            Log.i("ReaderGuest","GUEST_ORIGINAL_ATTACH_BEGIN "+GuestRuntime.applicationName());
            long createCall=GuestTrace.begin("Instrumentation.newApplication","class="+GuestRuntime.applicationName()+" loader="+GuestTrace.type(GuestRuntime.guestLoader())+" context="+GuestTrace.type(module));
            try {original=new Instrumentation().newApplication(GuestRuntime.guestLoader(),GuestRuntime.applicationName(),module);GuestTrace.end(createCall,"Instrumentation.newApplication",original);}
            catch(Exception|LinkageError e){GuestTrace.fail(createCall,"Instrumentation.newApplication",e);throw e;}
            module.bind(original);
            Log.i("ReaderGuest","GUEST_ORIGINAL_ATTACH_RETURN "+GuestRuntime.applicationName());
            GuestTrace.end(outer,"GuestBootstrap.attachBaseContext",this);
        }catch(Exception|LinkageError e){
            GuestTrace.fail(outer,"GuestBootstrap.attachBaseContext",e);
            Log.e("ReaderGuest","GUEST_ORIGINAL_ATTACH_FAILED",e);
            throw new IllegalStateException("Guest initialization failed",e);
        }
    }
    @Override public void onCreate(){
        super.onCreate();
        if(original==null)throw new IllegalStateException("Guest original not attached");
        Log.i("ReaderGuest","GUEST_ORIGINAL_ONCREATE_BEGIN "+GuestRuntime.applicationName());
        GuestTrace.call("Instrumentation.callApplicationOnCreate","class="+GuestTrace.type(original),()->{new Instrumentation().callApplicationOnCreate(original);return null;});
        Log.i("ReaderGuest","GUEST_ORIGINAL_ONCREATE_RETURN "+GuestRuntime.applicationName());
    }
    @Override public Resources getResources(){return module==null?super.getResources():module.getResources();}
    @Override public AssetManager getAssets(){return module==null?super.getAssets():module.getAssets();}
    @Override public ClassLoader getClassLoader(){return module==null?super.getClassLoader():module.getClassLoader();}
}
