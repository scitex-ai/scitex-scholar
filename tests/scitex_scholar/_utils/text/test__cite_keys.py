#!/usr/bin/env python3
"""Tests for _cite_keys: names of an author field, and one key for each paper."""

import pytest

from scitex_scholar._utils.text._cite_keys import author_names, keys_apart


@pytest.mark.parametrize(
    "text, names",
    [
        ("Smith, John and Doe, Jane", ["Smith, John", "Doe, Jane"]),
        ("John Smith and Jane Doe", ["John Smith", "Jane Doe"]),
        ("Smith, John", ["Smith, John"]),
        ("Garcia Lopez, Ana", ["Garcia Lopez, Ana"]),
        ("van der Berg, Jan Piet", ["van der Berg, Jan Piet"]),
        ("Garcia Lopez, Ana Maria and Roe, Max", ["Garcia Lopez, Ana Maria", "Roe, Max"]),
        ("Roe, Jr., Max", ["Roe, Jr., Max"]),
        ("Ann Roe, Max Doe", ["Ann Roe", "Max Doe"]),
        ("Ann Roe, Max Doe, Jo Poe", ["Ann Roe", "Max Doe", "Jo Poe"]),
        ("Ann Roe, Max Doe, and Jo Poe", ["Ann Roe", "Max Doe", "Jo Poe"]),
        ("{Sleep and Rest Group} and Roe, Max", ["Sleep and Rest Group", "Roe, Max"]),
        ("Roe, Max and others", ["Roe, Max"]),
        ("Roe, Max AND Doe, Jo", ["Roe, Max", "Doe, Jo"]),
        (None, []),
        (" , ", []),
    ],
)
def test_a_comma_belongs_to_the_name(text, names):
    # Arrange
    field = text
    # Act
    found = author_names(field)
    # Assert
    assert found == names


@pytest.mark.parametrize(
    "papers, keys",
    [
        # two papers: each key says which one it is, in any order
        (
            [("s2020", "Sleep in mice", ""), ("s2020", "The rest of men", "")],
            ["s2020sleep", "s2020rest"],
        ),
        (
            [("s2020", "The rest of men", ""), ("s2020", "Sleep in mice", "")],
            ["s2020rest", "s2020sleep"],
        ),
        # BibTeX takes these for one key
        (
            [("Smith2020", "Sleep", ""), ("smith2020", "Rest", "")],
            ["Smith2020sleep", "smith2020rest"],
        ),
        # no clash, or the same paper twice
        ([("a1", "Sleep", ""), ("b1", "Sleep", "")], ["a1", "b1"]),
        ([("a1", "Sleep", "10.1/X"), ("a1", "Sleep.", "10.1/x")], ["a1", "a1"]),
        ([("a1", "Sleep", "https://doi.org/10.1/x"), ("a1", "Rest", "10.1/x")], ["a1"] * 2),
        # the same paper with and without its DOI
        ([("a1", "Sleep", "10.1/x"), ("a1", "{Sleep}.", "")], ["a1", "a1"]),
        ([("a1", "Meta-analysis", ""), ("A1", "Metaanalysis", "10.1/x")], ["a1", "A1"]),
        # an entry without DOI says nothing about a paper of another title
        ([("a1", "Sleep", "10.1/x"), ("a1", "Rest", "")], ["a1sleep", "a1rest"]),
        ([("a1", "Sleep", "10.1/x"), ("a1", "", "")], ["a1sleep", "a1"]),
    ],
)
def test_a_key_names_one_paper(papers, keys):
    # Arrange
    given = papers
    # Act
    found = keys_apart(given)
    # Assert
    assert found == keys


def test_the_former_key_of_a_paper_is_given_to_no_other():
    # Arrange: "Smith and Doe" was doe2020 and is smith2020, the former key of a
    # paper of "Roe and Smith"; the third paper keeps its key
    papers = [("smith2020", "Sleep", ""), ("roe2020", "Rest", ""), ("kim2020", "A", "")]
    # Act
    found = keys_apart(papers, ["doe2020", "smith2020", "kim2020"])
    # Assert
    assert found == ["smith2020sleep", "roe2020", "kim2020"]


def test_papers_of_one_first_word_get_keys_that_do_not_depend_on_the_order():
    # Arrange
    papers = [("s2020", "Sleep in mice", ""), ("s2020", "Sleep in men", "")]
    # Act
    forth, back = keys_apart(papers), keys_apart(papers[::-1])
    # Assert
    assert (forth == back[::-1], len(set(forth))) == (True, 2)


@pytest.mark.parametrize("order", [(0, 1, 2), (1, 0, 2), (2, 1, 0), (0, 2, 1)])
def test_two_dois_are_two_papers_also_with_an_entry_that_fits_both(order):
    # Arrange
    papers = [("s1", "Sleep", "10.1/a"), ("s1", "Sleep", ""), ("s1", "Sleep", "10.1/c")]
    # Act
    found = dict(zip(order, keys_apart([papers[i] for i in order])))
    # Assert
    assert (found[0] == found[2], found[1] == found[0], "s1" in found.values()) == (
        False,
        True,
        False,
    )
