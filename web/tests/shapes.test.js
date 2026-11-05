// Shape snapping tests, ported from tests/test_shapes.py: generated hand-drawn
// (wobbly) shapes must snap to the right kind, and scribbles must not snap.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Drawing } from "../js/drawing.js";
import { ShapeKind, recognize, shapeToPoints, snapLastStroke } from "../js/shapes.js";
import { rng as uniformRng } from "./handmaker.js";

const SEEDS = 40;
const TAU = 2 * Math.PI;

// --- random numbers -------------------------------------------------------------

/** Seeded generator with uniform(lo, hi), integers(lo, hi) and normal(0, sd). */
function makeRng(seed) {
  const next = uniformRng(seed * 7919 + 17);
  for (let i = 0; i < 5; i++) next(); // warm up the LCG
  const r = {
    random: next,
    uniform: (lo, hi) => lo + (hi - lo) * next(),
    integers: (lo, hi) => Math.floor(lo + (hi - lo) * next()),
    normal: (sd = 1) => {
      const u = Math.max(next(), 1e-12), v = next();
      return sd * Math.sqrt(-2 * Math.log(u)) * Math.cos(TAU * v);
    },
  };
  return r;
}

// --- generators (same shapes and noise as the Python tests) ----------------------

const linspace = (a, b, n, endpoint = true) =>
  Array.from({ length: n }, (_, i) => a + ((b - a) * i) / (endpoint ? n - 1 : n));

/** n points evenly along a polyline. */
function densify(corners, n) {
  const cum = [0];
  for (let i = 1; i < corners.length; i++) {
    cum.push(cum[i - 1] + Math.hypot(corners[i][0] - corners[i - 1][0], corners[i][1] - corners[i - 1][1]));
  }
  return linspace(0, cum[cum.length - 1], n).map((t) => interp(t, cum, corners));
}

function interp(t, cum, pts) {
  let j = 0;
  while (j < cum.length - 2 && cum[j + 1] < t) j++;
  const span = cum[j + 1] - cum[j];
  const f = span > 0 ? Math.min(1, Math.max(0, (t - cum[j]) / span)) : 0;
  return [pts[j][0] + (pts[j + 1][0] - pts[j][0]) * f, pts[j][1] + (pts[j + 1][1] - pts[j][1]) * f];
}

/** Hand-like noise: slow drift sideways to the path plus a little per-point jitter. */
function wobble(pts, rng, size, amount = 0.02, jitter = 0.006) {
  const n = pts.length;
  const drift = new Array(n).fill(0);
  for (const k of [1, 2, 3, 5]) {
    const amp = rng.normal(amount / k), phase = rng.uniform(0, 6.3);
    for (let i = 0; i < n; i++) drift[i] += amp * Math.sin(TAU * k * (i / (n - 1)) + phase);
  }
  return pts.map((p, i) => {
    // Tangent like np.gradient: central differences, one-sided at the ends.
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
    let nx = -(b[1] - a[1]), ny = b[0] - a[0];
    const len = Math.max(Math.hypot(nx, ny), 1e-9);
    nx /= len;
    ny /= len;
    return [
      p[0] + nx * drift[i] * size + rng.normal(jitter * size),
      p[1] + ny * drift[i] * size + rng.normal(jitter * size),
    ];
  });
}

/** Walk a closed outline from a random start, overshooting or stopping a bit short. */
function closeLoop(outline, rng, n, closeError = 0.08) {
  const start = rng.integers(0, outline.length);
  const loop = [...outline.slice(start), ...outline.slice(0, start)];
  const frac = 1 + rng.uniform(-closeError, closeError);
  const whole = [...loop, ...loop, loop[0]];
  const cum = [0];
  for (let i = 1; i < whole.length; i++) {
    cum.push(cum[i - 1] + Math.hypot(whole[i][0] - whole[i - 1][0], whole[i][1] - whole[i - 1][1]));
  }
  return linspace(0, (cum[cum.length - 1] / 2) * frac, n).map((t) => interp(t, cum, whole));
}

function rot(pts, deg, [cx, cy]) {
  const th = (deg * Math.PI) / 180, c = Math.cos(th), s = Math.sin(th);
  return pts.map(([x, y]) => [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c]);
}

const toStroke = (pts) => pts.map(([x, y]) => ({ x: Math.round(x), y: Math.round(y) }));
const ptp = (pts, k) => Math.max(...pts.map((p) => p[k])) - Math.min(...pts.map((p) => p[k]));

function wobblyLine(seed) {
  const rng = makeRng(seed);
  const length = rng.uniform(150, 500);
  const angle = (rng.uniform(0, 180) * Math.PI) / 180;
  const a = [640, 360], b = [640 + length * Math.cos(angle), 360 + length * Math.sin(angle)];
  return toStroke(wobble(densify([a, b], rng.integers(20, 80)), rng, length, 0.012, 0.004));
}

function wobblyCircle(seed, aspect = 1) {
  const rng = makeRng(seed);
  const r = rng.uniform(60, 250);
  let outline = linspace(0, TAU, 200, false).map((t) => [640 + r * Math.cos(t), 360 + r * aspect * Math.sin(t)]);
  outline = rot(outline, rng.uniform(0, 180), [640, 360]);
  if (rng.random() < 0.5) outline.reverse(); // either direction
  return toStroke(wobble(closeLoop(outline, rng, rng.integers(40, 120)), rng, 2 * r));
}

function wobblyPolygon(seed, corners) {
  const rng = makeRng(seed);
  let pts = densify([...corners, corners[0]], 400).slice(0, -1);
  if (rng.random() < 0.5) pts.reverse();
  const size = Math.hypot(ptp(corners, 0), ptp(corners, 1));
  pts = closeLoop(pts, rng, rng.integers(50, 130));
  return toStroke(wobble(pts, rng, size));
}

function wobblyRectangle(seed, tilt = null) {
  const rng = makeRng(seed + 1000);
  const w = rng.uniform(100, 450), h = rng.uniform(100, 350);
  const corners = [[-w, -h], [w, -h], [w, h], [-w, h]].map(([x, y]) => [640 + x / 2, 360 + y / 2]);
  const angle = tilt ?? rng.uniform(-30, 30);
  return wobblyPolygon(seed, rot(corners, angle, [640, 360]));
}

function wobblyTriangle(seed) {
  const rng = makeRng(seed + 2000);
  // Random but not too flat triangle: corners at spread-out angles.
  const base = rng.uniform(0, 360);
  const angles = [0, rng.uniform(100, 140), rng.uniform(220, 260)].map((a) => ((base + a) * Math.PI) / 180);
  const r = rng.uniform(100, 250);
  return wobblyPolygon(seed, angles.map((a) => [640 + r * Math.cos(a), 360 + r * Math.sin(a)]));
}

/** Wandering scribble with momentum. */
function randomWalk(seed) {
  const rng = makeRng(seed + 3000);
  let p = [640, 360], heading = rng.uniform(0, 6.3);
  const out = [];
  for (let i = 0, n = rng.integers(40, 150); i < n; i++) {
    heading += rng.normal(0.7);
    p = [p[0] + 12 * Math.cos(heading), p[1] + 12 * Math.sin(heading)];
    out.push(p);
  }
  return toStroke(out);
}

/** Lines between random points: a zig-zag mess. */
function randomJumps(seed) {
  const rng = makeRng(seed + 4000);
  const corners = Array.from({ length: rng.integers(6, 12) }, () => [rng.uniform(400, 900), rng.uniform(150, 550)]);
  return toStroke(densify(corners, 120));
}

/** A messy scribble that happens to end where it started. */
function closedScribble(seed) {
  const pts = randomJumps(seed).map((p) => [p.x, p.y]);
  return toStroke([...pts, ...densify([pts[pts.length - 1], pts[0]], 20)]);
}

function backAndForth(seed) {
  const rng = makeRng(seed + 5000);
  const a = [400, 360], b = [800, 380];
  return toStroke(wobble(densify([a, b, a, b], 90), rng, 400, 0.005));
}

function figureEight(seed) {
  const rng = makeRng(seed + 6000);
  const pts = linspace(0, TAU, 120).map((t) => [640 + 200 * Math.sin(t), 360 + 120 * Math.sin(2 * t)]);
  return toStroke(wobble(pts, rng, 400));
}

function spiral(seed) {
  const rng = makeRng(seed + 7000);
  const pts = linspace(0, 2 * TAU, 150).map((t) => [640 + (30 + 20 * t) * Math.cos(t), 360 + (30 + 20 * t) * Math.sin(t)]);
  return toStroke(wobble(pts, rng, 400, 0.01));
}

/** Open curve like a 'C' or 'U'. */
function arc(seed) {
  const rng = makeRng(seed + 8000);
  const span = rng.uniform(Math.PI * 0.6, Math.PI * 1.3), start = rng.uniform(0, 6.3);
  const pts = linspace(0, span, 80).map((t) => [640 + 180 * Math.cos(t + start), 360 + 180 * Math.sin(t + start)]);
  return toStroke(wobble(pts, rng, 360, 0.01));
}

/** Open 'L' / 'V' shape. */
function checkMark(seed) {
  const rng = makeRng(seed + 9000);
  return toStroke(wobble(densify([[500, 300], [600, 450], [850, 200]], 80), rng, 300, 0.01));
}

function star(seed) {
  const rng = makeRng(seed + 10000);
  const corners = [0, 1, 2, 3, 4].map((i) => {
    const t = ((i * 144 - 90) * Math.PI) / 180;
    return [640 + 200 * Math.cos(t), 360 + 200 * Math.sin(t)];
  });
  return wobblyPolygon(rng.integers(0, 1000), corners);
}

// --- recognition of shapes ----------------------------------------------------------

const SHAPES = {
  [ShapeKind.LINE]: wobblyLine,
  [ShapeKind.CIRCLE]: wobblyCircle,
  [ShapeKind.ELLIPSE]: (seed) => wobblyCircle(seed, 0.5),
  [ShapeKind.RECTANGLE]: wobblyRectangle,
  [ShapeKind.TRIANGLE]: wobblyTriangle,
};

for (const [kind, make] of Object.entries(SHAPES)) {
  test(`wobbly ${kind}s are recognized (nearly all, never as another shape)`, () => {
    const results = Array.from({ length: 100 }, (_, seed) => recognize(make(seed)));
    const wrong = results.filter((r) => r && r.kind !== kind).map((r) => r.kind);
    const missed = results.filter((r) => r === null).length;
    assert.deepEqual(wrong, []);
    assert.ok(missed <= 5, `${missed} of 100 ${kind}s not snapped`);
  });
}

// --- scribbles are left alone ------------------------------------------------------

const SCRIBBLES = { randomWalk, randomJumps, closedScribble, backAndForth, figureEight, spiral, arc, checkMark, star };
// Random strokes that happen to trace a real shape. The Python recognizer snaps
// them too (they're in the parity fixture below), so they aren't scribbles.
const NOT_SCRIBBLES = { closedScribble: [36] };

for (const [name, make] of Object.entries(SCRIBBLES)) {
  test(`scribbles are not snapped: ${name}`, () => {
    const snapped = [];
    for (let seed = 0; seed < SEEDS; seed++) {
      if (NOT_SCRIBBLES[name]?.includes(seed)) continue;
      const r = recognize(make(seed));
      if (r) snapped.push(`seed ${seed}: ${r.kind}`);
    }
    assert.deepEqual(snapped, []);
  });
}

// --- same answers as the Python app --------------------------------------------------

test("gives the same result as the Python recognizer (tests/fixtures/shapes-parity.json)", () => {
  // Strokes from the generators above, with the kind and fit error that
  // src/airdraw/shapes/ returned for them (fixtures/make_shapes_parity.py).
  const strokes = JSON.parse(readFileSync(new URL("./fixtures/shapes-parity.json", import.meta.url), "utf8"));
  assert.ok(strokes.length > 100);
  const differ = [];
  for (const s of strokes) {
    const r = recognize(s.pts);
    const kind = r ? r.kind : null;
    if (kind !== s.kind || (r && Math.abs(r.error - s.error) > 0.002)) {
      differ.push(`${s.name} seed ${s.seed}: python ${s.kind} ${s.error}, js ${kind} ${r?.error}`);
    }
  }
  assert.deepEqual(differ, []);
  // The known non-scribble really is snapped by Python.
  assert.equal(strokes.find((s) => s.name === "closedScribble" && s.seed === 36).kind, ShapeKind.TRIANGLE);
});

test("tiny and degenerate strokes", () => {
  assert.equal(recognize([]), null);
  assert.equal(recognize([{ x: 10, y: 10 }]), null);
  assert.equal(recognize(Array(50).fill({ x: 10, y: 10 })), null);
  assert.equal(recognize([[0, 0], [5, 0], [10, 0], [15, 0], [20, 0]]), null); // below minSize
});

// --- geometry of the result ----------------------------------------------------------

const near = (a, b, tol) => Math.abs(a - b) <= tol;

test("circle center and radius", () => {
  const pts = linspace(0, TAU, 60).map((a) => [300 + 100 * Math.cos(a), 200 + 100 * Math.sin(a)]);
  const res = recognize(pts);
  assert.equal(res.kind, ShapeKind.CIRCLE);
  assert.ok(near(res.center[0], 300, 2) && near(res.center[1], 200, 2));
  assert.ok(near(res.radii[0], 100, 2));
});

test("ellipse axes", () => {
  const pts = linspace(0, TAU, 80).map((a) => [500 + 200 * Math.cos(a), 300 + 80 * Math.sin(a)]);
  const res = recognize(pts);
  assert.equal(res.kind, ShapeKind.ELLIPSE);
  const [a, b] = [...res.radii].sort((x, y) => y - x);
  assert.ok(near(a, 200, 3) && near(b, 80, 3), `${a} ${b}`);
});

test("nearly level line is straightened", () => {
  const res = recognize([[100, 100], [200, 104], [300, 108], [400, 112]]); // ~2.3 degrees
  assert.equal(res.kind, ShapeKind.LINE);
  const [[x0, y0], [x1, y1]] = res.vertices;
  assert.ok(near(y0, y1, 1e-9));
  assert.ok(near(Math.abs(x1 - x0), 300, 2));
});

test("slanted line keeps its angle", () => {
  const [[x0, y0], [x1, y1]] = recognize([[100, 100], [200, 150], [300, 200], [400, 250]]).vertices;
  assert.ok(near((Math.atan2(y1 - y0, x1 - x0) * 180) / Math.PI, 26.57, 0.5));
});

test("axis snap can be disabled", () => {
  const [[, y0], [, y1]] = recognize([[100, 100], [200, 104], [300, 108], [400, 112]], { axisSnapDeg: 0 }).vertices;
  assert.ok(near(y1 - y0, 12, 1));
});

test("slightly tilted rectangle becomes level", () => {
  const res = recognize(wobblyRectangle(3, 4));
  assert.equal(res.kind, ShapeKind.RECTANGLE);
  const [[x0, y0], [x1, y1]] = res.vertices;
  assert.ok(near(y0, y1, 0.01) || near(x0, x1, 0.01));
});

test("rectangle corners are close to the truth", () => {
  const corners = [[200, 100], [500, 100], [500, 300], [200, 300]];
  const res = recognize(toStroke(densify([...corners, corners[0]], 80)));
  assert.equal(res.kind, ShapeKind.RECTANGLE);
  const sortPts = (pts) => pts.map(([x, y]) => [Math.round(x), Math.round(y)]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const got = sortPts(res.vertices), want = sortPts(corners);
  got.forEach(([gx, gy], i) => assert.ok(near(gx, want[i][0], 3) && near(gy, want[i][1], 3), `${got}`));
});

test("stricter tolerance rejects more", () => {
  const pts = wobblyCircle(1);
  assert.notEqual(recognize(pts), null);
  assert.equal(recognize(pts, { tolerance: 0.001 }), null);
});

// --- shapeToPoints -----------------------------------------------------------------

test("shapeToPoints: closed, exact corners, evenly spaced", () => {
  const res = { kind: ShapeKind.RECTANGLE, vertices: [[0, 0], [100, 0], [100, 50], [0, 50]], center: [0, 0], radii: [0, 0], angle: 0 };
  const pts = shapeToPoints(res, 10);
  assert.deepEqual(pts[0], { x: 0, y: 0 });
  assert.deepEqual(pts[pts.length - 1], { x: 0, y: 0 });
  for (const [x, y] of [[100, 0], [100, 50], [0, 50]]) assert.ok(pts.some((p) => p.x === x && p.y === y));
  for (let i = 1; i < pts.length; i++) assert.ok(Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y) <= 10.5);
});

test("shapeToPoints: circle", () => {
  const pts = shapeToPoints({ kind: ShapeKind.CIRCLE, vertices: [], center: [100, 100], radii: [50, 50], angle: 0 });
  for (const p of pts) assert.ok(Math.abs(Math.hypot(p.x - 100, p.y - 100) - 50) <= 1);
  assert.deepEqual(pts[0], pts[pts.length - 1]);
});

test("shapeToPoints: line", () => {
  const pts = shapeToPoints({ kind: ShapeKind.LINE, vertices: [[0, 0], [60, 0]] }, 6);
  assert.deepEqual(pts[0], { x: 0, y: 0 });
  assert.deepEqual(pts[pts.length - 1], { x: 60, y: 0 });
  assert.equal(pts.length, 11);
});

test("a clean shape from shapeToPoints is recognized as the same shape", () => {
  for (const res of [wobblyCircle(3), wobblyRectangle(3), wobblyTriangle(3), wobblyLine(3)].map((s) => recognize(s))) {
    assert.ok(res);
    const again = recognize(shapeToPoints(res));
    assert.ok(again && again.kind === res.kind, res.kind);
  }
});

// --- drawing glue ------------------------------------------------------------------

function draw(drawing, pts, style = {}) {
  drawing.beginStroke({ color: "#ff0000", size: 6, ...style });
  for (const p of pts) drawing.addPoint(p);
  drawing.endStroke();
}

test("snapLastStroke replaces the stroke and keeps its style; one undo removes it", () => {
  const d = new Drawing({ minDistance: 1.5 });
  draw(d, [{ x: 100, y: 100 }, { x: 150, y: 100 }]);
  const drawn = wobblyCircle(4);
  draw(d, drawn, { color: "#010203", size: 9, brush: "neon" });
  const res = snapLastStroke(d);
  assert.ok(res && res.kind === ShapeKind.CIRCLE);
  assert.equal(d.strokes.length, 2);
  const last = d.strokes[1];
  assert.deepEqual([last.color, last.size, last.brush, last.eraser], ["#010203", 9, "neon", false]);
  assert.notDeepEqual(last.points, drawn);
  assert.deepEqual(last.points, shapeToPoints(res));
  assert.ok(d.undo());
  assert.equal(d.strokes.length, 1); // the snapped shape is gone, the first stroke stays
});

test("snapLastStroke leaves scribbles and eraser strokes alone", () => {
  const d = new Drawing();
  const scribble = randomWalk(1);
  draw(d, scribble);
  assert.equal(snapLastStroke(d), null);
  assert.deepEqual(d.strokes[0].points, scribble);
  draw(d, wobblyCircle(1), { eraser: true });
  assert.equal(snapLastStroke(d), null);
  assert.ok(d.strokes[1].eraser);
});

test("snapLastStroke on an empty drawing or mid-stroke does nothing", () => {
  const d = new Drawing();
  assert.equal(snapLastStroke(d), null);
  draw(d, wobblyCircle(2));
  d.beginStroke({ color: "#fff", size: 4 });
  assert.equal(snapLastStroke(d), null);
});

test("snapLastStroke uses the given thresholds", () => {
  const d = new Drawing();
  draw(d, wobblyCircle(5));
  assert.equal(snapLastStroke(d, { minSize: 5000 }), null);
  assert.ok(snapLastStroke(d, { minSize: 40 }));
});

// --- app settings and wiring -----------------------------------------------------------

test("web shape settings match the Python Config", async () => {
  const { config } = await import("../js/config.js");
  const py = readFileSync(new URL("../../src/airdraw/config.py", import.meta.url), "utf8");
  const value = (name) => Number(py.match(new RegExp(`${name}: \\w+ = ([\\d.]+)`))[1]);
  assert.equal(config.shapeMinSize, value("shape_min_size"));
  assert.equal(config.shapeTolerance, value("shape_tolerance"));
  assert.equal(config.shapeAxisSnapDeg, value("shape_axis_snap_deg"));
  assert.equal(config.shapeSnapping, true);
});

test("app.js snaps finished strokes and toggles with G and the toolbar button", () => {
  const app = readFileSync(new URL("../js/app.js", import.meta.url), "utf8");
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(app, /snapLastStroke\(drawing/);
  assert.match(app, /key === "g"\) runAction\("snap"\)/);
  assert.match(html, /data-action="snap"/);
});
