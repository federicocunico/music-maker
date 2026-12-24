"""Compare configurations on the same songs and references."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from ..pipeline import Event
from ..project import Project
from ..storage import write_json
from .measure import Measure, measure
from .metrics import Result
from .runs import Config, parse, quality_run, run, seconds
from .suggestions import Checked

ONE_SONG = "All references come from one song: these results may not apply to other songs."


@dataclass
class Row:
    config: Config
    measures: list[Measure] = field(default_factory=list)
    # Processing time and length of music, over the songs that were timed.
    seconds: float = 0.0
    music: float = 0.0

    def total(self, moment: str) -> Result:
        result = Result()
        for m in self.measures:
            result.add(getattr(m, moment))
        return result

    @property
    def suggestions(self) -> Checked:
        found = Checked()
        for m in self.measures:
            found.add(m.suggestions)
        return found

    @property
    def minutes_per_minute(self) -> float | None:
        return self.seconds / self.music if self.music else None


def evaluate(
    songs: list[Project],
    configs: list[Config],
    runs: Path,
    after_base: Callable[[Project], bool] = lambda p: True,
    on_event: Callable[[Project, Config, Event], None] = lambda p, c, e: None,
    in_place: bool = False,
) -> tuple[list[Row], list[str]]:
    """Measure every configuration; the quality run of each song comes first,
    because the others reuse it. ``after_base`` may add a reference and returns
    False to leave the song out. ``in_place`` is for songs that exist only to be
    measured: they are processed where they are, and not again the next time."""
    base = parse("quality")
    kept, left_out = [], []
    for song in songs:
        done = quality_run(song, runs, lambda e, s=song: on_event(s, base, e), in_place)
        (kept if after_base(done) else left_out).append(done)
    rows = []
    for config in configs:
        row = Row(config)
        for song in kept:
            project = run(song, config, runs, lambda e, s=song, c=config: on_event(s, c, e))
            found = measure(project)
            if found is None:
                continue
            row.measures.append(found)
            spent = seconds(project, config)
            if spent is not None:
                row.seconds += spent
                row.music += project.info["duration"]
        rows.append(row)
    return rows, [s.info["title"] for s in left_out]


def warnings(rows: list[Row]) -> list[str]:
    songs = {m.song for row in rows for m in row.measures}
    return [ONE_SONG] if len(songs) == 1 else []


def as_json(rows: list[Row], left_out: list[str]) -> dict:
    return {
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "warnings": warnings(rows),
        "left_out": left_out,
        "configurations": [
            {
                "name": row.config.name,
                "mode": row.config.mode,
                "tuning": row.config.tuning,
                "seconds_per_second": row.minutes_per_minute,
                "detected": row.total("detected").as_json(),
                "written": row.total("written").as_json(),
                "suggestions": row.suggestions.as_json(),
                "songs": {
                    m.song: {
                        "detected": m.detected.as_json(),
                        "written": m.written.as_json(),
                        "suggestions": m.suggestions.as_json(),
                    }
                    for m in row.measures
                },
            }
            for row in rows
        ],
    }


def save(folder: Path, rows: list[Row], left_out: list[str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{datetime.now().strftime('%Y-%m-%d-%H%M%S')}.json"
    write_json(file, as_json(rows, left_out))
    return file


def suggested(found: Checked) -> str:
    """Right suggestions of each kind: note in another part, missing note, different note."""
    return ", ".join(f"{found.right[k]}/{found.total[k]}" for k in ("move", "add", "change"))


def markdown(rows: list[Row]) -> str:
    """The same table as in the terminal, for docs/evaluation.md."""
    lines = [
        "| Configuration | F1 heard | F1 heard, any track | F1 written | Octave errors | Right suggestions (other part, missing, different) "
        "| Time per minute |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        heard, written = row.total("detected"), row.total("written")
        time = f"{row.minutes_per_minute:.1f} min" if row.minutes_per_minute else "not timed"
        lines.append(
            f"| {row.config.name} | {heard.with_tracks.f1:.3f} | {heard.without_tracks.f1:.3f} | "
            f"{written.with_tracks.f1:.3f} | {heard.octave_share:.1%} | {suggested(row.suggestions)} | {time} |"
        )
    tracks = sorted({t for row in rows for t in row.total("written").tracks})
    if tracks:
        lines += ["", "F1 of the written tab by track:", "", "| Configuration | " + " | ".join(tracks) + " |"]
        lines.append("| --- |" + " --- |" * len(tracks))
        for row in rows:
            found = row.total("written").tracks
            cells = [f"{found[t].f1:.3f}" if t in found else "" for t in tracks]
            lines.append(f"| {row.config.name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
