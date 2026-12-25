"""``Scholar.enrich_papers`` asks by identifier and only adds."""

from __future__ import annotations

import pytest

from scitex_scholar.core._mixins._enrichers import EnricherMixin
from scitex_scholar.core.Paper import Paper

RECORD = {
    "publication": {
        "journal": "Proceedings of the IEEE",
        "issue": "11",
        "first_page": "2278",
        "last_page": "2324",
    }
}


def _seed(**ids):
    paper = Paper()
    paper.metadata.basic.title = "Gradient-based learning"
    for name, value in ids.items():
        setattr(paper.metadata.id, name, value)
    return paper


@pytest.mark.parametrize(
    "ids, doi",
    [
        ({"doi": "10.1109/5.726791"}, "10.1109/5.726791"),
        ({"arxiv_id": "1201.0490"}, "10.48550/arxiv.1201.0490"),
        ({}, None),
    ],
)
def test_the_query_carries_the_identifier_of_the_entry(ids, doi):
    # Arrange
    paper = _seed(**ids)
    # Act
    query = EnricherMixin._enrichment_query(paper)
    # Assert
    assert query.get("doi") == doi


def test_first_and_last_page_become_a_bibtex_range():
    # Arrange
    paper = _seed()
    # Act
    merged = EnricherMixin()._merge_enrichment_data(paper, RECORD)
    # Assert
    assert merged.metadata.publication.pages == "2278--2324"


def test_pages_of_the_entry_are_kept():
    # Arrange
    paper = _seed()
    paper.metadata.publication.pages = "1--2"
    # Act
    merged = EnricherMixin()._merge_enrichment_data(paper, RECORD)
    # Assert
    assert merged.metadata.publication.pages == "1--2"


@pytest.mark.parametrize(
    "field, own, expected",
    [
        ("title", "Attention is all you need", "Attention is all you need"),
        ("abstract", "We attend.", "We attend."),
        ("title", None, "A review of attention is all you need and its limits"),
        ("abstract", None, "We criticise."),
    ],
)
def test_enrichment_fills_gaps_and_replaces_nothing(field, own, expected):
    # Arrange
    paper = Paper()
    setattr(paper.metadata.basic, field, own)
    found = {
        "title": "A review of attention is all you need and its limits",
        "abstract": "We criticise.",
    }
    # Act
    merged = EnricherMixin()._merge_enrichment_data(paper, {"basic": found})
    # Assert
    assert getattr(merged.metadata.basic, field) == expected
