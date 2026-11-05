"""Stroke smoothing: turn the raw finger points into a smooth curve.

The camera gives us one point per frame. When the hand moves fast those points are
far apart, and joining them with straight lines gives jagged corners. A centripetal
Catmull-Rom spline passes through every input point but bends smoothly between them,
and (unlike the plain version) it never makes little loops or overshoots.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from airdraw.types import Point

ALPHA = 0.5  # 0.5 = centripetal Catmull-Rom (no cusps or self-loops)
_EPS = 1e-6


def catmull_rom(points: Sequence[Point], spacing: float = 3.0) -> np.ndarray:
    """Smooth curve through ``points``, sampled about every ``spacing`` pixels.

    Returns an (N, 2) float array. The curve starts at the first point, ends at the
    last, and passes through every point in between. Fewer than 3 points come back
    unchanged (there is nothing to bend).
    """
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(pts) < 3:
        return pts.copy()
    parts = [segment(pts, 0, spacing)]
    parts += [segment(pts, j, spacing)[1:] for j in range(1, len(pts) - 1)]
    return np.vstack(parts)


def segment(points: Sequence[Point] | np.ndarray, j: int, spacing: float = 3.0) -> np.ndarray:
    """Samples of the smooth curve between point ``j`` and point ``j + 1``.

    Includes both end points. The shape depends only on points j-1 .. j+2, so once
    point j+2 exists this piece of the curve never changes again.
    """
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    p1, p2 = pts[j], pts[j + 1]
    if len(pts) < 3:
        return np.vstack([p1, p2])
    # Missing neighbours at the ends are mirrored, so the end pieces get a tangent.
    p0 = pts[j - 1] if j > 0 else 2 * p1 - p2
    p3 = pts[j + 2] if j + 2 < len(pts) else 2 * p2 - p1
    n = max(1, int(np.ceil(np.linalg.norm(p2 - p1) / spacing)))
    u = np.linspace(0.0, 1.0, n + 1)[1:]
    return np.vstack([p1, _segment(p0, p1, p2, p3, u)])


def _segment(p0, p1, p2, p3, u: np.ndarray) -> np.ndarray:
    """Points on the centripetal Catmull-Rom segment from p1 to p2, u in (0, 1]."""

    def knot(a, b):
        return max(float(np.linalg.norm(b - a)) ** ALPHA, _EPS)

    t0 = 0.0
    t1 = t0 + knot(p0, p1)
    t2 = t1 + knot(p1, p2)
    t3 = t2 + knot(p2, p3)
    t = (t1 + u * (t2 - t1))[:, None]

    a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
    a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
    a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
    b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
    b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
    return (t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2
