import pytest

from music_maker import doctor
from music_maker.models import registry


@pytest.fixture(autouse=True)
def healthy(monkeypatch, tmp_path):
    exporter = tmp_path / "exporter"
    (exporter / "node_modules" / "@coderline" / "alphatab").mkdir(parents=True)
    monkeypatch.setattr(doctor, "EXPORTER", exporter)
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: tool)
    monkeypatch.setattr(doctor, "node_version", lambda: 22)
    monkeypatch.setattr(doctor, "gpu", lambda: ("Test GPU", 24))
    monkeypatch.setattr(doctor, "free_gb", lambda path: 100)
    monkeypatch.setattr(registry, "muscriptor_cached", lambda: False)
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "downloaded"))


def states():
    return {c.name: c.state for c in doctor.run_checks()}


def test_healthy_computer():
    assert set(states().values()) == {"ok"}


def test_missing_ffmpeg_fails_with_a_fix(monkeypatch):
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: None if tool == "ffmpeg" else tool)
    check = doctor.check_ffmpeg()
    assert check.state == "problem" and "ffmpeg" in check.detail and "install" in check.fix


@pytest.mark.parametrize("version", [None, 16])
def test_missing_or_old_node(monkeypatch, version):
    monkeypatch.setattr(doctor, "node_version", lambda: version)
    assert doctor.check_node().state == "problem" and "nodejs.org" in doctor.check_node().fix


def test_exporter_not_installed(monkeypatch, tmp_path):
    monkeypatch.setattr(doctor, "EXPORTER", tmp_path)
    assert "npm ci" in doctor.check_node().fix


@pytest.mark.parametrize("found", [None, ("Small GPU", 6)])
def test_missing_or_small_gpu_warns(monkeypatch, found):
    monkeypatch.setattr(doctor, "gpu", lambda: found)
    assert states()["GPU"] == "warning"


def test_low_disk_names_the_place(monkeypatch):
    monkeypatch.setattr(doctor, "free_gb", lambda path: 3)
    check = doctor.check_disk()
    assert check.state == "warning" and "Hugging Face cache" in check.detail and "HF_HOME" in check.fix


def test_missing_access_shows_the_page_and_the_fallback(monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "access not granted"))
    check = doctor.check_muscriptor()
    assert check.state == "warning" and "fallback" in check.detail and registry.MUSCRIPTOR_PAGE in check.fix
