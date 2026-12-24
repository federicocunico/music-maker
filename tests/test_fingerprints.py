"""The fingerprints of finished steps, written down once.

A step whose fingerprint changes runs again for every song people already have,
about 20 minutes each, and marks their edited tabs as older than the tab. So a
change here must be meant: a new ``version`` of a step whose result changed.
After such a change, write the file again:

    python tests/test_fingerprints.py
"""

import json
from pathlib import Path

import pytest

from music_maker import song
from music_maker.models import registry
from music_maker.project import Project
from music_maker.storage import write_json

FILE = Path(__file__).with_name("fingerprints.json")
SAVED = {
    "quality": {"mode": "quality", "fallback": False},
    "fast": {"mode": "fast", "fallback": False},
    "fallback": {"mode": "quality", "fallback": True},
    "lead and rhythm": {"mode": "quality", "fallback": False, "lead_rhythm": True},
    "harmony": {"mode": "quality", "fallback": False, "harmony": True},
    "harmony, open chords": {"mode": "quality", "fallback": False, "harmony": True, "voicing": "standard"},
    "everything": {"mode": "quality", "fallback": False, "lead_rhythm": True, "harmony": True},
}
ANSWERS = {
    "lineup": {"parts": [{"id": "guitar", "kind": "guitar", "name": "Guitar"}]},
    "rhythm": {"tempo": "constant", "bpm": 120, "beats_per_bar": 4, "first_downbeat": 1.0},
    "parts": {"parts": [{"id": "guitar", "kind": "guitar", "name": "Guitar"}], "operations": []},
}


def fingerprints(folder: Path) -> dict[str, dict[str, str]]:
    found = {}
    for name, saved in SAVED.items():
        project = Project(folder / name)
        write_json(project.root / "project.json", {"title": "Tune", "sha256": "0" * 64, "duration": 60.0})
        write_json(project.root / "settings.json", saved)
        pipeline, prints = song.make_pipeline(project), {}
        for stage in pipeline.stages:
            prints[stage.name] = pipeline._fingerprint(stage, prints, ANSWERS)
        found[name] = prints
    return found


@pytest.mark.parametrize("name", SAVED)
def test_songs_already_made_are_not_processed_again(name, tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))
    assert fingerprints(tmp_path)[name] == json.loads(FILE.read_text(encoding="utf-8"))[name]


if __name__ == "__main__":
    import tempfile

    registry.muscriptor_access = lambda: (True, "downloaded")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        write_json(FILE, fingerprints(Path(folder)))
