"""Shared inert names for the primary library; importing needs no storage stack."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path
from typing import List, Set

RESERVED_LIBRARY_DIRS = frozenset({"MASTER", "MASTER_quarantine", "downloads"})


def family_name(author: str) -> str:
    """The word that names an author in a link: "Smith, Ann" and "Ann Smith"."""
    author = str(author)
    words = (author.split(",")[0] if "," in author else author).split()
    return words[-1] if words else "Unknown"


def leads_to(link: Path, paper_id: str) -> bool:
    """Whether a link in a project is one to this paper.

    The folder of a paper may itself be a link, and may have another name there:
    so the name in the link counts, and also the folder at the end of all links.
    """
    if not link.is_symlink():
        return False
    return paper_id in (Path(os.readlink(link)).name, link.resolve().name)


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


def files_through_links(folder: Path, pattern: str) -> List[Path]:
    """The files below ``folder`` by name, also behind links to folders.

    The papers of a project are links. A folder with several ways to it counts
    once; the store comes before the projects.
    """
    found: List[Path] = []
    seen: Set[str] = set()
    for place, folders, names in os.walk(folder, followlinks=True):
        real = os.path.realpath(place)
        if real in seen:
            folders.clear()
            continue
        seen.add(real)
        folders.sort(key=lambda name: (name != "MASTER", name))
        found += [Path(place, name) for name in sorted(fnmatch.filter(names, pattern))]
    return found


def id_of_folder(folder: Path) -> str:
    """The id of a paper from its folder, or from the link of a project to it."""
    return Path(os.readlink(folder)).name if folder.is_symlink() else folder.name
