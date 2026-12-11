package org.hitel.readingswitcher;
import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.Settings;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.view.*;
import android.widget.*;

public class MainActivity extends Activity {
 static final String[] LABELS={"교보문고","교보 eBook","밀리의 서재","윌라"};
 static final String[][] PACKAGES={{"testmungo.mok.android","com.kyobobook.kyobo"},{"com.kyobo.ebook.common.b2c"},{"kr.co.millie.millieshelf"},{"kr.co.influential.youngkangapp"}};
 static boolean launch(Context c,int index){
  for(String pkg:PACKAGES[index]){
   Intent i=c.getPackageManager().getLaunchIntentForPackage(pkg);
   if(i!=null){try{i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);c.startActivity(i);android.util.Log.i("READING_SWITCH","OPEN "+pkg);return true;}catch(RuntimeException e){android.util.Log.w("READING_SWITCH","OPEN_FAILED "+pkg,e);}}
  }
  android.util.Log.i("READING_SWITCH","NOT_INSTALLED "+LABELS[index]);
  Toast.makeText(c,LABELS[index]+" 앱을 먼저 설치해 주십시오.",Toast.LENGTH_SHORT).show();return false;
 }
 static int dp(Context c,int n){return Math.round(n*c.getResources().getDisplayMetrics().density);}
 static Button button(Context c,String name){Button b=new Button(c);b.setText(name);b.setAllCaps(false);b.setTextSize(16);return b;}
 @Override public void onCreate(Bundle b){super.onCreate(b);
  LinearLayout l=new LinearLayout(this);l.setOrientation(1);l.setPadding(dp(this,24),dp(this,24),dp(this,24),dp(this,24));l.setBackgroundColor(Color.rgb(244,247,249));
  TextView title=new TextView(this);title.setText("독서 앱 전환");title.setTextColor(Color.rgb(24,48,62));title.setTextSize(28);l.addView(title);
  TextView desc=new TextView(this);desc.setText("설치된 원본 앱을 선택하여 실행합니다.");l.addView(desc);
  for(int n=0;n<LABELS.length;n++){final int j=n;Button x=button(this,LABELS[n]);x.setOnClickListener(v->launch(this,j));l.addView(x);}
  Button f=button(this,"플로팅 전환 메뉴 켜기");f.setOnClickListener(v->{if(!Settings.canDrawOverlays(this)){startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+getPackageName())));return;}startForegroundService(new Intent(this,SwitchService.class));});l.addView(f);
  Button off=button(this,"플로팅 전환 메뉴 끄기");off.setOnClickListener(v->stopService(new Intent(this,SwitchService.class)));l.addView(off);setContentView(l);
 }
}
