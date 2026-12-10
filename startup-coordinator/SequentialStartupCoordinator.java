import java.util.*;
import java.util.concurrent.*;
import java.util.function.*;

/** A host-owned startup controller. No third-party screen or initialization code is embedded. */
public final class SequentialStartupCoordinator {
    public interface Module {
        String id();
        CompletionStage<Void> initialize();
        CompletionStage<Void> openMain();
    }
    public interface FloatingNavigation {
        CompletionStage<Void> initialize(List<String> moduleIds, Function<String, CompletionStage<Void>> onSelection);
    }
    public enum State { NEW, INITIALIZING, READY, FAILED }
    private final List<Module> modules;
    private final Map<String,Module> byId;
    private final FloatingNavigation navigation;
    private final Executor lifecycleExecutor;
    private final Consumer<String> events;
    private State state=State.NEW;
    private CompletableFuture<Void> startFuture;
    public SequentialStartupCoordinator(List<Module> modules, FloatingNavigation navigation, Executor lifecycleExecutor, Consumer<String> events) {
        if (modules.isEmpty()) throw new IllegalArgumentException("at least one module required");
        this.modules=List.copyOf(modules);this.navigation=Objects.requireNonNull(navigation);
        this.lifecycleExecutor=Objects.requireNonNull(lifecycleExecutor);this.events=Objects.requireNonNull(events);
        LinkedHashMap<String,Module> ids=new LinkedHashMap<>();
        for(Module module:this.modules) if(ids.putIfAbsent(module.id(),module)!=null) throw new IllegalArgumentException("duplicate module id");
        byId=Collections.unmodifiableMap(ids);
    }
    public synchronized State state(){return state;}
    public synchronized CompletionStage<Void> start(){
        if(startFuture!=null)return startFuture;
        state=State.INITIALIZING;
        // Store the future before dispatching; repeated lifecycle calls reuse the same sequence.
        startFuture=new CompletableFuture<>();
        CompletableFuture<Void> chain=CompletableFuture.completedFuture(null);
        for(Module module:modules){
            chain=chain.thenComposeAsync(v->{events.accept("INIT_BEGIN:"+module.id());return module.initialize();},lifecycleExecutor)
                .thenRunAsync(()->events.accept("INIT_END:"+module.id()),lifecycleExecutor);
        }
        chain=chain.thenComposeAsync(v->{events.accept("FLOATING_INIT_BEGIN");return navigation.initialize(List.copyOf(byId.keySet()),this::select);},lifecycleExecutor)
            .thenRunAsync(()->events.accept("FLOATING_INIT_END"),lifecycleExecutor)
            .thenComposeAsync(v->{events.accept("OPEN_DEFAULT:"+modules.get(0).id());return modules.get(0).openMain();},lifecycleExecutor);
        chain.whenComplete((v,error)->{
            synchronized(this){state=error==null?State.READY:State.FAILED;}
            if(error==null)startFuture.complete(null);else startFuture.completeExceptionally(error);
        });
        return startFuture;
    }
    public CompletionStage<Void> select(String id){
        Module m=byId.get(id);
        if(m==null)return CompletableFuture.failedFuture(new IllegalArgumentException("unknown module id"));
        if(state()!=State.READY)return CompletableFuture.failedFuture(new IllegalStateException("initialization not finished"));
        return CompletableFuture.completedFuture(null).thenComposeAsync(v->{events.accept("OPEN_SELECTED:"+id);return m.openMain();},lifecycleExecutor);
    }
}
