/* Real dialog.html + dog_bridge.py --preview-server attachment regression test. */
const { chromium, webkit } = require(process.env.PLAYWRIGHT_PACKAGE || 'playwright');
const assert = require('assert/strict');
const { spawn } = require('child_process');
const fs = require('fs');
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
  ihdr.writeUInt32BE(4, 0);
  ihdr.writeUInt32BE(4, 4);
  ihdr[8] = 8;
  ihdr[9] = 2;
  const raw = Buffer.concat([Buffer.from([0]), Buffer.alloc(12, 0x77)].map(b => b).slice(0, 0));
  const rows = [];
  for (let y = 0; y < 4; y++) {
    rows.push(Buffer.from([0, 20, 120, 220, 20, 120, 220, 20, 120, 220, 20, 120, 220]));
  }
  const idat = zlib.deflateSync(Buffer.concat(rows));
  const text = Buffer.from('Description\0' + marker, 'utf8');
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('tEXt', text),
    chunk('IDAT', idat),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'motchi-bubble-att-'));
  const proj = path.join(tmp, 'proj');
  const codexHome = path.join(tmp, 'codex-home');
  const binDir = path.join(tmp, 'bin');
  fs.mkdirSync(proj);
  fs.mkdirSync(codexHome);
  fs.mkdirSync(binDir);
  const captureFile = path.join(tmp, 'captured.json');
  const fakeCodex = path.join(binDir, 'codex');
  fs.writeFileSync(fakeCodex, `#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
out_file = args[args.index('--output-last-message') + 1] if '--output-last-message' in args else None
img_bytes = None
if '-i' in args:
    img_path = args[args.index('-i') + 1]
    with open(img_path, 'rb') as f:
        img_bytes = f.read().hex()
prompt = sys.stdin.read()
with open(${JSON.stringify(captureFile)}, 'a') as f:
    f.write(json.dumps({'prompt': prompt, 'imageHexLen': len(img_bytes) if img_bytes else 0}) + '\\n')
ans = {'intent':'answer','scope':'general','projectId':None,'text':'Bubble saw attachment','details':'','nextStep':'','caveat':'','evidence':[],'priorities':[]}
if out_file:
    with open(out_file, 'w') as f:
        f.write(json.dumps(ans))
print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':json.dumps(ans)}}))
print(json.dumps({'type':'turn.completed'}))
`);
  fs.chmodSync(fakeCodex, 0o755);

  const scriptPath = path.resolve(__dirname, '../../skills/completion-pet/scripts/dog_bridge.py');
  const proc = spawn('python3', [scriptPath, '--project', proj, '--preview-server'], {
    env: { ...process.env, HOME: tmp, CODEX_HOME: codexHome, TMPDIR: tmp, PATH: binDir + ':' + process.env.PATH },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let serverUrl = '';
  try {
    serverUrl = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('Preview server timed out')), 10000);
      let buf = '';
      proc.stdout.on('data', d => {
        buf += d.toString();
        const m = buf.match(/http:\/\/127\.0\.0\.1:\d+\//);
        if (m) { clearTimeout(timer); resolve(m[0]); }
      });
      proc.stderr.on('data', d => { buf += d.toString(); });
      proc.on('exit', c => { clearTimeout(timer); reject(new Error('Bridge exited early: ' + c + ' ' + buf)); });
    });

    const engine = process.env.MOTCHI_TEST_ENGINE === 'webkit' ? webkit : chromium;
    const browser = await engine.launch({
      headless: true,
      ...(process.env.MOTCHI_TEST_BROWSER ? { executablePath: process.env.MOTCHI_TEST_BROWSER } : engine === chromium ? { executablePath: chromium.executablePath() } : {}),
    });
    try {
      const page = await browser.newPage({ viewport: { width: 560, height: 650 } });
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.goto(serverUrl);
      await page.locator('#composer').waitFor();

      const pngBytes = makePng('BUBBLE_IMG_MARKER_111');
      const pngPath = path.join(tmp, 'bubble.png');
      const txtPath = path.join(tmp, 'notes.txt');
      const badPath = path.join(tmp, 'bad.exe');
      fs.writeFileSync(pngPath, pngBytes);
      fs.writeFileSync(txtPath, 'BUBBLE_DOC_MARKER_222');
      fs.writeFileSync(badPath, Buffer.from([0x4d, 0x5a, 0x00]));

      // 1) + picker opens file chooser -> add image, then remove it, then drop over #chatScroll (outside composer).
      const [chooser] = await Promise.all([
        page.waitForEvent('filechooser'),
        page.getByRole('button', { name: 'Attach files or images', exact: true }).click(),
      ]);
      await chooser.setFiles([pngPath, badPath]);
      await page.locator('#attachmentError').getByText(/Unsupported format/).waitFor();
      await page.locator('#attachmentTray img.att-thumb').waitFor();
      await page.getByRole('button', { name: 'Remove bubble.png' }).click();
      assert.equal(await page.locator('#attachmentTray .att-chip').count(), 0);

      // 2) Simulated drop over #chatScroll (history area outside composer) must attach without navigating.
      const beforeUrl = page.url();
      await page.evaluate(({ pngHex, txtText }) => {
        const toBytes = hex => new Uint8Array(hex.match(/../g).map(h => parseInt(h, 16)));
        const dt = new DataTransfer();
        dt.items.add(new File([toBytes(pngHex)], 'dropped.png', { type: 'image/png' }));
        dt.items.add(new File([txtText], 'dropped.txt', { type: 'text/plain' }));
        const target = document.getElementById('chatScroll');
        target.dispatchEvent(new DragEvent('dragenter', { bubbles: true, cancelable: true, dataTransfer: dt }));
        target.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }));
      }, { pngHex: pngBytes.toString('hex'), txtText: 'BUBBLE_DOC_MARKER_222' });
      assert.equal(page.url(), beforeUrl);
      await page.locator('#attachmentTray').getByText('dropped.png').waitFor();
      await page.locator('#attachmentTray').getByText('dropped.txt').waitFor();

      // 3) Attachment-only send reaches real dog_bridge --preview-server and codex exec receives markers!
      await page.getByRole('button', { name: /Ask/ }).click();
      await page.locator('#messages').getByText('Bubble saw attachment').first().waitFor();
      await page.locator('#messages img').first().waitFor();
      const capturedLines = fs.readFileSync(captureFile, 'utf8').trim().split('\n').map(l => JSON.parse(l));
      assert(capturedLines.some(r => r.prompt.includes('BUBBLE_DOC_MARKER_222') && r.imageHexLen === pngBytes.length * 2));

      // 4) Failed send retains BOTH draft text and draft attachments!
      await page.evaluate(() => {
        const dt = new DataTransfer();
        dt.items.add(new File(['KEEP_ME'], 'keep.txt', { type: 'text/plain' }));
        document.getElementById('chatScroll').dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }));
        window.origFetch = window.fetch;
        window.fetch = async (url, init) => {
          if (String(url).includes('/chat/stream')) throw new Error('offline');
          return window.origFetch(url, init);
        };
      });
      await page.locator('#question').fill('Retain this draft');
      await page.getByRole('button', { name: /Ask/ }).click();
      await page.locator('#messages').getByText(/连接中断/).waitFor();
      assert.equal(await page.locator('#question').inputValue(), 'Retain this draft');
      await page.locator('#attachmentTray').getByText('keep.txt').waitFor();

      assert.deepEqual(errors, []);
      console.log('PASS: bubble drop outside composer, + picker, preview/remove, attachment-only send to codex exec, failed send retention');
    } finally {
      await browser.close();
    }
  } finally {
    const exited = new Promise(resolve => proc.once('exit', resolve));
    proc.kill('SIGTERM');
    await Promise.race([exited, new Promise(resolve => setTimeout(resolve, 2000))]);
    fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5, retryDelay: 50 });
  }
})().catch(e => { console.error(e); process.exit(1); });
