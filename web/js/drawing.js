// The drawing: a list of strokes with undo and clear, plus helpers that render
// strokes with any CanvasRenderingContext2D-like object (so tests can use a fake).

export class Drawing {
  constructor({ minDistance = 1 } = {}) {
    this.minDistance = minDistance; // ignore points closer than this to the last one
    this.strokes = [];
    this.current = null;
    this.version = 0; // bumps whenever finished strokes change (for re-rendering)
  }

  get drawing() {
    return this.current !== null;
  }

  get erasing() {
    return this.current !== null && this.current.eraser;
  }

  /** Start a stroke. Extra style fields (e.g. a brush name) are kept on the stroke. */
  beginStroke({ color, size, eraser = false, ...style }) {
    this.endStroke();
    this.current = { ...style, color, size, eraser, points: [] };
  }

  addPoint(point) {
    if (!this.current) return false;
    const pts = this.current.points;
    const last = pts[pts.length - 1];
    if (last && Math.hypot(point.x - last.x, point.y - last.y) < this.minDistance) return false;
    pts.push({ x: point.x, y: point.y });
    return true;
  }

  /** Finish the current stroke. Returns it, or null if there was nothing to keep. */
  endStroke() {
    const stroke = this.current;
    this.current = null;
    if (stroke && stroke.points.length > 0) {
      this.strokes.push(stroke);
      this.version += 1;
      return stroke;
    }
    return null;
  }

  undo() {
    this.endStroke();
    if (this.strokes.length === 0) return false;
    this.strokes.pop();
    this.version += 1;
    return true;
  }

  clear() {
    this.current = null;
    if (this.strokes.length) this.version += 1;
    this.strokes = [];
  }

  /** True when there is no visible paint (only eraser strokes, or nothing). */
  get isEmpty() {
    return !this.strokes.some((s) => !s.eraser);
  }
}

/** Draw one stroke. Smooth curves through midpoints so fast moves don't look jagged. */
export function renderStroke(ctx, stroke) {
  const pts = stroke.points;
  if (pts.length === 0) return;
  ctx.save();
  ctx.globalCompositeOperation = stroke.eraser ? "destination-out" : "source-over";
  ctx.strokeStyle = stroke.eraser ? "#000" : stroke.color;
  ctx.fillStyle = ctx.strokeStyle;
  ctx.lineWidth = stroke.size;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  if (pts.length === 1) {
    ctx.beginPath();
    ctx.arc(pts[0].x, pts[0].y, stroke.size / 2, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length - 1; i++) {
      const mx = (pts[i].x + pts[i + 1].x) / 2;
      const my = (pts[i].y + pts[i + 1].y) / 2;
      ctx.quadraticCurveTo(pts[i].x, pts[i].y, mx, my);
    }
    const end = pts[pts.length - 1];
    ctx.lineTo(end.x, end.y);
    ctx.stroke();
  }
  ctx.restore();
}

export function renderStrokes(ctx, strokes, width, height) {
  ctx.clearRect(0, 0, width, height);
  for (const s of strokes) renderStroke(ctx, s);
}

/** File name like airdraw-20261105-142233.png (local time). */
export function pngFileName(date = new Date()) {
  const p = (n) => String(n).padStart(2, "0");
  return `airdraw-${date.getFullYear()}${p(date.getMonth() + 1)}${p(date.getDate())}`
    + `-${p(date.getHours())}${p(date.getMinutes())}${p(date.getSeconds())}.png`;
}
