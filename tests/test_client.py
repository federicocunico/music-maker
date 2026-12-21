"""The Windows program folder: what may be in it, and the first start."""

import importlib.util
import json
from pathlib import Path

import pytest

from music_maker import doctor
from music_maker import welcome as first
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


class Person:
    """Answers the questions in order and remembers what was shown."""

    def __init__(self, *answers):
        self.answers, self.shown, self.pages, self.logins = list(answers), [], [], 0

    def welcome(self, **options):
        def login():
            self.logins += 1
            return True

        return first.welcome(
            self.shown.append, lambda q: self.answers.pop(0), login=login, browse=self.pages.append, **options
        )


@pytest.fixture
def access(tmp_path, monkeypatch):
    """What the model's page answers, one for each time it is asked; the last one stays."""
    monkeypatch.setenv("MUSIC_MAKER_MODELS", str(tmp_path / "models"))
    answers = [(False, "access not granted")]
    monkeypatch.setattr(
        registry, "muscriptor_access", lambda: answers.pop(0) if len(answers) > 1 else answers[0]
    )
    return answers


def test_skipping_is_asked_once_and_says_what_is_missing(access):
    person = Person("s")
    assert person.welcome() is False
    text = " ".join(person.shown)
    assert "no commercial use" in text and "guitar, bass, piano and drums" in text and "Start menu" in text
    assert Person().welcome() is False  # no question left to answer, and none is asked


def test_signing_in_opens_the_terms_until_they_are_accepted(access):
    access[:] = [(False, "not signed in"), (False, "access not granted"), (True, "access granted")]
    person = Person("", "")
    assert person.welcome() is True
    assert person.logins == 1 and person.pages == [registry.MUSCRIPTOR_PAGE]


def test_signing_in_later(access):
    assert Person("s").welcome() is False
    access[:] = [(False, "not signed in"), (True, "access granted")]
    assert Person("").welcome(again=True) is True
    assert Person().welcome() is True


def test_doctor_names_the_start_menu(monkeypatch):
    monkeypatch.setattr(registry, "muscriptor_access", lambda: (False, "not signed in"))
    monkeypatch.setenv("MUSIC_MAKER_CLIENT", "1")
    assert "Start menu" in doctor.check_muscriptor().fix and "uv run" not in doctor.check_muscriptor().fix
