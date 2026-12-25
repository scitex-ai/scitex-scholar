"""Pytest fixtures and rootdir marker for this package.

An empty conftest.py at tests/ is the canonical SciTeX
convention (audit-project PS208) — it pins the pytest
rootdir and gives downstream fixtures a home.

Subprocess coverage is configured in pyproject.toml via coverage.py's subprocess patch; test collection must not install .pth files or overwrite caller-owned coverage environment variables.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# NO TEST REACHES THE LIBRARY OF THE PERSON WHO RUNS THE SUITE.
#
# The home of all tests, and of the programs they start, is a folder that goes
# with the run. Set here, before anything is imported, because some modules
# compute a place below the home when they are imported.
# ---------------------------------------------------------------------------
def _home_of_the_account() -> Path:
    """The real home, also when HOME was changed for this run."""
    try:
        import pwd
    except ImportError:  # Windows
        return Path.home()
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


REAL_HOME = _home_of_the_account()
_REAL_LIBRARY = REAL_HOME / ".scitex" / "scholar" / "library"
_throwaway = tempfile.TemporaryDirectory(prefix="scholar-tests-home-")
os.environ.setdefault(
    "PLAYWRIGHT_BROWSERS_PATH", str(REAL_HOME / ".cache" / "ms-playwright")
)
for _name in ("HOME", "USERPROFILE"):
    os.environ[_name] = _throwaway.name
for _name in ("SCITEX_DIR", "SCITEX_SCHOLAR_LIBRARY_ROOT"):
    os.environ.pop(_name, None)


def _names_in(library: Path) -> set:
    """The projects and papers of a library, and what is named in them."""
    if not library.is_dir():
        return set()
    folders = [entry for entry in library.iterdir() if entry.is_dir()]
    inside = [entry for folder in folders for entry in folder.iterdir()]
    return {str(entry.relative_to(library)) for entry in [*folders, *inside]}


_names_before = _names_in(_REAL_LIBRARY)


def pytest_sessionfinish(session, exitstatus) -> None:
    """Fail the run when a name came or went in the real library meanwhile."""
    changed = sorted(_names_before ^ _names_in(_REAL_LIBRARY))
    if changed:
        session.exitstatus = 1
        print(
            f"\nThe library in {_REAL_LIBRARY} changed during the tests: "
            f"{len(changed)} name(s), such as {', '.join(changed[:5])}. Look whether "
            "a test wrote there, or a person used it meanwhile."
        )


# ---------------------------------------------------------------------------
# THE PACKAGE UNDER TEST MUST BE THIS CHECKOUT. Fail the SESSION otherwise.
#
# `scitex_scholar` lives under src/, and pytest only prepends the ROOTDIR --
# which holds no importable package. So without `pythonpath = ["src"]`
# (pyproject, [tool.pytest.ini_options]) a bare `pytest` fell through to
# whatever the ambient interpreter had. In this agent container that is a REAL,
# non-editable wheel in /opt/venv-sac/lib/python3.12/site-packages.
#
# MEASURED 2026-08-23, from inside a worktree, relative paths, the careful way:
#     imported  /opt/venv-sac/.../scitex_scholar/__init__.py   1.7.1, 6 routes
#     the tree  .worktrees/<branch>/src/scitex_scholar/...     1.9.0, 7 routes
# I reported "53 passed" as verification of the 1.9.0 release on a run of this
# shape and cannot now establish which tree it imported. The release stands on
# CI; my local number was worth nothing and I did not know it.
#
# THE DIRECTION THAT LOOKS FINE IS THE DANGEROUS ONE. Mine went RED only
# because the installed wheel was OLDER. Had it been equal or newer, the suite
# would have gone GREEN against code the branch does not contain -- and a
# change that merely EDITS existing files leaves no tell at all. (sac hit
# exactly that: a worker got 50/50 PASSED on a package without their PR, caught
# only because their branch ADDED a file and collection raised ImportError.)
#
# CI IS STRUCTURALLY BLIND TO THIS and always was: it installs the branch into
# a fresh environment, so it always resolves the right code. The one gate that
# would catch it cannot. So the guard runs where the bug lives -- the developer
# box -- not in CI.
#
# It compares the MODULE PATH, never __version__. A version string is a fossil:
# the editable install in this repo's own .venv reports 1.5.1 while importing
# 1.9.0 source, and a stale .dist-info reports a number matching nothing on
# disk. Paths cannot lie about where the code came from.
#
# Adopted from scitex-agent-container's pyproject/conftest pair rather than
# reinvented; they hit this first and their reasoning is in their tree.
# ---------------------------------------------------------------------------
def pytest_sessionstart(session) -> None:
    """Abort the run if `import scitex_scholar` is not this checkout."""
    import scitex_scholar

    expected_src = (_PROJECT_ROOT / "src").resolve()
    imported = Path(getattr(scitex_scholar, "__file__", "") or "").resolve()

    if expected_src in imported.parents:
        return

    raise RuntimeError(
        "\n=================== WRONG PACKAGE UNDER TEST ===================\n"
        "`import scitex_scholar` did not resolve to this checkout, so this\n"
        "run would test code you did not write.\n"
        f"\n  imported from : {imported}\n"
        f"  expected under: {expected_src}\n"
        '\nFix: `pythonpath = ["src"]` under [tool.pytest.ini_options].\n'
        "Ad hoc: PYTHONPATH=$PWD/src pytest ...\n"
        "===============================================================\n"
    )


# EOF
