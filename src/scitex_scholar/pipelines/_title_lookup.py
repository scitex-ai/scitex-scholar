#!/usr/bin/env python3
"""Find the paper of a given title beside the search for its words.

The words of a title are common ones: a search for them brings back papers
that contain them somewhere, and a local database does not put the best match
first. So a query that reads like a title is also looked up as one, in the way
the enrichment of a BibTeX entry looks up its title: in the local databases,
and only when none of them has it, in the public ones.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Coroutine, Dict, List, Optional, Sequence, Tuple

import scitex_logging as logging

from scitex_scholar.core import Paper
from scitex_scholar.pipelines._background import in_background
from scitex_scholar.pipelines._engine_results import read_answer
from scitex_scholar.pipelines._search_thresholds import engine_filters
from scitex_scholar.pipelines._title_match import (
    SAME_TITLE,
    looks_like_title,
    may_be_title,
    title_score,
)

logger = logging.getLogger(__name__)

__all__ = [
    "TitleLookup",
    "WAIT_AFTER_TITLE",
    "look_up_title",
    "settle",
    "title_lookup_for",
]

#: Seconds the local databases have for a title before the public ones are
#: asked, too, and seconds the public ones have.
LOCAL_SECONDS = 2.0
ONLINE_SECONDS = 10.0
#: Once the paper is found, seconds the search for its words may still take.
WAIT_AFTER_TITLE = 3.0


@dataclass
class TitleLookup:
    """What the lookup of one title brought."""

    papers: List[Paper] = field(default_factory=list)
    asked: List[str] = field(default_factory=list)
    found_by: List[str] = field(default_factory=list)
    exact: bool = False

    def as_metadata(self) -> Dict[str, Any]:
        return {
            "exact": self.exact,
            "sources_asked": self.asked,
            "sources_found": self.found_by,
        }


def title_lookup_for(
    query: str,
    is_title: bool,
    local: Dict[str, Any],
    online: Dict[str, Any],
    filters: Dict[str, Any],
    undated: Optional[List[Paper]] = None,
) -> Tuple[Optional[Coroutine[Any, Any, TitleLookup]], bool]:
    """The title lookup a search for ``query`` needs, if any.

    Returns it, not started, and whether the query reads like a title. The
    public databases are asked only then. Of three words or more any query
    might be a title; the local databases that tell quickly are asked.
    """
    reads_like_title = is_title or looks_like_title(query)
    if not reads_like_title and not may_be_title(query):
        return None, False
    if not reads_like_title:
        local = {
            name: engine
            for name, engine in local.items()
            if getattr(engine, "quick_title_lookup", False)
        }
        online = {}
        if not local:
            return None, False
    lookup = look_up_title(
        query,
        local=local,
        online=online,
        filters=filters,
        source_filters=engine_filters(filters),
        undated=undated,
    )
    return lookup, reads_like_title


async def look_up_title(
    title: str,
    local: Dict[str, Any],
    online: Dict[str, Any],
    filters: Dict[str, Any],
    source_filters: Dict[str, Any],
    undated: Optional[List[Paper]] = None,
    local_seconds: float = LOCAL_SECONDS,
    online_seconds: float = ONLINE_SECONDS,
) -> TitleLookup:
    """Papers called ``title``: from ``local``, else also from ``online``.

    Only papers whose title fits are returned. The lookup ends with the first
    exact hit; a database that has not answered in time is left behind.
    """
    lookup = TitleLookup()
    waiting: Dict[asyncio.Future, str] = {}

    def start(engines: Dict[str, Any]) -> None:
        for name, engine in engines.items():
            search = getattr(engine, "search_by_title", None)
            if search is None:
                continue
            lookup.asked.append(name)
            call = in_background(
                lambda search=search: search(title, filters=source_filters)
            )
            waiting[call] = name

    async def collect(seconds: float) -> None:
        loop = asyncio.get_running_loop()
        end = loop.time() + seconds
        while waiting and not lookup.exact and loop.time() < end:
            done, _ = await asyncio.wait(
                waiting,
                timeout=end - loop.time(),
                return_when=asyncio.FIRST_COMPLETED,
            )
            for call in done:
                name = waiting.pop(call)
                if call.exception() is not None:
                    logger.warning(f"title lookup: {name} failed: {call.exception()}")
                    continue
                dateless: List[Paper] = []
                papers = read_answer(call.result(), name, filters, dateless)
                _take(lookup, title, name, papers)
                if undated is not None:
                    undated.extend(
                        paper
                        for paper in dateless
                        if title_score(title, paper.metadata.basic.title)
                    )

    start(local)
    await collect(local_seconds)
    if not lookup.exact and online:
        start(online)
        await collect(online_seconds)
    return lookup


def _take(lookup: TitleLookup, title: str, name: str, papers: Sequence[Paper]) -> None:
    scores = [title_score(title, paper.metadata.basic.title) for paper in papers]
    fitting = [paper for paper, score in zip(papers, scores) if score]
    if fitting:
        lookup.papers.extend(fitting)
        lookup.found_by.append(name)
    lookup.exact = lookup.exact or SAME_TITLE in scores


async def settle(
    tasks: Dict[str, asyncio.Task],
    title_task: Optional["asyncio.Task[TitleLookup]"],
    seconds: float = WAIT_AFTER_TITLE,
) -> List[str]:
    """Wait for the engines; once the title is found, no longer than ``seconds``.

    Returns the names of the engines that were not waited for.
    """
    engines = asyncio.ensure_future(asyncio.wait(tasks.values()))
    if title_task is not None:
        await asyncio.wait({engines, title_task}, return_when=asyncio.FIRST_COMPLETED)
        if (
            title_task.done()
            and title_task.exception() is None
            and title_task.result().exact
        ):
            await asyncio.wait({engines}, timeout=seconds)
        else:
            await engines
    else:
        await engines
    late = [name for name, task in tasks.items() if not task.done()]
    for name in late:
        tasks[name].cancel()
    if late:
        engines.cancel()
        await asyncio.gather(engines, *(tasks[n] for n in late), return_exceptions=True)
    return late


# EOF
