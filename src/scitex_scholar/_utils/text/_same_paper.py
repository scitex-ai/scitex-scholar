#!/usr/bin/env python3
"""Is a record found somewhere the paper that was asked for?

Two titles are the same when they have the same words. "Before" and "after",
"men" and "women", "Part I" and "Part II" make different papers, however alike
the letters are. Spelling that only a typesetter sees makes no difference:
case, accents, punctuation, hyphens, TeX and HTML markup.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from typing import Any, Iterable, List, Optional, Union

from ._title_match import main_title, title_words

__all__ = [
    "PUBLICATION_LAG_YEARS",
    "is_cut_short",
    "is_cut_title",
    "is_group_name",
    "is_same_paper",
    "other_first_author",
    "other_words",
    "other_year",
    "paper_words",
    "same_title",
]

#: The published version follows its preprint within so many years.
PUBLICATION_LAG_YEARS = 3

_FORMAT = re.compile(
    r"\\(?:text(?:it|bf|sc|rm|tt|sf|sl|up|normal|subscript|superscript)"
    r"|math(?:it|bf|rm|sf|tt|cal|bb|frak|normal)|emph|enquote|ensuremath|mbox"
    r"|protect|uppercase|lowercase|em|it|bf|rm|sc|tt|sf|sl)(?![a-zA-Z])"
)
#: ``\v{c}``, ``\H o``: an accent of one letter, before the letter it is put on.
_LETTER_ACCENT = re.compile(r"\\[vcuHkrdbt](?=\s*\{|\s+[a-zA-Z])\s*")
_LETTERS = str.maketrans(
    {"ø": "o", "ł": "l", "đ": "d", "æ": "ae", "œ": "oe", "þ": "th", "ı": "i"}
)
_GROUP = re.compile(
    r"\b(collaboration|consortium|group|team|network|initiative|committee|"
    r"association|society|organi[sz]ation|investigators|project)\b",
    re.IGNORECASE,
)
#: What tells a sister paper from the paper, right after the common title.
_SISTER = frozenset(
    "part erratum corrigendum correction addendum retraction reply response "
    "comment commentary".split()
)
_NUMBER = frozenset("i ii iii iv v vi 1 2 3 4 5 6".split())

Authors = Union[None, str, Iterable[Any]]


def _spell_greek(text: str) -> str:
    """``α`` as ``alpha``, the way ``\\alpha`` reads."""
    spelled = []
    for char in text:
        if "\u0370" <= char <= "\u03ff" and char.isalpha():
            name = unicodedata.name(char, "").split(" WITH ")[0].split()
            char = f" {name[-1].lower()} " if name else char
        spelled.append(char)
    return "".join(spelled)


def paper_words(text: Optional[str]) -> List[str]:
    """The words of a title or a name, from BibTeX or from a database."""
    text = _LETTER_ACCENT.sub("", _FORMAT.sub(" ", text or ""))
    text = re.sub(r"\\&|&amp;|&(?!#?\w+;)", " and ", text)
    # The other commands spell a letter: \alpha, \o, \ss. Accents go: \", \'.
    text = re.sub(r"\\([a-zA-Z]+)\s*", r"\1", text)
    text = re.sub(r"\\.|[{}$^_'’`]", "", text)
    return title_words(_spell_greek(text).lower().translate(_LETTERS))


def same_title(one: Optional[str], other: Optional[str]) -> bool:
    """Whether both have the same words in the same order.

    Compared without the spaces: "meta-analysis" is also "metaanalysis".
    """
    a, b = "".join(paper_words(one)), "".join(paper_words(other))
    return bool(a) and a == b


def _is_other_part(rest: List[str]) -> bool:
    """Whether the rest of a title names a sister paper: "Part II", "Reply"."""
    return not (_SISTER.isdisjoint(rest[:2]) and _NUMBER.isdisjoint(rest[:1]))


def is_cut_title(short: Optional[str], full: Optional[str]) -> bool:
    """Whether ``short`` is ``full`` without its subtitle."""
    main = main_title(full)
    rest = paper_words((full or "").strip()[len(main) :])
    return bool(rest) and same_title(short, main) and not _is_other_part(rest)


def is_cut_short(short: Optional[str], full: Optional[str]) -> bool:
    """Whether ``full`` begins with ``short`` and goes on, at any place."""
    words, all_words = paper_words(short), paper_words(full)
    rest = all_words[len(words) :]
    return bool(words and rest) and all_words[: len(words)] == words and (
        not _is_other_part(rest)
    )


def other_words(one: Optional[str], other: Optional[str]) -> str:
    """The words in which two titles differ: ``"men" / "women"``; "" if none."""
    if same_title(one, other):
        return ""
    a, b = paper_words(one), paper_words(other)
    matcher = difflib.SequenceMatcher(None, a, b, False)
    return ", ".join(
        f'"{" ".join(a[i:j])}" / "{" ".join(b[k:m])}"'
        for tag, i, j, k, m in matcher.get_opcodes()
        if tag != "equal"
    )


def _author_list(authors: Authors) -> List[str]:
    if not authors:
        return []
    if isinstance(authors, str):
        authors = re.split(r"\s+and\s+|;", authors)
    return [str(author).strip() for author in authors if str(author or "").strip()]


def is_group_name(name: str) -> bool:
    """Whether an author is a group, such as "The Example Collaboration"."""
    return _GROUP.search(name) is not None


def _name_words(name: str) -> List[str]:
    """Words of a name; "Müller" and "Mueller" read the same."""
    return [re.sub(r"(?<=[aou])e", "", word) for word in paper_words(name)]


def _family_name(name: str) -> str:
    """From "Vaswani, A.", "Ashish Vaswani" or "Vaswani A"."""
    if "," in name:
        family = name.split(",")[0]
    else:
        parts = [part for part in re.split(r"[\s.]+", name) if part]
        initials = len(parts) > 1 and parts[-1].isupper() and len(parts[-1]) <= 2
        family = (parts[0] if initials else parts[-1]) if parts else ""
    words = _name_words(family)
    return words[-1] if words else ""


def other_first_author(one: Authors, other: Authors) -> bool:
    """Whether both name a first author, and not the same person.

    A group ("The Example Collaboration") is no evidence: databases name its
    members one by one.
    """
    ones, others = _author_list(one), _author_list(other)
    if not ones or not others or is_group_name(f"{ones[0]} / {others[0]}"):
        return False
    a, b = ones[0], others[0]
    return not (_family_name(a) in _name_words(b) or _family_name(b) in _name_words(a))


def _year(value: Any) -> Optional[int]:
    match = re.search(r"\b\d{4}\b", str(value or ""))
    return int(match.group()) if match else None


def other_year(one: Any, other: Any, lag: int = 1) -> bool:
    """Whether both years are known and more than ``lag`` apart.

    One year lies between the online and the printed version of a paper.
    """
    a, b = _year(one), _year(other)
    return a is not None and b is not None and abs(a - b) > lag


def is_same_paper(
    title: Optional[str],
    found_title: Optional[str],
    *,
    subtitle: Optional[str] = None,
    year: Any = None,
    found_year: Any = None,
    authors: Authors = None,
    found_authors: Authors = None,
) -> bool:
    """Whether the record found is the paper asked for.

    The whole title must be the same, and neither the first author nor the
    year may speak against it. A title without its subtitle is enough only
    when the first author or the year is known on both sides and agrees.
    """
    if other_first_author(authors, found_authors):
        return False
    author_agrees = bool(_author_list(authors) and _author_list(found_authors))
    if other_year(year, found_year, PUBLICATION_LAG_YEARS if author_agrees else 1):
        return False
    titles = [found_title]
    if subtitle:
        titles.append(f"{found_title}: {subtitle}")
    if any(same_title(title, found) for found in titles):
        return True
    year_agrees = _year(year) is not None and _year(found_year) is not None
    return (author_agrees or year_agrees) and any(
        is_cut_title(title, found) or is_cut_title(found, title) for found in titles
    )


# EOF
