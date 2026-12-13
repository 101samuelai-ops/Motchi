package io.motchi.phone;

import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Dark Motchi Hub palette, rounded surfaces, and context-usage ring. */
final class MotchiTheme {
 static final int BG_STAGE = 0xFF050608;
 static final int BG_CANVAS = 0xFF090A0D;
 static final int BG_ELEV = 0xFF0E1015;
 static final int BG_SURFACE = 0xFF12141A;
 static final int BG_CARD = 0xFF151821;
 static final int BG_INPUT = 0xFF10131A;
 static final int BG_BUBBLE_AGENT = 0xFF13161F;
 static final int BG_BUBBLE_USER = 0xFF1E2236;
 static final int BG_PILL = 0xFF181B24;
 static final int BG_PILL_ACTIVE = 0xFF231F36;
 static final int SCRIM = 0xB8030407;

 static final int BORDER_HAIRLINE = 0x16FFFFFF;
 static final int BORDER_SOFT = 0x26FFFFFF;
 static final int BORDER_VIOLET = 0x80A78BFA;
 static final int BORDER_EMERALD = 0x6634D399;
 static final int BORDER_YELLOW = 0x66FBBF24;
 static final int BORDER_RED = 0x77FB7185;

 static final int TEXT_PRIMARY = 0xFFF2F3F6;
 static final int TEXT_SECONDARY = 0xFFA1A6B3;
 static final int TEXT_MUTED = 0xFF666C7A;
 static final int TEXT_FAINT = 0xFF4B5160;

 static final int ACCENT_EMERALD = 0xFF34D399;
 static final int ACCENT_YELLOW = 0xFFFBBF24;
 static final int ACCENT_RED = 0xFFFB7185;
 static final int ACCENT_COBALT = 0xFF60A5FA;
 static final int ACCENT_VIOLET = 0xFFA78BFA;
 static final int ACCENT_CYAN = 0xFF22D3EE;

 static final int BANNER_WARN_BG = 0xFF231C0F;
 static final int BANNER_ERR_BG = 0xFF251218;
 static final int BANNER_OK_BG = 0xFF0F211B;
 static final int BANNER_INFO_BG = 0xFF141826;

 private MotchiTheme() {}

 static int dp(Context ctx, float value) {
  return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, ctx.getResources().getDisplayMetrics()));
 }

 static GradientDrawable rounded(Context ctx, int fill, int stroke, float strokeDp, float radiusDp) {
  GradientDrawable d = new GradientDrawable();
  d.setColor(fill);
  d.setCornerRadius(dp(ctx, radiusDp));
  if (stroke != 0 && strokeDp > 0f) {
   d.setStroke(Math.max(1, dp(ctx, strokeDp)), stroke);
  }
  return d;
 }

 static GradientDrawable pill(Context ctx, int fill, int stroke, float strokeDp) {
  return rounded(ctx, fill, stroke, strokeDp, 999f);
 }

 static GradientDrawable circle(Context ctx, int fill, int stroke, float strokeDp) {
  GradientDrawable d = new GradientDrawable();
  d.setShape(GradientDrawable.OVAL);
  d.setColor(fill);
  if (stroke != 0 && strokeDp > 0f) {
   d.setStroke(Math.max(1, dp(ctx, strokeDp)), stroke);
  }
  return d;
 }

 static GradientDrawable brandOrb(Context ctx) {
  GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.TL_BR, new int[]{ACCENT_VIOLET, ACCENT_COBALT});
  d.setShape(GradientDrawable.OVAL);
  return d;
 }

 static TextView text(Context ctx, String value, float sp, int color, boolean bold) {
  TextView tv = new TextView(ctx);
  tv.setText(value);
  tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
  tv.setTextColor(color);
  tv.setTypeface(Typeface.SANS_SERIF, bold ? Typeface.BOLD : Typeface.NORMAL);
  return tv;
 }

 static TextView mono(Context ctx, String value, float sp, int color) {
  TextView tv = new TextView(ctx);
  tv.setText(value);
  tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
  tv.setTextColor(color);
  tv.setTypeface(Typeface.MONOSPACE);
  return tv;
 }

 static Button actionButton(Context ctx, String label, int fill, int stroke, int textColor, Runnable onClick) {
  Button b = new Button(ctx);
  b.setText(label);
  b.setAllCaps(false);
  b.setTextColor(textColor);
  b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
  b.setTypeface(Typeface.SANS_SERIF, Typeface.BOLD);
  b.setBackground(rounded(ctx, fill, stroke, 1f, 10f));
  int h = dp(ctx, 14);
  int v = dp(ctx, 10);
  b.setPadding(h, v, h, v);
  b.setMinHeight(dp(ctx, 44));
  b.setMinimumHeight(dp(ctx, 44));
  b.setMinWidth(dp(ctx, 44));
  b.setMinimumWidth(dp(ctx, 44));
  b.setGravity(Gravity.CENTER);
  b.setOnClickListener(w -> onClick.run());
  return b;
 }

 static LinearLayout card(Context ctx) {
  LinearLayout box = new LinearLayout(ctx);
  box.setOrientation(LinearLayout.VERTICAL);
  box.setBackground(rounded(ctx, BG_CARD, BORDER_HAIRLINE, 1f, 14f));
  int p = dp(ctx, 14);
  box.setPadding(p, p, p, p);
  return box;
 }

 static View divider(Context ctx) {
  View v = new View(ctx);
  v.setBackgroundColor(BORDER_HAIRLINE);
  v.setLayoutParams(new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(ctx, 1))));
  return v;
 }

 /** Compact context-usage ring (green <=30%, yellow 30-60%, red 60-100%, dashed neutral when unknown). */
 static final class ContextRingView extends View {
  private final int percent; // -1 means unknown
  private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final Paint arc = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final RectF oval = new RectF();

  ContextRingView(Context ctx, int percent) {
   super(ctx);
   this.percent = percent;
   float stroke = dp(ctx, 2.2f);
   track.setStyle(Paint.Style.STROKE);
   track.setStrokeWidth(stroke);
   track.setColor(0x33FFFFFF);
   if (percent < 0) {
    track.setPathEffect(new DashPathEffect(new float[]{dp(ctx, 2.5f), dp(ctx, 2.5f)}, 0));
   }
   arc.setStyle(Paint.Style.STROKE);
   arc.setStrokeCap(Paint.Cap.ROUND);
   arc.setStrokeWidth(stroke);
   setContentDescription(percent < 0 ? "Context usage unavailable" : ("Context usage " + Math.min(100, percent) + " percent"));
  }

  @Override protected void onDraw(Canvas canvas) {
   super.onDraw(canvas);
   float pad = track.getStrokeWidth();
   oval.set(pad, pad, getWidth() - pad, getHeight() - pad);
   canvas.drawOval(oval, track);
   if (percent <= 0) return;
   int clamped = Math.min(100, percent);
   float start = -90f;
   int p1 = Math.min(clamped, 30);
   if (p1 > 0) {
    arc.setColor(ACCENT_EMERALD);
    canvas.drawArc(oval, start, p1 * 3.6f, false, arc);
   }
   if (clamped > 30) {
    int p2 = Math.min(clamped, 60) - 30;
    arc.setColor(ACCENT_YELLOW);
    canvas.drawArc(oval, start + 30 * 3.6f, p2 * 3.6f, false, arc);
   }
   if (clamped > 60) {
    int p3 = clamped - 60;
    arc.setColor(ACCENT_RED);
    canvas.drawArc(oval, start + 60 * 3.6f, p3 * 3.6f, false, arc);
   }
  }
 }
}
