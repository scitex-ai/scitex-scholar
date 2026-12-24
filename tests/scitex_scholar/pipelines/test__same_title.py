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


def _in_both(paper):
    """The same record, known to a second source."""
    paper.metadata.id.arxiv_id_engines = ["arXiv"]
    return paper


@pytest.mark.parametrize(
    ("records", "unanswered", "note"),
    [
        (_registered_again(), [], ""),
        (_registered_again()[:3], [], "Found in one source (CrossRef)."),
        (
            [_paper("namesake", 2023, ["A. One"], 5000)],
            [],
            "Found in one source (CrossRef).",
        ),
        ([_paper("arxiv-only", 2024, ["A. One"])], [], "Found in one source (arXiv)."),
        (
            [
                _in_both(_paper("late", 2025, ["A. One"], 12)),
                _paper("arxiv-x", 2015, ["B. Two"]),
            ],
            [],
            "An earlier paper has the same title.",
        ),
        (
            [_in_both(_paper("known", 2016, ["A. One"], 12))],
            ["OpenAlex"],
            "OpenAlex did not answer.",
        ),
    ],
    ids=[
        "two sources agree",
        "copies in one source",
        "a much cited namesake in one source",
        "only a preprint",
        "an earlier paper without citations",
        "a source did not answer",
    ],
)
def test_the_note_beside_a_paper_that_is_not_called_exact(records, unanswered, note):
    # Arrange
    ending = " Check authors and year." if note else ""
    # Act
    found = Namesakes.of(TITLE, records, unanswered).as_metadata()
    # Assert
    assert (found["exact"], found["note"]) == (not note, note + ending)


def test_a_local_copy_is_no_second_source():
    # Arrange
    paper = _paper("x", 2020, ["A. One"], 5000)
    paper.metadata.id.doi_engines = ["CrossRef", "CrossRefLocal"]
    # Act
    found = Namesakes.of(TITLE, [paper])
    # Assert
    assert found.note == "Found in one source (CrossRef). Check authors and year."


def test_the_number_of_other_records_is_told():
    # Arrange
    # Act
    found = Namesakes.of(TITLE, _registered_again()).as_metadata()
    # Assert
    assert found["message"] == "3 other records carry the same title."


def test_the_same_record_from_two_sources_counts_once():
    # Arrange
    records = [_paper("x", 2020, ["A. One"]), _paper("x", 2020, ["A. One"], 7)]
    # Act
    found = Namesakes.of(TITLE, records)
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
