package kr.reader.unified;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import java.io.File;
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
