"""The HTTP interface of the studio. It serves this computer only."""

import asyncio
import json
import logging
import re
import sys
import threading
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.background import BackgroundTask

from .. import checkpoints, song, timing, youtube
from ..config import MODES, REPO, shown
from ..edits import EditError
from ..evaluation import reference as references
from ..pipeline import Decisions
from ..project import AUDIO_SUFFIXES, ImportFailed, Project, import_song, list_projects, remove_deleted
from ..refine import retry
from ..stages.export import ExportFailed
from ..stages.lineup import NAMES
from ..storage import remove_tree
from ..types import KINDS, TUNINGS
from . import bundle, computer, review, songs
from .jobs import Jobs

WORKER = (sys.executable, "-m", "music_maker.studio.worker")
PAGES = REPO / "web" / "dist"
LOCAL = {"127.0.0.1", "localhost"}
log = logging.getLogger(__name__)


class RunOptions(BaseModel):
    mode: str = "quality"
    auto: bool = False
    # Whether to tell lead and rhythm guitar apart; None keeps what the song has.
    lead_rhythm: bool | None = None
    # Whether to add a harmony track, and its chord shapes; None keeps what the song has.
    harmony: bool | None = None
    voicing: str | None = None


class Link(BaseModel):
    url: str


class Edit(BaseModel):
    value: dict
    commands: list[str] = []


class Mark(BaseModel):
    gp: str
    barTimes: list[float]  # noqa: N815
    kinds: list[str]
    first: int
    last: int
    tracks: list[str]


class Retry(BaseModel):
    first: int
    last: int
    source: str
    kinds: list[str]


class Version(BaseModel):
    gp: str
    score: str
    sync: list[dict]
    review: dict


class Download(BaseModel):
    kind: Literal["mix", "tracks"]
    stems: list[str]


class Listener:
    """One open page: the songs it has not heard about yet."""

    def __init__(self):
        self.names: set[str] = set()
        self.wake = asyncio.Event()

    def tell(self, name: str) -> None:
        self.names.add(name)
        self.wake.set()

    async def next(self) -> set[str]:
        await self.wake.wait()
        self.wake.clear()
        names, self.names = self.names, set()
        return names


def allowed(request: Request) -> bool:
    """Refuse other websites, which can reach this port through the user's browser."""
    if urlsplit(f"//{request.headers.get('host', '')}").hostname not in LOCAL:
        return False
    origin = request.headers.get("origin")
    if origin is not None and urlsplit(origin).hostname not in LOCAL:
        return False
    return request.headers.get("sec-fetch-site") != "cross-site"


def create_app(workspace: Path, worker: Sequence[str] = WORKER, pages: Path = PAGES) -> FastAPI:
    listeners: set[Listener] = set()
    loop: asyncio.AbstractEventLoop | None = None

    def announce(name: str) -> None:
        """Called from any thread."""
        if loop and not loop.is_closed():
            for listener in list(listeners):
                loop.call_soon_threadsafe(listener.tell, name)

    jobs = Jobs(worker, lambda job: announce(job.project.name))
    downloads: set[asyncio.Task] = set()  # asyncio itself does not keep a task alive
    made: dict[str, Path] = {}  # files to download that were not fetched yet
    closing = threading.Event()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        nonlocal loop
        loop = asyncio.get_running_loop()
        await asyncio.to_thread(remove_deleted, workspace)
        try:
            yield
        finally:  # also when a second Ctrl+C cancels this instead of closing it in order
            closing.set()  # Python does not exit before the download threads have ended
            for path in made.values():
                remove_tree(path.parent)
        await asyncio.to_thread(jobs.close)

    app = FastAPI(title="Music Maker Studio", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.jobs = jobs

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if not allowed(request):
            return JSONResponse({"detail": "Only this computer can use the studio."}, status_code=403)
        return await call_next(request)

    for kind in (
        ImportFailed,
        EditError,
        review.VersionError,
        ExportFailed,
        references.ReferenceProblem,
        retry.RetryProblem,
    ):
        app.add_exception_handler(kind, lambda _, e: JSONResponse({"detail": str(e)}, status_code=422))

    def open_song(name: str) -> Project:
        if not re.fullmatch(r"[A-Za-z0-9-]+", name) or not (workspace / name / "project.json").is_file():
            raise HTTPException(404, "This song does not exist.")
        return Project(workspace / name)

    Song = Annotated[Project, Depends(open_song)]

    def question(project: Project, checkpoint: str) -> checkpoints.Question:
        found = checkpoints.load(project, checkpoint) if checkpoint in song.CHECKPOINTS else None
        if found is None:
            raise HTTPException(404, "This question has not been reached yet.")
        return found

    def not_running(project: Project) -> None:
        job = jobs.of(project.name)
        if job and job.active:
            raise HTTPException(409, "Stop the run before changing this song.")

    # --- songs ---

    @app.get("/api/songs")
    def all_songs() -> list[dict]:
        return [songs.summary(p, jobs) for p in list_projects(workspace)]

    @app.get("/api/computer")
    def this_computer() -> dict:
        """What a run will cost here. The first answer takes seconds; the page does not wait for it."""
        found = computer.device()
        return {"device": found, "lengths": timing.lengths(found)}

    @app.get("/api/kinds")
    def kinds() -> dict:
        return {
            "kinds": [
                {
                    "id": k.name,
                    "name": NAMES[k.name],
                    "stem": max(k.stems, key=k.stems.get),
                    "program": k.program,
                }
                for k in KINDS.values()
            ],
            "tunings": [{"name": n, "kind": k, "strings": s} for n, (k, s) in TUNINGS.items()],
        }

    @app.post("/api/songs")
    async def add_song(request: Request, filename: str) -> dict:
        """The body is the file itself. Its name only gives the title."""
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(filename.replace("\\", "/")).name)
        if Path(name).suffix.lower() not in AUDIO_SUFFIXES:
            raise ImportFailed(
                f"{name} is not a supported recording. Use {', '.join(sorted(AUDIO_SUFFIXES))}."
            )
        folder = workspace / f".upload-{uuid.uuid4().hex}"
        folder.mkdir(parents=True)
        try:
            with (folder / name).open("wb") as f:
                async for chunk in request.stream():
                    f.write(chunk)
            project = await asyncio.to_thread(import_song, folder / name, workspace)
        finally:
            for file in folder.iterdir():
                file.unlink()
            folder.rmdir()
        return songs.summary(project, jobs)

    @app.post("/api/links")
    async def add_link(body: Link) -> StreamingResponse:
        """A song from a YouTube link: lines of JSON with the progress, then the song or why not."""
        lines: asyncio.Queue[dict] = asyncio.Queue()
        running = asyncio.get_running_loop()

        def progress(fraction: float) -> None:
            if closing.is_set():
                raise ImportFailed("The studio is closing.")
            running.call_soon_threadsafe(lines.put_nowait, {"fraction": fraction})

        async def fetch() -> None:
            try:
                project = await asyncio.to_thread(youtube.import_link, body.url, workspace, progress=progress)
                last = {"song": songs.summary(project, jobs)}
                announce(project.name)
            except ImportFailed as e:
                last = {"detail": str(e)}
            except Exception as e:  # the answer has begun, so this is the only way to report it
                log.exception("Could not add %s", body.url)
                last = {"detail": f"The link could not be added: {e}"}
            lines.put_nowait(last)

        # Not tied to the answer: the download goes on, and its song is kept, if the page closes.
        task = asyncio.create_task(fetch())
        downloads.add(task)
        task.add_done_callback(downloads.discard)

        async def stream() -> AsyncIterator[str]:
            line: dict = {}
            while "song" not in line and "detail" not in line:
                line = await lines.get()
                yield json.dumps(line) + "\n"

        return StreamingResponse(
            stream(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"}
        )

    @app.post("/api/songs/{name}/downloads")
    async def prepare_download(project: Song, body: Download) -> StreamingResponse:
        """Makes the file: lines of JSON with the progress, then where to fetch it or why not."""
        heard = {s["id"] for s in songs.stems(project) if s["active"]}
        if not body.stems or not set(body.stems) <= heard:
            raise HTTPException(422, "Choose instruments that were heard in this song.")
        lines: asyncio.Queue[dict] = asyncio.Queue()
        running = asyncio.get_running_loop()
        stop = threading.Event()

        def progress(fraction: float) -> None:
            if closing.is_set():
                stop.set()
            running.call_soon_threadsafe(lines.put_nowait, {"fraction": fraction})

        async def build() -> None:
            try:
                path = await asyncio.to_thread(bundle.make, project, body.kind, body.stems, progress, stop)
                if stop.is_set():
                    remove_tree(path.parent)
                    return
                token = uuid.uuid4().hex
                made[token] = path
                last = {"file": f"/api/songs/{project.name}/downloads/{token}"}
            except bundle.Cancelled:
                return
            except bundle.Failed as e:
                last = {"detail": str(e)}
            except Exception as e:  # the answer has begun, so this is the only way to report it
                log.exception("Could not prepare a download of %s", project.name)
                last = {"detail": f"The file could not be made: {e}"}
            lines.put_nowait(last)

        task = asyncio.create_task(build())
        downloads.add(task)
        task.add_done_callback(downloads.discard)

        async def stream() -> AsyncIterator[str]:
            line: dict = {}
            try:
                while "file" not in line and "detail" not in line:
                    line = await lines.get()
                    yield json.dumps(line) + "\n"
            finally:
                if "file" not in line:  # the page stopped waiting
                    stop.set()

        return StreamingResponse(
            stream(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"}
        )

    @app.get("/api/songs/{name}/downloads/{token}")
    def fetch_download(project: Song, token: str) -> FileResponse:
        path = made.get(token)
        if path is None or path.parent.parent != project.root.parent:
            raise HTTPException(404, "This file does not exist any more.")
        del made[token]
        return FileResponse(path, filename=path.name, background=BackgroundTask(remove_tree, path.parent))

    @app.get("/api/songs/{name}")
    def one_song(project: Song) -> dict:
        return {**songs.summary(project, jobs), "stems": songs.stems(project)}

    @app.post("/api/songs/{name}/run")
    def run(project: Song, options: RunOptions) -> dict:
        if options.mode not in MODES:
            raise HTTPException(422, f"Unknown mode {options.mode!r}.")
        if options.voicing is not None and options.voicing not in song.VOICINGS:
            raise HTTPException(422, f"Unknown chord shapes {options.voicing!r}.")
        job = jobs.of(project.name)
        if not (job and job.active):
            if options.lead_rhythm is not None:
                song.set_lead_rhythm(project, options.lead_rhythm)
            song.set_harmony(project, options.harmony, options.voicing)
        jobs.submit(project, options.mode, options.auto)
        return songs.summary(project, jobs)

    @app.post("/api/songs/{name}/stop")
    def stop(project: Song) -> dict:
        jobs.cancel(project.name)
        return songs.summary(project, jobs)

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        """The names of songs whose state changed."""

        async def stream() -> AsyncIterator[str]:
            listener = Listener()
            listeners.add(listener)
            try:
                yield ": connected\n\n"
                while not await request.is_disconnected():
                    try:
                        names = await asyncio.wait_for(listener.next(), 15)
                        yield f"data: {json.dumps(sorted(names))}\n\n"
                    except TimeoutError:
                        yield ": still here\n\n"
            finally:
                listeners.discard(listener)

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    # --- sound ---

    @app.get("/api/songs/{name}/audio/{stem}")
    def audio(project: Song, stem: str) -> FileResponse:
        file = songs.audio_file(project, stem)
        if file is None:
            raise HTTPException(404, "This recording does not exist.")
        return FileResponse(file, media_type="audio/wav")

    # One at a time: each loads the transcription model on the graphics card.
    retrying = threading.Lock()

    @app.delete("/api/songs/{name}")
    def delete_song(project: Song) -> dict:
        not_running(project)
        with retrying:  # bars being transcribed again read the song's files
            project.delete()
        jobs.forget(project.name)
        announce(project.name)
        return {"deleted": project.name}

    @app.post("/api/songs/{name}/retry")
    def transcribe_again(project: Song, body: Retry) -> list[dict]:
        has_tab(project)
        file = songs.audio_file(project, body.source)
        if file is None:
            raise HTTPException(404, "This recording does not exist.")
        with retrying:
            return retry.retry(project, file, body.first, body.last, body.kinds)

    @app.get("/api/songs/{name}/peaks/{stem}")
    def peaks(project: Song, stem: str, start: float = 0, end: float | None = None, points: int = 800):
        file = songs.audio_file(project, stem)
        if file is None:
            raise HTTPException(404, "This recording does not exist.")
        return songs.peaks(file, start, end, min(max(points, 1), 4000))

    # --- questions ---

    def answer_view(project: Project, checkpoint: str, value: dict) -> dict:
        view = {"value": value}
        if checkpoint == "rhythm":
            view["beats"] = [round(float(b), 4) for b in checkpoints.rhythm_grid(project, value).beats]
        if checkpoint == "parts":
            view["owners"] = songs.owners(project, value)
        return view

    @app.get("/api/songs/{name}/questions/{checkpoint}")
    def get_question(project: Song, checkpoint: str) -> dict:
        found = question(project, checkpoint)
        grid = checkpoints.load_grid(project) if checkpoint == "parts" else None
        return {
            **answer_view(project, checkpoint, found.value),
            "proposal": found.proposal,
            "confirmed": found.confirmed,
            "problem": found.problem,
            "barTimes": [round(float(t), 4) for t in grid.bar_times] if grid else None,
            "notes": songs.accepted_notes(project) if checkpoint == "parts" else None,
        }

    @app.post("/api/songs/{name}/questions/{checkpoint}/change")
    def change(project: Song, checkpoint: str, body: Edit) -> dict:
        """Apply commands to an answer without saving it."""
        found, value = question(project, checkpoint), body.value
        for command in body.commands:
            value = checkpoints.change(project, checkpoint, value, command, found.proposal)
        checkpoints.verify(checkpoint, value, found.proposal)
        return answer_view(project, checkpoint, value)

    @app.post("/api/songs/{name}/questions/{checkpoint}/consequences")
    def consequences(project: Song, checkpoint: str, body: Edit) -> dict:
        """What saving this answer would run again. Nothing is changed."""
        found = question(project, checkpoint)
        checkpoints.verify(checkpoint, body.value, found.proposal)
        done = {name for name, finished in songs.stage_rows(project) if finished}
        again = [] if body.value == found.value else checkpoints.affected(checkpoint)
        again = [name for name in again if name in done]
        mode = song.saved_settings(project)["mode"]
        seconds = songs.seconds_left(project, mode, again, computer.device(wait=False) or "cuda")
        return {
            "stages": [
                {"name": s.name, "title": song.TITLES[s.name], "again": s.name in again}
                for s in song.make_pipeline(project).stages
            ],
            "again": bool(again),
            "seconds": round(seconds),
            "edited": bool([v for v in review.versions(project) if v["id"] != review.GENERATED]),
        }

    @app.put("/api/songs/{name}/questions/{checkpoint}")
    def answer(project: Song, checkpoint: str, body: Edit) -> dict:
        not_running(project)
        found = question(project, checkpoint)
        checkpoints.verify(checkpoint, body.value, found.proposal)
        Decisions(project).set(checkpoint, body.value)
        announce(project.name)
        return songs.summary(project, jobs)

    # --- tab ---

    def has_tab(project: Project) -> None:
        if not (project.stage_dir("arrange") / "score.json").exists():
            raise HTTPException(404, "There is no tab yet.")

    @app.get("/api/songs/{name}/score")
    def score(project: Song) -> dict:
        has_tab(project)
        return review.describe(project)

    @app.get("/api/songs/{name}/versions")
    def versions(project: Song) -> list[dict]:
        return review.versions(project)

    @app.post("/api/songs/{name}/versions")
    def save(project: Song, body: Version) -> dict:
        has_tab(project)
        return {"id": review.save_version(project, body.gp, body.score, body.sync, body.review)}

    @app.get("/api/songs/{name}/versions/{version}")
    def version_data(project: Song, version: str) -> dict | None:
        return review.version_data(project, version)

    @app.get("/api/songs/{name}/versions/{version}/file")
    def version_file(project: Song, version: str) -> FileResponse:
        return FileResponse(
            review.version_file(project, version),
            media_type="application/octet-stream",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/songs/{name}/versions/{version}/export")
    def export_version(project: Song, version: str) -> dict:
        files = review.export_version(project, version)
        return {"folder": shown(project.exports), "files": [f.name for f in files]}

    @app.get("/api/songs/{name}/references")
    def list_references(project: Song) -> list[dict]:
        return [references.summary(r) for r in references.references(project)]

    @app.post("/api/songs/{name}/references")
    def mark_reference(project: Song, body: Mark) -> dict:
        """Bars of the tab open in the studio, saved or not, kept as right."""
        made = references.mark_upload(
            project, body.gp, body.barTimes, body.kinds, body.first, body.last, body.tracks
        )
        return references.summary(made)

    @app.post("/api/songs/{name}/references/import")
    async def import_reference(project: Song, request: Request, filename: str, first_bar: int = 1) -> dict:
        """The body is a Guitar Pro file of the song."""
        folder = workspace / f".upload-{uuid.uuid4().hex}"
        folder.mkdir(parents=True)
        file = folder / re.sub(r"[^A-Za-z0-9 ._()-]", "_", Path(filename.replace("\\", "/")).name)
        try:
            with file.open("wb") as f:
                async for chunk in request.stream():
                    f.write(chunk)
            made = await asyncio.to_thread(references.import_tab, project, file, first_bar)
        finally:
            file.unlink(missing_ok=True)
            folder.rmdir()
        return references.summary(made)

    @app.delete("/api/songs/{name}/references/{number}")
    def remove_reference(project: Song, number: str) -> dict:
        references.remove(project, number)
        return {"removed": number}

    @app.get("/api/songs/{name}/exports/{file}")
    def download(project: Song, file: str) -> FileResponse:
        path = next((p for p in project.exports.glob("*") if p.is_file() and p.name == file), None)
        if path is None or path.name.startswith("."):
            raise HTTPException(404, "This file does not exist.")
        return FileResponse(path, filename=path.name)

    if pages.is_dir():
        app.mount("/", StaticFiles(directory=pages, html=True))
    return app
