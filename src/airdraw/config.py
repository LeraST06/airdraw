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

    save_dir: Path = PROJECT_ROOT / "drawings"
