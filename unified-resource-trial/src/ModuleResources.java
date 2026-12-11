package kr.reader.unified;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.res.Resources;
import android.util.Log;

/** One installed host resource table. The store archive contains no Android resources. */
public final class ModuleResources implements AutoCloseable {
    public final Resources resources;
    public final int defaultThemeId=StorePoolMetadata.THEME;
    public final String packageName;
    public ModuleResources(Context host,ModuleFiles module) {
        resources=host.getResources();
        packageName=host.getPackageName();
        int id=resources.getIdentifier("ks_store_callgate_usim_not_exist","string",packageName);
        if(id!=StorePoolMetadata.PROBE)throw new IllegalStateException("Unified resource probe failed "+Integer.toHexString(id));
        if(!packageName.equals(resources.getResourcePackageName(id)))throw new IllegalStateException("Resource owner mismatch");
        resources.getString(id);
        Log.i("EBOOK_HOST_TRIAL","UNIFIED_RESOURCE_POOL_PASS id="+Integer.toHexString(id));
    }
    public ApplicationInfo resourceMetadata(ApplicationInfo hostInfo) {
        ApplicationInfo result=new ApplicationInfo(hostInfo);
        result.icon=StorePoolMetadata.ICON;
        result.labelRes=0;
        result.nonLocalizedLabel=StorePoolMetadata.LABEL;
        result.logo=0;result.banner=0;result.descriptionRes=0;
        result.theme=defaultThemeId;
        return result;
    }
    @Override public void close() {}
}
