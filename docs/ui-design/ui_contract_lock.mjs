#!/usr/bin/env node
/**
 * Motchi Hub — Automated UI Contract Lock Gate (docs/ui-design/UI_LOCK.md)
 *
 * Primary mode (default): Verifies the REAL React app running in ?preview=1 HMR mode
 *   `python3 plugins/progress-pet/hud-companion/dev_preview.py`
 *   `node docs/ui-design/ui_contract_lock.mjs http://127.0.0.1:1420/?preview=1 [out_dir]`
 *
 * Legacy archive check: Pass a file:// URL to verify archived motchi-chat-redesign-v3.html.
 */
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("/Users/a.../.npm/_npx/e41f203b7505f1fb/node_modules/playwright");

async function verifyLiveReactPreview(page, targetUrl, outDir) {
  const errors = [];
  page.on("pageerror", e => errors.push(`pageerror: ${e.message}`));
  page.on("console", m => {
    if (m.type() === "error" && !m.text().includes("404 (Not Found)")) errors.push(`console: ${m.text()}`);
  });

  await page.goto(targetUrl, { waitUntil: "networkidle" });
  await page.waitForTimeout(500);

  const frontDesk = await page.evaluate(() => ({
    previewBarPresent: !!document.getElementById("motchiPreviewBar"),
    workbenchMounted: !!document.querySelector(".motchi-workbench"),
    rightRailMounted: !!document.getElementById("motchi-agents-rail"),
    composerPresent: !!document.querySelector(".motchi-workbench textarea, .motchi-workbench input"),
    hasTokensCss: getComputedStyle(document.documentElement).getPropertyValue("--motchi-bg-canvas").trim().length > 0,
  }));

  if (outDir) {
    await page.screenshot({ path: path.join(outDir, "live-react-01-front-desk.png") });
  }

  // Switch to Settings view inside the REAL React app (single source of truth)
  await page.click('#motchiPreviewBar button:has-text("Settings")');
  await page.waitForTimeout(300);
  const settings = await page.evaluate(() => {
    const root = document.getElementById("motchiPreviewSettings");
    const txt = root?.textContent || "";
    return {
      settingsMounted: !!root,
      hasBrainTab: txt.includes("Brain"),
      hasHuskyTab: txt.includes("Husky"),
      hasNotificationsTab: txt.includes("Notifications"),
      hasPrivacyTab: txt.includes("Privacy"),
      hasDeviceConnection: txt.includes("Device Connection"),
      noVoiceTab: !txt.includes("Voice Studio"),
    };
  });

  if (outDir) {
    await page.screenshot({ path: path.join(outDir, "live-react-02-settings.png") });
  }

  // Click Husky tab to confirm single-character companion UI
  await page.click('#motchiPreviewSettings button:has-text("Husky")');
  await page.waitForTimeout(200);
  const huskyOnly = await page.evaluate(() => {
    const txt = document.getElementById("motchiPreviewSettings")?.textContent || "";
    return txt.includes("Husky") && !txt.includes("Shiba") && !txt.includes("Lilac cat");
  });

  const ok =
    errors.length === 0 &&
    Object.values(frontDesk).every(Boolean) &&
    Object.values(settings).every(Boolean) &&
    huskyOnly;

  return { ok, mode: "live-react-preview", errors, report: { frontDesk, settings, huskyOnly } };
}

(async () => {
  const targetUrl = process.argv[2] || "http://127.0.0.1:1420/?preview=1";
  const outDir = process.argv[3] || null;
  const browser = await chromium.launch({
    headless: true,
    executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  });
  const page = await browser.newPage({ viewport: { width: 1380, height: 860 }, deviceScaleFactor: 2 });
  const result = await verifyLiveReactPreview(page, targetUrl, outDir);
  await browser.close();
  console.log(JSON.stringify(result, null, 2));
  if (!result.ok) process.exit(1);
})();
