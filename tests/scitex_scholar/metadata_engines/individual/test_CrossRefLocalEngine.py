"""Fields read from a work of the local Crossref copy."""

from __future__ import annotations

import pytest

from scitex_scholar.metadata_engines.individual.CrossRefLocalEngine import CrossRefLocalEngine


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
    publication = CrossRefLocalEngine()._extract_metadata_from_crossref_data(item, "dict")[
        "publication"
    ]
    # Assert
    assert (publication["first_page"], publication["last_page"]) == (first, last)


WORKS = {
    "10.5/bridges": {"DOI": "10.5/bridges", "title": ["Bridge corrosion"]},
    "10.5/spindles": {"DOI": "10.5/spindles", "title": ["Sleep spindles"]},
}


def _answer(hits):
    def answer(_, query):
        if "doi" in query:
            return 200, WORKS[query["doi"]]
        return 200, {"results": [{"doi": doi} for doi in hits]}

    return answer


@pytest.mark.parametrize(
    "hits, doi",
    [
        (["10.5/bridges"], None),
        (["10.5/bridges", "10.5/spindles"], "10.5/spindles"),
        ([], None),
    ],
    ids=["another-paper", "second-hit", "no-hit"],
)
def test_the_first_hit_is_no_answer_unless_it_has_the_title(service, hits, doi):
    # Arrange
    engine = CrossRefLocalEngine(api_url=service(_answer(hits)))
    # Act
    record = engine.search(title="Sleep spindles")
    # Assert
    assert record["id"]["doi"] == doi
