"""A call nobody waits for does not hold up the program."""

import asyncio
import time

import pytest

from scitex_scholar.pipelines._background import in_background


async def _awaited(call):
    return await in_background(call)


def test_the_result_of_the_call_is_returned():
    # Arrange
    # Act
    result = asyncio.run(_awaited(lambda: 42))
    # Assert
    assert result == 42


def test_the_error_of_the_call_is_raised():
    # Arrange
    def fail():
        raise KeyError("x")

    # Act
    def run():
        return asyncio.run(_awaited(fail))

    # Assert
    with pytest.raises(KeyError):
        run()


def test_the_event_loop_ends_while_the_call_still_runs():
    # Arrange
    async def give_up():
        await asyncio.wait({in_background(lambda: time.sleep(3))}, timeout=0.1)

    start = time.monotonic()
    # Act
    asyncio.run(give_up())
    # Assert
    assert time.monotonic() - start < 2
