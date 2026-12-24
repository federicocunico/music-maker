"""The Windows program folder: what may be in it, and the first start."""

import importlib.util
import json
from pathlib import Path

import pytest
import typer
from tqdm import tqdm

from music_maker import cli, doctor, downloads
from music_maker import welcome as first
from music_maker.config import start_again
from music_maker.models import registry

PACKAGING = Path(__file__).parents[1] / "packaging"
if not PACKAGING.exists():
    pytest.skip("the packaging folder is not here", allow_module_level=True)

spec = importlib.util.spec_from_file_location("client_build", PACKAGING / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

COMPONENTS = {
    "included": [
        {
            "name": "Tool",
            "licence": "MIT",
            "files": ["tools/tool.exe", "app/*"],
            "notice": "licences/tool.txt",
        }
    ]
}


@pytest.fixture
def folder(tmp_path):
    for name in ("tools/tool.exe", "app/a/b.py", "licences/tool.txt"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x")
    return tmp_path


def test_a_folder_of_listed_files_is_accepted(folder):
    build.check(folder, COMPONENTS)


@pytest.mark.parametrize(
    "file, words",
    [
        ("tools/other.dll", "belongs to no component"),
        ("app/model.safetensors", "must not be redistributed"),
        ("app/ffmpeg.exe", "must not be redistributed"),
        ("app/torch_cuda.dll", "must not be redistributed"),
        ("app/.env", "must not be redistributed"),
    ],
)
def test_anything_else_stops_the_build(folder, file, words):
    (folder / file).write_text("x")
    with pytest.raises(build.BuildError, match=words) as problem:
        build.check(folder, COMPONENTS)
    assert file in str(problem.value)


def test_missing_licences_and_notices_stop_the_build(folder):
    (folder / "licences" / "tool.txt").unlink()
    with pytest.raises(build.BuildError, match="notice licences/tool.txt is missing"):
        build.check(folder, COMPONENTS)
    (folder / "licences" / "tool.txt").touch()
    with pytest.raises(build.BuildError, match="Tool has no licence"):
        build.check(folder, {"included": [{**COMPONENTS["included"][0], "licence": ""}]})


def test_every_listed_component_says_where_it_comes_from():
    listed = json.loads((PACKAGING / "components.json").read_text(encoding="utf-8"))
    assert all(c["name"] and c["licence"] and c["source"] for c in listed["included"])


@pytest.mark.parametrize(
    "variable, server, words",
    [
        (None, False, "with make studio"),
        (None, True, "with make server"),
        ("MUSIC_MAKER_SHOWN_WORKSPACE", True, "with make docker-server"),
        ("MUSIC_MAKER_CLIENT", False, "from the Start menu"),
    ],
)
def test_the_page_names_a_way_to_start_again_that_the_user_has(monkeypatch, variable, server, words):
    for name in ("MUSIC_MAKER_SHOWN_WORKSPACE", "MUSIC_MAKER_CLIENT"):
        monkeypatch.delenv(name, raising=False)
    if variable:
        monkeypatch.setenv(variable, "1")
    assert start_again(server) == words


class Person:
    """Answers the questions in order and remembers what was shown."""

    def __init__(self, *answers):
        self.answers, self.shown = list(answers), []

    def welcome(self, **options):
        return first.welcome(self.shown.append, lambda q: self.answers.pop(0), **options)


@pytest.fixture
def models(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_MAKER_MODELS", str(tmp_path / "models"))
    monkeypatch.setattr(registry, "muscriptor_cached", lambda: False)
    return tmp_path / "models"


def test_leaving_it_out_is_asked_once_and_says_what_is_missing(models):
    person = Person("s")
    assert person.welcome() is False
    text = " ".join(person.shown)
    assert "no commercial use" in text and "guitar, bass, piano and drums" in text and first.SHORTCUT in text
    assert Person().welcome() is False  # no question left to answer, and none is asked
    assert (models / registry.MAIN_MODEL_SKIPPED).exists()


def test_accepting_needs_no_account(models):
    person = Person("")
    assert person.welcome() is True
    assert registry.MUSCRIPTOR_PAGE in " ".join(person.shown)


def test_the_answer_is_kept_while_the_download_is_not_finished(models):
    assert Person("").welcome() is True
    assert Person().welcome() is True  # the window was closed: no question at the next start
    assert Person("s").welcome(again=True) is False
    assert Person().welcome() is False


def test_downloading_the_models_shows_how_far_it_is_and_what_went_wrong(models, monkeypatch, capsys):
    def ensure(weights):
        with downloads.downloading(weights.filename):
            tqdm(total=2 << 30, unit="B").update(1 << 30)

    monkeypatch.setattr(cli.console, "_force_terminal", True)
    monkeypatch.setattr(registry, "SEPARATION", ())
    monkeypatch.setattr(registry, "ensure", ensure)
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (True, "not downloaded yet"))
    monkeypatch.setattr(registry, "muscriptor_weights", lambda: None)
    cli.models()
    assert "\r  1.0 of 2.0 GB" in capsys.readouterr().out

    def offline():
        raise ConnectionError("a page of details")

    monkeypatch.setattr(registry, "muscriptor_weights", offline)
    with pytest.raises(typer.Exit):
        cli.models()
    assert downloads._listener is None


def test_accepting_later(models):
    assert Person("s").welcome() is False
    assert Person("").welcome(again=True) is True
    assert not (models / registry.MAIN_MODEL_SKIPPED).exists()


def test_nothing_is_asked_when_the_model_is_there(models, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_cached", lambda: True)
    assert Person().welcome() is True


def test_doctor_names_the_start_menu_when_it_was_left_out(models, monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "left out at the first start"))
    assert "Start menu" not in doctor.check_muscriptor().fix
    models.mkdir()
    (models / registry.MAIN_MODEL_SKIPPED).touch()
    assert first.SHORTCUT in doctor.check_muscriptor().fix and "uv run" not in doctor.check_muscriptor().fix
