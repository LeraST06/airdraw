# Air Draw: notes for Claude sessions

Air Draw lets you paint in the air with your index finger in front of a webcam.
Python, OpenCV, and the MediaPipe Tasks API (`HandLandmarker`, model in `models/`).

## How work happens here

- Several Claude sessions work in parallel, one feature each, on separate branches.
  The tasks are listed in `docs/ROADMAP.md`. Stay inside the files your task owns.
- **There is no webcam in cloud sessions.** The owner tests on a Mac with a real camera.
  So everything must be testable without a camera:
  - Use `tests/handmaker.py` to build fake hands (`make_hand(index=True, angle=30)`).
  - Use recordings in `tests/fixtures/recordings/*.jsonl` (made with
    `scripts/record_landmarks.py`) when they exist. Load with `airdraw.tracking.load_recording`.
  - Keep logic out of the camera loop so it can be unit tested.
- Before finishing: `pytest -q` must pass. Add tests for new behavior.
- At the end of your task, add a short "How to test with the camera" section to your PR
  description: what the owner should try in front of the webcam and what should happen.

## Layout

```
src/airdraw/
  types.py         shared types: Landmark, HandFrame, Gesture, landmark indices
  config.py        all settings (Config dataclass)
  app.py           main loop: camera -> tracker -> gesture -> canvas -> screen
  tracking/        tracker.py (MediaPipe), recording.py (save/load .jsonl)
  gestures/        detector.py: fingers_up, classify, GestureDetector (debounced)
  canvas/          canvas.py: strokes, undo, eraser, composite over video, save PNG
  ui/              overlay.py: toolbar, cursor, skeleton, status bar
scripts/record_landmarks.py   record webcam hand data for tests
tests/                        pytest; handmaker.py builds fake hands
```

## Rules

- Modules talk through the types in `types.py`. Changing those types affects every
  session, so only add fields (with defaults); don't rename or remove.
- Settings go in `Config`, not hard-coded numbers in the loop.
- Keep edits to `app.py` small and focused; other sessions edit it too.
- Colors are BGR (OpenCV order). Landmark x, y are normalized 0-1; convert with
  `HandFrame.point(i, width, height)`.
- The camera image is mirrored by default, so "Left"/"Right" handedness is as seen on screen.

## Commands

```
pip install -e ".[dev]"
pytest -q
python -m airdraw            # needs a webcam
```
