#!/usr/bin/env python3
"""How far the literature of the local databases reaches.

A search in a copy of a database cannot find what was published after the
copy was made. The search says so with its results.
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

import scitex_logging as logging

from scitex_scholar.pipelines._background import in_background

logger = logging.getLogger(__name__)

__all__ = ["reach_of", "read_reach"]

#: Seconds the databases have to answer. The search does not wait longer.
SECONDS = 2.0

_UNKNOWN: Dict[str, Optional[str]] = {"newest_publication": None, "updated": None}


def read_reach(status: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """The dates in the status report of a local database."""

    def first(*names: str) -> Optional[str]:
        return next((str(status[name]) for name in names if status.get(name)), None)

    return {
        "newest_publication": first("newest_publication", "newest_publication_date"),
        "updated": first("last_sync_date", "release"),
    }


async def reach_of(
    engines: Dict[str, Any], seconds: float = SECONDS
) -> Dict[str, Dict[str, Optional[str]]]:
    """For each local database of ``engines`` its newest publication and date.

    Both are None when the database does not tell.
    """
    calls = {
        in_background(engine.literature_reach): name
        for name, engine in engines.items()
        if hasattr(engine, "literature_reach")
    }
    reach = {name: dict(_UNKNOWN) for name in calls.values()}
    if calls:
        done, _ = await asyncio.wait(calls, timeout=seconds)
        for call in done:
            if call.exception() is None:
                reach[calls[call]] = call.result()
            else:
                logger.warning(f"{calls[call]} gave no status: {call.exception()}")
    return reach


# EOF
