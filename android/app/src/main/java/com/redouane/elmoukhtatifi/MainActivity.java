package com.redouane.elmoukhtatifi;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebMessage;
import android.webkit.WebMessagePort;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.window.OnBackInvokedDispatcher;

/** Local assets + a private, origin-scoped MessagePort. No server, WebView URL from an intent,
 *  general JavaScript interface, or access to arbitrary Android paths. */
public final class MainActivity extends Activity {
    private static final int BLOCK = 32 * 1024;
    private static final int IN_LIMIT = 4 * 1024 * 1024 + 16384;
    private final StringBuilder pending = new StringBuilder();
    private final DocumentFlow documents = new DocumentFlow(this);
    private FrameLayout frame;
    private WebView web;
    private WebMessagePort port;
    private int generation;
    private LightChat light;

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        frame = new FrameLayout(this);
        setContentView(frame);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            frame.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets system = insets.getInsets(WindowInsets.Type.systemBars() |
                        WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(system.left, system.top, system.right, system.bottom);
                return WindowInsets.CONSUMED;
            });
            frame.requestApplyInsets();
        }
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::goBack);
        }
        if (currentProvider()) showPage();
        else showLight(false);
    }

    // Providers below Chromium 108 lack dynamic viewport units for the IME.
    // Don't make an old WebView a requirement even to use the local tools.
    private boolean currentProvider() {
        try {
            PackageInfo info = WebView.getCurrentWebViewPackage();
            return info != null && info.versionName != null &&
                    Integer.parseInt(info.versionName.split("[.]", 2)[0]) >= 108;
        } catch (LinkageError | RuntimeException unavailable) {
            return false;
        }
    }

    private void showLight(boolean fallback) {
        if (isFinishing() || isDestroyed()) return;
        clearPage();
        applyTheme(false);
        light = new LightChat(this, frame, this::showPage);
        if (fallback) light.fallback();
        frame.addView(light.root);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void showPage() {
        clearPage();
        try {
            web = new WebView(this);
            web.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
            web.setSaveEnabled(false);
            web.setFilterTouchesWhenObscured(true);
            web.setOverScrollMode(View.OVER_SCROLL_NEVER);
            web.setHorizontalScrollBarEnabled(false);
            web.setVerticalScrollBarEnabled(false);
            WebSettings settings = web.getSettings();
            // Only packaged JavaScript is permitted by LocalAssets, navigation rules and CSP.
            settings.setJavaScriptEnabled(true);
            settings.setDomStorageEnabled(true);
            settings.setAllowFileAccess(false);
            settings.setAllowContentAccess(false);
            settings.setGeolocationEnabled(false);
            settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
            settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
            settings.setSupportMultipleWindows(false);
            settings.setJavaScriptCanOpenWindowsAutomatically(false);
            settings.setMediaPlaybackRequiresUserGesture(true);
            web.setWebChromeClient(new WebChromeClient() {
                @Override public void onPermissionRequest(PermissionRequest request) { request.deny(); }
            });
            web.setWebViewClient(new WebViewClient() {
                @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                    return LocalAssets.serve(getAssets(), req);
                }
                @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                    return true; // No embedded web browsing, redirects or deep links.
                }
                @Override public void onPageFinished(WebView view, String url) {
                    if (view == web && port == null && LocalAssets.PAGE.equals(url) &&
                            LocalAssets.PAGE.equals(view.getUrl())) connect(view);
                }
                @Override public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                    if (req.isForMainFrame() && view == web) loadFailure();
                }
                @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                    if (view == web) showLight(true);
                    return true;
                }
            });
            frame.addView(web, new FrameLayout.LayoutParams(-1, -1));
            applyTheme(getPreferences(MODE_PRIVATE).getBoolean("dark", false));
            web.loadUrl(LocalAssets.PAGE);
            int opening = generation;
            frame.postDelayed(() -> {
                if (opening == generation && web != null && port == null) showLight(true);
            }, 30000);
        } catch (RuntimeException | LinkageError unavailable) {
            loadFailure();
        }
    }

    private void loadFailure() {
        // Defer removal until WebView has finished its current callback.
        int failed = generation;
        frame.post(() -> { if (failed == generation) showLight(true); });
    }

    private void connect(WebView view) {
        WebMessagePort[] ports = view.createWebMessageChannel();
        port = ports[0];
        final int channel = generation;
        port.setWebMessageCallback(new WebMessagePort.WebMessageCallback() {
            @Override public void onMessage(WebMessagePort source, WebMessage message) {
                if (generation != channel || port == null || web != view || !LocalAssets.PAGE.equals(view.getUrl())) return;
                receive(message.getData());
            }
        });
        view.postWebMessage(new WebMessage("rem:port", new WebMessagePort[]{ports[1]}),
                Uri.parse(LocalAssets.ORIGIN));
    }

    /** Per-message framing avoids the Android IPC limit. Only the fixed list of operations below exists. */
    private void receive(String frameData) {
        if (frameData == null || frameData.isEmpty() || frameData.length() > BLOCK + 1 ||
                pending.length() + frameData.length() > IN_LIMIT || "+.".indexOf(frameData.charAt(0)) < 0) {
            pending.setLength(0);
            return;
        }
        pending.append(frameData, 1, frameData.length());
        if (frameData.charAt(0) == '+') return;
        String[] parts = pending.toString().split(":", 3);
        pending.setLength(0);
        if (pending.capacity() > 131072) pending.trimToSize();
        if (parts.length != 3 || !parts[0].matches("[0-9]{1,10}")) return;
        final String id = parts[0];
        final String data = parts[2];
        final int channel = generation;
        switch (parts[1]) {
            case "api":
                Context app = getApplicationContext();
                AgentEngine.IO.execute(() -> {
                    String response = AgentEngine.request(app, data);
                    runOnUiThread(() -> reply(id, channel, response));
                });
                return;
            case "theme":
                boolean dark = data.equals("true");
                getPreferences(MODE_PRIVATE).edit().putBoolean("dark", dark).apply();
                applyTheme(dark);
                reply(id, channel, "{\"result\":true}");
                return;
            case "save":
            case "pick":
                documents.start(id, channel, "save".equals(parts[1]), data);
                return;
            case "source":
                if (data.matches("https://(ar|fr|es|en)\\.wikipedia\\.org/\\?curid=[1-9][0-9]{0,15}")) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(data)).addCategory(Intent.CATEGORY_BROWSABLE));
                        reply(id, channel, "{\"result\":true}");
                        return;
                    } catch (RuntimeException unavailable) {
                        reply(id, channel, "{\"error\":\"source_unavailable\"}");
                        return;
                    }
                }
                break;
            default: break;
        }
        reply(id, channel, "{\"error\":\"invalid_input\"}");
    }

    void reply(String id, int channel, String payload) {
        if (isFinishing() || isDestroyed() || port == null || generation != channel) return;
        if (payload.length() > 12 * 1024 * 1024) payload = "{\"error\":\"body_too_large\"}";
        String answer = id + ":" + payload;
        try {
            for (int from = 0; from < answer.length();) {
                int until = Math.min(from + BLOCK, answer.length());
                if (until < answer.length() && Character.isHighSurrogate(answer.charAt(until-1))) --until;
                String marker = until == answer.length() ? "." : "+";
                port.postMessage(new WebMessage(marker + answer.substring(from, until)));
                from = until;
            }
        } catch (IllegalStateException lostChannel) {
            loadFailure();
        }
    }

    @SuppressWarnings("deprecation")
    private void applyTheme(boolean dark) {
        int background = dark ? Color.rgb(19,20,29) : Color.WHITE;
        if (web != null) web.setBackgroundColor(background);
        frame.setBackgroundColor(background);
        if (Build.VERSION.SDK_INT >= 30) {
            int flags = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS |
                    WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            WindowInsetsController controller = getWindow().getInsetsController();
            if (controller != null) controller.setSystemBarsAppearance(dark ? 0 : flags, flags);
            if (Build.VERSION.SDK_INT < 35) {
                getWindow().setStatusBarColor(Color.TRANSPARENT);
                getWindow().setNavigationBarColor(Color.TRANSPARENT);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(dark ? 0 :
                    View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
            getWindow().setStatusBarColor(background);
            if (Build.VERSION.SDK_INT >= 27) getWindow().setNavigationBarColor(background);
        }
    }

    private void goBack() {
        if (web == null || port == null) { moveTaskToBack(true); return; }
        web.evaluateJavascript("Boolean(window.remBack && window.remBack())", handled -> {
            if (!"true".equals(handled) && !isDestroyed()) moveTaskToBack(true);
        });
    }
    // Android 13+ is registered with OnBackInvokedDispatcher in onCreate. This
    // Activity callback is retained exclusively for Android 8 through Android 12L.
    @SuppressLint("GestureBackNavigation")
    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (Build.VERSION.SDK_INT < 33) goBack();
        else super.onBackPressed();
    }
    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == DocumentFlow.REQUEST) documents.finish(result, data);
    }
    @Override protected void onPause() {
        if (web != null) web.onPause();
        super.onPause();
    }
    @Override protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
    }
    private void clearPage() {
        generation++;
        if (light != null) {
            frame.removeView(light.root);
            light = null;
        }
        pending.setLength(0);
        if (port != null) {
            try { port.close(); } catch (IllegalStateException ignored) { /* already closed */ }
            port = null;
        }
        documents.destroy();
        if (web != null) {
            WebView old = web;
            web = null;
            frame.removeView(old);
            old.destroy();
        }
    }
    @Override protected void onDestroy() {
        clearPage();
        super.onDestroy();
    }
}
