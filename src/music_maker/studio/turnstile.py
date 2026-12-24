"""Lets a few pieces of the server's own work through at once, so that nobody takes it from the others."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import HTTPException

BUSY = "The server is busy with other requests. Try again in a moment."


class Turnstile:
    """Waiting holds no thread. After ``patience`` seconds, or behind too many, the answer is 429."""

    def __init__(self, each: int, together: int, patience: float = 10, line: int = 60, crowd: int = 200):
        """``line`` and ``crowd`` are how many requests may wait, of one user and in all."""
        self._each, self._patience, self._line, self._crowd = each, patience, line, crowd
        self._all = asyncio.Semaphore(together)
        self._waiting = 0
        # Those with a request inside or waiting: their own semaphore and how many of both.
        self._own: dict[str, list] = {}

    async def enter(self, name: str) -> Callable[[], None]:
        """Wait for a turn. What is returned gives it back, and may be called again without harm."""
        own = self._own.setdefault(name, [asyncio.Semaphore(self._each), 0])
        if own[1] >= self._each + self._line or self._waiting >= self._crowd:
            self._gone(name)
            raise HTTPException(429, BUSY)
        own[1] += 1
        self._waiting += 1
        try:
            async with asyncio.timeout(self._patience):
                await own[0].acquire()  # first, so that who waits for their own keeps nobody else waiting
                try:
                    await self._all.acquire()
                except BaseException:
                    own[0].release()
                    raise
        except BaseException as e:
            own[1] -= 1
            self._gone(name)
            if isinstance(e, TimeoutError):
                raise HTTPException(429, BUSY) from None
            raise
        finally:
            self._waiting -= 1
        inside = True

        def leave() -> None:
            nonlocal inside
            if inside:
                inside = False
                self._all.release()
                own[0].release()
                own[1] -= 1
                self._gone(name)

        return leave

    def _gone(self, name: str) -> None:
        """Strangers come from any number of addresses, so nothing is kept of those who left."""
        if not self._own[name][1]:
            del self._own[name]

    @asynccontextmanager
    async def through(self, name: str) -> AsyncIterator[None]:
        leave = await self.enter(name)
        try:
            yield
        finally:
            leave()
