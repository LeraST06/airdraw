// The hand cursor must be able to press toolbar buttons, like the Python app:
// point with the index finger (or index + middle) at a button for ~0.6 s.
// These run fake hands through the real HandPipeline into ToolbarDwell, the same
// path app.js uses each frame.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ToolbarDwell, isPointing } from "../js/dwell.js";
import { Gesture } from "../js/gestures.js";
import { HandPipeline } from "../js/pipeline.js";
import { makeHand, moveTipTo, OPEN_PALM } from "./handmaker.js";

const W = 1280, H = 720, FRAME = 33;
// A red swatch near the top left, and the toolbar group around it (canvas pixels).
const buttons = [{ id: "color:0", x: 40, y: 20, w: 50, h: 50 }, { id: "undo", x: 600, y: 20, w: 50, h: 50 }];
const panels = [{ id: "group:0", x: 30, y: 10, w: 640, h: 70 }];
const onRed = { x: 65 / W, y: 45 / H };

/** Hold a pose with the fingertip at (x, y) for `ms`; returns every frame's result. */
function hold(pose, at, ms, { pipe, dwell, start = 0 }) {
  const hand = moveTipTo(makeHand(pose), at.x, at.y);
  const frames = [];
  for (let t = start; t <= start + ms; t += FRAME) {
    const { gesture, cursor } = pipe.update(hand, t, W, H);
    frames.push({ gesture, ...dwell.update({ gesture, cursor, buttons, panels, timeMs: t }) });
  }
  return frames;
}

const setup = () => ({ pipe: new HandPipeline({ stableFrames: 3 }), dwell: new ToolbarDwell({ dwellMs: 600 }) });

test("pointing with the index finger at a button selects it after ~0.6 s", () => {
  const frames = hold({ index: true }, onRed, 1000, setup());
  assert.equal(frames.at(-1).gesture, Gesture.DRAW);
  const fired = frames.filter((f) => f.fired);
  assert.deepEqual(fired.map((f) => f.fired), ["color:0"]); // exactly once
  // The ring fills over time before it fires.
  const progress = frames.map((f) => f.progress);
  assert.ok(progress.some((p) => p > 0.3 && p < 0.9));
  // Fires roughly 0.6 s after pointing starts (plus gesture debounce), not instantly.
  const firedAt = frames.indexOf(fired[0]) * FRAME;
  assert.ok(firedAt >= 600 && firedAt <= 800, `fired at ${firedAt} ms`);
});

test("pointing with index + middle also selects", () => {
  const frames = hold({ index: true, middle: true }, onRed, 1000, setup());
  assert.equal(frames.at(-1).gesture, Gesture.HOVER);
  assert.deepEqual(frames.filter((f) => f.fired).map((f) => f.fired), ["color:0"]);
});

test("an open palm or a fist over a button does not select it", () => {
  for (const pose of [OPEN_PALM, {}]) {
    const frames = hold(pose, onRed, 1000, setup());
    assert.ok(frames.every((f) => !f.fired && f.progress === 0), JSON.stringify(pose));
  }
});

test("the cursor over the toolbar blocks painting, elsewhere it does not", () => {
  const over = hold({ index: true }, onRed, 200, setup()).at(-1);
  assert.equal(over.overToolbar, true);
  const gap = hold({ index: true }, { x: 300 / W, y: 45 / H }, 200, setup()).at(-1);
  assert.equal(gap.overToolbar, true); // between buttons, still on the panel
  assert.equal(gap.target, null);
  const away = hold({ index: true }, { x: 0.5, y: 0.6 }, 200, setup()).at(-1);
  assert.equal(away.overToolbar, false);
});

test("DRAW and HOVER point; other gestures do not", () => {
  assert.ok(isPointing(Gesture.DRAW) && isPointing(Gesture.HOVER));
  for (const g of [Gesture.ERASE, Gesture.IDLE, Gesture.NONE]) assert.ok(!isPointing(g));
});

test("app.js feeds every gesture to ToolbarDwell (no HOVER-only shortcut)", () => {
  const app = readFileSync(new URL("../js/app.js", import.meta.url), "utf8");
  assert.match(app, /new ToolbarDwell\(/);
  assert.match(app, /dwell\.update\(\{\s*gesture,/);
  assert.doesNotMatch(app, /Gesture\.HOVER\s*\?\s*hitTest/);
});
