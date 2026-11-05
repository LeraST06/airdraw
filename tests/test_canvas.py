import numpy as np

from airdraw.canvas import Canvas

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
