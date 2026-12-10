package kr.reader.unified;

import android.app.Application;
import android.content.*;
import android.content.res.*;
import android.database.DatabaseErrorHandler;
import android.database.sqlite.SQLiteDatabase;
import android.view.LayoutInflater;
import java.io.*;

/** Module storage and resource context. Component routing is not implemented here. */
public final class ModuleContext extends ContextWrapper {
    private final ModuleFiles module;
    private final ModuleResources resources;
    private final Resources.Theme theme;
    private Application application;
    private LayoutInflater inflater;
    public ModuleContext(Context host,ModuleFiles module,ModuleResources resources,int themeId) {
        super(host);this.module=module;this.resources=resources;
        theme=resources.resources.newTheme();
        if(themeId!=0)theme.applyStyle(themeId,true);
    }
    public void bindApplication(Application app) {
        if(app==null||application!=null)throw new IllegalStateException("Application already bound or null");
        application=app;
    }
    @Override public Context getApplicationContext(){return application==null?this:application;}
    @Override public android.content.pm.ApplicationInfo getApplicationInfo(){
        return resources.resourceMetadata(super.getApplicationInfo());
    }
    @Override public Resources getResources(){return resources.resources;}
    @Override public AssetManager getAssets(){return resources.resources.getAssets();}
    @Override public ClassLoader getClassLoader(){return module.loader;}
    @Override public Resources.Theme getTheme(){return theme;}
    @Override public void setTheme(int id){theme.applyStyle(id,true);}
    @Override public Context createConfigurationContext(Configuration override) {
        ModuleContext adjusted=new ModuleContext(super.createConfigurationContext(override),module,resources,0);
        if(application!=null)adjusted.bindApplication(application);
        adjusted.theme.setTo(theme);
        android.util.Log.i("DUAL_INIT_TRIAL","EBOOK_CONFIGURATION_CONTEXT_PRESERVED");
        return adjusted;
    }
    @Override public Object getSystemService(String name) {
        if(LAYOUT_INFLATER_SERVICE.equals(name)) {
            if(inflater==null)inflater=((LayoutInflater)super.getSystemService(name)).cloneInContext(this);
            return inflater;
        }
        return super.getSystemService(name);
    }
    private File directory(File base,String type) {
        File result=new File(base,"module-data/"+module.owner+"/"+type);
        if(!result.isDirectory()){ result.mkdirs(); if(!result.isDirectory())throw new IllegalStateException("Cannot create module directory: "+result); }
        return result;
    }
    private static String filename(String name) {
        if(name==null||name.isEmpty()||name.equals(".")||name.equals("..")||name.contains("/")||name.contains("\\"))throw new IllegalArgumentException("Expected filename");
        return name;
    }
    @Override public File getFilesDir(){return directory(super.getFilesDir(),"files");}
    @Override public File getCacheDir(){return directory(super.getCacheDir(),"cache");}
    @Override public File getCodeCacheDir(){return directory(super.getCodeCacheDir(),"code");}
    @Override public File getNoBackupFilesDir(){return directory(super.getNoBackupFilesDir(),"no-backup");}
    @Override public File getDir(String name,int mode) {
        if(mode!=MODE_PRIVATE)throw new IllegalArgumentException("Private storage only");
        return directory(super.getFilesDir(),"dirs/"+filename(name));
    }
    @Override public File getFileStreamPath(String name){return new File(getFilesDir(),filename(name));}
    @Override public FileInputStream openFileInput(String name)throws FileNotFoundException{return new FileInputStream(getFileStreamPath(name));}
    @Override public FileOutputStream openFileOutput(String name,int mode)throws FileNotFoundException{
        if(mode!=MODE_PRIVATE&&mode!=MODE_APPEND)throw new IllegalArgumentException("Unsupported file mode");
        return new FileOutputStream(getFileStreamPath(name),mode==MODE_APPEND);
    }
    @Override public boolean deleteFile(String name){return getFileStreamPath(name).delete();}
    @Override public String[] fileList(){String[] names=getFilesDir().list();return names==null?new String[0]:names;}
    @Override public File getDatabasePath(String name) {
        if(name==null||name.isEmpty())throw new IllegalArgumentException("Expected database name");
        File databaseDir=directory(super.getFilesDir(),"databases");
        File requested=new File(name);
        if(!requested.isAbsolute())return new File(databaseDir,filename(name));
        // Room/WorkManager pass a complete path under getNoBackupFilesDir().
        // Permit only the actual module-specific roots; reject host and other-module paths.
        try {
            File canonical=requested.getCanonicalFile();
            File noBackup=getNoBackupFilesDir().getCanonicalFile();
            File dbRoot=databaseDir.getCanonicalFile();
            String path=canonical.getPath();
            if(!path.startsWith(noBackup.getPath()+File.separator)&&
               !path.startsWith(dbRoot.getPath()+File.separator))
                throw new IllegalArgumentException("Database path outside module storage");
            android.util.Log.i("DUAL_INIT_TRIAL","EBOOK_MODULE_DATABASE_PATH_ACCEPTED");
            return canonical;
        } catch(IOException e) {
            throw new IllegalArgumentException("Cannot resolve module database path",e);
        }
    }
    @Override public SQLiteDatabase openOrCreateDatabase(String name,int mode,SQLiteDatabase.CursorFactory factory){return openOrCreateDatabase(name,mode,factory,null);}
    @Override public SQLiteDatabase openOrCreateDatabase(String name,int mode,SQLiteDatabase.CursorFactory factory,DatabaseErrorHandler errors){
        int allowed=MODE_ENABLE_WRITE_AHEAD_LOGGING|MODE_NO_LOCALIZED_COLLATORS;
        if((mode&~allowed)!=0)throw new IllegalArgumentException("Unsupported database mode");
        int flags=SQLiteDatabase.CREATE_IF_NECESSARY;
        if((mode&MODE_ENABLE_WRITE_AHEAD_LOGGING)!=0)flags|=SQLiteDatabase.ENABLE_WRITE_AHEAD_LOGGING;
        if((mode&MODE_NO_LOCALIZED_COLLATORS)!=0)flags|=SQLiteDatabase.NO_LOCALIZED_COLLATORS;
        return SQLiteDatabase.openDatabase(getDatabasePath(name).getPath(),factory,flags,errors);
    }
    @Override public boolean deleteDatabase(String name){return SQLiteDatabase.deleteDatabase(getDatabasePath(name));}
    @Override public String[] databaseList(){String[] names=directory(super.getFilesDir(),"databases").list();return names==null?new String[0]:names;}
    private String preference(String name){return "module-"+module.owner+"-"+filename(name);}
    @Override public SharedPreferences getSharedPreferences(String name,int mode){return super.getSharedPreferences(preference(name),mode);}
    @Override public boolean deleteSharedPreferences(String name){return super.deleteSharedPreferences(preference(name));}
}

