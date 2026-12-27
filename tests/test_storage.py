"""Files that one process keeps, used by many threads."""

import threading

import pytest

from music_maker.storage import Kept, read_json, write_json


def test_what_cannot_be_written_leaves_the_file_as_it_was_and_nothing_beside_it(tmp_path):
    file = tmp_path / "answers.json"
    write_json(file, {"name": "Lead ♪"})
    for wrong in ("half an emoji \ud83c", object()):
        with pytest.raises((UnicodeEncodeError, TypeError)):
            write_json(file, {"name": wrong})
    assert read_json(file) == {"name": "Lead ♪"} and list(tmp_path.iterdir()) == [file]


def test_a_kept_file_survives_many_threads(tmp_path):
    kept, failed = Kept(tmp_path / "count.json", {"n": 0}), []

    def count():
        try:
            for _ in range(40):
                with kept.changing() as data:
                    data["n"] += 1
        except OSError as e:
            failed.append(e)

    threads = [threading.Thread(target=count) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not failed and kept.data["n"] == read_json(kept.path)["n"] == 200
    assert Kept(kept.path, {}).data == {"n": 200}
