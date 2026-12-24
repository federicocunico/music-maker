"""What the admin sees and does: people, everyone's songs, the queue, the computer."""

from __future__ import annotations

import re
import shutil
import time
from collections.abc import Callable
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..config import models_dir
from ..project import InUse, Project
from ..song import KNOWN_STAGES
from ..storage import folder_size
from . import computer
from .accounts import ADMIN
from .door import admin
from .queue import STOP_FIRST, Job, Queue
from .rules import PLACES
from .server import FLOOR, Server

LOG_LINES = 60


class NewUser(BaseModel):
    name: str


class UserChange(BaseModel):
    disabled: bool | None = None
    space: int | None = None


class QueueChange(BaseModel):
    places: int | None = None
    paused: bool | None = None


class Address(BaseModel):
    address: str


def admin_routes(
    server: Server, queue: Queue, remove: Callable[[Project], None], announce: Callable[[Project], None]
) -> APIRouter:
    """``remove`` deletes a song as its owner would, and ``announce`` tells the owner's pages of a change."""
    routes = APIRouter(prefix="/api/admin", dependencies=[Depends(admin)])
    accounts, log = server.accounts, server.log
    processor = computer.Processor()

    def link(secret: str) -> dict:
        """The secret comes after the #, which browsers do not send, so no log holds it."""
        address = server.settings.data["address"]
        return {"link": f"{address}/#/invite/{secret}" if address else None, "secret": secret}

    def open_song(owner: str, name: str) -> Project:
        project = server.find(owner, name) if re.fullmatch(r"[A-Za-z0-9-]+", name) else None
        if project is None:
            raise HTTPException(404, "This song does not exist.")
        return project

    def open_job(number: int) -> Job:
        job = next((j for j in queue.jobs() if j.number == number), None)
        if job is None:
            raise HTTPException(404, "This run is over.")
        return job

    # --- the computer and the queue ---

    @routes.get("/state")
    def state() -> dict:
        """Cheap: the page asks every few seconds."""
        card, (used, total) = computer.card(), computer.memory()
        turns, now = queue.turns(), time.time()
        return {
            "card": card and {"name": card.name, "total": card.total, "used": card.used, "busy": card.busy},
            "memory": {"used": used, "total": total},
            "processor": processor.busy(),
            "places": server.rules.places,
            "choices": list(PLACES),
            "paused": server.rules.paused,
            "queue": [
                {
                    "number": job.number,
                    "user": job.owner,
                    "song": job.project.name,
                    "title": job.project.info["title"],
                    "bars": [job.bars["first"], job.bars["last"]] if job.bars else None,
                    "job": job.as_json(),
                    "step": KNOWN_STAGES[job.stage].title if job.stage in KNOWN_STAGES else None,
                    "startsAt": round(now + turn.starts),
                    "endsAt": round(now + turn.ends),
                }
                for job, turn in turns.items()
            ],
        }

    @routes.post("/queue")
    def change_queue(body: QueueChange) -> dict:
        try:
            server.rules.set(body.places, body.paused)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        if body.places is not None:
            log.add(ADMIN, "set the runs at once", str(body.places))
        if body.paused is not None:
            log.add(ADMIN, "paused the queue" if body.paused else "resumed the queue")
        queue.look_again()
        return {}

    @routes.post("/jobs/{number}/stop")
    def stop(number: int) -> dict:
        job = open_job(number)
        queue.stop(job)
        log.add(ADMIN, "stopped", f"{job.project.info['title']}, of {job.owner}")
        return {}

    @routes.post("/jobs/{number}/start")
    def start(number: int) -> dict:
        """Without waiting for the graphics memory."""
        job = open_job(number)
        queue.start_anyway(job)
        log.add(ADMIN, "started without waiting for memory", f"{job.project.info['title']}, of {job.owner}")
        return {}

    @routes.get("/accuracy")
    def accuracy() -> dict:
        return server.rules.accuracy()

    @routes.get("/log")
    def latest() -> list[dict]:
        return log.latest()

    @routes.put("/address")
    def set_address(body: Address) -> dict:
        given = urlsplit(body.address.strip().rstrip("/"))
        if given.scheme != "https" or not given.hostname or given.path or given.query or given.fragment:
            raise HTTPException(
                422, "The address looks like https://name.example.ts.net, with nothing after."
            )
        with server.settings.changing() as settings:
            settings["address"] = f"https://{given.netloc}"
        log.add(ADMIN, "set the address", given.netloc)
        return {"address": server.settings.data["address"]}

    # --- people and their songs ---

    @routes.get("/people")
    def people() -> dict:
        """Walks every folder: the page asks now and then."""
        disk = shutil.disk_usage(server.workspace)
        found = []
        for name, user in accounts.users().items():
            songs = [describe(project) for project in server.songs(name)]
            # The admin's folder holds everyone's.
            size = sum(s["size"] for s in songs) if name == ADMIN else folder_size(server.library(name))
            found.append(
                {
                    "name": name,
                    **user,
                    "songs": songs,
                    "size": size,
                    "over": server.is_full(name, size),
                    "results": sum(s["results"] for s in songs),
                }
            )
        return {
            "disk": {"free": disk.free, "total": disk.total, "floor": FLOOR},
            "models": folder_size(models_dir()),
            "address": server.settings.data["address"],
            "adminFromElsewhere": accounts.admin_from_elsewhere(),
            "people": found,
        }

    def describe(project: Project) -> dict:
        job, said = queue.of(project), project.root / "run.log"
        choices = [project.root / name for name in ("settings.json", "decisions.json", "edits", "exports")]
        return {
            "id": project.name,
            "title": project.info["title"],
            "size": folder_size(project.root),
            "results": folder_size(project.root / "stages"),
            "changed": round(max(f.stat().st_mtime for f in (project.root, *choices) if f.exists())),
            "failed": bool(job and job.state == "failed"),
            "log": said.exists() and said.stat().st_size > 0,
            "busy": queue.busy(project),
        }

    @routes.post("/users")
    def add(body: NewUser) -> dict:
        secret = accounts.add(body.name)
        log.add(ADMIN, "added", body.name.strip().lower())
        return link(secret)

    @routes.post("/users/{name}/invitation")
    def invite(name: str) -> dict:
        secret = accounts.invite(name)
        log.add(ADMIN, "made a new invitation for", name)
        return link(secret)

    @routes.patch("/users/{name}")
    def change(name: str, body: UserChange) -> dict:
        if body.space is not None:
            accounts.allow(name, body.space)
            log.add(ADMIN, "set the space", f"{body.space / 1e9:.0f} GB for {name}")
        if body.disabled is not None:
            accounts.disable(name, body.disabled)
            if body.disabled:
                stop_all(name)
            log.add(ADMIN, "disabled" if body.disabled else "enabled", name)
        return {}

    @routes.delete("/users/{name}")
    def delete(name: str) -> dict:
        accounts.disable(name, True)  # so nothing new begins, not even another download
        stop_all(name)
        songs, library = server.songs(name), server.library(name)
        if library.exists():
            try:
                Project(library).delete()
            except InUse:
                log.add(ADMIN, "disabled", name)
                raise InUse(f"{name} is disabled, but not deleted yet.") from None
        for project in songs:
            queue.forget(project)
        accounts.delete(name)
        log.add(ADMIN, "deleted, with every song", name)
        return {}

    def stop_all(name: str) -> None:
        for job in queue.jobs():
            if job.owner == name:
                queue.stop(job)

    @routes.delete("/songs/{owner}/{name}")
    def delete_song(owner: str, name: str) -> dict:
        project = open_song(owner, name)
        title = project.info["title"]
        remove(project)
        log.add(ADMIN, "deleted the song", f"{title}, of {owner}")
        return {}

    @routes.delete("/songs/{owner}/{name}/results")
    def free(owner: str, name: str) -> dict:
        """The recording, the choices, the edited and the exported tabs stay."""
        project = open_song(owner, name)
        if queue.busy(project):
            raise HTTPException(409, STOP_FIRST)
        project.free()
        announce(project)
        log.add(ADMIN, "freed the intermediate results", f"{project.info['title']}, of {owner}")
        return {}

    @routes.get("/songs/{owner}/{name}/log")
    def run_log(owner: str, name: str) -> dict:
        project, job = open_song(owner, name), None
        job = queue.of(project)
        file = project.root / "run.log"
        text = file.read_text(encoding="utf-8", errors="replace") if file.exists() else ""
        return {"error": job.error if job else None, "lines": text.splitlines()[-LOG_LINES:]}

    return routes
