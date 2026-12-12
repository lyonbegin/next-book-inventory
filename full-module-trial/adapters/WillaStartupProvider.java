package kr.reader.adapter;

import android.content.*;
import android.content.pm.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;

/** Welaaa 3.9.107 AndroidX Startup entry. Runs in the guest loader, once, at
 * the original provider position. Uses the actual registered component name.
 * o2.a is the AppInitializer shipped by this version of Welaaa. */
public final class WillaStartupProvider extends ContentProvider {
    private static final String ALIAS =
        "kr.reader.unified.alias.willa.androidx.startup.InitializationProvider";
    private static final String WORK = "androidx.work.WorkManagerInitializer";

    @Override public boolean onCreate() {
        Context ctx = getContext();
        if (ctx == null) throw new IllegalStateException("No provider context");
        try {
            ComponentName component = new ComponentName(ctx.getPackageName(), ALIAS);
            ProviderInfo info = ctx.getPackageManager().getProviderInfo(
                component, PackageManager.GET_META_DATA);
            if (!ALIAS.equals(info.name) || !(ctx.getPackageName()+":willa").equals(info.processName))
                throw new IllegalStateException("Wrong startup component");
            Bundle metadata = info.metaData;
            if (metadata == null || !"androidx.startup".equals(metadata.getString(WORK)))
                throw new IllegalStateException("Missing Welaaa startup metadata");
            Context application = ctx.getApplicationContext();
            if (application == null) throw new IllegalStateException("No Welaaa application");
            Log.i("ReaderGuest", "WILLA_STARTUP_BEGIN entries=" + metadata.size());
            o2.a initializer = o2.a.c(application);
            initializer.a(new Bundle(metadata));
            Class<?> work = Class.forName(WORK, false, getClass().getClassLoader());
            boolean ready = initializer.a.containsKey(work);
            Log.println(ready ? Log.INFO : Log.ERROR, "ReaderGuest",
                "WILLA_STARTUP_RETURN workManagerRegistered=" + ready);
            return true;
        } catch (PackageManager.NameNotFoundException | ClassNotFoundException ex) {
            throw new IllegalStateException("Welaaa Startup lookup failed", ex);
        }
    }

    @Override public Cursor query(Uri u,String[] p,String s,String[] a,String o){throw new UnsupportedOperationException();}
    @Override public String getType(Uri u){throw new UnsupportedOperationException();}
    @Override public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
    @Override public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
    @Override public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
}
