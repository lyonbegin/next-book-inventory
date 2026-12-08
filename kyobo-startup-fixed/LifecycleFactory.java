package kr.reader.unified;

import android.app.Activity;
import android.app.AppComponentFactory;
import android.app.Application;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;

/** Replace the LifecycleFactory here-document in test_lifecycle.sh.
 * Fixes Activity creation dispatch only. Does not register missing Manifest entries
 * or replace the framework's Application/Activity Context bindings.
 */
public final class LifecycleFactory extends AppComponentFactory {
    @Override
    public Activity instantiateActivity(ClassLoader hostLoader, String name, Intent intent)
            throws InstantiationException, IllegalAccessException, ClassNotFoundException {
        Application original = LifecycleApplication.original;
        ModuleFiles files = LifecycleApplication.files;
        if (original == null || files == null || LifecycleApplication.owner == null) {
            throw failure("Module initialization is incomplete", null);
        }
        try {
            // The alias target arrives here as its actual Activity class name.
            // Trust only components registered in THIS installed host manifest.
            ActivityInfo info = original.getPackageManager().getActivityInfo(
                new ComponentName(original.getPackageName(), name),
                PackageManager.GET_META_DATA
            );
            if (!Application.getProcessName().equals(info.processName)) {
                throw failure("Component belongs to another process: " + name, null);
            }
            Class<?> factoryType = Class.forName(
                "androidx.core.app.CoreComponentFactory", true, files.loader
            );
            AppComponentFactory factory = factoryType.asSubclass(AppComponentFactory.class)
                .getDeclaredConstructor().newInstance();
            // Keeps the original AndroidX component wrapping behavior.
            // No hard-coded two-Activity limit or replacement screen implementation.
            return factory.instantiateActivity(files.loader, name, intent);
        } catch (PackageManager.NameNotFoundException e) {
            throw failure("Original Activity is missing from host Manifest: " + name, e);
        } catch (java.lang.reflect.InvocationTargetException e) {
            throw failure("Original component factory construction failed", e.getCause());
        } catch (NoSuchMethodException e) {
            throw failure("Original component factory constructor is unavailable", e);
        }
    }

    private static InstantiationException failure(String message, Throwable cause) {
        InstantiationException error = new InstantiationException(message);
        if (cause != null) error.initCause(cause);
        return error;
    }
}
