# Air Draw

[![CI](https://github.com/lerast06/airdraw/actions/workflows/ci.yml/badge.svg)](https://github.com/lerast06/airdraw/actions/workflows/ci.yml)
[![Python 3.10 | 3.11 | 3.12](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](pyproject.toml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Paint in the air with your finger. A webcam and MediaPipe hand tracking turn your hand
into a brush.

**Try it in your browser, nothing to install: https://airdraw-web-tau.vercel.app/**
(the browser version lives in [`web/`](web/README.md)).

## Demo

![Air Draw demo](docs/demo.gif)

<!-- To record the demo: capture a short screen recording (10-15 s, ~800 px wide),
     convert it to a GIF, and save it as docs/demo.gif. -->

## Gestures

Drawing is index finger only.

| Gesture | Fingers | What it does |
|---|---|---|
| ☝️ Draw | Index finger up | Draws with the current color and brush (erases if the eraser tool is on) |
| ✌️ Hover | Index + middle up | Moves the cursor without drawing |
| 🖐️ Erase | Open palm | Erases under your palm |
| ✊ Pause | Fist | Does nothing, so you can move your hand freely |
| 👍 Save | Thumbs up (hold ~0.4 s) | Saves the drawing, same as the save button |
| 👉 Select | Point at a toolbar button for ~0.6 s (index, or index + middle) | A ring fills, then the button is selected |

Toolbar: 7 colors, 3 brush sizes, eraser, undo, clear, save.

### Keys

| Key | Action |
|---|---|
| `u` | Undo the last stroke |
| `r` | Redo |
| `c` | Clear the canvas |
| `s` | Save to `drawings/`: a PNG on white, a transparent PNG, and a `.json` of the strokes |
| `o` | Open the most recently saved `.json` drawing |
| `b` | Next brush (pen, marker, neon, spray) |
| `e` | Toggle the eraser tool |
| `g` | Toggle shape snapping (wobbly lines, circles, rectangles, triangles become clean shapes) |
| `h` | Show or hide the help overlay |
| `q` | Quit |

## Setup on macOS

1. **Install Python 3.12** (3.10-3.12 are tested). With [Homebrew](https://brew.sh):

   ```bash
   brew install python@3.12
   ```

2. **Get the code and create a virtual environment:**

   ```bash
   git clone https://github.com/lerast06/airdraw.git
   ```

   ```bash
   cd airdraw
   ```

   ```bash
   python3.12 -m venv .venv
   ```

   ```bash
   source .venv/bin/activate
   ```

3. **Install Air Draw:**

   ```bash
   pip install -e ".[dev]"
   ```

4. **Run it:**

   ```bash
   python -m airdraw
   ```

   The first time, macOS asks whether your terminal (or VS Code) may use the camera.
   Click **Allow**. If you missed the prompt, see [Troubleshooting](#troubleshooting).

The hand model is already included in `models/hand_landmarker.task`.

On Linux and Windows the same steps work; use your system's way of installing Python 3.12
and activate the venv with `.venv\Scripts\activate` on Windows.

## Development

```bash
pytest -q
```

```bash
ruff check .
```

```bash
python scripts/record_landmarks.py tests/fixtures/recordings/my_gesture.jsonl
```

Tests don't need a camera. Fake hands come from `tests/handmaker.py`, and recordings
(made with `scripts/record_landmarks.py`) store hand landmarks frame by frame so features
can be tested without a webcam. CI runs lint and tests on Ubuntu and macOS for Python
3.10, 3.11 and 3.12.

See [docs/ROADMAP.md](docs/ROADMAP.md) for planned features.

## Troubleshooting

### The window is black, or "camera not found"

macOS only gives the camera to apps you've allowed:

1. Open **System Settings > Privacy & Security > Camera**.
2. Turn on the app you run Air Draw from (Terminal, iTerm, VS Code, ...).
3. **Quit and reopen that app** (the permission only applies after a restart).

Also check that no other app (Zoom, FaceTime, Photo Booth) is using the camera. If you have
more than one camera, pick another one with `python -m airdraw --camera 1`.

### `cv2` errors after installing: `opencv-python` vs `opencv-contrib-python`

MediaPipe depends on `opencv-contrib-python`, while Air Draw lists `opencv-python`. Both
install a package called `cv2` into the same folder, so having both (or a half-removed one)
can cause errors like `AttributeError: module 'cv2' has no attribute ...`, a missing
`cv2.imshow`, or import crashes. Keep exactly one:

```bash
pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless
```

```bash
pip install opencv-contrib-python
```

`opencv-contrib-python` includes everything in `opencv-python`, so Air Draw works with it.
Don't use `opencv-python-headless` for running the app: it has no windows (CI uses it
only because the tests never open one).

### Python 3.13+ and mediapipe

MediaPipe often ships wheels for a new Python version months after it comes out. If
`pip install` says `No matching distribution found for mediapipe`, or tries to build it
from source, your Python is too new for the MediaPipe releases available. Use Python 3.12:

```bash
deactivate
```

```bash
rm -rf .venv
```

```bash
python3.12 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"
```

Check which Python a venv uses with `python --version`.

### `Hand model not found`

Run Air Draw from the repository folder, or check that `models/hand_landmarker.task`
exists. If it's missing, download it from the
[MediaPipe hand landmarker page](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker)
into `models/`.

## License

[MIT](LICENSE)
