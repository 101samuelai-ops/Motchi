const { chromium } = require(process.env.PLAYWRIGHT_PACKAGE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');

async function main() {
  const dist = path.resolve(process.env.MOTCHI_UPSTREAM_DIST);
  const fixture = JSON.parse(fs.readFileSync(process.env.MOTCHI_UPSTREAM_FIXTURE));
  assert.equal(fixture.mode, 'demo');
  const now = Date.now();
  const reset = new Date(now + 60_000).toISOString();
  fixture.providers.push(
    { id: 'claude', name: 'Claude', detected: true, enabled: true, notice: null, sessions: 0 },
    { id: 'gemini', name: 'Gemini', detected: true, enabled: true, notice: null, sessions: 0 },
  );
  fixture.accounts = [
    { id: 'claude-free', provider: 'claude', label: null, plan: 'free', checkedAt: new Date(now).toISOString(), stale: false },
    { id: 'codex-paid', provider: 'codex', label: null, plan: 'plus', checkedAt: new Date(now).toISOString(), stale: false },
  ];
  fixture.quotas = [
    { id: 'claude-session', vendor: 'claude', accountId: 'claude-free', name: 'Session', usedPercent: 100, resetAt: reset, status: 'critical', account: null, allModels: true },
    { id: 'codex-session', vendor: 'codex', accountId: 'codex-paid', name: 'Session', usedPercent: 100, resetAt: reset, status: 'critical', account: null },
    { id: 'gemini-weekly', vendor: 'gemini', name: 'Gemini weekly', usedPercent: 20, resetAt: reset, status: 'normal', account: null },
    { id: 'agy-weekly', vendor: 'antigravity', source: 'antigravity_cli', name: 'Antigravity CLI weekly', usedPercent: 20, resetAt: reset, status: 'normal', account: 'Antigravity CLI' },
  ];
  const mime = { '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html' };
  const server = http.createServer((request, response) => {
    const url = new URL(request.url, 'http://localhost');
    const file = path.resolve(dist, '.' + (url.pathname === '/' ? '/index.html' : url.pathname));
    if (!file.startsWith(dist + path.sep) || !fs.existsSync(file)) return response.writeHead(404).end();
    response.setHeader('Content-Type', mime[path.extname(file)] || 'application/octet-stream');
    fs.createReadStream(file).pipe(response);
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const browser = await chromium.launch({ headless: true, executablePath: process.env.MOTCHI_TEST_BROWSER });
  try {
    const page = await browser.newPage({
      viewport: { width: 1000, height: 550 }, timezoneId: 'Asia/Shanghai', locale: 'en-US',
    });
    page.setDefaultTimeout(8000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.stack));
    let refreshRequests = 0;
    let resolveRefresh;
    await page.route('**/__bridge', async route => {
      const { method, params } = route.request().postDataJSON();
      if (method === 'refresh') {
        assert.equal(params.provider, 'gemini');
        refreshRequests += 1;
        const error = refreshRequests === 1 && await new Promise(resolve => { resolveRefresh = resolve; });
        return route.fulfill({ json: error ? { error: { message: 'Fixture refresh failed' } } : { result: { accepted: true } } });
      }
      if (method === 'statistics' || method === 'sessions') {
        return route.fulfill({ json: { result: null } });
      }
      return route.fulfill({ json: { result: method === 'extension' ? { type: 'noop' } : fixture } });
    });
    await page.clock.install({ time: now });
    await page.addInitScript(() => {
      if (localStorage.getItem('agenthud.hud-config.v3')) return;
      localStorage.setItem('agenthud.hud-config.v3',
        JSON.stringify({ version: 3, global: { requiresOptionToOpen: true }, screens: { preview: { mode: 'notch' } } }));
    });
    const base = `http://127.0.0.1:${server.address().port}`;
    await page.goto(base + '/?surface=hud&screen=preview');
    const notch = page.locator('.hud-scene[data-mode="notch"] .hud-resting-strip');
    const claude = page.locator('.motchi-notch-agents').getByRole('button', { name: 'Claude', exact: true });
    const codex = page.locator('.motchi-notch-agents').getByRole('button', { name: 'Codex', exact: true });
    const [housing, pet, mark] = await Promise.all([
      notch.boundingBox(), page.getByRole('button', { name: 'Talk with Motchi', exact: true }).boundingBox(),
      claude.boundingBox(),
    ]);
    assert(housing && pet && mark);
    assert(pet.x + pet.width < housing.x && mark.x > housing.x + housing.width);
    assert.equal(await codex.locator('[data-quota-exhausted]').count(), 0);
    const agy = page.locator('.motchi-notch-agents').getByRole('button', { name: 'Gemini', exact: true });
    const art = agy.locator('.gemini-art');
    const cloud = agy.locator('.gemini-cloud');
    const idleWidth = (await art.boundingBox()).width;
    assert(await cloud.evaluate(el=>Number(getComputedStyle(el).opacity)<0.001));
    assert.equal(await cloud.evaluate(el=>getComputedStyle(el).transitionDuration), '0.6s, 0.84s');
    assert.equal(await art.evaluate(el=>getComputedStyle(el).animationName), 'none');
    await agy.hover();
    assert.deepEqual(await art.evaluate(el => {
      const spin = el.getAnimations().find(animation => animation.animationName === 'gemini-agy-spin');
      return [spin?.effect.getTiming().iterations, spin?.effect.getTiming().duration,
        ...spin.effect.getKeyframes().map(frame => frame.rotate)];
    }), [1, 600, '0deg', '360deg']);
    assert.equal(await cloud.evaluate(el=>getComputedStyle(el).animationName), 'none');
    await page.waitForFunction(el=>{
      const style=getComputedStyle(el);
      return style.opacity==='1' && Math.abs(new DOMMatrixReadOnly(style.transform).a-0.9)<0.001;
    }, await cloud.elementHandle());
    assert(await art.evaluate(el=>Number(getComputedStyle(el).opacity)<0.001));
    assert(Math.abs((await cloud.boundingBox()).width / idleWidth - 0.9) < 0.01);
    assert.equal(await cloud.locator('.gemini-cloud-eyes')
      .evaluate(el=>getComputedStyle(el,'::after').backgroundColor),'rgb(20, 27, 48)');
    if (process.env.MOTCHI_GEMINI_CLOUD_SCREENSHOT)
      await agy.screenshot({ path: process.env.MOTCHI_GEMINI_CLOUD_SCREENSHOT });
    await page.emulateMedia({reducedMotion:'reduce'});
    assert(await cloud.evaluate(el=>getComputedStyle(el).transitionDuration
      .split(',').every(duration=>parseFloat(duration)<0.001)));
    assert(await cloud.evaluate(el=>Number(getComputedStyle(el).opacity)>0.999));
    assert.equal(await art.evaluate(el=>getComputedStyle(el).animationName), 'none');
    await page.emulateMedia({reducedMotion:'no-preference'});
    const refresh = page.getByRole('button', { name: 'Refresh usage', exact: true });
    assert.equal(await refresh.count(), 0);
    await agy.click();
    await refresh.click();
    assert.equal(await refresh.getAttribute('aria-busy'), 'true');
    assert(await refresh.isDisabled());
    assert.equal(refreshRequests, 1);
    resolveRefresh(true);
    await page.getByRole('status').getByText('Refresh failed. Try again.').waitFor();
    await Promise.all([
      page.waitForResponse(response => response.request().postDataJSON()?.method === 'refresh'),
      refresh.click(),
    ]);
    assert.equal(await refresh.getAttribute('aria-busy'), 'true');
    const refreshedAt = await page.evaluate(() => new Date().toISOString());
    const geminiProvider = fixture.providers.find(p => p.id === 'gemini');
    geminiProvider.accountStatus = { status: 'ready', checkedAt: refreshedAt, attemptedAt: Date.now() };
    Object.assign(fixture.quotas.find(quota => quota.id === 'gemini-weekly'), {
      observedAt: refreshedAt, usedPercent: 25,
    });
    await page.getByRole('status').getByText('Usage refreshed', { exact: true }).waitFor();
    await refresh.locator('xpath=self::button[not(@disabled)]').waitFor();
    assert.equal(refreshRequests, 2);
    await page.reload();
    await claude.locator('[data-quota-exhausted]').waitFor();
    const badge = await claude.locator('[data-quota-exhausted]').boundingBox();
    assert(badge && badge.y >= 0);
    const tooltip = claude.getByRole('tooltip');
    await claude.hover();
    await tooltip.waitFor();
    assert.match(await tooltip.innerText(), /Free allowance used up\s+Resets /);
    if (process.env.MOTCHI_NOTCH_SCREENSHOT)
      await page.screenshot({ path: process.env.MOTCHI_NOTCH_SCREENSHOT, omitBackground: true,
        clip: { x: housing.x - 80, y: 0, width: housing.width + 330, height: 96 } });

    await page.mouse.move(10, 120);
    await claude.focus();
    await tooltip.waitFor();
    await page.clock.fastForward(60_001);
    await claude.locator('[data-quota-exhausted]').waitFor({ state: 'detached' });
    await tooltip.waitFor({ state: 'hidden' });
    fixture.quotas[2].usedPercent = 100;
    fixture.quotas[2].status = 'critical';
    fixture.quotas[2].resetAt = new Date(now + 120_000).toISOString();
    await page.reload();
    await agy.locator('[data-gemini-exhausted]').waitFor();
    await agy.hover();
    assert(await cloud.evaluate(el=>Number(getComputedStyle(el).opacity)<0.001));
    assert.equal(await art.evaluate(el=>getComputedStyle(el).animationName), 'none');
    await page.clock.fastForward(60_001);
    await agy.locator('[data-gemini-exhausted]').waitFor({state:'detached'});
    fixture.quotas[0].resetAt = null;
    await page.reload();
    await claude.hover();
    await tooltip.waitFor();
    assert.match(await tooltip.innerText(), /Reset time unavailable/);

    fixture.quotas.push(
      { ...fixture.quotas[2], id: 'agy-5h', name: 'Gemini five hour', usedPercent: 45, resetAt: null, status: 'normal' },
      { ...fixture.quotas[2], id: 'agy-other', name: 'Gemini other', usedPercent: 80, resetAt: null, status: 'warning' },
    );
    await page.evaluate(() => localStorage.setItem('agenthud.hud-config.v3',
      JSON.stringify({ version: 3, global: { requiresOptionToOpen: true }, screens: { preview: { mode: 'simple' } } })));
    await page.reload();
    const simpleClaude = page.locator('.hud-scene[data-mode="simple"] .hud-agent-mark')
      .filter({ has: page.locator('[data-quota-exhausted]') });
    const simpleMark = await simpleClaude.boundingBox();
    assert(simpleMark);
    // The Simple dock's drag surface owns pointer events above the marks.
    await page.mouse.move(simpleMark.x + simpleMark.width / 2, simpleMark.y + simpleMark.height / 2);
    await simpleClaude.getByRole('tooltip').getByText('Reset time unavailable').waitFor();
    const simpleAgy = page.locator('.hud-scene[data-mode="simple"] .hud-agent-mark')
      .filter({ has: page.locator('.gemini-mark') });
    const simpleAgyMark = await simpleAgy.boundingBox();
    assert(simpleAgyMark);
    const agyRing = simpleAgy.locator('svg[aria-hidden="true"]').first();
    assert.equal(await agyRing.locator(':scope > g').count(), 3);
    assert.equal(await agyRing.locator('path').last().getAttribute('stroke'), '#ffd23f');
    await page.mouse.move(simpleAgyMark.x + simpleAgyMark.width / 2, simpleAgyMark.y + simpleAgyMark.height / 2);
    await page.waitForFunction(el=>Number(getComputedStyle(el).opacity)>0.999,
      await simpleAgy.locator('.gemini-cloud').elementHandle());
    await page.mouse.click(simpleAgyMark.x + simpleAgyMark.width / 2, simpleAgyMark.y + simpleAgyMark.height / 2);
    await Promise.all([
      page.waitForResponse(response => response.url().endsWith('/__bridge') &&
        response.request().postDataJSON()?.method === 'refresh'),
      refresh.click(),
    ]);
    assert.equal(refreshRequests, 3);

    fixture.quotas.filter(quota=>quota.vendor==='gemini').forEach(quota=>{ quota.status='stale'; });
    await page.reload();
    await agyRing.locator('path[stroke="#8e8e93"]').first().waitFor();
    assert.equal(await agyRing.locator(':scope > g').count(), 3);

    const savedGeminiQuotas = fixture.quotas.filter(q => q.vendor === 'gemini');
    fixture.providers.find(p => p.id === 'gemini').enabled = false;
    fixture.quotas = fixture.quotas.filter(q => q.vendor !== 'gemini');
    await page.reload();
    await simpleClaude.waitFor();
    assert.equal(await simpleAgy.count(), 0);
    fixture.providers.find(p => p.id === 'gemini').enabled = true;
    fixture.quotas.push(...savedGeminiQuotas);
    await page.reload();
    await simpleAgy.waitFor();

    fixture.quotas = [];
    fixture.accounts = [];
    fixture.claudeDesktopFreeUntil = Date.parse('2026-11-22T20:50:00+08:00');
    await page.clock.setSystemTime(Date.parse('2026-11-22T18:20:32+08:00'));
    await page.evaluate(() => localStorage.setItem('agenthud.hud-config.v3',
      JSON.stringify({ version: 3, global: {}, screens: { preview: { mode: 'notch' } } })));
    await page.reload();
    await claude.hover();
    await tooltip.getByText('Claude Desktop · Out of free messages', { exact: true }).waitFor();
    await tooltip.getByText('Downtime remaining 2h 30m', { exact: true }).waitFor();
    await tooltip.getByText(/Next available.*8:50 PM/).waitFor();
    await page.clock.fastForward(150 * 60_000);
    await claude.locator('[data-quota-exhausted]').waitFor({ state: 'detached' });
    assert.deepEqual(errors, []);
    console.log('Notch and Simple refresh, Gemini spin and quota behavior passed');

    const native = await browser.newPage({ viewport: { width: 1000, height: 550 } });
    const nativeErrors = [];
    native.on('pageerror', error => nativeErrors.push(error.stack));
    await native.addInitScript(snapshot => {
      const screenId = 'fixture';
      const bounds = { x: 0, y: 0, width: 1000, height: 550 };
      const notch = { x: 440, y: 0, width: 120, height: 32 };
      const callbacks = new Map();
      const listeners = new Map();
      const outside = { screenId, inside: false, point: null };
      let pointer = outside;
      let sequence = 0;
      window.isTauri = true;
      window.openRequests = 0;
      window.reportedRegions = [];
      window.moveNativePointer = point => {
        pointer = point ? { screenId, inside: true, point, buttons: 0, altKey: false } : outside;
        for (const [id, listener] of listeners) {
          if (listener.event === 'hud:pointer') {
            callbacks.get(listener.handler)?.({ id, event: listener.event, payload: pointer });
          }
        }
      };
      window.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener() {} };
      const config = { version: 3, global: { hoverDelayMs: 200, collapseDelayMs: 100,
        requiresOptionToOpen: false, openImmediatelyAtTop: false },
        screens: { [screenId]: { mode: 'notch', edge: 'top' } } };
      window.__TAURI_INTERNALS__ = {
        metadata: { currentWindow: { label: 'hud-fixture' }, currentWebview: { label: 'hud-fixture' } },
        transformCallback(fn) { const id = ++sequence; callbacks.set(id, fn); return id; },
        async invoke(command, args) {
          switch (command) {
            case 'plugin:event|listen': { const id = ++sequence; listeners.set(id, args); return id; }
            case 'plugin:event|unlisten': listeners.delete(args.eventId); return;
            case 'window_activity': return { active: true };
            case 'startup_mode': return { demo: true };
            case 'cached_snapshot': return { snapshot, error: null };
            case 'hud_monitors': return [{ screenId, windowLabel: 'hud-fixture', index: 0, primary: true, bounds, scaleFactor: 1, notch }];
            case 'hud_geometry': return { screenId, monitorIndex: 0, scaleFactor: 1,
              coordinateSpace: 'global-logical-top-left', screen: bounds, menuBarHeight: 32,
              hasNotch: true, notch, canvas: bounds, notchInViewport: notch };
            case 'presentation_request': return { initialized: true, revision: 1, store: config,
              layouts: {}, sources: {}, appDraft: null, drafts: { layouts: [], styles: [], app: false }, holds: {} };
            case 'hud_report_regions': window.reportedRegions = args.regions; return { pointer };
            case 'native_request':
              if (args.params?.method === 'motchi.anchor') return { characterOwner: 'hud' };
              if (args.params?.method === 'motchi.open') { window.openRequests++; return { requested: true }; }
              return null;
            default: return null;
          }
        },
      };
    }, fixture);
    await native.goto(base + '/?surface=hud&screen=fixture');
    const scene = native.locator('.hud-scene[data-mode="notch"]');
    const dog = native.getByRole('button', { name: 'Talk with Motchi', exact: true });
    await dog.waitFor();
    const center = async locator => {
      const box = await locator.boundingBox();
      assert(box);
      return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
    };
    const dogPoint = await center(dog);
    const notchPoint = await center(scene.locator('.hud-resting-strip'));
    await native.waitForFunction(point => window.reportedRegions.some(rect =>
      point.x >= rect.x && point.x < rect.x + rect.width &&
      point.y >= rect.y && point.y < rect.y + rect.height), dogPoint);
    await native.clock.install();
    await native.evaluate(point => window.moveNativePointer(point), dogPoint);
    await native.clock.runFor(350);
    assert.equal(await scene.getAttribute('data-hover'), 'collapsed');
    await dog.click();
    assert.equal(await native.evaluate(() => window.openRequests), 1);
    await native.evaluate(point => window.moveNativePointer(point), notchPoint);
    await native.clock.runFor(350);
    assert.equal(await scene.getAttribute('data-hover'), 'open');
    await native.evaluate(point => window.moveNativePointer(point), dogPoint);
    await native.clock.runFor(350);
    assert.equal(await scene.getAttribute('data-hover'), 'collapsed');
    assert.deepEqual(nativeErrors, []);
    console.log('Native notch hover opens at the notch and keeps the dog clickable');
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
}

main().catch(error => { console.error(error); process.exit(1); });
