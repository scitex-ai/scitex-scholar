#!/usr/bin/env python3
"""Queries for the local databases, in the grammar both of them read.

The databases take a full-text expression, not free text: ``What is a gene?``,
``Alzheimer's disease`` and ``Dropout: a simple way`` were refused as syntax
errors, and the search showed no paper. Every query passes through here.
"""

from __future__ import annotations

import re
import time
import unicodedata
from typing import Any, Callable, Dict, List, Optional, Sequence

from scitex_scholar._utils.text._title_match import main_title, title_score

__all__ = ["keyword_queries", "plain_query", "title_queries", "titled_works"]

#: Works read per title query. The databases do not rank, so a work of exactly
#: this title may stand behind hundreds that only contain it.
TITLE_WORKS_READ = 1000

#: No further title query is begun after this many seconds.
PATIENCE_SECONDS = 5.0

_TOKEN = re.compile(r'"([^"]+)"|(\S+)')
_OPERATORS = {"AND", "OR", "NOT"}


def _words(text: str) -> List[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFC", text))


def _term(text: str) -> str:
    """One search term; several words in a row become a quoted phrase."""
    words = _words(text)
    return f'"{" ".join(words)}"' if len(words) > 1 else "".join(words)


def plain_query(query: str) -> str:
    """``query`` without the characters the databases stumble over.

    Words, "quoted phrases", AND/OR/NOT, brackets around them and a trailing
    ``*`` keep their meaning. ``sharp-wave`` is the phrase "sharp wave".
    """
    if query.isupper():
        query = query.lower()  # a title in capitals: its AND is a word
    bracketed = (
        any(word in _OPERATORS for word in query.split())
        and query.count("(") == query.count(")") > 0
    )
    if bracketed:
        query = query.replace("(", " ( ").replace(")", " ) ")

    parts: List[str] = []
    for phrase, bare in _TOKEN.findall(query):
        if bare in _OPERATORS or (bracketed and bare in "()"):
            parts.append(bare)
        elif re.fullmatch(r"\w+\*", bare):
            parts.append(bare)
        elif _words(phrase or bare):
            parts.append(_term(phrase or bare))
    # An operator needs a term on both sides.
    while parts and parts[-1] in _OPERATORS:
        parts.pop()
    while parts and parts[0] in _OPERATORS:
        parts.pop(0)
    return " ".join(parts)


def keyword_queries(
    query: str, filters: Optional[Dict[str, Any]], columns: Sequence[str]
) -> List[str]:
    """Queries to try in turn, the sharpest first.

    ``columns`` are the fields the database can search on their own. A wanted
    author or title word is looked for in its field; should the database not
    know the field, it is one more word of the query.
    """
    filters = filters or {}
    wanted = [
        (column, " ".join(_words(value)))
        for column, name in (
            ("title", "title_includes"),
            ("authors", "author_includes"),
        )
        if column in columns
        for value in filters.get(name) or []
        if _words(value)
    ]
    unwanted = [
        f"NOT {_term(word)}"
        for word in filters.get("negative_keywords") or []
        if _words(word)
    ]
    base = plain_query(query)
    if (wanted or unwanted) and any(word in _OPERATORS for word in base.split()):
        base = f"({base})"

    def joined(terms: List[str]) -> str:
        head = " AND ".join(part for part in [base, *terms] if part)
        return " ".join([head, *unwanted]) if head else ""

    fielded = joined([f'{column}:"{words}"' for column, words in wanted])
    loose = joined([_term(words) for _, words in wanted])
    return [text for text in dict.fromkeys([fielded, loose]) if text]


def title_queries(title: str) -> List[str]:
    """Queries for the papers called ``title``, to try in turn.

    First as a phrase of the title field, then as a phrase anywhere, for a
    database without fields; last the title without its subtitle.
    """
    phrases = [" ".join(_words(text)) for text in (title, main_title(title))]
    whole, main = phrases
    queries = [f'title:"{whole}"', f'"{whole}"'] if whole else []
    if main and main != whole and " " in main:
        queries.append(f'title:"{main}"')
    return queries


def titled_works(
    title: str,
    search: Callable[[str, int], List[Any]],
    limit: int = TITLE_WORKS_READ,
) -> List[Any]:
    """The works of one database whose title is ``title``, or nearly so.

    ``search(query, limit)`` asks the database. The queries of
    :func:`title_queries` are tried until one finds such a work, or until the
    database has proved too slow for another one.
    """
    end = time.monotonic() + PATIENCE_SECONDS
    for query in title_queries(title):
        if time.monotonic() > end:
            break
        found = [
            work for work in search(query, limit) if title_score(title, work.title)
        ]
        if found:
            return found
    return []


# EOF
