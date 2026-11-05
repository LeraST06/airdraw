"""The drawing: a list of strokes, rendered to an image layer."""

from __future__ import annotations

import json
import random
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from airdraw.canvas import brushes
from airdraw.canvas.brushes import Box, Brush

Color = tuple[int, int, int]
Point = tuple[int, int]

FILE_FORMAT_VERSION = 1


@dataclass
class Stroke:
    color: Color
    thickness: int
    eraser: bool = False
    points: list[Point] = field(default_factory=list)
    brush: Brush = Brush.PEN
    seed: int = 0  # makes spray dots repeatable

    def to_dict(self) -> dict[str, Any]:
        return {
            "color": list(self.color),
            "thickness": self.thickness,
            "eraser": self.eraser,
            "brush": self.brush.value,
            "seed": self.seed,
            "points": [list(p) for p in self.points],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Stroke:
        return cls(
            color=tuple(int(v) for v in data["color"]),
            thickness=int(data["thickness"]),
            eraser=bool(data.get("eraser", False)),
            points=[(int(x), int(y)) for x, y in data.get("points", [])],
            brush=Brush(data.get("brush", Brush.PEN.value)),
            seed=int(data.get("seed", 0)),
        )


class Canvas:
    """Holds strokes and a cached raster layer.

    The layer is premultiplied color plus alpha (float), so see-through brushes
    blend properly. Finished strokes are baked into the layer. The stroke being
    drawn is painted bit by bit as points arrive, and kept separately so it can
    erase or blend live. A ready-to-blend copy of everything (``_keep``/``_paint``,
    8-bit) is kept up to date in just the changed areas, so ``composite`` is fast.

    Undo can go back ``history_limit`` strokes. Older strokes are flattened into a
    fixed base image, which keeps undo fast however big the drawing gets. They are
    still kept in ``strokes``, so saving to JSON keeps the whole drawing.
    """

    def __init__(self, width: int, height: int, history_limit: int = 50,
                 brush: Brush = Brush.PEN) -> None:
        self.width = width
        self.height = height
        self.history_limit = max(1, history_limit)
        self.brush = brush  # used by begin_stroke when no brush is given
        self.strokes: list[Stroke] = []
        self._current: Stroke | None = None
        self._painter: brushes.LivePainter | None = None
        self._redo: deque[Stroke] = deque(maxlen=self.history_limit)
        self._base_count = 0  # strokes[:_base_count] are flattened into the base
        self._base_premul = np.zeros((height, width, 3), np.float32)
        self._base_alpha = np.zeros((height, width), np.float32)
        self._premul = np.zeros((height, width, 3), np.float32)
        self._alpha = np.zeros((height, width), np.float32)
        # Display copy: out = frame * _keep / 255 + _paint
        self._keep = np.full((height, width, 3), 255, np.uint8)
        self._paint = np.zeros((height, width, 3), np.uint8)
        self._boxes: dict[int, tuple[Stroke, Box | None]] = {}

    @property
    def _full(self) -> Box:
        return 0, 0, self.width, self.height

    # --- editing ---------------------------------------------------------
    @property
    def drawing(self) -> bool:
        return self._current is not None

    @property
    def erasing(self) -> bool:
        return self._current is not None and self._current.eraser

    @property
    def can_undo(self) -> bool:
        return self._current is not None or len(self.strokes) > self._base_count

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def begin_stroke(self, color: Color, thickness: int, eraser: bool = False,
                     brush: Brush | None = None) -> None:
        self.end_stroke()
        self._current = Stroke(
            color=tuple(int(c) for c in color), thickness=int(thickness), eraser=eraser,
            brush=self.brush if brush is None else brush,
            seed=random.getrandbits(31),
        )
        self._painter = brushes.LivePainter(self._current, self.width, self.height)

    def add_point(self, point: Point) -> None:
        if self._current is None:
            return
        point = (int(point[0]), int(point[1]))
        pts = self._current.points
        if pts and pts[-1] == point:
            return
        pts.append(point)
        dirty = self._painter.update()
        if dirty is not None:
            self._refresh(dirty)

    def end_stroke(self) -> None:
        stroke, painter = self._current, self._painter
        self._current = self._painter = None
        if stroke is None or not stroke.points:
            return
        self.strokes.append(stroke)
        self._redo.clear()
        box = painter.box
        self._boxes[id(stroke)] = (stroke, box)
        if box is not None:
            # The live patch is exactly what a fresh render would give, so reuse it.
            self._apply(stroke, box, *painter.patch(box), self._premul, self._alpha)
            self._refresh(box)
        self._enforce_limit()

    def undo(self) -> bool:
        """Remove the last stroke. Returns False if there was nothing to undo."""
        self.end_stroke()
        if len(self.strokes) <= self._base_count:
            return False
        stroke = self.strokes.pop()
        self._redo.append(stroke)
        box = self._box_of(stroke)
        self._boxes.pop(id(stroke), None)
        if box is not None:
            self._repaint(box)
        return True

    def redo(self) -> bool:
        """Bring back the last undone stroke. Returns False if there was nothing to redo."""
        self.end_stroke()
        if not self._redo:
            return False
        stroke = self._redo.pop()
        self.strokes.append(stroke)
        box = self._box_of(stroke)
        if box is not None:
            self._paint_stroke(stroke, box, self._premul, self._alpha)
            self._refresh(box)
        self._enforce_limit()
        return True

    def clear(self) -> None:
        self._current = self._painter = None
        self.strokes.clear()
        self._redo.clear()
        self._boxes.clear()
        self._base_count = 0
        for arr in (self._base_premul, self._base_alpha, self._premul, self._alpha, self._paint):
            arr[:] = 0
        self._keep[:] = 255

    # --- output ----------------------------------------------------------
    def composite(self, frame: np.ndarray) -> np.ndarray:
        """Return the frame with the drawing painted on top."""
        if frame.shape != self._paint.shape or frame.dtype != np.uint8:
            raise ValueError(f"frame must be {self.height}x{self.width} BGR uint8")
        return cv2.add(cv2.multiply(frame, self._keep, scale=1 / 255), self._paint)

    def render(self, background: Color = (255, 255, 255)) -> np.ndarray:
        """The drawing alone on a solid background."""
        bg = np.full((self.height, self.width, 3), background, np.uint8)
        return self.composite(bg)

    def render_rgba(self) -> np.ndarray:
        """The drawing alone with a transparent background, as BGRA (OpenCV order)."""
        premul, alpha = self._layer_with_current(self._full)
        img = np.empty((self.height, self.width, 4), np.uint8)
        safe = np.where(alpha > 1e-6, alpha, 1.0)[..., None]
        img[..., :3] = np.clip(premul / safe + 0.5, 0, 255).astype(np.uint8)
        img[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255).astype(np.uint8)
        return img

    def save(self, path: Path, transparent: bool = False,
             background: Color = (255, 255, 255)) -> Path:
        """Save as an image. ``transparent=True`` keeps the background see-through
        (use a .png path for that)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        img = self.render_rgba() if transparent else self.render(background)
        if not cv2.imwrite(str(path), img):
            raise OSError(f"Could not write image to {path}")
        return path

    # --- files -----------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        strokes = list(self.strokes)
        if self._current is not None and self._current.points:
            strokes.append(self._current)
        return {
            "format": "airdraw",
            "version": FILE_FORMAT_VERSION,
            "width": self.width,
            "height": self.height,
            "strokes": [s.to_dict() for s in strokes],
        }

    def save_json(self, path: Path) -> Path:
        """Save the stroke list so the drawing can be reopened with ``load_json``."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict()))
        return path

    def load_dict(self, data: dict[str, Any]) -> None:
        """Replace the drawing with one from ``to_dict``.

        If it was made on a canvas of a different size, it is scaled to fit this one.
        """
        if data.get("version", 1) > FILE_FORMAT_VERSION:
            raise ValueError(f"Drawing file version {data['version']} is newer than this app")
        strokes = [Stroke.from_dict(s) for s in data.get("strokes", [])]
        src_w, src_h = data.get("width", self.width), data.get("height", self.height)
        if (src_w, src_h) != (self.width, self.height):
            sx, sy = self.width / src_w, self.height / src_h
            for s in strokes:
                s.points = [(round(x * sx), round(y * sy)) for x, y in s.points]
                s.thickness = max(1, round(s.thickness * min(sx, sy)))
        self.clear()
        self.strokes = strokes
        self._base_count = max(0, len(strokes) - self.history_limit)
        for s in strokes[: self._base_count]:
            box = brushes.bounds(s, self.width, self.height)
            if box is not None:
                self._paint_stroke(s, box, self._base_premul, self._base_alpha)
        self._repaint(self._full)

    def load_json(self, path: Path) -> None:
        """Replace the drawing with one saved by ``save_json``."""
        self.load_dict(json.loads(Path(path).read_text()))

    @classmethod
    def from_json(cls, path: Path, width: int | None = None, height: int | None = None,
                  **kwargs: Any) -> Canvas:
        """A new canvas holding a saved drawing (at its saved size unless given)."""
        data = json.loads(Path(path).read_text())
        canvas = cls(width or data["width"], height or data["height"], **kwargs)
        canvas.load_dict(data)
        return canvas

    # --- internals -------------------------------------------------------
    def _box_of(self, stroke: Stroke) -> Box | None:
        cached = self._boxes.get(id(stroke))
        if cached is None or cached[0] is not stroke:
            cached = (stroke, brushes.bounds(stroke, self.width, self.height))
            self._boxes[id(stroke)] = cached
        return cached[1]

    @staticmethod
    def _apply(stroke: Stroke, box: Box, premul: np.ndarray, alpha: np.ndarray,
               dst_premul: np.ndarray, dst_alpha: np.ndarray) -> None:
        x0, y0, x1, y1 = box
        dp, da = dst_premul[y0:y1, x0:x1], dst_alpha[y0:y1, x0:x1]
        if stroke.eraser:
            brushes.erase(dp, da, alpha)
        else:
            brushes.over(dp, da, premul, alpha)

    def _paint_stroke(self, stroke: Stroke, box: Box,
                      dst_premul: np.ndarray, dst_alpha: np.ndarray) -> None:
        """Paint the part of ``stroke`` inside ``box`` onto the given layer."""
        premul, alpha = brushes.render(stroke, box, self.width, self.height)
        self._apply(stroke, box, premul, alpha, dst_premul, dst_alpha)

    def _enforce_limit(self) -> None:
        while len(self.strokes) - self._base_count > self.history_limit:
            stroke = self.strokes[self._base_count]
            box = self._box_of(stroke)
            if box is not None:
                self._paint_stroke(stroke, box, self._base_premul, self._base_alpha)
            self._boxes.pop(id(stroke), None)
            self._base_count += 1

    def _repaint(self, box: Box) -> None:
        """Rebuild the layer inside ``box`` from the base and the undoable strokes."""
        x0, y0, x1, y1 = box
        self._premul[y0:y1, x0:x1] = self._base_premul[y0:y1, x0:x1]
        self._alpha[y0:y1, x0:x1] = self._base_alpha[y0:y1, x0:x1]
        for stroke in self.strokes[self._base_count:]:
            sbox = self._box_of(stroke)
            part = sbox and brushes.intersect(sbox, box)
            if part is not None:
                self._paint_stroke(stroke, part, self._premul, self._alpha)
        self._refresh(box)

    def _refresh(self, box: Box) -> None:
        """Update the display copy inside ``box``."""
        x0, y0, x1, y1 = box
        premul, alpha = self._layer_with_current(box)
        keep = np.clip((1.0 - alpha) * 255 + 0.5, 0, 255).astype(np.uint8)
        self._keep[y0:y1, x0:x1] = keep[..., None]
        self._paint[y0:y1, x0:x1] = np.clip(premul + 0.5, 0, 255).astype(np.uint8)

    def _layer_with_current(self, box: Box) -> tuple[np.ndarray, np.ndarray]:
        """Layer inside ``box``, with the stroke being drawn laid on top."""
        x0, y0, x1, y1 = box
        premul = self._premul[y0:y1, x0:x1].copy()
        alpha = self._alpha[y0:y1, x0:x1].copy()
        live = self._painter.box if self._painter is not None else None
        part = live and brushes.intersect(live, box)
        if part is not None:
            p, a = self._painter.patch(part)
            local = (part[0] - x0, part[1] - y0, part[2] - x0, part[3] - y0)
            self._apply(self._current, local, p, a, premul, alpha)
        return premul, alpha
