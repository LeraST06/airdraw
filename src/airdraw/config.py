"""App settings in one place."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

Color = tuple[int, int, int]  # BGR, as OpenCV uses


@dataclass
class Config:
    camera_index: int = 0
    width: int = 1280
    height: int = 720
    mirror: bool = True  # flip the camera so it behaves like a mirror

    model_path: Path = PROJECT_ROOT / "models" / "hand_landmarker.task"
    num_hands: int = 1
    min_detection_confidence: float = 0.6
    min_tracking_confidence: float = 0.5

    # Frames a new gesture must hold before it takes effect (reduces flicker).
    gesture_stable_frames: int = 3
    # Thumbs-up means "save", so it must be held longer before it counts (~0.4 s at 30 fps).
    thumbs_up_stable_frames: int = 12

    # Gesture thresholds (see gestures/detector.py). Each on/off pair is a hysteresis
    # band: a finger must pass "on" to count as extended and drop below "off" to count
    # as curled again, so it doesn't flicker when it sits near one value.
    # Finger extended: tip-to-wrist distance / middle-joint-to-wrist distance.
    finger_extend_on: float = 1.2
    finger_extend_off: float = 1.0
    # Thumb extended: thumb tip vs thumb knuckle, measured from the pinky knuckle.
    thumb_extend_on: float = 1.15
    thumb_extend_off: float = 1.0
    # Pinch: thumb tip to index tip, in palm lengths (wrist to middle knuckle).
    pinch_on: float = 0.3
    pinch_off: float = 0.45
    # Index tip must be at least this many palm lengths from the wrist for a pinch
    # (stops a fist with the thumb near the index from reading as a pinch).
    pinch_min_index_reach: float = 1.0
    # Thumbs-up: largest angle between the thumb and straight up, in degrees.
    thumbs_up_max_angle: float = 50.0
    # Thumbs-up also needs a closed fist: index tip within this many palm lengths of the wrist.
    thumbs_up_max_index_reach: float = 1.0
    # Weight of landmark depth (z) in distances. 1.0 keeps tilted hands reading right;
    # 0.0 uses only the 2D image positions (try this if depth is too noisy).
    gesture_depth_scale: float = 1.0

    # Cursor smoothing (One Euro filter on every landmark, see tracking/smoothing.py).
    smoothing_enabled: bool = True
    smoothing_min_cutoff: float = 1.0  # Hz when still; lower = steadier but laggier
    smoothing_beta: float = 20.0       # higher = less lag on fast moves
    smoothing_d_cutoff: float = 1.0    # Hz, for the speed estimate
    # Jump (normalized units) that counts as a new hand: reset instead of sliding over.
    smoothing_reset_distance: float = 0.25
    # Missed detections in a row to ignore before the hand counts as gone.
    lost_hand_grace_frames: int = 3

    brush_thickness: int = 8
    eraser_thickness: int = 60
    palette: list[Color] = field(
        default_factory=lambda: [
            (60, 60, 255),    # red
            (60, 180, 255),   # orange
            (60, 230, 230),   # yellow
            (90, 200, 90),    # green
            (255, 160, 60),   # blue
            (220, 90, 180),   # purple
            (255, 255, 255),  # white
        ]
    )

    # Toolbar / UI
    brush_sizes: tuple[int, ...] = (4, 8, 16)  # small, medium, large
    default_brush_size: int = 1  # index into brush_sizes
    dwell_seconds: float = 0.6  # hover this long on a button to select it
    dwell_grace_seconds: float = 0.15  # brief slips off a button don't reset the ring
    toolbar_alpha: float = 0.55  # toolbar background opacity
    toast_seconds: float = 1.5

    save_dir: Path = PROJECT_ROOT / "drawings"

    # Canvas: how many strokes undo can go back (older ones become permanent),
    # and the brush to start with ("pen", "marker", "neon" or "spray").
    history_limit: int = 50
    default_brush: str = "pen"

    # Shape snapping: a finished stroke that looks like a line, circle, ellipse,
    # rectangle or triangle is replaced by a clean version. Toggle with 'g'.
    shape_snapping: bool = True
    shape_min_size: int = 40          # px; smaller strokes are never snapped
    shape_tolerance: float = 0.03     # max fit error / shape size; lower = stricter
    shape_axis_snap_deg: float = 8.0  # straighten lines/rectangles this close to level
