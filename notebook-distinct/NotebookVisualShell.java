package kr.reader.notebookvisual;

import android.app.Activity;
import android.graphics.ColorMatrix;
import android.graphics.ColorMatrixColorFilter;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.util.Log;
import android.view.Gravity;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Distinct native visual composition. The original Flutter runtime retains event handling. */
public final class NotebookVisualShell {
    private static final String TAG = "NOTEBOOK_VISUAL";
    private static final String MARK = "notebook_visual_shell";
    private static final java.util.WeakHashMap<View,Boolean> filtered = new java.util.WeakHashMap<>();
    private static int dp(Activity a, int n) {
        return Math.round(n * a.getResources().getDisplayMetrics().density);
    }
    private static GradientDrawable background(int color,int radius) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);d.setCornerRadius(radius);return d;
    }
    private static TextView text(Activity a,String value,int size,int color,boolean bold) {
        TextView t=new TextView(a); t.setText(value); t.setTextSize(size);t.setTextColor(color);
        t.setGravity(Gravity.CENTER_VERTICAL); if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        return t;
    }
    public static void attach(Activity a) {
        Log.i(TAG,"ATTACH_BEGIN");
        ViewGroup content=a.findViewById(android.R.id.content);
        if(content==null || content.getChildCount()!=1 || content.findViewWithTag(MARK)!=null) {
            Log.w(TAG,"ATTACH_SKIPPED child count="+(content==null?-1:content.getChildCount()));return;
        }
        View original=content.getChildAt(0);
        content.removeView(original);
        LinearLayout shell=new LinearLayout(a);shell.setTag(MARK);shell.setOrientation(LinearLayout.VERTICAL);
        shell.setBackgroundColor(0xff122f34);shell.setPadding(dp(a,14),dp(a,8),dp(a,14),dp(a,10));
        LinearLayout head=new LinearLayout(a);head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);head.setPadding(dp(a,8),0,dp(a,8),0);
        TextView mark=text(a,"N",23,0xff122f34,true);
        mark.setGravity(Gravity.CENTER);mark.setBackground(background(0xffffc857,dp(a,9)));
        head.addView(mark,new LinearLayout.LayoutParams(dp(a,42),dp(a,42)));
        LinearLayout titles=new LinearLayout(a);titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(dp(a,12),0,0,0);
        titles.addView(text(a,"테스트 노트북",23,0xfff6f2e8,true));
        titles.addView(text(a,"자료 연구 · 기록 작업공간",12,0xffb7d7d1,false));
        head.addView(titles,new LinearLayout.LayoutParams(0,-2,1));
        shell.addView(head,new LinearLayout.LayoutParams(-1,dp(a,76)));
        FrameLayout stage=new FrameLayout(a);stage.setPadding(dp(a,3),dp(a,3),dp(a,3),dp(a,3));
        stage.setBackground(background(0xffe2aa52,dp(a,12)));stage.setClipToOutline(true);
        stage.addView(original,new FrameLayout.LayoutParams(-1,-1));
        shell.addView(stage,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout foot=new LinearLayout(a);foot.setOrientation(LinearLayout.HORIZONTAL);foot.setGravity(Gravity.CENTER_VERTICAL);
        TextView back=text(a,"‹  이전",17,0xff122f34,true);back.setGravity(Gravity.CENTER);
        back.setBackground(background(0xffffc857,dp(a,8)));back.setOnClickListener(v->a.onBackPressed());
        foot.addView(back,new LinearLayout.LayoutParams(dp(a,90),dp(a,38)));
        TextView status=text(a,"독립 시험 환경",13,0xffe0eeea,false);status.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);
        foot.addView(status,new LinearLayout.LayoutParams(0,-1,1));
        shell.addView(foot,new LinearLayout.LayoutParams(-1,dp(a,56)));
        content.addView(shell,new FrameLayout.LayoutParams(-1,-1));
        a.getWindow().setStatusBarColor(0xff122f34);a.getWindow().setNavigationBarColor(0xff122f34);
        shell.getViewTreeObserver().addOnGlobalLayoutListener(()->applyFilter(original));
        original.post(()->applyFilter(original));
        Log.i(TAG,"ATTACH_OK original="+original.getClass().getName());
    }
    private static void applyFilter(View v) {
        if(v instanceof TextureView && !filtered.containsKey(v)) {
            // Invert the rendered RGB channels, retain alpha and the actual touch/accessibility tree.
            Paint p=new Paint();
            p.setColorFilter(new ColorMatrixColorFilter(new ColorMatrix(new float[]{
                -.90f,0,0,0,238, 0,-.85f,0,0,248, 0,0,-.80f,0,255, 0,0,0,1,0
            })));
            ((TextureView)v).setLayerPaint(p);
            filtered.put(v,Boolean.TRUE);
            Log.i(TAG,"FILTER_APPLIED "+v.getClass().getName());
        }
        if(v instanceof ViewGroup) {
            ViewGroup group=(ViewGroup)v;
            for(int i=0;i<group.getChildCount();i++)applyFilter(group.getChildAt(i));
        }
    }
}
