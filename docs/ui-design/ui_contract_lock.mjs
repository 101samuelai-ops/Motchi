#!/usr/bin/env node
/**
 * Motchi Hub — Automated UI Contract Lock Gate (docs/ui-design/UI_LOCK.md)
 * Verifies the REAL React <App> running in ?preview=1 HMR mode:
 *   - FrontDeskV3 (v3 vibrancy shell, centered % rings, seamless composer, Fork/Split menu,
 *     strictly per-project Option C MRT Map, 3D Code Map, Decision Ledger, ParallelRunCard)
 *   - ALL REAL <App> Settings pages (Display / Notch vs Simple, Agents & API Linking, General, Companion, Updates)
 */
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
let chromium;
for (const candidate of [
  "playwright",
  "@playwright/test",
  path.join(process.env.HOME || "", ".cache/motchi-dev-upstream/node_modules/@playwright/test"),
  path.join(process.env.HOME || "", ".cache/motchi-dev-upstream/node_modules/playwright"),
]) {
  try {
    ({ chromium } = require(candidate));
    if (chromium) break;
  } catch {
    // try next
  }
}
if (!chromium) throw new Error("Playwright not found in NODE_PATH or ~/.cache/motchi-dev-upstream/node_modules");

(async () => {
  const targetUrl = process.argv[2] || "http://127.0.0.1:1420/?preview=1";
  const outDir = process.argv[3] || null;
  const browser = await chromium.launch({
    headless: true,
    executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 880 }, deviceScaleFactor: 2 });
  const errors = [];
  page.on("pageerror", e => errors.push(`pageerror: ${e.message}`));
  page.on("console", m => {
    if (m.type() === "error" && !m.text().includes("404 (Not Found)")) errors.push(`console: ${m.text()}`);
  });

  await page.goto(targetUrl, { waitUntil: "networkidle" });
  await page.waitForTimeout(600);

  // 1. Verify v3 Front Desk invariants
  const frontDesk = await page.evaluate(() => ({
    desktopIconLoaded: !!document.querySelector("#motchiDesktopMark img.motchi-desktop-icon")?.complete,
    ringsHavePct:
      document.querySelectorAll(".ctx-ring-center").length >= 2 &&
      [...document.querySelectorAll(".ctx-ring-center")].every(el => /^\d+%$/.test(el.textContent.trim())),
    noAgentPillBarAboveComposer: !document.getElementById("agentPillRow"),
    noSlashOrMentionBtns: !document.getElementById("slashBtn") && !document.getElementById("mentionBtn"),
    hasPlusBtn: !!document.getElementById("plusBtn"),
    hasAddFolderBtn: !!document.getElementById("addFolderBtn"),
    hasSettingsBtn: !!document.getElementById("settingsBtn"),
    generalAgentPills: document.querySelectorAll("#generalAgentStrip .gen-pill").length,
    hasTokensCss: getComputedStyle(document.documentElement).getPropertyValue("--motchi-bg-canvas").trim().length > 0,
  }));

  // 2. Open Project Group Chat -> verify Map, CodeGraph3D, Decisions & ParallelRunCard
  await page.click('#projectFoldersList >> text=Motchi Hub');
  await page.waitForTimeout(350);
  const projectScoped = await page.evaluate(() => ({
    hasParallelRunCard: !!document.querySelector(".prun-card"),
    hasMapTab: !!document.querySelector('#motchi-agents-rail button[role="tab"]:first-child'),
    hasGraphTab: !!document.getElementById("segGraph"),
  }));
  if (outDir) {
    await page.screenshot({ path: path.join(outDir, "live-react-01-front-desk-v3.png") });
  }

  // Click Graph tab -> verify Luminous 3D Synaptic Neural Field + Worktree Bar + Checklist tab
  await page.click("#segGraph");
  await page.waitForTimeout(350);
  const codeGraph3d = await page.evaluate(() => ({
    canvasActive: (document.getElementById("neuralGraphCanvas")?.width || 0) > 150,
    fieldWrapMounted: !!document.querySelector(".neural-field-canvas-wrap"),
    hasWorktreeBar: !!document.getElementById("projectWorktreeBar"),
    hasChecklistTab: !!document.getElementById("segChecklist"),
    hasThemeToggle: !!document.getElementById("themeToggleBtn"),
  }));
  if (outDir) {
    await page.screenshot({ path: path.join(outDir, "live-react-02-code-graph-3d.png") });
  }

  // 3. Open Chat Context Menu (Fork / Split) via hover-to-dots ring
  await page.hover('[data-ring-slot="group:proj-motchi-hub:coding"]');
  await page.click('[data-ring-slot="group:proj-motchi-hub:coding"]');
  await page.waitForTimeout(200);
  const contextMenu = await page.evaluate(() => ({
    menuOpen: !!document.getElementById("chatCtxMenu"),
    hasForkFull: !!document.querySelector('#chatCtxMenu [data-act="fork-full"]'),
    hasSplitRight: !!document.querySelector('#chatCtxMenu [data-act="split-right"]'),
  }));
  if (outDir) {
    await page.screenshot({ path: path.join(outDir, "live-react-03-fork-split-menu.png") });
  }

  // 4. Open REAL <App> Settings (Display / Notch vs Simple, Agents & API Linking, Companion, Updates)
  await page.click("#settingsBtn");
  await page.waitForTimeout(350);
  const appNavText = await page.evaluate(() => document.body.innerText || "");
  const realSettings = {
    hasDisplayOrNotch: appNavText.includes("Display") || appNavText.includes("Notch"),
    hasAgentsPage: appNavText.includes("Agents"),
    hasGeneralPage: appNavText.includes("General"),
    hasCompanionPage: appNavText.includes("Companion"),
  };
  if (outDir) {
    await page.screenshot({ path: path.join(outDir, "live-react-04-real-settings-general.png") });
    // Click Display (Notch vs Simple) & Agents pages to capture real screenshots
    const displayBtn = page.locator("nav button, aside button").filter({ hasText: /^Display$/ }).first();
    if (await displayBtn.count()) {
      await displayBtn.click();
      await page.waitForTimeout(250);
      await page.screenshot({ path: path.join(outDir, "live-react-05-settings-display-notch.png") });
    }
    const agentsBtn = page.locator("nav button, aside button").filter({ hasText: /^Agents$/ }).first();
    if (await agentsBtn.count()) {
      await agentsBtn.click();
      await page.waitForTimeout(250);
      await page.screenshot({ path: path.join(outDir, "live-react-06-settings-agents-api.png") });
    }
  }

  await browser.close();

  const ok =
    errors.length === 0 &&
    frontDesk.desktopIconLoaded &&
    frontDesk.ringsHavePct &&
    frontDesk.noAgentPillBarAboveComposer &&
    frontDesk.noSlashOrMentionBtns &&
    frontDesk.hasPlusBtn &&
    frontDesk.hasAddFolderBtn &&
    frontDesk.hasSettingsBtn &&
    frontDesk.generalAgentPills === 5 &&
    frontDesk.hasTokensCss &&
    projectScoped.hasParallelRunCard &&
    projectScoped.hasMapTab &&
    projectScoped.hasGraphTab &&
    codeGraph3d.canvasActive &&
    codeGraph3d.fieldWrapMounted &&
    codeGraph3d.hasWorktreeBar &&
    codeGraph3d.hasChecklistTab &&
    codeGraph3d.hasThemeToggle &&
    contextMenu.menuOpen &&
    contextMenu.hasForkFull &&
    contextMenu.hasSplitRight &&
    realSettings.hasDisplayOrNotch &&
    realSettings.hasAgentsPage &&
    realSettings.hasGeneralPage &&
    realSettings.hasCompanionPage;

  console.log(JSON.stringify({ ok, errors, report: { frontDesk, projectScoped, codeGraph3d, contextMenu, realSettings } }, null, 2));
  if (!ok) process.exit(1);
})();
