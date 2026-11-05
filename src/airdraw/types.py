"""Shared data types. Every module talks to the others through these."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

Color = tuple[int, int, int]  # BGR, as OpenCV uses
Point = tuple[int, int]  # pixel position (x, y)

# MediaPipe hand landmark indices (21 points per hand).
WRIST = 0
THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),          # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),          # index
    (5, 9), (9, 10), (10, 11), (11, 12),     # middle
    (9, 13), (13, 14), (14, 15), (15, 16),   # ring
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),  # pinky + palm
)


@dataclass(frozen=True)
class Landmark:
    """One hand point. x and y are normalized to [0, 1] of the frame; z is relative depth."""

    x: float
    y: float
    z: float = 0.0


@dataclass(frozen=True)
class HandFrame:
    """One detected hand in one video frame."""

    landmarks: tuple[Landmark, ...]  # always 21 entries
    handedness: str = "Right"  # "Left" or "Right", as seen in the (mirrored) image
    score: float = 1.0

    def point(self, index: int, width: int, height: int) -> tuple[int, int]:
        """Landmark position in pixel coordinates."""
        lm = self.landmarks[index]
        return int(lm.x * width), int(lm.y * height)


class Gesture(Enum):
    NONE = "none"    # no hand visible
    IDLE = "idle"    # hand visible, no recognised gesture (e.g. fist)
    DRAW = "draw"    # only index finger up: paint
    HOVER = "hover"  # index + middle up: move cursor without painting, pick tools
    ERASE = "erase"  # open palm: erase under the palm
    THUMBS_UP = "thumbs_up"  # fist with thumb pointing up: save
