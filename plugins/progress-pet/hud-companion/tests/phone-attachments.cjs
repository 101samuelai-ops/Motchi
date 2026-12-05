/* Encrypted HTTPS/WebCrypto Safari/iPhone/iPad PWA attachment regression test (Chrome & WebKit). */
const { chromium, webkit } = require(process.env.PLAYWRIGHT_PACKAGE || 'playwright');
const fs = require('fs'), path = require('path'), https = require('https'), crypto = require('crypto'), os = require('os'), assert = require('assert/strict'), { execFileSync } = require('child_process');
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
  const rows = Buffer.concat(Array.from({ length: 4 }, () => Buffer.from([0, 30, 140, 220, 30, 140, 220, 30, 140, 220, 30, 140, 220])));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('tEXt', Buffer.from('Description\0' + marker)),
    chunk('IDAT', zlib.deflateSync(rows)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

(async () => {
  const scriptsRoot = path.resolve(__dirname, '../../skills/completion-pet/scripts');
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'motchi-phone-att-'));
  const certificate = path.join(tmp, 'cert.pem'), privateKey = path.join(tmp, 'key.pem');
  execFileSync('/usr/bin/openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-sha256', '-nodes', '-days', '1', '-subj', '/CN=localhost', '-keyout', privateKey, '-out', certificate], { stdio: 'ignore' });
  const certificateSHA256 = crypto.createHash('sha256').update(new crypto.X509Certificate(fs.readFileSync(certificate)).raw).digest('hex');
  const hostId = crypto.randomBytes(16).toString('hex');
  const channels = new Map(), wire = [], calls = [];
  let ops = {}, mode = 'done';
  const state = {
    device: 'fixture-ipad',
    chats: [{ id: 'chat-a', title: 'Garden app', agent: 'Codex', status: 'Working', reply: { text: 'Ready.' }, questions: [] }],
    starts: [{ id: 'new:fixture', client: 'claude', title: 'New studio' }],
    notices: [], limits: 'Limits OK', projects: [],
  };
  function channel(kind) {
    const id = crypto.randomBytes(16).toString('hex'), secret = crypto.randomBytes(32);
    channels.set(id, { kind, secret, revoked: false });
    return { channel: id, key: secret.toString('base64url') };
  }
  const derive = (s, d) => crypto.hkdfSync('sha256', s, Buffer.from('motchi-phone-v1'), Buffer.from(d), 32);
  function decrypt(pkt) {
    const row = channels.get(pkt.channel);
    const nonce = Buffer.from(pkt.nonce, 'base64url'), enc = Buffer.from(pkt.ciphertext, 'base64url');
    const dec = crypto.createDecipheriv('aes-256-gcm', derive(row.secret, 'request'), nonce);
    dec.setAAD(Buffer.from('motchi-phone-v1|request|' + pkt.channel));
    dec.setAuthTag(enc.subarray(-16));
    return { row, req: JSON.parse(Buffer.concat([dec.update(enc.subarray(0, -16)), dec.final()]).toString()) };
  }
  function encrypt(pkt, val) {
    const nonce = crypto.randomBytes(12);
    const c = crypto.createCipheriv('aes-256-gcm', derive(channels.get(pkt.channel).secret, 'response'), nonce);
    c.setAAD(Buffer.from('motchi-phone-v1|response|' + pkt.channel + '|' + pkt.nonce));
    const ct = Buffer.concat([c.update(JSON.stringify(val)), c.final(), c.getAuthTag()]);
    return { version: 1, channel: pkt.channel, nonce: nonce.toString('base64url'), ciphertext: ct.toString('base64url') };
  }
  const server = https.createServer({ key: fs.readFileSync(privateKey), cert: fs.readFileSync(certificate) }, (req, res) => {
    const json = (s, v) => res.writeHead(s, { 'Content-Type': 'application/json' }).end(JSON.stringify(v));
    if (req.url === '/v1/request/' + hostId) {
      const body = []; req.on('data', c => body.push(c)); req.on('end', () => {
        const raw = Buffer.concat(body); wire.push(raw.toString());
        const pkt = JSON.parse(raw), { row, req: r } = decrypt(pkt);
        let out = { status: 200, body: {} };
        if (r.path === '/api/pair') {
          row.revoked = true; const dev = channel('device'); state.device = dev.channel;
          out.body = { paired: true, scope: 'control', ...dev, expiresAt: Date.now() / 1000 + 86400 };
        } else if (r.path === '/api/control' && r.method === 'GET') {
          out.body = state;
        } else if (r.path === '/api/control' && r.method === 'POST') {
          calls.push(r.body);
          ops[r.body.operation] = { operation: r.body.operation, state: mode, result: { text: mode === 'done' ? 'Saw ' + (r.body.attachments || []).length + ' attachments.' : 'Unconfirmed delivery.' } };
          out.body = ops[r.body.operation];
        } else if (r.path.startsWith('/api/result')) {
          const op = new URL(r.path, 'https://x.invalid').searchParams.get('operation');
          out.body = ops[op] || { operation: op, state: 'not-submitted' };
        }
        json(200, encrypt(pkt, { id: r.id, ...out }));
      });
      return;
    }
    const map = { '/phone/': 'phone-index.html', '/phone/app.js': 'phone-app.js', '/phone/secure.js': 'phone-secure.js', '/phone/qr.js': 'phone-qr.js', '/phone/style.css': 'phone-style.css', '/phone/voice.js': 'phone-voice.js', '/phone/sw.js': 'phone-sw.js', '/phone/manifest.webmanifest': 'phone-manifest.webmanifest', '/phone/icon-192.png': 'phone-icon-192.png' };
    const f = map[req.url]; if (!f) { res.writeHead(404).end(); return; }
    res.writeHead(200, {
      'Content-Type': f.endsWith('.js') ? 'application/javascript' : f.endsWith('.css') ? 'text/css' : f.endsWith('.png') ? 'image/png' : f.endsWith('.webmanifest') ? 'application/manifest+json' : 'text/html',
      'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; manifest-src 'self'; worker-src 'self'",
    }).end(fs.readFileSync(path.join(scriptsRoot, f)));
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const origin = `https://127.0.0.1:${server.address().port}`;
  const invite = `motchi://pair/#${Buffer.from(JSON.stringify({ version: 1, hostId, ...channel('invitation'), certificateSHA256, scope: 'control', endpoint: origin, relay: origin })).toString('base64url')}`;

  const pngBytes = makePng('PWA_IMG_MARKER_333');
  const pngFile = path.join(tmp, 'ipad-photo.png');
  const docFile = path.join(tmp, 'ipad-doc.txt');
  const bigFile = path.join(tmp, 'too-big.txt');
  fs.writeFileSync(pngFile, pngBytes);
  fs.writeFileSync(docFile, 'PWA_DOC_MARKER_444');
  fs.writeFileSync(bigFile, Buffer.alloc(1_550_000, 0x41));

  const engine = process.env.MOTCHI_TEST_ENGINE === 'webkit' ? webkit : chromium;
  const browser = await engine.launch({
    headless: true,
    ...(process.env.MOTCHI_TEST_BROWSER ? { executablePath: process.env.MOTCHI_TEST_BROWSER } : engine === chromium ? { executablePath: chromium.executablePath() } : {}),
  });
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, ignoreHTTPSErrors: true });
    const errors = []; page.on('pageerror', e => errors.push(e.message));
    page.on('dialog', dialog => dialog.accept());

    await page.goto(origin + '/phone/');
    await page.getByLabel('Conversation pairing link').fill(invite);
    await page.getByRole('button', { name: 'Connect securely' }).click();
    await page.getByText(/Mac connected/).waitFor();

    // 1) + picker exposes Photos & library AND Files.
    await page.getByRole('button', { name: 'Add photos or files', exact: true }).click();
    await page.getByRole('menuitem', { name: 'Photos & library' }).waitFor();
    await page.getByRole('menuitem', { name: 'Files' }).waitFor();
    const [photoChooser] = await Promise.all([
      page.waitForEvent('filechooser'),
      page.getByRole('menuitem', { name: 'Photos & library' }).click(),
    ]);
    await photoChooser.setFiles([pngFile]);
    const thumbSrc = await page.locator('#attach-tray img.attach-thumb').getAttribute('src');
    assert(thumbSrc.startsWith('blob:'), 'Preview must use CSP-safe blob URL, got: ' + thumbSrc);

    // 2) Files picker adds document + rejects oversized file with visible alert.
    await page.getByRole('button', { name: 'Add photos or files', exact: true }).click();
    const [fileChooser] = await Promise.all([
      page.waitForEvent('filechooser'),
      page.getByRole('menuitem', { name: 'Files' }).click(),
    ]);
    await fileChooser.setFiles([docFile, bigFile]);
    await page.locator('#action-error').getByText(/exceeds the 1.5 MB/).waitFor();
    await page.locator('#attach-tray').getByText('ipad-doc.txt').waitFor();

    // 3) Per-chat draft scoping: switch to chat-a, draft stays on '', switch back sees attachments!
    await page.getByLabel('Where are we working?').selectOption('chat-a');
    assert.equal(await page.locator('#attach-tray .attach-chip').count(), 0);
    await page.getByLabel('Where are we working?').selectOption('');
    assert.equal(await page.locator('#attach-tray .attach-chip').count(), 2);

    // 4) Attachment-only Ask Motchi via encrypted WebCrypto.
    await page.getByRole('button', { name: 'Ask Motchi', exact: true }).click();
    await page.locator('#confirm-text').getByText(/ipad-photo\.png, ipad-doc\.txt/).waitFor();
    await page.getByRole('button', { name: 'Send', exact: true }).click();
    await page.getByText('Motchi · Saw 2 attachments.', { exact: true }).waitFor();
    assert.equal(calls.at(-1).attachments.length, 2);
    assert.equal(calls.at(-1).attachments[0].data, pngBytes.toString('base64'));
    assert.equal(Buffer.from(calls.at(-1).attachments[1].data, 'base64').toString(), 'PWA_DOC_MARKER_444');
    await page.getByRole('button', { name: 'Keep receipt and compose' }).click();

    // 5) Drop over .thread-card + failed/uncertain send retains draft text AND attachments!
    const beforeNav = page.url();
    await page.evaluate(() => {
      const dt = new DataTransfer();
      dt.items.add(new File(['DROP_DOC_555'], 'dropped-doc.txt', { type: 'text/plain' }));
      const area = document.querySelector('.thread-card');
      area.dispatchEvent(new DragEvent('dragenter', { bubbles: true, cancelable: true, dataTransfer: dt }));
      area.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }));
    });
    assert.equal(page.url(), beforeNav);
    await page.locator('#attach-tray').getByText('dropped-doc.txt').waitFor();
    mode = 'uncertain';
    await page.getByLabel('Talk it through with Motchi').fill('Retain both on uncertain send');
    await page.getByRole('button', { name: 'Ask Motchi', exact: true }).click();
    await page.getByRole('button', { name: 'Send', exact: true }).click();
    await page.locator('#receipt').getByText(/uncertain/).waitFor();
    assert.equal(await page.getByLabel('Talk it through with Motchi').inputValue(), 'Retain both on uncertain send');
    await page.locator('#attach-tray').getByText('dropped-doc.txt').waitFor();

    // Encrypted wire must NOT expose attachment data in plaintext.
    for (const pkt of wire) {
      assert(!pkt.includes('PWA_DOC_MARKER_444'));
      assert(!pkt.includes(pngBytes.toString('base64')));
    }
    assert.equal(await page.locator('header').count(), 1);
    assert.deepEqual(errors, []);
    console.log('PASS (' + (process.env.MOTCHI_TEST_ENGINE || 'chromium') + '): PWA Photos & Files pickers, blob previews, drop outside composer, encrypted attachment-only send, uncertain draft retention, CSP clean');
  } finally {
    await browser.close();
    server.closeAllConnections();
    await new Promise(r => server.close(r));
    fs.rmSync(tmp, { recursive: true, force: true });
  }
})().catch(e => { console.error(e); process.exit(1); });
