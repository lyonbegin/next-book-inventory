package kr.reader.unified;

import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.res.Resources;
import android.os.Bundle;
import android.os.Process;
import android.widget.*;
import android.graphics.Color;
import android.util.Log;
import dalvik.system.DexClassLoader;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;

public final class NotebookProbeActivity extends Activity {
    static final String TAG="NOTEBOOK_INTEGRATION";
    static final String PKG="com.google.android.apps.labs.language.tailwind";
    static final String ASSETS="modules/notebook/";
    static final String ENTRY="com.google.android.apps.labs.language.tailwind.MainActivityDev";
    private TextView details;
    private static final class Loader extends DexClassLoader {
        Loader(String dex, String cache, String nativeDir) {
            super(dex,cache,nativeDir,Object.class.getClassLoader());
        }
        String resolveNative(String name) { return super.findLibrary(name); }
    }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout root=new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(32,40,32,32); root.setBackgroundColor(0xff102b31);
        TextView head=new TextView(this);head.setText("노트북 모듈 · 통합 진단");head.setTextColor(0xffffce70);head.setTextSize(25);root.addView(head);
        details=new TextView(this);details.setTextColor(Color.WHITE);details.setTextSize(15);
        details.setText("분리 프로세스에서 실제 모듈 파일과 런타임 로딩 경로 검증 중…");
        ScrollView scroll=new ScrollView(this);scroll.addView(details);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        Button close=new Button(this);close.setText("교보 화면으로 돌아가기");close.setOnClickListener(v->finish());root.addView(close);setContentView(root);
        new Thread(()->{
            try { String report=probe();runOnUiThread(()->details.setText(report)); }
            catch(Throwable t){Log.e(TAG,"PROBE_FAIL",t); runOnUiThread(()->details.setText("진단 실패\n"+t));}
        },"notebook-isolation").start();
    }
    private static String hash(File f)throws Exception {
        MessageDigest m=MessageDigest.getInstance("SHA-256");
        try(InputStream i=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=i.read(b))!=-1)m.update(b,0,n);}
        StringBuilder s=new StringBuilder();for(byte x:m.digest())s.append(String.format(Locale.ROOT,"%02x",x&255));return s.toString();
    }
    private static File mkdir(File d)throws IOException{if(!d.isDirectory()&&!d.mkdirs())throw new IOException("mkdir "+d);return d;}
    private static void copy(InputStream i,File out)throws IOException{
        try(OutputStream o=new FileOutputStream(out)){byte[] b=new byte[65536];int n;while((n=i.read(b))!=-1)o.write(b,0,n);}
    }
    private String probe()throws Exception{
        String process=android.app.Application.getProcessName();
        if(!process.equals(getPackageName()+":notebookprobe"))throw new IllegalStateException("wrong process "+process);
        Log.i(TAG,"PROCESS_ISOLATED "+process+" pid="+Process.myPid());
        File root=mkdir(new File(getFilesDir(),"modules/notebook"));
        File lib=mkdir(new File(root,"arm64-native"));
        List<File> parts=new ArrayList<>();
        try(BufferedReader r=new BufferedReader(new InputStreamReader(getAssets().open(ASSETS+"parts.tsv"),"UTF-8"))){
            String s;while((s=r.readLine())!=null){
                String[] v=s.split("\\t",-1);
                if(v.length!=2||!v[0].matches("[A-Za-z0-9_.-]+\\.apk")||!v[1].matches("[a-f0-9]{64}"))throw new IOException("invalid inventory");
                File dest=new File(root,v[1]+"-"+v[0]);
                if(!dest.exists())try(InputStream in=getAssets().open(ASSETS+v[0])){copy(in,dest);}
                if(!hash(dest).equals(v[1]))throw new IOException("hash mismatch "+v[0]);
                dest.setReadOnly();parts.add(dest);Log.i(TAG,"PART_SHA256_OK "+v[0]);
            }
        }
        if(parts.size()!=3)throw new IOException("need 3 verified parts");
        Set<String> names=new TreeSet<>();
        for(File f:parts)try(ZipFile z=new ZipFile(f)){
            Enumeration<? extends ZipEntry> e=z.entries();while(e.hasMoreElements()){
                ZipEntry x=e.nextElement();String n=x.getName();
                if(!n.matches("lib/arm64-v8a/lib[A-Za-z0-9_.+-]+\\.so"))continue;
                String base=n.substring(n.lastIndexOf('/')+1);if(!names.add(base))throw new IOException("duplicate native "+base);
                File target=new File(lib,base);
                if(target.exists()&&!target.delete())throw new IOException("cannot refresh native");
                try(InputStream input=z.getInputStream(x)){copy(input,target);}
                target.setReadOnly();Log.i(TAG,"NATIVE_SHA256 "+base+" "+hash(target));
            }
        }
        if(names.size()!=6)throw new IOException("expected 6 arm64 libraries "+names);
        StringJoiner dexpath=new StringJoiner(File.pathSeparator);
        for(File f:parts)dexpath.add(f.getAbsolutePath());
        Loader cl=new Loader(dexpath.toString(),mkdir(new File(getCodeCacheDir(),"notebook")).getAbsolutePath(),lib.getAbsolutePath());
        Class<?> main=Class.forName(ENTRY,false,cl);
        Class<?> app=Class.forName(PKG+".ApplicationDev",false,cl);
        if(main.getClassLoader()!=cl||app.getClassLoader()!=cl)throw new IllegalStateException("wrong dex loader");
        Log.i(TAG,"DEX_RESOLUTION_OK main="+main.getName()+" application="+app.getName());
        String collision=cl.resolveNative("androidx.graphics.path");
        String flutter=cl.resolveNative("flutter");
        if(collision==null||flutter==null||!new File(collision).getCanonicalPath().startsWith(lib.getCanonicalPath()+File.separator)||!new File(flutter).getCanonicalPath().startsWith(lib.getCanonicalPath()+File.separator))throw new IOException("native path not isolated");
        Log.i(TAG,"NATIVE_PATH_RESOLUTION_OK "+collision+" "+flutter);
        File base=parts.get(0);
        PackageInfo pi=getPackageManager().getPackageArchiveInfo(base.getAbsolutePath(),0);
        if(pi==null||!PKG.equals(pi.packageName))throw new IOException("archive metadata unavailable");
        ApplicationInfo info=new ApplicationInfo(pi.applicationInfo);
        info.sourceDir=info.publicSourceDir=base.getAbsolutePath();
        String[] splits=new String[]{parts.get(1).getAbsolutePath(),parts.get(2).getAbsolutePath()};
        info.splitSourceDirs=splits;info.splitPublicSourceDirs=splits;
        // This is a resource-only archive lookup. No operating-system identity or credentials are changed.
        Resources resources=getPackageManager().getResourcesForApplication(info);
        try(InputStream in=resources.getAssets().open("NotebookLM_prod.assets/AssetManifest.bin")){
            if(in.read()==-1)throw new IOException("empty asset manifest");
        }
        Log.i(TAG,"RESOURCE_ASSET_READ_OK");
        Log.i(TAG,"ISOLATION_PROBE_PASS");
        return "진단 통과\n\n분리 프로세스: "+process+"\n분할 APK 3개: SHA-256 일치\nDEX 진입 클래스: 독립 ClassLoader 확인\nARM64 SO 6개: 개별 경로 확보\n리소스: Flutter 자산 읽기 성공\n\n실제 앱 초기화·로그인·전체 기능 실행은 아직 미검증입니다.";
    }
}
