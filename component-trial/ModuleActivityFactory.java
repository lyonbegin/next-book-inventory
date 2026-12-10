package kr.reader.unified;

import android.app.Activity;
import android.app.Application;
import android.app.AppComponentFactory;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.ContentProvider;
import android.content.Intent;
import android.content.pm.ApplicationInfo;

/** Host component factory: only the configured private module entry is routed differently. */
public final class ModuleActivityFactory extends AppComponentFactory {
    private AppComponentFactory hostFactory;
    private synchronized AppComponentFactory original(ClassLoader cl) {
        if (hostFactory==null) {
            try {
                hostFactory=Class.forName("testmungo.androidx.core.app.CoreComponentFactory",true,cl)
                    .asSubclass(AppComponentFactory.class).getDeclaredConstructor().newInstance();
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException("Host component factory unavailable",e);
            }
        }
        return hostFactory;
    }
    @Override public ClassLoader instantiateClassLoader(ClassLoader cl, ApplicationInfo info) {
        return original(cl).instantiateClassLoader(cl,info);
    }
    @Override public Application instantiateApplication(ClassLoader cl,String name) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
        return original(cl).instantiateApplication(cl,name);
    }
    @Override public Activity instantiateActivity(ClassLoader cl,String name,Intent intent) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
        if (EbookActivityRegistry.contains(name)) {
            ClassLoader module=StartupTrialBridge.requireEbookActivityLoader();
            android.util.Log.i(FloatingSwitchMenu.TAG,"EBOOK_FACTORY_BEGIN "+name);
            try {
                Class<?> type=Class.forName(name,false,module);
                if (!Activity.class.isAssignableFrom(type)||type.getClassLoader()!=module)
                    throw new ClassNotFoundException("Unexpected module activity type or loader");
                android.util.Log.i(FloatingSwitchMenu.TAG,"EBOOK_FACTORY_CLASS_LOADED "+type.getName());
                Activity instance=super.instantiateActivity(module,name,intent);
                android.util.Log.i(FloatingSwitchMenu.TAG,"EBOOK_FACTORY_INSTANCE_CREATED "+instance.getClass().getName());
                return instance;
            } catch (ClassNotFoundException | IllegalAccessException | InstantiationException | RuntimeException | LinkageError e) {
                android.util.Log.e(FloatingSwitchMenu.TAG,"EBOOK_FACTORY_FAILED",e);
                throw e;
            }
        }
        return original(cl).instantiateActivity(cl,name,intent);
    }
    @Override public Service instantiateService(ClassLoader cl,String name,Intent intent) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
        if (EbookComponentRegistry.service(name)) {
            ClassLoader module=StartupTrialBridge.requireEbookActivityLoader();
            android.util.Log.i(FloatingSwitchMenu.TAG,"EBOOK_SERVICE_FACTORY "+name);
            return super.instantiateService(module,name,intent);
        }
        return original(cl).instantiateService(cl,name,intent);
    }
    @Override public ContentProvider instantiateProvider(ClassLoader cl,String name) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
        if (EbookComponentRegistry.provider(name)) {
            ClassLoader module=StartupTrialBridge.requireEbookProviderLoader();
            android.util.Log.i(FloatingSwitchMenu.TAG,"EBOOK_PROVIDER_FACTORY "+name);
            return super.instantiateProvider(module,name);
        }
        return original(cl).instantiateProvider(cl,name);
    }
    @Override public BroadcastReceiver instantiateReceiver(ClassLoader cl,String name,Intent intent) throws InstantiationException,IllegalAccessException,ClassNotFoundException {
        if (EbookComponentRegistry.receiver(name)) {
            ClassLoader module=StartupTrialBridge.requireEbookActivityLoader();
            android.util.Log.i(FloatingSwitchMenu.TAG,"EBOOK_RECEIVER_FACTORY "+name);
            return super.instantiateReceiver(module,name,intent);
        }
        return original(cl).instantiateReceiver(cl,name,intent);
    }
}
