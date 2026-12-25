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
    ],
)
def test_a_key_names_one_paper(papers, keys):
    # Arrange
    given = papers
    # Act
    found = keys_apart(given)
    # Assert
    assert found == keys


def test_papers_of_one_first_word_get_keys_that_do_not_depend_on_the_order():
    # Arrange
    papers = [("s2020", "Sleep in mice", ""), ("s2020", "Sleep in men", "")]
    # Act
    forth, back = keys_apart(papers), keys_apart(papers[::-1])
    # Assert
    assert (forth == back[::-1], len(set(forth))) == (True, 2)
