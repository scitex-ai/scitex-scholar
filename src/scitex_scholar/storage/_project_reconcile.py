#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reconcile `container.projects` in primary metadata against filesystem symlinks.

The library uses two parallel sources of truth for project membership:

1. Filesystem symlinks: ``library/<project>/<readable_name> -> ../MASTER/<id>``
2. Metadata field:      ``MASTER/<id>/metadata.json :: container.projects``

These can drift (e.g. ``_ensure_project_symlink`` historically wrote (1) but
not (2)). The functions here treat (1) as the source of truth and rewrite
(2) to match.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from scitex_scholar import _library_files as library_files
from scitex_scholar._library_names import (
    RESERVED_LIBRARY_DIRS as RESERVED_LIBRARY_DIRS,
)


@dataclass
class ReconcileReport:
    scanned_master_entries: int = 0
    projects_seen: List[str] = field(default_factory=list)
    updated: List[Dict[str, object]] = field(default_factory=list)
    unchanged: int = 0
    missing_metadata: List[str] = field(default_factory=list)
    broken_symlinks: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "scanned_master_entries": self.scanned_master_entries,
            "projects_seen": self.projects_seen,
            "updated_count": len(self.updated),
            "updated": self.updated,
            "unchanged": self.unchanged,
            "missing_metadata": self.missing_metadata,
            "broken_symlinks": self.broken_symlinks,
        }


# Direct children of the library root that are NOT projects: the primary
# store is the deduplicated paper store the projects link into,
# MASTER_quarantine holds rejected entries, downloads is the PDF staging
# area. One name, one place --
# the picker filter in _django.views reads this set too, so a new reserved
# directory cannot be honoured by one surface and offered by another.


def is_project_dir(library_root: Path, folder: Path) -> bool:
    """Whether ``folder``, which is in the library, is the folder of a project.

    It may be a link to a place outside the library, for example on another disk.
    Not in a host: there it could lead into the library of another user. A link
    to a place in the library is only another name for what is there.
    """
    if folder.name in RESERVED_LIBRARY_DIRS or not folder.is_dir():
        return False
    if not folder.is_symlink():
        return True
    if library_files.serves_users():
        return False
    place = folder.resolve()
    return not any(
        place.is_relative_to(own.resolve())
        for own in (library_root, library_root / "MASTER")
    )


def _project_dirs(library_root: Path) -> List[Path]:
    """The folders of the projects."""
    return [p for p in sorted(library_root.iterdir()) if is_project_dir(library_root, p)]


def _place_of(entry: Path, master: Path) -> Path:
    """Where a link in a project leads.

    ``../MASTER/ID`` is meant from the library. It leads nowhere when the folder
    of the project was moved to another disk and a link left in its place.
    """
    meant = Path(os.path.normpath(entry.parent / os.readlink(entry)))
    if meant.parent == master and meant.exists():
        return meant.resolve()
    return entry.resolve(strict=False)


def _moved_papers(master: Path) -> Dict[Path, List[str]]:
    """Papers whose folder is a link: where the folder is, and their ids."""
    moved: Dict[Path, List[str]] = defaultdict(list)
    if master.is_dir():
        for entry in master.iterdir():
            if entry.is_symlink():
                moved[entry.resolve()].append(entry.name)
    return moved


def build_project_membership(
    library_root: Path,
) -> tuple[Dict[str, Set[str]], List[str]]:
    """Walk symlinks and return ``{master_paper_id: {project, ...}}``.

    Also returns a list of broken symlink paths (for reporting). The library, the
    store in it, the folder of a paper and that of a project may each be a link,
    for example to another disk.
    """
    membership: Dict[str, Set[str]] = defaultdict(set)
    broken: List[str] = []
    master = library_root / "MASTER"
    # Both sides of the comparison below are places after all links
    store = master.resolve()
    moved = _moved_papers(master)

    for proj_dir in _project_dirs(library_root):
        for entry in proj_dir.iterdir():
            if not entry.is_symlink():
                continue
            try:
                target = _place_of(entry, master)
            except OSError:
                broken.append(str(entry.relative_to(library_root)))
                continue
            if not target.exists():
                broken.append(str(entry.relative_to(library_root)))
                continue
            for paper_id in moved.get(target, ()):
                membership[paper_id].add(proj_dir.name)
            # Expect target inside MASTER/
            try:
                rel = target.relative_to(store)
            except ValueError:
                continue
            if not rel.parts:
                continue  # the store itself, not a paper in it
            paper_id = rel.parts[0]
            membership[paper_id].add(proj_dir.name)

    return membership, broken


def files_of_papers(
    library_root: Path, pattern: str, project: Optional[str] = None
) -> List[Path]:
    """The files of this name in the folders of the papers, each paper once.

    ``project`` limits it to the papers that ``library refresh`` finds in that
    project. Only ``MASTER/<paper>/`` is looked in, so a link to another place is
    not entered. In a host a paper or file that lies outside the library is left
    out: it could be another user's.
    """
    master = library_root / "MASTER"
    if not master.is_dir():
        return []
    papers = sorted(folder.name for folder in master.iterdir())
    if project not in (None, "MASTER"):
        membership, _ = build_project_membership(library_root)
        papers = [paper for paper in papers if project in membership.get(paper, ())]
    # A paper may have a second name in the store, a link: its real folder counts
    papers.sort(key=lambda paper: (master / paper).is_symlink())
    names: Dict[Path, str] = {}
    for paper in papers:
        names.setdefault((master / paper).resolve(), paper)
    papers = sorted(names.values())
    files = [
        file
        for paper in papers
        for file in sorted((master / paper).glob(pattern))
        if file.is_file()
    ]
    if library_files.serves_users():
        inside = library_root.resolve()
        files = [file for file in files if file.resolve().is_relative_to(inside)]
    return files


def reconcile_projects(library_root: Path, *, dry_run: bool = False) -> ReconcileReport:
    """Sync primary-store ``container.projects`` to match filesystem symlinks.

    Args:
        library_root: ``~/.scitex/scholar/library``
        dry_run: If True, do not write metadata; only report what would change.
    """
    library_root = Path(library_root).resolve()
    master = library_root / "MASTER"
    report = ReconcileReport()

    membership, broken = build_project_membership(library_root)
    report.broken_symlinks = broken
    report.projects_seen = sorted({p for ps in membership.values() for p in ps})

    if not master.is_dir():
        return report

    for entry_dir in sorted(master.iterdir()):
        if not entry_dir.is_dir():
            continue
        report.scanned_master_entries += 1
        meta_file = entry_dir / "metadata.json"
        if not meta_file.exists():
            report.missing_metadata.append(entry_dir.name)
            continue

        try:
            data = json.loads(meta_file.read_text())
        except (OSError, json.JSONDecodeError):
            report.missing_metadata.append(entry_dir.name)
            continue

        container = data.setdefault("container", {})
        old = sorted(container.get("projects") or [])
        new = sorted(membership.get(entry_dir.name, set()))

        if old == new:
            report.unchanged += 1
            continue

        report.updated.append({"paper_id": entry_dir.name, "from": old, "to": new})

        if dry_run:
            continue

        container["projects"] = new
        library_files.write_record(meta_file, data)

    return report


def add_project_to_master(library_root: Path, paper_id: str, project: str) -> bool:
    """Append ``project`` to ``container.projects`` of ``MASTER/<paper_id>``.

    Returns True if the metadata was modified, False if already present
    or the metadata file is missing/unreadable.
    """
    name = library_files.paper_name(paper_id)
    try:
        data = json.loads(library_files.read_text(library_root, name))
    except (OSError, ValueError):
        return False
    container = data.setdefault("container", {})
    projects = list(container.get("projects") or [])
    if project in projects:
        return False
    projects.append(project)
    container["projects"] = sorted(projects)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    library_files.write_text(library_root, name, text)
    return True
