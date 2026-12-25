"""Which two spellings of a title or a name mean the same paper."""

from __future__ import annotations

import pytest

from scitex_scholar._utils.text._same_paper import (
    is_cut_title,
    is_same_paper,
    other_first_author,
    other_words,
    same_title,
)


@pytest.mark.parametrize(
    "bibtex, database",
    [
        (r"The {Schr\"odinger} equation", "The Schrödinger equation"),
        (r"On {\v{C}}ech and Erd{\H o}s", "On Čech and Erdős"),
        (r"$\alpha$-synuclein in CO$_2$", "α-synuclein in CO<sub>2</sub>"),
        (r"\textit{In vivo} imaging \& more", "<i>In vivo</i> imaging and more"),
        ("A Meta-Analysis of Sleep.", "A metaanalysis of sleep"),
        ("Alzheimer's disease", "Alzheimer’s disease"),
    ],
)
def test_spelling_makes_no_other_title(bibtex, database):
    # Arrange
    titles = (bibtex, database)
    # Act
    same = same_title(*titles)
    # Assert
    assert same


@pytest.mark.parametrize(
    "one, other, words",
    [
        ("Prediction before surgery", "Prediction after surgery", '"before" / "after"'),
        ("Vitamin D: Part A", "Vitamin C: Part A", '"d" / "c"'),
        ("Sleep, Part I", "Sleep, Part II", '"i" / "ii"'),
        ("The same words", "the same words", ""),
    ],
)
def test_the_differing_words_are_named(one, other, words):
    # Arrange
    titles = (one, other)
    # Act
    difference = other_words(*titles)
    # Assert
    assert difference == words


@pytest.mark.parametrize(
    "bibtex, database, other",
    [
        ("Smith, John and Doe, Jane", ["J. Smith", "J. Doe"], False),
        ("Smith J", ["John Smith"], False),
        (r"M{\"u}ller, K.", ["Karl Mueller"], False),
        ("O'Connor, B.", ["Brendan O’Connor"], False),
        ("{The Example Collaboration}", ["A. Aad"], False),
        ("Doe, Jane and Smith, John", ["John Smith"], True),
        ("", ["John Smith"], False),
    ],
)
def test_the_first_authors_are_compared(bibtex, database, other):
    # Arrange
    names = (bibtex, database)
    # Act
    differs = other_first_author(*names)
    # Assert
    assert differs is other


LONG = "Toolname: reliable records with ease"


@pytest.mark.parametrize(
    "asked, known, same",
    [
        ("Toolname", {}, False),
        ("Toolname", {"year": 2020, "found_year": 2020}, True),
        ("Toolname", {"authors": ["Doe, J."], "found_authors": ["J. Doe"]}, True),
        (LONG, {}, True),
        (LONG, {"year": "2019", "found_year": 2020}, True),
        (LONG, {"year": 2012, "found_year": 2020}, False),
        (LONG, {"authors": ["Doe, J."], "found_authors": ["A. Roe"]}, False),
    ],
)
def test_a_title_without_its_subtitle_needs_a_second_sign(asked, known, same):
    # Arrange
    found = LONG
    # Act
    answer = is_same_paper(asked, found, **known)
    # Assert
    assert answer is same


@pytest.mark.parametrize(
    "full, cut",
    [
        ("Sleep in mice: a study", True),
        ("Sleep in mice: Part II", False),
        ("Sleep in mice. Reply", False),
        ("Sleep in mice", False),
    ],
)
def test_a_sister_paper_is_no_subtitle(full, cut):
    # Arrange
    short = "Sleep in mice"
    # Act
    answer = is_cut_title(short, full)
    # Assert
    assert answer is cut
