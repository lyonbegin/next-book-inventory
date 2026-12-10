package kr.reader.unified;

import dalvik.system.DexClassLoader;
import java.net.URL;
import java.util.Enumeration;

/** One original app per process; no fallback into the other app or host libraries. */
public final class ModuleLoader extends DexClassLoader {
    public ModuleLoader(String apks, String cache, String nativeDirectory) {
        super(apks, cache, nativeDirectory, Object.class.getClassLoader());
    }
    @Override protected synchronized Class<?> loadClass(String name, boolean resolve)
            throws ClassNotFoundException {
        if ("kr.reader.unified.StartupTrialBridge".equals(name)) {
            return Class.forName(name,false,ModuleLoader.class.getClassLoader());
        }
        Class<?> type = findLoadedClass(name);
        if (type == null) {
            try { type = Class.forName(name, false, Object.class.getClassLoader()); }
            catch (ClassNotFoundException absent) { type = findClass(name); }
        }
        if (resolve) resolveClass(type);
        return type;
    }
    @Override public URL getResource(String name) { return findResource(name); }
    @Override public Enumeration<URL> getResources(String name) { return findResources(name); }
}

