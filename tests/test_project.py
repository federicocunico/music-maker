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


def video(path, *sound, seconds=3):
    """A small MP4: moving colours, and the sound ``sound`` tells ffmpeg to put in it."""
    picture = ["-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x240:rate=10"]
    cmd = ["ffmpeg", "-v", "error", *picture, *sound, "-c:v", "mpeg4", "-b:v", "2M", str(path)]
    subprocess.run(cmd, check=True)
    return path


def tone_of(pitch, seconds=3):
    return ["-f", "lavfi", "-i", f"sine={pitch}:duration={seconds}"]


def samples(path):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "s16le", "-"]
    return subprocess.run(cmd, check=True, capture_output=True).stdout


def tracks(path):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)]
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.split()


@pytest.mark.parametrize("codec", ["aac", "libmp3lame"])
def test_only_the_sound_of_a_video_is_kept_and_unchanged(tmp_path, codec):
    source = video(tmp_path / "Lezione 2.MP4", *tone_of(440), "-c:a", codec)
    before, ws = sha256_file(source), tmp_path / "ws"
    project = import_song(source, ws)
    assert sha256_file(source) == before
    assert project.name == "lezione-2" and project.info["title"] == "Lezione 2"
    assert project.info["duration"] == pytest.approx(3, abs=0.1)
    assert project.original.name == "original.m4a" and tracks(project.original) == ["audio"]
    assert samples(project.original) == samples(source)
    assert project.original.stat().st_size < source.stat().st_size / 2
    assert import_song(source, ws) == project and len(list(ws.iterdir())) == 1


def test_the_first_sound_of_a_video_is_the_one_kept(tmp_path):
    both = [*tone_of(440), *tone_of(880), "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:a", "aac"]
    source = video(tmp_path / "two.mp4", *both)
    project = import_song(source, tmp_path / "ws")
    assert tracks(project.original) == ["audio"] and samples(project.original) == samples(source)


def test_a_video_without_sound_creates_nothing(tmp_path):
    ws = tmp_path / "ws"
    with pytest.raises(ImportFailed, match="no audio stream found"):
        import_song(video(tmp_path / "silent.mp4"), ws)
    assert not ws.exists() or not list(ws.iterdir())


def test_a_damaged_video_creates_nothing(tmp_path):
    source = video(tmp_path / "damaged.mp4", *tone_of(440), "-c:a", "aac")
    source.write_bytes(source.read_bytes()[: source.stat().st_size // 2])
    ws = tmp_path / "ws"
    with pytest.raises(ImportFailed, match="damaged.mp4"):
        import_song(source, ws)
    assert not ws.exists() or not list(ws.iterdir())


def test_a_video_longer_than_allowed_is_refused(tmp_path):
    source = video(tmp_path / "long.mp4", *tone_of(440), "-c:a", "aac")
    with pytest.raises(ImportFailed, match="longer than"):
        import_song(source, tmp_path / "ws", longest=2)
