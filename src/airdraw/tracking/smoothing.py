"""Steady but responsive hand landmarks.

OneEuroFilter smooths one number over time. It is a low-pass filter whose cutoff
rises with speed: when the hand is still, the cutoff is low and jitter is removed;
when the hand moves fast, the cutoff is high and there is little lag.
See Casiez et al., "1 Euro Filter" (CHI 2012).

HandSmoother runs one filter per landmark for x and y (z passes through), and
handles the hand going missing:
- a short gap (up to `grace_frames` frames) returns the last smoothed hand,
  so one missed detection does not end a stroke;
- a longer gap returns None and resets the filters, so when the hand comes
  back it starts at its new position instead of sliding over from the old one;
- a sudden big jump (e.g. tracker switched to another hand) also resets.

No camera or MediaPipe needed, so it is easy to unit test.
"""

from __future__ import annotations

import math

from airdraw.types import INDEX_TIP, HandFrame, Landmark

_DEFAULT_DT = 1.0 / 30.0  # used when two updates share a timestamp


def _alpha(cutoff: float, dt: float) -> float:
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class OneEuroFilter:
    """One Euro filter for a single value.

    min_cutoff: cutoff (Hz) when still. Lower = steadier, but more lag.
    beta: how much the cutoff rises with speed. Higher = less lag on fast moves.
    d_cutoff: cutoff (Hz) for the speed estimate itself.
    """

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0, d_cutoff: float = 1.0) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.reset()

    def reset(self) -> None:
        self._x: float | None = None
        self._dx = 0.0
        self._t: float | None = None

    def __call__(self, x: float, t: float) -> float:
        """Filter value x observed at time t (seconds)."""
        if self._x is None or self._t is None:
            self._x, self._dx, self._t = x, 0.0, t
            return x
        dt = t - self._t
        if dt <= 0:
            dt = _DEFAULT_DT
        self._t = t

        a_d = _alpha(self.d_cutoff, dt)
        self._dx = a_d * ((x - self._x) / dt) + (1 - a_d) * self._dx

        cutoff = self.min_cutoff + self.beta * abs(self._dx)
        a = _alpha(cutoff, dt)
        self._x = a * x + (1 - a) * self._x
        return self._x


class HandSmoother:
    """Smooths a stream of HandFrames (or None when no hand is seen).

    Call update() once per video frame with the tracker's hand (or None) and the
    frame time in seconds. It returns the hand to use this frame, or None.
    """

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 20.0,
        d_cutoff: float = 1.0,
        grace_frames: int = 3,
        reset_distance: float = 0.25,
        enabled: bool = True,
    ) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.grace_frames = max(0, grace_frames)
        self.reset_distance = reset_distance
        self.enabled = enabled
        self._filters: list[tuple[OneEuroFilter, OneEuroFilter]] = []
        self._last: HandFrame | None = None
        self._missed = 0

    @classmethod
    def from_config(cls, config) -> HandSmoother:
        return cls(
            min_cutoff=config.smoothing_min_cutoff,
            beta=config.smoothing_beta,
            d_cutoff=config.smoothing_d_cutoff,
            grace_frames=config.lost_hand_grace_frames,
            reset_distance=config.smoothing_reset_distance,
            enabled=config.smoothing_enabled,
        )

    @property
    def missed_frames(self) -> int:
        """Frames in a row without a detected hand."""
        return self._missed

    def reset(self) -> None:
        self._filters = []
        self._last = None
        self._missed = 0

    def update(self, hand: HandFrame | None, t: float) -> HandFrame | None:
        if hand is None:
            return self._on_missing()

        if self._last is not None and self._jumped(hand):
            self.reset()
        self._missed = 0

        if not self.enabled:
            self._last = hand
            return hand

        if len(self._filters) != len(hand.landmarks):
            self._filters = [self._new_pair() for _ in hand.landmarks]
        landmarks = tuple(
            Landmark(fx(lm.x, t), fy(lm.y, t), lm.z)
            for lm, (fx, fy) in zip(hand.landmarks, self._filters, strict=False)
        )
        self._last = HandFrame(landmarks=landmarks, handedness=hand.handedness, score=hand.score)
        return self._last

    def _on_missing(self) -> HandFrame | None:
        if self._last is None:
            return None
        self._missed += 1
        if self._missed <= self.grace_frames:
            return self._last  # hold still for a moment
        self.reset()
        return None

    def _jumped(self, hand: HandFrame) -> bool:
        if self.reset_distance <= 0:
            return False
        a, b = hand.landmarks[INDEX_TIP], self._last.landmarks[INDEX_TIP]
        return math.hypot(a.x - b.x, a.y - b.y) > self.reset_distance

    def _new_pair(self) -> tuple[OneEuroFilter, OneEuroFilter]:
        return (
            OneEuroFilter(self.min_cutoff, self.beta, self.d_cutoff),
            OneEuroFilter(self.min_cutoff, self.beta, self.d_cutoff),
        )
