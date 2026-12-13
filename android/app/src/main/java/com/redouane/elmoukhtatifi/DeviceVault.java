package com.redouane.elmoukhtatifi;

import android.app.ActivityManager;
import android.content.Context;
import android.os.StatFs;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Arrays;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Private to the in-process Python engine. Never exposed to WebView. */
public final class DeviceVault {
    private static final String ALIAS = "rem.model.v1";
    private static final String STORE = "AndroidKeyStore";
    private final AtomicFile data;
    private final Context app;

    DeviceVault(Context context) {
        app = context.getApplicationContext();
        data = new AtomicFile(new File(context.getNoBackupFilesDir(), "api-key.gcm"));
    }

    public String nativeDirectory() { return app.getApplicationInfo().nativeLibraryDir; }

    private ActivityManager.MemoryInfo memory() {
        ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
        app.getSystemService(ActivityManager.class).getMemoryInfo(memory);
        return memory;
    }

    public long totalMemory() { return memory().totalMem; }
    public long freeMemory() { return memory().availMem; }
    public long freeStorage() {
        try {
            return new StatFs(app.getFilesDir().getAbsolutePath()).getAvailableBytes();
        } catch (Exception ignored) {
            return -1L;
        }
    }

    private static KeyStore openStore() throws Exception {
        KeyStore store = KeyStore.getInstance(STORE);
        store.load(null);
        return store;
    }

    private static SecretKey getKey(boolean create) throws Exception {
        KeyStore store = openStore();
        if (store.containsAlias(ALIAS)) return (SecretKey) store.getKey(ALIAS, null);
        if (!create) throw new GeneralSecurityException("Keystore entry unavailable");
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, STORE);
        generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true).build());
        return generator.generateKey();
    }

    public synchronized boolean hasSecret() {
        return data.getBaseFile().isFile();
    }

    public synchronized void storeSecret(String origin, String secret) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, getKey(true));
        cipher.updateAAD(origin.getBytes(StandardCharsets.UTF_8));
        byte[] iv = cipher.getIV();
        if (iv.length != 12) throw new GeneralSecurityException("Unexpected nonce size");
        byte[] input = secret.getBytes(StandardCharsets.UTF_8);
        byte[] encrypted;
        try {
            encrypted = cipher.doFinal(input);
        } finally {
            Arrays.fill(input, (byte) 0);
        }
        FileOutputStream file = data.startWrite();
        try {
            file.write(1);
            file.write(iv);
            file.write(encrypted);
            data.finishWrite(file);
        } catch (Exception failure) {
            data.failWrite(file);
            throw failure;
        }
    }

    public synchronized String readSecret(String origin) throws Exception {
        if (!hasSecret()) return "";
        byte[] blob = data.readFully();
        if (blob.length < 30 || blob[0] != 1) throw new GeneralSecurityException("Invalid envelope");
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, getKey(false), new GCMParameterSpec(128, blob, 1, 12));
        cipher.updateAAD(origin.getBytes(StandardCharsets.UTF_8));
        byte[] decoded = cipher.doFinal(blob, 13, blob.length - 13);
        try {
            return new String(decoded, StandardCharsets.UTF_8);
        } finally {
            Arrays.fill(decoded, (byte) 0);
        }
    }

    public synchronized void clearSecret() throws Exception {
        data.delete();
        KeyStore store = openStore();
        if (store.containsAlias(ALIAS)) store.deleteEntry(ALIAS);
        if (hasSecret()) throw new GeneralSecurityException("Failed to clear credential");
    }
}
