package org.hitel.readingswitcher;
import android.app.*;
import android.content.*;
import android.os.*;
import android.provider.Settings;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.view.*;
import android.widget.*;
public class SwitchService extends Service {
 WindowManager wm; LinearLayout panel; boolean expanded=false;
 @Override public IBinder onBind(Intent i){return null;}
 @Override public void onCreate(){super.onCreate();
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("switch","독서 앱 전환",NotificationManager.IMPORTANCE_LOW));
  PendingIntent pi=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE);
  startForeground(17,new Notification.Builder(this,"switch").setContentTitle("독서 앱 전환").setContentText("플로팅 메뉴 실행 중").setSmallIcon(android.R.drawable.ic_menu_view).setContentIntent(pi).build());
  if(!Settings.canDrawOverlays(this)){stopSelf();return;}
  wm=getSystemService(WindowManager.class);panel=new LinearLayout(this);panel.setOrientation(1);panel.setBackgroundColor(Color.rgb(33,61,75));
  WindowManager.LayoutParams p=new WindowManager.LayoutParams(-2,-2,WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,PixelFormat.TRANSLUCENT);
  p.gravity=Gravity.END|Gravity.CENTER_VERTICAL;p.x=MainActivity.dp(this,8);
  render();try{wm.addView(panel,p);}catch(RuntimeException e){panel=null;stopSelf();}
 }
 void render(){panel.removeAllViews();Button toggle=MainActivity.button(this,expanded?"접기":"독서 전환");toggle.setOnClickListener(v->{expanded=!expanded;render();});panel.addView(toggle);
  if(expanded){for(int n=0;n<MainActivity.LABELS.length;n++){final int j=n;Button b=MainActivity.button(this,MainActivity.LABELS[n]);b.setOnClickListener(v->{if(MainActivity.launch(this,j)){expanded=false;render();}});panel.addView(b);}
   Button close=MainActivity.button(this,"종료");close.setOnClickListener(v->stopSelf());panel.addView(close);}
 }
 @Override public void onDestroy(){if(panel!=null&&wm!=null){try{wm.removeView(panel);}catch(RuntimeException ignored){}panel=null;}super.onDestroy();}
}
