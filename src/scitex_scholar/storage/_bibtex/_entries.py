#!/usr/bin/env python3
"""When two BibTeX entries are one paper, and what the merged entry holds.

The DOI decides. No key is lost: the entry keeps the key it had first, and the
keys of the entries merged into it go to its field ``ids``. biblatex finds an
entry by these too; BibTeX does not, so the caller also names them.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Tuple

from ..._utils.text._same_paper import (
    other_first_author,
    other_year,
    paper_words,
    same_title,
)

if TYPE_CHECKING:
    from scitex_scholar.core.Paper import Paper

__all__ = [
    "EntryIndex",
    "add_keys",
    "alias_keys",
    "doi_of",
    "free_key",
    "is_same_entry",
    "merge",
    "moved_key_text",
]

_COMPLETE = ("abstract", "journal", "total", "pdfs", "authors", "doi")


def doi_of(paper: Paper) -> str:
    """The DOI in one spelling; "" if there is none."""
    doi = (paper.metadata.id.doi or "").strip().lower()
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", doi)


def _number(paper: Paper, *names: str) -> str:
    """The first number in a field: "101--110" and "101-10" both give "101"."""
    publication = paper.metadata.publication
    value = next((v for n in names if (v := getattr(publication, n))), "")
    match = re.search(r"\d+", str(value))
    return match.group().lstrip("0") if match else ""


def is_same_entry(one: Paper, other: Paper) -> bool:
    """Whether two entries are the same paper.

    Two DOIs decide alone. Otherwise the title must be the same, and author,
    year, volume and first page must not contradict: there are many papers
    called "Editorial".
    """
    dois = doi_of(one), doi_of(other)
    if all(dois):
        return dois[0] == dois[1]
    a, b = one.metadata.basic, other.metadata.basic
    if not same_title(a.title, b.title) or other_first_author(a.authors, b.authors):
        return False
    places = [("volume",), ("first_page", "pages")]
    numbers = [(_number(one, *names), _number(other, *names)) for names in places]
    return not other_year(a.year, b.year) and not any(
        x and y and x != y for x, y in numbers
    )


class EntryIndex:
    """Finds the same paper among many without comparing all of them."""

    def __init__(self) -> None:
        self._held: Dict[str, List[Tuple[Paper, Any]]] = {}

    @staticmethod
    def _names(paper: Paper) -> List[str]:
        title = "".join(paper_words(paper.metadata.basic.title))
        return [name for name in (f"doi {doi_of(paper)}", f"title {title}") if name[-1] != " "]

    def add(self, paper: Paper, value: Any) -> None:
        for name in self._names(paper):
            self._held.setdefault(name, []).append((paper, value))

    def find(self, paper: Paper) -> Any:
        """The value of the same paper; None if it is not there."""
        for name in self._names(paper):
            for held, value in self._held.get(name, []):
                if held is paper or is_same_entry(held, paper):
                    return value
        return None


def alias_keys(paper: Paper) -> List[str]:
    """The further keys of an entry, from its field ``ids``."""
    ids = (getattr(paper, "_original_bibtex_fields", None) or {}).get("ids") or ""
    return [key.strip() for key in ids.split(",") if key.strip()]


def add_keys(paper: Paper, keys: List[str]) -> None:
    """Let ``keys`` lead to this entry too."""
    own = getattr(paper, "_bibtex_key", None)
    others = [
        key for key in dict.fromkeys([*alias_keys(paper), *keys]) if key and key != own
    ]
    fields = dict(getattr(paper, "_original_bibtex_fields", None) or {})
    fields.pop("ids", None)
    if others:
        fields["ids"] = ", ".join(others)
    paper._original_bibtex_fields = fields


def free_key(key: str, used: Mapping[str, Any]) -> str:
    """``key``, or ``key`` with the first letter that makes it a new one."""
    free, letters = key, 1
    while free.lower() in used:
        letters += 1
        suffix, rest = "", letters
        while rest:
            rest, digit = divmod(rest - 1, 26)
            suffix = chr(ord("a") + digit) + suffix
        free = f"{key}{suffix}"
    return free


def moved_key_text(key: str, now: Optional[str], own: str, title: Optional[str]) -> str:
    """What to do about a key that no longer means the paper ``title``."""
    title, now = (" ".join((text or "").split()) for text in (title, now or ""))
    if now:
        state = f"Key {key} now means '{now}'"
    else:
        state = f"Key {key} meant several papers and is no longer in the file"
    return f"{state}: for '{title}' cite {own}"


def _score(paper: Paper) -> int:
    sections = (
        paper.metadata.id,
        paper.metadata.basic,
        paper.metadata.publication,
        paper.metadata.citation_count,
        paper.metadata.url,
    )
    return sum(bool(getattr(s, name, None)) for s in sections for name in _COMPLETE)


def _fill(paper: Paper, donor: Paper) -> None:
    """Take from ``donor`` the metadata that ``paper`` does not have."""
    pages = ("pages", "first_page", "last_page")
    has_pages = any(getattr(paper.metadata.publication, name) for name in pages)
    for section in type(donor.metadata).model_fields:
        mine, theirs = getattr(paper.metadata, section), getattr(donor.metadata, section)
        for name in type(theirs).model_fields:
            if has_pages and name in pages:
                continue
            value = getattr(theirs, name)
            if value and not getattr(mine, name):
                setattr(mine, name, deepcopy(value))


def merge(first: Paper, other: Paper) -> Paper:
    """One entry of two: the more complete one, with what only the other knows.

    The names of the authors are taken from one of them: "Hochreiter, Sepp"
    and "S. Hochreiter" are one person. The key is that of ``first``.
    """
    base, donor = (first, other) if _score(first) >= _score(other) else (other, first)
    merged = deepcopy(base)
    _fill(merged, donor)
    meta, donated = merged.metadata, donor.metadata
    known = [pdf.get("url") for pdf in meta.url.pdfs]
    meta.url.pdfs = meta.url.pdfs + [
        pdf for pdf in donated.url.pdfs if pdf.get("url") not in known
    ]
    if donated.citation_count.total:
        total = max(meta.citation_count.total or 0, donated.citation_count.total)
        meta.citation_count.total = total
    words = dict.fromkeys([*(meta.basic.keywords or []), *(donated.basic.keywords or [])])
    meta.basic.keywords = list(words) or meta.basic.keywords

    own: Dict[str, Any] = getattr(merged, "_original_bibtex_fields", None) or {}
    given: Dict[str, Any] = getattr(donor, "_original_bibtex_fields", None) or {}
    if own or given:
        merged._original_bibtex_fields = {**given, **own}
    keys: List[Optional[str]] = [getattr(p, "_bibtex_key", None) for p in (first, other)]
    aliases = [*alias_keys(first), *alias_keys(other)]
    if any(keys):
        merged._bibtex_key = keys[0] or keys[1]
        add_keys(merged, [key for key in [*keys, *aliases] if key])
    return merged


# EOF
