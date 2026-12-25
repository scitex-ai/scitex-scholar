"""to_bibtex uses the package's one BibTeX field encoder.

A bare ``&``, ``%`` or ``#`` is escaped; TeX markup (math, ``_`` inside it,
ties, accents, case-protecting braces, ``--`` ranges) is kept, and identifiers
and URLs are written verbatim. Encoding is idempotent.
"""

import re

import pytest

from scitex_scholar.formatting import (
    clean_bibtex_for_arxiv,
    generate_cite_key,
    key_changes,
    papers_to_format,
    to_bibtex,
    to_ris,
)


@pytest.mark.parametrize(
    "text,escaped",
    [
        ("A & B", r"A \& B"),
        ("50%", r"50\%"),
        ("#topic", r"\#topic"),
        (r"$x_1$ bounds", r"$x_1$ bounds"),
        ("{DNA} repair", "{DNA} repair"),
        ("pp.~1--10", "pp.~1--10"),
        (r"Ren{\'e} M{\"u}ller", r"Ren{\'e} M{\"u}ller"),
        ("unclosed { brace", r"unclosed \{ brace"),
        ("[literal] café", "[literal] café"),
    ],
)
def test_bibtex_plain_title_is_escaped_once(text, escaped):
    # Arrange
    paper = {"title": text, "cite_key": "ownedfixture", "authors_str": "A. Researcher"}
    # Act
    first = to_bibtex(paper)
    second = to_bibtex({**paper, "title": escaped})
    # Assert -- already emitted safe escapes remain stable on reuse.
    assert ("  title = {" + escaped + "}," in first, second == first) == (True, True)


def test_bibtex_escapes_each_plain_text_field_and_keeps_identifiers_urls():
    # Arrange
    url = "https://example.invalid/a_b?q=1&x=2#fragment"
    doi = "10.5555/owned_fixture"
    paper = {
        "title": "A & B",
        "cite_key": "owned:fixture",
        "authors_str": "A&B Lab",
        "journal": "Computing in Science & Engineering",
        "volume": "x_1",
        "number": "#2",
        "pages": "50%",
        "year": 2020,
        "doi": doi,
        "url": url,
        "arxiv_id": "1234.5678v1",
    }
    # Act
    bib = to_bibtex(paper)
    # Assert
    assert all(
        line in bib
        for line in [
            "@article{owned:fixture,",
            r"author = {A\&B Lab}",
            r"journal = {Computing in Science \& Engineering}",
            "volume = {x_1}",
            r"number = {\#2}",
            r"pages = {50\%}",
            "year = {2020}",
            "doi = {" + doi + "}",
            "url = {" + url + "}",
            "eprint = {1234.5678v1}",
        ]
    )


def test_long_abstract_is_limited_before_escaping_without_cutting_commands():
    # Arrange
    paper = {"title": "Owned fixture", "abstract": "A&" * 260, "cite_key": "fixture"}
    # Act
    bib = to_bibtex(paper)
    # Assert
    assert "abstract = {" + (r"A\&" * 250) + "...}" in bib


def test_non_tex_export_keeps_plain_text_unchanged():
    # Arrange
    paper = {"title": "A & B_{literal}", "journal": "C & D", "year": 2020}
    # Act
    ris = to_ris(paper)
    # Assert -- BibTeX escaping must not leak into other formats.
    assert ("TI  - A & B_literal" in ris, "JO  - C & D" in ris, r"\&" in ris) == (
        True,
        True,
        False,
    )


@pytest.mark.parametrize(
    "fmt, expected",
    [
        ("ris", ["AU  - Smith, John", "AU  - Doe, Jane"]),
        ("endnote", ["%A Smith, John", "%A Doe, Jane"]),
    ],
)
def test_an_author_with_a_comma_stays_one_author(fmt, expected):
    # Arrange
    paper = {"title": "Sleep", "authors_str": "Smith, John and Doe, Jane"}
    # Act
    lines = papers_to_format([paper], fmt).splitlines()
    # Assert
    assert [x for x in lines if x.startswith(("AU", "%A"))] == expected


@pytest.mark.parametrize(
    "authors, key",
    [
        ("John Smith and Jane Doe", "smith2020"),
        ("Ann Roe and Max Poe and Jo Lee", "roe2020"),
        ("Jan van der Berg and Eva Kim", "berg2020"),
        ("John Smith and others", "smith2020"),
        ("{Sleep Study Group} and Max Roe", "group2020"),
        # as before
        ("Smith, John and Doe, Jane", "smith2020"),
        ("John Smith, Jane Doe", "smith2020"),
        ("John Smith", "smith2020"),
        ("{Sleep and Rest Group}", "group2020"),
        ("", "unknown2020"),
        (" , ", "unknown2020"),
    ],
)
def test_a_key_has_the_name_of_the_first_author(authors, key):
    # Arrange
    paper = {"authors_str": authors, "year": 2020}
    # Act
    found = generate_cite_key(paper)
    # Assert
    assert found == key


ABOVE = "% Key up to SciTeX Scholar 1.36: "


def test_an_entry_names_its_key_up_to_1_36():
    # Arrange
    paper = {"title": "Sleep", "authors_str": "John Smith and Jane Doe", "year": 2020}
    # Act
    lines = to_bibtex(paper).splitlines()
    # Assert
    assert lines[:3] == [f"{ABOVE}doe2020", "@article{smith2020,", "  ids = {doe2020},"]


def test_an_entry_with_the_key_it_always_had_names_no_other():
    # Arrange
    paper = {"title": "Sleep", "authors_str": "Smith, John and Doe, Jane"}
    # Act
    bib = to_bibtex({**paper, "year": 2020})
    # Assert
    assert ("1.36" in bib, "ids" in bib) == (False, False)


def test_the_changed_keys_of_an_export_are_listed():
    # Arrange: the first paper and the third share a former key, so both had a
    # word of the title; the second had the key that would now be the first's
    papers = [
        {"title": title, "authors_str": authors, "year": 2020}
        for title, authors in [
            ("Sleep in mice", "John Smith and Jane Doe"),
            ("Rest in men", "Ann Roe and John Smith"),
            ("Dreams", "Jane Doe"),
            ("Walks", "Eva Kim"),
        ]
    ]
    # Act
    changes = key_changes(papers_to_format(papers, "bibtex"))
    # Assert
    assert changes == [
        ("doe2020sleep", "smith2020sleep"),
        ("smith2020", "roe2020"),
        ("doe2020dreams", "doe2020"),
    ]


def test_two_papers_of_one_author_and_year_are_exported_under_two_keys():
    # Arrange
    papers = [
        {"title": title, "authors_str": "John Smith", "year": 2020}
        for title in ("Sleep in mice", "Rest in men")
    ]
    # Act
    bib = papers_to_format(papers, "bibtex")
    # Assert
    assert re.findall(r"@article\{(.*),", bib) == ["smith2020sleep", "smith2020rest"]


@pytest.mark.parametrize("dois, number", [(("10.1/a", ""), 1), (("10.1/a", "10.1/b"), 2)])
def test_one_paper_with_and_without_its_doi_is_exported_under_its_key(dois, number):
    # Arrange
    paper = {"title": "Sleep", "authors_str": "John Smith", "year": 2020}
    # Act
    bib = papers_to_format([{**paper, "doi": doi} for doi in dois], "bibtex")
    keys = set(re.findall(r"@article\{(.*),", bib))
    # Assert
    assert (len(keys), "smith2020" in keys) == (number, number == 1)


ENTRY = "@article{roe,\n  title = {Sleep},\n%s  year = {2020},\n}\n"


@pytest.mark.parametrize(
    "field",
    [
        "  abstract = {The {EEG} of mice, title = {T}, and more},\n",
        '  abstract = "He said {"}no{"}, twice",\n',
        "  URL = {https://example.org/a_{b}},\n",
        "  file = {:a.pdf:PDF},\n  urldate = {2020-01-01},\n",
    ],
)
def test_the_arxiv_copy_loses_a_field_whole(field):
    # Arrange
    entry = ENTRY % field
    # Act
    cleaned = clean_bibtex_for_arxiv(entry)
    # Assert
    assert cleaned == "@article{roe,\n  title = {Sleep},\n  year = {2020}\n}\n"


@pytest.mark.parametrize(
    "entry, expected",
    [
        ("@book{a,\n  date = {2020}\n}", "@book{a,\n  year = {2020}\n}"),
        (
            "@book{a,\n  date = {2020-05-01},\n  year = {2020}\n}",
            "@book{a,\n  year = {2020}\n}",
        ),
        # words in a value are no field names
        ("@book{a,\n  note = {date = 5, }\n}", "@book{a,\n  note = {date = 5, }\n}"),
        # an entry without its end stays as it is
        ("@book{a,\n  url = {x}", "@book{a,\n  url = {x}"),
        ("@book{a,\n url={x}\n}\n\n@book{b,\n url={y}\n}\n", "@book{a}\n\n@book{b}\n"),
    ],
)
def test_the_arxiv_copy_renames_fields_and_nothing_else(entry, expected):
    # Arrange
    given = entry
    # Act
    cleaned = clean_bibtex_for_arxiv(given)
    # Assert
    assert cleaned.replace("{a\n}", "{a}").replace("{b\n}", "{b}") == expected
