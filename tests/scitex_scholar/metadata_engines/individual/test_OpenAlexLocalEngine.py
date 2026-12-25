"""Title searches in the local OpenAlex database."""

from __future__ import annotations

import pytest

from scitex_scholar.metadata_engines.individual.OpenAlexLocalEngine import (
    OpenAlexLocalEngine,
)

BRIDGES = {"doi": "https://doi.org/10.5/bridges", "title": "Bridge corrosion"}
SPINDLES = {"doi": "https://doi.org/10.5/spindles", "title": "Sleep spindles"}


@pytest.mark.parametrize(
    "works, doi",
    [([BRIDGES], None), ([BRIDGES, SPINDLES], "10.5/spindles")],
    ids=["another-paper", "second-hit"],
)
def test_the_first_hit_is_no_answer_unless_it_has_the_title(service, works, doi):
    # Arrange
    engine = OpenAlexLocalEngine(api_url=service(lambda *_: (200, {"results": works})))
    # Act
    record = engine.search(title="Sleep spindles")
    # Assert
    assert record["id"]["doi"] == doi
