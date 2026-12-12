import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');

function loadMotchiPet({ reduced = false, hidden = false } = {}) {
  const rafQueue = new Map();
  let nextFrame = 1;
  let rafScheduled = 0;
  let rafCancelled = 0;

  class FakeElement {
    constructor(tag, attrs = {}) {
      this.tag = tag;
      this.attrs = { ...attrs };
      this.dataset = {};
      if (attrs['data-part']) this.dataset.part = attrs['data-part'];
      this._innerHTML = '';
      this.children = [];
      this.attrWrites = 0;
    }
    set innerHTML(html) {
      this._innerHTML = html;
      this.children = [];
      const svgMatch = html.match(/<svg([^>]*)>/);
      const svg = new FakeElement('svg');
      if (svgMatch) {
        for (const [, k, v] of svgMatch[1].matchAll(/([a-zA-Z0-9:-]+)="([^"]*)"/g)) {
          svg.attrs[k] = v;
        }
      }
      this.children.push(svg);
      for (const [, tag, attrsText] of html.matchAll(/<([a-zA-Z0-9]+)\b([^>]*data-part="([^"]+)"[^>]*)>/g)) {
        const el = new FakeElement(tag);
        for (const [, k, v] of attrsText.matchAll(/([a-zA-Z0-9:-]+)="([^"]*)"/g)) {
          el.attrs[k] = v;
        }
        el.dataset.part = el.attrs['data-part'];
        this.children.push(el);
      }
    }
    get innerHTML() {
      return this._innerHTML;
    }
    querySelector(selector) {
      if (selector === 'svg') return this.children.find((el) => el.tag === 'svg') || null;
      return null;
    }
    querySelectorAll(selector) {
      if (selector === '[data-part]') return this.children.filter((el) => Boolean(el.dataset.part));
      return [];
    }
    setAttribute(name, value) {
      this.attrs[name] = String(value);
      this.attrWrites += 1;
    }
    getAttribute(name) {
      return this.attrs[name];
    }
    replaceChildren() {
      this.children = [];
      this._innerHTML = '';
    }
  }

  const docListeners = new Map();
  const document = {
    hidden,
    addEventListener(type, fn) {
      const set = docListeners.get(type) || new Set();
      set.add(fn);
      docListeners.set(type, set);
    },
    removeEventListener(type, fn) {
      docListeners.get(type)?.delete(fn);
    },
  };
  const mediaListeners = new Set();
  const media = {
    matches: reduced,
    addEventListener(_type, fn) {
      mediaListeners.add(fn);
    },
    removeEventListener(_type, fn) {
      mediaListeners.delete(fn);
    },
  };

  const sandbox = {
    globalThis: null,
    document,
    matchMedia: () => media,
    requestAnimationFrame(fn) {
      const id = nextFrame++;
      rafScheduled += 1;
      rafQueue.set(id, fn);
      return id;
    },
    cancelAnimationFrame(id) {
      if (rafQueue.delete(id)) rafCancelled += 1;
    },
    Object,
    Math,
    Map,
    Set,
    TypeError,
  };
  sandbox.globalThis = sandbox;
  const code = fs.readFileSync(path.join(ROOT, 'motion/motchi-pet.js'), 'utf8');
  vm.runInNewContext(code, sandbox, { filename: 'motchi-pet.js' });

  const container = new FakeElement('div');
  function stepFrames(count, dtMs = 16, startNow = 16) {
    let now = startNow;
    for (let i = 0; i < count; i += 1) {
      const entries = [...rafQueue.entries()];
      if (entries.length === 0) break;
      rafQueue.clear();
      for (const [, fn] of entries) {
        fn(now);
      }
      now += dtMs;
    }
  }
  function resetWriteCounts() {
    for (const child of container.children) child.attrWrites = 0;
  }
  function totalAttrWrites() {
    return container.children.reduce((sum, child) => sum + child.attrWrites, 0);
  }
  function setHidden(next) {
    document.hidden = next;
    for (const fn of docListeners.get('visibilitychange') || []) fn();
  }

  return {
    MotchiPet: sandbox.MotchiPet,
    container,
    pendingFrames: () => rafQueue.size,
    stats: () => ({ rafScheduled, rafCancelled }),
    stepFrames,
    resetWriteCounts,
    totalAttrWrites,
    setHidden,
  };
}

test('motchi-pet omits SVG filter/blur primitives that burn WebKit GPU CPU', () => {
  const env = loadMotchiPet();
  const svg = env.MotchiPet.artwork();
  assert.doesNotMatch(svg, /<filter\b/i);
  assert.doesNotMatch(svg, /<feGaussianBlur\b/i);
  assert.doesNotMatch(svg, /<feDropShadow\b/i);
  assert.doesNotMatch(svg, /filter="url\(/i);
  assert.match(svg, /shadowGrad/);
});

test('motchi-pet stops rAF completely at idle rest and resumes immediately on hover, engagement, or active state', () => {
  const env = loadMotchiPet();
  const pet = env.MotchiPet.mount(env.container, { compact: true });

  assert.equal(env.container.dataset.motionState, 'resting');
  assert.equal(env.pendingFrames(), 0, 'Resting idle mount must not schedule any rAF loop');

  pet.setHover(true);
  assert.equal(env.container.dataset.motionState, 'running');
  assert.equal(env.pendingFrames(), 1);
  env.stepFrames(5, 32);
  assert.equal(env.pendingFrames(), 1);

  pet.setHover(false);
  env.stepFrames(240, 32);
  assert.equal(env.container.dataset.motionState, 'resting');
  assert.equal(env.pendingFrames(), 0, 'Pet must stop scheduling frames once settled back at rest');

  pet.setEngaged(true);
  assert.equal(env.container.dataset.motionState, 'running');
  assert.equal(env.pendingFrames(), 1);

  pet.setState('speaking');
  env.stepFrames(5, 32);
  assert.equal(env.container.dataset.pose, 'speaking');
  assert.equal(env.container.dataset.posture, 'standing');

  pet.setEngaged(false);
  env.stepFrames(240, 32);
  assert.equal(env.container.dataset.motionState, 'resting');
  assert.equal(env.pendingFrames(), 0);

  pet.setState('complete', 'evt-idle-test');
  assert.equal(env.container.dataset.motionState, 'running');
  env.stepFrames(200, 32);
  assert.equal(env.container.dataset.motionState, 'resting');
  assert.equal(env.pendingFrames(), 0, 'Completion celebration must settle back to zero rAF work');

  pet.destroy();
  assert.equal(env.container.dataset.motionState, 'disposed');
});

test('motchi-pet compact mode throttles 120Hz active DOM attribute writes and honors hidden/reduced motion', () => {
  const env = loadMotchiPet();
  const pet = env.MotchiPet.mount(env.container, { compact: true });
  pet.setEngaged(true);
  pet.setState('speaking');
  env.resetWriteCounts();

  env.stepFrames(10, 8);
  assert.ok(env.totalAttrWrites() > 0);
  const writesAt125Hz = env.totalAttrWrites();

  env.setHidden(true);
  assert.equal(env.container.dataset.motionState, 'hidden');
  assert.equal(env.pendingFrames(), 0);
  env.setHidden(false);
  assert.equal(env.container.dataset.motionState, 'running');
  assert.equal(env.pendingFrames(), 1);

  const nonCompact = loadMotchiPet();
  const fullPet = nonCompact.MotchiPet.mount(nonCompact.container, { compact: false });
  fullPet.setEngaged(true);
  fullPet.setState('speaking');
  nonCompact.resetWriteCounts();
  nonCompact.stepFrames(10, 8);
  assert.ok(
    writesAt125Hz < nonCompact.totalAttrWrites(),
    `Expected compact throttling (${writesAt125Hz}) to emit fewer writes than full mode (${nonCompact.totalAttrWrites()})`,
  );

  pet.setReducedMotion(true);
  assert.equal(env.container.dataset.motionState, 'reduced');
  assert.equal(env.pendingFrames(), 0);
  pet.destroy();
  fullPet.destroy();
});

test('motchi-pet compact mode paints final frozen resting pose if convergence crosses on a skipped paint frame', () => {
  const env = loadMotchiPet();
  const pet = env.MotchiPet.mount(env.container, { compact: true });
  pet.setHover(true);
  env.stepFrames(5, 32);
  // Nudge pose/ear/tail just outside _atRest threshold after paint so the next 8ms skipped frame crosses it.
  pet.hovered = false;
  Object.assign(pet.pose, pet._targetPose(), { eye: 0.12 + 0.016 });
  pet.last = 1000;
  pet.lastPaint = 1000;
  pet.ear = -9 + 0.04;
  pet.tail = -12 + 0.04;
  env.resetWriteCounts();

  env.stepFrames(1, 8, 1008);
  assert.equal(env.container.dataset.motionState, 'resting');
  assert.equal(env.pendingFrames(), 0);
  assert.ok(env.totalAttrWrites() > 0, 'Skipped-paint convergence must flush final frozen resting paint');
  assert.equal(pet.parts.eyeL.attrs.opacity, '0');
  assert.equal(pet.parts.lidL.attrs.opacity, '1');
  pet.destroy();
});

test('frontend overlay files eliminate idle 250ms layout poll, continuous idle breathe CSS, hidden polling, and rearm strip observation', () => {
  const dock = fs.readFileSync(path.join(ROOT, 'upstream-overlay/MotchiDock.tsx'), 'utf8');
  assert.doesNotMatch(dock, /setInterval\(update,\s*250\)/);
  assert.doesNotMatch(dock, /mountTimer/);
  assert.match(dock, /ResizeObserver/);
  assert.match(dock, /MutationObserver/);
  assert.match(dock, /stripEl\?\.isConnected/);
  assert.match(dock, /clearStripObservers/);
  assert.match(dock, /if\s*\(document\.hidden\)\s*return;/);
  assert.match(dock, /\[data-active=true\]>svg/);

  const conv = fs.readFileSync(path.join(ROOT, 'upstream-overlay/useMotchiConversation.ts'), 'utf8');
  assert.match(conv, /document\.hidden/);
  assert.match(conv, /fast\s*\?\s*750\s*:\s*2500/);

  const claudeFree = fs.readFileSync(path.join(ROOT, 'upstream-overlay/useClaudeDesktopFreeUntil.ts'), 'utf8');
  assert.match(claudeFree, /document\.hidden/);
  assert.match(claudeFree, /visibilitychange/);

  const buildPy = fs.readFileSync(path.join(ROOT, 'build_upstream.py'), 'utf8');
  assert.match(buildPy, /'--release'/);
  assert.match(buildPy, /profile\s*=\s*'debug'\s*if\s*debug\s*else\s*'release'/);
});
