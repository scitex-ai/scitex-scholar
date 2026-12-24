"""One reading of an engine's answer for every pipeline."""

import asyncio

import pytest

from scitex_scholar.pipelines._engine_results import paper_from_result, read_answer
from scitex_scholar.pipelines.ScholarPipelineSearchParallel import (
    ScholarPipelineSearchParallel,
)
from scitex_scholar.pipelines.ScholarPipelineSearchSingle import (
    ScholarPipelineSearchSingle,
)


def _result(title="A paper", **places):
    return {"id": {}, "basic": {"title": title}, "publication": {}, **places}


@pytest.mark.parametrize(
    "result",
    [
        _result(publication={"year": 2020}),
        _result(basic={"title": "A paper", "year": 2020}),
        _result(publication=None, basic={"title": "A paper", "year": 2020}),
    ],
    ids=["with the journal", "with the title", "no journal"],
)
def test_the_year_is_read_wherever_the_engine_keeps_it(result):
    # Arrange
    # Act
    paper = paper_from_result(result, "PubMed")
    # Assert
    assert paper.metadata.basic.year == 2020


def test_a_paper_without_a_year_is_noted():
    # Arrange
    undated = []
    # Act
    read_answer([_result("No year")], "PubMed", {"year_min": 2020}, undated)
    # Assert
    assert [paper.metadata.basic.title for paper in undated] == ["No year"]


class _Source:
    """Keeps the year with the title, as the PubMed engine does."""

    def search_by_keywords(self, query, filters=None, max_results=100):
        return [_result(basic={"title": "Sleep", "year": 2020})]


@pytest.mark.parametrize(
    "pipeline_cls", [ScholarPipelineSearchParallel, ScholarPipelineSearchSingle]
)
def test_a_search_shows_that_year(pipeline_cls):
    # Arrange
    pipeline = pipeline_cls(engines={"PubMed": _Source()})
    # Act
    found = asyncio.run(
        pipeline.search_async(query="sleep", filters={"year_min": 2019})
    )
    # Assert
    assert [paper["year"] for paper in found["results"]] == [2020]


@pytest.mark.parametrize(
    ("given", "year"), [(1886, 1886), (1665, 1665), (9999, None), ("n.d.", None)]
)
def test_an_old_year_is_kept_and_an_impossible_one_is_unknown(given, year):
    # Arrange
    result = _result(basic={"title": "A paper", "year": given})
    # Act
    papers = read_answer([result], "CrossRefLocal", {})
    # Assert
    assert [paper.metadata.basic.year for paper in papers] == [year]
