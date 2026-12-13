package com.redouane.elmoukhtatifi;

import android.content.Context;
import android.util.Log;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Lives for the lifetime of the application process, not a particular activity. */
final class AgentEngine {
    static final ExecutorService IO = Executors.newFixedThreadPool(4,
            task -> new Thread(null, task, "rem-io", 4 * 1024 * 1024));
    private static PyObject engine;

    static File transfers(Context app) { return new File(app.getCacheDir(), "handoff"); }

    private static synchronized PyObject instance(Context app) {
        if (engine == null) {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(app));
            Python interpreter = Python.getInstance();
            File storage = new File(app.getNoBackupFilesDir(), "agent");
            engine = interpreter.getModule("rem_mobile").callAttr("MobileRuntime",
                    storage.getAbsolutePath(), transfers(app).getAbsolutePath(), new DeviceVault(app));
        }
        return engine;
    }

    static String request(Context app, String request) {
        try {
            return instance(app).callAttr("request", request).toString();
        } catch (Exception | LinkageError failure) {
            // Never log user text, a Python exception message or a key. Only class and source locations.
            Log.e("REM", "Local engine: " + failure.getClass().getSimpleName());
            StackTraceElement[] trace = failure.getStackTrace();
            for (int i = 0; i < Math.min(14, trace.length); i++) {
                Log.e("REM", String.valueOf(trace[i]));
            }
            return "{\"error\":\"mobile_engine\"}";
        }
    }

    private AgentEngine() {}
}
