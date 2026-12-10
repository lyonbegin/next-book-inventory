import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
public final class SequentialStartupCoordinatorTest {
    static final class M implements SequentialStartupCoordinator.Module {
        final String id; final CompletableFuture<Void> ready=new CompletableFuture<>(); int starts,opens;
        M(String id){this.id=id;} public String id(){return id;}
        public CompletionStage<Void> initialize(){starts++;return ready;}
        public CompletionStage<Void> openMain(){opens++;return CompletableFuture.completedFuture(null);}
    }
    static void check(boolean c,String m){if(!c)throw new AssertionError(m);}
    public static void main(String[] args){
        M a=new M("store"),b=new M("ebook"); AtomicInteger floating=new AtomicInteger(); List<String> log=new ArrayList<>(); CompletableFuture<Void> nav=new CompletableFuture<>();
        var host=new SequentialStartupCoordinator(List.of(a,b),(ids,select)->{check(ids.equals(List.of("store","ebook")),"navigation order");floating.incrementAndGet();return nav;},Runnable::run,log::add);
        var first=host.start();check(a.starts==1&&b.starts==0&&floating.get()==0,"A only");check(host.start()==first,"idempotence");
        a.ready.complete(null);check(b.starts==1&&floating.get()==0,"B only after A");
        b.ready.complete(null);check(floating.get()==1&&a.opens==0,"navigation after B");
        nav.complete(null);first.toCompletableFuture().join();check(a.opens==1&&b.opens==0&&host.state()==SequentialStartupCoordinator.State.READY,"default A");
        host.select("ebook").toCompletableFuture().join();check(b.opens==1&&b.starts==1&&a.starts==1,"switch without reinitialization");
        M fail=new M("fail"), skipped=new M("skipped");var f=new SequentialStartupCoordinator(List.of(fail,skipped),(ids,cb)->CompletableFuture.completedFuture(null),Runnable::run,x->{});f.start();fail.ready.completeExceptionally(new RuntimeException("test"));check(f.state()==SequentialStartupCoordinator.State.FAILED&&skipped.starts==0,"fail closed");
        System.out.println(String.join("\n",log));System.out.println("PASS sequential order, wait, no duplicate init, default, selection, failure isolation");
    }
}
