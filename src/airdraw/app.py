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
from airdraw.shapes import snap_last_stroke
from airdraw.tracking.smoothing import HandSmoother
from airdraw.tracking.tracker import HandTracker
from airdraw.types import INDEX_TIP, MIDDLE_MCP, Gesture
from airdraw.ui import (
    Action,
    Toasts,
    Toolbar,
    ToolbarEvent,
    draw_cursor,
    draw_help,
    draw_skeleton,
    draw_status,
    draw_toast,
    draw_toolbar,
)

WINDOW = "Air Draw"

# Keyboard shortcuts that do the same thing as toolbar buttons.
KEY_ACTIONS = {ord("u"): Action.UNDO, ord("c"): Action.CLEAR, ord("s"): Action.SAVE, ord("e"): Action.ERASER}


def handle_action(event: ToolbarEvent, canvas: Canvas, toasts: Toasts, config: Config, now: float) -> None:
    """React to a toolbar button or shortcut. Color/size/eraser state lives in the Toolbar."""
    if event.action == Action.UNDO:
        canvas.undo()
        toasts.show("Undo", now)
    elif event.action == Action.CLEAR:
        canvas.clear()
        toasts.show("Cleared", now)
    elif event.action == Action.SAVE:
        stem = config.save_dir / datetime.now().strftime("drawing_%Y%m%d_%H%M%S")
        canvas.save(stem.with_suffix(".png"))
        canvas.save(stem.with_name(stem.name + "_transparent.png"), transparent=True)
        canvas.save_json(stem.with_suffix(".json"))
        print(f"Saved {stem}.png (+ transparent PNG and .json)")
        toasts.show("Saved", now)


def run(config: Config) -> None:
    cap = cv2.VideoCapture(config.camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open camera {config.camera_index}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.height)

    canvas = Canvas(config.width, config.height, history_limit=config.history_limit,
                    brush=Brush(config.default_brush))
    detector = GestureDetector(config=config)
    smoother = HandSmoother.from_config(config)
    toolbar = Toolbar(
        config.palette, config.brush_sizes, width=config.width,
        button_size=config.toolbar_button_size, dwell_time=config.dwell_seconds,
        dwell_grace=config.dwell_grace_seconds, selected_size=config.default_brush_size,
    )
    toasts = Toasts(config.toast_seconds)
    show_help = False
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

                # Pointing at a toolbar button for a moment selects it.
                pointing = gesture in (Gesture.DRAW, Gesture.HOVER)
                event = toolbar.update(cursor, pointing, now)
                if event is not None:
                    handle_action(event, canvas, toasts, config, now)

                # Painting and erasing (never on top of the toolbar).
                # Open palm always erases; the index finger erases when the eraser tool is on.
                painting = gesture in (Gesture.DRAW, Gesture.ERASE)
                erasing = gesture == Gesture.ERASE or (gesture == Gesture.DRAW and toolbar.eraser)
                if painting and cursor is not None and not toolbar.contains(cursor):
                    if not canvas.drawing or canvas.erasing != erasing:
                        thickness = config.eraser_thickness if erasing else toolbar.brush_thickness
                        canvas.begin_stroke(toolbar.color, thickness, eraser=erasing)
                    canvas.add_point(cursor)
                else:
                    finished = canvas.drawing and not canvas.erasing
                    canvas.end_stroke()
                    if finished and config.shape_snapping:
                        snap_last_stroke(canvas, config)

                # Screen.
                out = canvas.composite(frame)
                if hand is not None:
                    draw_skeleton(out, hand)
                draw_toolbar(out, toolbar, config.toolbar_alpha)
                if cursor is not None:
                    radius = config.eraser_thickness // 2 if erasing else toolbar.brush_thickness
                    draw_cursor(out, cursor, gesture, toolbar.color, radius, eraser=toolbar.eraser)
                dt = now - last_frame_time
                last_frame_time = now
                if dt > 0:
                    fps = 0.9 * fps + 0.1 * (1.0 / dt)
                draw_status(out, gesture, fps)
                draw_toast(out, toasts, now)
                if show_help:
                    draw_help(out)
                cv2.imshow(WINDOW, out)

                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                if key == ord("h"):
                    show_help = not show_help
                elif key in KEY_ACTIONS:
                    handle_action(toolbar.select(KEY_ACTIONS[key]), canvas, toasts, config, now)
                elif key == ord("r"):
                    canvas.redo()
                    toasts.show("Redo", now)
                elif key == ord("b"):
                    canvas.brush = canvas.brush.next()
                    toasts.show(f"Brush: {canvas.brush.value}", now)
                elif key == ord("o"):
                    saved = sorted(config.save_dir.glob("drawing_*.json"))
                    if saved:
                        canvas.load_json(saved[-1])
                        toasts.show(f"Opened {saved[-1].name}", now)
                elif key == ord("g"):
                    config.shape_snapping = not config.shape_snapping
                    toasts.show(f"Shape snapping {'on' if config.shape_snapping else 'off'}", now)
                # Holding a thumbs-up saves, same as the save button.
                if detector.entered(Gesture.THUMBS_UP):
                    handle_action(toolbar.select(Action.SAVE), canvas, toasts, config, now)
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
