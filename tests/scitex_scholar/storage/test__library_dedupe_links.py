"""No project loses a paper because ``dedupe`` set a second record of it aside."""

from __future__ import annotations

import json
import os

import pytest

from scitex_scholar.storage._library_dedupe import apply_plan, format_plan, plan_dedupe


def _paper(root, paper_id, doi="10.1/same", place="MASTER", abstract="", **files):
    folder = root / place / paper_id
    folder.mkdir(parents=True)
    record = {"metadata": {"id": {"doi": doi}, "basic": {"title": "Sleep", "abstract": abstract}}}
    (folder / "metadata.json").write_text(json.dumps(record))
    for name, text in files.items():
        (folder / name.replace("__", ".")).write_text(text)
    return folder


def _link(root, project, name, target):
    (root / project).mkdir(exist_ok=True)
    (root / project / name).symlink_to(target)


def _links(root, *projects):
    return {
        f"{project}/{path.name}": os.readlink(path)
        for project in projects
        for path in (root / project).iterdir()
        if path.is_symlink()
    }


@pytest.fixture
def library(tmp_path):
    """KEPT is the richer record; OLD is linked from two projects, one also has KEPT."""
    _paper(tmp_path, "KEPT", abstract="We slept.", paper__pdf="the paper")
    _paper(tmp_path, "OLD", annotations__json="read this", notes__pdf="the paper")
    _paper(tmp_path, "OTHER", doi="10.1/other")
    _link(tmp_path, "thesis", "Smith-2020", "../MASTER/OLD")
    _link(tmp_path, "review", "Smith-2020", "../MASTER/OLD")
    _link(tmp_path, "review", "Smith-2020-PDF", "../MASTER/KEPT")
    return tmp_path


def _dedupe(root, **options):
    plan = plan_dedupe(root)
    apply_plan(root, plan, **options)
    return format_plan(plan)


@pytest.mark.parametrize("hard_delete", [False, True])
def test_every_project_has_the_kept_paper_once(library, hard_delete):
    # Arrange
    projects = ("thesis", "review")
    # Act
    _dedupe(library, hard_delete=hard_delete)
    # Assert
    assert _links(library, *projects) == {
        "thesis/Smith-2020": "../MASTER/KEPT",
        "review/Smith-2020-PDF": "../MASTER/KEPT",
    }


def test_two_links_to_two_duplicates_become_one(library):
    # Arrange
    _paper(library, "OLDER")
    _link(library, "thesis", "Smith-2020-b", "../MASTER/OLDER")
    # Act
    _dedupe(library)
    # Assert
    assert list(_links(library, "thesis").values()) == ["../MASTER/KEPT"]


def test_the_record_of_the_kept_paper_names_its_projects(library):
    # Arrange
    record = library / "MASTER" / "KEPT" / "metadata.json"
    # Act
    _dedupe(library)
    # Assert
    assert json.loads(record.read_text())["container"]["projects"] == ["review", "thesis"]


def test_a_link_that_an_earlier_run_left_dead_is_repaired(library):
    # Arrange
    _paper(library, "GONE", place="MASTER_quarantine", doi="https://doi.org/10.1/OTHER")
    _link(library, "thesis", "Doe-2019", library / "MASTER" / "GONE")
    # Act
    _dedupe(library)
    # Assert
    assert (library / "thesis" / "Doe-2019").resolve().name == "OTHER"


@pytest.mark.parametrize(
    "target",
    ["../MASTER/OTHER", "../elsewhere/OLD", "../MASTER/OLD/notes.pdf", "../MASTER/LOST"],
)
def test_no_other_link_is_touched(library, target):
    # Arrange
    _link(library, "thesis", "mine", target)
    # Act
    _dedupe(library)
    # Assert
    assert _links(library, "thesis")["thesis/mine"] == target


def test_a_folder_with_the_name_of_the_paper_stays(library):
    # Arrange
    (library / "thesis" / "OLD").mkdir()
    (library / "thesis" / "OLD" / "draft.txt").write_text("mine")
    # Act
    _dedupe(library)
    # Assert
    assert (library / "thesis" / "OLD" / "draft.txt").read_text() == "mine"


def test_a_link_that_changed_since_the_plan_stays(library):
    # Arrange
    plan = plan_dedupe(library)
    (library / "thesis" / "Smith-2020").unlink()
    (library / "thesis" / "Smith-2020").symlink_to("../MASTER/OTHER")
    # Act
    apply_plan(library, plan)
    # Assert
    assert _links(library, "thesis") == {"thesis/Smith-2020": "../MASTER/OTHER"}


def test_the_dry_run_names_the_links_and_changes_none(library):
    # Arrange
    before = _links(library, "thesis", "review")
    # Act
    text = format_plan(plan_dedupe(library))
    # Assert
    assert (
        "thesis/Smith-2020: OLD -> KEPT" in text,
        "review/Smith-2020: removed, the project has KEPT already" in text,
        _links(library, "thesis", "review") == before,
    ) == (True, True, True)


def test_notes_that_only_the_other_record_has_are_named_with_their_place(library):
    # Arrange
    place = library / "MASTER_quarantine" / "OLD"
    # Act
    text = _dedupe(library)
    # Assert
    assert (
        f"copy what you need from {place}:\n      annotations.json" in text,
        "notes.pdf" in text,  # the kept record has the same PDF
    ) == (True, False)


def test_a_dead_link_without_a_kept_paper_is_named(library):
    # Arrange
    _paper(library, "ALONE", place="MASTER_quarantine", doi="10.1/alone")
    _link(library, "thesis", "Roe-2018", "../MASTER/ALONE")
    # Act
    text = format_plan(plan_dedupe(library))
    # Assert
    assert "thesis/Roe-2018 (move MASTER_quarantine/ALONE back to MASTER" in text
