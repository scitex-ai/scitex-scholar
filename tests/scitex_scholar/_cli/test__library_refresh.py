"""``library refresh`` leaves a file it cannot read, and does the others."""

import json
import os
import subprocess
import sys

import pytest
from click.testing import CliRunner

from scitex_scholar._cli.library import library


@pytest.fixture
def library_root(tmp_path):
    """Two projects with a paper each; the notes on "broken" cannot be read."""
    for number, project in enumerate(["broken", "whole"]):
        record = tmp_path / "MASTER" / f"ABCD123{number}" / "metadata.json"
        record.parent.mkdir(parents=True)
        record.write_text(json.dumps({"container": {"projects": [project]}}))
        (tmp_path / project / "info").mkdir(parents=True)
        link = tmp_path / project / "Smith-2020"
        link.symlink_to(f"../MASTER/{record.parent.name}")
    (tmp_path / "broken" / "info" / "project_metadata.json").write_text("{ half")
    return tmp_path


def _refresh(root):
    return CliRunner().invoke(
        library, ["refresh", "--library-root", str(root)], catch_exceptions=False
    )


def test_unreadable_notes_on_a_project_are_not_written_over(library_root):
    # Arrange
    notes = library_root / "broken" / "info" / "project_metadata.json"
    # Act
    _refresh(library_root)
    # Assert
    assert notes.read_text() == "{ half"


def test_the_file_that_was_left_is_named_and_the_others_are_done(library_root):
    # Arrange
    other = library_root / "whole" / "info" / "project_metadata.json"
    # Act
    said = _refresh(library_root).output
    # Assert
    assert ("broken/info/project_metadata.json" in said, other.exists()) == (True, True)


def test_an_unreadable_record_of_a_paper_does_not_stop_the_refresh(library_root):
    # Arrange
    record = library_root / "MASTER" / "ABCD1239" / "metadata.json"
    record.parent.mkdir()
    record.write_text("{ half")
    # Act
    result = _refresh(library_root)
    # Assert
    assert (result.exit_code, "ABCD1239" in result.output) == (0, True)


LINKED = [
    ".scitex",
    ".scitex/scholar",
    ".scitex/scholar/library",
    ".scitex/scholar/library/MASTER",
    ".scitex/scholar/library/MASTER/ABCD1234",
    ".scitex/scholar/library/demo",
]


@pytest.fixture(params=LINKED)
def linked_home(tmp_path, request):
    """A home whose library has one paper in "demo"; one folder is on another disk."""
    home = tmp_path / "home"
    library_dir = home / ".scitex" / "scholar" / "library"
    record = library_dir / "MASTER" / "ABCD1234" / "metadata.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"container": {"projects": ["demo"]}}))
    (library_dir / "demo").mkdir()
    (library_dir / "demo" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    here, there = home / request.param, tmp_path / "other-disk"
    here.rename(there)
    here.symlink_to(there)
    return home, record


def _refresh_at_home(home, *arguments):
    """``scitex-scholar library refresh`` as this person types it."""
    kept = {k: v for k, v in os.environ.items() if not k.startswith("SCITEX_")}
    return subprocess.run(
        [sys.executable, "-m", "scitex_scholar", "library", "refresh", *arguments],
        env={**kept, "HOME": str(home)},
        cwd=home,
        capture_output=True,
        text=True,
    )


def test_a_refresh_keeps_the_projects_when_a_folder_is_a_link(linked_home):
    # Arrange
    home, record = linked_home
    # Act
    ended = _refresh_at_home(home)
    # Assert
    projects = json.loads(record.read_text())["container"]["projects"]
    assert (ended.returncode, projects) == (0, ["demo"])


def test_one_refresh_fills_a_list_that_was_emptied(linked_home):
    # Arrange
    home, record = linked_home
    record.write_text(json.dumps({"container": {"projects": []}}))
    # Act
    _refresh_at_home(home)
    # Assert
    assert json.loads(record.read_text())["container"]["projects"] == ["demo"]


def test_after_a_refresh_the_links_of_a_moved_project_lead_to_the_papers(linked_home):
    # Arrange
    home, _record = linked_home
    project = home / ".scitex" / "scholar" / "library" / "demo"
    # Act
    _refresh_at_home(home)
    # Assert
    links = [path for path in project.iterdir() if path.is_symlink()]
    assert [(path / "metadata.json").is_file() for path in links] == [True]


def _tree(folder):
    """Every name below a folder, with the text of links and files."""
    return {
        str(path.relative_to(folder)): os.readlink(path)
        if path.is_symlink()
        else path.is_file() and path.read_text()
        for path in folder.rglob("*")
    }


@pytest.fixture
def other_library(tmp_path_factory):
    """The home of a person with a library of their own; refresh gets another."""
    home = tmp_path_factory.mktemp("home")
    paper = home / ".scitex" / "scholar" / "library" / "MASTER" / "WXYZ9876"
    paper.mkdir(parents=True)
    (paper / "metadata.json").write_text(json.dumps({"container": {"projects": ["p"]}}))
    return paper.parent.parent


def test_a_refresh_of_another_library_leaves_the_default_one(library_root, other_library):
    # Arrange
    before = _tree(other_library)
    # Act
    _refresh_at_home(other_library.parents[2], "--library-root", str(library_root))
    # Assert
    assert _tree(other_library) == before


def test_a_refresh_of_another_library_renews_the_links_in_it(library_root, other_library):
    # Arrange
    project = library_root / "whole"
    # Act
    _refresh_at_home(other_library.parents[2], "--library-root", str(library_root))
    # Assert
    links = [os.readlink(p) for p in project.iterdir() if p.is_symlink()]
    names = [p.name for p in project.iterdir() if p.is_symlink()]
    assert (links, names == ["Smith-2020"]) == (["../MASTER/ABCD1231"], False)
