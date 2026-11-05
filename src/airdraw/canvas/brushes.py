"""Brush types and how each one paints a stroke.

A stroke is painted in two steps:

1. Draw its shape into one or two 8-bit masks (``_draw_unit``). A stroke is made of
   "units": the curve pieces between consecutive points (or, for spray, the dots
   added with each point). Masks only ever get 255 drawn into them, so units that
   overlap don't build up: a see-through marker stays evenly see-through.
2. Turn the masks into color (``_shade``): ``premul`` (H, W, 3), the color already
   multiplied by alpha, in 0-255, and ``alpha`` (H, W) in 0-1. The canvas lays this
   over its layer with the standard "over" operation.

``render`` does both steps for a whole stroke. ``LivePainter`` does them bit by bit
while the stroke is being drawn, so each new camera frame only redraws the end
of the stroke instead of all of it.
"""

from __future__ import annotations

import math
from enum import Enum
from typing import TYPE_CHECKING

import cv2
import numpy as np

from airdraw.canvas.curves import segment

if TYPE_CHECKING:
    from airdraw.canvas.canvas import Stroke

Box = tuple[int, int, int, int]  # x0, y0, x1, y1 (x1, y1 exclusive)


class Brush(Enum):
    PEN = "pen"        # solid line
    MARKER = "marker"  # see-through, overlapping strokes darken
    NEON = "neon"      # bright core with a soft colored glow
    SPRAY = "spray"    # spray can: random dots around the path

    def next(self) -> Brush:
        """The following brush, wrapping around (handy for a 'cycle brush' key)."""
        members = list(Brush)
        return members[(members.index(self) + 1) % len(members)]


# How each brush looks. Tuned by eye; change freely.
MARKER_OPACITY = 0.45
NEON_GLOW_WIDTH = 2.5     # glow line width, times the stroke thickness
NEON_GLOW_SIGMA = 0.8     # blur radius, times the stroke thickness
NEON_GLOW_STRENGTH = 0.9
NEON_CORE_WIDTH = 0.5     # bright core width, times the stroke thickness
NEON_CORE_WHITENESS = 0.65
SPRAY_RADIUS = 1.6        # spray spread, times the stroke thickness
SPRAY_DENSITY = 0.12      # dots per pixel of path, times the stroke thickness
SPRAY_BURST = 3           # dots at the first point, times the stroke thickness

_SHIFT = 2  # sub-pixel bits for cv2 drawing
_SCALE = 1 << _SHIFT
_DOT_KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))


# --- what a stroke is made of ----------------------------------------------
def _mask_widths(stroke: Stroke) -> list[int]:
    """Line width of each mask the brush needs (spray uses one dot mask)."""
    t = max(1, stroke.thickness)
    if not stroke.eraser and stroke.brush is Brush.NEON:
        return [max(1, round(t * NEON_GLOW_WIDTH)), max(1, round(t * NEON_CORE_WIDTH))]
    return [t]


def _is_spray(stroke: Stroke) -> bool:
    return not stroke.eraser and stroke.brush is Brush.SPRAY


def _blur_size(stroke: Stroke) -> int:
    """Kernel size of the neon glow blur."""
    sigma = stroke.thickness * NEON_GLOW_SIGMA + 1
    return 2 * math.ceil(3 * sigma) + 1


def _margin(stroke: Stroke) -> int:
    """How far shading looks at neighbouring mask pixels (blur and dot growth)."""
    if _is_spray(stroke):
        return 2
    if not stroke.eraser and stroke.brush is Brush.NEON:
        return _blur_size(stroke) // 2
    return 0


def _pad(stroke: Stroke) -> int:
    """How far paint reaches beyond a unit's geometry."""
    if _is_spray(stroke):
        return 4
    return max(_mask_widths(stroke)) // 2 + 2 + _margin(stroke)


def unit_counts(stroke: Stroke) -> tuple[int, int]:
    """(units that are final, total units) for the stroke as it is now.

    A curve piece is final once the point after its end exists; until then the
    curve's end still bends towards wherever the finger goes next. Spray dots
    are final as soon as they appear.
    """
    n = len(stroke.points)
    if _is_spray(stroke):
        return n, n
    if n <= 1:
        return 0, n
    return n - 2, n - 1


def _geometry(stroke: Stroke, pts: np.ndarray, u: int) -> np.ndarray:
    """Pixel positions of unit ``u``: curve samples, or spray dot centers."""
    if _is_spray(stroke):
        return _spray_dots(pts, u, stroke.thickness, stroke.seed)
    if len(pts) == 1:
        return pts[:1]
    return segment(pts, u)


def _spray_dots(pts: np.ndarray, i: int, thickness: int, seed: int) -> np.ndarray:
    """Dots sprayed along the path from point i-1 to point i.

    Each unit has its own seeded random generator, so adding points never moves
    dots already sprayed, and redrawing (undo, reopening a file) gives the same dots.
    """
    rng = np.random.default_rng([seed, i])
    if i == 0:
        n = SPRAY_BURST * thickness
        starts = np.repeat(pts[:1], n, axis=0)
    else:
        a, b = pts[i - 1], pts[i]
        n = math.ceil(float(np.linalg.norm(b - a)) * thickness * SPRAY_DENSITY)
        starts = a + rng.random((n, 1)) * (b - a)
    radius = max(4.0, thickness * SPRAY_RADIUS)
    r = radius * np.sqrt(rng.random(n))
    theta = rng.random(n) * 2 * math.pi
    return starts + np.column_stack([r * np.cos(theta), r * np.sin(theta)])


def _geo_box(stroke: Stroke, geo: np.ndarray) -> Box:
    pad = _pad(stroke)
    return (int(math.floor(geo[:, 0].min())) - pad, int(math.floor(geo[:, 1].min())) - pad,
            int(math.ceil(geo[:, 0].max())) + pad + 1, int(math.ceil(geo[:, 1].max())) + pad + 1)


def _draw_unit(stroke: Stroke, masks: list[np.ndarray], geo: np.ndarray,
               origin: tuple[int, int]) -> None:
    """Draw one unit into the masks; ``origin`` is the masks' top-left on the canvas."""
    local = geo - origin
    if _is_spray(stroke):
        mask = masks[0]
        h, w = mask.shape
        d = np.round(local).astype(np.int64)
        d = d[(d[:, 0] >= 0) & (d[:, 0] < w) & (d[:, 1] >= 0) & (d[:, 1] < h)]
        mask[d[:, 1], d[:, 0]] = 255
        return
    fixed = np.round(local * _SCALE).astype(np.int32)
    for mask, width in zip(masks, _mask_widths(stroke), strict=False):
        if len(fixed) == 1:
            center = (int(fixed[0, 0]), int(fixed[0, 1]))
            cv2.circle(mask, center, max(1, width // 2) * _SCALE, 255, -1, cv2.LINE_AA, _SHIFT)
        else:
            cv2.polylines(mask, [fixed], False, 255, width, cv2.LINE_AA, _SHIFT)


def _shade(stroke: Stroke, masks: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Turn masks into (premul, alpha). For an eraser, alpha is how much to remove."""
    color = np.asarray(stroke.color, dtype=np.float32)
    if stroke.eraser:
        alpha = masks[0].astype(np.float32) / 255.0
        return np.zeros(alpha.shape + (3,), np.float32), alpha

    if stroke.brush is Brush.NEON:
        k = _blur_size(stroke)
        sigma = stroke.thickness * NEON_GLOW_SIGMA + 1
        glow = masks[0].astype(np.float32) * (NEON_GLOW_STRENGTH / 255.0)
        glow = cv2.GaussianBlur(glow, (k, k), sigma, borderType=cv2.BORDER_CONSTANT)
        premul, alpha = _solid(color, glow), glow
        core = masks[1].astype(np.float32) / 255.0
        core_color = color * (1 - NEON_CORE_WHITENESS) + 255 * NEON_CORE_WHITENESS
        over(premul, alpha, _solid(core_color, core), core)
        return premul, alpha

    if stroke.brush is Brush.SPRAY:
        specks = cv2.dilate(masks[0], _DOT_KERNEL, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        specks = cv2.GaussianBlur(specks, (3, 3), 0, borderType=cv2.BORDER_CONSTANT)
        alpha = specks.astype(np.float32) / 255.0
        return _solid(color, alpha), alpha

    alpha = masks[0].astype(np.float32) / 255.0
    if stroke.brush is Brush.MARKER:
        alpha *= MARKER_OPACITY
    return _solid(color, alpha), alpha


def _solid(color: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    return alpha[..., None] * color


# --- public helpers --------------------------------------------------------
def bounds(stroke: Stroke, width: int, height: int) -> Box | None:
    """Pixel box the stroke can touch, clipped to the canvas, or None if off-canvas."""
    if not stroke.points:
        return None
    pts = np.asarray(stroke.points, dtype=np.float64).reshape(-1, 2)
    box = None
    for u in range(unit_counts(stroke)[1]):
        box = union(box, _geo_box(stroke, _geometry(stroke, pts, u)))
    return clip(box, width, height)


def render(stroke: Stroke, box: Box, width: int, height: int) -> tuple[np.ndarray, np.ndarray]:
    """Paint a whole stroke and return (premul, alpha) for the area ``box``.

    ``box`` can be any part of the canvas; the result is the same as painting the
    whole stroke and cutting that part out.
    """
    x0, y0, x1, y1 = box
    m = _pad(stroke)  # see LivePainter.patch
    ex0, ey0 = max(0, x0 - m), max(0, y0 - m)
    ex1, ey1 = min(width, x1 + m), min(height, y1 + m)
    masks = [np.zeros((ey1 - ey0, ex1 - ex0), np.uint8) for _ in _mask_widths(stroke)]
    pts = np.asarray(stroke.points, dtype=np.float64).reshape(-1, 2)
    for u in range(unit_counts(stroke)[1]):
        geo = _geometry(stroke, pts, u)
        if overlaps(_geo_box(stroke, geo), (ex0, ey0, ex1, ey1)):
            _draw_unit(stroke, masks, geo, (ex0, ey0))
    premul, alpha = _shade(stroke, masks)
    crop = (slice(y0 - ey0, y1 - ey0), slice(x0 - ex0, x1 - ex0))
    return premul[crop], alpha[crop]


class LivePainter:
    """Paints the stroke that is being drawn, a little at a time.

    Final units are drawn once into canvas-sized masks. The last unit, whose
    shape can still change, is drawn into a temporary copy when asked for a patch.
    """

    def __init__(self, stroke: Stroke, width: int, height: int) -> None:
        self.stroke = stroke
        self.width = width
        self.height = height
        self.box: Box | None = None  # everything the stroke has touched so far
        self._masks = [np.zeros((height, width), np.uint8) for _ in _mask_widths(stroke)]
        self._final = 0
        self._tail: list[np.ndarray] = []  # geometry of units that may still change
        self._tail_box: Box | None = None

    def update(self) -> Box | None:
        """Catch up after points were added. Returns the area that changed."""
        pts = np.asarray(self.stroke.points, dtype=np.float64).reshape(-1, 2)
        final, total = unit_counts(self.stroke)
        dirty = self._tail_box
        for u in range(self._final, final):
            geo = _geometry(self.stroke, pts, u)
            _draw_unit(self.stroke, self._masks, geo, (0, 0))
            dirty = union(dirty, _geo_box(self.stroke, geo))
        self._final = final
        self._tail = [_geometry(self.stroke, pts, u) for u in range(final, total)]
        self._tail_box = None
        for geo in self._tail:
            self._tail_box = union(self._tail_box, _geo_box(self.stroke, geo))
        dirty = clip(union(dirty, self._tail_box), self.width, self.height)
        self.box = union(self.box, dirty)
        return dirty

    def patch(self, box: Box) -> tuple[np.ndarray, np.ndarray]:
        """(premul, alpha) of the stroke so far, for the area ``box``."""
        x0, y0, x1, y1 = box
        # Work on a slightly bigger area: shading looks at neighbouring pixels, and
        # OpenCV drops the bit of a thick line that sits just past an image edge,
        # so the edges of the work area must stay clear of the part we keep.
        m = _pad(self.stroke)
        ex0, ey0 = max(0, x0 - m), max(0, y0 - m)
        ex1, ey1 = min(self.width, x1 + m), min(self.height, y1 + m)
        masks = [mask[ey0:ey1, ex0:ex1] for mask in self._masks]
        if self._tail_box is not None and overlaps(self._tail_box, (ex0, ey0, ex1, ey1)):
            masks = [mask.copy() for mask in masks]
            for geo in self._tail:
                _draw_unit(self.stroke, masks, geo, (ex0, ey0))
        premul, alpha = _shade(self.stroke, masks)
        crop = (slice(y0 - ey0, y1 - ey0), slice(x0 - ex0, x1 - ex0))
        return premul[crop], alpha[crop]


def over(dst_premul: np.ndarray, dst_alpha: np.ndarray,
         src_premul: np.ndarray, src_alpha: np.ndarray) -> None:
    """Lay ``src`` over ``dst`` in place (premultiplied alpha)."""
    keep = 1.0 - src_alpha
    dst_premul *= keep[..., None]
    dst_premul += src_premul
    dst_alpha *= keep
    dst_alpha += src_alpha


def erase(dst_premul: np.ndarray, dst_alpha: np.ndarray, amount: np.ndarray) -> None:
    """Remove paint from ``dst`` in place; ``amount`` is 0 (keep) to 1 (remove)."""
    keep = 1.0 - amount
    dst_premul *= keep[..., None]
    dst_alpha *= keep


def union(a: Box | None, b: Box | None) -> Box | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def clip(box: Box | None, width: int, height: int) -> Box | None:
    if box is None:
        return None
    x0, y0 = max(0, box[0]), max(0, box[1])
    x1, y1 = min(width, box[2]), min(height, box[3])
    return (x0, y0, x1, y1) if x0 < x1 and y0 < y1 else None


def overlaps(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def intersect(a: Box, b: Box) -> Box | None:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (x0, y0, x1, y1) if x0 < x1 and y0 < y1 else None
