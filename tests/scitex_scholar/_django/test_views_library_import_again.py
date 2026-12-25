"""Importing or saving a paper that is in the library only fills its record."""

import json

import pytest
from django.test import RequestFactory

from scitex_scholar._django import views
from scitex_scholar.storage.PaperIO import PaperIO

SPARSE = """@article{Later99,
  title = {%s}, author = {Smith, John}, year = {%s}, doi = {10.5/a}, volume = {%s},
}"""


def _import(root, bibtex, **more):
    data = {"bibtex": bibtex, **more}
    request = RequestFactory().post("/api/library/import", data)
    request.scholar_library_root = str(root)
    return json.loads(views.library_import(request).content)


@pytest.fixture
def record(tmp_path):
    """The record of a paper with all that a fetch and a person entered later."""
    _import(tmp_path, SPARSE % ("Sleep in {REM} mice", 2020, 3))
    path = next(tmp_path.glob("MASTER/*/metadata.json"))
    data = json.loads(path.read_text())
    data["metadata"]["path"]["pdfs"] = ["main.pdf"]
    data["metadata"]["basic"]["abstract"] = "We slept."
    data["metadata"]["citation_count"]["total"] = 55
    data["metadata"]["of_a_newer_version"] = {"rating": 5}
    data["container"]["projects"] = ["thesis"]
    data["my_note"] = "read again"
    path.write_text(json.dumps(data, indent=4) + "\n")
    return path


def test_an_import_with_nothing_new_leaves_the_record_as_it_is(tmp_path, record):
    # Arrange
    before = record.read_bytes()
    # Act
    _import(tmp_path, SPARSE % ("Sleep in REM mice", 2020, 3))
    # Assert
    assert record.read_bytes() == before


def test_an_import_fills_an_empty_field_and_nothing_else(tmp_path, record):
    # Arrange
    whole = json.loads(record.read_text())
    whole["metadata"]["publication"]["volume"] = None
    record.write_text(json.dumps(whole))
    # Act
    _import(tmp_path, SPARSE % ("Sleep in REM mice", 2020, 7))
    # Assert
    whole["metadata"]["publication"]["volume"] = "7"
    assert _without_sources(json.loads(record.read_text())) == _without_sources(whole)


def test_a_short_record_gets_no_empty_fields(tmp_path, record):
    # Arrange
    record.write_text('{"metadata": {"basic": {"title": "Sleep"}}}')
    # Act
    _import(tmp_path, SPARSE % ("Sleep", 2020, 3))
    # Assert
    assert "null" not in record.read_text()


def _without_sources(value):
    """A record without the names of who gave each value."""
    if not isinstance(value, dict):
        return value
    return {
        name: _without_sources(held)
        for name, held in value.items()
        if not name.endswith("_engines")
    }


def test_an_entry_that_differs_is_told_and_the_record_kept(tmp_path, record):
    # Arrange
    before = record.read_bytes()
    # Act
    answer = _import(tmp_path, SPARSE % ("Sleep in rats", 2021, 3))
    # Assert
    differs = [{"title": "Sleep in rats", "fields": ["title", "year"]}]
    assert (answer["differs"], record.read_bytes()) == (differs, before)


@pytest.mark.parametrize("broken", ["{ half a rec", "[1]", ""])
def test_a_record_that_cannot_be_read_is_not_written_over(tmp_path, record, broken):
    # Arrange
    record.write_text(broken)
    both = SPARSE % ("Sleep", 2020, 3) + "\n@article{b, title = {Rest in rats}}"
    # Act
    answer = _import(tmp_path, both)
    # Assert
    told = [entry["title"] for entry in answer["not_imported"]]
    assert (record.read_text(), answer["imported"], told) == (broken, 1, ["Sleep"])


def test_a_paper_that_the_command_line_stored_is_found_by_its_doi(tmp_path, record):
    # Arrange: under another id, with the DOI in capitals
    record.write_text(record.read_text().replace("10.5/a", "10.5/A"))
    record.parent.rename(tmp_path / "MASTER" / "ABCD1234")
    # Act
    _import(tmp_path, SPARSE % ("Sleep", 2020, 3))
    # Assert
    assert [paper.name for paper in (tmp_path / "MASTER").iterdir()] == ["ABCD1234"]


def test_the_preview_says_that_it_is_there_under_another_id(tmp_path, record):
    # Arrange
    record.parent.rename(tmp_path / "MASTER" / "ABCD1234")
    # Act
    answer = _import(tmp_path, SPARSE % ("Sleep", 2020, 3), preview="1")
    # Assert
    assert answer["entries"][0]["exists"] is True


@pytest.mark.parametrize("many", [False, True])
def test_a_search_result_saved_again_leaves_the_record_as_it_is(
    tmp_path, record, many
):
    # Arrange
    before = record.read_bytes()
    paper = {"title": "Sleep in rats", "doi": "10.5/a", "citation_count": 7}
    view = views.library_save_bulk if many else views.library_save
    request = RequestFactory().post(
        "/api/library/save",
        data=json.dumps({"papers": [paper]} if many else paper),
        content_type="application/json",
    )
    request.scholar_library_root = str(tmp_path)
    # Act
    view(request)
    # Assert
    assert record.read_bytes() == before


def test_what_an_enrichment_does_not_know_stays(tmp_path, record):
    # Arrange
    paper = views._load_library_paper(tmp_path, record.parent.name)
    paper.metadata.citation_count.total = 60
    # Act
    views._save_library_paper(paper, tmp_path)
    # Assert
    data = json.loads(record.read_text())
    assert (data["my_note"], data["metadata"]["citation_count"]["total"]) == (
        "read again",
        60,
    )


@pytest.mark.parametrize(
    "save",
    [
        views._save_library_paper,
        lambda paper, root: PaperIO(paper, base_dir=root / "MASTER").save_metadata(),
    ],
    ids=["web page", "PaperIO"],
)
def test_a_field_removed_from_the_bib_entry_stays_removed(tmp_path, record, save):
    # Arrange
    data = json.loads(record.read_text())
    data["container"]["of_a_newer_version"] = 5
    record.write_text(json.dumps(data))
    paper = views._load_library_paper(tmp_path, record.parent.name)
    del paper.container.bibtex["fields"]["volume"]
    # Act
    save(paper, tmp_path)
    # Assert
    held = json.loads(record.read_text())["container"]
    assert ("volume" in held["bibtex"]["fields"], held.get("of_a_newer_version")) == (
        False,
        5,
    )
