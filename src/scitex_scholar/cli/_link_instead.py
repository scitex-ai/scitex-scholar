#!/usr/bin/env python3
"""Put a link to a library in the place of a folder, without losing a file.

The folder may hold the only copy of a paper, a PDF or a note. So every file in
it must be in the library with the same content before anything is changed.
"""

from __future__ import annotations

import filecmp
import os
import shlex
import shutil
import uuid
from pathlib import Path
from typing import List

import scitex_logging as logging

logger = logging.getLogger(__name__)

__all__ = ["OnlyCopyError", "link_instead", "only_in"]

_SHOWN = 20


class OnlyCopyError(FileExistsError):
    """The folder holds what the library does not have."""


def _is_same(one: Path, other: Path) -> bool:
    """Whether a file, or a link, of the folder is at the same place in the library."""
    if one.is_symlink() and other.is_symlink():
        if os.readlink(one) == os.readlink(other):
            return True
    if one.is_file() and other.is_file():
        return filecmp.cmp(one, other, shallow=False)
    return one.is_dir() and other.is_dir() and one.resolve() == other.resolve()


def only_in(folder: Path, library: Path) -> List[str]:
    """What ``folder`` has and ``library`` has not, or has with other content."""

    def cannot_read(error: OSError) -> None:
        raise error

    found: List[str] = []
    for place, folders, files in os.walk(folder, onerror=cannot_read):
        here = Path(place)
        there = library / here.relative_to(folder)
        for name in sorted(folders):
            path = here / name
            if path.is_symlink():  # os.walk does not go in
                files.append(name)
            elif not (there / name).is_dir():
                found.append(f"{path.relative_to(folder)}/ (missing)")
        for name in sorted(files):
            if not _is_same(here / name, there / name):
                state = "differs" if os.path.lexists(there / name) else "missing"
                found.append(f"{(here / name).relative_to(folder)} ({state})")
    return found


def _check(folder: Path, library: Path) -> None:
    if not library.is_dir():
        raise FileNotFoundError(f"There is no library in {library}. Nothing was changed.")
    if library.resolve().is_relative_to(folder.resolve()):
        raise FileExistsError(
            f"{library} is {folder} or lies in it, so a link would lead nowhere. "
            "Nothing was changed."
        )
    alone = only_in(folder, library)
    if alone:
        shown = "\n".join(f"  {line}" for line in alone[:_SHOWN])
        more = len(alone) - _SHOWN
        rest = f"\n  and {more} more" if more > 0 else ""
        source, target = (shlex.quote(str(path)) for path in (folder, library))
        raise OnlyCopyError(
            f"{folder} has files that are not the same in {library}. Nothing was "
            f"changed:\n{shown}{rest}\n"
            f"To add what is missing: cp -Rn {source}/. {target}/ and then "
            "scitex-scholar library refresh. A file that differs is yours to compare."
        )


def _swap(folder: Path, library: Path) -> None:
    """The folder steps aside, and goes only when the link is there."""
    aside = folder.with_name(f"{folder.name}.replaced-{uuid.uuid4().hex[:8]}")
    folder.rename(aside)
    try:
        folder.symlink_to(library)
    except BaseException:
        aside.rename(folder)
        raise
    try:
        shutil.rmtree(aside)
    except OSError as exc:
        logger.warning(f"The link is made, but {aside} could not be removed: {exc}")


def link_instead(folder: Path, library: Path) -> None:
    """Replace ``folder`` by a link to ``library``.

    An error, with nothing changed, if a file would be lost, or if the library
    is not there or lies in the folder.
    """
    folder, library = Path(folder), Path(library)
    _check(folder, library)
    _swap(folder, library)


# EOF
