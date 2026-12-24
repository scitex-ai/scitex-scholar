"""Filtering, sorting and counting a ``Papers`` collection."""

from __future__ import annotations

import pytest

from scitex_scholar.core.Paper import Paper
from scitex_scholar.core.Papers import Papers


def _paper(title, year=None, cites=None, journal=None, doi=None, authors=None):
    paper = Paper()
    paper.metadata.basic.title = title
    paper.metadata.basic.year = year
    paper.metadata.basic.authors = authors
    paper.metadata.citation_count.total = cites
    paper.metadata.publication.journal = journal
    paper.metadata.id.doi = doi
    return paper


def _titles(papers):
    return [paper.metadata.basic.title for paper in papers]


@pytest.fixture
def papers():
    return Papers(
        [
            _paper("Old", 2015, 900, "Nature", "10.1/a", ["Ada Lovelace"]),
            _paper("New", 2021, 3, "Brain", None, ["Grace Hopper"]),
            _paper("Undated", None, None, "Nature Communications", "10.1/c"),
        ],
        project="demo",
    )


@pytest.mark.parametrize(
    "criteria, expected",
    [
        ({"year_min": 2020}, ["New"]),
        ({"year_max": 2020}, ["Old"]),
        ({"min_citations": 0}, ["Old", "New"]),
        ({"max_citations": 0}, []),
        ({"has_doi": True}, ["Old", "Undated"]),
        ({"has_doi": False}, ["New"]),
        ({"has_pdf": True}, []),
        ({"journal": "nature"}, ["Old", "Undated"]),
        ({"author": "hopper"}, ["New"]),
        ({"keyword": "undat"}, ["Undated"]),
        ({"journal": "nature", "year_min": 2000}, ["Old"]),
        ({}, ["Old", "New", "Undated"]),
    ],
)
def test_filter_keeps_the_papers_that_meet_every_criterion(papers, criteria, expected):
    # Arrange
    collection = papers
    # Act
    kept = collection.filter(**criteria)
    # Assert
    assert _titles(kept) == expected


def test_filter_result_keeps_the_project_name(papers):
    # Arrange
    collection = papers
    # Act
    kept = collection.filter(year_min=2020)
    # Assert
    assert kept.project == "demo"


def test_filter_refuses_a_criterion_it_does_not_know(papers):
    # Arrange
    misspelt = {"year_minimum": 2020}
    # Act
    # Assert
    with pytest.raises(TypeError):
        papers.filter(**misspelt)


@pytest.mark.parametrize(
    "criteria, reverse, expected",
    [
        (("year",), False, ["Old", "New", "Undated"]),
        (("year",), True, ["New", "Old", "Undated"]),
        (("citation_count",), False, ["New", "Old", "Undated"]),
        (("journal", "year"), False, ["New", "Old", "Undated"]),
    ],
)
def test_sort_by_field_puts_unknown_values_last(papers, criteria, reverse, expected):
    # Arrange
    collection = papers
    # Act
    ordered = collection.sort_by(*criteria, reverse=reverse)
    # Assert
    assert _titles(ordered) == expected


def test_sort_by_an_unknown_field_is_an_error(papers):
    # Arrange
    field = "yeer"
    # Act
    # Assert
    with pytest.raises(ValueError, match="yeer"):
        papers.sort_by(field)


def test_summary_counts_the_collection(papers):
    # Arrange
    expected = {
        "total": 3,
        "with_doi": 2,
        "with_abstract": 0,
        "with_pdf": 0,
        "year_min": 2015,
        "year_max": 2021,
    }
    # Act
    summary = papers.summary()
    # Assert
    assert summary == expected
