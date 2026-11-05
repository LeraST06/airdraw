"""Main loop: camera -> tracker -> gesture -> canvas -> screen.

Run with:  python -m airdraw
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime

import cv2

from airdraw.canvas import Brush, Canvas
from airdraw.config import Config
from airdraw.gestures import GestureDetector
from airdraw.tracking.smoothing import HandSmoother
from airdraw.tracking.tracker import HandTracker
from airdraw.types import INDEX_TIP, MIDDLE_MCP, Gesture
from airdraw.ui import Toolbar, draw_cursor, draw_skeleton, draw_status

WINDOW = "Air Draw"


def run(config: Config) -> None:
    cap = cv2.VideoCapture(config.camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open camera {config.camera_index}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.height)

    canvas = Canvas(config.width, config.height, history_limit=config.history_limit,
                    brush=Brush(config.default_brush))
    detector = GestureDetector(config.gesture_stable_frames)
    smoother = HandSmoother.from_config(config)
    toolbar = Toolbar(config.palette)
    start = time.monotonic()
    last_frame_time = start
    fps = 0.0

    with HandTracker(
        config.model_path,
        num_hands=config.num_hands,
        min_detection_confidence=config.min_detection_confidence,
        min_tracking_confidence=config.min_tracking_confidence,
    ) as tracker:
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                frame = cv2.resize(frame, (config.width, config.height))
                if config.mirror:
                    frame = cv2.flip(frame, 1)

                now = time.monotonic()
                hands = tracker.process(frame, int((now - start) * 1000))
                hand = smoother.update(hands[0] if hands else None, now)
                gesture = detector.update(hand)

                cursor = None
                if hand is not None:
                    anchor = MIDDLE_MCP if gesture == Gesture.ERASE else INDEX_TIP
                    cursor = hand.point(anchor, config.width, config.height)

                # Hovering over the toolbar picks a color.
                if gesture == Gesture.HOVER and cursor is not None:
                    hit = toolbar.hit_test(cursor)
                    if hit is not None:
                        toolbar.selected = hit

                # Painting and erasing.
                if gesture in (Gesture.DRAW, Gesture.PINCH, Gesture.ERASE) and cursor is not None:
                    eraser = gesture == Gesture.ERASE
                    if not canvas.drawing or canvas.erasing != eraser:
                        thickness = config.eraser_thickness if eraser else config.brush_thickness
                        canvas.begin_stroke(toolbar.color, thickness, eraser=eraser)
                    canvas.add_point(cursor)
                else:
                    canvas.end_stroke()

                # Screen.
                out = canvas.composite(frame)
                if hand is not None:
                    draw_skeleton(out, hand)
                toolbar.draw(out)
                if cursor is not None:
                    radius = config.eraser_thickness // 2 if gesture == Gesture.ERASE else config.brush_thickness
                    draw_cursor(out, cursor, gesture, toolbar.color, radius)
                dt = now - last_frame_time
                last_frame_time = now
                if dt > 0:
                    fps = 0.9 * fps + 0.1 * (1.0 / dt)
                draw_status(out, gesture, fps)
                cv2.imshow(WINDOW, out)

                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                if key == ord("c"):
                    canvas.clear()
                elif key == ord("u"):
                    canvas.undo()
                elif key == ord("r"):
                    canvas.redo()
                elif key == ord("b"):
                    canvas.brush = canvas.brush.next()
                    print(f"Brush: {canvas.brush.value}")
                elif key == ord("s") or detector.entered(Gesture.THUMBS_UP):
                    stem = config.save_dir / datetime.now().strftime("drawing_%Y%m%d_%H%M%S")
                    canvas.save(stem.with_suffix(".png"))
                    canvas.save(stem.with_name(stem.name + "_transparent.png"), transparent=True)
                    canvas.save_json(stem.with_suffix(".json"))
                    print(f"Saved {stem}.png, {stem.name}_transparent.png and {stem.name}.json")
                elif key == ord("o"):
                    saved = sorted(config.save_dir.glob("drawing_*.json"))
                    if saved:
                        canvas.load_json(saved[-1])
                        print(f"Opened {saved[-1]}")
        finally:
            cap.release()
            cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw in the air with your hand.")
    parser.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    parser.add_argument("--no-mirror", action="store_true", help="don't flip the camera image")
    args = parser.parse_args()
    run(Config(camera_index=args.camera, mirror=not args.no_mirror))


if __name__ == "__main__":
    main()
