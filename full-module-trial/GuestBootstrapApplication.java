package kr.reader.unified;

import android.app.Application;
import android.content.Context;
import android.content.res.Resources;
import android.content.res.AssetManager;
import android.util.Log;

/** Android-managed process entry. Original initialization is called with the Store module context and unified resources.
 * No package identity, entitlement, or application self-check is overridden. */
public final class GuestBootstrapApplication extends Application {
    private ModuleContext module;
    private Application original;
    private volatile boolean initialized;
    boolean readyForMenu(){
        return initialized && module.getApplicationContext()==original
            && original.getBaseContext()==module;
    }
    @Override protected void attachBaseContext(Context base){
        long outer=GuestTrace.begin("GuestBootstrap.attachBaseContext","base="+GuestTrace.type(base));
        GuestTrace.call("Application.attachBaseContext","base="+GuestTrace.type(base),()->{super.attachBaseContext(base);return null;});
        try {
            module=GuestTrace.call("GuestRuntime.newContext","base="+GuestTrace.type(base),()->GuestRuntime.newContext(base));
            GuestTrace.call("GuestRuntime.bind","app="+GuestTrace.type(this),()->{GuestRuntime.bind(this);return null;});
            Log.i("ReaderGuest","GUEST_ORIGINAL_ATTACH_BEGIN "+GuestRuntime.applicationName());
            ClassLoader loader=GuestRuntime.guestLoader();
            String name=GuestRuntime.applicationName();
            long resolve=GuestTrace.begin("GuestApplication.resolve","class="+name+" loader="+GuestTrace.type(loader));
            Class<? extends Application> type;
            try {
                type=Class.forName(name,false,loader).asSubclass(Application.class);
                GuestTrace.end(resolve,"GuestApplication.resolve",type);
            } catch(Exception|LinkageError e){
                GuestTrace.fail(resolve,"GuestApplication.resolve",e);
                throw e;
            }
            long createCall=GuestTrace.begin("StartupTrialBridge.attachModule","overload=ClassLoader class="+type.getName()+" loader="+GuestTrace.type(type.getClassLoader())+" context="+GuestTrace.type(module));
            try {
                original=StartupTrialBridge.attachModule(loader,name,module);
                GuestTrace.end(createCall,"StartupTrialBridge.attachModule",original);
            } catch(Exception|LinkageError e){
                GuestTrace.fail(createCall,"StartupTrialBridge.attachModule",e);
                throw e;
            }
            if(module.getApplicationContext()!=original||original.getBaseContext()!=module)
                throw new IllegalStateException("Module application binding mismatch");
            Log.i("ReaderGuest","STORE_MODULE_BOUND "+name);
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
        GuestTrace.call("GuestApplication.onCreate","class="+GuestTrace.type(original),()->{StartupTrialBridge.createModule(original);return null;});
        initialized=true;
        Log.i("ReaderGuest","GUEST_ORIGINAL_ONCREATE_RETURN "+GuestRuntime.applicationName());
    }
    @Override public Context getApplicationContext(){return original==null?super.getApplicationContext():original;}
    @Override public android.content.pm.ApplicationInfo getApplicationInfo(){return module==null?super.getApplicationInfo():module.getApplicationInfo();}
    @Override public Resources getResources(){return module==null?super.getResources():module.getResources();}
    @Override public AssetManager getAssets(){return module==null?super.getAssets():module.getAssets();}
    @Override public ClassLoader getClassLoader(){return module==null?super.getClassLoader():module.getClassLoader();}
}
