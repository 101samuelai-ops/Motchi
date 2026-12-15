package io.motchi.phone;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.*;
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
 * Motchi Phone native Android client (0.23.22-phone.12).
 * Dedicated Login Gate, 4-tab desktop-parity UI (Chat, Agents/Projects, Orchestra Gallery, Settings),
 * deduplicated synced transcript, encrypted direct/relay transport, and fast live answers.
 */
public class MainActivity extends Activity {
 private static final int REQ_PICK_PHOTOS = 201;
 private static final int REQ_PICK_FILES = 202;
 private static final int REQ_PICK_QR_IMAGE = 203;
 private static final int REQ_CAMERA_PERMISSION = 702;

 private enum ActiveTab { WELCOME_PAIR, CHAT, AGENTS, ORCHESTRA, SETTINGS }
 private enum ConnState { UNPAIRED, CONNECTING, CONNECTED_DIRECT, CONNECTED_RELAY, RECONNECTING, OFFLINE, REVOKED }

 private static final class ChatEntry {
  final String key;
  final String sender;
  final String text;
  final String meta;
  final boolean fromUser;
  final String opId;
  final long createdMs;
  ChatEntry(String key, String sender, String text, String meta, boolean fromUser, String opId, long createdMs) {
   this.key = key; this.sender = sender; this.text = text; this.meta = meta;
   this.fromUser = fromUser; this.opId = opId == null ? "" : opId; this.createdMs = createdMs;
  }
 }

 private final ExecutorService io = Executors.newSingleThreadExecutor();
 private final Handler handler = new Handler(Looper.getMainLooper());
 private final SecureTransport transport = new SecureTransport();
 private final AttachmentSpec.DraftLedger drafts = new AttachmentSpec.DraftLedger();
 private final List<JSONObject> targets = new ArrayList<>();
 private final Map<String, List<JSONObject>> historyCache = new HashMap<>();
 private final Map<String, List<ChatEntry>> localTurns = new HashMap<>();
 private final Set<String> settledOps = new HashSet<>();
 private final List<String> recentReceipts = new ArrayList<>();

 private volatile PairingLink connection;
 private PairingLink reviewedInvite;
 private JSONObject state = new JSONObject();
 private ActiveTab activeTab = ActiveTab.WELCOME_PAIR;
 private ConnState connState = ConnState.UNPAIRED;
 private String connDetail = "Not connected";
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
 private LinearLayout topBar;
 private View topDivider;

 // Sidebar views
 private TextView sidebarModeSub, sidebarConnText, sidebarRouteTag;
 private View sidebarStatusDot;
 private LinearLayout sidebarChatsList, sidebarStartsList;

 // Top bar & island
 private Button drawerToggleBtn, refreshBtn;
 private TextView headerTitle, headerSub;
 private View headerStatusDot;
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
 private LoginGateView loginGate;
 private LinearLayout chatView;
 private AgentsProjectsView agentsView;
 private OrchestraGalleryView orchestraView;
 private ScrollView settingsView;
 private LinearLayout settingsContainer;

 // Bottom tab bar (shown when paired)
 private LinearLayout bottomTabBar;
 private Button tabChatBtn, tabAgentsBtn, tabOrchestraBtn, tabSettingsBtn;

 // Chat views
 private ScrollView transcriptScroll;
 private LinearLayout transcriptContainer;
 private TextView destinationChip, composerNotice;
 private LinearLayout dictationStrip, attachmentStrip;
 private TextView dictationLabel, dictationTimer, dictationPartial;
 private EditText composerInput;
 private Button attachBtn, micBtn, askBtn, sendBtn;

 private float edgeTouchStartX = -1f;
 private final Runnable tick = new Runnable() {
  @Override public void run() {
   if (visible) {
    refresh(false);
    long interval = "working".equals(operationState) ? 1200L : (activeTab == ActiveTab.CHAT ? 3000L : 6000L);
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
    showComposerNotice("Transcript ready — review or edit, then tap Send or Ask Motchi.");
   }
   @Override public void onInfo(String message) {
    showComposerNotice(message);
   }
  });

  buildShell();
  updater = new ApkUpdater(this, io, handler, new ApkUpdater.Callback() {
   @Override public void onProgress(String message) { Toast.makeText(MainActivity.this, message, Toast.LENGTH_SHORT).show(); }
   @Override public void onDone(String message) { Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show(); }
   @Override public void onError(String message) {
    new AlertDialog.Builder(MainActivity.this)
     .setTitle("Motchi update")
     .setMessage(message)
     .setNegativeButton("Close", null)
     .setPositiveButton("Open link", (d, w) -> {
      try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(SecureTransport.UPDATE_APK_URL))); }
      catch (Exception ignored) {}
     }).show();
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
  return getResources().getConfiguration().screenWidthDp >= 720;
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
  if (requestCode == REQ_CAMERA_PERMISSION) {
   if (grantResults != null && grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) {
    startQrScannerActivity();
   } else if (loginGate != null) {
    loginGate.showFeedback("Camera permission denied. Use QR photo or the 9-digit pairing code.", true);
   }
   return;
  }
  if (voice != null) voice.onPermissionResult(requestCode, grantResults);
 }

 @Override public void onBackPressed() {
  if (drawerOpen && !isTablet) {
   setDrawerOpen(false);
   return;
  }
  if (connection != null && activeTab != ActiveTab.CHAT && activeTab != ActiveTab.AGENTS) {
   activeTab = connection.scope.equals("status") ? ActiveTab.AGENTS : ActiveTab.CHAT;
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

  mainPane.setOnTouchListener((v, ev) -> {
   if (isTablet || connection == null || activeTab == ActiveTab.WELCOME_PAIR) return false;
   if (ev.getAction() == MotionEvent.ACTION_DOWN && ev.getX() < MotchiTheme.dp(this, 26)) {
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
  if (sidebarPane.getParent() instanceof ViewGroup) ((ViewGroup) sidebarPane.getParent()).removeView(sidebarPane);
  if (mainPane.getParent() instanceof ViewGroup) ((ViewGroup) mainPane.getParent()).removeView(mainPane);
  shellRow.removeAllViews();

  boolean hideSidebar = (activeTab == ActiveTab.WELCOME_PAIR && connection == null);
  if (isTablet && !hideSidebar) {
   drawerOpen = false;
   drawerScrim.setVisibility(View.GONE);
   sidebarPane.setVisibility(View.VISIBLE);
   shellRow.addView(sidebarPane, new LinearLayout.LayoutParams(MotchiTheme.dp(this, 254), ViewGroup.LayoutParams.MATCH_PARENT));
   shellRow.addView(mainPane, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
   drawerToggleBtn.setVisibility(View.GONE);
   sidebarModeSub.setText("tablet");
  } else {
   shellRow.addView(mainPane, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
   FrameLayout.LayoutParams dlp = new FrameLayout.LayoutParams(MotchiTheme.dp(this, 282), ViewGroup.LayoutParams.MATCH_PARENT);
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
  bar.setElevation(MotchiTheme.dp(this, 10));
  int p = MotchiTheme.dp(this, 12);
  bar.setPadding(p, p, p, p);

  LinearLayout top = new LinearLayout(this);
  top.setOrientation(LinearLayout.HORIZONTAL);
  top.setGravity(Gravity.CENTER_VERTICAL);
  View orb = new View(this);
  orb.setBackground(MotchiTheme.brandOrb(this));
  LinearLayout.LayoutParams orbLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 20), MotchiTheme.dp(this, 20));
  orbLp.rightMargin = MotchiTheme.dp(this, 8);
  top.addView(orb, orbLp);

  top.addView(MotchiTheme.text(this, "Motchi Hub", 15f, MotchiTheme.TEXT_PRIMARY, true));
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

  // Always offer General Chat right at top of drawer
  content.addView(sidebarRow("Motchi · General Chat", "Hub", true, -1, () -> selectChat("")));

  TextView chatsHead = MotchiTheme.text(this, "AGENT CHATS", 10.5f, MotchiTheme.TEXT_FAINT, true);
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

  bar.addView(MotchiTheme.divider(this));
  LinearLayout foot = new LinearLayout(this);
  foot.setOrientation(LinearLayout.HORIZONTAL);
  foot.setGravity(Gravity.CENTER_VERTICAL);
  foot.setPadding(MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 4));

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

  return bar;
 }

 // ================= MAIN PANE + TOP CHROME + 4 BOTTOM TABS =================

 private LinearLayout buildMainPane() {
  LinearLayout pane = new LinearLayout(this);
  pane.setOrientation(LinearLayout.VERTICAL);
  pane.setBackgroundColor(MotchiTheme.BG_CANVAS);

  topBar = new LinearLayout(this);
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
  LinearLayout tLine = new LinearLayout(this);
  tLine.setOrientation(LinearLayout.HORIZONTAL);
  tLine.setGravity(Gravity.CENTER_VERTICAL);
  headerStatusDot = new View(this);
  headerStatusDot.setBackground(MotchiTheme.circle(this, MotchiTheme.TEXT_MUTED, 0, 0));
  LinearLayout.LayoutParams hdLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 8));
  hdLp.rightMargin = MotchiTheme.dp(this, 6);
  tLine.addView(headerStatusDot, hdLp);
  headerTitle = MotchiTheme.text(this, "Motchi · General Chat", 15.5f, MotchiTheme.TEXT_PRIMARY, true);
  headerTitle.setSingleLine(true);
  headerTitle.setEllipsize(TextUtils.TruncateAt.END);
  tLine.addView(headerTitle);

  headerSub = MotchiTheme.text(this, "Connected", 11.5f, MotchiTheme.TEXT_SECONDARY, false);
  headerSub.setSingleLine(true);
  headerSub.setEllipsize(TextUtils.TruncateAt.END);
  titleStack.addView(tLine);
  titleStack.addView(headerSub);
  navRow.addView(titleStack, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  refreshBtn = MotchiTheme.actionButton(this, "↻", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, () -> refresh(true));
  refreshBtn.setContentDescription("Refresh connection and chats");
  refreshBtn.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6));
  LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  rLp.leftMargin = MotchiTheme.dp(this, 6);
  navRow.addView(refreshBtn, rLp);

  topBar.addView(navRow);

  agentIslandScroll = new HorizontalScrollView(this);
  agentIslandScroll.setHorizontalScrollBarEnabled(false);
  agentIslandRow = new LinearLayout(this);
  agentIslandRow.setOrientation(LinearLayout.HORIZONTAL);
  agentIslandRow.setGravity(Gravity.CENTER_VERTICAL);
  agentIslandRow.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 2));
  agentIslandScroll.addView(agentIslandRow);
  topBar.addView(agentIslandScroll);

  pane.addView(topBar);
  topDivider = MotchiTheme.divider(this);
  pane.addView(topDivider);

  // Connection Banner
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

  // Compact Receipt Card (shown ONLY for errors/uncertain/explicit checks — never blocks normal replies)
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
  receiptBadge = MotchiTheme.mono(this, "", 10.5f, MotchiTheme.ACCENT_VIOLET);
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
   clearPendingOperation();
   renderReceiptCard();
  });
  LinearLayout.LayoutParams rdLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  rdLp.leftMargin = MotchiTheme.dp(this, 8);
  rActions.addView(receiptCheckBtn);
  rActions.addView(receiptDismissBtn, rdLp);
  receiptCard.addView(rActions);
  pane.addView(receiptCard, rcLp);

  // Content host
  contentHost = new FrameLayout(this);
  loginGate = new LoginGateView(this, currentVersionLabel(), new LoginGateView.Listener() {
   @Override public void onRedeemCode(String code) { redeemPairingCode(code); }
   @Override public void onScanQr() { launchLiveQrScanner(); }
   @Override public void onPickQrPhoto() {
    Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
    startActivityForResult(i, REQ_PICK_QR_IMAGE);
   }
   @Override public void onApprovePair() { confirmAndPair(); }
   @Override public void onCheckUpdate() { openUpdateUrl(); }
  });
  chatView = buildChatView();
  agentsView = new AgentsProjectsView(this, new AgentsProjectsView.Listener() {
   @Override public void onOpenChat(String chatId) { selectChat(chatId); }
   @Override public void onRefresh() { refresh(true); }
  });
  orchestraView = new OrchestraGalleryView(this);
  settingsView = buildSettingsView();

  contentHost.addView(loginGate.root);
  contentHost.addView(chatView);
  contentHost.addView(agentsView.root);
  contentHost.addView(orchestraView.root);
  contentHost.addView(settingsView);
  pane.addView(contentHost, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

  // Bottom 4-Tab Bar (Chat, Agents, Orchestra, Settings)
  bottomTabBar = new LinearLayout(this);
  bottomTabBar.setOrientation(LinearLayout.HORIZONTAL);
  bottomTabBar.setBackgroundColor(MotchiTheme.BG_ELEV);
  bottomTabBar.setPadding(MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 8));
  tabChatBtn = makeTabBtn("Chat", ActiveTab.CHAT);
  tabAgentsBtn = makeTabBtn("Agents", ActiveTab.AGENTS);
  tabOrchestraBtn = makeTabBtn("Orchestra", ActiveTab.ORCHESTRA);
  tabSettingsBtn = makeTabBtn("Settings", ActiveTab.SETTINGS);
  LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
  tLp.setMargins(MotchiTheme.dp(this, 3), 0, MotchiTheme.dp(this, 3), 0);
  bottomTabBar.addView(tabChatBtn, tLp);
  bottomTabBar.addView(tabAgentsBtn, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f) {{ setMargins(MotchiTheme.dp(MainActivity.this, 3), 0, MotchiTheme.dp(MainActivity.this, 3), 0); }});
  bottomTabBar.addView(tabOrchestraBtn, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f) {{ setMargins(MotchiTheme.dp(MainActivity.this, 3), 0, MotchiTheme.dp(MainActivity.this, 3), 0); }});
  bottomTabBar.addView(tabSettingsBtn, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f) {{ setMargins(MotchiTheme.dp(MainActivity.this, 3), 0, MotchiTheme.dp(MainActivity.this, 3), 0); }});
  pane.addView(MotchiTheme.divider(this));
  pane.addView(bottomTabBar);

  return pane;
 }

 private Button makeTabBtn(String label, ActiveTab tab) {
  Button b = MotchiTheme.actionButton(this, label, 0x00000000, 0, MotchiTheme.TEXT_SECONDARY, () -> {
   if (connection == null) {
    activeTab = ActiveTab.WELCOME_PAIR;
   } else if (tab == ActiveTab.CHAT && connection.scope.equals("status")) {
    activeTab = ActiveTab.AGENTS;
    Toast.makeText(this, "Read-only status device: task chat is disabled.", Toast.LENGTH_SHORT).show();
   } else {
    activeTab = tab;
   }
   renderAll();
  });
  b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
  b.setPadding(MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 8));
  return b;
 }

 // ================= VIEW: CHAT WORKBENCH =================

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

  LinearLayout composerOuter = new LinearLayout(this);
  composerOuter.setOrientation(LinearLayout.VERTICAL);
  composerOuter.setBackgroundColor(MotchiTheme.BG_ELEV);
  composerOuter.setPadding(MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8));
  composerOuter.addView(MotchiTheme.divider(this));

  LinearLayout composerShell = new LinearLayout(this);
  composerShell.setOrientation(LinearLayout.VERTICAL);
  composerShell.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, 1f, 16f));
  int cp = MotchiTheme.dp(this, 10);
  composerShell.setPadding(cp, cp, cp, cp);
  LinearLayout.LayoutParams csLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  csLp.topMargin = MotchiTheme.dp(this, 6);

  destinationChip = MotchiTheme.text(this, "To: Motchi · General Chat", 11.5f, MotchiTheme.ACCENT_VIOLET, true);
  destinationChip.setPadding(MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 6));
  composerShell.addView(destinationChip);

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
  composerShell.addView(dictationStrip);

  attachmentStrip = new LinearLayout(this);
  attachmentStrip.setOrientation(LinearLayout.VERTICAL);
  attachmentStrip.setVisibility(View.GONE);
  composerShell.addView(attachmentStrip);

  composerInput = new EditText(this);
  composerInput.setHint("Message Motchi or ask about a project…");
  composerInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  composerInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  composerInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
  composerInput.setMinLines(2);
  composerInput.setMaxLines(6);
  composerInput.setGravity(Gravity.TOP | Gravity.START);
  composerInput.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_HAIRLINE, 1f, 10f));
  int ip = MotchiTheme.dp(this, 10);
  composerInput.setPadding(ip, ip, ip, ip);
  composerInput.setContentDescription("Message draft input");
  composerInput.addTextChangedListener(new TextWatcher() {
   @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
   @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
   @Override public void afterTextChanged(Editable s) {
    if (!suppressDraftWatcher) drafts.setText(currentDraftKey, s.toString());
   }
  });
  composerShell.addView(composerInput);

  composerNotice = MotchiTheme.text(this, "", 12f, MotchiTheme.ACCENT_YELLOW, false);
  composerNotice.setPadding(MotchiTheme.dp(this, 2), MotchiTheme.dp(this, 6), 0, 0);
  composerNotice.setVisibility(View.GONE);
  composerShell.addView(composerNotice);

  LinearLayout toolbar = new LinearLayout(this);
  toolbar.setOrientation(LinearLayout.HORIZONTAL);
  toolbar.setGravity(Gravity.CENTER_VERTICAL);
  LinearLayout.LayoutParams tbLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  tbLp.topMargin = MotchiTheme.dp(this, 8);

  attachBtn = MotchiTheme.actionButton(this, "+", MotchiTheme.BG_PILL, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, this::openAttachmentChooser);
  attachBtn.setContentDescription("Attach photo or file");
  toolbar.addView(attachBtn);

  micBtn = MotchiTheme.actionButton(this, "Mic", MotchiTheme.BG_PILL, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> voice.startOrFinish());
  micBtn.setContentDescription("Dictate message with on-device speech");
  LinearLayout.LayoutParams mLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  mLp.leftMargin = MotchiTheme.dp(this, 6);
  toolbar.addView(micBtn, mLp);

  toolbar.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));

  askBtn = MotchiTheme.actionButton(this, "Ask Motchi", MotchiTheme.BG_PILL, MotchiTheme.BORDER_VIOLET, MotchiTheme.ACCENT_VIOLET, () -> sendDirect("discuss", null));
  toolbar.addView(askBtn);

  sendBtn = MotchiTheme.actionButton(this, "Send ↗", MotchiTheme.ACCENT_VIOLET, 0, 0xFF090A0D, () -> sendDirect(selectedId.isEmpty() ? "discuss" : "send", null));
  LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  sLp.leftMargin = MotchiTheme.dp(this, 6);
  toolbar.addView(sendBtn, sLp);

  composerShell.addView(toolbar, tbLp);
  composerOuter.addView(composerShell, csLp);
  wrap.addView(composerOuter);
  return wrap;
 }

 private ScrollView buildSettingsView() {
  ScrollView scroll = new ScrollView(this);
  scroll.setFillViewport(true);
  scroll.setBackgroundColor(MotchiTheme.BG_CANVAS);
  settingsContainer = new LinearLayout(this);
  settingsContainer.setOrientation(LinearLayout.VERTICAL);
  int p = MotchiTheme.dp(this, 14);
  settingsContainer.setPadding(p, p, p, MotchiTheme.dp(this, 24));
  scroll.addView(settingsContainer);
  return scroll;
 }

 // ================= STATE PERSISTENCE =================

 private void restorePersistedState() {
  try {
   String saved = SecretStore.read(this, "connection");
   if (!saved.isEmpty()) {
    connection = PairingLink.restore(saved);
    connState = ConnState.CONNECTING;
    connDetail = connection.modeLabel();
    activeTab = connection.scope.equals("status") ? ActiveTab.AGENTS : ActiveTab.CHAT;
   } else {
    activeTab = ActiveTab.WELCOME_PAIR;
   }
  } catch (Exception e) {
   connection = null;
   activeTab = ActiveTab.WELCOME_PAIR;
   connDetail = e.getMessage() != null ? e.getMessage() : "Not connected";
  }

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
  operation = prefs.getString("operation", "");
  operationKind = prefs.getString("operationKind", "");
  operationSelection = prefs.getString("operationSelection", "");
  operationState = prefs.getString("operationState", "");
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
   .putString("operation", id).putString("operationKind", kind)
   .putString("operationSelection", sel).putString("operationState", st)
   .putString("operationReceipt", text).apply();
 }

 private void clearPendingOperation() {
  operation = ""; operationKind = ""; operationSelection = ""; operationState = ""; operationReceipt = "";
  getPreferences(0).edit()
   .remove("operation").remove("operationKind").remove("operationSelection")
   .remove("operationState").remove("operationReceipt").apply();
 }

 // ================= PAIRING =================

 private String resolveRelayUrl() {
  SharedPreferences prefs = getPreferences(0);
  String saved = prefs.getString("lastRelayUrl", "").trim();
  if (!saved.isEmpty()) {
   try { return PairingLink.origin(saved, true); }
   catch (Exception ignored) { prefs.edit().remove("lastRelayUrl").apply(); }
  }
  if (connection != null && connection.hasRelay()) {
   try { return PairingLink.origin(connection.relay, true); }
   catch (Exception ignored) {}
  }
  return SecureTransport.DEFAULT_RELAY_URL;
 }

 private void receivePairingIntent(Intent intent) {
  if (intent == null || intent.getData() == null) return;
  previewInviteRaw(intent.getData().toString(), "Pairing invite received. Review host and tap Approve & Connect.");
 }

 private void previewInviteRaw(String raw, String okMessage) {
  try {
   reviewedInvite = PairingLink.parse(raw);
   activeTab = ActiveTab.WELCOME_PAIR;
   loginGate.showPreview(reviewedInvite);
   loginGate.showFeedback(okMessage, false);
   renderAll();
  } catch (Exception error) {
   reviewedInvite = null;
   loginGate.hidePreview();
   activeTab = ActiveTab.WELCOME_PAIR;
   loginGate.showFeedback(error.getMessage() != null ? error.getMessage() : "Invalid pairing QR or code.", true);
   renderAll();
  }
 }

 private void redeemPairingCode(String rawInput) {
  if (pairing) return;
  String relayUrl = resolveRelayUrl();
  String rawCode = rawInput == null ? "" : rawInput.trim().replaceAll("[\\s-]+", "");
  if (!rawCode.matches("\\d{9}")) {
   loginGate.showFeedback("Enter the 9-digit pairing code shown on your desktop.", true);
   return;
  }
  loginGate.pairCodeBtn.setEnabled(false);
  loginGate.showFeedback("Verifying 9-digit code securely…", false);
  io.execute(() -> {
   try {
    PairingLink invite = SecureTransport.redeemPairingCode(relayUrl, rawCode);
    handler.post(() -> {
     loginGate.pairCodeBtn.setEnabled(true);
     reviewedInvite = invite;
     loginGate.pairCodeInput.setText("");
     loginGate.showPreview(invite);
     loginGate.showFeedback("Code verified — tap Approve & Connect below.", false);
    });
   } catch (Exception e) {
    handler.post(() -> {
     loginGate.pairCodeBtn.setEnabled(true);
     loginGate.showFeedback(e.getMessage() != null ? e.getMessage() : "Could not verify pairing code.", true);
    });
   }
  });
 }

 private void confirmAndPair() {
  if (pairing) return;
  if (!operation.isEmpty() && ("working".equals(operationState) || "uncertain".equals(operationState))) {
   loginGate.showFeedback("Resolve the pending receipt before switching hosts.", true);
   return;
  }
  final PairingLink invitation = reviewedInvite;
  if (invitation == null) {
   loginGate.showFeedback("Enter a 9-digit pairing code or scan a QR first.", true);
   return;
  }
  String devName = loginGate.deviceNameInput.getText().toString().trim();
  if (devName.isEmpty()) devName = Build.MODEL != null ? Build.MODEL : "Android Phone";
  final String finalName = devName.length() > 80 ? devName.substring(0, 80) : devName;

  pairing = true;
  loginGate.approvePairBtn.setEnabled(false);
  loginGate.showFeedback("Connecting securely…", false);
  io.execute(() -> {
   try {
    JSONObject response = transport.request(invitation, "POST", "/api/pair", new JSONObject().put("name", finalName));
    PairingLink paired = invitation.paired(response);
    SecretStore.save(this, "connection", paired.toJson().toString());
    if (paired.hasRelay()) getPreferences(0).edit().putString("lastRelayUrl", paired.relay).apply();
    connection = paired;
    handler.post(() -> {
     pairing = false;
     loginGate.approvePairBtn.setEnabled(true);
     reviewedInvite = null;
     loginGate.pairCodeInput.setText("");
     loginGate.hidePreview();
     loginGate.clearFeedback();
     connState = "relay".equals(transport.lastRouteUsed()) ? ConnState.CONNECTED_RELAY : ConnState.CONNECTED_DIRECT;
     connDetail = paired.scope.equals("control") ? "Connected" : "Read-only connected";
     activeTab = paired.scope.equals("status") ? ActiveTab.AGENTS : ActiveTab.CHAT;
     applyResponsiveLayout();
     renderAll();
     refresh(true);
    });
   } catch (Exception error) {
    handler.post(() -> {
     pairing = false;
     loginGate.approvePairBtn.setEnabled(true);
     loginGate.showFeedback("Pairing failed: " + error.getMessage(), true);
    });
   }
  });
 }

 private void launchLiveQrScanner() {
  if (checkSelfPermission(android.Manifest.permission.CAMERA) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
   requestPermissions(new String[]{android.Manifest.permission.CAMERA}, REQ_CAMERA_PERMISSION);
   return;
  }
  startQrScannerActivity();
 }

 private void startQrScannerActivity() {
  try {
   com.google.zxing.integration.android.IntentIntegrator integrator =
    new com.google.zxing.integration.android.IntentIntegrator(this);
   integrator.setCaptureActivity(QrScanActivity.class);
   integrator.setCameraId(0);
   integrator.setDesiredBarcodeFormats(com.google.zxing.integration.android.IntentIntegrator.QR_CODE);
   integrator.setPrompt("Point at the Motchi pairing QR code");
   integrator.setBeepEnabled(false);
   integrator.setOrientationLocked(true);
   integrator.setBarcodeImageEnabled(false);
   integrator.initiateScan();
  } catch (Exception e) {
   loginGate.showFeedback("Could not start QR scanner (" + e.getMessage() + "). Use QR photo or 9-digit code.", true);
  }
 }

 private void decodeQrUri(Uri uri) {
  loginGate.showFeedback("Reading QR code on-device…", false);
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
   final String result = decoded;
   handler.post(() -> {
    if (result == null || result.trim().isEmpty()) {
     loginGate.showFeedback("No QR code found in that image. Try Scan QR or the 9-digit code.", true);
     return;
    }
    previewInviteRaw(result.trim(), "QR verified — tap Approve & Connect below.");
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
   return reader.decodeWithState(new com.google.zxing.BinaryBitmap(new com.google.zxing.common.HybridBinarizer(source))).getText();
  } catch (Exception first) {
   try {
    return reader.decodeWithState(new com.google.zxing.BinaryBitmap(new com.google.zxing.common.GlobalHistogramBinarizer(source))).getText();
   } catch (Exception second) {
    return null;
   }
  } finally {
   reader.reset();
  }
 }

 // ================= NETWORKING & SYNC =================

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
    if (!readOnly && !activeThread.isEmpty()) {
     try {
      String q = "?thread=" + URLEncoder.encode(activeThread, "UTF-8") + "&limit=30";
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
     String mode = "relay".equals(routeUsed) ? "HTTPS Relay" : "Nearby TLS";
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
     operationReceipt = "Could not verify receipt (" + e.getMessage() + ").";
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
  String source = answer != null ? answer.optString("source", "") : "";
  operationState = opState;
  operationReceipt = text.isEmpty() ? ("Status: " + opState) : text;
  savePendingOperation(pendingOp, operationKind, operationSelection, operationState, operationReceipt);

  if (!"working".equals(opState)) {
   if ("done".equals(opState) && !text.isEmpty() && settledOps.add(pendingOp)) {
    String label = "gemini-fallback".equals(source) ? "Motchi (Gemini)" : "Motchi";
    appendLocalTurn(operationSelection, label, text, false, pendingOp);
    lastReply = text;
   }
   recentReceipts.add(0, opState.toUpperCase(Locale.ROOT) + " · " + shortId(pendingOp) + " · " + operationReceipt);
   if (recentReceipts.size() > 20) recentReceipts.remove(recentReceipts.size() - 1);

   boolean clearedDone = drafts.applyTerminalState(pendingOp, opState);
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

   // If done cleanly, auto-clear the top receipt card so the reply speaks for itself in the transcript!
   if ("done".equals(opState)) {
    clearPendingOperation();
   }
  }
 }

 private void appendLocalTurn(String chatKey, String sender, String body, boolean fromUser, String opId) {
  List<ChatEntry> list = localTurns.computeIfAbsent(chatKey, k -> new ArrayList<>());
  String k = (fromUser ? "u:" : "a:") + opId;
  for (ChatEntry existing : list) {
   if (existing.key.equals(k)) return;
  }
  String nowStr = DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date());
  list.add(new ChatEntry(k, sender, body, nowStr, fromUser, opId, System.currentTimeMillis()));
 }

 // ================= TARGETS & INSTANT SEND (NO POPUP) =================

 private void syncTargetsFromState() {
  drafts.setText(currentDraftKey, composerInput.getText().toString());
  targets.clear();
  try {
   targets.add(new JSONObject().put("id", "").put("agent", "Motchi").put("title", "General Chat").put("status", "Ask Motchi across projects or attach photos and documents."));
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
    targets.add(new JSONObject().put("id", selectedId).put("agent", "Unavailable").put("title", "Previous chat unavailable").put("status", "Choose another chat."));
   } catch (JSONException ignored) {}
  }
 }

 private JSONObject findTarget(String id) {
  for (JSONObject t : targets) if (t.optString("id").equals(id)) return t;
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
  if (connection != null && !connection.scope.equals("status")) activeTab = ActiveTab.CHAT;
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

 private void sendDirect(String kind, String questionId) {
  if (pairing || connection == null) {
   showComposerNotice("Pair with your Motchi host first.");
   return;
  }
  if (!connection.scope.equals("control")) {
   showComposerNotice("This phone has read-only status access.");
   return;
  }
  if (!operation.isEmpty() && "working".equals(operationState)) {
   showComposerNotice("Still waiting on previous reply…");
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
   showComposerNotice(kind.equals("discuss") ? "Enter 1–3,000 characters or attach a file." : "Choose an agent chat and enter text.");
   return;
  }
  String action = kind.equals("send") && sel.startsWith("new:") ? "start" : kind;
  if (sel.startsWith("new:") && !action.equals("start")) {
   showComposerNotice("Choose an existing chat for this action.");
   return;
  }
  if (!action.equals("discuss") && atts.stream().anyMatch(x -> x.image)) {
   showComposerNotice("Image attachments require Ask Motchi.");
   return;
  }

  final String id = UUID.randomUUID().toString();
  drafts.beginSubmit(id, sel, rawText, atts);
  // Immediately clear input locally so repeated clicks can't double-send, while drafts keeps recovery backup
  suppressDraftWatcher = true;
  composerInput.setText("");
  suppressDraftWatcher = false;
  showComposerNotice("");

  savePendingOperation(id, action, sel, "working", "Sending encrypted request…");
  if (!text.isEmpty()) appendLocalTurn(sel, "You", text, true, id);
  renderAll();
  handler.removeCallbacks(tick);
  handler.postDelayed(tick, 1200L);

  io.execute(() -> {
   try {
    JSONObject body = new JSONObject().put("operation", id).put("kind", action).put("text", text).put("selection", sel);
    if (questionId != null) body.put("questionId", questionId);
    if (!atts.isEmpty()) body.put("attachments", AttachmentSpec.toWireArray(atts));
    JSONObject result = request("/api/control", body);
    handler.post(() -> {
     applyOperationResult(id, result);
     renderAll();
    });
   } catch (Exception e) {
    handler.post(() -> {
     if (e instanceof SecureTransport.ApiError && ((SecureTransport.ApiError) e).status == 400) {
      drafts.cancelNotSubmitted(id);
      savePendingOperation(id, action, sel, "not-submitted", "Not submitted: " + e.getMessage());
     } else {
      savePendingOperation(id, action, sel, "uncertain", "Delivery not confirmed (" + e.getMessage() + "). Tap Check receipt.");
     }
     renderAll();
    });
   }
  });
 }

 // ================= ATTACHMENTS & ACTIVITY RESULT =================

 private void openAttachmentChooser() {
  if (pairing || connection == null) { showComposerNotice("Pair with your Motchi host first."); return; }
  new AlertDialog.Builder(this)
   .setTitle("Attach to draft")
   .setItems(new String[]{"Photos", "Files (PDF, txt, md, json, code)"}, (d, which) -> {
    Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
     .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
     .setType(which == 0 ? "image/*" : "*/*");
    if (which != 0) i.putExtra(Intent.EXTRA_MIME_TYPES, AttachmentSpec.PICKER_MIMES);
    startActivityForResult(i, which == 0 ? REQ_PICK_PHOTOS : REQ_PICK_FILES);
   }).show();
 }

 @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
  com.google.zxing.integration.android.IntentResult qrResult =
   com.google.zxing.integration.android.IntentIntegrator.parseActivityResult(requestCode, resultCode, data);
  if (qrResult != null) {
   String scanned = qrResult.getContents();
   if (scanned != null && !scanned.trim().isEmpty()) {
    previewInviteRaw(scanned.trim(), "QR verified — tap Approve & Connect below.");
   } else {
    loginGate.showFeedback("QR scan cancelled.", false);
   }
   return;
  }
  super.onActivityResult(requestCode, resultCode, data);
  if (requestCode == REQ_PICK_QR_IMAGE) {
   if (resultCode == RESULT_OK && data != null && data.getData() != null) decodeQrUri(data.getData());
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
     added.add(AttachmentSpec.validate(name, mime, bytes, existing.size() + added.size(), AttachmentSpec.totalBytes(existing) + AttachmentSpec.totalBytes(added)));
    } catch (Exception e) {
     if (errs.length() > 0) errs.append(" ");
     errs.append(e.getMessage());
    }
   }
   handler.post(() -> {
    drafts.attachmentsFor(destKey).addAll(added);
    renderAttachmentStrip();
    if (errs.length() > 0) showComposerNotice(errs.toString());
   });
  });
 }

 private String queryDisplayName(Uri uri) {
  try (Cursor cursor = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
   if (cursor != null && cursor.moveToFirst()) {
    String n = cursor.getString(0);
    if (n != null && !n.trim().isEmpty()) return n.trim();
   }
  } catch (Exception ignored) {}
  return "attachment.dat";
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
  BitmapFactory.Options bounds = new BitmapFactory.Options();
  bounds.inJustDecodeBounds = true;
  BitmapFactory.decodeByteArray(raw, 0, raw.length, bounds);
  int maxDim = Math.max(bounds.outWidth, bounds.outHeight), sample = 1;
  while (maxDim / sample > 1600) sample *= 2;
  BitmapFactory.Options opts = new BitmapFactory.Options();
  opts.inSampleSize = sample;
  Bitmap bmp = BitmapFactory.decodeByteArray(raw, 0, raw.length, opts);
  if (bmp == null) throw new IOException("Unsupported or corrupted image.");
  try {
   ByteArrayOutputStream out = new ByteArrayOutputStream();
   bmp.compress(Bitmap.CompressFormat.JPEG, 82, out);
   return out.toByteArray();
  } finally {
   bmp.recycle();
  }
 }

 // ================= RENDERING =================

 private void renderAll() {
  if (connection == null) activeTab = ActiveTab.WELCOME_PAIR;
  boolean isLogin = (activeTab == ActiveTab.WELCOME_PAIR);

  topBar.setVisibility(isLogin ? View.GONE : View.VISIBLE);
  topDivider.setVisibility(isLogin ? View.GONE : View.VISIBLE);
  bottomTabBar.setVisibility(connection == null ? View.GONE : View.VISIBLE);
  if (isTablet && (isLogin != (sidebarPane.getVisibility() == View.GONE))) {
   applyResponsiveLayout();
  }

  loginGate.root.setVisibility(activeTab == ActiveTab.WELCOME_PAIR ? View.VISIBLE : View.GONE);
  chatView.setVisibility(activeTab == ActiveTab.CHAT ? View.VISIBLE : View.GONE);
  agentsView.root.setVisibility(activeTab == ActiveTab.AGENTS ? View.VISIBLE : View.GONE);
  orchestraView.root.setVisibility(activeTab == ActiveTab.ORCHESTRA ? View.VISIBLE : View.GONE);
  settingsView.setVisibility(activeTab == ActiveTab.SETTINGS ? View.VISIBLE : View.GONE);

  updateTabStyles();
  renderHeaderAndBanners();
  renderAgentIsland();
  renderReceiptCard();
  renderSidebar();

  if (activeTab == ActiveTab.CHAT) renderChatTranscript();
  else if (activeTab == ActiveTab.AGENTS) agentsView.render(this, state, targets);
  else if (activeTab == ActiveTab.ORCHESTRA) orchestraView.render(this, state.optJSONObject("orchestra"));
  else if (activeTab == ActiveTab.SETTINGS) renderSettingsScreen();
 }

 private void updateTabStyles() {
  styleTab(tabChatBtn, activeTab == ActiveTab.CHAT, MotchiTheme.ACCENT_VIOLET);
  styleTab(tabAgentsBtn, activeTab == ActiveTab.AGENTS, MotchiTheme.ACCENT_EMERALD);
  styleTab(tabOrchestraBtn, activeTab == ActiveTab.ORCHESTRA, MotchiTheme.ACCENT_CYAN);
  styleTab(tabSettingsBtn, activeTab == ActiveTab.SETTINGS, MotchiTheme.ACCENT_COBALT);
 }

 private void styleTab(Button b, boolean selected, int accent) {
  b.setTextColor(selected ? MotchiTheme.TEXT_PRIMARY : MotchiTheme.TEXT_SECONDARY);
  b.setBackground(selected ? MotchiTheme.rounded(this, MotchiTheme.BG_PILL_ACTIVE, accent, 1f, 12f) : null);
 }

 private void renderSidebar() {
  sidebarChatsList.removeAllViews();
  sidebarStartsList.removeAllViews();
  int chatCount = 0, startCount = 0;
  for (JSONObject t : targets) {
   String id = t.optString("id");
   if (id.isEmpty()) continue;
   if (id.startsWith("new:")) {
    startCount++;
    sidebarStartsList.addView(sidebarRow(t.optString("client", "Agent") + " · " + t.optString("title", "Project"), null, activeTab == ActiveTab.CHAT && id.equals(selectedId), -1, () -> selectChat(id)));
   } else {
    chatCount++;
    sidebarChatsList.addView(sidebarRow(t.optString("agent", "Agent") + " · " + t.optString("title", "Chat"), null, activeTab == ActiveTab.CHAT && id.equals(selectedId), t.has("contextPercent") ? t.optInt("contextPercent", -1) : -1, () -> selectChat(id)));
   }
  }
  if (chatCount == 0) {
   TextView empty = MotchiTheme.text(this, "No active agent chats", 12f, MotchiTheme.TEXT_MUTED, false);
   empty.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4));
   sidebarChatsList.addView(empty);
  }
  if (startCount == 0) {
   TextView empty = MotchiTheme.text(this, "No project starts", 12f, MotchiTheme.TEXT_MUTED, false);
   empty.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4));
   sidebarStartsList.addView(empty);
  }

  int dotColor = statusColor();
  String footText = connState == ConnState.CONNECTED_DIRECT || connState == ConnState.CONNECTED_RELAY ? "Connected" : connState == ConnState.OFFLINE ? "Offline" : connState == ConnState.REVOKED ? "Revoked" : "Connecting";
  String routeTag = connState == ConnState.CONNECTED_RELAY ? "HTTPS Relay" : connState == ConnState.CONNECTED_DIRECT ? "Nearby TLS" : (connection != null && connection.hasRelay() ? "Relay" : "Nearby");
  sidebarStatusDot.setBackground(MotchiTheme.circle(this, dotColor, 0, 0));
  sidebarConnText.setText(footText);
  sidebarRouteTag.setText(routeTag);
 }

 private int statusColor() {
  if (connState == ConnState.CONNECTED_DIRECT) return MotchiTheme.ACCENT_EMERALD;
  if (connState == ConnState.CONNECTED_RELAY) return MotchiTheme.ACCENT_CYAN;
  if (connState == ConnState.CONNECTING || connState == ConnState.RECONNECTING) return MotchiTheme.ACCENT_YELLOW;
  if (connState == ConnState.OFFLINE || connState == ConnState.REVOKED) return MotchiTheme.ACCENT_RED;
  return MotchiTheme.TEXT_MUTED;
 }

 private View sidebarRow(String title, String badge, boolean selected, int contextPct, Runnable onClick) {
  LinearLayout row = new LinearLayout(this);
  row.setOrientation(LinearLayout.HORIZONTAL);
  row.setGravity(Gravity.CENTER_VERTICAL);
  row.setBackground(selected ? MotchiTheme.rounded(this, MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, 1f, 10f) : null);
  int hp = MotchiTheme.dp(this, 10), vp = MotchiTheme.dp(this, 9);
  row.setPadding(hp, vp, hp, vp);
  row.setMinimumHeight(MotchiTheme.dp(this, 42));
  row.setOnClickListener(v -> onClick.run());

  TextView lbl = MotchiTheme.text(this, title, 13f, selected ? MotchiTheme.TEXT_PRIMARY : MotchiTheme.TEXT_SECONDARY, selected);
  lbl.setSingleLine(true);
  lbl.setEllipsize(TextUtils.TruncateAt.END);
  row.addView(lbl, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  if (contextPct >= -1 && badge == null) {
   MotchiTheme.ContextRingView ring = new MotchiTheme.ContextRingView(this, contextPct);
   LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 16), MotchiTheme.dp(this, 16));
   rLp.leftMargin = MotchiTheme.dp(this, 6);
   row.addView(ring, rLp);
  }
  if (badge != null) {
   TextView b = MotchiTheme.mono(this, badge, 11f, MotchiTheme.ACCENT_VIOLET);
   b.setBackground(MotchiTheme.pill(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, 1f));
   b.setPadding(MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 2), MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 2));
   row.addView(b);
  }
  return row;
 }

 private void renderHeaderAndBanners() {
  headerStatusDot.setBackground(MotchiTheme.circle(this, statusColor(), 0, 0));
  if (activeTab == ActiveTab.SETTINGS) {
   headerTitle.setText("Settings");
   headerSub.setText(connection != null ? connection.modeLabel() : "Not paired");
  } else if (activeTab == ActiveTab.AGENTS) {
   headerTitle.setText("Agents & Projects");
   headerSub.setText(connDetail);
  } else if (activeTab == ActiveTab.ORCHESTRA) {
   headerTitle.setText("Orchestra");
   headerSub.setText(connDetail);
  } else {
   headerTitle.setText(targetDisplayName(findTarget(selectedId)));
   headerSub.setText(connDetail);
  }

  if (connection != null && activeTab != ActiveTab.WELCOME_PAIR && connState == ConnState.OFFLINE) {
   connBanner.setVisibility(View.VISIBLE);
   connBanner.setBackgroundColor(MotchiTheme.BANNER_ERR_BG);
   connBannerText.setText(connDetail);
   connBannerAction.setText("Retry");
   connBannerAction.setOnClickListener(v -> refresh(true));
  } else if (connection != null && activeTab != ActiveTab.WELCOME_PAIR && connState == ConnState.REVOKED) {
   connBanner.setVisibility(View.VISIBLE);
   connBanner.setBackgroundColor(MotchiTheme.BANNER_ERR_BG);
   connBannerText.setText(connDetail);
   connBannerAction.setText("Pair");
   connBannerAction.setOnClickListener(v -> { activeTab = ActiveTab.WELCOME_PAIR; renderAll(); });
  } else {
   connBanner.setVisibility(View.GONE);
  }
 }

 private void renderAgentIsland() {
  boolean showIsland = connection != null && !connection.scope.equals("status") && activeTab == ActiveTab.CHAT;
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
  // Hide clutter when normal working or done (transcript already shows live Thinking bubble & reply)
  if (operation.isEmpty() || "done".equals(operationState) || ("working".equals(operationState) && activeTab == ActiveTab.CHAT)) {
   receiptCard.setVisibility(View.GONE);
   return;
  }
  receiptCard.setVisibility(View.VISIBLE);
  receiptTitle.setText("Delivery · " + shortId(operation));
  String st = operationState.isEmpty() ? "uncertain" : operationState;
  receiptBadge.setText(st.toUpperCase(Locale.ROOT));
  if ("failed".equals(st) || "not-submitted".equals(st)) {
   receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_ERR_BG, MotchiTheme.BORDER_RED, 1f, 12f));
   receiptBadge.setTextColor(MotchiTheme.ACCENT_RED);
  } else if ("uncertain".equals(st)) {
   receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_WARN_BG, MotchiTheme.BORDER_YELLOW, 1f, 12f));
   receiptBadge.setTextColor(MotchiTheme.ACCENT_YELLOW);
  } else {
   receiptCard.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_INFO_BG, MotchiTheme.BORDER_VIOLET, 1f, 12f));
   receiptBadge.setTextColor(MotchiTheme.ACCENT_VIOLET);
  }
  receiptBody.setText(operationReceipt.isEmpty() ? "Waiting for confirmation…" : operationReceipt);
  receiptCheckBtn.setVisibility(View.VISIBLE);
  receiptDismissBtn.setEnabled(!"working".equals(st));
 }

 // ================= DEDUPLICATED TRANSCRIPT ENGINE =================

 private List<ChatEntry> buildMergedEntries() {
  List<ChatEntry> merged = new ArrayList<>();
  Set<String> seenOpUser = new HashSet<>();
  Set<String> seenOpAsst = new HashSet<>();
  Set<String> seenTextSig = new HashSet<>();
  DateFormat fmt = DateFormat.getTimeInstance(DateFormat.SHORT);

  // 1. Server shared General Chat turns (when selectedId is General) or /api/history
  if (selectedId.isEmpty()) {
   JSONArray gTurns = state.optJSONArray("generalTurns");
   if (gTurns != null) {
    for (int i = 0; i < gTurns.length(); i++) {
     JSONObject t = gTurns.optJSONObject(i);
     if (t == null) continue;
     String opId = t.optString("operationId", "");
     String q = t.optString("question", "").trim();
     String a = t.optString("answer", "").trim();
     long ms = Math.round(t.optDouble("created", 0) * 1000.0);
     String tm = ms > 0 ? fmt.format(new Date(ms)) : "";
     if (!q.isEmpty()) {
      String sig = "u|" + q;
      if (opId.isEmpty() || seenOpUser.add(opId)) {
       if (seenTextSig.add(sig + "|" + i)) {
        merged.add(new ChatEntry("srv-u-" + i, "You", q, tm, true, opId, ms));
       }
      }
     }
     if (!a.isEmpty()) {
      if (opId.isEmpty() || seenOpAsst.add(opId)) {
       merged.add(new ChatEntry("srv-a-" + i, "Motchi", a, tm, false, opId, ms));
      }
     }
    }
   }
  } else {
   List<JSONObject> hist = historyCache.get(selectedId);
   if (hist != null) {
    for (int i = 0; i < hist.size(); i++) {
     JSONObject m = hist.get(i);
     String role = m.optString("role", "assistant");
     boolean isUser = "user".equals(role);
     String text = m.optString("text", m.optString("content", "")).trim();
     if (!text.isEmpty()) {
      merged.add(new ChatEntry("h-" + i, m.optString("sender", isUser ? "You" : "Agent"), text, m.optString("time", ""), isUser, "", i));
     }
    }
   }
   JSONObject chat = findTarget(selectedId);
   if (chat != null) {
    JSONObject reply = chat.optJSONObject("reply");
    if (reply != null && !reply.optString("text", "").trim().isEmpty()) {
     String rTxt = reply.optString("text", "").trim();
     merged.add(new ChatEntry("live-reply", chat.optString("agent", "Agent"), rTxt, "Latest", false, "", System.currentTimeMillis()));
    }
   }
  }

  // 2. Reconcile local optimistic turns without duplicating server-synced entries
  List<ChatEntry> locals = localTurns.get(selectedId);
  if (locals != null) {
   for (ChatEntry e : locals) {
    if (!e.opId.isEmpty()) {
     if (e.fromUser && seenOpUser.contains(e.opId)) continue;
     if (!e.fromUser && seenOpAsst.contains(e.opId)) continue;
    }
    boolean dupText = false;
    for (ChatEntry ex : merged) {
     if (ex.fromUser == e.fromUser && ex.text.equals(e.text)) {
      dupText = true;
      break;
     }
    }
    if (!dupText) merged.add(e);
   }
  }
  return merged;
 }

 private void renderChatTranscript() {
  JSONObject chat = findTarget(selectedId);
  destinationChip.setText("To: " + targetDisplayName(chat));
  boolean workingHere = "working".equals(operationState) && selectedId.equals(operationSelection);

  List<ChatEntry> entries = buildMergedEntries();
  StringBuilder sig = new StringBuilder();
  sig.append(selectedId).append('|').append(entries.size()).append('|').append(workingHere);
  if (!entries.isEmpty()) sig.append('|').append(entries.get(entries.size() - 1).text);
  if (chat != null && chat.has("questions")) sig.append('|').append(chat.optJSONArray("questions"));
  String nextSig = sig.toString();
  if (nextSig.equals(lastTranscriptSig) && transcriptContainer.getChildCount() > 0) {
   renderAttachmentStrip();
   return;
  }
  lastTranscriptSig = nextSig;

  transcriptContainer.removeAllViews();
  lastReply = "";
  for (ChatEntry e : entries) {
   if (!e.fromUser) lastReply = e.text;
   transcriptContainer.addView(bubbleView(e.sender, e.text, e.meta, e.fromUser));
  }

  if (workingHere) {
   transcriptContainer.addView(thinkingBubbleView());
  }

  if (chat != null) {
   JSONArray qs = chat.optJSONArray("questions");
   if (qs != null) {
    for (int j = 0; j < qs.length(); j++) {
     JSONObject q = qs.optJSONObject(j);
     if (q != null) transcriptContainer.addView(questionCardView(q));
    }
   }
   if (chat.optBoolean("needsNativeApproval")) {
    LinearLayout appNote = MotchiTheme.card(this);
    appNote.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_WARN_BG, MotchiTheme.BORDER_YELLOW, 1f, 12f));
    appNote.addView(MotchiTheme.text(this, "Approval waiting on Mac", 13.5f, MotchiTheme.ACCENT_YELLOW, true));
    appNote.addView(MotchiTheme.text(this, "Approve this action directly on your Mac.", 12.5f, MotchiTheme.TEXT_SECONDARY, false));
    transcriptContainer.addView(appNote);
   }
  }

  if (transcriptContainer.getChildCount() == 0) {
   LinearLayout empty = MotchiTheme.cardElevated(this, MotchiTheme.BORDER_HAIRLINE);
   empty.addView(MotchiTheme.text(this, "Ready · Motchi Hub Mobile", 15f, MotchiTheme.TEXT_PRIMARY, true));
   TextView st = MotchiTheme.text(this, chat != null ? chat.optString("status", "Send a message to start.") : "Ask Motchi across your projects.", 13f, MotchiTheme.TEXT_SECONDARY, false);
   st.setPadding(0, MotchiTheme.dp(this, 6), 0, 0);
   empty.addView(st);
   transcriptContainer.addView(empty);
  }

  renderAttachmentStrip();
  transcriptScroll.post(() -> transcriptScroll.fullScroll(View.FOCUS_DOWN));
 }

 private View thinkingBubbleView() {
  LinearLayout wrapper = new LinearLayout(this);
  wrapper.setOrientation(LinearLayout.VERTICAL);
  wrapper.setGravity(Gravity.START);
  LinearLayout bubble = new LinearLayout(this);
  bubble.setOrientation(LinearLayout.HORIZONTAL);
  bubble.setGravity(Gravity.CENTER_VERTICAL);
  bubble.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_BUBBLE_AGENT, MotchiTheme.BORDER_VIOLET, 1f, 14f));
  int p = MotchiTheme.dp(this, 12);
  bubble.setPadding(p, MotchiTheme.dp(this, 10), p, MotchiTheme.dp(this, 10));
  TextView lbl = MotchiTheme.text(this, "Motchi", 11.5f, MotchiTheme.ACCENT_VIOLET, true);
  LinearLayout.LayoutParams lLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  lLp.rightMargin = MotchiTheme.dp(this, 10);
  bubble.addView(lbl, lLp);
  bubble.addView(new MotchiTheme.TypingPulseView(this), new LinearLayout.LayoutParams(MotchiTheme.dp(this, 40), MotchiTheme.dp(this, 16)));
  wrapper.addView(bubble);
  return wrapper;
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
  bubble.setBackground(MotchiTheme.rounded(this, fromUser ? MotchiTheme.BG_BUBBLE_USER : MotchiTheme.BG_BUBBLE_AGENT, fromUser ? MotchiTheme.BORDER_VIOLET : MotchiTheme.BORDER_HAIRLINE, 1f, 15f));
  int p = MotchiTheme.dp(this, 13);
  bubble.setPadding(p, MotchiTheme.dp(this, 9), p, MotchiTheme.dp(this, 10));

  String header = meta != null && !meta.isEmpty() ? (sender + " · " + meta) : sender;
  bubble.addView(MotchiTheme.text(this, header, 11f, fromUser ? MotchiTheme.ACCENT_VIOLET : MotchiTheme.ACCENT_CYAN, true));

  TextView t = MotchiTheme.text(this, body, 14f, MotchiTheme.TEXT_PRIMARY, false);
  t.setTextIsSelectable(true);
  t.setPadding(0, MotchiTheme.dp(this, 4), 0, 0);
  bubble.addView(t);

  wrapper.addView(bubble, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  return wrapper;
 }

 private View questionCardView(JSONObject q) {
  LinearLayout card = MotchiTheme.cardElevated(this, MotchiTheme.BORDER_VIOLET);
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
  Button replyBtn = MotchiTheme.actionButton(this, canReply ? "Send reply" : "Reply unavailable on phone", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, () -> sendDirect("answer", q.optString("id")));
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
   TextView name = MotchiTheme.text(this, item.name + " (" + Math.max(1, item.size / 1024) + " KB)", 12.5f, MotchiTheme.TEXT_PRIMARY, false);
   name.setSingleLine(true);
   name.setEllipsize(TextUtils.TruncateAt.END);
   row.addView(name, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
   row.addView(MotchiTheme.actionButton(this, "Remove", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.ACCENT_RED, () -> {
    drafts.attachmentsFor(currentDraftKey).remove(item);
    renderAttachmentStrip();
   }));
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
   dictationPartial.setText(partialPreview.isEmpty() ? "Speak clearly — tap Finish to edit, or Cancel to discard." : partialPreview);
  }
 }

 private void showComposerNotice(String msg) {
  if (msg == null || msg.isEmpty()) composerNotice.setVisibility(View.GONE);
  else { composerNotice.setText(msg); composerNotice.setVisibility(View.VISIBLE); }
 }

 // ================= SETTINGS =================

 private void renderSettingsScreen() {
  settingsContainer.removeAllViews();

  LinearLayout hostCard = MotchiTheme.card(this);
  hostCard.addView(MotchiTheme.text(this, "Host & relay connection", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  if (connection != null) {
   String info = "Mode: " + connection.modeLabel()
    + "\nActive route: " + (transport.lastRouteUsed().isEmpty() ? "Pending" : transport.lastRouteUsed())
    + "\nHost ID: " + connection.shortHostId()
    + "\nRemote Relay: " + (connection.hasRelay() ? connection.relay : "None (nearby Wi-Fi only)")
    + "\nAccess Scope: " + connection.scopeLabel()
    + "\nRelay /health: " + relayHealthText;
   TextView infoTv = MotchiTheme.mono(this, info, 12f, MotchiTheme.TEXT_SECONDARY);
   infoTv.setTextIsSelectable(true);
   infoTv.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
   hostCard.addView(infoTv);
   Button healthBtn = MotchiTheme.actionButton(this, "Check relay health (/health)", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_CYAN, this::runRelayHealthCheck);
   hostCard.addView(healthBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  }
  Button relayOverride = MotchiTheme.actionButton(this, "Change relay URL (advanced)", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, this::showRelayOverrideDialog);
  LinearLayout.LayoutParams roLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  roLp.topMargin = MotchiTheme.dp(this, 8);
  hostCard.addView(relayOverride, roLp);
  settingsContainer.addView(hostCard);

  LinearLayout voiceCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams vLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  vLp.topMargin = MotchiTheme.dp(this, 12);
  voiceCard.addView(MotchiTheme.text(this, "Voice & dictation", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView vInfo = MotchiTheme.text(this, VoiceDictationHelper.availabilitySummary(this), 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  vInfo.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
  voiceCard.addView(vInfo);
  Button readAloud = MotchiTheme.actionButton(this, "Read latest reply aloud (offline TTS)", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> {
   if (ttsReady && !lastReply.isEmpty()) tts.speak(lastReply, TextToSpeech.QUEUE_FLUSH, null, "motchi-reply");
   else Toast.makeText(this, "No reply or offline voice available yet.", Toast.LENGTH_SHORT).show();
  });
  voiceCard.addView(readAloud, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  settingsContainer.addView(voiceCard, vLp);

  LinearLayout appCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams aLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  aLp.topMargin = MotchiTheme.dp(this, 12);
  appCard.addView(MotchiTheme.text(this, "App & updates", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView aInfo = MotchiTheme.mono(this, "Package: " + getPackageName() + "\nVersion: " + currentVersionLabel(), 11.5f, MotchiTheme.TEXT_SECONDARY);
  aInfo.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
  appCard.addView(aInfo);
  Button checkUpdate = MotchiTheme.actionButton(this, "Check for update", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, this::openUpdateUrl);
  appCard.addView(checkUpdate, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  settingsContainer.addView(appCard, aLp);

  LinearLayout revokeCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams revLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  revLp.topMargin = MotchiTheme.dp(this, 12);
  revokeCard.addView(MotchiTheme.text(this, "Device access", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  Button pairNewBtn = MotchiTheme.actionButton(this, "Pair a different host", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> {
   activeTab = ActiveTab.WELCOME_PAIR;
   renderAll();
  });
  LinearLayout.LayoutParams pnLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  pnLp.topMargin = MotchiTheme.dp(this, 8);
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
  relayHealthText = "Checking…";
  renderSettingsScreen();
  io.execute(() -> {
   SecureTransport.HealthResult res = SecureTransport.checkRelayHealth(route.relay);
   handler.post(() -> { relayHealthText = res.detail; renderSettingsScreen(); });
  });
 }

 private void confirmRevokeDevice() {
  if (connection == null) return;
  new AlertDialog.Builder(this)
   .setTitle("Revoke this device?")
   .setMessage("Removes the saved Keystore pairing from this phone. Drafts stay preserved.")
   .setNegativeButton("Cancel", null)
   .setPositiveButton("Revoke", (d, w) -> {
    try {
     SecretStore.save(this, "connection", "");
     connection = null;
     state = new JSONObject();
     targets.clear();
     historyCache.clear();
     localTurns.clear();
     connState = ConnState.UNPAIRED;
     connDetail = "Not connected";
     activeTab = ActiveTab.WELCOME_PAIR;
     applyResponsiveLayout();
     renderAll();
    } catch (Exception e) {
     Toast.makeText(this, "Failed: " + e.getMessage(), Toast.LENGTH_LONG).show();
    }
   }).show();
 }

 private void openUpdateUrl() {
  if (updater != null) updater.startUpdate();
  else {
   try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(SecureTransport.UPDATE_APK_URL))); }
   catch (Exception error) { Toast.makeText(this, "Could not open update URL.", Toast.LENGTH_LONG).show(); }
  }
 }

 private void showRelayOverrideDialog() {
  EditText input = new EditText(this);
  input.setSingleLine(true);
  input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
  input.setText(resolveRelayUrl());
  new AlertDialog.Builder(this)
   .setTitle("Relay HTTPS URL")
   .setMessage("Pre-configured by default. Only override if you host your own relay.")
   .setView(input)
   .setNeutralButton("Reset default", (d, w) -> {
    getPreferences(0).edit().remove("lastRelayUrl").apply();
    renderSettingsScreen();
   })
   .setNegativeButton("Cancel", null)
   .setPositiveButton("Save", (d, w) -> {
    try {
     String norm = PairingLink.origin(input.getText().toString().trim(), true);
     getPreferences(0).edit().putString("lastRelayUrl", norm).apply();
     renderSettingsScreen();
    } catch (Exception e) {
     Toast.makeText(this, e.getMessage() != null ? e.getMessage() : "Invalid HTTPS URL.", Toast.LENGTH_LONG).show();
    }
   }).show();
 }

 private String currentVersionLabel() {
  try {
   android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
   long code = Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
   return pi.versionName + " (code " + code + ")";
  } catch (Exception e) {
   return "0.23.22-phone.12 (code 16)";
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
