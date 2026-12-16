package io.motchi.phone;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.animation.LinearInterpolator;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Three-layer design tokens (matching desktop antigravity-chat.css) and crisp iOS-grade components.
 */
final class MotchiTheme {
 // Layer 1: Primitive palette (near-black graphite + restrained multicolor accents)
 static final int BG_STAGE = 0xFF050608;
 static final int BG_CANVAS = 0xFF090A0D;
 static final int BG_ELEV = 0xFF0E1015;
 static final int BG_SURFACE = 0xFF12141A;
 static final int BG_CARD = 0xFF151821;
 static final int BG_CARD_ELEV = 0xFF1A1E2B;
 static final int BG_INPUT = 0xFF10131A;
 static final int BG_BUBBLE_AGENT = 0xFF13161F;
 static final int BG_BUBBLE_USER = 0xFF20253B;
 static final int BG_PILL = 0xFF181B24;
 static final int BG_PILL_ACTIVE = 0xFF25203A;
 static final int SCRIM = 0xB8030407;

 static final int BORDER_HAIRLINE = 0x16FFFFFF;
 static final int BORDER_SOFT = 0x26FFFFFF;
 static final int BORDER_VIOLET = 0x88A78BFA;
 static final int BORDER_EMERALD = 0x6634D399;
 static final int BORDER_YELLOW = 0x66FBBF24;
 static final int BORDER_RED = 0x77FB7185;
 static final int BORDER_CYAN = 0x6622D3EE;

 static final int TEXT_PRIMARY = 0xFFF2F3F6;
 static final int TEXT_SECONDARY = 0xFFA1A6B3;
 static final int TEXT_MUTED = 0xFF6E7484;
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
  GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
   new int[]{ACCENT_VIOLET, ACCENT_COBALT, ACCENT_CYAN});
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
  b.setBackground(rounded(ctx, fill, stroke, 1f, 12f));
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
  box.setBackground(rounded(ctx, BG_CARD, BORDER_HAIRLINE, 1f, 16f));
  int p = dp(ctx, 15);
  box.setPadding(p, p, p, p);
  return box;
 }

 static LinearLayout cardElevated(Context ctx, int strokeColor) {
  LinearLayout box = new LinearLayout(ctx);
  box.setOrientation(LinearLayout.VERTICAL);
  box.setBackground(rounded(ctx, BG_CARD_ELEV, strokeColor, 1f, 16f));
  int p = dp(ctx, 15);
  box.setPadding(p, p, p, p);
  return box;
 }

 static LinearLayout pillBadge(Context ctx, String label, int dotColor, int textColor, int bgColor, int strokeColor) {
  LinearLayout row = new LinearLayout(ctx);
  row.setOrientation(LinearLayout.HORIZONTAL);
  row.setGravity(Gravity.CENTER_VERTICAL);
  row.setBackground(pill(ctx, bgColor, strokeColor, 1f));
  row.setPadding(dp(ctx, 9), dp(ctx, 4), dp(ctx, 10), dp(ctx, 4));
  if (dotColor != 0) {
   View dot = new View(ctx);
   dot.setBackground(circle(ctx, dotColor, 0, 0));
   LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(dp(ctx, 6), dp(ctx, 6));
   dlp.rightMargin = dp(ctx, 6);
   row.addView(dot, dlp);
  }
  TextView tv = text(ctx, label, 11f, textColor, true);
  tv.setSingleLine(true);
  tv.setEllipsize(TextUtils.TruncateAt.END);
  row.addView(tv);
  return row;
 }

 static View divider(Context ctx) {
  View v = new View(ctx);
  v.setBackgroundColor(BORDER_HAIRLINE);
  v.setLayoutParams(new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(ctx, 1))));
  return v;
 }

 /** Compact context-usage ring with small percentage centered inside (matches desktop WorkbenchNavigation.tsx). */
 static final class ContextRingView extends View {
  private final int percent; // -1 means unknown
  private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final Paint arc = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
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
   int color = percent < 0 ? TEXT_MUTED : (percent > 60 ? ACCENT_RED : (percent > 30 ? ACCENT_YELLOW : ACCENT_EMERALD));
   arc.setColor(color);
   textPaint.setColor(color);
   textPaint.setTextAlign(Paint.Align.CENTER);
   textPaint.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
   textPaint.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 8.5f, ctx.getResources().getDisplayMetrics()));
  }

  @Override protected void onDraw(Canvas canvas) {
   super.onDraw(canvas);
   float pad = dp(getContext(), 2.5f);
   oval.set(pad, pad, getWidth() - pad, getHeight() - pad);
   canvas.drawOval(oval, track);
   if (percent > 0) {
    float sweep = Math.max(8f, Math.min(100, percent) * 3.6f);
    canvas.drawArc(oval, -90f, sweep, false, arc);
   }
   String lbl = percent < 0 ? "?" : (Math.min(100, percent) + "%");
   Paint.FontMetrics fm = textPaint.getFontMetrics();
   float y = getHeight() / 2f - (fm.ascent + fm.descent) / 2f;
   canvas.drawText(lbl, getWidth() / 2f, y, textPaint);
  }
 }

 /** Progress ring with percentage inside for Agents/Projects cards. */
 static final class QuotaRingView extends View {
  private final int percent;
  private final int accent;
  private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final Paint arc = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final Paint labelPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
  private final RectF oval = new RectF();

  QuotaRingView(Context ctx, int percent, int accentColor) {
   super(ctx);
   this.percent = Math.max(0, Math.min(100, percent));
   this.accent = accentColor;
   float stroke = dp(ctx, 4f);
   track.setStyle(Paint.Style.STROKE);
   track.setStrokeWidth(stroke);
   track.setColor(0x28FFFFFF);
   arc.setStyle(Paint.Style.STROKE);
   arc.setStrokeCap(Paint.Cap.ROUND);
   arc.setStrokeWidth(stroke);
   arc.setColor(accent);
   labelPaint.setColor(TEXT_PRIMARY);
   labelPaint.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 11f, ctx.getResources().getDisplayMetrics()));
   labelPaint.setTextAlign(Paint.Align.CENTER);
   labelPaint.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
  }

  @Override protected void onDraw(Canvas canvas) {
   super.onDraw(canvas);
   float pad = dp(getContext(), 4.5f);
   oval.set(pad, pad, getWidth() - pad, getHeight() - pad);
   canvas.drawOval(oval, track);
   canvas.drawArc(oval, -90f, Math.max(8f, percent * 3.6f), false, arc);
   Paint.FontMetrics fm = labelPaint.getFontMetrics();
   float y = getHeight() / 2f - (fm.ascent + fm.descent) / 2f;
   canvas.drawText(percent + "%", getWidth() / 2f, y, labelPaint);
  }
 }

 /** Subtle pulsing three-dot typing indicator while waiting on a live answer. */
 static final class TypingPulseView extends View {
  private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
  private float phase = 0f;
  private ValueAnimator animator;

  TypingPulseView(Context ctx) {
   super(ctx);
   paint.setColor(ACCENT_VIOLET);
  }

  @Override protected void onAttachedToWindow() {
   super.onAttachedToWindow();
   if (animator == null) {
    animator = ValueAnimator.ofFloat(0f, (float) (Math.PI * 2.0));
    animator.setDuration(1100);
    animator.setRepeatCount(ValueAnimator.INFINITE);
    animator.setInterpolator(new LinearInterpolator());
    animator.addUpdateListener(a -> {
     phase = (float) a.getAnimatedValue();
     invalidate();
    });
    animator.start();
   }
  }

  @Override protected void onDetachedFromWindow() {
   if (animator != null) {
    animator.cancel();
    animator = null;
   }
   super.onDetachedFromWindow();
  }

  @Override protected void onDraw(Canvas canvas) {
   super.onDraw(canvas);
   float r = dp(getContext(), 3.2f);
   float gap = dp(getContext(), 11f);
   float cy = getHeight() / 2f;
   float startX = (getWidth() - gap * 2f) / 2f;
   for (int i = 0; i < 3; i++) {
    float wave = (float) Math.sin(phase - i * 0.9f);
    int alpha = Math.round(90 + (wave * 0.5f + 0.5f) * 165);
    paint.setAlpha(alpha);
    canvas.drawCircle(startX + i * gap, cy - Math.max(0f, wave) * dp(getContext(), 2.2f), r, paint);
   }
  }
 }
}
