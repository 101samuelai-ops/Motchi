package io.motchi.phone;

import android.content.Context;
import android.graphics.Typeface;
import android.os.Build;
import android.text.InputFilter;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Dedicated fullscreen Login Gate (live QR scan to get relay URL + 6-digit PIN to confirm + optional Change server). */
final class LoginGateView {
 interface Listener {
  void onRedeemCode(String code);
  void onScanQr();
  void onPickQrPhoto();
  void onApprovePair();
  void onChangeServer(String url);
  void onCheckUpdate();
 }

 final ScrollView root;
 final EditText pairCodeInput;
 final EditText deviceNameInput;
 final EditText serverUrlInput;
 final Button pairCodeBtn;
 final TextView serverStatusText;
 final LinearLayout changeServerBox;
 final LinearLayout invitePreviewCard;
 final TextView invitePreviewBody;
 final TextView pairingFeedback;
 final Button approvePairBtn;

 LoginGateView(Context ctx, String versionLabel, Listener listener) {
  root = new ScrollView(ctx);
  root.setFillViewport(true);
  root.setBackgroundColor(MotchiTheme.BG_CANVAS);

  LinearLayout col = new LinearLayout(ctx);
  col.setOrientation(LinearLayout.VERTICAL);
  int pad = MotchiTheme.dp(ctx, 18);
  col.setPadding(pad, MotchiTheme.dp(ctx, 26), pad, MotchiTheme.dp(ctx, 28));

  // Centered brand header matching desktop Motchi Hub
  LinearLayout hero = new LinearLayout(ctx);
  hero.setOrientation(LinearLayout.VERTICAL);
  hero.setGravity(Gravity.CENTER_HORIZONTAL);
  hero.setPadding(0, MotchiTheme.dp(ctx, 6), 0, MotchiTheme.dp(ctx, 18));

  View orb = new View(ctx);
  orb.setBackground(MotchiTheme.brandOrb(ctx));
  LinearLayout.LayoutParams orbLp = new LinearLayout.LayoutParams(MotchiTheme.dp(ctx, 52), MotchiTheme.dp(ctx, 52));
  orbLp.bottomMargin = MotchiTheme.dp(ctx, 12);
  hero.addView(orb, orbLp);

  TextView title = MotchiTheme.text(ctx, "Motchi Hub", 24f, MotchiTheme.TEXT_PRIMARY, true);
  hero.addView(title);
  TextView sub = MotchiTheme.text(ctx, "Connect your phone to your desktop session", 13.5f, MotchiTheme.TEXT_SECONDARY, false);
  sub.setPadding(0, MotchiTheme.dp(ctx, 4), 0, 0);
  hero.addView(sub);
  col.addView(hero);

  // Primary pairing card
  LinearLayout card = MotchiTheme.cardElevated(ctx, MotchiTheme.BORDER_SOFT);
  int ip = MotchiTheme.dp(ctx, 13);

  card.addView(MotchiTheme.text(ctx, "1. Scan desktop QR", 14.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView qrHint = MotchiTheme.text(ctx, "Scan the QR code from Motchi Hub on any desktop OS to get the relay server.", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  qrHint.setPadding(0, MotchiTheme.dp(ctx, 3), 0, MotchiTheme.dp(ctx, 10));
  card.addView(qrHint);

  LinearLayout qrRow = new LinearLayout(ctx);
  qrRow.setOrientation(LinearLayout.HORIZONTAL);
  Button scanBtn = MotchiTheme.actionButton(ctx, "Scan QR code", MotchiTheme.ACCENT_VIOLET, 0, 0xFF090A0D, listener::onScanQr);
  Button photoBtn = MotchiTheme.actionButton(ctx, "QR photo", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY, listener::onPickQrPhoto);
  LinearLayout.LayoutParams q1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.4f);
  LinearLayout.LayoutParams q2 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
  q2.leftMargin = MotchiTheme.dp(ctx, 10);
  qrRow.addView(scanBtn, q1);
  qrRow.addView(photoBtn, q2);
  card.addView(qrRow);

  serverStatusText = MotchiTheme.text(ctx, "", 12f, MotchiTheme.TEXT_MUTED, false);
  serverStatusText.setPadding(0, MotchiTheme.dp(ctx, 8), 0, MotchiTheme.dp(ctx, 6));
  card.addView(serverStatusText);

  View stepDivider = MotchiTheme.divider(ctx);
  LinearLayout.LayoutParams divLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, MotchiTheme.dp(ctx, 1)));
  divLp.topMargin = MotchiTheme.dp(ctx, 8);
  divLp.bottomMargin = MotchiTheme.dp(ctx, 12);
  card.addView(stepDivider, divLp);

  card.addView(MotchiTheme.text(ctx, "2. Confirm with 6-digit PIN", 14.5f, MotchiTheme.TEXT_PRIMARY, true));
  TextView codeHint = MotchiTheme.text(ctx, "Enter the 6-digit PIN shown in Device Connection (5-min expiry).", 12.5f, MotchiTheme.TEXT_SECONDARY, false);
  codeHint.setPadding(0, MotchiTheme.dp(ctx, 3), 0, MotchiTheme.dp(ctx, 10));
  card.addView(codeHint);

  pairCodeInput = new EditText(ctx);
  pairCodeInput.setHint("123 456");
  pairCodeInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  pairCodeInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  pairCodeInput.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
  pairCodeInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f);
  pairCodeInput.setGravity(Gravity.CENTER);
  pairCodeInput.setSingleLine(true);
  pairCodeInput.setInputType(InputType.TYPE_CLASS_NUMBER);
  pairCodeInput.setFilters(new InputFilter[]{new InputFilter.LengthFilter(11)});
  pairCodeInput.setBackground(MotchiTheme.rounded(ctx, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_SOFT, 1f, 12f));
  pairCodeInput.setPadding(ip, MotchiTheme.dp(ctx, 14), ip, MotchiTheme.dp(ctx, 14));
  pairCodeInput.setContentDescription("6-digit PIN");
  card.addView(pairCodeInput);

  pairCodeBtn = MotchiTheme.actionButton(ctx, "Confirm & Sign In", MotchiTheme.ACCENT_EMERALD, 0, 0xFF090A0D,
   () -> listener.onRedeemCode(pairCodeInput.getText().toString()));
  LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  btnLp.topMargin = MotchiTheme.dp(ctx, 10);
  card.addView(pairCodeBtn, btnLp);

  TextView nameLbl = MotchiTheme.text(ctx, "Device name", 12f, MotchiTheme.TEXT_SECONDARY, false);
  nameLbl.setPadding(0, MotchiTheme.dp(ctx, 14), 0, MotchiTheme.dp(ctx, 6));
  card.addView(nameLbl);

  deviceNameInput = new EditText(ctx);
  deviceNameInput.setText(Build.MODEL != null && !Build.MODEL.isEmpty() ? Build.MODEL : "Android Phone");
  deviceNameInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  deviceNameInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  deviceNameInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
  deviceNameInput.setSingleLine(true);
  deviceNameInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
  deviceNameInput.setBackground(MotchiTheme.rounded(ctx, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_HAIRLINE, 1f, 10f));
  deviceNameInput.setPadding(ip, MotchiTheme.dp(ctx, 10), ip, MotchiTheme.dp(ctx, 10));
  deviceNameInput.setContentDescription("Device name");
  card.addView(deviceNameInput);

  pairingFeedback = MotchiTheme.text(ctx, "", 12.5f, MotchiTheme.ACCENT_YELLOW, false);
  pairingFeedback.setPadding(0, MotchiTheme.dp(ctx, 10), 0, 0);
  pairingFeedback.setVisibility(View.GONE);
  card.addView(pairingFeedback);

  invitePreviewCard = new LinearLayout(ctx);
  invitePreviewCard.setOrientation(LinearLayout.VERTICAL);
  invitePreviewCard.setBackground(MotchiTheme.rounded(ctx, MotchiTheme.BANNER_OK_BG, MotchiTheme.BORDER_EMERALD, 1f, 14f));
  invitePreviewCard.setPadding(ip, ip, ip, ip);
  LinearLayout.LayoutParams prevLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  prevLp.topMargin = MotchiTheme.dp(ctx, 12);
  invitePreviewCard.setVisibility(View.GONE);

  invitePreviewCard.addView(MotchiTheme.text(ctx, "Host verified — confirm pairing", 13.5f, MotchiTheme.ACCENT_EMERALD, true));
  invitePreviewBody = MotchiTheme.mono(ctx, "", 11.5f, MotchiTheme.TEXT_PRIMARY);
  invitePreviewBody.setPadding(0, MotchiTheme.dp(ctx, 8), 0, MotchiTheme.dp(ctx, 10));
  invitePreviewCard.addView(invitePreviewBody);

  approvePairBtn = MotchiTheme.actionButton(ctx, "Approve & Connect", MotchiTheme.ACCENT_EMERALD, 0, 0xFF090A0D, listener::onApprovePair);
  invitePreviewCard.addView(approvePairBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
  card.addView(invitePreviewCard, prevLp);

  // Small collapsible "Change server" link
  TextView changeServerToggle = MotchiTheme.text(ctx, "Change server", 12f, MotchiTheme.ACCENT_COBALT, false);
  changeServerToggle.setPadding(0, MotchiTheme.dp(ctx, 12), 0, MotchiTheme.dp(ctx, 4));
  card.addView(changeServerToggle);

  changeServerBox = new LinearLayout(ctx);
  changeServerBox.setOrientation(LinearLayout.HORIZONTAL);
  changeServerBox.setVisibility(View.GONE);
  serverUrlInput = new EditText(ctx);
  serverUrlInput.setHint("https://your-relay-server");
  serverUrlInput.setHintTextColor(MotchiTheme.TEXT_MUTED);
  serverUrlInput.setTextColor(MotchiTheme.TEXT_PRIMARY);
  serverUrlInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
  serverUrlInput.setSingleLine(true);
  serverUrlInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
  serverUrlInput.setBackground(MotchiTheme.rounded(ctx, MotchiTheme.BG_INPUT, MotchiTheme.BORDER_HAIRLINE, 1f, 10f));
  serverUrlInput.setPadding(ip, MotchiTheme.dp(ctx, 8), ip, MotchiTheme.dp(ctx, 8));
  Button saveServerBtn = MotchiTheme.actionButton(ctx, "Save", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.TEXT_PRIMARY,
   () -> listener.onChangeServer(serverUrlInput.getText().toString()));
  LinearLayout.LayoutParams sInLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
  LinearLayout.LayoutParams sBtnLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  sBtnLp.leftMargin = MotchiTheme.dp(ctx, 8);
  changeServerBox.addView(serverUrlInput, sInLp);
  changeServerBox.addView(saveServerBtn, sBtnLp);
  card.addView(changeServerBox);
  changeServerToggle.setOnClickListener(v ->
   changeServerBox.setVisibility(changeServerBox.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE));

  col.addView(card);

  // Update footer
  LinearLayout foot = MotchiTheme.card(ctx);
  LinearLayout.LayoutParams fLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  fLp.topMargin = MotchiTheme.dp(ctx, 14);
  foot.addView(MotchiTheme.text(ctx, "Motchi Phone · " + versionLabel, 12.5f, MotchiTheme.TEXT_SECONDARY, false));
  Button updBtn = MotchiTheme.actionButton(ctx, "Check for update", MotchiTheme.BG_SURFACE, MotchiTheme.BORDER_SOFT, MotchiTheme.ACCENT_COBALT, listener::onCheckUpdate);
  LinearLayout.LayoutParams uLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
  uLp.topMargin = MotchiTheme.dp(ctx, 8);
  foot.addView(updBtn, uLp);
  col.addView(foot, fLp);

  root.addView(col);
 }

 void showFeedback(String msg, boolean error) {
  pairingFeedback.setText(msg);
  pairingFeedback.setTextColor(error ? MotchiTheme.ACCENT_RED : MotchiTheme.ACCENT_EMERALD);
  pairingFeedback.setVisibility(View.VISIBLE);
 }

 void clearFeedback() {
  pairingFeedback.setVisibility(View.GONE);
 }

 void showPreview(PairingLink invite) {
  invitePreviewBody.setText(invite.summary());
  invitePreviewCard.setVisibility(View.VISIBLE);
  root.post(() -> root.smoothScrollTo(0, invitePreviewCard.getBottom()));
 }

 void setServer(String relayUrl) {
  String clean = relayUrl == null ? "" : relayUrl.trim();
  serverStatusText.setText(clean.isEmpty() ? "Server: scan QR to set relay" : "Server: " + clean.replaceFirst("^https?://", ""));
  serverUrlInput.setText(clean);
  changeServerBox.setVisibility(View.GONE);
 }

 void hidePreview() {
  invitePreviewCard.setVisibility(View.GONE);
 }
}
