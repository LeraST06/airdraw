"""The drawing: a list of strokes, rendered to an image layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

Color = tuple[int, int, int]
Point = tuple[int, int]


@dataclass
class Stroke:
    color: Color
    thickness: int
    eraser: bool = False
    points: list[Point] = field(default_factory=list)


class Canvas:
    """Holds strokes and a cached raster layer.

    The layer is a BGR image plus a mask saying which pixels have paint.
    Finished strokes are baked into the cache; undo rebuilds it from the stroke list.
    """

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.strokes: list[Stroke] = []
        self._current: Stroke | None = None
        self._layer = np.zeros((height, width, 3), np.uint8)
        self._mask = np.zeros((height, width), np.uint8)

    # --- editing ---------------------------------------------------------
    @property
    def drawing(self) -> bool:
        return self._current is not None

    @property
    def erasing(self) -> bool:
        return self._current is not None and self._current.eraser

    def begin_stroke(self, color: Color, thickness: int, eraser: bool = False) -> None:
        self.end_stroke()
        self._current = Stroke(color=color, thickness=thickness, eraser=eraser)

    def add_point(self, point: Point) -> None:
        if self._current is None:
            return
        pts = self._current.points
        if pts and pts[-1] == point:
            return
        pts.append(point)
        self._paint_segment(self._current, len(pts) - 1)

    def end_stroke(self) -> None:
        if self._current is not None and self._current.points:
            self.strokes.append(self._current)
        self._current = None

    def undo(self) -> None:
        self.end_stroke()
        if self.strokes:
            self.strokes.pop()
            self._rebuild()

    def clear(self) -> None:
        self._current = None
        self.strokes.clear()
        self._rebuild()

    # --- output ----------------------------------------------------------
    def composite(self, frame: np.ndarray) -> np.ndarray:
        """Return the frame with the drawing painted on top."""
        out = frame.copy()
        painted = self._mask > 0
        out[painted] = self._layer[painted]
        return out

    def render(self, background: Color = (255, 255, 255)) -> np.ndarray:
        """The drawing alone on a solid background."""
        img = np.full((self.height, self.width, 3), background, np.uint8)
        painted = self._mask > 0
        img[painted] = self._layer[painted]
        return img

    def save(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(path), self.render())
        return path

    # --- internals -------------------------------------------------------
    def _paint_segment(self, stroke: Stroke, i: int) -> None:
        p1 = stroke.points[i]
        p0 = stroke.points[i - 1] if i > 0 else p1
        if stroke.eraser:
            cv2.line(self._mask, p0, p1, 0, stroke.thickness, cv2.LINE_AA)
            cv2.line(self._layer, p0, p1, (0, 0, 0), stroke.thickness, cv2.LINE_AA)
        else:
            cv2.line(self._layer, p0, p1, stroke.color, stroke.thickness, cv2.LINE_AA)
            cv2.line(self._mask, p0, p1, 255, stroke.thickness, cv2.LINE_AA)

    def _rebuild(self) -> None:
        self._layer[:] = 0
        self._mask[:] = 0
        for stroke in self.strokes:
            for i in range(len(stroke.points)):
                self._paint_segment(stroke, i)
