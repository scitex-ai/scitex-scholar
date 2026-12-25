"""Links that Scholar puts in a project. A file of the person is never replaced.

Importing this needs no storage stack.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Callable, Union

import scitex_logging as logging

logger = logging.getLogger(__name__)

__all__ = ["is_own_bibliography", "put_link"]

_LINKED_TO = {"info/bibtex/merged.bib", "bibliography/combined.bib"}
_MARKS = ("% Merged by SciTeX Scholar", "% SciTeX Scholar - Project Library Export")


def is_own_bibliography(path: Path) -> bool:
    """Whether Scholar made this link to a bibliography, or wrote this file."""
    if path.is_symlink():
        return os.readlink(path) in _LINKED_TO
    try:
        with path.open(encoding="utf-8", errors="replace") as file:
            start = file.read(1000)
    except OSError:  # a folder, or not readable: then it is not known to be ours
        return False
    return any(line.startswith(_MARKS) for line in start.splitlines())


def put_link(link: Path, target: Union[str, Path], is_own: Callable[[Path], bool]) -> bool:
    """Make ``link`` lead to ``target``; whether it does so now.

    What is in its place stays, with a warning, unless ``is_own`` says that Scholar
    made it. There is no moment without the old or the new one.
    """
    target = str(target)
    if link.is_symlink() and os.readlink(link) == target:
        return True
    if os.path.lexists(link) and not is_own(link):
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
