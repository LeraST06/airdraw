"""On-screen drawing: toolbar, cursor, hand skeleton, status text."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from airdraw.types import HAND_CONNECTIONS, Gesture, HandFrame

Color = tuple[int, int, int]
Point = tuple[int, int]


@dataclass
class Toolbar:
    """A row of color swatches across the top of the screen."""

    colors: list[Color]
    swatch_size: int = 60
    margin: int = 12
    selected: int = 0

    @property
    def height(self) -> int:
        return self.swatch_size + 2 * self.margin

    def _rect(self, i: int) -> tuple[int, int, int, int]:
        x = self.margin + i * (self.swatch_size + self.margin)
        return x, self.margin, x + self.swatch_size, self.margin + self.swatch_size

    def hit_test(self, point: Point) -> int | None:
        """Index of the swatch under the point, or None."""
        px, py = point
        for i in range(len(self.colors)):
            x0, y0, x1, y1 = self._rect(i)
            if x0 <= px <= x1 and y0 <= py <= y1:
                return i
        return None

    @property
    def color(self) -> Color:
        return self.colors[self.selected]

    def draw(self, frame: np.ndarray) -> None:
        for i, color in enumerate(self.colors):
            x0, y0, x1, y1 = self._rect(i)
            cv2.rectangle(frame, (x0, y0), (x1, y1), color, -1)
            border = (255, 255, 255) if i == self.selected else (40, 40, 40)
            cv2.rectangle(frame, (x0, y0), (x1, y1), border, 4 if i == self.selected else 1)


def draw_skeleton(frame: np.ndarray, hand: HandFrame) -> None:
    h, w = frame.shape[:2]
    pts = [hand.point(i, w, h) for i in range(len(hand.landmarks))]
    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, pts[a], pts[b], (200, 200, 200), 2, cv2.LINE_AA)
    for p in pts:
        cv2.circle(frame, p, 4, (0, 140, 255), -1, cv2.LINE_AA)


def draw_cursor(frame: np.ndarray, point: Point, gesture: Gesture, color: Color, radius: int) -> None:
    if gesture == Gesture.DRAW:
        cv2.circle(frame, point, max(3, radius // 2), color, -1, cv2.LINE_AA)
    elif gesture == Gesture.ERASE:
        cv2.circle(frame, point, radius, (255, 255, 255), 2, cv2.LINE_AA)
    elif gesture == Gesture.HOVER:
        cv2.circle(frame, point, 10, color, 2, cv2.LINE_AA)


def draw_status(frame: np.ndarray, gesture: Gesture, fps: float) -> None:
    h = frame.shape[0]
    text = f"{gesture.value.upper()}   {fps:4.0f} fps   [q] quit  [c] clear  [u] undo  [s] save"
    cv2.putText(frame, text, (12, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(frame, text, (12, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
