# Air Draw

Paint in the air with your finger. A webcam and MediaPipe hand tracking turn your hand
into a brush.

## Gestures

| Hand | Action |
|---|---|
| Index finger up | Draw |
| Index + middle up | Move without drawing; hover over a color to pick it |
| Open palm | Erase |
| Fist | Pause |

Keys: `q` quit, `c` clear, `u` undo, `s` save to `drawings/`.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m airdraw
```

On macOS, allow camera access for your terminal or VS Code the first time
(System Settings > Privacy & Security > Camera).

## Development

```bash
pytest -q                                               # tests, no camera needed
python scripts/record_landmarks.py tests/fixtures/recordings/my_gesture.jsonl
```

Recordings store hand landmarks frame by frame so features can be tested without a camera.
See [docs/ROADMAP.md](docs/ROADMAP.md) for planned features.
