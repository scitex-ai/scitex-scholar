#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_shared.py

"""Helpers shared by the ``library`` command group and its split-out modules.

Lives in its own module so ``library.py`` and ``_library_db.py`` can both use
``_default_library_root()`` without importing each other. See
``GITIGNORED/REFACTORING.md`` for the full split plan.
"""

from __future__ import annotations

from pathlib import Path

import click

from scitex_scholar.cli._project_tree import _home_library, papers_elsewhere

__all__ = ["default_library_root"]


def default_library_root() -> Path:
    """The library every ``library`` subcommand falls back to.

    ``SCITEX_DIR`` moves it, as it does for all other parts of Scholar. If there
    are no papers in it, but in the one in the home folder, a line says so.
    """
    elsewhere = papers_elsewhere()
    if elsewhere:
        library, other, papers = elsewhere
        click.echo(
            f"SCITEX_DIR names the library {library}, which has no papers; "
            f"{other} has {papers}.",
            err=True,
        )
    return _home_library()


# EOF
