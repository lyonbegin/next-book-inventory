package kr.reader.unified;

import android.app.Activity;
import android.app.Application;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.Log;
import java.lang.ref.WeakReference;

/** Owns the pre-menu readiness barrier. Never treats a process launch as ready. */
final class FourStartupGate {
    private static final String TAG="FourStartup";
    private static final long TIMEOUT_MS=45000;
    private static final Handler main=new Handler(Looper.getMainLooper());
    private static final String[] owners={"willa"};
    private static final String[] services={
        "kr.reader.unified.GuestStartupService$Willa"
    };
    private static final String[] state={"PENDING"};
    private static final Connection[] connections=new Connection[owners.length];
    private static Context host;
    private static boolean started;
    private static WeakReference<Activity> foreground=new WeakReference<>(null);
    private FourStartupGate(){}

    static void begin(Application ebook){
        // StartupTrialBridge invokes this only after both host Applications return.
        if(started)return;
        started=true;
        host=ebook;
        Log.i(TAG,"HOST_APPLICATIONS_READY store ebook");
        main.post(()->start(0));
    }
    static boolean allowMenu(Activity activity){
        if(GuestRuntime.current(GuestRuntime.MILLIE)){
            Application app=activity.getApplication();
            return Application.getProcessName().endsWith(":millie")
                && app instanceof GuestBootstrapApplication
                && ((GuestBootstrapApplication)app).readyForMenu();
        }
        if(GuestRuntime.active())return GuestStartupService.readyHere();
        foreground=new WeakReference<>(activity);
        return menuReady();
    }
    private static boolean menuReady(){
        if(!started)return false;
        for(int i=0;i<owners.length;i++){
            Connection c=connections[i];
            if(!"READY".equals(state[i])||c==null||c.binder==null||!c.binder.isBinderAlive())return false;
        }
        return true;
    }
    private static void start(int index){
        if(index>=owners.length){
            Log.i(TAG,"STARTUP_VERDICT store=READY ebook=READY millie=ON_DEMAND willa="+state[0]);
            if(menuReady())Log.i(TAG,"HOST_MENU_READY");
            else Log.e(TAG,"MENU_BLOCKED_INITIALIZATION_INCOMPLETE");
            refresh();
            return;
        }
        state[index]="STARTING";
        Connection c=new Connection(index);
        connections[index]=c;
        Log.i(TAG,"GUEST_INIT_BEGIN "+owners[index]);
        Intent intent=new Intent().setClassName(host.getPackageName(),services[index]);
        try {
            c.bound=host.bindService(intent,c,Context.BIND_AUTO_CREATE);
            if(!c.bound){c.fail("BIND_REJECTED");return;}
            main.postDelayed(c.timeout,TIMEOUT_MS);
        }catch(RuntimeException e){
            c.fail("BIND_EXCEPTION_"+e.getClass().getSimpleName());
        }
    }
    private static void refresh(){
        Activity a=foreground.get();
        if(a==null||a.isFinishing()||a.isDestroyed())return;
        a.getWindow().getDecorView().post(()->{
            if(a.isFinishing()||a.isDestroyed())return;
            if(menuReady())FloatingSwitchMenu.attach(a);
            else FloatingSwitchMenu.detach(a);
        });
    }
    private static final class Connection implements ServiceConnection {
        final int index;
        boolean bound,finished;
        IBinder binder;
        final Runnable timeout=()->fail("TIMEOUT");
        Connection(int index){this.index=index;}
        @Override public void onServiceConnected(ComponentName name,IBinder service){
            if(finished)return;
            try{
                if(!services[index].equals(name.getClassName())||
                   !GuestStartupService.descriptor(owners[index]).equals(service.getInterfaceDescriptor())||
                   !service.isBinderAlive()){
                    fail("INVALID_READY_ENDPOINT");return;
                }
            }catch(android.os.RemoteException e){fail("READY_ENDPOINT_DEAD");return;}
            binder=service;
            finished=true;
            main.removeCallbacks(timeout);
            state[index]="READY";
            Log.i(TAG,"GUEST_INIT_READY "+owners[index]);
            start(index+1);
        }
        @Override public void onNullBinding(ComponentName name){fail("NULL_BINDING");}
        @Override public void onBindingDied(ComponentName name){disconnected("BINDING_DIED");}
        @Override public void onServiceDisconnected(ComponentName name){disconnected("PROCESS_DISCONNECTED");}
        private void disconnected(String reason){
            if(!finished){fail(reason);return;}
            if(!"READY".equals(state[index]))return;
            state[index]="FAILED_"+reason;
            binder=null;
            if(bound){try{host.unbindService(this);}catch(RuntimeException ignored){}bound=false;}
            Log.e(TAG,"GUEST_INIT_LOST "+owners[index]+" "+reason);
            refresh();
        }
        void fail(String reason){
            if(finished)return;
            finished=true;
            main.removeCallbacks(timeout);
            state[index]="FAILED_"+reason;
            if(bound){try{host.unbindService(this);}catch(RuntimeException ignored){}bound=false;}
            Log.e(TAG,"GUEST_INIT_FAILED "+owners[index]+" "+reason);
            start(index+1);
        }
    }
}
