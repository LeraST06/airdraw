# Air Draw in the browser

The same idea as the Python app, as a static web page anyone can open from a link.
Plain HTML/CSS/JS, no build step. Hand tracking uses
[MediaPipe Tasks Vision](https://www.npmjs.com/package/@mediapipe/tasks-vision)
`HandLandmarker` (version pinned in `js/config.js`), loaded from jsDelivr. Video never
leaves the device.

## Gestures

| Gesture | Does |
|---|---|
| ☝️ Index finger | Draw (drawing is index finger only) |
| ✌️ Index + middle | Move without drawing |
| 🖐️ Open palm | Erase under the palm |
| 👉 Point at a toolbar button | Index, or index + middle, for 0.6 s: a ring fills and the button is pressed. The app never paints on the toolbar |

Toolbar: 7 colors, 3 brush sizes, undo, clear, download PNG. Buttons also work with a
mouse or touch, and keys `U` (undo), `C` (clear), `S` (download).

## Run locally

The camera needs HTTPS or `localhost`, so use a local server (opening the file directly won't work):

```bash
cd web
python3 -m http.server 8000
```

Then open http://localhost:8000.

## Tests

The logic has no DOM code and is tested with Node's built-in runner (Node 20+):

```bash
cd web
node --test
```

## Files

```
index.html, style.css   page and styles
js/app.js               DOM glue: camera, MediaPipe, render loop, toolbar
js/config.js            all settings (pinned MediaPipe version, palette, sizes, timings)
js/gestures.js          fingersUp / classify / GestureDetector (port of the Python detector)
js/one-euro.js          One Euro filter for the cursor
js/pipeline.js          landmarks -> debounced gesture + smoothed cursor, lost-hand grace period
js/dwell.js             toolbar hit-testing, dwell-to-select timing, ToolbarDwell (per-frame toolbar logic)
js/drawing.js           strokes, undo, clear, rendering helpers
tests/                  node --test suites; handmaker.js builds fake hands like tests/handmaker.py
```

## Deploy

`.github/workflows/pages.yml` runs the tests and publishes this folder to GitHub Pages
on every push to `main` that touches `web/`. One-time setup: repo **Settings → Pages →
Source: GitHub Actions**. The site is then at `https://<owner>.github.io/<repo>/`.
