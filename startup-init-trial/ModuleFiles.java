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
    public final ModuleLoader loader;
    private ModuleFiles(String owner, List<File> apks, File nativeDirectory, ModuleLoader loader) {
        this.owner=owner;this.apks=Collections.unmodifiableList(apks);
        this.nativeDirectory=nativeDirectory;this.loader=loader;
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
    private static File mkdir(File dir) throws IOException {
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Cannot create "+dir);
        return dir;
    }
    public static ModuleFiles stage(Context host,String owner) throws Exception {
        if(!owner.equals("store")&&!owner.equals("ebook"))throw new IllegalArgumentException("Unknown module");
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
        StringBuilder identity=new StringBuilder();for(File p:parts)identity.append(p.getName());
        MessageDigest md=MessageDigest.getInstance("SHA-256");
        StringBuilder key=new StringBuilder();for(byte b:md.digest(identity.toString().getBytes("UTF-8")))key.append(String.format(Locale.ROOT,"%02x",b&255));
        File nativeDir=mkdir(new File(root,"native/"+key+"/"+(abi==null?"none":abi)));
        Set<String> seen=new HashSet<>();
        if(abi!=null)for(File part:parts)try(ZipFile zip=new ZipFile(part)) {
            Enumeration<? extends ZipEntry> entries=zip.entries();
            while(entries.hasMoreElements()) {
                ZipEntry entry=entries.nextElement();String name=entry.getName();
                if(!name.startsWith("lib/"+abi+"/")||!name.endsWith(".so"))continue;
                String basename=name.substring(name.lastIndexOf('/')+1);
                if(!basename.matches("[A-Za-z0-9_.+-]+\\.so")||!seen.add(basename))throw new IOException("Ambiguous native entry "+name);
                File target=new File(nativeDir,basename);
                File temp=File.createTempFile("native-",".tmp",nativeDir);
                try {
                    try(InputStream in=zip.getInputStream(entry);FileOutputStream out=new FileOutputStream(temp)) {
                        byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)out.write(b,0,n);out.getFD().sync();
                    }
                    if(target.exists()) {
                        if(!digest(temp).equals(digest(target)))throw new IOException("Native library hash mismatch");
                    } else {
                        if(!temp.setReadOnly()||!temp.renameTo(target))throw new IOException("Cannot seal native library");
                    }
                }finally{temp.delete();}
            }
        }
        StringBuilder path=new StringBuilder();for(File part:parts){if(path.length()>0)path.append(File.pathSeparator);path.append(part.getAbsolutePath());}
        File cache=mkdir(new File(host.getCodeCacheDir(),"modules/"+owner));
        return new ModuleFiles(owner,parts,nativeDir,new ModuleLoader(path.toString(),cache.getAbsolutePath(),nativeDir.getAbsolutePath()));
    }
}
