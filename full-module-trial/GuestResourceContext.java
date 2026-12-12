package kr.reader.unified;

import android.app.Application;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.res.AssetManager;
import android.content.res.Resources;
import android.view.LayoutInflater;
import android.database.DatabaseErrorHandler;
import android.database.sqlite.SQLiteDatabase;
import java.io.File;
import java.util.ArrayList;
import java.util.List;

/** Android 10 public resource API. The host keeps its installed package identity. */
final class GuestResourceContext extends ContextWrapper {
    private final Resources resources;
    private final ClassLoader loader;
    private final String owner;
    private final String resourcePackage;
    private final Resources.Theme theme;
    private Application app;
    private LayoutInflater inflater;

    GuestResourceContext(Context host,String owner,List<File> parts,ClassLoader loader)
            throws PackageManager.NameNotFoundException {
        super(host);
        if(parts.isEmpty())throw new IllegalStateException("No guest resource archives");
        this.owner=owner;this.loader=loader;
        PackageManager pm=host.getPackageManager();
        File base=parts.get(0);
        PackageInfo archive=pm.getPackageArchiveInfo(base.getAbsolutePath(),PackageManager.GET_META_DATA);
        if(archive==null||archive.applicationInfo==null)throw new IllegalStateException("Cannot read guest APK metadata");
        ApplicationInfo info=new ApplicationInfo(archive.applicationInfo);
        resourcePackage=archive.packageName;
        info.sourceDir=base.getAbsolutePath();
        info.publicSourceDir=info.sourceDir;
        ArrayList<String> splits=new ArrayList<>();
        for(int i=1;i<parts.size();i++)splits.add(parts.get(i).getAbsolutePath());
        info.splitSourceDirs=splits.toArray(new String[0]);
        info.splitPublicSourceDirs=info.splitSourceDirs.clone();
        resources=pm.getResourcesForApplication(info);
        theme=resources.newTheme();
        if(info.theme!=0)theme.applyStyle(info.theme,true);
        String probe="millie".equals(owner)?"app_name":"google_app_id";
        int id=resources.getIdentifier(probe,"string",resourcePackage);
        if(id==0)throw new IllegalStateException("Guest resource namespace probe failed "+owner+" "+probe);
        if(!resourcePackage.equals(resources.getResourcePackageName(id)))throw new IllegalStateException("Unexpected resource namespace");
        resources.getString(id);
        android.util.Log.i("ReaderGuest","API29_PUBLIC_GUEST_RESOURCE_OK owner="+owner+" resourcePackage="+resourcePackage+" id="+Integer.toHexString(id));
    }
    void bind(Application original){if(app!=null||original==null)throw new IllegalStateException("Guest app already bound");app=original;}
    @Override public Context getApplicationContext(){return app==null?this:app;}
    @Override public Resources getResources(){return resources;}
    @Override public AssetManager getAssets(){return resources.getAssets();}
    @Override public ClassLoader getClassLoader(){return loader;}
    @Override public Resources.Theme getTheme(){return theme;}
    @Override public void setTheme(int id){theme.applyStyle(id,true);}
    @Override public Object getSystemService(String name){
        if(LAYOUT_INFLATER_SERVICE.equals(name)){
            if(inflater==null)inflater=((LayoutInflater)super.getSystemService(name)).cloneInContext(this);
            return inflater;
        }
        return super.getSystemService(name);
    }
    private File dir(File root,String leaf){
        File f=new File(root,"reader-modules/"+owner+"/"+leaf);
        if(!f.isDirectory()&&!f.mkdirs())throw new IllegalStateException("Cannot create guest directory");
        return f;
    }
    @Override public File getFilesDir(){return dir(super.getFilesDir(),"files");}
    @Override public File getCacheDir(){return dir(super.getCacheDir(),"cache");}
    @Override public File getNoBackupFilesDir(){return dir(super.getNoBackupFilesDir(),"no-backup");}
    @Override public File getCodeCacheDir(){return dir(super.getCodeCacheDir(),"code");}
    @Override public SharedPreferences getSharedPreferences(String n,int mode){return super.getSharedPreferences("reader-"+owner+"-"+n,mode);}
    @Override public File getDatabasePath(String n){
        File root=dir(super.getFilesDir(),"db");
        File f=new File(n);
        if(f.isAbsolute()) {
            try {
                String path=f.getCanonicalPath(),base=root.getCanonicalPath(),noBackup=getNoBackupFilesDir().getCanonicalPath();
                if(path.startsWith(base+File.separator)||path.startsWith(noBackup+File.separator))return f;
            }catch(java.io.IOException ignored){}
            throw new IllegalArgumentException("Guest DB path outside its storage");
        }
        if(n.contains("/")||n.contains("\\")||n.equals(".."))throw new IllegalArgumentException("Invalid database name");
        return new File(root,n);
    }
    @Override public SQLiteDatabase openOrCreateDatabase(String n,int mode,SQLiteDatabase.CursorFactory factory){
        return openOrCreateDatabase(n,mode,factory,null);
    }
    @Override public SQLiteDatabase openOrCreateDatabase(String n,int mode,SQLiteDatabase.CursorFactory factory,DatabaseErrorHandler error){
        int flags=SQLiteDatabase.CREATE_IF_NECESSARY;
        if((mode&MODE_ENABLE_WRITE_AHEAD_LOGGING)!=0)flags|=SQLiteDatabase.ENABLE_WRITE_AHEAD_LOGGING;
        return SQLiteDatabase.openDatabase(getDatabasePath(n).getPath(),factory,flags,error);
    }
}
