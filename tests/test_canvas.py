import json
import math

import cv2
import numpy as np
import pytest

from airdraw.canvas import Brush, Canvas, Stroke
from airdraw.canvas.curves import catmull_rom

RED = (0, 0, 255)


def test_stroke_paints_pixels():
    c = Canvas(200, 100)
    c.begin_stroke(RED, 6)
    c.add_point((10, 50))
    c.add_point((190, 50))
    c.end_stroke()
    img = c.render()
    assert tuple(img[50, 100]) == RED
    assert tuple(img[5, 5]) == (255, 255, 255)
    assert len(c.strokes) == 1


def test_eraser_removes_paint():
    c = Canvas(200, 100)
    c.begin_stroke(RED, 6)
    c.add_point((10, 50))
    c.add_point((190, 50))
    c.begin_stroke(RED, 40, eraser=True)
    c.add_point((100, 50))
    c.end_stroke()
    assert tuple(c.render()[50, 100]) == (255, 255, 255)
    assert tuple(c.render()[50, 20]) == RED


def test_undo_and_clear():
    c = Canvas(100, 100)
    for y in (20, 80):
        c.begin_stroke(RED, 4)
        c.add_point((10, y))
        c.add_point((90, y))
    c.end_stroke()
    c.undo()
    img = c.render()
    assert tuple(img[20, 50]) == RED
    assert tuple(img[80, 50]) == (255, 255, 255)
    c.clear()
    assert not c.strokes
    assert (c.render() == 255).all()


def test_composite_keeps_frame_where_unpainted():
    c = Canvas(50, 50)
    frame = np.full((50, 50, 3), 7, np.uint8)
    out = c.composite(frame)
    assert (out == 7).all()


def test_save_writes_png(tmp_path):
    c = Canvas(40, 40)
    path = c.save(tmp_path / "x.png")
    assert path.exists()


# --- smooth strokes ---------------------------------------------------------
def _turn_angles(path):
    """Direction change (degrees) at each interior point of a polyline."""
    d = np.diff(np.asarray(path, float), axis=0)
    d = d[np.linalg.norm(d, axis=1) > 1e-9]
    ang = np.arctan2(d[:, 1], d[:, 0])
    turn = np.abs((np.diff(ang) + np.pi) % (2 * np.pi) - np.pi)
    return np.degrees(turn)


def test_curve_passes_through_every_point():
    pts = [(10, 10), (60, 80), (120, 20), (180, 90)]
    curve = catmull_rom(pts)
    for p in pts:
        assert np.min(np.linalg.norm(curve - p, axis=1)) < 1e-6
    assert tuple(curve[0]) == pts[0] and tuple(curve[-1]) == pts[-1]


def test_curve_samples_are_close_together():
    curve = catmull_rom([(0, 0), (200, 0), (200, 200)], spacing=3)
    steps = np.linalg.norm(np.diff(curve, axis=0), axis=1)
    assert steps.max() < 6


def test_fast_sparse_circle_becomes_round():
    # A fast hand gives only 8 points around a circle: straight lines make an octagon.
    cx, cy, r = 100, 100, 80
    pts = [(cx + r * math.cos(a), cy + r * math.sin(a))
           for a in np.linspace(0, 2 * math.pi, 9)]
    curve = catmull_rom(pts, spacing=3)
    # Look at the middle segments; the two open ends can't know they're on a circle.
    angle = np.mod(np.arctan2(curve[:, 1] - cy, curve[:, 0] - cx), 2 * math.pi)
    middle = (angle > math.pi / 4) & (angle < 7 * math.pi / 4)
    radial = np.abs(np.linalg.norm(curve[middle] - (cx, cy), axis=1) - r)
    octagon_sag = r * (1 - math.cos(math.pi / 8))  # ~6 px
    assert radial.max() < octagon_sag / 4
    # No sharp corners: the straight octagon turns 45 degrees at every point.
    assert _turn_angles(curve).max() < 10


def test_zigzag_has_no_jagged_corners():
    zigzag = [(i * 30, 0 if i % 2 else 60) for i in range(8)]
    assert _turn_angles(zigzag).max() > 90
    assert _turn_angles(catmull_rom(zigzag)).max() < 30


def test_curve_handles_short_and_repeated_input():
    assert catmull_rom([(5, 5)]).shape == (1, 2)
    assert catmull_rom([(5, 5), (9, 9)]).shape == (2, 2)
    curve = catmull_rom([(5, 5), (5, 5), (40, 5), (40, 5), (80, 30)])
    assert np.isfinite(curve).all()


def test_smoothed_stroke_fills_between_sparse_points():
    c = Canvas(200, 200)
    cx, cy, r = 100, 100, 80
    c.begin_stroke(RED, 4)
    for a in np.linspace(0, 2 * math.pi, 9):
        c.add_point((round(cx + r * math.cos(a)), round(cy + r * math.sin(a))))
    c.end_stroke()
    img = c.render()
    # Midway between two input points the curve should be on the circle, not on the chord.
    a = math.pi / 8
    on_circle = (round(cy + r * math.sin(a)), round(cx + r * math.cos(a)))
    assert tuple(img[on_circle]) != (255, 255, 255)


# --- brushes ----------------------------------------------------------------
def _line(c, brush, color=RED, thickness=10, y=50):
    c.begin_stroke(color, thickness, brush=brush)
    c.add_point((20, y))
    c.add_point((180, y))
    c.end_stroke()


def test_stroke_records_its_brush():
    c = Canvas(200, 100)
    _line(c, Brush.MARKER)
    c.brush = Brush.NEON
    c.begin_stroke(RED, 6)
    c.add_point((5, 5))
    c.end_stroke()
    assert [s.brush for s in c.strokes] == [Brush.MARKER, Brush.NEON]
    assert Stroke(RED, 3).brush is Brush.PEN


def test_brush_next_cycles_through_all():
    seen = [Brush.PEN]
    for _ in range(len(Brush)):
        seen.append(seen[-1].next())
    assert seen[-1] is Brush.PEN
    assert set(seen) == set(Brush)


def test_marker_is_see_through_and_layers_darken():
    c = Canvas(200, 100)
    _line(c, Brush.MARKER)
    one = c.render()[50, 100].astype(int)
    assert 0 < one[2] and one[0] < 255 and one[0] > 60  # tinted, not solid red
    assert c.render_rgba()[50, 100, 3] < 200
    _line(c, Brush.MARKER)
    two = c.render()[50, 100].astype(int)
    assert two[0] < one[0]  # second layer is darker


def test_marker_does_not_darken_where_its_own_segments_overlap():
    c = Canvas(200, 100)
    c.begin_stroke(RED, 10, brush=Brush.MARKER)
    for x in range(20, 180, 2):  # many short, overlapping segments
        c.add_point((x, 50))
    c.end_stroke()
    row = c.render()[50, 30:170, 0].astype(int)
    assert row.max() - row.min() <= 2


def test_marker_shows_video_through():
    c = Canvas(200, 100)
    _line(c, Brush.MARKER, color=(0, 0, 0))
    frame = np.full((100, 200, 3), 200, np.uint8)
    px = c.composite(frame)[50, 100]
    assert 50 < px[0] < 200


def test_neon_has_bright_core_and_soft_glow():
    c = Canvas(200, 100)
    blue = (255, 0, 0)
    _line(c, Brush.NEON, color=blue)
    rgba = c.render_rgba()
    core = rgba[50, 100]
    assert core[3] > 240 and core[1] > 100 and core[2] > 100  # whitish core
    glow = rgba[50 + 12, 100]  # beyond the stroke's own width
    assert 0 < glow[3] < core[3]
    assert glow[0] > glow[2]  # glow is tinted with the stroke color
    # Glow fades with distance.
    assert rgba[50 + 20, 100, 3] < glow[3]


def test_spray_is_speckled_and_repeatable():
    c = Canvas(200, 100)
    _line(c, Brush.SPRAY, thickness=10)
    alpha = c.render_rgba()[:, :, 3]
    band = alpha[35:66, 20:181]
    covered = (band > 0).mean()
    assert 0.1 < covered < 0.9  # dots with gaps between them
    assert alpha[:20].max() == 0 and alpha[80:].max() == 0  # stays near the path

    # Undo + redo, and a reload, redraw exactly the same dots.
    before = c.render()
    c.undo()
    c.redo()
    assert (c.render() == before).all()
    again = Canvas(200, 100)
    again.load_dict(c.to_dict())
    assert (again.render() == before).all()


def test_spray_dots_do_not_move_while_drawing():
    c = Canvas(200, 100)
    c.begin_stroke(RED, 8, brush=Brush.SPRAY)
    c.add_point((20, 50))
    c.add_point((80, 50))
    early = c.render()[:, :60]
    c.add_point((150, 50))
    assert (c.render()[:, :60] == early).all()


@pytest.mark.parametrize("brush", list(Brush))
def test_every_brush_draws_live_and_after_finishing(brush):
    c = Canvas(200, 100)
    c.begin_stroke(RED, 8, brush=brush)
    c.add_point((20, 50))
    c.add_point((180, 50))
    live = c.render()
    assert (live != 255).any()
    c.end_stroke()
    assert (c.render() == live).all()


@pytest.mark.parametrize("brush", list(Brush))
def test_eraser_removes_every_brush(brush):
    c = Canvas(200, 100)
    _line(c, brush)
    c.begin_stroke(RED, 120, eraser=True)
    c.add_point((100, 50))
    c.end_stroke()
    assert c.render_rgba()[:, 60:140, 3].max() == 0


def test_strokes_near_edges_are_clipped_safely():
    c = Canvas(100, 60)
    for brush in Brush:
        c.begin_stroke(RED, 20, brush=brush)
        c.add_point((-30, -30))
        c.add_point((130, 90))
        c.add_point((500, 500))
        c.end_stroke()
    assert c.render().shape == (60, 100, 3)


# --- undo / redo ------------------------------------------------------------
def _hline(c, y):
    c.begin_stroke(RED, 4)
    c.add_point((10, y))
    c.add_point((90, y))
    c.end_stroke()


def _rows(c):
    img = c.render()
    return [y for y in range(0, 100, 10) if tuple(img[y, 50]) == RED]


def test_redo_after_undo():
    c = Canvas(100, 100)
    _hline(c, 20)
    _hline(c, 40)
    assert c.undo() and c.undo()
    assert _rows(c) == [] and not c.can_undo and c.can_redo
    assert c.redo()
    assert _rows(c) == [20]
    assert c.redo()
    assert _rows(c) == [20, 40]
    assert not c.redo() and not c.can_redo


def test_new_stroke_clears_redo():
    c = Canvas(100, 100)
    _hline(c, 20)
    c.undo()
    _hline(c, 60)
    assert not c.can_redo and not c.redo()
    assert _rows(c) == [60]


def test_undo_with_nothing_to_undo_is_harmless():
    c = Canvas(100, 100)
    assert not c.undo()
    assert not c.redo()


def test_clear_drops_redo():
    c = Canvas(100, 100)
    _hline(c, 20)
    c.undo()
    c.clear()
    assert not c.redo()


def test_history_limit_flattens_old_strokes():
    c = Canvas(100, 100, history_limit=3)
    for y in (10, 20, 30, 40, 50):
        _hline(c, y)
    undone = 0
    while c.undo():
        undone += 1
    assert undone == 3
    assert _rows(c) == [10, 20]  # older strokes stay, they're past the limit
    assert len(c.strokes) == 2
    for _ in range(3):
        c.redo()
    assert _rows(c) == [10, 20, 30, 40, 50]


def test_undo_while_drawing_drops_current_stroke():
    c = Canvas(100, 100)
    _hline(c, 20)
    c.begin_stroke(RED, 4)
    c.add_point((10, 60))
    c.add_point((90, 60))
    c.undo()
    assert _rows(c) == [20]  # the in-progress stroke is what gets undone
    assert len(c.strokes) == 1


# --- saving -----------------------------------------------------------------
def test_save_white_and_transparent_png(tmp_path):
    c = Canvas(200, 100)
    _line(c, Brush.PEN)
    white = cv2.imread(str(c.save(tmp_path / "w.png")), cv2.IMREAD_UNCHANGED)
    assert white.shape == (100, 200, 3)
    assert tuple(white[5, 5]) == (255, 255, 255)
    assert tuple(white[50, 100]) == RED

    clear = cv2.imread(str(c.save(tmp_path / "t.png", transparent=True)), cv2.IMREAD_UNCHANGED)
    assert clear.shape == (100, 200, 4)
    assert clear[5, 5, 3] == 0
    assert tuple(clear[50, 100]) == RED + (255,)


def test_transparent_render_keeps_marker_color_and_partial_alpha():
    c = Canvas(200, 100)
    _line(c, Brush.MARKER)
    px = c.render_rgba()[50, 100]
    assert tuple(px[:3]) == RED  # color isn't darkened by the transparency
    assert 90 < px[3] < 140


def test_save_with_custom_background():
    c = Canvas(40, 40)
    assert tuple(c.render((0, 0, 0))[5, 5]) == (0, 0, 0)


def test_json_round_trip(tmp_path):
    c = Canvas(200, 100)
    for i, brush in enumerate(Brush):
        _line(c, brush, color=(10 * i, 50, 200), y=15 + 20 * i)
    c.begin_stroke(RED, 30, eraser=True)
    c.add_point((100, 50))
    c.end_stroke()

    path = c.save_json(tmp_path / "d" / "drawing.json")
    data = json.loads(path.read_text())
    assert data["version"] == 1 and len(data["strokes"]) == 5
    assert data["strokes"][1]["brush"] == "marker"

    loaded = Canvas.from_json(path)
    assert loaded.strokes == c.strokes
    assert (loaded.render() == c.render()).all()

    other = Canvas(200, 100)
    _hline(other, 5)
    other.load_json(path)
    assert other.strokes == c.strokes  # replaces what was there
    assert not other.can_redo


def test_json_loaded_drawing_can_be_undone_and_redone(tmp_path):
    c = Canvas(100, 100)
    _hline(c, 20)
    _hline(c, 40)
    loaded = Canvas.from_json(c.save_json(tmp_path / "x.json"))
    loaded.undo()
    assert _rows(loaded) == [20]
    loaded.redo()
    assert _rows(loaded) == [20, 40]


def test_json_scales_to_a_different_canvas_size():
    c = Canvas(100, 100)
    _hline(c, 20)
    big = Canvas(200, 200)
    big.load_dict(c.to_dict())
    assert big.strokes[0].points == [(20, 40), (180, 40)]
    assert big.strokes[0].thickness == 8


def test_json_includes_stroke_in_progress():
    c = Canvas(100, 100)
    c.begin_stroke(RED, 4)
    c.add_point((10, 10))
    assert len(c.to_dict()["strokes"]) == 1


def test_json_rejects_newer_versions():
    with pytest.raises(ValueError):
        Canvas(10, 10).load_dict({"version": 99, "strokes": []})


def test_old_files_without_brush_load_as_pen():
    s = Stroke.from_dict({"color": [1, 2, 3], "thickness": 4, "points": [[1, 2]]})
    assert s.brush is Brush.PEN and s.points == [(1, 2)] and s.color == (1, 2, 3)


# --- fast paths give the same picture as a full redraw ----------------------
def _wiggly_strokes(c):
    rng = np.random.default_rng(1)
    for k, brush in enumerate(list(Brush) * 2):
        c.begin_stroke((40 * k % 255, 120, 200), int(rng.integers(3, 16)), brush=brush,
                       eraser=(k == 5))
        for t in np.linspace(0, 1, 25):
            c.add_point((int(20 + 260 * t), int(40 + 15 * k + 30 * math.sin(7 * t + k))))
        c.end_stroke()


def test_live_drawing_matches_a_fresh_redraw():
    c = Canvas(300, 220)
    _wiggly_strokes(c)
    fresh = Canvas(300, 220)
    fresh.load_dict(c.to_dict())
    assert (fresh.render() == c.render()).all()
    assert (fresh.render_rgba() == c.render_rgba()).all()


def test_partial_undo_repaint_matches_a_fresh_redraw():
    c = Canvas(300, 220)
    _wiggly_strokes(c)
    for _ in range(4):
        c.undo()
    fresh = Canvas(300, 220)
    fresh.load_dict(c.to_dict())
    diff = np.abs(fresh.render_rgba().astype(int) - c.render_rgba().astype(int))
    assert diff.max() <= 1  # float rounding in the blur, invisible


def test_composite_rejects_wrong_frame_size():
    with pytest.raises(ValueError):
        Canvas(50, 50).composite(np.zeros((40, 50, 3), np.uint8))
