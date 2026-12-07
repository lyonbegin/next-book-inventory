package kr.hitel.isolation;

import dalvik.system.DexClassLoader;
import java.net.URL;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.Set;

/** Original class names, isolated boot parent, no host or sibling library fallback.
 * This is a loading primitive, NOT an Activity/Resources virtualization framework.
 */
public final class OwnedDexClassLoader extends DexClassLoader {
    private final Set<String> owned;
    private final ClassLoader boot;
    public OwnedDexClassLoader(String dexPath, String optimizedDir, String nativeDir,
                               Set<String> originalClasses) {
        super(dexPath, optimizedDir, nativeDir, Object.class.getClassLoader());
        boot = Object.class.getClassLoader();
        owned = Collections.unmodifiableSet(new HashSet<>(originalClasses));
    }
    @Override protected Class<?> loadClass(String name, boolean resolve)
            throws ClassNotFoundException {
        synchronized (getClassLoadingLock(name)) {
            Class<?> c = findLoadedClass(name);
            if (c == null) {
                // Android/Java platform types must remain the platform's types.
                try { c = Class.forName(name, false, boot); }
                catch (ClassNotFoundException absentFromBoot) {
                    if (!owned.contains(name))
                        throw new ClassNotFoundException("Not owned by this capsule: " + name);
                    c = findClass(name);
                }
            }
            if (resolve) resolveClass(c);
            return c;
        }
    }
    @Override public URL getResource(String name) {
        return findResource(name);
    }
    @Override public Enumeration<URL> getResources(String name) {
        // ServiceLoader only sees this capsule's META-INF/services entries.
        return findResources(name);
    }
}
