#!/usr/bin/env python3
"""Is this text a title, and is it the title of this paper?

The search puts a paper first whose title is what was asked for. Case,
accents, punctuation and markup make no difference; a subtitle that only one
of the two carries makes a small one.
"""

from __future__ import annotations

import difflib
import html
import re
import unicodedata
from typing import Any, Callable, List, Optional

__all__ = [
    "SAME_TITLE",
    "looks_like_title",
    "main_title",
    "may_be_title",
    "rank_by_title",
    "title_score",
    "title_words",
]

#: Scores of :func:`title_score`.
SAME_TITLE = 3
SAME_MAIN_TITLE = 2
NEARLY_SAME_TITLE = 1
OTHER_TITLE = 0

_MARKUP = re.compile(r"</?[a-zA-Z][^<>]*>")
_SUBTITLE = re.compile(r"(?::|\s[-–—]|[?!.])\s+|—")
_NEARLY = 0.9

#: Words that tie a sentence together. A list of keywords has none of them.
_FUNCTION_WORDS = frozenset(
    "a an and are as at by can do does for from how in into is it of on or "
    "that the this through to toward towards under using via we what when "
    "where which who why with without you your".split()
)
_OPERATORS = re.compile(r"\b(?:AND|OR|NOT|NEAR)\b")


def title_words(text: Optional[str]) -> List[str]:
    """The words of a title: no markup, accents, punctuation or case."""
    text = _MARKUP.sub("", html.unescape(text or ""))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.findall(r"\w+", text.casefold())


def main_title(text: Optional[str]) -> str:
    """The part of a title before its subtitle, or the title itself."""
    return _SUBTITLE.split((text or "").strip(), maxsplit=1)[0]


def title_score(query: Optional[str], title: Optional[str]) -> int:
    """How well ``title`` answers ``query``, from 0 (another title) to 3 (same)."""
    asked, found = title_words(query), title_words(title)
    if not asked or not found:
        return OTHER_TITLE
    if asked == found:
        return SAME_TITLE
    if asked == title_words(main_title(title)) or found == title_words(
        main_title(query)
    ):
        return SAME_MAIN_TITLE
    if len(asked) >= 4 and abs(len(asked) - len(found)) <= 1:
        matcher = difflib.SequenceMatcher(None, " ".join(asked), " ".join(found))
        if matcher.quick_ratio() >= _NEARLY and matcher.ratio() >= _NEARLY:
            return NEARLY_SAME_TITLE
    return OTHER_TITLE


def _is_expression(text: str) -> bool:
    """A query with operators, or no phrase at all, such as a DOI."""
    return len(text.split()) < 3 or (
        _OPERATORS.search(text) is not None and not text.isupper()
    )


def looks_like_title(query: Optional[str]) -> bool:
    """Whether ``query`` reads like a title rather than like keywords.

    A title is a phrase of four words or more held together by words such as
    "is", "of" or "for" (three when it is a question), or simply a long one
    (seven words). Keywords, and queries with AND, OR or NOT, are no titles.
    """
    text = query or ""
    words = title_words(text)
    if _is_expression(text):
        return False
    if len(words) >= 7:
        return True
    bound = any(word in _FUNCTION_WORDS for word in words)
    return bound and len(words) >= (3 if text.rstrip().endswith("?") else 4)


def may_be_title(query: Optional[str]) -> bool:
    """Whether ``query`` could be a short title: three words, no operators."""
    text = query or ""
    if _is_expression(text):
        return False
    return len(title_words(text)) >= 3


def rank_by_title(
    papers: List[Any],
    query: str,
    title_of: Callable[[Any], Optional[str]],
    citations_of: Callable[[Any], Optional[int]],
) -> List[Any]:
    """``papers`` with those first whose title is ``query``.

    Among papers of equally fitting title the most cited one leads. All
    others keep the order they came in. A query of one word is no title, and
    one of two words only the whole of it: "Epilepsy: a review" is not what
    a search for epilepsy must begin with.
    """
    words = len(title_words(query))
    if words < 2:
        return list(papers)
    least = NEARLY_SAME_TITLE if words > 2 else SAME_TITLE
    scored = [(title_score(query, title_of(paper)), paper) for paper in papers]
    scored = [(score if score >= least else OTHER_TITLE, p) for score, p in scored]
    hits = [pair for pair in scored if pair[0] > OTHER_TITLE]
    hits.sort(key=lambda pair: (-pair[0], -(citations_of(pair[1]) or 0)))
    return [paper for _, paper in hits] + [
        paper for score, paper in scored if score == OTHER_TITLE
    ]


# EOF
