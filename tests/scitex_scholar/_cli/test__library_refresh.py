"""``library refresh`` leaves a file it cannot read, and does the others."""

import json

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
