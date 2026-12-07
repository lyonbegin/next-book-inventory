package kr.hitel.isolation;

import android.app.Activity;
import android.app.Application;
import android.app.Service;
import android.content.Intent;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.content.res.loader.ResourcesLoader;
import android.content.res.loader.ResourcesProvider;
import android.os.Bundle;
import android.os.IBinder;
import android.os.ParcelFileDescriptor;
import android.util.Log;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public class OriginalOwnerProbe extends Service {
    private static final String TAG="ORIGINAL_OWNER";
    public static final class Store extends OriginalOwnerProbe { }
    public static final class Ebook extends OriginalOwnerProbe { }
    public static final class Launcher extends Activity {
        @Override public void onCreate(Bundle state) {
            super.onCreate(state);
            String owner=getIntent().getStringExtra("owner");
            if (!"store".equals(owner) && !"ebook".equals(owner)) {
                Log.e(TAG,"INVALID_OWNER"); finish(); return;
            }
            startService(new Intent(this,"store".equals(owner)?Store.class:Ebook.class));
            finish();
        }
    }
    @Override public IBinder onBind(Intent intent){return null;}
    @Override public int onStartCommand(Intent intent,int flags,int startId){
        final String owner=this instanceof Store?"store":"ebook";
        new Thread(()->{
            try { probe(owner); }
            catch(Throwable t){Log.e(TAG,"OWNER_FAIL "+owner,t);}
            finally { stopSelf(startId); }
        },"original-"+owner).start();
        return START_NOT_STICKY;
    }
    private List<String> readLines(String path) throws IOException{
        List<String> result=new ArrayList<>();
        try(BufferedReader in=new BufferedReader(new InputStreamReader(getAssets().open(path), StandardCharsets.UTF_8))){
            String line; while((line=in.readLine())!=null) if(!line.isEmpty()) result.add(line);
        }
        return result;
    }
    private void probe(String owner) throws Exception {
        File dir=new File(getFilesDir(),"capsules/"+owner);
        if(!dir.isDirectory()&&!dir.mkdirs()) throw new IOException("mkdir");
        List<CapsuleRuntime.Part> parts=new ArrayList<>();
        for(String row:readLines(owner+"/parts.tsv")){
            String[] fields=row.split("\\t",-1);
            CapsuleRuntime.Part part=new CapsuleRuntime.Part(fields[0],fields[1]);
            File dst=new File(dir,part.filename);
            if(!dst.exists()){
                try(InputStream in=getAssets().open(owner+"/"+part.filename);
                    FileOutputStream out=new FileOutputStream(dst)){
                    if(!dst.setReadOnly())throw new IOException("readonly");
                    byte[] buf=new byte[1024*1024];int n;
                    while((n=in.read(buf))!=-1)out.write(buf,0,n);
                    out.getFD().sync();
                }catch(Throwable t){dst.delete();throw t;}
            }
            parts.add(part);
        }
        Set<String> names=new HashSet<>(readLines(owner+"/classes.txt"));
        OwnedDexClassLoader loader=CapsuleRuntime.open(this,owner,parts,names);
        Log.i(TAG,"ORIGINAL_DEX_OPEN "+owner+" process="+Application.getProcessName()+" classes="+names.size()+" parts="+parts.size());
        String shared=readLines("shared-class.txt").get(0);
        Class<?> c=Class.forName(shared,false,loader);
        if(c.getClassLoader()!=loader)throw new IllegalStateException("wrong shared class owner");
        Log.i(TAG,"ORIGINAL_SHARED_CLASS_PASS "+owner+" "+c.getName());
        String entry=readLines(owner+"/entry.txt").get(0);
        Class<?> activity=Class.forName(entry,false,loader);
        if(activity.getClassLoader()!=loader||!Activity.class.isAssignableFrom(activity))
            throw new IllegalStateException("wrong original Activity class");
        Log.i(TAG,"ORIGINAL_ACTIVITY_TYPE_PASS "+owner+" "+activity.getName());
        String[] resource=readLines(owner+"/resource.txt").get(0).split("\\t",-1);
        Resources resources=createConfigurationContext(new Configuration(getResources().getConfiguration())).getResources();
        ResourcesLoader rl=new ResourcesLoader();
        List<ResourcesProvider> providers=new ArrayList<>();
        for(CapsuleRuntime.Part part:parts){
            try(ParcelFileDescriptor fd=ParcelFileDescriptor.open(new File(dir,part.filename),ParcelFileDescriptor.MODE_READ_ONLY)){
                ResourcesProvider provider=ResourcesProvider.loadFromApk(fd);
                providers.add(provider);
                rl.addProvider(provider);
            }
        }
        resources.addLoaders(rl);
        try{
            int id=resources.getIdentifier(resource[2],resource[1],resource[0]);
            if(id==0)throw new Resources.NotFoundException(Arrays.toString(resource));
            String actual=resources.getResourceName(id);
            CharSequence value=resources.getText(id);
            if(!actual.equals(resource[0]+":"+resource[1]+"/"+resource[2])||value==null)
                throw new IllegalStateException("wrong original resource namespace");
            Log.i(TAG,"ORIGINAL_RESOURCE_PASS "+owner+" "+actual+" id="+Integer.toHexString(id));
        }finally{
            resources.removeLoaders(rl);
            rl.clearProviders();
            for(ResourcesProvider provider:providers)provider.close();
        }
        Log.i(TAG,"OWNER_PROBE_PASS "+owner+" original_ui=false");
    }
}
