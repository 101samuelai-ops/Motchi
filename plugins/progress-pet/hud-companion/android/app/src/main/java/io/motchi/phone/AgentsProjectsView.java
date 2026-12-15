package io.motchi.phone;

import android.content.Context;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.List;

/**
 * Agents, Quotas & Projects tab: connected agents status, honest credit/limits,
 * and project progress cards with checklist rings and one-tap jump to chat.
 */
final class AgentsProjectsView {
 interface Listener {
  void onOpenChat(String chatId);
  void onRefresh();
 }

 final ScrollView root;
 private final LinearLayout container;
 private final Listener listener;

 AgentsProjectsView(Context ctx, Listener listener) {
  this.listener = listener;
  root = new ScrollView(ctx);
  root.setFillViewport(true);
  root.setBackgroundColor(MotchiTheme.BG_CANVAS);
  container = new LinearLayout(ctx);
  container.setOrientation(LinearLayout.VERTICAL);
  int p = MotchiTheme.dp(ctx, 14);
  container.setPadding(p, p, p, MotchiTheme.dp(ctx, 24));
  root.addView(container);
 }

 void render(Context ctx, JSONObject state, List<JSONObject> targets) {
  container.removeAllViews();

  LinearLayout topRow = new LinearLayout(ctx);
  topRow.setOrientation(LinearLayout.HORIZONTAL);
  topRow.setGravity(Gravity.CENTER_VERTICAL);
  TextView title = MotchiTheme.text(ctx, "Agents & Projects", 18f, MotchiTheme.TEXT_PRIMARY, true);
  topRow.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  Button refBtn = MotchiTheme.actionButton(ctx, "↻ Refresh", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_CYAN, listener::onRefresh);
  topRow.addView(refBtn);
  container.addView(topRow);

  TextView sub = MotchiTheme.text(ctx, "Connected assistants, usage limits, and live workspace progress.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  sub.setPadding(0, MotchiTheme.dp(ctx, 3), 0, MotchiTheme.dp(ctx, 14));
  container.addView(sub);

  // 1. Limits & Credit Card
  String limits = state != null ? state.optString("limits", "") : "";
  JSONObject credit = state != null ? state.optJSONObject("credit") : null;
  if (!limits.isEmpty() || (credit != null && credit.length() > 0)) {
   LinearLayout lCard = MotchiTheme.cardElevated(ctx, MotchiTheme.BORDER_SOFT);
   LinearLayout.LayoutParams lLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
   lLp.bottomMargin = MotchiTheme.dp(ctx, 12);
   lCard.addView(MotchiTheme.text(ctx, "Usage & Quotas", 14.5f, MotchiTheme.TEXT_PRIMARY, true));
   if (!limits.isEmpty()) {
    TextView lTv = MotchiTheme.text(ctx, limits, 12.5f, MotchiTheme.TEXT_SECONDARY, false);
    lTv.setPadding(0, MotchiTheme.dp(ctx, 6), 0, 0);
    lCard.addView(lTv);
   }
   if (credit != null && !credit.optString("notice", "").isEmpty()) {
    TextView cTv = MotchiTheme.text(ctx, credit.optString("provider", "Provider") + ": " + credit.optString("notice", ""), 12f, MotchiTheme.TEXT_MUTED, false);
    cTv.setPadding(0, MotchiTheme.dp(ctx, 6), 0, 0);
    lCard.addView(cTv);
   }
   container.addView(lCard, lLp);
  }

  // 2. Projects & Checklists
  TextView pHdr = MotchiTheme.text(ctx, "ACTIVE WORKSPACES", 11f, MotchiTheme.TEXT_FAINT, true);
  pHdr.setPadding(MotchiTheme.dp(ctx, 4), MotchiTheme.dp(ctx, 4), 0, MotchiTheme.dp(ctx, 8));
  container.addView(pHdr);

  JSONArray projects = state != null ? state.optJSONArray("projectsSummary") : null;
  if ((projects == null || projects.length() == 0) && (targets == null || targets.isEmpty())) {
   LinearLayout empty = MotchiTheme.card(ctx);
   empty.addView(MotchiTheme.text(ctx, "No active projects detected", 13.5f, MotchiTheme.TEXT_PRIMARY, true));
   TextView note = MotchiTheme.text(ctx, "Open an agent chat on your Mac to see real-time status and checklists here.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
   note.setPadding(0, MotchiTheme.dp(ctx, 4), 0, 0);
   empty.addView(note);
   container.addView(empty);
  } else {
   int count = projects != null && projects.length() > 0 ? projects.length() : targets.size();
   for (int i = 0; i < count; i++) {
    JSONObject item = (projects != null && projects.length() > 0) ? projects.optJSONObject(i) : targets.get(i);
    if (item == null) continue;
    String id = item.optString("id");
    String name = item.optString("title", "Workspace");
    String agent = item.optString("agent", "Agent");
    String status = item.optString("status", "idle");
    int pct = item.optInt("percent", -1);
    int total = item.optInt("total", 0);
    int completed = item.optInt("completed", 0);

    LinearLayout pCard = MotchiTheme.card(ctx);
    LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    cLp.bottomMargin = MotchiTheme.dp(ctx, 10);

    LinearLayout row = new LinearLayout(ctx);
    row.setOrientation(LinearLayout.HORIZONTAL);
    row.setGravity(Gravity.CENTER_VERTICAL);

    if (total > 0 && pct >= 0) {
     MotchiTheme.QuotaRingView ring = new MotchiTheme.QuotaRingView(ctx, pct,
      "active".equals(status) ? MotchiTheme.ACCENT_VIOLET : MotchiTheme.ACCENT_EMERALD);
     LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(MotchiTheme.dp(ctx, 44), MotchiTheme.dp(ctx, 44));
     rLp.rightMargin = MotchiTheme.dp(ctx, 12);
     row.addView(ring, rLp);
    }

    LinearLayout info = new LinearLayout(ctx);
    info.setOrientation(LinearLayout.VERTICAL);
    TextView nTv = MotchiTheme.text(ctx, name, 14.5f, MotchiTheme.TEXT_PRIMARY, true);
    nTv.setSingleLine(true);
    nTv.setEllipsize(TextUtils.TruncateAt.END);
    info.addView(nTv);
    String meta = agent + " · " + status + (total > 0 ? (" (" + completed + "/" + total + ")") : "");
    info.addView(MotchiTheme.text(ctx, meta, 12f, "active".equals(status) ? MotchiTheme.ACCENT_EMERALD : MotchiTheme.TEXT_SECONDARY, false));
    row.addView(info, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

    Button openBtn = MotchiTheme.actionButton(ctx, "Open", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.ACCENT_VIOLET, () -> listener.onOpenChat(id));
    row.addView(openBtn);
    pCard.addView(row);
    container.addView(pCard, cLp);
   }
  }

  // 3. Connected Agents Roster
  JSONArray agents = state != null ? state.optJSONArray("agents") : null;
  if (agents != null && agents.length() > 0) {
   TextView aHdr = MotchiTheme.text(ctx, "CONNECTED AGENTS", 11f, MotchiTheme.TEXT_FAINT, true);
   aHdr.setPadding(MotchiTheme.dp(ctx, 4), MotchiTheme.dp(ctx, 10), 0, MotchiTheme.dp(ctx, 8));
   container.addView(aHdr);

   LinearLayout agentsCard = MotchiTheme.card(ctx);
   for (int i = 0; i < agents.length(); i++) {
    JSONObject ag = agents.optJSONObject(i);
    if (ag == null) continue;
    boolean ready = ag.optBoolean("ready", false);
    if (i > 0) {
     LinearLayout.LayoutParams dLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, MotchiTheme.dp(ctx, 1)));
     dLp.topMargin = MotchiTheme.dp(ctx, 8);
     dLp.bottomMargin = MotchiTheme.dp(ctx, 8);
     View div = MotchiTheme.divider(ctx);
     agentsCard.addView(div, dLp);
    }
    LinearLayout row = new LinearLayout(ctx);
    row.setOrientation(LinearLayout.HORIZONTAL);
    row.setGravity(Gravity.CENTER_VERTICAL);
    TextView nameTv = MotchiTheme.text(ctx, ag.optString("name", "Agent"), 13.5f, ready ? MotchiTheme.TEXT_PRIMARY : MotchiTheme.TEXT_SECONDARY, ready);
    row.addView(nameTv, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
    String badgeText = ready ? ag.optString("method", "ready") : "not connected";
    row.addView(MotchiTheme.pillBadge(ctx, badgeText,
     ready ? MotchiTheme.ACCENT_EMERALD : MotchiTheme.TEXT_MUTED,
     ready ? MotchiTheme.ACCENT_EMERALD : MotchiTheme.TEXT_MUTED,
     MotchiTheme.BG_SURFACE,
     MotchiTheme.BORDER_HAIRLINE));
    agentsCard.addView(row);
   }
   container.addView(agentsCard);
  }
 }
}
