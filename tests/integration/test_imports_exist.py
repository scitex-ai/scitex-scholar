"""Every module this package imports exists, also those imported inside ``try``.

``from scitex.notify import alert_async`` stood in a ``try`` long after the
module was gone. The error was caught, and a notice the user had asked for was
never sent. The generated gate in ``test_cross_package_imports.py`` lists such an
import and skips it when the package is not installed, so it did not notice.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
CHECKER = HERE.with_name("imports_that_fail.py")

#: Packages used when present and declared nowhere, with the reason.
NOT_DECLARED = {
    "anthropic": "the paid classifier; without it an error names the install command",
    "connectedpapers": "import and export; without it an error names the command",
    "crossref_local": "a local database; without it the public sources are asked",
    "mendeley": "import and export; the author's own account is needed",
    "openalex_local": "a local database; without it the public sources are asked",
    "pypdf": "the DOI on the first page of a PDF; without it the check is left out",
    "pyvis": "one of two ways to draw the citation graph",
    "pyzotero": "import and export; the author's own account is needed",
    "scitex": "the umbrella, for the examples and a template",
}

#: Imports that are dead and still in the source, with the reason.
KNOWN_DEAD: dict[str, str] = {}

#: Modules of one major version of a dependency; the source asks which it has.
ONE_VERSION = {
    "bibtexparser.bparser:BibTexParser": "bibtexparser 1; version 2 is read otherwise",
}


def _failing(package_dir, home):
    """What ``imports_that_fail.py`` finds, in a process without user settings."""
    result = subprocess.run(
        [sys.executable, str(CHECKER), str(package_dir)],
        cwd=home,
        env={
            "PATH": os.environ["PATH"],
            "HOME": str(home),
            "TMPDIR": str(home),
            "SCITEX_DIR": str(home / ".scitex"),
            "MPLBACKEND": "Agg",
            "SCITEX_CLEW_CAPTURE": "0",
        },
        capture_output=True,
        text=True,
        timeout=600,
        check=True,
    )
    return json.loads(result.stdout)


def _declared():
    """Top-level names of the declared dependencies, all extras included."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    names = re.findall(r'^\s*(?:\w+ = \[)?"([A-Za-z0-9_.-]+)', text, re.MULTILINE)
    return {name.lower().replace("-", "_") for name in names}


def _is_absent(top):
    return importlib.util.find_spec(top) is None


@pytest.fixture(scope="module")
def failing(tmp_path_factory):
    return _failing(ROOT / "src" / "scitex_scholar", tmp_path_factory.mktemp("home"))


def test_every_imported_module_exists(failing):
    # Arrange: a declared or listed package that is not installed here says nothing
    excused = _declared() | set(NOT_DECLARED)
    # Act
    dead = {
        name: found["where"]
        for name, found in failing.items()
        if name not in KNOWN_DEAD
        and name not in ONE_VERSION
        and not (
            found["missing"].split(".")[0] in excused
            and _is_absent(found["missing"].split(".")[0])
        )
    }
    # Assert
    assert dead == {}


def test_the_list_of_dead_imports_is_current(failing):
    # Arrange
    checkable = {
        name for name in KNOWN_DEAD if not _is_absent(name.split(":")[0].split(".")[0])
    }
    # Act
    to_drop = sorted(checkable - set(failing))
    # Assert
    assert to_drop == []


def test_a_dead_import_inside_try_is_found(tmp_path):
    # Arrange
    package = tmp_path / "sample"
    package.mkdir()
    (package / "__init__.py").write_text(
        "try:\n    from json.gone import dumps\nexcept ImportError:\n    pass\n"
    )
    # Act
    failing = _failing(package, tmp_path)
    # Assert
    assert list(failing) == ["json.gone:dumps"]


def test_a_dead_name_of_a_living_module_is_found(tmp_path):
    # Arrange
    package = tmp_path / "sample"
    package.mkdir()
    (package / "__init__.py").write_text(
        "def later():\n    from json import gone\n    return gone\n"
    )
    # Act
    failing = _failing(package, tmp_path)
    # Assert
    assert list(failing) == ["json:gone"]
