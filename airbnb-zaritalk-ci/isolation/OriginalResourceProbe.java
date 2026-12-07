package kr.hitel.isolation;

import android.content.Context;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.content.res.loader.ResourcesLoader;
import android.content.res.loader.ResourcesProvider;
import android.os.ParcelFileDescriptor;
import android.util.Log;
import java.io.*;
import java.security.MessageDigest;

/** Read-only original base resource probe. Never loads or invokes original DEX. */
public final class OriginalResourceProbe {
    private OriginalResourceProbe() {}
    public static void inspect(Context context, String owner, String mode) throws Exception {
        String pkg;
        String expected;
        if ("airbnb".equals(owner)) {
            pkg="com.airbnb.android";
            expected="955ff99916be4b1d8c4292535834ecc078f3431b3330c78f065dbe7557d324e0";
        } else if ("zaritalk".equals(owner)) {
            pkg="com.callbus.zaritalk";
            expected="ad8ccb82f43c431172465bfc8106ccda1206df287f9ae420ed5ce0b97b7752ed";
        } else throw new IllegalArgumentException("Unknown owner");
        if (!android.app.Application.getProcessName().equals(context.getPackageName()+":"+owner))
            throw new IllegalStateException("Incorrect owner process");
        File dir=new File(context.getFilesDir(),"modules/"+owner);
        if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("module directory");
        File apk=new File(dir,"base.apk");
        if(!apk.exists()){
            File tmp=new File(dir,"base.apk.tmp");
            try(InputStream in=context.getAssets().open(owner+".apk"); OutputStream out=new FileOutputStream(tmp)){
                byte[] buf=new byte[65536];int n;while((n=in.read(buf))!=-1)out.write(buf,0,n);
            }
            if(!hash(tmp).equals(expected))throw new IOException("APK hash mismatch");
            if(!tmp.renameTo(apk))throw new IOException("module copy failed");
        }
        String pin="bad_hash".equals(mode)?String.join("",java.util.Collections.nCopies(64,"0")):expected;
        if(!hash(apk).equals(pin))throw new IOException("APK hash mismatch");
        Context ownerContext=context.createConfigurationContext(new Configuration(context.getResources().getConfiguration()));
        Resources res=ownerContext.getResources();
        ResourcesLoader loader=new ResourcesLoader();
        try(ParcelFileDescriptor fd=ParcelFileDescriptor.open(apk,ParcelFileDescriptor.MODE_READ_ONLY);
            ResourcesProvider provider=ResourcesProvider.loadFromApk(fd)){
            loader.addProvider(provider);
            res.addLoaders(loader);
            try(BufferedReader in=new BufferedReader(new InputStreamReader(context.getAssets().open(owner+"-resource-probe.tsv"),"UTF-8"))){
                int checked=0;String line;
                while((line=in.readLine())!=null){
                    String[] p=line.split("\t",3);
                    int id=(int)Long.parseLong(p[0],16);
                    String actual=res.getResourceName(id);
                    String want=pkg+":"+p[1]+"/"+p[2];
                    if(!want.equals(actual))throw new IllegalStateException("resource identity mismatch "+p[0]+" expected "+want+" actual "+actual);
                    checked++;
                }
                if(checked!=64)throw new IllegalStateException("sample count "+checked);
                Log.i("HUB_QA","ORIGINAL_RESOURCE_SAMPLE_PASS owner="+owner+" checked="+checked+" package="+pkg);
            } finally {
                res.removeLoaders(loader);
                loader.removeProvider(provider);
            }
        }
        if(!hash(apk).equals(expected))throw new IOException("APK bytes changed");
    }
    private static String hash(File f)throws Exception{
        MessageDigest d=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}
        StringBuilder s=new StringBuilder();for(byte b:d.digest())s.append(String.format("%02x",b&255));return s.toString();
    }
}
