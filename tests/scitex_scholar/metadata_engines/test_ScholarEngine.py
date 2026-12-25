"""How answers of several engines become one record."""

from __future__ import annotations

import asyncio

import pytest

from scitex_scholar.config import ScholarConfig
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


class _Database:
    """An engine that knows some records, or gives the question back."""

    def __init__(self, record=None):
        self.record = record
        self.asked = 0

    def search(self, title=None, doi=None, **_):
        self.asked += 1
        echo = {"basic": {"title": title}, "id": {"doi": doi}}
        return self.record or echo


def _paper(doi, title, authors, year, **publication):
    return {
        "id": {"doi": doi, "doi_engines": ["CrossRef"]},
        "basic": {
            "title": title,
            "title_engines": ["CrossRef"],
            "authors": authors,
            "authors_engines": ["CrossRef"],
            "year": year,
            "year_engines": ["CrossRef"],
        },
        "publication": publication,
    }


GAS = _paper("10.5/one", "Cooking with gas", ["A. Alpha"], 1999)
BRIDGES = _paper("10.5/two", "Bridge corrosion", ["B. Beta"], 2004, volume="44")
SPINDLES = _paper("10.5/right", "Sleep spindles", ["J. Smith"], 2020)
NAMESAKE = _paper(
    "10.5/namesake", "Sleep spindles", ["R. Roe"], 1980, volume="3", volume_engines="PubMed"
)


@pytest.fixture
def engine_with(tmp_path):
    """``engine_with(*databases)``: a ScholarEngine that asks these ones."""

    def make(*databases):
        names = ["CrossRef", "OpenAlex", "PubMed"][: len(databases)]
        config = ScholarConfig(scholar_dir=tmp_path)
        engine = ScholarEngine(engines=names, config=config)
        engine._engine_instances = dict(zip(names, databases))
        return engine

    return make


def _ask(engine, **question):
    return asyncio.run(engine.search_async(**question))


@pytest.mark.parametrize(
    "records",
    [(GAS, BRIDGES), (None, None), ()],
    ids=["other-papers", "nothing-found", "no-database"],
)
def test_without_the_paper_there_is_no_record(engine_with, records):
    # Arrange
    engine = engine_with(*map(_Database, records))
    # Act
    record = _ask(engine, title="Sleep spindles")
    # Assert
    assert record is None


def test_a_namesake_adds_nothing_to_the_record(engine_with):
    # Arrange
    engine = engine_with(_Database(SPINDLES), _Database(NAMESAKE))
    # Act
    record = _ask(engine, title="Sleep spindles")
    # Assert
    assert (record["id"]["doi"], record["publication"]) == ("10.5/right", {})


def test_a_typing_error_in_the_title_does_not_hide_the_doi(engine_with):
    # Arrange
    title = "The sleep spindels of the night"
    known = _paper("10.5/night", "The sleep spindles of the night", ["J. Smith"], 2020)
    engine = engine_with(_Database(known))
    # Act
    record = _ask(engine, doi="10.5/night", title=title)
    # Assert
    assert record["basic"]["year"] == 2020


def test_the_doi_stays_as_it_was_asked_for(engine_with):
    # Arrange
    engine = engine_with(_Database(SPINDLES))
    # Act
    record = _ask(engine, doi="10.5/RIGHT")
    # Assert
    assert record["id"]["doi"] == "10.5/RIGHT"


def test_a_failed_request_is_made_again(engine_with):
    # Arrange
    database = _Database()
    engine = engine_with(database)
    _ask(engine, doi="10.5/right")
    database.record = SPINDLES
    # Act
    record = _ask(engine, doi="10.5/right")
    # Assert
    assert (record or {}).get("basic", {}).get("title") == "Sleep spindles"


def test_an_answer_is_remembered(engine_with):
    # Arrange
    database = _Database(SPINDLES)
    engine = engine_with(database)
    _ask(engine, doi="10.5/right")
    # Act
    _ask(engine, doi="10.5/right")
    # Assert
    assert database.asked == 1


def test_another_paper_remembered_by_an_older_version_is_not_used(engine_with):
    # Arrange
    engine = engine_with(_Database(SPINDLES))
    engine._cache[engine._get_cache_key(title="Sleep spindles")] = BRIDGES
    # Act
    record = _ask(engine, title="Sleep spindles")
    # Assert
    assert record["id"]["doi"] == "10.5/right"
