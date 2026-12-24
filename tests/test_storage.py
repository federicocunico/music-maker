"""Files that one process keeps, used by many threads."""

import threading

from music_maker.storage import Kept, read_json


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
