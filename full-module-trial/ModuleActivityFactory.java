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
        if(GuestRuntime.frameworkApplication()){
            ClassLoader selected=original(guest).instantiateClassLoader(guest,info);
            Log.i("ReaderGuest","MILLIE_FACTORY "+original(guest).getClass().getName()+" loader="+selected.getClass().getName());
            return selected;
        }
        return guest!=null?guest:original(cl).instantiateClassLoader(cl,info);
    }
    @Override public Application instantiateApplication(ClassLoader cl,String n)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(!GuestRuntime.active())return original(cl).instantiateApplication(cl,n);
        if(GuestRuntime.frameworkApplication()){
            String target=GuestRuntime.applicationName();
            long call=GuestTrace.begin("CoreComponentFactory.instantiateApplication","class="+target+" loader="+cl.getClass().getName());
            try {
                Application millie=original(cl).instantiateApplication(cl,target);
                GuestTrace.end(call,"CoreComponentFactory.instantiateApplication",millie);
                GuestRuntime.registerFrameworkApplication(millie);
                Log.i("ReaderGuest","MILLIE_ANDROID_HANDOFF class="+millie.getClass().getName());
                // Android's Instrumentation owns attach and onCreate from here.
                return millie;
            }catch(InstantiationException|IllegalAccessException|ClassNotFoundException|RuntimeException|Error failure){
                GuestTrace.fail(call,"CoreComponentFactory.instantiateApplication",failure);
                throw failure;
            }
        }
        Log.i("ReaderGuest","GUEST_BOOTSTRAP_APPLICATION "+GuestRuntime.applicationName());
        return super.instantiateApplication(ModuleActivityFactory.class.getClassLoader(),
            "kr.reader.unified.GuestBootstrapApplication");
    }
    @Override public Activity instantiateActivity(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if(GuestRuntime.frameworkApplication())GuestRuntime.attachFrameworkCallbacks();
        if(GuestRuntime.active())return original(cl).instantiateActivity(cl,GuestRuntime.resolve(n),i);
        return StoreActivityRegistry.contains(n)?super.instantiateActivity(StartupTrialBridge.requireStoreActivityLoader(),n,i):original(cl).instantiateActivity(cl,n,i);
    }
    @Override public Service instantiateService(ClassLoader cl,String n,Intent i)throws InstantiationException,IllegalAccessException,ClassNotFoundException{
        if("kr.reader.unified.GuestStartupService$Willa".equals(n))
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
            // Let the original provider run its documented lifecycle with its
            // own resource context. Never supply a substitute Firebase project.
            return original(cl).instantiateProvider(cl,provider);
        }
        return StoreComponentRegistry.provider(n)?super.instantiateProvider(StartupTrialBridge.requireStoreProviderLoader(),n):original(cl).instantiateProvider(cl,n);
    }
}

