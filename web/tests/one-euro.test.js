import { test } from "node:test";
import assert from "node:assert/strict";
import { OneEuroFilter, PointFilter } from "../js/one-euro.js";
import { config } from "../js/config.js";
import { rng } from "./handmaker.js";

const FRAME_MS = 1000 / 30;
const std = (xs) => {
  const m = xs.reduce((a, b) => a + b, 0) / xs.length;
  return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / xs.length);
};

test("first value passes through unchanged", () => {
  const f = new OneEuroFilter({ minCutoff: 1, beta: 0 });
  assert.equal(f.filter(42, 0), 42);
});

test("jitter on a still hand shrinks a lot", () => {
  const rand = rng(7);
  const f = new PointFilter(config.smoothing);
  const raw = [], out = [];
  for (let i = 0; i < 120; i++) {
    const p = { x: 640 + (rand() - 0.5) * 8, y: 360 + (rand() - 0.5) * 8 };
    raw.push(p.x);
    out.push(f.filter(p, i * FRAME_MS).x);
  }
  // Ignore the warm-up frames.
  assert.ok(std(out.slice(20)) < std(raw.slice(20)) * 0.4, `${std(out.slice(20))} vs ${std(raw.slice(20))}`);
});

test("fast moves do not lag much", () => {
  // Fingertip sweeping across the screen at ~1500 px/s.
  const f = new PointFilter(config.smoothing);
  const speed = 1500 / 1000; // px per ms
  let lag = 0;
  for (let i = 0; i < 30; i++) {
    const t = i * FRAME_MS;
    const out = f.filter({ x: 100 + speed * t, y: 300 }, t);
    lag = 100 + speed * t - out.x;
  }
  // Under ~1 frame of motion (50 px) behind.
  assert.ok(lag < 50, `lag ${lag}px`);
});

test("higher beta means less lag", () => {
  const run = (beta) => {
    const f = new OneEuroFilter({ minCutoff: 1, beta });
    let out = 0;
    for (let i = 0; i < 20; i++) out = f.filter(i * 50, i * FRAME_MS);
    return 19 * 50 - out;
  };
  assert.ok(run(0.05) < run(0));
});

test("same timestamp keeps last value; reset forgets history", () => {
  const f = new OneEuroFilter({ minCutoff: 1 });
  f.filter(0, 0);
  const a = f.filter(10, 33);
  assert.equal(f.filter(1000, 33), a);
  f.reset();
  assert.equal(f.filter(500, 100), 500);
});
