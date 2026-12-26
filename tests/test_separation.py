import json
from types import SimpleNamespace

import numpy as np
import pytest

from music_maker.audio import active_ranges, in_ranges
from music_maker.models import registry
from music_maker.models.separator import fit_length
from music_maker.stages.lineup import check, entry, propose
from music_maker.stages.separate import describe
from music_maker.storage import read_json

RATE = 44100


def burst(seconds, loud):
    """Noise at about -20 dB inside ``loud`` ranges, silence elsewhere."""
    audio = np.zeros((seconds * RATE, 2), dtype=np.float32)
    rng = np.random.default_rng(0)
    for a, b in loud:
        audio[int(a * RATE) : int(b * RATE)] = rng.normal(0, 0.1, (int(b * RATE) - int(a * RATE), 2))
    return audio


def test_activity_ranges():
    ranges = active_ranges(burst(10, [(1, 3), (3.2, 4), (7, 9)]), RATE)
    assert ranges == [[1.0, 4.0], [7.0, 9.0]]
    assert in_ranges(8, ranges) and not in_ranges(5.5, ranges)


def test_silent_stem_is_inactive():
    assert describe(burst(10, []), RATE) == {"active": False, "seconds": 0, "ranges": []}
    active = describe(burst(10, [(0, 5)]), RATE)
    assert active["active"] is True and json.dumps(active)


def test_fit_length():
    assert len(fit_length(np.ones((10, 2)), 12)) == 12 and len(fit_length(np.ones((10, 2)), 8)) == 8


def stems(**seconds):
    names = ["guitar", "bass", "drums", "lead_vocals", "other", "piano", "backing_vocals"]
    return {n: {"active": seconds.get(n, 0) >= 2, "seconds": seconds.get(n, 0)} for n in names}


def test_lineup_for_a_band_with_winds():
    proposal = propose(stems(guitar=80, bass=140, drums=150, lead_vocals=100, other=120), 0.5)
    assert [p["kind"] for p in proposal["value"]["parts"]] == ["guitar", "bass", "drums", "voice", "winds"]
    assert proposal["uncertain"][0]["listen"] and "winds=synth" in proposal["uncertain"][0]["options"]
    assert "piano" in proposal["inactive"]
    assert check(proposal["value"], proposal) is None


def test_inactive_stems_are_not_proposed():
    assert [p["kind"] for p in propose(stems(guitar=60), 0)["value"]["parts"]] == ["guitar"]


@pytest.mark.parametrize(
    "parts, text",
    [
        ([], "at least one"),
        ([{"id": "x", "kind": "kazoo"}], "kazoo"),
        ([entry("bass"), entry("bass")], "own id"),
        ([entry("bass"), {**entry("bass"), "id": "b2"}], "Only guitars"),
    ],
)
def test_invalid_lineups(parts, text):
    assert text in check({"parts": parts}, {})


def test_tampered_weights_are_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_MODELS", str(tmp_path))
    weights = registry.Weights("a.ckpt", {"a.ckpt": "0" * 64})
    with pytest.raises(registry.ModelRefused, match="missing"):
        registry.verify(weights)
    (tmp_path / "a.ckpt").write_bytes(b"tampered")
    with pytest.raises(registry.ModelRefused, match="SHA-256"):
        registry.ensure(weights)


def test_safe_load_refuses_pickled_code(tmp_path):
    import pickle

    import torch

    class Payload:
        def __reduce__(self):
            return print, ("executed",)

    torch.save({"model": Payload()}, tmp_path / "bad.pth")
    with registry.safe_torch_load(), pytest.raises(pickle.UnpicklingError):
        torch.load(tmp_path / "bad.pth", weights_only=False)


def test_a_second_guitar_is_welcome():
    from music_maker.edits import edit

    two = edit("lineup", {"parts": [entry("guitar"), entry("bass")]}, "+guitar", {})
    assert [(p["id"], p["name"]) for p in two["parts"]] == [
        ("guitar", "Guitar 1"),
        ("bass", "Bass"),
        ("guitar-2", "Guitar 2"),
    ]
    assert check(two, {}) is None


# --- the stage -----------------------------------------------------------------


@pytest.fixture
def separated(tmp_path, monkeypatch):
    """Runs the stage with stand-ins that hand out stems, and keeps what each model was given."""
    import weakref

    from music_maker.audio import write_audio
    from music_maker.stages import separate

    alive, given = {}, {}

    def run(**loud):
        def stand_in(audio, rate, weights):
            given[weights.filename] = (
                audio.copy(),
                sorted(name for name, stem in alive.items() if stem() is not None),
            )
            names = {
                registry.SIX_STEMS.filename: ("piano", "vocals", "guitar", "other", "bass", "drums"),
                registry.LEAD_BACKING.filename: ("vocals", "instrumental"),
                registry.DRUM_PIECES.filename: tuple(separate.PIECES),
                registry.WINDS.filename: ("woodwinds",),
            }[weights.filename]
            made = {}
            for i, name in enumerate(names):
                made[name] = burst(4, [(0, 3)] if loud.get(name, True) else []) * (1 - i / 10)
                if weights is registry.SIX_STEMS:
                    alive[name] = weakref.ref(made[name])
            return made

        monkeypatch.setattr(separate.separator, "separate", stand_in)
        write_audio(tmp_path / "mix.wav", burst(4, [(0, 3)]), RATE)
        out = tmp_path / "out"
        out.mkdir()
        project = SimpleNamespace(mix=tmp_path / "mix.wav")
        separate.run(SimpleNamespace(project=project, out=out, report=lambda *a: None))
        return out, given

    return run


def test_every_stem_is_written_in_the_order_it_always_had(separated):
    out, given = separated()
    names = "bass drums guitar piano other vocals lead_vocals backing_vocals".split()
    names += [f"drum_{piece}" for piece in ("kick", "snare", "toms", "hihat", "ride", "crash")]
    assert list(read_json(out / "stems.json")["stems"]) == names
    assert sorted(p.stem for p in out.glob("*.wav")) == sorted(names) and len(given) == 4


def test_a_stem_is_let_go_when_no_model_needs_it(separated):
    _, given = separated()
    in_memory = {weights: names for weights, (_, names) in given.items()}
    assert in_memory[registry.SIX_STEMS.filename] == []
    assert in_memory[registry.LEAD_BACKING.filename] == ["drums", "other", "vocals"]
    assert in_memory[registry.DRUM_PIECES.filename] == ["drums", "other"]
    assert in_memory[registry.WINDS.filename] == ["other"]


def test_the_next_model_gets_the_stem_and_not_its_file(separated):
    _, given = separated()
    vocals = given[registry.LEAD_BACKING.filename][0]
    assert np.array_equal(vocals, burst(4, [(0, 3)]) * 0.9)  # the file has 16 bits


def test_silent_stems_go_through_no_model(separated):
    out, given = separated(vocals=False, drums=False, other=False)
    assert list(given) == [registry.SIX_STEMS.filename]
    found = read_json(out / "stems.json")
    assert found["wind_share"] == 0 and len(found["stems"]) == 14
    assert not any(found["stems"][name]["active"] for name in ("lead_vocals", "backing_vocals", "drum_kick"))
