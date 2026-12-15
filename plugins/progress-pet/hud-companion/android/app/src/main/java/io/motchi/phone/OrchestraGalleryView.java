package io.motchi.phone;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.AccelerateDecelerateInterpolator;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.text.DateFormat;
import java.util.Date;
import java.util.Iterator;

/**
 * Orchestra tab: gallery-style team cards and Paper Plane handoff cards
 * with small animated paper planes flying vertically up/down (never Simple-Mode strip).
 */
final class OrchestraGalleryView {
 final ScrollView root;
 private final LinearLayout container;

 OrchestraGalleryView(Context ctx) {
  root = new ScrollView(ctx);
  root.setFillViewport(true);
  root.setBackgroundColor(MotchiTheme.BG_CANVAS);
  container = new LinearLayout(ctx);
  container.setOrientation(LinearLayout.VERTICAL);
  int p = MotchiTheme.dp(ctx, 14);
  container.setPadding(p, p, p, MotchiTheme.dp(ctx, 24));
  root.addView(container);
 }

 void render(Context ctx, JSONObject orchestra) {
  container.removeAllViews();

  TextView h = MotchiTheme.text(ctx, "Orchestra & Handoffs", 18f, MotchiTheme.TEXT_PRIMARY, true);
  container.addView(h);
  TextView sub = MotchiTheme.text(ctx, "Project teams, assigned roles, and vertical Paper Plane deliveries.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  sub.setPadding(0, MotchiTheme.dp(ctx, 3), 0, MotchiTheme.dp(ctx, 14));
  container.addView(sub);

  JSONArray teams = orchestra != null ? orchestra.optJSONArray("teams") : null;
  JSONArray planes = orchestra != null ? orchestra.optJSONArray("planes") : null;

  // Section 1: Orchestra Team Gallery Cards
  TextView teamsHdr = MotchiTheme.text(ctx, "TEAM ROSTER GALLERY", 11f, MotchiTheme.TEXT_FAINT, true);
  teamsHdr.setPadding(MotchiTheme.dp(ctx, 4), 0, 0, MotchiTheme.dp(ctx, 8));
  container.addView(teamsHdr);

  if (teams == null || teams.length() == 0) {
   LinearLayout empty = MotchiTheme.card(ctx);
   empty.addView(MotchiTheme.text(ctx, "No Orchestra teams configured yet", 14f, MotchiTheme.TEXT_PRIMARY, true));
   TextView note = MotchiTheme.text(ctx, "Create or sync a team in Desktop Motchi Hub to view Planner, Builder, Reviewer, and Verifier roles here.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
   note.setPadding(0, MotchiTheme.dp(ctx, 4), 0, 0);
   empty.addView(note);
   container.addView(empty);
  } else {
   for (int i = 0; i < teams.length(); i++) {
    JSONObject t = teams.optJSONObject(i);
    if (t == null) continue;
    LinearLayout card = MotchiTheme.cardElevated(ctx, MotchiTheme.BORDER_VIOLET);
    LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    cLp.bottomMargin = MotchiTheme.dp(ctx, 10);

    LinearLayout topRow = new LinearLayout(ctx);
    topRow.setOrientation(LinearLayout.HORIZONTAL);
    topRow.setGravity(Gravity.CENTER_VERTICAL);
    TextView tName = MotchiTheme.text(ctx, t.optString("name", "Team"), 15.5f, MotchiTheme.TEXT_PRIMARY, true);
    topRow.addView(tName, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
    topRow.addView(MotchiTheme.pillBadge(ctx, "Orchestra", MotchiTheme.ACCENT_VIOLET, MotchiTheme.ACCENT_VIOLET, MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET));
    card.addView(topRow);

    String purpose = t.optString("purpose", "").trim();
    if (!purpose.isEmpty()) {
     TextView pTv = MotchiTheme.text(ctx, purpose, 12.5f, MotchiTheme.TEXT_SECONDARY, false);
     pTv.setPadding(0, MotchiTheme.dp(ctx, 5), 0, MotchiTheme.dp(ctx, 10));
     card.addView(pTv);
    }

    JSONObject roles = t.optJSONObject("roles");
    if (roles != null && roles.length() > 0) {
     Iterator<String> keys = roles.keys();
     while (keys.hasNext()) {
      String roleKey = keys.next();
      String agentName = roles.optString(roleKey, "");
      LinearLayout roleRow = new LinearLayout(ctx);
      roleRow.setOrientation(LinearLayout.HORIZONTAL);
      roleRow.setGravity(Gravity.CENTER_VERTICAL);
      roleRow.setBackground(MotchiTheme.rounded(ctx, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE, 1f, 10f));
      int rp = MotchiTheme.dp(ctx, 10);
      roleRow.setPadding(rp, MotchiTheme.dp(ctx, 8), rp, MotchiTheme.dp(ctx, 8));
      LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
      rLp.topMargin = MotchiTheme.dp(ctx, 6);

      TextView rk = MotchiTheme.text(ctx, capitalize(roleKey), 12.5f, MotchiTheme.TEXT_SECONDARY, true);
      roleRow.addView(rk, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
      int color = roleColor(roleKey);
      roleRow.addView(MotchiTheme.pillBadge(ctx, agentName.isEmpty() ? "Unassigned" : agentName, color, MotchiTheme.TEXT_PRIMARY, MotchiTheme.BG_PILL, MotchiTheme.BORDER_HAIRLINE));
      card.addView(roleRow, rLp);
     }
    }
    container.addView(card, cLp);
   }
  }

  // Section 2: Vertical Paper Plane Handoff Gallery
  TextView planesHdr = MotchiTheme.text(ctx, "PAPER PLANE HANDOFFS", 11f, MotchiTheme.TEXT_FAINT, true);
  planesHdr.setPadding(MotchiTheme.dp(ctx, 4), MotchiTheme.dp(ctx, 14), 0, MotchiTheme.dp(ctx, 8));
  container.addView(planesHdr);

  if (planes == null || planes.length() == 0) {
   LinearLayout empty = MotchiTheme.card(ctx);
   empty.addView(MotchiTheme.text(ctx, "No Paper Planes yet", 14f, MotchiTheme.TEXT_PRIMARY, true));
   TextView note = MotchiTheme.text(ctx, "When agents pass work or replies via Paper Plane on your Mac, each vertical handoff card will appear here.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
   note.setPadding(0, MotchiTheme.dp(ctx, 4), 0, 0);
   empty.addView(note);
   container.addView(empty);
  } else {
   DateFormat fmt = DateFormat.getTimeInstance(DateFormat.SHORT);
   for (int i = 0; i < planes.length(); i++) {
    JSONObject p = planes.optJSONObject(i);
    if (p == null) continue;
    boolean upward = "up".equalsIgnoreCase(p.optString("direction", "down"));
    String from = p.optString("from", "Agent");
    String to = p.optString("to", "Agent");
    String status = p.optString("status", "sent");
    String summary = p.optString("summary", "");
    double createdSec = p.optDouble("created", 0);
    String timeStr = createdSec > 0 ? fmt.format(new Date((long) (createdSec * 1000.0))) : "";

    LinearLayout card = MotchiTheme.card(ctx);
    LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    cLp.bottomMargin = MotchiTheme.dp(ctx, 10);

    // Header row: status + timestamp
    LinearLayout hdr = new LinearLayout(ctx);
    hdr.setOrientation(LinearLayout.HORIZONTAL);
    hdr.setGravity(Gravity.CENTER_VERTICAL);
    int stColor = "replied".equals(status) || "received".equals(status) ? MotchiTheme.ACCENT_EMERALD
     : "failed".equals(status) ? MotchiTheme.ACCENT_RED : MotchiTheme.ACCENT_CYAN;
    hdr.addView(MotchiTheme.pillBadge(ctx, upward ? "Reply · " + status : "Handoff · " + status, stColor, stColor, MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_HAIRLINE));
    View sp = new View(ctx);
    hdr.addView(sp, new LinearLayout.LayoutParams(0, 1, 1f));
    if (!timeStr.isEmpty()) {
     hdr.addView(MotchiTheme.mono(ctx, timeStr, 11f, MotchiTheme.TEXT_MUTED));
    }
    card.addView(hdr);

    // Gallery vertical flight corridor + sender/receiver nodes
    LinearLayout routeRow = new LinearLayout(ctx);
    routeRow.setOrientation(LinearLayout.HORIZONTAL);
    routeRow.setGravity(Gravity.CENTER_VERTICAL);
    LinearLayout.LayoutParams rrLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    rrLp.topMargin = MotchiTheme.dp(ctx, 10);

    PaperPlaneFlightView flight = new PaperPlaneFlightView(ctx, upward, stColor);
    LinearLayout.LayoutParams fLp = new LinearLayout.LayoutParams(MotchiTheme.dp(ctx, 28), MotchiTheme.dp(ctx, 56));
    fLp.rightMargin = MotchiTheme.dp(ctx, 10);
    routeRow.addView(flight, fLp);

    LinearLayout endpoints = new LinearLayout(ctx);
    endpoints.setOrientation(LinearLayout.VERTICAL);
    TextView topNode = MotchiTheme.text(ctx, (upward ? "To: " : "From: ") + from, 13f, MotchiTheme.TEXT_PRIMARY, true);
    topNode.setSingleLine(true);
    topNode.setEllipsize(TextUtils.TruncateAt.END);
    TextView midArrow = MotchiTheme.text(ctx, upward ? "↑ Returning up" : "↓ Dispatching down", 11f, stColor, false);
    midArrow.setPadding(0, MotchiTheme.dp(ctx, 4), 0, MotchiTheme.dp(ctx, 4));
    TextView botNode = MotchiTheme.text(ctx, (upward ? "From: " : "To: ") + to, 13f, MotchiTheme.TEXT_SECONDARY, true);
    botNode.setSingleLine(true);
    botNode.setEllipsize(TextUtils.TruncateAt.END);
    endpoints.addView(topNode);
    endpoints.addView(midArrow);
    endpoints.addView(botNode);
    routeRow.addView(endpoints, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
    card.addView(routeRow, rrLp);

    if (!summary.isEmpty()) {
     TextView sumTv = MotchiTheme.text(ctx, summary, 12.5f, MotchiTheme.TEXT_SECONDARY, false);
     sumTv.setMaxLines(3);
     sumTv.setEllipsize(TextUtils.TruncateAt.END);
     sumTv.setPadding(0, MotchiTheme.dp(ctx, 8), 0, 0);
     card.addView(sumTv);
    }

    container.addView(card, cLp);
   }
  }
 }

 private static int roleColor(String role) {
  String r = role.toLowerCase();
  if (r.contains("plan")) return MotchiTheme.ACCENT_VIOLET;
  if (r.contains("cod") || r.contains("build")) return MotchiTheme.ACCENT_COBALT;
  if (r.contains("review")) return MotchiTheme.ACCENT_YELLOW;
  if (r.contains("test") || r.contains("verif")) return MotchiTheme.ACCENT_EMERALD;
  return MotchiTheme.ACCENT_CYAN;
 }

 private static String capitalize(String s) {
  if (s == null || s.isEmpty()) return "";
  return Character.toUpperCase(s.charAt(0)) + s.substring(1);
 }

 /** Custom Canvas vertical paper-plane glyph flying smoothly up or down a subtle dashed track. */
 static final class PaperPlaneFlightView extends View {
  private final boolean upward;
  private final int accent;
  private final Paint railPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final Paint planePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final Path planePath = new Path();
  private float t = 0.5f;
  private ValueAnimator anim;

  PaperPlaneFlightView(Context ctx, boolean upward, int accent) {
   super(ctx);
   this.upward = upward;
   this.accent = accent;
   railPaint.setStyle(Paint.Style.STROKE);
   railPaint.setStrokeWidth(MotchiTheme.dp(ctx, 1.5f));
   railPaint.setColor(0x38FFFFFF);
   railPaint.setPathEffect(new DashPathEffect(new float[]{MotchiTheme.dp(ctx, 3f), MotchiTheme.dp(ctx, 3f)}, 0));
   planePaint.setStyle(Paint.Style.FILL);
   planePaint.setColor(accent);
  }

  @Override protected void onAttachedToWindow() {
   super.onAttachedToWindow();
   if (anim == null) {
    anim = ValueAnimator.ofFloat(0f, 1f);
    anim.setDuration(1900);
    anim.setRepeatCount(ValueAnimator.INFINITE);
    anim.setRepeatMode(ValueAnimator.RESTART);
    anim.setInterpolator(new AccelerateDecelerateInterpolator());
    anim.addUpdateListener(a -> {
     t = (float) a.getAnimatedValue();
     invalidate();
    });
    anim.start();
   }
  }

  @Override protected void onDetachedFromWindow() {
   if (anim != null) {
    anim.cancel();
    anim = null;
   }
   super.onDetachedFromWindow();
  }

  @Override protected void onDraw(Canvas canvas) {
   super.onDraw(canvas);
   float cx = getWidth() / 2f;
   float top = MotchiTheme.dp(getContext(), 6);
   float bot = getHeight() - MotchiTheme.dp(getContext(), 6);
   canvas.drawLine(cx, top, cx, bot, railPaint);

   float y = upward ? (bot - (bot - top) * t) : (top + (bot - top) * t);
   float sz = MotchiTheme.dp(getContext(), 6.5f);
   planePath.reset();
   if (upward) {
    planePath.moveTo(cx, y - sz);
    planePath.lineTo(cx - sz * 0.85f, y + sz * 0.8f);
    planePath.lineTo(cx, y + sz * 0.35f);
    planePath.lineTo(cx + sz * 0.85f, y + sz * 0.8f);
   } else {
    planePath.moveTo(cx, y + sz);
    planePath.lineTo(cx - sz * 0.85f, y - sz * 0.8f);
    planePath.lineTo(cx, y - sz * 0.35f);
    planePath.lineTo(cx + sz * 0.85f, y - sz * 0.8f);
   }
   planePath.close();
   int alpha = (int) Math.round(255 * Math.sin(Math.max(0.08, Math.min(0.92, t)) * Math.PI));
   planePaint.setColor(accent);
   planePaint.setAlpha(Math.max(90, alpha));
   canvas.drawPath(planePath, planePaint);
  }
 }
}
