"""Links that Scholar puts in a project. A file of the person is never replaced.

Importing this needs no storage stack.
"""

from __future__ import annotations

import os
import shutil
import uuid
from datetime import date
from itertools import count
from pathlib import Path
from typing import Union

import scitex_logging as logging

logger = logging.getLogger(__name__)

__all__ = ["put_bibliography_link", "put_link"]

_LINKED_TO = {"info/bibtex/merged.bib", "bibliography/combined.bib"}
_MARKS = ("% Merged by SciTeX Scholar", "% SciTeX Scholar - Project Library Export")


def _has_mark(path: Path) -> bool:
    """Whether Scholar wrote this file. It may have been edited since."""
    try:
        with path.open(encoding="utf-8", errors="replace") as file:
            start = file.read(1000)
    except OSError:  # a folder, or not readable: then it is not known to be ours
        return False
    return any(line.startswith(_MARKS) for line in start.splitlines())


def _copy_beside(path: Path) -> Path:
    """A copy under a free name: ``name.replaced-20261226.bib``."""
    for number in count(1):
        end = f"-{number}" if number > 1 else ""
        name = f"{path.stem}.replaced-{date.today():%Y%m%d}{end}{path.suffix}"
        copy = path.with_name(name)
        try:
            with copy.open("xb") as new:  # never over a file that is there
                new.write(path.read_bytes())
        except FileExistsError:
            continue
        shutil.copystat(path, copy)
        return copy


def put_bibliography_link(link: Path, target: str) -> bool:
    """Make ``link`` lead to the bibliography ``target``; whether it does so now.

    A link of Scholar is replaced. A file that Scholar wrote may hold entries that
    were added since: it is kept beside the link. Anything else stays in its place.
    """
    may_replace = False
    if link.is_symlink():
        may_replace = os.readlink(link) in _LINKED_TO
    elif _has_mark(link):
        kept = _copy_beside(link)
        logger.warning(f"{link} is now a link to {target}. The file is kept: {kept}")
        may_replace = True
    return put_link(link, target, may_replace)


def put_link(link: Path, target: Union[str, Path], may_replace: bool) -> bool:
    """Make ``link`` lead to ``target``; whether it does so now.

    Without ``may_replace`` what is in its place stays, with a warning. There is no
    moment without the old or the new one.
    """
    target = str(target)
    if link.is_symlink() and os.readlink(link) == target:
        return True
    if os.path.lexists(link) and not may_replace:
        logger.warning(
            f"{link} was not written: something is there that Scholar did not make, "
            f"and it stays. The link would lead to {target}."
        )
        return False
    new = link.with_name(f".{uuid.uuid4().hex}")
    new.symlink_to(target)
    try:
        os.replace(new, link)
    finally:
        new.unlink(missing_ok=True)
    return True


# EOF
