"""The pages and the server agree on what is sent.

``web/src/contract.ts`` holds the lists of names both use, and ``contract.examples.ts`` answers of
the real server, each held against its type of ``api.ts`` by the type check of ``npm test``. This
test fails when the files are not what the server gives now. Then run

    python tests/test_contract.py

and let the type check say what the pages have to follow.
"""

import json
import re
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import fake_sheets
from fakes import RATE, doubtful_song, install
from music_maker import doctor, settings, song
from music_maker.audio import write_audio
from music_maker.config import MODES, REPO
from music_maker.models import registry
from music_maker.project import AUDIO_SUFFIXES, PICTURE_SUFFIXES, SHEET_SUFFIXES, import_sheet, import_song
from music_maker.refine.techniques import TECHNIQUES
from music_maker.stages.parts import OPERATIONS
from music_maker.stems import STEMS
from music_maker.studio import computer
from music_maker.studio.accounts import ADMIN, HOUR, INVITATION
from music_maker.studio.accounts import LONG as LONG_PASSWORD
from music_maker.studio.app import create_app
from music_maker.studio.door import Door
from music_maker.studio.queue import STATES, Job
from music_maker.studio.rules import CLOSE
from music_maker.studio.server import Server
from music_maker.timing import roughly
from test_export import needs_node

NAMES = REPO / "web" / "src" / "contract.ts"
EXAMPLES = REPO / "web" / "src" / "contract.examples.ts"
HEAD = "// Written by `python tests/test_contract.py` from the server's code. Do not edit.\n"
LISTS = {
    "AUDIO_SUFFIXES": AUDIO_SUFFIXES,
    "CHECKPOINTS": song.CHECKPOINTS,
    "ENGINES": settings.ENGINES,
    "JOB_STATES": STATES,
    "MODES": MODES,
    "OPERATIONS": OPERATIONS,
    "PICTURE_SUFFIXES": PICTURE_SUFFIXES,
    "SHEET_CHECKPOINTS": song.SHEET_CHECKPOINTS,
    "SHEET_SUFFIXES": SHEET_SUFFIXES,
    "STEMS": STEMS,
    "TECHNIQUES": TECHNIQUES,
    "VOICINGS": settings.VOICINGS,
}
# Lists shortened in the examples: their items are alike.
FEW = 2
# Seconds that both the terminal and the pages put in words.
SPANS = (0, 49, 50, 89, 91, 150, 5369, 5370, 8100, 9100, 36000)

TIMES = ("secondsLeft", "startsAt", "endsAt", "made", "seen", "invited", "changed", "ended", "time")


def literal(value) -> str:
    return json.dumps(value, indent=4, ensure_ascii=False)


# Rules the pages tell people about.
RULES = {
    "ADMIN": ADMIN,
    "LONG_PASSWORD": LONG_PASSWORD,
    "INVITATION_HOURS": INVITATION // HOUR,
    "CLOSE_PERCENT": round(100 * CLOSE),
}


def names() -> str:
    lists = [
        f"export const {name} = {json.dumps([str(v) for v in values])} as const;"
        for name, values in LISTS.items()
    ]
    lists += [f"export const {name} = {json.dumps(value)};" for name, value in RULES.items()]
    return HEAD + "\n" + "\n".join(lists) + "\n"


def plain(value, key: str = ""):
    """Without what differs from one computer, or one moment, to the next."""
    if isinstance(value, dict):
        return {k: plain(v, k) for k, v in value.items()}
    if isinstance(value, list):
        short = key in ("notes", "owners", "beats", "barTimes", "marks", "candidates", "bars", "points")
        return [plain(v) for v in (value[:FEW] if short else value)]
    if (
        key in ("size", "models", "free", "total", *TIMES)
        and value is not None
        or (key == "seconds" and value)
    ):
        return 1
    if key in ("created",) and value:
        return "2026-01-01T00:00:00+00:00"
    if key == "score" and isinstance(value, str):
        return "0" * 16
    if key == "folder":
        return "exports"
    return round(value, 2) if isinstance(value, float) else value


def answers(folder: Path, patch) -> dict[str, tuple[str, object]]:
    """By name, the type in api.ts and an answer of the server."""
    install(patch, doubtful_song())
    patch(computer, "device", lambda wait=True: "cuda")
    patch(computer, "lent_memory", lambda: 24 << 30)
    patch(doctor, "memory_gb", lambda: 32.0)
    patch(registry, "muscriptor_access", lambda: (True, "downloaded"))
    write_audio(folder / "Tune.wav", doubtful_song().mix, RATE)
    project = import_song(folder / "Tune.wav", folder / "workspace")
    app = create_app(folder / "workspace")
    client = TestClient(app, base_url="http://localhost")
    here = f"/api/songs/{project.name}"

    def ask(path: str, method: str = "GET", **body):
        answer = client.request(method, path, **({"json": body} if body else {}))
        assert answer.status_code == 200, answer.text
        return answer.json()

    found = {"newSong": ("Song", ask(here))}
    song.to_run(project).run()
    app.state.queue._runs[project.root] = Job(
        project, state="waiting", device="cuda", seconds={"separate": 1.5}
    )
    found["askedSong"] = ("Song", ask(here))

    settings.configure(project, auto=True, lead_rhythm=True, harmony=True)
    song.to_run(project).run(auto=True)
    download = {"name": "Model", "done": 1, "total": None, "checking": False}
    app.state.queue._runs[project.root] = Job(
        project,
        state="running",
        stage="techniques",
        began=time.monotonic(),
        device="cpu",
        seconds={"separate": 1.5},
        download=download,
    )
    found["song"] = ("Song", ask(here))
    app.state.queue.forget(project)
    found["songs"] = ("Song[]", ask("/api/songs"))
    found["computer"] = ("Computer", ask("/api/computer"))
    found["kinds"] = ("Kinds", ask("/api/kinds"))
    for name in song.CHECKPOINTS:
        kind = f"{name.capitalize()}Value"
        question = ask(f"{here}/questions/{name}")
        found[f"{name}Question"] = (f"Question<{kind}>", question)
        changed = ask(f"{here}/questions/{name}/change", "POST", value=question["value"])
        found[f"{name}Answer"] = (f"AnswerView<{kind}>", changed)
    said = ask(f"{here}/questions/lineup/consequences", "POST", value=found["lineupQuestion"][1]["value"])
    found["consequences"] = ("Consequences", said)
    found["score"] = ("ScoreInfo", ask(f"{here}/score"))
    found["versions"] = ("Version[]", ask(f"{here}/versions"))
    marked = client.post(
        f"{here}/references/import?filename=tab.gp",
        content=(project.stage_dir("export") / "song.gp").read_bytes(),
    )
    assert marked.status_code == 200, marked.text
    found["references"] = ("ReferenceInfo[]", ask(f"{here}/references"))
    return (
        found | of_a_sheet(folder, ask, patch) | of_the_server(folder / "server", folder / "Tune.wav", patch)
    )


def of_a_sheet(folder: Path, ask, patch) -> dict[str, tuple[str, object]]:
    """What is answered about a song made from a sheet."""
    fake_sheets.install(patch)
    project = import_sheet(fake_sheets.write_pdf(folder / "Sheet.pdf", 2), folder / "workspace")
    here = f"/api/songs/{project.name}"
    found = {"newSheet": ("Song", ask(here))}
    song.to_run(project).run()
    found["askedSheet"] = ("Song", ask(here))
    found["tracksQuestion"] = ("TracksQuestion", ask(f"{here}/questions/tracks"))
    song.to_run(project, auto=True).run(auto=True)
    found["sheet"] = ("Song", ask(here))
    found["sheetScore"] = ("SheetScoreInfo", ask(f"{here}/score"))
    return found


def of_the_server(workspace: Path, file: Path, patch) -> dict[str, tuple[str, object]]:
    """What only a server with accounts answers."""
    card, busy = computer.Card("NVIDIA GeForce RTX 3090", 24 << 30, 9 << 30, 40), computer.Processor
    patch(computer, "card", lambda: card)
    patch(computer, "memory", lambda: (8 << 30, 32 << 30))
    patch(busy, "busy", lambda self: 10)
    server = Server(workspace)
    server.accounts.set_admin_password("a password for tests")
    app = create_app(workspace, server=server)
    home = TestClient(Door(app, remote=False), base_url="http://localhost")
    away = TestClient(Door(app, remote=True), base_url="https://studio.example.ts.net")
    away.headers["Origin"] = "https://studio.example.ts.net"

    def ask(client: TestClient, path: str, method: str = "GET", **body):
        answer = client.request(method, path, **({"json": body} if body else {}))
        assert answer.status_code == 200, answer.text
        return answer.json()

    found = {"nobody": ("Me", ask(away, "/api/me")), "theAdmin": ("Me", ask(home, "/api/me"))}
    ask(home, "/api/admin/address", "PUT", address="https://studio.example.ts.net")
    invited = ask(home, "/api/admin/users", "POST", name="marta")
    ask(away, "/api/invitation", "POST", secret=invited["secret"], password="a password for tests")
    found["invited"] = ("Invited", {"link": "https://studio.example.ts.net/#/invite/x", "secret": "x"})
    assert invited.keys() == found["invited"][1].keys()
    project = import_song(file, server.library("marta"))
    server.rules.set(paused=True)
    queue = app.state.queue
    queue.run(project, "marta")
    while not queue.of(project).waits:
        time.sleep(0.01)
    found["adminState"] = ("AdminState", ask(home, "/api/admin/state"))
    queue.stop(queue.of(project))
    done = Job(project, "marta", state="finished", expected=100.0, took=110.0)
    server.rules.over(done)
    found["accuracy"] = ("Accuracy", ask(home, "/api/admin/accuracy"))
    found["people"] = ("People", ask(home, "/api/admin/people"))
    found["log"] = ("LogEntry[]", ask(home, "/api/admin/log"))
    found["runLog"] = ("RunLog", ask(home, f"/api/admin/songs/marta/{project.name}/log"))
    return found


def examples(folder: Path, patch) -> str:
    found = answers(folder, patch)
    types = sorted({name for kind, _ in found.values() for name in re.findall(r"\w+", kind)})
    lines = [HEAD, f'import type {{ {", ".join(types)} }} from "./api.ts";', ""]
    for name, (kind, value) in found.items():
        # Fresh literals, so that a field the type does not have is an error too.
        lines.append(f"export const {name} = {literal(plain(value))} satisfies {kind};\n")
    words = json.dumps([[seconds, roughly(seconds)] for seconds in SPANS])
    lines.append(f"export const spans = {words} satisfies [number, string][];\n")
    return "\n".join(lines)


def test_the_lists_of_names_are_those_of_the_server():
    assert NAMES.read_text(encoding="utf-8") == names(), __doc__


@needs_node
def test_the_examples_are_what_the_server_answers(tmp_path, monkeypatch):
    assert EXAMPLES.read_text(encoding="utf-8") == examples(tmp_path, monkeypatch.setattr), __doc__


if __name__ == "__main__":
    NAMES.write_text(names(), encoding="utf-8", newline="\n")
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder,
        pytest.MonkeyPatch.context() as patch,
    ):
        EXAMPLES.write_text(examples(Path(folder), patch.setattr), encoding="utf-8", newline="\n")
