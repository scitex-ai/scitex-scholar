#!/usr/bin/env python3
"""Is this file the PDF of this paper?"""

from __future__ import annotations

import re
from itertools import islice
from pathlib import Path

import scitex_logging as logging

from scitex_scholar._utils.text._same_paper import paper_words
from scitex_scholar._utils.text._title_match import main_title
from scitex_scholar.core import Paper

__all__ = ["is_pdf_of", "shows_paper"]

logger = logging.getLogger(__name__)

#: A cover sheet of the publisher or a repository may come first.
PAGES = 3

#: Shorter titles also stand in the text of other papers.
_TELLING_WORDS = 4


def is_pdf_of(path: Path, paper: Paper) -> bool:
    """Whether the file is a PDF with the DOI or title of ``paper`` on it."""
    with open(path, "rb") as file:
        if b"%PDF-" not in file.read(1024):
            return False
    try:
        from pypdf import PdfReader
    except ImportError:
        logger.warning(
            f"{path.name} is not taken: which paper it is cannot be read without "
            "the package pypdf. Install it: pip install 'scitex-scholar[all]'"
        )
        return False
    try:
        pages = islice(PdfReader(str(path)).pages, PAGES)
        text = "\n".join(page.extract_text() or "" for page in pages)
    except Exception as exc:
        logger.warning(f"{path.name} cannot be read: {type(exc).__name__}: {exc}")
        return False
    return shows_paper(text, paper)


def shows_paper(text: str, paper: Paper) -> bool:
    """Whether the first pages of a PDF are those of ``paper``.

    The first DOI printed is the paper's own; those of cited papers follow. It
    decides when there is one: a comment on a paper has the title of that
    paper on its first page, but not its DOI. A short title alone says nothing.
    """
    doi = (paper.metadata.id.doi or "").lower()
    printed = re.search(r"10\.\d{4,9}/", text)
    if doi and printed:
        # It may be broken over two lines. "-2" or ".s001" makes another DOI.
        own = r"\s*".join(map(re.escape, doi)) + r"(?![0-9]|[-._/]\w*\d)"
        return bool(re.match(own, text[printed.start() :].lower()))
    title = paper.metadata.basic.title
    words = paper_words(title)
    if len(words) < _TELLING_WORDS:
        return False
    if len(paper_words(main_title(title))) >= _TELLING_WORDS:
        words = paper_words(main_title(title))
    return "".join(words) in "".join(paper_words(text))


# EOF
