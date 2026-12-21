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
