"""Upright strokes of playing signs, which would pass for stems beside a tab.

    without_signs(page, hooks)   the page as the lengths are read from it

The dashed line behind "P.M." ends in a small hook, which ``labels`` finds, and a stroke of the hand
is an arrow.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace

from .page import Page, Point, Upright


def without_signs(page: Page, hooks: Iterable[Upright]) -> Page:
    known = {id(hook) for hook in hooks}
    heads = [block.points for block in page.blocks if len(block.points) == 3]
    kept = [u for u in page.uprights if id(u) not in known and not any(is_shaft(u, h) for h in heads)]
    return replace(page, uprights=kept)


def is_shaft(stroke: Upright, head: Sequence[Point]) -> bool:
    """Does a stroke end in the middle of this arrowhead?"""
    xs, ys = zip(*head, strict=True)
    middle, high = (min(xs) + max(xs)) / 2, max(ys) - min(ys)
    ends = any(min(ys) - 0.2 * high < y < max(ys) + 0.2 * high for y in (stroke.y0, stroke.y1))
    return ends and abs(stroke.x - middle) < 0.2 * high and stroke.y1 - stroke.y0 > high
