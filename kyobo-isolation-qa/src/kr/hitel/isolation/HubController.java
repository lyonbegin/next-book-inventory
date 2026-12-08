package kr.hitel.isolation;

import android.content.*;
import android.os.*;
import android.util.Log;
import java.util.*;

/** Main-thread controller. The owning Service creates its loader in its own process.
 * READY means the configured fixture adapter completed, not original Kyobo UI ready.
 */
public final class HubController implements AutoCloseable {
    public enum State { STOPPED, BINDING, INITIALIZING, READY, STOPPING, FAILED }
    public interface Listener { void changed(String owner, State state, Bundle evidence); }
    private final Context context;
    private final Listener listener;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Map<String, Slot> slots = new LinkedHashMap<>();
    private boolean closed;
    private final class Slot {
        final String owner; final Class<?> service;
        State state = State.STOPPED; String token = ""; String mode = "normal";
        Messenger remote; Connection connection; Runnable timeout; int pid;
        Slot(String owner, Class<?> service) { this.owner=owner; this.service=service; }
    }
    public HubController(Context context, Listener listener) {
        this.context=context.getApplicationContext(); this.listener=listener;
        slots.put("store",new Slot("store", ModuleService.Store.class));
        slots.put("ebook",new Slot("ebook", ModuleService.Ebook.class));
    }
    private void thread() {
        if (Looper.myLooper()!=Looper.getMainLooper()) throw new IllegalStateException("Main thread required");
    }
    private Slot slot(String owner) {
        Slot s=slots.get(owner); if(s==null) throw new IllegalArgumentException("Unknown owner"); return s;
    }
    public State state(String owner) { thread(); return slot(owner).state; }
    public int pid(String owner) { thread(); return slot(owner).pid; }
    public void start(String owner) { startFixture(owner,"normal",15000); }
    public void startOriginal(String owner) { startFixture(owner,"original",120000); }
    // Fault modes are fixture-only tests; this class is in the QA application.
    void startFixture(String owner,String mode,long timeoutMs) {
        thread(); if(closed) throw new IllegalStateException("Closed");
        Slot s=slot(owner);
        if(s.state==State.BINDING || s.state==State.INITIALIZING || s.state==State.READY) return;
        if(s.state==State.STOPPING) throw new IllegalStateException("Await STOPPED acknowledgement");
        s.token=UUID.randomUUID().toString(); s.mode=mode; s.pid=0;
        Connection c=new Connection(s,s.token); s.connection=c;
        transition(s,State.BINDING,new Bundle());
        arm(s,timeoutMs,"initialization timeout");
        try {
            c.attempted=true;
            if(!context.bindService(new Intent(context,s.service),c,Context.BIND_AUTO_CREATE)) fail(s,"bind rejected");
        } catch(RuntimeException e) { fail(s,"bind: "+e); }
    }
    public void stop(String owner) {
        thread(); Slot s=slot(owner);
        if(s.state==State.STOPPED || s.state==State.STOPPING) return;
        if(s.remote==null) { detach(s); transition(s,State.STOPPED,new Bundle()); return; }
        transition(s,State.STOPPING,new Bundle()); arm(s,5000,"stop acknowledgement timeout");
        send(s,ModuleService.STOP);
    }
    void killFixture(String owner) {
        Slot s=slot(owner); if(s.state!=State.READY) throw new IllegalStateException("Not ready");
        send(s,ModuleService.KILL_FIXTURE);
    }
    private final class Connection implements ServiceConnection {
        final Slot s; final String token; boolean attempted;
        final Messenger replies;
        Connection(Slot s,String token) {
            this.s=s; this.token=token;
            replies=new Messenger(new Handler(Looper.getMainLooper()) {
                @Override public void handleMessage(Message msg) { receive(Connection.this,msg); }
            });
        }
        boolean current() { return !closed && s.connection==this && token.equals(s.token); }
        @Override public void onServiceConnected(ComponentName n,IBinder binder) {
            if(!current()) return;
            s.remote=new Messenger(binder); transition(s,State.INITIALIZING,new Bundle()); send(s,ModuleService.INIT);
        }
        @Override public void onServiceDisconnected(ComponentName n) { if(current()) fail(s,"process disconnected"); }
        @Override public void onBindingDied(ComponentName n) { if(current()) fail(s,"binding died"); }
        @Override public void onNullBinding(ComponentName n) { if(current()) fail(s,"null binding"); }
    }
    private void send(Slot s,int what) {
        if(s.remote==null || s.connection==null) { fail(s,"no IPC connection"); return; }
        Message m=Message.obtain(null,what); m.replyTo=s.connection.replies;
        Bundle b=new Bundle(); b.putString("owner",s.owner); b.putString("token",s.token); b.putString("mode",s.mode); m.setData(b);
        try { s.remote.send(m); } catch(RemoteException e) { fail(s,"IPC: "+e); }
    }
    private void receive(Connection c,Message m) {
        if(!c.current()) return;
        Slot s=c.s; Bundle b=m.getData();
        if(!s.owner.equals(b.getString("owner")) || !s.token.equals(b.getString("token"))) {
            Log.i("HUB_QA","STALE_REPLY_IGNORED "+s.owner); return;
        }
        if(m.what==ModuleService.READY && s.state==State.INITIALIZING) {
            int pid=b.getInt("pid");
            if(pid<=0 || pid==android.os.Process.myPid() || !s.owner.equals(b.getString("value"))) { fail(s,"invalid owner/PID result"); return; }
            for(Slot other:slots.values()) if(other!=s && other.state==State.READY && other.pid==pid) { fail(s,"owners share process"); return; }
            if (s.mode.equals("original") && (!"original".equals(b.getString("adapter")) || b.getInt("classCount")<=0 || b.getInt("partCount")<=0 || b.getBoolean("originalUi") || !(context.getPackageName()+":"+s.owner).equals(b.getString("process")))) { fail(s,"invalid original probe evidence"); return; }
            s.pid=pid; cancelTimeout(s); transition(s,State.READY,b);
        } else if(m.what==ModuleService.ERROR && s.state==State.INITIALIZING) {
            fail(s,b.getString("error","initialization failed"));
        } else if(m.what==ModuleService.STOPPED && s.state==State.STOPPING) {
            detach(s); transition(s,State.STOPPED,b);
        }
    }
    private void arm(Slot s,long ms,String error) {
        cancelTimeout(s); String token=s.token;
        s.timeout=()->{ if(token.equals(s.token) && s.connection!=null) fail(s,error); };
        main.postDelayed(s.timeout,ms);
    }
    private void cancelTimeout(Slot s) { if(s.timeout!=null) main.removeCallbacks(s.timeout); s.timeout=null; }
    private void detach(Slot s) {
        cancelTimeout(s); Connection c=s.connection; s.connection=null; s.remote=null; s.pid=0; s.token="";
        if(c!=null && c.attempted) {
            try { context.unbindService(c); } catch(IllegalArgumentException e) { Log.w("HUB_QA","unbind already released",e); }
        }
    }
    private void fail(Slot s,String reason) {
        detach(s); Bundle b=new Bundle(); b.putString("error",reason); transition(s,State.FAILED,b);
    }
    private void transition(Slot s,State state,Bundle evidence) {
        s.state=state;
        Log.i("HUB_QA","STATE "+s.owner+" "+state+" pid="+s.pid+" "+evidence.getString("error",""));
        // Dispatch after internal bookkeeping; observers may request the next operation.
        Bundle copy=new Bundle(evidence);
        main.post(()->{ if(!closed) listener.changed(s.owner,state,copy); });
    }
    @Override public void close() {
        thread(); closed=true;
        for(Slot s:slots.values()) { detach(s); s.state=State.STOPPED; }
    }
}
