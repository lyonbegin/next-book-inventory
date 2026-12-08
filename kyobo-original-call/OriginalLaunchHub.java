package kr.reader.unified;

import android.app.Activity;
import android.content.Intent;
import android.content.ActivityNotFoundException;
import android.os.Bundle;
import android.util.Log;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.Toast;

/** Calls unchanged, installed original apps. Does not replace their lifecycle or UI. */
public final class OriginalLaunchHub extends Activity {
    private static final String STORE = "mok.android";
    private static final String EBOOK = "com.kyobo.ebook.common.b2c";
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LinearLayout menu = new LinearLayout(this);
        menu.setOrientation(LinearLayout.VERTICAL);
        addButton(menu,"교보문고", STORE);
        addButton(menu,"교보eBook", EBOOK);
        setContentView(menu);
        String owner = getIntent().getStringExtra("owner");
        if ("store".equals(owner)) openOriginal(STORE);
        if ("ebook".equals(owner)) openOriginal(EBOOK);
    }
    private void addButton(LinearLayout menu,String title,String pkg) {
        Button button = new Button(this);
        button.setText(title);
        button.setOnClickListener(v -> openOriginal(pkg));
        menu.addView(button);
    }
    private void openOriginal(String pkg) {
        Intent intent = getPackageManager().getLaunchIntentForPackage(pkg);
        if (intent == null) {
            Log.e("ORIGINAL_LAUNCH","NO_ENTRY "+pkg);
            Toast.makeText(this,"원본 앱을 찾을 수 없습니다.",Toast.LENGTH_LONG).show();
            return;
        }
        try {
            Log.i("ORIGINAL_LAUNCH","CALL "+intent.getComponent());
            startActivity(intent);
            Log.i("ORIGINAL_LAUNCH","INTENT_SENT "+pkg);
        } catch(ActivityNotFoundException | SecurityException e) {
            Log.e("ORIGINAL_LAUNCH","CALL_FAILED "+pkg,e);
        }
    }
}
