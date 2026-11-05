"""Short pop-up messages ("Saved", "Cleared") that fade out. Logic only; drawn in overlay.py."""

from __future__ import annotations


class Toasts:
    """Holds the latest message. A new message replaces the old one."""

    def __init__(self, duration: float = 1.5, fade: float = 0.4) -> None:
        self.duration = duration
        self.fade = min(fade, duration)
        self._text: str | None = None
        self._shown_at = 0.0

    def show(self, text: str, now: float) -> None:
        self._text = text
        self._shown_at = now

    def current(self, now: float) -> tuple[str, float] | None:
        """(text, opacity 0..1) to draw now, or None when nothing is showing."""
        if self._text is None:
            return None
        age = now - self._shown_at
        if age < 0 or age >= self.duration:
            if age >= self.duration:
                self._text = None
            return None
        remaining = self.duration - age
        alpha = 1.0 if self.fade == 0 or remaining >= self.fade else remaining / self.fade
        return self._text, alpha
