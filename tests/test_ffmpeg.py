"""The ffmpeg that comes with the project: downloaded from a server on this computer."""

import functools
import http.server
import os
import re
import shutil
import threading
import zipfile

import pytest

from music_maker import ffmpeg
from music_maker.config import REPO
from music_maker.storage import sha256_file


@pytest.fixture
def served(tmp_path):
    """A folder and its address; ``asked`` lists what was downloaded."""
    folder, asked = tmp_path / "served", []
    folder.mkdir()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            asked.append(self.path)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield folder, f"http://127.0.0.1:{server.server_port}", asked
    server.shutdown()


@pytest.fixture
def released(served, tmp_path, monkeypatch):
    """A release of two zips, with files nobody asked for."""
    folder, address, _ = served
    files = {}
    for name in ffmpeg.names():
        with zipfile.ZipFile(folder / f"{name}.zip", "w") as z:
            z.writestr(f"build/bin/{name}", f"program {name}")
            z.writestr("build/bin/ffplay", "not wanted")
            z.writestr("../outside", "not wanted")
        files[f"{address}/{name}.zip"] = sha256_file(folder / f"{name}.zip")
    monkeypatch.setattr(ffmpeg, "FOLDER", tmp_path / "tools" / "ffmpeg")
    monkeypatch.setenv("PATH", os.environ["PATH"])  # put back afterwards
    made = ffmpeg.Release("9.9", 1, files)
    monkeypatch.setattr(ffmpeg, "release", lambda: made)
    return made


def test_the_release_is_downloaded_once_and_found_first(released, served, tmp_path):
    told, before = [], shutil.which("ffmpeg")
    folder = ffmpeg.fetch(told.append)
    assert sorted(p.name for p in folder.iterdir()) == sorted([*ffmpeg.names(), ffmpeg.MARK])
    assert not (tmp_path / "outside").exists() and [p.name for p in folder.parent.iterdir()] == ["ffmpeg"]
    assert "9.9" in told[0] and len(served[2]) == 2
    assert shutil.which("ffmpeg") == str(folder / ffmpeg.names()[0]) != before
    ffmpeg.fetch(told.append)
    ffmpeg.use()
    assert len(told) == 1 and len(served[2]) == 2
    assert os.environ["PATH"].split(os.pathsep).count(str(folder)) == 1


def test_another_release_takes_the_place_of_the_old_one(released, monkeypatch):
    ffmpeg.fetch()
    newer = ffmpeg.Release("10", 1, released.files)
    monkeypatch.setattr(ffmpeg, "release", lambda: newer)
    ffmpeg.fetch()
    assert (ffmpeg.FOLDER / ffmpeg.MARK).read_text(encoding="utf-8").startswith("10\n")


@pytest.mark.parametrize("what", ["other content", "not there", "not a zip"])
def test_what_is_not_expected_is_never_used(released, served, monkeypatch, what):
    folder, address, _ = served
    first = folder / f"{ffmpeg.names()[0]}.zip"
    files = dict(released.files)
    if what == "other content":
        first.write_bytes(first.read_bytes() + b"more")
    elif what == "not there":
        first.unlink()
    else:
        first.write_bytes(b"a page that says sorry")
        files[f"{address}/{first.name}"] = sha256_file(first)
    monkeypatch.setattr(ffmpeg, "release", lambda: ffmpeg.Release("9.9", 1, files))
    before = shutil.which("ffmpeg")
    with pytest.raises(ffmpeg.NotFetched):
        ffmpeg.fetch()
    assert not list(ffmpeg.FOLDER.parent.iterdir()) and shutil.which("ffmpeg") == before


def test_half_a_release_is_not_used(released):
    ffmpeg.fetch()
    (ffmpeg.FOLDER / ffmpeg.MARK).unlink()
    assert not ffmpeg.complete()


@pytest.mark.skipif(os.name == "nt", reason="the stand-in is a shell script")
def test_the_download_of_a_link_uses_it_too(tmp_path, monkeypatch):
    from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor

    folder = tmp_path / "ffmpeg"
    folder.mkdir()
    for name in ffmpeg.PROGRAMS:
        (folder / name).write_text(f"#!/bin/sh\necho {name} version 7.7-ours\n")
        (folder / name).chmod(0o755)
    monkeypatch.setattr(ffmpeg, "FOLDER", folder)
    monkeypatch.setattr(ffmpeg, "complete", lambda: True)
    monkeypatch.setenv("PATH", os.environ["PATH"])
    ffmpeg.use()
    found = FFmpegPostProcessor()
    assert found.basename == "ffmpeg" and found.get_versions()["ffmpeg"] == "7.7-ours"


def test_nothing_changes_without_the_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(ffmpeg, "FOLDER", tmp_path / "nothing")
    before = os.environ["PATH"]
    ffmpeg.use()
    assert os.environ["PATH"] == before


def test_a_computer_without_a_release_says_so(monkeypatch):
    monkeypatch.setattr(ffmpeg, "release", lambda: None)
    with pytest.raises(ffmpeg.NotFetched, match="no fixed release"):
        ffmpeg.fetch()


def test_windows_uses_the_release_of_the_installed_program():
    launcher = (REPO / "packaging" / "launch.ps1").read_text(encoding="utf-8")
    address = re.search(r"\$FfmpegUrl = '(.+)'", launcher)[1]
    checksum = re.search(r"\$FfmpegSha256 = '(.+)'", launcher)[1]
    assert ffmpeg.RELEASES["win32", "AMD64"].files == {address: checksum}
