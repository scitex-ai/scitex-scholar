"""Titles as databases send them -> BibTeX that prints as the title reads."""

from __future__ import annotations

import pytest
from scitex_scholar._bibtex_text import encode_bibtex_field, protect_title_case


@pytest.mark.parametrize(
    ("title", "tex"),
    [
        (
            "ZrO<sub>2</sub>Bioceramics with TiO<sub>2</sub>addition",
            r"{ZrO\textsubscript{2}} Bioceramics with {TiO\textsubscript{2}} addition",
        ),
        ("mRNA in <i>Homo sapiens</i>", r"{mRNA} in \textit{Homo sapiens}"),
        ("H<sub>2</sub>O at 10<sup>-3</sup> M", r"{H\textsubscript{2}O} at 10\textsuperscript{-3} M"),
        ("Salt &amp; water, p < 0.05", r"Salt \& water, p < 0.05"),
        ("A TITLE IN CAPITALS", "A TITLE IN CAPITALS"),
        ("Plain words only", "Plain words only"),
        (r"{DNA} \& more", r"{DNA} \& more"),
    ],
)
def test_a_database_title_prints_as_it_reads(title, tex):
    # Arrange
    protected = protect_title_case(title)
    # Act
    field = encode_bibtex_field("title", protected)
    # Assert
    assert field == tex


def test_an_encoded_title_is_not_encoded_again():
    # Arrange
    once = encode_bibtex_field("title", protect_title_case("ZrO<sub>2</sub> &amp; DNA"))
    # Act
    twice = encode_bibtex_field("title", protect_title_case(once))
    # Assert
    assert twice == once


def test_an_address_keeps_what_looks_like_markup():
    # Arrange
    url = "https://example.org/a?x=1&amp;y=<i>"
    # Act
    field = encode_bibtex_field("url", url)
    # Assert
    assert field == url


def test_a_search_result_is_exported_with_volume_and_pages():
    # Arrange
    from scitex_scholar._django.views import (
        _paper_from_save_payload,
        _paper_obj_to_formatting_dict,
    )
    from scitex_scholar.formatting import to_bibtex

    row = {"title": "T", "authors": ["A B"], "volume": "21", "issue": "2", "pages": "141-144"}
    # Act
    entry = to_bibtex(_paper_obj_to_formatting_dict(_paper_from_save_payload(row)))
    # Assert
    assert [f in entry for f in ("volume = {21}", "number = {2}", "pages = {141-144}")] == [True] * 3


def test_an_openalex_result_has_volume_issue_and_pages():
    # Arrange
    from scitex_scholar.search_engines.individual.OpenAlexSearchEngine import OpenAlexSearchEngine

    work = {"title": "T", "biblio": {"volume": "21", "issue": "2", "first_page": "141", "last_page": "144"}}
    # Act
    found = OpenAlexSearchEngine()._openalex_to_standard_format(work)["publication"]
    # Assert
    assert (found["volume"], found["issue"], found["pages"]) == ("21", "2", "141-144")
