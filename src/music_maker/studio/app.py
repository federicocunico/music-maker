"""The HTTP interface of the studio: what is asked about one's own songs.

``door`` decides who is asking; people and the admin's page are in ``account_routes`` and ``admin_routes``.
"""

import asyncio
import json
import logging
import re
import sys
import threading
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, NonNegativeInt
from starlette.background import BackgroundTask

from .. import checkpoints, doctor, settings, song, stems, suggest, timing, youtube
from ..config import REPO, shown
from ..edits import EditError
from ..evaluation import reference as references
from ..pipeline import Decisions
from ..project import (
    AUDIO_SUFFIXES,
    ImportFailed,
    InUse,
    Project,
    file_name,
    import_sheet,
    import_song,
    is_picture_file,
    is_sheet_file,
    list_projects,
    remove_deleted,
    supported,
)
from ..refine import retry
from ..stages.export import ExportFailed
from ..stages.lineup import NAMES
from ..storage import fingerprint, remove_tree
from ..types import KINDS, TUNINGS
from . import bundle, computer, listening, review, songs, strip
from .account_routes import about, account_routes
from .accounts import Refused
from .admin_routes import admin_routes
from .door import COOKIE, Guard, Viewer, is_remote, nothing, viewer, without_folders
from .queue import STOP_FIRST, Job, Queue, Turn, way_of
from .server import Server

WORKER = (sys.executable, "-m", "music_maker.studio.worker")
PAGES = REPO / "web" / "dist"
PAGES_OPEN = 6  # pages of one user that may listen for changes
BARS_AGAIN = 2  # requests to transcribe bars again that one user may have open
SHEET_PAGES = 100  # of a sheet that comes from elsewhere
MOST_PICTURES = 500  # sent together as one sheet
NO_PAGE = "This song has no such page."
Finite = Annotated[float, Query(allow_inf_nan=False)]
FETCH_WITHIN = 15 * 60  # seconds a prepared download is kept
UNEXPECTED = "Something went wrong. The admin can read the details."
log = logging.getLogger(__name__)


class RunOptions(BaseModel):
    """Choices of settings.Settings. One left out keeps what the song has."""

    mode: str | None = None
    auto: bool | None = None
    lead_rhythm: bool | None = None
    harmony: bool | None = None
    voicing: str | None = None
    lighter: bool | None = None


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
    """One open page: the songs it has not heard about yet, by their folder."""

    def __init__(self, who: Viewer):
        self.who = who
        self.songs: set[Path] = set()
        self.wake = asyncio.Event()

    def tell(self, song: Path) -> None:
        self.songs.add(song)
        self.wake.set()

    async def next(self) -> set[Path]:
        await self.wake.wait()
        self.wake.clear()
        songs, self.songs = self.songs, set()
        return songs


async def receive(request: Request, files: Sequence[Path], sizes: Sequence[int] | None) -> None:
    """Write the body into these files: so many bytes into each, or everything into the only one."""
    body, rest = request.stream(), b""
    for number, file in enumerate(files):
        file.parent.mkdir(parents=True)
        left = sizes[number] if sizes else sys.maxsize
        with file.open("wb") as f:
            while left:
                if not rest and (rest := await anext(body, None)) is None:
                    if sizes:
                        raise HTTPException(400, "The pictures did not arrive whole. Add them again.")
                    return
                f.write(rest[:left])
                rest, left = rest[left:], left - min(left, len(rest))


def answer_in_lines(
    lines: asyncio.Queue[dict], result: str, gone: Callable[[], None] = lambda: None
) -> StreamingResponse:
    """One JSON object on each line, until one with the ``result`` or, in ``detail``, why there is
    none. ``gone`` is called when the page stopped waiting before, or there was no result."""

    async def stream() -> AsyncIterator[str]:
        line: dict = {}
        try:
            while result not in line and "detail" not in line:
                try:
                    line = await asyncio.wait_for(lines.get(), 15)
                    yield json.dumps(line) + "\n"
                except TimeoutError:
                    yield "\n"  # a connection that says nothing may be closed on the way
        finally:
            if result not in line:
                gone()

    return StreamingResponse(
        stream(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"}
    )


def create_app(
    workspace: Path, worker: Sequence[str] = WORKER, pages: Path = PAGES, server: Server | None = None
) -> FastAPI:
    """The studio of one person, or of everyone the ``server`` knows."""
    listeners: set[Listener] = set()
    loop: asyncio.AbstractEventLoop | None = None

    def announce(project: Project) -> None:
        """Tell the pages of the song's owner. Called from any thread."""
        if loop and not loop.is_closed():
            for listener in list(listeners):
                if listener.who.library == project.root.parent:
                    loop.call_soon_threadsafe(listener.tell, project.root)

    def look_again(name: str) -> None:
        """Sessions of a user ended: the pages that listen with one of them must hear no more."""
        if loop and not loop.is_closed():
            for listener in list(listeners):
                if listener.who.name == name:
                    loop.call_soon_threadsafe(listener.wake.set)

    if server:
        server.accounts.ended = look_again

    # Pages waiting for bars transcribed again: what to tell them.
    hearing: dict[Job, Callable[[Job], None]] = {}

    def moved(job: Job) -> None:
        if job.bars is None:
            announce(job.project)
        elif tell := hearing.get(job):
            tell(job)

    times = timing.Times(workspace / timing.FILE)
    queue = Queue(worker, times, moved, server.rules, server.find) if server else Queue(worker, times, moved)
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
        await asyncio.to_thread(queue.close)

    app = FastAPI(
        title="Music Maker Studio", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.state.queue = queue
    app.add_middleware(Guard, workspace=workspace, server=server)

    def refused(request: Request, error: Exception) -> JSONResponse:
        if error.__cause__:  # what the message leaves out, because it says nothing to a user
            log.warning("%s", error, exc_info=error)
        said = without_folders(str(error)) if is_remote(request) else str(error)
        return JSONResponse({"detail": said}, status_code=getattr(error, "status", 422))

    for kind in (
        ImportFailed,
        InUse,
        EditError,
        review.VersionError,
        ExportFailed,
        references.ReferenceProblem,
        retry.RetryProblem,
        settings.SettingsError,
        strip.NotDrawn,
        Refused,
    ):
        app.add_exception_handler(kind, refused)

    Who = Annotated[Viewer, Depends(viewer)]

    def open_song(name: str, who: Who) -> Project:
        """A song of someone else is as one that does not exist."""
        if not re.fullmatch(r"[A-Za-z0-9-]+", name) or not (who.library / name / "project.json").is_file():
            raise HTTPException(404, "This song does not exist.")
        return Project(who.library / name)

    Song = Annotated[Project, Depends(open_song)]

    def open_recording(project: Song) -> Project:
        if not project.has_sound:
            raise HTTPException(409, "This song was made from a sheet, so it has no recording.")
        return project

    # For what is heard, or measured against what is heard.
    Recording = Annotated[Project, Depends(open_recording)]

    def show(project: Project, who: Viewer, turns: dict[Job, Turn] | None = None) -> dict:
        found, job = songs.summary(project, queue, turns), queue.of(project)
        if who.remote and found["job"] and found["job"]["error"]:
            unexpected = job.unexpected
            found["job"]["error"] = UNEXPECTED if unexpected else without_folders(found["job"]["error"])
        return found

    def note(who: Viewer, what: str, about: str) -> None:
        if server:
            server.log.add(who.name, what, about)

    def failed(who: Viewer, what: str, error: Exception) -> str:
        """For an answer that has begun, which is the only place left to report it."""
        log.exception(what)
        note(who, "met an error", f"{what}: {error}")
        return UNEXPECTED if who.remote else f"{what}: {error}"

    def check_space(who: Who) -> None:
        if server:
            server.check_space(who)

    Space = Depends(check_space)

    async def begin_long(who: Viewer) -> Callable[[], None]:
        """Wait for a turn of the server's own long work; what is returned gives it back."""
        return await server.long.enter(who.name) if who.remote else nothing

    async def long_work(who: Who) -> AsyncIterator[None]:
        leave = await begin_long(who)
        try:
            yield
        finally:
            leave()

    async def short_work(who: Who) -> AsyncIterator[None]:
        leave = await server.short.enter(who.name) if who.remote else nothing
        try:
            yield
        finally:
            leave()

    async def sound_work(who: Who) -> AsyncIterator[None]:
        leave = await server.sound.enter(who.name) if who.remote else nothing
        try:
            yield
        finally:
            leave()

    Long, Short = Depends(long_work), Depends(short_work)

    @app.get("/api/me")
    def me(request: Request) -> dict:
        return about(request, server)

    def question(project: Project, checkpoint: str) -> checkpoints.Question:
        asks = checkpoint in song.checkpoints_of(project)
        found = checkpoints.load(project, checkpoint) if asks else None
        if found is None:
            raise HTTPException(404, "This question has not been reached yet.")
        return found

    def not_running(project: Project) -> None:
        job = queue.of(project)
        if job and job.active:
            raise HTTPException(409, STOP_FIRST)

    # --- songs ---

    @app.get("/api/songs")
    def all_songs(who: Who) -> list[dict]:
        turns = queue.turns()
        return [show(p, who, turns) for p in list_projects(who.library)]

    @app.get("/api/computer")
    def this_computer() -> dict:
        """What a run will cost here. The first answer takes seconds; the page does not wait for it."""
        found = computer.device()
        lent = computer.lent_memory()
        suggested = suggest.suggest(found, doctor.memory_gb(), lent and lent / 2**30)
        return {
            "device": found,
            "lengths": timing.lengths(found),
            "lighter": timing.lengths(found, settings.LIGHTER),
            "suggested": suggested and asdict(suggested),
        }

    @app.get("/api/kinds")
    def kinds() -> dict:
        return {
            "kinds": [
                {
                    "id": k.name,
                    "name": NAMES[k.name],
                    "stem": stems.of_kind(k.name),
                    "program": k.program,
                }
                for k in KINDS.values()
            ],
            "tunings": [{"name": n, "kind": k, "strings": s} for n, (k, s) in TUNINGS.items()],
        }

    @app.post("/api/songs", dependencies=[Space])
    async def add_song(
        request: Request,
        who: Who,
        filename: Annotated[list[str], Query(min_length=1, max_length=MOST_PICTURES)],
        size: Annotated[list[NonNegativeInt] | None, Query()] = None,
    ) -> dict:
        """The body is the file itself, a recording or a sheet. Its name says which, and gives the title.

        The pictures of one sheet come one after the other, each with its ``filename`` and its ``size``.
        """
        names = [file_name(name) for name in filename]
        sheet = is_sheet_file(names[0])
        if not sheet and Path(names[0]).suffix.lower() not in AUDIO_SUFFIXES:
            raise ImportFailed(f"{names[0]} is not a supported recording. Use {supported()}.")
        if len(names) > 1 and not all(map(is_picture_file, names)):
            raise ImportFailed("Only PNG and JPEG pictures, the pages of one sheet, are added together.")
        if len(names) > 1 and len(size or []) != len(names):
            raise HTTPException(422, "Each picture needs its size.")
        folder = who.library / f".upload-{uuid.uuid4().hex}"
        # Each in a folder of its own, because two may have the same name.
        files = [folder / str(number) / name for number, name in enumerate(names)]
        try:
            await receive(request, files, size if len(names) > 1 else None)
            leave = await begin_long(who)
            try:
                make, most = (import_sheet, SHEET_PAGES) if sheet else (import_song, youtube.MAX_SECONDS)
                given = files if len(files) > 1 else files[0]
                project = await asyncio.to_thread(make, given, who.library, most if who.remote else None)
            finally:
                leave()
        finally:
            await asyncio.to_thread(remove_tree, folder)
        note(who, "added", project.info["title"])
        return await asyncio.to_thread(show, project, who)

    @app.post("/api/links", dependencies=[Space])
    async def add_link(body: Link, who: Who) -> StreamingResponse:
        """A song from a YouTube link: lines of JSON with the progress, then the song or why not."""
        lines: asyncio.Queue[dict] = asyncio.Queue()
        running = asyncio.get_running_loop()

        def progress(fraction: float) -> None:
            if closing.is_set():
                raise ImportFailed("The studio is closing.")
            running.call_soon_threadsafe(lines.put_nowait, {"fraction": fraction})

        async def fetch() -> None:
            try:
                project = await asyncio.to_thread(
                    youtube.import_link, body.url, who.library, progress=progress
                )
                note(who, "added", project.info["title"])
                last = {"song": await asyncio.to_thread(show, project, who)}
                announce(project)
            except ImportFailed as e:
                last = {"detail": without_folders(str(e)) if who.remote else str(e)}
            except Exception as e:
                last = {"detail": failed(who, "The link could not be added", e)}
            finally:
                leave()
            lines.put_nowait(last)

        leave = await begin_long(who)
        # Not tied to the answer: the download goes on, and its song is kept, if the page closes.
        task = asyncio.create_task(fetch())
        downloads.add(task)
        task.add_done_callback(downloads.discard)

        return answer_in_lines(lines, "song")

    @app.post("/api/songs/{name}/downloads", dependencies=[Space])
    async def prepare_download(project: Recording, who: Who, body: Download) -> StreamingResponse:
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
                asyncio.get_running_loop().call_later(FETCH_WITHIN, drop, token)
                last = {"file": f"/api/songs/{project.name}/downloads/{token}"}
            except bundle.Cancelled:
                return
            except bundle.Failed as e:
                last = {"detail": without_folders(str(e)) if who.remote else str(e)}
            except Exception as e:
                last = {"detail": failed(who, "The file could not be made", e)}
            finally:
                leave()
            lines.put_nowait(last)

        leave = await begin_long(who)
        task = asyncio.create_task(build())
        downloads.add(task)
        task.add_done_callback(downloads.discard)

        return answer_in_lines(lines, "file", stop.set)

    def drop(token: str) -> None:
        """Nobody fetched it."""
        if path := made.pop(token, None):
            threading.Thread(target=remove_tree, args=(path.parent,), daemon=True).start()

    @app.get("/api/songs/{name}/downloads/{token}")
    def fetch_download(project: Recording, token: str) -> FileResponse:
        path = made.get(token)
        mine = path is not None and path.parent.parent == project.root.parent
        if not mine or made.pop(token, None) is None:
            raise HTTPException(404, "This file does not exist any more.")
        return FileResponse(path, filename=path.name, background=BackgroundTask(remove_tree, path.parent))

    @app.get("/api/songs/{name}")
    def one_song(project: Song, who: Who) -> dict:
        exports = sorted(f.name for f in project.exports.glob("*") if f.is_file() and f.name[0] != ".")
        return {**show(project, who), "stems": songs.stems(project), "exports": exports}

    @app.post("/api/songs/{name}/run", dependencies=[Space])
    def run(project: Song, who: Who, options: RunOptions) -> dict:
        settings.check("mode", options.mode)
        settings.check("voicing", options.voicing)
        job = queue.of(project)
        if not (job and job.active):
            song.before_a_change(project)
            settings.configure(project, **options.model_dump())
            note(who, "started", project.info["title"])
        queue.run(project, who.name)
        return show(project, who)

    @app.post("/api/songs/{name}/stop")
    def stop(project: Song, who: Who) -> dict:
        queue.stop(queue.of(project))
        note(who, "stopped", project.info["title"])
        return show(project, who)

    @app.get("/api/events")
    async def events(request: Request, who: Who) -> StreamingResponse:
        """The names of songs whose state changed."""
        if who.remote and sum(o.who.name == who.name and o.who.remote for o in listeners) >= PAGES_OPEN:
            raise HTTPException(429, "Too many pages of the studio are open. Close some.")
        listener = Listener(who)
        listeners.add(listener)

        def still_in() -> bool:
            return not who.remote or server.accounts.who(request.cookies.get(COOKIE)) == who.name

        async def stream() -> AsyncIterator[str]:
            try:
                yield ": connected\n\n"
                while not await request.is_disconnected():
                    try:
                        changed = await asyncio.wait_for(listener.next(), 15)
                        if not still_in():
                            break
                        if changed:
                            yield f"data: {json.dumps(sorted(root.name for root in changed))}\n\n"
                    except TimeoutError:
                        if not still_in():
                            break
                        yield ": still here\n\n"
            finally:
                listeners.discard(listener)

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    # --- the sheet ---

    # Before the next one, which would take "line" for a page.
    @app.get("/api/songs/{name}/sheet/line", dependencies=[Short])
    def first_line(request: Request, project: Song, width: int = 1400) -> Response:
        """The first line of the sheet, for the list of songs."""
        if project.has_sound:
            raise HTTPException(404, NO_PAGE)
        return picture(request, project, *songs.first_line(project), width)

    @app.get("/api/songs/{name}/sheet/{page}", dependencies=[Short])
    def sheet_strip(
        request: Request,
        project: Song,
        page: int,
        top: Finite = 0,
        bottom: Finite | None = None,
        width: int = 1400,
    ) -> Response:
        """A page of the sheet, or what is between two heights of it, in points from its top, as a PNG."""
        if project.has_sound or not 1 <= page <= project.info["pages"]:
            raise HTTPException(404, NO_PAGE)
        if bottom is not None and bottom <= top:
            raise HTTPException(422, "The strip must end below where it starts.")
        return picture(request, project, page, top, bottom, width)

    def picture(
        request: Request, project: Project, page: int, top: float, bottom: float | None, width: int
    ) -> Response:
        # Kept by the browser, which asks every time whether it still may: another sheet can have the same name.
        tag = f'"{fingerprint([project.info["sha256"], page, top, bottom, width])[:32]}"'
        kept = {"ETag": tag, "Cache-Control": "private, no-cache"}
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers=kept)
        drawn = strip.draw(project.sheet, page, top, bottom, width)
        return Response(drawn, media_type=strip.KIND, headers=kept)

    # --- sound ---

    @app.get("/api/songs/{name}/audio/{stem}")
    def audio(request: Request, project: Recording, who: Who, stem: str) -> Response:
        return recording(request, who, songs.audio_file(project, stem), "audio/wav")

    @app.get("/api/songs/{name}/listen/{stem}", dependencies=[Depends(sound_work)])
    def compressed(request: Request, project: Recording, who: Who, stem: str) -> Response:
        """The same recording, small enough to be sent far."""
        try:
            return recording(request, who, listening.compressed(project, stem), listening.KIND)
        except listening.NotCompressed as e:
            raise HTTPException(501, str(e)) from None  # the page asks for the original instead

    def recording(request: Request, who: Viewer, file: Path | None, kind: str) -> Response:
        if file is None:
            raise HTTPException(404, "This recording does not exist.")
        if not who.remote:
            return FileResponse(file, media_type=kind)
        # Kept by the browser, which asks every time whether it still may.
        found = FileResponse(
            file, media_type=kind, stat_result=file.stat(), headers={"Cache-Control": "private, no-cache"}
        )
        if request.headers.get("if-none-match") == found.headers["etag"]:
            same = {name: found.headers[name] for name in ("etag", "cache-control")}
            return Response(status_code=304, headers=same)
        return found

    def remove_song(project: Project) -> None:
        queue.stop_all(project)  # also bars being transcribed again, which read the song's files
        project.delete()
        queue.forget(project)
        announce(project)

    @app.delete("/api/songs/{name}")
    def delete_song(project: Song, who: Who) -> dict:
        not_running(project)
        title = project.info["title"]
        remove_song(project)
        note(who, "deleted", title)
        return {"deleted": project.name}

    @app.post("/api/songs/{name}/retry")
    async def transcribe_again(project: Recording, who: Who, body: Retry) -> StreamingResponse:
        """Lines of JSON with the progress, then the notes or why not. Gives up when the page does."""
        has_tab(project)
        if songs.audio_file(project, body.source) is None:
            raise HTTPException(404, "This recording does not exist.")
        retry.check(project, body.first, body.last, body.kinds)
        lines: asyncio.Queue[dict] = asyncio.Queue()
        running = asyncio.get_running_loop()

        def tell(job: Job) -> None:
            if not job.active:
                hearing.pop(job, None)
            if job.state == "finished":
                line = {"notes": job.notes}
            elif job.active:
                line = {"fraction": job.fraction, "job": job.as_json()}
            else:
                line = {"detail": job.error or "The bars were not transcribed: the run was stopped."}
                if who.remote:
                    line["detail"] = UNEXPECTED if job.unexpected else without_folders(line["detail"])
            running.call_soon_threadsafe(lines.put_nowait, line)

        most = BARS_AGAIN if who.remote else None
        job = await asyncio.to_thread(queue.transcribe, project, body.model_dump(), who.name, most)
        if job is None:
            raise HTTPException(429, "Other bars of yours are still being transcribed. Wait for them.")
        hearing[job] = tell
        tell(job)  # what happened before anyone listened

        def gone() -> None:
            hearing.pop(job, None)
            threading.Thread(target=queue.stop, args=(job,), daemon=True).start()

        return answer_in_lines(lines, "notes", gone)

    @app.get("/api/songs/{name}/peaks/{stem}", dependencies=[Short])
    def peaks(project: Recording, stem: str, start: Finite = 0, end: Finite | None = None, points: int = 800):
        file = songs.audio_file(project, stem)
        if file is None:
            raise HTTPException(404, "This recording does not exist.")
        return songs.peaks(file, start, end, min(max(points, 1), 4000))

    # --- questions ---

    def answer_view(project: Project, checkpoint: str, value: dict) -> dict:
        view = {"value": value}
        if checkpoint == "rhythm":
            view["beats"] = [round(float(b), 4) for b in checkpoints.rhythm_grid(project, value).beats]
        elif checkpoint != "tracks":
            view["heard"] = stems.heard_on(value["parts"], value.get("operations", ()))
        if checkpoint == "parts":
            view["owners"] = songs.owners(project, value)
        return view

    @app.get("/api/songs/{name}/questions/{checkpoint}")
    def get_question(project: Song, checkpoint: str) -> dict:
        found = question(project, checkpoint)
        grid = checkpoints.load_grid(project) if checkpoint == "parts" else None
        look_at = review.sheet_question(project, found.proposal) if checkpoint == "tracks" else {}
        return {
            **answer_view(project, checkpoint, found.value),
            "proposal": found.proposal,
            "confirmed": found.confirmed,
            "problem": found.problem,
            "barTimes": [round(float(t), 4) for t in grid.bar_times] if grid else None,
            "notes": songs.accepted_notes(project) if checkpoint == "parts" else None,
            **look_at,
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
        """What the next run would do with this answer. Nothing is changed.

        Whether a later answer still fits is known only when its question is made again, so for
        those the page says that they may be asked again.
        """
        found = question(project, checkpoint)
        checkpoints.verify(checkpoint, body.value, found.proposal)
        pipeline, chosen = song.make_pipeline(project), settings.load(project)
        answers = {**Decisions(project).all(), checkpoint: body.value}
        steps, after = pipeline.steps(), pipeline.steps(answers)
        alone = song.goes_alone(chosen, steps)
        until, _ = pipeline.ahead(alone, after)
        way = way_of(chosen, None, not project.has_sound, project.pictures)
        seconds = queue.times.left(way, project.length, until)
        return {
            "stages": [
                {
                    "name": then.stage.name,
                    "title": then.stage.title,
                    "again": not then.done,
                    "asks": bool(then.stage.checkpoint) and not then.done and not alone,
                }
                for then in after
            ],
            # Work already done is lost, so the page asks first.
            "again": any(now.done and not then.done for now, then in zip(steps, after, strict=True)),
            "seconds": round(seconds),
            "edited": bool([v for v in review.versions(project) if v["id"] != review.GENERATED]),
        }

    @app.put("/api/songs/{name}/questions/{checkpoint}")
    def answer(project: Song, who: Who, checkpoint: str, body: Edit) -> dict:
        not_running(project)
        found = question(project, checkpoint)
        checkpoints.verify(checkpoint, body.value, found.proposal)
        song.before_a_change(project)
        Decisions(project).set(checkpoint, body.value)
        announce(project)
        return show(project, who)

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

    @app.post("/api/songs/{name}/versions", dependencies=[Space])
    def save(project: Song, body: Version) -> dict:
        """Also when the tab it was made from is gone: the page may have been open since before."""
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

    @app.post("/api/songs/{name}/versions/{version}/export", dependencies=[Space, Long])
    def export_version(project: Song, who: Who, version: str) -> dict:
        files = review.export_version(project, version)
        return {"folder": None if who.remote else shown(project.exports), "files": [f.name for f in files]}

    @app.get("/api/songs/{name}/references")
    def list_references(project: Recording) -> list[dict]:
        return [references.summary(r) for r in references.references(project)]

    @app.post("/api/songs/{name}/references", dependencies=[Space, Short])
    def mark_reference(project: Recording, body: Mark) -> dict:
        """Bars of the tab open in the studio, saved or not, kept as right."""
        made = references.mark_upload(
            project, body.gp, body.barTimes, body.kinds, body.first, body.last, body.tracks
        )
        return references.summary(made)

    @app.post("/api/songs/{name}/references/import", dependencies=[Space])
    async def import_reference(
        project: Recording, who: Who, request: Request, filename: str, first_bar: int = 1
    ) -> dict:
        """The body is a Guitar Pro file of the song."""
        folder = who.library / f".upload-{uuid.uuid4().hex}"
        folder.mkdir(parents=True)
        file = folder / file_name(filename)
        try:
            with file.open("wb") as f:
                async for chunk in request.stream():
                    f.write(chunk)
            leave = await begin_long(who)
            try:
                made = await asyncio.to_thread(references.import_tab, project, file, first_bar)
            finally:
                leave()
        finally:
            await asyncio.to_thread(remove_tree, folder)
        return references.summary(made)

    @app.delete("/api/songs/{name}/references/{number}")
    def remove_reference(project: Recording, number: str) -> dict:
        references.remove(project, number)
        return {"removed": number}

    @app.get("/api/songs/{name}/exports/{file}")
    def download(project: Song, file: str) -> FileResponse:
        path = next((p for p in project.exports.glob("*") if p.is_file() and p.name == file), None)
        if path is None or path.name.startswith("."):
            raise HTTPException(404, "This file does not exist.")
        return FileResponse(path, filename=path.name)

    if server:
        app.include_router(account_routes(server))
        app.include_router(admin_routes(server, queue, remove_song, announce))
    if pages.is_dir():
        app.mount("/", StaticFiles(directory=pages, html=True))
    return app
