package com.redouane.elmoukhtatifi;

import android.app.Activity;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.SystemClock;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Native conversation for old or missing WebView providers. It goes through the
 *  exact same request, policy, approval, history and verification paths as the full UI. */
final class LightChat {
    private final Activity activity;
    private final Context app;
    final View root;
    private final LinearLayout feed;
    private final ScrollView scroll;
    private final EditText input;
    private final Button send;
    private final Button openFull;
    private String conversation;
    private boolean busy;

    LightChat(Activity activity, FrameLayout parent, Runnable full) {
        this.activity = activity;
        app = activity.getApplicationContext();
        root = activity.getLayoutInflater().inflate(R.layout.light_chat, parent, false);
        feed = root.findViewById(R.id.light_feed);
        scroll = root.findViewById(R.id.light_scroll);
        input = root.findViewById(R.id.light_message);
        send = root.findViewById(R.id.light_send);
        openFull = root.findViewById(R.id.open_full);
        style(openFull, "#EFEDFF");
        openFull.setOnClickListener(view -> full.run());
        style(send, "#6045E8");
        send.setOnClickListener(view -> submit(input.getText().toString()));
        GradientDrawable box = shape(Color.WHITE);
        box.setStroke(dp(1), Color.rgb(216, 213, 235));
        root.findViewById(R.id.input_box).setBackground(box);
        Button example = root.findViewById(R.id.example);
        style(example, "#EDE9FF");
        example.setOnClickListener(v -> submit(activity.getString(R.string.example)));
        Button tasks = root.findViewById(R.id.task_list);
        style(tasks, "#EAF2FF");
        tasks.setOnClickListener(v -> submit(activity.getString(R.string.task_list)));
        Button summary = root.findViewById(R.id.summary);
        style(summary, "#E2F6F0");
        summary.setOnClickListener(v -> {
            String prefix = activity.getString(R.string.summary_prefix);
            if (!input.getText().toString().startsWith(prefix)) input.getText().insert(0, prefix);
            input.setSelection(input.length());
            input.requestFocus();
            activity.getSystemService(InputMethodManager.class).showSoftInput(input, 0);
        });
    }

    void fallback() {
        ((TextView) root.findViewById(R.id.open_hint)).setText(R.string.fallback_hint);
    }

    private int dp(int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }

    private GradientDrawable shape(int color) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(16));
        return drawable;
    }

    private void style(Button button, String color) {
        button.setBackground(new RippleDrawable(ColorStateList.valueOf(0x215d49d5),
                shape(Color.parseColor(color)), null));
        button.setFilterTouchesWhenObscured(true);
        button.setAllCaps(false);
        button.setElevation(0);
    }

    private TextView text(CharSequence body, int size, boolean bold) {
        TextView text = new TextView(activity);
        text.setText(body);
        text.setTextSize(TypedValue.COMPLEX_UNIT_SP, size);
        text.setTextColor(bold ? 0xff5035c6 : 0xff211e36);
        text.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
        if (bold) text.setTypeface(Typeface.DEFAULT_BOLD);
        text.setLineSpacing(dp(3), 1f);
        text.setPadding(0, dp(4), 0, dp(4));
        return text;
    }

    private LinearLayout panel(int color) {
        LinearLayout wrap = new LinearLayout(activity);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(dp(15), dp(9), dp(15), dp(9));
        wrap.setBackground(shape(color));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(8);
        feed.addView(wrap, params);
        return wrap;
    }

    private void find(View item) {
        scroll.post(() -> scroll.scrollTo(0, item.getTop()));
    }

    private void bubble(boolean user, String value) {
        feed.setGravity(Gravity.TOP);
        root.findViewById(R.id.welcome).setVisibility(View.GONE);
        LinearLayout wrap = panel(user ? 0xffefedff : 0xfff3f4fa);
        wrap.addView(text(activity.getText(user ? R.string.user_label : R.string.answer), 13, true));
        TextView content = text(value, 16, false);
        content.setTextIsSelectable(true);
        wrap.addView(content);
        // Limit the active view tree. The full transcript remains in SQLite.
        while (feed.getChildCount() > 25) feed.removeViewAt(1);
        find(wrap);
    }

    private void running(boolean active, boolean awaiting) {
        busy = active || awaiting;
        input.setEnabled(!busy);
        send.setEnabled(!busy);
        send.setAlpha(busy ? 0.48f : 1f);
        openFull.setEnabled(!active);
        root.findViewById(R.id.input_box).setVisibility(awaiting ? View.GONE : View.VISIBLE);
        root.findViewById(R.id.progress_box).setVisibility(active ? View.VISIBLE : View.GONE);
    }

    private void submit(String message) {
        if (busy || message.trim().isEmpty()) return;
        try {
            JSONObject body = new JSONObject().put("message", message).put("conversation_id", conversation);
            if (message.equals(input.getText().toString())) input.setText("");
            activity.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(input.getWindowToken(), 0);
            bubble(true, message);
            issue("/runs", body);
        } catch (JSONException invalid) {
            report("invalid_input");
        }
    }

    private static final class ApiFailure extends Exception {
        final String code;
        ApiFailure(String code) { this.code = code; }
    }

    private JSONObject request(String path, JSONObject body) throws ApiFailure, JSONException {
        JSONObject packet = new JSONObject().put("method", body == null ? "GET" : "POST")
                .put("path", path).put("body", body);
        JSONObject response = new JSONObject(AgentEngine.request(app, packet.toString()));
        if (!response.has("result")) throw new ApiFailure(response.optString("error", "invalid_input"));
        return response.getJSONObject("result");
    }

    private void issue(String path, JSONObject body) {
        running(true, false);
        AgentEngine.IO.execute(() -> {
            try {
                JSONObject run = request(path, body);
                long deadline = SystemClock.elapsedRealtime() + 180000;
                while (run.getString("status").matches("queued|running")) {
                    if (SystemClock.elapsedRealtime() >= deadline) throw new ApiFailure("timeout");
                    Thread.sleep(500);
                    run = request("/runs/" + run.getString("id"), null);
                }
                final JSONObject finished = run;
                String cid = finished.getString("conversation_id");
                String answer = "";
                if (!"waiting".equals(finished.getString("status"))) {
                    JSONArray messages = request("/conversations/" + cid, null).getJSONArray("messages");
                    if (messages.length() > 0) {
                        JSONObject last = messages.getJSONObject(messages.length() - 1);
                        if ("assistant".equals(last.getString("role"))) answer = last.getString("content");
                    }
                }
                final String value = answer;
                activity.runOnUiThread(() -> {
                    if (!root.isAttachedToWindow()) return;
                    conversation = cid;
                    if ("waiting".equals(finished.optString("status"))) {
                        review(finished);
                        return;
                    }
                    running(false, false);
                    if (!value.isEmpty()) {
                        boolean numeric = finished.optJSONArray("steps").length() == 1 &&
                                "calculate".equals(finished.optJSONArray("steps").optJSONObject(0).optString("tool"));
                        bubble(false, numeric ? value.replace("**", "") : value);
                    }
                    if (!finished.isNull("error")) report(finished.optString("error"));
                    else if (value.isEmpty()) report("no_output");
                });
            } catch (ApiFailure error) {
                activity.runOnUiThread(() -> report(error.code));
            } catch (Exception error) {
                activity.runOnUiThread(() -> report("invalid_response"));
            }
        });
    }

    private void report(String code) {
        if (!root.isAttachedToWindow()) return;
        running(false, false);
        int label;
        switch (code) {
            case "model_required": case "key_required": label = R.string.need_model; break;
            case "bad_expression": label = R.string.expression; break;
            case "mobile_engine": label = R.string.engine_error; break;
            case "denied": label = R.string.denied; break;
            default: label = R.string.error_code;
        }
        bubble(false, activity.getString(label, code));
    }

    private void review(JSONObject run) {
        try {
            JSONObject preview = run.getJSONObject("preview");
            String path = "/runs/" + run.getString("id") + "/decision";
            String challenge = run.getString("challenge");
            String details = preview.toString(2);
            boolean external = preview.getString("risk").matches("network|model");
            running(false, true);
            LinearLayout wrap = panel(0xfffff4df);
            wrap.addView(text(activity.getString(external ? R.string.review_network : R.string.review), 15, true));
            TextView data = text(details, 14, false);
            data.setTextDirection(View.TEXT_DIRECTION_LTR);
            data.setTextIsSelectable(true);
            wrap.addView(data);
            for (boolean allow : new boolean[]{false, true}) {
                Button decide = new Button(activity);
                decide.setText(allow ? R.string.approve : R.string.decline);
                decide.setTextColor(allow ? Color.WHITE : 0xff51429b);
                style(decide, allow ? "#6045E8" : "#FFFFFF");
                JSONObject decision = new JSONObject().put("allow", allow).put("challenge", challenge);
                decide.setOnClickListener(v -> {
                    if (wrap.getParent() != feed) return;
                    feed.removeView(wrap);
                    issue(path, decision);
                });
                LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
                params.topMargin = dp(8);
                wrap.addView(decide, params);
            }
            find(wrap);
        } catch (JSONException invalid) {
            report("invalid_response");
        }
    }
}
