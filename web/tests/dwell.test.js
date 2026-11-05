import { test } from "node:test";
import assert from "node:assert/strict";
import { DwellSelector, hitTest } from "../js/dwell.js";

const rects = [
  { id: "red", x: 10, y: 10, w: 50, h: 50 },
  { id: "undo", x: 100, y: 10, w: 50, h: 50 },
];

test("hitTest finds the button under the point", () => {
  assert.equal(hitTest({ x: 30, y: 30 }, rects), "red");
  assert.equal(hitTest({ x: 120, y: 59 }, rects), "undo");
  assert.equal(hitTest({ x: 80, y: 30 }, rects), null);
  assert.equal(hitTest(null, rects), null);
  assert.equal(hitTest({ x: 65, y: 30 }, rects, 6), "red");
});

test("fires after holding for the dwell time, once", () => {
  const d = new DwellSelector(600);
  assert.equal(d.update("red", 0).fired, null);
  const mid = d.update("red", 300);
  assert.equal(mid.fired, null);
  assert.ok(Math.abs(mid.progress - 0.5) < 1e-9);
  assert.equal(d.update("red", 600).fired, "red");
  assert.equal(d.update("red", 700).fired, null);
  assert.equal(d.update("red", 2000).fired, null);
});

test("passing over a button does nothing", () => {
  const d = new DwellSelector(600);
  const fired = [];
  let t = 0;
  for (const id of ["red", "red", "red", null, "undo", "undo", null]) {
    const r = d.update(id, t);
    if (r.fired) fired.push(r.fired);
    t += 100;
  }
  assert.deepEqual(fired, []);
});

test("moving to another button restarts the timer; leaving and returning re-arms", () => {
  const d = new DwellSelector(600);
  d.update("red", 0);
  d.update("undo", 500);
  assert.equal(d.update("undo", 900).fired, null);
  assert.equal(d.update("undo", 1100).fired, "undo");
  d.update(null, 1200);
  d.update("undo", 1300);
  assert.equal(d.update("undo", 1900).fired, "undo");
});
