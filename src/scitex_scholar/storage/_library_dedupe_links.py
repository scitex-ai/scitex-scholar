#!/usr/bin/env python3
"""What hangs on a paper that ``dedupe`` sets aside: project links, own files.

A project holds its papers as links ``<project>/<name> -> ../MASTER/<id>``. When
a paper is set aside, its links must lead to the paper that is kept, or it is
missing from the project and its bibliography. Only links to a paper of this
library are changed: no other link, and never a folder.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Set, Tuple

from scitex_scholar._utils.text._cite_keys import plain_doi

from ._project_reconcile import _project_dirs, add_project_to_master

__all__ = [
    "LinkChange",
    "change_links",
    "dead_link_text",
    "files_only_in",
    "links_to_change",
    "set_aside_earlier",
]

#: What Scholar makes itself and can make again
_MADE_FILES = {"metadata.json", "tables.json", "content.txt", "download_log.txt"}
_MADE_FOLDERS = {"screenshots", "images", "logs"}


@dataclass
class LinkChange:
    """A link in a project whose paper is set aside."""

    link: Path
    target: str
    kept: str
    #: The project has a link to the kept paper already, so this one goes
    remove: bool = False

    def __str__(self) -> str:
        name = f"{self.link.parent.name}/{self.link.name}"
        old = Path(self.target).name
        if self.remove:
            return f"{name}: removed, the project has {self.kept} already ({old})"
        return f"{name}: {old} -> {self.kept}"


def _paper_links(library_root: Path) -> Dict[Path, List[Tuple[Path, str, str]]]:
    """For each project its links to papers: (link, target as written, id)."""
    master = (library_root / "MASTER").resolve()
    found: Dict[Path, List[Tuple[Path, str, str]]] = {}
    for project in _project_dirs(library_root):
        for entry in sorted(project.iterdir()):
            if not entry.is_symlink():
                continue
            target = os.readlink(entry)
            place = Path(os.path.normpath(project / target))
            if place.parent.resolve() == master:
                found.setdefault(project, []).append((entry, target, place.name))
    return found


def _doi_of(record_file: Path) -> str:
    try:
        record = json.loads(record_file.read_text(encoding="utf-8"))
        return plain_doi(record["metadata"]["id"]["doi"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""


def set_aside_earlier(library_root: Path, kept_by_doi: Mapping[str, str]) -> Dict[str, str]:
    """Papers in the quarantine that have a kept counterpart: old id, kept id."""
    found: Dict[str, Set[str]] = defaultdict(set)
    for record_file in (library_root / "MASTER_quarantine").glob("*/metadata.json"):
        paper_id = re.sub(r"-\d+$", "", record_file.parent.name)
        found[paper_id].add(kept_by_doi.get(_doi_of(record_file), ""))
    # Two copies under one id that are different papers: nobody can tell which
    return {old: min(ids) for old, ids in found.items() if len(ids) == 1 and min(ids)}


def links_to_change(
    library_root: Path, instead: Mapping[str, str]
) -> Tuple[List[LinkChange], List[Path]]:
    """The links to papers set aside, and the dead links nothing is known about.

    ``instead`` gives the kept paper for each one that is, or will be, set aside.
    """
    changes: List[LinkChange] = []
    dead: List[Path] = []
    for links in _paper_links(library_root).values():
        present = {paper_id for _, _, paper_id in links}
        for link, target, paper_id in links:
            kept = instead.get(paper_id)
            if kept:
                changes.append(LinkChange(link, target, kept, remove=kept in present))
                present.add(kept)
            elif not (library_root / "MASTER" / paper_id).exists():
                dead.append(link)
    return changes, dead


def dead_link_text(link: Path) -> str:
    """The link, and the paper it led to if that one is in the quarantine."""
    paper_id = Path(os.readlink(link)).name if link.is_symlink() else ""
    aside = Path("MASTER_quarantine") / paper_id
    text = f"{link.parent.name}/{link.name}"
    if paper_id and (link.parent.parent / aside).is_dir():
        return f"{text} (move {aside} back to MASTER to have the paper again)"
    return text


def change_links(library_root: Path, changes: List[LinkChange]) -> List[LinkChange]:
    """Carry the changes out; returns those done.

    A link that is no longer what the plan saw is left alone.
    """
    done = []
    for change in changes:
        link = change.link
        if not link.is_symlink() or os.readlink(link) != change.target:
            continue
        if change.remove:
            link.unlink()
        else:
            new = link.with_name(f".link-{uuid.uuid4().hex}")
            new.symlink_to(os.path.join(os.path.dirname(change.target), change.kept))
            try:
                os.replace(new, link)
            finally:
                new.unlink(missing_ok=True)
        add_project_to_master(library_root, change.kept, link.parent.name)
        done.append(change)
    return done


def _own_files(folder: Path) -> Dict[Path, Optional[str]]:
    """The files of the user in a paper's folder, with a mark of their content."""
    found: Dict[Path, Optional[str]] = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder)
        made = (
            name.parts[0] in _MADE_FOLDERS
            or str(name) in _MADE_FILES
            or name.suffix == ".log"
            or any(part.startswith(".") for part in name.parts)
        )
        if not made and path.is_file():
            try:
                found[name] = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                found[name] = None
    return found


def files_only_in(folder: Path, kept: Path) -> List[str]:
    """The PDFs, notes and other files in ``folder`` that ``kept`` does not have."""
    there = {mark for mark in _own_files(kept).values() if mark}
    return [str(name) for name, mark in _own_files(folder).items() if mark not in there]


# EOF
