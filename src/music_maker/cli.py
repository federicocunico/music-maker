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

from .config import MODES, workspace_dir
from .project import ImportFailed, Project, find_project, list_projects
from .storage import read_json, remove_tree

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    help="Turn a recording into a Guitar Pro tab.",
)
console = Console(highlight=False)

Song = Annotated[str, typer.Argument(help="An audio file, or the name of a song already imported.")]


def main() -> None:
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


def open_song(song: str) -> Project:
    try:
        return find_project(song, workspace_dir())
    except ImportFailed as e:
        raise fail(str(e)) from None


@app.command()
def run(
    song: Song,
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
) -> None:
    """Turn a song into a tab, asking you to confirm what is uncertain."""
    from . import doctor

    if mode is not None and mode not in MODES:
        raise fail(f"Unknown mode {mode!r}. Use {' or '.join(MODES)}.")
    for check in (doctor.check_ffmpeg(), doctor.check_node()):
        if check.state == "problem":
            raise fail(f"{check.name}: {check.detail}. {check.fix}")
    project = open_song(song)
    console.print(f"[bold]{escape(project.info['title'])}[/]  {project.root}", soft_wrap=True)
    # Always the most accurate way unless this run asks otherwise.
    advance(project, auto=auto, mode=mode or "quality", fallback=bool(fallback))


def advance(project: Project, auto: bool = False, audio: bool = True, **options) -> None:
    """Run as far as possible, asking at checkpoints when there is someone to ask."""
    from .pipeline import Decisions
    from .song import make_pipeline
    from .stages.export import ExportFailed, publish

    started = time.monotonic()
    while True:
        pipeline = make_pipeline(project, audio=audio, **options)
        if pipeline.settings["engine"] == "fallback":
            announce_fallback(project)
        try:
            with progress() as on_event:
                pipeline.on_event = on_event
                outcome = pipeline.run(auto=auto)
        except ExportFailed as e:
            raise fail(str(e)) from None
        options = {}  # saved with the song by the first round
        if outcome.waiting_for is None:
            break
        if not interactive():
            console.print(f"\nWaiting for you to confirm the {outcome.waiting_for}.")
            show(project, outcome.waiting_for, outcome.proposal["value"], outcome.proposal, outcome.problem)
            console.print(
                f'Change it with `music-maker decide {project.name} {outcome.waiting_for} "COMMAND"`, accept it with'
            )
            console.print(
                f"`music-maker decide {project.name} {outcome.waiting_for} ok`, or use `run --auto`."
            )
            return
        value = ask(
            project, outcome.waiting_for, outcome.proposal["value"], outcome.proposal, outcome.problem
        )
        if value is None:
            console.print(f"Stopped. Your choices are saved; continue with `music-maker run {project.name}`.")
            return
        Decisions(project).set(outcome.waiting_for, value)
    if not outcome.ran:
        console.print("Nothing changed: every step was reused.")
    files = publish(project, audio)
    summary(project, files, outcome.accepted, time.monotonic() - started)


_announced: set[str] = set()


def announce_fallback(project: Project) -> None:
    from .models import registry

    if project.name in _announced:
        return
    _announced.add(project.name)
    usable, reason = registry.muscriptor_access()
    if not usable:
        console.print(
            f"[yellow]MuScriptor is not available ({reason}). Accept its terms at {registry.MUSCRIPTOR_PAGE}[/]"
        )
    console.print(
        "[yellow]Using the fallback models: only guitar, bass, piano and drums can be transcribed.[/]"
    )


class progress:
    """Shows one line per stage, with a bar for the running one."""

    def __enter__(self):
        from .song import TITLES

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
            if event.kind == "start":
                if not console.is_terminal:
                    console.print(f"{TITLES[event.stage]}...")
                running[event.stage] = (
                    bars.add_task(TITLES[event.stage], total=1, message=""),
                    time.monotonic(),
                )
            elif event.kind == "progress":
                bars.update(running[event.stage][0], completed=event.fraction, message=event.message)
            elif event.kind == "done":
                task, started = running.pop(event.stage)
                bars.remove_task(task)
                console.print(
                    f"[green]done[/]  {TITLES[event.stage]} [dim]{time.monotonic() - started:.0f} s[/]"
                )

        bars.start()
        return on_event

    def __exit__(self, *exc) -> None:
        self._bars.stop()


# --- checkpoints ---------------------------------------------------------------


def load_grid(project: Project):
    from .grid import grid_from_json

    file = project.stage_dir("grid") / "grid.json"
    return grid_from_json(read_json(file)) if file.exists() else None


def clock(seconds: float) -> str:
    seconds = max(seconds, 0)
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def show(project: Project, checkpoint: str, value: dict, proposal: dict, problem: str | None = None) -> None:
    """The current value, what is uncertain about it and what to listen to."""
    if problem:
        console.print(f"[yellow]Your earlier choice no longer applies: {escape(problem)}[/]")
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
            where = f" from {clock(op['start'])} to {clock(op['end'])}" if op["op"] == "reassign" else ""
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
        if "options" in item:
            console.print(f"     options: {', '.join(item['options'])}", soft_wrap=True)
        if "listen" in item:
            console.print(f"     [dim]listen: {', '.join(item['listen'])}[/]", soft_wrap=True)


def ask(
    project: Project, checkpoint: str, value: dict, proposal: dict, problem: str | None = None
) -> dict | None:
    """Let the user change the value. None means they want to stop here."""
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
            value = apply(project, checkpoint, value, command, proposal)
        except EditError as e:
            console.print(f"[red]{escape(str(e))}[/]")
            continue
        show(project, checkpoint, value, {**proposal, "uncertain": []})
        if checkpoint == "rhythm":
            console.print(f"[dim]With your change: {preview(project, value)}[/]")


def apply(project: Project, checkpoint: str, value: dict, command: str, proposal: dict) -> dict:
    """One edit, checked the same way the pipeline will check it."""
    from .edits import EditError, edit
    from .song import STAGES

    changed = edit(checkpoint, value, command, proposal, load_grid(project))
    problem = next(s for s in STAGES if s.checkpoint == checkpoint).check(changed, proposal)
    if problem:
        raise EditError(problem)
    return changed


def preview(project: Project, value: dict) -> Path:
    """The song with clicks for a rhythm that is not confirmed yet."""
    from .grid import build_grid
    from .stages.rhythm import write_click

    start = read_json(project.stage_dir("rhythm") / "detected.json")["music_start"]
    path = project.root / "rhythm-preview.wav"
    write_click(project.mix, build_grid(value, project.info["duration"], start), path)
    return path


@app.command()
def decide(
    song: Song,
    checkpoint: Annotated[str, typer.Argument(help="lineup, rhythm or parts.")],
    commands: Annotated[
        list[str] | None, typer.Argument(help='Changes such as "winds=sax" or "bpm 98"; "ok" accepts.')
    ] = None,
    reset: Annotated[
        bool, typer.Option("--reset", help="Forget your choice and use the proposal again.")
    ] = False,
) -> None:
    """Change an earlier choice. Put -- before a command that starts with a dash."""
    from .edits import EditError
    from .pipeline import PROPOSAL, Decisions
    from .song import CHECKPOINTS, STAGES

    if checkpoint not in CHECKPOINTS:
        raise fail(f"Unknown checkpoint {checkpoint!r}. Use {', '.join(CHECKPOINTS)}.")
    project = open_song(song)
    decisions = Decisions(project)
    if reset:
        console.print("Choice removed." if decisions.reset(checkpoint) else "There was no saved choice.")
        return
    stage = next(s for s in STAGES if s.checkpoint == checkpoint)
    file = project.stage_dir(stage.name) / PROPOSAL
    if not file.exists():
        raise fail(f"There is no {checkpoint} proposal yet. Run `music-maker run {project.name}` first.")
    proposal = read_json(file)
    stored = decisions.all().get(checkpoint)
    problem = stage.check(stored, proposal) if stored is not None else None
    value = proposal["value"] if stored is None or problem else stored
    if commands:
        try:
            for command in commands:
                if command.lower() != "ok":
                    value = apply(project, checkpoint, value, command, proposal)
        except EditError as e:
            raise fail(str(e)) from None
        show(project, checkpoint, value, {**proposal, "uncertain": []})
    elif interactive():
        value = ask(project, checkpoint, value, proposal, problem)
        if value is None:
            console.print("Nothing changed.")
            return
    else:
        show(project, checkpoint, value, proposal, problem)
        return
    decisions.set(checkpoint, value)
    console.print(f"Saved. Run `music-maker run {project.name}` to update the tab.")


def summary(project: Project, files: list[Path], accepted: dict, seconds: float) -> None:
    report = read_json(project.stage_dir("arrange") / "report.json")
    console.rule("Tab ready")
    for file in files:
        console.print(f"  {file}", soft_wrap=True)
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
        shown = ", ".join(f"{part} bar {bar}" for part, bar in places[:8]) + (
            ", ..." if len(places) > 8 else ""
        )
        console.print(
            f"[yellow]{len(report['problems'])} notes do not fit the instrument and were left out: {shown}.[/]"
        )
    for checkpoint, proposal in accepted.items():
        if proposal["uncertain"] or proposal["problem"]:
            console.print(f"\n[bold]{checkpoint}[/], accepted automatically")
            show(project, checkpoint, proposal["value"], proposal, proposal["problem"])
            console.print(f"  [dim]change it with: music-maker decide {project.name} {checkpoint}[/]")
    console.print(f"[dim]{seconds / 60:.1f} minutes[/]")


@app.command()
def export(
    song: Song,
    no_audio: Annotated[
        bool, typer.Option("--no-audio", help="Leave the recording out of the Guitar Pro file.")
    ] = False,
) -> None:
    """Export the tab again, with or without the recording inside."""
    project = open_song(song)
    if not (project.stage_dir("arrange") / "score.json").exists():
        raise fail(f"There is no tab yet. Run `music-maker run {project.name}` first.")
    advance(project, auto=True, audio=not no_audio)


@app.command()
def status(
    song: Annotated[str | None, typer.Argument(help="A song name; all songs when omitted.")] = None,
) -> None:
    """Show what is done and what waits for you."""
    from .song import TITLES, make_pipeline

    projects = [open_song(song)] if song else list_projects(workspace_dir())
    if not projects:
        console.print("No songs yet. Start with `music-maker run SONG`.")
    for project in projects:
        rows = make_pipeline(project).status()
        if song:
            console.print(f"[bold]{escape(project.info['title'])}[/]  {project.root}")
            for name, state in rows:
                console.print(f"  {TITLES[name]:<32} {state}")
        else:
            done = sum(state.startswith("done") for _, state in rows)
            console.print(f"{project.name:<32} {done}/{len(rows)} steps")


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


@app.command()
def models() -> None:
    """Download every model now, so that songs can be processed offline."""
    from .models import crnn, registry

    for weights in (*registry.SEPARATION, registry.BEAT_THIS):
        console.print(f"{weights.filename}...")
        registry.ensure(weights)
    usable, reason = registry.muscriptor_access()
    if usable:
        console.print("MuScriptor large (about 5 GB)...")
        for name in ("config.json", "model.safetensors"):
            registry.hub_file(registry.MUSCRIPTOR_REPO, name, registry.MUSCRIPTOR_REVISION)
    else:
        console.print(
            f"[yellow]MuScriptor skipped: {reason}. Accept its terms at {registry.MUSCRIPTOR_PAGE}[/]"
        )
        for name, _ in crnn.MODELS.values():
            console.print(f"{name}...")
            registry.hub_file(registry.CRNN_REPO, name, registry.CRNN_REVISION)
    console.print("[green]All models are ready.[/]")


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
