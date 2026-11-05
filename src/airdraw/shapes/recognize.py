"""Recognize hand-drawn shapes and turn them into clean ones.

Everything here is pure geometry on lists of (x, y) pixel points, so it can be
tested without a camera.

    result = recognize(points)          # ShapeResult or None
    if result is not None:
        clean = shape_to_points(result)  # list of (x, y) ints, ready for a stroke

How it works:
1. Resample the stroke to evenly spaced points (so slow and fast drawing look alike).
2. Open stroke (ends far apart): only a straight line is possible.
   Closed stroke (ends close together): try circle/ellipse, rectangle, triangle.
3. Each candidate is scored by how far the stroke is from the clean outline AND how far
   the outline is from the stroke (both ways, so a shape can't match half a stroke).
   The best candidate wins if its error is under `tolerance`.
4. Extra checks reject scribbles: closed strokes must loop around once, without
   crossing themselves much, and must be roughly the length of the shape's outline.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

PointLike = Sequence[float]
Point = tuple[float, float]

_RESAMPLE_N = 64       # points the stroke is resampled to before fitting
_OUTLINE_N = 128       # points a candidate outline is sampled to for scoring
_CLOSE_RATIO = 0.25    # ends closer than this * bbox diagonal => closed stroke
_CIRCLE_RATIO = 0.8    # ellipse with minor/major >= this becomes a circle


class ShapeKind(Enum):
    LINE = "line"
    CIRCLE = "circle"
    ELLIPSE = "ellipse"
    RECTANGLE = "rectangle"
    TRIANGLE = "triangle"


@dataclass(frozen=True)
class ShapeResult:
    """A recognized shape.

    LINE: `vertices` = 2 endpoints. RECTANGLE: 4 corners. TRIANGLE: 3 corners.
    CIRCLE / ELLIPSE: `center`, `radii` (semi-axes; equal for a circle) and `angle`
    (rotation of the first axis, degrees).
    `error` is the fit error relative to the shape size (lower is better).
    """

    kind: ShapeKind
    vertices: tuple[Point, ...] = ()
    center: Point = (0.0, 0.0)
    radii: tuple[float, float] = (0.0, 0.0)
    angle: float = 0.0
    error: float = 0.0


# --- public API ---------------------------------------------------------------


def recognize(
    points: Sequence[PointLike],
    *,
    min_size: float = 40.0,
    tolerance: float = 0.03,
    axis_snap_deg: float = 8.0,
) -> ShapeResult | None:
    """Return the shape a stroke looks like, or None if it's freehand.

    min_size: strokes whose bounding-box diagonal is smaller (pixels) are left alone.
    tolerance: max fit error, as a fraction of the shape size. Lower = stricter.
    axis_snap_deg: lines and rectangles within this many degrees of horizontal/vertical
        are straightened. 0 disables.
    """
    raw = _dedupe(np.asarray(points, dtype=np.float64).reshape(-1, 2))
    if len(raw) < 3:
        return None
    diag = float(np.linalg.norm(raw.max(axis=0) - raw.min(axis=0)))
    if diag < min_size:
        return None
    path_len = _path_length(raw)
    pts = _resample(raw, _RESAMPLE_N)

    closed = np.linalg.norm(raw[0] - raw[-1]) < _CLOSE_RATIO * diag
    if not closed:
        return _recognize_line(pts, path_len, diag, tolerance, axis_snap_deg)
    if len(raw) < 8:
        return None
    return _recognize_closed(pts, path_len, diag, tolerance, axis_snap_deg)


def shape_to_points(result: ShapeResult, spacing: float = 6.0) -> list[tuple[int, int]]:
    """Turn a ShapeResult into stroke points about `spacing` pixels apart.

    Edges are filled with points (not just corners) so that curve smoothing on the
    canvas keeps straight edges straight. Closed shapes end on their first point.
    """
    outline = _outline(result, spacing=spacing)
    out: list[tuple[int, int]] = []
    for x, y in outline:
        p = (int(round(x)), int(round(y)))
        if not out or out[-1] != p:
            out.append(p)
    return out


# --- recognizers --------------------------------------------------------------


def _recognize_line(pts, path_len, diag, tolerance, axis_snap_deg) -> ShapeResult | None:
    center = pts.mean(axis=0)
    _, _, vt = np.linalg.svd(pts - center)
    direction = vt[0]
    t = (pts - center) @ direction
    a = center + direction * t[0]
    b = center + direction * t[-1]
    length = float(np.linalg.norm(b - a))
    if length < 0.5 * diag or path_len > 1.25 * length:
        return None  # wanders or doubles back
    a, b = _snap_line(a, b, axis_snap_deg)
    result = ShapeResult(ShapeKind.LINE, vertices=(_pt(a), _pt(b)))
    err = _fit_error(pts, _outline(result, n=_OUTLINE_N), length)
    if err > tolerance:
        return None
    return _with_error(result, err)


def _recognize_closed(pts, path_len, diag, tolerance, axis_snap_deg) -> ShapeResult | None:
    # Scribble guards. A simple convex loop goes once around its middle and its
    # own (shoelace) area is close to its convex hull area. Figure-eights, spirals and
    # scribbles fail at least one of these.
    turning = abs(_winding_angle(pts))
    if not (1.5 * math.pi <= turning <= 2.6 * math.pi):
        return None
    hull = cv2.convexHull(pts.astype(np.float32)).reshape(-1, 2).astype(np.float64)
    hull_area = _polygon_area(hull)
    if hull_area <= 0 or abs(_polygon_area(pts)) / hull_area < 0.8:
        return None
    (_, _), (w, h), _ = cv2.minAreaRect(pts.astype(np.float32))
    if min(w, h) < 0.12 * max(w, h):
        return None  # too thin to be a closed shape (e.g. a line drawn back and forth)

    candidates = [
        _fit_round(pts),
        _fit_rectangle(pts, axis_snap_deg),
        _fit_triangle(hull),
    ]
    best: ShapeResult | None = None
    best_err = math.inf
    for cand in candidates:
        if cand is None:
            continue
        outline = _outline(cand, n=_OUTLINE_N)
        perimeter = _path_length(np.vstack([outline, outline[:1]]))
        # Drawn length should roughly match the outline (allows overshoot / small gaps).
        if not (0.75 * perimeter <= path_len <= 1.45 * perimeter):
            continue
        err = _fit_error(pts, outline, diag)
        if err < best_err:
            best, best_err = cand, err
    if best is None or best_err > tolerance:
        return None
    return _with_error(best, best_err)


def _fit_round(pts) -> ShapeResult | None:
    try:
        (cx, cy), (w, h), angle = cv2.fitEllipse(pts.astype(np.float32))
    except cv2.error:
        return None
    a, b = w / 2.0, h / 2.0
    if not (math.isfinite(a) and math.isfinite(b)) or min(a, b) <= 0:
        return None
    if min(a, b) / max(a, b) >= _CIRCLE_RATIO:
        r = (a + b) / 2.0
        return ShapeResult(ShapeKind.CIRCLE, center=(cx, cy), radii=(r, r))
    return ShapeResult(ShapeKind.ELLIPSE, center=(cx, cy), radii=(a, b), angle=angle)


def _fit_rectangle(pts, axis_snap_deg) -> ShapeResult | None:
    (cx, cy), _, angle = cv2.minAreaRect(pts.astype(np.float32))
    theta = math.radians(angle)
    if axis_snap_deg > 0:
        # Rectangles are symmetric every 90 degrees; snap to the nearest axis.
        off = (angle + 45.0) % 90.0 - 45.0
        if abs(off) <= axis_snap_deg:
            theta = math.radians(angle - off)
    # minAreaRect hugs the outermost wobbles, so the box is a bit too big.
    # Refine: put each point on its nearest side and move that side to the median.
    u = np.array([math.cos(theta), math.sin(theta)])
    v = np.array([-u[1], u[0]])
    c = np.array([cx, cy])
    local = np.column_stack([(pts - c) @ u, (pts - c) @ v])
    hw = (local[:, 0].max() - local[:, 0].min()) / 2
    hh = (local[:, 1].max() - local[:, 1].min()) / 2
    mid = np.array([(local[:, 0].max() + local[:, 0].min()) / 2,
                    (local[:, 1].max() + local[:, 1].min()) / 2])
    local = local - mid
    dists = np.column_stack([
        np.abs(local[:, 0] + hw), np.abs(local[:, 0] - hw),
        np.abs(local[:, 1] + hh), np.abs(local[:, 1] - hh),
    ])
    side = dists.argmin(axis=1)
    bounds = [-hw, hw, -hh, hh]
    for k in range(4):
        sel = side == k
        if sel.sum() >= 3:
            bounds[k] = float(np.median(local[sel, k // 2]))
    x0, x1, y0, y1 = bounds
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    corners_local = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    origin = c + mid[0] * u + mid[1] * v
    corners = tuple(_pt(origin + lx * u + ly * v) for lx, ly in corners_local)
    return ShapeResult(ShapeKind.RECTANGLE, vertices=corners)


def _fit_triangle(hull) -> ShapeResult | None:
    """Largest-area triangle with corners on the convex hull."""
    n = len(hull)
    if n < 3:
        return None
    i, j, k = np.array(np.meshgrid(np.arange(n), np.arange(n), np.arange(n), indexing="ij"))
    mask = (i < j) & (j < k)
    i, j, k = i[mask], j[mask], k[mask]
    a, b, c = hull[i], hull[j], hull[k]
    area = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
                  - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    best = int(area.argmax())
    verts = (_pt(a[best]), _pt(b[best]), _pt(c[best]))
    return ShapeResult(ShapeKind.TRIANGLE, vertices=verts)


# --- outlines -----------------------------------------------------------------


def _outline(result: ShapeResult, n: int | None = None, spacing: float = 6.0) -> np.ndarray:
    """Sample the clean shape. With `n`: exactly n points (closed shapes don't repeat
    the start). Otherwise points about `spacing` apart, closed shapes repeat the start."""
    kind = result.kind
    if kind in (ShapeKind.CIRCLE, ShapeKind.ELLIPSE):
        a, b = result.radii
        perim = math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))  # Ramanujan
        count = n if n is not None else max(16, int(math.ceil(perim / spacing)))
        t = np.linspace(0, 2 * math.pi, count, endpoint=n is None)
        th = math.radians(result.angle)
        x, y = a * np.cos(t), b * np.sin(t)
        cx, cy = result.center
        return np.column_stack([cx + x * math.cos(th) - y * math.sin(th),
                                cy + x * math.sin(th) + y * math.cos(th)])

    verts = np.asarray(result.vertices, dtype=np.float64)
    closed = kind != ShapeKind.LINE
    corners = np.vstack([verts, verts[:1]]) if closed else verts
    if n is not None:
        return _resample(corners, n + 1)[:-1] if closed else _resample(corners, n)
    # Densify each edge, keeping the exact corners.
    out = [corners[0]]
    for p, q in zip(corners[:-1], corners[1:], strict=False):
        steps = max(1, int(math.ceil(np.linalg.norm(q - p) / spacing)))
        for s in range(1, steps + 1):
            out.append(p + (q - p) * s / steps)
    return np.asarray(out)


# --- geometry helpers -----------------------------------------------------------


def _snap_line(a, b, axis_snap_deg):
    if axis_snap_deg <= 0:
        return a, b
    d = b - a
    angle = math.degrees(math.atan2(d[1], d[0]))
    off = (angle + 45.0) % 90.0 - 45.0
    if abs(off) > axis_snap_deg:
        return a, b
    mid, half = (a + b) / 2, np.linalg.norm(d) / 2
    th = math.radians(angle - off)
    u = np.array([math.cos(th), math.sin(th)])
    return mid - u * half, mid + u * half


def _fit_error(pts: np.ndarray, outline: np.ndarray, scale: float) -> float:
    """Mean distance stroke->outline and outline->stroke (the worse one), / scale."""
    d = np.linalg.norm(pts[:, None, :] - outline[None, :, :], axis=2)
    return float(max(d.min(axis=1).mean(), d.min(axis=0).mean()) / max(scale, 1e-9))


def _dedupe(pts: np.ndarray) -> np.ndarray:
    if len(pts) == 0:
        return pts
    keep = np.ones(len(pts), bool)
    keep[1:] = np.any(np.diff(pts, axis=0) != 0, axis=1)
    return pts[keep]


def _path_length(pts: np.ndarray) -> float:
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())


def _resample(pts: np.ndarray, n: int) -> np.ndarray:
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    if cum[-1] == 0:
        return np.repeat(pts[:1], n, axis=0)
    t = np.linspace(0, cum[-1], n)
    return np.column_stack([np.interp(t, cum, pts[:, 0]), np.interp(t, cum, pts[:, 1])])


def _winding_angle(pts: np.ndarray) -> float:
    """Signed angle swept around the centroid along the path (about +-2*pi per loop).

    Unlike summing turns at each step, this doesn't get confused by sharp corners."""
    rel = pts - pts.mean(axis=0)
    ang = np.arctan2(rel[:, 1], rel[:, 0])
    step = (np.diff(ang) + math.pi) % (2 * math.pi) - math.pi
    return float(step.sum())


def _polygon_area(pts: np.ndarray) -> float:
    """Signed shoelace area of the closed polygon through pts."""
    x, y = pts[:, 0], pts[:, 1]
    return float(0.5 * (np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _pt(p) -> Point:
    return (float(p[0]), float(p[1]))


def _with_error(result: ShapeResult, err: float) -> ShapeResult:
    return ShapeResult(result.kind, result.vertices, result.center, result.radii,
                       result.angle, err)
