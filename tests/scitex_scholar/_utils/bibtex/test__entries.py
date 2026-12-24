"""BibTeX is read the same with bibtexparser 1 and 2."""

import pytest

from scitex_scholar._utils.bibtex import parse_bibtex
from scitex_scholar._utils.bibtex._entries import bibtex_entries
from scitex_scholar.core import Papers

_TEXT = """% a comment
@string{jn = "Journal of Tests"}
@article{Smith2020,
  title = {The {DNA} of tests},
  author = {Smith, A. and Jones, B.},
  year = 2020,
  journal = jn,
  doi = {10.1/x},
}
@phdthesis{Doe2019, title = "A thesis", author = "Doe, C.", year = "2019"}
@online{Site, title = {A site}}
"""


def test_every_entry_type_is_read():
    # Arrange
    text = _TEXT
    # Act
    found = [(e["ENTRYTYPE"], e["ID"]) for e in bibtex_entries(text)]
    # Assert
    assert found == [
        ("article", "Smith2020"),
        ("phdthesis", "Doe2019"),
        ("online", "Site"),
    ]


def test_an_abbreviation_is_replaced_by_its_text():
    # Arrange
    text = _TEXT
    # Act
    journal = bibtex_entries(text)[0]["journal"]
    # Assert
    assert journal == "Journal of Tests"


def test_two_entries_with_one_key_are_both_read():
    # Arrange
    text = "@misc{a, title={One}}\n@misc{a, title={Two}}\n"
    # Act
    titles = [e["title"] for e in bibtex_entries(text)]
    # Assert
    assert titles == ["One", "Two"]


def test_papers_from_bibtex_text():
    # Arrange
    text = _TEXT
    # Act
    papers = Papers.from_bibtex(text)
    # Assert
    assert [
        (p.metadata.basic.title, p.metadata.basic.year, p.metadata.id.doi)
        for p in papers
    ] == [
        ("The {DNA} of tests", 2020, "10.1/x"),
        ("A thesis", 2019, None),
        ("A site", None, None),
    ]


def test_papers_from_a_bibtex_file(tmp_path):
    # Arrange
    path = tmp_path / "refs.bib"
    path.write_text(_TEXT, encoding="utf-8")
    # Act
    papers = Papers.from_bibtex(path)
    # Assert
    assert len(papers) == 3


def test_long_bibtex_text_is_not_taken_for_a_file_name():
    # Arrange
    text = "".join(f"@misc{{k{i}, title={{Paper {i}}}}}\n" for i in range(300))
    # Act
    papers = Papers.from_bibtex(text)
    # Assert
    assert len(papers) == 300


def test_a_file_that_is_not_there_is_an_error(tmp_path):
    # Arrange
    path = tmp_path / "none.bib"
    # Act
    ctx = pytest.raises(FileNotFoundError, match="none.bib")
    # Assert
    with ctx:
        Papers.from_bibtex(path)


def test_type_and_key_of_an_entry_are_kept():
    # Arrange
    text = _TEXT
    # Act
    paper = Papers.from_bibtex(text)[1]
    # Assert
    assert (paper._bibtex_entry_type, paper._bibtex_key) == ("phdthesis", "Doe2019")


def test_parse_bibtex_reads_a_thesis(tmp_path):
    # Arrange
    path = tmp_path / "refs.bib"
    path.write_text(_TEXT, encoding="utf-8")
    # Act
    keys = [entry["ID"] for entry in parse_bibtex(path)]
    # Assert
    assert keys == ["Smith2020", "Doe2019", "Site"]


def test_empty_text_gives_no_papers():
    # Arrange
    text = ""
    # Act
    papers = Papers.from_bibtex(text)
    # Assert
    assert len(papers) == 0
