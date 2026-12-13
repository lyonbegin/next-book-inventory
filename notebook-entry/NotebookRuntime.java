package kr.reader.unified;

import android.app.Application;
import android.content.Context;
import android.content.ContextWrapper;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.res.AssetManager;
import android.content.res.Resources;
import android.os.Bundle;
import android.util.Log;
import android.view.LayoutInflater;
import dalvik.system.DexClassLoader;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;

/** Separate process for the already visually modified module. No package/signature impersonation. */
public final class NotebookRuntime {
    public static final String ENTRY="com.google.android.apps.labs.language.tailwind.MainActivityDev";
    public static final String APP="com.google.android.apps.labs.language.tailwind.ApplicationDev";
    public static final String TAG="NOTEBOOK_ENTRY";
    static ApplicationInfo hostInfo;
    static final String PREFIX="assets/modules/notebook/";
    static Loader loader;
    static List<File> parts;
    static File nativeDir;
    static Resources resources;
    static ApplicationInfo archiveInfo;
    static boolean isNotebook(){String p=Application.getProcessName();return p!=null&&p.endsWith(":notebook");}
    static void recordHost(ApplicationInfo a){hostInfo=a;}
    static File mkdir(File f)throws IOException{if(!f.isDirectory()&&!f.mkdirs())throw new IOException("mkdir "+f);return f;}
    static void copy(InputStream in,File f)throws IOException{
        if(f.exists()&&!f.delete())throw new IOException("replace "+f);
        try(FileOutputStream o=new FileOutputStream(f)){
            if(!f.setReadOnly())throw new IOException("seal "+f);
            byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)o.write(b,0,n);
        }
    }
    static String digest(File f)throws Exception{
        MessageDigest md=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)md.update(b,0,n);}
        StringBuilder s=new StringBuilder();for(byte x:md.digest())s.append(String.format(Locale.ROOT,"%02x",x&255));return s.toString();
    }
    static final class Loader extends DexClassLoader {
        Loader(String d,String c,String n){super(d,c,n,Object.class.getClassLoader());}
        @Override protected synchronized Class<?> loadClass(String name,boolean resolve)throws ClassNotFoundException{
            if(name.equals("kr.reader.unified.NotebookRuntime"))return NotebookRuntime.class;
            return super.loadClass(name,resolve);
        }
    }
    public static synchronized ClassLoader prepare(){
        if(loader!=null)return loader;
        if(!isNotebook()||hostInfo==null)throw new IllegalStateException("Notebook process/host metadata missing");
        try {
            File root=mkdir(new File(hostInfo.dataDir,"files/modules/notebook-runtime"));
            nativeDir=mkdir(new File(root,"arm64-native"));
            parts=new ArrayList<>();
            try(ZipFile host=new ZipFile(hostInfo.sourceDir);
                BufferedReader r=new BufferedReader(new InputStreamReader(host.getInputStream(host.getEntry(PREFIX+"parts.tsv")),"UTF-8"))){
                String line;
                while((line=r.readLine())!=null){
                    String[] a=line.split("\\t",-1);
                    if(a.length!=2||!a[0].matches("[A-Za-z0-9_.-]+\\.apk")||!a[1].matches("[a-f0-9]{64}"))throw new IOException("bad inventory");
                    File f=new File(root,a[1]+"-"+a[0]);
                    if(!f.exists())try(InputStream in=host.getInputStream(host.getEntry(PREFIX+a[0]))){copy(in,f);}
                    if(!digest(f).equals(a[1]))throw new IOException("hash mismatch "+a[0]);parts.add(f);
                }
            }
            if(parts.size()!=3)throw new IOException("parts count");
            Set<String> libNames=new HashSet<>();
            for(File f:parts)try(ZipFile z=new ZipFile(f)){
                Enumeration<? extends ZipEntry> it=z.entries();while(it.hasMoreElements()){
                    ZipEntry e=it.nextElement();String n=e.getName();
                    if(!n.matches("lib/arm64-v8a/lib[A-Za-z0-9_.+-]+\\.so"))continue;
                    String name=n.substring(n.lastIndexOf('/')+1);
                    if(!libNames.add(name))throw new IOException("duplicate lib "+name);
                    try(InputStream in=z.getInputStream(e)){copy(in,new File(nativeDir,name));}
                }
            }
            if(libNames.size()!=6)throw new IOException("library count "+libNames);
            StringJoiner dex=new StringJoiner(File.pathSeparator);for(File f:parts)dex.add(f.getAbsolutePath());
            loader=new Loader(dex.toString(),mkdir(new File(root,"code")).getAbsolutePath(),nativeDir.getAbsolutePath());
            Log.i(TAG,"MODULE_LOADER_READY process="+Application.getProcessName());
            return loader;
        }catch(Exception e){throw new IllegalStateException("Notebook staging",e);}
    }
    public static synchronized Context wrap(Context base) {
        prepare();
        try {
            if(resources==null){
                PackageInfo pi=base.getPackageManager().getPackageArchiveInfo(parts.get(0).getAbsolutePath(),PackageManager.GET_META_DATA);
                if(pi==null||pi.applicationInfo==null)throw new IOException("archive metadata unavailable");
                archiveInfo=new ApplicationInfo(pi.applicationInfo);
                archiveInfo.sourceDir=archiveInfo.publicSourceDir=parts.get(0).getAbsolutePath();
                archiveInfo.splitSourceDirs=new String[]{parts.get(1).getAbsolutePath(),parts.get(2).getAbsolutePath()};
                archiveInfo.splitPublicSourceDirs=archiveInfo.splitSourceDirs;
                resources=base.getPackageManager().getResourcesForApplication(archiveInfo);
            }
            Log.i(TAG,"MODULE_CONTEXT_READY identity="+base.getPackageName());
            return new ModuleViewContext(base);
        }catch(Exception e){throw new IllegalStateException("Notebook resources",e);}
    }
    /** Resolve this isolated module's declared SDK configuration, not the host's
     * package-wide configuration. The SDK still compares the returned value to its
     * own compiled expectation and performs the remaining device/identity checks. */
    public static synchronized int readModuleGmsVersion(Bundle installedMetadata, String key) {
        if (!isNotebook() || archiveInfo == null || !"com.google.android.gms.version".equals(key))
            throw new IllegalStateException("Invalid module SDK configuration lookup");
        if (archiveInfo.metaData == null || !(archiveInfo.metaData.get(key) instanceof Integer))
            throw new IllegalStateException("Module SDK version missing from archive manifest");
        int declared = archiveInfo.metaData.getInt(key);
        int host = installedMetadata == null ? 0 : installedMetadata.getInt(key);
        Log.i(TAG, "MODULE_GMS_MANIFEST host=" + host + " module=" + declared);
        return declared;
    }
    static final class ModuleViewContext extends ContextWrapper {
        final Resources.Theme theme;
        LayoutInflater inflater;
        ModuleViewContext(Context base){super(base);theme=resources.newTheme();}
        @Override public Resources getResources(){return resources;}
        @Override public AssetManager getAssets(){return resources.getAssets();}
        @Override public ClassLoader getClassLoader(){return loader;}
        @Override public Resources.Theme getTheme(){return theme;}
        @Override public void setTheme(int id){theme.applyStyle(id,true);}
        @Override public Context createConfigurationContext(android.content.res.Configuration c){return new ModuleViewContext(super.createConfigurationContext(c));}
        @Override public ApplicationInfo getApplicationInfo(){
            // Only archive resource/file locations. Package name, UID and signing identity stay the installed host.
            ApplicationInfo a=new ApplicationInfo(super.getApplicationInfo());
            a.sourceDir=a.publicSourceDir=archiveInfo.sourceDir;
            a.splitSourceDirs=archiveInfo.splitSourceDirs; a.splitPublicSourceDirs=archiveInfo.splitPublicSourceDirs;
            a.nativeLibraryDir=nativeDir.getAbsolutePath();
            a.metaData=a.metaData==null?new Bundle():new Bundle(a.metaData);
            if(archiveInfo.metaData!=null){
                for(String k:archiveInfo.metaData.keySet())if(k.startsWith("io.flutter.")){
                    Object v=archiveInfo.metaData.get(k);
                    if(v instanceof String)a.metaData.putString(k,(String)v);
                    else if(v instanceof Boolean)a.metaData.putBoolean(k,(Boolean)v);
                }
            }
            Log.i(TAG,"FLUTTER_MODULE_CONFIGURATION nativeDir="+a.nativeLibraryDir+" assets="+a.metaData.getString("io.flutter.embedding.engine.loader.FlutterLoader.flutter-assets-dir")+" aot="+a.metaData.getString("io.flutter.embedding.engine.loader.FlutterLoader.aot-shared-library-name"));
            return a;
        }
        @Override public Object getSystemService(String name){
            if(LAYOUT_INFLATER_SERVICE.equals(name)){
                if(inflater==null)inflater=((LayoutInflater)super.getSystemService(name)).cloneInContext(this);return inflater;
            }
            return super.getSystemService(name);
        }
        File privateDir(File base,String n){try{return mkdir(new File(base,"notebook-module/"+n));}catch(IOException e){throw new IllegalStateException(e);}}
        @Override public File getFilesDir(){return privateDir(super.getFilesDir(),"files");}
        @Override public File getCacheDir(){return privateDir(super.getCacheDir(),"cache");}
        @Override public File getCodeCacheDir(){return privateDir(super.getCodeCacheDir(),"code");}
        @Override public File getNoBackupFilesDir(){return privateDir(super.getNoBackupFilesDir(),"no-backup");}
        @Override public android.content.SharedPreferences getSharedPreferences(String n,int mode){return super.getSharedPreferences("notebook-"+n,mode);}
    }
}
