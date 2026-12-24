"""Merging an engine's record into a paper read from BibTeX."""

from __future__ import annotations

import pytest

from scitex_scholar.core.Paper import Paper
from scitex_scholar.pipelines.ScholarPipelineMetadataSingle import (
    ScholarPipelineMetadataSingle,
)

RECORD = {
    "basic": {"year": 2012, "authors": ["F. Pedregosa"]},
    "publication": {
        "journal": "arXiv (Cornell University)",
        "issue": "11",
        "publisher": "IEEE",
        "first_page": "2278",
        "last_page": "2324",
    },
}


def _merge(force=False):
    paper = Paper()
    paper.metadata.basic.year = 2011
    paper.metadata.publication.journal = "JMLR"
    pipeline = ScholarPipelineMetadataSingle.__new__(ScholarPipelineMetadataSingle)
    return pipeline._merge_metadata(paper, RECORD, force).metadata


def test_the_year_of_the_seed_is_kept():
    # Arrange
    force = False
    # Act
    metadata = _merge(force)
    # Assert
    assert metadata.basic.year == 2011


def test_force_takes_the_year_of_the_record():
    # Arrange
    force = True
    # Act
    metadata = _merge(force)
    # Assert
    assert metadata.basic.year == 2012


@pytest.mark.parametrize(
    "field, value",
    [
        ("journal", "JMLR"),
        ("issue", "11"),
        ("publisher", "IEEE"),
        ("pages", "2278--2324"),
    ],
)
def test_the_record_fills_only_missing_publication_fields(field, value):
    # Arrange
    metadata = _merge()
    # Act
    merged = getattr(metadata.publication, field)
    # Assert
    assert merged == value
