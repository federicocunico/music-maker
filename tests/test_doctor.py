from types import SimpleNamespace

import pytest

from music_maker import config, doctor
from music_maker.models import registry


@pytest.fixture(autouse=True)
def healthy(monkeypatch, tmp_path):
    exporter = tmp_path / "exporter"
    (exporter / "node_modules" / "@coderline" / "alphatab").mkdir(parents=True)
    monkeypatch.setattr(doctor, "EXPORTER", exporter)
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: tool)
    monkeypatch.setattr(doctor, "node_version", lambda: 22)
    monkeypatch.setattr(doctor, "gpu", lambda: ("Test GPU", 24))
    monkeypatch.setattr(doctor, "gpu_works", lambda: None)
    monkeypatch.setattr(doctor, "mac_gpu", lambda: None)
    monkeypatch.setattr(doctor, "nvidia_card", lambda: ("Test GPU", "610.88"))
    monkeypatch.setattr(doctor, "memory_gb", lambda: 32)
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


def test_without_the_main_model_the_fallback_is_named(monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "could not check access"))
    check = doctor.check_muscriptor()
    assert check.state == "warning" and "fallback" in check.detail and "Google Drive" in check.fix


@pytest.mark.parametrize(
    "outside, expected",
    [
        ("workspace", "workspace/tune/exports"),
        ("/home/me/songs", "/home/me/songs/tune/exports"),
        (r"D:\Songs", r"D:\Songs\tune\exports"),
        ("D:/Songs", r"D:\Songs\tune\exports"),
    ],
)
def test_a_container_names_folders_as_the_computer_does(monkeypatch, tmp_path, outside, expected):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(tmp_path))
    here = tmp_path / "tune" / "exports"
    monkeypatch.delenv("MUSIC_MAKER_SHOWN_WORKSPACE", raising=False)
    assert config.shown(here) == str(here)
    monkeypatch.setenv("MUSIC_MAKER_SHOWN_WORKSPACE", outside)
    assert config.shown(here) == expected
    assert config.shown(tmp_path.parent) == str(tmp_path.parent)  # not a song: left as it is


def test_fixes_fit_the_container(monkeypatch):
    monkeypatch.setattr(doctor, "gpu", lambda: None)
    monkeypatch.setattr(doctor, "nvidia_card", lambda: None)
    monkeypatch.setattr(doctor, "free_gb", lambda path: 1)
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "not signed in"))
    monkeypatch.delenv("MUSIC_MAKER_SHOWN_WORKSPACE", raising=False)
    native = " ".join(c.fix for c in doctor.run_checks())
    assert "MUSIC_MAKER_MODELS" in native and "docker" not in native
    monkeypatch.setenv("MUSIC_MAKER_SHOWN_WORKSPACE", "workspace")
    inside = " ".join(c.fix for c in doctor.run_checks())
    assert "MM_MODELS" in inside and "GPU=1" in inside
    assert "uv run" not in inside


@pytest.mark.parametrize(
    "driver, cuda, words, fix",
    [
        ("610.88", None, "made for the CPU only", "uv sync"),
        ("470.10", "12.8", "470.10 is too old", f"{doctor.MIN_DRIVER} or newer"),
        ("610.88", "12.8", "cannot reach it", "restart"),
    ],
)
def test_a_card_that_pytorch_cannot_use_is_reported(monkeypatch, driver, cuda, words, fix):
    import torch

    monkeypatch.setattr(doctor, "gpu", lambda: None)
    monkeypatch.setattr(doctor, "nvidia_card", lambda: ("GeForce", driver))
    monkeypatch.setattr(torch.version, "cuda", cuda)
    check = doctor.check_gpu()
    assert check.state == "warning" and "GeForce" in check.detail and words in check.detail
    assert "CPU will be used" in check.detail and fix in check.fix


@pytest.mark.parametrize("gb, state", [(7.99, "ok"), (6.0, "warning")])
def test_a_card_of_8_gb_is_enough(monkeypatch, gb, state):
    monkeypatch.setattr(doctor, "gpu", lambda: ("NVIDIA Small", gb))
    monkeypatch.setattr(doctor, "gpu_works", lambda: None)
    assert doctor.check_gpu().state == state


def test_a_card_that_fails_when_used_is_a_problem(monkeypatch):
    monkeypatch.setattr(doctor, "gpu_works", lambda: "no kernel image is available")
    check = doctor.check_gpu()
    assert check.state == "problem" and "no kernel image" in check.detail and "GPU=0" in check.fix


@pytest.mark.parametrize("found, device", [(("Test GPU", 24), "cuda"), (None, "cpu")])
def test_too_little_memory_names_the_setting(monkeypatch, found, device):
    needed = doctor.MIN_MEMORY_GB[device]
    monkeypatch.setattr(doctor, "gpu", lambda: found)
    monkeypatch.setattr(doctor, "memory_gb", lambda: needed)
    assert doctor.check_memory().state == "ok"
    monkeypatch.setattr(doctor, "memory_gb", lambda: needed - 2)
    monkeypatch.setattr(doctor, "in_wsl", lambda: True)
    check = doctor.check_memory()
    assert check.state == "warning" and f"limited to {needed - 2} GB" in check.detail
    assert (
        f"needs {needed}" in check.detail
        and ".wslconfig" in check.fix
        and "stops all containers" in check.fix
    )
    monkeypatch.setattr(doctor, "in_wsl", lambda: False)
    assert ".wslconfig" not in doctor.check_memory().fix


@pytest.mark.parametrize(
    "system, words", [("win32", "winget"), ("darwin", "brew install"), ("linux", "apt install")]
)
def test_without_ffmpeg_the_setup_is_named_first(monkeypatch, system, words):
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: None)
    monkeypatch.setattr(doctor.sys, "platform", system)
    check = doctor.check_ffmpeg()
    assert check.state == "problem" and "ffmpeg and ffprobe not found" in check.detail
    assert check.fix.index("make setup") < check.fix.index(words)


def test_doctor_says_which_ffmpeg_is_used(monkeypatch, tmp_path):
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: str(tmp_path / tool))
    assert str(tmp_path) in doctor.check_ffmpeg().detail
    monkeypatch.setattr(doctor.ffmpeg, "FOLDER", tmp_path)
    monkeypatch.setattr(doctor.ffmpeg, "release", lambda: doctor.ffmpeg.RELEASES["linux", "x86_64"])
    assert "the project's own" in doctor.check_ffmpeg().detail


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(doctor.sys, "platform", "darwin")
    monkeypatch.setattr(doctor, "gpu", lambda: None)
    monkeypatch.setattr(doctor, "nvidia_card", lambda: None)
    monkeypatch.setattr(doctor, "mac_gpu", lambda: ("Apple M2", 5.33))
    monkeypatch.delenv("MUSIC_MAKER_SHOWN_WORKSPACE", raising=False)


def test_a_mac_with_8_gb_is_enough(mac, monkeypatch):
    monkeypatch.setattr(doctor, "memory_gb", lambda: 8.0)
    assert set(states().values()) == {"ok"}
    assert "Apple M2" in doctor.check_gpu().detail and "5.3 GB" in doctor.check_gpu().detail


def test_what_is_wrong_on_a_mac_is_said_for_a_mac(mac, monkeypatch):
    monkeypatch.setattr(doctor, "mac_gpu", lambda: None)
    monkeypatch.setattr(doctor, "memory_gb", lambda: 8.0)
    monkeypatch.setattr(doctor, "free_gb", lambda path: 1)
    monkeypatch.setattr(doctor.shutil, "which", lambda tool: None)
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "not signed in"))
    checks = doctor.run_checks()
    said = " ".join(f"{c.detail} {c.fix}" for c in checks)
    assert [c.state for c in checks].count("ok") == 1  # Node, which is only looked for by version
    assert "graphics of this Mac are not used" in said and "brew install ffmpeg" in said
    for foreign in ("NVIDIA", "driver", "winget", "apt ", "WSL"):
        assert foreign not in said


@pytest.mark.parametrize("container", [True, False])
def test_the_chip_of_a_mac_is_named_only_outside_a_container(monkeypatch, container):
    monkeypatch.undo()
    monkeypatch.setattr(doctor, "in_container", lambda: container)
    monkeypatch.setattr(registry, "device", lambda: "mps")
    monkeypatch.setattr(registry, "lent_memory", lambda: 5 << 30)
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="Apple M2\n"))
    assert doctor.mac_gpu() == (None if container else ("Apple M2", 5.0))
