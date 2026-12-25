"""A user's library is read and written inside that library.

Real folders and links in a temp directory, real requests; no mocks.
"""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

pytest.importorskip("django")

from django.test import RequestFactory, override_settings

from scitex_scholar._django import views
from scitex_scholar.storage._project_reconcile import files_of_papers

PAPER = {
    "metadata": {
        "id": {"doi": "10.1000/other"},
        "basic": {"title": "Another user's paper"},
        "access": {"oa_url": "https://example.org/paper.pdf"},
    }
}


@pytest.fixture
def library(tmp_path):
    root = tmp_path.resolve() / "library"
    root.mkdir()
    with override_settings(SCITEX_APP_MODE="hub"):
        yield root


@pytest.fixture
def other(tmp_path):
    """Another user's library with one paper and one saved search."""
    root = tmp_path.resolve() / "other"
    (root / "MASTER" / "PAPER1").mkdir(parents=True)
    (root / "MASTER" / "PAPER1" / "metadata.json").write_text(json.dumps(PAPER))
    (root / "SAVED").mkdir()
    (root / "SAVED" / "saved_searches.json").write_text(json.dumps([{"id": "s"}]))
    return root


def snapshot(root):
    """Every file and link under ``root`` with its content."""
    return {
        str(p.relative_to(root)): os.readlink(p) if p.is_symlink() else p.read_bytes()
        for p in root.rglob("*")
        if p.is_symlink() or p.is_file()
    }


def ask(view, library, body=None, path="/", **query):
    factory = RequestFactory()
    if body is None:
        request = factory.get(path, query)
    else:
        request = factory.post("/", json.dumps(body), content_type="application/json")
    request.scholar_library_root = str(library)
    request.user = SimpleNamespace(
        is_authenticated=True, is_anonymous=False, username="reader"
    )
    return view(request)


SAVE = {"title": "A new paper", "doi": "10.1000/new", "paper_id": "PAPER1"}
WRITES = [
    (views.library_save, SAVE),
    (views.library_save_bulk, {"papers": [SAVE]}),
    (views.library_annotate, {"library_id": "PAPER1", "notes": "mine"}),
    (views.library_remove, {"library_id": "PAPER1"}),
]
IDS = ["save", "save-bulk", "annotate", "remove"]


@pytest.mark.parametrize("view, body", WRITES, ids=IDS)
def test_a_linked_store_is_not_changed(library, other, view, body):
    # Arrange
    (library / "MASTER").symlink_to(other / "MASTER")
    before = snapshot(other)
    # Act
    ask(view, library, body)
    # Assert
    assert snapshot(other) == before


@pytest.mark.parametrize("view, body", WRITES, ids=IDS)
def test_a_linked_paper_is_not_changed(library, other, view, body):
    # Arrange
    (library / "MASTER").mkdir()
    (library / "MASTER" / "PAPER1").symlink_to(other / "MASTER" / "PAPER1")
    before = snapshot(other)
    # Act
    ask(view, library, body)
    # Assert
    assert snapshot(other) == before


def test_a_linked_store_lists_nothing(library, other):
    # Arrange
    (library / "MASTER").symlink_to(other / "MASTER")
    # Act
    listed = json.loads(ask(views.library_list, library).content)
    # Assert
    assert listed["papers"] == []


@pytest.mark.parametrize(
    "view, path",
    [
        (views.library_citation, "/api/library/citation"),
        (views.library_pdf, "/api/library/pdf"),
    ],
    ids=["citation", "pdf"],
)
def test_a_linked_store_answers_not_found(library, other, view, path):
    # Arrange
    (library / "MASTER").symlink_to(other / "MASTER")
    # Act
    response = ask(view, library, path=path, library_id="PAPER1")
    # Assert
    assert response.status_code == 404


def test_linked_saved_searches_are_not_listed(library, other):
    # Arrange
    (library / "SAVED_SEARCHES").symlink_to(other / "SAVED")
    # Act
    listed = json.loads(ask(views.searches_list, library).content)
    # Assert
    assert listed["searches"] == []


@pytest.mark.parametrize(
    "view, body",
    [
        (views.searches_save, {"name": "n", "query": "q"}),
        (views.graphs_save, {"name": "n", "seed_dois": ["10.1/x"]}),
    ],
    ids=["searches", "graphs"],
)
def test_a_linked_folder_takes_no_new_rows(library, other, view, body):
    # Arrange
    for name in ("SAVED_SEARCHES", "SAVED_GRAPHS"):
        (library / name).symlink_to(other / "SAVED")
    before = snapshot(other)
    # Act
    ask(view, library, body)
    # Assert
    assert snapshot(other) == before


def test_a_linked_preferences_file_is_not_changed(library, other):
    # Arrange
    target = other / "SAVED" / "saved_searches.json"
    (library / "source-preferences.json").symlink_to(target)
    before = target.read_bytes()
    # Act
    ask(views.preferences_sources, library, {"sources": {"arxiv": True}})
    # Assert
    assert target.read_bytes() == before


def test_a_saved_paper_is_listed_annotated_and_removed(library):
    # Arrange
    ask(views.library_save, library, SAVE)
    ask(views.library_annotate, library, {"library_id": "PAPER1", "notes": "mine"})
    row = json.loads(ask(views.library_list, library).content)["papers"][0]
    # Act
    ask(views.library_remove, library, {"library_id": "PAPER1"})
    # Assert
    assert (row["annotations"], list((library / "MASTER").iterdir())) == (
        {"notes": "mine"},
        [],
    )


def test_removing_a_paper_leaves_what_a_link_in_it_points_at(library, other):
    # Arrange
    ask(views.library_save, library, SAVE)
    (library / "MASTER" / "PAPER1" / "more").symlink_to(other)
    before = snapshot(other)
    # Act
    response = ask(views.library_remove, library, {"library_id": "PAPER1"})
    # Assert
    assert (response.status_code, snapshot(other)) == (200, before)


def test_a_paper_filed_in_a_project_is_listed_there(library):
    # Arrange
    (library / "my-paper").mkdir()
    ask(views.library_save, library, {**SAVE, "project": "my-paper"})
    # Act
    listed = ask(views.library_list, library, project="my-paper")
    # Assert
    assert json.loads(listed.content)["papers"][0]["projects"] == ["my-paper"]


def test_the_library_of_a_local_person_may_be_on_another_disk(tmp_path, other):
    # Arrange
    root = tmp_path / "library"
    root.mkdir()
    (root / "MASTER").symlink_to(other / "MASTER")
    # Act
    with override_settings(SCITEX_APP_MODE="standalone"):
        listed = json.loads(ask(views.library_list, root).content)
    # Assert
    assert [paper["paper_id"] for paper in listed["papers"]] == ["PAPER1"]


@pytest.fixture
def library_on_two_disks(tmp_path, other):
    """A person's own library: the project here, the papers on another disk."""
    root = tmp_path / "library"
    (root / "demo").mkdir(parents=True)
    (root / "MASTER").symlink_to(other / "MASTER")
    (root / "demo" / "PAPER1").symlink_to("../MASTER/PAPER1")
    with override_settings(SCITEX_APP_MODE="standalone"):
        yield root


def test_the_list_names_the_project_of_a_paper_on_another_disk(library_on_two_disks):
    # Arrange
    root = library_on_two_disks
    # Act
    listed = json.loads(ask(views.library_list, root, project="demo").content)
    # Assert
    assert [paper["projects"] for paper in listed["papers"]] == [["demo"]]


def test_removing_a_paper_on_another_disk_removes_its_link(library_on_two_disks):
    # Arrange
    root = library_on_two_disks
    # Act
    ask(views.library_remove, root, {"library_id": "PAPER1"})
    # Assert
    assert list((root / "demo").iterdir()) == []


def test_a_project_folder_that_is_a_link_is_not_read_in_a_host(library, other):
    # Arrange: it leads into the library of another user
    paper = library / "MASTER" / "PAPER1" / "metadata.json"
    paper.parent.mkdir(parents=True)
    paper.write_text(json.dumps(PAPER))
    (other / "theirs").mkdir()
    (other / "theirs" / "Smith-2020").symlink_to("../MASTER/PAPER1")
    (library / "theirs").symlink_to(other / "theirs")
    request = RequestFactory().get("/api/library")
    request.scholar_library_root = library
    # Act
    papers = json.loads(views.library_list(request).content)["papers"]
    # Assert
    assert [paper["projects"] for paper in papers] == [[]]


@pytest.mark.parametrize("linked", ["paper", "file"])
def test_the_files_of_another_user_are_not_found_in_a_host(library, other, linked):
    # Arrange
    paper = library / "MASTER" / "PAPER1"
    theirs = other / "MASTER" / "PAPER1"
    if_file = linked == "file"
    (paper if if_file else paper.parent).mkdir(parents=True)
    name = "metadata.json" if if_file else ""
    (paper / name).symlink_to(theirs / name)
    # Act
    found = files_of_papers(library, "metadata.json")
    # Assert
    assert found == []


# EOF
