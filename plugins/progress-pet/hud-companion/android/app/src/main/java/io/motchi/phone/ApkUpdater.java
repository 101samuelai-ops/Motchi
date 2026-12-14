package io.motchi.phone;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.provider.Settings;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.ExecutorService;

/**
 * True in-place Android updater using PackageInstaller.Session.
 * Verifies SHA-256 against Motchi-Phone.apk.sha256 before committing the update,
 * preserving package ID io.motchi.phone, Keystore pairing, drafts, and receipts.
 */
final class ApkUpdater {
 static final String SHA256_URL = SecureTransport.UPDATE_APK_URL + ".sha256";
 private static final String ACTION_INSTALL_RESULT = "io.motchi.phone.ACTION_INSTALL_RESULT";
 private static final int MAX_APK_BYTES = 25 * 1024 * 1024;

 interface Callback {
  void onProgress(String message);
  void onError(String message);
  void onDone(String message);
 }

 private final Activity activity;
 private final ExecutorService io;
 private final Handler handler;
 private final Callback callback;
 private boolean registered = false;
 private volatile boolean busy = false;

 private final BroadcastReceiver resultReceiver = new BroadcastReceiver() {
  @Override public void onReceive(Context context, Intent intent) {
   int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
   if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
    Intent confirm = getExtraIntent(intent);
    if (confirm != null) {
     confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
     try {
      activity.startActivity(confirm);
      callback.onProgress("Confirm update in Android installer.");
     } catch (Exception e) {
      busy = false;
      callback.onError("Could not open Android installer: " + e.getMessage());
     }
    } else {
     busy = false;
     callback.onError("Android installer prompt was missing.");
    }
   } else if (status == PackageInstaller.STATUS_SUCCESS) {
    busy = false;
    callback.onDone("Update installed. Reopening Motchi…");
   } else {
    busy = false;
    String msg = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
    if (status == PackageInstaller.STATUS_FAILURE_ABORTED) {
     callback.onError("Update cancelled.");
    } else {
     callback.onError("Update failed" + (msg != null && !msg.isEmpty() ? (": " + msg) : (" (code " + status + ").")));
    }
   }
  }
 };

 ApkUpdater(Activity activity, ExecutorService io, Handler handler, Callback callback) {
  this.activity = activity;
  this.io = io;
  this.handler = handler;
  this.callback = callback;
 }

 @android.annotation.SuppressLint("UnspecifiedRegisterReceiverFlag")
 void register() {
  if (registered) return;
  IntentFilter filter = new IntentFilter(ACTION_INSTALL_RESULT);
  if (Build.VERSION.SDK_INT >= 33) {
   activity.registerReceiver(resultReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
  } else {
   activity.registerReceiver(resultReceiver, filter);
  }
  registered = true;
 }

 void unregister() {
  if (!registered) return;
  try { activity.unregisterReceiver(resultReceiver); } catch (Exception ignored) {}
  registered = false;
 }

 void startUpdate() {
  if (busy) {
   callback.onProgress("Update already downloading…");
   return;
  }
  if (!activity.getPackageManager().canRequestPackageInstalls()) {
   callback.onError("Allow \"Install unknown apps\" for Motchi, then tap Check for update again.");
   try {
    Intent perm = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + activity.getPackageName()));
    activity.startActivity(perm);
   } catch (Exception ignored) {}
   return;
  }

  busy = true;
  callback.onProgress("Checking latest Motchi Phone update…");
  io.execute(() -> {
   try {
    String expectedHash = fetchSha256(SHA256_URL);
    if (expectedHash.length() != 64) {
     throw new IOException("Could not verify release checksum.");
    }
    handler.post(() -> callback.onProgress("Downloading update…"));
    byte[] apkBytes = downloadBytes(SecureTransport.UPDATE_APK_URL, MAX_APK_BYTES);
    String actualHash = sha256Hex(apkBytes);
    if (!expectedHash.equals(actualHash)) {
     throw new IOException("Downloaded APK checksum mismatch. Update aborted.");
    }

    // Write verified bytes to PackageInstaller.Session for true in-place update.
    java.io.File tmp = new java.io.File(activity.getCacheDir(), "motchi-update.apk");
    try (java.io.FileOutputStream fos = new java.io.FileOutputStream(tmp)) {
     fos.write(apkBytes);
    }
    PackageInfo archive = activity.getPackageManager().getPackageArchiveInfo(tmp.getAbsolutePath(), 0);
    //noinspection ResultOfMethodCallIgnored
    tmp.delete();
    if (archive == null || !activity.getPackageName().equals(archive.packageName)) {
     throw new IOException("Downloaded file is not a valid Motchi Phone update.");
    }
    long installedCode = getInstalledVersionCode();
    long remoteCode = Build.VERSION.SDK_INT >= 28 ? archive.getLongVersionCode() : archive.versionCode;
    if (remoteCode <= installedCode) {
     busy = false;
     String ver = archive.versionName != null ? archive.versionName : String.valueOf(remoteCode);
     handler.post(() -> callback.onDone("You're already on the latest version (" + ver + ", code " + installedCode + ")."));
     return;
    }

    handler.post(() -> callback.onProgress("Preparing in-place update to " + archive.versionName + " (code " + remoteCode + ")…"));
    commitSession(apkBytes, archive.packageName);
   } catch (Exception e) {
    busy = false;
    String msg = e.getMessage() != null ? e.getMessage() : e.getClass().getSimpleName();
    handler.post(() -> callback.onError("Update failed: " + msg));
   }
  });
 }

 private void commitSession(byte[] apkBytes, String pkgName) throws IOException {
  PackageInstaller installer = activity.getPackageManager().getPackageInstaller();
  PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
  params.setAppPackageName(pkgName);
  int sessionId = installer.createSession(params);
  try (PackageInstaller.Session session = installer.openSession(sessionId)) {
   try (OutputStream out = session.openWrite("motchi-phone.apk", 0, apkBytes.length)) {
    out.write(apkBytes);
    session.fsync(out);
   }
   Intent cbIntent = new Intent(ACTION_INSTALL_RESULT).setPackage(activity.getPackageName());
   int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
   PendingIntent pending = PendingIntent.getBroadcast(activity, sessionId, cbIntent, flags);
   session.commit(pending.getIntentSender());
  }
 }

 private long getInstalledVersionCode() {
  try {
   PackageInfo pi = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
   return Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
  } catch (Exception e) {
   return 0L;
  }
 }

 private static String fetchSha256(String url) throws IOException {
  byte[] raw = downloadBytes(url, 4096);
  String text = new String(raw, StandardCharsets.UTF_8).trim();
  if (text.isEmpty()) return "";
  String first = text.split("\\s+")[0].trim().toLowerCase(Locale.ROOT);
  return first.matches("[0-9a-f]{64}") ? first : "";
 }

 private static byte[] downloadBytes(String urlStr, int maxBytes) throws IOException {
  String current = urlStr;
  for (int hop = 0; hop < 6; hop++) {
   URL url = new URL(current);
   if (!"https".equalsIgnoreCase(url.getProtocol())) {
    throw new IOException("HTTPS is required for updates.");
   }
   HttpURLConnection conn = (HttpURLConnection) url.openConnection();
   conn.setInstanceFollowRedirects(false);
   conn.setConnectTimeout(10_000);
   conn.setReadTimeout(30_000);
   conn.setRequestProperty("Accept", "*/*");
   try {
    int code = conn.getResponseCode();
    if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
     String next = conn.getHeaderField("Location");
     if (next == null || next.isEmpty()) throw new IOException("Broken update redirect.");
     current = new URL(url, next).toString();
     continue;
    }
    if (code < 200 || code >= 300) {
     throw new IOException("Server returned HTTP " + code + ".");
    }
    try (InputStream in = conn.getInputStream(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
     byte[] buf = new byte[8192];
     int n;
     while ((n = in.read(buf)) != -1) {
      if (out.size() + n > maxBytes) throw new IOException("Update file exceeded size limit.");
      out.write(buf, 0, n);
     }
     return out.toByteArray();
    }
   } finally {
    conn.disconnect();
   }
  }
  throw new IOException("Too many redirects while downloading update.");
 }

 private static String sha256Hex(byte[] data) throws Exception {
  byte[] digest = MessageDigest.getInstance("SHA-256").digest(data);
  StringBuilder sb = new StringBuilder(digest.length * 2);
  for (byte b : digest) sb.append(String.format(Locale.ROOT, "%02x", b));
  return sb.toString();
 }

 @SuppressWarnings("deprecation")
 private static Intent getExtraIntent(Intent src) {
  return Build.VERSION.SDK_INT >= 33
   ? src.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class)
   : src.getParcelableExtra(Intent.EXTRA_INTENT);
 }
}
