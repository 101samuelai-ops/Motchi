import assert from "node:assert/strict";
import test from "node:test";
import {
  createDemoRunScript,
  formatThinkingPhase,
  reduceRunEvent,
  runsFromSnapshot,
} from "../upstream-overlay/runEventReducer.ts";
import {
  canonicalThreadKey,
  createSendGuard,
  isComposingEvent,
  isEventForThread,
  normalizeQuestionText,
  shouldRenderPendingTurn,
} from "../upstream-overlay/sendDedupe.ts";

test("reduceRunEvent handles full 1-on-1 lifecycle, retry recovery, auto-collapse data, and metrics", () => {
  const script = createDemoRunScript("single");
  let runs = {};
  for (const frame of script) {
    runs = reduceRunEvent(runs, frame.event);
  }
  const run = runs["demo-single-claude"];
  assert.ok(run);
  assert.equal(run.agent, "claude");
  assert.equal(run.phase, "done");
  assert.equal(run.hasStructuredWork, true);
  assert.equal(run.isLive, false);
  assert.equal(run.branches.length, 3);
  assert.equal(run.sources, 15);
  assert.equal(run.tokens, 17600);
  assert.equal(run.elapsedSec, 11.9);
  assert.match(run.answer, /Vela Trail/);
  const b2 = run.branches.find((b) => b.id === "b2");
  assert.ok(b2);
  assert.equal(b2.state, "done");
  assert.equal(b2.summary, "All 3 cover 30 km on one charge");
  assert.ok(b2.steps.some((s) => s.state === "retried" && /Retried/.test(s.label)));
});

test("reduceRunEvent keeps group chat agents strictly isolated in separate run cards", () => {
  const script = createDemoRunScript("group");
  let runs = {};
  for (const frame of script) {
    runs = reduceRunEvent(runs, frame.event);
  }
  const list = Object.values(runs);
  assert.equal(list.length, 2);
  const agents = new Set(list.map((r) => r.agent));
  const ids = new Set(list.map((r) => r.runId));
  assert.deepEqual(agents, new Set(["claude", "hermes"]));
  assert.equal(ids.size, 2);
  assert.ok(list.every((r) => r.hasStructuredWork && r.phase === "done" && !r.isLive));
});

test("runsFromSnapshot hydrates persisted runs with isLive=false (no history replay)", () => {
  const hydrated = runsFromSnapshot([
    {
      runId: "hist-1",
      agent: "hermes",
      phase: "done",
      hasStructuredWork: true,
      elapsedSec: 4.2,
      sources: 3,
      tokens: 900,
      branches: [{ id: "b1", title: "Checked docs", state: "done", summary: "OK" }],
      answer: "Done!",
    },
  ]);
  assert.equal(hydrated.length, 1);
  assert.equal(hydrated[0].isLive, false);
  assert.equal(hydrated[0].hasStructuredWork, true);
  assert.equal(hydrated[0].branches[0].summary, "OK");
});

test("sendGuard blocks rapid double-Enter synchronously and honors release", () => {
  const guard = createSendGuard(1500);
  const a = guard.tryAcquire("general", "hello   motchi");
  assert.equal(a.ok, true);
  const b = guard.tryAcquire("general", "hello motchi");
  assert.equal(b.ok, false);
  assert.equal(b.reason, "busy");
  guard.release(a.ok ? a.requestId : undefined);
  const dup = guard.tryAcquire("general", "hello motchi");
  assert.equal(dup.ok, false);
  assert.equal(dup.reason, "duplicate");
  const diff = guard.tryAcquire("general", "different question");
  assert.equal(diff.ok, true);
});

test("isComposingEvent blocks IME confirmation Enter", () => {
  assert.equal(isComposingEvent({ nativeEvent: { isComposing: true } }), true);
  assert.equal(isComposingEvent({ nativeEvent: { keyCode: 229 } }), true);
  assert.equal(isComposingEvent({ nativeEvent: { isComposing: false, keyCode: 13 } }), false);
});

test("shouldRenderPendingTurn prevents You + You sending... overlap", () => {
  const pending = { thread: "general", question: "what about   3d game?", requestId: "req-42" };
  assert.equal(shouldRenderPendingTurn([], pending, "general"), true);
  assert.equal(
    shouldRenderPendingTurn([{ id: "t1", requestId: "req-42", question: "other" }], pending, "general"),
    false,
  );
  assert.equal(
    shouldRenderPendingTurn([{ id: "t1", question: "what about 3d game?" }], pending, "motchi-general-chat"),
    false,
  );
  assert.equal(shouldRenderPendingTurn([], pending, "project:p1:main"), false);
});

test("thinking_phase updates evolving statusText without forcing structured card mode", () => {
  assert.equal(formatThinkingPhase("checking_context"), "Checking context");
  assert.equal(formatThinkingPhase("routing", "hermes"), "Routing to Hermes");
  const script = createDemoRunScript("simple");
  let runs = {};
  for (const frame of script.slice(0, 3)) {
    runs = reduceRunEvent(runs, frame.event);
  }
  const mid = runs["demo-simple-motchi"];
  assert.equal(mid.hasStructuredWork, false);
  assert.equal(mid.statusText, "Asking Hermes");
  assert.deepEqual(mid.statusHistory, ["Checking context", "Asking Hermes"]);
  for (const frame of script.slice(3)) {
    runs = reduceRunEvent(runs, frame.event);
  }
  const end = runs["demo-simple-motchi"];
  assert.equal(end.phase, "done");
  assert.equal(end.statusText, "");
  assert.equal(end.hasStructuredWork, false);
  assert.match(end.answer, /cycle 4/);
});

test("isEventForThread normalizes general aliases and blocks cross-thread bleed", () => {
  assert.equal(normalizeQuestionText("  hi\n  there "), "hi there");
  assert.equal(canonicalThreadKey("motchi-general-chat"), "general");
  assert.equal(isEventForThread("motchi-general-chat", "general"), true);
  assert.equal(isEventForThread("project:p1:coding", "general"), false);
});
