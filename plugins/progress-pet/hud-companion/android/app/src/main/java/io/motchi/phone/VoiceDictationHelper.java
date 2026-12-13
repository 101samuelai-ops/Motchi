package io.motchi.phone;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import java.util.ArrayList;
import java.util.Locale;

/**
 * Exact on-device dictation flow:
 * Record -> Finish -> editable transcript -> user review -> explicit Send / Ask / Reply.
 * Cancel, permission denial, and timeout never send anything and preserve the user's draft.
 */
final class VoiceDictationHelper implements RecognitionListener {
 static final int REQ_RECORD_AUDIO = 701;
 private static final int MAX_RECORD_SECONDS = 60;

 interface Callback {
  void onStateChanged(boolean recording, int elapsedSeconds, String partialPreview, String statusMessage);
  void onTranscriptReady(String transcript);
  void onInfo(String message);
 }

 private final Activity activity;
 private final Handler handler;
 private final Callback callback;
 private SpeechRecognizer speech;
 private boolean recording = false;
 private boolean cancelled = false;
 private int elapsedSeconds = 0;
 private String lastPartial = "";

 private final Runnable tickTimer = new Runnable() {
  @Override public void run() {
   if (!recording) return;
   elapsedSeconds++;
   if (elapsedSeconds >= MAX_RECORD_SECONDS) {
    // Timeout stops recording cleanly and never auto-sends.
    finishForTimeout();
    return;
   }
   callback.onStateChanged(true, elapsedSeconds, lastPartial, "Listening on-device… Tap Finish to review, or Cancel.");
   handler.postDelayed(this, 1000);
  }
 };

 VoiceDictationHelper(Activity activity, Handler handler, Callback callback) {
  this.activity = activity;
  this.handler = handler;
  this.callback = callback;
 }

 boolean isRecording() { return recording; }

 static boolean isOnDeviceSupported(Activity activity) {
  return Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(activity);
 }

 static String availabilitySummary(Activity activity) {
  if (Build.VERSION.SDK_INT < 31) {
   return "On-device speech recognition requires Android 12+ (this device runs API " + Build.VERSION.SDK_INT + "). Typing works normally.";
  }
  if (!SpeechRecognizer.isOnDeviceRecognitionAvailable(activity)) {
   return "On-device speech recognition is unavailable on this device. Install an offline speech pack in Android Settings, or type your message.";
  }
  return "On-device speech recognition is available. Dictation always goes into the editable composer for review; nothing auto-sends.";
 }

 void startOrFinish() {
  if (recording) {
   finish();
   return;
  }
  if (!isOnDeviceSupported(activity)) {
   callback.onInfo(availabilitySummary(activity));
   return;
  }
  if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
   activity.requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_RECORD_AUDIO);
   return;
  }
  beginListening();
 }

 void onPermissionResult(int requestCode, int[] grantResults) {
  if (requestCode != REQ_RECORD_AUDIO) return;
  if (grantResults != null && grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
   beginListening();
  } else {
   // Permission denial must preserve the existing draft and send nothing.
   callback.onInfo("Microphone permission denied. Your draft was preserved; you can keep typing.");
  }
 }

 private void beginListening() {
  if (Build.VERSION.SDK_INT < 31 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(activity)) {
   callback.onInfo(availabilitySummary(activity));
   return;
  }
  cleanupRecognizer();
  try {
   speech = SpeechRecognizer.createOnDeviceSpeechRecognizer(activity);
   speech.setRecognitionListener(this);
   Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
    .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
    .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
    .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
   recording = true;
   cancelled = false;
   elapsedSeconds = 0;
   lastPartial = "";
   speech.startListening(intent);
   callback.onStateChanged(true, 0, "", "Listening on-device… Tap Finish to review, or Cancel.");
   handler.postDelayed(tickTimer, 1000);
  } catch (Exception error) {
   cleanupRecognizer();
   callback.onInfo("Could not start on-device speech recognition. Your draft is safe; type instead.");
  }
 }

 void finish() {
  if (!recording) return;
  handler.removeCallbacks(tickTimer);
  if (speech != null) {
   callback.onStateChanged(true, elapsedSeconds, lastPartial, "Finishing transcript for review…");
   speech.stopListening();
  } else {
   cleanupRecognizer();
  }
 }

 private void finishForTimeout() {
  cancelled = true;
  handler.removeCallbacks(tickTimer);
  if (speech != null) {
   try { speech.cancel(); } catch (Exception ignored) {}
  }
  cleanupRecognizer();
  callback.onInfo("Recording reached the 60-second limit and stopped. Nothing was sent; your draft is unchanged.");
 }

 void cancel() {
  if (!recording && speech == null) return;
  cancelled = true;
  handler.removeCallbacks(tickTimer);
  if (speech != null) {
   try { speech.cancel(); } catch (Exception ignored) {}
  }
  cleanupRecognizer();
  callback.onInfo("Recording cancelled. Nothing was sent; your draft is unchanged.");
 }

 void destroy() {
  cancelled = true;
  handler.removeCallbacks(tickTimer);
  cleanupRecognizer();
 }

 private void cleanupRecognizer() {
  handler.removeCallbacks(tickTimer);
  recording = false;
  elapsedSeconds = 0;
  lastPartial = "";
  if (speech != null) {
   try { speech.destroy(); } catch (Exception ignored) {}
   speech = null;
  }
  callback.onStateChanged(false, 0, "", "");
 }

 static String formatElapsed(int seconds) {
  return String.format(Locale.US, "%d:%02d", seconds / 60, seconds % 60);
 }

 @Override public void onReadyForSpeech(Bundle params) {
  if (!cancelled) callback.onStateChanged(true, elapsedSeconds, lastPartial, "Listening on-device… Tap Finish to review, or Cancel.");
 }
 @Override public void onBeginningOfSpeech() {}
 @Override public void onRmsChanged(float rmsdB) {}
 @Override public void onBufferReceived(byte[] buffer) {}
 @Override public void onEndOfSpeech() {
  if (!cancelled) callback.onStateChanged(true, elapsedSeconds, lastPartial, "Preparing editable transcript…");
 }
 @Override public void onPartialResults(Bundle partialResults) {
  if (cancelled || partialResults == null) return;
  ArrayList<String> values = partialResults.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
  if (values != null && !values.isEmpty() && values.get(0) != null) {
   lastPartial = values.get(0).trim();
   callback.onStateChanged(true, elapsedSeconds, lastPartial, "Listening on-device… Tap Finish to review, or Cancel.");
  }
 }
 @Override public void onResults(Bundle results) {
  boolean wasCancelled = cancelled;
  String fallback = lastPartial;
  cleanupRecognizer();
  if (wasCancelled) return;
  String finalText = "";
  if (results != null) {
   ArrayList<String> values = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
   if (values != null && !values.isEmpty() && values.get(0) != null) {
    finalText = values.get(0).trim();
   }
  }
  if (finalText.isEmpty()) finalText = fallback;
  if (!finalText.isEmpty()) {
   callback.onTranscriptReady(finalText);
  } else {
   callback.onInfo("No speech recognized. Your draft was preserved; try again or type.");
  }
 }
 @Override public void onError(int error) {
  boolean wasCancelled = cancelled;
  cleanupRecognizer();
  if (wasCancelled) return;
  callback.onInfo("On-device speech did not finish (code " + error + "). Your draft is unchanged; nothing was sent.");
 }
 @Override public void onEvent(int eventType, Bundle params) {}
}
