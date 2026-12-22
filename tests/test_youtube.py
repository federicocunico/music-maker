"""Songs from YouTube links, with a stand-in for the downloader: no network is used."""

import subprocess

import pytest
import yt_dlp
from typer.testing import CliRunner

from music_maker import cli, doctor, youtube
from music_maker.project import ImportFailed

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

    def extract_info(self, url, download=True):
        assert not download, "the video must be checked before it is downloaded"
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


def test_only_one_video_is_taken_as_m4a(downloader, workspace):
    youtube.import_link(LINK, workspace)
    options = downloader.options
    assert options["noplaylist"] is True
    assert options["format"] == "bestaudio[ext=m4a]/bestaudio"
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
