/* Desktop Workbench attachment regression test: full drop target outside composer, + picker, per-chat draft scoping, attachment-only send, failed-send draft retention. */
const { chromium } = require(process.env.PLAYWRIGHT_PACKAGE || 'playwright');
const assert = require('assert/strict');
const fs = require('fs');
const http = require('http');
const os = require('os');
const path = require('path');
const zlib = require('zlib');

function makePng(marker) {
  const crcTable = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    crcTable[n] = c >>> 0;
  }
  const crc32 = buf => {
    let c = 0xffffffff;
    for (let i = 0; i < buf.length; i++) c = crcTable[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const chunk = (type, data) => {
    const t = Buffer.from(type, 'ascii');
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length, 0);
    const body = Buffer.concat([t, data]);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(crc32(body), 0);
    return Buffer.concat([len, body, crc]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(4, 0); ihdr.writeUInt32BE(4, 4); ihdr[8] = 8; ihdr[9] = 2;
  const rows = Buffer.concat(Array.from({ length: 4 }, () => Buffer.from([0, 40, 180, 90, 40, 180, 90, 40, 180, 90, 40, 180, 90])));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('tEXt', Buffer.from('Description\0' + marker)),
    chunk('IDAT', zlib.deflateSync(rows)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

(async () => {
  const root = path.resolve(process.env.MOTCHI_WORKBENCH_DIST);
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'motchi-wb-att-'));
  const server = http.createServer((req, res) => {
    const name = new URL(req.url, 'http://local').pathname;
    const file = path.resolve(root, '.' + (name === '/' ? '/workbench-review.html' : name));
    if (!file.startsWith(root + path.sep) || !fs.existsSync(file)) { res.writeHead(404).end(); return; }
    res.setHeader('Content-Type', file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html');
    res.end(fs.readFileSync(file));
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const browser = await chromium.launch({ headless: true, executablePath: process.env.MOTCHI_TEST_BROWSER || chromium.executablePath() });
  try {
    const page = await browser.newPage({ viewport: { width: 1180, height: 860 } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.addInitScript(() => {
      window.calls = [];
      window.fixture = {
        routing: { coordinator: 'codex', model: '', setupComplete: true, roles: { coding: 'codex' }, suggestedRoles: {}, connectedAgents: ['codex'], notifyMonitoring: true, notifyTaskDone: true },
        queue: [], enquiries: [], questions: [], nativeQuestions: [],
        projects: [{ id: 'p1', name: 'Demo', progress: { scope: 'request', completed: 1, total: 2, percent: 50 }, remaining: [] }],
        targets: { sessions: [{ id: 'chat-1', client: 'codex', title: 'Demo', reachable: true, state: 'idle' }] },
        mailboxes: [], planes: [], roles: {}, provider: { codex: true }, messages: [], notices: [], replies: {},
      };
      window.mockRequest = async (_method, { action, arguments: a }) => {
        window.calls.push({ action, args: a });
        if (action === 'snapshot') return structuredClone(window.fixture);
        if (action === 'enquire') {
          if (window.failEnquire) throw new Error('Simulated enquiry failure');
          const row = {
            id: a.id,
            thread: a.thread,
            question: a.text || ('[Attached: ' + (a.attachments || []).map(x => x.name).join(', ') + ']'),
            answer: 'Workbench saw ' + (a.attachments || []).length + ' attachment(s).',
            status: 'answered',
            attachments: (a.attachments || []).map(x => ({ id: x.id, name: x.name, mime: x.mime, kind: x.mime.startsWith('image/') ? 'image' : 'document', previewDataUrl: x.previewDataUrl })),
          };
          window.fixture.enquiries.push(row);
          return row;
        }
        return {};
      };
    });

    const pngBytes = makePng('WB_IMG_MARKER_101');
    const pngPath = path.join(tmp, 'wb.png');
    const txtPath = path.join(tmp, 'wb-notes.txt');
    const badPath = path.join(tmp, 'bad.exe');
    fs.writeFileSync(pngPath, pngBytes);
    fs.writeFileSync(txtPath, 'WB_DOC_MARKER_202');
    fs.writeFileSync(badPath, Buffer.from([0x4d, 0x5a, 0x00]));

    await page.goto(`http://127.0.0.1:${server.address().port}`);
    const composer = page.getByRole('textbox', { name: 'Message Motchi' });
    await composer.waitFor();

    // 1) Drag and drop directly onto .transcript-scroll (over history, outside composer!)
    const beforeNav = page.url();
    await page.evaluate(({ pngHex }) => {
      const toBytes = hex => new Uint8Array(hex.match(/../g).map(h => parseInt(h, 16)));
      const dt = new DataTransfer();
      dt.items.add(new File([toBytes(pngHex)], 'history-drop.png', { type: 'image/png' }));
      const transcript = document.querySelector('.transcript-scroll');
      transcript.dispatchEvent(new DragEvent('dragenter', { bubbles: true, cancelable: true, dataTransfer: dt }));
      transcript.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }));
    }, { pngHex: pngBytes.toString('hex') });
    assert.equal(page.url(), beforeNav);
    await page.getByLabel('Draft attachments').getByText('history-drop.png').waitFor();
    await page.locator('.wb-att-thumb').waitFor();

    // 2) + button opens system file picker -> add txt + unsupported .exe -> shows error without clearing PNG.
    const [chooser] = await Promise.all([
      page.waitForEvent('filechooser'),
      page.getByRole('button', { name: 'Attach files or images', exact: true }).click(),
    ]);
    await chooser.setFiles([txtPath, badPath]);
    await page.getByRole('alert').getByText(/Unsupported format: bad\.exe/).waitFor();
    await page.getByLabel('Draft attachments').getByText('wb-notes.txt').waitFor();
    await page.getByLabel('Draft attachments').getByText('history-drop.png').waitFor();

    // 3) Per-chat draft attachment scoping: start New Chat and verify attachments belong only to General Chat.
    await page.getByRole('button', { name: 'New Chat', exact: true }).click();
    assert.equal(await page.getByLabel('Draft attachments').count(), 0);
    await page.getByRole('button', { name: 'General Chat', exact: true }).click();
    assert.equal(await page.locator('.wb-att-chip').count(), 2);

    // Remove one item before sending.
    await page.getByRole('button', { name: 'Remove wb-notes.txt' }).click();
    assert.equal(await page.locator('.wb-att-chip').count(), 1);

    // 4) Attachment-only send reaches enquire with real base64 bytes and displays attachment card in turn!
    const sendBtn = page.getByRole('button', { name: 'Ask Motchi', exact: true });
    assert(await sendBtn.isEnabled());
    await sendBtn.click();
    await page.getByText('Workbench saw 1 attachment(s).').waitFor();
    const sentCall = await page.evaluate(() => window.calls.find(c => c.action === 'enquire'));
    assert.equal(sentCall.args.attachments.length, 1);
    assert.equal(sentCall.args.attachments[0].data, pngBytes.toString('base64'));
    await page.locator('.wb-turn-attachments img.wb-turn-att-img').waitFor();

    // 5) Failed send retains BOTH draft text AND draft attachments!
    const [chooser2] = await Promise.all([
      page.waitForEvent('filechooser'),
      page.getByRole('button', { name: 'Attach files or images', exact: true }).click(),
    ]);
    await chooser2.setFiles([txtPath]);
    await composer.fill('Keep my text and doc');
    await page.evaluate(() => { window.failEnquire = true; });
    await page.getByRole('button', { name: 'Ask Motchi', exact: true }).click();
    await page.getByRole('alert').getByText(/Simulated enquiry failure/).waitFor();
    assert.equal(await composer.inputValue(), 'Keep my text and doc');
    await page.getByLabel('Draft attachments').getByText('wb-notes.txt').waitFor();

    assert.deepEqual(errors, []);
    console.log('PASS: Desktop Workbench drop outside composer, + picker, preview/remove, per-chat scoping, attachment-only send, failed-send draft retention');
  } finally {
    await browser.close();
    await new Promise(r => server.close(r));
    fs.rmSync(tmp, { recursive: true, force: true });
  }
})().catch(e => { console.error(e); process.exit(1); });
