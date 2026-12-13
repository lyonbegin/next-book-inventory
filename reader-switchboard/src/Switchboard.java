package kr.reader.switchboard;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.view.*;
import android.widget.*;

public final class Switchboard extends Activity {
    static final String HOST="com.kyobo.ebook.common.b2c";
    static final String NOTEBOOK="com.google.android.apps.labs.language.tailwind";
    static final String[] LABELS={"교보문고","교보eBook","NotebookLM"};
    static int dp(Context c,int n){return Math.round(c.getResources().getDisplayMetrics().density*n);}
    static Button button(Context c,String label){Button b=new Button(c);b.setAllCaps(false);b.setText(label);b.setContentDescription(label);return b;}
    static void open(Context c,int index){
        try {
            Intent i;
            if(index==2) {
                i=c.getPackageManager().getLaunchIntentForPackage(NOTEBOOK);
                if(i==null)throw new ActivityNotFoundException("NotebookLM not installed");
            } else {
                i=new Intent().setClassName(HOST,index==0?"testmungo.mok.android.ui.activity.intro.IntroActivity":"com.kyobo.ebook.common.b2c.ui.introV2.IntroV2Activity");
            }
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(i);
            android.util.Log.i("ReaderSwitch","OPEN "+i.getComponent());
        } catch(RuntimeException e){Toast.makeText(c,"앱을 먼저 정상 설치해 주세요.",Toast.LENGTH_LONG).show();android.util.Log.w("ReaderSwitch","OPEN_FAILED "+index,e);}
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(this,24),dp(this,32),dp(this,24),dp(this,24));root.setBackgroundColor(0xffedf5f1);
        TextView title=new TextView(this);title.setText("읽기 작업공간");title.setTextColor(0xff184a42);title.setTextSize(28);root.addView(title);
        TextView desc=new TextView(this);desc.setText("각 앱의 기존 설치와 인증을 유지합니다.");desc.setTextSize(16);root.addView(desc);
        for(int j=0;j<LABELS.length;j++){final int k=j;Button v=button(this,LABELS[j]);root.addView(v);v.setOnClickListener(x->open(this,k));}
        Button f=button(this,"플로팅 메뉴 시작");root.addView(f);f.setOnClickListener(v->{
            if(!Settings.canDrawOverlays(this)){startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+getPackageName())));return;}
            Intent i=new Intent(this,FloatMenu.class);
            if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);
        });
        Button stop=button(this,"플로팅 메뉴 종료");root.addView(stop);stop.setOnClickListener(v->stopService(new Intent(this,FloatMenu.class)));
        setContentView(root);
    }
    public static final class FloatMenu extends Service{
        WindowManager manager; LinearLayout panel,choices;
        public IBinder onBind(Intent i){return null;}
        @Override public int onStartCommand(Intent i,int flags,int id){
            if(!Settings.canDrawOverlays(this)){stopSelf();return START_NOT_STICKY;}
            if(Build.VERSION.SDK_INT>=26){
                NotificationManager n=getSystemService(NotificationManager.class);
                n.createNotificationChannel(new NotificationChannel("switch","앱 전환",NotificationManager.IMPORTANCE_LOW));
            }
            PendingIntent p=PendingIntent.getActivity(this,0,new Intent(this,Switchboard.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
            Notification.Builder b=Build.VERSION.SDK_INT>=26?new Notification.Builder(this,"switch"):new Notification.Builder(this);
            startForeground(1,b.setContentTitle("읽기 작업공간").setContentText("앱 전환 메뉴 실행 중").setSmallIcon(android.R.drawable.ic_menu_sort_by_size).setContentIntent(p).setOngoing(true).build());
            if(panel!=null)return START_NOT_STICKY;
            manager=(WindowManager)getSystemService(WINDOW_SERVICE);
            panel=new LinearLayout(this);panel.setOrientation(LinearLayout.VERTICAL);panel.setBackgroundColor(0xee163f3c);
            Button toggle=button(this,"앱 전환");panel.addView(toggle,new LinearLayout.LayoutParams(dp(this,112),dp(this,48)));
            choices=new LinearLayout(this);choices.setOrientation(LinearLayout.VERTICAL);choices.setVisibility(View.GONE);panel.addView(choices);
            toggle.setOnClickListener(v->choices.setVisibility(choices.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE));
            for(int j=0;j<LABELS.length;j++){final int k=j;Button v=button(this,LABELS[j]);choices.addView(v,new LinearLayout.LayoutParams(dp(this,112),dp(this,48)));v.setOnClickListener(x->{choices.setVisibility(View.GONE);open(this,k);});}
            Button close=button(this,"닫기");choices.addView(close,new LinearLayout.LayoutParams(dp(this,112),dp(this,48)));close.setOnClickListener(v->stopSelf());
            WindowManager.LayoutParams w=new WindowManager.LayoutParams(WindowManager.LayoutParams.WRAP_CONTENT,WindowManager.LayoutParams.WRAP_CONTENT,Build.VERSION.SDK_INT>=26?WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY:WindowManager.LayoutParams.TYPE_PHONE,WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,PixelFormat.TRANSLUCENT);
            w.gravity=Gravity.TOP|Gravity.END;w.x=dp(this,12);w.y=dp(this,76);
            manager.addView(panel,w);
            android.util.Log.i("ReaderSwitch","FLOAT_READY");
            return START_NOT_STICKY;
        }
        @Override public void onDestroy(){if(panel!=null){manager.removeView(panel);panel=null;}super.onDestroy();}
    }
}