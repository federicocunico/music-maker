"""MuScriptor from the authors' Google Drive, for those without access on Hugging Face."""

import errno
import hashlib
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from music_maker.models import registry

CONFIG, WEIGHTS = b'{"size": "large"}', b"weights" * 100


@pytest.fixture
def drive(tmp_path, monkeypatch):
    """A Google Drive that serves the zip written in ``drive.entries``."""
    monkeypatch.setenv("MUSIC_MAKER_MODELS", str(tmp_path / "models"))
    files = {"config.json": CONFIG, "model.safetensors": WEIGHTS}
    monkeypatch.setattr(
        registry, "MUSCRIPTOR_FILES", {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}
    )
    monkeypatch.setattr(registry, "_in_hub_cache", lambda: False)
    monkeypatch.setattr(registry, "_hub_access", lambda: (False, "access not granted"))
    state = SimpleNamespace(
        entries={"muscriptor/config.json": CONFIG, "muscriptor/model.safetensors": WEIGHTS}, asked=[]
    )

    def download(id, output, use_cookies, resume):
        state.asked.append((id, use_cookies, resume))
        with zipfile.ZipFile(output, "w") as z:
            for name, data in state.entries.items():
                z.writestr(name, data)
        return output

    monkeypatch.setitem(sys.modules, "gdown", SimpleNamespace(download=download))
    return state


def test_without_access_on_hugging_face_it_comes_from_google_drive(drive):
    assert registry.muscriptor_access()[0] is True
    weights = registry.muscriptor_weights()
    assert weights.read_bytes() == WEIGHTS and (weights.parent / "config.json").read_bytes() == CONFIG
    # Anonymous, without browser cookies, and going on from what is there.
    assert drive.asked == [(registry.MUSCRIPTOR_DRIVE_ID, False, True)]
    assert registry.muscriptor_cached() and registry.muscriptor_access() == (True, "downloaded")
    registry.muscriptor_weights()
    assert len(drive.asked) == 1  # once only
    assert sorted(p.name for p in registry.models_dir().iterdir()) == ["muscriptor-large"]


def test_a_different_file_is_refused_and_nothing_is_kept(drive):
    drive.entries["muscriptor/model.safetensors"] = b"something else"
    with pytest.raises(registry.ModelRefused, match="different model.safetensors"):
        registry.muscriptor_weights()
    assert not registry.muscriptor_cached() and left() == ["download", "download/lock"]


def left():
    folder = registry.models_dir()
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


def test_what_was_interrupted_is_there_for_the_next_time(drive, monkeypatch):
    whole = sys.modules["gdown"]

    def interrupted(output, **options):
        with open(f"{output}12345678.gdown.part", "wb") as f:
            f.write(b"half")
        raise ConnectionError("no network")

    monkeypatch.setitem(sys.modules, "gdown", SimpleNamespace(download=interrupted))
    with pytest.raises(registry.ModelRefused, match="goes on from there"):
        registry.muscriptor_weights()
    assert "download/muscriptor.zip12345678.gdown.part" in left()
    # Closed while unpacking: what is there is not taken for whole.
    (registry.models_dir() / "download/files").mkdir()
    (registry.models_dir() / "download/files/model.safetensors").write_bytes(b"half")
    monkeypatch.setitem(sys.modules, "gdown", whole)
    assert registry.muscriptor_weights().read_bytes() == WEIGHTS
    assert "download" not in left()


@pytest.mark.parametrize("inside", [False, True])
def test_a_damaged_zip_is_not_kept(drive, monkeypatch, inside):
    def damaged(output, **options):
        if not inside:
            return Path(output).write_bytes(b"not a zip")
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("config.json", bytes(range(256)) * 40)
        data = bytearray(Path(output).read_bytes())
        data[60:90] = b"\xff" * 30
        Path(output).write_bytes(data)

    monkeypatch.setitem(sys.modules, "gdown", SimpleNamespace(download=damaged))
    with pytest.raises(registry.ModelRefused, match="damaged"):
        registry.muscriptor_weights()
    assert left() == ["download", "download/lock"]


def test_a_full_disk_is_not_taken_for_a_broken_connection(drive, monkeypatch):
    def full(**options):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setitem(sys.modules, "gdown", SimpleNamespace(download=full))
    with pytest.raises(registry.ModelRefused, match="disk is full"):
        registry.muscriptor_weights()


def test_two_runs_that_need_it_download_it_once(drive):
    with ThreadPoolExecutor(2) as both:
        found = [both.submit(registry.download_muscriptor) for _ in range(2)]
        assert [f.result().read_bytes() for f in found] == [WEIGHTS, WEIGHTS]
    assert len(drive.asked) == 1


def test_a_zip_without_the_config_is_refused(drive):
    del drive.entries["muscriptor/config.json"]
    with pytest.raises(registry.ModelRefused, match="no config.json"):
        registry.muscriptor_weights()
    assert not registry.muscriptor_cached()


def test_other_files_in_the_zip_are_never_written(drive, tmp_path):
    drive.entries |= {"../outside.py": b"x", "muscriptor/run.bat": b"x", "/abs.txt": b"x"}
    registry.muscriptor_weights()
    assert not (tmp_path / "outside.py").exists()
    written = sorted(
        p.relative_to(registry.models_dir()).as_posix() for p in registry.models_dir().rglob("*")
    )
    assert written == [
        "muscriptor-large",
        "muscriptor-large/config.json",
        "muscriptor-large/model.safetensors",
    ]


def test_a_failed_download_says_so(drive, monkeypatch):
    def fail(**kwargs):
        raise ConnectionError("no network")

    monkeypatch.setitem(sys.modules, "gdown", SimpleNamespace(download=fail))
    with pytest.raises(registry.ModelRefused, match="could not be downloaded from Google Drive"):
        registry.muscriptor_weights()


def test_hugging_face_comes_first_and_leaving_it_out_is_respected(drive, monkeypatch):
    monkeypatch.setattr(registry, "_hub_access", lambda: (True, "access granted, not downloaded yet"))
    assert registry.muscriptor_access() == (True, "access granted, not downloaded yet")
    monkeypatch.setattr(registry, "_hub_access", lambda: (False, "access not granted"))
    registry.models_dir().mkdir(parents=True)
    (registry.models_dir() / registry.MAIN_MODEL_SKIPPED).touch()
    assert registry.muscriptor_access() == (False, "left out at the first start")


def test_without_a_connection_it_is_not_promised(drive, monkeypatch):
    monkeypatch.setattr(registry, "_hub_access", lambda: (None, "could not check access (ConnectError)"))
    assert registry.muscriptor_access()[0] is False
