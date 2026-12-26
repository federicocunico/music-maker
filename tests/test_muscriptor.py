"""How MuScriptor is run. The model itself is not loaded."""

import json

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
    monkeypatch.setattr(muscriptor, "device", lambda: "cuda")
    weights = muscriptor.Transcriber().__enter__()._model["weights"]
    assert weights.device == torch.device("cpu") and weights.tolist() == [0, 1, 2]


def test_the_library_still_reads_its_file_where_it_is_replaced():
    """An update that reads it some other way would need the 11 GB again, without a word."""
    from muscriptor import TranscriptionModel

    assert "load_file" in TranscriptionModel.load_model.__func__.__code__.co_names


# --- on a Mac ------------------------------------------------------------------


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    """A model of the same kind that weighs nothing, with random numbers, under the names of old files."""
    import torch
    from muscriptor import transcription_model as library
    from safetensors.torch import save_file

    size = {"dim": 64, "num_heads": 4, "num_layers": 2, "card": 1395}
    folder = tmp_path_factory.mktemp("tiny")
    torch.manual_seed(0)
    made = library._build_model(torch.device("cpu"), library._ModelConfig(**size)).state_dict()
    old = {k.replace("emb.", "emb.0.", 1) if k.startswith("emb.") else k: v for k, v in made.items()}
    save_file({k: torch.randn_like(v).contiguous() for k, v in old.items()}, folder / "model.safetensors")
    (folder / "config.json").write_text(json.dumps(size))
    return folder / "model.safetensors"


def everything(model) -> dict:
    return dict(model._model.state_dict()) | dict(model._model.named_buffers())


def test_a_mac_gets_the_model_the_library_would_make(tiny, monkeypatch):
    import torch
    from muscriptor import TranscriptionModel, transcription_model

    monkeypatch.setattr(transcription_model, "load_file", muscriptor.file_in_memory)
    whole, half = (
        everything(TranscriptionModel.load_model(str(tiny), device="cpu", dtype=bits))
        for bits in ("float32", "float16")
    )
    ours = everything(muscriptor.load_on_a_mac(tiny, "cpu"))
    assert ours.keys() == half.keys()
    for name, tensor in ours.items():
        theirs = (whole if name.startswith("condition_provider.") else half)[name]
        assert tensor.dtype == half[name].dtype and torch.equal(tensor, theirs), name
    assert {t.dtype for t in ours.values()} == {torch.float16, torch.float32}


@pytest.mark.parametrize("wrong", ["missing", "unknown"])
def test_a_file_for_another_network_is_refused_on_a_mac(tiny, tmp_path, wrong):
    import torch
    from safetensors.torch import load_file, save_file

    tensors = load_file(tiny)
    if wrong == "missing":
        tensors.pop(next(name for name in tensors if name.startswith("transformer")))
    else:
        tensors["another"] = torch.zeros(1)
    save_file(tensors, tmp_path / "model.safetensors")
    (tmp_path / "config.json").write_text((tiny.parent / "config.json").read_text())
    with pytest.raises(RuntimeError, match="Missing key|Unexpected key"):
        muscriptor.load_on_a_mac(tmp_path / "model.safetensors", "cpu")


def test_the_model_runs_on_the_graphics_of_a_mac(tiny, monkeypatch):
    import torch

    if not torch.backends.mps.is_available():
        pytest.skip("only on a Mac with Apple silicon")
    monkeypatch.setattr(muscriptor, "muscriptor_weights", lambda: tiny)
    monkeypatch.setattr(muscriptor, "device", lambda: "mps")
    done = []
    with muscriptor.Transcriber() as model:
        assert {t.device.type for t in everything(model._model).values()} == {"mps"}
        noise = np.random.default_rng(0).normal(0, 0.1, (16000, 2)).astype(np.float32)
        model.notes(noise, 16000, ["electric_bass"], done.append)
    assert done[-1] == 1


@pytest.mark.parametrize("engine, used", [("muscriptor", "large"), ("muscriptor-medium", "medium")])
def test_the_size_that_was_asked_for_is_loaded(monkeypatch, tmp_path, engine, used):
    import muscriptor as package

    monkeypatch.setattr(muscriptor, "muscriptor_weights", lambda: tmp_path / "large")
    monkeypatch.setattr(muscriptor, "medium_weights", lambda: tmp_path / "medium")
    monkeypatch.setattr(muscriptor, "device", lambda: "cpu")
    monkeypatch.setattr(
        package.TranscriptionModel, "load_model", staticmethod(lambda path, device, dtype: path)
    )
    assert muscriptor.Transcriber(engine).__enter__()._model == str(tmp_path / used)
