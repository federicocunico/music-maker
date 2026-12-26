"""Where the models run, on computers of each kind, and how much of a Mac they may take."""

import os
from types import SimpleNamespace

import numpy as np
import pytest

from music_maker.models import registry, separator


@pytest.fixture
def computer(monkeypatch):
    """Sets which graphics PyTorch finds."""
    import torch

    for name in ("MUSIC_MAKER_DEVICE", *registry.MAC_LIMITS):
        monkeypatch.setenv(name, "")  # so that what the code sets is undone
        monkeypatch.delenv(name)

    def found(cuda=False, mps=False):
        monkeypatch.setattr(torch.cuda, "is_available", lambda: cuda)
        monkeypatch.setattr(torch.backends.mps, "is_available", lambda: mps)

    return found


@pytest.mark.parametrize(
    "cuda, mps, large, light",
    [(True, False, "cuda", "cuda"), (False, True, "mps", "cpu"), (False, False, "cpu", "cpu")],
)
def test_each_computer_uses_what_it_has(computer, monkeypatch, cuda, mps, large, light):
    computer(cuda, mps)
    assert (registry.device(), registry.light_device()) == (large, light)
    monkeypatch.setenv("MUSIC_MAKER_DEVICE", "cpu")
    assert (registry.device(), registry.light_device()) == ("cpu", "cpu")
    assert registry.lent_memory() is None


def test_a_mac_keeps_some_memory_for_itself_unless_told_otherwise(computer, monkeypatch):
    computer(cuda=True)
    registry.device()
    assert not registry.MAC_LIMITS.keys() & os.environ.keys()
    computer(mps=True)
    registry.device()
    assert {name: os.environ[name] for name in registry.MAC_LIMITS} == registry.MAC_LIMITS
    high, low = registry.MAC_LIMITS
    monkeypatch.setenv(high, "0.5")
    monkeypatch.delenv(low)
    registry.device()
    assert os.environ[high] == "0.5" and low not in os.environ  # PyTorch wants the two to agree


def test_the_memory_of_a_mac_is_given_back_after_a_model(computer, monkeypatch):
    import torch

    computer(mps=True)
    given = []
    monkeypatch.setattr(torch.mps, "empty_cache", lambda: given.append(True))
    registry.free_gpu()
    assert given == [True]


@pytest.mark.parametrize(
    "system, known, again", [("darwin", False, True), ("darwin", True, False), ("linux", False, False)]
)
def test_a_mac_takes_back_at_once_what_is_let_go(monkeypatch, system, known, again):
    from music_maker import config

    monkeypatch.setenv("MallocLargeCache", "0")
    if not known:
        monkeypatch.delenv("MallocLargeCache")
    started = []
    monkeypatch.setattr(config.sys, "platform", system)
    monkeypatch.setattr(config.sys, "orig_argv", ["python", "-m", "music_maker.cli", "run", "a song.mp3"])
    monkeypatch.setattr(config.os, "execv", lambda program, arguments: started.append((program, arguments)))
    config.keep_no_memory()
    expected = (config.sys.executable, [config.sys.executable, "-m", "music_maker.cli", "run", "a song.mp3"])
    assert started == ([expected] if again else [])
    assert os.environ.get("MallocLargeCache") == ("0" if system == "darwin" else None)


class FakeSeparator:
    """As the library: it chooses its device by itself."""

    made: list = []
    failure: BaseException | None = None

    def __init__(self, **options):
        self.torch_device, self.torch_device_mps = "graphics", "graphics"
        self.half = options["use_native_fp16"]
        FakeSeparator.made.append(self)

    def load_model(self, filename):
        if self.failure:
            try:
                raise self.failure
            except Exception:
                raise SystemExit(1)  # noqa: B904

    def separate_numpy(self, audio, rate):
        return {"Bass": audio}


@pytest.fixture
def library(monkeypatch):
    import audio_separator.separator as package

    monkeypatch.setattr(FakeSeparator, "made", [])
    monkeypatch.setattr(package, "Separator", FakeSeparator)
    monkeypatch.setattr(separator, "ensure", lambda weights: None)
    return FakeSeparator


@pytest.mark.parametrize("found, used", [("cuda", "graphics"), ("mps", "graphics"), ("cpu", "cpu")])
def test_separation_stays_off_the_graphics_when_they_are_refused(library, monkeypatch, found, used):
    monkeypatch.setattr(separator, "device", lambda: found)
    assert list(separator.separate(np.zeros((10, 2)), 44100, SimpleNamespace(filename="a"))) == ["bass"]
    assert str(library.made[0].torch_device) == used
    assert (library.made[0].torch_device_mps is None) == (used == "cpu")
    assert library.made[0].half == (found == "mps")  # NVIDIA and the processor go on as before


def test_a_whole_song_is_not_kept_on_the_graphics_of_a_mac(library, monkeypatch):
    from audio_separator.separator.uvr_lib_v5 import device_utils

    monkeypatch.setenv(device_utils.MPS_BUFFER_BUDGET_ENV, "")
    monkeypatch.delenv(device_utils.MPS_BUFFER_BUDGET_ENV)
    monkeypatch.setattr(separator, "device", lambda: "mps")
    separator.separate(np.zeros((10, 2)), 44100, SimpleNamespace(filename="a"))
    four_minutes = 2 * 6 * 2 * 4 * 240 * 44100  # sums and weights of six stereo stems
    assert device_utils.mps_accumulation_budget_bytes() < four_minutes / 100


def test_a_separation_model_that_does_not_load_says_why(library, monkeypatch):
    monkeypatch.setattr(library, "failure", RuntimeError("MPS backend out of memory"))
    with pytest.raises(RuntimeError, match="MPS backend out of memory"):
        separator.separate(np.zeros((10, 2)), 44100, SimpleNamespace(filename="a"))
