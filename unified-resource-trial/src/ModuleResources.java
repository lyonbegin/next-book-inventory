package kr.reader.unified;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.res.Resources;
import android.util.Log;

/** Shared resource table, with explicitly bound per-module metadata. */
public final class ModuleResources implements AutoCloseable {
    public final Resources resources;
    public final int defaultThemeId;
    public final String packageName;
    private final int iconId;
    private final String label;
    public ModuleResources(Context host,ModuleFiles module) {
        this(host,module,"ks_store_callgate_usim_not_exist","string",StorePoolMetadata.PROBE,
            StorePoolMetadata.THEME,StorePoolMetadata.ICON,StorePoolMetadata.LABEL);
        if(!"store".equals(module.owner))throw new IllegalArgumentException("Explicit metadata required for "+module.owner);
    }
    public ModuleResources(Context host,ModuleFiles module,String probeName,String probeType,int probeId,
            int themeId,int iconId,String label) {
        resources=host.getResources();packageName=host.getPackageName();
        defaultThemeId=themeId;this.iconId=iconId;this.label=label;
        int id=resources.getIdentifier(probeName,probeType,packageName);
        if(id==0||id!=probeId)throw new IllegalStateException("Unified resource probe failed "+module.owner+" "+Integer.toHexString(id));
        if(!packageName.equals(resources.getResourcePackageName(id)))throw new IllegalStateException("Resource owner mismatch");
        if(!probeType.equals(resources.getResourceTypeName(id)))throw new IllegalStateException("Resource type mismatch");
        if("string".equals(probeType))resources.getString(id);
        if(themeId!=0&&!"style".equals(resources.getResourceTypeName(themeId)))throw new IllegalStateException("Theme is not style");
        if(iconId!=0){String type=resources.getResourceTypeName(iconId);if(!"drawable".equals(type)&&!"mipmap".equals(type))throw new IllegalStateException("Icon type mismatch");}
        Log.i("EBOOK_HOST_TRIAL","UNIFIED_RESOURCE_POOL_PASS id="+Integer.toHexString(id)+" owner="+module.owner);
    }
    public ApplicationInfo resourceMetadata(ApplicationInfo hostInfo) {
        ApplicationInfo result=new ApplicationInfo(hostInfo);
        result.icon=iconId;result.labelRes=0;result.nonLocalizedLabel=label;
        result.logo=0;result.banner=0;result.descriptionRes=0;
        result.theme=defaultThemeId;
        return result;
    }
    @Override public void close() {}
}