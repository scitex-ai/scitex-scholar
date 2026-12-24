"""Which of several records of one title leads, and how sure that is.

The records are shaped after real ones: a preprint registered again years
later under new DOIs, a journal version, other authors with the same title.
"""

import pytest

from scitex_scholar.core import Paper
from scitex_scholar.pipelines._same_title import (
    Namesakes,
    distinct_papers,
    family_names,
    rank_papers,
)

TITLE = "Attention Is All You Need"
BOTH = ["CrossRef", "arXiv"]


def _paper(key, year, authors, cited=None, title=TITLE):
    paper = Paper()
    if key.startswith("arxiv"):
        paper.metadata.id.arxiv_id = key
        paper.metadata.id.arxiv_id_engines = ["arXiv"]
    else:
        paper.metadata.id.doi = f"10.1/{key}"
        paper.metadata.id.doi_engines = ["CrossRef"]
    paper.metadata.basic.title = title
    paper.metadata.basic.year = year
    paper.metadata.basic.authors = authors
    paper.metadata.citation_count.total = cited
    return paper


def _key(paper):
    return (paper.metadata.id.doi or paper.metadata.id.arxiv_id).replace("10.1/", "")


TEAM = ["Ashish Vaswani", "Noam Shazeer", "Aidan N. Gomez"]
AGAIN = ["Vaswani, Ashish", "Shazeer, Noam", "N.Gomez, Aidan"]


def _registered_again():
    return [
        _paper("copy-a", 2025, AGAIN, 65),
        _paper("copy-b", 2025, AGAIN, 34),
        _paper("chapter", 2025, ["Bishop", "Seiberth"], 10),
        _paper("arxiv-first", 2017, TEAM),
    ]


@pytest.mark.parametrize(
    ("records", "first"),
    [
        (_registered_again(), "arxiv-first"),
        (
            [
                _paper("arxiv-p", 2015, ["He K"]),
                _paper("journal", 2016, ["Kaiming He"], 9),
            ],
            "journal",
        ),
        (
            [
                _paper("old", 1977, ["Bernstein"], 537),
                _paper("new", 2000, ["Berman"], 36206),
            ],
            "new",
        ),
        (
            [_paper("late", 2020, ["A. One"]), _paper("early", 2010, ["B. Two"])],
            "early",
        ),
        (
            [_paper("dateless", None, ["A. One"]), _paper("dated", 2010, ["B. Two"])],
            "dated",
        ),
    ],
    ids=[
        "registered again years later",
        "journal version of a preprint",
        "other authors, more cited",
        "no citations known, the earliest",
        "no year is not the earliest",
    ],
)
def test_the_record_people_mean_comes_first(records, first):
    # Arrange
    # Act
    ranked = rank_papers(records, TITLE)
    # Assert
    assert _key(ranked[0]) == first


def test_a_later_registration_comes_after_the_papers_of_other_authors():
    # Arrange
    # Act
    ranked = rank_papers(_registered_again(), TITLE)
    # Assert
    assert [_key(paper) for paper in ranked] == [
        "arxiv-first",
        "chapter",
        "copy-a",
        "copy-b",
    ]


@pytest.mark.parametrize(
    ("records", "answered", "unanswered", "doubt"),
    [
        (_registered_again(), BOTH, [], ""),
        ([_paper("arxiv-only", 2024, ["A. One"])], BOTH, [], "no citations are known"),
        (
            [_paper("late", 2025, ["A. One"], 12), _paper("arxiv-x", 2015, ["B. Two"])],
            BOTH,
            [],
            "an earlier paper has the same title",
        ),
        (
            [
                _paper("late", 2025, ["A. One"], 900),
                _paper("arxiv-x", 2015, ["B. Two"]),
            ],
            BOTH,
            [],
            "",
        ),
        ([_paper("late", 2023, ["A. One"], 18)], BOTH, [], "cited 18 times there"),
        ([_paper("known", 2023, ["A. One"], 200)], BOTH, [], ""),
        (_registered_again()[:3], ["CrossRef"], ["arXiv"], "arXiv did not answer"),
        (_registered_again()[:3], ["CrossRef", "CrossRefLocal"], [], "only one source"),
    ],
    ids=[
        "two sources agree",
        "one source, no citations",
        "little cited beside an earlier one",
        "well cited beside an earlier one",
        "one source, little cited",
        "one source, well cited",
        "a source did not answer",
        "a local copy is no second source",
    ],
)
def test_a_doubtful_record_is_not_called_exact(records, answered, unanswered, doubt):
    # Arrange
    # Act
    found = Namesakes.of(TITLE, records, answered, unanswered).as_metadata()
    # Assert
    assert (found["exact"], doubt in found["doubt"]) == (not doubt, True)


def test_the_number_of_other_records_is_told():
    # Arrange
    # Act
    found = Namesakes.of(TITLE, _registered_again(), BOTH).as_metadata()
    # Assert
    assert found["message"] == "3 other records carry the same title."


def test_the_same_record_from_two_sources_counts_once():
    # Arrange
    records = [_paper("x", 2020, ["A. One"]), _paper("x", 2020, ["A. One"], 7)]
    # Act
    found = Namesakes.of(TITLE, records, BOTH)
    # Assert
    assert (found.records, found.works[0].citations) == (1, 7)


@pytest.mark.parametrize(
    ("year", "authors", "kept"),
    [
        (2020, ["Ann One"], 1),
        (2020, [], 1),
        (None, ["Ann One"], 1),
        (2021, ["Ann One"], 2),
        (2020, ["Bob Two"], 2),
    ],
    ids=["same", "no authors", "no year", "another year", "other authors"],
)
def test_only_the_same_title_of_the_same_year_and_authors_is_a_repetition(
    year, authors, kept
):
    # Arrange
    papers = [_paper("one", 2020, ["One, A."]), _paper("two", year, authors)]
    # Act
    distinct = distinct_papers(papers)
    # Assert
    assert len(distinct) == kept


def test_family_names_of_all_notations_agree():
    # Arrange
    authors = ["Vaswani, A.", "Ashish Vaswani", "Vaswani A", "A.Vaswani", "VASWANI"]
    # Act
    names = family_names(authors)
    # Assert
    assert names == {"vaswani"}
