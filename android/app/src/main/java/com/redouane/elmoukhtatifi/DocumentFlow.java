package com.redouane.elmoukhtatifi;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.util.Base64;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/** Only the system picker grants one document URI at a time. No storage permission. */
final class DocumentFlow {
    static final int REQUEST = 524;
    private final MainActivity host;
    private Job pending;

    DocumentFlow(MainActivity host) { this.host = host; }

    static final class Job {
        final String id;
        final int channel;
        final boolean save;
        boolean backup;
        byte[] text;
        File handoff;

        Job(String id, int channel, boolean save) {
            this.id = id;
            this.channel = channel;
            this.save = save;
        }

        void release() {
            if (handoff != null) handoff.delete();
            text = null;
        }
    }

    void start(String id, int channel, boolean save, String payload) {
        if (pending != null) {
            host.reply(id, channel, "{\"error\":\"busy\"}");
            return;
        }
        Job job = new Job(id, channel, save);
        Intent intent = new Intent(save ? Intent.ACTION_CREATE_DOCUMENT : Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        try {
            JSONObject request = new JSONObject(payload);
            if (save) {
                String filename = request.getString("filename");
                if (filename.length() > 100 || !filename.matches("[\\p{L}\\p{N}_.+() -]+\\.[a-zA-Z0-9]+")) {
                    throw new IOException("Bad name");
                }
                String type = "text/plain";
                if (request.has("ticket")) {
                    String ticket = request.getString("ticket");
                    if (!ticket.matches("[a-f0-9]{32}\\.(zip|json)") || !filename.endsWith(ticket.substring(32))) {
                        throw new IOException("Bad handoff");
                    }
                    job.handoff = new File(AgentEngine.transfers(host), ticket);
                    if (!job.handoff.isFile()) throw new IOException("Expired");
                    type = ticket.endsWith(".zip") ? "application/zip" : "application/json";
                } else {
                    job.text = request.getString("content").getBytes(StandardCharsets.UTF_8);
                    if (job.text.length > 52428800) throw new IOException("Too large");
                }
                intent.setType(type);
                intent.putExtra(Intent.EXTRA_TITLE, filename);
            } else {
                job.backup = request.getBoolean("backup");
                intent.setType("*/*");
            }
            pending = job;
            host.startActivityForResult(intent, REQUEST);
        } catch (Exception failed) {
            pending = null;
            job.release();
            host.reply(id, channel, "{\"error\":\"document_error\"}");
        }
    }

    void finish(int resultCode, Intent result) {
        Job job = pending;
        pending = null;
        if (job == null) return;
        Uri uri = result == null ? null : result.getData();
        if (resultCode != Activity.RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            job.release();
            host.reply(job.id, job.channel, "{\"result\":null}");
            return;
        }
        ContentResolver resolver = host.getContentResolver();
        AgentEngine.IO.execute(() -> {
            String response;
            try {
                response = job.save ? write(resolver, uri, job) : read(resolver, uri, job.backup);
            } catch (Exception failure) {
                response = "{\"error\":\"document_error\"}";
            } finally {
                job.release();
            }
            final String answer = response;
            host.runOnUiThread(() -> host.reply(job.id, job.channel, answer));
        });
    }

    private static String read(ContentResolver resolver, Uri uri, boolean backup) throws Exception {
        String name = backup ? "backup.json" : "attachment.txt";
        try (Cursor cursor = resolver.query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst() && !cursor.isNull(0)) name = cursor.getString(0);
        }
        if (name.length() > 200 || name.contains("/") || name.contains("\\")) throw new IOException();
        int max = backup ? 52428800 : 52428800;
        try (InputStream in = resolver.openInputStream(uri); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            if (in == null) throw new IOException();
            byte[] chunk = new byte[16384];
            int size;
            while ((size = in.read(chunk)) != -1) {
                if (size + out.size() > max) return "{\"error\":\"body_too_large\"}";
                out.write(chunk, 0, size);
            }
            JSONObject file = new JSONObject();
            file.put("name", name);
            file.put("base64", Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP));
            return new JSONObject().put("result", file).toString();
        }
    }

    private static String write(ContentResolver resolver, Uri uri, Job job) throws IOException {
        try (OutputStream out = resolver.openOutputStream(uri, "wt")) {
            if (out == null) throw new IOException();
            if (job.handoff == null) {
                out.write(job.text);
            } else {
                try (FileInputStream in = new FileInputStream(job.handoff)) {
                    byte[] chunk = new byte[32768];
                    int size;
                    while ((size = in.read(chunk)) != -1) out.write(chunk, 0, size);
                }
            }
        }
        return "{\"result\":true}";
    }

    void destroy() {
        if (pending != null) pending.release();
        pending = null;
    }
}
