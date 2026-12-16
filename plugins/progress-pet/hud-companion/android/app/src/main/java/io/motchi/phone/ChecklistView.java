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

/**
 * Checklist view (matches desktop Motchi Hub Checklist sidebar item).
 * Shows running project folders, checklist completion rings, and opens each folder's Group Chat on tap.
 */
final class ChecklistView {
 interface Listener {
  void onOpenProjectGroup(String projectId, String projectName, String groupThreadId);
  void onRefresh();
 }

 final ScrollView root;
 private final LinearLayout container;
 private final Listener listener;

 ChecklistView(Context ctx, Listener listener) {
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

 void render(Context ctx, JSONObject state) {
  container.removeAllViews();

  LinearLayout topRow = new LinearLayout(ctx);
  topRow.setOrientation(LinearLayout.HORIZONTAL);
  topRow.setGravity(Gravity.CENTER_VERTICAL);
  TextView title = MotchiTheme.text(ctx, "Project Checklists", 18f, MotchiTheme.TEXT_PRIMARY, true);
  topRow.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
  topRow.addView(MotchiTheme.actionButton(ctx, "↻ Refresh", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_CYAN, listener::onRefresh));
  container.addView(topRow);

  TextView sub = MotchiTheme.text(ctx, "Tap any project to open its Group Chat.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  sub.setPadding(0, MotchiTheme.dp(ctx, 3), 0, MotchiTheme.dp(ctx, 14));
  container.addView(sub);

  JSONArray folders = state != null ? state.optJSONArray("projectFolders") : null;
  if (folders == null || folders.length() == 0) {
   LinearLayout empty = MotchiTheme.card(ctx);
   empty.addView(MotchiTheme.text(ctx, "No projects tracked yet", 14f, MotchiTheme.TEXT_PRIMARY, true));
   TextView note = MotchiTheme.text(ctx, "Open a project in Motchi Hub on your Mac to track its checklist here.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
   note.setPadding(0, MotchiTheme.dp(ctx, 4), 0, 0);
   empty.addView(note);
   container.addView(empty);
   return;
  }

  for (int i = 0; i < folders.length(); i++) {
   JSONObject pf = folders.optJSONObject(i);
   if (pf == null) continue;
   String pid = pf.optString("id");
   String name = pf.optString("name", "Project");
   String gThread = pf.optString("groupThreadId", "project-group:" + pid);
   String status = pf.optString("status", "idle");
   int completed = pf.optInt("completed", 0);
   int total = pf.optInt("total", 0);
   int pct = pf.optInt("percent", 0);

   LinearLayout card = MotchiTheme.card(ctx);
   LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
   cLp.bottomMargin = MotchiTheme.dp(ctx, 10);
   card.setOnClickListener(v -> listener.onOpenProjectGroup(pid, name, gThread));

   LinearLayout row = new LinearLayout(ctx);
   row.setOrientation(LinearLayout.HORIZONTAL);
   row.setGravity(Gravity.CENTER_VERTICAL);

   MotchiTheme.QuotaRingView ring = new MotchiTheme.QuotaRingView(ctx, total > 0 ? pct : 0,
    "active".equals(status) ? MotchiTheme.ACCENT_VIOLET : MotchiTheme.ACCENT_EMERALD);
   LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(MotchiTheme.dp(ctx, 44), MotchiTheme.dp(ctx, 44));
   rLp.rightMargin = MotchiTheme.dp(ctx, 12);
   row.addView(ring, rLp);

   LinearLayout info = new LinearLayout(ctx);
   info.setOrientation(LinearLayout.VERTICAL);
   TextView nTv = MotchiTheme.text(ctx, name, 14.5f, MotchiTheme.TEXT_PRIMARY, true);
   nTv.setSingleLine(true);
   nTv.setEllipsize(TextUtils.TruncateAt.END);
   info.addView(nTv);
   String meta = total > 0 ? (completed + " / " + total + " tasks · " + status) : ("No checklist yet · " + status);
   info.addView(MotchiTheme.text(ctx, meta, 12f, "active".equals(status) ? MotchiTheme.ACCENT_EMERALD : MotchiTheme.TEXT_SECONDARY, false));
   row.addView(info, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

   Button openBtn = MotchiTheme.actionButton(ctx, "Group", MotchiTheme.BG_PILL_ACTIVE, MotchiTheme.BORDER_VIOLET, MotchiTheme.ACCENT_VIOLET, () -> listener.onOpenProjectGroup(pid, name, gThread));
   row.addView(openBtn);
   card.addView(row);
   container.addView(card, cLp);
  }
 }
}
