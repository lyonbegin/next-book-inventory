package kr.reader.unified;

import android.app.*;
import android.content.*;
import android.content.pm.ApplicationInfo;

/** Delegates original eBook components unchanged and routes only registered store classes. */
public final class ModuleActivityFactory extends AppComponentFactory {
    private AppComponentFactory ebook;
    private synchronized AppComponentFactory original(ClassLoader cl) {
        if(ebook==null)try {
            ebook=Class.forName("androidx.core.app.CoreComponentFactory",true,cl)
                .asSubclass(AppComponentFactory.class).getDeclaredConstructor().newInstance();
        } catch(ReflectiveOperationException e) {throw new IllegalStateException(e);}
        return ebook;
    }
    @Override public ClassLoader instantiateClassLoader(ClassLoader cl,ApplicationInfo info){
        ClassLoader guest=GuestRuntime.open(info);
        return guest!=null?guest:original(cl).instantiateClassLoader(cl,info);
    }
    @Override public Application instantiateApplication(ClassLoader cl,String n)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(!GuestRuntime.active())return original(cl).instantiateApplication(cl,n);
        android.util.Log.i("ReaderGuest","application begin "+GuestRuntime.applicationName());
        Application app=original(cl).instantiateApplication(cl,GuestRuntime.applicationName());
        android.util.Log.i("ReaderGuest","application constructed");
        GuestRuntime.bind(app);
        android.util.Log.i("ReaderGuest","application bound");
        return app;
    }
    @Override public Activity instantiateActivity(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.active())return original(cl).instantiateActivity(cl,GuestRuntime.resolve(n),i);
        return StoreActivityRegistry.contains(n)?super.instantiateActivity(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateActivity(cl,n,i);
    }
    @Override public Service instantiateService(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.active())return original(cl).instantiateService(cl,GuestRuntime.resolve(n),i);
        return StoreComponentRegistry.service(n)?super.instantiateService(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateService(cl,n,i);
    }
    @Override public BroadcastReceiver instantiateReceiver(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.active())return original(cl).instantiateReceiver(cl,GuestRuntime.resolve(n),i);
        return StoreComponentRegistry.receiver(n)?super.instantiateReceiver(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateReceiver(cl,n,i);
    }
    @Override public ContentProvider instantiateProvider(ClassLoader cl,String n)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.active()){
            android.util.Log.i("ReaderGuest","provider begin "+n);
            GuestRuntime.prepareResources();
            return original(cl).instantiateProvider(cl,GuestRuntime.providerName(n));
        }
        return StoreComponentRegistry.provider(n)?super.instantiateProvider(StartupTrialBridge.requireStoreProviderLoader(),n):original(cl).instantiateProvider(cl,n);
    }
}
