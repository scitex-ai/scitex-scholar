"""Shared inert names for the primary library; importing needs no storage stack."""

from __future__ import annotations

import os
from pathlib import Path

RESERVED_LIBRARY_DIRS = frozenset({"MASTER", "MASTER_quarantine", "downloads"})


def family_name(author: str) -> str:
    """The word that names an author in a link: "Smith, Ann" and "Ann Smith"."""
    author = str(author)
    words = (author.split(",")[0] if "," in author else author).split()
    return words[-1] if words else "Unknown"


def link_name(folder: Path, name: str, paper_id: str) -> str:
    """The name of the link to a paper in a project: ``name`` if it is free.

    Two papers may agree in author, year and journal. The link of the first one
    keeps the name; the name of the second one also carries its id.
    """
    path = Path(folder) / name
    if path.is_symlink():
        taken = Path(os.readlink(path)).name != paper_id
    else:
        taken = path.exists()
    return f"{name}_{paper_id}" if taken else name
