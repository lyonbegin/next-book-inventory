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
    @Override public ClassLoader instantiateClassLoader(ClassLoader cl,ApplicationInfo info){return original(cl).instantiateClassLoader(cl,info);}
    @Override public Application instantiateApplication(ClassLoader cl,String n)throws InstantiationException,IllegalAccessException,ClassNotFoundException{return original(cl).instantiateApplication(cl,n);}
    @Override public Activity instantiateActivity(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        return StoreActivityRegistry.contains(n)?super.instantiateActivity(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateActivity(cl,n,i);
    }
    @Override public Service instantiateService(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        return StoreComponentRegistry.service(n)?super.instantiateService(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateService(cl,n,i);
    }
    @Override public BroadcastReceiver instantiateReceiver(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        return StoreComponentRegistry.receiver(n)?super.instantiateReceiver(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateReceiver(cl,n,i);
    }
    @Override public ContentProvider instantiateProvider(ClassLoader cl,String n)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        return StoreComponentRegistry.provider(n)?super.instantiateProvider(StartupTrialBridge.requireStoreProviderLoader(),n):original(cl).instantiateProvider(cl,n);
    }
}
