"""Songs from YouTube links, with a stand-in for the downloader: no network is used."""

import contextlib
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import yt_dlp
from typer.testing import CliRunner

from music_maker import cli, doctor, youtube
from music_maker.project import ImportFailed, import_song

LINK = "https://www.youtube.com/watch?v=abc"


@pytest.fixture(scope="module")
def m4a(tmp_path_factory):
    path = tmp_path_factory.mktemp("sound") / "tone.m4a"
    tone = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", "-c:a", "aac", str(path)]
    subprocess.run(tone, check=True)
    return path.read_bytes()


class Downloader:
    """Stands in for yt_dlp.YoutubeDL and writes a real short M4A."""

    def __init__(self, audio):
        self.audio = audio
        self.info = {"title": "A song", "duration": 2}
        self.error = None
        self.made = []  # the options of every downloader created
        self.asked = []
        self.downloads = 0

    def __call__(self, options):
        self.options = options
        self.made.append(options)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def extract_info(self, url, download=True, process=True, ie_key=None):
        assert not download and not process, "the video must be checked before anything else is done"
        self.asked.append(url)
        if self.error:
            raise self.error
        return dict(self.info)

    def process_ie_result(self, info, download=True):
        self.downloads += 1
        path = self.options["outtmpl"].replace("%(ext)s", "m4a").replace("%%", "%")
        hook = self.options["progress_hooks"][0]
        with open(path, "wb") as f:
            f.write(self.audio[:100])
            hook({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 400})
            hook({"status": "downloading", "downloaded_bytes": 500, "total_bytes_estimate": 400})
            hook({"status": "downloading", "downloaded_bytes": 100})
            if self.error_while_downloading:
                raise self.error_while_downloading
            f.write(self.audio[100:])
        hook({"status": "finished"})

    error_while_downloading = None


@pytest.fixture
def downloader(monkeypatch, m4a):
    fake = Downloader(m4a)
    monkeypatch.setattr(yt_dlp, "YoutubeDL", fake)
    return fake


@pytest.fixture
def workspace(tmp_path):
    return tmp_path / "workspace"


def leftovers(workspace):
    return [p.name for p in workspace.glob(".*")] if workspace.exists() else []


@pytest.mark.parametrize(
    "url",
    [
        "https://youtube.com/watch?v=x",
        "https://www.youtube.com/watch?v=x",
        "https://m.youtube.com/watch?v=x",
        "https://music.youtube.com/watch?v=x",
        "https://youtu.be/x",
        "http://youtu.be/x",
        "HTTPS://WWW.YOUTUBE.COM/watch?v=x",
    ],
)
def test_youtube_links_are_accepted(url, downloader, workspace):
    assert youtube.is_link(url)
    youtube.import_link(url, workspace)
    assert downloader.asked == [url]


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/watch?v=x",
        "https://youtube.com.evil.com/x",
        "https://youtube.com@evil.com/x",
        "https://[youtube.com/x",
        "ftp://youtu.be/x",
        "file:///etc/passwd",
    ],
)
def test_other_links_are_refused(url, downloader, workspace):
    with pytest.raises(ImportFailed, match="YouTube"):
        youtube.import_link(url, workspace)
    assert downloader.made == []


def test_what_counts_as_a_link():
    assert youtube.is_link("http://example.com")
    assert not youtube.is_link("my-song")
    assert not youtube.is_link("songs/http.mp3")
    assert not youtube.is_link("file:///etc/passwd")


@pytest.mark.parametrize(
    "info, reason",
    [
        ({"duration": 1201}, "20 minutes"),
        ({"duration": None}, "how long"),
        ({"is_live": True}, "[Ll]ive"),
        ({"live_status": "is_live"}, "[Ll]ive"),
        ({"live_status": "is_upcoming"}, "[Ll]ive"),
        ({"_type": "playlist", "entries": []}, "playlist"),
    ],
)
def test_unsuitable_videos_are_not_downloaded(info, reason, downloader, workspace):
    downloader.info.update(info)
    with pytest.raises(ImportFailed, match=reason):
        youtube.import_link(LINK, workspace)
    assert downloader.downloads == 0
    assert leftovers(workspace) == []


def test_twenty_minutes_is_still_allowed(downloader, workspace):
    downloader.info["duration"] = 1200
    youtube.import_link(LINK, workspace)


def test_the_link_is_kept_with_the_song(downloader, workspace, tmp_path, m4a):
    (tmp_path / "A song.m4a").write_bytes(m4a)
    added = import_song(tmp_path / "A song.m4a", workspace)
    assert "url" not in added.info
    linked = youtube.import_link(LINK, workspace)  # the same recording: one song, which now has its link
    assert linked.root == added.root
    assert linked.info == {**added.info, "url": LINK}


def test_only_one_video_is_taken_as_m4a(downloader, workspace):
    youtube.import_link(LINK, workspace)
    options = downloader.options
    assert options["noplaylist"] is True
    assert options["format"] == "bestaudio[ext=m4a]/bestaudio/best"
    assert options["postprocessors"] == [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}]
    assert options["js_runtimes"] == {"node": {}, "deno": {}}


@pytest.mark.parametrize("when", ["error", "error_while_downloading"])
def test_a_download_error_becomes_a_plain_message(when, downloader, workspace):
    message = "\x1b[0;31mERROR:\x1b[0m [youtube] abc: Private video"
    setattr(downloader, when, yt_dlp.utils.DownloadError(message))
    with pytest.raises(ImportFailed) as e:
        youtube.import_link(LINK, workspace)
    assert str(e.value) == "YouTube did not give this video: [youtube] abc: Private video"
    assert leftovers(workspace) == []


@pytest.mark.parametrize("when", ["error", "error_while_downloading"])
def test_a_full_disk_becomes_a_plain_message(when, downloader, workspace):
    full = OSError(28, "No space left on device")
    if when == "error_while_downloading":
        full = yt_dlp.utils.UnavailableVideoError(full)
    setattr(downloader, when, full)
    with pytest.raises(ImportFailed, match="Could not save the audio.*No space left"):
        youtube.import_link(LINK, workspace)
    assert leftovers(workspace) == []


def test_an_unwritable_workspace_becomes_a_plain_message(downloader, tmp_path):
    (tmp_path / "file").write_text("")
    with pytest.raises(ImportFailed, match="Could not save the audio"):
        youtube.import_link(LINK, tmp_path / "file" / "workspace")


def test_unusable_audio_is_reported_by_title_and_link(downloader, workspace):
    downloader.audio = b"not audio " * 100
    with pytest.raises(ImportFailed) as e:
        youtube.import_link(LINK, workspace)
    assert "A song" in str(e.value) and LINK in str(e.value)
    assert ".download-" not in str(e.value)
    assert leftovers(workspace) == []


@pytest.fixture
def extracted(monkeypatch):
    """The real yt-dlp, with the YouTube extractor replaced by a made-up video and no network."""

    def no_network(*args, **kwargs):
        raise AssertionError("the tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    video = {"id": "jNQXAC9IVRw", "title": "A song", "duration": 2}
    with yt_dlp.YoutubeDL() as real:
        extractor = type(real.get_info_extractor("Youtube"))
    monkeypatch.setattr(extractor, "extract", lambda self, url: dict(video))
    return video


MUXED = {
    "format_id": "18",
    "url": "https://example.invalid/video.mp4",
    "ext": "mp4",
    "vcodec": "avc1",
    "acodec": "mp4a.40.2",
}
VIDEO_LINK = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


@pytest.mark.parametrize("formats", [[MUXED], []])
def test_a_live_stream_is_called_live_whatever_its_formats(formats, extracted, workspace):
    extracted.update(is_live=True, formats=formats)
    with pytest.raises(ImportFailed, match="Live streams"):
        youtube.import_link(VIDEO_LINK, workspace)


@pytest.mark.parametrize(
    "link",
    [
        VIDEO_LINK,
        "https://youtu.be/jNQXAC9IVRw?list=PLbpi6ZahtOH6Ar_3GPy3workXZp9yS3Ce",
        VIDEO_LINK + "&list=PLbpi6ZahtOH6Ar_3GPy3workXZp9yS3Ce",
    ],
)
def test_a_video_with_only_muxed_formats_is_downloaded(link, extracted, workspace, monkeypatch, m4a):
    extracted["formats"] = [MUXED]
    chosen = []

    def process_info(self, info):
        chosen.append(info["format_id"])
        path = self.params["outtmpl"]["default"].replace("%(ext)s", "m4a").replace("%%", "%")
        with open(path, "wb") as f:
            f.write(m4a)

    monkeypatch.setattr(yt_dlp.YoutubeDL, "process_info", process_info)
    assert youtube.import_link(link, workspace).info["title"] == "A song"
    assert chosen == ["18"]


def test_the_video_becomes_a_project_named_after_it(downloader, workspace):
    seen = []
    project = youtube.import_link(LINK, workspace, seen.append)
    assert project.info["title"] == "A song"
    assert project.name == "a-song"
    assert project.info["audio"] == "original.m4a"
    assert project.mix.exists()
    assert seen and all(0 <= f <= 1 for f in seen) and seen[-1] == 1
    assert leftovers(workspace) == []


def test_the_same_video_again_is_the_same_project(downloader, workspace):
    assert youtube.import_link(LINK, workspace) == youtube.import_link(LINK, workspace)


@pytest.mark.parametrize(
    "title, expected",
    [
        ('AC/DC: Who? "Live" <1>|*\\', "AC_DC_ Who_ _Live_ _1____"),
        ("../../etc", "_.._etc"),
        ("a\nb", "a_b"),
        ("x" * 300, "x" * 100),
        ("é" * 300, "é" * 100),
        ("音" * 300, "音" * 80),  # a file name holds 255 bytes
        ("", "YouTube song"),
        ("  . ", "YouTube song"),
        (None, "YouTube song"),
        ("con", "YouTube con"),
    ],
)
def test_titles_become_safe_names(title, expected, downloader, workspace):
    downloader.info["title"] = title
    assert youtube.import_link(LINK, workspace).info["title"] == expected


def test_a_workspace_with_a_percent_sign(downloader, tmp_path):
    youtube.import_link(LINK, tmp_path / "100% (ext)s")


def test_run_takes_a_link(downloader, workspace, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(workspace))
    fine = doctor.Check("x", "ok", "")
    monkeypatch.setattr(doctor, "check_ffmpeg", lambda: fine)
    monkeypatch.setattr(doctor, "check_node", lambda: fine)
    advanced = []
    monkeypatch.setattr(cli, "advance", lambda project, **options: advanced.append(project))
    result = CliRunner().invoke(cli.app, ["run", LINK])
    assert result.exit_code == 0, result.output
    assert [p.name for p in advanced] == ["a-song"]
    assert "Downloading" in result.output


def test_run_says_why_a_link_failed(downloader, workspace, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_WORKSPACE", str(workspace))
    fine = doctor.Check("x", "ok", "")
    monkeypatch.setattr(doctor, "check_ffmpeg", lambda: fine)
    monkeypatch.setattr(doctor, "check_node", lambda: fine)
    result = CliRunner().invoke(cli.app, ["run", "https://example.com/x"])
    assert result.exit_code == 1
    assert "YouTube" in result.output


def test_an_unknown_size_still_reports_that_it_is_downloading(downloader, workspace, monkeypatch, m4a):
    """The progress callback is how a download is stopped, so it must be called while one runs."""

    def process_ie_result(info, download=True):
        downloader.options["progress_hooks"][0]({"status": "downloading", "downloaded_bytes": 100})
        raise yt_dlp.utils.DownloadError("stop here")

    monkeypatch.setattr(downloader, "process_ie_result", process_ie_result)
    seen = []
    with pytest.raises(ImportFailed):
        youtube.import_link(LINK, workspace, seen.append)
    assert seen == [0]


class Endless(BaseHTTPRequestHandler):
    """Half of a file, then nothing: a download that only a raise in the progress hook ends."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(1 << 21))
        self.end_headers()
        with contextlib.suppress(OSError):
            self.wfile.write(bytes(1 << 20))

    def log_message(self, *args):
        pass


@pytest.fixture
def local_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Endless)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("protocol", ["http", "http_dash_segments"])
def test_what_the_progress_callback_raises_comes_out_of_yt_dlp(
    protocol, local_server, workspace, monkeypatch
):
    """With the real downloader, fed by this computer alone."""
    audio = {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "protocol": protocol}
    audio["url"] = f"{local_server}/a.m4a"
    if protocol == "http_dash_segments":
        audio["fragments"] = [{"url": audio["url"]}]
    video = {"id": "jNQXAC9IVRw", "title": "A song", "duration": 2, "formats": [audio]}
    with yt_dlp.YoutubeDL() as real:
        extractor = type(real.get_info_extractor("Youtube"))
    monkeypatch.setattr(extractor, "extract", lambda self, url: dict(video))

    class Stop(Exception):
        pass

    def progress(fraction):
        assert leftovers(workspace)
        raise Stop

    with pytest.raises(Stop):
        youtube.import_link(VIDEO_LINK, workspace, progress)
    assert leftovers(workspace) == []


def test_a_recording_that_is_too_short_is_said_to_be(downloader, workspace, tmp_path):
    short = tmp_path / "short.m4a"
    tone = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.3", "-c:a", "aac", str(short)]
    subprocess.run(tone, check=True)
    downloader.audio = short.read_bytes()
    with pytest.raises(ImportFailed) as e:
        youtube.import_link(LINK, workspace)
    assert str(e.value) == (
        f'The audio of "A song" ({LINK}) cannot be used: it contains less than one second of audio'
    )


def test_the_reason_of_ffprobe_is_given_without_paths(downloader, workspace):
    downloader.audio = b"not audio " * 100
    with pytest.raises(ImportFailed) as e:
        youtube.import_link(LINK, workspace)
    assert str(e.value) == (
        f'The audio of "A song" ({LINK}) cannot be used: Invalid data found when processing input'
    )


def test_the_reason_of_ffmpeg_is_given_without_paths(downloader, workspace, monkeypatch):
    run = subprocess.run

    def failing(cmd, **kwargs):
        if cmd[0] != "ffmpeg":
            return run(cmd, **kwargs)
        source, mix = cmd[cmd.index("-i") + 1], cmd[-1]
        said = f"[aac @ 0x1] first line about {source}\n{mix}: Invalid argument while reading {source}\n"
        return subprocess.CompletedProcess(cmd, 1, "", said)

    monkeypatch.setattr(subprocess, "run", failing)
    with pytest.raises(ImportFailed) as e:
        youtube.import_link(LINK, workspace)
    assert str(e.value) == (
        f'The audio of "A song" ({LINK}) cannot be used: Invalid argument while reading A song.m4a'
    )
