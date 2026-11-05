"""Build fake HandFrames for tests, no camera needed.

    make_hand(index=True)                      # only index finger up
    make_hand(index=True, middle=True)         # peace sign
    make_hand(True, True, True, True, True)    # open palm
    make_hand(..., angle=45)                   # rotated in the image plane
    make_hand(..., pitch=60, yaw=-40)          # tilted toward/away from the camera
    make_hand(..., handedness="Left")          # left hand (mirror image of a right hand)
    make_hand(pinch=True)                      # thumb tip touching index tip
    make_hand(pinch=True, pinch_gap=0.08)      # pinch pose, tips 0.08 apart
    make_thumbs_up()                           # fist with the thumb pointing up
    make_hand(..., aspect=16 / 9)              # landmarks as MediaPipe gives them for a 16:9 frame

The hand is built in a square "world" with the palm facing the camera, fingers pointing
up (-y), and z negative toward the camera. The palm (wrist to middle knuckle) is 0.17
long. Curled fingers fold toward the camera, like a real fist.
"""

from __future__ import annotations

import math

from airdraw.types import HandFrame, Landmark

# Palm length (wrist to middle-finger knuckle) in hand coordinates.
HAND_SIZE = 0.17

# Base knuckle (MCP) offsets from the wrist for thumb..pinky, hand pointing up (-y).
_MCP = [(-0.06, -0.06), (-0.035, -0.16), (0.0, -0.17), (0.035, -0.16), (0.065, -0.14)]
# Bone lengths per finger: (mcp->pip, pip->dip, dip->tip)
_BONES = [(0.04, 0.035, 0.03), (0.05, 0.03, 0.025), (0.055, 0.035, 0.028),
          (0.05, 0.032, 0.025), (0.04, 0.025, 0.022)]

# Index finger bent toward the thumb and the camera, as in a pinch: bone directions.
_PINCH_INDEX = [(-0.15, -0.85, -0.5), (-0.4, -0.3, -0.87), (-0.5, 0.3, -0.8)]

Vec3 = tuple[float, float, float]


def _norm(v: Vec3) -> Vec3:
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def _chain(start: Vec3, dirs: list[Vec3], lengths: tuple[float, ...]) -> list[Vec3]:
    pts = [start]
    x, y, z = start
    for d, length in zip(dirs, lengths, strict=False):
        dx, dy, dz = _norm(d)
        x, y, z = x + dx * length, y + dy * length, z + dz * length
        pts.append((x, y, z))
    return pts


def make_hand(
    thumb: bool = False,
    index: bool = False,
    middle: bool = False,
    ring: bool = False,
    pinky: bool = False,
    *,
    center: tuple[float, float] = (0.5, 0.75),
    angle: float = 0.0,
    scale: float = 1.0,
    handedness: str = "Right",
    pitch: float = 0.0,
    yaw: float = 0.0,
    mirror: bool | None = None,
    pinch: bool = False,
    pinch_gap: float = 0.0,
    thumb_dir: tuple[float, float] = (-0.8, -0.6),
    curl: float = 1.0,
    aspect: float = 1.0,
) -> HandFrame:
    """Fake hand.

    angle: rotation in the image plane, degrees (positive turns the fingers clockwise).
    pitch: tilt around the hand's side-to-side axis, degrees (fingertips toward/away from camera).
    yaw: turn around the finger axis, degrees (palm turns sideways).
    mirror: flip left/right. Defaults to True for handedness="Left".
    pinch: index bends toward the thumb and the thumb tip meets it (pinch_gap apart).
    thumb_dir: direction of an extended thumb, in hand coordinates.
    curl: how far curled fingers fold (1.0 = full fist, 0.5 = half bent).
    aspect: frame width / height. Landmark x and z are divided by it, like MediaPipe's
        normalized coordinates for a non-square frame.
    """
    up = [thumb, index, middle, ring, pinky]
    pts: list[Vec3] = [(0.0, 0.0, 0.0)] * 21

    for f in range(1, 5):
        mx, my = _MCP[f]
        if f == 1 and pinch:
            dirs = list(_PINCH_INDEX)
        elif up[f]:
            dirs = [(0.0, -1.0, 0.0)] * 3
        else:
            # Curl: each bone turns further back, folding toward the camera (palm side).
            dirs = []
            for j in range(3):
                turn = (j + 1) * 1.2 * curl
                dirs.append((0.0, -math.cos(turn), -math.sin(turn)))
        joints = _chain((mx, my, 0.0), dirs, _BONES[f])
        for k, p in enumerate(joints):
            pts[1 + f * 4 + k] = p

    cmc = (_MCP[0][0], _MCP[0][1], 0.0)
    if pinch:
        # Thumb reaches over to the index tip, bowing outward a little.
        tip = pts[8]
        target = (tip[0] - pinch_gap, tip[1], tip[2])
        thumb_pts = [cmc]
        for t, bulge in ((0.4, 0.02), (0.72, 0.015), (1.0, 0.0)):
            thumb_pts.append((
                cmc[0] + (target[0] - cmc[0]) * t - bulge,
                cmc[1] + (target[1] - cmc[1]) * t,
                cmc[2] + (target[2] - cmc[2]) * t,
            ))
    else:
        # Extended: out sideways (away from the pinky). Tucked: across the palm.
        tdx, tdy = thumb_dir if up[0] else (0.7, -0.4)
        thumb_pts = _chain(cmc, [(tdx, tdy, 0.0)] * 3, _BONES[0])
    for k, p in enumerate(thumb_pts):
        pts[1 + k] = p

    if mirror is None:
        mirror = handedness == "Left"
    if mirror:
        pts = [(-x, y, z) for x, y, z in pts]

    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    cyw, syw = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    cx, cy = center
    landmarks = []
    for x, y, z in pts:
        y, z = y * cp - z * sp, y * sp + z * cp          # pitch (around x)
        x, z = x * cyw + z * syw, -x * syw + z * cyw     # yaw (around y)
        x, y = x * ca - y * sa, x * sa + y * ca          # roll in the image plane
        landmarks.append(Landmark(cx + scale * x / aspect, cy + scale * y, scale * z / aspect))
    return HandFrame(landmarks=tuple(landmarks), handedness=handedness)


def make_thumbs_up(*, angle: float = 0.0, handedness: str = "Right", **kwargs) -> HandFrame:
    """Fist turned on its side with the thumb pointing straight up.

    angle: extra image-plane rotation (0 = thumb exactly up). Other keyword args go to make_hand.
    """
    mirror = kwargs.get("mirror")
    left = mirror if mirror is not None else handedness == "Left"
    # The thumb sticks out at a right angle to the fingers; turning the hand 90 degrees
    # (the other way for a mirrored hand) points it up.
    turn = -90.0 if left else 90.0
    return make_hand(thumb=True, thumb_dir=(-1.0, 0.0), angle=turn + angle,
                     handedness=handedness, **kwargs)
