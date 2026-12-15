#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_scholar/test__operations.py

"""The request-sized operations answer inside their deadline."""

from __future__ import annotations

import asyncio
import time

from scitex_scholar._operations import _run_bounded


def test_a_result_is_handed_over_while_an_executor_thread_still_runs():
    # Arrange: a finished coroutine that left a slow blocking call behind,
    # as a timed-out search engine does
    async def work():
        asyncio.get_running_loop().run_in_executor(None, time.sleep, 3)
        return "done"

    start = time.monotonic()
    # Act
    finished, result = _run_bounded(work, 2.5)
    elapsed = time.monotonic() - start
    # Assert
    assert (finished, result, elapsed < 1.5) == (True, "done", True)


def test_a_coroutine_past_its_deadline_is_reported_unfinished():
    # Arrange
    async def work():
        await asyncio.sleep(2)
        return "late"

    # Act
    finished, result = _run_bounded(work, 0.2)
    # Assert
    assert (finished, result) == (False, None)


# EOF
