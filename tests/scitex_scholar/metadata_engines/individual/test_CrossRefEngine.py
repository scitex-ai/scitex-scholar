"""Fields read from a Crossref work."""

from __future__ import annotations

import pytest

from scitex_scholar.metadata_engines.individual.CrossRefEngine import CrossRefEngine


@pytest.mark.parametrize(
    "page, first, last",
    [
        ("2278-2324", "2278", "2324"),
        ("e1005", "e1005", None),
        (None, None, None),
    ],
)
def test_the_page_range_is_read(page, first, last):
    # Arrange
    item = {"DOI": "10.1109/5.726791", "title": ["T"], "page": page}
    # Act
    publication = CrossRefEngine()._extract_metadata_from_item(item, "dict")[
        "publication"
    ]
    # Assert
    assert (publication["first_page"], publication["last_page"]) == (first, last)


def _work(doi, title, family, year, **fields):
    return {
        "DOI": doi,
        "title": [title],
        "author": [{"given": "A.", "family": family}],
        "published-print": {"date-parts": [[year]]},
        **fields,
    }


REVIEW = _work(
    "10.5/review", "A critical review of long ripples and their limits", "Critic", 2021
)
AFTER = _work("10.5/after", "Seizure prediction after surgery", "Smith", 2021)
BEFORE = _work("10.5/before", "Seizure prediction before surgery", "Smith", 2021)
NAMESAKE = _work("10.5/namesake", "Seizure prediction before surgery", "Roe", 2021)
TOOL = _work("10.5/tool", "Toolname", "Smith", 2021, subtitle=["Records With Ease"])


@pytest.mark.parametrize(
    "asked, works, doi",
    [
        ({"title": "long ripples"}, [REVIEW], None),
        ({"title": "Seizure prediction before surgery"}, [AFTER], None),
        ({"title": "Seizure prediction before surgery"}, [AFTER, BEFORE], "10.5/before"),
        (
            {"title": "Seizure prediction before surgery", "authors": ["Smith, A."]},
            [NAMESAKE, BEFORE],
            "10.5/before",
        ),
        ({"title": "Toolname: Records with ease"}, [TOOL], "10.5/tool"),
    ],
    ids=["contained", "other-word", "second-hit", "other-author", "subtitle-apart"],
)
def test_only_the_paper_of_the_whole_title_is_the_answer(service, asked, works, doi):
    # Arrange
    engine = CrossRefEngine()
    engine.base_url = service(lambda *_: (200, {"message": {"items": works}}))
    # Act
    record = engine.search(**asked)
    # Assert
    assert record["id"]["doi"] == doi


def test_a_group_is_among_the_authors(service):
    # Arrange
    work = _work("10.5/group", "Long ripples", "Smith", 2020)
    work["author"].append({"name": "The Example Study Group"})
    engine = CrossRefEngine()
    engine.base_url = service(lambda *_: (200, {"message": {"items": [work]}}))
    # Act
    record = engine.search(title="Long ripples")
    # Assert
    assert record["basic"]["authors"][-1] == "The Example Study Group"
