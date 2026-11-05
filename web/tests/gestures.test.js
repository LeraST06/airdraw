import { test } from "node:test";
import assert from "node:assert/strict";
import { classify, fingersUp, Gesture, GestureDetector } from "../js/gestures.js";
import { mirrorLandmarks } from "../js/landmarks.js";
import { makeHand, OPEN_PALM } from "./handmaker.js";

for (const angle of [0, 30, -30, 60]) {
  test(`index only is DRAW (angle ${angle})`, () => {
    assert.equal(classify(makeHand({ index: true, angle })), Gesture.DRAW);
  });
}

for (const angle of [0, 45]) {
  test(`index + middle is HOVER (angle ${angle})`, () => {
    assert.equal(classify(makeHand({ index: true, middle: true, angle })), Gesture.HOVER);
  });
}

test("open palm is ERASE", () => {
  assert.equal(classify(makeHand(OPEN_PALM)), Gesture.ERASE);
  assert.equal(classify(makeHand({ ...OPEN_PALM, angle: -40 })), Gesture.ERASE);
});

test("fist is IDLE, no hand is NONE", () => {
  assert.equal(classify(makeHand()), Gesture.IDLE);
  assert.equal(classify(null), Gesture.NONE);
});

test("other finger combinations are IDLE", () => {
  assert.equal(classify(makeHand({ index: true, pinky: true })), Gesture.IDLE);
  assert.equal(classify(makeHand({ middle: true })), Gesture.IDLE);
  assert.equal(classify(makeHand({ index: true, middle: true, ring: true })), Gesture.IDLE);
});

test("fingersUp reads each finger", () => {
  assert.deepEqual(fingersUp(makeHand({ index: true, pinky: true })).slice(1), [true, false, false, true]);
  assert.equal(fingersUp(makeHand({ thumb: true }))[0], true);
  assert.equal(fingersUp(makeHand())[0], false);
});

test("gestures survive mirroring and scale", () => {
  assert.equal(classify(mirrorLandmarks(makeHand({ index: true }))), Gesture.DRAW);
  assert.equal(classify(mirrorLandmarks(makeHand({ index: true, middle: true }))), Gesture.HOVER);
  assert.equal(classify(makeHand({ index: true, scale: 0.4 })), Gesture.DRAW);
});

test("detector waits for a stable gesture", () => {
  const det = new GestureDetector(3);
  const draw = makeHand({ index: true });
  const hover = makeHand({ index: true, middle: true });
  for (let i = 0; i < 3; i++) det.update(draw);
  assert.equal(det.current, Gesture.DRAW);
  // One stray frame should not switch the gesture.
  assert.equal(det.update(hover), Gesture.DRAW);
  assert.equal(det.update(draw), Gesture.DRAW);
  for (let i = 0; i < 3; i++) det.update(hover);
  assert.equal(det.current, Gesture.HOVER);
});

test("detector drops to NONE immediately", () => {
  const det = new GestureDetector(5);
  for (let i = 0; i < 5; i++) det.update(makeHand({ index: true }));
  assert.equal(det.update(null), Gesture.NONE);
});

test("detector exposes the raw (undebounced) gesture", () => {
  const det = new GestureDetector(3);
  for (let i = 0; i < 3; i++) det.update(makeHand({ index: true }));
  det.update(makeHand());
  assert.equal(det.current, Gesture.DRAW);
  assert.equal(det.raw, Gesture.IDLE);
});
