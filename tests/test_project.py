import subprocess

import pytest

from music_maker.project import ImportFailed, find_project, import_song
from music_maker.storage import sha256_file


@pytest.fixture
def tone(tmp_path):
    path = tmp_path / "Il mio Pezzo è qui.mp3"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=440:duration=2", str(path)], check=True
    )
    return path


def test_import_keeps_source_and_records_duration(tone, tmp_path):
    before = sha256_file(tone)
    project = import_song(tone, tmp_path / "ws")
    assert project.name == "il-mio-pezzo-e-qui"
    assert sha256_file(tone) == before == sha256_file(project.original)
    assert project.info["duration"] == pytest.approx(2, abs=0.1)
    assert project.mix.exists()


def test_same_song_reuses_project_and_other_song_gets_its_own(tone, tmp_path):
    ws = tmp_path / "ws"
    first = import_song(tone, ws)
    assert import_song(tone, ws) == first == find_project(first.name, ws)
    other = tmp_path / "x" / tone.name
    other.parent.mkdir()
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=220:duration=2", str(other)], check=True
    )
    assert import_song(other, ws).name == first.name + "-2"


@pytest.mark.parametrize(
    "name, content", [("broken.mp3", b"not audio at all" * 100), ("notes.txt", b"hello")]
)
def test_unreadable_file_creates_nothing(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content)
    ws = tmp_path / "ws"
    with pytest.raises(ImportFailed, match=name):
        import_song(path, ws)
    assert not ws.exists() or not list(ws.iterdir())
