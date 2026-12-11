package kr.reader.unified;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.res.Resources;
import android.util.Log;
import java.io.File;
import java.io.IOException;

/** Read the staged APK's own resource table, not a merge with the host 0x7f table.
 * The running app identity and package manager remain unchanged. */
public final class ModuleResources implements AutoCloseable {
    public final Resources resources;
    public final int defaultThemeId;
    public final String packageName;
    private final ApplicationInfo moduleInfo;
    public ModuleResources(Context host,ModuleFiles module) throws IOException {
        if (module.apks.size()!=1) throw new IOException("Expected one complete input APK");
        File apk=module.apks.get(0);
        PackageManager pm=host.getPackageManager();
        PackageInfo archived=pm.getPackageArchiveInfo(apk.getAbsolutePath(),0);
        if(archived==null||archived.applicationInfo==null) throw new IOException("Archive metadata unavailable");
        ApplicationInfo info=new ApplicationInfo(archived.applicationInfo);
        defaultThemeId=info.theme;
        packageName=archived.packageName;
        moduleInfo=new ApplicationInfo(info);
        info.sourceDir=apk.getAbsolutePath();
        info.publicSourceDir=apk.getAbsolutePath();
        try {
            resources=pm.getResourcesForApplication(info);
        } catch(PackageManager.NameNotFoundException e) { throw new IOException("Archive resources unavailable",e); }
        int probe=resources.getIdentifier("common_google_play_services_unknown_issue","string",archived.packageName);
        String owner=probe==0?"missing":resources.getResourcePackageName(probe);
        Log.i("DUAL_INIT_TRIAL","EBOOK_RESOURCE_OWNER "+owner+" expected="+archived.packageName);
        if(!archived.packageName.equals(owner)) throw new IOException("Archive resource namespace mismatch");
        Log.i("DUAL_INIT_TRIAL","EBOOK_FIREBASE_RESOURCE_PRESENT "+(resources.getIdentifier("google_app_id","string",owner)!=0));
    }
    public ApplicationInfo resourceMetadata(ApplicationInfo hostInfo) {
        // Keep the installed package identity, UID, data and executable paths.
        // Resource-valued fields belong to the module's own resource table.
        ApplicationInfo result=new ApplicationInfo(hostInfo);
        result.icon=moduleInfo.icon;
        result.labelRes=moduleInfo.labelRes;
        result.logo=moduleInfo.logo;
        result.banner=moduleInfo.banner;
        result.theme=moduleInfo.theme;
        result.descriptionRes=moduleInfo.descriptionRes;
        result.nonLocalizedLabel=moduleInfo.nonLocalizedLabel;
        return result;
    }
    @Override public void close() {}
}

