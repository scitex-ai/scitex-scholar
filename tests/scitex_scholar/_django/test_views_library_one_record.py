"""A paper that the library has under another id gets no second record."""

import json

import pytest
from django.test import RequestFactory

from scitex_scholar._django import views
from scitex_scholar.config import ScholarConfig
from scitex_scholar.core.Paper import Paper
from scitex_scholar.storage import LibraryManager
from scitex_scholar.storage._master_store import add_paper

FOUND = {
    "title": "Sleep in REM mice",
    "authors": ["John Smith", "Ann Lee"],
    "year": 2020,
    "venue": "J Sleep",
    "volume": "3",
    "pages": "11-19",
}
IN_CAPITALS = {**FOUND, "doi": "10.5/ABC"}
ENTRY = """@article{Smith20,
  title = {Sleep in {REM} mice}, author = {Smith, John}, year = {2020}%s
}"""


def _paper(row):
    basic = {name: row[name] for name in ("title", "authors", "year")}
    return Paper.from_dict({"metadata": {"basic": basic, "id": {"doi": row.get("doi")}}})


def _by_command_line(row, tmp_path):
    config = ScholarConfig(scholar_dir=tmp_path)
    LibraryManager(config=config).save_resolved_paper(paper_data=_paper(row))
    return config.path_manager.library_dir


def _by_hub(row, tmp_path):
    basic = {name: row[name] for name in ("title", "authors", "year")}
    kind = "doi" if row.get("doi") else "arxiv"
    add_paper(tmp_path, row.get("doi") or "2001.00001", kind, metadata={"basic": basic})
    return tmp_path


def _post(view, root, path, data, **kind):
    request = RequestFactory().post(f"/api/library/{path}", data, **kind)
    request.scholar_library_root = root
    return json.loads(view(request).content)


def _save(root, row):
    return _post(
        views.library_save, root, "save", json.dumps(row), content_type="application/json"
    )


def _save_bulk(root, row):
    data = json.dumps({"papers": [row]})
    return _post(
        views.library_save_bulk, root, "save-bulk", data, content_type="application/json"
    )


def _import(root, row):
    doi = f", doi = {{{row['doi']}}}" if row.get("doi") else ""
    return _post(views.library_import, root, "import", {"bibtex": ENTRY % doi})


def _from_zotero(root, row):
    views._persist_imported_papers([_paper(row)], root, RequestFactory().post("/"))


def _ids(root):
    return sorted(file.parent.name for file in root.glob("MASTER/*/metadata.json"))


WAYS = [_save, _save_bulk, _import, _from_zotero]


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("store", [_by_command_line, _by_hub])
@pytest.mark.parametrize(
    "stored,found",
    [
        ({**FOUND, "doi": "10.5/abc"}, IN_CAPITALS),
        ({**FOUND, "doi": "10.5/abc"}, {**FOUND, "doi": "https://doi.org/10.5/abc"}),
        (FOUND, IN_CAPITALS),
        (IN_CAPITALS, FOUND),
        (FOUND, FOUND),
    ],
    ids=["capitals", "address", "stored without DOI", "found without DOI", "no DOI"],
)
def test_a_stored_paper_gets_no_second_record(tmp_path, store, way, stored, found):
    # Arrange
    root = store(stored, tmp_path)
    before = _ids(root)
    # Act
    way(root, found)
    # Assert
    assert _ids(root) == before


@pytest.mark.parametrize("way", [_save, _save_bulk])
def test_the_page_still_lists_the_library_after_a_save(tmp_path, way):
    # Arrange
    root = _by_command_line(IN_CAPITALS, tmp_path)
    request = RequestFactory().get("/api/library")
    request.scholar_library_root = root
    # Act
    way(root, IN_CAPITALS)
    # Assert
    assert json.loads(views.library_list(request).content).get("total") == 1


def test_save_answers_with_the_id_that_the_paper_has(tmp_path):
    # Arrange
    root = _by_hub(IN_CAPITALS, tmp_path)
    before = _ids(root)
    # Act
    answer = _save(root, IN_CAPITALS)
    # Assert
    assert [answer["library_id"]] == before


def test_save_fills_the_record_that_is_there(tmp_path):
    # Arrange
    root = _by_command_line(FOUND, tmp_path)
    # Act
    _save(root, IN_CAPITALS)
    # Assert
    record = json.loads(next(root.glob("MASTER/*/metadata.json")).read_text())
    assert record["metadata"]["id"]["doi"] == "10.5/ABC"


def test_one_paper_twice_in_a_bulk_save_is_stored_once(tmp_path):
    # Arrange: from two sources, one without the DOI
    data = json.dumps({"papers": [IN_CAPITALS, FOUND]})
    # Act
    _post(
        views.library_save_bulk, tmp_path, "save-bulk", data, content_type="application/json"
    )
    # Assert
    assert len(_ids(tmp_path)) == 1


@pytest.mark.parametrize(
    "other",
    [
        {"doi": "10.5/other"},
        {"title": "Sleep in REM rats"},
        {"authors": ["Kim Park"]},
        {"year": 2023},
    ],
    ids=["DOI", "title", "first author", "year"],
)
def test_another_paper_gets_its_own_record(tmp_path, other):
    # Arrange: the stored paper has a DOI only where the DOI tells them apart
    stored = {**FOUND, "doi": "10.5/abc"} if "doi" in other else FOUND
    root = _by_hub(stored, tmp_path)
    # Act
    _save(root, {**FOUND, **other})
    # Assert
    assert len(_ids(root)) == 2


@pytest.mark.parametrize("way", [_save, _save_bulk])
@pytest.mark.parametrize(
    "corrected", [{"doi": "10.5/right"}, {"title": "Sleep in REM rats"}, {}]
)
def test_the_id_of_a_stored_paper_leads_to_its_record(tmp_path, way, corrected):
    # Arrange: DOI or title were corrected in what comes in
    root = _by_command_line(IN_CAPITALS, tmp_path)
    before = _ids(root)
    # Act
    way(root, {**IN_CAPITALS, **corrected, "paper_id": before[0]})
    # Assert
    assert _ids(root) == before


@pytest.mark.parametrize("way", [_save, _save_bulk])
def test_the_id_decides_when_another_paper_fits_too(tmp_path, way):
    # Arrange: the title of one paper is corrected to that of another one
    root = _by_command_line(IN_CAPITALS, tmp_path)
    mine = {**FOUND, "title": "Slep in REM mice", "abstract": ""}
    own = _save(root, mine)["library_id"]
    # Act
    way(root, {**FOUND, "abstract": "Mine", "paper_id": own})
    # Assert
    record = json.loads((root / "MASTER" / own / "metadata.json").read_text())
    assert record["metadata"]["basic"]["abstract"] == "Mine"


@pytest.mark.parametrize("way", [_save, _save_bulk])
@pytest.mark.parametrize("row", [FOUND, IN_CAPITALS, {"abstract": "No title"}])
def test_an_id_that_the_library_does_not_have_is_not_taken(tmp_path, way, row):
    # Arrange
    foreign = "FOREIGN1"
    # Act
    way(tmp_path, {**row, "paper_id": foreign})
    # Assert
    assert (foreign in _ids(tmp_path), len(_ids(tmp_path))) == (False, 1)


def test_papers_without_doi_and_title_stay_apart(tmp_path):
    # Arrange
    rows = [{"abstract": text, "paper_id": text} for text in ("One", "Two")]
    # Act
    for row in rows:
        _save(tmp_path, row)
    # Assert
    assert len(_ids(tmp_path)) == 2


EDITORIAL = {"title": "Editorial", "authors": ["Ann Lee"], "year": 2019, "volume": "3"}
OTHERS = [{"authors": ["Bo Kim"]}, {"year": 2022}, {"volume": "4"}]


@pytest.mark.parametrize("way", [_save, _save_bulk])
@pytest.mark.parametrize("other", OTHERS)
def test_two_papers_of_one_title_are_two_records(tmp_path, way, other):
    # Arrange
    way(tmp_path, EDITORIAL)
    # Act
    way(tmp_path, {**EDITORIAL, **other})
    # Assert
    assert len(_ids(tmp_path)) == 2


def _import_all(root, rows):
    entry = "@article{%s, title = {Editorial}, author = {%s}, year = {%s}}"
    text = "\n".join(entry % row for row in rows)
    return _post(views.library_import, root, "import", {"bibtex": text})


THREE = [("a", "Lee, Ann", 2019), ("b", "Kim, Bo", 2019), ("c", "Lee, Ann", 2022)]


def test_papers_of_one_title_in_one_import_are_all_stored(tmp_path):
    # Arrange
    root = tmp_path
    # Act
    _import_all(root, THREE)
    # Assert
    assert len(_ids(root)) == 3


@pytest.mark.parametrize("again", [THREE, THREE[::-1], THREE[1:2]])
def test_the_same_import_again_makes_no_further_record(tmp_path, again):
    # Arrange
    _import_all(tmp_path, THREE)
    before = _ids(tmp_path)
    # Act
    _import_all(tmp_path, again)
    # Assert
    assert _ids(tmp_path) == before


def test_a_paper_with_only_a_title_is_stored_once(tmp_path):
    # Arrange
    _save(tmp_path, {"title": "Editorial"})
    # Act
    _save(tmp_path, {"title": "Editorial"})
    # Assert
    assert len(_ids(tmp_path)) == 1


@pytest.fixture
def two_papers(tmp_path):
    """The ids of two stored papers with the DOIs 10.5/a and 10.5/b."""
    rows = [{**FOUND, "title": f"Paper {n}", "doi": f"10.5/{n}"} for n in ("a", "b")]
    return [_save(tmp_path, row)["library_id"] for row in rows]


def test_a_doi_of_another_record_is_refused_with_its_id(tmp_path, two_papers):
    # Arrange
    first, second = two_papers
    # Act
    answer = _save(tmp_path, {"doi": "10.5/A", "title": "Paper b", "paper_id": second})
    # Assert
    assert (answer.get("saved"), answer.get("library_id")) == (None, first)


def test_a_doi_of_another_record_is_refused_in_a_bulk_save(tmp_path, two_papers):
    # Arrange
    first, second = two_papers
    # Act
    answer = _save_bulk(tmp_path, {"doi": "10.5/a", "paper_id": second})
    # Assert
    assert [first in row["error"] for row in answer["failed"]] == [True]


@pytest.fixture
def doubled(tmp_path):
    """A library that has two records of one DOI already."""
    for paper_id in ("AAAA0001", "AAAA0002"):
        folder = tmp_path / "MASTER" / paper_id
        folder.mkdir(parents=True)
        held = {"id": {"doi": "10.5/a"}, "basic": {"title": "Sleep", "year": 2020}}
        (folder / "metadata.json").write_text(json.dumps({"metadata": held}))
    return tmp_path


def _asked(view, root, path, **query):
    request = RequestFactory().get(path, query)
    request.scholar_library_root = root
    return view(request)


def test_two_records_of_one_doi_are_both_listed_and_named(doubled):
    # Arrange
    root = doubled
    # Act
    answer = json.loads(_asked(views.library_list, root, "/api/library").content)
    # Assert
    listed = sorted(paper["paper_id"] for paper in answer["papers"])
    assert (listed, answer["duplicates"]) == (["AAAA0001", "AAAA0002"], ["10.5/a"])


def test_a_library_with_two_records_of_one_doi_is_exported(doubled):
    # Arrange
    root = doubled
    # Act
    answer = _asked(views.library_export, root, "/api/library/export", format="bibtex")
    # Assert
    assert answer.status_code == 200


@pytest.mark.parametrize("way", [_save, _save_bulk])
def test_either_of_two_records_of_one_doi_can_still_be_changed(doubled, way):
    # Arrange
    row = {"doi": "10.5/a", "paper_id": "AAAA0002", "abstract": "Mine"}
    # Act
    way(doubled, row)
    # Assert
    record = json.loads((doubled / "MASTER" / "AAAA0002" / "metadata.json").read_text())
    assert record["metadata"]["basic"].get("abstract") == "Mine"


# EOF
