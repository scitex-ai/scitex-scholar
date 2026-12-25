"""What counts as the same title, and which queries read like one."""

import pytest

from scitex_scholar._utils.text._title_match import (
    looks_like_title,
    may_be_title,
    rank_by_title,
    title_score,
)


@pytest.mark.parametrize(
    ("query", "title", "score"),
    [
        ("the protein data bank", "The Protein Data Bank.", 3),
        ("Etude de la memoire", "Étude de la <i>mémoire</i>", 3),
        ("CO2 in water", "CO&lt;sub&gt;2&lt;/sub&gt; in water", 3),
        ("Dropout", "Dropout: a simple way to prevent overfitting", 2),
        ("Dropout: a simple way to prevent overfitting", "Dropout", 2),
        ("What is a gene", "What is a gene? An updated definition", 2),
        (
            "deep residual learning for image recogniton",
            "Deep Residual Learning for Image Recognition",
            1,
        ),
        ("deep learning", "Deep learning in medicine", 0),
        ("Is attention all you need", "Attention is all you need", 0),
        ("", "Anything", 0),
        ("anything", None, 0),
    ],
)
def test_title_score_of_query_and_title(query, title, score):
    # Arrange
    # Act
    result = title_score(query, title)
    # Assert
    assert result == score


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("What is a gene?", True),
        ("The structure of scientific revolutions", True),
        ("Sleep, memory, and plasticity", True),
        ("Highly accurate protein structure prediction with AlphaFold", True),
        ("ATTENTION IS ALL YOU NEED", True),
        ("hippocampus sharp wave ripples", False),
        ("sleep AND memory OR plasticity in the brain", False),
        ("sleep and memory", False),
        ("10.1007/978-94-011-4631-9_16", False),
        ("", False),
    ],
)
def test_looks_like_title_tells_titles_from_keywords(query, expected):
    # Arrange
    # Act
    result = looks_like_title(query)
    # Assert
    assert result is expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [("long short-term memory", True), ("deep learning", False), ("a OR b", False)],
)
def test_may_be_title_needs_three_words(query, expected):
    # Arrange
    # Act
    result = may_be_title(query)
    # Assert
    assert result is expected


def _ranked(query, papers):
    return rank_by_title(papers, query, lambda paper: paper[0], lambda paper: paper[1])


def test_of_two_papers_of_the_title_the_more_cited_one_leads():
    # Arrange
    papers = [("Other", 9), ("On deep learning", 1), ("On Deep Learning", 5)]
    # Act
    ranked = _ranked("on deep learning", papers)
    # Assert
    assert ranked == [("On Deep Learning", 5), ("On deep learning", 1), ("Other", 9)]


@pytest.mark.parametrize(
    "query", ["epilepsy", "sleep epilepsy", "deep neural networks"]
)
def test_the_order_of_other_papers_is_not_touched(query):
    # Arrange
    papers = [("B", 1), ("Epilepsy: a review", 9), ("A", 5), ("Sleep epilepsy", 7)]
    # Act
    ranked = _ranked(query, papers)
    # Assert
    assert ranked == papers
