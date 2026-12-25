"""One DOI is one paper in the library, however it is written."""

from __future__ import annotations

import hashlib
import json

import pytest

from scitex_scholar.config.core._path_helpers import (
    generate_paper_id,
    stored_paper_id,
)


@pytest.mark.parametrize(
    "doi",
    [
        "10.1002/EPI.70076",
        "https://doi.org/10.1002/epi.70076",
        "http://dx.doi.org/10.1002/Epi.70076",
        "doi:10.1002/epi.70076",
    ],
)
def test_a_doi_gives_one_id_in_every_spelling(doi):
    # Arrange
    plain = generate_paper_id(doi="10.1002/epi.70076")
    # Act
    paper_id = generate_paper_id(doi=doi)
    # Assert
    assert paper_id == plain


def _store(master, doi, nested=True):
    """Store a paper as an earlier version did: the id is that of the spelling."""
    paper_id = hashlib.md5(f"DOI:{doi}".encode()).hexdigest()[:8].upper()
    (master / paper_id).mkdir()
    record = {"metadata": {"id": {"doi": doi}}} if nested else {"doi": doi}
    (master / paper_id / "metadata.json").write_text(json.dumps(record))
    return paper_id


@pytest.mark.parametrize("nested", [True, False])
@pytest.mark.parametrize(
    "asked", ["10.1/ABC", "10.1/abc", "10.1/Abc", "https://doi.org/10.1/abc"]
)
def test_a_paper_stored_by_an_earlier_version_keeps_its_id(tmp_path, asked, nested):
    # Arrange
    earlier = _store(tmp_path, "10.1/ABC", nested)
    # Act
    paper_id = stored_paper_id(asked, tmp_path)
    # Assert
    assert paper_id == earlier


def test_a_paper_that_arrives_after_the_first_question_is_found(tmp_path):
    # Arrange
    stored_paper_id("10.1/abc", tmp_path)
    earlier = _store(tmp_path, "10.1/ABC")
    # Act
    paper_id = stored_paper_id("10.1/abc", tmp_path)
    # Assert
    assert paper_id == earlier


def test_a_paper_that_was_set_aside_is_not_found_any_more(tmp_path):
    # Arrange
    earlier = _store(tmp_path, "10.1/ABC")
    stored_paper_id("10.1/abc", tmp_path)
    (tmp_path / earlier).rename(tmp_path.with_name(f"{tmp_path.name}_aside"))
    # Act
    paper_id = stored_paper_id("10.1/abc", tmp_path)
    # Assert
    assert paper_id == generate_paper_id(doi="10.1/abc")


def test_an_unreadable_record_does_not_stop_the_search(tmp_path):
    # Arrange
    for number, text in enumerate(["{ half", "[]", "null", '{"doi": 5}']):
        (tmp_path / f"0000000{number}").mkdir()
        (tmp_path / f"0000000{number}" / "metadata.json").write_text(text)
    earlier = _store(tmp_path, "10.1/ABC")
    # Act
    paper_id = stored_paper_id("10.1/abc", tmp_path)
    # Assert
    assert paper_id == earlier
