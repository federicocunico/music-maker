"""Join the staves of a system into tracks, and find the same tracks in every system.

A sheet may hide the staves that have nothing to play. The tracks are then the shortest list that
contains every system in order; where a system fits it in more than one way, that is a doubt.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from .systems import Row, System

# What cannot be the same track, and what speaks against it a little.
NEVER, DIFFERS = math.inf, 1.0


@dataclass
class Group:
    """The rows of one track in one system."""

    rows: list[int]  # their places in the system
    name: str = ""
    track: int = -1  # which track of the sheet this is
    staves: list[int] = field(default_factory=list)  # which staff of the track each row is
    unsure: bool = False


@dataclass
class Track:
    kinds: list[tuple[str, int | None]]  # kind of each staff, and its strings
    clefs: list[set[str | None]]  # those seen on each staff
    names: list[str] = field(default_factory=list)  # as printed, the first one first


@dataclass
class Shown:
    """A system and the tracks that it shows."""

    system: System
    groups: list[Group]

    @property
    def kinds(self) -> list[tuple[str, int | None]]:
        return [kind_of(row) for row in self.system.rows]

    def rows_of(self, group: Group) -> list[Row]:
        return [self.system.rows[i] for i in group.rows]


def kind_of(row: Row) -> tuple[str, int | None]:
    return row.staff.kind, row.strings


def find_tracks(systems: Sequence[System]) -> tuple[list[Track], list[Shown]]:
    """The tracks of a sheet, and which of them each system shows."""
    shown = [Shown(system, group_rows(system)) for system in systems]
    # The first system usually shows and names everything; if another one shows more, that one leads.
    most = max(len(s.kinds) for s in shown)
    full = [s for s in shown if len(s.kinds) == most]
    lead = next((s for s in full if any(g.name for g in s.groups)), full[0])
    tracks = [new_track(lead, group) for group in lead.groups]
    for each in full:
        if shows_all(each, tracks):
            learn(tracks, each, lead)
    for each in sorted(shown, key=lambda s: -len(s.kinds)):
        if not place(each, tracks):
            widen(tracks, each)
    for each in shown:
        place(each, tracks)
    count_strings(tracks, shown)
    for each in shown:
        place(each, tracks)
    # Where several tracks are possible, take the one that is certain in the most systems.
    sure = [sum(g.track == i and not g.unsure for s in shown for g in s.groups) for i in range(len(tracks))]
    lean = [0.01 * (1 - n / len(shown)) for n in sure]
    for each in shown:
        if any(g.unsure for g in each.groups):
            place(each, tracks, lean)
    return tracks, shown


def count_strings(tracks: Sequence[Track], shown: Sequence[Shown]) -> None:
    """A tab has as many strings as most of its rows have lines. In a picture one may miss a line."""
    seen: dict[tuple[int, int], Counter] = defaultdict(Counter)
    for each in shown:
        for group in each.groups:
            for row, k in zip(each.rows_of(group), group.staves, strict=True):
                seen[group.track, k][row.strings] += 1
    for (i, k), counts in seen.items():
        kind, strings = tracks[i].kinds[k]
        if strings:
            tracks[i].kinds[k] = kind, max(counts, key=lambda n: (counts[n], n == strings))


def new_track(shown: Shown, group: Group) -> Track:
    rows = shown.rows_of(group)
    return Track([kind_of(r) for r in rows], [{r.clef} for r in rows], [group.name] if group.name else [])


def shows_all(shown: Shown, tracks: Sequence[Track]) -> bool:
    """Does a system have the staves of all tracks, and not as many staves of other tracks?

    Its names may all be new, because many programs print short ones after the first system. When
    only some of them are new, they belong to tracks that were hidden before.
    """
    if shown.kinds != [kind for track in tracks for kind in track.kinds]:
        return False
    known, at = [], 0
    for track in tracks:
        name = next(
            (g.name for g in shown.groups if g.name and g.rows[0] in (at, at + 1)[: len(track.kinds)]), ""
        )
        if name and track.names:
            known.append(name in track.names)
        at += len(track.kinds)
    return all(known) or not any(known)


def learn(tracks: Sequence[Track], shown: Shown, lead: Shown) -> None:
    """Take clefs and the other forms of the names from a system that shows every staff."""
    for track, group in zip(tracks, lead.groups, strict=True):
        for seen, i in zip(track.clefs, group.rows, strict=True):
            seen.add(shown.system.rows[i].clef)
        for other in shown.groups:
            if other.rows == group.rows and other.name and other.name not in track.names:
                track.names.append(other.name)


# --- the tracks of one system ----------------------------------------------------


def group_rows(system: System) -> list[Group]:
    """A tab belongs to the staff over it, and two staves of a piano belong together."""
    rows, names = system.rows, names_of(system)
    held = held_rows(system)
    groups: list[Group] = []
    for i, row in enumerate(rows):
        last = groups[-1].rows if groups else []
        if row.kind == "tab" and [rows[k].kind for k in last] == ["staff"]:
            alone = (i, i) in held or (i - 1, i - 1) in held
            joins = not (own_name(system, names, i) and own_name(system, names, i - 1)) and not alone
        else:
            joins = is_pair(system, names, held, last, i)
        if joins:
            groups[-1].rows.append(i)
        else:
            groups.append(Group([i]))
    half = 0.5 * system.space
    for group in groups:
        top, bottom = rows[group.rows[0]].top - half, rows[group.rows[-1]].bottom + half
        group.name = " ".join(text for y, text in names if top < y < bottom)
    return groups


def names_of(system: System) -> list[tuple[float, str]]:
    """What is written at the left of a system, with the height of its middle."""
    space = system.space
    return sorted(
        (w.y, w.text)
        for w in system.words
        if w.x1 < system.x0 + 0.2 * space
        and w.x0 > system.x0 - 30 * space
        and system.top - space < w.y < system.bottom + space
        and re.search(r"[^\W\d_]", w.text)
    )


def own_name(system: System, names: Sequence[tuple[float, str]], i: int) -> bool:
    """Does a name stand at the middle of this row, and not between two of them?"""
    return any(abs(y - system.rows[i].middle) < 0.6 * system.space for y, _ in names)


def held_rows(system: System) -> set[tuple[int, int]]:
    """First and last row of every brace and bracket at the left of the system."""
    space, rows = system.space, system.rows
    marks = [(q.x0, q.y0, q.y1) for q in system.page.symbols if q.name == "brace"]
    marks += [
        (u.x, u.y0, u.y1)
        for u in system.page.uprights
        if -4 * space < u.x - system.x0 < -0.15 * space and u.y1 - u.y0 > 3 * space
    ]
    found = set()
    for x, y0, y1 in marks:
        if not -8 * space < x - system.x0 < 0.2 * space:
            continue
        first = min(range(len(rows)), key=lambda i: abs(rows[i].top - y0))
        last = min(range(len(rows)), key=lambda i: abs(rows[i].bottom - y1))
        near = 1.2 * space
        if first <= last and abs(rows[first].top - y0) < near and abs(rows[last].bottom - y1) < near:
            found.add((first, last))
    return found


def is_pair(
    system: System, names: Sequence[tuple[float, str]], held: set[tuple[int, int]], last: list[int], i: int
) -> bool:
    """Are this row and the one before it the two staves of a piano?"""
    rows = system.rows
    if len(last) != 1 or rows[i].kind != "staff" or rows[last[0]].kind != "staff":
        return False
    if i + 1 < len(rows) and rows[i + 1].kind == "tab" and (i, i + 1) in held:
        return False
    own = [own_name(system, names, k) for k in (i - 1, i)]
    if (i - 1, i) in held:
        return not all(own)
    top, bottom = rows[i - 1].top, rows[i].bottom
    inside = [y for y, _ in names if top < y < bottom]
    if inside:
        return len(inside) == 1 and abs(inside[0] - (top + bottom) / 2) < 1.3 * system.space
    if names:
        return False
    # Without names: bar lines that go on between these two staves and not between all of them.
    through = [lines_go_on(system, k) for k in range(len(rows) - 1)]
    clefs = (rows[i - 1].clef, rows[i].clef)
    return through[i - 1] and (len(rows) == 2 or not all(through)) and clefs == ("G", "F")


def lines_go_on(system: System, i: int) -> bool:
    """Do the bar lines cross the place between this row and the next?"""
    space = system.space
    top, bottom = system.rows[i].bottom + 0.3 * space, system.rows[i + 1].top - 0.3 * space
    ends = [b.x1 for b in system.bars]
    crossed = sum(
        any(abs(u.x - x) < 0.8 * space and u.y0 < top and u.y1 > bottom for u in system.page.uprights)
        for x in ends
    )
    return crossed >= 0.6 * len(ends)


# --- the same track in other systems ---------------------------------------------


def place(shown: Shown, tracks: Sequence[Track], lean: Sequence[float] | None = None) -> bool:
    """Find the track of every group, in the order of the list. False when they do not fit.

    ``lean`` is a very small cost for each track, to choose between those that fit equally well.
    """
    lean = lean or [0.0] * len(tracks)
    if shows_all(shown, tracks):
        shown.groups = list(all_shown(shown.groups, tracks))
        return True
    slots = [(i, list(range(len(track.kinds)))) for i, track in enumerate(tracks)]
    if line_up(shown, shown.groups, tracks, slots, lean):
        return True
    # Perhaps one staff of a track is hidden, and the other is shown.
    slots = [(i, [k]) for i, track in enumerate(tracks) for k in range(len(track.kinds))]
    single = [Group([i], group.name) for group in shown.groups for i in group.rows]
    return line_up(shown, single, tracks, slots, lean)


def all_shown(groups: Sequence[Group], tracks: Sequence[Track]) -> Iterator[Group]:
    """The groups of a system with every staff of the sheet: nothing is hidden, so nothing is in doubt."""
    at = 0
    for i, track in enumerate(tracks):
        rows = list(range(at, at + len(track.kinds)))
        name = next((g.name for g in groups if g.name and g.rows[0] in rows), "")
        yield Group(rows, name, i, list(range(len(rows))))
        at += len(rows)


def line_up(
    shown: Shown,
    groups: list[Group],
    tracks: Sequence[Track],
    slots: Sequence[tuple[int, list[int]]],
    lean: Sequence[float],
) -> bool:
    """Put the groups on the slots in order, at the lowest cost, and note where there was a choice."""
    named = any(g.name in track.names for g in groups if g.name for track in tracks)
    costs = [
        [cost(shown.rows_of(group), group.name, tracks[i], staves, named) for i, staves in slots]
        for group in groups
    ]
    first, last = best_places(costs), best_places([row[::-1] for row in costs[::-1]])
    if first is None or last is None:
        return False
    last = [len(slots) - 1 - k for k in last[::-1]]
    chosen = best_places([[c + lean[i] for c, (i, _) in zip(row, slots, strict=True)] for row in costs])
    for i, group in enumerate(groups):
        group.track, group.staves = slots[chosen[i]]
        group.unsure = first[i] != last[i] or costs[i][chosen[i]] >= DIFFERS
    shown.groups = groups
    return True


def best_places(costs: Sequence[Sequence[float]]) -> list[int] | None:
    """For each row a later column than for the row before, at the lowest sum, and the earliest such."""
    many = len(costs[0])
    best = [[0.0] * (many + 1)]
    for row in costs:
        line = [NEVER]
        for k in range(many):
            line.append(min(line[k], best[-1][k] + row[k]))
        best.append(line)
    if best[-1][many] == NEVER:
        return None
    places, k = [], many
    for i in range(len(costs), 0, -1):
        while k > 0 and best[i][k - 1] <= best[i][k]:
            k -= 1
        k -= 1
        places.append(k)
    return places[::-1]


def cost(rows: Sequence[Row], name: str, track: Track, staves: Sequence[int], named: bool) -> float:
    """How little a group looks like (some staves of) a track. ``named``: the names repeat exactly."""
    if len(rows) != len(staves):
        return NEVER
    total = 0.0
    for row, k in zip(rows, staves, strict=True):
        kind, strings = track.kinds[k]
        if row.staff.kind != kind:
            return NEVER
        seen = track.clefs[k]
        if (row.clef == "drums") != ("drums" in seen) and row.clef and None not in seen:
            return NEVER
        total += DIFFERS * (row.strings != strings)
        total += DIFFERS * (kind == "staff" and bool(row.clef) and None not in seen and row.clef not in seen)
    if name and track.names:
        if name in track.names:
            return 0.0
        if named:
            return NEVER
        return 0.1 * total + (0 if any(is_short(name, other) for other in track.names) else DIFFERS)
    return total


def is_short(a: str, b: str) -> bool:
    """Is one name a short form of the other, as jz.guit. is of Jazz Guitar?"""
    short, full = sorted((re.sub(r"[\W_]", "", n.lower()) for n in (a, b)), key=len)
    letters = iter(full)
    return bool(short) and short[0] == full[0] and all(letter in letters for letter in short)


def widen(tracks: list[Track], shown: Shown) -> None:
    """Add the tracks that no system before has shown, each at its place in the order."""
    named = any(g.name in track.names for g in shown.groups if g.name for track in tracks)
    fits = [
        [
            0.0 if (c := cost(shown.rows_of(g), g.name, t, range(len(t.kinds)), named)) == NEVER else 9 - c
            for t in tracks
        ]
        for g in shown.groups
    ]
    n, m = len(shown.groups), len(tracks)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n):
        for k in range(m):
            both = best[i][k] + fits[i][k] if fits[i][k] else 0.0
            best[i + 1][k + 1] = max(best[i][k + 1], best[i + 1][k], both)
    i, k = n, m
    while i:
        fit = fits[i - 1][k - 1] if k else 0.0
        if fit and best[i][k] == best[i - 1][k - 1] + fit:
            i, k = i - 1, k - 1
        elif k and best[i][k] == best[i][k - 1]:
            k -= 1
        else:
            tracks.insert(k, new_track(shown, shown.groups[i - 1]))
            i -= 1
