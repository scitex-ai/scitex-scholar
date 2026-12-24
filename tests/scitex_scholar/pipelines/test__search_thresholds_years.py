"""Year bounds hold for the result, whatever the engines send.

The stub engine ignores every filter, as the local corpora do.
"""

import asyncio

import pytest

from scitex_scholar.pipelines._search_thresholds import merge_filters, year_bounds
from scitex_scholar.pipelines.ScholarPipelineSearchParallel import (
    ScholarPipelineSearchParallel,
)
from scitex_scholar.pipelines.ScholarPipelineSearchSingle import (
    ScholarPipelineSearchSingle,
)
from scitex_scholar.search_engines.ScholarSearchEngine import ScholarSearchEngine

_YEARS = (2012, 2017, 2018, 2021, None)
_MODES = pytest.mark.parametrize(
    "pipeline_cls",
    [ScholarPipelineSearchParallel, ScholarPipelineSearchSingle],
    ids=["parallel", "single"],
)


class _Engine:
    """Returns one paper per year and records the filters it was given."""

    def __init__(self, name, years=_YEARS):
        self.name = name
        self.years = years
        self.seen = []

    def search_by_keywords(self, query, filters=None, max_results=100):
        self.seen.append(filters)
        return [
            {
                "id": {"doi": f"10.1/{self.name}-{year}"},
                "basic": {"title": f"{self.name} {year}"},
                "publication": {"year": year},
            }
            for year in self.years
        ]


def _pipeline(pipeline_cls, local=_YEARS, online=_YEARS):
    return pipeline_cls(
        engines={
            "CrossRefLocal": _Engine("CrossRefLocal", local),
            "CrossRef": _Engine("CrossRef", online),
        },
        source_tiers={"primary": ["CrossRefLocal"], "online_fallback": ["CrossRef"]},
    )


def _found(pipeline, filters):
    out = asyncio.run(pipeline.search_async(query="hippocampus", filters=filters))
    return [paper["year"] for paper in out["results"]]


@_MODES
@pytest.mark.parametrize("name", ["year_min", "year_start", "year_from", "min_year"])
def test_no_paper_before_the_first_year_whatever_the_bound_is_called(
    pipeline_cls, name
):
    # Arrange
    pipeline = _pipeline(pipeline_cls)
    # Act
    years = _found(pipeline, {name: 2018})
    # Assert
    assert years == [2018, 2021]


@_MODES
@pytest.mark.parametrize("name", ["year_max", "year_end", "year_to", "max_year"])
def test_no_paper_after_the_last_year_whatever_the_bound_is_called(pipeline_cls, name):
    # Arrange
    pipeline = _pipeline(pipeline_cls)
    # Act
    years = _found(pipeline, {name: 2017})
    # Assert
    assert years == [2012, 2017]


@_MODES
def test_the_engine_is_told_the_bounds(pipeline_cls):
    # Arrange
    pipeline = _pipeline(pipeline_cls)
    # Act
    _found(pipeline, {"year_min": 2018, "year_max": 2020})
    seen = pipeline.primary_engines["CrossRefLocal"].seen[0]
    # Assert
    assert (seen["year_start"], seen["year_end"]) == (2018, 2020)


@_MODES
def test_the_online_sources_are_asked_when_the_local_ones_have_nothing_in_range(
    pipeline_cls,
):
    # Arrange
    pipeline = _pipeline(pipeline_cls, local=(2001,), online=(2022,))
    # Act
    years = _found(pipeline, {"year_min": 2018})
    # Assert
    assert years == [2022]


@_MODES
def test_a_bound_of_none_is_no_bound(pipeline_cls):
    # Arrange
    pipeline = _pipeline(pipeline_cls)
    # Act
    years = _found(pipeline, {"year_min": None, "max_year": None})
    # Assert
    assert years == list(_YEARS)


@_MODES
def test_a_bound_that_is_no_year_is_an_error(pipeline_cls):
    # Arrange
    pipeline = _pipeline(pipeline_cls)
    # Act
    ctx = pytest.raises(ValueError, match="year_min must be a year, not 'recent'")
    # Assert
    with ctx:
        _found(pipeline, {"year_min": "recent"})


@pytest.mark.parametrize("mode", ["parallel", "single"])
@pytest.mark.parametrize(
    "query, filters",
    [
        ("hippocampus", {"year_min": 2018}),
        ("hippocampus year:>2018", None),
        ("hippocampus year:2018-2030", None),
        ("hippocampus -ymin 2018", None),
        ("hippocampus --year-min 2018 --year-max 2030", None),
        ("hippocampus year:>2012", {"year_min": 2018}),
        ("hippocampus year:>2021", {"min_year": 2018}),
    ],
)
def test_the_search_engine_keeps_to_the_first_year(mode, query, filters):
    # Arrange
    engine = ScholarSearchEngine(default_mode=mode)
    engine.parallel_pipeline = _pipeline(ScholarPipelineSearchParallel)
    engine.single_pipeline = _pipeline(ScholarPipelineSearchSingle)
    # Act
    out = asyncio.run(engine.search(query, filters=filters))
    # Assert
    assert [paper["year"] for paper in out["results"]] == [2018, 2021]


def test_the_strictest_of_two_names_for_one_bound_counts():
    # Arrange
    filters = {"year_min": 2018, "year_start": 2020, "year_to": 2024, "max_year": 2022}
    # Act
    bounds = year_bounds(filters)
    # Assert
    assert bounds == (2020, 2022)


def test_a_given_filter_replaces_the_one_in_the_query_under_any_name():
    # Arrange
    parsed = {"year_start": 2020, "year_end": 2024, "min_citations": 5}
    # Act
    merged = merge_filters(parsed, {"min_year": 2015})
    # Assert
    assert merged == {"min_year": 2015, "year_end": 2024, "min_citations": 5}
