"""BibTeX serialisation keeps protective braces (``{DNA}``) intact.

Field values parsed from BibTeX are BibTeX source, so the writer must not
escape the braces that protect case in titles. The fixtures are shaped like
arXiv "Export BibTeX citation" output, with acronyms, nested groups, TeX
commands and genuinely literal braces.
"""

from __future__ import annotations

import re

import pytest

from scitex_scholar import __version__
from scitex_scholar._bibtex_text import escape_unbalanced_braces
from scitex_scholar.core.Paper import Paper
from scitex_scholar.storage import BibTeXHandler

ARXIV_BIB = r"""@misc{lu2024aiscientist,
      title={The {AI} {Scientist}: Towards Fully Automated Open-Ended Scientific Discovery},
      author={Chris Lu and Cong Lu and Robert Tjarko Lange and Jakob Foerster and Jeff Clune and David Ha},
      year={2024},
      eprint={2408.06292},
      archivePrefix={arXiv},
      primaryClass={cs.AI},
      url={https://arxiv.org/abs/2408.06292},
}

@misc{doe2025xscientist,
      title={{XScientist}: Agentic {DNA} Design with {\em nested {RNA} groups} and literal \{set\} notation},
      author={Jane Doe and Ren{\'e} M{\"u}ller},
      year={2025},
      eprint={2501.01234},
      archivePrefix={arXiv},
      primaryClass={q-bio.BM},
}
"""

XSCIENTIST_TITLE = (
    r"{XScientist}: Agentic {DNA} Design with {\em nested {RNA} groups}"
    r" and literal \{set\} notation"
)


class TestEscapeUnbalancedBraces:
    @pytest.mark.parametrize(
        "value",
        [
            "{XScientist}",
            "The {AI} {Scientist}: Towards Fully Automated Discovery",
            r"{\em nested {RNA} groups}",
            r"literal \{set\} notation",
            r"Ren{\'e} M{\"u}ller",
            "plain title without braces",
        ],
    )
    def test_balanced_markup_round_trips_unchanged(self, value):
        # Arrange
        original = str(value)
        # Act
        encoded = escape_unbalanced_braces(original)
        # Assert
        assert encoded == value

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("set {a, b", r"set \{a, b"),
            ("closes } early", r"closes \} early"),
            ("} {DNA} {", r"\} {DNA} \{"),
        ],
    )
    def test_only_unpaired_braces_are_escaped(self, value, expected):
        # Arrange
        original = str(value)
        # Act
        encoded = escape_unbalanced_braces(original)
        # Assert
        assert encoded == expected

    def test_encoding_is_idempotent(self):
        # Arrange
        once = escape_unbalanced_braces("{DNA} motif {unclosed")
        # Act
        twice = escape_unbalanced_braces(once)
        # Assert
        assert twice == once


def _write_bib(tmp_path):
    source = tmp_path / "arxiv.bib"
    source.write_text(ARXIV_BIB, encoding="utf-8")
    return source


def _titles(handler, bib_path):
    return {
        paper._bibtex_key: paper.metadata.basic.title
        for paper in handler.papers_from_bibtex(bib_path)
    }


class TestMergedCopyKeepsTitleBraces:
    def test_merge_writes_nested_title_verbatim(self, tmp_path):
        # Arrange
        handler = BibTeXHandler()
        combined = tmp_path / "combined.bib"
        # Act
        handler.merge_bibtex_files([_write_bib(tmp_path)], output_path=combined)
        # Assert
        assert f"title = {{{XSCIENTIST_TITLE}}}," in combined.read_text()

    def test_merge_does_not_escape_protective_braces(self, tmp_path):
        # Arrange
        handler = BibTeXHandler()
        combined = tmp_path / "combined.bib"
        # Act
        handler.merge_bibtex_files([_write_bib(tmp_path)], output_path=combined)
        # Assert
        assert r"\{XScientist\}" not in combined.read_text()

    def test_merged_titles_round_trip_through_parse(self, tmp_path):
        # Arrange
        handler = BibTeXHandler()
        source = _write_bib(tmp_path)
        combined = tmp_path / "combined.bib"
        # Act
        handler.merge_bibtex_files([source], output_path=combined)
        # Assert
        assert _titles(handler, combined) == _titles(handler, source)

    def test_remerging_the_merged_copy_is_stable(self, tmp_path):
        """The library re-merges combined.bib on every update; braces must
        not grow a layer of escaping per pass."""
        # Arrange
        handler = BibTeXHandler()
        first = tmp_path / "first" / "combined.bib"
        second = tmp_path / "second" / "combined.bib"
        handler.merge_bibtex_files([_write_bib(tmp_path)], output_path=first)
        # Act
        handler.merge_bibtex_files([first], output_path=second)
        # Assert
        assert _titles(handler, second) == _titles(handler, first)

    def test_papers_to_bibtex_keeps_acronym_braces(self, tmp_path):
        # Arrange
        handler = BibTeXHandler()
        papers = handler.papers_from_bibtex(_write_bib(tmp_path))
        # Act
        text = handler.papers_to_bibtex(papers)
        # Assert
        assert "title = {The {AI} {Scientist}: Towards" in text


@pytest.mark.parametrize(
    "line",
    ["number = {11}", "publisher = {IEEE}", "pages = {2278--2324}"],
)
def test_fetched_publication_fields_are_written(line):
    # Arrange
    paper = Paper()
    publication = paper.metadata.publication
    publication.issue, publication.publisher = "11", "IEEE"
    publication.first_page, publication.last_page = "2278", "2324"
    # Act
    text = BibTeXHandler().papers_to_bibtex([paper])
    # Assert
    assert line in text


# EOF


@pytest.mark.parametrize(
    "author, titles, keys",
    [
        ("Smith, John", ["Sleep", "Rest"], ["Smith-2020sleep", "Smith-2020rest"]),
        ("John Smith", ["Sleep"], ["Smith-2020"]),
    ],
)
def test_each_exported_paper_has_its_own_key(author, titles, keys):
    # Arrange
    papers = [Paper() for _ in titles]
    for paper, title in zip(papers, titles):
        paper.metadata.basic.title = title
        paper.metadata.basic.authors = [author]
        paper.metadata.basic.year = 2020
    # Act
    written = BibTeXHandler().papers_to_bibtex(papers)
    # Assert
    assert re.findall(r"^@\w+\{(.*),$", written, re.MULTILINE) == keys


@pytest.mark.parametrize("dois, number", [(("10.1/a", None), 1), (("10.1/a", "10.1/b"), 2)])
def test_one_paper_with_and_without_its_doi_keeps_its_key(dois, number):
    # Arrange
    papers = [Paper() for _ in dois]
    for paper, doi in zip(papers, dois):
        paper.metadata.basic.title = "Sleep"
        paper.metadata.id.doi = doi
        paper._bibtex_key = "smith2020"
    # Act
    written = BibTeXHandler().papers_to_bibtex(papers)
    keys = set(re.findall(r"^@\w+\{(.*),$", written, re.MULTILINE))
    # Assert
    assert (len(keys), "smith2020" in keys) == (number, number == 1)


def test_the_head_of_a_merged_file_names_the_tool_and_no_person(tmp_path):
    # Arrange
    paper = Paper()
    paper.metadata.basic.title = "Sleep"
    # Act
    written = BibTeXHandler().papers_to_bibtex_with_sources(
        [paper], tmp_path / "merged.bib"
    )
    head = written.split("\n@")[0]
    # Assert
    assert (f"SciTeX Scholar {__version__}" in head, "Author" in head) == (True, False)
