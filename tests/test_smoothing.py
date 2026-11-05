"""Tests for the One Euro filter and HandSmoother, using synthetic noisy hands."""

from __future__ import annotations

import math
import random
import statistics

import pytest
from handmaker import make_hand

from airdraw.config import Config
from airdraw.gestures import GestureDetector
from airdraw.tracking.smoothing import HandSmoother, OneEuroFilter
from airdraw.types import INDEX_TIP, Gesture, HandFrame, Landmark

FPS = 30.0
NOISE = 0.003  # about 4 px at 1280 wide, similar to real tracker jitter


def noisy(hand: HandFrame, rng: random.Random, sigma: float = NOISE) -> HandFrame:
    return HandFrame(
        landmarks=tuple(
            Landmark(lm.x + rng.gauss(0, sigma), lm.y + rng.gauss(0, sigma), lm.z)
            for lm in hand.landmarks
        ),
        handedness=hand.handedness,
        score=hand.score,
    )


def tip(hand: HandFrame) -> tuple[float, float]:
    lm = hand.landmarks[INDEX_TIP]
    return lm.x, lm.y


def default_smoother(**overrides) -> HandSmoother:
    return HandSmoother.from_config(Config(**overrides))


# --- OneEuroFilter ---------------------------------------------------------


def test_filter_first_value_passes_through():
    f = OneEuroFilter(min_cutoff=1.0, beta=0.0)
    assert f(0.42, 0.0) == 0.42


def test_filter_converges_on_constant_input():
    f = OneEuroFilter(min_cutoff=1.0)
    f(0.0, 0.0)
    out = 0.0
    for i in range(1, 120):
        out = f(1.0, i / FPS)
    assert out == pytest.approx(1.0, abs=1e-3)


def test_filter_beta_reduces_lag():
    slow, fast = OneEuroFilter(1.0, beta=0.0), OneEuroFilter(1.0, beta=20.0)
    for i in range(15):
        x = i * 0.05
        a, b = slow(x, i / FPS), fast(x, i / FPS)
    assert abs(x - b) < abs(x - a) / 3


def test_filter_handles_repeated_timestamp():
    f = OneEuroFilter(1.0, beta=1.0)
    f(0.0, 1.0)
    out = f(1.0, 1.0)  # same time: must not divide by zero
    assert math.isfinite(out) and 0.0 < out <= 1.0


def test_filter_reset_forgets_old_value():
    f = OneEuroFilter(1.0)
    f(0.0, 0.0)
    f(0.0, 0.1)
    f.reset()
    assert f(0.9, 0.2) == 0.9


# --- HandSmoother: smoothing quality -------------------------------------------


def test_jitter_shrinks_on_still_hand():
    rng = random.Random(1)
    smoother = default_smoother()
    base = make_hand(index=True)
    raw_x, out_x = [], []
    for i in range(300):
        raw = noisy(base, rng)
        out = smoother.update(raw, i / FPS)
        if i >= 30:  # let the filter settle
            raw_x.append(tip(raw)[0])
            out_x.append(tip(out)[0])
    assert statistics.pstdev(out_x) < 0.5 * statistics.pstdev(raw_x)
    # And it stays centred on the true position.
    assert statistics.mean(out_x) == pytest.approx(tip(base)[0], abs=0.002)


def _roughness(points: list[tuple[float, float]]) -> float:
    """Mean size of the second difference: how wobbly a path is from frame to frame."""
    return statistics.mean(
        math.dist((a[0] - 2 * b[0] + c[0], a[1] - 2 * b[1] + c[1]), (0, 0))
        for a, b, c in zip(points, points[1:], points[2:], strict=False)
    )


def test_slow_noisy_curve_is_smoother_and_stays_close():
    rng = random.Random(2)
    smoother = default_smoother()
    raw_path, out_path, out_err = [], [], []
    for i in range(240):
        t = i / FPS
        center = (0.5 + 0.2 * math.cos(t), 0.6 + 0.15 * math.sin(t))  # slow circle
        truth = make_hand(index=True, center=center)
        raw = noisy(truth, rng)
        out = smoother.update(raw, t)
        if i >= 30:
            raw_path.append(tip(raw))
            out_path.append(tip(out))
            out_err.append(math.dist(tip(out), tip(truth)))
    assert _roughness(out_path) < 0.5 * _roughness(raw_path)
    assert statistics.mean(out_err) < 0.01  # about 13 px at 1280 wide


@pytest.mark.parametrize("speed", [0.75, 1.5, 3.0])  # screen widths per second
def test_fast_moves_do_not_lag_much(speed):
    rng = random.Random(3)
    smoother = default_smoother(smoothing_reset_distance=0)
    step = speed / FPS
    lags = []
    for i in range(int(0.8 / step)):
        truth = make_hand(index=True, center=(0.1 + i * step, 0.6))
        out = smoother.update(noisy(truth, rng), i / FPS)
        if i >= 5:
            lags.append(abs(tip(truth)[0] - tip(out)[0]))
    # Lag stays well under one frame of movement.
    assert statistics.mean(lags) < 0.35 * step
    assert max(lags) < 0.6 * step


def test_step_is_followed_within_a_few_frames():
    smoother = default_smoother()
    start, end = make_hand(index=True, center=(0.4, 0.6)), make_hand(index=True, center=(0.5, 0.6))
    for i in range(10):
        smoother.update(start, i / FPS)
    for i in range(10, 16):
        out = smoother.update(end, i / FPS)
    assert abs(tip(out)[0] - tip(end)[0]) < 0.01


def test_preserves_handedness_score_and_z():
    smoother = default_smoother()
    hand = make_hand(index=True, handedness="Left")
    hand = HandFrame(
        landmarks=tuple(Landmark(lm.x, lm.y, 0.1 * k) for k, lm in enumerate(hand.landmarks)),
        handedness="Left",
        score=0.77,
    )
    out = smoother.update(hand, 0.0)
    assert out.handedness == "Left" and out.score == 0.77
    assert [lm.z for lm in out.landmarks] == [lm.z for lm in hand.landmarks]
    assert len(out.landmarks) == 21


def test_disabled_passes_frames_through():
    smoother = default_smoother(smoothing_enabled=False)
    rng = random.Random(4)
    for i in range(5):
        raw = noisy(make_hand(index=True), rng)
        assert smoother.update(raw, i / FPS) is raw


# --- HandSmoother: losing and finding the hand ----------------------------------


def test_no_hand_at_start_returns_none():
    smoother = default_smoother()
    assert smoother.update(None, 0.0) is None


def test_short_gap_holds_last_hand():
    smoother = default_smoother(lost_hand_grace_frames=3)
    hand = make_hand(index=True)
    last = smoother.update(hand, 0.0)
    for i in range(1, 4):
        assert smoother.update(None, i / FPS) is last
    assert smoother.missed_frames == 3


def test_long_gap_returns_none():
    smoother = default_smoother(lost_hand_grace_frames=3)
    smoother.update(make_hand(index=True), 0.0)
    results = [smoother.update(None, i / FPS) for i in range(1, 6)]
    assert results[:3] == [results[0]] * 3 and results[0] is not None
    assert results[3] is None and results[4] is None


def test_zero_grace_drops_hand_immediately():
    smoother = default_smoother(lost_hand_grace_frames=0)
    smoother.update(make_hand(index=True), 0.0)
    assert smoother.update(None, 1 / FPS) is None


def test_reappearing_hand_starts_at_new_spot():
    """After a real loss the cursor jumps to the new spot; it does not slide from the old one."""
    smoother = default_smoother(lost_hand_grace_frames=2, smoothing_reset_distance=0)
    for i in range(10):
        smoother.update(make_hand(index=True, center=(0.2, 0.7)), i / FPS)
    for i in range(10, 13):
        smoother.update(None, i / FPS)
    new = make_hand(index=True, center=(0.6, 0.7))
    out = smoother.update(new, 13 / FPS)
    assert tip(out) == pytest.approx(tip(new))


def test_reappearing_within_grace_keeps_filter_state():
    smoother = default_smoother(lost_hand_grace_frames=3)
    rng = random.Random(5)
    base = make_hand(index=True)
    for i in range(30):
        smoother.update(noisy(base, rng), i / FPS)
    smoother.update(None, 30 / FPS)
    raw = make_hand(index=True, center=(0.53, 0.75))  # sudden 0.03 shift right after the gap
    out = smoother.update(raw, 31 / FPS)
    # Still smoothed (not reset): the output lands between the old and new spot.
    assert tip(base)[0] < tip(out)[0] < tip(raw)[0] - 0.005


def test_big_jump_resets_instead_of_sliding():
    smoother = default_smoother(smoothing_reset_distance=0.25)
    for i in range(10):
        smoother.update(make_hand(index=True, center=(0.2, 0.7)), i / FPS)
    far = make_hand(index=True, center=(0.8, 0.7))
    out = smoother.update(far, 10 / FPS)
    assert tip(out) == pytest.approx(tip(far))


def test_one_missed_detection_does_not_break_a_stroke():
    """With smoothing in front of the detector, a dropout keeps the DRAW gesture."""
    smoother = default_smoother(lost_hand_grace_frames=3)
    detector = GestureDetector(stable_frames=3)
    hand = make_hand(index=True)
    gestures = []
    frames = [hand] * 6 + [None] + [hand] * 3
    for i, raw in enumerate(frames):
        gestures.append(detector.update(smoother.update(raw, i / FPS)))
    assert gestures[-5:] == [Gesture.DRAW] * 5


def test_hand_gone_ends_gesture_after_grace():
    smoother = default_smoother(lost_hand_grace_frames=2)
    detector = GestureDetector(stable_frames=1)
    hand = make_hand(index=True)
    frames = [hand] * 3 + [None] * 3
    gestures = [detector.update(smoother.update(raw, i / FPS)) for i, raw in enumerate(frames)]
    assert gestures == [Gesture.DRAW] * 5 + [Gesture.NONE]
