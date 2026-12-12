package kr.reader.unified;

import android.content.Context;
import android.app.Application;
import android.os.Build;
import android.os.Process;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;

/** Verifies and stages every original APK part and the process-compatible native libraries. */
public final class ModuleFiles {
    public final String owner;
    public final List<File> apks;
    public final File nativeDirectory;
    public final ClassLoader loader;
    private ModuleFiles(String owner, List<File> apks, File nativeDirectory, ClassLoader loader) {
        this.owner=owner;this.apks=Collections.unmodifiableList(apks);
        this.nativeDirectory=nativeDirectory;this.loader=loader;
    }
    // The secondary process already verified its split hashes and staged native libraries.
    static ModuleFiles stagedGuest(String owner,List<File> parts,File nativeDir,ClassLoader loader){
        if(!("millie".equals(owner)||"willa".equals(owner))||parts.isEmpty()||loader==null)
            throw new IllegalArgumentException("Invalid guest module");
        return new ModuleFiles(owner,new ArrayList<>(parts),nativeDir,loader);
    }
    private static String digest(File file) throws Exception {
        MessageDigest md=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)) {
            byte[] buffer=new byte[65536];int count;
            while((count=in.read(buffer))!=-1)md.update(buffer,0,count);
        }
        StringBuilder result=new StringBuilder();
        for(byte value:md.digest())result.append(String.format(Locale.ROOT,"%02x",value&255));
        return result.toString();
    }
    private static byte[] digestStream(InputStream in) throws Exception {
        MessageDigest md=MessageDigest.getInstance("SHA-256");
        byte[] b=new byte[65536];int n;
        while((n=in.read(b))!=-1)md.update(b,0,n);
        return md.digest();
    }
    private static File mkdir(File dir) throws IOException {
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Cannot create "+dir);
        return dir;
    }
    public static ModuleFiles stage(Context host,String owner) throws Exception {
        if(!Arrays.asList("store","ebook","millie","willa").contains(owner))throw new IllegalArgumentException("Unknown module");
        String process=host.getPackageName();
        if(!process.equals(Application.getProcessName()))throw new IllegalStateException("Expected host main process "+process);
        File root=mkdir(new File(host.getFilesDir(),"modules/"+owner));
        List<File> parts=new ArrayList<>();
        try(BufferedReader reader=new BufferedReader(new InputStreamReader(host.getAssets().open("modules/"+owner+"/parts.tsv"),"UTF-8"))) {
            String row;
            while((row=reader.readLine())!=null) {
                String[] entry=row.split("\\t",-1);
                if(entry.length!=2||!entry[0].matches("[A-Za-z0-9_.-]+\\.apk")||!entry[1].matches("[a-f0-9]{64}"))
                    throw new IOException("Invalid APK inventory");
                File part=new File(root,entry[1]+"-"+entry[0]);
                if(!part.exists()) {
                    File temp=File.createTempFile("stage-",".apk",root);
                    try {
                        try(InputStream in=host.getAssets().open("modules/"+owner+"/"+entry[0]); FileOutputStream out=new FileOutputStream(temp)) {
                            if(!temp.setReadOnly())throw new IOException("Cannot seal code file");
                            byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)out.write(b,0,n);out.getFD().sync();
                        }
                        if(!entry[1].equals(digest(temp)))throw new IOException("Input hash mismatch");
                        if(!temp.renameTo(part))throw new IOException("Cannot commit APK");
                    } finally {temp.delete();}
                }
                if(!entry[1].equals(digest(part)))throw new IOException("Stored APK hash mismatch");
                parts.add(part);
            }
        }
        if(parts.isEmpty())throw new IOException("No APKs");
        return loadInstalled(host.getApplicationInfo(),owner,parts,host.getCodeCacheDir());
    }
    static ModuleFiles loadInstalled(android.content.pm.ApplicationInfo info,String owner,
                                     List<File> parts,File cacheRoot)throws Exception{
        boolean privateOverlay=false;
        Set<String> available=new HashSet<>();
        for(File part:parts)try(ZipFile zip=new ZipFile(part)) {
            Enumeration<? extends ZipEntry> entries=zip.entries();
            while(entries.hasMoreElements()) {
                String name=entries.nextElement().getName();
                if(name.matches("lib/[^/]+/[^/]+\\.so"))available.add(name.split("/")[1]);
            }
        }
        String abi=null;
        for(String candidate:(Process.is64Bit()?Build.SUPPORTED_64_BIT_ABIS:Build.SUPPORTED_32_BIT_ABIS))
            if(available.contains(candidate)){abi=candidate;break;}
        if(!available.isEmpty()&&abi==null)throw new IOException("No process-compatible native ABI: "+available);
        // Additional modules must never silently bind a same-name native library
        // from another owner. This gate preserves the working store/ebook path.
        if(abi!=null&&(owner.equals("millie")||owner.equals("willa"))) {
            try(ZipFile installed=new ZipFile(info.sourceDir)) {
                for(File part:parts)try(ZipFile moduleZip=new ZipFile(part)) {
                    Enumeration<? extends ZipEntry> es=moduleZip.entries();
                    while(es.hasMoreElements()) {
                        ZipEntry entry=es.nextElement();
                        String name=entry.getName();
                        if(!name.startsWith("lib/"+abi+"/")||!name.endsWith(".so"))continue;
                        ZipEntry existing=installed.getEntry(name);
                        if("millie".equals(owner)){
                            ZipEntry overlay=installed.getEntry("assets/modules/millie/native/"+name);
                            if(overlay!=null){existing=overlay;privateOverlay=true;}
                        }
                        if(existing==null)throw new IOException("Missing installed native dependency "+owner+" "+name);
                        try(InputStream want=moduleZip.getInputStream(entry);InputStream got=installed.getInputStream(existing)) {
                            if(!java.util.Arrays.equals(digestStream(want),digestStream(got)))
                                throw new IOException("Native owner collision "+owner+" "+name);
                        }
                    }
                }
            }
        }
        // Use Android's installed APK native library namespace rather than directly
        // extracting ARM64 machine code into app-private data on x86 translation.
        File nativeDir=new File(info.nativeLibraryDir);
        String installedNativePath=nativeDir.getAbsolutePath();
        if(abi!=null) installedNativePath+=File.pathSeparator+info.sourceDir+"!/lib/"+abi;
        if(privateOverlay)installedNativePath=info.sourceDir+"!/assets/modules/millie/native/lib/"+abi+File.pathSeparator+installedNativePath;
        android.util.Log.i("ReaderGuest","INSTALLED_NATIVE_PATH "+owner+" "+installedNativePath);
        android.util.Log.i("DUAL_INIT_TRIAL","EBOOK_NATIVE_PATH "+installedNativePath+" abi="+abi);
        StringBuilder path=new StringBuilder();for(File part:parts){if(path.length()>0)path.append(File.pathSeparator);path.append(part.getAbsolutePath());}
        if("millie".equals(owner)){
            ClassLoader platform=new dalvik.system.PathClassLoader(path.toString(),installedNativePath,Object.class.getClassLoader());
            return new ModuleFiles(owner,parts,nativeDir,platform);
        }
        File cache=mkdir(new File(cacheRoot,"modules/"+owner));
        return new ModuleFiles(owner,parts,nativeDir,new ModuleLoader(path.toString(),cache.getAbsolutePath(),installedNativePath));
    }
}
