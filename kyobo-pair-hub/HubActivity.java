package kr.hitel.kyobopair.qa;
import android.app.Activity;
import android.app.Service;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Handler;
import android.os.Looper;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.util.Log;
import android.widget.*;
import android.view.View;

/** Single public launch entry. Module Applications are created by Android, never manually. */
public final class HubActivity extends Activity {
    private static final String TAG="KY_PAIR_HUB";
    private static final String STORE="mok.android.ui.activity.intro.IntroActivity";
    private static final String EBOOK="com.kyobo.ebook.common.b2c.ui.introV2.IntroV2DefaultAlias";
    private final Handler handler=new Handler(Looper.getMainLooper());
    private TextView status;
    private Button store,ebook,retry;
    private int generation=0;
    private boolean storeBound,ebookBound,storeReady,ebookReady,opened;
    private ServiceConnection sc,ec;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(24*getResources().getDisplayMetrics().density);root.setPadding(pad,pad,pad,pad);
        status=new TextView(this);root.addView(status);
        store=new Button(this);store.setText("교보문고");root.addView(store);
        ebook=new Button(this);ebook.setText("교보eBook");root.addView(ebook);
        retry=new Button(this);retry.setText("초기화 다시 시도");root.addView(retry);
        store.setOnClickListener(v->open(STORE));ebook.setOnClickListener(v->open(EBOOK));
        retry.setOnClickListener(v->begin());
        setContentView(root);begin();
    }
    private void show(String s){status.setText(s);Log.i(TAG,s);}
    private void buttons(){store.setEnabled(storeReady&&ebookReady);ebook.setEnabled(storeReady&&ebookReady);}
    private void release(){
        if(storeBound){unbindService(sc);storeBound=false;}
        if(ebookBound){unbindService(ec);ebookBound=false;}
    }
    private void fail(int g,String why){
        if(g!=generation)return;
        generation++;handler.removeCallbacksAndMessages(null);
        storeReady=false;ebookReady=false;buttons();
        release();show("HUB_BLOCKED "+why);retry.setEnabled(true);
    }
    private ServiceConnection connection(final int g,final boolean isStore){
        return new ServiceConnection(){
            public void onServiceConnected(ComponentName n,IBinder binder){
                if(g!=generation)return;
                if(binder==null){fail(g,"null module binder");return;}
                if(isStore){
                    if(storeReady)return;
                    storeReady=true;show("HUB_STORE_READY");
                    startEbook(g);
                }else{
                    if(ebookReady)return;
                    ebookReady=true;handler.removeCallbacksAndMessages(null);
                    buttons();retry.setEnabled(false);show("HUB_ALL_READY");
                    if(!opened){opened=true;open(STORE);}
                }
            }
            public void onServiceDisconnected(ComponentName n){fail(g,"module disconnected "+n.getClassName());}
            public void onBindingDied(ComponentName n){fail(g,"module binding died "+n.getClassName());}
            public void onNullBinding(ComponentName n){fail(g,"module returned null "+n.getClassName());}
        };
    }
    private void begin(){
        generation++;handler.removeCallbacksAndMessages(null);release();
        storeReady=false;ebookReady=false;opened=false;buttons();retry.setEnabled(false);
        final int g=generation;show("HUB_START_STORE");
        sc=connection(g,true);
        try{storeBound=bindService(new Intent(this,StoreReady.class),sc,Context.BIND_AUTO_CREATE);}
        catch(RuntimeException e){fail(g,"store bind: "+e.getClass().getSimpleName());return;}
        if(!storeBound){fail(g,"store bind rejected");return;}
        handler.postDelayed(()->{if(!storeReady||!ebookReady)fail(g,"module readiness timeout");},90000);
    }
    private void startEbook(int g){
        show("HUB_START_EBOOK");ec=connection(g,false);
        try{ebookBound=bindService(new Intent(this,EbookReady.class),ec,Context.BIND_AUTO_CREATE);}
        catch(RuntimeException e){fail(g,"ebook bind: "+e.getClass().getSimpleName());return;}
        if(!ebookBound)fail(g,"ebook bind rejected");
    }
    private void open(String target){
        if(!storeReady||!ebookReady)return;
        try{
            Log.i(TAG,"HUB_OPEN "+target);
            startActivity(new Intent(Intent.ACTION_MAIN).setComponent(new ComponentName(getPackageName(),target)));
        }catch(RuntimeException e){fail(generation,"navigation "+e.getClass().getSimpleName());}
    }
    @Override protected void onDestroy(){generation++;handler.removeCallbacksAndMessages(null);release();super.onDestroy();}
    public static final class HubApplication extends android.app.Application {
        @Override public void onCreate(){super.onCreate();Log.i(TAG,"HUB_APPLICATION_READY");}
    }
    public static final class StoreReady extends Service {
        @Override public IBinder onBind(Intent intent){
            if(!getApplication().getClass().getName().equals("mok.android.common.MainApplication"))
                throw new IllegalStateException("store Application mismatch");
            Log.i(TAG,"STORE_APPLICATION_RETURNED");return new android.os.Binder();
        }
    }
    public static final class EbookReady extends Service {
        @Override public IBinder onBind(Intent intent){
            if(!getApplication().getClass().getName().equals("com.kyobo.ebook.common.b2c.B2CApplication"))
                throw new IllegalStateException("ebook Application mismatch");
            Log.i(TAG,"EBOOK_APPLICATION_RETURNED");return new android.os.Binder();
        }
    }
}
