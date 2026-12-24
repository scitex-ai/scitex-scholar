"""One reading of a query, with options, fields and excluded words."""

import pytest

from scitex_scholar.pipelines.SearchQueryParser import SearchQueryParser


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "sleep -a Smith",
            {"positive_keywords": ["sleep"], "author_includes": ["Smith"]},
        ),
        (
            "sleep -a -Jones",
            {"positive_keywords": ["sleep"], "author_excludes": ["Jones"]},
        ),
        (
            "sleep -t theta -j Nature -seizure year:2020-2024",
            {
                "positive_keywords": ["sleep"],
                "title_includes": ["theta"],
                "journal_includes": ["Nature"],
                "negative_keywords": ["seizure"],
                "year_start": 2020,
                "year_end": 2024,
            },
        ),
        ("long-duration ripples", {"positive_keywords": ["long-duration", "ripples"]}),
        ("CAR-T cell therapy", {"positive_keywords": ["CAR-T", "cell", "therapy"]}),
    ],
)
def test_read_knows_options_fields_and_excluded_words(query, expected):
    # Arrange
    # Act
    filters = SearchQueryParser.read(query)
    # Assert
    assert filters == expected
