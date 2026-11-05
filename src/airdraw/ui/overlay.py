"""On-screen drawing: toolbar, dwell ring, toasts, help, cursor, hand skeleton, status text.

Everything here only draws. State and decisions live in toolbar.py, dwell.py, toast.py.
"""

from __future__ import annotations

import cv2
import numpy as np

from airdraw.types import HAND_CONNECTIONS, Gesture, HandFrame
from airdraw.ui.toast import Toasts
from airdraw.ui.toolbar import Action, Button, Toolbar

Color = tuple[int, int, int]
Point = tuple[int, int]

WHITE: Color = (255, 255, 255)
DARK: Color = (32, 32, 32)
BUTTON_BG: Color = (70, 70, 70)
ACCENT: Color = (255, 200, 80)  # light blue (BGR)
FONT = cv2.FONT_HERSHEY_SIMPLEX

HELP_LINES: tuple[tuple[str, str], ...] = (
    ("Index finger up / pinch", "Draw"),
    ("Index + middle up", "Move without drawing"),
    ("Open palm", "Erase"),
    ("Fist", "Pause"),
    ("Thumbs up (hold)", "Save"),
    ("Point at a button ~0.6 s", "Select it"),
    ("", ""),
    ("[u] [r]", "Undo, redo"),
    ("[c] [s] [o]", "Clear, save, open last"),
    ("[b] [e] [g]", "Next brush, eraser, shape snap"),
    ("[h] [q]", "Help, quit"),
)


# --- primitives ----------------------------------------------------------------
def _rounded_mask(h: int, w: int, radius: int) -> np.ndarray:
    mask = np.zeros((h, w), np.uint8)
    r = max(0, min(radius, h // 2, w // 2))
    cv2.rectangle(mask, (r, 0), (w - 1 - r, h - 1), 255, -1)
    cv2.rectangle(mask, (0, r), (w - 1, h - 1 - r), 255, -1)
    for cx, cy in ((r, r), (w - 1 - r, r), (r, h - 1 - r), (w - 1 - r, h - 1 - r)):
        cv2.circle(mask, (cx, cy), r, 255, -1, cv2.LINE_AA)
    return mask


def fill_rounded_rect(
    frame: np.ndarray, rect: tuple[int, int, int, int], color: Color, radius: int, alpha: float = 1.0
) -> None:
    """Fill a rounded rectangle, blended with `alpha` (0 = invisible, 1 = solid)."""
    fh, fw = frame.shape[:2]
    x0, y0, x1, y1 = rect
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(fw - 1, x1), min(fh - 1, y1)
    if x1 <= x0 or y1 <= y0 or alpha <= 0:
        return
    roi = frame[y0 : y1 + 1, x0 : x1 + 1]
    mask = _rounded_mask(roi.shape[0], roi.shape[1], radius).astype(np.float32) / 255.0
    weight = (mask * min(alpha, 1.0))[..., None]
    roi[:] = (roi * (1 - weight) + np.array(color, np.float32) * weight).astype(np.uint8)


def outline_rounded_rect(
    frame: np.ndarray, rect: tuple[int, int, int, int], color: Color, radius: int, thickness: int
) -> None:
    x0, y0, x1, y1 = rect
    r = max(0, min(radius, (x1 - x0) // 2, (y1 - y0) // 2))
    t, aa = thickness, cv2.LINE_AA
    cv2.line(frame, (x0 + r, y0), (x1 - r, y0), color, t, aa)
    cv2.line(frame, (x0 + r, y1), (x1 - r, y1), color, t, aa)
    cv2.line(frame, (x0, y0 + r), (x0, y1 - r), color, t, aa)
    cv2.line(frame, (x1, y0 + r), (x1, y1 - r), color, t, aa)
    for (cx, cy), start in (((x0 + r, y0 + r), 180), ((x1 - r, y0 + r), 270),
                            ((x1 - r, y1 - r), 0), ((x0 + r, y1 - r), 90)):
        cv2.ellipse(frame, (cx, cy), (r, r), 0, start, start + 90, color, t, aa)


def _text(frame: np.ndarray, text: str, org: Point, scale: float, color: Color = WHITE, thickness: int = 1) -> None:
    cv2.putText(frame, text, org, FONT, scale, (0, 0, 0), thickness + 3, cv2.LINE_AA)
    cv2.putText(frame, text, org, FONT, scale, color, thickness, cv2.LINE_AA)


# --- toolbar -------------------------------------------------------------------
def _draw_icon(frame: np.ndarray, b: Button, toolbar: Toolbar) -> None:
    x0, y0, x1, y1 = b.rect
    cx, cy = b.center
    s = x1 - x0
    aa = cv2.LINE_AA
    if b.action == Action.COLOR:
        cv2.circle(frame, (cx, cy), int(s * 0.32), toolbar.colors[b.value], -1, aa)
    elif b.action == Action.SIZE:
        max_size = max(toolbar.brush_sizes)
        r = max(2, int(toolbar.brush_sizes[b.value] / max_size * s * 0.3))
        dot_color = WHITE if toolbar.eraser else toolbar.color
        cv2.circle(frame, (cx, cy), r, dot_color, -1, aa)
    elif b.action == Action.ERASER:
        # A pink eraser block with a white sleeve.
        w, h = int(s * 0.25), int(s * 0.15)
        fill_rounded_rect(frame, (cx - w, cy - h, cx + w, cy + h), (200, 170, 250), 4)
        fill_rounded_rect(frame, (cx, cy - h, cx + w, cy + h), WHITE, 4)
    elif b.action == Action.UNDO:
        r = int(s * 0.22)
        cv2.ellipse(frame, (cx + 2, cy + 2), (r, r), 0, 180, 450, WHITE, 3, aa)
        tip = (cx + 2 - r, cy + 2)
        cv2.line(frame, tip, (tip[0] - 6, tip[1] - 7), WHITE, 3, aa)
        cv2.line(frame, tip, (tip[0] + 6, tip[1] - 7), WHITE, 3, aa)
    elif b.action == Action.CLEAR:
        d = int(s * 0.2)
        cv2.line(frame, (cx - d, cy - d), (cx + d, cy + d), WHITE, 3, aa)
        cv2.line(frame, (cx - d, cy + d), (cx + d, cy - d), WHITE, 3, aa)
    elif b.action == Action.SAVE:
        d = int(s * 0.22)
        cv2.arrowedLine(frame, (cx, cy - d), (cx, cy + d // 2), WHITE, 3, aa, tipLength=0.45)
        cv2.line(frame, (cx - d, cy + d), (cx + d, cy + d), WHITE, 3, aa)


def draw_toolbar(frame: np.ndarray, toolbar: Toolbar, alpha: float = 0.55) -> None:
    """Semi-transparent rounded panel with rounded buttons and a dwell progress ring."""
    radius = toolbar.button_size // 4
    fill_rounded_rect(frame, toolbar.panel_rect, DARK, radius + toolbar.margin // 2, alpha)
    hovered = toolbar.hovered
    for b in toolbar.buttons:
        bg = (95, 95, 95) if b == hovered else BUTTON_BG
        fill_rounded_rect(frame, b.rect, bg, radius, 0.85)
        _draw_icon(frame, b, toolbar)
        if toolbar.is_selected(b):
            outline_rounded_rect(frame, b.rect, WHITE, radius, 3)
    if hovered is not None:
        draw_progress_ring(frame, hovered.center, toolbar.button_size // 2 + 4, toolbar.dwell_progress)


def draw_progress_ring(frame: np.ndarray, center: Point, radius: int, progress: float) -> None:
    """A ring that fills clockwise from 12 o'clock as progress goes 0 -> 1."""
    if progress <= 0:
        return
    cv2.circle(frame, center, radius, (0, 0, 0), 5, cv2.LINE_AA)
    end = -90 + 360 * min(progress, 1.0)
    cv2.ellipse(frame, center, (radius, radius), 0, -90, end, ACCENT, 4, cv2.LINE_AA)


# --- toast & help ----------------------------------------------------------------
def draw_toast(frame: np.ndarray, toasts: Toasts, now: float) -> None:
    shown = toasts.current(now)
    if shown is None:
        return
    text, opacity = shown
    fh, fw = frame.shape[:2]
    scale, thick = 0.9, 2
    (tw, th), _ = cv2.getTextSize(text, FONT, scale, thick)
    pad = 16
    x0 = (fw - tw) // 2 - pad
    y0 = int(fh * 0.78)
    rect = (x0, y0, x0 + tw + 2 * pad, y0 + th + 2 * pad)
    fill_rounded_rect(frame, rect, DARK, (th + 2 * pad) // 2, 0.75 * opacity)
    layer = frame.copy()
    cv2.putText(layer, text, (x0 + pad, y0 + pad + th), FONT, scale, WHITE, thick, cv2.LINE_AA)
    cv2.addWeighted(layer, opacity, frame, 1 - opacity, 0, dst=frame)


def draw_help(frame: np.ndarray, lines: tuple[tuple[str, str], ...] = HELP_LINES) -> None:
    fh, fw = frame.shape[:2]
    w, line_h = min(640, fw - 40), 38
    h = 90 + line_h * len(lines)
    x0, y0 = (fw - w) // 2, max(10, (fh - h) // 2)
    fill_rounded_rect(frame, (x0, y0, x0 + w, y0 + h), DARK, 24, 0.82)
    _text(frame, "Air Draw - gestures", (x0 + 28, y0 + 50), 0.9, WHITE, 2)
    for i, (left, right) in enumerate(lines):
        y = y0 + 95 + i * line_h
        _text(frame, left, (x0 + 28, y), 0.62, ACCENT)
        _text(frame, right, (x0 + w // 2 + 10, y), 0.62)


# --- hand, cursor, status ----------------------------------------------------------
def draw_skeleton(frame: np.ndarray, hand: HandFrame) -> None:
    h, w = frame.shape[:2]
    pts = [hand.point(i, w, h) for i in range(len(hand.landmarks))]
    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, pts[a], pts[b], (200, 200, 200), 2, cv2.LINE_AA)
    for p in pts:
        cv2.circle(frame, p, 4, (0, 140, 255), -1, cv2.LINE_AA)


def draw_cursor(frame: np.ndarray, point: Point, gesture: Gesture, color: Color, radius: int,
                eraser: bool = False) -> None:
    if gesture == Gesture.ERASE or (eraser and gesture == Gesture.DRAW):
        cv2.circle(frame, point, radius, WHITE, 2, cv2.LINE_AA)
    elif gesture == Gesture.DRAW:
        cv2.circle(frame, point, max(3, radius // 2), color, -1, cv2.LINE_AA)
    elif gesture == Gesture.HOVER:
        cv2.circle(frame, point, 10, color, 2, cv2.LINE_AA)


def draw_status(frame: np.ndarray, gesture: Gesture, fps: float) -> None:
    h = frame.shape[0]
    text = f"{gesture.value.upper()}   {fps:4.0f} fps   [h] help  [q] quit"
    _text(frame, text, (12, h - 16), 0.6)


__all__ = [
    "HELP_LINES", "draw_cursor", "draw_help", "draw_progress_ring", "draw_skeleton",
    "draw_status", "draw_toast", "draw_toolbar", "fill_rounded_rect",
]
