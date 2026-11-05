"""Shape snapping tests with generated hand-drawn (wobbly) shapes and scribbles."""

from __future__ import annotations

import math

import numpy as np
import pytest

from airdraw.canvas import Canvas
from airdraw.config import Config
from airdraw.shapes import (
    ShapeKind,
    ShapeResult,
    recognize,
    shape_to_points,
    snap_last_stroke,
)

SEEDS = range(40)


# --- generators ------------------------------------------------------------------


def _densify(corners, n):
    """n points evenly along a polyline."""
    corners = np.asarray(corners, float)
    seg = np.linalg.norm(np.diff(corners, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, cum[-1], n)
    return np.column_stack([np.interp(t, cum, corners[:, 0]), np.interp(t, cum, corners[:, 1])])


def _wobble(pts, rng, size, amount=0.02, jitter=0.006):
    """Hand-like noise: slow drift sideways to the path plus a little per-point jitter."""
    n = len(pts)
    t = np.linspace(0, 1, n)
    d = np.gradient(pts, axis=0)
    normal = np.column_stack([-d[:, 1], d[:, 0]])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    drift = np.zeros(n)
    for k in (1, 2, 3, 5):
        drift += rng.normal(0, amount / k) * np.sin(2 * math.pi * k * t + rng.uniform(0, 6.3))
    out = pts + normal * (drift * size)[:, None]
    return out + rng.normal(0, jitter * size, out.shape)


def _close_loop(outline, rng, n, close_error=0.08):
    """Walk a closed outline from a random start, overshooting or stopping a bit short."""
    outline = np.asarray(outline, float)
    start = rng.integers(len(outline))
    loop = np.roll(outline, -start, axis=0)
    frac = 1 + rng.uniform(-close_error, close_error)
    whole = np.vstack([loop, loop, loop[:1]])
    seg = np.linalg.norm(np.diff(whole, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, cum[-1] / 2 * frac, n)
    return np.column_stack([np.interp(t, cum, whole[:, 0]), np.interp(t, cum, whole[:, 1])])


def _rot(pts, deg, center):
    th = math.radians(deg)
    r = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    return (np.asarray(pts) - center) @ r.T + center


def _to_stroke(pts):
    return [(int(round(x)), int(round(y))) for x, y in pts]


def wobbly_line(seed):
    rng = np.random.default_rng(seed)
    length = rng.uniform(150, 500)
    angle = rng.uniform(0, 180)
    a = np.array([640.0, 360.0])
    b = a + length * np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle))])
    pts = _densify([a, b], int(rng.integers(20, 80)))
    return _to_stroke(_wobble(pts, rng, length, amount=0.012, jitter=0.004))


def wobbly_circle(seed, aspect=1.0):
    rng = np.random.default_rng(seed)
    r = rng.uniform(60, 250)
    t = np.linspace(0, 2 * math.pi, 200, endpoint=False)
    outline = np.column_stack([640 + r * np.cos(t), 360 + r * aspect * np.sin(t)])
    outline = _rot(outline, rng.uniform(0, 180), np.array([640, 360]))
    if rng.random() < 0.5:
        outline = outline[::-1]  # either direction
    pts = _close_loop(outline, rng, int(rng.integers(40, 120)))
    return _to_stroke(_wobble(pts, rng, 2 * r))


def wobbly_polygon(seed, corners):
    rng = np.random.default_rng(seed)
    pts = _densify(np.vstack([corners, corners[:1]]), 400)[:-1]
    if rng.random() < 0.5:
        pts = pts[::-1]
    size = float(np.linalg.norm(np.ptp(np.asarray(corners), axis=0)))
    pts = _close_loop(pts, rng, int(rng.integers(50, 130)))
    return _to_stroke(_wobble(pts, rng, size))


def wobbly_rectangle(seed, tilt=None):
    rng = np.random.default_rng(seed + 1000)
    w, h = rng.uniform(100, 450), rng.uniform(100, 350)
    c = np.array([640.0, 360.0])
    corners = c + np.array([[-w, -h], [w, -h], [w, h], [-w, h]]) / 2
    angle = rng.uniform(-30, 30) if tilt is None else tilt
    return wobbly_polygon(seed, _rot(corners, angle, c))


def wobbly_triangle(seed):
    rng = np.random.default_rng(seed + 2000)
    c = np.array([640.0, 360.0])
    # Random but not too flat triangle: corners at spread-out angles.
    base = rng.uniform(0, 360)
    angles = base + np.array([0, rng.uniform(100, 140), rng.uniform(220, 260)])
    r = rng.uniform(100, 250)
    corners = c + r * np.column_stack([np.cos(np.radians(angles)), np.sin(np.radians(angles))])
    return wobbly_polygon(seed, corners)


def random_walk(seed):
    """Wandering scribble with momentum."""
    rng = np.random.default_rng(seed + 3000)
    p, heading, out = np.array([640.0, 360.0]), rng.uniform(0, 6.3), []
    for _ in range(int(rng.integers(40, 150))):
        heading += rng.normal(0, 0.7)
        p = p + 12 * np.array([math.cos(heading), math.sin(heading)])
        out.append(p.copy())
    return _to_stroke(out)


def random_jumps(seed):
    """Lines between random points: a zig-zag mess."""
    rng = np.random.default_rng(seed + 4000)
    corners = rng.uniform([400, 150], [900, 550], (int(rng.integers(6, 12)), 2))
    return _to_stroke(_densify(corners, 120))


def closed_scribble(seed):
    """A messy scribble that happens to end where it started."""
    pts = np.asarray(random_jumps(seed), float)
    pts = np.vstack([pts, _densify([pts[-1], pts[0]], 20)])
    return _to_stroke(pts)


def back_and_forth(seed):
    rng = np.random.default_rng(seed + 5000)
    a, b = np.array([400.0, 360.0]), np.array([800.0, 380.0])
    return _to_stroke(_wobble(_densify([a, b, a, b], 90), rng, 400, 0.005))


def figure_eight(seed):
    rng = np.random.default_rng(seed + 6000)
    t = np.linspace(0, 2 * math.pi, 120)
    pts = np.column_stack([640 + 200 * np.sin(t), 360 + 120 * np.sin(2 * t)])
    return _to_stroke(_wobble(pts, rng, 400))


def spiral(seed):
    rng = np.random.default_rng(seed + 7000)
    t = np.linspace(0, 4 * math.pi, 150)
    r = 30 + 20 * t
    pts = np.column_stack([640 + r * np.cos(t), 360 + r * np.sin(t)])
    return _to_stroke(_wobble(pts, rng, 400, 0.01))


def arc(seed):
    """Open curve like a 'C' or 'U'."""
    rng = np.random.default_rng(seed + 8000)
    span = rng.uniform(math.pi * 0.6, math.pi * 1.3)
    t = np.linspace(0, span, 80) + rng.uniform(0, 6.3)
    pts = np.column_stack([640 + 180 * np.cos(t), 360 + 180 * np.sin(t)])
    return _to_stroke(_wobble(pts, rng, 360, 0.01))


def check_mark(seed):
    """Open 'L' / 'V' shape."""
    rng = np.random.default_rng(seed + 9000)
    pts = _densify([[500, 300], [600, 450], [850, 200]], 80)
    return _to_stroke(_wobble(pts, rng, 300, 0.01))


def star(seed):
    rng = np.random.default_rng(seed + 10000)
    t = np.radians(np.arange(5) * 144 - 90)
    corners = np.column_stack([640 + 200 * np.cos(t), 360 + 200 * np.sin(t)])
    return wobbly_polygon(int(rng.integers(1000)), corners)


# --- recognition of shapes ------------------------------------------------------------


SHAPES = {
    ShapeKind.LINE: wobbly_line,
    ShapeKind.CIRCLE: wobbly_circle,
    ShapeKind.ELLIPSE: lambda seed: wobbly_circle(seed, aspect=0.5),
    ShapeKind.RECTANGLE: wobbly_rectangle,
    ShapeKind.TRIANGLE: wobbly_triangle,
}


@pytest.mark.parametrize("kind", list(SHAPES), ids=lambda k: k.value)
def test_wobbly_shapes_are_recognized(kind):
    """Nearly all wobbly shapes snap, and never to the wrong kind of shape."""
    results = [recognize(SHAPES[kind](seed)) for seed in range(100)]
    wrong = [r.kind for r in results if r is not None and r.kind != kind]
    missed = sum(r is None for r in results)
    assert not wrong
    assert missed <= 5


# --- scribbles are left alone ----------------------------------------------------------

SCRIBBLES = [random_walk, random_jumps, closed_scribble, back_and_forth, figure_eight,
             spiral, arc, check_mark, star]


@pytest.mark.parametrize("make", SCRIBBLES, ids=lambda f: f.__name__)
@pytest.mark.parametrize("seed", SEEDS)
def test_scribbles_not_snapped(make, seed):
    assert recognize(make(seed)) is None


def test_tiny_and_degenerate_strokes():
    assert recognize([]) is None
    assert recognize([(10, 10)]) is None
    assert recognize([(10, 10)] * 50) is None
    assert recognize([(0, 0), (5, 0), (10, 0), (15, 0), (20, 0)]) is None  # below min_size


# --- geometry of the result ----------------------------------------------------------


def test_circle_center_and_radius():
    t = np.linspace(0, 2 * math.pi, 60)
    pts = [(300 + 100 * math.cos(a), 200 + 100 * math.sin(a)) for a in t]
    res = recognize(pts)
    assert res.kind == ShapeKind.CIRCLE
    assert res.center == pytest.approx((300, 200), abs=2)
    assert res.radii[0] == pytest.approx(100, abs=2)


def test_nearly_level_line_is_straightened():
    res = recognize([(100, 100), (200, 104), (300, 108), (400, 112)])  # ~2.3 degrees
    assert res.kind == ShapeKind.LINE
    (x0, y0), (x1, y1) = res.vertices
    assert y0 == pytest.approx(y1)
    assert abs(x1 - x0) == pytest.approx(300, abs=2)


def test_slanted_line_keeps_angle():
    res = recognize([(100, 100), (200, 150), (300, 200), (400, 250)])
    (x0, y0), (x1, y1) = res.vertices
    assert math.degrees(math.atan2(y1 - y0, x1 - x0)) == pytest.approx(26.57, abs=0.5)


def test_axis_snap_can_be_disabled():
    res = recognize([(100, 100), (200, 104), (300, 108), (400, 112)], axis_snap_deg=0)
    (_, y0), (_, y1) = res.vertices
    assert y1 - y0 == pytest.approx(12, abs=1)


def test_slightly_tilted_rectangle_becomes_level():
    res = recognize(wobbly_rectangle(3, tilt=4))
    assert res.kind == ShapeKind.RECTANGLE
    (x0, y0), (x1, y1) = res.vertices[:2]
    assert y0 == pytest.approx(y1, abs=0.01) or x0 == pytest.approx(x1, abs=0.01)


def test_rectangle_corners_close_to_truth():
    corners = [(200, 100), (500, 100), (500, 300), (200, 300)]
    pts = _densify(corners + [corners[0]], 80)
    res = recognize(_to_stroke(pts))
    assert res.kind == ShapeKind.RECTANGLE
    got = sorted((round(x), round(y)) for x, y in res.vertices)
    for (gx, gy), (tx, ty) in zip(got, sorted(corners), strict=False):
        assert abs(gx - tx) <= 3 and abs(gy - ty) <= 3


def test_stricter_tolerance_rejects_more():
    pts = wobbly_circle(1)
    assert recognize(pts) is not None
    assert recognize(pts, tolerance=0.001) is None


# --- shape_to_points ------------------------------------------------------------------


def test_shape_to_points_closed_and_spaced():
    res = ShapeResult(ShapeKind.RECTANGLE, vertices=((0, 0), (100, 0), (100, 50), (0, 50)))
    pts = shape_to_points(res, spacing=10)
    assert pts[0] == pts[-1] == (0, 0)
    for corner in [(100, 0), (100, 50), (0, 50)]:
        assert corner in pts  # exact corners kept
    gaps = np.linalg.norm(np.diff(np.asarray(pts, float), axis=0), axis=1)
    assert gaps.max() <= 10.5


def test_shape_to_points_circle():
    res = ShapeResult(ShapeKind.CIRCLE, center=(100, 100), radii=(50, 50))
    pts = np.asarray(shape_to_points(res), float)
    d = np.linalg.norm(pts - 100, axis=1)
    assert np.all(np.abs(d - 50) <= 1)
    assert tuple(pts[0]) == tuple(pts[-1])


def test_shape_to_points_line():
    res = ShapeResult(ShapeKind.LINE, vertices=((0, 0), (60, 0)))
    pts = shape_to_points(res, spacing=6)
    assert pts[0] == (0, 0) and pts[-1] == (60, 0) and len(pts) == 11


def test_recognized_shape_round_trips():
    """A clean shape drawn from shape_to_points is recognized as the same shape."""
    for res in (recognize(wobbly_circle(3)), recognize(wobbly_rectangle(3)),
                recognize(wobbly_triangle(3)), recognize(wobbly_line(3))):
        again = recognize(shape_to_points(res))
        assert again is not None and again.kind == res.kind


# --- canvas glue ----------------------------------------------------------------------


def _draw(canvas, pts, color=(0, 0, 255), thickness=6, eraser=False):
    canvas.begin_stroke(color, thickness, eraser=eraser)
    for p in pts:
        canvas.add_point(p)
    canvas.end_stroke()


def test_snap_last_stroke_replaces_stroke():
    c, cfg = Canvas(1280, 720), Config()
    _draw(c, [(100, 100), (150, 100)])
    drawn = wobbly_circle(4)
    _draw(c, drawn, color=(1, 2, 3), thickness=9)
    res = snap_last_stroke(c, cfg)
    assert res is not None and res.kind == ShapeKind.CIRCLE
    assert len(c.strokes) == 2
    last = c.strokes[-1]
    assert (last.color, last.thickness) == ((1, 2, 3), 9)
    assert last.points != drawn
    assert last.points == shape_to_points(res)


def test_snap_last_stroke_leaves_scribbles_and_eraser():
    c, cfg = Canvas(1280, 720), Config()
    scribble = random_walk(1)
    _draw(c, scribble)
    assert snap_last_stroke(c, cfg) is None
    assert c.strokes[-1].points == scribble
    _draw(c, wobbly_circle(1), eraser=True)
    assert snap_last_stroke(c, cfg) is None
    assert c.strokes[-1].eraser


def test_snap_last_stroke_empty_canvas():
    assert snap_last_stroke(Canvas(100, 100), Config()) is None
