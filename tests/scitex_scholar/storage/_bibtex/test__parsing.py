"""What a .bib entry says is in the paper read from it."""

from __future__ import annotations

import pytest

from scitex_scholar.storage import BibTeXHandler

ENTRY = r"""@article{Smith2020,
  title = {Sleep in mice}, author = {Smith, John and
     Doe, Jane}, year = {2020}, journal = {Brain}, volume = {3}, number = {4},
  pages = {101--110}, publisher = {Example Press}, issn = {1234-5678},
  keywords = {sleep; mice, memory}, url = {https://example.org/sleep},
}
"""


@pytest.mark.parametrize(
    "section, field, value",
    [
        ("publication", "volume", "3"),
        ("publication", "issue", "4"),
        ("publication", "pages", "101--110"),
        ("publication", "first_page", "101"),
        ("publication", "last_page", "110"),
        ("publication", "publisher", "Example Press"),
        ("publication", "issn", "1234-5678"),
        ("basic", "authors", ["Smith, John", "Doe, Jane"]),
        ("basic", "keywords", ["sleep", "mice", "memory"]),
        ("url", "publisher", "https://example.org/sleep"),
        ("url", "pdfs", []),
    ],
)
def test_a_field_is_read(section, field, value):
    # Arrange
    handler = BibTeXHandler()
    # Act
    paper = handler.papers_from_bibtex(ENTRY)[0]
    # Assert
    assert getattr(getattr(paper.metadata, section), field) == value


@pytest.mark.parametrize(
    "written, year",
    [("in press", None), ("2020a", 2020), ("{\\noopsort{1905}}1905", 1905)],
)
def test_an_unusual_year_does_not_stop_the_file(written, year):
    # Arrange
    entry = ENTRY.replace("{2020}", f"{{{written}}}")
    # Act
    papers = BibTeXHandler().papers_from_bibtex(entry)
    # Assert
    assert [paper.metadata.basic.year for paper in papers] == [year]


# EOF


def test_an_entry_without_a_title_is_kept(tmp_path):
    # Arrange
    bib = tmp_path / "mine.bib"
    bib.write_text("@misc{notitle, author = {Roe, Max}, year = {2020}}\n")
    # Act
    written = BibTeXHandler().papers_to_bibtex(BibTeXHandler().papers_from_bibtex(bib))
    # Assert
    assert ("@misc{notitle," in written, "author = {Roe, Max}" in written) == (True,) * 2
