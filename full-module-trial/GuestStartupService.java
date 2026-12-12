package kr.reader.unified;

import android.app.Service;
import android.content.Intent;
import android.os.Binder;
import android.os.IBinder;
import android.util.Log;

/** Private readiness endpoint. Android creates the Application before onBind. */
public abstract class GuestStartupService extends Service {
    private static volatile boolean readyHere;
    abstract String owner();
    static boolean readyHere(){return readyHere;}
    static String descriptor(String owner){return "kr.reader.unified.startup.ready."+owner;}
    @Override public IBinder onBind(Intent intent){
        String expected=getPackageName()+":"+owner();
        if(!expected.equals(android.app.Application.getProcessName())){
            Log.e("FourStartup","GUEST_WRONG_PROCESS "+owner());
            return null;
        }
        // This callback is invoked by Android only after Application.onCreate returns.
        if("millie".equals(owner())){
            if(!GuestRuntime.applicationName().equals(getApplication().getClass().getName()))
                throw new IllegalStateException("Unexpected application for Millie");
            Log.i("ReaderGuest","MILLIE_ANDROID_READY "+getApplication().getClass().getName()
                +" base="+getApplication().getBaseContext().getClass().getName());
        }
        Binder binder=new Binder();
        binder.attachInterface(null,descriptor(owner()));
        readyHere=true;
        Log.i("FourStartup","GUEST_APPLICATION_READY "+owner()+" pid="+android.os.Process.myPid());
        return binder;
    }
    @Override public void onDestroy(){
        readyHere=false;
        super.onDestroy();
    }
    public static final class Millie extends GuestStartupService {
        @Override String owner(){return "millie";}
    }
    public static final class Willa extends GuestStartupService {
        @Override String owner(){return "willa";}
    }
}
