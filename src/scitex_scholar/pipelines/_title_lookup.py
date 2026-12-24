#!/usr/bin/env python3
"""Find the paper of a given title beside the search for its words.

The words of a title are common ones: a search for them brings back papers
that contain them somewhere, and a local database does not put the best match
first. So a query that reads like a title is also looked up as one, in the way
the enrichment of a BibTeX entry looks up its title.

The local and the public databases are both asked. A title has namesakes, and
one database alone may hold only the later one.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Coroutine, Dict, List, Optional, Sequence, Tuple

import scitex_logging as logging

from scitex_scholar.core import Paper
from scitex_scholar.pipelines._background import in_background
from scitex_scholar.pipelines._engine_results import read_answer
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

#: Seconds a quick local database has for a query that may be a title.
LOCAL_SECONDS = 4.0
#: Seconds all databases have for a title.
ONLINE_SECONDS = 12.0
#: Once the paper is found, seconds the search for its words may still take.
WAIT_AFTER_TITLE = 1.0


@dataclass
class TitleLookup:
    """What the lookup of one title brought."""

    papers: List[Paper] = field(default_factory=list)
    asked: List[str] = field(default_factory=list)
    found_by: List[str] = field(default_factory=list)
    answered: List[str] = field(default_factory=list)
    #: Public databases that refused, failed or were too slow.
    unanswered: List[str] = field(default_factory=list)
    #: Whether a paper of exactly this title is among ``papers``.
    found: bool = False

    def as_metadata(self) -> Dict[str, Any]:
        return {
            "sources_asked": self.asked,
            "sources_found": self.found_by,
            "sources_unanswered": self.unanswered,
        }


def title_lookup_for(
    query: str,
    is_title: bool,
    local: Dict[str, Any],
    online: Dict[str, Any],
) -> Tuple[Optional[Coroutine[Any, Any, TitleLookup]], bool]:
    """The title lookup a search for ``query`` needs, if any.

    Returns it, not started, and whether the query reads like a title. Any
    query of three words or more may be one: then the quick local databases
    tell, and the public ones are asked only when a paper has that title.
    """
    if is_title or looks_like_title(query):
        return look_up_title(query, local, online), True
    quick = {
        name: engine
        for name, engine in local.items()
        if getattr(engine, "quick_title_lookup", False)
    }
    if not quick or not may_be_title(query):
        return None, False
    return look_up_title(query, quick, online, only_if_local=True), False


async def look_up_title(
    title: str,
    local: Dict[str, Any],
    online: Dict[str, Any],
    only_if_local: bool = False,
    local_seconds: float = LOCAL_SECONDS,
    online_seconds: float = ONLINE_SECONDS,
) -> TitleLookup:
    """Papers called ``title``, of all years.

    Every database is asked, since each may hold only a namesake; with
    ``only_if_local`` the public ones only when a local one has the title. A
    slow local database is waited for no longer than the others.
    """
    lookup = TitleLookup()
    waiting: Dict[asyncio.Future, str] = {}

    def start(engines: Dict[str, Any]) -> None:
        for name, engine in engines.items():
            search = getattr(engine, "search_by_title", None)
            if search is not None:
                lookup.asked.append(name)
                waiting[in_background(lambda search=search: search(title))] = name

    def slow(name: str) -> bool:
        return name in local and not getattr(local[name], "quick_title_lookup", True)

    async def collect(seconds: float) -> None:
        loop = asyncio.get_running_loop()
        end = loop.time() + seconds
        only_slow = all(map(slow, waiting.values()))
        while waiting and loop.time() < end:
            if not only_slow and all(map(slow, waiting.values())):
                break
            done, _ = await asyncio.wait(
                waiting,
                timeout=end - loop.time(),
                return_when=asyncio.FIRST_COMPLETED,
            )
            for call in done:
                name = waiting.pop(call)
                if call.exception() is not None:
                    logger.warning(f"title lookup: {name} failed: {call.exception()}")
                    if name in online:
                        lookup.unanswered.append(name)
                    continue
                lookup.answered.append(name)
                _take(lookup, title, name, read_answer(call.result(), name, {}))

    start(local)
    if only_if_local:
        await collect(local_seconds)
        if not lookup.found:
            return lookup
    start(online)
    await collect(online_seconds)
    lookup.unanswered += [name for name in waiting.values() if name in online]
    return lookup


def _take(lookup: TitleLookup, title: str, name: str, papers: Sequence[Paper]) -> None:
    scores = [title_score(title, paper.metadata.basic.title) for paper in papers]
    fitting = [paper for paper, score in zip(papers, scores) if score]
    if fitting:
        lookup.papers.extend(fitting)
        lookup.found_by.append(name)
    lookup.found = lookup.found or SAME_TITLE in scores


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
            and title_task.result().found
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
