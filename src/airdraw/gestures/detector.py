"""Turn hand landmarks into gestures.

Finger checks use distances from the wrist rather than "tip above knuckle",
so they keep working when the hand is tilted or rotated.
"""

from __future__ import annotations

import math

from airdraw.types import (
    INDEX_PIP,
    INDEX_TIP,
    MIDDLE_PIP,
    MIDDLE_TIP,
    PINKY_MCP,
    PINKY_PIP,
    PINKY_TIP,
    RING_PIP,
    RING_TIP,
    THUMB_IP,
    THUMB_TIP,
    WRIST,
    Gesture,
    HandFrame,
    Landmark,
)


def _dist(a: Landmark, b: Landmark) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def fingers_up(hand: HandFrame) -> tuple[bool, bool, bool, bool, bool]:
    """(thumb, index, middle, ring, pinky): True when that finger is extended."""
    lm = hand.landmarks
    wrist = lm[WRIST]

    def extended(tip: int, pip: int) -> bool:
        return _dist(lm[tip], wrist) > _dist(lm[pip], wrist) * 1.1

    # Thumb: extended when its tip is clearly farther from the pinky base than its IP joint.
    thumb = _dist(lm[THUMB_TIP], lm[PINKY_MCP]) > _dist(lm[THUMB_IP], lm[PINKY_MCP]) * 1.1
    return (
        thumb,
        extended(INDEX_TIP, INDEX_PIP),
        extended(MIDDLE_TIP, MIDDLE_PIP),
        extended(RING_TIP, RING_PIP),
        extended(PINKY_TIP, PINKY_PIP),
    )


def classify(hand: HandFrame | None) -> Gesture:
    """Gesture for a single frame, with no smoothing over time."""
    if hand is None:
        return Gesture.NONE
    _, index, middle, ring, pinky = fingers_up(hand)
    if index and middle and ring and pinky:
        return Gesture.ERASE
    if index and middle and not ring and not pinky:
        return Gesture.HOVER
    if index and not middle and not ring and not pinky:
        return Gesture.DRAW
    return Gesture.IDLE


class GestureDetector:
    """Classifies each frame, but only switches gesture after it holds for a few frames."""

    def __init__(self, stable_frames: int = 3) -> None:
        self.stable_frames = max(1, stable_frames)
        self.current = Gesture.NONE
        self._candidate = Gesture.NONE
        self._count = 0

    def update(self, hand: HandFrame | None) -> Gesture:
        raw = classify(hand)
        if raw == self.current:
            self._candidate, self._count = raw, 0
            return self.current
        if raw == self._candidate:
            self._count += 1
        else:
            self._candidate, self._count = raw, 1
        # Losing the hand takes effect immediately so strokes end cleanly.
        if raw == Gesture.NONE or self._count >= self.stable_frames:
            self.current, self._count = raw, 0
        return self.current
