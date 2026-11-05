// Shape snapping: when a finished stroke looks like a line, circle, ellipse,
// rectangle or triangle, replace it with a clean version.
// A port of src/airdraw/shapes/ (recognize.py + snap.py) with the same steps and
// thresholds. Pure geometry, no DOM. The OpenCV helpers the Python code uses
// (convexHull, minAreaRect, fitEllipse) are re-implemented at the bottom.
//
//   const result = recognize(points);      // ShapeResult or null
//   if (result) clean = shapeToPoints(result);
//
// How it works:
// 1. Resample the stroke to evenly spaced points (slow and fast drawing look alike).
// 2. Open stroke (ends far apart): only a straight line is possible.
//    Closed stroke (ends close together): try circle/ellipse, rectangle, triangle.
// 3. Each candidate is scored by how far the stroke is from the clean outline AND how
//    far the outline is from the stroke. The best wins if its error is under `tolerance`.
// 4. Extra checks reject scribbles: closed strokes must loop around once, without
//    crossing themselves much, and be roughly the length of the shape's outline.

export const ShapeKind = Object.freeze({
  LINE: "line",
  CIRCLE: "circle",
  ELLIPSE: "ellipse",
  RECTANGLE: "rectangle",
  TRIANGLE: "triangle",
});

const RESAMPLE_N = 64;   // points the stroke is resampled to before fitting
const OUTLINE_N = 128;   // points a candidate outline is sampled to for scoring
const CLOSE_RATIO = 0.25; // ends closer than this * bbox diagonal => closed stroke
const CIRCLE_RATIO = 0.8; // ellipse with minor/major >= this becomes a circle

/**
 * A recognized shape (same fields as the Python ShapeResult):
 *   LINE: vertices = 2 endpoints. RECTANGLE: 4 corners. TRIANGLE: 3 corners.
 *   CIRCLE / ELLIPSE: center, radii (semi-axes; equal for a circle), angle (degrees).
 *   error: fit error relative to the shape size (lower is better).
 * Points are [x, y] arrays.
 */
function shape(kind, { vertices = [], center = [0, 0], radii = [0, 0], angle = 0, error = 0 } = {}) {
  return { kind, vertices, center, radii, angle, error };
}

// --- public API ----------------------------------------------------------------

/**
 * Return the shape a stroke looks like, or null if it's freehand.
 * @param points       [{x, y}] or [[x, y]] in pixels
 * @param minSize      strokes whose bounding-box diagonal is smaller (px) are left alone
 * @param tolerance    max fit error, as a fraction of the shape size. Lower = stricter
 * @param axisSnapDeg  lines/rectangles this close to level are straightened. 0 disables
 */
export function recognize(points, { minSize = 40, tolerance = 0.03, axisSnapDeg = 8 } = {}) {
  const raw = dedupe(points.map(toXY));
  if (raw.length < 3) return null;
  const xs = raw.map((p) => p[0]), ys = raw.map((p) => p[1]);
  const diag = Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  if (diag < minSize) return null;
  const pathLen = pathLength(raw);
  const pts = resample(raw, RESAMPLE_N);

  const closed = dist(raw[0], raw[raw.length - 1]) < CLOSE_RATIO * diag;
  if (!closed) return recognizeLine(pts, pathLen, diag, tolerance, axisSnapDeg);
  if (raw.length < 8) return null;
  return recognizeClosed(pts, pathLen, diag, tolerance, axisSnapDeg);
}

/**
 * Turn a shape into stroke points about `spacing` px apart, as [{x, y}] with whole numbers.
 * Edges are filled with points (not just corners) so straight edges stay straight.
 * Closed shapes end on their first point.
 */
export function shapeToPoints(result, spacing = 6) {
  const out = [];
  for (const [x, y] of outline(result, { spacing })) {
    const p = { x: Math.round(x), y: Math.round(y) };
    const last = out[out.length - 1];
    if (!last || last.x !== p.x || last.y !== p.y) out.push(p);
  }
  return out;
}

/**
 * If the drawing's last finished stroke looks like a shape, replace it with a clean
 * one in the same style (color, size, and any other stroke fields). Uses only the
 * Drawing's public methods (undo + a new stroke), so one undo removes the shape.
 * Returns the shape, or null if nothing was snapped.
 */
export function snapLastStroke(drawing, { minSize = 40, tolerance = 0.03, axisSnapDeg = 8, spacing = 6 } = {}) {
  if (drawing.drawing || drawing.strokes.length === 0) return null;
  const stroke = drawing.strokes[drawing.strokes.length - 1];
  if (stroke.eraser) return null;
  const result = recognize(stroke.points, { minSize, tolerance, axisSnapDeg });
  if (!result) return null;
  const { points: _drawn, ...style } = stroke;
  drawing.undo();
  drawing.beginStroke(style);
  for (const p of shapeToPoints(result, spacing)) drawing.addPoint(p);
  drawing.endStroke();
  return result;
}

// --- recognizers ---------------------------------------------------------------

function recognizeLine(pts, pathLen, diag, tolerance, axisSnapDeg) {
  const c = mean(pts);
  const dir = principalAxis(pts, c);
  const t0 = dot(sub(pts[0], c), dir), t1 = dot(sub(pts[pts.length - 1], c), dir);
  let a = add(c, scale(dir, t0));
  let b = add(c, scale(dir, t1));
  const length = dist(a, b);
  if (length < 0.5 * diag || pathLen > 1.25 * length) return null; // wanders or doubles back
  [a, b] = snapLine(a, b, axisSnapDeg);
  const result = shape(ShapeKind.LINE, { vertices: [a, b] });
  const err = fitError(pts, outline(result, { n: OUTLINE_N }), length);
  if (err > tolerance) return null;
  return { ...result, error: err };
}

function recognizeClosed(pts, pathLen, diag, tolerance, axisSnapDeg) {
  // Scribble guards. A simple convex loop goes once around its middle and its own
  // (shoelace) area is close to its convex hull area. Figure-eights, spirals and
  // scribbles fail at least one of these.
  const turning = Math.abs(windingAngle(pts));
  if (!(1.5 * Math.PI <= turning && turning <= 2.6 * Math.PI)) return null;
  const hull = convexHull(pts);
  const hullArea = Math.abs(polygonArea(hull));
  if (hullArea <= 0 || Math.abs(polygonArea(pts)) / hullArea < 0.8) return null;
  const box = minAreaRect(hull);
  if (Math.min(box.w, box.h) < 0.12 * Math.max(box.w, box.h)) {
    return null; // too thin to be a closed shape (e.g. a line drawn back and forth)
  }

  const candidates = [fitRound(pts), fitRectangle(pts, box, axisSnapDeg), fitTriangle(hull)];
  let best = null, bestErr = Infinity;
  for (const cand of candidates) {
    if (!cand) continue;
    const line = outline(cand, { n: OUTLINE_N });
    const perimeter = pathLength([...line, line[0]]);
    // Drawn length should roughly match the outline (allows overshoot / small gaps).
    if (!(0.75 * perimeter <= pathLen && pathLen <= 1.45 * perimeter)) continue;
    const err = fitError(pts, line, diag);
    if (err < bestErr) {
      best = cand;
      bestErr = err;
    }
  }
  if (!best || bestErr > tolerance) return null;
  return { ...best, error: bestErr };
}

function fitRound(pts) {
  const e = fitEllipse(pts);
  if (!e) return null;
  const [a, b] = e.radii;
  if (!(Number.isFinite(a) && Number.isFinite(b)) || Math.min(a, b) <= 0) return null;
  if (Math.min(a, b) / Math.max(a, b) >= CIRCLE_RATIO) {
    const r = (a + b) / 2;
    return shape(ShapeKind.CIRCLE, { center: e.center, radii: [r, r] });
  }
  return shape(ShapeKind.ELLIPSE, { center: e.center, radii: [a, b], angle: e.angle });
}

function fitRectangle(pts, box, axisSnapDeg) {
  let theta = rad(box.angle);
  if (axisSnapDeg > 0) {
    // Rectangles are symmetric every 90 degrees; snap to the nearest axis.
    const off = mod(box.angle + 45, 90) - 45;
    if (Math.abs(off) <= axisSnapDeg) theta = rad(box.angle - off);
  }
  // The min-area box hugs the outermost wobbles, so it's a bit too big.
  // Refine: put each point on its nearest side and move that side to the median.
  const u = [Math.cos(theta), Math.sin(theta)];
  const v = [-u[1], u[0]];
  const c = box.center;
  let local = pts.map((p) => [dot(sub(p, c), u), dot(sub(p, c), v)]);
  const lx = local.map((p) => p[0]), ly = local.map((p) => p[1]);
  const hw = (Math.max(...lx) - Math.min(...lx)) / 2;
  const hh = (Math.max(...ly) - Math.min(...ly)) / 2;
  const mid = [(Math.max(...lx) + Math.min(...lx)) / 2, (Math.max(...ly) + Math.min(...ly)) / 2];
  local = local.map((p) => sub(p, mid));
  const bounds = [-hw, hw, -hh, hh];
  const sides = [[], [], [], []];
  for (const p of local) {
    const d = [Math.abs(p[0] + hw), Math.abs(p[0] - hw), Math.abs(p[1] + hh), Math.abs(p[1] - hh)];
    const k = d.indexOf(Math.min(...d));
    sides[k].push(p[k >> 1]);
  }
  for (let k = 0; k < 4; k++) if (sides[k].length >= 3) bounds[k] = median(sides[k]);
  const [x0, x1, y0, y1] = bounds;
  if (x1 - x0 <= 0 || y1 - y0 <= 0) return null;
  const origin = add(c, add(scale(u, mid[0]), scale(v, mid[1])));
  const corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    .map(([a, b]) => add(origin, add(scale(u, a), scale(v, b))));
  return shape(ShapeKind.RECTANGLE, { vertices: corners });
}

/** Largest-area triangle with corners on the convex hull. */
function fitTriangle(hull) {
  const n = hull.length;
  if (n < 3) return null;
  let best = -1, verts = null;
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      for (let k = j + 1; k < n; k++) {
        const area = Math.abs(cross(sub(hull[j], hull[i]), sub(hull[k], hull[i])));
        if (area > best) {
          best = area;
          verts = [hull[i], hull[j], hull[k]];
        }
      }
    }
  }
  return shape(ShapeKind.TRIANGLE, { vertices: verts.map((p) => [p[0], p[1]]) });
}

// --- outlines ------------------------------------------------------------------

/**
 * Sample the clean shape. With `n`: exactly n points (closed shapes don't repeat the
 * start). Otherwise points about `spacing` apart, and closed shapes repeat the start.
 */
function outline(result, { n = null, spacing = 6 } = {}) {
  const { kind } = result;
  if (kind === ShapeKind.CIRCLE || kind === ShapeKind.ELLIPSE) {
    const [a, b] = result.radii;
    const perim = Math.PI * (3 * (a + b) - Math.sqrt((3 * a + b) * (a + 3 * b))); // Ramanujan
    const count = n ?? Math.max(16, Math.ceil(perim / spacing));
    const step = n === null ? (2 * Math.PI) / (count - 1) : (2 * Math.PI) / count;
    const th = rad(result.angle);
    const [cx, cy] = result.center;
    const out = [];
    for (let i = 0; i < count; i++) {
      const x = a * Math.cos(i * step), y = b * Math.sin(i * step);
      out.push([cx + x * Math.cos(th) - y * Math.sin(th), cy + x * Math.sin(th) + y * Math.cos(th)]);
    }
    return out;
  }
  const verts = result.vertices;
  const closed = kind !== ShapeKind.LINE;
  const corners = closed ? [...verts, verts[0]] : verts;
  if (n !== null) return closed ? resample(corners, n + 1).slice(0, -1) : resample(corners, n);
  // Densify each edge, keeping the exact corners.
  const out = [corners[0]];
  for (let i = 0; i + 1 < corners.length; i++) {
    const p = corners[i], q = corners[i + 1];
    const steps = Math.max(1, Math.ceil(dist(p, q) / spacing));
    for (let s = 1; s <= steps; s++) out.push(add(p, scale(sub(q, p), s / steps)));
  }
  return out;
}

// --- geometry helpers ------------------------------------------------------------

const toXY = (p) => (Array.isArray(p) ? [Number(p[0]), Number(p[1])] : [Number(p.x), Number(p.y)]);
const add = (a, b) => [a[0] + b[0], a[1] + b[1]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const scale = (a, k) => [a[0] * k, a[1] * k];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1];
const cross = (a, b) => a[0] * b[1] - a[1] * b[0];
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const rad = (deg) => (deg * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;
/** Modulo that is always >= 0 (like Python's %). */
const mod = (a, n) => ((a % n) + n) % n;

function mean(pts) {
  let x = 0, y = 0;
  for (const p of pts) {
    x += p[0];
    y += p[1];
  }
  return [x / pts.length, y / pts.length];
}

function median(values) {
  const s = [...values].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

/** Unit direction of the best-fit line through pts (first principal axis). */
function principalAxis(pts, c) {
  let sxx = 0, sxy = 0, syy = 0;
  for (const p of pts) {
    const dx = p[0] - c[0], dy = p[1] - c[1];
    sxx += dx * dx;
    sxy += dx * dy;
    syy += dy * dy;
  }
  const th = 0.5 * Math.atan2(2 * sxy, sxx - syy);
  return [Math.cos(th), Math.sin(th)];
}

function snapLine(a, b, axisSnapDeg) {
  if (axisSnapDeg <= 0) return [a, b];
  const d = sub(b, a);
  const angle = deg(Math.atan2(d[1], d[0]));
  const off = mod(angle + 45, 90) - 45;
  if (Math.abs(off) > axisSnapDeg) return [a, b];
  const m = scale(add(a, b), 0.5), half = Math.hypot(d[0], d[1]) / 2;
  const th = rad(angle - off);
  const u = [Math.cos(th), Math.sin(th)];
  return [sub(m, scale(u, half)), add(m, scale(u, half))];
}

/** Mean distance stroke->outline and outline->stroke (the worse one), / scale. */
function fitError(pts, line, size) {
  const toLine = new Array(pts.length).fill(Infinity);
  const toPts = new Array(line.length).fill(Infinity);
  for (let i = 0; i < pts.length; i++) {
    for (let j = 0; j < line.length; j++) {
      const d = dist(pts[i], line[j]);
      if (d < toLine[i]) toLine[i] = d;
      if (d < toPts[j]) toPts[j] = d;
    }
  }
  const avg = (a) => a.reduce((s, v) => s + v, 0) / a.length;
  return Math.max(avg(toLine), avg(toPts)) / Math.max(size, 1e-9);
}

function dedupe(pts) {
  return pts.filter((p, i) => i === 0 || p[0] !== pts[i - 1][0] || p[1] !== pts[i - 1][1]);
}

function pathLength(pts) {
  let total = 0;
  for (let i = 1; i < pts.length; i++) total += dist(pts[i - 1], pts[i]);
  return total;
}

/** n points evenly spaced along the polyline (by arc length). */
function resample(pts, n) {
  const cum = [0];
  for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + dist(pts[i - 1], pts[i]));
  const total = cum[cum.length - 1];
  if (total === 0) return Array.from({ length: n }, () => [pts[0][0], pts[0][1]]);
  const out = [];
  let j = 0;
  for (let i = 0; i < n; i++) {
    const t = n === 1 ? 0 : (total * i) / (n - 1);
    while (j < cum.length - 2 && cum[j + 1] < t) j++;
    const span = cum[j + 1] - cum[j];
    const f = span > 0 ? Math.min(1, Math.max(0, (t - cum[j]) / span)) : 0;
    out.push([pts[j][0] + (pts[j + 1][0] - pts[j][0]) * f, pts[j][1] + (pts[j + 1][1] - pts[j][1]) * f]);
  }
  return out;
}

/**
 * Signed angle swept around the centroid along the path (about +-2*pi per loop).
 * Unlike summing turns at each step, this isn't confused by sharp corners.
 */
function windingAngle(pts) {
  const c = mean(pts);
  let total = 0, prev = null;
  for (const p of pts) {
    const a = Math.atan2(p[1] - c[1], p[0] - c[0]);
    if (prev !== null) total += mod(a - prev + Math.PI, 2 * Math.PI) - Math.PI;
    prev = a;
  }
  return total;
}

/** Signed shoelace area of the closed polygon through pts. */
function polygonArea(pts) {
  let s = 0;
  for (let i = 0; i < pts.length; i++) s += cross(pts[i], pts[(i + 1) % pts.length]);
  return s / 2;
}

// --- OpenCV replacements -----------------------------------------------------------

/** Convex hull (Andrew's monotone chain), without collinear points. */
export function convexHull(pts) {
  const p = [...pts].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const half = (list) => {
    const h = [];
    for (const q of list) {
      while (h.length >= 2 && cross(sub(h[h.length - 1], h[h.length - 2]), sub(q, h[h.length - 2])) <= 0) h.pop();
      h.push(q);
    }
    h.pop();
    return h;
  };
  return [...half(p), ...half([...p].reverse())];
}

/**
 * Smallest-area rotated rectangle around a convex hull (rotating calipers).
 * Returns {center, w, h, angle}; angle (degrees) is the direction of the `w` side.
 */
export function minAreaRect(hull) {
  if (hull.length === 0) return { center: [0, 0], w: 0, h: 0, angle: 0 };
  let best = null;
  const edges = hull.length === 1 ? 1 : hull.length;
  for (let i = 0; i < edges; i++) {
    const e = sub(hull[(i + 1) % hull.length], hull[i]);
    const len = Math.hypot(e[0], e[1]);
    const u = len > 0 ? [e[0] / len, e[1] / len] : [1, 0];
    const v = [-u[1], u[0]];
    let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    for (const p of hull) {
      const a = dot(p, u), b = dot(p, v);
      u0 = Math.min(u0, a); u1 = Math.max(u1, a);
      v0 = Math.min(v0, b); v1 = Math.max(v1, b);
    }
    const area = (u1 - u0) * (v1 - v0);
    if (!best || area < best.area) {
      best = {
        area,
        center: add(scale(u, (u0 + u1) / 2), scale(v, (v0 + v1) / 2)),
        w: u1 - u0,
        h: v1 - v0,
        angle: deg(Math.atan2(u[1], u[0])),
      };
    }
  }
  const { area: _area, ...rect } = best;
  return rect;
}

/**
 * Least-squares ellipse through the points (Fitzgibbon's direct fit, in the
 * numerically stable form by Halir & Flusser). Returns {center, radii: [a, b],
 * angle} with `angle` (degrees) the direction of the `a` axis, or null.
 */
export function fitEllipse(pts) {
  if (pts.length < 5) return null;
  // Normalize so the matrices stay well conditioned.
  const c = mean(pts);
  const s = Math.sqrt(pts.reduce((acc, p) => acc + (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2, 0) / pts.length) || 1;
  const S1 = zeros(), S2 = zeros(), S3 = zeros();
  for (const p of pts) {
    const x = (p[0] - c[0]) / s, y = (p[1] - c[1]) / s;
    const d1 = [x * x, x * y, y * y], d2 = [x, y, 1];
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        S1[i][j] += d1[i] * d1[j];
        S2[i][j] += d1[i] * d2[j];
        S3[i][j] += d2[i] * d2[j];
      }
    }
  }
  const S3inv = inverse3(S3);
  if (!S3inv) return null;
  const T = matmul(S3inv, transpose(S2)).map((row) => row.map((v) => -v));
  const R = matmul(S2, T);
  const M0 = S1.map((row, i) => row.map((v, j) => v + R[i][j]));
  // Multiply by the inverse of the constraint matrix [[0,0,2],[0,-1,0],[2,0,0]].
  const M = [M0[2].map((v) => v / 2), M0[1].map((v) => -v), M0[0].map((v) => v / 2)];

  let a1 = null;
  for (const lambda of eigenvalues3(M)) {
    const vec = nullVector3(M.map((row, i) => row.map((v, j) => v - (i === j ? lambda : 0))));
    if (vec && 4 * vec[0] * vec[2] - vec[1] * vec[1] > 0) {
      a1 = vec;
      break;
    }
  }
  if (!a1) return null;
  const a2 = T.map((row) => dot3(row, a1));
  const [A, B, C] = a1, [D, E, F] = a2;

  const den = B * B - 4 * A * C;
  if (den >= 0) return null;
  const x0 = (2 * C * D - B * E) / den, y0 = (2 * A * E - B * D) / den;
  const f0 = A * x0 * x0 + B * x0 * y0 + C * y0 * y0 + D * x0 + E * y0 + F;
  const th = 0.5 * Math.atan2(B, A - C);
  const cs = Math.cos(th), sn = Math.sin(th);
  const l1 = A * cs * cs + B * cs * sn + C * sn * sn;
  const l2 = A * sn * sn - B * cs * sn + C * cs * cs;
  const ra = Math.sqrt(-f0 / l1), rb = Math.sqrt(-f0 / l2);
  if (!Number.isFinite(ra) || !Number.isFinite(rb)) return null;
  return { center: [c[0] + x0 * s, c[1] + y0 * s], radii: [ra * s, rb * s], angle: deg(th) };
}

// Small 3x3 linear algebra for fitEllipse.
const zeros = () => [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const transpose = (m) => m[0].map((_, j) => m.map((row) => row[j]));
const matmul = (a, b) => a.map((row) => b[0].map((_, j) => row.reduce((acc, v, k) => acc + v * b[k][j], 0)));
const cross3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

function inverse3(m) {
  const det = dot3(m[0], cross3(m[1], m[2]));
  if (Math.abs(det) < 1e-12) return null;
  // Rows of the inverse transpose are cross products of the rows.
  const adjT = [cross3(m[1], m[2]), cross3(m[2], m[0]), cross3(m[0], m[1])];
  return transpose(adjT).map((row) => row.map((v) => v / det));
}

/** Real eigenvalues of a 3x3 matrix (roots of its characteristic cubic). */
function eigenvalues3(m) {
  const tr = m[0][0] + m[1][1] + m[2][2];
  const minors = m[0][0] * m[1][1] - m[0][1] * m[1][0]
    + m[0][0] * m[2][2] - m[0][2] * m[2][0]
    + m[1][1] * m[2][2] - m[1][2] * m[2][1];
  const det = dot3(m[0], cross3(m[1], m[2]));
  // l^3 + a l^2 + b l + c = 0
  const a = -tr, b = minors, c = -det;
  const p = b - (a * a) / 3;
  const q = (2 * a * a * a) / 27 - (a * b) / 3 + c;
  const disc = (q * q) / 4 + (p * p * p) / 27;
  if (disc > 0) {
    const r = Math.sqrt(disc);
    return [Math.cbrt(-q / 2 + r) + Math.cbrt(-q / 2 - r) - a / 3];
  }
  const r = Math.sqrt(Math.max(0, -p / 3));
  if (r === 0) return [-a / 3];
  const phi = Math.acos(Math.min(1, Math.max(-1, -q / (2 * r * r * r))));
  return [0, 1, 2].map((k) => 2 * r * Math.cos((phi - 2 * Math.PI * k) / 3) - a / 3);
}

/** A unit vector v with m v = 0, for a (nearly) singular 3x3 matrix m. */
function nullVector3(m) {
  let best = null, bestLen = 0;
  for (const [i, j] of [[0, 1], [0, 2], [1, 2]]) {
    const v = cross3(m[i], m[j]);
    const len = Math.hypot(...v);
    if (len > bestLen) {
      best = v;
      bestLen = len;
    }
  }
  return bestLen > 0 ? best.map((x) => x / bestLen) : null;
}
