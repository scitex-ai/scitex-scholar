"""``library refresh`` rewrites the project list in the records of the papers."""

import json
import signal
import subprocess
import sys

import pytest

from scitex_scholar.storage._project_reconcile import (
    build_project_membership,
    files_of_papers,
    reconcile_projects,
)

_RECONCILE_UNTIL_KILLED = """
import resource, signal, sys
from scitex_scholar.storage._project_reconcile import reconcile_projects

# The system ends the program when a file it writes grows beyond the limit
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
resource.setrlimit(resource.RLIMIT_FSIZE, (5_000, 5_000))
reconcile_projects(sys.argv[1])
"""


def test_a_refresh_that_is_killed_leaves_the_record_as_it_was(tmp_path):
    # Arrange
    record = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    record.parent.mkdir(parents=True)
    stored = {"metadata": {"basic": {"abstract": "z" * 20_000}}, "container": {}}
    record.write_text(json.dumps(stored))
    (tmp_path / "p1").mkdir()
    (tmp_path / "p1" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    command = [sys.executable, "-c", _RECONCILE_UNTIL_KILLED, str(tmp_path)]
    # Act
    ended = subprocess.run(command, capture_output=True).returncode
    # Assert
    assert (ended, json.loads(record.read_text())) == (-signal.SIGXFSZ, stored)


@pytest.fixture(params=["library", "library/MASTER", "library/MASTER/ABCD1234"])
def linked_library(tmp_path, request):
    """A library with one paper in "demo"; one of its folders is on another disk."""
    root = tmp_path / "library"
    record = root / "MASTER" / "ABCD1234" / "metadata.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"container": {"projects": ["demo"]}}))
    (root / "demo").mkdir()
    (root / "demo" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    here, there = tmp_path / request.param, tmp_path / "other-disk"
    here.rename(there)
    here.symlink_to(there)
    return root


def test_a_linked_folder_does_not_hide_the_project_of_a_paper(linked_library):
    # Arrange
    expected = {"ABCD1234": {"demo"}}
    # Act
    membership, _broken = build_project_membership(linked_library)
    # Assert
    assert membership == expected


def test_a_paper_with_two_names_in_the_store_keeps_its_project(tmp_path):
    # Arrange
    record = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"container": {"projects": ["demo"]}}))
    (tmp_path / "MASTER" / "WXYZ9876").symlink_to("ABCD1234")
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    # Act
    reconcile_projects(tmp_path)
    # Assert
    assert json.loads(record.read_text())["container"]["projects"] == ["demo"]


@pytest.mark.parametrize("project", ["demo", None])
@pytest.mark.parametrize("second", ["AAAA0000", "WXYZ9876"])
@pytest.mark.parametrize("filed", ["first", "second"])
def test_a_paper_with_two_names_counts_once_by_its_folder(
    tmp_path, project, second, filed
):
    # Arrange: the project links to one of the two names
    record = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    record.parent.mkdir(parents=True)
    record.write_text("{}")
    (tmp_path / "MASTER" / second).symlink_to("ABCD1234")
    (tmp_path / "demo").mkdir()
    name = {"first": "ABCD1234", "second": second}[filed]
    (tmp_path / "demo" / "Smith-2020").symlink_to(f"../MASTER/{name}")
    # Act
    found = files_of_papers(tmp_path, "metadata.json", project)
    # Assert
    assert found == [record]


def test_the_files_of_a_project_are_those_of_the_papers_that_refresh_finds(tmp_path):
    # Arrange
    for paper in ("ABCD1234", "WXYZ9876"):
        (tmp_path / "MASTER" / paper).mkdir(parents=True)
        (tmp_path / "MASTER" / paper / "metadata.json").write_text("{}")
    (tmp_path / "demo" / "not-a-link").mkdir(parents=True)
    (tmp_path / "demo" / "not-a-link" / "metadata.json").write_text("{}")
    (tmp_path / "demo" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    membership, _broken = build_project_membership(tmp_path)
    # Act
    found = files_of_papers(tmp_path, "metadata.json", "demo")
    # Assert
    assert {file.parent.name for file in found} == set(membership) == {"ABCD1234"}
