package com.redouane.elmoukhtatifi;

import android.content.res.AssetManager;
import android.net.Uri;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Pattern;

/** Exact allow-list: the rendered UI can load files packaged with this APK and nothing else. */
final class LocalAssets {
    static final String ORIGIN = "https://appassets.androidplatform.net";
    static final String PAGE = ORIGIN + "/";
    private static final Pattern FILES = Pattern.compile(
            "(?:app|ui|chat|pages|library|center|android|boot|compat)\\.js|(?:base|chat|pages|library|android)\\.css|" +
            "assets/(?:orb\\.webp|(?:icons|brand)\\.svg|(?:inter|noto-sans-arabic)\\.woff2)");
    private static final String POLICY = "default-src 'none'; connect-src 'none'; script-src 'self'; " +
            "img-src 'self' data:; font-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; " +
            "form-action 'self'; base-uri 'none'; frame-src 'none'; frame-ancestors 'none'; worker-src 'none'";

    private static WebResourceResponse denied() {
        return new WebResourceResponse("text/plain", "utf-8", 403, "Denied", new HashMap<>(),
                new ByteArrayInputStream(new byte[0]));
    }

    private static String mime(String file) {
        if (file.endsWith(".html")) return "text/html";
        if (file.endsWith(".js")) return "text/javascript";
        if (file.endsWith(".css")) return "text/css";
        if (file.endsWith(".svg")) return "image/svg+xml";
        if (file.endsWith(".woff2")) return "font/woff2";
        return "image/webp";
    }

    static WebResourceResponse serve(AssetManager assets, WebResourceRequest request) {
        Uri uri = request.getUrl();
        String url = uri.buildUpon().fragment(null).build().toString();
        if (!"GET".equals(request.getMethod())) return denied();
        String name;
        if (request.isForMainFrame() && PAGE.equals(url)) {
            name = "mobile.html";
        } else if (!request.isForMainFrame() && url.startsWith(PAGE + "static/")) {
            name = url.substring((PAGE + "static/").length());
            if (!FILES.matcher(name).matches()) return denied();
        } else {
            return denied();
        }
        try {
            InputStream content = assets.open(name);
            Map<String, String> headers = new HashMap<>();
            headers.put("Content-Security-Policy", POLICY);
            headers.put("Cache-Control", "no-store");
            headers.put("X-Content-Type-Options", "nosniff");
            headers.put("Referrer-Policy", "no-referrer");
            String mime = mime(name);
            String encoding = mime.startsWith("text/") || mime.equals("image/svg+xml") ? "UTF-8" : null;
            return new WebResourceResponse(mime, encoding, 200, "OK", headers, content);
        } catch (IOException failure) {
            return denied();
        }
    }

    private LocalAssets() {}
}
