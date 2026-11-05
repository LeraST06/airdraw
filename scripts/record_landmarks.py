"""Record hand landmarks from the webcam to a .jsonl file.

These recordings let code be tested without a camera (for example in cloud sessions).

Usage:
    python scripts/record_landmarks.py tests/fixtures/recordings/draw_circle.jsonl

Press SPACE to start/stop recording, q to quit and save.
Tip: say what you did in the file name (draw_circle, hover_toolbar, erase_palm, ...).
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2

from airdraw.config import Config
from airdraw.gestures import classify
from airdraw.tracking import Recorder
from airdraw.tracking.tracker import HandTracker
from airdraw.ui import draw_skeleton


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--camera", type=int, default=0)
    args = parser.parse_args()

    config = Config(camera_index=args.camera)
    cap = cv2.VideoCapture(config.camera_index)
    recording = False
    rec_start = 0.0
    frames = 0
    start = time.monotonic()

    with HandTracker(config.model_path, num_hands=config.num_hands) as tracker, Recorder(args.output) as rec:
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                frame = cv2.flip(cv2.resize(frame, (config.width, config.height)), 1)
                now = time.monotonic()
                hands = tracker.process(frame, int((now - start) * 1000))
                if recording:
                    rec.write(int((now - rec_start) * 1000), hands)
                    frames += 1

                for h in hands:
                    draw_skeleton(frame, h)
                gesture = classify(hands[0] if hands else None)
                status = f"REC {frames} frames" if recording else "SPACE to record"
                cv2.putText(frame, f"{status}  |  {gesture.value}", (12, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255) if recording else (255, 255, 255), 2)
                cv2.imshow("Recorder", frame)

                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                if key == ord(" "):
                    recording = not recording
                    if recording:
                        rec_start = now
        finally:
            cap.release()
            cv2.destroyAllWindows()
    print(f"Saved {frames} frames to {args.output}")


if __name__ == "__main__":
    main()
