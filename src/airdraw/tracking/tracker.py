"""Hand tracking with the MediaPipe Tasks API (HandLandmarker)."""

from __future__ import annotations

from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_tasks
from mediapipe.tasks.python import vision

from airdraw.types import HandFrame, Landmark


class HandTracker:
    """Turns BGR video frames into HandFrame objects.

    Use as a context manager, or call close() when done.
    """

    def __init__(
        self,
        model_path: Path,
        num_hands: int = 1,
        min_detection_confidence: float = 0.6,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        if not Path(model_path).exists():
            raise FileNotFoundError(f"Hand model not found: {model_path}")
        options = vision.HandLandmarkerOptions(
            base_options=mp_tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_tracking_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._last_ts = -1

    def process(self, frame_bgr: np.ndarray, timestamp_ms: int) -> list[HandFrame]:
        # VIDEO mode needs strictly increasing timestamps.
        timestamp_ms = max(int(timestamp_ms), self._last_ts + 1)
        self._last_ts = timestamp_ms

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, timestamp_ms)

        hands: list[HandFrame] = []
        for i, lms in enumerate(result.hand_landmarks):
            category = result.handedness[i][0] if result.handedness else None
            hands.append(
                HandFrame(
                    landmarks=tuple(Landmark(lm.x, lm.y, lm.z) for lm in lms),
                    handedness=category.category_name if category else "Right",
                    score=category.score if category else 1.0,
                )
            )
        return hands

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self) -> "HandTracker":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
