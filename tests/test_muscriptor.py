"""How MuScriptor is run. The model itself is not loaded."""

import numpy as np
import pytest

from music_maker.models import muscriptor


@pytest.mark.parametrize("device, flash", [("cuda", False), ("cpu", True)])
def test_the_gpu_calculates_as_on_windows_and_the_cpu_is_not_slowed(monkeypatch, device, flash):
    import torch

    seen = []

    class Model:
        def transcribe(self, wave, instruments):
            seen.append(torch.backends.cuda.flash_sdp_enabled())
            yield from ()

    monkeypatch.setattr(muscriptor, "device", lambda: device)
    transcriber = muscriptor.Transcriber()
    transcriber._model = Model()
    assert transcriber.notes(np.zeros((100, 2), np.float32), 44100, None, lambda f: None) == []
    assert seen == [flash]
    assert torch.backends.cuda.flash_sdp_enabled()  # as it was


@pytest.mark.parametrize("failures, loaded", [(0, True), (1, True), (2, False)])
def test_a_failed_load_is_tried_once_more(monkeypatch, tmp_path, failures, loaded):
    import muscriptor as package

    calls = []

    def load_model(path, device, dtype):
        calls.append(path)
        if len(calls) <= failures:
            raise RuntimeError("Attempted to access the data pointer on an invalid python storage.")
        return "model"

    monkeypatch.setattr(package.TranscriptionModel, "load_model", staticmethod(load_model))
    monkeypatch.setattr(muscriptor, "muscriptor_weights", lambda: tmp_path / "model.safetensors")
    monkeypatch.setattr(muscriptor, "device", lambda: "cpu")
    if loaded:
        assert muscriptor.Transcriber().__enter__()._model == "model"
    else:
        with pytest.raises(RuntimeError, match="invalid python storage"):
            muscriptor.Transcriber().__enter__()
    assert len(calls) == min(failures + 1, 2)
