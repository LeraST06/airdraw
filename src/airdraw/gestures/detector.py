"""Turn hand landmarks into gestures.

How it stays reliable:
- Every check is a ratio of distances inside the hand, so hand size, position,
  rotation and left vs right hand don't matter.
- Distances are measured in 3D: x is corrected for the frame's aspect ratio and the
  landmark depth (z) is included, so a hand tilted toward or away from the camera
  (up to ~70 degrees) still reads correctly. Config.gesture_depth_scale = 0 turns depth off.
- Thresholds come in on/off pairs (hysteresis). GestureDetector remembers each finger's
  last state, so a finger sitting near the boundary doesn't flicker.

The only check that uses image direction is thumbs-up: the thumb has to point up.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from airdraw.config import Config
from airdraw.types import (
    INDEX_PIP,
    INDEX_TIP,
    MIDDLE_MCP,
    MIDDLE_PIP,
    MIDDLE_TIP,
    PINKY_MCP,
    PINKY_PIP,
    PINKY_TIP,
    RING_PIP,
    RING_TIP,
    THUMB_MCP,
    THUMB_TIP,
    WRIST,
    Gesture,
    HandFrame,
)

Fingers = tuple[bool, bool, bool, bool, bool]
Point3 = tuple[float, float, float]

_EPS = 1e-9
_FINGER_JOINTS = ((INDEX_TIP, INDEX_PIP), (MIDDLE_TIP, MIDDLE_PIP),
                  (RING_TIP, RING_PIP), (PINKY_TIP, PINKY_PIP))
_DEFAULT_CONFIG = Config()


@dataclass(frozen=True)
class HandMeasures:
    """The raw numbers the gesture rules look at (handy for tuning thresholds)."""

    extension: tuple[float, float, float, float, float]  # thumb..pinky, >1 means straighter
    pinch: float        # thumb tip to index tip, in palm lengths
    index_reach: float  # index tip to wrist, in palm lengths
    thumb_angle: float  # degrees between the thumb and straight up in the image
    hand_size: float    # palm length (wrist to middle knuckle)


@dataclass(frozen=True)
class HandPose:
    """Which fingers are extended, and whether the hand is pinching."""

    fingers: Fingers
    pinching: bool
    thumb_up: bool  # thumb points up in the image (within Config.thumbs_up_max_angle)
    fist: bool = False  # index folded into the palm (Config.thumbs_up_max_index_reach)


def _points(hand: HandFrame, config: Config) -> list[Point3]:
    # MediaPipe normalizes x by frame width and y by height, and z uses x's scale.
    # Multiply x and z by the aspect ratio so all three axes are in the same units.
    aspect = config.width / config.height
    zs = aspect * config.gesture_depth_scale
    return [(lm.x * aspect, lm.y, lm.z * zs) for lm in hand.landmarks]


def _dist(a: Point3, b: Point3) -> float:
    return math.dist(a, b)


def measure(hand: HandFrame, config: Config | None = None) -> HandMeasures:
    """Compute the size-, rotation- and handedness-independent measurements of a hand."""
    cfg = config or _DEFAULT_CONFIG
    p = _points(hand, cfg)
    wrist = p[WRIST]
    size = max(_dist(wrist, p[MIDDLE_MCP]), _EPS)

    def ratio(a: float, b: float) -> float:
        return a / max(b, _EPS)

    # Thumb: an extended thumb's tip is clearly farther from the pinky knuckle than its own knuckle is.
    thumb = ratio(_dist(p[THUMB_TIP], p[PINKY_MCP]), _dist(p[THUMB_MCP], p[PINKY_MCP]))
    others = [ratio(_dist(p[tip], wrist), _dist(p[pip], wrist)) for tip, pip in _FINGER_JOINTS]

    # Thumb direction in the image (2D, aspect-corrected); 0 degrees = straight up.
    dx = p[THUMB_TIP][0] - p[THUMB_MCP][0]
    dy = p[THUMB_TIP][1] - p[THUMB_MCP][1]
    thumb_angle = math.degrees(math.atan2(abs(dx), -dy)) if math.hypot(dx, dy) > _EPS else 180.0

    return HandMeasures(
        extension=(thumb, *others),
        pinch=_dist(p[THUMB_TIP], p[INDEX_TIP]) / size,
        index_reach=_dist(p[INDEX_TIP], wrist) / size,
        thumb_angle=thumb_angle,
        hand_size=size,
    )


def _above(value: float, on: float, off: float, was: bool | None) -> bool:
    """Hysteresis: switch on above `on`, off below `off`. With no history, use the midpoint."""
    if was is None:
        return value > (on + off) / 2
    return value > (off if was else on)


def _below(value: float, on: float, off: float, was: bool | None) -> bool:
    """Like _above, for values that switch on when they get small (pinch distance)."""
    if was is None:
        return value < (on + off) / 2
    return value < (off if was else on)


def read_pose(m: HandMeasures, config: Config | None = None,
              previous: HandPose | None = None) -> HandPose:
    """Turn measurements into a pose, using `previous` for hysteresis (None = no history)."""
    cfg = config or _DEFAULT_CONFIG
    was = previous.fingers if previous else (None,) * 5
    fingers = (
        _above(m.extension[0], cfg.thumb_extend_on, cfg.thumb_extend_off, was[0]),
        *(_above(m.extension[i], cfg.finger_extend_on, cfg.finger_extend_off, was[i])
          for i in range(1, 5)),
    )
    pinching = (
        _below(m.pinch, cfg.pinch_on, cfg.pinch_off, previous.pinching if previous else None)
        and m.index_reach >= cfg.pinch_min_index_reach
    )
    return HandPose(
        fingers,
        pinching,
        thumb_up=m.thumb_angle <= cfg.thumbs_up_max_angle,
        fist=m.index_reach <= cfg.thumbs_up_max_index_reach,
    )


def classify_pose(pose: HandPose) -> Gesture:
    thumb, index, middle, ring, pinky = pose.fingers
    if pose.pinching:
        return Gesture.PINCH
    if index and middle and ring and pinky:
        return Gesture.ERASE
    if index and middle and not ring and not pinky:
        return Gesture.HOVER
    if index and not middle and not ring and not pinky:
        return Gesture.DRAW
    if thumb and pose.thumb_up and pose.fist and not (index or middle or ring or pinky):
        return Gesture.THUMBS_UP
    return Gesture.IDLE


def fingers_up(hand: HandFrame, config: Config | None = None) -> Fingers:
    """(thumb, index, middle, ring, pinky): True when that finger is extended (single frame)."""
    return read_pose(measure(hand, config), config).fingers


def classify(hand: HandFrame | None, config: Config | None = None) -> Gesture:
    """Gesture for a single frame, with no smoothing or hysteresis over time."""
    if hand is None:
        return Gesture.NONE
    return classify_pose(read_pose(measure(hand, config), config))


class GestureDetector:
    """Classifies each frame with finger hysteresis, and only switches gesture after
    the new one holds for a few frames (longer for thumbs-up, since it saves)."""

    def __init__(self, stable_frames: int | None = None, config: Config | None = None) -> None:
        self.config = config or Config()
        frames = self.config.gesture_stable_frames if stable_frames is None else stable_frames
        self.stable_frames = max(1, frames)
        self.current = Gesture.NONE
        self.previous = Gesture.NONE  # gesture before the latest update()
        self.pose: HandPose | None = None
        self.measures: HandMeasures | None = None
        self._candidate = Gesture.NONE
        self._count = 0

    def _frames_needed(self, gesture: Gesture) -> int:
        if gesture == Gesture.THUMBS_UP:
            return max(self.stable_frames, self.config.thumbs_up_stable_frames)
        return self.stable_frames

    def update(self, hand: HandFrame | None) -> Gesture:
        self.previous = self.current
        if hand is None:
            # Forget finger history: a hand that comes back starts fresh.
            self.pose = self.measures = None
            raw = Gesture.NONE
        else:
            self.measures = measure(hand, self.config)
            self.pose = read_pose(self.measures, self.config, self.pose)
            raw = classify_pose(self.pose)

        if raw == self.current:
            self._candidate, self._count = raw, 0
            return self.current
        if raw == self._candidate:
            self._count += 1
        else:
            self._candidate, self._count = raw, 1
        # Losing the hand takes effect immediately so strokes end cleanly.
        if raw == Gesture.NONE or self._count >= self._frames_needed(raw):
            self.current, self._count = raw, 0
        return self.current

    def entered(self, gesture: Gesture) -> bool:
        """True only on the frame where `gesture` starts (use it for one-shot actions like save)."""
        return self.current == gesture and self.previous != gesture
