"""Write the expected Python results into web/tests/fixtures/shapes-parity.json.

The JS test (web/tests/shapes.test.js) checks that web/js/shapes.js gives the same
answer as src/airdraw/shapes/ for every stroke in that file. To add strokes, put
them in the file as {"name", "seed", "pts": [[x, y], ...]} and run:

    python web/tests/fixtures/make_shapes_parity.py
"""

from __future__ import annotations

import json
from pathlib import Path

from airdraw.shapes import recognize

PATH = Path(__file__).with_name("shapes-parity.json")


def main() -> None:
    strokes = json.loads(PATH.read_text())
    for s in strokes:
        r = recognize(s["pts"])
        s["kind"] = r.kind.value if r else None
        s["error"] = round(r.error, 6) if r else None
    PATH.write_text(json.dumps(strokes, separators=(",", ":")) + "\n")
    print(f"{len(strokes)} strokes, {sum(s['kind'] is not None for s in strokes)} snapped")


if __name__ == "__main__":
    main()
