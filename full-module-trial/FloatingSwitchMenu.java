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
        if(!FourStartupGate.allowMenu(activity))return;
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
        toggle.setOnClickListener(v->{choices.setVisibility(choices.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE);Log.i(TAG,"FLOAT_MENU_TOGGLED");});
        store.setOnClickListener(v->launch(activity,STORE,choices));
        ebook.setOnClickListener(v->launch(activity,EBOOK,choices));
        FrameLayout.LayoutParams lp=new FrameLayout.LayoutParams(-2,-2,Gravity.END|Gravity.BOTTOM);lp.setMargins(dp(activity,8),dp(activity,8),dp(activity,12),dp(activity,90));
        root.addView(panel,lp);panel.setElevation(dp(activity,16));
        Log.i(TAG,"FLOAT_MENU_ATTACHED "+activity.getClass().getName());
    }
    static void detach(Activity activity){
        View window=activity.getWindow().getDecorView();
        if(!(window instanceof FrameLayout))return;
        FrameLayout root=(FrameLayout)window;
        View panel=root.findViewWithTag(MARK);
        if(panel!=null)root.removeView(panel);
    }
    private static Button button(Activity a,String name){
        Button b=new Button(a);b.setText(name);b.setContentDescription(name);b.setTextColor(0xffffffff);b.setTextSize(14);b.setAllCaps(false);
        GradientDrawable g=new GradientDrawable();g.setColor(0xff444444);g.setCornerRadius(dp(a,9));b.setBackground(g);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(dp(a,108),dp(a,48));lp.bottomMargin=dp(a,3);b.setLayoutParams(lp);return b;
    }
    private static void launch(Activity a,String cls, View choices) {
        choices.setVisibility(View.GONE);
        if(!FourStartupGate.allowMenu(a)){detach(a);return;}
        if(cls.equals(a.getClass().getName()))return;
        if(GuestRuntime.guestEntry(cls)&&android.os.Build.VERSION.SDK_INT<30){
            Toast.makeText(a,"밀리·윌라 전환은 Android 11 이상에서 지원됩니다.",Toast.LENGTH_LONG).show();return;
        }
        Log.i(TAG,"FLOAT_MENU_CLICK "+cls);
        // Real explicit Android launch request; do not replace this with a mock Activity.
        try {
            // The gate starts the guest Application before exposing these buttons.
            // The menu now selects the main route, not a process-starting intro route.
            // Any required permission/login UI remains the application's responsibility.
            String target=GuestRuntime.MILLIE.equals(cls)?GuestRuntime.MAIN_M:
                          GuestRuntime.WILLA.equals(cls)?GuestRuntime.MAIN_W:cls;
            if(target.equals(a.getClass().getName()))return;
            Intent i=new Intent().setClassName(a.getPackageName(),target);
            i.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT|Intent.FLAG_ACTIVITY_SINGLE_TOP);
            Log.i(TAG,"FLOAT_MAIN_ROUTE "+target);
            Log.i(TAG,"FLOAT_START_ACTIVITY_BEGIN "+i.getComponent().flattenToShortString());
            a.startActivity(i);
            Log.i(TAG,"FLOAT_START_ACTIVITY_RETURN "+cls);
        } catch (RuntimeException e) {
            Log.e(TAG,"FLOAT_START_ACTIVITY_FAILED "+cls,e);
            Toast.makeText(a,"화면 호출 오류: "+e.getClass().getSimpleName(),Toast.LENGTH_SHORT).show();
        }
    }
}

