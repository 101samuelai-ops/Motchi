package io.motchi.phone;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.speech.tts.TextToSpeech;
import android.text.Editable;
import android.text.InputType;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.text.DateFormat;
import java.util.*;
import java.util.concurrent.*;

/**
 * Motchi Phone native Android client.
 * Encrypted direct/relay transport, explicit pairing and send, on-device dictation review,
 * responsive phone drawer & tablet sidebar, and public release update check.
 */
public class MainActivity extends Activity {
 private static final int REQ_PICK_PHOTOS = 201;
 private static final int REQ_PICK_FILES = 202;
 private static final int REQ_PICK_QR_IMAGE = 203;
 private static final int REQ_CAPTURE_QR_PHOTO = 204;
 private Uri pendingQrCaptureUri;

 private enum ActiveView { WELCOME_PAIR, CHAT, STATUS, UPDATES, SETTINGS }
 private enum ConnState { UNPAIRED, CONNECTING, CONNECTED_DIRECT, CONNECTED_RELAY, RECONNECTING, OFFLINE, REVOKED }

 private final ExecutorService io = Executors.newSingleThreadExecutor();
 private final Handler handler = new Handler(Looper.getMainLooper());
 private final SecureTransport transport = new SecureTransport();
 private final AttachmentSpec.DraftLedger drafts = new AttachmentSpec.DraftLedger();
 private final List<JSONObject> targets = new ArrayList<>();
 private final Map<String, String> discussion = new HashMap<>();
 private final Map<String, List<JSONObject>> historyCache = new HashMap<>();
 private final Map<String, List<JSONObject>> sessionTurns = new HashMap<>();
 private final List<String> recentReceipts = new ArrayList<>();

 private volatile PairingLink connection;
 private PairingLink reviewedInvite;
 private JSONObject state = new JSONObject();
 private ActiveView activeView = ActiveView.WELCOME_PAIR;
 private ConnState connState = ConnState.UNPAIRED;
 private String connDetail = "Not paired — Your Mac stays in charge";
 private String relayHealthText = "Not checked yet";
 private String currentDraftKey = "";
 private String selectedId = "";
 private String operation = "", operationKind = "", operationSelection = "", operationState = "", operationReceipt = "";
 private String lastReply = "";
 private String lastTranscriptSig = "";
 private boolean visible = false, polling = false, pairing = false, drawerOpen = false, isTablet = false, ttsReady = false;
 private boolean suppressDraftWatcher = false;
 private VoiceDictationHelper voice;
 private ApkUpdater updater;
 private TextToSpeech tts;

 // Shell views
 private FrameLayout rootFrame;
 private LinearLayout shellRow;
 private LinearLayout sidebarPane;
 private View drawerScrim;
 private LinearLayout mainPane;

 // Sidebar views
 private TextView sidebarModeSub, sidebarConnText, sidebarRouteTag;
 private View sidebarStatusDot;
 private LinearLayout sidebarNavList, sidebarChatsList, sidebarStartsList;

 // Top bar & island
 private Button drawerToggleBtn, refreshBtn, settingsBtn;
 private TextView headerTitle, headerSub;
 private HorizontalScrollView agentIslandScroll;
 private LinearLayout agentIslandRow;

 // Banners
 private LinearLayout connBanner;
 private TextView connBannerText;
 private Button connBannerAction;
 private LinearLayout receiptCard;
 private TextView receiptTitle, receiptBadge, receiptBody;
 private Button receiptCheckBtn, receiptDismissBtn;

 // Content view containers
 private FrameLayout contentHost;
 private ScrollView welcomeView;
 private LinearLayout chatView;
 private ScrollView statusView, updatesView, settingsView;

 // Welcome / Pairing views
 private EditText codeRelayInput, pairCodeInput, pairingInput, deviceNameInput;
 private LinearLayout invitePreviewCard;
 private TextView invitePreviewBody, pairingFeedback;
 private Button pairCodeBtn, approvePairBtn;

 // Chat views
 private ScrollView transcriptScroll;
 private LinearLayout transcriptContainer;
 private TextView destinationChip, composerNotice;
 private LinearLayout dictationStrip, attachmentStrip;
 private TextView dictationLabel, dictationTimer, dictationPartial;
 private EditText composerInput;
 private Button attachBtn, micBtn, askBtn, sendBtn;

 // Status / Updates / Settings containers
 private LinearLayout statusList, updatesContainer, settingsContainer;

 private float edgeTouchStartX = -1f;
 private final Runnable tick = new Runnable() {
  @Override public void run() {
   if (visible) {
    refresh(false);
    long interval = (connection != null && activeView == ActiveView.CHAT) ? 2000L : 5000L;
    handler.postDelayed(this, interval);
   }
  }
 };

 @Override protected void onCreate(Bundle savedInstanceState) {
  super.onCreate(savedInstanceState);
  isTablet = computeIsTablet();
  voice = new VoiceDictationHelper(this, handler, new VoiceDictationHelper.Callback() {
   @Override public void onStateChanged(boolean recording, int elapsedSeconds, String partialPreview, String statusMessage) {
    updateDictationUi(recording, elapsedSeconds, partialPreview, statusMessage);
   }
   @Override public void onTranscriptReady(String transcript) {
    String existing = composerInput.getText().toString();
    String merged = existing.trim().isEmpty() ? transcript : (existing.trim() + " " + transcript);
    suppressDraftWatcher = true;
    composerInput.setText(merged);
    composerInput.setSelection(merged.length());
    suppressDraftWatcher = false;
    drafts.setText(currentDraftKey, merged);
    persistDrafts();
    showComposerNotice("Transcript ready in composer — review or edit, then tap Send or Ask Motchi.");
   }
   @Override public void onInfo(String message) {
    showComposerNotice(message);
   }
  });

  buildShell();
  updater = new ApkUpdater(this, io, handler, new ApkUpdater.Callback() {
   @Override public void onProgress(String message) {
    Toast.makeText(MainActivity.this, message, Toast.LENGTH_SHORT).show();
   }
   @Override public void onDone(String message) {
    Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show();
   }
   @Override public void onError(String message) {
    new AlertDialog.Builder(MainActivity.this)
     .setTitle("Motchi update")
     .setMessage(message)
     .setNegativeButton("Close", null)
     .setPositiveButton("Open link", (d, w) -> {
      try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(SecureTransport.UPDATE_APK_URL))); }
      catch (Exception ignored) {}
     })
     .show();
   }
  });
  updater.register();
  restorePersistedState();
  receivePairingIntent(getIntent());
  renderAll();

  tts = new TextToSpeech(this, result -> {
   if (result == TextToSpeech.SUCCESS) {
    try {
     for (android.speech.tts.Voice v : tts.getVoices()) {
      if (!v.isNetworkConnectionRequired() && v.getLocale().getLanguage().equals(Locale.getDefault().getLanguage())) {
       tts.setVoice(v);
       tts.setSpeechRate(0.95f);
       ttsReady = true;
       break;
      }
     }
    } catch (Exception ignored) {}
   }
  });
 }

 private boolean computeIsTablet() {
  Configuration cfg = getResources().getConfiguration();
  return cfg.screenWidthDp >= 720;
 }

 @Override public void onConfigurationChanged(Configuration newConfig) {
  super.onConfigurationChanged(newConfig);
  boolean nextTablet = newConfig.screenWidthDp >= 720;
  if (nextTablet != isTablet) {
   isTablet = nextTablet;
   applyResponsiveLayout();
  }
 }

 @Override protected void onNewIntent(Intent intent) {
  super.onNewIntent(intent);
  setIntent(intent);
  receivePairingIntent(intent);
 }

 @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
  super.onRequestPermissionsResult(requestCode, permissions, grantResults);
  if (voice != null) voice.onPermissionResult(requestCode, grantResults);
 }

 @Override public void onBackPressed() {
  if (drawerOpen && !isTablet) {
   setDrawerOpen(false);
   return;
  }
  if (connection != null && activeView != ActiveView.CHAT && activeView != ActiveView.STATUS) {
   activeView = connection.scope.equals("status") ? ActiveView.STATUS : ActiveView.CHAT;
   renderAll();
   return;
  }
  super.onBackPressed();
 }

 // ================= SHELL & RESPONSIVE LAYOUT =================

 private void buildShell() {
  rootFrame = new FrameLayout(this);
  rootFrame.setBackgroundColor(MotchiTheme.BG_CANVAS);

  shellRow = new LinearLayout(this);
  shellRow.setOrientation(LinearLayout.HORIZONTAL);
  shellRow.setLayoutParams(new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

  sidebarPane = buildSidebar();
  mainPane = buildMainPane();

  drawerScrim = new View(this);
  drawerScrim.setBackgroundColor(MotchiTheme.SCRIM);
  drawerScrim.setVisibility(View.GONE);
  drawerScrim.setOnClickListener(v -> setDrawerOpen(false));

  rootFrame.addView(shellRow);
  rootFrame.addView(drawerScrim, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

  applyResponsiveLayout();
  setContentView(rootFrame);

  // Respect status bar, navigation bar, and software keyboard insets cleanly.
  rootFrame.setOnApplyWindowInsetsListener((v, insets) -> {
   int top, bottom, left, right;
   if (Build.VERSION.SDK_INT >= 30) {
    android.graphics.Insets sys = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime() | WindowInsets.Type.displayCutout());
    top = sys.top; bottom = sys.bottom; left = sys.left; right = sys.right;
   } else {
    top = insets.getSystemWindowInsetTop();
    bottom = insets.getSystemWindowInsetBottom();
    left = insets.getSystemWindowInsetLeft();
    right = insets.getSystemWindowInsetRight();
   }
   rootFrame.setPadding(left, top, right, bottom);
   return insets;
  });

  // Left-edge swipe to open drawer on phones.
  mainPane.setOnTouchListener((v, ev) -> {
   if (isTablet) return false;
   if (ev.getAction() == MotionEvent.ACTION_DOWN && ev.getX() < MotchiTheme.dp(this, 28)) {
    edgeTouchStartX = ev.getX();
   } else if (ev.getAction() == MotionEvent.ACTION_MOVE && edgeTouchStartX >= 0 && ev.getX() - edgeTouchStartX > MotchiTheme.dp(this, 44)) {
    edgeTouchStartX = -1f;
    setDrawerOpen(true);
    return true;
   } else if (ev.getAction() == MotionEvent.ACTION_UP || ev.getAction() == MotionEvent.ACTION_CANCEL) {
    edgeTouchStartX = -1f;
   }
   return false;
  });
 }

 private void applyResponsiveLayout() {
  if (sidebarPane.getParent() instanceof ViewGroup) {
   ((ViewGroup) sidebarPane.getParent()).removeView(sidebarPane);
  }
  if (mainPane.getParent() instanceof ViewGroup) {
   ((ViewGroup) mainPane.getParent()).removeView(mainPane);
  }
  shellRow.removeAllViews();

  if (isTablet) {
   drawerOpen = false;
   drawerScrim.setVisibility(View.GONE);
   sidebarPane.setVisibility(View.VISIBLE);
   shellRow.addView(sidebarPane, new LinearLayout.LayoutParams(MotchiTheme.dp(this, 264), ViewGroup.LayoutParams.MATCH_PARENT));
   shellRow.addView(mainPane, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
   drawerToggleBtn.setVisibility(View.GONE);
   sidebarModeSub.setText("tablet");
  } else {
   shellRow.addView(mainPane, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
   FrameLayout.LayoutParams dlp = new FrameLayout.LayoutParams(MotchiTheme.dp(this, 286), ViewGroup.LayoutParams.MATCH_PARENT);
   dlp.gravity = Gravity.START;
   rootFrame.addView(sidebarPane, dlp);
   drawerToggleBtn.setVisibility(View.VISIBLE);
   sidebarModeSub.setText("mobile");
   setDrawerOpen(false);
  }
 }

 private void setDrawerOpen(boolean open) {
  if (isTablet) return;
  drawerOpen = open;
  drawerScrim.setVisibility(open ? View.VISIBLE : View.GONE);
  sidebarPane.setVisibility(open ? View.VISIBLE : View.GONE);
 }

 // ================= SIDEBAR / DRAWER =================

 private LinearLayout buildSidebar() {
  LinearLayout bar = new LinearLayout(this);
  bar.setOrientation(LinearLayout.VERTICAL);
  bar.setBackgroundColor(MotchiTheme.BG_ELEV);
  bar.setElevation(MotchiTheme.dp(this, 8));
  int p = MotchiTheme.dp(this, 12);
  bar.setPadding(p, p, p, p);

  // Brand lockup
  LinearLayout top = new LinearLayout(this);
  top.setOrientation(LinearLayout.HORIZONTAL);
  top.setGravity(Gravity.CENTER_VERTICAL);
  View orb = new View(this);
  orb.setBackground(MotchiTheme.brandOrb(this));
  LinearLayout.LayoutParams orbLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 20), MotchiTheme.dp(this, 20));
  orbLp.rightMargin = MotchiTheme.dp(this, 8);
  top.addView(orb, orbLp);

  TextView brand = MotchiTheme.text(this, "Motchi Hub", 15f, MotchiTheme.TEXT_PRIMARY, true);
  top.addView(brand);
  sidebarModeSub = MotchiTheme.mono(this, "mobile", 11f, MotchiTheme.TEXT_MUTED);
  LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
  subLp.leftMargin = MotchiTheme.dp(this, 6);
  top.addView(sidebarModeSub, subLp);

  Button closeDrawer = MotchiTheme.actionButton(this, "✕", 0x00000000, 0, MotchiTheme.TEXT_SECONDARY, () -> setDrawerOpen(false));
  closeDrawer.setContentDescription("Close navigation drawer");
  closeDrawer.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4));
  top.addView(closeDrawer);
  bar.addView(top);

  View sep = MotchiTheme.divider(this);
  LinearLayout.LayoutParams sepLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 1);
  sepLp.topMargin = MotchiTheme.dp(this, 10);
  sepLp.bottomMargin = MotchiTheme.dp(this, 8);
  bar.addView(sep, sepLp);

  ScrollView scroll = new ScrollView(this);
  LinearLayout content = new LinearLayout(this);
  content.setOrientation(LinearLayout.VERTICAL);

  sidebarNavList = new LinearLayout(this);
  sidebarNavList.setOrientation(LinearLayout.VERTICAL);
  content.addView(sidebarNavList);

  TextView chatsHead = MotchiTheme.text(this, "ACTIVE CHATS", 10.5f, MotchiTheme.TEXT_FAINT, true);
  chatsHead.setPadding(MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 14), 0, MotchiTheme.dp(this, 6));
  content.addView(chatsHead);
  sidebarChatsList = new LinearLayout(this);
  sidebarChatsList.setOrientation(LinearLayout.VERTICAL);
  content.addView(sidebarChatsList);

  TextView startsHead = MotchiTheme.text(this, "NEW PROJECT TASKS", 10.5f, MotchiTheme.TEXT_FAINT, true);
  startsHead.setPadding(MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 14), 0, MotchiTheme.dp(this, 6));
  content.addView(startsHead);
  sidebarStartsList = new LinearLayout(this);
  sidebarStartsList.setOrientation(LinearLayout.VERTICAL);
  content.addView(sidebarStartsList);

  scroll.addView(content);
  bar.addView(scroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

  // Sidebar footer
  bar.addView(MotchiTheme.divider(this));
  LinearLayout foot = new LinearLayout(this);
  foot.setOrientation(LinearLayout.HORIZONTAL);
  foot.setGravity(Gravity.CENTER_VERTICAL);
  foot.setPadding(MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 6));

  sidebarStatusDot = new View(this);
  sidebarStatusDot.setBackground(MotchiTheme.circle(this, MotchiTheme.TEXT_MUTED, 0, 0));
  LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 8));
  dotLp.rightMargin = MotchiTheme.dp(this, 8);
  foot.addView(sidebarStatusDot, dotLp);

  sidebarConnText = MotchiTheme.text(this, "Not paired", 12f, MotchiTheme.TEXT_SECONDARY, false);
  sidebarConnText.setSingleLine(true);
  sidebarConnText.setEllipsize(TextUtils.TruncateAt.END);
  foot.addView(sidebarConnText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  sidebarRouteTag = MotchiTheme.mono(this, "Idle", 10.5f, MotchiTheme.TEXT_MUTED);
  sidebarRouteTag.setBackground(MotchiTheme.pill(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, 1f));
  sidebarRouteTag.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 3), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 3));
  foot.addView(sidebarRouteTag);
  bar.addView(foot);

  Button updateSide = MotchiTheme.actionButton(this, "Check for update", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_COBALT, this::openUpdateUrl);
  LinearLayout.LayoutParams upLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  upLp.topMargin = MotchiTheme.dp(this, 4);
  bar.addView(updateSide, upLp);

  return bar;
 }

 // ================= MAIN WORKSPACE =================

 private LinearLayout buildMainPane() {
  LinearLayout pane = new LinearLayout(this);
  pane.setOrientation(LinearLayout.VERTICAL);
  pane.setBackgroundColor(MotchiTheme.BG_CANVAS);

  // Top Header Chrome
  LinearLayout topBar = new LinearLayout(this);
  topBar.setOrientation(LinearLayout.VERTICAL);
  topBar.setBackgroundColor(MotchiTheme.BG_ELEV);
  int hp = MotchiTheme.dp(this, 10);
  topBar.setPadding(hp, MotchiTheme.dp(this, 8), hp, MotchiTheme.dp(this, 6));

  LinearLayout navRow = new LinearLayout(this);
  navRow.setOrientation(LinearLayout.HORIZONTAL);
  navRow.setGravity(Gravity.CENTER_VERTICAL);

  drawerToggleBtn = MotchiTheme.actionButton(this, "☰", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_PRIMARY, () -> setDrawerOpen(!drawerOpen));
  drawerToggleBtn.setContentDescription("Open navigation menu");
  drawerToggleBtn.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6));
  LinearLayout.LayoutParams dLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  dLp.rightMargin = MotchiTheme.dp(this, 10);
  navRow.addView(drawerToggleBtn, dLp);

  LinearLayout titleStack = new LinearLayout(this);
  titleStack.setOrientation(LinearLayout.VERTICAL);
  headerTitle = MotchiTheme.text(this, "Motchi", 16f, MotchiTheme.TEXT_PRIMARY, true);
  headerTitle.setSingleLine(true);
  headerTitle.setEllipsize(TextUtils.TruncateAt.END);
  headerSub = MotchiTheme.text(this, "Not paired · Your Mac stays in charge", 12f, MotchiTheme.TEXT_SECONDARY, false);
  headerSub.setSingleLine(true);
  headerSub.setEllipsize(TextUtils.TruncateAt.END);
  titleStack.addView(headerTitle);
  titleStack.addView(headerSub);
  navRow.addView(titleStack, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  refreshBtn = MotchiTheme.actionButton(this, "↻", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, () -> refresh(true));
  refreshBtn.setContentDescription("Refresh connection and chats");
  refreshBtn.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6));
  LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  rLp.leftMargin = MotchiTheme.dp(this, 6);
  navRow.addView(refreshBtn, rLp);

  settingsBtn = MotchiTheme.actionButton(this, "⚙", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, () -> {
   activeView = ActiveView.SETTINGS;
   renderAll();
  });
  settingsBtn.setContentDescription("Open Settings");
  settingsBtn.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6));
  LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  sLp.leftMargin = MotchiTheme.dp(this, 6);
  navRow.addView(settingsBtn, sLp);

  topBar.addView(navRow);

  // Agent Destination Island
  agentIslandScroll = new HorizontalScrollView(this);
  agentIslandScroll.setHorizontalScrollBarEnabled(false);
  agentIslandRow = new LinearLayout(this);
  agentIslandRow.setOrientation(LinearLayout.HORIZONTAL);
  agentIslandRow.setGravity(Gravity.CENTER_VERTICAL);
  agentIslandRow.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 2));
  agentIslandScroll.addView(agentIslandRow);
  topBar.addView(agentIslandScroll);

  pane.addView(topBar);
  pane.addView(MotchiTheme.divider(this));

  // Connection Banner (Offline / Reconnecting / Revoked / Status-only)
  connBanner = new LinearLayout(this);
  connBanner.setOrientation(LinearLayout.HORIZONTAL);
  connBanner.setGravity(Gravity.CENTER_VERTICAL);
  connBanner.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 8));
  connBanner.setVisibility(View.GONE);
  connBannerText = MotchiTheme.text(this, "", 12.5f, MotchiTheme.TEXT_PRIMARY, false);
  connBanner.addView(connBannerText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  connBannerAction = MotchiTheme.actionButton(this, "Refresh", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> refresh(true));
  LinearLayout.LayoutParams cbLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  cbLp.leftMargin = MotchiTheme.dp(this, 8);
  connBanner.addView(connBannerAction, cbLp);
  pane.addView(connBanner);

  // Receipt Banner (Pending / Working / Delivered / Failed / Uncertain)
  receiptCard = new LinearLayout(this);
  receiptCard.setOrientation(LinearLayout.VERTICAL);
  receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_INFO_BG, MotchiTheme.BORDER_VIOLET, 1f, 12f));
  int rp = MotchiTheme.dp(this, 12);
  receiptCard.setPadding(rp, rp, rp, rp);
  LinearLayout.LayoutParams rcLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  rcLp.setMargins(MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 10), 0);
  receiptCard.setVisibility(View.GONE);

  LinearLayout rHead = new LinearLayout(this);
  rHead.setOrientation(LinearLayout.HORIZONTAL);
  rHead.setGravity(Gravity.CENTER_VERTICAL);
  receiptTitle = MotchiTheme.text(this, "Delivery receipt", 13f, MotchiTheme.TEXT_PRIMARY, true);
  rHead.addView(receiptTitle, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  receiptBadge = MotchiTheme.mono(this, "", 11f, MotchiTheme.ACCENT_VIOLET);
  receiptBadge.setBackground(MotchiTheme.pill(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, 1f));
  receiptBadge.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 2), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 2));
  rHead.addView(receiptBadge);
  receiptCard.addView(rHead);

  receiptBody = MotchiTheme.text(this, "", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  receiptBody.setTextIsSelectable(true);
  receiptBody.setPadding(0, MotchiTheme.dp(this, 6), 0, MotchiTheme.dp(this, 8));
  receiptCard.addView(receiptBody);

  LinearLayout rActions = new LinearLayout(this);
  rActions.setOrientation(LinearLayout.HORIZONTAL);
  receiptCheckBtn = MotchiTheme.actionButton(this, "Check receipt", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_VIOLET, MotchiTheme.ACCENT_VIOLET, this::checkPendingReceiptOnly);
  receiptDismissBtn = MotchiTheme.actionButton(this, "Dismiss", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, () -> {
   if ("working".equals(operationState)) {
    showComposerNotice("Delivery is still working. Check receipt before dismissing.");
    return;
   }
   clearPendingOperation();
   renderReceiptCard();
  });
  LinearLayout.LayoutParams rdLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  rdLp.leftMargin = MotchiTheme.dp(this, 8);
  rActions.addView(receiptCheckBtn);
  rActions.addView(receiptDismissBtn, rdLp);
  receiptCard.addView(rActions);
  pane.addView(receiptCard, rcLp);

  // Main Content Host
  contentHost = new FrameLayout(this);
  welcomeView = buildWelcomePairView();
  chatView = buildChatView();
  statusView = buildStatusView();
  updatesView = buildUpdatesView();
  settingsView = buildSettingsView();

  contentHost.addView(welcomeView);
  contentHost.addView(chatView);
  contentHost.addView(statusView);
  contentHost.addView(updatesView);
  contentHost.addView(settingsView);
  pane.addView(contentHost, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

  return pane;
 }

 // ================= VIEW 1: WELCOME & PAIRING =================

 private ScrollView buildWelcomePairView() {
  ScrollView scroll = new ScrollView(this);
  LinearLayout col = new LinearLayout(this);
  col.setOrientation(LinearLayout.VERTICAL);
  int p = MotchiTheme.dp(this, 16);
  col.setPadding(p, p, p, MotchiTheme.dp(this, 28));

  // Hero welcome card (simplified)
  LinearLayout hero = MotchiTheme.card(this);
  LinearLayout heroRow = new LinearLayout(this);
  heroRow.setOrientation(LinearLayout.HORIZONTAL);
  heroRow.setGravity(Gravity.CENTER_VERTICAL);
  View orb = new View(this);
  orb.setBackground(MotchiTheme.brandOrb(this));
  LinearLayout.LayoutParams oLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 34), MotchiTheme.dp(this, 34));
  oLp.rightMargin = MotchiTheme.dp(this, 12);
  heroRow.addView(orb, oLp);
  LinearLayout heroTitles = new LinearLayout(this);
  heroTitles.setOrientation(LinearLayout.VERTICAL);
  heroTitles.addView(MotchiTheme.text(this, "Connect Motchi", 20f, MotchiTheme.TEXT_PRIMARY, true));
  heroTitles.addView(MotchiTheme.text(this, "Paste your pairing link or scan a QR photo.", 13f, MotchiTheme.TEXT_SECONDARY, false));
  heroRow.addView(heroTitles);
  hero.addView(heroRow);
  col.addView(hero);

  // Simplified pairing card
  LinearLayout pairCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams pcLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  pcLp.topMargin = MotchiTheme.dp(this, 14);

  int ip = MotchiTheme.dp(this, 12);
  // Option 1: Simple 8-digit pairing code (works over relay, no QR or long link needed)
  pairCard.addView(MotchiTheme.text(this, "Sign in with 8-digit code", 14.5f, MotchiTheme.TEXT_PRIMARY, true));
  codeRelayInput = new EditText(this);
  codeRelayInput.setHint("Relay URL (https://…)");
  codeRelayInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  codeRelayInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  codeRelayInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
  codeRelayInput.setSingleLine(true);
  codeRelayInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
  codeRelayInput.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_SOFT, 1f, 10f));
  codeRelayInput.setPadding(ip, ip, ip, ip);
  codeRelayInput.setContentDescription("Relay HTTPS URL");
  LinearLayout.LayoutParams crLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  crLp.topMargin = MotchiTheme.dp(this, 8);
  pairCard.addView(codeRelayInput, crLp);

  LinearLayout codeRow = new LinearLayout(this);
  codeRow.setOrientation(LinearLayout.HORIZONTAL);
  codeRow.setGravity(Gravity.CENTER_VERTICAL);
  pairCodeInput = new EditText(this);
  pairCodeInput.setHint("12345678");
  pairCodeInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  pairCodeInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  pairCodeInput.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
  pairCodeInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f);
  pairCodeInput.setGravity(Gravity.CENTER);
  pairCodeInput.setSingleLine(true);
  pairCodeInput.setInputType(InputType.TYPE_CLASS_NUMBER);
  pairCodeInput.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_SOFT, 1f, 10f));
  pairCodeInput.setPadding(ip, ip, ip, ip);
  pairCodeInput.setContentDescription("8-digit pairing code");
  pairCodeBtn = MotchiTheme.actionButton(this, "Pair code", MotchiTheme.ACCENT_VIOLET, 0, 0xFF090A0D, this::redeemPairingCode);
  LinearLayout.LayoutParams pcInLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
  LinearLayout.LayoutParams pcBtnLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  pcBtnLp.leftMargin = MotchiTheme.dp(this, 8);
  codeRow.addView(pairCodeInput, pcInLp);
  codeRow.addView(pairCodeBtn, pcBtnLp);
  LinearLayout.LayoutParams codeRowLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  codeRowLp.topMargin = MotchiTheme.dp(this, 8);
  pairCard.addView(codeRow, codeRowLp);

  View orDiv = MotchiTheme.divider(this);
  LinearLayout.LayoutParams odLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 1);
  odLp.topMargin = MotchiTheme.dp(this, 14);
  odLp.bottomMargin = MotchiTheme.dp(this, 12);
  pairCard.addView(orDiv, odLp);

  // Option 2: Live QR scan or 1-tap Paste link
  LinearLayout quickRow = new LinearLayout(this);
  quickRow.setOrientation(LinearLayout.HORIZONTAL);
  Button scanBtn = MotchiTheme.actionButton(this, "Scan QR", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, this::launchLiveQrScanner);
  Button pasteBtn = MotchiTheme.actionButton(this, "Paste link", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, this::pastePairingLink);
  LinearLayout.LayoutParams q1Lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
  LinearLayout.LayoutParams q2Lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
  q2Lp.leftMargin = MotchiTheme.dp(this, 8);
  quickRow.addView(scanBtn, q1Lp);
  quickRow.addView(pasteBtn, q2Lp);
  pairCard.addView(quickRow);

  TextView linkLbl = MotchiTheme.text(this, "Pairing link", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  linkLbl.setPadding(0, MotchiTheme.dp(this, 12), 0, MotchiTheme.dp(this, 6));
  pairCard.addView(linkLbl);

  pairingInput = new EditText(this);
  pairingInput.setHint("motchi://pair#…");
  pairingInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  pairingInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  pairingInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
  pairingInput.setSingleLine(true);
  // Normal URI keyboard so Android / Honor MagicOS never switches to the secure password keyboard.
  pairingInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
  pairingInput.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_SOFT, 1f, 10f));
  pairingInput.setPadding(ip, ip, ip, ip);
  pairingInput.setContentDescription("Motchi pairing link input");
  pairCard.addView(pairingInput);

  TextView nameLbl = MotchiTheme.text(this, "Phone name", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  nameLbl.setPadding(0, MotchiTheme.dp(this, 10), 0, MotchiTheme.dp(this, 6));
  pairCard.addView(nameLbl);

  deviceNameInput = new EditText(this);
  deviceNameInput.setText(Build.MODEL != null && !Build.MODEL.isEmpty() ? Build.MODEL : "Android Phone");
  deviceNameInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  deviceNameInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  deviceNameInput.setSingleLine(true);
  deviceNameInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
  deviceNameInput.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_SOFT, 1f, 10f));
  deviceNameInput.setPadding(ip, ip, ip, ip);
  deviceNameInput.setContentDescription("Device name");
  pairCard.addView(deviceNameInput);

  Button reviewBtn = MotchiTheme.actionButton(this, "Review pairing link", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, this::reviewPairingLink);
  LinearLayout.LayoutParams brLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  brLp.topMargin = MotchiTheme.dp(this, 12);
  pairCard.addView(reviewBtn, brLp);

  Button pickScreenshotBtn = MotchiTheme.actionButton(this, "Pick QR screenshot", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, () -> {
   Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
   startActivityForResult(i, REQ_PICK_QR_IMAGE);
  });
  LinearLayout.LayoutParams psLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  psLp.topMargin = MotchiTheme.dp(this, 8);
  pairCard.addView(pickScreenshotBtn, psLp);

  TextView tip = MotchiTheme.text(this, "Tip: On Honor Magic7, you can also swipe down on your Home screen → Scan, or save a screenshot of the QR and pick it here.", 12f, MotchiTheme.TEXT_MUTED, false);
  tip.setPadding(0, MotchiTheme.dp(this, 10), 0, 0);
  pairCard.addView(tip);

  pairingFeedback = MotchiTheme.text(this, "", 12.5f, MotchiTheme.ACCENT_YELLOW, false);
  pairingFeedback.setPadding(0, MotchiTheme.dp(this, 10), 0, 0);
  pairingFeedback.setVisibility(View.GONE);
  pairCard.addView(pairingFeedback);

  // Parsed invitation preview + explicit approval card
  invitePreviewCard = new LinearLayout(this);
  invitePreviewCard.setOrientation(LinearLayout.VERTICAL);
  invitePreviewCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_EMERALD, 1f, 12f));
  invitePreviewCard.setPadding(ip, ip, ip, ip);
  LinearLayout.LayoutParams prevLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  prevLp.topMargin = MotchiTheme.dp(this, 12);
  invitePreviewCard.setVisibility(View.GONE);

  invitePreviewCard.addView(MotchiTheme.text(this, "Pairing link verified — review before approving", 13.5f, MotchiTheme.ACCENT_EMERALD, true));
  invitePreviewBody = MotchiTheme.mono(this, "", 12f, MotchiTheme.TEXT_PRIMARY);
  invitePreviewBody.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
  invitePreviewCard.addView(invitePreviewBody);

  approvePairBtn = MotchiTheme.actionButton(this, "Approve & Pair this device", MotchiTheme.ACCENT_VIOLET, 0, 0xFF090A0D, this::confirmAndPair);
  invitePreviewCard.addView(approvePairBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  pairCard.addView(invitePreviewCard, prevLp);

  col.addView(pairCard, pcLp);

  // App Update card right on welcome screen
  LinearLayout updateCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams ucLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  ucLp.topMargin = MotchiTheme.dp(this, 14);
  updateCard.addView(MotchiTheme.text(this, "App updates", 14.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView verNote = MotchiTheme.text(this, "Installed version: " + currentVersionLabel() + ". Updates preserve your Android Keystore pairing, drafts, and receipts.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  verNote.setPadding(0, MotchiTheme.dp(this, 6), 0, MotchiTheme.dp(this, 10));
  updateCard.addView(verNote);
  Button checkUpdateBtn = MotchiTheme.actionButton(this, "Check for update", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_COBALT, this::openUpdateUrl);
  updateCard.addView(checkUpdateBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  col.addView(updateCard, ucLp);

  scroll.addView(col);
  return scroll;
 }

 // ================= VIEW 2: CONVERSATION & COMPOSER =================

 private LinearLayout buildChatView() {
  LinearLayout wrap = new LinearLayout(this);
  wrap.setOrientation(LinearLayout.VERTICAL);

  transcriptScroll = new ScrollView(this);
  transcriptScroll.setFillViewport(true);
  transcriptContainer = new LinearLayout(this);
  transcriptContainer.setOrientation(LinearLayout.VERTICAL);
  int tp = MotchiTheme.dp(this, 14);
  transcriptContainer.setPadding(tp, tp, tp, MotchiTheme.dp(this, 18));
  transcriptScroll.addView(transcriptContainer);
  wrap.addView(transcriptScroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

  // Sticky Composer Shell
  LinearLayout composerOuter = new LinearLayout(this);
  composerOuter.setOrientation(LinearLayout.VERTICAL);
  composerOuter.setBackgroundColor(MotchiTheme.BG_ELEV);
  composerOuter.setPadding(MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 10));
  composerOuter.addView(MotchiTheme.divider(this));

  LinearLayout composerShell = new LinearLayout(this);
  composerShell.setOrientation(LinearLayout.VERTICAL);
  composerShell.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, 1f, 16f));
  int cp = MotchiTheme.dp(this, 10);
  composerShell.setPadding(cp, cp, cp, cp);
  LinearLayout.LayoutParams csLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  csLp.topMargin = MotchiTheme.dp(this, 6);

  // Exact selected destination indicator right above input
  destinationChip = MotchiTheme.text(this, "To: Motchi · General Chat", 11.5f, MotchiTheme.ACCENT_VIOLET, true);
  destinationChip.setPadding(MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 6));
  composerShell.addView(destinationChip);

  // Live Dictation Strip (Record -> Finish / Cancel)
  dictationStrip = new LinearLayout(this);
  dictationStrip.setOrientation(LinearLayout.VERTICAL);
  dictationStrip.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_ERR_BG, MotchiTheme.BORDER_RED, 1f, 10f));
  dictationStrip.setPadding(MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8));
  dictationStrip.setVisibility(View.GONE);

  LinearLayout dRow = new LinearLayout(this);
  dRow.setOrientation(LinearLayout.HORIZONTAL);
  dRow.setGravity(Gravity.CENTER_VERTICAL);
  dictationLabel = MotchiTheme.text(this, "● Listening on-device…", 12.5f, MotchiTheme.ACCENT_RED, true);
  dRow.addView(dictationLabel, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  dictationTimer = MotchiTheme.mono(this, "0:00", 12f, MotchiTheme.TEXT_SECONDARY);
  dRow.addView(dictationTimer);
  dictationStrip.addView(dRow);

  dictationPartial = MotchiTheme.text(this, "", 12.5f, MotchiTheme.TEXT_PRIMARY, false);
  dictationPartial.setPadding(0, MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 8));
  dictationStrip.addView(dictationPartial);

  LinearLayout dBtns = new LinearLayout(this);
  dBtns.setOrientation(LinearLayout.HORIZONTAL);
  Button finishRecBtn = MotchiTheme.actionButton(this, "Finish · Edit", MotchiTheme.ACCENT_EMERALD, 0, 0xFF090A0D, () -> voice.finish());
  Button cancelRecBtn = MotchiTheme.actionButton(this, "Cancel", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> voice.cancel());
  LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  cLp.leftMargin = MotchiTheme.dp(this, 8);
  dBtns.addView(finishRecBtn, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  dBtns.addView(cancelRecBtn, cLp);
  dictationStrip.addView(dBtns);
  LinearLayout.LayoutParams dsLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  dsLp.bottomMargin = MotchiTheme.dp(this, 8);
  composerShell.addView(dictationStrip, dsLp);

  // Attachment Strip
  attachmentStrip = new LinearLayout(this);
  attachmentStrip.setOrientation(LinearLayout.VERTICAL);
  attachmentStrip.setVisibility(View.GONE);
  composerShell.addView(attachmentStrip);

  // Editable draft input
  composerInput = new EditText(this);
  composerInput.setHint("Message Motchi, dictate, or describe a task…");
  composerInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  composerInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  composerInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
  composerInput.setBackgroundColor(0x00000000);
  composerInput.setMinLines(2);
  composerInput.setMaxLines(6);
  composerInput.setGravity(Gravity.TOP | Gravity.START);
  composerInput.setPadding(MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 8));
  composerInput.setContentDescription("Message composer");
  composerInput.addTextChangedListener(new TextWatcher() {
   @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
   @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
   @Override public void afterTextChanged(Editable s) {
    if (!suppressDraftWatcher) {
     drafts.setText(currentDraftKey, s.toString());
    }
   }
  });
  composerShell.addView(composerInput);

  // Composer Toolbar (+, Mic, Ask Motchi, Send)
  LinearLayout toolbar = new LinearLayout(this);
  toolbar.setOrientation(LinearLayout.HORIZONTAL);
  toolbar.setGravity(Gravity.CENTER_VERTICAL);

  attachBtn = MotchiTheme.actionButton(this, "+", MotchiTheme.BG_PILL, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, this::openAttachmentChooser);
  attachBtn.setContentDescription("Attach photo or file");
  toolbar.addView(attachBtn);

  micBtn = MotchiTheme.actionButton(this, "Mic", MotchiTheme.BG_PILL, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> {
   if (tts != null) tts.stop();
   voice.startOrFinish();
  });
  micBtn.setContentDescription("Dictate on-device into composer");
  LinearLayout.LayoutParams mLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  mLp.leftMargin = MotchiTheme.dp(this, 6);
  toolbar.addView(micBtn, mLp);

  View spacer = new View(this);
  toolbar.addView(spacer, new LinearLayout.LayoutParams(0, 1, 1f));

  askBtn = MotchiTheme.actionButton(this, "Ask Motchi", MotchiTheme.BG_PILL, MotchiTheme.BORDER_VIOLET, MotchiTheme.ACCENT_VIOLET, () -> confirmSend("discuss", null));
  toolbar.addView(askBtn);

  sendBtn = MotchiTheme.actionButton(this, "Send ↗", MotchiTheme.ACCENT_VIOLET, 0, 0xFF090A0D, () -> {
   String sel = selectedId;
   confirmSend(sel.isEmpty() ? "discuss" : "send", null);
  });
  LinearLayout.LayoutParams sendLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  sendLp.leftMargin = MotchiTheme.dp(this, 6);
  toolbar.addView(sendBtn, sendLp);

  composerShell.addView(toolbar);
  composerOuter.addView(composerShell, csLp);

  composerNotice = MotchiTheme.text(this, "", 12f, MotchiTheme.TEXT_SECONDARY, false);
  composerNotice.setPadding(MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 4), 0);
  composerNotice.setVisibility(View.GONE);
  composerOuter.addView(composerNotice);

  wrap.addView(composerOuter);
  return wrap;
 }

 // ================= VIEW 3: STATUS & CHECKLISTS =================

 private ScrollView buildStatusView() {
  ScrollView scroll = new ScrollView(this);
  statusList = new LinearLayout(this);
  statusList.setOrientation(LinearLayout.VERTICAL);
  int p = MotchiTheme.dp(this, 14);
  statusList.setPadding(p, p, p, MotchiTheme.dp(this, 24));
  scroll.addView(statusList);
  return scroll;
 }

 // ================= VIEW 4: UPDATES & LIMITS =================

 private ScrollView buildUpdatesView() {
  ScrollView scroll = new ScrollView(this);
  updatesContainer = new LinearLayout(this);
  updatesContainer.setOrientation(LinearLayout.VERTICAL);
  int p = MotchiTheme.dp(this, 14);
  updatesContainer.setPadding(p, p, p, MotchiTheme.dp(this, 24));
  scroll.addView(updatesContainer);
  return scroll;
 }

 // ================= VIEW 5: SETTINGS =================

 private ScrollView buildSettingsView() {
  ScrollView scroll = new ScrollView(this);
  settingsContainer = new LinearLayout(this);
  settingsContainer.setOrientation(LinearLayout.VERTICAL);
  int p = MotchiTheme.dp(this, 14);
  settingsContainer.setPadding(p, p, p, MotchiTheme.dp(this, 28));
  scroll.addView(settingsContainer);
  return scroll;
 }

 // ================= PERSISTENCE =================

 private void restorePersistedState() {
  String savedConnection = SecretStore.read(this, "connection");
  if (!savedConnection.isEmpty()) {
   try {
    connection = PairingLink.restore(savedConnection);
    connState = ConnState.CONNECTING;
    connDetail = "Connecting to your Motchi host…";
    activeView = connection.scope.equals("status") ? ActiveView.STATUS : ActiveView.CHAT;
   } catch (Exception error) {
    connState = ConnState.OFFLINE;
    connDetail = "Saved connection needs a new pairing link. Your drafts and receipts are kept.";
    activeView = ActiveView.WELCOME_PAIR;
   }
  } else {
   connState = ConnState.UNPAIRED;
   connDetail = !SecretStore.read(this).isEmpty()
    ? "Earlier pairing is kept. Create a new encrypted link on your Mac."
    : "Not paired — Your Mac stays in charge";
   activeView = ActiveView.WELCOME_PAIR;
  }

  // Restore drafts (both legacy single "draft" and per-chat JSON "drafts_json")
  String legacyDraft = SecretStore.read(this, "draft");
  if (!legacyDraft.isEmpty()) drafts.setText("", legacyDraft);
  String draftsJson = SecretStore.read(this, "drafts_json");
  if (!draftsJson.isEmpty()) {
   try {
    JSONObject obj = new JSONObject(draftsJson);
    Iterator<String> keys = obj.keys();
    while (keys.hasNext()) {
     String k = keys.next();
     drafts.setText(k, obj.optString(k, ""));
    }
   } catch (Exception ignored) {}
  }

  SharedPreferences prefs = getPreferences(0);
  String lastRelay = prefs.getString("lastRelayUrl", "");
  if (!lastRelay.isEmpty() && codeRelayInput != null) {
   codeRelayInput.setText(lastRelay);
  } else if (connection != null && connection.hasRelay() && codeRelayInput != null) {
   codeRelayInput.setText(connection.relay);
  }
  operation = prefs.getString("operation", "");
  operationKind = prefs.getString("operationKind", "");
  operationSelection = prefs.getString("operationSelection", "");
  operationState = prefs.getString("operationState", operation.isEmpty() ? "" : "uncertain");
  operationReceipt = prefs.getString("operationReceipt", "");
  selectedId = prefs.getString("selectedId", "");
  currentDraftKey = selectedId;

  suppressDraftWatcher = true;
  composerInput.setText(drafts.textFor(currentDraftKey));
  suppressDraftWatcher = false;
 }

 private void persistDrafts() {
  try {
   drafts.setText(currentDraftKey, composerInput.getText().toString());
   SecretStore.save(this, "draft", drafts.textFor(""));
   JSONObject all = new JSONObject();
   all.put("", drafts.textFor(""));
   if (!currentDraftKey.isEmpty()) all.put(currentDraftKey, drafts.textFor(currentDraftKey));
   for (JSONObject t : targets) {
    String id = t.optString("id");
    String text = drafts.textFor(id);
    if (!text.isEmpty()) all.put(id, text);
   }
   SecretStore.save(this, "drafts_json", all.toString());
  } catch (Exception ignored) {}
 }

 private void savePendingOperation(String id, String kind, String sel, String st, String text) {
  operation = id; operationKind = kind; operationSelection = sel; operationState = st; operationReceipt = text;
  getPreferences(0).edit()
   .putString("operation", id)
   .putString("operationKind", kind)
   .putString("operationSelection", sel)
   .putString("operationState", st)
   .putString("operationReceipt", text)
   .apply();
 }

 private void clearPendingOperation() {
  operation = ""; operationKind = ""; operationSelection = ""; operationState = ""; operationReceipt = "";
  getPreferences(0).edit()
   .remove("operation").remove("operationKind").remove("operationSelection")
   .remove("operationState").remove("operationReceipt").apply();
 }

 // ================= PAIRING =================

 private void receivePairingIntent(Intent intent) {
  if (intent == null || intent.getData() == null) return;
  String value = intent.getData().toString();
  try {
   reviewedInvite = PairingLink.parse(value);
   pairingInput.setText(value);
   activeView = ActiveView.WELCOME_PAIR;
   showInvitePreview(reviewedInvite);
   showPairingFeedback("Pairing link received. Review host, relay, and scope before approving.", false);
   renderAll();
  } catch (Exception error) {
   activeView = ActiveView.WELCOME_PAIR;
   showPairingFeedback("Invalid pairing link. Create a fresh link in Motchi Settings on your Mac.", true);
   renderAll();
  }
 }

 private void reviewPairingLink() {
  String raw = pairingInput.getText().toString().trim();
  if (raw.isEmpty()) {
   showPairingFeedback("Paste the complete motchi://pair# link from your Mac.", true);
   return;
  }
  try {
   reviewedInvite = PairingLink.parse(raw);
   showInvitePreview(reviewedInvite);
   showPairingFeedback("Link parsed locally without consuming it. Tap Approve & Pair to connect.", false);
  } catch (Exception error) {
   reviewedInvite = null;
   invitePreviewCard.setVisibility(View.GONE);
   showPairingFeedback(error.getMessage() != null ? error.getMessage() : "Invalid pairing link.", true);
  }
 }

 private void showInvitePreview(PairingLink invite) {
  invitePreviewBody.setText(invite.summary());
  invitePreviewCard.setVisibility(View.VISIBLE);
 }

 private void showPairingFeedback(String msg, boolean error) {
  pairingFeedback.setText(msg);
  pairingFeedback.setTextColor(error ? MotchiTheme.ACCENT_RED : MotchiTheme.ACCENT_EMERALD);
  pairingFeedback.setVisibility(View.VISIBLE);
 }

 private void confirmAndPair() {
  if (pairing) return;
  if (!operation.isEmpty() && ("working".equals(operationState) || "uncertain".equals(operationState))) {
   showPairingFeedback("A delivery receipt is still pending. Resolve it before changing hosts.", true);
   return;
  }
  final PairingLink invitation;
  try {
   invitation = reviewedInvite != null ? reviewedInvite : PairingLink.parse(pairingInput.getText().toString());
  } catch (Exception error) {
   showPairingFeedback("Paste and review a valid Motchi pairing link first.", true);
   return;
  }
  String devName = deviceNameInput.getText().toString().trim();
  if (devName.isEmpty()) devName = Build.MODEL != null ? Build.MODEL : "Android Phone";
  final String finalName = devName.length() > 80 ? devName.substring(0, 80) : devName;

  new AlertDialog.Builder(this)
   .setTitle("Approve pairing?")
   .setMessage("Device: " + finalName + "\n\n" + invitation.summary())
   .setNegativeButton("Keep reviewing", null)
   .setPositiveButton("Pair now", (d, w) -> executePair(invitation, finalName))
   .show();
 }

 private void executePair(PairingLink invitation, String devName) {
  pairing = true;
  approvePairBtn.setEnabled(false);
  showPairingFeedback("Pairing securely over encrypted channel…", false);
  io.execute(() -> {
   try {
    JSONObject response = transport.request(invitation, "POST", "/api/pair", new JSONObject().put("name", devName));
    PairingLink paired = invitation.paired(response);
    SecretStore.save(this, "connection", paired.toJson().toString());
    if (paired.hasRelay()) getPreferences(0).edit().putString("lastRelayUrl", paired.relay).apply();
    connection = paired;
    handler.post(() -> {
     pairing = false;
     approvePairBtn.setEnabled(true);
     reviewedInvite = null;
     pairingInput.setText("");
     invitePreviewCard.setVisibility(View.GONE);
     pairingFeedback.setVisibility(View.GONE);
     connState = "relay".equals(transport.lastRouteUsed()) ? ConnState.CONNECTED_RELAY : ConnState.CONNECTED_DIRECT;
     connDetail = paired.scope.equals("control") ? "Conversation connected" : "Read-only status connected";
     activeView = paired.scope.equals("status") ? ActiveView.STATUS : ActiveView.CHAT;
     renderAll();
     refresh(true);
    });
   } catch (Exception error) {
    handler.post(() -> {
     pairing = false;
     approvePairBtn.setEnabled(true);
     showPairingFeedback("Pairing not confirmed. Existing connection and receipts are kept. " + error.getMessage(), true);
    });
   }
  });
 }

 private void redeemPairingCode() {
  if (pairing) return;
  String relayUrl = codeRelayInput.getText().toString().trim();
  String rawCode = pairCodeInput.getText().toString().trim().replaceAll("[\\s-]+", "");
  if (relayUrl.isEmpty()) {
   showPairingFeedback("Enter your Motchi HTTPS relay URL first.", true);
   return;
  }
  if (!rawCode.matches("\\d{8}")) {
   showPairingFeedback("Enter the 8-digit pairing code shown on your desktop.", true);
   return;
  }
  getPreferences(0).edit().putString("lastRelayUrl", relayUrl).apply();
  pairCodeBtn.setEnabled(false);
  showPairingFeedback("Verifying 8-digit code securely…", false);
  io.execute(() -> {
   try {
    PairingLink invite = SecureTransport.redeemPairingCode(relayUrl, rawCode);
    handler.post(() -> {
     pairCodeBtn.setEnabled(true);
     reviewedInvite = invite;
     pairingInput.setText("");
     pairCodeInput.setText("");
     showInvitePreview(invite);
     showPairingFeedback("Code verified — review host and scope, then tap Approve & Pair.", false);
    });
   } catch (Exception e) {
    handler.post(() -> {
     pairCodeBtn.setEnabled(true);
     showPairingFeedback(e.getMessage() != null ? e.getMessage() : "Could not verify pairing code.", true);
    });
   }
  });
 }

 private void pastePairingLink() {
  ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
  if (cm == null || !cm.hasPrimaryClip() || cm.getPrimaryClip() == null || cm.getPrimaryClip().getItemCount() == 0) {
   showPairingFeedback("Clipboard is empty. Copy the pairing link first.", true);
   return;
  }
  CharSequence cs = cm.getPrimaryClip().getItemAt(0).coerceToText(this);
  String text = cs == null ? "" : cs.toString().trim();
  if (text.isEmpty()) {
   showPairingFeedback("Clipboard is empty. Copy the pairing link first.", true);
   return;
  }
  pairingInput.setText(text);
  reviewPairingLink();
 }

 private void launchLiveQrScanner() {
  com.google.zxing.integration.android.IntentIntegrator integrator =
   new com.google.zxing.integration.android.IntentIntegrator(this);
  integrator.setCaptureActivity(QrScanActivity.class);
  integrator.setDesiredBarcodeFormats(com.google.zxing.integration.android.IntentIntegrator.QR_CODE);
  integrator.setPrompt("Point camera at the Motchi pairing QR code");
  integrator.setBeepEnabled(false);
  integrator.setOrientationLocked(true);
  integrator.setBarcodeImageEnabled(false);
  integrator.initiateScan();
 }

 private void openQrChooser() {
  launchLiveQrScanner();
 }

 private void launchQrCameraCapture() {
  try {
   ContentValues values = new ContentValues();
   values.put(MediaStore.Images.Media.DISPLAY_NAME, "motchi_qr_scan.jpg");
   values.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
   pendingQrCaptureUri = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
   Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
   if (pendingQrCaptureUri != null) {
    intent.putExtra(MediaStore.EXTRA_OUTPUT, pendingQrCaptureUri);
   }
   startActivityForResult(intent, REQ_CAPTURE_QR_PHOTO);
  } catch (Exception error) {
   cleanupPendingQrUri();
   showPairingFeedback("Could not open camera capture. Pick a QR screenshot or paste the link instead.", true);
  }
 }

 private void cleanupPendingQrUri() {
  if (pendingQrCaptureUri != null) {
   try { getContentResolver().delete(pendingQrCaptureUri, null, null); } catch (Exception ignored) {}
   pendingQrCaptureUri = null;
  }
 }

 private void decodeQrUri(Uri uri, boolean deleteAfter) {
  showPairingFeedback("Reading QR code on-device…", false);
  io.execute(() -> {
   String decoded = null;
   try {
    byte[] bytes = readUriBytes(uri, 12_000_000);
    BitmapFactory.Options bounds = new BitmapFactory.Options();
    bounds.inJustDecodeBounds = true;
    BitmapFactory.decodeByteArray(bytes, 0, bytes.length, bounds);
    int sample = 1;
    int maxDim = Math.max(bounds.outWidth, bounds.outHeight);
    while (maxDim / sample > 1600) sample *= 2;
    BitmapFactory.Options opts = new BitmapFactory.Options();
    opts.inSampleSize = sample;
    Bitmap bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.length, opts);
    if (bmp != null) {
     decoded = decodeQrBitmap(bmp);
     bmp.recycle();
    }
   } catch (Exception ignored) {}
   finally {
    if (deleteAfter) {
     try { getContentResolver().delete(uri, null, null); } catch (Exception ignored) {}
    }
   }
   final String result = decoded;
   handler.post(() -> {
    if (result == null || result.trim().isEmpty()) {
     showPairingFeedback("No QR code found in that image. Try a closer photo, a screenshot, or Paste link.", true);
     return;
    }
    pairingInput.setText(result.trim());
    reviewPairingLink();
   });
  });
 }

 private static String decodeQrBitmap(Bitmap bmp) {
  int w = bmp.getWidth(), h = bmp.getHeight();
  int[] pixels = new int[w * h];
  bmp.getPixels(pixels, 0, w, 0, 0, w, h);
  com.google.zxing.RGBLuminanceSource source = new com.google.zxing.RGBLuminanceSource(w, h, pixels);
  com.google.zxing.MultiFormatReader reader = new com.google.zxing.MultiFormatReader();
  Map<com.google.zxing.DecodeHintType, Object> hints = new EnumMap<>(com.google.zxing.DecodeHintType.class);
  hints.put(com.google.zxing.DecodeHintType.POSSIBLE_FORMATS, Collections.singletonList(com.google.zxing.BarcodeFormat.QR_CODE));
  hints.put(com.google.zxing.DecodeHintType.TRY_HARDER, Boolean.TRUE);
  reader.setHints(hints);
  try {
   com.google.zxing.BinaryBitmap hybrid = new com.google.zxing.BinaryBitmap(new com.google.zxing.common.HybridBinarizer(source));
   return reader.decodeWithState(hybrid).getText();
  } catch (Exception first) {
   try {
    com.google.zxing.BinaryBitmap global = new com.google.zxing.BinaryBitmap(new com.google.zxing.common.GlobalHistogramBinarizer(source));
    return reader.decodeWithState(global).getText();
   } catch (Exception second) {
    return null;
   }
  } finally {
   reader.reset();
  }
 }

 // ================= NETWORKING & RECEIPT RECOVERY =================

 private JSONObject request(String path, JSONObject body) throws Exception {
  PairingLink route = connection;
  if (route == null) throw new IOException("Pair this phone first.");
  return transport.request(route, body == null ? "GET" : "POST", path, body);
 }

 private void refresh(boolean userInitiated) {
  if (connection == null || polling || pairing) return;
  polling = true;
  if (userInitiated && connState != ConnState.CONNECTED_DIRECT && connState != ConnState.CONNECTED_RELAY) {
   connState = ConnState.RECONNECTING;
   connDetail = "Reconnecting…";
   renderHeaderAndBanners();
  }
  final String pendingOp = operation;
  final PairingLink activeRoute = connection;
  final String activeThread = selectedId;

  io.execute(() -> {
   try {
    boolean readOnly = activeRoute.scope.equals("status");
    JSONObject next = request(readOnly ? "/api/status" : "/api/control", null);
    JSONObject opResult = null;
    if (!pendingOp.isEmpty() && !readOnly) {
     try {
      opResult = request("/api/result?operation=" + URLEncoder.encode(pendingOp, "UTF-8"), null);
     } catch (Exception ignored) {}
    }
    List<JSONObject> hist = null;
    if (!readOnly) {
     try {
      String q = activeThread.isEmpty() ? "" : ("?thread=" + URLEncoder.encode(activeThread, "UTF-8") + "&limit=30");
      JSONObject hRes = request("/api/history" + q, null);
      JSONArray items = hRes.optJSONArray("messages");
      if (items == null) items = hRes.optJSONArray("items");
      if (items != null) {
       hist = new ArrayList<>();
       for (int i = 0; i < items.length(); i++) {
        JSONObject m = items.optJSONObject(i);
        if (m != null) hist.add(m);
       }
      }
     } catch (Exception ignored) {}
    }

    final JSONObject finalResult = opResult;
    final List<JSONObject> finalHist = hist;
    final String routeUsed = transport.lastRouteUsed();

    handler.post(() -> {
     state = next;
     if (finalHist != null) historyCache.put(activeThread, finalHist);
     connState = "relay".equals(routeUsed) ? ConnState.CONNECTED_RELAY : ConnState.CONNECTED_DIRECT;
     String mode = "relay".equals(routeUsed) ? "Remote HTTPS relay" : "Nearby TLS";
     connDetail = (readOnly ? "Read-only · " : "") + mode + " · " + DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date());
     syncTargetsFromState();
     if (finalResult != null) applyOperationResult(pendingOp, finalResult);
     renderAll();
    });
   } catch (Exception e) {
    final String msg = e.getMessage() != null ? e.getMessage() : "Connection failed";
    final boolean revoked = msg.toLowerCase(Locale.ROOT).contains("revoked") || msg.toLowerCase(Locale.ROOT).contains("expired");
    handler.post(() -> {
     connState = revoked ? ConnState.REVOKED : ConnState.OFFLINE;
     connDetail = revoked ? msg : ("Offline · " + msg);
     renderHeaderAndBanners();
     renderSidebar();
    });
   } finally {
    handler.post(() -> polling = false);
   }
  });
 }

 private void checkPendingReceiptOnly() {
  if (connection == null || operation.isEmpty()) return;
  final String opId = operation;
  receiptCheckBtn.setEnabled(false);
  io.execute(() -> {
   try {
    JSONObject result = request("/api/result?operation=" + URLEncoder.encode(opId, "UTF-8"), null);
    handler.post(() -> {
     receiptCheckBtn.setEnabled(true);
     applyOperationResult(opId, result);
     renderAll();
    });
   } catch (Exception e) {
    handler.post(() -> {
     receiptCheckBtn.setEnabled(true);
     operationState = "uncertain";
     operationReceipt = "Could not verify receipt (" + e.getMessage() + "). Do not resend automatically; check again when online.";
     savePendingOperation(opId, operationKind, operationSelection, operationState, operationReceipt);
     renderReceiptCard();
    });
   }
  });
 }

 private void applyOperationResult(String pendingOp, JSONObject result) {
  if (result == null || !pendingOp.equals(operation)) return;
  String opState = result.optString("state", "uncertain");
  JSONObject answer = result.optJSONObject("result");
  String text = answer != null ? answer.optString("text", "") : "";
  operationState = opState;
  operationReceipt = text.isEmpty() ? ("Operation state: " + opState) : text;
  savePendingOperation(pendingOp, operationKind, operationSelection, operationState, operationReceipt);

  if (!text.isEmpty() && "discuss".equals(operationKind) && "done".equals(opState)) {
   discussion.put(operationSelection, text);
   appendSessionTurn(operationSelection, "Motchi", text, false);
  }
  drafts.setText(currentDraftKey, composerInput.getText().toString());
  boolean clearedDone = drafts.applyTerminalState(pendingOp, opState);
  if (!"working".equals(opState)) {
   recentReceipts.add(0, opState.toUpperCase(Locale.ROOT) + " · " + shortId(pendingOp) + " · " + operationReceipt);
   if (recentReceipts.size() > 20) recentReceipts.remove(recentReceipts.size() - 1);
   if (clearedDone && operationSelection.equals(currentDraftKey)) {
    String updatedText = drafts.textFor(currentDraftKey);
    if (!composerInput.getText().toString().equals(updatedText)) {
     suppressDraftWatcher = true;
     composerInput.setText(updatedText);
     suppressDraftWatcher = false;
    }
    renderAttachmentStrip();
   }
   persistDrafts();
  }
 }

 private void appendSessionTurn(String chatKey, String sender, String body, boolean fromUser) {
  try {
   List<JSONObject> list = sessionTurns.computeIfAbsent(chatKey, k -> new ArrayList<>());
   list.add(new JSONObject()
    .put("sender", sender)
    .put("text", body)
    .put("role", fromUser ? "user" : "assistant")
    .put("time", DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date())));
  } catch (JSONException ignored) {}
 }

 // ================= TARGETS & DRAFT SELECTION =================

 private void syncTargetsFromState() {
  drafts.setText(currentDraftKey, composerInput.getText().toString());
  targets.clear();
  try {
   targets.add(new JSONObject()
    .put("id", "")
    .put("agent", "Motchi")
    .put("title", "General Chat")
    .put("status", "Ask Motchi across projects or attach photos and documents."));
  } catch (JSONException ignored) {}

  JSONArray chats = state.optJSONArray("chats");
  if (chats != null) {
   for (int i = 0; i < chats.length(); i++) {
    JSONObject r = chats.optJSONObject(i);
    if (r != null) targets.add(r);
   }
  }
  JSONArray starts = state.optJSONArray("starts");
  if (starts != null) {
   for (int i = 0; i < starts.length(); i++) {
    JSONObject r = starts.optJSONObject(i);
    if (r != null) targets.add(r);
   }
  }
  if (!selectedId.isEmpty() && findTarget(selectedId) == null) {
   try {
    targets.add(new JSONObject()
     .put("id", selectedId)
     .put("agent", "Unavailable")
     .put("title", "Previous chat unavailable")
     .put("status", "This previous destination is no longer offered. Choose another chat explicitly."));
   } catch (JSONException ignored) {}
  }
 }

 private JSONObject findTarget(String id) {
  for (JSONObject t : targets) {
   if (t.optString("id").equals(id)) return t;
  }
  return null;
 }

 private void selectChat(String id) {
  if (voice != null && voice.isRecording()) voice.cancel();
  drafts.setText(currentDraftKey, composerInput.getText().toString());
  selectedId = id == null ? "" : id;
  currentDraftKey = selectedId;
  getPreferences(0).edit().putString("selectedId", selectedId).apply();
  suppressDraftWatcher = true;
  composerInput.setText(drafts.textFor(currentDraftKey));
  suppressDraftWatcher = false;
  if (connection != null && !connection.scope.equals("status")) {
   activeView = ActiveView.CHAT;
  }
  setDrawerOpen(false);
  renderAll();
 }

 private String targetDisplayName(JSONObject chat) {
  if (chat == null) return "Motchi · General Chat";
  String id = chat.optString("id");
  if (id.isEmpty()) return "Motchi · General Chat";
  if (id.startsWith("new:")) return "New " + chat.optString("client", "Agent") + " · " + chat.optString("title", "Project");
  return chat.optString("agent", "Agent") + " · " + chat.optString("title", "Chat");
 }

 // ================= SEND & EXPLICIT CONFIRMATION =================

 private void confirmSend(String kind, String questionId) {
  if (pairing || connection == null) {
   showComposerNotice("Pair with your Motchi host first.");
   return;
  }
  if (!connection.scope.equals("control")) {
   showComposerNotice("This phone has read-only status access and cannot send tasks.");
   return;
  }
  if (!operation.isEmpty() && ("working".equals(operationState) || "uncertain".equals(operationState))) {
   showComposerNotice("A previous delivery is still pending or uncertain. Check its receipt before sending another.");
   return;
  }
  if (voice != null && voice.isRecording()) {
   showComposerNotice("Finish or cancel voice recording before sending.");
   return;
  }
  String sel = selectedId;
  String rawText = composerInput.getText().toString();
  String text = rawText.trim();
  drafts.setText(sel, rawText);
  persistDrafts();

  List<AttachmentSpec.Item> atts = new ArrayList<>(drafts.attachmentsFor(sel));
  if ((!kind.equals("discuss") && sel.isEmpty()) || (text.isEmpty() && atts.isEmpty()) || text.length() > 3000) {
   showComposerNotice(kind.equals("discuss")
    ? "Enter 1–3,000 characters or attach a photo/file."
    : "Choose an agent chat and enter text or attach a document.");
   return;
  }
  String action = kind.equals("send") && sel.startsWith("new:") ? "start" : kind;
  if (sel.startsWith("new:") && !action.equals("start")) {
   showComposerNotice("Choose an existing chat for this action.");
   return;
  }
  if (!action.equals("discuss") && atts.stream().anyMatch(x -> x.image)) {
   showComposerNotice("Image attachments require Ask Motchi. Text and document files can be sent to agents.");
   return;
  }

  JSONObject target = findTarget(sel);
  String destLabel = targetDisplayName(target);
  StringBuilder preview = new StringBuilder();
  preview.append("Destination: ").append(destLabel).append("\n\n");
  if (!text.isEmpty()) preview.append(text);
  if (!atts.isEmpty()) {
   if (!text.isEmpty()) preview.append("\n\n");
   preview.append("Attachments (").append(atts.size()).append("): ");
   for (int k = 0; k < atts.size(); k++) {
    if (k > 0) preview.append(", ");
    preview.append(atts.get(k).name);
   }
  }
  String title = action.equals("start") ? "Start new agent chat?"
   : action.equals("answer") ? "Submit reply to question?"
   : action.equals("discuss") ? "Ask Motchi?"
   : "Send to agent?";

  new AlertDialog.Builder(this)
   .setTitle(title)
   .setMessage(preview.toString())
   .setNegativeButton("Keep editing", null)
   .setPositiveButton("Send", (d, w) -> submitOperation(action, questionId, sel, text, rawText, atts))
   .show();
 }

 private void submitOperation(String kind, String questionId, String selection, String text, String rawText, List<AttachmentSpec.Item> atts) {
  String id = UUID.randomUUID().toString();
  drafts.beginSubmit(id, selection, rawText, atts);
  savePendingOperation(id, kind, selection, "working", "Sending encrypted request…");
  if (!text.isEmpty()) appendSessionTurn(selection, "You", text, true);
  renderAll();

  io.execute(() -> {
   try {
    JSONObject body = new JSONObject()
     .put("operation", id)
     .put("kind", kind)
     .put("text", text)
     .put("selection", selection);
    if (questionId != null) body.put("questionId", questionId);
    if (!atts.isEmpty()) body.put("attachments", AttachmentSpec.toWireArray(atts));
    JSONObject result = request("/api/control", body);
    handler.post(() -> {
     applyOperationResult(id, result);
     renderAll();
     if ("working".equals(result.optString("state"))) refresh(false);
    });
   } catch (Exception e) {
    handler.post(() -> {
     if (e instanceof SecureTransport.ApiError && ((SecureTransport.ApiError) e).status == 400) {
      drafts.cancelNotSubmitted(id);
      savePendingOperation(id, kind, selection, "not-submitted", "Not submitted — your draft and attachments are preserved. " + e.getMessage());
     } else {
      savePendingOperation(id, kind, selection, "uncertain",
       "Delivery not confirmed (" + e.getMessage() + "). Your draft stays here. Never resend blindly — tap Check receipt.");
     }
     renderAll();
    });
   }
  });
 }

 // ================= ATTACHMENTS =================

 private void openAttachmentChooser() {
  if (pairing || connection == null) {
   showComposerNotice("Pair with your Motchi host first.");
   return;
  }
  if (!connection.scope.equals("control")) {
   showComposerNotice("This phone has read-only status access.");
   return;
  }
  new AlertDialog.Builder(this)
   .setTitle("Attach to message")
   .setItems(new CharSequence[]{"Photos & library", "Files"}, (d, which) -> {
    Intent i;
    if (which == 0) {
     if (Build.VERSION.SDK_INT >= 33) {
      i = new Intent(MediaStore.ACTION_PICK_IMAGES).putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, AttachmentSpec.MAX_ATTACHMENTS);
     } else {
      i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
     }
     startActivityForResult(i, REQ_PICK_PHOTOS);
    } else {
     i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
      .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
      .putExtra(Intent.EXTRA_MIME_TYPES, AttachmentSpec.PICKER_MIMES);
     startActivityForResult(i, REQ_PICK_FILES);
    }
   }).show();
 }

 @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
  com.google.zxing.integration.android.IntentResult qrResult =
   com.google.zxing.integration.android.IntentIntegrator.parseActivityResult(requestCode, resultCode, data);
  if (qrResult != null) {
   String scanned = qrResult.getContents();
   if (scanned != null && !scanned.trim().isEmpty()) {
    pairingInput.setText(scanned.trim());
    reviewPairingLink();
   } else {
    showPairingFeedback("QR scan cancelled.", false);
   }
   return;
  }
  super.onActivityResult(requestCode, resultCode, data);
  if (requestCode == REQ_PICK_QR_IMAGE) {
   if (resultCode == RESULT_OK && data != null && data.getData() != null) {
    decodeQrUri(data.getData(), false);
   }
   return;
  }
  if (requestCode == REQ_CAPTURE_QR_PHOTO) {
   Uri captured = pendingQrCaptureUri;
   pendingQrCaptureUri = null;
   if (resultCode == RESULT_OK) {
    if (captured != null) {
     decodeQrUri(captured, true);
    } else if (data != null && data.getExtras() != null && data.getExtras().get("data") instanceof Bitmap) {
     Bitmap thumb = (Bitmap) data.getExtras().get("data");
     String decoded = decodeQrBitmap(thumb);
     if (decoded != null && !decoded.trim().isEmpty()) {
      pairingInput.setText(decoded.trim());
      reviewPairingLink();
     } else {
      showPairingFeedback("Could not read QR from preview. Pick a QR screenshot or paste the link.", true);
     }
    }
   } else if (captured != null) {
    try { getContentResolver().delete(captured, null, null); } catch (Exception ignored) {}
   }
   return;
  }
  if (resultCode != RESULT_OK || data == null || (requestCode != REQ_PICK_PHOTOS && requestCode != REQ_PICK_FILES)) return;
  List<Uri> uris = new ArrayList<>();
  ClipData clip = data.getClipData();
  if (clip != null) {
   for (int i = 0; i < clip.getItemCount(); i++) {
    Uri u = clip.getItemAt(i).getUri();
    if (u != null) uris.add(u);
   }
  } else if (data.getData() != null) {
   uris.add(data.getData());
  }
  if (uris.isEmpty()) return;
  final String destKey = currentDraftKey;
  io.execute(() -> {
   List<AttachmentSpec.Item> existing = new ArrayList<>(drafts.attachmentsFor(destKey));
   List<AttachmentSpec.Item> added = new ArrayList<>();
   StringBuilder errs = new StringBuilder();
   for (Uri uri : uris) {
    try {
     String name = queryDisplayName(uri);
     String mime = getContentResolver().getType(uri);
     byte[] bytes = readUriBytes(uri, 8_000_000);
     if (AttachmentSpec.isImageCandidate(name, mime) && bytes.length > 1_150_000) {
      bytes = downscaleImage(bytes);
      mime = "image/jpeg";
     }
     AttachmentSpec.Item item = AttachmentSpec.validate(name, mime, bytes, existing.size() + added.size(), AttachmentSpec.totalBytes(existing) + AttachmentSpec.totalBytes(added));
     added.add(item);
    } catch (Exception e) {
     if (errs.length() > 0) errs.append(" ");
     errs.append(e.getMessage());
    }
   }
   handler.post(() -> {
    drafts.attachmentsFor(destKey).addAll(added);
    if (errs.length() > 0) showComposerNotice(errs.toString());
    if (destKey.equals(currentDraftKey)) renderAttachmentStrip();
   });
  });
 }

 private String queryDisplayName(Uri uri) {
  try (Cursor c = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
   if (c != null && c.moveToFirst()) {
    int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
    if (idx >= 0) return c.getString(idx);
   }
  } catch (Exception ignored) {}
  return uri.getLastPathSegment() != null ? uri.getLastPathSegment() : "attachment";
 }

 private byte[] readUriBytes(Uri uri, int maxBytes) throws IOException {
  try (InputStream in = getContentResolver().openInputStream(uri)) {
   if (in == null) throw new IOException("Could not open selected file.");
   ByteArrayOutputStream out = new ByteArrayOutputStream();
   byte[] buf = new byte[8192];
   int n;
   while ((n = in.read(buf)) != -1) {
    if (out.size() + n > maxBytes) throw new IOException("Selected file is too large.");
    out.write(buf, 0, n);
   }
   return out.toByteArray();
  }
 }

 private byte[] downscaleImage(byte[] raw) throws IOException {
  Bitmap bmp = BitmapFactory.decodeByteArray(raw, 0, raw.length);
  if (bmp == null) throw new IOException("Unreadable image.");
  int w = bmp.getWidth(), h = bmp.getHeight();
  float scale = Math.min(1f, 1600f / Math.max(1, Math.max(w, h)));
  Bitmap scaled = scale < 1f ? Bitmap.createScaledBitmap(bmp, Math.max(1, Math.round(w * scale)), Math.max(1, Math.round(h * scale)), true) : bmp;
  ByteArrayOutputStream out = new ByteArrayOutputStream();
  scaled.compress(Bitmap.CompressFormat.JPEG, 84, out);
  if (scaled != bmp) scaled.recycle();
  bmp.recycle();
  return out.toByteArray();
 }

 // ================= RENDERING =================

 private void renderAll() {
  if (targets.isEmpty()) syncTargetsFromState();
  renderSidebar();
  renderHeaderAndBanners();
  renderAgentIsland();
  renderReceiptCard();

  welcomeView.setVisibility(activeView == ActiveView.WELCOME_PAIR ? View.VISIBLE : View.GONE);
  chatView.setVisibility(activeView == ActiveView.CHAT ? View.VISIBLE : View.GONE);
  statusView.setVisibility(activeView == ActiveView.STATUS ? View.VISIBLE : View.GONE);
  updatesView.setVisibility(activeView == ActiveView.UPDATES ? View.VISIBLE : View.GONE);
  settingsView.setVisibility(activeView == ActiveView.SETTINGS ? View.VISIBLE : View.GONE);

  if (activeView == ActiveView.CHAT) renderChatTranscript();
  if (activeView == ActiveView.STATUS) renderStatusDashboard();
  if (activeView == ActiveView.UPDATES) renderUpdatesScreen();
  if (activeView == ActiveView.SETTINGS) renderSettingsScreen();
 }

 private void renderSidebar() {
  sidebarNavList.removeAllViews();
  boolean isStatusOnly = connection != null && connection.scope.equals("status");

  if (!isStatusOnly && connection != null) {
   sidebarNavList.addView(sidebarRow("General Chat", null, activeView == ActiveView.CHAT && selectedId.isEmpty(), -1, () -> selectChat("")));
  }
  JSONArray projects = state.optJSONArray("projects");
  String projBadge = projects != null ? String.valueOf(projects.length()) : "0";
  sidebarNavList.addView(sidebarRow("Project Status", projBadge, activeView == ActiveView.STATUS, -1, () -> {
   activeView = ActiveView.STATUS;
   setDrawerOpen(false);
   renderAll();
  }));
  JSONArray notices = state.optJSONArray("notices");
  String noticeBadge = notices != null ? String.valueOf(notices.length()) : "0";
  sidebarNavList.addView(sidebarRow("Updates & Limits", noticeBadge, activeView == ActiveView.UPDATES, -1, () -> {
   activeView = ActiveView.UPDATES;
   setDrawerOpen(false);
   renderAll();
  }));
  sidebarNavList.addView(sidebarRow("Settings & Relay", null, activeView == ActiveView.SETTINGS, -1, () -> {
   activeView = ActiveView.SETTINGS;
   setDrawerOpen(false);
   renderAll();
  }));
  if (connection == null) {
   sidebarNavList.addView(sidebarRow("Pair a Host", null, activeView == ActiveView.WELCOME_PAIR, -1, () -> {
    activeView = ActiveView.WELCOME_PAIR;
    setDrawerOpen(false);
    renderAll();
   }));
  }

  sidebarChatsList.removeAllViews();
  sidebarStartsList.removeAllViews();
  int chatCount = 0, startCount = 0;
  for (JSONObject t : targets) {
   String id = t.optString("id");
   if (id.isEmpty()) continue;
   if (id.startsWith("new:")) {
    startCount++;
    sidebarStartsList.addView(sidebarRow(t.optString("client", "Agent") + " · " + t.optString("title", "Project"), null, activeView == ActiveView.CHAT && id.equals(selectedId), -1, () -> selectChat(id)));
   } else {
    chatCount++;
    int ctxPct = t.has("contextPercent") ? t.optInt("contextPercent", -1) : -1;
    sidebarChatsList.addView(sidebarRow(t.optString("agent", "Agent") + " · " + t.optString("title", "Chat"), null, activeView == ActiveView.CHAT && id.equals(selectedId), ctxPct, () -> selectChat(id)));
   }
  }
  if (chatCount == 0) {
   TextView empty = MotchiTheme.text(this, connection == null ? "Pair to list active chats" : "No active desktop chats", 12f, MotchiTheme.TEXT_MUTED, false);
   empty.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4));
   sidebarChatsList.addView(empty);
  }
  if (startCount == 0) {
   TextView empty = MotchiTheme.text(this, "No offered project starts", 12f, MotchiTheme.TEXT_MUTED, false);
   empty.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4));
   sidebarStartsList.addView(empty);
  }

  // Footer status dot & route tag
  int dotColor = MotchiTheme.TEXT_MUTED;
  String footText = "Not paired";
  String routeTag = "Idle";
  if (connState == ConnState.CONNECTED_DIRECT) {
   dotColor = MotchiTheme.ACCENT_EMERALD; footText = "Connected"; routeTag = "Nearby TLS";
  } else if (connState == ConnState.CONNECTED_RELAY) {
   dotColor = MotchiTheme.ACCENT_CYAN; footText = "Connected"; routeTag = "HTTPS Relay";
  } else if (connState == ConnState.CONNECTING || connState == ConnState.RECONNECTING) {
   dotColor = MotchiTheme.ACCENT_YELLOW; footText = "Reconnecting…"; routeTag = connection != null && connection.hasRelay() ? "Relay" : "Nearby";
  } else if (connState == ConnState.OFFLINE) {
   dotColor = MotchiTheme.ACCENT_RED; footText = "Offline"; routeTag = connection != null && connection.hasRelay() ? "Relay" : "Nearby";
  } else if (connState == ConnState.REVOKED) {
   dotColor = MotchiTheme.ACCENT_RED; footText = "Revoked"; routeTag = "Re-pair";
  }
  sidebarStatusDot.setBackground(MotchiTheme.circle(this, dotColor, 0, 0));
  sidebarConnText.setText(footText);
  sidebarRouteTag.setText(routeTag);
 }

 private View sidebarRow(String title, String badge, boolean selected, int contextPct, Runnable onClick) {
  LinearLayout row = new LinearLayout(this);
  row.setOrientation(LinearLayout.HORIZONTAL);
  row.setGravity(Gravity.CENTER_VERTICAL);
  row.setBackground(selected ? MotchiTheme.rounded(this, MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, 1f, 10f) : null);
  int hp = MotchiTheme.dp(this, 10);
  int vp = MotchiTheme.dp(this, 9);
  row.setPadding(hp, vp, hp, vp);
  row.setMinimumHeight(MotchiTheme.dp(this, 42));
  row.setOnClickListener(v -> onClick.run());

  TextView lbl = MotchiTheme.text(this, title, 13f, selected ? MotchiTheme.TEXT_PRIMARY : MotchiTheme.TEXT_SECONDARY, selected);
  lbl.setSingleLine(true);
  lbl.setEllipsize(TextUtils.TruncateAt.END);
  row.addView(lbl, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  if (contextPct >= -1 && badge == null && !title.equals("General Chat") && !title.equals("Settings & Relay") && !title.equals("Pair a Host")) {
   MotchiTheme.ContextRingView ring = new MotchiTheme.ContextRingView(this, contextPct);
   LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 16), MotchiTheme.dp(this, 16));
   rLp.leftMargin = MotchiTheme.dp(this, 6);
   row.addView(ring, rLp);
  }
  if (badge != null) {
   TextView b = MotchiTheme.mono(this, badge, 11f, MotchiTheme.TEXT_MUTED);
   b.setBackground(MotchiTheme.pill(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, 1f));
   b.setPadding(MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 2), MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 2));
   row.addView(b);
  }
  return row;
 }

 private void renderHeaderAndBanners() {
  if (activeView == ActiveView.WELCOME_PAIR) {
   headerTitle.setText("Motchi Phone");
   headerSub.setText(connDetail);
  } else if (activeView == ActiveView.SETTINGS) {
   headerTitle.setText("Settings");
   headerSub.setText(connection != null ? connection.modeLabel() : "Not paired");
  } else if (activeView == ActiveView.STATUS) {
   headerTitle.setText("Project Status");
   headerSub.setText(connDetail);
  } else if (activeView == ActiveView.UPDATES) {
   headerTitle.setText("Updates & Limits");
   headerSub.setText(connDetail);
  } else {
   JSONObject t = findTarget(selectedId);
   headerTitle.setText(targetDisplayName(t));
   headerSub.setText(connDetail);
  }

  // Connection banner
  if (connState == ConnState.OFFLINE) {
   connBanner.setVisibility(View.VISIBLE);
   connBanner.setBackgroundColor(MotchiTheme.BANNER_ERR_BG);
   connBannerText.setText(connDetail + (!operation.isEmpty() ? " · Pending receipt kept; do not resend." : ""));
   connBannerAction.setText("Retry");
   connBannerAction.setOnClickListener(v -> refresh(true));
  } else if (connState == ConnState.RECONNECTING) {
   connBanner.setVisibility(View.VISIBLE);
   connBanner.setBackgroundColor(MotchiTheme.BANNER_WARN_BG);
   connBannerText.setText("Reconnecting to Motchi host… Drafts are preserved locally.");
   connBannerAction.setText("Refresh");
   connBannerAction.setOnClickListener(v -> refresh(true));
  } else if (connState == ConnState.REVOKED) {
   connBanner.setVisibility(View.VISIBLE);
   connBanner.setBackgroundColor(MotchiTheme.BANNER_ERR_BG);
   connBannerText.setText(connDetail);
   connBannerAction.setText("Pair");
   connBannerAction.setOnClickListener(v -> { activeView = ActiveView.WELCOME_PAIR; renderAll(); });
  } else if (connection != null && connection.scope.equals("status")) {
   connBanner.setVisibility(View.VISIBLE);
   connBanner.setBackgroundColor(MotchiTheme.BANNER_INFO_BG);
   connBannerText.setText("Read-only status scope — this device cannot send tasks or replies.");
   connBannerAction.setText("Settings");
   connBannerAction.setOnClickListener(v -> { activeView = ActiveView.SETTINGS; renderAll(); });
  } else {
   connBanner.setVisibility(View.GONE);
  }
 }

 private void renderAgentIsland() {
  boolean showIsland = connection != null && !connection.scope.equals("status") && activeView == ActiveView.CHAT;
  agentIslandScroll.setVisibility(showIsland ? View.VISIBLE : View.GONE);
  if (!showIsland) return;

  agentIslandRow.removeAllViews();
  for (JSONObject t : targets) {
   String id = t.optString("id");
   if (id.startsWith("new:")) continue;
   boolean active = id.equals(selectedId);
   String label = id.isEmpty() ? "Motchi · General" : (t.optString("agent", "Agent") + " · " + t.optString("title", "Chat"));
   if (label.length() > 26) label = label.substring(0, 25) + "…";

   LinearLayout pill = new LinearLayout(this);
   pill.setOrientation(LinearLayout.HORIZONTAL);
   pill.setGravity(Gravity.CENTER_VERTICAL);
   pill.setBackground(MotchiTheme.pill(this, active ? MotchiTheme.BG_PILL_ACTIVE : MotchiTheme.BG_PILL, active ? MotchiTheme.BORDER_VIOLET : MotchiTheme.BORDER_HAIRLINE, 1f));
   pill.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 7));
   pill.setMinimumHeight(MotchiTheme.dp(this, 36));
   pill.setOnClickListener(v -> selectChat(id));

   View dot = new View(this);
   dot.setBackground(MotchiTheme.circle(this, active ? MotchiTheme.ACCENT_VIOLET : MotchiTheme.ACCENT_EMERALD, 0, 0));
   LinearLayout.LayoutParams dLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 7));
   dLp.rightMargin = MotchiTheme.dp(this, 6);
   pill.addView(dot, dLp);
   pill.addView(MotchiTheme.text(this, label, 12.5f, active ? MotchiTheme.TEXT_PRIMARY : MotchiTheme.TEXT_SECONDARY, active));

   LinearLayout.LayoutParams pLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
   pLp.rightMargin = MotchiTheme.dp(this, 8);
   agentIslandRow.addView(pill, pLp);
  }
 }

 private void renderReceiptCard() {
  if (operation.isEmpty() && operationReceipt.isEmpty()) {
   receiptCard.setVisibility(View.GONE);
   return;
  }
  receiptCard.setVisibility(View.VISIBLE);
  receiptTitle.setText("Receipt · " + shortId(operation));
  String st = operationState.isEmpty() ? "uncertain" : operationState;
  receiptBadge.setText(st.toUpperCase(Locale.ROOT));
  if ("done".equals(st)) {
   receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_OK_BG, MotchiTheme.BORDER_EMERALD, 1f, 12f));
   receiptBadge.setTextColor(MotchiTheme.ACCENT_EMERALD);
  } else if ("failed".equals(st) || "not-submitted".equals(st)) {
   receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_ERR_BG, MotchiTheme.BORDER_RED, 1f, 12f));
   receiptBadge.setTextColor(MotchiTheme.ACCENT_RED);
  } else if ("uncertain".equals(st)) {
   receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_WARN_BG, MotchiTheme.BORDER_YELLOW, 1f, 12f));
   receiptBadge.setTextColor(MotchiTheme.ACCENT_YELLOW);
  } else {
   receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_INFO_BG, MotchiTheme.BORDER_VIOLET, 1f, 12f));
   receiptBadge.setTextColor(MotchiTheme.ACCENT_VIOLET);
  }
  receiptBody.setText(operationReceipt.isEmpty() ? "Waiting for confirmation from your Motchi host…" : operationReceipt);
  receiptCheckBtn.setVisibility(operation.isEmpty() ? View.GONE : View.VISIBLE);
  receiptDismissBtn.setEnabled(!"working".equals(st));
 }

 private void renderChatTranscript() {
  JSONObject chat = findTarget(selectedId);
  destinationChip.setText("To: " + targetDisplayName(chat) + (selectedId.isEmpty() ? " (General)" : ""));
  List<JSONObject> hist = historyCache.get(selectedId);
  String disc = discussion.get(selectedId);
  List<JSONObject> turns = sessionTurns.get(selectedId);
  StringBuilder sigBuilder = new StringBuilder();
  sigBuilder.append(selectedId).append('|').append(hist != null ? hist.size() : 0).append('|');
  if (hist != null && !hist.isEmpty()) sigBuilder.append(hist.get(hist.size() - 1).optString("text")).append('|');
  if (chat != null) {
   JSONObject r = chat.optJSONObject("reply");
   sigBuilder.append(r != null ? r.optString("text") : "").append('|');
   JSONArray qs = chat.optJSONArray("questions");
   sigBuilder.append(qs != null ? qs.toString() : "").append('|').append(chat.optBoolean("needsNativeApproval")).append('|');
  }
  sigBuilder.append(disc != null ? disc : "").append('|').append(turns != null ? turns.size() : 0);
  if (turns != null && !turns.isEmpty()) sigBuilder.append('|').append(turns.get(turns.size() - 1).optString("text"));
  String nextSig = sigBuilder.toString();
  if (nextSig.equals(lastTranscriptSig) && transcriptContainer.getChildCount() > 0) {
   renderAttachmentStrip();
   return;
  }
  lastTranscriptSig = nextSig;

  transcriptContainer.removeAllViews();
  boolean anyBubble = false;

  // 1. Real history from /api/history when available
  if (hist != null && !hist.isEmpty()) {
   for (JSONObject m : hist) {
    String role = m.optString("role", "assistant");
    boolean isUser = "user".equals(role);
    String sender = m.optString("sender", isUser ? "You" : chat != null ? chat.optString("agent", "Motchi") : "Motchi");
    String text = m.optString("text", m.optString("content", ""));
    if (!text.isEmpty()) {
     transcriptContainer.addView(bubbleView(sender, text, m.optString("time", ""), isUser));
     anyBubble = true;
    }
   }
  }

  // 2. Live agent reply from /api/control
  lastReply = "";
  if (chat != null) {
   JSONObject reply = chat.optJSONObject("reply");
   if (reply != null && !reply.optString("text", "").isEmpty()) {
    lastReply = reply.optString("text");
    transcriptContainer.addView(bubbleView(chat.optString("agent", "Agent"), lastReply, "Latest reply", false));
    anyBubble = true;
   }
  }

  // 3. Discussion answer
  if (disc != null && !disc.isEmpty()) {
   if (lastReply.isEmpty()) lastReply = disc;
   transcriptContainer.addView(bubbleView("Motchi", disc, "Discussion", false));
   anyBubble = true;
  }

  // 4. Local session turns (sent by user / confirmed Motchi reply)
  if (turns != null) {
   for (JSONObject turn : turns) {
    boolean isUser = "user".equals(turn.optString("role"));
    transcriptContainer.addView(bubbleView(turn.optString("sender"), turn.optString("text"), turn.optString("time"), isUser));
    anyBubble = true;
   }
  }

  // 5. Pending questions from agent
  if (chat != null) {
   JSONArray qs = chat.optJSONArray("questions");
   if (qs != null && qs.length() > 0) {
    for (int j = 0; j < qs.length(); j++) {
     JSONObject q = qs.optJSONObject(j);
     if (q == null) continue;
     anyBubble = true;
     transcriptContainer.addView(questionCardView(q));
    }
   }
   if (chat.optBoolean("needsNativeApproval")) {
    LinearLayout appNote = MotchiTheme.card(this);
    appNote.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_WARN_BG, MotchiTheme.BORDER_YELLOW, 1f, 12f));
    appNote.addView(MotchiTheme.text(this, "Approval waiting on Mac", 13.5f, MotchiTheme.ACCENT_YELLOW, true));
    appNote.addView(MotchiTheme.text(this, "A tool approval is waiting with its original owner on your Mac. Motchi Phone never creates synthetic approvals.", 12.5f, MotchiTheme.TEXT_SECONDARY, false));
    LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    lp.topMargin = MotchiTheme.dp(this, 8);
    transcriptContainer.addView(appNote, lp);
    anyBubble = true;
   }
  }

  if (!anyBubble) {
   LinearLayout empty = MotchiTheme.card(this);
   empty.addView(MotchiTheme.text(this, "Ready on encrypted link", 15f, MotchiTheme.TEXT_PRIMARY, true));
   String sub = chat != null ? chat.optString("status", "Ask Motchi across your projects or select an active desktop agent above.") : "Ask Motchi across your projects.";
   TextView st = MotchiTheme.text(this, sub, 13f, MotchiTheme.TEXT_SECONDARY, false);
   st.setPadding(0, MotchiTheme.dp(this, 6), 0, 0);
   empty.addView(st);
   transcriptContainer.addView(empty);
  }

  renderAttachmentStrip();
  transcriptScroll.post(() -> transcriptScroll.fullScroll(View.FOCUS_DOWN));
 }

 private View bubbleView(String sender, String body, String meta, boolean fromUser) {
  LinearLayout wrapper = new LinearLayout(this);
  wrapper.setOrientation(LinearLayout.VERTICAL);
  wrapper.setGravity(fromUser ? Gravity.END : Gravity.START);
  LinearLayout.LayoutParams wLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  wLp.bottomMargin = MotchiTheme.dp(this, 10);
  wrapper.setLayoutParams(wLp);

  LinearLayout bubble = new LinearLayout(this);
  bubble.setOrientation(LinearLayout.VERTICAL);
  bubble.setBackground(MotchiTheme.rounded(this, fromUser ? MotchiTheme.BG_BUBBLE_USER : MotchiTheme.BG_BUBBLE_AGENT, fromUser ? MotchiTheme.BORDER_VIOLET : MotchiTheme.BORDER_HAIRLINE, 1f, 14f));
  int p = MotchiTheme.dp(this, 12);
  bubble.setPadding(p, MotchiTheme.dp(this, 9), p, MotchiTheme.dp(this, 10));

  String header = meta != null && !meta.isEmpty() ? (sender + " · " + meta) : sender;
  TextView h = MotchiTheme.text(this, header, 11f, fromUser ? MotchiTheme.ACCENT_VIOLET : MotchiTheme.TEXT_MUTED, true);
  bubble.addView(h);

  TextView t = MotchiTheme.text(this, body, 14f, MotchiTheme.TEXT_PRIMARY, false);
  t.setTextIsSelectable(true);
  t.setPadding(0, MotchiTheme.dp(this, 4), 0, 0);
  bubble.addView(t);

  wrapper.addView(bubble, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  return wrapper;
 }

 private View questionCardView(JSONObject q) {
  LinearLayout card = MotchiTheme.card(this);
  card.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_CARD, MotchiTheme.BORDER_VIOLET, 1f, 14f));
  LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  lp.bottomMargin = MotchiTheme.dp(this, 10);
  card.setLayoutParams(lp);

  card.addView(MotchiTheme.text(this, "Agent question", 12f, MotchiTheme.ACCENT_VIOLET, true));
  TextView qText = MotchiTheme.text(this, q.optString("question", ""), 14f, MotchiTheme.TEXT_PRIMARY, false);
  qText.setPadding(0, MotchiTheme.dp(this, 6), 0, MotchiTheme.dp(this, 8));
  card.addView(qText);

  JSONArray options = q.optJSONArray("options");
  if (options != null) {
   for (int k = 0; k < options.length(); k++) {
    String choice = options.optString(k);
    Button opt = MotchiTheme.actionButton(this, choice, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> {
     composerInput.setText(choice);
     composerInput.setSelection(choice.length());
    });
    LinearLayout.LayoutParams oLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    oLp.bottomMargin = MotchiTheme.dp(this, 6);
    card.addView(opt, oLp);
   }
  }
  boolean canReply = q.optBoolean("canReply", false);
  Button replyBtn = MotchiTheme.actionButton(this, canReply ? "Reply to this question" : "Reply unavailable on phone", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, () -> confirmSend("answer", q.optString("id")));
  replyBtn.setEnabled(canReply);
  card.addView(replyBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  return card;
 }

 private void renderAttachmentStrip() {
  attachmentStrip.removeAllViews();
  List<AttachmentSpec.Item> items = drafts.attachmentsFor(currentDraftKey);
  attachmentStrip.setVisibility(items.isEmpty() ? View.GONE : View.VISIBLE);
  for (AttachmentSpec.Item item : items) {
   LinearLayout row = new LinearLayout(this);
   row.setOrientation(LinearLayout.HORIZONTAL);
   row.setGravity(Gravity.CENTER_VERTICAL);
   row.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_HAIRLINE, 1f, 8f));
   row.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 6));
   LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
   rLp.bottomMargin = MotchiTheme.dp(this, 6);

   if (item.image) {
    ImageView thumb = new ImageView(this);
    thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
    BitmapFactory.Options opts = new BitmapFactory.Options();
    opts.inSampleSize = 4;
    Bitmap bmp = BitmapFactory.decodeByteArray(item.rawBytes, 0, item.rawBytes.length, opts);
    if (bmp != null) thumb.setImageBitmap(bmp);
    LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 36), MotchiTheme.dp(this, 36));
    tLp.rightMargin = MotchiTheme.dp(this, 8);
    row.addView(thumb, tLp);
   }
   TextView name = MotchiTheme.text(this, item.name + " (" + Math.max(1, item.size / 1024) + " KB)", 12.5f, MotchiTheme.TEXT_PRIMARY, false);
   name.setSingleLine(true);
   name.setEllipsize(TextUtils.TruncateAt.END);
   row.addView(name, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

   Button remove = MotchiTheme.actionButton(this, "Remove", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.ACCENT_RED, () -> {
    drafts.attachmentsFor(currentDraftKey).remove(item);
    renderAttachmentStrip();
   });
   row.addView(remove);
   attachmentStrip.addView(row, rLp);
  }
 }

 private void updateDictationUi(boolean recording, int elapsedSeconds, String partialPreview, String statusMsg) {
  dictationStrip.setVisibility(recording ? View.VISIBLE : View.GONE);
  micBtn.setText(recording ? "Finish" : "Mic");
  micBtn.setBackground(MotchiTheme.rounded(this, recording ? MotchiTheme.BANNER_ERR_BG : MotchiTheme.BG_PILL, recording ? MotchiTheme.BORDER_RED : MotchiTheme.BORDER_SOFT, 1f, 10f));
  if (recording) {
   dictationLabel.setText("● " + (statusMsg.isEmpty() ? "Listening on-device…" : statusMsg));
   dictationTimer.setText(VoiceDictationHelper.formatElapsed(elapsedSeconds));
   dictationPartial.setText(partialPreview.isEmpty() ? "Speak clearly — tap Finish to edit in composer, or Cancel to discard." : partialPreview);
  }
 }

 private void showComposerNotice(String msg) {
  if (msg == null || msg.isEmpty()) {
   composerNotice.setVisibility(View.GONE);
   return;
  }
  composerNotice.setText(msg);
  composerNotice.setVisibility(View.VISIBLE);
 }

 // ================= RENDER: STATUS, UPDATES, SETTINGS =================

 private void renderStatusDashboard() {
  statusList.removeAllViews();
  statusList.addView(MotchiTheme.text(this, "Project status & checklists", 16f, MotchiTheme.TEXT_PRIMARY, true));
  TextView sub = MotchiTheme.text(this, connection != null && connection.scope.equals("status")
   ? "Read-only status device. Task sending is disabled by pairing scope."
   : "Synced from your connected Motchi host.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  sub.setPadding(0, MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 12));
  statusList.addView(sub);

  JSONArray projects = state.optJSONArray("projects");
  if (projects == null || projects.length() == 0) {
   LinearLayout empty = MotchiTheme.card(this);
   empty.addView(MotchiTheme.text(this, connection == null ? "Not paired yet" : "No projects reported yet", 14f, MotchiTheme.TEXT_PRIMARY, true));
   empty.addView(MotchiTheme.text(this, connection == null ? "Pair with your Mac to view live project progress." : "Tap Refresh to fetch the latest host snapshot.", 12.5f, MotchiTheme.TEXT_SECONDARY, false));
   statusList.addView(empty);
   return;
  }
  for (int i = 0; i < projects.length(); i++) {
   JSONObject p = projects.optJSONObject(i);
   if (p == null) continue;
   LinearLayout card = MotchiTheme.card(this);
   LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
   lp.bottomMargin = MotchiTheme.dp(this, 10);

   LinearLayout row = new LinearLayout(this);
   row.setOrientation(LinearLayout.HORIZONTAL);
   row.setGravity(Gravity.CENTER_VERTICAL);
   row.addView(MotchiTheme.text(this, p.optString("name", "Project"), 14.5f, MotchiTheme.TEXT_PRIMARY, true), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

   JSONObject progress = p.optJSONObject("progress");
   String progText = (progress != null && progress.optBoolean("known"))
    ? (progress.optInt("completed") + " / " + progress.optInt("total"))
    : "Progress unavailable";
   row.addView(MotchiTheme.mono(this, progText, 12f, (progress != null && progress.optBoolean("known")) ? MotchiTheme.ACCENT_EMERALD : MotchiTheme.TEXT_MUTED));
   card.addView(row);

   if (p.optBoolean("needsInput")) {
    TextView need = MotchiTheme.text(this, "● Needs attention on Mac", 12f, MotchiTheme.ACCENT_YELLOW, true);
    need.setPadding(0, MotchiTheme.dp(this, 6), 0, 0);
    card.addView(need);
   }
   statusList.addView(card, lp);
  }
 }

 private void renderUpdatesScreen() {
  updatesContainer.removeAllViews();

  // Notices
  LinearLayout nCard = MotchiTheme.card(this);
  nCard.addView(MotchiTheme.text(this, "Updates from Motchi", 15f, MotchiTheme.TEXT_PRIMARY, true));
  JSONArray rows = state.optJSONArray("notices");
  StringBuilder nt = new StringBuilder();
  if (rows != null) {
   for (int i = rows.length() - 1; i >= 0 && i >= rows.length() - 20; i--) {
    JSONObject r = rows.optJSONObject(i);
    if (r != null) nt.append(r.optString("agentName")).append(" · ").append(r.optString("title")).append("\n").append(r.optString("message")).append("\n\n");
   }
  }
  TextView nBody = MotchiTheme.text(this, nt.length() > 0 ? nt.toString().trim() : "No updates yet.", 13f, MotchiTheme.TEXT_SECONDARY, false);
  nBody.setPadding(0, MotchiTheme.dp(this, 8), 0, 0);
  nCard.addView(nBody);
  updatesContainer.addView(nCard);

  // Recent Receipts
  LinearLayout rCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  rLp.topMargin = MotchiTheme.dp(this, 12);
  rCard.addView(MotchiTheme.text(this, "Recent delivery receipts", 15f, MotchiTheme.TEXT_PRIMARY, true));
  StringBuilder rt = new StringBuilder();
  for (String r : recentReceipts) rt.append("• ").append(r).append("\n");
  TextView rBody = MotchiTheme.mono(this, rt.length() > 0 ? rt.toString().trim() : "No completed receipts in this session.", 12f, MotchiTheme.TEXT_SECONDARY);
  rBody.setPadding(0, MotchiTheme.dp(this, 8), 0, 0);
  rCard.addView(rBody);
  updatesContainer.addView(rCard, rLp);

  // Model Limits
  LinearLayout lCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams lLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  lLp.topMargin = MotchiTheme.dp(this, 12);
  lCard.addView(MotchiTheme.text(this, "Reported model limits", 15f, MotchiTheme.TEXT_PRIMARY, true));
  TextView lBody = MotchiTheme.mono(this, state.optString("limits", "Unavailable"), 12f, MotchiTheme.TEXT_SECONDARY);
  lBody.setPadding(0, MotchiTheme.dp(this, 8), 0, 0);
  lCard.addView(lBody);
  updatesContainer.addView(lCard, lLp);
 }

 private void renderSettingsScreen() {
  settingsContainer.removeAllViews();

  // 1. Host & Relay Info
  LinearLayout hostCard = MotchiTheme.card(this);
  hostCard.addView(MotchiTheme.text(this, "Host & relay connection", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  if (connection != null) {
   String info = "Mode: " + connection.modeLabel()
    + "\nActive route: " + (transport.lastRouteUsed().isEmpty() ? "Not yet verified" : transport.lastRouteUsed())
    + "\nHost ID: " + connection.shortHostId()
    + "\nNearby HTTPS: " + connection.endpoint
    + "\nRemote Relay: " + (connection.hasRelay() ? connection.relay : "None (nearby Wi-Fi only)")
    + "\nTLS Leaf Pin: " + connection.shortPin()
    + "\nAccess Scope: " + connection.scopeLabel()
    + "\nRelay /health: " + relayHealthText;
   TextView infoTv = MotchiTheme.mono(this, info, 12f, MotchiTheme.TEXT_SECONDARY);
   infoTv.setTextIsSelectable(true);
   infoTv.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
   hostCard.addView(infoTv);

   if (connection.isQuickTunnel()) {
    TextView warn = MotchiTheme.text(this, "Warning: trycloudflare.com quick tunnel is test-only and not production-grade.", 12f, MotchiTheme.ACCENT_YELLOW, true);
    warn.setPadding(0, 0, 0, MotchiTheme.dp(this, 10));
    hostCard.addView(warn);
   }
   Button healthBtn = MotchiTheme.actionButton(this, "Check relay health (/health)", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_CYAN, this::runRelayHealthCheck);
   hostCard.addView(healthBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  } else {
   TextView none = MotchiTheme.text(this, "No Motchi host paired yet. Pair a host to inspect nearby TLS and remote HTTPS relay settings.", 13f, MotchiTheme.TEXT_SECONDARY, false);
   none.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
   hostCard.addView(none);
   Button goPair = MotchiTheme.actionButton(this, "Open Pairing", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, () -> { activeView = ActiveView.WELCOME_PAIR; renderAll(); });
   hostCard.addView(goPair, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  }
  settingsContainer.addView(hostCard);

  // 2. Voice & Speech
  LinearLayout voiceCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams vLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  vLp.topMargin = MotchiTheme.dp(this, 12);
  voiceCard.addView(MotchiTheme.text(this, "Voice & dictation", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView vInfo = MotchiTheme.text(this, VoiceDictationHelper.availabilitySummary(this)
   + "\n\nLive two-way voice is not active in Motchi Phone. Dictation uses explicit Record → Finish → editable review → Send.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  vInfo.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
  voiceCard.addView(vInfo);
  Button readAloud = MotchiTheme.actionButton(this, "Read latest reply aloud (offline TTS)", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> {
   if (ttsReady && !lastReply.isEmpty()) {
    tts.speak(lastReply, TextToSpeech.QUEUE_FLUSH, null, "motchi-reply");
   } else {
    Toast.makeText(this, "No reply or offline voice available yet.", Toast.LENGTH_SHORT).show();
   }
  });
  voiceCard.addView(readAloud, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  settingsContainer.addView(voiceCard, vLp);

  // 3. App & Updates
  LinearLayout appCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams aLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  aLp.topMargin = MotchiTheme.dp(this, 12);
  appCard.addView(MotchiTheme.text(this, "App & updates", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView aInfo = MotchiTheme.mono(this, "Package: " + getPackageName() + "\nVersion: " + currentVersionLabel() + "\nRelease URL: " + SecureTransport.UPDATE_APK_URL, 11.5f, MotchiTheme.TEXT_SECONDARY);
  aInfo.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
  appCard.addView(aInfo);
  Button checkUpdate = MotchiTheme.actionButton(this, "Check for update", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, this::openUpdateUrl);
  appCard.addView(checkUpdate, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  settingsContainer.addView(appCard, aLp);

  // 4. Revoke this device
  LinearLayout revokeCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams revLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  revLp.topMargin = MotchiTheme.dp(this, 12);
  revokeCard.addView(MotchiTheme.text(this, "Device access", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView revDesc = MotchiTheme.text(this, "Revoking removes this phone's encrypted Keystore connection locally. Also revoke this device in Motchi Settings on your Mac to invalidate its credential server-side.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  revDesc.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
  revokeCard.addView(revDesc);

  Button pairNewBtn = MotchiTheme.actionButton(this, "Pair a different host", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> {
   activeView = ActiveView.WELCOME_PAIR;
   renderAll();
  });
  LinearLayout.LayoutParams pnLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  pnLp.bottomMargin = MotchiTheme.dp(this, 8);
  revokeCard.addView(pairNewBtn, pnLp);

  Button revokeBtn = MotchiTheme.actionButton(this, "Revoke this device", MotchiTheme.BANNER_ERR_BG, MotchiTheme.BORDER_RED, MotchiTheme.ACCENT_RED, this::confirmRevokeDevice);
  revokeBtn.setEnabled(connection != null);
  revokeCard.addView(revokeBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  settingsContainer.addView(revokeCard, revLp);
 }

 private void runRelayHealthCheck() {
  PairingLink route = connection;
  if (route == null) return;
  relayHealthText = "Checking " + (route.hasRelay() ? route.relay + "/health" : "relay") + "…";
  renderSettingsScreen();
  io.execute(() -> {
   SecureTransport.HealthResult res = SecureTransport.checkRelayHealth(route.relay);
   handler.post(() -> {
    relayHealthText = res.detail;
    renderSettingsScreen();
   });
  });
 }

 private void confirmRevokeDevice() {
  if (connection == null) return;
  if (!operation.isEmpty() && ("working".equals(operationState) || "uncertain".equals(operationState))) {
   new AlertDialog.Builder(this)
    .setTitle("Pending delivery receipt")
    .setMessage("A delivery receipt is still pending or uncertain. Resolve it before revoking so you don't lose tracking. You can revoke access on your Mac at any time.")
    .setPositiveButton("Keep connection", null)
    .show();
   return;
  }
  new AlertDialog.Builder(this)
   .setTitle("Revoke this device?")
   .setMessage("This removes the saved encrypted connection from Android Keystore. Your drafts stay preserved. Remember to also remove this device in Motchi Settings on your Mac.")
   .setNegativeButton("Cancel", null)
   .setPositiveButton("Revoke", (d, w) -> {
    try {
     SecretStore.save(this, "connection", "");
     connection = null;
     state = new JSONObject();
     targets.clear();
     historyCache.clear();
     connState = ConnState.UNPAIRED;
     connDetail = "Device revoked locally. Pair again with a fresh link from your Mac.";
     activeView = ActiveView.WELCOME_PAIR;
     renderAll();
    } catch (Exception e) {
     Toast.makeText(this, "Could not clear local credential: " + e.getMessage(), Toast.LENGTH_LONG).show();
    }
   })
   .show();
 }

 private void openUpdateUrl() {
  if (updater != null) {
   updater.startUpdate();
  } else {
   try {
    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(SecureTransport.UPDATE_APK_URL)));
   } catch (Exception error) {
    Toast.makeText(this, "Could not open update: " + SecureTransport.UPDATE_APK_URL, Toast.LENGTH_LONG).show();
   }
  }
 }

 private String currentVersionLabel() {
  try {
   android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
   long code = Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
   return pi.versionName + " (code " + code + ")";
  } catch (Exception e) {
   return "0.23.22-phone.5 (code 9)";
  }
 }

 private static String shortId(String id) {
  if (id == null || id.isEmpty()) return "none";
  return id.length() > 8 ? id.substring(0, 8) : id;
 }

 // ================= LIFECYCLE =================

 @Override protected void onResume() {
  super.onResume();
  visible = true;
  handler.post(tick);
 }

 @Override protected void onPause() {
  visible = false;
  handler.removeCallbacks(tick);
  if (voice != null && voice.isRecording()) voice.cancel();
  if (tts != null) tts.stop();
  persistDrafts();
  super.onPause();
 }

 @Override protected void onDestroy() {
  handler.removeCallbacksAndMessages(null);
  if (updater != null) updater.unregister();
  if (voice != null) voice.destroy();
  if (tts != null) tts.shutdown();
  io.shutdown();
  super.onDestroy();
 }
}
