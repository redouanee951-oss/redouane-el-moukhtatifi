package com.redouane.elmoukhtatifi;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContextWrapper;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.nio.file.Files;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/** Separate, same-signature instrumentation APK, never compiled into the release.
 *  Runs the installed engine in a disposable local workspace on an Android AVD. */
public final class EngineSmoke extends Instrumentation {
    private Context isolated;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    private void progress(String detail) {
        Bundle result = new Bundle();
        result.putString("stage", detail);
        sendStatus(0, result);
        Log.i("REM", "Device test: " + detail);
    }

    private JSONObject call(String path, JSONObject body) throws Exception {
        JSONObject packet = new JSONObject().put("method", body == null ? "GET" : "POST")
                .put("path", path).put("body", body);
        Future<String> response = AgentEngine.IO.submit(() -> AgentEngine.request(isolated, packet.toString()));
        JSONObject wrapper = new JSONObject(response.get(12, TimeUnit.MINUTES));
        if (!wrapper.has("result")) throw new AssertionError(wrapper.optString("error", "request"));
        return wrapper.getJSONObject("result");
    }

    @Override public void onStart() {
        int code = Activity.RESULT_CANCELED;
        Bundle info = new Bundle();
        try {
            if (!Build.HARDWARE.contains("ranchu") && !Build.HARDWARE.contains("goldfish")) {
                throw new AssertionError("Use a disposable Android emulator");
            }
            Context app = getTargetContext().getApplicationContext();
            File data = Files.createTempDirectory(app.getCacheDir().toPath(), "smoke-").toFile();
            isolated = new ContextWrapper(app) {
                @Override public File getNoBackupFilesDir() { return data; }
                @Override public File getCacheDir() { return data; }
            };
            progress("Start packaged Python, SQLite and API");
            JSONObject state = call("/state", null);
            if (!"offline".equals(state.getJSONObject("preferences").getString("provider")) ||
                    state.getJSONArray("agents").length() != 8 || state.getJSONArray("tools").length() != 19) {
                throw new AssertionError("metadata");
            }
            progress("8 agents and 19 tools, offline");
            JSONObject run = call("/runs", new JSONObject().put("message", "احسب 12 × 8"));
            long until = SystemClock.elapsedRealtime() + 180000;
            while (run.getString("status").matches("queued|running") && SystemClock.elapsedRealtime() < until) {
                SystemClock.sleep(300);
                run = call("/runs/" + run.getString("id"), null);
            }
            if (!"succeeded".equals(run.getString("status"))) throw new AssertionError("run");
            JSONArray messages = call("/conversations/" + run.getString("conversation_id"), null)
                    .getJSONArray("messages");
            if (!messages.getJSONObject(messages.length()-1).getString("content").contains("96")) {
                throw new AssertionError("arithmetic");
            }
            progress("PASS: 12 x 8 = 96, re-read from conversation");
            info.putString("result", "PASS");
            code = Activity.RESULT_OK;
        } catch (Throwable failure) {
            info.putString("result", "FAIL: " + failure.getClass().getSimpleName());
            Log.e("REM", "Device test: " + failure.getClass().getSimpleName());
            if (failure instanceof AssertionError) info.putString("assertion", failure.getMessage());
        }
        finish(code, info);
    }
}
