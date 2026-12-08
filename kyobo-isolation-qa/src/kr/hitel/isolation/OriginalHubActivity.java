package kr.hitel.isolation;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.widget.TextView;

/** Existing HubController + real owner-specific APK adapter, private offline QA only. */
public final class OriginalHubActivity extends Activity {
    private HubController hub;
    private TextView view;
    private final Handler main=new Handler(Looper.getMainLooper());
    private int stage=0,storePid,ebookPid;
    private boolean done;
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        view=new TextView(this);
        setContentView(view);
        view.setText("Original payload IPC QA - original UI not initialized");
        hub=new HubController(this,this::changed);
        main.postDelayed(()->fail("suite deadline"),240000);
        hub.startOriginal("store");
    }
    private void changed(String owner,HubController.State state,Bundle evidence) {
        if(done)return;
        view.setText("Original payload QA\n"+owner+" "+state+"\n"+evidence.getString("error",""));
        if(state==HubController.State.FAILED){fail(owner+" "+evidence.getString("error",""));return;}
        if(stage==0&&owner.equals("store")&&state==HubController.State.READY){
            storePid=hub.pid("store");
            Log.i("HUB_QA","ORIGINAL_HUB_READY store pid="+storePid+" classes="+evidence.getInt("classCount"));
            stage=1;hub.startOriginal("ebook");
        }else if(stage==1&&owner.equals("ebook")&&state==HubController.State.READY){
            ebookPid=hub.pid("ebook");
            Log.i("HUB_QA","ORIGINAL_HUB_READY ebook pid="+ebookPid+" classes="+evidence.getInt("classCount"));
            if(storePid==ebookPid||storePid==android.os.Process.myPid()||ebookPid==android.os.Process.myPid()){fail("PID collision");return;}
            Log.i("HUB_QA","ORIGINAL_HUB_ISOLATION_PASS hub="+android.os.Process.myPid()+" store="+storePid+" ebook="+ebookPid);
            stage=2;hub.stop("ebook");
        }else if(stage==2&&owner.equals("ebook")&&state==HubController.State.STOPPED){
            if(hub.state("store")!=HubController.State.READY||hub.pid("store")!=storePid){fail("sibling stopped");return;}
            Log.i("HUB_QA","ORIGINAL_HUB_STOP_ACK_PASS ebook");
            stage=3;hub.stop("store");
        }else if(stage==3&&owner.equals("store")&&state==HubController.State.STOPPED){
            done=true;main.removeCallbacksAndMessages(null);
            Log.i("HUB_QA","ORIGINAL_HUB_IPC_PASS original_ui=false original_functions=false");
            view.setText("Original payload IPC QA PASS\nOriginal screens/functions NOT initialized");
            hub.close();
        }
    }
    private void fail(String error){
        if(done)return;
        done=true;main.removeCallbacksAndMessages(null);
        Log.e("HUB_QA","ORIGINAL_HUB_FAIL "+error);view.setText("FAIL "+error);
        if(hub!=null)hub.close();
    }
    @Override public void onDestroy(){main.removeCallbacksAndMessages(null);if(hub!=null)hub.close();super.onDestroy();}
}
