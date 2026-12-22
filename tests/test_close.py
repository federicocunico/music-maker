"""Ctrl+C closes the studio while a link is still downloading."""

import http.client
import json
import signal
import socket
import subprocess
import sys
import textwrap
import time

import pytest

# The real studio and import_link; only the download itself is made up, and it never ends.
STUDIO = textwrap.dedent(
    """
    import sys, time
    from pathlib import Path

    from music_maker import youtube
    from music_maker.studio import serve

    def download(url, folder, progress):
        (folder / "audio.m4a.part").write_bytes(b"half")
        for _ in range(600):
            progress(0.5)
            time.sleep(0.1)
        raise AssertionError("the download was not stopped")

    youtube._download = download
    pages = Path(sys.argv[3])
    pages.mkdir()
    (pages / "index.html").write_text("")
    serve.PAGES = pages
    serve.serve(Path(sys.argv[1]), int(sys.argv[2]), browser=False, dev=False, say=print)
    """
)


@pytest.mark.skipif(sys.platform == "win32", reason="sends SIGINT")
def test_ctrl_c_closes_the_studio_during_a_download(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    workspace = tmp_path / "workspace"
    command = [sys.executable, "-c", STUDIO, str(workspace), str(port), str(tmp_path / "pages")]
    studio = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        for _ in range(300):
            try:
                connection.connect()
                break
            except OSError:
                time.sleep(0.1)
        body = json.dumps({"url": "https://youtu.be/abc"})
        connection.request("POST", "/api/links", body, {"Content-Type": "application/json"})
        assert json.loads(connection.getresponse().readline()) == {"fraction": 0.5}
        assert list(workspace.glob(".download-*"))
        studio.send_signal(signal.SIGINT)
        studio.wait(15)
        assert list(workspace.glob(".download-*")) == []
    finally:
        studio.kill()
        studio.wait()
