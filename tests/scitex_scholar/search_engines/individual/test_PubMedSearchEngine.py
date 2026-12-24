"""PubMed search: the year where search results have it, and wanted words."""

from scitex_scholar.search_engines.individual.PubMedSearchEngine import (
    PubMedSearchEngine,
)


def test_the_year_stands_with_the_journal():
    # Arrange
    record = {"basic": {"title": "A", "year": 2020}, "publication": {"journal": "J"}}
    # Act
    result = PubMedSearchEngine._with_year_in_place(record)
    # Assert
    assert result["publication"] == {"journal": "J", "year": 2020}


def test_a_wanted_author_is_asked_as_an_author():
    # Arrange
    filters = {"author_includes": ["Smith"]}
    # Act
    query = PubMedSearchEngine()._build_pubmed_query("sleep", filters)
    # Assert
    assert query.endswith('"Smith"[Author]')
