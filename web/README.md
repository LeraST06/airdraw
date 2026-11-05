# Air Draw in the browser

**Live: https://airdraw-web-tau.vercel.app/**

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

Toolbar: 7 colors, 3 brush sizes, shape snapping, undo, clear, download PNG. Buttons also
work with a mouse or touch, and keys `U` (undo), `C` (clear), `S` (download), `G` (shape
snapping on/off).

**Shape snapping** (on by default): when you finish a stroke that looks like a line,
circle, ellipse, rectangle or triangle, it is replaced with a clean version in the same
color and size. Undo removes the shape. Scribbles are left alone. Same rules and
thresholds as the Python app (`js/shapes.js` is a port of `src/airdraw/shapes/`).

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
js/shapes.js            shape snapping: recognize, shapeToPoints, snapLastStroke
tests/                  node --test suites; handmaker.js builds fake hands like tests/handmaker.py
```

## Deploy

**Vercel** (the live link above): the project is imported from this repo with
**Root Directory** set to `web` and **Framework Preset** set to **Other** (no build command).
Every push to `main` redeploys it, and pull requests get preview links.

**GitHub Pages** (optional): `.github/workflows/pages.yml` runs the tests and publishes this folder to GitHub Pages
on every push to `main` that touches `web/`. One-time setup: repo **Settings → Pages →
Source: GitHub Actions**. The site is then at `https://<owner>.github.io/<repo>/`.
