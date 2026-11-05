"""UI logic tests: hit-testing, dwell timing, toolbar actions, toasts. Fake time, no camera."""

import numpy as np
import pytest

from airdraw.config import Config
from airdraw.ui import (
    Action,
    DwellSelector,
    Toasts,
    Toolbar,
    ToolbarEvent,
    draw_help,
    draw_toast,
    draw_toolbar,
)

COLORS = [(0, 0, 255), (0, 255, 0), (255, 0, 0)]


def make_toolbar(**kw) -> Toolbar:
    kw.setdefault("dwell_time", 0.6)
    kw.setdefault("dwell_grace", 0.15)
    return Toolbar(COLORS, (4, 8, 16), **kw)


def center_of(tb: Toolbar, action: Action, value: int = 0):
    return tb.button_for((action, value)).center


def hover(tb: Toolbar, point, start: float, seconds: float, fps: int = 30, active: bool = True):
    """Hold the cursor at `point` for `seconds`; return all events fired."""
    events = []
    for i in range(int(seconds * fps) + 1):
        ev = tb.update(point, active, start + i / fps)
        if ev is not None:
            events.append(ev)
    return events


# --- DwellSelector ------------------------------------------------------------
def test_dwell_fires_after_dwell_time():
    d = DwellSelector(0.6)
    assert d.update("a", 0.0) is None
    assert d.update("a", 0.3) is None
    assert d.progress == pytest.approx(0.5)
    assert d.update("a", 0.59) is None
    assert d.update("a", 0.6) == "a"
    assert d.progress == 1.0


def test_dwell_fires_only_once_while_staying():
    d = DwellSelector(0.6)
    fired = [d.update("a", t / 10) for t in range(0, 40)]
    assert [f for f in fired if f] == ["a"]


def test_dwell_refires_after_leaving_and_returning():
    d = DwellSelector(0.6, grace=0.1)
    d.update("a", 0.0)
    assert d.update("a", 0.7) == "a"
    d.update(None, 0.8)
    d.update(None, 1.0)  # gone longer than grace
    assert d.progress == 0
    d.update("a", 1.1)
    assert d.update("a", 1.75) == "a"


def test_passing_over_quickly_does_nothing():
    d = DwellSelector(0.6)
    t = 0.0
    for target in ["a", "a", "b", "b", "c", None, None]:
        assert d.update(target, t) is None
        t += 0.1


def test_switching_target_restarts_timer():
    d = DwellSelector(0.6)
    d.update("a", 0.0)
    d.update("a", 0.5)
    assert d.update("b", 0.55) is None
    assert d.progress == 0
    assert d.update("b", 1.0) is None
    assert d.update("b", 1.16) == "b"


def test_short_slip_off_target_keeps_progress():
    d = DwellSelector(0.6, grace=0.15)
    d.update("a", 0.0)
    d.update("a", 0.3)
    d.update(None, 0.35)  # one jittery frame off the edge
    assert d.target == "a"
    assert d.progress == pytest.approx(0.5)
    assert d.update("a", 0.6) == "a"


def test_long_slip_resets():
    d = DwellSelector(0.6, grace=0.15)
    d.update("a", 0.0)
    d.update("a", 0.3)
    d.update(None, 0.5)
    assert d.target is None and d.progress == 0


# --- Toolbar layout & hit testing ------------------------------------------------
def test_layout_has_all_buttons_in_order():
    tb = make_toolbar()
    actions = [b.action for b in tb.buttons]
    assert actions == [Action.COLOR] * 3 + [Action.SIZE] * 3 + [
        Action.ERASER, Action.UNDO, Action.CLEAR, Action.SAVE]


def test_buttons_do_not_overlap_and_fit_width():
    for width in (1280, 640, 400):
        tb = make_toolbar(width=width)
        rects = [b.rect for b in tb.buttons]
        for a, b in zip(rects, rects[1:], strict=False):
            assert a[2] < b[0]
        if width >= 640:
            assert tb.panel_rect[2] < width


def test_hit_test_centers_edges_and_gaps():
    tb = make_toolbar()
    for b in tb.buttons:
        assert tb.hit_test(b.center) == b
        x0, y0, x1, y1 = b.rect
        assert tb.hit_test((x0, y0)) == b
        assert tb.hit_test((x1, y1)) == b
    first, second = tb.buttons[0], tb.buttons[1]
    gap_x = (first.rect[2] + second.rect[0]) // 2
    assert tb.hit_test((gap_x, first.center[1])) is None
    assert tb.hit_test((640, 600)) is None
    assert tb.hit_test(None) is None


def test_contains_covers_panel_only():
    tb = make_toolbar()
    assert tb.contains(tb.buttons[0].center)
    assert not tb.contains((640, tb.height + 5))
    assert not tb.contains(None)


# --- Toolbar dwell & actions ---------------------------------------------------
def test_dwell_on_color_selects_it():
    tb = make_toolbar()
    events = hover(tb, center_of(tb, Action.COLOR, 2), 0.0, 1.0)
    assert events == [ToolbarEvent(Action.COLOR, 2)]
    assert tb.color == COLORS[2]


def test_short_hover_selects_nothing():
    tb = make_toolbar()
    assert hover(tb, center_of(tb, Action.COLOR, 2), 0.0, 0.4) == []
    assert tb.selected == 0


def test_sweeping_across_toolbar_selects_nothing():
    tb = make_toolbar()
    y = tb.buttons[0].center[1]
    x0, x1 = tb.buttons[0].rect[0], tb.buttons[-1].rect[2]
    # Cross the whole toolbar in 1 second at 30 fps.
    events = [tb.update((int(x0 + (x1 - x0) * i / 30), y), True, i / 30) for i in range(31)]
    assert all(e is None for e in events)


def test_inactive_hand_resets_dwell():
    tb = make_toolbar()
    p = center_of(tb, Action.UNDO)
    hover(tb, p, 0.0, 0.4)
    assert tb.update(p, False, 0.45) is None  # e.g. fist
    assert tb.dwell_progress == 0
    assert hover(tb, p, 0.5, 0.4) == []


def test_hovered_and_progress_for_ring():
    tb = make_toolbar()
    p = center_of(tb, Action.SAVE)
    tb.update(p, True, 0.0)
    tb.update(p, True, 0.3)
    assert tb.hovered.action == Action.SAVE
    assert tb.dwell_progress == pytest.approx(0.5)


def test_size_and_eraser_state():
    tb = make_toolbar()
    assert tb.brush_thickness == 8
    hover(tb, center_of(tb, Action.SIZE, 2), 0.0, 0.7)
    assert tb.brush_thickness == 16
    hover(tb, center_of(tb, Action.ERASER), 1.0, 0.7)
    assert tb.eraser
    assert tb.is_selected(tb.button_for((Action.ERASER, 0)))
    # Picking a color turns the eraser off.
    hover(tb, center_of(tb, Action.COLOR, 1), 2.0, 0.7)
    assert not tb.eraser and tb.color == COLORS[1]


def test_select_matches_keyboard_shortcuts():
    tb = make_toolbar()
    assert tb.select(Action.ERASER) == ToolbarEvent(Action.ERASER)
    assert tb.eraser
    tb.select(Action.ERASER)
    assert not tb.eraser
    assert tb.select(Action.UNDO) == ToolbarEvent(Action.UNDO)


def test_holding_on_undo_fires_once():
    tb = make_toolbar()
    events = hover(tb, center_of(tb, Action.UNDO), 0.0, 3.0)
    assert events == [ToolbarEvent(Action.UNDO)]


def test_toolbar_uses_config_defaults():
    cfg = Config()
    tb = Toolbar(cfg.palette, cfg.brush_sizes, width=cfg.width, selected_size=cfg.default_brush_size)
    assert tb.brush_thickness == cfg.brush_sizes[cfg.default_brush_size]
    assert tb.panel_rect[2] < cfg.width


# --- Toasts --------------------------------------------------------------------------
def test_toast_shows_then_fades_then_disappears():
    t = Toasts(duration=1.5, fade=0.4)
    assert t.current(0.0) is None
    t.show("Saved", 10.0)
    assert t.current(10.5) == ("Saved", 1.0)
    text, alpha = t.current(11.3)
    assert text == "Saved" and 0 < alpha < 1
    assert t.current(11.6) is None


def test_new_toast_replaces_old():
    t = Toasts(duration=1.0)
    t.show("Saved", 0.0)
    t.show("Cleared", 0.5)
    assert t.current(1.2)[0] == "Cleared"


# --- Rendering smoke tests (no window) ----------------------------------------------
def test_drawing_functions_run_and_change_pixels():
    frame = np.full((720, 1280, 3), 128, np.uint8)
    tb = make_toolbar()
    p = center_of(tb, Action.CLEAR)
    tb.update(p, True, 0.0)
    tb.update(p, True, 0.3)
    draw_toolbar(frame, tb)
    assert not (frame[: tb.height] == 128).all()
    toasts = Toasts()
    toasts.show("Saved", 0.0)
    draw_toast(frame, toasts, 0.1)
    draw_help(frame)
    assert frame.shape == (720, 1280, 3)


def test_draw_toolbar_on_tiny_frame_does_not_crash():
    frame = np.zeros((50, 200, 3), np.uint8)
    draw_toolbar(frame, make_toolbar(width=200))
    draw_help(frame)
