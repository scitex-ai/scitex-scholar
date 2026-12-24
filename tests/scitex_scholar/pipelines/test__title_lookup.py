"""The lookup of a title beside the search for its words."""

import asyncio
import time

import pytest

from scitex_scholar.pipelines._title_lookup import look_up_title, settle
from scitex_scholar.pipelines.ScholarPipelineSearchParallel import (
    ScholarPipelineSearchParallel,
)

TITLE = "Attention is all you need"


class _Database:
    """Knows some titles and takes its time."""

    def __init__(self, titles=(), seconds=0.0, keyword_seconds=0.0, fails=False):
        self.titles, self.seconds, self.fails = titles, seconds, fails
        self.keyword_seconds = keyword_seconds
        self.asked = []

    def _answer(self):
        return [
            {"id": {"doi": f"10.1/{n}"}, "basic": {"title": title}, "publication": {}}
            for n, title in enumerate(self.titles)
        ]

    def search_by_title(self, title, filters=None):
        self.asked.append(title)
        time.sleep(self.seconds)
        if self.fails:
            raise ConnectionError("no answer")
        return self._answer()

    def search_by_keywords(self, query, filters=None, max_results=100):
        time.sleep(self.keyword_seconds)
        return self._answer() or [
            {"id": {"doi": "10.1/x"}, "basic": {"title": "Other"}, "publication": {}}
        ]


def _look_up(local, online, **seconds):
    return asyncio.run(
        look_up_title(
            TITLE,
            local={"local": local},
            online={"online": online},
            filters={},
            source_filters={},
            **seconds,
        )
    )


def test_a_public_database_is_not_asked_when_a_local_one_has_the_title():
    # Arrange
    online = _Database([TITLE])
    # Act
    _look_up(_Database([TITLE]), online)
    # Assert
    assert online.asked == []


@pytest.mark.parametrize(
    "local",
    [_Database(["Other"]), _Database([f"{TITLE}: a survey"]), _Database(fails=True)],
    ids=["other titles", "a longer title", "fails"],
)
def test_a_public_database_is_asked_when_no_local_one_has_the_title(local):
    # Arrange
    online = _Database([TITLE])
    # Act
    lookup = _look_up(local, online)
    # Assert
    assert (lookup.exact, "online" in lookup.found_by) == (True, True)


def test_a_slow_local_database_does_not_hold_up_the_public_one():
    # Arrange
    start = time.monotonic()
    # Act
    _look_up(_Database([TITLE], seconds=3), _Database([TITLE]), local_seconds=0.1)
    # Assert
    assert time.monotonic() - start < 2


def test_papers_of_other_titles_are_not_taken():
    # Arrange
    database = _Database(["Attention in children", TITLE])
    # Act
    lookup = _look_up(database, _Database())
    # Assert
    assert [paper.metadata.basic.title for paper in lookup.papers] == [TITLE]


def test_settle_names_the_engines_it_left_behind():
    # Arrange
    async def run():
        async def engine(seconds):
            await asyncio.sleep(seconds)

        found = look_up_title(TITLE, {"l": _Database([TITLE])}, {}, {}, {})
        tasks = {
            "quick": asyncio.ensure_future(engine(0)),
            "slow": asyncio.ensure_future(engine(5)),
        }
        return await settle(tasks, asyncio.ensure_future(found), seconds=0.2)

    # Act
    late = asyncio.run(run())
    # Assert
    assert late == ["slow"]


def test_settle_waits_for_every_engine_when_the_title_is_not_found():
    # Arrange
    async def run():
        async def engine():
            await asyncio.sleep(0.4)

        found = look_up_title(TITLE, {"l": _Database()}, {}, {}, {})
        tasks = {"slow": asyncio.ensure_future(engine())}
        return await settle(tasks, asyncio.ensure_future(found), seconds=0.0)

    # Act
    late = asyncio.run(run())
    # Assert
    assert late == []


def _pipeline(**databases):
    return ScholarPipelineSearchParallel(
        engines=databases,
        source_tiers={"primary": ["CrossRefLocal"], "online_fallback": ["CrossRef"]},
    )


def test_a_search_for_a_title_shows_the_paper_only_a_public_database_has():
    # Arrange
    pipeline = _pipeline(CrossRefLocal=_Database(), CrossRef=_Database([TITLE]))
    # Act
    found = asyncio.run(pipeline.search_async(query=TITLE))
    # Assert
    assert [paper["title"] for paper in found["results"]] == [TITLE, "Other"]


def test_a_search_for_keywords_does_not_ask_a_public_database():
    # Arrange
    online = _Database([TITLE])
    pipeline = _pipeline(CrossRefLocal=_Database(), CrossRef=online)
    # Act
    asyncio.run(pipeline.search_async(query="hippocampus sharp wave ripples"))
    # Assert
    assert online.asked == []


def test_a_chosen_source_is_the_only_one_asked_for_the_title():
    # Arrange
    online = _Database([TITLE])
    pipeline = _pipeline(CrossRefLocal=_Database(), CrossRef=online)
    # Act
    asyncio.run(pipeline.search_async(query=TITLE, sources=["CrossRefLocal"]))
    # Assert
    assert online.asked == []
