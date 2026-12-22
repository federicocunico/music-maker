import random
import shutil
import subprocess
import threading

import pytest

from music_maker.project import ImportFailed, find_project, import_song, list_projects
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


def together(monkeypatch, sources, ws):
    """Import at once: each waits until the other is about to decode."""
    run, both = subprocess.run, threading.Barrier(len(sources), timeout=30)
    decodes = []

    def waiting(cmd, **kwargs):
        if cmd[0] == "ffmpeg":
            decodes.append(cmd)
            both.wait()
        return run(cmd, **kwargs)

    monkeypatch.setattr(subprocess, "run", waiting)
    results = [None] * len(sources)

    def work(i):
        try:
            results[i] = import_song(sources[i], ws)
        except BaseException as e:
            results[i] = e

    threads = [threading.Thread(target=work, args=[i], daemon=True) for i in range(len(sources))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    monkeypatch.setattr(subprocess, "run", run)
    assert all("-nostdin" in cmd for cmd in decodes), "ffmpeg must never wait for an answer"
    return results


def test_the_same_song_imported_twice_at_once_is_one_project(tone, tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    first, second = together(monkeypatch, [tone, tone], ws)
    assert first == second == import_song(tone, ws)
    assert [p.name for p in ws.iterdir()] == [first.name]


def test_two_songs_of_one_name_imported_at_once_are_both_kept(tone, tmp_path, monkeypatch):
    other = tmp_path / "x" / tone.name
    other.parent.mkdir()
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=220:duration=2", str(other)], check=True
    )
    ws = tmp_path / "ws"
    first, second = together(monkeypatch, [tone, other], ws)
    assert sorted([first.name, second.name]) == ["il-mio-pezzo-e-qui", "il-mio-pezzo-e-qui-2"]
    assert sha256_file(first.original) == sha256_file(tone)
    assert sha256_file(second.original) == sha256_file(other)
    assert len(list(ws.iterdir())) == 2


def test_the_reason_a_corrupt_file_cannot_be_decoded_is_readable(tmp_path):
    path = tmp_path / "corrupt.m4a"
    tone = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=5", "-c:a", "aac", str(path)]
    subprocess.run(tone, check=True)
    data = bytearray(path.read_bytes())
    third = len(data) // 3  # the sound in the middle, not the headers
    data[third : 2 * third] = random.Random(1).randbytes(third)
    path.write_bytes(data)
    with pytest.raises(ImportFailed, match="Cannot decode") as e:
        import_song(path, tmp_path / "ws")
    assert e.value.reason == "Invalid data found when processing input"


def test_a_folder_left_by_a_killed_import_is_not_a_song(tone, tmp_path):
    ws = tmp_path / "ws"
    project = import_song(tone, ws)
    shutil.copytree(project.root, ws / ".il-mio-pezzo-1234.tmp")
    assert list_projects(ws) == [project]
