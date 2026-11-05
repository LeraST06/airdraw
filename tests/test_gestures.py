import pytest
from handmaker import make_hand

from airdraw.gestures import GestureDetector, classify, fingers_up
from airdraw.types import Gesture


@pytest.mark.parametrize("angle", [0, 30, -30, 60])
def test_index_only_is_draw(angle):
    assert classify(make_hand(index=True, angle=angle)) == Gesture.DRAW


@pytest.mark.parametrize("angle", [0, 45])
def test_index_and_middle_is_hover(angle):
    assert classify(make_hand(index=True, middle=True, angle=angle)) == Gesture.HOVER


def test_open_palm_is_erase():
    assert classify(make_hand(True, True, True, True, True)) == Gesture.ERASE


def test_fist_is_idle():
    assert classify(make_hand()) == Gesture.IDLE


def test_no_hand_is_none():
    assert classify(None) == Gesture.NONE


def test_fingers_up_reads_each_finger():
    assert fingers_up(make_hand(index=True, pinky=True))[1:] == (True, False, False, True)


def test_thumb_detection():
    assert fingers_up(make_hand(thumb=True))[0] is True
    assert fingers_up(make_hand(thumb=False))[0] is False


def test_detector_waits_for_stable_gesture():
    det = GestureDetector(stable_frames=3)
    draw, hover = make_hand(index=True), make_hand(index=True, middle=True)
    for _ in range(3):
        det.update(draw)
    assert det.current == Gesture.DRAW
    # One stray frame should not switch the gesture.
    assert det.update(hover) == Gesture.DRAW
    assert det.update(draw) == Gesture.DRAW
    for _ in range(3):
        det.update(hover)
    assert det.current == Gesture.HOVER


def test_detector_drops_to_none_immediately():
    det = GestureDetector(stable_frames=5)
    for _ in range(5):
        det.update(make_hand(index=True))
    assert det.update(None) == Gesture.NONE
