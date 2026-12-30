#!/usr/bin/env node
/**
 * Motchi Hub — Automated UI Contract Lock Gate (docs/ui-design/UI_LOCK.md)
 * Verifies every locked UI interaction in headless Chrome in ~5 seconds.
 * Run: PATH="$HOME/.nvm/versions/node/v22.22.2/bin:$PATH" node docs/ui-design/ui_contract_lock.mjs
 */
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const { chromium } = require("/Users/a.../.npm/_npx/e41f203b7505f1fb/node_modules/playwright");

(async () => {
  const targetUrl = process.argv[2] || `file://${path.resolve(__dirname, "motchi-chat-redesign-v3.html")}`;
  const outShot = process.argv[3] || null;
  const browser = await chromium.launch({
    headless: true,
    executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  });
  const page = await browser.newPage({ viewport: { width: 1380, height: 860 }, deviceScaleFactor: 2 });
  const errors = [];
  page.on("pageerror", e => errors.push(`pageerror: ${e.message}`));
  page.on("console", m => { if (m.type() === "error") errors.push(`console: ${m.text()}`); });

  await page.goto(targetUrl, { waitUntil: "networkidle" });
  await page.waitForTimeout(240);

  const report = {};

  // 1. brand-shell + simple-bot-icon + context-ring + seamless-composer + folder-approvals
  report.base = await page.evaluate(() => {
    const imgs = [...document.querySelectorAll("img")];
    return {
      desktopIconLoaded: !!document.querySelector("#motchiDesktopMark img.motchi-desktop-icon")?.complete,
      allArtworkLoaded: imgs.length >= 10 && imgs.every(i => i.complete && i.naturalWidth > 0),
      ringsHavePct: [...document.querySelectorAll(".ctx-ring-center")].every(el => /^\d+%$/.test(el.textContent.trim())),
      noAgentPillBar: !document.getElementById("agentPillRow"),
      noSlashOrMentionBtns: !document.getElementById("slashBtn") && !document.getElementById("mentionBtn"),
      hasPlusBtn: !!document.getElementById("plusBtn"),
      hasAddFolderBtn: !!document.getElementById("addFolderBtn"),
      hasSettingsBtn: !!document.getElementById("settingsBtn"),
      folderIconOpen: document.getElementById("folderIcon-school-42")?.classList.contains("is-open"),
      actionBlueChips: document.querySelectorAll(".action-inline").length >= 2,
      chatSimpleModeTalkAnim: getComputedStyle(document.querySelector('.avatar-ring[data-agent-state="speaking"] img')).animationName === "pet-talk",
    };
  });

  // 2. MRT Map Option C (Multi-team lens pills, straight vertical spine, hover fan-out, Simple Mode states)
  await page.click("#toggleRightBtn");
  await page.waitForTimeout(260);
  await page.click('.mrt-team-pill[data-mrt-lens="verifier"]');
  await page.waitForTimeout(150);
  await page.hover('[data-mrt-row="evt-8c90d"]');
  await page.waitForTimeout(200);
  report.mrt = await page.evaluate(() => ({
    teamPillCount: document.querySelectorAll(".mrt-team-pill").length,
    lensDimmedRows: document.querySelectorAll(".mrt-row.is-lens-dim").length,
    straightVerticalSpine: document.querySelector('[data-station-path="evt-8a21f"]')?.getAttribute("d") === "M 34 28 L 34 114",
    hoverFanOrbs: document.querySelectorAll('[data-mrt-row="evt-8c90d"] .mrt-fan-orb').length,
    verifyThinkAnim: getComputedStyle(document.querySelector('.mrt-team-stack[data-agent-state="verifying"] img')).animationName === "pet-think",
  }));
  await page.click('.mrt-team-pill[data-mrt-lens="all"]');
  await page.click('[data-mrt-row="evt-8c90d"] .mrt-card');
  await page.waitForTimeout(180);
  if (outShot) await page.screenshot({ path: outShot });

  // 3. 3D Neural Network Code Graph synced background
  await page.click("#segGraph");
  await page.waitForTimeout(260);
  report.codeGraph3d = await page.evaluate(() => ({
    canvasActive: (document.getElementById("neuralGraphCanvas")?.width || 0) > 200,
    bgSyncedTransparent: getComputedStyle(document.querySelector(".neural-canvas-wrap")).backgroundColor === "rgba(0, 0, 0, 0)",
  }));
  await page.click("#closeRightBtn");

  // 4. Context ring hover -> 3-dots -> inline Rename
  await page.hover('[data-ring-slot="chat-sqlite"]');
  await page.click('[data-ring-slot="chat-sqlite"] .ring-dots-trigger');
  await page.click('.ctx-item[data-act="rename"]');
  await page.fill("#renameInput-chat-sqlite", "Locked Rename Test");
  await page.keyboard.press("Enter");
  report.renameOk = await page.evaluate(() => document.getElementById("recentChatsList").textContent.includes("Locked Rename Test"));

  // 5. General chat all-agent pills + Motchi-only New Chat
  await page.click('.nav-row-wrap[data-chat-id="general"] .nav-main-btn');
  report.generalPills = await page.evaluate(() => document.querySelectorAll("#generalAgentStrip .gen-pill").length);
  await page.click("#newChatBtn");
  await page.fill("#composerInput", "Hello");
  await page.keyboard.press("Enter");
  report.motchiOnlyNewChat = await page.evaluate(() => {
    const names = [...document.querySelectorAll(".speaker-name")].map(e => e.textContent.trim());
    return names.includes("Motchi") && !names.includes("Claude");
  });

  await browser.close();

  const ok =
    errors.length === 0 &&
    Object.values(report.base).every(Boolean) &&
    report.mrt.teamPillCount === 4 &&
    report.mrt.lensDimmedRows >= 2 &&
    report.mrt.straightVerticalSpine &&
    report.mrt.hoverFanOrbs >= 2 &&
    report.mrt.verifyThinkAnim &&
    report.codeGraph3d.canvasActive &&
    report.codeGraph3d.bgSyncedTransparent &&
    report.renameOk &&
    report.generalPills === 5 &&
    report.motchiOnlyNewChat;

  console.log(JSON.stringify({ ok, errors, report }, null, 2));
  if (!ok) process.exit(1);
})();
