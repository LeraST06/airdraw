# Roadmap: parallel cloud sessions

Each task below is one Claude cloud session on its own branch. Paste the **Prompt** block
into a new session at claude.ai/code with this repo selected. Tasks 1-7 can all run at the
same time. Run task 8 after the others are merged.

Every session reads `CLAUDE.md` automatically (no webcam, tests must pass, stay in your files).

---

## 1. Smooth, steady tracking
**Owns:** `src/airdraw/tracking/` (new `smoothing.py`), small hook in `app.py`

```
Read CLAUDE.md and docs/ROADMAP.md (task 1). Branch: feature/smoothing.
Make the cursor steady and responsive. Add src/airdraw/tracking/smoothing.py with a
One Euro filter (per landmark, x and y) and a HandSmoother class that takes HandFrame
objects and returns smoothed HandFrames. Handle the hand disappearing and reappearing
(reset, don't drag a line from the old spot). Add a short "lost hand" grace period
of a few frames so a single missed detection doesn't break a stroke. Put the filter
settings in Config. Wire it into app.py with a minimal change. Write tests with
synthetic noisy paths (jitter should shrink, fast moves should not lag much).
Open a PR with a "How to test with the camera" section.
```

## 2. Better gestures
**Owns:** `src/airdraw/gestures/`, `tests/test_gestures.py`

```
Read CLAUDE.md and docs/ROADMAP.md (task 2). Branch: feature/gestures.
Make gesture detection more reliable and add new gestures:
- Pinch (thumb tip to index tip, distance relative to hand size) as an alternative
  draw mode: add Gesture.PINCH to types.py (only add, don't rename).
- Hysteresis on finger-extended thresholds so fingers don't flicker near the boundary.
- Thumbs-up gesture that the app can use for "save" (add Gesture.THUMBS_UP).
- Make detection work for left and right hands and for hands tilted up to ~70 degrees.
Extend tests/handmaker.py if needed (e.g. pinch poses). Add many tests. Don't change
app.py except to add the new gestures to the existing if/else in the smallest way.
Open a PR with a "How to test with the camera" section.
```

## 3. Brushes and nicer strokes
**Owns:** `src/airdraw/canvas/`, `tests/test_canvas.py`

```
Read CLAUDE.md and docs/ROADMAP.md (task 3). Branch: feature/brushes.
Improve the canvas:
- Smooth strokes (Catmull-Rom or quadratic curves between points, no jagged corners
  when the hand moves fast).
- Brush types: pen (current), marker (semi-transparent), neon/glow, spray. A Brush
  enum or small class; Stroke records which brush it used.
- Redo (after undo), with a sensible history limit.
- Save to PNG with transparent background as well as white.
- Save/load the drawing as JSON (stroke list), so drawings can be reopened.
Keep Canvas's existing public methods working (other sessions call them).
Add tests for each feature. Open a PR with a "How to test with the camera" section.
```

## 4. Toolbar and on-screen UI
**Owns:** `src/airdraw/ui/`, new `tests/test_ui.py`

```
Read CLAUDE.md and docs/ROADMAP.md (task 4). Branch: feature/ui.
Build a proper on-screen UI you control with your hand:
- Dwell-to-select: hovering on a button for ~0.6 s selects it, with a filling ring
  showing progress (so passing over a button by accident does nothing).
- Toolbar buttons: colors, brush size (small/medium/large), eraser, undo, clear, save.
  Represent actions as an enum the app reacts to; keep UI logic separate from drawing.
- A help overlay toggled with 'h' showing the gestures.
- Small toast messages ("Saved", "Cleared").
- Make it look clean: rounded buttons, semi-transparent toolbar background.
Test the hit-testing and dwell logic with fake time and positions (no camera).
Update app.py to use the new toolbar actions with focused changes.
Open a PR with a "How to test with the camera" section.
```

## 5. Shape snapping
**Owns:** new `src/airdraw/shapes/`, new `tests/test_shapes.py`

```
Read CLAUDE.md and docs/ROADMAP.md (task 5). Branch: feature/shapes.
Add "shape snapping": when a finished stroke looks like a line, circle, rectangle,
or triangle, replace it with a clean version of that shape. Put recognition in
src/airdraw/shapes/ as a pure function: recognize(points) -> ShapeResult | None,
plus a function that turns a ShapeResult into stroke points. Make it toggleable in
Config and with the 'g' key. Test with generated wobbly shapes, and make sure random
scribbles are NOT snapped. Keep app.py changes minimal.
Open a PR with a "How to test with the camera" section.
```

## 6. CI, packaging, and repo polish
**Owns:** `.github/`, `README.md`, `pyproject.toml`, `docs/` (except ROADMAP.md)

```
Read CLAUDE.md and docs/ROADMAP.md (task 6). Branch: feature/ci.
- GitHub Actions workflow: run pytest on Python 3.10-3.12 on Ubuntu and macOS.
  Tests must not need a camera (install opencv-python-headless in CI if needed).
- Add ruff for linting with a light config; fix lint issues in existing code without
  changing behavior.
- Improve README: badges, clear setup steps for macOS, a gestures table, a section
  for a demo GIF (placeholder path docs/demo.gif), troubleshooting (camera permission,
  opencv-python vs opencv-contrib-python conflict, Python 3.13+ and mediapipe).
- Add a LICENSE (MIT).
Open a PR.
```

## 7. Browser version (shareable demo)
**Owns:** new `web/` folder only

```
Read CLAUDE.md and docs/ROADMAP.md (task 7). Branch: feature/web.
Build a browser version of Air Draw in web/ that anyone can open from a link:
plain HTML/CSS/JS (no build step), MediaPipe Tasks Vision for JavaScript
(HandLandmarker, loaded from a CDN with a pinned version), webcam via getUserMedia.
Same gestures as the Python app (index = draw, index+middle = hover/select,
open palm = erase), a color/brush toolbar with dwell-select, undo, clear, and
download as PNG. Smooth the cursor (One Euro filter). Put pure logic (gesture
classification, smoothing) in separate JS modules with tests runnable by
`node --test`. Add a GitHub Actions workflow that deploys web/ to GitHub Pages.
Open a PR with a "How to test" section.
```

## 8. Integration and final pass (after 1-7 are merged)

```
Read CLAUDE.md and docs/ROADMAP.md (task 8). Branch: feature/integration.
All feature branches are merged. Make them work together well in app.py:
smoothing feeds gestures, the toolbar controls brushes and sizes, pinch and
thumbs-up gestures do something useful, shape snapping applies on stroke end.
Remove duplicated code, make sure Config holds all settings, run all tests,
and fix anything broken. Then write a checklist in the PR of everything the
owner should try with the camera.
```

---

## Ideas for later
- Two-hand mode: left hand picks color/size, right hand draws.
- Color wheel picked by pinch-and-drag.
- Recording a time-lapse video of the drawing.
- Draw in 3D using landmark depth (z).
