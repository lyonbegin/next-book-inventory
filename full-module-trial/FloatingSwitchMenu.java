package kr.reader.unified;
import android.app.Activity;
import android.content.Intent;
import android.graphics.drawable.GradientDrawable;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.Toast;

/** In-app navigation trial. No overlay-system permission, no eBook UI reproduction. */
final class FloatingSwitchMenu {
    static final String STORE="testmungo.mok.android.ui.activity.main.MainActivity";
    static final String EBOOK="com.kyobo.ebook.common.b2c.ui.mainV3.activity.MainV3Activity";
    static final String TAG="DUAL_INIT_TRIAL";
    static final String MARK="reader_switch_menu";
    private static int dp(Activity a,int n){return Math.round(n*a.getResources().getDisplayMetrics().density);}
    static void attach(Activity activity) {
        if (!STORE.equals(activity.getClass().getName())&&!EBOOK.equals(activity.getClass().getName())&&!GuestRuntime.active()) return;
        View window=activity.getWindow().getDecorView();
        if(!(window instanceof FrameLayout))return;
        FrameLayout root=(FrameLayout)window;
        if(root.findViewWithTag(MARK)!=null)return;
        LinearLayout panel=new LinearLayout(activity);
        panel.setTag(MARK);panel.setOrientation(LinearLayout.VERTICAL);panel.setPadding(dp(activity,6),dp(activity,6),dp(activity,6),dp(activity,6));
        GradientDrawable bg=new GradientDrawable();bg.setColor(0xff242424);bg.setCornerRadius(dp(activity,14));panel.setBackground(bg);
        Button toggle=button(activity,"화면 전환");
        LinearLayout choices=new LinearLayout(activity);choices.setOrientation(LinearLayout.VERTICAL);choices.setVisibility(View.GONE);
        Button store=button(activity,"교보문고");Button ebook=button(activity,"교보eBook");
        Button millie=button(activity,"밀리의 서재"),willa=button(activity,"윌라");
        choices.addView(millie);choices.addView(willa);
        choices.addView(store);choices.addView(ebook);panel.addView(choices);panel.addView(toggle);
        millie.setOnClickListener(v->launch(activity,GuestRuntime.MILLIE,choices));
        willa.setOnClickListener(v->launch(activity,GuestRuntime.WILLA,choices));
        millie.setOnLongClickListener(v->installed(activity,GuestRuntime.MILLIE,choices));
        willa.setOnLongClickListener(v->installed(activity,GuestRuntime.WILLA,choices));
        if(android.os.Build.VERSION.SDK_INT>=26){
            millie.setTooltipText("길게 누르면 설치된 밀리 앱 열기");
            willa.setTooltipText("길게 누르면 설치된 윌라 앱 열기");
        }
        toggle.setOnClickListener(v->{choices.setVisibility(choices.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE);Log.i(TAG,"FLOAT_MENU_TOGGLED");});
        store.setOnClickListener(v->launch(activity,STORE,choices));
        ebook.setOnClickListener(v->launch(activity,EBOOK,choices));
        FrameLayout.LayoutParams lp=new FrameLayout.LayoutParams(-2,-2,Gravity.END|Gravity.BOTTOM);lp.setMargins(dp(activity,8),dp(activity,8),dp(activity,12),dp(activity,90));
        root.addView(panel,lp);panel.setElevation(dp(activity,16));
        Log.i(TAG,"FLOAT_MENU_ATTACHED "+activity.getClass().getName());
    }
    private static Button button(Activity a,String name){
        Button b=new Button(a);b.setText(name);b.setContentDescription(name);b.setTextColor(0xffffffff);b.setTextSize(14);b.setAllCaps(false);
        GradientDrawable g=new GradientDrawable();g.setColor(0xff444444);g.setCornerRadius(dp(a,9));b.setBackground(g);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(dp(a,108),dp(a,48));lp.bottomMargin=dp(a,3);b.setLayoutParams(lp);return b;
    }
    // Explicit user choice only. No silent handoff to a different package.
    private static boolean installed(Activity a,String cls,View choices){
        String pkg=GuestRuntime.MILLIE.equals(cls)?"kr.co.millie.millieshelf":"kr.co.influential.youngkangapp";
        Intent intent=Intent.makeMainActivity(new android.content.ComponentName(pkg,cls));
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try{
            a.startActivity(intent);
            choices.setVisibility(View.GONE);
            Log.i(TAG,"EXTERNAL_LAUNCH_REQUEST "+pkg);
        }catch(RuntimeException e){
            Log.w(TAG,"EXTERNAL_LAUNCH_FAILED "+pkg,e);
            Toast.makeText(a,"원본 앱을 열 수 없습니다. 설치 여부를 확인해 주세요.",Toast.LENGTH_LONG).show();
        }
        return true;
    }
    private static void launch(Activity a,String cls, View choices) {
        choices.setVisibility(View.GONE);
        if(cls.equals(a.getClass().getName())||GuestRuntime.current(cls))return;
        if(GuestRuntime.guestEntry(cls)&&android.os.Build.VERSION.SDK_INT<30){
            Toast.makeText(a,"밀리·윌라 전환은 Android 11 이상에서 지원됩니다.",Toast.LENGTH_LONG).show();return;
        }
        Log.i(TAG,"FLOAT_MENU_CLICK "+cls);
        // Real explicit Android launch request; do not replace this with a mock Activity.
        try {
            Intent i=new Intent().setClassName(a.getPackageName(),GuestRuntime.destination(a,cls));
            i.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT|Intent.FLAG_ACTIVITY_SINGLE_TOP);
            // A process boundary alone leaves the failed intro on the host task.
            if(GuestRuntime.guestEntry(cls)){
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS);
            }else if(GuestRuntime.active()){
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            }
            Log.i(TAG,"CALLER_TASK "+a.getTaskId()+" target="+cls);
            Log.i(TAG,"FLOAT_START_ACTIVITY_BEGIN "+i.getComponent().flattenToShortString());
            a.startActivity(i);
            Log.i(TAG,"FLOAT_START_ACTIVITY_RETURN "+cls);
        } catch (RuntimeException e) {
            Log.e(TAG,"FLOAT_START_ACTIVITY_FAILED "+cls,e);
            Toast.makeText(a,"화면 호출 오류: "+e.getClass().getSimpleName(),Toast.LENGTH_SHORT).show();
        }
    }
}
