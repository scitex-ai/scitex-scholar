"""The library that a command takes when none is named."""

import json
import os
import subprocess
import sys

import pytest

_PLACES = """
import json
from scitex_scholar._cli._library_shared import default_library_root
from scitex_scholar._django import views
from scitex_scholar.config import ScholarConfig
saves = ScholarConfig().path_manager.dirs["library_dir"].resolve()
print(json.dumps([str(p) for p in (default_library_root(), views._library_root(), saves)]))
"""


def _started(home, *arguments, **settings):
    kept = {k: v for k, v in os.environ.items() if not k.startswith("SCITEX_")}
    return subprocess.run(
        [sys.executable, *arguments],
        env={**kept, "HOME": str(home), **settings},
        cwd=home,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("settings", [{}, {"SCITEX_DIR": "data"}, {"SCITEX_DIR": ""}])
def test_commands_and_web_page_take_the_library_that_papers_are_saved_in(
    tmp_path, settings
):
    # Arrange
    pytest.importorskip("django")
    named = {name: value and str(tmp_path / value) for name, value in settings.items()}
    # Act
    ended = _started(tmp_path, "-c", _PLACES, **named)
    # Assert
    home = tmp_path / (settings.get("SCITEX_DIR") or ".scitex")
    library = str(home / "scholar" / "library")
    assert json.loads(ended.stdout.splitlines()[-1]) == [library] * 3, ended.stderr


def test_the_list_shows_the_papers_below_scitex_dir(tmp_path):
    # Arrange
    paper = tmp_path / "data" / "scholar" / "library" / "MASTER" / "ABCD1234"
    paper.mkdir(parents=True)
    held = {"basic": {"title": "Sleep in mice"}, "id": {"doi": "10.5/a"}}
    record = {"metadata": held, "container": {"projects": ["demo"]}}
    (paper / "metadata.json").write_text(json.dumps(record))
    command = ["-m", "scitex_scholar", "library", "list", "demo"]
    # Act
    ended = _started(tmp_path, *command, SCITEX_DIR=str(tmp_path / "data"))
    # Assert
    assert "Sleep in mice" in ended.stdout, ended.stderr


def _paper_in(library):
    paper = library / "MASTER" / "ABCD1234"
    paper.mkdir(parents=True)
    held = {"metadata": {"basic": {"title": "Sleep"}}}
    (paper / "metadata.json").write_text(json.dumps(held))


@pytest.fixture
def both(tmp_path):
    """The library in the home folder, with a paper, and one in SCITEX_DIR."""
    home = tmp_path / ".scitex" / "scholar" / "library"
    _paper_in(home)
    return home, tmp_path / "data" / "scholar" / "library"


def _said(home, **settings):
    command = ["-m", "scitex_scholar", "library", "list", "demo"]
    return _started(home, *command, **settings).stderr


@pytest.mark.parametrize("there", [True, False], ids=["empty", "not there"])
def test_an_empty_library_in_scitex_dir_is_told_with_the_other(tmp_path, both, there):
    # Arrange
    home, named = both
    (named if there else tmp_path).mkdir(parents=True, exist_ok=True)
    # Act
    said = _said(tmp_path, SCITEX_DIR=str(tmp_path / "data"))
    # Assert
    lines = [line for line in said.splitlines() if "SCITEX_DIR" in line]
    assert [(str(named) in line, str(home) in line) for line in lines] == [(True, True)]


def test_nothing_is_said_when_the_library_in_scitex_dir_has_papers(tmp_path, both):
    # Arrange
    _paper_in(both[1])
    # Act
    said = _said(tmp_path, SCITEX_DIR=str(tmp_path / "data"))
    # Assert
    assert "SCITEX_DIR" not in said


_PAGE = """
import json, sys
from django.conf import settings
settings.configure(SCITEX_APP_MODE=sys.argv[1], SECRET_KEY="x", DEFAULT_CHARSET="utf-8",
                   INSTALLED_APPS=["scitex_scholar._django.apps.ScholarEditorConfig"])
import django; django.setup()
from django.test import RequestFactory
from scitex_scholar._django import views
request = RequestFactory().get("/api/library")
print(views.library_list(request).content.decode())
"""


@pytest.mark.parametrize("mode,told", [("standalone", True), ("hub", False)])
def test_the_page_names_both_folders_to_the_person_only(tmp_path, both, mode, told):
    # Arrange
    pytest.importorskip("django")
    home, named = both
    # Act
    data = str(tmp_path / "data")
    ended = _started(tmp_path, "-c", _PAGE, mode, SCITEX_DIR=data)
    # Assert
    answer = json.loads(ended.stdout.splitlines()[-1])
    both_named = {"library": str(named), "other": str(home), "count": "1"}
    assert answer.get("elsewhere") == (both_named if told else None), ended.stderr


# EOF
