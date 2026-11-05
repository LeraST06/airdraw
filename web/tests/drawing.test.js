import { test } from "node:test";
import assert from "node:assert/strict";
import { Drawing, pngFileName, renderStroke, renderStrokes } from "../js/drawing.js";

/** Records canvas calls instead of drawing. */
function fakeCtx() {
  const calls = [];
  const ctx = { calls };
  for (const m of ["save", "restore", "beginPath", "moveTo", "lineTo", "quadraticCurveTo", "stroke", "arc", "fill", "clearRect"]) {
    ctx[m] = (...args) => calls.push([m, ...args]);
  }
  return ctx;
}

test("strokes are kept after they end", () => {
  const d = new Drawing();
  d.beginStroke({ color: "#f00", size: 8 });
  d.addPoint({ x: 0, y: 0 });
  d.addPoint({ x: 10, y: 0 });
  assert.equal(d.drawing, true);
  d.endStroke();
  assert.equal(d.strokes.length, 1);
  assert.equal(d.drawing, false);
  assert.deepEqual(d.strokes[0].points, [{ x: 0, y: 0 }, { x: 10, y: 0 }]);
});

test("empty strokes are dropped and nearby duplicates are skipped", () => {
  const d = new Drawing({ minDistance: 2 });
  d.beginStroke({ color: "#f00", size: 8 });
  d.endStroke();
  assert.equal(d.strokes.length, 0);
  d.beginStroke({ color: "#f00", size: 8 });
  d.addPoint({ x: 0, y: 0 });
  assert.equal(d.addPoint({ x: 1, y: 0 }), false);
  assert.equal(d.addPoint({ x: 5, y: 0 }), true);
  assert.equal(d.current.points.length, 2);
});

test("undo removes the last stroke, including one in progress", () => {
  const d = new Drawing();
  for (const x of [0, 50]) {
    d.beginStroke({ color: "#f00", size: 8 });
    d.addPoint({ x, y: 0 });
    d.endStroke();
  }
  d.beginStroke({ color: "#0f0", size: 8 });
  d.addPoint({ x: 99, y: 0 });
  assert.equal(d.undo(), true);
  assert.equal(d.strokes.length, 2);
  assert.equal(d.undo(), true);
  assert.equal(d.undo(), true);
  assert.equal(d.undo(), false);
});

test("clear removes everything and bumps version", () => {
  const d = new Drawing();
  d.beginStroke({ color: "#f00", size: 8 });
  d.addPoint({ x: 1, y: 1 });
  d.endStroke();
  const v = d.version;
  d.clear();
  assert.equal(d.strokes.length, 0);
  assert.ok(d.version > v);
  assert.equal(d.isEmpty, true);
});

test("eraser-only drawing counts as empty", () => {
  const d = new Drawing();
  d.beginStroke({ color: "#f00", size: 60, eraser: true });
  d.addPoint({ x: 1, y: 1 });
  d.endStroke();
  assert.equal(d.isEmpty, true);
  assert.equal(d.strokes[0].eraser, true);
});

test("renderStroke uses curves for lines and a dot for one point", () => {
  const ctx = fakeCtx();
  renderStroke(ctx, { color: "#f00", size: 8, eraser: false, points: [{ x: 0, y: 0 }, { x: 5, y: 5 }, { x: 10, y: 0 }] });
  const names = ctx.calls.map((c) => c[0]);
  assert.ok(names.includes("quadraticCurveTo"));
  assert.ok(names.includes("stroke"));
  assert.equal(ctx.globalCompositeOperation, "source-over");
  assert.equal(ctx.lineWidth, 8);

  const dot = fakeCtx();
  renderStroke(dot, { color: "#f00", size: 8, eraser: false, points: [{ x: 3, y: 3 }] });
  assert.deepEqual(dot.calls.find((c) => c[0] === "arc").slice(1, 4), [3, 3, 4]);
});

test("eraser strokes cut paint out of the layer", () => {
  const ctx = fakeCtx();
  renderStroke(ctx, { color: "#f00", size: 60, eraser: true, points: [{ x: 0, y: 0 }, { x: 9, y: 9 }] });
  assert.equal(ctx.globalCompositeOperation, "destination-out");
});

test("renderStrokes clears first", () => {
  const ctx = fakeCtx();
  renderStrokes(ctx, [], 100, 50);
  assert.deepEqual(ctx.calls[0], ["clearRect", 0, 0, 100, 50]);
});

test("png file name has a timestamp", () => {
  assert.equal(pngFileName(new Date(2026, 10, 5, 9, 3, 7)), "airdraw-20261105-090307.png");
});
