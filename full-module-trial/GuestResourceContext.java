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
        long init=GuestTrace.begin("Context.<init>","owner="+owner+" parts="+parts.toString()+" loader="+GuestTrace.type(loader));
        PackageManager pm=GuestTrace.call("host.getPackageManager","",host::getPackageManager);
        File base=parts.get(0);
        PackageInfo archive=GuestTrace.call("PackageManager.getPackageArchiveInfo","file="+base.getAbsolutePath()+" flags="+PackageManager.GET_META_DATA,()->pm.getPackageArchiveInfo(base.getAbsolutePath(),PackageManager.GET_META_DATA));
        if(archive==null||archive.applicationInfo==null)throw new IllegalStateException("Cannot read guest APK metadata");
        ApplicationInfo info=new ApplicationInfo(archive.applicationInfo);
        resourcePackage=archive.packageName;
        info.sourceDir=base.getAbsolutePath();
        info.publicSourceDir=info.sourceDir;
        ArrayList<String> splits=new ArrayList<>();
        for(int i=1;i<parts.size();i++)splits.add(parts.get(i).getAbsolutePath());
        info.splitSourceDirs=splits.toArray(new String[0]);
        info.splitPublicSourceDirs=info.splitSourceDirs.clone();
        long resourceCall=GuestTrace.begin("PackageManager.getResourcesForApplication",GuestTrace.applicationInfo(info));
        try { resources=pm.getResourcesForApplication(info); GuestTrace.end(resourceCall,"PackageManager.getResourcesForApplication",resources); }
        catch(PackageManager.NameNotFoundException|RuntimeException|Error e){GuestTrace.fail(resourceCall,"PackageManager.getResourcesForApplication",e);throw e;}
        theme=GuestTrace.call("Resources.newTheme","",resources::newTheme);
        if(info.theme!=0)theme.applyStyle(info.theme,true);
        String probe="millie".equals(owner)?"app_name":"google_app_id";
        int id=GuestTrace.call("Resources.getIdentifier","name="+probe+" package="+resourcePackage,()->resources.getIdentifier(probe,"string",resourcePackage));
        if(id==0)throw new IllegalStateException("Guest resource namespace probe failed "+owner+" "+probe);
        if(!resourcePackage.equals(resources.getResourcePackageName(id)))throw new IllegalStateException("Unexpected resource namespace");
        long probeCall=GuestTrace.begin("Resources.getString","id=0x"+Integer.toHexString(id));
        try { String value=resources.getString(id); GuestTrace.end(probeCall,"Resources.getString","millie".equals(owner)?value:"[REDACTED non-public configuration value]"); }
        catch(RuntimeException|Error e){GuestTrace.fail(probeCall,"Resources.getString",e);throw e;}
        GuestTrace.end(init,"Context.<init>",this);
        android.util.Log.i("ReaderGuest","API29_PUBLIC_GUEST_RESOURCE_OK owner="+owner+" resourcePackage="+resourcePackage+" id="+Integer.toHexString(id));
    }
    void bind(Application original){long t=GuestTrace.begin("Context.bind","application="+GuestTrace.type(original));if(app!=null||original==null){IllegalStateException e=new IllegalStateException("Guest app already bound");GuestTrace.fail(t,"Context.bind",e);throw e;}app=original;GuestTrace.end(t,"Context.bind",app);}
    @Override public Context getApplicationContext(){return GuestTrace.call("Context.getApplicationContext","bound="+(app!=null),()->app==null?this:app);}
    @Override public Resources getResources(){return GuestTrace.call("Context.getResources","",()->resources);}
    @Override public AssetManager getAssets(){return GuestTrace.call("Context.getAssets","",resources::getAssets);}
    @Override public ClassLoader getClassLoader(){return GuestTrace.call("Context.getClassLoader","",()->loader);}
    @Override public Resources.Theme getTheme(){return GuestTrace.call("Context.getTheme","",()->theme);}
    @Override public void setTheme(int id){GuestTrace.call("Context.setTheme","id=0x"+Integer.toHexString(id),()->{theme.applyStyle(id,true);return null;});}
    @Override public String getPackageName(){return GuestTrace.call("Context.getPackageName","",super::getPackageName);}
    @Override public ApplicationInfo getApplicationInfo(){return GuestTrace.call("Context.getApplicationInfo","",super::getApplicationInfo);}
    @Override public PackageManager getPackageManager(){return GuestTrace.call("Context.getPackageManager","",super::getPackageManager);}
    @Override public String getPackageCodePath(){return GuestTrace.call("Context.getPackageCodePath","",super::getPackageCodePath);}
    @Override public String getPackageResourcePath(){return GuestTrace.call("Context.getPackageResourcePath","",super::getPackageResourcePath);}
    @Override public android.content.ContentResolver getContentResolver(){return GuestTrace.call("Context.getContentResolver","",super::getContentResolver);}
    @Override public Object getSystemService(String name){
        return GuestTrace.call("Context.getSystemService","service="+GuestTrace.serviceName(name),()->{
        if(LAYOUT_INFLATER_SERVICE.equals(name)){
            if(inflater==null)inflater=((LayoutInflater)super.getSystemService(name)).cloneInContext(this);
            return inflater;
        }
        return super.getSystemService(name);
        });
    }
    private File dir(File root,String leaf){
        File f=new File(root,"reader-modules/"+owner+"/"+leaf);
        if(!f.isDirectory()&&!f.mkdirs())throw new IllegalStateException("Cannot create guest directory");
        return f;
    }
    @Override public File getFilesDir(){return GuestTrace.call("Context.getFilesDir","",()->dir(super.getFilesDir(),"files"));}
    @Override public File getCacheDir(){return GuestTrace.call("Context.getCacheDir","",()->dir(super.getCacheDir(),"cache"));}
    @Override public File getNoBackupFilesDir(){return GuestTrace.call("Context.getNoBackupFilesDir","",()->dir(super.getNoBackupFilesDir(),"no-backup"));}
    @Override public File getCodeCacheDir(){return GuestTrace.call("Context.getCodeCacheDir","",()->dir(super.getCodeCacheDir(),"code"));}
    @Override public SharedPreferences getSharedPreferences(String n,int mode){return GuestTrace.call("Context.getSharedPreferences","mode="+mode+" nameLength="+(n==null?-1:n.length()),()->super.getSharedPreferences("reader-"+owner+"-"+n,mode));}
    @Override public File getDatabasePath(String n){
        return GuestTrace.call("Context.getDatabasePath","nameLength="+(n==null?-1:n.length()),()->{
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
        });
    }
    @Override public SQLiteDatabase openOrCreateDatabase(String n,int mode,SQLiteDatabase.CursorFactory factory){
        return openOrCreateDatabase(n,mode,factory,null);
    }
    @Override public SQLiteDatabase openOrCreateDatabase(String n,int mode,SQLiteDatabase.CursorFactory factory,DatabaseErrorHandler error){
        int flags=SQLiteDatabase.CREATE_IF_NECESSARY;
        if((mode&MODE_ENABLE_WRITE_AHEAD_LOGGING)!=0)flags|=SQLiteDatabase.ENABLE_WRITE_AHEAD_LOGGING;
        final int openFlags=flags;
        return GuestTrace.call("Context.openOrCreateDatabase","mode="+mode+" flags="+openFlags,()->SQLiteDatabase.openDatabase(getDatabasePath(n).getPath(),factory,openFlags,error));
    }
}

/** Non-invasive boundary trace. Never emit credentials, database contents, tokens or arbitrary strings. */
final class GuestTrace {
    private static final java.util.concurrent.atomic.AtomicLong SEQ=new java.util.concurrent.atomic.AtomicLong();
    private static final java.util.concurrent.ConcurrentHashMap<Long,Long> START=new java.util.concurrent.ConcurrentHashMap<>();
    static String type(Object o){return o==null?"null":o.getClass().getName();}
    static long begin(String fn,String input){
        long id=SEQ.incrementAndGet();
        if(id<=1500){START.put(id,android.os.SystemClock.elapsedRealtimeNanos());android.util.Log.i("ReaderGuest","INIT_TRACE seq="+id+" tid="+android.os.Process.myTid()+" ENTER "+fn+" "+input);}
        return id;
    }
    static String applicationInfo(ApplicationInfo i){
        if(i==null)return "null";
        return "ApplicationInfo package="+i.packageName+" class="+i.className
            +" uid="+i.uid+" targetSdk="+i.targetSdkVersion+" minSdk="+i.minSdkVersion
            +" flags=0x"+Integer.toHexString(i.flags)
            +" sourceDir="+i.sourceDir+" publicSourceDir="+i.publicSourceDir
            +" dataDir="+i.dataDir+" nativeLibraryDir="+i.nativeLibraryDir
            +" splitSourceDirs="+java.util.Arrays.toString(i.splitSourceDirs)
            +" splitPublicSourceDirs="+java.util.Arrays.toString(i.splitPublicSourceDirs);
    }
    static String serviceName(String n){return n==null?"null":n.matches("[a-z_.]{1,64}")?n:"[nonstandard name redacted]";}
    static boolean publicPathCall(String fn){
        return fn.equals("Context.getPackageCodePath")||fn.equals("Context.getPackageResourcePath")
            ||fn.equals("Context.getFilesDir")||fn.equals("Context.getCacheDir")
            ||fn.equals("Context.getNoBackupFilesDir")||fn.equals("Context.getCodeCacheDir");
    }
    static void end(long id,String fn,Object value){
        Long start=START.remove(id);if(start==null)return;
        String result=type(value);
        if(value instanceof Integer)result=String.valueOf(value);
        else if(value instanceof ApplicationInfo)result=applicationInfo((ApplicationInfo)value);
        else if(value instanceof PackageInfo){PackageInfo info=(PackageInfo)value;result="PackageInfo package="+info.packageName+" versionName="+info.versionName+" versionCode="+info.getLongVersionCode()+" "+applicationInfo(info.applicationInfo);}
        else if(value instanceof File && publicPathCall(fn)){File f=(File)value;result="File path="+f.getAbsolutePath();}
        else if(value instanceof String && (fn.equals("Context.getPackageName")||fn.equals("Resources.getString")||publicPathCall(fn)))result=(String)value;
        else if(value instanceof String)result="String length="+((String)value).length();
        else if(value!=null)result=result+" identity=0x"+Integer.toHexString(System.identityHashCode(value));
        android.util.Log.i("ReaderGuest","INIT_TRACE seq="+id+" EXIT "+fn+" result="+result+" us="+((android.os.SystemClock.elapsedRealtimeNanos()-start)/1000));
    }
    static void fail(long id,String fn,Throwable e){
        Long start=START.remove(id);if(start==null)return;
        android.util.Log.e("ReaderGuest","INIT_TRACE seq="+id+" THROW "+fn+" type="+e.getClass().getName()+" us="+((android.os.SystemClock.elapsedRealtimeNanos()-start)/1000));
    }
    static <T> T call(String fn,String in,java.util.function.Supplier<T> function){
        long t=begin(fn,in);
        try {T result=function.get();end(t,fn,result);return result;}
        catch(RuntimeException|Error e){fail(t,fn,e);throw e;}
    }
}
