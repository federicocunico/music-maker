"""MuScriptor from the authors' Google Drive, for those without access on Hugging Face."""

import hashlib
import sys
import zipfile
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

    def download(id, output, use_cookies):
        state.asked.append((id, use_cookies))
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
    assert drive.asked == [(registry.MUSCRIPTOR_DRIVE_ID, False)]  # anonymous, no browser cookies
    assert registry.muscriptor_cached() and registry.muscriptor_access() == (True, "downloaded")
    registry.muscriptor_weights()
    assert len(drive.asked) == 1  # once only
    assert sorted(p.name for p in registry.models_dir().iterdir()) == ["muscriptor-large"]


def test_a_different_file_is_refused_and_nothing_is_kept(drive):
    drive.entries["muscriptor/model.safetensors"] = b"something else"
    with pytest.raises(registry.ModelRefused, match="different model.safetensors"):
        registry.muscriptor_weights()
    assert not registry.muscriptor_cached() and list(registry.models_dir().iterdir()) == []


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
