"""Command line: run songs, answer checkpoints, check the computer."""

from __future__ import annotations

import os
import sys
import time
import warnings
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn, TimeRemainingColumn
from rich.table import Table

from .config import MODES, in_container, keep_no_memory, shown, workspace_dir
from .project import (
    ImportFailed,
    Project,
    find_project,
    import_sheet,
    is_picture_file,
    is_sheet_file,
    known_project,
    list_projects,
)
from .storage import read_json, remove_tree

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    help="Turn a recording or a sheet into a Guitar Pro tab.",
)
console = Console(highlight=False)
DOUBTS_SHOWN = 20  # of a sheet, in the terminal
WRONG_SHOWN = 40  # bars of a folder of sheets that is measured

Song = Annotated[
    str,
    typer.Argument(help="An audio file, a sheet as PDF or picture, or the name of a song already imported."),
]


def main() -> None:
    keep_no_memory()
    os.environ.setdefault("TQDM_DISABLE", "1")  # progress is shown here, not by the libraries
    warnings.filterwarnings("ignore")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    app()


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def fail(message: str) -> typer.Exit:
    console.print(f"[red]{escape(message)}[/]")
    return typer.Exit(1)


def open_song(*song: str) -> Project:
    """The song of a name or a file, or that of several pictures."""
    try:
        if len(song) > 1:
            return import_sheet([Path(picture) for picture in song], workspace_dir())
        return find_project(song[0], workspace_dir())
    except ImportFailed as e:
        raise fail(str(e)) from None


def download(url: str) -> Project:
    """Import the song behind a YouTube link, showing how far the download is."""
    from . import youtube

    if not console.is_terminal:
        console.print("Downloading...")
    columns = [TextColumn("{task.description:<32}"), BarColumn(24), TextColumn("{task.percentage:>3.0f}%")]
    try:
        with Progress(*columns, TimeElapsedColumn(), console=console, transient=True) as bars:
            task = bars.add_task("Downloading", total=1)
            return youtube.import_link(url, workspace_dir(), lambda f: bars.update(task, completed=f))
    except ImportFailed as e:
        raise fail(str(e)) from None


@app.command()
def run(
    songs: Annotated[
        list[str],
        typer.Argument(
            metavar="SONG",
            help="An audio file, an MP4 video, a YouTube link, a sheet as PDF, PNG or JPEG, or the name of a "
            "song already imported. Several pictures are the pages of one sheet.",
        ),
    ],
    auto: Annotated[bool, typer.Option("--auto", help="Accept every proposal without asking.")] = False,
    mode: Annotated[
        str | None, typer.Option(help="quality (default, most accurate) or fast (one pass).")
    ] = None,
    fallback: Annotated[
        bool | None,
        typer.Option(
            "--fallback/--no-fallback", help="Use the freely downloadable models instead of MuScriptor."
        ),
    ] = None,
    lighter: Annotated[
        bool | None,
        typer.Option(
            "--lighter/--no-lighter",
            help="Use MuScriptor medium instead of large: the same instruments, with less memory and time.",
        ),
    ] = None,
    harmony: Annotated[
        bool | None,
        typer.Option(
            "--harmony/--no-harmony",
            help="Experimental: add a track with the chords. Kept for later runs of the song.",
        ),
    ] = None,
    voicing: Annotated[
        str | None,
        typer.Option(help="Chord shapes of the harmony track: jazz (default) or standard (open and barre)."),
    ] = None,
) -> None:
    """Turn a song into a tab, asking you to confirm what is uncertain."""
    from . import doctor, settings, youtube

    try:
        settings.check("mode", mode)
        settings.check("voicing", voicing)
    except settings.SettingsError as e:
        raise fail(str(e)) from None
    song = songs[0]
    if len(songs) > 1 and not all(map(is_picture_file, songs)):
        raise fail("One song at a time. Only PNG and JPEG pictures, the pages of one sheet, go together.")
    sheet = from_sheet(song)
    for check in [doctor.check_node] if sheet else [doctor.check_ffmpeg, doctor.check_node]:
        if (found := check()).state == "problem":
            raise fail(f"{found.name}: {found.detail}. {found.fix}")
    if fallback and lighter:
        raise fail("Choose either --lighter or --fallback, not both.")
    if sheet and any(choice is not None for choice in (mode, fallback, lighter, harmony, voicing)):
        raise fail("A sheet is read, not heard: of the options only --auto is for it.")
    project = download(song) if youtube.is_link(song) else open_song(*songs)
    console.print(f"[bold]{escape(project.info['title'])}[/]  {shown(project.root)}", soft_wrap=True)
    if sheet:
        if pictures := project.info.get("pictures"):
            console.print(f"Read as pictures: {len(pictures)} of {project.info['pages']} pages.")
        settings.configure(project, auto=auto)
        advance(project, auto)
        return
    # Always the most accurate way unless this run asks otherwise.
    settings.configure(
        project,
        auto=auto,
        mode=mode or MODES[0],
        fallback=bool(fallback),
        lighter=bool(lighter),
        harmony=harmony,
        voicing=voicing,
    )
    advance(project, auto)


def from_sheet(song: str) -> bool:
    """Whether this song is made from a sheet, or would be: asked before it is imported."""
    known = known_project(song, workspace_dir())
    return not known.has_sound if known else is_sheet_file(song)


def run_again(project: Project) -> str:
    """The command that continues a song the way it was made: `run` alone goes back to the most accurate."""
    from .settings import load

    chosen = load(project)
    mode = "" if chosen.mode == MODES[0] else f" --mode {chosen.mode}"
    models = " --fallback" if chosen.fallback else " --lighter" if chosen.lighter else ""
    rest = models + (" --auto" if chosen.auto else "")
    return f"music-maker run {project.name}{mode}{rest}"


def advance(project: Project, auto: bool = False) -> None:
    """Run as far as possible, asking at checkpoints when there is someone to ask."""
    from . import settings
    from .pipeline import Decisions
    from .song import to_run
    from .stages.export import publish
    from .studio.worker import explain, out_of_memory

    started = time.monotonic()
    while True:
        try:
            pipeline = to_run(project)
            if project.has_sound:
                if pipeline.settings["engine"] == "fallback":
                    announce_fallback(project)
                announce_cost(project, pipeline)
            with progress() as on_event:
                pipeline.on_event = on_event
                outcome = pipeline.run(auto=auto)
        except Exception as e:
            if (known := explain(e)) is None:
                raise
            if out_of_memory(e) and project.has_sound and settings.load(project).models == settings.LARGE:
                known += " If it happens again, add --lighter for a model that needs less."
            raise fail(known) from None
        if outcome.waiting_for is None:
            break
        if not interactive():
            console.print(f"\nWaiting for you to confirm the {outcome.waiting_for}.")
            show(project, outcome.waiting_for, outcome.proposal["value"], outcome.proposal, outcome.problem)
            console.print(
                f'Change it with `music-maker decide {project.name} {outcome.waiting_for} "COMMAND"`, accept it with'
            )
            console.print(
                f"`music-maker decide {project.name} {outcome.waiting_for} ok`, or use `{run_again(project)} --auto`."
            )
            return
        value = ask(
            project, outcome.waiting_for, outcome.proposal["value"], outcome.proposal, outcome.problem
        )
        if value is None:
            console.print(f"Stopped. Your choices are saved; continue with `{run_again(project)}`.")
            return
        Decisions(project).set(outcome.waiting_for, value)
    if not outcome.ran:
        console.print("Nothing changed: every step was reused.")
    files = publish(project)
    summary(project, files, outcome.accepted, time.monotonic() - started)


_announced: set[str | tuple[str, str]] = set()


def announce_fallback(project: Project) -> None:
    from .models import registry

    if project.name in _announced:
        return
    _announced.add(project.name)
    usable, reason = registry.muscriptor_access()
    if not usable:
        console.print(f"[yellow]MuScriptor is not available ({reason}).[/]")
    console.print(
        "[yellow]Using the fallback models: only guitar, bass, piano and drums can be transcribed.[/]"
    )


def announce_cost(project: Project, pipeline) -> None:
    """Say what a run costs where it takes long, and which models suit this computer, before it
    starts. It changes nothing by itself."""
    from . import suggest, timing
    from .models.registry import device
    from .settings import LARGE, LIGHTER, SIMPLE

    steps = pipeline.steps()
    pending = [step.stage.name for step in steps if not step.done]
    if not pending or (project.name, "cost") in _announced:
        return
    _announced.add((project.name, "cost"))
    where, mode, engine = device(), pipeline.settings["mode"], pipeline.settings["engine"]
    times, length = timing.Times(project.root.parent / timing.FILE), project.info["duration"]

    def time_for(mode: str, engine: str) -> str:
        return timing.roughly(times.left(timing.Way(mode, engine, where), length, pending))

    if where != "cuda":
        on = {
            "cpu": "No usable graphics card: this song runs on the CPU",
            "mps": "This song runs on the graphics of this Mac",
        }[where]
        console.print(f"[yellow]{on} and will take {time_for(mode, engine)}.[/]")
        if engine != SIMPLE and mode != "fast":
            console.print(
                f"  --mode fast   {time_for('fast', engine)}; one pass, notes are not cross-checked"
            )
        if engine == LARGE:
            console.print(
                f"  --lighter     {time_for(mode, LIGHTER)}; a smaller main model that knows the same instruments"
            )
        if engine != SIMPLE:
            console.print(
                f"  --fallback    {time_for(mode, SIMPLE)}; simpler models, only guitar, bass, piano and drums"
            )
        console.print("  Finished steps are kept, so you can stop with Ctrl+C and continue later.")
    if any("engine" in step.stage.settings and not step.done for step in steps) and (found := suggest.here()):
        used = "" if found.model == engine else f" This run uses {suggest.NAMES[engine]}."
        console.print(f"[dim]{found.why}{used}[/]")


class progress:
    """Shows one line per stage, with a bar for the running one."""

    def __enter__(self):
        from .song import KNOWN_STAGES

        columns = [
            TextColumn("{task.description:<32}"),
            BarColumn(24),
            TextColumn("{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            TextColumn("[dim]left[/]"),
            TimeRemainingColumn(),
        ]
        bars = Progress(*columns, TextColumn("[dim]{task.fields[message]}"), console=console, transient=True)
        self._bars = bars
        running: dict[str, tuple] = {}

        def on_event(event) -> None:
            title = KNOWN_STAGES[event.stage].title
            if event.kind == "start":
                if not console.is_terminal:
                    console.print(f"{title}...")
                running[event.stage] = (
                    bars.add_task(title, total=1, message=""),
                    time.monotonic(),
                )
            elif event.kind == "progress":
                bars.update(running[event.stage][0], completed=event.fraction, message=event.message)
            elif event.kind == "done":
                task, started = running.pop(event.stage)
                bars.remove_task(task)
                console.print(f"[green]done[/]  {title} [dim]{time.monotonic() - started:.0f} s[/]")

        bars.start()
        return on_event

    def __exit__(self, *exc) -> None:
        self._bars.stop()


# --- checkpoints ---------------------------------------------------------------


def clock(seconds: float) -> str:
    seconds = max(seconds, 0)
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def settled(proposal: dict) -> dict:
    """The proposal once it was seen: what is uncertain about it is not said again after every change."""
    return {**proposal, "uncertain": [], "assumed": [], "unsure": []}


def show_tracks(value: dict, proposal: dict) -> None:
    """The tracks of a sheet, and what was assumed where nothing is printed."""
    from .stages.sheet import tuning_name

    table = Table("track", "name", "kind", "staves", "tuning", "capo", box=None, header_style="dim")
    kinds = {s["id"]: s["kind"] for s in proposal["staves"]}
    for track in value["tracks"]:
        strings = track["strings"]
        table.add_row(
            track["id"],
            escape(track["name"]),
            track["kind"],
            ", ".join(f"{s} ({kinds.get(s, '?')})" for s in track["staves"]),
            tuning_name(strings) or ",".join(map(str, strings)) if strings else "",
            str(track["capo"] or ""),
        )
    console.print(table)
    console.print(f"Tempo: {value['tempo']:g} quarter notes a minute")
    if proposal["assumed"] or proposal["unsure"]:
        console.print("[yellow]Worth checking:[/]")
    for item in proposal["assumed"]:
        console.print(f"  - {escape(item['text'])}", soft_wrap=True)
    if proposal["unsure"]:
        listed = ", ".join(str(n + 1) for n in proposal["unsure"][:8])
        more = ", ..." if len(proposal["unsure"]) > 8 else ""
        console.print(
            f"  - Some staves are hidden, and which ones is a guess in the rows of staves {listed}{more}."
        )


def show(project: Project, checkpoint: str, value: dict, proposal: dict, problem: str | None = None) -> None:
    """The current value, what is uncertain about it and what to listen to."""
    if problem:
        console.print(f"[yellow]Your earlier choice no longer applies: {escape(problem)}[/]")
    if checkpoint == "tracks":
        return show_tracks(value, proposal)
    if checkpoint == "lineup":
        console.print("Instruments: " + ", ".join(p["id"] for p in value["parts"]))
    elif checkpoint == "rhythm":
        kind = "constant tempo" if value["tempo"] == "constant" else "tempo follows the recording, about"
        console.print(
            f"{kind} {value['bpm']:g} BPM, {value['beats_per_bar']} beats per bar, a bar starts at {value['first_downbeat']:.2f} s"
        )
        console.print(
            f"[dim]Listen: {project.stage_dir('rhythm') / 'click.wav'} (the song with the proposed beat)[/]",
            soft_wrap=True,
        )
    else:
        table = Table("part", "name", "tuning", "notes", box=None, header_style="dim")
        for part in value["parts"]:
            tuning = part.get("tuning", "")
            tuning = tuning if isinstance(tuning, str) else ",".join(map(str, tuning))
            table.add_row(
                part["id"], escape(part["name"]), tuning, str(proposal.get("counts", {}).get(part["id"], ""))
            )
        console.print(table)
        for op in value["operations"]:
            where = f" from {clock(op['start'])} to {clock(op['end'])}" if "start" in op else ""
            target = f" to {op['to']}" if "to" in op else ""
            console.print(
                f"  {op['op']} {op['part']}{target}{where}{' (doubtful notes)' if op.get('doubtful') else ''}"
            )
    if proposal["uncertain"]:
        console.print("[yellow]Worth checking:[/]")
    question = 0
    for item in proposal["uncertain"]:
        label = "  -"
        if item["about"] == "instrument":
            question += 1
            label = f"  {question}."
        subject = f"{item.get('part', '')} {item['about']}".strip()
        where = f" bars {item['bars'][0]}-{item['bars'][1]}," if "bars" in item else ""
        when = f" {clock(item['from'])}-{clock(item['to'])}:" if "from" in item else ""
        console.print(
            f"{label} {subject}:{where}{when} {escape(item['reason'])}",
            soft_wrap=True,
        )
        if item["about"] == "doubled":
            first, last = item["bars"]
            console.print(
                f"     if both play: copy {item['parts'][0]} {item['parts'][1]} {first}-{last}",
                soft_wrap=True,
            )
        elif "options" in item:
            console.print(f"     options: {', '.join(item['options'])}", soft_wrap=True)
        if "listen" in item:
            console.print(f"     [dim]listen: {', '.join(item['listen'])}[/]", soft_wrap=True)


def ask(
    project: Project, checkpoint: str, value: dict, proposal: dict, problem: str | None = None
) -> dict | None:
    """Let the user change the value. None means they want to stop here."""
    from .checkpoints import change
    from .edits import HELP, EditError

    console.rule(f"Confirm the {checkpoint}")
    show(project, checkpoint, value, proposal, problem)
    console.print(
        "[dim]"
        + "\n".join(f"  {command:<26} {escape(meaning)}" for command, meaning in HELP[checkpoint])
        + "[/]"
    )
    while True:
        try:
            command = console.input("[bold]Enter to accept, a change, or q to stop: [/]").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if command.lower() in ("", "ok"):
            return value
        if command.lower() in ("q", "quit"):
            return None
        try:
            value = change(project, checkpoint, value, command, proposal)
        except EditError as e:
            console.print(f"[red]{escape(str(e))}[/]")
            continue
        show(project, checkpoint, value, settled(proposal))
        if checkpoint == "rhythm":
            console.print(f"[dim]With your change: {preview(project, value)}[/]")


def preview(project: Project, value: dict) -> Path:
    """The song with clicks for a rhythm that is not confirmed yet."""
    from .checkpoints import rhythm_grid
    from .stages.rhythm import write_click

    path = project.root / "rhythm-preview.wav"
    write_click(project.mix, rhythm_grid(project, value), path)
    return path


@app.command()
def decide(
    song: Song,
    checkpoint: Annotated[str, typer.Argument(help="lineup, rhythm or parts; for a sheet, tracks.")],
    commands: Annotated[
        list[str] | None,
        typer.Argument(help='Changes such as "winds=sax", "bpm 98" or "capo t1 2"; "ok" accepts.'),
    ] = None,
    reset: Annotated[
        bool, typer.Option("--reset", help="Forget your choice and use the proposal again.")
    ] = False,
) -> None:
    """Change an earlier choice. Put -- before a command that starts with a dash."""
    from .checkpoints import change, load
    from .edits import EditError
    from .pipeline import Decisions
    from .song import CHECKPOINTS, SHEET_CHECKPOINTS, before_a_change, checkpoints_of

    if checkpoint not in (*CHECKPOINTS, *SHEET_CHECKPOINTS):
        raise fail(f"Unknown checkpoint {checkpoint!r}. Use {', '.join([*CHECKPOINTS, *SHEET_CHECKPOINTS])}.")
    project = open_song(song)
    if checkpoint not in checkpoints_of(project):
        raise fail(
            f"This song does not ask about the {checkpoint}. Use {', '.join(checkpoints_of(project))}."
        )
    decisions = Decisions(project)
    if reset:
        console.print("Choice removed." if decisions.reset(checkpoint) else "There was no saved choice.")
        return
    question = load(project, checkpoint)
    if question is None:
        raise fail(f"There is no {checkpoint} proposal yet. Run `music-maker run {project.name}` first.")
    proposal, value, problem = question.proposal, question.value, question.problem
    if commands:
        try:
            for command in commands:
                if command.lower() != "ok":
                    value = change(project, checkpoint, value, command, proposal)
        except EditError as e:
            raise fail(str(e)) from None
        show(project, checkpoint, value, settled(proposal))
    elif interactive():
        value = ask(project, checkpoint, value, proposal, problem)
        if value is None:
            console.print("Nothing changed.")
            return
    else:
        show(project, checkpoint, value, proposal, problem)
        return
    before_a_change(project)
    decisions.set(checkpoint, value)
    console.print(f"Saved. Run `{run_again(project)}` to update the tab.")


def summary(project: Project, files: list[Path], accepted: dict, seconds: float) -> None:
    report = read_json(project.stage_dir("arrange") / "report.json")
    console.rule("Tab ready")
    for file in files:
        console.print(f"  {shown(file)}", soft_wrap=True)
    if not project.has_sound:
        return sheet_summary(project, report)
    console.print(
        f"{report['notes']} notes, {report['doubtful']} of them doubtful; {report['candidates']} weaker detections left out."
    )
    if not report["cross_checked"]:
        console.print("[yellow]Notes come from a single pass and were not cross-checked.[/]")
    if report["missing"]:
        console.print(f"[yellow]Not transcribed by the fallback models: {', '.join(report['missing'])}.[/]")
    if report["unassigned"]:
        console.print(
            f"[yellow]{report['unassigned']} notes fit no instrument in the lineup and were left out.[/]"
        )
    if report["problems"]:
        places = sorted({(p["part"], p["bar"]) for p in report["problems"]})
        listed = ", ".join(f"{part} bar {bar}" for part, bar in places[:8]) + (
            ", ..." if len(places) > 8 else ""
        )
        console.print(
            f"[yellow]{len(report['problems'])} notes do not fit the instrument and were left out: {listed}.[/]"
        )
    for checkpoint, proposal in accepted.items():
        if proposal["uncertain"] or proposal["problem"]:
            console.print(f"\n[bold]{checkpoint}[/], accepted automatically")
            show(project, checkpoint, proposal["value"], proposal, proposal["problem"])
            console.print(f"  [dim]change it with: music-maker decide {project.name} {checkpoint}[/]")
    console.print(f"[dim]{seconds / 60:.1f} minutes[/]")


def counted(number: int, what: str) -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


def sheet_summary(project: Project, report: dict) -> None:
    """What was read of a sheet, and every place that was not clear."""
    names = {t["id"]: t["name"] for t in read_json(project.stage_dir("arrange") / "score.json")["tracks"]}
    counts = ", ".join(counted(report[f"{what}s"], what) for what in ("track", "bar", "note"))
    console.print(f"{counts}.")
    if not report["doubts"]:
        console.print("[green]Nothing to check: every bar adds up and every sign is known.[/]")
    else:
        console.print(f"[yellow]{counted(len(report['doubts']), 'place')} to check:[/]")
    for doubt in report["doubts"][:DOUBTS_SHOWN]:
        where = f"{names.get(doubt.get('track'), 'All tracks')}, bar {doubt['bar'] + 1}"
        console.print(f"  - {escape(where)}: {escape(doubt['text'])}", soft_wrap=True)
    if len(report["doubts"]) > DOUBTS_SHOWN:
        console.print(
            f"  and {len(report['doubts']) - DOUBTS_SHOWN} more, which the studio shows one by one."
        )
    if report["assumed"]:
        console.print("[yellow]Assumed, because it is not printed:[/]")
        for item in report["assumed"]:
            console.print(f"  - {escape(item['text'])}", soft_wrap=True)
        console.print(f"  [dim]change it with: music-maker decide {project.name} tracks[/]")


@app.command()
def export(song: Song) -> None:
    """Export the tab again, with and without the recording inside."""
    project = open_song(song)
    if not (project.stage_dir("arrange") / "score.json").exists():
        raise fail(f"There is no tab yet. Run `music-maker run {project.name}` first.")
    advance(project, auto=True)


@app.command()
def studio(
    port: Annotated[int, typer.Option(help="Port on this computer.")] = 4310,
    browser: Annotated[bool, typer.Option(help="Open the page in the browser.")] = True,
    dev: Annotated[bool, typer.Option("--dev", help="Serve the pages from source, for development.")] = False,
    host: Annotated[
        str,
        typer.Option(
            envvar="MUSIC_MAKER_HOST", help="Address to listen on; the default is this computer only."
        ),
    ] = "127.0.0.1",
) -> None:
    """Open the studio: run songs, answer questions and correct tabs in the browser."""
    from .studio.serve import StudioError, serve

    try:
        serve(workspace_dir(), port, browser, dev, console.print, host)
    except StudioError as e:
        raise fail(str(e)) from None


@app.command()
def server(
    port: Annotated[int, typer.Option(help="Port of the local door, for this computer.")] = 4310,
    remote_port: Annotated[int, typer.Option(help="Port of the remote door, for the tunnel.")] = 4320,
    browser: Annotated[bool, typer.Option(help="Open the page in the browser.")] = True,
    host: Annotated[
        str,
        typer.Option(
            envvar="MUSIC_MAKER_HOST", help="Address to listen on; the default is this computer only."
        ),
    ] = "127.0.0.1",
) -> None:
    """Open the studio to invited people too, who sign in at a second door."""
    from .studio.serve import HOST, StudioError, serve_everyone

    if host != HOST and not in_container():
        raise fail("The server listens on this computer only. `music-maker funnel on` opens it to others.")
    try:
        serve_everyone(workspace_dir(), port, remote_port, browser, console.print, host)
    except StudioError as e:
        raise fail(str(e)) from None


@app.command("server-password")
def server_password(
    missing: Annotated[bool, typer.Option("--missing", help="Only if there is none yet.")] = False,
) -> None:
    """Set the admin's password. The server must be closed."""
    from .studio.accounts import ADMIN, LONG, Accounts, Refused
    from .studio.serve import StudioError, alone
    from .studio.server import FOLDER, Log

    if missing and Accounts(workspace_dir() / FOLDER).admin_is_set():
        return
    if not interactive():
        raise fail("Run this in a terminal: the password is typed, never given on the command line.")
    try:
        with alone(workspace_dir()):
            password = typer.prompt(f"New password for {ADMIN}", hide_input=True, confirmation_prompt=True)
            folder = workspace_dir() / FOLDER
            Accounts(folder).set_admin_password(password)
            Log(folder / "log.jsonl").add(ADMIN, "changed the password")
    except (StudioError, Refused) as e:
        raise fail(str(e)) from None
    console.print("Saved.")
    if len(password) < LONG:
        console.print(
            f"It has fewer than {LONG} characters, so {ADMIN} can use it on this computer only. "
            "Set a longer one to sign in from elsewhere."
        )


@app.command()
def funnel(
    what: Annotated[str, typer.Argument(help="on, or off.")],
    port: Annotated[int, typer.Option(help="Port of the local door.")] = 4310,
    remote_port: Annotated[int, typer.Option(help="Port of the remote door.")] = 4320,
) -> None:
    """Put the server's remote door on the internet with Tailscale Funnel, or take it off."""
    from .studio import online

    if what not in ("on", "off"):
        raise fail("Say on or off.")
    try:
        if what == "off":
            online.off()
            console.print("The server is not on the internet any more.")
            return
        address = online.on(remote_port)
        online.tell(workspace_dir(), address, port)
    except online.NotOnline as e:
        raise fail(str(e)) from None
    console.print(f"Online at [bold]{address}[/]. The first time, it may take ten minutes to answer.")


@app.command("harmony")
def harmony_track(
    file: Annotated[
        Path, typer.Argument(help="A Guitar Pro 7 or 8 file (.gp).", exists=True, dir_okay=False)
    ],
    song: Annotated[
        str | None, typer.Option(help="A song of the workspace, whose stems and bars help find the chords.")
    ] = None,
    voicing: Annotated[
        str, typer.Option(help="jazz (default) or standard (open and barre chords).")
    ] = "jazz",
    output: Annotated[
        Path | None, typer.Option(help='Where to write. Default: "FILE (harmony).gp" beside the file.')
    ] = None,
    replace: Annotated[bool, typer.Option("--replace", help="Write over the file itself.")] = False,
) -> None:
    """Experimental: add a track with the chords to a Guitar Pro file, worked out from its notes."""
    from . import harmony, settings

    try:
        settings.check("voicing", voicing)
    except settings.SettingsError as e:
        raise fail(str(e)) from None
    if replace and output:
        raise fail("Give --output or --replace, not both.")
    stems, grid = harmony.stems_of(open_song(song).root) if song else ({}, None)
    out = file if replace else output or file.with_name(f"{file.stem} (harmony).gp")
    try:
        _, text = harmony.add_harmony(file, out, voicing, stems or None, grid)
    except harmony.GuitarProError as e:
        raise fail(f"Nothing was written: {e}") from None
    console.print(escape(text), highlight=False, soft_wrap=True)
    console.print(f"Written: {escape(shown(out))}", soft_wrap=True)


@app.command()
def status(
    song: Annotated[str | None, typer.Argument(help="A song name; all songs when omitted.")] = None,
) -> None:
    """Show what is done and what waits for you."""
    from .song import make_pipeline

    projects = [open_song(song)] if song else list_projects(workspace_dir())
    if not projects:
        console.print("No songs yet. Start with `music-maker run SONG`.")
    for project in projects:
        steps = make_pipeline(project).steps()
        if song:
            console.print(f"[bold]{escape(project.info['title'])}[/]  {shown(project.root)}")
            for step in steps:
                state = "done" if step.done else "pending"
                if step.done and step.stage.checkpoint:
                    state += ", confirmed" if step.confirmed else ", proposal not confirmed"
                console.print(f"  {step.stage.title:<32} {state}")
        else:
            console.print(f"{project.name:<32} {sum(s.done for s in steps)}/{len(steps)} steps")


def bar_range(text: str) -> tuple[int, int]:
    first, _, last = text.partition("-")
    try:
        numbers = int(first), int(last or first)
    except ValueError:
        raise fail(f"Write bars as 7-22, not {text!r}.") from None
    return numbers


@app.command()
def reference(
    song: Song,
    bars: Annotated[str | None, typer.Option(help="Bars of the tab that are right, such as 7-22.")] = None,
    tracks: Annotated[
        str | None, typer.Option(help='Tracks by name, such as "Bass,Guitar". All when omitted.')
    ] = None,
    version: Annotated[
        str, typer.Option(help="The tab to take them from: generated, or the number of a saved version.")
    ] = "generated",
    import_: Annotated[
        Path | None, typer.Option("--import", help="A correct Guitar Pro tab of the song.", exists=True)
    ] = None,
    first_bar: Annotated[int, typer.Option(help="The bar of the song where the imported tab starts.")] = 1,
    remove: Annotated[str | None, typer.Option(help="Delete the reference with this number.")] = None,
) -> None:
    """Keep notes known to be right, to measure accuracy against. Lists them without options."""
    from .evaluation import reference as references

    project = open_song(song)
    if not project.has_sound:
        raise fail("This song was made from a sheet, so there is no recording to measure against.")
    names = [t.strip() for t in tracks.split(",")] if tracks else None
    try:
        if remove:
            references.remove(project, remove)
            console.print(f"Reference {remove} deleted.")
        elif import_:
            made = references.import_tab(project, import_, first_bar, names)
            console.print(f"Reference {made['id']}: {escape(made['label'])}, {len(made['notes'])} notes.")
        elif bars:
            made = references.mark_version(project, version, *bar_range(bars), names)
            console.print(f"Reference {made['id']}: {escape(made['label'])}, {len(made['notes'])} notes.")
            console.print("It is a copy: editing the tab later does not change it.")
        else:
            found = references.references(project)
            if not found:
                console.print("No references. Add one with --bars or --import.")
            for r in found:
                console.print(f"{r['id']:>3}  {escape(r['label'])}  ({len(r['notes'])} notes, {r['source']})")
    except references.ReferenceProblem as e:
        raise fail(str(e)) from None


@app.command()
def evaluate(
    songs: Annotated[
        list[str] | None, typer.Argument(help="Songs with a reference; all of them when omitted.")
    ] = None,
    dataset: Annotated[
        str | None, typer.Option(help="Measure on published songs instead: babyslakh or guitarset.")
    ] = None,
    download: Annotated[bool, typer.Option("--download", help="Download the dataset first.")] = False,
    compare: Annotated[
        str, typer.Option(help="Configurations separated by commas, such as quality,fast,lineup+stems.")
    ] = "quality",
    limit: Annotated[int | None, typer.Option(help="Use only the first songs of the dataset.")] = None,
    report: Annotated[Path | None, typer.Option(help="Also write the tables to this Markdown file.")] = None,
    techniques: Annotated[
        bool, typer.Option("--techniques", help="Measure the playing-technique finder on synthetic strings.")
    ] = False,
    guitars: Annotated[
        bool, typer.Option("--guitars", help="Measure how two guitars are divided, on synthetic mixes.")
    ] = False,
    sheets: Annotated[
        Path | None,
        typer.Option(help="Measure how a folder of sheets is read; docs/evaluation.md says what it holds."),
    ] = None,
    number: Annotated[
        int, typer.Option(min=1, help="With --sheets: this many, from all over the folder.")
    ] = 100,
    everything: Annotated[bool, typer.Option("--all", help="With --sheets: every sheet.")] = False,
    record: Annotated[
        bool,
        typer.Option("--record", help="With --sheets: keep the figures in the folder, to compare later."),
    ] = False,
    pictures: Annotated[
        int,
        typer.Option(
            min=0, max=600, help="With --sheets: read pictures of the pages, with so many dots to an inch."
        ),
    ] = 0,
    jpeg: Annotated[
        int, typer.Option(min=0, max=95, help="With --pictures: JPEG pictures of this quality.")
    ] = 0,
) -> None:
    """Measure how many notes are right, and compare configurations."""
    if sheets:
        return sheet_tables(sheets, None if everything else number, record, report, pictures, jpeg)
    if techniques:
        return technique_table(report)
    if guitars:
        return guitar_table(report)
    from .evaluation import compare as comparing
    from .evaluation import datasets
    from .evaluation.measure import HOW_TO
    from .evaluation.reference import references
    from .evaluation.runs import ConfigError, parse
    from .song import KNOWN_STAGES

    try:
        configs = [parse(c) for c in compare.split(",") if c.strip()]
    except ConfigError as e:
        raise fail(str(e)) from None
    root = workspace_dir() / ".evaluation"
    after_base = lambda p: True  # noqa: E731
    try:
        if dataset == "babyslakh":
            projects = datasets.slakh_songs(root / dataset, limit)
            after_base = datasets.slakh_reference
        elif dataset == "guitarset":
            if download:
                datasets.guitarset_download(console.print)
            projects = datasets.guitarset_songs(root / dataset, limit)
        elif dataset:
            raise fail(f"Unknown dataset {dataset!r}. Use babyslakh or guitarset.")
        else:
            projects = [open_song(s) for s in songs] if songs else list_projects(workspace_dir())
            projects = [p for p in projects if references(p)]
    except datasets.DatasetError as e:
        raise fail(str(e)) from None
    if not projects:
        console.print(HOW_TO)
        return

    def show(project: Project, config, event) -> None:
        if event.kind == "start":
            console.print(
                f"  {escape(project.info['title'])} - {escape(config.name)} - {KNOWN_STAGES[event.stage].title}"
            )

    console.print(f"{len(projects)} song(s), {len(configs)} configuration(s).")
    try:
        rows, left_out = comparing.evaluate(
            projects, configs, root / "runs" / (dataset or "songs"), after_base, show, in_place=bool(dataset)
        )
    except ConfigError as e:
        raise fail(str(e)) from None
    for title in left_out:
        console.print(f"[yellow]{escape(title)} left out: its audio and notes do not line up.[/]")
    table = Table(
        "Configuration",
        "F1 heard",
        "F1 heard, any track",
        "F1 written",
        "Octave errors",
        "Suggestions right",
        "Time per minute",
    )
    for row in rows:
        heard, written = row.total("detected"), row.total("written")
        time = f"{row.minutes_per_minute:.1f} min" if row.minutes_per_minute else "not timed"
        table.add_row(
            escape(row.config.name),
            f"{heard.with_tracks.f1:.3f}",
            f"{heard.without_tracks.f1:.3f}",
            f"{written.with_tracks.f1:.3f}",
            f"{heard.octave_share:.1%}",
            comparing.suggested(row.suggestions),
            time,
        )
    console.print(table)
    tracks = sorted({t for row in rows for t in row.total("written").tracks})
    by_track = Table("F1 written", *tracks)
    for row in rows:
        found = row.total("written").tracks
        by_track.add_row(
            escape(row.config.name), *(f"{found[t].f1:.3f}" if t in found else "" for t in tracks)
        )
    console.print(by_track)
    console.print(
        "Heard: notes at the time the models heard them, on the right track or on any track. "
        "Written: notes where the tab puts them. Right means the right pitch within 50 ms. "
        "Right suggestions: notes that repeated bars have and one lacks, now written in another part; "
        "other missing notes; different notes. Right means that the instrument really plays the note."
    )
    for warning in comparing.warnings(rows):
        console.print(f"[yellow]{warning}[/]")
    saved = comparing.save(root / "reports", rows, left_out)
    console.print(f"Details: {saved}", soft_wrap=True)
    if report:
        report.write_text(comparing.markdown(rows) + "\n", encoding="utf-8")
        console.print(f"Tables written to {report}", soft_wrap=True)


def sheet_tables(
    folder: Path, number: int | None, record: bool, report: Path | None, dpi: int = 0, quality: int = 0
) -> None:
    from .evaluation import sheet_figures as figures
    from .evaluation.sheets import As, SheetProblem, measure, sheets_in, spread

    if quality and not dpi:
        raise fail("--jpeg goes with --pictures.")
    how = As(dpi, quality)
    try:
        found, others = sheets_in(folder)
    except SheetProblem as e:
        raise fail(str(e)) from None
    if not found:
        raise fail(f"No PDF in {folder} has its content beside it. docs/evaluation.md says how to add it.")
    chosen = spread(found, number or len(found))
    console.print(
        f"{len(chosen)} of {len(found)} sheets." + (f" {others} have no content." if others else "")
    )
    with Progress(console=console, transient=True) as progress:
        outcomes = list(progress.track(measure(chosen, how=how), total=len(chosen), description="Reading"))
    for title, columns, rows in figures.tables(outcomes):
        table = Table(title=title, title_justify="left", padding=(0, 0, 0, 1))
        for i, column in enumerate(columns):
            table.add_column(column, no_wrap=i == 0, overflow="fold")
        for row in rows:
            table.add_row(*row)
        console.print(table)
    console.print(
        "Bars: right means every note with its place, length, tie, voice and pitch, string and fret or drum. "
        "Elements: how many are right, then how many were missed (-) and invented (+). "
        "The lengths of a tab alone are not on the page, so there only the order counts."
    )
    if moved := sum(outcome.in_own_key for outcome in outcomes):
        console.print(f"Compared as they sound, because they are written in another key: {moved} staves.")
    for marked, title in ((False, "Wrong, and not marked"), (True, "Wrong, and marked")):
        lines = figures.wrong_bars(outcomes, marked)
        for line in [f"{title}:", *lines[:WRONG_SHOWN]] if lines else []:
            console.print(escape(line), soft_wrap=True)
        if len(lines) > WRONG_SHOWN:
            console.print(f"and {len(lines) - WRONG_SHOWN} more")
    if report:
        report.write_text(figures.markdown(outcomes), encoding="utf-8")
        console.print(f"Tables written to {report}", soft_wrap=True)
    before = figures.recorded(folder, how)
    worse = figures.worse(before, outcomes)
    if record:
        console.print(f"Recorded in {figures.record(folder, outcomes, how)}", soft_wrap=True)
    elif not before:
        console.print("No figures are recorded for this folder yet: --record keeps these.")
    elif worse:
        raise fail("Worse than recorded:\n" + "\n".join(worse))
    else:
        console.print("Nothing is worse than recorded.")


def guitar_table(report: Path | None) -> None:
    from .evaluation.guitars import cases, outcome

    console.print("Dividing four synthetic two-guitar mixes...")
    table = Table("Mix", "Notes in the right part", "Doubled notes found", "Result")
    lines = ["| Mix | Notes in the right part | Doubled notes found | Result |", "| --- | --- | --- | --- |"]
    for case in cases():
        found = outcome(case)
        cells = [
            found.name,
            "-" if found.unclear else f"{found.right:.0%}",
            f"{found.doubled_found:.0%}" if 2 in case.truth else "-",
            "left to you" if found.unclear else "divided",
        ]
        table.add_row(*cells)
        lines.append("| " + " | ".join(cells) + " |")
    console.print(table)
    if report:
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")


def technique_table(report: Path | None) -> None:
    from .evaluation.techniques import HELD_OUT, examples, measure

    console.print("Listening to 96 synthetic phrases with known techniques...")
    # Not the phrases the thresholds were chosen on.
    scores = measure(examples(seed=HELD_OUT))
    table = Table("Technique", "Precision", "Recall", "Right", "Wrong", "Missed")
    lines = [
        "| Technique | Precision | Recall | Right | Wrong | Missed |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, s in scores.items():
        cells = [
            name.replace("_", " "),
            f"{s.precision:.2f}",
            f"{s.recall:.2f}",
            str(s.right),
            str(s.wrong),
            str(s.missed),
        ]
        table.add_row(*cells)
        lines.append("| " + " | ".join(cells) + " |")
    console.print(table)
    console.print("Synthetic strings are easier than real ones: these figures are an upper bound.")
    if report:
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        console.print(f"Table written to {report}", soft_wrap=True)


@app.command()
def doctor() -> None:
    """Check that this computer can run the pipeline."""
    from .doctor import run_checks

    colors = {"ok": "green", "warning": "yellow", "problem": "red"}
    checks = run_checks()
    for check in checks:
        console.print(
            f"[{colors[check.state]}]{check.state:<8}[/] {check.name}: {escape(check.detail)}", soft_wrap=True
        )
        if check.fix:
            console.print(f"         {escape(check.fix)}", soft_wrap=True)
    if any(c.state == "problem" for c in checks):
        raise typer.Exit(1)


@app.command(name="ffmpeg")
def fetch_ffmpeg() -> None:
    """Download the project's own ffmpeg, if it is not there yet. Part of the setup."""
    from . import doctor, ffmpeg

    try:
        ffmpeg.fetch(console.print)
    except ffmpeg.NotFetched as e:
        console.print(f"[yellow]{escape(str(e))}[/]")
        console.print(f"Run it again with {doctor.FETCH}.")
        check = doctor.check_ffmpeg()
        if check.state != "ok":
            raise fail(f"This computer has no ffmpeg either. {check.fix}") from None
    console.print(f"[green]ffmpeg is ready:[/] {escape(doctor.check_ffmpeg().detail)}")


@app.command()
def models(
    lighter: Annotated[
        bool, typer.Option("--lighter", help="Also MuScriptor medium, 1.2 GB, for runs with --lighter.")
    ] = False,
) -> None:
    """Download every model now, so that songs can be processed offline."""
    from . import downloads
    from .models import crnn, registry

    def show(download: dict | None) -> None:
        """One line that is written over, for a window where nothing else moves for half an hour."""
        if not console.is_terminal:
            return
        if download is None:
            return print()
        done, total = (f"{(download[key] or 0) / 2**30:.1f}" for key in ("done", "total"))
        text = "checking" if download["checking"] else f"{done} of {total} GB" if download["total"] else ""
        print(f"\r  {text:<24}", end="", flush=True)

    undo = downloads.follow(show)
    try:
        for weights in (*registry.SEPARATION, registry.BEAT_THIS):
            console.print(f"{weights.filename}...")
            registry.ensure(weights)
        usable, reason = registry.muscriptor_access()
        if usable:
            console.print(
                f"MuScriptor large (about 5 GB), for non-commercial use: {registry.MUSCRIPTOR_PAGE}"
            )
            registry.muscriptor_weights()
        else:
            console.print(f"[yellow]MuScriptor skipped: {reason}.[/]")
            for name, _ in crnn.MODELS.values():
                console.print(f"{name}...")
                registry.hub_file(registry.CRNN_REPO, name, registry.CRNN_REVISION)
        if lighter:
            console.print(f"MuScriptor medium (about 1.2 GB), for non-commercial use: {registry.MEDIUM_PAGE}")
            registry.medium_weights()
    except registry.ModelRefused as e:
        raise fail(str(e)) from None
    except Exception as e:  # every library that downloads has its own errors
        problem = f"The models could not be downloaded ({type(e).__name__})."
        raise fail(f"{problem} {registry.advice(e)}") from None
    finally:
        undo()
    console.print("[green]All models are ready.[/]")


@app.command(hidden=True)
def welcome(
    again: Annotated[bool, typer.Option("--again", help="Ask again even if it was left out.")] = False,
    skip: Annotated[bool, typer.Option("--skip", help="Skip without asking.")] = False,
) -> None:
    """First start of the installed program: accept the main model's terms, or leave it out."""
    from . import welcome as first

    first.welcome(console.print, console.input, again, skip)


@app.command()
def clean(
    song: Annotated[str | None, typer.Argument(help="A song name; all songs when omitted.")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask.")] = False,
) -> None:
    """Delete intermediate results. Songs, your choices and exported tabs stay."""
    projects = [open_song(song)] if song else list_projects(workspace_dir())
    folders = [p.root / "stages" for p in projects if (p.root / "stages").exists()]
    if not folders:
        console.print("Nothing to clean.")
        return
    size = sum(f.stat().st_size for folder in folders for f in folder.rglob("*") if f.is_file()) / 2**30
    console.print(
        f"Intermediate results of {len(folders)} song(s), {size:.1f} GB. They take minutes per song to compute again."
    )
    if not yes:
        if not interactive():
            raise fail("Add --yes to delete them.")
        if not typer.confirm("Delete them?"):
            return
    for folder in folders:
        remove_tree(folder)
    console.print("Deleted. Songs, choices and exports were kept.")


if __name__ == "__main__":
    main()
