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


def _look_up(local, online, **options):
    return asyncio.run(
        look_up_title(
            TITLE, local={"local": local}, online={"online": online}, **options
        )
    )


@pytest.mark.parametrize(
    "local",
    [_Database([TITLE]), _Database(["Other"]), _Database(fails=True)],
    ids=["has a namesake", "other titles", "fails"],
)
def test_a_public_database_is_always_asked_for_a_title(local):
    # Arrange
    online = _Database([TITLE])
    # Act
    lookup = _look_up(local, online)
    # Assert
    assert (lookup.found, "online" in lookup.found_by) == (True, True)


@pytest.mark.parametrize(("titles", "asked"), [([], []), ([TITLE], [TITLE])])
def test_keywords_go_to_a_public_database_only_when_a_local_paper_is_called_so(
    titles, asked
):
    # Arrange
    online = _Database([TITLE])
    # Act
    _look_up(_Database(titles), online, only_if_local=True)
    # Assert
    assert online.asked == asked


def test_a_slow_local_database_does_not_hold_up_the_others():
    # Arrange
    slow = _Database([TITLE], seconds=3)
    slow.quick_title_lookup = False
    start = time.monotonic()
    # Act
    _look_up(slow, _Database([TITLE]))
    # Assert
    assert time.monotonic() - start < 2


@pytest.mark.parametrize(
    "online",
    [_Database(fails=True), _Database([TITLE], seconds=2)],
    ids=["fails", "too slow"],
)
def test_a_public_database_without_an_answer_is_named(online):
    # Arrange
    # Act
    lookup = _look_up(_Database([TITLE]), online, online_seconds=0.3)
    # Assert
    assert lookup.unanswered == ["online"]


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

        found = look_up_title(TITLE, {"l": _Database([TITLE])}, {})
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

        found = look_up_title(TITLE, {"l": _Database()}, {})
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
