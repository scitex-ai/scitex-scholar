"""One search from the query to the list, over a small real full-text index."""

import asyncio

import pytest

_MODES = pytest.mark.parametrize("mode", ["parallel", "single"])


def _search(engine, query, **given):
    return asyncio.run(engine.search(query, **{"max_results": 10, **given}))


def _dois(payload):
    return [paper["doi"] for paper in payload["results"]]


@_MODES
@pytest.mark.parametrize(
    "query",
    [
        "Attention Is All You Need",
        "attention is all you need",
        "ATTENTION IS ALL YOU NEED.",
        '"Attention is all you need"',
    ],
)
def test_the_paper_of_the_searched_title_comes_first(local_search, mode, query):
    # Arrange
    # Act
    found = _dois(_search(local_search, query, mode=mode))
    # Assert
    assert found[0] == "10.1/original"


def test_a_title_that_only_adds_a_subtitle_comes_next(local_search):
    # Arrange
    # Act
    found = _dois(_search(local_search, "Attention is all you need"))
    # Assert
    assert found[:3] == ["10.1/original", "10.1/copy", "10.1/survey"]


@pytest.mark.parametrize(
    ("query", "doi"),
    [("What is a gene?", "10.1/gene"), ("Alzheimer's disease", "10.1/disease")],
)
def test_punctuation_in_the_query_does_not_empty_the_result(local_search, query, doi):
    # Arrange
    # Act
    found = _dois(_search(local_search, query))
    # Assert
    assert found == [doi]


def test_the_second_half_of_a_hyphenated_word_is_not_excluded(local_search):
    # Arrange
    # Act
    found = _dois(_search(local_search, "long-duration ripples"))
    # Assert
    assert found == ["10.1/ripples"]


@_MODES
def test_an_excluded_word_leaves_its_papers_out(local_search, mode):
    # Arrange
    # Act
    found = _dois(_search(local_search, "long duration -seizure", mode=mode))
    # Assert
    assert found == ["10.1/ripples"]


@_MODES
def test_an_author_option_in_the_query_keeps_only_that_author(local_search, mode):
    # Arrange
    # Act
    found = _dois(_search(local_search, "attention -a Smith", mode=mode))
    # Assert
    assert found == ["10.1/survey", "10.1/copy", "10.1/undated"]


def test_an_author_alone_is_a_search(local_search):
    # Arrange
    filters = {"author_includes": ["Gerstein"]}
    # Act
    found = _dois(_search(local_search, "", filters=filters))
    # Assert
    assert found == ["10.1/gene"]


@_MODES
def test_a_year_limit_holds_for_the_paper_found_by_its_title(local_search, mode):
    # Arrange
    filters = {"year_min": 2020}
    # Act
    found = _dois(
        _search(local_search, "Attention is all you need", mode=mode, filters=filters)
    )
    # Assert
    assert found[:2] == ["10.1/copy", "10.1/survey"]


@_MODES
def test_papers_without_a_year_are_left_out_and_counted(local_search, mode):
    # Arrange
    filters = {"year_min": 2023}
    # Act
    payload = _search(local_search, "attention -a Smith", mode=mode, filters=filters)
    # Assert
    assert (
        _dois(payload),
        payload["metadata"]["left_out"]["year_unknown"],
        payload["metadata"]["left_out"]["message"],
    ) == (
        ["10.1/survey", "10.1/copy"],
        1,
        "1 paper whose year is unknown was left out, because a year limit was given.",
    )


def test_without_a_year_limit_nothing_is_reported_as_left_out(local_search):
    # Arrange
    # Act
    payload = _search(local_search, "attention")
    # Assert
    assert payload["metadata"]["left_out"] is None


def test_one_source_alone_is_not_called_exact(local_search):
    # Arrange
    # Act
    payload = _search(local_search, "Attention is all you need")
    # Assert
    assert payload["metadata"]["title_lookup"] == {
        "exact": False,
        "note": "Found in one source (CrossRef). Check authors and year.",
        "note_template": "Found in one source (%(source)s). Check authors and year.",
        "note_values": {"source": "CrossRef"},
        "same_title_records": 1,
        "message": "1 other record carries the same title.",
        "sources_asked": ["CrossRefLocal"],
        "sources_found": ["CrossRefLocal"],
        "sources_unanswered": [],
    }


def test_the_namesake_stays_in_the_list(local_search):
    # Arrange
    # Act
    payload = _search(local_search, "Attention is all you need")
    # Assert
    assert [
        (paper["doi"], paper["same_title_records"])
        for paper in payload["results"]
        if "same_title_records" in paper
    ] == [("10.1/original", 1), ("10.1/copy", 1)]


def test_a_limit_that_leaves_out_the_leading_paper_is_told(local_search):
    # Arrange
    filters = {"year_min": 2020}
    # Act
    payload = _search(local_search, "Attention is all you need", filters=filters)
    # Assert
    assert payload["metadata"]["title_lookup"]["note"] == (
        "The leading paper of this title (2017) is outside the limits."
    )


def test_search_by_title_shows_the_paper_of_that_title(local_search):
    # Arrange
    search = local_search.search_by_title("Long-duration ripples")
    # Act
    found = _dois(asyncio.run(search))
    # Assert
    assert found == ["10.1/ripples"]
