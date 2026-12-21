package io.motchi.phone;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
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
import java.text.DateFormat;
import java.util.*;
import java.util.concurrent.*;

/**
 * Motchi Phone native Android client (0.23.22-phone.13).
 * Pure desktop-parity shell: full sidebar (New Chat, General Chat, Checklist, Orchestra,
 * Project Folders -> Group Chat, Recent Chats, pinned bottom Settings), long-press context menu,
 * top Available Agents strip, minimal composer (+, Skill, Context Ring %, Send), and all / slash actions.
 */
public class MainActivity extends Activity {
 private static final int REQ_PICK_PHOTOS = 201;
 private static final int REQ_PICK_FILES = 202;
 private static final int REQ_PICK_QR_IMAGE = 203;
 private static final int REQ_CAMERA_PERMISSION = 702;

 private enum ActiveView { WELCOME_PAIR, CHAT, CHECKLIST, ORCHESTRA, SETTINGS }
 private enum ConnState { UNPAIRED, CONNECTING, CONNECTED_DIRECT, CONNECTED_RELAY, RECONNECTING, OFFLINE, REVOKED }

 private static final class ChatEntry {
  final String key, sender, text, meta, opId;
  final boolean fromUser;
  ChatEntry(String key, String sender, String text, String meta, boolean fromUser, String opId) {
   this.key = key; this.sender = sender; this.text = text; this.meta = meta;
   this.fromUser = fromUser; this.opId = opId == null ? "" : opId;
  }
 }

 private final ExecutorService io = Executors.newSingleThreadExecutor();
 private final Handler handler = new Handler(Looper.getMainLooper());
 private final SecureTransport transport = new SecureTransport();
 private final AttachmentSpec.DraftLedger drafts = new AttachmentSpec.DraftLedger();
 private final List<JSONObject> agentChats = new ArrayList<>();
 private final Map<String, List<JSONObject>> threadTurnsCache = new HashMap<>();
 private final Map<String, Integer> threadContextPct = new HashMap<>();
 private final Map<String, List<ChatEntry>> localTurns = new HashMap<>();
 private final Set<String> settledOps = new HashSet<>();

 private volatile PairingLink connection;
 private PairingLink reviewedInvite;
 private JSONObject state = new JSONObject();
 private ActiveView activeView = ActiveView.WELCOME_PAIR;
 private ConnState connState = ConnState.UNPAIRED;
 private String connDetail = "Not connected";
 private String relayHealthText = "Not checked yet";

 // Active conversation routing
 // activeThreadId: "" for General Chat, "project-group:<pid>" for Project Folder Group Chat, or recent chat thread id.
 // activeAgentChatId: non-empty only when directly targeting an individual desktop agent session via the top Agents strip.
 private String activeThreadId = "";
 private String activeProjectId = "";
 private String activeThreadTitle = "General Chat";
 private String activeAgentChatId = "";
 private String activeAgentKey = "motchi";
 private String splitPartnerThreadId = "";
 private String splitPartnerTitle = "";

 private String operation = "", operationKind = "", operationKey = "", operationState = "", operationReceipt = "";
 private String lastReply = "", lastTranscriptSig = "";
 private boolean visible = false, polling = false, pairing = false, drawerOpen = false, isTablet = false, ttsReady = false;
 private boolean suppressDraftWatcher = false;
 private VoiceDictationHelper voice;
 private ApkUpdater updater;
 private TextToSpeech tts;

 // Shell views
 private FrameLayout rootFrame;
 private LinearLayout shellRow, sidebarPane, mainPane, topBar;
 private View drawerScrim, topDivider;

 // Sidebar views
 private TextView sidebarConnText, sidebarRouteTag;
 private View sidebarStatusDot;
 private LinearLayout sidebarPrimaryNav, sidebarFoldersList, sidebarRecentList;
 private Button sidebarSettingsBtn;

 // Top bar & Available Agents strip
 private Button drawerToggleBtn, refreshBtn;
 private TextView headerTitle, headerSub;
 private View headerStatusDot;
 private HorizontalScrollView agentStripScroll;
 private LinearLayout agentStripRow;
 private LinearLayout splitBanner;
 private TextView splitBannerText;

 // Banners
 private LinearLayout connBanner, receiptCard;
 private TextView connBannerText, receiptTitle, receiptBadge, receiptBody;
 private Button connBannerAction, receiptCheckBtn, receiptDismissBtn;

 // Content containers
 private FrameLayout contentHost;
 private LoginGateView loginGate;
 private LinearLayout chatView;
 private ChecklistView checklistView;
 private OrchestraGalleryView orchestraView;
 private ScrollView settingsView;
 private LinearLayout settingsContainer;

 // Composer views (clean: +, Skill, Context Ring %, Send — no To: chip, no Ask Motchi button)
 private ScrollView transcriptScroll;
 private LinearLayout transcriptContainer;
 private LinearLayout slashPopup, dictationStrip, attachmentStrip;
 private TextView dictationLabel, dictationTimer, dictationPartial, composerNotice;
 private EditText composerInput;
 private FrameLayout composerContextRingHost;
 private Button plusBtn, skillBtn, sendBtn;

 private float edgeTouchStartX = -1f;
 private final Runnable tick = new Runnable() {
  @Override public void run() {
   if (visible) {
    refresh(false);
    long interval = "working".equals(operationState) ? 1200L : (activeView == ActiveView.CHAT ? 3000L : 6000L);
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
    drafts.setText(activeDraftKey(), merged);
    persistDrafts();
    showComposerNotice("Dictation ready — edit or tap ↑ to send.");
   }
   @Override public void onInfo(String message) { showComposerNotice(message); }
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
  if (drawerOpen && !isTablet) { setDrawerOpen(false); return; }
  if (connection != null && activeView != ActiveView.CHAT) {
   activeView = connection.scope.equals("status") ? ActiveView.CHECKLIST : ActiveView.CHAT;
   renderAll();
   return;
  }
  super.onBackPressed();
 }

 private String activeDraftKey() {
  if (!activeAgentChatId.isEmpty()) return "agent:" + activeAgentChatId;
  return activeThreadId;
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
   if (isTablet || connection == null || activeView == ActiveView.WELCOME_PAIR) return false;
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

  boolean hideSidebar = (activeView == ActiveView.WELCOME_PAIR && connection == null);
  if (isTablet && !hideSidebar) {
   drawerOpen = false;
   drawerScrim.setVisibility(View.GONE);
   sidebarPane.setVisibility(View.VISIBLE);
   shellRow.addView(sidebarPane, new LinearLayout.LayoutParams(MotchiTheme.dp(this, 264), ViewGroup.LayoutParams.MATCH_PARENT));
   shellRow.addView(mainPane, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
   drawerToggleBtn.setVisibility(View.GONE);
  } else {
   shellRow.addView(mainPane, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
   FrameLayout.LayoutParams dlp = new FrameLayout.LayoutParams(MotchiTheme.dp(this, 294), ViewGroup.LayoutParams.MATCH_PARENT);
   dlp.gravity = Gravity.START;
   rootFrame.addView(sidebarPane, dlp);
   drawerToggleBtn.setVisibility(View.VISIBLE);
   setDrawerOpen(false);
  }
 }

 private void setDrawerOpen(boolean open) {
  if (isTablet) return;
  drawerOpen = open;
  drawerScrim.setVisibility(open ? View.VISIBLE : View.GONE);
  sidebarPane.setVisibility(open ? View.VISIBLE : View.GONE);
 }

 // ================= DESKTOP-PARITY SIDEBAR =================

 private LinearLayout buildSidebar() {
  LinearLayout bar = new LinearLayout(this);
  bar.setOrientation(LinearLayout.VERTICAL);
  bar.setBackgroundColor(MotchiTheme.BG_ELEV);
  bar.setElevation(MotchiTheme.dp(this, 10));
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
  top.addView(MotchiTheme.text(this, "Motchi Hub", 15.5f, MotchiTheme.TEXT_PRIMARY, true), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  Button closeDrawer = MotchiTheme.actionButton(this, "✕", 0x00000000, 0, MotchiTheme.TEXT_SECONDARY, () -> setDrawerOpen(false));
  closeDrawer.setContentDescription("Close sidebar");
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

  // 1. Primary Nav: New Chat, General Chat, Checklist, Orchestra
  sidebarPrimaryNav = new LinearLayout(this);
  sidebarPrimaryNav.setOrientation(LinearLayout.VERTICAL);
  content.addView(sidebarPrimaryNav);

  // 2. Project Folders (click -> Group Chat, long-press -> Context Menu)
  TextView pfHead = MotchiTheme.text(this, "PROJECT FOLDERS", 10.5f, MotchiTheme.TEXT_FAINT, true);
  pfHead.setPadding(MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 14), 0, MotchiTheme.dp(this, 6));
  content.addView(pfHead);
  sidebarFoldersList = new LinearLayout(this);
  sidebarFoldersList.setOrientation(LinearLayout.VERTICAL);
  content.addView(sidebarFoldersList);

  // 3. Recent Chats (click -> open chat, long-press -> Context Menu)
  TextView rcHead = MotchiTheme.text(this, "RECENT CHATS", 10.5f, MotchiTheme.TEXT_FAINT, true);
  rcHead.setPadding(MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 14), 0, MotchiTheme.dp(this, 6));
  content.addView(rcHead);
  sidebarRecentList = new LinearLayout(this);
  sidebarRecentList.setOrientation(LinearLayout.VERTICAL);
  content.addView(sidebarRecentList);

  scroll.addView(content);
  bar.addView(scroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

  // Permanent Bottom Footer: Connection Status + Settings button
  bar.addView(MotchiTheme.divider(this));
  LinearLayout foot = new LinearLayout(this);
  foot.setOrientation(LinearLayout.HORIZONTAL);
  foot.setGravity(Gravity.CENTER_VERTICAL);
  foot.setPadding(MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 6));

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

  sidebarSettingsBtn = MotchiTheme.actionButton(this, "⚙  Settings", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> {
   activeView = ActiveView.SETTINGS;
   setDrawerOpen(false);
   renderAll();
  });
  sidebarSettingsBtn.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
  bar.addView(sidebarSettingsBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

  return bar;
 }

 // ================= MAIN WORKSPACE (NO BOTTOM TAB BAR) =================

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
  drawerToggleBtn.setContentDescription("Open sidebar");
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
  headerTitle = MotchiTheme.text(this, "General Chat", 15.5f, MotchiTheme.TEXT_PRIMARY, true);
  headerTitle.setSingleLine(true);
  headerTitle.setEllipsize(TextUtils.TruncateAt.END);
  tLine.addView(headerTitle);

  headerSub = MotchiTheme.text(this, "Motchi Hub", 11.5f, MotchiTheme.TEXT_SECONDARY, false);
  headerSub.setSingleLine(true);
  headerSub.setEllipsize(TextUtils.TruncateAt.END);
  titleStack.addView(tLine);
  titleStack.addView(headerSub);
  navRow.addView(titleStack, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  refreshBtn = MotchiTheme.actionButton(this, "↻", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, () -> refresh(true));
  refreshBtn.setContentDescription("Refresh");
  refreshBtn.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6));
  navRow.addView(refreshBtn);
  topBar.addView(navRow);

  // Top Available Agents Strip (shows all available agents, switches to that agent's chat)
  agentStripScroll = new HorizontalScrollView(this);
  agentStripScroll.setHorizontalScrollBarEnabled(false);
  agentStripRow = new LinearLayout(this);
  agentStripRow.setOrientation(LinearLayout.HORIZONTAL);
  agentStripRow.setGravity(Gravity.CENTER_VERTICAL);
  agentStripRow.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 2));
  agentStripScroll.addView(agentStripRow);
  topBar.addView(agentStripScroll);

  pane.addView(topBar);
  topDivider = MotchiTheme.divider(this);
  pane.addView(topDivider);

  // Split quick-toggle bar (shown when user invoked Split >)
  splitBanner = new LinearLayout(this);
  splitBanner.setOrientation(LinearLayout.HORIZONTAL);
  splitBanner.setGravity(Gravity.CENTER_VERTICAL);
  splitBanner.setBackgroundColor(MotchiTheme.BG_PILL_ACTIVE);
  splitBanner.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6));
  splitBanner.setVisibility(View.GONE);
  splitBannerText = MotchiTheme.text(this, "", 12f, MotchiTheme.ACCENT_VIOLET, true);
  splitBanner.addView(splitBannerText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  Button swapBtn = MotchiTheme.actionButton(this, "Swap", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, this::swapSplitThread);
  Button closeSplitBtn = MotchiTheme.actionButton(this, "✕", 0x00000000, 0, MotchiTheme.TEXT_MUTED, () -> {
   splitPartnerThreadId = ""; splitPartnerTitle = ""; renderSplitBanner();
  });
  splitBanner.addView(swapBtn);
  splitBanner.addView(closeSplitBtn);
  pane.addView(splitBanner);

  // Connection Banner
  connBanner = new LinearLayout(this);
  connBanner.setOrientation(LinearLayout.HORIZONTAL);
  connBanner.setGravity(Gravity.CENTER_VERTICAL);
  connBanner.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 8));
  connBanner.setVisibility(View.GONE);
  connBannerText = MotchiTheme.text(this, "", 12.5f, MotchiTheme.TEXT_PRIMARY, false);
  connBanner.addView(connBannerText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  connBannerAction = MotchiTheme.actionButton(this, "Retry", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> refresh(true));
  connBanner.addView(connBannerAction);
  pane.addView(connBanner);

  // Receipt Banner (errors / uncertain only)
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
  receiptTitle = MotchiTheme.text(this, "Delivery", 13f, MotchiTheme.TEXT_PRIMARY, true);
  rHead.addView(receiptTitle, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  receiptBadge = MotchiTheme.mono(this, "", 10.5f, MotchiTheme.ACCENT_VIOLET);
  rHead.addView(receiptBadge);
  receiptCard.addView(rHead);

  receiptBody = MotchiTheme.text(this, "", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  receiptBody.setPadding(0, MotchiTheme.dp(this, 6), 0, MotchiTheme.dp(this, 8));
  receiptCard.addView(receiptBody);

  LinearLayout rActions = new LinearLayout(this);
  rActions.setOrientation(LinearLayout.HORIZONTAL);
  receiptCheckBtn = MotchiTheme.actionButton(this, "Check receipt", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_VIOLET, MotchiTheme.ACCENT_VIOLET, this::checkPendingReceiptOnly);
  receiptDismissBtn = MotchiTheme.actionButton(this, "Dismiss", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, () -> {
   clearPendingOperation(); renderReceiptCard();
  });
  LinearLayout.LayoutParams rdLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  rdLp.leftMargin = MotchiTheme.dp(this, 8);
  rActions.addView(receiptCheckBtn);
  rActions.addView(receiptDismissBtn, rdLp);
  receiptCard.addView(rActions);
  pane.addView(receiptCard, rcLp);

  // Main content host
  contentHost = new FrameLayout(this);
  loginGate = new LoginGateView(this, currentVersionLabel(), new LoginGateView.Listener() {
   @Override public void onRedeemCode(String code) { redeemPairingCode(code); }
   @Override public void onScanQr() { launchLiveQrScanner(); }
   @Override public void onPickQrPhoto() {
    Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
    startActivityForResult(i, REQ_PICK_QR_IMAGE);
   }
   @Override public void onApprovePair() { confirmAndPair(); }
   @Override public void onChangeServer(String url) { updateRelayServer(url); }
   @Override public void onCheckUpdate() { openUpdateUrl(); }
  });
  loginGate.setServer(resolveRelayUrl());
  chatView = buildChatView();
  checklistView = new ChecklistView(this, new ChecklistView.Listener() {
   @Override public void onOpenProjectGroup(String projectId, String projectName, String groupThreadId) {
    openProjectGroupChat(projectId, projectName, groupThreadId);
   }
   @Override public void onRefresh() { refresh(true); }
  });
  orchestraView = new OrchestraGalleryView(this);
  settingsView = buildSettingsView();

  contentHost.addView(loginGate.root);
  contentHost.addView(chatView);
  contentHost.addView(checklistView.root);
  contentHost.addView(orchestraView.root);
  contentHost.addView(settingsView);
  pane.addView(contentHost, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

  return pane;
 }

 // ================= MINIMAL COMPOSER PILL (+, SKILL, CONTEXT RING %, SEND) =================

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

  // Inline / slash autocomplete popup right above the composer pill
  slashPopup = new LinearLayout(this);
  slashPopup.setOrientation(LinearLayout.VERTICAL);
  slashPopup.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_CARD_ELEV, MotchiTheme.BORDER_SOFT, 1f, 14f));
  int sp = MotchiTheme.dp(this, 8);
  slashPopup.setPadding(sp, sp, sp, sp);
  slashPopup.setVisibility(View.GONE);
  LinearLayout.LayoutParams spLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  spLp.setMargins(MotchiTheme.dp(this, 12), 0, MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 6));
  wrap.addView(slashPopup, spLp);

  // Floating Minimal Composer Pill (NO To: label, NO Ask Motchi button)
  LinearLayout composerOuter = new LinearLayout(this);
  composerOuter.setOrientation(LinearLayout.VERTICAL);
  composerOuter.setBackgroundColor(MotchiTheme.BG_CANVAS);
  composerOuter.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 10));

  LinearLayout composerPill = new LinearLayout(this);
  composerPill.setOrientation(LinearLayout.VERTICAL);
  composerPill.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, 1f, 22f));
  int cp = MotchiTheme.dp(this, 10);
  composerPill.setPadding(cp, MotchiTheme.dp(this, 8), cp, MotchiTheme.dp(this, 8));

  // Voice dictation strip (shown only when recording)
  dictationStrip = new LinearLayout(this);
  dictationStrip.setOrientation(LinearLayout.VERTICAL);
  dictationStrip.setBackground(MotchiTheme.rounded(this, MotchiTheme.BANNER_ERR_BG, MotchiTheme.BORDER_RED, 1f, 12f));
  dictationStrip.setPadding(MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8));
  dictationStrip.setVisibility(View.GONE);
  LinearLayout dRow = new LinearLayout(this);
  dRow.setOrientation(LinearLayout.HORIZONTAL);
  dRow.setGravity(Gravity.CENTER_VERTICAL);
  dictationLabel = MotchiTheme.text(this, "● Listening…", 12.5f, MotchiTheme.ACCENT_RED, true);
  dRow.addView(dictationLabel, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  dictationTimer = MotchiTheme.mono(this, "0:00", 12f, MotchiTheme.TEXT_SECONDARY);
  dRow.addView(dictationTimer);
  dictationStrip.addView(dRow);
  dictationPartial = MotchiTheme.text(this, "", 12.5f, MotchiTheme.TEXT_PRIMARY, false);
  dictationPartial.setPadding(0, MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 6));
  dictationStrip.addView(dictationPartial);
  LinearLayout dBtns = new LinearLayout(this);
  dBtns.setOrientation(LinearLayout.HORIZONTAL);
  dBtns.addView(MotchiTheme.actionButton(this, "Finish", MotchiTheme.ACCENT_EMERALD, 0, 0xFF090A0D, () -> voice.finish()), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  Button cancelRec = MotchiTheme.actionButton(this, "Cancel", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> voice.cancel());
  LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  cLp.leftMargin = MotchiTheme.dp(this, 8);
  dBtns.addView(cancelRec, cLp);
  dictationStrip.addView(dBtns);
  composerPill.addView(dictationStrip);

  attachmentStrip = new LinearLayout(this);
  attachmentStrip.setOrientation(LinearLayout.VERTICAL);
  attachmentStrip.setVisibility(View.GONE);
  composerPill.addView(attachmentStrip);

  composerInput = new EditText(this);
  composerInput.setHint("Message or type / for actions…");
  composerInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  composerInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  composerInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
  composerInput.setMinLines(1);
  composerInput.setMaxLines(5);
  composerInput.setGravity(Gravity.TOP | Gravity.START);
  composerInput.setBackground(null);
  composerInput.setPadding(MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 4), MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 6));
  composerInput.setContentDescription("Message input");
  composerInput.addTextChangedListener(new TextWatcher() {
   @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
   @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
   @Override public void afterTextChanged(Editable s) {
    if (!suppressDraftWatcher) {
     String txt = s.toString();
     drafts.setText(activeDraftKey(), txt);
     updateSlashAutocomplete(txt);
    }
   }
  });
  composerPill.addView(composerInput);

  composerNotice = MotchiTheme.text(this, "", 11.5f, MotchiTheme.ACCENT_YELLOW, false);
  composerNotice.setPadding(MotchiTheme.dp(this, 6), 0, MotchiTheme.dp(this, 6), MotchiTheme.dp(this, 4));
  composerNotice.setVisibility(View.GONE);
  composerPill.addView(composerNotice);

  // Clean Icon Action Row: +, Skill (✦), [spacer], Context Ring (%), Send (↑)
  LinearLayout iconRow = new LinearLayout(this);
  iconRow.setOrientation(LinearLayout.HORIZONTAL);
  iconRow.setGravity(Gravity.CENTER_VERTICAL);
  iconRow.setPadding(MotchiTheme.dp(this, 2), MotchiTheme.dp(this, 2), MotchiTheme.dp(this, 2), 0);

  plusBtn = iconCircleBtn("+", MotchiTheme.BG_PILL, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_PRIMARY, this::openPlusMenu);
  plusBtn.setContentDescription("Attach photo, file, or voice dictation");
  iconRow.addView(plusBtn);

  skillBtn = iconCircleBtn("✦", MotchiTheme.BG_PILL, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.ACCENT_VIOLET, this::openSkillsAndSlashSheet);
  skillBtn.setContentDescription("Skills and slash commands");
  LinearLayout.LayoutParams skLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 40), MotchiTheme.dp(this, 40));
  skLp.leftMargin = MotchiTheme.dp(this, 8);
  iconRow.addView(skillBtn, skLp);

  iconRow.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));

  // Working Context Ring with small percentage centered inside
  composerContextRingHost = new FrameLayout(this);
  composerContextRingHost.setContentDescription("Context window usage");
  composerContextRingHost.setOnClickListener(v -> showContextRingDetails());
  LinearLayout.LayoutParams crLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 34), MotchiTheme.dp(this, 34));
  crLp.rightMargin = MotchiTheme.dp(this, 10);
  iconRow.addView(composerContextRingHost, crLp);

  sendBtn = iconCircleBtn("↑", MotchiTheme.ACCENT_VIOLET, 0, 0xFF090A0D, () -> sendDirect(null));
  sendBtn.setContentDescription("Send message");
  iconRow.addView(sendBtn);

  composerPill.addView(iconRow);
  composerOuter.addView(composerPill);
  wrap.addView(composerOuter);
  return wrap;
 }

 private Button iconCircleBtn(String glyph, int fill, int stroke, int textColor, Runnable onClick) {
  Button b = new Button(this);
  b.setText(glyph);
  b.setAllCaps(false);
  b.setTextColor(textColor);
  b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f);
  b.setBackground(MotchiTheme.circle(this, fill, stroke, stroke == 0 ? 0f : 1f));
  b.setPadding(0, 0, 0, 0);
  b.setGravity(Gravity.CENTER);
  int sz = MotchiTheme.dp(this, 40);
  b.setLayoutParams(new LinearLayout.LayoutParams(sz, sz));
  b.setMinWidth(sz); b.setMinimumWidth(sz);
  b.setMinHeight(sz); b.setMinimumHeight(sz);
  b.setOnClickListener(v -> onClick.run());
  return b;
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

 // ================= SLASH ACTIONS & SKILLS PICKER =================

 private void updateSlashAutocomplete(String text) {
  if (text == null || !text.startsWith("/") || text.contains(" ")) {
   slashPopup.setVisibility(View.GONE);
   return;
  }
  String prefix = text.trim().toLowerCase(Locale.ROOT);
  slashPopup.removeAllViews();
  JSONArray actions = state.optJSONArray("slashActions");
  int shown = 0;
  if (actions != null) {
   for (int i = 0; i < actions.length(); i++) {
    JSONObject a = actions.optJSONObject(i);
    if (a == null) continue;
    String cmd = a.optString("cmd", "");
    if (!cmd.toLowerCase(Locale.ROOT).startsWith(prefix)) continue;
    slashPopup.addView(slashRow(cmd, a.optString("desc", ""), () -> applySlashCommand(cmd)));
    shown++;
   }
  }
  if (shown == 0) {
   String[][] defaults = {
    {"/btw", "Quick side question"}, {"/compact", "Compress chat context"},
    {"/plan", "Step-by-step plan"}, {"/grill-me", "Align via interview questions"},
    {"/goal", "Run thoroughly until verified"}, {"/teamwork", "Coordinate multiple agents"},
    {"/learn", "Save workflow as a skill"}, {"/boost", "Deep thinking & verification"}
   };
   for (String[] d : defaults) {
    if (!d[0].startsWith(prefix)) continue;
    slashPopup.addView(slashRow(d[0], d[1], () -> applySlashCommand(d[0])));
    shown++;
   }
  }
  slashPopup.setVisibility(shown > 0 ? View.VISIBLE : View.GONE);
 }

 private View slashRow(String cmd, String desc, Runnable onClick) {
  LinearLayout row = new LinearLayout(this);
  row.setOrientation(LinearLayout.HORIZONTAL);
  row.setGravity(Gravity.CENTER_VERTICAL);
  row.setPadding(MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 10), MotchiTheme.dp(this, 8));
  row.setOnClickListener(v -> onClick.run());
  TextView c = MotchiTheme.mono(this, cmd, 13f, MotchiTheme.ACCENT_VIOLET);
  LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 92), ViewGroup.LayoutParams.WRAP_CONTENT);
  row.addView(c, cLp);
  TextView d = MotchiTheme.text(this, desc, 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  d.setSingleLine(true);
  d.setEllipsize(TextUtils.TruncateAt.END);
  row.addView(d, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  return row;
 }

 private void applySlashCommand(String cmd) {
  slashPopup.setVisibility(View.GONE);
  if ("/compact".equals(cmd)) {
   suppressDraftWatcher = true;
   composerInput.setText("/compact");
   suppressDraftWatcher = false;
   sendDirect(null);
   return;
  }
  String next = cmd + " ";
  suppressDraftWatcher = true;
  composerInput.setText(next);
  composerInput.setSelection(next.length());
  suppressDraftWatcher = false;
 }

 private void openPlusMenu() {
  if (pairing || connection == null) { showComposerNotice("Connect to your Mac first."); return; }
  new AlertDialog.Builder(this)
   .setTitle("Add to message")
   .setItems(new String[]{"Photos", "Files (PDF, txt, md, json, code)", voice.isRecording() ? "Finish voice dictation" : "Voice dictation (on-device)"}, (d, which) -> {
    if (which == 2) {
     voice.startOrFinish();
    } else {
     Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
      .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
      .setType(which == 0 ? "image/*" : "*/*");
     if (which == 1) i.putExtra(Intent.EXTRA_MIME_TYPES, AttachmentSpec.PICKER_MIMES);
     startActivityForResult(i, which == 0 ? REQ_PICK_PHOTOS : REQ_PICK_FILES);
    }
   }).show();
 }

 private void openSkillsAndSlashSheet() {
  List<String> labels = new ArrayList<>();
  List<Runnable> actions = new ArrayList<>();

  JSONArray slashes = state.optJSONArray("slashActions");
  if (slashes != null && slashes.length() > 0) {
   for (int i = 0; i < slashes.length(); i++) {
    JSONObject s = slashes.optJSONObject(i);
    if (s == null) continue;
    String cmd = s.optString("cmd");
    labels.add(cmd + "  —  " + s.optString("desc"));
    actions.add(() -> applySlashCommand(cmd));
   }
  } else {
   for (String cmd : new String[]{"/btw", "/compact", "/plan", "/grill-me", "/goal", "/teamwork", "/learn", "/boost"}) {
    labels.add(cmd);
    actions.add(() -> applySlashCommand(cmd));
   }
  }

  JSONArray skills = state.optJSONArray("skills");
  if (skills != null) {
   for (int i = 0; i < skills.length(); i++) {
    JSONObject sk = skills.optJSONObject(i);
    if (sk == null) continue;
    String name = sk.optString("name");
    labels.add("✦ $" + name);
    actions.add(() -> {
     String cur = composerInput.getText().toString();
     String merged = (cur.trim().isEmpty() ? "" : cur.trim() + " ") + "Use $" + name + " ";
     suppressDraftWatcher = true;
     composerInput.setText(merged);
     composerInput.setSelection(merged.length());
     suppressDraftWatcher = false;
    });
   }
  }

  new AlertDialog.Builder(this)
   .setTitle("Slash Actions & Skills")
   .setItems(labels.toArray(new String[0]), (d, which) -> actions.get(which).run())
   .setNegativeButton("Close", null)
   .show();
 }

 private void showContextRingDetails() {
  int pct = currentActiveContextPct();
  new AlertDialog.Builder(this)
   .setTitle("Context window · " + (pct < 0 ? "Unknown" : (pct + "%")))
   .setMessage("Tracks o200k token usage for this thread (green ≤30%, yellow ≤60%, red >60%). Run /compact to compress older turns into a concise memory memo.")
   .setNegativeButton("Close", null)
   .setPositiveButton("Run /compact", (d, w) -> applySlashCommand("/compact"))
   .show();
 }

 // ================= PERSISTENCE =================

 private void restorePersistedState() {
  try {
   String saved = SecretStore.read(this, "connection");
   if (!saved.isEmpty()) {
    connection = PairingLink.restore(saved);
    connState = ConnState.CONNECTING;
    connDetail = connection.modeLabel();
    activeView = connection.scope.equals("status") ? ActiveView.CHECKLIST : ActiveView.CHAT;
   } else {
    activeView = ActiveView.WELCOME_PAIR;
   }
  } catch (Exception e) {
   connection = null;
   activeView = ActiveView.WELCOME_PAIR;
  }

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
  operationKey = prefs.getString("operationKey", "");
  operationState = prefs.getString("operationState", "");
  operationReceipt = prefs.getString("operationReceipt", "");
  activeThreadId = prefs.getString("activeThreadId", "");
  activeThreadTitle = prefs.getString("activeThreadTitle", activeThreadId.isEmpty() ? "General Chat" : "Chat");
  activeProjectId = prefs.getString("activeProjectId", "");

  suppressDraftWatcher = true;
  composerInput.setText(drafts.textFor(activeDraftKey()));
  suppressDraftWatcher = false;
 }

 private void persistDrafts() {
  try {
   drafts.setText(activeDraftKey(), composerInput.getText().toString());
   JSONObject all = new JSONObject();
   all.put("", drafts.textFor(""));
   if (!activeDraftKey().isEmpty()) all.put(activeDraftKey(), drafts.textFor(activeDraftKey()));
   SecretStore.save(this, "drafts_json", all.toString());
  } catch (Exception ignored) {}
 }

 private void savePendingOperation(String id, String kind, String key, String st, String text) {
  operation = id; operationKind = kind; operationKey = key; operationState = st; operationReceipt = text;
  getPreferences(0).edit()
   .putString("operation", id).putString("operationKind", kind)
   .putString("operationKey", key).putString("operationState", st)
   .putString("operationReceipt", text).apply();
 }

 private void clearPendingOperation() {
  operation = ""; operationKind = ""; operationKey = ""; operationState = ""; operationReceipt = "";
  getPreferences(0).edit().remove("operation").remove("operationKind").remove("operationKey").remove("operationState").remove("operationReceipt").apply();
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
  previewInviteRaw(intent.getData().toString(), "Pairing invite received. Tap Approve & Connect.");
 }

 private String extractRelayOrigin(String raw) throws Exception {
  String candidate = raw == null ? "" : raw.trim();
  if (candidate.startsWith("motchi://connect")) {
   Uri u = Uri.parse(candidate);
   candidate = u.getQueryParameter("relay");
   candidate = candidate == null ? "" : candidate.trim();
  }
  java.net.URI uri = new java.net.URI(candidate);
  if (!"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getRawUserInfo() != null) {
   throw new IOException("Relay URL must be a valid HTTPS origin.");
  }
  return PairingLink.origin("https://" + uri.getRawAuthority(), true);
 }

 private void updateRelayServer(String rawUrl) {
  try {
   String origin = extractRelayOrigin(rawUrl);
   getPreferences(0).edit().putString("lastRelayUrl", origin).apply();
   loginGate.setServer(origin);
   loginGate.showFeedback("Relay server updated. Enter the 6-digit PIN from your desktop.", false);
  } catch (Exception e) {
   loginGate.showFeedback(e.getMessage() != null ? e.getMessage() : "Enter a valid HTTPS relay server URL.", true);
  }
 }

 private void handleScannedQr(String raw) {
  String text = raw == null ? "" : raw.trim();
  if (text.isEmpty()) {
   loginGate.showFeedback("No QR code found. Try Scan QR code or enter the 6-digit PIN.", true);
   return;
  }
  if (text.startsWith("https://") || text.startsWith("http://") || text.startsWith("motchi://connect")) {
   try {
    String origin = extractRelayOrigin(text);
    getPreferences(0).edit().putString("lastRelayUrl", origin).apply();
    reviewedInvite = null;
    loginGate.hidePreview();
    loginGate.setServer(origin);
    activeView = ActiveView.WELCOME_PAIR;
    loginGate.showFeedback("Server confirmed. Enter the 6-digit PIN from your desktop to sign in.", false);
    loginGate.pairCodeInput.requestFocus();
    renderAll();
    return;
   } catch (Exception e) {
    loginGate.showFeedback(e.getMessage() != null ? e.getMessage() : "Invalid relay server QR.", true);
    return;
   }
  }
  previewInviteRaw(text, "QR verified — tap Approve & Connect.");
 }

 private void previewInviteRaw(String raw, String okMessage) {
  try {
   reviewedInvite = PairingLink.parse(raw);
   if (reviewedInvite.hasRelay()) {
    getPreferences(0).edit().putString("lastRelayUrl", reviewedInvite.relay).apply();
    loginGate.setServer(reviewedInvite.relay);
   }
   activeView = ActiveView.WELCOME_PAIR;
   loginGate.showPreview(reviewedInvite);
   loginGate.showFeedback(okMessage, false);
   renderAll();
  } catch (Exception error) {
   reviewedInvite = null;
   loginGate.hidePreview();
   activeView = ActiveView.WELCOME_PAIR;
   loginGate.showFeedback(error.getMessage() != null ? error.getMessage() : "Invalid pairing QR or PIN.", true);
   renderAll();
  }
 }

 private void redeemPairingCode(String rawInput) {
  if (pairing) return;
  String relayUrl = resolveRelayUrl();
  String rawCode = rawInput == null ? "" : rawInput.trim().replaceAll("[\\s-]+", "");
  if (!rawCode.matches("\\d{6}|\\d{9}")) {
   loginGate.showFeedback("Enter the 6-digit PIN shown on your desktop.", true);
   return;
  }
  loginGate.pairCodeBtn.setEnabled(false);
  loginGate.showFeedback("Verifying 6-digit PIN…", false);
  io.execute(() -> {
   try {
    PairingLink invite = SecureTransport.redeemPairingCode(relayUrl, rawCode);
    handler.post(() -> {
     loginGate.pairCodeBtn.setEnabled(true);
     reviewedInvite = invite;
     loginGate.pairCodeInput.setText("");
     confirmAndPair();
    });
   } catch (Exception e) {
    handler.post(() -> {
     loginGate.pairCodeBtn.setEnabled(true);
     loginGate.showFeedback(e.getMessage() != null ? e.getMessage() : "Could not verify PIN.", true);
    });
   }
  });
 }

 private void confirmAndPair() {
  if (pairing || reviewedInvite == null) return;
  final PairingLink invitation = reviewedInvite;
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
     loginGate.hidePreview();
     loginGate.clearFeedback();
     connState = "relay".equals(transport.lastRouteUsed()) ? ConnState.CONNECTED_RELAY : ConnState.CONNECTED_DIRECT;
     connDetail = "Connected";
     activeView = paired.scope.equals("status") ? ActiveView.CHECKLIST : ActiveView.CHAT;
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
   com.google.zxing.integration.android.IntentIntegrator integrator = new com.google.zxing.integration.android.IntentIntegrator(this);
   integrator.setCaptureActivity(QrScanActivity.class);
   integrator.setCameraId(0);
   integrator.setDesiredBarcodeFormats(com.google.zxing.integration.android.IntentIntegrator.QR_CODE);
   integrator.setPrompt("Point at the Motchi pairing QR code");
   integrator.setBeepEnabled(false);
   integrator.setOrientationLocked(true);
   integrator.setBarcodeImageEnabled(false);
   integrator.initiateScan();
  } catch (Exception e) {
   loginGate.showFeedback("Could not start QR scanner. Use QR photo or 9-digit code.", true);
  }
 }

 private void decodeQrUri(Uri uri) {
  loginGate.showFeedback("Reading QR code…", false);
  io.execute(() -> {
   String decoded = null;
   try {
    byte[] bytes = readUriBytes(uri, 12_000_000);
    BitmapFactory.Options bounds = new BitmapFactory.Options();
    bounds.inJustDecodeBounds = true;
    BitmapFactory.decodeByteArray(bytes, 0, bytes.length, bounds);
    int sample = 1, maxDim = Math.max(bounds.outWidth, bounds.outHeight);
    while (maxDim / sample > 1600) sample *= 2;
    BitmapFactory.Options opts = new BitmapFactory.Options();
    opts.inSampleSize = sample;
    Bitmap bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.length, opts);
    if (bmp != null) { decoded = decodeQrBitmap(bmp); bmp.recycle(); }
   } catch (Exception ignored) {}
   final String result = decoded;
   handler.post(() -> {
    if (result == null || result.trim().isEmpty()) {
     loginGate.showFeedback("No QR code found. Try Scan QR code or the 6-digit PIN.", true);
    } else {
     handleScannedQr(result.trim());
    }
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
   try { return reader.decodeWithState(new com.google.zxing.BinaryBitmap(new com.google.zxing.common.GlobalHistogramBinarizer(source))).getText(); }
   catch (Exception second) { return null; }
  } finally { reader.reset(); }
 }

 // ================= NETWORKING & CHAT ACTIONS =================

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
  final String fetchThread = activeThreadId;

  io.execute(() -> {
   try {
    boolean readOnly = activeRoute.scope.equals("status");
    JSONObject next = request(readOnly ? "/api/status" : "/api/control", null);
    JSONObject opResult = null;
    if (!pendingOp.isEmpty() && !readOnly) {
     try { opResult = request("/api/result?operation=" + URLEncoder.encode(pendingOp, "UTF-8"), null); }
     catch (Exception ignored) {}
    }
    JSONObject histRes = null;
    if (!readOnly && !fetchThread.isEmpty()) {
     try { histRes = request("/api/history?thread=" + URLEncoder.encode(fetchThread, "UTF-8") + "&limit=30", null); }
     catch (Exception ignored) {}
    }

    final JSONObject finalResult = opResult;
    final JSONObject finalHist = histRes;
    final String routeUsed = transport.lastRouteUsed();

    handler.post(() -> {
     state = next;
     if (next.has("generalContextPct")) threadContextPct.put("", next.optInt("generalContextPct", 0));
     if (finalHist != null) {
      JSONArray turns = finalHist.optJSONArray("turns");
      List<JSONObject> list = new ArrayList<>();
      if (turns != null) {
       for (int i = 0; i < turns.length(); i++) {
        JSONObject t = turns.optJSONObject(i);
        if (t != null) list.add(t);
       }
      }
      threadTurnsCache.put(fetchThread, list);
      threadContextPct.put(fetchThread, finalHist.optInt("contextPct", 0));
     }
     syncAgentChatsFromState();
     connState = "relay".equals(routeUsed) ? ConnState.CONNECTED_RELAY : ConnState.CONNECTED_DIRECT;
     String mode = "relay".equals(routeUsed) ? "HTTPS Relay" : "Nearby TLS";
     connDetail = mode + " · " + DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date());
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

 private void runChatAction(JSONObject body, Runnable onSuccess, String toastDone) {
  io.execute(() -> {
   try {
    JSONObject res = request("/api/chat-action", body);
    handler.post(() -> {
     if (toastDone != null) Toast.makeText(this, toastDone, Toast.LENGTH_SHORT).show();
     if (onSuccess != null) onSuccess.run();
     refresh(true);
    });
   } catch (Exception e) {
    handler.post(() -> Toast.makeText(this, "Action failed: " + e.getMessage(), Toast.LENGTH_LONG).show());
   }
  });
 }

 private void createNewChat(String projectId, String title) {
  io.execute(() -> {
   try {
    JSONObject body = new JSONObject().put("action", "new_chat").put("title", title == null ? "New Chat" : title);
    if (projectId != null && !projectId.isEmpty()) body.put("projectId", projectId);
    JSONObject res = request("/api/chat-action", body);
    String newThread = res.optString("thread", "");
    handler.post(() -> {
     if (!newThread.isEmpty()) {
      openThread(newThread, title == null ? "New Chat" : title, projectId == null ? "" : projectId);
     }
     refresh(true);
    });
   } catch (Exception e) {
    handler.post(() -> Toast.makeText(this, "Could not create chat: " + e.getMessage(), Toast.LENGTH_LONG).show());
   }
  });
 }

 private void openThread(String threadId, String title, String projectId) {
  if (voice != null && voice.isRecording()) voice.cancel();
  drafts.setText(activeDraftKey(), composerInput.getText().toString());
  activeAgentChatId = "";
  activeAgentKey = "motchi";
  activeThreadId = threadId == null ? "" : threadId;
  activeThreadTitle = (title == null || title.isEmpty()) ? (activeThreadId.isEmpty() ? "General Chat" : "Chat") : title;
  activeProjectId = projectId == null ? "" : projectId;
  getPreferences(0).edit()
   .putString("activeThreadId", activeThreadId)
   .putString("activeThreadTitle", activeThreadTitle)
   .putString("activeProjectId", activeProjectId).apply();
  suppressDraftWatcher = true;
  composerInput.setText(drafts.textFor(activeDraftKey()));
  suppressDraftWatcher = false;
  activeView = ActiveView.CHAT;
  setDrawerOpen(false);
  lastTranscriptSig = "";
  renderAll();
  if (!activeThreadId.isEmpty()) refresh(false);
 }

 private void openProjectGroupChat(String projectId, String projectName, String groupThreadId) {
  openThread(groupThreadId, projectName + " · Group", projectId);
 }

 private void openAgentByKey(String agentId, String agentName) {
  if ("motchi".equalsIgnoreCase(agentId)) {
   activeAgentChatId = "";
   activeAgentKey = "motchi";
   activeView = ActiveView.CHAT;
   lastTranscriptSig = "";
   renderAll();
   return;
  }
  // Switch to the active desktop chat for this agent (exact desktop top-bar behavior)
  JSONObject matched = null;
  for (JSONObject c : agentChats) {
   String ag = c.optString("agent", "").toLowerCase(Locale.ROOT);
   if (ag.contains(agentId.toLowerCase(Locale.ROOT)) || ag.contains(agentName.toLowerCase(Locale.ROOT))) {
    matched = c;
    break;
   }
  }
  activeAgentKey = agentId.toLowerCase(Locale.ROOT);
  if (matched != null) {
   activeAgentChatId = matched.optString("id");
   activeThreadTitle = matched.optString("agent", agentName) + " · " + matched.optString("title", "Chat");
  } else {
   // If no live session for this agent yet, offer to switch into General Chat mentioning it or open its start folder
   activeAgentChatId = "";
   Toast.makeText(this, "No active " + agentName + " chat yet — messages will route through Motchi.", Toast.LENGTH_SHORT).show();
  }
  activeView = ActiveView.CHAT;
  lastTranscriptSig = "";
  renderAll();
 }

 private void swapSplitThread() {
  if (splitPartnerThreadId.isEmpty()) return;
  String prevId = activeThreadId;
  String prevTitle = activeThreadTitle;
  openThread(splitPartnerThreadId, splitPartnerTitle, activeProjectId);
  splitPartnerThreadId = prevId;
  splitPartnerTitle = prevTitle;
  renderSplitBanner();
 }

 private void showItemContextMenu(String threadId, String title, String projectId, String pathOrId, boolean pinned, boolean unread) {
  ContextMenuHelper.show(this, title, pinned, unread, isTablet, new ContextMenuHelper.Listener() {
   @Override public void onRename() {
    EditText input = new EditText(MainActivity.this);
    input.setSingleLine(true);
    input.setText(title);
    new AlertDialog.Builder(MainActivity.this)
     .setTitle("Rename")
     .setView(input)
     .setNegativeButton("Cancel", null)
     .setPositiveButton("Save", (d, w) -> {
      String next = input.getText().toString().trim();
      if (next.isEmpty()) return;
      try {
       runChatAction(new JSONObject().put("action", "rename").put("thread", threadId).put("title", next), () -> {
        if (threadId.equals(activeThreadId)) activeThreadTitle = next;
       }, "Renamed");
      } catch (JSONException ignored) {}
     }).show();
   }

   @Override public void onTogglePin() {
    try { runChatAction(new JSONObject().put("action", "pin").put("thread", threadId), null, pinned ? "Unpinned" : "Pinned"); }
    catch (JSONException ignored) {}
   }

   @Override public void onToggleUnread() {
    try { runChatAction(new JSONObject().put("action", "unread").put("thread", threadId), null, unread ? "Marked read" : "Marked unread"); }
    catch (JSONException ignored) {}
   }

   @Override public void onCopy(String mode) {
    String clipText;
    if ("title".equals(mode)) {
     clipText = title;
    } else if ("id".equals(mode)) {
     clipText = (pathOrId != null && !pathOrId.isEmpty()) ? pathOrId : threadId;
    } else {
     StringBuilder sb = new StringBuilder("# ").append(title).append("\n\n");
     List<JSONObject> turns = threadTurnsCache.get(threadId);
     if (turns != null) {
      for (JSONObject t : turns) {
       if (!t.optString("question").isEmpty()) sb.append("**You:** ").append(t.optString("question")).append("\n\n");
       if (!t.optString("answer").isEmpty()) sb.append("**Motchi:** ").append(t.optString("answer")).append("\n\n");
      }
     }
     clipText = sb.toString().trim();
    }
    ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
    if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("Motchi", clipText));
    Toast.makeText(MainActivity.this, "Copied to clipboard", Toast.LENGTH_SHORT).show();
   }

   @Override public void onFork(boolean toProject) {
    if (toProject) {
     JSONArray folders = state.optJSONArray("projectFolders");
     if (folders == null || folders.length() == 0) {
      Toast.makeText(MainActivity.this, "No other project folders available.", Toast.LENGTH_SHORT).show();
      return;
     }
     String[] names = new String[folders.length()];
     String[] ids = new String[folders.length()];
     for (int i = 0; i < folders.length(); i++) {
      JSONObject f = folders.optJSONObject(i);
      names[i] = f != null ? f.optString("name", "Project") : "Project";
      ids[i] = f != null ? f.optString("id", "") : "";
     }
     new AlertDialog.Builder(MainActivity.this)
      .setTitle("Fork into project")
      .setItems(names, (d, which) -> doFork(threadId, title + " (Fork)", ids[which]))
      .show();
    } else {
     doFork(threadId, title + " (Fork)", projectId);
    }
   }

   @Override public void onSplit(boolean sideBySide) {
    io.execute(() -> {
     try {
      JSONObject body = new JSONObject().put("action", "split").put("thread", threadId).put("title", title + " (Split)");
      if (projectId != null && !projectId.isEmpty()) body.put("projectId", projectId);
      JSONObject res = request("/api/chat-action", body);
      String newId = res.optString("thread", "");
      handler.post(() -> {
       if (!newId.isEmpty()) {
        if (sideBySide) {
         splitPartnerThreadId = threadId;
         splitPartnerTitle = title;
        }
        openThread(newId, title + " (Split)", projectId);
        renderSplitBanner();
        Toast.makeText(MainActivity.this, "Split thread opened", Toast.LENGTH_SHORT).show();
       }
       refresh(true);
      });
     } catch (Exception e) {
      handler.post(() -> Toast.makeText(MainActivity.this, "Split failed: " + e.getMessage(), Toast.LENGTH_LONG).show());
     }
    });
   }

   @Override public void onArchive() {
    try {
     runChatAction(new JSONObject().put("action", "archive").put("thread", threadId), () -> {
      if (threadId.equals(activeThreadId)) openThread("", "General Chat", "");
     }, "Archived");
    } catch (JSONException ignored) {}
   }

   @Override public void onDelete() {
    new AlertDialog.Builder(MainActivity.this)
     .setTitle("Delete " + title + "?")
     .setMessage("Removes this thread and its saved turns from Motchi Hub.")
     .setNegativeButton("Cancel", null)
     .setPositiveButton("Delete", (d, w) -> {
      try {
       runChatAction(new JSONObject().put("action", "delete").put("thread", threadId), () -> {
        if (threadId.equals(activeThreadId)) openThread("", "General Chat", "");
       }, "Deleted");
      } catch (JSONException ignored) {}
     }).show();
   }
  });
 }

 private void doFork(String sourceThread, String newTitle, String targetProjectId) {
  io.execute(() -> {
   try {
    JSONObject body = new JSONObject().put("action", "fork").put("thread", sourceThread).put("title", newTitle);
    if (targetProjectId != null && !targetProjectId.isEmpty()) body.put("projectId", targetProjectId);
    JSONObject res = request("/api/chat-action", body);
    String newId = res.optString("thread", "");
    handler.post(() -> {
     if (!newId.isEmpty()) openThread(newId, newTitle, targetProjectId);
     Toast.makeText(MainActivity.this, "Forked chat", Toast.LENGTH_SHORT).show();
     refresh(true);
    });
   } catch (Exception e) {
    handler.post(() -> Toast.makeText(MainActivity.this, "Fork failed: " + e.getMessage(), Toast.LENGTH_LONG).show());
   }
  });
 }

 // ================= SEND & RECEIPT RECOVERY =================

 private void sendDirect(String questionId) {
  if (pairing || connection == null) { showComposerNotice("Pair with your Mac first."); return; }
  if (!connection.scope.equals("control")) { showComposerNotice("Read-only status device."); return; }
  if (!operation.isEmpty() && "working".equals(operationState)) { showComposerNotice("Still waiting on previous reply…"); return; }
  if (voice != null && voice.isRecording()) { showComposerNotice("Finish or cancel voice dictation first."); return; }

  String key = activeDraftKey();
  String rawText = composerInput.getText().toString();
  String text = rawText.trim();
  drafts.setText(key, rawText);
  persistDrafts();

  List<AttachmentSpec.Item> atts = new ArrayList<>(drafts.attachmentsFor(key));
  if ((text.isEmpty() && atts.isEmpty()) || text.length() > 3000) {
   showComposerNotice("Enter 1–3,000 characters or attach a file.");
   return;
  }

  String action = questionId != null ? "answer" : (!activeAgentChatId.isEmpty() ? "send" : "discuss");
  if (!action.equals("discuss") && atts.stream().anyMatch(x -> x.image)) {
   showComposerNotice("Image attachments require Motchi chat.");
   return;
  }

  final String id = UUID.randomUUID().toString();
  drafts.beginSubmit(id, key, rawText, atts);
  suppressDraftWatcher = true;
  composerInput.setText("");
  suppressDraftWatcher = false;
  slashPopup.setVisibility(View.GONE);
  showComposerNotice("");

  savePendingOperation(id, action, key, "working", "Sending…");
  if (!text.isEmpty()) appendLocalTurn(key, "You", text, true, id);
  renderAll();
  handler.removeCallbacks(tick);
  handler.postDelayed(tick, 1200L);

  final String sel = activeAgentChatId;
  final String thr = activeThreadId;
  final String pid = activeProjectId;
  io.execute(() -> {
   try {
    JSONObject body = new JSONObject().put("operation", id).put("kind", action).put("text", text).put("selection", sel);
    if (!thr.isEmpty()) body.put("thread", thr);
    if (!pid.isEmpty()) body.put("projectId", pid);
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
      savePendingOperation(id, action, key, "not-submitted", "Not submitted: " + e.getMessage());
     } else {
      savePendingOperation(id, action, key, "uncertain", "Delivery not confirmed (" + e.getMessage() + ").");
     }
     renderAll();
    });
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
     savePendingOperation(opId, operationKind, operationKey, operationState, operationReceipt);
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
  savePendingOperation(pendingOp, operationKind, operationKey, operationState, operationReceipt);

  if (!"working".equals(opState)) {
   if ("done".equals(opState) && !text.isEmpty() && settledOps.add(pendingOp)) {
    String label = "gemini-fallback".equals(source) ? "Motchi (Gemini)" : "Motchi";
    appendLocalTurn(operationKey, label, text, false, pendingOp);
    lastReply = text;
   }
   boolean clearedDone = drafts.applyTerminalState(pendingOp, opState);
   if (clearedDone && operationKey.equals(activeDraftKey())) renderAttachmentStrip();
   persistDrafts();
   if ("done".equals(opState)) clearPendingOperation();
  }
 }

 private void appendLocalTurn(String key, String sender, String body, boolean fromUser, String opId) {
  List<ChatEntry> list = localTurns.computeIfAbsent(key, k -> new ArrayList<>());
  String k = (fromUser ? "u:" : "a:") + opId;
  for (ChatEntry existing : list) if (existing.key.equals(k)) return;
  String tm = DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date());
  list.add(new ChatEntry(k, sender, body, tm, fromUser, opId));
 }

 private void syncAgentChatsFromState() {
  agentChats.clear();
  JSONArray chats = state.optJSONArray("chats");
  if (chats != null) {
   for (int i = 0; i < chats.length(); i++) {
    JSONObject c = chats.optJSONObject(i);
    if (c != null) agentChats.add(c);
   }
  }
 }

 // ================= ACTIVITY RESULT & ATTACHMENTS =================

 @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
  com.google.zxing.integration.android.IntentResult qrResult =
   com.google.zxing.integration.android.IntentIntegrator.parseActivityResult(requestCode, resultCode, data);
  if (qrResult != null) {
   String scanned = qrResult.getContents();
   if (scanned != null && !scanned.trim().isEmpty()) handleScannedQr(scanned.trim());
   else loginGate.showFeedback("QR scan cancelled.", false);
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
   for (int i = 0; i < clip.getItemCount(); i++) if (clip.getItemAt(i).getUri() != null) uris.add(clip.getItemAt(i).getUri());
  } else if (data.getData() != null) uris.add(data.getData());
  if (uris.isEmpty()) return;
  final String destKey = activeDraftKey();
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
      bytes = downscaleImage(bytes); mime = "image/jpeg";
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
   if (cursor != null && cursor.moveToFirst() && cursor.getString(0) != null) return cursor.getString(0).trim();
  } catch (Exception ignored) {}
  return "attachment.dat";
 }

 private byte[] readUriBytes(Uri uri, int maxBytes) throws IOException {
  try (InputStream in = getContentResolver().openInputStream(uri)) {
   if (in == null) throw new IOException("Could not open file.");
   ByteArrayOutputStream out = new ByteArrayOutputStream();
   byte[] buf = new byte[8192];
   int n;
   while ((n = in.read(buf)) != -1) {
    if (out.size() + n > maxBytes) throw new IOException("File too large.");
    out.write(buf, 0, n);
   }
   return out.toByteArray();
  }
 }

 private byte[] downscaleImage(byte[] raw) throws IOException {
  BitmapFactory.Options b = new BitmapFactory.Options();
  b.inJustDecodeBounds = true;
  BitmapFactory.decodeByteArray(raw, 0, raw.length, b);
  int maxDim = Math.max(b.outWidth, b.outHeight), sample = 1;
  while (maxDim / sample > 1600) sample *= 2;
  BitmapFactory.Options o = new BitmapFactory.Options();
  o.inSampleSize = sample;
  Bitmap bmp = BitmapFactory.decodeByteArray(raw, 0, raw.length, o);
  if (bmp == null) throw new IOException("Invalid image.");
  try {
   ByteArrayOutputStream out = new ByteArrayOutputStream();
   bmp.compress(Bitmap.CompressFormat.JPEG, 82, out);
   return out.toByteArray();
  } finally { bmp.recycle(); }
 }

 // ================= RENDERING =================

 private void renderAll() {
  if (connection == null) activeView = ActiveView.WELCOME_PAIR;
  boolean isLogin = (activeView == ActiveView.WELCOME_PAIR);

  topBar.setVisibility(isLogin ? View.GONE : View.VISIBLE);
  topDivider.setVisibility(isLogin ? View.GONE : View.VISIBLE);
  if (isTablet && (isLogin != (sidebarPane.getVisibility() == View.GONE))) applyResponsiveLayout();

  loginGate.root.setVisibility(activeView == ActiveView.WELCOME_PAIR ? View.VISIBLE : View.GONE);
  chatView.setVisibility(activeView == ActiveView.CHAT ? View.VISIBLE : View.GONE);
  checklistView.root.setVisibility(activeView == ActiveView.CHECKLIST ? View.VISIBLE : View.GONE);
  orchestraView.root.setVisibility(activeView == ActiveView.ORCHESTRA ? View.VISIBLE : View.GONE);
  settingsView.setVisibility(activeView == ActiveView.SETTINGS ? View.VISIBLE : View.GONE);

  renderHeaderAndBanners();
  renderSplitBanner();
  renderAvailableAgentsStrip();
  renderReceiptCard();
  renderSidebar();

  if (activeView == ActiveView.CHAT) {
   renderContextRingInComposer();
   renderChatTranscript();
  } else if (activeView == ActiveView.CHECKLIST) {
   checklistView.render(this, state);
  } else if (activeView == ActiveView.ORCHESTRA) {
   orchestraView.render(this, state.optJSONObject("orchestra"));
  } else if (activeView == ActiveView.SETTINGS) {
   renderSettingsScreen();
  }
 }

 private int currentActiveContextPct() {
  if (!activeAgentChatId.isEmpty()) {
   for (JSONObject c : agentChats) {
    if (activeAgentChatId.equals(c.optString("id")) && c.has("contextPercent")) return c.optInt("contextPercent", -1);
   }
  }
  Integer cached = threadContextPct.get(activeThreadId);
  if (cached != null) return cached;
  if (activeThreadId.isEmpty() && state.has("generalContextPct")) return state.optInt("generalContextPct", 0);
  return 0;
 }

 private void renderContextRingInComposer() {
  composerContextRingHost.removeAllViews();
  int pct = currentActiveContextPct();
  composerContextRingHost.addView(new MotchiTheme.ContextRingView(this, pct),
   new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
 }

 private void renderSplitBanner() {
  if (activeView == ActiveView.CHAT && !splitPartnerThreadId.isEmpty()) {
   splitBanner.setVisibility(View.VISIBLE);
   splitBannerText.setText("Split with: " + splitPartnerTitle);
  } else {
   splitBanner.setVisibility(View.GONE);
  }
 }

 private void renderSidebar() {
  sidebarPrimaryNav.removeAllViews();
  int genPct = state.has("generalContextPct") ? state.optInt("generalContextPct", 0) : 0;

  sidebarPrimaryNav.addView(sidebarItem("＋", "New Chat", false, false, -1, () -> createNewChat("", "New Chat"), null));
  sidebarPrimaryNav.addView(sidebarItem("💬", "General Chat", activeView == ActiveView.CHAT && activeThreadId.isEmpty() && activeAgentChatId.isEmpty(), false, genPct, () -> openThread("", "General Chat", ""), null));
  sidebarPrimaryNav.addView(sidebarItem("☑", "Checklist", activeView == ActiveView.CHECKLIST, false, -1, () -> { activeView = ActiveView.CHECKLIST; setDrawerOpen(false); renderAll(); }, null));
  sidebarPrimaryNav.addView(sidebarItem("✦", "Orchestra", activeView == ActiveView.ORCHESTRA, false, -1, () -> { activeView = ActiveView.ORCHESTRA; setDrawerOpen(false); renderAll(); }, null));

  // Project Folders (click -> Group Chat, long-press -> Context Menu)
  sidebarFoldersList.removeAllViews();
  JSONArray folders = state.optJSONArray("projectFolders");
  if (folders == null || folders.length() == 0) {
   TextView empty = MotchiTheme.text(this, "No project folders yet", 12f, MotchiTheme.TEXT_MUTED, false);
   empty.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4));
   sidebarFoldersList.addView(empty);
  } else {
   for (int i = 0; i < folders.length(); i++) {
    JSONObject pf = folders.optJSONObject(i);
    if (pf == null) continue;
    String pid = pf.optString("id");
    String name = pf.optString("name", "Project");
    String path = pf.optString("path", "");
    String gThread = pf.optString("groupThreadId", "project-group:" + pid);
    boolean pinned = pf.optBoolean("pinned", false);
    boolean unread = pf.optBoolean("unread", false);
    int ctxPct = pf.optInt("contextPct", 0);
    boolean sel = activeView == ActiveView.CHAT && gThread.equals(activeThreadId) && activeAgentChatId.isEmpty();
    sidebarFoldersList.addView(sidebarItem(pinned ? "📌" : "📁", name, sel, unread, ctxPct,
     () -> openProjectGroupChat(pid, name, gThread),
     () -> showItemContextMenu(gThread, name, pid, path, pinned, unread)));
   }
  }

  // Recent Chats (click -> open chat, long-press -> Context Menu)
  sidebarRecentList.removeAllViews();
  JSONArray recents = state.optJSONArray("recentChats");
  if (recents == null || recents.length() == 0) {
   TextView empty = MotchiTheme.text(this, "No recent chats yet", 12f, MotchiTheme.TEXT_MUTED, false);
   empty.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 4), 0, MotchiTheme.dp(this, 4));
   sidebarRecentList.addView(empty);
  } else {
   for (int i = 0; i < recents.length(); i++) {
    JSONObject rc = recents.optJSONObject(i);
    if (rc == null) continue;
    String tid = rc.optString("id");
    String title = rc.optString("title", "Chat");
    String pid = rc.optString("projectId", "");
    boolean pinned = rc.optBoolean("pinned", false);
    boolean unread = rc.optBoolean("unread", false);
    int ctxPct = rc.optInt("contextPct", 0);
    boolean sel = activeView == ActiveView.CHAT && tid.equals(activeThreadId) && activeAgentChatId.isEmpty();
    sidebarRecentList.addView(sidebarItem(pinned ? "📌" : "○", title, sel, unread, ctxPct,
     () -> openThread(tid, title, pid),
     () -> showItemContextMenu(tid, title, pid, tid, pinned, unread)));
   }
  }

  int dotColor = statusColor();
  sidebarStatusDot.setBackground(MotchiTheme.circle(this, dotColor, 0, 0));
  sidebarConnText.setText(connState == ConnState.CONNECTED_DIRECT || connState == ConnState.CONNECTED_RELAY ? "Connected" : connState == ConnState.OFFLINE ? "Offline" : "Connecting");
  sidebarRouteTag.setText(connState == ConnState.CONNECTED_RELAY ? "Relay" : connState == ConnState.CONNECTED_DIRECT ? "Nearby" : "Idle");
  sidebarSettingsBtn.setBackground(MotchiTheme.rounded(this,
   activeView == ActiveView.SETTINGS ? MotchiTheme.BG_PILL_ACTIVE : MotchiTheme.BG_SURFACE,
   activeView == ActiveView.SETTINGS ? MotchiTheme.BORDER_VIOLET : MotchiTheme.BORDER_SOFT, 1f, 12f));
 }

 private View sidebarItem(String icon, String label, boolean selected, boolean unread, int contextPct, Runnable onClick, Runnable onLongClick) {
  LinearLayout row = new LinearLayout(this);
  row.setOrientation(LinearLayout.HORIZONTAL);
  row.setGravity(Gravity.CENTER_VERTICAL);
  row.setBackground(selected ? MotchiTheme.rounded(this, MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, 1f, 10f) : null);
  int hp = MotchiTheme.dp(this, 10), vp = MotchiTheme.dp(this, 8);
  row.setPadding(hp, vp, hp, vp);
  row.setMinimumHeight(MotchiTheme.dp(this, 42));
  row.setOnClickListener(v -> onClick.run());
  if (onLongClick != null) {
   row.setOnLongClickListener(v -> { onLongClick.run(); return true; });
  }

  TextView ic = MotchiTheme.text(this, icon, 13f, selected ? MotchiTheme.ACCENT_VIOLET : MotchiTheme.TEXT_MUTED, false);
  row.addView(ic, new LinearLayout.LayoutParams(MotchiTheme.dp(this, 24), ViewGroup.LayoutParams.WRAP_CONTENT));

  TextView lbl = MotchiTheme.text(this, label, 13.5f, selected || unread ? MotchiTheme.TEXT_PRIMARY : MotchiTheme.TEXT_SECONDARY, selected || unread);
  lbl.setSingleLine(true);
  lbl.setEllipsize(TextUtils.TruncateAt.END);
  row.addView(lbl, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  if (unread) {
   View dot = new View(this);
   dot.setBackground(MotchiTheme.circle(this, MotchiTheme.ACCENT_COBALT, 0, 0));
   LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 7));
   dlp.leftMargin = MotchiTheme.dp(this, 6);
   row.addView(dot, dlp);
  }

  if (contextPct >= 0) {
   MotchiTheme.ContextRingView ring = new MotchiTheme.ContextRingView(this, contextPct);
   LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 26), MotchiTheme.dp(this, 26));
   rLp.leftMargin = MotchiTheme.dp(this, 6);
   row.addView(ring, rLp);
  }
  return row;
 }

 private int statusColor() {
  if (connState == ConnState.CONNECTED_DIRECT) return MotchiTheme.ACCENT_EMERALD;
  if (connState == ConnState.CONNECTED_RELAY) return MotchiTheme.ACCENT_CYAN;
  if (connState == ConnState.CONNECTING || connState == ConnState.RECONNECTING) return MotchiTheme.ACCENT_YELLOW;
  if (connState == ConnState.OFFLINE || connState == ConnState.REVOKED) return MotchiTheme.ACCENT_RED;
  return MotchiTheme.TEXT_MUTED;
 }

 private void renderHeaderAndBanners() {
  headerStatusDot.setBackground(MotchiTheme.circle(this, statusColor(), 0, 0));
  if (activeView == ActiveView.SETTINGS) {
   headerTitle.setText("Settings");
   headerSub.setText(connection != null ? connection.modeLabel() : "Not paired");
  } else if (activeView == ActiveView.CHECKLIST) {
   headerTitle.setText("Checklist");
   headerSub.setText(connDetail);
  } else if (activeView == ActiveView.ORCHESTRA) {
   headerTitle.setText("Orchestra");
   headerSub.setText(connDetail);
  } else {
   headerTitle.setText(activeThreadTitle);
   headerSub.setText(connDetail);
  }

  if (connection != null && activeView != ActiveView.WELCOME_PAIR && connState == ConnState.OFFLINE) {
   connBanner.setVisibility(View.VISIBLE);
   connBanner.setBackgroundColor(MotchiTheme.BANNER_ERR_BG);
   connBannerText.setText(connDetail);
  } else {
   connBanner.setVisibility(View.GONE);
  }
 }

 /** Top strip above the chat: shows all AVAILABLE AGENTS (not raw agent chats) to switch agent chat cleanly. */
 private void renderAvailableAgentsStrip() {
  boolean show = connection != null && activeView == ActiveView.CHAT;
  agentStripScroll.setVisibility(show ? View.VISIBLE : View.GONE);
  if (!show) return;

  agentStripRow.removeAllViews();
  // Always lead with Motchi (Hub)
  addAgentChip("motchi", "Motchi", true, "motchi".equals(activeAgentKey));

  JSONArray agents = state.optJSONArray("agents");
  if (agents != null) {
   for (int i = 0; i < agents.length(); i++) {
    JSONObject a = agents.optJSONObject(i);
    if (a == null || !a.optBoolean("ready", false)) continue;
    String id = a.optString("id", "");
    String name = a.optString("name", id);
    if (id.isEmpty()) continue;
    addAgentChip(id, name, true, id.equalsIgnoreCase(activeAgentKey));
   }
  }
 }

 private void addAgentChip(String agentId, String label, boolean ready, boolean active) {
  LinearLayout pill = new LinearLayout(this);
  pill.setOrientation(LinearLayout.HORIZONTAL);
  pill.setGravity(Gravity.CENTER_VERTICAL);
  pill.setBackground(MotchiTheme.pill(this, active ? MotchiTheme.BG_PILL_ACTIVE : MotchiTheme.BG_PILL, active ? MotchiTheme.BORDER_VIOLET : MotchiTheme.BORDER_HAIRLINE, 1f));
  pill.setPadding(MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 12), MotchiTheme.dp(this, 7));
  pill.setMinimumHeight(MotchiTheme.dp(this, 36));
  pill.setOnClickListener(v -> openAgentByKey(agentId, label));

  View dot = new View(this);
  dot.setBackground(MotchiTheme.circle(this, active ? MotchiTheme.ACCENT_VIOLET : (ready ? MotchiTheme.ACCENT_EMERALD : MotchiTheme.TEXT_MUTED), 0, 0));
  LinearLayout.LayoutParams dLp = new LinearLayout.LayoutParams(MotchiTheme.dp(this, 7), MotchiTheme.dp(this, 7));
  dLp.rightMargin = MotchiTheme.dp(this, 6);
  pill.addView(dot, dLp);
  pill.addView(MotchiTheme.text(this, label, 12.5f, active ? MotchiTheme.TEXT_PRIMARY : MotchiTheme.TEXT_SECONDARY, active));

  LinearLayout.LayoutParams pLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  pLp.rightMargin = MotchiTheme.dp(this, 8);
  agentStripRow.addView(pill, pLp);
 }

 private void renderReceiptCard() {
  if (operation.isEmpty() || "done".equals(operationState) || ("working".equals(operationState) && activeView == ActiveView.CHAT)) {
   receiptCard.setVisibility(View.GONE);
   return;
  }
  receiptCard.setVisibility(View.VISIBLE);
  receiptTitle.setText("Delivery · " + shortId(operation));
  String st = operationState.isEmpty() ? "uncertain" : operationState;
  receiptBadge.setText(st.toUpperCase(Locale.ROOT));
  receiptBody.setText(operationReceipt.isEmpty() ? "Waiting for confirmation…" : operationReceipt);
  receiptDismissBtn.setEnabled(!"working".equals(st));
 }

 // ================= DEDUPLICATED TRANSCRIPT =================

 private List<ChatEntry> buildMergedEntries() {
  List<ChatEntry> merged = new ArrayList<>();
  Set<String> seenOpU = new HashSet<>(), seenOpA = new HashSet<>();
  DateFormat fmt = DateFormat.getTimeInstance(DateFormat.SHORT);

  if (activeAgentChatId.isEmpty()) {
   List<JSONObject> srvTurns = null;
   if (activeThreadId.isEmpty()) {
    JSONArray arr = state.optJSONArray("generalTurns");
    if (arr != null) {
     srvTurns = new ArrayList<>();
     for (int i = 0; i < arr.length(); i++) if (arr.optJSONObject(i) != null) srvTurns.add(arr.optJSONObject(i));
    }
   } else {
    srvTurns = threadTurnsCache.get(activeThreadId);
   }
   if (srvTurns != null) {
    for (int i = 0; i < srvTurns.size(); i++) {
     JSONObject t = srvTurns.get(i);
     String opId = t.optString("operationId", "");
     String q = t.optString("question", "").trim();
     String a = t.optString("answer", "").trim();
     long ms = Math.round(t.optDouble("created", 0) * 1000.0);
     String tm = ms > 0 ? fmt.format(new Date(ms)) : "";
     if (!q.isEmpty() && (opId.isEmpty() || seenOpU.add(opId))) merged.add(new ChatEntry("su-" + i, "You", q, tm, true, opId));
     if (!a.isEmpty() && (opId.isEmpty() || seenOpA.add(opId))) merged.add(new ChatEntry("sa-" + i, "Motchi", a, tm, false, opId));
    }
   }
  } else {
   for (JSONObject c : agentChats) {
    if (activeAgentChatId.equals(c.optString("id"))) {
     JSONObject reply = c.optJSONObject("reply");
     if (reply != null && !reply.optString("text", "").trim().isEmpty()) {
      merged.add(new ChatEntry("agent-reply", c.optString("agent", "Agent"), reply.optString("text").trim(), "Latest", false, ""));
     }
     break;
    }
   }
  }

  List<ChatEntry> locals = localTurns.get(activeDraftKey());
  if (locals != null) {
   for (ChatEntry e : locals) {
    if (!e.opId.isEmpty()) {
     if (e.fromUser && seenOpU.contains(e.opId)) continue;
     if (!e.fromUser && seenOpA.contains(e.opId)) continue;
    }
    boolean dup = false;
    for (ChatEntry ex : merged) if (ex.fromUser == e.fromUser && ex.text.equals(e.text)) { dup = true; break; }
    if (!dup) merged.add(e);
   }
  }
  return merged;
 }

 private void renderChatTranscript() {
  boolean workingHere = "working".equals(operationState) && activeDraftKey().equals(operationKey);
  List<ChatEntry> entries = buildMergedEntries();
  StringBuilder sig = new StringBuilder().append(activeDraftKey()).append('|').append(entries.size()).append('|').append(workingHere);
  if (!entries.isEmpty()) sig.append('|').append(entries.get(entries.size() - 1).text);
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
  if (workingHere) transcriptContainer.addView(thinkingBubbleView());

  if (transcriptContainer.getChildCount() == 0) {
   LinearLayout empty = MotchiTheme.cardElevated(this, MotchiTheme.BORDER_HAIRLINE);
   empty.addView(MotchiTheme.text(this, activeThreadTitle, 15.5f, MotchiTheme.TEXT_PRIMARY, true));
   TextView st = MotchiTheme.text(this, "Type a message, tap ✦ for skills & / actions, or pick an agent above.", 13f, MotchiTheme.TEXT_SECONDARY, false);
   st.setPadding(0, MotchiTheme.dp(this, 6), 0, 0);
   empty.addView(st);
   transcriptContainer.addView(empty);
  }
  renderAttachmentStrip();
  transcriptScroll.post(() -> transcriptScroll.fullScroll(View.FOCUS_DOWN));
 }

 private View thinkingBubbleView() {
  LinearLayout w = new LinearLayout(this);
  w.setOrientation(LinearLayout.VERTICAL);
  w.setGravity(Gravity.START);
  LinearLayout b = new LinearLayout(this);
  b.setOrientation(LinearLayout.HORIZONTAL);
  b.setGravity(Gravity.CENTER_VERTICAL);
  b.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_BUBBLE_AGENT, MotchiTheme.BORDER_VIOLET, 1f, 14f));
  int p = MotchiTheme.dp(this, 12);
  b.setPadding(p, MotchiTheme.dp(this, 10), p, MotchiTheme.dp(this, 10));
  TextView l = MotchiTheme.text(this, "Motchi", 11.5f, MotchiTheme.ACCENT_VIOLET, true);
  LinearLayout.LayoutParams lLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  lLp.rightMargin = MotchiTheme.dp(this, 10);
  b.addView(l, lLp);
  b.addView(new MotchiTheme.TypingPulseView(this), new LinearLayout.LayoutParams(MotchiTheme.dp(this, 40), MotchiTheme.dp(this, 16)));
  w.addView(b);
  return w;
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
  bubble.setBackground(MotchiTheme.rounded(this, fromUser ? MotchiTheme.BG_BUBBLE_USER : MotchiTheme.BG_BUBBLE_AGENT, fromUser ? MotchiTheme.BORDER_VIOLET : MotchiTheme.BORDER_HAIRLINE, 1f, 16f));
  int p = MotchiTheme.dp(this, 13);
  bubble.setPadding(p, MotchiTheme.dp(this, 9), p, MotchiTheme.dp(this, 10));

  String header = meta != null && !meta.isEmpty() ? (sender + " · " + meta) : sender;
  bubble.addView(MotchiTheme.text(this, header, 11f, fromUser ? MotchiTheme.ACCENT_VIOLET : MotchiTheme.ACCENT_CYAN, true));

  TextView t = MotchiTheme.text(this, body, 14.5f, MotchiTheme.TEXT_PRIMARY, false);
  t.setTextIsSelectable(true);
  t.setPadding(0, MotchiTheme.dp(this, 4), 0, 0);
  bubble.addView(t);

  wrapper.addView(bubble, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  return wrapper;
 }

 private void renderAttachmentStrip() {
  attachmentStrip.removeAllViews();
  List<AttachmentSpec.Item> items = drafts.attachmentsFor(activeDraftKey());
  attachmentStrip.setVisibility(items.isEmpty() ? View.GONE : View.VISIBLE);
  for (AttachmentSpec.Item item : items) {
   LinearLayout row = new LinearLayout(this);
   row.setOrientation(LinearLayout.HORIZONTAL);
   row.setGravity(Gravity.CENTER_VERTICAL);
   row.setBackground(MotchiTheme.rounded(this, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_HAIRLINE, 1f, 8f));
   row.setPadding(MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 5), MotchiTheme.dp(this, 8), MotchiTheme.dp(this, 5));
   LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
   rLp.bottomMargin = MotchiTheme.dp(this, 6);
   TextView name = MotchiTheme.text(this, item.name + " (" + Math.max(1, item.size / 1024) + " KB)", 12f, MotchiTheme.TEXT_PRIMARY, false);
   name.setSingleLine(true);
   row.addView(name, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
   row.addView(MotchiTheme.actionButton(this, "✕", 0x00000000, 0, MotchiTheme.ACCENT_RED, () -> {
    drafts.attachmentsFor(activeDraftKey()).remove(item);
    renderAttachmentStrip();
   }));
   attachmentStrip.addView(row, rLp);
  }
 }

 private void updateDictationUi(boolean recording, int elapsedSeconds, String partialPreview, String statusMsg) {
  dictationStrip.setVisibility(recording ? View.VISIBLE : View.GONE);
  if (recording) {
   dictationLabel.setText("● " + (statusMsg.isEmpty() ? "Listening…" : statusMsg));
   dictationTimer.setText(VoiceDictationHelper.formatElapsed(elapsedSeconds));
   dictationPartial.setText(partialPreview.isEmpty() ? "Speak clearly — tap Finish to edit." : partialPreview);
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
    + "\nRemote Relay: " + (connection.hasRelay() ? connection.relay : "None")
    + "\nAccess Scope: " + connection.scopeLabel()
    + "\nRelay /health: " + relayHealthText;
   TextView infoTv = MotchiTheme.mono(this, info, 12f, MotchiTheme.TEXT_SECONDARY);
   infoTv.setTextIsSelectable(true);
   infoTv.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
   hostCard.addView(infoTv);
   hostCard.addView(MotchiTheme.actionButton(this, "Check relay health (/health)", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_CYAN, this::runRelayHealthCheck),
    new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  }
  Button relayOverride = MotchiTheme.actionButton(this, "Change relay URL (advanced)", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, MotchiTheme.TEXT_SECONDARY, this::showRelayOverrideDialog);
  LinearLayout.LayoutParams roLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  roLp.topMargin = MotchiTheme.dp(this, 8);
  hostCard.addView(relayOverride, roLp);
  settingsContainer.addView(hostCard);

  LinearLayout appCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams aLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  aLp.topMargin = MotchiTheme.dp(this, 12);
  appCard.addView(MotchiTheme.text(this, "App & updates", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView aInfo = MotchiTheme.mono(this, "Package: " + getPackageName() + "\nVersion: " + currentVersionLabel(), 11.5f, MotchiTheme.TEXT_SECONDARY);
  aInfo.setPadding(0, MotchiTheme.dp(this, 8), 0, MotchiTheme.dp(this, 10));
  appCard.addView(aInfo);
  appCard.addView(MotchiTheme.actionButton(this, "Check for update", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.TEXT_PRIMARY, this::openUpdateUrl),
   new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  settingsContainer.addView(appCard, aLp);

  LinearLayout devCard = MotchiTheme.card(this);
  LinearLayout.LayoutParams dLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  dLp.topMargin = MotchiTheme.dp(this, 12);
  devCard.addView(MotchiTheme.text(this, "Device access", 15.5f, MotchiTheme.TEXT_PRIMARY, true));
  Button pairBtn = MotchiTheme.actionButton(this, "Pair a different host", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, () -> { activeView = ActiveView.WELCOME_PAIR; renderAll(); });
  LinearLayout.LayoutParams pnLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  pnLp.topMargin = MotchiTheme.dp(this, 8); pnLp.bottomMargin = MotchiTheme.dp(this, 8);
  devCard.addView(pairBtn, pnLp);
  Button revBtn = MotchiTheme.actionButton(this, "Revoke this device", MotchiTheme.BANNER_ERR_BG, MotchiTheme.BORDER_RED, MotchiTheme.ACCENT_RED, this::confirmRevokeDevice);
  revBtn.setEnabled(connection != null);
  devCard.addView(revBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  settingsContainer.addView(devCard, dLp);
 }

 private void runRelayHealthCheck() {
  if (connection == null) return;
  relayHealthText = "Checking…";
  renderSettingsScreen();
  io.execute(() -> {
   SecureTransport.HealthResult res = SecureTransport.checkRelayHealth(connection.relay);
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
     connection = null; state = new JSONObject(); agentChats.clear(); threadTurnsCache.clear(); localTurns.clear();
     connState = ConnState.UNPAIRED; connDetail = "Not connected"; activeView = ActiveView.WELCOME_PAIR;
     applyResponsiveLayout(); renderAll();
    } catch (Exception e) { Toast.makeText(this, "Failed: " + e.getMessage(), Toast.LENGTH_LONG).show(); }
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
   .setMessage("Pre-configured by default. Only change if you host your own relay.")
   .setView(input)
   .setNeutralButton("Reset default", (d, w) -> { getPreferences(0).edit().remove("lastRelayUrl").apply(); renderSettingsScreen(); })
   .setNegativeButton("Cancel", null)
   .setPositiveButton("Save", (d, w) -> {
    try {
     String norm = PairingLink.origin(input.getText().toString().trim(), true);
     getPreferences(0).edit().putString("lastRelayUrl", norm).apply();
     renderSettingsScreen();
    } catch (Exception e) { Toast.makeText(this, e.getMessage() != null ? e.getMessage() : "Invalid HTTPS URL.", Toast.LENGTH_LONG).show(); }
   }).show();
 }

 private String currentVersionLabel() {
  try {
   android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
   long code = Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
   return pi.versionName + " (code " + code + ")";
  } catch (Exception e) {
   return "0.23.22-phone.13 (code 17)";
  }
 }

 private static String shortId(String id) {
  if (id == null || id.isEmpty()) return "none";
  return id.length() > 8 ? id.substring(0, 8) : id;
 }

 @Override protected void onResume() { super.onResume(); visible = true; handler.post(tick); }
 @Override protected void onPause() {
  visible = false; handler.removeCallbacks(tick);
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
