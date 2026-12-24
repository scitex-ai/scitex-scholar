"""CrossRef works in the shape of search results."""

import pytest

from scitex_scholar.search_engines.individual.CrossRefSearchEngine import (
    CrossRefSearchEngine,
)


@pytest.mark.parametrize(
    ("dates", "year"),
    [
        ({"published-print": {"date-parts": [[1997, 11, 1]]}}, 1997),
        ({"issued": {"date-parts": [[2025, 8, 23]]}}, 2025),
        ({"issued": {"date-parts": [[None]]}}, None),
        ({}, None),
    ],
    ids=["printed", "preprint", "empty date", "no date"],
)
def test_year_of_a_work(dates, year):
    # Arrange
    work = {"DOI": "10.1/x", "title": ["A"], **dates}
    # Act
    result = CrossRefSearchEngine()._crossref_to_standard_format(work)
    # Assert
    assert result["publication"]["year"] == year
