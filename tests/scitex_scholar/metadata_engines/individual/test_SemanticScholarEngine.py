"""Title searches in Semantic Scholar."""

from __future__ import annotations

import pytest

from scitex_scholar.metadata_engines.individual.SemanticScholarEngine import (
    SemanticScholarEngine,
)

PAPER = {
    "title": "Sleep spindles",
    "year": 2020,
    "authors": [{"name": "Jane Roe"}],
    "externalIds": {"DOI": "10.5/roe"},
}


@pytest.mark.parametrize("author, found", [("Smith, John", False), ("Roe, J.", True)])
def test_an_author_given_as_text_is_compared_by_name(service, author, found):
    # Arrange
    engine = SemanticScholarEngine()
    engine.base_url = service(lambda *_: (200, {"data": [PAPER]}))
    # Act
    record = engine.search(title="Sleep spindles", authors=author)
    # Assert
    assert bool(record) is found
