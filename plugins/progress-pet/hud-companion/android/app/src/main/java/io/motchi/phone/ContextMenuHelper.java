package io.motchi.phone;

import android.app.AlertDialog;
import android.app.Dialog;
import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Dark graphite floating context menu matching Motchi Hub desktop right-click menu:
 * Rename · Pin · Mark Unread | Copy > · Fork > · Split > | Archive · Delete
 */
final class ContextMenuHelper {
 interface Listener {
  void onRename();
  void onTogglePin();
  void onToggleUnread();
  void onCopy(String mode);   // "transcript" | "title" | "id"
  void onFork(boolean toProject);
  void onSplit(boolean sideBySide);
  void onArchive();
  void onDelete();
 }

 private ContextMenuHelper() {}

 static void show(Context ctx, String title, boolean pinned, boolean unread, boolean isTablet, Listener listener) {
  Dialog dialog = new Dialog(ctx);
  dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

  LinearLayout card = new LinearLayout(ctx);
  card.setOrientation(LinearLayout.VERTICAL);
  card.setBackground(MotchiTheme.rounded(ctx, 0xFF14161D, 0x2EFFFFFF, 1f, 16f));
  int pad = MotchiTheme.dp(ctx, 8);
  card.setPadding(pad, pad, pad, pad);

  TextView hdr = MotchiTheme.text(ctx, title, 12f, MotchiTheme.TEXT_MUTED, true);
  hdr.setSingleLine(true);
  hdr.setPadding(MotchiTheme.dp(ctx, 12), MotchiTheme.dp(ctx, 6), MotchiTheme.dp(ctx, 12), MotchiTheme.dp(ctx, 8));
  card.addView(hdr);

  // Group 1: Rename, Pin, Mark Unread
  card.addView(menuRow(ctx, "✎", "Rename", false, MotchiTheme.TEXT_PRIMARY, () -> { dialog.dismiss(); listener.onRename(); }));
  card.addView(menuRow(ctx, "📌", pinned ? "Unpin" : "Pin", false, MotchiTheme.TEXT_PRIMARY, () -> { dialog.dismiss(); listener.onTogglePin(); }));
  card.addView(menuRow(ctx, "●", unread ? "Mark Read" : "Mark Unread", false, MotchiTheme.TEXT_PRIMARY, () -> { dialog.dismiss(); listener.onToggleUnread(); }));

  card.addView(menuDivider(ctx));

  // Group 2: Copy >, Fork >, Split >
  card.addView(menuRow(ctx, "❐", "Copy", true, MotchiTheme.TEXT_PRIMARY, () -> {
   dialog.dismiss();
   new AlertDialog.Builder(ctx)
    .setTitle("Copy")
    .setItems(new String[]{"Copy chat transcript", "Copy title", "Copy thread ID / path"}, (d, which) -> {
     listener.onCopy(which == 0 ? "transcript" : which == 1 ? "title" : "id");
    }).show();
  }));
  card.addView(menuRow(ctx, "⑂", "Fork", true, MotchiTheme.TEXT_PRIMARY, () -> {
   dialog.dismiss();
   new AlertDialog.Builder(ctx)
    .setTitle("Fork")
    .setItems(new String[]{"Branch keeping history", "Fork into another project…"}, (d, which) -> listener.onFork(which == 1))
    .show();
  }));
  card.addView(menuRow(ctx, "⊞", "Split", true, MotchiTheme.TEXT_PRIMARY, () -> {
   dialog.dismiss();
   String second = isTablet ? "Open split side-by-side" : "Open quick-toggle split pair";
   new AlertDialog.Builder(ctx)
    .setTitle("Split")
    .setItems(new String[]{"New linked thread in same project", second}, (d, which) -> listener.onSplit(which == 1))
    .show();
  }));

  card.addView(menuDivider(ctx));

  // Group 3: Archive, Delete
  card.addView(menuRow(ctx, "⬇", "Archive", false, MotchiTheme.TEXT_PRIMARY, () -> { dialog.dismiss(); listener.onArchive(); }));
  card.addView(menuRow(ctx, "🗑", "Delete", false, MotchiTheme.ACCENT_RED, () -> { dialog.dismiss(); listener.onDelete(); }));

  dialog.setContentView(card);
  Window w = dialog.getWindow();
  if (w != null) {
   w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
   w.setLayout(MotchiTheme.dp(ctx, 276), ViewGroup.LayoutParams.WRAP_CONTENT);
   w.setGravity(Gravity.CENTER);
  }
  dialog.show();
 }

 private static View menuRow(Context ctx, String icon, String label, boolean hasSubmenu, int textColor, Runnable onClick) {
  LinearLayout row = new LinearLayout(ctx);
  row.setOrientation(LinearLayout.HORIZONTAL);
  row.setGravity(Gravity.CENTER_VERTICAL);
  row.setBackground(MotchiTheme.rounded(ctx, 0x00000000, 0, 0f, 10f));
  int hp = MotchiTheme.dp(ctx, 12), vp = MotchiTheme.dp(ctx, 11);
  row.setPadding(hp, vp, hp, vp);
  row.setMinimumHeight(MotchiTheme.dp(ctx, 44));
  row.setOnClickListener(v -> onClick.run());

  TextView ic = MotchiTheme.text(ctx, icon, 14.5f, textColor == MotchiTheme.ACCENT_RED ? MotchiTheme.ACCENT_RED : MotchiTheme.TEXT_SECONDARY, false);
  LinearLayout.LayoutParams icLp = new LinearLayout.LayoutParams(MotchiTheme.dp(ctx, 26), ViewGroup.LayoutParams.WRAP_CONTENT);
  row.addView(ic, icLp);

  TextView lb = MotchiTheme.text(ctx, label, 14.5f, textColor, false);
  row.addView(lb, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

  if (hasSubmenu) {
   row.addView(MotchiTheme.text(ctx, "›", 16f, MotchiTheme.TEXT_MUTED, false));
  }
  return row;
 }

 private static View menuDivider(Context ctx) {
  View v = new View(ctx);
  v.setBackgroundColor(0x1CFFFFFF);
  LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, MotchiTheme.dp(ctx, 1)));
  lp.topMargin = MotchiTheme.dp(ctx, 5);
  lp.bottomMargin = MotchiTheme.dp(ctx, 5);
  v.setLayoutParams(lp);
  return v;
 }
}
