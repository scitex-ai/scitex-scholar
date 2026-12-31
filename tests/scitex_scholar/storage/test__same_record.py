"""Which record of a library is the paper that comes in."""

import json
import os
import time

import pytest

from scitex_scholar.core.Paper import Paper
from scitex_scholar.storage._same_record import StoredPapers

BASIC = {"title": "Editorial", "authors": ["John Smith"], "year": 2020}


def _paper(doi=None, publication=None, **basic):
    return Paper.from_dict(
        {
            "metadata": {
                "id": {"doi": doi},
                "basic": {**BASIC, **basic},
                "publication": publication or {},
            }
        }
    )


@pytest.fixture
def store(tmp_path):
    """Writes records into a library, and gives the papers in it."""

    def write(**records):
        for paper_id, record in records.items():
            folder = tmp_path / "MASTER" / paper_id
            folder.mkdir(parents=True)
            text = record if isinstance(record, str) else json.dumps(record)
            (folder / "metadata.json").write_text(text)
        return StoredPapers(tmp_path)

    return write


def _record(doi=None, publication=None, **basic):
    return _paper(doi, publication, **basic).to_dict()


@pytest.mark.parametrize(
    "stored,found,same",
    [
        (_record("10.5/A"), _paper("doi:10.5/a", title="Other"), True),
        (_record("10.5/a"), _paper("10.5/b"), False),
        (_record(), _paper("10.5/a"), True),
        (_record(), _paper(year=2021), True),
        (_record(), _paper(year=2022), False),
        (_record(), _paper(authors=["Smith, J.", "Lee, A."]), True),
        (_record(), _paper(authors=["Kim Park"]), False),
        (_record(authors=None), _paper(authors=None), True),
        (_record(authors=None, year=None), _paper(), False),
        (_record(None, {"volume": "3"}), _paper(None, {"volume": "4"}), False),
        (_record(None, {"pages": "1-2"}), _paper(None, {"pages": "7-9"}), False),
        ({"title": "Editorial", "authors": ["John Smith"]}, _paper(), True),
    ],
    ids=[
        "one DOI in two spellings",
        "two DOIs",
        "one has no DOI",
        "one year apart",
        "two years apart",
        "author in another spelling",
        "another first author",
        "only the year is known",
        "neither author nor year is known",
        "another volume",
        "another first page",
        "record of an early version",
    ],
)
def test_the_same_paper_is_found(store, stored, found, same):
    # Arrange
    papers = store(AAAA=stored)
    # Act
    paper_id = papers.find(found)
    # Assert
    assert paper_id == ("AAAA" if same else None)


def test_a_paper_that_fits_two_records_is_none_of_them(store):
    # Arrange
    papers = store(AAAA=_record("10.5/a"), BBBB=_record("10.5/b"))
    # Act
    paper_id = papers.find(_paper())
    # Assert
    assert paper_id is None


@pytest.mark.parametrize("broken", ["{ half", "[1]", '{"metadata": {"basic": 3}}'])
def test_a_broken_record_does_not_hide_the_others(store, broken):
    # Arrange
    papers = store(AAAA=broken, BBBB=_record())
    # Act
    paper_id = papers.find(_paper())
    # Assert
    assert paper_id == "BBBB"


def test_a_paper_stored_in_the_meantime_is_found(store):
    # Arrange
    papers = store()
    papers.add("CCCC", _paper("10.5/c"))
    # Act
    paper_id = papers.find(_paper("10.5/C"))
    # Assert
    assert paper_id == "CCCC"


def _read_an_hour_ago(tmp_path, records):
    """This process has read these records, last changed an hour ago."""
    for paper_id, record in records.items():
        _put(tmp_path, paper_id, record, 3600)
    StoredPapers(tmp_path)


def _put(tmp_path, paper_id, record, age):
    file = tmp_path / "MASTER" / paper_id / "metadata.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(record))
    os.utime(file, (time.time() - age,) * 2)


@pytest.mark.parametrize(
    "doi,paper_id", [("10.5/new", "AAAA"), ("10.5/old", None)], ids=["now", "before"]
)
def test_a_record_that_was_changed_is_read_again(tmp_path, doi, paper_id):
    # Arrange
    _read_an_hour_ago(tmp_path, {"AAAA": _record("10.5/old")})
    _put(tmp_path, "AAAA", _record("10.5/new"), 1800)
    # Act
    found = StoredPapers(tmp_path).find(_paper(doi, title="Other"))
    # Assert
    assert found == paper_id


def test_a_record_changed_twice_in_one_moment_is_read_again(tmp_path):
    # Arrange: the same size and the same time on the file
    now = time.time()
    file = tmp_path / "MASTER" / "AAAA" / "metadata.json"
    _put(tmp_path, "AAAA", _record("10.5/old"), 0)
    os.utime(file, (now, now))
    StoredPapers(tmp_path)
    file.write_text(json.dumps(_record("10.5/new")))
    os.utime(file, (now, now))
    # Act
    found = StoredPapers(tmp_path).find(_paper("10.5/new", title="Other"))
    # Assert
    assert found == "AAAA"


# EOF
