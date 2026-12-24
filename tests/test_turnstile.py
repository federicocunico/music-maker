"""How many pieces of work go through at once, and what happens to the others."""

import asyncio

import pytest
from fastapi import HTTPException

from music_maker.studio.turnstile import Turnstile


def test_a_few_of_each_and_in_all_and_nothing_is_kept_of_those_who_left():
    turnstile, inside, most = Turnstile(2, 5), {}, {"one": 0, "all": 0}

    async def work(name):
        async with turnstile.through(name):
            inside[name] = inside.get(name, 0) + 1
            most["one"], most["all"] = max(most["one"], inside[name]), max(most["all"], sum(inside.values()))
            await asyncio.sleep(0.001)
            inside[name] -= 1

    async def everyone():
        await asyncio.gather(*(work("marta") for _ in range(20)), *(work(f"user {n % 6}") for n in range(90)))

    asyncio.run(everyone())
    assert most == {"one": 2, "all": 5} and not turnstile._own


def test_waiting_too_long_or_behind_too_many_is_refused_and_leaves_the_places_free():
    async def scene():
        turnstile = Turnstile(1, 1, patience=0.05, line=1)
        leave = await turnstile.enter("marta")
        waiting = asyncio.create_task(turnstile.enter("marta"))
        await asyncio.sleep(0)
        for late in (turnstile.enter("marta"), waiting, turnstile.enter("luca")):
            with pytest.raises(HTTPException) as said:
                await late
            assert said.value.status_code == 429
        leave()
        leave()  # again, without harm
        (await turnstile.enter("luca"))()
        assert not turnstile._own and turnstile._all._value == 1

    asyncio.run(scene())


def test_who_goes_away_while_waiting_takes_no_place():
    async def scene():
        turnstile = Turnstile(1, 1)
        leave = await turnstile.enter("marta")
        gone = [asyncio.create_task(turnstile.enter(name)) for name in ("marta", "luca")]
        await asyncio.sleep(0)
        for task in gone:
            task.cancel()
        await asyncio.gather(*gone, return_exceptions=True)
        leave()
        async with asyncio.timeout(1):
            (await turnstile.enter("anna"))()
        assert not turnstile._own

    asyncio.run(scene())
