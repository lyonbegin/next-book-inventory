package kr.hitel.isolation;
import android.app.Activity;
import android.os.*;
import android.util.Log;
import android.widget.TextView;

/** Event-driven end-to-end fixture test, keeps hub UI in the main process. */
public final class ProbeActivity extends Activity {
    private HubController hub; private TextView text;
    private int stage=0, storePid, ebookPid;
    private final Handler main=new Handler(Looper.getMainLooper());
    private boolean done;
    @Override public void onCreate(Bundle b) {
        super.onCreate(b); text=new TextView(this);setContentView(text);
        text.setText("Hub IPC fixture tests running — original Kyobo UI not tested");
        hub=new HubController(this,this::event);
        main.postDelayed(()->{if(!done)fail("suite deadline stage="+stage);},90000);
        hub.start("store"); hub.start("store"); // duplicate start must be idempotent
    }
    private void event(String owner,HubController.State state,Bundle evidence) {
        if(done)return;
        text.setText("Fixture stage "+stage+"\n"+owner+": "+state+"\n"+evidence.getString("error",""));
        try {
            if(state==HubController.State.FAILED && !((stage==4||stage==6||stage==7)&&owner.equals("ebook")))throw new IllegalStateException(evidence.toString());
            if(stage==0 && owner.equals("store") && state==HubController.State.READY) {
                storePid=hub.pid("store"); stage=1;hub.startFixture("ebook","stale",15000);
            } else if(stage==1 && owner.equals("ebook") && state==HubController.State.READY) {
                ebookPid=hub.pid("ebook");
                if(storePid==ebookPid || storePid==android.os.Process.myPid() || ebookPid==android.os.Process.myPid())throw new IllegalStateException("PID isolation");
                Log.i("HUB_QA","ISOLATION_PASS hub="+android.os.Process.myPid()+" store="+storePid+" ebook="+ebookPid);
                stage=2;hub.stop("ebook");
            } else if(stage==2 && owner.equals("ebook") && state==HubController.State.STOPPED) {
                if(hub.state("store")!=HubController.State.READY)throw new IllegalStateException("sibling affected by stop");
                Log.i("HUB_QA","STOP_ACK_PASS"); stage=3;hub.start("ebook");
            } else if(stage==3 && owner.equals("ebook") && state==HubController.State.READY) {
                Log.i("HUB_QA","RESTART_PASS");stage=4;hub.killFixture("ebook");
            } else if(stage==4 && owner.equals("ebook") && state==HubController.State.FAILED) {
                if(!evidence.getString("error","").contains("disconnected"))throw new IllegalStateException("wrong death reason");
                if(hub.state("store")!=HubController.State.READY)throw new IllegalStateException("sibling affected by death");
                Log.i("HUB_QA","PROCESS_DEATH_PASS");stage=5;hub.start("ebook");
            } else if(stage==5 && owner.equals("ebook") && state==HubController.State.READY) {
                Log.i("HUB_QA","RECOVERY_PASS");stage=51;hub.stop("ebook");
            } else if(stage==51 && owner.equals("ebook") && state==HubController.State.STOPPED) {
                stage=6;hub.startFixture("ebook","bad_hash",15000);
            } else if(stage==6 && owner.equals("ebook") && state==HubController.State.FAILED) {
                if(!evidence.getString("error","").contains("hash mismatch"))throw new IllegalStateException("wrong hash reason");
                Log.i("HUB_QA","BAD_HASH_PASS");stage=7;hub.startFixture("ebook","timeout",2000);
            } else if(stage==7 && owner.equals("ebook") && state==HubController.State.FAILED) {
                if(!evidence.getString("error","").contains("timeout"))throw new IllegalStateException("wrong timeout reason");
                Log.i("HUB_QA","TIMEOUT_PASS");stage=8;hub.start("ebook");
            } else if(stage==8 && owner.equals("ebook") && state==HubController.State.READY) {
                stage=9;hub.stop("ebook");
            } else if(stage==9 && owner.equals("ebook") && state==HubController.State.STOPPED) {
                stage=10;hub.stop("store");
            } else if(stage==10 && owner.equals("store") && state==HubController.State.STOPPED) {
                done=true;Log.i("HUB_QA","HUB_SUITE_PASS original_kyobo_ui=false");
                text.setText("Hub IPC fixture tests PASS\nOriginal Kyobo screens/resources/JNI NOT tested");hub.close();
            }
        } catch(Exception | LinkageError e) { fail(e.toString()); }
    }
    private void fail(String reason) {done=true;Log.e("HUB_QA","HUB_SUITE_FAIL "+reason);text.setText("FAIL "+reason);if(hub!=null)hub.close();}
    @Override public void onDestroy(){main.removeCallbacksAndMessages(null);if(hub!=null)hub.close();super.onDestroy();}
}
