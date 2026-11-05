"""Gesture detection tests. All hands are fake (tests/handmaker.py), built for the
default 1280x720 frame so the aspect-ratio correction is exercised too."""

from dataclasses import replace

import pytest
from handmaker import make_hand as _make_hand
from handmaker import make_thumbs_up as _make_thumbs_up

from airdraw.config import Config
from airdraw.gestures import GestureDetector, classify, fingers_up
from airdraw.gestures.detector import HandMeasures, classify_pose, measure, read_pose
from airdraw.types import Gesture

CONFIG = Config()
ASPECT = CONFIG.width / CONFIG.height

OPEN = dict(thumb=True, index=True, middle=True, ring=True, pinky=True)
POSES = {
    Gesture.DRAW: dict(index=True),
    Gesture.HOVER: dict(index=True, middle=True),
    Gesture.ERASE: OPEN,
    Gesture.PINCH: dict(pinch=True),
    Gesture.IDLE: dict(),
}
# Ways a hand can appear: (handedness, image rotation, pitch, yaw).
VIEWS = [
    ("Right", 0, 0, 0),
    ("Left", 0, 0, 0),
    ("Right", 70, 0, 0),
    ("Right", -70, 0, 0),
    ("Left", 70, 0, 0),
    ("Left", -70, 0, 0),
    ("Right", 0, 70, 0),
    ("Right", 0, -70, 0),
    ("Right", 0, 0, 70),
    ("Left", 0, 0, -70),
    ("Right", 30, 45, -45),
    ("Left", -45, -60, 30),
]


def hand(*args, **kwargs):
    return _make_hand(*args, aspect=ASPECT, **kwargs)


def thumbs_up(**kwargs):
    return _make_thumbs_up(aspect=ASPECT, **kwargs)


def run(detector, frames):
    return [detector.update(f) for f in frames]


# --- Single-frame classification -------------------------------------------------

@pytest.mark.parametrize("angle", [0, 30, -30, 60])
def test_index_only_is_draw(angle):
    assert classify(hand(index=True, angle=angle)) == Gesture.DRAW


@pytest.mark.parametrize("angle", [0, 45])
def test_index_and_middle_is_hover(angle):
    assert classify(hand(index=True, middle=True, angle=angle)) == Gesture.HOVER


def test_open_palm_is_erase():
    assert classify(hand(**OPEN)) == Gesture.ERASE


def test_open_palm_without_thumb_is_still_erase():
    assert classify(hand(index=True, middle=True, ring=True, pinky=True)) == Gesture.ERASE


def test_fist_is_idle():
    assert classify(hand()) == Gesture.IDLE


def test_no_hand_is_none():
    assert classify(None) == Gesture.NONE


def test_fingers_up_reads_each_finger():
    assert fingers_up(hand(index=True, pinky=True))[1:] == (True, False, False, True)


@pytest.mark.parametrize("finger", range(5))
def test_fingers_up_each_finger_alone(finger):
    flags = [False] * 5
    flags[finger] = True
    assert fingers_up(hand(*flags)) == tuple(flags)


def test_thumb_detection():
    assert fingers_up(hand(thumb=True))[0] is True
    assert fingers_up(hand(thumb=False))[0] is False


def test_l_shape_draws():
    # Index up with the thumb out (an "L") is still drawing, not pinching.
    assert classify(hand(thumb=True, index=True)) == Gesture.DRAW


def test_mostly_bent_fingers_are_idle():
    assert fingers_up(hand(curl=0.6))[1:] == (False, False, False, False)
    assert classify(hand(curl=0.6)) == Gesture.IDLE


@pytest.mark.parametrize("scale", [0.3, 0.6, 1.0, 1.8])
@pytest.mark.parametrize("gesture", list(POSES))
def test_hand_size_does_not_matter(gesture, scale):
    assert classify(hand(**POSES[gesture], scale=scale)) == gesture


@pytest.mark.parametrize("center", [(0.1, 0.9), (0.9, 0.2), (0.5, 0.5)])
@pytest.mark.parametrize("gesture", list(POSES))
def test_position_does_not_matter(gesture, center):
    assert classify(hand(**POSES[gesture], center=center)) == gesture


# --- Left/right hands and tilt ----------------------------------------------------

@pytest.mark.parametrize("handedness,angle,pitch,yaw", VIEWS)
@pytest.mark.parametrize("gesture", list(POSES))
def test_gestures_work_for_both_hands_and_tilts(gesture, handedness, angle, pitch, yaw):
    h = hand(**POSES[gesture], handedness=handedness, angle=angle, pitch=pitch, yaw=yaw)
    assert classify(h) == gesture


@pytest.mark.parametrize("handedness,angle,pitch,yaw", VIEWS)
def test_ok_sign_is_pinch_for_all_views(handedness, angle, pitch, yaw):
    h = hand(pinch=True, middle=True, ring=True, pinky=True,
             handedness=handedness, angle=angle, pitch=pitch, yaw=yaw)
    assert classify(h) == Gesture.PINCH


@pytest.mark.parametrize("gesture", list(POSES))
def test_left_and_right_measure_the_same(gesture):
    right = measure(hand(**POSES[gesture], handedness="Right"))
    left = measure(hand(**POSES[gesture], handedness="Left"))
    assert left.extension == pytest.approx(right.extension)
    assert left.pinch == pytest.approx(right.pinch)


@pytest.mark.parametrize("angle", [0, 25, 45, 70, 90, 135, 180])
def test_measures_ignore_image_rotation(angle):
    base = measure(hand(index=True, middle=True))
    turned = measure(hand(index=True, middle=True, angle=angle))
    assert turned.extension == pytest.approx(base.extension)
    assert turned.pinch == pytest.approx(base.pinch)
    assert turned.index_reach == pytest.approx(base.index_reach)


@pytest.mark.parametrize("pitch,yaw", [(70, 0), (-70, 0), (0, 70), (0, -70), (50, 50)])
def test_measures_ignore_tilt_with_depth(pitch, yaw):
    base = measure(hand(index=True))
    tilted = measure(hand(index=True, pitch=pitch, yaw=yaw))
    assert tilted.extension == pytest.approx(base.extension)
    assert tilted.hand_size == pytest.approx(base.hand_size)


def test_aspect_correction_matters():
    # A hand built for a 16:9 frame, read as if the frame were square, gets distorted
    # when it is turned sideways; with the right aspect the numbers match upright.
    upright = measure(hand(pinch=True, pinch_gap=0.04))
    sideways = measure(hand(pinch=True, pinch_gap=0.04, angle=90))
    assert sideways.pinch == pytest.approx(upright.pinch)
    square = replace(CONFIG, width=720, height=720)
    assert measure(hand(pinch=True, pinch_gap=0.04, angle=90), square).pinch != pytest.approx(
        upright.pinch, rel=0.05)


@pytest.mark.parametrize("angle", [0, 45, -45])
@pytest.mark.parametrize("gesture", [Gesture.DRAW, Gesture.HOVER, Gesture.ERASE, Gesture.IDLE])
def test_works_without_depth_for_moderate_tilt(gesture, angle):
    flat = replace(CONFIG, gesture_depth_scale=0.0)
    assert classify(hand(**POSES[gesture], angle=angle, pitch=30), flat) == gesture


def test_works_without_depth_values():
    # Hands with all z = 0 (e.g. old recordings) still classify when upright.
    for gesture, pose in POSES.items():
        h = hand(**pose)
        flat = h.__class__(tuple(lm.__class__(lm.x, lm.y, 0.0) for lm in h.landmarks))
        assert classify(flat) == gesture


# --- Pinch ------------------------------------------------------------------------

def test_pinch_touching_is_pinch():
    assert classify(hand(pinch=True)) == Gesture.PINCH


@pytest.mark.parametrize("gap", [0.0, 0.01, 0.02, 0.035])
def test_small_gap_is_pinch(gap):
    assert classify(hand(pinch=True, pinch_gap=gap)) == Gesture.PINCH


@pytest.mark.parametrize("gap", [0.09, 0.12, 0.2])
def test_open_gap_is_not_pinch(gap):
    assert classify(hand(pinch=True, pinch_gap=gap)) != Gesture.PINCH


def test_pinch_distance_is_relative_to_hand_size():
    # Same pose at different sizes gives the same pinch measure.
    small = measure(hand(pinch=True, pinch_gap=0.05, scale=0.5))
    big = measure(hand(pinch=True, pinch_gap=0.05, scale=1.5))
    assert small.pinch == pytest.approx(big.pinch)
    # A gap that is a pinch for a big hand is not for a small one... in absolute terms:
    # 0.05 apart on a hand at scale 0.5 is 0.025 in the frame, but still the same pose.
    assert classify(hand(pinch=True, pinch_gap=0.03, scale=0.4)) == Gesture.PINCH


def test_pinch_measure_grows_with_gap():
    gaps = [0.0, 0.03, 0.06, 0.1, 0.15]
    values = [measure(hand(pinch=True, pinch_gap=g)).pinch for g in gaps]
    assert values == sorted(values)
    assert values[0] == pytest.approx(0.0, abs=1e-9)


def test_fist_with_thumb_near_index_is_not_pinch():
    # Make the thumb tip sit near the folded index tip by hand: the index is folded
    # into the palm, so it must not count as a pinch.
    m = measure(hand())
    close = replace(m, pinch=0.05)
    assert classify_pose(read_pose(close, CONFIG)) != Gesture.PINCH


def test_pinch_beats_other_finger_states():
    # OK sign (pinch + three fingers up) is a pinch, not erase or hover.
    assert classify(hand(pinch=True, middle=True, ring=True, pinky=True)) == Gesture.PINCH
    assert classify(hand(pinch=True, middle=True)) == Gesture.PINCH


# --- Thumbs-up --------------------------------------------------------------------

@pytest.mark.parametrize("handedness", ["Right", "Left"])
def test_thumbs_up(handedness):
    assert classify(thumbs_up(handedness=handedness)) == Gesture.THUMBS_UP


@pytest.mark.parametrize("angle", [-40, -20, 20, 40])
def test_thumbs_up_tolerates_some_lean(angle):
    assert classify(thumbs_up(angle=angle)) == Gesture.THUMBS_UP


@pytest.mark.parametrize("angle", [-90, -65, 65, 90, 180])
def test_thumb_sideways_or_down_is_not_thumbs_up(angle):
    assert classify(thumbs_up(angle=angle)) == Gesture.IDLE


@pytest.mark.parametrize("handedness", ["Right", "Left"])
@pytest.mark.parametrize("pitch,yaw", [(70, 0), (-70, 0), (0, 70), (0, -70), (45, 45)])
def test_thumbs_up_with_tilted_fist(handedness, pitch, yaw):
    assert classify(thumbs_up(handedness=handedness, pitch=pitch, yaw=yaw)) == Gesture.THUMBS_UP


def test_thumbs_up_needs_a_fist():
    # Thumb up but index pointing out sideways: that's drawing, not thumbs-up.
    assert classify(_make_thumbs_up(aspect=ASPECT, index=True)) == Gesture.DRAW
    # Thumb up with fingers half open (not a fist): idle.
    assert classify(_make_thumbs_up(aspect=ASPECT, curl=0.5)) != Gesture.THUMBS_UP


def test_released_pinch_is_not_thumbs_up():
    assert classify(hand(pinch=True, pinch_gap=0.1)) == Gesture.IDLE


def test_upright_fist_with_thumb_out_is_not_thumbs_up():
    # Hand facing the camera, fingers curled, thumb out to the side.
    assert classify(hand(thumb=True)) == Gesture.IDLE


def test_thumbs_up_angle_is_configurable():
    strict = replace(CONFIG, thumbs_up_max_angle=15.0)
    assert classify(thumbs_up(angle=30), strict) == Gesture.IDLE
    assert classify(thumbs_up(angle=10), strict) == Gesture.THUMBS_UP


# --- Hysteresis -------------------------------------------------------------------

def _measures(index: float, pinch: float = 2.0) -> HandMeasures:
    """Fake measurements: only the index extension (and pinch) vary."""
    return HandMeasures(extension=(0.5, index, 0.8, 0.8, 0.8), pinch=pinch,
                        index_reach=1.4, thumb_angle=90.0, hand_size=0.17)


def test_finger_hysteresis_holds_state_inside_band():
    on, off = CONFIG.finger_extend_on, CONFIG.finger_extend_off
    mid = (on + off) / 2
    curled = read_pose(_measures(0.8), CONFIG)
    extended = read_pose(_measures(1.4), CONFIG)
    assert not curled.fingers[1] and extended.fingers[1]
    # Same in-between value, different answer depending on where the finger came from.
    assert read_pose(_measures(mid), CONFIG, curled).fingers[1] is False
    assert read_pose(_measures(mid), CONFIG, extended).fingers[1] is True
    # Leaving the band switches state.
    assert read_pose(_measures(on + 0.01), CONFIG, curled).fingers[1] is True
    assert read_pose(_measures(off - 0.01), CONFIG, extended).fingers[1] is False


def test_pinch_hysteresis_holds_state_inside_band():
    on, off = CONFIG.pinch_on, CONFIG.pinch_off
    mid = (on + off) / 2
    apart = read_pose(_measures(1.1, pinch=1.0), CONFIG)
    pinched = read_pose(_measures(1.1, pinch=0.1), CONFIG)
    assert not apart.pinching and pinched.pinching
    assert read_pose(_measures(1.1, pinch=mid), CONFIG, apart).pinching is False
    assert read_pose(_measures(1.1, pinch=mid), CONFIG, pinched).pinching is True
    assert read_pose(_measures(1.1, pinch=off + 0.01), CONFIG, pinched).pinching is False


def test_finger_near_boundary_does_not_flicker():
    """Index wobbling around the old single threshold (1.1) keeps drawing."""
    det = GestureDetector(stable_frames=1)
    det.update(hand(index=True))
    assert det.current == Gesture.DRAW
    # Feed measurements straight through the pose reader the detector uses.
    pose = det.pose
    for value in [1.12, 1.08, 1.13, 1.05, 1.11, 1.02, 1.09]:
        pose = read_pose(_measures(value), det.config, pose)
        assert classify_pose(pose) == Gesture.DRAW


def test_half_bent_fingers_keep_previous_state():
    # curl=0.5 puts all four fingers inside the hysteresis band.
    half = hand(curl=0.5)
    from_open = GestureDetector(stable_frames=1)
    run(from_open, [hand(**OPEN), hand(**OPEN)])
    assert from_open.update(half) == Gesture.ERASE  # relaxing the palm keeps erasing
    from_fist = GestureDetector(stable_frames=1)
    run(from_fist, [hand(), hand()])
    assert from_fist.update(half) == Gesture.IDLE  # opening a fist a little does nothing yet


def test_wobbling_pinch_gap_stays_pinched():
    det = GestureDetector(stable_frames=1)
    gaps = [0.0, 0.06, 0.03, 0.065, 0.05, 0.07, 0.02]  # 0.06-0.07 is inside the band
    assert run(det, [hand(pinch=True, pinch_gap=g) for g in gaps]) == [Gesture.PINCH] * len(gaps)


def test_pinch_needs_clear_close_to_start():
    det = GestureDetector(stable_frames=1)
    det.update(hand(pinch=True, pinch_gap=0.15))
    # Inside the band, coming from open: not yet a pinch.
    assert det.update(hand(pinch=True, pinch_gap=0.065)) != Gesture.PINCH
    assert det.update(hand(pinch=True, pinch_gap=0.02)) == Gesture.PINCH
    # Opening wide releases it.
    assert det.update(hand(pinch=True, pinch_gap=0.15)) != Gesture.PINCH


def test_hysteresis_resets_when_hand_is_lost():
    det = GestureDetector(stable_frames=1)
    det.update(hand(pinch=True))
    assert det.pose is not None and det.pose.pinching
    det.update(None)
    assert det.pose is None
    # In-band gap with no history: treated as fresh (midpoint), not as still pinching.
    mid_gap = (CONFIG.pinch_on + CONFIG.pinch_off) / 2 * 0.17 + 0.004
    assert det.update(hand(pinch=True, pinch_gap=mid_gap)) != Gesture.PINCH


# --- Detector timing --------------------------------------------------------------

def test_detector_waits_for_stable_gesture():
    det = GestureDetector(stable_frames=3)
    draw, hover = hand(index=True), hand(index=True, middle=True)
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
        det.update(hand(index=True))
    assert det.update(None) == Gesture.NONE


def test_detector_uses_config_defaults():
    det = GestureDetector()
    assert det.stable_frames == CONFIG.gesture_stable_frames
    det = GestureDetector(config=replace(CONFIG, gesture_stable_frames=7))
    assert det.stable_frames == 7


def test_detector_switches_to_pinch():
    det = GestureDetector(stable_frames=2)
    run(det, [hand(index=True)] * 3)
    assert det.current == Gesture.DRAW
    assert run(det, [hand(pinch=True)] * 2)[-1] == Gesture.PINCH


def test_thumbs_up_needs_longer_hold():
    cfg = replace(CONFIG, gesture_stable_frames=3, thumbs_up_stable_frames=8)
    det = GestureDetector(config=cfg)
    results = run(det, [thumbs_up()] * 8)
    assert Gesture.THUMBS_UP not in results[:7]
    assert results[7] == Gesture.THUMBS_UP


def test_brief_thumbs_up_is_ignored():
    cfg = replace(CONFIG, gesture_stable_frames=3, thumbs_up_stable_frames=8)
    det = GestureDetector(config=cfg)
    frames = [hand()] * 3 + [thumbs_up()] * 5 + [hand()] * 3
    assert Gesture.THUMBS_UP not in run(det, frames)


def test_entered_fires_once_per_thumbs_up():
    cfg = replace(CONFIG, gesture_stable_frames=2, thumbs_up_stable_frames=4)
    det = GestureDetector(config=cfg)
    fired = []
    frames = [hand()] * 3 + [thumbs_up()] * 10 + [hand()] * 3 + [thumbs_up()] * 10
    for f in frames:
        det.update(f)
        fired.append(det.entered(Gesture.THUMBS_UP))
    assert sum(fired) == 2


def test_entered_is_false_while_gesture_continues():
    det = GestureDetector(stable_frames=1)
    det.update(hand(index=True))
    assert det.entered(Gesture.DRAW)
    det.update(hand(index=True))
    assert not det.entered(Gesture.DRAW)
    assert not det.entered(Gesture.HOVER)


def test_detector_exposes_measures_for_debugging():
    det = GestureDetector()
    det.update(hand(pinch=True))
    assert det.measures is not None and det.measures.pinch < CONFIG.pinch_on
    det.update(None)
    assert det.measures is None


def test_full_session_sequence():
    """Draw, lift to hover, pinch-draw, erase, thumbs-up to save, hand leaves."""
    cfg = replace(CONFIG, gesture_stable_frames=2, thumbs_up_stable_frames=5)
    det = GestureDetector(config=cfg)
    script = [
        (hand(index=True, angle=10), 6, Gesture.DRAW),
        (hand(index=True, middle=True, angle=-20), 6, Gesture.HOVER),
        (hand(pinch=True, handedness="Left", pitch=40), 6, Gesture.PINCH),
        (hand(**OPEN, yaw=50), 6, Gesture.ERASE),
        (thumbs_up(pitch=30), 8, Gesture.THUMBS_UP),
        (None, 1, Gesture.NONE),
    ]
    for frame, n, expected in script:
        run(det, [frame] * n)
        assert det.current == expected
