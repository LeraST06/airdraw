"""Build fake HandFrames for tests, no camera needed.

    make_hand(index=True)                      # only index finger up
    make_hand(index=True, middle=True)         # peace sign
    make_hand(True, True, True, True, True)    # open palm
    make_hand(..., angle=45)                   # rotated hand
"""

from __future__ import annotations

import math

from airdraw.types import HandFrame, Landmark

# Base knuckle (MCP) offsets from the wrist for thumb..pinky, hand pointing up (-y).
_MCP = [(-0.06, -0.06), (-0.035, -0.16), (0.0, -0.17), (0.035, -0.16), (0.065, -0.14)]
# Bone lengths per finger: (mcp->pip, pip->dip, dip->tip)
_BONES = [(0.04, 0.035, 0.03), (0.05, 0.03, 0.025), (0.055, 0.035, 0.028),
          (0.05, 0.032, 0.025), (0.04, 0.025, 0.022)]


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
) -> HandFrame:
    up = [thumb, index, middle, ring, pinky]
    pts: list[tuple[float, float]] = [(0.0, 0.0)] * 21
    pts[0] = (0.0, 0.0)  # wrist

    for f in range(5):
        mx, my = _MCP[f]
        if f == 0:
            # Thumb points out sideways (away from the pinky) when extended.
            direction = (-0.8, -0.6) if up[f] else (0.7, -0.4)
        else:
            direction = (0.0, -1.0)
        joints = [(mx, my)]
        x, y = mx, my
        for j, length in enumerate(_BONES[f]):
            if up[f] or f == 0:
                dx, dy = direction
            else:
                # Curl: each bone turns further back toward the palm.
                turn = (j + 1) * 1.2
                dx, dy = math.sin(turn) * 0.0, -math.cos(turn)
            x, y = x + dx * length, y + dy * length
            joints.append((x, y))
        base = 1 + f * 4
        for k, p in enumerate(joints):
            pts[base + k] = p

    a = math.radians(angle)
    cx, cy = center
    landmarks = tuple(
        Landmark(
            cx + scale * (x * math.cos(a) - y * math.sin(a)),
            cy + scale * (x * math.sin(a) + y * math.cos(a)),
            0.0,
        )
        for x, y in pts
    )
    return HandFrame(landmarks=landmarks, handedness=handedness)
