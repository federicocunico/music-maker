"""The model that suits a computer: the most accurate that fits."""

import pytest

from music_maker.settings import LARGE, LIGHTER, SIMPLE
from music_maker.suggest import suggest


@pytest.mark.parametrize(
    "device, memory, lent, model",
    [
        ("cuda", 32, 24, LARGE),
        ("cuda", 15.9, 6.0, LARGE),
        ("cuda", 15.9, 4.0, LIGHTER),
        ("cuda", 15.9, 2.0, SIMPLE),
        ("cuda", 4.0, 24, SIMPLE),
        ("mps", 8.0, 5.33, LARGE),
        ("mps", 8.0, 4.0, LIGHTER),
        ("mps", 16.0, 10.7, LARGE),
        ("cpu", 15.8, None, LARGE),
        ("cpu", 7.8, None, LIGHTER),
        ("cpu", 3.8, None, SIMPLE),
    ],
)
def test_the_most_accurate_model_that_fits_is_suggested(device, memory, lent, model):
    assert suggest(device, memory, lent).model == model


@pytest.mark.parametrize(
    "device, memory, lent", [("cpu", None, None), ("cuda", 32, None), ("mps", None, 5.3)]
)
def test_nothing_is_suggested_for_a_memory_that_is_not_known(device, memory, lent):
    assert suggest(device, memory, lent) is None


def test_the_reason_names_what_is_there_and_what_is_missing():
    fits = suggest("mps", 8.0, 5.33).why
    assert "MuScriptor large is suggested" in fits and "8 GB" in fits and "5.3" in fits
    short = suggest("cuda", 16, 4.0).why
    assert "MuScriptor medium is suggested" in short
    assert "MuScriptor large needs 6 GB of graphics memory, and there are 4.0" in short
    assert "only guitar, bass, piano and drums" in suggest("cpu", 3.8, None).why
