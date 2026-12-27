"""What the readers of notes share: one staff in one system, and what they give back.

``notes.read`` goes through the sheet and builds a Row for each staff of each system. Staves and
drums are read by ``written.read_row``, tabs by ``tab.read_row``; both return one BarNotes for each
bar of the row, in order.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .page import Page


@dataclass(frozen=True)
class Space:
    """One bar of a row, from its left bar line to its right one."""

    index: int  # in the whole sheet, from 0
    x0: float
    x1: float
    time: tuple[int, int]


@dataclass(frozen=True)
class Row:
    """One staff in one system."""

    page: Page
    staff: dict  # its entry in ``staves`` of staves.json: id, kind, strings, tuning, capo
    lines: tuple[float, ...]  # from the top
    x0: float
    x1: float
    bars: tuple[Space, ...]
    # How far up and down its own signs can be: half way to the staves of the same system beside it.
    top: float
    bottom: float

    @property
    def space(self) -> float:
        """Between two lines: what everything else on the staff is measured with."""
        return (self.lines[-1] - self.lines[0]) / (len(self.lines) - 1)


@dataclass
class BarNotes:
    """One bar as read from one row: ``voices`` as in notes.json, and what is doubtful in it."""

    voices: list[list[dict]] = field(default_factory=list)
    estimated: bool = False
    # Each has reason and text, and start when it is about one beat.
    doubts: list[dict] = field(default_factory=list)
