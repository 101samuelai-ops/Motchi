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
  fixture.providers.push({ ...fixture.providers[0], id: 'claude', name: 'Claude' });
  fixture.accounts = [
    { id: 'claude-free', provider: 'claude', label: null, plan: 'free', checkedAt: new Date(now).toISOString(), stale: false },
    { id: 'codex-paid', provider: 'codex', label: null, plan: 'plus', checkedAt: new Date(now).toISOString(), stale: false },
  ];
  fixture.quotas = [
    { id: 'claude-session', vendor: 'claude', accountId: 'claude-free', name: 'Session', usedPercent: 100, resetAt: reset, status: 'critical', account: null, allModels: true },
    { id: 'codex-session', vendor: 'codex', accountId: 'codex-paid', name: 'Session', usedPercent: 100, resetAt: reset, status: 'critical', account: null },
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
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/__bridge', route => route.fulfill({ json: {
      result: route.request().postDataJSON().method === 'extension' ? { type: 'noop' } : fixture,
    } }));
    await page.clock.install({ time: now });
    await page.addInitScript(() => {
      if (localStorage.getItem('agenthud.hud-config.v3')) return;
      localStorage.setItem('agenthud.hud-config.v3',
        JSON.stringify({ version: 3, global: {}, screens: { preview: { mode: 'notch' } } }));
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
    fixture.quotas[0].resetAt = null;
    await page.reload();
    await claude.hover();
    await tooltip.waitFor();
    assert.match(await tooltip.innerText(), /Reset time unavailable/);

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
    console.log('Notch placement and Free quota badges, reset and tooltips passed');
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
}

main().catch(error => { console.error(error); process.exit(1); });
