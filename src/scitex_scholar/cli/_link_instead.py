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
from typing import Callable, List, Tuple

import scitex_logging as logging

logger = logging.getLogger(__name__)

__all__ = ["OnlyCopyError", "link_instead", "only_in", "swap_in"]

_SHOWN = 20
_LEADS_BACK = "is a link into this folder"


class OnlyCopyError(FileExistsError):
    """The folder holds what the library does not have."""


def _state(one: Path, other: Path, folder: Path) -> str:
    """What is wrong with ``other``, which the library has for ``one``; "" if nothing.

    ``folder`` is the real place of the folder that goes. What the library only
    has as a link into it would be compared with itself, and then be lost.
    """
    if not os.path.lexists(other):
        return "missing"
    if other.resolve().is_relative_to(folder):
        return _LEADS_BACK
    if one.is_symlink() and other.is_symlink():
        if os.readlink(one) == os.readlink(other):
            return ""
    if one.is_file() and other.is_file():
        return "" if filecmp.cmp(one, other, shallow=False) else "differs"
    same = one.is_dir() and other.is_dir()
    if same and one.is_symlink():
        same = one.resolve() == other.resolve()
    return "" if same else "differs"


def only_in(folder: Path, library: Path) -> List[Tuple[str, str]]:
    """What ``folder`` has and ``library`` has not, or not in the same way: name, state."""

    def cannot_read(error: OSError) -> None:
        raise error

    found: List[Tuple[str, str]] = []
    real = folder.resolve()
    for place, folders, files in os.walk(folder, onerror=cannot_read):
        here = Path(place)
        there = library / here.relative_to(folder)
        for name in sorted(folders + files):
            path = here / name
            state = _state(path, there / name, real)
            if state:
                found.append((str(path.relative_to(folder)), state))
                if name in folders:
                    folders.remove(name)  # named as a whole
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
        shown = "\n".join(f"  {name} ({state})" for name, state in alone[:_SHOWN])
        more = len(alone) - _SHOWN
        rest = f"\n  and {more} more" if more > 0 else ""
        raise OnlyCopyError(
            f"{folder} has files that are not the same in {library}. Nothing was "
            f"changed:\n{shown}{rest}\n{_advice(folder, library, alone)}"
        )


def _advice(folder: Path, library: Path, alone: List[Tuple[str, str]]) -> str:
    if any(state == _LEADS_BACK for _, state in alone):
        return (
            "The library has only links to files in this folder: put the files "
            "themselves in the library in their place."
        )
    source, target = (shlex.quote(str(path)) for path in (folder, library))
    return (
        f"To add what is missing: cp -Rn {source}/. {target}/ and then "
        "scitex-scholar library refresh. A file that differs is yours to compare."
    )


def swap_in(place: Path, make: Callable[[Path], object]) -> None:
    """Replace what is at ``place`` by what ``make(place)`` puts there.

    What is there steps aside, and goes only when the new one is there. If that
    cannot be made, it comes back.
    """
    aside = place.with_name(f"{place.name}.replaced-{uuid.uuid4().hex[:8]}")
    place.rename(aside)
    try:
        make(place)
    except BaseException:
        aside.rename(place)
        raise
    try:
        if aside.is_symlink() or aside.is_file():
            aside.unlink()
        else:
            shutil.rmtree(aside)
    except OSError as exc:
        logger.warning(f"{place} is replaced, but {aside} could not be removed: {exc}")


def link_instead(folder: Path, library: Path) -> None:
    """Replace ``folder`` by a link to ``library``.

    An error, with nothing changed, if a file would be lost, or if the library
    is not there or lies in the folder.
    """
    folder, library = Path(folder), Path(library)
    _check(folder, library)
    swap_in(folder, lambda place: place.symlink_to(library))


# EOF
