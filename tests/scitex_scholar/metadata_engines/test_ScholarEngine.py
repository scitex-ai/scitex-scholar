"""How answers of several engines become one record."""

from __future__ import annotations

import pytest

from scitex_scholar.metadata_engines.ScholarEngine import ScholarEngine


def _record(engine, **publication):
    section = dict(publication)
    section.update({f"{key}_engines": [engine] for key in publication})
    return {"publication": section}


def _merge(*records):
    merged = records[0]
    for record in records[1:]:
        merged = ScholarEngine._merge_metadata_structures(None, merged, record)
    return merged["publication"]


CROSSREF = _record("CrossRef", journal="Machine Learning", first_page="273")
SEMANTIC = _record("Semantic_Scholar", journal="Machine-mediated learning")


@pytest.mark.parametrize(
    "records",
    [(CROSSREF, SEMANTIC), (SEMANTIC, CROSSREF)],
    ids=["crossref-first", "crossref-second"],
)
def test_the_journal_does_not_depend_on_the_order_of_answers(records):
    # Arrange
    answers = records
    # Act
    publication = _merge(*answers)
    # Assert
    assert publication["journal"] == "Machine Learning"


PAGES_A = _record("CrossRef", first_page="436", last_page=None)
PAGES_B = _record("OpenAlex", first_page="1", last_page="9")


@pytest.mark.parametrize("records", [(PAGES_A, PAGES_B), (PAGES_B, PAGES_A)])
def test_first_and_last_page_come_from_one_engine(records):
    # Arrange
    answers = records
    # Act
    publication = _merge(*answers)
    # Assert
    assert (publication["first_page"], publication["last_page"]) == ("436", None)
