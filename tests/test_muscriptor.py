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


def test_the_file_is_read_beside_the_card_not_onto_it(tmp_path, monkeypatch):
    # On the card, the file and the model would take 11 GB for a moment, and half is enough.
    import muscriptor as package
    import torch
    from muscriptor import transcription_model
    from safetensors.torch import save_file

    save_file({"weights": torch.arange(3.0)}, tmp_path / "model.safetensors")

    def load_model(path, device, dtype):
        # "meta" is a device that holds nothing: reading onto it would lose the numbers.
        return transcription_model.load_file(path, device="meta")

    monkeypatch.setattr(transcription_model, "load_file", None)
    monkeypatch.setattr(package.TranscriptionModel, "load_model", staticmethod(load_model))
    monkeypatch.setattr(muscriptor, "muscriptor_weights", lambda: tmp_path / "model.safetensors")
    weights = muscriptor.Transcriber().__enter__()._model["weights"]
    assert weights.device == torch.device("cpu") and weights.tolist() == [0, 1, 2]


def test_the_library_still_reads_its_file_where_it_is_replaced():
    """An update that reads it some other way would need the 11 GB again, without a word."""
    from muscriptor import TranscriptionModel

    assert "load_file" in TranscriptionModel.load_model.__func__.__code__.co_names
