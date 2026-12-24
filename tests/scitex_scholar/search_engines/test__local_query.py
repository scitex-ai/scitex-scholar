"""Queries as the local databases read them."""

import pytest

from scitex_scholar.search_engines._local_query import (
    keyword_queries,
    plain_query,
    title_queries,
    titled_works,
)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("hippocampus sharp wave", "hippocampus sharp wave"),
        ("What is a gene?", "What is a gene"),
        ("Alzheimer's disease", '"Alzheimer s" disease'),
        ("phase-amplitude coupling", '"phase amplitude" coupling'),
        ("Dropout: a simple way", "Dropout a simple way"),
        ('"sharp wave" ripples', '"sharp wave" ripples'),
        ("(sleep OR rest) AND memory", "( sleep OR rest ) AND memory"),
        ("neuro* sleep", "neuro* sleep"),
        ("sleep AND", "sleep"),
        ("SLEEP AND MEMORY", "sleep and memory"),
        ("?!", ""),
    ],
)
def test_plain_query_is_valid_full_text_syntax(query, expected):
    # Arrange
    # Act
    result = plain_query(query)
    # Assert
    assert result == expected


def test_wanted_words_are_looked_for_in_their_field_first():
    # Arrange
    filters = {"author_includes": ["Smith"], "negative_keywords": ["seizure"]}
    # Act
    queries = keyword_queries("sleep OR rest", filters, ["title", "authors"])
    # Assert
    assert queries == [
        '(sleep OR rest) AND authors:"Smith" NOT seizure',
        "(sleep OR rest) AND Smith NOT seizure",
    ]


def test_a_field_the_database_does_not_know_is_not_asked():
    # Arrange
    filters = {"author_includes": ["Smith"]}
    # Act
    queries = keyword_queries("sleep", filters, ["title"])
    # Assert
    assert queries == ["sleep"]


def test_a_title_is_asked_whole_and_without_its_subtitle():
    # Arrange
    title = "Sleep and memory: a review"
    # Act
    queries = title_queries(title)
    # Assert
    assert queries == [
        'title:"Sleep and memory a review"',
        '"Sleep and memory a review"',
        'title:"Sleep and memory"',
    ]


def test_titled_works_returns_only_works_of_that_title(small_corpus):
    # Arrange
    def search(query, limit):
        return small_corpus.search(query, limit).works

    # Act
    found = {work.doi for work in titled_works("attention is all you need", search)}
    # Assert
    assert found == {"10.1/original", "10.1/copy", "10.1/survey"}
