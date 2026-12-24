"""Downloads reported from the progress bars of the libraries that make them."""

import pytest
from tqdm import tqdm

from music_maker import downloads


@pytest.fixture
def heard():
    reports = []
    undo = downloads.follow(reports.append)
    yield reports
    undo()


def test_bars_counting_bytes_are_reported_under_the_name_given(heard):
    with downloads.downloading("MuScriptor large"):
        bar = tqdm(total=2000, unit="B", disable=True)  # turned off by the library: still counted
        bar.update(500)
        tqdm(range(3), unit="it").update(1)  # not a download
        bar.update(1500)  # the end is always reported
        downloads.checking()
    assert heard == [
        {"name": "MuScriptor large", "done": 500, "total": 2000, "checking": False},
        {"name": "MuScriptor large", "done": 2000, "total": 2000, "checking": False},
        {"name": "MuScriptor large", "done": 0, "total": None, "checking": True},
        None,
    ]


def test_a_model_that_is_already_here_is_not_told_as_downloaded(heard):
    """The queue leaves the time of a step that downloaded something out of what it learns."""
    with downloads.downloading("MuScriptor large"):
        pass
    assert heard == []


def test_bars_outside_a_download_are_ignored_and_the_outer_name_wins(heard):
    tqdm(total=10, unit="B").update(10)
    with downloads.downloading("MuScriptor large"), downloads.downloading("model.safetensors"):
        tqdm(total=10, unit="B").update(10)
    assert heard == [{"name": "MuScriptor large", "done": 10, "total": 10, "checking": False}, None]


def test_undo_gives_tqdm_back():
    original = tqdm.update
    downloads.follow(lambda report: None)()
    assert tqdm.update is original
