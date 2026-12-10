package kr.reader.unified;

import android.content.Context;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.content.res.loader.ResourcesLoader;
import android.content.res.loader.ResourcesProvider;
import android.os.ParcelFileDescriptor;
import java.io.*;
import java.util.*;

/** Keep alive for the entire module lifecycle; closes only after all consumers are gone. */
public final class ModuleResources implements AutoCloseable {
    public final Resources resources;
    private final ResourcesLoader loader=new ResourcesLoader();
    private final List<ResourcesProvider> providers=new ArrayList<>();
    private boolean closed;
    public ModuleResources(Context host,ModuleFiles module) throws IOException {
        resources=host.createConfigurationContext(new Configuration(host.getResources().getConfiguration())).getResources();
        try {
            for(File apk:module.apks) {
                try(ParcelFileDescriptor fd=ParcelFileDescriptor.open(apk,ParcelFileDescriptor.MODE_READ_ONLY)) {
                    ResourcesProvider provider=ResourcesProvider.loadFromApk(fd);
                    providers.add(provider);loader.addProvider(provider);
                }
            }
            resources.addLoaders(loader);
        }catch(IOException|RuntimeException failure){close();throw failure;}
    }
    @Override public void close() {
        if(closed)return;closed=true;
        resources.removeLoaders(loader);loader.clearProviders();
        for(ResourcesProvider provider:providers)provider.close();providers.clear();
    }
}
