"""Fields read from a work of the local Crossref copy."""

from __future__ import annotations

import pytest

from scitex_scholar.metadata_engines.individual.CrossRefLocalEngine import CrossRefLocalEngine


@pytest.mark.parametrize(
    "page, first, last",
    [
        ("2278-2324", "2278", "2324"),
        ("e1005", "e1005", None),
        (None, None, None),
    ],
)
def test_the_page_range_is_read(page, first, last):
    # Arrange
    item = {"DOI": "10.1109/5.726791", "title": ["T"], "page": page}
    # Act
    publication = CrossRefLocalEngine()._extract_metadata_from_crossref_data(item, "dict")[
        "publication"
    ]
    # Assert
    assert (publication["first_page"], publication["last_page"]) == (first, last)
