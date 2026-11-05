"""Save and load hand tracking sessions as JSON Lines.

Recordings let code be tested without a camera: record once with
scripts/record_landmarks.py, then replay the file in tests.

File format: one JSON object per line:
    {"t": <ms since start>, "hands": [{"handedness": "Right", "score": 0.98,
                                       "landmarks": [[x, y, z], ... 21 items]}]}
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from airdraw.types import HandFrame, Landmark


@dataclass(frozen=True)
class RecordedFrame:
    t: int
    hands: list[HandFrame]


def hand_to_dict(hand: HandFrame) -> dict:
    return {
        "handedness": hand.handedness,
        "score": round(hand.score, 4),
        "landmarks": [[round(lm.x, 5), round(lm.y, 5), round(lm.z, 5)] for lm in hand.landmarks],
    }


def hand_from_dict(data: dict) -> HandFrame:
    return HandFrame(
        landmarks=tuple(Landmark(*p) for p in data["landmarks"]),
        handedness=data.get("handedness", "Right"),
        score=data.get("score", 1.0),
    )


class Recorder:
    def __init__(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._file = open(path, "w", encoding="utf-8")

    def write(self, t_ms: int, hands: list[HandFrame]) -> None:
        line = {"t": int(t_ms), "hands": [hand_to_dict(h) for h in hands]}
        self._file.write(json.dumps(line) + "\n")

    def close(self) -> None:
        self._file.close()

    def __enter__(self) -> Recorder:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def load_recording(path: Path) -> Iterator[RecordedFrame]:
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            data = json.loads(line)
            yield RecordedFrame(t=data["t"], hands=[hand_from_dict(h) for h in data["hands"]])
