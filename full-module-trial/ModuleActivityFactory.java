package kr.reader.unified;

import android.app.*;
import android.content.*;
import android.content.pm.ApplicationInfo;
import android.util.Log;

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
        String applicationName=GuestRuntime.applicationName();
        Log.i("ReaderGuest","APPLICATION_INSTANTIATE_BEGIN "+applicationName);
        Application app=original(cl).instantiateApplication(cl,applicationName);
        Log.i("ReaderGuest","APPLICATION_INSTANTIATE_RETURN "+applicationName);
        GuestRuntime.bind(app);
        Log.i("ReaderGuest","APPLICATION_BIND_RETURN "+applicationName);
        return app;
    }
    @Override public Activity instantiateActivity(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.active())return original(cl).instantiateActivity(cl,GuestRuntime.resolve(n),i);
        return StoreActivityRegistry.contains(n)?super.instantiateActivity(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateActivity(cl,n,i);
    }
    @Override public Service instantiateService(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if("kr.reader.unified.GuestStartupService$Millie".equals(n)||
           "kr.reader.unified.GuestStartupService$Willa".equals(n))
            return super.instantiateService(ModuleActivityFactory.class.getClassLoader(),n,i);
        if(GuestRuntime.active())return original(cl).instantiateService(cl,GuestRuntime.resolve(n),i);
        return StoreComponentRegistry.service(n)?super.instantiateService(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateService(cl,n,i);
    }
    @Override public BroadcastReceiver instantiateReceiver(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.active())return original(cl).instantiateReceiver(cl,GuestRuntime.resolve(n),i);
        return StoreComponentRegistry.receiver(n)?super.instantiateReceiver(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateReceiver(cl,n,i);
    }
    @Override public ContentProvider instantiateProvider(ClassLoader cl,String n)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.active()){
            GuestRuntime.prepareResources();
            String provider=GuestRuntime.resolve(n);
            if("com.google.firebase.provider.FirebaseInitProvider".equals(provider)
                &&Application.getProcessName().endsWith(":willa")){
                // The default Firebase instance is process-local. Use only the
                // SDK's documented initialization with its existing, matching
                // resource configuration; never substitute a host project.
                GuestRuntime.initializeWillaFirebase(cl);
            }
            return original(cl).instantiateProvider(cl,provider);
        }
        return StoreComponentRegistry.provider(n)?super.instantiateProvider(StartupTrialBridge.requireStoreProviderLoader(),n):original(cl).instantiateProvider(cl,n);
    }
}

