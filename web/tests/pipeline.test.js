import { test } from "node:test";
import assert from "node:assert/strict";
import { Gesture } from "../js/gestures.js";
import { HandPipeline } from "../js/pipeline.js";
import { makeHand, moveTipTo, OPEN_PALM } from "./handmaker.js";

const W = 1280, H = 720, FRAME = 33;

function feed(pipe, hand, frames, start = 0) {
  let r;
  for (let i = 0; i < frames; i++) r = pipe.update(hand, start + i * FRAME, W, H);
  return r;
}

test("index finger gives DRAW with cursor at the fingertip", () => {
  const pipe = new HandPipeline({ stableFrames: 3 });
  const hand = moveTipTo(makeHand({ index: true }), 0.25, 0.5);
  const r = feed(pipe, hand, 5);
  assert.equal(r.gesture, Gesture.DRAW);
  assert.ok(Math.abs(r.cursor.x - 320) < 1 && Math.abs(r.cursor.y - 360) < 1);
});

test("erase cursor sits on the palm, not the fingertip", () => {
  const pipe = new HandPipeline({ stableFrames: 1 });
  const hand = makeHand(OPEN_PALM);
  const r = feed(pipe, hand, 3);
  assert.equal(r.gesture, Gesture.ERASE);
  assert.ok(Math.abs(r.cursor.y - hand[9].y * H) < 1);
});

test("a short dropout keeps the gesture (grace period)", () => {
  const pipe = new HandPipeline({ stableFrames: 1, graceMs: 150 });
  const hand = makeHand({ index: true });
  feed(pipe, hand, 5);
  const lost = pipe.update(null, 5 * FRAME, W, H);
  assert.equal(lost.gesture, Gesture.DRAW);
  assert.equal(lost.lost, true);
  assert.ok(lost.cursor);
  assert.equal(pipe.update(hand, 6 * FRAME, W, H).gesture, Gesture.DRAW);
});

test("a long dropout ends in NONE and the next appearance does not drag", () => {
  const pipe = new HandPipeline({ stableFrames: 1, graceMs: 100 });
  feed(pipe, moveTipTo(makeHand({ index: true }), 0.1, 0.1), 10);
  assert.equal(pipe.update(null, 400, W, H).gesture, Gesture.NONE);
  assert.equal(pipe.update(null, 600, W, H).cursor, null);
  // Hand comes back on the other side: cursor jumps there, no glide from the old spot.
  const r = pipe.update(moveTipTo(makeHand({ index: true }), 0.9, 0.9), 700, W, H);
  assert.ok(Math.abs(r.cursor.x - 0.9 * W) < 1 && Math.abs(r.cursor.y - 0.9 * H) < 1);
});

test("settled is false while a gesture switch is pending", () => {
  const pipe = new HandPipeline({ stableFrames: 3 });
  const draw = makeHand({ index: true });
  assert.equal(feed(pipe, draw, 5).settled, true);
  // Hand curls into a fist: the debounced gesture stays DRAW for a few frames,
  // but those frames are not settled, so no tail gets painted.
  const first = pipe.update(makeHand(), 5 * FRAME, W, H);
  assert.equal(first.gesture, Gesture.DRAW);
  assert.equal(first.settled, false);
  const r = feed(pipe, makeHand(), 3, 6 * FRAME);
  assert.equal(r.gesture, Gesture.IDLE);
  assert.equal(r.settled, true);
});

test("the grace period is not settled", () => {
  const pipe = new HandPipeline({ stableFrames: 1, graceMs: 150 });
  feed(pipe, makeHand({ index: true }), 3);
  assert.equal(pipe.update(null, 3 * FRAME, W, H).settled, false);
});
