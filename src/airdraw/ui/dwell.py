"""Dwell-to-select: a target fires only after the cursor rests on it for a while.

Pure logic with no drawing and no clock of its own: the caller passes `now`
(seconds), so tests can drive it with fake time.
"""

from __future__ import annotations

from collections.abc import Hashable


class DwellSelector:
    """Tracks how long the cursor has rested on one target.

    - Moving onto a target starts the timer; `progress` goes 0 -> 1.
    - When it reaches `dwell_time`, `update` returns the target once.
    - It won't fire again until the cursor leaves the target and comes back,
      so holding still on "undo" doesn't undo everything.
    - Leaving for less than `grace` seconds (a jittery frame off the edge)
      keeps the progress. Moving onto a *different* target restarts at once.
    """

    def __init__(self, dwell_time: float = 0.6, grace: float = 0.15) -> None:
        self.dwell_time = max(0.0, dwell_time)
        self.grace = max(0.0, grace)
        self.target: Hashable | None = None
        self._start = 0.0
        self._last_seen = 0.0
        self._fired = False
        self._progress = 0.0

    @property
    def progress(self) -> float:
        """0..1 fill of the current target (1 after it fired, until the cursor leaves)."""
        return self._progress

    def reset(self) -> None:
        self.target = None
        self._fired = False
        self._progress = 0.0

    def update(self, target: Hashable | None, now: float) -> Hashable | None:
        """Feed the target under the cursor (or None). Returns a target when it fires."""
        if target is None:
            if self.target is not None and now - self._last_seen > self.grace:
                self.reset()
            # Inside the grace period: keep target and progress as they are.
            return None

        if target != self.target:
            self.target = target
            self._start = now
            self._fired = False
        self._last_seen = now

        if self._fired:
            self._progress = 1.0
            return None
        if self.dwell_time == 0:
            self._progress = 1.0
        else:
            self._progress = min(1.0, (now - self._start) / self.dwell_time)
        if self._progress >= 1.0:
            self._fired = True
            return target
        return None
