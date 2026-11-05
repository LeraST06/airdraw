from handmaker import make_hand

from airdraw.tracking import Recorder, load_recording


def test_round_trip(tmp_path):
    path = tmp_path / "rec.jsonl"
    hand = make_hand(index=True)
    with Recorder(path) as rec:
        rec.write(0, [hand])
        rec.write(33, [])
    frames = list(load_recording(path))
    assert [f.t for f in frames] == [0, 33]
    assert len(frames[0].hands[0].landmarks) == 21
    assert abs(frames[0].hands[0].landmarks[8].y - hand.landmarks[8].y) < 1e-4
    assert frames[1].hands == []
