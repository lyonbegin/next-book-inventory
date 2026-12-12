package kr.reader.adapter;

import android.content.Context;
import android.util.Log;
import kr.reader.unified.GuestRuntime;

/** Loaded by the same PathClassLoader as the original ApplicationMain. */
public final class MillieApplication extends android.support.v4.soft.ApplicationMain {
    @Override protected void attachBaseContext(Context base) {
        // getResources() on this Application is invalid until its base is attached.
        GuestRuntime.beforeMillieAttach(base);
        Log.i("ReaderGuest", "MILLIE_ATTACH_BEGIN");
        super.attachBaseContext(base);
        Log.i("ReaderGuest", "MILLIE_ATTACH_RETURN");
    }

    @Override public void onCreate() {
        Log.i("ReaderGuest", "MILLIE_ONCREATE_BEGIN");
        super.onCreate();
        Log.i("ReaderGuest", "MILLIE_ONCREATE_RETURN");
    }
}
