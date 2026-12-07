package kr.hitel.isolation;
import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
import android.widget.TextView;
import android.content.Intent;
import android.content.Context;
import java.io.*;
import java.util.*;
import java.security.MessageDigest;

public class ProbeActivity extends Activity {
    private static final String TAG="CAPSULE_QA";
    private static String hash(File f) throws Exception {
        MessageDigest d=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(f)){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1)d.update(buf,0,n);}
        StringBuilder s=new StringBuilder();for(byte x:d.digest())s.append(String.format("%02x",x&255));return s.toString();
    }
    static void copy(InputStream in,File dst) throws Exception {
        try(InputStream src=in;FileOutputStream out=new FileOutputStream(dst)){byte[] b=new byte[8192];int n;while((n=src.read(b))!=-1)out.write(b,0,n);}
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        TextView v=new TextView(this);setContentView(v);
        if(getClass()==ProbeActivity.class){
            v.setText("Owner isolation test");
            startActivity(new Intent(this,Store.class));return;
        }
        String owner=getClass()==Store.class?"store":"ebook";
        try {
            File dir=new File(getFilesDir(),"capsules/"+owner);if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("mkdir");
            File apk=new File(dir,"base.apk");
            String expected;
            try(InputStream in=getAssets().open(owner+".sha256")) {
                ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[256];int n;while((n=in.read(buf))!=-1)out.write(buf,0,n);expected=out.toString("UTF-8").trim();
            }
            if(!apk.exists())copy(getAssets().open(owner+".apk"),apk);
            if(!hash(apk).equals(expected))throw new IOException("fixture hash mismatch");
            Set<String> names=new HashSet<>(Arrays.asList("fixture.Shared","fixture.Dependency","fixture."+ (owner.equals("store")?"StoreOnly":"EbookOnly")));
            ClassLoader loader=CapsuleRuntime.open(this,owner,Collections.singletonList(new CapsuleRuntime.Part("base.apk",expected)),names);
            Class<?> cls=Class.forName("fixture.Shared",true,loader);
            String result=(String)cls.getMethod("value").invoke(null);
            if(!owner.equals(result)||cls.getClassLoader()!=loader)throw new IllegalStateException("owner resolution "+result);
            boolean rejected=false;
            try{Class.forName("fixture."+(owner.equals("store")?"EbookOnly":"StoreOnly"),false,loader);}catch(ClassNotFoundException ex){rejected=true;}
            if(!rejected)throw new IllegalStateException("sibling leaked");
            if(Class.forName("java.lang.String",false,loader)!=String.class)throw new IllegalStateException("boot mismatch");
            if(!hash(apk).equals(expected))throw new IOException("fixture changed");
            Log.i(TAG,"OWNER_PASS "+owner+" value="+result+" original_hash="+expected+" sibling_rejected=true");
            v.setText("PASS "+owner);
            if(owner.equals("store"))startActivity(new Intent(this,Ebook.class));
        }catch(Exception e){Log.e(TAG,"OWNER_FAIL "+owner,e);v.setText("FAIL "+owner);}
    }
    public static final class Store extends ProbeActivity {}
    public static final class Ebook extends ProbeActivity {}
}
