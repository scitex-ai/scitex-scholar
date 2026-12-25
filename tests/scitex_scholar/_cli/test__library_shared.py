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


@pytest.mark.parametrize("settings", [{}, {"SCITEX_DIR": "data"}])
def test_commands_and_web_page_take_the_library_that_papers_are_saved_in(
    tmp_path, settings
):
    # Arrange
    pytest.importorskip("django")
    named = {name: str(tmp_path / value) for name, value in settings.items()}
    # Act
    ended = _started(tmp_path, "-c", _PLACES, **named)
    # Assert
    home = tmp_path / settings.get("SCITEX_DIR", ".scitex")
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


# EOF
